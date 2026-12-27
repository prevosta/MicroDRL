"""The kiting rule that goes on when no enemy is known, for mirror_fight.py and hidden_map.py."""
import numpy as np

from lessons import RULES, kite
from view import ATTACK_MOVE, ATTACK_PLACE


def advance(inputs, allowed):
    """The kiting rule, but it goes to the mission's place when no enemy is known. `kite` then picks an attack-move, which needs
    a known enemy, so its units get no order."""
    actions = np.array(kite(inputs, allowed))
    return np.where((actions == ATTACK_MOVE) & ~allowed[:, ATTACK_MOVE], ATTACK_PLACE, actions)


RULES["advance"] = advance
