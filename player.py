"""A trained model that plays with the inputs and actions it was trained with."""
from pathlib import Path

import numpy as np
from stable_baselines3 import PPO

import micro


class Player:
    def __init__(self, model: Path):
        self.model = PPO.load(model, device="cpu")
        size, count = self.model.observation_space.shape[0], int(self.model.action_space.n)
        if size != micro.OBS_SIZE or count not in micro.ACTION_SETS:
            raise ValueError(
                f"{model} has {size} inputs and {count} actions, but this micro.py works with {micro.OBS_SIZE} inputs "
                f"and {', '.join(map(str, sorted(micro.ACTION_SETS)))} actions"
            )
        self.actions = micro.ACTION_SETS[count]
        self.visible = micro.visible_inputs(micro.hidden_groups(self.model))

    def decide(self, observation: np.ndarray) -> int:
        """The action, as micro.command counts them, for an observation with every input."""
        action, _ = self.model.predict(self.visible * observation, deterministic=True)
        return self.actions[int(action)]
