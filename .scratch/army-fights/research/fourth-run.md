# How the fourth run shoots

The run "fourth" is the third one ([third-run.md](third-run.md)) with one change: a learning rate of 1e-4 instead of 3e-4. Same copy
of the kiting rule as its start, reward for the army only, both fights. It ran all 5 million decisions.

**It kept the shooting that the third run lost.** Its last snapshot, at 5.00 million, stands and shoots when it should, and wins
nearly always. It aims at the weakest less often than the limit asks, which cost it nothing that these fights show.

Shooting in its own fights, 96 per fight, most likely action, Pylon ([limits_probe.py](limits_probe.py)). Moves: with a loaded weapon
and an enemy within 2. Weakest: of its attacks with a loaded weapon and an enemy in range. The limits were set before the run, for
the Zerglings.

| | won | moves, limit 10% | weakest, limit 65% |
|---|---|---|---|
| Zerglings: copy | 98% | 1% | 82% |
| 0.50 million (80 fights, cut short) | 95% | 21% | 73% |
| 1.01 million | 92% | 19% | 67% |
| 3.01 million | 100% | 12% | 51% |
| 5.00 million | 99% | **2%, met** | **56%, missed** |
| Third run, 3.01 million | 60% | 11% | 29% |
| Zealots + Stalker: 5.00 million | 100% | 28% | 89% |

- **The aim limit was too strict.** 51% and 56% go with 99 to 100% won. It was chosen by judgement. A better one is not known: 41%
  went with 79% won in the third run, but that run also had other mistakes.
- **The moves limit was met in the end,** and wins came before it: 12% went with 100%.
- At 5.00 million there are far fewer decisions with a loaded weapon and a Zergling within 2 than in the third run at 1.01 million
  (3,139 against 9,366). It may keep them away better, or kill them sooner. How it wins was not measured.

## Certainty of the target

On the same recorded decisions as for the third run ([certainty_probe.py](certainty_probe.py)), Zerglings:

| | targets it chooses between, in effect | most likely is the weakest |
|---|---|---|
| Copy | 2.0 | 81% |
| 1.01 million | 2.9 (third run: 2.5) | 66% (40%) |
| 2.00 million | 2.5 (2.7) | 60% (34%) |
| 3.01 million | 2.7 (3.0) | 44% (29%) |
| 5.00 million | 3.7 | 52% |

Its aim faded more slowly, and stayed between 44% and 52% from 2.5 million on. The entropy still rose, from 0.26 to 0.81. So smaller
steps slowed the loss and did not stop it, as expected; here it did not matter for winning. Against Zealots + Stalker the aim held
until 4.0 million (92%) and was 81% at the end.

One run with one random start each, so part of the difference between the two runs can be luck. Only the two fights it trained on.

## The old retreat habits did not come back

Probability of each habit in recorded situations against 20 Zerglings ([habit_curve.py](habit_curve.py), `--ask`), average of the
snapshots at 4.0, 4.5 and 5.0 million. The limit is on the mean of both, fixed before the run.

| Situations from the fights of | running early | loaded, but not shooting | mean of both | limit |
|---|---|---|---|---|
| the first model | 0.000 | 0.048 | **0.024, met** | 0.231 |
| the copy | 0.000 | 0.090 | **0.045, met** | 0.193 |

The copy itself has 0.026 and 0.023, the first model 0.435 and 0.363.

## Repeats with other random starts

Four runs of 1.5 million, two for each learning rate. 20 Zerglings, 96 fights, own fights, most likely action, Pylon:

| | 1.0 million: won | moves when loaded | at the weakest | 1.5 million: won | moves when loaded | at the weakest |
|---|---|---|---|---|---|---|
| 1e-4, seed 1 | 93% | 32% | 66% | 99% | 22% | 56% |
| 1e-4, seed 2 | 98% | 10% | 62% | 94% | 28% | 66% |
| 3e-4, seed 1 | 91% | 28% | 44% | 91% | 33% | 35% |
| 3e-4, seed 2 | 57% | 49% | 44% | 66% | 45% | 44% |

The aim fell about equally in both 3e-4 runs, though only one collapsed. What differs between them is moving with a loaded weapon.
That fits, and is not proof: the third run at 3.0 million moved in only 11% and won 60%. The smaller rate kept the better aim in both seeds.
