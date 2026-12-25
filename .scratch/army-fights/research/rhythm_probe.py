"""When does a model step and shoot next to a melee enemy, compared with the kiting rule, and which part of it costs fights?
Run in the microdrl image with the repository on /app and the maps on /maps: python -B FILE [seeds per place] MODEL.zip ...

The last model is also played with the rule in its place: only when the weapon is loaded, only when it is not, and only then
next to an enemy. Most likely actions, the same fights for all. Fights go to stderr as JSON."""
import sys; sys.path[:0] = ["/app", "/app/tests"]
import json
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np
import army_test, battle
from policy import ModelPolicy
from test_view_in_game import kite
from view import INPUTS, MOVE_PLACE, N_INPUTS, STEPS

KINDS = ("10 Marine vs 20 Zergling", "10 Marine vs 4 Zealot + 1 Stalker")
STATES = ((0, "loaded"), (4, "loaded in 1 to 4 frames"), (10.9, "in 5 to 10 frames"), (99, "just shot"))
at = {n: i for i, n in enumerate(INPUTS)}
g = battle.Game(); seeds, paths = int(sys.argv[1]), sys.argv[2:]


def play(path, kind, rule_when):
    f, table, fights = army_test.FIGHTS[kind], defaultdict(Counter), []
    g.start(Path("/maps/PylonAIE_v4.SC2Map")); places, enemy = [p for p in g.places(8) if p.kind != "base"], battle.AttackMove(g.types)
    policy = ModelPolicy(g, path or paths[0]); predict = policy.model.predict
    def look(rows, **options):
        rule = np.array(kite(rows[:, :N_INPUTS], rows[:, N_INPUTS:] > 0, None))
        actions = rule.copy() if path is None else predict(rows, deterministic=True)[0].copy()
        cooldown, close = rows[:, at["unit.cooldown"]] * 20, rows[:, at["enemies1.distance"]] <= .2
        use = {"": np.zeros(len(rows), bool), "loaded": cooldown <= 0, "reloading": cooldown > 0, "reloading, close": (cooldown > 0) & close}[rule_when]
        actions[use] = rule[use]
        for c, a, r in zip(cooldown[close], actions[close], rule[close]):
            step = lambda x: STEPS <= x < STEPS + 8 or x == MOVE_PLACE
            table[next(n for top, n in STATES if c <= top)]["step" if step(a) else "attack" if a else "keep"] += 1
            table[next(n for top, n in STATES if c <= top)]["rule steps"] += step(r)
        return actions, None
    policy.model.predict = look
    for seed in range(seeds):
        for n, place in enumerate(places):
            for side in (1, 2):
                g.stage(f.ours, f.theirs, place, side, 100 * seed + n); policy.reset(); enemy.reset()
                while not g.over:
                    ours, theirs = list(g.ours.values()), list(g.theirs.values()); g.step(policy(ours, theirs) + enemy(theirs, ours))
                fights.append({"won": bool(g.result()["won"]), "left": len(g.ours)})
    name = "the rule" if path is None else f"{Path(path).stem}{', the rule when ' + rule_when if rule_when else ''}"
    print(f"\n=== {kind}, {name}: won {np.mean([x['won'] for x in fights]):.0%} of {len(fights)}, units left {np.mean([x['left'] for x in fights]):.1f}")
    for _, state in STATES:
        c = table[state]; n = c["step"] + c["attack"] + c["keep"]
        if n: print(f"  enemy within 2, {state:26}{n:7}  step {c['step'] / n:4.0%}  attack {c['attack'] / n:4.0%}  keep {c['keep'] / n:4.0%}  (the rule would step {c['rule steps'] / n:4.0%})")
    sys.stdout.flush(); print(json.dumps({"fight": kind, "policy": name, "fights": fights}), file=sys.stderr, flush=True)


for kind in KINDS:
    for path in (None, *paths): play(path, kind, "")
    for when in ("loaded", "reloading", "reloading, close"): play(paths[-1], kind, when)
g.close()
