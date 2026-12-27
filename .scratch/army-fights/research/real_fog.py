"""What differs when the map is not revealed, as in a ladder game: a Cyclone's lock, a sieged Tank's shots, cloaked enemies.
The enemy is a second player, so its own StarCraft II tells what really happens to its units. Runs in the container, about a minute.
Run in the microdrl image with the repository on /app and the maps on /maps: python -B FILE [tank]"""
import sys; sys.path.insert(0, "/app")
import math
from pathlib import Path
from s2clientprotocol import debug_pb2, raw_pb2, sc2api_pb2 as sc
from sc2.ids.ability_id import AbilityId as A
from sc2.ids.buff_id import BuffId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
import battle
from second import ModelPlayer


class Watcher(ModelPlayer):
    """Joins, watches, and does nothing by itself."""
    async def begin(self, game): pass
    async def act(self): pass


show = battle.Client.debug_show_map
async def nothing(self): pass
battle.Client.debug_show_map = nothing
g, them = battle.Game(), Watcher(None)
g.start(Path("/maps/PylonAIE_v4.SC2Map"), "Zerg", second=them)
place = next(p for p in g.places(1) if p.kind == "open"); (X, Y) = place.ends[0]
sight = {u.unit_id: u.sight_range for u in g.unit_data}


async def go(n=1): await g._advance(n); await g._observe()
def step(n=1): g.run(go(n))
def of(player, tag): return next((u for u in player.units if u.tag == tag), None)
def debug(*c): g.run(g.client._execute(debug=sc.RequestDebug(debug=c)))
def gap(a, b): a, b = of(g, a), of(them, b); return math.hypot(a.pos.x - b.pos.x, a.pos.y - b.pos.y) - a.radius - b.radius
def order(player, tag, ability, x=None, y=0, target=None):
    o = raw_pb2.ActionRawUnitCommand(unit_tags=[tag], ability_id=ability.value)
    if x is not None: o.target_world_space_pos.x, o.target_world_space_pos.y = X + x, Y + y
    if target: o.target_unit_tag = target
    return list(g.run(player.client._execute(action=sc.RequestAction(actions=[sc.Action(action_raw=raw_pb2.ActionRaw(unit_command=o))]))).action.result)
def scene(*units):
    while old := [u.tag for p in (g, them) for u in p.units if u.alliance == 1]: g.run(g.client.debug_kill_unit(old)); step(8)
    tags = []
    for kind, player, x, y in units:
        g.run(g.client.debug_create_unit([(kind, 1, Point2((X + x, Y + y)), player)])); step(4)
        owner = g if player == 1 else them
        tags.append(next(u.tag for u in owner.units if u.alliance == 1 and u.unit_type == kind.value and u.tag not in tags)); order(owner, tags[-1], A.HOLDPOSITION_HOLD)
    step(4); return tags
def shown(tag):
    u = of(g, tag); return "not in our data" if u is None else raw_pb2.DisplayType.Name(u.display_type)


def lock(to, spotter=False):
    units = [(U.CYCLONE, 1, -8, 0), (U.ULTRALISK, 2, 6, 0)] + [(U.OVERSEER, 1, 8, 0)] * spotter
    c, t, *_ = scene(*units); order(g, c, A.MOVE_MOVE, x=6); first = None
    for f in range(500):
        step(); target = of(them, t); locked = BuffId.LOCKON.value in target.buff_ids
        debug(debug_pb2.DebugCommand(unit_value=debug_pb2.DebugSetUnitValue(unit_value=debug_pb2.DebugSetUnitValue.Life, value=500, unit_tag=t)))
        if first is None:
            if gap(c, t) < 6.9 and not locked: order(g, c, A.LOCKON_LOCKON, target=t)
            if locked: first = f; order(g, c, A.MOVE_MOVE, x=6 - to); hidden = None
            continue
        if hidden is None and shown(t) != "Visible": hidden = f - first, round(gap(c, t), 1)
        if not locked: break
    print(f"  Cyclone (sight {sight[U.CYCLONE.value]}) goes to {to} from the target{', a spotter of ours above the target' if spotter else ''}: locked {f - first if first is not None else None} frames, "
          f"last gap {gap(c, t):.1f}, first out of our sight after (frames, gap) {hidden if first is not None else None}, we now see it: {shown(t)}", flush=True)


def tank(far, spotter=False):
    for turn in range(16):  # until the target stands where we want it: not every spot is free ground
        x, y = far * math.cos(turn * math.pi / 8), far * math.sin(turn * math.pi / 8)
        t, foe, *_ = scene((U.SIEGETANKSIEGED, 1, 0, 0), (U.ULTRALISK, 2, x, y), *[(U.OVERSEER, 1, x, y)] * spotter)
        if abs(gap(t, foe) + of(g, t).radius + of(them, foe).radius - far) < .5: break
    before = of(them, foe).health; g_ = gap(t, foe); shots = 0; at = shown(foe)
    for f in range(140): step(); now = of(them, foe).health; shots += now < before - 5; before = now
    print(f"  sieged Tank (sight {sight[U.SIEGETANKSIEGED.value]}), target at gap {g_:.1f}, {at}{', with a spotter' if spotter else ''}: {shots} hits by itself in 140 frames", flush=True)


def cloaked():
    m, d = scene((U.MARINE, 1, 0, 0), (U.DARKTEMPLAR, 2, 8, 0)); told = order(them, d, A.ATTACK_ATTACK, x=0); killed = None
    for f in range(200):
        step()
        if of(g, m) is None: killed = f; break
    u = of(g, d); print(f"  Dark Templar of the second player: order {told}, our Marine dead after {killed}; for us it is {shown(d)}, health {u and u.health}, cloak {u and raw_pb2.CloakState.Name(u.cloak)}", flush=True)


for revealed in (False, True):
    if revealed: g.run(show(g.client)); step(8)
    a, b = scene((U.MARINE, 1, -15, 0), (U.MARINE, 2, 15, 0))
    print(f"== map revealed: {revealed}. Marines {gap(a, b):.0f} apart: we see theirs: {shown(b)}, they see ours: {next((raw_pb2.DisplayType.Name(u.display_type) for u in them.units if u.tag == a), 'not in their data')}", flush=True)
    if "tank" not in sys.argv:
        for to in (9, 14, 16.5): lock(to); lock(to)
        lock(14, spotter=True)
        cloaked()
    for far in (9, 14, 14): tank(far)
    tank(14, spotter=True)
g.close()
