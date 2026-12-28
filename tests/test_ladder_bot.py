"""The ladder bot's own part: rounds, time and which units the model commands."""
import ast
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

import battle
from build_zip import FILES, ROOT
from ladder_bot import ROUND, LadderBot, Rounds, with_attack_moves
from offers import STIMPACK
from test_offers import a_unit_with
from view import AIMS, ATTACK_MOVE, ATTACK_PLACE, INPUTS, KEEP, MOVE_PLACE, N_ACTIONS, N_INPUTS, STEPS, USE

MARINE, REAPER, GHOST, MARAUDER, HELLION = 48, 49, 50, 51, 53


def unit(tag, x, y=36.0):
    return SimpleNamespace(tag=tag, pos=SimpleNamespace(x=x, y=y), radius=0.4)


@pytest.fixture
def rounds():
    """The walkable ground of the micro arena v6."""
    walkable = np.zeros((72, 88), dtype=bool)
    walkable[23:49, 19:69] = True
    return Rounds(walkable)


def test_a_round_starts_with_new_units_and_attacks_the_other_side(rounds):
    assert rounds.update(100, [unit(1, 28), unit(2, 28)], [], killed=False)
    assert rounds.mission.place == pytest.approx((60, 36))
    assert not rounds.update(104, [unit(2, 30)], [], killed=True)  # one died
    rounds.update(108, [unit(2, 30)], [unit(9, 50)], killed=False)
    assert rounds.mission.place == (50, 36)
    rounds.update(112, [unit(2, 30)], [], killed=False)
    assert rounds.mission.place == (50, 36)  # where we last saw them
    assert rounds.update(500, [unit(5, 60)], [], killed=False)
    assert rounds.mission.place == pytest.approx((28, 36))


def test_every_kill_starts_the_time_again(rounds):
    rounds.update(100, [unit(1, 28)], [], killed=False)
    assert rounds.time_left(100) == ROUND / battle.TIME_LIMIT
    assert rounds.time_left(100 + ROUND // 2) == ROUND / 2 / battle.TIME_LIMIT
    rounds.update(1000, [unit(1, 28)], [], killed=True)
    assert rounds.time_left(1000) == ROUND / battle.TIME_LIMIT and rounds.time_left(5000) == 0


def test_units_that_the_model_does_not_know_attack_move():
    allowed = np.ones((3, N_ACTIONS), dtype=bool)
    allowed[2, ATTACK_MOVE] = False  # no enemy known
    assert with_attack_moves(np.array([0, 0, 0]), [MARINE, HELLION, HELLION], allowed).tolist() == [0, ATTACK_MOVE, ATTACK_PLACE]


def test_the_model_commands_exactly_what_it_was_taught():
    kinds = list(range(1, 200))
    actions = with_attack_moves(np.zeros(len(kinds)), kinds, np.ones((len(kinds), N_ACTIONS), dtype=bool))
    assert [kind for kind, action in zip(kinds, actions) if action == 0] == [MARINE, REAPER, GHOST, MARAUDER]


@pytest.mark.parametrize("known", [N_INPUTS - 5, N_INPUTS])
def test_an_old_model_gets_only_the_inputs_that_it_knows(known):
    seen = []

    class Model:
        def predict(self, rows, deterministic):
            seen.append(rows)
            return np.zeros(len(rows), int), None

    bot = SimpleNamespace(model=Model(), known=known, abilities=(), withheld=set())
    LadderBot.choose(bot, np.arange(2 * N_INPUTS).reshape(2, N_INPUTS), np.ones((2, N_ACTIONS), bool))
    assert seen[0].shape == (2, known + N_ACTIONS)
    assert seen[0][0, :known].tolist() == list(range(known)) and (seen[0][:, known : known + USE] == 1).all()


MODEL = MOVE_PLACE  # what the model always says here


@pytest.mark.parametrize("kind, way, enemies, chosen", [
    ("attack", 1, 0, ATTACK_PLACE), ("attack", 1, 1, MODEL), ("defend", 0, 0, KEEP), ("defend", 0, 1, MODEL), ("retreat", 1, 0, MODEL),
    ("defend", 1, 0, STEPS + 2),  # back to the north
])
def test_without_a_known_enemy_the_bot_does_what_its_mission_says(kind, way, enemies, chosen):
    model = SimpleNamespace(predict=lambda rows, deterministic: (np.full(len(rows), MODEL), None))
    inputs = np.zeros((1, N_INPUTS))
    inputs[0, INPUTS.index(f"mission.{kind}")], inputs[0, INPUTS.index("enemies1.present")] = 1, enemies
    inputs[0, INPUTS.index("mission.way")], inputs[0, INPUTS.index("mission.path_y")] = way, 1
    bot = SimpleNamespace(model=model, known=N_INPUTS, abilities=(), withheld=set())
    assert LadderBot.choose(bot, inputs, np.ones((1, N_ACTIONS), bool)).tolist() == [chosen]


def test_the_bot_offers_the_model_only_what_it_was_taught():
    seen = []
    model = SimpleNamespace(predict=lambda rows, deterministic: (seen.append(rows), (np.zeros(len(rows), int), None))[1])
    inputs, allowed = a_unit_with("Stimpack (Marine)", "To Hellbat")
    bot = SimpleNamespace(model=model, known=N_INPUTS, abilities=STIMPACK, withheld=set())
    LadderBot.choose(bot, inputs, allowed)
    assert bot.withheld == {"To Hellbat"}
    flags = seen[0][0, N_INPUTS + USE :].reshape(-1, AIMS)
    assert flags[0].all() and not flags[1:].any() and allowed[0].all()


def test_the_zip_has_every_file_that_its_files_import():
    ours = {path.stem for path in ROOT.glob("*.py")}
    for file in FILES:
        tree = ast.parse(Path(ROOT / file).read_text(encoding="utf-8"))
        names = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        names |= {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        assert {f"{name}.py" for name in names & ours} <= FILES.keys(), file
