"""Learning from fights between armies, without the game."""
import json
from pathlib import Path
from types import SimpleNamespace

import gymnasium as gym
import numpy as np
import pytest
import torch
from stable_baselines3 import PPO

import abilities
import army_env
import army_test
import battle
import train
from army_env import CLOSER, MISSION, TAKEN, WON, Reward, damage_dealt
from policy import PossibleActions
from seats import SeatRows, make_policy
from view import N_ACTIONS, N_INPUTS


def unit(tag, health=50, cooldown=0, target=0):
    return SimpleNamespace(tag=tag, health=health, shield=0, weapon_cooldown=cooldown, engaged_target_tag=target)


def side(*units):
    return {u.tag: u for u in units}


def test_damage_goes_to_the_units_that_shot():
    before = side(unit(1), unit(2), unit(3, cooldown=9, target=11))
    now = side(unit(1, cooldown=14, target=11), unit(2, cooldown=14, target=11), unit(3, cooldown=5, target=11))
    assert damage_dealt(before, now, {11: 12, 12: 5}) == {1: 6, 2: 6}


def test_reward_for_damage():
    ours, theirs = side(unit(1), unit(2)), side(unit(11, 40), unit(12, 40))
    reward = Reward([1, 2], ours, theirs, np.array([10.0, 10.0]))
    after = side(unit(1, 50, 14, 11), unit(2, 30)), side(unit(11, 32), unit(12, 40))
    first, second = reward.step(*after)
    army = 8 / 80 - TAKEN * 20 / 100
    assert first == pytest.approx(army / 2 + (2 * 8 / 80) / 2)
    assert second == pytest.approx(army / 2 - TAKEN * 20 / 50 / 2)
    assert first + second == pytest.approx(2 * army)  # what the units get for themselves adds up to the army's
    whole = Reward([1, 2], ours, theirs, np.array([10.0, 10.0]), own_part=0).step(*after)
    assert whole == pytest.approx([army, army])


def test_the_dead_get_what_the_army_earns():
    reward = Reward([1, 2], side(unit(1), unit(2)), side(unit(11, 40)), np.ones(2))
    reward.step(side(unit(1)), side(unit(11, 40)))
    _, dead = reward.step(side(unit(1, 50, 14, 11)), side(unit(11, 30)))
    assert dead == pytest.approx(0.5 * 10 / 40)


def test_coming_closer_pays_once():
    reward = Reward([1, 2], side(unit(1), unit(2)), side(unit(11)), np.array([20.0, 10.0]))
    assert reward.closer(np.array([10.0, 12.0])) == pytest.approx([CLOSER / 2, 0])
    assert reward.closer(np.array([15.0, 10.0])) == pytest.approx([0, 0])
    del reward.ours[1]  # from now on only the second unit lives
    assert reward.closer(np.array([0.0])) == pytest.approx([0, CLOSER])


def test_winning_is_worth_more_than_anything_before():
    assert Reward.end(True, 1) == WON + MISSION and Reward.end(False, 0.5) == -WON + MISSION / 2
    assert Reward.end(True, 1) - Reward.end(False, 1) > CLOSER + TAKEN


class FakeGame:
    """Stands in for battle.Game: every decision kills one Zergling, unless `losing`: then one Marine.

    rides: who is in a Medivac after each decision."""

    rides, inside = (), frozenset()

    def __init__(self, losing=False):
        self.losing, self.maps, self.stages = losing, [], []
        places = [SimpleNamespace(kind="open"), SimpleNamespace(kind="ramp")]
        self.ground = SimpleNamespace(places=lambda each, seed: places)
        self.types = SimpleNamespace(
            name={48: "Marine", 105: "Zergling"},
            army_value=lambda army: sum({"Marine": 50, "Zergling": 25}[name] * count for name, count in army.items())
        )
        self.unit_data = self.start_raw = self.client = self.observation = None

    def start(self, path, seed):
        self.maps.append(path)

    def stage(self, ours, theirs, place, side, seed, upgrades):
        self.stages.append((place.kind, side, seed))
        self.frames = 0
        self.ours, self.theirs = (
            {t: self._unit(t, kind, alliance) for t in range(first, first + sum(army.values()))}
            for army, first, kind, alliance in ((ours, 1, 48, 1), (theirs, 101, 105, 4))
        )

    def _unit(self, tag, kind, alliance):
        return SimpleNamespace(
            tag=tag, unit_type=kind, alliance=alliance, pos=SimpleNamespace(x=float(tag), y=float(kind)), health=40,
            shield=0, weapon_cooldown=0, engaged_target_tag=0, radius=0.4,
        )

    def run(self, work):
        with pytest.raises(StopIteration) as end:
            work.send(None)
        return end.value.value

    def step(self, orders):
        self.orders = orders
        side = self.ours if self.losing else self.theirs
        del side[min(side)]
        self.ours, self.theirs = dict(self.ours), dict(self.theirs)
        self.frames += battle.GAME_STEP
        self.inside, self.rides = (self.rides[0], self.rides[1:]) if self.rides else (frozenset(), ())

    @property
    def outside(self):
        return {tag: u for tag, u in self.ours.items() if tag not in self.inside}

    @property
    def units(self):
        return [*self.ours.values(), *self.theirs.values()]

    @property
    def over(self):
        return not (self.ours and self.theirs)

    def result(self):
        return {"ours_left": {"Marine": len(self.ours)}, "theirs_left": {"Zergling": len(self.theirs)},
                "won": not self.theirs, "end": "kills", "frames": self.frames}


class FakeView:
    """Sees nothing but that a unit lives."""

    def __init__(self, unit_data, start_raw):
        pass

    def reset(self):
        self.asked = None

    kinds = terrain = None

    async def observe(self, client, observation, ours, missions, time_left, hidden):
        assert self.asked is None and len(missions) == len(ours) and 0 <= time_left <= 1
        self.asked, self.hidden, self.missions = len(ours), hidden, missions
        return np.ones((len(ours), N_INPUTS), np.float32), np.ones((len(ours), N_ACTIONS), bool)

    def orders(self, actions):
        assert len(actions) == self.asked
        self.asked = None
        return []

    def way(self):
        return np.ones(self.asked)


@pytest.fixture(autouse=True)
def fake_view(monkeypatch):
    monkeypatch.setattr(army_env, "View", FakeView)


FIGHT = {"a": army_test.Fight({"Marine": 3}, {"Zergling": 4}, "Zerg")}


def play(env):
    observations, rewards = [env.reset(seed=1)[0]], []
    while True:
        observation, reward, over, _, info = env.step(np.zeros(env.seats, dtype=int))
        observations.append(observation)
        rewards.append(reward)
        if over:
            return observations, np.array(rewards), info


def test_a_unit_in_a_medivac_has_an_empty_seat_until_it_is_dropped():
    game = FakeGame()
    game.rides = ({2}, {2})
    observations, rewards, info = play(army_env.ArmyEnv(FIGHT, [Path("m")], seats=3, game=game))
    assert [o.any(axis=1).tolist() for o in observations[:-1]] == [[True] * 3, *[[True, False, True]] * 2, [True] * 3]
    assert info["won"] and info["ours_value_left"] == 150 and (rewards[-1] > 1).all()  # it shares in the win


def test_a_fight_that_is_won():
    observations, rewards, info = play(army_env.ArmyEnv(FIGHT, [Path("m")], seats=5, game=FakeGame()))
    assert len(rewards) == 4 and info["decisions"] == 4
    assert [o.any(axis=1).tolist() for o in observations[:-1]] == [[True] * 3 + [False] * 2] * 4
    assert not observations[-1].any()
    assert (info["won"], info["ours_value_left"], info["theirs_value_left"]) == (True, 150, 0)
    assert info["picked"]["keep"] == sum(info["picked"].values()) == 12
    assert (rewards[-1][:3] > 1).all() and not rewards[:, 3:].any()


def test_the_seats_of_dead_units_stay_empty():
    env = army_env.ArmyEnv(FIGHT, [Path("m")], seats=3, game=FakeGame(losing=True))
    observations, rewards, info = play(env)
    assert [o.any(axis=1).tolist() for o in observations] == [
        [True, True, True], [False, True, True], [False, False, True], [False, False, False]
    ]
    assert not info["won"] and info["picked"]["keep"] == 6 and (rewards[-1] < -0.9).all()


def test_maps_places_and_sides_vary(monkeypatch):
    monkeypatch.setattr(army_env, "FIGHTS_PER_GAME", 3)
    maps = [Path(name) for name in "mnop"]
    games = [army_env.ArmyEnv(FIGHT, maps, seats=3, game=FakeGame(), number=n) for n in range(6)]
    for number, env in enumerate(games):
        env.reset(seed=number)
        for _ in range(59):
            env.reset()
        assert {(kind, side) for kind, side, _ in env.game.stages} == {(k, s) for k in ("open", "ramp") for s in (1, 2)}
        assert len({seed for _, _, seed in env.game.stages}) == 60
    for now in zip(*(env.game.maps for env in games), strict=True):
        assert sorted(now.count(m) for m in maps) == [1, 1, 2, 2]  # at every moment
    assert all(env.game.maps.count(m) == 5 for env in games for m in maps)


def test_the_name_of_a_fight_says_who_commands_its_enemies(monkeypatch):
    script = lambda name: lambda types: SimpleNamespace(reset=lambda: None, __call__=None, name=name)
    monkeypatch.setattr(battle, "SCRIPTS", {name: script(name) for name in battle.SCRIPTS})
    names = ["a", "a against focus-fire", "a against attack-move-stim"]
    env = army_env.ArmyEnv({name: FIGHT["a"] for name in names}, [Path("m")], seats=3, game=FakeGame())
    met = set()
    for _ in range(40):
        env.reset(seed=None)
        met.add((env.kind, env.enemy.name))
    assert met == {("a", "attack-move"), ("a against focus-fire", "focus-fire"),
                   ("a against attack-move-stim", "attack-move-stim")}
    assert env._info()["fight"] == env.kind
    for name in names:
        assert army_test.name_in_training(*army_test.fight_and_opponent(name)) == name


def test_each_fight_is_tested_against_the_script_of_its_name(tmp_path, monkeypatch):
    commands = []
    monkeypatch.setattr(train.subprocess, "run", lambda command, **_: commands.append(command))
    options = SimpleNamespace(maps=["m"], runs=tmp_path, map_folder=tmp_path, image="i", fog=True)
    train._test(tmp_path, tmp_path / "model.zip", options, ["a", "b against focus-fire", "c"], "--draw")
    first, second = commands
    assert first[first.index("--fights") + 1:first.index("--maps")] == ["a", "c"] and "--opponent" not in first
    assert second[second.index("--fights") + 1:second.index("--maps")] == ["b"]
    assert second[-3:] == ["--draw", "--opponent", "focus-fire"]


def test_the_result_is_the_average_of_the_last_snapshots(tmp_path):
    def fight(decisions, won, policy="army/a", problem=None, opponent="attack-move"):
        return json.dumps({"policy": policy, "fight": "x", "decisions": decisions, "won": won, "problem": problem,
                           "opponent": opponent})

    lines = [fight(n, n > 3) for n in range(1, 8) for _ in range(2)]
    lines += [fight(7, False), fight(7, False), fight(9, True, "army/b")]
    lines += [fight(9, True, problem="frozen"), fight(None, True)]
    (tmp_path / "one.jsonl").write_text("\n".join(lines))
    result = train.average_of_last(train.records(tmp_path, "army/a"), ["x"])
    assert result == {"x": {"trained": True, "won": 0.7, "lowest": 0.0, "highest": 1.0,
                            "snapshots": {3: 0.0, 4: 1.0, 5: 1.0, 6: 1.0, 7: 0.5}}}
    # The same fight against another script counts apart
    (tmp_path / "two.jsonl").write_text(fight(7, False, opponent="focus-fire"))
    both = train.average_of_last(train.records(tmp_path, "army/a"), ["x"])
    assert both["x"] == result["x"]
    assert (both["x against focus-fire"]["won"], both["x against focus-fire"]["trained"]) == (0, False)


def test_the_last_snapshots_play_what_they_did_not_train_on(tmp_path):
    (tmp_path / "snapshots").mkdir()
    for n in range(1, 8):
        (tmp_path / "snapshots" / f"{n:010}.zip").touch()
    first, second, third = army_test.FIRST
    todo = train.untrained(tmp_path, [first], [])
    assert [(int(path.stem), fights) for path, fights in todo] == [(n, [second, third]) for n in range(3, 8)]
    # After a run went on, only what is missing
    played = [{"decisions": n, "fight": name} for n in range(3, 7) for name in (second, third)]
    assert [(int(p.stem), f) for p, f in train.untrained(tmp_path, [first], played)] == [(7, [second, third])]
    assert not train.untrained(tmp_path, [first, second, third], [])


def test_units_do_not_know_about_hidden_enemies(monkeypatch):
    class HalfSeen:
        def __init__(self, theirs):
            self.seen = min(u.tag for u in theirs)

        def look(self, units, kinds, terrain):
            return frozenset(u.tag for u in units if u.tag > self.seen and u.alliance == 4), "where one is"

    monkeypatch.setattr(army_env, "Sight", HalfSeen)
    env = army_env.ArmyEnv(FIGHT, [Path("m")], seats=3, game=FakeGame(), fog=True)
    env.reset(seed=0)
    assert env.view.hidden == {102, 103, 104} and env.view.missions == ["where one is"] * 3
    clear = army_env.ArmyEnv(FIGHT, [Path("m")], seats=3, game=FakeGame())
    clear.reset(seed=0)
    assert not clear.view.hidden
    # The reward still counts every enemy
    assert np.allclose(env.step([0] * 3)[1], clear.step([0] * 3)[1])


def test_only_healing_can_be_left_to_the_game():
    assert {a.name for a in abilities.ABILITIES if a.by_itself} == {"Heal"}  # else --game-heals would have to name more
    for game_heals, left in ((True, {"Heal"}), (False, set())):
        env = army_env.ArmyEnv(FIGHT, [Path("m")], seats=3, game=FakeGame(), game_heals=game_heals)
        env.reset(seed=0)
        assert env.view.left == left


def test_the_learning_rate_falls():
    def rates(fall_from):
        options = SimpleNamespace(decisions=100, fall_from=fall_from, rate=3e-4)
        return [round(train.rate_at(n, options) * 1e4, 3) for n in (0, 50, 75, 100, 101)]

    assert rates(None) == [3, 3, 3, 3, 3] and rates(0.5) == [3, 3, 1.65, 0.3, 0.3]
    assert rates(0) == [3, 1.65, 0.975, 0.3, 0.3]


class Choices:
    """Four games with two seats. Only action 1 or 2 is possible, and action 3 would be best."""

    num_envs, render_mode = 4, None
    observation_space = gym.spaces.Box(-np.inf, np.inf, (N_INPUTS + N_ACTIONS,), np.float32)
    action_space = gym.spaces.Discrete(N_ACTIONS)

    def seed(self, seed):
        pass

    def reset(self):
        row = np.zeros(N_INPUTS + N_ACTIONS, dtype=np.float32)
        row[[0, N_INPUTS + 1, N_INPUTS + 2]] = 1
        return np.tile(row, (4, 2, 1))

    def step_async(self, actions):
        assert np.isin(actions, (1, 2)).all()
        self.actions = actions

    def step_wait(self):
        return self.reset(), (self.actions == 2).astype(float), np.ones(4, bool), [{"decisions": 1}] * 4


def test_the_policy_never_picks_what_is_impossible_and_learns(tmp_path):
    model = make_policy(SeatRows(Choices(), 2), PossibleActions, n_steps=64, batch_size=128, seed=0, learning_rate=3e-3)
    model.learn(6000)
    row = torch.tensor(Choices().reset()[0, :1])
    shares = model.policy.get_distribution(row).distribution.probs[0].detach().numpy()
    assert shares[2] > 0.9 and shares[[1, 2]].sum() == pytest.approx(1, abs=1e-5)
    model.decisions = 7
    model.save(tmp_path / "m.zip")
    loaded = PPO.load(tmp_path / "m.zip")
    assert loaded.decisions == 7 and loaded.predict(row.numpy(), deterministic=True)[0] == 2


def test_the_network_does_not_see_the_flags():
    model = make_policy(SeatRows(Choices(), 2), PossibleActions, n_steps=8, batch_size=16)
    row = torch.tensor(Choices().reset()[0, :1])
    other = row.clone()
    other[0, N_INPUTS:] = 1
    assert model.policy.predict_values(row) == model.policy.predict_values(other)


def test_names_of_models():
    names = {
        "C:/p/runs/army/first/model.zip": "army/first", "C:/p/runs/army/first/best.zip": "army/first/best",
        "C:/p/runs/army/first/snapshots/0000500000.zip": "army/first", "C:/x/y.zip": "x/y",
    }
    assert {path: army_test.name_of(Path(path)) for path in names} == names


def test_sets():
    assert len(army_test.SETS["v1"][0]) == 12 and len(army_test.SETS["first-training"][0]) == 3
    assert army_test.set_of("10 Marine vs 20 Zergling", "ramp") == "first-training"
    assert army_test.set_of("10 Marine vs 10 Marine", "open") == "v1"
    assert army_test.set_of("10 Marine vs 10 Marine", "base") == "base-v1"
    assert army_test.set_of("10 Marine vs 20 Zergling", "base") is None


@pytest.mark.parametrize("arguments, message", [
    (["old", "--fights", "10 Marine vs 20 Zergling"], "exists"), (["new"], "--fights is needed"),
    (["new", "--fights", "14 Marine + 3 Marauder vs 14 Marine + 3 Marauder"], "never trained on"),
    (["new", "--fights", "14 Marine + 3 Marauder vs 14 Marine + 3 Marauder against focus-fire"], "never trained on"),
    (["new", "--fights", "10 Marine vs 21 Zergling"], "no fight"),
    (["new", "--fights", "10 Marine vs 20 Zergling against nobody"], "comes one of"),
    (["new", "--fights", "10 Marine vs 20 Zergling against attack-move"], "comes one of"),
    (["new", "--fights", "10 Marine vs 20 Zergling against attack-move-stim"], "no Stimpack"),
])
def test_runs_that_must_not_start(tmp_path, monkeypatch, capsys, arguments, message):
    (tmp_path / "army/old").mkdir(parents=True)
    monkeypatch.setattr("sys.argv", ["train.py", *arguments, "--runs", str(tmp_path)])
    with pytest.raises(SystemExit):
        train.main()
    assert message in capsys.readouterr().err


def test_training_uses_no_held_out_maps():
    assert len(train.TRAINING_MAPS) == 4 and not set(train.TRAINING_MAPS) & army_test.HELD_OUT_MAPS
