"""Raids to learn from, beside the fights of army_env.py. Only for lessons: a raid has no reward yet."""
from pathlib import Path

import numpy as np

import battle
from army_env import ArmyEnv
from missions import TurnBack
from raid_test import BASES
from raids import Defence, RaidGame, starts_of
from sight import Sight
from view import ACTION_KINDS

RAIDS_PER_GAME = 15  # then the next map. A raid takes longer than a fight, and there are fewer of them
ORDER = TurnBack(share=1.0)  # as in the tests that a model has to pass, and as our bot raids


class RaidEnv(ArmyEnv):
    """One game with raids, with the seats and observations of ArmyEnv. The second player has a StarCraft II of its own, and its
    ports are fixed, so only one of the games side by side can be this one.

    Our units know what they do in the test: the map is hidden, and a commander calls them back. The bases are not those of the test."""

    per_game = RAIDS_PER_GAME

    def __init__(self, raids: dict, maps: list[Path], seats: int, game=None, second=None, number: int = 0):
        """raids: from raid_test.py, by name."""
        super().__init__(raids, maps, seats, game or RaidGame(), number, fog=True)
        self.game.turn_back, self.second = ORDER, second or Defence()
        self.bases = {}  # by map: it takes a while to find the ways to them

    def _start(self, rng):
        self.game.start(self.map, seed=int(rng.integers(2**31)), second=self.second, hidden_map=True)
        if self.map not in self.bases:
            self.bases[self.map] = self.game.bases(None)[BASES:]
            if not self.bases[self.map]:
                raise RuntimeError(f"{self.map.stem} has no base besides those of the test")

    def _stage(self, rng):
        self.fight = self.fights[self.kind]
        bases = self.bases[self.map]
        for _ in range(100):  # not every base has every start
            number, seed = (int(rng.integers(n)) for n in (len(bases), 2**31))
            starts = [s for s in starts_of(self.fight, bases[number], number, seed) if s[2]]
            if starts:
                break
        else:
            raise RuntimeError(f"No start for {self.kind} on {self.map.stem}")
        self.base, (self.way, _, start) = bases[number], starts[rng.integers(len(starts))]
        self.game.stage_raid(self.fight, self.base, start, seed)
        self.sight = Sight(list(self.game.theirs.values()), hidden_map=True)

    def _know(self) -> tuple:
        hidden, _ = self.sight.look(self.game.units, self.view.kinds, self.view.terrain)
        return hidden, self.game.told, self.game.time_left

    def _begin_reward(self):
        """There is none."""

    def step(self, actions):
        nothing = np.zeros(self.seats, dtype=np.float32)
        if self.resting:
            return self._nobody(), nothing, False, False, {}
        actions = np.asarray(actions)[self.living]
        np.add.at(self.picked, actions, 1)
        self.game.step(self.view.orders(actions))  # the second player gives its orders there
        if not self.game.over:
            return self._observe(), nothing, False, False, {}
        return self._nobody(), nothing, True, False, self._info()

    def _info(self) -> dict:
        result = self.game.result()
        return {
            "fight": self.kind, "map": self.map.stem, "place": self.base.place.name, "way": self.way,
            "won": result["net_value"] > 0, "net_value": result["net_value"], "workers_killed": result["workers_killed"],
            "called_back": bool(result["called_back"]), "end": result["end"], "frames": result["frames"],
            "decisions": result["frames"] // battle.GAME_STEP,
            "picked": {kind: int(self.picked[list(numbers)].sum()) for kind, numbers in ACTION_KINDS.items()},
        }
