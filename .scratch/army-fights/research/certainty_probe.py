"""How certain is a model of its target? Asks models about the same recorded decisions of explore_probe.py; plays nothing.
Run in the microdrl image with the repository on /app: python -B FILE DECISIONS.npz MODEL.zip ...

Only decisions with a loaded weapon and at least two enemies in range, not all equally weak. leaves: the probability of a step or move.
targets: e to the power of the entropy among the enemies in range, so 1 means certain. weakest, nearest: the probability of that
target among those in range; first weakest: how often the most likely of them is the weakest; blind: the weakest by pure chance."""
import sys; sys.path[:0] = ["/app"]
import json
import numpy as np, torch
from stable_baselines3 import PPO
from view import ATTACK_ENEMY, BLOCKS, INPUTS, MOVE_PLACE, N_INPUTS, STEPS

at = {n: i for i, n in enumerate(INPUTS)}; kept = np.load(sys.argv[1])
for kind in kept.files:
    rows = kept[kind]; e = rows[:, BLOCKS["enemies"]].reshape(len(rows), 8, -1)
    can = (rows[:, N_INPUTS + ATTACK_ENEMY : N_INPUTS + ATTACK_ENEMY + 8] > 0) & (e[..., 5] <= rows[:, [at["unit.range"]]])
    life = np.where(can, e[..., 6], np.inf); weak = can & (life <= life.min(1, keepdims=True) + 1e-6)
    use = (rows[:, at["unit.cooldown"]] <= 0) & (can.sum(1) >= 2) & (weak.sum(1) < can.sum(1))
    rows, can, weak = rows[use], can[use], weak[use]; near = np.where(can, e[use][..., 5], np.inf).argmin(1)
    for path in sys.argv[2:]:
        net = PPO.load(path, device="cpu").policy
        with torch.no_grad(): p = np.concatenate([net.get_distribution(torch.as_tensor(r)).distribution.probs.numpy() for r in np.array_split(rows, 4)])
        t = p[:, ATTACK_ENEMY : ATTACK_ENEMY + 8] * can; q = t / np.maximum(t.sum(1, keepdims=True), 1e-12)
        print(json.dumps({"model": path, "fight": kind, "decisions": len(rows), "leaves": round(float((p[:, STEPS : STEPS + 8].sum(1) + p[:, MOVE_PLACE]).mean()), 3),
                          "targets": round(float(np.exp(-(q * np.log(np.maximum(q, 1e-12))).sum(1)).mean()), 2), "weakest": round(float((q * weak).sum(1).mean()), 3),
                          "nearest": round(float(q[np.arange(len(q)), near].mean()), 3), "first weakest": round(float(weak[np.arange(len(q)), q.argmax(1)].mean()), 3),
                          "blind": round(float((weak.sum(1) / can.sum(1)).mean()), 3)}), flush=True)
