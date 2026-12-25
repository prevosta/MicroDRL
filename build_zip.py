"""Build bot.zip for aiarena, and check in Docker that the bot in it can load its model."""
import argparse
import io
import json
import subprocess
import sys
import zipfile
from pathlib import Path

from version import version

ROOT = Path(__file__).parent
FILES = ["run.py", "ladder.py", "bot.py", "player.py", "micro.py"]  # only these are shipped, never .env
# Unpacks bot.zip away from the project, so that only its own files count, and starts the bot as run.py does, but
# without a game
CHECK = """
import sys, zipfile
zipfile.ZipFile("/bot.zip").extractall("/tmp/bot")
sys.path.insert(0, "/tmp/bot")
from run import MicroBot
player = MicroBot().player
print(len(player.actions), "actions,", int((player.visible == 0).sum()), "inputs hidden")
"""


def with_hidden_groups(model: Path, groups: list[str] | None) -> bytes:
    """The model's file. groups: what it was trained without, for models from before they knew it themselves."""
    if groups is None:
        return model.read_bytes()
    changed = io.BytesIO()
    with zipfile.ZipFile(model) as old, zipfile.ZipFile(changed, "w") as new:
        for name in old.namelist():
            content = old.read(name)
            if name == "data":
                content = json.dumps(json.loads(content) | {"hidden_groups": groups})
            new.writestr(name, content)
    return changed.getvalue()


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("model", nargs="?", type=Path, default=ROOT / "runs/reaper/model.zip")
parser.add_argument("--without", nargs="+", help="input groups the model was trained without, if it is too old to know")
parser.add_argument("--image", default="microdrl", help="Docker image to check in")
args = parser.parse_args()

with zipfile.ZipFile(ROOT / "bot.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for name in FILES:
        z.write(ROOT / name, name)
    z.writestr("model.zip", with_hidden_groups(args.model, args.without))

size = (ROOT / "bot.zip").stat().st_size / 1e6
assert size < 50, f"bot.zip is {size:.1f} MB, aiarena allows 50 MB"
# aiarena runs bots as this user, which has no name and no home folder
USER = "65532:65532"
command = ["docker", "run", "--rm", "--network", "none", "--user", USER, "-w", "/tmp", "-v", f"{ROOT / 'bot.zip'}:/bot.zip:ro", args.image]
check = subprocess.run([*command, "python", "-c", CHECK], capture_output=True, text=True)
if check.returncode:
    (ROOT / "bot.zip").unlink()
    sys.exit(f"The bot cannot load {args.model}, so there is no bot.zip:\n{check.stderr.strip().splitlines()[-1]}")
print(f"bot.zip {version()}: {size:.2f} MB, {check.stdout.strip()}")
