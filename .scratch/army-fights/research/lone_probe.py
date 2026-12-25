"""Does it pay for one Marine to give up the retreat habits of retreat.md alone? Training credits each unit for its own choices,
so a habit that only pays to give up together is hard to unlearn.
Run in the microdrl image with the repository on /app and the maps on /maps: python -B FILE MODEL.zip [seeds per place] [first seed] [reverse]

One Marine of ten is overruled, another one in each fight. Its own reward is compared, exactly as in training: its own half,
the army's half and the end, discounted by 0.995 from the start. Actions are drawn by chance, as in training. The same places,
sides, starts and random numbers with and without. Fights go to stderr as JSON.

Fixed before the first run: 12 seeds, so 576 fights for each arm. "early loaded" decides. The 95% range below zero: a Marine loses by
stopping alone. Above zero: it gains. With zero in it: unclear.

reverse: the other nine play the kiting rule, and the one plays the rule too, or the rule except for early running: with a loaded
weapon and nothing in range it moves away whenever the model, drawn by chance, would. Does it pay to run while the others stand?
Fixed before the first run: 12 seeds. The 95% range above zero: running pays, so standing together is not stable. Below zero: stable. With zero in it: unclear.
The reward is split, so that other values of OWN_PART can be worked out from the same fights.

shared: a unit keeps its own part for damage dealt, and the army shares all damage taken. Fixed before the first run of it: if the
runner's gain in the reverse test has a 95% range all below zero, this reward is better than OWN_PART 0. Otherwise OWN_PART 0.
early: without reverse, only the variant that gives up the early habit.
rule: without reverse, only the variant in which the one does what the kiting rule does whenever its weapon is loaded. Shows how
clearly each reward tells a unit about its own shots: the gain, divided by its spread from fight to fight."""
import sys; sys.path[:0] = ["/app", "/app/tests"]
import json
from pathlib import Path
import numpy as np, torch
import army_env, army_test, battle
from army_env import Reward
from policy import ModelPolicy
from terrain import DIRECTIONS
from test_view_in_game import kite
from view import ATTACK_ENEMY, ATTACK_MOVE, BLOCKS, INPUTS, MOVE_PLACE, N_INPUTS, STEPS

GAMMA, REVERSE = 0.995, "reverse" in sys.argv
at = {n: i for i, n in enumerate(INPUTS)}
f, seeds = army_test.FIGHTS["10 Marine vs 20 Zergling"], int(sys.argv[2]) if len(sys.argv) > 2 else 3
g = battle.Game(); g.start(Path("/maps/PylonAIE_v4.SC2Map"))
places, enemy = [p for p in g.places(8) if p.kind != "base"], battle.AttackMove(g.types)
policy = ModelPolicy(g, sys.argv[1], draw=True); predict = policy.model.predict


def overruled(row, action, habits):
    """What one unit does instead. row: its inputs and possible actions."""
    if row[at["unit.cooldown"]] > 0: return action
    if habits == "rule": return int(kite(row[None, :N_INPUTS], row[None, N_INPUTS:] > 0, None)[0])
    e = row[BLOCKS["enemies"]].reshape(8, -1)
    can = (row[N_INPUTS + ATTACK_ENEMY : N_INPUTS + ATTACK_ENEMY + 8] > 0) & (e[:, 5] <= row[at["unit.range"]])
    step = STEPS <= action < STEPS + 8
    if can.any():  # shoot the weakest instead of moving or waiting
        return ATTACK_ENEMY + int(np.where(can, e[:, 6], np.inf).argmin()) if "loaded" in habits and (step or action in (0, MOVE_PLACE)) else action
    x, y = row[at["enemies1.x"]], row[at["enemies1.y"]]
    back = step and -(np.array([x, y]) / max(np.hypot(x, y), .001)) @ DIRECTIONS[action - STEPS] > .7
    return ATTACK_MOVE if "early" in habits and back else action


PARTS = {"own": (1.0, army_env.TAKEN), "army": (0.0, army_env.TAKEN), "own dealt": (1.0, 0.0), "army dealt": (0.0, 0.0)}


def split(rewards, ours, theirs, who):
    """The reward for damage of one unit, by part, each as if it were all."""
    parts, usual = [], army_env.TAKEN
    for (_, army_env.TAKEN), reward in zip(PARTS.values(), rewards):
        parts.append(float(reward.step(ours, theirs)[who]))
    army_env.TAKEN = usual
    return np.array(parts)


def fight(place, side, seed, habits, who):
    """The reward of our unit number `who`, from the start of the fight."""
    g.stage(f.ours, f.theirs, place, side, seed); policy.reset(); enemy.reset(); torch.manual_seed(1000 * side + seed)
    tags, reward, parts, closer, t, changed = sorted(g.ours), None, np.zeros(len(PARTS)), 0.0, 0, 0
    us, them = dict(g.ours), dict(g.theirs); me = tags[who]
    while not g.over:
        ours, theirs = [g.ours[x] for x in tags if x in g.ours], list(g.theirs.values())
        def look(rows, **options):
            nonlocal changed
            actions = predict(rows, **options)[0].copy(); mine = [i for i, u in enumerate(ours) if u.tag == me]
            for i in () if REVERSE else mine: new = overruled(rows[i], int(actions[i]), habits); changed += new != actions[i]; actions[i] = new
            if REVERSE:
                rule = np.array(kite(rows[:, :N_INPUTS], rows[:, N_INPUTS:] > 0, None))
                for i in mine:
                    if habits == "runs early" and overruled(rows[i], int(actions[i]), "early") != actions[i]: rule[i] = actions[i]; changed += 1
                actions = rule
            return actions, None
        policy.model.predict = look
        orders = policy(ours, theirs); ways = policy.view.way()
        if reward is None: reward = [Reward(tags, us, them, ways, own_part) for own_part, _ in PARTS.values()]
        else: closer += float(GAMMA ** (t - 1) * reward[0].closer(ways)[who])
        g.step(orders + enemy(theirs, ours))
        parts += GAMMA ** t * split(reward, dict(g.ours), dict(g.theirs), who); t += 1
    end, value = g.result(), g.types.army_value
    last = GAMMA ** (t - 1) * Reward.end(end["won"], 1 - value(end["theirs_left"]) / value(f.theirs))
    p, part = army_env.OWN_PART, dict(zip(PARTS, map(float, parts))); total = p * part["own"] + (1 - p) * part["army"] + closer + last
    shared = p * part["own dealt"] + (1 - p) * part["army dealt"] + (part["army"] - part["army dealt"]) + closer + last
    return {"worth": float(total), "shared": float(shared), "army only": float(part["army"] + closer + last), **part, "closer": closer, "end": float(last), "frames": g.frames, "won": bool(end["won"]), "lived": me in g.ours, "changed": int(changed)}


arms, results = ("kite", "runs early") if REVERSE else ("", "rule") if "rule" in sys.argv else ("", "early") if "early" in sys.argv else ("", "early", "loaded", "early loaded"), {}
for seed in range(int(sys.argv[3]) if len(sys.argv) > 3 else 0, seeds):
    # A game of about 1,100 fights ended by itself: a new one for every seed
    g.start(Path("/maps/PylonAIE_v4.SC2Map")); places, enemy = [p for p in g.places(8) if p.kind != "base"], battle.AttackMove(g.types)
    policy = ModelPolicy(g, sys.argv[1], draw=True); predict = policy.model.predict
    for n, place in enumerate(places):
        for side in (1, 2):
            who = (n + side * 5 + seed * 3) % 10
            for arm in arms:
                r = fight(place, side, 100 * seed + n, arm, who); results.setdefault(arm, []).append(r)
                print(json.dumps({"arm": arm, "place": place.name, "side": side, "seed": seed, "who": who} | r), file=sys.stderr, flush=True)
base = np.array([r["worth"] for r in results[arms[0]]])
for arm, some in results.items():
    d = np.array([r["worth"] for r in some]) - base; e = 1.96 * d.std(ddof=1) / len(d) ** .5
    print(f"{arm or 'model':14} {len(some)} fights: its reward {np.mean([r['worth'] for r in some]):.2f}, difference {d.mean():+.3f} (95% from {d.mean() - e:+.3f} to {d.mean() + e:+.3f}); it lived {np.mean([r['lived'] for r in some]):.0%}, fights won {np.mean([r['won'] for r in some]):.0%}, orders changed {np.mean([r['changed'] for r in some]):.1f}")
g.close()
