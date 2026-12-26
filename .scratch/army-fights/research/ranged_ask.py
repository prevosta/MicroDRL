"""What do models do against a ranged enemy? Asks them about the Stalker in recorded decisions of explore_probe.py; plays nothing.
Run in the microdrl image with the repository on /app and runs/army on /a: python -B FILE   Most likely actions."""
import sys; sys.path[:0]=["/app"]
import numpy as np, torch
from stable_baselines3 import PPO
from lessons import kite
from terrain import DIRECTIONS
from view import *
at={n:i for i,n in enumerate(INPUTS)}; k=np.load("/a/first/habits/copy-decisions.npz")
R=k["10 Marine vs 4 Zealot + 1 Stalker"]; E=R[:,BLOCKS["enemies"]].reshape(len(R),8,-1)
there=E[...,0]>0; ranged=there&(E[...,9]>.1); melee=there&(E[...,9]<=.1); gap=np.where(there,E[...,5],np.inf)
can=(R[:,N_INPUTS+ATTACK_ENEMY:N_INPUTS+ATTACK_ENEMY+8]>0)&(E[...,5]<=R[:,[at["unit.range"]]])
cd=R[:,at["unit.cooldown"]]*20; near=E[:,0]
only=there.any(1)&~melee.any(1); far=there.any(1)&(ranged[:,0])&(np.where(melee,gap,np.inf).min(1)>.4)
mel=melee[:,0]
t=near[:,3:5]/np.maximum(np.hypot(near[:,3],near[:,4]),1e-3)[:,None]; dot=t@DIRECTIONS.T
sets={"only the Stalker left":only,"Stalker nearest, Zealots beyond 4":far&~only,"Zealot nearest":mel}
states={"loaded, in range":(cd<=0)&can.any(1),"loaded, none in range":(cd<=0)&~can.any(1)&there.any(1),"reloading, 1-10 frames":(cd>0)&(cd<11),"just shot":cd>=11}
models={"rule":None,"copy":"/a/copy/model.zip","third 1.5M":"/a/third/snapshots/0001501755.zip","fourth 5.0M":"/a/fourth/snapshots/0005000011.zip"}
P={}
for n,p in models.items():
    if p is None:
        a=np.array(kite(R[:,:N_INPUTS],R[:,N_INPUTS:]>0)); q=np.zeros((len(R),N_ACTIONS)); q[np.arange(len(R)),a]=1
    else:
        net=PPO.load(p,device="cpu").policy
        with torch.no_grad(): q=np.concatenate([net.get_distribution(torch.as_tensor(r)).distribution.probs.numpy() for r in np.array_split(R,8)])
        q=np.eye(N_ACTIONS)[q.argmax(1)]
    P[n]=q
for s,m in sets.items():
    for st,c in states.items():
        w=m&c
        if w.sum()<20: print(s,"|",st,"| only",w.sum()); continue
        print(f"{s} | {st} | {w.sum()} decisions")
        for n,q in P.items():
            q=q[w]; st8=q[:,STEPS:STEPS+8]; d=dot[w]
            print(f"   {n:12} away {(st8*(d<-.35)).sum(1).mean():4.0%} sideways {(st8*(abs(d)<=.35)).sum(1).mean():4.0%} toward {(st8*(d>.35)).sum(1).mean():4.0%} attack enemy {q[:,ATTACK_ENEMY:ATTACK_ENEMY+8].sum(1).mean():4.0%} attack-move {q[:,1].mean():4.0%} other {1-st8.sum(1).mean()-q[:,ATTACK_ENEMY:ATTACK_ENEMY+8].sum(1).mean()-q[:,1].mean():4.0%}")
