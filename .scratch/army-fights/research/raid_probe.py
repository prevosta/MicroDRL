"""What does the game do in a raid, before we build one? The three open questions of ../raids.md, and how many bases have a cliff.
In the microdrl image, with the repository on /app and the maps on /maps:

    python -B FILE OUT.jsonl [mine] [shoot] [run] [cliffs]

mine: do workers mine by themselves, or after one order, and where the minerals go. shoot: do static defenders shoot when they are
created. run: how many workers live when Hellions or Reapers come, if they run or go on mining. cliffs: from how many spots around
each base a Reaper gets to the mineral line by a jump, asked of the game's own path finder."""
import sys; sys.path[:0] = ["/app"]
import json
import math
from pathlib import Path

import numpy as np
from s2clientprotocol import common_pb2, query_pb2, raw_pb2
from sc2.ids.ability_id import AbilityId as A
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

import battle
from army_test import MAPS

SECOND = 22.4  # game frames, at the speed of ladder games
WORKERS = {"Terran": (U.SCV, A.HARVEST_GATHER_SCV), "Protoss": (U.PROBE, A.HARVEST_GATHER_PROBE), "Zerg": (U.DRONE, A.HARVEST_GATHER_DRONE)}


class Probe:
    def __init__(self, out):
        self.game, self.out = battle.Game(), open(out, "a", buffering=1)

    def say(self, **line):
        print(json.dumps(line), flush=True); self.out.write(json.dumps(line) + "\n")

    def map(self, name):
        self.name = name
        self.game.start(Path(f"/maps/{name}.SC2Map"))
        self.bases = [p for p in self.game.places(4) if p.kind == "base"]

    def step(self, frames):
        self.game.run(self.game._advance(frames)); self.game.run(self.game._observe())

    def clear(self):
        while old := [u.tag for u in self.game.units if u.alliance in (1, 4)]:
            self.game.run(self.game.client.debug_kill_unit(old)); self.step(30)

    def make(self, kind, spots, player):
        """Creates them and returns them as they stand."""
        known = {u.tag for u in self.game.units}
        self.game.run(self.game.client.debug_create_unit([(kind, 1, Point2(s), player) for s in spots]))
        self.step(4)
        return [u for u in self.game.units if u.tag not in known and u.unit_type == kind.value]

    def order(self, units, ability, target=None):
        orders = []
        for u in units:
            o = raw_pb2.ActionRawUnitCommand(unit_tags=[u.tag], ability_id=ability.value)
            if isinstance(target, int): o.target_unit_tag = target
            elif target is not None: o.target_world_space_pos.x, o.target_world_space_pos.y = map(float, target)
            orders.append(o)
        if orders:
            from s2clientprotocol import sc2api_pb2
            answer = self.game.run(self.game.client._execute(action=sc2api_pb2.RequestAction(
                actions=[sc2api_pb2.Action(action_raw=raw_pb2.ActionRaw(unit_command=o)) for o in orders])))
            return [int(r) for r in answer.action.result]

    def now(self, units):
        by = {u.tag: u for u in self.game.units}
        return [by[u.tag] for u in units if u.tag in by]

    def base(self, place):
        """The town hall's spot, its mineral fields, and the middle of the mineral line."""
        hall = np.array(place.buildings[0][1])
        fields = [u for u in self.game.units if "MineralField" in self.game.types.name[u.unit_type] and math.dist((u.pos.x, u.pos.y), hall) < 11]
        middle = np.mean([(u.pos.x, u.pos.y) for u in fields], axis=0)
        return hall, fields, hall + (middle - hall) * 0.6

    def buildings(self, place, race, player=2):
        self.game.run(self.game._build(place, player, race))


def around(middle, count, size):
    turn = np.arange(count) * 2.4
    return [(middle[0] + size * math.sqrt((k + .5) / count) * math.cos(t), middle[1] + size * math.sqrt((k + .5) / count) * math.sin(t)) for k, t in enumerate(turn)]


def mine(p):
    for race, (worker, gather) in WORKERS.items():
        for player in (2, 1):
            for ordered in (False, True):
                p.clear(); place = p.bases[0]; hall, fields, line = p.base(place)
                p.buildings(place, race, player)
                before = {f.tag: f.mineral_contents for f in p.now(fields)}; bank = p.game.observation.player_common.minerals
                units = p.make(worker, around(line, 16, 2.0), player); start = {u.tag: (u.pos.x, u.pos.y) for u in units}
                result = None
                if ordered:
                    result = [p.order([u], gather, fields[k % len(fields)].tag)[0] for k, u in enumerate(units)]
                moved = {t: 0.0 for t in start}
                for _ in range(int(30 * SECOND / 16)):
                    p.step(16)
                    for u in p.now(units): moved[u.tag] = max(moved[u.tag], math.dist(start[u.tag], (u.pos.x, u.pos.y)))
                after = {f.tag: f.mineral_contents for f in p.now(fields)}
                p.say(what="mine", map=p.name, race=race, player=player, ordered=ordered, workers=len(units), results=sorted(set(result or [])),
                      moved=sum(m > 1 for m in moved.values()), fields=len(fields), taken=sum(before[t] - after.get(t, 0) for t in before),
                      earned=p.game.observation.player_common.minerals - bank, orders=sorted({A(u.orders[0].ability_id).name for u in p.now(units) if u.orders}))


def shoot(p):
    """A Marauder and a Reaper of ours, held at 4.5 from the defender, for 10 seconds each."""
    place = p.bases[0]; hall, fields, line = p.base(place); away = (hall - line) / np.linalg.norm(hall - line)
    cases = [("Spine Crawler, no creep", U.SPINECRAWLER, None), ("Spine Crawler, after 0 s of creep", U.SPINECRAWLER, 0), ("Spine Crawler, after 40 s of creep", U.SPINECRAWLER, 40),
             ("Photon Cannon alone", U.PHOTONCANNON, None), ("Photon Cannon and Pylon", U.PHOTONCANNON, "Pylon"),
             ("Bunker empty", U.BUNKER, None), ("Bunker, 4 Marines told to go in", U.BUNKER, "Marines"), ("Queen", U.QUEEN, None), ("Marine", U.MARINE, None)]
    for title, kind, extra in cases:
        for raider in (U.REAPER, U.MARAUDER):
            p.clear()
            spot = np.floor(line + away * -0.5) + (0.5 if kind == U.BUNKER else 0.0)
            if isinstance(extra, int):
                p.make(U.HATCHERY, [tuple(hall)], 2); p.step(max(1, int(extra * SECOND)))
            if extra == "Pylon": p.make(U.PYLON, [tuple(spot + away * 3)], 2)
            made = p.make(kind, [tuple(spot)], 2)
            inside = None
            if extra == "Marines":
                marines = p.make(U.MARINE, around(spot + away * 3, 4, 1.0), 2)
                results = [p.order([m], A.SMART, made[0].tag)[0] for m in marines] if made else None
                p.step(66); inside = 4 - len(p.now(marines))
            seen = p.now(made)
            target = p.make(raider, [tuple(spot + away * 5.5)], 1)
            if not made or not target:
                p.say(what="shoot", case=title, raider=raider.name, problem=f"made {len(made)}, raiders {len(target)}"); continue
            p.order(target, A.HOLDPOSITION_HOLD); first, life = None, target[0].health
            for k in range(int(10 * SECOND / 4)):
                p.step(4); now = p.now(target)
                health = now[0].health if now else 0
                if health < life and first is None: first = 4 * (k + 1)
                if not now: break
            now = p.now(made)
            p.say(what="shoot", case=title, raider=raider.name, made=len(made), at=[made[0].pos.x, made[0].pos.y], wanted=spot.tolist(), powered=made[0].is_powered, inside=inside,
                  results=results if extra == "Marines" else None, cargo=now[0].cargo_space_taken if now else None, first_hit=first, seconds=4 * (k + 1) / SECOND, health=[life, health])


def run(p):
    """The raiders start 15 from the mineral line, on the free side of the town hall, and attack-move to it. The workers mine, and run to the far side of the hall, or not."""
    for place in p.bases[:3]:
        hall, fields, line = p.base(place); away = (hall - line) / np.linalg.norm(hall - line); side = np.array([-away[1], away[0]])
        room = p.game.ground.room
        starts = [line + 15 * (math.cos(a) * side + math.sin(a) * away) for a in np.linspace(0, math.pi, 13)]
        starts = [s for s in starts if 0 <= s[0] < room.shape[1] and 0 <= s[1] < room.shape[0] and room[int(s[1]), int(s[0])] >= 3]
        for start in starts[:: max(1, len(starts) - 1)][:2]:
            for raider, count in ((U.HELLION, 6), (U.REAPER, 4), (U.MARINE, 8)):
                for runs in (True, False):
                    p.clear(); p.buildings(place, "Terran")
                    workers = p.make(U.SCV, around(line, 16, 2.0), 2)
                    for k, w in enumerate(workers): p.order([w], A.HARVEST_GATHER_SCV, fields[k % len(fields)].tag)
                    raiders = p.make(raider, around(start, count, 1.5), 1); p.step(45)
                    alive, arrived, gone = [], None, False
                    for k in range(int(30 * SECOND / 8)):
                        ours, theirs = p.now(raiders), p.now(workers)
                        if not theirs: break
                        gaps = battle._gaps(ours, theirs)
                        if arrived is None and gaps.min() < 8: arrived = k
                        if k % 2 == 0: 
                            for i, u in enumerate(ours): p.order([u], A.ATTACK_ATTACK, (lambda t: (t.pos.x, t.pos.y))(theirs[gaps[i].argmin()]))
                        if runs and arrived is not None and k % 2 == 0: p.order(theirs, A.MOVE_MOVE, hall + away * 6)
                        p.step(8)
                        if arrived is not None and (k - arrived) % 7 == 0: alive.append(len(p.now(workers)))
                    p.say(what="run", map=p.name, place=place.name, start=[round(float(v), 1) for v in start], raider=raider.name, count=count, runs=runs, workers=len(workers), alive_each_2_5_s=alive, left=len(p.now(workers)), raiders_left=len(p.now(raiders)))


def cliffs(p):
    """Ways from the mineral line to spots 15 to 40 away. A jump goes down as well as up, so the way back is the same."""
    room = p.game.ground.room
    for hall in p.game.ground.halls(p.game.resources):
        p.clear(); near = [r for r in p.game.resources if r[0] == "mineral" and math.dist(r[1:], hall) < 11]
        if not near: continue
        line = np.array(hall) + (np.mean([r[1:] for r in near], axis=0) - hall) * 0.6
        walker, jumper = (p.make(kind, [tuple(line)], 1) for kind in (U.MARINE, U.REAPER))
        if not walker or not jumper: p.say(what="cliffs", map=p.name, hall=hall, problem="not made"); continue
        spots = [(d, a, line + d * np.array([math.cos(a), math.sin(a)])) for d in (15, 20, 25, 30, 35, 40) for a in np.arange(24) * math.pi / 12]
        spots = [(d, a, s) for d, a, s in spots if 0 <= s[0] < room.shape[1] and 0 <= s[1] < room.shape[0] and room[int(s[1]), int(s[0])] >= 3]
        ways = []
        for unit in (walker[0], jumper[0]):
            query = query_pb2.RequestQuery(pathing=[query_pb2.RequestQueryPathing(unit_tag=unit.tag, end_pos=common_pb2.Point2D(x=float(s[0]), y=float(s[1]))) for _, _, s in spots])
            ways.append([round(a.distance, 1) for a in p.game.run(p.game.client._execute(query=query)).query.pathing])
        p.say(what="cliffs", map=p.name, hall=hall, line=line.round(1).tolist(), spots=[[d, round(math.degrees(a)), *s.round(1).tolist(), w, j] for (d, a, s), w, j in zip(spots, *ways)])


if __name__ == "__main__":
    out, *parts = sys.argv[1:]
    p = Probe(out)
    try:
        for part in parts or ("mine", "shoot", "run", "cliffs"):
            for name in MAPS if part == "cliffs" else ["PylonAIE_v4"]:
                p.map(name)
                {"mine": mine, "shoot": shoot, "run": run, "cliffs": cliffs}[part](p)
    finally:
        p.game.close()
