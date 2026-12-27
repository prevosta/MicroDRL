"""What does each part of the trade rule gain? Section 19 of training-proposals.md, points 3 and 5. Nobody learns.
Only rules play, with hidden enemies, on the same starts, against attack-moving. In the microdrl image, from /app:

    python -B FILE seconds OUT          how long an enemy is thought to go on: 2, 5 or 10 seconds, Ley Lines
    python -B FILE parts OUT SECONDS MAP...     weakest, value, danger, both, both and pulling back
    python -B FILE size OUT             the fights with workers: how many of our Marines, Ley Lines
    python -B FILE workers OUT SECONDS MARINES,... MAP...     a worker counts 50, 75, 100 or 150

Each fight is one line in OUT, with `destroyed` and `lost` in plain prices, and the workers that died on each side."""
import sys; sys.path[:0] = ["/app"]
import functools
import json
from pathlib import Path

import battle
import lessons
import trade
from policy import ModelPolicy

M, BIO = (lambda n: {"Marine": n}), {"Marine": 12, "Marauder": 4}
MIXED = [
    (M(16), {"Zealot": 5, "Stalker": 3}), (BIO, {"Zealot": 7, "Stalker": 3}), (M(16), {"Roach": 5, "Zergling": 14}),
    (BIO, {"Roach": 7, "Zergling": 16}), ({"Marine": 10, "Marauder": 5}, {"Marine": 10, "Marauder": 5}), (M(16), {"Baneling": 5, "Zergling": 16}),
]
SINGLE = [(M(10), M(10)), (M(16), {"Zealot": 8})]
# The number of Marines is to be sized. The last two have SCVs on our side
WORKERS = [(M(12), {"Probe": 8, "Zealot": 4}), (M(12), {"Drone": 8, "Zergling": 12}), (M(12), {"SCV": 8, "Marine": 6}),
           ({"SCV": 8, "Marine": 6}, {"Zergling": 16}), ({"SCV": 8, "Marine": 6}, {"Zealot": 4})]
COUNTS = (50, 75, 100, 150)
LONGEST = 450_000  # game frames on one map. At 2**19 the game ends itself, as a defeat for both sides


def rule(pull=False, **options):
    shoot = functools.partial(trade.shoot_best, **options)
    if pull:
        return lambda inputs, allowed: _pulled(inputs, allowed, shoot)
    return functools.partial(lessons.step_back, shoot=shoot)


def _pulled(inputs, allowed, shoot):
    leave = trade.pull_back(inputs, allowed)
    return lessons.np.where(leave >= 0, leave, lessons.step_back(inputs, allowed, shoot=shoot))


def play(out, maps, fights, rules: dict, each: int, seed: int):
    game = battle.Game()
    kept = Path("/replay-maps") if Path("/replay-maps").is_dir() else None
    lessons.RULES.update(rules)
    try:
        with open(out, "a", buffering=1) as file:
            for map_name in maps:
                game.start(Path(f"/maps/{map_name}.SC2Map"))
                enemy, players = battle.AttackMove(game.types), {name: ModelPolicy(game, name, fog=True) for name in rules}
                part, value = 1, game.types.army_value
                replay = f"{Path(out).stem}-{map_name}-{part}.SC2Replay"
                for number, (ours, theirs) in enumerate(fights):
                    won = {name: [] for name in rules}
                    for n, place in enumerate(p for p in game.places(each) if p.kind != "base"):
                        if game.frame > LONGEST:
                            if kept:
                                game.save_replay(Path(out).with_name(replay), kept)
                            part, replay = part + 1, f"{Path(out).stem}-{map_name}-{part + 1}.SC2Replay"
                            game.start(Path(f"/maps/{map_name}.SC2Map"))
                            enemy, players = battle.AttackMove(game.types), {name: ModelPolicy(game, name, fog=True) for name in rules}
                        for side in (1, 2):
                            for name, player in players.items():
                                game.stage(ours, theirs, place, side, seed + n, "Terran")
                                start, r = game.frame, game.fight(player, enemy)
                                won[name].append(r["won"])
                                dead = [sum(a[w] - left.get(w, 0) for w in ("SCV", "Probe", "Drone") if w in a)
                                        for a, left in ((ours, r["ours_left"]), (theirs, r["theirs_left"]))]
                                file.write(json.dumps({
                                    "fight": f"{ours} vs {theirs}", "number": number, "player": name, "map": map_name, "place": place.name, "side": side,
                                    "seed": seed + n, "won": bool(r["won"]), "end": r["end"], "ours_value": value(ours),
                                    "destroyed": value(theirs) - value(r["theirs_left"]), "lost": value(ours) - value(r["ours_left"]),
                                    "our_workers_lost": dead[0], "their_workers_lost": dead[1], "replay": replay, "start_frame": start,
                                    "end_frame": game.frame}) + "\n")
                    print(map_name, number, ours, theirs, {name: round(sum(w) / len(w), 2) for name, w in won.items()}, flush=True)
                if kept:
                    game.save_replay(Path(out).with_name(replay), kept)
    finally:
        game.close()


if __name__ == "__main__":
    what, out, *rest = sys.argv[1:]
    LEY = ["LeyLinesAIE_v3"]
    if what == "seconds":
        play(out, LEY, MIXED + SINGLE, {"weakest": lessons.step_back} | {f"both {s}": rule(goes_on=s) for s in (2, 5, 10)}, 4, 500)
    elif what == "parts":
        s = float(rest[0])
        play(out, rest[1:], MIXED + SINGLE, {
            "weakest": lessons.step_back, "value": rule(danger=False), "danger": rule(value=False, goes_on=s), "both": rule(goes_on=s),
            "both, pulled back": rule(pull=True, goes_on=s)}, 5, 60000)
    elif what == "size":
        play(out, LEY, [(ours | {"Marine": ours["Marine"] + more}, theirs) for ours, theirs in WORKERS for more in (-4, -2, 0, 2, 4)],
             {"weakest": lessons.step_back, "both 50": rule(worker=50)}, 4, 500)
    else:
        s, marines = float(rest[0]), map(int, rest[1].split(","))
        fights = [(ours | {"Marine": n}, theirs) for n, (ours, theirs) in zip(marines, WORKERS)]
        play(out, rest[2:], fights, {f"worker {c}": rule(goes_on=s, worker=c) for c in COUNTS}, 8, 60000)
