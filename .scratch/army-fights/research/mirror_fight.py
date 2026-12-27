"""Is a game with a second player fair, and how does a model do against an enemy that kites? Runs in the container.

    python -B mirror_fight.py FIRST SECOND MAP REPEATS [PLACES [FIRST_REPEAT]]     each player is "advance", a rule of lessons.py or a model's file

FIRST commands our army from our StarCraft II, SECOND the enemy's from its own. Both know only what their units see. Each
start is played twice, with the ends of the place swapped, so a fair game between equals gives each half of the wins.
Adds a line of JSON for each fight.
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, "/app")
import battle
import numpy as np
from army_test import FIGHTS
from lessons import RULES, kite
from policy import ModelPolicy
from second import ModelPlayer
from view import ATTACK_MOVE, ATTACK_PLACE

KINDS = ("10 Marine vs 10 Marine", "20 Marine vs 20 Marine", "10 Marine + 5 Marauder vs 10 Marine + 5 Marauder")


def advance(inputs, allowed):
    """The kiting rule, but it goes to the mission's place when no enemy is known. `kite` then picks an attack-move, which needs
    a known enemy, so its units get no order."""
    actions = np.array(kite(inputs, allowed))
    return np.where((actions == ATTACK_MOVE) & ~allowed[:, ATTACK_MOVE], ATTACK_PLACE, actions)


RULES["advance"] = advance


def main(first, second, map_name, repeats, places="4", begin="0"):
    game = battle.Game()
    game.start(Path(f"/maps/{map_name}.SC2Map"), "Terran", second=ModelPlayer(second if second in RULES else Path(second)))
    policy = ModelPolicy(game, first, fog=True)
    chosen = [(n, p) for n, p in enumerate(game.places(int(places))) if p.kind != "base"]  # no buildings, so both ends are equal
    for repeat in range(int(begin), int(begin) + int(repeats)):
        for number, place in chosen:
            for kind in KINDS:
                for side in (1, 2):
                    began, seed = time.time(), 5000 + 1000 * repeat + number
                    game.stage(FIGHTS[kind].ours, FIGHTS[kind].theirs, place, side, seed)
                    result = game.fight(policy)
                    result["lost"] = not game.ours and bool(game.theirs)
                    print(json.dumps({"first": first, "second": second, "map": map_name, "place": place.name, "fight": kind, "seed": seed,
                                      "side": side, "seconds": round(time.time() - began, 1), **result}), flush=True)
    game.close()


main(*sys.argv[1:])
