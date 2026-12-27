# The red team: downloaded bots against our AI

Status: in progress

The seven micro arena bots in `runs/ladder/opponents/` (see `docs/facts.md`), as opponents in our fights on real maps
(part 1, which decides) and in the micro arena (part 2, only a benchmark).

## Part 1: as the enemy in our own fights

To be filled in with the results of `red_team.py`.

## Part 2: our AI in the micro arena against the seven

**Built, but not played yet:** `ladder_bot.py` and `build_zip.py`. `army/steady` and `army/stim` are packed (1.3 MB each),
and the packed bots load and decide in a container without a network, as aiarena's user. `ladder_test.py` can play them.

### How it is built

1. **`ladder_bot.py`**, a python-sc2 bot that plays `ModelPolicy`'s part in a game that it did not start. `ModelPolicy`
   cannot be used as it is: it gets everything from `battle.Game`, whose calls to the game wait for each other in a way
   that is not possible inside a bot. The bot uses `View`, `PPO.load` and `View.orders` directly:

   | `ModelPolicy` takes from `battle.Game` | In the arena |
   |---|---|
   | `unit_data`, `start_raw` | the game data and game info that python-sc2 has asked for. `start_raw` after the first observation |
   | `client`, `observation` | the same, from python-sc2 |
   | our units | our living units that are not buildings |
   | which enemies are hidden | none: the game's own fog hides them |
   | the mission: where the visible enemies are, or were last known | the same. At the start of a round, before anything is seen, the place where the enemy's units start |
   | `frames` and `TIME_LIMIT` for the time left | the round's own clock, which starts again at each kill |

2. **`build_zip.py`** again, for a model of `runs/army/`. In the zip: `run.py`, `ladder.py`, `ladder_bot.py`, `policy.py`,
   `view.py`, `sight.py`, `terrain.py`, `missions.py`, `battlefield.py`, `battle.py`, `abilities.py`, `upgrades.py`,
   `lessons.py`, `attack_move.py`, `seats.py` (the model's file refers to it), and the model. It loads the packed bot once in a container, as the user without a name, before it
   writes the zip. Never `.env`.
3. **A new round** is when units of ours appear that were not there before: then `View.reset()`.
4. **Units the model was not trained with**, such as Hellions and Reapers, attack-move. `army/steady` and `army/stim`
   learned with Marines and Marauders.

### What will differ from training, so look at it first

- **The clock.** The model learned with 2,688 frames for a whole fight. A round ends 960 frames after the last kill, and
  then the defender wins. The model has no input for being the defender. First try: tell it the time that is left as a
  share of 2,688 frames, so that the same number means the same time.
- **The fog is real.** The models have been tested with `--fog`, which imitates it, so this should not surprise them.
- **The ground:** one flat, open field. All its walls are read from the map.

### Order of work, and what it costs

1. The bot and the packer, with fast tests. Done.
2. One game against attack-moving, to see that the model really commands every round: `ladder_test.py` already counts the
   steps on which a bot failed, if the bot logs "Micro failed".
3. 10 games for each race against attack-moving, next to the numbers in `docs/facts.md`: 30 games of about 12 seconds.
4. 10 games against each of the seven that starts: about 30 seconds a game, so 5 minutes for each bot. Two games in one
   container, about 2 GB more.

Nothing is uploaded and no aiarena match is requested.
