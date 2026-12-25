"""The ladder bot gives the same orders as training for the same units, whatever the model was trained without."""
import ast
import asyncio
from pathlib import Path
from types import SimpleNamespace

import gymnasium as gym
import numpy as np
import pytest
from conftest import make_unit
from s2clientprotocol import query_pb2, sc2api_pb2
from sc2.bot_ai import BotAI
from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId
from stable_baselines3 import PPO

import bot
import micro
from env import ReaperEnv


class Spaces(gym.Env):
    """Only what is needed to make an untrained model."""

    observation_space = ReaperEnv.observation_space

    def __init__(self, actions: int):
        self.action_space = gym.spaces.Discrete(actions)


def save_model(path, hidden_groups=(), hidden_actions=(), seed=3):
    model = PPO("MlpPolicy", Spaces(len(micro.available_actions(hidden_actions))), device="cpu", seed=seed)
    model.policy.action_net.weight.data *= 100  # clear preferences, so that it takes different actions
    model.hidden_groups = list(hidden_groups)
    model.save(path)


class Sent(Exception):
    """Stops env.py after it has sent its orders."""


class FakeClient:
    def __init__(self, grenade_ready: bool, stop: bool):
        self.ready, self.stop, self.commands = grenade_ready, stop, []

    async def _execute(self, query=None, action=None):
        if query is not None:
            answer = query_pb2.ResponseQuery()
            for asked in query.abilities:
                abilities = answer.abilities.add(unit_tag=asked.unit_tag).abilities
                if self.ready:
                    abilities.add(ability_id=AbilityId.KD8CHARGE_KD8CHARGE.value)
            return SimpleNamespace(query=answer)
        self.commands = [a.action_raw.unit_command for a in action.actions]
        if self.stop:
            raise Sent
        return SimpleNamespace(action=sc2api_pb2.ResponseAction(result=[1] * len(action.actions)))


def bot_order(unit, enemies, grenade_ready, arena, unit_data):
    client = FakeClient(grenade_ready, stop=False)
    player = bot.MicroBot()
    player.client, player.terrain, player.structure_ids = client, arena, set()
    player.clock = micro.RoundClock(2)  # attacks in the first round, as training assumes
    player.game_data = SimpleNamespace(units=unit_data)
    player.game_info = SimpleNamespace(pathing_grid=SimpleNamespace(_proto=SimpleNamespace(data=arena.grid)))
    player.state = SimpleNamespace(observation_raw=SimpleNamespace(units=[unit, *enemies]), game_loop=100)
    player.attack_move = lambda units: None
    player.units = SimpleNamespace(tags_not_in=lambda tags: [])
    asyncio.run(player.micro_step())
    return next((c for c in client.commands if unit.tag in c.unit_tags), None)


def training_order(model, hidden_groups, hidden_actions, unit, enemies, grenade_ready, arena, unit_data):
    env = object.__new__(ReaperEnv)  # without starting a game
    env.client = FakeClient(grenade_ready, stop=True)
    env.visible, env.actions = micro.visible_inputs(hidden_groups), micro.available_actions(hidden_actions)
    env.terrain, env.observer = arena, micro.Observer(unit_data, arena)
    env.units, env.unit, env.enemies = [unit, *enemies], unit, {e.tag: e for e in enemies}
    env.raid, env.dead, env.frame, env.steps, env.enemy_upgrades = None, set(), 100, 0, set()
    asyncio.run(env._refresh())
    action = int(model.predict(env.observation, deterministic=True)[0])
    try:
        asyncio.run(env._step(action))
    except Sent:
        pass
    order = next((c for c in env.client.commands if unit.tag in c.unit_tags), None)
    return env.actions[action], order


@pytest.mark.parametrize("hidden_groups, hidden_actions", [
    ((), ()),
    ((), ("targets",)),  # 14 actions, as the models of December 2026
    (("cliffs", "raid"), ("targets",)),
    (("health",), ("targets", "throws")),
])
def test_same_orders_as_in_training(hidden_groups, hidden_actions, tmp_path, monkeypatch, arena, unit_data):
    path = tmp_path / "model.zip"
    monkeypatch.setattr(bot, "MODEL", path)
    rng, taken = np.random.default_rng(1), set()
    types = [UnitTypeId.ZERGLING, UnitTypeId.MARINE, UnitTypeId.SCV]
    for i in range(25):
        if i % 5 == 0:  # one random model prefers a few actions
            save_model(path, hidden_groups, hidden_actions, seed=i)
            model = PPO.load(path, device="cpu")
        x, y = rng.uniform((14, 18), (58, 38))
        unit = make_unit(UnitTypeId.REAPER, 1, x, y, micro.SELF, health=float(rng.integers(1, 60)))
        enemies = [
            make_unit(types[rng.integers(3)], 10 + i, *rng.uniform((13, 17), (59, 39)), health=float(rng.integers(1, 50)))
            for i in range(rng.integers(1, 9))
        ]
        ready = bool(rng.integers(2))
        action, expected = training_order(model, hidden_groups, hidden_actions, unit, enemies, ready, arena, unit_data)
        assert bot_order(unit, enemies, ready, arena, unit_data) == expected
        taken.add(action)
    assert len(taken) > 3 and max(taken) >= micro.ATTACK  # not the same few orders every time


def test_models_with_other_inputs(tmp_path, monkeypatch, arena, unit_data):
    monkeypatch.setattr(bot, "MODEL", tmp_path / "model.zip")
    unit, enemies = make_unit(UnitTypeId.REAPER, 1, 30, 30, micro.SELF), [make_unit(UnitTypeId.ZERGLING, 10, 32, 30)]
    for size in micro.INPUT_SETS:
        monkeypatch.setattr(Spaces, "observation_space", gym.spaces.Box(-5, 5, (size,), np.float32))
        save_model(tmp_path / "model.zip")
        bot_order(unit, enemies, True, arena, unit_data)
    monkeypatch.setattr(Spaces, "observation_space", gym.spaces.Box(-5, 5, (121,), np.float32))
    save_model(tmp_path / "model.zip")
    with pytest.raises(ValueError, match="121 inputs"):
        bot.MicroBot()


def test_attributes_do_not_clash_with_those_of_python_sc2():
    """BotAI empties its own `actions` every step, for example."""
    names = {
        node.attr for node in ast.walk(ast.parse(Path(bot.__file__).read_text(encoding="utf8")))
        if isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Store) and getattr(node.value, "id", "") == "self"
    }
    base = BotAI()
    base._initialize_variables()
    assert {"player", "terrain"} <= names
    assert "actions" in {*dir(BotAI), *vars(base)}  # so that this test would notice
    assert not names & {*dir(BotAI), *vars(base)}
