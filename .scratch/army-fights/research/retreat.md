# Why our Marines retreat, and what it costs

Asked by the user on 2026-12-25, after watching the final model of the first training (`runs/army/first/model.zip`). Measured
with [retreat_probe.py](retreat_probe.py): 10 Marines against 20 Zerglings, 24 places on Pylon, both sides, 3 starts, so 144
fights, the same for every row. The model always takes its most likely action.

## Answer

**The model has two bad habits, and only fixing both helps much.** It runs long before contact, and it runs with a loaded
weapon while an enemy is in range. Overruled in play, without any training:

| | Won | Units left | Reward | Fights only it won / only the model won |
|---|---|---|---|---|
| The model | 67% | 3.7 | 0.82 | |
| Early retreats overruled | 74% | 4.3 | 1.05 | 32 / 22, may be chance |
| Must shoot when loaded | 77% | 4.8 | 1.02 | 22 / 7 (p = 0.008) |
| **Both** | **99%** | **7.3** | **1.66** | 47 / 0 |
| The kiting rule, as a reference | 100% | 5.4 | 1.53 | 48 / 0 |

- "Early retreats overruled": with a loaded weapon and no enemy in range, it attack-moves instead of moving away.
- "Must shoot when loaded": with a loaded weapon and an enemy in range, it attacks the weakest one instead of moving or
  waiting.
- With both, more Marines live than with the kiting rule. So what the model does while reloading is good.

## How often it moves away from the nearest enemy

| Nearest enemy, from edge to edge | Weapon | Model | Kiting rule |
|---|---|---|---|
| Beyond 10 | loaded | 72% | 0% |
| 5 to 10 | loaded | 65% | 0% |
| 2 to 5, in range | loaded | 53% | 0% |
| 2 to 5, in range | reloading | 49% | 0% |
| Within 2 | loaded | 47% | 0% |
| Within 2 | reloading | 33% | 70% |

At its first shot the model has fallen back 18 on average, at frame 188. The rule has gone 6 forward, at frame 44. When our
first Marine dies, the enemy has lost 39% of its life with the model, 48% with the rule and 61% with both habits overruled. We
have lost 20%, 23% and 18%.

**Comparing the model's own fights would have misled us:** the third with the least early retreat won 54%, the others 73%, and
within the same place and side there is no connection with the units left (-0.07).

## Is the reward the cause?

- **It does not pay for running.** Without the two habits the same model earns twice the reward, 1.66 against 0.82. The
  training has not found this yet.
- **It hardly punishes early running.** That costs nothing by itself. The win only comes later and counts a bit less (gamma
  0.995 per decision).
- **It is not hope for a later loss.** Before the first shot the model expects +0.91. Waiting makes that smaller, not larger.

## Why the training stays with the habits

**A Marine that stops running alone dies.** [lone_probe.py](lone_probe.py) overruled one Marine of ten, with actions drawn by
chance as in training, in 576 fights for each row. What counts was fixed before the first run. Its own reward, exactly as in
training:

| One Marine | Its reward | Difference, with its 95% range | It lived | Fights won |
|---|---|---|---|---|
| As it is | 1.12 | | 48% | 82% |
| No early retreat | 0.72 | -0.40 (-0.45 to -0.35) | 3% | 74% |
| Must shoot when loaded | 1.15 | +0.03 (-0.02 to +0.07), unclear | 43% | 84% |
| Both | 0.79 | -0.34 (-0.39 to -0.28) | 1% | 74% |

If all ten stop together, each earns 0.84 more; if one stops alone, it earns 0.34 less. Training credits each unit mostly for its own
choices, so small steps lead back to running. The early retreat is what holds it there: shooting when loaded costs a lone
Marine nothing that we can measure. (The +0.84 was measured with first choices, the rest with drawn ones.)

**The habits do not fade.** [habit_curve.py](habit_curve.py) gave five snapshots the same 30,000 situations for each habit.
Mean probability, weapon loaded:

| Snapshot | Moves away, nothing in range | Moves or waits, an enemy in range |
|---|---|---|
| 0.5 million | 62% | 56% |
| 1.5 million | 51% | 59% |
| 2.5 million | 40% | 45% |
| 4.0 million | 40% | 40% |
| 5.0 million | 44% | 46% |
| Any possible action at random | 9% | 48% |

By the limits written down before, both are flat from 2.5 million on: 1.08 and 1.03 times as high at 5.0.

**Running pays for one Marine while the others stand.** The reverse test: nine Marines play the kiting rule. The tenth plays it
too, or runs early whenever the model would and plays the rule otherwise. 576 fights each, limits fixed before the first run:

| The tenth Marine | The rule | Runs early | Difference, with its 95% range |
|---|---|---|---|
| Its reward | 1.53 | 1.65 | **+0.13** (+0.11 to +0.14) |
| Its own part, before the weight of 0.5 | 0.56 | 0.82 | +0.26 (+0.22 to +0.29) |
| The army's part, before the weight of 0.5 | 0.58 | 0.57 | -0.00 (-0.01 to +0.00) |
| It lived | 55% | 90% | +35 points |
| Fights won | 100% | 100% | |

It lets the others take the hits. So a training that starts with all Marines standing together is pulled back to running by this
reward. Worked out from the same fights, for other shares of a unit's own part (`OWN_PART`):

| Own part | 0 | 0.25 | 0.5, as now | 0.75 | 1 |
|---|---|---|---|---|---|
| Gain by running | -0.00 (-0.01 to +0.00) | +0.06 | +0.13 | +0.19 | +0.26 |

Only without an own part does the gain disappear, and then nothing speaks against running either. Nearly all of these fights are
won, so a harm to the army would hardly show. In harder fights it may.

**Which reward would stop that?** Two candidates, worked out from the same fights: "army only" gives a unit no part of its own
(`OWN_PART` 0). "Damage taken shared" lets a unit keep its own part for the damage it deals, while the army shares all damage
taken. 576 fights for each variant, 95% ranges:

| What one Marine gains by | Today | Damage taken shared | Army only |
|---|---|---|---|
| Running while nine stand by the kiting rule | +0.13 (+0.11 to +0.14) | +0.05 (+0.04 to +0.06) | -0.00 (-0.01 to +0.00) |
| Stopping its early runs while nine play the model | -0.43 (-0.48 to -0.37) | -0.35 (-0.41 to -0.30) | -0.17 (-0.22 to -0.11) |

- **Sharing the damage taken is not enough.** The limit, fixed before the test, was a gain all below zero. The runner lives
  longer, so it also deals more damage.
- **Army only takes the gain away, but does not punish running.**
- **From an army that runs, no reward here leads out by single steps.** Stopping alone also costs the army: 72% of fights won
  instead of 83%. So a training that has learned to run can stay there even with "army only".

The runner's fights are the same as in the reverse test above, played again to split the reward, so they are no second proof.

## The habits with hidden enemies

For trainings with hidden enemies, 18,000 situations for each habit are kept in `runs/army/first/habits/first-hidden.npz`, from
fights of the 2.5, 4.0 and 5.0 million snapshots, 144 each, on Pylon. Mean probability in the same situations, weapon loaded:

| Snapshot | Early | Loaded | Unseen: no enemy known, moves away from the mission |
|---|---|---|---|
| 2.5 million | 47% | 56% | 60% |
| 4.0 million | 36% | 47% | 21% |
| 5.0 million | 40% | 56% | 15% |
| Average, the start value for comparisons | 41% | 53% | 32% |
| Any possible action at random | 11% | 50% | 18% |

`habit_curve.py SNAPSHOTS --ask first-hidden.npz --fog` measures the snapshots of another training, without a game.

## The habits of the copy of the kiting rule

For a training that starts from the copy (`runs/army/copy/model.zip`): all enemies visible, 10 Marines against 20 Zerglings on
Pylon, most likely action, 144 fights for each model that recorded. Mean probability, weapon loaded. The first model is the average
of its snapshots at 2.5, 4.0 and 5.0 million decisions:

| Situations from the fights of | Habit | Copy | First model | Middle |
|---|---|---|---|---|
| the first model (`first-visible.npz`, 18,000 for each habit) | early | 0.000 | 0.432 | 0.216 |
| | loaded | 0.051 | 0.438 | 0.245 |
| | mean of both | 0.026 | 0.435 | 0.231 |
| the copy (`copy-visible.npz`, 6,000 for each habit) | early | 0.000 | 0.505 | 0.253 |
| | loaded | 0.045 | 0.221 | 0.133 |
| | mean of both | 0.023 | 0.363 | 0.193 |

A training has drifted back if its last three snapshots average above the middle. The copy won 99% of its 144 fights.

**The copy practically never tries to run early,** not even by chance. So a training from it can hardly find out what running
is worth, and a short one without a drift does not prove that the reward keeps the Marines standing. The same may hold for
better play that the copy never tries.

**Does a training from the copy try anything new?** [explore_probe.py](explore_probe.py) asks a model about 10,000 decisions of
each fight, recorded from the copy (`runs/army/first/habits/copy-decisions.npz`). "Rare tries" is the probability of all actions
that the copy gives less than 1%; "moved" is how often the most likely action is no longer the copy's:

| | Fight | Choices that count | Not the rule's action | Rare tries | Moved |
|---|---|---|---|---|---|
| Copy | 20 Zerglings | 1.65 | 22% | 0.6% | |
| | 4 Zealots + 1 Stalker | 1.26 | 12% | 0.25% | |
| First model, 5.0 million | 20 Zerglings | 4.57 | 86% | 72% | 83% |
| | 4 Zealots + 1 Stalker | 4.44 | 90% | 83% | 90% |

How to read a training that ends level with the copy, against 4 Zealots + 1 Stalker, average of its last three snapshots. Chosen
by judgement, before the training:

- *Did not explore:* rare tries below 1% and moved below 10%.
- *Explored and found nothing better:* rare tries above 2%, or moved above 20%.
- In between: unclear.

**Limits of the test with one Marine.** It was overruled for the whole fight, not for one decision, and only for this model.
The test began again after 5 of 12 rounds, because a game of about 1,100 fights ended by itself. Both parts agree.

## Limits

One model from one training, one kind of fight and one map. All enemies here are melee units: against ranged ones, or with
storms and Banelings, always shooting when loaded can be wrong.

## Also seen

- **Always taking the first choice makes the habits worse.** On Pylon the final model then won 58% of 48 fights, and 88% when it
  drew its actions by chance. With an enemy in range, none near and a loaded weapon it moved in 57% against 37%.
- **Hiding enemies out of sight** raised its wins from 59% to 74% on six maps. It cannot run early from what it does not see,
  which fits, but was not tested apart.
