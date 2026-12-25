"""Why units retreat, even before contact: how often, how far, and what it is worth. Compares a model with the kiting rule,
and with itself when early retreats are overruled, in the same fights.
Run in the microdrl image with the repository on /app and the maps on /maps: python -B FILE MODEL.zip [seeds per place] [loaded]
loaded: plays only the variants in which units must shoot when they can. Results by fight go to stderr as JSON."""
import sys; sys.path[:0] = ["/app", "/app/tests"]
import json
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np, torch
import army_test, battle
from army_env import Reward, life
from policy import ModelPolicy
from terrain import DIRECTIONS
from test_view_in_game import kite
from view import ATTACK_ENEMY, ATTACK_MOVE, BLOCKS, INPUTS, MOVE_PLACE, N_INPUTS, STEPS

GAMMA = 0.995
FIGHT = "10 Marine vs 20 Zergling"
GAPS = (("within 2", 0.2), ("2 to 5, in range", 0.5), ("5 to 10", 1.0), ("beyond 10", 9.0))
at = {n: i for i, n in enumerate(INPUTS)}
f, seeds = army_test.FIGHTS[FIGHT], int(sys.argv[2]) if len(sys.argv) > 2 else 3
g = battle.Game(); g.start(Path("/maps/PylonAIE_v4.SC2Map"))
places, enemy = [p for p in g.places(8) if p.kind != "base"], battle.AttackMove(g.types)


def away(rows):
    """For every move, how much it leads away from the nearest enemy: 1 straight away, -1 straight to it."""
    x, y = rows[:, at["enemies1.x"]], rows[:, at["enemies1.y"]]
    return -(np.stack([x, y], 1) / np.maximum(np.hypot(x, y), .001)[:, None]) @ DIRECTIONS.T


def sort(rows, actions):
    """retreat: a move at most 45 degrees off straight away. approach: the opposite, or an order to go there."""
    lead = away(rows); step = (actions >= STEPS) & (actions < STEPS + 8)
    lead = lead[np.arange(len(rows)), np.clip(actions - STEPS, 0, 7)]
    return np.where(step & (lead > .7), "retreat", np.where(step & (lead > -.7), "sideways", np.where(step | (actions == MOVE_PLACE), "approach", np.where(actions == 0, "keep", "attack"))))


class Kite:
    def predict(self, rows, deterministic): return np.array(kite(rows[:, :N_INPUTS], rows[:, N_INPUTS:] > 0, None)), None


def play(name, overrule):
    policy = ModelPolicy(g, sys.argv[1]); model = policy.model
    if name == "kiting rule": policy.model = Kite()
    choose, table, fights = policy.model.predict, defaultdict(Counter), []
    now = {}
    def look(rows, **options):
        actions = choose(rows, deterministic=True)[0].copy()
        gap, ready = rows[:, at["enemies1.distance"]], rows[:, at["unit.cooldown"]] <= 0
        kind = sort(rows, actions)
        if "loaded" in overrule:  # the weapon ready and enemies in range: shoot the weakest instead of moving or waiting
            e = rows[:, BLOCKS["enemies"]].reshape(len(rows), 8, -1)
            can = (rows[:, N_INPUTS + ATTACK_ENEMY : N_INPUTS + ATTACK_ENEMY + 8] > 0) & (e[..., 5] <= rows[:, [at["unit.range"]]])
            weakest = np.where(can, e[..., 6], np.inf).argmin(axis=1)
            must = ready & can.any(axis=1) & (kind != "attack")
            actions[must] = ATTACK_ENEMY + weakest[must]
        if "early" in overrule:  # nothing in range and the weapon ready: go on instead of back
            actions[(kind == "retreat") & (gap > .5) & ready] = ATTACK_MOVE
        kind = sort(rows, actions)
        for d, r, k in zip(gap, ready, kind): table[next(n for n, top in GAPS if d <= top), "ready" if r else "reloading"][k] += 1
        if name != "kiting rule" and now["shot"] is None:
            with torch.no_grad(): now["values"].append(float(model.policy.predict_values(torch.as_tensor(rows)).mean()))
        return actions, None
    policy.model.predict = look
    for seed in range(seeds):
        for number, place in enumerate(places):
            for side in (1, 2):
                g.stage(f.ours, f.theirs, place, side, 100 * seed + number); policy.reset(); enemy.reset()
                us, them = dict(g.ours), dict(g.theirs); tags = sorted(us)
                start = {t: np.array((u.pos.x, u.pos.y)) for t, u in us.items()}
                back = np.mean(list(start.values()), 0) - np.mean([(u.pos.x, u.pos.y) for u in them.values()], 0); back /= np.hypot(*back)
                now.update(shot=None, values=[]); r = {"place": place.name, "side": side, "seed": seed}
                total, theirs_total, reward, worth, t = sum(map(life, us.values())), sum(map(life, them.values())), None, [0, 0, 0], 0
                cooldown = {}
                def dealt(): return 1 - sum(map(life, g.theirs.values())) / theirs_total, 1 - sum(map(life, g.ours.values())) / total
                while not g.over:
                    ours, theirs = [g.ours[t_] for t_ in tags if t_ in g.ours], list(g.theirs.values())
                    if now["shot"] is None and any(u.weapon_cooldown > cooldown.get(u.tag, 0) for u in ours):
                        now["shot"] = g.frames
                        r["back"] = float(np.mean([(np.array((u.pos.x, u.pos.y)) - start[u.tag]) @ back for u in ours]))
                    cooldown = {u.tag: u.weapon_cooldown for u in ours}
                    if "death" not in r and len(ours) < len(tags): r["death"], r["dealt"], r["taken"] = g.frames, *dealt()
                    orders = policy(ours, theirs); ways = policy.view.way()
                    if reward is None: reward = Reward(tags, us, them, ways)
                    else: worth[1] += GAMMA ** (t - 1) * reward.closer(ways).mean()
                    g.step(orders + enemy(theirs, ours))
                    worth[0] += GAMMA ** t * reward.step(dict(g.ours), dict(g.theirs)).mean(); t += 1
                if "death" not in r and len(g.ours) < len(tags): r["death"], r["dealt"], r["taken"] = g.frames, *dealt()
                end, value = g.result(), g.types.army_value
                worth[2] = GAMMA ** (t - 1) * reward.end(end["won"], 1 - value(end["theirs_left"]) / value(f.theirs))
                fights.append(r | {"won": end["won"], "left": len(g.ours), "frames": g.frames, "shot": now["shot"], "damage": worth[0], "closer": worth[1], "end": worth[2], "worth": sum(worth), "value": float(np.mean(now["values"])) if now["values"] else None})
    return table, fights


def mean(fights, key): v = [x[key] for x in fights if x.get(key) is not None]; return f"{np.mean(v):.2f} ({len(v)})" if v else "-"


results = {}
variants = (("model", ""), ("kiting rule", ""), ("model, early retreats overruled", "early"))
if "loaded" in sys.argv: variants = (("model, must shoot when loaded", "loaded"), ("model, both overruled", "early loaded"))
for name, overrule in variants:
    table, fights = play(name, overrule); results[name] = fights
    print(f"\n=== {name}: won {np.mean([x['won'] for x in fights]):.0%} of {len(fights)}")
    for (gap, _) in GAPS:
        for state in ("ready", "reloading"):
            c = table[gap, state]; n = sum(c.values())
            if n: print(f"  nearest enemy {gap:18}{state:10}{n:7}  " + "  ".join(f"{k} {c[k] / n:4.0%}" for k in ("retreat", "sideways", "approach", "keep", "attack")))
    for key, what in (("shot", "frame of our first shot"), ("back", "distance retreated by then"), ("death", "frame of our first death"), ("dealt", "share of enemy life gone by then"), ("taken", "share of our life gone by then"), ("frames", "frames in all"), ("left", "units left"), ("value", "what the model expected before the first shot"), ("damage", "reward: damage"), ("closer", "reward: closer"), ("end", "reward: end"), ("worth", "reward in all, seen from the start")):
        print(f"  {what:46}{mean(fights, key)}")
    print(json.dumps({"policy": name, "fights": fights}), file=sys.stderr, flush=True)
if "loaded" in sys.argv: g.close(); sys.exit()
print("\nMore retreat before the first shot, in the model's fights")
m = [x for x in results["model"] if "back" in x]; order = sorted(m, key=lambda x: x["back"])
for part, some in zip(("least", "middle", "most"), np.array_split(np.array(order, dtype=object), 3)):
    print(f"  {part:7} retreated {np.mean([x['back'] for x in some]):5.1f}: won {np.mean([x['won'] for x in some]):.0%} of {len(some)}, units left {np.mean([x['left'] for x in some]):.1f}")
groups = defaultdict(list)
for x in m: groups[x["place"], x["side"]].append(x)
a, b = [], []
for v in groups.values():
    a += list(np.array([x["back"] for x in v]) - np.mean([x["back"] for x in v])); b += list(np.array([x["left"] for x in v]) - np.mean([x["left"] for x in v]))
print(f"  within the same place and side: correlation of retreat with units left {np.corrcoef(a, b)[0, 1]:+.2f} ({len(a)} fights)")
for other in list(results)[1:]:
    pairs = list(zip(results["model"], results[other])); d = np.array([y["worth"] - x["worth"] for x, y in pairs])
    print(f"  {other} against the model, same fights: only it won {sum(y['won'] and not x['won'] for x, y in pairs)}, only the model won {sum(x['won'] and not y['won'] for x, y in pairs)}; reward {d.mean():+.2f} +- {d.std() / len(d) ** .5:.2f}")
g.close()
