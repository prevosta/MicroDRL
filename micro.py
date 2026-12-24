"""Observation and action code shared by training (env.py) and the ladder bot (bot.py).

Everything here works on raw s2clientprotocol units, so both sides see the same numbers.
"""
import math

import numpy as np
from s2clientprotocol import query_pb2, raw_pb2, sc2api_pb2
from sc2.data import Attribute
from sc2.ids.ability_id import AbilityId

GAME_STEP = 4  # game frames per decision
N_ENEMIES = 3
OWN_SIZE, ENEMY_SIZE = 7, 6  # numbers describing our unit, and each enemy
OBS_SIZE = OWN_SIZE + ENEMY_SIZE * N_ENEMIES
LEFT, BOTTOM, RIGHT, TOP = 12, 16, 60, 40  # walls of the arena, the same on both micro ladder maps

KEEP, MOVE, ATTACK, GRENADE = 0, 1, 9, 10  # KEEP sends no new order, MOVE covers 1-8, one per direction
N_ACTIONS = 11
MOVE_DISTANCE = 3.0
GRENADE_RANGE = 5.0

SELF, ENEMY = 1, 4  # raw_pb2.Alliance


def structure_types(game_data) -> set[int]:
    return {
        type_id
        for type_id, data in game_data.units.items()
        if Attribute.Structure.value in data._proto.attributes
    }


def distance(a, b) -> float:
    return math.hypot(a.pos.x - b.pos.x, a.pos.y - b.pos.y)


def nearest_enemies(unit, units, structures: set[int]) -> list:
    """Visible ground enemies, closest first."""
    enemies = [
        u
        for u in units
        if u.alliance == ENEMY
        and u.display_type == raw_pb2.Visible
        and u.unit_type not in structures
        and not u.is_flying
    ]
    return sorted(enemies, key=lambda e: distance(unit, e))


def observe(unit, enemies: list, grenade_ready: bool) -> np.ndarray:
    obs = np.zeros(OBS_SIZE, dtype=np.float32)
    obs[:OWN_SIZE] = (
        unit.health / unit.health_max,
        unit.weapon_cooldown / 20,
        grenade_ready,
        (unit.pos.x - LEFT) / 10,
        (RIGHT - unit.pos.x) / 10,
        (unit.pos.y - BOTTOM) / 10,
        (TOP - unit.pos.y) / 10,
    )
    for i, e in enumerate(enemies[:N_ENEMIES]):
        start = OWN_SIZE + ENEMY_SIZE * i
        obs[start : start + ENEMY_SIZE] = (
            1,
            (e.pos.x - unit.pos.x) / 10,
            (e.pos.y - unit.pos.y) / 10,
            distance(unit, e) / 10,
            e.health / 100,
            e.shield / 100,
        )
    return np.clip(obs, -5, 5)


def command(action: int, unit, enemies: list, grenade_ready: bool):
    """Turn a policy action into a raw unit command. KEEP and illegal actions return None."""
    cmd = raw_pb2.ActionRawUnitCommand(unit_tags=[unit.tag])
    if MOVE <= action < MOVE + 8:
        angle = (action - MOVE) * math.pi / 4
        cmd.ability_id = AbilityId.MOVE_MOVE.value
        cmd.target_world_space_pos.x = unit.pos.x + MOVE_DISTANCE * math.cos(angle)
        cmd.target_world_space_pos.y = unit.pos.y + MOVE_DISTANCE * math.sin(angle)
    elif action == ATTACK and enemies:
        cmd.ability_id = AbilityId.ATTACK_ATTACK.value
        cmd.target_unit_tag = enemies[0].tag
    elif action == GRENADE and enemies and grenade_ready and distance(unit, enemies[0]) <= GRENADE_RANGE:
        cmd.ability_id = AbilityId.KD8CHARGE_KD8CHARGE.value
        cmd.target_world_space_pos.x = enemies[0].pos.x
        cmd.target_world_space_pos.y = enemies[0].pos.y
    else:
        return None
    return cmd


async def grenades_ready(client, tags: list[int]) -> set[int]:
    """Tags of the units that can throw a grenade now."""
    if not tags:
        return set()
    query = query_pb2.RequestQuery(
        abilities=[query_pb2.RequestQueryAvailableAbilities(unit_tag=t) for t in tags]
    )
    result = await client._execute(query=query)
    return {
        r.unit_tag
        for r in result.query.abilities
        if any(a.ability_id == AbilityId.KD8CHARGE_KD8CHARGE.value for a in r.abilities)
    }


async def send(client, commands: list) -> list[int]:
    """Send raw commands, skipping None. Returns SC2 result codes (1 is success)."""
    actions = [
        sc2api_pb2.Action(action_raw=raw_pb2.ActionRaw(unit_command=c)) for c in commands if c is not None
    ]
    if not actions:
        return []
    result = await client._execute(action=sc2api_pb2.RequestAction(actions=actions))
    return list(result.action.result)
