"""How hard are fights that no test has yet? Only the kiting rule plays them, 48 of each, on two maps of the trainings.

    python size_probe.py [--first]     in the container, from /app. --first: the first sizes tried, most too hard

A fight tells players apart best when the rule wins about 50 to 80% of it. No model plays here, so none is favoured.
"""
import sys
from pathlib import Path

sys.path.insert(0, "/app")
import battle  # noqa: E402
from policy import ModelPolicy  # noqa: E402

MARINES, BIO = {"Marine": 16}, {"Marine": 12, "Marauder": 4}
FIRST_TRY = (
    (MARINES, {"Zergling": 40}, "Zerg"), (MARINES, {"Zergling": 46}, "Zerg"),
    (MARINES, {"Roach": 6, "Zergling": 18}, "Zerg"), (MARINES, {"Roach": 7, "Zergling": 22}, "Zerg"),
    (BIO, {"Roach": 8, "Zergling": 19}, "Zerg"), (BIO, {"Roach": 9, "Zergling": 22}, "Zerg"),
    (BIO, {"Baneling": 9, "Zergling": 24}, "Zerg"), (BIO, {"Baneling": 11, "Zergling": 30}, "Zerg"),
    ({"Marine": 14, "Marauder": 4}, {"Adept": 8, "Stalker": 4}, "Protoss"),
    ({"Marine": 24}, {"Marine": 24}, "Terran"),
)
SIZES = FIRST_TRY if "--first" in sys.argv else (
    (MARINES, {"Zergling": 37}, "Zerg"), (MARINES, {"Zergling": 38}, "Zerg"),
    (MARINES, {"Roach": 5, "Zergling": 17}, "Zerg"), (MARINES, {"Roach": 6, "Zergling": 15}, "Zerg"),
    (BIO, {"Roach": 7, "Zergling": 18}, "Zerg"), (BIO, {"Roach": 8, "Zergling": 17}, "Zerg"),
    (BIO, {"Baneling": 8, "Zergling": 21}, "Zerg"), (BIO, {"Baneling": 9, "Zergling": 21}, "Zerg"),
    ({"Marine": 14, "Marauder": 4}, {"Adept": 8, "Stalker": 3}, "Protoss"),
    ({"Marine": 14, "Marauder": 4}, {"Adept": 7, "Stalker": 4}, "Protoss"),
)


def main():
    game, won = battle.Game(), {}
    try:
        for name in ("LeyLinesAIE_v3", "PylonAIE_v4"):
            game.start(Path(f"/maps/{name}.SC2Map"), seed=70000)
            enemy, rule = battle.AttackMove(game.types), ModelPolicy(game, "kiting", fog=True)
            for size, (ours, theirs, race) in enumerate(SIZES):
                for number, place in enumerate(game.places(4)):
                    if place.kind != "base":
                        for side in (1, 2):
                            game.stage(ours, theirs, place, side, 70000 + number, race)
                            won.setdefault(size, []).append(bool(game.fight(rule, enemy)["won"]))
                played = won[size]
                print(f"{name} {ours} against {theirs}: {sum(played)} of {len(played)}", flush=True)
    finally:
        game.close()


if __name__ == "__main__":
    main()
