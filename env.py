"""Gymnasium environment: one Reaper against one Zealot in headless StarCraft II."""
import asyncio
import os
from pathlib import Path

import gymnasium as gym
import numpy as np
from loguru import logger
from sc2 import maps
from sc2.bot_ai import BotAI
from sc2.client import Client
from sc2.data import Difficulty, Race
from sc2.ids.unit_typeid import UnitTypeId
from sc2.paths import Paths
from sc2.player import Bot, Computer
from sc2.position import Point2
from sc2.sc2process import SC2Process

import micro
from arena import without_rounds

logger.disable("sc2")

LADDER_MAP = Path(__file__).parent / "maps/Tier1MicroAIArena_v3.SC2Map"
TRAINING_MAP = "Tier1MicroAIArena_v3_training"  # replays look for a map with this name
MAX_STEPS = 960 // micro.GAME_STEP  # the ladder map's round timer, in game frames
EPISODES_PER_GAME = 200  # start a fresh game now and then
ENEMY_TOTAL = 150.0  # Zealot health + shield
OWN_DAMAGE_WEIGHT = 0.5  # below 1, so trading hits beats never fighting
TIME_COST = 1.0  # spread over a full fight, so running away until time is up is not free
# The two spawn zones of the ladder map. As on the ladder, each army's zone shifts at random every
# round, then its units appear at random inside it.
SPAWN_CENTERS = np.array([(20.0, 28.0), (52.0, 28.0)])
ZONE_SHIFT = np.array([1.0, 4.0])
ZONE_HALF_SIZE = np.array([2.0, 3.0])


class ReaperEnv(gym.Env):
    observation_space = gym.spaces.Box(-5, 5, (micro.OBS_SIZE,), np.float32)
    action_space = gym.spaces.Discrete(micro.N_ACTIONS)

    def __init__(self):
        # Every parallel env installs the map, so swap it in whole
        temporary = Paths.MAPS / f"{TRAINING_MAP}.{os.getpid()}"
        temporary.write_bytes(without_rounds(LADDER_MAP))
        temporary.replace(Paths.MAPS / f"{TRAINING_MAP}.SC2Map")
        self.loop = asyncio.new_event_loop()
        self.process = None
        self.episodes = 0

    # Gymnasium API

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        self.loop.run_until_complete(self._reset(new_game=bool(options and options.get("new_game"))))
        return self._observation(), {}

    def step(self, action):
        return self.loop.run_until_complete(self._step(int(action)))

    def save_replay(self, path: str):
        """Save every fight played since the current game started."""
        self.loop.run_until_complete(self.client.save_replay(path))

    def close(self):
        if self.process:
            self.loop.run_until_complete(self.process.__aexit__(None, None, None))
            self.process = None
        if not self.loop.is_closed():
            self.loop.close()

    # StarCraft II

    async def _start_game(self):
        if self.process is None:
            self.process = SC2Process()
            self.controller = await self.process.__aenter__()
            self.client = Client(self.controller._ws)
        elif self.client.in_game:
            await self.client.leave()
        players = [Bot(Race.Terran, BotAI()), Computer(Race.Protoss, Difficulty.VeryEasy)]
        result = await self.controller.create_game(maps.get(TRAINING_MAP), players, realtime=False)
        if result.create_game.HasField("error"):
            raise RuntimeError(f"create_game failed: {result.create_game}")
        await self.client.join_game(race=Race.Terran)
        await self.client.debug_show_map()  # the micro ladder has no fog of war
        await self.client.debug_control_enemy()  # lets us give the Zealot orders
        self.episodes = 0

    async def _observe_units(self):
        response = await self.client.observation()
        if self.client._game_result:
            raise RuntimeError("The game ended unexpectedly")
        raw = response.observation.observation.raw_data
        self.units = raw.units
        self.dead = set(raw.event.dead_units)

    async def _reset(self, new_game: bool = False):
        if new_game or self.process is None or self.episodes >= EPISODES_PER_GAME:
            await self._start_game()
        self.episodes += 1
        self.steps = 0

        await self._observe_units()
        # Remove what is left of the previous fight
        old = [u.tag for u in self.units if u.alliance in (micro.SELF, micro.ENEMY)]
        if old:
            await self.client.debug_kill_unit(old)
            await self.client.step(2)

        # Opposite sides of the map, swapped at random as the ladder swaps them between rounds
        shift = self.np_random.uniform(-ZONE_SHIFT, ZONE_SHIFT, (2, 2))
        spawns = SPAWN_CENTERS + shift + self.np_random.uniform(-ZONE_HALF_SIZE, ZONE_HALF_SIZE, (2, 2))
        own, enemy = (Point2(map(float, xy)) for xy in self.np_random.permutation(spawns))
        await self.client.debug_create_unit(
            [
                (UnitTypeId.REAPER, 1, own, 1),
                (UnitTypeId.ZEALOT, 1, enemy, 2),
            ]
        )
        for _ in range(10):
            await self.client.step(2)
            await self._observe_units()
            reaper = self._find(micro.SELF, UnitTypeId.REAPER, old)
            zealot = self._find(micro.ENEMY, UnitTypeId.ZEALOT, old)
            if reaper and zealot:
                break
        else:
            raise RuntimeError("Units did not spawn")
        self.tag, self.enemy_tag = reaper.tag, zealot.tag
        self.unit, self.enemy, self.alive = reaper, zealot, True
        await self._refresh()
        self.score = self._score()

    def _find(self, alliance: int, unit_type: UnitTypeId, exclude: list[int]):
        for u in self.units:
            if u.alliance == alliance and u.unit_type == unit_type.value and u.tag not in exclude:
                return u
        return None

    async def _refresh(self):
        """Update everything the next observation and command need."""
        by_tag = {u.tag: u for u in self.units}
        # Only a death event counts as dead: a unit can also just be out of sight
        self.alive = self.tag not in self.dead
        self.enemy = None if self.enemy_tag in self.dead else by_tag.get(self.enemy_tag, self.enemy)
        if self.alive:
            self.unit = by_tag.get(self.tag, self.unit)
            self.grenade = self.tag in await micro.grenades_ready(self.client, [self.tag])
        self.enemies = [self.enemy] if self.enemy else []

    def _observation(self):
        return micro.observe(self.unit, self.enemies, self.grenade)

    def _score(self) -> float:
        """Weighted own health minus enemy health, each as a fraction of full."""
        own = self.unit.health / self.unit.health_max if self.alive else 0.0
        enemy = (self.enemy.health + self.enemy.shield) / ENEMY_TOTAL if self.enemy else 0.0
        return OWN_DAMAGE_WEIGHT * own - enemy

    async def _step(self, action: int):
        # Without orders, the built-in AI walks its Zealot home instead of fighting
        chase = micro.command(micro.ATTACK, self.enemy, [self.unit], False)
        await micro.send(self.client, [micro.command(action, self.unit, self.enemies, self.grenade), chase])
        await self.client.step(micro.GAME_STEP)
        await self._observe_units()
        await self._refresh()
        self.steps += 1

        score = self._score()
        reward = score - self.score - TIME_COST / MAX_STEPS
        self.score = score
        won = self.enemy is None and self.alive
        terminated = self.enemy is None or not self.alive
        if terminated:
            reward += 1.0 if won else -1.0
        truncated = not terminated and self.steps >= MAX_STEPS
        info = {"is_success": won} if terminated or truncated else {}
        return self._observation(), float(reward), terminated, truncated, info
