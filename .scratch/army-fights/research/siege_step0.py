"""Step 0 of the second siege lesson: in which fights is sieging wrong? training-proposals.md, section 20. Plays nothing.

    python siege_step0.py step0.jsonl"""
import collections
import json
import sys

import numpy as np

SIEGE, NEVER, OLD = "/m/careful.zip+step-back-siege-advance", "/m/careful.zip+step-back-advance", "/m/solo-6.zip"
rows = [json.loads(line) for line in open(sys.argv[1], encoding="utf8")]


def trade(r):
    return 100 * ((r["theirs_value"] - r["theirs_value_left"]) - (r["ours_value"] - r["ours_value_left"])) / r["ours_value"]


for fight in dict.fromkeys(r["fight"] for r in rows):
    of = collections.defaultdict(dict)
    for r in rows:
        if r["fight"] == fight:
            of[r["map"], r["place"], r["side"], r["seed"]][r["player"]] = trade(r), 100 * r["won"]
    of = {k: v for k, v in of.items() if len(v) == 3}
    mean = {p: np.mean([v[p] for v in of.values()], axis=0).round() for p in (SIEGE, NEVER, OLD)}
    better = max((NEVER, OLD), key=lambda p: np.mean([v[p][0] for v in of.values()]))
    gain = np.array([v[better][0] - v[SIEGE][0] for v in of.values()])
    low, high = np.percentile(gain[np.random.default_rng(0).integers(0, len(gain), (10000, len(gain)))].mean(axis=1), [2.5, 97.5])
    print(f"{fight}: {len(of)} starts; trade and wins:", {p.split('/')[-1]: tuple(map(int, m)) for p, m in mean.items()})
    print(f"   better without siege: {better}, by {gain.mean():+.1f} ({low:+.1f} to {high:+.1f}):", "SIEGE IS WRONG" if gain.mean() >= 5 and low > 0 else "not shown")
