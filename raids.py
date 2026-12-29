"""Raids: our units against the workers and the defenders of a base, judged by the net value. This is the scene, the script that
commands the enemies, and the score. raid_test.py plays them, and .scratch/army-fights/raids.md is the plan."""
import math
from collections import Counter
from dataclasses import dataclass

import numpy as np
from s2clientprotocol import common_pb2, query_pb2, raw_pb2, sc2api_pb2
from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId
from sc2.position import Point2

import battle
from army_test import WORKERS, trade_value
from battlefield import RAMP, Place
from missions import Mission, TurnBack
from raid_test import BASES, STATIC, Raid
from second import VISIBLE, ModelPlayer

SECOND = 22.4  # game frames, at the speed of ladder games
N_WORKERS = 16
LIMIT = 60  # seconds that a raid may last
HELP = 20  # seconds after the enemy first saw a raider, when the second group of defenders comes
ALARM = 8.0  # cells. With a raider nearer than this to a worker, all workers run
CALM = 5  # seconds without a raider that near, to them or to the mineral line, after which they come back
THERE = 8.0  # cells from the middle of the mineral line in which a raider has been there. It is also the area of the mission
OUTSIDE = 20.0  # cells from it, from where on a raider is outside
SAFE = 5  # seconds for which all have to be outside with no enemy seeing any of them, before they have got out
REFUGE = 8.0  # cells from the middle of the town hall to where they run
ARRIVED = 3.0  # cells from there, of the middle of all workers, from which on they choose again
HOME = 3.0  # cells around where the raiders started, to where they go back when they are called
SETTLE = 3  # seconds for which the workers mine before the raiders are there

NEAR, FAR = (22.0, 32.0), (36.0, 50.0)  # the way of the raiders to the mineral line. All start farther than OUTSIDE
JUMP = 8.0  # cells that a jump over a cliff has to save, for a start to count as one that needs it
RACES = {  # worker, and the order to mine
    "Terran": ("SCV", "HARVEST_GATHER_SCV"), "Protoss": ("Probe", "HARVEST_GATHER_PROBE"), "Zerg": ("Drone", "HARVEST_GATHER_DRONE")}
MARINES_INSIDE = 4  # of a Bunker
HARVEST = {a.value for a in AbilityId if "HARVEST" in a.name}  # to mine, and to bring it home


@dataclass(frozen=True)
class Start:
    """Where raiders start. walk, jump: the way to the mineral line on foot, and for units that jump cliffs."""

    spot: tuple[float, float]
    walk: float
    jump: float

    @property
    def jumps(self) -> bool:
        return self.walk - self.jump >= JUMP


@dataclass(frozen=True)
class Base:
    place: Place
    line: tuple[float, float]  # the middle of the mineral line, between the town hall and the minerals
    refuges: tuple[tuple[float, float], ...]  # spots around the town hall to which the workers can run
    starts: tuple[Start, ...]

    def choose(self, far: bool, jumps: bool, rng) -> Start | None:
        """One of the starts, for raiders whose way needs a jump or does not."""
        low, high = FAR if far else NEAR
        fitting = [s for s in self.starts if s.jumps == jumps and low <= (s.jump if jumps else s.walk) <= high]
        return fitting[rng.integers(len(fitting))] if fitting else None

    @property
    def far_jumps(self) -> tuple[bool, ...]:
        """Whether the far start can be the one that needs a jump while the near one does not, and the other way around: of (True,
        False) those that this base allows."""
        any_start = np.random.default_rng(0)
        return tuple(far for far in (True, False) if self.choose(far, True, any_start) and self.choose(not far, False, any_start))


def mineral_line(hall, minerals: list) -> np.ndarray:
    """Its middle. minerals: the positions of the fields of this base."""
    return np.array(hall) + 0.6 * (np.mean(minerals, axis=0) - hall)


def refuges_around(hall, ground) -> list[tuple[float, float]]:
    """Of 8 spots around a town hall those on which units can stand, on its level."""
    spots = [(hall[0] + REFUGE * math.cos(a), hall[1] + REFUGE * math.sin(a)) for a in np.arange(8) * math.pi / 4]
    rows, columns = ground.room.shape
    cells = [(int(y), int(x)) for x, y in spots]
    high = ground.height[int(hall[1]), int(hall[0])]
    return [spot for spot, (y, x) in zip(spots, cells) if 0 <= y < rows and 0 <= x < columns and ground.room[y, x] >= 1
            and abs(ground.height[y, x] - high) < RAMP]


class Defence(ModelPlayer):
    """Commands the workers and the defenders, and knows only what its own units see.

    Workers mine. When a raider comes near one of them, all run to the spot around the town hall that is farthest from the raiders that
    are seen, choose again when they are there, and go back to mining when it is calm.
    Defenders attack-move to the nearest raider that any of them sees, and otherwise go back to where they stood."""

    def __init__(self, runs: bool = True):
        """runs: False lets the workers go on mining."""
        super().__init__(None)
        self.runs = runs

    async def begin(self, game: "RaidGame"):
        if self.frame != game.frame:
            raise RuntimeError(f"The second player is at frame {self.frame}, and we are at {game.frame}")
        self.types, self.base = game.types, game.base
        self.start_frame, self.inside = self.frame, set()
        self.theirs = {}  # nobody tells it that a raid comes
        self.near = None  # the frame at which a raider was last near
        self.seen = None  # the frame at which any of its units or buildings first saw a raider
        self.refuge = None  # where the workers run now
        self.idle = 0.0  # seconds that living workers did not mine, added over all of them
        self.ours, self.posts, self.decisions = {}, {}, 0
        self.join_in(game.theirs)

    def join_in(self, units: dict):
        """These units are its own from now on. units: by tag."""
        self.ours |= units
        self.posts |= {tag: (u.pos.x, u.pos.y) for tag, u in units.items() if tag not in self.posts}

    @property
    def running(self) -> bool:
        return self.near is not None and self.frame - self.near < CALM * SECOND

    async def act(self):
        orders = self.decide([u for u in self.units if u.alliance == battle.ENEMY and u.display_type == 1])
        if orders:
            actions = [sc2api_pb2.Action(action_raw=raw_pb2.ActionRaw(unit_command=order)) for order in orders]
            await self.client._execute(action=sc2api_pb2.RequestAction(actions=actions))

    def decide(self, raiders: list) -> list:
        """The orders for what it saw at this frame. raiders: those that it sees."""
        renew = self.decisions % (battle.RENEW // battle.GAME_STEP) == 0
        self.decisions += 1
        kinds = {tag: self.types.name[u.unit_type] for tag, u in self.ours.items()}
        workers = [u for tag, u in self.ours.items() if kinds[tag] in WORKERS]
        outside = {u.tag for u in self.units}  # and not in a Bunker
        fighters = [u for tag, u in self.ours.items() if kinds[tag] not in WORKERS and tag in outside]
        at = lambda u: (u.pos.x, u.pos.y)
        if raiders and self.seen is None:
            self.seen = self.frame
        if any(math.dist(at(r), spot) < ALARM for r in raiders for spot in (self.base.line, *map(at, workers))):
            self.near = self.frame
        orders, running = [], self.runs and self.running
        if running:
            self._choose_refuge([at(u) for u in workers], [at(r) for r in raiders])
        else:
            self.refuge = None
        for number, u in enumerate(sorted(workers, key=lambda u: u.tag)):
            mines = any(o.ability_id in HARVEST for o in u.orders)
            self.idle += (not mines) * battle.GAME_STEP / SECOND
            if running and self.refuge and (mines or renew):
                orders.append(battle._order(u, AbilityId.MOVE_MOVE, Point2(self.refuge)))
            elif not running and not mines and self.fields:
                gather = AbilityId[RACES[self.race][1]]
                orders.append(battle._order(u, gather, self.fields[number % len(self.fields)]))
        for u in fighters if renew else ():
            post = self.posts[u.tag]
            if raiders:
                nearest = min(raiders, key=lambda r: math.dist(at(r), at(u)))
                orders.append(battle._order(u, AbilityId.ATTACK_ATTACK, Point2(at(nearest))))
            elif math.dist(at(u), post) > 2:
                orders.append(battle._order(u, AbilityId.ATTACK_ATTACK, Point2(post)))
        return orders

    def _choose_refuge(self, workers: list, raiders: list):
        """The spot farthest from the nearest raider. Not at every moment, or they would turn around again and again."""
        if not (workers and raiders and self.base.refuges):
            return
        middle = np.mean(workers, axis=0)
        if self.refuge is None or math.dist(middle, self.refuge) < ARRIVED:
            self.refuge = max(self.base.refuges, key=lambda spot: min(math.dist(spot, r) for r in raiders))

    @property
    def fields(self) -> list[int]:
        """The tags of the minerals of its base, as it sees them now."""
        hall = self.base.place.buildings[0][1]
        return [u.tag for u in self.units if "MineralField" in self.types.name[u.unit_type]
                and math.dist((u.pos.x, u.pos.y), hall) < 11]


class Course:
    """What happens during a raid, to say afterwards why it went as it did. It looks after every step."""

    KINDS = "worker", "defender", "building"

    def __init__(self, types: battle.UnitTypes):
        self.types = types
        self.shots, self.choices = Counter(), Counter()  # by what they were fired at: all, and those with a choice
        self.best, self.best_at = 0.0, 0  # the highest net value so far, if the raid had ended then with all living units saved
        self.near = 0.0  # seconds that our units were at the mineral line, added over all of them
        self.before = {}  # what we saw at the last look, by tag
        self.frame = None

    def look(self, units: list, dead: set, frame: int, net_value: float, distances: list[float]):
        """units: all that we see now. dead: tags of those that died since the last look. frame: since the start of the raid.
        distances: of our living units to the middle of the mineral line."""
        seen = {u.tag: u for u in units if u.alliance == battle.SELF or u.alliance == battle.ENEMY and u.display_type == 1}
        for tag, now in seen.items():
            was = self.before.get(tag)
            # Its weapon has begun to reload since the last look
            if was is not None and now.alliance == battle.SELF and now.weapon_cooldown > was.weapon_cooldown:
                self._shot(was, now, dead)
        if net_value > self.best:
            self.best, self.best_at = net_value, frame
        if self.frame is not None:
            self.near += sum(d <= THERE for d in distances) * (frame - self.frame) / SECOND
        self.before, self.frame = seen, frame

    def _shot(self, was, now, dead: set):
        """Who was hit: whom it aimed at before if he died of it, as then it aims at the next one already."""
        tag = was.engaged_target_tag if was.engaged_target_tag in dead else now.engaged_target_tag or was.engaged_target_tag
        target = self.before.get(tag)
        kind = self.kind(target) if target is not None else None
        self.shots[kind or "unknown"] += 1
        around = {self.kind(e) for e in self.before.values() if e.alliance == battle.ENEMY and self._in_range(was, e)}
        if "worker" in around and around & {"defender", "building"}:
            self.choices[kind or "unknown"] += 1

    def kind(self, unit) -> str | None:
        """None for what is none of the three, like a Larva."""
        if self.types.name[unit.unit_type] in WORKERS:
            return "worker"
        if unit.unit_type in self.types.structures:
            return "building"
        return "defender" if self.types.weapons[unit.unit_type] else None

    def _in_range(self, unit, enemy) -> bool:
        weapon = self.types.weapon(unit, enemy)
        gap = math.dist((unit.pos.x, unit.pos.y), (enemy.pos.x, enemy.pos.y)) - unit.radius - enemy.radius
        return weapon is not None and gap <= weapon.reach

    def result(self) -> dict:
        return {"shots": dict(self.shots), "shots_with_choice": dict(self.choices), "best_net_value": self.best,
                "best_at": self.best_at, "unit_seconds_near": round(self.near, 1)}


class RaidGame(battle.Game):
    """Plays raids. `start` takes a Defence as the second player, with a hidden map."""

    raid = base = None
    died = frozenset()  # tags of all that died in this step
    helped = None  # game frames into the raid at which the help came
    met = False  # whether one of ours ever came near a worker, as near as makes them run
    turn_back = TurnBack()  # when our units are called back. Set it before a raid
    called = None  # how it was when they were
    hunted = 0  # the last game frame of the raid at which one was inside, or outside with an enemy seeing it
    died_outside = 0
    buildings, broken, been_there = {}, {}, False  # buildings of the base by tag, and those that we destroyed

    async def _read(self):
        """With two players the game lists its minerals in another order each time, and which bases are chosen depends on it."""
        await super()._read()
        self.resources.sort()

    def bases(self, count: int | None = BASES) -> list[Base]:
        """The bases of this map to raid, with the starts around each: those first that have a start with a jump. The test plays the
        first ones, and lessons only the others. count: None for all."""
        everywhere = [self.run(self._base(p)) for p in self.ground.bases(self.resources, len(self.resources))]
        return sorted(everywhere, key=lambda base: not base.far_jumps)[:count]

    async def _base(self, place: Place) -> Base:
        hall = place.buildings[0][1]
        minerals = [r[1:] for r in self.resources if r[0] == "mineral" and math.dist(r[1:], hall) < 11]
        line = mineral_line(hall, minerals)
        return Base(place, tuple(line), tuple(refuges_around(hall, self.ground)), tuple(await self._starts(line)))

    async def _starts(self, line) -> list[Start]:
        """Spots with room around a mineral line, and the ways from there. The game's own path finder knows who jumps where."""
        await self._clear()
        kinds = UnitTypeId.MARINE, UnitTypeId.REAPER
        await self.client.debug_create_unit([(kind, 1, Point2(line), 1) for kind in kinds])
        await self._advance(4)
        await self._observe()
        askers = [next(u.tag for u in self.units if u.unit_type == kind.value and u.alliance == battle.SELF) for kind in kinds]
        spots = [line + d * np.array([math.cos(a), math.sin(a)]) for d in np.arange(OUTSIDE + 2, FAR[1], 3)
                 for a in np.arange(48) * math.pi / 24]
        room = self.ground.room
        spots = [s for s in spots if 0 <= s[0] < room.shape[1] and 0 <= s[1] < room.shape[0] and room[int(s[1]), int(s[0])] >= 3]
        ways = []
        for tag in askers:  # a jump goes down as well as up, so the way back is as long
            asked = [query_pb2.RequestQueryPathing(unit_tag=tag, end_pos=common_pb2.Point2D(x=s[0], y=s[1])) for s in spots]
            answer = await self.client._execute(query=query_pb2.RequestQuery(pathing=asked))
            ways.append([a.distance for a in answer.query.pathing])
        await self._clear()
        return [Start((float(s[0]), float(s[1])), walk, jump) for s, walk, jump in zip(spots, *ways) if walk > 0 and jump > 0]

    def stage_raid(self, raid: Raid, base: Base, start: Start, seed: int, mission: str = "raid"):
        """Clear the map and set up a raid. mission: "raid", or "attack" for models that never saw the other. Both name the middle of
        the mineral line, as a player knows where bases are."""
        self.raid, self.base = raid, base
        self.told, self.limit = Mission(mission, base.line, THERE), int(LIMIT * SECOND)
        self.home, self.called, self.known, self.first_enemy = Mission("retreat", start.spot, HOME), None, {}, None
        self.hunted = self.died_outside = 0
        self.second.limit, self.second.race = self.limit, raid.race
        self.run(self._stage_raid(raid, base, start, seed))

    async def _stage_raid(self, raid: Raid, base: Base, start: Start, seed: int):
        rng = np.random.default_rng(seed)
        self.second.base = base
        self.ours, self.theirs, self.buildings, self.broken = {}, {}, {}, {}
        await self._clear()
        await self._build(base.place, 2, raid.race)
        self.buildings = {u.tag: u for u in self.second.units if u.unit_type in self.types.structures and u.alliance == battle.SELF}
        static = {k: n for k, n in raid.theirs.items() if k in STATIC}
        for kind, spot in self.posts(static, base, rng):
            self.buildings |= await self._create({kind: 1}, spot, rng, exact=True)
        worker = RACES[raid.race][0]
        self.theirs |= await self._create({worker: N_WORKERS}, base.line, rng)
        moving = {k: n for k, n in raid.theirs.items() if k not in STATIC}
        self.theirs |= await self._create(moving, self._beside(base, rng), rng)
        for bunker in [u for u in self.buildings.values() if self.types.name[u.unit_type] == "Bunker"]:
            crew = await self._create({"Marine": MARINES_INSIDE}, self._beside(base, rng), rng)
            self.theirs |= crew
            await self._tell([battle._order(u, AbilityId.SMART, bunker.tag) for u in crew.values()])
            await self._until(lambda: any(u.tag == bunker.tag and u.cargo_space_taken == MARINES_INSIDE for u in self.second.units))
        self.help_spot = self._help_from(base, start)
        # The workers start to mine, with nobody of ours there
        await self.second.begin(self)
        for _ in range(int(SETTLE * SECOND / battle.GAME_STEP)):
            await self.second.act()
            await self._advance(battle.GAME_STEP)
            await self._look()
        self.ours = await self._create(raid.ours, start.spot, rng, player=1)
        self.start_frame, self.inside, self.been_there, self.met, self.helped = self.frame, set(), False, False, None
        self.came = {tag: self.types.name[u.unit_type] for tag, u in self.theirs.items()}  # who defends or works, by tag
        self.rng = rng
        self.course, self.lost_before_help = Course(self.types), 0
        self._watch(set())
        await self.second.begin(self)

    async def _tell(self, orders: list):
        """Orders to the enemy's units."""
        await self.second.client._execute(action=sc2api_pb2.RequestAction(
            actions=[sc2api_pb2.Action(action_raw=raw_pb2.ActionRaw(unit_command=o)) for o in orders]))

    async def _until(self, done, seconds: float = 10):
        for _ in range(int(seconds * SECOND / battle.GAME_STEP)):
            if done():
                return
            await self._advance(battle.GAME_STEP)
            await self._look()  # not only observe: who dies in these frames is told only once
        raise RuntimeError(f"The raid {self.raid.name} could not be set up")

    async def _create(self, army: dict[str, int], middle, rng, player: int = 2, exact: bool = False) -> dict:
        """New units of the enemy, or of ours with player 1, by tag."""
        if not army:
            return {}
        owner = self.second if player == 2 else self
        known = {u.tag for u in owner.units}
        where = [(next(iter(army)), Point2(middle))] if exact else battle.spots(army, middle, rng)
        await self.client.debug_create_unit([(UnitTypeId(self.types.number[kind]), 1, spot, player) for kind, spot in where])
        new = lambda: {u.tag: u for u in owner.units if u.tag not in known and u.alliance == battle.SELF
                       and self.types.name[u.unit_type] in army}
        await self._until(lambda: Counter(self.types.name[u.unit_type] for u in new().values()) == Counter(army), seconds=2)
        return new()

    def posts(self, static: dict[str, int], base: Base, rng) -> list[tuple[str, tuple[float, float]]]:
        """Where the static defenders stand, near the mineral line, and the Pylon that a Photon Cannon needs."""
        taken, found = [*base.place.buildings], []
        y, x = self.ground.cells.T
        for kind in (kind for kind, count in static.items() for _ in range(count)):
            for name, role, middle, reach in [(kind, STATIC[kind], base.line, 9), *([("Pylon", "supply", None, 5)] * (kind == "PhotonCannon"))]:
                middle = middle or found[-1][1]
                around = np.flatnonzero(np.hypot(x - middle[0], y - middle[1]) <= reach)
                order = np.hypot(x[around] - middle[0], y[around] - middle[1]) + rng.uniform(0, 2, len(around))
                spot = self.ground._free_spot(role, around[order.argsort()], taken)
                if spot is None:
                    raise RuntimeError(f"No room for a {name} at {base.place.name}")
                taken.append((role, spot))
                found.append((name, spot))
        return found

    def _beside(self, base: Base, rng) -> tuple[float, float]:
        """Where defenders stand: free ground near the mineral line."""
        y, x = self.ground.cells.T
        room, far = self.ground.room[y, x], np.hypot(x - base.line[0], y - base.line[1])
        free = (room >= 1.5) & (far >= 4) & (far <= 10) & self.ground._same_level(base.place.buildings[0][1])
        for _, (bx, by) in base.place.buildings:
            free &= np.maximum(abs(x - bx), abs(y - by)) >= 4
        spots = np.flatnonzero(free)
        if not len(spots):
            raise RuntimeError(f"No room for defenders at {base.place.name}")
        return self.ground._middle(int(rng.choice(spots)))

    @staticmethod
    def _help_from(base: Base, start: Start) -> tuple[float, float]:
        """Where the second group appears: the side of the enemy's army, so the one farthest from where the raiders came from."""
        fitting = [s for s in base.starts if s.walk <= NEAR[1]]
        if not fitting:
            raise RuntimeError(f"No way for help to {base.place.name}")
        return max(fitting, key=lambda s: math.dist(s.spot, start.spot)).spot

    async def _step(self, orders: list):
        self.died, before = set(), self.ours
        await super()._step(orders)
        if self.been_there or self.called:
            self.died_outside += sum(tag not in self.ours and self._outside(u) for tag, u in before.items())
        if self._seen_by_enemy() or not all(map(self._outside, self.ours.values())):
            self.hunted = self.frames
        seen = self.second.seen
        if self.raid.help and self.helped is None and seen is not None and self.frame - seen >= HELP * SECOND:
            self.helped = self.frames
            came = await self._create(self.raid.help, self.help_spot, self.rng)
            await self._look()
            self.theirs |= came
            self.came |= {tag: self.types.name[u.unit_type] for tag, u in came.items()}
            self.second.join_in(came)
        self._watch(self.died)
        self._command()

    def _command(self):
        """Call our units back if it is time to. It knows only what they saw, as a player would: no enemy out of their sight, and no
        help that is still on its way."""
        in_sight = [u for u in self.units if u.alliance == battle.ENEMY and u.display_type == VISIBLE]
        if in_sight and self.first_enemy is None:
            self.first_enemy = self.frames
        self.known |= {u.tag: self.types.name[u.unit_type] for u in in_sight if self._defends(u)}
        self.known = {tag: name for tag, name in self.known.items() if tag not in self.dead}
        if self.called or not self.ours:
            return
        ours = self._value(Counter(self.types.name[u.unit_type] for u in self.ours.values()))
        theirs = Counter(self.known.values())
        theirs = self._value(theirs + Counter(Marine=MARINES_INSIDE * theirs["Bunker"]))  # nobody sees who is in it
        why = self.turn_back.why(None if self.first_enemy is None else (self.frames - self.first_enemy) / SECOND, ours, theirs)
        if why:
            self.told, self.called = self.home, {"why": why, "at": self.frames, "after": None if self.first_enemy is None else self.frames - self.first_enemy, "ours": ours, "theirs": theirs, "net_value": self._net_value(
                Counter(self.types.name[u.unit_type] for u in self.ours.values()))}

    def _defends(self, unit) -> bool:
        name = self.types.name[unit.unit_type]
        return name not in WORKERS and (name in STATIC or bool(self.types.weapons[unit.unit_type]))

    def _watch(self, dead: set):
        """Write down what this moment tells about the course of the raid."""
        living = Counter(self.types.name[u.unit_type] for u in self.ours.values())
        self.course.look(self.units, dead, self.frames, self._net_value(living), self._distances())
        if self.helped is None:
            self.lost_before_help = sum(self.raid.ours.values()) - len(self.ours)

    async def _look(self):
        await super()._look()
        dead = self.second.dead | self.dead
        self.died |= dead
        self.broken |= {tag: u for tag, u in self.buildings.items() if tag in dead}
        self.been_there = self.been_there or any(d <= THERE for d in self._distances())
        workers = [u for u in self.theirs.values() if self.types.name[u.unit_type] in WORKERS]
        if not self.met and self.ours and workers:
            self.met = battle._gaps(list(self.ours.values()), workers).min() < ALARM

    def _distances(self) -> list[float]:
        """Of our living units to the middle of the mineral line."""
        return [math.dist((u.pos.x, u.pos.y), self.base.line) for u in self.ours.values()]

    def _outside(self, unit) -> bool:
        return math.dist((unit.pos.x, unit.pos.y), self.base.line) > OUTSIDE

    def _seen_by_enemy(self, outside: bool = False) -> int:
        """How many of ours he sees now. outside: only of those that are. His defenders go after whom any of his units sees, so these are hunted."""
        return sum(u.alliance == battle.ENEMY and u.display_type == VISIBLE and u.tag in self.ours
                   and (not outside or self._outside(self.ours[u.tag])) for u in self.second.units)

    @property
    def over(self) -> bool:
        return self._end() is not None

    def _end(self) -> str | None:
        if not self.ours:
            return "dead"
        if (self.been_there or self.called) and self.frames - self.hunted >= SAFE * SECOND:
            return "out"
        return "time" if self.frames >= self.limit else None

    def result(self) -> dict:
        """How a raid that is over went. Whoever is still inside counts as lost, or it would pay to stay until the time is up."""
        inside = [u for u, d in zip(self.ours.values(), self._distances()) if d <= OUTSIDE]
        name = lambda u: self.types.name[u.unit_type]
        killed, broken = self._destroyed()
        out = Counter(map(name, self.ours.values())) - Counter(map(name, inside))
        worth, destroyed = self._value(self.raid.ours), self._value(killed + broken)
        lost = worth - self._value(out)
        return {
            "net_value": self._net_value(out), "destroyed": destroyed, "lost": lost, "ours_value": worth,
            "workers_killed": sum(n for k, n in killed.items() if k in WORKERS), "killed": dict(killed), "buildings": dict(broken),
            "got_out": dict(out), "inside_at_end": dict(Counter(map(name, inside))), "been_there": self.been_there, "met_workers": bool(self.met),
            "worker_seconds_idle": round(self.second.idle, 1), "help_came": self.helped is not None,
            "first_seen": None if self.second.seen is None else self.second.seen - self.start_frame, "help_at": self.helped,
            "called_back": self.called, "died_outside": self.died_outside, "seen_at_end": self._seen_by_enemy(outside=True), "end": self._end(), "frames": self.frames, **self.course.result(), "lost_before_help": self.lost_before_help,
            "lost_after_help": sum(self.raid.ours.values()) - len(self.ours) - self.lost_before_help,
        }

    def _value(self, army: dict[str, int]) -> int:
        return trade_value(self.types.value, army)

    def _destroyed(self) -> tuple[Counter, Counter]:
        """The enemies and the buildings that died, by name."""
        return (Counter(kind for tag, kind in self.came.items() if tag not in self.theirs),
                Counter(self.types.name[u.unit_type] for u in self.broken.values()))

    def _net_value(self, saved: dict[str, int]) -> float:
        """What we destroyed so far less what we lost, for each 100 of our army. saved: those of ours that count as not lost."""
        killed, broken = self._destroyed()
        worth = self._value(self.raid.ours)
        return 100 * (self._value(killed + broken) - worth + self._value(saved)) / worth


class ToThePlace:
    """Every unit attack-moves to the mineral line: the reference. On the way it stops at the first building in range and shoots it, as
    the game does. It knows no more than its units, as it never asks where the enemies are."""

    walks = False

    def __init__(self, game: RaidGame):
        self.game = game

    def reset(self):
        self.decisions, self.told = 0, None

    def __call__(self, ours: list, theirs: list) -> list:
        renew = self.decisions % (battle.RENEW // battle.GAME_STEP) == 0 or self.told != self.game.told
        self.decisions, self.told = self.decisions + 1, self.game.told
        return [battle._order(u, self._how(u), Point2(self.game.told.place)) for u in ours] if renew else []

    def _how(self, unit) -> AbilityId:
        if self.game.told.kind == "retreat":
            return AbilityId.MOVE_MOVE
        way = math.dist((unit.pos.x, unit.pos.y), self.game.told.place)
        return AbilityId.MOVE_MOVE if self.walks and way > self.game.told.radius else AbilityId.ATTACK_ATTACK


class WalkIn(ToThePlace):
    """The same, but every unit walks until it is at the mineral line, and shoots at nothing before."""

    walks = True


SCRIPTS = {"attack-move": ToThePlace, "walk-in": WalkIn}


def starts_of(raid: Raid, base: Base, number: int, seed: int) -> list[tuple[str, bool, Start | None]]:
    """One start near and one far from the mineral line. For Reapers one of the two needs a jump: the one that this base allows, and in
    turn over the bases if it allows both."""
    rng = np.random.default_rng((seed, number))
    jump = None
    if "Reaper" in raid.ours and base.far_jumps:
        jump = base.far_jumps[number % len(base.far_jumps)]
    return [("far" if far else "near", far == jump, base.choose(far, far == jump, rng)) for far in (False, True)]
