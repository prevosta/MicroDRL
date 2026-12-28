"""Siege mode with a hidden map: the Tank fights of skills_measure.py against a second player. training-proposals.md, section 20.

    python siege_hidden.py OUT EACH MAP,MAP... NUMBER:FACTOR...     in the container, from /app. It runs two games"""
import json
import sys
from pathlib import Path

sys.path[:0] = ["/app", "/app/.scratch/army-fights/research"]
import battle  # noqa: E402
import lessons  # noqa: E402
import skills  # noqa: E402
from policy import ModelPolicy  # noqa: E402
from second import ModelPlayer  # noqa: E402
from skills_measure import FIGHTS, sized, text  # noqa: E402
from view import USE  # noqa: E402

out, each, maps, *fights = sys.argv[1:]
uses = 0


def counted(rule):
    def play(inputs, allowed):
        global uses
        actions = rule(inputs, allowed)
        uses += int((actions >= USE).sum())
        return actions
    return play


def melee(inputs, allowed):
    go = skills.advance(inputs, allowed)
    actions = lessons.attack_near(inputs, allowed)
    return [a if a >= 0 else b for a, b in zip(go, actions)]


OURS = {"step-back-advance": lessons.step_back_with(skills.advance), "step-back-siege-advance": lessons.step_back_with(skills.siege, skills.advance)}
lessons.RULES.update({name: counted(rule) for name, rule in OURS.items()} | {"melee-advance": melee})
game = battle.Game()
with open(out, "a", buffering=1) as lines:
    for fight in fights:  # the enemy's race is fixed when a game starts
        number, factor = fight.split(":")
        ours, enemy, race, _, kept_out = FIGHTS[int(number)]
        theirs = sized(enemy, float(factor))
        for map_name in maps.split(","):
            try:
                game.start(Path(f"/maps/{map_name}.SC2Map"), race, second=ModelPlayer("melee-advance"), hidden_map=True)
                value = game.types.army_value
                players = {name: ModelPolicy(game, name, fog=True) for name in OURS}
                for n, place in enumerate(p for p in game.places(int(each)) if p.kind != "base"):
                    for side in (1, 2):
                        for name, player in players.items():
                            game.stage(ours, theirs, place, side, 60000 + n, race)
                            uses, start = 0, game.frame
                            result = game.fight(player)
                            lines.write(json.dumps({
                                "number": int(number), "factor": float(factor), "fight": f"{text(ours)} vs {text(theirs)}", "player": name,
                                "map": map_name, "place": place.name, "side": side, "seed": 60000 + n, "uses": uses, "kept_out": kept_out,
                                "start_frame": start, "end_frame": game.frame, "ours_value": value(ours), "theirs_value": value(theirs),
                                "ours_value_left": value(result["ours_left"]), "theirs_value_left": value(result["theirs_left"]), **result}) + "\n")
                print(map_name, fight, "done", flush=True)
            except Exception as error:
                print(json.dumps({"fight": fight, "map": map_name, "stopped": repr(error)[:300]}), flush=True)
                game.close()
                game = battle.Game()
game.close()
