"""How often the mixes of step D, and others, are in real fights. And which upgrades Marines and Marauders have by then.

    python pro_fights_planned.py pro-fights.jsonl     what pro_fights.py wrote
"""
import statistics
import sys

from pro_fights_table import BIG, PRICE, SUPPORT, WORKERS, load

BIO = ("Marine", "Marauder")
MIXES = {  # each part, of one kind or several, has a tenth of the value or more
    "Marine + Tank": ("Marine", "SiegeTank"), "Marine + Marauder": BIO, "Marine + Marauder + Tank": (*BIO, "SiegeTank"),
    "Bio + Widow Mine": (BIO, "WidowMine"), "Bio + Liberator": (BIO, "Liberator"), "Bio + Ghost": (BIO, "Ghost"),
    "Marine + Viking": ("Marine", "Viking"), "Hellion + Cyclone": ("Hellion", "Cyclone"), "Hellion + Reaper": ("Hellion", "Reaper"),
    "Battlecruiser": ("Battlecruiser",), "Hellbat + Thor": ("Hellbat", "Thor")}
UPGRADES = "Stimpack", "ShieldWall", "PunisherGrenades", "TerranInfantryWeaponsLevel1", "TerranInfantryArmorsLevel1"


def has(army, parts) -> bool:
    whole = sum(PRICE[u] * n for u, n in army.items() if u not in WORKERS | SUPPORT) or 1
    return all(sum(PRICE[u] * army.get(u, 0) for u in ((part,) if isinstance(part, str) else part)) >= whole / 10 for part in parts)


def main():
    rows = [r for r in load(sys.argv[1])[0] if min(r["size"], r["their_size"]) >= BIG]
    for race in ("Zerg", "Protoss", "Terran"):
        part = [r for r in rows if r["race"] == race]
        games = len({r["game"] for r in part})
        print(f"\n{race}: {len(part)} fights, {games} games")
        for name, parts in MIXES.items():
            found = [r for r in part if has(r["ours"]["seen"], parts)]
            if found:
                print(f"  {name:26} {len(found) / len(part):4.0%} of the fights, {len({r['game'] for r in found}) / games:4.0%} of the games, "
                      f"minute {statistics.median(r['minute'] for r in found):.0f}")
        bio = [r for r in part if has(r["ours"]["seen"], (BIO,)) and r["minute"] >= 6]
        seen = [r["ours"]["seen"].get("Medivac", 0) for r in bio]
        most = [n + r["ours"]["unknown"].get("Medivac", 0) for n, r in zip(seen, bio)]
        for name, counts in (("seen", seen), ("seen or nothing known", most)):
            print(f"  Medivacs {name}: in {sum(map(bool, counts)) / len(bio):.0%} of the bio fights from minute 6, middle {statistics.median(counts):.0f}")
        for upgrade in UPGRADES:
            shares = ([upgrade in r["ours"]["upgrades"] for r in bio if low <= r["minute"] < high] for low, high in ((6, 8), (8, 11), (11, 15)))
            print(f"  {upgrade:30}", ", ".join(f"{sum(s) / len(s):.0%}" for s in shares), "in minutes 6-8, 8-11, 11-15")


if __name__ == "__main__":
    main()
