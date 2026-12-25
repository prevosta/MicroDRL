"""Do the two retreat habits of retreat.md fade during a training? Asks several snapshots, in their own fights and in the same
recorded situations.
Run in the microdrl image with the repository on /app and the maps on /maps: python -B FILE FOLDER [seeds per place] [steps ...]
  --fog          hide enemies from the models that their units could not see
  --save FILE    keep the situations from these fights (.npz), to ask other models later
  --ask FILE     play nothing: ask the models of FOLDER about the situations in FILE
Without steps, --ask takes every snapshot in FOLDER.

Early habit: the weapon is ready, nothing is in range, and the unit moves away from the nearest enemy.
Loaded habit: the weapon is ready, an enemy is in range, and the unit moves or waits instead of attacking.
Unseen habit (only with --fog): the weapon is ready, no enemy is known, and the unit moves away from its mission.

Fixed before the first run. Judged by the mean probability of a habit in the same situations, from 2.5 to 5.0 million:
fading: lower at 4.0 and at 5.0 than at 2.5, and at 5.0 at most 3/4 of 2.5. flat: at 5.0 at least 9/10 of 2.5. Else: unclear."""
import sys; sys.path[:0] = ["/app"]
import argparse, json
from pathlib import Path
import numpy as np, torch
from stable_baselines3 import PPO
import army_test, battle
from policy import ModelPolicy
from terrain import DIRECTIONS
from view import ATTACK_ENEMY, BLOCKS, INPUTS, MOVE_PLACE, N_ACTIONS, N_INPUTS, STEPS

SAMPLE = 6000  # situations of each habit from the fights of each snapshot
at = {n: i for i, n in enumerate(INPUTS)}
ask_for = argparse.ArgumentParser()
ask_for.add_argument("folder", type=Path); ask_for.add_argument("seeds", type=int, nargs="?", default=3)
ask_for.add_argument("steps", type=int, nargs="*"); ask_for.add_argument("--fog", action="store_true")
ask_for.add_argument("--save", type=Path); ask_for.add_argument("--ask", type=Path)
options = ask_for.parse_args(); folder, seeds = options.folder, options.seeds
steps = options.steps or ([500469, 1505186, 2511030, 4001077, 5000015] if not options.ask else sorted(int(p.stem) for p in folder.glob("[0-9]*.zip")))
rng = np.random.default_rng(0)


def situations(rows):
    """In which rows each habit can show."""
    e = rows[:, BLOCKS["enemies"]].reshape(len(rows), 8, -1)
    ready, near = rows[:, at["unit.cooldown"]] <= 0, rows[:, at["enemies1.distance"]]
    can = (rows[:, N_INPUTS + ATTACK_ENEMY : N_INPUTS + ATTACK_ENEMY + 8] > 0) & (e[..., 5] <= rows[:, [at["unit.range"]]])
    known = rows[:, at["enemies1.present"]] > 0
    there = {"early": ready & known & (near > .5) & (near < 9), "loaded": ready & can.any(1)}
    return there | ({"unseen": ready & ~known} if options.fog else {})


def habit_actions(rows, habit):
    """Which actions are the habit, for every row."""
    bad = np.zeros((len(rows), N_ACTIONS), bool)
    if habit == "loaded":
        bad[:, STEPS : STEPS + 8] = bad[:, MOVE_PLACE] = bad[:, 0] = True
    else:
        place = "mission" if habit == "unseen" else "enemies1"
        x, y = rows[:, at[f"{place}.x"]], rows[:, at[f"{place}.y"]]
        toward = np.stack([x, y], 1) / np.maximum(np.hypot(x, y), .001)[:, None]
        bad[:, STEPS : STEPS + 8] = -toward @ DIRECTIONS.T > .7
    return bad


def ask(model, rows, habit):
    """The probability of the habit and whether it is the first choice, for every row."""
    net, chance = model.policy, []
    with torch.no_grad():
        for some in np.array_split(rows, max(1, len(rows) // 4096)):
            chance.append(net.get_distribution(torch.as_tensor(some)).distribution.probs.numpy())
    chance, bad = np.concatenate(chance), habit_actions(rows, habit)
    return (chance * bad).sum(1), bad[np.arange(len(rows)), chance.argmax(1)]


def spread(values, fight):
    """The mean, and how far it may be off: fights drawn again, as rows of one fight are alike."""
    names, where = np.unique(fight, return_inverse=True)
    total, count = np.bincount(where, values), np.bincount(where)
    draws = rng.integers(len(names), size=(1000, len(names)))
    return float(values.mean()), float((total[draws].sum(1) / count[draws].sum(1)).std())


if options.ask:
    models = {s: PPO.load(folder / f"{s:010}.zip", device="cpu") for s in steps}
    kept = np.load(options.ask); pool = {n[5:]: [(kept[n], kept["fight " + n[5:]])] for n in kept.files if n.startswith("rows ")}
else:
    f = army_test.FIGHTS["10 Marine vs 20 Zergling"]
    g = battle.Game(); g.start(Path("/maps/PylonAIE_v4.SC2Map"))
    places, enemy = [p for p in g.places(8) if p.kind != "base"], battle.AttackMove(g.types)
    policies = {s: ModelPolicy(g, folder / f"{s:010}.zip", fog=options.fog) for s in steps}
    models, pool = {s: p.model for s, p in policies.items()}, {}
    for s in steps:
        policy, seen, won, left, number = policies[s], [], 0, 0, 0
        predict = policy.model.predict
        def look(rows, **options):
            seen.append((rows.copy(), np.full(len(rows), number))); return predict(rows, **options)
        policy.model.predict = look
        for seed in range(seeds):
            for n, place in enumerate(places):
                for side in (1, 2):
                    g.stage(f.ours, f.theirs, place, side, 100 * seed + n); policy.reset(); enemy.reset(); number += 1
                    while not g.over:
                        ours, theirs = list(g.ours.values()), list(g.theirs.values())
                        g.step(policy(ours, theirs) + enemy(theirs, ours))
                    won += g.result()["won"]; left += len(g.ours)
        policy.model.predict = predict
        rows, fight = (np.concatenate([x[i] for x in seen]) for i in (0, 1))
        line = {"steps": s, "in": "its own fights", "fog": options.fog, "fights": number, "won": won / number, "left": left / number}
        for habit, there in situations(rows).items():
            some = np.flatnonzero(there)
            if not len(some): continue
            chance, first = ask(policy.model, rows[some], habit)
            line[habit] = {"rows": len(some), "probability": spread(chance, fight[some]), "first choice": spread(first.astype(float), fight[some])}
            pick = rng.choice(some, min(SAMPLE, len(some)), replace=False)
            pool.setdefault(habit, []).append((rows[pick], fight[pick] + 10000 * steps.index(s)))
        print(json.dumps(line), flush=True)
    g.close()
    if options.save:
        parts = {h: [np.concatenate([p[i] for p in some]) for i in (0, 1)] for h, some in pool.items()}
        np.savez_compressed(options.save, **{f"{n} {h}": v[i] for h, v in parts.items() for i, n in enumerate(("rows", "fight"))})
for habit, parts in pool.items():
    rows, fight = (np.concatenate([p[i] for p in parts]) for i in (0, 1)); chances = {}
    allowed = rows[:, N_INPUTS:] > 0
    print(json.dumps({"in": "the same situations", "habit": habit, "picking any possible action at random": float(((allowed & habit_actions(rows, habit)).sum(1) / allowed.sum(1)).mean())}))
    for s in steps:
        chance, first = ask(models[s], rows, habit); chances[s] = chance
        print(json.dumps({"steps": s, "in": "the same situations", "habit": habit, "rows": len(rows), "probability": spread(chance, fight), "first choice": spread(first.astype(float), fight)}), flush=True)
    if 2511030 in chances and not options.ask:
        for s in steps[steps.index(2511030) + 1 :]:
            print(json.dumps({"habit": habit, "change from 2511030 to": s, "difference": spread(chances[s] - chances[2511030], fight), "ratio": float(chances[s].mean() / chances[2511030].mean())}), flush=True)
