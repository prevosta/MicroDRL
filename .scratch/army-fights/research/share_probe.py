"""How often does a model decide as step-back would, and does it win with that? units_alone.py, which also counts this in every fight.

    python share_probe.py SHARES_OUT units_alone.py measure ...     in the container

Line n of SHARES_OUT belongs to line n of units_alone.py's own file. For each part of the play: decisions, the same action, and as good as
the same: a step at most 45 degrees beside the rule's, or a target in range with the same life left."""
import json
import runpy
import sys
from collections import Counter

import numpy as np

sys.path[:0] = ["/app", "/app/.scratch/army-fights/research"]
import battle  # noqa: E402
import policy  # noqa: E402
from adept_probe import situations  # noqa: E402
from lessons import RULES  # noqa: E402
from terrain import DIRECTIONS  # noqa: E402
from view import ATTACK_ENEMY, N_INPUTS, STEPS  # noqa: E402

shares, did = open(sys.argv[1], "a", buffering=1), Counter()
start, fight = policy.ModelPolicy.__init__, battle.Game.fight


def init(self, *args, **options):
    start(self, *args, **options)
    assert self.known == N_INPUTS, "an older model, whose rows are shorter"
    predict = self.model.predict

    def look(rows, deterministic=True):
        actions, state = predict(rows, deterministic=deterministic)
        rule = np.asarray(RULES["step-back"](rows[:, :N_INPUTS], rows[:, N_INPUTS:] > 0.5))
        part, life, _ = situations(rows)
        for k, (a, b) in enumerate(zip(actions, rule)):
            steps, targets = (all(first <= x < first + 8 for x in (a, b)) for first in (STEPS, ATTACK_ENEMY))
            good = a == b or steps and DIRECTIONS[a - STEPS] @ DIRECTIONS[b - STEPS] > 0.7 or targets and np.isfinite(
                life[k, a - ATTACK_ENEMY]) and abs(life[k, a - ATTACK_ENEMY] - life[k, b - ATTACK_ENEMY]) < 1e-6
            did[part[k], "all"] += 1
            did[part[k], "same"] += int(a == b)
            did[part[k], "good"] += int(good)
        return actions, state
    self.model.predict = look


def count(self, *args, **options):
    did.clear()
    result = fight(self, *args, **options)
    shares.write(json.dumps({" ".join(key): n for key, n in did.items()}) + "\n")
    return result


policy.ModelPolicy.__init__, battle.Game.fight = init, count
sys.argv = sys.argv[2:]
runpy.run_path(sys.argv[0], run_name="__main__")
