"""A model is offered only the abilities that it was taught. Without the game."""
from types import SimpleNamespace

import numpy as np
import pytest
from stable_baselines3 import PPO

import offers
from lessons import RULES, STAY, give_lessons
from offers import ABOUT, NAMES, STIMPACK, limit, limit_rows, of, used, withheld
from policy import PossibleActions
from seats import SeatRows, make_policy
from test_lessons import TwoKinds
from view import AIMS, BLOCKS, N_ACTIONS, N_INPUTS, SLOTS, USE

SIEGE = USE + AIMS * 1  # on itself, with the second slot


def a_unit_with(*names):
    """One unit that has these abilities and may do everything."""
    inputs = np.zeros((1, N_INPUTS), np.float32)
    slots = np.zeros((SLOTS, 15), np.float32)
    for slot, name in enumerate(names):
        slots[slot, :3], slots[slot, 3:] = (1, 0, 0.5), ABOUT[NAMES.index(name)]
    inputs[0, BLOCKS["abilities"]] = slots.ravel()
    return inputs, np.ones((1, N_ACTIONS), bool)


def test_every_ability_can_be_told_from_the_others():
    apart = np.abs(ABOUT[:, None] - ABOUT[None]).max(axis=2) + np.eye(len(ABOUT))
    assert apart.min() > 0.01


@pytest.mark.parametrize("name", NAMES)
def test_only_what_a_model_was_taught_is_offered(name):
    other = NAMES[NAMES.index(name) - 1]
    inputs, allowed = a_unit_with(other, name)
    left = limit(inputs, allowed.copy(), [name])
    assert left[0, :USE].all() and left[0, USE:].reshape(SLOTS, AIMS).all(axis=1).tolist() == [False, True, False]
    assert (limit(inputs, allowed.copy(), NAMES)[0, USE:].reshape(SLOTS, AIMS).all(axis=1) == [True, True, False]).all()
    assert not limit(inputs, allowed.copy(), ())[0, USE:].any()
    assert withheld(inputs, allowed, left) == {other} and not withheld(inputs, left, left)
    assert used(inputs, np.array([USE + AIMS])) == {name: 1} and used(inputs, np.array([USE])) == {other: 1}
    assert used(inputs, np.array([0])) == {}


def test_many_rows_are_limited_as_one_is(monkeypatch):
    monkeypatch.setattr(offers, "CHUNK", 7)
    rows = np.concatenate([np.concatenate(a_unit_with(name), axis=1) for name in NAMES * 3])
    whole, alone = limit_rows(rows.copy(), STIMPACK), [limit_rows(row[None].copy(), STIMPACK) for row in rows]
    assert (whole == np.concatenate(alone)).all()
    assert whole[:, N_INPUTS + USE :].any(axis=1).sum() == 6 and (whole[:, :N_INPUTS] == rows[:, :N_INPUTS]).all()


def test_the_file_of_a_model_says_what_it_was_taught(tmp_path, monkeypatch, capsys):
    model = make_policy(SeatRows(TwoKinds(), 2), PossibleActions, n_steps=8, batch_size=8)
    model.save(tmp_path / "old.zip")
    model.abilities = ["Siege", "Unsiege"]
    model.save(tmp_path / "new.zip")
    old, new = (PPO.load(tmp_path / f"{name}.zip") for name in ("old", "new"))
    assert of(new, tmp_path / "new.zip") == ("Siege", "Unsiege") and not capsys.readouterr().out
    assert of(old, tmp_path / "old.zip") == () and "offered none" in capsys.readouterr().out
    monkeypatch.setattr(offers.hashlib, "sha256", lambda data: SimpleNamespace(hexdigest=lambda: "15e2961f9ceff7d6" + "0" * 48))
    assert of(old, tmp_path / "old.zip") == STIMPACK


class Tanks(TwoKinds):
    """All may siege. In the first game a rule can teach it, the second plays another fight."""

    def _look(self):
        seen = super()._look()
        living = seen.any(axis=2)
        inputs, _ = a_unit_with("Stimpack (Marine)", "Siege")
        seen[living, BLOCKS["abilities"]] = inputs[0, BLOCKS["abilities"]]
        seen[living, N_INPUTS + SIEGE] = 1
        return seen


@pytest.mark.parametrize("rules, taught", [(["sieges", STAY], ["Siege"]), (["walks", STAY], [])])
def test_a_lesson_adds_the_abilities_that_its_rules_use(monkeypatch, rules, taught):
    monkeypatch.setattr("lessons.BATCH", 64)
    asked, learned = [], []

    def sieges(inputs, allowed):
        asked.append(allowed[:, SIEGE].all())  # a rule gets everything
        return np.full(len(inputs), SIEGE)

    monkeypatch.setitem(RULES, "sieges", sieges)
    monkeypatch.setitem(RULES, "walks", lambda inputs, allowed: np.full(len(inputs), 1))
    teach = lambda policy, seen, *rest: learned.append(np.array(seen[:])) or {}
    monkeypatch.setattr("lessons.teach_actions", teach)
    monkeypatch.setattr("lessons.teach_values", teach)
    games = Tanks()
    model = make_policy(SeatRows(games, 2), PossibleActions, n_steps=8, batch_size=8, seed=0)
    report = give_lessons(model, rules, fights=20, lessons=2, only=[("new",), ("old",)], weight=[1, 1])
    assert model.abilities == taught and all(asked)
    assert [list(r["uses_shown"]) for r in report[:2]] == [taught] * 2 and all(n > 50 for n in report[0]["uses_shown"].values())
    flags = [seen[:, N_INPUTS + SIEGE] for seen in learned]
    assert all((f == bool(taught)).all() for f in flags)  # what it learns from is what it will see
    played, steps = np.array(games.played), len(games.played) // 3
    assert not (played[:steps] == SIEGE).any()  # not taught yet
    assert (played[steps:] == SIEGE).any() == bool(taught)


def test_abilities_are_known_from_inputs_in_half_the_memory():
    """Moved by less than `ALIKE`, and no two abilities are nearly as near to each other."""
    assert np.abs(offers.ABOUT.astype(np.float16) - offers.ABOUT).max() < offers.ALIKE
    apart = np.abs(offers.ABOUT[:, None] - offers.ABOUT).max(axis=2) + 9 * np.eye(len(offers.NAMES))
    assert apart.min() > 50 * offers.ALIKE


def test_a_training_offers_only_these_abilities():
    rows = SeatRows(Tanks(), 2)
    assert rows.reset()[rows.living, N_INPUTS + SIEGE].all()
    rows.abilities = ["Unsiege"]
    assert not rows.reset()[:, N_INPUTS + SIEGE].any() and rows.living.tolist() == [True, True, True, False]
    rows.abilities = ["Siege"]
    assert rows.reset()[rows.living, N_INPUTS + SIEGE].all()
