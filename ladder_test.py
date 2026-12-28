"""Plays the rounds of the micro arena, the map that aiarena plays on, against all three races.

    python ladder_test.py                                         attack-moving against attack-moving, the reference
    python ladder_test.py BOT.zip                                 a packed bot against attack-moving
    python ladder_test.py BOT.zip --opponent Medium               against the game's own AI, at this difficulty
    python ladder_test.py BOT.zip --opponent PATH/angler.zip      against another bot

Works like aiarena: every bot is a program of its own that joins through the ladder protocol, as a user without a name,
and the map's own script runs 10 rounds, each pair of armies twice with the sides swapped. When the time of a round is up,
its defender wins. Other bots are not trusted: the container has no network and sees none of the project.
Every round becomes one line in runs/tests/micro-arena/, which the dashboard reads.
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
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LADDER_MAP = "Tier1MicroAIArena_v6"
RACES = ("Terran", "Protoss", "Zerg")
DIFFICULTIES = ("VeryEasy", "Easy", "Medium", "MediumHard", "Hard", "Harder", "VeryHard")  # without cheats
ATTACK_MOVE = "attack-move"
ROUNDS = 10
AIARENA_USER = 65532
SELF, ENEMY = 1, 4  # raw_pb2.Alliance
VISIBLE = 1  # raw_pb2.DisplayType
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
            self.now |= {"frames": frame - self.now["start"], "ours_left": dict(ours), "theirs_left": dict(theirs)}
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
            "left": sum(sum(r["ours_left"].values()) for r in played) / n,
            "theirs_left": sum(sum(r["theirs_left"].values()) for r in played) / n,
            "time_up": sum(r["end"] == "time" for r in played),
            "frames": sum(r["frames"] for r in played) / n,
        }
    return result


def records(game: dict, about: dict) -> list[dict]:
    """The lines to save for one game, in the format that the dashboard reads."""
    def value(army):
        return sum(count * game["values"][name] for name, count in army.items())

    at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return [
        {
            "test": "micro-arena", "at": at, **about, "enemy_race": game["race"], "map": LADDER_MAP, "place": None,
            "round": r["round"], "game": f"{about['commit']}-{at}-{game['seed']}", "side": game["player"], "defends": r["defends"],
            "ours": r["ours"], "theirs": r["theirs"], "ours_left": r["ours_left"], "theirs_left": r["theirs_left"],
            "ours_value": value(r["ours"]), "theirs_value": value(r["theirs"]),
            "ours_value_left": value(r["ours_left"]), "theirs_value_left": value(r["theirs_left"]),
            "won": r["won"], "end": r["end"], "frames": r["frames"], "seed": game["seed"], "held_out": False,
            "problem": game["problem"], **r.get("sight", {}),
        }
        for r in game["rounds"]
    ]


# Everything below runs in the container


class Relay:
    """Stands between a bot and its game, as aiarena does, and follows the rounds when it is our bot."""

    def __init__(self, game, alone: bool, attack: bool, watch: bool):
        """alone: the opponent is no program. attack: we move its units. watch: this is our bot."""
        self.game = game  # websocket of the game
        self.alone, self.attack, self.watch = alone, attack, watch
        self.rounds = self.types = self.outcome = self.race = None
        self.next_attack = 0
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
                if kind == "join_game" and self.alone:  # the built-in player joins without ports
                    request.join_game.ClearField("server_ports")
                    request.join_game.ClearField("client_ports")
                await self.game.send_bytes(request.SerializeToString())
                answer = (await self.game.receive()).data
                if kind == "join_game" and self.watch:
                    await self._joined(sc2api_pb2.Response.FromString(answer).join_game.player_id)
                elif kind == "join_game":
                    self.race = await self._race(sc2api_pb2.Response.FromString(answer).join_game.player_id)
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

    async def _race(self, player: int) -> str:
        """The race this bot really has. Its opponent is only told "random" when it joins as random."""
        from s2clientprotocol import common_pb2, sc2api_pb2

        info = await self.ask(game_info=sc2api_pb2.RequestGameInfo())
        return next(common_pb2.Race.Name(p.race_actual) for p in info.game_info.player_info if p.player_id == player)

    async def _joined(self, player: int):
        from s2clientprotocol import debug_pb2, sc2api_pb2

        self.rounds = Rounds(player)
        data = await self.ask(data=sc2api_pb2.RequestData(unit_type_id=True))
        self.types = {u.unit_id: u for u in data.data.units}
        if self.attack:
            command = debug_pb2.DebugCommand(game_state=debug_pb2.control_enemy)
            await self.ask(debug=sc2api_pb2.RequestDebug(debug=[command]))

    async def _observed(self, observation):
        import attack_move

        frame, units = observation.observation.game_loop, observation.observation.raw_data.units
        ours, theirs = (
            [u for u in units if u.alliance == side and self.types[u.unit_type].name not in NOT_IN_ARMY]
            for side in (SELF, ENEMY)
        )
        if self.rounds.update(frame, *(Counter(self.types[u.unit_type].name for u in side) for side in (ours, theirs))):
            # Whether the arena hides enemies: how many we see when the round starts, and how far away the nearest one is
            self.rounds.now["sight"] = {
                "seen_at_start": sum(u.display_type == VISIBLE for u in theirs),
                "start_gap": round(min(math.dist((u.pos.x, u.pos.y), (v.pos.x, v.pos.y)) for u in ours for v in theirs), 1),
            }
        if self.attack and ours and theirs and frame >= self.next_attack:
            self.next_attack = frame + attack_move.EVERY
            await self.ask(action=attack_move.orders(theirs, ours))

    def values(self) -> dict[str, int]:
        """Minerals and gas that a unit costs, by name."""
        return {t.name: t.mineral_cost + t.vespene_cost for t in self.types.values()}


def unpack(bot: Path, folder: Path) -> list[str]:
    """Unpack a bot, and return the command that starts it."""
    zipfile.ZipFile(bot).extractall(folder)
    for path in [folder, *folder.rglob("*")]:
        os.chown(path, AIARENA_USER, AIARENA_USER)
    if (folder / "run.py").exists():
        return [sys.executable, "-B", "run.py"]
    program, = (p for p in folder.iterdir() if p.is_file())
    program.chmod(0o755)
    return [f"./{program.name}"]


async def play(race: str | None, seed: int, options) -> dict:
    """One game. race: of an opponent without a program, None for another bot."""
    from aiohttp import web
    from sc2 import maps
    from sc2.data import Difficulty, Race
    from sc2.player import Bot, Computer
    from sc2.sc2process import SC2Process

    folders = [Path("/tmp/ours"), Path("/tmp/opponent")][: 1 if race else 2]
    for folder in folders:
        folder.mkdir(exist_ok=True)
    attack = options.opponent == ATTACK_MOVE
    difficulty = Difficulty["VeryEasy" if attack else options.opponent] if race else None
    games = [SC2Process() for _ in folders]
    programs, servers, logs = [], [], []
    try:
        controllers = await asyncio.gather(*(g.__aenter__() for g in games))
        players = [Bot(Race.Terran, None), Computer(Race[race], difficulty) if race else Bot(Race.Random, None)]
        created = await controllers[0].create_game(maps.get(LADDER_MAP), players, realtime=False, random_seed=seed)
        if created.create_game.HasField("error"):
            raise RuntimeError(f"No game: {created.create_game}")
        relays = [Relay(c._ws, bool(race), attack, watch=i == 0) for i, c in enumerate(controllers)]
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
        problems, failures = [], texts[0].count("Micro failed")
        if (len(rounds.results), counted) != (ROUNDS, told):  # what we saw must explain the result that the map gives
            problems.append(f"{len(rounds.results)} rounds with {points} won, but the map says {told}")
        if failures:
            problems.append(f"our bot failed on {failures} steps and only attack-moved")
        return {
            "race": race or relays[1].race, "player": rounds.player, "seed": seed, "rounds": rounds.results,
            "values": relays[0].values(), "problem": "; ".join(problems) or None,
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
    options.commands = {
        "ours": unpack(Path("/ours.zip"), Path("/tmp/ours")) if options.bot else
        [sys.executable, "-B", "/test/attack_move.py"]
    }
    races = options.races
    if options.opponent.endswith(".zip"):
        options.commands["opponent"], races = unpack(Path("/opponent.zip"), Path("/tmp/opponent")), [None]
    for i in range(options.games):
        for race in races:
            try:
                game = asyncio.run(play(race, options.seed + i, options))
            except Exception as error:
                game = {"error": f"{type(error).__name__}: {error}"}
            print(json.dumps(game), flush=True)
            if "error" in game:  # the next games would most likely fail as well
                sys.exit(1)


def git(*arguments) -> str:
    return subprocess.run(["git", "-C", ROOT, *arguments], capture_output=True, text=True, check=True).stdout.strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("bot", nargs="?", type=Path, help="zip of our bot. Without one, our units attack-move")
    parser.add_argument("--opponent", default=ATTACK_MOVE, help=f"{ATTACK_MOVE}, one of {', '.join(DIFFICULTIES)}, or "
                        "the zip of another bot, which needs a second game, so about 2 GB more")
    parser.add_argument("--races", nargs="+", choices=RACES, default=RACES, help="of an opponent that is no zip")
    parser.add_argument("--games", type=int, default=10, help="games against each race, or against the other bot")
    parser.add_argument("--seed", type=int, default=0, help="of the first game. Each next game adds 1")
    parser.add_argument("--policy", help="name of our side in the results. The default is the name of the zip")
    parser.add_argument("--save", type=Path, default=ROOT / "runs/tests/micro-arena", help="folder for the results")
    parser.add_argument("--image", default="microdrl", help="Docker image to play in")
    parser.add_argument("--inside", action="store_true", help=argparse.SUPPRESS)
    options = parser.parse_args()
    if options.inside:
        inside(options)
        return

    zipped = options.opponent.endswith(".zip")
    if not zipped and options.opponent not in (ATTACK_MOVE, *DIFFICULTIES):
        parser.error(f"unknown opponent {options.opponent}")
    files = {ROOT / name: f"/test/{name}" for name in ("ladder_test.py", "attack_move.py", "ladder.py")}
    files[ROOT / f"maps/{LADDER_MAP}.SC2Map"] = f"/root/StarCraftII/Maps/{LADDER_MAP}.SC2Map"
    if options.bot:
        files[options.bot] = "/ours.zip"
    if zipped:
        files[Path(options.opponent)] = "/opponent.zip"
    for file in files:
        if not file.is_file():
            sys.exit(f"No file {file}")
    command = ["docker", "run", "--rm", "--init", "--name", "microdrl-ladder-test", "--network", "none"]
    command += ["--memory", "5g" if zipped else "2500m", "--security-opt", "no-new-privileges"]
    for file, target in files.items():
        command += ["-v", f"{file.resolve()}:{target}:ro"]
    command += [options.image, "python", "-B", "/test/ladder_test.py", "--inside", *["/ours.zip"] * bool(options.bot)]
    command += ["--games", str(options.games)]
    command += ["--seed", str(options.seed), "--opponent", "/opponent.zip" if zipped else options.opponent]
    command += ["--races", *options.races]

    opponent = Path(options.opponent).stem if zipped else options.opponent
    about = {
        "commit": git("rev-parse", "--short", "HEAD") + "+" * bool(git("status", "--porcelain")),
        "policy": options.policy or (options.bot.stem if options.bot else ATTACK_MOVE),
        "opponent": f"computer-{opponent}" if opponent in DIFFICULTIES else opponent,
    }
    options.save.mkdir(parents=True, exist_ok=True)
    name = f"{datetime.now():%Y%m%d-%H%M%S}-{about['policy'].replace('/', '-')}-{about['opponent']}.jsonl"
    lines, error = [], None
    with subprocess.Popen(command, stdout=subprocess.PIPE, text=True, encoding="utf8") as container:
        for line in container.stdout:
            game = json.loads(line)
            if error := game.get("error"):
                break
            new = records(game, about)
            lines += new
            with open(options.save / name, "a", encoding="utf8", newline="\n") as file:
                file.writelines(json.dumps(r) + "\n" for r in new)
            print(f"{game['race']}: {sum(r['won'] for r in new)} of {len(new)} rounds won, {game['problem'] or 'no problem'}", flush=True)
    trusted = [r for r in lines if not r["problem"]]
    for race in RACES:
        played = [r for r in trusted if r["enemy_race"] == race]
        if not played:
            continue
        low, high = likely(sum(r["won"] for r in played), len(played))
        print(f"\nAgainst {race}: won {sum(r['won'] for r in played) / len(played):.0%} of {len(played)} rounds ({low:.0%} to {high:.0%})")
        for number in range(1, ROUNDS + 1):
            for armies, s in summary([r for r in played if r["round"] == number]).items():
                print(f"  {number:2} {s['wins']:5.0%} of {s['rounds']:3}  time up in {s['time_up']:2}  units left {s['left']:4.1f} : {s['theirs_left']:4.1f}  "
                      f"{'defends' if played[0]['side'] % 2 == number % 2 else 'attacks'}  {armies}")
    print(f"\n{len(lines) - len(trusted)} rounds left out because of a problem. Saved to {options.save / name}")
    if error:
        print(f"Stopped early: {error}")
    sys.exit(bool(container.returncode or error or len(trusted) < len(lines)))


if __name__ == "__main__":
    main()
