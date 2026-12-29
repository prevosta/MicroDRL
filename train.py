"""Train one policy that commands each unit of an army, in fights on real maps.

    python train.py first --fights "10 Marine vs 20 Zergling"
    python train.py first --resume --decisions 6000000              train the same run for longer
    python train.py second --from runs/army/first/model.zip --fights "10 Marine vs 4 Zealot + 1 Stalker"
    python train.py third --fights "10 Marine vs 10 Marine" "10 Marine vs 10 Marine against focus-fire"

The enemy attack-moves. A fight named with "against" and another script of army_test.py is a fight of its own, also in
--teach and --copy-fights, and is tested against that script.

A run is a folder in runs/army: run.json and end.json say how it began and ended, fights.jsonl has a line per fight,
updates.jsonl one per update, log.txt what is printed. model.zip is the newest model. Snapshots play the goal 1 test on
the trained fights during the training. A policy swings from one snapshot to the next, so result.json holds the average
over the last five, and the lowest and highest of them. The final model plays three times as many fights, once with its
most likely actions and once with drawn ones. The last five snapshots also play the fights of the first trainings that
this run did not train on. `docker stop -t 60 microdrl-training` ends a run early and saves it.
"""
import argparse
import json
import signal
import subprocess
import sys
import time
from collections import Counter, deque
from datetime import datetime, timezone
from functools import partial
from pathlib import Path

from army_test import (
    FIGHTS, FIRST, HELD_OUT_MAPS, MAPS, ROOT, SCRIPTS, fight_and_opponent, fight_in_training, name_in_training,
)
from ladder_test import git
from raid_test import RAIDS

CONTAINER = "microdrl-training"
TRAINING_MAPS = [name for name in MAPS if name not in HELD_OUT_MAPS]
SETTINGS = {
    "n_steps": 256, "batch_size": 1024, "n_epochs": 6, "gamma": 0.995, "gae_lambda": 0.95, "ent_coef": 0.01,
    "learning_rate": 3e-4, "target_kl": 0.03,
}
NETWORK = [256, 256]
RECENT = 200  # fights over which the win rate counts
OWN_PART = 0.5  # as in army_env.py, which needs the game's libraries
UPDATE_KEYS = ("approx_kl", "clip_fraction", "value_loss", "explained_variance", "learning_rate")
LAST = 5  # snapshots whose average is the result of a run
GB_PER_GAME, GB_FOR_LEARNING = 1.6, 2.0
GB_FOR_RAIDS = 2.8  # of the game that plays them, with its second StarCraft II


def now() -> str:
    return f"{datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ}"


# Runs in the container


def learn(options):
    import torch
    from stable_baselines3 import PPO

    from army_env import ArmyEnv
    import offers
    from missions import known_to
    from parallel_games import ParallelGames
    from policy import PossibleActions, take_over
    from seats import SeatRows, make_policy
    from view import N_INPUTS

    def stop(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, stop)
    out = Path("/run")
    fights = {name: FIGHTS[fight_and_opponent(name)[0]] for name in options.fights}
    raids = {name: RAIDS[name] for name in options.raids or ()}
    seats = max(sum(f.ours.values()) for f in (*fights.values(), *raids.values()))
    maps = [Path(f"/maps/{name}.SC2Map") for name in options.maps]
    # Forked processes share the memory of the libraries. PyTorch must not have started its threads before
    makers = [partial(ArmyEnv, fights, maps, seats, number=n, fog=options.fog, own_part=options.own_part,
                      game_heals=options.game_heals)
              for n in range(options.games)]
    if raids:
        from raid_env import RaidEnv

        makers.append(partial(RaidEnv, raids, maps, seats))  # the last one: lessons.py counts on it
    games = ParallelGames(makers, start_method="fork")
    torch.set_num_threads(options.threads)
    reason = "done"
    model = None
    try:
        if unknown := set(options.new_abilities or ()) - set(offers.NAMES):
            raise ValueError(f"no abilities: {sorted(unknown)}. There are {offers.NAMES}")
        # A run that goes on must not repeat its first fights
        done = json.loads((out / "end.json").read_text())["decisions"] if options.resume and (
            out / "end.json").exists() else 0
        games.seed(options.seed + done)
        rows = SeatRows(games, seats)
        (out / "end.json").unlink(missing_ok=True)
        marks = {"mark_weakest": options.mark_weakest}
        network = {"net_arch": NETWORK, "features_extractor_kwargs": marks}
        start = out / "model.zip" if options.resume else Path("/from.zip") if options.start else None
        if start:
            old = PPO.load(start, device="cpu")
            sees = old.policy.features_extractor
            if sees.inputs == N_INPUTS and sees.mark_weakest >= options.mark_weakest:
                model = PPO.load(start, env=rows, device="cpu")
                model.rollout_buffer.rows = rows
            else:  # it knows less than a model of today
                marks["mark_weakest"] = sees.mark_weakest or options.mark_weakest
                model = make_policy(rows, PossibleActions, policy_kwargs=network, seed=options.seed, **SETTINGS)
                take_over(model.policy, old.policy)
                model.decisions = old.decisions
            model.set_random_seed(options.seed + done)
        else:
            model = make_policy(rows, PossibleActions, policy_kwargs=network, seed=options.seed, **SETTINGS)
        model.ent_coef = options.entropy
        # Only the abilities that a model was taught are offered to it. Lessons add those that their rules use
        model.abilities = sorted(offers.of(old, start)) if start else []
        model.missions = list(known_to(old if start else model))
        if not options.resume:
            model.decisions = 0
        if (options.copy or options.teach) and not options.resume:
            from lessons import give_lessons

            rule, only, weight = options.copy, tuple(options.copy_fights or ()), options.copy_weight
            if options.teach:
                rule, only, weight = zip(*((name, fights, float(count)) for name, count, *fights in options.teach))
            report = give_lessons(model, rule, options.lesson_fights, options.lessons, options.seed, only, weight,
                                  options.copy_epochs, options.keep_share, _another(options.hold_like, offers, PPO.load),
                                  (tuple(raids), options.lesson_raids))
            (out / "lessons.json").write_text(json.dumps(report, indent=2))
        if model.decisions < options.decisions:
            model.abilities = sorted({*model.abilities, *(options.new_abilities or ())})
            rows.abilities = model.abilities
            progress = _progress(out, options, seats)
            model.learn(10**12, callback=progress, reset_num_timesteps=not options.resume)
        if options.snapshots:
            _save_snapshot(model, out)
    except KeyboardInterrupt:
        reason = "stopped"
    except Exception as error:
        reason = f"{type(error).__name__}: {error}"[:300]
        raise
    finally:
        if model:
            _save(model, out / "model.zip")
        decisions = model.decisions if model else 0
        (out / "end.json").write_text(json.dumps({"at": now(), "decisions": decisions, "reason": reason}))
        if model:
            print("Knows these abilities:", ", ".join(model.abilities) or "none", flush=True)
        print(f"Ended after {decisions:,} decisions: {reason}", flush=True)
        games.close()


def _another(hold_like: list[str] | None, offers, load) -> tuple:
    """The model that some fights are held like, and these fights."""
    if not hold_like:
        return None, ()
    model = load("/like.zip", device="cpu")
    model.abilities = offers.of(model, Path("/like.zip"))
    return model, tuple(hold_like[1:])


HEALERS = {"heal", "step-back-heal", "step-back-boost", "step-back-carry", "step-back-medivac"}  # rules that use it


def _check_teaching(parser, options):
    if options.copy or not options.start:
        parser.error("--teach corrects a model of --from, and takes the place of --copy")
    if min(map(len, options.teach)) < 3:
        parser.error("--teach needs a rule, a weight and at least one fight")
    for name, count, *fights in options.teach:
        if name not in ("aim", "between", "approach", "stim", "no-stim", "kiting", "kiting-stim", "step-back", "melee", "trade",
                        "siege", "lock-on", "step-back-siege", "step-back-lock",
                        "heal", "repair", "step-back-heal", "step-back-repair",
                        "boost", "carry", "step-back-boost", "step-back-carry", "step-back-medivac",
                        "mine", "ghost", "step-back-mine", "step-back-ghost",
                        "advance", "step-back-advance", "tanks-siege", "tanks-step-back", "medivacs-wait", "raid", "stay", "like"):
            parser.error(f"--teach: unknown rule {name}")
        if not count.replace(".", "", 1).isdigit() or not float(count):
            parser.error(f"--teach {name}: {count} is no weight")
        if not set(fights) <= {*options.fights, *(options.raids or ())}:
            parser.error(f"--teach {name}: its fights must be among --fights and --raids")
        if name == "raid" and not set(fights) <= set(RAIDS) or name not in ("raid", "stay", "like") and set(fights) & set(RAIDS):
            parser.error(f"--teach {name}: only raid, stay and like are for raids, and raid is only for them")
    rules = {name for name, *_ in options.teach}
    if options.game_heals and rules & HEALERS:
        parser.error("--game-heals: the game would heal where a rule is to do it")
    if "medivacs-wait" in rules and not options.game_heals:
        parser.error("--teach medivacs-wait needs --game-heals, or nobody is healed where they stand still")
    if not 0 < options.keep_share <= 1:
        parser.error("--keep-share is above 0 and at most 1")
    if options.hold_like:
        model, *fights = options.hold_like
        like = {f for name, _, *taught in options.teach for f in taught if name == "like"}
        if not (fights or like) or not options.inside and not Path(model).is_file():
            parser.error("--hold-like needs the file of a model and at least one fight, here or with --teach like")
        # Rules for Tanks or Medivacs leave the other units to the model that holds the fight
        alone = {f for name, _, *taught in options.teach for f in taught if not name.startswith(("tanks-", "medivacs-"))}
        if not set(fights) <= {*options.fights, *(options.raids or ())} - alone:
            parser.error("--hold-like: its fights must be among --fights and --raids, and only rules for Tanks or Medivacs may teach them")
    elif any(name == "like" for name, *_ in options.teach):
        parser.error("--teach like needs the model of --hold-like")


def _check_raids(parser, options):
    if options.resume or not options.teach or options.decisions:
        parser.error("--raids goes with --teach and --decisions 0, in a new run: a raid has no reward yet")
    if held_out := [name for name in options.raids if RAIDS[name].held_out]:
        parser.error(f"never trained on: {held_out}")
    if options.lesson_raids < 1:
        parser.error("--raids needs --lesson-raids")


def rate_at(decisions: int, options) -> float:
    """The learning rate: constant, or falling in a straight line to a tenth from a part of the run on."""
    part = decisions / options.decisions
    fallen = 0.0 if options.fall_from is None else min(max((part - options.fall_from) / (1 - options.fall_from), 0), 1)
    return options.rate * (1 - 0.9 * fallen)


def _save(model, path: Path):
    """The file is whole at every moment, also for those who read it during the training."""
    temporary = path.with_name(f"new-{path.name}")
    model.save(temporary)
    temporary.replace(path)


def _save_snapshot(model, out: Path):
    (out / "snapshots").mkdir(exist_ok=True)
    _save(model, out / "snapshots" / f"{model.decisions:010}.zip")


def _progress(out: Path, options, seats: int):
    from stable_baselines3.common.callbacks import BaseCallback

    class Progress(BaseCallback):
        """Counts decisions, writes down every fight, and saves models."""

        def _on_training_start(self):
            self.recent, self.picked = deque(maxlen=RECENT), Counter()
            self.since = time.time(), self.model.decisions
            self.every = max(options.decisions // options.snapshots, 1) if options.snapshots else None

        def _on_step(self) -> bool:
            self.model.decisions += int(self.locals["obs_tensor"].any(dim=1).sum())
            for info in self.locals["infos"]:
                if "episode" in info:
                    self._fight(info)
            return self.model.decisions < options.decisions

        def _fight(self, info: dict):
            keys = ("fight", "map", "place", "side", "won", "end", "frames", "ours_value", "theirs_value",
                    "ours_value_left", "theirs_value_left", "picked")
            line = {"at": now(), "decisions": self.model.decisions, "reward": round(info["episode"]["r"], 3)}
            with open(out / "fights.jsonl", "a", encoding="utf8") as file:
                file.write(json.dumps(line | {key: info[key] for key in keys}) + "\n")
            self.recent.append(info)
            self.picked.update(info["picked"])

        def _update(self):
            """Writes down how the last update went. The entropy says how much the policy still tries: 0 is nothing."""
            told = self.model.logger.name_to_value
            if "train/entropy_loss" in told:
                line = {"decisions": self.model.decisions, "entropy": -told["train/entropy_loss"]}
                line |= {key: told[f"train/{key}"] for key in UPDATE_KEYS}
                with open(out / "updates.jsonl", "a", encoding="utf8") as file:
                    file.write(json.dumps({key: round(float(n), 6) for key, n in line.items()}) + "\n")

        def _on_rollout_end(self):
            rate = rate_at(self.model.decisions, options)
            self.model.lr_schedule = lambda _, rate=rate: rate  # for the update that follows
            (then, decisions), self.since = self.since, (time.time(), self.model.decisions)
            speed = (self.model.decisions - decisions) / max(time.time() - then, 1e-9)
            _save(self.model, out / "model.zip")
            self._update()
            if self.every and self.model.decisions // self.every > decisions // self.every:
                _save_snapshot(self.model, out)
            if not self.recent:
                return
            wins = sum(f["won"] for f in self.recent) / len(self.recent)
            ours, theirs = (
                sum(f[f"{side}_value_left"] / f[f"{side}_value"] for f in self.recent) / len(self.recent)
                for side in ("ours", "theirs")
            )
            length = sum(f["decisions"] for f in self.recent) / len(self.recent)
            total = max(self.picked.total(), 1)
            shares = ", ".join(f"{kind} {count / total:.0%}" for kind, count in self.picked.most_common() if count)
            self.picked.clear()
            print(f"{self.model.decisions:11,} decisions, {speed:5,.0f}/s | latest {len(self.recent)} fights: "
                  f"won {wins:.0%}, left {ours:.0%} : {theirs:.0%}, {length:.0f} decisions long | {shares}", flush=True)

    return Progress()


# Runs outside


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("name", help="of the run, a folder in runs/army")
    parser.add_argument("--fights", nargs="+", type=fight_in_training, metavar="FIGHT", help="from army_test.py, "
                        "where one can also be 'FIGHT against SCRIPT'")
    parser.add_argument("--decisions", type=int, default=5_000_000, help="when to end. Each unit's choice is one")
    parser.add_argument("--games", type=int, default=6, help="played at the same time")
    parser.add_argument("--threads", type=int, default=8, help="for learning")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--variant", help="name shared by runs that differ only in their seed. Default: the run's name")
    parser.add_argument("--from", dest="start", type=Path, help="model to start from")
    parser.add_argument("--rate", type=float, default=SETTINGS["learning_rate"], help="learning rate. Default: 3e-4")
    parser.add_argument("--entropy", type=float, default=SETTINGS["ent_coef"],
                        help="reward for staying undecided between orders. Default: 0.01")
    parser.add_argument("--fall-from", type=float, metavar="PART", help="let the learning rate fall to a tenth, from "
                        "this part of the run (0 to below 1) to its end. Default: constant")
    parser.add_argument("--fog", action="store_true", help="hide from the units the enemies that they could not "
                        "see in a real game, in training and in its tests")
    parser.add_argument("--own-part", type=float, help="share of the reward for damage that is for what a unit did "
                        "itself, from 0 to 1. The rest is for the whole army. Default: 0.5")
    parser.add_argument("--copy", choices=["kiting", "aim", "kiting-stim"],
                        help="first teach a policy to play like this rule. With "
                        "--decisions 0 it learns nothing else. aim: only which enemy to shoot, for a model of --from")
    parser.add_argument("--copy-fights", nargs="+", type=fight_in_training, metavar="FIGHT",
                        help="the rule teaches the model of --from only in these fights. In the others it learns to "
                        "stay as it is")
    parser.add_argument("--teach", nargs="+", action="append", metavar=("RULE WEIGHT FIGHT", "FIGHT"),
                        help="instead of --copy, once for each rule: aim, between, approach, stim, no-stim, "
                        "kiting or kiting-stim, how much its decisions count, and the fights in which it teaches the "
                        "model of --from. stay: "
                        "the model as it was, to hold a fight with more weight. like: the model of --hold-like, "
                        "of which all decisions are learned from then. tanks-siege, tanks-step-back: only what Siege Tanks do. "
                        "medivacs-wait: only how Medivacs move while the game heals. "
                        "Of several rules for a fight, the first with an opinion on a unit teaches it")
    parser.add_argument("--hold-like", nargs="+", metavar=("MODEL FIGHT", "FIGHT"), help="with --teach: the fights that "
                        "are held as this model plays them, and not as the model of --from does")
    parser.add_argument("--keep-share", type=float, default=1, help="share of the decisions that only keep the model "
                        "as it was which a lesson uses. They count more for it. Less than 1 saves memory")
    parser.add_argument("--mark-weakest", action="store_true", help="the network also gets a mark on the weakest enemy "
                        "in range. A model of --from without it gets it, and first plays as before")
    parser.add_argument("--copy-weight", type=float, default=1, help="how much a decision of the rule counts in the "
                        "lessons, next to one that only keeps the model as it was")
    parser.add_argument("--copy-epochs", type=int, default=10, help="how often each lesson is gone through")
    parser.add_argument("--lessons", type=int, default=1, help="the rule plays the first, the pupil itself the others")
    parser.add_argument("--lesson-fights", type=int, default=300)
    parser.add_argument("--raids", nargs="+", choices=RAIDS, metavar="RAID", help="with --teach: one more game plays these raids of "
                        "raid_test.py beside the fights, on other bases than the test. They can be named in --teach and --hold-like. "
                        "A model that was not taught raids holds what it does when told to attack there")
    parser.add_argument("--lesson-raids", type=int, default=50, help="how many raids each lesson has")
    parser.add_argument("--new-abilities", nargs="+", metavar="NAME", help="from abilities.py, which a training with "
                        "rewards may try besides those that the model was taught. Lessons add what their rules use")
    parser.add_argument("--game-heals", action="store_true", help="Medivacs heal by themselves, as in tests for a model that was "
                        "not taught to heal")
    parser.add_argument("--quick", action="store_true", help="skip the tests after the training")
    parser.add_argument("--resume", action="store_true", help="go on with this run, with the fights it had")
    parser.add_argument("--snapshots", type=int, default=10, help="how many to save and test")
    parser.add_argument("--runs", type=Path, default=ROOT / "runs", help="folder for runs and test results")
    parser.add_argument("--map-folder", type=Path, default=ROOT / "maps")
    parser.add_argument("--image", default="microdrl", help="Docker image to train in")
    parser.add_argument("--inside", action="store_true", help=argparse.SUPPRESS)
    options = parser.parse_args()
    options.maps = TRAINING_MAPS
    options.own_part = OWN_PART if options.own_part is None else options.own_part
    if options.inside:
        learn(options)
        return

    out = (options.runs / "army" / options.name).resolve()
    if options.resume:
        run = json.loads((out / "run.json").read_text())
        options.fights, options.fog = run["fights"], run.get("fog", False)
        options.own_part = run.get("own_part", OWN_PART)
        options.game_heals = run.get("game_heals", False)
        options.rate = run["settings"]["learning_rate"]
        options.entropy = run["settings"]["ent_coef"]
    elif out.exists():
        parser.error(f"{out} exists. Use --resume to go on with it, or another name")
    elif not options.fights:
        parser.error("--fights is needed")
    if bool(options.copy and options.start) != bool(options.copy_fights):
        parser.error("--copy-fights says where the rule teaches a model that --from names. All three go together")
    if options.hold_like and not options.teach:
        parser.error("--hold-like goes with --teach")
    if options.teach:
        _check_teaching(parser, options)
    if options.raids:
        _check_raids(parser, options)
    if options.new_abilities and not options.decisions:
        parser.error("--new-abilities is for a training with rewards. Without one the model would get them untaught")
    if options.copy == "aim" and not options.start:
        parser.error("--copy aim says nothing about moving, so it can only correct a model of --from")
    if not set(options.copy_fights or ()) <= set(options.fights):
        parser.error("--copy-fights must be among --fights")
    if options.fall_from is not None and (options.resume or not 0 <= options.fall_from < 1):
        parser.error("--fall-from is a part of a whole new run, from 0 to below 1")
    if options.start and not options.start.is_file():
        parser.error(f"no file {options.start}")
    held_out = [name for name in options.fights if FIGHTS[fight_and_opponent(name)[0]].held_out]
    if held_out:
        parser.error(f"never trained on: {held_out}")
    out.mkdir(parents=True, exist_ok=True)
    if not options.resume:
        others = {name: script for name in options.fights if (script := fight_and_opponent(name)[1]) != SCRIPTS[0]}
        (out / "run.json").write_text(json.dumps({
            "run": f"army/{options.name}", "at": now(),
            "commit": git("rev-parse", "--short", "HEAD") + "+" * bool(git("status", "--porcelain")),
            "seed": options.seed, "decisions_planned": options.decisions, "fights": options.fights,
            "maps": options.maps, "fog": options.fog, "own_part": options.own_part,
            "copy": options.copy, "copy_fights": options.copy_fights, "teach": options.teach,
            "keep_share": options.keep_share, "hold_like": options.hold_like,
            **({"raids": options.raids, "lesson_raids": options.lesson_raids} if options.raids else {}),
            "new_abilities": options.new_abilities, "game_heals": options.game_heals,
            "mark_weakest": options.mark_weakest, "copy_weight": options.copy_weight,
            "copy_epochs": options.copy_epochs,
            "opponent": SCRIPTS[0], **({"opponents": others} if others else {}),  # in the other fights
            "variant": options.variant or options.name,
            "from": options.start.as_posix() if options.start else None,
            "settings": SETTINGS | {
                "learning_rate": options.rate, "ent_coef": options.entropy, "network": NETWORK, "games": options.games,
                "fall_from": options.fall_from,
            },
        }, indent=2))

    memory = options.games * GB_PER_GAME + GB_FOR_LEARNING + GB_FOR_RAIDS * bool(options.raids)
    command = ["docker", "run", "-d", "--rm", "--init", "--name", CONTAINER, "--network", "none"]
    command += ["--memory", f"{memory:.1f}g"]
    for folder, target in ((ROOT, "/app:ro"), (options.map_folder, "/maps:ro"), (out, "/run")):
        command += ["-v", f"{folder.resolve()}:{target}"]
    command += ["-v", f"{options.start.resolve()}:/from.zip:ro"] if options.start else []
    command += ["-v", f"{Path(options.hold_like[0]).resolve()}:/like.zip:ro"] if options.hold_like else []
    # exec, so that a request to stop reaches Python
    command += [options.image, "sh", "-c", 'exec python -B train.py "$@" >> /run/log.txt 2>&1', "train"]
    command += [options.name, "--inside"]
    for option in (
        "decisions", "games", "threads", "seed", "snapshots", "rate", "entropy", "own_part", "lessons", "lesson_fights",
        "copy_weight", "copy_epochs", "keep_share",
    ):
        command += [f"--{option.replace('_', '-')}", str(getattr(options, option))]
    command += ["--fall-from", str(options.fall_from)] if options.fall_from is not None else []
    command += ["--fights", *options.fights] + ["--resume"] * options.resume + ["--fog"] * options.fog
    command += ["--copy", options.copy] if options.copy else []
    for teaching in options.teach or []:
        command += ["--teach", *teaching]
    command += ["--hold-like", *options.hold_like] if options.hold_like else []
    command += ["--raids", *options.raids, "--lesson-raids", str(options.lesson_raids)] if options.raids else []
    command += ["--new-abilities", *options.new_abilities] if options.new_abilities else []
    command += ["--game-heals"] if options.game_heals else []
    command += ["--mark-weakest"] if options.mark_weakest else []
    command += ["--copy-fights", *options.copy_fights] if options.copy_fights else []
    command += ["--from", "/from.zip"] if options.start else []
    tests, policy = options.runs / "tests/army-fights", f"army/{options.name}" + "+fog" * options.fog
    tested = set((out / "snapshots").glob("[0-9]*.zip"))
    subprocess.run(command, check=True, stdout=subprocess.DEVNULL)
    print(f"Training in {out}", flush=True)
    while _runs() | _test_new(out, tested, options):
        time.sleep(10)
    end = json.loads((out / "end.json").read_text()) if (out / "end.json").exists() else {"reason": "no reason given"}
    print(f"The training ended: {end}")
    if end["reason"] == "done" and options.snapshots and not options.quick:
        print("Testing the final model, with its most likely actions and with drawn ones", flush=True)
        for more in ([], ["--draw"]):
            _test(out, out / "model.zip", options, options.fights, "--repeat", "3", *more)
        print("Testing the last snapshots on fights they did not train on", flush=True)
        for snapshot, fights in untrained(out, options.fights, records(tests, policy)):
            _test(out, snapshot, options, fights, "--decisions", str(int(snapshot.stem)))
    result = average_of_last(records(tests, policy), options.fights)
    if result:
        (out / "result.json").write_text(json.dumps(result, indent=2))
        print(f"Average of the last snapshots: {json.dumps(result)}")
    sys.exit(end["reason"] not in ("done", "stopped"))


def records(folder: Path, policy: str) -> list[dict]:
    """Every fight that the snapshots of a run played in the goal 1 test, named as in a training."""
    lines = (line for path in sorted(folder.glob("*.jsonl")) for line in path.read_text("utf8").splitlines())
    fights = (json.loads(line) for line in lines if f'"{policy}"' in line)
    return [f | {"fight": name_in_training(f["fight"], f["opponent"])} for f in fights
            if f["policy"] == policy and f.get("decisions") is not None and not f["problem"]]


def untrained(out: Path, trained: list[str], played: list[dict]) -> list[tuple[Path, list[str]]]:
    """The last snapshots, each with the fights that it neither trained on nor played yet."""
    done = {(f["decisions"], f["fight"]) for f in played}
    todo = [
        (path, [name for name in FIRST if name not in trained and (int(path.stem), name) not in done])
        for path in sorted((out / "snapshots").glob("[0-9]*.zip"))[-LAST:]
    ]
    return [(path, fights) for path, fights in todo if fights]


def average_of_last(fights: list[dict], trained: list[str]) -> dict:
    """By fight: the share won by each of the last snapshots, their average, and the lowest and highest."""
    result = {}
    for name in sorted({f["fight"] for f in fights}):
        won = {}
        for f in fights:
            if f["fight"] == name:
                won.setdefault(f["decisions"], []).append(f["won"])
        shares = {n: round(sum(won[n]) / len(won[n]), 3) for n in sorted(won)[-LAST:]}
        result[name] = {
            "trained": name in trained,
            "won": round(sum(shares.values()) / len(shares), 3), "lowest": min(shares.values()),
            "highest": max(shares.values()), "snapshots": shares,
        }
    return result


def _runs() -> bool:
    command = ["docker", "ps", "--format", "{{.Names}}"]
    return CONTAINER in subprocess.run(command, capture_output=True, text=True, check=True).stdout.split()


def _test_new(out: Path, tested: set, options) -> bool:
    """Play the goal 1 test with the next snapshot. Returns whether there was one."""
    new = sorted(set((out / "snapshots").glob("[0-9]*.zip")) - tested)
    if not new:
        return False
    tested.add(new[0])
    _test(out, new[0], options, options.fights, "--decisions", str(int(new[0].stem)))
    return True


def _test(out: Path, model: Path, options, fights: list[str], *more: str):
    """Each fight against the script of its name."""
    by_opponent = {}
    for name in fights:
        fight, opponent = fight_and_opponent(name)
        by_opponent.setdefault(opponent, []).append(fight)
    with open(out / "tests.txt", "a", encoding="utf8") as log:
        for opponent, names in by_opponent.items():
            against = [] if opponent == SCRIPTS[0] else ["--opponent", opponent]
            log.write(f"\n{model.name} {' '.join([*more, *against])}\n")
            log.flush()
            subprocess.run([
                sys.executable, "-B", str(ROOT / "army_test.py"), "--policy", str(model),
                "--fights", *names, "--maps", *options.maps, "--kinds", "open", "choke", "ramp",
                "--out", str(options.runs / "tests/army-fights"), "--map-folder", str(options.map_folder),
                "--image", options.image, *["--fog"] * options.fog, *more, *against,
            ], stdout=log, stderr=log)


if __name__ == "__main__":
    main()
