"""Opens replays, and finds the fights between two armies in them."""
import json
import math
from dataclasses import dataclass, field
from pathlib import Path

import mpyq
import numpy as np
from s2clientprotocol import sc2api_pb2 as sc_pb
from sc2.client import Client
from sc2.data import Attribute
from sc2.ids.unit_typeid import UnitTypeId

from camera import Ground
from results import kept_maps

ROOT = Path(__file__).resolve().parent
MAP_FOLDERS = (ROOT / "maps", ROOT / "runs/ladder/maps")
PLAYERS = (1, 2)
WORKERS = {UnitTypeId.SCV.value, UnitTypeId.DRONE.value, UnitTypeId.PROBE.value, UnitTypeId.MULE.value}
HURT_TIME = 20  # frames a hit stays visible
HOLD = 33  # frames the video stays on the end of a fight


@dataclass
class UnitState:
    owner: int
    value: float  # minerals and gas
    position: np.ndarray  # x, y, z
    radius: float
    health: float
    shield: float
    health_max: float
    shield_max: float
    hit: float = 0  # what it lost in the last HURT_TIME frames

    @property
    def total(self) -> float:
        return self.health + self.shield

    @property
    def hurt(self) -> bool:
        return self.total < self.health_max + self.shield_max


@dataclass
class Fight:
    number: int
    start: int  # game frame
    frames: list[dict[int, UnitState]] = field(default_factory=list)  # the units in sight by tag, for every game frame
    armies: list[dict[int, tuple[float, int]]] = field(default_factory=list)  # by player: value and units still alive
    # The buildings in sight that were damaged since the start, by tag, for every game frame. They are no part of an army
    buildings: list[dict[int, UnitState]] = field(default_factory=list)
    winner: int | None = None  # the player whose army is left, None if both are

    def result(self, player: int) -> str:
        return "undecided" if self.winner is None else "won" if self.winner == player else "lost"


class Fights:
    """Follows a game frame by frame. A fight goes from when both players get an army until one army is dead, or until
    everything is removed or the game is over. Units that arrive in the meantime join it."""

    def __init__(self, values: dict[int, float], structures: set[int] = frozenset()):
        """values: minerals and gas of every unit type that counts as part of an army. structures: the building types."""
        self.values, self.structures = values, structures
        self.finished: list[Fight] = []
        self.fight = None
        self.seen = set()  # units that already were in a fight

    def update(self, frame: int, units: list, dead: set[int]):
        """units, dead: the raw units of this game frame, and the tags of those that died since the last one."""
        here = {
            u.tag: u for u in units if u.owner in PLAYERS and u.unit_type in self.values and not u.is_hallucination
        }
        buildings = {u.tag: u for u in units if u.owner in PLAYERS and u.unit_type in self.structures}
        if self.fight:
            self._go_on(here, buildings, dead)
        fresh = {tag: u.owner for tag, u in here.items() if tag not in self.seen}
        if self.fight:
            self.alive |= fresh  # an army can appear bit by bit, or get reinforcements
            self.seen |= fresh.keys()
        elif set(fresh.values()) == {*PLAYERS}:
            self.fight = Fight(len(self.finished) + 1, frame)
            self.alive, self.hits = fresh, {}  # hits: (count of the frame, damage) by tag
            self.worth, self.lives = {}, {}  # lives: of the buildings, in the last frame
            self.seen |= fresh.keys()
        if self.fight:
            self._record(here, buildings)

    def finish(self):
        """The game is over."""
        if self.fight:
            self.finished.append(self.fight)
            self.fight = None

    def _go_on(self, here: dict, buildings: dict, dead: set[int]):
        left = {tag: owner for tag, owner in self.alive.items() if tag not in dead}
        # Both armies vanish at once, dead or not, when a fight is stopped. Units inside others are out of sight too
        if not left or not here.keys() & left.keys():
            self.finish()
            return
        self.alive = left
        if len(set(left.values())) == 1:
            self.fight.winner = next(iter(left.values()))
            self._record(here, buildings)
            self.finish()

    def _record(self, here: dict, buildings: dict):
        fight = self.fight
        before = {tag: state.total for tag, state in fight.frames[-1].items()} if fight.frames else {}
        states = {}
        for tag in self.alive.keys() & here.keys():
            states[tag] = self._state(here[tag], self.values[here[tag].unit_type], before.get(tag))
            self.worth[tag] = states[tag].value
        damaged = {tag: self._state(u, 0, self.lives.get(tag)) for tag, u in buildings.items()}
        self.lives = {tag: state.total for tag, state in damaged.items()}
        fight.frames.append(states)
        fight.buildings.append({tag: state for tag, state in damaged.items() if tag in self.hits})
        armies = {player: [self.worth[tag] for tag, owner in self.alive.items() if owner == player] for player in PLAYERS}
        fight.armies.append({player: (sum(worth), len(worth)) for player, worth in armies.items()})

    def _state(self, u, value: float, before: float | None) -> UnitState:
        """before: the health and shield it had in the last frame, None if it was not in sight."""
        now = len(self.fight.frames)
        state = UnitState(
            u.owner, value, np.array([u.pos.x, u.pos.y, u.pos.z]), u.radius, u.health, u.shield, u.health_max, u.shield_max
        )
        if before is not None and state.total < before:
            self.hits.setdefault(u.tag, []).append((now, before - state.total))
        state.hit = sum(damage for frame, damage in self.hits.get(u.tag, ()) if now - frame < HURT_TIME)
        return state


def army_values(unit_data: dict) -> dict[int, float]:
    """Minerals and gas of every type of unit that fights: those that take supply, without workers.

    unit_data: the `units` of python-sc2's GameData."""
    values = {}
    for unit_type, data in unit_data.items():
        proto = data._proto
        if proto.food_required > 0 and unit_type not in WORKERS and Attribute.Structure.value not in proto.attributes:
            values[unit_type] = float(proto.mineral_cost + proto.vespene_cost)
    return values


def structures(unit_data: dict) -> set[int]:
    """The types of units that are buildings. unit_data: as above."""
    return {kind for kind, data in unit_data.items() if Attribute.Structure.value in data._proto.attributes}


def map_of(replay: Path) -> bytes:
    """The map a replay was played on: it only opens on that one, byte for byte."""
    details = json.loads(mpyq.MPQArchive(str(replay)).read_file("replay.gamemetadata.json"))
    name = Path(details["MapName"]).stem
    version = replay.with_suffix(".map.txt")  # of the map, where one copy is kept for many replays
    kept = [kept_maps(replay) / version.read_text().strip()] if version.is_file() else []
    for folder in (*kept, replay.parent, *MAP_FOLDERS):  # older replays have their map next to them
        path = folder / f"{name}.SC2Map"
        if path.is_file():
            return path.read_bytes()
    raise SystemExit(f"{replay.name} was played on {name}. Put {name}.SC2Map in maps/ or next to it.")


async def start_replay(controller, replay: Path, size: tuple[int, int] | None = None):
    """size: of the pictures, None for a replay without graphics."""
    options = sc_pb.InterfaceOptions(raw=True)
    if size:
        options.render.resolution.x, options.render.resolution.y = size
        options.render.minimap_resolution.x = options.render.minimap_resolution.y = 64
    request = sc_pb.RequestStartReplay(  # player 0 sees all. As player 1, disable_fog does not show what a hidden map hid
        replay_data=replay.read_bytes(), map_data=map_of(replay), observed_player_id=0, disable_fog=True, options=options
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


async def find_fights(controller, replay: Path, start: int = 0, end: float = math.inf) -> tuple[list[Fight], Ground]:
    """Play a replay without graphics, and return its fights and its map. start, end: only look at these game frames."""
    await start_replay(controller, replay)
    client = Client(controller._ws)  # its data is not available once the replay is over
    unit_data = (await client.get_game_data()).units
    fights = Fights(army_values(unit_data), structures(unit_data))
    ground = Ground((await client.get_game_info())._proto.start_raw)
    await step(controller, start)
    while (observation := await observe(controller)) is not None and observation.game_loop <= end:
        raw = observation.raw_data
        fights.update(observation.game_loop, raw.units, set(raw.event.dead_units))
        await step(controller)
    fights.finish()
    return fights.finished, ground
