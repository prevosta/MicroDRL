"""Why did army/solo-8 get worse with Ghosts? Trains nothing. training-proposals.md, section 20.

    python ghost_loss.py OUT solo-6=MODEL.zip NAME=MODEL.zip...     in the container, from /app
    --quick before OUT: only Zealots, Hellbats and Zerglings, on Persephone, the check right after a lesson

The first model plays Ghosts and Reapers against attack-move, with hidden enemies. In every decision all models say what they would do.
A line for each fight and moment: how often each model steps away, does what the first one does, and does what each other one does.
Moments: "back", the weapon reloads and an enemy that reaches less far is near; "shoot", the weapon is ready with somebody in range; "else"."""
import json
import sys
from pathlib import Path

import numpy as np

sys.path[:0] = ["/app", str(Path(__file__).parent)]
import battle  # noqa: E402
from army_test import FIGHTS  # noqa: E402
from policy import ModelPolicy  # noqa: E402
from trade import _enemies, _unit  # noqa: E402
from view import N_INPUTS, STEPS  # noqa: E402

KINDS = ("Zealot", "HellionTank", "Zergling", "Adept", "Roach", "Marine")
quick = sys.argv[1] == "--quick" and bool(sys.argv.pop(1))
if quick:
    KINDS = KINDS[:3]
out, *rest = sys.argv[1:]
models = dict(m.split("=") for m in rest)
first = next(iter(models))
fights = [name for name, f in FIGHTS.items() if len(f.ours) == len(f.theirs) == 1 and next(iter(f.ours)) in ("Ghost", "Reaper")
          and next(iter(f.theirs)) in KINDS and not any(f.upgrades)]


def moments(rows):
    inputs = rows[:, :N_INPUTS]
    there, gap, reach = _enemies(inputs, "present", "distance", "reach")
    cooldown, own = _unit(inputs, "cooldown")[:, 0], _unit(inputs, "range")
    near = ((there > 0) & (reach < own - 0.5) & (gap < reach + 2)).any(axis=1)
    aims = ((there > 0) & (gap <= own)).any(axis=1)
    return np.where((cooldown > 0) & near, "back", np.where((cooldown <= 0) & aims, "shoot", "else"))


game = battle.Game()
with open(out, "a", buffering=1) as lines:
    for map_name in ("PersephoneAIE_v4", "PylonAIE_v4", "TorchesAIE_v4")[: 1 if quick else 3]:
        game.start(Path(f"/maps/{map_name}.SC2Map"), seed=230000)
        enemy = battle.AttackMove(game.types)
        policies = {name: ModelPolicy(game, path, fog=True) for name, path in models.items()}
        asks = {name: (p.model.predict, p.known) for name, p in policies.items()}
        player, did = policies[first], {}

        def look(rows, deterministic=True):
            says = {name: ask(np.concatenate([rows[:, :known], rows[:, N_INPUTS:]], axis=1), deterministic=True)[0]
                    for name, (ask, known) in asks.items()}
            when = moments(rows)
            for moment in set(when):
                here = when == moment
                sums = did.setdefault(str(moment), {"n": 0, "steps": dict.fromkeys(models, 0), "same": {}})
                sums["n"] += int(here.sum())
                for name, action in says.items():
                    sums["steps"][name] += int(((action >= STEPS) & (action < STEPS + 8))[here].sum())
                    # Of the moments in which this model does something else than the first: how often does each other do the same?
                    other = here & (action != says[first])
                    for third, theirs in says.items():
                        key = f"{name} other, {third} the same"
                        sums["same"][key] = sums["same"].get(key, 0) + int((other & (theirs == action)).sum())
            return says[first], None

        player.known = N_INPUTS
        player.model.predict = look
        for number, place in enumerate(p for p in game.places(4) if p.kind in ("open", "choke", "ramp")):
            for name in fights:
                fight = FIGHTS[name]
                for side in (1, 2):
                    did.clear()
                    game.stage(fight.ours, fight.theirs, place, side, 230000 + number, fight.enemy_race, fight.upgrades)
                    result = game.fight(player, enemy)
                    lines.write(json.dumps({"fight": name, "map": map_name, "place": place.name, "side": side, "won": bool(result["won"]), "did": did}) + "\n")
        print(map_name, "done", flush=True)
game.close()
