"""How a trained model decides: which inputs it uses, what it would do if nothing were blocked, and whether it kites.

    python -B read_model.py MODEL.zip [--fight "10 Marine vs 20 Zergling"] [--fights 12]

Run in the microdrl image with the repository on /app and the maps on /maps. Plays fights with one game, then only reads.
"""
import argparse, sys; sys.path.insert(0, "/app")
from pathlib import Path
import numpy as np, torch
torch.set_num_threads(1)  # a training may be using the other processor cores
import army_test, battle
from policy import ModelPolicy
from terrain import DIRECTIONS
from view import ACTION_KINDS, ATTACK_ENEMY, BLOCKS, INPUTS, N_INPUTS, STEPS

MAP = "PylonAIE_v4"
at = {name: i for i, name in enumerate(INPUTS)}


def scores(model, rows, blocked=True):
    """The probability of every action: [row, action]."""
    with torch.no_grad():
        rows = torch.as_tensor(rows)
        if not blocked:
            rows = rows.clone(); rows[:, N_INPUTS:] = 1
        return model.policy.get_distribution(rows).distribution.probs.numpy()


def by_kind(p): return {k: p[:, list(a)].sum(axis=1).mean() for k, a in ACTION_KINDS.items()}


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


def kiting(rows, actions):
    """What units do near Zerglings and the like, by whether their weapon is ready."""
    e = rows[:, BLOCKS["enemies"]].reshape(len(rows), 8, -1)
    there, x, y, gap, health, reach = (e[..., i] for i in (0, 3, 4, 5, 6, 9))
    near = (there > 0) & (reach < 0.1) & (gap < 0.2)
    away = -(np.stack([x, y], -1) * near[..., None] / np.maximum(np.hypot(x, y), .01)[..., None] ** 2).sum(axis=1)
    steps = (actions >= STEPS) & (actions < STEPS + 8)
    back = np.zeros(len(rows), bool)
    back[steps] = (DIRECTIONS[actions[steps] - STEPS] * away[steps]).sum(axis=1) > 0
    cooldown, reach_us = rows[:, at["unit.cooldown"]] * 20, rows[:, [at["unit.range"]]]
    ready, threatened = cooldown <= 0, near.any(axis=1)
    in_range = (there > 0) & (gap <= reach_us) & (rows[:, N_INPUTS + ATTACK_ENEMY : N_INPUTS + ATTACK_ENEMY + 8] > 0)
    attacks = (actions >= ATTACK_ENEMY) & (actions < ATTACK_ENEMY + 8)
    weakest = np.where(in_range, health, np.inf).min(axis=1)
    slot = np.clip(actions - ATTACK_ENEMY, 0, 7)
    chose_weakest = health[np.arange(len(rows)), slot] <= weakest + 1e-6
    several = in_range.sum(axis=1) > 1
    def share(what, when): return f"{what[when].mean():.0%} of {when.sum()}" if when.any() else "never happened"
    print("melee enemy near, weapon reloading: steps away", share(back, threatened & ~ready))
    print("melee enemy near, weapon ready:     steps away", share(back, threatened & ready))
    print("attacks a slot with several in range: takes the weakest", share(chose_weakest, attacks & several))
    print("enemy in range, weapon ready: moves instead", share(steps, in_range.any(axis=1) & ready))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("model"); parser.add_argument("--fight", default=next(iter(army_test.FIGHTS))); parser.add_argument("--fights", type=int, default=12)
    o = parser.parse_args()
    fight, game = army_test.FIGHTS[o.fight], battle.Game()
    game.start(Path(f"/maps/{MAP}.SC2Map"))
    policy, enemy = ModelPolicy(game, o.model), battle.AttackMove(game.types)
    seen, taken, predict = [], [], policy.model.predict
    def remember(rows, **options):
        result = predict(rows, **options); seen.append(rows.copy()); taken.append(np.array(result[0])); return result
    policy.model.predict = remember
    places, won = game.places(4), 0
    for k in range(o.fights):
        game.stage(fight.ours, fight.theirs, places[k // 2 % len(places)], k % 2 + 1, k)
        won += game.fight(policy, enemy)["won"]
    game.close()
    rows, actions = np.concatenate(seen), np.concatenate(taken)
    print(f"{o.fight}: won {won} of {o.fights}, {len(rows)} decisions\n")
    kiting(rows, actions)
    rng = np.random.default_rng(0)
    some = rows[rng.permutation(len(rows))[:4000]]
    real, free = by_kind(scores(policy.model, some)), by_kind(scores(policy.model, some, blocked=False))
    p = scores(policy.model, some, blocked=False)
    print(f"\nWithout blocking, {(p * (some[:, N_INPUTS:] == 0)).sum(axis=1).mean():.0%} of its choices would be impossible")
    print(f"{'kind of action':22}{'chosen':>8}{'if nothing were blocked':>26}{'possible':>10}")
    for kind, numbers in ACTION_KINDS.items():
        print(f"{kind:22}{real[kind]:8.0%}{free[kind]:26.0%}{some[:, [N_INPUTS + a for a in numbers]].any(axis=1).mean():10.0%}")
    use = input_use(policy.model, some, rng)
    print("\nHow much the choice changes when these inputs are swapped with those of another decision")
    for group in (True, False):
        for name, change in sorted(((n, c) for n, c in use.items() if (n[0] == "[") == group), key=lambda x: -x[1])[:25]: print(f"  {name:28}{change:6.1%}")


if __name__ == "__main__":
    main()
