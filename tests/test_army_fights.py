"""Staging fights between armies, and the scripts that command them, without the game."""
import json
import math
from types import SimpleNamespace

import numpy as np
import pytest
from sc2.ids.ability_id import AbilityId

import abilities
import army_test
import battle
import battlefield
import upgrades
from battle import AttackMove, AttackMoveStim, FocusFire, Game, Weapon, spots
from battlefield import CHOKE, KINDS, RAMP, ROOM, WAY, Ground
from missions import defend

MARINE, ZERGLING, MEDIVAC, OVERSEER = 48, 105, 54, 129
TYPES = battle.UnitTypes.__new__(battle.UnitTypes)
TYPES.name = {MARINE: "Marine", ZERGLING: "Zergling", MEDIVAC: "Medivac", OVERSEER: "Overseer"}
TYPES.value = {"Marine": 50, "Zergling": 25, "Medivac": 200}
TYPES.weapons = {
    MARINE: [Weapon(5, 6, 13.8, ground=True, air=True)],
    ZERGLING: [Weapon(0.1, 5, 11, ground=True, air=False)],
    MEDIVAC: [],
    OVERSEER: [],
}


def unit(tag, x, y, kind=MARINE, health=45, flying=False, buffs=()):
    return SimpleNamespace(
        tag=tag, unit_type=kind, pos=SimpleNamespace(x=x, y=y), radius=0.375, health=health, shield=0, is_flying=flying,
        buff_ids=buffs,
    )


def told(orders) -> dict:
    """Ability and target of every order by unit: a tag or a position."""
    return {
        o.unit_tags[0]: (
            o.ability_id,
            o.target_unit_tag or (round(o.target_world_space_pos.x, 2), round(o.target_world_space_pos.y, 2)),
        )
        for o in orders
    }


ATTACK, MOVE = AbilityId.ATTACK_ATTACK.value, AbilityId.MOVE_MOVE.value


def test_attack_move_goes_to_the_nearest_enemy_every_16_frames():
    script = AttackMove(TYPES)
    ours, theirs = [unit(1, 0, 0), unit(2, 30, 0)], [unit(11, 10, 0), unit(12, 25, 0)]
    orders = [told(script(ours, theirs)) for _ in range(5)]
    assert orders == [{1: (ATTACK, (10, 0)), 2: (ATTACK, (25, 0))}, {}, {}, {}, orders[0]]


def test_reset_forgets_the_last_fight():
    script = AttackMove(TYPES)
    first = told(script([unit(1, 0, 0)], [unit(11, 10, 0)]))
    script.reset()
    assert told(script([unit(1, 0, 0)], [unit(11, 10, 0)])) == first


def test_focus_fire_shoots_the_weakest_in_range():
    # 13 has the least health but is out of range
    theirs = [unit(11, 4, 0), unit(12, 5, 0, health=20), unit(13, 9, 0, health=5)]
    script = FocusFire(TYPES)
    assert told(script([unit(1, 0, 0), unit(2, 0, 1)], theirs)) == {1: (ATTACK, 12), 2: (ATTACK, 12)}
    assert script([unit(1, 0, 0), unit(2, 0, 1)], theirs) == []  # the same orders are not repeated


def test_focus_fire_attack_moves_when_nothing_is_in_range_or_it_is_melee():
    assert told(FocusFire(TYPES)([unit(1, 0, 0)], [unit(11, 9, 0)])) == {1: (ATTACK, (9, 0))}
    orders = told(FocusFire(TYPES)([unit(1, 0, 0, ZERGLING)], [unit(11, 0.5, 0)]))
    assert orders == {1: (ATTACK, (0.5, 0))}


def test_focus_fire_steps_back_from_melee_between_shots():
    script, ours, theirs = FocusFire(TYPES), [unit(1, 0, 0)], [unit(11, 1.5, 0, ZERGLING)]
    # A Marine shoots every 13.8 frames: two decisions for the shot, two to step back
    orders = [told(script(ours, theirs)).get(1) for _ in range(5)]
    assert orders == [(ATTACK, 11), None, (MOVE, (-3, 0)), None, (ATTACK, 11)]


def test_focus_fire_does_not_step_back_from_ranged_units():
    script = FocusFire(TYPES)
    orders = [script([unit(1, 0, 0)], [unit(11, 1.5, 0)]) for _ in range(5)]
    assert [len(o) for o in orders] == [1, 0, 0, 0, 0]


def test_weapons_only_reach_what_they_can_hit():
    flying = unit(11, 0, 0, MEDIVAC, flying=True)
    assert TYPES.weapon(unit(1, 0, 0), flying) and not TYPES.weapon(unit(1, 0, 0, ZERGLING), flying)


def test_armies_start_the_same_at_the_same_end():
    army = {"Marine": 10, "Marauder": 5}
    here, there = (spots(army, middle, np.random.default_rng((3, 0))) for middle in ((50, 60), (70, 60)))
    assert [name for name, _ in here] == ["Marine"] * 10 + ["Marauder"] * 5
    for (_, a), (_, b) in zip(here, there):
        assert math.dist(a, (50, 60)) <= ROOM and (b.x - a.x, b.y - a.y) == pytest.approx((20, 0))


class Fake(Game):
    """A game whose fights go as planned: the living units after every step."""

    def __init__(self, *plan):
        self.types, self.plan = TYPES, list(plan)
        self.frame = self.start_frame = 0
        self.ours, self.theirs = self.plan.pop(0)

    def step(self, orders):
        self.frame += battle.GAME_STEP
        if self.plan:
            self.ours, self.theirs = self.plan.pop(0)


def side(*units):
    return {u.tag: u for u in units}


US, THEM, HEALER = side(unit(1, 0, 0)), side(unit(11, 9, 0)), side(unit(12, 9, 9, MEDIVAC, flying=True))


@pytest.mark.parametrize("last, won, end", [
    ((US, {}), True, "kills"), (({}, THEM), False, "kills"), (({}, {}), False, "kills"),
    ((US, HEALER), True, "kills"), ((HEALER, THEM), False, "kills"), ((US, THEM), False, "time"),
])
def test_how_fights_end(last, won, end):
    result = Fake((US, THEM), last).fight(AttackMove(TYPES), AttackMove(TYPES))
    assert (result["won"], result["end"]) == (won, end)
    assert result["frames"] == (battle.TIME_LIMIT if end == "time" else battle.GAME_STEP)


@pytest.mark.parametrize("ours, theirs, held", [
    (US, side(unit(11, 9, 0)), True), (US, side(unit(11, 7, 0)), False),  # the area reaches 8 far
    (US, side(unit(11, 9, 0), unit(12, 1, 0, MEDIVAC, flying=True)), True),  # it cannot take the place
    (side(unit(1, 30, 0)), side(unit(11, 9, 0)), True),  # leaving is allowed
    (US, {}, True), ({}, side(unit(11, 30, 0)), False),
])
def test_when_a_place_is_held(ours, theirs, held):
    game = Fake((US, THEM), (ours, theirs))
    game.defended, game.limit = defend((0, 0)), 400
    result = game.fight(AttackMove(TYPES), AttackMove(TYPES))
    assert result["held"] is held and result["frames"] <= 400
    assert (result["end"] == "time") == bool(ours and theirs) == (result["frames"] == 400)


def test_a_usual_fight_says_nothing_about_a_place():
    game = Fake((US, THEM))
    assert game.defended is None and game.time_left == 1
    assert "held" not in game.fight(AttackMove(TYPES), AttackMove(TYPES)) and game.time_left == 0


def ground(columns=80, rows=60) -> tuple[np.ndarray, np.ndarray]:
    walkable = np.zeros((rows, columns), dtype=bool)
    walkable[2:-2, 2:-2] = True
    return walkable, np.zeros((rows, columns))


def test_ways_go_around_corners():
    walkable, height = ground(10, 10)
    walkable[5, 5] = False
    graph = Ground(walkable, height).graph
    cells = [tuple(c) for c in np.argwhere(walkable)]
    assert graph[cells.index((3, 3)), cells.index((4, 4))] == pytest.approx(math.sqrt(2))
    assert graph[cells.index((4, 5)), cells.index((5, 6))] == 0  # past the corner of the wall


def test_places():
    walkable, height = ground()
    walkable[:, 39:41] = False
    walkable[28:32, 39:41] = True  # a passage of 4 cells
    height[:30] = 2  # with a step in the middle of the map
    field = Ground(walkable, height)
    places = field.places(3)
    assert places == field.places(3)
    assert {p.kind for p in places} == set(KINDS) == set(army_test.KINDS) - {"base"}
    assert len({p.name for p in places}) == len(places)
    for p in places:
        for x, y in p.ends:
            assert field.room[int(y), int(x)] >= ROOM
        levels = [height[int(y), int(x)] for x, y in p.ends]
        assert (abs(levels[0] - levels[1]) >= RAMP) == (p.kind == "ramp")
        assert math.dist(*p.ends) <= WAY[1]
        if p.kind == "choke":
            assert (p.ends[0][0] < 40) != (p.ends[1][0] < 40)


def test_open_ground_has_no_chokes_or_ramps():
    assert {p.kind for p in Ground(*ground()).places(2)} == {"open"}
    assert CHOKE < ROOM


def base_ground():
    """A field with one mineral line, and a geyser at each end of it."""
    minerals = [("mineral", 20.0, 20.5 + 2 * i) for i in range(8)]
    geysers = [("geyser", 23.5, 14.5), ("geyser", 23.5, 41.5)]
    return Ground(*ground()), minerals + geysers


def test_a_base():
    field, resources = base_ground()
    place, = field.bases(resources, 4)
    assert place.kind == "base" and field.bases(resources, 4) == [place]
    (role, (x, y)), *others = place.buildings
    assert role == "hall" and (x, y) == (26.5, 27.5)  # 6.5 from the minerals, in the middle of them
    assert sorted(role for role, _ in others) == ["production"] * 2 + ["supply"] * 3
    # One army is in the base, the other outside
    distances = [math.dist(end, (x, y)) for end in place.ends]
    assert distances[0] <= battlefield.NEAR_HALL[1] and distances[1] > WAY[0]
    for i, (role, a) in enumerate(place.buildings):
        for other, b in place.buildings[:i]:
            apart = max(abs(a[0] - b[0]), abs(a[1] - b[1])) - battlefield.SIZES[role] - battlefield.SIZES[other]
            assert apart >= battlefield.WALKWAY


def test_no_base_without_room_or_resources():
    field, resources = base_ground()
    assert field.bases(resources[:3], 4) == []  # a few minerals that only block a path
    nowhere = np.zeros_like(field.walkable)
    assert Ground(field.walkable, field.height, nowhere).bases(resources, 4) == []


def test_buildings_must_leave_a_way():
    walkable, height = ground()
    walkable[:, 40] = False
    walkable[28:32, 40] = True
    field, ends = Ground(walkable, height), ((20.5, 30.5), (60.5, 30.5))
    assert field._open_way(ends, [("hall", (30.5, 30.5))])
    assert not field._open_way(ends, [("hall", (37.5, 30.5))])


def test_every_race_has_a_base():
    for buildings in battle.BASES.values():
        assert set(buildings) == {"hall", *battlefield.BUILDINGS}


def test_the_fights_of_the_test():
    names = {*battle.SCRIPTS}
    assert names == set(army_test.SCRIPTS)
    assert {f.enemy_race for f in army_test.FIGHTS.values()} == {"Terran", "Zerg", "Protoss"}
    for fight in army_test.PLAIN.values():
        assert (fight.ours == fight.theirs) == (fight.enemy_race == "Terran")
    assert army_test.HELD_OUT_MAPS < set(army_test.MAPS)
    assert {f.enemy_race for f in army_test.FIGHTS.values() if f.held_out} == {"Terran", "Zerg", "Protoss"}


def test_table():
    record = {"fight": "a", "place": "1 open", "won": True, "end": "kills", "ours_value": 100, "theirs_value": 50}
    left = {"ours_value_left": 50, "theirs_value_left": 0}
    lost = {"won": False, "end": "time", "ours_value_left": 0, "theirs_value_left": 25}
    line = army_test.table([record | left, record | lost]).splitlines()[1].split()
    assert line == ["a", "2", "50%", "(9%", "to", "91%)", "25%", "25%", "1"]


def test_fights_with_upgrades_are_apart():
    plain, upgraded = army_test.PLAIN, army_test.UPGRADED
    assert not plain.keys() & upgraded.keys()
    assert not any(any(f.upgrades) for f in plain.values()) and all(f.upgrades[0] for f in upgraded.values())
    assert len(army_test.SETS["v1"][0]) == 12  # the fixed sets do not grow
    assert not {*army_test.FRESH, *army_test.HARD} & {*plain, *upgraded}
    assert len(army_test.SETS["base-v1"][0]) == 12 and len(army_test.SETS["first-training"][0]) == 3
    assert "10 Marine [Stimpack] vs 20 Zergling" in upgraded
    assert army_test.SETS["upgrades-v1"][0] == list(upgraded) and len(upgraded) == 6
    assert not any("," in name for name in upgraded)  # the dashboard splits lists of fights there
    for fight in upgraded.values():
        assert all(name in upgrades.UPGRADES for side in fight.upgrades for name in side)


def test_telling_the_map_about_upgrades():
    assert upgrades.messages(2, ("Charge", "shields 2"), 1) == ["2 Charge 1 2 ProtossShieldsLevel1 1 2 ProtossShieldsLevel2 1"]
    assert upgrades.messages(1, (), 1) == []
    texts = upgrades.messages(1, upgrades.UPGRADES, 0)
    assert max(map(len, texts)) <= upgrades.LONGEST
    words = " ".join(texts).split()
    assert len(words) == 3 * len({game for games in upgrades.UPGRADES.values() for game in games})
    assert len(upgrades.numbers(upgrades.UPGRADES)) == len(words) // 3


def test_an_attack_that_uses_stimpack():
    stim, = abilities.of(MARINE)
    theirs = [unit(11, 6.7, 0, ZERGLING)]  # the weapon reaches 5.75 between their middles, and 1 more counts as near
    ours = [unit(1, 0, 0), unit(2, 0, 0, health=20), unit(3, 0, 0, buffs=[stim.buff]), unit(4, -0.1, 0), unit(5, 0, 0, MEDIVAC)]
    script, plain = AttackMoveStim(TYPES), AttackMove(TYPES)
    first, *others = script(ours, theirs)
    assert (list(first.unit_tags), first.ability_id) == ([1], stim.order)
    assert others == plain(ours, theirs)


def test_every_model_can_play_the_progress_fights():
    assert len(army_test.PROGRESS) == len(set(army_test.PROGRESS)) == 12
    assert set(army_test.PROGRESS) <= set(army_test.FIGHTS)
    assert army_test.PROGRESS_MAP in army_test.HELD_OUT_MAPS


def test_a_worker_counts_more_than_its_price_in_the_trade():
    price = {"SCV": 50, "Marine": 50, "Thor": 500}
    assert army_test.trade_value(price, {"SCV": 2, "Marine": 3, "Thor": 1}) == 2 * army_test.WORKER + 650


def test_a_detector_follows_its_army():
    army = [unit(1, 10, 10), unit(2, 14, 10), unit(3, 0, 0, kind=OVERSEER, flying=True)]
    orders = AttackMove(TYPES)(army, [unit(11, 40, 10, kind=ZERGLING)])
    assert [o.unit_tags[0] for o in orders] == [1, 2, 3]
    assert orders[2].ability_id == AbilityId.MOVE_MOVE.value and orders[2].target_world_space_pos.x == 12
    alone = AttackMove(TYPES)(army[2:], [unit(11, 40, 10, kind=ZERGLING)])
    assert alone == []


def test_an_enemy_that_waits():
    script = battle.Wait(TYPES)
    assert script([unit(11, 40, 10)], [unit(1, 10, 10)]) == [] and script([unit(11, 40, 10)], [unit(1, 31, 10)])
    script.reset()
    assert script([unit(11, 40, 10)], [unit(1, 10, 10)]) == []
    assert script([unit(11, 40, 10, health=5)], [unit(1, 10, 10)])  # somebody shot from far away
    script.reset()
    assert script([unit(11, 40, 10, health=5)], [unit(1, 10, 10)]) == []  # another fight


def test_a_fight_in_which_nobody_was_hurt_is_counted_apart():
    armies = {"ours": {"Marine": 2}, "theirs": {"Zergling": 4}, "ours_value": 100}
    waited = armies | {"ours_left": {"Marine": 2}, "theirs_left": {"Zergling": 4}, "won": False, "end": "time",
                       "destroyed": 0, "lost": 0}
    won = armies | {"ours_left": {"Marine": 1}, "theirs_left": {}, "won": True, "end": "kills", "destroyed": 100, "lost": 50}
    assert army_test.nobody_hurt(waited) and not army_test.nobody_hurt(won)
    assert not army_test.nobody_hurt(waited | {"theirs_left": {"Zergling": 3}})
    everything, fought, apart = army_test.summary([waited, won]).splitlines()
    assert "1 of 2 won" in everything and "trade +25" in everything
    assert "1 of 1 won" in fought and "trade +50" in fought and apart.endswith(": 1")
    assert "none" in army_test.summary([waited]).splitlines()[1]


def test_opponents_that_join_have_a_file():
    folder = army_test.Path("/x")
    assert army_test.opponent_file("focus-fire") is None
    assert army_test.opponent_file("model-steady", folder) == folder / "steady/model.zip"
    assert army_test.opponent_file("bot-sharpy-micro-T", folder) == folder / "sharpy-micro-T/sharpy-micro-T.zip"
    assert army_test.opponent_file("bot-kiss").parts[-5:-2] == ("runs", "ladder", "opponents")


def test_the_set_against_sharpy_stays_as_it_was_written_down():
    fights, kinds = army_test.SETS["sharpy-v1"]
    assert len(fights) == 6 and set(fights) <= set(army_test.FIGHTS) and kinds == ("open", "choke", "ramp")
    assert len(fights) * len(kinds) * len(army_test.MAPS) * 2 * army_test.SHARPY_PLACES == 216
    assert army_test.set_of("16 Marine vs 5 Zealot + 3 Stalker", "open") == "v1"


def play(monkeypatch, capsys, fails, opponent="bot-x", hidden_map=False, replays=False):
    """The records of 8 fights without a game. fails: the numbers of those in which the second player stops."""
    import second

    count, games = iter(range(100)), []

    class Game:
        types = SimpleNamespace(army_value=lambda army: 100, value={"Marine": 50})
        frame, closed = 8, False

        def __init__(self):
            self.saved = []
            games.append(self)

        def start(self, *args, **more):
            self.frame = 0

        def save_replay(self, path, maps):
            self.saved.append(path.name)

        def places(self, each):
            return [SimpleNamespace(kind="open", name=f"{n} open") for n in range(4)]

        def stage(self, *args):
            pass

        def fight(self, policy, enemy):
            if next(count) in fails:
                raise second.BotStopped("the bot ended")
            self.frame += 1
            return {"ours_left": {}, "theirs_left": {"Marine": 1}, "won": False, "end": "kills", "frames": 9}

        def close(self):
            self.closed = True

    monkeypatch.setattr(battle, "Game", Game)
    monkeypatch.setattr(second, "opponent", lambda name, folder: ("player", None))
    monkeypatch.setattr(army_test, "opponent_file", lambda name, folder=None: army_test.Path(__file__))
    options = SimpleNamespace(
        opponent=opponent, decisions=None, fog=False, places=1, seed=0, replays=replays, model=None, policy="attack-move", draw=False, advance=False, hidden_map=hidden_map,
        maps=["PylonAIE_v4"], kinds=["open"], fights=["10 Marine vs 10 Marine"], repeat=1, name="n", commit="c", set=None,
        progress=False)
    error = None
    try:
        army_test.play(options)
    except RuntimeError as caught:
        error = caught
    assert all(game.closed for game in games)
    return [json.loads(line) for line in capsys.readouterr().out.splitlines()], games, error


def test_a_bot_that_stops_has_not_lost(monkeypatch, capsys):
    records, games, error = play(monkeypatch, capsys, fails={2})
    assert len(records) == 8 and len(games) == 2 and error is None
    assert [r["problem"] for r in records if r["problem"]] == ["BotStopped: the bot ended"] and records[2]["won"] is None
    assert records[0].keys() - records[2].keys() == {"start_frame", "end_frame"}
    assert all(r["opponent_fog"] is False for r in records)


def test_a_long_replay_goes_on_in_a_second_part(monkeypatch, capsys):
    monkeypatch.setattr(army_test, "LONGEST_OF_TWO", 2)
    records, games, _ = play(monkeypatch, capsys, fails=set(), replays=True)
    first, second, third = (f"n-PylonAIE_v4{part}.SC2Replay" for part in ("", "-2", "-3"))
    assert [r["replay"] for r in records] == [first] * 3 + [second] * 3 + [third] * 2
    assert games[0].saved == [first, second, third]


@pytest.mark.parametrize("ignored", [["--seed", "5"], ["--seed", "0"], ["--repeat", "2"]])
@pytest.mark.parametrize("starts", [["--set", "v1"], ["--progress"]])
def test_a_set_takes_no_other_starts(monkeypatch, capsys, starts, ignored):
    monkeypatch.setattr("sys.argv", ["army_test.py", *starts, *ignored])
    with pytest.raises(SystemExit):
        army_test.main()
    assert "name the same --fights" in capsys.readouterr().err


def test_two_tests_that_start_at_once_get_two_files(tmp_path):
    files = [army_test.new_file(tmp_path / "new", "army-x-attack-move") for _ in range(2)]
    assert len(set(files)) == 2 and all(file.is_file() and file.stem.endswith("-army-x-attack-move") for file in files)


def test_too_many_problems_end_the_test(monkeypatch, capsys):
    records, _, error = play(monkeypatch, capsys, fails={0, 1, 2, 3})
    assert len(records) == 3 and "3 of 3" in str(error)


def test_fights_with_a_hidden_map_have_another_opponent_in_the_results(monkeypatch, capsys):
    records, _, _ = play(monkeypatch, capsys, fails=set(), hidden_map=True)
    assert {(r["opponent"], r["opponent_fog"], r["hidden_map"]) for r in records} == {("bot-x+hidden-map", True, True)}


@pytest.mark.parametrize("arguments, says", [
    (["--hidden-map"], "only against"),
    (["--hidden-map", "--opponent", "bot-x", "--policy", "kiting"], "needs --fog"),
    (["--set", "sharpy-v1", "--opponent", "bot-x", "--policy", "kiting"], "needs --fog"),
])
def test_a_hidden_map_needs_a_second_player_and_a_policy_that_is_not_told(monkeypatch, capsys, tmp_path, arguments, says):
    (tmp_path / "x").mkdir()
    (tmp_path / "x/x.zip").touch()
    monkeypatch.setattr("sys.argv", ["army_test.py", "--opponents", str(tmp_path), *arguments])
    with pytest.raises(SystemExit):
        army_test.main()
    assert says in capsys.readouterr().err


def test_fights_of_one_unit_alone_are_those_that_were_measured():
    alone = army_test.ALONE
    assert len(alone) == 38 and sum(fight.held_out for fight in alone.values()) == 10
    assert all(len(fight.ours) == len(fight.theirs) == 1 for fight in alone.values())
    assert alone["4 SiegeTank vs 8 Hydralisk"].enemy_race == "Zerg" and alone["12 Reaper vs 7 Stalker"].held_out
