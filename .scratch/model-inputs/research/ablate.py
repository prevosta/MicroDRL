"""Measure what each group of inputs is worth: train without it, and compare with all inputs.

Runs in Docker from a frozen copy of the code (see input-ablation.md). Finished runs are skipped, so starting it
again continues where it stopped.

python ablate.py run        train and test everything, then print the table
python ablate.py table      print the table of what is finished
"""
import json
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

OUT = Path("/ablation")
CODE = OUT / "code"
sys.path.insert(0, str(CODE))
GROUPS = ["walls", "own", "type", "memory", "grenade", "health"]
SEEDS = [0, 1, 2]
STEPS, ENVS, PARALLEL = 500_000, 4, 2  # each training needs about 5 GB of memory


def folder(group: str | None, seed: int) -> Path:
    return OUT / f"{'without-' + group if group else 'all'}-{seed}"


def play(job):
    group, seed = job
    out = folder(group, seed)
    if (out / "eval.json").exists():
        return
    out.mkdir(exist_ok=True)
    hidden = ["--without", group] if group else []
    common = ["--envs", str(ENVS), "--out", str(out), *hidden]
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
    print("| Inputs | Seeds | " + " | ".join(kinds) + " | Steps to 90% |\n" + "|---" * (len(kinds) + 3) + "|")
    for group in [None, *GROUPS]:
        paths = [folder(group, s) for s in SEEDS]
        results = [result(p) for p in paths if (p / "eval.json").exists()]
        if results:
            cells = []
            for k in kinds:
                values = [100 * r[k] for r in results]
                spread = f" ({min(values):.0f}-{max(values):.0f})" if k in ("average", "reaper") else ""
                cells.append(f"{np.mean(values):.0f}%{spread}")
            reached = ", ".join(f"{r['to_90'] // 1000}k" if r["to_90"] else "never" for r in results)
            name = f"without {group}" if group else "all"
            print(f"| {name} | {len(results)} | " + " | ".join(cells) + f" | {reached} |")


if __name__ == "__main__":
    if sys.argv[1] == "run":
        jobs = [(g, s) for s in SEEDS for g in [None, *GROUPS]]  # a full comparison after every seed
        with ThreadPoolExecutor(PARALLEL) as pool:
            list(pool.map(play, jobs))
    table()
