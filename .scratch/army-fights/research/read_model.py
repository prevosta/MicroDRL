"""How a trained model decides: which inputs it uses, what it would do if nothing were blocked, and whether it kites.

    python -B read_model.py MODEL.zip [MODEL.zip ...] [--fight "10 Marine vs 20 Zergling"] [--fights 48] [--brief]

Run in the microdrl image with the repository on /app and the maps on /maps. Plays fights with one game, then only reads.
"""
import argparse, sys; sys.path.insert(0, "/app")
from pathlib import Path
import numpy as np, torch
torch.set_num_threads(1)  # a training may be using the other processor cores
import army_test, battle
from policy import ModelPolicy
from terrain import DIRECTIONS
from view import ATTACK_ENEMY, BLOCKS, INPUTS, N_INPUTS, STEPS

MAP = "PylonAIE_v4"
at = {name: i for i, name in enumerate(INPUTS)}


def scores(model, rows, blocked=True):
    """The probability of every action: [row, action]."""
    with torch.no_grad():
        rows = torch.as_tensor(rows)
        if not blocked:
            rows = rows.clone(); rows[:, N_INPUTS:] = 1
        return model.policy.get_distribution(rows).distribution.probs.numpy()


def input_use(model, rows, rng, repeat=5):
    """How much the choice changes when a block, or one input in all slots, is swapped with that of another decision:
    0 not at all, 1 always something else. It tells what the model uses, not whether that helps it win."""
    usual = scores(model, rows)
    parts = {f"[{b}]": np.arange(s.start, s.stop) for b, s in BLOCKS.items()}
    for name, i in at.items():
        block, field = name.split(".")
        parts.setdefault(f"{block.rstrip('0123456789')}.{field}", []).append(i)
    use = {}
    for part, columns in parts.items():
        change = []
        for _ in range(repeat):
            mixed = rows.copy(); mixed[:, columns] = rows[rng.permutation(len(rows))][:, columns]
            change.append(np.abs(scores(model, mixed) - usual).sum(axis=1).mean() / 2)
        use[part] = np.mean(change)
    return use


def situations(rows, actions):
    """What units do, by whether melee enemies are near and how far the weapon has reloaded."""
    e = rows[:, BLOCKS["enemies"]].reshape(len(rows), 8, -1)
    there, x, y, gap, reach = (e[..., i] for i in (0, 3, 4, 5, 9))
    near = (there > 0) & (reach < 0.1) & (gap < 0.2)
    away = -(np.stack([x, y], -1) * near[..., None] / np.maximum(np.hypot(x, y), .01)[..., None] ** 2).sum(axis=1)
    step = (actions >= STEPS) & (actions < STEPS + 8)
    toward = np.zeros(len(rows)); toward[step] = (DIRECTIONS[actions[step] - STEPS] * away[step]).sum(axis=1)
    slot = actions - ATTACK_ENEMY
    enemy = (slot >= 0) & (slot < 8)
    in_range = (there > 0) & (gap <= rows[:, [at["unit.range"]]])
    hits = enemy & in_range[np.arange(len(rows)), np.clip(slot, 0, 7)]
    order = rows[:, at["unit.attacking"]] > 0
    does = {
        "attack in range": hits, "attack out of range": enemy & ~hits, "attack-move": (actions == 1) | (actions == 2),
        "keep attacking": (actions == 0) & order, "keep, no attack": (actions == 0) & ~order, "step away": step & (toward > 0),
        "other move": step & (toward <= 0) | (actions == 3),
    }
    cooldown = rows[:, at["unit.cooldown"]] * 20
    print(f"  {'':42}{'share':>6}" + "".join(f"{d:>20}" for d in does))
    for name, danger in (("melee enemy near", near.any(axis=1)), ("enemy in range, none near", in_range.any(axis=1) & ~near.any(axis=1)), ("none in range", ~in_range.any(axis=1))):
        for state, when in (("weapon ready", cooldown <= 0), ("reloading, 4 or less left", (cooldown > 0) & (cooldown <= 4)), ("reloading, more than 4 left", cooldown > 4)):
            w = danger & when
            if w.sum() > 20: print(f"  {name + ', ' + state:42.42}{w.mean():6.0%}" + "".join(f"{d[w].mean():20.0%}" for d in does.values()))


def certainty(p, rows, actions):
    """How sure the model is: the probability of its first choice, and how often a second one is nearly as likely."""
    top = np.sort(p, axis=1)[:, ::-1]
    print(f"  probability of its first choice: {np.median(top[:, 0]):.0%} (median); within a factor of 2 of the second: {(top[:, 1] > top[:, 0] / 2).mean():.0%}")


def play(game, policy, enemy, fight, places, fights, best):
    """Fights won, and all rows and actions. best: always take the likeliest action, as tests do. Otherwise by chance, as in
    training."""
    seen, taken, predict, won, left, frames, shots = [], [], policy.model.predict, 0, 0, 0, 0
    def remember(rows, **options):
        result = predict(rows, deterministic=best); seen.append(rows.copy()); taken.append(np.array(result[0])); return result
    policy.model.predict = remember
    for k in range(fights):
        game.stage(fight.ours, fight.theirs, places[k // 2 % len(places)], k % 2 + 1, k)
        won += game.fight(policy, enemy)["won"]; left += len(game.ours); frames += game.frames
    policy.model.predict = predict
    return won, left / fights, frames / fights, np.concatenate(seen), np.concatenate(taken)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("models", nargs="+"); parser.add_argument("--fight", default=next(iter(army_test.FIGHTS))); parser.add_argument("--fights", type=int, default=48)
    parser.add_argument("--brief", action="store_true", help="not which inputs are used, which takes the longest")
    o = parser.parse_args()
    fight, game, common = army_test.FIGHTS[o.fight], battle.Game(), None
    game.start(Path(f"/maps/{MAP}.SC2Map"))
    enemy, places = battle.AttackMove(game.types), [p for p in game.places(8) if p.kind != "base"]
    choices = {}
    for path in o.models:
        policy = ModelPolicy(game, path)
        torch.manual_seed(0)
        print(f"\n=== {Path(path).stem}: {o.fight}, {o.fights} fights on {MAP}")
        for best in (True, False):
            won, left, frames, rows, actions = play(game, policy, enemy, fight, places, o.fights, best)
            print(f"\n {'always its first choice' if best else 'by chance, as in training'}: won {won / o.fights:.0%}, {left:.1f} units left, {frames:.0f} frames", flush=True)
            situations(rows, actions)
        rng = np.random.default_rng(0)
        some = rows[rng.permutation(len(rows))[:4000]]
        if common is None: common = some
        p = scores(policy.model, some); certainty(p, some, None)
        choices[Path(path).stem] = scores(policy.model, common)
        free = scores(policy.model, some, blocked=False)
        print(f"  without blocking, {(free * (some[:, N_INPUTS:] == 0)).sum(axis=1).mean():.0%} of its choices would be impossible")
        if not o.brief:
            use = input_use(policy.model, some, rng)
            for group, n in ((True, 9), (False, 14)):
                print("  uses: " + ", ".join(f"{k} {c:.0%}" for k, c in sorted(((k, c) for k, c in use.items() if (k[0] == "[") == group), key=lambda x: -x[1])[:n]))
        sys.stdout.flush()
    game.close()
    names = list(choices)
    print("\nHow differently models choose in the same decisions (0 the same, 100% never the same)")
    for a, b in zip(names, names[1:]): print(f"  {a} to {b}: {np.abs(choices[a] - choices[b]).sum(axis=1).mean() / 2:.0%}")


if __name__ == "__main__":
    main()
