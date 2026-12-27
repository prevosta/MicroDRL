"""When a Tank sieges and a Cyclone locks on, by the rules of skills.py. Without the game, with the inputs as view.py makes them."""
import pytest
from sc2.ids.ability_id import AbilityId

from lessons import RULES
from skills import lock_on, siege
from test_view import CYCLONE, MARINE, SIEGED, TANK, ZERGLING, abilities, enemy, look, seeing, unit
from view import ATTACK_ENEMY, ATTACK_MOVE, KEEP, STEPS, USE

SIEGE, UNSIEGE, LOCK = AbilityId.SIEGEMODE_SIEGEMODE.value, AbilityId.UNSIEGE_UNSIEGE.value, abilities.of(CYCLONE)[0]


def tank(kind, enemies, allies=(), order=None, **options):
    """What a Tank at x = 20 does, with enemies and Marines at these x."""
    orders = [{"ability_id": order}] if order else []
    ours = [unit(1, kind, 20, 30, orders=orders), *(unit(2 + k, MARINE, x, 30) for k, x in enumerate(allies))]
    others = [enemy(11 + k, ZERGLING, x, 30) for k, x in enumerate(enemies)]
    offered = {1: {UNSIEGE if kind == SIEGED else SIEGE}}
    return siege(*look(seeing(), ours, others, offered=offered), **options)[0]


@pytest.mark.parametrize("enemies, allies, sieges", [
    ([31], [23], True),
    ([31], [17], False),  # nobody in front
    ([31], [], False),
    ([36], [23], False),  # out of the range that it would have
    ([31, 23], [22], False),  # too late
    ([], [23], False),
])
def test_when_a_tank_sieges(enemies, allies, sieges):
    assert tank(TANK, enemies, allies) == (USE if sieges else -1)


def test_without_the_need_for_allies_in_front():
    assert tank(TANK, [31], front=False) == USE


@pytest.mark.parametrize("enemies, leaves", [
    ([31], False),
    ([34.5], False),  # just out of range: it waits
    ([37], True),
    ([21], True),  # too near to be hit
    ([21, 31], False),  # one of them can still be hit
    ([], True),
])
def test_when_a_sieged_tank_leaves(enemies, leaves):
    action = tank(SIEGED, enemies)
    assert (action == USE) == leaves and action != ATTACK_MOVE


def test_a_tank_waits_while_it_changes():
    assert tank(TANK, [31], [23], order=SIEGE) == tank(SIEGED, [31], [23], order=SIEGE) == KEEP


def test_a_sieged_tank_shoots_where_many_stand_and_not_at_its_friends():
    assert tank(SIEGED, [25, 31, 32, 33]) == ATTACK_ENEMY + 2  # the one in the middle
    assert tank(SIEGED, [25, 31], [25.5]) == ATTACK_ENEMY + 1
    assert tank(SIEGED, [25], [24.8, 25.2, 25.4]) == KEEP  # it costs more than it gives


def test_a_marine_has_no_opinion_and_steps_back_as_before():
    seen = look(seeing(), [unit(1, MARINE, 20, 30)], [enemy(11, ZERGLING, 23, 30)])
    assert siege(*seen)[0] == lock_on(*seen)[0] == -1
    assert RULES["step-back-siege"](*seen)[0] == RULES["step-back"](*seen)[0] == ATTACK_ENEMY


def cyclone(*others, frame=0, v=None):
    return lock_on(*look(v or seeing(), [unit(1, CYCLONE, 20, 30)], others, frame=frame, offered={} if frame else {1: {LOCK.order}}))[0]


def test_a_cyclone_locks_on_to_the_best_target_in_reach():
    cheap, dear = enemy(11, ZERGLING, 23, 30), enemy(12, TANK, 26, 30)
    assert cyclone(cheap, dear) == USE + 2
    assert cyclone(cheap, enemy(12, TANK, 32, 30)) == USE + 1
    assert cyclone(enemy(12, TANK, 32, 30)) == -1


@pytest.mark.parametrize("x, does", [(21.5, "leaves"), (26, "waits"), (31, "follows")])
def test_while_the_lock_holds_a_cyclone_keeps_its_distance(x, does):
    v = seeing()
    cyclone(enemy(11, ZERGLING, 24, 30), v=v)
    action = cyclone(enemy(11, ZERGLING, x, 30, buff_ids=[LOCK.buff]), frame=8, v=v)
    assert action == {"leaves": STEPS + 4, "waits": KEEP, "follows": ATTACK_MOVE}[does]
