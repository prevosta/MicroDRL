"""Unfinished: not run yet. Plays each group level N times with both scripts: python -B groups-probe.py N, in the
microdrl image with this code at /app and the maps at /app/maps."""
import sys, time
from collections import defaultdict
import numpy as np
sys.path.insert(0, "/app")
from groups import GROUP_LEVELS, GroupEnv, GroupScript
n = int(sys.argv[1])
for careful in (False, True):
    env = GroupEnv(in_order=True); script = GroupScript(10, careful)
    out, t0, steps = defaultdict(list), time.time(), 0
    bad = 0
    for i in range(n * len(GROUP_LEVELS)):
        obs, _ = env.reset(seed=0 if i == 0 else None); script.healing[:] = False
        t, total, over = time.time(), np.zeros(10), False
        assert obs.any(axis=1).sum() == len(env.seats), "rows"
        while not over:
            obs, r, over, _, info = env.step(script(obs)); total += r; steps += 1
            bad += not np.isfinite(obs).all() or not np.isfinite(r).all()
        used = total[: len(env.seats)]
        out[info["kind"]].append((info["is_success"], info["defending"], info["health"], info["enemy_health"], info["decisions"], used.mean(), used.min(), used.max(), info["decisions"] / (time.time() - t)))
        if i % len(GROUP_LEVELS) == len(GROUP_LEVELS) - 1: print("round", i // len(GROUP_LEVELS) + 1, f"{time.time() - t0:.0f} s", flush=True)
    print("careful" if careful else "attack only", "bad", bad, "decisions/s", round(steps / (time.time() - t0)))
    for k, rows in out.items():
        a = np.array(rows, dtype=float)
        print(f"{k:45} won {a[:,0].mean():4.0%} life {a[:,2].mean():4.0%} enemy {a[:,3].mean():4.0%} decisions {a[:,4].mean():4.0f} reward {a[:,5].mean():+.2f} ({a[:,6].min():+.2f}..{a[:,7].max():+.2f}) {a[:,8].mean():4.0f}/s", flush=True)
    env.close()
