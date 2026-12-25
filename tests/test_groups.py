"""Fights of groups without the game: the ladder's rules, and what each unit is credited with."""
import numpy as np
import pytest
from sc2.ids.unit_typeid import UnitTypeId

import groups
import micro
from conftest import make_unit
from env import MAX_STEPS, OWN_DAMAGE_WEIGHT, TIME_COST
from groups import GROUP_LEVELS, GROUP_TRACKS, OWN_PART, GroupEnv, GroupFight, damage_dealt

R, Z, H = UnitTypeId.REAPER, UnitTypeId.ZERGLING, UnitTypeId.HELLION


def reaper(tag, health=60, cooldown=0, target=0):
    return make_unit(R, tag, 20, 20, micro.SELF, health=health, weapon_cooldown=cooldown, engaged_target_tag=target)


def zergling(tag, health=35):
    return make_unit(Z, tag, 30, 20, health=health, health_max=35)


def by_tag(*units):
    return {u.tag: u for u in units}


@pytest.fixture
def env():
    """A GroupEnv in the middle of a fight of 2 Reapers against 2 Zerglings, without a game."""
    env = GroupEnv.__new__(GroupEnv)
    env.ours, env.enemies = by_tag(reaper(1), reaper(2)), by_tag(zergling(11), zergling(12))
    env.seats, env.seat_count, env.own_total, env.enemy_total = [1, 2], 3, 120, 70
    env.timer, env.defending = 0, True
    return env


def test_the_rounds_of_the_ladder_are_the_last_levels():
    assert GROUP_LEVELS["10 reaper against 27 fast zergling"] == GroupFight(((R, 10),), ((Z, 27),), groups.SPEED)
    assert GROUP_LEVELS["8 reaper against 20 fast zergling"] == GroupFight(((R, 8),), ((Z, 20),), groups.SPEED)
    army = ((R, 6), (H, 3))
    assert GROUP_LEVELS["6 reaper+3 hellion against the same"] == GroupFight(army, army)
    assert len(GROUP_LEVELS) == sum(map(len, GROUP_TRACKS.values()))


def test_a_side_wins_by_killing_the_other(env):
    assert env._result() is None
    env.enemies = {}
    assert env._result() == 1
    env.ours = {}
    assert env._result() == 0.5
    env.enemies = by_tag(zergling(11))
    assert env._result() == 0


@pytest.mark.parametrize("defending", [True, False])
def test_the_defender_wins_when_time_runs_out(env, defending):
    env.defending = defending
    env.timer = MAX_STEPS - 1
    assert env._result() is None
    env.timer = MAX_STEPS
    assert env._result() == float(defending)


def test_damage_goes_to_the_unit_that_shot():
    before = by_tag(reaper(1), reaper(2, cooldown=10, target=11))
    now = by_tag(reaper(1, cooldown=16, target=11), reaper(2, cooldown=6, target=11))
    assert damage_dealt(before, now, {11: 8, 12: 5}) == {1: 8}


def test_units_that_shoot_the_same_enemy_share_its_damage():
    before, now = by_tag(reaper(1), reaper(2)), by_tag(reaper(1, 60, 16, 11), reaper(2, 60, 16, 11))
    assert damage_dealt(before, now, {11: 10}) == {1: 5, 2: 5}


def test_the_target_of_a_killing_shot_is_known_from_before():
    # Once the enemy is dead, the game no longer names it as the target
    before, now = by_tag(reaper(1, target=11)), by_tag(reaper(1, cooldown=16))
    assert damage_dealt(before, now, {11: 4}) == {1: 4}


def test_nobody_is_credited_for_shots_without_damage_or_by_the_dead():
    before = by_tag(reaper(1, target=11), reaper(2, target=12))
    assert damage_dealt(before, by_tag(reaper(1, cooldown=16, target=11)), {11: 0, 12: 7}) == {}


def test_rewards_mix_the_group_and_the_unit(env):
    ours, enemies = env.ours, env.enemies
    # Reaper 1 shoots a Zergling for 7, Reaper 2 loses 12
    env.ours = by_tag(reaper(1, 60, 16, 11), reaper(2, 48))
    env.enemies = by_tag(zergling(11, 28), zergling(12))
    group = 7 / 70 - OWN_DAMAGE_WEIGHT * 12 / 120
    first, second, unused = env._rewards(ours, enemies)
    assert first == pytest.approx((1 - OWN_PART) * group + OWN_PART * 2 * 7 / 70)
    assert second == pytest.approx((1 - OWN_PART) * group - OWN_PART * OWN_DAMAGE_WEIGHT * 12 / 60)
    assert unused == 0
    # Together, the own parts are worth as much as the group's
    assert first + second == pytest.approx(2 * group)


def test_a_dead_unit_still_gets_the_share_of_the_group(env):
    ours, enemies = by_tag(reaper(1)), env.enemies
    env.ours, env.enemies = by_tag(reaper(1, 60, 16, 11)), by_tag(zergling(11, 28), zergling(12))
    assert env._rewards(ours, enemies)[1] == pytest.approx((1 - OWN_PART) * 7 / 70)


def test_only_the_attacker_pays_for_time(env):
    assert env._rewards(env.ours, env.enemies).tolist() == [0, 0, 0]
    env.defending = False
    cost = pytest.approx(-TIME_COST / MAX_STEPS)
    assert env._rewards(env.ours, env.enemies).tolist() == [cost, cost, 0]


def test_other_units_attack_toward_the_nearest_enemy(env):
    near, far = make_unit(Z, 11, 24, 20), make_unit(Z, 12, 50, 20)
    order, = env._attack([make_unit(H, 5, 20, 20, micro.SELF)], [far, near])
    assert order.unit_tags == [5] and (order.target_world_space_pos.x, order.target_world_space_pos.y) == (24, 20)
