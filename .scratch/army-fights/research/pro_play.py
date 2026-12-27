"""What units do in the fights that pro_record.py wrote down: shooting, stepping back, targets, hurt units, Stimpack, spread, Tanks.

    python pro_play.py FOLDER_OR_FILES...  > measures.jsonl     one line for each thing that a unit did, see the functions below

Needs no game. Distances are between edges, as the ranges of weapons are. Times are in seconds of 22.4 frames."""
import collections
import json
import sys
from pathlib import Path

import numpy as np

SECOND, EVERY = 22.4, 4
W, F, U, OWNER, TYPE, X, Y, Z, HP, SH, HPMAX, SHMAX, R, CD, ORDER, ORDERED, OX, OY, ENGAGED, STIM, FLY, CLOAK, ENERGY, FAKE = range(24)
NAMES = {"SiegeTankSieged": "SiegeTank", "HellionTank": "Hellbat", "VikingFighter": "Viking", "VikingAssault": "Viking", "WidowMineBurrowed": "WidowMine",
         "LiberatorAG": "Liberator", "ThorAP": "Thor", "BanelingBurrowed": "Baneling", "ZerglingBurrowed": "Zergling", "RoachBurrowed": "Roach",
         "LurkerMP": "Lurker", "LurkerMPBurrowed": "Lurker", "QueenBurrowed": "Queen", "HydraliskBurrowed": "Hydralisk"}
WORKERS = {"SCV", "Drone", "Probe", "MULE"}
COPIES = {"Broodling", "Larva", "Egg", "Overlord", "Overseer", "OverlordTransport", "Changeling", "Interceptor", "LocustMP", "AutoTurret", "KD8Charge",
          "AdeptPhaseShift", "Observer", "OverseerSiegeMode", "ObserverSiegeMode", "ChangelingMarine", "ChangelingMarineShield"}  # no real targets, or not part of an army
SPLASH = {"Baneling", "Colossus", "HighTemplar", "Disruptor", "SiegeTank", "Archon", "Ravager", "Lurker", "Hellbat", "WidowMine"}
SHOOTERS = {"Marine", "Marauder", "Reaper", "Ghost", "Hellion", "Hellbat", "Cyclone", "SiegeTank", "Thor"}


class Game:
    def __init__(self, path: Path):
        data = np.load(path)
        self.name, self.rows, self.player = path.stem, data["rows"].reshape(-1, 24), int(data["player"])
        self.inside = {(int(w), int(f), int(u)) for w, f, _, u in data["inside"]} if "inside" in data else set()  # in a Medivac or Bunker: no row, but alive
        kinds = {int(k): v for k, v in json.loads(str(data["types"])).items()}
        self.kind = {k: NAMES.get(v["name"], v["name"]) for k, v in kinds.items()}
        self.raw = {k: v["name"] for k, v in kinds.items()}
        self.building = {k for k, v in kinds.items() if v["building"]}
        self.cost = {k: v["minerals"] + v["gas"] for k, v in kinds.items()}
        self.food = {k: v["food"] for k, v in kinds.items()}
        guns = {k: [w for w in v["weapons"] if w["at"] in (1, 3)] for k, v in kinds.items()}  # 1 ground, 2 air, 3 both
        self.range = {k: max((w["range"] for w in g), default=0.0) for k, g in guns.items()}
        self.period = {k: min((w["period"] for w in g), default=0.0) * 16 for k, g in guns.items()}  # the game counts 16 frames a second here
        self.air = {k: max((w["range"] for w in v["weapons"] if w["at"] in (2, 3)), default=0.0) for k, v in kinds.items()}

    def moments(self):
        """For each window: a list of (frame, our rows, enemy rows), as they came."""
        key = self.rows[:, W].astype(np.int64) * 10**7 + self.rows[:, F].astype(np.int64)  # float32 would merge moments
        cuts = np.flatnonzero(np.diff(key)) + 1
        windows = collections.defaultdict(list)
        for part in np.split(self.rows, cuts):
            if len(part):
                part = part[part[:, FAKE] == 0]
                ours = part[:, OWNER] == self.player
                windows[int(part[0, W]) if len(part) else -1].append((int(part[0, F]) if len(part) else 0, part[ours], part[~ours]))
        return windows


def gaps(a, b) -> np.ndarray:
    """Between the edges of every a and b."""
    return np.hypot(a[:, None, X] - b[None, :, X], a[:, None, Y] - b[None, :, Y]) - a[:, None, R] - b[None, :, R]


def measure(game: Game, say):
    for window, moments in game.moments().items():
        tracks = collections.defaultdict(list)  # our units: (moment, row)
        for n, (_, ours, _) in enumerate(moments):
            for row in ours:
                tracks[int(row[U])].append((n, row))
        near = {}
        for n, (frame, ours, theirs) in enumerate(moments):
            real = np.array([game.kind[int(t)] not in COPIES for t in theirs[:, TYPE]], bool) if len(theirs) else np.zeros(0, bool)
            theirs = theirs[real]
            moments[n] = frame, ours, theirs
            near[n] = {}
            if len(ours) and len(theirs):
                between = gaps(ours, theirs)
                for i, row in enumerate(ours):
                    near[n][int(row[U])] = between[i]
        for unit, track in tracks.items():
            kind = game.kind[int(track[0][1][TYPE])]
            if kind in SHOOTERS:
                shots(game, window, moments, near, unit, kind, track, say)
                hurt(game, window, moments, near, unit, kind, track, say)
            if kind in ("Marine", "Marauder"):
                stim(game, window, moments, near, unit, kind, track, say)
        stand(game, window, moments, near, say)


def fought(row) -> float:
    return row[HP] + row[SH]


def shots(game, window, moments, near, unit, kind, track, say):
    """Each shot: at what, out of what, and how the unit moved until it could shoot again."""
    fired = []
    for (n, before), (m, now) in zip(track, track[1:]):
        if m == n + 1 and now[CD] > before[CD] + 1 and now[CD] > 2:
            fired.append(m)
    at = dict(track)
    for index, n in enumerate(fired):
        row, frame = at[n], moments[n][0]
        theirs, between = moments[n - 1][2], near[n - 1].get(unit)  # before the shot: an enemy that it killed is not there afterwards
        if between is None:
            continue
        aimed = row[ENGAGED] or at[n - 1][ENGAGED]
        sieged = game.raw[int(row[TYPE])] == "SiegeTankSieged"
        reach = 13.0 if sieged else game.range[int(row[TYPE])]
        target = next((i for i, e in enumerate(theirs) if aimed and e[U] == aimed), None)
        ground = np.array([not e[FLY] or game.air[int(row[TYPE])] > 0 for e in theirs], bool)
        inside = np.flatnonzero((between <= reach + 0.7) & ground & (theirs[:, CLOAK] != 1))
        record = {"what": "shot", "game": game.name, "window": window, "kind": kind, "sieged": sieged, "stim": bool(row[STIM]), "frame": frame, "unit": unit}
        nearest = int(np.argmin(np.where(ground, between, 99)))
        foe = theirs[nearest]
        record |= {"near": game.kind[int(foe[TYPE])], "near_gap": round(float(between[nearest]), 2), "near_range": game.range[int(foe[TYPE])],
                   "near_building": int(foe[TYPE]) in game.building, "range": reach, "health": round(float(fought(row) / (row[HPMAX] + row[SHMAX])), 2)}
        reaches = np.array([0.0 if int(e[TYPE]) in game.building else game.range[int(e[TYPE])] for e in theirs])
        record["pressed"] = bool(((reaches > 0) & (reaches < reach - 0.5) & (between <= reaches + 2)).any())  # where the kiting rule would step back
        if target is not None and target in inside:
            life = theirs[:, HP] + theirs[:, SH]
            record |= {"target": game.kind[int(theirs[target, TYPE])], "in_range": dict(collections.Counter(game.kind[int(theirs[i, TYPE])] for i in inside)),
                       "weakest": bool(life[target] <= life[inside].min() + 0.5), "nearest": bool(between[target] <= between[inside].min() + 0.3),
                       "dearest": bool(game.cost[int(theirs[target, TYPE])] >= max(game.cost[int(theirs[i, TYPE])] for i in inside)),
                       "chance_weakest": float(np.mean(life[inside] <= life[inside].min() + 0.5)),
                       "chance_nearest": float(np.mean(between[inside] <= between[inside].min() + 0.3)),
                       "chance_dearest": float(np.mean([game.cost[int(theirs[i, TYPE])] >= max(game.cost[int(theirs[j, TYPE])] for j in inside) for i in inside])),
                       "ordered": bool(row[ORDERED] == theirs[target, U] and row[ORDERED])}
        steps, k = [row], n + 1
        while k in at and steps[-1][CD] > 0 and k - 1 not in fired[index + 1:index + 2]:  # the whole reload, whether the unit shoots again soon or not
            steps.append(at[k])
            k += 1
        period = game.period[int(row[TYPE])] / (1.5 if row[STIM] else 1)
        if steps[-1][CD] <= 0 or k - 1 in fired[index + 1:index + 2]:  # not when the unit died or was picked up before
            path = np.array([[s[X], s[Y]] for s in steps])
            pace = np.hypot(*np.diff(path, axis=0).T)
            away = np.hypot(*(path - [foe[X], foe[Y]]).T)
            record |= {"moves": round(float(np.mean(pace > 0.15)), 2), "moved": round(float(pace.sum()), 2),
                       "back": round(float(away[-1] - away[0]), 2),  # from where the nearest enemy stood when it shot
                       "first_move": next((round(k * EVERY / SECOND, 2) for k, p in enumerate(pace) if p > 0.15), None)}
        after = fired[index + 1] if index + 1 < len(fired) else None
        wait = (after - n) * EVERY if after is not None else None
        if wait is not None or n + 2 * period / EVERY < len(moments):
            record["soon"] = wait is not None and wait <= 2 * period + EVERY
        if record.get("soon"):
            record["wait"] = round(wait / period, 2)
            if target is not None:
                was = int(theirs[target, U])
                record |= {"target_lives": any(e[U] == was for e in moments[after - 1][2]), "same_target": bool((at[after][ENGAGED] or at[after - 1][ENGAGED]) == was)}
        say(record)


def hurt(game, window, moments, near, unit, kind, track, say):
    """Each time that a unit falls below a share of its health with an enemy near: does it go, does it live, does it come back?"""
    last = len(moments) - 1
    for share in (0.7, 0.5, 0.35, 0.2):
        for (n, before), (m, now) in zip(track, track[1:]):
            most = now[HPMAX] + now[SHMAX]
            if not (before[HP] + before[SH] >= share * most > now[HP] + now[SH]):
                continue
            between = near[m].get(unit)
            frame, ours, theirs = moments[m]
            if between is None or between.min() > 10 or m + 12 > last:
                break
            place, mates = now[[X, Y]], {}
            foe = theirs[theirs[:, TYPE] > 0][np.argsort(between)[:5]][:, [X, Y]].mean(axis=0)
            ahead = {k: r for k, r in track if m <= k <= m + 11}  # two seconds
            for other in ours:
                if other[U] != unit and other[FLY] == 0 and np.hypot(*(other[[X, Y]] - place)) < 6 and other[HP] + other[SH] > 0.7 * (other[HPMAX] + other[SHMAX]):
                    mates[int(other[U])] = other
            then = {int(r[U]): r for r in moments[m + 11][1]}
            went = lambda a, b: float(np.hypot(*(b[[X, Y]] - foe)) - np.hypot(*(a[[X, Y]] - foe)))
            friends = [went(r, then[u]) for u, r in mates.items() if u in then]
            end = then.get(unit)
            carried = (window, moments[m + 11][0], unit) in game.inside
            alive = lambda k: any(i >= k for i, _ in track) or (window, moments[k][0], unit) in game.inside
            say({"what": "hurt", "game": game.name, "window": window, "kind": kind, "share": share, "gap": round(float(between.min()), 2),
                 "lives_2s": alive(m + 11), "carried": carried, "lives": alive(last), "went": round(went(now, end), 2) if end is not None else None,
                 "mates": len(friends), "mates_went": round(float(np.median(friends)), 2) if friends else None,
                 "shots_2s": sum(1 for a, b in zip(sorted(ahead), sorted(ahead)[1:]) if ahead[b][CD] > ahead[a][CD] + 1), "size": len(ours),
                 "shot_again": any(b[CD] > a[CD] + 1 for (i, a), (j, b) in zip(track, track[1:]) if i > m + 11)})
            break


def stim(game, window, moments, near, unit, kind, track, say):
    for (n, before), (m, now) in zip(track, track[1:]):
        if m == n + 1 and now[STIM] and not before[STIM]:
            between = near[m].get(unit)
            say({"what": "stim", "game": game.name, "window": window, "kind": kind, "frame": moments[m][0], "health": round(float(before[HP] / before[HPMAX]), 2),
                 "gap": round(float(between.min()), 2) if between is not None else None,
                 "near": game.kind[int(moments[m][2][int(between.argmin())][TYPE])] if between is not None else None})


def stand(game, window, moments, near, say):
    """Once a second: how close the infantry stands, and how far Tanks and Medivacs are behind it."""
    for n in range(0, len(moments), round(SECOND / EVERY)):
        frame, ours, theirs = moments[n]
        if not len(theirs) or not len(ours):
            continue
        kinds = np.array([game.kind[int(t)] for t in ours[:, TYPE]])
        bio = ours[np.isin(kinds, ["Marine", "Marauder", "Ghost"])]
        foes = theirs[[int(t) not in game.building and game.kind[int(t)] not in WORKERS for t in theirs[:, TYPE]]]
        if len(bio) < 6 or not len(foes):
            continue
        close = gaps(bio, foes).min(axis=1)
        if close.min() > 12:
            continue
        group = bio[close <= close.min() + 10]
        if len(group) < 6:
            continue
        apart = np.hypot(group[:, None, X] - group[None, :, X], group[:, None, Y] - group[None, :, Y])
        np.fill_diagonal(apart, 99)
        splash = {game.kind[int(t)] for t in foes[gaps(foes, group).min(axis=1) <= 10][:, TYPE]} & SPLASH
        record = {"what": "stand", "game": game.name, "window": window, "frame": frame, "bio": len(group), "gap": round(float(close.min()), 2),
                  "next": round(float(np.median(apart.min(axis=1))), 2), "in_blast": round(float(np.mean((apart <= 2.2).sum(axis=1))), 2),
                  "splash": sorted(splash)}
        front = float(np.median(gaps(group, foes).min(axis=1)))
        for name in ("SiegeTank", "Medivac"):
            some = ours[kinds == name]
            if len(some):
                away = gaps(some, foes).min(axis=1)
                some, away = some[away < 25], away[away < 25]
                if len(some):
                    record[name] = [round(float(a - front), 1) for a in away]
                    if name == "SiegeTank":
                        record["sieged"] = [game.raw[int(t)] == "SiegeTankSieged" for t in some[:, TYPE]]
        say(record)


def main():
    files = [f for a in sys.argv[1:] for f in (sorted(f for f in Path(a).glob("*.npz") if not f.name.endswith(".part.npz")) if Path(a).is_dir() else [Path(a)])]
    for file in files:
        measure(Game(file), lambda record: print(json.dumps(record)))


if __name__ == "__main__":
    main()
