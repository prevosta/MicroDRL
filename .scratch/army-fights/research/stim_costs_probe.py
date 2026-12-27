"""Is there a fight in which using Stimpack costs more than it gives? The kiting rule with and without it, on the same starts.
Run in the microdrl image with the repository on /app and the maps on /maps: python -B FILE [starts per place] MAP [numbers of the fights]

Without Combat Shield, 10 health is more of a Marine's life. Enemies that could make it count: those whose hits then kill in fewer
shots, those that hurt many at once, and those that we have to chase or wait for. The enemy uses Stimpack where he has it.
Written before the first run: it punishes Stimpack if the rule wins at least 10 points less with it in 288 fights, 95% range below 0."""
import sys; sys.path[:0] = ["/app"]
import json
from pathlib import Path
import numpy as np
import battle
from policy import ModelPolicy

S, ALL = ("Stimpack",), ("Stimpack", "Combat Shield", "Concussive Shells")
M = lambda n: {"Marine": n}
BIO = {"Marine": 10, "Marauder": 5}
FIGHTS = [
    (BIO, BIO, ALL, ALL), (M(10), M(10), S, S),
    (M(16), {"Baneling": 6, "Zergling": 10}, S, ()), (M(16), {"Baneling": 10}, S, ()),
    (M(16), {"Adept": 6}, S, ()), (M(16), {"Adept": 8}, S, ()),
    (M(10), {"Hellion": 6}, S, ()), (M(10), {"Hellion": 8}, S, ()),
    (M(12), {"SiegeTankSieged": 2, "Marine": 4}, S, ()), (M(16), {"SiegeTankSieged": 3}, S, ()),
    (M(16), {"Colossus": 2}, S, ()), (M(16), {"Colossus": 2, "Zealot": 2}, S, ()),
    (M(12), {"Reaper": 9}, S, ()), (M(12), {"Stalker": 5}, S, ()),
    # after the first look: sizes in between, and Adepts that shoot faster
    (M(16), {"Adept": 9}, S, ()), (M(16), {"Adept": 10}, S, ()), (M(10), {"Hellion": 7}, S, ()),
    (M(16), {"Adept": 7}, S, ("Adept attack speed",)), (M(10), {"Baneling": 5, "Zergling": 12}, S, ("Zergling speed", "Baneling speed")),
    # 19 and 20, from restraint_probe.py
    (M(14), {"Ghost": 6}, S, ()), (M(14), {"Immortal": 3}, S, ()),
]

if __name__ == "__main__":
    starts, maps, *only = sys.argv[1:]; numbers = [int(x) for x in only[0].split(",")] if only else range(len(FIGHTS))
    g = battle.Game(); won = {}
    for map_name in maps.split(","):
        g.start(Path(f"/maps/{map_name}.SC2Map")); places = [p for p in g.places(8) if p.kind != "base"]
        plain, stims = battle.AttackMove(g.types), battle.AttackMoveStim(g.types)
        rules = {name: ModelPolicy(g, name, fog=True) for name in ("kiting", "kiting-stim")}
        for number in numbers:
            ours, theirs, *upgrades = FIGHTS[number]
            for name, rule in rules.items():
                left = []
                for start in range(int(starts)):
                    for n, place in enumerate(places):
                        for side in (1, 2):
                            g.stage(ours, theirs, place, side, 100 * start + n, "Terran", tuple(upgrades))
                            r = g.fight(rule, stims if "Stimpack" in upgrades[1] else plain); won.setdefault((number, name), []).append(bool(r["won"]))
                            left.append(g.types.army_value(r["ours_left"]) / g.types.army_value(ours))
                print(json.dumps({"fight": number, "ours": ours, "theirs": theirs, "upgrades": upgrades, "map": map_name, "rule": name,
                                  "won so far": round(float(np.mean(won[number, name])), 3), "of": len(won[number, name]), "ours left here": round(float(np.mean(left)), 3)}), flush=True)
            d = np.array(won[number, "kiting-stim"], float) - np.array(won[number, "kiting"], float); off = 1.96 * d.std() / np.sqrt(len(d))
            print(f"=== {number}: Stimpack {d.mean():+.1%} ({d.mean() - off:+.1%} to {d.mean() + off:+.1%}) of {len(d)}", flush=True)
    g.close()
