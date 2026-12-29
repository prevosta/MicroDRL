"""Which way of teaching makes a model aim at the weakest enemy? Plays no fight with what it teaches.

    python aim_lessons.py MODEL.zip     in the container, from /app

The model plays the fights of a lesson once. All ways learn from these same fights, each from the same model, and are
compared on whole fights that were held back: how many of the loaded shots, where the rule names a target, go at an
enemy that is as weak as the weakest in range, by the most likely action.
"""
import copy
import sys
import time
from functools import partial
from pathlib import Path

import numpy as np
import torch
from stable_baselines3 import PPO

sys.path.insert(0, "/app")
from army_env import ArmyEnv  # noqa: E402
from army_test import FIGHTS, HELD_OUT_MAPS, MAPS  # noqa: E402
from lessons import RULES, _known, record, teach_actions  # noqa: E402
from parallel_games import ParallelGames  # noqa: E402
from seats import SeatRows  # noqa: E402
from view import ATTACK_ENEMY, BLOCKS, INPUTS  # noqa: E402

EQUAL = ("10 Marine vs 10 Marine", "10 Marine + 5 Marauder vs 10 Marine + 5 Marauder")
NAMES = (*EQUAL, "12 Marine + 4 Marauder vs 7 Zealot + 3 Stalker", "10 Marine vs 20 Zergling")
PLAYED = 540  # fights, as in the three lessons of army/aimed
# name: (how much a shot of the rule counts, how often the lesson is gone through, with the mark)
WAYS = {
    "as army/aimed": (1, 10, False),
    "A: counts 10 times": (10, 10, False),
    "A: counts 10 times, 3 times as long": (10, 30, False),
    "B: marked": (1, 10, True),
    "B: marked, counts 10 times": (10, 10, True),
}


class Marked(torch.nn.Module):
    """The first layer of a network, which also gets a mark on the weakest enemy in range. The mark is worked out from
    the inputs, and changes nothing until its weights have learned."""

    def __init__(self, layer: torch.nn.Linear):
        super().__init__()
        self.layer, self.mark = layer, torch.nn.Linear(8, layer.out_features, bias=False)
        torch.nn.init.zeros_(self.mark.weight)

    def forward(self, inputs):
        enemies = inputs[:, BLOCKS["enemies"]].reshape(len(inputs), 8, -1)
        there, gap, health, unseen = (enemies[:, :, k] for k in (0, 5, 6, 18))
        reach = inputs[:, INPUTS.index("unit.range")][:, None]
        in_range = (there > 0) & (unseen < 0.5) & (gap <= reach)
        health = health.masked_fill(~in_range, torch.inf)
        marks = in_range & (health == health.min(dim=1, keepdim=True).values)
        return self.layer(inputs) + self.mark(marks.float())


def at_the_weakest(policy, seen, shown) -> np.ndarray:
    """If each most likely action shoots an enemy as weak as the one that the rule shows."""
    with torch.no_grad():
        chosen = policy.get_distribution(torch.as_tensor(seen)).mode().numpy()
    health = seen[:, BLOCKS["enemies"]].reshape(len(seen), 8, -1)[:, :, 6]
    slot, right, row = chosen - ATTACK_ENEMY, shown - ATTACK_ENEMY, np.arange(len(seen))
    shot = (slot >= 0) & (slot < 8)
    gap = seen[:, BLOCKS["enemies"]].reshape(len(seen), 8, -1)[:, :, 5]
    reach = seen[:, INPUTS.index("unit.range")]
    slot = np.clip(slot, 0, 7)
    return shot & (gap[row, slot] <= reach) & (health[row, slot] <= health[row, right])


def show(name, policy, seen, shown, taught, names):
    known = _known(seen)
    seen, shown, taught, names = (part[known:] for part in (seen, shown, taught, names))
    right = at_the_weakest(policy, seen[taught], shown[taught])
    shares = " / ".join(f"{right[names[taught] == fight].mean():.1%}" for fight in EQUAL)
    with torch.no_grad():
        chosen = policy.get_distribution(torch.as_tensor(seen[~taught])).mode().numpy()
    print(f"{name}: at the weakest {shares} of {taught.sum()} shots, elsewhere as before "
          f"{(chosen == shown[~taught]).mean():.1%}, {time.strftime('%X')}", flush=True)


def main():
    fights = {name: FIGHTS[name] for name in NAMES}
    seats = max(sum(f.ours.values()) for f in fights.values())
    maps = [Path(f"/maps/{name}.SC2Map") for name in MAPS if name not in HELD_OUT_MAPS]
    games = ParallelGames([partial(ArmyEnv, fights, maps, seats, number=n, fog=True, own_part=0.0) for n in range(4)],
                          start_method="fork")
    torch.set_num_threads(6)
    games.seed(777)
    model = PPO.load(sys.argv[1], device="cpu")
    model.policy.action_dist.distribution = None
    before = copy.deepcopy(model.policy)
    torch.manual_seed(777)
    seen, shown, taught, names, _, won, _ = record(
        SeatRows(games, seats), RULES["aim"], PLAYED, model.gamma, lambda rows: model.predict(rows)[0],
        lambda rows: before.predict(rows, deterministic=True)[0], EQUAL)
    games.close()
    print(f"{PLAYED} fights, {won:.0%} won, {len(seen)} decisions, {taught.mean():.1%} of them taught", flush=True)
    show("before", before, seen, shown, taught, names)
    for name, (weight, epochs, marked) in WAYS.items():
        before.action_dist.distribution = None
        before.features_extractor.possible = None
        policy = copy.deepcopy(before)
        if marked:
            policy.mlp_extractor.policy_net[0] = Marked(policy.mlp_extractor.policy_net[0])
        teach_actions(policy, seen, shown, 0, taught, weight, epochs)
        show(name, policy, seen, shown, taught, names)


if __name__ == "__main__":
    main()
