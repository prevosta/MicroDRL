"""Which fights are hard without Stimpack and can be won with it? The kiting rule plays each with and without using it, on the same starts.
Run in the microdrl image with the repository on /app and the maps on /maps: python -B FILE [seeds per place] MAP,MAP [numbers of the fights]

Our army has the same upgrades both times, only the use of Stimpack differs. Hidden enemies, the enemy attack-moves and uses no abilities."""
import sys; sys.path[:0] = ["/app"]; sys.path.insert(1, "/app/.scratch/army-fights/research")
import json
from pathlib import Path
import numpy as np
import battle, lessons, upgrades_probe
from policy import ModelPolicy
from view import BLOCKS, INPUTS, N_INPUTS, USE

at = {n: i for i, n in enumerate(INPUTS)}


def stim(inputs, allowed, rng=None):
    """The kiting rule, but with an enemy in range or nearly, a unit first uses Stimpack if it has more than twice the health that it costs."""
    actions = np.array(lessons.kite(inputs, allowed))
    gap = np.where(inputs[:, BLOCKS["enemies"]].reshape(len(inputs), 8, -1)[..., 0] > 0, inputs[:, BLOCKS["enemies"]].reshape(len(inputs), 8, -1)[..., 5], np.inf).min(1)
    use = allowed[:, USE] & (gap <= inputs[:, at["unit.range"]] + .1) & (inputs[:, at["unit.health"]] * 100 > 60 * inputs[:, at["abilities1.health"]])
    return np.where(use, USE, actions)


lessons.RULES["stim"] = stim
BIO, MAR = "1 Stimpack 1 1 ShieldWall 1 1 PunisherGrenades 1", "1 Stimpack 1 1 ShieldWall 1"
B = {"Marine": 12, "Marauder": 4}; M = {"Marine": 16}
FIGHTS = [
    (M, {"Zergling": 40}, MAR + " 2 zerglingmovementspeed 1"), (M, {"Zealot": 9}, MAR + " 2 Charge 1"), (M, {"Marine": 22}, MAR),
    (B, {"Zealot": 8, "Stalker": 4}, BIO + " 2 Charge 1"), (B, {"Roach": 9, "Zergling": 18}, BIO + " 2 zerglingmovementspeed 1"),
    (B, {"Marine": 17, "Marauder": 6}, BIO), (B, {"Adept": 8, "Stalker": 5}, BIO), (B, {"Roach": 14}, BIO + " 2 GlialReconstitution 1"),
    # sized again after the first look
    (M, {"Zealot": 8}, MAR + " 2 Charge 1"), (B, {"Zealot": 7, "Stalker": 3}, BIO + " 2 Charge 1"), (B, {"Roach": 10, "Zergling": 22}, BIO + " 2 zerglingmovementspeed 1"),
    (B, {"Roach": 11, "Zergling": 24}, BIO + " 2 zerglingmovementspeed 1"), (B, {"Zealot": 6, "Stalker": 4}, BIO + " 2 Charge 1"),
]
ALL = ("Stimpack", "ShieldWall", "PunisherGrenades", "zerglingmovementspeed", "Charge", "GlialReconstitution")

if __name__ == "__main__":
    seeds, maps, *only = sys.argv[1:]; seeds = int(seeds); only = [int(x) for x in only[0].split(",")] if only else range(len(FIGHTS))
    battle.without_bases = upgrades_probe.with_upgrades; g = battle.Game(); wins = {}
    for map_name in maps.split(","):
        g.start(Path(f"/maps/{map_name}.SC2Map")); places, enemy = [p for p in g.places(8) if p.kind != "base"], battle.AttackMove(g.types)
        g.x, g.y = places[0].ends[0]; policies = {w: ModelPolicy(g, w, fog=True) for w in ("kiting", "stim")}
        for number in only:
            ours, theirs, words = FIGHTS[number]
            for names in (ALL[:3], ALL[3:]): upgrades_probe.upgrades(g, " ".join(f"{p} {n} 0" for p in (1, 2) for n in names))
            upgrades_probe.upgrades(g, words)
            for way, policy in policies.items():
                for seed in range(seeds):
                    for n, place in enumerate(places):
                        for side in (1, 2):
                            g.stage(ours, theirs, place, side, 100 * seed + n, "Terran"); r = g.fight(policy, enemy)
                            wins.setdefault((number, way), []).append(bool(r["won"]))
                w = np.array(wins[number, way], float); print(json.dumps({"fight": number, "ours": ours, "theirs": theirs, "upgrades": words, "map": map_name, "way": way, "fights": len(w), "won": round(w.mean(), 3)}), flush=True)
    g.close()
