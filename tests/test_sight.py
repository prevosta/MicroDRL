"""Hiding enemies that our units could not see, without the game."""
import numpy as np
import pytest
from s2clientprotocol import raw_pb2

from missions import attack_the_enemy
from sight import Sight
from test_view import DEPOT, GROUND, MARINE, ZERGLING, enemy, look, seeing, unit, value

HEIGHT = np.zeros(GROUND.shape)
HEIGHT[:, 26:] = 2  # a cliff
US = [unit(1, MARINE, 20, 30)]


def hidden(others, ours=US, height=None, sight=None):
    v = seeing(height=height)
    return (sight or Sight([enemy(99, ZERGLING, 60, 30)])).look([*ours, *others], v.kinds, v.terrain)


@pytest.mark.parametrize("x, height, seen", [(29.5, None, True), (29.7, None, False), (24, HEIGHT, True), (28, HEIGHT, False)])
def test_what_a_marine_sees(x, height, seen):
    assert (11 not in hidden([enemy(11, ZERGLING, x, 30)], height=height)[0]) == seen


def test_height_does_not_matter_when_one_of_them_flies():
    above, flying = enemy(11, ZERGLING, 28, 30), unit(1, MARINE, 20, 30, is_flying=True)
    assert not hidden([above], [flying], HEIGHT)[0]
    assert not hidden([enemy(11, ZERGLING, 28, 30, is_flying=True)], height=HEIGHT)[0]


def test_units_share_what_they_see():
    assert not hidden([enemy(11, ZERGLING, 40, 30)], [*US, unit(2, MARINE, 35, 30)])[0]


def test_the_commander_knows_only_what_was_seen():
    start = [enemy(11, ZERGLING, 60, 30), enemy(12, ZERGLING, 62, 30)]
    sight = Sight(start)
    moved = [enemy(11, ZERGLING, 50, 30), enemy(12, ZERGLING, 52, 30)]
    assert hidden(moved, sight=sight) == ({11, 12}, attack_the_enemy(start))
    near = [enemy(11, ZERGLING, 25, 30), moved[1]]
    assert hidden(near, sight=sight) == ({12}, attack_the_enemy(near[:1]))
    assert hidden(moved, sight=sight) == ({11, 12}, attack_the_enemy(near[:1]))


def test_buildings_stay_known():
    sight, depot = Sight([enemy(11, ZERGLING, 60, 30)]), enemy(30, DEPOT, 28, 30)
    assert hidden([depot], [unit(1, MARINE, 10, 30)], sight=sight)[0] == {30}
    assert not hidden([depot], sight=sight)[0]
    assert not hidden([depot], [unit(1, MARINE, 10, 30)], sight=sight)[0]


def observe(v, others, frame, hide=(), dead=()):
    raw = raw_pb2.ObservationRaw(units=[*US, *others], event={"dead_units": dead})
    return v.build(raw, frame, US, [attack_the_enemy([enemy(11, ZERGLING, 60, 30)])], 1.0, {}, frozenset(hide))[0]


def test_a_hidden_enemy_is_the_same_as_one_missing_from_the_data():
    ling, other = enemy(11, ZERGLING, 28, 30), enemy(12, ZERGLING, 29, 30)
    kept, missing = seeing(), seeing()
    for v in (kept, missing):
        look(v, US, [ling, other])
    moved = enemy(11, ZERGLING, 35, 30)
    inputs = observe(kept, [moved, other], 4, hide=[11])
    np.testing.assert_array_equal(inputs, observe(missing, [other], 4))
    assert value(inputs, "enemies1.x") == 0.8
    # It dies, but we did not see that
    assert value(observe(kept, [other], 8, dead=[11]), "enemies1.unseen") == 0.1


def test_a_game_that_hides_enemies_itself_is_believed():
    """Whatever the rule says: near but not shown is hidden, far but shown is not."""
    near, far = enemy(11, ZERGLING, 21, 30, display_type=raw_pb2.Hidden), enemy(12, ZERGLING, 60, 30)
    away, mission = hidden([near, far], sight=Sight([near], hidden_map=True))
    assert away == {11} and mission.place == (60, 30)
