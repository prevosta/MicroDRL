"""Real maps without bases, and the places on them where two armies can meet."""
import bz2
import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

import mpyq
import numpy as np
from scipy.ndimage import distance_transform_edt
from scipy.sparse import coo_array
from scipy.sparse.csgraph import dijkstra

SCRIPT = "MapScript.galaxy"
BZIP2 = b"\x10"  # MPQ compression type
STEPS = {"bases": (b"MeleeInitResources();", b"MeleeInitUnits();", b"MeleeInitOptions();"), "ai": (b"MeleeInitAI();",)}

ROOM = 4.0  # free ground around the middle of an army at the start
WAY = (20.0, 27.0)  # length of the way between two armies: out of sight of each other, but near
CHOKE = 2.5  # a passage is a choke if its middle is nearer to a wall than this
RAMP = 1.0  # a height difference between two armies from which they are on different levels
KINDS = ("open", "choke", "ramp")


def without_bases(path: Path, ai: bool = False) -> bytes:
    """The map file's bytes, but games on it start empty and never end by themselves.

    ai: let the computer player of the game think. Otherwise it leaves its units alone."""
    archive = mpyq.MPQArchive(str(path))
    script = archive.read_file(SCRIPT)
    for step in STEPS["bases"] + (() if ai else STEPS["ai"]):
        if script.count(step) != 1:
            raise ValueError(f"{path.name} does not start its games as expected: {step.decode()}")
        script = script.replace(step, b" " * len(step))
    # The archive's indexes store file sizes, so blank comments out instead of removing them
    script = re.sub(rb"//[^\r\n]*", lambda match: b" " * len(match[0]), script)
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


class Ground:
    """Where units can walk on a map. Arrays are [y, x]."""

    def __init__(self, walkable: np.ndarray, height: np.ndarray):
        self.walkable, self.height = walkable, height
        self.room = distance_transform_edt(np.pad(walkable, 1))[1:-1, 1:-1]  # to the nearest wall
        self.cells = np.argwhere(walkable)  # [cell, (y, x)]
        self.graph = self._graph()

    @classmethod
    def of_game(cls, start_raw) -> "Ground":
        """start_raw: of the game info. Ask for it after an observation, as its pathing grid lacks minerals and rocks
        that were not seen yet."""
        size, area = start_raw.map_size, start_raw.playable_area
        walkable = np.unpackbits(np.frombuffer(start_raw.pathing_grid.data, np.uint8))[: size.x * size.y]
        inside = np.zeros((size.y, size.x), dtype=bool)
        inside[area.p0.y : area.p1.y, area.p0.x : area.p1.x] = True
        height = np.frombuffer(start_raw.terrain_height.data, np.uint8).reshape(size.y, size.x) / 8 - 16
        return cls(walkable.reshape(size.y, size.x).astype(bool) & inside, height)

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

    def _middle(self, cell: int) -> tuple[float, float]:
        y, x = self.cells[cell]
        return float(x) + 0.5, float(y) + 0.5
