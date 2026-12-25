"""Collect the numbers of the project's dashboard from the records that every test writes.

    python dashboard/collect.py [FOLDER]     by default runs/dashboard

Tests write one line of JSON per fight or round to runs/tests/<test>/<name>.jsonl. KEYS says what is in it. This only
reads them, so it can be used while a test goes on, and needs nothing but Python. It writes one JSON file per dataset,
each with its rows and how they were made.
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
    "held_out": "whether this map or army is kept out of training",
    "problem": "null, or why the result cannot be trusted",
}  # army-fights adds "fight", a readable name for the pair of armies, and where to find the replay
REFERENCE = "attack-move"  # the policy that every other one is compared with
TICKET_STATES = {"resolved": "Done", "claimed": "In progress", "open": "Not started", "wontfix": "Dropped"}


def read_records(folder: Path) -> tuple[list[dict], list[dict]]:
    """The records that can be trusted, and one row for each that cannot."""
    records, problems = [], []
    for path in sorted(folder.glob("*/*.jsonl")):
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
                records.append(record)
    return _without_repeats(records), problems


def army(units: dict) -> str:
    return " + ".join(f"{count} {unit}" for unit, count in sorted(units.items(), key=lambda u: (-u[1], u[0])))


def ground(record: dict) -> str | None:
    """Whether one of the armies stood in its base. None in the micro arena."""
    return record["place"] and ("base" if record["place"].endswith(" base") else "no base")


def setting(record: dict) -> tuple:
    """What was played, whoever played it. Policies are only compared on the same settings."""
    # In the micro arena, defending or attacking decides where we start, not the player number
    side = record["defends"] if record["test"] == "micro-arena" else record["side"]
    return (*(record[key] for key in ("test", "opponent", "enemy_race", "map", "place", "round")), side,
            army(record["ours"]), army(record["theirs"]))


def _without_repeats(records: list[dict]) -> list[dict]:
    """The same policy, setting and seed give the same fight again, which is no new evidence. Keeps the latest."""
    kept = {}
    for n, record in enumerate(sorted(records, key=lambda r: r["at"])):
        same = record["policy"], setting(record), record["side"], record["seed"]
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


def results(records: list[dict]) -> list[dict]:
    """How often each policy won against each opponent, next to the reference on the settings that both played.

    Once for all fights together, once for each race of the enemy, and once for each kind of ground.

    "conclusive" is about this one policy. That a way of training is better also takes 3 trainings of each.
    """
    groups = defaultdict(list)
    for record in records:
        parts = [("All", "All"), (record["enemy_race"], "All")]
        if ground(record):
            parts.append(("All", ground(record)))
        for part in parts:
            groups[record["test"], record["opponent"], *part, record["held_out"], record["policy"]].append(record)
    rows = []
    for (test, opponent, race, where, held_out, policy), played in sorted(groups.items()):
        rate, low, high = win_rate(played)
        row = {
            "test": test, "policy": policy, "opponent": opponent, "enemy_race": race,
            "ground": where, "held_out": "yes" if held_out else "no", "played": len(played),
            "settings": len({setting(r) for r in played}), "win_rate": rate, "low": low,
            "high": high, "value_left": value_left(played), "time_up": sum(r["end"] == "time" for r in played),
            "last": max(r["at"] for r in played), "commits": ", ".join(sorted({r["commit"] for r in played})),
            "shared_settings": 0, "shared_win_rate": None, "reference_win_rate": None, "difference": None,
            "difference_low": None, "difference_high": None, "conclusive": None,
        }
        reference = groups.get((test, opponent, race, where, held_out, REFERENCE), [])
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
        groups[*(r[key] for key in keys), ground(r), army(r["ours"]), army(r["theirs"])].append(r)
    rows = []
    for (*values, where, ours, theirs), played in sorted(groups.items(), key=lambda g: [str(v).zfill(2) for v in g[0]]):
        rate, low, high = win_rate(played)
        held_out = {r["held_out"] for r in played}  # the same armies may meet on both kinds of maps
        rows.append({**dict(zip(keys, values)), "ground": where, "ours": ours,
                     "held_out": "partly" if len(held_out) == 2 else "yes" if True in held_out else "no",
                     "theirs": theirs, "mirrored": "yes" if ours == theirs else "no", "played": len(played),
                     "win_rate": rate, "low": low, "high": high, "value_left": value_left(played),
                     "time_up": sum(r["end"] == "time" for r in played)})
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
    parser.add_argument("--tests", type=Path, default=ROOT / "runs/tests", help="folder with the records")
    options = parser.parse_args()
    options.out.mkdir(parents=True, exist_ok=True)
    records, problems = read_records(options.tests)
    code = Path(__file__).read_text(encoding="utf-8")
    for name, rows, source in (
        ("results", results(records), "runs/tests/"),
        ("matchups", matchups(records), "runs/tests/"),
        ("problems", problems, "runs/tests/"),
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
