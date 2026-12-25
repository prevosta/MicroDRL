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
- Why the training stays with these habits is not known. One guess: each habit alone costs little, and only giving up both
  pays, which is hard to find by small steps.

## Limits

One model from one training, one kind of fight and one map. All enemies here are melee units: against ranged ones, or with
storms and Banelings, always shooting when loaded can be wrong.

## Also seen

- **Always taking the first choice makes the habits worse.** On Pylon the final model then won 58% of 48 fights, and 88% when it
  drew its actions by chance. With an enemy in range, none near and a loaded weapon it moved in 57% against 37%.
- **Hiding enemies out of sight** raised its wins from 59% to 74% on six maps. It cannot run early from what it does not see,
  which fits, but was not tested apart.
