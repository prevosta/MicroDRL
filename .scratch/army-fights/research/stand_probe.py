"""How far does the game itself send a unit after an enemy when the unit has no order, as after "keep"? Step 1 of ../defend.md. In the microdrl image,
with the repository on /app and the maps on /maps: python -B FILE [KIND ...]

An enemy Marine comes to a gap from our unit, stands there for 3 seconds, shooting if it can, and walks away. Ours has no order at all, or holds its
position. Both are filled up all the time, so nobody dies. The map is revealed, as in our fights."""
import sys; from pathlib import Path; sys.path[:0] = ["/app", str(Path(__file__).parent)]
import math

from units_probe import HOLD, MOVE, STOP, Lab, U

KINDS = [U.MARINE, U.MARAUDER, U.HELLION, U.SIEGETANK]
lab = Lab()
for kind in [U[name] for name in sys.argv[1:]] or KINDS:
    reach = max(w.range for w in lab.data[kind.value].weapons)
    print(f"{kind.name}, range {reach:.0f}, sight {lab.kinds[kind.value].sight:.0f}", flush=True)
    for stance, order in (("no order", STOP), ("holds", HOLD)):
        for stop in (10, 8, 6.5, 4.5) if stance == "no order" else (4.5,):
            me, foe = lab.scene((kind, 1, 0, 0), (U.MARINE, 2, 16, 0))
            lab.order(me, order); lab.step(4); start = lab.unit(me).pos; shots = 0; last = 0.0; far = []; orders = set()
            apart = stop + lab.unit(me).radius + lab.unit(foe).radius
            for frame in range(0, 400, 4):
                if frame == 0: lab.order(foe, MOVE, x=apart)
                if frame == 112: lab.order(foe, HOLD)
                if frame == 160: lab.order(foe, MOVE, x=24)
                lab.step(4); lab.fill(me, foe); u = lab.unit(me)
                far.append(math.hypot(u.pos.x - start.x, u.pos.y - start.y)); shots += u.weapon_cooldown > last + 1; last = u.weapon_cooldown
                orders |= set(lab.short(me)[1])
            print(f"  {stance:8} enemy comes to {stop:4}: farthest {max(far):4.1f}, when it leaves {far[39]:4.1f}, at the end {far[-1]:4.1f} away; {shots} shots; orders seen {sorted(orders)}", flush=True)
lab.g.close()
