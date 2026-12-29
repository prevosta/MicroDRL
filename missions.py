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


def known_to(model) -> tuple[str, ...]:
    """The kinds of missions that a model was taught, which its file keeps as `missions`. All others only know to attack."""
    return tuple(getattr(model, "missions", None) or ("attack",))


@dataclass(frozen=True)
class TurnBack:
    """When a commander calls all raiders back, once and for good. Without a limit he never does.

    after: seconds since the raiders first saw an enemy. share: of what those of ours are worth that still live. He calls them back when
    the defenders that they have seen so far, and did not see die, are worth more."""

    after: float | None = None
    share: float | None = None

    def why(self, seconds: float | None, ours: float, theirs: float) -> str | None:
        """What makes him call them back now, if anything. seconds: None as long as they saw no enemy."""
        if self.share is not None and theirs > self.share * ours:
            return "defenders"
        return "time" if self.after is not None and seconds is not None and seconds >= self.after else None
