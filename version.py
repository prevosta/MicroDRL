"""The project's version: v followed by the number of git commits."""
import subprocess
from pathlib import Path


def version() -> str:
    root = Path(__file__).resolve().parent
    # In Docker the folder belongs to another user, which git refuses by default
    command = ["git", "-c", f"safe.directory={root.as_posix()}", "rev-list", "--count", "HEAD"]
    return "v" + subprocess.run(command, cwd=root, check=True, capture_output=True, text=True).stdout.strip()
