"""The second player, without a game."""
import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest

import battle
from second import BotPlayer, ModelPlayer, opponent


def unit(tag, alliance):
    return SimpleNamespace(tag=tag, alliance=alliance)


def staged(frame=8):
    """A fight as we see it: unit 1 is ours, 2 is the enemy's."""
    return SimpleNamespace(frame=frame, ours={1: unit(1, 1)}, theirs={2: unit(2, 4)})


def a_player(units, frame=8):
    player = ModelPlayer(Path("model.zip"))
    player.frame, player.units = frame, units
    player.policy = SimpleNamespace(resets=0)
    player.policy.reset = lambda: setattr(player.policy, "resets", player.policy.resets + 1)
    return player


def test_the_second_player_commands_what_is_the_enemy_for_us():
    player = a_player([unit(1, 4), unit(2, 1), unit(3, 3)])
    asyncio.run(player.begin(staged()))
    assert (list(player.ours), list(player.theirs), player.frames, player.policy.resets) == ([2], [1], 0, 1)
    assert list(player.outside) == [2]


@pytest.mark.parametrize("units, frame", [
    ([unit(1, 4), unit(2, 1)], 10),  # another moment
    ([unit(1, 4), unit(9, 1)], 8),  # another tag
    ([unit(1, 1), unit(2, 4)], 8),  # the wrong side
])
def test_a_fight_that_looks_different_to_the_two_players_is_an_error(units, frame):
    with pytest.raises(RuntimeError):
        asyncio.run(a_player(units, frame).begin(staged()))


def test_a_new_map_gets_a_new_policy():
    player = a_player([unit(1, 4), unit(2, 1)])

    async def leave():
        pass

    player.client = SimpleNamespace(leave=leave)
    asyncio.run(player.leave())
    assert player.policy is None and not player.ours


def test_opponents_are_made_from_their_names():
    folder = Path("/opponents")
    assert opponent("focus-fire", folder) == (None, battle.SCRIPTS["focus-fire"])
    model, script = opponent("model-steady", folder)
    assert isinstance(model, ModelPlayer) and script is None and model.model == folder / "steady/model.zip"
    bot, script = opponent("bot-sharpy-micro-T", folder)
    assert isinstance(bot, BotPlayer) and script is None and bot.bot == folder / "sharpy-micro-T/sharpy-micro-T.zip"
    with pytest.raises(ValueError):
        opponent("steady", folder)
