"""The reference that every policy has to beat: a ladder bot whose units only attack-move.

Every unit gets an attack order to the position of its nearest enemy, so that it shoots whatever comes in range first.
"""
import math

from s2clientprotocol import raw_pb2, sc2api_pb2
from sc2.bot_ai import BotAI
from sc2.data import Race
from sc2.ids.ability_id import AbilityId
from sc2.player import Bot

EVERY = 16  # game frames between orders. Orders on every step could interrupt a shot
SELF, ENEMY = 1, 4  # raw_pb2.Alliance


def orders(units, enemies) -> sc2api_pb2.RequestAction:
    """units, enemies: raw units."""
    actions = []
    for unit in units:
        nearest = min(enemies, key=lambda e: math.hypot(e.pos.x - unit.pos.x, e.pos.y - unit.pos.y))
        order = raw_pb2.ActionRawUnitCommand(unit_tags=[unit.tag], ability_id=AbilityId.ATTACK.value)
        order.target_world_space_pos.x, order.target_world_space_pos.y = nearest.pos.x, nearest.pos.y
        actions.append(sc2api_pb2.Action(action_raw=raw_pb2.ActionRaw(unit_command=order)))
    return sc2api_pb2.RequestAction(actions=actions)


class AttackMove(BotAI):
    async def on_start(self):
        self.client.game_step = 4
        self.next_orders = 0

    async def on_step(self, iteration: int):
        raw = self.state.observation_raw.units
        units, enemies = ([u for u in raw if u.alliance == side] for side in (SELF, ENEMY))
        if units and enemies and self.state.game_loop >= self.next_orders:
            self.next_orders = self.state.game_loop + EVERY
            await self.client._execute(action=orders(units, enemies))


if __name__ == "__main__":
    from ladder import run_ladder_game

    run_ladder_game(Bot(Race.Terran, AttackMove()))
