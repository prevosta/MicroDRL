"""How much of a training step is signal? Trains nothing.

    python gradient_probe.py MODEL.zip [rollouts] [--first]     in the container, from /app

--first: in the two fights of army/fourth, with every enemy in sight and only the shared reward, as it trained.

One model plays many rollouts, as long as those of a training. Each gives the direction in which the training would push
the policy. If two rollouts agree on it, there is something to learn from one. If they do not, a step is mostly chance.
The signal is the mean product of the directions of two different rollouts, which chance does not raise.
"""
import sys
from functools import partial
from pathlib import Path

import numpy as np
import torch
from stable_baselines3 import PPO

sys.path.insert(0, "/app")
from army_env import ArmyEnv  # noqa: E402
from army_test import FIGHTS, HELD_OUT_MAPS, MAPS  # noqa: E402
from parallel_games import ParallelGames  # noqa: E402
from seats import SeatRows  # noqa: E402

NAMES = ("10 Marine vs 10 Marine", "10 Marine + 5 Marauder vs 10 Marine + 5 Marauder",
         "12 Marine + 4 Marauder vs 7 Zealot + 3 Stalker", "10 Marine vs 20 Zergling")

FIRST_NAMES = ("10 Marine vs 20 Zergling", "10 Marine vs 4 Zealot + 1 Stalker")


def direction(model) -> tuple[np.ndarray, int]:
    """What PPO's first step on this rollout would follow: the advantages are scaled as there."""
    data = next(model.rollout_buffer.get(None))
    advantages = data.advantages
    scaled = (advantages - advantages.mean()) / (advantages.std() + 1e-8)
    policy = model.policy
    parameters = [*policy.mlp_extractor.policy_net.parameters(), *policy.action_net.parameters()]
    _, chance, _ = policy.evaluate_actions(data.observations, data.actions.long().flatten())
    gradients = torch.autograd.grad((scaled * chance).mean(), parameters)
    return torch.cat([g.flatten() for g in gradients]).numpy().astype(np.float64), len(advantages)


def main():
    first = "--first" in sys.argv
    path, *number = [a for a in sys.argv[1:] if not a.startswith("--")]
    rollouts = int(number[0]) if number else 40
    fights = {name: FIGHTS[name] for name in (FIRST_NAMES if first else NAMES)}
    seats = max(sum(f.ours.values()) for f in fights.values())
    maps = [Path(f"/maps/{name}.SC2Map") for name in MAPS if name not in HELD_OUT_MAPS]
    for own_part in (0.0,) if first else (0.0, 0.5):
        games = ParallelGames([partial(ArmyEnv, fights, maps, seats, number=n, fog=not first, own_part=own_part)
                               for n in range(4)], start_method="fork")
        torch.set_num_threads(4)
        games.seed(12345)
        rows = SeatRows(games, seats)
        model = PPO.load(path, env=rows, device="cpu")
        model.rollout_buffer.rows = rows
        model.set_random_seed(12345)
        _, callback = model._setup_learn(10**9, None)
        found, sizes = [], []
        for _ in range(rollouts):
            model.collect_rollouts(model.env, callback, model.rollout_buffer, model.n_steps)
            g, size = direction(model)
            found.append(g)
            sizes.append(size)
        games.close()
        g = np.array(found)
        products = g @ g.T
        power, n = np.diag(products).mean(), len(g)
        pairs = products[~np.eye(n, dtype=bool)]
        signal = pairs.mean()
        # Leaving out one rollout at a time says how sure the signal is
        without = [np.delete(np.delete(products, k, 0), k, 1) for k in range(n)]
        parts = [(w.sum() - np.trace(w)) / ((n - 1) * (n - 2)) for w in without]
        error = np.sqrt((n - 1) / n * ((np.array(parts) - np.mean(parts)) ** 2).sum())
        half = (power / signal - 1) if signal > 0 else np.inf  # rollouts for as much signal as noise
        print(f"own part {own_part}: {n} rollouts of {np.mean(sizes):.0f} decisions. Signal {signal / power:.1%} of a "
              f"direction's power (+-{1.96 * error / power:.1%}). As much signal as noise needs {half:.1f} rollouts, "
              f"{half * np.mean(sizes):.0f} decisions", flush=True)


if __name__ == "__main__":
    main()
