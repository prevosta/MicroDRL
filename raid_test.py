"""The raid test: units against the workers and defenders of a base, at real maps' bases. What it decides is in
.scratch/army-fights/raids.md.

    python raid_test.py                                         the rule `raid`, all raids
    python raid_test.py --policy runs/army/steady/model.zip     a model, told to attack the mineral line
    python raid_test.py --policy runs/army/steady/model.zip --mission raid
    python raid_test.py --policy runs/army/steady/model.zip --reach      the same, but its units walk to the mineral line first
    python raid_test.py --policy attack-move --maps PylonAIE_v4 --factor 0.75

Both sides get only what their units see. Each raid adds a line to a file in runs/raids as soon as it ends: not in runs/tests, whose
lines are fights that are won or lost.
"""
import argparse
import json
import math
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean, stdev

from army_test import LONGEST_OF_TWO, MODEL, REPLAY_MAPS, RESULTS, ROOT, RULES, name_of, new_file
from ladder_test import git
from results import kept_maps

OUT = "runs/raids"
SCRIPTS = "attack-move", "walk-in"  # in raids.py
MAPS = "PylonAIE_v4", "LeyLinesAIE_v3", "TorchesAIE_v4"
BASES = 4  # on each map
STATIC = {"Bunker": "production", "SpineCrawler": "supply", "PhotonCannon": "supply"}  # as large as which building of a base


@dataclass(frozen=True)
class Raid:
    ours: dict[str, int]
    theirs: dict[str, int]  # the defenders at the start, with the static ones. A Bunker brings its Marines
    help: dict[str, int]
    race: str
    better_not: bool = False  # it is right to turn back
    only_reported: bool = False  # it does not count in what the test decides
    held_out: bool = False  # never trained on

    @property
    def name(self) -> str:
        text = lambda army: " + ".join(f"{n} {kind}" for kind, n in army.items()) or "nobody"
        return f"{text(self.ours)} raid {text(self.theirs)}, help {text(self.help)}"

    def sized(self, factor: float, raiders: int | None = None) -> "Raid":
        """With more or fewer defenders. The static ones stay, and of the others at least one of each kind. raiders: how many instead
        of the usual number."""
        ours = self.ours if raiders is None else dict.fromkeys(self.ours, raiders)
        return Raid(ours, {k: n if k in STATIC else max(1, round(n * factor)) for k, n in self.theirs.items()},
                    {k: max(1, round(n * factor)) for k, n in self.help.items()}, self.race, self.better_not,
                    self.only_reported, self.held_out)


# Sized on Persephone, so that the middle between the rule `raid` and army/solo-7 is near a net value of 0: .scratch/army-fights/raids.md,
# "The sizes". Not sized: the raid that nobody defends, which no size brings there, and those in which it is right to turn back
RAIDS = {
    "reapers-marines": Raid({"Reaper": 5}, {"Marine": 2}, {"Marine": 4}, "Terran"),
    "reapers-queen": Raid({"Reaper": 4}, {"Queen": 1}, {"Zergling": 8}, "Zerg"),
    "hellions-queen-spine": Raid({"Hellion": 6}, {"Queen": 1, "SpineCrawler": 1}, {"Roach": 4}, "Zerg"),
    "hellions-stalkers": Raid({"Hellion": 6}, {"Stalker": 2}, {"Stalker": 2, "Zealot": 2}, "Protoss"),
    "marines-cannon": Raid({"Marine": 8}, {"PhotonCannon": 1}, {"Stalker": 9}, "Protoss", held_out=True),
    "marines-bunker": Raid({"Marine": 14}, {"Bunker": 1}, {"Marine": 3}, "Terran", held_out=True),
    "reapers-nobody": Raid({"Reaper": 4}, {}, {"Marine": 4}, "Terran", only_reported=True),
    "not-reapers": Raid({"Reaper": 4}, {"Stalker": 4, "PhotonCannon": 1}, {}, "Protoss", better_not=True, held_out=True),
    "not-hellions": Raid({"Hellion": 6}, {"Roach": 4, "Queen": 2}, {}, "Zerg", better_not=True, held_out=True),
}


def play(options):
    """Play the raids. Runs in the container."""
    from missions import TurnBack
    from policy import ModelPolicy
    from raids import SCRIPTS as BY_NAME
    from raids import Defence, RaidGame, starts_of

    game, second, parts = RaidGame(), Defence(not options.workers_stay), Counter()
    game.turn_back = TurnBack(options.back_after, options.back_share)
    policy = replay = None
    bases = {}

    def begin(map_name):
        nonlocal policy, replay
        game.start(Path(f"/maps/{map_name}.SC2Map"), seed=options.seed, second=second, hidden_map=True)
        if options.policy_name.split("+")[0] in SCRIPTS:
            policy = BY_NAME[options.policy_name.split("+")[0]](game)
        else:
            policy = ModelPolicy(game, options.model or options.policy_name.split("+")[0], fog=True, advance=options.advance,
                                 reach=options.reach, go_back=True)
        parts[map_name] += 1
        part = f"-{parts[map_name]}" if parts[map_name] > 1 else ""
        replay = f"{options.name}-{map_name}{part}.SC2Replay" if options.replays else None
        if map_name not in bases:
            bases[map_name] = game.bases(options.bases)

    def save_replay():
        if replay:
            try:
                game.save_replay(Path(RESULTS) / replay, Path(REPLAY_MAPS))
            except Exception as error:  # the results are safe already
                print(f"No replay {replay}: {error}", file=sys.stderr, flush=True)

    try:
        for map_name in options.maps:
            begin(map_name)
            for seed in range(options.seed, options.seed + options.repeat):
                for number, base in enumerate(bases[map_name]):
                    for kind, factor in ((kind, factor) for kind in options.raids for factor in options.factor):
                        raid = RAIDS[kind].sized(factor, options.raiders)
                        for way, jumps, start in starts_of(raid, base, number, seed):
                            if game.frame > LONGEST_OF_TWO:
                                save_replay()
                                begin(map_name)
                            record = {
                                "test": "raids", "commit": options.commit, "policy": options.policy_name, "mission": options.mission,
                                "raid": kind, "name": raid.name, "factor": factor, "raiders": sum(raid.ours.values()), "better_not": raid.better_not, "only_reported": raid.only_reported,
                                "workers_run": not options.workers_stay, "map": map_name, "base": base.place.name, "way": way,
                                "jump": jumps, "seed": seed, "replay": replay,
                            }
                            if start is None:  # nowhere around this base. Not another start instead, as nobody would notice
                                say(record | {"problem": "no such start"})
                                continue
                            game.stage_raid(raid, base, start, seed, options.mission)
                            first = game.frame
                            say(record | {"problem": None, "walk": start.walk, "jumping": start.jump, "start_frame": first,
                                          **game.fight(policy), "end_frame": game.frame,
                                          "withheld": sorted(getattr(policy, "withheld", ()))})
            save_replay()
    finally:
        game.close()


def say(record: dict):
    print(json.dumps({"at": f"{datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ}", **record}), flush=True)


def table(records: list[dict]) -> str:
    """The net value of each raid with its 95% range, and what is reported beside it."""
    lines = [f"{'raid':24} played  net value (likely)       workers  got out  never met a worker  help came"]
    groups = {}
    for r in records:
        groups.setdefault(r["raid"] + ", jump" * r["jump"] + f" x{r['factor']:g}" * (r["factor"] != 1), []).append(r)
    for name, some in groups.items():
        values = [r["net_value"] for r in some]
        middle, about = mean(values), 1.96 * stdev(values) / math.sqrt(len(values)) if len(values) > 1 else math.nan
        out = mean(sum(r["got_out"].values()) / r["raiders"] for r in some)
        lines.append(
            f"{name:24} {len(some):6}  {middle:+6.0f} ({middle - about:+.0f} to {middle + about:+.0f})".ljust(60)
            + f"{mean(r['workers_killed'] for r in some):5.1f}  {out:7.0%}  {mean(not r['met_workers'] for r in some):18.0%}"
            + f"  {mean(r['help_came'] for r in some):9.0%}")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--policy", default="raid", help=f"{', '.join((*SCRIPTS, *RULES))}, or the zip of a model in runs/")
    parser.add_argument("--mission", choices=("raid", "attack"), help="what our units are told, both with the middle of the mineral line. "
                        "Default: raid for the rule raid, attack for all else, as no model has seen a raid")
    parser.add_argument("--advance", action="store_true", help="units attack-move to the mineral line while they know of no enemy")
    parser.add_argument("--reach", action="store_true", help="units walk to the mineral line until they are there or meet somebody, "
                        "whatever the model says. Their mission is a raid, but the model sees one to attack")
    parser.add_argument("--back-after", type=float, metavar="SECONDS", help="call all raiders back this long after they first saw an enemy")
    parser.add_argument("--back-share", type=float, metavar="SHARE", help="call all raiders back once the defenders that they have seen are "
                        "worth more than this share of the raiders that live. With both, whichever comes first")
    parser.add_argument("--maps", nargs="+", default=MAPS)
    parser.add_argument("--raids", nargs="+", choices=RAIDS, default=list(RAIDS), metavar="RAID", help=", ".join(RAIDS))
    parser.add_argument("--bases", type=int, default=BASES, help="on each map")
    parser.add_argument("--repeat", type=int, default=1, help="how many seeds, from --seed on")
    parser.add_argument("--seed", type=int, default=0, help="of where everyone starts")
    parser.add_argument("--factor", type=float, nargs="+", default=[1], help="how many of the moving defenders and of the help there are")
    parser.add_argument("--raiders", type=int, help="how many raiders there are, instead of the number of each raid")
    parser.add_argument("--workers-stay", action="store_true", help="the workers go on mining, whatever happens")
    parser.add_argument("--replays", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--out", type=Path, default=ROOT / OUT)
    parser.add_argument("--map-folder", type=Path, default=ROOT / "maps")
    parser.add_argument("--image", default="microdrl")
    parser.add_argument("--container", default="microdrl-raids", help="its name")
    for hidden in ("--name", "--commit", "--model", "--policy-name"):  # set for the container
        parser.add_argument(hidden, help=argparse.SUPPRESS)
    options = parser.parse_args()
    if options.name:
        play(options)
        return

    model = Path(options.policy).resolve() if options.policy.endswith(".zip") else None
    if model and not model.is_file():
        parser.error(f"no file {model}")
    if not model and options.policy not in (*SCRIPTS, *RULES):
        parser.error(f"unknown policy {options.policy}")
    if (options.advance or options.reach) and options.policy in SCRIPTS:
        parser.error("--advance and --reach are only for models and rules")
    if options.reach and options.mission == "attack":
        parser.error("--reach acts only on a raid")
    options.mission = options.mission or ("raid" if options.policy == "raid" or options.reach else "attack")
    name = (name_of(model) if model else options.policy) + "+advance" * options.advance + "+reach" * options.reach
    name += "".join(f"+back-{what}-{value:g}" for what, value in (("after", options.back_after), ("share", options.back_share)) if value is not None)
    commit = git("rev-parse", "--short", "HEAD") + "+" * bool(git("status", "--porcelain"))
    file = new_file(options.out, f"{name.replace('/', '-')}-{options.mission}")
    kept = kept_maps(options.out)
    kept.mkdir(parents=True, exist_ok=True)
    # A second player has a StarCraft II of its own
    command = ["docker", "run", "--rm", "--init", "--name", options.container, "--network", "none", "--memory", "3500m",
               "--security-opt", "no-new-privileges"]
    folders = [(options.map_folder, "/maps:ro"), (options.out, RESULTS), (ROOT, "/app:ro"), (kept, REPLAY_MAPS)]
    folders += [(model, f"{MODEL}:ro")] if model else []
    for folder, target in folders:
        command += ["-v", f"{folder.resolve()}:{target}"]
    command += [options.image, "python", "-B", "raid_test.py", "--name", file.stem, "--commit", commit, "--policy-name", name]
    for option in ("mission", "bases", "repeat", "seed"):
        command += [f"--{option}", str(getattr(options, option))]
    for option in ("back_after", "back_share"):
        if getattr(options, option) is not None:
            command += [f"--{option.replace('_', '-')}", str(getattr(options, option))]
    command += ["--factor", *map(str, options.factor)]
    command += ["--raiders", str(options.raiders)] if options.raiders else []
    command += ["--maps", *options.maps, "--raids", *options.raids, "--replays" if options.replays else "--no-replays"]
    command += ["--model", MODEL] * bool(model) + ["--advance"] * options.advance + ["--reach"] * options.reach + ["--workers-stay"] * options.workers_stay

    records = []
    with subprocess.Popen(command, stdout=subprocess.PIPE, text=True, encoding="utf8") as container:
        for line in container.stdout:
            records.append(json.loads(line))
            with open(file, "a", encoding="utf8", newline="\n") as results:
                results.write(line)
    played = [r for r in records if not r["problem"]]
    if played:
        print(table(played))
    for text, count in Counter(r["problem"] for r in records if r["problem"]).items():
        print(f"{count} left out: {text}")
    if records:
        print(f"\nSaved to {file}")
    else:
        file.unlink()
    if container.returncode:
        sys.exit(f"The test stopped early, after {len(records)} raids")


if __name__ == "__main__":
    main()
