"""Raids in the real game, with a second player and a hidden map."""
import math
from pathlib import Path

import pytest

import battle
from missions import TurnBack
from policy import ModelPolicy
from raid_test import RAIDS
from raids import HARVEST, HELP, N_WORKERS, OUTSIDE, SCRIPTS, SECOND, Defence, RaidGame, starts_of

pytestmark = pytest.mark.game


@pytest.fixture(scope="module")
def game():
    game = RaidGame()
    game.start(Path("/maps/PylonAIE_v4.SC2Map"), second=Defence(), hidden_map=True)
    game.all_bases = game.bases()
    game.base_to_raid = game.all_bases[0]
    yield game
    game.close()


def stage(game, name, number=0):
    way, jumps, start = starts_of(RAIDS[name], game.base_to_raid, number, 0)[0]
    game.stage_raid(RAIDS[name], game.base_to_raid, start, 0)
    return start


class Stand:
    def reset(self):
        pass

    def __call__(self, ours, theirs):
        return []


@pytest.mark.parametrize("name", RAIDS)
def test_how_a_raid_starts(game, name):
    raid, start = RAIDS[name], stage(game, name)
    ours, theirs = game.armies()
    crew = {"Marine": 4} if "Bunker" in raid.theirs else {}
    static = {"SpineCrawler", "Bunker", "PhotonCannon"}
    worker = {"Terran": "SCV", "Protoss": "Probe", "Zerg": "Drone"}[raid.race]
    assert ours == raid.ours
    assert theirs == {worker: N_WORKERS} | {k: n for k, n in raid.theirs.items() if k not in static} | crew
    mines = [u for u in game.second.ours.values() if any(o.ability_id in HARVEST for o in u.orders)]
    assert len(mines) == N_WORKERS
    assert all(math.dist((u.pos.x, u.pos.y), game.base.line) > OUTSIDE for u in game.ours.values())
    assert start.jumps == ("Reaper" in raid.ours and not game.base.far_jumps[0])  # this is the near start
    # Neither side sees the other, so nobody knows that a raid comes
    assert not [u for u in game.second.units if u.alliance == battle.ENEMY and u.display_type == 1]
    assert not [u for u in game.units if u.alliance == battle.ENEMY and u.display_type == 1]
    built = {game.types.name[u.unit_type]: u for u in game.second.units if u.tag in game.buildings}
    assert "PhotonCannon" not in raid.theirs or built["PhotonCannon"].is_powered
    assert "Bunker" not in raid.theirs or built["Bunker"].cargo_space_taken == 4
    assert {k for k in raid.theirs if k in static} <= built.keys()


def test_who_never_goes_in_gets_nothing_and_is_not_seen(game):
    stage(game, "hellions-queen-spine")
    result = game.fight(Stand())
    assert (result["net_value"], result["end"], result["been_there"], result["met_workers"]) == (0, "time", False, False)
    assert not result["help_came"] and result["first_seen"] is None and result["frames"] == game.limit and result["worker_seconds_idle"] < N_WORKERS
    assert game.armies()[1] == {"Drone": N_WORKERS, "Queen": 1}


def test_the_help_comes_after_the_first_raider_was_seen(game):
    stage(game, "reapers-nobody")
    result = game.fight(SCRIPTS["walk-in"](game))
    late = result["help_at"] - result["first_seen"] - HELP * SECOND
    assert result["help_came"] and result["first_seen"] > 0 and 0 <= late < 2 * battle.GAME_STEP
    assert sum(kind == "Marine" for kind in game.came.values()) == 4


def test_a_raid_by_the_rule(game):
    stage(game, "reapers-nobody")
    result = game.fight(ModelPolicy(game, "raid", fog=True))
    assert result["met_workers"] and result["been_there"] and result["worker_seconds_idle"] > N_WORKERS  # they ran
    assert result["workers_killed"] == N_WORKERS - game.armies()[1].get("SCV", 0) > 0
    assert result["destroyed"] == 100 * result["workers_killed"] + 50 * result["killed"].get("Marine", 0)
    assert result["lost"] == 100 * (4 - result["got_out"].get("Reaper", 0))
    assert result["best_net_value"] >= result["net_value"] and 0 < result["best_at"] <= result["frames"]
    assert result["lost_before_help"] + result["lost_after_help"] == 4 - len(game.ours) and result["unit_seconds_near"] > 0
    assert result["shots"]["worker"] >= result["workers_killed"] > 0 and result["shots"].get("unknown", 0) <= 2
    print(result)
    assert result["net_value"] == 100 * (result["destroyed"] - result["lost"]) / 400


@pytest.fixture
def called_back(game):
    def set_to(**when):
        game.turn_back = TurnBack(**when)

    yield set_to
    game.turn_back = TurnBack()


def test_raiders_come_back_when_the_time_is_up(game, called_back):
    """Without the call the same raid stays longer."""
    called_back(after=8)
    start = stage(game, "reapers-nobody")
    result = game.fight(ModelPolicy(game, "raid", fog=True, go_back=True))
    print(result)
    assert result["called_back"]["why"] == "time" and result["called_back"]["at"] >= 8 * SECOND
    assert result["been_there"] and result["end"] == "out" and result["got_out"] == {"Reaper": 4}
    assert min(math.dist((u.pos.x, u.pos.y), start.spot) for u in game.ours.values()) < math.dist(start.spot, game.base.line)


def test_raiders_that_see_strong_defenders_are_called_back(game, called_back):
    called_back(share=1)
    stage(game, "not-hellions")
    result = game.fight(ModelPolicy(game, "raid", fog=True, go_back=True))
    print(result)
    called = result["called_back"]
    assert called["why"] == "defenders" and called["theirs"] > called["ours"] and result["end"] in ("out", "dead")


def test_another_game_on_the_same_map_has_the_same_bases_and_starts(game):
    """Or players would be compared on different raids. This comes last, as it starts a new game."""
    for _ in range(2):
        game.start(Path("/maps/PylonAIE_v4.SC2Map"), second=game.second, hidden_map=True)
        assert game.bases() == game.all_bases
