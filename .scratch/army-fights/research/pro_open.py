"""Does a tournament replay open in the game of its own version, and what does it tell of each unit? In microdrl-4.9.2:

    docker run --rm --init --network none --memory 3g --cpus 2 -v REPO:/app:ro -v PACKS:/packs:ro microdrl-4.9.2
        python -B /app/.scratch/army-fights/research/pro_open.py /packs/2019_HomeStory_Cup_XIX.zip WORD_IN_THE_LABEL PLAYER [--missing]
"""
import asyncio
import collections
import io
import json
import sys
import time
import zipfile
from functools import partialmethod

import aiohttp
import mpyq
from s2clientprotocol import sc2api_pb2 as sc_pb
from loguru import logger
from sc2.sc2process import SC2Process

logger.disable("sc2")

aiohttp.ClientSession.ws_connect = partialmethod(aiohttp.ClientSession.ws_connect, max_msg_size=0)
FIELDS = "pos health shield energy facing weapon_cooldown orders engaged_target_tag buff_ids is_hallucination attack_upgrade_level".split()


def tell(value) -> bool:
    return len(value) > 0 if hasattr(value, "__len__") else bool(value)


async def main():
    pack, word, player = sys.argv[1], (sys.argv[2:3] or ["Clem"])[0], int((sys.argv[3:4] or [1])[0])
    archive = zipfile.ZipFile(pack)
    labels = json.loads(archive.read("processed_mapping.json"))
    # A file that 263 of the 330 replays name is not in the package. The first try is with a replay that does not need it
    missing = bytes.fromhex("8ad5e51b196f7c21d8f6d5a9c469d43ea1c4651cfb36c2e776458e0066f397f8")
    name, data = next((n, d) for n, label in sorted(labels.items(), key=lambda x: x[1]) if word.lower() in label.lower()
                      for d in [archive.read(n)] if (missing in mpyq.MPQArchive(io.BytesIO(d)).read_file("replay.details")) == ("--missing" in sys.argv))
    about = json.loads(mpyq.MPQArchive(io.BytesIO(data)).read_file("replay.gamemetadata.json").decode("utf-8-sig"))
    print(labels[name], about["BaseBuild"], about["GameVersion"], [(p["PlayerID"], p["AssignedRace"], p["Result"]) for p in about["Players"]], flush=True)
    async with SC2Process() as controller:
        ping = (await controller._execute(ping=sc_pb.RequestPing())).ping
        print("game", ping.game_version, ping.base_build, flush=True)
        info = (await controller._execute(replay_info=sc_pb.RequestReplayInfo(replay_data=data))).replay_info
        print("info:", info.map_name, info.local_map_path, "error", info.error, info.error_details, "frames", info.game_duration_loops, flush=True)
        request = sc_pb.RequestStartReplay(replay_data=data, observed_player_id=player, disable_fog=True, options=sc_pb.InterfaceOptions(raw=True))
        answer = (await controller._execute(start_replay=request)).start_replay
        if answer.HasField("error"):
            print("DOES NOT OPEN:", answer)
            return
        print("opens", flush=True)
        types = (await controller._execute(data=sc_pb.RequestData(unit_type_id=True))).data.units
        fighters = {t.unit_id for t in types if t.weapons and t.food_required > 0 and t.name not in ("SCV", "Drone", "Probe")}
        shown = collections.defaultdict(collections.Counter)
        began, filled, count, frame = time.time(), collections.defaultdict(collections.Counter), collections.Counter(), 0
        while frame < info.game_duration_loops:
            response = (await controller._execute(observation=sc_pb.RequestObservation()))
            if response.observation.player_result:
                break
            seen = response.observation.observation
            frame = seen.game_loop
            for unit in seen.raw_data.units:
                if unit.owner in (1, 2) and unit.unit_type in fighters:
                    shown[unit.owner][{1: "in sight", 2: "remembered", 3: "hidden"}.get(unit.display_type, "?")] += 1
                    count[unit.owner] += 1
                    for field in FIELDS:
                        filled[unit.owner][field] += tell(getattr(unit, field))
            await controller._execute(step=sc_pb.RequestStep(count=16))
        print(f"reached frame {frame} of {info.game_duration_loops} in {time.time() - began:.0f} s")
        for owner in (1, 2):
            print(f"player {owner}{' (watched)' if owner == player else ''}, {count[owner]} fighters looked at, {dict(shown[owner])}:",
                  ", ".join(f"{f} {filled[owner][f] / max(count[owner], 1):.0%}" for f in FIELDS))
        await controller._execute(quit=sc_pb.RequestQuit())


if __name__ == "__main__":
    asyncio.run(main())
