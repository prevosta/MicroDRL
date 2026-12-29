"""The test of goal 1: fights between armies at many places on real maps, each played twice with the sides swapped.

    python army_test.py                                      attack-moving against attack-moving, the reference
    python army_test.py --policy focus-fire --maps PylonAIE_v4
    python army_test.py --policy runs/army/steady/model.zip --fog --progress
    python army_test.py --set sharpy-v1 --opponent bot-sharpy-micro-T        against a downloaded bot
    python army_test.py --opponent model-steady                              against a frozen model of ours

Each fight adds a line to a file in runs/tests/army-fights, as soon as it ends. We are Terran. Mirrored fights are even.
The others are not: compare a policy with what attack-moving reaches in the same fights.
"""
import argparse
import functools
import hashlib
import json
import subprocess
import sys
import time
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from ladder_test import git, likely
from results import kept_maps

ROOT = Path(__file__).resolve().parent
OUT = "runs/tests/army-fights"
MAPS = ("LeyLinesAIE_v3", "PersephoneAIE_v4", "PylonAIE_v4", "TorchesAIE_v4", "MagannathaAIE_v2", "UltraloveAIE_v2")
HELD_OUT_MAPS = {"MagannathaAIE_v2", "UltraloveAIE_v2"}  # never trained on
SCRIPTS = ("attack-move", "focus-fire", "attack-move-stim", "wait")
# In lessons.py. They know only what a model knows
RULES = ("kiting", "kiting-stim", "step-back", "melee", "trade", "step-back-siege", "step-back-lock",
         "step-back-heal", "step-back-repair", "step-back-boost", "step-back-carry", "step-back-medivac",
         "step-back-mine", "step-back-ghost", "step-back-advance", "raid", "raid-old")
KINDS = ("open", "choke", "ramp", "base")  # of places
# Game frames in one replay: saving one above 4 MiB closes the game. With one player 209,000 frames were too many and 136,000 took
# at most 3.0 MB. With two, 97,000 took 3.5 MB. The sets stay below the first, so that they are played in one game, as always
LONGEST, LONGEST_OF_TWO = 150_000, 100_000
PLACES = 4  # on each map of each kind


@dataclass(frozen=True)
class Fight:
    ours: dict[str, int]
    theirs: dict[str, int]
    enemy_race: str
    held_out: bool = False  # never trained on
    upgrades: tuple[tuple[str, ...], tuple[str, ...]] = ((), ())  # ours and theirs, by the names in upgrades.py


def _name(army: dict[str, int], upgrades: tuple[str, ...]) -> str:
    units = " + ".join(f"{count} {unit}" for unit, count in army.items())
    return f"{units} [{' & '.join(sorted(upgrades))}]" if upgrades else units


def _named(*fights: Fight) -> dict[str, Fight]:
    """Fights by their armies and upgrades, so that no two fights ever have the same name."""
    return {f"{_name(f.ours, f.upgrades[0])} vs {_name(f.theirs, f.upgrades[1])}": f for f in fights}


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
PLAIN = FIRST | _named(  # without upgrades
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
    Fight(BIO, {"Adept": 7, "Stalker": 3}, "Protoss"),  # held out until army/steady, which learns from it
)
# Never trained on, and sized with the kiting rule only, on 48 fights each on Ley Lines and Pylon
FRESH = _named(
    _mirrored(Marine=24, held_out=True),
    Fight({"Marine": 14, "Marauder": 4}, {"Adept": 7, "Stalker": 4}, "Protoss", held_out=True),
)
HARD = _named(  # for those of PLAIN that good players nearly always win
    Fight(MARINES, {"Zergling": 38}, "Zerg", held_out=True),
    Fight(MARINES, {"Roach": 6, "Zergling": 15}, "Zerg", held_out=True),
    Fight(BIO, {"Roach": 7, "Zergling": 18}, "Zerg", held_out=True),
    Fight(BIO, {"Baneling": 9, "Zergling": 21}, "Zerg", held_out=True),
)
STIM, SHELLS = ("Stimpack", "Combat Shield"), ("Stimpack", "Combat Shield", "Concussive Shells")
UPGRADED = _named(
    # Hopeless without using Stimpack. Sized on 48 fights each on Pylon, one of the maps they are tested on
    Fight(MARINES, {"Zergling": 40}, "Zerg", upgrades=(STIM, ("Zergling speed",))),
    Fight(MARINES, {"Zealot": 8}, "Protoss", upgrades=(STIM, ("Charge",))),
    Fight(BIO, {"Roach": 10, "Zergling": 22}, "Zerg", upgrades=(SHELLS, ("Zergling speed",))),
    # Can be won without it. Using it still helps in both
    Fight(TEN, {"Zergling": 20}, "Zerg", upgrades=(("Stimpack",), ())),
    Fight({"Marine": 10, "Marauder": 5}, {"Marine": 10, "Marauder": 5}, "Terran", upgrades=(SHELLS, SHELLS)),
    # Sized on 24 fights on Ley Lines
    Fight(BIO, {"Zealot": 8, "Stalker": 3}, "Protoss", held_out=True, upgrades=(SHELLS, ("Charge",))),
)
RESTRAINT = _named(
    # The rule wins 13 points less when it uses Stimpack: .scratch/army-fights/upgrades.md, section 6
    Fight(TEN, {"Hellion": 7}, "Terran", upgrades=(("Stimpack",), ())),
    # More than 50 points less: section 7. Held out until army/careful, which learns from them
    Fight({"Marine": 14}, {"Ghost": 6}, "Terran", upgrades=(("Stimpack",), ())),
    Fight({"Marine": 14}, {"Immortal": 3}, "Protoss", upgrades=(("Stimpack",), ())),
    # 21 and 26 points less, and in the last one 49 more: training-proposals.md, section 17
    Fight({"Marine": 14}, {"Cyclone": 4}, "Terran", held_out=True, upgrades=(("Stimpack",), ())),
    Fight({"Marine": 18}, {"Cyclone": 5}, "Terran", held_out=True, upgrades=(("Stimpack",), ())),
    Fight({"Marine": 14}, {"Hydralisk": 7}, "Zerg", held_out=True, upgrades=(("Stimpack",), ())),
)
# One kind of unit alone against one kind of enemy, without upgrades: training-proposals.md, section 18. Sized on Ley Lines so that the better of
# two rules wins about 62%. For each unit: the enemies, how many of both, and those that lots keep out of all lessons
_ALONE = {
    "Marauder": ({"Marine": (8, 21), "Marauder": (8, 8), "HellionTank": (8, 9), "Zealot": (8, 8), "Adept": (6, 8), "Zergling": (8, 31),
                  "Roach": (8, 13)}, ("Zealot", "Roach")),
    "Reaper": ({"Marine": (12, 16), "Marauder": (17, 10), "HellionTank": (9, 12), "Zealot": (9, 12), "Stalker": (12, 7), "Adept": (18, 10),
                "Zergling": (12, 48), "Roach": (21, 12), "Hydralisk": (13, 8)}, ("Marine", "Stalker")),
    "Hellion": ({"Marine": (10, 16), "Marauder": (15, 8), "HellionTank": (7, 10), "Zealot": (6, 10), "Stalker": (13, 6), "Adept": (10, 8),
                 "Roach": (19, 10), "Hydralisk": (10, 7)}, ("Adept", "Marine")),
    "Ghost": ({"Marine": (6, 22), "HellionTank": (6, 13), "Zealot": (6, 12), "Adept": (6, 12), "Zergling": (6, 40), "Roach": (6, 6),
               "Hydralisk": (6, 12)}, ("HellionTank", "Zealot")),
    "SiegeTank": ({"Marine": (4, 20), "Marauder": (4, 7), "HellionTank": (4, 9), "Zealot": (4, 7), "Zergling": (4, 26), "Roach": (4, 10),
                   "Hydralisk": (4, 8)}, ("Zealot", "HellionTank")),
}
_RACES = {"Zealot": "Protoss", "Stalker": "Protoss", "Adept": "Protoss", "Zergling": "Zerg", "Roach": "Zerg", "Hydralisk": "Zerg"}
ALONE = _named(*(
    Fight({unit: ours}, {enemy: theirs}, _RACES.get(enemy, "Terran"), held_out=enemy in kept_out)
    for unit, (enemies, kept_out) in _ALONE.items() for enemy, (ours, theirs) in enemies.items()
))
# Marines beside Siege Tanks: training-proposals.md, section 20. Sizes from research/siege_against.py. Sieging gains in the first five
# and loses in the others. Those with enemies from the side can not be staged here
_TANKS = {"Marine": 12, "SiegeTank": 3}
WITH_TANKS = _named(
    Fight(_TANKS, {"Roach": 12, "Ravager": 2}, "Zerg"),
    Fight(_TANKS, {"Zergling": 20, "Mutalisk": 6}, "Zerg"),
    Fight(_TANKS, {"Marine": 14, "SiegeTank": 4}, "Terran"),
    Fight(_TANKS, {"Adept": 13}, "Protoss"),
    Fight(_TANKS, {"Zergling": 32, "Baneling": 11}, "Zerg", held_out=True),
    Fight({"Marine": 4, "SiegeTank": 3}, {"Zealot": 5}, "Protoss", upgrades=((), ("Charge",))),
    Fight(_TANKS, {"Zealot": 4, "VoidRay": 2}, "Protoss"),
    Fight(_TANKS, {"Zealot": 4, "Immortal": 3}, "Protoss"),
    Fight(_TANKS, {"Zealot": 8}, "Protoss", upgrades=((), ("Charge",))),
    Fight(_TANKS, {"Zergling": 34}, "Zerg", upgrades=((), ("Zergling speed",))),
    Fight(_TANKS, {"Zealot": 5, "Tempest": 2}, "Protoss", held_out=True),
)
# With Medivacs and mixed armies: training-proposals.md, section 21. The game heals in them. No mix of all four kinds is trained on
_BIO, _TANKS_TOO = {"Marine": 12, "Marauder": 4, "Medivac": 2}, _TANKS | {"Medivac": 2}
_ALL_FOUR = {"Marine": 10, "Marauder": 3, "SiegeTank": 2, "Medivac": 2}
_OURS_HAVE, _CHARGE, _SPEED = ("Stimpack", "Combat Shield"), ("Charge",), ("Zergling speed",)
WITH_MEDIVACS = _named(
    Fight(_BIO, {"Roach": 17}, "Zerg", upgrades=(_OURS_HAVE, ())),
    Fight(_BIO, {"Immortal": 5}, "Protoss", upgrades=(_OURS_HAVE, ())),
    Fight(_TANKS_TOO, {"Roach": 16, "Ravager": 3}, "Zerg", upgrades=(_OURS_HAVE, ())),
    Fight(_TANKS_TOO, {"Marine": 16, "SiegeTank": 3, "Medivac": 2}, "Terran", upgrades=(_OURS_HAVE, _OURS_HAVE)),
    Fight(_BIO, {"Zealot": 6, "Stalker": 4, "Colossus": 1}, "Protoss", upgrades=(_OURS_HAVE, _CHARGE)),
    Fight(_BIO, {"Zergling": 42, "Queen": 5}, "Zerg", upgrades=(_OURS_HAVE, _SPEED)),
    Fight(_BIO, {"Zergling": 32, "Baneling": 11}, "Zerg", held_out=True, upgrades=(_OURS_HAVE, _SPEED)),
    Fight(_BIO, {"Zealot": 6, "Colossus": 2}, "Protoss", held_out=True, upgrades=(_OURS_HAVE, _CHARGE)),
    Fight(_TANKS_TOO, {"Zergling": 34, "Baneling": 12}, "Zerg", held_out=True, upgrades=(_OURS_HAVE, _SPEED)),
    Fight(_BIO, {"Zealot": 7, "Stalker": 5, "Immortal": 1}, "Protoss", held_out=True, upgrades=(_OURS_HAVE, _CHARGE)),
    Fight(_ALL_FOUR, {"Stalker": 12, "Colossus": 1}, "Protoss", held_out=True, upgrades=(_OURS_HAVE, ())),
    Fight(_ALL_FOUR, {"Zergling": 38, "Baneling": 12}, "Zerg", held_out=True, upgrades=(_OURS_HAVE, _SPEED)),
    Fight({"Marine": 20, "Marauder": 6, "SiegeTank": 3, "Medivac": 4}, {"Zealot": 9, "Stalker": 7, "Immortal": 2, "Colossus": 2},
          "Protoss", held_out=True, upgrades=(_OURS_HAVE, _CHARGE)),
)
FIGHTS = PLAIN | FRESH | HARD | UPGRADED | RESTRAINT | ALONE | WITH_TANKS | WITH_MEDIVACS
AGAINST = " against "

# What every model plays from the same starts, once from each side, so that videos can show how our play changes. One
# from each skill that we teach or test. On a map and from starts that no training has. Never change it: add another
_SHOW_STIM, _SHOW_BIO = "16 Marine [Combat Shield & Stimpack]", "12 Marine + 4 Marauder"
PROGRESS = (
    "10 Marine vs 10 Marine", "20 Marine vs 20 Marine", "10 Marine + 5 Marauder vs 10 Marine + 5 Marauder",
    "16 Marine vs 34 Zergling", "16 Marine vs 8 Zealot", f"{_SHOW_BIO} vs 7 Roach + 16 Zergling",
    f"{_SHOW_BIO} vs 7 Baneling + 18 Zergling", f"{_SHOW_BIO} vs 7 Adept + 3 Stalker",
    f"{_SHOW_STIM} vs 8 Zealot [Charge]",
    f"{_SHOW_BIO} [Combat Shield & Concussive Shells & Stimpack] vs 10 Roach + 22 Zergling [Zergling speed]",
    "14 Marine [Stimpack] vs 3 Immortal", "14 Marine [Stimpack] vs 4 Cyclone",
)
PROGRESS_MAP, PROGRESS_SEED, PROGRESS_SET = "MagannathaAIE_v2", 770000, "progress-v1"

# What a worker counts in the trade, value destroyed minus value lost: its price of 50 and about a minute of its mining. By
# the user's decision; .scratch/army-fights/training-proposals.md, section 19, says how we would notice that it is wrong
WORKER, WORKERS = 100, {"SCV", "Probe", "Drone"}


def trade_value(price: dict[str, int], army: dict[str, int]) -> int:
    """What an army counts in the trade. price: of each unit, in minerals and gas."""
    return sum((WORKER if name in WORKERS else price[name]) * count for name, count in army.items())


def fight_and_opponent(name: str) -> tuple[str, str]:
    """What the name of a fight in a training means: which fight, and the script that commands its enemies.

    "10 Marine vs 20 Zergling" is against attack-move, "10 Marine vs 20 Zergling against focus-fire" the same fight
    against another script. This way one training can have both, and tell them apart."""
    fight, _, opponent = name.partition(AGAINST)
    return fight, opponent or SCRIPTS[0]


def name_in_training(fight: str, opponent: str) -> str:
    """The other way around."""
    return fight if opponent == SCRIPTS[0] else fight + AGAINST + opponent


def fight_in_training(name: str) -> str:
    """The name, if there is such a fight. For options of train.py."""
    fight, opponent = fight_and_opponent(name)
    if fight not in FIGHTS:
        raise argparse.ArgumentTypeError(f"no fight {fight!r} in army_test.py")
    if AGAINST in name and opponent not in SCRIPTS[1:]:
        raise argparse.ArgumentTypeError(f"{name!r}: after{AGAINST}comes one of {', '.join(SCRIPTS[1:])}. Without it, "
                                         f"the enemy is {SCRIPTS[0]}")
    if opponent == "attack-move-stim" and "Stimpack" not in FIGHTS[fight].upgrades[1]:
        raise argparse.ArgumentTypeError(f"{name!r}: the enemy has no Stimpack in this fight")
    return name


# What a policy has to play to be compared with others: fights and kinds of places, on all maps, both sides. When any of
# it changes, or how a fight is staged, give the set a new name and play every policy again
SETS = {
    "v1": ([name for name in PLAIN if name not in FIRST], KINDS[:3]),
    "first-training": (list(FIRST), KINDS[:3]),
    "base-v1": ([name for name in PLAIN if name not in FIRST], KINDS[3:]),
    "upgrades-v1": (list(UPGRADED), KINDS[:3]),
    "fresh-v1": (list(FRESH), KINDS[:3]),
    "hard-v1": (list(HARD), KINDS[:3]),
}


# Against downloaded bots, whose fights take long: how many places of each kind, on each map. sharpy commands all these
# enemies. Written down before it was played: .scratch/army-fights/red-team.md
SHARPY_SET, SHARPY_PLACES = "sharpy-v1", 1
_BIO_STIM = "10 Marine + 5 Marauder [Combat Shield & Concussive Shells & Stimpack]"
SETS[SHARPY_SET] = ([
    "10 Marine + 5 Marauder vs 10 Marine + 5 Marauder", f"{_BIO_STIM} vs {_BIO_STIM}",
    "16 Marine vs 5 Zealot + 3 Stalker", "16 Marine [Combat Shield & Stimpack] vs 8 Zealot [Charge]",
    "12 Marine + 4 Marauder vs 7 Roach + 16 Zergling", "16 Marine [Combat Shield & Stimpack] vs 40 Zergling [Zergling speed]",
], KINDS[:3])

HIDDEN = "+hidden-map"  # after the opponent's name in results, as such fights are others than those with the map revealed

# Opponents that are no scripts join as a second player: see second.py. The prefix, and where their files are
JOINED = {"model-": ("runs/army", "model.zip"), "bot-": ("runs/ladder/opponents", None)}  # None: NAME.zip
# In the container. Only root can look into /root, so a bot cannot, and /app is not there when a bot plays
OPPONENTS, RESULTS, REPLAY_MAPS, MODEL, OURS = (
    f"/root/{name}" for name in ("opponents", "out", "replay-maps", "model.zip", "ours"))


def opponent_file(name: str, folder: Path | None = None) -> Path | None:
    """The file of an opponent that joins as a second player. None for a script. folder: has one for each opponent."""
    for prefix, (usual, file) in JOINED.items():
        if name.startswith(prefix):
            own = name[len(prefix):]
            return (folder or ROOT / usual) / own / (file or f"{own}.zip")
    return None


def set_of(fight: str, place_kind: str) -> str | None:
    """Of the sets that are played at PLACES places."""
    return next((name for name, (fights, kinds) in SETS.items()
                 if name != SHARPY_SET and fight in fights and place_kind in kinds), None)


# What a record says about how a fight went. Without an answer if it had a problem
RESULT = ("ours_left", "theirs_left", "ours_value_left", "theirs_value_left", "destroyed", "lost", "won", "end", "frames")


def say(record: dict):
    print(json.dumps({"at": f"{datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ}", **record}), flush=True)


def play(options):
    """Play the fights. Runs in the container."""
    import battle
    from second import opponent

    game = policy = enemy = replay = None
    file = opponent_file(options.opponent, Path(OPPONENTS))
    extra = {} if options.decisions is None else {"decisions": options.decisions}  # only for snapshots
    extra |= {"fog": True} if options.fog else {}
    extra |= {"advance": True} if options.advance else {}
    extra |= {"hidden_map": True} if options.hidden_map else {}
    if file:  # with the map revealed, a bot sees everything. A model's folder can be overwritten, so say which it was
        extra |= {"opponent_fog": options.hidden_map or options.opponent.startswith("model-"),
                  "opponent_file": hashlib.sha256(file.read_bytes()).hexdigest()[:12]}
    standard = options.places == PLACES and options.seed == 0  # the places and starts that belong to a set
    parts = Counter()  # games on each map

    def begin(map_name):
        """Start a game on this map, with everything that belongs to it."""
        nonlocal policy, enemy, replay
        game.start(Path(f"/maps/{map_name}.SC2Map"), seed=options.seed, second=second,
                   hidden_map=options.hidden_map)
        enemy = script and script(game.types)
        if options.model or options.policy.startswith(RULES):
            from policy import ModelPolicy

            policy = ModelPolicy(game, options.model or options.policy.split("+")[0], options.fog, options.draw,
                                 options.advance)
        else:
            policy = battle.SCRIPTS[options.policy](game.types)
        parts[map_name] += 1
        part = f"-{parts[map_name]}" if parts[map_name] > 1 else ""
        replay = f"{options.name}-{map_name}{part}.SC2Replay" if options.replays else None  # about 10 KB for each fight

    def save_replay():
        if replay:
            try:
                game.save_replay(Path(RESULTS) / replay, Path(REPLAY_MAPS))
            except Exception as error:  # the results are safe already, and worth more than the replay
                print(f"No replay {replay}: {error}", file=sys.stderr, flush=True)

    second, script = opponent(options.opponent, Path(OPPONENTS))
    game = battle.Game()
    played = failed = 0
    try:
        for map_name in options.maps:
            begin(map_name)
            for number, place in enumerate(game.places(options.places)):
                if place.kind not in options.kinds:
                    continue
                for kind in options.fights:
                    fight = FIGHTS[kind]
                    ours, theirs = (sorted(side) for side in fight.upgrades)
                    upgrades = {"ours_upgrades": ours, "theirs_upgrades": theirs} if ours or theirs else {}
                    for repeat in range(options.repeat):
                        seed = options.seed + 1000 * repeat + number
                        for side in (1, 2):
                            if replay and game.frame > (LONGEST_OF_TWO if second else LONGEST):
                                save_replay()
                                begin(map_name)
                            value, trade = game.types.army_value, functools.partial(trade_value, game.types.value)
                            record = {
                                "test": "army-fights", "commit": options.commit, "policy": options.policy,
                                "opponent": options.opponent + HIDDEN * options.hidden_map,
                                "enemy_race": fight.enemy_race, "map": map_name,
                                "place": place.name, "round": None,
                                "game": f"{options.name}/{map_name}/{place.name}/{kind}/{seed}", "side": side,
                                "defends": None, "ours": fight.ours, "theirs": fight.theirs,
                                "ours_value": value(fight.ours), "theirs_value": value(fight.theirs), "seed": seed,
                                "held_out": fight.held_out or map_name in HELD_OUT_MAPS, "fight": kind,
                                "set": PROGRESS_SET if options.progress else options.set or (
                                    set_of(kind, place.kind) if standard and repeat == 0 else None),
                                "replay": replay, **extra, **upgrades,
                            }
                            played += 1
                            try:
                                game.stage(fight.ours, fight.theirs, place, side, seed, fight.enemy_race, fight.upgrades)
                                start = game.frame
                                result = game.fight(policy, enemy)
                            except Exception as error:
                                if not second:
                                    raise
                                # A bot that crashes or stalls has not lost: nobody has. Go on with a new game
                                failed += 1
                                say(record | dict.fromkeys(RESULT) | {"problem": f"{type(error).__name__}: {error}"})
                                if failed > max(2, played / 20):
                                    raise RuntimeError(f"{failed} of {played} fights had a problem") from error
                                save_replay()
                                game.close()
                                game, second = battle.Game(), opponent(options.opponent, Path(OPPONENTS))[0]
                                begin(map_name)
                                continue
                            # Abilities that a model could not use, as it was never taught them: offers.py
                            kept = {key: sorted(names) for key, player in (
                                ("withheld", policy), ("theirs_withheld", getattr(second, "policy", None)),
                            ) if (names := getattr(player, "withheld", None))}
                            say(record | kept | {
                                "ours_value_left": value(result["ours_left"]),
                                "theirs_value_left": value(result["theirs_left"]),
                                "destroyed": trade(fight.theirs) - trade(result["theirs_left"]),
                                "lost": trade(fight.ours) - trade(result["ours_left"]),
                                "problem": None, "start_frame": start, "end_frame": game.frame, **result,
                            })
            save_replay()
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


def nobody_hurt(record: dict) -> bool:
    """The armies never fought: the time was up, and all live. Such a fight tells nothing about how well we fight."""
    return record["end"] == "time" and record["ours_left"] == record["ours"] and record["theirs_left"] == record["theirs"]


def summary(records: list[dict]) -> str:
    """All fights together, and apart from them those in which nobody was hurt."""
    def line(title, some):
        if not some:
            return f"{title}: none"
        wins = sum(r["won"] for r in some)
        low, high = likely(wins, len(some))
        trade = sum(100 * (r["destroyed"] - r["lost"]) / r["ours_value"] for r in some) / len(some)
        return f"{title}: {wins} of {len(some)} won, {wins / len(some):.0%} ({low:.0%} to {high:.0%}), trade {trade:+.0f} for each 100 of our army"

    fought = [r for r in records if not nobody_hurt(r)]
    return "\n".join([line("All", records), line("Fights in which somebody was hurt", fought),
                      f"Time was up and nobody was hurt: {len(records) - len(fought)}"])


def name_of(model: Path) -> str:
    """How results name a model: its run's folder inside runs/, then the file unless it is the final model."""
    parts = model.with_suffix("").parts
    parts = parts[len(parts) - parts[::-1].index("runs") :] if "runs" in parts else parts[-2:]
    if parts[-1] == "model":
        parts = parts[:-1]
    if "snapshots" in parts:  # these tell their age in `decisions`
        parts = parts[: parts.index("snapshots")]
    return "/".join(parts)


def new_file(folder: Path, name: str) -> Path:
    """An empty file for the results, with the time in its name. Two tests that start in the same second get two files."""
    folder.mkdir(parents=True, exist_ok=True)
    while True:
        file = folder / f"{datetime.now():%Y%m%d-%H%M%S}-{name}.jsonl"
        try:
            file.touch(exist_ok=False)
            return file
        except FileExistsError:
            time.sleep(0.1)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--policy", default="attack-move", help="commands our army: " + ", ".join(SCRIPTS + RULES) +
                        ", or the zip of a model in runs/")
    parser.add_argument("--opponent", default="attack-move", help=f"commands the enemies: {', '.join(SCRIPTS)}, model-NAME for "
                        "runs/army/NAME, or bot-NAME for a downloaded bot in runs/ladder/opponents. attack-move-stim is for fights "
                        "in which they have Stimpack")
    parser.add_argument("--opponents", type=Path, help="another folder to look for NAME in")
    parser.add_argument("--maps", nargs="+", choices=MAPS, default=MAPS)
    parser.add_argument("--fights", nargs="+", choices=FIGHTS, default=list(PLAIN), metavar="FIGHT",
                        help="by default all without upgrades")
    parser.add_argument("--places", type=int, default=PLACES, help="places on each map of each kind")
    parser.add_argument("--kinds", nargs="+", choices=KINDS, default=KINDS, help="of places. In a base, one army has "
                        "buildings around it: ours on side 1, the enemy's on side 2")
    parser.add_argument("--repeat", type=int, help="once by default: how often to play each fight at each place and side")
    parser.add_argument("--seed", type=int, help="of where the units start, 0 by default")
    parser.add_argument("--replays", action=argparse.BooleanOptionalAction, default=True,
                        help="save a replay for each map, next to the results. One copy of each map is kept in "
                        "runs/replays/maps")
    parser.add_argument("--progress", action="store_true", help="play the few fights that every model plays from the "
                        "same starts, to see one next to another")
    parser.add_argument("--out", type=Path, default=ROOT / OUT, help="folder for the results")
    parser.add_argument("--map-folder", type=Path, default=ROOT / "maps")
    parser.add_argument("--image", default="microdrl", help="Docker image to play in")
    parser.add_argument("--container", default="microdrl-army-test", help="its name, to play two tests at the same time")
    parser.add_argument("--set", choices=SETS, help="play exactly this set of fights and places, on all maps. "
                        f"Only {SHARPY_SET} may be played in parts, with --maps")
    parser.add_argument("--decisions", type=int, help="how long the model was trained, for a snapshot of a training")
    parser.add_argument("--fog", action="store_true", help="hide from a model the enemies that its units could not see "
                        "in a real game. Its results get a name of their own")
    parser.add_argument("--draw", action="store_true", help="a model draws its actions by their probability, as in "
                        "training, instead of the most likely one. Its results get a name of their own")
    parser.add_argument("--advance", action="store_true", help="units of a model or rule attack-move to the place of their "
                        "mission, if it is to attack or raid, while no enemy is known. Its results get a name of their own")
    parser.add_argument("--hidden-map", action="store_true", help="both sides get only what their units see, as on real maps. "
                        "Only against model-NAME and bot-NAME, and always for the set sharpy-v1 against a bot. Our scripts are "
                        "still told where all enemies are. The opponent gets a name of its own in the results")
    for hidden in ("--name", "--commit", "--model"):  # set for the container
        parser.add_argument(hidden, help=argparse.SUPPRESS)
    options = parser.parse_args()
    if options.name:
        play(options)
        return

    if (options.set or options.progress) and (options.seed, options.repeat) != (None, None):
        parser.error("--set and --progress have starts of their own, so they take no --seed and no --repeat. For other starts name "
                     "the same --fights, --kinds and --maps instead")
    options.seed, options.repeat = options.seed or 0, 1 if options.repeat is None else options.repeat
    if options.progress:
        options.fights, options.kinds, options.maps = list(PROGRESS), KINDS[:1], [PROGRESS_MAP]
        options.places, options.repeat, options.seed = 1, 1, PROGRESS_SEED
    if options.set:
        options.fights, options.kinds = SETS[options.set]
        options.repeat, options.seed = 1, 0
        options.maps = options.maps if options.set == SHARPY_SET else MAPS  # long, so it may be played map by map
        options.places = SHARPY_PLACES if options.set == SHARPY_SET else PLACES
    opponent = opponent_file(options.opponent, options.opponents)
    if opponent and not opponent.is_file():
        parser.error(f"no file {opponent}")
    if not opponent and options.opponent not in SCRIPTS:
        parser.error(f"unknown opponent {options.opponent}")
    options.hidden_map |= options.set == SHARPY_SET and options.opponent.startswith("bot-")
    if options.hidden_map and not opponent:
        parser.error("--hidden-map is only against model-NAME and bot-NAME")
    if options.hidden_map and options.policy not in SCRIPTS and not options.fog:
        parser.error("With --hidden-map, a model or rule needs --fog: without it, it is told where all enemies are")
    model = Path(options.policy).resolve() if options.policy.endswith(".zip") else None
    if model:
        if not model.is_file():
            parser.error(f"no file {model}")
        options.policy = name_of(model) + "+fog" * options.fog + "+drawn" * options.draw
    elif options.policy not in SCRIPTS + RULES:
        parser.error(f"unknown policy {options.policy}")
    elif options.fog and options.policy in SCRIPTS:
        parser.error(f"--fog is only for models and {', '.join(RULES)}: the others always know where every enemy is")
    elif options.draw:
        parser.error("--draw is only for models")
    elif options.advance and options.policy in SCRIPTS:
        parser.error("--advance is only for models and rules")
    else:
        options.policy += "+fog" * options.fog
    options.policy += "+advance" * options.advance
    commit = git("rev-parse", "--short", "HEAD") + "+" * bool(git("status", "--porcelain"))
    file = new_file(options.out, f"{options.policy.replace('/', '-')}-{options.opponent}{HIDDEN * options.hidden_map}")
    name = file.stem
    command = ["docker", "run", "--rm", "--init", "--name", options.container, "--network", "none"]
    # A second player has a StarCraft II of its own
    command += ["--memory", "3500m" if opponent else "3g", "--security-opt", "no-new-privileges"]
    folders = [(options.map_folder, "/maps:ro"), (options.out, RESULTS)]
    if options.opponent.startswith("bot-"):  # it may see nothing of the project: only our code, where it cannot look
        folders += [(file, f"{OURS}/{file.name}:ro") for file in sorted(ROOT.glob("*.py"))]
        command += ["-w", OURS]
    else:
        folders.append((ROOT, "/app:ro"))
    if options.replays:
        kept = kept_maps(options.out)
        kept.mkdir(parents=True, exist_ok=True)
        folders.append((kept, REPLAY_MAPS))
    folders += [(model, f"{MODEL}:ro")] if model else []
    folders += [(opponent, f"{OPPONENTS}/{opponent.parent.name}/{opponent.name}:ro")] if opponent else []
    for folder, target in folders:
        command += ["-v", f"{folder.resolve()}:{target}"]
    command += [options.image, "python", "-B", "army_test.py", "--name", name, "--commit", commit]
    for option in ("policy", "opponent", "places", "repeat", "seed"):
        command += [f"--{option}", str(getattr(options, option))]
    command += ["--maps", *options.maps, "--kinds", *options.kinds, "--fights", *options.fights]
    command += ["--replays" if options.replays else "--no-replays"] + ["--model", MODEL] * bool(model)
    command += ["--fog"] * options.fog + ["--draw"] * options.draw + ["--progress"] * options.progress
    command += ["--advance"] * options.advance + ["--hidden-map"] * options.hidden_map
    command += ["--decisions", str(options.decisions)] if options.decisions is not None else []
    command += ["--set", options.set] if options.set == SHARPY_SET else []

    records = []
    with subprocess.Popen(command, stdout=subprocess.PIPE, text=True, encoding="utf8") as container:
        for line in container.stdout:
            records.append(json.loads(line))
            with open(file, "a", encoding="utf8", newline="\n") as results:
                results.write(line)
            if len(records) % 100 == 0:
                print(f"{len(records)} fights, now on {records[-1]['map']}", file=sys.stderr, flush=True)
    trusted = [r for r in records if not r["problem"]]
    if trusted:
        print(table(trusted) + "\n" + summary(trusted))
    for text, count in Counter(r["problem"] for r in records if r["problem"]).items():
        print(f"{count} left out: {text}")
    if records:
        print(f"\nSaved to {file}")
    else:
        file.unlink()
    if container.returncode:
        sys.exit(f"The test stopped early, after {len(records)} fights")


if __name__ == "__main__":
    main()
