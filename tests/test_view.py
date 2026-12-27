"""What units see and can do, without the game."""
import math
from types import SimpleNamespace

import numpy as np
import pytest
from s2clientprotocol import data_pb2, raw_pb2
from sc2.ids.ability_id import AbilityId

import abilities
import view
from missions import Mission, attack_the_enemy
from terrain import LOOK, NO_WAY, Terrain
from battlefield import Ground
from view import ATTACK_BUILDING, ATTACK_ENEMY, ATTACK_MOVE, ATTACK_PLACE, BLOCKS, INPUTS, KEEP, MOVE_PLACE, STEPS, USE

MARINE, REAPER, ZERGLING, BANELING, DEPOT, SCV, DRONE, TEMPLAR = 48, 49, 105, 9, 19, 45, 104, 75
SIEGED, TANK, CYCLONE, MEDIVAC, MINE, BURROWED, GHOST = 32, 33, 692, 54, 498, 500, 50  # SIEGED: a Siege Tank that stands
STIM, GRENADE = (abilities.of(t)[0] for t in (MARINE, REAPER))
Weapon = data_pb2.Weapon


def kind(number, cost, *weapons, speed=3.0, armor=0, attributes=(data_pb2.Light,), room=1):
    return data_pb2.UnitTypeData(
        unit_id=number, mineral_cost=cost, movement_speed=speed, armor=armor, weapons=weapons, attributes=attributes,
        sight_range=9, cargo_size=room,
    )


KINDS = [
    kind(MARINE, 50, Weapon(type=Weapon.Any, damage=6, attacks=1, range=5, speed=0.61),
         attributes=(data_pb2.Light, data_pb2.Biological)),
    kind(REAPER, 100, Weapon(type=Weapon.Ground, damage=4, attacks=2, range=5, speed=0.79)),
    kind(ZERGLING, 25, Weapon(type=Weapon.Ground, damage=5, attacks=1, range=0.1, speed=0.5)),
    kind(BANELING, 50), kind(SCV, 50), kind(DRONE, 50), kind(TEMPLAR, 200, attributes=(data_pb2.Light, data_pb2.Biological)), kind(MEDIVAC, 200),
    kind(SIEGED, 275, Weapon(type=Weapon.Ground, damage=40, attacks=1, range=13, speed=3), speed=0),
    kind(TANK, 275, Weapon(type=Weapon.Ground, damage=15, attacks=1, range=7, speed=1.04),
         attributes=(data_pb2.Armored, data_pb2.Mechanical), room=4),
    kind(CYCLONE, 250, Weapon(type=Weapon.Any, damage=18, attacks=1, range=5, speed=1)),
    kind(GHOST, 275, Weapon(type=Weapon.Any, damage=10, attacks=1, range=6, speed=1.07)),
    kind(MINE, 100), kind(BURROWED, 100, speed=0),
    kind(DEPOT, 100, armor=1, attributes=(data_pb2.Structure,), speed=0),
]
GROUND = np.zeros((60, 80), dtype=bool)
GROUND[2:-2, 2:-2] = True


def unit(tag, number, x, y, alliance=1, health=45, orders=(), **more):
    more = {"radius": 0.375, "health_max": 45, "display_type": raw_pb2.Visible, "build_progress": 1} | more
    return raw_pb2.Unit(
        tag=tag, unit_type=number, pos={"x": x, "y": y}, alliance=alliance, health=health, orders=orders,
        cloak=raw_pb2.NotCloaked, **more,
    )


def enemy(tag, number, x, y, **more):
    return unit(tag, number, x, y, alliance=4, **more)


def seeing(walkable=GROUND, height=None) -> view.View:
    size = {"x": walkable.shape[1], "y": walkable.shape[0]}
    height = np.zeros(walkable.shape) if height is None else height
    return view.View(KINDS, raw_pb2.StartRaw(
        map_size=size, playable_area={"p0": {"x": 0, "y": 0}, "p1": size},
        pathing_grid={"data": np.packbits(walkable).tobytes()},
        placement_grid={"data": np.packbits(walkable).tobytes()},
        terrain_height={"data": ((height + 16) * 8).astype(np.uint8).tobytes()},
    ))


def look(v, ours, others=(), frame=0, mission=Mission("attack", (60, 30), 3), offered=None, effects=(), dead=()):
    raw = raw_pb2.ObservationRaw(units=[*ours, *others], effects=effects, event={"dead_units": dead})
    missions = mission if isinstance(mission, list) else [mission] * len(ours)
    inputs, allowed = v.build(raw, frame, ours, missions, 1.0, offered or {})
    assert inputs.shape == (len(ours), 437) and allowed.shape == (len(ours), 61)
    assert np.isfinite(inputs).all() and np.abs(inputs).max() <= 3 and allowed[:, KEEP].all()
    return inputs, allowed


def value(inputs, name, row=0) -> float:
    return pytest.approx(float(inputs[row, INPUTS.index(name)]), abs=1e-4)


def test_names_are_unique_and_every_action_has_one_kind():
    assert len(set(INPUTS)) == 437 and list(BLOCKS.values())[-1].stop == 437
    # Models from before know the first ones by their place
    old = ["unit", "terrain", "mission", "armies", "abilities", "enemies", "allies", "buildings", "dangers"]
    assert [BLOCKS[b].start for b in old] == [0, 16, 35, 46, 64, 109, 293, 341, 355] and BLOCKS["dangers"].stop == 379
    assert sorted(a for actions in view.ACTION_KINDS.values() for a in actions) == list(range(61))


def test_enemies_nearest_first():
    inputs, allowed = look(seeing(), [unit(1, MARINE, 20, 30)], [
        enemy(11, ZERGLING, 28, 30, health=20), enemy(12, ZERGLING, 20, 33, health=35),
    ])
    assert value(inputs, "enemies1.y") == 0.3 and value(inputs, "enemies1.x") == 0
    assert value(inputs, "enemies1.distance") == 0.225  # from edge to edge
    assert value(inputs, "enemies1.health") == 0.35 and value(inputs, "enemies2.health") == 0.2
    assert value(inputs, "enemies1.our_hit") == 6 / 30 and value(inputs, "enemies1.its_hit") == 5 / 30
    assert value(inputs, "enemies3.present") == 0
    assert allowed[0, ATTACK_ENEMY : ATTACK_ENEMY + 8].tolist() == [True] * 2 + [False] * 6
    assert value(inputs, "armies.theirs_units") == 0.1 and value(inputs, "armies.theirs_health") == 0.055


def test_workers_leave_slots_to_others():
    drones = [enemy(20 + i, DRONE, 22 + i / 10, 30) for i in range(6)]
    lings = [enemy(30 + i, ZERGLING, 30, 25 + i) for i in range(3)]
    inputs, _ = look(seeing(), [unit(1, MARINE, 20, 30)], drones + lings)
    assert [float(inputs[0, INPUTS.index(f"enemies{i}.worker")]) for i in range(1, 9)] == [1] * 4 + [0] * 3 + [1]


def test_speed_and_memory_of_enemies():
    v, us = seeing(), [unit(1, MARINE, 20, 30)]
    look(v, us, [enemy(11, ZERGLING, 28, 30)])
    inputs, _ = look(v, us, [enemy(11, ZERGLING, 27, 30)], frame=4)
    assert value(inputs, "enemies1.velocity_x") == -4 / 5
    inputs, allowed = look(v, us, frame=44)  # out of sight
    assert value(inputs, "enemies1.x") == 0.7 and value(inputs, "enemies1.unseen") == 0.5
    assert not allowed[0, ATTACK_ENEMY] and allowed[0, ATTACK_MOVE]
    inputs, allowed = look(v, us, frame=88)
    assert value(inputs, "enemies1.present") == 0 and not allowed[0, ATTACK_MOVE]


def test_the_dead_are_forgotten_and_so_is_the_last_fight():
    v, us = seeing(), [unit(1, MARINE, 20, 30)]
    look(v, us, [enemy(11, ZERGLING, 28, 30), enemy(12, ZERGLING, 29, 30)])
    assert value(look(v, us, frame=4, dead=[11])[0], "armies.theirs_units") == 1 / 20
    v.reset()
    assert value(look(v, us, frame=8)[0], "armies.theirs_units") == 0


def test_health_lost_in_the_last_second():
    v = seeing()
    look(v, [unit(1, MARINE, 20, 30)])
    assert value(look(v, [unit(1, MARINE, 20, 30, health=30)], frame=4)[0], "unit.lost") == 0.5
    assert value(look(v, [unit(1, MARINE, 20, 30, health=24)], frame=16)[0], "unit.lost") == 0.7
    assert value(look(v, [unit(1, MARINE, 20, 30, health=24)], frame=20)[0], "unit.lost") == 0.2


def test_allies_and_missions():
    ours = [unit(1, MARINE, 20, 30), unit(2, MARINE, 22, 30, weapon_cooldown=10), unit(3, REAPER, 20, 40)]
    here, there = Mission("attack", (60, 30), 3), Mission("defend", (20, 30), 5)
    inputs, _ = look(seeing(), ours, mission=[here, here, there])
    assert value(inputs, "allies1.x") == 0.2 and value(inputs, "allies1.cooldown") == 0.5
    assert value(inputs, "allies1.same_mission") == 1 and value(inputs, "allies2.same_mission") == 0
    assert value(inputs, "allies3.present") == 0
    assert value(inputs, "armies.group_units") == 0.1 and value(inputs, "armies.ours_units") == 0.15
    assert value(inputs, "mission.attack") == 1 and value(inputs, "mission.defend", 2) == 1
    assert value(inputs, "mission.path_x") == 1 and value(inputs, "mission.way") == 37 / 30
    assert value(inputs, "mission.way", 2) == 5 / 30


def test_way_leads_around_a_wall():
    walkable = GROUND.copy()
    walkable[:50, 40] = False  # open only at the top
    v = seeing(walkable)
    inputs, _ = look(v, [unit(1, MARINE, 30, 30)], mission=Mission("attack", (50, 30), 1))
    assert value(inputs, "mission.path_y").expected > 0.7 and value(inputs, "mission.x") == 20 / 30
    assert 2 * math.hypot(10, 20) - 2 < v.way()[0] < 2 * math.hypot(10, 20) + 4
    # A bit further the way is clear
    v.reset()
    look(v, [unit(1, MARINE, 38.5, 51)], mission=Mission("attack", (50, 30), 1))
    assert v.way()[0] < 28


def test_flying_units_go_straight_and_see_no_walls():
    walkable = GROUND.copy()
    walkable[:, 40] = False
    v = seeing(walkable)
    inputs, allowed = look(v, [unit(1, MARINE, 39.5, 30, is_flying=True)], mission=Mission("attack", (50, 30), 1))
    assert v.way()[0] == pytest.approx(9.5) and value(inputs, "terrain.wall_e") == 1
    assert allowed[0, STEPS : STEPS + 8].all()


def test_a_place_without_a_way_is_far():
    walkable = GROUND.copy()
    walkable[:, 40] = False
    v = seeing(walkable)
    look(v, [unit(1, MARINE, 30, 30)], mission=Mission("attack", (50, 30), 1))
    assert v.way()[0] == pytest.approx(20 + NO_WAY - 1)


def test_walls_heights_and_chokes():
    walkable, height = GROUND.copy(), np.zeros(GROUND.shape)
    walkable[:, 38:42] = False
    walkable[28:32, 38:42] = True  # a passage, 4 wide
    height[:, 32:] = 2
    ground = Terrain(Ground(walkable, height))
    walls = ground.walls(np.array([[30.25, 40.0], [5.0, 30.0]]))
    assert walls[0, 0] == pytest.approx(7.75) and walls[1, 4] == pytest.approx(3) and walls[1, 0] == LOOK
    assert ground.widths(np.array([[40.0, 30.0], [20.0, 30.0]])).tolist() == [4, LOOK]
    path = ground.path(np.array([[30.0, 30.0]]), (50, 30))
    assert path.narrowest[0] == 4 and path.narrowest_at[0] == pytest.approx(8, abs=1)
    inputs, _ = look(seeing(walkable, height), [unit(1, MARINE, 30, 30)])
    assert value(inputs, "terrain.height_e") == 0.4 and value(inputs, "terrain.height_w") == 0


def test_moves_into_walls_are_blocked_and_others_stop_before_them():
    v = seeing()
    _, allowed = look(v, [unit(1, MARINE, 2.5, 30), unit(2, MARINE, 4, 30)])
    west = STEPS + 4
    assert not allowed[0, west] and allowed[0, STEPS] and allowed[1, west]
    orders = v.orders([STEPS, west])
    assert [o.target_world_space_pos.x for o in orders] == pytest.approx([5.5, 2.25])


def test_a_unit_beyond_the_edge_of_the_walkable_map_can_move_away():
    walkable = GROUND.copy()
    walkable[30:, 40:] = False  # as at the corner of a cliff
    inputs, allowed = look(seeing(walkable), [unit(1, MARINE, 40.3, 35)])
    assert [view.COMPASS[d] for d in np.flatnonzero(allowed[0, STEPS : STEPS + 8])] == ["n", "nw", "w", "sw", "s"]
    assert value(inputs, "terrain.wall_e") == 0 and value(inputs, "terrain.wall_w") == 1


def test_buildings_have_their_own_slots():
    v = seeing()
    depot = enemy(30, DEPOT, 25, 30, health=400, radius=1.125)
    inputs, allowed = look(v, [unit(1, MARINE, 20, 30)], [depot, enemy(11, ZERGLING, 40, 30)])
    assert value(inputs, "buildings1.distance") == 0.35 and value(inputs, "buildings1.our_hit") == 5 / 30
    assert value(inputs, "enemies1.x") == 2 and value(inputs, "armies.theirs_units") == 0.05
    assert allowed[0, ATTACK_BUILDING : ATTACK_BUILDING + 2].tolist() == [True, False]
    assert v.orders([ATTACK_BUILDING])[0].target_unit_tag == 30


def test_a_unit_that_cannot_walk_only_attacks_what_it_reaches():
    others = [enemy(11, ZERGLING, 22, 30), enemy(12, ZERGLING, 30, 30), enemy(13, ZERGLING, 36, 30),
              enemy(14, DEPOT, 20, 40), enemy(15, DEPOT, 20, 55)]
    _, allowed = look(seeing(), [unit(1, SIEGED, 20, 30), unit(2, MARINE, 20, 28)], others)
    assert not allowed[0, STEPS:ATTACK_ENEMY].any() and not allowed[0, MOVE_PLACE] and not allowed[0, ATTACK_MOVE]
    assert allowed[0, ATTACK_ENEMY : ATTACK_ENEMY + 3].tolist() == [False, True, False]  # too near, in range, too far
    assert allowed[0, ATTACK_BUILDING : ATTACK_BUILDING + 2].tolist() == [True, False]
    assert allowed[1, STEPS : ATTACK_ENEMY + 3].all() and allowed[1, ATTACK_BUILDING : ATTACK_BUILDING + 2].all()


def test_what_was_added_later(monkeypatch):
    monkeypatch.setitem(abilities.SPLASH, SIEGED, (1.5, True))
    v = seeing()
    ours = [unit(1, SIEGED, 20, 30), unit(2, MARINE, 22, 30, health=45)]
    others = [enemy(11, TEMPLAR, 30, 30, health=40, shield=40, energy=75), enemy(12, SIEGED, 40, 30),
              enemy(13, ZERGLING, 45, 30, detect_range=11)]
    look(v, ours, others)
    ours[1] = unit(2, MARINE, 22, 30, health=30, is_burrowed=True)
    inputs, _ = look(v, ours, others, frame=4)
    assert value(inputs, "enemies1.health") == 0.8 and value(inputs, "enemies1.shields") == 0.4  # health is both
    assert value(inputs, "enemies1.energy") == 0.75 and value(inputs, "enemies3.detects") == 1.1
    assert value(inputs, "enemies2.splash") == 0.5 and value(inputs, "enemies4.shields") == 0
    assert (value(inputs, "unit.nearest"), value(inputs, "unit.splash"), value(inputs, "unit.hurts_friends")) == (0.2, 0.5, 1)
    assert value(inputs, "unit.nearest", 1) == 0 and value(inputs, "unit.cloaked", 1) == 1 and value(inputs, "unit.cloaked") == 0
    assert value(inputs, "allies1.lost") == 0.5 and value(inputs, "allies2.lost") == 0


def test_a_unit_changes_form_as_long_as_it_has_the_order():
    siege = [{"ability_id": AbilityId.SIEGEMODE_SIEGEMODE.value}]
    walk = [{"ability_id": AbilityId.MOVE_MOVE.value}]
    ours = [unit(1, SIEGED, 20, 30, orders=siege), unit(2, SIEGED, 24, 30, orders=walk), unit(3, SIEGED, 28, 30)]
    inputs, _ = look(seeing(), ours)
    assert [float(inputs[i, INPUTS.index("unit.changing")]) for i in range(3)] == [1, 0, 0]


def test_a_tank_sieges_and_then_waits():
    v, foe = seeing(), enemy(11, ZERGLING, 30, 30)
    inputs, allowed = look(v, [unit(1, TANK, 20, 30)], [foe], offered={1: {AbilityId.SIEGEMODE_SIEGEMODE.value}})
    assert allowed[0, USE] and not allowed[0, USE + 1 : USE + view.AIMS].any() and allowed[0, STEPS]
    assert value(inputs, "abilities1.changes_form") == 1 and value(inputs, "abilities1.range") == 1.3
    assert v.orders([USE])[0].ability_id == AbilityId.SIEGEMODE_SIEGEMODE.value
    siege = [{"ability_id": AbilityId.SIEGEMODE_SIEGEMODE.value}]
    for kind in (TANK, SIEGED):  # its type changes long before it is ready
        _, allowed = look(v, [unit(1, kind, 20, 30, orders=siege)], [foe], offered={1: {AbilityId.UNSIEGE_UNSIEGE.value}})
        assert allowed[0].nonzero()[0].tolist() == [KEEP]
    _, allowed = look(v, [unit(1, SIEGED, 20, 30)], [foe], offered={1: {AbilityId.UNSIEGE_UNSIEGE.value}})
    assert allowed[0, USE] and allowed[0, ATTACK_ENEMY]
    assert v.orders([USE])[0].ability_id == AbilityId.UNSIEGE_UNSIEGE.value


def test_an_enemy_tank_shows_no_area_damage_of_its_other_form():
    inputs, _ = look(seeing(), [unit(1, MARINE, 20, 30)], [enemy(11, TANK, 26, 30)])
    assert value(inputs, "enemies1.area_damage") == 0 and value(inputs, "enemies1.splash") == 0


def test_an_enemy_cyclone_locks_on_to_us():
    ours = [unit(1, MARINE, 20, 30, buff_ids=[abilities.of(CYCLONE)[0].buff]), unit(2, MARINE, 21, 30)]
    inputs, _ = look(seeing(), ours, [enemy(11, ZERGLING, 25, 30), enemy(12, CYCLONE, 27, 30)])
    assert value(inputs, "unit.locked") == 1 and value(inputs, "unit.locked", 1) == 0
    assert value(inputs, "enemies1.lock_range") == 0 and value(inputs, "enemies2.lock_range") == 0.7


def look_at_healer(healer, allies, **more):
    v, row = seeing(), abilities.of(healer)[0]
    ours = [unit(1, healer, 20, 30, **more), *allies]
    inputs, allowed = look(v, ours, offered={1: {row.order}})
    first = USE + 1 + view.ENEMIES
    chosen = [v.orders([first + k] + [KEEP] * len(allies)) for k in range(view.ALLIES)]
    return inputs, allowed[0, first : first + view.ALLIES].tolist(), [o[0].target_unit_tag if o else None for o in chosen]


def test_a_medivac_heals_the_most_hurt_living_units():
    crowd = [unit(10 + k, MARINE, 21 + k / 2, 30) for k in range(5)]  # near and well
    hurt = [unit(20, MARINE, 26, 30, health=30), unit(21, MARINE, 27, 30, health=10), unit(22, TANK, 21, 31, health=10)]
    inputs, allowed, chosen = look_at_healer(MEDIVAC, crowd + hurt)
    assert allowed == [True, True, False, False] and chosen[:2] == [21, 20]
    assert value(inputs, "allies1.health", 1) == 0.45  # the slots of the others still hold the nearest


def test_only_one_medivac_heals_a_unit():
    heal = abilities.of(MEDIVAC)[0]
    busy = [{"ability_id": heal.order, "target_unit_tag": 20}]
    ours = [unit(1, MEDIVAC, 20, 30, orders=busy), unit(2, MEDIVAC, 21, 30), unit(20, MARINE, 22, 30, health=10),
            unit(21, MARINE, 23, 30, health=20)]
    v, first = seeing(), USE + 1 + view.ENEMIES
    _, allowed = look(v, ours, offered={1: {heal.order}, 2: {heal.order}})
    assert allowed[0, first : first + 2].all()
    assert allowed[1, first] and v.orders([KEEP, first, KEEP, KEEP])[0].target_unit_tag == 21


def test_a_medivac_picks_up_and_drops():
    v, cargo = seeing(), abilities.of(MEDIVAC)[2]
    first, ally = USE + 2 * view.AIMS, USE + 2 * view.AIMS + 1 + view.ENEMIES
    others = [unit(20, MARINE, 21, 30), unit(21, TANK, 24, 30), unit(22, SIEGED, 27, 30)]
    empty = unit(1, MEDIVAC, 20, 30, cargo_space_max=8)
    _, allowed = look(v, [empty, *others], offered={1: {cargo.order}})
    assert not allowed[0, first] and allowed[0, ally : ally + 4].tolist() == [True, True, False, False]
    order = v.orders([ally + 1, KEEP, KEEP, KEEP])[0]
    assert (order.ability_id, order.target_unit_tag) == (cargo.order, 21)
    fuller = unit(1, MEDIVAC, 20, 30, cargo_space_max=8, cargo_space_taken=6)
    inputs, allowed = look(v, [fuller, *others], offered={1: {cargo.order, cargo.drops}})
    assert allowed[0, first] and allowed[0, ally : ally + 4].tolist() == [True, False, False, False]
    assert value(inputs, "abilities3.active") == 1 and value(inputs, "unit.cargo") == 0.75
    order = v.orders([first, KEEP, KEEP, KEEP])[0]
    assert order.ability_id == cargo.drops and order.target_world_space_pos.x == 20


def test_a_medivac_sees_who_is_inside():
    def rider(tag, health):
        return raw_pb2.PassengerUnit(tag=tag, unit_type=MARINE, health=health, health_max=45)

    v, cargo = seeing(), abilities.of(MEDIVAC)[2]
    full = unit(1, MEDIVAC, 20, 30, cargo_space_max=8, cargo_space_taken=3,
                passengers=[rider(31, 45), rider(32, 9), rider(33, 18)])
    inputs, allowed = look(v, [full, unit(20, MARINE, 23, 30, health=36)], offered={1: {cargo.order, cargo.drops}})
    names = [f"allies{k}.{name}" for k in (1, 2, 3, 4) for name in ("health_share", "inside")]
    assert [float(inputs[0, INPUTS.index(n)]) for n in names] == pytest.approx([0.2, 1, 0.4, 1, 0.8, 0, 0, 0])
    ally = USE + 2 * view.AIMS + 1 + view.ENEMIES
    assert allowed[0, ally : ally + 4].tolist() == [False, False, True, False] and v.orders([ally + 2, KEEP])[0].target_unit_tag == 20
    alone, allowed = look(v, [full], offered={1: {cargo.order, cargo.drops}})
    assert value(alone, "allies1.health_share") == 0.2 and allowed[0, USE + 2 * view.AIMS]


def test_a_medivac_boosts():
    v, boost = seeing(), abilities.of(MEDIVAC)[1]
    first = USE + view.AIMS
    _, allowed = look(v, [unit(1, MEDIVAC, 20, 30)], offered={1: {boost.order}})
    assert allowed[0, first] and not allowed[0, first + 1 : first + view.AIMS].any()
    assert v.orders([first])[0].ability_id == boost.order
    slow, _ = look(v, [unit(1, MEDIVAC, 20, 30)])
    fast, allowed = look(v, [unit(1, MEDIVAC, 20, 30, buff_ids=[boost.buff])], frame=80)
    assert fast[0, INPUTS.index("unit.speed")] == pytest.approx(1.7 * slow[0, INPUTS.index("unit.speed")])
    assert value(fast, "abilities2.active") == 1 and value(fast, "abilities2.cooldown") == 0.75 and not allowed[0, first]


def test_an_scv_repairs_machines_and_goes_there():
    allies = [unit(20, MARINE, 21, 30, health=10), unit(21, TANK, 50, 30, health=30)]
    inputs, allowed, chosen = look_at_healer(SCV, allies)
    assert allowed == [False, True, False, False] and chosen[1] == 21
    going_on = [{"ability_id": abilities.of(SCV)[0].order, "target_unit_tag": 21}]
    inputs, allowed, chosen = look_at_healer(SCV, allies, orders=going_on)
    assert value(inputs, "abilities1.active") == 1 and allowed[1] and chosen[1] is None  # it is already at it


def test_a_mine_burrows_and_shoots():
    v, foe = seeing(), enemy(11, ZERGLING, 24, 30)
    burrow, (up, shoot) = abilities.of(MINE)[0], abilities.of(BURROWED)
    _, allowed = look(v, [unit(1, MINE, 20, 30)], [foe], offered={1: {burrow.order}})
    assert allowed[0, USE] and allowed[0, STEPS] and not allowed[0, ATTACK_MOVE] and not allowed[0, ATTACK_ENEMY]
    far = enemy(12, ZERGLING, 30, 30)
    inputs, allowed = look(v, [unit(1, BURROWED, 20, 30, is_burrowed=True)], [foe, far], offered={1: {up.order, shoot.order}})
    first = USE + view.AIMS
    assert allowed[0].nonzero()[0].tolist() == [KEEP, USE, first + 1]
    assert value(inputs, "unit.cloaked") == 1 and value(inputs, "abilities2.shields") == 0.35
    order = v.orders([first + 1])[0]
    assert (order.ability_id, order.target_unit_tag) == (shoot.order, 11)


def test_a_ghost_snipes_the_living_and_throws_emp():
    v, (snipe, emp) = seeing(), abilities.of(GHOST)
    foes = [enemy(11, TANK, 26, 30), enemy(12, TEMPLAR, 28, 30, shield=40), enemy(13, TEMPLAR, 40, 30)]
    inputs, allowed = look(v, [unit(1, GHOST, 20, 30, energy=200)], foes, offered={1: {snipe.order, emp.order}})
    assert allowed[0, USE : USE + 4].tolist() == [False, False, True, False]  # a machine, a living unit, one too far
    assert v.orders([USE + 2])[0].target_unit_tag == 12
    first = USE + view.AIMS
    assert allowed[0, first : first + 4].tolist() == [True, True, True, False] and value(inputs, "abilities2.shields") == 1
    order = v.orders([first + 2])[0]
    assert (order.ability_id, order.target_world_space_pos.x) == (emp.order, 28)
    inputs, _ = look(v, [unit(1, MARINE, 20, 30)], [enemy(11, GHOST, 26, 30, energy=200)])
    assert value(inputs, "enemies1.area_damage") == 0  # as before the row was there


def test_lock_on():
    v, lock = seeing(), abilities.of(CYCLONE)[0]
    ours, near, far = [unit(1, CYCLONE, 20, 30)], enemy(11, ZERGLING, 26, 30), enemy(12, ZERGLING, 32, 30)
    _, allowed = look(v, ours, [near, far], offered={1: {lock.order}})
    assert allowed[0, USE : USE + 3].tolist() == [False, True, False]
    order = v.orders([USE + 1])[0]
    assert (order.ability_id, order.target_unit_tag) == (lock.order, 11)
    locked = enemy(11, ZERGLING, 26, 30, buff_ids=[lock.buff])
    inputs, _ = look(v, ours, [locked, far], frame=8)
    assert value(inputs, "abilities1.active") == 1 and value(inputs, "abilities1.cooldown") == 1
    inputs, _ = look(v, ours, [near, far], frame=16)  # it broke off
    assert value(inputs, "abilities1.active") == 0


def test_more_units_with_an_ability_than_before_and_no_enemy_in_sight():
    v = seeing()
    throw = {tag: {GRENADE.order} for tag in (1, 2, 3)}
    look(v, [unit(1, REAPER, 20, 30)], [enemy(11, ZERGLING, 23, 30)], offered=throw)
    v.reset()
    _, allowed = look(v, [unit(tag, REAPER, 20 + tag, 30) for tag in (1, 2, 3)], offered=throw)
    assert not allowed[:, USE + 1 : USE + 1 + view.ENEMIES].any()


def test_orders_are_not_repeated():
    v = seeing()
    ling = enemy(11, ZERGLING, 28, 30)
    look(v, [unit(1, MARINE, 20, 30)], [ling])
    assert v.orders([KEEP]) == []
    assert v.orders([ATTACK_ENEMY])[0].target_unit_tag == 11
    attacking = unit(1, MARINE, 20, 30, orders=[{"ability_id": view.ATTACK, "target_unit_tag": 11}])
    inputs, _ = look(v, [attacking], [ling], frame=4)
    assert v.orders([ATTACK_ENEMY]) == []
    assert value(inputs, "enemies1.our_target") == 1 and value(inputs, "enemies1.attackers") == 0
    assert value(inputs, "unit.attacking") == 1 and value(inputs, "unit.order_x") == 1
    walking = unit(1, MARINE, 20, 30, orders=[{"ability_id": view.ATTACK, "target_world_space_pos": {"x": 28, "y": 30}}])
    sent = []
    for frame in range(8, 32, 4):
        look(v, [walking], [ling], frame=frame)
        sent.append(len(v.orders([ATTACK_MOVE])))
    assert sent == [1, 0, 0, 0, 1, 0]


def test_the_place_of_a_mission_is_a_target():
    v = seeing()
    _, allowed = look(v, [unit(1, MARINE, 20, 30), unit(2, MARINE, 60, 30.5)])
    assert allowed[:, ATTACK_PLACE].all() and allowed[:, MOVE_PLACE].tolist() == [True, False]
    orders = v.orders([ATTACK_PLACE, MOVE_PLACE])
    assert [(o.ability_id, o.target_world_space_pos.x) for o in orders] == [(view.ATTACK, 60), (view.MOVE, 60)]


def test_stimpack():
    v = seeing()
    inputs, allowed = look(v, [unit(1, MARINE, 20, 30)])
    assert not allowed[0, USE:].any() and value(inputs, "abilities1.at_self") == 1  # without its upgrade
    inputs, allowed = look(v, [unit(1, MARINE, 20, 30)], offered={1: {STIM.order}})
    assert np.flatnonzero(allowed[0, USE:]).tolist() == [0] and value(inputs, "abilities1.health") == 10 / 30
    order, = v.orders([USE])
    assert order.ability_id == STIM.order and not order.HasField("target_world_space_pos")
    inputs, allowed = look(v, [unit(1, MARINE, 20, 30, buff_ids=[STIM.buff])], offered={1: {STIM.order}})
    assert not allowed[0, USE:].any() and value(inputs, "abilities1.active") == 1


def test_what_shows_on_a_unit_changes_its_pace():
    names = "unit.speed", "unit.period", "enemies1.speed", "enemies1.period"
    seen = {}
    for name, buffs in (("none", []), ("stim", [STIM.buff]), ("slow", [33]), ("other", [5])):
        inputs, _ = look(seeing(), [unit(1, MARINE, 20, 30, buff_ids=buffs)], [enemy(11, MARINE, 24, 30, buff_ids=buffs)])
        seen[name] = [float(inputs[0, INPUTS.index(n)]) for n in names]
    assert seen["none"] == seen["other"] == pytest.approx([0.6, 0.488, 0.6, 0.488])
    assert seen["stim"] == pytest.approx([0.9, 0.488 / 1.5, 0.9, 0.488 / 1.5])
    assert seen["slow"] == pytest.approx([0.3, 0.488, 0.3, 0.488])


def test_attack_levels():
    marine, roach = (view.Kind(kind(n, 50, Weapon(type=Weapon.Any, damage=10, attacks=1, range=5, speed=1)))
                     for n in (MARINE, 110))
    assert [view.hit(k, marine, level, 0, False)[0] for k in (marine, roach) for level in (0, 1, 2)] == [
        10, 11, 12, 10, 12, 14]


def test_a_grenade_is_thrown_at_spots_in_range():
    v = seeing()
    ours, lings = [unit(1, REAPER, 20, 30)], [enemy(11, ZERGLING, 24.9, 30), enemy(12, ZERGLING, 25.1, 30)]
    _, allowed = look(v, ours, lings, offered={1: {GRENADE.order}})
    assert np.flatnonzero(allowed[0, USE:]).tolist() == [0, 1]
    assert v.orders([USE + 1])[0].target_world_space_pos.x == pytest.approx(24.9)
    inputs, allowed = look(v, ours, lings, frame=4)
    assert not allowed[0, USE:].any() and value(inputs, "abilities1.cooldown") == 1
    assert value(look(v, ours, lings, frame=164)[0], "abilities1.cooldown") == 0.5


def test_a_grenade_with_nobody_in_sight_after_a_fight_with_fewer_units():
    v = seeing()
    look(v, [unit(1, REAPER, 20, 30)], [enemy(11, ZERGLING, 23, 30)])
    v.reset()
    ours = [unit(2, REAPER, 20, 30), unit(3, REAPER, 22, 30)]
    allowed = look(v, ours, offered={2: {GRENADE.order}, 3: {GRENADE.order}})[1]
    assert not allowed[:, USE + 1 : USE + 1 + view.ENEMIES].any()


def test_dangers_on_the_ground():
    v, bile = seeing(), next(a for a in abilities.ABILITIES if a.name == "Corrosive Bile")
    effect = {"effect_id": bile.effect, "pos": [{"x": 21, "y": 30}], "alliance": 4}
    look(v, [unit(1, MARINE, 20, 30)], effects=[effect])
    inputs, _ = look(v, [unit(1, MARINE, 20, 30)], effects=[effect], frame=15)
    assert value(inputs, "dangers1.x") == 0.1 and value(inputs, "dangers1.distance") == 0.125 / 5
    assert value(inputs, "dangers1.hits_in") == 35 / 48 and value(inputs, "dangers2.present") == 0
    inputs, _ = look(v, [unit(1, MARINE, 20, 30)], frame=40)  # it still comes down after its sign is gone
    assert value(inputs, "dangers1.hits_in") == 10 / 48
    assert value(look(v, [unit(1, MARINE, 20, 30)], frame=50)[0], "dangers1.present") == 0
    grenade = enemy(40, GRENADE.thrown, 20, 32)
    inputs, _ = look(v, [unit(1, MARINE, 20, 30)], [grenade], frame=52)
    assert value(inputs, "dangers1.y") == 0.2 and value(inputs, "enemies1.present") == 0
    assert value(look(v, [unit(1, MARINE, 20, 30)], frame=56)[0], "dangers1.present") == 0  # it exploded


def test_area_abilities_of_enemies():
    v = seeing()
    enemies = [enemy(11, BANELING, 24, 30), enemy(12, TEMPLAR, 28, 30, energy=80), enemy(13, TEMPLAR, 32, 30, energy=50)]
    inputs, _ = look(v, [unit(1, MARINE, 20, 30)], enemies)
    assert [value(inputs, f"enemies{i}.area_ready") for i in (1, 2, 3)] == [1, 1, 0]
    assert value(inputs, "enemies1.area_radius") == 2.2 / 3 and value(inputs, "enemies1.its_hit") == 0
    assert value(inputs, "enemies1.area_damage") == 35 / 30  # Marines are light


def test_the_first_commander():
    mission = attack_the_enemy([enemy(1, ZERGLING, 10, 10), enemy(2, ZERGLING, 14, 10)])
    assert mission == Mission("attack", (12, 10), 2.375)
