"""Chooses which test fights to show, by a rule, so that nobody picks the best one. Needs no game."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
# What two policies share when they play the same fight. The armies too, as a fight can change and keep its name
SAME = ("map", "place", "fight", "ours", "theirs", "side", "seed", "opponent")


def read(path: Path) -> list[dict]:
    """The fights of a file that army_test.py wrote."""
    if not path.is_file():
        raise SystemExit(f"No results at {path}. Give the path from the project folder.")
    records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    records = [record for record in records if not record["problem"]]
    if not records:
        raise SystemExit(f"No fights in {path}")
    return records


def advantage(record: dict) -> float:
    """The share of our army that was left, minus the share of theirs: from -1 to 1."""
    return record["ours_value_left"] / record["ours_value"] - record["theirs_value_left"] / record["theirs_value"]


def choose(records: list[dict]) -> dict[str, tuple[dict, str]]:
    """The fight with the median result and the clearest loss, if any was lost, each with a text that says what it is."""
    ranked = sorted(records, key=lambda r: (advantage(r), *(str(r[key]) for key in SAME)))
    losses = [record for record in ranked if not record["won"]]
    chosen = {"median": (ranked[(len(ranked) - 1) // 2], f"Median result of {len(ranked)} fights")}
    if losses:
        chosen["clearest_loss"] = losses[0], f"Clearest of {len(losses)} losses in {len(ranked)} fights"
    return chosen


def same_fight(record: dict, others: list[dict]) -> dict:
    """The same fight, played by another policy."""
    for other in others:
        if all(other[key] == record[key] for key in SAME):
            return other
    raise SystemExit("The other results lack this fight: " + ", ".join(f"{key} {record[key]}" for key in SAME))


def kept_maps(path: Path) -> Path:
    """Where one copy of each changed map is kept, for the replays in the same runs/ as this one."""
    path = path.resolve()
    runs = next((folder for folder in (path, *path.parents) if folder.name == "runs"), ROOT / "runs")
    return runs / "replays/maps"


def replay_of(record: dict, results: Path) -> Path:
    if not record["replay"]:
        raise SystemExit(f"{results.name} has no replays. Run army_test.py without --no-replays.")
    return results.with_name(record["replay"])
