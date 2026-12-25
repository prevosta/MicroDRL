"""What units have to know about the ground: walls, heights, chokes, and the ways to a place. Points are [unit, (x, y)]."""
import math
from dataclasses import dataclass

import numpy as np
from scipy.ndimage import distance_transform_edt
from scipy.sparse.csgraph import dijkstra

from battlefield import Ground

ANGLES = np.arange(8) * math.pi / 4  # the 8 directions: east, then counterclockwise
DIRECTIONS = np.stack([np.cos(ANGLES), np.sin(ANGLES)], axis=1)  # [direction, (x, y)]
CELLS = np.round(DIRECTIONS).astype(int)  # to the neighboring cell
STRIDES = np.hypot(*CELLS.T)  # how far that is

LOOK = 15.0  # how far units look for walls. Passages that are wider than this count as open ground
AHEAD = 30  # cells of the way that are searched for chokes
NO_WAY = 50.0  # added to the straight distance when a place cannot be reached on foot
STALE = 1.5  # a place may move this far before its ways are worked out again
SAMPLES = 48  # points that are checked on a straight line. Longer lines count as blocked


@dataclass
class Ways:
    """The shortest ways on foot from everywhere to a place. Arrays are by cell of the ground."""

    place: np.ndarray
    end: int
    limit: float
    length: np.ndarray
    next: np.ndarray  # cell on the way


@dataclass
class Path:
    """The ways of some units to a place, by unit."""

    length: np.ndarray
    direction: np.ndarray  # [unit, (x, y)], of length 1, or 0 at the place
    narrowest: np.ndarray  # width of the narrowest passage ahead
    narrowest_at: np.ndarray  # how far that is


class Terrain:
    def __init__(self, ground: Ground):
        self.walkable, self.height = ground.walkable, ground.height
        self.cells = ground.cells[:, ::-1]  # [cell, (x, y)]
        self.number = np.full(self.walkable.shape, -1)
        self.number[self.walkable] = np.arange(len(self.cells))
        self.graph = (ground.graph + ground.graph.T).tocsr()
        # For places units cannot stand on, such as the face of a cliff
        self.nearest = distance_transform_edt(~self.walkable, return_distances=False, return_indices=True)
        self.free = self._free()
        across = STRIDES[:4, None, None] * (self.free[:4] + self.free[4:] - 1)
        self.width = np.clip(across.min(axis=0), 0, LOOK)
        self.ways = []  # the latest

    def _free(self) -> np.ndarray:
        """How many cells in a row are walkable, counting the first: [direction, y, x]."""
        rows, columns = self.walkable.shape
        free = np.empty((8, rows, columns), dtype=np.int16)
        for i, (dx, dy) in enumerate(CELLS):
            count = math.ceil(LOOK / STRIDES[i])
            padded = np.pad(self.walkable, count)
            line = self.walkable.copy()
            free[i] = line
            for k in range(1, count):
                top, left = count + k * dy, count + k * dx
                line &= padded[top : top + rows, left : left + columns]
                free[i] += line
        return free

    def _cell(self, points: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """The rows and columns of the cells at these points, or the nearest ones on the map."""
        rows, columns = self.walkable.shape
        x, y = np.floor(points[..., 0]).astype(int), np.floor(points[..., 1]).astype(int)
        return np.minimum(np.maximum(y, 0), rows - 1), np.minimum(np.maximum(x, 0), columns - 1)  # faster than clip

    def level(self, points: np.ndarray) -> np.ndarray:
        """The height of the ground."""
        return self.height[self._cell(points)]

    def walls(self, points: np.ndarray) -> np.ndarray:
        """The distance to the nearest wall: [unit, direction]. Units can stand a bit beyond the edge of what the map calls
        walkable. They look from the nearest walkable cell, or they would see walls all around."""
        y, x = self._on_foot(points)
        off_center = np.stack([x + 0.5, y + 0.5], axis=1) - points
        distance = (self.free[:, y, x].T - 0.5) * STRIDES + off_center @ DIRECTIONS.T
        return np.clip(distance, 0, LOOK)

    def widths(self, points: np.ndarray) -> np.ndarray:
        """How wide the passage is in which each unit stands."""
        return self.width[self._on_foot(points)]

    def _on_foot(self, points: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """The rows and columns of the nearest walkable cells."""
        y, x = self._cell(points)
        return self.nearest[0][y, x], self.nearest[1][y, x]

    def path(self, points: np.ndarray, place: tuple[float, float]) -> Path:
        place = np.array(place, dtype=float)
        straight = np.hypot(*(place - points).T)
        here = self.number[self._on_foot(points)]
        ways = self._ways(place, here, straight.max(initial=0))
        reached = np.isfinite(ways.length[here])

        steps = np.empty((AHEAD, len(points)), dtype=int)  # cells on the way
        steps[0] = here
        for k in range(1, AHEAD):
            steps[k] = ways.next[steps[k - 1]]
        widths = self.width[self.cells[steps, 1], self.cells[steps, 0]]
        choke, unit = widths.argmin(axis=0), np.arange(len(points))
        narrowest = widths[choke, unit]
        narrowest_at = np.where(reached, ways.length[here], 0) - np.where(reached, ways.length[steps[choke, unit]], 0)

        # Go straight to the farthest point of the way that is in a clear line, as the way from cell to cell bends
        goal = place if self.walkable[self._cell(place)] else self.cells[ways.end] + 0.5
        stops = np.concatenate([self.cells[steps[[2, 5, 9, 15, AHEAD - 1]]] + 0.5, np.tile(goal, (1, len(points), 1))])
        left = np.concatenate([ways.length[steps[[2, 5, 9, 15, AHEAD - 1]]], np.zeros((1, len(points)))])
        clear = self._clear(points, stops)
        clear[0] = True
        best = len(stops) - 1 - clear[::-1].argmax(axis=0)
        offset = stops[best, unit] - points
        distance = np.hypot(*offset.T)
        length = np.where(reached, distance + left[best, unit], straight + NO_WAY)
        return Path(length, offset / np.maximum(distance, 0.1)[:, None], narrowest, narrowest_at)

    def _clear(self, points: np.ndarray, stops: np.ndarray) -> np.ndarray:
        """Whether the straight lines from the units to their stops are walkable: [stop, unit]. The first bit of a line
        does not count, as a unit can stand on the edge of a wall."""
        along = np.linspace(0, 1, SAMPLES)[1:, None, None, None]
        line = points + (stops - points) * along
        near = np.hypot(*np.moveaxis(line - points, -1, 0)) < 1
        short = np.hypot(*np.moveaxis(stops - points, -1, 0)) < SAMPLES
        return (self.walkable[self._cell(line)] | near).all(axis=0) & short

    def _ways(self, place: np.ndarray, cells: np.ndarray, straight: float) -> Ways:
        """The ways to a place, long enough for units on these cells if there are any."""
        for ways in self.ways:
            if np.hypot(*(ways.place - place)) <= STALE:
                if ways.limit == np.inf or np.isfinite(ways.length[cells]).all():
                    return ways
        row, column = self._on_foot(place)
        end = int(self.number[row, column])
        for limit in (1.3 * straight + 10, np.inf):  # looking at a part of the map is much faster
            length, before = dijkstra(self.graph, indices=end, limit=limit, return_predecessors=True)
            if np.isfinite(length[cells]).all():
                break
        ways = Ways(place, end, limit, length, np.where(before < 0, np.arange(len(before)), before))
        self.ways = [ways, *self.ways[:7]]
        return ways
