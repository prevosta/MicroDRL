"""Learning to play like a rule, without the game."""
import gymnasium as gym
import numpy as np
import pytest

import army_env
import train
from lessons import RULES, give_lessons, returns_of
from policy import PossibleActions
from seats import SeatRows, make_policy
from view import N_ACTIONS, N_INPUTS


def test_returns_end_with_the_fight():
    rewards = np.array([[1.0, 0], [2, 1], [4, 0], [8, 1]])
    dones = np.array([[False, False], [True, False], [False, False], [False, True]])
    returns, seen = returns_of(rewards, dones, 0.5)
    assert returns.tolist() == [[2, 0.625], [2, 1.25], [8, 0.5], [8, 1]]
    assert seen.tolist() == [[True, True], [True, True], [False, True], [False, True]]  # its last fight goes on


class Shown:
    """Two games with two seats, in fights of 5 decisions. The first input says which action the rule takes."""

    num_envs, render_mode = 2, None
    observation_space = gym.spaces.Box(-np.inf, np.inf, (N_INPUTS + N_ACTIONS,), np.float32)
    action_space = gym.spaces.Discrete(N_ACTIONS)

    def __init__(self):
        self.rng, self.played = np.random.default_rng(0), []

    def seed(self, seed):
        pass

    def reset(self):
        self.step_number = 0
        return self._look()

    def _look(self):
        self.right = self.rng.integers(1, 4, (2, 2))
        seen = np.zeros((2, 2, N_INPUTS + N_ACTIONS), np.float32)
        seen[:, :, 0] = self.right
        seen[:, :, N_INPUTS : N_INPUTS + 4] = 1
        seen[1, 1] = 0  # a dead unit
        return seen

    def step_async(self, actions):
        self.played.append(actions)

    def step_wait(self):
        self.step_number += 1
        over = self.step_number % 5 == 0
        rewards = np.full((2, 2), float(over), np.float32)
        return self._look(), rewards, np.full(2, over), [{"won": True, "decisions": 5}] * 2


@pytest.mark.parametrize("lessons", [1, 2])
def test_a_policy_learns_the_rule_and_what_it_earns(monkeypatch, lessons):
    monkeypatch.setattr("lessons.BATCH", 64)  # for the few examples here
    monkeypatch.setitem(RULES, "made up", lambda inputs, allowed: inputs[:, 0].astype(int))
    rows = SeatRows(Shown(), 2)
    model = make_policy(rows, PossibleActions, n_steps=8, batch_size=8, gamma=0.5, seed=0)
    report = give_lessons(model, "made up", fights=400, lessons=lessons)
    assert len(report) == lessons and report[0]["examples"] == 3 * 5 * 200 and report[0]["won"] == 1
    assert report[-1]["examples"] == lessons * 3000
    assert report[-1]["same_first_choice"] > 0.98 and report[-1]["mean_probability"] > 0.9
    # PPO goes on from there, with an optimizer that starts fresh
    assert not model.policy.optimizer.state
    model.learn(32)


def test_the_own_part_is_the_same_everywhere():
    assert train.OWN_PART == army_env.OWN_PART
