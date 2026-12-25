"""Fights of several of our units against an enemy group, with the rules of the ladder's rounds.

Every unit that the policy controls has a seat, and all share one policy. The rules, as in the ladder map's script: a
side wins by killing the other. The timer starts again at every kill, and when it runs out, the defender wins.
"""
from dataclasses import dataclass

import numpy as np
from s2clientprotocol import raw_pb2
from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId
from sc2.position import Point2

import micro
from env import ENEMY_PLAYER, MAX_STEPS, OWN_DAMAGE_WEIGHT, OWN_PLAYER, TIME_COST, ReaperEnv
from raids import RaidScript

OWN_PART = 0.5  # share of a unit's reward for what it did itself. The rest is for the whole group
ORDER_EVERY = 4  # decisions between orders to the units that the policy does not control

REAPER, HELLION, ZERGLING = UnitTypeId.REAPER, UnitTypeId.HELLION, UnitTypeId.ZERGLING
SPEED = ("zerglingmovementspeed",)


@dataclass(frozen=True)
class GroupFight:
    ours: tuple[tuple[UnitTypeId, int], ...]
    enemies: tuple[tuple[UnitTypeId, int], ...]
    upgrades: tuple[str, ...] = ()  # of the enemy, as names from the game's data


def _reapers(ours: int, *enemies: tuple[UnitTypeId, int], hellions: int = 0, upgrades=()) -> GroupFight:
    allies = ((HELLION, hellions),) if hellions else ()
    return GroupFight(((REAPER, ours), *allies), enemies, upgrades)


# The rounds with Reapers of Tier1MicroAIArena_v6, and the way there. See ticket project-review 10.
GROUP_TRACKS = {
    "group fast zerglings": {
        f"{n} reaper against {m} fast zergling": _reapers(n, (ZERGLING, m), upgrades=SPEED)
        for n, m in ((1, 1), (2, 4), (3, 7), (4, 10), (6, 15), (8, 20), (10, 27))
    },
    "group reapers": {f"{n} reaper against {n} reaper": _reapers(n, (REAPER, n)) for n in (1, 2, 4, 6)},
    "group enemy hellions": {
        f"{n} reaper against {m} hellion": _reapers(n, (HELLION, m)) for n, m in ((2, 1), (4, 2), (6, 3))
    },
    "group both hellions": {
        f"{n} reaper+{m} hellion against the same": _reapers(n, (REAPER, n), (HELLION, m), hellions=m)
        for n, m in ((2, 1), (4, 2), (6, 3))
    },
}
GROUP_LEVELS = {name: fight for track in GROUP_TRACKS.values() for name, fight in track.items()}


def damage_dealt(before: dict, now: dict, lost: dict[int, float]) -> dict[int, float]:
    """The damage that each of our units dealt with its weapon, by tag.

    before, now: our living units by tag, one decision apart. lost: the life each enemy lost in between, by tag. Units
    that shot at the same enemy share its loss. Damage by grenades and splash belongs to nobody."""
    shooters = {}
    for tag, unit in before.items():
        # The weapon was used if its cooldown went up. A unit that died may have shot, but its cooldown is unknown
        if tag in now and now[tag].weapon_cooldown > unit.weapon_cooldown:
            target = now[tag].engaged_target_tag or unit.engaged_target_tag
            if lost.get(target, 0) > 0:
                shooters.setdefault(target, []).append(tag)
    dealt = {}
    for target, tags in shooters.items():
        for tag in tags:
            dealt[tag] = lost[target] / len(tags)
    return dealt


class GroupEnv(ReaperEnv):
    """One game with a row for every seat: observations are [seat, input], actions and rewards [seat].

    Rows without a living unit are all 0: seats that a fight does not use, and those whose unit died. A seat whose unit
    died still gets the group's share of the reward, as its unit's actions led there."""

    def __init__(self, fights: dict[str, GroupFight] = GROUP_LEVELS, seats: int = 10, controls=(REAPER,), **options):
        """controls: the unit types that the policy controls. The other units of ours attack."""
        super().__init__(fights, upgrades={k: f.upgrades for k, f in fights.items() if f.upgrades}, **options)
        self.seat_count, self.controls = seats, {t.value for t in controls}

    def set_fights(self, fights: dict, weights: list[float] | None = None):
        super().set_fights(fights, weights)
        self.upgrades = {k: f.upgrades for k, f in fights.items() if f.upgrades}

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed, options=options)
        return self.observation, {}

    def step(self, actions):
        return self.loop.run_until_complete(self._step(np.asarray(actions)))

    # StarCraft II

    async def _reset(self, new_game: bool = False):
        await self._next_game(new_game)
        self.steps = self.timer = 0
        old = await self._clear()
        self._choose_kind()
        await self._set_upgrades(set(self.upgrades.get(self.kind, ())))
        fight = self.fights[self.kind]
        self.defending = bool(self.np_random.integers(2))
        ours = [t for t, count in fight.ours for _ in range(count)]
        enemies = [t for t, count in fight.enemies for _ in range(count)]
        zones = self._zones()
        await self.client.debug_create_unit(
            [(t, 1, self._place(zones[0]), OWN_PLAYER) for t in ours]
            + [(t, 1, self._place(zones[1]), ENEMY_PLAYER) for t in enemies]
        )
        for _ in range(10):
            await self.client.step(2)
            await self._observe_units()
            own = self._find(micro.SELF, {t.value for t in ours}, old)
            other = self._find(micro.ENEMY, {t.value for t in enemies}, old)
            if len(own) == len(ours) and len(other) == len(enemies):
                break
        else:
            raise RuntimeError(f"Units did not spawn for {self.kind}")
        self.ours, self.enemies = {u.tag: u for u in own}, {u.tag: u for u in other}
        self.seats = [u.tag for u in own if u.unit_type in self.controls]
        if len(self.seats) > self.seat_count:
            raise ValueError(f"{self.kind} needs {len(self.seats)} seats, there are {self.seat_count}")
        self.own_total, self.enemy_total = (sum(map(_life, side.values())) for side in (self.ours, self.enemies))
        self.observers = {tag: micro.Observer(self.unit_data, self.terrain) for tag in self.seats}
        await self._refresh_group()

    async def _refresh_group(self):
        """Update everything the next observations and commands need."""
        by_tag = {u.tag: u for u in self.units}
        self.ours, self.enemies = (
            {tag: by_tag.get(tag, u) for tag, u in side.items() if tag not in self.dead}
            for side in (self.ours, self.enemies)
        )
        living = [self.ours[tag] for tag in self.seats if tag in self.ours]
        self.ready, jumps = await micro.ask(self.client, living, self.terrain) if living else (set(), {})
        grenades = micro.own_grenades(self.units)
        self.observation = np.zeros((self.seat_count, micro.OBS_SIZE), dtype=np.float32)
        self.targets = {}  # the enemies by tag of our unit, nearest first
        if not self.enemies:
            return
        for seat, tag in enumerate(self.seats):
            if tag in self.ours:
                unit = self.ours[tag]
                self.targets[tag] = sorted(self.enemies.values(), key=lambda e: micro.distance(unit, e))
                self.observation[seat] = self.visible * self.observers[tag].observe(
                    unit, self.targets[tag], grenades, tag in self.ready, self.frame, jumps=jumps[tag]
                )

    def _attack(self, units: list, others: list) -> list:
        """Orders to attack toward the nearest of the others, as the ladder bot does with units it was not trained on."""
        orders = []
        for unit in units:
            nearest = min(others, key=lambda o: micro.distance(unit, o))
            order = raw_pb2.ActionRawUnitCommand(unit_tags=[unit.tag], ability_id=AbilityId.ATTACK_ATTACK.value)
            order.target_world_space_pos.x, order.target_world_space_pos.y = nearest.pos.x, nearest.pos.y
            orders.append(order)
        return orders

    async def _step(self, actions: np.ndarray):
        orders = [
            micro.command(
                self.actions[int(actions[seat])], self.ours[tag], self.targets[tag], tag in self.ready,
                self.observers[tag].velocities,
            )
            for seat, tag in enumerate(self.seats) if tag in self.ours
        ]
        if self.steps % ORDER_EVERY == 0:
            allies = [u for tag, u in self.ours.items() if tag not in self.seats]
            orders += self._attack(allies, list(self.enemies.values()))
            orders += self._attack(list(self.enemies.values()), list(self.ours.values()))
        ours, enemies = self.ours, self.enemies
        await micro.send(self.client, orders)
        await self.client.step(micro.GAME_STEP)
        await self._observe_units()
        self.steps += 1
        await self._refresh_group()
        killed = len(ours) + len(enemies) - len(self.ours) - len(self.enemies)
        self.timer = 0 if killed else self.timer + 1

        won = self._result()
        rewards = self._rewards(ours, enemies)
        info = {}
        if won is not None:
            rewards[: len(self.seats)] += np.sign(won - 0.5)
            info = {
                "is_success": won == 1, "kind": self.kind, "defending": self.defending,
                "health": sum(map(_life, self.ours.values())) / self.own_total,
                "enemy_health": sum(map(_life, self.enemies.values())) / self.enemy_total,
                "decisions": self.steps,
            }
        return self.observation, rewards, won is not None, False, info

    def _result(self) -> float | None:
        """1 if we won, 0 if we lost, 0.5 if both sides got a point, None while the fight goes on."""
        if not self.ours or not self.enemies:
            return 0.5 if not self.ours and not self.enemies else float(bool(self.ours))
        if self.timer >= MAX_STEPS:
            return float(self.defending)
        return None

    def _rewards(self, ours: dict, enemies: dict) -> np.ndarray:
        """What the last decision was worth for each seat. ours, enemies: the living units before it."""
        lost = {tag: _life(u) - _life(self.enemies.get(tag)) for tag, u in enemies.items()}
        taken = {tag: _life(u) - _life(self.ours.get(tag)) for tag, u in ours.items()}
        dealt = damage_dealt(ours, self.ours, lost)
        group = sum(lost.values()) / self.enemy_total - OWN_DAMAGE_WEIGHT * sum(taken.values()) / self.own_total
        rewards = np.zeros(self.seat_count, dtype=np.float32)
        for seat, tag in enumerate(self.seats):
            rewards[seat] = (1 - OWN_PART) * group
            if tag in ours:
                # Scaled so that the own parts of a group add up to as much as if each unit did its share
                own = len(ours) * dealt.get(tag, 0) / self.enemy_total
                own -= OWN_DAMAGE_WEIGHT * taken[tag] / _full_life(ours[tag])
                rewards[seat] += OWN_PART * own
                if not self.defending:
                    rewards[seat] -= TIME_COST / MAX_STEPS
        return rewards


class GroupScript(RaidScript):
    """The policies to beat, for each seat on its own: attack the nearest enemy. The careful one also backs away from
    melee enemies while its weapon reloads, and heals away from the fight."""

    def _act(self, seat: int, obs: np.ndarray) -> int:
        slots = obs[micro.OWN_SIZE :].reshape(micro.N_ENEMIES, micro.ENEMY_SIZE)
        slots = slots[slots[:, self.enemy["present"]] > 0]
        if not self.careful or not len(slots):
            return micro.ATTACK
        health = obs[self.own["health"]]
        self.healing[seat] = health < self.LOW or self.healing[seat] and health < self.HEALED
        distances, reaches = slots[:, self.enemy["distance"]] * 10, slots[:, self.enemy["reach"]] * 10
        melee_near = (reaches < self.MELEE_REACH) & (distances < reaches + self.MARGIN)
        if self.healing[seat] or obs[self.own["cooldown"]] * 20 > 2 and melee_near.any():
            return self._away(obs, slots)
        return micro.ATTACK


def _life(unit) -> float:
    return unit.health + unit.shield if unit else 0.0


def _full_life(unit) -> float:
    return unit.health_max + unit.shield_max
