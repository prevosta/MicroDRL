"""What do our models do when they are told to defend? Step 2 of ../defend.md. Nobody learns. In the microdrl image, with the repository on /app, the maps
on /maps and runs/army on /models:

    python -B FILE [--seed=120000] [--only=attack-move] play OUT MAPS EACH PLAYER...     a player: a rule of lessons.py or NAME for /models/NAME/model.zip, then +defend, +hold (told to
                                                    defend, and stands or comes back while it knows of no enemy), +disguised (as +hold, but the
                                                    model sees the mission that it would have if it attacked), +attack or
                                                    +advance (told to attack, and goes to the place while it knows of no enemy)
    python -B FILE table OUT...

Every player plays the same starts: EACH places of each kind, from both sides, each fight against an enemy who comes and one who stays away. Enemies are
hidden, a fight lasts one minute at most. An enemy who stays away is counted apart: there, standing earns nothing and "held" means nothing."""
import sys; sys.path[:0] = ["/app"]
import collections
import json
import math
from pathlib import Path

import numpy as np

NAMES = "20 Marine vs 20 Marine", "16 Marine vs 8 Zealot"
ENEMIES = {"attack-move": "comes", "wait": "stays away"}
MINUTE, SEED, ONLY = 1344, 110000, None
LONGEST = 120_000  # game frames in one game, long before it ends by itself


def play(out, maps, each, *players):
    import battle
    import skills
    from army_test import FIGHTS, trade_value
    from lessons import RULES
    from missions import defend
    from policy import ModelPolicy
    from view import ACTION_KINDS, BLOCKS

    class Watched(ModelPolicy):
        """Writes down where its units are and what they choose, apart for when no enemy is known."""

        def reset(self):
            super().reset()
            self.far, self.chosen, self.unknown, self.outside = 0.0, collections.Counter(), [0] * 4, [0] * 4  # for each 15 seconds

        def __call__(self, ours, theirs):
            predict, away = self.model.predict, np.array([math.dist((u.pos.x, u.pos.y), self.home.place) for u in ours])

            def watched(rows, **options):
                actions, state = predict(rows, **options)
                knows = rows[:, BLOCKS["enemies"]].reshape(len(rows), 8, -1)[:, :, 0].max(axis=1) > 0
                quarter = min(self.game.frames * 4 // MINUTE, 3)
                self.unknown[quarter] += int((~knows).sum()); self.outside[quarter] += int((away[~knows] > self.home.radius).sum())
                for action in np.asarray(actions)[~knows]:
                    self.chosen[next(kind for kind, those in ACTION_KINDS.items() if action in those)] += 1
                self.far = max(self.far, float(away.max()))
                return actions, state

            self.model.predict = watched
            try:
                return super().__call__(ours, theirs)
            finally:
                self.model.predict = predict

    # Goes on where it was stopped
    key = lambda r: tuple(r[k] for k in ("map", "place", "fight", "side", "enemy", "player"))
    done = {key(json.loads(line)) for line in open(out)} if Path(out).exists() else set()
    class Disguised(Watched):
        """Held by the switch, while the model sees the usual mission: to attack the enemies that are visible, or else where they were last."""

        async def decide(self, ours, theirs):
            told, self.game.defended = self.game.defended, None
            try:
                hidden, mission = self.sight.look(self.game.units, self.view.kinds, self.view.terrain)
                inputs, allowed = await self.view.observe(self.game.client, self.game.observation, ours, [mission] * len(ours), self.game.time_left, hidden)
                rows = np.concatenate([inputs[:, : self.known], allowed], axis=1).astype(np.float32)
                actions = self.model.predict(rows, deterministic=True)[0]
                # The same units, seen as defenders, only for the switch
                usual, self.view.missions = self.view.missions, [told] * len(ours)
                as_defenders = inputs.copy()
                as_defenders[:, BLOCKS["mission"]] = self.view._ground(allowed.copy(), self.game.time_left)[1]
                self.view.missions = usual
                said = skills.hold(as_defenders, allowed)
                return self.view.orders(np.where(said >= 0, said, actions))
            finally:
                self.game.defended = told

    game = battle.Game()
    with open(out, "a", buffering=1) as lines:
        for map_name in maps.split(","):
            def begin():
                game.start(Path(f"/maps/{map_name}.SC2Map"))
                policies = {}
                for player in players:
                    name, _, told = player.partition("+")
                    policies[player] = (Disguised if told == "disguised" else Watched)(game, name if name in RULES else f"/models/{name}/model.zip", fog=True, advance=told == "advance", hold=told == "hold")
                return policies, {name: battle.SCRIPTS[name](game.types) for name in ENEMIES if ONLY in (None, name)}

            policies, scripts = begin()
            for number, place in enumerate(p for p in game.places(int(each)) if p.kind != "base"):
                if game.frame > LONGEST: policies, scripts = begin()
                for kind in NAMES:
                    fight, price = FIGHTS[kind], game.types.value
                    for side in (1, 2):
                        for enemy, script in scripts.items():
                            for player, policy in policies.items():
                                if (map_name, place.name, kind, side, enemy, player) in done: continue
                                policy.home = defend(place.ends[side - 1])
                                game.stage(fight.ours, fight.theirs, place, side, SEED + number, fight.enemy_race, fight.upgrades,
                                           defends=player.endswith(("+defend", "+hold", "+disguised")), limit=MINUTE)
                                r = game.fight(policy, script)
                                in_area = {t: u for t, u in game.theirs.items() if math.dist((u.pos.x, u.pos.y), policy.home.place) <= policy.home.radius}
                                lines.write(json.dumps({
                                    "player": player, "enemy": enemy, "fight": kind, "map": map_name, "place": place.name, "side": side, "seed": SEED + number,
                                    **r, "held": bool(game.ours) and not in_area,  # for all players, also those who are told to attack
                                    "met": bool(enemy == "attack-move" or script.awake), "far": policy.far, "unknown": policy.unknown, "outside": policy.outside,
                                    "chosen_unknown": dict(policy.chosen),
                                    "trade": 100 * (trade_value(price, fight.theirs) - trade_value(price, r["theirs_left"])
                                                    - trade_value(price, fight.ours) + trade_value(price, r["ours_left"])) / trade_value(price, fight.ours)}) + "\n")
    game.close()


def mean(values) -> str:
    """With its 95% range."""
    v = np.array(values, float)
    return f"{v.mean():6.1f} ({v.mean() - 1.96 * v.std(ddof=1) / len(v) ** .5:6.1f} to {v.mean() + 1.96 * v.std(ddof=1) / len(v) ** .5:6.1f})"


def table(*files):
    rows = [json.loads(line) for file in files for line in open(file)]
    start = lambda r: (r["fight"], r["map"], r["place"], r["side"], r["seed"])
    for enemy, kind in ((e, k) for e in ENEMIES for k in NAMES):
        print(f"\n{kind}, the enemy {ENEMIES[enemy]}: trade for each 100 of ours, won, held, time up, who stayed away was met, farthest from the place; while no enemy is known: units outside in each quarter of the minute, what the model chose (with +advance the switch then overrules it)")
        by = collections.defaultdict(dict)
        for r in rows:
            if (r["enemy"], r["fight"]) == (enemy, kind): by[r["player"]][start(r)] = r
        for player, played in by.items():
            some = list(played.values()); share = lambda f: f"{np.mean([f(r) for r in some]):4.0%}"
            unknown = np.sum([r["unknown"] for r in some], axis=0); out = np.sum([r["outside"] for r in some], axis=0); chosen = sum((collections.Counter(r["chosen_unknown"]) for r in some), collections.Counter())
            print(f"  {player:20} {len(some):4} {mean([r['trade'] for r in some])}  {share(lambda r: r['won'])} {share(lambda r: r['held'])} {share(lambda r: r['end'] == 'time')} "
                  f"{share(lambda r: r['met'])}  {np.mean([r['far'] for r in some]):5.1f}   {' '.join(f'{a / b:4.0%}' if b else '   -' for a, b in zip(out, unknown))}  "
                  + ", ".join(f"{k} {n / unknown.sum():.0%}" for k, n in chosen.most_common(4)))
        for name in dict.fromkeys(p.partition("+")[0] for p in by):
            for one, other in (("+defend", "+attack"), ("+defend", "+advance"), ("+hold", "+defend"), ("+hold", "+advance"), ("+disguised", "+hold")):
                if name + one in by and name + other in by:
                    a, b = by[name + one], by[name + other]; same = a.keys() & b.keys()
                    print(f"    {name}: {one[1:]} less {other[1:]}, {len(same)} same starts: trade {mean([a[s]['trade'] - b[s]['trade'] for s in same])}")


if __name__ == "__main__":
    if sys.argv[1].startswith("--seed="): SEED = int(sys.argv.pop(1).removeprefix("--seed="))
    if sys.argv[1].startswith("--only="): ONLY = sys.argv.pop(1).removeprefix("--only=")
    {"play": play, "table": table}[sys.argv[1]](*sys.argv[2:])
