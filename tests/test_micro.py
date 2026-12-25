"""The map, the enemy slots, and the actions."""
import math

import numpy as np
import pytest
from conftest import make_terrain, make_unit
from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId

import micro
from raids import RaidScript

REAPER = make_unit(UnitTypeId.REAPER, 1, 0, 0, micro.SELF)
WORKERS = [make_unit(UnitTypeId.SCV, 100 + i, 1 + i, 0) for i in range(16)]
ZERGLINGS = [make_unit(UnitTypeId.ZERGLING, 10 + i, 20 + i, 0) for i in range(8)]


def by_direction(distances) -> dict[str, float]:
    return dict(zip(micro.DIRECTIONS, distances))


@pytest.fixture
def hills() -> micro.Terrain:
    """High ground from x = 32 behind a cliff face 2 wide, with a ramp at y = 10 to 14, and a wall at x = 10."""
    walkable = np.ones((80, 100), dtype=bool)
    walkable[:, 30:32] = False
    walkable[10:14, 30:32] = True
    walkable[:, 10] = False
    height = np.full(walkable.shape, 10.0)
    height[:, 31:] = 12
    return make_terrain(walkable, height)


# Terrain


def test_arena_walls(arena):
    rng = np.random.default_rng(0)
    for x, y in rng.uniform((12, 16), (60, 40), (200, 2)):
        walls, cliffs = arena.look(x, y)
        assert np.array_equal(walls, cliffs)
        d = by_direction(walls)
        assert np.allclose([d["w"], d["e"], d["s"], d["n"]], [x - 12, 60 - x, y - 16, 40 - y])


def test_arena_has_nothing_to_jump_or_walk_around(arena):
    assert arena.landings(30, 30) == {}
    assert arena.detours(13, 17, [(59, 39), (13, 39)]) == [0, 0]


def test_the_game_says_which_cliffs_are_walls(hills):
    east = micro.DIRECTIONS.index("e")
    (gap, (x, y, far)), = [(g, spot) for g, spot in hills.landings(25.5, 50.5).items() if g[0] == east]
    assert x > 32 and y == 50.5 and far == pytest.approx(x - 25.5)
    walls, cliffs = hills.look(25.5, 50.5, jumps={gap})
    assert by_direction(cliffs)["e"] == pytest.approx(4.5)
    assert by_direction(walls)["e"] == micro.SIGHT
    walls, _ = hills.look(25.5, 50.5, jumps=set())
    assert by_direction(walls)["e"] == pytest.approx(4.5)


def test_without_the_game_narrow_gaps_count_as_jumpable(hills):
    walls, _ = hills.look(25.5, 50.5)
    assert by_direction(walls)["e"] == micro.SIGHT
    wide = np.ones((80, 100), dtype=bool)
    wide[:, 30:36] = False
    walls, _ = make_terrain(wide).look(25.5, 50.5)
    assert by_direction(walls)["e"] == pytest.approx(4.5)


def test_detours(hills):
    beside, over_ramp, over_cliff, too_far = hills.detours(25.5, 20.5, [(26, 21), (35.5, 12.5), (35.5, 20.5), (35.5, 75)])
    assert beside == 0
    assert over_ramp == pytest.approx(3 * (2 - math.sqrt(2)))  # three diagonal steps become two straight ones each
    assert 4 < over_cliff < 12
    assert too_far == micro.WALK_LIMIT
    assert hills.detours(25.5, 12.5, [(35.5, 12.5)]) == [0]  # straight up the ramp


def test_height(hills):
    assert hills.level(40, 40) - hills.level(20, 40) == 2


def test_update_follows_the_grid(arena):
    walkable = arena.walkable.copy()
    walkable[:, 40:44] = False
    assert by_direction(arena.look(30, 30)[1])["e"] == 30
    arena.update(np.packbits(walkable.astype(np.uint8)).tobytes())
    assert by_direction(arena.look(30, 30)[1])["e"] == 10
    assert arena.detours(30, 30, [(50, 30)]) == [micro.WALK_LIMIT]


# Enemy slots


@pytest.mark.parametrize("workers, zerglings, expected", [
    (16, 0, [100, 101, 102, 103, 104, 105, 106]),
    (0, 8, [10, 11, 12, 13, 14, 15, 16]),
    (16, 8, [10, 11, 12, 13, 14, 100, 101]),  # two slots are left to workers
    (1, 8, [10, 11, 12, 13, 14, 15, 100]),
    (16, 1, [10, 100, 101, 102, 103, 104, 105]),
    (0, 0, []),
])
def test_slots(workers, zerglings, expected):
    enemies = [*WORKERS[:workers], *ZERGLINGS[:zerglings]]  # nearest first
    assert [e.tag for e in micro.in_slots(enemies)] == expected


# Actions


def order(action, enemies, grenade=True, velocities=None):
    return micro.command(action, REAPER, enemies, grenade, velocities or {})


def test_moves():
    for i in range(8):
        cmd = order(micro.MOVE + i, [])
        assert cmd.ability_id == AbilityId.MOVE_MOVE.value and list(cmd.unit_tags) == [REAPER.tag]
        spot = cmd.target_world_space_pos
        assert math.hypot(spot.x, spot.y) == pytest.approx(micro.MOVE_DISTANCE)
        assert math.atan2(spot.y, spot.x) % (2 * math.pi) == pytest.approx(i * math.pi / 4, abs=1e-6)


def test_attacks():
    enemies = [*WORKERS[:3], *ZERGLINGS[:2]]
    assert [order(micro.ATTACK + i, enemies).target_unit_tag for i in range(5)] == [10, 11, 100, 101, 102]
    assert order(micro.ATTACK_WORKER, enemies).target_unit_tag == 100


def test_illegal_actions_give_no_order():
    assert order(micro.KEEP, ZERGLINGS) is None
    assert order(micro.ATTACK, []) is None
    assert order(micro.ATTACK + 2, ZERGLINGS[:2]) is None
    assert order(micro.ATTACK_WORKER, ZERGLINGS) is None
    near = [make_unit(UnitTypeId.ZERGLING, 10, 3, 0)]
    throws = (micro.GRENADE, micro.GRENADE_AHEAD, micro.GRENADE_HERE)
    assert all(order(a, near) is not None for a in throws)
    assert all(order(a, near, grenade=False) is None for a in throws)
    assert all(order(a, []) is None for a in throws)
    assert order(micro.GRENADE, ZERGLINGS) is None  # out of range


def test_throw_ahead():
    near = [make_unit(UnitTypeId.ZERGLING, 10, 3, 0)]
    spot = order(micro.GRENADE_AHEAD, near, velocities={10: (-1.0, 0.5)}).target_world_space_pos
    seconds = micro.GRENADE_DELAY / micro.FRAMES_PER_SECOND
    assert (spot.x, spot.y) == pytest.approx((3 - seconds, 0.5 * seconds))


# Groups that can be hidden


def test_input_groups():
    assert micro.visible_inputs().sum() == micro.OBS_SIZE
    for group in micro.INPUT_GROUPS:
        own = sum(g == group for g in micro.OWN_INPUTS.values())
        enemy, ally = (sum(g == group for g in i.values()) for i in (micro.ENEMY_INPUTS, micro.ALLY_INPUTS))
        hidden = micro.OBS_SIZE - micro.visible_inputs([group]).sum()
        assert hidden == own + enemy * micro.N_ENEMIES + ally * micro.N_ALLIES > 0
    with pytest.raises(ValueError):
        micro.visible_inputs(["no such group"])


def test_action_groups():
    assert micro.available_actions() == list(range(micro.N_ACTIONS))
    for group, actions in micro.ACTION_GROUPS.items():
        assert set(micro.available_actions([group])) == set(range(micro.N_ACTIONS)) - set(actions)


def test_every_action_set_has_its_own_size():
    assert len(micro.ACTION_SETS) == 8  # else the number of actions would not tell them apart
    assert micro.ACTION_SETS[14] == micro.available_actions(["targets"])


# Observations


def test_observation(arena, unit_data):
    unit = make_unit(UnitTypeId.REAPER, 1, 30, 30, micro.SELF)
    enemies = [make_unit(UnitTypeId.SCV, 5, 32, 30), make_unit(UnitTypeId.ZERGLING, 6, 30, 35)]
    values = micro.Observer(unit_data, arena).observe(unit, enemies, [], True, 100, raid_time=0.5, jumps=set())
    assert values.shape == (micro.OBS_SIZE,)
    own = dict(zip(micro.OWN_INPUTS, values))
    assert own["health"] == pytest.approx(50 / 60)
    assert own["wall_e"] == own["cliff_e"] == pytest.approx(3)
    assert (own["raid"], own["raid_time"]) == (1, 0.5)
    first, second, third = (
        dict(zip(micro.ENEMY_INPUTS, values[micro.OWN_SIZE + i * micro.ENEMY_SIZE :])) for i in range(3)
    )
    assert (first["present"], first["worker"], first["y"]) == (1, 0, 0.5)  # defenders come first
    assert (second["present"], second["worker"], second["x"]) == (1, 1, pytest.approx(0.2))
    assert not any(third.values())


def test_allies(arena, unit_data):
    unit = make_unit(UnitTypeId.REAPER, 1, 30, 30, micro.SELF)
    allies = [make_unit(UnitTypeId.REAPER, 2 + i, 38 - i, 30, micro.SELF, health=30) for i in range(7)]
    enemies = [make_unit(UnitTypeId.ZERGLING, 20 + i, 30, 33 + i) for i in range(9)]
    for ally in allies[:3]:
        ally.orders.add(target_unit_tag=21)
    values = micro.Observer(unit_data, arena).observe(
        unit, enemies, [], True, 100, jumps=set(), allies=allies, defending=True, time_left=0.25
    )
    own = dict(zip(micro.OWN_INPUTS, values))
    assert (own["allies"], own["enemies"]) == (pytest.approx(0.7), pytest.approx(0.9))
    assert (own["defending"], own["time_left"]) == (1, 0.25)
    slots = values[micro.ALLIES_START :].reshape(micro.N_ALLIES, micro.ALLY_SIZE)
    assert slots[:, 1] == pytest.approx([0.2, 0.3, 0.4, 0.5, 0.6])  # the nearest, nearest first
    assert dict(zip(micro.ALLY_INPUTS, slots[0])) == pytest.approx(
        {"present": 1, "x": 0.2, "y": 0, "health": 0.5, "cooldown": 0, "reaper": 1}
    )
    column = list(micro.ENEMY_INPUTS).index("attackers")
    attackers = values[micro.OWN_SIZE : micro.ALLIES_START].reshape(micro.N_ENEMIES, -1)[:, column]
    assert attackers == pytest.approx([0, 0.6, 0, 0, 0, 0, 0])


def test_a_living_unit_never_has_an_empty_row(arena, unit_data):
    """groups.py tells dead units by their empty rows."""
    unit = make_unit(UnitTypeId.REAPER, 1, 30, 30, micro.SELF, health=1)
    values = micro.Observer(unit_data, arena).observe(unit, [], [], False, 100, jumps=set(), time_left=0)
    for group in micro.INPUT_GROUPS:
        assert (micro.visible_inputs([group]) * values).any()


def test_older_inputs():
    today = np.arange(micro.OBS_SIZE)[None]
    names = [
        *micro.OWN_INPUTS, *(f"enemy {i} {n}" for i in range(micro.N_ENEMIES) for n in micro.ENEMY_INPUTS),
        *(f"ally {i} {n}" for i in range(micro.N_ALLIES) for n in micro.ALLY_INPUTS),
    ]
    assert np.array_equal(micro.INPUT_SETS[micro.OBS_SIZE].pick(today), today)
    picked = [names[i] for i in micro.INPUT_SETS[155].pick(today)[0]]
    assert len(picked) == 155
    assert picked[28:30] == ["raid_time", "enemy 0 present"] and picked[-1] == "enemy 6 worker"
    assert not {"allies", "time_left", "enemy 0 attackers"} & set(picked)


# Rounds of the ladder


@pytest.mark.parametrize("player", [1, 2])
def test_round_clock(player):
    clock = micro.RoundClock(player)
    clock.update(100, set(), {5})  # one side appears first
    clock.update(104, {1, 2}, {5, 6})
    assert clock.defending == (player == 1)
    assert clock.time_left(104 + micro.ROUND_FRAMES // 2) == 0.5
    clock.update(584, {1, 2}, {5, 6})
    assert clock.time_left(584) == 0.5
    clock.update(588, {1, 2}, {6})  # a kill starts the timer again
    assert clock.time_left(588) == 1
    clock.update(592, {1, 2}, set())
    clock.update(596, set(), set())
    clock.update(700, {11}, {12})
    assert clock.round == 2 and clock.defending == (player == 2) and clock.time_left(700) == 1
    assert clock.time_left(5000) == 0


def test_raid_script_ignores_allies():
    """It reads the enemy slots only."""
    script = RaidScript(1, careful=True)
    obs = np.zeros(micro.OBS_SIZE, dtype=np.float32)
    obs[list(micro.OWN_INPUTS).index("health")] = 1
    alone = script(obs[None])
    obs[micro.ALLIES_START :] = 1
    assert script(obs[None]) == alone
