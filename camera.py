"""Where the game's camera has to be to follow an army, and where things then are in the picture. Needs no game."""
import math
from dataclasses import dataclass

import cv2
import numpy as np
from scipy.sparse.csgraph import connected_components

# The game's camera: it looks at a point on the ground, tilted down, from some distance
PITCH = math.radians(56)
SLOPE = math.tan(math.radians(27.8 / 2))  # half the view's height, per unit of distance
# It refuses to look at points closer to the sides of the map than this, measured on four ladder maps. The micro arena
# allows 3 at the top and bottom. Rendering a wider view and cropping it does the rest.
CAMERA_INSET = np.array([12.0, 4.0])
MARGIN = 2.0  # game units to keep around the units
CLOSEST = 11.0  # nearest the view gets, in distance
SMOOTHING = 67  # frames the camera motion is averaged over
MAX_PIXELS = 1920 * 1080  # largest rendered frame: larger ones are sharper, but need more memory

TOGETHER = 8.0  # units closer than this, or linked by others in between, are in one group
REACH = 14.0  # groups closer to an enemy than this are fighting: a Tank shoots 13 far
STRAGGLERS = 0.2  # a group with less than this share of its army's value is not worth a wider view


@dataclass
class Layout:
    """The video, and where the fight goes in it."""

    size: tuple[int, int]
    middle: float = 0.52  # height of the center of the fight, as a share of the video's: the score is at the top
    room: float = 0.84  # height the units may use, as a share of the video's

    @property
    def aspect(self) -> float:
        return self.size[0] / self.size[1]


class Ground:
    """What the camera needs to know about a map."""

    def __init__(self, start_raw):
        """start_raw: of the game info that the game sends about its map."""
        size, area = start_raw.map_size, start_raw.playable_area
        self.lowest = np.array([area.p0.x, area.p0.y]) + CAMERA_INSET
        self.highest = np.array([area.p1.x, area.p1.y]) - CAMERA_INSET
        levels = np.frombuffer(start_raw.terrain_height.data, np.uint8).reshape(size.y, size.x)
        height = levels.astype(np.float32) / 8 - 16
        # The camera rises before it gets to a cliff. Measured on a ladder map: it follows the highest ground nearby,
        # blurred
        self.height = cv2.GaussianBlur(cv2.dilate(height, np.ones((5, 5))), (0, 0), 2.5)

    def under(self, points: np.ndarray) -> np.ndarray:
        """Points as [x, y], with the height that the camera has when it looks at them."""
        x, y = (points - 0.5).astype(np.float32).T  # the heights are those of the centers of cells
        # No picture may have more than 32,767 rows
        parts = [
            cv2.remap(self.height, x[i : i + 30_000], y[i : i + 30_000], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            for i in range(0, len(x), 30_000)
        ]
        return np.hstack([points, np.vstack(parts)])


def main_groups(positions: np.ndarray, sides: np.ndarray, values: np.ndarray) -> np.ndarray:
    """Which units the view follows: the groups that fight. While no large ones do, the largest group of each army and
    others that are not just stragglers.

    positions: [unit, coordinate]. sides, values: of each unit."""
    spots = positions[:, :2]
    gaps = np.hypot(*(spots[:, None] - spots[None]).transpose(2, 0, 1))
    enemies = sides[:, None] != sides[None]
    count, group = connected_components((gaps < TOGETHER) & ~enemies, directed=False)
    worth = np.bincount(group, values, count)
    fighting = np.bincount(group, ((gaps < REACH) & enemies).any(axis=1), count) > 0
    large, largest = np.zeros((2, count), dtype=bool)
    for side in np.unique(sides):
        army = np.unique(group[sides == side])
        large[army] = worth[army] >= STRAGGLERS * worth[army].sum()
        largest[army] = worth[army] == worth[army].max()
    fight = fighting & large
    # Reinforcements that are still far away must not pull the view off the fight
    if len(np.unique(sides[fight[group]])) == 2:
        return fight[group]
    return (large | largest)[group]


def smooth(values: np.ndarray) -> np.ndarray:
    """Average each column over time, with soft ends so that motion starts and stops gently."""
    half = SMOOTHING // 2
    window = np.hanning(SMOOTHING + 2)[1:-1]
    padded = np.pad(values, ((half, half), (0, 0)), mode="edge")
    return np.stack([np.convolve(column, window / window.sum(), "valid") for column in padded.T], axis=1)


def relative(points: np.ndarray, target: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Where points are when the camera looks at a target on the ground: right, up, and extra distance from it."""
    x, y, z = np.moveaxis(points - target, -1, 0)
    return x, y * math.sin(PITCH) + z * math.cos(PITCH), y * math.cos(PITCH) - z * math.sin(PITCH)


def plan_view(frames: list[np.ndarray], layout: Layout, ground: Ground) -> tuple[np.ndarray, np.ndarray]:
    """The point to look at and the distance to look from, for every frame.

    frames: the places of the units to show, as [unit, coordinate]."""
    # Units die, so repeat one where some are missing: that does not change the view
    most = max(map(len, frames))
    positions = np.stack([np.vstack([points, np.repeat(points[:1], most - len(points), axis=0)]) for points in frames])
    targets = ground.under(smooth((positions.min(axis=1) + positions.max(axis=1))[:, :2] / 2))
    right, up, away = relative(positions, targets[:, None])
    wide = (np.abs(right) + MARGIN) / (SLOPE * layout.aspect) - away
    high = (np.abs(up) + MARGIN) / (SLOPE * layout.room) - away
    needed = np.maximum(np.maximum(wide, high).max(axis=1), CLOSEST)
    # The highest need nearby, then its average, is never less than the need itself
    padded = np.pad(needed, SMOOTHING // 2, mode="edge")
    highest = np.lib.stride_tricks.sliding_window_view(padded, SMOOTHING).max(axis=1)
    return targets, smooth(highest[:, None])[:, 0]


def plan_camera(targets, distances, layout: Layout, ground: Ground, rendered_aspect: float) -> tuple[np.ndarray, np.ndarray]:
    """The game camera that shows all of the wanted view: the same one, or further away near the sides of the map."""
    above, below = 2 * layout.middle, 2 * (1 - layout.middle)  # what to show around the targets, 1 is half the height
    centers = targets[:, :2] + np.outer(distances * (above - 1) * SLOPE / math.sin(PITCH), [0, 1])
    cameras = ground.under(np.clip(centers, ground.lowest, ground.highest))
    right, up, away = relative(targets, cameras)
    wide = (np.abs(right) / SLOPE + distances * layout.aspect) / rendered_aspect
    high = np.maximum(distances * above + up / SLOPE, distances * below - up / SLOPE)
    return cameras, np.maximum(wide, high) - away


def render_size(targets, distances, layout: Layout, ground: Ground) -> tuple[int, int]:
    """The size, and shape, of the game's picture that gives the sharpest video."""
    options = []
    for shape in {layout.aspect, 1.0, 16 / 9}:
        _, camera_distances = plan_camera(targets, distances, layout, ground, shape)
        zoom = max(1.0, (camera_distances / distances).max())
        height = min(layout.size[1] * zoom, math.sqrt(MAX_PIXELS / shape))
        options.append((height / zoom, -height * height * shape, shape, height))
    _, _, shape, height = max(options)  # sharpest, then smallest
    # The game pads rows to a multiple of 4 pixels
    return math.ceil(height * shape / 4) * 4, math.ceil(height / 4) * 4


class View:
    """Cuts the wanted view out of a rendered frame, and knows where things are in it."""

    def __init__(self, target, distance, camera, camera_distance, rendered: tuple[int, int], layout: Layout):
        self.camera, self.camera_distance, self.rendered = camera, camera_distance, rendered
        self.size = size = layout.size
        self.unit = size[1] / 2 / SLOPE / distance  # pixels per game unit
        x, y, depth = self._project(target)
        self.scale = size[1] / rendered[1] * depth / distance
        self.offset = np.array(size) * [0.5, layout.middle] - self.scale * np.array([x, y])

    def _project(self, point: np.ndarray) -> tuple[float, float, float]:
        right, up, away = relative(point, self.camera)
        depth = self.camera_distance + away
        focal = self.rendered[1] / 2 / SLOPE
        return self.rendered[0] / 2 + focal * right / depth, self.rendered[1] / 2 - focal * up / depth, depth

    def crop(self, image: np.ndarray) -> np.ndarray:
        # Pixel centers are at half pixels
        x, y = self.offset + (self.scale - 1) / 2
        matrix = np.array([[self.scale, 0, x], [0, self.scale, y]])
        flags = cv2.INTER_CUBIC if self.scale > 0.6 else cv2.INTER_AREA
        return cv2.warpAffine(image, matrix, self.size, flags=flags, borderMode=cv2.BORDER_REPLICATE)

    def place(self, point: np.ndarray) -> np.ndarray:
        """Where a point of the game is in the video."""
        x, y, _ = self._project(point)
        return self.scale * np.array([x, y]) + self.offset
