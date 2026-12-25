"""Plays the real game for about a minute: python -m pytest -m game"""
import asyncio
import os
import signal
import time
from pathlib import Path

import numpy as np
import pytest
from sc2.sc2process import SC2Process

import clip
import micro
import train
from curriculum import ALL_LEVELS, UPGRADES
from env import FIGHTS, ReaperEnv
from raids import RAIDS

pytestmark = pytest.mark.game


def test_fights_raids_and_a_replay(tmp_path):
    """Fights, upgrades and raids of every race take turns in one env. Then the replay shows them."""
    upgraded = {level: ALL_LEVELS[level] for level in ("1 marine 4:stim", "fast 2 zergling")}
    kinds = {"zerglings": FIGHTS["zerglings"], **upgraded, **RAIDS, "marine": FIGHTS["marine"]}
    env = ReaperEnv(fights=kinds, in_order=True, upgrades=UPGRADES)
    rng, played, enemies_hurt = np.random.default_rng(0), [], 0
    try:
        for i in range(len(kinds) + 1):  # the first kind once more, after a raid's leftovers are gone
            observation, _ = env.reset(seed=0 if i == 0 else None)
            played.append(env.kind)
            raid = env.kind in RAIDS
            assert observation[list(micro.OWN_INPUTS).index("raid")] == raid
            assert (len([e for e in env.targets if e.unit_type in micro.WORKERS]) == 16) == raid
            for _ in range(60):
                action = micro.ATTACK if rng.random() < 0.7 else rng.integers(env.action_space.n)
                observation, reward, terminated, truncated, info = env.step(action)
                assert observation.shape == (micro.OBS_SIZE,) and np.isfinite([*observation, reward]).all()
                enemies_hurt += len(env.hit)
                if terminated or truncated:
                    assert info["kind"] == env.kind
                    break
        assert played == [*kinds, "zerglings"]
        assert enemies_hurt > 10
        replay = tmp_path / "test.SC2Replay"
        env.save_replay(str(replay))
    finally:
        env.close()

    async def find():
        async with SC2Process() as controller:
            return await clip.find_fights(controller, replay)

    fights, *_ = asyncio.run(find())
    assert fights and all(fight.history for fight in fights)


def test_a_frozen_game_ends_the_run(monkeypatch):
    envs = train.make_envs(1, seed=0)
    try:
        envs.reset()
        games = [p for p in Path("/proc").iterdir() if p.name.isdigit() and b"SC2_x64" in (p / "cmdline").read_bytes()]
        assert games
        for game in games:
            os.kill(int(game.name), signal.SIGSTOP)
        monkeypatch.setattr(train, "GAME_LIMIT", 3)
        start = time.time()
        with pytest.raises(RuntimeError, match="Game 1 of 1 gave no answer for 3 seconds"):
            for _ in range(5):
                envs.step(np.array([micro.ATTACK]))
        assert time.time() - start < 15
    finally:
        envs.close()
        for game in games:
            os.kill(int(game.name), signal.SIGKILL)
