"""Does another version of the code show a model the same and play the same? Prints one line per fight, to compare between versions.
Run in the microdrl image with that version on /app and the maps on /maps: python -B FILE MODEL.zip MAP,MAP FIGHT [FIGHT ...]

A line has the result and one hash over all inputs, possible actions and orders of the fight, at every decision."""
import sys; sys.path[:0] = ["/app"]
import hashlib, json
from pathlib import Path
import army_test, battle
from policy import ModelPolicy

model, maps, *fights = sys.argv[1:]; g = battle.Game()
for map_name in maps.split(","):
    g.start(Path(f"/maps/{map_name}.SC2Map")); policy, enemy = ModelPolicy(g, model, fog=True), battle.AttackMove(g.types)
    predict, seen = policy.model.predict, None
    # Only what every version has: the first 379 inputs and the 61 possible actions
    def look(rows, **options): seen.update(rows[:, :379].tobytes()); seen.update(rows[:, -61:].tobytes()); return predict(rows, **options)
    policy.model.predict = look
    for n, place in enumerate(g.places(4)):
        for name in fights:
            f = army_test.FIGHTS[name]
            for side in (1, 2):
                seen = hashlib.sha256(); g.stage(f.ours, f.theirs, place, side, n, f.enemy_race, f.upgrades); policy.reset(); enemy.reset()
                while not g.over:
                    ours, theirs = list(g.ours.values()), list(g.theirs.values()); orders = policy(ours, theirs) + enemy(theirs, ours)
                    for o in orders: seen.update(o.SerializeToString())
                    g.step(orders)
                print(json.dumps([map_name, place.name, name, side, g.result(), seen.hexdigest()]), flush=True)
g.close()
