"""Test the finished models of ablate.py on harder fights than they were trained on.

The benchmark fights are nearly always won, which hides differences. In these, a model often stays alive but runs out
of time, so killing faster decides. Runs next to ablate.py, and skips the models it has tested already.

python harder.py run VARIANT...     test these, by default all of them, then print the table
python harder.py table              print the table of what is finished
"""
import json
import subprocess
import sys
from argparse import Namespace
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from ablate import CODE, ENVS, PARALLEL, SEEDS, VARIANTS, folder

KINDS = ["8 zergling", "10 zergling", "2 zealot", "zealot+4 zergling", "zealot+6 zergling"]


def test(variant: str, seed: int, fights: int, envs: int, save: str):
    import train

    options = VARIANTS[variant]
    groups = {"--without": [], "--without-actions": []}
    if options:
        groups[options[0]] = options[1:]
    train.FIGHTS, train.HELD_OUT = {k: train.ALL_LEVELS[k] for k in KINDS}, {}
    train.evaluate(Namespace(
        out=folder(variant, seed), seed=12345, curriculum=False, envs=envs, episodes=fights, policies=["model"],
        save=save, without=groups["--without"], without_actions=groups["--without-actions"],
    ))


def start(job):
    variant, seed = job
    out = folder(variant, seed)
    if (out / "harder.json").exists() or not (out / "eval.json").exists():
        return
    with open(out / "harder.txt", "w") as log:
        test_args = [variant, str(seed), "100", str(ENVS), str(out / "harder.json")]
        command = [sys.executable, "-B", __file__, "test", *test_args]
        failed = subprocess.run(command, cwd=CODE, stdout=log, stderr=subprocess.STDOUT).returncode
    print(f"{'FAILED' if failed else 'Done'} {out.name}", flush=True)


def table():
    print("| Variant | Runs | average wins | " + " | ".join(KINDS) + " | reward |\n" + "|---" * (len(KINDS) + 4) + "|")
    for variant in VARIANTS:
        paths = [folder(variant, s) / "harder.json" for s in SEEDS]
        results = [json.loads(p.read_text())["model"] for p in paths if p.exists()]
        if results:
            averages = [100 * np.mean([r[k]["wins"] for k in KINDS]) for r in results]
            cells = [f"{100 * np.mean([r[k]['wins'] for r in results]):.0f}%" for k in KINDS]
            reward = np.mean([r[k]["reward"] for r in results for k in KINDS])
            runs = ", ".join(f"{a:.0f}" for a in averages)
            average = f"{np.mean(averages):.0f}% ({runs})"
            print(f"| {variant} | {len(results)} | {average} | {' | '.join(cells)} | {reward:+.2f} |")


if __name__ == "__main__":
    if sys.argv[1] == "test":
        variant, seed, fights, envs, save = sys.argv[2:]
        test(variant, int(seed), int(fights), int(envs), save)
    else:
        if sys.argv[1] == "run":
            jobs = [(v, s) for s in SEEDS for v in sys.argv[2:] or VARIANTS]
            with ThreadPoolExecutor(PARALLEL) as pool:
                list(pool.map(start, jobs))
        table()
