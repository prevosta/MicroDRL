"""Training ends with an error when a game freezes or fails."""
import time

import gymnasium as gym
import numpy as np
import pytest

import train


class Toy(gym.Env):
    """Stands in for a game: action 1 freezes it, action 2 makes it fail."""

    observation_space, action_space = gym.spaces.Box(-1, 1, (1,), np.float32), gym.spaces.Discrete(3)

    def reset(self, *, seed=None, options=None):
        return np.zeros(1, np.float32), {}

    def step(self, action):
        if action == 1:
            time.sleep(1000)
        if action == 2:
            raise RuntimeError("made up")
        return np.zeros(1, np.float32), 0.0, False, False, {}


@pytest.fixture
def envs():
    envs = train.ParallelEnvs([Toy] * 2, start_method="spawn")
    envs.reset()
    envs.step(np.array([0, 0]))
    yield envs
    envs.close()


@pytest.mark.parametrize("action, message", [(1, "Game 2 of 2 gave no answer"), (2, "A game failed")])
def test_frozen_or_failed_game(envs, monkeypatch, action, message):
    monkeypatch.setattr(train, "GAME_LIMIT", 2)
    start = time.time()
    with pytest.raises(RuntimeError, match=message):
        envs.step(np.array([0, action]))
    assert time.time() - start < 10
    assert envs.closed
    for process in envs.processes:
        process.join(5)
        assert not process.is_alive()
