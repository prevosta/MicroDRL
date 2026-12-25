"""Gymnasium environment: one Reaper in random fights and raids in headless StarCraft II."""
import asyncio
import math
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
import raids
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
HOME = 6.0  # how far from the town hall the defenders of a raid wait
MAX_CREEP_STEPS = 30  # of 100 frames
OWN_PLAYER, ENEMY_PLAYER, NEUTRAL_PLAYER = 1, 2, 0
NEUTRAL = 3  # raw_pb2.Alliance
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
        """fights: enemy groups by fight kind, or a raids.Raid.
        in_order: play the fight kinds in turn, starting over at every seed, instead of at random.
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
        self.raid = None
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
        self.hit = set()  # tags of the enemies that lost health in the last step

        await self._observe_units()
        old, was_raid = await self._clear(), self.raid

        kinds = list(self.fights)
        in_turn = self.played % len(kinds)
        self.kind = kinds[in_turn if self.in_order else self.np_random.choice(len(kinds), p=self.weights)]
        self.played += 1
        await self._set_upgrades(set(self.upgrades.get(self.kind, ())))
        if isinstance(self.fights[self.kind], raids.Raid):
            self.raid = self.fights[self.kind]
            await self._stage_raid()
        else:
            self.raid = None
            await self._stage_fight(old)
        if self.raid or was_raid:
            # Town halls and mineral fields block the way
            self.terrain.update((await self.client.get_game_info())._proto.start_raw.pathing_grid.data)
        self.observer = micro.Observer(self.unit_data, self.terrain)
        await self._refresh()
        self.score, self.lives = self._score(), self._lives()

    async def _clear(self) -> list[int]:
        """Remove what is left of the previous fight or raid. Returns the tags of the units removed."""
        old = [
            u.tag for u in self.units if u.alliance in (micro.SELF, micro.ENEMY) or self.raid and u.mineral_contents
        ]
        if old:
            await self.client.debug_kill_unit(old)
            await self.client.step(2)
        if self.raid and self.raid.hall == UnitTypeId.HATCHERY:
            # It leaves Broodlings, and creep on which the next town hall cannot stand
            await self._remove([])
            await self._remove([u.tag for u in self.units if u.alliance == micro.ENEMY])
            for _ in range(MAX_CREEP_STEPS):
                await self.client.step(100)
                if not (await self._creep()).any():
                    break
            else:
                raise RuntimeError("The creep did not go away")
            await self._observe_units()
        return old

    async def _creep(self) -> np.ndarray:
        response = await self.client.observation()
        return np.frombuffer(response.observation.observation.raw_data.map_state.creep.data, np.uint8)

    async def _stage_fight(self, old: list[int]):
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

    async def _stage_raid(self):
        raid, self.base = self.raid, raids.Base(self.np_random)
        self.workers = raids.Workers(self.np_random)
        self.arrivals = raid.arrivals(self.np_random)
        self.killed = 0
        # A critter walks around the arena and could stand where something has to be built
        await self._remove([u.tag for u in self.units if u.alliance == NEUTRAL])
        await self._build([(raid.hall, self.base.hall, ENEMY_PLAYER)])
        await self._build([(UnitTypeId.MINERALFIELD, spot, NEUTRAL_PLAYER) for spot in self.base.minerals])
        self.minerals = [u.tag for u in self.units if u.mineral_contents]
        await self._create([(raid.worker, self.base.workers, ENEMY_PLAYER)] * raids.WORKER_COUNT)
        workers = [u.tag for u in self._raid_enemies()]
        await micro.send(self.client, [self._mine(tag, i) for i, tag in enumerate(workers)])
        # Let the workers spread out before the raid starts
        await self.client.step(int(self.np_random.integers(60, 160)))
        first = [t for arrival, t in self.arrivals if arrival == 0]
        self.arrivals = [(arrival, t) for arrival, t in self.arrivals if arrival > 0]
        await self._create(
            [(UnitTypeId.REAPER, self.base.reaper, OWN_PLAYER)]
            + [(t, self.base.entrance(self.np_random), ENEMY_PLAYER) for t in first]
        )
        self.unit, self.alive = self._find(micro.SELF, {UnitTypeId.REAPER.value}, [])[0], True
        self.enemies = {e.tag: e for e in self._raid_enemies()}

    async def _create(self, units: list[tuple[UnitTypeId, tuple[float, float], int]]):
        """Create units as (type, position, player), and wait until they are there."""
        before = {u.tag for u in self.units}
        await self.client.debug_create_unit([(t, 1, Point2(spot), player) for t, spot, player in units])
        types = {t.value for t, _, _ in units}
        for _ in range(10):
            await self.client.step(2)
            await self._observe_units()
            if sum(u.unit_type in types and u.tag not in before for u in self.units) >= len(units):
                return
        raise RuntimeError(f"Units did not appear: {units}")

    async def _build(self, buildings: list[tuple[UnitTypeId, tuple[float, float], int]]):
        """Create buildings or mineral fields. The game puts them elsewhere if a unit is in the way, so check."""
        types, wanted = {t.value for t, _, _ in buildings}, {spot for _, spot, _ in buildings}
        keep = {u.tag for u in self.units if u.unit_type == self.raid.hall.value}
        for _ in range(5):
            await self._create(buildings)
            built = [u for u in self.units if u.unit_type in types]
            if {(u.pos.x, u.pos.y) for u in built} == wanted:
                return
            # Remove these and what was in the way. Twice, as a Hatchery leaves Broodlings, which would be next in the way
            for _ in range(2):
                await self._remove([u.tag for u in self.units if u.tag not in keep])
        raise RuntimeError(f"No room for {buildings}")

    async def _remove(self, tags: list[int]):
        if tags:
            await self.client.debug_kill_unit(tags)
        await self.client.step(20)
        await self._observe_units()

    def _raid_enemies(self) -> list:
        types = self.raid.unit_types()
        return [u for u in self.units if u.alliance == micro.ENEMY and u.unit_type in types]

    def _mine(self, worker: int, field: int):
        """The order for a worker to mine at one of the mineral fields."""
        return raw_pb2.ActionRawUnitCommand(
            unit_tags=[worker], ability_id=AbilityId.HARVEST_GATHER.value,
            target_unit_tag=self.minerals[field % len(self.minerals)],
        )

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
        if self.raid:
            self.killed += sum(tag in self.dead and e.unit_type in micro.WORKERS for tag, e in self.enemies.items())
            self.enemies |= {e.tag: e for e in self._raid_enemies()}
        # Only a death event counts as dead: a unit can also just be out of sight
        self.enemies = {tag: by_tag.get(tag, e) for tag, e in self.enemies.items() if tag not in self.dead}
        self.alive = self.unit.tag not in self.dead
        if self.alive:
            self.unit = by_tag.get(self.unit.tag, self.unit)
            ready, jumps = await micro.ask(self.client, [self.unit], self.terrain)
            self.grenade, self.jumps = self.unit.tag in ready, jumps[self.unit.tag]
        self.targets = sorted(self.enemies.values(), key=lambda e: micro.distance(self.unit, e))
        self.observation = self.visible * self.observer.observe(
            self.unit, self.targets, micro.own_grenades(self.units), self.grenade, self.frame, jumps=self.jumps,
            raid_time=1 - self.steps / raids.RAID_STEPS if self.raid else None,
        )

    def _own_health(self) -> float:
        return self.unit.health / self.unit.health_max if self.alive else 0.0

    def _score(self) -> float:
        """In a fight, weighted own health minus enemy health, each as a fraction of full. In a raid, the damage done."""
        if self.raid:
            hurt = sum(
                1 - (e.health + e.shield) / (e.health_max + e.shield_max)
                for e in self.enemies.values()
                if e.unit_type in micro.WORKERS
            )
            return raids.WORKER_REWARD * (self._net_value() + raids.DAMAGE_SHARE * hurt)
        enemy = sum(e.health + e.shield for e in self.enemies.values()) / self.enemy_total
        return OWN_DAMAGE_WEIGHT * self._own_health() - enemy

    def _net_value(self) -> float:
        """What a raid was worth so far, in workers."""
        return self.killed - (0 if self.alive else raids.REAPER_COST)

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

    def _enemy_orders(self) -> list:
        """The enemy's orders in a fight. Without them, the built-in AI walks its units home instead of fighting."""
        chase = [self._chase(e) for e in self.targets]
        stim = [self._stim(e) for e in self.targets if "Stimpack" in self.enemy_upgrades]
        return [*stim, *chase]

    def _chase(self, enemy):
        return micro.command(micro.ATTACK, enemy, [self.unit], False, {})

    def _raid_orders(self) -> list:
        """The enemy's orders in a raid: defenders guard the base, workers mine until some are hit."""
        orders = []
        workers = [e for e in self.targets if e.unit_type in micro.WORKERS]
        defenders = [e for e in self.targets if e.unit_type not in micro.WORKERS]
        hall_x, hall_y = self.base.hall
        attacked = math.hypot(self.unit.pos.x - hall_x, self.unit.pos.y - hall_y) <= raids.DEFENDED
        for e in defenders:
            if attacked:
                orders.append(self._chase(e))
            elif math.hypot(e.pos.x - hall_x, e.pos.y - hall_y) > HOME:
                orders.append(self._walk(e, self.base.hall))
        back, alarmed = self.workers.react(self.steps, self.unit, workers, self.hit)
        orders += [self._mine(tag, i) for i, tag in enumerate(back)]
        for e in alarmed:
            flees = self.workers.reaction == "flee"
            orders.append(self._walk(e, raids.flee_to(self.unit, e)) if flees else self._chase(e))
        return orders

    def _walk(self, unit, spot: tuple[float, float]):
        order = raw_pb2.ActionRawUnitCommand(unit_tags=[unit.tag], ability_id=AbilityId.MOVE_MOVE.value)
        order.target_world_space_pos.x, order.target_world_space_pos.y = spot
        return order

    async def _step(self, action: int):
        orders = self._raid_orders() if self.raid else self._enemy_orders()
        action = self.actions[action]
        order = micro.command(action, self.unit, self.targets, self.grenade, self.observer.velocities)
        await micro.send(self.client, [order, *orders])
        if self.raid:
            await self._send_defenders()
        await self.client.step(micro.GAME_STEP)
        await self._observe_units()
        self.steps += 1
        await self._refresh()
        lives = self._lives()
        self.hit = {
            tag for tag, (life, _) in self.lives.items() if tag != self.unit.tag and lives.get(tag, (0, 0))[0] < life
        }
        self.quiet = 0 if self._damaged(self.lives, lives) else self.quiet + 1
        self.lives = lives

        if self.raid:
            return self._raid_result()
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
            info = {"is_success": won, "kind": self.kind, "health": self._own_health(), "workers": 0}
        return self.observation, float(reward), terminated, truncated, info

    async def _send_defenders(self):
        """Create the defenders that arrive now."""
        now = [t for arrival, t in self.arrivals if arrival <= self.steps]
        self.arrivals = [(arrival, t) for arrival, t in self.arrivals if arrival > self.steps]
        if now:
            await self.client.debug_create_unit(
                [(t, 1, Point2(self.base.entrance(self.np_random)), ENEMY_PLAYER) for t in now]
            )

    def _raid_result(self) -> tuple:
        """What step returns in a raid."""
        score = self._score()
        reward, self.score = score - self.score, score
        workers_left = any(e.unit_type in micro.WORKERS for e in self.enemies.values())
        # The end of the time is a real end, as the policy sees how much is left
        terminated = not self.alive or not workers_left or self.steps >= raids.RAID_STEPS
        info = {}
        if terminated:
            info = {
                "is_success": self._net_value() > 0, "kind": self.kind, "health": self._own_health(),
                "workers": self.killed,
            }
        return self.observation, float(reward), terminated, False, info
