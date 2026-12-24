"""Measure what input groups and action groups are worth: train without them, and compare with everything.

Runs in Docker next to `code`, a frozen copy of the project. Finished runs are skipped, so starting it again
continues where it stopped.

python ablate.py run VARIANT...     train and test these, by default all of them, then print the table
python ablate.py table              print the table of what is finished
"""
import json
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

OUT = Path(__file__).resolve().parent
CODE = OUT / "code"
sys.path.insert(0, str(CODE))
VARIANTS = {
    "all": [],
    "without-targets-throws": ["--without-actions", "targets", "throws"],  # the actions of the first ablation
    "without-targets": ["--without-actions", "targets"],
    "without-throws": ["--without-actions", "throws"],
    **{f"without-{g}": ["--without", g] for g in "grenade velocity reload walls own type health".split()},
}
SEEDS = [0, 1, 2]
# Decisions per run, games per run, runs at a time. A run needs about 0.5 GB plus 1.6 GB per game. Together they must
# stay below 12 GB, to leave 3 GB of Docker's memory for rendering videos.
STEPS, ENVS, PARALLEL = 500_000, 3, 2


def folder(variant: str, seed: int) -> Path:
    return OUT / f"{variant}-{seed}"


def play(job):
    variant, seed = job
    out = folder(variant, seed)
    if (out / "eval.json").exists():
        return
    out.mkdir(exist_ok=True)
    common = ["--envs", str(ENVS), "--out", str(out), *VARIANTS[variant]]
    start = time.time()
    for name, args in (
        ("log.txt", ["train", "--steps", str(STEPS), "--seed", str(seed), "--replay-every", "0"]),
        # The same test fights for every model
        ("eval.txt", ["eval", "--policies", "model", "--seed", "12345", "--save", str(out / "eval.json")]),
    ):
        with open(out / name, "w") as log:
            command = [sys.executable, "-B", "train.py", *args, *common]
            if subprocess.run(command, cwd=CODE, stdout=log, stderr=subprocess.STDOUT).returncode:
                print(f"FAILED {out.name}, see {name}", flush=True)
                return
    print(f"Done {out.name} in {(time.time() - start) / 60:.0f} min", flush=True)


def result(path: Path) -> dict:
    scores = json.loads((path / "eval.json").read_text())["model"]
    kinds = [k for k in scores if k != "reaper"]
    log = (path / "log.txt").read_text(errors="replace")
    rates = [float(x) for x in re.findall(r"success_rate +\| +([\d.e-]+)", log)]
    steps = [int(x) for x in re.findall(r"total_timesteps +\| +(\d+)", log)]
    return {
        **{k: s["wins"] for k, s in scores.items()},
        "average": np.mean([scores[k]["wins"] for k in kinds]),
        "health": np.mean([scores[k]["health"] for k in kinds]),
        "to_90": next((s for s, r in zip(steps, rates) if r >= 0.9), None),
    }


def table():
    kinds = ["average", "zealot", "zerglings", "zealot+zerglings", "marine", "marine+zergling", "reaper", "health"]
    print("| Variant | Seeds | " + " | ".join(kinds) + " | Decisions to 90% |\n" + "|---" * (len(kinds) + 3) + "|")
    for variant in VARIANTS:
        paths = [folder(variant, s) for s in SEEDS]
        results = [result(p) for p in paths if (p / "eval.json").exists()]
        if results:
            cells = []
            for k in kinds:
                values = [100 * r[k] for r in results]
                spread = f" ({min(values):.0f}-{max(values):.0f})" if k in ("average", "reaper") else ""
                cells.append(f"{np.mean(values):.0f}%{spread}")
            reached = ", ".join(f"{r['to_90'] // 1000}k" if r["to_90"] else "never" for r in results)
            print(f"| {variant} | {len(results)} | " + " | ".join(cells) + f" | {reached} |")


if __name__ == "__main__":
    if sys.argv[1] == "run":
        jobs = [(v, s) for s in SEEDS for v in sys.argv[2:] or VARIANTS]  # a full comparison after every seed
        with ThreadPoolExecutor(PARALLEL) as pool:
            list(pool.map(play, jobs))
    table()
