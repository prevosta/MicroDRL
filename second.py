"""A second player with a StarCraft II of its own, joined to a game of ours. It commands the enemies in our staged fights.

`BotPlayer` is a downloaded bot. It is not trusted: it runs as a user that cannot read our code, in a container without a
network, and what it asks the game goes through `Relay`.
"""
import asyncio
import os
import shutil
from collections import Counter
from pathlib import Path

PORT, FIRST_GAME_PORT = 5000, 5100
PORTS = [FIRST_GAME_PORT + 2, FIRST_GAME_PORT + 3], [FIRST_GAME_PORT + 4, FIRST_GAME_PORT + 5]  # as aiarena's bots do
JOINING = 60  # seconds of real time a bot may take to get ready
# All that a bot needs to play. Not cheats, and nothing that ends or changes the game
ALLOWED = {"join_game", "game_info", "observation", "data", "query", "step", "action", "ping", "available_maps"}
ENEMY, VISIBLE = 4, 1  # raw_pb2.Alliance and DisplayType


class BotStopped(Exception):
    pass


class Relay:
    """Stands between the bot and its game, and counts what the bot does."""

    def __init__(self, game, race: str):
        self.game, self.race = game, race  # game: the websocket of the bot's game
        self.joined = asyncio.Event()
        self.wanted = None  # the ports that the bot wanted
        self.sent, self.says = Counter(), []  # kinds of actions, and what it wants to write in the chat
        self.asked, self.refused = Counter(), Counter()  # kinds of requests, in the whole game
        self.reset()

    def reset(self):
        """A new fight starts."""
        self.orders, self.commanded = Counter(), set()  # by ability; tags
        self.seen, self.seen_first = 0, None  # enemies in sight: the most at once, and at the start
        self.upgrades = []  # of the bot, as its game tells it
        self.first = self.last = None  # game frames of orders
        self.steps = 0

    async def serve(self, http_request):
        from aiohttp import WSMsgType, web
        from s2clientprotocol import common_pb2, sc2api_pb2

        bot = web.WebSocketResponse(max_msg_size=0)
        await bot.prepare(http_request)
        frame = 0
        async for message in bot:
            if message.type != WSMsgType.BINARY:
                break
            request = sc2api_pb2.Request.FromString(message.data)
            kind = request.WhichOneof("request")
            self.asked[kind] += 1
            if kind in ("quit", "leave_game"):
                break
            if kind not in ALLOWED:
                self.refused[kind] += 1
                # A bot can wait for the answer to its drawings, so it gets an empty one
                answer = sc2api_pb2.Response(id=request.id, status=sc2api_pb2.in_game)
                if kind == "debug":
                    answer.debug.SetInParent()
                else:
                    answer.error.append("not allowed")
                await bot.send_bytes(answer.SerializeToString())
                continue
            if kind == "join_game":
                join = request.join_game
                self.wanted = str(join.server_ports) + str(join.client_ports)
                join.race = common_pb2.Race.Value(self.race)
                # Both players must name the same ports, and not every bot works them out as the others do
                server, client = PORTS
                join.server_ports.game_port, join.server_ports.base_port = server
                del join.client_ports[:]
                join.client_ports.add(game_port=client[0], base_port=client[1])
            elif kind == "action":
                self._action(request.action, frame)
            elif kind == "step":
                self.steps += 1
            await self.game.send_bytes(request.SerializeToString())
            answer = (await self.game.receive()).data
            if kind == "join_game":
                self.joined.set()
            elif kind == "observation":
                observation = sc2api_pb2.Response.FromString(answer).observation.observation
                frame = observation.game_loop
                seen = sum(u.alliance == ENEMY and u.display_type == VISIBLE for u in observation.raw_data.units)
                self.seen = max(self.seen, seen)
                self.seen_first = seen if self.seen_first is None else self.seen_first
                self.upgrades = sorted(observation.raw_data.player.upgrade_ids)
            await bot.send_bytes(answer)
        return bot

    def _action(self, action, frame: int):
        # Our map changes upgrades when somebody writes in the chat
        kept = [a for a in action.actions if not a.HasField("action_chat")]
        self.says += [a.action_chat.message for a in action.actions if a.HasField("action_chat")]
        self.refused["chat"] += len(action.actions) - len(kept)
        del action.actions[:]
        action.actions.extend(kept)
        for a in action.actions:
            # Whatever a bot sends, so that no kind of order goes unnoticed
            for part, value in a.ListFields():
                self.sent[f"{part.name}.{'+'.join(f.name for f, _ in value.ListFields())}"] += 1
        for a in kept:
            order = a.action_raw.unit_command
            if order.unit_tags:
                self.orders[order.ability_id] += len(order.unit_tags)
                self.commanded |= set(order.unit_tags)
                self.first = frame if self.first is None else self.first
                self.last = frame


class BotPlayer:
    """A bot, the program that it plays in, and the relay between them. For one game."""

    def __init__(self, bot: Path, race: str, folder: Path = Path("/tmp/bot"), log: Path = Path("/tmp/log")):
        """bot: its zip. race: what it joins as. folder: where it gets unpacked. log: what it prints."""
        self.bot, self.race, self.folder, self.log = bot, race, folder, log
        self.game = self.server = self.program = self.relay = None

    async def start(self):
        """Start its StarCraft II. This can be done while ours starts."""
        from sc2.sc2process import SC2Process

        self.game = SC2Process()
        self.controller = await self.game.__aenter__()

    async def join(self):
        """Start the bot, and wait until it is in the game. We have to join at the same time, with `PORTS`."""
        from aiohttp import web
        from ladder_test import AIARENA_USER, unpack

        self.relay = Relay(self.controller._ws, self.race)
        app = web.Application()
        app.router.add_get("/sc2api", self.relay.serve)
        self.server = web.AppRunner(app)
        await self.server.setup()
        await web.TCPSite(self.server, "127.0.0.1", PORT).start()
        shutil.rmtree(self.folder, ignore_errors=True)  # of an earlier game, in which the bot may have written
        self.folder.mkdir()
        with open(self.log, "a") as output:
            self.program = await asyncio.create_subprocess_exec(
                *unpack(self.bot, self.folder), "--GamePort", str(PORT), "--StartPort", str(FIRST_GAME_PORT),
                "--LadderServer", "127.0.0.1", "--OpponentId", "test", cwd=self.folder, stdout=output, stderr=output,
                user=AIARENA_USER, group=AIARENA_USER, extra_groups=[],
                env={"PATH": os.environ["PATH"], "LANG": "C.UTF-8", "HOME": "/"},
            )
        try:
            await asyncio.wait_for(self.watch(self.relay.joined.wait()), JOINING)
        except asyncio.TimeoutError as error:
            raise BotStopped(f"the bot did not join within {JOINING} seconds") from error

    async def watch(self, work):
        """The result of work, but BotStopped as soon as the bot's program ends: the game would wait for it forever."""
        tasks = [asyncio.ensure_future(work)]
        if self.program:
            tasks.append(asyncio.ensure_future(self.program.wait()))
        try:
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            if not tasks[0].done():
                raise BotStopped(f"the bot ended with code {self.program.returncode}")
            return await tasks[0]
        finally:
            for task in tasks:
                task.cancel()

    async def close(self):
        if self.program and self.program.returncode is None:
            self.program.kill()
        if self.server:
            await self.server.cleanup()
        if self.game:
            await self.game.__aexit__(None, None, None)
