"""What each of our units sees and can do: 437 inputs and 61 actions, the same in training, in tests and in the bot.

The meaning of every input and action is in .scratch/army-fights/inputs-and-actions.md. Everything here works on raw units,
and for all of our units at once.
"""
import math
from dataclasses import dataclass

import numpy as np
from s2clientprotocol import data_pb2, query_pb2, raw_pb2, sc2api_pb2
from sc2.ids.ability_id import AbilityId
from sc2.ids.buff_id import BuffId
from sc2.ids.unit_typeid import UnitTypeId

import abilities
from battlefield import Ground
from missions import KINDS, Mission
from terrain import AHEAD, DIRECTIONS, LOOK, Terrain

SLOTS, ENEMIES, ALLIES, BUILDINGS, DANGERS = 3, 8, 4, 2, 3  # how many abilities and units fit in an observation
WORKER_SLOTS = 4  # workers take no more enemy slots than this while others need them
SELF, ENEMY = 1, 4  # raw_pb2.Alliance
SECOND = 16  # game frames
MEMORY = 5 * SECOND  # how long an enemy that is out of sight stays known
RENEW = 16  # game frames after which an attack-move is ordered again
STEP = 3.0  # how far one move goes
NEAR_WALL = 0.75  # moves toward a wall that is nearer than this are blocked
RIDERS = 2  # of its ally slots a Medivac needs for those inside, the most hurt first
TREAT = 8.0  # how far away hurt allies come first in the slots of a unit that can heal them
LOCKS = [a for a in abilities.ABILITIES if a.on_target]
CROWD = 2.0  # enemies this near to each other stand close
WORKERS = {t.value for t in (UnitTypeId.SCV, UnitTypeId.PROBE, UnitTypeId.DRONE, UnitTypeId.MULE)}
BUNKER = UnitTypeId.BUNKER.value
THROWN = {a.thrown for a in abilities.ABILITIES if a.thrown}
# What shows on a unit and changes how fast it moves and shoots. The game's data keeps telling the normal values
FASTER = {BuffId.STIMPACK.value: (1.5, 1.5), BuffId.STIMPACKMARAUDER.value: (1.5, 1.5), BuffId.SLOW.value: (0.5, 1.0),
          BuffId.MEDIVACSPEEDBOOST.value: (1.7, 1.0)}
PER_LEVEL = {UnitTypeId.ROACH.value: 2}  # damage that an attack upgrade adds to each hit, where it is not 1
ATTACK, MOVE = AbilityId.ATTACK_ATTACK.value, AbilityId.MOVE_MOVE.value
ATTACKS = {ATTACK, AbilityId.ATTACK.value}
MOVES = {MOVE, AbilityId.MOVE.value}

COMPASS = ("e", "ne", "n", "nw", "w", "sw", "s", "se")
TOTALS = ("units", "cost", "health", "damage", "x", "y")
LAYOUT = {
    "unit": (
        "cost", "worker", "health_share", "health", "energy", "cooldown", "period", "range", "speed", "armor", "lost",
        "flying", "attacking", "moving", "order_x", "order_y",
    ),
    "terrain": (*(f"wall_{d}" for d in COMPASS), *(f"height_{d}" for d in COMPASS), "width", "choke", "choke_distance"),
    "mission": (*KINDS, "path_x", "path_y", "way", "x", "y", "radius", "time_left"),
    "armies": tuple(f"{army}_{total}" for army in ("group", "ours", "theirs") for total in TOTALS),
    "abilities": SLOTS * (
        "ready", "active", "cooldown", "health", "energy", "range", "radius", "damage", "heals", "speeds_up",
        "changes_form", "duration", "at_self", "at_unit", "at_spot",
    ),
    "enemies": ENEMIES * (
        "present", "cost", "worker", "x", "y", "distance", "health", "our_hit", "its_hit", "reach", "period", "speed",
        "velocity_x", "velocity_y", "our_target", "attackers", "crowd", "above", "unseen", "area_damage", "area_range",
        "area_radius", "area_ready",
    ),
    "allies": ALLIES * (
        "present", "cost", "worker", "same_mission", "x", "y", "health_share", "health", "range", "cooldown", "energy",
        "above",
    ),
    "buildings": BUILDINGS * ("present", "cost", "x", "y", "distance", "health", "our_hit"),
    "dangers": DANGERS * ("present", "x", "y", "distance", "radius", "damage", "hits_in", "gone_in"),
    # More about the same units and slots. Models from before have only the first inputs, so new ones go to the very end
    "more unit": ("nearest", "splash", "hurts_friends", "cloaked", "changing", "cargo"),
    "more enemies": ENEMIES * ("shields", "energy", "splash", "detects"),
    "more allies": ALLIES * ("lost", "inside"),
    "more abilities": SLOTS * ("shields",),
    "yet more unit": ("locked",),
    "yet more enemies": ENEMIES * ("lock_range",),
}
SLOTS_OF = {"abilities": SLOTS, "enemies": ENEMIES, "allies": ALLIES, "buildings": BUILDINGS, "dangers": DANGERS}
BLOCKS, INPUTS = {}, []  # where each block of inputs is, and the names of all inputs
for _block, _names in LAYOUT.items():
    BLOCKS[_block] = slice(len(INPUTS), len(INPUTS) + len(_names))
    _about = _block.removeprefix("yet ").removeprefix("more ")
    _each = len(_names) // SLOTS_OF.get(_about, 1)
    INPUTS += [
        f"{_about}{i // _each + 1}.{name}" if _about in SLOTS_OF else f"{_about}.{name}"
        for i, name in enumerate(_names)
    ]
N_INPUTS = len(INPUTS)

KEEP, ATTACK_MOVE, ATTACK_PLACE, MOVE_PLACE, STEPS = 0, 1, 2, 3, 4
ATTACK_ENEMY = STEPS + 8
ATTACK_BUILDING = ATTACK_ENEMY + ENEMIES
USE = ATTACK_BUILDING + BUILDINGS  # for each ability slot: on itself, on each enemy slot, on each ally slot
AIMS = 1 + ENEMIES + ALLIES
N_ACTIONS = USE + SLOTS * AIMS
ACTION_KINDS = {
    "keep": range(KEEP, 1), "attack-move": range(ATTACK_MOVE, ATTACK_MOVE + 1),
    "attack-move to place": range(ATTACK_PLACE, ATTACK_PLACE + 1), "move to place": range(MOVE_PLACE, MOVE_PLACE + 1),
    "move": range(STEPS, ATTACK_ENEMY), "attack enemy": range(ATTACK_ENEMY, ATTACK_BUILDING),
    "attack building": range(ATTACK_BUILDING, USE), "use ability": range(USE, N_ACTIONS),
}


class Kind:
    """What the game's data says about a unit type."""

    def __init__(self, data):
        self.type = data.unit_id
        self.cost = data.mineral_cost + data.vespene_cost
        self.worker = data.unit_id in WORKERS
        self.speed, self.armor, self.sight = data.movement_speed, data.armor, data.sight_range
        self.attributes = frozenset(data.attributes)
        self.building = data_pb2.Structure in self.attributes
        self.weapons = list(data.weapons)
        self.is_bunker = data.unit_id == BUNKER
        if self.is_bunker:  # the game does not tell that it shoots, so we think it is full of Marines
            self.weapons = [data_pb2.Weapon(type=data_pb2.Weapon.Any, damage=6, attacks=4, range=6, speed=0.61)]
        self.room = data.cargo_size if self.speed else 0  # that it takes in a Medivac. 0 if it cannot get in
        self.area = abilities.area_damage(data.unit_id)
        self.abilities = abilities.of(data.unit_id)[:SLOTS]
        self.lock_range = max((a.range for a in self.abilities if a.on_target), default=0)
        best = max(self.weapons, key=lambda w: w.damage * w.attacks / w.speed, default=None)
        self.range = best.range if best else 0.0
        self.period = best.speed * SECOND if best else 0.0
        self.power = best.damage * best.attacks / best.speed if best else 0.0  # damage per second


def hit(attacker: Kind, target: Kind, attack: int, armor: int, flying: bool) -> tuple[float, float, float]:
    """The damage, range and period in game frames of one attack on the target. 0 when it cannot be hit.

    attack, armor: upgrade levels. Each counts as 1, which is right for most units, except those in PER_LEVEL."""
    best = 0.0, 0.0, 0.0
    for w in attacker.weapons:
        if w.type == (data_pb2.Weapon.Ground if flying else data_pb2.Weapon.Air):
            continue
        bonus = sum(b.bonus for b in w.damage_bonus if b.attribute in target.attributes)
        damage = max(w.damage + attack * PER_LEVEL.get(attacker.type, 1) + bonus - target.armor - armor, 0.5) * w.attacks
        best = max(best, (damage, w.range, w.speed * SECOND))
    return best


class Side:
    """Some units, as one array for each thing we need to know about them."""

    def __init__(self, units: list, kinds: dict[int, Kind]):
        self.units = units
        self.kinds = [kinds[u.unit_type] for u in units]
        rows = [
            (
                u.pos.x, u.pos.y, u.radius, u.health + u.shield, u.health_max + u.shield_max, u.energy,
                u.weapon_cooldown, u.is_flying, k.cost, k.worker, k.range, k.period, k.speed,
                k.armor + u.armor_upgrade_level, k.power,
            )
            for u, k in zip(units, self.kinds)
        ]
        table = np.array(rows, dtype=float).reshape(len(units), 15)
        self.at = table[:, :2]
        (
            self.radius, self.life, self.full, self.energy, self.cooldown, flying, self.cost, self.worker, self.range,
            self.period, self.speed, self.armor, self.power,
        ) = table[:, 2:].T
        self.flying = flying.astype(bool)
        pace = [[FASTER[b] for b in u.buff_ids if b in FASTER] or [(1.0, 1.0)] for u in units]
        moves, self.shoots = np.array([np.prod(p, axis=0) for p in pace]).reshape(len(units), 2).T
        self.speed, self.period, self.power = self.speed * moves, self.period / self.shoots, self.power * self.shoots
        self.tags = [u.tag for u in units]

    def __len__(self) -> int:
        return len(self.units)


@dataclass
class Danger:
    ability: abilities.Ability
    at: tuple[float, float]
    hits_in: float
    gone_in: float


def _gaps(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """From each of a to each of b: [a, b, (x, y)]."""
    return b[None] - a[:, None]


def changes_form(unit) -> bool:
    """If one of our units is between two forms."""
    return any(o.ability_id in abilities.CHANGES for o in unit.orders)


def about_ability(a: abilities.Ability) -> tuple:
    """What an ability slot tells that is always the same. offers.py tells abilities apart by it."""
    return (
        a.health / 30, a.energy / 100, a.range / 10, a.radius / 3, a.damage / 30, a.heals, a.speeds_up, a.changes_form,
        a.duration / (10 * SECOND), "self" in a.aims, bool(a.aims & {"enemy", "ally"}), "spot" in a.aims,
    )


class View:
    """One for each game. Call `reset` before each fight, then `observe` and `orders` in turn."""

    def __init__(self, unit_data, start_raw):
        """unit_data: the units of the game's data. start_raw: of the game info, asked for after an observation."""
        self.kinds = {u.unit_id: Kind(u) for u in unit_data}
        self.hits = {}  # the results of `hit`
        self.info = start_raw
        self.terrain = Terrain(Ground.of_game(start_raw))
        self.obstacles = None  # when these change, the ground may
        self.left = frozenset()  # names of abilities that the game may go on using by itself, as the policy does not know them
        self.told = set()  # units whose abilities the game no longer uses by itself. Not to be forgotten: a second time turns it on
        self.reset()

    def reset(self):
        """Forget the last fight."""
        self.frame = None  # of the last observation
        self.life = {}  # by tag
        self.losses = {}  # by tag: frame and health of each loss
        self.hidden = frozenset()  # the enemies that were kept from us in the last observation
        self.seen = {}  # enemies: unit and the frame at which we last saw it
        self.positions = {}  # of the visible enemies
        self.on_ground = {}  # dangers: ability, position, and the frame at which we first saw it
        self.used = {}  # the frame at which an ability went on cooldown, by tag and name
        self.ready_before = set()  # tag and name
        self.last = {}  # the last attack-move of each unit: action and frame

    def way(self) -> np.ndarray:
        """How far each unit has to walk to the edge of its mission's area, from the last observation."""
        return self.ways

    async def observe(
        self, client, observation, ours: list, missions: list[Mission], time_left: float = 1.0,
        hidden: frozenset[int] = frozenset(),
    ) -> tuple[np.ndarray, np.ndarray]:
        """The inputs of each unit and which actions it can take: [unit, input] and [unit, action].

        observation: the game's raw answer. ours: our living units, at least one. hidden: tags of enemies to treat as out
        of sight, from sight.py. None in a real game, which hides them itself."""
        raw = observation.raw_data
        obstacles = {
            (u.tag, u.unit_type) for u in raw.units
            if u.alliance not in (SELF, ENEMY) or self.kinds[u.unit_type].building
        }
        if obstacles != self.obstacles:
            if self.obstacles is not None:
                await self._read_ground(client)
            self.obstacles = obstacles
        await self._stop_auto_cast(client, ours)
        offered = {}
        known = {None, *raw.player.upgrade_ids}
        askers = [u.tag for u in ours if any(a.upgrade in known for a in self.kinds[u.unit_type].abilities)]
        if askers:
            query = query_pb2.RequestQuery(
                abilities=[query_pb2.RequestQueryAvailableAbilities(unit_tag=tag) for tag in askers]
            )
            answer = (await client._execute(query=query)).query
            offered = {a.unit_tag: {x.ability_id for x in a.abilities} for a in answer.abilities}
        return self.build(raw, observation.game_loop, ours, missions, time_left, offered, hidden)

    async def _stop_auto_cast(self, client, ours: list):
        """What our units do shall be the policy's choice, so that it can learn what the choice was worth."""
        new = [u for u in ours if u.tag not in self.told]
        self.told |= {u.tag for u in new}
        actions = [
            sc2api_pb2.Action(action_raw=raw_pb2.ActionRaw(
                toggle_autocast=raw_pb2.ActionRawToggleAutocast(ability_id=a.order, unit_tags=[u.tag])))
            for u in new for a in self.kinds[u.unit_type].abilities
            if a.by_itself and a.name not in self.left
        ]
        if actions:
            await client._execute(action=sc2api_pb2.RequestAction(actions=actions))

    async def _read_ground(self, client):
        info = (await client._execute(game_info=sc2api_pb2.RequestGameInfo())).game_info.start_raw
        if info.pathing_grid.data != self.info.pathing_grid.data:
            self.terrain = Terrain(Ground.of_game(info))
        self.info = info

    def build(
        self, raw, frame: int, ours: list, missions: list[Mission], time_left: float, offered: dict[int, set],
        hidden: frozenset[int] = frozenset(),
    ) -> tuple[np.ndarray, np.ndarray]:
        """`observe` without asking the game. offered: the abilities that the game offers each unit now, by tag."""
        n = len(ours)
        self.us, self.missions = Side(ours, self.kinds), missions
        fighters, harmless = self._enemies(raw, frame, hidden)
        self.them, self.walls = Side([u for u, _ in fighters], self.kinds), Side(harmless, self.kinds)
        self.now = frame
        inputs = np.zeros((n, N_INPUTS), dtype=np.float32)
        allowed = np.zeros((n, N_ACTIONS), dtype=bool)
        allowed[:, KEEP] = True

        self._remember_losses(raw, frame)
        targets = [u.orders[0].target_unit_tag if u.orders else 0 for u in ours]
        inputs[:, BLOCKS["unit"]] = self._unit(frame)
        inputs[:, BLOCKS["terrain"]], inputs[:, BLOCKS["mission"]] = self._ground(allowed, time_left)
        inputs[:, BLOCKS["armies"]] = self._armies()
        inputs[:, BLOCKS["enemies"]] = self._enemy_slots(allowed, [f for _, f in fighters], frame, targets)
        inputs[:, BLOCKS["allies"]] = self._ally_slots()
        inputs[:, BLOCKS["buildings"]] = self._building_slots(allowed)
        inputs[:, BLOCKS["dangers"]] = self._danger_slots(self._dangers(raw, frame))
        inputs[:, BLOCKS["abilities"]] = self._ability_slots(allowed, offered, frame)
        for block, values in self._more().items():
            inputs[:, BLOCKS[block]] = values

        # What cannot walk shoots by itself, and the game refuses to let it attack a place
        armed = np.array([bool(k.weapons) for k in self.us.kinds]) & (self.us.speed > 0)
        allowed[:, ATTACK_MOVE] = armed & (len(self.them) > 0)
        allowed[:, ATTACK_PLACE] = armed
        for i, u in enumerate(ours):
            if changes_form(u):  # orders would wait until it is over, or turn it around
                allowed[i, KEEP + 1 :] = False
        self.frame = frame
        return np.clip(inputs, -3, 3, out=inputs), allowed

    # What the game shows

    def _enemies(self, raw, frame: int, hidden: frozenset[int]) -> tuple[list, list]:
        """The enemies that can fight, each with the frame at which we last saw it, and the buildings that cannot."""
        for tag in raw.event.dead_units:
            if tag not in self.hidden:  # nobody tells us of deaths out of sight
                self.seen.pop(tag, None)
        self.hidden = hidden
        harmless = []
        for u in raw.units:
            if u.alliance != ENEMY or u.unit_type in THROWN or u.tag in hidden:
                continue
            kind = self.kinds[u.unit_type]
            if kind.building and (not kind.weapons or u.build_progress < 1 or self._unpowered(u)):
                harmless.append(u)
                self.seen.pop(u.tag, None)
            elif kind.building or u.display_type == raw_pb2.Visible and (kind.weapons or kind.area or kind.cost):
                self.seen[u.tag] = u, frame
        self.seen = {tag: (u, f) for tag, (u, f) in self.seen.items() if frame - f <= MEMORY}
        return list(self.seen.values()), harmless

    def _unpowered(self, unit) -> bool:
        return unit.unit_type == UnitTypeId.PHOTONCANNON.value and not unit.is_powered

    def _remember_losses(self, raw, frame: int):
        for tag, life in zip(self.us.tags, self.us.life):
            lost = self.life.get(tag, life) - life
            recent = [(f, l) for f, l in self.losses.get(tag, ()) if frame - f < SECOND]
            self.losses[tag] = [*recent, (frame, lost)] if lost > 0 else recent
            self.life[tag] = life

    def _dangers(self, raw, frame: int) -> list[Danger]:
        """What lies on the ground and will hurt our units, or already does."""
        found = {}
        for e in raw.effects:
            ability = next((a for a in abilities.ABILITIES if a.effect == e.effect_id), None)
            if ability and (e.alliance == ENEMY or ability.hurts_friends):
                found |= {(e.effect_id, round(p.x, 1), round(p.y, 1)): (ability, (p.x, p.y)) for p in e.pos}
                if e.owner:
                    self.used.setdefault((e.owner, ability.name), frame)
        for u in raw.units:
            if u.unit_type in THROWN:
                ability = next(a for a in abilities.ABILITIES if a.thrown == u.unit_type)
                if u.alliance == ENEMY or ability.hurts_friends:
                    found[u.tag] = ability, (u.pos.x, u.pos.y)
        before, self.on_ground = self.on_ground, {}
        for key, (ability, at, since) in before.items():
            # The signs of biles and storms go away before the harm ends
            if key in found or ability.effect and frame - since < ability.delay + ability.duration:
                self.on_ground[key] = ability, found.pop(key, (ability, at))[1], since
        self.on_ground |= {key: (ability, at, frame) for key, (ability, at) in found.items()}
        dangers = []
        for ability, at, since in self.on_ground.values():
            age = frame - since
            dangers.append(
                Danger(ability, at, max(ability.delay - age, 0), max(ability.delay + ability.duration - age, 0))
            )
        return dangers

    # The blocks of inputs. Those with actions also mark which are allowed

    def _unit(self, frame: int) -> np.ndarray:
        us = self.us
        lost = [sum(l for _, l in self.losses[tag]) for tag in us.tags]
        orders = np.zeros((len(us), 4))  # attacking, moving, x, y
        where = dict(zip(self.them.tags, self.them.at)) | dict(zip(self.walls.tags, self.walls.at))
        for i, u in enumerate(us.units):
            if not u.orders:
                continue
            order = u.orders[0]
            orders[i, :2] = order.ability_id in ATTACKS, order.ability_id in MOVES
            if order.HasField("target_unit_tag"):
                target = where.get(order.target_unit_tag)
            elif order.HasField("target_world_space_pos"):
                target = order.target_world_space_pos.x, order.target_world_space_pos.y
            else:
                target = None
            if target is not None:
                x, y = target[0] - u.pos.x, target[1] - u.pos.y
                orders[i, 2:] = np.array((x, y)) / max(math.hypot(x, y), 0.1)
        return np.column_stack([
            us.cost / 500, us.worker, us.life / us.full, us.life / 100, us.energy / 100, us.cooldown / 20,
            us.period / 20, us.range / 10, us.speed / 5, us.armor / 5, np.array(lost) / 30, us.flying, orders,
        ])

    def with_missions(self, inputs: np.ndarray, missions: list[Mission]) -> np.ndarray:
        """The inputs of the last observation, but with what they would say of these missions. Orders still follow the others."""
        others, ways = self.missions, self.ways
        self.missions, inputs = missions, inputs.copy()
        nothing, left = np.zeros((len(inputs), N_ACTIONS), dtype=bool), inputs[0, INPUTS.index("mission.time_left")]
        inputs[:, BLOCKS["mission"]] = self._ground(nothing, left)[1]
        self.missions, self.ways = others, ways
        return inputs

    def _ground(self, allowed: np.ndarray, time_left: float) -> tuple[np.ndarray, np.ndarray]:
        us, ground = self.us, self.terrain
        walls = np.where(us.flying[:, None], LOOK, ground.walls(us.at))
        level = ground.level(us.at)
        slopes = ground.level(us.at[:, None] + 5 * DIRECTIONS) - level[:, None]
        width = np.where(us.flying, LOOK, ground.widths(us.at))
        choke, choke_at = np.full(len(us), LOOK), np.zeros(len(us))
        places = np.array([m.place for m in self.missions], dtype=float)
        radius = np.array([m.radius for m in self.missions])
        offset = places - us.at
        straight = np.hypot(*offset.T)
        length, direction = straight.copy(), offset / np.maximum(straight, 0.1)[:, None]
        for place in {m.place for m in self.missions}:
            walkers = np.flatnonzero((places == place).all(axis=1) & ~us.flying)
            if len(walkers):
                path = ground.path(us.at[walkers], place)
                length[walkers], direction[walkers] = path.length, path.direction
                choke[walkers], choke_at[walkers] = path.narrowest, path.narrowest_at
        self.ways = np.where(straight <= radius, 0, np.maximum(length - radius, 0))

        self.steps = np.minimum(STEP, np.maximum(walls - 0.25, 0))
        walks = us.speed > 0  # not in every form
        allowed[:, STEPS:ATTACK_ENEMY] = (walls >= NEAR_WALL) & walks[:, None]
        allowed[:, MOVE_PLACE] = (straight >= 1) & walks
        kinds = [[m.kind == kind for kind in KINDS] for m in self.missions]
        return (
            np.column_stack([walls / LOOK, slopes / 5, width / LOOK, choke / LOOK, choke_at / AHEAD]),
            np.column_stack([
                kinds, direction, self.ways / 30, offset / 30, radius / 10, np.full(len(us), time_left),
            ]),
        )

    def _armies(self) -> np.ndarray:
        us, n = self.us, len(self.us)
        everyone = np.ones((n, n), dtype=bool)
        numbers = {m: k for k, m in enumerate(dict.fromkeys(self.missions))}
        mission = np.array([numbers[m] for m in self.missions])
        self.together = mission[:, None] == mission
        blocks = []
        for side, members in ((us, self.together), (us, everyone), (self.them, np.ones((n, len(self.them)), bool))):
            count = members.sum(axis=1)
            center = members @ side.at / np.maximum(count, 1)[:, None]
            offset = np.where(count[:, None] > 0, center - us.at, 0)
            blocks += [
                count / 20, members @ side.cost / 1000, members @ side.life / 1000, members @ side.power / 200,
                offset / 10,
            ]
        return np.column_stack(blocks)

    def _enemy_slots(self, allowed: np.ndarray, last_seen: list[int], frame: int, targets: list[int]) -> np.ndarray:
        us, them, n = self.us, self.them, len(self.us)
        out = np.zeros((n, ENEMIES, 23))
        self.enemy_slots = np.full((n, ENEMIES), -1)
        self.enemy_edges = np.full((n, ENEMIES), np.inf)
        self.enemy_visible = np.zeros((n, ENEMIES), dtype=bool)
        positions, self.positions = self.positions, dict(zip(them.tags, them.at))
        if not len(them):
            return out.reshape(n, -1)
        offset = _gaps(us.at, them.at)
        edge = np.hypot(offset[..., 0], offset[..., 1]) - us.radius[:, None] - them.radius
        rank = edge.argsort(axis=1, kind="stable")
        if them.worker.sum() > WORKER_SLOTS:
            worker = them.worker[rank].astype(bool)
            extra = worker & (worker.cumsum(axis=1) > WORKER_SLOTS)
            rank = np.take_along_axis(rank, extra.argsort(axis=1, kind="stable"), axis=1)
        slots = rank[:, :ENEMIES]  # [unit, slot]
        k, i = slots.shape[1], np.arange(n)[:, None]
        self.enemy_slots[:, :k], self.enemy_edges[:, :k] = slots, edge[i, slots]

        ours, theirs = self._hits(us, them), self._hits(them, us)  # [attacker, target, (damage, range, period)]
        velocity = np.zeros((len(them), 2))
        if self.frame is not None and frame > self.frame:
            for j, tag in enumerate(them.tags):
                if tag in positions:
                    velocity[j] = (them.at[j] - positions[tag]) * SECOND / (frame - self.frame)
        between = _gaps(them.at, them.at)
        crowd = (np.hypot(between[..., 0], between[..., 1]) <= CROWD).sum(axis=1) - 1
        attacked = np.array([targets.count(tag) for tag in them.tags])
        chosen = np.array(targets, dtype=np.uint64)[:, None] == np.array(them.tags, dtype=np.uint64)
        above = self.terrain.level(them.at) - self.terrain.level(us.at)[:, None]
        unseen = frame - np.array(last_seen)
        out[:, :k] = np.concatenate([
            np.stack([
                np.ones((n, k)), them.cost[slots] / 500, them.worker[slots], offset[i, slots, 0] / 10,
                offset[i, slots, 1] / 10, edge[i, slots] / 10, them.life[slots] / 100, ours[i, slots, 0] / 30,
                theirs[slots, i, 0] / 30, theirs[slots, i, 1] / 10, theirs[slots, i, 2] / 20, them.speed[slots] / 5,
                velocity[slots, 0] / 5, velocity[slots, 1] / 5, chosen[i, slots],
                (attacked[slots] - chosen[i, slots]) / 5, crowd[slots] / 5, above[i, slots] / 5, unseen[slots] / MEMORY,
            ], axis=2),
            self._area_slots(slots, frame),
        ], axis=2)
        hidden = np.array([u.cloak == raw_pb2.Cloaked for u in them.units]) | (unseen > 0)
        allowed[:, ATTACK_ENEMY : ATTACK_ENEMY + k] = (
            (ours[i, slots, 0] > 0) & ~hidden[slots] & self._reached(edge[i, slots], ours[i, slots, 1]))
        self.enemy_visible[:, :k] = ~hidden[slots]
        return out.reshape(n, -1)

    def _reached(self, edges: np.ndarray, reach: np.ndarray) -> np.ndarray:
        """If each unit can get its weapon on the units in its slots: a unit that cannot walk only on those in range, and
        some not on those that are too near. [unit, slot]"""
        nearest = np.array([abilities.NEAREST.get(k.type, -math.inf) for k in self.us.kinds])
        return ((self.us.speed > 0)[:, None] | (edges <= reach)) & (edges >= nearest[:, None])

    def _hits(self, attackers: Side, targets: Side) -> np.ndarray:
        """`hit` for all pairs: [attacker, target, (damage, range, period)]."""
        a = [(k.type, u.attack_upgrade_level) for k, u in zip(attackers.kinds, attackers.units)]
        b = [(k.type, u.armor_upgrade_level, u.is_flying) for k, u in zip(targets.kinds, targets.units)]
        rows, columns = list(dict.fromkeys(a)), list(dict.fromkeys(b))
        table = np.empty((len(rows), len(columns), 3))
        for r, (attacker, attack) in enumerate(rows):
            for c, (target, armor, flying) in enumerate(columns):
                key = attacker, target, attack, armor, flying
                if key not in self.hits:
                    self.hits[key] = hit(self.kinds[attacker], self.kinds[target], attack, armor, flying)
                table[r, c] = self.hits[key]
        hits = table[[rows.index(x) for x in a]][:, [columns.index(x) for x in b]]
        hits[..., 2] /= attackers.shoots[:, None]
        return hits

    def _area_slots(self, slots: np.ndarray, frame: int) -> np.ndarray:
        """What the enemies in the slots can do to everyone in a circle: [unit, slot, (damage, range, radius, ready)]."""
        about = np.zeros((len(self.them), 4))
        bonus = np.zeros(len(self.them))
        for j, (u, kind) in enumerate(zip(self.them.units, self.them.kinds)):
            a = kind.area
            if a:
                key = u.tag, a.name
                rested = frame - self.used.get(key, -math.inf) >= a.cooldown
                if rested:
                    self.used.pop(key, None)
                about[j] = a.damage / 30, a.range / 10, a.radius / 3, rested and u.energy >= a.energy
                bonus[j] = a.light / 30
        out = about[slots]
        light = np.array([data_pb2.Light in k.attributes for k in self.us.kinds])
        out[..., 0] += bonus[slots] * light[:, None]
        return out

    def _needs(self, ability: abilities.Ability, i: int) -> np.ndarray:
        """Which of our units it can heal, if unit i does it."""
        us = self.us
        needs = (us.life < us.full) & np.array([bool(ability.works_on & k.attributes) for k in us.kinds])
        if ability.alone:
            taken = {o.target_unit_tag for j, u in enumerate(us.units) if j != i
                     for o in u.orders[:1] if o.ability_id == ability.order}
            needs &= np.array([tag not in taken for tag in us.tags])
        return needs

    def _fits(self, unit) -> np.ndarray:
        """Which of our units have room in this one."""
        room = np.array([k.room for k in self.us.kinds])
        return (room > 0) & (room <= unit.cargo_space_max - unit.cargo_space_taken)

    def _ally_slots(self) -> np.ndarray:
        out = self._allies_near()
        self.riders = {}  # how many of the first ally slots of a unit tell about those inside it
        for i, u in enumerate(self.us.units):
            if not u.passengers:
                continue
            inside = sorted(u.passengers, key=lambda p: (p.health + p.shield) / max(p.health_max + p.shield_max, 1))[:RIDERS]
            k = self.riders[i] = len(inside)
            for slots in (out[i], self.ally_slots[i], self.ally_edges[i]):
                slots[k:] = slots[:-k].copy()
            # Not one of our units outside, so no action can aim at them
            self.ally_slots[i, :k], self.ally_edges[i, :k] = -1, np.inf
            for slot, p in enumerate(inside):
                kind, life, full = self.kinds[p.unit_type], p.health + p.shield, p.health_max + p.shield_max
                out[i, slot] = (1, kind.cost / 500, kind.worker, 1, 0, 0, life / max(full, 1), life / 100, kind.range / 10, 0,
                                p.energy / 100, 0)
        return out.reshape(len(self.us), -1)

    def _allies_near(self) -> np.ndarray:
        us, n = self.us, len(self.us)
        out = np.zeros((n, ALLIES, 12))
        self.ally_slots = np.full((n, ALLIES), -1)
        self.ally_edges = np.full((n, ALLIES), np.inf)
        k = min(n - 1, ALLIES)
        if not k:
            return out
        offset = _gaps(us.at, us.at)
        edge = np.hypot(offset[..., 0], offset[..., 1]) - us.radius[:, None] - us.radius
        np.fill_diagonal(edge, np.inf)
        rank = edge.argsort(axis=1, kind="stable")
        for j, kind in enumerate(us.kinds):
            for a in kind.abilities:
                if a.works_on and a.heals:  # first those it can heal, the most hurt before the others
                    needs = self._needs(a, j) & (edge[j] <= TREAT)
                    rank[j] = np.lexsort((edge[j], np.where(needs, us.life / us.full, 1), ~needs))
        slots, i = rank[:, :k], np.arange(n)[:, None]
        self.ally_slots[:, :k], self.ally_edges[:, :k] = slots, edge[i, slots]
        level = self.terrain.level(us.at)
        out[:, :k] = np.stack([
            np.ones((n, k)), us.cost[slots] / 500, us.worker[slots], self.together[i, slots],
            offset[i, slots, 0] / 10, offset[i, slots, 1] / 10, (us.life / us.full)[slots], us.life[slots] / 100,
            us.range[slots] / 10, us.cooldown[slots] / 20, us.energy[slots] / 100, (level[slots] - level[:, None]) / 5,
        ], axis=2)
        return out

    def _building_slots(self, allowed: np.ndarray) -> np.ndarray:
        us, walls, n = self.us, self.walls, len(self.us)
        out = np.zeros((n, BUILDINGS, 7))
        self.building_slots = np.full((n, BUILDINGS), -1)
        k = min(len(walls), BUILDINGS)
        if not k:
            return out.reshape(n, -1)
        offset = _gaps(us.at, walls.at)
        edge = np.hypot(offset[..., 0], offset[..., 1]) - us.radius[:, None] - walls.radius
        slots, i = edge.argsort(axis=1, kind="stable")[:, :k], np.arange(n)[:, None]
        self.building_slots[:, :k] = slots
        ours, reach, _ = self._hits(us, walls)[i, slots].transpose(2, 0, 1)
        out[:, :k] = np.stack([
            np.ones((n, k)), walls.cost[slots] / 500, offset[i, slots, 0] / 10, offset[i, slots, 1] / 10,
            edge[i, slots] / 10, walls.life[slots] / 1000, ours / 30,
        ], axis=2)
        allowed[:, ATTACK_BUILDING : ATTACK_BUILDING + k] = (ours > 0) & self._reached(edge[i, slots], reach)
        return out.reshape(n, -1)

    def _danger_slots(self, dangers: list[Danger]) -> np.ndarray:
        us, n = self.us, len(self.us)
        out = np.zeros((n, DANGERS, 8))
        k = min(len(dangers), DANGERS)
        if not k:
            return out.reshape(n, -1)
        offset = _gaps(us.at, np.array([d.at for d in dangers]))
        # The game hurts units that touch the circle
        edge = np.hypot(offset[..., 0], offset[..., 1]) - us.radius[:, None] - [d.ability.radius for d in dangers]
        slots, i = edge.argsort(axis=1, kind="stable")[:, :k], np.arange(n)[:, None]
        about = np.array([
            (d.ability.radius / 3, d.ability.damage / 30, d.hits_in / (3 * SECOND), d.gone_in / (3 * SECOND))
            for d in dangers
        ])
        out[:, :k, 0] = 1
        out[:, :k, 1:3] = offset[i, slots] / 10
        out[:, :k, 3] = edge[i, slots] / 5
        out[:, :k, 4:] = about[slots]
        return out.reshape(n, -1)

    def _ability_slots(self, allowed: np.ndarray, offered: dict[int, set], frame: int) -> np.ndarray:
        us = self.us
        out = np.zeros((len(us), SLOTS, 15))
        ready_now = set()
        for i, (u, kind) in enumerate(zip(us.units, us.kinds)):
            for slot, a in enumerate(kind.abilities):
                key = u.tag, a.name
                ready = a.order in offered.get(u.tag, ()) or a.drops in offered.get(u.tag, ())
                if ready:
                    ready_now.add(key)
                    self.used.pop(key, None)
                elif key in self.ready_before:
                    self.used[key] = frame
                since = frame - self.used[key] if key in self.used else a.cooldown
                if a.drops:
                    active = u.cargo_space_taken > 0
                elif a.comes:  # it goes on until the target is well, another order comes, or energy or money run out
                    active = bool(u.orders) and u.orders[0].ability_id == a.order
                elif a.on_target:  # the game does not tell whose it is, but only this unit's own can follow its own use
                    active = since < a.duration and any(a.buff in e.buff_ids for e in self.them.units)
                else:
                    active = a.buff is not None and a.buff in u.buff_ids
                out[i, slot] = (
                    ready, active, max(1 - since / a.cooldown, 0) if a.cooldown else 0, *about_ability(a),
                )
                if not ready or active and not a.comes:
                    continue
                first = USE + slot * AIMS
                spot = "spot" in a.aims
                allowed[i, first] = u.cargo_space_taken > 0 if a.drops else "self" in a.aims or spot
                if spot or "enemy" in a.aims:
                    # A spot is a point: its distance is to the middle of the enemy
                    near = self._near(self.enemy_edges[i], self.enemy_slots[i], self.them, us.radius[i], spot, a.range)
                    if a.works_on and len(self.them):
                        near &= np.array([bool(a.works_on & k.attributes) for k in self.them.kinds])[self.enemy_slots[i]]
                    allowed[i, first + 1 : first + 1 + ENEMIES] = near & (spot | self.enemy_visible[i])
                if spot or "ally" in a.aims:
                    reach = math.inf if a.comes else a.range
                    near = self._near(self.ally_edges[i], self.ally_slots[i], us, us.radius[i], spot, reach)
                    if a.works_on:
                        near &= self._needs(a, i)[self.ally_slots[i]]
                    if a.drops:
                        near &= self._fits(u)[self.ally_slots[i]]
                    allowed[i, first + 1 + ENEMIES : first + AIMS] = near
        self.ready_before = ready_now
        return out.reshape(len(us), -1)

    def _more(self) -> dict[str, np.ndarray]:
        """What was added later about our units and those in their slots."""
        us, them, n = self.us, self.them, len(self.us)
        own = [
            (
                abilities.NEAREST.get(u.unit_type, 0) / 10, *self._splash(u),
                u.is_burrowed or u.cloak not in (raw_pb2.CloakedUnknown, raw_pb2.NotCloaked),
                changes_form(u), u.cargo_space_taken / max(u.cargo_space_max, 1),
            )
            for u in us.units
        ]
        theirs = [(u.shield / 100, u.energy / 100, self._splash(u)[0], u.detect_range / 10) for u in them.units]
        allies = [(sum(l for _, l in self.losses[tag]) / 30, 0) for tag in us.tags]  # those outside
        about_allies = self._of_slots(self.ally_slots, allies, 2)
        for i, k in self.riders.items():
            about_allies[i, :k, 1] = 1
        shields = [[a.shields / 100 for a in k.abilities] + [0] * (SLOTS - len(k.abilities)) for k in us.kinds]
        return {
            "more unit": np.array(own, float), "more enemies": self._of_slots(self.enemy_slots, theirs, 4).reshape(n, -1),
            "more allies": about_allies.reshape(n, -1), "more abilities": np.array(shields, float),
            "yet more unit": np.array([[any(a.buff in u.buff_ids for a in LOCKS)] for u in us.units], float),
            "yet more enemies": self._of_slots(self.enemy_slots, [(k.lock_range / 10,) for k in them.kinds], 1).reshape(n, -1),
        }

    @staticmethod
    def _splash(unit) -> tuple[float, bool]:
        """How far around its target a unit's weapon hurts others, and if that includes its friends."""
        radius, friends = abilities.SPLASH.get(unit.unit_type, (0.0, False))
        return radius / 3, friends

    @staticmethod
    def _of_slots(slots: np.ndarray, about: list[tuple], each: int) -> np.ndarray:
        """The values of the unit in each slot, 0 in empty ones: [unit, slot, value]."""
        table = np.array([*about, (0.0,) * each], float)  # an empty slot is -1, so the last row
        return table[slots]

    @staticmethod
    def _near(edges: np.ndarray, slots: np.ndarray, side: Side, radius: float, spot: bool, reach: float) -> np.ndarray:
        if spot and len(side):
            edges = edges + side.radius[slots] + radius
        return (slots >= 0) & (edges <= reach)

    # Actions

    def orders(self, actions) -> list[raw_pb2.ActionRawUnitCommand]:
        """The orders for the units of the last observation. An order that a unit already has is left out, as repeating
        it can disturb its attack."""
        orders = []
        for i, action in enumerate(actions):
            order = self._order(i, int(action))
            if order is not None:
                orders.append(order)
        return orders

    def _order(self, i: int, action: int):
        unit, tag = self.us.units[i], self.us.tags[i]
        if action == KEEP:
            return None
        if action in (ATTACK_MOVE, ATTACK_PLACE):
            before, frame = self.last.get(tag, (None, 0))
            if before == action and unit.orders and self.now - frame < RENEW:
                return None
            self.last[tag] = action, self.now
            if action == ATTACK_PLACE:
                return self._at_spot(tag, ATTACK, self.missions[i].place)
            slot = self._nearest(i)
            return None if slot is None else self._at_spot(tag, ATTACK, self.them.at[slot])
        self.last.pop(tag, None)
        if action == MOVE_PLACE:
            return self._at_spot(tag, MOVE, self.missions[i].place)
        if action < ATTACK_ENEMY:
            d = action - STEPS
            return self._at_spot(tag, MOVE, self.us.at[i] + DIRECTIONS[d] * self.steps[i, d])
        if action < USE:
            building = action >= ATTACK_BUILDING
            slots, side = (self.building_slots, self.walls) if building else (self.enemy_slots, self.them)
            slot = slots[i, action - (ATTACK_BUILDING if building else ATTACK_ENEMY)]
            if slot < 0:
                return None
            target = side.tags[slot]
            if unit.orders and unit.orders[0].ability_id in ATTACKS and unit.orders[0].target_unit_tag == target:
                return None
            return raw_pb2.ActionRawUnitCommand(unit_tags=[tag], ability_id=ATTACK, target_unit_tag=target)
        return self._use(i, *divmod(action - USE, AIMS))

    def _nearest(self, i: int) -> int | None:
        return self.enemy_slots[i, 0] if self.enemy_slots[i, 0] >= 0 else None

    def _use(self, i: int, slot: int, aim: int):
        """An order for an ability. aim: 0 for the unit itself, then its enemy slots and its ally slots."""
        own = self.us.kinds[i].abilities
        if slot >= len(own):
            return None
        a, tag = own[slot], self.us.tags[i]
        if aim == 0:
            at, target = self.us.at[i], tag
            if a.drops:
                now = self.us.units[i].orders
                return None if now and now[0].ability_id == a.drops else self._at_spot(tag, a.drops, at)
            if "self" in a.aims:
                return raw_pb2.ActionRawUnitCommand(unit_tags=[tag], ability_id=a.order)
        else:
            enemy = aim <= ENEMIES
            side, k = (self.them, self.enemy_slots[i, aim - 1]) if enemy else (
                self.us, self.ally_slots[i, aim - 1 - ENEMIES])
            if k < 0:
                return None
            at, target = side.at[k], side.tags[k]
            now = self.us.units[i].orders
            if a.comes and now and now[0].ability_id == a.order and now[0].target_unit_tag == target:
                return None
        if "spot" in a.aims:
            return self._at_spot(tag, a.order, at)
        return raw_pb2.ActionRawUnitCommand(unit_tags=[tag], ability_id=a.order, target_unit_tag=target)

    @staticmethod
    def _at_spot(tag: int, ability: int, at) -> raw_pb2.ActionRawUnitCommand:
        order = raw_pb2.ActionRawUnitCommand(unit_tags=[tag], ability_id=ability)
        order.target_world_space_pos.x, order.target_world_space_pos.y = float(at[0]), float(at[1])
        return order
