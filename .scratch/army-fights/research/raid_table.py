"""What the measurement of the raids says: ../raids.md, "What decides". Written before it was played. Needs no game.

    python FILE [--rule=raid] LINES.jsonl...

All players play the same starts, so the rule and the model are compared start by start. The ranges are 95%, from drawing whole bases
again and again: raids at the same base are alike, so 96 starts at 12 bases tell less than 96 bases would."""
import collections
import json
import sys

import numpy as np



def verdict(lead, rest, refrain, best, top):
    """The first row that fits, from the top. lead: of the rule over the better model in the six raids. rest: the same without `top`, where
    it is farthest ahead. refrain: the rule in those better left alone. Each is a mean and the ends of its range. best: the net value of
    the better model over the six."""
    if lead[0] >= 20 and lead[1] > 0:
        if refrain[0] < -10: return "ROW 1: ahead, but does not turn back. Not taught"
        if rest[1] <= 0: return f"ROW 2: only the kind of raider of {top} can be taught, as without that raid the range is not above 0"
        return "ROW 3: there is something to teach"
    if lead[0] > 0: return "ROW 4: ahead, but by less than 20 or its range reaches 0. Nothing is taught, the raids become a test"
    if best > 0: return "ROW 5: raids work without a lesson, they become a test"
    return "ROW 6: the rule is not good enough"


RULE = next((a[7:] for a in sys.argv[1:] if a.startswith("--rule=")), "raid")
MODELS = "army/solo-7 attack", "army/solo-7+reach raid"
rows = collections.defaultdict(dict)  # by player and raid: the raid from each start
left_out = collections.Counter()
for file in (a for a in sys.argv[1:] if not a.startswith("--")):
    for r in map(json.loads, open(file, encoding="utf8")):
        player = f"{r['policy']} {r['mission']}"
        if r["problem"]: left_out[player, r["raid"], r["problem"]] += 1; continue
        start = r["map"], r["base"], r["way"], r["jump"], r["seed"], round(r["walk"], 2)
        assert start not in rows[player, r["raid"]], f"twice: {player} {r['raid']} {start}"
        rows[player, r["raid"]][start] = r
raids = list(dict.fromkeys(raid for _, raid in rows))
one = lambda raid: next(iter(next(v for (_, q), v in rows.items() if q == raid).values()))
six = [q for q in raids if not one(q)["better_not"] and not one(q)["only_reported"]]
nots = [q for q in raids if one(q)["better_not"]]
players = list(dict.fromkeys(player for player, _ in rows))
for raid in raids:
    assert len({frozenset(rows[p, raid]) for p in players}) == 1, f"not the same starts in {raid}"
bases = sorted({s[:2] for v in rows.values() for s in v})
draws = np.random.default_rng(0).integers(len(bases), size=(4000, len(bases)))


def over(some, value):
    """The mean over these raids, each counting the same, and its range. value: of a raid and a start."""
    total, count = np.zeros((len(some), len(bases))), np.zeros((len(some), len(bases)))
    for i, raid in enumerate(some):
        for start in rows[players[0], raid]:
            j = bases.index(start[:2]); total[i, j] += value(raid, start); count[i, j] += 1
    means = (total[:, draws].sum(axis=2) / np.maximum(count[:, draws].sum(axis=2), 1)).mean(axis=0)
    return (total.sum(axis=1) / count.sum(axis=1)).mean(), *np.percentile(means, (2.5, 97.5))


text = lambda v: f"{v[0]:+.0f} ({v[1]:+.0f} to {v[2]:+.0f})"
net = lambda player: lambda raid, start: rows[player, raid][start]["net_value"]
print("raids for each player:", {p: sum(len(rows[p, q]) for q in raids) for p in players}, "| bases:", len(bases), "| commits:", {r["commit"] for v in rows.values() for r in v.values()})
for what, n in left_out.items(): print("left out:", what, n)
print(f"\n{'net value':24}" + "".join(f"{p.replace('army/', ''):>26}" for p in players))
for raid in raids: print(f"{raid:24}" + "".join(f"{text(over([raid], net(p))):>26}" for p in players))
for name, some in (("THE SIX", six), ("BETTER NOT", nots)): print(f"{name:24}" + "".join(f"{text(over(some, net(p))):>26}" for p in players))
jumping = lambda p, q, j: np.mean([r["net_value"] for s, r in rows[p, q].items() if s[3] == j])
for q in raids:
    if len({s[3] for s in rows[players[0], q]}) == 2: print(f"  {q}: with a jump / without", " | ".join(f"{p.replace('army/', '')} {jumping(p, q, True):+.0f} / {jumping(p, q, False):+.0f}" for p in players))

print("\nWhy: shots at workers when there was a choice; best moment, and what was lost from there to the end; died before / after the help came; seconds of all units at the minerals; never within 8 of a worker; workers killed; got out")
for name, some in (("the six", six), ("better not", nots)):
    for p in players:
        all_ = [r for q in some for r in rows[p, q].values()]; m = lambda f: np.mean([f(r) for r in all_])
        choice = sum((collections.Counter(r["shots_with_choice"]) for r in all_), collections.Counter()); n = sum(choice.values())
        print(f"  {name:10} {p:28} {choice['worker'] / n if n else float('nan'):4.0%} of {n:5}   {m(lambda r: r['best_net_value']):+5.0f} {m(lambda r: r['best_net_value'] - r['net_value']):5.0f}   {m(lambda r: r['lost_before_help']):4.1f} / {m(lambda r: r['lost_after_help']):4.1f}   "
              f"{m(lambda r: r['unit_seconds_near']):5.0f}   {m(lambda r: not r['met_workers']):4.0%}   {m(lambda r: r['workers_killed']):4.1f}   {m(lambda r: sum(r['got_out'].values()) / r['raiders']):4.0%}")

rule = f"{RULE} raid"
if rule in players and all(m in players for m in MODELS):
    best = max(MODELS, key=lambda p: over(six, net(p))[0])
    ahead = lambda raid, start: net(rule)(raid, start) - net(best)(raid, start)
    lead, refrain = over(six, ahead), over(nots, net(rule))
    each = {q: over([q], ahead)[0] for q in six}; top = max(each, key=each.get); rest = over([q for q in six if q != top], ahead)
    print(f"\n{rule} against {best}, the better one over the six: {text(lead)} ahead\n  in each: " + ", ".join(f"{q} {v:+.0f}" for q, v in each.items()))
    kinds = {}
    for q in six: kinds.setdefault(q.split("-")[0], []).append(q)
    print("  by the kind of raider, only reported: " + ", ".join(f"{kind} {text(over(some, ahead))}" for kind, some in kinds.items()))
    print(f"  without {top}, where it is farthest ahead: {text(rest)}\n  better left alone: {text(refrain)}, limit -10")
    print(verdict(lead, rest, refrain, over(six, net(best))[0], top))
