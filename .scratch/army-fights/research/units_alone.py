"""How well do our best model and the rules play each Terran ground unit alone? Step A of training-proposals.md, section 18.
Nobody learns. Weapons only, no upgrades, hidden enemies, most likely actions. In the microdrl image, from /app:

    python -B FILE list                                   the fights, with their numbers
    python -B FILE size OUT NUMBER...                     how many units, with the rules, on Ley Lines
    python -B FILE shares OUT NUMBER:OURS:THEIRS...       step-back with other shares, on Ley Lines, not in kept-out fights
    python -B FILE measure OUT MODEL NUMBER:OURS:THEIRS...  90 starts on three other maps

Each fight is one line in OUT. A replay of each map is saved next to it, unless --no-replays is last. --maps=A,B, first after `measure`, plays
only on these maps. --model-only, after it, leaves out the rules. Or, in this order, --players=model,step-back --seed=90000 --each=3 for others
than the model and all its rules, other starts than those of 60000, and how many places of each kind on a map (5)."""
import sys; sys.path[:0] = ["/app"]
import functools
import json
from pathlib import Path

RACES = {"Marine": "Terran", "Marauder": "Terran", "HellionTank": "Terran", "SCV": "Terran", "Zealot": "Protoss", "Stalker": "Protoss",
         "Adept": "Protoss", "Probe": "Protoss", "Zergling": "Zerg", "Roach": "Zerg", "Hydralisk": "Zerg", "Drone": "Zerg"}
POOL = ("Marine", "Marauder", "HellionTank", "Zealot", "Stalker", "Adept", "Zergling", "Roach", "Hydralisk")
WORKERS = ("Marine", "SCV", "Zealot", "Probe", "Zergling", "Drone")
# How many of ours, the two enemies that the lots keep out of all lessons, and the rules to try beside step-back
UNITS = {
    "Marauder": (8, ("Zealot", "Roach"), ("kiting",)), "Reaper": (12, ("Marine", "Stalker"), ("kiting",)),
    "Hellion": (10, ("Adept", "Marine"), ("kiting",)), "Ghost": (6, ("HellionTank", "Zealot"), ("kiting",)),
    "SiegeTank": (4, ("Zealot", "HellionTank"), ("kiting",)), "HellionTank": (8, ("Hydralisk", "Marauder"), ("melee",)),
    "Thor": (2, ("Hydralisk", "Stalker"), ("kiting",)), "VikingAssault": (6, ("Marine", "Zealot"), ("kiting",)),
    "SCV": (16, ("Zealot", "Zergling"), ("melee", "attack-move")),
}
COST = {"Marine": 50, "Marauder": 125, "HellionTank": 100, "SCV": 50, "Zealot": 100, "Stalker": 175, "Adept": 125, "Probe": 50, "Zergling": 25,
        "Roach": 100, "Hydralisk": 150, "Drone": 50, "Reaper": 100, "Hellion": 100, "Ghost": 275, "SiegeTank": 275, "Thor": 500, "VikingAssault": 225}
FIGHTS = [(unit, enemy) for unit in UNITS for enemy in (WORKERS if unit == "SCV" else POOL)]
# Game frames on one map. At 2**19 = 524,288 the game ends itself, as a defeat for both sides. And a replay above 4 MiB is more than one
# message from the game may have: saving it closes the connection. One of 524,074 frames had 4.1 MB, one of 395,286 with the model failed
LONGEST = 150_000
MOST = 60  # units on one side
SHARES = (0.5, 0.95)  # beside lessons.OUT, which was 0.8 then


def rules_of(unit: str) -> tuple[str, ...]:
    return UNITS[unit][2] + (() if unit == "SCV" else ("step-back",))


class Player:
    def __init__(self, out: str, model: str | None = None, replays: bool = True):
        import battle
        import lessons
        from policy import ModelPolicy
        for share in SHARES:
            lessons.RULES[f"step-back {share}"] = functools.partial(lessons.step_back, share=share)
        self.battle, self.ModelPolicy, self.model = battle, ModelPolicy, model
        self.game, self.out = battle.Game(), open(out, "a", buffering=1)
        self.replays, self.replay, self.starts = replays, None, 0

    def save(self):
        """The replay of all fights on the map that was played last."""
        if self.replay:
            try:
                self.game.save_replay(Path(self.out.name).with_name(self.replay), Path("/replay-maps"))
            except Exception as error:  # the game may have crashed. The results are safe
                print(f"No replay {self.replay}: {error}", flush=True)

    def start(self, map_name: str):
        self.save()
        self.map, self.starts = map_name, self.starts + 1
        self.replay = f"{Path(self.out.name).stem}-{map_name}-{self.starts}.SC2Replay" if self.replays else None
        try:
            self.game.start(Path(f"/maps/{map_name}.SC2Map"))
        except Exception as error:  # an old game may be broken since its replay was saved
            print("A new game, as the old one does not start a map:", repr(error)[:100], flush=True)
            self.new_game()
            self.game.start(Path(f"/maps/{map_name}.SC2Map"))
        self.enemy, self.players = self.battle.AttackMove(self.game.types), {}

    def again(self, map_name: str):
        """After the game broke: a new one, as the old one may not start another map."""
        self.replay = None
        self.new_game()
        self.start(map_name)

    def new_game(self):
        try:
            self.game.close()
        except Exception as error:
            print("closing:", repr(error)[:100], flush=True)
        self.game = self.battle.Game()

    def by(self, name: str):
        if name not in self.players:
            self.players[name] = (self.battle.AttackMove(self.game.types) if name == "attack-move"
                                  else self.ModelPolicy(self.game, self.model if name == "model" else name, fog=True))
        return self.players[name]

    def play(self, number: int, ours: int, theirs: int, players, each: int, seed: int, hopeless: int = 0) -> dict:
        """The share that each player wins, on the same starts. hopeless: stop after this many starts if the best player won none or all."""
        unit, enemy = FIGHTS[number]
        won = {name: [] for name in players}
        for n, place in enumerate(p for p in self.game.places(each) if p.kind != "base"):
            if hopeless and 2 * n == hopeless and max(map(sum, won.values())) in (0, hopeless):
                break
            if self.game.frame > LONGEST:
                self.start(self.map)
            for side in (1, 2):
                for name in players:
                    self.game.stage({unit: ours}, {enemy: theirs}, place, side, seed + n, RACES[enemy])
                    start = self.game.frame
                    result = self.game.fight(self.by(name), self.enemy)
                    won[name].append(bool(result["won"]))
                    self.out.write(json.dumps({
                        "number": number, "unit": unit, "enemy": enemy, "ours": ours, "theirs": theirs, "player": name, "map": self.map,
                        "place": place.name, "side": side, "seed": seed + n, "won": won[name][-1], "end": result["end"],
                        "replay": self.replay, "start_frame": start, "end_frame": self.game.frame,
                        "ours_value": COST[unit] * ours, "ours_value_left": COST[unit] * result["ours_left"].get(unit, 0),
                        "theirs_value": COST[enemy] * theirs, "theirs_value_left": COST[enemy] * result["theirs_left"].get(enemy, 0),
                        "kept_out": enemy in UNITS[unit][1]}) + "\n")
        return {name: sum(w) / len(w) for name, w in won.items()}


def size(player: Player, number: int):
    """Change the side with more units until the better rule wins about 62%: first in large steps, then in small ones."""
    unit, enemy = FIGHTS[number]
    ours, rules, tried = UNITS[unit][0], rules_of(unit), {}
    theirs = max(1, round(ours * COST[unit] / COST[enemy]))
    low, high = None, None  # the largest strength that is too weak, the smallest that is too strong
    grow_ours = ours >= theirs
    count = min(ours if grow_ours else theirs, MOST)
    while len(tried) < 7 and count not in tried and 1 <= count <= MOST:
        tried[count] = player.play(number, *((count, theirs) if grow_ours else (ours, count)), rules, each=4, seed=500, hopeless=8)
        best = max(tried[count].values())
        if 0.5 <= best <= 0.75:
            break
        weak = (best < 0.62) == grow_ours  # more of the units that we count are needed
        low, high = (count, high) if weak else (low, count)
        if low and high:
            count = (low + high) // 2 if high - low > 1 else count
        else:
            count = max(1, round(count * 1.3) + (count < 4)) if weak else max(1, round(count / 1.3) - (count < 4))
    chosen = min(tried, key=lambda c: abs(max(tried[c].values()) - 0.62))
    usable = 0.40 <= max(tried[chosen].values()) <= 0.85
    sizes = (chosen, theirs) if grow_ours else (ours, chosen)
    print(json.dumps({"number": number, "unit": unit, "enemy": enemy, "ours": sizes[0], "theirs": sizes[1], "usable": usable, "won": tried[chosen],
                      "tried": {c: round(max(w.values()), 2) for c, w in tried.items()}}), flush=True)


if __name__ == "__main__":
    what, *rest = sys.argv[1:]
    if what == "list":
        for number, (unit, enemy) in enumerate(FIGHTS):
            print(number, unit, "against", enemy, "(kept out)" if enemy in UNITS[unit][1] else "")
        sys.exit()
    maps = ("PersephoneAIE_v4", "PylonAIE_v4", "TorchesAIE_v4") if what == "measure" else ("LeyLinesAIE_v3",)
    if rest[0].startswith("--maps="):
        maps = rest.pop(0).removeprefix("--maps=").split(",")
    alone = rest[0] == "--model-only"  # the rules have played these starts before
    rest = rest[alone:]
    given = {}
    while rest[0].startswith(("--players=", "--seed=", "--each=")):
        given.update([rest.pop(0)[2:].split("=")])
    seed, each = int(given.get("seed", 60000)), int(given.get("each", 5))
    replays = rest[-1] != "--no-replays"
    rest = rest if replays else rest[:-1]
    player = Player(rest[0], rest[1] if what == "measure" else None, replays)
    fights = rest[2 if what == "measure" else 1:]
    for map_name in maps:
        player.start(map_name)
        for fight in fights:
            number, *sizes = map(int, fight.split(":"))
            unit, enemy = FIGHTS[number]
            try:
                if what == "size":
                    size(player, number)
                elif what == "shares":
                    if "step-back" in rules_of(unit) and enemy not in UNITS[unit][1]:
                        print(number, player.play(number, *sizes, ["step-back", *(f"step-back {s}" for s in SHARES)], 4, 500), flush=True)
                else:
                    print(map_name, number, player.play(number, *sizes, given["players"].split(",") if "players" in given else
                                                       ("model",) if alone else ("model", *rules_of(unit)), each, seed), flush=True)
            except Exception as error:
                print(json.dumps({"number": number, "stopped": repr(error)[:200]}), flush=True)
                player.again(map_name)
    player.save()
    player.game.close()
