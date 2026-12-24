"""Train and evaluate the micro policy with PPO.

python train.py check                        environment sanity check
python train.py train --envs 4 --steps 500000
python train.py eval --envs 4                random vs attack-move vs trained model
"""
import argparse
import json
import math
import shutil
import time
from pathlib import Path

import numpy as np
import torch
from stable_baselines3 import PPO
from stable_baselines3.common.callbacks import BaseCallback, CheckpointCallback
from stable_baselines3.common.env_checker import check_env
from stable_baselines3.common.vec_env import SubprocVecEnv, VecMonitor

import micro
from arena import without_rounds
from env import LADDER_MAP, TRAINING_MAP, ReaperEnv


def make_envs(n: int, seed: int) -> VecMonitor:
    envs = VecMonitor(SubprocVecEnv([ReaperEnv] * n, start_method="spawn"), info_keywords=("is_success",))
    envs.seed(seed)
    return envs


class ReplayCallback(BaseCallback):
    """Regularly play test fights, save them as a replay, and keep the best models."""

    def __init__(self, out: Path, every: int, keep: int, keep_best: int, fights: int = 10):
        super().__init__()
        self.replays, self.best_dir = out / "replays", out / "best"
        self.every, self.keep, self.keep_best, self.fights = every, keep, keep_best, fights

    def _on_training_start(self):
        self.replays.mkdir(exist_ok=True)
        self.best_dir.mkdir(exist_ok=True)
        # StarCraft II needs this map to open the replays
        (self.replays / f"{TRAINING_MAP}.SC2Map").write_bytes(without_rounds(LADDER_MAP))
        self.scores = self.best_dir / "scores.json"
        self.best = json.loads(self.scores.read_text()) if self.scores.exists() else []
        self.env = make_envs(1, seed=0)
        self.next = self.num_timesteps  # play the first test fights right away

    def _on_step(self) -> bool:
        if self.num_timesteps >= self.next:
            self.next += self.every
            self._play()
        return True

    def _play(self):
        # Same starting positions every time, in a new game so the replay holds only these fights
        self.env.seed(1000)
        self.env.set_options({"new_game": True})
        obs = self.env.reset()
        wins, rewards = 0, []
        while len(rewards) < self.fights:
            obs, _, dones, infos = self.env.step(self.model.predict(obs, deterministic=True)[0])
            if dones[0]:
                wins += int(infos[0]["is_success"])
                rewards.append(float(infos[0]["episode"]["r"]))
        reward = sum(rewards) / len(rewards)
        replay = self.replays / f"step_{self.num_timesteps:09d}_won_{wins}_of_{self.fights}.SC2Replay"
        self.env.env_method("save_replay", str(replay))
        for old in sorted(self.replays.glob("step_*.SC2Replay"))[: -self.keep]:
            old.unlink()
        rank = self._rank(replay, wins, reward)
        print(f"Replay {replay.name}  reward {reward:+.2f}{f'  all-time #{rank}' if rank else ''}", flush=True)

    def _rank(self, replay: Path, wins: int, reward: float) -> int | None:
        """Add this result to the all-time best list if it qualifies. Returns its rank."""
        entry = {"name": replay.stem, "wins": wins, "reward": reward}
        # Most wins first, then highest reward
        ranked = sorted([*self.best, entry], key=lambda e: (e["wins"], e["reward"]), reverse=True)
        self.best, dropped = ranked[: self.keep_best], ranked[self.keep_best :]
        if entry in dropped:
            return None
        shutil.copyfile(replay, self.best_dir / replay.name)
        self.model.save(self.best_dir / f"{replay.stem}.zip")
        if self.best[0] is entry:
            self.model.save(self.best_dir / "model.zip")
        self.scores.write_text(json.dumps(self.best, indent=2))
        for old in dropped:
            (self.best_dir / f"{old['name']}.SC2Replay").unlink(missing_ok=True)
            (self.best_dir / f"{old['name']}.zip").unlink(missing_ok=True)
        return self.best.index(entry) + 1

    def _on_training_end(self):
        self.env.close()


def check(args):
    env = ReaperEnv()
    try:
        check_env(env)
        env.action_space.seed(args.seed)
        steps, wins, start = 0, 0, time.time()
        for _ in range(args.episodes):
            env.reset()
            done = False
            while not done:
                _, _, terminated, truncated, info = env.step(env.action_space.sample())
                done = terminated or truncated
                steps += 1
            wins += info["is_success"]
        print(f"OK: {args.episodes} random fights, {wins} wins, {steps / (time.time() - start):.0f} steps/s")
    finally:
        env.close()


def train(args):
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    envs = make_envs(args.envs, args.seed)
    try:
        if args.resume:
            model = PPO.load(out / "model.zip", env=envs, device="cpu")
        else:
            model = PPO(
                "MlpPolicy", envs, n_steps=2048 // args.envs, batch_size=256, gamma=0.995, ent_coef=0.01,
                learning_rate=3e-4, seed=args.seed, device="cpu", verbose=1,
            )
        checkpoints = CheckpointCallback(max(20_000 // args.envs, 1), str(out / "checkpoints"))
        try:
            replays = ReplayCallback(out, args.replay_every, args.keep_replays, args.keep_best)
            model.learn(args.steps, callback=[checkpoints, replays], reset_num_timesteps=not args.resume)
        finally:
            model.save(out / "model.zip")
            print(f"Saved {out / 'model.zip'}")
    finally:
        envs.close()


def evaluate(args):
    model = PPO.load(Path(args.out) / "model.zip", device="cpu")
    rng = np.random.default_rng(args.seed)
    policies = {
        "random": lambda obs: rng.integers(micro.N_ACTIONS, size=len(obs)),
        "attack": lambda obs: np.full(len(obs), micro.ATTACK),
        "model": lambda obs: model.predict(obs, deterministic=True)[0],
    }
    envs = make_envs(args.envs, args.seed)
    # Every env plays the same number of fights, so quick fights are not over-counted
    per_env = math.ceil(args.episodes / args.envs)
    try:
        for name, policy in policies.items():
            envs.seed(args.seed)
            obs = envs.reset()
            results = [[] for _ in range(args.envs)]
            while any(len(r) < per_env for r in results):
                obs, _, dones, infos = envs.step(policy(obs))
                for i in np.flatnonzero(dones):
                    if len(results[i]) < per_env:
                        results[i].append((infos[i]["is_success"], infos[i]["episode"]["r"]))
            wins, rewards = np.array([x for r in results for x in r], dtype=float).T
            error = 1.96 * math.sqrt(wins.mean() * (1 - wins.mean()) / len(wins))
            print(
                f"{name:7} win rate {wins.mean():.1%} +/- {error:.1%}  "
                f"reward {rewards.mean():+.2f}  fights {len(wins)}",
                flush=True,
            )
    finally:
        envs.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["check", "train", "eval"])
    parser.add_argument("--envs", type=int, default=2, help="parallel SC2 games")
    parser.add_argument("--steps", type=int, default=500_000, help="training decisions")
    parser.add_argument("--episodes", type=int, default=200, help="fights for check and eval")
    parser.add_argument("--out", default="runs/reaper")
    parser.add_argument("--replay-every", type=int, default=25_000, help="training steps between replays")
    parser.add_argument("--keep-replays", type=int, default=20, help="how many recent replays to keep")
    parser.add_argument("--keep-best", type=int, default=10, help="how many all-time best replays and models to keep")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()
    torch.set_num_threads(4)
    {"check": check, "train": train, "eval": evaluate}[args.command](args)
