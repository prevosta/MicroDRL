# Results

Every comparison that a decision of this project rests on. Add a row or a section when a decision uses a new one.

**Rule:** saying that one variant is better needs at least 3 trainings of each. Fewer can give a reason to look further,
not a conclusion.

**How to read the numbers**

- With 3 trainings: the average of the three, ± its 95% interval, from how much the trainings differ (Student's t). The
  difference with the reference has its own 95% interval (Welch). If that interval includes 0, chance could explain
  the difference.
- With 1 training: ± covers only the luck of the test fights. How much another training would differ is unknown. In
  the comparisons below, trainings of the same variant ended 2 to 47 points apart.
- Win rates are percentages. Each fight kind counts the same.
- `runs/` is not in git. The files named here exist only on the computer that trained the models.

## Overview

| Compared | Trainings each | Outcome | Decision |
|---|---|---|---|
| [Wall distances](#wall-distances-first-look) | 1 | Not conclusive | Tested again as an input group |
| [Input groups](#input-groups) | 3 | Walls help. Memory very likely. Grenades: no benefit seen | Keep all |
| [New actions](#new-actions) | 3 | No difference shown | The user kept the throws and dropped target choice |
| [Throws and time limit, with the curriculum](#throws-and-time-limit-with-the-curriculum) | 1 | Not conclusive | [Fights last 960 frames](docs/adr/0001-fights-last-as-long-as-on-the-ladder.md), the enemy Reaper is trained on |
| [Terrain inputs](#terrain-inputs) | 1, only with them | Not compared: the user cancelled the other trainings on 2026-12-25 | None |

## Wall distances, first look

1 Zealot, 10 test fights at a time, 1 training each.

| Model | Walls | Wins |
|---|---|---|
| `reaper-3` | no | 0 of 10 in every test up to 500,000 decisions |
| `reaper-4` | yes | 10 of 10 in every test from 250,000 to 425,000 decisions |

The saved `micro.py` of `reaper-3` differed only in the walls from the one current when this was measured, during the training of `reaper-4`.

Files: `runs/reaper-3`, `runs/reaper-4`.

## Input groups

Trained for 500,000 decisions on the 5 benchmark fights of that time, with one input group hidden. 100 test fights per
fight kind. The held-out fight was the enemy Reaper.

| Hidden | Benchmark wins | Each training | Difference with nothing hidden | Held-out wins |
|---|---|---|---|---|
| nothing | 98.3 ± 3.0 | 97.0, 99.4, 98.6 | | 49 ± 19 |
| walls | 75.6 ± 7.8 | 77.0, 72.0, 77.8 | **-22.7 ± 6.8** | 39 ± 20 |
| memory | 58.1 ± 43.2 | 54.6, 77.0, 42.8 | -40.2 ± 42.9 | 50 ± 27 |
| health and shield | 77.5 ± 61.0 | 86.0, 96.6, 49.8 | -20.9 ± 60.7 | 37 ± 56 |
| own state | 84.8 ± 20.2 | 89.4, 89.6, 75.4 | -13.5 ± 19.6 | 47 ± 18 |
| enemy type | 84.9 ± 27.5 | 72.2, 92.2, 90.4 | -13.4 ± 27.0 | 42 ± 19 |
| grenades | 98.2 ± 6.5 | 95.2, 99.8, 99.6 | -0.1 ± 5.4 | 58 ± 36 |

- Only walls have an interval without 0. Memory just misses it, although all 3 trainings without it scored at least
  20 points below every training with it. [The ticket](.scratch/model-inputs/issues/08-input-ablation.md) calls memory
  proven too, by a looser rule: a difference larger than the spread between trainings.
- For health, own state and enemy type, all 9 trainings scored below the 3 with nothing hidden, but they vary too much
  to say how much each is worth.
- The held-out wins show no difference between any of them.

Files: `runs/ablation/<variant>-<seed>/eval.json`.

## New actions

As above, but with 3 games at a time instead of 4 and one more input, so do not compare these numbers with the previous
table. 102 test fights per fight kind. The harder fights were never trained on: 8 and 10 Zerglings, 2 Zealots, 1 Zealot
with 4 or 6 Zerglings.

| Actions | Benchmark wins | Each training | Difference with the old ones | Harder fights | Each training |
|---|---|---|---|---|---|
| old | 95.1 ± 16.3 | 97.6, 100.0, 87.6 | | 10.1 ± 21.5 | 8.4, 19.4, 2.4 |
| old and target choice | 96.7 ± 6.7 | 94.3, 99.6, 96.1 | +1.6 ± 14.0 | 2.6 ± 4.3 | 1.2, 2.2, 4.5 |
| old and new throws | 83.7 ± 33.8 | 76.9, 99.4, 74.9 | -11.4 ± 28.4 | 11.0 ± 47.5 | 0.0, 33.1, 0.0 |
| all | 92.2 ± 19.3 | 99.8, 92.5, 84.3 | -2.9 ± 16.5 | 9.8 ± 38.0 | 27.5, 2.0, 0.0 |

No difference is larger than chance could explain, in either test. The intervals are also too wide to say that the new
actions make no difference.

Files: `runs/actions/<variant>-<seed>/eval.json` and `harder.json`. "Old" is `without-targets-throws`, "old and target
choice" is `without-throws`, "old and new throws" is `without-targets`.

## Throws and time limit, with the curriculum

Trained for 2,000,000 decisions with the curriculum, 1 training each. All three were tested with the longer limit, up to
4 times the ladder's 960 frames, with 100 test fights per level or fight kind.

| Wins | Old actions | With throws | With throws, trained with the longer limit |
|---|---|---|---|
| 46 levels | 78.1 ± 0.3 | 80.9 ± 0.4 | 78.0 ± 0.5 |
| 46 levels, within 960 frames | 57.5 ± 0.4 | 63.2 ± 0.4 | 59.8 ± 0.5 |
| Held-out fight, the enemy Reaper | 44 ± 10 | 8 ± 5 | 25 ± 8 |

- One training each, so none of these differences is a conclusion.
- The models with throws also have newer code and more inputs, so the throws are not the only difference.

Files: `runs/curriculum/long-limit`, `runs/curriculum/long-limit/run1` and `runs/curriculum-actions-long`, each with
`eval-levels.json` and `eval-usual.json`. The first two models were trained in `runs/curriculum` and
`runs/curriculum-actions`.

## Terrain inputs

Planned as 3 trainings with the cliff inputs and 3 without. Only one with them was trained, on fights and raids together
for 2,000,000 decisions, and its tests were stopped before they gave a result. So nothing is known about what these
inputs are worth.

Files: `runs/terrain-comparison/all-inputs-0`.

## Measurements without training

Decisions also rest on these. They compare scripts or check the game, so the rule of 3 trainings does not apply.

| Measured | Used to decide | Where |
|---|---|---|
| Which enemies a kiting script beats | The benchmark fights and the curriculum's levels | [facts.md](.scratch/model-inputs/facts.md) |
| How often each throw hits a chasing enemy | The new throws | [Ticket model-inputs 11](.scratch/model-inputs/issues/11-grenade-throws.md) |
| Which cliffs a Reaper jumps | Asking the game instead of measuring cliffs | [Ticket varied-fights 01](.scratch/varied-fights/issues/01-terrain-inputs.md) |
| Which enemies the older models sometimes beat | The new held-out fight, 1 Marine with 2 Banelings | [Ticket varied-fights 06](.scratch/varied-fights/issues/06-training-settings.md) |
| What the careful script reaches in raids | The score a raid model has to beat | [Ticket varied-fights 06](.scratch/varied-fights/issues/06-training-settings.md) |

For the last four, no result files were found in `runs/`: their numbers are only in the tickets.
