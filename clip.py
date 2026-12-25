"""Make videos of the fights in a replay, with the game's own graphics.

python clip.py                               the best moments of the best replay of all runs
python clip.py --full                        its best fight, from start to end
python clip.py reaper-4 --full --fight 3     the third fight of the best replay of one run
python clip.py PATH.SC2Replay --clips 5      any replay
python clip.py --full --reel                 a vertical video for YouTube Shorts, Instagram or TikTok
python clip.py --full --explain              the same, showing what the model sees, thinks and decides

The best moments are those where units lose health. Hits close together make one clip, and the clips with the
most damage are kept, plus highlights.mp4 with all of them in a row. The view stays as close as it can with all
units in it, and shows their health. Raids count as fights, and show their net value. Needs no GPU or display.
"""
import argparse
import asyncio
import json
import math
import re
import subprocess
import zipfile
from dataclasses import dataclass, field, replace
from functools import partialmethod
from pathlib import Path

import aiohttp
import cv2
import mpyq
import numpy as np
from loguru import logger
from s2clientprotocol import raw_pb2
from s2clientprotocol import sc2api_pb2 as sc_pb
from sc2.client import Client
from sc2.ids.unit_typeid import UnitTypeId
from sc2.sc2process import SC2Process

from arena import without_rounds
from env import FIGHTS, HELD_OUT, LADDER_MAP, TRAINING_MAP, UPGRADES_MAP
from micro import WORKERS, Terrain, distance
from overlay import MIDDLE, ROOM, SCHEMES, Overlay
from raids import RAIDS, REAPER_COST
from thoughts import Mind, agreement, recall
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
# It refuses to look at points closer to the sides of the map than this. Rendering a wider view and cropping it does
# the rest.
CAMERA_INSET = np.array([12.0, 3.0])
MARGIN = 2.0  # game units to keep around the units
CLOSEST = 11.0  # nearest the view gets, in distance
MAX_PIXELS = 1920 * 1080  # largest rendered frame: larger ones are sharper, but need more memory

REEL_SIZE = (1080, 1920)
REEL_FPS = 24  # Instagram wants at least 23. Playing 7% faster is smoother than repeating frames.

SHIELD, HURT, EMPTY = (90, 170, 255), (255, 70, 60), (35, 35, 45)  # RGB
HEALTHY, WOUNDED, DYING = (60, 220, 60), (245, 210, 50), (235, 50, 40)  # above two thirds, above one third, below
BLOCK, MAX_BLOCKS = 10, 20  # health per block of a bar, and the most blocks
HURT_TIME = 20  # frames a hit stays visible
RUNS = Path("runs")
OURS, THEIRS = 1, 2  # player numbers
REAPER = UnitTypeId.REAPER.value
ENEMIES = {kind.value for group in (FIGHTS | HELD_OUT).values() for kind, _, _ in group}
ENEMIES |= {kind for raid in RAIDS.values() for kind in raid.unit_types()}
# On maps other than the arena, which hold more than one fight at a time
NEAR = 15.0  # enemies this close to our unit are in its fight
APART = 224  # frames without any of them near end the fight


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
    staged: bool  # in the arena, instead of somewhere on a larger map
    owners: dict[int, int] = field(default_factory=dict)  # player number by unit tag
    result: str = ""
    length: int = 0  # frames until it is over
    frames: list[dict[int, UnitState]] = field(default_factory=list)  # units by tag, every frame, then HOLD
    hits: list[Hit] = field(default_factory=list)
    history: list[tuple[list, list]] = field(default_factory=list)  # units and orders of every frame, for recall
    workers: set[int] = field(default_factory=set)  # tags of the enemies that are workers
    grid: bytes = b""  # the game's pathing grid, as town halls and mineral fields come and go
    overlay: Overlay | None = None

    @property
    def raid(self) -> bool:
        return bool(self.workers)

    def killed(self, frame: int) -> int:
        """Workers killed up to this frame."""
        return sum(h.killed and h.tag in self.workers and h.frame <= frame for h in self.hits)

    def net_value(self, frame: int) -> int:
        """What a raid was worth up to this frame, in workers."""
        lost = any(h.killed and self.owners[h.tag] == OURS and h.frame <= frame for h in self.hits)
        return self.killed(frame) - round(REAPER_COST) * lost


@dataclass
class Layout:
    """The video, and where the fight goes in it."""

    size: tuple[int, int]
    middle: float = 0.5  # height of the center of the fight, as a share of the video's
    room: float = 1.0  # height the units may use, as a share of the video's

    @property
    def aspect(self) -> float:
        return self.size[0] / self.size[1]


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


def describe_model(replay: Path, model: Path | None) -> list[str]:
    """What is known about the model that played: its run, algorithm, training so far and test wins."""
    facts = []
    if model:
        facts.append(next(p.name for p in model.resolve().parents if p.name not in ("best", "checkpoints")))
    elif replay.parent.name in ("best", "replays"):
        facts.append(replay.resolve().parent.parent.name)
    model = model or replay.with_suffix(".zip")  # only the best replays have theirs
    steps = re.match(r"step_(\d+)", replay.stem)
    if model.is_file():
        with zipfile.ZipFile(model) as archive:
            training = json.loads(archive.read("data"))
        # Passes over the collected fights, all rounds of training together
        facts += ["PPO", f"{training['num_timesteps']:,} decisions", f"{training['_n_updates']:,} epochs"]
    elif steps:
        facts += ["PPO", f"{int(steps[1]):,} decisions"]
    if wins := re.search(r"won_(\d+)_of_(\d+)", replay.stem):
        facts.append(f"won {wins[1]}/{wins[2]} test fights")
    return facts


def map_name(replay: Path) -> str:
    return Path(json.loads(mpyq.MPQArchive(str(replay)).read_file("replay.gamemetadata.json"))["MapName"]).stem


def map_of(replay: Path) -> bytes:
    """The map a replay was played on: it only opens on that one."""
    name = map_name(replay)
    if name in (TRAINING_MAP, UPGRADES_MAP):
        return without_rounds(LADDER_MAP, upgrades=name == UPGRADES_MAP)
    path = LADDER_MAP.with_name(f"{name}.SC2Map")
    if not path.is_file():
        raise SystemExit(f"{replay.name} was played on {name}. Put {path.name} in {path.parent.name}/ to open it.")
    return path.read_bytes()


async def start_replay(controller, replay: Path, size: tuple[int, int] | None = None):
    options = sc_pb.InterfaceOptions(raw=True)
    if size:
        options.render.resolution.x, options.render.resolution.y = size
        options.render.minimap_resolution.x = options.render.minimap_resolution.y = 64
    request = sc_pb.RequestStartReplay(
        replay_data=replay.read_bytes(),
        map_data=map_of(replay),
        observed_player_id=1,
        disable_fog=True,
        options=options,
    )
    response = await controller._execute(start_replay=request)
    if response.start_replay.HasField("error"):
        raise RuntimeError(f"Cannot open {replay.name}: {response.start_replay}")


async def observe(controller):
    """The current observation and the orders since the last one, or None when the replay is over."""
    response = await controller._execute(observation=sc_pb.RequestObservation())
    return None if response.observation.player_result else response.observation


async def step(controller, frames: int = 1):
    if frames > 0:
        await controller._execute(step=sc_pb.RequestStep(count=frames))


def _history(observation) -> tuple[list[bytes], list[bytes]]:
    """Packed, as raids are long and have many units. `explain` unpacks them."""
    kept = {REAPER, UnitTypeId.KD8CHARGE.value} | ENEMIES
    units = [u for u in observation.observation.raw_data.units if u.unit_type in kept]
    return [u.SerializeToString() for u in units], [
        a.SerializeToString() for a in observation.actions if a.HasField("action_raw")
    ]


def _fighters(units, everywhere: bool) -> dict:
    """Our Reapers and their enemies by tag: all of them in the arena, elsewhere only those near one of ours."""
    ours = [u for u in units if u.owner == OURS and u.unit_type == REAPER]
    theirs = [u for u in units if u.owner == THEIRS and u.unit_type in ENEMIES]
    if not everywhere:
        theirs = [e for e in theirs if any(distance(e, u) <= NEAR for u in ours)]
    return {u.tag: u for u in [*ours, *theirs]}


async def find_fights(controller, replay: Path) -> tuple[list[Fight], dict, Terrain]:
    """Play the replay without graphics and record every finished fight. Also returns the game's unit data and map.

    In the arena, a fight is everything between two stagings. On other maps, it starts when an enemy comes near one of
    our units, and also ends when they stay apart or the replay is over."""
    arena = "MicroAIArena" in map_name(replay)
    await start_replay(controller, replay)
    client = Client(controller._ws)  # its data is not available once the replay is over
    unit_data = (await client.get_game_data()).units
    await observe(controller)  # the pathing grid is only complete after an observation
    terrain = Terrain((await client.get_game_info())._proto.start_raw)
    fights, fight, seen = [], None, set()

    def finish(result: str, length: int):
        fight.result = f"net value {fight.net_value(length)}" if fight.raid else result
        # The next fight can start right away, so stay on the last frame instead of playing on
        fight.length = length
        fight.frames = fight.frames[:length] + [fight.frames[length - 1]] * HOLD
        fight.history = fight.history[:length]
        fight.hits = [h for h in fight.hits if h.frame < length]
        fights.append(fight)

    while True:
        await step(controller)
        observation = await observe(controller)
        if observation is None:
            if fight and not arena:
                finish("open", len(fight.frames))
            return fights, unit_data, terrain
        raw = observation.observation.raw_data
        here = {u.tag: u for u in raw.units}
        units = _fighters(raw.units, arena)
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
                states[tag] = _state(here[tag]) if tag in here else before
                if tag in died and not removed:
                    states[tag] = replace(before, health=0, shield=0)
                    deaths[tag] = now
                if states[tag].total < before.total:
                    damage = before.total - states[tag].total
                    fight.hits.append(Hit(now, tag, damage, tag in died))
            # Defenders of a raid arrive one by one
            late = {} if removed else {t: u for t, u in units.items() if t not in fight.owners and t not in seen}
            states |= {tag: _state(u) for tag, u in late.items()}
            _join(fight, late)
            alive |= late.keys()
            seen |= late.keys() if arena else set()
            fight.frames.append(states)
            fight.history.append(_history(observation))
            if any(u.owner == THEIRS for u in units.values()):
                met = now
            sides = {fight.owners[tag] for tag in alive}
            if len(sides) < 2:
                finish("time up" if removed else "won" if OURS in sides else "lost", now + 1)
                fight = None
            elif not arena and now - met > APART:
                finish("apart", met + MAX_GAP)
                fight = None
        fresh = {tag: u for tag, u in units.items() if tag not in seen}
        if not fight and {u.owner for u in fresh.values()} == {OURS, THEIRS}:
            fight = Fight(len(fights) + 1, observation.observation.game_loop, arena)
            _join(fight, fresh)
            fight.grid = (await client.get_game_info())._proto.start_raw.pathing_grid.data
            fight.frames.append({tag: _state(u) for tag, u in fresh.items()})
            fight.history.append(_history(observation))
            seen |= fresh.keys() if arena else set()
            alive, deaths, met = set(fresh), {}, 0  # deaths: frame of the fight, by tag. met: last frame near an enemy


def _join(fight: Fight, units: dict):
    fight.owners |= {tag: u.owner for tag, u in units.items()}
    fight.workers |= {tag for tag, u in units.items() if u.owner == THEIRS and u.unit_type in WORKERS}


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


class Ground:
    """What the game's camera needs to know about a map."""

    def __init__(self, terrain: Terrain):
        rows, columns = np.nonzero(terrain.inside)
        low, high = np.array([columns.min(), rows.min()]), np.array([columns.max(), rows.max()]) + 1
        self.lowest, self.highest = low + CAMERA_INSET, high - CAMERA_INSET
        self.terrain = terrain
        # The game's camera rises before it gets to a cliff. Measured on a ladder map: it follows the highest ground
        # nearby, blurred
        self.smooth = cv2.GaussianBlur(cv2.dilate(terrain.height, np.ones((5, 5))), (0, 0), 2.5)

    def under(self, points: np.ndarray) -> np.ndarray:
        """Points as [x, y], with the height that the camera has when it looks at them."""
        x, y = (points - 0.5).astype(np.float32).T  # the heights are those of the centers of cells
        return np.hstack([points, cv2.remap(self.smooth, x, y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)])


def relative(points: np.ndarray, target: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Where points are when the camera looks at a target on the ground: right, up, and extra distance from it."""
    x, y, z = np.moveaxis(points - target, -1, 0)
    return x, y * math.sin(PITCH) + z * math.cos(PITCH), y * math.cos(PITCH) - z * math.sin(PITCH)


def _in_view(fight: Fight, states: dict[int, UnitState]) -> list[np.ndarray]:
    """Where the units are that the view follows: on large maps, some can be far from the fight."""
    ours = [state.position for tag, state in states.items() if fight.owners[tag] == OURS]
    everything = [state.position for state in states.values()]
    if fight.staged or not ours:
        return everything
    return [p for p in everything if any(math.dist(p[:2], o[:2]) <= NEAR for o in ours)]


def plan_view(clip: Clip, layout: Layout, ground: Ground) -> tuple[np.ndarray, np.ndarray]:
    """The ground point to look at and the distance to look from, for every frame of the clip."""
    # Frames around the clip count too, so the camera is already moving when it starts
    frames = [_in_view(clip.fight, states) for states in clip.fight.frames]
    # Units die, so repeat one where some are missing: that does not change the view
    most = max(map(len, frames))
    positions = np.array([points + points[:1] * (most - len(points)) for points in frames])
    targets = ground.under(smooth((positions.min(axis=1) + positions.max(axis=1))[:, :2] / 2))
    right, up, away = relative(positions, targets[:, None])
    wide = (np.abs(right) + MARGIN) / (SLOPE * layout.aspect) - away
    high = (np.abs(up) + MARGIN) / (SLOPE * layout.room) - away
    needed = np.maximum(np.maximum(wide, high).max(axis=1), CLOSEST)
    # The highest need nearby, then its average, is never less than the need itself
    half = SMOOTHING // 2
    padded = np.pad(needed, half, mode="edge")
    highest = np.lib.stride_tricks.sliding_window_view(padded, SMOOTHING).max(axis=1)
    distances = smooth(highest[:, None])[:, 0]
    return targets[clip.first : clip.last + 1], distances[clip.first : clip.last + 1]


def plan_camera(targets, distances, layout: Layout, ground: Ground, rendered_aspect: float) -> tuple[np.ndarray, np.ndarray]:
    """The game camera that shows all of the wanted view: the same one, or further away near the walls."""
    above, below = 2 * layout.middle, 2 * (1 - layout.middle)  # what to show around the targets, 1 is half the height
    centers = targets[:, :2] + np.outer(distances * (above - 1) * SLOPE / math.sin(PITCH), [0, 1])
    cameras = ground.under(np.clip(centers, ground.lowest, ground.highest))
    right, up, away = relative(targets, cameras)
    wide = (np.abs(right) / SLOPE + distances * layout.aspect) / rendered_aspect
    high = np.maximum(distances * above + up / SLOPE, distances * below - up / SLOPE)
    return cameras, np.maximum(wide, high) - away


class View:
    """Cuts the wanted view out of a rendered frame, and knows where things are in it."""

    def __init__(self, target, distance, camera, camera_distance, rendered, layout: Layout, ground: Ground):
        self.camera, self.camera_distance, self.rendered, self.ground = camera, camera_distance, rendered, ground
        self.size = size = layout.size
        self.unit = size[1] / 2 / SLOPE / distance  # pixels per game unit
        x, y, depth = self._project(target)
        self.scale = size[1] / rendered[1] * depth / distance
        self.offset = np.array(size) * [0.5, layout.middle] - self.scale * np.array([x, y])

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

    def locate(self, state: UnitState) -> np.ndarray:
        """The body of a unit. A point at head height would lean outwards near the edges."""
        return self._place(state.position + [0, 0, 0.8])

    def on_ground(self, x: float, y: float) -> np.ndarray:
        """A point on the map."""
        return self._place(np.array([x, y, self.ground.terrain.level(x, y)]))

    def _place(self, point: np.ndarray) -> np.ndarray:
        x, y, _ = self._project(point)
        return self.scale * np.array([x, y]) + self.offset


def draw_health(image: np.ndarray, view: View, fight: Fight, frame: int):
    """Bars like the game's own over each unit: shield above health, in blocks, and the damage of a fresh hit."""
    unit = min(view.size) / 720
    numbers = fight.overlay.numbers(frame) if fight.overlay else {}
    size = 1 if len(fight.owners) == 2 else 0.6  # smaller bars overlap less
    width, height, gap = 110 * size * unit, 9 * size**0.5 * unit, 1.5 * unit
    for tag, state in fight.frames[frame].items():
        x, y = view.locate(state)
        hurt = state.health < state.health_max or state.shield < state.shield_max
        bare = tag in fight.workers and not hurt  # a raid has too many workers to show the bars of all
        left, bottom = x - width / 2, y - 1.4 * view.unit
        share = state.health / state.health_max
        color = HEALTHY if share > 2 / 3 else WOUNDED if share > 1 / 3 else DYING
        top = bottom
        if bare:
            if tag in numbers:
                _text(image, str(numbers[tag]), x - 6 * unit, bottom, 0.5 * unit, (255, 255, 255))
            continue
        for amount, full, ink in ((state.health, state.health_max, color), (state.shield, state.shield_max, SHIELD)):
            if not full:
                continue
            top -= height + gap
            _box(image, left - gap, top - gap, width + 2 * gap, height + 2 * gap, (0, 0, 0))
            blocks = min(max(round(full / BLOCK), 1), MAX_BLOCKS)
            step = (width + gap) / blocks
            for i in range(blocks):
                filled = min(max(amount / full * blocks - i, 0), 1)
                _box(image, left + i * step, top, step - gap, height, EMPTY)
                if filled:
                    _box(image, left + i * step, top, (step - gap) * filled, height, ink)
        if tag in numbers:
            _text(image, str(numbers[tag]), left - 18 * unit, bottom, 0.5 * unit, (255, 255, 255))
        recent = [h for h in fight.hits if h.tag == tag and 0 <= frame - h.frame < HURT_TIME]
        if recent:
            damage = f"-{sum(h.damage for h in recent):.0f}"
            _text(image, damage, left + width + 8 * unit, bottom, 0.8 * size**0.5 * unit, HURT)


def draw_footer(image: np.ndarray, facts: list[str], score: str = ""):
    """The model and the project's version, in the bottom left corner, on as many lines as needed, and what a raid
    brought so far above them."""
    height, width = image.shape[:2]
    unit = min(height, width) / 720
    scale, margin = 0.6 * unit, 16 * unit
    lines = [facts[0]]
    for fact in facts[1:]:
        longer = f"{lines[-1]}  |  {fact}"
        if cv2.getTextSize(longer, cv2.FONT_HERSHEY_SIMPLEX, scale, 2)[0][0] <= width - 2 * margin:
            lines[-1] = longer
        else:
            lines.append(fact)
    if score:
        _text(image, score, margin, height - margin - (len(lines) + 0.2) * 28 * unit, 0.9 * unit, (255, 255, 255))
    for above, line in enumerate(reversed(lines)):
        _text(image, line, margin, height - margin - above * 28 * unit, scale, (255, 255, 255))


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
    move.world_pos.x, move.world_pos.y = point[:2]
    actions = [sc_pb.ObserverAction(camera_move=move)]
    await controller._execute(obs_action=sc_pb.RequestObserverAction(actions=actions))


async def render(
    controller, clip: Clip, now: int, layout: Layout, ground: Ground, rendered, facts: list[str], reel: bool, out: Path
) -> int:
    """Save one clip, starting from game frame `now`. Returns the game frame it ends on."""
    targets, distances = plan_view(clip, layout, ground)
    cameras, camera_distances = plan_camera(targets, distances, layout, ground, rendered[0] / rendered[1])
    start = clip.fight.start + clip.first
    await move_camera(controller, cameras[0], camera_distances[0])
    await step(controller, start - now - WARM_UP)
    for _ in range(min(WARM_UP, start - now)):
        await move_camera(controller, cameras[0], camera_distances[0])
        await step(controller)
        await observe(controller)

    width, height = layout.size
    ffmpeg = subprocess.Popen(
        ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}"]
        + ["-r", str(REEL_FPS if reel else FPS), "-i", "-"]
        # Some sites refuse videos without a sound track
        + (["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-shortest", "-c:a", "aac"] if reel else [])
        # Few threads and a short look ahead save memory
        + ["-c:v", "libx264", "-threads", "2", "-preset", "fast", "-rc-lookahead", "10", "-crf", "20"]
        + ["-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)],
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
        pixels = observation.observation.render_data.map.data
        if not pixels:
            raise RuntimeError("StarCraft II rendered nothing. Rebuild the Docker image to get its shaders.")
        view = View(*shot, rendered, layout, ground)
        image = view.crop(np.frombuffer(pixels, np.uint8).reshape(rendered[1], rendered[0], 3))
        frame = clip.first + i
        if clip.fight.overlay:
            units = clip.fight.frames[frame].items()
            clip.fight.overlay.draw(image, frame, {tag: view.locate(state) for tag, state in units}, view.on_ground)
        draw_health(image, view, clip.fight, frame)
        fight, score = clip.fight, ""
        if fight.raid:
            score = f"Workers killed {fight.killed(frame)}  |  net value {fight.net_value(frame)}"
        draw_footer(image, facts, score)
        ffmpeg.stdin.write(image.tobytes())
    ffmpeg.stdin.close()
    if ffmpeg.wait():
        raise RuntimeError("ffmpeg failed")
    return clip.fight.start + min(clip.last, clip.fight.length - 1)


def render_size(clips: list[Clip], layout: Layout, ground: Ground) -> tuple[int, int]:
    """The frame size, and shape, that gives the sharpest crops."""
    options = []
    for shape in {layout.aspect, 1.0, 16 / 9}:
        zoom = 1.0
        for clip in clips:
            targets, distances = plan_view(clip, layout, ground)
            _, camera_distances = plan_camera(targets, distances, layout, ground, shape)
            zoom = max(zoom, (camera_distances / distances).max())
        height = min(layout.size[1] * zoom, math.sqrt(MAX_PIXELS / shape))
        options.append((height / zoom, -height * height * shape, shape, height))
    _, _, shape, height = max(options)  # sharpest, then smallest
    # The game pads rows to a multiple of 4 pixels
    return math.ceil(height * shape / 4) * 4, math.ceil(height / 4) * 4


def _worth(clip: Clip) -> tuple:
    """Won fights and raids that brought something first, the best of them at the top."""
    fight = clip.fight
    value = fight.net_value(clip.last) if fight.raid else 0
    return value > 0 if fight.raid else fight.result == "won", value, clip.score


def choose_clips(fights: list[Fight], args) -> list[Clip]:
    if args.fight:
        if not 1 <= args.fight <= len(fights):
            raise SystemExit(f"This replay has fights 1 to {len(fights)}")
        fights = [fights[args.fight - 1]]
    if args.full:
        clips = sorted(map(whole_fight, fights), key=_worth, reverse=True)
    else:
        clips = [clip for fight in fights for clip in find_action(fight, round(args.seconds * FPS))]
        clips.sort(key=lambda c: c.score, reverse=True)
    if not clips:
        raise SystemExit("No unit was hurt. Try --full to see whole fights.")
    clips = clips[: args.clips or (1 if args.full else 3)]
    return sorted(clips, key=lambda c: c.fight.start + c.first)  # in the order they happened


def explain(fight: Fight, mind: Mind, unit_data: dict, terrain: Terrain, colors: str):
    """Recompute what the model thought during a fight, to draw it."""
    ours = [tag for tag, owner in fight.owners.items() if owner == OURS]
    if len(ours) > 1:
        raise SystemExit(f"Fight {fight.number} has {len(ours)} Reapers, but --explain works with one")
    history = [
        ([raw_pb2.Unit.FromString(u) for u in units], [sc_pb.Action.FromString(a) for a in actions])
        for units, actions in fight.history
    ]
    terrain.update(fight.grid)
    enemies = set(fight.owners) - {*ours}
    thoughts = recall(mind, unit_data, terrain, fight.start, history, ours[0], enemies, fight.raid and fight.staged)
    share = agreement(thoughts)
    print(f"Fight {fight.number}: {share:.0%} of {len(thoughts)} recomputed decisions match the replay's orders", flush=True)
    if share < 0.8:
        print("Warning: this is probably not the model that played", flush=True)
    fight.overlay = Overlay(mind, thoughts, ours[0], colors)


async def main(args):
    replay = find_replay(args.replay)
    mind = Mind(args.model or replay.with_suffix(".zip")) if args.explain else None
    layout = Layout(REEL_SIZE if args.reel else tuple(args.size))
    if mind:
        layout = Layout(REEL_SIZE, MIDDLE, ROOM)
    facts = [*describe_model(replay, args.model), f"MicroDRL {version()}"]
    print(f"Replay {replay}\n{' | '.join(facts)}", flush=True)
    # A game for each step: rendering in the one that searched the replay takes much more memory
    async with SC2Process() as controller:
        fights, unit_data, terrain = await find_fights(controller, replay)
    clips = choose_clips(fights, args)
    if mind:
        for fight in {c.fight.number: c.fight for c in clips}.values():
            explain(fight, mind, unit_data, terrain, args.colors)
    async with SC2Process(render=True) as controller:
        out = args.out or replay.with_name(f"{replay.stem}_{'reel' if args.reel else 'clips'}")
        out.mkdir(parents=True, exist_ok=True)
        ground = Ground(terrain)
        rendered = render_size(clips, layout, ground)
        await start_replay(controller, replay, rendered)
        now, names = 0, []
        for clip in clips:
            fight = clip.fight
            part = "full" if args.full else f"{clip.first / FPS:04.1f}s"
            name = f"{'raid' if fight.raid else 'fight'}_{fight.number:02d}_{part}_{fight.result.replace(' ', '_')}.mp4"
            now = await render(controller, clip, now, layout, ground, rendered, facts, args.reel, out / name)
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
    parser.add_argument("--explain", action="store_true", help="vertical, with what the model sees, thinks and decides")
    parser.add_argument("--colors", choices=SCHEMES, default="original", help="of --explain")
    parser.add_argument("--model", type=lambda path: Path(path.replace("\\", "/")), help="the model that played, default: the one next to the replay")
    parser.add_argument("--size", type=int, nargs=2, default=(1280, 720), metavar=("WIDTH", "HEIGHT"))
    parser.add_argument("--out", type=Path, help="folder, default: NAME_clips or NAME_reel next to the replay")
    options = parser.parse_args()
    options.reel |= options.explain
    asyncio.run(main(options))
