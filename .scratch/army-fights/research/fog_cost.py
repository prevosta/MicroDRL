"""What hiding enemies costs the kiting rule of tests/test_view_in_game.py, which stands in for a model.
Run in the microdrl image with the repository on /app and the maps on /maps: python -B FILE"""
import sys, time; sys.path[:0] = ["/app", "/app/tests"]
from pathlib import Path
import numpy as np
import army_test, battle, policy
from missions import attack_the_enemy
from sight import Sight
from test_view_in_game import kite
from view import ATTACK_MOVE, ATTACK_PLACE, N_INPUTS, View

class Rule:
    """Kites, and goes to the mission's place when it knows of no enemy."""
    def predict(self, rows, deterministic):
        inputs, allowed = rows[:, :N_INPUTS], rows[:, N_INPUTS:] > 0
        actions = np.array(kite(inputs, allowed, None))
        blocked = ~allowed[np.arange(len(rows)), actions]
        assert (actions[blocked] == ATTACK_MOVE).all()
        self.count[0] += len(rows); self.count[1] += blocked.sum()
        return np.where(blocked, ATTACK_PLACE, actions), None

policy.PPO.load = staticmethod(lambda path, **options: Rule())
game, results, looks = battle.Game(), {}, []
look = Sight.look
def timed(*a):
    t = time.perf_counter(); r = look(*a); looks.append(time.perf_counter() - t); return r
Sight.look = timed
for name in ("PylonAIE_v4", "LeyLinesAIE_v3"):
    game.start(Path(f"/maps/{name}.SC2Map"))
    for fog in (False, True):
        ours = policy.ModelPolicy(game, "", fog); enemy = battle.AttackMove(game.types)
        for fight in list(army_test.FIRST)[::2]:
            f = army_test.FIGHTS[fight]
            for number, place in enumerate(p for p in game.places(4) if p.kind != "base"):
                for side in (1, 2):
                    game.stage(f.ours, f.theirs, place, side, number); ours.model.count = [0, 0]
                    won = game.fight(ours, enemy)["won"]
                    r = results.setdefault((fight, fog), []); r.append((won, ours.model.count[1] / ours.model.count[0], game.frames))
for (fight, fog), r in results.items():
    won, blind, frames = np.array(r, float).T
    print(f"{fight:36} {'hidden' if fog else 'shown ':6} won {won.mean():.0%} of {len(r)}, knew of no enemy in {blind.mean():.0%} of decisions, {frames.mean():.0f} frames")
print("time to look, ms, median:", round(float(np.median(looks)) * 1000, 2))
game.close()
