"""What a downloaded bot may ask of its game."""
import asyncio
import sys
import time
from types import SimpleNamespace

import pytest
from aiohttp import ClientSession, WSMsgType, web
from s2clientprotocol import common_pb2, sc2api_pb2

from army_test import FIGHTS
from red_team import FILES, PROBE
from second import BotPlayer, BotStopped, Relay


class Game:
    """Remembers what it is asked, and shows one enemy at frame 40."""

    def __init__(self):
        self.asked = []

    async def send_bytes(self, data):
        self.asked.append(sc2api_pb2.Request.FromString(data))

    async def receive(self):
        response = sc2api_pb2.Response(id=self.asked[-1].id)
        response.observation.observation.game_loop = 40
        response.observation.observation.raw_data.units.add(alliance=4, tag=9, display_type=1)
        response.observation.observation.raw_data.units.add(alliance=4, tag=8, display_type=2)  # only remembered
        response.observation.observation.raw_data.event.dead_units.append(7)
        return SimpleNamespace(type=WSMsgType.BINARY, data=response.SerializeToString())


def ask(*requests):
    """Send a bot's requests through the relay. Returns the game, the relay and the answers."""
    async def play():
        game = Game()
        relay = Relay(game, "Zerg")
        app = web.Application()
        app.router.add_get("/sc2api", relay.serve)
        server = web.AppRunner(app)
        await server.setup()
        site = web.TCPSite(server, "127.0.0.1", 0)
        await site.start()
        port = server.addresses[0][1]
        answers = []
        async with ClientSession() as session, session.ws_connect(f"http://127.0.0.1:{port}/sc2api") as bot:
            for number, request in enumerate(requests, 1):
                request.id = number
                await bot.send_bytes(request.SerializeToString())
                answers.append(sc2api_pb2.Response.FromString((await bot.receive()).data))
        await server.cleanup()
        return game, relay, answers

    return asyncio.run(play())


def test_the_bot_cannot_cheat_or_end_the_game():
    debug, restart = sc2api_pb2.Request(), sc2api_pb2.Request()
    debug.debug.debug.add(game_state=1)
    restart.restart_game.SetInParent()
    game, relay, answers = ask(debug, restart)
    assert game.asked == [] and dict(relay.refused) == {"debug": 1, "restart_game": 1}
    assert [a.id for a in answers] == [1, 2] and answers[0].HasField("debug") and answers[1].error


def test_the_bot_gets_the_race_of_the_fight_and_cannot_chat():
    join, act = sc2api_pb2.Request(), sc2api_pb2.Request()
    join.join_game.race = common_pb2.Terran
    act.action.actions.add().action_chat.message = "1 Stimpack 1"  # our map would obey
    act.action.actions.add().action_raw.unit_command.unit_tags.append(5)
    game, _, _ = ask(join, act)
    assert game.asked[0].join_game.race == common_pb2.Zerg
    assert [a.HasField("action_chat") for a in game.asked[1].action.actions] == [False]


def test_orders_are_counted():
    look, act = sc2api_pb2.Request(), sc2api_pb2.Request()
    look.observation.SetInParent()
    order = act.action.actions.add().action_raw.unit_command
    order.ability_id = 23
    order.unit_tags.extend([5, 6])
    _, relay, _ = ask(look, act)
    assert (relay.seen, relay.seen_first, relay.first, relay.commanded, dict(relay.orders)) == (1, 1, 40, {5, 6}, {23: 2})


def test_the_probe_plays_fights_of_the_army_test():
    for race, names in PROBE.items():
        assert {FIGHTS[name].enemy_race for name in names} == {race}


def test_a_bot_that_ends_is_noticed_while_we_wait_for_the_game(tmp_path):
    async def play():
        player = BotPlayer(tmp_path / "bot.zip")
        assert await player.watch(asyncio.sleep(0, "before it runs")) == "before it runs"
        player.follow(await asyncio.create_subprocess_exec(sys.executable, "-c", "import time; time.sleep(0.3); exit(7)"))
        assert await player.watch(asyncio.sleep(0, "while it runs")) == "while it runs"
        with pytest.raises(BotStopped, match="code 7"):
            await player.watch(asyncio.sleep(30))

    asyncio.run(play())


def test_a_bot_may_end_between_two_maps(tmp_path):
    async def play():
        player = BotPlayer(tmp_path / "bot.zip")
        player.follow(await asyncio.create_subprocess_exec(sys.executable, "-c", "import time; time.sleep(30)"))

        async def next_map():
            await player.leave()
            await asyncio.sleep(0.1)
            return "the next map"

        assert await player.watch(next_map()) == "the next map"

    asyncio.run(play())


def test_what_the_bot_is_told_about_units_is_kept():
    look = sc2api_pb2.Request()
    look.observation.SetInParent()
    _, relay, _ = ask(look)
    assert [u.tag for u in relay.units] == [9, 8] and relay.dead == {7}
    relay.reset()
    assert relay.dead == set()


def test_closing_does_not_wait_for_an_open_step(tmp_path):
    """When a map ends, the bot has asked for a step, and its game waits for us before it answers."""
    closed = asyncio.Event()

    class Waiting:
        async def send_bytes(self, data):
            pass

        async def receive(self):
            await closed.wait()
            return SimpleNamespace(type=WSMsgType.CLOSED, data=None)

    class Process:
        async def _close_connection(self):
            closed.set()

        def _clean(self, verbose):
            pass

    async def play():
        player = BotPlayer(tmp_path / "bot.zip")
        player.game, player.relay = Process(), Relay(Waiting(), "Zerg")
        app = web.Application()
        app.router.add_get("/sc2api", player.relay.serve)
        player.server = web.AppRunner(app, shutdown_timeout=1)
        await player.server.setup()
        await web.TCPSite(player.server, "127.0.0.1", 0).start()
        url = f"http://127.0.0.1:{player.server.addresses[0][1]}/sc2api"
        async with ClientSession() as session, session.ws_connect(url) as bot:
            step = sc2api_pb2.Request()
            step.step.count = 2
            await bot.send_bytes(step.SerializeToString())
            await asyncio.sleep(0.2)
            began = time.time()
            await player.close()
            assert time.time() - began < 3 and player.relay.steps == 1

    asyncio.run(play())


def test_the_container_gets_the_second_player():
    assert "second.py" in FILES
