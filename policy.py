"""The network that commands each unit, and its use in a game."""
import numpy as np
import torch
from stable_baselines3 import PPO
from stable_baselines3.common.policies import ActorCriticPolicy
from stable_baselines3.common.torch_layers import BaseFeaturesExtractor

import battle
import offers
import skills
from lessons import RULES
from missions import Mission, attack_the_enemy, known_to
from sight import Sight
from view import ATTACK_ENEMY, BLOCKS, ENEMIES, INPUTS, N_ACTIONS, N_INPUTS, View

BLOCKED = -1e8  # the score of an action that is impossible now


class InputsOnly(BaseFeaturesExtractor):
    """Takes the flags of the possible actions off the end of each observation, and remembers them.

    mark_weakest: the network also gets a flag per enemy slot, if that enemy is the weakest that the unit can shoot from
    where it stands. It is worked out here, so a model with it still sees the same observations as one without."""

    def __init__(self, observation_space, actions: int = N_ACTIONS, mark_weakest: bool = False):
        self.inputs = observation_space.shape[0] - actions
        super().__init__(observation_space, self.inputs + ENEMIES * mark_weakest)
        self.possible, self.mark_weakest = None, mark_weakest

    def forward(self, observations: torch.Tensor) -> torch.Tensor:
        inputs, self.possible = observations[:, : self.inputs], observations[:, self.inputs :] > 0.5
        return torch.cat([inputs, weakest_in_range(inputs, self.possible)], dim=1) if self.mark_weakest else inputs


def weakest_in_range(inputs: torch.Tensor, possible: torch.Tensor) -> torch.Tensor:
    """1 for each enemy slot with the least health of those that the unit may attack and has in range."""
    enemies = inputs[:, BLOCKS["enemies"]].reshape(len(inputs), ENEMIES, -1)
    gap, health = enemies[:, :, 5], enemies[:, :, 6]
    can = possible[:, ATTACK_ENEMY : ATTACK_ENEMY + ENEMIES] & (gap <= inputs[:, [INPUTS.index("unit.range")]])
    health = health.masked_fill(~can, torch.inf)
    return (can & (health == health.min(dim=1, keepdim=True).values)).to(inputs.dtype)


def take_over(policy: ActorCriticPolicy, old: ActorCriticPolicy):
    """Makes a policy play like an old one that has fewer inputs, or no marks: what is new counts nothing until it learns.

    New inputs are always the last ones, but the marks come after them."""
    weights, known = old.state_dict(), old.features_extractor.inputs
    added = policy.features_extractor.inputs - known
    for name, own in policy.state_dict().items():
        had = weights[name]
        if own.shape != had.shape:
            marks = own.shape[1] - had.shape[1] - added
            weights[name] = torch.cat(
                [had[:, :known], own.new_zeros(len(own), added), had[:, known:], own.new_zeros(len(own), marks)], dim=1)
    policy.load_state_dict(weights)


class PossibleActions(ActorCriticPolicy):
    """Never picks an action that is impossible now."""

    def __init__(self, *args, **options):
        super().__init__(*args, features_extractor_class=InputsOnly, **options)

    def _get_action_dist_from_latent(self, latent: torch.Tensor):
        scores = self.action_net(latent).masked_fill(~self.features_extractor.possible, BLOCKED)
        return self.action_dist.proba_distribution(action_logits=scores)


class Rule:
    """A rule written by hand, in the place of a model: it knows the same inputs."""

    def __init__(self, choose):
        self.choose = choose

    def predict(self, rows: np.ndarray, deterministic: bool = True):
        return np.array(self.choose(rows[:, :N_INPUTS], rows[:, N_INPUTS:] > 0.5)), None


class ModelPolicy:
    """A trained model as a script, for battle.Game.fight."""

    def __init__(self, game: battle.Game, path, fog: bool = False, draw: bool = False, advance: bool = False,
                 hold: bool = False, reach: bool = False, go_back: bool = False):
        """path: a model's file or a rule's name. fog: keep enemies from it that its units could not see in a real game.
        draw: choose actions by their probability, as in training, instead of the most likely one.
        advance: units whose mission is to attack or raid attack-move to its place while no enemy is known, whatever the model
        says. An enemy out of sight that the view still remembers is known.
        hold: units that defend then stand in the area of their mission, or come back to it, whatever the model says. And the
        model sees the mission to attack instead, as no model has learned to defend: .scratch/army-fights/defend.md
        reach: units on a raid then walk to its place until they are there or meet somebody, whatever the model says. And the model
        sees the mission to attack the same place instead, unless it was taught raids: .scratch/army-fights/raids.md
        go_back: units that are told to retreat then walk to the place, whatever the model says, as no model has learned it"""
        torch.set_num_threads(1)  # More are not faster for so few units, and would slow a training next to it
        self.game = game
        self.model = Rule(RULES[path]) if path in RULES else PPO.load(path, device="cpu")
        # A model from before some inputs were added gets only those that it knows: they are the first ones
        self.known = N_INPUTS if path in RULES else self.model.policy.features_extractor.inputs
        self.view, self.fog = View(game.unit_data, game.start_raw), fog
        self.abilities = offers.NAMES if path in RULES else offers.of(self.model, path)  # a model gets only those that it was taught
        self.view.left = frozenset(offers.NAMES) - set(self.abilities)
        self.draw, self.hold, self.reach = draw, hold, reach
        self.missing = [skills.advance] * advance + [skills.hold] * hold + [skills.reach_the_raid] * reach + [skills.go_back] * go_back  # rules for when the
        # model does not know what to do. The last one that says something is followed

    def reset(self):
        self.view.reset()
        self.withheld = set()  # names of the abilities that the model was not offered in this fight, though it could use them
        self.sight = Sight(list(self.game.theirs.values()), self.game.hidden_map) if self.fog else None

    def __call__(self, ours: list, theirs: list) -> list:
        return self.game.run(self.decide(ours, theirs))

    async def decide(self, ours: list, theirs: list) -> list:
        hidden, mission = frozenset(), None
        if self.fog:
            hidden, mission = self.sight.look(self.game.units, self.view.kinds, self.view.terrain)
        usual = mission or attack_the_enemy(theirs)
        told = self.game.told or usual
        shown = usual if self.hold else told
        if self.reach and told.kind == "raid" and "raid" not in known_to(self.model):
            shown = Mission("attack", told.place, told.radius)
        inputs, allowed = await self.view.observe(
            self.game.client, self.game.observation, ours, [shown] * len(ours), self.game.time_left, hidden
        )
        offered = offers.limit(inputs, allowed.copy(), self.abilities)
        self.withheld |= offers.withheld(inputs, allowed, offered)
        rows = np.concatenate([inputs[:, : self.known], offered], axis=1).astype(np.float32)
        actions = self.model.predict(rows, deterministic=not self.draw)[0]
        if shown != told:
            inputs = self.view.with_missions(inputs, [told] * len(ours))
        for rule in self.missing:
            said = rule(inputs, allowed)
            actions = np.where(said >= 0, said, actions)
        return self.view.orders(actions)
