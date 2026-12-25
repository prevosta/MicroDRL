"""Stand-in with the shape of the real view.py: few inputs and actions, enough for Marines to learn something."""
import math

import numpy as np
from s2clientprotocol import raw_pb2
from sc2.ids.ability_id import AbilityId

SLOTS = 5
N_INPUTS, N_ACTIONS = 6 + 5 * SLOTS, 2 + 8 + SLOTS
ACTION_KINDS = {"keep": [0], "attack-move": [1], "move": range(2, 10), "attack enemy": range(10, 10 + SLOTS)}


class View:
    def __init__(self, unit_data, start_raw):
        self.reach = {u.unit_id: max((w.range for w in u.weapons), default=0) for u in unit_data}

    def reset(self):
        self.told = {}

    async def observe(self, client, observation, ours, missions, time_left):
        self.ours, self.missions = ours, missions
        self.enemies = [u for u in observation.raw_data.units if u.alliance == 4]
        inputs, allowed = np.zeros((len(ours), N_INPUTS), np.float32), np.zeros((len(ours), N_ACTIONS), bool)
        allowed[:, :10] = True
        self.slots = []
        for i, u in enumerate(ours):
            away = lambda e: math.hypot(e.pos.x - u.pos.x, e.pos.y - u.pos.y)
            near = sorted(self.enemies, key=away)[:SLOTS]
            self.slots.append(near)
            inputs[i, :6] = u.health / 50, u.weapon_cooldown / 15, time_left, len(ours) / 10, len(self.enemies) / 20, 1
            for k, e in enumerate(near):
                start = 6 + 5 * k
                inputs[i, start : start + 5] = (
                    (e.pos.x - u.pos.x) / 10, (e.pos.y - u.pos.y) / 10, away(e) / 10,
                    (e.health + e.shield) / 50, self.reach[e.unit_type] / 5,
                )
                allowed[i, 10 + k] = True
        return inputs, allowed

    def orders(self, actions) -> list:
        orders = []
        for u, near, action in zip(self.ours, self.slots, actions):
            order = raw_pb2.ActionRawUnitCommand(unit_tags=[u.tag], ability_id=AbilityId.ATTACK_ATTACK.value)
            told = int(action), near[action - 10].tag if action >= 10 else None
            if action == 0 or action == 1 and self.told.get(u.tag) == told or action >= 10 and self.told.get(u.tag) == told:
                continue
            self.told[u.tag] = told
            if action >= 10:
                order.target_unit_tag = near[action - 10].tag
            else:
                angle = (action - 2) * math.pi / 4
                x, y = (near[0].pos.x, near[0].pos.y) if action == 1 else (
                    u.pos.x + 3 * math.cos(angle), u.pos.y + 3 * math.sin(angle)
                )
                order.target_world_space_pos.x, order.target_world_space_pos.y = x, y
                if action > 1:
                    order.ability_id = AbilityId.MOVE_MOVE.value
            orders.append(order)
        return orders

    def way(self) -> np.ndarray:
        return np.array([
            max(math.dist((u.pos.x, u.pos.y), m.place) - m.radius, 0) for u, m in zip(self.ours, self.missions)
        ])
