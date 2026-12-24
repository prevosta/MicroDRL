import sys,time,math; sys.path.insert(0,'/app')
from env import *
U=UnitTypeId
def parse(s): return [(U[p.split('*')[0]],int(p.split('*')[1])) for p in s.split('+')]
RANGE={U.ZEALOT:.1,U.ZERGLING:.1,U.ROACH:4,U.MARINE:5,U.REAPER:5,U.HELLION:5,U.ADEPT:4,U.STALKER:6,U.MARAUDER:6}
def kite(u,es,g):
    d=[micro.distance(u,e) for e in es]
    if g and d[0]<=5: return 10
    if u.weapon_cooldown<=1 and d[0]<=5.8 : return 9
    if d[0]>6: return 9
    best,ba=-1e9,0
    for a in range(8):
        x=u.pos.x+3*math.cos(a*math.pi/4); y=u.pos.y+3*math.sin(a*math.pi/4)
        cx,cy=min(max(x,12.4),59.6),min(max(y,16.4),39.6)
        near=min(math.hypot(e.pos.x-cx,e.pos.y-cy) for e in es)
        wall=min(cx-12,60-cx,cy-16,40-cy)
        s=min(near,7)+.35*min(wall,5)
        if s>best: best,ba=s,a+1
    return ba
async def fight(e,comp,policy,rng):
    c=e.client
    await e._observe_units()
    old=[u.tag for u in e.units if u.alliance in(1,4)]
    if old: await c.debug_kill_unit(old); await c.step(2)
    sp=SPAWN_CENTERS+rng.uniform(-ZONE_SHIFT,ZONE_SHIFT,(2,2)); sp=rng.permutation(sp)
    own=Point2(tuple(map(float,sp[0]+rng.uniform(-ZONE_HALF_SIZE,ZONE_HALF_SIZE))))
    req=[(U.REAPER,1,own,1)]; n=0
    for t,k in comp:
        for _ in range(k):
            req.append((t,1,Point2(tuple(map(float,sp[1]+rng.uniform(-ZONE_HALF_SIZE,ZONE_HALF_SIZE)))),2)); n+=1
    await c.debug_create_unit(req)
    types={t.value for t,_ in comp}
    for _ in range(15):
        await c.step(2); await e._observe_units()
        o=[u for u in e.units if u.alliance==1 and u.unit_type==49 and u.tag not in old]
        z=[u for u in e.units if u.alliance==4 and u.unit_type in types and u.tag not in old]
        if o and len(z)==n: break
    else: raise RuntimeError('spawn')
    me=o[0].tag; foes={u.tag for u in z}; unit=o[0]; dead=set()
    for i in range(240):
        by={u.tag:u for u in e.units}
        unit=by.get(me,unit); es=sorted([by[t] for t in foes-dead if t in by],key=lambda q:micro.distance(unit,q))
        g=me in await micro.grenades_ready(c,[me])
        a=kite(unit,es,g) if policy=='kite' else 9
        await micro.send(c,[micro.command(a,unit,es,g)]+[micro.command(9,q,[unit],False) for q in es])
        await c.step(4); await e._observe_units(); dead|=e.dead
        if me in dead: return 'loss',0,len(foes-dead)
        if foes<=dead: return 'win',next((u.health for u in e.units if u.tag==me),0)/60,0
    return 'time',unit.health/60,len(foes-dead)
limit=float(sys.argv[1]); comps=sys.argv[2:]
e=ReaperEnv(); e.reset(seed=0); rng=np.random.default_rng(7); T=time.time(); res={}; i=0; err=0
jobs=[(c,p) for c in comps for p in('kite','kite','kite','attack')]
while time.time()-T<limit:
    c,p=jobs[(i*4+i//len(comps))%len(jobs)] if len(comps)>1 else jobs[i%4]
    c=comps[i%len(comps)]; p='attack' if (i//len(comps))%4==3 else 'kite'; i+=1
    if e.fights_this_game>40: e.loop.run_until_complete(e._start_game())
    e.fights_this_game+=1
    try: res.setdefault((c,p),[]).append(e.loop.run_until_complete(fight(e,parse(c),p,rng)))
    except RuntimeError as x: err+=1; print('ERR',c,x)
for (c,p),r in sorted(res.items()):
    w=[x for x in r if x[0]=='win']
    print(f"{c:22} {p:6} n={len(r):2} win={len(w):2} loss={sum(x[0]=='loss' for x in r):2} time={sum(x[0]=='time' for x in r):2} hp_if_win={np.mean([x[1] for x in w]) if w else 0:.2f} left={np.mean([x[2] for x in r]):.1f}")
print('fights',i,'errors',err); e.close()
