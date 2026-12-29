"""Raids, without the game: the script that commands workers and defenders, the end, and the net value."""
import asyncio
import math
from types import SimpleNamespace

import numpy as np
import pytest
from sc2.ids.ability_id import AbilityId

import battle
import policy
import raid_test
import raids
from army_test import FIGHTS
from missions import Mission, TurnBack
from raid_test import RAIDS, Raid
from raids import ALARM, CALM, OUTSIDE, SECOND, THERE, Base, Defence, RaidGame, Start, mineral_line, refuges_around, starts_of
from battlefield import Ground, Place
from view import ATTACK_PLACE, INPUTS, MOVE_PLACE, N_ACTIONS, N_INPUTS

REAPER, SCV, MARINE, FIELD, HALL, BUNKER = 49, 45, 48, 341, 18, 24
TYPES = battle.UnitTypes.__new__(battle.UnitTypes)
TYPES.name = {REAPER: "Reaper", SCV: "SCV", MARINE: "Marine", FIELD: "MineralField", HALL: "CommandCenter", BUNKER: "Bunker"}
TYPES.value = {"Reaper": 100, "SCV": 50, "Marine": 50, "CommandCenter": 400, "Bunker": 100}
TYPES.structures = {HALL, BUNKER}
GUN = battle.Weapon(5, 6, 13.8, ground=True, air=True)
TYPES.weapons = {REAPER: [GUN], MARINE: [GUN], SCV: [GUN], HALL: [], BUNKER: [], FIELD: []}
GATHER, MOVE, ATTACK = AbilityId.HARVEST_GATHER_SCV.value, AbilityId.MOVE_MOVE.value, AbilityId.ATTACK_ATTACK.value
PLACE = Place("1 base", "base", ((0, 0), (30, 0)), (("hall", (0.0, 0.0)),))
BASE = Base(PLACE, (0.0, 4.0), ((0.0, -8.0), (8.0, 0.0)), ())


def unit(tag, x, y, kind=SCV, order=None):
    orders = [SimpleNamespace(ability_id=order)] if order else []
    return SimpleNamespace(tag=tag, unit_type=kind, pos=SimpleNamespace(x=x, y=y), orders=orders, passengers=[], alliance=1)


def defence(*units, runs=True):
    player = Defence(runs)
    player.types, player.base, player.race, player.frame, player.start_frame = TYPES, BASE, "Terran", 0, 0
    player.seen, player.refuge, player.near, player.idle, player.decisions, player.ours, player.posts = None, None, None, 0.0, 0, {}, {}
    player.join_in({u.tag: u for u in units})
    player.units = [*units, unit(90, 0, 7, FIELD), unit(91, 1, 7, FIELD), unit(92, 50, 50, FIELD)]
    return player


def told(orders) -> dict:
    return {o.unit_tags[0]: (o.ability_id, o.target_unit_tag or (o.target_world_space_pos.x, o.target_world_space_pos.y)) for o in orders}


def test_workers_that_do_nothing_are_told_to_mine_the_fields_of_their_base():
    player = defence(unit(1, 0, 4), unit(2, 0, 5), unit(3, 0, 5, order=GATHER))
    assert told(player.decide([])) == {1: (GATHER, 90), 2: (GATHER, 91)}
    assert player.idle == pytest.approx(2 * battle.GAME_STEP / SECOND)  # the third one mines


def test_all_workers_run_when_a_raider_is_near_one_and_come_back_when_it_is_calm():
    player = defence(unit(1, 0, 4, order=GATHER), unit(2, 0, -20, order=GATHER))
    assert player.decide([unit(8, 0, 4 + ALARM + 0.1, REAPER)]) == []
    runs = {1: (MOVE, (0, -8)), 2: (MOVE, (0, -8))}  # farther from it than the other
    assert told(player.decide([unit(8, 0, 4 + ALARM - 0.1, REAPER)])) == runs
    for u in player.ours.values():
        u.orders = [SimpleNamespace(ability_id=MOVE)]
    player.frame = int(CALM * SECOND) - 1
    assert GATHER not in {ability for ability, _ in told(player.decide([])).values()}
    player.frame += 2
    assert {ability for ability, _ in told(player.decide([])).values()} == {GATHER}


def test_workers_can_be_told_to_go_on_mining():
    player = defence(unit(1, 0, 4, order=GATHER), runs=False)
    assert player.decide([unit(8, 0, 5, REAPER)]) == []


def test_defenders_attack_the_raider_that_is_seen_and_go_back_when_none_is():
    marine = unit(5, 3, 3, MARINE)
    player = defence(marine, unit(6, 4, 4, MARINE))
    player.units = [u for u in player.units if u.tag != 6]  # it is in a Bunker
    assert told(player.decide([unit(8, 20, 0, REAPER), unit(9, 9, 0, REAPER)])) == {5: (ATTACK, (9, 0))}
    marine.pos.x, player.decisions = 9, 0
    assert told(player.decide([])) == {5: (ATTACK, (3, 3))}


def test_the_help_joins_the_defence():
    player = defence(unit(1, 0, 4, order=GATHER))
    player.join_in({7: unit(7, 15, 0, MARINE)})
    player.units.append(player.ours[7])
    assert told(player.decide([unit(8, 30, 0, REAPER)])) == {7: (ATTACK, (30, 0))}


def raid(ours, came, theirs, frames=100, been_there=True, broken=(), hunted=0):
    """The end of a raid by 4 Reapers. ours: where the living ones are. hunted: the last frame at which one was inside or seen."""
    game = RaidGame()
    game.loop.close()
    game.types, game.base, game.raid, game.limit = TYPES, BASE, RAIDS["reapers-nobody"], 1344
    game.start_frame, game.frame, game.been_there, game.helped = 0, frames, been_there, None
    game.ours = {k: unit(k, x, y, REAPER) for k, (x, y) in enumerate(ours)}
    game.came, game.theirs = came, {tag: None for tag in theirs}
    game.broken = {k: unit(k, 0, 0, kind) for k, kind in enumerate(broken)}
    game.second, game.hunted = SimpleNamespace(idle=12.0, seen=None, units=[]), hunted
    game.course, game.lost_before_help = raids.Course(TYPES), 0
    return game


CAME = {1: "SCV", 2: "SCV", 3: "SCV", 4: "Marine"}


def test_when_a_raid_ends():
    far, near = (0, 4 + OUTSIDE + 1), (0, 4 + OUTSIDE - 1)
    assert not raid([far], CAME, CAME, been_there=False).over  # it has just started
    frames = math.ceil(raids.SAFE * SECOND)
    assert not raid([far, far], CAME, CAME, frames=99 + frames, hunted=100).over  # not yet safe
    assert raid([far, far], CAME, CAME, frames=100 + frames, hunted=100)._end() == "out" and raid([], CAME, CAME)._end() == "dead"
    assert raid([near], CAME, CAME, frames=1344, hunted=1344)._end() == "time"
    assert not raid([near], CAME, {}).over  # with everybody dead there are buildings left, and the help


def test_the_net_value():
    far, inside = (0, 40), (0, 4)
    result = raid([far, far, far, inside], CAME, {3: 1}, frames=1344).result()
    # Two workers of 100 and a Marine of 50, less the Reaper that did not get out, for each 100 of 400
    assert (result["destroyed"], result["lost"], result["net_value"]) == (250, 100, 37.5)
    assert (result["workers_killed"], result["got_out"], result["inside_at_end"]) == (2, {"Reaper": 3}, {"Reaper": 1})
    assert raid([far] * 4, CAME, CAME, frames=1344, been_there=False).result()["net_value"] == 0  # it never went in
    assert raid([], CAME, CAME).result()["net_value"] == -100
    assert raid([far] * 4, CAME, CAME, broken=[BUNKER]).result()["net_value"] == 25


def test_the_mineral_line_is_between_the_town_hall_and_the_minerals():
    assert mineral_line((10, 10), [(10, 17), (8, 17), (12, 17)]) == pytest.approx([10, 14.2])


def test_workers_choose_where_to_run_again_only_when_they_are_there():
    player = defence(unit(1, 0, 4, order=GATHER))
    spots = []
    for raider, worker in (((0, 6), (0, 4)), ((0, -7), (2, 0)), ((0, -7), (0, -6))):
        player.ours[1].pos.x, player.ours[1].pos.y = worker
        player.decide([unit(8, *raider, REAPER)])
        spots.append(player.refuge)
    assert spots == [(0, -8), (0, -8), (8, 0)]


def test_refuges_are_where_units_can_stand():
    walkable = np.ones((40, 40), dtype=bool)
    walkable[:, 25:] = False
    height = np.zeros((40, 40))
    height[:15] = 2
    spots = refuges_around((20.5, 20.5), Ground(walkable, height))
    assert [(round(x), round(y)) for x, y in spots] == [(20, 28), (15, 26), (12, 20)]


def base_with(*ways):
    return Base(PLACE, BASE.line, BASE.refuges, tuple(Start((walk, jump), walk, jump) for walk, jump in ways))


def test_starts_near_and_far_and_one_with_a_jump_only_for_reapers():
    chosen = lambda base, kind, number: [(way, jump, s and s.spot) for way, jump, s in starts_of(RAIDS[kind], base, number, 0)]
    both = base_with((25, 25), (40, 40), (60, 25), (70, 40))
    assert chosen(both, "reapers-queen", 0) == [("near", False, (25, 25)), ("far", True, (70, 40))]
    assert chosen(both, "reapers-queen", 1) == [("near", True, (60, 25)), ("far", False, (40, 40))]
    assert chosen(both, "hellions-stalkers", 1) == [("near", False, (25, 25)), ("far", False, (40, 40))]
    one = base_with((25, 25), (40, 40), (60, 25))
    assert [chosen(one, "reapers-queen", n)[0][1] for n in (0, 1)] == [True, True]
    none = base_with((25, 25), (40, 40), (47, 40))  # the last saves too little
    assert none.far_jumps == () and [jump for _, jump, _ in chosen(none, "reapers-queen", 0)] == [False, False]
    assert starts_of(RAIDS["reapers-queen"], base_with((25, 25)), 0, 0)[1] == ("far", False, None)


def test_the_size_of_the_defence():
    bigger = Raid({"Reaper": 4}, {"Queen": 1, "SpineCrawler": 1}, {"Roach": 4}, "Zerg").sized(1.5)
    assert (bigger.theirs, bigger.help) == ({"Queen": 2, "SpineCrawler": 1}, {"Roach": 6})
    assert RAIDS["reapers-queen"].sized(1, 7) == Raid({"Reaper": 7}, {"Queen": 1}, {"Zergling": 8}, "Zerg")
    assert RAIDS["reapers-queen"].sized(0.25).theirs == {"Queen": 1}
    assert all(raid.sized(1) == raid for raid in RAIDS.values())


def test_the_table_of_raids():
    assert len({raid.name for raid in RAIDS.values()}) == len(RAIDS) == 9
    assert sum(raid.better_not for raid in RAIDS.values()) == 2
    assert sum(not raid.better_not and not raid.only_reported for raid in RAIDS.values()) == 6
    names = {name for fight in FIGHTS.values() for name in (*fight.ours, *fight.theirs)} | {"Queen", *raid_test.STATIC}
    assert all({*raid.ours, *raid.theirs, *raid.help} <= names for raid in RAIDS.values())
    assert THERE < OUTSIDE < raids.NEAR[0]


def test_the_table_of_results():
    line = {"raid": "reapers-nobody", "jump": False, "got_out": {"Reaper": 2}, "workers_killed": 3, "met_workers": True, "factor": 1, "raiders": 4, "help_came": True}
    text = raid_test.table([line | {"net_value": v} for v in (10, 30)] + [line | {"net_value": 5, "jump": True}])
    assert "+20 (+0 to +40)" in text and "50%" in text and "reapers-nobody, jump" in text


def test_when_the_raiders_are_called_back():
    never, late, strong = TurnBack(), TurnBack(after=15), TurnBack(share=1)
    assert never.why(60, ours=100, theirs=900) is None
    assert [late.why(seconds, 100, 900) for seconds in (None, 14.9, 15)] == [None, None, "time"]  # None: they saw nobody yet
    assert [strong.why(60, 400, theirs) for theirs in (400, 401)] == [None, "defenders"]
    assert TurnBack(15, 1).why(20, 100, 101) == "defenders" and TurnBack(15, 1).why(20, 100, 0) == "time"


def commanded(turn_back, ours=((0, 4),) * 4):
    """A raid by Reapers of 100 each that started at 0, 40. see: what its units see in a frame, and who dies in sight."""
    game = raid(ours, CAME, CAME, frames=0)
    game.told, game.home, game.turn_back = Mission("raid", (0.0, 4.0), THERE), Mission("retreat", (0.0, 40.0), raids.HOME), turn_back
    game.recall = raids.Recall(turn_back)

    def see(frame, *enemies, dead=()):
        game.frame, game.dead = frame, set(dead)
        game.units = [SimpleNamespace(tag=tag, unit_type=kind, alliance=4, display_type=shown) for tag, kind, shown in enemies]
        game._command()
        return game.told.kind

    return game, see


def test_they_are_called_back_once_and_for_good():
    game, see = commanded(TurnBack(after=10))
    assert see(0) == see(400) == "raid"  # no enemy yet
    assert see(448, (1, SCV, 1)) == see(448 + 223) == "raid"
    assert see(448 + 224) == "retreat" and game.told.place == (0, 40)
    first = game.called
    assert (first["why"], first["at"], first["after"], first["ours"], first["theirs"], first["net_value"]) == ("time", 672, 224, 400, 0, 0)
    assert see(900) == "retreat" and game.called is first


def test_a_commander_counts_only_the_defenders_that_were_seen():
    game, see = commanded(TurnBack(share=1), ours=[(0, 4)])  # a Reaper of 100, Marines of 50
    assert see(4, (1, SCV, 1), (2, SCV, 1), (3, SCV, 1), (4, HALL, 1)) == "raid"  # who cannot fight is no defender
    assert see(8, (5, MARINE, 1), (6, MARINE, 1), (7, MARINE, 2)) == "raid"  # as much as the Reaper, and one out of sight
    assert see(12, (8, MARINE, 1), dead=[5]) == "raid"
    assert see(16, (9, MARINE, 1)) == "retreat"  # those seen before still count
    assert game.called["theirs"] == 150
    assert commanded(TurnBack(share=1), ours=[(0, 4)] * 2)[1](4, (5, BUNKER, 1)) == "retreat"  # 100, and 4 Marines inside


def test_a_raid_that_was_called_back_is_over_once_all_are_out():
    far = (0, 4 + OUTSIDE + 1)
    for called in (None, {"why": "defenders"}):
        game = raid([far, far], CAME, CAME, frames=200, been_there=False)
        game.called = called
        assert game.over == bool(called)
    assert game.result()["called_back"] == {"why": "defenders"} and game.result()["net_value"] == -50


def test_who_is_outside_and_still_hunted_is_not_out(monkeypatch):
    """Called back before they ever went in, with a Stalker on their heels: that is not over, as it once was."""
    game = raid([(0, 40), (0, 40)], CAME, CAME, frames=0, been_there=False)
    game.called, game.dead, game.units = {"why": "defenders"}, set(), []
    game.raid = RAIDS["not-reapers"]
    now = {}

    async def step(self, orders):
        self.frame += battle.GAME_STEP
        self.ours = {k: unit(k, *at, REAPER) for k, at in enumerate(now["ours"])}
        self.second.units = [SimpleNamespace(tag=0, alliance=4, display_type=1 if now["seen"] else 2)]

    monkeypatch.setattr(battle.Game, "_step", step)
    game._distances = lambda: [30.0]

    def play(seconds, ours=((0, 40), (0, 40)), seen=False):
        now.update(ours=ours, seen=seen)
        for _ in range(math.ceil(seconds * SECOND / battle.GAME_STEP)):
            asyncio.run(game._step([]))
        return game.over

    assert not play(20, seen=True) and game.result()["seen_at_end"] == 1
    assert not play(0.2, ours=((0, 5), (0, 40)), seen=True) and game.result()["seen_at_end"] == 0  # that one is inside
    assert not play(raids.SAFE - 0.5)
    assert not play(0.2, seen=True)  # seen again, and it counts from the start
    assert not play(raids.SAFE - 0.5) and not play(0.2, ours=((0, 40), (0, 4 + OUTSIDE - 1)))  # one is inside again
    assert not play(raids.SAFE - 0.5)
    assert play(0.7) and game._end() == "out" and game.result()["died_outside"] == 0


def test_who_dies_outside_is_counted(monkeypatch):
    game = raid([(0, 40), (0, 10), (0, 30)], CAME, CAME)
    game.dead, game.units, game.recall = set(), [], raids.Recall()

    async def step(self, orders):
        self.ours = {2: self.ours[2]}

    monkeypatch.setattr(battle.Game, "_step", step)
    asyncio.run(game._step([]))
    assert game.result()["died_outside"] == 1  # the one at 40, and not the one inside


def test_the_references_walk_back_at_once_when_they_are_called():
    game = SimpleNamespace(told=Mission("raid", (0.0, 4.0), 8.0))
    for name in raids.SCRIPTS:
        game.told = Mission("raid", (0.0, 4.0), 8.0)
        script = raids.SCRIPTS[name](game)
        script.reset()
        script([unit(1, 0, 5, REAPER)], [])
        game.told = Mission("retreat", (0.0, 40.0), 3.0)
        assert told(script([unit(1, 0, 5, REAPER)], [])) == {1: (MOVE, (0, 40))}


def test_the_references_go_to_the_place():
    game = SimpleNamespace(told=Mission("attack", (0.0, 4.0), 8.0))
    ours = [unit(1, 0, 30, REAPER), unit(2, 0, 10, REAPER)]
    for name, hows in (("attack-move", (ATTACK, ATTACK)), ("walk-in", (MOVE, ATTACK))):
        script = raids.SCRIPTS[name](game)
        script.reset()
        assert told(script(ours, [])) == {1: (hows[0], (0, 4)), 2: (hows[1], (0, 4))}
        assert script(ours, []) == []  # not again at once
    assert (*raids.SCRIPTS,) == raid_test.SCRIPTS


def test_the_enemy_notices_when_it_first_sees_a_raider():
    player = defence(unit(1, 0, 4, order=GATHER))
    seen = []
    for frame, raiders in ((4, []), (8, [unit(8, 30, 0, REAPER)]), (12, []), (16, [unit(8, 20, 0, REAPER)])):
        player.frame = frame
        player.decide(raiders)
        seen.append(player.seen)
    assert seen == [None, 8, 8, 8]


@pytest.mark.parametrize("kind, options, shown, does", [
    ("raid", {"reach": True, "taught": ["attack", "raid"]}, "raid", MOVE), ("raid", {"reach": True}, "attack", MOVE), ("raid", {}, "raid", ATTACK),
    ("retreat", {"go_back": True, "reach": True}, "retreat", MOVE), ("retreat", {"go_back": True, "hold": True}, "attack", MOVE),
    ("retreat", {}, "retreat", ATTACK), ("attack", {"go_back": True}, "attack", ATTACK),
])
def test_what_a_model_sees_of_its_mission_and_when_its_units_walk(monkeypatch, kind, options, shown, does):
    """The model always says attack-move to the place."""
    saw = []

    class View:
        def __init__(self, *_):
            self.kinds, self.terrain, self.told = {}, None, None

        def reset(self):
            pass

        async def observe(self, client, observation, ours, missions, time_left, hidden):
            self.told = missions
            return inputs(missions[0]), np.ones((1, N_ACTIONS), dtype=bool)

        def with_missions(self, old, missions):
            return inputs(missions[0])

        def orders(self, actions):
            return [MOVE if a == MOVE_PLACE else ATTACK for a in actions]

    def inputs(mission):
        row = np.zeros((1, N_INPUTS), dtype=np.float32)
        row[0, INPUTS.index(f"mission.{mission.kind}")], row[0, INPUTS.index("mission.way")] = 1, 0.5
        return row

    def predict(rows, **_):
        saw.extend(kind for kind in ("attack", "raid", "retreat") if rows[0, INPUTS.index(f"mission.{kind}")])
        return np.array([ATTACK_PLACE]), None

    monkeypatch.setattr(policy, "View", View)
    game = SimpleNamespace(told=Mission(kind, (0.0, 4.0), 8.0), unit_data=None, start_raw=None, client=None, observation=None, time_left=1,
                           theirs={1: unit(1, 0, 0)})
    taught = options.get("taught")
    player = policy.ModelPolicy(game, "raid", **{name: on for name, on in options.items() if name != "taught"})
    player.model = SimpleNamespace(predict=predict, missions=taught)
    player.withheld = set()
    assert asyncio.run(player.decide([None], [SimpleNamespace(pos=SimpleNamespace(x=0, y=0), radius=1)])) == [does]
    assert saw == [shown]


def seen(tag, x, kind, cooldown=0.0, aims=0, ours=False):
    return SimpleNamespace(tag=tag, unit_type=kind, pos=SimpleNamespace(x=x, y=0), radius=0.4, alliance=1 if ours else 4, is_flying=False,
                           display_type=1, weapon_cooldown=cooldown, engaged_target_tag=aims)


def course(*looks):
    """looks: what we see, and who died before it."""
    watch = raids.Course(TYPES)
    for number, (units, dead) in enumerate(looks):
        watch.look(units, dead, 4 * number, 0.0, [])
    return watch


WORKER_NEAR, MARINE_NEAR, HALL_FAR = seen(11, 3, SCV), seen(12, 4, MARINE), seen(13, 9, HALL)


def test_at_whom_a_raider_shoots_when_it_has_the_choice():
    ready, fired = seen(1, 0, REAPER, ours=True), lambda aims: seen(1, 0, REAPER, 17, aims, ours=True)
    everyone = [WORKER_NEAR, MARINE_NEAR, HALL_FAR]
    watch = course(([ready, *everyone], set()), ([fired(12), *everyone], set()), ([fired(12), *everyone], set()))
    assert (watch.shots, watch.choices) == ({"defender": 1}, {"defender": 1})  # it still reloads at the third look
    alone = course(([ready, WORKER_NEAR, HALL_FAR], set()), ([fired(11), WORKER_NEAR, HALL_FAR], set()))
    assert (alone.shots, alone.choices) == ({"worker": 1}, {})  # the building is out of range
    # The worker died of the shot, and it already aims at the Marine
    aiming = seen(1, 0, REAPER, aims=11, ours=True)
    killed = course(([aiming, *everyone], set()), ([fired(12), MARINE_NEAR, HALL_FAR], {11}))
    assert killed.choices == {"worker": 1}


def test_the_best_moment_and_the_time_at_the_mineral_line():
    watch = raids.Course(TYPES)
    for frame, value, distances in ((0, 0, [30, 30]), (224, 50, [THERE, 30]), (448, 25, [1, 2]), (672, 50, [])):
        watch.look([], set(), frame, value, distances)
    result = watch.result()
    assert (result["best_net_value"], result["best_at"], result["unit_seconds_near"]) == (50, 224, 30)


def test_who_is_alive_counts_as_saved_until_the_end():
    game = raid([(0, 40), (0, 4)], CAME, {3: 1})
    assert game._net_value({"Reaper": 2}) == 12.5 and game.result()["net_value"] == -12.5  # one is still inside
    game.course.look([], set(), 50, 12.5, [])
    result = game.result()
    assert (result["best_net_value"], result["best_at"], result["lost_before_help"], result["lost_after_help"]) == (12.5, 50, 0, 2)


def test_raids_to_learn_from(monkeypatch):
    """Without the game: which bases and starts, what our units are told, and what comes back at the end."""
    from pathlib import Path

    import army_env
    import raid_env

    told = {}

    class View:
        kinds, terrain = {}, None

        def __init__(self, *_):
            pass

        def reset(self):
            pass

        async def observe(self, client, observation, ours, missions, time_left, hidden):
            told.update(missions=missions, time_left=time_left, hidden=hidden)
            return np.ones((len(ours), N_INPUTS), np.float32), np.ones((len(ours), N_ACTIONS), bool)

        def orders(self, actions):
            return [f"order {a}" for a in actions]

    class Fake:
        types = SimpleNamespace(name={})
        unit_data = start_raw = client = observation = None
        run = staticmethod(asyncio.run)
        units, time_left = [], 0.75

        def __init__(self):
            self.maps, self.asked, self.staged, self.steps = [], 0, [], []

        def start(self, path, seed, second, hidden_map):
            assert hidden_map and second == "the defence"
            self.maps.append(path.stem)

        def bases(self, count):
            self.asked += 1
            assert count is None
            return [Base(Place(f"base {n}", "base", (), ()), (0.0, 0.0), (), (Start((25.0, 0.0), 25.0, 25.0),) * (n != 5)) for n in range(8)]

        def can_be_built(self, base):
            return base.place.name != "base 6"

        def stage_raid(self, raid, base, start, seed):
            self.staged.append(base.place.name)
            self.told, self.frames = "to raid", 0
            self.ours = self.outside = {1: unit(1, 0, 0), 2: unit(2, 0, 0)}
            self.theirs = {9: unit(9, 5, 5)}
            self.theirs[9].radius = 0.4

        def step(self, orders):
            self.steps.append(orders)
            self.frames += 4
            self.told = "to retreat"

        @property
        def over(self):
            return self.frames >= 8

        def result(self):
            return {"net_value": -20.0, "workers_killed": 1, "called_back": {"why": "defenders"}, "end": "out", "frames": self.frames}

    monkeypatch.setattr(army_env, "View", View)
    game = Fake()
    env = raid_env.RaidEnv({"reapers-queen": RAIDS["reapers-queen"], "hellions-stalkers": RAIDS["hellions-stalkers"]},
                           [Path("m"), Path("n")], seats=3, game=game, second="the defence")
    assert game.turn_back == TurnBack(share=1.0)  # as the test calls them back
    seen, _ = env.reset(seed=0)
    assert seen.any(axis=1).tolist() == [True, True, False] and seen.dtype == np.float32
    assert told["missions"] == ["to raid"] * 2 and told["time_left"] == 0.75
    seen, rewards, over, _, _ = env.step([1, 2, 0])
    assert game.steps == [["order 1", "order 2"]] and not over and told["missions"] == ["to retreat"] * 2
    seen, rewards, over, _, info = env.step([0, 0, 0])
    assert over and not seen.any() and not rewards.any() and (info["won"], info["net_value"], info["decisions"]) == (False, -20, 2)
    env.reset()
    env.resting = True
    assert not env.step([0, 0, 0])[0].any() and len(game.steps) == 2
    kinds = set()
    for _ in range(4 * raid_env.RAIDS_PER_GAME):
        env.reset()
        kinds.add(env.kind)
    # The test has the first 4 bases. Of the others one has no start, and one is blocked
    assert set(game.staged) == {"base 4", "base 7"} and kinds == {"reapers-queen", "hellions-stalkers"}
    assert game.maps == ["m", "n", "m", "n", "m"] and game.asked == 2
