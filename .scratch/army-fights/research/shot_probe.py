"""How long a shot takes, whether a move breaks it off, and how often a model does that. See ../shots-in-progress.md.
Run in the microdrl image with the repository on /app and the maps on /maps: python -B FILE MODEL.zip [fights]"""
import sys; sys.path[:0] = ["/app"]
from collections import Counter
from pathlib import Path
import numpy as np, torch
from s2clientprotocol import raw_pb2, sc2api_pb2 as sc
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
import army_test, battle
from policy import ModelPolicy
from view import ATTACKS, ATTACK_ENEMY, INPUTS, STEPS

g = battle.Game(); g.start(Path("/maps/PylonAIE_v4.SC2Map"))
place = next(p for p in g.places(1) if p.kind == "open"); X, Y = place.ends[0]
def step(n=1): g.run(g.client.step(n)); g.run(g._observe()); return {u.tag: u for u in g.units}
def order(tag, ability, x=None, target=None):
    o = raw_pb2.ActionRawUnitCommand(unit_tags=[tag], ability_id=ability)
    if target: o.target_unit_tag = target
    else: o.target_world_space_pos.x, o.target_world_space_pos.y = x, Y
    r = g.run(g.client._execute(action=sc.RequestAction(actions=[sc.Action(action_raw=raw_pb2.ActionRaw(unit_command=o))])))
    assert list(r.action.result) == [1]
def shot(kind, facing, how, move_after=None):
    """Frames from the order to the cooldown and to the damage. The unit walks when it is told to attack a Supply Depot."""
    old = [u.tag for u in g.units if u.alliance in (1, 4)]
    if old: g.run(g.client.debug_kill_unit(old))
    step(12)
    gap = 3.0  # from edge to edge, in range of 5 and 6
    g.run(g.client.debug_create_unit([(U.SUPPLYDEPOT, 1, Point2((X, Y)), 2)])); step(2)
    g.run(g.client.debug_create_unit([(kind, 1, Point2((X - 1.2 - gap - .5, Y)), 1)])); now = step(1)
    me = next(t for t, u in now.items() if u.alliance == 1); it = next(t for t, u in now.items() if u.alliance == 4)
    order(me, 16, x=X - 20 if facing == "away" else X); now = step(5)
    life, before = now[it].health, now[me].weapon_cooldown
    if before: return "already shot"
    order(me, 23, **({"target": it} if how == "enemy" else {"x": X}))
    cooled = hurt = None
    for f in range(1, 31):
        if move_after is not None and f - 1 == move_after: order(me, 16, x=X - 20)
        now = step(1)
        if cooled is None and now[me].weapon_cooldown > 0: cooled = f
        if hurt is None and now[it].health < life: hurt = f; life = -1
    return cooled, hurt
print("1. frames from the order to (cooldown, damage), 4 tries each")
for kind in (U.MARINE, U.MARAUDER):
    for how in ("enemy", "attack-move"):
        for facing in ("toward", "away"): print("  ", kind.name, how, facing, [shot(kind, facing, how) for _ in range(4)], flush=True)
print("2. the same with a move some frames after the order")
for kind in (U.MARINE, U.MARAUDER):
    for facing in ("toward", "away"):
        for k in (0, 1, 2, 3, 4, 5, 6, 8): print("  ", kind.name, facing, "move after", k, [shot(kind, facing, "enemy", k) for _ in range(3)], flush=True)

print("3. the model", sys.argv[1]); fights = int(sys.argv[2]) if len(sys.argv) > 2 else 48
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
