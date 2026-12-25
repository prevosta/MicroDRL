"""Fights that get harder as the policy wins them.

Each track is one enemy group that gains one unit or one upgrade per level. Tracks advance separately, so a level that
cannot be won holds up only its own track. Tracks with upgrades open once a level without them is mastered.
"""
import json
from collections import deque
from pathlib import Path

from sc2.ids.unit_typeid import UnitTypeId
from stable_baselines3.common.callbacks import BaseCallback

from raids import RAID_TRACKS

WINDOW = 30  # latest fights of a level that decide whether it is mastered
MASTERED = 0.8  # share of them to win
RAID_SHARE = 0.3  # of a raid track, next to 1 for a track of fights. A raid takes about 3 times the decisions of a fight
NEWEST = 0.5  # share of a track's fights at its current level. The rest repeats earlier levels, against forgetting


def _track(growing: UnitTypeId, most: int, *always: UnitTypeId, prefix: str = "") -> dict:
    """Levels with 1 to `most` units of the growing type, by name, as enemy groups for env.py."""
    return {
        prefix + "+".join([t.name.lower() for t in always] + [f"{n} {growing.name.lower()}"]): [
            *((t, 1, 1) for t in always),
            (growing, n, n),
        ]
        for n in range(1, most + 1)
    }


# Upgrades by name in the game's data, with a short name. Each level adds the next one to those before it.
UPGRADE_ORDER = {
    "zealot upgrades": (UnitTypeId.ZEALOT, 1, {
        "ProtossGroundWeaponsLevel1": "weapons",
        "ProtossGroundArmorsLevel1": "armor",
        "ProtossShieldsLevel1": "shields",
        "Charge": "charge",
    }),
    "zergling upgrades": (UnitTypeId.ZERGLING, 3, {
        "ZergMeleeWeaponsLevel1": "weapons",
        "ZergGroundArmorsLevel1": "armor",
        "zerglingattackspeed": "adrenal",
        "zerglingmovementspeed": "speed",
    }),
    "marine upgrades": (UnitTypeId.MARINE, 1, {
        "TerranInfantryArmorsLevel1": "armor",
        "TerranInfantryWeaponsLevel1": "weapons",
        "ShieldWall": "shield",
        "Stimpack": "stim",
    }),
}


def _upgrade_tracks() -> tuple[dict, dict]:
    """The tracks of UPGRADE_ORDER, and the upgrades of each of their levels."""
    tracks, upgrades = {}, {}
    for track, (unit_type, count, names) in UPGRADE_ORDER.items():
        tracks[track] = {}
        for n, newest in enumerate(names.values(), 1):
            level = f"{count} {unit_type.name.lower()} {n}:{newest}"
            tracks[track][level] = [(unit_type, count, count)]
            upgrades[level] = list(names)[:n]
    return tracks, upgrades


UPGRADE_TRACKS, UPGRADES = _upgrade_tracks()
# These outrun a Reaper, so they get a track of their own, starting from one
FAST_ZERGLINGS = _track(UnitTypeId.ZERGLING, 6, prefix="fast ")
UPGRADES |= {level: ["zerglingmovementspeed"] for level in FAST_ZERGLINGS}

# The last levels are beyond what the scripts of .scratch/model-inputs/facts.md could win.
TRACKS = {
    "zerglings": _track(UnitTypeId.ZERGLING, 12),
    "zealots": _track(UnitTypeId.ZEALOT, 3),
    "zealot+zerglings": _track(UnitTypeId.ZERGLING, 6, UnitTypeId.ZEALOT),
    "marines": _track(UnitTypeId.MARINE, 3),
    "marine+zerglings": _track(UnitTypeId.ZERGLING, 4, UnitTypeId.MARINE),
    "reapers": _track(UnitTypeId.REAPER, 2),
    **UPGRADE_TRACKS,
    "fast zerglings": FAST_ZERGLINGS,
}
# The track and level to master before a track opens. The others are open from the start.
OPENS_AFTER = {
    "zealot upgrades": ("zealots", "1 zealot"),
    "zergling upgrades": ("zerglings", "3 zergling"),
    "marine upgrades": ("marines", "1 marine"),
    "fast zerglings": ("zerglings", "3 zergling"),
}
ALL_LEVELS = {name: group for track in TRACKS.values() for name, group in track.items()}
RAID_LEVELS = {name: raid for track in RAID_TRACKS.values() for name, raid in track.items()}


class Curriculum:
    def __init__(self, levels: dict | None = None, raids: bool = False):
        """levels: the current level of each track, counting from 0.
        raids: play raids too. They are mastered by reaching their goals, as they cannot be won."""
        self.tracks = TRACKS | RAID_TRACKS if raids else TRACKS
        self.levels = {track: (levels or {}).get(track, 0) for track in self.tracks}
        self.results = {track: deque(maxlen=WINDOW) for track in self.tracks}

    def current(self, track: str) -> str:
        return list(self.tracks[track])[self.levels[track]]

    def is_open(self, track: str) -> bool:
        if track not in OPENS_AFTER:
            return True
        first, level = OPENS_AFTER[track]
        return self.levels[first] > list(TRACKS[first]).index(level)

    def record(self, kind: str, won: bool) -> str | None:
        """Count a finished fight. Returns the track that moved up a level, if any."""
        for track, results in self.results.items():
            if kind != self.current(track):
                continue
            results.append(won)
            mastered = len(results) == WINDOW and sum(results) >= MASTERED * WINDOW
            if mastered and self.levels[track] < len(self.tracks[track]) - 1:
                self.levels[track] += 1
                results.clear()
                return track
        return None

    def weights(self) -> dict[str, float]:
        """How often to play each level of the open tracks. All tracks of fights get the same share, those of raids less."""
        weights = {}
        shares = {t: RAID_SHARE if t in RAID_TRACKS else 1.0 for t in self.tracks if self.is_open(t)}
        for track, share in shares.items():
            share /= sum(shares.values())
            *earlier, newest = list(self.tracks[track])[: self.levels[track] + 1]
            weights[newest] = (NEWEST if earlier else 1) * share
            for name in earlier:
                weights[name] = (1 - NEWEST) / len(earlier) * share
        return weights


class CurriculumCallback(BaseCallback):
    """Moves the training envs through the curriculum, and saves how far it is for --resume."""

    def __init__(self, path: Path, resume: bool, raids: bool):
        super().__init__()
        self.path = path
        self.curriculum = Curriculum(json.loads(path.read_text()) if resume and path.exists() else None, raids)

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
            self.logger.record(f"curriculum/{track}", level + 1 if self.curriculum.is_open(track) else 0)

    def _apply(self):
        weights, levels = self.curriculum.weights(), ALL_LEVELS | RAID_LEVELS
        self.training_env.env_method("set_fights", {name: levels[name] for name in weights}, list(weights.values()))
        self.path.write_text(json.dumps(self.curriculum.levels, indent=2))
