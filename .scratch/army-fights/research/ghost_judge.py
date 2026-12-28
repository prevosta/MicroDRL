"""What ghost_loss.py recorded, judged as section 20 of training-proposals.md says. Plays nothing.

    python ghost_judge.py runs/army/leak/ghost.jsonl"""
import json, collections, random, sys
R=[json.loads(l) for l in open(sys.argv[1])]
M=["solo-6","solo-7","solo-8","careful"]
def tot(rows,mo):
    n=0;s=collections.Counter();k=collections.Counter()
    for r in rows:
        d=r["did"].get(mo)
        if d: n+=d["n"]; s.update(d["steps"]); k.update(d["same"])
    return n,s,k
def ci(rows,f,B=1000):
    g=collections.defaultdict(list)
    for r in rows: g[r["map"],r["place"],r["side"]].append(r)
    ks=list(g); rnd=random.Random(1); v=[]
    for _ in range(B):
        x=f([r for k in rnd.choices(ks,k=len(ks)) for r in g[k]])
        if x is not None: v.append(x)
    v.sort(); return f"{f(rows):+.1f} ({v[int(.025*len(v))]:+.1f} to {v[int(.975*len(v))]:+.1f})"
def step(a,b,mo):
    def f(rows):
        n,s,_=tot(rows,mo); return 100*(s[a]-s[b])/n if n else None
    return f
def like(a,mo):
    def f(rows):
        _,_,k=tot(rows,mo); o=k[f"{a} other, {a} the same"]; return 100*k[f"{a} other, careful the same"]/o if o else None
    return f
print(len(R),"fights")
def show(t,rows):
    print("==",t,len(rows),"fights, won",round(100*sum(r["won"] for r in rows)/len(rows)))
    for mo in ("back","shoot","else"):
        n,s,k=tot(rows,mo)
        if not n: continue
        print(f" {mo} n {n}: steps "+", ".join(f"{m} {100*s[m]/n:.1f}" for m in M)+" | differs "+", ".join(f"{m} {100*k[f'{m} other, {m} the same']/n:.1f}" for m in M[1:]))
        print("    8-6 steps",ci(rows,step("solo-8","solo-6",mo)),"| 7-6",ci(rows,step("solo-7","solo-6",mo)),"| like careful: 8",ci(rows,like("solo-8",mo)),"7",ci(rows,like("solo-7",mo)))
for u in ("Ghost","Reaper"):
    a=[r for r in R if u+" vs" in r["fight"]]
    if not a: continue
    show(u+" all",a)
    show(u+" lost: Zealot, Hellbat, Zergling",[r for r in a if any(e in r["fight"] for e in("Zealot","HellionTank","Zergling"))])
    show(u+" level: the others",[r for r in a if not any(e in r["fight"] for e in("Zealot","HellionTank","Zergling"))])
print(collections.Counter(r["fight"] for r in R))
