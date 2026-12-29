"""The probe before the raid lesson, step 2 of ../raids.md: one short lesson like the one of army/solo-9, with one game of raids beside two ordinary
ones. It learns nothing worth keeping. What it is for: the lowest free memory, the decisions of a raid, raids per minute, and how long
the other games wait for the raids' maps.

    python .scratch/army-fights/research/raid_lesson_probe.py NAME [MINUTES]        from the folder whose code is to play

It stops itself below 3 GB of free memory or after MINUTES (8). Results in runs/raids/probe/army/NAME, with free.txt: seconds, GB free."""
import ctypes
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[3]
MAIN = Path("C:/Workspace/MicroDRL")
RUNS = MAIN / "runs/raids/probe"
TAUGHT, HELD = ("reapers-marines", "reapers-queen", "hellions-queen-spine"), ("hellions-stalkers",)
LEAST, START = 3.0, 5.8  # GB free
FIGHTS, RAIDS = 50, 50  # of one lesson, as planned for the raids: 400 in 8 lessons


class Memory(ctypes.Structure):
    _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong), *((name, ctypes.c_ulonglong) for name in (
        "total", "free", "page_total", "page_free", "virtual_total", "virtual_free", "extended"))]


def free() -> float:
    memory = Memory(length=ctypes.sizeof(Memory))
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory))
    return memory.free / 2**30


def main():
    name, minutes = sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 8
    out = RUNS / "army" / name
    names = subprocess.run(["docker", "ps", "--format", "{{.Names}}"], capture_output=True, text=True, check=True).stdout.split()
    if names or free() < START:
        sys.exit(f"Not started: {free():.1f} GB free, and these run: {names}")
    run = json.loads((MAIN / "runs/army/solo-9/run.json").read_text())
    command = [sys.executable, "-B", str(HERE / "train.py"), name, "--runs", str(RUNS), "--map-folder", str(MAIN / "maps"),
               "--from", str(MAIN / "runs/army/solo-9/model.zip"), "--fights", *run["fights"], "--fog", "--own-part", "0",
               "--decisions", "0", "--snapshots", "0", "--quick", "--games", "2", "--keep-share", str(run["keep_share"]),
               "--lessons", "1", "--lesson-fights", str(FIGHTS), "--raids", *TAUGHT, *HELD, "--lesson-raids", str(RAIDS),
               "--teach", "raid", "1", *TAUGHT]
    for teaching in run["teach"]:
        command += ["--teach", *teaching]
    command += ["--hold-like", *run["hold_like"]] if run["hold_like"] else []
    command += ["--game-heals"] if run.get("game_heals") else []
    begin, lowest, why = time.time(), free(), None
    print(f"{lowest:.1f} GB free before", flush=True)
    training = subprocess.Popen(command)
    while training.poll() is None:
        now = free()
        lowest = min(lowest, now)
        if out.is_dir():
            with open(out / "free.txt", "a") as file:
                file.write(f"{time.time() - begin:.0f} {now:.2f}\n")
        if not why and (now < LEAST or time.time() - begin > 60 * minutes):
            why = "memory" if now < LEAST else "time"
            print(f"Stopped for {why}: {now:.1f} GB free after {time.time() - begin:.0f} s", flush=True)
            subprocess.run(["docker", "stop", "-t", "60", "microdrl-training"], stdout=subprocess.DEVNULL)
        time.sleep(2)
    print(f"Lowest {lowest:.2f} GB free, {time.time() - begin:.0f} s in all", flush=True)
    print((out / "log.txt").read_text(encoding="utf8", errors="replace"))


if __name__ == "__main__":
    main()
