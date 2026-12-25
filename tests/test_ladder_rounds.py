"""How ladder_test.py follows the rounds of a game."""
from collections import Counter

import pytest

from ladder_test import Rounds, likely, summary

NONE = Counter()


def play(rounds, *steps):
    return [rounds.update(frame, Counter(ours), Counter(theirs)) for frame, (ours, theirs) in enumerate(steps)]


def test_kills_decide():
    rounds = Rounds(player=1)
    started = play(rounds, ({}, {}), ({"Reaper": 2}, {"Marine": 1}), ({"Reaper": 1}, {}), ({"Reaper": 1}, {}), ({}, {}))
    assert started == [False, True, False, False, False]
    result, = rounds.results
    assert result["won"] and result["end"] == "kills"
    assert (result["left"], result["theirs_left"], result["frames"]) == (1, 0, 1)


@pytest.mark.parametrize("player, winners", [(1, [True, False]), (2, [False, True])])
def test_the_defender_wins_when_the_time_is_up(player, winners):
    """Player 2 attacks in the first round, and the sides swap every round."""
    rounds = Rounds(player)
    armies = {"Reaper": 2}, {"Marine": 1}
    play(rounds, armies, armies, ({}, {}), armies, ({}, {}))
    assert [r["won"] for r in rounds.results] == winners
    assert all(r["end"] == "time" and r["left"] == 2 for r in rounds.results)


def test_likely_range():
    assert likely(0, 10) == (0, pytest.approx(0.278, abs=0.001))
    low, high = likely(50, 100)
    assert low == pytest.approx(0.404, abs=0.001) and high == pytest.approx(0.596, abs=0.001)


def test_summary():
    rounds = Rounds(player=1)
    play(rounds, ({"Reaper": 2}, {"Marine": 1}), ({"Reaper": 2}, {}), ({}, {}), ({"Reaper": 2}, {"Marine": 1}), ({}, {"Marine": 1}), ({}, {}))
    result = summary(rounds.results)["2 Reaper vs 1 Marine"]
    assert (result["rounds"], result["wins"], result["left"], result["theirs_left"]) == (2, 0.5, 1, 0.5)
