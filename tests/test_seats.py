"""Several units that learn as one policy: which decisions count, and what they are worth."""
from types import SimpleNamespace

import gymnasium as gym
import numpy as np
import pytest
import torch
from stable_baselines3.common.buffers import RolloutBuffer

from seats import SeatBuffer, SeatRows, make_policy

GAMMA, LAMBDA = 0.9, 0.8


def fill(buffer_class, living, rewards, values, last_values, last_living, starts=None, dones=None, seats=2):
    """A full buffer from arrays indexed [step, row]. Each living observation is its step and row, counted from 1."""
    steps, rows = np.shape(living)
    buffer = buffer_class(
        steps, gym.spaces.Box(-99, 99, (2,)), gym.spaces.Discrete(3), device="cpu", gamma=GAMMA, gae_lambda=LAMBDA,
        n_envs=rows,
    )
    buffer.rows = SimpleNamespace(seats=seats, living=np.array(last_living, dtype=bool))
    starts = np.zeros((steps, rows)) if starts is None else np.array(starts)
    for t in range(steps):
        obs = np.array([[t + 1, row + 1] if living[t][row] else [0, 0] for row in range(rows)], dtype=np.float32)
        buffer.add(
            obs, np.zeros(rows), np.array(rewards[t]), starts[t], torch.tensor(values[t], dtype=torch.float32),
            torch.zeros(rows),
        )
    buffer.compute_returns_and_advantage(
        torch.tensor(last_values, dtype=torch.float32), np.zeros(rows) if dones is None else np.array(dones)
    )
    return buffer


def test_the_same_as_the_original_when_everyone_lives():
    rng = np.random.default_rng(0)
    data = dict(
        living=np.ones((6, 4), dtype=bool), rewards=rng.normal(size=(6, 4)), values=rng.normal(size=(6, 4)),
        last_values=rng.normal(size=4), last_living=[1] * 4, starts=rng.random((6, 4)) < 0.3, dones=[0, 1, 0, 1],
    )
    ours, original = fill(SeatBuffer, **data), fill(RolloutBuffer, **data)
    np.testing.assert_allclose(ours.advantages, original.advantages, rtol=1e-5, atol=1e-6)
    np.testing.assert_allclose(ours.returns, original.returns, rtol=1e-5, atol=1e-6)


def test_a_dead_unit_learns_how_the_fight_ended():
    # The unit in row 0 dies after its first decision. Two steps later its side wins. The policy's values for the
    # steps without a living unit are nonsense and must not matter.
    buffer = fill(
        SeatBuffer, living=[[1, 1], [0, 1], [0, 1]], rewards=[[0.5, 0], [0, 0], [1, 1]],
        values=[[0.2, 0.3], [77, 0.3], [-55, 0.3]], last_values=[99, 99], last_living=[1, 1], dones=[1, 1],
    )
    assert buffer.returns[0, 0] == pytest.approx(0.5 + GAMMA**2 * 1)
    assert buffer.advantages[0, 0] == pytest.approx(0.5 + GAMMA**2 * 1 - 0.2)


def test_an_unfinished_fight_is_worth_what_the_living_teammates_expect():
    buffer = fill(
        SeatBuffer, living=[[1, 1, 1], [0, 1, 1]], rewards=np.zeros((2, 3)), values=np.zeros((2, 3)),
        last_values=[99, 2, 4], last_living=[0, 1, 1], seats=3,
    )
    assert buffer.returns[0, 0] == pytest.approx(GAMMA**2 * 3)


def test_the_next_fight_is_not_credited_to_the_dead():
    buffer = fill(
        SeatBuffer, living=[[1, 1], [0, 1], [1, 1]], rewards=[[0, 0], [-1, -1], [50, 50]], values=np.zeros((3, 2)),
        last_values=[0, 0], last_living=[1, 1], starts=[[0, 0], [0, 0], [1, 1]],
    )
    assert buffer.returns[0, 0] == pytest.approx(GAMMA * -1)


@pytest.mark.parametrize("batch_size", [None, 1, 4])
def test_only_decisions_of_living_units_are_learned_from(batch_size):
    living = np.array([[1, 1, 1, 0], [0, 1, 1, 0], [0, 1, 0, 0]], dtype=bool)
    data = dict(rewards=np.zeros((3, 4)), values=np.zeros((3, 4)), last_values=np.zeros(4), last_living=living[2])
    buffer = fill(SeatBuffer, living, **data)
    for _ in range(2):  # PPO reads the buffer several times
        seen = [tuple(obs) for batch in buffer.get(batch_size) for obs in batch.observations.int().tolist()]
        assert sorted(seen) == [(t + 1, row + 1) for t, row in np.argwhere(living)]


class TwoGames:
    """Stands in for two parallel games with three seats each."""

    num_envs, render_mode = 2, None
    observation_space, action_space = gym.spaces.Box(-9, 9, (2,)), gym.spaces.Discrete(3)

    def reset(self):
        return np.ones((2, 3, 2))

    def step_async(self, actions):
        self.actions = actions

    def step_wait(self):
        obs = np.ones((2, 3, 2))
        obs[1, 2] = 0
        rewards = np.array([[1.0, 2, 3], [4, 5, 6]])
        return obs, rewards, np.array([False, True]), [{}, {"kind": "a", "is_success": True, "decisions": 7}]


def test_rows_go_game_by_game_and_a_fight_counts_once():
    games = TwoGames()
    rows = SeatRows(games, 3)
    assert rows.num_envs == 6 and rows.reset().shape == (6, 2)
    obs, rewards, dones, infos = rows.step(np.arange(6))
    assert games.actions.tolist() == [[0, 1, 2], [3, 4, 5]]
    assert rewards.tolist() == [1, 2, 3, 4, 5, 6] and dones.tolist() == [False] * 3 + [True] * 3
    assert rows.living.tolist() == [True] * 5 + [False]
    assert [i for i, info in enumerate(infos) if info] == [3]
    assert infos[3]["episode"] == {"r": 5.0, "l": 7}


class Sacrifice:
    """Four parallel games with two seats. Seat 0 acts once and dies. Its side wins three decisions later if that
    action was 2, whatever seat 1 does."""

    num_envs, render_mode = 4, None
    observation_space, action_space = gym.spaces.Box(-9, 9, (2,)), gym.spaces.Discrete(3)

    def seed(self, seed):
        pass

    def _observe(self):
        obs = np.zeros((4, 2, 2), dtype=np.float32)
        obs[:, 1] = 1, -1
        obs[self.time == 0, 0] = 1, 1
        return obs

    def reset(self):
        self.time, self.right = np.zeros(4, dtype=int), np.zeros(4, dtype=bool)
        return self._observe()

    def step_async(self, actions):
        first = self.time == 0
        self.right[first] = actions[first, 0] == 2

    def step_wait(self):
        self.time += 1
        dones = self.time == 4
        rewards = np.repeat((dones * np.where(self.right, 1.0, -1.0))[:, None], 2, axis=1)
        self.time[dones] = 0
        return self._observe(), rewards, dones, [{"decisions": 4}] * 4


def test_ppo_learns_an_action_that_pays_only_after_death():
    model = make_policy(SeatRows(Sacrifice(), 2), n_steps=256, batch_size=256, learning_rate=1e-3, seed=0)
    model.learn(12_288)
    assert model.predict(np.array([1, 1], dtype=np.float32), deterministic=True)[0] == 2
    policy = model.policy.get_distribution(torch.tensor([[1.0, 1.0]])).distribution.probs[0, 2]
    assert policy > 0.9
