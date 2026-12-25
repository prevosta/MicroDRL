# Train with throws, the ladder's time limit and enemy Reapers

Status: ready-for-agent

## Decided by the user, 2026-12-25

1. **The new throws stay:** throwing ahead of the enemy and at our own feet.
2. **Normal fights train with the ladder's limit of 960 frames again.** The longer limit is only for raids.
3. **Enemy Reapers are trained on too.** So another enemy has to be held out for testing.

## Why

One training each, 100 fights per level, all tested with the longer limit:

| Wins | 11 actions | With throws | With throws, trained with the longer limit |
|---|---|---|---|
| 46 levels, without the enemy Reaper | 78.1% | 80.9% | 78.0% |
| The same, within 960 frames | 57.5% | 63.2% | 59.8% |
| Enemy Reaper, usual test | 44% | 8% | 25% |

Results: `runs/curriculum/long-limit`, `runs/curriculum/long-limit/run1` and `runs/curriculum-actions-long`.

## What

- The time limit depends on the fight kind: 960 frames for fights, longer for raids. The time cost of a normal fight is spread over its own limit, as before the longer limit.
- Add the enemy Reaper to the fights and to the curriculum.
- Choose the new held-out enemy before training. It must be one that a good policy sometimes beats and sometimes does not, else the test says nothing.
- Then compare 3 trainings with the terrain inputs to 3 without, about 8 hours. The earlier trainings do not count, as they had other fights.
  - Both groups train the same fights and raids, and both have the raid inputs. The second group only hides input group `cliffs`: the cliff distances, `above` and `detour`. Without the raid inputs it would play raids blind.
  - Both also have the wall distances in 8 directions instead of 4. So this measures what the cliff inputs are worth, not those four extra wall distances.
  - Report fights and raids separately. The arena is flat, so in fights the cliff inputs say nothing new, and the question is whether they do harm. In raids they can help around town halls and minerals.
  - Start with one training that has all inputs, and check its log and tests before the other five. Raids mixed with fights have never been trained.

## Cancelled, 2026-12-25

The user chose the ladder as the project's goal and cancelled the comparison. The ladder's ground is flat, so the cliff inputs cannot help there. Only the first of the six runs is finished, `runs/terrain-comparison/all-inputs-0`, plus one short run without raids that shows why it learned fights so slowly. What the cliff inputs are worth stays unknown.

## Done when

Training and tests run with these settings, and the comparison is recorded in [ticket 01](01-terrain-inputs.md).

## Built on branch `raids` (2026-12-25)

- **Time limit:** 960 frames for fights, with the time cost spread over them. The rule that ended quiet fights is gone. Raids last 1,344 frames.
- **Enemy Reaper:** a benchmark fight, and a curriculum track of 1, then 2 Reapers.
- **Raids:** three curriculum tracks, one per race, with `train --curriculum --raids`. The user approved training on the flat arena and the new mark: net value clearly above both 0 and the careful script, per race.
- **Held-out fight:** 1 Marine with 2 Banelings. No training ever used Banelings.

Wins within 960 frames of the three models trained before, 40 fights each (11 actions / with throws / with throws and the longer limit):

| Enemies | Wins |
|---|---|
| Hellion, Marauder, Hydralisk, Ravager or Sentry | 0 / 0 / 0% each |
| Roach | 0 / 0 / 20% |
| **1 Marine + 2 Banelings** | **38 / 88 / 75%** |
| 1 Marine + 4 Banelings | 65 / 88 / 98% |
| 1 Marine + 1 Zealot | 88 / 88 / 92% |
| 2 or 4 Banelings | 90 to 100% |

What the careful script reaches on the raid levels, 40 raids each. The goal is a net value of 2 workers without defenders, and 1 with them:

| Level | Zerg: goal reached, net | Protoss | Terran |
|---|---|---|---|
| Workers only | 98%, +5.65 | 98%, +8.38 | 100%, +8.20 |
| Some defenders | 95%, +5.15 (2) and 95%, +3.40 (4) | 22%, +0.47 (1) | 72%, +2.65 (1) |
| Whole defense | 20%, -0.03 | 5%, -1.50 | 8%, +0.03 |

A short training with fights and raids together (60,000 decisions, 4 games) ran without a crash at 430 decisions per second. At that speed, 2 million take about 78 minutes.
