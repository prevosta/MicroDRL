"""The network that commands each unit, and its use in a game."""
import numpy as np
import torch
from stable_baselines3 import PPO
from stable_baselines3.common.policies import ActorCriticPolicy
from stable_baselines3.common.torch_layers import BaseFeaturesExtractor

import battle
from lessons import RULES
from missions import attack_the_enemy
from sight import Sight
from view import N_ACTIONS, N_INPUTS, View

BLOCKED = -1e8  # the score of an action that is impossible now


class InputsOnly(BaseFeaturesExtractor):
    """Takes the flags of the possible actions off the end of each observation, and remembers them."""

    def __init__(self, observation_space, actions: int = N_ACTIONS):
        super().__init__(observation_space, observation_space.shape[0] - actions)
        self.possible = None

    def forward(self, observations: torch.Tensor) -> torch.Tensor:
        self.possible = observations[:, self.features_dim :] > 0.5
        return observations[:, : self.features_dim]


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

    def __init__(self, game: battle.Game, path, fog: bool = False, draw: bool = False):
        """path: a model's file or a rule's name. fog: keep enemies from it that its units could not see in a real game.
        draw: choose actions by their probability, as in training, instead of the most likely one."""
        torch.set_num_threads(1)  # More are not faster for so few units, and would slow a training next to it
        self.game = game
        self.model = Rule(RULES[path]) if path in RULES else PPO.load(path, device="cpu")
        self.view, self.fog = View(game.unit_data, game.start_raw), fog
        self.draw = draw

    def reset(self):
        self.view.reset()
        self.sight = Sight(list(self.game.theirs.values())) if self.fog else None

    def __call__(self, ours: list, theirs: list) -> list:
        time_left = 1 - self.game.frames / battle.TIME_LIMIT
        hidden, mission = frozenset(), None
        if self.fog:
            hidden, mission = self.sight.look(self.game.units, self.view.kinds, self.view.terrain)
        missions = [mission or attack_the_enemy(theirs)] * len(ours)
        inputs, allowed = self.game.run(
            self.view.observe(self.game.client, self.game.observation, ours, missions, time_left, hidden)
        )
        rows = np.concatenate([inputs, allowed], axis=1).astype(np.float32)
        return self.view.orders(self.model.predict(rows, deterministic=not self.draw)[0])
