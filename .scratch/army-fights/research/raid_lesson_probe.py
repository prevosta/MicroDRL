"""The probe before the raid lesson, step 2 of ../raids.md: one short lesson like the one of army/solo-9, with one game of raids beside two ordinary
ones. It learns nothing worth keeping. What it is for: the lowest free memory, the decisions of a raid, raids per minute, and how long
the other games wait for the raids' maps.

    python .scratch/army-fights/research/raid_lesson_probe.py NAME [MINUTES]        from the folder whose code is to play

It stops itself below 3 GB of free memory or after MINUTES (8). Results in runs/raids/probe/army/NAME, with free.txt: seconds, GB free,
and GB that the container uses itself, without the file cache, which Docker also takes from the free memory: clear that before."""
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


def used() -> float:
    """GB that the programs in the container hold. The rest of what Docker takes is its cache of files."""
    asked = subprocess.run(["docker", "exec", "microdrl-training", "cat", "/sys/fs/cgroup/memory.stat"], capture_output=True, text=True)
    return sum(int(line.split()[1]) for line in asked.stdout.splitlines() if line.split()[0] in ("anon", "shmem", "kernel")) / 2**30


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
    begin = time.time()
    print(f"{free():.1f} GB free before", flush=True)
    training = subprocess.Popen(command)
    try:
        lowest, most = watch(training, out, begin, minutes)
    finally:  # nobody watches the memory any more
        if training.poll() is None:
            stop()
    print(f"Lowest {lowest:.2f} GB free, at most {most:.2f} GB used by the container, {time.time() - begin:.0f} s in all", flush=True)
    print((out / "log.txt").read_text(encoding="utf8", errors="replace"))


def stop():
    subprocess.run(["docker", "stop", "-t", "60", "microdrl-training"], stdout=subprocess.DEVNULL)


def watch(training, out: Path, begin: float, minutes: float) -> tuple:
    lowest, most, turn, why = free(), 0.0, 0, None
    while training.poll() is None:
        now = free()
        lowest = min(lowest, now)
        own = used() if turn % 5 == 0 else None
        most, turn = max(most, own or 0), turn + 1
        if out.is_dir():
            with open(out / "free.txt", "a") as file:
                file.write(f"{time.time() - begin:.0f} {now:.2f}{f' {own:.2f}' if own else ''}\n")
        if not why and (now < LEAST or time.time() - begin > 60 * minutes):
            why = "memory" if now < LEAST else "time"
            print(f"Stopped for {why}: {now:.1f} GB free after {time.time() - begin:.0f} s", flush=True)
            stop()
        time.sleep(2)
    return lowest, most


if __name__ == "__main__":
    main()
