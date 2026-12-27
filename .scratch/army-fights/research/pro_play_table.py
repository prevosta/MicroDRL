"""Tables of what pro_play.py measured, with 95% ranges drawn by game.

    python pro_play_table.py [--by-fight] measures.jsonl [more.jsonl ...]     one block of Markdown tables for each file

A range redraws whole games, since the fights of one game are alike. Below 5 games there is no range, only the number.
With --by-fight it redraws fights: for our tests, where each fight is a new start."""
import collections
import json
import sys

import numpy as np

WORKERS = {"SCV", "Drone", "Probe", "MULE"}
FEWEST_GAMES, DRAWS = 5, 2000
BY_FIGHT = "--by-fight" in sys.argv


def group(r):
    return (r["game"], r["window"]) if BY_FIGHT else r["game"].split("-")[0]  # both players of one game are one game


def value(records, get) -> str:
    """The mean of `get` over records (None is left out), its range, and how many cases and games."""
    sums = collections.defaultdict(lambda: [0.0, 0])
    for r in records:
        if (v := get(r)) is not None:
            entry = sums[group(r)]
            entry[0] += v
            entry[1] += 1
    if not sums:
        return "–"
    table = np.array(list(sums.values()))
    total, count = table.sum(axis=0)
    text = f"{total / count:.2f}"
    if len(table) >= FEWEST_GAMES:
        drawn = table[np.random.default_rng(0).integers(len(table), size=(DRAWS, len(table)))].sum(axis=1)
        low, high = np.percentile(drawn[:, 0] / drawn[:, 1], [2.5, 97.5])
        text += f" ({low:.2f} to {high:.2f})"
    return f"{text}, n={int(count)}/{len(table)}"


def show(title, head, lines):
    if lines:
        print(f"\n### {title}\n\n| {' | '.join(head)} |\n|{' --- |' * len(head)}")
        for cells in lines:
            print(f"| {' | '.join(map(str, cells))} |")


def grouped(records, key, fewest=30):
    groups = collections.defaultdict(list)
    for r in records:
        if (k := key(r)) is not None:
            groups[k].append(r)
    return sorted(((k, g) for k, g in groups.items() if len(g) >= fewest), key=lambda pair: -len(pair[1]))


def targets(shots):
    aimed = [r for r in shots if "target" in r]
    mixed = [r for r in aimed if len(r["in_range"]) > 1]
    choice = lambda name: (lambda r: r[name], lambda r: r["chance_" + name])
    show("Which enemy is shot, two or more kinds in range", ["unit", "weakest", "by chance", "nearest", "by chance", "dearest", "by chance"],
         [[k] + [value(g, f) for name in ("weakest", "nearest", "dearest") for f in choice(name)] for k, g in grouped(mixed, lambda r: r["kind"])])
    pairs = collections.defaultdict(list)
    for r in mixed:
        kinds = sorted(r["in_range"])
        for i, a in enumerate(kinds):
            for b in kinds[i + 1:]:
                if r["target"] in (a, b):
                    pairs[a, b].append(r)
    lines = []
    for (a, b), g in sorted(pairs.items(), key=lambda p: -len(p[1])):
        if len(g) >= 50 and not {a, b} & WORKERS:
            lines.append([f"{a} or {b}", value(g, lambda r: r["target"] == a), value(g, lambda r: r["in_range"][a] / (r["in_range"][a] + r["in_range"][b]))])
    show("Shots at the first of two kinds, when one of the two is shot", ["both in range", "at the first", "by chance"], lines)
    count = lambda r: sum(c for k, c in r["in_range"].items() if k in WORKERS)
    beside = [r for r in aimed if 0 < count(r) < sum(r["in_range"].values())]
    show("Shots at workers, with others in range too", ["unit", "at workers", "by chance"],
         [[k, value(g, lambda r: r["target"] in WORKERS), value(g, lambda r: count(r) / sum(r["in_range"].values()))] for k, g in grouped(beside, lambda r: r["kind"])])
    show("Next shot at the same enemy, when it still lives", ["unit", "share"],
         [[k, value(g, lambda r: r["same_target"])] for k, g in grouped([r for r in aimed if r.get("target_lives")], lambda r: r["kind"])])


def steps(shots):
    def foe(r):
        if "moves" not in r or r["near_building"] or r["sieged"]:
            return None
        return r["kind"], "melee" if r["near_range"] < 1 else "shorter range" if r["near_range"] < r["range"] - 0.5 else "same or longer range"
    head = ["share of the reload moving", "first move after (s)", "back (range units)", "shoots again within 2 reloads", "wait / reload, if so"]
    gets = [lambda r: r["moves"], lambda r: r["first_move"], lambda r: r["back"], lambda r: r.get("soon"), lambda r: r.get("wait")]
    show("After a shot, by nearest enemy", ["unit", "nearest enemy"] + head, [[*k] + [value(g, f) for f in gets] for k, g in grouped(shots, foe)])
    show("Only where the kiting rule steps back: an enemy of shorter range within 2 of hitting", ["unit"] + head,
         [[k] + [value(g, f) for f in gets] for k, g in grouped(shots, lambda r: r["kind"] if r["pressed"] and "moves" in r and not r["sieged"] else None)])

    def apart(r):
        if (k := foe(r)) is None or k[0] not in ("Marine", "Marauder"):
            return None
        return (*k, next((f"below {edge}" for edge in (1, 2, 3, 4, 5) if r["near_gap"] < edge), "5 and more"))
    show("The same by distance to that enemy", ["unit", "nearest enemy", "distance"] + head,
         [[*k] + [value(g, f) for f in gets] for k, g in sorted(grouped(shots, apart), key=lambda p: p[0])])


def main():
    sys.stdout.reconfigure(encoding="utf8")
    for file in [a for a in sys.argv[1:] if a != "--by-fight"]:
        with open(file, encoding="utf8") as lines:
            every = collections.defaultdict(list)
            for line in lines:
                r = json.loads(line)
                every[r["what"]].append(r)
        print(f"\n## {file}: {len({group(r) for g in every.values() for r in g})} {'fights' if BY_FIGHT else 'games'}")
        targets(every["shot"])
        steps(every["shot"])
        went = [("goes back (range units)", lambda r: r["went"]), ("healthy units beside it", lambda r: r["mates_went"]),
                ("in a Medivac after 2 s", lambda r: r["carried"]), ("lives 2 s", lambda r: r["lives_2s"]), ("lives to the end", lambda r: r["lives"]),
                ("shoots again after 2 s, of those alive then", lambda r: r["shot_again"] if r["lives_2s"] else None)]
        show("Hurt units, in the 2 s after falling below a share of health", ["unit", "share"] + [n for n, _ in went],
             [[*k] + [value(g, f) for _, f in went] for k, g in sorted(grouped(every["hurt"], lambda r: (r["kind"], r["share"]), 15), key=lambda p: p[0])])
        show("Stimpack", ["unit", "health before", "nearest enemy within 6", "within 10", "within 14"],
             [[k, value(g, lambda r: r["health"]), *(value(g, lambda r, far=far: r["gap"] is not None and r["gap"] <= far) for far in (6, 10, 14))] for k, g in grouped(every["stim"], lambda r: r["kind"])])
        show("How the infantry stands, once a second", ["enemy splash near", "to the next unit (centres)", "others within 2.2"],
             [[k, value(g, lambda r: r["next"]), value(g, lambda r: r["in_blast"])] for k, g in grouped(every["stand"], lambda r: ", ".join(r["splash"]) or "none")])
        behind = lambda name: value(every["stand"], lambda r: float(np.mean(r[name])) if name in r else None)
        show("Behind the middle of the infantry (range units)", ["Tanks", "Medivacs"], [[behind("SiegeTank"), behind("Medivac")]] if every["stand"] else [])


if __name__ == "__main__":
    main()
