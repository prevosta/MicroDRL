"""Learning to play like a rule, without the game."""
from types import SimpleNamespace

import gymnasium as gym
import numpy as np
import pytest
import torch

import army_env
import train
from lessons import (
    AS_IT_WAS, RULES, Kept, aim, as_an_attack, fights_of, give_lessons, kite, kite_with_stim, record, returns_of, step_back, teach_actions,
    teach_values,
)
from offers import STIMPACK, limit_rows
from policy import PossibleActions
from seats import SeatRows, make_policy
from view import ATTACK_ENEMY, ATTACK_MOVE, BLOCKS, INPUTS, MOVE_PLACE, N_ACTIONS, N_INPUTS, STEPS, USE


def test_returns_end_with_the_fight():
    rewards = np.array([[1.0, 0], [2, 1], [4, 0], [8, 1]])
    dones = np.array([[False, False], [True, False], [False, False], [False, True]])
    returns, seen = returns_of(rewards, dones, 0.5)
    assert returns.tolist() == [[2, 0.625], [2, 1.25], [8, 0.5], [8, 1]]
    assert seen.tolist() == [[True, True], [True, True], [False, True], [False, True]]  # its last fight goes on


class Shown:
    """Two games with two seats, in fights of 5 decisions. The first input says which action the rule takes."""

    num_envs, render_mode = 2, None
    observation_space = gym.spaces.Box(-np.inf, np.inf, (N_INPUTS + N_ACTIONS,), np.float32)
    action_space = gym.spaces.Discrete(N_ACTIONS)

    def __init__(self):
        self.rng, self.played = np.random.default_rng(0), []

    def seed(self, seed):
        pass

    def reset(self):
        self.step_number = 0
        return self._look()

    def _look(self):
        self.right = self.rng.integers(1, 4, (2, 2))
        seen = np.zeros((2, 2, N_INPUTS + N_ACTIONS), np.float32)
        seen[:, :, 0] = self.right
        seen[:, :, N_INPUTS : N_INPUTS + 4] = 1
        seen[1, 1] = 0  # a dead unit
        return seen

    def step_async(self, actions):
        self.played.append(actions)

    def step_wait(self):
        self.step_number += 1
        over = self.step_number % 5 == 0
        rewards = np.full((2, 2), float(over), np.float32)
        return self._look(), rewards, np.full(2, over), [{"won": True, "decisions": 5}] * 2


@pytest.mark.parametrize("lessons", [1, 2])
def test_a_policy_learns_the_rule_and_what_it_earns(monkeypatch, lessons):
    monkeypatch.setattr("lessons.BATCH", 64)  # for the few examples here
    monkeypatch.setitem(RULES, "made up", lambda inputs, allowed: inputs[:, 0].astype(int))
    rows = SeatRows(Shown(), 2)
    model = make_policy(rows, PossibleActions, n_steps=8, batch_size=8, gamma=0.5, seed=0)
    report = give_lessons(model, "made up", fights=400, lessons=lessons)
    *shown, value = report
    assert [r["examples"] for r in shown] == [3000 * (n + 1) for n in range(lessons)] and value["examples"] == 3000
    assert shown[0]["won"] == 1
    assert shown[-1]["same_first_choice"] > 0.98 and shown[-1]["mean_probability"] > 0.9
    # PPO goes on from there, with an optimizer that starts fresh
    assert not model.policy.optimizer.state
    model.learn(32)


def test_each_decision_belongs_to_the_fight_that_it_was_in():
    dones = np.array([[False, False, True, True], [True, True, False, False], [False, False, True, True], [False] * 4])
    infos = [[{}, {}, {"fight": "b"}, {}], [{"fight": "a"}, {}, {}, {}], [{}, {}, {"fight": "c"}, {}], [{}] * 4]
    assert fights_of(dones, infos, 2).tolist() == [
        ["a", "a", "b", "b"], ["a", "a", "c", "c"], [None, None, "c", "c"], [None] * 4,
    ]


class TwoKinds(Shown):
    """The second game always plays another fight. The second input tells them apart."""

    def _look(self):
        seen = super()._look()
        seen[1, 0, 1] = 1
        return seen

    def step_wait(self):
        *rest, infos = super().step_wait()
        return *rest, [info | {"fight": name} for info, name in zip(infos, ("new", "old"))]


def test_a_rule_teaches_some_fights_and_the_others_stay(monkeypatch):
    monkeypatch.setattr("lessons.BATCH", 64)
    monkeypatch.setitem(RULES, "made up", lambda inputs, allowed: inputs[:, 0].astype(int))
    monkeypatch.setitem(RULES, "wrong", lambda inputs, allowed: 4 - inputs[:, 0].astype(int))
    rows = SeatRows(TwoKinds(), 2)
    model = make_policy(rows, PossibleActions, n_steps=8, batch_size=8, gamma=0.5, seed=0)
    give_lessons(model, "made up", fights=400, lessons=1)
    give_lessons(model, "wrong", fights=400, lessons=2, only=("new",))
    seen = np.concatenate([rows.reset() for _ in range(100)])
    seen = seen[seen.any(axis=1)]
    chosen, first, old = model.predict(seen, deterministic=True)[0], seen[:, 0], seen[:, 1] == 1
    assert (chosen == first)[old].mean() > 0.95 and (chosen == 4 - first)[~old].mean() > 0.95


def test_aim_is_an_opinion_only_on_loaded_units_with_enemies_in_range():
    inputs, allowed = np.zeros((4, N_INPUTS)), np.ones((4, N_ACTIONS), bool)
    inputs[:, INPUTS.index("unit.range")] = 0.5
    enemies = inputs[:, BLOCKS["enemies"]].reshape(4, 8, -1)
    enemies[:, :3, 0] = 1  # there
    enemies[:, :, 5], enemies[:, :, 9] = 0.9, 0.5  # far away, and shooting from afar
    enemies[:3, :3, 5] = 0.4, 0.3, 0.9  # the third is out of range
    enemies[:, :3, 6] = 0.5, 0.2, 0.1
    inputs[:, BLOCKS["enemies"]] = enemies.reshape(4, -1)
    allowed[:, ATTACK_ENEMY + 3 :] = False
    inputs[1, INPUTS.index("unit.cooldown")] = 0.3
    allowed[2, ATTACK_ENEMY + 1] = False
    # loaded; reloading; the weakest is hidden; nobody in range
    assert aim(inputs, allowed).tolist() == [ATTACK_ENEMY + 1, -1, ATTACK_ENEMY, -1]


def test_without_an_opinion_of_the_rule_a_unit_stays_as_it_was(monkeypatch):
    monkeypatch.setattr("lessons.BATCH", 64)
    monkeypatch.setitem(RULES, "made up", lambda inputs, allowed: inputs[:, 0].astype(int))
    monkeypatch.setitem(RULES, "only 3", lambda inputs, allowed: np.where(inputs[:, 0] == 3, 0, -1))
    rows = SeatRows(TwoKinds(), 2)
    model = make_policy(rows, PossibleActions, n_steps=8, batch_size=8, gamma=0.5, seed=0)
    give_lessons(model, "made up", fights=400, lessons=1)
    give_lessons(model, "only 3", fights=400, lessons=2, only=("new", "old"))
    seen = np.concatenate([rows.reset() for _ in range(100)])
    seen = seen[seen.any(axis=1)]
    assert (model.predict(seen, deterministic=True)[0] == np.where(seen[:, 0] == 3, 0, seen[:, 0])).mean() > 0.95


def test_the_rule_can_count_more_than_staying_as_it_was():
    """The same situation, shown once by the rule and three times as before: the weight decides who is followed."""
    seen = np.zeros((4000, N_INPUTS + N_ACTIONS), np.float32)
    seen[:, N_INPUTS : N_INPUTS + 4] = 1
    taught = np.arange(4000) % 4 == 0
    shown = np.where(taught, 1, 2)
    for weight, follows in ((1, 0), (10, 1)):
        policy = make_policy(SeatRows(Shown(), 2), PossibleActions, n_steps=8, batch_size=8, seed=0).policy
        report = teach_actions(policy, seen, shown, taught=taught, weight=weight)
        assert report["same_where_the_rule_teaches"] == follows


def test_two_rules_teach_their_own_parts_and_fights(monkeypatch):
    """One rule speaks on 3 in the old fights, one on 1 and 3 in the new ones, where a third one that comes later is not
    heard on 3. All else stays, though little of it is kept."""
    monkeypatch.setattr("lessons.BATCH", 64)
    says = {"made up": lambda first: first, "3 to 0": lambda first: np.where(first == 3, 0, -1),
            "1 to 2": lambda first: np.where(first == 1, 2, np.where(first == 3, 1, -1)),
            "late": lambda first: np.where(first == 3, 2, -1)}
    for name, say in says.items():
        monkeypatch.setitem(RULES, name, lambda inputs, allowed, say=say: say(inputs[:, 0].astype(int)))
    rows = SeatRows(TwoKinds(), 2)
    model = make_policy(rows, PossibleActions, n_steps=8, batch_size=8, gamma=0.5, seed=0)
    give_lessons(model, "made up", fights=400, lessons=1)
    report = give_lessons(model, ["3 to 0", "1 to 2", "late"], fights=400, lessons=2, keep=0.4, weight=[2, 1, 1],
                          only=[("old",), ("new",), ("new",)])
    assert report[1]["examples"] < 0.9 * 6000 and min(report[1]["same_by_rule"]) > 0.95
    assert len(report[1]["same_by_rule"]) == 2  # nothing was left for the late one
    seen = np.concatenate([rows.reset() for _ in range(100)])
    seen = seen[seen.any(axis=1)]
    first, old = seen[:, 0].astype(int), seen[:, 1] == 1
    right = np.where(old, np.array([0, 1, 2, 0])[first], np.array([0, 2, 2, 1])[first])
    assert (model.predict(seen, deterministic=True)[0] == right).mean() > 0.95


def test_a_rule_can_name_the_moments_to_stay_as_it_was(monkeypatch):
    """In the old fight, 3 is followed by 0. In the new one the same moments teach what the model did before."""
    monkeypatch.setattr("lessons.BATCH", 64)
    monkeypatch.setitem(RULES, "made up", lambda inputs, allowed: inputs[:, 0].astype(int))
    monkeypatch.setitem(RULES, "do", lambda inputs, allowed: np.where(inputs[:, 0] == 3, 0, -1))
    monkeypatch.setitem(RULES, "do not", lambda inputs, allowed: np.where(inputs[:, 0] == 3, AS_IT_WAS, -1))
    rows = SeatRows(TwoKinds(), 2)
    model = make_policy(rows, PossibleActions, n_steps=8, batch_size=8, gamma=0.5, seed=0)
    give_lessons(model, "made up", fights=400, lessons=1)
    give_lessons(model, ["do", "do not"], fights=400, lessons=2, keep=0.4, weight=[10, 10], only=[("old",), ("new",)])
    seen = np.concatenate([rows.reset() for _ in range(100)])
    seen = seen[seen.any(axis=1) & (seen[:, 0] == 3)]
    chosen, old = model.predict(seen, deterministic=True)[0], seen[:, 1] == 1
    assert (chosen[old] == 0).mean() > 0.95 and (chosen[~old] == 3).mean() > 0.95


def test_a_fight_can_be_held_with_more_weight(monkeypatch):
    monkeypatch.setattr("lessons.BATCH", 64)
    monkeypatch.setitem(RULES, "made up", lambda inputs, allowed: inputs[:, 0].astype(int))
    model = make_policy(SeatRows(TwoKinds(), 2), PossibleActions, n_steps=8, batch_size=8, gamma=0.5, seed=0)
    give_lessons(model, "made up", fights=400, lessons=1)
    report = give_lessons(model, ["stay"], fights=400, lessons=1, keep=0.4, weight=[3], only=[("old",)])[0]
    # All 1,000 decisions of the old fight, where one of the two units is dead, and 0.4 of the 2,000 of the other
    assert 1700 < report["examples"] < 1900 and report["same_by_rule"][0] > 0.95


def test_a_fight_can_be_held_as_another_model_plays_it(monkeypatch):
    monkeypatch.setattr("lessons.BATCH", 64)
    monkeypatch.setitem(RULES, "made up", lambda inputs, allowed: inputs[:, 0].astype(int))
    monkeypatch.setitem(RULES, "wrong", lambda inputs, allowed: 4 - inputs[:, 0].astype(int))
    rows = SeatRows(TwoKinds(), 2)
    better, model = (make_policy(rows, PossibleActions, n_steps=8, batch_size=8, gamma=0.5, seed=s) for s in (0, 1))
    give_lessons(better, "made up", fights=400, lessons=1)
    give_lessons(model, "wrong", fights=400, lessons=1)
    report = give_lessons(model, ["wrong"], fights=400, lessons=2, keep=0.4, only=[("new",)], like=(better, ("old",)))
    assert 4600 < report[1]["examples"] < 5000  # in each lesson 2,000 of the rule, and 0.4 of the 1,000 others
    seen = np.concatenate([rows.reset() for _ in range(100)])
    seen = seen[seen.any(axis=1)]
    chosen, first, old = model.predict(seen, deterministic=True)[0], seen[:, 0], seen[:, 1] == 1
    assert (chosen == first)[old].mean() > 0.95 and (chosen == 4 - first)[~old].mean() > 0.95


def test_examples_of_all_lessons_are_kept_as_the_game_offered_them():
    rng, kept, parts = np.random.default_rng(0), Kept(), []
    for count in (3, 5, 4):
        seen = rng.random((count, N_INPUTS + N_ACTIONS), np.float32)
        seen[:, N_INPUTS:] = rng.random((count, N_ACTIONS)) > 0.5
        parts.append((seen, rng.integers(0, 9, count), rng.integers(0, 3, count)))
        kept.add(*(part.copy() for part in parts[-1]))
        whole = [np.concatenate(part) for part in zip(*parts)]
        for names in ((), STIMPACK):  # taken out first, and there again after it was taught
            got, exact = kept.offered(names)[:].numpy(), limit_rows(whole[0].copy(), names)
            assert got.dtype == np.float32 and np.abs(got - exact).max() < 0.001
            assert (got[:, N_INPUTS:] == exact[:, N_INPUTS:]).all()
        assert (kept.shown == whole[1]).all() and (kept.taught == whole[2]).all()


def test_a_lesson_learns_the_same_from_observations_in_half_the_memory():
    """What to do changes at one point of a finely stepped input. Both pupils find it at the same place."""
    rng = np.random.default_rng(0)
    seen = np.zeros((20000, N_INPUTS + N_ACTIONS), np.float32)
    seen[:, :3], seen[:, N_INPUTS : N_INPUTS + 4] = rng.uniform(-3, 3, (len(seen), 3)), 1
    shown = np.where(seen[:, 0] > 0.4, 1, 2)
    kept = Kept()
    kept.add(seen, shown, np.ones(len(seen), int))
    choices, reports = [], []
    for observations in (seen, kept.offered(())):
        policy = make_policy(SeatRows(Shown(), 2), PossibleActions, n_steps=8, batch_size=8, seed=0).policy
        reports.append(teach_actions(policy, observations, shown))
        choices.append(policy.predict(seen, deterministic=True)[0])
    assert (choices[0] == shown).mean() > 0.98 and (choices[0] == choices[1]).mean() > 0.99
    assert abs(reports[0]["mean_probability"] - reports[1]["mean_probability"]) < 0.01


def test_two_can_teach_in_one_fight(monkeypatch):
    """A rule teaches some units and another model the rest, of which every decision is learned from."""
    monkeypatch.setattr("lessons.BATCH", 64)
    monkeypatch.setitem(RULES, "made up", lambda inputs, allowed: inputs[:, 0].astype(int))
    monkeypatch.setitem(RULES, "wrong", lambda inputs, allowed: 4 - inputs[:, 0].astype(int))
    monkeypatch.setitem(RULES, "threes", lambda inputs, allowed: np.where(inputs[:, 0] == 3, 2, -1))
    rows = SeatRows(TwoKinds(), 2)
    better, model = (make_policy(rows, PossibleActions, n_steps=8, batch_size=8, gamma=0.5, seed=s) for s in (0, 1))
    give_lessons(better, "made up", fights=400, lessons=1)
    give_lessons(model, "wrong", fights=400, lessons=1)
    fights = ("new", "old")
    report = give_lessons(model, ["threes", "like"], fights=400, lessons=2, keep=0.4, only=[fights, fights], weight=[1, 1],
                          like=(better, ()))
    assert 5800 < report[1]["examples"] <= 6000 and len(report[1]["same_by_rule"]) == 2  # all, and not 0.4 of them
    seen = np.concatenate([rows.reset() for _ in range(100)])
    seen = seen[seen.any(axis=1)]
    chosen, first = model.predict(seen, deterministic=True)[0], seen[:, 0]
    assert (chosen == np.where(first == 3, 2, first)).mean() > 0.95


@pytest.mark.parametrize("teach, hold_like, says", [
    ([["tanks-siege", "1", "a"], ["like", "1", "a"]], ["m"], None),
    ([["tanks-siege", "1", "a"]], ["m", "a"], None),
    ([["step-back", "1", "a"]], ["m", "a"], "only rules for Tanks"),
    ([["like", "1", "a"]], ["m", "a"], "only rules for Tanks"),
    ([["step-back", "1", "a"]], ["m"], "at least one fight"),
    ([["like", "1", "a"]], None, "needs the model"),
    ([["medivacs-wait", "1", "a"], ["like", "1", "a"]], ["m"], None),
])
def test_who_may_teach_where_another_model_holds(teach, hold_like, says):
    options = SimpleNamespace(copy=None, start="x", inside=True, keep_share=1, fights=["a", "b"], raids=None, teach=teach, hold_like=hold_like,
                              game_heals=any(name == "medivacs-wait" for name, *_ in teach))
    said = []
    train._check_teaching(SimpleNamespace(error=said.append), options)
    assert (not said) if says is None else says in said[0]


@pytest.mark.parametrize("rule, game_heals, says", [
    ("medivacs-wait", True, None), ("medivacs-wait", False, "nobody is healed"), ("heal", False, None), ("heal", True, "the game would heal"),
])
def test_either_the_game_heals_or_a_rule(rule, game_heals, says):
    said = []
    train._check_teaching(SimpleNamespace(error=said.append), SimpleNamespace(
        copy=None, start="x", inside=True, keep_share=1, fights=["a"], raids=None, teach=[[rule, "1", "a"]], hold_like=None, game_heals=game_heals))
    assert (not said) if says is None else says in said[0]


def test_a_rule_for_tanks_leaves_others_alone():
    inputs, allowed = np.zeros((3, N_INPUTS)), np.ones((3, N_ACTIONS), bool)
    inputs[:, INPUTS.index("unit.range")] = [1.3, 0.5, 0]  # a Tank, a Marine, a unit without a weapon
    inputs[[0, 2], INPUTS.index("abilities1.changes_form")] = 1
    for name, whole in (("tanks-siege", "step-back-siege"), ("tanks-step-back", "step-back")):
        assert RULES[name](inputs, allowed).tolist() == [np.asarray(RULES[whole](inputs, allowed))[0], -1, -1]
    assert RULES["tanks-siege"](inputs[1:], allowed[1:]).tolist() == [-1, -1]


def test_each_part_of_the_play_has_one_rule():
    """Loaded or not, somebody in range or not: aim, between and approach say together what kiting does."""
    rng = np.random.default_rng(0)
    inputs, allowed = rng.random((500, N_INPUTS)), np.ones((500, N_ACTIONS), bool)
    inputs[:, INPUTS.index("unit.cooldown")] *= rng.random(500) > 0.5
    inputs[:, INPUTS.index("unit.range")] = 0.15
    parts = np.array([RULES[name](inputs, allowed) for name in ("aim", "between", "approach")])
    spoken = parts >= 0
    # A loaded unit that is near a melee enemy also only aims; nobody says anything twice
    assert (spoken.sum(axis=0) == 1).all() and spoken.any(axis=1).all()
    assert (parts.max(axis=0) == RULES["kiting"](inputs, allowed)).all()


def test_the_own_part_is_the_same_everywhere():
    assert train.OWN_PART == army_env.OWN_PART


def test_values_are_learned_without_touching_the_actions(monkeypatch):
    monkeypatch.setattr("lessons.BATCH", 64)
    model = make_policy(SeatRows(Shown(), 2), PossibleActions, n_steps=8, batch_size=8, seed=0)
    # Hundreds of inputs that are always 1 would push all guesses together, and rounding decide how well it ends
    seen = np.zeros((4000, N_INPUTS + N_ACTIONS), np.float32)
    seen[:, N_INPUTS:] = 1
    seen[:, 0] = np.random.default_rng(0).normal(size=4000)
    before = model.policy.get_distribution(torch.as_tensor(seen[:9])).distribution.logits.clone()
    report = teach_values(model.policy, seen, np.zeros(4000, int), 2 * seen[:, 0] + 1)
    assert report["value_explained"] > 0.9
    assert torch.equal(before, model.policy.get_distribution(torch.as_tensor(seen[:9])).distribution.logits)


def test_when_the_rule_uses_stimpack():
    """The ability in slot 1 speeds up and costs 10 health."""
    inputs, allowed = np.zeros((5, N_INPUTS), np.float32), np.zeros((5, N_ACTIONS), bool)
    columns = ("unit.range", "unit.health", "abilities1.speeds_up", "abilities1.health", "enemies1.present",
               "enemies1.distance")
    inputs[:, [INPUTS.index(name) for name in columns]] = [
        (0.5, 0.45, 1, 1 / 3, 1, 0.59),
        (0.5, 0.45, 1, 1 / 3, 1, 0.61),  # too far
        (0.5, 0.20, 1, 1 / 3, 1, 0.30),  # too weak
        (0.5, 0.45, 0, 1 / 3, 1, 0.30),  # another ability
        (0.5, 0.45, 1, 1 / 3, 1, 0.30),  # not ready, or active
    ]
    allowed[:4, USE] = True
    assert (kite_with_stim(inputs, allowed) == USE).tolist() == [True, False, False, False, False]
    assert kite_with_stim(inputs, allowed)[1:].tolist() == kite(inputs, allowed)[1:]


def one_unit(cooldown, period, reach_of_unit, gap, reach):
    """The inputs of a unit with one enemy to its east. Cooldown and period in game frames, the rest in cells."""
    inputs, allowed = np.zeros((1, N_INPUTS)), np.ones((1, N_ACTIONS), dtype=bool)
    for name, value in (("cooldown", cooldown / 20), ("period", period / 20), ("range", reach_of_unit / 10)):
        inputs[0, INPUTS.index(f"unit.{name}")] = value
    for name, value in (("present", 1), ("x", gap / 10), ("distance", gap / 10), ("health", 0.5), ("reach", reach / 10)):
        inputs[0, INPUTS.index(f"enemies1.{name}")] = value
    allowed[0, ATTACK_ENEMY + 1 : ATTACK_ENEMY + 8] = False
    return inputs, allowed


@pytest.mark.parametrize("cooldown, period, range_, gap, reach, steps", [
    (25, 40, 5, 1, 0, True),  # a Hellion early in its long reload, where kiting stands still
    (39, 40, 5, 1, 0, False),  # its shot is not out yet
    (0, 40, 5, 1, 0, False),  # loaded
    (25, 40, 7, 5, 4, True),  # an enemy that shoots, but less far
    (25, 40, 5, 5, 6, False),  # one that shoots farther: stepping back only helps him
    (25, 40, 5, 5, 5, False),  # one that shoots as far
    (25, 40, 7, 6.5, 4, False),  # too far away to matter
])
def test_stepping_back_fits_any_unit(cooldown, period, range_, gap, reach, steps):
    seen = one_unit(cooldown, period, range_, gap, reach)
    action = step_back(*seen)[0]
    assert (STEPS <= action < ATTACK_ENEMY) == steps
    if steps:
        west = action
        seen[1][0, west] = False  # a wall there
        assert step_back(*seen)[0] != west
        seen[1][0, STEPS : STEPS + 8] = False  # walls all around
        assert step_back(*seen)[0] == ATTACK_ENEMY


def test_melee_units_attack_whom_they_touch_and_never_step_back():
    assert RULES["melee"](*one_unit(10, 24, 0.1, 0.05, 0.1)) == ATTACK_ENEMY
    assert RULES["melee"](*one_unit(10, 24, 0.1, 1, 0.1)) == ATTACK_MOVE


RAID, ATTACK, RETREAT, WAY = (INPUTS.index(f"mission.{name}") for name in ("raid", "attack", "retreat", "way"))


class WithRaids(Shown):
    """The second game plays raids of 10 decisions: 3 on the way to the place, 5 there and 2 on the way back. All others attack."""

    def __init__(self):
        super().__init__()
        self.resting = np.zeros(2, bool)
        self.rests = []  # for each step

    def set_attr(self, name, value, indices=None):
        assert name == "resting"
        self.resting[slice(None) if indices is None else indices] = value

    def _look(self):
        seen, moment = super()._look(), self.step_number % 10
        seen[0, :, ATTACK] = 1
        seen[1, 0, RETREAT if moment >= 8 else RAID] = 1
        seen[1, 0, WAY] = moment < 3 or moment >= 8
        seen[self.resting] = 0
        return seen

    def step_wait(self):
        self.rests.append(self.resting.copy())
        self.step_number += 1
        over = np.array([self.step_number % 5 == 0, self.step_number % 10 == 0]) & ~self.resting
        info = {"won": True, "decisions": 5}
        return self._look(), np.zeros((2, 2), np.float32), over, [
            info | {"fight": "fight"}, info | {"fight": "raid", "net_value": 10.0 * (self.step_number % 20 - 5), "workers_killed": 2}]


@pytest.mark.parametrize("fights, raids, rested", [(4, 6, 0), (20, 2, 1)])
def test_raids_beside_fights_in_a_lesson(fights, raids, rested):
    games = WithRaids()
    rule, before = (lambda inputs, allowed: np.where(inputs[:, RAID] > 0, 2, -1)), (lambda seen: np.ones(len(seen), int))
    seen, shown, taught, names, _, won, told = record(
        SeatRows(games, 2), [rule], fights, 0.5, player=lambda seen: np.zeros(len(seen), int), other=before, only=[("raid",)], raids=raids)
    # Each kind has as many battles as it was to have, and the game that is done waits for the other
    assert len(games.rests) == max(5 * fights, 10 * raids) and games.rests[-1].tolist() == [rested == 0, rested == 1]
    assert (names == "fight").sum() == 2 * 5 * fights and won == 1
    raid = names == "raid"
    assert raid.sum() == 7 * raids  # not the way there
    assert not (seen[raid, WAY] * seen[raid, RAID]).any()
    # Who is called goes back, whatever the rule and the model say
    back = seen[:, RETREAT] > 0
    assert (shown[back] == MOVE_PLACE).all() and back.sum() == 2 * raids
    assert (shown[raid & ~back] == 2).all() and (taught[raid & ~back] == 1).all() and (shown[~raid] == 1).all() and not taught[~raid].any()
    assert told["raids"] == raids and told["net_value"] == 0 + (10 * (0 if raids % 2 == 0 else 5)) and told["workers_killed"] == 2
    assert told["won"] == 0.5 and told["decisions"] == 10 * raids  # with the way there
    # On the way and back units walk, and there they do what the player says
    raider = [int(actions[1, 0]) for actions in games.played[:10]]
    assert raider == [MOVE_PLACE] * 3 + [0] * 5 + [MOVE_PLACE] * 2
    # The last examples of all are of both kinds
    assert 0 < (names[-40:] == "raid").sum() < 40


def test_a_model_that_holds_what_it_knows_sees_a_raid_as_an_attack():
    seen = np.zeros((3, N_INPUTS + N_ACTIONS), np.float32)
    seen[0, RAID], seen[1, ATTACK], seen[2, RETREAT] = 1, 1, 1
    shown = as_an_attack(seen)
    assert shown[:, [ATTACK, RAID, RETREAT]].tolist() == [[1, 0, 0], [1, 0, 0], [0, 0, 1]] and seen[0, RAID] == 1


def test_a_lesson_with_raids(monkeypatch):
    monkeypatch.setattr("lessons.BATCH", 64)
    monkeypatch.setitem(RULES, "made up", lambda inputs, allowed: inputs[:, 0].astype(int))
    monkeypatch.setitem(RULES, "wrong", lambda inputs, allowed: 4 - inputs[:, 0].astype(int))
    games = WithRaids()
    model = make_policy(SeatRows(games, 2), PossibleActions, n_steps=8, batch_size=8, gamma=0.5, seed=0)
    give_lessons(model, "made up", fights=400, lessons=1)
    assert model.missions == ["attack"]
    saw = []
    predict = model.predict
    monkeypatch.setattr(model, "predict", lambda rows, **how: saw.append(rows[:, RAID].any()) or predict(rows, **how))
    first, second, value = give_lessons(
        model, ["wrong", "stay"], fights=300, lessons=2, only=[("raid",), ("fight",)], weight=[2, 1], raids=(("raid",), 100))
    assert model.missions == ["attack", "raid", "retreat"]
    assert not any(saw[:1000]) and any(saw[1000:2000])  # it sees a raid only after it had a lesson on it
    assert first["on_raids"]["raids"] == 100 and first["on_raids"]["examples"] == 700
    assert first["on_raids"]["share_of_weight"] == round(2 * 700 / (2 * 700 + 3000), 3)
    assert value["examples"] == 3000  # none of raids
    monkeypatch.undo()
    games.resting[:], games.step_number = False, 4  # there
    seen = np.concatenate([games._look().reshape(4, -1) for _ in range(200)])
    seen = seen[seen.any(axis=1)]
    chosen, raid = model.predict(seen, deterministic=True)[0], seen[:, RAID] > 0
    assert (chosen == 4 - seen[:, 0])[raid].mean() > 0.9 and (chosen == seen[:, 0])[~raid].mean() > 0.9


@pytest.mark.parametrize("teach, raids, changes, says", [
    ([["raid", "3", "reapers-queen"], ["stay", "1", "hellions-stalkers"]], ["reapers-queen", "hellions-stalkers"], {}, None),
    ([["raid", "3", "reapers-queen"]], None, {}, "among --fights and --raids"),
    ([["raid", "3", "a"]], ["reapers-queen"], {}, "raid is only for them"),
    ([["step-back", "3", "reapers-queen"]], ["reapers-queen"], {}, "only raid, stay and like"),
    ([["raid", "3", "marines-bunker"]], ["marines-bunker"], {}, "never trained on"),
    ([["raid", "3", "reapers-queen"]], ["reapers-queen"], {"decisions": 100}, "no reward yet"),
])
def test_which_raids_can_be_taught(teach, raids, changes, says):
    options = SimpleNamespace(**{"copy": None, "start": "x", "inside": True, "keep_share": 1, "fights": ["a"], "raids": raids, "teach": teach,
                                 "hold_like": None, "game_heals": False, "decisions": 0, "resume": False, "lesson_raids": 50} | changes)
    said = []
    train._check_teaching(SimpleNamespace(error=said.append), options)
    if raids:
        train._check_raids(SimpleNamespace(error=said.append), options)
    assert (not said) if says is None else says in said[0]
