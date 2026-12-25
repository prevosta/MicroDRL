"""Ladder bot: the trained policy controls Reapers, every other unit attack-moves."""
from pathlib import Path

from loguru import logger
from sc2.bot_ai import BotAI
from sc2.ids.unit_typeid import UnitTypeId
from stable_baselines3 import PPO

import micro

MODEL = Path(__file__).parent / "model.zip"
TRAINED = {UnitTypeId.REAPER.value}
ENGAGE_RANGE = 45  # training fights start up to this far apart


class MicroBot(BotAI):
    def __init__(self):
        super().__init__()
        self.policy = PPO.load(MODEL, device="cpu")
        if self.policy.observation_space.shape != (micro.OBS_SIZE,) or self.policy.action_space.n != micro.N_ACTIONS:
            raise ValueError(f"{MODEL} was trained with other inputs or actions than those of this micro.py")
        self.observers = {}  # by unit tag

    async def on_start(self):
        self.client.game_step = micro.GAME_STEP
        self.structure_ids = micro.structure_types(self.game_data)
        self.terrain = micro.Terrain(self.game_info._proto.start_raw)

    async def on_step(self, iteration: int):
        try:
            await self.micro_step()
        except Exception:
            logger.exception("Micro failed, attack-moving instead")
            self.attack_move(self.units)

    async def micro_step(self):
        self.terrain.update(self.game_info.pathing_grid._proto.data)
        raw = self.state.observation_raw.units
        own = [u for u in raw if u.alliance == micro.SELF and u.unit_type in TRAINED]
        ready, jumps = await micro.ask(self.client, own, self.terrain)
        grenades = micro.own_grenades(raw)
        self.observers = {
            u.tag: self.observers.get(u.tag) or micro.Observer(self.game_data.units, self.terrain) for u in own
        }
        commands, handled = [], set()
        for unit in own:
            enemies = micro.nearest_enemies(unit, raw, self.structure_ids)
            if not enemies or micro.distance(unit, enemies[0]) > ENGAGE_RANGE:
                continue
            grenade = unit.tag in ready
            observer = self.observers[unit.tag]
            obs = observer.observe(unit, enemies, grenades, grenade, self.state.game_loop, jumps=jumps[unit.tag])
            action, _ = self.policy.predict(obs, deterministic=True)
            commands.append(micro.command(int(action), unit, enemies, grenade, observer.velocities))
            handled.add(unit.tag)
        await micro.send(self.client, commands)
        self.attack_move(self.units.tags_not_in(handled))

    def attack_move(self, units):
        for unit in units:
            if self.enemy_units:
                target = self.enemy_units.closest_to(unit).position
            elif self.enemy_structures:
                target = self.enemy_structures.closest_to(unit).position
            elif self.enemy_start_locations:
                target = self.enemy_start_locations[0]
            else:
                target = self.game_info.map_center
            unit.attack(target)
