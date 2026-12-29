"""When a Tank sieges, a Cyclone locks on, a Medivac heals and an SCV repairs, by the rules of skills.py. Without the game, with the inputs as view.py makes them."""
import pytest
from s2clientprotocol import raw_pb2
from sc2.ids.ability_id import AbilityId

import view
from lessons import RULES
from missions import Mission
from skills import BOOST, CARGO, advance, boost, carry, ghost, heal, hold, let_heal, lock_on, mine, raid, reach_the_raid, repair, siege
from test_view import BURROWED, CYCLONE, GHOST, MINE, TEMPLAR, MARINE, MEDIVAC, SCV, SIEGED, TANK, ZERGLING, abilities, enemy, look, seeing, unit
from view import ATTACK_ENEMY, ATTACK_MOVE, ATTACK_PLACE, ENEMIES, INPUTS, KEEP, MOVE_PLACE, STEPS, USE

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


@pytest.mark.parametrize("enemies, options, sieges", [
    ([31, 31.5, 32], {"many": 3}, True),
    ([31, 31.5], {"many": 3}, False),
    ([32], {"time": 2}, True),  # 4.1 a second, about 11 away
    ([32], {"time": 4}, False),
])
def test_a_tank_may_ask_for_more_before_it_sieges(enemies, options, sieges):
    assert tank(TANK, enemies, [23], **options) == (USE if sieges else -1)


def test_an_enemy_seen_running_is_as_fast_as_it_runs():
    inputs, allowed = look(seeing(), [unit(1, TANK, 20, 30), unit(2, MARINE, 23, 30)], [enemy(11, ZERGLING, 32, 30)], offered={1: {SIEGE}})
    assert siege(inputs, allowed, time=2)[0] == USE
    inputs[0, INPUTS.index("enemies1.velocity_x")] = -6.6 / 5
    assert siege(inputs, allowed, time=2)[0] == -1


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


EAST, WEST, FIRST_ALLY = STEPS, STEPS + 4, USE + 1 + ENEMIES


def treats(rule, healer, allies, *enemies, v=None, before=None, **more):
    """What a healer at x = 20 does, and whom it treats. allies: also as they were one second before."""
    v, offered = v or seeing(), {1: {order for a in abilities.of(healer) for order in (a.order, a.drops)}}
    ours = [unit(1, healer, 20, 30, **more)]
    if before:
        look(v, ours + before, enemies, offered=offered)
    action = rule(*look(v, ours + allies, enemies, frame=8 if before else 0, offered=offered))[0]
    if FIRST_ALLY <= action < FIRST_ALLY + 4:
        return v.orders([action] + [KEEP] * len(allies))[0].target_unit_tag
    return action


def test_a_medivac_heals_where_most_value_is_saved():
    a, b = unit(11, MARINE, 22, 30, health=30), unit(12, MARINE, 23, 30, health=15)
    assert treats(heal, MEDIVAC, [a, b]) == 12
    assert treats(heal, MEDIVAC, [a, unit(12, MARINE, 27.5, 30, health=25)]) == 11  # the walk is not worth it


def test_where_the_game_heals_a_medivac_stands_still_beside_the_hurt():
    hurt, well = unit(11, MARINE, 22, 30, health=30), unit(11, MARINE, 27.5, 30)
    assert treats(heal, MEDIVAC, [hurt]) == 11 and treats(let_heal, MEDIVAC, [hurt]) == KEEP
    assert treats(let_heal, MEDIVAC, [well]) == treats(heal, MEDIVAC, [well]) != KEEP  # it goes to its place


def test_a_medivac_first_heals_who_is_shot_at_unless_it_is_too_late():
    hurt, calm = unit(11, MARINE, 22, 30, health=25), unit(12, MARINE, 23, 30, health=20)
    assert treats(heal, MEDIVAC, [hurt, calm]) == 12
    assert treats(heal, MEDIVAC, [hurt, calm], before=[unit(11, MARINE, 22, 30, health=31), calm]) == 11
    dying = unit(11, MARINE, 22, 30, health=8)
    assert treats(heal, MEDIVAC, [dying, calm], before=[unit(11, MARINE, 22, 30, health=20), calm]) == 12


def test_a_medivac_without_a_patient_stays_behind():
    foe = enemy(21, MARINE, 40, 30)
    assert treats(heal, MEDIVAC, [unit(11, MARINE, 34, 30)], foe) == EAST
    assert treats(heal, MEDIVAC, [unit(11, MARINE, 12, 30)], foe) == WEST
    assert treats(heal, MEDIVAC, [unit(11, MARINE, 26, 30)], foe) == KEEP


def test_a_hurt_medivac_leaves():
    foe, patient = enemy(21, MARINE, 24, 30), unit(11, MARINE, 22, 30, health=15)
    assert treats(heal, MEDIVAC, [patient], foe) == 11
    assert treats(heal, MEDIVAC, [patient], foe, health=15) == WEST


def test_an_scv_repairs_machines_and_stays_out_of_reach():
    marine, tank = unit(11, MARINE, 24, 30, health=10), unit(12, TANK, 23, 30, health=30)
    assert treats(repair, SCV, [marine, tank]) == 12
    assert treats(repair, SCV, [marine, unit(12, TANK, 23, 30)], enemy(21, ZERGLING, 21.5, 30)) == WEST
    assert treats(repair, SCV, [unit(12, SCV, 21, 30, health=10)]) == -1  # alone among themselves they fight


def test_healers_have_no_opinion_about_others_and_never_attack():
    seen = look(seeing(), [unit(1, MEDIVAC, 20, 30), unit(2, MARINE, 22, 30)], [enemy(21, ZERGLING, 25, 30)])
    assert heal(*seen)[1] == repair(*seen)[0] == repair(*seen)[1] == -1
    actions = RULES["step-back-heal"](*seen)
    assert seen[1][0, actions[0]] and actions[1] == ATTACK_ENEMY


NEARLY_DEAD, SHOT_AT = unit(11, MARINE, 22, 30, health=10), [unit(11, MARINE, 22, 30, health=16)]
ROOM = {"cargo_space_max": 8}


def test_a_medivac_lifts_out_who_is_nearly_dead_and_shot_at():
    foe = enemy(21, ZERGLING, 23, 30)
    assert treats(carry, MEDIVAC, [NEARLY_DEAD], foe, before=SHOT_AT, **ROOM) == CARGO + 1 + ENEMIES
    assert treats(carry, MEDIVAC, [NEARLY_DEAD], foe, **ROOM) == -1  # nobody shoots at it
    assert treats(carry, MEDIVAC, [unit(11, MARINE, 22, 30, health=30)], foe, before=[unit(11, MARINE, 22, 30)], **ROOM) == -1
    marine = enemy(21, MARINE, 24, 30)
    assert treats(carry, MEDIVAC, [NEARLY_DEAD], marine, before=SHOT_AT, **ROOM) == CARGO + 1 + ENEMIES
    assert treats(carry, MEDIVAC, [NEARLY_DEAD], marine, before=SHOT_AT, health=15, **ROOM) == -1  # it is in danger itself


@pytest.mark.parametrize("x, does", [(24, WEST), (32, CARGO)])
def test_with_someone_inside_it_leaves_and_lets_out_where_it_is_safe(x, does):
    assert treats(carry, MEDIVAC, [unit(12, MARINE, 21, 30)], enemy(21, ZERGLING, x, 30), cargo_space_taken=1, **ROOM) == does


def test_when_a_medivac_flies_faster():
    near, far = unit(11, MARINE, 22, 30, health=20), unit(11, MARINE, 27, 30, health=20)
    assert treats(boost, MEDIVAC, [near]) == -1 and treats(boost, MEDIVAC, [far]) == BOOST
    foe = enemy(21, MARINE, 24, 30)
    assert treats(boost, MEDIVAC, [near], foe) == -1 and treats(boost, MEDIVAC, [near], foe, health=15) == BOOST
    assert treats(boost, MEDIVAC, [near], foe, cargo_space_taken=1, **ROOM) == BOOST


def acts(rule, kind, *enemies, allies=(), **more):
    """What a unit at x = 20 does that can use all its abilities."""
    offered = {1: {a.order for a in abilities.of(kind)}}
    return rule(*look(seeing(), [unit(1, kind, 20, 30, **more), *allies], enemies, offered=offered))[0]


def test_a_mine_burrows_before_they_arrive_and_goes_on_when_they_are_gone():
    assert acts(mine, MINE, enemy(11, ZERGLING, 32, 30)) == USE and acts(mine, MINE, enemy(11, ZERGLING, 37, 30)) == EAST
    assert acts(mine, MINE) == 3  # to the place of the mission
    assert acts(mine, BURROWED, enemy(11, ZERGLING, 32, 30)) == KEEP and acts(mine, BURROWED, enemy(11, ZERGLING, 38, 30)) == USE
    assert acts(mine, BURROWED) == USE


def test_a_mine_shoots_where_most_dies_and_not_beside_its_friends():
    shot = USE + 14
    crowd = [enemy(11, ZERGLING, 22, 30), enemy(12, ZERGLING, 24, 30), enemy(13, ZERGLING, 24.5, 30)]
    assert acts(mine, BURROWED, *crowd) == shot + 1
    assert acts(mine, BURROWED, *crowd, allies=[unit(2 + k, MARINE, 24.3, 30 + k / 5) for k in range(3)]) == shot


def test_when_a_ghost_snipes_and_when_it_throws_emp():
    templar, shielded = enemy(11, TEMPLAR, 28, 30), [enemy(11 + k, TEMPLAR, 28 + k / 2, 30, shield=80) for k in range(2)]
    assert acts(ghost, GHOST, templar) == USE + 1 and acts(ghost, GHOST, *shielded) == USE + 14
    assert acts(ghost, GHOST, enemy(11, ZERGLING, 28, 30)) == -1  # not worth the energy
    assert acts(ghost, GHOST, templar, enemy(12, MARINE, 24, 30)) == -1  # he would end it
    assert acts(ghost, GHOST, templar, buff_ids=[abilities.of(GHOST)[0].buff]) == KEEP


def test_no_rule_speaks_for_the_units_of_another():
    foe = enemy(11, TEMPLAR, 27, 30, shield=80)
    kinds = {siege: TANK, lock_on: CYCLONE, heal: MEDIVAC, repair: SCV, mine: MINE, ghost: GHOST}
    allies = [unit(2, MARINE, 22, 30)]
    for rule, own in kinds.items():
        assert {kind for kind in kinds.values() if acts(rule, kind, foe, allies=allies) >= 0} <= {own}


def test_a_change_of_form_that_only_reaches_further_is_no_siege():
    """As a Hellbat's, which gets the range of a Hellion."""
    ours = [unit(1, TANK, 20, 30), unit(2, MARINE, 23, 30)]
    inputs, allowed = look(seeing(), ours, [enemy(11, ZERGLING, 31, 30)], offered={1: {SIEGE}})
    assert siege(inputs, allowed)[0] == USE
    inputs[0, INPUTS.index("abilities1.radius")] = 0
    assert siege(inputs, allowed)[0] == -1


def test_without_a_known_enemy_a_unit_goes_to_the_place_of_the_mission():
    v, ours = seeing(), [unit(1, MARINE, 20, 30)]
    seen = look(v, ours)
    old = RULES["step-back"](*seen)
    assert not seen[1][0, old[0]] and v.orders(old) == []  # it wants what is impossible, and stands still
    assert advance(*seen)[0] == RULES["step-back-advance"](*seen)[0] == ATTACK_PLACE and v.orders([ATTACK_PLACE])
    seen = look(v, ours, [enemy(11, ZERGLING, 28, 30)])
    assert advance(*seen)[0] == -1


def test_only_units_that_attack_or_raid_go_there_each_by_its_own_mission():
    """The others get no action from the rule, so what the model says stands."""
    v, ours = seeing(), [unit(1 + k, MARINE, 20 + k, 30) for k in range(5)]
    missions = [Mission(kind, (60, 30), 3) for kind in ("attack", "defend", "raid", "retreat", "attack")]
    seen = look(v, ours, mission=missions)
    assert seen[1][:, ATTACK_PLACE].all()
    assert advance(*seen).tolist() == [ATTACK_PLACE, -1, ATTACK_PLACE, -1, ATTACK_PLACE]
    assert v.orders(RULES["step-back-advance"](*seen)) and not v.orders(RULES["step-back-advance"](*look(v, ours, mission=missions[1])))
    assert (advance(*look(v, ours, [enemy(11, ZERGLING, 28, 30)], mission=missions)) == -1).all()


def test_who_defends_stands_in_the_area_and_comes_back_to_it():
    v, ours = seeing(), [unit(1, MARINE, 20, 30), unit(2, MARINE, 27, 30), unit(3, MARINE, 40, 30), unit(4, MARINE, 27, 31)]
    missions = [Mission("defend", (30, 30), 8)] * 3 + [Mission("attack", (60, 30), 3)]
    seen = look(v, ours, mission=missions)
    assert hold(*seen).tolist() == [STEPS, KEEP, STEPS + 4, -1]  # east, stand, west, not its mission
    assert advance(*seen).tolist() == [-1, -1, -1, ATTACK_PLACE]
    assert (hold(*look(v, ours, [enemy(11, ZERGLING, 28, 30)], mission=missions)) == -1).all()


def test_the_model_can_be_shown_another_mission_than_the_one_that_units_have():
    v, ours = seeing(), [unit(1, MARINE, 20, 30), unit(2, MARINE, 27, 30)]
    here, there = Mission("defend", (30, 30), 8), Mission("attack", (60, 30), 3)
    inputs, allowed = look(v, ours, mission=there)
    ways, told = v.way().tolist(), v.with_missions(inputs, [here, here])
    assert (told == look(seeing(), ours, mission=here)[0]).all() and (told != inputs).any()
    assert hold(told, allowed).tolist() == [STEPS, KEEP] and hold(inputs, allowed).tolist() == [-1, -1]
    assert v.way().tolist() == ways and v.orders([ATTACK_PLACE, KEEP])[0].target_world_space_pos.x == 60


def test_an_enemy_that_just_went_out_of_sight_is_still_known():
    v, ours, near = seeing(), [unit(1, MARINE, 20, 30)], enemy(11, ZERGLING, 28, 30)
    look(v, ours, [near])
    raw = raw_pb2.ObservationRaw(units=[*ours, near])
    said = [advance(*v.build(raw, frame, ours, [Mission("attack", (60, 30), 3)], 1.0, {}, frozenset({11})))[0]
            for frame in (22, view.MEMORY - 5, view.MEMORY + 5)]
    assert said == [-1, -1, ATTACK_PLACE]


RAID = Mission("raid", (60, 30), 6)


def raider(others, allies=(), mission=RAID, at=(20, 30), **options):
    """What a Marine on a raid does. others: enemies as (kind, x, y)."""
    ours = [unit(1, MARINE, *at, **options), *(unit(2 + k, MARINE, x, 30) for k, x in enumerate(allies))]
    return raid(*look(seeing(), ours, [enemy(11 + k, *who) for k, who in enumerate(others)], mission=mission))[0]


def test_a_raider_goes_to_the_place_and_shoots_workers_first():
    assert raider([]) == MOVE_PLACE
    assert raider([], mission=Mission("attack", (60, 30), 6)) == raider([(SCV, 24, 30)], mission=Mission("attack", (60, 30), 6)) == -1
    assert raider([(MARINE, 29, 30)]) == MOVE_PLACE  # past a defender that can not hit it yet
    both = raider([(ZERGLING, 23, 30), (SCV, 24, 30)])
    inputs, _ = look(seeing(), [unit(1, MARINE, 20, 30)], [enemy(11, ZERGLING, 23, 30), enemy(12, SCV, 24, 30)], mission=RAID)
    assert ATTACK_ENEMY <= both < ATTACK_ENEMY + ENEMIES and inputs[0, INPUTS.index(f"enemies{both - ATTACK_ENEMY + 1}.worker")] == 1
    assert raider([(SCV, 30, 30)]) == ATTACK_ENEMY  # out of range: after it


@pytest.mark.parametrize("others, at, walks", [
    ([], 20, True),
    ([(SCV, 30, 30), (MARINE, 29, 30)], 20, True),  # neither in range, and he can not hit yet
    ([(SCV, 24, 30)], 20, False),
    ([(MARINE, 24, 30)], 20, False),
    ([], 57, False),  # it is there
])
def test_a_raider_is_taken_to_the_place_and_no_farther(others, at, walks):
    enemies = [enemy(11 + k, *who) for k, who in enumerate(others)]
    ours = [unit(1, MARINE, at, 30)]
    assert reach_the_raid(*look(seeing(), ours, enemies, mission=RAID))[0] == (MOVE_PLACE if walks else -1)
    assert reach_the_raid(*look(seeing(), ours, enemies, mission=Mission("attack", (60, 30), 6)))[0] == -1


def test_a_raider_leaves_when_hurt_or_when_too_many_can_hit_it():
    west = STEPS + 4
    assert raider([(SCV, 24, 30)], health=15) == west  # away from the place, as nobody else is there
    two = [(MARINE, 24, 30), (MARINE, 24, 31), (SCV, 24, 29)]
    assert raider(two) in (west, STEPS + 5) and ATTACK_ENEMY <= raider(two, allies=[19, 21]) < ATTACK_ENEMY + ENEMIES


def test_a_raider_can_leave_before_the_defenders_reach_it():
    ours, enemies = [unit(1, MARINE, 20, 30)], [enemy(11, MARINE, 28, 30), enemy(12, MARINE, 28, 31), enemy(13, SCV, 24, 30)]
    seen = look(seeing(), ours, enemies, mission=RAID)
    assert ATTACK_ENEMY <= raid(*seen, far=1)[0] < ATTACK_ENEMY + ENEMIES
    assert raid(*seen, far=3)[0] == STEPS + 4  # west, away from them
    one = look(seeing(), ours, [enemy(11, MARINE, 24, 30), enemy(13, SCV, 24, 31)], mission=RAID)
    assert ATTACK_ENEMY <= raid(*one)[0] < ATTACK_ENEMY + ENEMIES and STEPS <= raid(*one, share=0.6)[0] < STEPS + 8


def test_a_raider_steps_past_a_defender_toward_the_workers():
    inputs, allowed = look(seeing(), [unit(1, MARINE, 20, 30), unit(2, MARINE, 18, 30)], [enemy(11, ZERGLING, 20, 28), enemy(12, SCV, 25, 28)], mission=RAID)
    assert ATTACK_ENEMY <= raid(inputs, allowed)[0] < ATTACK_ENEMY + ENEMIES
    inputs[0, INPUTS.index("unit.cooldown")] = 0.5 * inputs[0, INPUTS.index("unit.period")]
    assert raid(inputs, allowed)[0] in (STEPS, STEPS + 1)  # east or north-east, though the Zergling is in the south


def test_a_raider_with_only_defenders_left_fights_as_step_back_does():
    seen = look(seeing(), [unit(1, MARINE, 58, 30), unit(2, MARINE, 57, 30)], [enemy(11, ZERGLING, 61, 30)], mission=RAID)
    assert raid(*seen)[0] == -1 and RULES["raid"](*seen)[0] == ATTACK_ENEMY
