"""Why does a model lose equal fights against ranged enemies? Measures how it fights, and replaces one part of its play at a time.
Run in the microdrl image with the repository on /app and the maps on /maps: python -B FILE [seeds per place] MAP,MAP [--fog] [--no-scripts] [--only-aim] [--as-is] [--zealots] [--ceiling] MODEL.zip [OTHER.zip]

Parts: approach: attack-move until the first enemy of the fight is in range of one of ours. shoot: whenever loaded with an enemy in
range and the model would move or wait, attack the weakest in range. aim: when it attacks loaded, attack the weakest in range.
Also played: attack-move and focus-fire. The same starts for all, most likely actions, the enemy attack-moves.

Fixed before the first run: a part explains the loss if replacing it alone wins at least 10 points more in 288 fights, and the 95%
range of the difference on the same starts is above 0.

With OTHER.zip only the play between shots is replaced: not loaded and an enemy in range. still: when the model would move or wait,
it attacks the weakest in range, so it stands. borrow: it does what the other model would do there. Fixed before the first run:
moving between shots is a cause if "still" loses at least 10 points or "borrow" gains or loses at least 10 points in 288 fights, and
the 95% range of the difference on the same starts leaves out 0.

--only-aim: only as it is and aim. --as-is: nothing replaced. --zealots: also 12 Marines + 4 Marauders vs 7 Zealots + 3 Stalkers, not counted in "both".
--ceiling: as it is, aim, and aim with shoot, also with 20 Marines and against Adepts (step 0 of section 12 of the training proposals)."""
import sys; sys.path[:0] = ["/app"]
import json
from collections import Counter
from pathlib import Path
import numpy as np
import army_test, battle
from policy import ModelPolicy
from terrain import DIRECTIONS
from view import ATTACK_ENEMY, ATTACK_MOVE, BLOCKS, INPUTS, MOVE_PLACE, N_INPUTS, STEPS

KINDS = ("10 Marine vs 10 Marine", "10 Marine + 5 Marauder vs 10 Marine + 5 Marauder")
if "--zealots" in sys.argv: KINDS += tuple(n for n, f in army_test.FIGHTS.items() if f.theirs == {"Zealot": 7, "Stalker": 3})
if "--ceiling" in sys.argv: KINDS += ("20 Marine vs 20 Marine", *(n for n, f in army_test.FIGHTS.items() if f.theirs == {"Adept": 7, "Stalker": 3}))
at = {n: i for i, n in enumerate(INPUTS)}
fog = "--fog" in sys.argv; WAYS = ("as it is", *(() if "--no-scripts" in sys.argv else ("attack-move", "focus-fire")), "approach", "shoot", "aim"); seeds, maps, path, *other = [a for a in sys.argv[1:] if not a.startswith("--")]; seeds = int(seeds)
if other: WAYS = ("as it is", "still", "borrow")
if "--only-aim" in sys.argv: WAYS = ("as it is", "aim")
if "--as-is" in sys.argv: WAYS = ("as it is",)
if "--ceiling" in sys.argv: WAYS = ("as it is", "aim", "aim and shoot")
g = battle.Game(); wins = {}


def play(kind, map_name, way):
    f = army_test.FIGHTS[kind]; g.start(Path(f"/maps/{map_name}.SC2Map"))
    places, enemy, c, fights = [p for p in g.places(8) if p.kind != "base"], battle.AttackMove(g.types), Counter(), []
    met = [False]
    if way in ("attack-move", "focus-fire"): policy = {"attack-move": battle.AttackMove, "focus-fire": battle.FocusFire}[way](g.types)
    else:
        policy = ModelPolicy(g, path, fog=fog); predict = policy.model.predict
        lender = ModelPolicy(g, other[0], fog=fog).model.predict if way == "borrow" else None
        def look(rows, **options):
            actions = predict(rows, deterministic=True)[0].copy(); e = rows[:, BLOCKS["enemies"]].reshape(len(rows), 8, -1)
            can = (rows[:, N_INPUTS + ATTACK_ENEMY : N_INPUTS + ATTACK_ENEMY + 8] > 0) & (e[..., 5] <= rows[:, [at["unit.range"]]])
            life = np.where(can, e[..., 6], np.inf); weakest = ATTACK_ENEMY + life.argmin(1); met[0] |= bool(can.any())
            loaded = (rows[:, at["unit.cooldown"]] <= 0) & can.any(1)
            idle = ((actions >= STEPS) & (actions < STEPS + 8)) | (actions == MOVE_PLACE) | (actions == 0)
            slot = np.clip(actions - ATTACK_ENEMY, 0, 7); hits = (actions >= ATTACK_ENEMY) & (actions < ATTACK_ENEMY + 8)
            c["loaded"] += loaded.sum(); c["idle"] += (loaded & idle).sum(); c["shots"] += (loaded & ~idle).sum()
            c["weakest"] += (loaded & hits & (life[np.arange(len(rows)), slot] <= life.min(1) + 1e-6)).sum()
            c["reloading"] += (~loaded & can.any(1)).sum(); c["steps"] += (~loaded & can.any(1) & idle).sum()
            between = ~loaded & can.any(1); near = e[:, 0, 3:5] / np.maximum(np.hypot(*e[:, 0, 3:5].T), 1e-3)[:, None]
            for i in np.flatnonzero(between):
                a = actions[i]; c["between: " + ("waits" if a == 0 else "to place" if a == MOVE_PLACE else "stays" if not STEPS <= a < STEPS + 8 else
                                                ("away", "sideways", "toward")[int(np.digitize(near[i] @ DIRECTIONS[a - STEPS], (-.35, .35)))])] += 1
            if way == "still": actions = np.where(between & idle, weakest, actions)
            if way == "borrow": actions = np.where(between, lender(rows, deterministic=True)[0], actions)
            if way == "approach" and not met[0]: actions[rows[:, N_INPUTS + ATTACK_MOVE] > 0] = ATTACK_MOVE
            if way == "shoot": actions = np.where(loaded & idle, weakest, actions)
            if way == "aim": actions = np.where(loaded & ~idle, weakest, actions)
            if way == "aim and shoot": actions = np.where(loaded, weakest, actions)
            return actions, None
        policy.model.predict = look
    for seed in range(seeds):
        for n, place in enumerate(places):
            for side in (1, 2):
                g.stage(f.ours, f.theirs, place, side, 100 * seed + n, f.enemy_race); policy.reset(); enemy.reset(); met[0] = False
                before, first, early, start = {}, {}, None, g.frame
                full = sum(u.health for u in g.theirs.values()), sum(u.health for u in g.ours.values())
                while not g.over:
                    ours, theirs = list(g.ours.values()), list(g.theirs.values())
                    for u in ours:
                        if u.weapon_cooldown > before.get(u.tag, 0): first.setdefault(u.tag, g.frame - start)
                        before[u.tag] = u.weapon_cooldown
                    life = sum(u.health for u in theirs), sum(u.health for u in ours)
                    if early is None and first and g.frame - start >= min(first.values()) + 48: early = [1 - a / b for a, b in zip(life, full)]
                    g.step(policy(ours, theirs) + enemy(theirs, ours))
                shots = sorted(first.values())
                fights.append({"won": bool(g.result()["won"]), "joined": sum(s <= shots[0] + 16 for s in shots) / len(before) if shots else 0,
                               "dealt": early[0] if early else None, "taken": early[1] if early else None})
    wins.setdefault((kind, way), []).extend(x["won"] for x in fights)
    mean = lambda k: float(np.mean([x[k] for x in fights if x[k] is not None])) if any(x[k] is not None for x in fights) else None
    print(json.dumps({"fight": kind, "map": map_name, "way": way, "fog": fog, "fights": len(fights), "won": mean("won"),
                      "joined within 1 s of our first shot": mean("joined"), "enemy life gone 3 s after it": mean("dealt"), "our life gone then": mean("taken"),
                      **({"loaded but moves or waits": c["idle"] / max(c["loaded"], 1), "loaded shots at the weakest": c["weakest"] / max(c["shots"], 1),
                          "reloading and moves or waits": c["steps"] / max(c["reloading"], 1),
                          **{k: v / max(c["reloading"], 1) for k, v in sorted(c.items()) if k.startswith("between")}} if c else {})}), flush=True)


def compare(kinds, way, base):
    d = np.concatenate([np.array(wins[k, way], float) - np.array(wins[k, base], float) for k in kinds]); off = 1.96 * d.std() / np.sqrt(len(d))
    print(f"=== {' and '.join(kinds)}: {way} against {base}: {d.mean():+.1%} ({d.mean() - off:+.1%} to {d.mean() + off:+.1%}) of {len(d)}", flush=True)


for kind in KINDS:
    for way in WAYS:
        for map_name in maps.split(","): play(kind, map_name, way)
        d = np.array(wins[kind, way], float) - np.array(wins[kind, "as it is"], float); off = 1.96 * d.std() / np.sqrt(len(d))
        print(f"=== {kind}, {way}: won {np.mean(wins[kind, way]):.0%} of {len(d)}, against the model as it is {d.mean():+.0%} ({d.mean() - off:+.0%} to {d.mean() + off:+.0%})", flush=True)
    if "aim and shoot" in WAYS: compare([kind], "aim and shoot", "aim")
    if kind == KINDS[1]:
        for way in WAYS[1:]: compare(KINDS[:2], way, "as it is")
g.close()
