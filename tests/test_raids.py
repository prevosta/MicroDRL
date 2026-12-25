"""Raids without the game: when defenders arrive, what workers do, and what the scripts choose."""
import math
from types import SimpleNamespace

import numpy as np
import pytest
from sc2.ids.unit_typeid import UnitTypeId

import micro
import raids
from raids import FIGHT_STEPS, FIGHTERS, FLEE_RADIUS, FLEE_STEPS, RAID_STEPS, RAID_TRACKS, RAIDS, RaidScript, Workers

OWN = {name: i for i, name in enumerate(micro.OWN_INPUTS)}
ENEMY = {name: i for i, name in enumerate(micro.ENEMY_INPUTS)}


def unit(tag, x=0.0, y=0.0):
    return SimpleNamespace(tag=tag, pos=SimpleNamespace(x=float(x), y=float(y)))


def workers_that(reaction):
    workers = Workers(np.random.default_rng(0))
    workers.reaction = reaction
    return workers


def observation(*enemies, health=1.0, cooldown=0.0, walls=50.0):
    """enemies: dicts with a position and other inputs, all in map units instead of scaled."""
    obs = np.zeros(micro.OBS_SIZE, dtype=np.float32)
    obs[OWN["health"]], obs[OWN["cooldown"]] = health, cooldown / 20
    walls = walls if isinstance(walls, dict) else dict.fromkeys(micro.DIRECTIONS, walls)
    for direction, distance in walls.items():
        obs[OWN[f"wall_{direction}"]] = distance / 10
    for slot, enemy in enumerate(enemies):
        x, y = enemy["at"]
        values = {
            "present": 1, "x": x / 10, "y": y / 10, "distance": math.hypot(x, y) / 10,
            "reach": enemy.get("reach", 1) / 10, "worker": enemy.get("worker", 0), "targeted": enemy.get("targeted", 0),
        }
        for name, value in values.items():
            obs[micro.OWN_SIZE + slot * micro.ENEMY_SIZE + ENEMY[name]] = value
    return obs


def choose(script, obs):
    return script(obs[None])[0]


# Setup


@pytest.mark.parametrize("race", RAIDS)
def test_defenders_arrive_within_the_time_shift(race):
    raid = RAIDS[race]
    for seed in range(200):
        arrivals = raid.arrivals(np.random.default_rng(seed))
        assert len(arrivals) == len(raid.defenders)
        for (arrival, unit_type), (seconds, types) in zip(arrivals, raid.defenders):
            assert unit_type in types
            if seconds == 0:
                assert arrival == 0
            else:
                late = arrival * micro.GAME_STEP / raids.FASTER - seconds
                assert abs(late) <= raids.TIME_SHIFT + 0.1  # rounded to decisions
                assert 0 < arrival < RAID_STEPS


@pytest.mark.parametrize("race", RAIDS)
def test_defender_types_are_drawn_as_often_as_planned(race):
    raid = RAIDS[race]
    drawn = [[t for _, t in raid.arrivals(np.random.default_rng(seed))] for seed in range(1000)]
    for i, (_, types) in enumerate(raid.defenders):
        assert sum(types.values()) == pytest.approx(1)
        for unit_type, share in types.items():
            assert np.mean([d[i] == unit_type for d in drawn]) == pytest.approx(share, abs=0.06)


@pytest.mark.parametrize("race", RAID_TRACKS)
def test_raid_levels_add_defenders_up_to_the_whole_defense(race):
    levels = list(RAID_TRACKS[race].values())
    counts = [len(level.defenders) for level in levels]
    assert counts[:2] == [0, 0] and counts[1:] == sorted(set(counts))
    assert levels[-1] == RAIDS[race]
    assert all(level.goal > 0 for level in levels)  # staying away is worth 0, and must not count as a success


def test_every_defender_leaves_slots_for_workers():
    most = max(len(raid.defenders) for raid in RAIDS.values())
    assert most <= micro.N_ENEMIES - micro.WORKER_SLOTS


def test_a_base_fits_on_the_arena():
    # Walkable ground is x 12 to 60 and y 16 to 40. Blocked cells are why the hall and minerals are looked up here.
    for seed in range(200):
        base = raids.Base(np.random.default_rng(seed))
        for x, y in [base.hall, base.reaper, base.workers, *base.minerals, base.entrance(np.random.default_rng(seed))]:
            assert 13 <= x <= 59 and 17 <= y <= 39
        assert abs(base.reaper[0] - base.hall[0]) == raids.START_DISTANCE
        # The town hall is between the Reaper and the minerals
        assert all((x - base.hall[0]) * base.side > -1 for x, _ in base.minerals)
        assert (base.reaper[0] - base.hall[0]) * base.side < 0


# Workers


@pytest.mark.parametrize("race", RAID_TRACKS)
def test_workers_only_mine_at_the_first_level(race):
    first, *others = RAID_TRACKS[race].values()

    def drawn(level):
        return {Workers(np.random.default_rng(seed), level.reactions).reaction for seed in range(50)}

    assert drawn(first) == {"mine"}
    assert all(drawn(level) == set(raids.REACTIONS) for level in others)


def test_workers_that_mine_never_react():
    workers = workers_that("mine")
    assert workers.react(0, unit(0), [unit(1), unit(2)], {1}) == ([], [])


@pytest.mark.parametrize("reaction", ["flee", "fight"])
def test_workers_react_only_when_one_is_hit(reaction):
    assert workers_that(reaction).react(0, unit(0), [unit(1)], set()) == ([], [])


def test_nearby_and_hit_workers_flee_then_go_back():
    workers = workers_that("flee")
    near, far, far_but_hit = unit(1, FLEE_RADIUS - 1), unit(2, FLEE_RADIUS + 1), unit(3, FLEE_RADIUS + 2)
    everyone = [near, far, far_but_hit]
    back, alarmed = workers.react(5, unit(0), everyone, {3})
    assert back == [] and alarmed == [near, far_but_hit]
    for step in range(6, 5 + FLEE_STEPS):
        assert workers.react(step, unit(0), everyone, set()) == ([], [])
    back, alarmed = workers.react(5 + FLEE_STEPS, unit(0), everyone, set())
    assert sorted(back) == [1, 3] and alarmed == []
    assert not workers.busy


def test_a_worker_hit_again_flees_for_longer():
    workers = workers_that("flee")
    workers.react(0, unit(0), [unit(1)], {1})
    workers.react(4, unit(0), [unit(1)], {1})
    assert workers.react(FLEE_STEPS, unit(0), [unit(1)], set()) == ([], [])
    assert workers.react(4 + FLEE_STEPS, unit(0), [unit(1)], set()) == ([1], [])


def test_a_worker_that_would_go_back_but_is_alarmed_does_not():
    workers = workers_that("flee")
    workers.react(0, unit(0), [unit(1)], {1})
    back, alarmed = workers.react(FLEE_STEPS, unit(0), [unit(1)], {1})
    assert back == [] and [w.tag for w in alarmed] == [1]


def test_the_nearest_workers_fight_back_up_to_the_limit():
    workers = workers_that("fight")
    everyone = [unit(tag, x=20 - tag) for tag in range(1, 17)]  # the last ones are nearest
    _, alarmed = workers.react(0, unit(0), everyone, {1})
    assert [w.tag for w in alarmed] == list(range(16, 16 - FIGHTERS, -1))
    # Nobody joins while all of them fight
    assert workers.react(1, unit(0), everyone, {1}) == ([], [])
    # One dies, so one takes its place
    left = [w for w in everyone if w.tag != 16]
    assert [w.tag for w in workers.react(2, unit(0), left, {1})[1]] == [16 - FIGHTERS]
    assert len(workers.react(FIGHT_STEPS, unit(0), left, set())[0]) == FIGHTERS - 1


def test_dead_workers_do_not_go_back():
    workers = workers_that("flee")
    workers.react(0, unit(0), [unit(1), unit(2)], {1})
    assert workers.react(FLEE_STEPS, unit(0), [unit(2)], set()) == ([2], [])


def test_fleeing_leads_away_from_the_reaper_and_stays_on_the_arena():
    x, y = raids.flee_to(unit(0, 30, 28), unit(1, 32, 28))
    assert (x, y) == pytest.approx((32 + raids.FLEE_DISTANCE, 28))
    x, y = raids.flee_to(unit(0, 50, 38), unit(1, 58, 39))
    assert 12 <= x <= 60 and 16 <= y <= 40


# Scripts

WORKER = {"at": (5, 0), "worker": 1}


@pytest.mark.parametrize("careful", [False, True])
def test_scripts_attack_workers_when_nobody_defends(careful):
    assert choose(RaidScript(1, careful), observation(WORKER)) == micro.ATTACK_WORKER


@pytest.mark.parametrize("careful", [False, True])
def test_scripts_keep_shooting_the_same_worker(careful):
    obs = observation(WORKER | {"targeted": 1}, cooldown=10)
    assert choose(RaidScript(1, careful), obs) == micro.KEEP


@pytest.mark.parametrize("careful", [False, True])
def test_scripts_retreat_at_low_health_until_healed(careful):
    script = RaidScript(1, careful)
    defender = {"at": (3, 0)}
    west = micro.MOVE + micro.DIRECTIONS.index("w")
    assert choose(script, observation(defender, WORKER, health=0.3)) == west
    assert choose(script, observation(defender, WORKER, health=0.9)) == west
    assert not micro.MOVE <= choose(script, observation(defender, WORKER, health=1.0)) < micro.ATTACK


def test_retreating_avoids_walls():
    walls = dict.fromkeys(micro.DIRECTIONS, 50.0) | {"w": 0.5, "nw": 0.5}
    action = choose(RaidScript(1), observation({"at": (3, 0)}, health=0.2, walls=walls))
    assert micro.DIRECTIONS[action - micro.MOVE] == "sw"


def test_each_game_remembers_its_own_retreat():
    script, defender = RaidScript(2), {"at": (3, 0)}
    script(np.stack([observation(defender, WORKER, health=0.2), observation(defender, WORKER)]))
    first, second = script(np.stack([observation(defender, WORKER, health=0.8)] * 2))
    assert micro.MOVE <= first < micro.ATTACK
    assert second == micro.ATTACK_WORKER


def test_only_the_careful_script_shoots_close_defenders_first():
    close = observation({"at": (RaidScript.CLOSE - 1, 0)}, WORKER)
    assert choose(RaidScript(1), close) == micro.ATTACK_WORKER
    assert choose(RaidScript(1, careful=True), close) == micro.ATTACK
    far = observation({"at": (RaidScript.CLOSE + 1, 0)}, WORKER)
    assert choose(RaidScript(1, careful=True), far) == micro.ATTACK_WORKER


def test_the_careful_script_backs_away_from_melee_only_while_reloading():
    script, melee = RaidScript(1, careful=True), {"at": (2, 0), "reach": 1, "targeted": 1}
    assert choose(script, observation(melee, cooldown=0)) == micro.ATTACK
    assert choose(script, observation(melee, cooldown=10)) == micro.MOVE + micro.DIRECTIONS.index("w")
    assert choose(script, observation(melee | {"reach": 6}, cooldown=10)) == micro.KEEP
