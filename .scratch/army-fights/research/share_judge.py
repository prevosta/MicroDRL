"""Is the share as taught the right measure? As written in training-proposals.md before the fights."""
import json,collections,numpy as np
D='C:/Workspace/MicroDRL/runs/army/units/'
rd=lambda n:[json.loads(l) for l in open(D+n,encoding='utf8')]
tr=lambda r:100*((r['theirs_value']-r['theirs_value_left'])-(r['ours_value']-r['ours_value_left']))/r['ours_value']
key=lambda r:(r['unit'],r['enemy'],r['map'],r['place'],r['side'],r['seed'])
V=collections.defaultdict(dict); SH={}
def add(w,rows,u):
    for r in rows:
        if r['unit']==u: V[key(r)][w]=(100*r['won'],tr(r))
add('careful',rd('measure-solo3-reaper-careful.jsonl'),'Reaper');add('rule',rd('measure-solo3-reaper-rule.jsonl'),'Reaper');add('careful',rd('measure-bare-careful.jsonl'),'Ghost');add('rule',rd('measure-solo-rule.jsonl'),'Ghost')
M=('solo-2','solo-3','solo-4','solo-5')
for m in M:
    for u in('Reaper','Ghost'):
        r,s=rd(f'measure-share-{m}-{u}.jsonl'),rd(f'shares-{m}-{u}.jsonl'); assert len(r)==len(s),(m,u,len(r),len(s))
        add(m,r,u)
        for a,b in zip(r,s): SH[m,key(a)]=b
T={'Reaper':('HellionTank','Zealot','Roach','Zergling'),'Ghost':('Hydralisk','Marine','Adept','Roach','Zergling')}
def cmp(a,b,ks):
    g=collections.defaultdict(list)
    for k in ks: g[k[2:5]].append(np.subtract(V[k][a],V[k][b]))
    s=np.array([np.sum(v,0) for v in g.values()]);n=np.array([len(v) for v in g.values()]);i=np.random.default_rng(0).integers(0,len(s),(10000,len(s)));q=np.percentile(s[i].sum(1)/n[i].sum(1)[:,None],[2.5,97.5],axis=0);return s.sum(0)/n.sum(),q
def share(m,ks,what,part=None):
    a=b=0
    for k in ks:
        for p in((part,) if part else('approach','aim','between')): a+=SH[m,k].get(f'{p} {what}',0);b+=SH[m,k].get(f'{p} all',0)
    return 100*a/max(b,1)
for u in T:
    for name,es in(('TAUGHT',T[u]),('NOT TAUGHT',None)):
        ks=[k for k in V if k[0]==u and((k[1] in T[u])==(es is not None)) and all(w in V[k] for w in(*M,'careful','rule'))]
        lead,q=cmp('rule','careful',ks); print(f"\n{u} {name} n {len(ks)}: wins careful {np.mean([V[k]['careful'][0] for k in ks]):.0f} rule {np.mean([V[k]['rule'][0] for k in ks]):.0f}; rule's lead trade {lead[1]:+.1f} ({q[0][1]:+.1f} to {q[1][1]:+.1f})")
        for m in M:
            d,q=cmp(m,'careful',ks); print(f"  {m}: same {share(m,ks,'same'):.1f}% as good {share(m,ks,'good'):.1f}% [approach {share(m,ks,'same','approach'):.0f} aim {share(m,ks,'same','aim'):.0f} between {share(m,ks,'same','between'):.0f}] wins {np.mean([V[k][m][0] for k in ks]):.0f} ({d[0]:+.1f}) trade {d[1]:+.1f} ({q[0][1]:+.1f} to {q[1][1]:+.1f}) = {100*d[1]/lead[1]:.0f}% of the lead")
    for e in sorted({k[1] for k in V if k[0]==u}):
        ks=[k for k in V if k[:2]==(u,e) and all(w in V[k] for w in(*M,'careful','rule'))]
        print('   ',e,' '.join(f"{w} {np.mean([V[k][w][0] for k in ks]):.0f}/{np.mean([V[k][w][1] for k in ks]):+.0f}" for w in('careful','rule',*M)),'share',' '.join(f"{share(m,ks,'same'):.0f}" for m in M))
