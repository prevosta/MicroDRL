"""Collect the numbers of the project's dashboard from the records that every test writes.

    python dashboard/collect.py [FOLDER]     by default runs/dashboard

Tests write one line of JSON per fight or round to runs/tests/<test>/<name>.jsonl. KEYS says what is in it. Trainings
write run.json, fights.jsonl and end.json to runs/army/<name>/: see read_runs. This only reads them, so it can be used
while a test or training goes on, and needs nothing but Python. It writes one JSON file per dataset, each with its rows
and how they were made.
"""
import argparse
import json
import math
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KEYS = {
    "test": "micro-arena or army-fights",
    "at": "when it ended, UTC, as 2026-12-25T15:04:05Z",
    "commit": "of the code that played, with + when it had uncommitted changes",
    "policy": "ours: attack-move, the name of a script, the run's folder inside runs/, or a packed bot",
    "opponent": "attack-move, the name of a script, or a bot",
    "enemy_race": "Terran, Protoss or Zerg",
    "map": "file name without extension",
    "place": "where on the map, in army-fights",
    "round": "1 to 10, in micro-arena",
    "game": "shared by the rounds of one game, or by the two fights with swapped sides",
    "side": "1 or 2: the start position, or the player number in micro-arena",
    "defends": "whether we get the point when time runs out, in micro-arena",
    "ours": "our army at the start, as {unit type: count}",
    "theirs": "the same for the enemy",
    "ours_left": "our army at the end",
    "theirs_left": "the same for the enemy",
    "ours_value": "minerals plus gas of our army at the start",
    "theirs_value": "the same for the enemy",
    "ours_value_left": "minerals plus gas of our units that live at the end",
    "theirs_value_left": "the same for the enemy",
    "won": "in micro-arena: we get the point. In army-fights: no enemy is left that can kill, and one of ours lives",
    "end": "kills or time",
    "frames": "how long it lasted",
    "seed": "null when the game's randomness was not fixed",
    "held_out": "whether this map or army was kept out of training then. See _same_held_out",
    "problem": "null, or why the result cannot be trusted",
}
# army-fights adds "fight", a name for the pair of armies, "set", the fixed set of fights it belongs to, and where to
# find the replay. A test of a model that is still in training adds "decisions": how many it had learned from. One that
# hid the enemies out of sight from the model adds "fog", and "+fog" to the name of the policy. A fight with upgrades adds
# "ours_upgrades" and "theirs_upgrades", lists of names. "destroyed" and "lost" are what losses() works out for records without them
REFERENCE = "attack-move"  # the policy that every other one is compared with
# The goal 1 test, version 1: these armies at 12 places without a base on each of six maps, from both sides. It never
# changes, so that its win rate can show progress. Another set of fights is another version
VERSION_1 = {
    ("10 Marine", "10 Marine"),
    ("20 Marine", "20 Marine"),
    ("10 Marine + 5 Marauder", "10 Marine + 5 Marauder"),
    ("14 Marine + 3 Marauder", "14 Marine + 3 Marauder"),
    ("16 Marine", "34 Zergling"),
    ("16 Marine", "14 Zergling + 5 Roach"),
    ("12 Marine + 4 Marauder", "16 Zergling + 7 Roach"),
    ("12 Marine + 4 Marauder", "18 Zergling + 7 Baneling"),
    ("16 Marine", "8 Zealot"),
    ("16 Marine", "5 Zealot + 3 Stalker"),
    ("12 Marine + 4 Marauder", "7 Zealot + 3 Stalker"),
    ("12 Marine + 4 Marauder", "7 Adept + 3 Stalker"),
}
VERSION_1_SETTINGS = len(VERSION_1) * 6 * 12 * 2
FIRST_TRAINING = {("10 Marine", enemy) for enemy in ("20 Zergling", "25 Zergling", "4 Zealot + 1 Stalker")}
SETS = {"v1": "version 1", "first-training": "first training", "base-v1": "at a base", "fresh-v1": "fresh fights",
        "hard-v1": "harder fights", None: "other"}
PROGRESS = "progress-"  # how the sets begin that every model plays from the same starts, with replays, as progress-v1
# What a worker counts when it dies, on both sides, instead of its price: it also mines. Only the trade uses it
WORKER, WORKER_PRICE, WORKERS = 100, 50, ("SCV", "Probe", "Drone")
FEWEST_GROUPS = 10  # of fights, for a range from how much the groups differ. From fewer it would be a guess
WINDOW = 200  # training fights in each win rate of a curve
POINTS = 100  # of a curve
AGAINST = " against "  # in a training's name of a fight, before the script of the enemy if it is not the usual one
SILENT = 600  # seconds without a new fight, after which a training no longer counts as running
TICKET_STATES = {"resolved": "Done", "claimed": "In progress", "open": "Not started", "wontfix": "Dropped"}


def read_records(*folders: Path) -> tuple[list[dict], list[dict]]:
    """The records that can be trusted, and one row for each that cannot. A replay gets its path from the project folder."""
    records, problems = [], []
    for path in (path for folder in folders for path in sorted(folder.glob("*/*.jsonl"))):
        *lines, unfinished = path.read_text(encoding="utf-8").split("\n")  # a test may be writing the last line now
        for number, line in enumerate(lines, 1):
            try:
                record = json.loads(line)
                problem = record["problem"]
                if missing := KEYS.keys() - record.keys():
                    problem = f"without {', '.join(sorted(missing))}"
            except (ValueError, KeyError, TypeError):
                record, problem = {}, "not a record"
            if problem:
                problems.append({"file": f"{path.parent.name}/{path.name}", "line": number, "problem": problem,
                                 "policy": record.get("policy"), "opponent": record.get("opponent")})
            else:
                if record.get("replay"):
                    replay = path.with_name(record["replay"]).resolve()
                    record["replay"] = (replay.relative_to(ROOT) if replay.is_relative_to(ROOT) else replay).as_posix()
                records.append(record)
    return _without_repeats(_same_held_out(records)), problems


def _same_held_out(records: list[dict]) -> list[dict]:
    """The records with one answer for each fight to what is kept out of training, so that all policies are split alike.

    What a record says was true when it was played. A fight that is taught later is no longer kept out for any policy,
    nor for those that never trained on it. A map or a pair of armies is open to training once any record says so.
    """
    def fight(record):
        return record["test"], army(record["ours"]), army(record["theirs"]), *upgrades(record)
    maps = {r["map"] for r in records if not r["held_out"]}
    fights = {fight(r) for r in records if not r["held_out"]}
    return [r | {"held_out": r["map"] not in maps or fight(r) not in fights} for r in records]


def army(units: dict) -> str:
    return " + ".join(f"{count} {unit}" for unit, count in sorted(units.items(), key=lambda u: (-u[1], u[0])))


def upgrades(record: dict) -> tuple[str, str]:
    """Ours and the enemy's. Most records are of fights without any, and do not mention them."""
    return tuple(", ".join(sorted(record.get(key, ()))) for key in ("ours_upgrades", "theirs_upgrades"))


def fight_set(record: dict) -> str:
    """The fixed set of fights that this one belongs to. Win rates over different sets cannot be compared.

    The fights of the first trainings are two sets: on the maps of the trainings, and on maps that no training sees.
    """
    name = _named_set(record)
    return name + ", new maps" if name == "first training" and record["held_out"] else name


def in_progress_set(record: dict) -> bool:
    return (record.get("set") or "").startswith(PROGRESS)


def _named_set(record: dict) -> str:
    if record["test"] == "micro-arena":
        return "micro arena"
    if in_progress_set(record):
        return record["set"]
    number, kind = record["place"].split()
    if any(upgrades(record)):
        return "with upgrades" if record["set"] else "other with upgrades"
    armies = army(record["ours"]), army(record["theirs"])
    if "set" in record:
        # Playing a fight again gives it no set. That keeps version 1 fixed, but here more fights only tell more
        repeated = record["set"] is None and armies in FIRST_TRAINING and kind != "base"
        return "first training" if repeated else SETS.get(record["set"], record["set"])
    # Records from before the key
    if kind == "base":
        return "at a base" if armies in VERSION_1 else "other"
    if armies in FIRST_TRAINING:
        return "first training"
    return "version 1" if armies in VERSION_1 and int(number) <= 12 else "other"


def setting(record: dict) -> tuple:
    """What was played, whoever played it. Policies are only compared on the same settings."""
    # In the micro arena, defending or attacking decides where we start, not the player number
    side = record["defends"] if record["test"] == "micro-arena" else record["side"]
    return (*(record[key] for key in ("test", "opponent", "enemy_race", "map", "place", "round")), side,
            army(record["ours"]), army(record["theirs"]), *upgrades(record))


def _without_repeats(records: list[dict]) -> list[dict]:
    """The same policy, setting and seed give the same fight again, which is no new evidence. Keeps the latest.

    The progress sets are counted apart, so there the same fight may be a second time.
    """
    kept = {}
    for n, record in enumerate(sorted(records, key=lambda r: r["at"])):
        progress_set = record["set"] if in_progress_set(record) else None
        same = record["policy"], record.get("decisions"), setting(record), record["side"], record["seed"], progress_set
        kept[n if record["seed"] is None else same] = record
    return list(kept.values())


def likely(share: float, n: float) -> tuple[float, float]:
    """The range that holds the true win rate with 95% confidence (Wilson). Also right for few fights, or none won."""
    z = 1.96
    middle, width = share + z * z / 2 / n, z * math.sqrt(share * (1 - share) / n + z * z / 4 / n / n)
    return max((middle - width) / (1 + z * z / n), 0.0), min((middle + width) / (1 + z * z / n), 1.0)


def win_rate(records: list[dict]) -> tuple[float, float, float]:
    """The win rate and its likely range. Every setting counts the same, however often it was played."""
    settings = defaultdict(list)
    for record in records:
        settings[setting(record)].append(record["won"])
    share = sum(sum(won) / len(won) for won in settings.values()) / len(settings)
    # Uneven settings tell less than as many fights spread evenly
    n = len(settings) ** 2 / sum(1 / len(won) for won in settings.values())
    return share, *likely(share, n)


def difference(a: tuple, b: tuple) -> tuple[float, float, float]:
    """How much higher win rate a is than b, and the likely range of that (Newcombe). Both as from win_rate."""
    gap = a[0] - b[0]
    return gap, gap - math.hypot(a[0] - a[1], b[2] - b[0]), gap + math.hypot(a[2] - a[0], b[0] - b[1])


def value_left(records: list[dict]) -> float:
    """The average share of our army's value left at the end, minus the enemy's: from -1 to 1."""
    return sum(
        r["ours_value_left"] / r["ours_value"] - r["theirs_value_left"] / r["theirs_value"] for r in records
    ) / len(records)


def losses(record: dict) -> tuple[float, float, float]:
    """What the enemy lost, what we lost, and what our army was worth, with a worker at WORKER."""
    def workers(units):
        return (WORKER - WORKER_PRICE) * sum(units.get(worker, 0) for worker in WORKERS)
    lost = {side: record[f"{side}_value"] - record[f"{side}_value_left"]
            + workers(record[side]) - workers(record[f"{side}_left"]) for side in ("ours", "theirs")}
    return (record.get("destroyed", lost["theirs"]), record.get("lost", lost["ours"]),
            record["ours_value"] + workers(record["ours"]))


def trade(record: dict) -> float:
    """Value destroyed minus value lost, for each 100 of our own army."""
    destroyed, lost, ours = losses(record)
    return 100 * (destroyed - lost) / ours


def average(records: list[dict], values: list[float]) -> tuple[float, float | None, float | None]:
    """The mean of one value for each record, and its likely range, or None where too few places were played for one.

    Fights at the same place from the same side go alike, so they are counted as one group and not as so many fights.
    """
    mean = sum(values) / len(values)
    groups = defaultdict(float)
    for record, value in zip(records, values, strict=True):
        groups[record["map"], record["place"], record["round"], record["side"]] += value - mean
    if len(groups) < FEWEST_GROUPS:
        return mean, None, None
    width = 1.96 * math.sqrt(sum(off ** 2 for off in groups.values()) * len(groups) / (len(groups) - 1)) / len(values)
    return mean, mean - width, mean + width


def results(records: list[dict]) -> list[dict]:
    """How often each policy won against each opponent, next to the reference on the settings that both played.

    For each set of fights: once for all races of the enemy together and once for each, and for each of these once with
    all maps and armies and once with only those open to training or kept out of it (held_out).

    "conclusive" is about this one policy. That a way of training is better also takes 3 trainings of each.
    """
    groups = defaultdict(list)
    for record in records:
        for race in ("All", record["enemy_race"]):
            for held_out in ("all", "yes" if record["held_out"] else "no"):
                key = record["test"], fight_set(record), record["opponent"], race, held_out, record["policy"]
                groups[key].append(record)
    rows = []
    for (test, fights, opponent, race, held_out, policy), played in sorted(groups.items()):
        rate, low, high = win_rate(played)
        settings = len({setting(r) for r in played})
        traded, trade_low, trade_high = average(played, [trade(r) for r in played])
        destroyed, lost, _ = (sum(values) / len(played) for values in zip(*map(losses, played)))
        whole = race == "All" and held_out == "all" and fights == "version 1"
        row = {
            "test": test, "fights": fights, "policy": policy, "opponent": opponent, "enemy_race": race,
            "held_out": held_out, "played": len(played), "settings": settings,
            "complete": ("yes" if settings == VERSION_1_SETTINGS else "no") if whole else None,
            "win_rate": rate, "low": low, "high": high, "value_left": value_left(played),
            "trade": traded, "trade_low": trade_low, "trade_high": trade_high, "destroyed": destroyed, "lost": lost,
            "time_up": sum(r["end"] == "time" for r in played),
            "last": max(r["at"] for r in played), "commits": ", ".join(sorted({r["commit"] for r in played})),
            "shared_settings": 0, "shared_win_rate": None, "reference_win_rate": None, "difference": None,
            "difference_low": None, "difference_high": None, "conclusive": None,
        }
        reference = groups.get((test, fights, opponent, race, held_out, REFERENCE), [])
        shared = {setting(r) for r in played} & {setting(r) for r in reference}
        if policy != REFERENCE and shared:
            ours, theirs = (win_rate([r for r in side if setting(r) in shared]) for side in (played, reference))
            gap, gap_low, gap_high = difference(ours, theirs)
            row |= {"shared_settings": len(shared), "shared_win_rate": ours[0], "reference_win_rate": theirs[0],
                    "difference": gap, "difference_low": gap_low, "difference_high": gap_high,
                    "conclusive": "no" if gap_low <= 0 <= gap_high else "yes"}
        rows.append(row)
    return rows


def matchups(records: list[dict]) -> list[dict]:
    """How often each policy won with each pair of armies: which fights and rounds to work on."""
    keys = ("test", "policy", "opponent", "enemy_race", "round")
    groups = defaultdict(list)
    for r in records:
        groups[*(r[key] for key in keys), fight_set(r), army(r["ours"]), army(r["theirs"]), *upgrades(r)].append(r)
    rows = []
    in_order = sorted(groups.items(), key=lambda group: [str(value).zfill(2) for value in group[0]])
    for (*values, fights, ours, theirs, ours_upgrades, theirs_upgrades), played in in_order:
        rate, low, high = win_rate(played)
        held_out = {r["held_out"] for r in played}  # the same armies may meet on both kinds of maps
        rows.append({**dict(zip(keys, values)), "fights": fights, "ours": ours,
                     "held_out": "partly" if len(held_out) == 2 else "yes" if True in held_out else "no",
                     "theirs": theirs, "ours_upgrades": ours_upgrades, "theirs_upgrades": theirs_upgrades,
                     "mirrored": "yes" if (ours, ours_upgrades) == (theirs, theirs_upgrades) else "no", "played": len(played),
                     "win_rate": rate, "low": low, "high": high, "value_left": value_left(played),
                     "trade": average(played, [trade(r) for r in played])[0],
                     "time_up": sum(r["end"] == "time" for r in played)})
    return rows


def progress(records: list[dict], runs: list[dict]) -> tuple[list[dict], list[dict]]:
    """One row for each policy on version 1 and on each progress set, and one for each of its fights on a progress set,
    with where to watch it.

    Both next to the model before: the nearest one that the policy's training goes back to and that played the set in
    the same way. Changes are only over the starts that both played.
    """
    starts = {run["run"]: run["start"] for run in runs}
    played = defaultdict(dict)
    for record in records:
        if not in_progress_set(record) and fight_set(record) != "version 1":
            continue
        # Without a seed there is no telling which fights are the same
        start = setting(record), record["seed"] if record["seed"] is not None else record["game"]
        played[fight_set(record), record["opponent"], record["policy"]][start] = record

    def before(fights, opponent, policy):
        path, *how = policy.split("+")
        seen = {path}
        while (path := starts.get(path.removesuffix("/best"))) and path not in seen:
            seen.add(path)
            if (fights, opponent, name := "+".join([path, *how])) in played:
                return name

    rows, each = [], []
    for (fights, opponent, policy), ours in sorted(played.items()):
        previous = before(fights, opponent, policy)
        theirs = played.get((fights, opponent, previous), {})
        shared = [start for start in ours if start in theirs]
        everything = list(ours.values())
        most = VERSION_1_SETTINGS if fights == "version 1" else max(
            len(other) for (*same, _), other in played.items() if same == [fights, opponent])
        row = {"set": fights, "policy": policy, "opponent": opponent, "previous": previous, "played": len(ours),
               "complete": "yes" if len({setting for setting, _ in ours}) == most else "no", "shared": len(shared),
               "time_up": sum(r["end"] == "time" for r in everything), "last": max(r["at"] for r in everything)}
        for name, value in (("win_rate", lambda r: float(r["won"])), ("trade", trade)):
            mean, low, high = average(everything, [value(r) for r in everything])
            change = average([ours[start] for start in shared], [value(ours[s]) - value(theirs[s]) for s in shared]
                             ) if shared else (None, None, None)
            row |= {name: mean, f"{name}_low": low, f"{name}_high": high}
            row |= dict(zip((f"{name}_change", f"{name}_change_low", f"{name}_change_high"), change))
        rows.append(row)
        for start, r in ours.items() if fights != "version 1" else ():
            old = theirs.get(start)
            destroyed, lost, _ = losses(r)
            each.append({
                "set": fights, "policy": policy, "opponent": opponent, "fight": r.get("fight"),
                "ours": army(r["ours"]), "theirs": army(r["theirs"]), "ours_upgrades": upgrades(r)[0],
                "theirs_upgrades": upgrades(r)[1], "map": r["map"], "place": r["place"], "side": r["side"],
                "seed": r["seed"], "won": r["won"], "end": r["end"], "destroyed": destroyed, "lost": lost,
                "trade": trade(r), "previous": previous if old else None, "previous_won": old and old["won"],
                "change": trade(r) - trade(old) if old else None, "replay": r.get("replay"),
                "start_frame": r.get("start_frame"), "end_frame": r.get("end_frame"),
                "previous_replay": old and old.get("replay"), "previous_start_frame": old and old.get("start_frame")})
    return rows, each


def read_runs(folder: Path, now: datetime) -> tuple[list[dict], list[dict], list[dict]]:
    """Every training, its win rate over the latest fights as it learned, and what its units chose to do.

    folder/<name>/run.json says what is trained and is there from the start, fights.jsonl gets a line for each fight
    that ended, and end.json says why the training ended. Without end.json it goes on, unless it has fallen silent.
    A run "repeats" the earliest one that started from the same model with the same fights and settings: only its seed
    and its length may differ. Lessons alone, with no decisions planned, are never called a repeat, as run.json does not
    say how many there were.
    """
    runs, curves, picks = [], [], []
    recipes = {}  # how each training went about it, and the first run that did so
    for path in sorted(folder.glob("*/run.json")):
        run = json.loads(path.read_text(encoding="utf-8"))
        file, end = path.with_name("fights.jsonl"), path.with_name("end.json")
        *lines, unfinished = file.read_text(encoding="utf-8").split("\n") if file.exists() else [""]
        fights = [json.loads(line) for line in lines]
        latest = fights[-1] if fights else {"at": run["at"], "decisions": 0}
        silent = (now - datetime.fromisoformat(latest["at"])).total_seconds()
        if end.exists():
            state = json.loads(end.read_text(encoding="utf-8"))["reason"]
        else:
            state = "running" if silent < SILENT else "stopped without a reason"
        runs.append({"run": run["run"], "variant": run["variant"], "state": state, "started": run["at"],
                     "last": latest["at"], "decisions": latest["decisions"], "planned": run["decisions_planned"],
                     "fights": len(fights), "trained_on": ", ".join(run["fights"]), "maps": run["maps"],
                     "opponent": run["opponent"], "fog": run.get("fog", False),
                     "start": _policy_of(run["from"]), "copy": run.get("copy"),
                     "seed": run["seed"], "commit": run["commit"], "from": run["from"],
                     "settings": json.dumps(run["settings"])})
        recipes[run["run"]] = _recipe(run)
        for name in run["fights"]:
            played = [f for f in fights if f["fight"] == name]
            for end_at in _spread(min(WINDOW, len(played)), len(played)):
                window = played[max(end_at - WINDOW, 0):end_at]
                curves.append({"run": run["run"], "fight": name, "decisions": window[-1]["decisions"],
                               "win_rate": sum(f["won"] for f in window) / len(window), "over": len(window),
                               "value_left": value_left(window)})
        for part, some in (("first", fights[:WINDOW]), ("latest", fights[-WINDOW:])):
            counts = sum((Counter(f["picked"]) for f in some), Counter())
            picks += [{"run": run["run"], "part": part, "action": action, "share": count / counts.total()}
                      for action, count in counts.most_common()]
    for run in runs:
        if not run["planned"]:
            run["repeats"] = None
            continue
        first = min((r for r in runs if r["planned"] and recipes[r["run"]] == recipes[run["run"]]), key=lambda r: r["started"])
        run["repeats"] = first["run"] if first is not run else None
    return runs, curves, picks


def _recipe(run: dict) -> dict:
    """What a training was given, except its seed and length. Leaves out options that are off, as old runs lack them."""
    given = {key: run.get(key) for key in ("fights", "maps", "opponent", "fog", "own_part", "copy")}
    given |= {"start": _policy_of(run["from"]) or run["from"], **run["settings"]}
    return {key: value for key, value in given.items() if value not in (None, False)}


def _policy_of(model: str | None) -> str | None:
    """How tests call a model file: .../runs/army/copy/model.zip is army/copy. Snapshots have no name of their own."""
    *_, kind, run, file = ("", "", *(model or "").split("/"))
    return {"model.zip": f"{kind}/{run}", "best.zip": f"{kind}/{run}/best"}.get(file)


def _spread(first: int, last: int) -> list[int]:
    """At most POINTS + 1 whole numbers from first to last, evenly apart."""
    return sorted({first + (last - first) * n // POINTS for n in range(POINTS + 1)}) if last else []


def snapshots(records: list[dict], runs: list[dict]) -> list[dict]:
    """Tests of models still in training, and what the scripts and the model that the training started from reached in
    exactly those fights (decisions: null).

    A policy is its run, followed by how it was tested: army/first+fog is a test of the run army/first.
    Before a run's first test, these are shown on all fights it may be tested on. Fights are named as in the training,
    which can have the same one against several scripts: "A" and "A against focus-fire".
    """
    usual = {run["run"]: run["opponent"] for run in runs}

    def in_training(run, fight, opponent):
        return fight if opponent == usual.get(run, opponent) else fight + AGAINST + opponent

    finished = [r for r in records if "decisions" not in r]
    groups, others = defaultdict(list), defaultdict(list)
    for record in records:
        if "decisions" in record:
            groups[record["policy"], record["fight"], record["opponent"], record["decisions"]].append(record)
    for record in finished:
        others[setting(record)].append(record)
    starts = {run["run"]: run["start"] + "+fog" * run["fog"] for run in runs if run["start"]}
    rows, tested = [], defaultdict(set)
    for (policy, fight, opponent, decisions), played in sorted(groups.items()):
        run = policy.split("+")[0]
        tested[run, fight, opponent] |= {setting(r) for r in played}
        rate, low, high = win_rate(played)
        rows.append({"run": run, "fight": in_training(run, fight, opponent), "opponent": opponent, "policy": policy,
                     "decisions": decisions, "played": len(played), "win_rate": rate, "low": low, "high": high})
    for run in runs:
        for name in run["trained_on"].split(", "):
            fight, _, opponent = name.partition(AGAINST)
            opponent = opponent or run["opponent"]
            if not tested[run["run"], fight, opponent]:
                tested[run["run"], fight, opponent] = {
                    setting(r) for r in finished if r.get("fight") == fight and r["opponent"] == opponent
                    and r["map"] in run["maps"] and not r["place"].endswith(" base")}
    for (run, fight, opponent), settings in tested.items():
        policies = defaultdict(list)
        for record in (r for s in settings for r in others[s]):
            if "/" not in record["policy"] or record["policy"] == starts.get(run):  # models have a "/"
                policies[record["policy"]].append(record)
        for policy, played in sorted(policies.items()):
            if {setting(r) for r in played} == settings:
                rate, low, high = win_rate(played)
                rows.append({"run": run, "fight": in_training(run, fight, opponent), "opponent": opponent,
                             "policy": policy, "decisions": None, "played": len(played),
                             "win_rate": rate, "low": low, "high": high})
    return rows


def read_tickets(folder: Path) -> list[dict]:
    rows = []
    for path in sorted([*folder.glob("*/spec.md"), *folder.glob("*/issues/*.md")]):
        text = path.read_text(encoding="utf-8")
        status = re.search(r"^Status: ([\w-]+)", text, re.M)
        state = status[1] if status else "unknown"
        rows.append({"effort": path.relative_to(folder).parts[0].replace("-", " ").capitalize(),
                     "number": None if path.name == "spec.md" else int(path.name[:2]),
                     "title": text.splitlines()[0].lstrip("# "),
                     "status": TICKET_STATES.get(state, state.replace("-", " ").capitalize())})
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out", nargs="?", type=Path, default=ROOT / "runs/dashboard", help="folder for the datasets")
    parser.add_argument("--tests", type=Path, nargs="+", default=[ROOT / "runs/tests"], help="folders with the records")
    parser.add_argument("--trainings", type=Path, default=ROOT / "runs/army", help="folder with the trainings")
    options = parser.parse_args()
    options.out.mkdir(parents=True, exist_ok=True)
    records, problems = read_records(*options.tests)
    runs, curves, picks = read_runs(options.trainings, datetime.now(timezone.utc))
    # Not those of models still in training
    by_model, by_fight = progress([r for r in records if "decisions" not in r], runs)
    # The progress set repeats fights of the other sets, which would count twice
    records = [r for r in records if not in_progress_set(r)]
    finished = [r for r in records if "decisions" not in r]
    code = Path(__file__).read_text(encoding="utf-8")
    for name, rows, source in (
        ("results", results(finished), "runs/tests/"),
        ("matchups", matchups(finished), "runs/tests/"),
        ("progress", by_model, "runs/tests/"),
        ("progress_fights", by_fight, "runs/tests/"),
        ("problems", problems, "runs/tests/"),
        ("runs", runs, "runs/army/"),
        ("curves", curves, "runs/army/"),
        ("picks", picks, "runs/army/"),
        ("snapshots", snapshots(records, runs), "runs/tests/"),
        ("tickets", read_tickets(ROOT / ".scratch"), ".scratch/"),
    ):
        meta = [{"label": "collect.py", "value": code, "type": "code", "lang": "python"},
                {"label": "Read from", "value": source}]
        (options.out / f"{name}.json").write_text(json.dumps({"rows": rows, "meta": meta}), encoding="utf-8")
        print(f"{name}: {len(rows)} rows")
    for problem, count in Counter(p["problem"] for p in problems).most_common():
        print(f"Left out {count}: {problem}")
    print(f"Collected at {datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ}")


if __name__ == "__main__":
    main()
