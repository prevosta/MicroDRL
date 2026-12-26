# Why the run from the copy lost to Zerglings

Run `third` started from the copy of the kiting rule, with the whole reward for the army (`--own-part 0`), against 20 Zerglings
and 4 Zealots + 1 Stalker. Its rule stopped it at 1.42 million decisions, on 2026-12-25. Measured on its snapshot at 1.01 million:
Pylon, most likely action, the same 96 fights for every row unless noted. Results by fight: `runs/army/third/probes`.

## Answer

**It learned better movement, and lost the kiting rule's shooting.** Early running did not come back.

| Against 20 Zerglings | Won | Units left |
|---|---|---|
| The kiting rule | 100% | 5.6 |
| The copy, before the training | 98% | 5.3 |
| The snapshot | 62% | 2.7 |
| It must shoot when loaded (144 other fights, there the snapshot won 60%) | 76% | 3.7 |
| Its shots go at the weakest enemy in range | 83% | |
| Loaded, it does what the rule does: both of these | **95%** | 5.1 |
| Reloading, it does what the rule does | 52% | 2.1 |

| Against 4 Zealots + 1 Stalker | Won | Units left |
|---|---|---|
| The kiting rule | 57% | 1.7 |
| The copy, before the training | 47% | 1.4 |
| The snapshot | **96%** | 5.1 |
| Loaded, it does what the rule does | **99%** | 5.1 |
| Reloading, it does what the rule does | 80% | 3.2 |

So good play in both fights is possible for one model: its own moves while reloading, and the rule's shooting.

## The two mistakes

| Loaded | Copy | Snapshot |
|---|---|---|
| Moves with a Zergling within 2 | 1% | 45% |
| Moves with a Zealot within 2 | 1% | 78% |
| Of its shots with a Zergling in range: at the weakest | 82% | 44% |

Moving when loaded costs nothing against slow Zealots and much against Zerglings. That fits a play that spreads from one fight
to the other, but does not prove it: no run on Zerglings alone was compared.

What it gained: right after a shot it moves at once, in 67% of decisions near a Zealot. The rule waits there and moves in 2%.

## Not the cause: the reward for the army only

One Marine of ten did what the rule does whenever it was loaded; actions drawn by chance, 576 fights each way
([lone_probe.py](lone_probe.py), `rule`):

| Own part of the reward | What that Marine gains, 95% range |
|---|---|
| 0, as in this run | +0.08 (+0.01 to +0.14) |
| 0.5, as before | +0.06 (-0.01 to +0.12), unclear |
| 1 | +0.04 (-0.03 to +0.11), unclear |

Good shooting helps the others: the unit's own damage does not rise. So the reward for the army shows it at least as well. But
the gain is small next to the spread of the reward from fight to fight, 0.76. A training can lose such a skill by chance or by
steps that are too large, and is slow to find it again. That is reasoning, not measured.

## Exploration and old habits

- It explores: actions the copy gives less than 1% got 10% and 18% of the probability against Zealots + Stalker at 0.50 and 1.01
  million, and 22% and 30% against Zerglings.
- Early running stayed at 0.000. The "loaded" habit rose from 0.05 to 0.10 and 0.17 on the two sets of situations, below its
  limits. Those limits miss the new mistakes, because they use situations from other models' fights.

**Limits for a later run,** in its own fights against 20 Zerglings, chosen by judgement: it moves with a loaded weapon and an enemy
within 2 in at most 10% of decisions ([rhythm_probe.py](rhythm_probe.py)), and at least 65% of its shots with something in range go
at the weakest ([target_probe.py](target_probe.py)).

The parts above: one snapshot of one run, on one map.

## The rest of the run, to 3.41 million

The run was resumed unchanged and stopped by its rule. Shooting in each snapshot's own fights, 96 per fight, most likely action,
Pylon ([limits_probe.py](limits_probe.py)). Moves: with a loaded weapon and an enemy within 2. Weakest: of its attacks with a loaded
weapon and an enemy in range.

| | Zerglings: won | moves | weakest | Zealots + Stalker: won | moves | weakest |
|---|---|---|---|---|---|---|
| Copy | 98% | 1% | 82% | 47% | 1% | not measured |
| 1.01 million | 62% | 45% | 44% | 96% | 78% | not measured |
| 1.50 million | 79% | 21% | 41% | 94% | 76% | 70% |
| 2.50 million | 61% | 24% | 34% | 96% | 70% | 62% |
| 3.01 million | 60% | 11% | 29% | 84% | 75% | 46% |

- Against Zerglings it learned again to stand and shoot, but its choice of target got worse all the way. No snapshot meets both limits.
- The best one, 1.50 million, does not shoot well either. It is only the one where neither mistake is at its worst. Whether it also
  runs better was not measured.
- Moving with a loaded weapon goes with many wins against the slow Zealots, so its limit is only for the Zerglings.

**The target got less certain, and also wrong.** All models were asked about the same recorded decisions: loaded, at least two enemies in
range, not all equally weak ([certainty_probe.py](certainty_probe.py)). Targets: how many it chooses between, in effect.

| | Zerglings: targets | probability of the weakest | most likely is the weakest | Zealots + Stalker: targets | probability of the weakest | most likely is the weakest |
|---|---|---|---|---|---|---|
| Copy | 2.0 | 72% | 81% | 1.2 | 93% | 95% |
| 1.01 million | 2.5 | 37% | 40% | 1.2 | 87% | 88% |
| 1.50 million | 2.5 | 35% | 39% | 1.4 | 81% | 84% |
| 2.01 million | 2.7 | 32% | 34% | 1.5 | 77% | 82% |
| 2.50 million | 3.2 | 33% | 38% | 1.6 | 74% | 81% |
| 3.01 million | 3.0 | 28% | 29% | 1.7 | 60% | 62% |
| Pure chance | | 18% | | | 38% | |

Against Zerglings most of the loss came before 1.01 million; the rest is slow. The entropy of the whole run rose from 0.43 to 1.10.
Two causes fit, and neither was tested: steps that are too large, and the reward for trying things (`ent_coef` 0.01), which pulls
towards even chances wherever the fights say little. The second alone would not explain that the most likely target is wrong too.
Smaller steps would slow the second one, not stop it.
