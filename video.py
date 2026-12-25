"""Make a video in Docker with clip.py and, with --post, upload it to YouTube. Started by video.cmd.

.\\video PATH.SC2Replay --fight 3 --reel                          make a video
.\\video PATH.SC2Replay --fight 3 --reel --post "Our Marines"     make one, show it, ask, then upload it
.\\video PATH.mp4 --post "Our Marines"                            the same with a video you already made
"""
import argparse
import os
import subprocess
from pathlib import Path

import youtube

HERE = Path(__file__).parent
IMAGE = "microdrl"


def make_video(arguments: list[str]) -> Path | None:
    """Run clip.py. Returns the last video it saved: the only one, or the last one."""
    if subprocess.run(["docker", "build", "-q", "-t", IMAGE, "."], cwd=HERE, stdout=subprocess.DEVNULL).returncode:
        raise SystemExit("Could not build the Docker image. Is Docker Desktop running?")
    command = ["docker", "run", "--rm", "--init", "--memory", "3g", "-v", f"{HERE}:/app", IMAGE, "python", "-u", "clip.py", *arguments]
    video = None
    with subprocess.Popen(command, stdout=subprocess.PIPE, text=True, encoding="utf-8") as process:
        for line in process.stdout:
            print(line, end="", flush=True)
            if line.startswith("Saved "):
                video = HERE / line.removeprefix("Saved ").split("  ")[0]
    if process.returncode:
        raise SystemExit(process.returncode)
    return video


def post(video: Path, title: str, description: str, privacy: str, playlist: str):
    if not video.is_file():
        raise SystemExit(f"No video at {video}")
    if not title.strip() or len(title) > 100 or set("<>") & set(title):
        raise SystemExit("YouTube titles have 1 to 100 characters, without < or >")
    print(f"\nVideo        {video}\nTitle        {title}\nDescription  {description or '(none)'}")
    print(f"Playlist     {playlist or '(none)'}")
    print(f"Visible to   {'everyone' if privacy == 'public' else 'only you' if privacy == 'private' else 'anyone with the link'}")
    if hasattr(os, "startfile"):
        os.startfile(video)
    try:
        answer = input("Upload this to YouTube? Type yes: ")
    except EOFError:
        answer = ""
    if answer.strip().lower() != "yes":
        raise SystemExit("Not uploaded")
    try:
        print(f"Uploaded: {youtube.upload(video, title.strip(), description, privacy, playlist)}")
    except (youtube.GoogleError, OSError) as error:
        raise SystemExit(f"Upload failed. {error}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    parser.add_argument("--post", metavar="TITLE")
    parser.add_argument("--description", default="")
    parser.add_argument("--privacy", choices=["public", "unlisted", "private"], default="unlisted")
    parser.add_argument("--playlist", default="MicroDRL")
    args, rest = parser.parse_known_args()
    if {"-h", "--help"} & set(rest):
        print(__doc__)
        print("Posting: --post TITLE, --description TEXT, --playlist NAME (default: MicroDRL),\n"
              "         --privacy public|unlisted|private (default: unlisted)\n")
        print("Everything else goes to clip.py:\n", flush=True)
    if rest and rest[0].lower().endswith(".mp4"):
        if args.post is None or len(rest) > 1:
            raise SystemExit('To upload a video: .\\video PATH.mp4 --post "TITLE"')
        made = Path(rest[0]).resolve()
    else:
        made = make_video(rest)
    if args.post is not None and made:
        post(made, args.post, args.description, args.privacy, args.playlist)
