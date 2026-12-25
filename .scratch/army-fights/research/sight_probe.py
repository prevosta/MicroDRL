"""How well a simple rule gives the ground that a unit sees: compared with the game's own fog, by cell."""
import sys; sys.path.insert(0, "/app")
from pathlib import Path
import numpy as np
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
import battle

show = battle.Client.debug_show_map
async def nothing(self): pass
battle.Client.debug_show_map = nothing
g = battle.Game()
total = {}
RISES = (-20, -0.5, 0.25, 0.5, 0.75, 1, 1.25, 1.5, 1.75, 2, 3, 20)
for name in ("PylonAIE_v4", "LeyLinesAIE_v3"):
    g.start(Path(f"/maps/{name}.SC2Map")); sight = {u.unit_id: u.sight_range for u in g.unit_data}
    ground = g.ground; walk, h = ground.walkable, ground.height
    yy, xx = np.mgrid[: walk.shape[0], : walk.shape[1]] + 0.5
    for kind in (U.MARINE,):
        for place in g.places(12):
            for x, y in place.ends:
                old = [u.tag for u in g.units if u.alliance == 1]
                if old: g.run(g.client.debug_kill_unit(old))
                g.run(g.client.step(40))
                g.run(g.client.debug_create_unit([(kind, 1, Point2((x, y)), 1)])); g.run(g.client.step(24)); g.run(g._observe())
                u = next(u for u in g.units if u.alliance == 1); v = g.observation.raw_data.map_state.visibility
                seen = np.frombuffer(v.data, np.uint8).reshape(v.size.y, v.size.x) == 2
                d = np.hypot(xx - u.pos.x, yy - u.pos.y); r = sight[u.unit_type]
                near = walk & (d < r + 4); own = h[int(u.pos.y), int(u.pos.x)]
                rise = h - own
                parts = {f"rise {lo} to {hi}, in range": near & (rise >= lo) & (rise < hi) & (d <= r - 0.7) for lo, hi in zip(RISES, RISES[1:])}
                parts |= {f"level, distance minus sight {e:+.1f}": near & (abs(rise) < 0.5) & (abs(d - r - e) < 0.1) for e in np.arange(-1, 1.6, 0.25)}
                for part, cells in parts.items():
                    t = total.setdefault((kind.name, r, part), [0, 0]); t[0] += cells.sum(); t[1] += (cells & seen).sum()
for k, (n, seen) in total.items():
    if n: print(*k, "| cells", n, "| seen", f"{seen / n:.1%}")
g.close()
