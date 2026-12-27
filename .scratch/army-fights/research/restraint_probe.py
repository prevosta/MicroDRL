"""A second fight that punishes Stimpack, with another enemy than Hellions, to be kept out of all lessons.
Run in the microdrl image with the repository on /app and the maps on /maps: python -B FILE MAP [numbers of the enemies | marines]

For each enemy it first finds the number of units against which the kiting rule wins 35 to 75% of 24 fights without Stimpack, as fights
that are too easy or too hard show nothing. Then both rules play 48 fights. The enemies are those whose hits kill a Marine with 35 health
in fewer shots than one with 45 (Archon, Ultralisk, Hydralisk, Ghost, Immortal, Mutalisk), or that hurt many at once (HellionTank).

Round 2, "marines", written after round 1 found nothing: one enemy more or less flipped most fights from always to never won, so there the
number of our Marines is what changes. The enemies are those of which one hit more or less matters most.

Fixed before the first run, the same as for the Hellions: the candidates that look worst for Stimpack, at most three, play again on
Persephone, Pylon and Torches with stim_costs_probe.py. A fight punishes Stimpack if the rule wins at least 10 points less with it in 288
fights, with the 95% range below 0."""
import sys; sys.path[:0] = ["/app"]
import json
from pathlib import Path
import numpy as np
import battle
from policy import ModelPolicy

ENEMIES = [("Archon", 2, {}), ("Hydralisk", 8, {}), ("Ghost", 5, {}), ("Ultralisk", 2, {}), ("Mutalisk", 6, {}), ("Immortal", 3, {}), ("HellionTank", 5, {}),
           ("Archon", 1, {"Zealot": 3}), ("Ultralisk", 1, {"Zergling": 12})]
ROUND_2 = [({"Archon": 3}, 19, ()), ({"Archon": 2}, 13, ()), ({"Ghost": 6}, 15, ()), ({"Immortal": 3}, 14, ()), ({"Thor": 1}, 13, ()),
           ({"Archon": 1, "Stalker": 3}, 15, ()), ({"Zealot": 7}, 16, ("ground weapons 1",)), ({"Ghost": 4, "Marine": 6}, 14, ())]
OURS, STIM = {"Marine": 16}, (("Stimpack",), ())

if __name__ == "__main__":
    map_name, *only = sys.argv[1:]; g = battle.Game(); g.start(Path(f"/maps/{map_name}.SC2Map")); enemy = battle.AttackMove(g.types)
    rules = {name: ModelPolicy(g, name, fog=True) for name in ("kiting", "kiting-stim")}

    def play(rule, theirs, each, seed, OURS=OURS, STIM=STIM):
        won = []
        for n, place in enumerate(p for p in g.places(each) if p.kind != "base"):
            for side in (1, 2):
                g.stage(OURS, theirs, place, side, seed + n, "Terran", STIM); won.append(bool(g.fight(rules[rule], enemy)["won"]))
        return np.array(won, float)

    if only == ["marines"]:
        for theirs, count, upgrades in ROUND_2:
            tried, own = {}, lambda n: ({"Marine": n}, (("Stimpack",), upgrades))
            while count not in tried and len(tried) < 7:
                tried[count] = play("kiting", theirs, 4, 500, *own(count)).mean()
                if .35 <= tried[count] <= .75: break
                count += 1 if tried[count] < .35 else -1
            best = min(tried, key=lambda c: abs(tried[c] - .55)); a, b = (play(rule, theirs, 8, 0, *own(best)) for rule in rules)
            d = b - a; off = 1.96 * d.std() / np.sqrt(len(d))
            print(json.dumps({"marines": best, "theirs": theirs, "upgrades": upgrades, "tried": {c: round(w, 2) for c, w in tried.items()}, "kiting": round(a.mean(), 3), "kiting-stim": round(b.mean(), 3)}),
                  f"{d.mean():+.1%} ({d.mean() - off:+.1%} to {d.mean() + off:+.1%})", flush=True)
        g.close(); sys.exit()

    for number in [int(x) for x in only[0].split(",")] if only else range(len(ENEMIES)):
        name, count, others = ENEMIES[number]; tried = {}
        try:
            while count not in tried and count > 0 and len(tried) < 7:
                tried[count] = play("kiting", {name: count, **others}, 4, 500).mean()
                if .35 <= tried[count] <= .75: break
                count += 1 if tried[count] > .75 else -1
            best = min(tried, key=lambda c: abs(tried[c] - .55)); theirs = {name: best, **others}
            a, b = play("kiting", theirs, 8, 0), play("kiting-stim", theirs, 8, 0); d = b - a; off = 1.96 * d.std() / np.sqrt(len(d))
            print(json.dumps({"enemy": number, "theirs": theirs, "tried": {c: round(w, 2) for c, w in tried.items()}, "kiting": round(a.mean(), 3), "kiting-stim": round(b.mean(), 3)}),
                  f"{d.mean():+.1%} ({d.mean() - off:+.1%} to {d.mean() + off:+.1%})", flush=True)
        except RuntimeError as error:
            print(number, name, "stopped:", str(error)[:150], tried, flush=True); g.start(Path(f"/maps/{map_name}.SC2Map"))
            rules = {name: ModelPolicy(g, name, fog=True) for name in ("kiting", "kiting-stim")}
    g.close()
