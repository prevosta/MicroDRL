"""Two players compared on the same starts by what they trade: value destroyed minus value lost, for each 100 of our own army.

    python same_starts_trade.py ONE OTHER     each a file of results of army_test.py, or several with commas between

Beside it the plain sums, the wins, and the fights that time ended. Fights are drawn again in groups that share the map, the place and
the side, as same_starts.py does. Workers count what they cost here: no fight of ours has any yet."""
import json
import sys
from collections import defaultdict

import numpy as np


def read(files: str) -> dict:
    found = {}
    for file in files.split(","):
        for line in open(file, encoding="utf8"):
            r = json.loads(line)
            destroyed, lost = r["theirs_value"] - r["theirs_value_left"], r["ours_value"] - r["ours_value_left"]
            found[r["fight"], r["map"], r["place"], r["side"], r["seed"]] = (
                100 * (destroyed - lost) / r["ours_value"], destroyed, lost, r["won"], r["end"] == "time")
    return found


def compare(one: dict, other: dict, name: str):
    assert one.keys() == other.keys(), "not the same starts"
    groups = defaultdict(list)
    for key in one:
        groups[key[1:4]].append(np.array(one[key], float) - np.array(other[key], float))
    sums, sizes = np.array([np.sum(g, axis=0) for g in groups.values()]), np.array([len(g) for g in groups.values()])
    drawn = np.random.default_rng(0).integers(0, len(sums), (10_000, len(sums)))
    (low, *_, lw, _), (high, *_, hw, _) = np.percentile(sums[drawn].sum(axis=1) / sizes[drawn].sum(axis=1)[:, None], [2.5, 97.5], axis=0)
    a, b = (np.mean([*p.values()], axis=0) for p in (one, other))
    print(f"{name}: trade {a[0]:+.1f} against {b[0]:+.1f} for each 100 of ours, {a[0] - b[0]:+.1f} ({low:+.1f} to {high:+.1f}); "
          f"destroyed / lost {a[1]:.0f} / {a[2]:.0f} against {b[1]:.0f} / {b[2]:.0f}; won {a[3]:.1%} against {b[3]:.1%} "
          f"({100 * lw:+.1f} to {100 * hw:+.1f}); by time {a[4]:.1%}, {b[4]:.1%}; {len(one)} each")


if __name__ == "__main__":
    one, other = (read(files) for files in sys.argv[1:3])
    for fight in sorted({key[0] for key in one}):
        compare(*({k: v for k, v in part.items() if k[0] == fight} for part in (one, other)), fight)
    compare(one, other, "together")
