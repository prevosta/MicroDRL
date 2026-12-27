"""What our units are told to do and where, and the script that decides it: the first commander."""
import math
from dataclasses import dataclass

KINDS = ("attack", "defend", "retreat", "raid")
# With these, a unit that knows of no enemy goes and looks for him (skills.advance). A raid is one, as workers and buildings do
# not come to us. Who defends waits, as his line is worth more than a walk, and who retreats is not to look for a fight
GO_TO_THE_ENEMY = ("attack", "raid")


@dataclass(frozen=True)
class Mission:
    kind: str
    place: tuple[float, float]
    radius: float


def defend(place: tuple[float, float]) -> Mission:
    """Hold the ground around the spot where our army starts. It never moves, so it tells nothing about the enemy."""
    return Mission("defend", place, 8.0)


def attack_the_enemy(theirs: list) -> Mission:
    """Attack where the enemy army is. theirs: raw units, at least one."""
    x, y = (sum(getattr(u.pos, axis) for u in theirs) / len(theirs) for axis in "xy")
    return Mission("attack", (x, y), max(math.hypot(u.pos.x - x, u.pos.y - y) + u.radius for u in theirs))
