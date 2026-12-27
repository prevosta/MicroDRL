"""Do staged fights work with a hidden map, and is it really hidden? A place of each kind on Pylon, both ends, in one game.
Run in the microdrl image with the repository on /app and the maps on /maps: python -B FILE"""
import sys; sys.path[:0] = ["/app", "/app/.scratch/army-fights/research"]
from pathlib import Path
import battle
from army_test import FIGHTS
from lessons import RULES
from policy import ModelPolicy
from second import ModelPlayer
sys.argv = sys.argv[:1]
import mirror_rule  # noqa: F401, adds the rule "advance"

g, them = battle.Game(), ModelPlayer("advance")
g.start(Path("/maps/PylonAIE_v4.SC2Map"), "Zerg", second=them, hidden_map=True)
policy = ModelPolicy(g, "advance", fog=True)
for number, place in enumerate(g.places(1)):
    for kind in ("10 Marine vs 10 Marine", "10 Marine vs 20 Zergling", "12 Marine + 4 Marauder vs 7 Zealot + 3 Stalker"):
        fight = FIGHTS[kind]
        for side in (1, 2):
            g.stage(fight.ours, fight.theirs, place, side, number, fight.enemy_race, fight.upgrades); policy.reset()
            shown = [sum(u.alliance == 4 and u.display_type == 1 for u in p.units) for p in (g, them)]; least = most = shown[0]
            while not g.over:
                g.step(policy(list(g.outside.values()), list(g.theirs.values())))
                now = sum(u.alliance == 4 and u.display_type == 1 for u in g.units)
                most = max(most, now)
            print(f"{place.name:9} {kind:48} side {side}: enemies shown to us and to them at the start {shown}, at most to us {most}, {g.result()}", flush=True)
g.close()
