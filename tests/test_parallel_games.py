"""A game that fails or freezes ends the training, instead of leaving it to wait forever."""
import os
import time
from functools import partial

import gymnasium as gym
import numpy as np
import pytest

import parallel_games
from parallel_games import ParallelGames


class Game(gym.Env):
    observation_space, action_space = gym.spaces.Box(0, 1, (1,)), gym.spaces.Discrete(2)

    def __init__(self, trouble=None):
        self.trouble = trouble

    def reset(self, *, seed=None, options=None):
        return np.zeros((3, 1), np.float32), {}

    def step(self, action):
        if self.trouble == "dies":
            os._exit(1)
        if self.trouble == "fails":
            raise ValueError("made up")
        if self.trouble == "freezes":
            time.sleep(60)
        return np.zeros((3, 1), np.float32), np.zeros(3), False, False, {}


@pytest.mark.parametrize("trouble, message", [
    ("dies", "A game failed"), ("fails", "A game failed"), ("freezes", "Game 2 of 2 gave no answer"),
])
def test_trouble_ends_the_training(monkeypatch, trouble, message):
    monkeypatch.setattr(parallel_games, "LIMIT", 1)
    games = ParallelGames([Game, partial(Game, trouble)], start_method="fork")
    assert games.reset().shape == (2, 3, 1)
    start = time.time()
    with pytest.raises(RuntimeError, match=message):
        games.step(np.zeros((2, 3), int))
    games.close()
    assert time.time() - start < 10 and not any(p.is_alive() for p in games.processes)
