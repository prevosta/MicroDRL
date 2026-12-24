"""Observation and action code shared by training (env.py) and the ladder bot (bot.py).

Everything here works on raw s2clientprotocol units, so both sides see the same numbers.
"""
import math

import numpy as np
from s2clientprotocol import data_pb2, query_pb2, raw_pb2, sc2api_pb2
from sc2.data import Attribute
from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId

GAME_STEP = 4  # game frames per decision
N_ENEMIES = 7  # enemy slots, nearest first
LEFT, BOTTOM, RIGHT, TOP = 12, 16, 60, 40  # walls of the arena, the same on both micro ladder maps

# KEEP sends no new order, MOVE covers 1-8, one per direction. ATTACK covers one per enemy slot, so ATTACK itself
# is the nearest enemy. Grenades go to where the nearest enemy is, to where it will be when they explode, or to our
# feet.
KEEP, MOVE, ATTACK = 0, 1, 9
GRENADE, GRENADE_AHEAD, GRENADE_HERE = (ATTACK + N_ENEMIES + i for i in range(3))
N_ACTIONS = GRENADE_HERE + 1
# Training can leave out an action group to measure what it is worth
ACTION_GROUPS = {"targets": range(ATTACK + 1, GRENADE), "throws": (GRENADE_AHEAD, GRENADE_HERE)}
MOVE_DISTANCE = 3.0
GRENADE_RANGE = 5.0
GRENADE_COOLDOWN, GRENADE_LIFE = 320, 24  # game frames, measured
GRENADE_DELAY = 34  # game frames from the order to the explosion, measured
FRAMES_PER_SECOND = 16  # the game's unit data counts in these seconds

# What the policy sees: every input by name, with its input group. Training can hide an input group to measure what it
# is worth; inputs without one are always there.
OWN_INPUTS = {
    "health": "health",
    "cooldown": None,
    "grenade_ready": None,
    "wall_left": "walls",
    "wall_right": "walls",
    "wall_bottom": "walls",
    "wall_top": "walls",
    "grenade_wait": "own",  # share of the grenade cooldown still to go
    "attacking": "own",  # the current order, which KEEP continues
    "order_x": "own",
    "order_y": "own",
    "live_grenade": "grenade",  # the nearest one of our side
    "live_grenade_x": "grenade",
    "live_grenade_y": "grenade",
    "live_grenade_time": "grenade",  # share of its life left before it explodes
}
ENEMY_INPUTS = {
    "present": None,
    "x": None,
    "y": None,
    "distance": None,
    "health": "health",
    "shield": "health",
    "reach": "type",  # how far apart both centers can be for it to hit us
    "speed": "type",
    "damage": "type",
    "period": "type",  # time between its attacks
    "armor": "type",
    "velocity_x": "velocity",
    "velocity_y": "velocity",
    "reload": "reload",  # estimated time until it can hit us again
    "targeted": "own",  # our current order is to attack it
}
INPUT_GROUPS = sorted({g for g in [*OWN_INPUTS.values(), *ENEMY_INPUTS.values()] if g})
OWN_SIZE, ENEMY_SIZE = len(OWN_INPUTS), len(ENEMY_INPUTS)
OBS_SIZE = OWN_SIZE + ENEMY_SIZE * N_ENEMIES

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
        and u.unit_type != UnitTypeId.KD8CHARGE.value
        and not u.is_flying
    ]
    return sorted(enemies, key=lambda e: distance(unit, e))


def own_grenades(units) -> list:
    return [u for u in units if u.alliance == SELF and u.unit_type == UnitTypeId.KD8CHARGE.value]


def visible_inputs(hidden_groups=()) -> np.ndarray:
    """1 for every input to keep, 0 for those in a hidden input group."""
    unknown = set(hidden_groups) - set(INPUT_GROUPS)
    if unknown:
        raise ValueError(f"Unknown input groups {sorted(unknown)}, choose from {INPUT_GROUPS}")
    groups = [*OWN_INPUTS.values(), *list(ENEMY_INPUTS.values()) * N_ENEMIES]
    return np.array([g not in hidden_groups for g in groups], dtype=np.float32)


def available_actions(hidden_groups=()) -> list[int]:
    """The actions that are left without those of the hidden action groups."""
    hidden = {action for group in hidden_groups for action in ACTION_GROUPS[group]}
    return [action for action in range(N_ACTIONS) if action not in hidden]


class Observer:
    """Builds the observations of one of our units, and remembers what they need from earlier frames."""

    def __init__(self, unit_data: dict):
        """unit_data: the `units` of python-sc2's GameData."""
        self.unit_data = unit_data
        self.frame = None  # of the previous observation
        self.life = 0.0
        self.positions = {}  # of the enemies in the previous observation
        self.velocities = {}  # of the enemies now, in distance per second
        self.last_hits = {}  # frame at which each enemy last hit us
        self.grenades = {}  # frame at which each live grenade was first seen
        self.thrown = None  # frame at which our grenade went on cooldown

    def observe(self, unit, enemies: list, grenades: list, grenade_ready: bool, frame: int) -> np.ndarray:
        """`enemies` are sorted nearest first, `frame` is the game loop."""
        stats = {e.tag: self._stats(unit, e) for e in enemies}
        self._find_attackers(unit, enemies, stats, frame)
        self.velocities = {e.tag: self._velocity(e, frame) for e in enemies}
        self.thrown = None if grenade_ready else frame if self.thrown is None else self.thrown
        self.grenades = {g.tag: self.grenades.get(g.tag, frame) for g in grenades}

        values = [*self._own(unit, grenade_ready, frame), *self._live_grenade(unit, grenades, frame)]
        for e in enemies[:N_ENEMIES]:
            values += self._enemy(unit, e, stats[e.tag], frame)
        obs = np.zeros(OBS_SIZE, dtype=np.float32)
        obs[: len(values)] = values

        self.frame, self.life = frame, unit.health + unit.shield
        self.positions = {e.tag: (e.pos.x, e.pos.y) for e in enemies}
        return np.clip(obs, -5, 5)

    def _own(self, unit, grenade_ready: bool, frame: int) -> tuple:
        attacking, order_x, order_y = 0, 0.0, 0.0
        if unit.orders:
            order = unit.orders[0]
            if order.HasField("target_unit_tag"):
                attacking = 1
            elif order.HasField("target_world_space_pos"):
                order_x = (order.target_world_space_pos.x - unit.pos.x) / MOVE_DISTANCE
                order_y = (order.target_world_space_pos.y - unit.pos.y) / MOVE_DISTANCE
        return (
            unit.health / unit.health_max,
            unit.weapon_cooldown / 20,
            grenade_ready,
            (unit.pos.x - LEFT) / 10,
            (RIGHT - unit.pos.x) / 10,
            (unit.pos.y - BOTTOM) / 10,
            (TOP - unit.pos.y) / 10,
            0 if grenade_ready else max(1 - (frame - self.thrown) / GRENADE_COOLDOWN, 0),
            attacking,
            order_x,
            order_y,
        )

    def _live_grenade(self, unit, grenades: list, frame: int) -> tuple:
        if not grenades:
            return 0, 0, 0, 0
        g = min(grenades, key=lambda g: distance(unit, g))
        age = frame - self.grenades[g.tag]
        return 1, (g.pos.x - unit.pos.x) / 10, (g.pos.y - unit.pos.y) / 10, max(1 - age / GRENADE_LIFE, 0)

    def _velocity(self, e, frame: int) -> tuple[float, float]:
        if e.tag not in self.positions or frame <= self.frame:
            return 0.0, 0.0
        x, y = self.positions[e.tag]
        seconds = (frame - self.frame) / FRAMES_PER_SECOND
        return (e.pos.x - x) / seconds, (e.pos.y - y) / seconds

    def _enemy(self, unit, e, stats: tuple, frame: int) -> tuple:
        reach, speed, damage, period, armor = stats
        velocity_x, velocity_y = self.velocities[e.tag]
        reload = max(self.last_hits[e.tag] + period - frame, 0) if e.tag in self.last_hits else 0
        return (
            1,
            (e.pos.x - unit.pos.x) / 10,
            (e.pos.y - unit.pos.y) / 10,
            distance(unit, e) / 10,
            e.health / 100,
            e.shield / 100,
            reach / 10,
            speed / 5,
            damage / 20,
            period / 20,
            armor / 5,
            velocity_x / 5,
            velocity_y / 5,
            reload / 20,
            bool(unit.orders) and unit.orders[0].target_unit_tag == e.tag,
        )

    def _stats(self, unit, e) -> tuple:
        """Reach, speed, damage of a full attack on our unit, frames between attacks, and armor.

        Weapon and armor upgrades count, at 1 per level as for all units trained on. The game does not tell about
        others, such as Zergling speed: those only show in the velocity."""
        data = self.unit_data[e.unit_type]._proto
        ours = self.unit_data[unit.unit_type]._proto

        def damage(weapon) -> float:
            bonus = sum(b.bonus for b in weapon.damage_bonus if b.attribute in ours.attributes)
            armor = ours.armor + unit.armor_upgrade_level
            return max(weapon.damage + e.attack_upgrade_level + bonus - armor, 0.5) * weapon.attacks

        armor = data.armor + e.armor_upgrade_level
        weapons = [w for w in data.weapons if w.type != data_pb2.Weapon.Air]
        if not weapons:
            return 0.0, data.movement_speed, 0.0, 0.0, armor
        best = max(weapons, key=damage)
        reach = best.range + unit.radius + e.radius
        return reach, data.movement_speed, damage(best), best.speed * FRAMES_PER_SECOND, armor

    def _find_attackers(self, unit, enemies: list, stats: dict, frame: int):
        """The game hides who hit us, so blame the nearest enemies that were able to."""
        lost = self.life - unit.health - unit.shield if self.frame is not None else 0
        for e in enemies:
            if lost <= 0:
                break
            reach, _, damage, period, _ = stats[e.tag]
            # Attacks of several strikes land over a few frames: later strikes are part of the same attack
            ready = frame - self.last_hits.get(e.tag, -math.inf) > period / 2
            # Both units may have moved apart since the hit
            if damage and ready and distance(unit, e) <= reach + 1:
                self.last_hits[e.tag] = frame
                lost -= damage


def command(action: int, unit, enemies: list, grenade_ready: bool, velocities: dict):
    """Turn a policy action into a raw unit command. KEEP and illegal actions return None.

    `enemies` are sorted nearest first, `velocities` are those of the unit's Observer."""
    cmd = raw_pb2.ActionRawUnitCommand(unit_tags=[unit.tag])
    if MOVE <= action < MOVE + 8:
        angle = (action - MOVE) * math.pi / 4
        cmd.ability_id = AbilityId.MOVE_MOVE.value
        cmd.target_world_space_pos.x = unit.pos.x + MOVE_DISTANCE * math.cos(angle)
        cmd.target_world_space_pos.y = unit.pos.y + MOVE_DISTANCE * math.sin(angle)
    elif ATTACK <= action < ATTACK + min(len(enemies), N_ENEMIES):
        cmd.ability_id = AbilityId.ATTACK_ATTACK.value
        cmd.target_unit_tag = enemies[action - ATTACK].tag
    elif action >= GRENADE and enemies and grenade_ready:
        spot = _grenade_spot(action, unit, enemies[0], velocities)
        if spot is None:
            return None
        cmd.ability_id = AbilityId.KD8CHARGE_KD8CHARGE.value
        cmd.target_world_space_pos.x, cmd.target_world_space_pos.y = spot
    else:
        return None
    return cmd


def _grenade_spot(action: int, unit, enemy, velocities: dict) -> tuple[float, float] | None:
    """Where to throw, or None when it is out of range."""
    if action == GRENADE_HERE:
        return unit.pos.x, unit.pos.y
    x, y = enemy.pos.x, enemy.pos.y
    if action == GRENADE_AHEAD:
        velocity_x, velocity_y = velocities.get(enemy.tag, (0.0, 0.0))
        x += velocity_x * GRENADE_DELAY / FRAMES_PER_SECOND
        y += velocity_y * GRENADE_DELAY / FRAMES_PER_SECOND
    return (x, y) if math.hypot(x - unit.pos.x, y - unit.pos.y) <= GRENADE_RANGE else None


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
