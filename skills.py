"""When to use an ability, as rules by hand that know only the inputs of a unit: sieging, Lock On, healing,
repair, and what else a Medivac can do.

Like `lessons.stim`, each has an opinion only about its own ability, and says -1 on all else. See
.scratch/army-fights/training-proposals.md, sections 20 to 22."""
import numpy as np

import trade
from trade import _enemies, _unit
from terrain import DIRECTIONS
from view import AIMS, ALLIES, ATTACK_ENEMY, ATTACK_MOVE, ENEMIES, INPUTS, KEEP, STEPS, TREAT, USE

TOO_NEAR = 4.0  # cells. With an enemy nearer than this it is too late to siege
GONE = 2.0  # how far beyond its range the enemies must be before a Tank stops sieging. Else it would go back and forth
IN_FRONT = 0.5  # how much nearer to the enemy an ally must be to stand in front
FRINGE = 0.5  # share of the damage that reaches those next to the target
CLEAR = 2.0  # how far beyond an enemy's reach a unit stays while its lock holds
BEHIND = 3.0  # cells that a unit without a patient stays behind the middle of its group, seen from the enemy
CLOSE_BY = 4.0  # a patient within this needs no walk
FAR, LOST = 0.6, 0.3  # what a patient counts who needs a walk, or who dies before it helps
NEARLY_DEAD = 0.4  # share of its health below which an ally that is shot at is lifted out
COME_FOR = 4.0  # cells that a Medivac flies to lift one out
SAFE = 8.0  # with no enemy nearer than this it lets everyone out
BOOST, CARGO = USE + AIMS, USE + 2 * AIMS  # the first actions of a Medivac's second and third ability
AT_RISK = 0.5  # share of its health below which a healer leaves an enemy that can hit it
FOLLOW = 9.0  # with nobody nearer than this, a unit whose lock holds comes closer. The lock breaks at 15


def _allies(inputs, *names):
    return [inputs[:, [INPUTS.index(f"allies{k + 1}.{name}") for k in range(ALLIES)]] for name in names]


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


def heal(inputs, allowed):
    """For Medivacs: treat the ally within 8 with the most value to save, first those that are being shot at and can still be
    saved. Leave when hurt and in an enemy's reach. Otherwise stay behind the middle of the group."""
    leave = trade.step_away(inputs, allowed, _in_danger(inputs))
    patient = _patient(inputs, allowed, least=0)
    actions = np.where(leave >= 0, leave, np.where(patient >= 0, patient, _stay_behind(inputs, allowed)))
    return np.where(_is_medivac(inputs), actions, -1)


def _in_danger(inputs):
    """The enemies that can hit a healer which is hurt: [unit, enemy slot]."""
    there, gap, its_hit, reach = _enemies(inputs, "present", "distance", "its_hit", "reach")
    return (there > 0) & (its_hit > 0) & (gap < reach + 1) & (inputs[:, [INPUTS.index("unit.health_share")]] < AT_RISK)


def boost(inputs, allowed):
    """For Medivacs: fly faster to a patient that is out of reach, or away with someone inside or when hurt."""
    patient = _patient(inputs, allowed, least=0) - (USE + 1 + ENEMIES)
    x, y = _allies(inputs, "x", "y")
    distance = 10 * np.hypot(x, y)[np.arange(len(inputs)), np.maximum(patient, 0)]
    away = _in_danger(inputs).any(axis=1) | (_unit(inputs, "cargo")[:, 0] > 0) & ~_safe(inputs)
    use = _is_medivac(inputs) & allowed[:, BOOST] & (away | (patient >= 0) & (distance > CLOSE_BY))
    return np.where(use, BOOST, -1)


def carry(inputs, allowed):
    """For Medivacs: lift out the ally near that is worth most among those that are nearly dead and shot at, carry it away
    from the enemies, and let it out once none is near. Not when the Medivac itself is in danger. No opinion without anybody
    to lift out or inside."""
    there, x, y, share, cost, lost = _allies(inputs, "present", "x", "y", "health_share", "cost", "lost")
    first = CARGO + 1 + ENEMIES
    can = allowed[:, first : first + ALLIES] & (there > 0) & (share < NEARLY_DEAD) & (lost > 0) & (10 * np.hypot(x, y) <= COME_FOR)
    can &= ~_in_danger(inputs).any(axis=1, keepdims=True)
    lift = np.where(can.any(axis=1), first + np.where(can, cost, -1).argmax(axis=1), -1)

    loaded = _unit(inputs, "cargo")[:, 0] > 0
    away = trade.step_away(inputs, allowed, _enemies(inputs, "present")[0] > 0)
    out = np.where(allowed[:, CARGO], CARGO, KEEP)
    return np.where(_is_medivac(inputs), np.where(loaded, np.where(_safe(inputs) | (away < 0), out, away), lift), -1)


def _is_medivac(inputs):
    return _heals(inputs) & (_unit(inputs, "range")[:, 0] <= 0)


def _safe(inputs):
    there, gap = _enemies(inputs, "present", "distance")
    return ~((there > 0) & (gap < SAFE)).any(axis=1)


def repair(inputs, allowed):
    """For SCVs beside other units: repair the machine within 8 with the most value to save, if it is worth more than an SCV.
    Otherwise step away from enemies that come near, and stay behind the middle of the group. SCVs among themselves fight."""
    others = inputs[:, INPUTS.index("armies.group_cost")] * 1000 > inputs[:, INPUTS.index("armies.group_units")] * 20 * 50 + 1
    workers = _heals(inputs) & (inputs[:, INPUTS.index("unit.worker")] > 0) & others
    there, gap, its_hit, reach = _enemies(inputs, "present", "distance", "its_hit", "reach")
    leave = trade.step_away(inputs, allowed, (there > 0) & (its_hit > 0) & (gap < reach + CLEAR))
    patient = _patient(inputs, allowed, least=trade.WORKER)
    actions = np.where(patient >= 0, patient, np.where(leave >= 0, leave, _stay_behind(inputs, allowed)))
    return np.where(workers, actions, -1)


def _heals(inputs):
    return _ability(inputs, "heals") > 0


def _patient(inputs, allowed, least):
    """The action that treats the best ally among those that cost more than this, -1 without any."""
    there, x, y, share, health, cost, lost = _allies(inputs, "present", "x", "y", "health_share", "health", "cost", "lost")
    distance = 10 * np.hypot(x, y)
    first = USE + 1 + ENEMIES
    can = allowed[:, first : first + ALLIES] & (there > 0) & (distance <= TREAT + 1) & (cost * 500 > least)
    lost, health = lost * 30, health * 100  # in the last second
    gains = cost * (1 - share) * np.where(lost > 0, 2, 1) * np.where(lost >= health, LOST, 1) * np.where(distance > CLOSE_BY, FAR, 1)
    return np.where(can.any(axis=1), first + np.where(can, gains, -1).argmax(axis=1), -1)


def _stay_behind(inputs, allowed):
    """A step to the spot behind the middle of the group, or keep when it is near."""
    group, enemy = (10 * inputs[:, [INPUTS.index(f"armies.{army}_x"), INPUTS.index(f"armies.{army}_y")]] for army in ("group", "theirs"))
    seen = inputs[:, [INPUTS.index("armies.theirs_units")]] > 0
    back = group - enemy
    spot = group + seen * BEHIND * back / np.maximum(np.hypot(*back.T), 0.1)[:, None]
    can = allowed[:, STEPS : STEPS + 8]
    step = np.where(can, spot @ DIRECTIONS.T, -np.inf).argmax(axis=1)
    return np.where((np.hypot(*spot.T) > 2) & can.any(axis=1), STEPS + step, KEEP)
