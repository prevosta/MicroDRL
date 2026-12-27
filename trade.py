"""Which enemy to shoot, and when a hurt unit leaves, to destroy as much value as possible for what we lose.

Rules by hand that know only the inputs of a unit. See .scratch/army-fights/training-proposals.md, section 19."""
import numpy as np

from terrain import DIRECTIONS
from view import ALLIES, ATTACK_ENEMY, ATTACK_MOVE, BLOCKS, ENEMIES, INPUTS, LAYOUT, STEPS

WORKER = 100.0  # what a worker counts, as in army_test.py
GOES_ON = 5.0  # seconds that an enemy would still fight if we let it live
BETTER = 1.2  # a unit leaves its target only for one that scores this much more
SLOW = 0.5  # cells a second, for units that stand
SPLASHED = 2.0  # allies this near to a unit are hurt with it by one that explodes

ENEMY = LAYOUT["enemies"][: len(LAYOUT["enemies"]) // ENEMIES]
ALLY = LAYOUT["allies"][: len(LAYOUT["allies"]) // ALLIES]
# From the inputs back to minerals and gas, health, cells and seconds
SCALE = {"cost": 500, "health": 100, "our_hit": 30, "its_hit": 30, "reach": 10, "distance": 10, "period": 20 / 16, "speed": 5, "attackers": 5,
         "area_damage": 30, "range": 10}


def _enemies(inputs, *names):
    block = inputs[:, BLOCKS["enemies"]].reshape(len(inputs), -1, len(ENEMY))
    return [block[:, :, ENEMY.index(name)] * SCALE.get(name, 1) for name in names]


def _allies(inputs, *names):
    block = inputs[:, BLOCKS["allies"]].reshape(len(inputs), -1, len(ALLY))
    return [block[:, :, ALLY.index(name)] for name in names]


def _unit(inputs, name):
    return inputs[:, [INPUTS.index(f"unit.{name}")]] * SCALE.get(name, 1)


def worth(inputs, value=True, danger=True, goes_on=GOES_ON, worker=WORKER):
    """[unit, enemy slot]: what killing that enemy is worth in minerals and gas.

    value: count what the enemy costs. danger: count what he would still destroy of ours. Allies at a target count as if
    they hit like the unit itself, and an enemy's damage is that against the unit itself."""
    cost, is_worker, gap, its_hit, reach, period, speed, burst = _enemies(
        inputs, "cost", "worker", "distance", "its_hit", "reach", "period", "speed", "area_damage")
    worth = np.where(is_worker > 0, worker, cost) if value else 0.0
    if danger:
        full = _unit(inputs, "health") / np.maximum(_unit(inputs, "health_share"), 1e-3)
        a_health = _unit(inputs, "cost") / np.maximum(full, 1.0)  # what one point of our health is worth
        arrives = np.maximum(gap - reach, 0) / np.maximum(speed, SLOW)
        shots = np.where(period > 0, its_hit / np.maximum(period, 0.1), 0) * np.maximum(goes_on - arrives, 0)
        there, x, y = _allies(inputs, "present", "x", "y")
        hurt = 1 + ((there > 0) & (np.hypot(x, y) * 10 < SPLASHED)).sum(axis=1, keepdims=True)
        worth = worth + a_health * np.where(burst > 0, burst * hurt * (arrives < goes_on), shots)
    return worth


def scores(inputs, **options):
    """[unit, enemy slot]: what killing that enemy is `worth`, for each second that it takes."""
    gap, health, our_hit, attackers = _enemies(inputs, "distance", "health", "our_hit", "attackers")
    volleys = np.ceil(health / np.maximum(our_hit * (1 + attackers), 1e-3))
    walk = np.maximum(gap - _unit(inputs, "range"), 0) / np.maximum(_unit(inputs, "speed"), SLOW)
    return worth(inputs, **options) / (np.maximum(volleys, 1) * np.maximum(_unit(inputs, "period"), 0.1) + walk)


def shoot_best(inputs, allowed, **options):
    """Attack the enemy in range with the best score, otherwise attack-move. A unit keeps its target unless another is
    clearly better, and leaves alone whom the next shots of the allies kill."""
    gap, health, our_hit, attackers, mine = _enemies(inputs, "distance", "health", "our_hit", "attackers", "our_target")
    can = allowed[:, ATTACK_ENEMY : ATTACK_ENEMY + gap.shape[1]] & (gap <= _unit(inputs, "range"))
    dying = (attackers * our_hit >= health) & (mine == 0)
    can = np.where((can & ~dying).any(axis=1, keepdims=True), can & ~dying, can)
    score = np.where(can, scores(inputs, **options) * np.where(mine > 0, BETTER, 1), -np.inf)
    return np.where(can.any(axis=1), ATTACK_ENEMY + score.argmax(axis=1), ATTACK_MOVE)


def pull_back(inputs, allowed):
    """A step away for a unit that the next two hits would kill, where that pays: no opinion, -1, otherwise.

    It pays if the enemy near it is no faster or reaches less far, so that it gets away, and at least two allies are near
    to fight on. Once nobody is near any more the unit has no reason to leave, and comes back."""
    there, gap, its_hit, reach, speed = _enemies(inputs, "present", "distance", "its_hit", "reach", "speed")
    near = (there > 0) & (its_hit > 0) & (gap < reach + 1)
    dying = _unit(inputs, "health")[:, 0] <= 2 * np.where(near, its_hit, 0).max(axis=1)
    escapes = ~near | (speed <= _unit(inputs, "speed")) | (reach < _unit(inputs, "range") - 0.5)
    others = (_allies(inputs, "present")[0] > 0).sum(axis=1) >= 2
    leaves = near.any(axis=1) & dying & escapes.all(axis=1) & others
    return step_away(inputs, allowed, near & leaves[:, None])


def step_away(inputs, allowed, threats):
    """A step away from these enemies, [unit, enemy slot]. The nearest count most. No opinion, -1, without any."""
    x, y = _enemies(inputs, "x", "y")
    actions = np.full(len(inputs), -1)
    for i in np.flatnonzero(threats.any(axis=1)):
        at = np.stack([x[i], y[i]])[:, threats[i]]
        away = -(at / np.maximum((at**2).sum(axis=0), 1e-6)).sum(axis=1)
        can = allowed[i, STEPS : STEPS + 8]
        if can.any():
            actions[i] = STEPS + np.where(can, DIRECTIONS @ away, -np.inf).argmax()
    return actions
