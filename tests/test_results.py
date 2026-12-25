"""Which test fights the videos show."""
import json

import pytest

import results


def fight(place, ours_left, theirs_left, won=None, problem=None, **more):
    return {
        "map": "Pylon", "place": place, "fight": "10 Marines", "side": 1, "seed": 0, "opponent": "attack-move",
        "ours": {"Marine": 10}, "theirs": {"Marine": 20}, "ours_value": 500, "theirs_value": 1000, "ours_value_left": ours_left, "theirs_value_left": theirs_left,
        "won": ours_left > 0 if won is None else won, "problem": problem, **more,
    }


def test_the_rule_takes_the_median_and_the_clearest_loss():
    records = [fight("a", 500, 0), fight("b", 0, 300), fight("c", 100, 0), fight("d", 0, 900), fight("e", 50, 0)]
    chosen = results.choose(records)
    assert {rule: record["place"] for rule, (record, _) in chosen.items()} == {"median": "e", "clearest_loss": "d"}
    assert [why for _, why in chosen.values()] == ["Median result of 5 fights", "Clearest of 2 losses in 5 fights"]
    # The order of the fights does not matter, and there may be no loss
    assert results.choose(records[::-1]) == chosen
    assert results.choose([records[0], records[2]]).keys() == {"median"}


def test_the_result_is_measured_in_shares_of_each_army():
    assert results.advantage(fight("a", 250, 0)) == 0.5 and results.advantage(fight("a", 0, 500)) == -0.5


def test_the_same_fight_of_another_policy():
    record = fight("a", 500, 0)
    others = [fight("b", 0, 300), fight("a", 0, 300, side=2), fight("a", 0, 300, seed=1)]
    others += [fight("a", 0, 300, theirs={"Marine": 18}), fight("a", 0, 100)]
    assert results.same_fight(record, others) is others[-1]
    with pytest.raises(SystemExit):
        results.same_fight(record, others[:-1])


def test_fights_with_a_problem_are_left_out(tmp_path):
    file = tmp_path / "test.jsonl"
    file.write_text("\n".join(json.dumps(r) for r in (fight("a", 500, 0), fight("b", 0, 0, problem="frozen"))) + "\n")
    assert [r["place"] for r in results.read(file)] == ["a"]
