# MicroDRL

The smallest setup that trains a StarCraft II micro policy with deep reinforcement learning and
packages it for the [aiarena.net](https://aiarena.net) Micro ladder.

One Reaper fights a random enemy group: a Zealot, 3 to 7 Zerglings, a Zealot with Zerglings, a Marine, a Marine with
a Zergling, or an enemy Reaper. It has to kite Zealots and Zerglings, but stand and shoot against a Marine. A Marine with
2 Banelings is never trained on, only tested. Fights take place on the ladder's own micro map, `Tier1MicroAIArena_v3`: each unit starts on its side of the map, and
sides swap at random. Training switches off the map's round script, which would otherwise spawn its own armies.

## Setup
Needs Docker Desktop. Copy the aiarena micro maps into `maps/`, then build (large download):

    docker build -t microdrl .

This installs Blizzard's Linux StarCraft II 4.10, so building means accepting the
[AI and Machine Learning License](http://blzdistsc2-a.akamaihd.net/AI_AND_MACHINE_LEARNING_LICENSE.html).

## Commands (PowerShell, from this folder)

    docker run --rm --init -v "${PWD}:/app" microdrl python train.py check
    docker run --rm --init -v "${PWD}:/app" microdrl python train.py train --envs 4 --steps 500000
    docker run --rm --init -v "${PWD}:/app" microdrl python train.py train --envs 4 --steps 500000 --resume
    docker run --rm --init -v "${PWD}:/app" microdrl python train.py eval --envs 4
    .\video
    python build_zip.py
    python dashboard/collect.py
    docker run --rm --init -v "${PWD}:/app" microdrl python -m pytest
    docker run --rm --init -v "${PWD}:/app" microdrl python -m pytest -m game

- `--envs` is the number of parallel games. Each one is a full StarCraft II process of about 1.1 GB, so memory is the limit.
- `eval` plays 100 test fights of each fight kind with random actions, with attacking only, and with the model.
- `train --curriculum` starts with easy fights and makes them harder as the model wins them. It has separate tracks
  (`TRACKS` in `curriculum.py`), each an enemy group that gains one unit or one upgrade per level. A level is mastered
  once 80% of its last 30 fights are won. Half of a track's fights are at its current level, the rest repeat earlier
  ones. Mastering 1 Zealot, 3 Zerglings or 1 Marine also opens a track where those gain upgrades one by one, ending
  with Charge, Zergling speed or Stimpack. 3 Zerglings also open a track of 1 to 6 fast Zerglings.
  The levels reached are in `curriculum.json` in the run's folder. With `--resume`, give `--curriculum` again to
  continue from there. The replays still show the benchmark fights.
- A fight lasts up to 960 game frames, the ladder's round timer. A raid lasts 60 seconds, or 1,344 frames.
- `eval --curriculum` tests every level of the curriculum instead of the benchmark fights.
- `eval --raids` plays raids on a defended mineral line of each race for 60 seconds, instead of fights. It reports the
  workers killed, how often our Reaper survives, its health left, and the net value: workers killed, minus 3 if it dies.
  A Reaper that never attacks is worth 0. `--policies simple careful` plays two scripts to compare with.
- `train --curriculum --raids` mixes raids with the fights: first undefended workers, then more and more defenders. A
  raid counts as won when its net value reaches its goal (`RAID_TRACKS` in `raids.py`). `eval --raids --curriculum`
  tests each of those levels.
- `--without walls` hides an input group, to measure what it is worth. The input groups are named in `micro.py`. Give
  `eval` the same ones as the training. The model remembers them for the ladder bot and the videos.
- `--without-actions targets throws` leaves out the choice of which enemy to attack, or of where to throw a grenade.
- Add new inputs in `micro.py` after the existing ones of the same kind, and add the old sizes to `INPUT_SETS`: then the
  ladder bot and the videos can still use older models. `eval` and further training cannot. Any other change to the
  inputs or actions makes older models unusable.
- A run goes to `runs/reaper` unless you name a folder with `--out`. Its model is `model.zip` in that folder, and a new
  run in the same folder replaces it. The folders below are inside the run's folder.
- Every `--replay-every` decisions, 20 test fights are saved as one replay in `replays/`. The newest `--keep-replays` are kept.
- To watch replays, copy `Tier1MicroAIArena_v3_training.SC2Map` from the replays folder into the `Maps` folder of your
  StarCraft II. Replays are from version 4.10, so the game has to download that version's data first.
- `best/` keeps the `--keep-best` best results of all time, each as a replay plus its model, ranked in
  `scores.json` by test wins, then reward. `best/model.zip` is always the current number one.
- `.\video` makes MP4 videos of the best replay of all runs, in a `NAME_clips` folder next to it. The view follows all
  units up close and shows their health. The footer names the model, its training and the version.
  - `.\video` alone saves the 3 moments with the most damage, plus all of them in a row in `highlights.mp4`.
  - `.\video --full` saves the best fight from start to end. Add `--fight 3` to choose the fight.
  - `.\video reaper-4` or `.\video PATH.SC2Replay` picks the run or the replay. `.\video --help` lists every option.
  - `--reel` makes it vertical, for YouTube Shorts, Instagram or TikTok, in a `NAME_reel` folder.
  - `--explain` makes a vertical video that shows the model at work: every input, the strongest connections through its
    neurons, wired to the units on the field, and the chance of each action. Nothing extra is stored: the model is run
    again on the replay, and the command prints how many of its decisions match the orders in the replay. `--colors mono`
    changes the colors. Replays outside a `best` folder need `--model PATH.zip`, the model that played.
  - `--post "TITLE"` shows you the video, asks, then uploads it to YouTube as unlisted. `--privacy public` changes that.
    It goes in the playlist `MicroDRL`, created if needed, or the one named with `--playlist`.
    `.\video PATH.mp4 --post "TITLE"` uploads a video you already made. This needs a "Desktop app" OAuth client from the
    Google Cloud console, saved as `.env.youtube.json`. The first upload opens your browser to sign in.
  - Raids show the workers killed so far and the net value: that number, minus 3 if the Reaper is lost. Workers get a
    health bar once they are hurt.
  - It opens replays recorded on the current training map, and on the ladder maps in `maps/`. On those, a fight starts
    when an enemy comes within 15 of our Reaper, and ends when a side is dead or they have been apart for 10 seconds.
- `build_zip.py` writes `bot.zip`, ready to upload to aiarena. It first checks in Docker that the bot can load the model,
  `runs/reaper/model.zip` or the one you name. The bot plays models trained with `--without` or `--without-actions` as
  they were trained. Older models, such as those in `runs/terrain-comparison`, do not remember their hidden input groups: name them again, as in
  `python build_zip.py PATH.zip --without cliffs`.
- `python ladder_test.py` plays `bot.zip` on `Tier1MicroAIArena_v6`, the map aiarena uses, through the ladder protocol and
  with the map's own rounds. It reports how many of the rounds with Reapers are won. The enemy just attacks. Name another
  bot with `--opponent PATH.zip`, or see how far plain attacking gets with `--attack-move`. Copy the map into `maps/` first.
- `pytest` runs the fast tests, which need no game. Run them before every commit. `pytest -m game` plays the real game for
  about a minute.
- `bash experiment.sh FOLDER NAME SEED`, in Git Bash, trains one model with `--curriculum --raids` and runs its four
  tests, from a copy of the code. It waits until enough memory is free, and stops when nothing happens anymore.
- Training and `eval` end with an error when a game gives no answer for 2 minutes.
- `python aiarena.py --help` lists what it does on aiarena.net with the token in `.env`: upload a bot, enter a
  competition, ask for a match, download replays, and show a bot or a ranking. It needs no Docker.
- `dashboard/collect.py` gathers the numbers of the project's dashboard: runs, test fights, curriculum levels and
  tickets. It writes them as JSON to `runs/dashboard/`, or to the folder you name. It only reads the runs, so it can be
  used while they go on, and needs no Docker. It does not update the dashboard page itself.

## Results
`RESULTS.md` lists every comparison that a decision rests on, with its numbers and files. Saying that one variant is
better needs at least 3 trainings of each. Decisions that are hard to reverse are in `docs/adr/`.

## Version
The version is the number of git commits, such as `v12`. Videos show the version of the code that made the video, not
the one that trained the model. Commit first: uncommitted changes do not count.

## Files
| File | Purpose |
|---|---|
| `micro.py` | Observations and actions, shared by training and the bot |
| `env.py` | Fights and raids, as a Gymnasium environment |
| `arena.py` | Loads the micro ladder map without its round script |
| `curriculum.py` | Fights that get harder during training |
| `raids.py` | How raids are set up, and the scripts to beat in them |
| `groups.py` | Fights of several units of ours with the rules of the ladder, and the scripts to beat in them. `train.py` does not use it yet |
| `seats.py` | Lets several units of one game learn as one policy |
| `train.py` | PPO training and evaluation |
| `clip.py` | Videos of the fights in a replay |
| `thoughts.py`, `overlay.py` | What the model thought during a replay, and how `--explain` draws it |
| `video.cmd`, `video.py`, `youtube.py` | The `.\video` command and the YouTube upload |
| `bot.py`, `run.py`, `ladder.py` | The ladder bot |
| `player.py` | A trained model with the inputs and actions it was trained with |
| `tests/` | Automated tests |
| `ladder_test.py` | Our bot in the rounds of the ladder map, against simple enemies or other bots |
| `experiment.sh` | One training with all its tests |
| `build_zip.py` | Packaging |
| `aiarena.py` | Upload a bot to aiarena.net, enter competitions, ask for matches, fetch replays and results |
| `dashboard/collect.py` | The numbers of the project's dashboard |
| `version.py` | The version: `v` and the number of git commits |

`.env` holds the aiarena API token, `.env.youtube.json` and `.env.youtube.token.json` the YouTube access. They are
ignored by git and never go into the image or `bot.zip`.
