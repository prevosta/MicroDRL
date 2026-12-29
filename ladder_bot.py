"""The bot for the micro arena on aiarena: a trained model commands our army, round after round.

build_zip.py packs this file as run.py, next to model.zip. It gets no help from battle.py's Game, which only knows fights
that it staged itself: the arena starts and ends the rounds. It has no fog, so every enemy is known from the start.
"""
import os
from pathlib import Path

# aiarena runs bots as a user without a name, and loading a model asks for it. This has to come before the other imports
os.environ.setdefault("USER", "bot")
os.environ.setdefault("TORCHINDUCTOR_CACHE_DIR", "/tmp/torch")

import numpy as np
import torch
from loguru import logger
from s2clientprotocol import sc2api_pb2
from sc2.bot_ai import BotAI
from sc2.data import Race
from sc2.ids.unit_typeid import UnitTypeId
from sc2.player import Bot
from stable_baselines3 import PPO

import attack_move
import battle
import offers
import policy  # noqa: F401, the model's file refers to it
import raiders
import skills
from missions import Mission, attack_the_enemy
from view import ATTACK_MOVE, ATTACK_PLACE, ENEMY, SELF, THROWN, View

ROUND = 960  # game frames that a round lasts after its start or its last kill. Then the defender wins
# What army/solo-6 was taught; all others attack-move. army/steady and army/careful were taught only the first two
TRAINED = {kind.value for kind in (UnitTypeId.MARINE, UnitTypeId.MARAUDER, UnitTypeId.REAPER, UnitTypeId.GHOST)}


class Rounds:
    """Notices new rounds, and knows the time left and the mission in each."""

    def __init__(self, walkable: np.ndarray):
        """walkable: [y, x]. The two armies start opposite each other in it."""
        y, x = np.nonzero(walkable)
        self.middle = np.array([x.min() + x.max() + 1, y.min() + y.max() + 1]) / 2
        self.tags, self.since, self.mission = set(), 0, None
        self.defended = None  # the mission to defend, once a commander gives one. The model still sees the other: see policy.py

    def update(self, frame: int, ours: list, theirs: list, killed: bool) -> bool:
        """Returns whether a new round has started. ours: our living units, at least one. theirs: the visible enemies.
        killed: whether a unit died since the last time."""
        tags = {u.tag for u in ours}
        new = not tags & self.tags
        self.tags = tags
        if new:
            start = np.mean([(u.pos.x, u.pos.y) for u in ours], axis=0)
            self.mission = Mission("attack", tuple(2 * self.middle - start), 3.0)
        if new or killed:
            self.since = frame
        if theirs:
            self.mission = attack_the_enemy(theirs)
        return new

    def time_left(self, frame: int) -> float:
        """As the model knows it: 1 is as long as a whole fight in training."""
        return max(ROUND - (frame - self.since), 0) / battle.TIME_LIMIT


def with_attack_moves(actions: np.ndarray, kinds: list[int], allowed: np.ndarray, others=frozenset()) -> np.ndarray:
    """The model's actions, but units of kinds that it was not trained with attack-move. allowed: [unit, action]. others: the
    numbers of units that the model does not command."""
    actions = np.array(actions)
    for i, kind in enumerate(kinds):
        if kind not in TRAINED and i not in others:
            actions[i] = ATTACK_MOVE if allowed[i, ATTACK_MOVE] else ATTACK_PLACE
    return actions


class LadderBot(BotAI):
    def __init__(self, model: Path):
        super().__init__()
        torch.set_num_threads(1)
        self.model = PPO.load(model, device="cpu")
        # A model from before some inputs were added gets only those that it knows: they are the first ones
        self.known = self.model.policy.features_extractor.inputs
        self.abilities = offers.of(self.model, model)
        self.withheld = set()  # names of the abilities that units had and the model was not offered
        self.view = self.rounds = None
        self.raids = []  # raiders.Raiders: a commander adds one for units that he sends on a raid, and takes it out to have them back

    async def on_start(self):
        self.client.game_step = battle.GAME_STEP
        data = await self.client._execute(data=sc2api_pb2.RequestData(unit_type_id=True))
        self.view = View(data.data.units, self.game_info._proto.start_raw)
        self.view.left = frozenset(offers.NAMES) - set(self.abilities)
        self.rounds = Rounds(self.view.terrain.walkable)

    async def on_step(self, iteration: int):
        raw = self.state.observation_raw
        ours, theirs = (
            [u for u in raw.units if u.alliance == side and u.unit_type not in THROWN
             and not self.view.kinds[u.unit_type].building and u.display_type == 1]
            for side in (SELF, ENEMY)
        )
        if not ours:
            return
        try:
            orders = await self._decide(raw, ours, theirs)
        except Exception:
            logger.exception("Micro failed, attack-moving instead")  # ladder_test.py looks for this
            if theirs:
                await self.client._execute(action=attack_move.orders(ours, theirs))
            return
        if orders:
            actions = [sc2api_pb2.Action(action_raw={"unit_command": order}) for order in orders]
            await self.client._execute(action=sc2api_pb2.RequestAction(actions=actions))

    async def _decide(self, raw, ours: list, theirs: list) -> list:
        frame = self.state.game_loop
        dead = set(raw.event.dead_units)
        if self.rounds.update(frame, ours, theirs, killed=bool(dead)):
            self.view.reset()
            self.raids = []
        on_raid = self._on_raids(frame, raw, ours, dead)
        inputs, allowed = await self.view.observe(
            self.client, self.state.observation, ours, [on_raid.get(u.tag, self.rounds.mission) for u in ours],
            self.rounds.time_left(frame)
        )
        told = inputs
        if self.rounds.defended:
            told = self.view.with_missions(inputs, [on_raid.get(u.tag, self.rounds.defended) for u in ours])
        others = {i for i, u in enumerate(ours) if u.tag in on_raid}
        return self.view.orders(with_attack_moves(self.choose(inputs, allowed, told), [u.unit_type for u in ours], allowed, others))

    def _on_raids(self, frame: int, raw, ours: list, dead: set) -> dict:
        """The missions of the units that are on a raid, by tag. It calls them back when it is time."""
        enemies = [u for u in raw.units if u.alliance == ENEMY and u.unit_type not in THROWN and u.display_type == 1]
        for raid in self.raids:
            raid.look(frame, ours, enemies, dead, self.view.kinds, self.view.terrain)
        return {tag: raid.told for raid in self.raids for tag in raid.tags}

    def choose(self, inputs: np.ndarray, allowed: np.ndarray, told: np.ndarray | None = None) -> np.ndarray:
        """The model's action for each unit, but without a known enemy it goes to the place of its attack, or stands in the
        area that it defends, as models then stand still or wander. The micro arena has no fog, so this is for real maps.
        Units on a raid follow the rule of raiders.py instead of the model.
        inputs: [unit, input], allowed: [unit, action], both as View makes them. told: the inputs with the mission that the units
        have, if the model is shown another."""
        offered = offers.limit(inputs, allowed.copy(), self.abilities)
        if new := offers.withheld(inputs, allowed, offered) - self.withheld:
            self.withheld |= new
            logger.info(f"Not offered to the model, as it was not taught them: {', '.join(sorted(new))}")
        rows = np.concatenate([inputs[:, : self.known], offered], axis=1).astype(np.float32)
        actions = self.model.predict(rows, deterministic=True)[0]
        for rule in (skills.advance, skills.hold):
            said = rule(inputs if told is None else told, allowed)
            actions = np.where(said >= 0, said, actions)
        return raiders.by_the_rule(actions, inputs if told is None else told, allowed)


if __name__ == "__main__":
    from ladder import run_ladder_game

    print(run_ladder_game(Bot(Race.Terran, LadderBot(Path(__file__).with_name("model.zip")), "MicroDRL")))
