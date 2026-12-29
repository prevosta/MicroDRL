"""When to use an ability, as rules by hand that know only the inputs of a unit: sieging, Lock On, healing,
repair, what else a Medivac can do, Widow Mines, Snipe and EMP.

Like `lessons.stim`, each has an opinion only about its own ability, and says -1 on all else. See
.scratch/army-fights/training-proposals.md, sections 20 to 24."""
import numpy as np

import trade
from trade import _enemies, _unit
from missions import GO_TO_THE_ENEMY
from terrain import DIRECTIONS
from view import AIMS, ALLIES, ATTACK_ENEMY, ATTACK_MOVE, ATTACK_PLACE, ENEMIES, INPUTS, KEEP, MOVE_PLACE, STEPS, TREAT, USE

TOO_NEAR = 4.0  # cells. With an enemy nearer than this it is too late to siege
GONE = 2.0  # how far beyond its range the enemies must be before a Tank stops sieging. Else it would go back and forth
UNDER = 2.0  # who reaches less far than this comes to where a sieged Tank can not shoot
IN_FRONT = 0.5  # how much nearer to the enemy an ally must be to stand in front
FRINGE = 0.5  # share of the damage that reaches those next to the target
CLEAR = 2.0  # how far beyond an enemy's reach a unit stays while its lock holds
BEHIND = 3.0  # cells that a unit without a patient stays behind the middle of its group, seen from the enemy
CLOSE_BY = 4.0  # a patient within this needs no walk
MINE_REACH, MINE_HIT, MINE_BESIDE = 5.0, 125.0, 40.0
MINE_READY = 8.0  # cells that an enemy walks in the 53 frames until a Mine is burrowed
SNIPE_HIT, SNIPE_WORTH = 130.0, 75.0  # the value it has to destroy
EMP_TAKES, EMP_WORTH = 100.0, 150.0  # shields, of one and of all together
FAR, LOST = 0.6, 0.3  # what a patient counts who needs a walk, or who dies before it helps
NEARLY_DEAD = 0.4  # share of its health below which an ally that is shot at is lifted out
COME_FOR = 4.0  # cells that a Medivac flies to lift one out
SAFE = 8.0  # with no enemy nearer than this it lets everyone out
BOOST, CARGO = USE + AIMS, USE + 2 * AIMS  # the first actions of a Medivac's second and third ability
AT_RISK = 0.5  # share of its health below which a healer leaves an enemy that can hit it
HURT = 0.4  # share of its health below which a raider leaves
BESIDE = 6.0  # cells within which allies count as with it
BY_WORKERS = 0.5  # how much a step toward the workers counts, next to one away from the defenders
FOLLOW = 9.0  # with nobody nearer than this, a unit whose lock holds comes closer. Alone it loses sight of the
# target, and with it the lock, at about 10.6 in a real game. In our fights, where the map is revealed, only at 15


def _allies(inputs, *names):
    return [inputs[:, [INPUTS.index(f"allies{k + 1}.{name}") for k in range(ALLIES)]] for name in names]


def _ability(inputs, name, scale=1.0, slot=1):
    return inputs[:, INPUTS.index(f"abilities{slot}.{name}")] * scale


def siege(inputs, allowed, front=True, many=1, time=0.0):
    """Siege when enemies are within the range it gives and allies stand in front; leave it when nobody is left to shoot,
    because all are gone or too near. A sieged Tank shoots where it destroys most and hurts its friends least.

    front: False sieges without anybody in front. many: how many of the nearest enemies it must be able to hit, as a sieged
    Tank gains by hitting several at once, and going there and back costs it several shots. time: it does not siege if an
    enemy that fights under its least range would be there within so many seconds."""
    actions = np.full(len(inputs), -1)
    there, x, y, gap, our_hit = _enemies(inputs, "present", "x", "y", "distance", "our_hit")
    changes, stands = _changes(inputs) & (_unit(inputs, "range")[:, 0] > 0), _unit(inputs, "speed")[:, 0] <= 0
    targets = (there > 0) & (our_hit > 0)

    # Hellbats, too, reach further in their other form, but only a sieged Tank has a circle
    longer = (_ability(inputs, "range", 10) > _unit(inputs, "range")[:, 0] + 0.5) & (_ability(inputs, "radius") > 0)
    near = np.where(targets, gap, np.inf)
    first = near.argmin(axis=1)
    nearest = near.min(axis=1)
    can = allowed[:, USE] & changes & ~stands & longer & (nearest <= _ability(inputs, "range", 10)) & (nearest > TOO_NEAR)
    if front:
        i = np.arange(len(inputs))
        can &= _shielded(inputs, 10 * np.stack([x[i, first], y[i, first]], axis=1))
    if many > 1:
        can &= targets.sum(axis=1) >= many
    if time:
        speed, reach, vx, vy = _enemies(inputs, "speed", "reach", "velocity_x", "velocity_y")
        fastest = np.maximum(np.maximum(speed, 5 * np.hypot(vx, vy)), 0.1)  # with an upgrade it is faster than the game's data say
        soon = targets & (reach < UNDER) & (gap - reach < time * fastest)
        can &= ~soon.any(axis=1)
    actions[can] = USE

    least = inputs[:, [INPUTS.index("unit.nearest")]] * 10
    left = (targets & (gap >= least) & (gap <= _unit(inputs, "range") + GONE)).any(axis=1)
    sieged = changes & stands
    actions[sieged] = np.where(left | ~allowed[:, USE], _best_shot(inputs, allowed), USE)[sieged]
    changing = inputs[:, INPUTS.index("unit.changing")] > 0
    actions[changing & (_unit(inputs, "range")[:, 0] > 0)] = KEEP  # nothing else is possible
    return actions


def _changes(inputs):
    return _ability(inputs, "changes_form") > 0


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
    our_hit = _enemies(inputs, "our_hit")[0]
    own = inputs[:, [INPUTS.index("unit.hurts_friends")]] > 0
    gains = _worth_of_circle(inputs, our_hit, FRINGE * our_hit, inputs[:, [INPUTS.index("unit.splash")]] * 3,
                             own * FRINGE * our_hit.max(axis=1, keepdims=True))
    gains = np.where(allowed[:, ATTACK_ENEMY : ATTACK_ENEMY + ENEMIES], gains, -np.inf)
    return np.where(gains.max(axis=1) > 0, ATTACK_ENEMY + gains.argmax(axis=1), KEEP)


def _worth_of_circle(inputs, hit, beside, radius, friends_lose):
    """[unit, enemy slot]: the value of the health that a hit on this enemy takes there and around it, less what our own
    lose. hit, beside: the damage to each enemy as the target and as one next to it. friends_lose: that of each ally."""
    there, x, y, health, cost = _enemies(inputs, "present", "x", "y", "health", "cost")
    friends, fx, fy, life, price = _allies(inputs, "present", "x", "y", "health", "cost")

    def near(x2, y2):  # [unit, target, other]
        return 10 * np.hypot(x[:, :, None] - x2[:, None], y[:, :, None] - y2[:, None]) <= np.reshape(radius, (-1, 1, 1))

    direct = cost * np.minimum(hit / np.maximum(health, 1), 1)
    fringe = (there > 0) * cost * np.minimum(beside / np.maximum(health, 1), 1)
    others = near(x, y) & ~np.eye(ENEMIES, dtype=bool)
    loss = (friends > 0) * price * 500 * np.minimum(friends_lose / np.maximum(life * 100, 1), 1)
    return direct + (others * fringe[:, None]).sum(axis=2) - (near(fx, fy) * loss[:, None]).sum(axis=2)


def lock_on(inputs, allowed):
    """Lock on to the enemy in reach that is worth most, by what it costs and still would destroy. While the lock holds
    stay out of the enemies' reach, but come closer when they get far away."""
    there, gap, reach = _enemies(inputs, "present", "distance", "reach")
    # All of its damage, 500, does not fit in the input, which ends at 90. It is enough for almost anyone
    locks = (_ability(inputs, "energy") <= 0) & (_ability(inputs, "at_unit") > 0) & (_ability(inputs, "duration") > 0) & (_ability(inputs, "damage") > 0)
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


def let_heal(inputs, allowed):
    """For Medivacs that the game lets heal by themselves: move as `heal` does, and stand still where it would treat somebody, as a
    step would end the healing. The choice of whom to heal gained nothing: .scratch/army-fights/training-proposals.md, section 21."""
    actions = heal(inputs, allowed)
    return np.where(actions >= USE, KEEP, actions)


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
    return _heals(inputs) & (_unit(inputs, "range")[:, 0] <= 0) & (inputs[:, INPUTS.index("unit.worker")] <= 0)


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


def mine(inputs, allowed):
    """For Widow Mines: burrow when an enemy will be in range about when that is over, and shoot where most value dies, less
    what it costs our own. Come up when nobody is near, and go on with the army."""
    mines = _changes(inputs) & (_unit(inputs, "range")[:, 0] <= 0)
    there, x, y, gap = _enemies(inputs, "present", "x", "y", "distance")
    nearest = np.where(there > 0, gap, np.inf).min(axis=1)
    first = np.where(there > 0, gap, np.inf).argmin(axis=1)
    i, stands = np.arange(len(inputs)), _unit(inputs, "speed")[:, 0] <= 0

    toward = np.stack([x[i, first], y[i, first]], axis=1) @ DIRECTIONS.T
    can = allowed[:, STEPS : STEPS + 8]
    step = np.where(can.any(axis=1), STEPS + np.where(can, toward, -np.inf).argmax(axis=1), KEEP)
    walk = np.where(np.isfinite(nearest), step, np.where(allowed[:, MOVE_PLACE], MOVE_PLACE, KEEP))
    above = np.where((nearest <= MINE_REACH + MINE_READY) & allowed[:, USE], USE, walk)

    shots = USE + AIMS + 1
    gains = _worth_of_circle(inputs, np.full(gap.shape, MINE_HIT), np.full(gap.shape, MINE_BESIDE), np.full(len(inputs), 1.75),
                             np.full((len(inputs), 1), MINE_BESIDE))
    gains = np.where(allowed[:, shots : shots + ENEMIES], gains, -np.inf)
    shoot = np.where(gains.max(axis=1) > 0, shots + gains.argmax(axis=1), KEEP)
    below = np.where((nearest > MINE_REACH + MINE_READY + GONE) & allowed[:, USE], USE, shoot)
    return np.where(mines, np.where(inputs[:, INPUTS.index("unit.changing")] > 0, KEEP, np.where(stands, below, above)), -1)


def ghost(inputs, allowed, snipe=True, emp=True):
    """For Ghosts: EMP where it takes many shields, otherwise Snipe the living enemy of which it destroys most value, if
    nobody shoots at the Ghost, as that would end it. A Ghost that aims waits."""
    ghosts = (_ability(inputs, "energy") > 0) & (_ability(inputs, "damage") > 0) & (_ability(inputs, "shields", slot=2) > 0)
    health, cost, there, x, y, gap, reach, its_hit = _enemies(
        inputs, "health", "cost", "present", "x", "y", "distance", "reach", "its_hit")
    shields = inputs[:, [INPUTS.index(f"enemies{k + 1}.shields") for k in range(ENEMIES)]] * 100 * there
    near = 10 * np.hypot(x[:, :, None] - x[:, None], y[:, :, None] - y[:, None]) <= 1.5
    first = USE + AIMS + 1
    taken = np.where(allowed[:, first : first + ENEMIES], (near * np.minimum(shields, EMP_TAKES)[:, None]).sum(axis=2), 0)
    actions = np.where(emp & (taken.max(axis=1) >= EMP_WORTH), first + taken.argmax(axis=1), -1)

    calm = (inputs[:, INPUTS.index("unit.lost")] <= 0) & ~((there > 0) & (its_hit > 0) & (gap < reach)).any(axis=1)
    worth = np.where(allowed[:, USE + 1 : USE + 1 + ENEMIES], cost * np.minimum(SNIPE_HIT / np.maximum(health, 1), 1), 0)
    aim = snipe & calm & (worth.max(axis=1) >= SNIPE_WORTH) & (actions < 0)
    actions = np.where(aim, USE + 1 + worth.argmax(axis=1), actions)
    return np.where(ghosts, np.where(_ability(inputs, "active") > 0, KEEP, actions), -1)


def advance(inputs, allowed):
    """Without any known enemy: attack-move to the place of the mission, if the mission is to go to the enemy. The other rules
    say attack-move then, which is impossible without an enemy, so their units stand still."""
    alone = _enemies(inputs, "present")[0].max(axis=1) <= 0
    goes = inputs[:, [INPUTS.index(f"mission.{kind}") for kind in GO_TO_THE_ENEMY]].max(axis=1) > 0
    return np.where(alone & goes & allowed[:, ATTACK_PLACE], ATTACK_PLACE, -1)


def reach_the_raid(inputs, allowed):
    """For units on a raid, as `advance` for those that attack: walk to the place while outside of its area, with no worker in range and
    no defender that can hit. Else attack-moving units stop at the first building on their way. No opinion on all else."""
    there, worker, gap, hit, reach = _enemies(inputs, "present", "worker", "distance", "its_hit", "reach")
    in_range = (there > 0) & (worker > 0) & (gap <= _unit(inputs, "range"))
    threats = (there > 0) & (worker <= 0) & (hit > 0) & (gap < reach + 1)
    outside = (inputs[:, INPUTS.index("mission.raid")] > 0) & (inputs[:, INPUTS.index("mission.way")] > 0)
    return np.where(outside & allowed[:, MOVE_PLACE] & ~(in_range | threats).any(axis=1), MOVE_PLACE, -1)


def go_back(inputs, allowed):
    """For units that are told to retreat: walk to the place, whatever happens around them. No opinion on others, nor on who is there."""
    away = (inputs[:, INPUTS.index("mission.retreat")] > 0) & (inputs[:, INPUTS.index("mission.way")] > 0)
    return np.where(away & allowed[:, MOVE_PLACE], MOVE_PLACE, -1)


def raid(inputs, allowed, far=3.0, share=1.0):
    """For units whose mission is a raid: shoot workers, before any defender, and step around defenders while the weapon reloads. Leave
    when hurt, or when the defenders that can hit the unit are worth more than it and its allies beside it. No opinion on others,
    nor when only defenders are left to shoot. It has no memory, so who left because of the defenders comes back once they are gone.

    far: cells beyond its reach from which on a defender counts. share: of what our units beside it are worth, at which it leaves."""
    there, worker, x, y, gap, health, hit, reach, cost = _enemies(
        inputs, "present", "worker", "x", "y", "distance", "health", "its_hit", "reach", "cost")
    workers, fighters = (there > 0) & (worker > 0), (there > 0) & (worker <= 0) & (hit > 0)
    path = inputs[:, [INPUTS.index("mission.path_x"), INPUTS.index("mission.path_y")]]
    away = _away_from(x, y, fighters & (gap < reach + max(far, CLEAR)))

    # Leave
    friends, fx, fy, price = _allies(inputs, "present", "x", "y", "cost")
    with_it = _unit(inputs, "cost")[:, 0] + ((friends > 0) * price * 500 * (10 * np.hypot(fx, fy) <= BESIDE)).sum(axis=1)
    against = (cost * (fighters & (gap < reach + far))).sum(axis=1)
    leaves = (_unit(inputs, "health_share")[:, 0] < HURT) | (against > share * with_it)
    out = _step(allowed, np.where(np.any(away, axis=1, keepdims=True), away, -path))

    # Shoot the weakest worker in range, else walk to the nearest one, else to the place
    can = allowed[:, ATTACK_ENEMY : ATTACK_ENEMY + ENEMIES] & workers
    near = can & (gap <= _unit(inputs, "range"))
    weakest, nearest = np.where(near, health, np.inf).argmin(axis=1), np.where(can, gap, np.inf).argmin(axis=1)
    goes = allowed[:, MOVE_PLACE] & (inputs[:, INPUTS.index("mission.way")] > 0) & ~workers.any(axis=1)
    actions = np.where(goes, MOVE_PLACE, -1)
    actions = np.where(can.any(axis=1), ATTACK_ENEMY + nearest, actions)
    actions = np.where(near.any(axis=1), ATTACK_ENEMY + weakest, actions)

    # While the weapon reloads: away from defenders that reach less far, rather past them to the workers than back
    cooldown, period = _unit(inputs, "cooldown")[:, 0], inputs[:, INPUTS.index("unit.period")]
    shorter = fighters & (gap < reach + CLEAR) & (reach < _unit(inputs, "range") - 0.5)
    first = np.where(workers, gap, np.inf).argmin(axis=1)
    i = np.arange(len(inputs))
    to_workers = np.where(workers.any(axis=1, keepdims=True), np.stack([x[i, first], y[i, first]], axis=1), path)
    around = _step(allowed, _length_one(_away_from(x, y, shorter)) + BY_WORKERS * _length_one(to_workers))
    steps = shorter.any(axis=1) & (cooldown > 0) & (cooldown < 0.95 * period) & (around >= 0)
    actions = np.where(steps, around, actions)
    actions = np.where(leaves & (out >= 0), out, actions)
    return np.where(inputs[:, INPUTS.index("mission.raid")] > 0, actions, -1)


def _away_from(x, y, threats):
    """[unit, 2]: the direction away from these enemies, of whom the nearest count most. 0, 0 without any."""
    squared = np.maximum(x**2 + y**2, 1e-6)
    return -np.stack([(threats * x / squared).sum(axis=1), (threats * y / squared).sum(axis=1)], axis=1)


def _length_one(direction):
    return direction / np.maximum(np.hypot(*direction.T), 1e-6)[:, None]


def _step(allowed, direction):
    """The step that goes most in this direction, -1 if all are blocked or there is no direction."""
    towards = np.where(allowed[:, STEPS : STEPS + 8], direction @ DIRECTIONS.T, -np.inf)
    return np.where(np.isfinite(towards.max(axis=1)) & np.any(direction, axis=1), STEPS + towards.argmax(axis=1), -1)


def hold(inputs, allowed):
    """The counterpart of `advance`, for units that defend: without any known enemy, stand in the area of the mission, and come back
    to it from outside. Step by step, as an order to go to the place would lead everyone on to its middle, and nothing stops it."""
    alone = _enemies(inputs, "present")[0].max(axis=1) <= 0
    defends = inputs[:, INPUTS.index("mission.defend")] > 0
    path = inputs[:, [INPUTS.index("mission.path_x"), INPUTS.index("mission.path_y")]]
    towards = np.where(allowed[:, STEPS : STEPS + 8], path @ DIRECTIONS.T, -np.inf)
    back = np.where(np.isfinite(towards.max(axis=1)), STEPS + towards.argmax(axis=1), KEEP)
    return np.where(alone & defends, np.where(inputs[:, INPUTS.index("mission.way")] > 0, back, KEEP), -1)
