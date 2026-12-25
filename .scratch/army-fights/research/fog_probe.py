"""What the game tells and allows with fog: about enemies out of sight, orders to them, and turning the fog on and off.
Run in the microdrl image with the repository on /app and the maps on /maps: python -B FILE"""
import sys, time; sys.path.insert(0, "/app")
from pathlib import Path
import numpy as np
from s2clientprotocol import raw_pb2, sc2api_pb2 as sc
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
import battle

g = battle.Game()
show = battle.Client.debug_show_map
async def nothing(self): pass
battle.Client.debug_show_map = nothing
g.start(Path("/maps/PylonAIE_v4.SC2Map")); fog_grid = g.start_raw.pathing_grid.data
def observe(): g.run(g._observe()); return g.observation.raw_data
def step(n): g.run(g.client.step(n)); return observe()
def toggle(): g.run(show(g.client))
def make(kind, x, y, player, n=1): g.run(g.client.debug_create_unit([(kind, n, Point2((x, y)), player)]))
def side(a): return {u.tag: u for u in g.units if u.alliance == a}
def names(a): return sorted((g.types.name[u.unit_type], raw_pb2.DisplayType.Name(u.display_type)) for u in side(a).values())
def order(tag, ability=23, x=None, y=None, target=None):
    o = raw_pb2.ActionRawUnitCommand(unit_tags=[tag], ability_id=ability)
    if target: o.target_unit_tag = target
    elif x is not None: o.target_world_space_pos.x, o.target_world_space_pos.y = x, y
    return list(g.run(g.client._execute(action=sc.RequestAction(actions=[sc.Action(action_raw=raw_pb2.ActionRaw(unit_command=o))]))).action.result)
def clear():
    toggle(); step(40)
    old = [*side(1), *side(4)]
    if old: g.run(g.client.debug_kill_unit(old))
    toggle(); step(40)
def visibility():
    v = g.observation.raw_data.map_state.visibility; return dict(zip(*np.unique(np.frombuffer(v.data, np.uint8), return_counts=True)))

place = next(p for p in g.places(1) if p.kind == "open"); (ax, ay), (bx, by) = place.ends
print("1. FAR APART", round(np.hypot(ax - bx, ay - by), 1))
make(U.MARINE, ax, ay, 1, 3); make(U.ZERGLING, bx, by, 2, 3); step(4)
print("fog: enemies", names(4), "visibility cells", visibility())
def until(shown):
    """Frames until the enemies are in the data, or gone from it."""
    for f in range(100):
        observe()
        if bool(side(4)) == shown: return f
        step(1)
toggle(); print("shown after frames:", until(True), names(4), visibility())
hidden = dict(side(4)); toggle(); print("gone after frames:", until(False))
print("three more times:", [(toggle(), until(k % 2 == 0))[1] for k in range(6)])
print("2. ORDERS TO ENEMIES OUT OF SIGHT:", [order(t, x=ax, y=ay) for t in hidden])
for i in range(12):
    step(8); s = side(4)
    print("  frame", 8 * (i + 1), "seen", len(s), "at", [round(float(np.hypot(u.pos.x - ax, u.pos.y - ay)), 1) for u in s.values()], "dead", len(g.dead), end=";")
print()
clear()
print("3. DEATH OUT OF SIGHT")
make(U.MARINE, ax, ay, 1); make(U.ZERGLING, bx, by, 2); step(2); toggle(); step(40); tag = list(side(4)); toggle(); step(40)
g.run(g.client.debug_kill_unit(tag)); step(2); print("dead event has it:", tag[0] in g.dead)
clear()
print("4. TIME of a decision, 10 against 20")
make(U.MARINE, ax, ay, 1, 10); make(U.ZERGLING, bx, by, 2, 20); step(4)
def ms(f, n=60):
    r = []
    for _ in range(n): t = time.perf_counter(); f(); r.append(time.perf_counter() - t)
    return round(float(np.median(r)) * 1000, 2)
print("observe", ms(observe), "step and observe", ms(lambda: step(1)), "toggle", ms(toggle), "both views", ms(lambda: (step(1), toggle(), observe(), toggle())))
clear()
print("5. HIGH GROUND, enemy Marine above our Marauder")
from terrain import Terrain
walk, h = g.ground.walkable, g.ground.height
spot = next((x, y) for y in range(20, walk.shape[0] - 20) for x in range(20, walk.shape[1] - 20)
    if walk[y-1:y+2, x-1:x+2].all() and walk[y-1:y+2, x+4:x+7].all() and np.ptp(h[y-1:y+2, x-1:x+2]) < .1 and np.ptp(h[y-1:y+2, x+4:x+7]) < .1 and h[y, x+5] - h[y, x] > 1.5)
x, y = spot
for shown in (False, True):
    if shown: toggle(); step(40)
    make(U.MARAUDER, x + .5, y + .5, 1); make(U.MARINE, x + 5.5, y + .5, 2); step(3)
    print("map shown" if shown else "fog", "enemies in data", names(4))
    if not side(4) and not shown: toggle(); step(40); foe = list(side(4))[0]; toggle(); step(40)
    else: foe = list(side(4))[0]
    ours = list(side(1))[0]
    for f in range(0, 240, 8):
        if f % 80 == 0: print("  order to attack it:", order(ours, target=foe), end="")
        order(foe, target=ours); step(8)
        a, b = side(1).get(ours), side(4).get(foe)
        if f % 40 == 0: print("  ", f + 8, "ours", a and round(a.health), "at", a and round(a.pos.x - x, 1), "enemy", (round(b.health), raw_pb2.DisplayType.Name(b.display_type)) if b else "not in data", end=";")
    print()
    if shown: toggle()
    clear()
print("6. WALKING MAP: cells that differ between fog and shown")
toggle(); step(40); shown_grid = g.run(g.client.get_game_info())._proto.start_raw.pathing_grid.data
a, b = (np.unpackbits(np.frombuffer(d, np.uint8)) for d in (fog_grid, shown_grid)); print((a != b).sum(), "of", len(a), "walkable only in fog", ((a == 1) & (b == 0)).sum())
g.close()
