"""Where a taught model decides otherwise than the one it came from, does it decide as its teacher? Trains nothing.

    python who_decides.py OUT EACH NAME=MODEL.zip... --fights NAME...     in the container, from /app

The first model plays, then the second, on the same starts, against attack-move with hidden enemies. In every decision all models and the
rules step-back and kiting say what they would do in the same row. A line per fight and player: how often each combination of choices came,
by the part of the play. Two choices are the same if they are the same action. seed 50000, as adept_probe.py."""
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.path[:0] = ["/app", str(Path(__file__).parent)]
import battle  # noqa: E402
from adept_probe import situations, what  # noqa: E402
from army_test import FIGHTS, HELD_OUT_MAPS, MAPS, PLACES  # noqa: E402
from lessons import RULES  # noqa: E402
from policy import ModelPolicy  # noqa: E402
from view import N_INPUTS  # noqa: E402

out, each, *rest = sys.argv[1:]
cut = rest.index("--fights")
models, fights = dict(m.split("=") for m in rest[:cut]), rest[cut + 1 :]
game = battle.Game()
with open(out, "a", buffering=1) as lines:
    for map_name in (m for m in MAPS if m not in HELD_OUT_MAPS):
        game.start(Path(f"/maps/{map_name}.SC2Map"), seed=50000)
        enemy = battle.AttackMove(game.types)
        policies = {name: ModelPolicy(game, path, fog=True) for name, path in models.items()}
        says = {name: lambda rows, known=p.known, say=p.model.predict: say(
            np.concatenate([rows[:, :known], rows[:, N_INPUTS:]], axis=1), deterministic=True)[0] for name, p in policies.items()}
        did, player = Counter(), policies[next(iter(models))]
        for name in ("step-back", "kiting"):
            says[name] = lambda rows, rule=RULES[name]: np.array(rule(rows[:, :N_INPUTS], rows[:, N_INPUTS:] > 0.5))
        now = {}

        def look(rows, deterministic=True):
            choices = {name: say(rows.copy()) for name, say in says.items()}
            part, life, enemies = situations(rows)
            for k in range(len(rows)):
                kinds = [what(int(c[k]), life[k], enemies[k]) for c in choices.values()]
                first = {}  # equal letters: the same action
                same = "".join(first.setdefault(int(c[k]), "abcd"[len(first)]) for c in choices.values())
                did[" | ".join([part[k], same, *kinds])] += 1
            return choices[now["player"]], None

        player.known = N_INPUTS  # the row has all inputs, and each model takes those it knows
        player.model.predict = look
        for number, place in enumerate(p for p in game.places(PLACES) if p.kind in ("open", "choke", "ramp")):
            if number % 3 >= int(each):
                continue
            for name in fights:
                fight = FIGHTS[name]
                for who in models:
                    for side in (1, 2):
                        did.clear()
                        now["player"] = who
                        game.stage(fight.ours, fight.theirs, place, side, 50000 + number, fight.enemy_race, fight.upgrades)
                        result = game.fight(player, enemy)
                        lines.write(json.dumps({"fight": name, "player": who, "order": list(says), "map": map_name, "place": place.name, "side": side,
                                                "won": bool(result["won"]), "did": dict(did)}) + "\n")
game.close()
