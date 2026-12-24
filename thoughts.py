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

ACTIONS = ["keep", "move E", "move NE", "move N", "move NW", "move W", "move SW", "move S", "move SE", "attack", "grenade"]
ATTACK_ORDER = AbilityId.ATTACK_ATTACK.value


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


INPUTS = [Inputs(micro.OWN_SIZE, micro.ENEMY_SIZE, micro.N_ENEMIES), Inputs(7, 6, 3)]


@dataclass
class Thought:
    frame: int  # of the fight
    enemies: list[int]  # tags, in the order of the inputs
    observation: np.ndarray
    layers: list[np.ndarray]  # what every neuron gives, by layer
    chances: np.ndarray  # of each action
    value: float  # total reward the model expects from here on
    action: int  # the most likely one, which test fights always play
    recorded: int  # what the replay says happened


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
        self.weights = [m.weight.detach().numpy() for m in [*linear, self.policy.action_net]]
        if len(linear) != 2:
            raise SystemExit(f"{model} has {len(linear)} layers, but the drawing is made for 2.")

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
            return layers, chances.numpy(), self.policy.predict_values(tensor).numpy()[:, 0]

    def pushes(self, thought: Thought, layer: int) -> np.ndarray:
        """How much each value going into a layer pushes each of its neurons, as [neuron, value]."""
        return self.weights[layer] * [thought.observation, *thought.layers][layer]


def recall(mind: Mind, unit_data: dict, start: int, history: list, tag: int, enemies: set[int]) -> list[Thought]:
    """The model's thoughts during one fight.

    history: the raw units and the actions of every game frame, starting at game frame `start`.
    tag, enemies: our unit and its opponents."""
    # The model decides every few frames, but the replay does not say on which: take what fits its orders best
    options = [_recall(mind, unit_data, start, history, tag, enemies, first) for first in range(micro.GAME_STEP)]
    return max(options, key=agreement)


def agreement(thoughts: list[Thought]) -> float:
    """Share of decisions that match the orders in the replay."""
    return sum(t.action == t.recorded for t in thoughts) / len(thoughts) if thoughts else 0.0


def _recall(mind, unit_data, start, history, tag, enemies, first) -> list[Thought]:
    observer = micro.Observer(unit_data)
    frames, tags, observations, traces, thrown = [], [], [], [], None
    for frame, (units, _) in enumerate(history):
        by_tag = {u.tag: u for u in units}
        grenades = micro.own_grenades(units)
        # The replay does not tell when the grenade is ready again, but it shows every throw
        if grenades and (thrown is None or frame - thrown >= micro.GRENADE_COOLDOWN):
            thrown = frame
        if frame < first or (frame - first) % micro.GAME_STEP:
            continue
        unit = by_tag.get(tag)
        targets = [by_tag[e] for e in enemies if e in by_tag]
        if unit is None or not targets:
            break
        targets.sort(key=lambda e: micro.distance(unit, e))
        ready = thrown is None or frame - thrown >= micro.GRENADE_COOLDOWN
        observations.append(observer.observe(unit, targets, grenades, ready, start + frame))
        # Orders that cannot be given, or that repeat the current attack, leave no trace in the replay, like "keep"
        traces.append([micro.command(a, unit, targets, ready) is not None for a in range(micro.N_ACTIONS)])
        if any(o.ability_id == ATTACK_ORDER and o.target_unit_tag == targets[0].tag for o in unit.orders):
            traces[-1][micro.ATTACK] = False
        frames.append(frame)
        tags.append([e.tag for e in targets[: mind.inputs.enemies]])
    if not frames:
        return []
    observations = mind.inputs.pick(np.array(observations))
    layers, chances, values = mind.think(observations)
    thoughts = []
    for i, frame in enumerate(frames):
        action = int(chances[i].argmax())
        # An order shows up in the frame after the decision
        orders = [a for _, actions in history[frame + 1 : frame + 1 + micro.GAME_STEP] for a in actions]
        recorded = _recorded(orders, history[frame][0], tag)
        if recorded == micro.KEEP and not traces[i][action]:
            recorded = action
        parts = [layer[i] for layer in layers]
        thoughts.append(Thought(frame, tags[i], observations[i], parts, chances[i], float(values[i]), action, recorded))
    return thoughts


def _recorded(actions: list, units, tag: int) -> int:
    """The policy action behind the order our unit got, KEEP if it got none."""
    unit = next(u for u in units if u.tag == tag)
    for action in actions:
        command = action.action_raw.unit_command
        if tag not in command.unit_tags:
            continue
        if command.HasField("target_unit_tag"):
            return micro.ATTACK
        if command.HasField("target_world_space_pos"):
            x, y = command.target_world_space_pos.x - unit.pos.x, command.target_world_space_pos.y - unit.pos.y
            at_enemy = any(
                u.alliance == micro.ENEMY
                and math.hypot(u.pos.x - unit.pos.x - x, u.pos.y - unit.pos.y - y) < 0.5
                for u in units
            )
            # A move always aims at the same distance, unless a wall is in the way
            if at_enemy and abs(math.hypot(x, y) - micro.MOVE_DISTANCE) > 0.3:
                return micro.GRENADE
            return micro.MOVE + round(math.atan2(y, x) / (math.pi / 4)) % 8
    return micro.KEEP
