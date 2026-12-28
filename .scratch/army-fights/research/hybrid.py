"""Which part of the play loses the fights that a later model loses? Trains nothing. training-proposals.md, section 18.

    python hybrid.py OUT SEED REPEAT careful=MODEL.zip new=MODEL.zip FIGHT...     in the container, from /app

`new` plays, but in one part of the play the choices are those of `careful`: while nobody is in range (approach), when it can shoot (aim), and
while its weapon reloads (between). Both also play alone. All on the same starts, against attack-move with hidden enemies."""
import json
import sys
from pathlib import Path

import numpy as np

sys.path[:0] = ["/app", str(Path(__file__).parent)]
import battle  # noqa: E402
from adept_probe import situations  # noqa: E402
from army_test import FIGHTS, HELD_OUT_MAPS, MAPS, PLACES  # noqa: E402
from policy import ModelPolicy  # noqa: E402
from view import N_INPUTS  # noqa: E402

out, seed, repeat, careful, new, *fights = sys.argv[1:]
PARTS = {"careful": ("approach", "aim", "between"), "new": (), "approach": ("approach",), "aim": ("aim",), "between": ("between",)}
game = battle.Game()
with open(out, "a", buffering=1) as lines:
    for map_name in (m for m in MAPS if m not in HELD_OUT_MAPS):
        game.start(Path(f"/maps/{map_name}.SC2Map"), seed=int(seed))
        enemy, value = battle.AttackMove(game.types), game.types.army_value
        both = [ModelPolicy(game, m.split("=")[1], fog=True) for m in (careful, new)]
        says = [lambda rows, known=p.known, say=p.model.predict: say(
            np.concatenate([rows[:, :known], rows[:, N_INPUTS:]], axis=1), deterministic=True)[0] for p in both]
        player, now = both[0], {}

        def choose(rows, deterministic=True):
            before, after = (say(rows.copy()) for say in says)
            back = np.isin(situations(rows)[0], now["parts"])
            now["other"] += int((back & (before != after)).sum())
            now["all"] += len(rows)
            return np.where(back, before, after), None

        player.known = N_INPUTS  # the row has all inputs, and each model takes those it knows
        player.model.predict = choose
        for number, place in enumerate(p for p in game.places(PLACES) if p.kind in ("open", "choke", "ramp")):
            for name in fights:
                fight = FIGHTS[name]
                for again in range(int(repeat)):
                    for side in (1, 2):
                        for who, parts in PARTS.items():
                            now.update(parts=list(parts), other=0, all=0)
                            start = int(seed) + 100 * again + number
                            game.stage(fight.ours, fight.theirs, place, side, start, fight.enemy_race, fight.upgrades)
                            result = game.fight(player, enemy)
                            lines.write(json.dumps({
                                "fight": name, "player": who, "map": map_name, "place": place.name, "side": side, "seed": start,
                                "won": bool(result["won"]), "given_back": now["other"], "decisions": now["all"],
                                "ours_value": value(fight.ours), "theirs_value": value(fight.theirs),
                                "ours_value_left": value(result["ours_left"]), "theirs_value_left": value(result["theirs_left"])}) + "\n")
        print(map_name, "done", flush=True)
game.close()
