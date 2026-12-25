"""Observation and action code shared by training (env.py) and the ladder bot (bot.py).

Everything here works on raw s2clientprotocol units, so both sides see the same numbers.
"""
import math
from dataclasses import dataclass

import numpy as np
from s2clientprotocol import common_pb2, data_pb2, query_pb2, raw_pb2, sc2api_pb2
from sc2.data import Attribute
from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId
from scipy.sparse import csr_array
from scipy.sparse.csgraph import dijkstra

GAME_STEP = 4  # game frames per decision
N_ENEMIES = 7  # enemy slots: defenders first, then workers, each nearest first
WORKER_SLOTS = 2  # that defenders leave to workers, if there are any
N_ALLIES = 5  # ally slots: nearest first
WORKERS = {UnitTypeId.SCV.value, UnitTypeId.DRONE.value, UnitTypeId.PROBE.value}

# KEEP sends no new order, MOVE covers 1-8, one per direction. ATTACK covers one per enemy slot, so ATTACK itself is
# the enemy in the first slot. Grenades go to where that one is, to where it will be when they explode, or to our feet.
# ATTACK_WORKER is the nearest worker.
KEEP, MOVE, ATTACK = 0, 1, 9
GRENADE, GRENADE_AHEAD, GRENADE_HERE = (ATTACK + N_ENEMIES + i for i in range(3))
ATTACK_WORKER = GRENADE_HERE + 1
N_ACTIONS = ATTACK_WORKER + 1
# Training can leave out an action group to measure what it is worth
ACTION_GROUPS = {
    "targets": range(ATTACK + 1, GRENADE),
    "throws": (GRENADE_AHEAD, GRENADE_HERE),
    "workers": (ATTACK_WORKER,),
}
MOVE_DISTANCE = 3.0
GRENADE_RANGE = 5.0
GRENADE_COOLDOWN, GRENADE_LIFE = 320, 24  # game frames, measured
GRENADE_DELAY = 34  # game frames from the order to the explosion, measured
ROUND_FRAMES = 960  # how long a round of the ladder map goes on without a kill
FRAMES_PER_SECOND = 16  # the game's unit data counts in these seconds

DIRECTIONS = ("e", "ne", "n", "nw", "w", "sw", "s", "se")  # as MOVE counts them
SIGHT = 50.0  # how far the inputs look for walls and cliffs
# Which unwalkable ground a Reaper crosses, measured on three ladder maps. The game's own paths tell for sure
JUMP_WIDTH = 10.0  # none wider is worth asking the game about
JUMP_DETOUR = 1.0  # how much longer than a straight line the path of a jump is at most
LIKELY_JUMP_WIDTH = 3.5  # without the game to ask, as in replays: right in 75% of the places
WALK_LIMIT = 40.0  # longest way on foot that the inputs tell apart from no way at all
# These cross cliffs, so they never have to walk around
JUMPERS = {UnitTypeId.REAPER.value, UnitTypeId.COLOSSUS.value}

# What the policy sees: every input by name, with its input group. Training can hide an input group to measure what it
# is worth; inputs without one are always there.
OWN_INPUTS = {
    "health": "health",
    "cooldown": None,
    "grenade_ready": None,
    "wall_w": "walls",  # distance to ground that a Reaper cannot cross
    "wall_e": "walls",
    "wall_s": "walls",
    "wall_n": "walls",
    "grenade_wait": "own",  # share of the grenade cooldown still to go
    "attacking": "own",  # the current order, which KEEP continues
    "order_x": "own",
    "order_y": "own",
    "live_grenade": "grenade",  # the nearest one of our side
    "live_grenade_x": "grenade",
    "live_grenade_y": "grenade",
    "live_grenade_time": "grenade",  # share of its life left before it explodes
    # New inputs go last, so that thoughts.py can still read older models
    **{f"wall_{d}": "walls" for d in ("ne", "nw", "sw", "se")},
    **{f"cliff_{d}": "cliffs" for d in DIRECTIONS},  # distance to ground that walking units cannot cross
    "raid": "raid",
    "raid_time": "raid",  # share of the raid still to go
    "allies": "allies",  # how many, and how many enemies: more than fit in the slots
    "enemies": "allies",
    "defending": "round",  # the defender wins a round when the time is up
    "time_left": "round",  # share of the round's time still to go. It starts again at every kill
}
ENEMY_INPUTS = {
    "present": None,
    "x": None,
    "y": None,
    "distance": None,
    "health": "health",
    "shield": "health",
    "reach": "type",  # how far apart both centers can be for it to hit us
    "speed": "type",
    "damage": "type",
    "period": "type",  # time between its attacks
    "armor": "type",
    "velocity_x": "velocity",
    "velocity_y": "velocity",
    "reload": "reload",  # estimated time until it can hit us again
    "targeted": "own",  # our current order is to attack it
    "above": "cliffs",  # how much higher the ground below it is than below us
    "detour": "cliffs",  # how much farther it has to walk to us than on open ground
    "worker": "raid",
    "attackers": "allies",  # how many allies are attacking it
}
ALLY_INPUTS = {
    "present": "allies",
    "x": "allies",
    "y": "allies",
    "health": "allies",
    "cooldown": "allies",
    "reaper": "allies",
}
INPUT_GROUPS = sorted({g for g in [*OWN_INPUTS.values(), *ENEMY_INPUTS.values(), *ALLY_INPUTS.values()] if g})
OWN_SIZE, ENEMY_SIZE, ALLY_SIZE = len(OWN_INPUTS), len(ENEMY_INPUTS), len(ALLY_INPUTS)
ALLIES_START = OWN_SIZE + ENEMY_SIZE * N_ENEMIES  # an observation is our unit, the enemy slots, then the ally slots
OBS_SIZE = ALLIES_START + ALLY_SIZE * N_ALLIES


@dataclass
class Inputs:
    """How many inputs a model has: older ones know fewer, but always the first of today's."""

    own: int
    enemy: int
    enemies: int
    ally: int = 0
    allies: int = 0

    @property
    def size(self) -> int:
        return self.own + self.enemy * self.enemies + self.ally * self.allies

    def pick(self, observations: np.ndarray) -> np.ndarray:
        """These inputs out of today's. observations: [observation, input]."""
        enemies = observations[:, OWN_SIZE:ALLIES_START].reshape(-1, N_ENEMIES, ENEMY_SIZE)
        allies = observations[:, ALLIES_START:].reshape(-1, N_ALLIES, ALLY_SIZE)
        return np.hstack([
            observations[:, : self.own],
            enemies[:, : self.enemies, : self.enemy].reshape(len(observations), -1),
            allies[:, : self.allies, : self.ally].reshape(len(observations), -1),
        ])


INPUT_SETS = {i.size: i for i in (
    Inputs(OWN_SIZE, ENEMY_SIZE, N_ENEMIES, ALLY_SIZE, N_ALLIES),
    Inputs(29, 18, 7), Inputs(15, 15, 7), Inputs(15, 14, 7), Inputs(7, 6, 3),
)}

SELF, ENEMY = 1, 4  # raw_pb2.Alliance


def structure_types(game_data) -> set[int]:
    return {
        type_id
        for type_id, data in game_data.units.items()
        if Attribute.Structure.value in data._proto.attributes
    }


def distance(a, b) -> float:
    return math.hypot(a.pos.x - b.pos.x, a.pos.y - b.pos.y)


def fights(unit, structures: set[int]) -> bool:
    """Whether a unit is part of an army, so no building and no grenade."""
    return (
        unit.display_type == raw_pb2.Visible
        and unit.unit_type not in structures
        and unit.unit_type != UnitTypeId.KD8CHARGE.value
    )


def nearest_enemies(unit, units, structures: set[int]) -> list:
    """Visible ground enemies, closest first."""
    enemies = [
        u
        for u in units
        if u.alliance == ENEMY and fights(u, structures) and not u.is_flying
    ]
    return sorted(enemies, key=lambda e: distance(unit, e))


def in_slots(enemies: list) -> list:
    """The enemies that get an enemy slot. `enemies` are sorted nearest first."""
    workers = [e for e in enemies if e.unit_type in WORKERS]
    defenders = [e for e in enemies if e.unit_type not in WORKERS]
    return [*defenders[: N_ENEMIES - min(len(workers), WORKER_SLOTS)], *workers][:N_ENEMIES]


def own_grenades(units) -> list:
    return [u for u in units if u.alliance == SELF and u.unit_type == UnitTypeId.KD8CHARGE.value]


def visible_inputs(hidden_groups=()) -> np.ndarray:
    """1 for every input to keep, 0 for those in a hidden input group."""
    unknown = set(hidden_groups) - set(INPUT_GROUPS)
    if unknown:
        raise ValueError(f"Unknown input groups {sorted(unknown)}, choose from {INPUT_GROUPS}")
    groups = [
        *OWN_INPUTS.values(), *list(ENEMY_INPUTS.values()) * N_ENEMIES, *list(ALLY_INPUTS.values()) * N_ALLIES
    ]
    return np.array([g not in hidden_groups for g in groups], dtype=np.float32)


def available_actions(hidden_groups=()) -> list[int]:
    """The actions that are left without those of the hidden action groups."""
    hidden = {action for group in hidden_groups for action in ACTION_GROUPS[group]}
    return [action for action in range(N_ACTIONS) if action not in hidden]


# Models can lack some of today's actions. How many they have tells which: older ones have no action for workers
ACTION_SETS = {
    len(actions): actions
    for older in ((), ("workers",))
    for hidden in ((), ("targets",), ("throws",), ("targets", "throws"))
    for actions in [available_actions(older + hidden)]
}


def hidden_groups(model) -> tuple[str, ...]:
    """The input groups that a loaded model was trained without. Older models do not tell."""
    return tuple(getattr(model, "hidden_groups", ()))


class Terrain:
    """Where units can walk and jump on a map. Points are (x, y) in map coordinates."""

    def __init__(self, start_raw):
        """start_raw: of the game info that the game sends about its map. Ask for it after an observation: its
        pathing grid lacks the minerals, geysers and rocks that we have not seen yet."""
        size, area = start_raw.map_size, start_raw.playable_area
        self.inside = np.zeros((size.y, size.x), dtype=bool)
        self.inside[area.p0.y : area.p1.y, area.p0.x : area.p1.x] = True
        levels = np.frombuffer(start_raw.terrain_height.data, np.uint8).reshape(size.y, size.x)
        self.height = levels.astype(np.float32) / 8 - 16
        # Samples along the 8 directions, close enough to miss no more than the corner of a cell
        self.steps = np.arange(0, SIGHT, 0.25)
        angles = np.arange(8) * math.pi / 4
        self.rays = np.stack([np.cos(angles), np.sin(angles)], axis=1).round(9)
        self.grid = None
        self.update(start_raw.pathing_grid.data)

    def update(self, grid: bytes):
        """Take over the data of a newer pathing grid, as rocks and buildings come and go."""
        if grid == self.grid:
            return
        self.grid = grid
        walkable = np.unpackbits(np.frombuffer(grid, np.uint8)).reshape(self.inside.shape).astype(bool)
        self.walkable = walkable & self.inside  # [y, x]
        self.graph = None
        self.last_gaps = None  # the point and the result of the last `_gaps`

    def level(self, x: float, y: float) -> float:
        """The height of the ground at a point."""
        column, row = self._cells(x, y)
        return float(self.height[row, column])

    def look(self, x: float, y: float, jumps: set | None = None) -> tuple[np.ndarray, np.ndarray]:
        """Distances in the 8 directions to ground that a Reaper cannot cross, and that walking units cannot.

        jumps: the gaps that the game says a Reaper crosses, from `ask`. None to go by their width."""
        columns, rows, gaps = self._gaps(x, y)
        walls, cliffs = np.full(8, SIGHT), np.full(8, SIGHT)
        for i, in_direction in gaps.items():

            def edge(sample: int) -> float:
                return self._edge(x, y, i, columns[i, sample], rows[i, sample])

            cliffs[i] = edge(in_direction[0][0])
            for start, end in in_direction:
                if start == 0 and end is not None:
                    continue  # it is in the middle of a jump
                likely = end is not None and (end - start) * 0.25 <= LIKELY_JUMP_WIDTH
                if not (likely if jumps is None else (i, start) in jumps):
                    walls[i] = edge(start)
                    break
        return walls, cliffs

    def landings(self, x: float, y: float) -> dict[tuple[int, int], tuple[float, float, float]]:
        """The gaps around (x, y) that a Reaper may be able to jump, each with a point behind it and how far that is."""
        landings = {}
        for i, in_direction in self._gaps(x, y)[2].items():
            for start, end in in_direction:
                if end is None or (end - start) * 0.25 > JUMP_WIDTH:
                    break
                if start:
                    far = end * 0.25 + 1
                    landings[i, start] = (x + self.rays[i, 0] * far, y + self.rays[i, 1] * far, far)
        return landings

    def _gaps(self, x: float, y: float) -> tuple[np.ndarray, np.ndarray, dict[int, list]]:
        """The columns and rows of the samples in every direction, and by direction the gaps in walkable ground.

        A gap is the index of its first sample and of the first one behind it, which is None if there is none."""
        if self.last_gaps and self.last_gaps[0] == (x, y):  # `ask` and `observe` both need them
            return self.last_gaps[1]
        columns, rows = self._cells(x + self.rays[:, :1] * self.steps, y + self.rays[:, 1:] * self.steps)
        free = self.walkable[rows, columns]
        gaps = {}
        for i in np.flatnonzero(~free.all(axis=1)):
            # Indexes at which walkable ground starts or ends
            changes = np.flatnonzero(np.diff(free[i], prepend=True)).tolist()
            starts, ends = changes[::2], changes[1::2]
            gaps[int(i)] = list(zip(starts, [*ends, None]))
        self.last_gaps = (x, y), (columns, rows, gaps)
        return columns, rows, gaps

    def _edge(self, x: float, y: float, direction: int, column: int, row: int) -> float:
        """Exact distance to where a ray enters a cell."""
        distances = [0.0]
        for position, cell, step in ((x, column, self.rays[direction, 0]), (y, row, self.rays[direction, 1])):
            if step:
                distances.append((cell + (step < 0) - position) / step)
        return max(distances)

    def _cells(self, x, y) -> tuple:
        """The columns and rows of the cells at these points, or the nearest ones on the map."""
        rows, columns = self.walkable.shape
        return np.clip(np.floor(x), 0, columns - 1).astype(int), np.clip(np.floor(y), 0, rows - 1).astype(int)

    def detours(self, x: float, y: float, points: list[tuple[float, float]]) -> list[float]:
        """How much farther units at these points have to walk to (x, y) than on open ground, up to WALK_LIMIT."""
        blocked = [i for i, point in enumerate(points) if not self._clear(x, y, *point)]
        detours = [0.0] * len(points)
        if blocked:
            start = self._nearest_walkable(x, y)
            if self.graph is None:
                self.graph = self._paths()
            index = start[1] * self.walkable.shape[1] + start[0]
            lengths = dijkstra(self.graph, directed=False, indices=index, limit=WALK_LIMIT)
            for i in blocked:
                end = self._nearest_walkable(*points[i])
                far, near = sorted((abs(end[0] - start[0]), abs(end[1] - start[1])), reverse=True)
                open_ground = far + (math.sqrt(2) - 1) * near  # in steps to neighboring cells, as `lengths`
                length = lengths[end[1] * self.walkable.shape[1] + end[0]]
                detours[i] = min(max(float(length) - open_ground, 0.0), WALK_LIMIT)
        return detours

    def _clear(self, x: float, y: float, to_x: float, to_y: float) -> bool:
        """Whether the straight line between two points is walkable."""
        count = int(max(abs(to_x - x), abs(to_y - y)) * 4) + 2
        columns, rows = self._cells(np.linspace(x, to_x, count), np.linspace(y, to_y, count))
        return bool(self.walkable[rows, columns].all())

    def _nearest_walkable(self, x: float, y: float) -> tuple[int, int]:
        """The column and row of a walkable cell close to a point, which may be on a cliff face."""
        column, row = (int(v) for v in self._cells(x, y))
        if self.walkable[row, column]:
            return column, row
        top, left = max(row - 4, 0), max(column - 4, 0)
        rows, columns = np.nonzero(self.walkable[top : row + 5, left : column + 5])
        if not len(rows):
            return column, row
        best = np.argmin((rows + top + 0.5 - y) ** 2 + (columns + left + 0.5 - x) ** 2)
        return int(columns[best] + left), int(rows[best] + top)

    def _paths(self) -> csr_array:
        """The walkable cells, each linked to its walkable neighbors by how far they are."""
        free, (rows, columns) = self.walkable, self.walkable.shape
        ids = np.arange(rows * columns).reshape(rows, columns)
        right, up = free[:, :-1] & free[:, 1:], free[:-1] & free[1:]
        # Diagonal steps need all four cells, as units do not fit through corners
        square = right[:-1] & right[1:]
        links = [
            (ids[:, :-1][right], ids[:, 1:][right], 1.0),
            (ids[:-1][up], ids[1:][up], 1.0),
            (ids[:-1, :-1][square], ids[1:, 1:][square], math.sqrt(2)),
            (ids[:-1, 1:][square], ids[1:, :-1][square], math.sqrt(2)),
        ]
        a, b = (np.concatenate([link[i] for link in links]) for i in (0, 1))
        lengths = np.concatenate([np.full(len(link[0]), link[2]) for link in links])
        return csr_array((lengths, (a, b)), shape=(rows * columns,) * 2)


class RoundClock:
    """Tells the bot which side it is on in a round of the ladder map, and how much time is left."""

    def __init__(self, player: int):
        self.player, self.round = player, 0
        self.armies = None  # tags of both sides, None between rounds
        self.since = 0  # frame at which the timer last started

    def update(self, frame: int, ours: set[int], enemies: set[int]):
        """Takes the tags of the living units of both sides."""
        if not ours or not enemies:
            self.armies = None
            return
        if self.armies is None:
            self.round += 1
            self.since = frame
        elif self.armies - ours - enemies:  # somebody died
            self.since = frame
        self.armies = ours | enemies

    @property
    def defending(self) -> bool:
        return self.round % 2 == self.player % 2  # player 2 attacks first, then the sides swap every round

    def time_left(self, frame: int) -> float:
        return max(1 - (frame - self.since) / ROUND_FRAMES, 0.0)


class Observer:
    """Builds the observations of one of our units, and remembers what they need from earlier frames."""

    def __init__(self, unit_data: dict, terrain: Terrain):
        """unit_data: the `units` of python-sc2's GameData."""
        self.unit_data, self.terrain = unit_data, terrain
        self.frame = None  # of the previous observation
        self.life = 0.0
        self.positions = {}  # of the enemies in the previous observation
        self.velocities = {}  # of the enemies now, in distance per second
        self.last_hits = {}  # frame at which each enemy last hit us
        self.grenades = {}  # frame at which each live grenade was first seen
        self.thrown = None  # frame at which our grenade went on cooldown

    def observe(
        self,
        unit,
        enemies: list,
        grenades: list,
        grenade_ready: bool,
        frame: int,
        raid_time: float | None = None,
        jumps: set | None = None,
        allies: list = (),
        defending: bool = False,
        time_left: float = 1.0,
    ) -> np.ndarray:
        """`enemies` are all of them, workers too, sorted nearest first. `frame` is the game loop.
        raid_time: the share of a raid still to go, None in a fight.
        jumps: the gaps that the unit can jump, from `ask`. None if the game cannot be asked.
        allies: all our other living units, in any order.
        defending, time_left: for rounds of the ladder. The defender wins when the share of time left is 0."""
        stats = {e.tag: self._stats(unit, e) for e in enemies}
        self._find_attackers(unit, enemies, stats, frame)
        self.velocities = {e.tag: self._velocity(e, frame) for e in enemies}
        self.thrown = None if grenade_ready else frame if self.thrown is None else self.thrown
        self.grenades = {g.tag: self.grenades.get(g.tag, frame) for g in grenades}

        walls, cliffs = (dict(zip(DIRECTIONS, d / 10)) for d in self.terrain.look(unit.pos.x, unit.pos.y, jumps))
        values = [
            *self._own(unit, grenade_ready, frame, walls),
            *self._live_grenade(unit, grenades, frame),
            *(walls[d] for d in ("ne", "nw", "sw", "se")),
            *cliffs.values(),
            raid_time is not None,
            raid_time or 0,
            len(allies) / 10,
            len(enemies) / 10,
            defending,
            time_left,
        ]
        attacked = [a.orders[0].target_unit_tag for a in allies if a.orders]
        slots = in_slots(enemies)
        walkers = [e for e in slots if e.unit_type not in JUMPERS]
        detours = self.terrain.detours(unit.pos.x, unit.pos.y, [(e.pos.x, e.pos.y) for e in walkers])
        detours = {e.tag: detour for e, detour in zip(walkers, detours)}
        for e in slots:
            values += self._enemy(unit, e, stats[e.tag], frame, detours.get(e.tag, 0), attacked.count(e.tag))
        obs = np.zeros(OBS_SIZE, dtype=np.float32)
        obs[: len(values)] = values
        values = [v for a in sorted(allies, key=lambda a: distance(unit, a))[:N_ALLIES] for v in self._ally(unit, a)]
        obs[ALLIES_START : ALLIES_START + len(values)] = values

        self.frame, self.life = frame, unit.health + unit.shield
        self.positions = {e.tag: (e.pos.x, e.pos.y) for e in enemies}
        return np.clip(obs, -5, 5)

    def _own(self, unit, grenade_ready: bool, frame: int, walls: dict[str, float]) -> tuple:
        attacking, order_x, order_y = 0, 0.0, 0.0
        if unit.orders:
            order = unit.orders[0]
            if order.HasField("target_unit_tag"):
                attacking = 1
            elif order.HasField("target_world_space_pos"):
                order_x = (order.target_world_space_pos.x - unit.pos.x) / MOVE_DISTANCE
                order_y = (order.target_world_space_pos.y - unit.pos.y) / MOVE_DISTANCE
        return (
            unit.health / unit.health_max,
            unit.weapon_cooldown / 20,
            grenade_ready,
            walls["w"],
            walls["e"],
            walls["s"],
            walls["n"],
            0 if grenade_ready else max(1 - (frame - self.thrown) / GRENADE_COOLDOWN, 0),
            attacking,
            order_x,
            order_y,
        )

    def _live_grenade(self, unit, grenades: list, frame: int) -> tuple:
        if not grenades:
            return 0, 0, 0, 0
        g = min(grenades, key=lambda g: distance(unit, g))
        age = frame - self.grenades[g.tag]
        return 1, (g.pos.x - unit.pos.x) / 10, (g.pos.y - unit.pos.y) / 10, max(1 - age / GRENADE_LIFE, 0)

    def _velocity(self, e, frame: int) -> tuple[float, float]:
        if e.tag not in self.positions or frame <= self.frame:
            return 0.0, 0.0
        x, y = self.positions[e.tag]
        seconds = (frame - self.frame) / FRAMES_PER_SECOND
        return (e.pos.x - x) / seconds, (e.pos.y - y) / seconds

    def _enemy(self, unit, e, stats: tuple, frame: int, detour: float, attackers: int) -> tuple:
        reach, speed, damage, period, armor = stats
        velocity_x, velocity_y = self.velocities[e.tag]
        reload = max(self.last_hits[e.tag] + period - frame, 0) if e.tag in self.last_hits else 0
        return (
            1,
            (e.pos.x - unit.pos.x) / 10,
            (e.pos.y - unit.pos.y) / 10,
            distance(unit, e) / 10,
            e.health / 100,
            e.shield / 100,
            reach / 10,
            speed / 5,
            damage / 20,
            period / 20,
            armor / 5,
            velocity_x / 5,
            velocity_y / 5,
            reload / 20,
            bool(unit.orders) and unit.orders[0].target_unit_tag == e.tag,
            (self.terrain.level(e.pos.x, e.pos.y) - self.terrain.level(unit.pos.x, unit.pos.y)) / 5,
            detour / 10,
            e.unit_type in WORKERS,
            attackers / 5,
        )

    def _ally(self, unit, a) -> tuple:
        return (
            1,
            (a.pos.x - unit.pos.x) / 10,
            (a.pos.y - unit.pos.y) / 10,
            a.health / a.health_max,
            a.weapon_cooldown / 20,
            a.unit_type == UnitTypeId.REAPER.value,
        )

    def _stats(self, unit, e) -> tuple:
        """Reach, speed, damage of a full attack on our unit, frames between attacks, and armor.

        Weapon and armor upgrades count, at 1 per level as for all units trained on. The game does not tell about
        others, such as Zergling speed: those only show in the velocity."""
        data = self.unit_data[e.unit_type]._proto
        ours = self.unit_data[unit.unit_type]._proto

        def damage(weapon) -> float:
            bonus = sum(b.bonus for b in weapon.damage_bonus if b.attribute in ours.attributes)
            armor = ours.armor + unit.armor_upgrade_level
            return max(weapon.damage + e.attack_upgrade_level + bonus - armor, 0.5) * weapon.attacks

        armor = data.armor + e.armor_upgrade_level
        weapons = [w for w in data.weapons if w.type != data_pb2.Weapon.Air]
        if not weapons:
            return 0.0, data.movement_speed, 0.0, 0.0, armor
        best = max(weapons, key=damage)
        reach = best.range + unit.radius + e.radius
        return reach, data.movement_speed, damage(best), best.speed * FRAMES_PER_SECOND, armor

    def _find_attackers(self, unit, enemies: list, stats: dict, frame: int):
        """The game hides who hit us, so blame the nearest enemies that were able to."""
        lost = self.life - unit.health - unit.shield if self.frame is not None else 0
        for e in enemies:
            if lost <= 0:
                break
            reach, _, damage, period, _ = stats[e.tag]
            # Attacks of several strikes land over a few frames: later strikes are part of the same attack
            ready = frame - self.last_hits.get(e.tag, -math.inf) > period / 2
            # Both units may have moved apart since the hit
            if damage and ready and distance(unit, e) <= reach + 1:
                self.last_hits[e.tag] = frame
                lost -= damage


def command(action: int, unit, enemies: list, grenade_ready: bool, velocities: dict):
    """Turn a policy action into a raw unit command. KEEP and illegal actions return None.

    `enemies` are sorted nearest first, `velocities` are those of the unit's Observer."""
    cmd = raw_pb2.ActionRawUnitCommand(unit_tags=[unit.tag])
    if MOVE <= action < MOVE + 8:
        angle = (action - MOVE) * math.pi / 4
        cmd.ability_id = AbilityId.MOVE_MOVE.value
        cmd.target_world_space_pos.x = unit.pos.x + MOVE_DISTANCE * math.cos(angle)
        cmd.target_world_space_pos.y = unit.pos.y + MOVE_DISTANCE * math.sin(angle)
    elif ATTACK <= action < GRENADE:
        slots = in_slots(enemies)
        if action - ATTACK >= len(slots):
            return None
        cmd.ability_id = AbilityId.ATTACK_ATTACK.value
        cmd.target_unit_tag = slots[action - ATTACK].tag
    elif action == ATTACK_WORKER:
        worker = next((e for e in enemies if e.unit_type in WORKERS), None)
        if worker is None:
            return None
        cmd.ability_id = AbilityId.ATTACK_ATTACK.value
        cmd.target_unit_tag = worker.tag
    elif GRENADE <= action <= GRENADE_HERE and enemies and grenade_ready:
        spot = _grenade_spot(action, unit, in_slots(enemies)[0], velocities)
        if spot is None:
            return None
        cmd.ability_id = AbilityId.KD8CHARGE_KD8CHARGE.value
        cmd.target_world_space_pos.x, cmd.target_world_space_pos.y = spot
    else:
        return None
    return cmd


def _grenade_spot(action: int, unit, enemy, velocities: dict) -> tuple[float, float] | None:
    """Where to throw, or None when it is out of range."""
    if action == GRENADE_HERE:
        return unit.pos.x, unit.pos.y
    x, y = enemy.pos.x, enemy.pos.y
    if action == GRENADE_AHEAD:
        velocity_x, velocity_y = velocities.get(enemy.tag, (0.0, 0.0))
        x += velocity_x * GRENADE_DELAY / FRAMES_PER_SECOND
        y += velocity_y * GRENADE_DELAY / FRAMES_PER_SECOND
    return (x, y) if math.hypot(x - unit.pos.x, y - unit.pos.y) <= GRENADE_RANGE else None


async def ask(client, units: list, terrain: Terrain) -> tuple[set[int], dict[int, set]]:
    """What only the game knows about our Reapers: the tags of those that can throw a grenade now, and by tag the gaps
    in walkable ground that they can jump."""
    if not units:
        return set(), {}
    landings = [(u, gap, *spot) for u in units for gap, spot in terrain.landings(u.pos.x, u.pos.y).items()]
    query = query_pb2.RequestQuery(
        abilities=[query_pb2.RequestQueryAvailableAbilities(unit_tag=u.tag) for u in units],
        pathing=[
            query_pb2.RequestQueryPathing(unit_tag=u.tag, end_pos=common_pb2.Point2D(x=x, y=y))
            for u, _, x, y, _ in landings
        ],
    )
    result = (await client._execute(query=query)).query
    ready = {
        r.unit_tag
        for r in result.abilities
        if any(a.ability_id == AbilityId.KD8CHARGE_KD8CHARGE.value for a in r.abilities)
    }
    jumps = {u.tag: set() for u in units}
    for (unit, gap, _, _, straight), path in zip(landings, result.pathing):
        if 0 < path.distance <= straight + JUMP_DETOUR:  # 0 means no path
            jumps[unit.tag].add(gap)
    return ready, jumps


async def send(client, commands: list) -> list[int]:
    """Send raw commands, skipping None. Returns SC2 result codes (1 is success)."""
    actions = [
        sc2api_pb2.Action(action_raw=raw_pb2.ActionRaw(unit_command=c)) for c in commands if c is not None
    ]
    if not actions:
        return []
    result = await client._execute(action=sc2api_pb2.RequestAction(actions=actions))
    return list(result.action.result)
