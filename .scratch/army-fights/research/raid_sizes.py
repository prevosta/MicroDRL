"""Chooses the sizes of the raids by the rule in ../raids.md, "The sizes": the factor at which the middle between the rule and army/solo-7 is
nearest to a net value of 0. Needs no game.

    python FILE LINES.jsonl...      the results of raid_test.py for all players"""
import collections
import json
import sys


def mean(values):
    values = list(values)
    return sum(values) / len(values) if values else float("nan")


by = collections.defaultdict(list)
starts = collections.defaultdict(set)
for file in sys.argv[1:]:
    for r in map(json.loads, open(file, encoding="utf8")):
        if r["problem"]: print("left out:", r["policy"], r["raid"], r["problem"]); continue
        if r["better_not"]: continue
        by[r["policy"], r["raid"], r["factor"]].append(r["net_value"])
        starts[r["policy"]].add((r["raid"], r["factor"], r["base"], r["way"], r["seed"], r["walk"]))
assert len({frozenset(s) for s in starts.values()}) == 1, "the players did not play the same raids"
players = sorted(starts)
over = {p: mean(v for (q, _, _), some in by.items() if q == p for v in some) for p in players}
print("over all raids and factors:", {p: round(v, 1) for p, v in over.items()})
model = max((p for p in players if p != "raid"), key=over.get)
print("the better solo-7:", model)
for raid in dict.fromkeys(raid for _, raid, _ in by):
    factors = sorted({f for _, q, f in by if q == raid})
    middle = {f: (mean(by["raid", raid, f]) + mean(by[model, raid, f])) / 2 for f in factors}
    best = min(factors, key=lambda f: (round(abs(middle[f]), 6), f))
    print(f"\n{raid}: factor {best:g}, middle {middle[best]:+.0f}" + ("" if abs(middle[best]) <= 25 else "   MORE THAN 25 FROM 0"))
    for p in players: print(f"  {p:20}", "  ".join(f"x{f:g} {mean(by[p, raid, f]):+5.0f} ({len(by[p, raid, f])})" for f in factors))
    print(f"  {'middle':20}", "  ".join(f"x{f:g} {middle[f]:+5.0f}    " for f in factors))
