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
from functools import partial
from pathlib import Path

import numpy as np
import torch
from stable_baselines3 import PPO
from stable_baselines3.common.callbacks import BaseCallback, CheckpointCallback
from stable_baselines3.common.env_checker import check_env
from stable_baselines3.common.vec_env import SubprocVecEnv, VecMonitor

import micro
from arena import without_rounds
from curriculum import ALL_LEVELS, RAID_LEVELS, UPGRADES, CurriculumCallback
from env import FIGHTS, HELD_OUT, LADDER_MAP, TRAINING_MAP, ReaperEnv
from raids import FASTER, RAIDS, REAPER_COST, RaidScript


# The longest a game may take for one answer, in seconds. The slowest one measured took 11, to
# start a game next to a training
GAME_LIMIT = 120


class GameFrozen(ConnectionError):
    pass


class Remote:
    """The connection to one game, which fails instead of waiting forever for its answer."""

    def __init__(self, connection, name: str):
        self.connection, self.name = connection, name
        self.send = connection.send

    def recv(self):
        if not self.connection.poll(GAME_LIMIT):
            raise GameFrozen(f"{self.name} gave no answer for {GAME_LIMIT} seconds")
        return self.connection.recv()


class ParallelEnvs(SubprocVecEnv):
    """Ends with an error when a game fails or freezes. The original waits forever then."""

    def __init__(self, env_fns: list, **options):
        super().__init__(env_fns, **options)
        self.remotes = [Remote(r, f"Game {i} of {len(env_fns)}") for i, r in enumerate(self.remotes, 1)]

    def reset(self):
        return self._or_stop(super().reset)

    def step_wait(self):
        return self._or_stop(super().step_wait)

    def env_method(self, *args, **options):
        return self._or_stop(super().env_method, *args, **options)

    def _or_stop(self, method, *args, **options):
        try:
            return method(*args, **options)
        except (EOFError, ConnectionError) as error:
            for process in self.processes:
                process.kill()
            self.closed = True
            frozen = isinstance(error, GameFrozen)
            raise RuntimeError(str(error) if frozen else "A game failed. Its error is printed above") from error


def make_envs(n: int, seed: int, **options) -> VecMonitor:
    envs = ParallelEnvs([partial(ReaperEnv, **options)] * n, start_method="spawn")
    envs = VecMonitor(envs, info_keywords=("is_success", "kind", "health", "workers"))
    envs.seed(seed)
    return envs


def hidden(args) -> dict:
    """The options of ReaperEnv that leave out inputs and actions."""
    return {"hidden_groups": args.without, "hidden_actions": args.without_actions}


class ReplayCallback(BaseCallback):
    """Regularly play test fights, save them as a replay, and keep the best models."""

    def __init__(self, out: Path, every: int, keep: int, keep_best: int, hidden: dict, fights: int = 20):
        super().__init__()
        self.replays, self.best_dir = out / "replays", out / "best"
        self.hidden = hidden  # options of ReaperEnv
        self.every, self.keep, self.keep_best, self.fights = every, keep, keep_best, fights

    def _on_training_start(self):
        self.replays.mkdir(exist_ok=True)
        self.best_dir.mkdir(exist_ok=True)
        # StarCraft II needs this map to open the replays
        (self.replays / f"{TRAINING_MAP}.SC2Map").write_bytes(without_rounds(LADDER_MAP))
        self.scores = self.best_dir / "scores.json"
        self.best = json.loads(self.scores.read_text()) if self.scores.exists() else []
        self.env = make_envs(1, seed=0, in_order=True, **self.hidden)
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
    upgrades = UPGRADES if args.curriculum else None
    fights = FIGHTS | RAIDS if args.raids else FIGHTS
    envs = make_envs(args.envs, args.seed, fights=fights, upgrades=upgrades, **hidden(args))
    try:
        if args.resume:
            model = PPO.load(out / "model.zip", env=envs, device="cpu")
        else:
            model = PPO(
                "MlpPolicy", envs, n_steps=2048 // args.envs, batch_size=256, gamma=0.995, ent_coef=0.01,
                learning_rate=3e-4, seed=args.seed, device="cpu", verbose=1,
            )
        model.hidden_groups = args.without  # saved with the model, for the ladder bot and the videos
        callbacks = [CheckpointCallback(max(20_000 // args.envs, 1), str(out / "checkpoints"))]
        if args.curriculum:
            callbacks.append(CurriculumCallback(out / "curriculum.json", args.resume, args.raids))
        if args.replay_every:
            callbacks.append(ReplayCallback(out, args.replay_every, args.keep_replays, args.keep_best, hidden(args)))
        try:
            model.learn(args.steps, callback=callbacks, reset_num_timesteps=not args.resume)
        finally:
            model.save(out / "model.zip")
            print(f"Saved {out / 'model.zip'}")
    finally:
        envs.close()


def evaluate(args):
    model = PPO.load(Path(args.out) / "model.zip", device="cpu") if "model" in args.policies else None
    rng = np.random.default_rng(args.seed)
    actions = micro.available_actions(args.without_actions)
    policies = {
        "random": lambda obs: rng.integers(len(actions), size=len(obs)),
        "attack": lambda obs: np.full(len(obs), micro.ATTACK),
        "model": lambda obs: model.predict(obs, deterministic=True)[0],
    }
    if args.raids:
        evaluate_raids(args, policies)
        return
    trained = ALL_LEVELS if args.curriculum else FIGHTS
    kinds = [*trained, *HELD_OUT]
    envs = make_envs(
        args.envs, args.seed, fights=trained | HELD_OUT, in_order=True,
        upgrades=UPGRADES if args.curriculum else None, **hidden(args),
    )
    scores = {}
    try:
        for name in args.policies:
            fights = _play(envs, policies[name], args, len(kinds))
            scores[name] = {kind: _summary([f for f in fights if f["kind"] == kind]) for kind in kinds}
            for kind, s in scores[name].items():
                error = 1.96 * math.sqrt(s["wins"] * (1 - s["wins"]) / s["fights"])
                print(
                    f"{name:7} {kind:20} win rate {s['wins']:6.1%} +/- {error:5.1%}  "
                    f"health left {s['health']:4.0%}  "
                    f"reward {s['reward']:+.2f}  fights {s['fights']}{'  (held out)' if kind in HELD_OUT else ''}"
                )
            average = np.mean([scores[name][kind]["wins"] for kind in trained])
            print(f"{name:7} {'average':20} win rate {average:6.1%}  without the held-out fight", flush=True)
    finally:
        envs.close()
    if args.save:
        Path(args.save).write_text(json.dumps(scores, indent=2))


def evaluate_raids(args, policies: dict):
    """Play raids. A raid has no winner, so what it was worth is reported in parts."""
    if set(args.policies) & {"simple", "careful"} and args.without_actions:
        raise ValueError("The scripts of raids need every action")
    policies = policies | {"simple": RaidScript(args.envs), "careful": RaidScript(args.envs, careful=True)}
    kinds = RAID_LEVELS if args.curriculum else RAIDS
    envs = make_envs(args.envs, args.seed, fights=kinds, in_order=True, **hidden(args))
    scores = {}
    try:
        for name in args.policies:
            start = time.time()
            played = _play(envs, policies[name], args, len(kinds))
            scores[name] = {}
            for kind in kinds:
                raids = [f for f in played if f["kind"] == kind]
                killed = np.array([f["workers"] for f in raids])
                alive = np.array([f["health"] > 0 for f in raids])
                net = killed - REAPER_COST * ~alive
                scores[name][kind] = s = {
                    "raids": len(raids),
                    "workers": float(killed.mean()),
                    "reached_goal": float(np.mean([f["is_success"] for f in raids])),
                    "survived": float(alive.mean()),
                    "health": float(np.mean([f["health"] for f in raids])),
                    "net": float(net.mean()),
                    "net_error": float(1.96 * net.std() / math.sqrt(len(raids))),
                    "seconds": float(np.mean([f["episode"]["l"] for f in raids]) * micro.GAME_STEP / FASTER),
                    "reward": float(np.mean([f["episode"]["r"] for f in raids])),
                }
                print(
                    f"{name:7} {kind:26} workers killed {s['workers']:5.2f}  reached goal {s['reached_goal']:4.0%}  "
                    f"survived {s['survived']:4.0%}  "
                    f"health left {s['health']:4.0%}  net {s['net']:+.2f} +/- {s['net_error']:.2f}  "
                    f"{s['seconds']:3.0f} s  reward {s['reward']:+.2f}  raids {s['raids']}", flush=True,
                )
            decisions = sum(f["episode"]["l"] for f in played)
            print(f"{name:7} {decisions / (time.time() - start):.0f} decisions/s", flush=True)
    finally:
        envs.close()
    if args.save:
        Path(args.save).write_text(json.dumps(scores, indent=2))


def _play(envs: VecMonitor, policy, args, kinds: int) -> list[dict]:
    """Play every kind args.episodes times. Returns the info of each fight's or raid's last step."""
    # Every env plays the same number of fights, so quick fights are not over-counted
    per_env = math.ceil(args.episodes / args.envs) * kinds
    envs.seed(args.seed)
    obs = envs.reset()
    results = [[] for _ in range(args.envs)]
    while any(len(r) < per_env for r in results):
        obs, _, dones, infos = envs.step(policy(obs))
        for i in np.flatnonzero(dones):
            if len(results[i]) < per_env:
                results[i].append(infos[i])
    return [info for r in results for info in r]


def _summary(fights: list[dict]) -> dict:
    return {
        "fights": len(fights),
        "wins": float(np.mean([f["is_success"] for f in fights])),
        "decisions": float(np.mean([f["episode"]["l"] for f in fights])),
        "health": float(np.mean([f["health"] for f in fights])),
        "reward": float(np.mean([f["episode"]["r"] for f in fights])),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["check", "train", "eval"])
    parser.add_argument("--envs", type=int, default=2, help="parallel SC2 games")
    parser.add_argument("--steps", type=int, default=500_000, help="training decisions")
    parser.add_argument("--episodes", type=int, default=100, help="fights for check, and of each fight kind for eval")
    parser.add_argument("--out", default="runs/reaper")
    parser.add_argument("--replay-every", type=int, default=25_000, help="decisions between replays, 0 for none")
    parser.add_argument("--keep-replays", type=int, default=20, help="how many recent replays to keep")
    parser.add_argument("--keep-best", type=int, default=10, help="how many all-time best replays and models to keep")
    parser.add_argument("--without", nargs="+", default=[], choices=micro.INPUT_GROUPS, help="input groups to hide")
    parser.add_argument(
        "--without-actions", nargs="+", default=[], choices=micro.ACTION_GROUPS, help="action groups to leave out"
    )
    parser.add_argument(
        "--policies", nargs="+", default=["random", "attack", "model"],
        help="what eval plays; in raids also the scripts simple and careful",
    )
    parser.add_argument("--save", help="file for the eval results, as JSON")
    parser.add_argument(
        "--curriculum", action="store_true", help="train: fights that get harder; eval: test every level of them"
    )
    parser.add_argument(
        "--raids", action="store_true", help="train: raids besides fights; eval: raids instead of fights"
    )
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()
    torch.set_num_threads(4)
    {"check": check, "train": train, "eval": evaluate}[args.command](args)
