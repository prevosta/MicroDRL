"""What rules and models choose while no enemy is known, on an open flat field. No game."""
import sys; sys.path[:0]=["/app","/app/tests"]
import numpy as np, torch
from collections import Counter
from test_view import seeing, unit, enemy, MARINE
from missions import Mission
from stable_baselines3 import PPO
from lessons import RULES
from view import ACTION_KINDS, N_INPUTS, INPUTS, ATTACK_MOVE, ATTACK_PLACE, MOVE_PLACE, STEPS, KEEP
torch.set_num_threads(1)
G=np.zeros((160,160),bool); G[2:-2,2:-2]=True
kind={a:k for k,v in ACTION_KINDS.items() for a in v}
rng=np.random.default_rng(0)
def scene(dist, seen_before, order=(), n=10, time_left=.9):
    v=seeing(G); raws=[]
    a=rng.uniform(0,2*np.pi); place=(80+dist/2*np.cos(a),80+dist/2*np.sin(a)); at=(80-dist/2*np.cos(a),80-dist/2*np.sin(a))
    us=[unit(i+1,MARINE,*(np.array(at)+rng.normal(0,1.2,2)),orders=order) for i in range(n)]
    foes=[enemy(50+i,MARINE,*(np.array(at)+(np.array(place)-at)*min(1,9/max(dist,1))+rng.normal(0,1,2))) for i in range(n)]
    from s2clientprotocol import raw_pb2
    m=[Mission("attack",place,2.0)]*n
    if seen_before:
        v.build(raw_pb2.ObservationRaw(units=us+foes),0,us,m,time_left,{})
    return v,us,v.build(raw_pb2.ObservationRaw(units=us),seen_before,us,m,time_left,{})
players={k:RULES[k] for k in ("kiting","kiting-stim","step-back","melee")}
models={m:PPO.load(f"/a/{m}/model.zip",device="cpu") for m in sys.argv[1:]}
for seen in (0,40,120):   # frames since enemies were last seen; 0: never. Memory is 80
    print(f"== enemies {'never seen' if not seen else f'last seen {seen} frames ago'}")
    for d in (40,25,15,8,4,1,0):
        rows=[];alls=[]
        for _ in range(12):
            v,us,(x,al)=scene(d,seen); rows.append(x); alls.append(al)
        x=np.concatenate(rows).astype(np.float32); al=np.concatenate(alls)
        out=[f"{d:3} from the place; may attack-move at an enemy {al[:,ATTACK_MOVE].mean():.0%}, attack the place {al[:,ATTACK_PLACE].mean():.0%}"]
        for k,r in players.items():
            c=np.asarray(r(x,al)); bad=~al[np.arange(len(c)),c]
            out.append(f"{k}: {dict(Counter(kind[int(a)] for a in c))} impossible {bad.mean():.0%}")
        for k,m in models.items():
            known=m.policy.features_extractor.inputs; full=torch.as_tensor(np.concatenate([x[:,:known],al],1).astype(np.float32))
            p=m.policy.get_distribution(full).distribution.probs.detach().numpy(); c=p.argmax(1)
            # which way the steps go, against the way to the place
            from view import DIRECTIONS
            off=x[:,[INPUTS.index("mission.x"),INPUTS.index("mission.y")]]; step=(c>=STEPS)&(c<STEPS+8)
            to=[float(DIRECTIONS[a-STEPS]@(o/max(np.hypot(*o),1e-6))) for a,o in zip(c[step],off[step])]
            out.append(f"{k}: {dict(Counter(kind[int(a)] for a in c))}"+(f" steps toward the place {np.mean(to):+.2f}" if to else "")+f"; mean share attack the place {p[:,ATTACK_PLACE].mean():.0%}, move there {p[:,MOVE_PLACE].mean():.0%}, keep {p[:,KEEP].mean():.0%}, steps {p[:,STEPS:STEPS+8].sum(1).mean():.0%}")
        print("\n     ".join(out))
