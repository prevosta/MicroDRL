"""Fights between two armies in headless StarCraft II, and the scripts that can command an army."""
import asyncio
import hashlib
import math
import os
import shutil
import uuid
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from loguru import logger
from s2clientprotocol import debug_pb2, raw_pb2, sc2api_pb2
from sc2 import maps
from sc2.bot_ai import BotAI
from sc2.client import Client
from sc2.data import Difficulty, Race
from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId
from sc2.paths import Paths
from sc2.player import Bot, Computer
from sc2.position import Point2
from sc2.sc2process import SC2Process

import abilities
from battlefield import Ground, Place, without_bases
from missions import Mission, defend
from upgrades import messages, numbers

logger.disable("sc2")

GAME_STEP = 4  # game frames per decision
TIME_LIMIT = 2688  # game frames in a fight: 2 minutes at the speed of ladder games
RENEW = 16  # game frames between two orders to attack-move
PATIENCE = 120  # seconds of real time before a game counts as frozen
SELF, ENEMY = 1, 4  # raw_pb2.Alliance
STRUCTURE = 8  # data_pb2.Attribute
ATTACK_MOVE = AbilityId.ATTACK_ATTACK, None  # toward the nearest enemy, but shoot at what it meets first
FRAMES_PER_SECOND = 16  # the game's unit data counts in these seconds

PLENTY = 1000  # minerals, before a fight with SCVs of ours
# Without a weapon, so the game refuses to let them attack-move. No Observers: orders to an enemy that is cloaked are refused
DETECTORS = {"Overseer"}
# They need an Armory to change form, both ways. The game offers it to nobody else
ARMORY = {"Hellion", "HellionTank"}

# Units that cannot kill anything. An army of only these has lost
SUPPORT = {"Medivac", "Observer", "Overlord", "Overseer", "WarpPrism"}

# What the buildings of a base are, by race
BASES = {
    "Terran": {"hall": "CommandCenter", "production": "Barracks", "supply": "SupplyDepot"},
    "Zerg": {"hall": "Hatchery", "production": "RoachWarren", "supply": "Spire"},
    "Protoss": {"hall": "Nexus", "production": "Gateway", "supply": "Pylon"},
}

Army = dict[str, int]  # how many of each unit type, by the game's names
Upgrades = tuple[tuple[str, ...], tuple[str, ...]]  # ours and theirs, by the names in upgrades.py
NO_UPGRADES = (), ()


class GameFrozen(Exception):
    pass


class BaseBlocked(RuntimeError):
    """The game puts a building of a base elsewhere, as something stands there that its map of the ground does not show, like rocks."""


@dataclass
class Weapon:
    reach: float  # without the radius of both units
    damage: float  # of one attack
    period: float  # game frames between attacks
    ground: bool
    air: bool


class UnitTypes:
    """What the game's data says about each unit type, by type number."""

    def __init__(self, units):
        self.name = {u.unit_id: u.name for u in units}
        self.value = {u.name: u.mineral_cost + u.vespene_cost for u in units}
        self.number = {u.name: u.unit_id for u in units if u.available}
        self.structures = {u.unit_id for u in units if STRUCTURE in u.attributes}
        self.speed = {u.unit_id: u.movement_speed for u in units}
        self.weapons = {
            u.unit_id: [
                Weapon(w.range, w.damage * w.attacks, w.speed * FRAMES_PER_SECOND, w.type in (1, 3), w.type in (2, 3))
                for w in u.weapons
            ]
            for u in units
        }

    def weapon(self, unit, target) -> Weapon | None:
        """The unit's weapon against this target."""
        usable = (w for w in self.weapons[unit.unit_type] if (w.air if target.is_flying else w.ground))
        return max(usable, key=lambda w: w.reach, default=None)

    def army_value(self, army: Army) -> int:
        """Minerals and gas."""
        return sum(self.value[name] * count for name, count in army.items())


def life(unit) -> float:
    return unit.health + unit.shield


def _gaps(ours: list, theirs: list) -> np.ndarray:
    """The distances between the units of both sides."""
    a, b = (np.array([(u.pos.x, u.pos.y) for u in side]) for side in (ours, theirs))
    return np.hypot(*(a[:, None] - b[None]).transpose(2, 0, 1))


def _order(unit, ability: AbilityId, target):
    """target: a position, or the tag of a unit."""
    order = raw_pb2.ActionRawUnitCommand(unit_tags=[unit.tag], ability_id=ability.value)
    if isinstance(target, int):
        order.target_unit_tag = target
    else:
        order.target_world_space_pos.x, order.target_world_space_pos.y = target.x, target.y
    return order


class AttackMove:
    """All units attack-move, and detectors stay above them. This is the reference for every policy."""

    def __init__(self, types: UnitTypes):
        self.types = types
        self.reset()

    def reset(self):
        """Forget the last fight."""
        self.decisions = 0
        self.last = {}  # what each unit was told, by tag

    def __call__(self, ours: list, theirs: list) -> list:
        """The orders for `ours`. An order that a unit already has is not repeated, as that can disturb its attack."""
        renew = self.decisions % (RENEW // GAME_STEP) == 0
        self.decisions += 1
        gaps = _gaps(ours, theirs)
        choices = self._choose(ours, theirs, gaps)
        orders = []
        detectors = {i for i, unit in enumerate(ours) if self.types.name[unit.unit_type] in DETECTORS}
        army = [unit.pos for i, unit in enumerate(ours) if i not in detectors]
        for i, unit in enumerate(ours):
            if i in detectors:
                if army and renew:
                    middle = Point2((sum(p.x for p in army) / len(army), sum(p.y for p in army) / len(army)))
                    orders.append(_order(unit, AbilityId.MOVE_MOVE, middle))
                continue
            choice = choices.get(i, ATTACK_MOVE)
            if choice != self.last.get(unit.tag) or renew and choice == ATTACK_MOVE:
                target = theirs[gaps[i].argmin()].pos if choice == ATTACK_MOVE else choice[1]
                orders.append(_order(unit, choice[0], target))
            self.last[unit.tag] = choice
        return orders

    def _choose(self, ours: list, theirs: list, gaps: np.ndarray) -> dict:
        """The ability and target of the units that do not attack-move, by their index."""
        return {}


class FocusFire(AttackMove):
    """Every ranged unit shoots the weakest enemy in range, and steps back from melee enemies between shots.
    Everything else is attack-moving.

    The game hides the cooldown of units that a client controls for the enemy, so this counts the time since a shot."""

    MELEE = 1.0  # weapons with a shorter range gain nothing from choosing, and are stepped back from
    NEAR = 1.5  # how far beyond its reach a melee enemy is near
    SHOT = 2  # decisions that a shot takes, with turning
    STEP = 3.0

    def reset(self):
        super().reset()
        self.shots = {}  # the decision at which each unit began its last shot, by tag

    def _choose(self, ours: list, theirs: list, gaps: np.ndarray) -> dict:
        choices = {}
        for i, unit in enumerate(ours):
            weapons = [self.types.weapon(unit, e) for e in theirs]
            in_reach = [
                k for k, w in enumerate(weapons)
                if w and w.reach > self.MELEE and gaps[i, k] <= w.reach + unit.radius + theirs[k].radius
            ]
            if not in_reach:
                continue
            now, since = self.decisions, self.decisions - self.shots.get(unit.tag, -math.inf)
            if self.SHOT <= since < weapons[in_reach[0]].period / GAME_STEP:
                back = self._step_back(unit, theirs, gaps[i])
                if back:
                    choices[i] = back
                    continue
            elif since >= self.SHOT:
                self.shots[unit.tag] = now
            weakest = min(in_reach, key=lambda k: life(theirs[k]))
            choices[i] = AbilityId.ATTACK_ATTACK, theirs[weakest].tag
        return choices

    def _step_back(self, unit, theirs: list, gaps: np.ndarray):
        """Walking away from melee enemies that are near, None if there are none."""
        x = y = 0.0
        for e, gap in zip(theirs, gaps):
            weapon = self.types.weapon(e, unit)
            if weapon and weapon.reach <= self.MELEE and gap <= weapon.reach + e.radius + unit.radius + self.NEAR:
                x += (unit.pos.x - e.pos.x) / max(gap, 0.1) ** 2
                y += (unit.pos.y - e.pos.y) / max(gap, 0.1) ** 2
        length = math.hypot(x, y)
        if not length:
            return None
        spot = Point2((unit.pos.x + x / length * self.STEP, unit.pos.y + y / length * self.STEP))
        return AbilityId.MOVE_MOVE, spot


class AttackMoveStim(AttackMove):
    """Attack-moves, and uses Stimpack at the same moments as the rule kiting-stim. Only for armies that have it."""

    REACH = 1.0  # how far beyond its range an enemy may be

    def __call__(self, ours: list, theirs: list) -> list:
        return self._stims(ours, theirs) + super().__call__(ours, theirs)  # using it does not disturb other orders

    def _stims(self, ours: list, theirs: list) -> list:
        orders = []
        for unit, gaps in zip(ours, _gaps(ours, theirs)):
            stim = next((a for a in abilities.of(unit.unit_type) if a.speeds_up), None)
            if stim is None or stim.buff in unit.buff_ids or life(unit) <= 2 * stim.health:
                continue
            weapons = [self.types.weapon(unit, e) for e in theirs]
            if any(w and gap <= w.reach + unit.radius + e.radius + self.REACH for w, gap, e in zip(weapons, gaps, theirs)):
                orders.append(raw_pb2.ActionRawUnitCommand(unit_tags=[unit.tag], ability_id=stim.order))
        return orders


class Wait(AttackMove):
    """Stands where it is until an enemy comes near or somebody is hurt, then attack-moves. All other scripts come to us, so
    against them it does not show if a policy never looks for an enemy that it cannot see."""

    NEAR = 10.0  # about what most units see

    def reset(self):
        super().reset()
        self.awake, self.life = False, {}

    def __call__(self, ours: list, theirs: list) -> list:
        hurt = any(life(u) < self.life.get(u.tag, 0) for u in ours)
        self.life = {u.tag: life(u) for u in ours}
        self.awake = self.awake or hurt or _gaps(ours, theirs).min() < self.NEAR
        return super().__call__(ours, theirs) if self.awake else []


SCRIPTS = {"attack-move": AttackMove, "focus-fire": FocusFire, "attack-move-stim": AttackMoveStim, "wait": Wait}


def spots(army: Army, middle: tuple[float, float], rng: np.random.Generator) -> list[tuple[str, Point2]]:
    """Where each unit of an army starts: at random in a circle that grows with the army, but stays on free ground."""
    names = [name for name, count in army.items() for _ in range(count)]
    size = min(0.6 * math.sqrt(len(names)), 3.5)
    angles, distances = rng.uniform(0, 2 * math.pi, len(names)), size * np.sqrt(rng.random(len(names)))
    return [
        (name, Point2((middle[0] + d * math.cos(a), middle[1] + d * math.sin(a))))
        for name, a, d in zip(names, angles, distances)
    ]


class Game:
    """One StarCraft II program. Plays fights one after the other on one map until `start` is called again."""

    inside = frozenset()  # tags of our units in a Medivac
    told: Mission | None = None  # what our units are told in this fight. None: to attack the enemy, wherever he is
    limit = TIME_LIMIT  # game frames that this fight may last
    hidden_map = False
    second = None
    tells_units = True  # as a second player: its `units`, and in `dead` the tags of those that died since we last looked

    def __init__(self):
        self.loop = asyncio.new_event_loop()
        self.process = self.second = None

    def run(self, work):
        if self.second:
            work = self.second.watch(work)
        try:
            return self.loop.run_until_complete(asyncio.wait_for(work, PATIENCE))
        except asyncio.TimeoutError as error:
            raise GameFrozen(f"No answer for {PATIENCE} seconds") from error

    def start(
        self, map_file: Path, enemy_race: str = "Terran", ai: str | None = None, seed: int = 0, second=None,
        hidden_map: bool = False,
    ):
        """ai: the difficulty of a computer player that commands the enemies. None if we command them.
        second: a player with a StarCraft II of its own that commands them instead, always as good as the first. It has

        start(): start its StarCraft II
        ports(): a Portconfig, the same for both
        join(race): join the game that we have just created
        leave(): leave the game, as another one comes
        watch(work): the result of `work`, or an error as soon as this player has stopped
        begin(game): a new fight is staged. `game.theirs` are its units
        act(): send its orders. It decides from the frame of its last step, as we do
        step(frames): step and observe. The game goes on only when both players step
        close()

        all async except `ports`. A program that steps by itself does nothing in `act` and `step`.
        hidden_map: each player gets only what its units see, as in a ladder game: Tanks and locks reach no farther. It
        takes a second player that `tells_units`. `theirs` still has all enemies, for the results, so only a
        ModelPolicy with fog plays fairly: scripts are given everything."""
        if ai and second:
            raise ValueError("Either a computer player or a second player commands the enemies")
        if hidden_map and not getattr(second, "tells_units", False):
            raise ValueError("With a hidden map only a second player that tells its units can say where the enemies are")
        self.hidden_map = hidden_map
        if second:
            second.hidden_map = hidden_map
        self.run(self._start(map_file, enemy_race, ai, seed, second))

    def places(self, each: int) -> list[Place]:
        """Places on the empty map, and after them those with a base."""
        return self.ground.places(each) + self.ground.bases(self.resources, each)

    def close(self):
        if self.second:
            self.loop.run_until_complete(self.second.close())
            self.second = None
        if self.process:
            self.loop.run_until_complete(self.process.__aexit__(None, None, None))
            self.process = None
        self.loop.close()

    async def _start(self, map_file: Path, enemy_race: str, ai: str | None, seed: int, second):
        await self._join(map_file, enemy_race, ai, seed, second)
        await self._read()

    async def _join(self, map_file: Path, enemy_race: str, ai: str | None, seed: int, second):
        """Create a game on this map without its bases, and join it."""
        name = f"{map_file.stem}_{'ai' if ai else 'empty'}"
        self.map = Paths.MAPS / f"{name}.SC2Map"
        # Games next to each other install the same map, so swap it in whole
        temporary = self.map.with_suffix(f".{os.getpid()}")
        temporary.write_bytes(without_bases(map_file, ai=bool(ai)))
        temporary.replace(self.map)
        if self.process is None:
            self.process = SC2Process()
            self.controller = await self.process.__aenter__()
            self.client = Client(self.controller._ws)
        elif self.client.in_game:
            if self.second:
                await self.second.leave()
            await self.client.leave()
        if second is not self.second:
            if self.second:
                await self.second.close()
            self.second = second
            if second:
                await second.start()
        enemy = Bot(Race[enemy_race], BotAI()) if second else Computer(Race[enemy_race], Difficulty[ai or "VeryEasy"])
        players = [Bot(Race.Terran, BotAI()), enemy]
        result = await self.controller.create_game(maps.get(name), players, realtime=False, random_seed=seed)
        if result.create_game.HasField("error"):
            raise RuntimeError(f"create_game failed: {result.create_game}")
        if second:  # each waits for the other
            await asyncio.gather(
                self.client.join_game(race=Race.Terran, portconfig=second.ports()), second.join(enemy_race))
        else:
            await self.client.join_game(race=Race.Terran)
        await self.client.debug_show_map()
        self.ai, self.upgrades = ai, NO_UPGRADES
        if not ai and not second:
            await self.client.debug_control_enemy()

    async def _read(self):
        """What stays the same for the whole game."""
        data = await self.client._execute(data=sc2api_pb2.RequestData(unit_type_id=True))
        self.unit_data = data.data.units
        self.types = UnitTypes(self.unit_data)
        await self._advance(2)
        await self._observe()  # the pathing grid is only complete after an observation
        names = ((self.types.name[u.unit_type], u.pos) for u in self.units)
        self.resources = [
            ("geyser" if "Geyser" in name else "mineral", pos.x, pos.y)
            for name, pos in names if "Geyser" in name or "MineralField" in name
        ]
        self.start_raw = (await self.client.get_game_info())._proto.start_raw
        self.ground = Ground.of_game(self.start_raw)
        self.halls = None
        if self.hidden_map:
            await self.client.debug_show_map()  # hides it again. What we have read so far does not change
            await self._advance(4)
            await self._observe()

    def _sides(self) -> tuple[list, list]:
        """All units and buildings of ours and of the enemy. With a hidden map each side tells its own."""
        if self.hidden_map and self.second:
            return tuple([u for u in player.units if u.alliance == SELF] for player in (self, self.second))
        return tuple([u for u in self.units if u.alliance == side] for side in (SELF, ENEMY))

    async def _advance(self, frames: int):
        """Let the game go on. With a second player it waits until both have asked."""
        if self.second:
            await asyncio.gather(self.client.step(frames), self.second.step(frames))
        else:
            await self.client.step(frames)

    async def _observe(self):
        response = await self.client.observation()
        if self.client._game_result:
            raise RuntimeError(f"The game ended unexpectedly: {self.client._game_result}")
        self.observation = response.observation.observation
        raw = self.observation.raw_data
        self.units, self.dead = raw.units, set(raw.event.dead_units)
        self.frame = self.observation.game_loop

    def stage(
        self, ours: Army, theirs: Army, place: Place, side: int, seed: int, enemy_race: str = "Terran",
        upgrades: Upgrades = NO_UPGRADES, defends: bool = False, limit: int = TIME_LIMIT,
    ):
        """Clear the map and set up a fight. side: 1 or 2, the end of the place where our army starts. If the place has
        a base, it belongs to the army at its first end. enemy_race: decides what an enemy base looks like.
        upgrades, defends, limit: only for this fight. defends: our units are told to hold the place where they start,
        and the result says if they did. Scripts do not listen to that. limit: game frames until the time is up."""
        self.told, self.limit = defend(place.ends[side - 1]) if defends else None, limit
        if self.second:
            self.second.limit = limit
        self.run(self._stage(ours, theirs, place, side, seed, enemy_race, upgrades))

    async def _stage(
        self, ours: Army, theirs: Army, place: Place, side: int, seed: int, enemy_race: str, upgrades: Upgrades,
    ):
        await self._clear()
        if upgrades != self.upgrades:
            await self._upgrade(upgrades)
        if place.buildings:
            await self._build(place, *((1, "Terran") if side == 1 else (2, enemy_race)))
        ends = place.ends if side == 1 else place.ends[::-1]
        # The numbers belong to the end of the place, so that a mirrored fight with swapped sides is the exact opposite
        rngs = [np.random.default_rng((seed, end)) for end in ((0, 1) if side == 1 else (1, 0))]
        await self.client.debug_create_unit([
            (UnitTypeId(self.types.number[name]), 1, spot, player)
            for player, army, end, rng in zip((1, 2), (ours, theirs), ends, rngs)
            for name, spot in spots(army, end, rng)
        ])
        if ARMORY & set(ours):
            await self.client.debug_create_unit([(UnitTypeId.ARMORY, 1, self._far_from(place), 1)])
        if "SCV" in ours and self.observation.player_common.minerals < PLENTY:  # repairs cost
            await self.client._execute(debug=sc2api_pb2.RequestDebug(
                debug=[debug_pb2.DebugCommand(game_state=debug_pb2.all_resources)]))
        for _ in range(10):
            await self._advance(2)
            await self._observe()
            self.ours, self.theirs = (
                {u.tag: u for u in side if u.unit_type not in self.types.structures} for side in self._sides()
            )
            if self.armies() == (ours, theirs):
                break
        else:
            raise RuntimeError(f"The armies did not appear: {self.armies()}")
        self.start_frame, self.inside = self.frame, set()
        if self.second:
            await self.second.begin(self)

    async def _clear(self):
        """Remove all units and buildings of both sides."""
        await self._observe()
        while old := sum(self._sides(), []):
            await self.client.debug_kill_unit([u.tag for u in old])
            # Zerg buildings leave Broodlings behind, a moment later
            await self._advance(30 if any(u.unit_type in self.types.structures for u in old) else 4)
            await self._observe()

    def _far_from(self, place: Place) -> Point2:
        """Where a building of ours does not get into the fight: the spot for a town hall that is farthest from it."""
        if self.halls is None:
            self.halls = self.ground.halls(self.resources)
        return Point2(max(self.halls, key=lambda hall: min(math.dist(hall, end) for end in place.ends)))

    async def _upgrade(self, upgrades: Upgrades):
        """Take back the upgrades of the last fight and give those of the next.

        The game never tells about the enemy's. Ours are set last, so when we see them, the enemy got his too."""
        for wanted, level in ((self.upgrades, 0), (upgrades, 1)):
            for player in (2, 1):
                for text in messages(player, wanted[player - 1], level):
                    await self.client.chat_send(text, False)
            await self._advance(4)
            await self._observe()
            expected, known = numbers(wanted[0]) if level else set(), set(self.observation.raw_data.player.upgrade_ids)
            if known != expected:
                raise RuntimeError(f"We should have the upgrades {sorted(expected)}, but have {sorted(known)}")
        self.upgrades = upgrades

    async def _build(self, place: Place, player: int, race: str):
        """Set up the base of a place."""
        await self.client.debug_create_unit([
            (UnitTypeId(self.types.number[BASES[race][role]]), 1, Point2(spot), player)
            for role, spot in place.buildings
        ])
        await self._advance(4)
        await self._observe()
        wanted = {(BASES[race][role], *spot) for role, spot in place.buildings}
        built = {(self.types.name[u.unit_type], u.pos.x, u.pos.y) for u in sum(self._sides(), [])}
        if built != wanted:
            raise BaseBlocked(f"The base of {place.name} is not as planned: {sorted(built ^ wanted)}")

    def armies(self) -> tuple[Army, Army]:
        """What is alive on both sides."""
        return tuple(dict(Counter(self.types.name[u.unit_type] for u in s.values())) for s in (self.ours, self.theirs))

    @property
    def frames(self) -> int:
        """How long the fight has lasted."""
        return self.frame - self.start_frame

    @property
    def time_left(self) -> float:
        """As policies know it: 1 is as long as a usual fight."""
        return self.limit / TIME_LIMIT - self.frames / TIME_LIMIT

    def step(self, orders: list):
        self.run(self._step(orders))

    async def _step(self, orders: list):
        if orders:
            actions = [sc2api_pb2.Action(action_raw=raw_pb2.ActionRaw(unit_command=o)) for o in orders]
            await self.client._execute(action=sc2api_pb2.RequestAction(actions=actions))
        if self.second:
            await self.second.act()
        await self._advance(GAME_STEP)
        await self._look()

    async def _look(self):
        """What the fight is like now."""
        await self._observe()
        now, dead = {u.tag: u for u in self.units}, self.dead
        if self.hidden_map and self.second:
            now, dead = now | {u.tag: u for u in self._sides()[1]}, dead | self.second.dead
        # Only a death event counts as dead: a unit can also just be out of sight
        self.ours, self.theirs = (
            {tag: now.get(tag, u) for tag, u in side.items() if tag not in dead}
            for side in (self.ours, self.theirs)
        )
        self._look_inside()

    def _look_inside(self):
        """Units of ours in a Medivac are not in the game's list. They live, with the health they have there."""
        self.inside = set()
        for carrier in list(self.ours.values()):
            for p in carrier.passengers:
                if p.tag in self.ours:
                    self.inside.add(p.tag)
                    unit = raw_pb2.Unit()
                    unit.CopyFrom(self.ours[p.tag])
                    unit.health, unit.shield, unit.energy = p.health, p.shield, p.energy
                    unit.pos.CopyFrom(carrier.pos)
                    del unit.orders[:]
                    self.ours[p.tag] = unit

    @property
    def outside(self) -> dict:
        """Our living units that can see, act and be shot at, by tag."""
        return {tag: u for tag, u in self.ours.items() if tag not in self.inside}

    def fight(self, policy, enemy=None) -> dict:
        """Play the staged fight to its end. policy, enemy: scripts. No enemy if the computer commands it."""
        for script in (policy, enemy):
            if script:
                script.reset()
        while not self.over:
            ours, theirs = list(self.outside.values()), list(self.theirs.values())
            self.step(policy(ours, theirs) + (enemy(theirs, ours) if enemy else []))
        return self.result()

    @property
    def over(self) -> bool:
        return not (self._can_fight(self.ours) and self._can_fight(self.theirs) and self.frames < self.limit)

    def result(self) -> dict:
        """How a fight that is over went."""
        ours, theirs = self._can_fight(self.ours), self._can_fight(self.theirs)
        ours_left, theirs_left = self.armies()
        return {
            "ours_left": ours_left, "theirs_left": theirs_left, "won": ours and not theirs,
            "end": "time" if ours and theirs else "kills", "frames": self.frames,
        } | ({"held": ours and not self._can_fight(self._in_area(self.theirs))} if self.told and self.told.kind == "defend" else {})

    def _in_area(self, side: dict) -> dict:
        """Those units that are at the place that we defend."""
        x, y = self.told.place
        return {tag: u for tag, u in side.items() if math.hypot(u.pos.x - x, u.pos.y - y) <= self.told.radius}

    def _can_fight(self, side: dict) -> bool:
        return any(self.types.name[u.unit_type] not in SUPPORT for u in side.values())

    def save_replay(self, path: Path, maps: Path | None = None):
        """Save every fight since `start`. It opens only with the very map that was played, so that is kept too.

        maps: where one copy of each map is kept for all replays. A small file next to the replay then says which. Without
        it the map is copied next to the replay."""
        self.run(self.client.save_replay(str(path)))
        if maps is None:
            shutil.copy(self.map, path.parent)
            return
        content = self.map.read_bytes()
        version = hashlib.sha256(content).hexdigest()[:12]
        kept = maps / version / self.map.name
        if not kept.is_file():
            kept.parent.mkdir(parents=True, exist_ok=True)
            temporary = kept.with_suffix(f".{uuid.uuid4().hex}")  # games in several containers may keep the same map
            temporary.write_bytes(content)
            temporary.replace(kept)
        path.with_suffix(".map.txt").write_text(version)
