"""Fights to learn from: our units are commanded by a policy, the enemy by a script, which attack-moves unless the name
of the fight says another one.

ArmyEnv is one game. Each unit of ours has a seat, and gets its own observation and reward: seats.py makes a row of its
own for each. An observation is what view.py tells about a unit, followed by a 1 for every action it can do now.
"""
from pathlib import Path

import gymnasium as gym
import numpy as np

import battle
from army_test import fight_and_opponent
from missions import attack_the_enemy
from sight import Sight
from view import ACTION_KINDS, N_ACTIONS, N_INPUTS, View

FIGHTS_PER_GAME = 50  # then the next map. A change takes about 4 seconds, in which the other games wait
PLACES = 8  # of each kind, on each map. Chosen anew for every game

OWN_PART = 0.5  # share of the reward for damage that is for what a unit did itself. The rest is for the whole army
TAKEN = 0.5  # what losing our life costs, next to 1 for the same share of the enemy's. Below 1, so that fighting pays
WON = 1.0
MISSION = 0.3  # for killing every enemy, less for a part of their value
CLOSER = 0.1  # for walking all the way to the place of the mission


def life(unit) -> float:
    return unit.health + unit.shield if unit else 0.0


def damage_dealt(before: dict, now: dict, lost: dict[int, float]) -> dict[int, float]:
    """The damage that each of our units dealt with its weapon, by tag.

    before, now: our living units by tag, one decision apart. lost: the life each enemy lost in between, by tag. Units
    that shot at the same enemy share its loss. Damage by abilities and splash belongs to nobody."""
    shooters = {}
    for tag, unit in before.items():
        # The weapon was used if its cooldown went up. A unit that died may have shot, but its cooldown is unknown
        if tag in now and now[tag].weapon_cooldown > unit.weapon_cooldown:
            target = now[tag].engaged_target_tag or unit.engaged_target_tag
            if lost.get(target, 0) > 0:
                shooters.setdefault(target, []).append(tag)
    return {tag: lost[target] / len(tags) for target, tags in shooters.items() for tag in tags}


class Reward:
    """What each decision was worth for each seat, during one fight."""

    def __init__(self, seats: list[int], ours: dict, theirs: dict, ways: np.ndarray,
                 own_part: float | None = None):
        """seats: the tags of our units. ways: how far each of them is from the place of its mission.
        own_part: another share than OWN_PART."""
        self.own_part = OWN_PART if own_part is None else own_part
        self.seats, self.ours, self.theirs = seats, ours, theirs
        self.our_life, self.their_life = (sum(map(life, side.values())) for side in (ours, theirs))
        self.full = {tag: life(unit) for tag, unit in ours.items()}
        self.first = dict(zip(seats, np.maximum(ways, 1.0)))
        self.nearest = dict(zip(seats, ways))

    def step(self, ours: dict, theirs: dict) -> np.ndarray:
        """For damage. ours, theirs: the units that live now."""
        lost = {tag: life(unit) - life(theirs.get(tag)) for tag, unit in self.theirs.items()}
        taken = {tag: life(unit) - life(ours.get(tag)) for tag, unit in self.ours.items()}
        dealt = damage_dealt(self.ours, ours, lost)
        army = sum(lost.values()) / self.their_life - TAKEN * sum(taken.values()) / self.our_life
        # Scaled so that the units' own parts are on average what the army gets
        own = np.array([
            len(self.seats) * dealt.get(tag, 0) / self.their_life - TAKEN * taken.get(tag, 0) / self.full[tag]
            for tag in self.seats
        ])
        self.ours, self.theirs = ours, theirs
        return (1 - self.own_part) * army + self.own_part * own

    def closer(self, ways: np.ndarray, seats: list[int] | None = None) -> np.ndarray:
        """For being closer to the place of the mission than ever before. ways: of the units in these seats, by default
        of all that live. Units in a Medivac are not among them."""
        reward = np.zeros(len(self.seats))
        if seats is None:
            seats = [i for i, tag in enumerate(self.seats) if tag in self.ours]
        for i, way in zip(seats, ways):
            tag = self.seats[i]
            reward[i] = CLOSER * max(self.nearest[tag] - way, 0) / self.first[tag]
            self.nearest[tag] = min(self.nearest[tag], way)
        return reward

    @staticmethod
    def end(won: bool, killed: float) -> float:
        """For how the fight ended, the same for every seat. killed: the share of the enemy's value that died."""
        return (WON if won else -WON) + MISSION * killed


class ArmyEnv(gym.Env):
    """Observations are [seat, input], actions and rewards [seat]. Seats without a living unit, or with one in a Medivac,
    see only zeros."""

    # Of one seat, as seats.py makes rows of them
    observation_space = gym.spaces.Box(-np.inf, np.inf, (N_INPUTS + N_ACTIONS,), np.float32)
    action_space = gym.spaces.Discrete(N_ACTIONS)
    resting = False  # the game stands still and all seats are empty until the next reset. For a game that a lesson needs no more
    per_game = None  # battles until the next map, if not FIGHTS_PER_GAME

    def __init__(
        self, fights: dict, maps: list[Path], seats: int, game=None, number: int = 0, fog: bool = False,
        own_part: float = OWN_PART, game_heals: bool = False,
    ):
        """fights: from army_test.py, by name, which may say who commands the enemies: see fight_and_opponent. One is picked at random for each battle, and so are
        places. The maps come in turn. number: of this game among those side by side, which start on different maps.
        fog: units do not know about enemies that none of them could see in a real game. The reward still counts
        them. game_heals: Medivacs heal by themselves, as in tests for a model that was not taught to heal."""
        self.fights, self.maps, self.seats = fights, maps, seats
        self.game = game or battle.Game()
        self.played, self.turn, self.fog, self.own_part = 0, number, fog, own_part
        self.by_itself = frozenset({"Heal"} if game_heals else ())

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        rng = self.np_random
        if self.played % (self.per_game or FIGHTS_PER_GAME) == 0:
            self.map = self.maps[self.turn % len(self.maps)]
            self.turn += 1
            self._start(rng)
            self.view = View(self.game.unit_data, self.game.start_raw)
            self.view.left = self.by_itself
        self.played += 1
        self.kind = str(rng.choice(list(self.fights)))
        self._stage(rng)
        self.view.reset()
        self.tags = sorted(self.game.ours)
        self.picked = np.zeros(N_ACTIONS, dtype=int)
        observation = self._observe()
        self._begin_reward()
        return observation, {}

    def _start(self, rng):
        """Go to the map."""
        self.game.start(self.map, seed=int(rng.integers(2**31)))
        self.places = self.game.ground.places(PLACES, seed=int(rng.integers(2**31)))
        self.enemies = {name: battle.SCRIPTS[fight_and_opponent(name)[1]](self.game.types) for name in self.fights}

    def _stage(self, rng):
        """Set up a battle of the kind that was picked."""
        self.fight, self.place = self.fights[self.kind], self.places[rng.integers(len(self.places))]
        self.side = int(rng.integers(1, 3))
        self.game.stage(
            self.fight.ours, self.fight.theirs, self.place, self.side, int(rng.integers(2**31)),
            upgrades=self.fight.upgrades,
        )
        self.enemy = self.enemies[self.kind]
        self.enemy.reset()
        self.sight = Sight(list(self.game.theirs.values())) if self.fog else None

    def _begin_reward(self):
        self.reward = Reward(self.tags, self.game.ours, self.game.theirs, self.view.way(), self.own_part)

    def _know(self) -> tuple:
        """What our units know: the tags of the enemies out of sight, their mission, and the time that is left."""
        time_left = 1 - self.game.frames / battle.TIME_LIMIT
        if self.fog:
            return *self.sight.look(self.game.units, self.view.kinds, self.view.terrain), time_left
        return frozenset(), attack_the_enemy(list(self.game.theirs.values())), time_left

    def _observe(self) -> np.ndarray:
        outside = self.game.outside
        living = [outside[tag] for tag in self.tags if tag in outside]
        hidden, mission, time_left = self._know()
        inputs, allowed = self.game.run(
            self.view.observe(
                self.game.client, self.game.observation, living, [mission] * len(living), time_left, hidden
            )
        )
        self.living = [i for i, tag in enumerate(self.tags) if tag in outside]
        observation = self._nobody()
        observation[self.living] = np.concatenate([inputs, allowed], axis=1)
        return observation

    def _nobody(self) -> np.ndarray:
        return np.zeros((self.seats, N_INPUTS + N_ACTIONS), dtype=np.float32)

    def step(self, actions):
        if self.resting:
            return self._nobody(), np.zeros(self.seats, dtype=np.float32), False, False, {}
        actions = np.asarray(actions)[self.living]
        np.add.at(self.picked, actions, 1)
        enemies = self.enemy(list(self.game.theirs.values()), list(self.game.outside.values()))
        self.game.step(self.view.orders(actions) + enemies)
        rewards = np.zeros(self.seats, dtype=np.float32)
        used = slice(len(self.tags))
        rewards[used] = self.reward.step(self.game.ours, self.game.theirs)
        if not self.game.over:
            observation = self._observe()
            rewards[used] += self.reward.closer(self.view.way(), self.living)
            return observation, rewards, False, False, {}
        info = self._info()
        rewards[used] += self.reward.end(info["won"], 1 - info["theirs_value_left"] / info["theirs_value"])
        return self._nobody(), rewards, True, False, info

    def _info(self) -> dict:
        """How the fight went, with how often our units picked each kind of action."""
        result, value = self.game.result(), self.game.types.army_value
        return {
            "fight": self.kind, "map": self.map.stem, "place": self.place.kind, "side": self.side,
            "won": result["won"], "end": result["end"], "frames": result["frames"],
            "ours_value": value(self.fight.ours), "theirs_value": value(self.fight.theirs),
            "ours_value_left": value(result["ours_left"]), "theirs_value_left": value(result["theirs_left"]),
            "decisions": result["frames"] // battle.GAME_STEP,
            "picked": {kind: int(self.picked[list(numbers)].sum()) for kind, numbers in ACTION_KINDS.items()},
        }

    def close(self):
        self.game.close()
