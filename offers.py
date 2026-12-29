"""Which abilities a model is offered: only those that it was taught. It still knows of the others from its inputs.

A model that never learned what an ability does uses it at random: army/careful, which only learned Stimpack, turned
Hellions into Hellbats and back for whole fights. So a model's file holds the names of its abilities, as `abilities`.
Rules written by hand get all that the game offers.
"""
import hashlib
from pathlib import Path

import numpy as np

from abilities import ABILITIES
from view import AIMS, BLOCKS, N_ACTIONS, N_INPUTS, SLOTS, USE, about_ability

STIMPACK = "Stimpack (Marine)", "Stimpack (Marauder)"
# Models from before their files said it, by the start of the file's SHA-256. All that are not here were taught none
EARLIER = {
    "6253169f6835b9e2": STIMPACK,  # army/stim
    "15e2961f9ceff7d6": STIMPACK,  # army/careful
    # Their teacher never used the last three, but they were offered: these models learned not to
    "8762932dcf7f86b4": (*STIMPACK, "KD8 Charge", "Snipe", "EMP"),  # army/solo-1
    "7395d0cdd28875f4": (*STIMPACK, "KD8 Charge", "Snipe", "EMP"),  # army/solo-2
}
ALIKE = 2e-3  # inputs this near are the same: lessons keep them in 2 bytes, which moves one by up to 0.001
ORDERED = [a for a in ABILITIES if a.order is not None]
NAMES = [a.name for a in ORDERED]
SAME = 3  # the first inputs of an ability slot change during a fight. The others are the same for all who have the ability
ABOUT = np.clip(np.array([about_ability(a) for a in ORDERED], np.float32), -3, 3)  # as View does
CHUNK = 50_000  # rows looked at together, to save memory


def of(model, path: Path | None = None) -> tuple[str, ...]:
    """The names of the abilities that a model was taught. path: its file, by which earlier models are known."""
    if getattr(model, "abilities", None) is not None:
        return tuple(model.abilities)
    names = EARLIER.get(hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]) if path else None
    if names is None and path:
        print("The model's file does not say which abilities it was taught, so it is offered none", flush=True)
    return names or ()


def _in_slots(inputs: np.ndarray, name: str) -> np.ndarray:
    """Which ability slots hold this ability: [unit, slot]."""
    slots = inputs[:, BLOCKS["abilities"]].reshape(len(inputs), SLOTS, SAME + ABOUT.shape[1])[:, :, SAME:]
    return (np.abs(slots - ABOUT[NAMES.index(name)]) < ALIKE).all(axis=2)


def limit(inputs: np.ndarray, allowed: np.ndarray, names) -> np.ndarray:
    """Takes the use of all abilities but these out of `allowed`, in place, and returns it."""
    for start in range(0, len(inputs), CHUNK):
        some = slice(start, start + CHUNK)
        uses = allowed[some, USE:].reshape(-1, SLOTS, AIMS)
        rows = np.flatnonzero(uses.any(axis=(1, 2)))
        seen, kept = inputs[some][rows], np.zeros((len(rows), SLOTS), bool)
        for name in names:
            kept |= _in_slots(seen, name)
        uses[rows] *= kept[:, :, None]
        allowed[some, USE:] = uses.reshape(-1, N_ACTIONS - USE)
    return allowed


def limit_rows(rows: np.ndarray, names) -> np.ndarray:
    """The same for whole observations: inputs, and then a flag for each action."""
    limit(rows[:, :N_INPUTS], rows[:, N_INPUTS:], names)
    return rows


def withheld(inputs: np.ndarray, allowed: np.ndarray, offered: np.ndarray) -> set[str]:
    """The names of the abilities that `limit` took away: `allowed` is what the game offers, `offered` what is left."""
    units, uses = np.nonzero(allowed[:, USE:] & ~offered[:, USE:])
    return set(used(inputs[units], USE + uses))


def used(inputs: np.ndarray, actions: np.ndarray) -> dict[str, int]:
    """How often these actions use each ability, by name."""
    using = np.asarray(actions) >= USE
    inputs, slots = inputs[using], (np.asarray(actions)[using] - USE) // AIMS
    counts = {name: int(_in_slots(inputs, name)[np.arange(len(slots)), slots].sum()) for name in NAMES}
    return {name: count for name, count in counts.items() if count}
