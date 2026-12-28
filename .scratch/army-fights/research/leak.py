"""How far have the later models moved from army/careful in its own fights, and where? Trains nothing. training-proposals.md, section 18.

    python leak.py OUT careful=MODEL.zip NAME=MODEL.zip...     in the container, from /app

The first model plays set v1 against attack-move with hidden enemies. In every decision all models say what they would do, and how
sure they are. A line per fight, with one count for each part of the play and each degree of the first model's certainty. seed 50000."""
import json
import sys
from pathlib import Path

import numpy as np
import torch

sys.path[:0] = ["/app", str(Path(__file__).parent)]
import battle  # noqa: E402
from adept_probe import situations  # noqa: E402
from army_test import FIGHTS, HELD_OUT_MAPS, MAPS, PLACES, SETS  # noqa: E402
from policy import ModelPolicy  # noqa: E402
from view import N_INPUTS  # noqa: E402

SURE = (0.4, 0.6, 0.8, 0.95)  # borders between the degrees of certainty
out, *rest = sys.argv[1:]
models = dict(m.split("=") for m in rest)
first = next(iter(models))
game = battle.Game()
with open(out, "a", buffering=1) as lines:
    for map_name in MAPS:
        game.start(Path(f"/maps/{map_name}.SC2Map"), seed=50000)
        enemy = battle.AttackMove(game.types)
        policies = {name: ModelPolicy(game, path, fog=True) for name, path in models.items()}
        networks = {name: (p.model.policy, p.known) for name, p in policies.items()}
        player, did = policies[first], {}

        def chances(name, rows):
            network, known = networks[name]
            with torch.no_grad():
                seen = torch.as_tensor(np.concatenate([rows[:, :known], rows[:, N_INPUTS:]], axis=1))
                return network.get_distribution(seen).distribution.probs.numpy()

        def look(rows, deterministic=True):
            says = {name: chances(name, rows.copy()) for name in models}
            mine, at = says[first], np.arange(len(rows))
            best, part = mine.argmax(axis=1), situations(rows)[0]
            sure = np.digitize(mine[at, best], SURE)
            for name, theirs in says.items():
                other, gone = theirs.argmax(axis=1) != best, (mine * np.log((mine + 1e-9) / (theirs + 1e-9))).sum(axis=1)
                for k in at:
                    sums = did.setdefault(f"{name} | {part[k]} | {sure[k]}", [0, 0, 0.0, 0.0, 0.0])
                    for i, more in enumerate((1, int(other[k]), theirs[k, best[k]], gone[k], theirs[k].max())):
                        sums[i] += float(more)
            return best, None

        player.known = N_INPUTS  # the row has all inputs, and each model takes those it knows
        player.model.predict = look
        for number, place in enumerate(p for p in game.places(PLACES) if p.kind in ("open", "choke", "ramp")):
            if number % 3:
                continue
            for name in SETS["v1"][0]:
                fight = FIGHTS[name]
                for side in (1, 2):
                    did.clear()
                    game.stage(fight.ours, fight.theirs, place, side, 50000 + number, fight.enemy_race, fight.upgrades)
                    result = game.fight(player, enemy)
                    lines.write(json.dumps({
                        "fight": name, "map": map_name, "lessons_on_map": map_name not in HELD_OUT_MAPS, "place": place.name, "side": side,
                        "won": bool(result["won"]), "sums": "decisions, other choice, chance of the first model's choice, KL, own certainty",
                        "did": {k: [round(x, 3) for x in v] for k, v in did.items()}}) + "\n")
        print(map_name, "done", flush=True)
game.close()
