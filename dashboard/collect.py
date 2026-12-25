"""Collect how the project is doing, for the dashboard: runs, test fights, raids, curriculum levels and tickets.

Only reads what the runs leave behind, so it is safe while they go on. Needs nothing but Python. Writes one JSON file
per dataset, each with its rows and how they were made.

python dashboard/collect.py [FOLDER]     by default runs/dashboard
"""
import hashlib
import importlib
import json
import re
import sys
import time
import zipfile
from datetime import datetime, timezone
from functools import cache
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT / "runs"
SEEDS = 3
INPUT_GROUPS = {"walls": "Walls", "own": "Own state", "type": "Enemy type", "memory": "Memory", "grenade": "Grenades",
                "health": "Health and shield"}
ACTION_GROUPS = {"targets": "Targets", "throws": "Throws", "targets-throws": "Targets and throws"}
FIGHT_KINDS = {"zealot": "1 Zealot", "zerglings": "3 to 7 Zerglings", "zealot+zerglings": "1 Zealot + 2 or 3 Zerglings",
               "marine": "1 Marine", "marine+zergling": "1 Marine + 1 Zergling", "reaper": "1 enemy Reaper",
               "marine+banelings": "1 Marine + 2 Banelings"}
# Newest first. Runs that were tested on the first one have the enemy Reaper among their benchmark fights
HELD_OUT = ("marine+banelings", "reaper")
COMPARISONS = ("ablation", "actions")  # folders with runs that are read by name, see compare()
BENCHMARK = "5 benchmark fights"
SILENT = 600  # seconds without a new log line after which an unfinished run counts as stopped
CURVE_POINT = 10_000  # decisions between two points of a learning curve
TICKET_STATES = {"resolved": "Done", "claimed": "In progress", "open": "Not started"}


def load_curriculum():
    """The project's curriculum.py, with stand-ins for the game libraries it imports."""
    class Units:
        def __getattr__(self, name):
            return type("Unit", (), {"name": name})()

    fake = MagicMock(UnitTypeId=Units(), BaseCallback=object)
    for package in ("numpy", "sc2.ids.unit_typeid", "stable_baselines3.common.callbacks"):
        parts = package.split(".")
        for n in range(1, len(parts) + 1):
            sys.modules[".".join(parts[:n])] = fake
    sys.modules["micro"] = MagicMock(GAME_STEP=4)  # only for raids.py, which the levels come from
    sys.path.insert(0, str(ROOT))
    import curriculum
    return curriculum


project_curriculum = load_curriculum()


@cache
def curriculum_in(code: Path):
    """The curriculum.py of a frozen copy of the project."""
    for name in ("curriculum", "raids"):
        sys.modules.pop(name, None)
    sys.path.insert(0, str(code))
    try:
        return importlib.import_module("curriculum")
    finally:
        sys.path.remove(str(code))


def curriculum_of(folder: Path):
    """The curriculum a run was trained with, which can differ from the project's."""
    for code in (folder / "code", folder.parent / "code"):
        if (code / "curriculum.py").exists():
            return curriculum_in(code)
    return project_curriculum


def all_tracks(curriculum) -> dict:
    return curriculum.TRACKS | getattr(curriculum, "RAID_TRACKS", {})


def pretty(level: str) -> str:
    """A level's name for people: "zealot+2 zergling" becomes "1 Zealot + 2 Zerglings"."""
    if level.startswith("raid "):
        defenders = level.split(":")[1]
        return "No defenders" if defenders == "workers" else defenders
    if ":" in level:
        return "+ " + level.split(":")[1]
    units = []
    for part in level.removeprefix("fast ").split("+"):
        count, unit = part.split() if " " in part else ("1", part)
        units.append(f"{count} {unit.capitalize()}{'s' if int(count) > 1 else ''}")
    return ("Fast: " if level.startswith("fast ") else "") + " + ".join(units)


def scores(folder: Path, *names: str) -> dict | None:
    """The model's test results by fight kind, from the first of these files that exists."""
    path = next((folder / n for n in names if (folder / n).exists()), None)
    return json.loads(path.read_text()).get("model") if path else None


def input_count(folder: Path) -> int | None:
    for path in [folder / "model.zip", *sorted(folder.glob("checkpoints/*.zip"))]:
        try:
            with zipfile.ZipFile(path) as saved:
                return json.loads(saved.read("data"))["observation_space"]["_shape"][0]
        except (FileNotFoundError, zipfile.BadZipFile):  # not saved yet, or being written
            continue
    return None


class Collection:
    def __init__(self):
        self.models, self.fights, self.curves, self.reached, self.level_tests = [], [], [], [], []
        self.raid_tests, self.tracks = [], all_tracks(project_curriculum)

    def add(self, folder: Path, label: str, everything: bool, trained_against: str | None = None) -> dict:
        """Add a run. everything: whether its model has all inputs and actions."""
        run = folder.relative_to(RUNS).as_posix().removeprefix("ablation/")
        logs = sorted(folder.glob("log*.txt"), key=lambda log: log.stat().st_mtime)
        texts = [log.read_text(encoding="utf-8", errors="replace") for log in logs]
        text = "\n".join(texts)
        inputs = input_count(folder)
        if (folder / "curriculum.json").exists():
            levels = json.loads((folder / "curriculum.json").read_text())
            trained_against = "Curriculum with raids" if any(t.startswith("raid ") for t in levels) else "Curriculum"
        elif not trained_against and not inputs:  # just started
            trained_against = "Not known yet"
        elif not trained_against:  # the models with few inputs are from before the benchmark fights
            trained_against = "1 Zealot" if inputs < 100 else BENCHMARK

        points = [(int(decision), float(rate)) for rate, decision in
                  re.findall(r"success_rate +\| +([\d.e+-]+).*?total_timesteps +\| +(\d+)", text, re.S)]
        kept = None
        for n, (decision, rate) in enumerate(points):
            if decision // CURVE_POINT != kept or n == len(points) - 1:
                kept = decision // CURVE_POINT
                self.curves.append({"run": run, "decision": decision, "win_rate": rate})

        tested = scores(folder, "eval.json", "eval-usual.json")
        if tested or re.search(r"^Saved ", texts[-1], re.M):
            status = "Done"
        else:
            status = "Running" if time.time() - logs[-1].stat().st_mtime < SILENT else "Stopped"
        row = {"run": run, "label": label, "trained_against": trained_against, "inputs": inputs,
               "decisions": points[-1][0] if points else 0, "status": status, "win_rate": None, "held_out_rate": None,
               "held_out_fight": None, "benchmark_fights": None, "tests": "Not tested yet",
               "everything": "Yes" if everything else "No",
               "curriculum": "Yes" if trained_against.startswith("Curriculum") else "No"}
        self.models.append(row)
        if tested:
            self._add_tests(row, tested)
        elif replayed := re.findall(r"won_(\d+)_of_(\d+)", text):  # the test fights saved as replays during training
            won, played = map(int, replayed[-1])
            kind = "1 Zealot" if trained_against == "1 Zealot" else "Benchmark fights, mixed"
            row |= {"win_rate": won / played, "tests": f"Latest {played} test fights"}
            self._add_fight(run, kind, False, won / played, None, played)
        if row["curriculum"] == "Yes":
            self._add_levels(run, folder, text)
        for kind, s in (scores(folder, "eval-raids.json") or {}).items():
            self.raid_tests.append({"run": run, "raid": kind.removeprefix("raid ").capitalize(),
                                    **{key: round(value, 4) for key, value in s.items() if key != "reward"}})
        return row

    def _add_fight(self, run, kind, held_out, win_rate, health, count):
        self.fights.append({"run": run, "fight": kind, "held_out": "yes" if held_out else "no", "win_rate": win_rate,
                            "health_left": health, "fights": count})

    def _add_tests(self, row: dict, tested: dict):
        held_out = next((kind for kind in HELD_OUT if kind in tested), None)
        benchmark = [s for kind, s in tested.items() if kind != held_out]
        row |= {"win_rate": round(sum(s["wins"] for s in benchmark) / len(benchmark), 4),
                "benchmark_fights": len(benchmark),
                "tests": f"{sum(s['fights'] for s in benchmark)} test fights, {len(benchmark)} fight kinds"}
        if held_out:
            row |= {"held_out_rate": round(tested[held_out]["wins"], 4), "held_out_fight": FIGHT_KINDS[held_out]}
        for kind, s in tested.items():
            self._add_fight(row["run"], FIGHT_KINDS.get(kind) or pretty(kind), kind == held_out, s["wins"],
                            round(s["health"], 4), s["fights"])

    def _add_levels(self, run: str, folder: Path, text: str):
        current = json.loads((folder / "curriculum.json").read_text())
        curriculum = curriculum_of(folder)
        tracks = {t: levels for t, levels in all_tracks(curriculum).items() if t in current}
        self.tracks |= {t: levels for t, levels in tracks.items() if t not in self.tracks}
        raids = {"raids": True} if any(t.startswith("raid ") for t in tracks) else {}
        state = curriculum.Curriculum(current, **raids)
        since = {track: int(decision) for track, decision in
                 re.findall(r"Curriculum: (.+?) up to .+?, (?:step|decision) (\d+)", text)}
        tested = (scores(folder, "eval-levels.json") or {}) | (scores(folder, "eval-raid-levels.json") or {})
        for track, levels in tracks.items():
            self.reached.append({"run": run, "track": track.capitalize(), "level": state.levels[track] + 1,
                                 "open": "yes" if state.is_open(track) else "no", "since": since.get(track, 0)})
            self.level_tests += [
                {"run": run, "track": track.capitalize(), "level": n, "win_rate": tested[level].get("wins"),
                 "goal_rate": tested[level].get("reached_goal"),  # of raids, which nobody wins
                 "played": tested[level].get("fights") or tested[level]["raids"]}
                for n, level in enumerate(levels, 1) if level in tested]


def curriculum_levels(tracks: dict) -> list[dict]:
    rows = []
    for track, levels in tracks.items():
        needs = project_curriculum.OPENS_AFTER.get(track)
        for n, level in enumerate(levels, 1):
            rows.append({"track": track.capitalize(), "level": n, "levels": len(levels), "fight": pretty(level),
                         "opens_after": pretty(needs[1]) if needs else ""})
    return rows


def hides_inputs(folder: Path) -> bool:
    """Whether a run of a comparison left out inputs, from the options its script noted."""
    notes = folder / "queue.txt"
    return notes.exists() and bool(re.search(r"options: .*--without ", notes.read_text(errors="replace")))


def compare(found: Collection, folder: str, groups: dict, everything: str, without: str) -> list[dict]:
    """Add the runs that measure what each group is worth. Returns one row per planned run."""
    rows = []
    for seed in range(SEEDS):
        for group, name in {None: None, **groups}.items():
            path = RUNS / folder / (f"without-{group}-{seed}" if group else f"all-{seed}")
            row = {"run": f"{folder}/{path.name}", "removed": name or "Nothing", "repeat": seed + 1,
                   "status": "Queued", "win_rate": None, "held_out_rate": None}
            if (path / "log.txt").exists():
                label = f"{name} {without}" if name else everything
                model = found.add(path, f"{label}, run {seed + 1}", not group, BENCHMARK)
                row |= {key: model[key] for key in ("run", "status", "win_rate", "held_out_rate")}
            rows.append(row)
    return rows


def packaged_run(models: list[dict]) -> dict | None:
    """The run whose model is in bot.zip."""
    if not (ROOT / "bot.zip").exists():
        return None
    with zipfile.ZipFile(ROOT / "bot.zip") as bot:
        packed = hashlib.md5(bot.read("model.zip")).digest()
    for model in models:
        folder = next(f for f in (RUNS / model["run"], RUNS / "ablation" / model["run"]) if f.exists())
        if any(hashlib.md5(path.read_bytes()).digest() == packed for path in folder.rglob("*.zip")):
            return model
    return None


def read_tickets() -> list[dict]:
    rows = []
    for path in sorted(ROOT.glob(".scratch/*/issues/*.md")):
        text = path.read_text(encoding="utf-8")
        status = re.search(r"^Status: ([\w-]+)", text, re.M)
        state = status[1] if status else "unknown"
        rows.append({"effort": path.parts[-3].replace("-", " ").capitalize(), "number": int(path.name[:2]),
                     "title": text.splitlines()[0].lstrip("# "),
                     "status": TICKET_STATES.get(state, state.replace("-", " ").capitalize())})
    return rows


def summarize(found: Collection, comparisons: dict, tickets: list[dict], packaged: dict | None) -> list[dict]:
    rows = []
    # Test fights saved as replays are too few to rank models by
    ranked = [m for m in found.models if m["everything"] == "Yes" and m["trained_against"] != "1 Zealot"
              and m["held_out_rate"] is not None]
    # Averages over different benchmark fights do not compare, so only the models tested on the newest set count
    newest = max((m["benchmark_fights"] for m in ranked), default=0)
    ranked = [m for m in ranked if m["benchmark_fights"] == newest]
    best = max(ranked, key=lambda m: m["win_rate"], default=None)
    if best:
        rows.append({"area": "Fights with one Reaper", "state": "On track" if best["win_rate"] >= 0.9 else "Gap",
                     "detail": f"The best model wins {best['win_rate']:.1%} of its {newest} benchmark fights and "
                               f"{best['held_out_rate']:.0%} of its held-out fights."})
    if packaged is None:
        rows.append({"area": "Packaged bot", "state": "Needs action", "detail": "bot.zip holds none of these models."})
    elif packaged is best:
        rows.append({"area": "Packaged bot", "state": "On track", "detail": "bot.zip holds the best model."})
    else:
        rate = packaged["win_rate"]
        result = "was never tested" if rate is None else f"won {rate:.0%} of its test fights"
        rows.append({"area": "Packaged bot", "state": "Needs action",
                     "detail": f"bot.zip holds {packaged['run']}, which {result}. It is not the best model."})
    for area, runs in comparisons.items():
        done, running = (sum(r["status"] == s for r in runs) for s in ("Done", "Running"))
        state = "Done" if done == len(runs) else "In progress" if done or running else "Not started"
        rows.append({"area": area, "state": state,
                     "detail": f"{done} of {len(runs)} runs finished, {running} running."})
    climbing = [m for m in found.models if m["curriculum"] == "Yes"]
    running = sum(m["status"] == "Running" for m in climbing)
    rows.append({"area": "Curriculum", "state": "In progress" if running else "Done" if climbing else "Not started",
                 "detail": f"{len(climbing)} run{'s' * (len(climbing) != 1)} with the curriculum, {running} running."})
    for effort in dict.fromkeys(t["effort"] for t in tickets):
        states = [t["status"] for t in tickets if t["effort"] == effort]
        done = states.count("Done")
        rows.append({"area": f"Tickets: {effort.lower()}",
                     "state": "Done" if done == len(states) else "In progress" if done or "In progress" in states
                     else "Not started", "detail": f"{done} of {len(states)} closed."})
    return rows


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else RUNS / "dashboard"
    out.mkdir(parents=True, exist_ok=True)
    found = Collection()
    inputs = compare(found, "ablation", INPUT_GROUPS, "All inputs", "hidden")
    actions = compare(found, "actions", ACTION_GROUPS, "All actions", "left out")
    groups = [d for d in RUNS.iterdir() if d.is_dir() and d.name not in (*COMPARISONS, "worktrees")]
    others = [d for group in groups for d in (group, *group.iterdir()) if d.is_dir() and any(d.glob("log*.txt"))]
    for folder in sorted(others, key=lambda d: min(log.stat().st_ctime for log in d.glob("log*.txt"))):
        found.add(folder, ", ".join(folder.relative_to(RUNS).parts).capitalize(), not hides_inputs(folder))
    packaged = packaged_run(found.models)
    for model in found.models:
        model["packaged"] = "Yes" if model is packaged else "No"
    tickets = read_tickets()
    comparisons = {"What input groups are worth": inputs, "What action groups are worth": actions}

    code = Path(__file__).read_text(encoding="utf-8")
    for name, rows, source in (
        ("runs", inputs, "runs/ablation/"),
        ("action_runs", actions, "runs/actions/"),
        ("models", found.models, "logs, test results and saved models in runs/, and bot.zip"),
        ("fights", found.fights, "test results and logs in runs/"),
        ("curves", found.curves, "logs in runs/"),
        ("levels", curriculum_levels(found.tracks), "curriculum.py of the project and of the runs"),
        ("reached", found.reached, "curriculum.json and logs in runs/"),
        ("level_tests", found.level_tests, "eval-levels.json in runs/"),
        ("raid_tests", found.raid_tests, "eval-raids.json in runs/"),
        ("tickets", tickets, ".scratch/*/issues/"),
        ("status", summarize(found, comparisons, tickets, packaged), "all of the above"),
    ):
        meta = [{"label": "collect.py", "value": code, "type": "code", "lang": "python"},
                {"label": "Read from", "value": source}]
        (out / f"{name}.json").write_text(json.dumps({"rows": rows, "meta": meta}), encoding="utf-8")
        print(f"{name}: {len(rows)} rows")
    print(f"Collected at {datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ}")


if __name__ == "__main__":
    main()
