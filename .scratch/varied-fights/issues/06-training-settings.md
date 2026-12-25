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

## Done when

Training and tests run with these settings, and the comparison is recorded in [ticket 01](01-terrain-inputs.md).
