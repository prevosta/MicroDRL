"""Shared by all tests: made-up units and maps, so that no game is needed."""
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from s2clientprotocol import data_pb2, raw_pb2
from sc2.ids.unit_typeid import UnitTypeId

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import micro  # noqa: E402


def make_unit(unit_type: UnitTypeId, tag: int, x: float, y: float, alliance: int = micro.ENEMY, **fields):
    values = {"health": 50, "health_max": 60, "radius": 0.375, "display_type": raw_pb2.Visible} | fields
    unit = raw_pb2.Unit(unit_type=unit_type.value, tag=tag, alliance=alliance, **values)
    unit.pos.x, unit.pos.y = x, y
    return unit


def make_terrain(walkable: np.ndarray, height: np.ndarray | float = 10.0) -> micro.Terrain:
    """A map from arrays indexed [y, x]."""
    height = np.broadcast_to(height, walkable.shape)
    return micro.Terrain(SimpleNamespace(
        map_size=SimpleNamespace(x=walkable.shape[1], y=walkable.shape[0]),
        playable_area=SimpleNamespace(p0=SimpleNamespace(x=0, y=0), p1=SimpleNamespace(x=walkable.shape[1], y=walkable.shape[0])),
        pathing_grid=SimpleNamespace(data=np.packbits(walkable.astype(np.uint8)).tobytes()),
        terrain_height=SimpleNamespace(data=((height + 16) * 8).astype(np.uint8).tobytes()),
    ))


@pytest.fixture
def arena() -> micro.Terrain:
    """The flat ladder arena: walkable from (12, 16) to (60, 40)."""
    walkable = np.zeros((56, 72), dtype=bool)
    walkable[16:40, 12:60] = True
    return make_terrain(walkable)


@pytest.fixture
def unit_data() -> dict:
    """What Observer needs of the game's unit data. The numbers are only roughly right."""
    data = {}
    for unit_type, reach, damage in (
        (UnitTypeId.REAPER, 5, 4), (UnitTypeId.ZERGLING, 0.1, 5), (UnitTypeId.MARINE, 5, 6), (UnitTypeId.SCV, 0.1, 5),
    ):
        proto = data_pb2.UnitTypeData(unit_id=unit_type.value, movement_speed=3)
        proto.weapons.add(type=data_pb2.Weapon.Ground, damage=damage, attacks=1, range=reach, speed=0.7)
        data[unit_type.value] = SimpleNamespace(_proto=proto)
    return data
