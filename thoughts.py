"""What the model saw, thought and decided during a replay, recomputed from the replay.

The replay holds the exact state of every unit, so the same model gives the same answers again. It also holds the
orders our unit really got, which tells how well that worked.
"""
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from sc2.ids.ability_id import AbilityId

import micro
import raids

THROWS = {micro.GRENADE: "throw at it", micro.GRENADE_AHEAD: "throw ahead", micro.GRENADE_HERE: "throw at feet"}
ACTIONS = [
    "keep", "move E", "move NE", "move N", "move NW", "move W", "move SW", "move S", "move SE",
    *(f"attack {i + 1}" for i in range(micro.N_ENEMIES)), *THROWS.values(), "attack worker",
]
# Models can lack some of today's actions, which their number tells
ACTION_SETS = {
    len(actions): actions
    for older in ((), ("workers",))
    for hidden in ((), ("targets",), ("throws",), ("targets", "throws"))
    for actions in [micro.available_actions(older + hidden)]
}
# In the replay of a raid, our unit appears this many frames before the first decision
RAID_WAIT = range(60, 168, micro.GAME_STEP)
RAID_TIME = list(micro.OWN_INPUTS).index("raid_time")
ATTACK_ORDER, THROW_ORDER = AbilityId.ATTACK_ATTACK.value, AbilityId.KD8CHARGE_KD8CHARGE.value


@dataclass
class Inputs:
    """The inputs of a model: older ones know fewer, but always the first of today's."""

    own: int
    enemy: int
    enemies: int

    @property
    def size(self) -> int:
        return self.own + self.enemy * self.enemies

    def pick(self, observations: np.ndarray) -> np.ndarray:
        """These inputs out of today's."""
        enemies = observations[:, micro.OWN_SIZE :].reshape(-1, micro.N_ENEMIES, micro.ENEMY_SIZE)
        enemies = enemies[:, : self.enemies, : self.enemy].reshape(len(observations), -1)
        return np.hstack([observations[:, : self.own], enemies])


INPUTS = [Inputs(micro.OWN_SIZE, micro.ENEMY_SIZE, micro.N_ENEMIES), Inputs(15, 15, 7), Inputs(15, 14, 7), Inputs(7, 6, 3)]


@dataclass
class Thought:
    frame: int  # of the fight
    enemies: list[int]  # tags, in the order of the inputs
    worker: int | None  # tag of the nearest one
    observation: np.ndarray
    layers: list[np.ndarray]  # what every neuron gives, by layer
    chances: np.ndarray  # of each of today's actions, 0 for those the model lacks
    value: float  # total reward the model expects from here on
    action: int  # the most likely one, which test fights always play
    recorded: int  # what the replay says happened
    spots: dict[int, tuple[float, float]]  # where each throw that is possible now would go, on the map
    thrown: tuple[float, float] | None  # where our unit threw a grenade, if it did


class Mind:
    """The model that played a replay."""

    def __init__(self, model: Path):
        from stable_baselines3 import PPO  # slow to load, and only needed here

        if not model.is_file():
            raise SystemExit(f"No model at {model}. Only replays in a best folder have theirs, for others add --model.")
        self.policy = PPO.load(model, device="cpu").policy
        size = self.policy.observation_space.shape[0]
        self.inputs = next((i for i in INPUTS if i.size == size), None)
        if not self.inputs:
            raise SystemExit(f"{model} has {size} inputs. Only models with {' or '.join(str(i.size) for i in INPUTS)} work.")
        linear = [m for m in self.policy.mlp_extractor.policy_net if hasattr(m, "weight")]
        self.actions = ACTION_SETS.get(self.policy.action_space.n)
        if not self.actions:
            raise SystemExit(f"{model} has {self.policy.action_space.n} actions, which matches no known set of them.")
        self.weights = [m.weight.detach().numpy() for m in [*linear, self.policy.action_net]]
        self.weights[-1] = self._spread(self.weights[-1].T).T
        if len(linear) != 2:
            raise SystemExit(f"{model} has {len(linear)} layers, but the drawing is made for 2.")

    def _spread(self, values: np.ndarray) -> np.ndarray:
        """Columns for the model's actions, put in the places of today's actions."""
        spread = np.zeros((len(values), micro.N_ACTIONS), values.dtype)
        spread[:, self.actions] = values
        return spread

    def think(self, observations: np.ndarray) -> tuple[list[np.ndarray], np.ndarray, np.ndarray]:
        """For each observation: the output of both layers, the chance of every action, and the expected reward."""
        import torch

        with torch.no_grad():
            tensor = torch.as_tensor(observations, dtype=torch.float32)
            layers, values = [], tensor
            for module in self.policy.mlp_extractor.policy_net:
                values = module(values)
                if not hasattr(module, "weight"):
                    layers.append(values.numpy())
            chances = self.policy.get_distribution(tensor).distribution.probs
            return layers, self._spread(chances.numpy()), self.policy.predict_values(tensor).numpy()[:, 0]

    def pushes(self, thought: Thought, layer: int) -> np.ndarray:
        """How much each value going into a layer pushes each of its neurons, as [neuron, value]."""
        return self.weights[layer] * [thought.observation, *thought.layers][layer]


def recall(
    mind: Mind, unit_data: dict, terrain: micro.Terrain, start: int, history: list, tag: int, enemies: set[int],
    raid: bool = False,
) -> list[Thought]:
    """The model's thoughts during one fight.

    history: the raw units and the actions of every game frame, starting at game frame `start`.
    tag, enemies: our unit and its opponents, also those that arrive later.
    raid: whether it is a raid as in training, where the model knows how much time is left."""
    # The model decides every few frames, but the replay does not say on which: take what fits its orders best
    options = []
    for first in range(micro.GAME_STEP):
        first += RAID_WAIT.start if raid else 0
        seen = _observe(mind, unit_data, terrain, start, history, tag, enemies, raid, first)
        for wait in range(len(RAID_WAIT)) if raid else (0,):
            # A raid has no more decisions than this, but its last frames may look like one more
            if not raid or len(seen) - wait <= raids.RAID_STEPS + 1:
                options.append(_think(mind, history, tag, seen[wait:][: raids.RAID_STEPS] if raid else seen))
    return max(options, key=lambda thoughts: (agreement(thoughts), len(thoughts)))


def agreement(thoughts: list[Thought]) -> float:
    """Share of decisions that match the orders in the replay."""
    return sum(t.action == t.recorded for t in thoughts) / len(thoughts) if thoughts else 0.0


def _observe(mind, unit_data, terrain, start, history, tag, enemies, raid, first) -> list[tuple]:
    """What the model knew at each decision, if the first one was at frame `first`: the frame, the tags in the enemy
    slots, the observation, our unit, its enemies and the command of every action."""
    observer = micro.Observer(unit_data, terrain)
    seen, thrown = [], None
    for frame, (units, actions) in enumerate(history):
        by_tag = {u.tag: u for u in units}
        grenades = micro.own_grenades(units)
        # The replay does not tell when the grenade is ready again, but it shows every throw, a frame late
        if any(c.ability_id == THROW_ORDER and tag in c.unit_tags for c in _orders(actions)):
            thrown = frame - 1
        if frame < first or (frame - first) % micro.GAME_STEP:
            continue
        unit = by_tag.get(tag)
        targets = [by_tag[e] for e in enemies if e in by_tag]
        if unit is None or not targets:
            break
        targets.sort(key=lambda e: micro.distance(unit, e))
        ready = thrown is None or frame - thrown >= micro.GRENADE_COOLDOWN
        observation = observer.observe(unit, targets, grenades, ready, start + frame, 1 if raid else None)
        commands = [micro.command(a, unit, targets, ready, observer.velocities) for a in range(micro.N_ACTIONS)]
        tags = [e.tag for e in micro.in_slots(targets)[: mind.inputs.enemies]]
        seen.append((frame, tags, observation, unit, targets, commands))
    return seen


def _think(mind, history, tag, seen: list[tuple]) -> list[Thought]:
    """What the model made of what it saw, from the first decision on."""
    if not seen:
        return []
    observations = np.array([observation for _, _, observation, *_ in seen])
    if observations[0, RAID_TIME]:
        observations[:, RAID_TIME] = 1 - np.arange(len(seen)) / raids.RAID_STEPS
    observations = mind.inputs.pick(observations)
    layers, chances, values = mind.think(observations)
    thoughts = []
    for i, (frame, tags, _, unit, targets, commands) in enumerate(seen):
        action = int(chances[i].argmax())
        # An order shows up in the frame after the decision
        orders = [c for _, actions in history[frame + 1 : frame + 1 + micro.GAME_STEP] for c in _orders(actions)]
        order = next((c for c in orders if tag in c.unit_tags), None)
        spots = {a: _spot(commands[a]) for a in THROWS if a in mind.actions and commands[a]}
        thoughts.append(Thought(
            frame, tags, _nearest_worker(targets), observations[i], [layer[i] for layer in layers], chances[i], float(values[i]), action,
            _recorded(order, unit, targets, spots, action) if order else _untraced(unit, commands[action], action),
            spots, _spot(order) if order and order.ability_id == THROW_ORDER else None,
        ))
    return thoughts


def _nearest_worker(targets: list) -> int | None:
    return next((e.tag for e in targets if e.unit_type in micro.WORKERS), None)


def _orders(actions: list) -> list:
    return [a.action_raw.unit_command for a in actions]


def _spot(command) -> tuple[float, float]:
    return command.target_world_space_pos.x, command.target_world_space_pos.y


def _untraced(unit, command, action: int) -> int:
    """What happened when the replay shows no order: the action if it would leave no trace, otherwise KEEP."""
    # An order that cannot be given leaves none, nor does one that repeats the current attack
    repeats = command and command.ability_id == ATTACK_ORDER and any(
        o.ability_id == ATTACK_ORDER and o.target_unit_tag == command.target_unit_tag for o in unit.orders
    )
    return action if command is None or repeats else micro.KEEP


def _recorded(order, unit, targets: list, spots: dict, action: int) -> int:
    """The policy action behind the order our unit got. Of throws that go to the same spot, the model's `action`."""
    if order.ability_id == ATTACK_ORDER:
        if action == micro.ATTACK_WORKER and order.target_unit_tag == _nearest_worker(targets):
            return action
        tags = [e.tag for e in micro.in_slots(targets)]
        return micro.ATTACK + tags.index(order.target_unit_tag) if order.target_unit_tag in tags else micro.KEEP
    spot = _spot(order)
    if order.ability_id == THROW_ORDER:
        errors = {a: math.dist(spot, s) for a, s in spots.items()}
        same = [a for a, error in errors.items() if error < min(errors.values()) + 0.1]
        return action if action in same else same[0] if same else micro.GRENADE
    return micro.MOVE + round(math.atan2(spot[1] - unit.pos.y, spot[0] - unit.pos.x) / (math.pi / 4)) % 8
