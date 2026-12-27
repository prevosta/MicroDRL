"""When does Stimpack pay for Marines, and when is it punished? Step 0 of `army/careful`, training-proposals.md, section 17.
Only the kiting rule plays, with and without it, on the same starts. Hidden enemies. In the microdrl image, from /app:

    python -B FILE lots                              the order drawn by lot, no game
    python -B FILE size OUT NUMBER...                how many Marines, on Ley Lines only
    python -B FILE measure OUT NUMBER:MARINES...     288 starts on three other maps

Each fight is one line in OUT."""
import sys; sys.path[:0] = ["/app"]
import json
from pathlib import Path
import numpy as np

# The enemies, his upgrades, and the Marines to try first. A hit that kills a Marine with 35 health in fewer shots than one with 45
# should punish it: these are 0 to 9. 10 to 13 need as many shots for both, or one
FIGHTS = [
    ({"Cyclone": 4}, (), 14), ({"BroodLord": 2}, (), 12), ({"Hydralisk": 7}, (), 14), ({"Stalker": 5}, (), 12),
    ({"Marauder": 7}, (), 12), ({"VikingAssault": 6}, (), 14), ({"HellionTank": 5}, (), 14), ({"Archon": 2}, (), 14),
    ({"Roach": 6}, ("missile attacks 1",), 12), ({"Adept": 7}, (), 14),
    ({"Thor": 1}, (), 13), ({"Ultralisk": 2}, (), 15), ({"Roach": 6}, (), 12), ({"Ravager": 5}, (), 12),
]
FIRST_ROUND = len(FIGHTS)
# Round 2, written after the sizes of round 1 were seen: enemies that need 3 hits with 45 health and 2 with 35, most from far
FIGHTS += [
    ({"Cyclone": 5}, (), 17), ({"Cyclone": 3}, (), 11), ({"Cyclone": 3, "Marine": 5}, (), 15),
    ({"Ravager": 4}, ("missile attacks 1",), 11), ({"Roach": 3, "Ravager": 3}, ("missile attacks 1",), 13),
    ({"Immortal": 2, "Stalker": 2}, (), 14), ({"Ghost": 4, "Marauder": 2}, (), 14), ({"Adept": 10}, (), 19),
    ({"Immortal": 1, "Adept": 4}, (), 13), ({"Roach": 8}, ("missile attacks 1",), 16),
]
LOT_SEED = 20261227
RULES = ("kiting", "kiting-stim")


def name_of(number: int) -> str:
    theirs, upgrades, _ = FIGHTS[number]
    return " + ".join(f"{n} {u}" for u, n in theirs.items()) + (f" [{' & '.join(upgrades)}]" if upgrades else "")


class Player:
    def __init__(self, out: str):
        import battle
        from policy import ModelPolicy
        self.game, self.out, self.AttackMove, self.ModelPolicy = battle.Game(), open(out, "a", buffering=1), battle.AttackMove, ModelPolicy

    def start(self, map_name: str):
        self.map = map_name
        self.game.start(Path(f"/maps/{map_name}.SC2Map"))
        self.enemy = self.AttackMove(self.game.types)
        self.rules = {rule: self.ModelPolicy(self.game, rule, fog=True) for rule in RULES}

    def play(self, number: int, marines: int, each: int, starts: int, seed: int) -> dict:
        """The share that each rule wins."""
        theirs, upgrades, _ = FIGHTS[number]
        won = {rule: [] for rule in RULES}
        for start in range(starts):
            for n, place in enumerate(p for p in self.game.places(each) if p.kind != "base"):
                for side in (1, 2):
                    for rule in RULES:
                        at = seed + 100 * start + n
                        self.game.stage({"Marine": marines}, theirs, place, side, at, "Terran", (("Stimpack",), upgrades))
                        result = self.game.fight(self.rules[rule], self.enemy)
                        won[rule].append(bool(result["won"]))
                        self.out.write(json.dumps({"number": number, "enemy": name_of(number), "marines": marines, "rule": rule, "map": self.map,
                                                   "place": place.name, "side": side, "seed": at, "won": won[rule][-1]}) + "\n")
        return {rule: float(np.mean(w)) for rule, w in won.items()}


def size(player: Player, number: int):
    """Up while neither rule wins 40%, down while both win more than 85%, then the numbers next to it. At most six."""
    count, tried = FIGHTS[number][2], {}
    while count not in tried and count > 3 and len(tried) < 5:
        tried[count] = player.play(number, count, each=4, starts=1, seed=500)
        if max(tried[count].values()) < 0.40:
            count += 1
        elif min(tried[count].values()) > 0.85:
            count -= 1
        else:
            break
    for near in (max(tried, key=lambda c: -abs(max(tried[c].values()) - 0.65)) + step for step in (-1, 1)):
        if near not in tried and len(tried) < 6:
            tried[near] = player.play(number, near, each=4, starts=1, seed=500)
    usable = {c: w for c, w in tried.items() if 0.40 <= max(w.values()) <= 0.85}
    best = max(usable, key=lambda c: abs(usable[c]["kiting-stim"] - usable[c]["kiting"]), default=None)
    print(number, name_of(number), {c: tuple(round(100 * w[r]) for r in RULES) for c, w in sorted(tried.items())}, "best:", best, flush=True)


if __name__ == "__main__":
    what, *rest = sys.argv[1:]
    if what == "lots":
        for number in np.random.default_rng(LOT_SEED).permutation(FIRST_ROUND):
            print(number, name_of(number))
        sys.exit()
    player = Player(rest[0])
    if what == "size":
        player.start("LeyLinesAIE_v3")
        for number in map(int, rest[1:]):
            try:
                size(player, number)
            except RuntimeError as error:
                print(number, name_of(number), "stopped:", str(error)[:200], flush=True)
                player.start("LeyLinesAIE_v3")
    else:
        for map_name in ("PersephoneAIE_v4", "PylonAIE_v4", "TorchesAIE_v4"):
            player.start(map_name)
            for number, marines in (map(int, one.split(":")) for one in rest[1:]):
                print(map_name, name_of(number), marines, player.play(number, marines, each=8, starts=2, seed=60000), flush=True)
    player.game.close()
