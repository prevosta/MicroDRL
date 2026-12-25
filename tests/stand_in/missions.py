"""Stand-in with the shape of the real missions.py."""
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Mission:
    kind: str
    place: tuple[float, float]
    radius: float


def attack_the_enemy(theirs: list) -> Mission:
    spots = np.array([(u.pos.x, u.pos.y) for u in theirs])
    center = spots.mean(axis=0)
    return Mission("attack", tuple(center), float(np.hypot(*(spots - center).T).max() + 1))
