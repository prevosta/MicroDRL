"""Raids: one Reaper kills as many workers as it can in a mineral line that has some defense.

Everything about a raid that needs no running game. env.py plays them. The timings and their sources are in
.scratch/varied-fights/issues/05-mineral-line-raids.md.
"""
import math
from dataclasses import dataclass, replace

import numpy as np
from sc2.ids.unit_typeid import UnitTypeId

import micro

FASTER = 22.4  # game frames per second at the game speed "Faster"
RAID_STEPS = int(60 * FASTER) // micro.GAME_STEP  # decisions in a raid of 60 seconds
WORKER_COUNT = 16  # two for each mineral field
REAPER_COST = 3.0  # what losing the Reaper costs, in workers
DAMAGE_SHARE = 0.2  # of a worker's value, paid as it takes damage. The rest is for the kill
WORKER_REWARD = 0.2  # per worker, so that killing 10 is worth about as much as a won fight
START_DISTANCE = 20.0  # from the town hall to the edge of the base, where the Reaper starts
DEFENDED = 16.0  # defenders stay home while the Reaper is farther than this from the town hall
TIME_SHIFT = 3.0  # defenders arrive up to this many seconds earlier or later

# Mineral fields around a town hall that stands left of them, as on 5 of the 6 ladder maps in maps/
MINERALS = ((-0.5, -6), (0.5, -7), (2.5, -6), (5.5, -5), (6.5, -4), (6.5, -2), (7.5, -1), (6.5, 0))
HALL = np.array([48.5, 28.5])  # on the right side of the arena
ARENA_CENTER_X = 36.0

# What workers do when one of them is hit
REACTIONS = ("mine", "flee", "fight")
FLEE_RADIUS, FLEE_DISTANCE, FLEE_STEPS = 6.0, 8.0, 12
FIGHTERS, FIGHT_STEPS = 6, 22


@dataclass(frozen=True)
class Raid:
    hall: UnitTypeId
    worker: UnitTypeId
    # Each defender as (seconds after the start, {type: how likely})
    defenders: tuple[tuple[float, dict[UnitTypeId, float]], ...]
    goal: float = 1.0  # the raid goal: the net value to reach, in workers
    reactions: tuple[str, ...] = REACTIONS  # one is drawn for every raid

    def arrivals(self, rng) -> list[tuple[int, UnitTypeId]]:
        """The decision at which each defender arrives. Those that are there from the start are at 0."""
        arrivals = []
        for seconds, types in self.defenders:
            late = seconds + rng.uniform(-TIME_SHIFT, TIME_SHIFT) if seconds else 0.0
            unit_type = list(types)[rng.choice(len(types), p=list(types.values()))]
            arrivals.append((max(round(late * FASTER / micro.GAME_STEP), 0), unit_type))
        return arrivals

    def unit_types(self) -> set[int]:
        """The types that can be in enemy slots."""
        return {self.worker.value, *(t.value for _, types in self.defenders for t in types)}


RAIDS = {
    "raid zerg": Raid(
        UnitTypeId.HATCHERY, UnitTypeId.DRONE,
        (*((0.0, {UnitTypeId.ZERGLING: 1.0}),) * 4, (18.0, {UnitTypeId.QUEEN: 1.0})),
    ),
    "raid protoss": Raid(
        UnitTypeId.NEXUS, UnitTypeId.PROBE,
        (
            (4.5, {UnitTypeId.ADEPT: 0.75, UnitTypeId.ZEALOT: 0.25}),
            (24.0, {UnitTypeId.STALKER: 0.5, UnitTypeId.ADEPT: 0.5}),
        ),
    ),
    "raid terran": Raid(
        UnitTypeId.COMMANDCENTER, UnitTypeId.SCV,
        ((0.0, {UnitTypeId.MARINE: 1.0}), (14.0, {UnitTypeId.MARINE: 1.0})),
    ),
}


def _track(race: str, *defenders: int) -> dict[str, Raid]:
    """Levels of a raid with only the first defenders of RAIDS, starting without any.

    Workers that only mine come first: a beginner learns to kill those long before it copes with the other reactions."""
    raid = RAIDS[race]
    levels = {
        f"{race} 1:miners": replace(raid, defenders=(), goal=2.0, reactions=("mine",)),
        f"{race} 2:workers": replace(raid, defenders=(), goal=2.0),
    }
    for level, count in enumerate(defenders, 3):
        name = f"{count} defender{'s' * (count > 1)}"
        levels[f"{race} {level}:{name}"] = replace(raid, defenders=raid.defenders[:count])
    return levels


# Tracks for curriculum.py. Their last levels are the whole defense.
RAID_TRACKS = {
    "raid zerg": _track("raid zerg", 2, 4, 5),
    "raid protoss": _track("raid protoss", 1, 2),
    "raid terran": _track("raid terran", 1, 2),
}


class Base:
    """Where everything in a raid stands. The arena is mirrored and shifted at random."""

    def __init__(self, rng):
        self.side = rng.choice((-1, 1))  # 1 with the minerals on the right
        up = rng.choice((-1, 1))
        x, y = HALL + rng.integers(-2, 3, 2)
        self.hall = (float(ARENA_CENTER_X + self.side * (x - ARENA_CENTER_X)), float(y))
        self.minerals = [(self.hall[0] + self.side * dx, self.hall[1] + up * dy) for dx, dy in MINERALS]
        self.reaper = (self.hall[0] - self.side * START_DISTANCE, self.hall[1] + float(rng.uniform(-6, 6)))
        # Between the town hall and the minerals
        self.workers = (self.hall[0] + self.side * 4, self.hall[1] - up * 3)

    def entrance(self, rng) -> tuple[float, float]:
        """A spot in front of the town hall, for a defender to appear at."""
        return self.hall[0] - self.side * 4, self.hall[1] + float(rng.uniform(-3, 3))


class Workers:
    """Decides which workers stop mining when some are hit, and when they go back."""

    def __init__(self, rng, reactions: tuple[str, ...] = REACTIONS):
        self.reaction = reactions[rng.integers(len(reactions))]
        self.busy = {}  # the step at which each worker that is not mining goes back

    def react(self, step: int, reaper, workers: list, hit: set[int]) -> tuple[list[int], list]:
        """The tags of the workers that go back to mining now, and the workers that flee or fight from now on."""
        back = [w.tag for w in workers if self.busy.get(w.tag) == step]
        self.busy = {tag: until for tag, until in self.busy.items() if until > step}
        if not hit or self.reaction == "mine":
            return back, []
        if self.reaction == "flee":
            alarmed = [w for w in workers if micro.distance(reaper, w) <= FLEE_RADIUS or w.tag in hit]
            until = step + FLEE_STEPS
        else:
            fighting = sum(w.tag in self.busy for w in workers)
            idle = sorted((w for w in workers if w.tag not in self.busy), key=lambda w: micro.distance(reaper, w))
            alarmed, until = idle[: max(FIGHTERS - fighting, 0)], step + FIGHT_STEPS
        self.busy.update({w.tag: until for w in alarmed})
        alarmed_tags = {w.tag for w in alarmed}
        return [tag for tag in back if tag not in alarmed_tags], alarmed


def flee_to(reaper, worker) -> tuple[float, float]:
    """A spot away from the Reaper."""
    angle = math.atan2(worker.pos.y - reaper.pos.y, worker.pos.x - reaper.pos.x)
    x, y = worker.pos.x + FLEE_DISTANCE * math.cos(angle), worker.pos.y + FLEE_DISTANCE * math.sin(angle)
    return float(np.clip(x, 13, 59)), float(np.clip(y, 17, 39))


class RaidScript:
    """The policies to beat. Both retreat at low health and come back once healed.

    The simple one shoots the nearest worker until it dies. The careful one shoots defenders that are close first, and
    backs away from melee enemies while its weapon reloads."""

    LOW, HEALED = 20 / 60, 0.95
    CLOSE = 7.0  # defenders nearer than this are shot before workers
    MELEE_REACH, MARGIN = 3.0, 1.5

    def __init__(self, envs: int, careful: bool = False):
        self.careful, self.healing = careful, np.zeros(envs, dtype=bool)
        self.own = {name: i for i, name in enumerate(micro.OWN_INPUTS)}
        self.enemy = {name: i for i, name in enumerate(micro.ENEMY_INPUTS)}

    def __call__(self, observations: np.ndarray) -> np.ndarray:
        return np.array([self._act(i, obs) for i, obs in enumerate(observations)])

    def _act(self, env: int, obs: np.ndarray) -> int:
        health = obs[self.own["health"]]
        self.healing[env] = health < self.LOW or self.healing[env] and health < self.HEALED
        slots = obs[micro.OWN_SIZE : micro.ALLIES_START].reshape(micro.N_ENEMIES, micro.ENEMY_SIZE)
        slots = slots[slots[:, self.enemy["present"]] > 0]
        distances, reaches = slots[:, self.enemy["distance"]] * 10, slots[:, self.enemy["reach"]] * 10
        workers = slots[:, self.enemy["worker"]] > 0
        threats = ~workers | (distances < 2)
        if self.healing[env]:
            return self._away(obs, slots[threats])
        shoot = micro.ATTACK_WORKER
        aimed_at = slots[:, self.enemy["targeted"]] > 0
        if self.careful:
            if (distances[~workers] < self.CLOSE).any():
                shoot = micro.ATTACK
            if obs[self.own["cooldown"]] * 20 <= 2:
                return shoot
            if (threats & (reaches < self.MELEE_REACH) & (distances < reaches + self.MARGIN)).any():
                return self._away(obs, slots[threats])
        return micro.KEEP if aimed_at.any() else shoot

    def _away(self, obs: np.ndarray, slots: np.ndarray) -> int:
        """The move that ends farthest from the nearest enemy, and not against a wall."""
        enemies = slots[:, [self.enemy["x"], self.enemy["y"]]] * 10
        best, best_score = micro.KEEP, -math.inf
        for i, direction in enumerate(micro.DIRECTIONS):
            room = obs[self.own[f"wall_{direction}"]] * 10
            step = min(micro.MOVE_DISTANCE, room)
            spot = step * np.array([math.cos(i * math.pi / 4), math.sin(i * math.pi / 4)])
            nearest = min(np.hypot(*(enemies - spot).T), default=0.0)
            score = min(nearest, 12) + 0.3 * min(room, 6)
            if score > best_score:
                best, best_score = micro.MOVE + i, score
        return best
