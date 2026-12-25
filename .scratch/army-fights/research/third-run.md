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

One snapshot of one run, on one map.
