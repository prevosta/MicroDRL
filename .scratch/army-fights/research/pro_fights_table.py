"""Sums up what pro_fights.py found: the usual armies of Terrans in real fights, by enemy race and minute, and how they trade.

    python pro_fights_table.py pro-fights.jsonl [NAMES] [--families]     NAMES, with commas between: only fights of these Terrans

Needs no game and no replay reader. An army is named by its fighters that make up a tenth of its value or more. "seen" is what is
known to have been there, see pro_fights.py. Ranges draw whole games again, as the fights of one game are alike.
"""
import collections
import json
import random
import statistics
import sys

from pro_fights import PRICE, WORKERS

BIG = 500  # value seen on both sides, for a fight between armies and not a raid
SUPPORT = {"Medivac", "Raven", "Observer", "WarpPrism", "Overseer"}  # these hardly deal or take damage, so reports miss them
MINUTES = ((0, 4), (4, 6), (6, 8), (8, 11), (11, 15), (15, 99))


FAMILY = {"Marauder": "Marauder", "Marine": "Marine", "Hellbat": "Hellion", "Zergling": "Ling-Bane", "Baneling": "Ling-Bane", "Roach":
          "Roach-Ravager", "Ravager": "Roach-Ravager", "Hydralisk": "Hydra-Lurker", "Lurker": "Hydra-Lurker", "Zealot": "Gateway", "Stalker":
          "Gateway", "Adept": "Gateway", "Sentry": "Gateway", "Immortal": "Robo", "Colossus": "Robo", "Disruptor": "Robo", "Archon":
          "Templar", "HighTemplar": "Templar", "DarkTemplar": "Templar"}
AIR = {"Viking", "Liberator", "Banshee", "Battlecruiser", "Phoenix", "VoidRay", "Oracle", "Tempest", "Carrier", "Mothership", "Mutalisk",
       "Corruptor", "BroodLord"}


def value(army, but=WORKERS):
    return sum(PRICE[u] * n for u, n in army.items() if u not in but)


def mix(army) -> tuple:
    whole = value(army, WORKERS | SUPPORT) or 1
    return tuple(sorted((u for u, n in army.items() if u not in WORKERS | SUPPORT and PRICE[u] * n >= whole / 10), key=lambda u: -PRICE[u] * army[u]))


def family(army) -> str:
    """The kinds of fighters with a seventh of the value or more. Kinds that are always built together count as one."""
    worth = collections.Counter()
    for unit, count in army.items():
        if unit not in WORKERS | SUPPORT:
            worth[FAMILY.get(unit, unit)] += PRICE[unit] * count
    whole = sum(worth.values()) or 1
    return " + ".join(sorted(k for k, v in worth.items() if v >= whole / 7))


def typical(rows) -> dict:
    """The real fight that is nearest to the middle counts of all of these."""
    middle = {side: {u: statistics.median(r[side]["seen"].get(u, 0) for r in rows) for u in {u for r in rows for u in r[side]["seen"]}}
              for side in ("ours", "theirs")}
    return min(rows, key=lambda r: sum(PRICE[u] * abs(r[side]["seen"].get(u, 0) - n) for side in middle for u, n in middle[side].items()))


def short(army) -> str:
    return ", ".join(f"{n} {u}" for u, n in sorted(army.items(), key=lambda x: -PRICE[x[0]] * x[1]) if u not in WORKERS)


def families(rows, least=6):
    for race in ("Zerg", "Protoss", "Terran"):
        part = [r for r in rows if r["race"] == race]
        games = len({r["game"] for r in part})
        ground = [r for r in part if not any(u in AIR and PRICE[u] * n >= value(r[s]["seen"]) / 7 for s in ("ours", "theirs") for u, n in r[s]["seen"].items())]
        print(f"\n## {race}: {len(part)} fights, {games} games. Without much air on either side: {len(ground)}")
        for side in ("ours", "theirs"):
            print(f"  {side}, share of games with such an army in a fight:", ", ".join(f"{k} {n / games:.0%}" for k, n in collections.Counter(
                k for k, _ in {(family(r[side]["seen"]), r["game"]) for r in part}).most_common(14)))
        pairs = collections.defaultdict(list)
        for r in part:
            pairs[family(r["ours"]["seen"]), family(r["theirs"]["seen"])].append(r)
        order = sorted(pairs.items(), key=lambda x: -len({r["game"] for r in x[1]}))
        for (ours, theirs), same in order[:16]:
            count = len({r["game"] for r in same})
            if count < least:
                break
            low, high = likely(same, trade)
            minutes = statistics.quantiles([r["minute"] for r in same], n=4)
            real = typical(same)
            print(f"  | {ours} | {theirs} | {len(same)} in {count} | {minutes[0]:.0f}-{minutes[2]:.0f} | {short(real['ours']['seen'])} | {short(real['theirs']['seen'])} | "
                  f"{trade(same):+.0f} ({low:+.0f} to {high:+.0f}) | value {statistics.median(r['size'] for r in same):.0f} / {statistics.median(r['their_size'] for r in same):.0f}")


def main_families(rows):
    big = [r for r in rows if min(r["size"], r["their_size"]) >= BIG]
    same = collections.Counter()
    for r in big:
        for side in ("ours", "theirs"):
            most = collections.Counter(r[side]["seen"]) + collections.Counter(r[side]["unknown"])
            same[side] += family(r[side]["seen"]) == family(most)
    print("The kind of army stays the same if all units of which nothing is known were there too:",
          ", ".join(f"{side} {n / len(big):.0%}" for side, n in same.items()))
    families(big)
    print("\n# only fights with 1,500 or more on both sides")
    families([r for r in big if min(r["size"], r["their_size"]) >= 1500], 5)


def load(path, names=()):
    """One row for each fight and Terran in it. In a fight of two Terrans, both have a row."""
    rows, games, errors, checks = [], 0, collections.Counter(), [0, 0]
    known = set()
    for game in map(json.loads, open(path, encoding="utf-8")):
        if "error" in game:
            errors[game["error"][:60]] += 1
            continue
        if not game["fights"] or game["id"] in known:
            continue
        known.add(game["id"])
        games += 1
        for fight in game["fights"]:
            checks = [a + b for a, b in zip(checks, fight["check"])]
            for me, player in game["players"].items():
                if player["race"] != "Terran" or names and not any(n in player["name"].lower() for n in names):
                    continue
                other, = (p for p in game["players"] if p != me)
                ours, theirs = fight["sides"][me], fight["sides"][other]
                rows.append({"game": game["id"], "who": player["name"], "race": game["players"][other]["race"], "minute": fight["start"] / 60,
                             "ours": ours, "theirs": theirs, "seconds": fight["end"] - fight["start"],
                             "size": value(ours["seen"]), "their_size": value(theirs["seen"]),
                             "all": sum(value(ours[part], ()) for part in ("seen", "joined")), "lost": value(ours["lost"], ()), "killed": value(theirs["lost"], ()),
                             "base": "ours" if ours["halls"] or ours["static"] else "theirs" if theirs["halls"] or theirs["static"] else "open"})
    return rows, games, errors, checks


def trade(rows) -> float:
    """Killed minus lost for each 100 of the Terran units seen there, with those that joined later, over all fights together."""
    return 100 * (sum(r["killed"] for r in rows) - sum(r["lost"] for r in rows)) / sum(r["all"] for r in rows)


def likely(rows, measure) -> tuple[float, float]:
    games = collections.defaultdict(list)
    for r in rows:
        games[r["game"]].append(r)
    games, dice = list(games.values()), random.Random(0)
    drawn = sorted(measure([r for g in dice.choices(games, k=len(games)) for r in g]) for _ in range(300))
    return drawn[7], drawn[-8]


def usual(armies) -> str:
    """The middle count of each unit that is in at least half of the armies, or in a quarter, then with a question mark."""
    parts = []
    for unit in sorted({u for a in armies for u in a} - WORKERS, key=lambda u: -PRICE[u] * sum(a.get(u, 0) for a in armies)):
        counts = [a[unit] for a in armies if a.get(unit)]
        if len(counts) >= len(armies) / 4:
            parts.append(f"{statistics.median_low(counts)} {unit}" + "?" * (len(counts) < len(armies) / 2))
    return ", ".join(parts)


def main():
    rows, games, errors, checks = load(sys.argv[1], [n for n in "".join(a for a in sys.argv[2:] if a != "--families").lower().split(",") if n])
    print(f"{games} games, {len(rows)} fights seen by a Terran, errors {dict(errors)}")
    print(f"Units that died late in a fight and that a report had shown before: {checks[0]} of {checks[1]}")
    big = [r for r in rows if min(r["size"], r["their_size"]) >= BIG]
    if "--families" in sys.argv:
        return main_families(rows)
    print(f"{len(big)} fights with at least {BIG} seen on both sides, of {len({r['game'] for r in big})} games")
    for side in ("ours", "theirs"):
        seen, unknown, away = (sum(value(r[side][part]) for r in big) for part in ("seen", "unknown", "elsewhere"))
        whole = seen + unknown + away
        print(f"  {side}: of the living army seen there {seen / whole:.0%}, unknown {unknown / whole:.0%}, elsewhere {away / whole:.0%}")
    print("  where:", dict(collections.Counter(r["base"] for r in big)))
    for race in ("Zerg", "Protoss", "Terran"):
        part = [r for r in big if r["race"] == race]
        if not part:
            continue
        print(f"\n## against {race}: {len(part)} fights, {len({r['game'] for r in part})} games, trade {trade(part):+.0f} "
              "({:+.0f} to {:+.0f})".format(*likely(part, trade)))
        for low, high in MINUTES:
            now = [r for r in part if low <= r["minute"] < high]
            if len(now) < 10:
                continue
            print(f"\n### minute {low} to {high}: {len(now)} fights, middle value ours {statistics.median(r['size'] for r in now):.0f}, "
                  f"theirs {statistics.median(r['their_size'] for r in now):.0f}, trade {trade(now):+.0f}")
            for side in ("ours", "theirs"):
                for name, count in collections.Counter(mix(r[side]["seen"]) for r in now).most_common(6):
                    same = [r for r in now if mix(r[side]["seen"]) == name]
                    print(f"  {side} {count / len(now):4.0%} {count:4}  {' + '.join(name)}:  {usual([r[side]['seen'] for r in same])}")
            carried = [[r["ours"][part].get("Medivac", 0) for part in ("seen", "unknown")] for r in now]
            print(f"  Medivacs: seen {statistics.mean(c[0] for c in carried):.1f} on average, and {statistics.mean(c[1] for c in carried):.1f} more of which nothing is known")
            ups = collections.Counter(u for r in now for u in set(r["ours"]["upgrades"]))
            print("  our upgrades:", ", ".join(f"{u} {n / len(now):.0%}" for u, n in ups.most_common(18) if n >= len(now) / 5 and "Spray" not in u and "GameHeart" not in u and "Enable" not in u))
            ups = collections.Counter(u for r in now for u in set(r["theirs"]["upgrades"]))
            print("  their upgrades:", ", ".join(f"{u} {n / len(now):.0%}" for u, n in ups.most_common(18) if n >= len(now) / 5 and "Spray" not in u and "GameHeart" not in u and "Enable" not in u))
        print(f"\n### both armies together, against {race}")
        for (ours, theirs), count in collections.Counter((mix(r["ours"]["seen"]), mix(r["theirs"]["seen"])) for r in part).most_common(12):
            same = [r for r in part if (mix(r["ours"]["seen"]), mix(r["theirs"]["seen"])) == (ours, theirs)]
            low, high = likely(same, trade)
            print(f"  {count:4} fights {len({r['game'] for r in same}):3} games, minute {statistics.median(r['minute'] for r in same):4.1f}, trade {trade(same):+4.0f} "
                  f"({low:+.0f} to {high:+.0f}): {usual([r['ours']['seen'] for r in same])}  AGAINST  {usual([r['theirs']['seen'] for r in same])}")


if __name__ == "__main__":
    main()
