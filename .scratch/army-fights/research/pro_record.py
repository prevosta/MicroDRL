"""Writes down every unit in the fights of replays, every 4 frames, as seen by one player. Runs where the game is.

    python pro_record.py OUT JOBS.json     JOBS: [{"name", "pack" and "file" or "replay", "map" or null, "player", "windows": [[start, end], ..]}]

One .npz for each job: `rows` (a line for each unit and moment, see COLUMNS), `effects` (window, frame, effect, x, y, radius),
`inside` (window, frame, Medivac or Bunker, unit in it) and `types` (JSON: what the game says of each kind of unit). The watched player's units have orders and cooldowns, the others do not. A job whose file
is there already is left out, so a stopped run can go on; a file named `stop` in OUT ends the run before the next game."""
import asyncio
import json
import sys
import time
import zipfile
from functools import partialmethod
from pathlib import Path

import aiohttp
import numpy as np
from loguru import logger
from s2clientprotocol import sc2api_pb2 as sc_pb
from sc2.sc2process import SC2Process

logger.disable("sc2")
aiohttp.ClientSession.ws_connect = partialmethod(aiohttp.ClientSession.ws_connect, max_msg_size=0)
EVERY = 4  # frames
STIMMED = {27, 24}  # the buffs of Marines and Marauders
COLUMNS = ("window frame unit owner type x y z health shield health_max shield_max radius cooldown order order_unit order_x order_y engaged stim "
           "flying cloak energy hallucination").split()


def line(window, frame, u, number) -> tuple:
    order = u.orders[0] if u.orders else None
    place = order.target_world_space_pos if order and order.HasField("target_world_space_pos") else None
    return (window, frame, number(u.tag), u.owner, u.unit_type, u.pos.x, u.pos.y, u.pos.z, u.health, u.shield, u.health_max, u.shield_max, u.radius,
            u.weapon_cooldown, order.ability_id if order else 0, number(order.target_unit_tag) if order else 0, place.x if place else np.nan,
            place.y if place else np.nan, number(u.engaged_target_tag), bool(STIMMED & set(u.buff_ids)), u.is_flying, u.cloak, u.energy, u.is_hallucination)


async def record(controller, job, out):
    ask = lambda **request: controller._execute(**request)
    data = zipfile.ZipFile(job["pack"]).read(job["file"]) if job.get("pack") else Path(job["replay"]).read_bytes()
    request = sc_pb.RequestStartReplay(replay_data=data, observed_player_id=job["player"], disable_fog=True, options=sc_pb.InterfaceOptions(raw=True))
    if job.get("map"):
        request.map_data = Path(job["map"]).read_bytes()
    answer = (await ask(start_replay=request)).start_replay
    if answer.HasField("error"):
        return print("does not open:", job["name"], answer.error_details, flush=True)
    kinds = (await ask(data=sc_pb.RequestData(unit_type_id=True))).data.units
    types = {t.unit_id: {"name": t.name, "minerals": t.mineral_cost, "gas": t.vespene_cost, "food": t.food_required, "speed": t.movement_speed, "armor": t.armor,
                         "building": 8 in t.attributes, "attributes": list(t.attributes), "weapons": [
                             {"at": w.type, "range": w.range, "damage": w.damage, "hits": w.attacks, "period": w.speed} for w in t.weapons]} for t in kinds if t.name}
    numbers, rows, effects, inside, frame, over = {0: 0}, [], [], [], 0, False
    number = lambda tag: numbers.setdefault(tag, len(numbers))
    for window, (start, end) in enumerate(job["windows"]):
        while not over and frame <= end:
            if frame < start:
                await ask(step=sc_pb.RequestStep(count=start - frame))
            answer = (await ask(observation=sc_pb.RequestObservation())).observation
            if over := bool(answer.player_result):
                break
            frame = answer.observation.game_loop
            raw = answer.observation.raw_data
            rows += [line(window, frame, u, number) for u in raw.units if u.owner in (1, 2) and u.build_progress == 1 and u.unit_type in types
                     and (not types[u.unit_type]["building"] or types[u.unit_type]["weapons"])]
            inside += [(window, frame, number(u.tag), number(p.tag)) for u in raw.units for p in u.passengers]
            effects += [(window, frame, e.effect_id, p.x, p.y, e.radius) for e in raw.effects for p in e.pos]
            await ask(step=sc_pb.RequestStep(count=EVERY))
            frame += EVERY
    part = out.with_suffix(".part.npz")  # so that a run stopped here leaves no broken file behind
    np.savez_compressed(part, rows=np.array(rows, np.float32), effects=np.array(effects, np.float32),
                        inside=np.array(inside, np.float32).reshape(-1, 4), types=json.dumps(types), player=job["player"],
                        windows=np.array(job["windows"]))
    part.rename(out)


async def main():
    out, jobs = Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text())
    for job in jobs:
        file = out / f"{job['name']}.npz"
        if file.exists():
            continue
        if (out / "stop").exists():
            return print("stopped before", job["name"], flush=True)
        began = time.time()
        async with SC2Process() as controller:  # a new game for each, so that memory does not grow
            try:
                await record(controller, job, file)
            except Exception as error:
                print("stopped:", job["name"], type(error).__name__, str(error)[:200], flush=True)
        print(job["name"], len(job["windows"]), "windows", round(time.time() - began), "s", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
