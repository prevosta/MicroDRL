"""What does the kiting rule do better than a model, against Adepts and Stalkers or in the fights named? Trains nothing.

    python adept_probe.py MODEL.zip WAY... [--fights NAME...]     in the container, from /app

The starts are those of `army_test.py --seed 50000 --repeat 3`, with hidden enemies and the most likely actions. WAY:
    model     the model as it is
    aim       the rule decides for loaded units with an enemy in range
    between   the rule decides for units that reload with an enemy in range
    approach  the rule decides for units with nobody in range
    in-range  the rule decides for units with an enemy in range, loaded or not
    rule      the rule decides everything
    stim      the rule decides when to use Stimpack, and nothing else
Prints a line per fight, which same_starts.py reads, with what the units did in it.
"""
import itertools
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, "/app")
import battle  # noqa: E402
from army_test import FIGHTS, HELD_OUT_MAPS, MAPS, PLACES  # noqa: E402
from lessons import kite, kite_with_stim  # noqa: E402
from policy import ModelPolicy  # noqa: E402
from terrain import DIRECTIONS  # noqa: E402
from view import ATTACK_ENEMY, ATTACK_MOVE, BLOCKS, INPUTS, N_INPUTS, STEPS, USE  # noqa: E402

KINDS = ("12 Marine + 4 Marauder vs 7 Adept + 3 Stalker",)


def situations(rows):
    """By unit: which part of the play this is, and the life of each enemy that it can shoot from here."""
    enemies = rows[:, BLOCKS["enemies"]].reshape(len(rows), 8, -1)
    reach = rows[:, [INPUTS.index("unit.range")]]
    can = (rows[:, N_INPUTS + ATTACK_ENEMY : N_INPUTS + ATTACK_ENEMY + 8] > 0.5) & (enemies[:, :, 5] <= reach)
    loaded = rows[:, INPUTS.index("unit.cooldown")] <= 0
    part = np.where(~can.any(axis=1), "approach", np.where(loaded, "aim", "between"))
    return part, np.where(can, enemies[:, :, 6], np.inf), enemies


def what(action: int, life, enemies) -> str:
    if ATTACK_ENEMY <= action < ATTACK_ENEMY + 8:
        own = life[action - ATTACK_ENEMY]
        return "shoots out of range" if own == np.inf else "weakest" if own <= life.min() + 1e-6 else "another"
    if STEPS <= action < STEPS + 8 and not enemies[0, 0]:
        return "steps, no enemy seen"
    if STEPS <= action < STEPS + 8:
        x, y = enemies[0, 3:5]
        along = (DIRECTIONS[action - STEPS] @ (x, y)) / max(np.hypot(x, y), 1e-3)
        return "steps away" if along < -0.35 else "steps toward" if along > 0.35 else "steps aside"
    if action == USE:
        return "uses the ability"
    return "attack-moves" if action == ATTACK_MOVE else "waits" if action == 0 else "other"


def main():
    cut = sys.argv.index("--fights") if "--fights" in sys.argv else len(sys.argv)
    (path, *ways), kinds = sys.argv[1:cut], sys.argv[cut + 1 :] or KINDS
    game = battle.Game()
    try:
        for map_name in (m for m in MAPS if m not in HELD_OUT_MAPS):
            game.start(Path(f"/maps/{map_name}.SC2Map"), seed=50000)
            enemy, policy, did = battle.AttackMove(game.types), ModelPolicy(game, path, fog=True), Counter()
            predict, now = policy.model.predict, {}

            def look(rows, deterministic=True):
                actions = predict(rows, deterministic=True)[0].copy()
                part, life, enemies = situations(rows)
                by_rule = np.ones(len(rows), bool) if now["way"] == "rule" else part == now["way"]
                if now["way"] == "in-range":
                    by_rule = part != "approach"
                if now["way"] == "stim":
                    use = kite_with_stim(rows[:, :N_INPUTS], rows[:, N_INPUTS:] > 0.5) == USE
                    actions[use] = USE
                elif by_rule.any():
                    actions[by_rule] = kite(rows[by_rule, :N_INPUTS], rows[by_rule, N_INPUTS:] > 0.5)
                for k, action in enumerate(actions):
                    did[f"{part[k]}: {what(int(action), life[k], enemies[k])}"] += 1
                return actions, None

            policy.model.predict = look
            for number, place in enumerate(game.places(PLACES)):
                if place.kind not in ("open", "choke", "ramp"):
                    continue
                for kind, way in itertools.product(kinds, ways):
                    now["way"], fight = way, FIGHTS[kind]
                    for repeat in range(3):
                        for side in (1, 2):
                            seed = 50000 + 1000 * repeat + number
                            did.clear()
                            game.stage(fight.ours, fight.theirs, place, side, seed, fight.enemy_race, fight.upgrades)
                            result = game.fight(policy, enemy)
                            print(json.dumps({"way": way, "fight": kind, "map": map_name, "place": place.name,
                                              "side": side, "seed": seed, "problem": None, "did": dict(did), **result}),
                                  flush=True)
    finally:
        game.close()


if __name__ == "__main__":
    main()
