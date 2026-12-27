"""Lets the downloaded micro arena bots command the enemy army in our fights on real maps.

    python red_team.py angler sharpy-micro-T          what each bot does in a few fights in a row, against attack-moving

Every bot is a program of its own, in a second game that is joined to ours, as on aiarena. We stage the fights and command
our army, the bot only gets to see and command the enemies. The bots are not trusted: each runs in a container of its own,
without a network, as a user that cannot read our code, and what it asks the game goes through `Relay`.
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

from army_test import KINDS
from second import JOINING, PORTS, BotPlayer, Relay

ROOT = Path(__file__).resolve().parent
BOTS = {  # the races whose units each can command
    "sharpy-micro-T": ("Terran", "Protoss", "Zerg"), "sharpy-micro-P": ("Protoss",), "sharpy-micro-Z": ("Zerg",),
    "angler": ("Protoss",), "Nani-Z": ("Zerg",), "kiss": ("Terran", "Protoss", "Zerg"), "a_move_bot": ("Terran", "Protoss", "Zerg"),
}
_BIO = "10 Marine + 5 Marauder [Combat Shield & Concussive Shells & Stimpack]"
PROBE = {  # fights of army_test.py. In the second of each race, the enemy has upgrades
    "Terran": ("10 Marine + 5 Marauder vs 10 Marine + 5 Marauder", f"{_BIO} vs {_BIO}"),
    "Protoss": ("16 Marine vs 5 Zealot + 3 Stalker", "16 Marine [Combat Shield & Stimpack] vs 8 Zealot [Charge]"),
    "Zerg": ("12 Marine + 4 Marauder vs 7 Roach + 16 Zergling",
             "16 Marine [Combat Shield & Stimpack] vs 40 Zergling [Zergling speed]"),
}
INSIDE = "/root/ours"  # only root can look into /root
FILES = ("red_team.py", "second.py", "ladder_test.py", "army_test.py", "battle.py", "battlefield.py", "abilities.py",
         "upgrades.py", "results.py")


def probe(options):
    """Play the fights with one bot. Runs in the container."""
    import asyncio

    import battle
    from army_test import FIGHTS
    from battlefield import Ground, without_bases
    from s2clientprotocol import sc2api_pb2
    from sc2 import maps
    from sc2.bot_ai import BotAI
    from sc2.client import Client
    from sc2.data import Race
    from sc2.paths import Paths
    from sc2.player import Bot
    from sc2.portconfig import Portconfig
    from sc2.sc2process import SC2Process

    log = Path("/tmp/log")

    class Game(battle.Game):
        """Like battle.Game, but the enemy is a bot with a game of its own."""

        second = None

        @property
        def relay(self) -> Relay | None:
            return self.second and self.second.relay

        def run(self, work):
            return super().run(self.second.watch(work) if self.second else work)

        async def _start(self, map_file: Path, enemy_race: str, ai, seed: int):
            self.map = Paths.MAPS / f"{map_file.stem}_empty.SC2Map"
            self.map.write_bytes(without_bases(map_file))
            self.process, self.second = SC2Process(), BotPlayer(Path("/bot.zip"), enemy_race, log=log)
            self.controller, _ = await asyncio.gather(self.process.__aenter__(), self.second.start())
            self.client = Client(self.controller._ws)
            players = [Bot(Race.Terran, BotAI()), Bot(Race[enemy_race], BotAI())]
            made = await self.controller.create_game(maps.get(self.map.stem), players, realtime=False, random_seed=seed)
            if made.create_game.HasField("error"):
                raise RuntimeError(f"create_game failed: {made.create_game}")
            ports = Portconfig(server_ports=PORTS[0], player_ports=[PORTS[1]])
            await asyncio.gather(self.client.join_game(race=Race.Terran, portconfig=ports), self.second.join())
            await self.client.debug_show_map()
            self.ai, self.upgrades = None, battle.NO_UPGRADES
            data = await self.client._execute(data=sc2api_pb2.RequestData(unit_type_id=True))
            self.unit_data = data.data.units
            self.types = battle.UnitTypes(self.unit_data)
            await self.client.step(2)
            await self._observe()
            names = ((self.types.name[u.unit_type], u.pos) for u in self.units)
            self.resources = [
                ("geyser" if "Geyser" in name else "mineral", pos.x, pos.y)
                for name, pos in names if "Geyser" in name or "MineralField" in name
            ]
            self.start_raw = (await self.client.get_game_info())._proto.start_raw
            self.ground = Ground.of_game(self.start_raw)

        def close(self):
            if self.second:
                self.loop.run_until_complete(self.second.close())
            super().close()

    battle.PATIENCE = JOINING + 60
    # A bot joins as one race, but can be given units of others
    for race, units in [(race, [race]) for race in options.races] if not options.join else [(options.join, options.races)]:
        game, began = Game(), time.time()
        try:
            game.start(Path(f"/maps/{options.map}.SC2Map"), race, seed=options.seed)
            battle.PATIENCE = 60
            say(event="joined", race=race, wanted=game.relay.wanted, seconds=time.time() - began)
            policy = battle.SCRIPTS["attack-move"](game.types)
            for number, place in enumerate(game.places(options.places)):
                if place.kind not in options.kinds:
                    continue
                for kind in [name for unit_race in units for name in PROBE[unit_race]]:
                    fight = FIGHTS[kind]
                    for side in (1, 2):
                        began = time.time()
                        game.stage(fight.ours, fight.theirs, place, side, number, fight.enemy_race, fight.upgrades)
                        game.relay.reset()
                        started, tags = game.frame, set(game.theirs)
                        result, relay = game.fight(policy), game.relay
                        say(event="fight", race=race, fight=kind, place=place.name, side=side, **result,
                            seconds=time.time() - began, units=len(tags), commanded=len(tags & relay.commanded),
                            others=len(relay.commanded - tags), seen=relay.seen, seen_first=relay.seen_first,
                            ours=sum(fight.ours.values()), upgrades=relay.upgrades, steps=relay.steps,
                            first=None if relay.first is None else relay.first - started,
                            last=None if relay.last is None else relay.last - started,
                            orders=dict(relay.orders.most_common(6)))
            say(event="end", race=race, asked=dict(game.relay.asked), sent=dict(game.relay.sent),
                says=game.relay.says[:12], refused=dict(game.relay.refused), memory=memory(), processes=processes())
        except Exception as error:
            say(event="problem", race=race, text=f"{type(error).__name__}: {error}", seconds=time.time() - began,
                wanted=getattr(getattr(game, "relay", None), "wanted", None), asked=dict(game.relay.asked) if game.relay else None,
                log=log.read_text(errors="replace")[-2500:] if log.exists() else "")
        finally:
            game.close()
        battle.PATIENCE = JOINING + 60


def memory() -> float | None:
    """The most this container ever used, in GB."""
    peak = Path("/sys/fs/cgroup/memory.peak")
    return int(peak.read_text()) / 2**30 if peak.exists() else None


def processes() -> dict[str, list[float]]:
    """The memory of every large process now, in GB: two games, the bot and we."""
    found = {}
    for status in Path("/proc").glob("[0-9]*/status"):
        try:
            lines = dict(line.split(":", 1) for line in status.read_text().splitlines() if ":" in line)
        except OSError:  # it ended just now
            continue
        size = int(lines.get("VmRSS", "0 kB").split()[0]) / 2**20
        if size > 0.02:
            found.setdefault(lines["Name"].strip(), []).append(round(size, 2))
    return found


def say(**line):
    print(json.dumps(line), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("bots", nargs="+", help=f"zips in --opponents, as NAME/NAME.zip: {', '.join(BOTS)}")
    parser.add_argument("--races", nargs="+", choices=PROBE, help="default: all that the bot can command")
    parser.add_argument("--join", choices=PROBE, help="join one game as this race, for the fights of all races")
    parser.add_argument("--map", default="PylonAIE_v4")
    parser.add_argument("--places", type=int, default=1, help="of each kind")
    parser.add_argument("--kinds", nargs="+", choices=KINDS, default=KINDS, help="of places")
    parser.add_argument("--memory", default="3500m", help="the most that the container may use")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--opponents", type=Path, default=ROOT / "runs/ladder/opponents")
    parser.add_argument("--map-folder", type=Path, default=ROOT / "maps")
    parser.add_argument("--image", default="microdrl", help="Docker image to play in")
    parser.add_argument("--inside", action="store_true", help=argparse.SUPPRESS)
    options = parser.parse_args()
    if options.inside:
        probe(options)
        return
    for bot in options.bots:
        command = ["docker", "run", "--rm", "--init", "--name", "microdrl-red-team", "--network", "none", "--memory", options.memory,
                   "--security-opt", "no-new-privileges"]
        files = {ROOT / name: f"{INSIDE}/{name}" for name in FILES}
        files[options.opponents / bot / f"{bot}.zip"] = "/bot.zip"
        files[options.map_folder / f"{options.map}.SC2Map"] = f"/maps/{options.map}.SC2Map"
        for file, target in files.items():
            if not file.is_file():
                sys.exit(f"No file {file}")
            command += ["-v", f"{file.resolve()}:{target}:ro"]
        command += ["-w", INSIDE, options.image, "python", "-B", "red_team.py", bot, "--inside", "--map", options.map]
        command += ["--places", str(options.places), "--seed", str(options.seed), "--kinds", *options.kinds]
        command += ["--races", *(options.races or BOTS.get(bot, PROBE))]
        command += ["--join", options.join] if options.join else []
        with subprocess.Popen(command, stdout=subprocess.PIPE, text=True, encoding="utf8") as container:
            for line in container.stdout:
                try:
                    json.loads(line)
                except ValueError:
                    continue
                print(json.dumps({"bot": bot, **json.loads(line)}), flush=True)


if __name__ == "__main__":
    main()
