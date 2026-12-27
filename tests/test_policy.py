"""The mark on the weakest enemy in range, without the game."""
import gymnasium as gym
import numpy as np
import pytest
import torch
from stable_baselines3 import PPO

from lessons import aim
from policy import InputsOnly, PossibleActions, take_over, weakest_in_range
from seats import SeatRows, make_policy
from view import ATTACK_ENEMY, BLOCKS, ENEMIES, INPUTS, N_ACTIONS, N_INPUTS


class Rows:
    num_envs, render_mode = 1, None
    observation_space = gym.spaces.Box(-np.inf, np.inf, (N_INPUTS + N_ACTIONS,), np.float32)
    action_space = gym.spaces.Discrete(N_ACTIONS)

    def seed(self, seed):
        pass


def some_units(count: int = 500) -> np.ndarray:
    rng = np.random.default_rng(0)
    rows = rng.random((count, N_INPUTS + N_ACTIONS), np.float32)
    rows[:, N_INPUTS:] = rows[:, N_INPUTS:] > 0.4
    rows[:, N_INPUTS] = 1
    rows[:, INPUTS.index("unit.cooldown")] = 0
    enemies = rows[:, BLOCKS["enemies"]].reshape(count, ENEMIES, -1)
    enemies[:, :, 9] = 0.5  # they shoot from afar, so the rule only aims
    enemies[:, :, 6] = rng.integers(1, 6, (count, ENEMIES)) / 10  # some are equally weak
    rows[:, BLOCKS["enemies"]] = enemies.reshape(count, -1)
    return rows


class OldRows(Rows):
    """From before inputs were added."""

    observation_space = gym.spaces.Box(-np.inf, np.inf, (379 + N_ACTIONS,), np.float32)


def a_model(mark: bool, rows=Rows):
    return make_policy(SeatRows(rows(), 1), PossibleActions, n_steps=8, batch_size=8, seed=0,
                       policy_kwargs={"net_arch": [16], "features_extractor_kwargs": {"mark_weakest": mark}})


def test_the_mark_is_on_the_target_of_the_rule_and_on_those_as_weak():
    rows = some_units()
    marks = weakest_in_range(torch.as_tensor(rows[:, :N_INPUTS]), torch.as_tensor(rows[:, N_INPUTS:]) > 0.5).numpy()
    shots = aim(rows[:, :N_INPUTS], rows[:, N_INPUTS:] > 0.5)
    assert (shots >= 0).any() and (shots < 0).any()
    for row, shot, mark in zip(rows, shots, marks):
        health = row[BLOCKS["enemies"]].reshape(ENEMIES, -1)[:, 6]
        assert mark.any() == (shot >= 0)
        assert shot < 0 or mark[shot - ATTACK_ENEMY] == 1 and set(health[mark > 0]) == {health[shot - ATTACK_ENEMY]}


def test_a_model_that_gets_marks_first_plays_as_before(tmp_path):
    rows, old, new = some_units(), a_model(False), a_model(True)
    take_over(new.policy, old.policy)
    with torch.no_grad():
        seen = torch.as_tensor(rows)
        for of_old, of_new in ((old.policy.get_distribution(seen).distribution.probs,
                                new.policy.get_distribution(seen).distribution.probs),
                               (old.policy.predict_values(seen), new.policy.predict_values(seen))):
            assert torch.allclose(of_old, of_new, atol=1e-6)
    # Its file says that it has marks, and the same loading reads both kinds
    for model, mark in ((old, False), (new, True)):
        model.save(tmp_path / "model.zip")
        loaded = PPO.load(tmp_path / "model.zip", device="cpu")
        assert loaded.policy.features_extractor.mark_weakest == mark
        assert (loaded.predict(rows, deterministic=True)[0] == model.predict(rows, deterministic=True)[0]).all()


@pytest.mark.parametrize("had, gets", [(False, False), (False, True), (True, True)])
def test_a_model_from_before_some_inputs_plays_as_before(had, gets):
    rows, old, new = some_units(), a_model(had, OldRows), a_model(gets)
    take_over(new.policy, old.policy)
    before, seen = torch.as_tensor(np.delete(rows, np.s_[379:N_INPUTS], axis=1)), torch.as_tensor(rows)
    with torch.no_grad():
        assert torch.allclose(old.policy.get_distribution(before).distribution.probs,
                              new.policy.get_distribution(seen).distribution.probs, atol=1e-6)
        assert torch.allclose(old.policy.predict_values(before), new.policy.predict_values(seen), atol=1e-5)
    assert (old.predict(before.numpy(), deterministic=True)[0] == new.predict(rows, deterministic=True)[0]).all()


def test_without_marks_the_network_sees_only_the_inputs():
    rows = some_units(3)
    assert (InputsOnly(Rows.observation_space)(torch.as_tensor(rows)).numpy() == rows[:, :N_INPUTS]).all()
