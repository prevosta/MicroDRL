"""Pack a model as a bot for the micro arena, and check in Docker that the bot can load it. Uploads nothing.

    python build_zip.py runs/army/steady/model.zip          writes runs/ladder/army-steady.zip
    python ladder_test.py runs/ladder/army-steady.zip       plays it
"""
import argparse
import subprocess
import sys
import zipfile
from pathlib import Path

from army_test import name_of

ROOT = Path(__file__).resolve().parent
# Only these are packed, never .env. The bot itself becomes run.py, which aiarena starts
FILES = {name: name for name in (
    "ladder.py", "policy.py", "view.py", "sight.py", "terrain.py", "missions.py", "lessons.py", "battle.py",
    "battlefield.py", "abilities.py", "upgrades.py", "attack_move.py", "skills.py", "trade.py", "offers.py", "raiders.py",
    "seats.py",  # the model's file refers to it
)} | {"ladder_bot.py": "run.py"}
LIMIT = 50e6  # bytes that aiarena allows
USER = "65532:65532"  # aiarena's, without a name and a home folder
# Unpacks the zip away from the project, so that only its own files count, and lets the model decide once, without a game
CHECK = """
import sys, zipfile
zipfile.ZipFile("/bot.zip").extractall("/tmp/bot")
sys.path.insert(0, "/tmp/bot")
from pathlib import Path
import numpy as np
import run
from view import N_ACTIONS, N_INPUTS
bot = run.LadderBot(Path("/tmp/bot/model.zip"))
assert bot.known <= N_INPUTS and bot.model.action_space.n == N_ACTIONS, "the model has other inputs or actions than view.py"
print(f"knows {bot.known} of {N_INPUTS} inputs, abilities {list(bot.abilities)}, action", *bot.choose(np.ones((1, N_INPUTS)), np.ones((1, N_ACTIONS), bool)))
"""


def pack(model: Path, out: Path):
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for file, name in FILES.items():
            z.write(ROOT / file, name)
        z.write(model, "model.zip")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("model", type=Path)
    parser.add_argument("--out", type=Path, help="default: runs/ladder/NAME.zip")
    parser.add_argument("--image", default="microdrl", help="Docker image to check in")
    options = parser.parse_args()
    if not options.model.is_file():
        sys.exit(f"No model at {options.model}")
    name = name_of(options.model.resolve()).replace("/", "-")
    out = (options.out or ROOT / f"runs/ladder/{name}.zip").resolve()
    pack(options.model, out)
    if out.stat().st_size > LIMIT:
        out.unlink()
        sys.exit("The zip is larger than aiarena allows")
    check = subprocess.run(
        ["docker", "run", "--rm", "--network", "none", "--memory", "1g", "--user", USER, "-w", "/tmp",
         "-v", f"{out}:/bot.zip:ro", options.image, "python", "-c", CHECK], capture_output=True, text=True,
    )
    if check.returncode:
        out.unlink()
        sys.exit(f"The bot cannot use {options.model}, so there is no zip:\n{check.stderr.strip()[-1500:]}")
    print(f"{out}: {out.stat().st_size / 1e6:.2f} MB, {check.stdout.strip()}")


if __name__ == "__main__":
    main()
