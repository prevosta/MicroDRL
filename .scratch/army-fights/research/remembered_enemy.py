"""What our units do about enemies that they only remember, at a place which they already see to be empty. No game: 10 Marines on
an open flat field see 10 Marines at a place, which are gone a moment later and stay away. Units walk in straight lines at their speed.
Run in the microdrl image with the repository on /app and runs/army on /a: python -B FILE MODEL ...
"forget": the view drops an enemy as soon as one of our units sees the place where it should be."""
import sys; sys.path[:0] = ["/app", "/app/tests"]
import numpy as np
from collections import Counter
from s2clientprotocol import raw_pb2
import skills
from missions import attack_the_enemy
from policy import Rule
from lessons import RULES
from sight import Sight
from stable_baselines3 import PPO
from test_view import MARINE, enemy, seeing, unit
from view import ACTION_KINDS, INPUTS, N_ACTIONS

G = np.zeros((160, 160), bool); G[2:-2, 2:-2] = True
KIND = {a: k for k, v in ACTION_KINDS.items() for a in v}
WALK, SEES = 3.0 / 4, 9.0  # cells in a decision of 4 frames; how far a Marine sees
PLACE = np.array([80.0, 80.0])


def run(model, known, advance, start, forget, seed, decisions=60):
    rng, v = np.random.default_rng(seed), seeing(G); turn = rng.uniform(0, 2 * np.pi)
    at = PLACE + start * np.array([np.cos(turn), np.sin(turn)]) + rng.normal(0, 1, (10, 2)); goal = at.copy()
    foes = [enemy(50 + i, MARINE, *(PLACE + rng.normal(0, 1, 2))) for i in range(10)]; sight = Sight(foes, hidden_map=True); far, did, orders = [], [], [()] * 10
    for n in range(decisions):
        us = [unit(i + 1, MARINE, *at[i], orders=orders[i]) for i in range(10)]; units = us + foes * (n == 0)
        if forget and n:
            v.seen = {t: (u, f) for t, (u, f) in v.seen.items() if np.hypot(*(at - (u.pos.x, u.pos.y)).T).min() > SEES}
        hidden, mission = sight.look(units, v.kinds, v.terrain)
        x, can = v.build(raw_pb2.ObservationRaw(units=units), 4 * n, us, [mission] * 10, 1 - 4 * n / 2688, {}, hidden)
        actions = np.asarray(model.predict(np.concatenate([x[:, :known], can], 1).astype(np.float32), deterministic=True)[0])
        if advance: place = skills.advance(x, can); actions = np.where(place >= 0, place, actions)
        for o in v.orders(actions):
            i = o.unit_tags[0] - 1; p = o.target_world_space_pos
            goal[i] = (p.x, p.y) if o.HasField("target_world_space_pos") else goal[i]
            orders[i] = [{"ability_id": o.ability_id, "target_world_space_pos": {"x": p.x, "y": p.y}}]
        to = goal - at; length = np.hypot(*to.T)[:, None]; at = at + to * np.minimum(1, WALK / np.maximum(length, 1e-6))
        for i in np.flatnonzero(length[:, 0] <= WALK): orders[i] = ()
        far.append(np.hypot(*(at - PLACE).T).mean()); did.append([KIND[int(a)] for a in actions])
    return far, did


players = [("step-back", Rule(RULES["step-back"]), len(INPUTS))]
for name in sys.argv[1:]: m = PPO.load(f"/a/{name}/model.zip", device="cpu"); players.append((name, m, m.policy.features_extractor.inputs))
AT = (1, 4, 8, 14, 20, 24, 32, 40, 59)
print("mean distance to the empty place after", [f"{n / 4:.1f} s" for n in AT], "and what was chosen while the enemy was remembered (5 s) and after")
for name, model, known in players:
    for advance, forget in ((False, False), (True, False), (True, True)):
        for start in (4, 8, 14):
            runs = [run(model, known, advance, start, forget, seed) for seed in range(12)]; far = np.mean([r[0] for r in runs], 0)
            def share(a, b): c = Counter(k for r in runs for row in r[1][a:b] for k in row); return {k: f"{n / sum(c.values()):.0%}" for k, n in c.most_common(3)}
            print(f"{name + '+advance' * advance + ', forget' * forget:24} from {start:2}: {[round(float(far[n]), 1) for n in AT]}  {share(1, 21)}  then {share(22, 60)}", flush=True)
