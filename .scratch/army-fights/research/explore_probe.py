"""Does a training that starts from the copy of the kiting rule try anything new? Asks models about the same recorded decisions.
Run in the microdrl image with the repository on /app and the maps on /maps:
  python -B FILE record COPY.zip OUT.npz      plays 96 fights of each kind with drawn actions, and keeps some of all decisions
  python -B FILE ask DECISIONS.npz COPY.zip MODEL.zip ...      plays nothing

choices: e to the power of the entropy, so 1 means always the same action. tries: the probability of all actions that are not
the rule's. rare tries: the same, only for actions the copy gives less than 1%. moved: how often the most likely action is not the
copy's."""
import sys; sys.path[:0] = ["/app", "/app/tests"]
import json
from pathlib import Path
import numpy as np, torch
from stable_baselines3 import PPO
from test_view_in_game import kite
from view import N_INPUTS

KINDS = ("10 Marine vs 20 Zergling", "10 Marine vs 4 Zealot + 1 Stalker")
KEEP = 10000  # decisions of each kind


def record(copy, out):
    import army_test, battle
    from policy import ModelPolicy
    g = battle.Game(); g.start(Path("/maps/PylonAIE_v4.SC2Map")); kept = {}
    places, enemy = [p for p in g.places(8) if p.kind != "base"], battle.AttackMove(g.types)
    policy = ModelPolicy(g, copy, draw=True); predict, rng = policy.model.predict, np.random.default_rng(0); torch.manual_seed(0)
    for kind in KINDS:
        f, seen, won = army_test.FIGHTS[kind], [], []
        policy.model.predict = lambda rows, **options: (seen.append(rows.copy()), predict(rows, **options))[1]
        for seed in range(2):
            for n, place in enumerate(places):
                for side in (1, 2):
                    g.stage(f.ours, f.theirs, place, side, 100 * seed + n); policy.reset(); enemy.reset()
                    while not g.over:
                        ours, theirs = list(g.ours.values()), list(g.theirs.values())
                        g.step(policy(ours, theirs) + enemy(theirs, ours))
                    won.append(g.result()["won"])
        rows = np.concatenate(seen); kept[kind] = rows[rng.choice(len(rows), min(KEEP, len(rows)), replace=False)]
        print(f"{kind}: won {np.mean(won):.0%} of {len(won)}, {len(rows)} decisions", flush=True)
    g.close(); np.savez_compressed(out, **kept)


def chances(path, rows):
    net = PPO.load(path, device="cpu").policy
    with torch.no_grad(): return np.concatenate([net.get_distribution(torch.as_tensor(r)).distribution.probs.numpy() for r in np.array_split(rows, 8)])


def ask(decisions, copy, models):
    kept = np.load(decisions)
    for kind in kept.files:
        rows = kept[kind]; rule = np.array(kite(rows[:, :N_INPUTS], rows[:, N_INPUTS:] > 0, None)); every = np.arange(len(rows))
        start = chances(copy, rows)
        for path in (copy, *models):
            p = chances(path, rows)
            print(json.dumps({"model": path, "fight": kind, "choices": round(float(np.exp(-(p * np.log(np.maximum(p, 1e-12))).sum(1)).mean()), 2),
                              "tries": round(float(1 - p[every, rule].mean()), 3), "rare tries": round(float((p * (start < .01)).sum(1).mean()), 4),
                              "moved": round(float((p.argmax(1) != start.argmax(1)).mean()), 3)}), flush=True)


record(*sys.argv[2:4]) if sys.argv[1] == "record" else ask(sys.argv[2], sys.argv[3], sys.argv[4:])
