"""Do raiders leave because of the defenders and come back again and again? The rule `raid` has no memory. Trains nothing. ../raids.md.

    python raid_returns.py OUT [RULE]     in the container, from /app: Persephone, seeds 2000 to 2002

A line for each raid, with what each raider did: at how many looks the rule let it leave although it was not hurt, how often it turned
back to the workers after that, and how much health it lost before it first left and after it first came back."""
import json
import sys
from pathlib import Path

import numpy as np

sys.path[:0] = ["/app"]
import skills  # noqa: E402
from policy import ModelPolicy  # noqa: E402
from raid_test import RAIDS  # noqa: E402
from raids import Defence, RaidGame, starts_of  # noqa: E402
from view import INPUTS  # noqa: E402

out, rule = sys.argv[1], (sys.argv[2:] or ["raid"])[0]
FAR = {"raid": 3.0, "raid-old": 1.0}[rule]


def leaving(inputs):
    """As in skills.raid, without those that are hurt."""
    there, worker, gap, hit, reach, cost = skills._enemies(inputs, "present", "worker", "distance", "its_hit", "reach", "cost")
    friends, fx, fy, price = skills._allies(inputs, "present", "x", "y", "cost")
    with_it = skills._unit(inputs, "cost")[:, 0] + ((friends > 0) * price * 500 * (10 * np.hypot(fx, fy) <= skills.BESIDE)).sum(axis=1)
    return (cost * ((there > 0) & (worker <= 0) & (hit > 0) & (gap < reach + FAR))).sum(axis=1) > with_it


game, track = RaidGame(), {}
game.start(Path("/maps/PersephoneAIE_v4.SC2Map"), seed=2000, second=Defence(True), hidden_map=True)
policy = ModelPolicy(game, rule, fog=True)
play = policy.model.predict


def look(rows, *args, **options):
    said = play(rows, *args, **options)
    for unit, away, way, health in zip(policy.view.us.tags, leaving(rows), rows[:, INPUTS.index("mission.way")], rows[:, INPUTS.index("unit.health_share")]):
        track.setdefault(unit, []).append((bool(away), round(float(way), 3), round(float(health), 3)))
    return said


policy.model.predict = look
bases = game.bases(4)
with open(out, "w", buffering=1) as lines:
    for seed in (2000, 2001, 2002):
        for number, base in enumerate(bases):
            for kind in ("not-reapers", "not-hellions", "reapers-queen", "hellions-stalkers"):
                raid = RAIDS[kind].sized(1)
                for way, jumps, start in starts_of(raid, base, number, seed):
                    if start is None:
                        continue
                    track.clear()
                    game.stage_raid(raid, base, start, seed, "raid")
                    result = game.fight(policy)
                    lines.write(json.dumps({"raid": kind, "way": way, "net_value": result["net_value"], "frames": result["frames"], "end": result["end"],
                                            "died": result["lost_before_help"] + result["lost_after_help"], "track": list(track.values())}) + "\n")
game.close()
