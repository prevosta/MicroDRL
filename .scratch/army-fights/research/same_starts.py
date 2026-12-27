"""Two players compared on the same starts: the difference in fights won, with its 95% range.

    python same_starts.py ONE OTHER     each a file of results of army_test.py, or several with commas between

Fights are drawn again in groups that share the map, the place and the side, as those are not independent.
"""
import json
import sys
from collections import defaultdict

import numpy as np


def won(files: str) -> dict:
    found = {}
    for file in files.split(","):
        for line in open(file, encoding="utf8"):
            r = json.loads(line)
            if r["problem"]:
                raise SystemExit(f"a fight failed: {r['problem']}")
            key = (r["fight"], r["map"], r["place"], r["side"], r["seed"])
            assert key not in found, f"twice: {key}"
            found[key] = float(r["won"])
    return found


def compare(one: dict, other: dict, name: str):
    assert one.keys() == other.keys(), f"not the same starts: {len(one)}, {len(other)}, shared {len(one.keys() & other)}"
    groups = defaultdict(list)
    for key in one:
        groups[key[1:4]].append(one[key] - other[key])
    sums, sizes = (np.array([f(g) for g in groups.values()], float) for f in (sum, len))
    drawn = np.random.default_rng(0).integers(0, len(sums), (10_000, len(sums)))
    low, high = np.percentile(sums[drawn].sum(axis=1) / sizes[drawn].sum(axis=1), [2.5, 97.5])
    print(f"{name}: {np.mean([*one.values()]):.1%} against {np.mean([*other.values()]):.1%} of {len(one)} each, "
          f"{100 * sums.sum() / sizes.sum():+.1f} points ({100 * low:+.1f} to {100 * high:+.1f})")


if __name__ == "__main__":
    one, other = (won(files) for files in sys.argv[1:3])
    for fight in sorted({key[0] for key in one}):
        compare(*({k: v for k, v in part.items() if k[0] == fight} for part in (one, other)), fight)
    compare(one, other, "together")
