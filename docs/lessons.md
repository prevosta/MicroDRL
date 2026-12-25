# Lessons from the Reaper work

What training one Reaper taught us, to use when building for groups of units. The code, tickets and full results are on
the branch `reaper-master` (`RESULTS.md` there has every number). Ladder and game facts are in [facts.md](facts.md).

## Why we started again

- **The design assumed one unit, alone.** Inputs, actions, rewards and curriculum all did. On the ladder no unit fights
  alone.
- **It did not carry over.** In the one ladder match our bot played (aiarena match 5234617, against sharpy-micro-T;
  the match before it crashed at start-up), 6 Reapers and 3 Hellions were wiped out in 11 and 15 seconds and killed
  1 Reaper.
- **Reapers are a small part of the ladder.** A Terran bot commands Reapers in 4 of 30 rounds, Marines in 20.
- Locally, against enemies that only attack the nearest unit, the last model won 3 of 10, 1 of 10 and 0 of 20 of the
  three Reaper rounds. It was never compared with plain attack-moving, so we do not know whether it beats that.

## Measuring

- **One training proves nothing.** Trainings of the same variant ended 2 to 47 points apart. A claim that one variant is
  better needs at least 3 trainings of each. Most comparisons we made with one training were not conclusive.
- **Measure the number that matters, first.** Most of the work went into fights against Zealots and Zerglings without speed, which no
  Reaper meets on the ladder. Build the test of the real goal before training anything, with attack-moving as the reference.
- **Try a script before a training.** A kiting script showed in minutes which fights one Reaper can win at all. Levels
  that nobody can win only waste training.
- Keep result files with the run, and the run's folder named in the results: four measurements now exist only in tickets.

## What helped a model

- **Proven with 3 trainings each:** distances to walls (22.7 ± 6.8 points lost without them).
- **Very likely:** enemy velocity and the estimated time until an enemy can hit again. Health, own state and enemy type also scored lower when hidden, but
  varied too much to say by how much.
- **No benefit seen:** inputs about grenades, more throw actions, choosing the target.
- **A curriculum** of 46 levels: the best training moved past 32 of them, the two with the ladder's time limit past
  25 and 26. The last training, with raids, enemy Reapers and new inputs
  added together, was much slower: mastering 1 Zealot took 1,698,000 decisions instead of 265,000 to 396,000 in the three
  before it. The cause was not isolated (one such training; raids were 30% of battles but about 70% of decisions). Change one thing at a time.
- **The game hides** an enemy's weapon cooldown and orders. Only our own are visible.

## Building and running

- 4 games need about 8 GB. The last training made about 360 decisions a second: 2,000,000 took 93 minutes. Memory is
  the limit on this computer, so leave 3 GB free and start one extra container at a time.
- A game can freeze: every wait for the game needs a time limit (we used 2 minutes).
- Tests that need no game catch most mistakes in seconds. Run them before every commit.
- **Never write a map's numbers into the code.** The arena of the ladder's v6 map is shifted by 7 to 9 against v3, and
  our fixed walls were wrong there. Read them from the map.
- **Test the packed bot as aiarena runs it**, before uploading: as user 65532, who has no name, through the ladder
  protocol, on the ladder's map. Our first match crashed at start-up for exactly that reason.
- A bot's own attributes can clash with python-sc2's (`self.actions` is emptied every step).
- aiarena gives 30 match requests per 30 days, and the Micro ladder is closed: matches are requested one by one. Seven
  real opponents can be downloaded and run here instead (see facts.md).

## Kept for the new work

- `seats.py`: any number of units in one game learn as one policy, and a unit that dies still learns how the fight
  ended. Tested on a stand-in game, never in StarCraft.
- `ladder_test.py`: plays a bot zip on the ladder's map with its own rounds, also against another bot's zip. It counts
  only Reaper rounds so far, and playing against a real opponent was never tried.
- `aiarena.py`, `youtube.py`, `ladder.py`, `version.py`, `dashboard/collect.py`, the Dockerfile.
- On `reaper-master`, to bring back when needed: the video tools (`clip.py`, `overlay.py`, `video.py`), the training
  loop with parallel games and freeze detection (`train.py`, `env.py`), `build_zip.py`, the curriculum.
