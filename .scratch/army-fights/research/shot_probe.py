"""How often a model moves while an attack is under way, which could break off the shot. See ../shots-in-progress.md.
Run in the microdrl image with the repository on /app and the maps on /maps: python -B FILE MODEL.zip [fights]"""
import sys; sys.path[:0] = ["/app"]
from collections import Counter
from pathlib import Path
import numpy as np, torch
import army_test, battle
from policy import ModelPolicy
from view import ATTACKS, INPUTS, STEPS

g = battle.Game(); g.start(Path("/maps/PylonAIE_v4.SC2Map"))
print("the model", sys.argv[1]); fights = int(sys.argv[2]) if len(sys.argv) > 2 else 48
fight = army_test.FIGHTS["10 Marine vs 20 Zergling"]
enemy, places = battle.AttackMove(g.types), [p for p in g.places(8) if p.kind != "base"]
at = {n: i for i, n in enumerate(INPUTS)}
for best in (True, False):
    policy = ModelPolicy(g, sys.argv[1]); torch.manual_seed(0); c, won = Counter(), 0
    predict = policy.model.predict
    state = {"cooldown": {}}
    def look(rows, **options):
        actions = predict(rows, deterministic=best)[0]
        us, them = policy.view.us, {u.tag: u for u in policy.view.them.units}
        for i, (u, a) in enumerate(zip(us.units, actions)):
            if u.weapon_cooldown > state["cooldown"].get(u.tag, 0): c["shots fired"] += 1
            state["cooldown"][u.tag] = u.weapon_cooldown
            r = rows[i]; gaps = [r[at[f"enemies{k}.distance"]] for k in range(1, 9) if r[at[f"enemies{k}.present"]]]
            reach = r[at["unit.range"]]
            if u.weapon_cooldown > 0 or not gaps or min(gaps) > reach: continue
            near = "Zergling near" if min(gaps) < .2 else "none near"
            o = u.orders[0] if u.orders else None
            tag = (o.target_unit_tag or u.engaged_target_tag) if o and o.ability_id in ATTACKS else 0
            t = them.get(tag)
            on = t is not None and np.hypot(t.pos.x - u.pos.x, t.pos.y - u.pos.y) - t.radius - u.radius <= reach * 10
            under = ("attack on a chosen enemy" if o.target_unit_tag else "attack-move with a target") if on else ("attack, target out of range or none" if o and o.ability_id in ATTACKS else "moving" if o else "no order")
            moves = STEPS <= a < STEPS + 8 or a == 3
            c["ready, in range"] += 1; c[f"{near} | {under} | {'MOVES' if moves else 'does not move'}"] += 1
        return actions, None
    policy.model.predict = look
    for k in range(fights):
        state["cooldown"].clear(); g.stage(fight.ours, fight.theirs, places[k // 2 % len(places)], k % 2 + 1, k); won += g.fight(policy, enemy)["won"]
    broken = sum(n for k, n in c.items() if "MOVES" in k and ("chosen" in k or "with a target" in k))
    print(f"\n {'first choice' if best else 'by chance'}: won {won} of {fights}, shots fired {c['shots fired']}, moves while an attack was under way {broken}: {broken / max(broken + c['shots fired'], 1):.0%} of both")
    for k, n in sorted(c.items()): print(f"   {k:75}{n:7}")
g.close()
