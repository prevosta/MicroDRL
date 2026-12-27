"""Do the rules for sieging and Lock On gain anything, and where do they cost? Step C of training-proposals.md, section 20.
Nobody learns. No upgrades, hidden enemies. In the microdrl image, from /app:

    python -B FILE list                              the fights, with their numbers
    python -B FILE size OUT NUMBER...                how large the enemy army is, on Ley Lines
    python -B FILE measure OUT NUMBER:FACTOR...      90 starts on three other maps

Each fight is one line in OUT, which same_starts_trade.py reads. A replay of each map is saved next to it, unless --no-replays is last."""
import sys; sys.path[:0] = ["/app", "/app/.scratch/army-fights/research"]
import functools
import json

from units_alone import LONGEST, Player

TANKS, CYCLONES, BOTH = {"Marine": 12, "SiegeTank": 3}, {"Cyclone": 6}, {"Hellion": 6, "Cyclone": 4}
SIEGE, LOCK = ("step-back", "step-back-siege", "step-back-siege any"), ("step-back", "step-back-lock")
# Ours, theirs before they are sized, their race, the players (the first does without the rule), kept out of all lessons
FIGHTS = [
    (TANKS, {"Marine": 12, "SiegeTank": 3}, "Terran", SIEGE, False),
    (TANKS, {"Roach": 10, "Ravager": 2}, "Zerg", SIEGE, False),
    (TANKS, {"Zergling": 24, "Baneling": 8}, "Zerg", SIEGE, True),
    (TANKS, {"Zealot": 6, "Stalker": 5}, "Protoss", SIEGE, False),
    (TANKS, {"Hydralisk": 8, "Zergling": 12}, "Zerg", SIEGE, False),
    (TANKS, {"Zealot": 13}, "Protoss", SIEGE, False),  # may be wrong here: they arrive before it is ready
    ({"SiegeTank": 4}, {"Marine": 20}, "Terran", SIEGE, False),  # and here nobody stands in front
    (CYCLONES, {"Roach": 14}, "Zerg", LOCK, False),
    (CYCLONES, {"Stalker": 8}, "Protoss", LOCK, False),
    (CYCLONES, {"Immortal": 4}, "Protoss", LOCK, False),
    (CYCLONES, {"Marine": 28}, "Terran", LOCK, False),  # may be wrong here: many cheap ones
    (BOTH, {"Roach": 10, "Ravager": 3}, "Zerg", LOCK, False),
    (BOTH, {"Zergling": 32, "Queen": 4}, "Zerg", LOCK, True),
]


def text(army: dict) -> str:
    return " + ".join(f"{count} {name}" for name, count in army.items())


def sized(army: dict, factor: float) -> dict:
    return {name: max(1, round(count * factor)) for name, count in army.items()}


class Mixes(Player):
    def __init__(self, out: str, replays: bool = True):
        import lessons
        import skills
        super().__init__(out, None, replays)
        lessons.RULES["step-back-siege any"] = lessons.step_back_with(functools.partial(skills.siege, front=False))
        self.uses = 0
        for name in {*SIEGE, *LOCK} - {"step-back"}:
            lessons.RULES[name] = self.counted(lessons.RULES[name])

    def counted(self, rule):
        from view import USE

        def play(inputs, allowed):
            actions = rule(inputs, allowed)
            self.uses += int((actions >= USE).sum())
            return actions
        return play

    def play(self, number: int, factor: float, each: int, seed: int) -> dict:
        ours, enemy, race, players, kept_out = FIGHTS[number]
        theirs, value = sized(enemy, factor), self.game.types.army_value
        won = {name: [] for name in players}
        for n, place in enumerate(p for p in self.game.places(each) if p.kind != "base"):
            if self.game.frame > LONGEST:
                self.start(self.map)
            for side in (1, 2):
                for name in players:
                    self.game.stage(ours, theirs, place, side, seed + n, race)
                    start, self.uses = self.game.frame, 0
                    result = self.game.fight(self.by(name), self.enemy)
                    won[name].append(bool(result["won"]))
                    self.out.write(json.dumps({
                        "number": number, "factor": factor, "fight": f"{text(ours)} vs {text(theirs)}", "player": name, "map": self.map,
                        "place": place.name, "side": side, "seed": seed + n, "uses": self.uses, "replay": self.replay, "start_frame": start,
                        "end_frame": self.game.frame, "ours_value": value(ours), "theirs_value": value(theirs),
                        "ours_value_left": value(result["ours_left"]), "theirs_value_left": value(result["theirs_left"]),
                        "kept_out": kept_out, **result}) + "\n")
        return {name: sum(w) / len(w) for name, w in won.items()}


def size(player: Mixes, number: int):
    """Scale the enemy army until our players win about half on average, so that a gain and a loss both have room."""
    tried, factor, low, high = {}, 1.0, None, None  # low: they are too weak there, high: too strong
    while len(tried) < 6 and factor not in tried:
        tried[factor] = player.play(number, factor, each=4, seed=500)
        mean = sum(tried[factor].values()) / len(tried[factor])
        if 0.4 <= mean <= 0.6:
            break
        low, high = (factor, high) if mean > 0.5 else (low, factor)
        factor = round((low * high) ** 0.5 if low and high else factor * (1.25 if mean > 0.5 else 0.8), 3)
    means = {f: sum(w.values()) / len(w) for f, w in tried.items()}
    chosen = min(means, key=lambda f: abs(means[f] - 0.5))
    print(json.dumps({"number": number, "ours": text(FIGHTS[number][0]), "theirs": text(sized(FIGHTS[number][1], chosen)), "factor": chosen,
                      "usable": 0.25 <= means[chosen] <= 0.75, "won": tried[chosen], "tried": {f: round(m, 2) for f, m in means.items()}}),
          flush=True)


if __name__ == "__main__":
    what, *rest = sys.argv[1:]
    if what == "list":
        for number, (ours, theirs, *_, kept_out) in enumerate(FIGHTS):
            print(number, text(ours), "vs", text(theirs), "(kept out)" if kept_out else "")
        sys.exit()
    replays = rest[-1] != "--no-replays"
    out, *fights = rest if replays else rest[:-1]
    player = Mixes(out, replays)
    for map_name in ("PersephoneAIE_v4", "PylonAIE_v4", "TorchesAIE_v4") if what == "measure" else ("LeyLinesAIE_v3",):
        player.start(map_name)
        for fight in fights:
            number, *factor = fight.split(":")
            try:
                if what == "size":
                    size(player, int(number))
                else:
                    print(map_name, number, player.play(int(number), float(factor[0]), 5, 60000), flush=True)
            except Exception as error:
                print(json.dumps({"number": int(number), "stopped": repr(error)[:200]}), flush=True)
                player.again(map_name)
    player.save()
    player.game.close()
