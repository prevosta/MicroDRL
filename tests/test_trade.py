"""Whom to shoot and when to leave, for the best trade. Without the game."""
import numpy as np
import pytest

from army_test import WORKER
import trade
from trade import pull_back, scores, shoot_best
from view import ATTACK_ENEMY, ATTACK_MOVE, INPUTS, N_ACTIONS, N_INPUTS, STEPS

MARINE = {"cost": 50, "health": 45, "our_hit": 6, "its_hit": 6, "reach": 5, "period": 0.86, "speed": 3.15}
ZEALOT = {"cost": 100, "health": 150, "our_hit": 5, "its_hit": 16, "reach": 0.1, "period": 1.2, "speed": 3.15}
STALKER = {"cost": 175, "health": 160, "our_hit": 5, "its_hit": 13, "reach": 6, "period": 1.87, "speed": 4.13}
PROBE = {"cost": 50, "worker": 1, "health": 40, "our_hit": 6, "its_hit": 5, "reach": 0.1, "period": 1.5, "speed": 3.94}
BANELING = {"cost": 50, "health": 30, "our_hit": 6, "its_hit": 0, "reach": 0.1, "period": 0, "speed": 3.5, "area_damage": 35}


def seen(*enemies, health=45, allies=3):
    """The inputs of a Marine with these enemies, 3 cells to its east unless they say another distance."""
    inputs, allowed = np.zeros((1, N_INPUTS)), np.zeros((1, N_ACTIONS), dtype=bool)
    allowed[0, STEPS : STEPS + 8] = allowed[0, ATTACK_MOVE] = True

    def put(name, value):
        inputs[0, INPUTS.index(name)] = value / trade.SCALE.get(name.split(".")[1], 1)

    for name, value in {"cost": 50, "health": health, "health_share": health / 45, "period": 0.86, "range": 5, "speed": 3.15}.items():
        put(f"unit.{name}", value)
    for k in range(allies):
        put(f"allies{k + 1}.present", 1)
    for k, enemy in enumerate(enemies):
        enemy = {"distance": 3, "present": 1} | enemy
        for name, value in enemy.items():
            put(f"enemies{k + 1}.{name}", value)
        inputs[0, INPUTS.index(f"enemies{k + 1}.x")] = enemy["distance"] / 10
        allowed[0, ATTACK_ENEMY + k] = True
    return inputs, allowed


def chosen(*enemies, **options):
    return shoot_best(*seen(*enemies), **options)[0] - ATTACK_ENEMY


def test_among_equals_the_weakest_dies_first():
    assert chosen(MARINE, MARINE | {"health": 20}, MARINE | {"health": 30}) == 1


def test_value_and_danger_say_different_things():
    cheap_but_dangerous, dear_but_harmless = MARINE | {"its_hit": 30}, MARINE | {"cost": 150, "its_hit": 1}
    assert chosen(cheap_but_dangerous, dear_but_harmless, danger=False) == 1
    assert chosen(cheap_but_dangerous, dear_but_harmless, value=False) == 0


def test_the_longer_it_takes_to_kill_the_less_it_pays():
    fresh, hurt = scores(seen(ZEALOT, ZEALOT | {"health": 30})[0])[0, :2]
    assert hurt > 4 * fresh


def test_a_worker_counts_its_own_number_and_the_same_as_in_the_tests():
    assert trade.WORKER == WORKER
    one, two = (scores(seen(PROBE)[0], danger=False, worker=w)[0, 0] for w in (50, 100))
    assert two == pytest.approx(2 * one)


def test_what_a_worker_counts_decides_if_it_goes_before_a_fighter():
    """At its price a Marine goes first, at 100 the Probe does. Whether that is too much is to be measured."""
    assert chosen(PROBE, MARINE, worker=50) == 1
    assert chosen(PROBE, MARINE, worker=100) == 0


def test_a_baneling_that_reaches_many_goes_first():
    assert chosen(ZEALOT, BANELING) == 1


def test_a_unit_keeps_its_target_and_leaves_those_that_die_anyway():
    assert chosen(MARINE | {"health": 36}, MARINE | {"health": 42, "our_target": 1}) == 1
    assert chosen(MARINE | {"health": 18}, MARINE | {"health": 42, "our_target": 1}) == 0  # clearly better
    assert chosen(MARINE | {"health": 6, "attackers": 2}, MARINE) == 1
    assert chosen(MARINE | {"health": 6, "attackers": 2}) == 0  # there is nobody else


def test_out_of_range_nobody_is_shot():
    assert shoot_best(*seen(MARINE | {"distance": 7}))[0] == ATTACK_MOVE


@pytest.mark.parametrize("enemy, health, allies, leaves", [
    (ZEALOT | {"distance": 0.5}, 30, 3, True),
    (ZEALOT | {"distance": 0.5}, 45, 3, False),  # not hurt enough
    (ZEALOT | {"distance": 0.5}, 30, 1, False),  # nobody else fights on
    (ZEALOT | {"distance": 4}, 30, 3, False),  # he cannot hit it now
    (STALKER, 20, 3, False),  # faster, and he reaches farther
    (MARINE, 10, 3, True),  # as fast, but not faster
])
def test_when_a_hurt_unit_leaves(enemy, health, allies, leaves):
    action = pull_back(*seen(enemy, health=health, allies=allies))[0]
    assert (action >= STEPS) == leaves
