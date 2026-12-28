"""What the dashboard makes of the tests' records."""
import json
from datetime import datetime, timezone

import pytest

from dashboard import collect
from dashboard.collect import KEYS, difference, likely, matchups, read_records, read_runs, results, snapshots, win_rate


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


def test_a_fight_taught_later_is_kept_out_for_no_policy(tmp_path):
    adepts, banelings = {"theirs": {"Adept": 7}}, {"theirs": {"Baneling": 7}}
    with_upgrades = adepts | {"ours_upgrades": ["Stimpack"], "theirs_upgrades": []}
    old, new = {"policy": "army/old"}, {"policy": "army/new"}
    lines = [army_fight(**old, **changes) for changes in (
        {"map": "A"}, {"map": "B", "held_out": True}, adepts | {"map": "A", "held_out": True},
        adepts | {"map": "B", "held_out": True}, banelings | {"map": "A", "held_out": True},
        with_upgrades | {"map": "A", "held_out": True})]
    write(tmp_path, "\n".join(map(json.dumps, lines)) + "\n")
    assert read_records(tmp_path)[0] == lines  # nobody was taught: as the records say
    lines += [army_fight(**new, **adepts, map="A"), army_fight(**new, **adepts, map="B", held_out=True)]
    write(tmp_path, "\n".join(map(json.dumps, lines)) + "\n")
    assert [r["held_out"] for r in read_records(tmp_path)[0]] == [False, True, False, True, True, True, False, True]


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
    row = results([record(policy="army-1")])[0]
    assert row["difference"] is None and row["conclusive"] is None


def test_difference_of_known_rates():
    """Newcombe's example, 56 of 70 against 48 of 80: 0.20, from 0.0524 to 0.3339."""
    gap = difference((0.8, *likely(0.8, 70)), (0.6, *likely(0.6, 80)))
    assert gap == pytest.approx((0.2, 0.0524, 0.3339), abs=1e-3)


def test_sides_matter_in_army_fights_only():
    """In the micro arena the side is only the player number."""
    for test, shared in (("micro-arena", 1), ("army-fights", 0)):
        rows = results([record(test=test, place="1 open", side=1),
                        record(test=test, place="1 open", side=2, policy="army-1")])
        assert [r["shared_settings"] for r in rows if r["policy"] == "army-1"] == [shared] * 4


def test_results_for_each_race_and_all_together():
    rows = results([record(), record(enemy_race="Protoss", won=False), record(enemy_race="Protoss", won=False)])
    assert {r["enemy_race"]: (r["played"], r["win_rate"]) for r in rows if r["held_out"] == "all"} == {
        "All": (3, 0.5), "Protoss": (2, 0), "Zerg": (1, 1)}


def test_matchups_show_the_armies():
    rows = matchups([record(round=10), record(round=2, ours={"Marauder": 2, "Marine": 8}, end="time", won=False)])
    assert [r["round"] for r in rows] == [2, 10]
    assert rows[0]["ours"] == "8 Marine + 2 Marauder" and rows[0]["time_up"] == 1
    assert rows[1]["value_left"] == 0.5


def test_the_same_armies_are_one_matchup_on_all_maps():
    row, = matchups([record(held_out=True), record(), record(won=False)])
    assert (row["held_out"], row["played"]) == ("partly", 3)


def army_fight(place="1 open", **changes):
    return record(**{"test": "army-fights", "round": None, "defends": None, "place": place, "ours": {"Marine": 16},
                     "theirs": {"Zergling": 34}} | changes)


def test_added_fights_do_not_move_the_headline():
    first = {"ours": {"Marine": 10}, "theirs": {"Zergling": 20}}
    added = [army_fight("1 base", won=False), army_fight(**first, won=False), army_fight("13 open", won=False),
             army_fight(ours={"Marine": 11}, won=False)]
    rates = {r["fights"]: r["win_rate"] for r in results([army_fight(), *added]) if r["held_out"] == "all"}
    assert rates == {"version 1": 1, "at a base": 0, "first training": 0, "other": 0}


def test_maps_kept_out_of_training_are_a_set_of_their_own():
    first = {"ours": {"Marine": 10}, "theirs": {"Zergling": 20}}
    fights = [army_fight(**first), army_fight(**first, set=None, held_out=True, won=False), army_fight(held_out=True)]
    rates = {r["fights"]: r["win_rate"] for r in results(fights) if r["held_out"] == "all"}
    assert rates == {"first training": 1, "first training, new maps": 0, "version 1": 1}


def test_the_headline_needs_the_whole_set(monkeypatch):
    monkeypatch.setattr(collect, "VERSION_1_SETTINGS", 2)

    def complete(*records):
        return next(r for r in results(records) if (r["enemy_race"], r["held_out"]) == ("All", "all"))["complete"]
    assert complete(army_fight(), army_fight()) == "no"
    assert complete(army_fight(), army_fight(side=2, held_out=True)) == "yes"


def test_the_records_own_set_counts():
    assert {r["fights"] for r in results([army_fight(set="v2")])} == {"v2"}
    assert {r["fights"] for r in results([army_fight(set="fresh-v1")])} == {"fresh fights"}
    assert {r["fights"] for r in results([army_fight(set="hard-v1")])} == {"harder fights"}
    assert {r["fights"] for r in results([army_fight(set=None)])} == {"other"}
    repeated = {"ours": {"Marine": 10}, "theirs": {"Zergling": 20}, "set": None}
    assert {r["fights"] for r in results([army_fight(**repeated)])} == {"first training"}
    assert {r["fights"] for r in results([army_fight("1 base", **repeated)])} == {"other"}


def training(folder, fights, ended=None):
    folder.mkdir()
    (folder / "run.json").write_text(json.dumps({
        "run": "army/first", "at": "2026-12-25T15:00:00Z", "commit": "abc1234", "seed": 0, "decisions_planned": 9000,
        "fights": ["A"], "maps": [], "opponent": "attack-move", "variant": "first", "from": None, "settings": {}}))
    lines = [json.dumps({"at": "2026-12-25T15:10:00Z", "decisions": 10 * (n + 1), "fight": "A", "won": won,
                         "ours_value": 100, "ours_value_left": 100 * won, "theirs_value": 100, "theirs_value_left": 0,
                         "picked": {"attack": 1, "move": 3}}) for n, won in enumerate(fights)]
    (folder / "fights.jsonl").write_text("".join(line + "\n" for line in lines) + '{"at": "20')
    if ended:
        (folder / "end.json").write_text(json.dumps({"at": "2026-12-25T15:11:00Z", "decisions": 1, "reason": ended}))


def test_a_training_as_it_learns(tmp_path):
    training(tmp_path / "first", [False] * 200 + [True] * 200)
    soon, later = (datetime(2026, 12, 25, 15, minute, tzinfo=timezone.utc) for minute in (15, 25))
    (run,), curve, picks = read_runs(tmp_path, soon)
    assert (run["state"], run["decisions"], run["fights"]) == ("running", 4000, 400)
    assert run["fog"] is False  # trainings from before there was a choice do not say
    assert (curve[0]["decisions"], curve[0]["win_rate"]) == (2000, 0)
    assert (curve[-1]["decisions"], curve[-1]["win_rate"], len(curve)) == (4000, 1, 101)
    assert [(p["part"], p["action"], p["share"]) for p in picks[:2]] == [
        ("first", "move", 0.75), ("first", "attack", 0.25)]
    assert read_runs(tmp_path, later)[0][0]["state"] == "stopped without a reason"


def test_a_training_that_ended_or_has_no_fights_yet(tmp_path):
    training(tmp_path / "a", [], ended="done")
    (run,), curve, picks = read_runs(tmp_path, datetime(2026, 12, 25, 15, 1, tzinfo=timezone.utc))
    assert (run["state"], run["decisions"], curve, picks) == ("done", 0, [], [])


def test_lessons_alone_are_no_repeat(tmp_path):
    for name, minute, weight in (("solo-3", 10, "1"), ("solo-5", 20, "3")):
        training(tmp_path / name, [], ended="done")
        file = tmp_path / name / "run.json"
        file.write_text(json.dumps(json.loads(file.read_text()) | {
            "run": f"army/{name}", "at": f"2026-12-25T15:{minute}:00Z", "decisions_planned": 0,
            "teach": [["step-back", weight, "9 Reaper vs 12 Zealot"]]}))
    runs, _, _ = read_runs(tmp_path, datetime(2026, 12, 25, 16, tzinfo=timezone.utc))
    assert [r["repeats"] for r in runs] == [None, None]


def test_a_repeat_differs_only_in_seed_and_length(tmp_path):
    def run(name, minute, **changes):
        training(tmp_path / name, [], ended="done")
        file = tmp_path / name / "run.json"
        file.write_text(json.dumps(json.loads(file.read_text()) | {
            "run": f"army/{name}", "at": f"2026-12-25T15:{minute}:00Z", "settings": {"learning_rate": 0.1}} | changes))
    run("third", 10)
    run("again", 20, seed=1, decisions_planned=90, settings={"learning_rate": 0.1, "new_option": None})
    run("fourth", 30, settings={"learning_rate": 0.2})
    run("other", 40, **{"from": "runs/army/copy/model.zip"})
    runs, _, _ = read_runs(tmp_path, datetime(2026, 12, 25, 16, tzinfo=timezone.utc))
    assert {r["run"]: r["repeats"] for r in runs} == {
        "army/third": None, "army/again": "army/third", "army/fourth": None, "army/other": None}


def test_snapshots_next_to_scripts_in_the_same_fights():
    snapshot = {"policy": "army/first", "fight": "A"}
    rows = snapshots([
        army_fight(**snapshot, decisions=100, won=False), army_fight(**snapshot, decisions=200), army_fight(),
        army_fight("2 open", won=False), army_fight("2 open", policy="focus-fire"),
        army_fight(policy="army/first+drawn"),
    ], [])
    assert [(r["policy"], r["decisions"], r["win_rate"]) for r in rows] == [
        ("army/first", 100, 0), ("army/first", 200, 1), ("attack-move", None, 1)]


def test_a_snapshot_tested_with_hidden_enemies_belongs_to_its_run():
    snapshot = {"fight": "A", "decisions": 100}
    rows = snapshots([army_fight(**snapshot, policy="army/first"), army_fight(),
                      army_fight(**snapshot, policy="army/first+fog", won=False)], [])
    assert [(r["run"], r["policy"], r["win_rate"]) for r in rows] == [
        ("army/first", "army/first", 1), ("army/first", "army/first+fog", 0), ("army/first", "attack-move", 1)]


def test_scripts_are_shown_before_the_first_snapshot():
    run = {"run": "army/first", "trained_on": "A", "opponent": "kiss", "maps": ["Tier1MicroAIArena_v6"], "start": None,
           "fog": False}
    rows = snapshots([army_fight(fight="A"), army_fight("1 base", fight="A", won=False),
                      army_fight(fight="A", map="Other", won=False),
                      army_fight(fight="B", ours={"Marine": 10}, won=False)], [run])
    assert [(r["run"], r["policy"], r["played"], r["win_rate"]) for r in rows] == [("army/first", "attack-move", 1, 1)]


def test_a_training_can_have_a_fight_against_two_scripts():
    """Its own name of the fight says which, as in the curves. The tests' records do not."""
    run = {"run": "army/first", "trained_on": "A, A against focus-fire", "opponent": "kiss",
           "maps": ["Tier1MicroAIArena_v6"], "start": None, "fog": False}
    other = {"opponent": "focus-fire", "won": False}
    scripts = [army_fight(fight="A"), army_fight(fight="A", **other)]
    snapshot = {"fight": "A", "policy": "army/first", "decisions": 100}
    lines = [("A", "kiss", None, 1), ("A against focus-fire", "focus-fire", None, 0)]
    points = [("A", "kiss", 100, 1), ("A against focus-fire", "focus-fire", 100, 0)]
    for more, expected in (([], lines), ([army_fight(**snapshot), army_fight(**snapshot, **other)], points + lines)):
        rows = snapshots(scripts + more, [run])
        assert {(r["fight"], r["opponent"], r["decisions"], r["win_rate"]) for r in rows} == set(expected)
        assert len(rows) == len(expected)


def test_a_training_is_shown_next_to_the_model_it_started_from():
    run = {"run": "army/third", "trained_on": "A", "opponent": "kiss", "maps": ["Tier1MicroAIArena_v6"],
           "start": "army/copy", "fog": False}
    tests = [army_fight(fight="A", policy=policy) for policy in ("army/copy", "army/copy+fog", "army/first")]
    for more in ([], [army_fight(fight="A", policy="army/third", decisions=100)]):  # before and after its first test
        rows = snapshots(tests + more, [run])
        assert [r["policy"] for r in rows if r["decisions"] is None] == ["army/copy"]
    assert [r["policy"] for r in snapshots(tests, [run | {"fog": True}])] == ["army/copy+fog"]


def test_the_model_that_a_training_started_from(tmp_path):
    training(tmp_path / "third", [], ended="done")
    file = tmp_path / "third/run.json"
    for model, start in ((None, None), ("C:/x/runs/army/copy/model.zip", "army/copy"),
                         ("runs/army/first/best.zip", "army/first/best"), ("runs/army/first/snapshots/1.zip", None)):
        file.write_text(json.dumps(json.loads(file.read_text()) | {"from": model}))
        assert read_runs(tmp_path, datetime.now(timezone.utc))[0][0]["start"] == start


def test_the_same_fight_at_two_points_of_a_training_is_kept(tmp_path):
    lines = [record(seed=1, decisions=100), record(seed=1, decisions=200), record(seed=1, decisions=200)]
    write(tmp_path, "\n".join(map(json.dumps, lines)) + "\n")
    assert len(read_records(tmp_path)[0]) == 2


def test_fights_with_upgrades_are_apart():
    plain = record(test="army-fights", round=None, place="1 open", ours={"Marine": 10}, theirs={"Marine": 10}, seed=1,
                   set="v1")
    ours = plain | {"ours_upgrades": ["Stimpack", "Combat Shield"], "theirs_upgrades": [], "won": False}
    both = ours | {"theirs_upgrades": ["Combat Shield", "Stimpack"]}
    assert len({collect.setting(r) for r in (plain, ours, both)}) == 3
    assert [collect.fight_set(r) for r in (plain, ours, both)] == ["version 1", "with upgrades", "with upgrades"]
    assert collect.fight_set(ours | {"set": None, "theirs": {"Zergling": 20}}) == "other with upgrades"
    rows = {(r["ours_upgrades"], r["theirs_upgrades"]): r for r in matchups([plain, ours, both])}
    assert len(rows) == 3
    assert {key: r["mirrored"] for key, r in rows.items()} == {
        ("", ""): "yes", ("Combat Shield, Stimpack", ""): "no",
        ("Combat Shield, Stimpack", "Combat Shield, Stimpack"): "yes",
    }


def test_trade_is_for_each_100_of_ours_and_a_worker_counts_double():
    plain = record(ours_value=400, ours_value_left=200, theirs_value=500, theirs_value_left=100)
    assert collect.trade(plain) == 50
    workers = record(ours={"SCV": 2, "Marine": 6}, ours_left={"SCV": 1, "Marine": 6}, ours_value_left=350,
                     theirs={"Probe": 8}, theirs_left={"Probe": 4}, theirs_value_left=200)
    assert collect.losses(workers) == (400, 100, 500)
    assert collect.losses(workers | {"destroyed": 300, "lost": 50}) == (300, 50, 500)
    lost_all = record(ours={"SCV": 8}, ours_left={}, ours_value_left=0, theirs_value_left=400)
    assert collect.trade(lost_all) == -100


def test_fights_at_the_same_place_are_one_group():
    places = [army_fight(f"{n} open") for n in range(10) for _ in range(50)]
    mean, low, high = collect.average(places, [0] * 250 + [1] * 250)
    assert mean == 0.5 and high - low > 0.6  # as wide as from 10 fights
    assert collect.average(places[:450], [1] * 450) == (1, None, None)


RUNS = [{"run": "army/a", "start": None}, {"run": "army/b", "start": "army/a"}, {"run": "army/c", "start": "army/b"}]


def test_progress_goes_back_to_the_nearest_model_that_played():
    def fights(policy, *left):
        return [army_fight(f"{n} open", policy=policy, set="progress-v1", seed=n, fight="A", replay="x.SC2Replay",
                           start_frame=100 * n, ours_value_left=value, won=value > 0) for n, value in enumerate(left, 1)]
    tests = fights("army/a+fog", 0, 200, 400) + fights("army/c+fog", 200, 200) + fights("army/c", 0) + fights("kiting+fog", 0)
    rows, each = collect.progress(tests + [army_fight(policy="army/b+fog", set="v1")], RUNS)
    assert [(r["policy"], r["complete"]) for r in rows if r["set"] == "version 1"] == [("army/b+fog", "no")]
    assert {r["set"] for r in each} == {"progress-v1"}
    rows = {r["policy"]: r for r in rows if r["set"] == "progress-v1"}
    assert rows.keys() == {"army/a+fog", "army/c+fog", "army/c", "kiting+fog"}
    assert {p: r["previous"] for p, r in rows.items() if r["previous"]} == {"army/c+fog": "army/a+fog"}
    c = rows["army/c+fog"]
    assert (c["trade"], c["trade_change"], c["win_rate_change"], c["shared"], c["complete"]) == (50, 25, 0.5, 2, "no")
    assert rows["army/a+fog"]["complete"] == "yes" and rows["army/a+fog"]["trade_change"] is None
    first = next(r for r in each if (r["policy"], r["place"]) == ("army/c+fog", "1 open"))
    assert (first["change"], first["previous_won"], first["replay"], first["start_frame"]) == (50, False, "x.SC2Replay", 100)


def test_the_progress_set_does_not_replace_the_same_fight_of_another_set(tmp_path):
    lines = [army_fight(seed=1, set="v1"), army_fight(seed=1, set="progress-v1", at="2026-12-26T15:00:00Z", replay="a.SC2Replay")]
    write(tmp_path, "\n".join(map(json.dumps, lines)) + "\n")
    records, _ = read_records(tmp_path)
    assert [r["set"] for r in records] == ["v1", "progress-v1"]
    assert [collect.fight_set(r | {"ours_upgrades": ["Stimpack"]}) for r in records] == ["with upgrades", "progress-v1"]
    assert records[1]["replay"] == (tmp_path / "micro-arena/a.SC2Replay").resolve().as_posix()
