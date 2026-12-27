"""Did both seats win equally? python mirror_table.py FILE of mirror_fight.py. Pairs are the same start from both ends."""
import json
import math
import sys
from collections import Counter, defaultdict

fights = [json.loads(line) for line in open(sys.argv[1])]
print(len(fights), "fights,", len({(r["map"], r["place"], r["fight"], r["seed"], r["side"]) for r in fights}), "different,", Counter(r["end"] for r in fights))


def show(name, some):
    pairs = defaultdict(list)
    for r in some:
        pairs[r["map"], r["place"], r["fight"], r["seed"]].append(0.5 + (r["won"] - r["lost"]) / 2)
    share = [sum(p) / len(p) for p in pairs.values()]
    mean = sum(share) / len(share)
    error = 1.96 * math.sqrt(sum((s - mean) ** 2 for s in share) / (len(share) - 1) / len(share))
    print(f"{name:55} {len(some):4} fights, first player {mean:.1%} ({mean - error:.1%} to {mean + error:.1%})")


show("all", fights)
for key in ("side", "map", "fight"):
    for value in sorted({r[key] for r in fights}, key=str):
        show(f"{key} {value}", [r for r in fights if r[key] == value])
for kind in ("open", "choke", "ramp"):
    show(kind, [r for r in fights if kind in r["place"]])
