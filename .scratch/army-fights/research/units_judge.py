"""Which units fall short, by the rules of training-proposals.md, section 18: the model against each unit's best rule.

    python units_judge.py SIZE_FILES MEASURE_FILES     each several with commas between
    python units_judge.py choose SIZE_FILES MEASURE_FILES     which fights are taught, by "The choice of the lessons" in step B

The best rule of a unit is the one with the best trade in the sizing on Ley Lines, over the sizes that were taken. Ranges: fights are drawn
again in groups that share the map, the place and the side."""
import json
import sys
from collections import defaultdict

import numpy as np

RULES = ("kiting", "step-back", "melee", "attack-move")


def read(files: str) -> list[dict]:
    rows = [json.loads(line) for file in files.split(",") for line in open(file, encoding="utf8")]
    for r in rows:
        r["trade"] = 100 * ((r["theirs_value"] - r["theirs_value_left"]) - (r["ours_value"] - r["ours_value_left"])) / r["ours_value"]
    return rows


def compare(rows: list[dict], one: str, other: str) -> tuple:
    """Wins in points and trade, one less the other, each with its 95% range."""
    starts = defaultdict(dict)
    for r in rows:
        starts[r["number"], r["map"], r["place"], r["side"], r["seed"]][r["player"]] = 100 * r["won"], r["trade"]
    groups = defaultdict(list)
    for key, players in starts.items():
        groups[key[1:4]].append(np.subtract(players[one], players[other]))
    sums, sizes = np.array([np.sum(g, axis=0) for g in groups.values()]), np.array([len(g) for g in groups.values()])
    drawn = np.random.default_rng(0).integers(0, len(sums), (10_000, len(sums)))
    low, high = np.percentile(sums[drawn].sum(axis=1) / sizes[drawn].sum(axis=1)[:, None], [2.5, 97.5], axis=0)
    mean = sums.sum(axis=0) / sizes.sum()
    return tuple((mean[k], low[k], high[k]) for k in (0, 1))


def mean(rows: list[dict], player: str, what: str) -> float:
    return float(np.mean([r[what] for r in rows if r["player"] == player]))


BEHIND = 10  # points of wins, or trade for each 100 of ours


def choose(sized: list[dict], measured: list[dict]):
    """Each fight with the rule that would teach it, the one that trades best on Ley Lines, and what becomes of it."""
    for key in dict.fromkeys((r["unit"], r["enemy"], r["ours"], r["theirs"]) for r in measured):
        part, before = ([r for r in rows if (r["unit"], r["enemy"], r["ours"], r["theirs"]) == key] for rows in (measured, sized))
        teacher = max({r["player"] for r in before}, key=lambda rule: mean(before, rule, "trade"))
        wins, trade = compare(part, teacher, "model")
        ahead = any(x[0] >= BEHIND and x[1] > 0 for x in (wins, trade)) and not any(x[2] < 0 for x in (wins, trade))
        verdict = ("kept out, should gain" if ahead else "kept out, should hold") if part[0]["kept_out"] else "TAUGHT" if ahead else "held"
        yield {"unit": key[0], "enemy": key[1], "teacher": teacher, "wins": wins, "trade": trade, "verdict": verdict}


def show_choice(sized: list[dict], measured: list[dict]):
    found = list(choose(sized, measured))
    for unit in dict.fromkeys(f["unit"] for f in found):
        print(unit)
        for f in sorted((f for f in found if f["unit"] == unit), key=lambda f: -f["trade"][0]):
            print(f"  {f['enemy']:12} {f['verdict']:22} {f['teacher']:10} ahead of the model: "
                  + "; ".join(f"{what} {x[0]:+.0f} ({x[1]:+.0f} to {x[2]:+.0f})" for what, x in (("wins", f["wins"]), ("trade", f["trade"]))))
        lead = [f["trade"][0] for f in found if f["unit"] == unit and f["verdict"] == "TAUGHT"]
        print(f"  {len(lead)} taught, their leads add up to {sum(lead):.0f}")


if __name__ == "__main__":
    choosing = sys.argv[1] == "choose"
    if choosing:
        del sys.argv[1]
    sized, measured = (read(files) for files in sys.argv[1:3])
    players = defaultdict(set)
    for r in measured:
        players[r["number"], r["map"], r["place"], r["side"], r["seed"]].add(r["player"])
    half = {key for key, who in players.items() if len(who) < max(map(len, players.values()))}
    if half:
        print(f"{len(half)} starts left out, as not all players have played them yet: {sorted(half)[:3]}")
        measured = [r for r in measured if (r["number"], r["map"], r["place"], r["side"], r["seed"]) not in half]
    if choosing:
        show_choice(sized, measured)
        sys.exit()
    taken = {(r["number"], r["ours"], r["theirs"]) for r in measured}
    for unit in dict.fromkeys(r["unit"] for r in measured):
        mine = [r for r in measured if r["unit"] == unit]
        before = [r for r in sized if r["unit"] == unit and (r["number"], r["ours"], r["theirs"]) in taken]
        trades = {rule: mean(before, rule, "trade") for rule in RULES if any(r["player"] == rule for r in before)}
        best = max(trades, key=trades.get)
        print(f"\n{unit}: {len({r['number'] for r in mine})} fights on {sorted({r['map'][:6] for r in mine})}, {len(mine)} rows. Trade on Ley Lines "
              + ", ".join(f"{k} {v:+.0f}" for k, v in trades.items()) + f", so the best rule is {best}")
        for name, part in [("together", mine), *((e, [r for r in mine if r["enemy"] == e]) for e in dict.fromkeys(r["enemy"] for r in mine))]:
            wins, trade = compare(part, "model", best)
            kept = " (kept out)" if name != "together" and part[0]["kept_out"] else ""
            print(f"  {name + kept:24} won {mean(part, 'model', 'won'):4.0%} against {mean(part, best, 'won'):4.0%} "
                  f"({wins[0]:+.0f}, {wins[1]:+.0f} to {wins[2]:+.0f}); trade {mean(part, 'model', 'trade'):+.0f} against "
                  f"{mean(part, best, 'trade'):+.0f} ({trade[0]:+.0f}, {trade[1]:+.0f} to {trade[2]:+.0f}); "
                  f"by time {np.mean([r['end'] == 'time' for r in part if r['player'] == 'model']):.0%}")
            if name == "together":
                short = any(x[0] <= -10 and x[2] < 0 for x in (wins, trade))
                print(f"  -> {'falls short' if short else 'does not fall short'}")
