"""Fights that get harder as the policy wins them.

Each track is one mix of enemies, growing by one unit per level. Tracks advance separately, so a level that cannot be
won holds up only its own track.
"""
import json
from collections import deque
from pathlib import Path

from sc2.ids.unit_typeid import UnitTypeId
from stable_baselines3.common.callbacks import BaseCallback

WINDOW = 30  # latest fights of a level that decide whether it is mastered
MASTERED = 0.8  # share of them to win
NEWEST = 0.5  # share of a track's fights at its current level. The rest repeats earlier levels, against forgetting


def _track(growing: UnitTypeId, most: int, *always: UnitTypeId) -> dict:
    """Levels with 1 to `most` units of the growing type, by name, as enemy groups for env.py."""
    return {
        "+".join([t.name.lower() for t in always] + [f"{n} {growing.name.lower()}"]): [
            *((t, 1, 1) for t in always),
            (growing, n, n),
        ]
        for n in range(1, most + 1)
    }


# The last levels are beyond what the scripts of .scratch/model-inputs/facts.md could win. An enemy Reaper is missing on
# purpose: it is held out for testing.
TRACKS = {
    "zerglings": _track(UnitTypeId.ZERGLING, 12),
    "zealots": _track(UnitTypeId.ZEALOT, 3),
    "zealot+zerglings": _track(UnitTypeId.ZERGLING, 6, UnitTypeId.ZEALOT),
    "marines": _track(UnitTypeId.MARINE, 3),
    "marine+zerglings": _track(UnitTypeId.ZERGLING, 4, UnitTypeId.MARINE),
}
ALL_LEVELS = {name: group for track in TRACKS.values() for name, group in track.items()}


class Curriculum:
    def __init__(self, levels: dict | None = None):
        """levels: the current level of each track, counting from 0."""
        self.levels = {track: (levels or {}).get(track, 0) for track in TRACKS}
        self.results = {track: deque(maxlen=WINDOW) for track in TRACKS}

    def current(self, track: str) -> str:
        return list(TRACKS[track])[self.levels[track]]

    def record(self, kind: str, won: bool) -> str | None:
        """Count a finished fight. Returns the track that moved up a level, if any."""
        for track, results in self.results.items():
            if kind != self.current(track):
                continue
            results.append(won)
            mastered = len(results) == WINDOW and sum(results) >= MASTERED * WINDOW
            if mastered and self.levels[track] < len(TRACKS[track]) - 1:
                self.levels[track] += 1
                results.clear()
                return track
        return None

    def weights(self) -> dict[str, float]:
        """How often to play each unlocked fight. Every track gets the same share."""
        weights = {}
        for track, level in self.levels.items():
            *earlier, newest = list(TRACKS[track])[: level + 1]
            weights[newest] = (NEWEST if earlier else 1) / len(TRACKS)
            for name in earlier:
                weights[name] = (1 - NEWEST) / len(earlier) / len(TRACKS)
        return weights


class CurriculumCallback(BaseCallback):
    """Moves the training envs through the curriculum, and saves how far it is for --resume."""

    def __init__(self, path: Path, resume: bool):
        super().__init__()
        self.path = path
        self.curriculum = Curriculum(json.loads(path.read_text()) if resume and path.exists() else None)

    def _on_training_start(self):
        self._apply()

    def _on_step(self) -> bool:
        for done, info in zip(self.locals["dones"], self.locals["infos"]):
            track = self.curriculum.record(info["kind"], info["is_success"]) if done else None
            if track:
                print(f"Curriculum: {track} up to {self.curriculum.current(track)}, step {self.num_timesteps}", flush=True)
                self._apply()
        return True

    def _on_rollout_end(self):
        for track, level in self.curriculum.levels.items():
            self.logger.record(f"curriculum/{track}", level + 1)

    def _apply(self):
        weights = self.curriculum.weights()
        self.training_env.env_method("set_fights", {name: ALL_LEVELS[name] for name in weights}, list(weights.values()))
        self.path.write_text(json.dumps(self.curriculum.levels, indent=2))
