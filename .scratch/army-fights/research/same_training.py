"""Does another version of the code train in the same fights? Prints one line per fight of ArmyEnv, to compare between versions.
Run in the microdrl image with that version on /app and the maps on /maps: python -B FILE SEED FIGHTS-TO-PLAY FIGHT [FIGHT ...]

Our units draw possible actions from a fixed seed. A line has how the fight went, how many decisions saw an enemy with Stimpack
active, and one hash over all observations and rewards of the fight."""
import sys; sys.path[:0] = ["/app"]
import hashlib, json
from pathlib import Path
import numpy as np
import army_env, army_test
from view import N_INPUTS

seed, count, *names = sys.argv[1:]
fights = {name: army_test.FIGHTS[name.split(" against ")[0]] for name in names}
seats = max(sum(f.ours.values()) for f in fights.values())
army_env.FIGHTS_PER_GAME = 10  # so that two maps take part
env = army_env.ArmyEnv(fights, [Path(f"/maps/{m}.SC2Map") for m in ("LeyLinesAIE_v3", "PylonAIE_v4")], seats, fog=True)
rng, STIMS = np.random.default_rng(int(seed)), {24, 27}  # the buffs of Marauders and Marines
for number in range(int(count)):
    now, seen, over, stims = env.reset(seed=int(seed) if number == 0 else None)[0], hashlib.sha256(), False, 0
    while not over:
        seen.update(now.tobytes())
        allowed = now[:, N_INPUTS:] > 0.5
        actions = np.where(allowed.any(axis=1), (rng.random(allowed.shape) * allowed).argmax(axis=1), 0)
        now, rewards, over, _, info = env.step(actions); seen.update(rewards.tobytes())
        stims += any(STIMS & set(u.buff_ids) for u in env.game.theirs.values())
    print(json.dumps([env.kind, info["map"], info["place"], info["side"], info["won"], info["frames"], info["ours_value_left"],
                      info["theirs_value_left"], stims, seen.hexdigest()]), flush=True)
env.close()
