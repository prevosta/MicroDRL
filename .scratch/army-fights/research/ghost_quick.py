"""The quick check after a lesson: do Ghosts and Reapers still step away at the right moments? training-proposals.md, section 20.

    python ghost_quick.py ghost.jsonl NEW     what ghost_loss.py --quick recorded; NEW: the name of the new model there"""
import json
import sys

rows, new = [json.loads(line) for line in open(sys.argv[1], encoding="utf8")], sys.argv[2]
rows = [r for r in rows if r["map"] == "PersephoneAIE_v4" and any(k in r["fight"] for k in ("Zealot", "HellionTank", "Zergling"))]
met = []
for unit, moment, limit in (("Ghost", "back", -7), ("Ghost", "shoot", 2), ("Reaper", "back", -7)):
    of = [r["did"][moment] for r in rows if f"{unit} vs" in r["fight"] and moment in r["did"]]
    more = 100 * sum(d["steps"][new] - d["steps"]["solo-6"] for d in of) / sum(d["n"] for d in of)
    met.append(more >= limit if limit < 0 else more <= limit)
    print(f"{unit}, {'weapon reloads' if moment == 'back' else 'weapon ready'}: {more:+.1f} points, limit {limit:+d}:", "met" if met[-1] else "MISSED")
print(len(rows), "fights;", "go on" if all(met) else "ALL STOPS")
