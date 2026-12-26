"""Does a model shoot when it should, and at the weakest? The two limits for a snapshot, with its most likely actions.
Run in the microdrl image with the repository on /app and the maps on /maps: python -B FILE [seeds per place] [all or zerglings] MODEL.zip ...

Moves: of the decisions with a loaded weapon and an enemy within 2, how many step or move away (limit: at most 10%).
Weakest: of the attacks with a loaded weapon and an enemy in range, how many go to the weakest in range (limit: at least 65%).
The same fights and definitions as rhythm_probe.py and target_probe.py."""
import sys; sys.path[:0] = ["/app"]
from collections import Counter
from pathlib import Path
import numpy as np
import army_test, battle
from policy import ModelPolicy
from view import ATTACK_ENEMY, BLOCKS, INPUTS, MOVE_PLACE, N_INPUTS, STEPS

KINDS = ("10 Marine vs 20 Zergling", "10 Marine vs 4 Zealot + 1 Stalker")
at = {n: i for i, n in enumerate(INPUTS)}
g = battle.Game(); seeds, paths = int(sys.argv[1]), sys.argv[3:]
for path in paths:
    for kind in KINDS[: 1 if sys.argv[2] == "zerglings" else None]:
        f, c, won = army_test.FIGHTS[kind], Counter(), []
        g.start(Path("/maps/PylonAIE_v4.SC2Map")); places, enemy = [p for p in g.places(8) if p.kind != "base"], battle.AttackMove(g.types)
        policy = ModelPolicy(g, path); predict = policy.model.predict
        def told(): return f"{Path(path).stem}, {kind}: won {np.mean(won):.0%} of {len(won)}; moves when loaded with an enemy within 2: {c['moves'] / max(c['close'], 1):.0%} of {c['close']}; attacks at the weakest: {c['weakest'] / max(c['shots'], 1):.0%} of {c['shots']}"
        def look(rows, **options):
            actions = predict(rows, deterministic=True)[0]; e = rows[:, BLOCKS["enemies"]].reshape(len(rows), 8, -1)
            can = (rows[:, N_INPUTS + ATTACK_ENEMY : N_INPUTS + ATTACK_ENEMY + 8] > 0) & (e[..., 5] <= rows[:, [at["unit.range"]]])
            life, loaded = np.where(can, e[..., 6], np.inf), rows[:, at["unit.cooldown"]] <= 0
            step = ((actions >= STEPS) & (actions < STEPS + 8)) | (actions == MOVE_PLACE)
            close = loaded & (rows[:, at["enemies1.distance"]] <= .2)
            c["close"] += close.sum(); c["moves"] += (close & step).sum()
            for i in np.flatnonzero(loaded & can.any(1) & ~step & (actions != 0)):
                k = actions[i] - ATTACK_ENEMY; c["shots"] += 1
                c["weakest"] += bool(0 <= k < 8 and can[i, k] and life[i, k] <= life[i].min() + 1e-6)
            return actions, None
        policy.model.predict = look
        for seed in range(seeds):
            for n, place in enumerate(places):
                for side in (1, 2):
                    g.stage(f.ours, f.theirs, place, side, 100 * seed + n); policy.reset(); enemy.reset()
                    while not g.over:
                        ours, theirs = list(g.ours.values()), list(g.theirs.values()); g.step(policy(ours, theirs) + enemy(theirs, ours))
                    won.append(g.result()["won"])
                    if len(won) % 16 == 0: print("so far:", told(), file=sys.stderr, flush=True)
        print(told(), flush=True)
g.close()
