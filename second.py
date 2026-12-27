"""A second player with a StarCraft II of its own, joined to a game of ours. It commands the enemies in our staged fights.

`BotPlayer` is a downloaded bot. It is not trusted: it runs as a user that cannot read our code, in a container without a
network, and what it asks the game goes through `Relay`. `ModelPlayer` is a frozen model of ours. It gets a game of its own
because only a unit's owner is told its orders, its cooldown and its abilities.

battle.Game calls them: `start` once, `join` for each map and `leave` before the next one, `begin` for each staged fight,
and then `act` and `step`. `opponent`
makes one from its name.
"""
import asyncio
import os
import shutil
from collections import Counter
from pathlib import Path

import battle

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
        self.units = []  # all that the bot saw last, as raw units
        self.reset()

    def reset(self):
        """A new fight starts."""
        self.orders, self.commanded = Counter(), set()  # by ability; tags
        self.seen, self.seen_first = 0, None  # enemies in sight: the most at once, and at the start
        self.upgrades = []  # of the bot, as its game tells it
        self.first = self.last = None  # game frames of orders
        self.steps = 0
        self.dead = set()  # tags of all that died in this fight, as the bot was told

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
            message = await self.game.receive()
            if message.type != WSMsgType.BINARY:  # we have closed its game
                break
            answer = message.data
            if kind == "join_game":
                self.joined.set()
            elif kind == "observation":
                observation = sc2api_pb2.Response.FromString(answer).observation.observation
                frame = observation.game_loop
                seen = sum(u.alliance == ENEMY and u.display_type == VISIBLE for u in observation.raw_data.units)
                self.seen = max(self.seen, seen)
                self.seen_first = seen if self.seen_first is None else self.seen_first
                self.upgrades = sorted(observation.raw_data.player.upgrade_ids)
                self.units = observation.raw_data.units
                self.dead |= set(observation.raw_data.event.dead_units)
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


def ports():
    """For both joins: the two players must name the same."""
    from sc2.portconfig import Portconfig

    return Portconfig(server_ports=PORTS[0], player_ports=[PORTS[1]])


async def end(game):
    """End this StarCraft II. SC2Process.__aexit__ would end all that we have started, so our own game too."""
    await game._close_connection()
    game._clean(verbose=False)


class BotPlayer:
    """A bot, the program that it plays in, and the relay between them."""

    ports = staticmethod(ports)
    tells_units = True  # `units` and `dead` are what its own game shows, also with a hidden map

    def __init__(self, bot: Path, folder: Path = Path("/tmp/bot"), log: Path = Path("/tmp/log")):
        """bot: its zip. folder: where it gets unpacked. log: what it prints."""
        self.bot, self.folder, self.log = bot, folder, log
        self.game = self.server = self.program = self.guard = self.relay = None
        self.stopped = asyncio.Event()  # its program ended while it should play

    async def start(self):
        """Start its StarCraft II. This can be done while ours starts."""
        from sc2.sc2process import SC2Process

        self.game = SC2Process()
        self.controller = await self.game.__aenter__()

    async def join(self, race: str):
        """Start the bot, and wait until it is in the game. We have to join at the same time, with the same `ports`."""
        from aiohttp import web
        from ladder_test import AIARENA_USER, unpack

        if self.game is None:  # after an earlier map
            await self.start()
        self.relay = Relay(self.controller._ws, race)
        app = web.Application()
        app.router.add_get("/sc2api", self.relay.serve)
        self.server = web.AppRunner(app, shutdown_timeout=1)
        await self.server.setup()
        await web.TCPSite(self.server, "127.0.0.1", PORT).start()
        shutil.rmtree(self.folder, ignore_errors=True)  # of an earlier game, in which the bot may have written
        self.folder.mkdir()
        with open(self.log, "a") as output:
            program = await asyncio.create_subprocess_exec(
                *unpack(self.bot, self.folder), "--GamePort", str(PORT), "--StartPort", str(FIRST_GAME_PORT),
                "--LadderServer", "127.0.0.1", "--OpponentId", "test", cwd=self.folder, stdout=output, stderr=output,
                user=AIARENA_USER, group=AIARENA_USER, extra_groups=[],
                env={"PATH": os.environ["PATH"], "LANG": "C.UTF-8", "HOME": "/"},
            )
        self.follow(program)
        try:
            await asyncio.wait_for(self.watch(self.relay.joined.wait()), JOINING)
        except asyncio.TimeoutError as error:
            raise BotStopped(f"the bot did not join within {JOINING} seconds") from error

    @property
    def units(self):
        """From the bot's last observation, which can be a few frames older than ours."""
        return self.relay.units

    @property
    def dead(self) -> set[int]:
        """All that died in this fight. Not emptied at each step: the bot may look later than we do, and then we would miss
        what it was told in between."""
        return self.relay.dead

    async def begin(self, game: battle.Game):
        """A new fight is staged."""
        self.relay.reset()

    async def act(self):
        """The bot gives its orders by itself."""

    async def step(self, frames: int):
        """The bot steps by itself. The game waits for the slower of us two."""

    def follow(self, program):
        """Notice when the bot's program ends."""
        async def wait():
            await program.wait()
            self.stopped.set()

        self.program, self.guard = program, asyncio.ensure_future(wait())

    async def watch(self, work):
        """The result of work, but BotStopped as soon as the bot's program ends: the game would wait for it forever."""
        work, stopped = asyncio.ensure_future(work), asyncio.ensure_future(self.stopped.wait())
        try:
            await asyncio.wait([work, stopped], return_when=asyncio.FIRST_COMPLETED)
            if not work.done():
                raise BotStopped(f"the bot ended with code {self.program.returncode}")
            return await work
        finally:
            work.cancel()
            stopped.cancel()

    async def leave(self):
        """The map is over. Its game goes too, as the answer to the bot's last question could still be on its way."""
        await self.close()

    async def close(self):
        if self.guard:
            self.guard.cancel()  # from here on, the program may end
        if self.program and self.program.returncode is None:
            self.program.kill()
        if self.program:
            await self.program.wait()
        # The game first: the bot's last step waits for an answer that never comes, and the server waits for that
        if self.game:
            await end(self.game)
        if self.server:
            await self.server.cleanup()
        self.game = self.server = self.program = self.guard = None
        self.stopped.clear()


class ModelPlayer(battle.Game):
    """A frozen model that sees the game from its own side, exactly as our policy sees it from ours."""

    ports = staticmethod(ports)

    def __init__(self, model: Path):
        self.model = model
        self.process = self.policy = None
        self.ours, self.theirs = {}, {}  # from its side: `ours` are the units that it commands

    async def start(self):
        from sc2.client import Client
        from sc2.sc2process import SC2Process

        self.process = SC2Process()
        self.client = Client((await self.process.__aenter__())._ws)

    async def join(self, race: str):
        from sc2.data import Race

        await self.client.join_game(race=Race[race], portconfig=self.ports())

    async def leave(self):
        """The map is over. The next one needs a policy of its own, as a policy knows the ground."""
        await self.client.leave()
        self.policy, self.ours, self.theirs = None, {}, {}

    async def begin(self, game: battle.Game):
        """A new fight is staged, and we both have observed the same frame."""
        if self.frame != game.frame:
            raise RuntimeError(f"The second player is at frame {self.frame}, and we are at {game.frame}")
        units = {u.tag: u for u in self.units}
        self.ours, self.theirs = (
            {tag: units[tag] for tag in side if tag in units and units[tag].alliance == alliance}
            for side, alliance in ((game.theirs, battle.SELF), (game.ours, battle.ENEMY))
        )
        if self.hidden_map:
            self.theirs = dict(game.ours)  # only to be told once where they start, as ours is
        if self.ours.keys() != game.theirs.keys() or self.theirs.keys() != game.ours.keys():
            raise RuntimeError("The second player does not see the same units as we do")
        self.start_frame, self.inside = self.frame, set()
        if self.policy is None:
            from policy import ModelPolicy

            self.types, self.unit_data = game.types, game.unit_data
            self.start_raw = (await self.client.get_game_info())._proto.start_raw
            # The whole map is revealed in our games, so the model is kept from knowing what its units cannot see
            self.policy = ModelPolicy(self, self.model, fog=True)
        self.policy.reset()

    async def act(self):
        """Give orders for what it saw at this frame."""
        from s2clientprotocol import raw_pb2, sc2api_pb2

        orders = await self.policy.decide(list(self.outside.values()), list(self.theirs.values()))
        if orders:
            actions = [sc2api_pb2.Action(action_raw=raw_pb2.ActionRaw(unit_command=order)) for order in orders]
            await self.client._execute(action=sc2api_pb2.RequestAction(actions=actions))

    async def step(self, frames: int):
        await self.client.step(frames)
        await self._look()

    async def watch(self, work):
        return await work

    async def close(self):
        if self.process:
            await end(self.process)
            self.process = None


def opponent(name: str, folder: Path):
    """What commands the enemies: a second player, or a script. The other one of the two is None.

    name: of a script, "model-NAME" or "bot-NAME". folder: has the models as NAME/model.zip and the bots as NAME/NAME.zip.
    The script comes as its class, as it needs the unit types of the game."""
    kind, _, rest = name.partition("-")
    if name in battle.SCRIPTS:
        return None, battle.SCRIPTS[name]
    if kind == "model":
        return ModelPlayer(folder / rest / "model.zip"), None
    if kind == "bot":
        return BotPlayer(folder / rest / f"{rest}.zip"), None
    raise ValueError(f"unknown opponent {name}")
