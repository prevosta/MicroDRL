import asyncio
from loguru import logger; logger.remove()
from s2clientprotocol import sc2api_pb2 as sc, debug_pb2 as dbg, query_pb2, raw_pb2
from sc2 import maps
from sc2.sc2process import SC2Process
from sc2.player import Bot, Computer
from sc2.data import Race, Difficulty
SKIP=("Smart","Attack","Move","Patrol","HoldPosition","Stop","Scan Move","Spray","Harvest")
async def main():
    async with SC2Process() as c:
        for race in ("Protoss","Terran","Zerg"):
            await c.create_game(maps.get("Tier1MicroAIArena_v6"), [Bot(Race.Terran, None), Computer(Race[race], Difficulty.VeryEasy)], realtime=False, random_seed=1)
            ask=c._execute
            await ask(join_game=sc.RequestJoinGame(race=1, options=sc.InterfaceOptions(raw=True, score=False)))
            data=(await ask(data=sc.RequestData(ability_id=True, unit_type_id=True))).data
            AB={a.ability_id:a.friendly_name for a in data.abilities}; T={u.unit_id:u.name for u in data.units}
            await ask(debug=sc.RequestDebug(debug=[dbg.DebugCommand(game_state=dbg.control_enemy)]))
            n=0; busy=False
            for _ in range(400):
                await ask(step=sc.RequestStep(count=8))
                r=(await ask(observation=sc.RequestObservation())).observation
                if r.player_result: break
                us=r.observation.raw_data.units; own=[u for u in us if u.alliance==1]; foe=[u for u in us if u.alliance==4]
                if own and foe and not busy:
                    busy=True; n+=1
                    for side,units in (("we",own),("they",foe)):
                        seen={}
                        for u in units: seen.setdefault(u.unit_type,u)
                        q=(await ask(query=query_pb2.RequestQuery(abilities=[query_pb2.RequestQueryAvailableAbilities(unit_tag=u.tag) for u in seen.values()]))).query.abilities
                        out={T[t]:[AB[a.ability_id] for a in x.abilities if not AB[a.ability_id].startswith(SKIP)] for t,x in zip(seen,q)}
                        print(race,n,side,out)
                    if race=="Protoss" and n==9:
                        m=next(u for u in own if T[u.unit_type]=="Marine")
                        for i in range(7):
                            k=raw_pb2.ActionRawUnitCommand(ability_id=380,unit_tags=[m.tag])
                            res=(await ask(action=sc.RequestAction(actions=[sc.Action(action_raw=raw_pb2.ActionRaw(unit_command=k))]))).action.result
                            await ask(step=sc.RequestStep(count=6))
                            u=[u for u in (await ask(observation=sc.RequestObservation())).observation.observation.raw_data.units if u.tag==m.tag]
                            print("   stim",i,list(res),u and (u[0].health,u[0].health_max,list(u[0].buff_ids)))
                            if not u: break
                    await ask(debug=sc.RequestDebug(debug=[dbg.DebugCommand(kill_unit=dbg.DebugKillUnit(tag=[u.tag for u in foe]))]))
                elif not foe: busy=False
asyncio.run(main())
