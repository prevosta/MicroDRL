"""What does a model attack with a loaded weapon, when something is in range? In the microdrl image with the repository on /app
and the maps on /maps: python -B FILE [seeds per place] MODEL.zip ...   Most likely actions, 10 Marines vs 20 Zerglings, Pylon.

The last model is also played with only its targets corrected: when it attacks, it attacks the weakest in range."""
import sys; sys.path[:0] = ["/app"]
from collections import Counter
from pathlib import Path
import numpy as np
import army_test, battle
from policy import ModelPolicy
from view import ATTACK_ENEMY, ATTACK_MOVE, BLOCKS, INPUTS, MOVE_PLACE, N_INPUTS, STEPS

at = {n: i for i, n in enumerate(INPUTS)}; f = army_test.FIGHTS["10 Marine vs 20 Zergling"]
g = battle.Game(); seeds, paths = int(sys.argv[1]), sys.argv[2:]
for path, correct in [(p, False) for p in paths] + [(paths[-1], True)]:
    g.start(Path("/maps/PylonAIE_v4.SC2Map")); places, enemy = [p for p in g.places(8) if p.kind != "base"], battle.AttackMove(g.types)
    policy = ModelPolicy(g, path); predict, c, won = policy.model.predict, Counter(), []
    def look(rows, **options):
        actions = predict(rows, deterministic=True)[0].copy(); e = rows[:, BLOCKS["enemies"]].reshape(len(rows), 8, -1)
        can = (rows[:, N_INPUTS + ATTACK_ENEMY : N_INPUTS + ATTACK_ENEMY + 8] > 0) & (e[..., 5] <= rows[:, [at["unit.range"]]])
        life = np.where(can, e[..., 6], np.inf); weakest = life.argmin(1)
        for i in np.flatnonzero((rows[:, at["unit.cooldown"]] <= 0) & can.any(1)):
            a = actions[i]; k = a - ATTACK_ENEMY
            if STEPS <= a < STEPS + 8 or a in (0, MOVE_PLACE): c["steps or waits"] += 1; continue
            c["attacks: " + ("attack-move" if a == ATTACK_MOVE else "something else" if not 0 <= k < 8 else "out of range" if not can[i, k] else "the weakest in range" if life[i, k] <= life[i].min() + 1e-6 else "a healthier one in range")] += 1
            if correct: actions[i] = ATTACK_ENEMY + weakest[i]
        return actions, None
    policy.model.predict = look
    for seed in range(seeds):
        for n, place in enumerate(places):
            for side in (1, 2):
                g.stage(f.ours, f.theirs, place, side, 100 * seed + n); policy.reset(); enemy.reset()
                while not g.over:
                    ours, theirs = list(g.ours.values()), list(g.theirs.values()); g.step(policy(ours, theirs) + enemy(theirs, ours))
                won.append(g.result()["won"])
    n = sum(c.values()); print(f"{Path(path).stem}{', targets corrected' if correct else ''}: won {np.mean(won):.0%} of {len(won)}; loaded with something in range {n}: " + ", ".join(f"{k} {v / n:.0%}" for k, v in c.most_common()), flush=True)
g.close()
