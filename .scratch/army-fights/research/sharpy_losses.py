"""How the fights against sharpy go that army/careful loses most, from the replays of sharpy-v1.
In the microdrl image: python -B sharpy_losses.py RESULTS.jsonl ... > fights.jsonl. Leaves out fights in which nobody was hurt."""
import asyncio
import json
import sys
from pathlib import Path

import numpy as np
from sc2.sc2process import SC2Process

sys.path.insert(0, "/app")
import replays
import results

KINDS = {"16 Marine vs 5 Zealot + 3 Stalker", "16 Marine [Combat Shield & Stimpack] vs 40 Zergling [Zergling speed]"}
MARINE, ZEALOT, STALKER, ZERGLING = 48, 73, 74, 105
NAMES = {ZEALOT: "Zealot", STALKER: "Stalker", ZERGLING: "Zergling"}
STIM, RANGE, STEP = 27, 5, 4


def gaps(a, b):
    """Between the edges of all units of a and b."""
    at = [np.array([[u.pos.x, u.pos.y] for u in units]) for units in (a, b)]
    radii = [np.array([u.radius for u in units]) for units in (a, b)]
    return np.linalg.norm(at[0][:, None] - at[1][None], axis=2) - radii[0][:, None] - radii[1][None]


async def look(controller, record, frame):
    """Steps through one fight. Returns what happened in it and the frame it ended at."""
    await replays.step(controller, record["start_frame"] - frame)
    before, contact, seen, deaths, damage, stims, start, touch = {}, None, [], [], {}, [], None, {}
    while (seen_now := await replays.observe(controller)) is not None and seen_now.game_loop <= record["end_frame"]:
        frame = seen_now.game_loop
        units = [u for u in seen_now.raw_data.units if u.owner in (1, 2) and u.unit_type in (MARINE, *NAMES) and u.health > 0]
        ours, theirs = ([u for u in units if u.owner == p] for p in (1, 2))
        now = {u.tag: (u.unit_type, u.health + u.shield, STIM in u.buff_ids, u.owner) for u in units}
        start = start or now
        for tag, (kind, life, stim, owner) in before.items():
            left = now[tag][1] if tag in now else 0
            if tag in now and now[tag][2] and not stim:
                stims.append(frame)
            # a Stimpack costs a Marine 10, which is no hit
            if left < life - (10 if tag in now and now[tag][2] and not stim else 0):
                contact = contact or frame
                if owner == 2:
                    both = {k for k, *_ in now.values()} >= {ZEALOT, STALKER}
                    damage[(kind, both)] = damage.get((kind, both), 0) + life - left
            if tag not in now:
                deaths.append((frame, NAMES.get(kind, "Marine")))
        before = now
        if ours and theirs:
            near, at = gaps(ours, theirs), np.array([[u.pos.x, u.pos.y] for u in ours])
            row = {"frame": frame, "ours": len(ours), "theirs": len(theirs), "in_range": float((near.min(1) <= RANGE).mean()),
                   "beside": float((near <= 0.6).sum(1).mean()), "touched": float((near <= 0.6).any(1).mean()),
                   "stim": float(np.mean([STIM in u.buff_ids for u in ours])), "reload": float(np.mean([u.weapon_cooldown > 0 for u in ours])),
                   "spread": float(np.linalg.norm(at - at.mean(0), axis=1).mean()), "nearest": float(near.min()),
                   "alone": float((np.sort(np.linalg.norm(at[:, None] - at[None], axis=2), 1)[:, 1:4].mean() if len(ours) > 3 else np.nan))}
            shooters = [i for i, u in enumerate(theirs) if u.unit_type == STALKER]
            if shooters:
                row["stalker_gap"] = float(near[:, shooters].min(0).mean())
                row["stalker_in_range"] = float((near[:, shooters].min(0) <= RANGE).mean())
            row["zealots"] = sum(u.unit_type == ZEALOT for u in theirs)
            seen.append(row)
        await replays.step(controller, STEP)
    return {**{k: record[k] for k in ("policy", "fight", "map", "place", "side", "won", "ours_left", "theirs_left")}, "start": record["start_frame"],
            "contact": contact, "deaths": deaths, "damage": [[NAMES[k], both, float(d)] for (k, both), d in damage.items()], "stims": stims, "rows": seen}, frame + STEP


async def main():
    for name in sys.argv[1:]:
        file = Path(name)
        records = [r for r in results.read(file) if r["fight"] in KINDS and r["end"] != "time"]
        async with SC2Process() as controller:
            await replays.start_replay(controller, results.replay_of(records[0], file))
            frame = (await replays.observe(controller)).game_loop
            for record in sorted(records, key=lambda r: r["start_frame"]):
                fight, frame = await look(controller, record, frame)
                print(json.dumps(fight), flush=True)

asyncio.run(main())
