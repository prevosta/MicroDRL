"""Make videos of the fights in a replay, with the game's own graphics.

python clip.py PATH.SC2Replay                          every fight, in a folder next to the replay
python clip.py PATH.SC2Replay --fight 3 --reel         the third one, as a vertical video for YouTube Shorts
python clip.py PATH.SC2Replay --fight 3 --title "Our policy" --beside OTHER.SC2Replay "Attack-moving"
                                                       next to the same fight of another replay
python clip.py PATH.SC2Replay --list                   only say which fights there are
python clip.py PATH.jsonl --beside OTHER.jsonl "Attack-moving"
                                                       of the test fights that army_test.py played with --replays: the
                                                       median result and the clearest loss, next to the same fights
                                                       of another policy

The view stays as close as it can with both armies in it, but does not follow a few stragglers. Units get a health bar
once they are hurt, and the top shows what each army is still worth, in minerals and gas. Needs no GPU or display.
"""
import argparse
import asyncio
import subprocess
from functools import partialmethod
from pathlib import Path

import aiohttp
import cv2
import numpy as np
from loguru import logger
from s2clientprotocol import sc2api_pb2 as sc_pb
from sc2.sc2process import SC2Process

import results
from camera import REACH, Ground, Layout, View, main_groups, plan_camera, plan_view, render_size
from replays import HOLD, PLAYERS, Fight, UnitState, find_fights, observe, start_replay, step
from version import version

logger.disable("sc2")
# Rendered frames can be larger than the 4 MB that python-sc2 accepts from the game
aiohttp.ClientSession.ws_connect = partialmethod(aiohttp.ClientSession.ws_connect, max_msg_size=0)

FPS = 22.4  # game frames per second at normal ladder speed
REEL_SIZE = (1080, 1920)
REEL_FPS = 24  # Instagram wants at least 23. Playing 7% faster is smoother than repeating frames.
WARM_UP = 30  # the renderer fades in from black over its first frames

WHITE, HURT, EMPTY = (255, 255, 255), (255, 70, 60), (35, 35, 45)  # RGB
SHIELD = (90, 170, 255)
HEALTHY, WOUNDED, DYING = (60, 220, 60), (245, 210, 50), (235, 50, 40)  # above two thirds, above one third, below
TEAMS = {1: (225, 45, 45), 2: (60, 110, 255)}  # as the game colors the units of each player
BLOCK, MAX_BLOCKS = 10, 20  # health per block of a bar, and the most blocks
FEW = 8  # with more units than this, the damage of every hit would hide the fight


def draw_health(image: np.ndarray, view: View, units: list[UnitState]):
    """Bars like the game's own over each unit that is hurt: shield above health, in blocks."""
    unit = min(view.size) / 720
    gap = max(unit, 1)
    for state in sorted(units, key=lambda state: -state.position[1]):  # those in front last
        if not state.hurt:
            continue
        width = min(max(2.6 * state.radius * view.unit, 22 * unit), 110 * unit)
        height = max(width / 12, 3 * unit)
        x, y = view.place(state.position + [0, 0, 0.8])
        left, bottom = x - width / 2, y - (0.7 + state.radius) * view.unit
        share = state.health / state.health_max
        color = HEALTHY if share > 2 / 3 else WOUNDED if share > 1 / 3 else DYING
        top = bottom
        for amount, full, ink in ((state.health, state.health_max, color), (state.shield, state.shield_max, SHIELD)):
            if not full:
                continue
            top -= height + gap
            _box(image, left - gap, top - gap, width + 2 * gap, height + 2 * gap, (0, 0, 0))
            # No more blocks than there is room for
            blocks = max(min(round(full / BLOCK), MAX_BLOCKS, int(width / (4 * gap))), 1)
            length = (width + gap) / blocks
            for i in range(blocks):
                filled = min(max(amount / full * blocks - i, 0), 1)
                _box(image, left + i * length, top, length - gap, height, EMPTY)
                _box(image, left + i * length, top, (length - gap) * filled, height, ink)
        if state.hit and len(units) <= FEW:
            _text(image, f"-{state.hit:.0f}", left + width + 8 * unit, bottom, 0.6 * unit, HURT)


def draw_score(image: np.ndarray, fight: Fight, frame: int, player: int, title: str):
    """What both armies are still worth, each on the side where it started, with a bar that shrinks to the middle and
    grows with reinforcements."""
    height, width = image.shape[:2]
    unit = min(height, width) / 720
    middle, margin, top, thick = width / 2, 16 * unit, 14 * unit, 16 * unit
    most = max(value for armies in fight.armies for value, _ in armies.values())  # reinforcements can come later
    length = middle - margin - 4 * unit
    for side, direction in zip(from_left(fight), (-1, 1)):
        value, count = fight.armies[frame][side]
        for share, color in ((1, EMPTY), (value / most, TEAMS[side])):
            left = middle + 4 * unit if direction > 0 else middle - 4 * unit - length * share
            _box(image, left, top, length * share, thick, color)
        text = f"{'Ours' if side == player else 'Theirs'} {value:,.0f}  ({count} unit{'s' * (count != 1)})"
        x = margin if direction < 0 else width - margin - _width(text, 0.65 * unit)
        _text(image, text, x, top + thick + 26 * unit, 0.65 * unit, WHITE)
    if title:
        _text(image, title, middle - _width(title, 0.8 * unit) / 2, top + thick + 60 * unit, 0.8 * unit, WHITE)


def from_left(fight: Fight) -> list[int]:
    """The players, in the order in which their armies stand at the start."""
    places = {p: np.mean([s.position[0] for s in fight.frames[0].values() if s.owner == p]) for p in PLAYERS}
    return sorted(places, key=places.get)


def draw_footer(image: np.ndarray, facts: list[str]):
    """What there is to know about the video, in the bottom left corner, on as many lines as needed."""
    height, width = image.shape[:2]
    unit = min(height, width) / 720
    scale, margin = 0.6 * unit, 16 * unit
    lines = [facts[0]]
    for fact in facts[1:]:
        longer = f"{lines[-1]}  |  {fact}"
        if _width(longer, scale) <= width - 2 * margin:
            lines[-1] = longer
        else:
            lines.append(fact)
    for above, line in enumerate(reversed(lines)):
        _text(image, line, margin, height - margin - above * 28 * unit, scale, WHITE)


def _box(image, x, y, width, height, color):
    if width > 0:
        corners = [(round(a * 16), round(b * 16)) for a, b in ((x, y), (x + width, y + height))]
        cv2.rectangle(image, *corners, color, cv2.FILLED, cv2.LINE_AA, shift=4)


def _width(text: str, scale: float) -> int:
    return cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, scale, 2)[0][0]


def _text(image, text, x, y, scale, color):
    for ink, thickness in (((0, 0, 0), 5), (color, 2)):
        thickness = max(1, round(thickness * scale / 0.7))
        cv2.putText(image, text, (round(x), round(y)), cv2.FONT_HERSHEY_SIMPLEX, scale, ink, thickness, cv2.LINE_AA)


def followed(fight: Fight) -> list[np.ndarray]:
    """The places of the units that the view follows, for every frame of the video. Also of the buildings under attack
    near them, and of the last units of an army that is dead."""
    frames, last = [], {}
    for units, buildings in zip(fight.frames, fight.buildings):
        states = list(units.values())
        positions = np.array([state.position for state in states])
        sides, values = np.array([s.owner for s in states]), np.array([s.value for s in states])
        keep = main_groups(positions, sides, values)
        last |= {side: positions[keep & (sides == side)] for side in np.unique(sides)}
        shown = np.vstack([*last.values()])
        attacked = [b.position for b in buildings.values() if b.hit]
        near = [b for b in attacked if np.hypot(*(shown - b)[:, :2].T).min() < REACH]
        frames.append(np.vstack([shown, *near]))
    return frames + frames[-1:] * HOLD


async def move_camera(controller, point, distance: float):
    move = sc_pb.ActionObserverCameraMove(distance=distance)
    move.world_pos.x, move.world_pos.y = point[:2]
    actions = [sc_pb.ObserverAction(camera_move=move)]
    await controller._execute(obs_action=sc_pb.RequestObserverAction(actions=actions))


def encoder(size: tuple[int, int], fps: float, out: Path) -> subprocess.Popen:
    """Takes raw pictures and makes them a video."""
    return subprocess.Popen(
        ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{size[0]}x{size[1]}"]
        + ["-r", str(fps), "-i", "-"]
        # Some sites refuse videos without a sound track
        + ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-shortest", "-c:a", "aac"]
        # Few threads and a short look ahead save memory
        + ["-c:v", "libx264", "-threads", "2", "-preset", "fast", "-rc-lookahead", "10", "-crf", "20"]
        + ["-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)],
        stdin=subprocess.PIPE,
    )


async def render(replay: Path, fight: Fight, ground: Ground, layout: Layout, fps: float, player: int, title: str, facts, out: Path):
    """Save one fight as a video."""
    targets, distances = plan_view(followed(fight), layout, ground)
    rendered = render_size(targets, distances, layout, ground)
    cameras, camera_distances = plan_camera(targets, distances, layout, ground, rendered[0] / rendered[1])
    # A new game for every fight: rendering in the one that searched the replay takes much more memory
    async with SC2Process(render=True) as controller:
        await start_replay(controller, replay, rendered)
        await move_camera(controller, cameras[0], camera_distances[0])
        await step(controller, fight.start - WARM_UP)
        for _ in range(min(WARM_UP, fight.start)):
            await move_camera(controller, cameras[0], camera_distances[0])
            await step(controller)
            await observe(controller)
        video = encoder(layout.size, fps, out)
        last = len(fight.frames) - 1
        for i, shot in enumerate(zip(targets, distances, cameras, camera_distances)):
            if i:
                await move_camera(controller, cameras[i], camera_distances[i])
                if i <= last:  # then stay there, as the next fight can start right away
                    await step(controller)
            observation = await observe(controller)
            if observation is None:
                break
            pixels = observation.render_data.map.data
            if not pixels:
                raise RuntimeError("StarCraft II rendered nothing. Rebuild the Docker image to get its shaders.")
            view, frame = View(*shot, rendered, layout), min(i, last)
            image = view.crop(np.frombuffer(pixels, np.uint8).reshape(rendered[1], rendered[0], 3))
            draw_health(image, view, [*fight.buildings[frame].values(), *fight.frames[frame].values()])
            draw_score(image, fight, frame, player, title)
            if facts:
                draw_footer(image, facts)
            video.stdin.write(image.tobytes())
        video.stdin.close()
        if video.wait():
            raise RuntimeError("ffmpeg failed")


def side_by_side(parts: list[Path], stacked: bool, out: Path):
    """Join two videos into one. The shorter one stays on its last picture."""
    longer = "tpad=stop_mode=clone:stop_duration=600"
    join = "vstack" if stacked else "hstack"
    lengths = [
        float(subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=duration", "-of", "csv=p=0", str(part)],
            check=True, capture_output=True, text=True,
        ).stdout) for part in parts
    ]
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-y", "-i", str(parts[0]), "-i", str(parts[1])]
        + ["-filter_complex", f"[0:v]{longer}[a];[1:v]{longer}[b];[a][b]{join}[v]", "-map", "[v]", "-map", "0:a"]
        + ["-af", "apad", "-c:a", "aac", "-t", f"{max(lengths):.3f}"]
        + ["-c:v", "libx264", "-threads", "2", "-preset", "fast", "-crf", "20", "-pix_fmt", "yuv420p"]
        + ["-movflags", "+faststart", str(out)],
        check=True,
    )


async def search(replay: Path, *frames: int) -> tuple[list[Fight], Ground]:
    """frames: the first and last game frame to look at, default: all."""
    if not replay.is_file():
        raise SystemExit(f"No replay at {replay}. Give its path from the project folder.")
    async with SC2Process() as controller:
        return await find_fights(controller, replay, *frames)


async def recorded(record: dict, file: Path) -> tuple[Path, Fight, Ground]:
    """The fight that a line of test results is about. file: with the results."""
    replay = results.replay_of(record, file)
    fights, ground = await search(replay, record["start_frame"], record["end_frame"])
    start, left = ([record[f"{side}_value{when}"] for side in ("ours", "theirs")] for when in ("", "_left"))
    seen = [[fight.armies[i][player][0] for player in PLAYERS] for fight in fights for i in (0, -1)]
    # The test looks only every few frames, so units can die between the end seen here and the end it saw
    if len(fights) != 1 or seen[0] != start or any(here < there for here, there in zip(seen[1], left)):
        raise SystemExit(f"{replay} does not show the fight of the results at frame {record['start_frame']}")
    # The loser can have units left that cannot kill, such as a Medivac
    fights[0].winner = None if record["end"] == "time" else 1 if record["won"] else 2
    return replay, fights[0], ground


def choose(fights: list[Fight], number: int, replay: Path) -> Fight:
    if not 1 <= number <= len(fights):
        raise SystemExit(f"{replay} has {len(fights)} fights, so no fight {number}")
    return fights[number - 1]


def describe(fight: Fight, player: int) -> str:
    start, end = fight.armies[0], fight.armies[-1]
    sides = [f"{start[side][0]:,.0f} ({start[side][1]} units) -> {end[side][0]:,.0f}" for side in (player, 3 - player)]
    return f"Fight {fight.number}: {fight.result(player)}, {len(fight.frames) / FPS:.1f} s, ours {sides[0]}, theirs {sides[1]}"


async def save(shots: list[tuple], facts: list[str], name: Path, args):
    """Make one video. shots: one or two fights to show next to each other, as (replay, fight, ground, title)."""
    size, fps = (REEL_SIZE, REEL_FPS) if args.reel else (tuple(args.size), FPS)
    name.parent.mkdir(parents=True, exist_ok=True)
    facts = [*args.fact, *facts, f"MicroDRL {version()}"]
    if len(shots) == 1:
        (replay, fight, ground, title), = shots
        await render(replay, fight, ground, Layout(size), fps, args.player, title, facts, name)
    else:
        half = (size[0], size[1] // 2) if args.reel else (size[0] // 2, size[1])
        parts = [name.with_name(f"part_{i}.mp4") for i in (1, 2)]
        for (replay, fight, ground, title), its_facts, part in zip(shots, ([], facts), parts):
            await render(replay, fight, ground, Layout(half), fps, args.player, title, its_facts, part)
        side_by_side(parts, args.reel, name)
        for part in parts:
            part.unlink()
    print(f"Saved {name}", flush=True)


async def show_results(args, out: Path):
    """Videos of the fights that the rule chooses from test results."""
    records = results.read(args.replay)
    others = results.read(Path(args.beside[0])) if args.beside else []
    for rule, (record, why) in results.choose(records).items():
        pair = [(record, args.replay, args.title or record["policy"])]
        if args.beside:
            pair.append((results.same_fight(record, others), Path(args.beside[0]), args.beside[1]))
        print(f"{why}: {record['fight']}, {record['map']}, place {record['place']}, side {record['side']}", flush=True)
        shots = []
        for its_record, file, title in pair:
            replay, fight, ground = await recorded(its_record, file)
            print(f"{title}: {describe(fight, 1)}", flush=True)
            shots.append((replay, fight, ground, title))
        if not args.list:
            facts = [why, f"Against {record['opponent']}", record["fight"], f"{record['map']}, {record['place']}"]
            await save(shots, facts, out / f"{rule}{'_beside' if args.beside else ''}.mp4", args)


async def main(args):
    out = args.out or args.replay.with_name(f"{args.replay.stem}_{'reel' if args.reel else 'clips'}")
    if args.replay.suffix == ".jsonl":
        await show_results(args, out)
        return
    fights, ground = await search(args.replay)
    if not fights:
        raise SystemExit(f"No fight in {args.replay}")
    for fight in fights:
        print(describe(fight, args.player), flush=True)
    if args.list:
        return
    chosen = [choose(fights, args.fight, args.replay)] if args.fight else fights
    if args.beside:
        if not args.fight:
            raise SystemExit("--beside needs --fight, the number of the fight in both replays")
        other = Path(args.beside[0])
        other_fights, other_ground = await search(other)
        other_shot = other, choose(other_fights, args.fight, other), other_ground, args.beside[1]
        shots = [(args.replay, chosen[0], ground, args.title), other_shot]
        await save(shots, [], out / f"fight_{args.fight:02d}_beside.mp4", args)
        return
    for fight in chosen:
        name = out / f"fight_{fight.number:02d}_{fight.result(args.player)}.mp4"
        await save([(args.replay, fight, ground, args.title)], [], name, args)


def _path(text: str) -> Path:
    return Path(text.replace("\\", "/"))  # paths typed on Windows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("replay", type=_path, help="a replay, or the .jsonl file of test results")
    parser.add_argument("--fight", type=int, help="only this fight, counting from 1")
    parser.add_argument("--list", action="store_true", help="only list the fights, make no video")
    parser.add_argument("--player", type=int, choices=PLAYERS, default=1, help="which player we are, default: 1")
    parser.add_argument("--title", default="", help="who plays, shown below the score")
    parser.add_argument("--beside", nargs=2, metavar=("REPLAY", "TITLE"), help="show the same fight of another replay, or of other test results, next to it")
    parser.add_argument("--fact", action="append", default=[], help="a text for the bottom line, can be given more than once")
    parser.add_argument("--reel", action="store_true", help="vertical video, 1080x1920")
    parser.add_argument("--size", type=int, nargs=2, default=(1280, 720), metavar=("WIDTH", "HEIGHT"))
    parser.add_argument("--out", type=_path, help="folder, default: NAME_clips or NAME_reel next to the replay")
    options = parser.parse_args()
    if options.beside:
        options.beside[0] = _path(options.beside[0])
    asyncio.run(main(options))
