"""When to use an ability, as rules by hand that know only the inputs of a unit: sieging and Lock On.

Like `lessons.stim`, each has an opinion only about its own ability, and says -1 on all else. See
.scratch/army-fights/training-proposals.md, section 20."""
import numpy as np

import trade
from trade import _allies, _enemies, _unit
from view import ATTACK_ENEMY, ATTACK_MOVE, ENEMIES, INPUTS, KEEP, USE

TOO_NEAR = 4.0  # cells. With an enemy nearer than this it is too late to siege
GONE = 2.0  # how far beyond its range the enemies must be before a Tank stops sieging. Else it would go back and forth
IN_FRONT = 0.5  # how much nearer to the enemy an ally must be to stand in front
FRINGE = 0.5  # share of the damage that reaches those next to the target
CLEAR = 2.0  # how far beyond an enemy's reach a unit stays while its lock holds
FOLLOW = 9.0  # with nobody nearer than this, a unit whose lock holds comes closer. The lock breaks at 15


def _ability(inputs, name, scale=1.0):
    return inputs[:, INPUTS.index(f"abilities1.{name}")] * scale


def siege(inputs, allowed, front=True):
    """Siege when enemies are within the range it gives and allies stand in front; leave it when nobody is left to shoot,
    because all are gone or too near. A sieged Tank shoots where it destroys most and hurts its friends least.

    front: False sieges without anybody in front."""
    actions = np.full(len(inputs), -1)
    there, x, y, gap, our_hit = _enemies(inputs, "present", "x", "y", "distance", "our_hit")
    changes, stands = _ability(inputs, "changes_form") > 0, _unit(inputs, "speed")[:, 0] <= 0
    targets = (there > 0) & (our_hit > 0)

    longer = _ability(inputs, "range", 10) > _unit(inputs, "range")[:, 0] + 0.5
    near = np.where(targets, gap, np.inf)
    first = near.argmin(axis=1)
    nearest = near.min(axis=1)
    can = allowed[:, USE] & changes & ~stands & longer & (nearest <= _ability(inputs, "range", 10)) & (nearest > TOO_NEAR)
    if front:
        i = np.arange(len(inputs))
        can &= _shielded(inputs, 10 * np.stack([x[i, first], y[i, first]], axis=1))
    actions[can] = USE

    least = inputs[:, [INPUTS.index("unit.nearest")]] * 10
    left = (targets & (gap >= least) & (gap <= _unit(inputs, "range") + GONE)).any(axis=1)
    sieged = changes & stands
    actions[sieged] = np.where(left | ~allowed[:, USE], _best_shot(inputs, allowed), USE)[sieged]
    changing = inputs[:, INPUTS.index("unit.changing")] > 0
    actions[changing] = KEEP  # nothing else is possible
    return actions


def _shielded(inputs, enemy):
    """If one of the nearest allies, or the middle of the group, is nearer to this enemy than the unit itself."""
    there, x, y = _allies(inputs, "present", "x", "y")
    to_go = np.hypot(*enemy.T)
    allies = np.hypot(enemy[:, [0]] - 10 * x, enemy[:, [1]] - 10 * y)
    middle = 10 * inputs[:, [INPUTS.index("armies.group_x"), INPUTS.index("armies.group_y")]]
    return ((there > 0) & (allies < to_go[:, None] - IN_FRONT)).any(axis=1) | (np.hypot(*(enemy - middle).T) < to_go - IN_FRONT)


def _best_shot(inputs, allowed):
    """The enemy whose place in the splash is worth most, less what it costs our own. Keep, so the game's choice, if none
    pays."""
    there, x, y, health, our_hit, cost = _enemies(inputs, "present", "x", "y", "health", "our_hit", "cost")
    friends, fx, fy, life, price = _allies(inputs, "present", "x", "y", "health", "cost")
    splash = inputs[:, [INPUTS.index("unit.splash")]][:, :, None] * 3
    own = inputs[:, [INPUTS.index("unit.hurts_friends")]] > 0

    def beside(x2, y2):  # [unit, target, other]
        return 10 * np.hypot(x[:, :, None] - x2[:, None], y[:, :, None] - y2[:, None]) <= splash

    direct = cost * np.minimum(our_hit / np.maximum(health, 1), 1)
    fringe = (there > 0) * cost * np.minimum(FRINGE * our_hit / np.maximum(health, 1), 1)
    others = beside(x, y) & ~np.eye(ENEMIES, dtype=bool)
    gains = direct + (others * fringe[:, None]).sum(axis=2)
    loss = (friends > 0) * price * 500 * np.minimum(FRINGE * our_hit.max(axis=1, keepdims=True) / np.maximum(life * 100, 1), 1)
    gains = gains - own * (beside(fx, fy) * loss[:, None]).sum(axis=2)
    gains = np.where(allowed[:, ATTACK_ENEMY : ATTACK_ENEMY + ENEMIES], gains, -np.inf)
    return np.where(gains.max(axis=1) > 0, ATTACK_ENEMY + gains.argmax(axis=1), KEEP)


def lock_on(inputs, allowed):
    """Lock on to the enemy in reach that is worth most, by what it costs and still would destroy. While the lock holds
    stay out of the enemies' reach, but come closer when they get far away."""
    there, gap, reach = _enemies(inputs, "present", "distance", "reach")
    # All of its damage, 400, does not fit in the input, which ends at 90. It is enough for almost anyone
    locks = (_ability(inputs, "at_unit") > 0) & (_ability(inputs, "duration") > 0) & (_ability(inputs, "damage") > 0)
    can = allowed[:, USE + 1 : USE + 1 + ENEMIES] & locks[:, None]
    best = np.where(can, trade.worth(inputs), -np.inf).argmax(axis=1)
    actions = np.where(can.any(axis=1), USE + 1 + best, -1)

    holds = locks & (_ability(inputs, "active") > 0)
    away = trade.step_away(inputs, allowed, (there > 0) & (gap < reach + CLEAR))
    far = np.where(there > 0, gap, np.inf).min(axis=1) > FOLLOW
    wait = np.where(far & allowed[:, ATTACK_MOVE], ATTACK_MOVE, KEEP)
    return np.where(holds, np.where(away >= 0, away, wait), actions)
