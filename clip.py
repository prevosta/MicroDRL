"""Make videos of the fights in a replay, with the game's own graphics.

python clip.py                               the best moments of the best replay of all runs
python clip.py --full                        its best fight, from start to end
python clip.py reaper-4 --full --fight 3     the third fight of the best replay of one run
python clip.py PATH.SC2Replay --clips 5      any replay
python clip.py --full --reel                 a vertical video for YouTube Shorts, Instagram or TikTok

The best moments are those where units lose health. Hits close together make one clip, and the clips with the
most damage are kept, plus highlights.mp4 with all of them in a row. The view stays as close as it can with all
units in it, and shows their health. Needs no GPU or display.
"""
import argparse
import asyncio
import json
import math
import subprocess
from dataclasses import dataclass, field, replace
from functools import partialmethod
from pathlib import Path

import aiohttp
import cv2
import numpy as np
from loguru import logger
from s2clientprotocol import sc2api_pb2 as sc_pb
from sc2.ids.unit_typeid import UnitTypeId
from sc2.sc2process import SC2Process

from arena import without_rounds
from env import FIGHTS, HELD_OUT, LADDER_MAP
from version import version

logger.disable("sc2")
# Rendered frames can be larger than the 4 MB that python-sc2 accepts from the game
aiohttp.ClientSession.ws_connect = partialmethod(aiohttp.ClientSession.ws_connect, max_msg_size=0)

FPS = 22.4  # game frames per second at normal ladder speed
LEAD, TRAIL = 34, 33  # frames to show before the first hit and after the last one
MAX_GAP = 56  # hits further apart than this, in frames, belong to different clips
KILL_BONUS = 50  # a kill is worth this much damage when ranking clips
SMOOTHING = 67  # frames the camera motion is averaged over
WARM_UP = 30  # the renderer fades in from black over its first frames
HOLD = 33  # frames the camera takes to come to rest when a fight is over, with the game paused

# The game's camera: it looks at a point on the ground, tilted down, from some distance
PITCH = math.radians(56)
SLOPE = math.tan(math.radians(27.8 / 2))  # half the view's height, per unit of distance
GROUND = 8.0  # height of the arena floor
# It refuses to look at points closer to the walls than this. Rendering a wider view and cropping it does the rest.
CAMERA_MIN, CAMERA_MAX = np.array([24.0, 19.0]), np.array([48.0, 37.0])
MARGIN = 2.0  # game units to keep around the units
CLOSEST = 11.0  # nearest the view gets, in distance
MAX_PIXELS = 2560 * 1440  # largest rendered frame

REEL_SIZE = (1080, 1920)
REEL_FPS = 24  # Instagram wants at least 23. Playing 7% faster is smoother than repeating frames.

SHIELD, HEALTH, HURT, EMPTY = (90, 170, 255), (80, 220, 90), (255, 70, 60), (35, 35, 45)  # RGB
HURT_TIME = 20  # frames a hit stays visible
RUNS = Path("runs")
OURS, THEIRS = 1, 2  # player numbers
UNITS = {UnitTypeId.REAPER.value, *(kind.value for group in (FIGHTS | HELD_OUT).values() for kind, _, _ in group)}


@dataclass
class UnitState:
    position: np.ndarray  # x, y, z
    health: float
    shield: float
    health_max: float
    shield_max: float

    @property
    def total(self) -> float:
        return self.health + self.shield


@dataclass
class Hit:
    frame: int  # of the fight
    tag: int
    damage: float
    killed: bool


@dataclass
class Fight:
    number: int
    start: int  # game frame
    owners: dict[int, int]  # player number by unit tag
    result: str = ""
    length: int = 0  # frames until it is over
    frames: list[dict[int, UnitState]] = field(default_factory=list)  # units by tag, every frame, then HOLD
    hits: list[Hit] = field(default_factory=list)


@dataclass
class Clip:
    fight: Fight
    first: int  # frames of the fight
    last: int
    score: float
    damage: float


def find_replay(name: str | None) -> Path:
    """A replay file, or the best replay of one run or of all runs."""
    name = name.replace("\\", "/").rstrip("/") if name else None  # paths typed on Windows
    if name and name.endswith(".SC2Replay"):
        if not Path(name).is_file():
            raise SystemExit(f"No replay at {name}. Give its path from the project folder.")
        return Path(name)
    best = []
    for scores in RUNS.glob(f"{Path(name).name if name else '*'}/best/scores.json"):
        for entry in json.loads(scores.read_text()):
            replay = scores.with_name(f"{entry['name']}.SC2Replay")
            if replay.is_file():
                best.append((entry["wins"], entry["reward"], replay))
    if not best:
        raise SystemExit(f"No scored replay in {f'run {name}' if name else 'any run'}")
    return max(best)[2]


async def start_replay(controller, replay: Path, size: tuple[int, int] | None = None):
    options = sc_pb.InterfaceOptions(raw=True)
    if size:
        options.render.resolution.x, options.render.resolution.y = size
        options.render.minimap_resolution.x = options.render.minimap_resolution.y = 64
    request = sc_pb.RequestStartReplay(
        replay_data=replay.read_bytes(),
        map_data=without_rounds(LADDER_MAP),
        observed_player_id=1,
        disable_fog=True,
        options=options,
    )
    response = await controller._execute(start_replay=request)
    if response.start_replay.HasField("error"):
        raise RuntimeError(f"Cannot open {replay.name}: {response.start_replay}")


async def observe(controller):
    """The current observation, or None when the replay is over."""
    response = await controller._execute(observation=sc_pb.RequestObservation())
    return None if response.observation.player_result else response.observation.observation


async def step(controller, frames: int = 1):
    if frames > 0:
        await controller._execute(step=sc_pb.RequestStep(count=frames))


async def find_fights(controller, replay: Path) -> list[Fight]:
    """Play the replay without graphics and record every hit of every finished fight."""
    await start_replay(controller, replay)
    fights, fight, seen = [], None, set()
    while True:
        await step(controller)
        observation = await observe(controller)
        if observation is None:
            return fights
        raw = observation.raw_data
        units = {u.tag: u for u in raw.units if u.unit_type in UNITS and u.owner in (OURS, THEIRS)}
        if fight:
            died = alive & set(raw.event.dead_units)
            # Out of time: training removes every unit at once, which is not a kill
            removed = died == alive
            alive -= died
            now, states = len(fight.frames), {}
            for tag, before in fight.frames[-1].items():
                if tag not in alive and tag not in died:
                    if now - deaths[tag] < HURT_TIME:
                        states[tag] = before
                    continue
                states[tag] = _state(units[tag]) if tag in units else before
                if tag in died and not removed:
                    states[tag] = replace(before, health=0, shield=0)
                    deaths[tag] = now
                if states[tag].total < before.total:
                    damage = before.total - states[tag].total
                    fight.hits.append(Hit(now, tag, damage, tag in died))
            fight.frames.append(states)
            sides = {fight.owners[tag] for tag in alive}
            if len(sides) < 2:
                fight.result = "time up" if removed else "won" if OURS in sides else "lost"
                # The next fight starts right away, so stay on the last frame instead of playing on
                fight.length = len(fight.frames)
                fight.frames += [states] * HOLD
                fights.append(fight)
                fight = None
        fresh = {tag: u.owner for tag, u in units.items() if tag not in seen}
        if not fight and set(fresh.values()) == {OURS, THEIRS}:
            fight = Fight(len(fights) + 1, observation.game_loop, fresh)
            fight.frames.append({tag: _state(units[tag]) for tag in fresh})
            seen |= fresh.keys()
            alive, deaths = set(fresh), {}  # deaths: frame of the fight, by tag


def _state(u) -> UnitState:
    return UnitState(np.array([u.pos.x, u.pos.y, u.pos.z]), u.health, u.shield, u.health_max, u.shield_max)


def find_action(fight: Fight, max_frames: int) -> list[Clip]:
    """Group hits into clips. A group too long for one clip is cut to its best part."""
    groups = []
    for hit in fight.hits:
        if groups and hit.frame - groups[-1][-1].frame <= MAX_GAP:
            groups[-1].append(hit)
        else:
            groups.append([hit])
    clips = []
    for group in groups:
        room = max(max_frames - LEAD - TRAIL, 1)
        parts = [[h for h in group if end.frame - room <= h.frame <= end.frame] for end in group]
        best = max(parts, key=lambda part: (_score(part), part[-1].frame))
        first, last = max(best[0].frame - LEAD, 0), min(best[-1].frame + TRAIL, len(fight.frames) - 1)
        clips.append(Clip(fight, first, last, _score(best), sum(h.damage for h in best)))
    return clips


def whole_fight(fight: Fight) -> Clip:
    return Clip(fight, 0, len(fight.frames) - 1, _score(fight.hits), sum(h.damage for h in fight.hits))


def _score(hits: list[Hit]) -> float:
    return sum(h.damage + KILL_BONUS * h.killed for h in hits)


def smooth(values: np.ndarray) -> np.ndarray:
    """Average each column over time, with soft ends so that motion starts and stops gently."""
    half = SMOOTHING // 2
    window = np.hanning(SMOOTHING + 2)[1:-1]
    padded = np.pad(values, ((half, half), (0, 0)), mode="edge")
    return np.stack([np.convolve(column, window / window.sum(), "valid") for column in padded.T], axis=1)


def relative(points: np.ndarray, target: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Where points are when the camera looks at a ground target: right, up, and extra distance from it."""
    x, y = points[..., 0] - target[..., 0], points[..., 1] - target[..., 1]
    z = points[..., 2] - GROUND
    return x, y * math.sin(PITCH) + z * math.cos(PITCH), y * math.cos(PITCH) - z * math.sin(PITCH)


def plan_view(clip: Clip, aspect: float) -> tuple[np.ndarray, np.ndarray]:
    """The ground point to look at and the distance to look from, for every frame of the clip."""
    # Frames around the clip count too, so the camera is already moving when it starts
    frames = [[state.position for state in states.values()] for states in clip.fight.frames]
    # Units die, so repeat one where some are missing: that does not change the view
    most = max(map(len, frames))
    positions = np.array([points + points[:1] * (most - len(points)) for points in frames])
    targets = smooth((positions.min(axis=1) + positions.max(axis=1))[:, :2] / 2)
    right, up, away = relative(positions, targets[:, None])
    wide = (np.abs(right) + MARGIN) / (SLOPE * aspect) - away
    high = (np.abs(up) + MARGIN) / SLOPE - away
    needed = np.maximum(np.maximum(wide, high).max(axis=1), CLOSEST)
    # The highest need nearby, then its average, is never less than the need itself
    half = SMOOTHING // 2
    padded = np.pad(needed, half, mode="edge")
    highest = np.lib.stride_tricks.sliding_window_view(padded, SMOOTHING).max(axis=1)
    distances = smooth(highest[:, None])[:, 0]
    return targets[clip.first : clip.last + 1], distances[clip.first : clip.last + 1]


def plan_camera(targets, distances, aspect: float, rendered_aspect: float) -> tuple[np.ndarray, np.ndarray]:
    """The game camera that shows all of the wanted view: the same one, or further away near the walls."""
    cameras = np.clip(targets, CAMERA_MIN, CAMERA_MAX)
    ground = np.column_stack([targets, np.full(len(targets), GROUND)])
    right, up, away = relative(ground, cameras)
    wide = (np.abs(right) / SLOPE + distances * aspect) / rendered_aspect
    high = np.abs(up) / SLOPE + distances
    return cameras, np.maximum(wide, high) - away


class View:
    """Cuts the wanted view out of a rendered frame, and knows where things are in it."""

    def __init__(self, target, distance, camera, camera_distance, rendered, size):
        self.camera, self.camera_distance, self.rendered = camera, camera_distance, rendered
        self.size = size
        self.unit = size[1] / 2 / SLOPE / distance  # pixels per game unit
        x, y, depth = self._project(np.array([*target, GROUND]))
        self.scale = size[1] / rendered[1] * depth / distance
        self.offset = np.array(size) / 2 - self.scale * np.array([x, y])

    def _project(self, point):
        right, up, away = relative(point, self.camera)
        depth = self.camera_distance + away
        focal = self.rendered[1] / 2 / SLOPE
        return self.rendered[0] / 2 + focal * right / depth, self.rendered[1] / 2 - focal * up / depth, depth

    def crop(self, image: np.ndarray) -> np.ndarray:
        # Pixel centers are at half pixels
        x, y = self.offset + (self.scale - 1) / 2
        matrix = np.array([[self.scale, 0, x], [0, self.scale, y]])
        flags = cv2.INTER_CUBIC if self.scale > 0.6 else cv2.INTER_AREA
        return cv2.warpAffine(image, matrix, self.size, flags=flags, borderMode=cv2.BORDER_REPLICATE)

    def locate(self, point) -> np.ndarray:
        x, y, _ = self._project(point)
        return self.scale * np.array([x, y]) + self.offset


def draw_health(image: np.ndarray, view: View, fight: Fight, frame: int):
    """A bar over each unit: shield, then health. What a hit just took is red, with the damage next to it."""
    unit = min(view.size) / 720
    size = 1 if len(fight.owners) == 2 else 0.6  # smaller bars overlap less
    width, height = 110 * size * unit, 11 * size * unit
    for tag, state in fight.frames[frame].items():
        # Straight above the body on screen: a point at head height would lean outwards near the edges
        x, y = view.locate(np.array([*state.position[:2], GROUND + 0.8]))
        left, top = x - width / 2, y - 1.4 * view.unit - height
        recent = [h for h in fight.hits if h.tag == tag and 0 <= frame - h.frame < HURT_TIME]
        full = state.health_max + state.shield_max
        lost = sum(h.damage * (1 - (frame - h.frame) / HURT_TIME) for h in recent)
        _box(image, left - 2 * unit, top - 2 * unit, width + 4 * unit, height + 4 * unit, (0, 0, 0))
        _box(image, left, top, width, height, EMPTY)
        x = left
        for amount, color in ((state.health, HEALTH), (state.shield, SHIELD), (lost, HURT)):
            length = min(width * amount / full, left + width - x)
            _box(image, x, top, length, height, color)
            x += length
        _text(image, f"{math.ceil(state.total)}", left, top - 8 * unit, 0.6 * size**0.5 * unit, (255, 255, 255))
        if recent:
            damage = f"-{sum(h.damage for h in recent):.0f}"
            _text(image, damage, left + width + 8 * unit, top + height, 0.8 * size**0.5 * unit, HURT)


def draw_version(image: np.ndarray, label: str):
    """The project's version, in the bottom left corner."""
    height = image.shape[0]
    unit = min(image.shape[:2]) / 720
    _text(image, label, 16 * unit, height - 16 * unit, 0.7 * unit, (255, 255, 255))


def _box(image, x, y, width, height, color):
    if width > 0:
        corners = [(round(a * 16), round(b * 16)) for a, b in ((x, y), (x + width, y + height))]
        cv2.rectangle(image, *corners, color, cv2.FILLED, cv2.LINE_AA, shift=4)


def _text(image, text, x, y, scale, color):
    for ink, thickness in (((0, 0, 0), 5), (color, 2)):
        thickness = max(1, round(thickness * scale / 0.7))
        cv2.putText(image, text, (round(x), round(y)), cv2.FONT_HERSHEY_SIMPLEX, scale, ink, thickness, cv2.LINE_AA)


async def move_camera(controller, point, distance: float):
    move = sc_pb.ActionObserverCameraMove(distance=distance)
    move.world_pos.x, move.world_pos.y = point
    actions = [sc_pb.ObserverAction(camera_move=move)]
    await controller._execute(obs_action=sc_pb.RequestObserverAction(actions=actions))


async def render(controller, clip: Clip, now: int, size, rendered, label: str, reel: bool, out: Path) -> int:
    """Save one clip, starting from game frame `now`. Returns the game frame it ends on."""
    targets, distances = plan_view(clip, size[0] / size[1])
    cameras, camera_distances = plan_camera(targets, distances, size[0] / size[1], rendered[0] / rendered[1])
    start = clip.fight.start + clip.first
    await move_camera(controller, cameras[0], camera_distances[0])
    await step(controller, start - now - WARM_UP)
    for _ in range(min(WARM_UP, start - now)):
        await move_camera(controller, cameras[0], camera_distances[0])
        await step(controller)
        await observe(controller)

    width, height = size
    ffmpeg = subprocess.Popen(
        ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}"]
        + ["-r", str(REEL_FPS if reel else FPS), "-i", "-"]
        # Some sites refuse videos without a sound track
        + (["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-shortest", "-c:a", "aac"] if reel else [])
        + ["-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)],
        stdin=subprocess.PIPE,
    )
    for i, shot in enumerate(zip(targets, distances, cameras, camera_distances)):
        if i:
            await move_camera(controller, cameras[i], camera_distances[i])
            if clip.first + i < clip.fight.length:
                await step(controller)
        observation = await observe(controller)
        if observation is None:
            break
        pixels = observation.render_data.map.data
        if not pixels:
            raise RuntimeError("StarCraft II rendered nothing. Rebuild the Docker image to get its shaders.")
        view = View(*shot, rendered, size)
        image = view.crop(np.frombuffer(pixels, np.uint8).reshape(rendered[1], rendered[0], 3))
        draw_health(image, view, clip.fight, clip.first + i)
        draw_version(image, label)
        ffmpeg.stdin.write(image.tobytes())
    ffmpeg.stdin.close()
    if ffmpeg.wait():
        raise RuntimeError("ffmpeg failed")
    return clip.fight.start + min(clip.last, clip.fight.length - 1)


def render_size(clips: list[Clip], size: tuple[int, int]) -> tuple[int, int]:
    """The frame size, and shape, that gives the sharpest crops."""
    aspect, options = size[0] / size[1], []
    for shape in {aspect, 1.0, 16 / 9}:
        zoom = 1.0
        for clip in clips:
            targets, distances = plan_view(clip, aspect)
            _, camera_distances = plan_camera(targets, distances, aspect, shape)
            zoom = max(zoom, (camera_distances / distances).max())
        height = min(size[1] * zoom, math.sqrt(MAX_PIXELS / shape))
        options.append((height / zoom, -height * height * shape, shape, height))
    _, _, shape, height = max(options)  # sharpest, then smallest
    # The game pads rows to a multiple of 4 pixels
    return math.ceil(height * shape / 4) * 4, math.ceil(height / 4) * 4


def choose_clips(fights: list[Fight], args) -> list[Clip]:
    if args.fight:
        if not 1 <= args.fight <= len(fights):
            raise SystemExit(f"This replay has fights 1 to {len(fights)}")
        fights = [fights[args.fight - 1]]
    if args.full:
        clips = sorted(map(whole_fight, fights), key=lambda c: (c.fight.result == "won", c.score), reverse=True)
    else:
        clips = [clip for fight in fights for clip in find_action(fight, round(args.seconds * FPS))]
        clips.sort(key=lambda c: c.score, reverse=True)
    if not clips:
        raise SystemExit("No unit was hurt. Try --full to see whole fights.")
    clips = clips[: args.clips or (1 if args.full else 3)]
    return sorted(clips, key=lambda c: c.fight.start + c.first)  # in the order they happened


async def main(args):
    replay, label = find_replay(args.replay), version()
    print(f"Replay {replay}  MicroDRL {label}", flush=True)
    async with SC2Process(render=True) as controller:
        clips = choose_clips(await find_fights(controller, replay), args)
        out = args.out or replay.with_name(f"{replay.stem}_{'reel' if args.reel else 'clips'}")
        out.mkdir(parents=True, exist_ok=True)
        size = REEL_SIZE if args.reel else tuple(args.size)
        rendered = render_size(clips, size)
        await start_replay(controller, replay, rendered)
        now, names = 0, []
        for clip in clips:
            fight = clip.fight
            part = "full" if args.full else f"{clip.first / FPS:04.1f}s"
            name = f"fight_{fight.number:02d}_{part}_{fight.result.replace(' ', '_')}.mp4"
            now = await render(controller, clip, now, size, rendered, label, args.reel, out / name)
            names.append(name)
            shown = fight.frames[clip.first : clip.last + 1]
            x, y, _ = np.mean([state.position for states in shown for state in states.values()], axis=0)
            print(
                f"Saved {out / name}  {len(shown) / FPS:.1f} s  around ({x:.0f}, {y:.0f})  {clip.damage:.0f} damage",
                flush=True,
            )
    if len(names) > 1:
        join(names, out)


def join(names: list[str], out: Path):
    listing = out / "clips.txt"
    listing.write_text("".join(f"file '{name}'\n" for name in names))
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-i", str(listing), "-c", "copy"]
        + ["-movflags", "+faststart", str(out / "highlights.mp4")],
        check=True,
    )
    listing.unlink()
    print(f"Saved {out / 'highlights.mp4'}  all of them in a row")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("replay", nargs="?", help="a replay file or a run, default: the best replay of all runs")
    parser.add_argument("--full", action="store_true", help="whole fights instead of the best moments")
    parser.add_argument("--fight", type=int, help="only this fight, counting from 1")
    parser.add_argument("--clips", type=int, help="how many videos, default: 3, or 1 with --full")
    parser.add_argument("--seconds", type=float, default=10, help="longest clip, does not apply to --full")
    parser.add_argument("--reel", action="store_true", help="vertical video, 1080x1920")
    parser.add_argument("--size", type=int, nargs=2, default=(1280, 720), metavar=("WIDTH", "HEIGHT"))
    parser.add_argument("--out", type=Path, help="folder, default: NAME_clips or NAME_reel next to the replay")
    asyncio.run(main(parser.parse_args()))
