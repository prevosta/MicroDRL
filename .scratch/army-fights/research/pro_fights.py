"""The real armies in fights of tournament replays, without the game. Writes one line of JSON for each game.

Replays are files of others, so this only runs in a container without network, with sc2reader 1.9.0 unpacked in LIB:

    docker run --rm --init --network none --memory 2g --cpus 2 -v PACKS:/packs:ro -v LIB:/lib2:ro -v THIS_FOLDER:/code:ro
        -v OUT:/out -e PYTHONPATH=/lib2 microdrl python -B /code/pro_fights.py /out/pro-fights.jsonl /packs/*.zip

A replay without the game tells where a unit is only when it is born, dies or kills, and every 15 s for the units that
dealt or took damage since the last time. So for each fight an army is given in three parts:
    seen       died or killed in the fight, or was reported close to it
    unknown    alive, and no report says where it was in the last 45 s. Medivacs and units that never got to shoot are here
    elsewhere  alive, and reported far away
The army that was there is at least `seen` and at most `seen` and `unknown` together. pro_fights_table.py sums it up.
"""
import collections
import io
import json
import sys
import zipfile
from multiprocessing import Pool

SECOND = 22.4  # frames, at the speed of the ladder. The clock in the game shows these seconds
QUIET, NEAR = 8 * SECOND, 12  # deaths closer than this in time and place are one fight
CLOSE, WALK = 15, 3  # how far from the fight a unit is part of it, and by how much more for each second after it
RECENT = 45 * SECOND
WORKER = 100  # as in our trade
WORKERS = {"SCV", "Probe", "Drone"}
PRICE = {  # minerals + gas, with what a unit was made from
    "Marine": 50, "Marauder": 125, "Reaper": 100, "Ghost": 275, "Hellion": 100, "Hellbat": 100, "WidowMine": 100, "Cyclone": 250,
    "SiegeTank": 275, "Thor": 500, "Viking": 225, "Medivac": 200, "Liberator": 275, "Raven": 300, "Banshee": 250,
    "Battlecruiser": 700, "Zealot": 100, "Stalker": 175, "Sentry": 150, "Adept": 125, "HighTemplar": 200, "DarkTemplar": 250,
    "Archon": 400, "Immortal": 375, "Colossus": 500, "Disruptor": 300, "Observer": 100, "WarpPrism": 250, "Phoenix": 250,
    "VoidRay": 400, "Oracle": 300, "Tempest": 425, "Carrier": 600, "Mothership": 800, "Zergling": 25, "Baneling": 50, "Roach": 100,
    "Ravager": 200, "Hydralisk": 150, "Lurker": 300, "Queen": 150, "Mutalisk": 200, "Corruptor": 250, "BroodLord": 550,
    "Infestor": 250, "SwarmHost": 175, "Viper": 300, "Ultralisk": 500,
    "SCV": WORKER, "Probe": WORKER, "Drone": WORKER}
SAME = {"SiegeTankSieged": "SiegeTank", "VikingFighter": "Viking", "VikingAssault": "Viking", "HellionTank": "Hellbat", "BattleHellion":
        "Hellbat", "ThorAP": "Thor", "LiberatorAG": "Liberator", "WarpPrismPhasing": "WarpPrism", "LurkerMP": "Lurker", "SwarmHostMP":
        "SwarmHost", "ObserverSiegeMode": "Observer", "GhostAlternate": "Ghost", "GhostNova": "Ghost"}
STATIC = {"Bunker", "PlanetaryFortress", "MissileTurret", "PhotonCannon", "ShieldBattery", "SpineCrawler", "SporeCrawler"}
HALLS = {"CommandCenter", "OrbitalCommand", "PlanetaryFortress", "Nexus", "Hatchery", "Lair", "Hive"}


def kind(name: str) -> str:
    name = name.removesuffix("Burrowed")
    return SAME.get(name, name)


class Thing:
    """A unit or building: who owns it, what it was from when on, and where it was seen."""
    def __init__(self, owner, frame, name, place):
        self.owner, self.kinds, self.places = owner, [(frame, kind(name))], [(frame, place)]
        self.born, self.died, self.killer = frame, None, None

    def at(self, frame) -> str:
        return next((name for since, name in reversed(self.kinds) if since <= frame), self.kinds[0][1])


def apart(a, b) -> float:
    return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5


def read(replay):
    """Everything on the map, by id, and when each player finished which upgrade."""
    things, by_index, upgrades = {}, {}, collections.defaultdict(list)
    for e in replay.tracker_events:
        if e.name in ("UnitBornEvent", "UnitInitEvent"):
            if e.control_pid:
                things[e.unit_id] = by_index[e.unit_id_index] = Thing(e.control_pid, e.frame, e.unit_type_name, (e.x, e.y))
                things[e.unit_id].done = e.name == "UnitBornEvent"
        elif e.name == "UnitDoneEvent" and e.unit_id in things:
            things[e.unit_id].done, things[e.unit_id].born = True, e.frame
        elif e.name == "UnitTypeChangeEvent" and e.unit_id in things:
            things[e.unit_id].kinds.append((e.frame, kind(e.unit_type_name)))
        elif e.name == "UnitPositionsEvent":
            for index, place in e.positions:
                if index in by_index:
                    by_index[index].places.append((e.frame, place))
        elif e.name == "UnitDiedEvent" and e.unit_id in things:
            thing = things[e.unit_id]
            thing.died, thing.killer, thing.by = e.frame, e.killing_unit_id, e.killing_player_id
            thing.places.append((e.frame, (e.x, e.y)))
        elif e.name == "UpgradeCompleteEvent":
            upgrades[e.pid].append((e.frame, e.upgrade_type_name))
    return things, upgrades


def fights(things) -> list[list[Thing]]:
    """Deaths of fighters and workers, in groups that are near in time and place."""
    dead = []
    for thing in things.values():
        if thing.died is None or not thing.done:
            continue
        what = thing.at(thing.died)
        # Templars that merge and Drones that become a building are no losses
        if what in PRICE and not (thing.by is None and what in ("HighTemplar", "DarkTemplar", "Drone")):
            dead.append(thing)
    dead.sort(key=lambda t: t.died)
    groups = []
    for thing in dead:
        place = thing.places[-1][1]
        joined = [g for g in groups if any(thing.died - o.died <= QUIET and apart(place, o.places[-1][1]) <= NEAR for o in reversed(g[-60:]))]
        merged = sorted((t for g in joined for t in g), key=lambda t: t.died) + [thing]
        groups = [g for g in groups if g not in joined] + [merged]
    return groups


def describe(group, things, upgrades, players):
    start, end = group[0].died, group[-1].died
    spots = [t.places[-1][1] for t in group]
    middle = tuple(sum(p[i] for p in spots) / len(spots) for i in (0, 1))
    wide = max(apart(middle, p) for p in spots)
    members = {id(t) for t in group}
    killers = {t.killer for t in group if t.killer}
    sides, early = {}, [0, 0]
    for pid in players:
        parts = {part: collections.Counter() for part in ("seen", "unknown", "elsewhere", "joined")}
        lost = collections.Counter()
        halls = static = 0
        for key, thing in things.items():
            if thing.owner != pid or not thing.done or (thing.died is not None and thing.died < start):
                continue
            what = thing.at(start)
            if what in HALLS | STATIC and thing.born <= start and apart(thing.places[0][1], middle) <= wide + 12:
                halls += what in HALLS
                static += what in STATIC
            if thing.at(end) not in PRICE and what not in PRICE:
                continue
            if id(thing) in members:
                lost[thing.at(thing.died)] += 1
            here = id(thing) in members or key in killers
            told = [(f, p) for f, p in thing.places if start - 2 * SECOND <= f <= end + 15 * SECOND]
            here |= any(apart(p, middle) <= wide + CLOSE + WALK * max(f - end, 0) / SECOND for f, p in told)
            if id(thing) in members and thing.died > start + 16 * SECOND and thing.born <= start:
                # Known to be there. Had the reports before its death shown it? Tells how much they miss
                early[1] += 1
                early[0] += any(start <= f < thing.died for f, _ in thing.places)
            if thing.born > start:
                parts["joined"][what] += here
                continue
            if what not in PRICE:
                what = thing.at(end)
            if here:
                parts["seen"][what] += 1
            elif what not in WORKERS:
                last = [p for f, p in thing.places if start - RECENT <= f <= end + 15 * SECOND]
                parts["elsewhere" if last else "unknown"][what] += 1
        sides[pid] = {**{part: dict(+c) for part, c in parts.items()}, "lost": dict(lost), "halls": halls, "static": static,
                      "upgrades": [name for f, name in upgrades[pid] if f <= start]}
    return {"start": round(start / SECOND, 1), "end": round(end / SECOND, 1), "wide": round(wide, 1), "check": early, "sides": sides}


def job(task):
    pack, name, label = task
    try:
        import sc2reader
        replay = sc2reader.load_replay(io.BytesIO(zipfile.ZipFile(pack).read(name)), load_level=3)
        players = {p.pid: {"name": p.name, "race": p.play_race, "won": p.result == "Win"} for p in replay.players}
        game = {"id": name, "label": label, "map": replay.map_name, "build": replay.build, "version": replay.release_string,
                "seconds": round(replay.frames / SECOND), "players": players}
        if len(players) != 2 or "Terran" not in {p["race"] for p in players.values()}:
            return game | {"fights": []}
        things, upgrades = read(replay)
        found = []
        for group in fights(things):
            worth = sum(PRICE[t.at(t.died)] for t in group)
            if worth >= 300:
                found.append(describe(group, things, upgrades, players))
        return game | {"fights": found}
    except Exception as error:
        return {"id": name, "label": label, "error": f"{type(error).__name__}: {error}"[:200]}


def main():
    tasks = []
    for pack in sys.argv[2:]:
        labels = json.loads(zipfile.ZipFile(pack).read("processed_mapping.json"))
        tasks += [(pack, name, label) for name, label in labels.items()]
    if limit := int(__import__("os").environ.get("LIMIT", 0)):
        tasks = tasks[::max(len(tasks) // limit, 1)]
    with Pool(2, maxtasksperchild=50) as pool, open(sys.argv[1], "w", encoding="utf-8") as file:
        for game in pool.imap_unordered(job, tasks):
            file.write(json.dumps(game) + "\n")


if __name__ == "__main__":
    main()
