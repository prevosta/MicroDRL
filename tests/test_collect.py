"""What the dashboard makes of the tests' records."""
import json

import pytest

from dashboard.collect import KEYS, difference, likely, matchups, read_records, results, win_rate


def record(**changes):
    return dict.fromkeys(KEYS) | {
        "test": "micro-arena", "at": "2026-12-25T15:00:00Z", "commit": "abc1234", "policy": "attack-move",
        "opponent": "kiss", "enemy_race": "Zerg", "map": "Tier1MicroAIArena_v6", "round": 1, "game": "g1", "side": 1,
        "defends": True, "ours": {"Marine": 8}, "theirs": {"Zergling": 16}, "ours_left": {"Marine": 4},
        "theirs_left": {}, "ours_value": 400, "theirs_value": 400, "ours_value_left": 200, "theirs_value_left": 0,
        "won": True, "end": "kills", "frames": 300, "held_out": False,
    } | changes


def write(folder, text):
    (folder / "micro-arena").mkdir(exist_ok=True)
    (folder / "micro-arena" / "a.jsonl").write_text(text, encoding="utf-8")


def test_only_records_to_trust_are_read(tmp_path):
    old = record()
    del old["side"]
    lines = [record(), record(problem="our bot failed on 3 steps"), old]
    write(tmp_path, "\n".join(map(json.dumps, lines)) + '\nnonsense\n{"test": "micro-ar')  # the last is being written
    records, problems = read_records(tmp_path)
    assert records == [record()]
    assert [p["problem"] for p in problems] == ["our bot failed on 3 steps", "without side", "not a record"]
    assert [p["line"] for p in problems] == [2, 3, 4]


def test_the_same_seed_is_no_new_evidence(tmp_path):
    lines = [record(seed=5), record(seed=5, at="2026-12-25T16:00:00Z", won=False), record(seed=6), record(), record()]
    write(tmp_path, "\n".join(map(json.dumps, lines)) + "\n")
    records, _ = read_records(tmp_path)
    assert len(records) == 4
    assert [r["won"] for r in records if r["seed"] == 5] == [False]


def test_every_setting_counts_the_same():
    often = [record(round=1, won=True)] * 30
    rate, low, high = win_rate(often + [record(round=2, won=False)] * 10)
    assert rate == 0.5
    assert high - low > win_rate(often + [record(round=2, won=False)] * 30)[2] - win_rate(
        often + [record(round=2, won=False)] * 30)[1]


def test_compared_only_on_shared_settings():
    reference = [record(round=1, won=False)] * 20 + [record(round=2, won=True)] * 20
    model = [record(policy="army-1", round=1, won=True)] * 20 + [record(policy="army-1", round=3, won=False)] * 20
    row = next(r for r in results(reference + model) if (r["policy"], r["enemy_race"]) == ("army-1", "All"))
    assert (row["win_rate"], row["shared_settings"]) == (0.5, 1)
    assert (row["shared_win_rate"], row["reference_win_rate"], row["difference"]) == (1, 0, 1)
    assert row["conclusive"] == "yes"


def test_a_small_difference_is_not_conclusive():
    reference = [record(won=n < 5) for n in range(10)]
    model = [record(policy="army-1", won=n < 6) for n in range(10)]
    row = next(r for r in results(reference + model) if (r["policy"], r["enemy_race"]) == ("army-1", "All"))
    assert row["difference"] == pytest.approx(0.1) and row["conclusive"] == "no"
    assert row["difference_low"] < 0 < row["difference_high"]


def test_without_a_reference_nothing_is_compared():
    row, _ = results([record(policy="army-1")])
    assert row["difference"] is None and row["conclusive"] is None


def test_difference_of_known_rates():
    """Newcombe's example, 56 of 70 against 48 of 80: 0.20, from 0.0524 to 0.3339."""
    gap = difference((0.8, *likely(0.8, 70)), (0.6, *likely(0.6, 80)))
    assert gap == pytest.approx((0.2, 0.0524, 0.3339), abs=1e-3)


def test_sides_matter_in_army_fights_only():
    """In the micro arena the side is only the player number."""
    for test, shared in (("micro-arena", 1), ("army-fights", 0)):
        rows = results([record(test=test, side=1), record(test=test, side=2, policy="army-1")])
        assert [r["shared_settings"] for r in rows if r["policy"] == "army-1"] == [shared, shared]


def test_results_for_each_race_and_all_together():
    rows = results([record(), record(enemy_race="Protoss", won=False), record(enemy_race="Protoss", won=False)])
    assert {r["enemy_race"]: (r["played"], r["win_rate"]) for r in rows} == {
        "All": (3, 0.5), "Protoss": (2, 0), "Zerg": (1, 1)}


def test_matchups_show_the_armies():
    rows = matchups([record(round=10), record(round=2, ours={"Marauder": 2, "Marine": 8}, end="time", won=False)])
    assert [r["round"] for r in rows] == [2, 10]
    assert rows[0]["ours"] == "8 Marine + 2 Marauder" and rows[0]["time_up"] == 1
    assert rows[1]["value_left"] == 0.5


def test_the_same_armies_are_one_matchup_on_all_maps():
    row, = matchups([record(held_out=True), record(), record(won=False)])
    assert (row["held_out"], row["played"]) == ("partly", 3)


def test_fights_at_a_base_are_shown_apart():
    fight = {"test": "army-fights", "round": None, "defends": None}
    records = [record(**fight, place="1 open"), record(**fight, place="1 base", won=False)]
    assert {(r["enemy_race"], r["ground"]): r["win_rate"] for r in results(records)} == {
        ("All", "All"): 0.5, ("Zerg", "All"): 0.5, ("All", "no base"): 1, ("All", "base"): 0}
    assert {r["ground"]: r["win_rate"] for r in matchups(records)} == {"no base": 1, "base": 0}
