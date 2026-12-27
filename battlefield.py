"""Real maps without bases, and the places on them where two armies can meet."""
import bz2
import hashlib
from dataclasses import dataclass, field
from pathlib import Path

import mpyq
import numpy as np
from scipy.ndimage import distance_transform_edt, label
from scipy.sparse import coo_array
from scipy.sparse.csgraph import connected_components, dijkstra

SCRIPT = "MapScript.galaxy"
BZIP2 = b"\x10"  # MPQ compression type
STEPS = b"MeleeInitResources();", b"MeleeInitUnits();", b"MeleeInitOptions();", b"MeleeInitAI();"  # what the maps do
# What they do instead: nothing at the start, and later what chat messages say. "1 Stimpack 1 2 Charge 0" gives player 1
# an upgrade and takes one back from player 2. See upgrades.py
NEW_SCRIPT = b"""include "TriggerLibs/NativeLib"
bool u(bool a,bool b){string s=EventChatMessage(false);int i=1;while(StringWord(s,i)!=""){libNtve_gf_SetUpgradeLevelForPlayer(\
StringToInt(StringWord(s,i)),StringWord(s,i+1),StringToInt(StringWord(s,i+2)));i=i+3;}return true;}
bool m(bool a,bool b){%s return true;}
void InitMap(){libNtve_InitLib();TriggerAddEventMapInit(TriggerCreate("m"));\
TriggerAddEventChatMessage(TriggerCreate("u"),c_playerAny,"",false);}
"""

ROOM = 4.0  # free ground around the middle of an army at the start
WAY = (20.0, 27.0)  # length of the way between two armies: out of sight of each other, but near
CHOKE = 2.5  # a passage is a choke if its middle is nearer to a wall than this
RAMP = 1.0  # a height difference between two armies from which they are on different levels
KINDS = ("open", "choke", "ramp")

# Bases. A town hall covers 5 x 5 cells and stands on the middle of one
# The least distance of a town hall to minerals and geysers, along x or along y
HALL_GAPS = {"mineral": (6.5, 6.0), "geyser": (7.0, 7.0)}
NEAR_HALL = (6.5, 13.0)  # where the other buildings and the army of a base are
BUILDINGS = {"production": 2, "supply": 3}  # how many a base has besides its town hall
WALKWAY = 1.5  # free ground between buildings
PASSAGE = 1.0  # half the width of the way that a base leaves to the other army
SIZES = {"hall": 2.5, "production": 1.5, "supply": 1.0, "army": ROOM - WALKWAY}  # half the width of each


def without_bases(path: Path, ai: bool = False) -> bytes:
    """The map file's bytes, but games on it start empty, never end by themselves, and take upgrades by chat.

    ai: let the computer player of the game think. Otherwise it leaves its units alone."""
    archive = mpyq.MPQArchive(str(path))
    script = archive.read_file(SCRIPT)
    for step in STEPS:
        if script.count(step) != 1:
            raise ValueError(f"{path.name} does not start its games as expected: {step.decode()}")
    # The archive's indexes store file sizes, so the new script gets as long as the old one
    script = (NEW_SCRIPT % (b"MeleeInitAI();" if ai else b"")).ljust(len(script))
    block = archive.block_table[archive.get_hash_table_entry(SCRIPT).block_table_index]
    packed = BZIP2 + bz2.compress(script)
    if len(packed) > block.archived_size:
        raise ValueError(f"The new script of {path.name} does not fit")
    packed = packed.ljust(block.archived_size, b"\0")
    data = bytearray(path.read_bytes())
    start = archive.header["offset"] + block.offset
    checksum = hashlib.md5(packed).digest()  # stored right after the file
    data[start : start + len(packed) + len(checksum)] = packed + checksum
    return bytes(data)


@dataclass(frozen=True)
class Place:
    """Two spots where armies start."""

    name: str  # number and kind, unique on its map
    kind: str
    ends: tuple[tuple[float, float], tuple[float, float]]
    buildings: tuple[tuple[str, tuple[float, float]], ...] = field(default=())  # of the side at the first end


class Ground:
    """Where units can walk on a map. Arrays are [y, x]."""

    def __init__(self, walkable: np.ndarray, height: np.ndarray, buildable: np.ndarray | None = None):
        self.walkable, self.height = walkable, height
        self.buildable = walkable if buildable is None else buildable & walkable
        self.room = distance_transform_edt(np.pad(walkable, 1))[1:-1, 1:-1]  # to the nearest wall
        self.cells = np.argwhere(walkable)  # [cell, (y, x)]
        self.graph = self._graph()

    @classmethod
    def of_game(cls, start_raw) -> "Ground":
        """start_raw: of the game info. Ask for it after an observation, as its pathing grid lacks minerals and rocks
        that were not seen yet."""
        size, area = start_raw.map_size, start_raw.playable_area
        walkable, buildable = (
            np.unpackbits(np.frombuffer(grid.data, np.uint8))[: size.x * size.y].reshape(size.y, size.x).astype(bool)
            for grid in (start_raw.pathing_grid, start_raw.placement_grid)
        )
        inside = np.zeros((size.y, size.x), dtype=bool)
        inside[area.p0.y : area.p1.y, area.p0.x : area.p1.x] = True
        height = np.frombuffer(start_raw.terrain_height.data, np.uint8).reshape(size.y, size.x) / 8 - 16
        return cls(walkable & inside, height, buildable)

    def _graph(self) -> coo_array:
        """The ways between neighboring cells, not across corners of walls."""
        rows, columns = self.walkable.shape
        number = np.full((rows + 1, columns + 1), -1)  # with a border, so that -1 and `rows` are walls
        number[tuple(self.cells.T)] = np.arange(len(self.cells))
        starts, ends, lengths = [], [], []
        y, x = self.cells.T
        for dy, dx in ((0, 1), (1, 0), (1, 1), (1, -1)):
            to = number[y + dy, x + dx]
            free = (to >= 0) & (number[y + dy, x] >= 0) & (number[y, x + dx] >= 0)
            starts.append(np.flatnonzero(free))
            ends.append(to[free])
            lengths.append(np.full(free.sum(), np.hypot(dy, dx)))
        count = len(self.cells)
        return coo_array(
            (np.concatenate(lengths), (np.concatenate(starts), np.concatenate(ends))), shape=(count, count)
        ).tocsr()

    def places(self, each: int, seed: int = 0) -> list[Place]:
        """`each` places of every kind, far apart. The same on every call. Fewer if the map has not enough."""
        rng = np.random.default_rng(seed)
        y, x = self.cells.T
        roomy = np.flatnonzero(self.room[y, x] >= ROOM)
        found = {kind: [] for kind in KINDS}
        for start in rng.permutation(roomy)[:400]:
            pair = self._other_end(start, roomy, rng)
            if pair:
                kind, end = pair
                found[kind].append((self._middle(start), self._middle(end)))
        chosen, places = [], []
        for number in range(each * len(KINDS)):  # in turn, so that no kind takes all the good spots
            kind = KINDS[number % len(KINDS)]
            if not found[kind]:
                continue
            centers = np.array(found[kind]).mean(axis=1)
            apart = [min((np.hypot(*(c - other)) for other in chosen), default=0.0) for c in centers]
            best = int(np.argmax(apart))
            chosen.append(centers[best])
            places.append(Place(f"{len(places) + 1} {kind}", kind, found[kind].pop(best)))
        return places

    def _other_end(self, start: int, roomy: np.ndarray, rng) -> tuple[str, int] | None:
        """A spot for the second army, and the kind of ground between them."""
        ways, before = dijkstra(self.graph, directed=False, indices=start, limit=WAY[1], return_predecessors=True)
        ends = roomy[(ways[roomy] >= WAY[0]) & (ways[roomy] <= WAY[1])]
        if not len(ends):
            return None
        end = cell = int(rng.choice(ends))
        narrowest = np.inf
        while cell != start:
            narrowest = min(narrowest, self.room[tuple(self.cells[cell])])
            cell = before[cell]
        levels = [self.height[tuple(self.cells[c])] for c in (start, end)]
        if abs(levels[0] - levels[1]) >= RAMP:
            return "ramp", end
        return "choke" if narrowest < CHOKE else "open", end

    def halls(self, resources: list[tuple[str, float, float]]) -> list[tuple[float, float]]:
        """The spots for a town hall, one for each group of minerals and geysers that has room for it."""
        return [h for h in map(self._hall, _clusters(resources)) if h]

    def bases(self, resources: list[tuple[str, float, float]], each: int, seed: int = 0) -> list[Place]:
        """`each` places where one army stands in its base, far apart. resources: "mineral" or "geyser" and position."""
        rng = np.random.default_rng(seed)
        halls = self.halls(resources)
        chosen, places = [], []
        while halls and len(places) < each:
            apart = [min((np.hypot(h[0] - c[0], h[1] - c[1]) for c in chosen), default=0.0) for h in halls]
            hall = halls.pop(int(np.argmax(apart)))
            place = self._base(hall, resources, f"{len(places) + 1} base", rng)
            if place:
                chosen.append(hall)
                places.append(place)
        return places

    def _hall(self, cluster: np.ndarray) -> tuple[float, float] | None:
        """The spot for a town hall next to these resources, as near to all of them as the game allows."""
        x, y = np.meshgrid(*(np.arange(np.floor(v.min()) - 8, v.max() + 8) + 0.5 for v in cluster[:, 1:].T))
        gap_x, gap_y = np.array([HALL_GAPS["geyser" if g else "mineral"] for g in cluster[:, 0]]).T
        far_x, far_y = abs(x[..., None] - cluster[:, 1]), abs(y[..., None] - cluster[:, 2])
        free = ((far_x >= gap_x) | (far_y >= gap_y)).all(axis=-1)
        rows, columns = self.walkable.shape
        inside = (x >= 0) & (x < columns) & (y >= 0) & (y < rows)
        free &= inside
        free[free] = [self._can_build("hall", spot) for spot in zip(x[free], y[free])]
        if not free.any():
            return None
        best = np.argmin(np.where(free, np.hypot(far_x, far_y).sum(axis=-1), np.inf))
        return float(x.flat[best]), float(y.flat[best])

    def _base(self, hall: tuple[float, float], resources: list, name: str, rng) -> Place | None:
        """An army and buildings around a town hall, and the other army outside. None if there is no room."""
        y, x = self.cells.T + 0.5
        far = np.hypot(x - hall[0], y - hall[1])
        around = np.flatnonzero((far >= NEAR_HALL[0]) & (far <= NEAR_HALL[1]) & self._same_level(hall))
        spots = np.array([r[1:] for r in resources])
        # Not between the town hall and its minerals, where the workers would be
        around = around[
            np.hypot(x[around, None] - spots[:, 0], y[around, None] - spots[:, 1]).min(axis=1) > far[around] * 0.8
        ]
        roomy = around[self.room[tuple(self.cells[around].T)] >= ROOM]
        everywhere = np.flatnonzero(self.room[tuple(self.cells.T)] >= ROOM)
        for start in rng.permutation(roomy)[:20]:
            pair = self._other_end(start, everywhere[far[everywhere] > WAY[0]], rng)
            if not pair:
                continue
            ends = self._middle(start), self._middle(pair[1])
            buildings = [("hall", hall)]
            for role in (role for role, count in BUILDINGS.items() for _ in range(count)):
                spot = self._free_spot(role, rng.permutation(around), [*buildings, ("army", ends[0])])
                if spot:
                    buildings.append((role, spot))
            if len(buildings) == 1 + sum(BUILDINGS.values()) and self._open_way(ends, buildings):
                return Place(name, "base", ends, tuple(buildings))
        return None

    def _free_spot(self, role: str, cells: np.ndarray, others: list) -> tuple[float, float] | None:
        """The first of the cells where such a building leaves room to walk around it."""
        for cell in cells:
            # Buildings of an even width stand on the corners of cells
            spot = tuple(float(v) + (0.5 if role == "production" else 0.0) for v in self.cells[cell][::-1])
            apart = all(
                max(abs(spot[0] - x), abs(spot[1] - y)) >= SIZES[role] + SIZES[other] + WALKWAY
                for other, (x, y) in others
            )
            if apart and self._can_build(role, spot):
                return spot
        return None

    def _open_way(self, ends: tuple, buildings: list) -> bool:
        """Whether the armies can still reach each other."""
        free = self.walkable.copy()
        for role, (x, y) in buildings:
            size = SIZES[role]
            free[int(y - size) : int(y + size), int(x - size) : int(x + size)] = False
        areas, _ = label(distance_transform_edt(np.pad(free, 1))[1:-1, 1:-1] > PASSAGE)
        here, there = (areas[int(y), int(x)] for x, y in ends)
        return bool(here) and here == there

    def _can_build(self, role: str, spot: tuple[float, float]) -> bool:
        (left, right), (bottom, top) = ((int(v - SIZES[role]), int(v + SIZES[role])) for v in spot)
        rows, columns = self.walkable.shape
        inside = left >= 0 and bottom >= 0 and right <= columns and top <= rows
        return inside and bool(self.buildable[bottom:top, left:right].all())

    def _same_level(self, spot: tuple[float, float]) -> np.ndarray:
        """Which cells are about as high as this spot."""
        return abs(self.height[tuple(self.cells.T)] - self.height[int(spot[1]), int(spot[0])]) < RAMP

    def _middle(self, cell: int) -> tuple[float, float]:
        y, x = self.cells[cell]
        return float(x) + 0.5, float(y) + 0.5


def _clusters(resources: list[tuple[str, float, float]], link: float = 8.5) -> list[np.ndarray]:
    """The resources of each base, as rows of (1 for a geyser, x, y). link: the largest gap within a base."""
    rows = np.array([(name == "geyser", x, y) for name, x, y in resources], dtype=float)
    if not len(rows):
        return []
    near = np.hypot(*(rows[:, None, 1:] - rows[None, :, 1:]).transpose(2, 0, 1)) <= link
    count, base = connected_components(near, directed=False)
    return [rows[base == i] for i in range(count) if (base == i).sum() >= 4]  # fewer only block a path
