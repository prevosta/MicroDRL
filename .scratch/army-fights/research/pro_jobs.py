"""Which moments of which tournament replays to write down: the fights that pro_fights.py found, a bit before and after.

    python pro_jobs.py armies.jsonl PACK.zip PACK_IN_THE_CONTAINER JOBS.json GAME ...     GAME: a part of the label of a replay that opens
"""
import json
import sys
import zipfile

from pro_fights_table import value

BEFORE, AFTER, SECOND, LEAST = 8, 4, 22.4, 300  # the first death comes after the first shots

armies, pack, inside, out, *games = sys.argv[1:]
labels = json.loads(zipfile.ZipFile(pack).read("processed_mapping.json"))
found, jobs = {g["id"]: g for g in map(json.loads, open(armies, encoding="utf-8")) if g.get("fights")}, []
for game in games:
    file, = (n for n, label in labels.items() if game in label)
    for pid, player in found[file]["players"].items():
        if player["race"] != "Terran":
            continue
        windows = []
        for fight in found[file]["fights"]:
            if min(value(side["seen"]) for side in fight["sides"].values()) < LEAST:
                continue
            start, end = round((fight["start"] - BEFORE) * SECOND), round((fight["end"] + AFTER) * SECOND)
            windows.append([max(start, 0), end])
        windows.sort()
        merged = windows[:1]
        for start, end in windows[1:]:
            if start <= merged[-1][1]:
                merged[-1][1] = max(end, merged[-1][1])
            else:
                merged.append([start, end])
        enemy, = (p["race"] for q, p in found[file]["players"].items() if q != pid)
        jobs.append({"name": f"{file[:8]}-{player['name']}-{enemy}", "pack": inside, "file": file, "player": int(pid), "windows": merged})
json.dump(jobs, open(out, "w"), indent=1)
print(len(jobs), "jobs,", sum(len(j["windows"]) for j in jobs), "windows,", round(sum(b - a for j in jobs for a, b in j["windows"]) / SECOND / 60), "minutes of game")
for job in jobs:
    print(job["name"], len(job["windows"]))
