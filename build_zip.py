"""Build bot.zip for aiarena: python build_zip.py [path/to/model.zip]"""
import sys
import zipfile
from pathlib import Path

from version import version

ROOT = Path(__file__).parent
FILES = ["run.py", "ladder.py", "bot.py", "micro.py"]  # only these are shipped, never .env
model = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "runs/reaper/model.zip"

with zipfile.ZipFile(ROOT / "bot.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for name in FILES:
        z.write(ROOT / name, name)
    z.write(model, "model.zip")

size = (ROOT / "bot.zip").stat().st_size / 1e6
assert size < 50, f"bot.zip is {size:.1f} MB, aiarena allows 50 MB"
print(f"bot.zip {version()}: {size:.2f} MB")
