# Proposals for the next trainings

One change at a time, so that we see what each does.

## 1. Test the last snapshots on fights they did not train on

**Built** in `train.py`.

**Why:** a run's result says how well it wins the fights it trained on, not what else it learned. In the first training two models that look alike on the trained fight differ on another one (144 fights each, six maps, most likely action):

| Enemies | Final model | `best.zip` | Beyond chance |
|---|---|---|---|
| 20 Zerglings (trained) | 59% | 67% | no |
| 25 Zerglings | 15% | 20% | no |
| 4 Zealots + 1 Stalker | 3% | 16% | yes |

One pair of models does not show that the final model of a run is usually worse. It shows that a single model is not enough here either.

**What:** after the training, the last five snapshots also play the first-training fights that the run did not train on, on the four training maps at open, choke and ramp places: 96 fights for each fight and snapshot. `result.json` gets the average, lowest and highest for them, marked as not trained on. The held-out maps stay out of it, so that we do not choose between trainings by them.

**Cost:** 2 fights x 5 snapshots x 96 = 960 fights, 19 to 23 minutes. Tests of 432 such fights took 8.7 and 10.1 minutes on 2026-12-25. It needs one game container, about 1.5 GB. It has to come after the training: a snapshot is due every 4 minutes and its normal test already takes 2 to 3. With 48 fights each it takes half as long, but the range of the average grows by about 1.4.

## 2. Let the learning rate fall towards the end

**Not built:** the user decides.

**Why:** it is 3e-4 until the end, and the policy swings: the last five snapshots of the first training won 57% to 82%, and training fights fell from 70% to 27% and back within 250,000 decisions. Smaller steps are a likely way to calm this, not a proven one. They can also slow the learning.

**What:** constant for the first half, then in a straight line to a tenth.

**Cost:** no extra time. To know whether it helps takes several trainings with and without it, about 45 minutes each: one training proves nothing (see `docs/lessons.md`).

### First step: two continuations of the first model

**Waits for the user's yes.** The final model of `army/first` goes on for 2,000,000 decisions, twice: once with the rate falling from 3e-4 to 3e-5 over the whole continuation, once at the constant 3e-4, to tell the falling rate from training longer. Both get the state of the optimizer, the same seed and the same maps.

    python train.py first-falling --from .../army/first/model.zip --fights "10 Marine vs 20 Zergling" --decisions 2000000 --snapshots 5 --quick --fall-from 0
    python train.py first-constant  (the same, without --fall-from)

About 20 minutes each, one after the other, and then the habit probe on both. `best.zip` is not used.

**Before it: does a unit gain by stopping alone?** Inputs overrules a habit for one Marine only and compares that Marine's own reward, discounted as in training. If it loses by stopping alone, small steps cannot lead out of the habit: a falling rate is unlikely to help, and we propose to start from the kiting rule's play instead of running the continuations.

**What decides, written before any result.** Inputs' probe gives all models the same recorded situations, from the first model's fights and kept in a file, and measures the mean probability of two habits:

- *Early running:* weapon loaded, no enemy in range, moves away.
- *Not shooting:* weapon loaded, an enemy in range, moves or waits.

Both are flat in the first training: their mean was 0.426, 0.401 and 0.449 at 2.5, 4.0 and 5.0 million decisions. A single model swings by about 12%, so averages are compared:

- The start value is the average of these three snapshots (0.425), measured again on the file.
- The value of a continuation is the average of its last three snapshots. The first two are left out, because the falling rate is still high then.

"Better" means that the mean of the two habits is at most 3/4 of the start value, with neither habit more than 5% above its own. "Clearly better than constant" means at most 4/5 of the constant one's mean.

| Falling rate | Constant rate | Then |
|---|---|---|
| better, and clearly better than constant | any | full trainings with the falling rate, against constant ones |
| any other result | better | train longer at the constant rate |
| not better | not better | start from the kiting rule's play |
| better, but not clearly better than constant | not better | unclear: repeat both with another seed |

The average of the five snapshots' tests is reported too. If the chosen continuation wins at least 10 points less than the first run's 67%, we do not go on with it, whatever the habits say.

One run of each is a screening, not proof: another seed could turn out differently.
