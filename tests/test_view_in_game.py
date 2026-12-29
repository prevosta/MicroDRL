"""The table of abilities and the inputs, checked against the real game."""
import itertools
import math
import time
from pathlib import Path

import numpy as np
import pytest
from s2clientprotocol import debug_pb2, query_pb2, raw_pb2, sc2api_pb2
from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

import abilities
import army_test
import battle
from army_env import ArmyEnv
from lessons import kite
from missions import Mission, attack_the_enemy
from policy import ModelPolicy
from view import AIMS, ATTACK_ENEMY, ATTACK_MOVE, ATTACK_PLACE, ENEMIES, INPUTS, KEEP, STEPS, USE, View

pytestmark = pytest.mark.game
TABLE = {a.name: a for a in abilities.ABILITIES}


@pytest.fixture(scope="module")
def game():
    game = battle.Game()
    game.start(Path("/maps/PylonAIE_v4.SC2Map"))
    yield game
    game.close()


class Scene:
    """Units around an open spot, which do nothing by themselves."""

    def __init__(self, game, *units):
        """units: type, whether it is ours, and how far east of the middle it stands."""
        self.game = game
        self.place = next(p for p in game.places(1) if p.kind == "open")
        self.x, self.y = self.place.ends[0]
        old = [u.tag for u in game.units if u.alliance in (1, 4)]
        if old:
            game.run(game.client.debug_kill_unit(old))
        self.step(8)
        for kind, ours, x in units:
            game.run(game.client.debug_create_unit([(kind, 1, Point2((self.x + x, self.y)), 1 if ours else 2)]))
        self.step(4)
        living = [u for u in game.units if u.alliance in (1, 4)]
        self.units = [
            min(
                (u for u in living if u.unit_type == kind.value and (u.alliance == 1) == ours),
                key=lambda u: abs(u.pos.x - self.x - x),
            ).tag
            for kind, ours, x in units
        ]
        for tag, (kind, _, _) in zip(self.units, units):
            if kind not in (U.SIEGETANKSIEGED, U.WIDOWMINEBURROWED):  # it stands anyway, and the game refuses
                self.order(tag, AbilityId.HOLDPOSITION_HOLD.value)
        self.debug(debug_pb2.DebugCommand(unit_value=debug_pb2.DebugSetUnitValue(
            unit_value=debug_pb2.DebugSetUnitValue.Energy, value=200, unit_tag=self.units[0])))
        self.step(4)

    def debug(self, command):
        self.game.run(self.game.client._execute(debug=sc2api_pb2.RequestDebug(debug=[command])))

    def step(self, frames=1):
        self.game.run(self.game.client.step(frames))
        self.game.run(self.game._observe())

    def order(self, tag, ability, x=None, target=None):
        order = raw_pb2.ActionRawUnitCommand(unit_tags=[tag], ability_id=ability)
        if x is not None:
            order.target_world_space_pos.x, order.target_world_space_pos.y = self.x + x, self.y
        if target:
            order.target_unit_tag = target
        action = sc2api_pb2.Action(action_raw=raw_pb2.ActionRaw(unit_command=order))
        answer = self.game.run(self.game.client._execute(action=sc2api_pb2.RequestAction(actions=[action])))
        assert list(answer.action.result) == [1]

    def unit(self, number):
        return next((u for u in self.game.units if u.tag == self.units[number]), None)

    def life(self) -> list[float]:
        units = [self.unit(i) for i in range(len(self.units))]
        return [u.health + u.shield if u else 0 for u in units]


def research(game):
    game.run(game.client._execute(debug=sc2api_pb2.RequestDebug(debug=[debug_pb2.DebugCommand(game_state=debug_pb2.upgrade)])))


def test_baneling(game):
    """SCVs do not shoot back and are light, Infestors are not."""
    ability = TABLE["Explosion"]
    scene = Scene(
        game, (U.BANELING, True, 1.5), (U.SCV, False, 0), (U.INFESTOR, False, -1.2), (U.SCV, False, -3.5),
    )
    before = scene.life()
    scene.order(scene.units[0], AbilityId.ATTACK_ATTACK.value, target=scene.units[1])
    for _ in range(30):
        scene.step()
    lost = [a - b for a, b in zip(before, scene.life())]
    print("Baneling: SCV, Infestor and SCV outside lost", lost[1:])
    assert lost[1:] == pytest.approx([ability.damage + ability.light, ability.damage, 0], abs=1)  # Infestors heal


def test_a_tank_changes_form(game):
    """It has its new type long before it can shoot; the input says so until it can."""
    scene = Scene(game, (U.SIEGETANK, True, 0), (U.MARAUDER, False, 12))
    view, seen = View(game.unit_data, game.start_raw), {}
    scene.order(scene.units[0], AbilityId.SIEGEMODE_SIEGEMODE.value)
    for frame in range(1, 81):
        scene.step()
        tank, foe = scene.unit(0), scene.unit(1)
        inputs, _ = game.run(view.observe(game.client, game.observation, [tank], [attack_the_enemy([foe])]))
        seen[frame] = tank.unit_type, inputs[0, INPUTS.index("unit.changing")]
    print("Siege Tank: type and changing by frame", seen)
    assert seen[5] == (U.SIEGETANK.value, 1) and seen[40] == (U.SIEGETANKSIEGED.value, 1) and seen[80][1] == 0
    changed = max(frame for frame, (_, changing) in seen.items() if changing)
    assert abs(changed - TABLE["Siege"].duration) <= 2


@pytest.mark.parametrize("name, kind", [
    ("Siege", U.SIEGETANK), ("Unsiege", U.SIEGETANKSIEGED), ("Burrow", U.WIDOWMINE), ("Unburrow", U.WIDOWMINEBURROWED),
])
def test_how_long_a_change_of_form_takes(game, name, kind):
    """Without upgrades, as in our fights. With those of the tech tree some take half as long."""
    scene = Scene(game, (kind, True, 0))
    if name == "Unburrow":
        scene.step(60)  # it may still be on its way down
    scene.order(scene.units[0], TABLE[name].order)
    last = 0
    for frame in range(1, 101):
        scene.step()
        if any(o.ability_id == TABLE[name].order for o in scene.unit(0).orders):
            last = frame
    print(name, "takes", last, "frames")
    assert abs(last - TABLE[name].duration) <= 3


def test_hellions_and_hellbats_change_form(game):
    """In a fight as we stage it, there and back. The Armory that it takes stands far away."""
    game.stage({"Hellion": 2}, {"Overseer": 1}, game.places(1)[0], 1, 0)
    view, end, tags = View(game.unit_data, game.start_raw), game.places(1)[0].ends[1], set(game.ours)

    def look():
        ours = [u for u in game.units if u.tag in tags]
        return ours, *game.run(view.observe(game.client, game.observation, ours, [Mission("attack", end, 2)] * 2))

    armory, = [u for u in game.units if u.unit_type == U.ARMORY.value]
    away = [math.dist((armory.pos.x, armory.pos.y), e) for e in game.places(1)[0].ends]
    print("Armory away from the ends", np.round(away))
    assert min(away) > 40

    for ability in (TABLE["To Hellbat"], TABLE["To Hellion"]):
        ours, _, allowed = look()
        assert allowed[:, USE].all() and {u.unit_type for u in ours} == set(ability.users)
        actions = [sc2api_pb2.Action(action_raw=raw_pb2.ActionRaw(unit_command=o)) for o in view.orders([USE, USE])]
        game.run(game.client._execute(action=sc2api_pb2.RequestAction(actions=actions)))
        changing = []
        for _ in range(100):
            game.run(game.client.step(1))
            game.run(game._observe())
            _, inputs, allowed = look()
            now = inputs[:, INPUTS.index("unit.changing")] > 0
            assert not allowed[now, KEEP + 1 :].any()
            changing.append(now)
        frames = np.sum(changing, axis=0)
        print(ability.name, "changing for", frames, "frames")
        assert (abs(frames - ability.duration) <= 2).all() and not changing[-1].any()


@pytest.mark.parametrize("name, healer, hurt", [("Heal", U.MEDIVAC, U.MARAUDER), ("Repair", U.SCV, U.SIEGETANK)])
def test_healing_is_our_choice(game, name, healer, hurt):
    """Nothing is healed by itself, and it is when we say so, from any distance."""
    scene = Scene(game, (healer, True, 0), (hurt, True, 8), (U.OVERLORD, False, 20))
    game.run(game.client._execute(debug=sc2api_pb2.RequestDebug(debug=[
        debug_pb2.DebugCommand(game_state=debug_pb2.all_resources),
        debug_pb2.DebugCommand(unit_value=debug_pb2.DebugSetUnitValue(
            unit_value=debug_pb2.DebugSetUnitValue.Life, value=40, unit_tag=scene.units[1]))])))
    scene.step(2)
    view, life = View(game.unit_data, game.start_raw), []
    ally = USE + 1 + ENEMIES

    def look():
        us, them = [scene.unit(0), scene.unit(1)], [scene.unit(2)]
        return game.run(view.observe(game.client, game.observation, us, [attack_the_enemy(them)] * 2))

    look()
    scene.order(scene.units[0], AbilityId.STOP_STOP.value)
    scene.step(60)
    life.append(scene.unit(1).health)
    _, allowed = look()
    assert allowed[0, ally]
    scene.order(scene.units[0], view.orders([ally, KEEP])[0].ability_id, target=scene.units[1])
    scene.step(100)
    inputs, _ = look()
    life.append(scene.unit(1).health)
    print(name, "left alone and told to:", life, "active", inputs[0, INPUTS.index("abilities1.active")])
    assert life[0] == pytest.approx(40, abs=1) and life[1] > 50 and inputs[0, INPUTS.index("abilities1.active")] == 1


@pytest.mark.parametrize("game_heals", [True, False])
def test_in_lessons_the_game_heals_only_when_it_is_told_to(game, game_heals):
    fight = army_test.Fight({"Marine": 1, "Medivac": 1, "SiegeTank": 1}, {"Zergling": 1}, "Zerg")
    env = ArmyEnv({"a": fight}, [Path("/maps/PylonAIE_v4.SC2Map")], seats=3, game=game, game_heals=game_heals)
    env.reset(seed=0)
    marine, tank = (next(t for t, u in game.ours.items() if u.unit_type == kind.value) for kind in (U.MARINE, U.SIEGETANK))
    game.run(game.client._execute(debug=sc2api_pb2.RequestDebug(debug=[
        debug_pb2.DebugCommand(unit_value=debug_pb2.DebugSetUnitValue(
            unit_value=debug_pb2.DebugSetUnitValue.Life, value=life, unit_tag=tag)) for tag, life in ((marine, 10), (tank, 90))])))
    health = []
    for _ in range(8):
        env.step([KEEP] * 3)
        health.append((game.ours[marine].health, game.ours[tank].health, game.ours[tank].unit_type))
    print("Marine, Tank:", health)
    assert (health[-1][0] > 15) == game_heals and health[-1][1:] == (90, U.SIEGETANK.value)


def test_pick_up_and_drop(game):
    """Units inside live, but see and do nothing. They die with their Medivac."""
    game.stage({"Medivac": 1, "Marine": 2}, {"Marine": 1}, game.places(1)[0], 1, 0)
    view, foe = View(game.unit_data, game.start_raw), next(iter(game.theirs))
    game.run(game.client.debug_kill_unit([foe]))
    own = [USE + 2 * AIMS]
    take = range(own[0] + 1 + ENEMIES, own[0] + AIMS)

    def look():
        us = sorted(game.outside.values(), key=lambda u: u.unit_type != U.MEDIVAC.value)
        inputs, allowed = game.run(view.observe(game.client, game.observation, us, [Mission("attack", (90, 90), 1)] * len(us)))
        return len(us), inputs, allowed

    def until(done, actions):
        for _ in range(60):
            n, _, allowed = look()
            if done():
                return
            action = next((a for a in actions if allowed[0, a]), KEEP)
            game.step(view.orders([action] + [KEEP] * (n - 1)))
        raise AssertionError((game.inside, len(game.ours)))

    until(lambda: len(game.inside) == 2, take)
    n, inputs, allowed = look()
    print("Inside:", len(game.inside), "alive:", game.armies(), "cargo", inputs[0, INPUTS.index("unit.cargo")])
    assert n == 1 and len(game.ours) == 3 and allowed[0, own[0]] and inputs[0, INPUTS.index("unit.cargo")] == 0.25
    assert [inputs[0, INPUTS.index(f"allies{k}.{name}")] for k in (1, 2, 3) for name in ("inside", "health_share")] == [1, 1, 1, 1, 0, 0]
    until(lambda: not game.inside, own)
    assert len(game.outside) == 3 and game.armies()[0] == {"Medivac": 1, "Marine": 2}
    until(lambda: len(game.inside) == 1, take)
    game.run(game.client.debug_kill_unit([t for t, u in game.ours.items() if u.unit_type == U.MEDIVAC.value]))
    game.step([])
    assert game.armies()[0] == {"Marine": 1} and not game.inside


def test_snipe_and_emp(game):
    snipe, emp = TABLE["Snipe"], TABLE["EMP"]
    for ability, target, action in ((snipe, U.ULTRALISK, USE + 1), (emp, U.ARCHON, USE + AIMS + 1)):
        scene = Scene(game, (U.GHOST, True, 0), (target, False, 8))
        view, foe = View(game.unit_data, game.start_raw), scene.unit(1)
        _, allowed = game.run(view.observe(
            game.client, game.observation, [scene.unit(0)], [attack_the_enemy([foe])]))
        assert allowed[0, action]
        order = view.orders([action])[0]
        energy, before, drops = scene.unit(0).energy, (foe.health, foe.shield), []
        if ability is snipe:
            scene.order(scene.units[0], order.ability_id, target=order.target_unit_tag)
        else:
            scene.order(scene.units[0], order.ability_id, x=8)
        for _ in range(45):
            scene.step()
            now = scene.unit(1).health, scene.unit(1).shield
            drops.append((round(before[0] - now[0]), round(before[1] - now[1])))
            before = now
        spent = energy - scene.unit(0).energy
        print(ability.name, "energy", round(spent, 1), "largest losses at once", max(drops), max(d[1] for d in drops))
        assert abs(spent - ability.energy) < 3
        assert max(drops)[0] == ability.damage if ability is snipe else max(d[1] for d in drops) == ability.shields


def test_boost(game):
    boost, scene = TABLE["Boost"], Scene(game, (U.MEDIVAC, True, 0))
    query = query_pb2.RequestQuery(abilities=[query_pb2.RequestQueryAvailableAbilities(unit_tag=scene.units[0])])
    scene.order(scene.units[0], AbilityId.MOVE_MOVE.value, x=60)
    scene.step(24)
    scene.order(scene.units[0], boost.order)
    active, ready, paces, before = 0, None, [], scene.unit(0).pos.x
    for frame in range(1, 340):
        scene.step()
        now = scene.unit(0)
        active += boost.buff in now.buff_ids
        if frame <= 100:
            paces.append(now.pos.x - before)
        before = now.pos.x
        if frame > 1 and ready is None:
            offered = game.run(game.client._execute(query=query)).query.abilities[0].abilities
            ready = frame if boost.order in {a.ability_id for a in offered} else None
    pace = max(paces) * 16
    print("Boost: active", active, "ready again after", ready, "speed", pace)
    assert abs(active - boost.duration) <= 2 and abs(ready - boost.cooldown) <= 2
    assert pace == pytest.approx(2.5 * 1.7, abs=0.1)


def test_an_enemy_cyclone_locks_on_to_us(game):
    scene = Scene(game, (U.MARAUDER, True, 0), (U.CYCLONE, False, 6))
    view, seen = View(game.unit_data, game.start_raw), []
    scene.order(scene.units[1], AbilityId.ATTACK_ATTACK.value, x=0)
    for _ in range(12):
        scene.step(4)
        if scene.unit(0) and scene.unit(1):
            us, them = [scene.unit(0)], [scene.unit(1)]
            inputs, _ = game.run(view.observe(game.client, game.observation, us, [attack_the_enemy(them)]))
            seen.append(float(inputs[0, INPUTS.index("unit.locked")]))
    print("Locked by an enemy Cyclone:", seen)
    assert 1 in seen


def test_lock_on(game):
    """The lock shows on its target. The Cyclone walks up first: one that stands locks on by itself."""
    lock, scene = TABLE["Lock On"], Scene(game, (U.CYCLONE, True, 0), (U.ULTRALISK, False, 14))
    view = View(game.unit_data, game.start_raw)

    def look():
        us, them = [scene.unit(0)], [scene.unit(1)]
        return game.run(view.observe(game.client, game.observation, us, [attack_the_enemy(them)]))

    _, allowed = look()
    assert allowed[0, USE] == 0 and not allowed[0, USE + 1]  # too far
    scene.order(scene.units[0], AbilityId.MOVE_MOVE.value, x=14)
    for _ in range(100):
        scene.step()
        _, allowed = look()
        if allowed[0, USE + 1]:
            break
    assert allowed[0, USE + 1]
    scene.order(scene.units[0], view.orders([USE + 1])[0].ability_id, target=scene.units[1])
    active = []
    for frame in range(1, 60):
        scene.step()
        if frame % 4 == 0:
            inputs, allowed = look()
            active.append((frame, bool(inputs[0, INPUTS.index("abilities1.active")]), bool(allowed[0, USE + 1])))
    print("Lock On: frame, active, allowed", active)
    assert any(a for _, a, _ in active) and not any(a and can for _, a, can in active)


@pytest.mark.parametrize("what", ["all kinds of orders", "walk away"])
def test_what_ends_a_lock(game, what):
    """Our orders, given every 4 frames, do not. Being too far away does, and else it runs out."""
    lock, scene = TABLE["Lock On"], Scene(game, (U.CYCLONE, True, 0), (U.ULTRALISK, False, 16))
    view, locked = View(game.unit_data, game.start_raw), []

    def look():
        us, them = [scene.unit(0)], [scene.unit(1)]
        scene.debug(debug_pb2.DebugCommand(unit_value=debug_pb2.DebugSetUnitValue(
            unit_value=debug_pb2.DebugSetUnitValue.Life, value=500, unit_tag=them[0].tag)))  # it lives longer than the lock
        gap = math.dist((us[0].pos.x, us[0].pos.y), (them[0].pos.x, them[0].pos.y)) - us[0].radius - them[0].radius
        return gap, *game.run(view.observe(game.client, game.observation, us, [attack_the_enemy(them)]))

    scene.order(scene.units[0], AbilityId.MOVE_MOVE.value, x=16)
    west, orders = STEPS + 4, itertools.cycle([KEEP, ATTACK_MOVE, STEPS + 2, ATTACK_ENEMY, STEPS + 6, ATTACK_PLACE])
    for number in range(130):
        gap, inputs, allowed = look()
        active = bool(inputs[0, INPUTS.index("abilities1.active")])
        assert active == (lock.buff in scene.unit(1).buff_ids)
        locked.append((active, gap))
        began = any(a for a, _ in locked)
        if began and not active:
            break
        action = USE + 1 if not began else west if what == "walk away" else next(orders)
        if allowed[0, action]:
            actions = [sc2api_pb2.Action(action_raw=raw_pb2.ActionRaw(unit_command=o)) for o in view.orders([action])]
            game.run(game.client._execute(action=sc2api_pb2.RequestAction(actions=actions)))
        scene.step(4)
    frames, last = 4 * sum(a for a, _ in locked), max(g for a, g in locked if a)
    print(what, "locked for", frames, "frames, farthest while locked", round(last, 1), "ended at", round(gap, 1))
    if what == "walk away":
        assert frames < 150 and 14 < gap < 16
    else:
        assert abs(frames - lock.duration) <= 6


def play(game, ours, theirs, decisions, act, place=None, side=1):
    """A fight in which `act` picks the actions. The time to observe, to give orders, and to step, by decision."""
    game.stage(ours, theirs, place or game.places(1)[0], side, 0)
    view, enemy = View(game.unit_data, game.start_raw), battle.AttackMove(game.types)
    times, results = [], []
    rng = np.random.default_rng(0)
    while game.ours and game.theirs and len(times) < decisions:
        us, them = list(game.outside.values()), list(game.theirs.values())
        t0 = time.perf_counter()
        missions = [attack_the_enemy(them)] * len(us)
        inputs, allowed = game.run(view.observe(game.client, game.observation, us, missions))
        t1 = time.perf_counter()
        assert np.isfinite(inputs).all() and allowed[:, KEEP].all()
        orders = view.orders(act(inputs, allowed, rng))
        t2 = time.perf_counter()
        orders += enemy(them, us)
        actions = [sc2api_pb2.Action(action_raw=raw_pb2.ActionRaw(unit_command=o)) for o in orders]
        if actions:
            sent = game.run(game.client._execute(action=sc2api_pb2.RequestAction(actions=actions)))
            results += list(sent.action.result)
        game.step([])
        times.append((t1 - t0, t2 - t1, time.perf_counter() - t2))
    return np.array(times) * 1000, results


def at_random(inputs, allowed, rng):
    return [rng.choice(np.flatnonzero(row)) for row in allowed]


@pytest.mark.parametrize("kinds", [
    ({"Marine": 10}, {"Zergling": 20}), ({"Marine": 10, "Marauder": 10}, {"Zealot": 8, "Stalker": 6}),
    ({"Marine": 30, "Marauder": 10}, {"Zergling": 40, "Roach": 8}),
    ({"SiegeTank": 4, "Marine": 8}, {"Roach": 12}), ({"Cyclone": 5}, {"Roach": 10}),
    ({"Marine": 10, "Medivac": 2}, {"Zergling": 14}), ({"SiegeTank": 3, "SCV": 6}, {"Roach": 8}),
    ({"WidowMine": 5, "Marine": 6}, {"Roach": 8}), ({"Ghost": 5}, {"Zealot": 5, "Immortal": 1}),
    ({"Hellion": 4, "HellionTank": 4}, {"Zergling": 20}),
])
def test_allowed_actions_are_accepted(game, kinds):
    times, results = play(game, *kinds, 150, at_random)
    refused = sum(r != 1 for r in results)
    print(kinds, len(times), "decisions: observe, orders, step in ms", np.median(times, axis=0).round(2),
          "first ten observe", np.median(times[:10], axis=0)[0].round(2), "slowest", times[:, 0].max().round(1),
          "refused", refused, "of", len(results), {r for r in results if r != 1})
    assert refused <= 0.02 * len(results)


def test_a_detector_goes_with_its_army(game):
    """Else it would stay where it began, as the game refuses to let it attack-move."""
    game.stage({"Marine": 1}, {"Zealot": 3, "Overseer": 1}, game.places(1)[0], 1, 0)
    enemy, apart = battle.AttackMove(game.types), []
    while not game.over and len(apart) < 40:
        them = list(game.theirs.values())
        game.step(enemy(them, list(game.ours.values())))
        at = {game.types.name[u.unit_type]: (u.pos.x, u.pos.y) for u in game.theirs.values()}
        if len(at) == 2:
            apart.append(round(math.dist(*at.values()), 1))
    print("Overseer from a Zealot:", apart)  # it is slower than they are
    assert max(apart) < 8 and len(apart) > 10


def test_the_inputs_and_actions_are_enough_to_kite(game):
    """Attack-moving wins 11% of these fights, the script focus-fire all."""
    won = []
    for place in game.places(3):
        for side in (1, 2):
            play(game, {"Marine": 10}, {"Zergling": 20}, 672, kite, place, side)
            won.append(len(game.ours) * (not game.theirs))
    print("Marines left after kiting 20 Zerglings:", won)
    assert sum(w > 0 for w in won) >= 0.8 * len(won)


# Researching everything lasts for the rest of the game, so these come last

def test_every_ability_of_our_units_has_a_row(game):
    research(game)
    data = game.run(game.client._execute(data=sc2api_pb2.RequestData(ability_id=True))).data.abilities
    names = {a.ability_id: a.friendly_name for a in data}
    missing = {}
    for name in {name for fight in army_test.FIGHTS.values() for name in fight.ours} | {"SiegeTank", "SiegeTankSieged", "Cyclone", "Medivac", "WidowMine", "WidowMineBurrowed", "Ghost"}:
        kind = U(game.types.number[name])
        scene = Scene(game, (kind, True, 0))
        if name in battle.ARMORY:  # the game offers their change of form only to an army that has one
            game.run(game.client.debug_create_unit([(U.ARMORY, 1, game._far_from(scene.place), 1)]))
            scene.step(8)
        query = query_pb2.RequestQuery(abilities=[query_pb2.RequestQueryAvailableAbilities(unit_tag=scene.units[0])])
        offered = {a.ability_id for a in game.run(game.client._execute(query=query)).query.abilities[0].abilities}
        rows = {a.order for a in abilities.of(kind.value)}
        assert rows <= offered, name
        missing |= {(name, i): names[i] for i in offered - rows - abilities.PLAIN - abilities.LEFT_OUT}
    assert not missing


@pytest.mark.parametrize("name, kind", [("Stimpack (Marine)", U.MARINE), ("Stimpack (Marauder)", U.MARAUDER)])
def test_stimpack(game, name, kind):
    research(game)
    stim, scene = TABLE[name], Scene(game, (kind, True, 0))
    before, us = scene.life()[0], [scene.unit(0)]
    view = View(game.unit_data, game.start_raw)
    _, allowed = game.run(view.observe(game.client, game.observation, us, [Mission("attack", (90, 90), 1)]))
    assert allowed[0, USE]
    scene.order(scene.units[0], view.orders([USE])[0].ability_id)
    active = 0
    for _ in range(260):
        scene.step()
        active += stim.buff in scene.unit(0).buff_ids
    print(name, "cost", before - scene.life()[0], "active", active)
    assert before - scene.life()[0] == stim.health and abs(active - stim.duration) <= 2


def on_the_ground(ability):
    if ability.thrown:
        return lambda raw: any(u.unit_type == ability.thrown for u in raw.units)
    return lambda raw: any(e.effect_id == ability.effect for e in raw.effects)


@pytest.mark.parametrize("name, kind", [
    ("Psionic Storm", U.HIGHTEMPLAR), ("Corrosive Bile", U.RAVAGER), ("KD8 Charge", U.REAPER),
])
def test_thrown_on_the_ground(game, name, kind):
    """On a unit of our own, which nobody shoots at. The circle has to touch its body, 0.625 wide."""
    research(game)
    ability = TABLE[name]
    assert ability.hurts_friends
    for off, hurt in ((0, True), (ability.radius + 0.5, True), (ability.radius + 0.8, False)):
        scene = Scene(game, (kind, True, ability.range - 1.5), (U.HELLION, True, 0))
        start, there = scene.life()[1], scene.unit(1).pos.x - scene.x
        scene.order(scene.units[0], ability.order, x=there - off)
        seen, hits, life = [], [], [start]
        for frame in range(140):
            scene.step()
            life.append(scene.life()[1])
            if on_the_ground(ability)(scene.game.observation.raw_data):
                seen.append(frame)
            if life[-1] < life[-2]:
                hits.append(frame)
        print(name, off, "seen", seen[0], "to", seen[-1], "hits", hits[:1], hits[-1:], "lost", start - min(life))
        assert bool(hits) == hurt
        if hurt and not off:
            assert start - min(life) == pytest.approx(ability.damage, abs=1)
            assert abs(hits[0] - seen[0] - ability.delay) <= 2
            assert abs(max(hits[-1], seen[-1]) - seen[0] - ability.delay - ability.duration) <= 3


def test_units_that_defend_are_told_so_and_the_result_says_if_they_did(game):
    place, seen = game.places(1)[0], []
    policy = ModelPolicy(game, "step-back", fog=True)
    predict = policy.model.predict
    policy.model.predict = lambda rows, **options: seen.append(rows) or predict(rows, **options)
    for defends in (True, False):
        seen.clear()
        game.stage({"Marine": 3}, {"Zealot": 1}, place, 1, 0, defends=defends, limit=200)
        result = game.fight(policy, battle.SCRIPTS["wait"](game.types))
        names = "mission.defend", "mission.attack", "mission.way"
        told = np.concatenate(seen)[:, [INPUTS.index(name) for name in names]]
        assert (result["end"], result["frames"], result.get("held")) == ("time", 200, True if defends else None)
        assert (told[:, 0] == defends).all() and (told[:, 1] != defends).all() and (told[:, 2] == 0).all() == defends
    game.stage({"Marine": 1}, {"Zealot": 1}, place, 1, 0)
    assert game.told is None and game.limit == battle.TIME_LIMIT
