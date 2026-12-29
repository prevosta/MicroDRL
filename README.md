# MicroDRL

Training policies that control StarCraft II armies in fights, with deep reinforcement learning.

**Goals,** in this order:

1. A bot that wins complex fights as they happen in standard ladder games: armies of several unit types, on real maps.
2. A bot that competes in micro arena matches on [aiarena.net](https://aiarena.net). This is a benchmark: goal 1 decides.

**State:** a new start, on 2026-12-25. Nothing is trained yet. The objective and its open decisions are in
[.scratch/army-fights/spec.md](.scratch/army-fights/spec.md).

Before this, the project trained one Reaper to fight alone. That work is complete on the branch `reaper-master`: code,
results, tickets and video tools. What it taught is in [docs/lessons.md](docs/lessons.md), and the game and ladder facts
it measured in [docs/facts.md](docs/facts.md).

## Setup

Needs Docker Desktop. Copy the aiarena maps into `maps/`, then build (large download):

    docker build -t microdrl .

This installs Blizzard's Linux StarCraft II 4.10, so building means accepting the
[AI and Machine Learning License](http://blzdistsc2-a.akamaihd.net/AI_AND_MACHINE_LEARNING_LICENSE.html).

## What is here

- `python aiarena.py --help`: upload a bot to aiarena.net, ask for a match, download replays, show a bot or a ranking.
  It uses the token in `.env` (`AIARENA_API_TOKEN`) and needs no Docker. Only 30 matches can be requested per 30 days.
- `python ladder_test.py BOT.zip`: plays a bot zip on `Tier1MicroAIArena_v6`, the map aiarena uses, through the ladder
  protocol and with the map's own rounds, as aiarena runs it. Without a zip, our units only attack-move: the reference.
  - The opponent attack-moves too, as each of the three races. `--opponent Medium` plays the game's own AI at that
    difficulty instead, and `--opponent PATH.zip` another bot.
  - Without another bot, the same seed gives the same game, so two policies can be compared on identical rounds.
  - Every round is saved as a line in `runs/tests/micro-arena/`, for the dashboard.
- `attack_move.py`: the bot that only attack-moves.
- `python army_test.py`: the test of goal 1. Two armies fight at 16 places on each of six real maps, twice with the sides
  swapped, at 4 of them with one army inside its base: our Marines and Marauders against Terran, Zerg and Protoss armies. `--policy` and `--opponent` choose who
  commands: `attack-move`, the reference, `focus-fire`, `attack-move-stim`, which also uses Stimpack, or the `.zip` of a trained model. `--set first-training` plays
  only the fights of the first trainings, `--set base-v1` those at bases. Results go to `runs/tests/army-fights/`, one line per fight.
  `--set upgrades-v1` plays the fights in which armies have upgrades, which are in no other set.
  Replays are saved too, about 10 KB for each fight, and one copy of each map in `runs/replays/maps`; a long one goes on in a
  second part, as the game cannot save one above 4 MiB. `--no-replays` saves none. A set has starts of its own: for others,
  name its `--fights`, `--kinds` and `--maps` with a `--seed`. `--progress` plays the 24 fights that every model plays from the same starts.
- `python raid_test.py --policy raid`: raids on the workers and defenders of a base, against a second player with a hidden map, judged by
  the net value. With `--policy attack-move`, `walk-in` or a model. One line for each raid in `runs/raids/`. The scene is in `raids.py`.
- `battlefield.py`, `battle.py`: real maps without bases and the places on them; staging a fight, and the two scripts.
- `upgrades.py`: the upgrades that each army can have in a fight. The start script that `battlefield.py` puts into our maps
  sets them when a chat message says so.
- `view.py`: what each of our units sees and can do, the same in training, tests and the bot. It uses `terrain.py` (walls,
  heights, chokes, ways to a place), `abilities.py` (the table of all abilities) and `missions.py` (what units are told to
  do, and the script that decides it).
- `python train.py NAME --fights "10 Marine vs 20 Zergling"`: trains one policy that commands each unit of an army, on the
  four training maps, and tests its snapshots with `army_test.py`. Everything goes to `runs/army/NAME/`; `result.json` says how
  much it wins: the average of its last five snapshots, because a policy swings from one to the next. `model.zip` is the
  final model, tested with three times as many fights, with its most likely actions and with drawn ones (`--draw`).
  The last five snapshots also play the fights of the first trainings that the run did not train on. `docker stop -t 60 microdrl-training` ends it early and saves it, `--resume` goes on with it, `--from MODEL.zip`
  starts from another model, and `--fog` hides the enemies that the units could not see in a real game. Six
  games need about 7 GB of memory.
  The enemies attack-move; a fight named `"FIGHT against attack-move-stim"`, or with another script of `army_test.py`, is
  trained, taught and tested against that script, also next to the same fight without it.
  Two more options change how it learns. `--copy kiting` first teaches a new policy to play like the kiting rule in
  `lessons.py`, which shoots and steps back; with `--decisions 0` it stops there. With `--from` and
  `--copy-fights`, the rule teaches a model only in those fights, and in the others it learns to stay as it is. `--copy aim` does the
  same, but teaches only to shoot the weakest enemy in range.
  With `--teach`, which takes several rules, `--hold-like MODEL FIGHT ...` holds these fights as another model plays them.
  Two can teach in one fight: `--teach tanks-siege 1 FIGHT --teach like 1 FIGHT --hold-like MODEL` teaches Siege Tanks by the
  rule, and all other units by that model.
  `--copy kiting-stim` is the kiting rule that also uses Stimpack. `--own-part 0` rewards every unit only
  for what the whole army does. `--rate 1e-4` learns in smaller steps,
  `--entropy 0.001` pays less for staying undecided between orders.
  `--raids RAID ... --teach raid 3 RAID ... --lesson-raids 50` adds one game with raids to the lessons (`raid_env.py`), on other bases
  than the raid test. Raids have no reward yet, so they go only with `--decisions 0`.
- `army_env.py`: the fights a policy trains in and their reward. `policy.py`: a policy that never picks an impossible
  action. `parallel_games.py`: several games at once; a game that fails or freezes ends the training with an error.
- `seats.py`: lets several units in one game learn as one policy.
- `ladder.py`: joins a game the way the ladder starts it.
- `.\video PATH.SC2Replay`: makes a video of every fight between two armies in a replay, in Docker and with the game's
  own graphics. `--fight 3` picks one, `--reel` makes it vertical, `--list` only lists the fights. The top shows what
  each army is still worth. `--beside OTHER.SC2Replay "Attack-moving"` shows the same fight of another replay next to it,
  and `--post "TITLE"` shows you the video, asks, then uploads it. Give the paths from the project folder. The map must
  be in `maps/`, `runs/ladder/maps/`, `runs/replays/maps/` or next to the replay, byte for byte the one it was played on. The code is in `clip.py`, `camera.py` and `replays.py`.
- `.\video FOCUS.jsonl --beside ATTACK.jsonl "attack-move"`: makes videos from the results of two army tests that ran
  with replays: the median result and the clearest loss of the first policy, next to the same fights of the second.
  `results.py` holds this rule, so that nobody picks the best fight.
- `youtube.py`: uploads a video to YouTube. It needs a "Desktop app" OAuth client saved as `.env.youtube.json`.
- `python dashboard/collect.py`: gathers the numbers of the project's dashboard from the records that every test writes
  to `runs/tests/`. `KEYS` in it says what a record holds.
- `docker run --rm --init -v "${PWD}:/app" microdrl python -m pytest`: the fast tests, which need no game. Run them
  before every commit. `python -m pytest -m game` in the same image, with `-v "${PWD}/maps:/maps:ro"`, checks the inputs and the
  table of abilities against the real game, in half a minute.

`runs/` holds models, replays and videos. It is not in git.

## Version

`v` followed by the number of git commits: see [the decision](docs/adr/0003-the-version-is-the-number-of-commits.md).
