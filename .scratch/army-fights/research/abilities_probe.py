import asyncio, math, sys
from collections import defaultdict
from loguru import logger; logger.remove()
from s2clientprotocol import sc2api_pb2 as sc, debug_pb2 as dbg, common_pb2, raw_pb2, query_pb2, data_pb2, error_pb2
from sc2 import maps
from sc2.sc2process import SC2Process
from sc2.player import Bot, Computer
from sc2.data import Race, Difficulty
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.ids.ability_id import AbilityId as A
from sc2.ids.buff_id import BuffId
from sc2.ids.effect_id import EffectId
async def main():
    async with SC2Process() as c:
        await c.create_game(maps.get("PylonAIE_v4"), [Bot(Race.Terran, None), Computer(Race.Protoss, Difficulty.VeryEasy)], realtime=False, random_seed=1, disable_fog=True)
        async def ask(**k):
            r = await c._execute(**k); return r
        o = sc.InterfaceOptions(raw=True, score=False, show_cloaked=True, raw_affects_selection=False, raw_crop_to_playable_area=False)
        me = (await ask(join_game=sc.RequestJoinGame(race=1, options=o))).join_game.player_id
        info = (await ask(game_info=sc.RequestGameInfo())).game_info
        data = (await ask(data=sc.RequestData(ability_id=True, unit_type_id=True, buff_id=True, effect_id=True))).data
        AB = {a.ability_id: a for a in data.abilities}; EF = {e.effect_id: e for e in data.effects}
        T = data_pb2.AbilityData.Target
        print("ABILITY DATA name target cast_range autocast")
        for a in "EFFECT_STIM_MARINE EFFECT_STIM_MARAUDER KD8CHARGE_KD8CHARGE SIEGEMODE_SIEGEMODE UNSIEGE_UNSIEGE MEDIVACHEAL_HEAL EFFECT_MEDIVACIGNITEAFTERBURNERS EFFECT_GHOSTSNIPE EMP_EMP BURROWDOWN_WIDOWMINE WIDOWMINEATTACK_WIDOWMINEATTACK LOCKON_LOCKON MORPH_LIBERATORAGMODE YAMATO_YAMATOGUN EFFECT_BLINK_STALKER PSISTORM_PSISTORM EFFECT_CORROSIVEBILE FORCEFIELD_FORCEFIELD GUARDIANSHIELD_GUARDIANSHIELD FUNGALGROWTH_FUNGALGROWTH EFFECT_ABDUCT BLINDINGCLOUD_BLINDINGCLOUD EFFECT_CHARGE EXPLODE_EXPLODE EFFECT_PURIFICATIONNOVA MORPH_HELLBAT MORPH_VIKINGASSAULTMODE BUILDAUTOTURRET_AUTOTURRET EFFECT_INTERFERENCEMATRIX EFFECT_ANTIARMORMISSILE".split():
            x = getattr(A, a, None); d = AB.get(x.value) if x else None
            print(" ", a, (x.value, T.Name(d.target), d.cast_range, d.allow_autocast, d.friendly_name) if d else "not found")
        print("EFFECT DATA", [(e.effect_id, e.name, round(e.radius, 2)) for e in data.effects if e.name])
        async def debug(*cmds): await ask(debug=sc.RequestDebug(debug=cmds))
        G = dbg.DebugGameState
        for g in ("show_map", "control_enemy", "tech_tree", "upgrade"): await debug(dbg.DebugCommand(game_state=getattr(dbg, g)))
        async def step(n=1): await ask(step=sc.RequestStep(count=n))
        async def obs(): return (await ask(observation=sc.RequestObservation())).observation.observation
        await step(2)
        W = info.start_raw; cx, cy = W.map_size.x / 2, W.map_size.y / 2
        enemy = 3 - me
        async def scene(*units):
            r = (await obs()).raw_data
            kill = [u.tag for u in r.units if u.alliance in (1, 4) and not u.build_progress < 1 and u.unit_type not in (59, 18, 86)]
            if kill: await debug(dbg.DebugCommand(kill_unit=dbg.DebugKillUnit(tag=kill)))
            await step(8)
            old = {u.tag for u in (await obs()).raw_data.units}
            await debug(*[dbg.DebugCommand(create_unit=dbg.DebugCreateUnit(unit_type=t.value, owner=me if own else enemy, pos=common_pb2.Point2D(x=cx + x, y=cy + y), quantity=1)) for t, own, x, y in units])
            await step(8)
            await step(2)
            new = [u for u in (await obs()).raw_data.units if u.tag not in old and u.alliance in (1, 4)]
            try: return [[u for u in new if u.unit_type == t.value and (u.alliance == 1) == own][0] for t, own, x, y in units]
            except IndexError: raise RuntimeError(f'missing {units}: {[(u.unit_type, u.alliance) for u in new]}')
        async def order(u, a, x=None, y=None, target=None):
            k = raw_pb2.ActionRawUnitCommand(ability_id=a.value, unit_tags=[u.tag])
            if x is not None: k.target_world_space_pos.x, k.target_world_space_pos.y = x, y
            if target: k.target_unit_tag = target.tag
            r = await ask(action=sc.RequestAction(actions=[sc.Action(action_raw=raw_pb2.ActionRaw(unit_command=k))]))
            return [error_pb2.ActionResult.Name(e) for e in r.action.result]
        async def can(u):
            q = (await ask(query=query_pb2.RequestQuery(abilities=[query_pb2.RequestQueryAvailableAbilities(unit_tag=u.tag)]))).query.abilities[0]
            return [(AB[a.ability_id].friendly_name or a.ability_id) for a in q.abilities if a.ability_id not in (3674, 23, 3793, 3794, 3795, 16, 17, 18, 4, 3665, 3664)]
        async def watch(n, tags, note=""):
            """Prints only what changes."""
            last, dead = {}, set()
            for f in range(n):
                o = await obs(); r = o.raw_data; by = {u.tag: u for u in r.units}
                now = {}
                for name, t in tags.items():
                    u = by.get(t.tag)
                    now[name] = None if not u else (("hp", round(u.health)), ("sh", round(u.shield)), ("en", round(u.energy)), ("buffs", tuple(BuffId(b).name for b in u.buff_ids)), ("dur", u.buff_duration_remain > 0, u.buff_duration_max), ("cd", u.weapon_cooldown > 0), ("orders", len(u.orders)), ("type", U(u.unit_type).name))
                for e in r.effects: now["EFFECT " + EF[e.effect_id].name] = [(round(p.x - cx, 1), round(p.y - cy, 1)) for p in e.pos], round(e.radius, 2), e.alliance, e.owner
                extra = [U(u.unit_type).name for u in r.units if u.tag not in {t.tag for t in tags.values()} and u.alliance in (1, 4) and math.hypot(u.pos.x - cx, u.pos.y - cy) < 14]
                if extra: now["OTHER UNITS"] = tuple(sorted(extra))
                for k in {**last, **now}:
                    if last.get(k) != now.get(k): print(f"   +{f:3} {k}: {now.get(k)}")
                last = now; await step(1)
        print("== own abilities, as the game offers them")
        for t in (U.MARINE, U.MARAUDER, U.REAPER, U.HELLION, U.SIEGETANK, U.MEDIVAC, U.GHOST, U.WIDOWMINE, U.CYCLONE, U.LIBERATOR, U.RAVEN, U.VIKINGFIGHTER, U.BATTLECRUISER, U.SCV):
            u, = await scene((t, True, 0, 0)); print("  ", t.name, "energy", u.energy, await can(u))
        print("== Stimpack on our Marine, then the enemy's Marine")
        for own in (True, False):
            u, = await scene((U.MARINE, own, 0, 0)); print("  own" if own else "  enemy", await order(u, A.EFFECT_STIM_MARINE)); await watch(12, {"marine": u})
            if own: print("   offered while stimmed:", await can(u))
            await step(170); await watch(1, {"marine": u})
        print("== enemy storm on our Marine")
        h, m = await scene((U.HIGHTEMPLAR, False, 7, 0), (U.MARINE, True, 0, 0)); print("  enemy energy", h.energy, h.energy_max)
        await debug(dbg.DebugCommand(unit_value=dbg.DebugSetUnitValue(unit_value=1, value=150, unit_tag=h.tag))); print("  ", await order(h, A.PSISTORM_PSISTORM, cx, cy)); await watch(100, {"templar": h, "marine": m})
        print("== enemy bile on our Marine")
        h, m = await scene((U.RAVAGER, False, 7, 0), (U.MARINE, True, 0, 0)); print("  ", await order(h, A.EFFECT_CORROSIVEBILE, cx, cy)); await watch(75, {"marine": m})
        print("== our grenade")
        h, m = await scene((U.REAPER, True, 3, 0), (U.ZEALOT, False, 0, 0)); print("  ", await order(h, A.KD8CHARGE_KD8CHARGE, cx, cy)); await watch(50, {"reaper": h}); print("   offered after:", await can(h))
        print("== our EMP on an enemy Stalker, 7 away")
        h, m = await scene((U.GHOST, True, 7, 0), (U.STALKER, False, 0, 0)); await debug(dbg.DebugCommand(unit_value=dbg.DebugSetUnitValue(unit_value=1, value=150, unit_tag=h.tag))); print("  ", await order(h, A.EMP_EMP, cx, cy)); await watch(50, {"ghost": h, "stalker": m})
        print("== enemy siege tank, fungal, baneling")
        h, = await scene((U.SIEGETANK, False, 0, 0)); print("  ", await order(h, A.SIEGEMODE_SIEGEMODE)); await watch(80, {"tank": h})
        h, m = await scene((U.INFESTOR, False, 7, 0), (U.MARINE, True, 0, 0)); await debug(dbg.DebugCommand(unit_value=dbg.DebugSetUnitValue(unit_value=1, value=150, unit_tag=h.tag))); print("  ", await order(h, A.FUNGALGROWTH_FUNGALGROWTH, cx, cy)); await watch(50, {"infestor": h, "marine": m})
        h, m = await scene((U.BANELING, False, 6, 0), (U.MARINE, True, 0, 0)); print("  ", await order(h, A.ATTACK, target=m)); await watch(60, {"baneling": h, "marine": m})
        print("== weapons in game data")
        for t in (U.BANELING, U.SIEGETANKSIEGED, U.HELLION, U.WIDOWMINEBURROWED, U.HIGHTEMPLAR):
            d = data.units[t.value]; print("  ", d.name, "speed", d.movement_speed, "armor", d.armor, [(w.type, w.damage, w.attacks, round(w.range, 2), round(w.speed, 2)) for w in d.weapons])
asyncio.run(main())
