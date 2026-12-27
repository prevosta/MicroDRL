"""Hides enemies that our units could not see in a real game, while the game itself shows the whole map.

Only the policy is kept from knowing them: scripts, rewards and results still use everything. Why, and how well the rule
matches the game's own fog, is in .scratch/army-fights/inputs-and-actions.md, "Fog"."""
import numpy as np

from missions import Mission, attack_the_enemy

SELF, ENEMY = 1, 4  # raw_pb2.Alliance
VISIBLE = 1  # raw_pb2.DisplayType
MARGIN = 0.6  # units see this much farther than their sight range
CLIFF = 1.4  # ground that is this much higher than a unit cannot be seen by it, unless it flies


class Sight:
    """What our side sees, and what the commander knows from it. One for each fight."""

    def __init__(self, theirs: list, hidden_map: bool = False):
        """theirs: the enemy army where it starts, which we are told once. hidden_map: the game itself hides enemies, so
        what it shows is what we see."""
        self.hidden_map = hidden_map
        self.mission = attack_the_enemy(theirs)
        self.buildings = set()  # those we have seen, which stay known

    def look(self, units, kinds: dict, terrain) -> tuple[frozenset[int], Mission]:
        """The tags of the enemies that are out of sight, and the mission. units: all raw units of the game.

        The mission is to attack where the visible enemies are, or else where we last knew some."""
        ours, enemies = ([u for u in units if u.alliance == side] for side in (SELF, ENEMY))
        seen = (np.array([u.display_type == VISIBLE for u in enemies], dtype=bool) if self.hidden_map
                else visible(ours, enemies, kinds, terrain))
        self.buildings |= {u.tag for u, s in zip(enemies, seen) if s and kinds[u.unit_type].building}
        army = [u for u, s in zip(enemies, seen) if s and not kinds[u.unit_type].building]
        if army:
            self.mission = attack_the_enemy(army)
        hidden = frozenset(u.tag for u, s in zip(enemies, seen) if not s and u.tag not in self.buildings)
        return hidden, self.mission


def visible(ours: list, enemies: list, kinds: dict, terrain) -> np.ndarray:
    """Whether one of our units sees each enemy."""
    here, there = (np.array([(u.pos.x, u.pos.y) for u in side]).reshape(-1, 2) for side in (ours, enemies))
    gaps = np.hypot(*(there[None] - here[:, None]).transpose(2, 0, 1))
    reach = np.array([kinds[u.unit_type].sight for u in ours]) + MARGIN
    high = terrain.level(there)[None] - terrain.level(here)[:, None] > CLIFF
    flying, floating = (np.array([u.is_flying for u in side], dtype=bool) for side in (ours, enemies))
    return ((gaps <= reach[:, None]) & (~high | flying[:, None] | floating)).any(axis=0)
