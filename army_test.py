"""The test of goal 1: fights between armies at many places on real maps, each played twice with the sides swapped.

    python army_test.py                                      attack-moving against attack-moving, the reference
    python army_test.py --policy focus-fire --maps PylonAIE_v4
    python army_test.py --opponent focus-fire --replays

Each fight adds a line to a file in runs/tests/army-fights, as soon as it ends. We are Terran. Mirrored fights are even.
The others are not: compare a policy with what attack-moving reaches in the same fights.
"""
import argparse
import json
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from ladder_test import git, likely

ROOT = Path(__file__).resolve().parent
OUT = "runs/tests/army-fights"
MAPS = ("LeyLinesAIE_v3", "PersephoneAIE_v4", "PylonAIE_v4", "TorchesAIE_v4", "MagannathaAIE_v2", "UltraloveAIE_v2")
HELD_OUT_MAPS = {"MagannathaAIE_v2", "UltraloveAIE_v2"}  # never trained on
SCRIPTS = ("attack-move", "focus-fire")
KINDS = ("open", "choke", "ramp", "base")  # of places


@dataclass(frozen=True)
class Fight:
    ours: dict[str, int]
    theirs: dict[str, int]
    enemy_race: str
    held_out: bool = False  # never trained on


def _name(army: dict[str, int]) -> str:
    return " + ".join(f"{count} {unit}" for unit, count in army.items())


def _named(*fights: Fight) -> dict[str, Fight]:
    """Fights by their armies, so that no two fights ever have the same name."""
    return {f"{_name(f.ours)} vs {_name(f.theirs)}": f for f in fights}


def _mirrored(held_out: bool = False, **army: int) -> Fight:
    return Fight(army, army, "Terran", held_out)


# Two units more or less can turn an attack-moving army from always winning to never winning. The enemies are sized to
# leave both possible
TEN, MARINES, BIO = {"Marine": 10}, {"Marine": 16}, {"Marine": 12, "Marauder": 4}
FIRST = _named(  # for the first training
    Fight(TEN, {"Zergling": 20}, "Zerg"),
    Fight(TEN, {"Zergling": 25}, "Zerg"),
    Fight(TEN, {"Zealot": 4, "Stalker": 1}, "Protoss"),
)
FIGHTS = FIRST | _named(
    _mirrored(Marine=10),
    _mirrored(Marine=20),
    _mirrored(Marine=10, Marauder=5),
    Fight(MARINES, {"Zergling": 34}, "Zerg"),
    Fight(MARINES, {"Roach": 5, "Zergling": 14}, "Zerg"),
    Fight(BIO, {"Roach": 7, "Zergling": 16}, "Zerg"),
    Fight(MARINES, {"Zealot": 8}, "Protoss"),
    Fight(MARINES, {"Zealot": 5, "Stalker": 3}, "Protoss"),
    Fight(BIO, {"Zealot": 7, "Stalker": 3}, "Protoss"),
    _mirrored(Marine=14, Marauder=3, held_out=True),
    Fight(BIO, {"Baneling": 7, "Zergling": 18}, "Zerg", held_out=True),
    Fight(BIO, {"Adept": 7, "Stalker": 3}, "Protoss", held_out=True),
)


def play(options):
    """Play the fights. Runs in the container."""
    import battle

    scripts = {"attack-move": battle.AttackMove, "focus-fire": battle.FocusFire}
    game = battle.Game()
    try:
        for map_name in options.maps:
            replay = f"{options.name}-{map_name}.SC2Replay" if options.replays else None
            game.start(Path(f"/maps/{map_name}.SC2Map"), seed=options.seed)
            policy, enemy = (scripts[name](game.types) for name in (options.policy, options.opponent))
            value = game.types.army_value
            for number, place in enumerate(game.places(options.places)):
                if place.kind not in options.kinds:
                    continue
                for kind in options.fights:
                    fight = FIGHTS[kind]
                    for repeat in range(options.repeat):
                        seed = options.seed + 1000 * repeat + number
                        for side in (1, 2):
                            game.stage(fight.ours, fight.theirs, place, side, seed, fight.enemy_race)
                            start = game.frame
                            result = game.fight(policy, enemy)
                            print(json.dumps({
                                "test": "army-fights", "at": f"{datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ}",
                                "commit": options.commit, "policy": options.policy, "opponent": options.opponent,
                                "enemy_race": fight.enemy_race, "map": map_name, "place": place.name, "round": None,
                                "game": f"{options.name}/{map_name}/{place.name}/{kind}/{seed}",
                                "side": side,
                                "defends": None, "ours": fight.ours, "theirs": fight.theirs,
                                "ours_value": value(fight.ours), "theirs_value": value(fight.theirs),
                                "ours_value_left": value(result["ours_left"]),
                                "theirs_value_left": value(result["theirs_left"]), "seed": seed,
                                "held_out": fight.held_out or map_name in HELD_OUT_MAPS, "problem": None,
                                "fight": kind, "replay": replay, "start_frame": start, "end_frame": game.frame,
                                **result,
                            }), flush=True)
            if replay:
                game.save_replay(Path("/out") / replay)
    finally:
        game.close()


def table(records: list[dict]) -> str:
    """Win rate and army value left for each kind of fight, and for each kind of place."""
    lines = []
    for title, key in (("fight", lambda r: r["fight"]), ("place", lambda r: r["place"].split()[1])):
        lines.append(f"{title:52} fights   won  (likely)      value left: ours theirs   time up")
        groups = {}
        for r in records:
            groups.setdefault(key(r), []).append(r)
        for name, played in groups.items():
            n, wins = len(played), sum(r["won"] for r in played)
            low, high = likely(wins, n)
            ours, theirs = (sum(r[f"{s}_value_left"] / r[f"{s}_value"] for r in played) / n for s in ("ours", "theirs"))
            time_up = sum(r["end"] == "time" for r in played)
            lines.append(
                f"{name:52} {n:6} {wins / n:5.0%}  ({low:.0%} to {high:.0%})".ljust(82)
                + f"{ours:5.0%} {theirs:6.0%} {time_up:9}"
            )
        lines.append("")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--policy", choices=SCRIPTS, default="attack-move", help="commands our army")
    parser.add_argument("--opponent", choices=SCRIPTS, default="attack-move", help="commands the enemies")
    parser.add_argument("--maps", nargs="+", choices=MAPS, default=MAPS)
    parser.add_argument("--fights", nargs="+", choices=FIGHTS, default=list(FIGHTS), metavar="FIGHT")
    parser.add_argument("--places", type=int, default=4, help="places on each map of each kind")
    parser.add_argument("--kinds", nargs="+", choices=KINDS, default=KINDS, help="of places. In a base, one army has "
                        "buildings around it: ours on side 1, the enemy's on side 2")
    parser.add_argument("--repeat", type=int, default=1, help="how often to play each fight at each place and side")
    parser.add_argument("--seed", type=int, default=0, help="of where the units start")
    parser.add_argument("--replays", action="store_true", help="save a replay for each map, with a copy of the map")
    parser.add_argument("--out", type=Path, default=ROOT / OUT, help="folder for the results")
    parser.add_argument("--map-folder", type=Path, default=ROOT / "maps")
    parser.add_argument("--image", default="microdrl", help="Docker image to play in")
    for hidden in ("--name", "--commit"):  # set for the container
        parser.add_argument(hidden, help=argparse.SUPPRESS)
    options = parser.parse_args()
    if options.name:
        play(options)
        return

    name = f"{datetime.now():%Y%m%d-%H%M%S}-{options.policy}-{options.opponent}"
    commit = git("rev-parse", "--short", "HEAD") + "+" * bool(git("status", "--porcelain"))
    options.out.mkdir(parents=True, exist_ok=True)
    command = ["docker", "run", "--rm", "--init", "--name", "microdrl-army-test", "--network", "none", "--memory", "3g"]
    for folder, target in ((ROOT, "/app:ro"), (options.map_folder, "/maps:ro"), (options.out, "/out")):
        command += ["-v", f"{folder.resolve()}:{target}"]
    command += [options.image, "python", "-B", "army_test.py", "--name", name, "--commit", commit]
    for option in ("policy", "opponent", "places", "repeat", "seed"):
        command += [f"--{option}", str(getattr(options, option))]
    command += ["--maps", *options.maps, "--kinds", *options.kinds, "--fights", *options.fights]
    command += ["--replays"] * options.replays

    records = []
    file = options.out / f"{name}.jsonl"
    with subprocess.Popen(command, stdout=subprocess.PIPE, text=True, encoding="utf8") as container:
        for line in container.stdout:
            records.append(json.loads(line))
            with open(file, "a", encoding="utf8", newline="\n") as results:
                results.write(line)
            if len(records) % 100 == 0:
                print(f"{len(records)} fights, now on {records[-1]['map']}", file=sys.stderr, flush=True)
    if records:
        print(table(records) + f"\nSaved to {file}")
    if container.returncode:
        sys.exit(f"The test stopped early, after {len(records)} fights")


if __name__ == "__main__":
    main()
