"""Gymnasium environment: one Reaper against a random enemy group in headless StarCraft II."""
import asyncio
import os
from pathlib import Path

import gymnasium as gym
import numpy as np
from loguru import logger
from s2clientprotocol import raw_pb2
from sc2 import maps
from sc2.bot_ai import BotAI
from sc2.client import Client
from sc2.data import Difficulty, Race
from sc2.ids.ability_id import AbilityId
from sc2.ids.buff_id import BuffId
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
UPGRADES_MAP = "Tier1MicroAIArena_v3_upgrades"  # the same, but fights can have upgrades
# How long fights last, in decisions. They go on past the ladder map's round timer while there is fighting
LADDER_STEPS = 960 // micro.GAME_STEP  # the ladder map's round timer
MAX_STEPS = 4 * LADDER_STEPS
# A fight without damage to either side for this long ends as avoided. Longer than from one grenade hit to the next
QUIET_STEPS = 400 // micro.GAME_STEP
FIGHTS_PER_GAME = 200  # start a fresh game now and then
OWN_DAMAGE_WEIGHT = 0.5  # below 1, so trading hits beats never fighting
TIME_COST = 1.0  # spread over MAX_STEPS, so that even the latest win is worth more than avoiding the fight
AVOID_COST = 1.0  # for a fight that ends without a winner because it went quiet. Dying costs more, own health included
STIM_HEALTH = 10  # what Stimpack costs a Marine
STIM_RANGE = 8  # how close an enemy Marine with Stimpack gets before using it
# The two spawn zones of the ladder map. As on the ladder, each army's zone shifts at random every
# round, then its units appear at random inside it.
SPAWN_CENTERS = np.array([(20.0, 28.0), (52.0, 28.0)])
ZONE_SHIFT = np.array([1.0, 4.0])
ZONE_HALF_SIZE = np.array([2.0, 3.0])

# Enemy groups, each as (type, fewest, most). They need different tactics: kiting beats Zerglings, but standing
# and shooting beats a Marine.
FIGHTS = {
    "zealot": [(UnitTypeId.ZEALOT, 1, 1)],
    "zerglings": [(UnitTypeId.ZERGLING, 3, 7)],
    "zealot+zerglings": [(UnitTypeId.ZEALOT, 1, 1), (UnitTypeId.ZERGLING, 2, 3)],
    "marine": [(UnitTypeId.MARINE, 1, 1)],
    "marine+zergling": [(UnitTypeId.MARINE, 1, 1), (UnitTypeId.ZERGLING, 1, 1)],
}
HELD_OUT = {"reaper": [(UnitTypeId.REAPER, 1, 1)]}  # never trained on, to test on an unfamiliar enemy


class ReaperEnv(gym.Env):
    observation_space = gym.spaces.Box(-5, 5, (micro.OBS_SIZE,), np.float32)

    def __init__(
        self,
        fights: dict = FIGHTS,
        in_order: bool = False,
        hidden_groups=(),
        hidden_actions=(),
        upgrades: dict | None = None,
    ):
        """in_order: play the fight kinds in turn, starting over at every seed, instead of at random.
        hidden_groups, hidden_actions: input groups and action groups to leave out.
        upgrades: the enemy's upgrades by fight kind, as names from the game's data."""
        self.in_order, self.upgrades = in_order, upgrades or {}
        self.map = UPGRADES_MAP if self.upgrades else TRAINING_MAP
        self.set_fights(fights)
        self.visible = micro.visible_inputs(hidden_groups)
        self.actions = micro.available_actions(hidden_actions)
        self.action_space = gym.spaces.Discrete(len(self.actions))
        self.played = 0
        # Every parallel env installs the map, so swap it in whole
        temporary = Paths.MAPS / f"{self.map}.{os.getpid()}"
        temporary.write_bytes(without_rounds(LADDER_MAP, upgrades=bool(self.upgrades)))
        temporary.replace(Paths.MAPS / f"{self.map}.SC2Map")
        self.loop = asyncio.new_event_loop()
        self.process = None
        self.fights_this_game = 0

    def set_fights(self, fights: dict, weights: list[float] | None = None):
        """Choose the fight kinds from the next reset on. weights: how often to play each, equal by default."""
        self.fights, self.weights = fights, weights

    # Gymnasium API

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        if seed is not None:
            self.played = 0
        self.loop.run_until_complete(self._reset(new_game=bool(options and options.get("new_game"))))
        return self.observation, {}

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
        result = await self.controller.create_game(maps.get(self.map), players, realtime=False)
        if result.create_game.HasField("error"):
            raise RuntimeError(f"create_game failed: {result.create_game}")
        await self.client.join_game(race=Race.Terran)
        await self.client.debug_show_map()  # the micro ladder has no fog of war
        await self.client.debug_control_enemy()  # lets us give the enemies orders
        self.unit_data = (await self.client.get_game_data()).units
        await self._observe_units()  # the pathing grid is only complete after an observation
        self.terrain = micro.Terrain((await self.client.get_game_info())._proto.start_raw)
        self.fights_this_game = 0
        self.enemy_upgrades = set()  # upgrades the enemy has now

    async def _observe_units(self):
        response = await self.client.observation()
        if self.client._game_result:
            raise RuntimeError("The game ended unexpectedly")
        raw = response.observation.observation.raw_data
        self.units = raw.units
        self.frame = response.observation.observation.game_loop
        self.dead = set(raw.event.dead_units)

    async def _reset(self, new_game: bool = False):
        if new_game or self.process is None or self.fights_this_game >= FIGHTS_PER_GAME:
            await self._start_game()
        self.fights_this_game += 1
        self.steps = self.quiet = 0

        await self._observe_units()
        # Remove what is left of the previous fight
        old = [u.tag for u in self.units if u.alliance in (micro.SELF, micro.ENEMY)]
        if old:
            await self.client.debug_kill_unit(old)
            await self.client.step(2)

        kinds = list(self.fights)
        in_turn = self.played % len(kinds)
        self.kind = kinds[in_turn if self.in_order else self.np_random.choice(len(kinds), p=self.weights)]
        self.played += 1
        await self._set_upgrades(set(self.upgrades.get(self.kind, ())))
        enemy_group = [
            unit_type
            for unit_type, fewest, most in self.fights[self.kind]
            for _ in range(self.np_random.integers(fewest, most + 1))
        ]

        # Opposite sides of the map, swapped at random as the ladder swaps them between rounds
        zones = self.np_random.permutation(SPAWN_CENTERS + self.np_random.uniform(-ZONE_SHIFT, ZONE_SHIFT, (2, 2)))
        await self.client.debug_create_unit(
            [(UnitTypeId.REAPER, 1, self._place(zones[0]), 1)]
            + [(unit_type, 1, self._place(zones[1]), 2) for unit_type in enemy_group]
        )
        for _ in range(10):
            await self.client.step(2)
            await self._observe_units()
            own = self._find(micro.SELF, {UnitTypeId.REAPER.value}, old)
            enemies = self._find(micro.ENEMY, {t.value for t in enemy_group}, old)
            if own and len(enemies) == len(enemy_group):
                break
        else:
            raise RuntimeError("Units did not spawn")
        self.unit, self.alive = own[0], True
        self.enemies = {e.tag: e for e in enemies}
        self.enemy_total = sum(e.health + e.shield for e in enemies)
        self.observer = micro.Observer(self.unit_data, self.terrain)
        await self._refresh()
        self.score, self.lives = self._score(), self._lives()

    async def _set_upgrades(self, wanted: set[str]):
        """Give the enemy exactly these upgrades."""
        changed = sorted(wanted ^ self.enemy_upgrades)
        for name in changed:
            await self.client.chat_send(f"upgrade 2 {name} {int(name in wanted)}", team_only=False)
        if changed:
            await self.client.step(2)
        self.enemy_upgrades = wanted

    def _place(self, zone) -> Point2:
        """A random spot in a spawn zone."""
        return Point2(map(float, zone + self.np_random.uniform(-ZONE_HALF_SIZE, ZONE_HALF_SIZE)))

    def _find(self, alliance: int, unit_types: set[int], exclude: list[int]) -> list:
        return [
            u for u in self.units if u.alliance == alliance and u.unit_type in unit_types and u.tag not in exclude
        ]

    async def _refresh(self):
        """Update everything the next observation and command need."""
        by_tag = {u.tag: u for u in self.units}
        # Only a death event counts as dead: a unit can also just be out of sight
        self.enemies = {tag: by_tag.get(tag, e) for tag, e in self.enemies.items() if tag not in self.dead}
        self.alive = self.unit.tag not in self.dead
        if self.alive:
            self.unit = by_tag.get(self.unit.tag, self.unit)
            ready, jumps = await micro.ask(self.client, [self.unit], self.terrain)
            self.grenade, self.jumps = self.unit.tag in ready, jumps[self.unit.tag]
        self.targets = sorted(self.enemies.values(), key=lambda e: micro.distance(self.unit, e))
        self.observation = self.visible * self.observer.observe(
            self.unit, self.targets, micro.own_grenades(self.units), self.grenade, self.frame, jumps=self.jumps
        )

    def _own_health(self) -> float:
        return self.unit.health / self.unit.health_max if self.alive else 0.0

    def _score(self) -> float:
        """Weighted own health minus enemy health, each as a fraction of full."""
        enemy = sum(e.health + e.shield for e in self.enemies.values()) / self.enemy_total
        return OWN_DAMAGE_WEIGHT * self._own_health() - enemy

    def _lives(self) -> dict[int, tuple[float, bool]]:
        """Health plus shields of every living unit, and whether it is on Stimpack."""
        units = [*self.enemies.values(), *([self.unit] if self.alive else [])]
        return {u.tag: (u.health + u.shield, BuffId.STIMPACK.value in u.buff_ids) for u in units}

    def _damaged(self, before: dict, now: dict) -> bool:
        """Whether any unit was hit. Regeneration does not count, nor does the health a Marine pays for Stimpack."""
        for tag, (life, stimmed) in before.items():
            if tag not in now:
                return True
            life_now, stimmed_now = now[tag]
            paid = STIM_HEALTH if stimmed_now and not stimmed else 0
            if life - life_now > paid:
                return True
        return False

    def _stim(self, enemy):
        """The order for an enemy Marine to use Stimpack, if it makes sense now. Charge needs no order."""
        if (
            enemy.unit_type != UnitTypeId.MARINE.value
            or BuffId.STIMPACK.value in enemy.buff_ids
            or enemy.health <= 2 * STIM_HEALTH
            or micro.distance(self.unit, enemy) > STIM_RANGE
        ):
            return None
        return raw_pb2.ActionRawUnitCommand(unit_tags=[enemy.tag], ability_id=AbilityId.EFFECT_STIM_MARINE.value)

    async def _step(self, action: int):
        # Without orders, the built-in AI walks its units home instead of fighting
        chase = [micro.command(micro.ATTACK, e, [self.unit], False, {}) for e in self.targets]
        stim = [self._stim(e) for e in self.targets if "Stimpack" in self.enemy_upgrades]
        action = self.actions[action]
        order = micro.command(action, self.unit, self.targets, self.grenade, self.observer.velocities)
        await micro.send(self.client, [order, *stim, *chase])
        await self.client.step(micro.GAME_STEP)
        await self._observe_units()
        await self._refresh()
        self.steps += 1
        lives = self._lives()
        self.quiet = 0 if self._damaged(self.lives, lives) else self.quiet + 1
        self.lives = lives

        score = self._score()
        reward = score - self.score - TIME_COST / MAX_STEPS
        self.score = score
        won = self.alive and not self.enemies
        terminated = not self.alive or not self.enemies
        if terminated:
            reward += 1.0 if won else -1.0
        elif self.quiet >= QUIET_STEPS:
            terminated = True
            reward -= AVOID_COST
        truncated = not terminated and self.steps >= MAX_STEPS
        info = {}
        if terminated or truncated:
            info = {"is_success": won, "kind": self.kind, "health": self._own_health()}
        return self.observation, float(reward), terminated, truncated, info
