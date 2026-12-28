"""Lets several units of one game learn as one policy with PPO.

Each seat of army_env.ArmyEnv becomes a row of its own for Stable-Baselines3. Rows whose observation is all 0 have no
living unit: they are no decisions to learn from, but pass what happens later back to the unit's last decision.
"""
import numpy as np
from stable_baselines3 import PPO
from stable_baselines3.common.buffers import RolloutBuffer
from stable_baselines3.common.vec_env.base_vec_env import VecEnvWrapper

import offers


class SeatRows(VecEnvWrapper):
    """Turns games with [seat, input] observations into one row per seat, game after game."""

    def __init__(self, games, seats: int):
        super().__init__(games)
        self.games, self.seats = games.num_envs, seats
        self.num_envs = self.games * seats
        self.abilities = None  # names of those that are offered. None: all, for the rules that teach

    def reset(self) -> np.ndarray:
        self.returns = np.zeros(self.games)
        return self._rows(self.venv.reset())

    def step_async(self, actions: np.ndarray):
        self.venv.step_async(np.reshape(actions, (self.games, self.seats)))

    def step_wait(self) -> tuple:
        observations, rewards, dones, infos = self.venv.step_wait()
        self.returns += rewards.mean(axis=1)
        rows = [{} for _ in range(self.num_envs)]
        for game in np.flatnonzero(dones):
            # One fight counts once, whatever the number of seats
            info = infos[game]
            rows[game * self.seats] = info | {"episode": {"r": float(self.returns[game]), "l": info["decisions"]}}
            self.returns[game] = 0
        return self._rows(observations), rewards.reshape(-1), np.repeat(dones, self.seats), rows

    def _rows(self, observations: np.ndarray) -> np.ndarray:
        rows = observations.reshape(self.num_envs, *observations.shape[2:])
        self.living = rows.any(axis=1)
        if self.abilities is not None:
            rows = offers.limit_rows(rows.copy(), self.abilities)
        return rows


class SeatBuffer(RolloutBuffer):
    """Learns only from the decisions of living units. Set `rows` to the SeatRows before learning."""

    rows: SeatRows

    def compute_returns_and_advantage(self, last_values, dones: np.ndarray):
        """As the original, but the value of a row without a living unit is not the policy's guess, which means nothing
        there. It is what the row still gets, up to the end of the fight."""
        self.living = self.observations.any(axis=-1)  # [step, row]
        values = last_values.clone().cpu().numpy().reshape(-1, self.rows.seats)
        # A fight that is still going on: a dead unit can expect what its living teammates do
        alive = self.rows.living.reshape(-1, self.rows.seats)
        mean = (values * alive).sum(axis=1, keepdims=True) / np.maximum(alive.sum(axis=1, keepdims=True), 1)
        next_values, next_advantage = np.where(alive, values, mean).flatten(), 0.0
        goes_on = 1.0 - dones.astype(np.float32)
        for step in reversed(range(self.buffer_size)):
            future = self.rewards[step] + self.gamma * goes_on * next_values
            self.values[step] = np.where(self.living[step], self.values[step], future)
            next_advantage = future - self.values[step] + self.gamma * self.gae_lambda * goes_on * next_advantage
            self.advantages[step] = next_advantage
            goes_on, next_values = 1.0 - self.episode_starts[step], self.values[step]
        self.returns = self.advantages + self.values

    def get(self, batch_size: int | None = None):
        if not self.generator_ready:
            self.decisions = np.flatnonzero(self.swap_and_flatten(self.living))
            next(super().get(1))  # flattens the data
        order = np.random.permutation(self.decisions)
        for start in range(0, len(order), batch_size or len(order)):
            yield self._get_samples(order[start : start + (batch_size or len(order))])


def make_policy(rows: SeatRows, network="MlpPolicy", **options) -> PPO:
    """A new policy that learns from every seat. options: those of PPO."""
    model = PPO(network, rows, rollout_buffer_class=SeatBuffer, device="cpu", **options)
    model.rollout_buffer.rows = rows
    return model
