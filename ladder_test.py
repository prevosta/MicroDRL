"""Plays the Reaper rounds of the map that aiarena plays on, with the bot.zip that would be uploaded.

    python ladder_test.py                                       against simple enemies, Terran and Zerg
    python ladder_test.py --opponent PATH/sharpy-micro-T.zip    against another bot
    python ladder_test.py --attack-move                         without our model, to compare with

Works like aiarena: every bot is a program of its own that joins through the ladder protocol, as a user without a name,
and the map's own script runs 10 rounds, each pair of armies twice with the sides swapped. When the time of a round is up,
its defender wins. Rounds without Reapers on our side end at once, unless --all-rounds. A simple enemy sends every unit to
attack the nearest of ours. Other bots are not trusted: the container has no network and sees none of the project.
"""
import argparse
import asyncio
import json
import math
import os
import shutil
import subprocess
import sys
import zipfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LADDER_MAP = "Tier1MicroAIArena_v6"
RACES = ("Terran", "Zerg")  # of simple enemies: against these, we command Reapers in some rounds
ROUNDS = 10
AIARENA_USER = 65532
SELF, ENEMY = 1, 4  # raw_pb2.Alliance
NOT_IN_ARMY = {"KD8Charge", "AutoTurret"}
PORT = 5000  # of our bot, the next one is the opponent's
FIRST_GAME_PORT = 5100
GAME_LIMIT = 600  # seconds of real time


class Rounds:
    """Follows the rounds of a game by the units on both sides."""

    def __init__(self, player: int):
        self.player = player
        self.number, self.now, self.results = 0, None, []

    def update(self, frame: int, ours: Counter, theirs: Counter) -> bool:
        """Returns whether a new round has started."""
        started = self.now is None and bool(ours) and bool(theirs)
        if started:
            self.number += 1
            self.now = {
                "round": self.number, "ours": dict(ours), "theirs": dict(theirs), "start": frame,
                "defends": self.number % 2 == self.player % 2,  # in odd rounds, player 2 attacks
                "won": None, "end": "time",
            }
        if self.now is None:
            return False
        if self.now["won"] is None and (ours or theirs):
            self.now |= {"frames": frame - self.now["start"], "left": ours.total(), "theirs_left": theirs.total()}
            if not (ours and theirs):
                self.now |= {"won": bool(ours), "end": "kills"}
        if not ours and not theirs:
            if self.now["won"] is None:  # both armies were cleared away at once
                self.now["won"] = self.now["defends"]
            self.results.append(self.now)
            self.now = None
        return started


def likely(wins: int, n: int) -> tuple[float, float]:
    """The range that holds the true win rate with 95% confidence (Wilson). Also right for few rounds, or none won."""
    z, share = 1.96, wins / n
    middle, width = share + z * z / 2 / n, z * math.sqrt(share * (1 - share) / n + z * z / 4 / n / n)
    return max((middle - width) / (1 + z * z / n), 0.0), min((middle + width) / (1 + z * z / n), 1.0)


def summary(rounds: list[dict]) -> dict[str, dict]:
    """Results by armies."""
    kinds = {}
    for r in rounds:
        armies = " vs ".join(" + ".join(f"{n} {t}" for t, n in sorted(r[side].items())) for side in ("ours", "theirs"))
        kinds.setdefault(armies, []).append(r)
    result = {}
    for armies, played in sorted(kinds.items()):
        n = len(played)
        wins = sum(r["won"] for r in played)
        result[armies] = {
            "rounds": n,
            "wins": wins / n,
            "likely": likely(wins, n),
            "left": sum(r["left"] for r in played) / n,
            "theirs_left": sum(r["theirs_left"] for r in played) / n,
            "time_up": sum(r["end"] == "time" for r in played),
            "frames": sum(r["frames"] for r in played) / n,
        }
    return result


# Everything below runs in the container


class Relay:
    """Stands between a bot and its game, as aiarena does, and follows the rounds when it is our bot."""

    def __init__(self, game, options, simple_enemy: bool, watch: bool):
        self.game = game  # websocket of the game
        self.options, self.simple_enemy, self.watch = options, simple_enemy, watch
        self.rounds = self.names = self.outcome = None
        self.done = asyncio.Event()

    async def ask(self, **request):
        """Send the game a request of our own."""
        from s2clientprotocol import sc2api_pb2

        await self.game.send_bytes(sc2api_pb2.Request(**request).SerializeToString())
        response = sc2api_pb2.Response.FromString((await self.game.receive()).data)
        if response.error:
            raise RuntimeError(f"The game refused {list(request)}: {response.error}")
        return response

    async def serve(self, http_request):
        """The bot's connection, for one game."""
        from aiohttp import WSMsgType, web
        from s2clientprotocol import sc2api_pb2

        bot = web.WebSocketResponse(max_msg_size=0)
        await bot.prepare(http_request)
        try:
            async for message in bot:
                if message.type != WSMsgType.BINARY:
                    break
                request = sc2api_pb2.Request.FromString(message.data)
                kind = request.WhichOneof("request")
                if kind in ("quit", "leave_game"):  # the game must stay for the other bot
                    break
                if kind == "join_game" and self.simple_enemy:  # the built-in player joins without ports
                    request.join_game.ClearField("server_ports")
                    request.join_game.ClearField("client_ports")
                await self.game.send_bytes(request.SerializeToString())
                answer = (await self.game.receive()).data
                if kind == "join_game" and self.watch:
                    await self._joined(sc2api_pb2.Response.FromString(answer).join_game.player_id)
                if kind == "observation":
                    observation = sc2api_pb2.Response.FromString(answer).observation
                    if self.watch:
                        await self._observed(observation)
                    if observation.player_result:
                        self.outcome = {r.player_id: r.result for r in observation.player_result}
                        self.done.set()
                await bot.send_bytes(answer)
        finally:
            self.done.set()
        return bot

    async def _joined(self, player: int):
        from s2clientprotocol import debug_pb2, sc2api_pb2

        self.rounds = Rounds(player)
        data = await self.ask(data=sc2api_pb2.RequestData(unit_type_id=True))
        self.names = {u.unit_id: u.name for u in data.data.units}
        if self.simple_enemy:
            command = debug_pb2.DebugCommand(game_state=debug_pb2.control_enemy)
            await self.ask(debug=sc2api_pb2.RequestDebug(debug=[command]))

    async def _observed(self, observation):
        from s2clientprotocol import debug_pb2, sc2api_pb2

        ours, theirs = (
            [u for u in observation.observation.raw_data.units
             if u.alliance == side and self.names[u.unit_type] not in NOT_IN_ARMY]
            for side in (SELF, ENEMY)
        )
        started = self.rounds.update(
            observation.observation.game_loop,
            *(Counter(self.names[u.unit_type] for u in side) for side in (ours, theirs)),
        )
        if started and not self.options.all_rounds and "Reaper" not in self.rounds.now["ours"]:
            self.rounds.now |= {"won": True, "end": "skipped"}
            kill = debug_pb2.DebugCommand(kill_unit=debug_pb2.DebugKillUnit(tag=[u.tag for u in theirs]))
            await self.ask(debug=sc2api_pb2.RequestDebug(debug=[kill]))
        elif self.simple_enemy and ours and theirs:
            await self._attack(theirs, ours)

    async def _attack(self, attackers, targets):
        from s2clientprotocol import raw_pb2, sc2api_pb2
        from sc2.ids.ability_id import AbilityId

        actions = []
        for a in attackers:
            target = min(targets, key=lambda t: math.hypot(t.pos.x - a.pos.x, t.pos.y - a.pos.y))
            order = raw_pb2.ActionRawUnitCommand(
                unit_tags=[a.tag], ability_id=AbilityId.ATTACK_ATTACK.value, target_unit_tag=target.tag
            )
            actions.append(sc2api_pb2.Action(action_raw=raw_pb2.ActionRaw(unit_command=order)))
        await self.ask(action=sc2api_pb2.RequestAction(actions=actions))


def unpack(bot: Path, folder: Path, attack_move: bool = False) -> list[str]:
    """Unpack a bot, and return the command that starts it."""
    zipfile.ZipFile(bot).extractall(folder)
    if attack_move:  # no unit is one that the model was trained for
        file = folder / "bot.py"
        file.write_text(file.read_text(encoding="utf8").replace("\nTRAINED = {", "\nTRAINED = set() and {"), encoding="utf8")
    for path in [folder, *folder.rglob("*")]:
        os.chown(path, AIARENA_USER, AIARENA_USER)
    if (folder / "run.py").exists():
        return [sys.executable, "-B", "run.py"]
    program, = (p for p in folder.iterdir() if p.is_file())
    program.chmod(0o755)
    return [f"./{program.name}"]


async def play(race: str | None, options) -> dict:
    """One game. race: of a simple enemy, None for the other bot."""
    from aiohttp import web
    from sc2 import maps
    from sc2.data import Difficulty, Race
    from sc2.player import Bot, Computer
    from sc2.sc2process import SC2Process

    folders = [Path("/tmp/ours"), Path("/tmp/opponent")][: 1 if race else 2]
    games = [SC2Process() for _ in folders]
    programs, servers, logs = [], [], []
    try:
        controllers = await asyncio.gather(*(g.__aenter__() for g in games))
        players = [Bot(Race.Terran, None), Computer(Race[race], Difficulty.VeryEasy) if race else Bot(Race.Random, None)]
        created = await controllers[0].create_game(maps.get(LADDER_MAP), players, realtime=False)
        if created.create_game.HasField("error"):
            raise RuntimeError(f"No game: {created.create_game}")
        relays = [Relay(c._ws, options, bool(race), watch=i == 0) for i, c in enumerate(controllers)]
        for i, (relay, folder) in enumerate(zip(relays, folders)):
            app = web.Application()
            app.router.add_get("/sc2api", relay.serve)
            servers.append(web.AppRunner(app))
            await servers[-1].setup()
            await web.TCPSite(servers[-1], "127.0.0.1", PORT + i).start()
            logs.append(open(f"/tmp/log{i}", "w+"))
            programs.append(await asyncio.create_subprocess_exec(
                *options.commands[folder.name], "--GamePort", str(PORT + i), "--StartPort", str(FIRST_GAME_PORT),
                "--LadderServer", "127.0.0.1", "--OpponentId", "test",
                cwd=folder, stdout=logs[-1], stderr=logs[-1], user=AIARENA_USER, group=AIARENA_USER, extra_groups=[],
                env={"PATH": os.environ["PATH"], "LANG": "C.UTF-8", "HOME": "/"},  # as Docker sets it for this user
            ))
        waits = [asyncio.create_task(w) for w in (relays[0].done.wait(), *(p.wait() for p in programs))]
        await asyncio.wait(waits, timeout=GAME_LIMIT, return_when=asyncio.FIRST_COMPLETED)
        for wait in waits:
            wait.cancel()
        texts = [Path(f"/tmp/log{i}").read_text(errors="replace") for i in range(len(logs))]
        if not relays[0].outcome:
            ends = "\n".join(f"--- {f.name}\n{t[-1500:]}" for f, t in zip(folders, texts))
            raise RuntimeError(f"The game did not end properly\n{ends}")
        rounds = relays[0].rounds
        points = sum(r["won"] for r in rounds.results)
        told = {1: "won", 2: "lost", 3: "tied"}.get(relays[0].outcome[rounds.player])
        counted = "tied" if points * 2 == ROUNDS else "won" if points * 2 > ROUNDS else "lost"
        return {
            "rounds": [r | {"enemy": race or "bot"} for r in rounds.results if r["end"] != "skipped"],
            "failures": texts[0].count("Micro failed"),
            # The rounds we saw must explain the result that the map gives
            "problem": None if (len(rounds.results), counted) == (ROUNDS, told) else
            f"{len(rounds.results)} rounds with {points} won, but the map says {told}",
        }
    finally:
        for program in programs:
            if program.returncode is None:
                program.kill()
        for server in servers:
            await server.cleanup()
        for game in games:
            await game.__aexit__(None, None, None)


def inside(options):
    from loguru import logger

    logger.remove()
    options.commands = {"ours": unpack(Path("/ours.zip"), Path("/tmp/ours"), options.attack_move)}
    if options.opponent:
        options.commands["opponent"] = unpack(Path("/opponent.zip"), Path("/tmp/opponent"))
    for _ in range(options.games):
        for race in [None] if options.opponent else RACES:
            print(json.dumps(asyncio.run(play(race, options))), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("bot", nargs="?", type=Path, default=ROOT / "bot.zip", help="from build_zip.py")
    parser.add_argument("--games", type=int, default=10, help="games against each simple enemy, or against the opponent")
    parser.add_argument("--opponent", type=Path, help="zip of another bot. Needs a second game, so about 2 GB more")
    parser.add_argument("--attack-move", action="store_true", help="play without the model")
    parser.add_argument("--all-rounds", action="store_true", help="also play the rounds without Reapers")
    parser.add_argument("--save", type=Path, help="file for the results, as JSON")
    parser.add_argument("--image", default="microdrl", help="Docker image to play in")
    parser.add_argument("--inside", action="store_true", help=argparse.SUPPRESS)
    options = parser.parse_args()
    if options.inside:
        inside(options)
        return

    files = {Path(__file__): "/test/ladder_test.py", options.bot: "/ours.zip",
             ROOT / f"maps/{LADDER_MAP}.SC2Map": f"/root/StarCraftII/Maps/{LADDER_MAP}.SC2Map"}
    if options.opponent:
        files[options.opponent] = "/opponent.zip"
    for file in files:
        if not file.is_file():
            sys.exit(f"No file {file}")
    command = ["docker", "run", "--rm", "--init", "--name", "microdrl-ladder-test", "--network", "none"]
    command += ["--memory", "5g" if options.opponent else "2500m", "--security-opt", "no-new-privileges"]
    for file, target in files.items():
        command += ["-v", f"{file.resolve()}:{target}:ro"]
    command += [options.image, "python", "-B", "/test/ladder_test.py", "--inside", "--games", str(options.games)]
    command += ["--attack-move"] * options.attack_move + ["--all-rounds"] * options.all_rounds
    command += ["--opponent", "/opponent.zip"] if options.opponent else []

    rounds, failures, problems = [], 0, []
    with subprocess.Popen(command, stdout=subprocess.PIPE, text=True, encoding="utf8") as container:
        for line in container.stdout:
            game = json.loads(line)
            rounds += game["rounds"]
            failures += game["failures"]
            problems += [game["problem"]] if game["problem"] else []
            print(f"Game over, {len(rounds)} rounds so far", file=sys.stderr, flush=True)
    kinds = summary(rounds)
    for armies, s in kinds.items():
        print(
            f"{armies}\n    won {s['wins']:.0%} of {s['rounds']} (likely {s['likely'][0]:.0%} to {s['likely'][1]:.0%}), units left {s['left']:.1f} against "
            f"{s['theirs_left']:.1f}, time up in {s['time_up']}, {s['frames']:.0f} frames on average"
        )
    print(f"Steps on which our bot failed and only attack-moved: {failures}")
    for problem in problems:
        print(f"Do not trust this result: {problem}")
    if options.save:
        options.save.write_text(json.dumps({
            "bot": str(options.bot), "opponent": str(options.opponent) if options.opponent else "simple",
            "attack_move": options.attack_move, "failures": failures, "problems": problems, "kinds": kinds, "rounds": rounds,
        }, indent=2))
    sys.exit(bool(container.returncode or failures or problems))


if __name__ == "__main__":
    main()
