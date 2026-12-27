"""What the Terran ground units do in the game, next to what the inputs say: weapons, forms, Lock On, Mine and Ghost, SCV.
Run in the microdrl image with the repository on /app and the maps on /maps: python -B FILE weapons|reach|walk|splash|forms|lock|mine|ghost|scv|repair|heal|boost|cargo [more ...]

Units are filled up again after every frame, so that nobody dies and each hit is seen by itself. See terran-units.md, "Probes"."""
import sys; sys.path[:0] = ["/app"]
import math
from collections import Counter
from pathlib import Path
from s2clientprotocol import debug_pb2, query_pb2, raw_pb2, sc2api_pb2
from sc2.ids.ability_id import AbilityId as A
from sc2.ids.buff_id import BuffId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
import battle
from view import Kind, hit

LIFE, SHIELDS, ENERGY = debug_pb2.DebugSetUnitValue.Life, debug_pb2.DebugSetUnitValue.Shields, debug_pb2.DebugSetUnitValue.Energy
HOLD, MOVE, ATTACK, STOP = A.HOLDPOSITION_HOLD, A.MOVE_MOVE, A.ATTACK_ATTACK, A.STOP_STOP


class Lab:
    def __init__(self):
        self.g = g = battle.Game(); g.start(Path("/maps/PylonAIE_v4.SC2Map"))
        place = next(p for p in g.places(1) if p.kind == "open"); self.x, self.y = place.ends[0]
        self.kinds = {u.unit_id: Kind(u) for u in g.unit_data}; self.data = {u.unit_id: u for u in g.unit_data}
        self.names = {a.ability_id: a.friendly_name for a in self.ask(data=sc2api_pb2.RequestData(ability_id=True)).data.abilities}

    def ask(self, **request): return self.g.run(self.g.client._execute(**request))
    def debug(self, *commands): self.ask(debug=sc2api_pb2.RequestDebug(debug=commands))
    def set(self, tag, what, value): self.debug(debug_pb2.DebugCommand(unit_value=debug_pb2.DebugSetUnitValue(unit_value=what, value=value, unit_tag=tag)))
    def step(self, n=1): self.g.run(self.g.client.step(n)); self.g.run(self.g._observe())
    def unit(self, tag): return next((u for u in self.g.units if u.tag == tag), None)

    def scene(self, *units):
        """units: type, player, x and y from the middle of an open place. Returns their tags; all hold their position."""
        while old := [u.tag for u in self.g.units if u.alliance in (1, 4)]: self.g.run(self.g.client.debug_kill_unit(old)); self.step(8)
        tags = []
        for kind, player, x, y in units:
            before = {u.tag for u in self.g.units}
            self.g.run(self.g.client.debug_create_unit([(kind, 1, Point2((self.x + x, self.y + y)), player)])); self.step(3)
            tags.append(next(u.tag for u in self.g.units if u.tag not in before and u.unit_type == kind.value))
            self.order(tags[-1], HOLD)
        self.step(4); self.was = {}; return tags

    def order(self, tag, ability, x=None, y=0.0, target=None):
        o = raw_pb2.ActionRawUnitCommand(unit_tags=[tag], ability_id=ability.value)
        if x is not None: o.target_world_space_pos.x, o.target_world_space_pos.y = self.x + x, self.y + y
        if target: o.target_unit_tag = target
        return self.act(raw_pb2.ActionRaw(unit_command=o))

    def act(self, raw): return list(self.ask(action=sc2api_pb2.RequestAction(actions=[sc2api_pb2.Action(action_raw=raw)])).action.result)
    def toggle(self, tag, ability): return self.act(raw_pb2.ActionRaw(toggle_autocast=raw_pb2.ActionRawToggleAutocast(ability_id=ability.value, unit_tags=[tag])))

    def offered(self, tag):
        q = query_pb2.RequestQuery(abilities=[query_pb2.RequestQueryAvailableAbilities(unit_tag=tag)])
        return {x.ability_id for x in self.ask(query=q).query.abilities[0].abilities}

    def fill(self, *tags):
        """What each lost since the frame before, as (health, shields). Fills up those below 70%, which shows a frame later."""
        lost = []
        for tag in tags:
            u = self.unit(tag)
            if u is None: lost.append(None); continue
            a, b = self.was.get(tag, (u.health_max, u.shield_max)); self.was[tag] = u.health, u.shield
            lost.append((round(max(a - u.health, 0), 1), round(max(b - u.shield, 0), 1)))
            if u.health < .7 * u.health_max: self.set(tag, LIFE, u.health_max)
            if u.shield < .7 * u.shield_max: self.set(tag, SHIELDS, u.shield_max)
        return lost

    def gap(self, a, b):
        a, b = self.unit(a), self.unit(b); return math.hypot(a.pos.x - b.pos.x, a.pos.y - b.pos.y) - a.radius - b.radius

    def short(self, tag):
        u = self.unit(tag)
        if u is None: return "gone"
        return (U(u.unit_type).name, [self.names.get(o.ability_id, o.ability_id) for o in u.orders], [BuffId(b).name for b in u.buff_ids], "loading" if u.weapon_cooldown > 0 else "loaded")


OURS = [U.MARINE, U.MARAUDER, U.REAPER, U.HELLION, U.HELLIONTANK, U.SIEGETANK, U.SIEGETANKSIEGED, U.THOR, U.THORAP, U.VIKINGASSAULT, U.VIKINGFIGHTER, U.SCV, U.CYCLONE, U.GHOST, U.WIDOWMINE, U.WIDOWMINEBURROWED]
TARGETS = [(U.HELLION, "light"), (U.MARAUDER, "armoured"), (U.PHOENIX, "light, flies"), (U.MEDIVAC, "armoured, flies")]


def weapons(lab):
    for kind in OURS:
        d, k = lab.data[kind.value], lab.kinds[kind.value]
        tag, = lab.scene((kind, 1, 0, 0)); u = lab.unit(tag)
        print(f"{d.name}: cost {k.cost}, life {u.health_max:.0f}, armour {k.armor:.0f}, speed {k.speed:.2f}, radius {u.radius:.2f}, sight {k.sight}, energy {u.energy:.0f}, flies {u.is_flying}, attributes {sorted(d.attributes)}, weapons",
              [(w.type, w.damage, w.attacks, round(w.range, 2), round(w.speed * 16, 1), [(b.attribute, b.bonus) for b in w.damage_bonus]) for w in d.weapons], "offered", sorted(lab.names[a] for a in lab.offered(tag)), flush=True)
        for target, what in TARGETS:
            flies = target in (U.PHOENIX, U.MEDIVAC); damage, reach, period = hit(k, lab.kinds[target.value], 0, 0, flies)
            if not damage: continue
            a, b = lab.scene((kind, 1, 0, 0), (target, 2, min(reach, 9) + 0.5, 0))
            if kind == U.CYCLONE: lab.toggle(a, A.LOCKON_LOCKON)
            told, shots, hits, last = lab.order(a, ATTACK, target=b), [], [], 0
            for _ in range(200):
                lab.step(); now = lab.unit(a)
                if now is None: break
                if now.weapon_cooldown > last + 1: shots.append((lab.g.frame, round(lab.gap(a, b), 2), round(now.weapon_cooldown, 1)))
                last = now.weapon_cooldown; lost = lab.fill(b, a)[0]
                if lost and sum(lost) > 1.5: hits.append((lab.g.frame, sum(lost)))
            groups = []  # hits of one attack come within a few frames
            for f, l in hits:
                if groups and f - groups[-1][0] < period / 2: groups[-1][1] += l
                else: groups.append([f, l])
            every = (groups[-1][0] - groups[0][0]) / (len(groups) - 1) if len(groups) > 1 else math.nan
            got = sorted(g[1] for g in groups[1:-1] or groups); middle = got[len(got) // 2] if got else 0
            print(f"   {what:16} view: {damage:5.1f} every {period:5.1f} from {reach:4.1f} | game: {middle:5.1f} every {every:5.1f}, first shots at {[s[1] for s in shots[:2]]}, cooldown {shots[0][2] if shots else None}, all {[round(g[1], 1) for g in groups[:6]]}"
                  + ("" if abs(middle - damage) < 1.1 and abs(every - period) < 2 else "   <-- DIFFERS") + f" {told if told != [1] else ''}", flush=True)


def reach(lab):
    """From how far each unit begins to shoot when it walks up to a target that stands."""
    for kind in OURS:
        for target, what in TARGETS:
            damage, far, _ = hit(lab.kinds[kind.value], lab.kinds[target.value], 0, 0, target in (U.PHOENIX, U.MEDIVAC))
            if not damage or not lab.kinds[kind.value].speed or what.startswith("armoured"): continue
            a, b = lab.scene((kind, 1, -far - 5, 0), (target, 2, 0, 0)); lab.order(b, HOLD); lab.order(a, ATTACK, target=b)
            for _ in range(700):  # a Thor needs a long way round some things that others pass
                gap = lab.gap(a, b); lab.step(); lab.fill(a, b)
                if lab.unit(a).weapon_cooldown > 0: print(f"{kind.name:14} {what:14} view {far:4.1f}, first shot at {gap:5.2f}", flush=True); break
            else: print(f"{kind.name:14} {what:14} view {far:4.1f}, no shot, now at {lab.gap(a, b):.2f} {lab.short(a)}", flush=True)


def walk(lab):
    """Whether large units get from one end of our places to the other, where fights are staged."""
    size = lambda t: lab.data[t.value].name
    for place in lab.g.places(8):
        if place.kind == "base": continue
        (ax, ay), (bx, by) = place.ends; told = []
        for kind in (U.MARINE, U.SIEGETANK, U.THOR):
            t, = lab.scene((kind, 1, ax - lab.x, ay - lab.y)); u = lab.unit(t); began = math.hypot(u.pos.x - ax, u.pos.y - ay)
            lab.order(t, MOVE, x=bx - lab.x, y=by - lab.y); far = math.hypot(bx - ax, by - ay); still, before = 0, (u.pos.x, u.pos.y)
            for f in range(8, 1200, 8):
                lab.step(8); u = lab.unit(t); left = math.hypot(u.pos.x - bx, u.pos.y - by)
                still = still + 1 if math.hypot(u.pos.x - before[0], u.pos.y - before[1]) < .1 else 0; before = u.pos.x, u.pos.y
                if left < 1.5 or still > 5: break
            told.append(f"{size(kind)} {'arrived' if left < 1.5 else f'STUCK {left:.1f} of {far:.1f} before the end'} in {f} (put {began:.1f} off)")
        print(place.name, "|", "; ".join(told), flush=True)


def splash(lab):
    """Who else is hurt: Marines of both sides around an Infestor that is shot at (it has no weapon, so only the shooter hurts our Marine). Distances from edge to edge, along the shot and across it."""
    shooters = [(U.HELLION, 4), (U.HELLIONTANK, 1.5), (U.SIEGETANK, 6), (U.SIEGETANKSIEGED, 9), (U.THOR, 6), (U.ULTRALISK, .8), (U.ARCHON, 2), (U.COLOSSUS, 6), (U.IMMORTAL, 5), (U.LURKERMPBURROWED, 6)]
    for kind, far in shooters:
        hurt = {"theirs": [], "ours": []}; spared = {"theirs": [], "ours": []}
        for dx, dy in ((0, .8), (0, 1.3), (0, 1.8), (0, 2.4), (0, 3), (.9, 0), (1.5, 0), (2.5, 0), (3.5, 0), (4.5, 0), (-1, .6), (1, 1)):
            for side in (2, 1):
                r = lab.kinds[kind.value]; s, m, o = lab.scene((kind, 1, 0, 0), (U.INFESTOR, 2, far + 1.5, 0), (U.MARINE, side, far + 1.5 + dx, dy)); lab.order(o, HOLD)
                lab.order(s, ATTACK, target=m); who = "ours" if side == 1 else "theirs"
                for _ in range(110):
                    a, b = lab.unit(m), lab.unit(o); at = round(a.pos.x and b.pos.x - a.pos.x, 1), round(b.pos.y - a.pos.y, 1); lab.step(); first, other = lab.fill(m, o)[:2]
                    if first is None or first[0] > 6.5:  # our Marine's own shots at it do 6
                        lab.step(2); other = max(other or (99,), lab.fill(o)[0] or (99,)); break
                else: continue
                # a Marine that stands next to its foe may be hurt by its own fight: only losses at the moment of the shot count
                (hurt if other[0] > 6.5 else spared)[who].append((*at, other[0]) if other[0] > 6.5 else at)
        print(f"{kind.name}: hurt {hurt}\n    spared {spared}", flush=True)
    for kind in (U.PHOTONCANNON, U.OBSERVER, U.OVERSEER, U.RAVEN, U.MISSILETURRET, U.MARINE):
        t, = lab.scene((kind, 2, 0, 0)); print(f"{kind.name} of the enemy: detect_range {lab.unit(t).detect_range}", flush=True)


def forms(lab):
    lab.debug(debug_pb2.DebugCommand(game_state=debug_pb2.tech_tree))
    pairs = [(U.SIEGETANK, A.SIEGEMODE_SIEGEMODE, U.SIEGETANKSIEGED, A.UNSIEGE_UNSIEGE), (U.VIKINGASSAULT, A.MORPH_VIKINGFIGHTERMODE, U.VIKINGFIGHTER, A.MORPH_VIKINGASSAULTMODE),
             (U.WIDOWMINE, A.BURROWDOWN_WIDOWMINE, U.WIDOWMINEBURROWED, A.BURROWUP_WIDOWMINE), (U.THOR, A.MORPH_THORHIGHIMPACTMODE, U.THORAP, A.MORPH_THOREXPLOSIVEMODE),
             (U.HELLION, A.MORPH_HELLBAT, U.HELLIONTANK, A.MORPH_HELLION)]
    for first, there, second, back in pairs:
        tag, foe = lab.scene((first, 1, 0, 0), (U.MARAUDER, 2, 12, 0)); print(f"== {first.name} (cost {lab.kinds[first.value].cost}) and {second.name} (cost {lab.kinds[second.value].cost})", flush=True)
        for ability, goal in ((there, second), (back, first)):
            before = lab.unit(tag); x, y = before.pos.x, before.pos.y; start = lab.g.frame
            print(f"  {ability.name}: offered {ability.value in lab.offered(tag)}, order {lab.order(tag, ability)}"); last, changed, free, moved = None, None, None, None
            for f in range(1, 140):
                lab.step(); u = lab.unit(tag)
                if u is None: print("   gone"); break
                now = (lab.short(tag), u.is_flying, u.is_burrowed, round(u.radius, 2), len(lab.offered(tag)))
                if now != last: print(f"   +{f:3}", now, flush=True); last = now
                if f in (4, 20): print(f"   +{f:3} told to move:", lab.order(tag, MOVE, x=-6))
                if changed is None and u.unit_type == goal.value: changed = f
                if changed and f == changed + 2: print("        told to move after the change:", lab.order(tag, MOVE, x=-6), "offered", sorted(lab.names[a] for a in lab.offered(tag)))
                if moved is None and math.hypot(u.pos.x - x, u.pos.y - y) > 0.3: moved = f
            print(f"   type changed after {changed} frames, moved after {moved}"); lab.order(tag, STOP); lab.step(4)
    print("== a sieged Tank: how near", flush=True)
    for x in (1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 12.0, 14.0, 15.0, 16.0):
        t, m = lab.scene((U.SIEGETANKSIEGED, 1, 0, 0), (U.MARAUDER, 2, x, 0)); gap = lab.gap(t, m); told, lost = lab.order(t, ATTACK, target=m), 0
        for _ in range(70): lab.step(); lost = max(lost, sum(lab.fill(m, t)[0] or (0,)))
        print(f"   edge to edge {gap:5.2f}, middle to middle {gap + lab.unit(t).radius + lab.unit(m).radius:5.2f}: order {told}, lost {lost}", flush=True)
    print("== its circle: Marines in a line across, theirs and ours", flush=True)
    row = [(U.MARINE, 2 if i % 2 else 1, 9.0, 0.8 * i) for i in range(1, 6)]
    t, m, *others = lab.scene((U.SIEGETANKSIEGED, 1, 0, 0), (U.MARAUDER, 2, 9.0, 0), *row); lab.order(t, ATTACK, target=m)
    for _ in range(80):
        before = {o: math.hypot(lab.unit(o).pos.x - lab.unit(m).pos.x, lab.unit(o).pos.y - lab.unit(m).pos.y) for o in others if lab.unit(o)}; who = {o: lab.unit(o).alliance for o in before}
        lab.step(); lost = lab.fill(m, *others)
        if lost[0] and lost[0][0] > 20: print("   Marauder", lost[0], [(round(before.get(o, -1), 2), "ours" if who.get(o) == 1 else "theirs", l) for o, l in zip(others, lost[1:])]); break
    lab.fill(t)


def lock(lab):
    for how in ("attack-move", "attack the target", "walk past", "hold", "Lock On ordered, then walk away", "Lock On ordered, then attack another"):
        c, m, other = lab.scene((U.CYCLONE, 1, -12, 0), (U.ULTRALISK, 2, 0, 0), (U.MARAUDER, 2, 0, 5)); print(f"== {how}", flush=True)
        if how == "attack-move": print("  ", lab.order(c, ATTACK, x=0))
        if how == "attack the target": print("  ", lab.order(c, ATTACK, target=m))
        if how == "walk past": print("  ", lab.order(c, MOVE, x=8, y=-5))
        if how == "hold": lab.order(c, MOVE, x=-6); lab.step(60); lab.order(c, HOLD)
        if how.startswith("Lock"): print("  ", lab.order(c, A.LOCKON_LOCKON, target=m))
        last, total, start, away, ready_again, seen = None, 0.0, None, False, None, []
        for f in range(420):
            lab.step(); lost = lab.fill(m, c, other); got = sum(lost[0] or (0,)); total += got; offered = A.LOCKON_LOCKON.value in lab.offered(c)
            target = lab.unit(m); now = (lab.short(c), [BuffId(b).name for b in target.buff_ids], "offered" if offered else "not offered")
            if now != last and len(seen) < 24: print(f"   +{f:3} gap {lab.gap(c, m):5.2f}, lost so far {total:6.1f}", now, flush=True); seen.append(f)
            last = now; locked = any("LOCK" in b.upper() for b in [BuffId(b).name for b in target.buff_ids] + now[0][2])
            if locked and start is None: start = f, total
            if start and not locked and ready_again is None: print(f"   ended +{f} after {f - start[0]} frames, {total - start[1]:.0f} damage, gap {lab.gap(c, m):.2f}"); ready_again = f
            if start and not away and f > start[0] + 20 and how.startswith("Lock"):
                away = True; print("  ", "then", lab.order(c, MOVE, x=-40) if "walk" in how else lab.order(c, ATTACK, target=other))
            if ready_again and offered: print(f"   offered again {f - ready_again} frames after the end"); break


def mine(lab):
    for how in ("by itself", "ordered", "not burrowed"):
        row = [(U.MARINE, 1 if i % 2 else 2, 4.0, 0.7 * i) for i in range(1, 6)]
        w, m, *others = lab.scene((U.WIDOWMINE, 1, 0, 0), (U.MARAUDER, 2, 14, 0), *row); print(f"== {how}", flush=True)
        if how != "not burrowed": print("   burrow", lab.order(w, A.BURROWDOWN_WIDOWMINE)); lab.step(80)
        print("  ", lab.short(w), "offered", sorted(lab.names[a] for a in lab.offered(w)), "cloak", lab.unit(w).cloak)
        lab.order(m, MOVE, x=4, y=0); last, hits, ready = None, [], None
        for f in range(800):
            if how == "ordered" and f == 150: print("   attack ordered:", lab.order(w, A.WIDOWMINEATTACK_WIDOWMINEATTACK, target=m))
            places = {o: (lab.unit(o).pos.x, lab.unit(o).pos.y, lab.unit(o).alliance) for o in (m, *others) if lab.unit(o)}
            lab.step(); lost = lab.fill(m, *others, w); offered = A.WIDOWMINEATTACK_WIDOWMINEATTACK.value in lab.offered(w); now = (lab.short(w), offered)
            if now != last: print(f"   +{f:3}", now, flush=True); last = now
            if any(l is None or sum(l) > 30 for l in lost[:-1]):
                worst = max((o for o in places), key=lambda o: sum(lost[(m, *others).index(o)] or (999,)))
                print(f"   +{f:3} lost", [("ours" if p[2] == 1 else "theirs", round(math.hypot(p[0] - places[worst][0], p[1] - places[worst][1]), 2), lost[(m, *others).index(o)]) for o, p in places.items()]); hits.append(f)
                others = [o for o in others if lab.unit(o)]
                if len(hits) == 2 or lab.unit(m) is None: break
        print("   hits at", hits)
    w, z = lab.scene((U.WIDOWMINE, 1, 0, 0), (U.ZERGLING, 2, 12, 0)); lab.toggle(w, A.WIDOWMINEATTACK_WIDOWMINEATTACK); lab.order(w, A.BURROWDOWN_WIDOWMINE); lab.step(80)
    print("== an enemy told to attack the burrowed Mine:", lab.order(z, ATTACK, target=w), "and its spot:", lab.order(z, ATTACK, x=0)); lab.step(120); print("   Mine lost", lab.fill(w), "Zergling", lab.fill(z), lab.short(z))


def reload(lab):
    """How long a Mine needs between two shots, and whom its hit hurts, from the middle of the target to their edge. Overlords have
    no weapon and live through a hit."""
    for step, side in ((.45, 1), (.45, 2), (.6, 1)):
        w, m, *others = lab.scene((U.WIDOWMINE, 1, 0, 0), (U.OVERLORD, 2, 5, 0), *[(U.OVERLORD, side, 5.5 + .1 * i, 1.6 + step * i) for i in range(4)])
        lab.order(w, A.BURROWDOWN_WIDOWMINE); offered, hits = None, []
        for f in range(1100):
            lab.step(); lost = lab.fill(m, *others); now = A.WIDOWMINEATTACK_WIDOWMINEATTACK.value in lab.offered(w)
            if now != offered: print(f"   +{f}: attack {'offered' if now else 'not offered'}", lab.short(w), flush=True); offered = now
            if any(l and l[0] > 20 for l in lost):
                units = (m, *others); k = max(range(len(units)), key=lambda q: lost[q][0] if lost[q] else 0); at = lab.unit(units[k]).pos; hits.append(f)
                print(f"   +{f}: hit", [("ours" if u.alliance == 1 else "theirs", "middle to edge", round(math.hypot(u.pos.x - at.x, u.pos.y - at.y) - u.radius, 2), l[0]) for u, l in ((lab.unit(q), l) for q, l in zip(units, lost)) if u], flush=True)
                if len(hits) == 2 or step == .6 or side == 2: break
        print("   hits at", hits, flush=True)


def observer(lab):
    """Whether an enemy's Observer moves when told, and what the game shows of it."""
    for near in (0, 1):  # a Raven of ours that sees it, or none
        o, *_ = lab.scene((U.OBSERVER, 2, 0, 0), *([(U.RAVEN, 1, 5, 4)] if near else []))
        print("detected" if near else "not detected", "order", lab.order(o, MOVE, x=12), flush=True)
        for f in range(0, 64, 8):
            u = lab.unit(o); print("  ", f, u and (round(u.pos.x - lab.x, 2), "cloak", u.cloak, "display", u.display_type, "health", u.health, "detects", u.detect_range), flush=True); lab.step(8)


def ghost(lab):
    ultra, probe = U.ULTRALISK, U.ARCHON
    for how in ("left alone", "the Ghost is hurt", "the Ghost is told to move", "at a machine"):
        s, m = lab.scene((U.GHOST, 1, 0, 0), (U.THOR if how == "at a machine" else ultra, 2, 9, 0)); lab.set(s, ENERGY, 200); lab.step(2); before = lab.unit(s).energy
        print(f"== Snipe, {how}:", lab.order(s, A.EFFECT_GHOSTSNIPE, target=m), flush=True); last = None
        for f in range(1, 90):
            if f == 10 and how == "the Ghost is hurt": lab.set(s, LIFE, 60); z = lab.g.run(lab.g.client.debug_create_unit([(U.MARINE, 1, Point2((lab.x - 3, lab.y)), 2)]))
            if f == 10 and "move" in how: print("   move:", lab.order(s, MOVE, x=-6))
            lab.step(); u = lab.unit(s); now = (lab.short(s), [BuffId(b).name for b in lab.unit(m).buff_ids])
            lost = lab.fill(m)[0]
            if now != last: print(f"   +{f:3}", now, "energy", round(u.energy)); last = now
            if lost and sum(lost) > 20: print(f"   +{f:3} hit {lost}, energy {before:.0f} -> {u.energy:.0f}")
    row = [(U.ARCHON, 2, 8.0, 1.1 * i) for i in range(1, 3)] + [(U.SENTRY, 1, 8.0, -0.6 * i) for i in range(1, 5)]
    s, m, *others = lab.scene((U.GHOST, 1, 0, 0), (U.HIGHTEMPLAR, 2, 8, 0), *row); lab.set(s, ENERGY, 200)
    for o in (m, *others): lab.set(o, ENERGY, 200)
    lab.step(2); before = {o: (lab.unit(o).shield, lab.unit(o).energy) for o in (m, *others)}; own = lab.unit(s).energy
    print("== EMP:", lab.order(s, A.EMP_EMP, x=8), flush=True)
    for f in range(1, 60):
        lab.step()
        if any(lab.unit(o) and lab.unit(o).shield < before[o][0] - 20 for o in (m, *others)):
            print(f"   +{f} own energy {own:.0f} -> {lab.unit(s).energy:.0f}:", [(U(lab.unit(o).unit_type).name, "ours" if lab.unit(o).alliance == 1 else "theirs", "gap to the middle of the circle", round(math.hypot(lab.unit(o).pos.x - lab.x - 8, lab.unit(o).pos.y - lab.y) - lab.unit(o).radius, 2),
                  "shield", round(before[o][0]), "->", round(lab.unit(o).shield), "energy", round(before[o][1]), "->", round(lab.unit(o).energy)) for o in (m, *others) if lab.unit(o)]); break


def scv(lab):
    print("== whom attack-moving enemies shoot first: SCV and Marine at the same distance", flush=True)
    for foe in (U.MARINE, U.ZERGLING, U.ZEALOT, U.STALKER, U.ROACH):
        count = {"SCV": 0, "Marine": 0}
        for side in (1.5, -1.5) * 3:
            s, m, e = lab.scene((U.SCV, 1, 0, side), (U.MARINE, 1, 0, -side), (foe, 2, 9, 0)); lab.order(e, ATTACK, x=0)
            for _ in range(160):
                lab.step(); a, b = lab.unit(s), lab.unit(m)
                if a is None or b is None or a.health < a.health_max or b.health < b.health_max: count["SCV" if a is None or a.health < a.health_max else "Marine"] += 1; break
        print("  ", foe.name, count, flush=True)
    for minerals in (False, True):
        if minerals: lab.debug(debug_pb2.DebugCommand(game_state=debug_pb2.all_resources))
        lab.step(4)
        for how in ("hold", "attack-move", "nothing"):
            s, t = lab.scene((U.SCV, 1, 0, 0), (U.SIEGETANK, 1, 2.5, 0)); lab.set(t, LIFE, 60); p = lab.g.observation.raw_data.player; o = lab.g.observation.player_common; money = o.minerals, o.vespene
            told = lab.toggle(s, A.EFFECT_REPAIR_SCV)
            if how == "attack-move": lab.order(s, ATTACK, x=8)
            if how == "nothing": lab.order(s, STOP)
            seen = []
            for _ in range(160):
                lab.step(); now = lab.short(s)[1]
                if not seen or seen[-1] != now: seen.append(now)
            o = lab.g.observation.player_common; print(f"== repair by itself, {how}, resources {money} -> {(o.minerals, o.vespene)}: toggled {told}, Tank 60 -> {lab.unit(t).health:.0f} in 160 frames, orders {seen[:6]}", flush=True)


def treat(lab, healer, ability, friends, energy):
    """Ordered by hand, with auto-cast off: from near, from far, on one that is not hurt, and while told to move."""
    print("auto-cast switched off:", end=" ")
    for friend, x, life, how in friends:
        h, f = lab.scene((healer, 1, 0, 0), (friend, 1, x, 0)); told = lab.toggle(h, ability)
        if energy: lab.set(h, ENERGY, 100)
        lab.order(h, STOP); full = lab.unit(f).health_max; lab.set(f, LIFE, full * life); lab.step(30)
        o = lab.g.observation.player_common; idle, e, money = lab.unit(f).health, lab.unit(h).energy, (o.minerals, o.vespene)
        print(f"{told}, {friend.name} at gap {lab.gap(h, f):.1f}: {full * life:.0f} -> {idle:.0f} of {full:.0f} in 30 frames without an order; order {how}:", lab.order(h, ability, target=f), "offered", ability.value in lab.offered(h), flush=True)
        first, last, seen = None, None, []
        for t in range(1, 241):
            if how == "then move" and t == 40: print("   move", lab.order(h, MOVE, x=-8))
            lab.step(); u = lab.unit(f); now = lab.short(h)
            if now not in seen: seen.append(now); print(f"   +{t:3} {now}, gap {lab.gap(h, f):.2f}, health {u.health:.0f}, energy {lab.unit(h).energy:.0f}")
            if u.health > idle + .5 and first is None: first = t, u.health
            if first and (last is None or u.health > last[1] + .01): last = t, u.health, lab.unit(h).energy
            if u.health >= full: break
        o = lab.g.observation.player_common
        if first and last and last[0] > first[0]: print(f"   {(last[1] - first[1]) / (last[0] - first[0]) * 16:.2f} health in 16 frames, began +{first[0]}, ended +{last[0]}, energy {e:.0f} -> {last[2]:.0f} for {last[1] - idle:.0f} health, resources {money} -> {(o.minerals, o.vespene)}", flush=True)


def repair(lab):
    lab.debug(debug_pb2.DebugCommand(game_state=debug_pb2.all_resources)); lab.step(4)
    treat(lab, U.SCV, A.EFFECT_REPAIR_SCV, [(U.SIEGETANK, 2.5, .3, "stay"), (U.HELLION, 7, .3, "stay"), (U.SCV, 2, .3, "stay"), (U.MARINE, 2, .3, "stay"), (U.THOR, 3, .3, "then move"), (U.MEDIVAC, 2, .5, "stay")], False)


def heal(lab):
    treat(lab, U.MEDIVAC, A.MEDIVACHEAL_HEAL, [(U.MARINE, 2, .3, "stay"), (U.MARAUDER, 3, .2, "stay"), (U.MARAUDER, 9, .2, "stay"), (U.MARINE, 2, 1, "not hurt"), (U.MARINE, 9, 1, "not hurt, far"), (U.HELLION, 2, .3, "stay"), (U.MARAUDER, 3, .2, "then move")], True)
    for how in ("nothing", "hold", "move", "attack-move"):  # with auto-cast on
        h, f = lab.scene((U.MEDIVAC, 1, 0, 0), (U.MARAUDER, 1, 3, 0)); lab.order(h, STOP); lab.set(f, LIFE, 30)
        told = {"nothing": lambda: None, "hold": lambda: lab.order(h, HOLD), "move": lambda: lab.order(h, MOVE, x=6), "attack-move": lambda: lab.order(h, ATTACK, x=6)}[how]()
        lab.step(60); print(f"== by itself, {how} {told}: Marauder 30 -> {lab.unit(f).health:.0f} in 60 frames", lab.short(h), flush=True)


def boost(lab):
    m, = lab.scene((U.MEDIVAC, 1, -10, 0)); lab.order(m, MOVE, x=30); lab.step(24); last, f0, ended = None, lab.g.frame, None
    def pace(): a = lab.unit(m).pos; x, y = a.x, a.y; lab.step(4); b = lab.unit(m).pos; return math.hypot(b.x - x, b.y - y) * 4
    print("== boost: speed before", round(pace(), 2), "order", lab.order(m, A.EFFECT_MEDIVACIGNITEAFTERBURNERS)); used = lab.g.frame
    for t in range(120):
        lab.order(m, MOVE, x=(12 if t // 8 % 2 else -12)) if t % 8 == 0 else None
        p = pace(); now = lab.short(m)[2], A.EFFECT_MEDIVACIGNITEAFTERBURNERS.value in lab.offered(m)
        if now != last: print(f"   +{lab.g.frame - used}: buffs {now[0]}, offered {now[1]}, speed {p:.2f}", flush=True); last = now
        elif t < 12: print(f"   +{lab.g.frame - used}: speed {p:.2f}")
        if now[1] and t > 5: break


def cargo(lab):
    load, drop = A.LOAD_MEDIVAC, A.UNLOADALLAT_MEDIVAC
    inside = lambda m: [(U(p.unit_type).name, round(p.health)) for p in lab.unit(m).passengers]
    for how, x in (("stands", 1), ("stands", 6), ("shoots", 2), ("walks away", 3)):
        m, u, foe = lab.scene((U.MEDIVAC, 1, 0, 0), (U.MARAUDER, 1, x, 0), (U.ULTRALISK, 2, x + 7.5, 0)); lab.set(u, LIFE, 60)
        if how == "shoots": lab.order(u, ATTACK, target=foe); lab.step(20)
        if how == "walks away": lab.order(u, MOVE, x=x + 5)
        print(f"== pick up a Marauder that {how}, gap {lab.gap(m, u):.1f}: order {lab.order(m, load, target=u)}", flush=True)
        for t in range(1, 200):
            if how == "shoots" and lab.unit(u): cooldown = lab.unit(u).weapon_cooldown; lab.order(u, ATTACK, target=foe) if t % 4 == 0 else None
            before = lab.unit(u); g = lab.gap(m, u) if before else None; lab.step(); lab.fill(foe)
            if lab.unit(u) is None: print(f"   inside after {t} frames, gap before {g:.2f}, cooldown before {before.weapon_cooldown:.1f}, passengers {inside(m)}, cargo {lab.unit(m).cargo_space_taken}/{lab.unit(m).cargo_space_max}, died {u in lab.g.dead}, offered {drop.value in lab.offered(m)}"); break
        else: print("   never got in"); continue
        o = lab.unit(m).pos; print("   drop:", lab.order(m, drop, x=o.x - lab.x, y=o.y - lab.y))
        for t in range(1, 120):
            lab.step(); d = lab.unit(u)
            if d: print(f"   out after {t} frames, health {d.health:.0f}, cooldown {d.weapon_cooldown:.1f}, load offered {load.value in lab.offered(m)}, same tag"); break
        else: print("   not out:", lab.short(m), inside(m))
        lab.order(u, ATTACK, target=foe); t0 = lab.g.frame
        for _ in range(40):
            lab.step()
            if lab.unit(u) and lab.unit(u).weapon_cooldown > 1: print(f"   shot {lab.g.frame - t0} frames after the drop, gap to the target {lab.gap(u, foe):.1f}"); break
    print("== weapon right after a shot: how much of the cooldown is left when dropped", flush=True)
    m, u, foe = lab.scene((U.MEDIVAC, 1, 0, 0), (U.MARAUDER, 1, 1, 0), (U.ULTRALISK, 2, 8, 0)); lab.order(u, ATTACK, target=foe)
    for _ in range(80):
        lab.step(); lab.fill(foe, u)
        if lab.unit(u).weapon_cooldown > 5: break
    shot = lab.g.frame; print("   cooldown", round(lab.unit(u).weapon_cooldown, 1)); lab.order(m, load, target=u); out = None
    for _ in range(100):
        lab.step(); d = lab.unit(u)
        if d is None and out is None: out = lab.g.frame; p = lab.unit(m).pos; lab.order(m, drop, x=p.x - lab.x, y=p.y - lab.y); print(f"   in {out - shot} frames after the shot")
        elif d is not None and out: print(f"   out {lab.g.frame - shot} frames after the shot, cooldown {d.weapon_cooldown:.1f}"); break
    print("== several, and by a spot far away", flush=True)
    m, *us = lab.scene((U.MEDIVAC, 1, 0, 0), *[(U.MARINE, 1, 1 + i, 1) for i in range(4)])
    for u in us:
        lab.order(m, load, target=u)
        for t in range(100):
            lab.step()
            if lab.unit(u) is None: break
        print(f"   Marine in after {t + 1}", end="")
    print("\n  ", inside(m)); lab.order(m, drop, x=5); began = lab.g.frame; seen = []
    for _ in range(300):
        lab.step(); seen += [(lab.g.frame - began, round(math.hypot(lab.unit(m).pos.x - lab.x - 5, lab.unit(m).pos.y - lab.y), 1)) for u in us if lab.unit(u) and sum(1 for w in us if lab.unit(w)) > len(seen)][:1]
        if len(seen) == 4: break
    print("   out after (frames, how far the Medivac was from the spot)", seen)
    for how in ("shot down", "removed by a debug command"):
        m, u, w, foe = lab.scene((U.MEDIVAC, 1, 0, 0), (U.MARINE, 1, 1, 0), (U.MARAUDER, 1, 2, 0), (U.VIKINGFIGHTER, 2, 7, 5)); tags = {m: "Medivac", u: "Marine", w: "Marauder"}
        for x in (u, w):
            lab.order(m, load, target=x)
            for _ in range(90):
                lab.step(); lab.fill(m)
                if lab.unit(x) is None: break
        print(f"== the Medivac is {how} with {inside(m)} inside", flush=True); told, gone = [], None
        if how == "shot down": lab.set(m, LIFE, 5); print("  ", lab.order(foe, ATTACK, target=m))
        else: lab.g.run(lab.g.client.debug_kill_unit([m]))
        for t in range(1, 160):
            lab.step(); told += [(t, tags[d]) for d in lab.g.dead if d in tags]
            if gone is None and lab.unit(m) is None: gone = t
        print(f"   Medivac gone after {gone}; the game told of the deaths of {told}; still listed {[tags[x] for x in tags if lab.unit(x)]}", flush=True)


def armory(lab):
    """What a Hellion and a Hellbat may do in a fight as we stage it, with an Armory far away, and when it is gone."""
    start = lab.g.start_raw.start_locations[0]; corner = Point2((start.x, start.y))
    def show(when): print(f"  {when}:", {lab.short(t)[0]: sorted(lab.names[a] for a in lab.offered(t) if "Morph" in lab.names[a]) for t in tags}, flush=True)
    print("  from the enemy's start to each place:", sorted((round(min(math.dist((start.x, start.y), e) for e in p.ends)), p.name) for p in lab.g.places(24))[:8], flush=True)
    tags = lab.scene((U.HELLION, 1, 0, 0), (U.HELLIONTANK, 1, 3, 0)); show("nothing else")
    lab.g.run(lab.g.client.debug_create_unit([(U.ARMORY, 1, corner, 1)])); lab.step(4); show("with an Armory")
    a = [u for u in lab.g.units if u.unit_type == U.ARMORY.value]; print("  ", [(u.pos.x, u.pos.y, u.build_progress, u.alliance) for u in a])
    for t, order in zip(tags, (A.MORPH_HELLBAT, A.MORPH_HELLION)): print("   order", lab.order(t, order))
    lab.step(40); show("after the change"); lab.g.run(lab.g.client.debug_kill_unit([u.tag for u in a])); lab.step(8); show("Armory gone")


def hellion(lab):
    """How long the change lasts, and if an order during it ends it early: when the unit first walks and first shoots."""
    start = lab.g.start_raw.start_locations[0]
    for kind, order, x in ((U.HELLION, A.MORPH_HELLBAT, 1.8), (U.HELLIONTANK, A.MORPH_HELLION, 4)):
        for told, when in (("nothing", 0), ("attack", 2), ("attack", 20), ("attack", 40), ("move", 2), ("move", 20), ("move", 40)):
            tag, foe = lab.scene((kind, 1, 0, 0), (U.ULTRALISK, 2, x + 1.5, 0))
            lab.g.run(lab.g.client.debug_create_unit([(U.ARMORY, 1, Point2((start.x, start.y)), 1)])); lab.step(4)
            y = lab.unit(tag).pos.y; at = lab.unit(tag).pos.x; answer, ended, walked, shot = lab.order(tag, order), None, None, None; lab.fill(tag, foe)
            for f in range(1, 130):
                lab.step(); u = lab.unit(tag); lost = lab.fill(tag, foe)[1]
                if ended is None and not any(o.ability_id == order.value for o in u.orders): ended = f
                if walked is None and math.hypot(u.pos.x - at, u.pos.y - y) > 0.1: walked = f
                if shot is None and lost and sum(lost) > 5: shot = f
                if f == when: lab.order(tag, ATTACK, target=foe) if told == "attack" else lab.order(tag, MOVE, x=-6)
            print(f"  {order.name} {answer}, told {told} at {when}: order gone after {ended}, walked after {walked}, hit after {shot}", flush=True)


def durations(lab):
    """How long each change of form lasts as we stage fights: nothing unlocked, only an Armory. Then with the tech tree unlocked."""
    start = lab.g.start_raw.start_locations[0]
    pairs = [(U.SIEGETANK, A.SIEGEMODE_SIEGEMODE, A.UNSIEGE_UNSIEGE), (U.WIDOWMINE, A.BURROWDOWN_WIDOWMINE, A.BURROWUP_WIDOWMINE), (U.HELLION, A.MORPH_HELLBAT, A.MORPH_HELLION),
             (U.THOR, A.MORPH_THORHIGHIMPACTMODE, A.MORPH_THOREXPLOSIVEMODE), (U.VIKINGASSAULT, A.MORPH_VIKINGFIGHTERMODE, A.MORPH_VIKINGASSAULTMODE)]
    for unlocked in (False, True):
        if unlocked: lab.debug(debug_pb2.DebugCommand(game_state=debug_pb2.tech_tree)); lab.step(4)
        print("  upgrades that the game lists:", list(lab.g.observation.raw_data.player.upgrade_ids), "unlocked", unlocked)
        for kind, *orders in pairs:
            for _ in range(2):
                tag, = lab.scene((kind, 1, 0, 0)); lab.g.run(lab.g.client.debug_create_unit([(U.ARMORY, 1, Point2((start.x, start.y)), 1)])); lab.step(4)
                for order in orders:
                    answer, last = lab.order(tag, order), None
                    for f in range(1, 130):
                        lab.step()
                        if any(o.ability_id == order.value for o in lab.unit(tag).orders): last = f
                    print(f"  {order.name} {answer}: order there until {last}", flush=True)


def keeps(lab):
    """What keeps a Cyclone's lock and what breaks it. Orders go out every 4 frames, as our policies decide."""
    LOCK = A.LOCKON_LOCKON; buff = BuffId.LOCKON.value
    def around(c, n): return lab.order(c, MOVE, x=0, y=3 if n // 5 % 2 else -3)
    # name, target, how far to the right it stands, what to do at every 4th frame once it is locked: n is 0, 1, 2 ...
    cases = [
        ("nothing", U.ULTRALISK, 8, lambda c, t, o, n: None),
        ("stop once", U.ULTRALISK, 8, lambda c, t, o, n: n == 5 and lab.order(c, STOP)),
        ("stop every time", U.ULTRALISK, 8, lambda c, t, o, n: lab.order(c, STOP)),
        ("hold once", U.ULTRALISK, 8, lambda c, t, o, n: n == 5 and lab.order(c, HOLD)),
        ("move to and fro, ordered every time", U.ULTRALISK, 8, lambda c, t, o, n: around(c, n)),
        ("attack the target every time", U.ULTRALISK, 8, lambda c, t, o, n: lab.order(c, ATTACK, target=t)),
        ("attack-move every time", U.ULTRALISK, 8, lambda c, t, o, n: lab.order(c, ATTACK, x=8)),
        ("attack another once", U.ULTRALISK, 8, lambda c, t, o, n: n == 5 and lab.order(c, ATTACK, target=o)),
        ("attack another every time", U.ULTRALISK, 8, lambda c, t, o, n: lab.order(c, ATTACK, target=o)),
        ("Lock On at the same every time", U.ULTRALISK, 8, lambda c, t, o, n: lab.order(c, LOCK, target=t)),
        ("Lock On at another", U.ULTRALISK, 8, lambda c, t, o, n: n == 5 and lab.order(c, LOCK, target=o)),
        ("walk away", U.ULTRALISK, 8, lambda c, t, o, n: n == 0 and lab.order(c, MOVE, x=-40)),
        ("the target walks away", U.ULTRALISK, 8, lambda c, t, o, n: n == 0 and lab.order(t, MOVE, x=40)),
        ("the target burrows", U.WIDOWMINE, 8, lambda c, t, o, n: n == 0 and lab.order(t, A.BURROWDOWN_WIDOWMINE)),
        ("the target dies", U.ULTRALISK, 8, lambda c, t, o, n: n == 10 and lab.g.run(lab.g.client.debug_kill_unit([t]))),
    ]
    for name, kind, x, act in cases:
        for _ in range(2):
            # Out of range at first, as it would lock on by itself while the others appear. It locks from about x = 0
            c, t, o = lab.scene((U.CYCLONE, 1, -8, 0), (kind, 2, x, 0), (U.IMMORTAL, 2, 5, 6)); answers = Counter(); lab.fill(c, t, o)
            first = lab.order(c, LOCK, target=t); start = end = again = None; got = other = 0.0; end_gap = None; relocked = []
            for f in range(520):
                lab.step(); lost = lab.fill(c, t, o); us, target = lab.unit(c), lab.unit(t)
                locked = target is not None and buff in target.buff_ids
                if locked and start is None: start, n = f, 0
                if start is None: continue
                if end is None:
                    got += sum(lost[1] or (0,)); other += sum(lost[2] or (0,)); end_gap = lab.gap(c, t) if target else end_gap
                    if not locked and f > start: end = f
                    elif (f - start) % 4 == 0:
                        answer = act(c, t, o, n); n += 1
                        if isinstance(answer, list): answers[answer[0]] += 1
                else:
                    if any(buff in u.buff_ids for u in lab.g.units if u.alliance == 4): relocked.append(f - end)
                    if again is None and LOCK.value in lab.offered(c): again = f - end
            lasted = None if end is None or start is None else end - start
            print(f"  {name:38} order {first}, locked after {start}, lasted {lasted}, last gap {end_gap and round(end_gap, 1)}, damage to it {got:.0f}, to the other {other:.0f}, answers {dict(answers)}, "
                  f"offered again after {again}, a lock again after {relocked[:1]}", flush=True)


def locking(lab):
    """Before the lock: does ordering it again and again disturb it, and how far may the target be? And two Cyclones on one target."""
    LOCK = A.LOCKON_LOCKON; buff = BuffId.LOCKON.value
    for x in (6, 8, 9, 10, 12, 16):
        for every in (0, 4):
            c, t = lab.scene((U.CYCLONE, 1, 0, 0), (U.ULTRALISK, 2, x, 0)); gap = lab.gap(c, t); first = lab.order(c, LOCK, target=t); done = None
            for f in range(1, 200):
                lab.step()
                if buff in lab.unit(t).buff_ids: done = f; break
                if every and f % every == 0: lab.order(c, LOCK, target=t)
            print(f"  gap {gap:.1f}, ordered {'every 4 frames' if every else 'once'}: {first}, locked after {done} at gap {lab.gap(c, t):.1f}", flush=True)
    a, b, t = lab.scene((U.CYCLONE, 1, -6, 0), (U.CYCLONE, 1, -8, 3), (U.ULTRALISK, 2, 8, 0)); print("  two at one:", lab.order(a, LOCK, target=t), end=" "); lab.step(50)
    print("second offered", LOCK.value in lab.offered(b), lab.order(b, LOCK, target=t)); lab.step(50)
    lab.fill(t); total = 0
    for f in range(1, 101): lab.step(); total += sum(lab.fill(t)[0])
    print("  buffs", list(lab.unit(t).buff_ids).count(buff), "damage in 100 frames", total, "offered now", LOCK.value in lab.offered(a), LOCK.value in lab.offered(b), lab.short(a)[1], lab.short(b)[1], flush=True)


if __name__ == "__main__":
    lab = Lab()
    for part in sys.argv[1:]:
        print(f"######## {part}", flush=True); globals()[part](lab)
    lab.g.close()
