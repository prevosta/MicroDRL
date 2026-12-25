"""What our units are told to do and where, and the script that decides it: the first commander."""
import math
from dataclasses import dataclass

KINDS = ("attack", "defend", "retreat", "raid")


@dataclass(frozen=True)
class Mission:
    kind: str
    place: tuple[float, float]
    radius: float


def attack_the_enemy(theirs: list) -> Mission:
    """Attack where the enemy army is. theirs: raw units, at least one."""
    x, y = (sum(getattr(u.pos, axis) for u in theirs) / len(theirs) for axis in "xy")
    return Mission("attack", (x, y), max(math.hypot(u.pos.x - x, u.pos.y - y) + u.radius for u in theirs))
