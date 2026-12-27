"""Upgrades in fights, checked in the real game."""
import math
from pathlib import Path

import pytest

import abilities
import battle
import upgrades
from battle import AttackMove

pytestmark = pytest.mark.game
STIM, = abilities.of(48)  # of the Marine
MARINES, LINGS = {"Marine": 4}, {"Zergling": 4}
BETTER = ("Stimpack", "Combat Shield", "infantry weapons 2"), ("Zergling speed", "carapace 1")


@pytest.fixture(scope="module")
def game():
    game = battle.Game()
    game.start(Path("/maps/PylonAIE_v4.SC2Map"))
    yield game
    game.close()


def fast(game) -> float:
    """The farthest that an enemy walks in a second."""
    script, best = AttackMove(game.types), 0.0
    script.reset()
    for _ in range(8):
        before = {tag: (u.pos.x, u.pos.y) for tag, u in game.theirs.items()}
        game.step(script(list(game.theirs.values()), list(game.ours.values())))
        best = max(best, *(math.dist(before[t], (u.pos.x, u.pos.y)) for t, u in game.theirs.items()))
    return best * 16 / battle.GAME_STEP


def look(game, **more):
    game.stage(MARINES, LINGS, game.places(1)[0], 1, 0, "Zerg", **more)
    ours, theirs = next(iter(game.ours.values())), next(iter(game.theirs.values()))
    known = set(game.observation.raw_data.player.upgrade_ids)
    return ours.health_max, ours.attack_upgrade_level, theirs.armor_upgrade_level, known, fast(game)


def test_upgrades_last_for_one_fight(game):
    plain = look(game)
    assert plain[:4] == (45, 0, 0, set()) and plain[4] == pytest.approx(2.95, abs=0.1)
    better = look(game, upgrades=BETTER)
    assert better[:4] == (55, 2, 1, upgrades.numbers(BETTER[0])) and better[4] == pytest.approx(4.7, abs=0.15)
    assert look(game, upgrades=BETTER)[:4] == better[:4]  # the same again
    assert look(game, upgrades=(("Stimpack",), ()))[:4] == (45, 0, 0, upgrades.numbers(["Stimpack"]))
    assert look(game)[:4] == plain[:4]


def test_a_new_map_starts_without_upgrades(game):
    look(game, upgrades=BETTER)
    game.start(Path("/maps/UltraloveAIE_v2.SC2Map"))  # the one with the least room for a script
    assert look(game)[:4] == (45, 0, 0, set())
    assert look(game, upgrades=BETTER)[0] == 55


def test_every_upgrade_is_known_to_the_game(game):
    """What the game does not know by its name stays without effect, and we could not see that for the enemy."""
    for name in upgrades.UPGRADES:
        look(game, upgrades=((name,), ()))
    look(game)


@pytest.mark.parametrize("has_it", [True, False])
def test_an_enemy_that_uses_stimpack(game, has_it):
    """It keeps attacking meanwhile, and nothing happens without the upgrade."""
    script = battle.AttackMoveStim(game.types)
    game.stage(MARINES, MARINES, game.places(1)[0], 1, 0, upgrades=((), ("Stimpack",) * has_it))
    stimmed, before = set(), len(game.ours)
    while not game.over:
        game.step(script(list(game.theirs.values()), list(game.ours.values())))
        stimmed |= {u.tag for u in game.theirs.values() if STIM.buff in u.buff_ids}
    assert (len(stimmed) == before) == has_it and bool(stimmed) == has_it
    assert not game.ours or not has_it  # ours were not commanded


def test_the_computer_player_still_plays():
    """The last test here, as closing this game closes the shared one too."""
    game = battle.Game()
    try:
        game.start(Path("/maps/PylonAIE_v4.SC2Map"), ai="VeryEasy")
        assert look(game, upgrades=BETTER)[0] == 55
    finally:
        game.close()
