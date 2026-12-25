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
