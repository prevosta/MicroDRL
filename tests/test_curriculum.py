"""The curriculum: mastering levels, opening tracks, and how often each level is played."""
import pytest

from curriculum import (
    ALL_LEVELS, MASTERED, NEWEST, OPENS_AFTER, RAID_LEVELS, RAID_SHARE, TRACKS, UPGRADES, WINDOW, Curriculum,
)
from raids import RAID_TRACKS

ENOUGH = round(MASTERED * WINDOW)


def play(curriculum, level, won, lost=0):
    """Record lost fights, then won ones. Returns the tracks that moved up."""
    results = [False] * lost + [True] * won
    return [track for track in (curriculum.record(level, r) for r in results) if track]


def master(curriculum, track):
    """Win at the current level of a track until it moves up."""
    assert play(curriculum, curriculum.current(track), WINDOW) == [track]


@pytest.mark.parametrize("raids", [False, True])
def test_starts_at_the_first_level_of_every_track(raids):
    curriculum = Curriculum(raids=raids)
    tracks = TRACKS | RAID_TRACKS if raids else TRACKS
    assert {t: curriculum.current(t) for t in curriculum.levels} == {t: next(iter(ls)) for t, ls in tracks.items()}


def test_level_names_are_unique():
    # Results are matched to tracks by the level's name
    names = [name for track in [*TRACKS.values(), *RAID_TRACKS.values()] for name in track]
    assert len(names) == len(set(names)) == len(ALL_LEVELS | RAID_LEVELS)


def test_upgrades_belong_to_levels():
    assert set(UPGRADES) <= set(ALL_LEVELS)


def test_a_level_needs_a_full_window():
    curriculum = Curriculum()
    assert play(curriculum, "1 zergling", WINDOW - 1) == []
    assert play(curriculum, "1 zergling", 1) == ["zerglings"]
    assert curriculum.current("zerglings") == "2 zergling"


def test_a_level_is_mastered_with_just_enough_wins():
    assert play(Curriculum(), "1 zergling", ENOUGH - 1, lost=WINDOW - ENOUGH + 1) == []
    assert play(Curriculum(), "1 zergling", ENOUGH, lost=WINDOW - ENOUGH) == ["zerglings"]


def test_only_the_latest_fights_count():
    assert play(Curriculum(), "1 zergling", WINDOW, lost=5 * WINDOW) == ["zerglings"]


def test_wins_do_not_carry_over_to_the_next_level():
    curriculum = Curriculum()
    master(curriculum, "zerglings")
    assert play(curriculum, "2 zergling", WINDOW - 1) == []


def test_repeated_earlier_levels_do_not_count():
    curriculum = Curriculum({"zerglings": 2})
    assert play(curriculum, "1 zergling", 2 * WINDOW) == []
    assert curriculum.current("zerglings") == "3 zergling"


def test_the_last_level_stays():
    last = len(TRACKS["zealots"]) - 1
    curriculum = Curriculum({"zealots": last})
    assert play(curriculum, curriculum.current("zealots"), 2 * WINDOW) == []
    assert curriculum.levels["zealots"] == last


@pytest.mark.parametrize("track", OPENS_AFTER)
def test_a_track_opens_once_its_level_is_mastered(track):
    first, level = OPENS_AFTER[track]
    curriculum = Curriculum()
    while curriculum.current(first) != level:
        master(curriculum, first)
    assert not curriculum.is_open(track)
    assert next(iter(TRACKS[track])) not in curriculum.weights()
    master(curriculum, first)
    assert curriculum.is_open(track)
    assert next(iter(TRACKS[track])) in curriculum.weights()


@pytest.mark.parametrize("raids", [False, True])
@pytest.mark.parametrize("level", [0, 1, 2])
def test_weights_share_the_fights_between_open_tracks(raids, level):
    tracks = TRACKS | RAID_TRACKS if raids else TRACKS
    levels = {track: min(level, len(track_levels) - 1) for track, track_levels in tracks.items()}
    curriculum = Curriculum(levels, raids)
    weights = curriculum.weights()
    assert sum(weights.values()) == pytest.approx(1)
    opened = [track for track in tracks if curriculum.is_open(track)]
    total = sum(RAID_SHARE if track in RAID_TRACKS else 1 for track in opened)
    for track in opened:
        share = sum(weights.get(name, 0) for name in tracks[track])
        assert share == pytest.approx((RAID_SHARE if track in RAID_TRACKS else 1) / total)
        assert weights[curriculum.current(track)] == pytest.approx((NEWEST if levels[track] else 1) * share)
        # Levels that are not reached are not played
        assert not set(weights) & set(list(tracks[track])[levels[track] + 1 :])


def test_raids_are_only_played_when_asked_for():
    assert not set(Curriculum().weights()) & set(RAID_LEVELS)
    assert set(Curriculum(raids=True).weights()) & set(RAID_LEVELS)


def test_continues_from_saved_levels():
    # Also from a run without raids, or with tracks that are gone by now
    curriculum = Curriculum({"zerglings": 3, "a track of long ago": 2}, raids=True)
    assert curriculum.current("zerglings") == "4 zergling"
    assert curriculum.current("raid zerg") == "raid zerg 1:miners"
