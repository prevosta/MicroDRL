import json,collections,numpy as np
R=[json.loads(l) for l in open('C:/Workspace/MicroDRL/runs/army/siege/hidden.jsonl')]
tr=lambda r:100*((r['theirs_value']-r['theirs_value_left'])-(r['ours_value']-r['ours_value_left']))/r['ours_value']
A,B='step-back-siege-advance','step-back-advance'; V=collections.defaultdict(dict)
for r in R: V[r['number'],r['map'],r['place'],r['side'],r['seed']][r['player']]=r
F={r['number']:(r['fight'],r['kept_out']) for r in R}
def cmp(t,ks):
    g=collections.defaultdict(list)
    for k in ks: a,b=V[k][A],V[k][B]; g[k[1:4]].append((100*(a['won']-b['won']),tr(a)-tr(b)))
    s=np.array([np.sum(v,0) for v in g.values()]);n=np.array([len(v) for v in g.values()]);i=np.random.default_rng(0).integers(0,len(s),(10000,len(s)));q=np.percentile(s[i].sum(1)/n[i].sum(1)[:,None],[2.5,97.5],axis=0);m=s.sum(0)/n.sum()
    P=lambda w,f:np.mean([f(V[k][w]) for k in ks])
    print(f"{t}: n {len(ks)} wins {100*P(A,lambda r:r['won']):.0f} vs {100*P(B,lambda r:r['won']):.0f}, {m[0]:+.1f} ({q[0][0]:+.1f} to {q[1][0]:+.1f}); trade {P(A,tr):+.0f} vs {P(B,tr):+.0f}, {m[1]:+.1f} ({q[0][1]:+.1f} to {q[1][1]:+.1f}); sieges/unsieges a fight {P(A,lambda r:r['uses']):.1f}, fights without {100*P(A,lambda r:r['uses']==0):.0f}%")
K=[k for k in V if len(V[k])==2]; print(len(R),'ends',collections.Counter((r['player'],r['end']) for r in R))
cmp('SIX NOT KEPT OUT',[k for k in K if not F[k[0]][1]])
for f in sorted(F): cmp(f"  {F[f][0]}{' (kept out)' if F[f][1] else ''}",[k for k in K if k[0]==f])
for kind in('open','choke','ramp'): cmp('  '+kind,[k for k in K if kind in k[2] and not F[k[0]][1]])
