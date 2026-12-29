"""Units of our bot on a raid, without the game: when they are called back, and who commands whom."""
import asyncio
from types import SimpleNamespace

import numpy as np
import pytest

import raiders
from ladder_bot import LadderBot
from missions import Mission, TurnBack
from raiders import CREW, HOME, THERE, Raiders, Recall
from test_raids import unit
from view import ATTACK_ENEMY, ATTACK_PLACE, INPUTS, KEEP, MOVE_PLACE, N_ACTIONS, N_INPUTS, STEPS

REAPER, MARINE, BUNKER, SCV, HALL = 49, 48, 24, 45, 18


def kind(cost, worker=False, armed=True, sight=9.0, bunker=False):
    return SimpleNamespace(cost=cost, worker=worker, weapons=["gun"] * armed, sight=sight, is_bunker=bunker, building=bunker or not armed)


KINDS = {REAPER: kind(100), MARINE: kind(50), BUNKER: kind(100, bunker=True), SCV: kind(50, worker=True), HALL: kind(400, armed=False)}
FLAT = SimpleNamespace(level=lambda spots: np.zeros(len(spots)))
PLACE, START = (50.0, 50.0), (10.0, 10.0)


def at(tag, x, y, kind, alliance=1):
    made = unit(tag, x, y, kind)
    made.is_flying, made.alliance, made.display_type, made.radius = False, alliance, 1, 0.4
    return made


def sent(turn_back=raiders.ORDER):
    raid = Raiders([1, 2], PLACE, START, turn_back)
    ours = [at(1, 50, 50, REAPER), at(2, 51, 50, REAPER), at(3, 10, 10, MARINE)]
    return raid, lambda frame, *enemies, dead=(): (raid.look(frame, ours, list(enemies), set(dead), KINDS, FLAT), raid.told.kind)[1]


def test_raiders_are_called_back_when_those_they_saw_are_worth_more():
    raid, look = sent()
    assert raid.told == Mission("raid", PLACE, THERE)
    marines = [at(tag, 50, 53, MARINE, 4) for tag in range(10, 16)]
    assert look(0, at(9, 50, 51, SCV, 4), at(8, 50, 52, HALL, 4)) == "raid"  # who cannot fight is no defender
    assert look(4, *marines[:3]) == look(8, marines[3]) == "raid"  # as much as the 2 Reapers
    assert look(12, marines[4], dead=[10]) == "raid"
    # Enemies near our other units do not count: no raider sees them
    assert look(16, *(at(tag, 12, 10, MARINE, 4) for tag in range(20, 30))) == "raid"
    assert look(20, marines[5]) == "retreat" and raid.told == Mission("retreat", START, HOME)
    assert raid.called == {"why": "defenders", "after": 20, "ours": 200, "theirs": 250}
    assert look(24, dead=range(30)) == "retreat"  # for good


def test_a_bunker_counts_with_its_crew():
    assert CREW == 200 and sent()[1](0, at(9, 50, 52, BUNKER, 4)) == "retreat"


def test_without_a_limit_nobody_calls_them_back():
    assert Recall(TurnBack()).look(0, 100, {1: 9000}, True, set()) is None
    late = Recall(TurnBack(after=10))
    assert late.look(0, 100, {}, False, set()) is late.look(500, 100, {}, True, set()) is None
    assert late.look(724, 100, {}, False, set())["why"] == "time"


def rows(*missions, worker=()):
    inputs = np.zeros((len(missions), N_INPUTS), np.float32)
    for row, mission in zip(inputs, missions):
        row[INPUTS.index(f"mission.{mission}")] = row[INPUTS.index("mission.way")] = 1
        row[INPUTS.index("unit.health_share")] = 1
    for i in worker:
        for name, value in (("present", 1), ("worker", 1), ("distance", 0.1)):
            inputs[i, INPUTS.index(f"enemies1.{name}")] = value
        inputs[i, INPUTS.index("unit.range")] = 0.5
    return inputs


def test_the_rule_commands_only_the_units_on_a_raid():
    inputs, allowed = rows("attack", "raid", "raid", "retreat", worker=[0, 2, 3]), np.ones((4, N_ACTIONS), bool)
    model = np.full(4, KEEP)
    assert raiders.by_the_rule(model, inputs, allowed).tolist() == [KEEP, MOVE_PLACE, ATTACK_ENEMY, MOVE_PLACE]
    assert model.tolist() == [KEEP] * 4
    assert raiders.by_the_rule(model[:1], inputs[:1], allowed[:1]).tolist() == [KEEP]


@pytest.mark.parametrize("defended", [None, Mission("defend", START, 8.0)])
def test_the_bot_sends_some_units_on_a_raid_and_the_model_commands_the_others(monkeypatch, defended):
    given = []

    class View:
        kinds, terrain = KINDS, FLAT

        def reset(self):
            pass

        async def observe(self, client, observation, ours, missions, time_left):
            given.append([m.kind for m in missions])
            return rows(*given[-1]), np.ones((len(ours), N_ACTIONS), bool)

        def with_missions(self, inputs, missions):
            return rows(*(m.kind for m in missions))

        def orders(self, actions):
            return list(actions)

    monkeypatch.setattr("ladder_bot.TRAINED", {MARINE})  # Reapers would attack-move, if the raid did not come first
    model = SimpleNamespace(predict=lambda rows, deterministic: (np.full(len(rows), 7), None))
    bot = SimpleNamespace(view=View(), model=model, known=N_INPUTS, abilities=(), withheld=set(), client=None,
                          state=SimpleNamespace(game_loop=100, observation=None), raids=[Raiders([1, 2], PLACE, START)],
                          rounds=SimpleNamespace(update=lambda *_, killed: False, mission=Mission("attack", (30.0, 30.0), 3.0),
                                                 defended=defended, time_left=lambda frame: 1.0))
    bot.choose, bot._on_raids = (lambda *a: LadderBot.choose(bot, *a)), (lambda *a: LadderBot._on_raids(bot, *a))
    ours = [at(1, 50, 50, REAPER), at(3, 10, 10, MARINE), at(2, 50, 51, REAPER)]
    raw = SimpleNamespace(units=ours, event=SimpleNamespace(dead_units=[]))
    decide = lambda: asyncio.run(LadderBot._decide(bot, raw, ours, []))
    actions = decide()
    assert given == [["raid", "attack", "raid"]] and [actions[0], actions[2]] == [MOVE_PLACE] * 2
    assert actions[1] == (STEPS if defended else ATTACK_PLACE)  # back to its area, or on to the place
    raw.units = ours + [at(9, 50, 52, BUNKER, 4)]
    decide()
    assert given[-1] == ["retreat", "attack", "retreat"]
    # A new round has other units
    bot.rounds.update = lambda *_, killed: True
    decide()
    assert bot.raids == [] and given[-1] == ["attack"] * 3
