"""Chooses between the six versions of the raid rule, as ../raids.md says. Plays nothing.

    python raid_tries.py runs/raids/tries/*.jsonl"""
import json,sys,random,collections
from statistics import mean
R=[json.loads(l) for f in sys.argv[1:] for l in open(f)]
bad=[r for r in R if r["problem"]]; R=[r for r in R if not r["problem"]]
print(len(R),"raids,",len(bad),"left out")
V=sorted({r["policy"] for r in R}); P=[r for r in R if r["better_not"]]; S=[r for r in R if not r["better_not"]]
def avg(rows):  # mean over the raids, each raid counts the same
    g=collections.defaultdict(list)
    for r in rows: g[r["raid"]].append(r["net_value"])
    return mean(map(mean,g.values()))
def ci(rows,B=2000):
    g=collections.defaultdict(list)
    for r in rows: g[r["raid"],r["base"],r["way"]].append(r)
    by=collections.defaultdict(list)
    for (raid,*_),v in g.items(): by[raid].append(v)
    rnd=random.Random(1); x=[]
    for _ in range(B): x.append(mean(mean(q["net_value"] for c in rnd.choices(cs,k=len(cs)) for q in c) for cs in by.values()))
    x.sort(); return f"{avg(rows):+.1f} ({x[int(.025*B)]:+.1f} to {x[int(.975*B)]:+.1f})"
ok=[]
for v in V:
    p,s=[[r for r in q if r["policy"]==v] for q in (P,S)]
    if not p or not s: print(v,"not complete"); continue
    print(f"{v:12} left alone n{len(p)} {ci(p)}  six n{len(s)} {ci(s)}")
    for raid in dict.fromkeys(r["raid"] for r in p+s):
        q=[r for r in p+s if r["raid"]==raid]; print(f"     {raid:22} n{len(q)} {mean(r['net_value'] for r in q):+6.0f} best {mean(r['best_net_value'] for r in q):+5.0f} workers {mean(r['workers_killed'] for r in q):.1f}")
    ok.append((avg(p)>=-10,avg(s),v))
if ok: print("chosen:",max(ok)[2],"| meets -10:",max(ok)[0])
