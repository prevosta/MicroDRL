"""What tells one kind of our units from another, for the policy? Its own inputs at the start of a fight, from the game.

    python unit_inputs.py MODEL.zip     in the container, from /app"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path[:0] = ["/app"]
import battle  # noqa: E402
from policy import ModelPolicy  # noqa: E402
from view import INPUTS, N_INPUTS  # noqa: E402

game = battle.Game()
game.start(Path("/maps/PersephoneAIE_v4.SC2Map"), seed=1)
place = next(p for p in game.places(4) if p.kind == "open")
for kind in ("Marine", "Reaper", "Ghost", "Marauder", "Hellion", "SiegeTank"):
    policy, seen = ModelPolicy(game, sys.argv[1], fog=True), []
    policy.known = N_INPUTS
    policy.model.predict = lambda rows, deterministic=True: (seen.append(rows[0, :N_INPUTS].copy()) or np.zeros(len(rows), int), None)
    game.stage({kind: 3}, {"Zealot": 1}, place, 1, 1, "Protoss")
    policy.reset()
    policy(list(game.ours.values()), list(game.theirs.values()))
    row = dict(zip(INPUTS, seen[0].tolist()))
    keep = [n for n in INPUTS if n.startswith(("unit.", "abilities1.", "more unit.", "enemies1.our_hit", "enemies1.its_hit"))]
    print(json.dumps({"kind": kind} | {n: round(row[n], 3) for n in keep if row[n]}), flush=True)
game.close()
