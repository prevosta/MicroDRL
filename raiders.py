"""Units that a commander sends on a raid: they play the rule `raid`, which is written by hand, and he calls them back once the defenders
that they saw are worth more than they are. All other units go on with the model. Who raids, where and when is not decided here.

The raid test uses the same order: .scratch/army-fights/raids.md."""
import numpy as np

import skills
from lessons import RULES
from missions import Mission, TurnBack
from sight import visible
from view import INPUTS

SECOND = 22.4  # game frames, at the speed of ladder games
THERE = 8.0  # cells from the middle of the mineral line in which a raider has been there. It is also the area of the mission
HOME = 3.0  # cells around where the raiders started, to where they go back when they are called
CREW = 4 * 50  # what the 4 Marines in a Bunker are worth. Nobody sees who is in it
ORDER = TurnBack(share=1.0)


class Recall:
    """When the raiders of one raid are called back. It knows only the enemies that they saw."""

    def __init__(self, turn_back: TurnBack = ORDER):
        self.turn_back = turn_back
        self.first = None  # the frame at which they first saw an enemy
        self.known = {}  # what the defenders are worth that they saw and did not see die, by tag

    def look(self, frame: int, ours: int, defenders: dict[int, int], enemy_in_sight: bool, dead: set) -> dict | None:
        """Why they are called back now, None if they are not. ours: what the living raiders are worth. defenders: in sight, and what each
        is worth. dead: tags of who died since the last look."""
        if enemy_in_sight and self.first is None:
            self.first = frame
        self.known = {tag: worth for tag, worth in (self.known | defenders).items() if tag not in dead}
        after, theirs = None if self.first is None else frame - self.first, sum(self.known.values())
        why = self.turn_back.why(None if after is None else after / SECOND, ours, theirs)
        return {"why": why, "after": after, "ours": ours, "theirs": theirs} if why else None


class Raiders:
    """Some of our units on one raid. `told` is their mission: the raid, and to retreat once they are called back, for good."""

    def __init__(self, tags, place: tuple[float, float], home: tuple[float, float], turn_back: TurnBack = ORDER):
        """place: the middle of a mineral line. home: to where they go back."""
        self.tags, self.recall, self.called = frozenset(tags), Recall(turn_back), None
        self.told, self.home = Mission("raid", place, THERE), Mission("retreat", home, HOME)

    def look(self, frame: int, ours: list, enemies: list, dead: set, kinds: dict, terrain):
        """Before every decision. ours, enemies: raw units and buildings, of which only those count that a raider sees. kinds, terrain: of the
        View."""
        ours = [u for u in ours if u.tag in self.tags]
        if self.called or not ours:
            return
        seen = [u for u, s in zip(enemies, visible(ours, enemies, kinds, terrain)) if s] if enemies else []
        worth = {u.tag: kinds[u.unit_type].cost + CREW * kinds[u.unit_type].is_bunker for u in seen if defends(kinds[u.unit_type])}
        self.called = self.recall.look(frame, sum(kinds[u.unit_type].cost for u in ours), worth, bool(seen), dead)
        if self.called:
            self.told = self.home


def defends(kind) -> bool:
    return not kind.worker and bool(kind.weapons)


def are_raiders(inputs: np.ndarray) -> np.ndarray:
    """Which units have the mission to raid or to retreat."""
    return inputs[:, [INPUTS.index("mission.raid"), INPUTS.index("mission.retreat")]].max(axis=1) > 0


def by_the_rule(actions: np.ndarray, inputs: np.ndarray, allowed: np.ndarray) -> np.ndarray:
    """The actions, but units on a raid do what the rule says, and walk back when they are called. inputs: with the missions that the units
    have."""
    actions, raiders = np.array(actions), np.flatnonzero(are_raiders(inputs))
    if len(raiders):
        inputs, allowed = inputs[raiders], allowed[raiders]
        back = skills.go_back(inputs, allowed)
        actions[raiders] = np.where(back >= 0, back, RULES["raid"](inputs, allowed))
    return actions
