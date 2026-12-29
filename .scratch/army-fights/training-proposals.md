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

**Withdrawn as the next step** on 2026-12-25, see 3. `--fall-from` is built and off by default.

**Why:** it is 3e-4 until the end, and the policy swings: the last five snapshots of the first training won 57% to 82%, and training fights fell from 70% to 27% and back within 250,000 decisions. Smaller steps are a likely way to calm this, not a proven one. They can also slow the learning.

**What:** constant for the first half, then in a straight line to a tenth.

**Cost:** no extra time. To know whether it helps takes several trainings with and without it, about 45 minutes each: one training proves nothing (see `docs/lessons.md`).

### First step: two continuations of the first model

**Not run.** The test with one Marine below came out against it. The final model of `army/first` goes on for 2,000,000 decisions, twice: once with the rate falling from 3e-4 to 3e-5 over the whole continuation, once at the constant 3e-4, to tell the falling rate from training longer. Both get the state of the optimizer, the same seed and the same maps.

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

## 3. Start from the kiting rule's play

**Built, no training run. The user decides.** What the first tries showed, and what they change in this plan, is in section 6.

**Why:** the first model runs before contact, and training cannot lead it out by small steps. Inputs overruled the early running for one Marine only (576 fights each, drawn actions; 95% ranges; details in `research/retreat.md`):

| Overruled for | That Marine's own reward |
|---|---|
| One Marine, early running | -0.40 (-0.45 to -0.35); it lives in 3% of fights instead of 48% |
| One Marine, not shooting | +0.03 (-0.02 to +0.07), unclear |
| One Marine, both | -0.34 (-0.39 to -0.28) |
| All ten Marines, both | +0.84 each (first choices, 144 fights on Pylon) |

So it pays only if all stop together. A smaller learning rate does not change that.

**First, a check without training:** does one Marine gain by running while the other nine stand and shoot? Nine Marines play `kite`; the tenth plays either `kite` too or the first model as it is, in the same fights. The limit, fixed before the test, is the 95% range of the difference in the tenth Marine's own discounted reward:

- All below zero: running alone loses, so standing together is stable and the plan can work.
- All above zero: training would lead the army back to running. The reward must then change too (more of it for the army, `OWN_PART`).
- Zero inside: unclear, so the drift limit below has to decide in the training itself.

**What:**

1. Record the kiting rule (`kite` in `tests/test_view_in_game.py`) in `army_env.py`: 10 Marines against 20 Zerglings on the four training maps, about 300 fights.
2. Teach a new network to choose the same actions, and its estimate of the coming reward from the same fights. Otherwise bad estimates could undo the copy in the first updates.
3. Test the copy, 288 fights both ways. If it wins less than 80% with its most likely actions, let the copy play, note what the kiting rule would have done there, and teach it again, once.
4. Train it as today for 2,000,000 decisions with five snapshots.

**What decides, written before any result:**

- *Drift back:* on the recorded situations, the mean of the two habits, averaged over the last three snapshots, is above the middle between the copy's value and 0.425. Then the plan has failed as it is.
- *Worth it:* no drift, and the average of the last five snapshots is at least 10 points above the first run's 67%.
- *Training adds something:* that average is also above the copy's own result. If not, we only have a copy of the kiting rule.
- The fights it did not train on are reported next to the first model's. The kiting rule is made for melee enemies, so 4 Zealots + 1 Stalker matter most here.

**Cost:** about 10 minutes to record, a few to teach, 15 to test the copy, 20 to train and 35 for the final tests: about 1.5 hours for one run, one container with a game at a time except during training. One run is a first look; a claim needs three, about 4 hours.

**Fail early:** the copy's own test comes after about half an hour. If it wins less than 80% even after the second lesson, no training starts. The drift can be measured on each snapshot, so a run can be stopped after 800,000 decisions, about 8 minutes, if the habits are already above the limit.

**Zealots and a Stalker from the start? Not in the first run.** It would spoil the comparison with the first model, which saw only Zerglings: we could not tell whether the start or the enemies made the difference. The first run shows what the copy is worth on them as an untrained fight. The kiting rule won 67% of 24 such fights on Pylon in `army_env.py`; the 40% in `docs/facts.md` belong to the focus-fire script. The run after that should train on both, whichever start is chosen: the first model wins only 3% there.

**Limits:** the model starts from a hand-written habit that suits melee enemies. Whether it can unlearn it against ranged ones is open.
## 4. Train from scratch with hidden enemies

**Built, not run. The user decides.** Suggested by the Orchestrator.

**Why:** Marines cannot run from enemies they do not see, and that holds for all ten at once, so nobody has to stop alone. It is also how a real game works, so goal 1 needs it anyway. The final model of the first training, never trained this way, wins more with hidden enemies (144 fights each, six maps, most likely action):

| Enemies | All visible | Hidden (`--fog`) |
|---|---|---|
| 20 Zerglings | 59% | 74% |
| 25 Zerglings | 15% | 19% |
| 4 Zealots + 1 Stalker | 3% | 4% |

**What:** `python train.py second --fights "10 Marine vs 20 Zergling" --fog`. The option is built, off by default, and also reaches all tests of the run. Checked in the real game: training and test see and order exactly the same (1,248 decisions). The reward still counts damage to every enemy. Otherwise as the first training: 5,000,000 decisions against 20 Zerglings, a constant learning rate.

**What it is compared with:** the last five snapshots of the first run, tested in the same way: hidden enemies, the four training maps, 96 fights for each fight and snapshot, most likely action. The final models of both are also compared with drawn actions.

**What decides.** Written on 2026-12-25 before the first run's snapshots were tested with hidden enemies. All numbers are averages over the last five snapshots.

| Measure | Success |
|---|---|
| 20 Zerglings (trained) | at least 10 points more wins than the first run |
| 25 Zerglings, 4 Zealots + 1 Stalker (not trained) | neither more than 5 points below the first run |
| Early running and not shooting: mean probability on the same recorded situations, last three snapshots | at most 3/4 of the first run's |

- All three: hidden enemies become the normal way to train, and the next run adds Zealots and a Stalker.
- More wins, but the habits stay: the same, and starting from the kiting rule's play with hidden enemies is tried next.
- Fewer than 10 points more wins: no success. Then start from the kiting rule's play, with hidden enemies.
- *Fail early:* the first run won 61% at 2.5 million decisions with all enemies visible. If this one averages below 40% over its snapshots at 2.0, 2.5 and 3.0 million, it is stopped.

The situations for the habits were recorded with hidden enemies, from fights of the first run's snapshots: `runs/army/first/habits/first-hidden.npz`. Start values, as averages of the snapshots at 2.5, 4.0 and 5.0 million decisions: early running 0.411, not shooting 0.531, mean 0.471. The new run must reach a mean of at most 0.353, with neither habit more than 5% above its own value. A third habit, moving away while no enemy is known (0.319), is reported but does not decide: the first model never trained without seeing enemies, and it was still falling. If the first run already wins more than 90% this way, 10 more points are not possible, and the limit has to be set again before the training.

**The first run, tested with hidden enemies.** Known only after the limits above were written:

| Snapshot | 3.0M | 3.5M | 4.0M | 4.5M | 5.0M | Average | The new run needs |
|---|---|---|---|---|---|---|---|
| 20 Zerglings | 60% | 68% | 84% | 66% | 77% | 71% | 81% |
| 25 Zerglings | 11% | 10% | 40% | 23% | 23% | 21% | at least 16% |
| 4 Zealots + 1 Stalker | 21% | 2% | 6% | 12% | 5% | 9% | at least 4% |

With all enemies visible the same snapshots average 67% against 20 Zerglings. So hiding enemies from a model trained without it helps by about 4 points on average, not by the 15 that the final model alone suggested.

**Cost:** about 45 minutes of training and 35 of tests, plus about 35 once for the first run's snapshots. Working out what is visible makes training a little slower; not measured in training.

**Limits:** it does not touch the second habit, holding fire with an enemy in range. Marines can still run once they see an enemy, about 9 away, with a range of 5. And the maps are dealt out evenly now, unlike in the first run, so part of a difference could come from that.

## Which first: 3 or 4?

| | 3: copy the kiting rule | 4: hidden enemies |
|---|---|---|
| New code | recording, copying, preparing the reward estimate | none, it is built |
| First answer after | half an hour (the copy), then about an hour | about 45 minutes, then 35 of tests |
| Goes at the early running | yes, by starting without it | yes, by taking away most of the chance |
| Goes at holding fire | yes | no |
| Bias to melee enemies | yes | no |
| Needed for goal 1 anyway | no | yes |

They do not exclude each other: the copy can be trained with hidden enemies later. The recommendation waits for the check with one running Marine.

## 5. Change the reward

**Built (`--own-part 0`), no training run. The user decides.** Meant as the step after hidden enemies, one change at a time.

**Why:** with today's reward, running early pays for one Marine while the other nine stand, because they take the hits. Inputs measured what one Marine gains, 576 fights per variant, 95% ranges, all enemies visible:

| | Today | Own damage dealt, shared damage taken | Everything for the army (`OWN_PART` 0) |
|---|---|---|---|
| Runs early while nine play the kiting rule | +0.126 | +0.051 (+0.038 to +0.064) | -0.004 (-0.012 to +0.005) |
| Stops running while nine play the first model | -0.427 | -0.352 (-0.406 to -0.298) | -0.166 (-0.219 to -0.112) |

**Which reward:** `OWN_PART` 0. Sharing only the damage taken had to bring the runner's gain below zero, by the limit fixed before the test, and did not: the runner lives longer and so also deals more damage.

**What to expect:**

- It makes running neutral, not costly, and it does not free an army that already runs: stopping alone still loses. So from scratch it may not be enough, and the kiting rule's play as the start is the likely step after it, or together with it if the user prefers.
- A unit no longer sees directly what its own shots did, so learning gets noisier. Not measured. It should matter more with forty units than with ten.

## 6. What copying the kiting rule gave, and a new plan for it

`python train.py NAME --copy kiting --lessons 2 --decisions 0` teaches a new policy the rule and stops. Lesson 1: the rule plays. Lesson 2: the pupil plays, and learns what the rule would have done there. Then the pupil plays once more to learn what its own play earns.

Small tries on 2026-12-25, taught only on 10 Marines against 20 Zerglings, all enemies visible, four training maps, 96 fights each, most likely action:

| | 20 Zerglings | 25 Zerglings | 4 Zealots + 1 Stalker |
|---|---|---|---|
| Copy, 2 lessons of 60 fights | 99% | | |
| Copy, 2 lessons of 120 fights, about 2 minutes | 100% | 9% | 58% |
| First model, average of its last five snapshots | 67% | not tested | not tested |
| First model, the same with hidden enemies | 71% | 21% | 9% |

- **The second lesson matters.** After the first one the pupil won 15% to 50% with drawn actions, after the second 92% to 98%: small mistakes lead to situations that the rule never shows.
- **Normal training goes on from there without damage,** at least for 100,000 decisions with `--own-part 0`: 96% of the latest 143 training fights, and 98% of 96 in the test. That is far too short to see a drift back to running.
- **It is a copy, not something the training found.** These numbers say nothing about how well our training learns.

**So the limits in section 3 no longer fit:** the copy already wins 100% of what it was taught, so training on 20 Zerglings can not add anything. The question is now whether training makes the copy better at fights the rule does not solve.

**Proposal,** with three corrections from Inputs. Two runs, one after the other:

1. `army/copy`: a copy taught on 20 Zerglings and on 4 Zealots + 1 Stalker, 2 lessons of 300 fights, `--own-part 0`, `--decisions 0`.
2. `army/third --from` that copy: 5,000,000 decisions on both fights, `--own-part 0`. 25 Zerglings stay a test only.

The training is compared with its own copy, so the training is the only difference. The copy plays 480 fights of each kind (`--repeat 5`) before the training starts, as many as the last five snapshots together: with 96, its result would be uncertain by 10 points, as much as the limit. A difference between 480 and 480 fights is uncertain by about 6 points.

| Average of the last five snapshots | Success |
|---|---|
| 4 Zealots + 1 Stalker, won | at least 10 points above the copy |
| 20 Zerglings, won | at least 90% |
| 25 Zerglings (not trained) | enemy value killed at most 5 points below the copy. Wins are only reported: near 9% they can hardly fall |
| Habits against 20 Zerglings (Inputs' probe): mean of early running and not shooting, average of the last three snapshots | below 0.231 on situations from the first model's fights, and below 0.193 on those from the copy's. These are the middles between the copy (0.026 and 0.023) and the first model (0.435 and 0.363) |

If the copy already wins more than 85% against 4 Zealots + 1 Stalker, 10 more points are hardly possible, and the limit is set again before the training. The habits are not judged against the Stalker: moving away with a loaded weapon can be right there.

Stopped early if 20 Zerglings fall below 80% in two snapshots in a row.

**The copy, measured before the training:** `army/copy` from commit a6be1d0, 480 fights each, most likely action, all enemies visible, four training maps.

| | Won | Enemy value killed | So the training must reach |
|---|---|---|---|
| 20 Zerglings | 99.8% | 100% | 90% won |
| 4 Zealots + 1 Stalker | 46.0% ± 4.5 | 78% | 56% won |
| 25 Zerglings (never shown) | 10.0% | 73.5% | 68.5% killed |

**Weak point, found by Inputs before the training:** the copy never runs early, not even by chance (probability 0.000). So passing the limit for the habits will not prove that `--own-part 0` keeps the Marines standing, and other play that the copy never tries may be just as hard to discover. `updates.jsonl` therefore records the entropy, which says how much the policy still tries.

If the run ends less than 10 points above the copy against 4 Zealots + 1 Stalker, Inputs' `explore_probe.py` says how to read it. It asks the last three snapshots about the same 10,000 recorded decisions of the copy in this fight (`runs/army/first/habits/copy-decisions.npz`) and plays nothing:

- *Rare tries:* the probability of all actions that the copy gives less than 1%. The copy: 0.25%. The first model: 83%.
- *Moved:* how often the most likely action is no longer the copy's. The first model: 90%.

| Average of the last three snapshots | Reading |
|---|---|
| rare tries below 1% and moved below 10% | it did not explore: more exploration comes next (`ent_coef`, now 0.01), not another reward |
| rare tries above 2%, or moved above 20% | it explored and found nothing better: more `ent_coef` is not the obvious next step |
| in between | unclear |

The limits are a judgement, not derived from noise. The entropy in `updates.jsonl` is only an early sign, because it can stay level while the policy moves to other actions. If the snapshots at 1 and 2 million decisions are both still in the first row, the user is told then; the run goes on.

**Time:** about 10 minutes for the copy, 35 for its 1,440 fights, 15 for Inputs' start values, 45 to train and about 35 for the final tests: a bit over two hours.

**What it can not tell:** the start, the reward and the enemies all differ from the first training. Against the copy it is a clean test of whether training adds something. Against the first model it does not say which of the three helped.

## 7. The first run from the kiting start: stopped early by its rule

`army/third`, from commit 192b85f on 2026-12-25, stopped at 1,424,336 decisions of 5,000,000, because two snapshots in a row were below 80% on 20 Zerglings. Everything is saved, and `--resume` can go on.

| 96 fights each, most likely action | Copy (480 fights) | 502,574 | 1,006,884 | Limit at the end |
|---|---|---|---|---|
| 20 Zerglings | 99.8% | 52% | 58% | 90% |
| 4 Zealots + 1 Stalker | 46% | 69% | 96% | 56% |

Won in training, with drawn actions, by hundred thousand decisions from the start (about 70 fights each):

| | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 20 Zerglings | 82 | 68 | 42 | 24 | 26 | 34 | 31 | 31 | 22 | 27 | 44 | 51 | 54 | 52 |
| 4 Zealots + 1 Stalker | 37 | 32 | 42 | 32 | 53 | 63 | 80 | 68 | 83 | 94 | 98 | 89 | 84 | 83 |

- **Training found better play than the rule against Zealots and a Stalker.** That is far beyond chance.
- **It forgot most of the copied play against Zerglings,** over about 350,000 decisions, not in one update, and had won back about half of the loss when it was stopped.
- **The estimate of the coming reward is not the likely cause:** it explained 83% to 92% of the returns in the first 130,000 decisions. Value loss and clip fraction were not recorded.
- **Updates that were too large may have helped:** the first moved the policy by 0.071 (KL) and one near 132,000 by 0.060, against a target of 0.03. The others were near 0.02 to 0.03.
- **Learning one fight at the cost of the other is likely, but not the whole story.** An earlier copy, trained for 100,000 decisions on Zerglings alone, still won 95% of them; here it was 82% after as many. But Zealots + Stalker did not gain either in the first 400,000.

### What to do next

Inputs found the loss in two mistakes with a loaded weapon: stepping away from an enemy within 2, and not shooting at the weakest (`research/third-run.md`). A Marine that avoids them gains by it also with `--own-part 0`, so the reward stays.

1. **Go on with `army/third`, unchanged** (`--resume`, still 3e-4, from the same commit). Zergling wins in training rose from about 24% to 55% between 0.9 and 1.2 million decisions, and then stood at 52%. So a recovery is real, but it is open whether it goes on. The run is also what a new start is compared with.
   - Stopped if the snapshots at 2.5 and 3.0 million decisions average below 80% on 20 Zerglings.
2. **If it stops, or ends below its limits: a new start from the same copy with `--rate 1e-4`.** Everything else as in `army/third`. In a check of 40,000 decisions the updates were about a quarter as large (KL 0.004 to 0.011).
3. If that loses the shooting too: a term that holds the policy near the copy and fades.

Two limits are added to those in section 6, both measured by Inputs in the model's own 96 fights against 20 Zerglings on Pylon, first choice, on the final model:

- moves with a loaded weapon and an enemy within 2: at most 10% (the copy 1%, the snapshot at 1.01 million 45%)
- loaded shots with something in range that go at the weakest: at least 65% (the copy 82%, the snapshot 44%)

### How `army/third` ended

It went on on 2026-12-26 and was stopped by its rule at 3,405,615 decisions: 62.5% on 20 Zerglings over the snapshots at 2.5 and 3.0 million, with 80% needed. 96 fights a snapshot:

| Decisions | 20 Zerglings | 4 Zealots + 1 Stalker |
|---|---|---|
| the copy it started from (480 fights) | 99.8% | 46% |
| 0.5 million | 52% | 69% |
| 1.0 million | 58% | 96% |
| 1.5 million | 80% | 90% |
| 2.0 million | 49% | 90% |
| 2.5 million | 67% | 96% |
| 3.0 million | 58% | 88% |
| last five: average (lowest to highest) | 62.5% (49 to 80) | 92% (88 to 96) |

- The recovery on Zerglings did not last: it goes up and down between snapshots.
- At 2.5 million both shooting limits were missed on Zerglings (Inputs): 24% moves with a loaded weapon and an enemy within 2 (at most 10% wanted), 34% of shots at the weakest (at least 65% wanted).
- The policy became steadily more random: entropy 0.43 on average in the first 500,000 decisions, 1.10 after 3.0 million. Whether that is a cause is not tested.

### The next training: `army/fourth`

From the same copy, with `--rate 1e-4`. Everything else as in `army/third`.

    python train.py fourth --from runs/army/copy/model.zip --own-part 0 --rate 1e-4 \
        --fights "10 Marine vs 20 Zergling" "10 Marine vs 4 Zealot + 1 Stalker"

- Time: about 40 minutes of training, 80 to 90 with all tests.
- Stopped at 1.0 million if, at both 0.5 and 1.0 million, less than 65% of the loaded attacks go at the weakest Zergling and 20 Zerglings are won below 80%. Added just after the start, before the first snapshot existed. `army/third` had 44% and 58% at 1.0 million, the copy has 82% and 99.8%.
- Stopped if the snapshots at 2.5 and 3.0 million decisions average below 80% on 20 Zerglings.
- Limits: those of section 6 and the two shooting limits above, the one on moves only against Zerglings: against Zealots the better snapshots move often with a loaded weapon.

**Expected for the entropy, written before the start.** In `army/third` it averaged 0.43, 0.54, 0.65, 0.77, 0.83 and 1.01 over each 500,000 decisions up to 3.0 million. The bonus for staying undecided (`ent_coef` 0.01) is the same in `army/fourth`, so I expect the same rise, only slower: about 0.5 at 1.5 million and 0.6 to 0.8 at 3.0 million. What each outcome would say:

- It rises more slowly and Zergling wins fall as it rises: the bonus is a likely cause, and the smaller rate only delays the loss.
- It rises as fast as in `army/third`: the smaller rate does not help against it.
- It stays flat and the shooting is lost all the same: the bonus is not the cause.

**The next candidate, if `army/fourth` fails with rising entropy: a smaller bonus,** `--entropy 0.001` instead of 0.01, everything else as in `army/fourth`. Its risk: the copy is already sure of its choices, and with less exploration it may not learn what wins against the Zealots. It gets its own plan and stop rule before it starts.

### How `army/fourth` ended

5,000,011 decisions on 2026-12-26, commit e241703, about 47 minutes. Average of the last five snapshots, 480 fights for each kind, most likely action, all enemies visible, training maps:

| | Limit | The copy | `army/third` | `army/fourth` | |
|---|---|---|---|---|---|
| 20 Zerglings, won | at least 90% | 99.8% | 62.5% | 99.8% (99 to 100) | met |
| 4 Zealots + 1 Stalker, won | at least 56% | 46% | 92% | 99% (98 to 100) | met |
| 25 Zerglings (not trained), enemy value killed | at least 68.5% | 73.5% | not tested | 89% | met |
| 25 Zerglings, won | none | 10% | not tested | 52% (35 to 62) | |
| Early running and not shooting, on the first model's / the copy's situations | below 0.231 / 0.193 | 0.026 / 0.023 | not measured | 0.024 / 0.045 | met |
| Moves with a loaded weapon and a Zergling within 2, final model | at most 10% | 1% | 11% at 3.0 million | 2% | met |
| Loaded attacks at the weakest Zergling in range, final model | at least 65% | 82% | 29% at 3.0 million | 56% | **missed** |

- The final model, 288 fights each: 99% and 100% with its most likely actions, 93% and 99% with drawn ones.
- **The aim still got worse, only more slowly,** and levelled off from 2.5 million. It wins all the same, so the limit was stricter than this fight needs. How the model makes up for it is not measured.
- **Entropy** rose from 0.34 to 0.54 at 3.0 million and 0.75 at the end; 0.6 to 0.8 at 3.0 million was expected. It rose without a loss of wins.
- One run. Whether the learning rate is the reason is checked in 8.1.

## 8. What comes after `army/fourth`

Written on 2026-12-26 while `army/fourth` was still training, before its final tests. One training at a time, each within 2 hours. Times are estimates from 2.5 minutes for 96 fights and about 2,200 decisions a second.

### 8.1 Is it the learning rate? Four short runs, about 75 minutes together

One run with each rate does not show it: another seed might swap them. Full repeats take about 80 minutes each and are not needed, because the two runs differed early: 52% against 97% on 20 Zerglings at 0.5 million decisions, 58% against 92% at 1.0 million.

- Seeds 1 and 2, each with `--rate 1e-4` and with the old 3e-4. From the same copy, otherwise as `army/fourth`, but `--decisions 1500000 --snapshots 3 --quick`: about 12 minutes of training and 5 more of tests each.
- **Measured:** the average of the three snapshots on 20 Zerglings. For seed 0 it is 95% with 1e-4 (97, 92, 96) and 63% with 3e-4 (52, 58, 80).
- **We say that the smaller rate fixed it** if both new runs with 1e-4 average at least 90% and both with 3e-4 stay below 80%. Then all three runs of one kind are better than all three of the other, which chance alone gives in 1 of 20 cases.
- **Anything else:** we say only what the runs won, and look at the seeds that broke the pattern.
- **Order:** seed 1 with 1e-4, seed 1 with 3e-4, seed 2 with 1e-4, seed 2 with 3e-4. Runs `army/rate-1e-4-seed-1` and so on, from commit 83f4aaa.
- **Stop rule:** if the first new run with 1e-4 averages below 80%, the other three are not needed: the rate is no reliable cure.
- **It does not show** that it holds for another copy, or over 5 million decisions. Every later training at 1e-4 tells us more about the second.

**Result: we may not say that the smaller rate fixed it.** Run on 2026-12-26, commit 83f4aaa. Wins at 0.5 / 1.0 / 1.5 million decisions, 96 fights each, and their average:

| Rate | Seed | 20 Zerglings | Average | 4 Zealots + 1 Stalker | Average |
|---|---|---|---|---|---|
| 1e-4 | 0 (`army/fourth`) | 97, 92, 96 | 95% | 51, 82, 99 | 77% |
| 1e-4 | 1 | 97, 95, 100 | 97% | 69, 81, 90 | 80% |
| 1e-4 | 2 | 82, 93, 91 | 88.5% | 71, 86, 85 | 81% |
| 3e-4 | 0 (`army/third`) | 52, 58, 80 | 63% | 69, 96, 90 | 85% |
| 3e-4 | 1 | 89, 93, 88 | 90% | 96, 76, 85 | 86% |
| 3e-4 | 2 | 76, 49, 69 | 65% | 96, 94, 91 | 93% |

- Both limits were missed: seed 1 with 3e-4 averaged 90%, not below 80%, and seed 2 with 1e-4 averaged 88.5%, not at least 90%.
- **What the runs do suggest:** 1e-4 won more against Zerglings with each of the three seeds, by 32, 8 and 24 points, and none of its runs collapsed, while two of three with 3e-4 did. By the order of the six averages alone, chance gives a result this good in 2 of 20 cases, so it is likely but not shown.
- **It has a price:** 3e-4 won more against the Zealots with each seed, by 6 to 13 points. `army/fourth` caught up after 1.5 million decisions.
- Entropy at 1.25 to 1.5 million: 0.49 to 0.51 with 1e-4, 0.67 to 0.81 with 3e-4.
- We keep 1e-4 for the next training.

### 8.2 The final model on maps it never saw, about 70 minutes of tests

Magannatha and Ultralove, all three first-training fights, 144 each: 4 places of 3 kinds, both sides, 3 times. `--fights` with the three fights, `--kinds open choke ramp --maps MagannathaAIE_v2 UltraloveAIE_v2 --repeat 3`.

| Player | All visible | Hidden enemies |
|---|---|---|
| final model of `army/fourth` | yes | yes |
| the copy it started from | yes | yes |
| the kiting rule itself | yes | yes |
| attack-moving | yes | the same: it does not look at enemies |

Seven tests of 432 fights, about 10 minutes each; two at a time while no training runs, about 40 minutes. The kiting rule is chosen with `--policy kiting`.

**Results,** wins in 144 fights each, final model of `army/fourth`:

| Player | 20 Zerglings | 25 Zerglings | 4 Zealots + 1 Stalker |
|---|---|---|---|
| `army/fourth` | 99% | 55% | 100% |
| `army/fourth`, hidden enemies | 98% | 51% | 100% |
| the copy | 100% | 12% | 49% |
| the copy, hidden enemies | 99% | 15% | 53% |
| the kiting rule | 100% | 15% | 54% |
| the kiting rule, hidden enemies | 99% | 8% | 58% |
| attack-moving | 15% | 4% | 8% |

Both limits below are met: nothing is lost on new maps, and it wins 46 points more than the rule against the Zealots. Hidden enemies cost it 4 points at most, within chance.

- **Holds on new maps:** at most 10 points fewer wins than on the training maps in each trained fight.
- **Learned more than the rule:** at least 10 points more wins than the kiting rule against 4 Zealots + 1 Stalker.
- 144 fights are uncertain by about 8 points near 50% and 4 near 95%.
- These maps report, they do not choose: no training and no snapshot is picked by them.

### 8.3 The next harder training

**First a look, no training:** the final model of `army/fourth` on the nine larger fights of `army_test.py` that may be trained on, 96 each on the four training maps, with hidden enemies: about 25 minutes. It has never commanded a Marauder, faced a Roach or fought an equal army of Marines. This says which fights are worth training: those it wins between 10% and 90%.

**The order I propose:**

1. **Hidden enemies and more kinds of fights: `army/fifth`,** from the final model of `army/fourth`, `--fog --rate 1e-4 --own-part 0`.
   - Hiding enemies gets a run of its own only if 8.2 shows that it costs the model more than 5 points in a trained fight. If it costs less, there is nothing for that run to gain, and hidden enemies simply become the normal setting, together with the new fights.
   - **8.2 decided it:** 1 point on 20 Zerglings, 0 on the Zealots. So both come together.
   - Four fights: the two trained ones, so that we notice forgetting, 10 Marines against 10 Marines, and one with Marauders against 7 Roaches + 16 Zerglings. The look above can change the last two.
   - 4,000,000 decisions, 5 snapshots, `--quick`, then the final model once, most likely action, 288 fights each: about 30 minutes of training and 90 to 110 in all. The full tests at the end would take it past 2 hours.
   - Stopped if one of the two old fights falls below 80% in two snapshots in a row.
   - Success, average of the last three snapshots: both new fights at least 10 points above what the final model of `army/fourth` wins there, both old ones at least 90%.
   - **Start:** the final model of `army/fourth`, not a new copy. It beats the kiting rule by 40 points and more on what the rule solves badly, and a new copy would throw that away. The rule is made for melee enemies: `focus-fire`, which steps back in the same way, wins no more than attack-moving with 10 Marines and 5 Marauders on both sides (45% and 54%). It has never commanded a Marauder. If the look shows that it wins less than attack-moving in every fight with Marauders, we decide about the start again.
   - **Time:** one game with 40 units on the map makes 153 to 165 decisions a second, with 20 units 194 to 206 (`docs/facts.md`). So I expect about four fifths of the speed of `army/fourth`: 40 to 45 minutes for 4,000,000 decisions. Tests of larger fights take longer too, perhaps 3 to 3.5 minutes for 96. In all 100 to 115 minutes. The look measures the tests' part, and if it does not fit, the run gets 3,000,000 decisions.
   - **Judged afterwards by the three held-out fights,** 144 each on all six maps, hidden enemies, before (`army/fourth`) and after. It takes no part in choosing a model or a setting. Known for all enemies visible, attack-moving / `focus-fire`: 14 Marines + 3 Marauders on both sides 49% / 49%, 7 Banelings + 18 Zerglings 33% / 97%, 7 Adepts + 3 Stalkers 63% / 73%. The kiting rule still has to play them.
2. **An enemy ability: Banelings.** Needs a new fight, because Banelings with 18 Zerglings against Marines and Marauders are held out for testing. For example 10 Marines against Zerglings and 3 or 4 Banelings, sized so that attack-moving wins some but not most. Nothing else has to be built. The kiting rule bunches the Marines, which is wrong here, so this also shows whether the model can leave what it was taught.
3. **Our ability: Stimpack.** The policy can order it, but the test fights do not give our army the upgrade yet: that has to be built and checked first. It needs fights that are hard without it, and the policy has never tried it, so it may have to be shown how.

**Why Banelings before Stimpack:** they need less to be built, and stepping away is an action it already uses, while Stimpack is one it has never tried.

**A smaller entropy bonus** (section 7) is no longer next. It stays ready if a later run loses its shooting while entropy rises.

## 9. The next training: `army/fifth`, equal Terran armies

**The look at larger fights,** 2026-12-26. The final model of `army/fourth`, which only ever trained with 10 Marines against 20 Zerglings and 4 Zealots + 1 Stalker, 96 fights each on the training maps. The scripts played at the same places. The model only knows enemies that its units could see, the scripts always know all.

| Ours | Enemy | Attack-moving | `focus-fire` | `army/fourth`, hidden enemies |
|---|---|---|---|---|
| 16 Marines | 34 Zerglings | 19% | 100% | 99% |
| 16 Marines | 5 Roaches, 14 Zerglings | 90% | 100% | 100% |
| 12 Marines, 4 Marauders | 7 Roaches, 16 Zerglings | 79% | 96% | 100% |
| 16 Marines | 8 Zealots | 21% | 79% | 100% |
| 16 Marines | 5 Zealots, 3 Stalkers | 48% | 80% | 100% |
| 12 Marines, 4 Marauders | 7 Zealots, 3 Stalkers | 29% | 57% | 84% |
| 10 Marines | the same | 51% | 66% | **40%** |
| 20 Marines | the same | 44% | 64% | **40%** |
| 10 Marines, 5 Marauders | the same | 55% | 42% | **45%** |

- **It carries over** to larger armies, to Roaches and to Marauders of our own, none of which it trained with. Against Zerg and Protoss it is as good as the better script or better.
- **Its gap is an equal Terran army:** 42% over the three fights, where attack-moving wins 50%. Each of these differences alone could be chance, 288 fights together are uncertain by about 6 points.
- So most of the fights planned in 8.3 have nothing left to teach. 7 Roaches + 16 Zerglings are out.

**The training.** From the final model of `army/fourth`, 4,000,000 decisions, 5 snapshots, hidden enemies:

    python train.py fifth --from runs/army/fourth/model.zip --fog --own-part 0 --rate 1e-4 --decisions 4000000 --snapshots 5 \
        --fights "10 Marine vs 10 Marine" "10 Marine + 5 Marauder vs 10 Marine + 5 Marauder" \
                 "12 Marine + 4 Marauder vs 7 Zealot + 3 Stalker" "10 Marine vs 20 Zergling"

The first two are its gap, the third has room above 84%, the fourth shows whether it forgets. 20 Marines on both sides stay untrained, to see whether what it learns carries over. Against `army/fourth` this changes two things together, the fights and the hidden enemies: 8.2 showed that hiding them costs almost nothing.

**Success,** average of the last three snapshots, 96 fights for each snapshot and fight, hidden enemies, written before the start:

| | Now | Limit |
|---|---|---|
| The two equal Terran fights together | 42% | at least 63%, 10 points above attack-moving |
| Each of them | 40% and 45% | above attack-moving: 51% and 55% |
| 12 Marines, 4 Marauders against 7 Zealots, 3 Stalkers | 84% | at least 80% |
| 20 Zerglings | 98% | at least 90% |

**Stopped early** if one of these holds:

- 20 Zerglings are below 80% in two snapshots in a row.
- The snapshots at 2.4 and 3.2 million average below 50% in the two equal Terran fights: then it has not even reached attack-moving.

**Time:** 45 to 60 minutes of training, because the armies are larger, and 100 to 115 in all with the usual final tests. If the final tests would take it past 2 hours, the ones with drawn actions are left out, and that is said.

**Afterwards, reported but not used to choose anything:** the nine larger fights again, about 12 minutes, and the three held-out fights on all six maps, 144 each, for `army/fourth`, `army/fifth` and the kiting rule, about 6 minutes each.

**If it fails:** equal armies may need something the policy has not tried, such as pulling hurt units back or spreading out before contact. Then we first look at how it loses these fights.

### How `army/fifth` ended

4,000,055 decisions on 2026-12-26, commit ec28bbf, 35 minutes of training. **It missed its main limit and met the others.** Average of the last three snapshots, 288 fights of each kind, hidden enemies:

| | Before | Limit | Result | |
|---|---|---|---|---|
| The two equal Terran fights together | 42% | at least 63% | 59% | **missed** |
| 10 Marines on both sides | 40% | above 51% | 59% | met |
| 10 Marines, 5 Marauders on both sides | 45% | above 55% | 59% | met |
| 12 Marines, 4 Marauders against 7 Zealots, 3 Stalkers | 84% | at least 80% | 80.2% | met, just |
| 20 Zerglings | 98% | at least 90% | 95.5% | met |

By snapshot, 96 fights each:

| | 0.8M | 1.6M | 2.4M | 3.2M | 4.0M | Final model, 288 fights |
|---|---|---|---|---|---|---|
| 10 Marines on both sides | 27% | 51% | 48% | 59% | 70% | 72% |
| 10 Marines, 5 Marauders on both sides | 43% | 46% | 59% | 59% | 57% | 62% |
| 7 Zealots, 3 Stalkers | 93% | 95% | 69% | 92% | 80% | 84% |
| 20 Zerglings | 96% | 91% | 98% | 100% | 89% | 87% |

- The equal fights were still rising at the end.
- The final model forgot a little: 87% on 20 Zerglings, 98% before.
- Entropy rose from 0.80 to 1.20.

**Fights it never trained on,** hidden enemies. The nine larger fights on the training maps, 96 each, are those in the table above:

| | `army/fourth` | `army/fifth` |
|---|---|---|
| 20 Marines on both sides | 40% | 55% |
| 16 Marines against 5 Zealots, 3 Stalkers | 100% | 86% |
| 16 Marines against 34 Zerglings | 99% | 95% |
| 16 Marines against 8 Zealots | 100% | 99% |
| both fights with Roaches | 100% | 100% |

**The three held-out fights,** 144 each, six maps. The scripts' numbers are those of `docs/facts.md`:

| | Attack-moving | `focus-fire` | Kiting rule | `army/fourth` | `army/fifth` |
|---|---|---|---|---|---|
| 14 Marines, 3 Marauders on both sides | 49% | 49% | 59% | 44% | 60% |
| 12 Marines, 4 Marauders against 7 Banelings, 18 Zerglings | 33% | 97% | 96% | 99% | 97% |
| 12 Marines, 4 Marauders against 7 Adepts, 3 Stalkers | 63% | 73% | **76%** | 33% | 56% |

- What it learned about equal armies carries over to armies it never saw, but only to the level of the kiting rule, which nobody trained.
- **Against Adepts it is worse than every script.** So the gap is not only an equal Terran army, but probably ranged enemies in general.
- Banelings need no training of their own in this fight.

**The bar: the kiting rule in the nine larger fights,** 96 each, training maps, hidden enemies. Run afterwards, because the held-out fights showed that it is hard to beat:

| Ours | Enemy | Kiting rule | `army/fourth` | `army/fifth` |
|---|---|---|---|---|
| 10 Marines | the same | 74% | 40% | 74% |
| 20 Marines | the same | 71% | 40% | 55% |
| 10 Marines, 5 Marauders | the same | 61% | 45% | 60% |
| 16 Marines | 34 Zerglings | 98% | 99% | 95% |
| 16 Marines | 5 Roaches, 14 Zerglings | 100% | 100% | 100% |
| 12 Marines, 4 Marauders | 7 Roaches, 16 Zerglings | 97% | 100% | 100% |
| 16 Marines | 8 Zealots | 89% | 100% | 99% |
| 16 Marines | 5 Zealots, 3 Stalkers | 85% | 100% | 86% |
| 12 Marines, 4 Marauders | 7 Zealots, 3 Stalkers | 72% | 84% | 86% |

- In equal Terran fights `army/fifth` has only caught up with the rule, and with 20 Marines it is behind it.
- **The copy does not play like the rule here.** It was taught on Zerglings and 4 Zealots + 1 Stalker only, and in the same nine fights it wins 47, 46, 49, 99, 100, 90, 78, 83 and 41%, in the order of the table. So `army/fourth` did not lose the rule's skill against equal armies in training: the copy never had it.

**Most likely and drawn actions** of the final model, 288 fights each, hidden enemies:

| | Most likely | Drawn, as in training |
|---|---|---|
| 10 Marines on both sides | 72% | 30% |
| 10 Marines, 5 Marauders on both sides | 62% | 41% |
| 12 Marines, 4 Marauders against 7 Zealots, 3 Stalkers | 84% | 60% |
| 20 Zerglings | 87% | 61% |

`army/fourth` lost at most 6 points by drawing, in its own fights with all enemies visible. The training only sees drawn play, so it judged good moves in badly played fights.

**First fights it did not train on,** average of its five snapshots: 25 Zerglings 37% (21 to 46, the last one 21), 4 Zealots + 1 Stalker 97% (94 to 100, falling).

## 10. The next training: `army/sixth`, the same with a smaller entropy bonus

**Why.** Written on 2026-12-26, after `army/fifth`:

- Its drawn play, the only play the training sees, is far below its most likely play: 30% against 72% with 10 Marines on both sides. Entropy rose to 1.20.
- It lost aim on the way. Inputs replaced one part of its play at a time, 288 fights each: with every loaded shot at the weakest enemy it wins 12 points more (6 to 19) with 10 Marines and 5 Marauders on both sides, and 7 more (0 to 13) with 10 Marines. Arriving one by one costs it nothing, and nor, as far as can be seen, does holding fire.
- In `army/third`, `army/fourth` and `army/fifth` the aim faded while entropy rose. That fits, but does not prove, that the bonus for staying undecided is the cause.

**What.** The same command as `army/fifth`, from the same model, with one change, `--entropy 0.001` instead of 0.01:

    python train.py sixth --from runs/army/fourth/model.zip --fog --own-part 0 --rate 1e-4 --entropy 0.001 --decisions 4000000 --snapshots 5 \
        --fights "10 Marine vs 10 Marine" "10 Marine + 5 Marauder vs 10 Marine + 5 Marauder" \
                 "12 Marine + 4 Marauder vs 7 Zealot + 3 Stalker" "10 Marine vs 20 Zergling"

It starts from `army/fourth`, not from `army/fifth`: that one still aims well (75% of loaded shots at the weakest with Marauders, 55% in `army/fifth`), and `army/fifth` is then a clean comparison.

**The risk:** with less trying it may not find what `army/fifth` found, moving between shots with an enemy in range (21% to 23% of these decisions, `army/fourth` 0%).

**Success,** average of the last three snapshots, hidden enemies, 288 fights of each kind, written before the start:

| | `army/fifth` | Limit |
|---|---|---|
| The two equal Terran fights together | 59% | at least 63%, as before. The kiting rule: 68% |
| Each of them | 59% and 59% | above attack-moving: 51% and 55% |
| 12 Marines, 4 Marauders against 7 Zealots, 3 Stalkers | 80% | at least 80% |
| 20 Zerglings | 95.5% | at least 90% |

**Did the change do what it is for?** Final model, 288 fights both ways: drawn play at most 15 points below the most likely one in the two equal fights together (`army/fifth`: 31 points). If this is met but the wins are not, the noise was not what held the training back.

**Reported, no limits:** entropy; Inputs' share of shots at the weakest and movement between shots, on the first two snapshots and the final model, after the training because of the memory; the nine larger fights and the three held-out ones, above all the Adepts.

**Stopped early,** as before: 20 Zerglings below 80% in two snapshots in a row, or the two equal fights below 50% on average at 2.4 and 3.2 million.

**Time:** 35 minutes of training, 90 in all, as `army/fifth`. The nine and the held-out fights after it: about 20 minutes.

**One run each:** seeds changed results by up to 27 points in 8.1, so a small difference to `army/fifth` says nothing. Below 10 points we say that we do not know.

**If it fails:** a new copy, taught by the kiting rule on all kinds of fights, equal armies too, and trained from there. The rule wins 74, 71 and 61% in equal fights, and the present copy, never taught there, 46% to 49%.

### How `army/sixth` ended

4,000,040 decisions on 2026-12-26, commit d0b4d6e, 34 minutes of training. **It missed the main limit and one more.** The stop rule did not apply: 51.6% on the equal fights over 2.4 and 3.2 million, 50% needed. The training had ended before that was known. Average of the last three snapshots, 288 fights of each kind, hidden enemies:

| | Limit | `army/fifth` | `army/sixth` | |
|---|---|---|---|---|
| The two equal Terran fights together | at least 63% | 59% | 55% | **missed** |
| 10 Marines on both sides | above 51% | 59% | 58% | met |
| 10 Marines, 5 Marauders on both sides | above 55% | 59% | 52% | **missed** |
| 12 Marines, 4 Marauders against 7 Zealots, 3 Stalkers | at least 80% | 80% | 90% | met |
| 20 Zerglings | at least 90% | 95.5% | 97% | met |

By snapshot, the two equal fights together: 56, 47, 44, 59, 61%. `army/fifth`: 35, 48, 54, 59, 64%.

Final model, 288 fights each, most likely / drawn actions:

| | `army/fifth` | `army/sixth` |
|---|---|---|
| 10 Marines on both sides | 72 / 30% | 60 / 39% |
| 10 Marines, 5 Marauders on both sides | 62 / 41% | 61 / 49% |
| 12 Marines, 4 Marauders against 7 Zealots, 3 Stalkers | 84 / 60% | 94 / 85% |
| 20 Zerglings | 87 / 61% | 97 / 94% |

- **The noise fell, but not to the limit:** in the two equal fights drawn play is 17 points below the most likely one, at most 15 were wanted. `army/fifth`: 31.
- **The bonus was what raised the entropy:** it stayed at 0.73 to 0.78, and rose to 1.23 in `army/fifth`.
- **Whether it changes the equal fights is not known:** 4 points apart, below the 10 we set.
- It forgot less: 25 Zerglings, not trained, 56% at the last snapshot, `army/fifth` 21%.

Fights it never trained on, hidden enemies:

| | Kiting rule | `army/fourth` | `army/fifth` | `army/sixth` |
|---|---|---|---|---|
| Held out: 14 Marines, 3 Marauders on both sides | 59% | 44% | 60% | 59% |
| Held out: 7 Banelings, 18 Zerglings | 96% | 99% | 97% | 100% |
| Held out: 7 Adepts, 3 Stalkers | 76% | 33% | 56% | 49% |
| 20 Marines on both sides | 71% | 40% | 55% | 39% |
| 16 Marines against 5 Zealots, 3 Stalkers | 85% | 100% | 86% | 94% |
| 16 Marines against 34 Zerglings | 98% | 99% | 95% | 97% |
| 16 Marines against 8 Zealots | 89% | 100% | 99% | 100% |
| both fights with Roaches | 100%, 97% | 100% | 100% | 100% |

## 11. The next step: correct the aim, then train on

Written on 2026-12-26, before anything of it was run. It replaces the new copy that section 10 names as the way out: that copy would lose what the training has found.

**What wins equal fights,** measured by Inputs (`research/ranged-enemies.md`), 288 fights each:

- *Stepping back between shots.* `army/fifth` and `army/sixth` found it. Without it they win 15 to 22 points less. The kiting rule never does it against ranged enemies.
- *Aiming at the weakest enemy in range.* The kiting rule always does it. In every training so far it faded: 59% and 48% of the loaded shots of `army/sixth`, 70% and 75% of `army/fourth`. With perfect aim `army/fifth` wins 7 and 12 points more.

So neither teacher is good at both. The rule's aim and the model's movement together may be.

**Step 1: `army/aimed`, lessons only.** `army/sixth` is the pupil. In the two equal Terran fights a loaded unit with enemies in range learns to shoot the weakest (`--copy aim`). Everything else, and all of the other two fights, stays as `army/sixth` plays: it learns its own most likely actions there. 3 lessons of 180 fights, about 7 minutes.

*Changed after a first start:* with 300 fights a lesson, the examples of the third left less than 3 GB of memory free on the computer. The run was stopped before that lesson was learned, its model was never tested, and it started again with 180. The limits stay.

    python train.py aimed --from runs/army/sixth/model.zip --copy aim --copy-fights "10 Marine vs 10 Marine" "10 Marine + 5 Marauder vs 10 Marine + 5 Marauder" \
        --lessons 3 --lesson-fights 180 --decisions 0 --snapshots 0 --fog --own-part 0 --rate 1e-4 --entropy 0.001 --fights (the four of `army/sixth`)

*Only if perfect aim is worth it:* Inputs measures it on `army/sixth` first. If both fights together gain less than 5 points, or the 95% range of the gain reaches 0, the whole kiting rule teaches in the equal fights instead (`--copy kiting`), with the same limits.

*Measured before the start,* 288 fights each way: +8.9 points for both fights together (4.4 to 13.3), so the aim it is. 10 Marines 60% to 74%, 10 Marines + 5 Marauders 61% to 65% (alone unclear). Against 7 Zealots + 3 Stalkers 94% to 97%, unclear, and not taught.

*Limit before any training,* 288 fights of each kind, most likely actions, hidden enemies:

| | `army/sixth` | `army/aimed` must reach |
|---|---|---|
| The two equal Terran fights together | 61% | 66% |
| 12 Marines, 4 Marauders against 7 Zealots, 3 Stalkers | 94% | 88% |
| 20 Zerglings | 97% | 90% |

If it misses one, no training starts, and we look at why.

**Step 2: `army/seventh`,** training from `army/aimed` with the settings and fights of `army/sixth`, 4,000,000 decisions.

| Average of the last three snapshots | Limit |
|---|---|
| The two equal Terran fights together | at least 73%, 5 points above the kiting rule, and at least 5 points above `army/aimed` |
| 12 Marines, 4 Marauders against 7 Zealots, 3 Stalkers | at least 85% |
| 20 Zerglings | at least 90% |

- *Stopped early* if the two equal fights average below 60% at 1.6 and 2.4 million decisions: then the training destroys what the lessons gave. Or if 20 Zerglings are below 80% in two snapshots in a row.
- *The risk:* the aim fades again, as in every run so far. If `army/seventh` ends below `army/aimed`, that is shown, `army/aimed` stays the best model, and the next step is a term in the training that holds the aim.
- *Time:* 10 minutes of lessons, 15 of tests, 35 of training, 55 of tests: 115 minutes. If it gets longer, the tests with drawn actions are left out.

**Unseen fights.** None of these is taught or trained, so they still count: 20 Marines on both sides, 16 Marines against 5 Zealots + 3 Stalkers, and the three held-out ones (14 Marines + 3 Marauders on both sides, Banelings, Adepts). They are played by `army/aimed` and `army/seventh` afterwards, about 25 minutes together, and choose nothing. The numbers to compare with, kiting rule / `army/sixth`: 20 Marines 71 / 39%, 14 Marines + 3 Marauders 59 / 59%, Adepts 76 / 49%.

### How `army/aimed` and `army/seventh` ended

`army/aimed` met its three limits. `army/seventh` trained for 4,000,049 decisions and missed the one that decides. It was not stopped early: the equal fights stood at 62% at 1.6 and 2.4 million decisions.

Limits, most likely actions, hidden enemies. `army/aimed`: 288 fights of each kind. `army/seventh`: average of the last three snapshots, 96 of each kind in each.

| | `army/aimed` | Limit | `army/seventh` | Limit |
|---|---|---|---|---|
| The two equal Terran fights together | 67.7% | 66%, met | 60.9% | 73%, **missed** |
| 12 Marines, 4 Marauders against 7 Zealots, 3 Stalkers | 97% | 88%, met | 86.8% | 85%, met |
| 20 Zerglings | 98% | 90%, met | 98.3% | 90%, met |

The equal fights by snapshot: 58.3, 60.9, 63.0, 61.5, 58.3%. The final model in 288 fights of each kind: 62 and 65% in the equal fights, 84% against Zealots and Stalkers, 98% against Zerglings. Its 4 points below `army/aimed` in the equal fights may be chance; its 13 points against Zealots and Stalkers are not.

Unseen fights, 144 of each of the first three and 96 of each of the others. The rule's numbers are from earlier tests:

| | Kiting rule | `army/aimed` | `army/seventh` |
|---|---|---|---|
| 14 Marines + 3 Marauders on both sides | 59% | 67% | 53% |
| 7 Banelings + 18 Zerglings | 96% | 100% | 100% |
| 7 Adepts + 3 Stalkers | 76% | 47% | 47% |
| 20 Marines on both sides | 71% | 51% | 34% |
| 34 Zerglings | | 98% | 98% |
| 8 Zealots | | 100% | 97% |
| 5 Zealots + 3 Stalkers | | 93% | 96% |

The snapshots of `army/seventh` on two fights from before, which it did not train on, 96 of each: 25 Zerglings 55, 52, 43, 45, 33%; 4 Zealots + 1 Stalker 99, 100, 96, 97, 98%. So it also forgot part of the harder Zergling fight. With drawn actions the final model wins 48 and 63% of the equal fights, 83% against Zealots and Stalkers, 95% against Zerglings.

So the training gained nothing and lost skill, most in larger equal fights. `army/aimed` stays the best model.

**The reward is not what prefers `army/seventh`.** In its own training fights, wins and reward fell together from the first to the last 800,000 decisions: 10 Marines 64 to 55% and 0.70 to 0.55, Zealots and Stalkers 94 to 82% and 1.95 to 1.61. This is the reward of whole fights, not discounted.

**One step of the training shows no measurable signal** (`research/gradient_probe.py`). *This measure failed its check afterwards (end of section 12): do not conclude from it whether PPO can learn.* `army/aimed` played 40 rollouts of 9,486 decisions, without learning. If they agree on the direction in which to change the policy, one rollout holds signal.

| Reward | Signal in the power of one direction | 95% range |
|---|---|---|
| All shared (`--own-part 0`, as trained) | 0.2% | up to 2.2% |
| Half for the unit's own part | 1.2% | up to 3.7% |

- At best, then, a rollout is 98% noise. As much signal as noise would need at least 45 rollouts together, about 420,000 decisions, where the training used about 14,000.
- It does not say why. Too much chance in one rollout looks like this, and so does a policy that already stands at a peak of its reward, where nothing nearby is better.
- The two rewards cannot be told apart here. The value estimates were learned for the shared one, which puts the other at a disadvantage.
- It covers the first step on each rollout, with 4 games instead of 6.

## 12. The next step: teach the aim until it is learned, no PPO training yet

Written on 2026-12-26, before anything of it was run.

### Why training settles at 55 to 61% in equal fights

- *Not because the reward prefers it.* Reward and wins fell together (section 11).
- *It lost its aim, and that explains the loss.* Inputs measured it: shots at the weakest 66 / 55% in `army/aimed`, 62 / 51% at 0.8 million decisions of `army/seventh`, 61 / 50% at 4.0 million. With its aim replaced, `army/seventh` wins 69% instead of 58%, +10.9 points (6.4 to 15.5).
- *Why the aim fades is not known.* The first version of this section blamed steps that are mostly chance. The measure behind it failed its check (end of this section).
- *The value estimates are weak.* Those of `army/aimed` explain 27% of what its fights really still brought, on fights held back from its lessons. The 91% in the log of `army/seventh` is no evidence against that: PPO compares the estimates there with targets that are partly made of the same estimates. How much could be explained at all is not known, as equal fights are partly chance.

### The lessons did not teach the aim either

The teacher shoots the weakest in 100% of the loaded shots, `army/aimed` in 66 / 55%, `army/sixth` before the lessons in 59 / 48%. The 93% agreement that the lessons report hides this: it counts all decisions, and most are not such shots. So holding the policy near `army/aimed` would hold an aim that is mostly not there.

Two possible causes: the lessons are too few or too weak on these shots, or the target is hard to read from the inputs. The network must find the smallest of up to eight health values, only among enemies in range, often with small differences.

### Step 0, no training: what is there to gain? About 50 minutes, one container

`army/aimed` with one part of its play replaced at a time (Inputs' probe), 288 fights each, hidden enemies: as it is; every loaded shot at the weakest; the same, and a loaded unit with an enemy in range always shoots. In the two equal fights, 20 Marines on both sides, and 7 Adepts + 3 Stalkers.

- It tells whether aim closes the gap to the rule with 20 Marines (51 against 71%).
- It tests a guess about the Adepts (47 against 76%): held fire. *Measured since, and not the cause that was guessed: see the results in step 1.* Against Zealots and Stalkers `army/sixth` moves or waits in 36% of its loaded decisions, where the rule shoots. Not measured with Adepts yet.
- The Adept fight then steers our choices and no longer counts as unseen. Its replacement: 14 Marines + 4 Marauders against 8 Adepts + 4 Stalkers, if the rule wins 55 to 85% of it; otherwise the numbers are changed before any model plays it.
- *Goes on* only if better aim gains at least 5 points over the two equal fights together, with a 95% range above 0.

### Step 1: `army/marksman`, lessons only. About 80 minutes with tests

From `army/aimed`, the same fights and teacher. Two ways are learned from the same recorded fights, and compared on fights held back, before any game is played:

- *A:* the shots of the teacher count more, and are learned for longer. Changes no input.
- *B:* one more input per enemy: "the weakest in range". Its weights start at 0, so the model first plays as before. Older models must still load, and the bot needs the same input.

A is taken if it reaches 85% of loaded shots at the weakest in both equal fights, otherwise B if it does. *If neither does, it stops there:* no game is played with them.

*Limits, changed on 2026-12-26 before step 0 gave any number and before `army/marksman` existed.* The first draft asked for 70% in the equal fights. That is about what perfect aim gave the other models, so a good `army/marksman` could miss it by chance. It is now compared with `army/aimed`: both play the same starts (`army_test.py --seed 50000`, not used so far), most likely actions, hidden enemies, and the 95% range is that of the difference on the same starts.

| | Fights of each model | Limit |
|---|---|---|
| The two equal Terran fights together | 1,152 of each kind | the gain on `army/aimed` has a 95% range above 0, and is at least half of what perfect aim gains in step 0 |
| 20 Marines on both sides | 576 | the same, if step 0 shows a gain there with a range above 0; otherwise only reported |
| 12 Marines, 4 Marauders against 7 Zealots, 3 Stalkers | 288 | at least 88% |
| 20 Zerglings | 288 | at least 90% |

- With 2,304 equal fights each, the difference is uncertain by about 3 points. A true gain of 5 points, the least with which step 1 starts, would then be seen about 19 times in 20.
- Half of the gain, because 85% aim is not perfect aim.
- *Time:* these tests are about an hour, instead of the 25 minutes in the first draft. Step 1 takes about 80 minutes, all together.
- If it misses one, `army/aimed` stays the best model. 20 Marines are never taught, but no longer count as unseen either once they are a limit.
- If only B reaches 85%, the change to the inputs, to the loading of models and to the bot is shown before anything is played with it.

*Step 0, the equal fights (Inputs):* perfect aim gains `army/aimed` 8.7 points over both together (4.4 to 13.0): 10 Marines 68 to 78%, with Marauders 62 to 69%. So step 1 starts, and `army/marksman` must gain at least 4.4 points there. Always shooting when loaded adds nothing in these two.

*Step 0, the other two fights (Inputs),* 288 each, `army/aimed` as it is, with perfect aim, and also always shooting when loaded: 20 Marines 47, 65, 62%; Adepts + Stalkers 54, 62, 69%. With 20 Marines aim gains 18 points (12 to 24), so the limit there applies: `army/marksman` must gain at least 9. With Adepts aim gains 8 points (1 to 15). Held fire was the guess for that fight, and is not shown: `army/aimed` moves or waits in only 2.3% of its loaded decisions there, and always shooting adds 6.9 points to better aim (-0.1 to 14.0).

*The comparison* (`research/aim_lessons.py`): `army/aimed` played 540 fights once, all ways learned from them, 1,322 shots of whole fights held back. Any target as weak as the weakest counts as right. Only 1.9% of the decisions in the lessons are such shots, which is why the first lessons taught so little.

| | At the weakest: 10 Marines / with Marauders | Other decisions as before |
|---|---|---|
| `army/aimed`, before | 67 / 52% | 100% |
| The lessons as `army/aimed` had them | 73 / 57% | 95% |
| A: the rule's shots count 10 times | 82 / 70% | 93% |
| A: the same, 3 times as long | 83 / 70% | 93% |
| B: marked | 88 / 72% | 94% |
| **B: marked, the rule's shots count 10 times** | **99 / 93%** | 93% |

Only the last reaches 85% in both. The network works the mark out from the inputs that it has (`policy.weakest_in_range`): the observations stay as they are, old models load as before, and a model that gets the mark first plays exactly as it did. The mark in the comparison left out unseen enemies; the one in `policy.py` leaves out all that the unit may not attack, as the rule does. Learning that way is measured again in the lessons themselves, on fights held back.

    python train.py marksman --from runs/army/aimed/model.zip --copy aim --copy-fights (the two equal fights) --mark-weakest --copy-weight 10 \
        --lessons 3 --lesson-fights 180 --decisions 0 --snapshots 0 --fog --own-part 0 --rate 1e-4 --entropy 0.001 --fights (the four of `army/aimed`)

*In a bot:* one that plays `army/marksman` must ship this `policy.py`; an older one can not load the model. A built bot has to be tried before `army/marksman` goes into any.

*Reported, no limit, added before any result of `army/marksman`:* 12 Marines + 4 Marauders against 7 Adepts + 3 Stalkers, 288 starts, played by `army/marksman` and `army/aimed`.

*The kiting rule plays too,* added before any result of `army/marksman`: the equal fights on the same starts as `army/marksman` and `army/aimed`, 1,152 of each kind. The 68% of the rule come from other fights. `army/marksman` is called better than the rule only if the 95% range of the difference is above 0. This is reported, and is no limit.

If its last lesson stays below 85% where the rule teaches, it is not tested. That number asks for the same slot as the rule's, so ties count against it.

### How `army/marksman` ended: all limits met

Lessons at commit 3365f7d, 5 minutes. The rule's target was picked in 90.8, 93.4 and 95.1% of the held-back shots after each lesson. No PPO.

Most likely actions, hidden enemies, the same starts for all:

| | Fights each | `army/marksman` | `army/aimed` | Gain, 95% range | Limit |
|---|---|---|---|---|---|
| The two equal Terran fights together | 2,304 | 76.0% | 67.7% | +8.3 (6.0 to 10.7) | at least 4.4, range above 0: **met** |
| 20 Marines on both sides, never taught | 576 | 66.7% | 51.6% | +15.1 (10.2 to 20.1) | at least 9, range above 0: **met** |
| 12 Marines, 4 Marauders against 7 Zealots, 3 Stalkers | 288 | 95% | | | at least 88%: **met** |
| 20 Zerglings | 288 | 97% | | | at least 90%: **met** |
| 7 Adepts + 3 Stalkers, reported | 288 | 51.4% | 51.0% | +0.3 (-6.6 to 7.3) | none |

Against the kiting rule, 1,152 starts of each:

| | `army/marksman` | Kiting rule | Difference, 95% range |
|---|---|---|---|
| 10 Marines | 80.6% | 78.5% | +2.1 (-3.8 to 7.6) |
| 10 Marines + 5 Marauders | 71.4% | 58.8% | +12.7 (6.7 to 18.4) |
| Together | 76.0% | 68.6% | +7.4 (2.4 to 12.1) |
| 20 Marines on both sides, never taught, 576 starts | 66.7% | 76.2% | **-9.5 (-17.9 to -1.0)** |

So it beats the rule in the equal fights that it was taught, and not in the larger one.

- `army/marksman` is the best model so far, and the first that is shown to be better than the rule in equal fights. That comes from the fight with Marauders; with Marines alone the two are level.
- Drawn actions, 288 of each: 80, 72, 93, 98%, where the most likely ones win 81, 74, 95, 97% on the same starts. Earlier models lost up to 17 points that way.
- Unseen: 14 Marines + 3 Marauders on both sides 71% of 288 (`army/aimed` 67%, the rule 59%, both on other starts), 7 Banelings + 18 Zerglings 100%.
- With 20 Marines aim is not what is missing: `army/aimed` with perfect aim won 65% there, about as much as `army/marksman`.
- The aim reached a larger fight that was never taught, but the Adept fight did not gain, where perfect aim gave `army/aimed` 8 points (1 to 15). Whether the aim did not carry over to it is not measured.
- The ranges count fights at the same place and side as one group (`research/same_starts.py`). For two models they came out at 2 to 3 points each way, for a model against the rule at about 5.

### The full goal 1 test: `army/marksman` is level with the rule

Set v1, 1,728 fights each on the same starts, hidden enemies, commit 3365f7d. All six maps, two of them never trained on.

| | `army/marksman` | Kiting rule | Difference, 95% range |
|---|---|---|---|
| **All** | **84.3%** | **82.3%** | +2.0 (-0.3 to 4.5): not shown to be better |
| Its aim was taught there: the two equal Terran fights | 71.9% | 69.1% | +2.8 (-4.2 to 9.7) |
| In its lessons, to stay as it was: 7 Zealots + 3 Stalkers | 94.4% | 72.9% | +21.5 (13.9 to 29.2) |
| The nine fights that were in no lesson | 86.0% | 86.3% | -0.3 (-2.5 to 1.9) |
| The four maps of its lessons | 84.6% | 80.9% | +3.7 (0.8 to 6.6) |
| The two maps it never saw | 83.7% | 85.1% | -1.4 (-5.6 to 3.0) |

- *Better than the rule:* fights with Zealots (+14 to +22), 10 Marines + 5 Marauders on both sides (+11).
- *Worse:* 7 Adepts + 3 Stalkers (56 against 75%), 20 Marines on both sides (62 against 80%).
- *Level:* the rest. Four of the other fights are won 96 to 100% by both, so they can not tell them apart any more.
- The two taught fights gain less here than in the test for the limits (+7.4 on 2,304 fights). 288 fights are few, and a third of them are on the unseen maps.

### Getting above the rule, not only level with it

Perfect aim gave `army/sixth` 70% and `army/seventh` 69%, the rule wins 68%. So step 1 alone is expected to be about level. Beyond it: replace one habit at a time in Inputs' probe, for example hurt units stepping back, or not wasting shots on an enemy that others already kill. 288 fights of each kind show a gain of about 6 points in minutes. What wins is taught, what does not is dropped. Each such habit gets its own plan.

### Paused: PPO training

- *From `army/aimed` with a cost for leaving it,* about 90 minutes with tests. It protects 65 to 68%, which is about level with the rule, and an aim that is mostly not there.
- *As before, without such a cost.* `army/seventh` gained nothing that way.

It is paused, not given up, because of what `army/seventh` did, not because of the measure of signal, which failed its check.

*What would have to be shown before it returns.* The first list asked for a measurable signal in a step. That can not be used any more. Instead, both:

- *A stronger start:* `army/marksman` meets its limits, so that there is an aim to hold.
- *Something that holds it:* a cost for leaving the start.

Better value estimates than the 27% of `army/aimed`, or steps from more fights, may help too. Only a short training would show that, with its own plan.

The cost works from the first update, as the aim faded within 800,000 decisions, and its first snapshot decides whether it goes on.

### Is the measure of signal any good? Written before the check was run

`army/copy` is the start from which `army/fourth` did learn. It plays 80 rollouts as `army/fourth` trained: 20 Zerglings, 4 Zealots + 1 Stalker, every enemy in sight, all of the reward shared, rate and entropy bonus aside, which the measure does not use. 4 games, as for `army/aimed`. About 7 minutes.

What counts, against the 0.2% (+-2.0%) of `army/aimed`:

- *Clearly more signal:* the 95% range of `army/copy` is above 0, and so is that of the difference to `army/aimed`. Then the measure can tell a start from which PPO learns from one where it did not.
- *The measure fails:* the range of `army/copy` reaches 0. PPO learned there, so a low value says nothing about whether it will, and "no measurable signal" is no reason against PPO any more.
- *Undecided:* above 0, but not clearly above `army/aimed`. Then it needs more rollouts of both before it is used.

The fights and the sight differ between the two, so a difference shows that the measure can see signal, not which of these makes it.

**Result: the measure fails.** 80 rollouts of 6,897 decisions: signal -0.2% (+-0.7%), so at most 0.5% of the power of a direction, and the range reaches 0. PPO did learn from this start, with rollouts of about that size.

- "No measurable signal" is therefore no reason against PPO, neither from `army/aimed` nor from elsewhere. What was concluded from it above is taken back.
- PPO makes hundreds of such steps, and a small part that always points the same way can add up. That is one explanation. A mistake in the measure is another, and was not looked for.
- What stands without it: `army/seventh` gained nothing in 4 million decisions, lost skill in larger equal fights, and lost its aim.

## 13. Why did the Adept fight not gain? No training

Written on 2026-12-26, before the measurement. 12 Marines + 4 Marauders against 7 Adepts + 3 Stalkers: `army/marksman` wins 51%, no more than `army/aimed`. The kiting rule won 76%, but on other starts.

`research/adept_probe.py` plays the same 288 starts five times: `army/marksman` as it is, the rule, and `army/marksman` with one part of its play given to the rule. The parts are the target of a loaded unit with an enemy in range, what a unit does while it reloads with an enemy in range, and what a unit does with nobody in range. Each decision belongs to exactly one part. About 30 minutes, one container.

- *First:* is the rule still better on the same starts, with a 95% range above 0? If not, there is no gap to explain, and we stop.
- *A part is a cause* if the rule's play there gains at least 5 points with a 95% range above 0. With three parts tried, one that only just does is called likely, not shown.
- *The aim did not carry over* if fewer than 85% of the loaded shots go at the weakest there. In the fights it was taught in it was 95%.

### What came out

288 starts each, most likely actions, hidden enemies. `army/marksman` as it is wins 55.2%.

| Who decides | Won | Gain, 95% range | |
|---|---|---|---|
| The rule, everything | 74.7% | +19.4 (12.5 to 26.7) | the gap is real |
| The rule, while a unit reloads with an enemy in range | 64.9% | +9.7 (2.8 to 16.7) | **a cause** |
| The rule, the target of a loaded unit | 61.1% | +5.9 (-1.4 to 12.8) | not shown |
| The rule, with nobody in range | 49.7% | -5.6 (-13.2 to 2.4) | no gain |

- *Stepping back does harm here.* While it reloads with an enemy in range, `army/marksman` steps away in 24% of the decisions, and the rule never does. Against Marines the same habit won fights for the models before it.
- *The aim did not carry over:* 61.5% of the decisions of loaded units with an enemy in range go at the weakest. In 25% it picks an enemy out of range, though another is in range.
- The parts were changed one at a time. What both together gain is not measured.

### The next look, written before it: is it the same with 20 Marines?

The rule wins 9.5 points more there too, never steps back from Marines, and better aim does not close the gap. The guess: stepping back does harm in large fights as well. `adept_probe.py --twenty`, 288 starts: `army/marksman` as it is, `between`, `in-range` and the rule; and `in-range` in the Adept fight. A part is a cause by the same limit as above. About 30 minutes, one container, after the full test.

### What came out with 20 Marines: the guess was wrong

288 starts each. `army/marksman` as it is wins 68.8%.

| Who decides | Won | Gain, 95% range | |
|---|---|---|---|
| The rule, everything | 75.0% | +6.2 (-2.8 to 15.3) | the gap shows on 576 starts and in the full test, not here |
| The rule, while a unit reloads with an enemy in range (it stands) | 58.0% | **-10.8** (-18.4 to -3.1) | stepping back helps here |
| The rule, with an enemy in range | 59.7% | -9.0 (-17.0 to -1.0) | |
| The rule, with nobody in range (it attack-moves) | **79.5%** | +10.8 (2.4 to 19.1) | **a cause** |

The last line was added after the others had come out. The same follows from two of them: the rule in everything wins 15.3 points more (6.9 to 24.0) than the rule with an enemy in range, and they differ only with nobody in range.

*Adepts, both parts with an enemy in range by the rule:* 76.4%, +21.2 (13.9 to 28.1). That closes the gap: the rule alone wins 74.7%.

So `army/marksman` needs two different things:

- *Against Adepts:* stand and shoot the weakest while an enemy is in range.
- *In a large Terran fight:* go into the fight instead of moving about before it. Its steps between shots are better than the rule's.

## 14. The plan: `army/steady`, then Stimpack. Lessons only

Written on 2026-12-26. Nothing of it has been run.

### Why not both at once

Two habits at once are possible, but a miss would not tell which of them failed or which hurt the other. The lessons are also limited by memory: more kinds of fights leave fewer of each. So one after the other.

- *First, these two parts of the play:* what they gain is measured, 11 and 21 points.
- *Stimpack directly after:* the larger gap (`army/marksman` 35%, the rule with Stimpack 75% of set upgrades-v1), but what the rule's use of it gives `army/marksman` is not measured yet. Step 0 does that, so that the second plan is ready when the first run ends.

### Step 0, no training, about 25 minutes, two containers, 288 starts each

- The rule decides for units with nobody in range, in 10 Marines, 10 Marines + 5 Marauders, and 7 Zealots + 3 Stalkers. A habit taught with 20 Marines may spread to these. *If one of them loses at least 5 points with a range below 0,* that fight is taught to stay as it is, with more weight.
- `army/marksman` with the rule's use of Stimpack, and nothing else, in the three fights that need it. For the plan after this one.

### Step 1: `army/steady`, from `army/marksman`

| Fight in the lessons | Who teaches |
|---|---|
| 20 Marines on both sides | the rule with nobody in range, and the aim |
| 12 Marines + 4 Marauders against 7 Adepts + 3 Stalkers | the rule with an enemy in range |
| The two equal fights of `army/marksman` | the aim, as before |
| 7 Zealots + 3 Stalkers, 20 Zerglings | nobody: stay as it is |

New code: a rule for each fight, and rules with an opinion on only one part. To save memory, only some of the decisions that stay as before are kept, and those count more. 3 lessons, about 10 minutes, nothing beside them.

*The command,* written before step 0 had a result. An aimed shot counts 10 times, as in `army/marksman`, because such decisions are rare. The other parts are a third or more of the decisions in their fights, so they count once.

    python train.py steady --from runs/army/marksman/model.zip --lessons 3 --lesson-fights 180 --keep-share 0.4 --decisions 0 --snapshots 0 --fog --own-part 0 --rate 1e-4 --entropy 0.001 \
        --teach aim 10 "10 Marine vs 10 Marine" "10 Marine + 5 Marauder vs 10 Marine + 5 Marauder" "20 Marine vs 20 Marine" "12 Marine + 4 Marauder vs 7 Adept + 3 Stalker" \
        --teach approach 1 "20 Marine vs 20 Marine" "10 Marine vs 10 Marine" "10 Marine + 5 Marauder vs 10 Marine + 5 Marauder" --teach between 1 "12 Marine + 4 Marauder vs 7 Adept + 3 Stalker" --fights (these four, 7 Zealots + 3 Stalkers, 20 Zerglings)

*If one fight is harmed in step 0,* `--teach stay 3` with that fight is added: all its decisions that no rule teaches are kept as they were, and count 3 times.

*Stop:* below 85% as taught on held-back fights, for any of the taught parts, it is not tested. Below 3 GB of free memory, the lessons stop.

*Limits,* against `army/marksman` on the same starts, 95% range of the difference:

| | Fights each | Limit |
|---|---|---|
| 7 Adepts + 3 Stalkers | 576 | gains at least 10 points, half of what was measured, range above 0 |
| 20 Marines on both sides | 576 | gains at least 5 points, half of what was measured, range above 0 |
| New and unseen, together: 14 Marines + 4 Marauders against 7 Adepts + 4 Stalkers, and 24 Marines on both sides | 576 of each | range of the gain above 0 |
| The two equal fights | 1,152 of each | loses at most 3 points |
| The full test, the three fights with Zealots together | 432 | loses at most 5 points |
| The full test, the other fights that it won 96 to 100% | 576 | loses at most 3 points together |

*How a loss is judged, written before step 0 and step 1:* by the measured difference, not by its range; the range is reported beside it. In the equal fights two of our models differ by about 1.2 points from chance alone (one standard error, 2,304 fights each). So a model that lost nothing would miss "at most 3 points" about once in 150 times, and one that really lost 5 would pass about once in 20. A range that has to exclude the loss would fail a good model far more often. In the Zealot fights and those won 96 to 100% chance is about as small, as nearly all are won.

*If step 0 shows harm* in one of the three fights where `army/marksman` is good, that one is taught to stay as it is with more weight. If it is two or more, step 1 does not start.

Reported, no limit: the whole full test against the rule. *It is better than the rule in goal 1* if the range there is above 0; today it is +2.0 (-0.3 to 4.5).

*Time:* 10 minutes of lessons, about 60 of tests in two containers. With step 0 about 95 minutes.

### Fresh fights

Sized with the kiting rule only, 48 fights each on Ley Lines and Pylon (`research/size_probe.py`). They are a group of their own, so that set v1 stays as it is.

- *Unseen, instead of the two that now steer us:* 14 Marines + 4 Marauders against 7 Adepts + 4 Stalkers (69%), 24 Marines on both sides (85%). 8 Adepts + 4 Stalkers, agreed before, is too hard: 15%.
- *A harder test, `hard-v1`,* for the four fights that everybody wins: 16 Marines against 38 Zerglings (54%), 16 Marines against 6 Roaches + 15 Zerglings (69%), 12 Marines + 4 Marauders against 7 Roaches + 18 Zerglings (85%) and against 9 Banelings + 21 Zerglings (62%). None is trained on. One Zergling more or less changes a lot, so the sizes are uncertain by about 14 points.

### Not now

- *PPO from `army/marksman` with a holding cost:* its condition is met, but the lessons have a measured gain to reach for, in minutes. PPO has none: `army/seventh` lost what the lessons before it had given. It is the choice once we have no rule left that is better at some part.
- *Teaching to stand between shots everywhere:* loses 10.8 points with 20 Marines.

### Step 0 came out: no harm, and more to gain than planned

288 same starts each, `army/marksman` as it is and with one thing decided by the rule. Nothing learns here.

| The rule with nobody in range | As it is | With the rule | Difference, 95% range |
|---|---|---|---|
| 10 Marines on both sides | 77.1% | 92.7% | **+15.6 (10.1 to 21.9)** |
| 10 Marines + 5 Marauders on both sides | 73.3% | 78.5% | +5.2 (-1.7 to 12.5) |
| 12 Marines + 4 Marauders against 7 Zealots + 3 Stalkers | 93.8% | 93.8% | 0.0 (-3.8 to 4.2) |

None is harmed, so step 1 may start, and no fight needs to be held with more weight.

| The rule's use of Stimpack, and nothing else | As it is | With it | Difference, 95% range |
|---|---|---|---|
| 12 Marines + 4 Marauders against 10 Roaches + 22 Zerglings | 20.1% | 86.1% | +66.0 (59.4 to 72.6) |
| 16 Marines against 8 Zealots with Charge | 20.8% | 78.8% | +58.0 (50.7 to 64.9) |
| 16 Marines against 40 Zerglings | 1.4% | 30.9% | +29.5 (22.6 to 36.8) |

So Stimpack is by far the largest gain that we know of, and one short habit gives it. That is for the plan after `army/steady`.

*Changed in step 1, agreed before any lesson:* the rule also teaches the approach in the two equal fights, not only with 20 Marines. Their limit gets stricter with it: instead of losing at most 3 points, they must gain at least 5 on `army/marksman`, half of the 10.4 measured here, with a range above 0. All else stays.

### How `army/steady` ended: better than the rule, one limit missed

Lessons at commit 88bba4f, about 6 minutes, no PPO. As taught on held-back fights: aim 98.8%, approach 99.7%, standing against Adepts 95.8%. The first two minutes ran beside another container; free memory stayed at 3.2 GB or more.

Same starts, most likely actions, hidden enemies, against `army/marksman`:

| | Fights each | `army/steady` | `army/marksman` | Difference, 95% range | Limit |
|---|---|---|---|---|---|
| 7 Adepts + 3 Stalkers | 576 | 77.3% | 52.8% | +24.5 (20.1 to 29.0) | at least 10: met |
| 20 Marines on both sides | 576 | 79.5% | 66.7% | +12.8 (8.5 to 17.2) | at least 5: met |
| The two unseen fights together | 1,152 | 75.4% | 58.1% | +17.4 (13.7 to 21.1) | above 0: met |
| The two equal fights together | 2,304 | 78.9% | 76.0% | +2.9 (1.0 to 4.9) | at least 5: **missed** |
| Full test, the three fights with Zealots | 432 | 98.8% | 95.8% | +3.0 (0.9 to 5.3) | loses at most 5: met |
| Full test, the four fights won 96 to 100% | 576 | 98.8% | 99.7% | -0.9 (-1.9 to 0.0) | loses at most 3: met |

The unseen ones: 14 Marines + 4 Marauders against 7 Adepts + 4 Stalkers 75.5% (54.9%), 24 Marines on both sides 75.3% (61.3%).

*Why the missed one gained less than step 0 promised* (+10.4) is not known. With 10 Marines the rule's approach gave `army/marksman` 92.7% of 288; `army/steady`, which was taught it, wins 83.3% of 1,152.

**The full goal 1 test, set v1, 1,728 fights each:**

| | `army/steady` | Kiting rule | Difference, 95% range |
|---|---|---|---|
| **All** | **90.0%** | **82.3%** | **+7.8 (5.6 to 9.9)** |
| The four maps of its lessons | 90.3% | 80.9% | +9.4 (6.7 to 11.9) |
| The two maps it never saw | 89.6% | 85.1% | +4.5 (1.0 to 8.2) |

- By the sentence written before, it is better than the rule in goal 1. It is the first model that is, also on maps that it never saw. `army/marksman` won 84.3%.
- *Clearly better in single fights:* the three with Zealots (+14 to +25) and 10 Marines + 5 Marauders on both sides (+22). In none is it clearly worse. 20 Marines and Adepts are level with the rule now (-1.4 and +2.1).
- The enemy only attack-moves in all of this. It says nothing about an opponent who does more.

**Beside the rule in fights that it was not taught** (measured later, 576 same starts each): level. 14 Marines + 4 Marauders against 7 Adepts + 4 Stalkers 75.5% against 73.8%, 24 Marines on both sides 75.3% against 74.0%, together +1.6 (-3.8 to 6.9). 7 Adepts + 3 Stalkers, which it was taught: 77.3% against 76.7%, +0.5 (-4.5 to 5.6). So its lead in set v1 comes from other fights, mostly those with Zealots and with Marauders on both sides, and is not shown in these new ones.

## 15. The plan after `army/steady`: `army/stim`. Lessons only

Written on 2026-12-26, while `army/steady` was being tested and before any result of it. Nothing of this has been run.

**Why:** the rule's use of Stimpack, and nothing else, takes `army/marksman` from 14.1 to 65.3% in the three fights that need it (section 14). No other gain that we know of is near it. PPO would hardly find it alone: without it these fights are lost.

**From:** `army/steady` if it meets its limits, otherwise `army/marksman`.

*Decided after the results, against this rule,* by the session that directs the work (Orchestrator), on 2026-12-26: `army/steady` missed its limit in the equal fights, and that stays so. `army/stim` starts from it all the same, if the full test shows both of its loss limits met; otherwise from `army/marksman`. The reason given: the rule was to keep us from building on a worse model, and `army/steady` is better than `army/marksman` with a range above 0 in everything judged until then, the unseen fights included. The limits below stay as they were written, now against `army/steady`.

### When not to use it

`army/marksman` hardly ever uses Stimpack, so a lesson that only shows when to use it could teach "always". Three things hold against that:

- *The rule itself is careful:* only with an enemy in range or at most 1 beyond, not while it is active, and with more than twice the health that it costs. All other moments teach not to.
- *Hellions punish it* (`upgrades.md`, section 6): 10 Marines against 7, the rule wins 61% without and 49% with it. There a rule of its own, `no-stim`, teaches the model to do what it did before, in just the moments where the rule would use it. They count as much as the uses elsewhere.
- *One example can be learned by heart.* Inputs looks for a second fight that punishes it, with another enemy. It is kept out of all lessons, and tells whether the model knows when, or only "not against Hellions".

### The lessons

| Fight | Who teaches |
|---|---|
| 16 Marines against 40 Zerglings with speed, and against 8 Zealots with Charge; 12 Marines + 4 Marauders against 10 Roaches + 22 Zerglings with speed | `stim`, each use counts 10 times |
| 10 Marines + 5 Marauders on both sides, all with upgrades; 10 Marines with Stimpack against 20 Zerglings | `stim`, the same |
| 10 Marines with Stimpack against 7 Hellions | `no-stim`, each counts 10 times |
| 10 Marines, 10 Marines + 5 Marauders, 20 Marines on both sides; 7 Adepts + 3 Stalkers; 7 Zealots + 3 Stalkers | nobody: stay as it is |

4 lessons of 180 fights, as there are eleven kinds of fights, and 25% of the decisions that stay as they were, for the memory. About 10 minutes, alone on the computer. *Stop:* `stim` or `no-stim` below 85% as taught on held-back fights: no tests. Less than 3 GB free: the lessons stop.

### Limits

Against the model it came from, same starts, most likely actions, hidden enemies, 95% range of the difference:

| | Fights each | Limit |
|---|---|---|
| The three fights that need Stimpack, together | 864 | gains at least 25 points, half of what was measured, and each of the three has a range above 0 |
| Unseen: 12 Marines + 4 Marauders against 8 Zealots with Charge + 3 Stalkers | 288 | gains at least 10 points, range above 0 (`army/marksman` 11%, the rule with Stimpack 60%) |
| 7 Hellions | 576 | loses at most 5 points |
| The equal fights without upgrades | 576 of each | loses at most 3 points together |
| The full test, set v1 | 1,728 | loses at most 2 points |

A loss is judged by the measured difference, as in section 14.

*Reported, no limit:* how often each unit uses it, by fight; the two unseen fights that punish it, found by Inputs before any lesson (14 Marines with only Stimpack against 6 Ghosts and against 3 Immortals: the rule wins 63 and 76% without it, 9 and 24% with it, 288 each); the equal fight with upgrades against an enemy that uses Stimpack too (`--opponent attack-move-stim`: `army/marksman` 10%, the rule with it 53%); the gap to the rule with Stimpack.

*Time:* 10 minutes of lessons, about 75 of tests in two containers. The tests of `army/steady` serve as its starting numbers where the starts are the same.

### Not in this step

- *An enemy that uses Stimpack, in the lessons:* a real opponent will, but the lessons play against `attack-move` only, and that is a change of its own. It is the next one to think about if the reported fight stays far below the rule.
- *Other abilities and enemy upgrades.* One thing at a time.

### How `army/stim` ended: every limit met, and a weakness that no limit covered

Lessons at commit 83a8e1e. As taught on held-back fights: `stim` 97.1%, `no-stim` 96.4%. Same starts, most likely actions, hidden enemies, against `army/steady`:

| | Fights each | `army/stim` | `army/steady` | Difference, 95% range | Limit |
|---|---|---|---|---|---|
| The three fights that need Stimpack | 864 | 60.3% | 11.6% | +48.7 (44.7 to 52.8) | at least 25, each above 0: met |
| - 10 Roaches + 22 Zerglings | 288 | 75.7% | 12.5% | +63.2 (56.2 to 69.8) | |
| - 8 Zealots with Charge | 288 | 83.7% | 21.2% | +62.5 (55.6 to 69.1) | |
| - 40 Zerglings | 288 | 21.5% | 1.0% | +20.5 (13.9 to 27.4) | |
| Unseen: 8 Zealots with Charge + 3 Stalkers | 288 | 76.7% | 12.2% | +64.6 (58.0 to 70.8) | at least 10: met |
| 7 Hellions | 576 | 61.5% | 59.5% | +1.9 (-3.5 to 7.3) | loses at most 5: met |
| The equal fights without upgrades | 1,152 | 80.6% | 76.9% | +3.7 (1.1 to 6.4) | loses at most 3: met |
| The full test, set v1 | 1,728 | 89.1% | 90.0% | -0.9 (-2.6 to 0.7) | loses at most 2: met |

In the full test, the two maps it never saw: 86.6% against 89.6%, -3.0 (-5.7 to -0.2). 16 Marines against 5 Zealots + 3 Stalkers: -6.9 (-11.8 to -2.1), one of twelve fights looked at.

**The two unseen fights that punish Stimpack**, 288 same starts each, 14 Marines:

| | `army/stim` | `army/steady` | Rule without | Rule with | Uses per unit of `army/stim` |
|---|---|---|---|---|---|
| 6 Ghosts | 34.7% | 68.1% | 62.2% | 9.4% | 1.00 |
| 3 Immortals | 39.6% | 81.2% | 77.1% | 18.4% | 1.28 |
| Together, `army/stim` minus the other | | -37.5 (-43.1 to -31.8) | | +23.3 (16.8 to 29.7) | |

Against Hellions it uses it 0.05 times per unit, and in 86% of the fights not at all; in the fights that need it 1.2 to 1.6 times. So it learned "not against Hellions", not when Stimpack pays. This is what the unseen fights were kept for.

**Against an enemy that uses Stimpack too** (10 Marines + 5 Marauders on both sides, all upgrades, 288): `army/stim` 63.9%, `army/steady` 17.0%, +46.9 (40.3 to 53.1). The rule with Stimpack won 53% there, on other starts.

*Which to use:* `army/stim` where units have Stimpack and the enemy is one of those it was taught; it is not simply the better model. Without Stimpack the two are about level.

## 16. Why do our models lose to Hellions? No training

Written on 2026-12-27, before the measurement. 10 Marines with Stimpack against 7 Hellions: `army/marksman` wins 29%, the kiting rule about 60%. `army/steady` plays the same 288 starts as it is, and with one part of its play given to the rule, as in section 13 (`research/adept_probe.py`): `aim`, `between`, `approach`, `in-range`, and the rule in everything. The rule in it never uses Stimpack.

- *First:* is the rule still better than `army/steady`, with a range above 0? If not, there is nothing to explain any more.
- *A part is a cause* if it gains at least 5 points with a range above 0. With four parts tried, one that only just does is called likely.

**What came out: `army/steady` is level with the rule there.** 288 same starts each, `army/steady` as it is wins 56.6%.

| Who decides | Won | Difference, 95% range |
|---|---|---|
| The rule, everything | 58.3% | +1.7 (-6.6 to 10.1) |
| The rule, the target of a loaded unit | 61.1% | +4.5 (-2.1 to 11.5) |
| The rule, while a unit reloads with an enemy in range | 62.8% | +6.2 (-1.0 to 13.5) |
| The rule, with nobody in range | 55.9% | -0.7 (-9.4 to 8.0) |
| The rule, with an enemy in range | 60.8% | +4.2 (-2.8 to 11.1) |

So there is no gap left to explain, and no part is shown to be a cause. With an enemy in range `army/steady` shoots the weakest in over 99% of its decisions, as the rule does, and never steps back. It was not taught in this fight. `army/marksman`'s 29% come from other starts and six maps, so how much of the difference the lessons of `army/steady` made is not measured exactly.

To win more there than the rule, a player would need something that the rule does not do. A guess, not tested: spreading out, as Hellions hurt several units in a line.

## 17. The next plan: `army/careful`, when Stimpack does not pay. Lessons only

Written on 2026-12-27, after the results of `army/stim`. Nothing of it has been run.

**This before an enemy that uses Stimpack.** That was the natural next step, but `army/stim` already wins 63.9% against one without ever having met it, and the rule, our only teacher, won 53%. No gain from the rule is measured there. Against Ghosts and Immortals, 33 and 42 points are lost. The enemy with Stimpack stays in the tests.

**The cause, as far as known:** one kind of enemy was the only example of "not now". All others looked like "yes". So: more kinds of enemies on both sides of the question. Only more "no" could teach "not against anything unknown", which would lose the 65 points of the unseen Zealots.

### Step 0: find the fights, no training

The kiting rule with and without Stimpack, same starts, 14 Marines or 10 Marines + 3 Marauders with only Stimpack, sized with `research/size_probe.py` so that the better of the two wins 40 to 85%:

- *Enemies to try:* Banelings, Roaches, Stalkers, Adepts, Archons, Colossi, Siege Tanks, Hellbats, Marauders.
- *A fight counts as "pays" or "punishes"* if the difference is at least 15 points with a range that excludes 0, on 288 starts. Others are not used.
- *Kept out of all lessons:* two that punish and one that pays, drawn by lot before any lesson. They replace Ghosts and Immortals, which are now taught.
- *If fewer than two new ones punish,* there is no fair test of the idea, and step 1 does not start.

About 45 minutes in two containers. An enemy counts only if the scripts and the simulator handle it, which is checked first.

*Settled before any fight of step 0 was played, 2026-12-27* (`research/pays_probe.py`), where it differs from the above this counts:

- *A likely reason to test with it,* from `upgrades.md`, section 7: Stimpack is punished where 10 health less means that one hit fewer kills. A model gets the damage of each enemy's hit and its own health as inputs, so it could learn this. Ten candidates where it is so: 4 Cyclones, 2 Brood Lords, 7 Hydralisks, 5 Stalkers, 7 Marauders, 6 landed Vikings, 5 Hellbats, 2 Archons, 6 Roaches with one attack upgrade, 7 Adepts. Four where it is not: 1 Thor, 2 Ultralisks, 6 Roaches, 5 Ravagers. All against Marines with only Stimpack.
- *Size on one map, measure on others:* the number of Marines is chosen on Ley Lines, 24 starts for each number and rule, at most six numbers. Of those where the better rule wins 40 to 85%, the one with the largest difference is taken. Then 288 starts on Persephone, Pylon and Torches, for at most the four that look worst for Stimpack and the two that look best. Only these count.
- *Punishes or pays:* at least 15 points, 95% range beside 0, and the better rule wins 40 to 85%, all on the three maps.
- *The lots,* drawn before the first fight with seed 20261227: Archon, Hellbat, Viking, Thor, Adept, Ultralisk, Hydralisk, Brood Lord, Roach, Ravager, Marauder, Cyclone, Roach with upgrade, Stalker. The first two in this order that punish, and the first that pays, stay out of all lessons.
- *Time:* up to 80 minutes in two containers, not 45, as more numbers are tried.

**Round 1, the sizes on Ley Lines,** 24 starts each. Won by the rule without and with Stimpack, in percent, by the number of Marines:

| Enemy | | Taken |
|---|---|---|
| 4 Cyclones | 13: 12, 8. 14: 46, 38. 15: 96, 58 | 14 |
| 7 Adepts | 12: 17, 17. 13: 71, 62. 14: 100, 100 | 13 |
| 2 Archons | 12: 29, 38. 13: 79, 79. 14: 92, 100 | 13 |
| 6 Roaches, one attack upgrade | 12: 17, 29. 13: 79, 79. 14: 100, 100 | 13 |
| 7 Hydralisks | 13: 0, 33. 14: 25, 62. 15: 54, 88 | 14 |
| 6 landed Vikings | 14: 0, 8. 15: 17, 46. 16: 58, 88 | 15 |

Not usable by the 40 to 85%: Stalkers, Marauders, Roaches, Ravagers and the Thor (Stimpack helps against all of them, for Roaches from 12 to 92%), Hellbats (always won), Ultralisks (never). Brood Lords cannot be staged, because of their Broodlings.

*The likely reason does not hold alone:* one hit fewer also kills against Hydralisks, Stalkers, Marauders and Vikings, and there Stimpack helps.

*Written after these sizes and before any measurement:*

- All six taken are measured, and also 15 Marines against 4 Cyclones, which the 85% left out though it looks worst of all. What punishes or pays is judged as before.
- *Round 2, only sizes at first, ten more fights* in which 3 hits become 2, most of them from far: more or fewer Cyclones, Cyclones with Marines, Ravagers with an attack upgrade, these with Roaches, 2 Immortals + 2 Stalkers, 4 Ghosts + 2 Marauders, 10 Adepts, 1 Immortal + 4 Adepts, 8 Roaches with the upgrade. At most three are measured, those that look worst for Stimpack.
- *The lots stay as drawn,* by the kind of enemy: all fights with Cyclones count as one, and so do all with Roaches or Ravagers, at the place of the Roach. Fights with Ghosts or Immortals in them cannot be kept out, as both are taught. Two fights kept out are of two kinds.

### Step 0 came out: one new kind punishes Stimpack, two were needed. Step 1 does not start

288 same starts on Persephone, Pylon and Torches, only the rule plays, Marines with only Stimpack:

| Marines | Enemy | Without | With | Difference, 95% range | By the limits |
|---|---|---|---|---|---|
| 14 | 4 Cyclones | 53.1% | 31.9% | -21.2 (-28.8 to -13.9) | **punishes** |
| 18 | 5 Cyclones | 68.4% | 42.4% | -26.0 (-33.3 to -18.8) | **punishes** |
| 15 | 4 Cyclones | 91.3% | 74.3% | -17.0 (-23.3 to -10.8) | too easy |
| 13 | 3 Roaches + 3 Ravagers, one attack upgrade | 27.1% | 20.1% | -6.9 (-12.5 to -1.0) | neither, too hard |
| 13 | 6 Roaches, one attack upgrade | 78.8% | 73.3% | -5.6 (-11.8 to 0.7) | neither |
| 13 | 7 Adepts | 65.6% | 60.4% | -5.2 (-12.5 to 2.1) | neither |
| 13 | 2 Archons | 72.9% | 87.5% | +14.6 (9.0 to 20.1) | neither, too easy |
| 15 | 6 landed Vikings | 18.8% | 35.1% | +16.3 (10.4 to 22.2) | too hard |
| 14 | 7 Hydralisks | 20.8% | 69.4% | +48.6 (42.0 to 55.2) | **pays** |

- *By the lots,* 7 Hydralisks and the Cyclones stay out of all lessons.
- *Two fights punish it, but both with Cyclones,* and two kept out have to be of two kinds, as written before the measurement. So the condition is missed.
- Round 2, sizes only: 2 Immortals + 2 Stalkers and 4 Ghosts + 2 Marauders did not punish it, though Immortals or Ghosts alone do. 4 Ravagers with the upgrade looked bad for Stimpack in a fight that was too easy (88 to 54%, 24 starts); not measured.
- *Fights that punish Stimpack are rare:* of 24 tried here, only those with Cyclones. In most, using it is right or makes little difference. So what `army/stim` lacks matters in fewer fights than Ghosts and Immortals alone suggest. How often they occur in real games is not known.

**A changed plan, approved by the user on 2026-12-27** (passed on by Orchestrator), for one run: teach `no-stim` with Hellions, Ghosts and Immortals, and keep out both fights with Cyclones and the one with Hydralisks. All other lessons and limits as in step 1; the first limit is then on the two Cyclone fights, the second on Hydralisks and the Zealots with Stalkers. It is a weaker test, as only one kind of enemy that punishes it is new to the model: a good result would show that it knows more than the names that it was taught, a bad one that this way does not work. About 90 minutes.

*Settled before the lessons:* each limit is judged on starts 50000 and up, as in section 15. Limit 1: 14 Marines against 4 Cyclones and 18 against 5, 288 each, against `army/steady`. Limit 2: 14 Marines against 7 Hydralisks and 12 Marines + 4 Marauders against 8 Zealots with Charge + 3 Stalkers, 288 each, against `army/stim`. The lessons have 13 kinds of fights: the eleven of `army/stim`, Ghosts and Immortals. `army/stim` plays the Cyclones too, for comparison, without a limit.

### How `army/careful` ended: six limits met, the one it was made for missed

Lessons at commit 34ba23d, 7 minutes, nothing beside them. As taught on held-back fights: `stim` 98.5%, `no-stim` 92.2%. Same starts, most likely actions, hidden enemies:

| | Against | Fights each | `army/careful` | The other | Difference, 95% range | Limit |
|---|---|---|---|---|---|---|
| **Cyclones, never taught** | `army/steady` | 576 | 56.2% | 75.3% | **-19.1 (-24.0 to -14.1)** | loses at most 10: **missed** |
| Hydralisks, and Zealots with Charge + Stalkers, never taught | `army/stim` | 576 | 73.1% | 77.1% | -4.0 (-8.2 to 0.0) | loses at most 10: met |
| The three fights that need Stimpack | `army/stim` | 864 | 63.7% | 60.3% | +3.4 (-0.3 to 7.1) | loses at most 5: met |
| Ghosts and Immortals, now taught | `army/steady` | 576 | 74.0% | 74.7% | -0.7 (-4.2 to 2.8) | loses at most 5: met |
| Hellions | `army/steady` | 576 | 62.2% | 59.5% | +2.6 (-2.3 to 7.3) | loses at most 5: met |
| Equal fights without upgrades | `army/steady` | 1,152 | 80.3% | 76.9% | +3.4 (0.8 to 6.0) | loses at most 3: met |
| Full test, set v1 | `army/steady` | 1,728 | 90.0% | 90.0% | 0.0 (-1.5 to 1.6) | loses at most 2: met |

Uses of Stimpack for each unit, and the share of fights won:

| Enemy | `army/careful` | `army/stim` | `army/steady` |
|---|---|---|---|
| 4 Cyclones | 0.31, 56.9% | 1.00, 52.1% | 0.01, 76.4% |
| 5 Cyclones | 0.35, 55.6% | 1.00, 65.3% | 0.01, 74.3% |
| 7 Hydralisks | 0.99, 68.4% | 1.00, 77.4% | 0.02, 40.3% |
| 6 Ghosts | 0.04, 65.3% | 1.00, 34.7% | 68.1% |
| 3 Immortals | 0.05, 82.6% | 1.28, 39.6% | 81.2% |
| 7 Hellions | 0.03, 62.2% | 0.05, 61.5% | 59.5% |
| The four that pay (three needed, and Zealots with Stalkers) | 1.2 to 1.6 | 1.2 to 1.6 | |

- *It learned what it was taught,* and lost nothing for it: Ghosts and Immortals went from 37% to 74%.
- *What it was not taught it knows by a third:* against Cyclones a unit uses Stimpack a third as often as `army/stim` does. But it does not win more for it (-2.4, -7.3 to 2.4). So using it less often was not enough; why is not known.
- *Lock On may be part of it,* as written in section 18 before this result: the game casts it by itself, and no input shows it. It does not excuse the miss, and is not shown. It could be tested with Lock On switched off.
- *Not known:* whether more kinds of enemies would help. We have found no other that punishes Stimpack.
- Reported without a limit: against an enemy that uses Stimpack too 69.8%, `army/stim` 63.9% (+5.9, -1.4 to 13.5). Trade in the full test +48.9 for each 100 of ours, `army/steady` +49.2. 16 Marines against 5 Zealots + 3 Stalkers: -4.9 (-9.7 to -0.7), one of twelve fights, where `army/stim` lost too (-6.9).

**What it means for the models.** By the sentence written before, `army/careful` does not replace the two, and the Terran units start from `army/steady`. In fact it is as good as the better of the two in every other row, so with Stimpack it is the best we have, except against Cyclones. Whether step B should start from it all the same is a decision after the results, against this rule, and not mine to make.

### Which model counts as best where, until one is best in both

| Units | Enemy | Best model | Why |
|---|---|---|---|
| Without Stimpack | any | `army/steady` | full test 90.0% against 89.1%, not clearly apart; clearly better on the two maps never seen |
| With Stimpack | one that it helps against (sections 14 and 15), or equal Terran armies that use it too | `army/stim` | +49 and +47 points |
| With Stimpack | one that punishes it: Ghosts, Immortals | `army/steady` | +37 points |
| With Stimpack | not known | none | depends on the enemy, and that is what is missing |

A new model is best in both if it meets all the limits below. Then it replaces the two.

### Step 1: the lessons, from `army/steady`

| Fights | Who teaches |
|---|---|
| 7 Hellions, 6 Ghosts, 3 Immortals, and the others of step 0 that punish | `no-stim`, each counts 10 times |
| The five of `army/stim` that need it, and the others of step 0 that pay | `stim`, each use counts 10 times |
| The five without upgrades of `army/stim` | nobody: stay as it is |

`no-stim` teaches what the model did before in those moments. From `army/stim` that would be "use it". So for these fights the lesson has to come from `army/steady`: *either* start from `army/steady` and teach everything at once, *or* change the code. The first needs no new code and is the choice.

At most 14 kinds of fights, for the memory; 4 lessons of 180 fights. *Stop:* `stim` or `no-stim` below 85% as taught on held-back fights: no tests. Less than 3 GB free: the lessons stop.

### Limits, against `army/stim` unless said otherwise

| | Fights each | Limit |
|---|---|---|
| The unseen fights that punish, together | 576 | loses at most 10 points on `army/steady` |
| The unseen fight that pays, and 8 Zealots with Charge + 3 Stalkers, together | 576 | loses at most 10 points |
| The three fights that need Stimpack | 864 | loses at most 5 points |
| Ghosts and Immortals, now taught | 576 | loses at most 5 points on `army/steady` |
| 7 Hellions | 576 | loses at most 5 points on `army/steady` |
| The equal fights without upgrades | 1,152 | loses at most 3 points on `army/steady` |
| The full test, set v1 | 1,728 | loses at most 2 points on `army/steady` |

A loss is judged by the measured difference; the range is reported. *Reported, no limit:* uses per unit by fight, the enemy with Stimpack, the two maps never seen.

*If the first limit is missed and the taught fights are good,* it again learned enemies by heart. Then more examples are not the way, and the next idea is to let the model learn from who won, with and without Stimpack.

*Time:* 45 minutes for step 0, 10 for the lessons, 80 for the tests, so about 2 hours 15 minutes together, over the 2 hours that may start without asking. Step 0 is a measurement of its own and can be done separately.

## 18. The Terran ground units: each alone, then mixed

Written on 2026-12-27, while the tests of `army/careful` were running and before any result of them. Asked for by the user: each Terran ground unit by itself against diverse enemies, then mixed compositions; SCVs and landed Vikings too. Nothing of it has been run. What each unit needs in the code is in `terran-units.md` (Inputs).

### What we start from

- **One policy for all units, throughout.** It sees what a unit can do (health, range, speed, period, damage of each hit), not its name (ADR 0004). So part of what it learned with Marines may carry over. That is measured first, and lessons are given only where it falls short.
- **"The best model"** is `army/careful` if it meets all its limits, otherwise `army/steady`. It is settled before step A starts.
- **Marines** are covered by sections 11 to 17.

### The units and their teachers

| Unit | Fights today with | Teacher now | What no rule of ours does |
|---|---|---|---|
| Marauder | weapon, Stimpack | `kiting`, `stim` | aim by its bonus against armored |
| Reaper | weapon | step back (new) | grenade |
| Hellion | weapon | step back (new) | line up its flame |
| Hellbat | weapon, almost melee | aim, and attack-move | hit several at once |
| Ghost | weapon | step back (new) | Snipe, EMP, cloak |
| Cyclone | weapon | step back (new) | Lock On |
| Siege Tank | weapon, not sieged | step back (new) | siege and leave it |
| Thor | weapon | aim | its other mode |
| Viking, landed | weapon | step back (new) | take off and land |
| SCV | melee weapon | melee (new) | repair |
| Widow Mine | nothing | none | burrow and hit: needs its ability first |

*The new rules, in `lessons.py`, beside the old ones so that old results stay comparable:*

- `step-back`: `kiting` with two changes. It steps back from any enemy that reaches less far than the unit, not only from melee ones. And it does so once the shot is out, for a share of the unit's period, not for the last 11 frames: that number fits a Marine, a Hellion stands still for most of its reload with it. The share is chosen on Ley Lines for all units together, not for each.
- `melee`: for SCVs, and tried for Hellbats. Attack the weakest enemy that is close, otherwise attack-move, never step back. Kiting does not fit a unit that has to touch its enemy. Whether it is better than attack-move is measured; if not, SCVs have no teacher and stay as they are.

### Step A: measure, no training. About 95 minutes, three containers

1. *Enemies.* Three of each race, melee and ranged: Marines, Marauders, Hellbats; Zealots, Stalkers, Adepts; Zerglings, Roaches, Hydralisks. SCVs get enemies that fit: Marines, SCVs, Zealots, Probes, Zerglings, Drones. No upgrades on either side.
2. *Sizes* on Ley Lines, 24 starts for each size and rule. The side with more units changes its number, as one more or less matters least there. Taken: the size where the better rule wins nearest to 62%, if it is within 40 to 85%. The rest are left out. About 35 minutes.
3. *Measure* on Persephone, Pylon and Torches, 90 same starts each (30 on a map): the best model, `kiting`, the new rule, and attack-move for SCVs and Hellbats. Hidden enemies, most likely actions. About 60 minutes.
4. *A unit falls short* if the model wins at least 10 points less than its best rule over all its fights together, 95% range below 0. The best rule is the one that wins most over all fights of that unit *in the sizing on Ley Lines*, so there is one teacher for each. It is not chosen on the fights that show the gap: that would make it look too large. A unit that does not fall short gets no lessons.
   *Since section 19:* it also falls short if it trades at least 10 worse for each 100 of our value, range below 0. The best rule is the one with the best trade in the sizing. Sizes are still chosen by wins, and the fights and lots do not change.
5. *A rule is good enough as a teacher* if it beats the model by that. Where it does not and all lose, no lesson helps, and the unit waits for its ability or for PPO.

6. *Time.* 78 fights (without Cyclones) × 90 starts × 3 players are about 21,000 fights: 60 minutes at the rate of the rule in three containers, more with the model. If sizing took more than 40 minutes, or the first ten minutes show that all of it would pass two hours, it is split in two parts by unit: Marauder, Reaper, Hellion, Ghost, Siege Tank first, the others later. Never by result.
7. *Before it:* Inputs checks the damage, range and period of these weapons with real hits. Fights that end by time are counted, as walls and passages are not measured for the size of Thors and Tanks.
8. *Cyclones are left out of step A.* The game casts their Lock On by itself, and the inputs then show a loaded weapon that does not shoot. They come back with their ability in step C. As enemies in section 17 they used it too, probably. So "Cyclones punish Stimpack" may be about Lock On and not about the hits of a weapon, which the model does see. That does not change the limits there, but what a miss would mean.

9. *Unit by unit* (added on 2026-12-27 after sizing Marauders and Hellions, before any measurement). Each unit is measured as soon as its sizes are known. All five are measured before any lesson, as the order of the pairs depends on all of them.
   `step-back` is measured with its share of 0.8, although the share is chosen for all units together only when all sizes are known. If another share is chosen, `step-back` alone plays the same starts again with it, and only those fights count for the rule. What was measured does not enter the choice of the share.
   **Chosen on 2026-12-27: 0.95.** 28 fights (none of the kept-out ones), 24 same starts each. Range over fights and starts:

   | Share | Wins | Trade | Wins against 0.8 | Trade against 0.8 |
   |---|---|---|---|---|
   | 0.5 | 19.9% | -34.2 | -42.3 (-51.6 to -31.8) | -42.6 (-55.7 to -29.9) |
   | 0.8 | 62.2% | +8.4 | | |
   | 0.95 | 79.5% | +27.8 | +17.3 (9.8 to 24.7) | +19.4 (12.7 to 26.7) |

   Better for each of the five units, for Siege Tanks not beyond chance (+0.8 wins, -14.2 to 13.3). 0.95 is the largest that was tried, so the best may lie even higher; that is not looked for now. As written above, `step-back` alone plays the measured starts again with 0.95, from the same code (762a0ba) with nothing else changed, and only those fights count for the rule. *What this does to the results so far:* the gaps in points 11 to 14 were measured against a weaker teacher, so they and the choice of the lessons are provisional until then. The sizes stay, although the rule now wins more than the 62% that they aimed at.

10. *The second part* (Hellbats, Thors, landed Vikings, SCVs), written on 2026-12-27 when all sizes of the first five units were known, before any fight of the second.
   - *What sizing cost:* 45 fights, 146 sizes tried, 3.2 for each. 38 fights are usable.
   - *A better first guess does not exist in these numbers.* Starting from armies of equal value misses the fair size by a typical factor of 1.46. Guessing one unit from the other four: by the enemy 1.47, by the sizes of the same unit found so far 1.41, by both 1.42. A fair size is about the pair, not about either side. So sizing still starts from equal value.
   - *What does save time:* a size is dropped after 8 of its 24 starts if the best rule won none or all of them. Counted over the 146 sizes, this would have stopped 65, none of them wrongly (between 40 and 85% in the end), and saved 27% of the playing time.
   - Nothing else changes: the size is still chosen from those played in full, by the same limits.

11. *Hellions came out* (90 starts in each of 8 fights, three maps): `army/steady` wins 65%, `step-back` 62% (+2, -2 to 7), trade +16 against +13 (+3, -2 to 8). **They do not fall short.** But by enemy they are far apart:

    | Enemy, its range | steady | step-back | Difference in points |
    |---|---|---|---|
    | Hydralisk, 5 | 89% | 42% | +47 (36 to 58) |
    | Marine, 5 (kept out) | 93% | 56% | +38 (28 to 49) |
    | Stalker, 6 | 89% | 64% | +24 (14 to 34) |
    | Marauder, 6 | 96% | 83% | +12 (6 to 20) |
    | Zealot, melee | 58% | 70% | -12 (-26 to 1) |
    | Roach, 4 | 53% | 66% | -12 (-27 to 2) |
    | Adept, 4 (kept out) | 30% | 57% | -27 (-40 to -13) |
    | Hellbat, 2 | 9% | 59% | -50 (-61 to -39) |

    *A guess, written before any Reaper or Siege Tank was measured:* the model learned to step back from melee enemies only, as its teacher `kiting` does, and not from enemies that shoot, but less far than itself. Marauders on one map and Ghosts on one map fit that. If it is right, then
    - Reapers (range 5) lose at least 10 points to the rule against Hellbats, Adepts and Roaches, and less or nothing against Marines, Marauders, Stalkers and Hydralisks;
    - Siege Tanks (range 7) lose at least 10 points against nearly every enemy that shoots, as all of them reach less far.

    If so, the lesson is one and the same for all units: step back from whom you outrange. It would then be taught in those fights, whichever unit it is, and the model left as it is in the others. *That would change step B,* which chooses whole units. It is proposed to Orchestrator with all five results, not decided here.

12. *Marauders and Ghosts came out,* 90 starts in each of 7 fights, three maps, before any Reaper or Siege Tank was judged. Points of `army/steady` less `step-back`:

    | Enemy, its range | Marauders (6) | Ghosts (6) |
    |---|---|---|
    | All together | 41 against 65%: -24 (-30 to -18), trade -19 (-24 to -14) | 11 against 59%: -48 (-55 to -41), trade -48 (-54 to -42) |
    | Marine, 5 | -63 | -71 |
    | Hydralisk, 5 | not usable | -69 |
    | Adept, 4 | -43 | -61 |
    | Roach, 4 | -60 (kept out) | -43 |
    | Hellbat, 2 | -18 | -53 (kept out) |
    | Marauder, 6 | -8 (-22 to 7) | not usable |
    | Zealot, melee | +23 (kept out) | -10 (-23 to 3, kept out) |
    | Zergling, melee | +2 (-10 to 13) | -30 (-43 to -17) |

    **Both fall short,** in wins and in trade. The guess of point 11 holds for all enemies that shoot less far. *It does not explain Ghosts against Zerglings.* Those are melee, and the model is still behind.

13. *Reapers came out* (90 starts in each of 9 fights, three maps): `army/steady` wins 42%, `step-back` 53% (-11, -17 to -6), trade -21 against -3 (-18, -22 to -14). **They fall short.**

    | Enemy, its range | steady | kiting | step-back | steady less step-back |
    |---|---|---|---|---|
    | Hellbat, 2 | 0% | 0% | 48% | -48 (-58 to -38) |
    | Zealot, melee | 21% | 0% | 66% | -44 (-56 to -33) |
    | Marine, 5 (kept out) | 9% | 46% | 51% | -42 (-53 to -30) |
    | Marauder, 6 | 67% | 63% | 77% | -10 (-22 to 1) |
    | Zergling, melee | 52% | 0% | 57% | -4 (-18 to 9) |
    | Stalker, 6 (kept out) | 39% | 58% | 41% | -2 (-16 to 12) |
    | Hydralisk, 5 | 60% | 56% | 60% | 0 (-13 to 13) |
    | Roach, 4 | 59% | 68% | 54% | +4 (-9 to 19) |
    | Adept, 4 | 69% | 66% | 26% | +43 (30 to 56) |

    **The guess of point 11 is wrong for Reapers.** It foresaw a gap against Hellbats, Adepts and Roaches, and none against Marines. Only Hellbats came out so. Marines and Zealots are where the gap is, and against Adepts the model is far better than the rule. So "step back from whom you outrange" is not the one lesson that is missing. *What holds in all four units so far:* which enemy it is matters more than which unit of ours, the rule is much better in some fights and much worse in others, and no single range or type explains which.
    Also, `step-back` is not the better rule everywhere: for Reapers against Adepts, Roaches and Stalkers it is `kiting`. By trade, choosing the rule for each fight on Ley Lines names the same one as the other three maps in 27 of the 31 fights of the four units.

14. *Siege Tanks came out,* unsieged, 90 starts in each of 7 fights, three maps: `army/steady` wins 18%, `step-back` 62% (-44, -50 to -38), trade -36 against +5 (-40, -46 to -35). **They fall short,** in every fight with ranges below 0: Marines -67, Hydralisks -62, Roaches -53, Hellbats -47 (kept out), Zerglings -31, Marauders -26, Zealots -22 (kept out). The guess of point 11 is right for them, but the melee enemies fall in too.

**Step A, first part, in one table** (wins; trade for each 100 of ours):

| Unit | steady | step-back | Difference | Falls short |
|---|---|---|---|---|
| Ghost | 11%; -53 | 59%; -5 | -48 (-55 to -41); -48 (-54 to -42) | yes |
| Siege Tank, unsieged | 18%; -36 | 62%; +5 | -44 (-50 to -38); -40 (-46 to -35) | yes |
| Marauder | 41%; -2 | 65%; +17 | -24 (-30 to -18); -19 (-24 to -14) | yes |
| Reaper | 42%; -21 | 53%; -3 | -11 (-17 to -6); -18 (-22 to -14) | yes |
| Hellion | 65%; +16 | 62%; +13 | +2 (-2 to 7); +3 (-2 to 8) | no |

**The lots,** drawn before any fight with seed 20261228, two enemies of different races for each unit. They stay out of all lessons and of choosing the share above:

| Unit | Kept out | May be taught |
|---|---|---|
| Marauder | Zealot, Roach | Stalker, Marauder, Hydralisk, Zergling, Adept, Hellbat, Marine |
| Reaper | Marine, Stalker | Hellbat, Hydralisk, Roach, Zealot, Marauder, Adept, Zergling |
| Hellion | Adept, Marine | Marauder, Stalker, Hydralisk, Roach, Hellbat, Zealot, Zergling |
| Hellbat | Hydralisk, Marauder | Zealot, Marine, Stalker, Zergling, Hellbat, Roach, Adept |
| Ghost | Hellbat, Zealot | Hydralisk, Marine, Stalker, Adept, Marauder, Roach, Zergling |
| Cyclone | Marauder, Adept | Roach, Zergling, Hydralisk, Marine, Zealot, Hellbat, Stalker |
| Siege Tank | Zealot, Hellbat | Stalker, Marine, Roach, Hydralisk, Marauder, Zergling, Adept |
| Thor | Hydralisk, Stalker | Zergling, Hellbat, Roach, Adept, Zealot, Marauder, Marine |
| Viking | Marine, Zealot | Marauder, Zergling, Hellbat, Hydralisk, Roach, Adept, Stalker |
| SCV | Zealot, Zergling | Probe, SCV, Drone, Marine |

If a kept-out fight can not be sized, the next in the row takes its place. A unit is taught only if its lessons still have at least one enemy of each race, one melee and one ranged.

### Step B: lessons, two units at a time, about 90 minutes each

- *Order:* the units that fall short most first. Two that share a teacher go together, so that a miss can be told apart by unit and not by rule.
- *Fights:* at most 14 kinds, for the memory: up to four of each new unit, and six that stay as they are: 10 Marines, 10 Marines + 5 Marauders, Adepts + Stalkers, Zealots with Charge, Hellions and Ghosts. Of each unit learned before, one fight replaces one of these in turn. 4 lessons of 180 fights, 25% of the decisions that stay.
- *Starts from* the last model that met its limits. A model that misses one is not built upon.
- *Stop:* below 85% as taught on held-back fights for either unit, no tests. Below 3 GB free, the lessons stop. One attempt for each pair; a second is a new plan.

**From which model: `army/careful`, decided by the user on 2026-12-27** (passed on by Orchestrator), after its results were known and against the rule in "What we start from", which said `army/steady`, as `army/careful` missed a limit. The reason: it is level with or better than `army/steady` except against Cyclones, and it can use Stimpack.

- Step A goes on with `army/steady` as started, so the gaps it finds are those of `army/steady`. Before the lessons for a pair of units, `army/careful` plays that pair's fights on the same starts, about 15 minutes. A unit in which it does not fall short by the sentence in step A gets no lessons. The limits are against `army/careful`.
- All limits on Stimpack stay in. The two Cyclone fights are measured each time too, 288 each: a later model may lose at most 5 points there on `army/careful` (56.2%), and the number shows whether seeing Lock On helps.

**The choice of the lessons, by fight and not by unit.** Written on 2026-12-27 at about 11:50, asked for by Orchestrator, before the Siege Tanks came out. Four units were known then, and of the Tanks one fight on one map (20 Marines: 17 against 83%). It replaces "a unit falls short, so it is taught" and the fights in the list above. `research/units_judge.py choose` applies it; nobody picks by hand.

1. *Who is compared.* `army/careful`, as the lessons start from it, not `army/steady`. It plays all 38 usable fights on the starts of step A (90 each, seed 60000) before the first lesson, about half an hour.
2. *The teacher of a fight* is the rule that trades better there in the sizing on Ley Lines, `kiting` or `step-back`.
   *With the share of 0.95* (written on 2026-12-27 at 14:30, when one of its three maps was known): `step-back` counts with its fights at 0.95 on Ley Lines, from the comparison of the shares. The kept-out fights were not played there; for them it counts with 0.8, which can only make it look worse, and it teaches nothing there anyway.
3. **Taught:** the teacher is ahead of the model by at least 10 points of wins or 10 trade for each 100 of ours, with that 95% range above 0, and the other of the two is not worse with its range below 0.
4. **Held as it is:** every other fight that is not kept out. It is never taught, also if the rule looks a little better.
5. **A kept-out enemy is never chosen,** neither to teach nor to hold. By the same sentence it is marked beforehand as "should gain" or "should hold".
6. *Which two units first:* those whose taught fights have the largest leads in trade, added up. The others wait, so that it can be seen if they are helped.
7. *In a run:* of each of the two units at most four taught fights, those with the largest leads in trade. Six fights are held: 10 Marines, Adepts + Stalkers, Zealots with Charge, Ghosts as enemies, and of each of the two units the fight in which the model is furthest ahead of its rule. If a unit has no such fight, 10 Marines + 5 Marauders and Hellions as enemies take the places.

*Judged on new starts.* A fight that is chosen because the rule was ahead there looks better for the rule than it is. So after the lessons `army/careful`, the new model and the rules all play again with **seed 90000**, on the same three maps, whose places are the same, and on Magannatha and Ultralove, where nothing was ever taught or chosen. Leads and gains are both counted there, never on seed 60000.

*The limits for units change with it,* all on new starts, together over the two units:

| Fights of the two units | Limit |
|---|---|
| Taught | gain at least half of what the teacher is ahead on the new starts, range above 0 |
| Kept out, "should gain" | range of the gain above 0 |
| Kept out, "should hold", and those held or not used | lose at most 5 points |

The limits for the full test, Stimpack, Cyclones and earlier units stay.

**Step A is final** (2026-12-27, 15:05): `army/careful` against `step-back` at 0.95, 38 fights, 3,420 same starts, three maps, hidden enemies. The table with 0.8 and `army/steady` above stays as it was measured.

| Unit | `army/careful` | `step-back` 0.95 | `careful` less the rule: wins; trade | Falls short | Fights to be taught, leads added up |
|---|---|---|---|---|---|
| Reaper | 8%; -61 | 71%; +16 | -63 (-67 to -59); -77 (-81 to -73) | yes | 7, 598 |
| Ghost | 11%; -53 | 82%; +26 | -71 (-77 to -65); -78 (-85 to -72) | yes | 5, 409 |
| Siege Tank, unsieged | 18%; -36 | 75%; +19 | -57 (-63 to -51); -54 (-60 to -49) | yes | 5, 288 |
| Hellion | 59%; +7 | 72%; +27 | -14 (-18 to -10); -21 (-25 to -17) | yes | 3, 246 |
| Marauder | 34%; -7 | 84%; +38 | -50 (-55 to -45); -45 (-50 to -40) | yes | 4, 210 |

**The Reaper's row was offered an ability that the models were not taught** (found on 2026-12-27 at 18:40): the grenade, to `army/careful` and `army/steady`. How much of their loss it is, is measured again. The other four rows stand: that code had no Snipe, EMP, siege mode or change of form.

Hellions are not behind everywhere: against Hydralisks, Marines, Marauders and Stalkers the model is far better than the rule. And `army/careful` is behind `army/steady` with units alone: 26% against 36% wins, trade -12.5 (-13.6 to -11.5), nearly all of it Reapers (8% against 42%). The lessons still start from it, as the user decided: `army/steady` hardly uses Stimpack, and the loss is in what is taught now. This was said after the numbers were known.

### The first lessons of step B: Reapers and Ghosts, `army/solo-1`

Written on 2026-12-27 at 15:10, before the start. The user's yes of 14:40, passed on by Orchestrator: "Yes, don't stop training try new or next step".

- *Taught,* all by `step-back`, the four largest leads of each unit: 9 Reapers against 12 Hellbats, 9 against 12 Zealots, 21 against 12 Roaches, 18 against 10 Adepts (69.3; Hydralisks had 68.7); 6 Ghosts against 12 Hydralisks, 22 Marines, 12 Adepts, 6 Roaches.
- *Held:* 10 Marines, Adepts + Stalkers, Zealots with Charge, Ghosts as enemies, and as neither unit has a fight where the model is ahead, 10 Marines + 5 Marauders and Hellions as enemies.
- *How:* from `army/careful`, 4 lessons of 180 fights, weight 10, a quarter of the decisions that stay. As for `army/careful`. No PPO.
- *No waiting enemy in it:* at the start of a fight the inputs are the same whether he waits or comes, so "go" there and "as it was" in the usual fights would be two answers to one question. The switch does it, tied to the mission.
- *Stop:* below 85% as taught on held-back fights for either unit, and no tests are played. Below 3 GB free the lessons stop. One attempt.
- *Limits, all against `army/careful`.* The first four on new starts: seed 90000, 90 for each fight, on Persephone, Pylon, Torches, Magannatha and Ultralove. By trade, and wins are reported beside it.

| | Fights | Limit |
|---|---|---|
| The eight taught, for each unit | 360 each | gains at least half of what the rule is ahead there, range above 0 |
| The four kept out, Reapers against Marines and Stalkers, Ghosts against Hellbats and Zealots | 360 | range of the gain above 0 |
| The four of the two units that were not used | 360 | lose at most 5 points of wins |
| Hellions against Marines, Marauders, Stalkers, Hydralisks, and Marauders against Marauders: where the model is level or ahead | 450 | lose at most 5 points of wins together |
| Full test, set v1 | 1,728 | loses at most 2 points of wins, and 2 of trade |
| 20 Marines against 20 | 288 | loses at most 5 points |
| Those that need Stimpack; those that punish it (Hellions, Ghosts, Immortals) | 864 each | lose at most 5 points each |
| Cyclones | 576 | lose at most 5 points |

- *Reported without a limit:* all 38 fights of the five units, to see if Siege Tanks, Marauders and Hellions are helped, by the rule below.
- *If a limit is missed,* the next pair starts from `army/careful` and not from this model, and what went wrong comes first.
- *Time, a guess:* 10 minutes of lessons alone on the computer, then about 80 minutes of tests in up to three containers.

**The first attempt was cut off by the memory, not by its result** (2026-12-27, 15:29 to 15:36). After three of four lessons less than 3 GB were free, and it stopped as written. These lessons hold more decisions than those of `army/careful` (299,000 after the third, against 205,000), as there are up to 21 Reapers in a fight. As taught after the third: Reapers 87%, Ghosts 91%. `model.zip` in `army/solo-1` is that of three lessons; it is not tested, as the plan was four.

*Repeated as `army/solo-2`,* the same in everything but 4 games at a time instead of 6, which needs about 3 GB less and changes only in which order the fights are played. Nothing was tested in between, so nothing that was seen could have led to the change. If it is cut off as well, there is no third try with these fights: then fewer fights for each lesson are a new plan.

**Result: `army/solo-2` misses the limit of the full test, so `army/careful` stays our best model** (2026-12-27, lessons 15:38 to 15:49, tests until 18:17). As taught on held-back fights: Reapers 91.5%, Ghosts 93.6%. All against `army/careful` on the same starts, 95% ranges in brackets.

| | Result | Limit | |
|---|---|---|---|
| Reapers, taught, 360 | trade +102.4 (96.3 to 108.2), the rule +109.9; wins +80.3 | half of the rule's lead | met |
| Ghosts, taught, 360 | trade +80.5 (72.6 to 88.1), the rule +82.7; wins +74.2 | half of the rule's lead | met |
| Kept out, 360 | trade +22.0 (16.8 to 27.4), the rule +57.9; wins +22.2 | above 0 | met |
| Same units, not used, 360 | wins +14.7 (10.3 to 19.2) | -5 | met |
| Hellions and Marauders where the model was level or ahead, 450, change of form not offered | **wins -5.8 (-10.4 to -1.1)**; trade -1.9 (-6.2 to 2.4) | -5 | **missed** |
| Full test v1, 1,728 | **wins 90 to 81%, -9.4 (-11.3 to -7.6); trade -13.7 (-15.2 to -12.2)** | -2 and -2 | **missed** |
| 20 Marines against 20, 288 | wins -2.8 (-8.0 to 2.1) | -5 | met |
| Needs Stimpack, 864 | wins -4.4; one of the three, 40 Zerglings with speed, -21.2 (-28.5 to -14.2) | -5 | met |
| Punishes Stimpack, 864 | wins +0.2 | -5 | met |
| Cyclones, 576 | wins +13.7 (8.5 to 18.9) | -5 | met |

- *The first four rows were offered abilities that `army/careful` was not taught:* the grenade to Reapers, Snipe and EMP to Ghosts. So part of the gain may only be that `army/solo-2` learned not to use them. `army/careful` plays the same starts again with no ability offered (`measure-bare-careful`), and `army/steady` its Reapers (`measure-bare-steady`). The rows from v1 on are Marines and Marauders and are not touched.
- *Lost in v1:* 16 Marines against 34 Zerglings 95 to 42% wins, Banelings + Zerglings 100 to 70%, Zealots + Stalkers 97 to 76%, 8 Zealots 100 to 94%. Marines and mixes of Marines + Marauders against themselves, and Roaches + Zerglings, kept their wins.
- *It is the model, not the code:* `army/careful` played v1 on older code (34ba23d), but Marauders alone lose as much with both models on the same code: against Zealots 80 to 19%, against Zerglings 56 to 8%.
- *Not good everywhere with the new units either:* Reapers against Stalkers, kept out, fell from 21 to 0% wins.
- *Likely cause, not tested:* only one of the six fights that were held was against enemies that have to touch us, 8 Zealots with Charge, and that one kept its wins (+1.0). Against 40 Zerglings the new model steps back in 19% of its decisions instead of 37%.

**Hellions and Siege Tanks were measured wrongly.** Since step A they can change form, and `army/careful`, taught to use Stimpack just before contact, does it all the time: 62 to 89% of its decisions fall in a change, and it won 0 of 1,350 fights. With the change not offered, 18 starts each: Hellions against 16 Marines 89% instead of 0%, 4 Tanks against 20 Marines 17% instead of 0%. Step A was "weapons only", so both models repeated these 15 fights without the change (`measure-forms-old`, `measure-forms-new`, 1,350 fights each, 19:10). `army/careful` then plays as in step A: Hellions 63% wins (59% there), Siege Tanks 20% (18%).

*Did the lesson help units that were not taught?* All fights of each unit, by the rule written below:

| | `army/solo-2` against `army/careful` | |
|---|---|---|
| Siege Tanks, 630 | wins 20 to 56%, +36.3 (30.2 to 42.4); trade +37.1 (31.6 to 42.5), the rule was +54 ahead in step A | helped |
| Hellions, 720 | wins 63 to 58%, -5.3 (-9.0 to -1.5); trade -2.4 (-6.5 to 1.7) | not helped |
| Marauders, 630 | wins -17.1 (-20.5 to -13.8); trade -16.5 (-19.0 to -14.0) | worse |

So stepping back carried over to Siege Tanks without a lesson. As `army/solo-2` is not used, that is a hint for the next lesson and not a gain we have. The way out, built by Inputs (77e8c97 on `forms`, not merged yet): a model is offered only the abilities it was taught, and its file names them.

### Before the next lesson: why the old play was lost

Written on 2026-12-27 before any of it was measured, on Orchestrator's questions. Nobody learns in it.

1. *Whose decisions changed?* `army/careful` and `army/solo-2` play the same starts, and in every decision both, `step-back` and `kiting` say what they would do (`research/who_decides.py`). 16 Marines against 34 Zerglings and against 8 Zealots, 12 Marines + 4 Marauders against 7 Zealots + 3 Stalkers, 8 Marauders against 8 Zealots, 20 Marines against 20; 32 starts each for each player. Where the two models differ: if `army/solo-2` mostly does what `step-back` says, it carried the rule over to the old units. If it mostly agrees with nobody, the old play only faded, and more held fights are the answer.
2. *Is `step-back` with 0.95 better than `army/careful` in v1?* All 1,728 starts. If it is, by trade and with a range above 0, it can teach Marines too, and there is no conflict to guard against. If it is worse, Marines keep the decisions of `army/careful`. Judged for each fight as well, as the answer may differ for enemies that have to touch us.

3. *What do `army/careful` and `army/steady` do without abilities they were not taught?* See above. After it, two choices are looked at again: the model that step B starts from (26 against 36% wins alone, nearly all of it Reapers), and which units need a lesson.

**Answer to 1: the new model took over half of the rule, and lost the other half** (19:20, 320 fights; the rows of the fights that `army/careful` plays, so both answer to the same situations). Share of the decisions in which they step away from the enemy:

| | Weapon ready: `careful`, `solo-2`, `step-back` | Reloading with an enemy in range: `careful`, `solo-2`, `step-back` | Won of 32: `careful`, `solo-2` |
|---|---|---|---|
| 16 Marines against 34 Zerglings | 40, 2, 0% | 59, 17, 51% | 30, 8 |
| 16 Marines against 8 Zealots | 24, 3, 0% | 56, 21, 42% | 32, 30 |
| 12 Marines + 4 Marauders against 7 Zealots + 3 Stalkers | 28, 3, 0% | 44, 17, 29% | 30, 22 |
| 8 Marauders against 8 Zealots | 49, 5, 0% | 54, 19, 39% | 24, 8 |
| 20 Marines against 20 | 0, 0, 0% | 25, 25, 0% | 23, 25 |

- *Weapon ready:* it now shoots, as the rule says. `army/careful` often steps away even then, and wins more with it.
- *Reloading:* it steps away far less than the old model and also less than the rule. That it was not taught by anybody. So here the old play faded, and the rule did not take its place.
- *Targets:* they changed too. With the weapon ready against Zerglings, `army/careful` shoots the weakest in 29% and another in 26% of the decisions, `army/solo-2` 61% and 34%; mostly because it shoots where the old one stepped. Against 20 Marines, where nothing was lost, both choose the same in 96%.
- Nobody in range: the same choice in 87 to 98%.

**Answer to 2: no, `step-back` is worse than `army/careful` with Marines, so it does not teach them** (19:55, 1,728 same starts): wins 83 against 90%, -7.1 (-9.2 to -4.9); trade -10.7 (-12.7 to -8.6).

- *Mostly* 12 Marines + 4 Marauders against 7 Adepts + 3 Stalkers: 15 against 78% wins. Of the other eleven fights it is beyond chance worse by trade in six, and better in one: 16 Marines against 34 Zerglings, 100 against 95% wins, trade +4.5 (0.5 to 8.7).
- So `army/careful` stays the teacher for Marines and for mixes with them. For units alone each is asked by itself: Marauders alone won 84% with the rule and 34% with the model.
- `army/careful` played v1 on older code (34ba23d) and the rule on 8ca466c.

All units stay in one policy, as the user wants. The plan of the next lesson, from `army/careful`, is written after all three, with its limits, before it starts. In its tests v1 comes first: if that is missed, the others are not played.

**Answer to 3: Reapers fall short much less than step A said, Ghosts just as much** (20:16; `measure-bare-careful`, `measure-bare-steady`, no ability offered, the starts of `army/solo-2`'s test, five maps). Wins; trade:

| | `careful`, untaught abilities offered | `careful` | `steady` | `step-back` | `solo-2`, untaught abilities offered |
|---|---|---|---|---|---|
| Reapers, 810 | 6%; -63 | **44%; -21** | 45%; -20 | 72%; +17 | 49%; -8 |
| Ghosts, 630 | 7%; -54 | **7%; -54** | - | 82%; +23 | 61%; +4 |

- *The grenade cost `army/careful` 37.7 points of wins* (34.1 to 41.2) with Reapers. Ghosts did not lose by Snipe and EMP (0.0, -2.5 to 2.4).
- *The starting model:* with Reapers `army/steady` is no better (wins +1.5, -2.1 to 5.2; trade +1.1, -1.4 to 3.7). That was nearly all of its lead with units alone, and `army/careful` is better with Marines and against sharpy. So `army/careful` stays the start.
- *Reapers need the rule only against some:* it is far ahead against Hellbats (69 against 0% wins), Zealots (90, 20), Zerglings (81, 30), Roaches (98, 63) and Marines (60, 18; kept out). Against Adepts, Hydralisks, Marauders and Stalkers the model is as good or better, and `army/solo-2` lost there: Marauders 73 to 0%, Hydralisks 71 to 27%, Stalkers 37 to 0%.
- *So `army/solo-2` gained less than its table says:* Reapers, taught, trade +60 and not +102, all Reapers +13.0 (8.5 to 17.4); Ghosts, taught, +80. The four fights not used lose 21.4 points of wins (-26.9 to -15.8) instead of gaining: a third limit missed. The fights kept out gain +8.9 by trade (3.2 to 14.6) and not +22.0, and that hides two opposite halves, as Dashboard found: Reapers against Marines and Stalkers -29 (-37 to -22), Ghosts against Hellbats and Zealots +47 (38 to 56).

**What probably went wrong: the old play had hardly any weight.** A decision of the rule counted 10, one that stays 1. That fits a rule that speaks seldom, as `stim` in `army/careful`. `step-back` speaks in every decision of its fights. Estimated from the length of the fights and the units alive, all that was held had about 5% of the weight in `army/solo-2`.

### Reapers and Ghosts again, with the old play held: `army/solo-3`

Written on 2026-12-27 at 20:18, before the start at 20:19. *One idea is tested: holding with enough weight.* Marauders alone, where the rule also leads, are taught in the lesson after this one if it passes: with a third unit a new failure would have two possible causes.

- *From* `army/careful`, on master's code with the fix: it is offered Stimpack and nothing else.
- *Taught by `step-back`,* 9 fights: Reapers against Hellbats, Zealots, Roaches, Zerglings; Ghosts against Hydralisks, Marines, Adepts, Roaches, Zerglings.
- *Held by `army/careful`'s own decisions,* 23 fights:
  - 9 of the 10 kinds of v1 that are not kept out: 10 and 20 Marines, the mix of 15, 34 Zerglings, 8 Zealots, both with Roaches + Zerglings, Marines + Marauders against Zealots + Stalkers and against Adepts + Stalkers. *Left out as a witness:* 16 Marines against 5 Zealots + 3 Stalkers.
  - 6 with Stimpack: 40 Zerglings, Zealots with Charge, Roaches + Zerglings, Hellions, Ghosts, Immortals.
  - 8 of units alone where the model is good: Reapers against Adepts, Hydralisks, Marauders; Marauders against Marauders, Zerglings; Hellions against Marauders, Stalkers, Hydralisks.
- *Weight 1 for the rule instead of 10.* With the 23 fights, what is held has about 68% of the weight.
- *4 lessons of 320 fights,* so 10 of each fight in a lesson (13 before), 4 games at a time, a quarter of the held decisions, which count four times. The rest as before. No PPO.
- *Stop:* below 85% as taught for either unit, and no tests are played. Below 3 GB free the lessons stop. One attempt.

*Tests in this order.* First v1 alone decides: if it misses, the others are stopped. Then the units, 90 starts for each fight on five maps. Reapers on new starts, seed 120000, with `army/careful` and the rule playing them too, as their fights were chosen after seeing those of 90000. All others on 90000, where nothing was chosen, with the results that exist without untaught abilities.

| Against `army/careful`, same starts | Fights | Limit |
|---|---|---|
| Full test v1 | 1,728 | loses at most 2 points of wins, and 2 of trade |
| Reapers, the four taught | 360 | gain at least half of the rule's lead by trade, range above 0 |
| Ghosts, the five taught | 450 | the same |
| Kept out, and the rule leads: Reapers against Marines, Ghosts against Hellbats and Zealots | 270 | range of the gain by trade above 0 |
| Reapers against Adepts, Hydralisks, Marauders, Stalkers | 360 | lose at most 5 points of wins |
| Hellions against Marines, Marauders, Stalkers, Hydralisks; Marauders against Marauders, Zealots, Zerglings | 630 | lose at most 5 points of wins |
| 20 Marines against 20 | 288 | loses at most 5 points |
| Needs Stimpack; punishes it | 864 each | lose at most 5 points each |
| Cyclones | 576 | lose at most 5 points |
| Only if all others are met: sharpy-v1, with `--advance`, played by Viewer | 216 | loses at most 5 points of wins, and 5 of trade |

- *Reported without a limit:* each unit by itself in the rows that hold several (added at 20:25, while the lessons ran); Siege Tanks and the other Hellion and Marauder fights; the witness; the parts of v1 on the two maps and in the two fights that no lesson has; 40 Zerglings with speed by itself.
- *If a limit is missed,* `army/careful` stays the best model. If v1 is missed again, holding is not the answer, and there is no third lesson of this kind: we think again first.
- *Time, a guess:* 20 minutes of lessons alone on the computer, 35 minutes for v1, then about 60 minutes in three containers, and about 60 for sharpy.
- *Not part of it,* kept for later: Viewer's two hints on fights against sharpy, one Stalker at a time once the Zealots are dead, and fewer steps back in the first seconds against Zerglings (`red-team.md`).

**Result: `army/solo-3` stops at its first limit, and no tests are played** (20:19 to 20:39, all four lessons, lowest free memory 3.3 GB). As taught on held-back fights, limit 85% for each unit:

| After lesson | Reapers | Ghosts | All decisions, held ones too |
|---|---|---|---|
| 1 | 67.7% | 62.7% | 78.8% |
| 2 | 70.3% | 83.5% | 83.4% |
| 3 | 76.4% | 84.3% | 82.5% |
| 4 | **81.1%** | 90.0% | 86.7% |

- It was still rising with each lesson, so with this weight four lessons were too few for Reapers. `army/solo-2` had 91.5% and 93.6% with a weight of 10.
- Whether the old play held is *not known*, as v1 was not played. `army/careful` stays the best model.

**A departure from the plan: `army/solo-3` plays v1 after all, only to find out.** Decided with Orchestrator after the stop limit was missed, and written down before the first fight.

- *It is not adopted,* whatever comes out, and no other test is played with it.
- *The question:* does more weight hold the old play? The limits are the same: at most 2 points of wins and 2 of trade lost against `army/careful`.
- *Within them:* the next lesson keeps the 23 held fights and their weight, and gets more teaching.
- *Missed:* holding is not the answer, and we think again before any lesson.
- *What a pass does not show:* `army/solo-3` was also taught less than `army/solo-2`. So it shows that this weight *and* this amount of teaching hold the old play, not that it holds once Reapers reach 85%. The next lesson has to pass v1 itself, with the same limits.
- Beside it, `army/careful` and `step-back` play the new Reaper starts (seed 120000), which the next lesson needs too.

**Answer: with this weight the old play held** (20:40 to 21:07, 1,728 same starts against `army/careful`). Wins 90 against 90%, -0.3 (-1.9 to 1.2); trade -0.7 (-2.0 to 0.5). Both within the limit of 2.

| Part of v1 | Fights | Wins | Trade |
|---|---|---|---|
| Held in the lessons, on their maps | 864 | -0.3 (-2.7 to 1.9) | -0.4 (-2.2 to 1.4) |
| The same fights on the two maps without lessons | 432 | -1.6 (-4.4 to 1.2) | -1.0 (-3.3 to 1.2) |
| The two kept-out fights | 288 | -0.3 (-4.2 to 3.5) | -2.0 (-5.1 to 0.9) |
| The witness, 16 Marines against 5 Zealots + 3 Stalkers | 144 | +3.5 (-1.4 to 8.3) | +0.9 (-3.9 to 5.9) |

- 16 Marines against 34 Zerglings: 93 against 95% wins; `army/solo-2` had 42%.
- So it also held where nothing was held. `army/solo-4` starts, as written below. `army/solo-3` is not adopted.

### What comes next, for both outcomes of v1

Written on 2026-12-27 while v1 ran and before any of its results were read.

**If v1 stays within its limits: `army/solo-4`, the same lesson with more rounds.** *One change against `army/solo-3`:* 8 lessons of 150 fights instead of 4 of 320.

- *Why rounds and not weight:* every lesson goes 10 times through all that was gathered so far. With 8 rounds the model sees its material about 45 times on average instead of 25, and corrects itself in situations of its own 7 times instead of 3. The weight stays, as it is what v1 has just been played for.
- *Memory:* 1,200 fights in all instead of 1,280, so about 520,000 decisions instead of 552,000, which left 3.3 GB. Below 3 GB it stops.
- *The same:* from `army/careful`, the 9 fights taught and the 23 held, weight 1, a quarter of the held decisions, 4 games at a time.
- *Stop:* below 85% as taught for either unit, and no tests are played, this time without exception.
- *Limits and tests:* the table of `army/solo-3`, all of it, v1 first. It has to pass v1 itself: `army/solo-3` was taught less.
- *If it misses 85% again,* the weight is the next thing to change, to 2 or 3, which leaves the held fights about 51 or 41%. If it misses v1, holding does not survive enough teaching, and it is the case below.
- *Time, a guess:* 25 to 30 minutes of lessons alone on the computer, then the tests as planned, about two hours with sharpy.

**Result: `army/solo-4` misses the stop limit too, and no tests are played** (21:14 to 21:33, all eight lessons, lowest free memory 3.3 GB). As taught, Reapers after each lesson: 71, 68, 67, 76, 75, 81, 81, **82.2%**; Ghosts at the end **90.2%**. More rounds brought Reapers 1 point more than `army/solo-3`, which is no clear difference. So the rounds are not what is missing, and by the line above the weight is next.

**`army/solo-5`: weight 3 for the rule.** Written on 2026-12-27 at 21:35, before the start. *One change against `army/solo-4`.*

- *Why 3 and not 2:* Reapers reached 82% with a weight of 1 and 91.5% with 10, in `army/solo-2`, though with partly other fights. By that 2 would land at about 85%, on the limit itself, and 3 at about 87%. A guess, as two points make no curve.
- *What it costs:* what is held has about 41% of the weight instead of 68%; in `army/solo-2` it was 5%. v1 held at 68% and was lost at 5%, so this may go either way. It has to pass v1 itself.
- *The same:* from `army/careful`, 8 lessons of 150 fights, the 9 fights taught and the 23 held, 4 games at a time, the code of 8f1861c. Below 3 GB free it stops.
- *Stop:* below 85% as taught for either unit, or for a unit that the last lesson's check does not contain: no tests, without exception.
- *Limits and tests:* the table of `army/solo-3`, all of it. v1 decides first. Reapers and Ghosts play beside it to save time, and are stopped and not judged if v1 is missed.
- *This is the last lesson of this kind.* If it misses 85% or v1, the weight has no value at which both hold, and we think again: for example if Reapers can be taught fewer fights at a time, or if the share as taught is the right measure at all, as it counts a step into the direction next to the rule's as wrong.

**Result: `army/solo-5` misses the stop limit as well, by half a point** (21:34 to 21:53, all eight lessons, lowest free memory 3.8 GB). Reapers after each lesson: 75, 69, 76, 81, 80, 84, 82, **84.5%**, limit 85%; Ghosts at the end 90.3%. v1 and all other tests are not played, `army/careful` stays the best model, and there is no further lesson of this kind.

### Is the share as taught the right measure?

Written on 2026-12-27 at 21:55, before any of these fights, on Orchestrator's proposal. Nobody learns, and *none of the four models is adopted by it*, whatever comes out.

- *Why:* the share decided over three lessons, and it was never checked against fights won. The shares of the lessons cannot be compared with each other either: each is measured on the last tenth of its own material, with other fights and only about 10% of all decisions.
- *Fights:* `army/solo-2`, `-3`, `-4` and `-5` play all Reaper fights (810, seed 120000) and all Ghost fights (630, seed 90000), the starts that `army/careful` and `step-back` have played. In every decision `step-back` says what it would do in the same row. `research/share_probe.py`.
- *Two shares* for each unit, over the fights it was taught in all three later lessons (Reapers 4, Ghosts 5): *the same action*, as in the lessons, and *as good as the same:* also a step at most 45 degrees beside the rule's, or a target with the same life left.
- *What decides,* for each unit and model: does it gain at least half of the rule's lead over `army/careful` by trade, range above 0, in the fights taught? That is the limit that the lessons are for.
  - *All that miss 85% as taught still meet it:* the share stops lessons that worked. Later lessons are then stopped by a short test of the gain itself, whose size and limit are written before the next lesson.
  - *None of them meets it:* the share is right, and 85% stays.
  - *Mixed:* the share stays, and the number is set between those that met it and those that did not, if they are in that order. If they are not, the short test replaces it.
- *Also reported:* the fights that were not taught, as they show what the lesson costs.
- *What it cannot show:* if any of them keeps the old play with Marines at that weight. Only v1 does.

**Answer: no, the share stopped lessons that had worked** (21:54 to 23:19, 1,440 fights for each model). Against `army/careful`, same starts, only the fights taught in the three later lessons:

| | Share in its lesson | Share in these fights: same; as good | Wins | Gain by trade | Part of the rule's lead (limit: half) |
|---|---|---|---|---|---|
| **Reapers, 360:** `careful` 28%, `step-back` 81% | | | | the rule +76.9 | |
| `solo-2`, weight 10 | 91.5% | 75; 78% | 75% | +66.2 (58.9 to 73.5) | 86% |
| `solo-3`, weight 1, 4 lessons | 81.1% | 69; 73% | 61% | +48.1 (41.7 to 54.5) | 63% |
| `solo-4`, weight 1, 8 lessons | 82.2% | 72; 76% | 71% | +60.2 (53.8 to 66.9) | 78% |
| `solo-5`, weight 3, 8 lessons | 84.5% | 75; 78% | 76% | +63.9 (57.6 to 70.1) | 83% |
| **Ghosts, 450:** `careful` 4%, `step-back` 80% | | | | the rule +78.4 | |
| `solo-2` | 93.6% | 68; 70% | 64% | +62.7 (56.1 to 69.2) | 80% |
| `solo-3` | 90.0% | 75; 78% | 74% | +70.7 (62.9 to 78.5) | 90% |
| `solo-4` | 90.2% | 78; 81% | 80% | +76.7 (69.5 to 83.7) | 98% |
| `solo-5` | 90.3% | 76; 78% | 72% | +66.8 (59.7 to 73.7) | 85% |

- *All three that missed 85% with Reapers gain more than half of the rule's lead.* So, as written before, the share no longer stops lessons; a test of the gain does.
- *Within a unit* the share puts the models roughly in the order of their gain, but 75% is worth as much as was hoped of 85%. The softer share says the same as the strict one.
- *Fights that were not taught:* with Reapers `solo-3`, `-4` and `-5` win 9 to 11 points more than `army/careful`, and `solo-2` 25 less: Marauders 68 to 0%, Stalkers 42 to 0%, Hydralisks 60 to 27%. The held fights made that difference, also against Stalkers, which no lesson had. With Ghosts all four gain.
- *None of the four is adopted,* as written. That they keep the Marines' play is known only of `solo-3`.

### Proposed next: `army/solo-6`, the lesson of `army/solo-4` once more, judged by fights

Written on 2026-12-27 at 23:22, after the results above. It starts only when Orchestrator has read it.

- *Why a new model and not `army/solo-4`:* it was promised that none of the four is adopted, and the way to judge was changed after seeing them. A fresh lesson with other fights costs about 20 minutes and is judged by limits that were there before it.
- *The lesson:* all of `army/solo-4` (weight 1, 8 lessons of 150 fights, 9 fights taught, 23 held, from `army/careful`), with `--seed 1` instead of 0. Weight 1 and not 3: the gain is about the same (Reapers 78 and 83% of the lead, Ghosts 98 and 85%), and it is the weight at which v1 held.
- *No stop by the share.* It is reported. Below 3 GB free the lessons stop.
- *The tests that decide first,* side by side: v1, and the 9 taught fights, 90 starts each, about 30 minutes. If either misses its limit, all else is stopped.
- *New starts, seed 130000,* for all Reaper and all Ghost fights, played by the new model, `army/careful` and `step-back`, as the lesson was chosen by its results on the old ones.
- *Limits:* the table of `army/solo-3`, unchanged, with sharpy-v1 at the end.
- *If it passes everything,* it is our best model, and Marauders alone come next. *If v1 is missed,* the longer teaching is what costs the old play, as `solo-3` had held it with four lessons, and no further lesson of this kind follows.
- *Time, a guess:* 20 minutes of lessons, 30 for the deciding tests, about 60 for the others in three containers, 60 for sharpy.
- *The two deciding limits in numbers* (written while the lessons ran, before the first test fight; the table is unchanged):
  - v1, 1,728 same starts as `army/careful`: at most 2 points of wins and 2 of trade lost.
  - The taught fights, seed 130000: the gain in trade over `army/careful` is at least half of the gain of `step-back` over it, 95% range above 0. For Reapers (4 fights, 360 starts) and Ghosts (5 fights, 450 starts) each. If one unit misses, all else stops.
  - `army/careful` and `step-back` have to play the taught fights on the new starts too, so that half can be calculated. The new model plays first, and nothing is judged until all three have played.

**Result: `army/solo-6` meets every limit of the table; sharpy-v1 is left** (lessons 2026-12-27, 23:24 to 23:42, lowest free memory 4.3 GB; tests until 01:39). As taught, reported only: Reapers 82.4%, Ghosts 90.9%. Against `army/careful`, same starts, 95% ranges:

| | Fights | Wins, new and old | Wins | Trade | Limit |
|---|---|---|---|---|---|
| Full test v1 | 1,728 | 89, 90% | -0.7 (-2.1 to 0.7) | -0.5 (-1.7 to 0.7) | -2 and -2: met |
| Reapers, taught | 360 | 67, 28% | +39.7 (33.9 to 45.8) | +54.7 (48.6 to 60.8), 73% of the rule's lead | half of it: met |
| Ghosts, taught | 450 | 77, 5% | +72.4 (65.8 to 78.9) | +75.7 (68.5 to 82.6), 96% of the rule's lead | half of it: met |
| Kept out, and the rule leads | 270 | 65, 15% | +50.4 (43.3 to 57.4) | +48.0 (41.7 to 54.5), the rule +59.2 | above 0: met |
| Reapers against Adepts, Hydralisks, Marauders, Stalkers | 360 | 64, 62% | +2.8 (-3.6 to 9.2) | +1.1 (-2.6 to 4.7) | -5: met |
| Hellions and Marauders | 630 | 78, 80% | -1.6 (-4.8 to 1.6) | -0.2 (-2.7 to 2.4) | -5: met |
| 20 Marines against 20 | 288 | 79, 82% | -2.4 (-7.3 to 2.4) | -1.3 (-4.3 to 1.7) | -5: met |
| Needs Stimpack | 864 | 59, 64% | **-4.2 (-7.4 to -0.9)** | not recorded | -5: met, narrowly |
| Punishes Stimpack | 864 | 69, 70% | -0.2 (-3.7 to 3.1) | not recorded | -5: met |
| Cyclones, never taught | 576 | 69, 56% | +13.2 (8.3 to 18.1) | not recorded | -5: met |

- *What it cost:* the fights that need Stimpack lose in all three (-3.8 to -4.5 each), and that loss is real though within the limit. The two v1 fights kept out of the lessons lose 3.1 points (-7.3 to 0.7) and 3.2 of trade (-6.5 to -0.1). Such losses can add up: the limit for the sum over several lessons is in section 18, 3 points of v1 in all.
- *Without a limit:* Hellions against Roaches 62 to 41%, -21.1 (-33.3 to -10.0), the largest loss; no lesson has that fight. All fights of Siege Tanks together 20 to 26%, +5.9 (2.5 to 9.4), of Marauders 36 to 38%, of Hellions 63 to 60%, -2.8 (-5.8 to 0.3).
- *Reapers and Ghosts against all enemies:* Reapers 42 to 64% (810 starts), Ghosts 7 to 76% (630).

**sharpy-v1 is met too, so `army/solo-6` is our best model** (played by Viewer on 2026-12-28, 216 fights each, hidden map, `--advance`; independent samples, as fights against a second player do not repeat). Wins 56.5% (50 to 63) against 54.2% (48 to 61) of `army/careful`, +2.3 (-7.1 to 11.7); trade +9.6 against +8.5, +1.2 (-4.9 to 7.3). Limit -5 and -5. No difference is shown, so it is not better there either. On the two maps that no lesson has, it won 37 of 72 and `army/careful` 44; that can be chance and is watched in the next model. Still weak for both: 16 Marines against 40 fast Zerglings (3 of 36) and against 5 Zealots + 3 Stalkers (14 of 36).

### Next: `army/solo-7`, Marauders alone

Written on 2026-12-28, while sharpy-v1 of `army/solo-6` was played. It starts only if `army/solo-6` meets that limit too, and when Orchestrator has read this. If not, that is looked at first.

*Why Marauders:* on the starts of step A (90 each, seed 60000) `step-back` is ahead of `army/careful` in all seven fights, and `army/solo-6` is about where `army/careful` is (seed 90000: 3 to 76% wins).

| Marauders against | Wins, `army/careful` and `step-back` | Trade | |
|---|---|---|---|
| 8 Adepts (6 Marauders) | 9, 73% | -1, +56 | taught |
| 9 Hellbats | 33, 92% | -14, +31 | taught |
| 21 Marines | 1, 76% | -44, +41 | taught |
| 8 Marauders | 60, 77% | +8, +21 | taught, held before |
| 31 Zerglings | 51, 89% | -4, +19 | taught, held before |
| 13 Roaches | 2, 87% | -22, +71 | kept out, should gain |
| 8 Zealots | 82, 97% | +26, +25 | kept out, should hold |

**The lesson:** as `army/solo-6` (weight 1, 8 lessons, a quarter of the held decisions, seed 0), from `army/solo-6`. 36 fights, 160 fights in a lesson instead of 150, so that each fight comes about as often.

- *Taught by `step-back`:* the five above.
- *Held as `army/solo-6` plays them,* 12: the nine that it was taught with Reapers and Ghosts, and Reapers against Adepts, Hydralisks and Marauders. `army/careful` is no model for these: it wins 28 and 5% of the taught ones.
- *Held as `army/careful` plays them,* 19: the 15 fights with Marines and the three with Hellions that were held before, and new, 19 Hellions against 10 Roaches. New option `--hold-like` of `train.py`.
- *Why `army/careful` there and not `army/solo-6`:* all limits for these fights are counted against `army/careful`. `army/solo-6` lost 4 points in each of the three that need Stimpack, although all three were held, and 21 with Hellions against Roaches. Whoever holds `army/solo-6` keeps these losses and adds the next ones. Where the two are level it costs nothing.
- *What it may cost:* `army/solo-6` was better than `army/careful` against Cyclones (+13), which no lesson has. Some of that may go again.
- *Two changes at once,* Marauders and who is held. If the old play is lost, it is not known at once which of the two did it. That is accepted, as holding `army/careful` can hardly make it less like `army/careful`.
- *No stop by the share as taught.* Below 3 GB free the lessons stop. One attempt.

**A fixed limit for every later lesson, asked for by Orchestrator:** the old play is always counted against `army/careful`, whichever model the lesson starts from, so that small losses can not add up unseen. The rows marked with * are this limit. Units taught later are counted against the model that learned them.

| Limits | Against | Fights | Limit |
|---|---|---|---|
| *First, side by side:* full test v1 * | `army/careful` | 1,728 | loses at most 2 points of wins, and 2 of trade |
| and Marauders, the five taught, seed 130000 | `army/solo-6` | 450 | gain at least half of the lead of `step-back` by trade, range above 0 |
| Marauders against Roaches, kept out, seed 130000 | `army/solo-6` | 90 | range of the gain by trade above 0 |
| Marauders against Zealots, kept out, seed 130000 | `army/solo-6` | 90 | loses at most 10 points of wins (few starts, the range is about 10 to each side) |
| Reapers, all nine, seed 130000 | `army/solo-6` | 810 | lose at most 5 points of wins |
| Ghosts, all seven, seed 130000 | `army/solo-6` | 630 | lose at most 5 points of wins |
| Hellions against Marines, Marauders, Stalkers, Hydralisks * | `army/careful` | 360 | lose at most 5 points of wins |
| Hellions against Roaches, seeds 90000 and 130000 * | `army/careful` | 180 | lose at most 10 points of wins |
| 20 Marines against 20 * | `army/careful` | 288 | loses at most 5 points |
| Needs Stimpack; punishes it * | `army/careful` | 864 each | lose at most 5 points each |
| Cyclones * | `army/careful` | 576 | lose at most 5 points |
| Only if all others are met: sharpy-v1, with `--advance`, played by Viewer * | `army/careful` | 216 | loses at most 5 points of wins, and 5 of trade |

- If one of the first two misses, all else stops. *Reported without a limit:* every fight by itself, Siege Tanks, the other Hellion fights, the two v1 fights kept out of the lessons, and `army/solo-7` against `army/solo-6` in the rows with *.
- *If it passes everything,* it is our best model. Siege mode comes next, once its rule sees when not to siege. *If v1 or a row with * is missed,* `army/solo-6` stays.
- *Time, a guess:* 20 minutes of lessons, 45 for the deciding tests, about an hour for the others in three containers, 20 for sharpy.

**Result: `army/solo-7` misses a limit and is not adopted; `army/solo-6` stays our best model** (lessons 2026-12-28, 02:07 to 02:28, lowest free memory 3.7 GB; as taught, reported only: 84.7%).

| | Fights | Wins, new and old | Wins | Trade | Limit |
|---|---|---|---|---|---|
| Full test v1, against `careful` | 1,728 | 88, 90% | -1.7 (-3.4 to -0.1) | -1.6 (-2.9 to -0.4) | -2 and -2: met |
| Marauders, taught, against `solo-6` | 450 | 69, 36% | +32.4 (26.2 to 38.7) | +30.8 (25.9 to 35.8), 80% of the rule's lead | half of it: met |
| **20 Marines against 20, against `careful`** | 288 | 73, 82% | **-9.0 (-13.9 to -4.5)** | -5.3 (-8.4 to -2.4) | -5: **missed** |
| Marauders against Roaches, kept out | 90 | 9, 6% | +3.3 (-2.2 to 8.9) | +13.4 (8.5 to 18.8), the rule +85.2 | above 0: met, but far from the rule |
| Marauders against Zealots, kept out | 90 | 89, 88% | +1.1 (-5.6 to 7.8) | -1.9 (-8.5 to 4.6) | -10: met |
| Cyclones, against `careful` | 576 | 74, 56% | +17.5 (12.3 to 22.7) | not recorded | -5: met |

Stopped after the miss: Reapers and Ghosts (418 of 1,440 fights, not judged), Hellions, sharpy-v1. The Stimpack fights are played to the end, as they show if holding `careful` works there.

### Why does the old play slip, though it is held?

Written on 2026-12-28 at 03:05, before the check was run. No training. `army/solo-6` lost 0.7 points in v1, `army/solo-7` 1.7 (-3.4 to -0.1). Until this is understood, no further lesson of this kind is proposed, even if `army/solo-7` passes; Orchestrator agrees and gave the three candidates.

*The check:* `army/careful` plays v1 (12 fights, six maps, a third of the places, both sides), and in each of its decisions `army/solo-3`, `-4`, `-6` and `-7` say what they would do and how sure they are (`research/leak.py`). Counted: how often their first choice is another one than that of `army/careful`, by how sure that was, by the part of the play, for each fight and map.

| What is found | What it speaks for | What would be tried |
|---|---|---|
| **A.** At least two thirds of the other choices of `solo-7` are where `careful` gave its own choice less than 60%, and there they are at least twice as frequent as elsewhere | a lesson holds only the first choice, and forgets how close the second was | hold all chances of `careful`, not only its first choice |
| **B.** The share of other choices rises with the steps of learning (`solo-3` about 12,000, `-4` and `-6` 20,000, `-7` 38,000 with those of `-6`), by at least a third from `-3` to `-7`, and in the two fights and on the two maps without lessons as much as in the held ones | wear: every step moves everything a little | a smaller learning rate, or fewer passes |
| **C.** In the fights that both lessons held, `solo-7` differs more than `solo-6`, and in those without lessons it does not | dilution: too few held decisions for each fight | more held decisions for the Marines |

- More than one can hold; then the change is tried first whose sign is the clearest. *If none does,* the slip is not in how often the choice differs, but in a few choices that matter, and the fights that lost are looked at (20 Marines against 20, -7.6).
- *What it can not show:* that the change helps. The models differ in more than one thing, and `solo-7` was held like `careful`, the others like the model they came from, which was `careful` for `-3`, `-4` and `-6` too. So the change is tried afterwards on recorded decisions, before a whole lesson is spent on it, and that is a plan of its own.

**Result: none of the three holds** (576 fights, 639,868 decisions of `army/careful`, 2026-12-28, 03:45).

| Another first choice than `careful` | `solo-3` | `solo-4` | `solo-6` | `solo-7` |
|---|---|---|---|---|
| Steps of learning, about | 12,000 | 20,000 | 20,000 | 38,000 |
| All decisions | 8.4% | 8.6% | 8.7% | 10.8% |
| Held fights on the maps of the lessons | 7.9% | 8.0% | 8.0% | 9.7% |
| Kept-out fights | 9.8% | 10.3% | 10.5% | 15.3% |
| 20 Marines against 20 | 6.1% | 6.3% | 6.4% | 7.2% |
| Part of them where `careful` was below 60% | 37% | 36% | 36% | 31% |

- *A, no:* 31% of the other choices of `solo-7` are where `careful` was unsure, not two thirds. They are much more frequent there (53 against 8% of the decisions), but such moments are only 6% of all.
- *B, no:* from `solo-3` to `solo-7` it rises by 29%, just below a third, and not with the steps: from 12,000 to 20,000 hardly at all.
- *C, no:* `solo-7` differs more than `solo-6` in the held fights (+1.7 points, 1.5 to 2.0), but still more where nothing was held (+2.4, 2.1 to 2.7).
- *Seen besides, not asked for beforehand:* most of the difference is there after the very first lessons, in `solo-3`, which lost nothing (-0.3). So how often it differs says little about what it costs. What `solo-7` adds is largest in mixes with Marauders (10 + 5 against the same 8.4 to 12.6%, Banelings 13.0 to 20.1%), so teaching Marauders alone seems to reach them there. But the loss is largest with 20 Marines, where it adds least.

**The next question, as written for this case: which choices lose 20 Marines against 20?** Written before its first fight. `solo-7` plays, but in one part of the play it gets the choices of `careful`: while nobody is in range (approach), when it can shoot (aim), while its weapon reloads (between). `careful` and `solo-7` also play alone. 576 same starts each on the four maps of the lessons, new seed 140000, `research/hybrid.py`.

- *First, is the loss there again?* `solo-7` has to win at least 4 points less than `careful`, range below 0. If not, much of the -9.0 was chance, and that is said.
- *A part is where it is lost* if giving it back wins at least half of the loss back, range of that gain above 0. Then the next lesson holds this part with more weight.
- *If no part does it alone,* it lies in how they play together, and holding decision by decision is not enough. Then a model that keeps the network of `careful` for Marines and learns only what is new is worth a plan.

**Result: the loss is not there again, so no part can be named** (576 same starts each, seed 140000, 2,880 fights, until 04:36).

| 20 Marines against 20 | Wins | Trade | Wins, against `solo-7` alone |
|---|---|---|---|
| `careful` | 79.0% | +23.4 | |
| `solo-7` | 78.1% | +22.6 | |
| `solo-7`, approach by `careful` | 73.6% | +20.4 | -4.5 (-8.0 to -1.0) |
| `solo-7`, aim by `careful` | 75.3% | +21.9 | -2.8 (-6.9 to 1.2) |
| `solo-7`, between shots by `careful` | 79.2% | +23.8 | +1.0 (-2.6 to 4.7) |

- *`solo-7` against `careful`: -0.9 (-4.3 to 2.4),* where at least -4 was asked for. As written: much of the -9.0 was chance or belonged to those starts. All three measurements of this fight together, 1,008 starts: about -4.2 (288 with -9.0, 144 in v1 with -7.6, 576 with -0.9).
- *What that says about our limits:* on 288 starts the range is about 5 to each side. A model that truly loses 2 to 4 points misses a limit of 5 now and then, and with a dozen rows one miss by chance is not rare. The same holds the other way round: a model can pass by luck.
- *What it does not change:* `army/solo-7` missed a limit that was written before, and is not adopted. This test was made to find a cause, and because of the miss; it can not take the miss back.
- *Why the old play slips* is answered only in part: v1 as a whole lost 1.7 points (-3.4 to -0.1), which is small, and no single place was found for it.

### A second try for `army/solo-7`, after its miss

Written on 2026-12-28 at 04:37, before its first fight. Decided by Orchestrator on my proposal.

**This is a second try after a miss.** `army/solo-7` lost 9.0 points with 20 Marines against 20, limit 5, and was not adopted. It is tried again because that loss was not there on 576 other starts (-0.9), and because it gains much with Marauders. A second try makes passing by luck easier. So more is asked than the first time, and it is the last one: **if any row misses, `army/solo-7` is out for good,** and Marauders are taught in a later lesson.

- *Each row counted against `army/careful` is played on new starts,* by both models, with the same code (72249ea). Its limit has to be met on the new starts alone **and** on all starts ever played of that row together, the -9.0 included.
- *The 576 starts of seed 140000 are known,* so they count as old ones.
- *Rows against `army/solo-6`* were met or stopped before they were judged. The Marauder rows stand as they are. Reapers and Ghosts are played in full; 418 of their 1,440 fights were seen before they were stopped, and nothing was decided by them.

| Row | New starts for each model | Seed | Limit, on the new and on all together |
|---|---|---|---|
| Full test v1 | 1,728 | 150000 | loses at most 2 points of wins, and 2 of trade |
| 20 Marines against 20 | 864 | 153000 | loses at most 5 points |
| Needs Stimpack; punishes it | 864 each | 160000 | lose at most 5 points each |
| Cyclones | 576 | 160000 | lose at most 5 points |
| Hellions against Marines, Marauders, Stalkers, Hydralisks | 360 | 170000 | lose at most 5 points of wins (never played before) |
| Hellions against Roaches | 180 | 170000, 180000 | lose at most 10 points of wins (never played before) |
| Reapers, all nine, against `army/solo-6` | 810, `army/solo-7` only | 130000 | lose at most 5 points of wins |
| Ghosts, all seven, against `army/solo-6` | 630, `army/solo-7` only | 130000 | lose at most 5 points of wins |
| Only if all are met: sharpy-v1, `--advance`, by Viewer | 216 | | loses at most 5 points of wins, and 5 of trade, against `army/careful` |

- v1, 20 Marines against 20, and Reapers and Ghosts are played first. As soon as a whole row misses, all else stops.
- *Reported without a limit:* the old and the new starts of each row by themselves.

**Two mistakes of mine while it was played.** Neither changes a rule or a limit.

- *The first round of v1 was the old one again.* `--set v1 --seed 150000` ignored the seed without a word and played seed 0: all 1,728 fights were the same as before, for both models. They count for nothing (`runs/army/solo7-again/repeated-old-v1-*`). v1 is played again with its fights, kinds and maps named one by one, and its seeds were looked at. `army_test.py` now refuses `--set` or `--progress` together with `--seed` or `--repeat`.
- *The first round of the Stimpack fights ended after one map of four.* Its replay of 576 fights (about 210,000 game frames) was too large: the game closes when it saves one above 4 MiB. The 576 results of each model on Ley Lines are complete and count, but have no replays. The other three maps are played in halves. `army_test.py` now goes on in a second replay before one gets that long.

**Result: every limit is met, the last one narrowly. `army/solo-7` is adopted and is our best model by the rules above** (last fight of ours 2026-12-28 at 06:17, sharpy-v1 read at 06:46).

| Row | Wins, new starts | Wins, all starts | Limit |
|---|---|---|---|
| Full test v1 | -1.3 (-3.0 to 0.3) | -1.5 (-2.7 to -0.4) | -2 |
| the same, trade | -1.5 (-2.7 to -0.2) | -1.5 (-2.4 to -0.7) | -2 |
| 20 Marines against 20 | -3.5 (-6.9 to -0.2) | -3.5 (-5.9 to -1.2) | -5 |
| Needs Stimpack | -0.2 (-2.8 to 2.4) | -1.3 (-3.1 to 0.5) | -5 |
| Punishes it | -0.8 (-4.2 to 2.7) | -0.3 (-3.1 to 2.3) | -5 |
| Cyclones | +18.1 (13.0 to 23.1) | +17.8 (13.9 to 21.8) | -5 |
| Hellions against the four | -1.9 (-5.6 to 1.7) | the same | -5 |
| Hellions against Roaches | -1.7 (-10.0 to 6.7) | the same | -10 |
| Reapers, against `army/solo-6` | -0.2 (-3.5 to 2.8) | | -5 |
| Ghosts, against `army/solo-6` | +0.6 (-2.7 to 4.1) | | -5 |

- *The price is real.* Over all starts v1 loses 1.5 points and 20 Marines against 20 lose 3.5, both with the whole range below 0. That is what `army/solo-7` pays for its Marauders. It is within the limits, not nothing.
- *How sure:* the limits are met by the measured value, as written. The range of v1 and of 20 Marines against 20 still reaches past the limit.
- *Largest losses in the new v1,* 144 starts each, so only a hint: Marines + Marauders against Adepts + Stalkers -6.2, against the same army -4.9, Marines against Zealots + Stalkers -4.9.
- *Checked:* both models played the same 1,728 new starts of v1, none with a problem.

*sharpy-v1, played by Viewer,* 216 fights, the same for all three, none with a problem:

| | `army/careful` | `army/solo-6` | `army/solo-7` |
|---|---|---|---|
| Won | 117, 54.2% | 122, 56.5% | 108, 50.0% |
| Trade | +8.5 | +9.6 | +7.2 |

- *Met by two fights:* 107 wins were needed. Against `army/careful` wins -4.2 (-13.6 to 5.2) and trade -1.3 (-7.5 to 5.0), limit 5 each.
- *What that is worth:* 216 fights are too few for a limit of 5. A model that is truly 5 points worse meets it about every second time. The limit was fixed before, so it counts, but it does not show that nothing was lost.
- *`army/solo-7` has the lowest result of the three.* Against `army/solo-6` wins -6.5 (-15.9 to 2.9): not shown, not ruled out.
- *So `army/solo-7` is not better in everything.* It is better with Marauders (69 instead of 36%) and Cyclones as enemies, and a little worse with Marines.
- *A second round on new starts* (seed 200000, 216 fights, played by Viewer until 07:34, after the adoption): both 120 wins. Over both rounds `army/solo-7` has 228 and `army/solo-6` 242 of 432, -3.2 (-9.9 to 3.4), trade -0.2 (-4.6 to 4.1). No loss is shown.
- *For the next lesson, proposed by Viewer:* limits against our best model too, not only against `army/careful`. Otherwise a gain made since then can be lost again without a limit noticing.

**If v1 is missed: no lesson.** Even with 68% of the weight and too little teaching, the old play is then not held, and the cause lies elsewhere. Without training, in this order:

1. *Where it is lost:* the parts of v1 whose fights were held against those that were not (the witness, the two kept-out fights, the two maps without lessons). Lost only where nothing was held: the held fights do not carry over. Lost everywhere: learning itself harms the old play, as 25 passes with a rate of 1e-3 may do.
2. *`research/who_decides.py`* with `army/solo-3`, on the five fights of before: does stepping back fade again?
3. Only then a plan, for example a smaller learning rate, or fewer passes for the same fights.

**While that is thought over, and in every gap:** the measurements of step C that need no training, first Marines + Siege Tanks with the rule for siege mode against the same units without it, as section 20 plans.

**Does a lesson for two units help the others?** Written on 2026-12-27, before Reapers and Siege Tanks were measured and before any lesson. If the gap is one and the same (point 11 of step A), teaching two units may teach all.

- After the lessons of the first pair, the new model plays *all* usable fights of the five units, and `army/careful` the same starts: 38 fights, 90 starts, about 6,800 fights in all, roughly an hour in two containers. The half for `army/careful` is needed anyway, to know which units it falls short with.
- *A unit that was not taught is helped* if over its fights together it gains at least half of what the rule was ahead of `army/careful`, 95% range above 0. It then gets no lessons of its own. It still has to meet the limit for units learned before.
- *Helped in part:* a gain with its range above 0, but less than half. It keeps its turn.
- *Not helped:* anything else. If no untaught unit is helped, the lesson is about units and not about ranges, and step B goes on pair by pair as written.
- The fights that were level or better before are counted too, all together: they may lose at most 5 points. A lesson to step back may make the model step back from everyone, which is wrong against enemies that reach as far.

*Limits, against the model it came from,* same starts:

| | Fights | Limit |
|---|---|---|
| Each new unit, the fights taught, together | 576 | gains at least half of what its rule was ahead in step A, range above 0 |
| Each new unit, the two kept out, together | 576 | range of the gain above 0 |
| The full test, set v1 | 1,728 | loses at most 2 points |
| The Stimpack fights that need it, together | 864 | loses at most 5 points |
| The fights that punish Stimpack, together | 864 | loses at most 5 points |
| Every unit learned before, its two kept-out fights | 288 each unit | loses at most 5 points together |

Small losses could add up over many steps. So each model is also compared with *the one that step B started from*: the full test may lose at most 3 points in all. If it loses more, the order stops and we think again.

### Step C: abilities, one at a time, about 90 minutes each

Each needs Inputs' work first and a rule by hand that shows a gain of at least 10 points without training, as with Stimpack. Without such a rule there is no lesson. *By what I expect to gain, a guess:* the Reaper's grenade first, as its inputs exist already; then the Siege Tank's siege mode and Lock On, the Widow Mine's burrow, Snipe and EMP, repair, and the Thor's mode last, which only matters against air. As with Stimpack, a fight where using it is wrong is looked for *before* the lessons, as its lack was the mistake in section 15.

**Repair, healing and Medivacs are learned too,** by the user's decision of 2026-12-27, which replaces decision 2 of 2025-12-25 (automatic). For these the rule by hand must win at least 10 points more than *the automatic version* (auto-cast repair or healing), not more than nothing. If it does not, the automatic version stays, and we say so. One at a time, in this order:

| Skill | The rule to try | A fight where it may be wrong, looked for before the lessons |
|---|---|---|
| Healing (Medivac) | the most hurt ally in reach that is shot at and can still be saved, otherwise the most hurt; stay behind the front | many enemies on one unit: it dies anyway, and the energy is gone |
| Repair (SCV) | the most hurt machine in reach whose life is worth more than the SCV's, from the side away from the enemy | enemies with splash, or Zerglings: SCVs die, or should fight themselves |
| Boost (Medivac) | to reach a hurt unit that is out of reach, or to leave when shot at | used at the start, it is missing when it counts |
| Pick up and drop | lift a unit that is nearly dead and shot at, carry it out of the enemies' reach, drop it when its weapon is ready | enemies that shoot at air, as Stalkers or Marines: the Medivac dies with its load; and units that lose more shots than they save |

- Each is measured in the mix that needs it, as Medivacs have no weapon and are never alone: Marines + Marauders + Medivacs for the first, third and fourth, SCVs + Siege Tanks for repair.
- *A unit inside a Medivac* decides nothing, and must count neither as lost nor as saved until it is out. Whether the fights and the reward do that is checked before any lesson.
- Picking up is the hardest: it only pays after several decisions in a row. If the rule gains and the lessons do not pass it on, that is where PPO would come back.

### Step D: mixed compositions, first measure, then lessons, about 2 hours for each pair of mixes

*Changed on 2026-12-27, before any lot was drawn or fight played,* after the armies of 535 tournament games of 2017 to 2019 (`research/pro-fights.md`). The order follows how often a mix is played. The kinds of units are fairly safe there, the numbers are not, so sizes are found as in step A.

| | Ours | May be taught, enemy | Kept out, enemy | Why here |
|---|---|---|---|---|
| 1 | Marines, Siege Tanks, Medivacs | Marines + Siege Tanks, Roaches + Ravagers | Zerglings + Banelings | in 52, 69 and 93% of the games against Zerg, Protoss and Terran |
| 2 | Marines, Marauders, Medivacs | Stalkers + Zealots + a Colossus, Zerglings + Queens | Stalkers + Zealots + an Immortal | 76% against Protoss |
| 3 | Marines, Marauders, Widow Mines | Stalkers alone | Stalkers + Zealots | 47% against Protoss. Needs their burrow |
| 4 | Marines, Marauders, Siege Tanks | Stalkers + a Colossus | Zerglings + Banelings | 47% against Protoss, 22% against Zerg |
| 5 | Marines, Marauders, Ghosts | Stalkers + Zealots + Immortals | Stalkers + High Templars | 35% against Protoss, late |
| 6 | Hellions, Cyclones | Roaches + Ravagers | Zerglings + Queens | 26% against Zerg. Needs Lock On |
| 7 | SCVs with Siege Tanks and Marines | Marines | Zerglings + Banelings | the policy chooses whom to repair. No numbers from replays |
| 8 | Marines, landed Vikings | Marines | Stalkers | after an air fight. Whether landed ones are common is not known |
| 9 | Hellbats, Thors | Zealots | Zerglings + Hydralisks | 7% against Zerg, 0% otherwise: last, or not at all |

- *The lots,* seed 20261229: for each mix, one enemy army stays out of all lessons, as in the table. And one whole mix of places 4 to 8 does: **Marines, Marauders, Siege Tanks**. The first three are too important to leave out.
- *Upgrades:* as players have them from minute 8: Stimpack and Combat Shield for Marines and Marauders, Concussive Shells against Protoss, level 1 weapons and armor on both sides, speed of Zerglings and Banelings, Charge.
- *Enemies are mixed too.* Queens stand with the Zerglings in most early fights against Zerg, and the goal 1 test has none.
- *Without Medivacs in the code* the first two are measured without them, and again with them.
- Liberators fly and are for later. So are Tanks and Thors carried by Medivacs, which replays cannot show.

*Added for goal 2, the micro arena,* as a cheap addition after the ones above, which decide the order (goal 1): Hellions + SCVs, Hellions + Reapers, and Marines + 2 Marauders + Hellions, each against the same army, and the last one also against Zealots + Stalkers; and Marauders against Queens + Zerglings. They are played on real maps and with other sizes than the arena's 15 setups (`docs/facts.md`), so that the arena stays a fair test. Marines + Marauders against Banelings + Zerglings stays out of all lessons.

All fights are sized as in step A. As each unit decides for itself, a mix may work without lessons; that is measured first. What is new in a mix is who stands in front, and no rule of ours knows that. If the model loses there, a rule for it comes first.

### Later: fighting against ourselves

Two steps that the user approved for the plan on 2026-12-27 (passed on by Inputs; details in `self-play.md`). Nothing to do before their turn.

1. *After the Siege Tank's forms:* a frozen model commands the enemy, in tests only, as one more name after "against". Inputs makes the inputs work from the enemy's side, the name in `army_test.py` is ours. It shows how our models do against an opponent who steps back and aims.
2. *After the single units and the first mixes:* frozen older models as opponents in about a quarter of the fights of a training, scripts in the rest. The quarter is a first guess. Judged by the fixed tests, not by wins against ourselves. In lessons only the teacher's opponent changes; in PPO it is a training of its own, with the reward of section 19, and that needs the user's yes. The plan of either goes to the user first, with its stop rule and time, whatever its length.

### Order and time

| Step | About | Needs |
|---|---|---|
| A: new rules, tests of the code, measurement | 95 min | `army/careful` reported |
| B: lessons for two units, as often as needed, at most four times | 90 min each | A |
| D: measure the mixes of units that work today | 60 min | B |
| C: one ability at a time | 90 min each | Inputs, and a rule that gains |
| C and D: healing, repair, boost, pick up and drop, each with its mix | 60 min for the rule, 90 for the lessons, each | Inputs, and a rule that beats the automatic version |
| D again, with sieged Tanks | 60 min each | C |

Each step that takes less than two hours may start by itself, one at a time, told to Orchestrator before. The first decision is after step A: if the model already plays most units as well as our rules do, step B is short, and abilities and mixes come sooner.

## 19. Fight for the best trade

Written on 2026-12-27, before step A and before any result of `army/careful`. Asked for by the user: lose as little value as possible while destroying as much as possible; enemy workers count more than their price, as they also mine. `army/careful` is still judged by its limits as written. **Points 2, 3 and 6 are agreed, nothing of them is built yet.** No PPO training starts without the user's yes.

### 1. The measure

*Trade* = value destroyed minus value lost, in minerals and gas, the mean over all starts. To compare fights of different sizes, *for each 100 of our own army*. Reported beside it: destroyed, lost, wins, and fights that time ended. A hurt unit that lives counts in full.

Old tests recounted, set v1, 1,728 same starts, enemy attack-moves (`research/same_starts_trade.py`; the sums agree with those of Orchestrator):

| | Destroyed | Lost | Destroyed for each 1 lost | Trade for each 100 of ours | Won |
|---|---|---|---|---|---|
| `army/steady` | 965 | 511 | 1.89 | +49.2 | 90.0% |
| `army/stim` | 963 | 518 | 1.86 | +48.1 | 89.1% |
| `army/marksman` | 945 | 534 | 1.77 | +44.9 | 84.3% |
| Kiting rule | 941 | 618 | 1.52 | +35.1 | 82.3% |

`army/steady` against the rule: +14.1 (12.0 to 16.1), against `army/marksman`: +4.3 (3.0 to 5.6). `army/stim` against `army/steady`: -1.1 (-2.3 to 0.2).

- *It sees more than wins.* In fights that both nearly always win it still tells them apart: 7 Roaches + 16 Zerglings +13.6 (11.0 to 16.3), 34 Zerglings +13.1 (9.1 to 17.2). There wins show nothing.
- *The ratio is only reported, not used to decide:* it is best for who kills one unit and leaves.

### 2. Which decides

- *A new model or rule is better* if its trade is higher, 95% range above 0.
- *And* its wins in the full test do not fall by more than 2 points, *and* it does not leave more than 1 point more of the fights to the clock. The second is new: an army that hides scores 0, which is better than losing a fight. In a fight that we mostly lose, hiding would look good by trade alone.
- *Losses allowed,* in trade: 2 for each 100 of ours in the full test, 5 in a single group of fights. That is about as strict as the limits by wins until now.

### 3. Workers

- *A worker counts 100 instead of 50, on both sides:* its price, and about one minute of mining, roughly 50 to 60 minerals. That number is general knowledge of the game, not measured here.
- *One number, `WORKER = 100`, used only by the trade.* `army_value` stays the price, so that "value left" in old and new records means the same. New records get `destroyed` and `lost` beside it.
- **Decided by the user on 2026-12-27: 100.** It replaces what they set in the Reaper work, a Reaper at 3 workers, by which a worker was worth 33. One worker now pays for a whole Reaper. That it holds for both sides is our proposal, which they did not object to.
- *Repair and defending with SCVs* get more careful by it: an SCV that dies costs 100 too.

**How we would notice that 100 is wrong,** written on 2026-12-27 before any result, as the user wants it calibrated if it feels unbalanced, SCVs above all. The target rule of point 5 plays with 50, 75, 100 and 150, same starts, everything else equal.

- *Fights:* workers beside fighters, on either side. Enemy: 8 Probes + 4 Zealots, 8 Drones + 12 Zerglings, 8 SCVs + 6 Marines, against Marines. Ours: SCVs + Marines against Zerglings and against Zealots. Sized with 50, by the better of the rules, as in step A. 144 starts on Ley Lines, then 288 on the other maps.
- *Judged by* wins and the trade in plain prices, never by the trade with the number under test, as each number would look best by its own measure.
- *Plain prices always lean toward 50,* since a fight does not show the mining that a dead worker no longer does. So the question is not which number wins, but what a higher one costs in the fight.

| Sign | What we would see, against 50 | Then |
|---|---|---|
| Too high for enemy workers | wins fall by more than 2 points or the plain trade by more than 3 for each 100 of ours, range below 0, and the first targets are workers while fighters shoot | the highest number below that does not |
| Too high for our SCVs | the same in the fights with our SCVs, or SCVs pulled back while the fight is lost | the same, for ours alone |
| Too low for enemy workers | with no fighter able to hit us near, workers in reach are left alone in more than 10% of the decisions | a higher one, if it costs no more than above |
| A lost SCV hides a good fight | a won fight with a plain trade above 0 has one below 0 with the number in more than 10% of them | the score for ours is looked at, not the rule |

- *Known from the rule itself, before any fight:* with 100 for a worker and 5 seconds, a Marine shoots a Probe before an equally near enemy Marine; with 50 it is the other way around. So the first sign is likely to show, and the longer an enemy is thought to go on, the later it does.
- *If ours and theirs need different numbers, that is allowed.* A reason exists: ours are in the fight on purpose and most often come back to work or repair, theirs mostly mine and are the aim of a raid. One number for both is only the simplest start.
- *Plain fights,* without workers, do not depend on it.
- What comes out goes to Orchestrator, who tells the user, before the number is changed. About 40 minutes, with the measurement of point 5.

### 4. Step A

Reports trade beside wins, see section 18. The script records what was left of both armies.

### 5. A rule that aims at trade, before any lesson

Two parts, each measured alone with `step-back` around it, no training, 288 same starts in eight fights, on Ley Lines first and then three other maps:

- *Which target,* by one score in minerals and gas, as the user asked on 2026-12-27 that a target's damage counts too, against the time to kill it:

      score = (its value + what it would still destroy of ours) / time to kill it

  - What it would still destroy = its damage for each second against the unit that decides × our value for each point of health × how long it would go on. That time is the only number to choose: 2, 5 or 10 seconds, on Ley Lines, then fixed.
  - Time to kill = its health and shields over the damage for each second of the unit and of the allies that shoot at it already, plus the time to walk until it is in range. Counted in whole shots, as half a shot kills nobody.
  - Banelings and storms count with their area damage and the number of ours near them.
  - The unit keeps its target unless another scores at least 20% better. It leaves out an enemy that the allies' next shots kill anyway.
  - Four versions on the same starts: *weakest* (as today), *value* alone, *damage* alone, both. So we see what each part gains. Two sets of fights: mixed enemies, where they can differ (Zealots + Stalkers, Roaches + Zerglings, Marines + Marauders, Banelings + Zerglings, workers beside fighters), and one with a single kind, where the score should choose nearly as weakest does. Fights that are kept out of lessons are not used to choose the number.
  - The inputs have all of it: cost, health, damage of our hit and of theirs, both periods, reach, distance, allies that attack it, area damage. Two simplifications: allies at a target are counted as if they hit like the unit itself, and an enemy's damage is that against the unit itself, not against each of ours. Both are exact for armies of one kind. The splash of weapons (Hellbats, Tanks) comes with Inputs' new inputs and is left out until its values are checked.
- *Pulling back a hurt unit* where it pays: if the next hit or two would kill it, an enemy that can hit it is near, it is as fast as he is or he reaches less far, and at least two others of ours can still shoot. It comes back when nobody aims at it. Not always and not never: in open fights with equal ranges every unit pulled back is damage lost.

A part becomes a teacher if it gains at least 5 for each 100 of ours, range above 0, and meets the conditions of point 2. If neither does, the lessons keep the teachers they have. Three times to choose from, four versions and the pulling back are about 60 to 80 minutes, after step A.

**The new inputs: shields, splash, minimum range and more** (428 instead of 379, since 2026-12-27). `army/careful`, widened and not taught, plays as before: on 20,000 made-up situations it makes the same first choice in all, probabilities differ by less than 0.00001.

- *The rules of now use none of them.* Shields: the time to kill counts health and shields together, which is right for all weapons of ours but EMP. The Ghost's rule will need them apart. Splash: the score takes an enemy's damage as if it hit one of us. If "damage" gains anything in the first measurement, a version that multiplies it by the allies standing near is tried next, against Tanks, Colossi, Archons and Ultralisks. Minimum range: for sieged Tanks, with their rule.
- *In lessons* the new inputs start without effect but may be learned, as all others. No lesson is made to teach them. That they change nothing where they are not needed is what the limits check: the full test, the Stimpack fights and the units learned before. If a model from the new inputs misses one of these, the same lessons are given once more without them, to know the reason, before anything else is changed.

*Added on 2026-12-27, before any of these fights, from the study of 26 professional games (`research/pro-play.md`):* Marauders with mixed enemies are shown apart, against Immortals + Stalkers and against Roaches + Zerglings. The players' Marauders shoot the most expensive enemy in range in 50% of the cases (32 to 57, by chance 37%), those of `army/steady` in 20% (by chance 39%). It says what to look at, not what wins.

### 6. The reward for PPO, for later

PPO stays paused. Today's reward counts shares of health, an enemy's in full and ours by half, and winning on top. The proposal:

- *During the fight:* value of the health lost by the enemy minus that lost by us, both in full, divided by the mean value of the two armies. A unit's value is spread over its health, half of it is given for the damage and half when it dies, so that finishing a unit pays more than scratching two. Healed or repaired health gives back what it cost.
- *At the end:* won +0.5, lost or ended by time -0.5, instead of 1 and -1. The part for value killed goes, as it is counted already.
- *Against learning not to fight:* that was the reason for the half weight. Here hiding costs -0.5 by the clock, while an even trade with an even chance to win gives 0. So fighting pays in all fights but the hopeless ones. Before any training this is checked with scripts: hiding, attack-moving, the rule and our models must come out in the right order in fights that we win, that are even, and that we lose.
- *Raids* need an end of their own, as there is nothing to win. That is for when raids are built.

It needs a new value network, as the old one learned to foresee the old reward.

### Order

Step A as planned, then the trade rule (point 5), then step B with the better teachers. The code for points 2 and 3 is an hour of work without the game, to be shared with Inputs.

## 20. Step C: sieging and Lock On, first by rules

Written on 2026-12-27, before either rule played a fight. No training. It starts when step A has measured its first five units and leaves a place; the trade measurement of section 19 stays next in line for the other one.

### The rules

In `skills.py`. Each speaks only about its own ability, so that lessons can teach that part alone, as with `stim`. For the measurement they are combined with `step-back`, which does all the rest.

- **`siege`.** *Siege* when the nearest enemy that a Tank can hit is within 13 but not within 4, and somebody of ours stands in front: one of the four nearest allies, or the middle of the group, is nearer to that enemy than the Tank. *Leave it* when no enemy stands between 2, its nearest, and 15: all are gone, or too near to be hit. The 2 cells above its range keep it from going back and forth, as each change costs about 4 seconds. While it changes it only waits. *A sieged Tank shoots* where the hit and its splash destroy the most value, less what the splash costs our own; if nothing pays, it does what the game does by itself.
- **`lock-on`.** *Lock on* to the enemy within 7 that is worth most: its price and what it would still destroy of ours, as in section 19. *While the lock holds*, step away from any enemy that has the unit in its reach or nearly, stand still otherwise, and come closer when nobody is within 9, as the lock breaks at 15.

*What the rules cannot know:* which enemy the lock is on, as no input says so, so two Cyclones may choose the same one, and one may walk away from its target; allies beyond the nearest four, so a Tank may hit one of its own; and how long an enemy will still need to arrive is not looked at, only how near he is. The input of the lock's damage ends at 90 of its 500, so the rule does not use it. *Measured by Inputs on 2026-12-27:* no order breaks a lock, it holds for 321 frames and is ready 64 frames after its end, so the rule may step away all the time. On a target with little health most of it is lost; the rule does not count that, which is the first thing to change if it falls short.

### The measurement

Marines and Siege Tanks first, as professionals play that most. 13 fights, `research/skills_measure.py list`. Kept out of all lessons, as in the lots of step D: Zerglings + Banelings against Marines + Tanks, Zerglings + Queens against Hellions + Cyclones.

1. *Players.* For Tanks: `step-back` without sieging, with `siege`, and with `siege` without the need for somebody in front. For Cyclones: `step-back`, and with `lock-on`. **The game casts Lock On by itself when a Cyclone attack-moves,** so this compares our rule with the automatic version, not with none. That is what decides if there is something to teach.
2. *Sizes* on Ley Lines, 24 starts each. The enemy army is scaled until our players win nearest to half on average, usable within 25 to 75%. Not by the better one, as in step A: here a loss has to show as well as a gain.
3. *Measure* on Persephone, Pylon and Torches, 90 same starts each. Hidden enemies. About 70 minutes in all in one container, a guess.

### What decides, written before

- *A rule becomes a teacher* if over its fights together, without the kept-out ones, it wins at least 10 points more or trades at least 10 better for each 100 of ours than `step-back` alone, 95% range above 0. The other of the two must not be worse with its range below 0.
- *With or without somebody in front:* the version with somebody in front is the one that is judged. The other is only reported. (Changed on 2026-12-27, before any of these fights. It was the one with the better trade on Ley Lines. But our map is revealed, and Inputs measured that a sieged Tank then shoots at 12 cells without anybody who sees the target, which it cannot do on the ladder. So the version without anybody in front would look better than it is.)
- *Our fights flatter both rules,* and that is said wherever their numbers are shown: Tanks reach farther than our units see, and a Cyclone alone would lose its lock at about 10.6 instead of 15. So the share of the lock's time that none of ours sees the locked target (it carries the buff LOCKON), and the share of the Tanks' time that they shoot at somebody nobody sees, are counted too. If either is above 10%, the gain is not trusted before it is measured with a hidden map. Orchestrator went further on the same day: a rule that shows a gain is always measured with a hidden map before a lesson is proposed from it. Inputs built that (`Game.start(..., hidden_map=True)`): the enemy is then a rule as second player, and the same starts do not repeat exactly, so it needs as many fights as different starts would.
- *Where it is wrong.* Two fights are there for it: 13 Zealots arrive before a Tank is ready, and 4 Tanks alone have nobody in front. For Cyclones, many cheap Marines. A fight in which the rule loses at least 5 points or trades 5 worse, range below 0, is taught as "do not", with the model as it was or a rule that says no. If there is none, one is looked for before any lesson. That was the mistake of section 15.
- *The kept-out fights* are reported and decide nothing.
- *If a rule gains nothing,* replays and the number of uses show why, and it may be changed once, then measured again with other starts (seed 70000). After that it waits.

### Siege mode, measured with a hidden map from the start

Written on 2026-12-27 at 21:58, before either rule played a fight. On the user's order for step C, siege comes first, and Orchestrator asked that only fights with a hidden map count. So this takes the place of "The measurement" above for Tanks; Lock On is as above.

- *Question:* do Tanks with the rule `siege`, with somebody in front, do better than Tanks that never siege, when each side sees only what its units see?
- *Fights:* the seven with Tanks. Sizes on Ley Lines as above, with the open map and all three players, as this only chooses how many enemies there are.
- *Players:* `step-back` and `step-back` with `siege`, each with `advance`, as nobody knows where the enemy is. *The enemy* has to be a second player: `melee`, which shoots the weakest in range and otherwise attack-moves, also with `advance`. It never sieges and uses no ability.
- *Measure* on Persephone, Pylon and Torches, 90 starts for each fight and player, seed 60000. The two play the same places, sides and seeds, but fights with two players do not repeat exactly, so the ranges are what counts.
- *What decides:* over the six fights that are not kept out, siege wins at least 10 points more or trades at least 10 better, 95% range above 0, and the other of the two is not worse with its range below 0. Then `siege` becomes a teacher, and a plan for a lesson is written. If not, replays and the number of uses show why, and the rule may be changed once and measured again with seed 70000.
- *Where it is wrong:* as above, a fight in which it loses at least 5 points or trades 5 worse, range below 0.
- *Not in it:* sieging without anybody in front.

**Result: siege mode gains clearly, also with a hidden map, so `siege` becomes a teacher** (22:42 to 23:21, 1,260 fights, both sides see only what their units see). Over the six fights that are not kept out, 540 starts: wins 40 against 5%, **+35.2** (29.4 to 41.1); trade +13 against -33, **+46.9** (41.5 to 52.5). Limit 10 of either.

| Ours: 12 Marines + 3 Siege Tanks, against | Wins, with and without sieging | Trade |
|---|---|---|
| 14 Marines + 4 Siege Tanks that never siege | 38, 0% | +59.8 (51.3 to 68.5) |
| 12 Roaches + 2 Ravagers | 69, 2% | +66.3 (57.7 to 74.8) |
| 7 Zealots + 6 Stalkers | 30, 10% | +32.9 (25.0 to 40.6) |
| 11 Hydralisks + 17 Zerglings | 31, 1% | +46.7 (37.6 to 55.9) |
| 13 Zealots, where it might have been wrong | 37, 16% | +9.4 (2.2 to 16.8) |
| 4 Siege Tanks alone against 31 Marines, the same | 38, 2% | +66.6 (54.7 to 78.7) |
| 32 Zerglings + 11 Banelings, kept out | 38, 12% | +16.8 (9.4 to 24.2) |

- *No fight was found in which it is wrong,* until the search below. By the plan, one is looked for before any lesson: enemies that are upon the Tanks before the 4 seconds are over, or that reach farther than a Tank sees.
- *What it does not show:* the enemy only attack-moves, with no abilities, and nobody comes from the side or by air. And both sides here are rules; how much better this is than `army/careful`, which was not taught to siege, is not measured.

**The search for a fight where sieging is wrong.** Written on 2026-12-27, before any of these fights was played. No training. `research/siege_against.py`, with the players, the enemy rule and the hidden map of the measurement above.

| Ours | Theirs, before they are sized | Why it may be wrong |
|---|---|---|
| 12 Marines + 3 Siege Tanks | 7 Zealots + 6 Stalkers, half from the side | nobody stands in front there, and a sieged Tank can not step back |
| the same | 40 Zerglings with speed, half from the side | the same, and too near to be shot |
| the same | 26 Marines, half from the side | the same, by shooters |
| the same | 12 Marines + 3 Banshees | a Tank can not shoot at air units, and sieged it can not leave them |
| the same | 20 Zerglings + 6 Mutalisks | the same |
| the same | 6 Zealots + 3 Void Rays | the same |
| the same | 5 Zealots + 2 Tempests | they shoot from far away |
| the same | 10 Zealots with Charge | upon us before the 4 seconds are over |
| 4 Marines + 3 Siege Tanks | 7 Zealots with Charge | the same, with few in front |

- *From the side:* half of each kind starts as far from us as the others, as near to a right angle as the ground allows (60 to 120 degrees), with free ground straight to us. Places without such room are left out and counted.
- *Sizes* on Ley Lines with the hidden map, factors 0.7, 1 and 1.4, 12 starts for each player, seed 500. Taken: where the two players win nearest to half on average, usable within 25 to 75%.
- *Added after the first sizes, before any measurement:* four fights went from nearly always won at 0.7 to nearly always lost at 1 (both from the side with Zealots or Zerglings, the Banshees, the 10 Zealots). They get one more size, 0.85, with the same rule. Whoever is not usable then is left out.
- *Measure* on Persephone, Pylon and Torches, up to 90 starts for each fight and player, seed 70000.
- *Wrong* as in section 20: with sieging it loses at least 5 points of wins or trades 5 worse, range below 0. As nine fights are searched, one could look wrong by chance. So a fight that is found is played again on seed 80000, and counts only if it is wrong there too.
- *If one is found,* it belongs into the lesson, and a second one is kept out if there are two. *If none is found,* that is said, the lesson has no such fight, and what the model does against air and from the side is tested after it.
- *What it can not show:* that sieging itself is wrong there. It may be the rule that sieges too early or leaves too late.

**Result: sieging is wrong in four of the six fights that could be measured, and again on new starts** (2026-12-28, 00:08 to 01:03, 1,710 fights). With sieging less without it, 95% ranges:

| Ours: 12 Marines + 3 Siege Tanks, against | Wins, with and without | Wins, seed 70000 | Trade, seed 70000 | Wins, seed 80000 | Trade, seed 80000 |
|---|---|---|---|---|---|
| 4 Marines + 3 Siege Tanks against 5 Zealots with Charge | 18, 90% | -72.2 (-82.2 to -62.2) | -55.0 (-62.2 to -47.6) | -75.6 (-85.6 to -64.4) | -57.9 (-65.1 to -50.3) |
| 34 Zerglings with speed, half from the side | 36, 52% | -16.0 (-26.7 to -5.3) | -16.3 (-22.9 to -10.2) | -18.7 (-29.3 to -8.0) | -14.9 (-21.5 to -8.7) |
| 5 Zealots + 2 Tempests | 46, 63% | -17.8 (-28.9 to -7.8) | -25.4 (-36.1 to -14.7) | -12.2 (-23.3 to -1.1) | -16.1 (-27.4 to -5.1) |
| 4 Zealots + 2 Void Rays | 77, 89% | -12.2 (-22.2 to -2.2) | -19.2 (-29.8 to -8.4) | -24.4 (-34.4 to -14.4) | -33.1 (-43.9 to -22.4) |
| 26 Marines, half from the side | 96, 40% | +56.0 (44.0 to 66.7) | +50.1 (42.2 to 57.7) | not played | |
| 20 Zerglings + 6 Mutalisks | 62, 22% | +40.0 (27.8 to 52.2) | +44.2 (33.6 to 54.4) | not played | |

- *Starts:* 90 each, 75 with enemies from the side, as the others had no room there. *Not usable in any size, so not measured:* Zealots + Stalkers from the side, Marines + Banshees, Zealots with Charge against 12 Marines + 3 Tanks.
- *Neither the side nor the air is what makes it wrong:* one fight of each kind gains much. What the four have in common is not shown. A guess: few enemies that shoot on the ground, and melee that reaches the Tanks, as with the 13 Zealots above, where the gain was smallest.
- *The rule sieges in practically every fight,* also in these. So a model that copies it would be wrong here, as with Stimpack in section 15. The lesson needs a teacher that does not siege in such fights: the rule changed so that it sees the difference, or `step-back` as the teacher of these fights.
- *Kept out of the lesson:* one of the four, drawn by lot when the lesson is planned.
- *Replays:* `runs/army/siege/against-measure-*` and `against-again-*`, one for each fight and map.

**The rule learns when not to siege.** Written on 2026-12-28, before any fight of the changed rule. No training. Orchestrator asked that it is tuned on some fights and judged on others, and decides from what the policy sees, without the name of any enemy.

*Two conditions, each with a general reason:*

- **`many`:** siege only if at least 6 of the 8 nearest enemies can be hit. A sieged Tank gains by hitting several at once, and going there and back costs several shots. In three of the four wrong fights only 4 or 5 enemies were on the ground.
- **`time`:** do not siege if an enemy that fights under the Tank's least range could be there within 2.5 seconds, by the speed it has or shows. In two of the four wrong fights the enemies were Zealots with Charge or Zerglings with speed.

6 and 2.5 are first guesses. *Players:* never sieging, the rule as it was, `many`, `time`, both.

| Used for | Fights | Known so far |
|---|---|---|
| Tuning | 4 Marines + 3 Tanks against 5 Zealots with Charge; 34 fast Zerglings, half from the side; 4 Zealots + 2 Void Rays | wrong |
| | 26 Marines, half from the side; 13 Zealots; 12 Roaches + 2 Ravagers | gain |
| Judging | 5 Zealots + 2 Tempests | wrong |
| | 20 Zerglings + 6 Mutalisks; 32 Zerglings + 11 Banelings; 14 Marines + 4 Siege Tanks | gain |
| Judging, never played before | 9 Adepts; 4 Zealots + 3 Immortals; 6 Marauders + 5 Hellbats, half from the side. Sized as above | not known |

- *Said openly:* the conditions were thought of after seeing the results of all the known fights, also of those for judging. Only the three new fights are really unseen.
- *Tuning* on Ley Lines and Persephone, seed 100000, up to 60 starts for each fight and player. Taken: the version with the best trade over the six fights, each counting the same. If the best is not at least 5 better than the rule as it was, the numbers may be changed once (`many` 4 or 8, `time` 1.5 or 3.5).
- *Judging* on Pylon and Torches, seed 110000, up to 60 starts: the version that was taken, the rule as it was, and never sieging.
- *It is good enough as a teacher* if over the seven judging fights, each counting the same, it trades better than never sieging and better than the rule as it was, both ranges above 0, and in no fight trades 10 or more worse than never sieging with its range below 0.
- *If not,* the lesson teaches with the rule as it was where that gains, and with `step-back` where it is wrong.

**Tuning: both conditions together are taken,** numbers unchanged (1,690 fights, Ley Lines and Persephone, seed 100000, 49 to 60 starts each). Wins and trade:

| | Never | As it was | `many` | `time` | Both |
|---|---|---|---|---|---|
| 4 Marines + 3 Tanks against 5 Zealots with Charge | 97%, -9 | 22%, -63 | 88%, -12 | 20%, -59 | 95%, -6 |
| 34 fast Zerglings, half from the side | 45%, -30 | 33%, -43 | 29%, -42 | 35%, -36 | 45%, -30 |
| 4 Zealots + 2 Void Rays | 90%, +49 | 68%, +21 | 92%, +51 | 65%, +17 | 93%, +52 |
| 26 Marines, half from the side | 33%, -13 | 94%, +42 | 98%, +42 | 96%, +42 | 96%, +42 |
| 13 Zealots | 8%, -28 | 32%, -18 | 33%, -20 | 42%, -9 | 37%, -14 |
| 12 Roaches + 2 Ravagers | 3%, -32 | 62%, +30 | 65%, +26 | 67%, +34 | 58%, +21 |
| Trade, each fight counting the same | -10.6 | -5.1 | +7.5 | -1.9 | **+10.8** |

Both against the rule as it was: +16.0 (12.6 to 19.4); against never sieging +21.4 (18.2 to 24.6). It was tuned on these, so only the judging counts.

**Judging: the changed rule is not good enough, and is not the teacher** (1,236 fights, Pylon and Torches, seed 110000, 52 to 60 starts each, until 04:35). Sizes of the three unseen fights: 13 Adepts, 4 Zealots + 3 Immortals, 7 Marauders + 6 Hellbats. Wins and trade:

| | Never | As it was | Changed |
|---|---|---|---|
| 5 Zealots + 2 Tempests | 48%, +2 | 47%, -5 | 48%, +1 |
| 20 Zerglings + 6 Mutalisks | 18%, -26 | 62%, +18 | 35%, -9 |
| 32 Zerglings + 11 Banelings | 7%, -4 | 48%, +25 | 42%, +21 |
| 14 Marines + 4 Siege Tanks | 0%, -54 | 37%, +12 | 25%, -2 |
| 13 Adepts, unseen | 55%, +21 | 93%, +68 | 95%, +66 |
| 4 Zealots + 3 Immortals, unseen | 43%, 0 | 68%, +17 | 55%, +3 |
| 7 Marauders + 6 Hellbats, half from the side, unseen | 35%, -3 | 60%, +14 | 58%, +9 |
| Trade, each fight counting the same | -9.1 | **+21.4** | +12.9 |

- Against never sieging it trades +22.0 better (17.7 to 26.5), and in no fight clearly worse: both met. Against the rule as it was **-8.5 (-12.4 to -4.5): missed.** It holds back where sieging gains.
- *The rule as it was gains in all three unseen fights.* Of the fights played on other starts than those they were found with, it stays clearly wrong against Zealots with Charge and few in front, and against the Void Rays (tuning, seed 100000). Against the Tempests it was level this time.
- *As written for this case:* the lesson teaches with the rule as it was where that gains, and with `step-back` where it is wrong. The model then has to find the difference by itself, from what it sees. That needs enough fights of both kinds, and at least one of each kept out.

### Who teaches when Marines and Siege Tanks stand together?

Written on 2026-12-28 at 04:40, before its first fight. No training. A lesson with Tanks is a lesson with mixes, as Tanks hardly ever stand alone. In the measurements above `step-back` played the Marines too. But in v1 `step-back` wins 83% with Marines and `army/careful` 90%. A lesson that teaches Marines beside Tanks to play like `step-back` could cost the play that we want to hold.

*Players,* all going to the enemy when they know none, hidden map, against the same second player as above:

1. `army/solo-6` for all units: what we have now. It was never taught Tanks.
2. The siege rule as it was, `step-back` for all else: what was measured above.
3. `army/careful` for the Marines, the siege rule for the Tanks.
4. `army/careful` for the Marines, `step-back` for the Tanks, which never siege.

*Fights,* 12, with the sizes found above: gain by sieging: 26 Marines from the side, Zerglings + Mutalisks, 13 Zealots, Roaches + Ravagers, Zerglings + Banelings, Marines + Tanks, 13 Adepts, Zealots + Immortals, Marauders + Hellbats from the side. Wrong: 5 Zealots with Charge against few in front, 34 fast Zerglings from the side, 4 Zealots + 2 Void Rays. Persephone and Pylon, up to 36 starts each, seed 120000.

*What decides:*

- *Who teaches the Marines:* `army/careful`, if player 3 over the nine fights that gain, each counting the same, trades at most 5 worse than player 2 (lower end of the range above -10). Otherwise `step-back`, in these fights only.
- *Is there anything to teach:* the better of 2 and 3 has to trade at least 10 better than player 1 over the nine fights, range above 0. Otherwise there is no siege lesson.
- *Which fights teach not to siege:* those of the three in which player 4 trades at least 5 better than player 3, range above 0.

**Result: `army/careful` teaches the Marines, the siege rule the Tanks** (2026-12-28, 06:06 to 07:05, 1,584 fights, hidden map).

- *Who teaches the Marines:* with `army/careful` instead of `step-back` the nine fights trade +4.7 (0.5 to 9.0). At most 5 worse was allowed.
- *Is there anything to teach:* yes. Against `army/solo-6`, which never sieges, trade +24.7 (20.5 to 28.9), wins +24.4 (19.1 to 29.8). Limit 10.
- *Which fights teach not to siege:* all three. Without sieging they trade +56.7 (43.6 to 69.3), +16.7 (8.9 to 25.1) and +18.2 (3.2 to 33.7).

*Not asked for beforehand, but it changes the lesson:* over all nine fights the teacher is better than `army/solo-6`, but not in each. 24 to 36 starts each, so only the large differences count. Trade against `army/solo-6`:

| 12 Marines + 3 Siege Tanks, against | `army/careful` + siege rule | `army/careful` + `step-back`, never sieges | In the lesson |
|---|---|---|---|
| 12 Roaches + 2 Ravagers | +71.2 (62.9 to 79.3) | -6.3 | siege |
| 14 Marines + 4 Siege Tanks | +65.0 (52.1 to 79.0) | +4.1 | siege |
| 20 Zerglings + 6 Mutalisks | +56.0 (40.1 to 71.8) | +27.3 | siege |
| 13 Adepts | +18.8 (12.8 to 25.2) | -15.9 | siege |
| 26 Marines, half from the side | +45.7 (32.6 to 59.1) | -17.0 | kept out: lessons can not stage enemies from the side |
| 32 Zerglings + 11 Banelings | +5.8 (-7.4 to 18.3) | +11.2 | kept out, as planned from the start |
| 13 Zealots | +8.4 (-6.3 to 22.7) | -4.4 | not in it, no clear teacher |
| 7 Marauders + 6 Hellbats, half from the side | -6.5 (-16.2 to 4.9) | -24.5 | not in it |
| **4 Zealots + 3 Immortals** | **-41.8 (-57.1 to -26.7)** | -35.1 | held as it is: no siege |
| 4 Zealots + 2 Void Rays | -22.7 (-37.1 to -9.6) | -4.5 | held as it is: no siege |
| 4 Marines + 3 Tanks against 5 Zealots with Charge | -16.0 (-28.9 to -1.8) | +40.7 (29.3 to 52.2) | `step-back`: no siege |
| 34 fast Zerglings, half from the side | -5.1 (-14.3 to 4.8) | +11.5 | kept out |

- *Immortals:* the plan above counted this among the fights that gain. But `army/solo-6` wins 81% and the teacher 56%. Teaching siege there would have cost us the fight.
- *These fights were chosen after their results were seen.* So the choice itself proves nothing. The lesson is judged on new starts, and on fights that are kept out.

### The siege lesson, final plan, for Orchestrator to read

Written on 2026-12-28 from 07:13 on. No lesson before it is read. It takes the place of the draft.

**Read and decided by Orchestrator on 2026-12-28, before the trial and the lesson:** from `army/solo-6`, with the five Marauder fights, whatever Viewer's round shows. v1 on 3,456 starts. The limits against best as in the table. sharpy-v1 on 432 starts, but **its limit stays at 5 for wins and 5 for trade**, not the 7 that I proposed: a level model misses it about once in 14 times for each comparison, and that price is accepted. The kept-out fast Zerglings are also reported apart from the three taught fights without siege, as only they show that it learned *when* not to siege.

*The trial,* one lesson of 43 fights, thrown away. If siege is among the orders taught, and at least 3 GB stay free, the lesson starts without further asking. If a full lesson would show fewer than 300 siege orders (fixed here, a guess: about 25 for each fight that teaches it), Orchestrator hears the number first, as a higher weight may be needed.

**Result of the trial** (07:39 to 07:40, 43 fights): 729 siege orders shown, so about 2,700 in a full lesson, where 300 were asked for. Lowest free memory 5.7 GB. So the lesson, `army/solo-8`, started at 07:41 with weight 1.

**From which model?** Only the start and the Marauders change, all else is the same.

| | From `army/solo-6` (my recommendation) | From `army/solo-7` |
|---|---|---|
| Already lost in v1, of the 2 points allowed | 0.7 | 1.5 |
| Misses v1 by luck, if the lesson costs nothing: 1,728 starts | 6% | 28% |
| the same, 3,456 starts | 1% | 20% |
| Misses v1, if the lesson costs 0.8 as the last one did: 3,456 starts | 20% | 69% |
| Marauders | taught again beside the Tanks, five fights | held as they are, a quarter of the decisions |
| What is lost | two new things in one lesson: if v1 is missed, it is not known which did it. Marauders may come out a little different from `army/solo-7` | nothing at once, but most likely the whole lesson |

- *Why I changed my mind:* the draft wanted `army/solo-7`. But the lesson from `army/solo-6` that taught Reapers and Ghosts together lost 0.7, not more than the one for Marauders alone (0.8). So two new things at once have not been dearer than one.
- *Marauders later instead* would be one more lesson with its own loss in v1. So beside the Tanks.
- *The chances* are computed from the ranges measured, and take a lesson's cost for granted. That cost is a guess from two lessons.
- *If Viewer's 432 fights show `army/solo-7` worse than `army/solo-6`,* the start is `army/solo-6` anyway.
- *`army/solo-7` stays our best model* until the new one has met its table, whatever the start is.

**The lesson:** weight 1, 8 lessons, 160 fights each, seed 0, as before. 43 fights from `army/solo-6`.

| Fights | Who teaches |
|---|---|
| Roaches + Ravagers, Marines + Siege Tanks, Zerglings + Mutalisks, Adepts (4) | Tanks: `step-back` with siege. Marines: `army/careful` |
| 4 Marines + 3 Tanks against 5 Zealots with Charge | Tanks: `step-back`. Marines: `army/careful` |
| Zealots + Void Rays, Zealots + Immortals (2) | the model as it was, which never sieges |
| Marauders, the five of `army/solo-7` | `step-back` |
| The 15 fights with Marines held before | `army/careful`, **all decisions and not a quarter** |
| Hellions, the four held before | `army/careful`, a quarter |
| Reapers and Ghosts, 12 | the model as it was, a quarter |

- *New in the code, tested without the game:* two teachers in one fight; all decisions of `army/careful`; one copy of the examples in memory instead of two, with exactly the same result as before. *A trial in the game first:* one short lesson that is thrown away. It has to show that the siege order is taught, how many decisions a lesson has, and the memory.
- *What may go wrong:* siege is one order for each Tank in a fight, so few decisions show it. If the model does not siege, that is seen in the first row below, and the next try would let it count more. No second try inside this plan.
- *Lessons play with an open map,* tests with a hidden one. The units see only what they may in both, but a sieged Tank can shoot at what nobody sees in the lessons.
- *Stop:* below 3 GB free, or after 75 minutes. One attempt.

**Limits.** "Best" is `army/solo-7`, "start" the model that the lesson starts from.

| | Against | Starts | Limit |
|---|---|---|---|
| *First:* full test v1, seeds 0 and 150000 | `army/careful` | 3,456 | loses at most 2 points of wins, and 2 of trade |
| the same fights | best | 3,456 | loses at most 2 points of wins |
| *First:* does it siege? The four siege fights, hidden map, seed 210000 | start | 360 | gains at least half of the teacher's lead in trade, range above 0 |
| 26 Marines from the side, kept out | start | about 75 | range of the gain in trade above 0 |
| Not to siege: Zealots with Charge, Void Rays, Immortals, and fast Zerglings from the side, kept out | start | about 345 together | trades at most 10 worse |
| Zerglings + Banelings, kept out | start | 90 | reported only: the teacher itself gains nothing clear |
| 20 Marines against 20, the 288 of the first test and seed 153000 | `army/careful`, and best | 1,152 | loses at most 5 points against either |
| Needs Stimpack; punishes it; seeds 160000 | `army/careful` | 864 each | lose at most 5 points each |
| Cyclones, seed 160000 | `army/careful` | 576 | lose at most 5 points |
| Marauders, the five taught, seed 130000 | best | 450 | lose at most 5 points of wins |
| Reapers; Ghosts; seed 130000 | `army/solo-6` | 810; 630 | lose at most 5 points of wins each |
| Hellions against the four; against Roaches | `army/careful` | 360; 180 | lose at most 5; at most 10 points of wins |
| *Last, only if all others are met:* sharpy-v1, seeds 0 and 200000, by Viewer | `army/careful`, and best | 432 | loses at most 5 points of wins, and 5 of trade, against either |

- *v1 on 3,456 starts* instead of 1,728: chance alone then moves the result by about 1.2 either way instead of 1.6. The limit stays at 2. `army/careful` and `army/solo-7` have played all of them, so only the new model plays: about 30 minutes more in one container.
- *Why more starts do not help everybody:* they protect a model that is truly within the limit. One that truly loses more than 2 is found out more surely.
- *20 Marines against 20:* chance moves it by about 2.9 either way, so a level model misses a limit of 5 practically never. The 576 starts of the search for the cause are left out, as another script played them.
- *sharpy-v1:* on 432 starts chance moves it by about 6.6 points either way. I had proposed a limit of 7 for that reason; it stays at 5, as this is our nearest test to a real ladder game. `army/careful` still has to play seed 200000, 216 fights.
- *A limit against "best" and "start" too:* small losses against `army/careful` can not add up, and gains made since then can not be lost unseen.
- *If one of the first two is missed, all else stops.* If v1 or a row against `army/careful` or best is missed, `army/solo-7` stays our best model, and there is no second try as with `army/solo-7`: it made passing by luck easier.

*Time, a guess:* 10 minutes for the trial, 40 to 60 for the lessons, 60 for the two first tests in two containers, about 90 for the others, 50 for sharpy. The lessons need all of the memory; nobody else plays then.

### The siege lesson: `army/solo-8` is not adopted

Written on 2026-12-28 at 09:43. Played from `army/solo-6`, 07:41 to 08:06, commit a8362f3, lowest free memory 3.4 GB. **It misses one limit, the Ghosts. `army/solo-7` stays our best model and plays the raid test. No second try.**

**Siege itself was learned:** where it helps, the model wins 64% instead of 27%. **Two things are open: the Ghosts, and when not to siege.**

Differences with their 95% range, in points; "won" is `army/solo-8` and then the other.

| | Against | Starts | Result | Limit | |
|---|---|---|---|---|---|
| Full test v1 | `army/careful` | 3,456 | wins -0.6 (-1.8 to 0.5), trade -0.8 (-1.7 to 0.1) | -2, -2 | met |
| the same | best | 3,456 | wins +0.9 (-0.3 to 2.2) | -2 | met |
| The four siege fights | start | 360 | won 64 and 27%; trade +45.5 (41.3 to 49.7), 80% of the teacher's lead | half of the lead | met |
| 26 Marines from the side, kept out | start | 75 | won 88 and 39%; trade +46.0 (37.1 to 54.6) | range above 0 | met |
| Not to siege, all four | start | 345 | trade +0.8 (-3.0 to 4.5) | -10 | met |
| 20 Marines against 20 | `army/careful` | 1,152 | wins +1.0 (-1.6 to 3.6) | -5 | met |
| the same | best | 1,152 | wins +5.8 (3.2 to 8.5) | -5 | met |
| Needs Stimpack | `army/careful` | 864 | wins +0.7 (-2.0 to 3.4) | -5 | met |
| Punishes Stimpack | `army/careful` | 864 | wins -1.4 (-4.9 to 2.0) | -5 | met |
| Cyclones | `army/careful` | 576 | wins +20.1 (14.9 to 25.3) | -5 | met |
| Marauders, the five taught | best | 450 | wins -0.4 (-5.6 to 4.4) | -5 | met |
| Reapers | `army/solo-6` | 810 | wins -2.1 (-5.4 to 1.2) | -5 | met |
| **Ghosts** | `army/solo-6` | 630 | **won 69.7 and 76.0%: -6.3 (-9.8 to -2.9)**; trade -7.0 (-9.9 to -4.1) | -5 | **missed** |
| Hellions against the four | `army/careful` | 360 | wins -4.4 (-8.3 to -0.6) | -5 | met, narrowly |
| Hellions against Roaches | `army/careful` | 180 | wins -4.4 (-12.8 to 3.3) | -10 | met |

- *It has not learned when not to siege.* The row above is met only on average. The three fights that were taught: trade +4.3 (-0.5 to 9.0), of which Zealots with Charge +27.0, Void Rays -1.7, Immortals -12.5, and it sieges in 38, 49 and 53% of them. **Fast Zerglings from the side, kept out: trade -11.6 (-15.9 to -7.2), and it sieges in all of them.**
- *Zerglings + Banelings, reported only:* trade +3.4.
- *Marauders kept out:* Roaches and Zealots +1.1 each, 90 starts each, so nothing clear.
- *sharpy-v1 was not played,* as the plan says: last, and only if all others are met.

### What cost the Ghosts?

Written on 2026-12-28 at 09:32, after 504 of the 630 Ghost fights were seen and before this check was run. No training, and it does not change the verdict on `army/solo-8`. `research/ghost_loss.py`.

*Seen so far,* 72 starts each, wins of `army/solo-8`, `solo-6` and `solo-7`: Ghosts against Zealots 61, 75, 78%, Hellbats 58, 75, 64%, Zerglings 65, 83, 81%. Against Adepts, Hydralisks, Marines and Roaches all three are level. Reapers against Zealots 32, 50, 46% and Hellbats 51, 60, 60%. So it is lost where short-ranged enemies run at us, and not elsewhere.

*That a quarter of the decisions is too few does not explain it alone:* `army/solo-7` learned from the same quarter and lost nothing with Ghosts (+0.6).

`army/solo-6` plays these fights, and in every decision all models say what they would do. A moment counts as "back" when the weapon reloads and an enemy that reaches less far is near.

| Cause | It is this if |
|---|---|
| **A. Ghosts play like Marines.** All decisions of `army/careful` with Marines are taught now, and no input says what kind of unit one is | in "back", `army/solo-8` steps away at least 5 points less often than `army/solo-6`; and where it differs, it does what `army/careful` does in at least half of the cases, clearly more often than `army/solo-7` where that one differs |
| **B. Too little teaching.** 43 fights instead of 36 share a lesson | `army/solo-8` differs more from `army/solo-6` in all moments and fights alike, also where nothing was lost, and not toward `army/careful` |
| **C. The Tanks' `step-back` or siege** reached the Ghosts | in "back" it steps away as often or more often |

If none fits, that is said. What follows from A would be a lesson in which units that look alike are held with equal weight; from B, more lesson fights. Neither is planned before Orchestrator has read the result.

**Result, 2026-12-28, 864 fights, 432 with Ghosts and 432 with Reapers: none of the three fits as written.** C is ruled out. What is seen lies between A and B: **with Ghosts, `army/solo-8` has lost some of the timing between stepping back and shooting.**

How often each model steps, in % of the decisions of Ghosts, played by `army/solo-6`; differences with their 95% range:

| Moment | `solo-6` | `solo-7` | `solo-8` | `careful` | `solo-8` less `solo-6` |
|---|---|---|---|---|---|
| Zealots, Hellbats, Zerglings (where it lost): weapon reloads, enemy near | 95.1 | 90.2 | **84.2** | 56.8 | -10.9 (-11.8 to -9.9) |
| the same fights: weapon ready, somebody in range | 10.3 | 4.2 | **14.4** | 23.2 | +4.1 (2.9 to 5.2) |
| Adepts, Marines, Roaches (level): weapon reloads, enemy near | 96.1 | 96.4 | 92.3 | 4.0 | -3.8 (-4.1 to -3.4) |
| the same fights: weapon ready, somebody in range | 5.6 | 1.9 | 3.3 | 0.4 | -2.2 (-3.2 to -1.2) |

- **A, Ghosts play like Marines: half of it.** It steps away 6.7 points less often (-7.2 to -6.2) while the weapon reloads, where 5 were asked for. But where it differs, it does what `army/careful` does in only 35% of the cases, not in half. Over all fights that is more than with `army/solo-7` (28%), but in the fights that were lost it is not (37 and 38%).
- **B, too little teaching: half of it too.** It differs from `army/solo-6` more than `army/solo-7` does in every moment, also where nothing was lost (10.8 and 7.6% while reloading). But not in all fights alike: most where enemies run at us.
- **C, the Tanks' step-back: no.** It steps away less, not more.
- *Why `army/solo-7` lost nothing:* it also steps back less there (-4.9), but it stands still and shoots more when the weapon is ready. `army/solo-8` is worse at both. That is read from the numbers afterwards, not a cause that was written down before.
- *Reapers the same, weaker:* while reloading -8.3 (-8.8 to -7.8), and -11.6 against the same three enemies. They kept their limit (-2.1 wins), but it is the same loss.
- *Not a missing input:* a Ghost differs from a Marine at the start of a fight in cost (0.55 and 0.10), health (1.0 and 0.45), energy (0.75 and none), range, speed, reload time and ability. The model can tell them apart. `research/unit_inputs.py`.
- *What this does not show:* that these moments cost the fights. It shows what changed in the same fights that were lost. All models were asked about situations of `army/solo-6`, not their own.

*What a next lesson has to do, not a plan yet:* A and B lead to the same thing, holding Ghosts and Reapers more firmly than with a quarter of their decisions. `army/careful`'s Marines were taught with all of them. Whether that is enough is open.

**What the next siege plan must contain,** asked by Orchestrator on 2026-12-28. It is written after the raids are judged, and read by Orchestrator before any lesson:

1. Ghosts and Reapers held more firmly: which share of their decisions, and why that one.
2. A quick check right after the lesson and before the long tests: how often Ghosts and Reapers step away while the weapon reloads and while it is ready, as in the table above, with its limit written beforehand.
3. The fights in which sieging is wrong. If fast Zerglings from the side are taught, they are no longer kept out, and a new kept-out fight without siege is named.

### The second siege lesson, plan for Orchestrator to read

Written on 2026-12-28 at 12:20. Nothing of it is played before it is read. It repeats the lesson of `army/solo-8`, whose siege was learned, and changes what went wrong: the Ghosts, and when not to siege. The new model would be `army/solo-9`.

**From `army/solo-6`,** as before. *Not from `army/solo-8`:* it has the worse Ghosts in it, and its own small loss in v1 would add up with that of one more lesson. *Not from `army/solo-7`:* it has used 1.5 of the 2 points allowed in v1. The Marauders are taught beside again, which worked.

**1. Ghosts and Reapers held more firmly.** How they were held in `army/solo-8`: a quarter of their decisions was learned from, and each counted four times. So their weight was not cut. But Ghosts are few: with about 770 decisions in a fight, five fights in 43, they had roughly 9% of the weight, and Reapers 25% (computed from the fights of the Ghost check, not counted in the lesson itself).

- *Now all decisions of the 12 fights,* four times as many different situations. That is what a quarter lacks.
- *Those of the Ghosts count twice,* so that they weigh roughly 17%. Not more, as every point goes away from Marines and Tanks. Twice is a guess.
- *Memory:* about 320,000 more decisions of 2 KB, 0.6 GB. `army/solo-8` had 3.4 GB free at the lowest, so this would pass below 3. So the lesson plays 3 games at a time instead of 4. The trial shows whether that is enough.
- *That the timing was lost by too little weight is not shown,* only the likeliest reading of the check. The quick check below tells if it helped, before anything long is played.

**2. The fights in which sieging is wrong.** `army/solo-8` was shown three, with weight 1, and sieged in 38, 49 and 53% of them.

- *They count three times now:* Zealots with Charge (Tanks taught by `step-back`), Zealots + Void Rays, Zealots + Immortals (the model as it was). Siege is one order for each Tank in a fight, so few decisions show when not to. Three is a guess.
- *Two more are tried first,* without training: 12 Marines + 3 Tanks against 8 Zealots with Charge, and against 34 fast Zerglings from the front. In the old records the first is 18 worse with siege, but on 12 starts only (-37 to 4). The second was not measured alone.
- *Kept out, new:* **5 Zealots + 2 Tempests.** Sieging was worse there in two of three measurements: -25 (-37 to -14), -16 (-27 to -6), and -7 (-23 to 10), trade, 90, 90 and 60 starts. No model has been judged by it.
- *Kept out, still:* fast Zerglings from the side. Lessons can not stage enemies from the side. If those from the front are taught, it is a near relative and no longer a clean test. Then the Tempests alone tell if it learned *when*.

*Step 0, a measurement of about 20 minutes, no training:* the three fights with `army/careful` for the Marines and Tanks that siege, the same with Tanks that never do, and `army/solo-6`; Persephone and Pylon, 36 starts, hidden map. **A new fight is taught** if the better one without siege trades at least 5 better than the one with it, range above 0; that better one is the teacher. **The Tempests stay the kept-out fight** under the same condition. If they miss it, Orchestrator hears it, as we then have no clean one.

*Result of step 0,* 2026-12-28, 13:39 on, 36 starts for each fight and player, trade and wins:

| 12 Marines + 3 Tanks against | Siege | Never siege | `army/solo-6` | Never siege is better by |
|---|---|---|---|---|
| 8 Zealots with Charge | -16, 83% | 3, 97% | -3, 89% | 18.9 (8.5 to 29.6) |
| 34 fast Zerglings from the front | -36, 42% | -17, 69% | -30, 47% | 18.3 (5.8 to 29.8) |
| 5 Zealots + 2 Tempests | 9, 67% | 28, 78% | 16, 67% | 18.7 (0.4 to 37.1) |

- **Both new fights are taught,** with weight 3, by `step-back` for the Tanks and `army/careful` for the Marines, as the one with Zealots that was there. So the lesson has 45 fights, five of them against siege.
- **The Tempests stay kept out,** just: the range begins at 0.4. The older three measurements point the same way.
- *Fast Zerglings from the side are now a near relative of a taught fight,* as written above. They keep their limit, but only the Tempests tell if the model learned *when*.

**3. A quick check right after the lesson, before the long tests.** `ghost_loss.py` on Persephone, about 10 minutes, `army/solo-6` plays. Against Zealots, Hellbats and Zerglings, against `army/solo-6` in the same moments:

| Steps away | `army/solo-7`, lost nothing | `army/solo-8`, lost | Limit for the new one |
|---|---|---|---|
| Ghosts, weapon reloads, enemy near | -4.6 | -10.1 | at most 7 points less often |
| Ghosts, weapon ready, somebody in range | -5.7 | +4.4 | at most 2 points more often |
| Reapers, weapon reloads, enemy near | -1.7 | -11.9 | at most 7 points less often |

The other two maps give the same within 2 points, so one is enough. **If one of the three is missed, all stops:** no long tests, not adopted, no second try. *The limits lie between two models only,* so meeting them proves nothing. The Ghost fights are still played in full.

**The lesson:** 8 lessons, 160 fights each, 3 games at a time, seed 0, all else as for `army/solo-8`: siege taught in the same four fights, Marines by `army/careful` in the 15 fights and beside the Tanks, five Marauder fights, four Hellion fights.

- *First a trial of one lesson,* thrown away: siege is among the orders taught, and the memory computed from its number of decisions leaves at least 3 GB free at the end of the full one. Otherwise Reapers go back to a quarter, and the plan says so.
- *Stop rule:* below 3 GB free, or after 75 minutes. One attempt.

**Result of the trial** (13:52 to 13:53, 45 fights, commit 0669dd2): 772 siege orders shown. 38,352 decisions kept, so about 1.09 million in the full lesson; `army/solo-8` had 0.92 million. Lowest free memory 7.3 GB. From the trial to the full lesson `army/solo-8` went from 5.7 to 3.4 GB, 2.6 KB for each decision more, so about 4.5 GB are left this time. Both conditions are met, and Reapers keep all of their decisions. The lesson, `army/solo-9`, started at 13:54.

**The lesson and the quick check.** Played from 13:54 to 14:22, commit 0669dd2, 1.21 million decisions, lowest free memory 4.0 GB. Then the quick check on 144 fights: **all three limits are met, the long tests begin.**

| Steps away, against `army/solo-6` | `army/solo-9` | `army/solo-7`, same moments | Limit |
|---|---|---|---|
| Ghosts, weapon reloads, enemy near | -1.5 | -4.8 | -7 |
| Ghosts, weapon ready, somebody in range | -2.8 | -5.4 | +2 |
| Reapers, weapon reloads, enemy near | +0.3 | -2.5 | -7 |

*One test was cut in two:* at 14:50 my guard stopped the first half of v1 (seed 0) for lack of memory, after 1,155 of its 1,728 fights: four maps complete and 3 fights on Magannatha. The two missing maps, Magannatha and Ultralove, are played whole, with the same seed and so the same starts. The 3 fights that are then there twice count once: each start has one key (fight, map, place, side, seed), and the later record is taken.

**The limits** are those of `army/solo-8`, in its order, with these changes:

| | Against | Starts | Limit |
|---|---|---|---|
| *First of all:* the quick check | `army/solo-6` | 144 fights | as above |
| *Then* v1 and the four siege fights | as before | as before | as before |
| 5 Zealots + 2 Tempests, kept out | `army/solo-6` | 90 | trades at most 10 worse |
| Fast Zerglings from the side | `army/solo-6` | 75 | trades at most 10 worse. `army/solo-8` had -11.6 |
| Each fight that teaches not to siege, alone | `army/solo-6` | 90 | trades at most 10 worse. Before, only their average counted, and Immortals had -12.5 |
| Hellions against the four; Roaches | `army/careful` | 360; 180 | as before: 5 and 10. `army/solo-8` was near with -4.4 |

**Added after Orchestrator read and approved the plan** on 2026-12-28, before anything of it was played. The two guesses, "Ghosts twice" and "three times", are approved as guesses. If step 0 and the trial meet what is written, the lesson starts without further asking.

- *A second look for single fights, once.* There are about five limits on single fights with 90 starts each, where chance moves the trade by about 9. A model that is truly 3 worse would miss at least one of them about one time in four. So a single fight that misses its -10 is played on 90 new starts (fast Zerglings from the side: 75) and **judged on all of them together.** Never a third time. This holds only for the single fights without siege and the two kept-out ones, **not for the Ghosts, v1, the quick check or any other row.**
- *Adopted only if it is also no worse than `army/solo-7`, our best model, and better where it was taught:*

| Against `army/solo-7` | Starts | Limit |
|---|---|---|
| v1 | 3,456 | loses at most 2 points of wins |
| 20 Marines against 20 | 1,152 | loses at most 5 points of wins |
| Marauders, the five taught | 450 | lose at most 5 points of wins |
| Reapers; Ghosts | 810; 630 | lose at most 5 points of wins each |
| **The four siege fights** | 360 | **trades better, range above 0.** `army/solo-7` still has to play them |
| sharpy-v1, last | 432 | loses at most 5 points of wins and 5 of trade |

*What can go wrong:* more weight on not sieging may cost the siege itself. The four siege fights show it, and it has to keep half of the teacher's lead there. The new limits for single fights are 90 starts each, where chance moves the trade by about 9 points: a level model misses one of them now and then. That price is meant.

*Time, a guess:* 20 minutes for step 0, 10 for the trial, 40 to 60 for the lesson, 10 for the quick check, 90 for the tests in two or three containers, 50 for sharpy. The lesson itself stays under 2 hours and needs all of the memory.

### The second siege lesson: results of army/solo-9

Written on 2026-12-28 at 16:22. Trained 13:54 to 14:22, commit 0669dd2. Completed at 17:35. **Every limit is met. `army/solo-9` is adopted as our best model** (Orchestrator, 2026-12-28), and is the start and the reference from now on. `army/solo-7` and `army/solo-6` are kept. sharpy-v1 has no Siege Tanks and shows no gain, only that nothing was lost.

Differences with their 95% range, in points; "won" is `army/solo-9` and then the other. No second look was needed.

| | Against | Starts | Result | Limit | |
|---|---|---|---|---|---|
| Quick check of Ghosts and Reapers | `army/solo-6` | 144 fights | see above | three | met |
| Full test v1 | `army/careful` | 3,456 | wins -0.8 (-1.9 to 0.5), trade -1.4 (-2.2 to -0.5) | -2, -2 | met |
| the same | `army/solo-7` | 3,456 | wins +0.8 (-0.5 to 2.1) | -2 | met |
| The four siege fights | `army/solo-6` | 360 | won 60 and 27%; trade +42.3 (37.8 to 46.8), 74% of the teacher's lead | half of the lead | met |
| the same | `army/solo-7` | 360 | won 60 and 22%; trade +45.5 (40.6 to 50.3) | range above 0 | met |
| 26 Marines from the side, kept out | `army/solo-6` | 75 | trade +46.1 (38.0 to 53.8) | range above 0 | met |
| **Ghosts** | `army/solo-6` | 630 | won 76.5 and 76.0%: +0.5 (-3.0 to 4.0) | -5 | met |
| the same | `army/solo-7` | 630 | wins -0.2 (-4.4 to 4.3) | -5 | met |
| Reapers | `army/solo-6` | 810 | wins -0.2 (-4.3 to 3.6) | -5 | met |
| the same | `army/solo-7` | 810 | wins 0.0 (-3.5 to 3.5) | -5 | met |
| 20 Marines against 20 | `army/careful` | 1,152 | wins -1.5 (-4.2 to 1.2) | -5 | met |
| the same | `army/solo-7` | 1,152 | wins +3.4 (0.6 to 6.0) | -5 | met |
| Marauders, the five taught | `army/solo-7` | 450 | wins +4.4 (0.2 to 8.7) | -5 | met |
| Needs Stimpack | `army/careful` | 864 | wins -1.2 (-3.9 to 1.5) | -5 | met |
| Punishes Stimpack | `army/careful` | 864 | wins +0.3 (-2.9 to 3.6) | -5 | met |
| Cyclones | `army/careful` | 576 | wins +14.1 (9.7 to 18.4) | -5 | met |
| Hellions against the four | `army/careful` | 360 | wins -0.3 (-4.2 to 3.3) | -5 | met |
| Hellions against Roaches | `army/careful` | 180 | wins -1.7 (-10.6 to 6.7) | -10 | met |
| sharpy-v1, played by Viewer | `army/solo-7` | 432 | won 55.6 and 52.8%: +2.8 (-2.1 to 7.6), trade +1.8 (-1.1 to 4.8) | -5, -5 | met |
| the same | `army/careful` | 216 | won 59.3 and 54.2%: +5.1 (-1.5 to 11.7), trade +3.6 (-0.5 to 7.8) | -5, -5 | met |

**When it is wrong to siege,** trade against `army/solo-6`, limit -10 for each:

| 12 Marines + 3 Tanks against | | Starts | Trade | Sieges in | `army/solo-8` had |
|---|---|---|---|---|---|
| 5 Zealots with Charge (4 Marines + 3 Tanks) | taught | 90 | +29.1 (21.6 to 36.5) | 12% | +27.0, 38% |
| 8 Zealots with Charge | taught | 90 | +8.9 (4.4 to 13.6) | 29% | |
| 34 fast Zerglings from the front | taught | 90 | +13.1 (7.7 to 18.7) | 52% | |
| 4 Zealots + 2 Void Rays | taught | 90 | +4.6 (-2.4 to 11.7) | 11% | -1.7, 49% |
| 4 Zealots + 3 Immortals | taught | 90 | -1.7 (-9.6 to 6.3) | 31% | -12.5, 53% |
| Fast Zerglings from the side | kept out, but near to a taught one | 75 | +7.5 (2.2 to 12.8) | 57% | -11.6, 100% |
| **5 Zealots + 2 Tempests** | **kept out, the clean one** | 90 | +12.7 (1.1 to 24.2) | **99%** | |

- **Still not learned: *when* to siege.** In the only clean kept-out fight it sieges practically always, although step 0 showed that this is worse there by about 19. The limit is met because it trades better than `army/solo-6`, not because it judged right. What it learned are the fights that it was shown, and one much like them.
- *A small loss of trade in v1 against `army/careful` is real,* -1.4, within the limit. Against `army/solo-7` there is none.
- **Against Cyclones it is worse than `army/solo-7`:** wins -4.0 (-7.8 to -0.2), 72 and 76%, trade -5.1 (-7.8 to -2.3), 576 starts. The plan has no limit for that, so it decides nothing, but the loss is real.
- *That holding the Ghosts more firmly helped* is the likeliest reading, as their timing and their wins are both back. The lesson was changed in several places at once, so it is not shown which one did it.
- *Zerglings + Banelings, reported only:* trade +1.1 (-5.7 to 7.9).

## 21. Step C: healing and repair, first by rules

Written on 2026-12-27, before either rule played a fight. No training. After section 20.

### The rules

- **`heal`,** for Medivacs. *Whom:* the hurt ally within 8 with the most value to save, its price times the share of health that it misses. It counts twice while it is being shot at, 0.3 if it loses as much in a second as it has left, and 0.6 if the Medivac has to fly to it. *Leave* when the Medivac has less than half its health and an enemy could hit it. *Otherwise* stay 3 cells behind the middle of the group, seen from the enemy.
- **`repair`,** for SCVs beside other units. The same choice, but only machines that count more than the 100 of an SCV. Without a patient an SCV steps away from enemies that come near and stays behind the middle. SCVs among themselves fight as before.

The numbers 2, 0.3, 0.6 and 3 are first guesses. Two Medivacs never heal the same unit: one that is being healed is not offered to another.

### The measurement

- *Against the automatic version,* as in section 18, not against none: all other units play `step-back`, the Medivacs attack-move and heal by themselves as the game does, and SCVs repair by auto-cast while they attack-move. Our own Medivacs no longer do that once a rule or model plays, so the measurement has to give it back to them. This is said wherever such numbers are shown.
- *Fights,* sized as in section 20. Healing: 12 Marines + 3 Marauders + 2 Medivacs against Roaches, against Marines + Marauders, against Zealots + Stalkers; kept out, against Zerglings + Banelings. Repair: 4 Siege Tanks + 6 Marines + 6 SCVs against Marines, against Roaches; kept out, against Zerglings.
- *Where it may be wrong:* healing against 5 Immortals, which kill before it helps, and Zerglings, among which SCVs die.
- 24 starts each for the sizes, then 90 on three other maps. *Limits as in section 20:* at least 10 points more wins or 10 better trade than the automatic version, range above 0, the other not worse. If it does not gain, **the automatic version stays, and we say so.** Then our bot has to switch it on again, which is a question for Inputs.

### Healing from army/solo-9, plan for Orchestrator to read

Written on 2026-12-28 at 17:45, on request of Orchestrator, while the user decides what comes next. **Nothing of it is played before the user agrees.** It replaces the healing part of the measurement above; repair stays as it is. The new model would be `army/solo-10`.

**Who has to be beaten.** The user decided on 2026-12-27 that a rule must beat *the automatic version* by 10. That is still the measure, and a Medivac beside `army/solo-9` already has it: the game heals by itself for a model that was never taught to (`view.py`, `left`). Only its walking is untrained, and an order to move ends the healing at once. So the comparison is not with an army that does not heal.

#### 1. The measurement, no training

`research/siege_against.py`, fights 17 to 23. All units but the Medivacs are played by `army/solo-9`. The Medivacs by:

| Player | The Medivacs | Who heals |
|---|---|---|
| `heal` | choose the patient, leave when hurt, otherwise stay behind | the rule |
| `follow`, new | stay behind the others, leave when hurt | the game |
| `automatic` | attack-move | the game |
| `army/solo-9` alone | do what the model says, which has never seen one | the game |

- **`heal` has to beat the best of the others,** not only the worst.
- **A fifth player, `wait`, added on 2026-12-28 at 18:25** after 46 of 90 starts against 5 Immortals had been seen, where `heal` was 14 ahead of `follow`, and before any other fight was measured. I had written that `follow` differs from `heal` only by the choice of the patient. That was wrong: it goes on walking to its place, and each step ends the healing. `wait` does exactly what `heal` does, but where that names a patient it stands still and lets the game choose. It counts among the others, so it can only make the condition harder.
- *Fights,* ours with Stimpack and Combat Shield, as players have them with Medivacs. 12 Marines + 4 Marauders + 2 Medivacs against:

| | | |
|---|---|---|
| Roaches; Marines + Marauders; Zealots with Charge + Stalkers | may be taught | |
| 5 Immortals | may be taught | where it may be wrong: they kill before it helps |
| Zealots with Charge + 2 Colossi | kept out | hits many at once |
| Zerglings + Banelings | kept out | as in all lessons |
| *12 Marines + 3 Tanks + 2 Medivacs* against Roaches + Ravagers | kept out | another army of ours, and Medivacs beside Tanks that they can not heal |

- *Sizes first,* on Ley Lines, seed 260000, 24 starts: the enemy is scaled until `follow` wins 40 to 60%. Usable is 25 to 75%.
- *Sizes found,* 18:06 to 18:27, wins of `follow` on 24 starts: 17 Roaches 50%, 15 Marines + 5 Marauders 54%, 8 Zealots + 5 Stalkers 33%, 5 Immortals 42%; kept out: 32 Zerglings + 11 Banelings 71%, 6 Zealots + 2 Colossi 33%, beside Tanks 16 Roaches + 3 Ravagers 50%. All usable. Three are outside of 40 to 60%, as one unit more or less moves them by 40 points and more.
- *Then* Persephone, Pylon and Torches, seed 270000, 90 starts for each fight and player, hidden map.
- *A new Medivac has 50 energy, enough for about 200 health and 16 seconds.* That is one fight. In a long game it may have more, and then healing is worth more than we measure.

| Result, over the four fights that may be taught, each the same weight | What follows |
|---|---|
| `heal` trades at least 10 better, or wins at least 10 points more, than the best of the others, range above 0, the other of the two not worse | A lesson, as below |
| It does not | **No lesson in healing.** The best of the others stays: the game heals, and if `follow` is best, our Medivacs follow by a rule. Orchestrator and the user hear it |
| In a single fight it is at least 5 worse than the best other, range below 0 | That fight teaches *not* to, with the better one as teacher, if there is a lesson at all |

*What I expect:* that the game's own choice is not easy to beat by 10. It heals whoever is hurt near it, and with 200 health for each Medivac the choice of whom matters less than being there. If so, we know it after about an hour and without a lesson.

#### Result: no lesson in healing, but Medivacs have to stand still

Played on 2026-12-28 from 18:17 to 19:11, 3,150 fights, 90 starts for each fight and player, commits 5a14f4b and 6013c67 (these differ only by the player `wait`). `runs/army/heal`. **`heal` is 1.1 points of wins (-3.1 to 5.0) and 1.6 of trade (-1.1 to 4.3) ahead of `wait` over the four fights. 10 were asked for. There is no lesson in healing.**

| Wins | `heal` | `wait` | `automatic` | `follow` | `army/solo-9` alone |
|---|---|---|---|---|---|
| 17 Roaches | 42 | 38 | 31 | 32 | 13 |
| 15 Marines + 5 Marauders | 63 | **74** | 58 | 61 | 12 |
| 8 Zealots + 5 Stalkers | 77 | 71 | 81 | 21 | 7 |
| 5 Immortals | 57 | 51 | 22 | 48 | 19 |
| *Kept out:* 32 Zerglings + 11 Banelings | 82 | 77 | 81 | 57 | 41 |
| *Kept out:* 6 Zealots + 2 Colossi | 74 | 67 | 60 | 39 | 17 |
| *Kept out, beside Tanks:* 16 Roaches + 3 Ravagers | 58 | 48 | 44 | 44 | 27 |

- **Whom to heal is not worth a lesson. Where the Medivac is and that it stands still is worth very much.** `wait` against `army/solo-9` alone: +45.8 wins (40.8 to 50.8) in the four, +35.6 (28.9 to 41.9) in the three kept out. The model has never seen a Medivac and walks it about, and each step ends the healing.
- `wait` is also ahead of attack-moving Medivacs, the usual way, by 10.6 wins (5.3 to 15.8) and 14.4 of trade in the four, and by 1.9 (-4.1 to 7.8) in the three kept out, so not shown there.
- *Over all seven fights* `heal` is 4.0 wins (0.0 to 7.9) ahead of `wait`. So there may be a small gain, less than half of what was asked for.
- **Without the player that was added on the way the verdict would have been wrong:** against the three first ones `heal` was 11.7 wins and 15.2 of trade ahead, which would have started a lesson in choosing patients for a gain that comes from standing still.
- *What follows:* the game goes on healing. Our Medivacs play `wait`, for now by the rule, which our bot can have today. That the policy learns this standing still is part of the plan for mixed armies below.

*The two parts below are kept for the record and are not played.*

#### 2. The lesson, only if the rule is ahead

- **From `army/solo-9`,** 8 lessons, 160 fights each, 3 games, as the last one. `heal` teaches the Medivacs in the fights above that may be taught; it has no opinion on others, so all others stay as the model was. Weight 1; the trial shows how many heal orders there are, at least 300 in a full lesson.
- **The 45 fights of the last lesson stay in,** as they kept what is there: siege and when not to, Marauders, Reapers, Ghosts, Hellions, Stimpack. Siege is held by `army/solo-9` itself (`stay`), not taught again by the rule. With the 4 new ones there are 49.
- *Memory:* the last one had 4.0 GB free at the lowest. Four more fights of 18 units, of which a quarter of the decisions is kept, are few. The trial computes it as before.
- *First a trial,* thrown away. *Stop rule:* below 3 GB free, or after 75 minutes. One attempt.

#### 3. What the new model has to meet

In this order, and the first miss stops all:

| | Against | Starts | Limit |
|---|---|---|---|
| *Quick check* of Ghosts and Reapers | `army/solo-9` | 144 fights | the same three: -7, +2, -7 |
| Healing, the four taught fights | `army/solo-9` with the best of the other Medivacs | 360 | keeps at least half of the rule's lead, range above 0 |
| Healing, each of the three kept out | the same | 90 | trades at most 10 worse |
| **The four siege fights** | `army/solo-9` | 360 | trades at most 5 worse |
| The five fights against siege, and fast Zerglings from the side | `army/solo-9` | 525 | trades at most 5 worse on average, each at most 10 |
| **Cyclones** | `army/solo-9` | 576 | loses at most 4 points of wins |
| Ghosts; Reapers | `army/solo-9` | 630; 810 | lose at most 5 points of wins each |
| v1 | `army/careful` and `army/solo-9` | 3,456 | loses at most 2 points of wins, against careful also 2 of trade |
| 20 Marines; five Marauder fights; needs and punishes Stimpack; Hellions | `army/solo-9` | as before | lose at most 5 points of wins each, Hellions against Roaches 10 |
| sharpy-v1, last | `army/solo-9` | 432 | at most 5 and 5 |

- *Cyclones have a limit of their own,* as the last lesson cost 4 points against `army/solo-7` and no row said so. A second 4 is not allowed to pass unseen: the difference to `army/solo-7` is reported beside it. By chance alone a level model misses this limit about once in 40 times.
- *v1 is near its limit already:* `army/solo-9` is at -1.4 of trade against `army/careful`, with -2 allowed. The lesson may cost 0.6 more. If that is thought too narrow, it has to be said **before** the lesson.
- *A second look,* once and on new starts, as in the last plan: only for the single fights among the kept-out and those against siege.
- **The Tempests are played again and reported,** without a limit beyond the one above for all: the lesson does not teach when to siege, so 99% is expected to stay.

*Time:* sizes 20 minutes, measurement about 60 in one place. If there is a lesson: 5 for the trial, 30 for the lesson, 5 for the quick check, about 2 hours for the tests in two places, 60 for sharpy, going by the last time.

*Not in it:* boost, pickup and drop (section 22), each only after healing.

### Mixed armies with army/solo-9, plan for Orchestrator to read

Written on 2026-12-28 at 19:20. The user agreed to mixed armies if healing misses its limit. It carries out step D of section 18, with what is known since. **Nothing of it is played before Orchestrator has read it.** The new model would be `army/solo-10`.

**The question:** in armies as they are played, does each unit do its part, or does somebody get in the way of the others? And if so, who? `army/solo-9` learned Marines, Marauders and Tanks mostly one kind or two at a time.

#### 1. The measurement, no training, about 80 minutes

*Medivacs play `wait` everywhere,* so that their untrained walking does not hide all else. Each player changes one part of the army:

| Player | Marines and Marauders | Tanks |
|---|---|---|
| **`army/solo-9`** | model | model |
| Tanks by the rule | model | `step-back-siege` |
| Infantry by `army/careful` | `army/careful` | model |
| Infantry by `step-back` | `step-back` | model |
| All attack-move, the reference | attack-move | attack-move, unsieged |

| | Ours, with Stimpack and Combat Shield | May be taught | Kept out |
|---|---|---|---|
| 1 | 12 Marines, 3 Tanks, 2 Medivacs | Roaches + Ravagers; Marines + Tanks + 2 Medivacs | Zerglings + Banelings |
| 2 | 12 Marines, 4 Marauders, 2 Medivacs | Zealots + Stalkers + 1 Colossus; Zerglings + 3 Queens | Zealots + Stalkers + 1 Immortal |
| 3 | 10 Marines, 3 Marauders, 2 Tanks, 2 Medivacs | none, a whole mix kept out | Stalkers + 1 Colossus; Zerglings + Banelings |
| 4 | *Twice as large:* 20 Marines, 6 Marauders, 3 Tanks, 4 Medivacs | none | Zealots + Stalkers + Immortals + Colossi |

- *Why these:* the first two are the armies of most real games, and the lots of section 18 stay as drawn. The fourth is new. Real battles are larger than ours, a unit sees 8 enemies and 4 allies only, and nobody has looked if that still works with 33 units.
- *Enemies* have their usual upgrades: Charge, speed of Zerglings, Stimpack and Combat Shield. Hidden map, a second player.
- *Sizes* as for healing, on Ley Lines, seed 280000, so that `army/solo-9` wins 40 to 60%, usable 25 to 75%. *Then* 90 starts on Persephone, Pylon and Torches, seed 290000.

| Result, over the four fights that may be taught, each the same weight | What follows |
|---|---|
| A: another player is ahead of `army/solo-9` by at least 10 wins or 10 of trade, range above 0, the other not worse | That part of the army gets this teacher in the lesson, in these fights |
| B: nobody is | The infantry and the Tanks work together as they are. The lesson, if any, is about Medivacs alone |
| C: in the large battle `army/solo-9` is behind a player that it beats in the small ones, range above 0 | Orchestrator hears it: then size is the next thing to work on, and not another mix |

*Several are ahead for the same part:* the one with the better trade teaches.

**The sizes, 2026-12-28, fixed before the measurement.** `army/solo-9` with `wait`, 24 fights for each size on Ley Lines, seeds 280000 to 284000:

| Fight | Enemy | Won | Also tried |
|---|---|---|---|
| 23 | 16 Roaches, 3 Ravagers | 71% | 17 + 4: 17%, 18 + 4: 25% |
| 24 | 16 Marines, 3 Tanks, 2 Medivacs | 58% | 14 Marines: 67% |
| 25, kept out | 34 Zerglings, 12 Banelings | 58% | 38 + 13: 17% |
| 26 | 6 Zealots, 4 Stalkers, 1 Colossus | 58% | |
| 27 | 42 Zerglings, 5 Queens | 58% | 36 + 4: 100%, 48 + 6: 21% |
| 28, kept out | 7 Zealots, 5 Stalkers, 1 Immortal | 62% | 6 + 4 + 1: 100%, 9 + 6 + 1: 0% |
| 29, kept out | 12 Stalkers, 1 Colossus | 46% | 10 + 1: 96%, 12 + 2: 0% |
| 30, kept out | 38 Zerglings, 12 Banelings | 54% | 30 + 10: 96% |
| 31, the large battle | 9 Zealots, 7 Stalkers, 2 Immortals, 2 Colossi | 58% | **10 + 8 + 2 + 2, the first size: 33%** |

- *Few units decide a lot:* two Stalkers more turn 96% into 46%. With 24 fights a share is only known to about 20, so 58% and 46% are the same for us.
- *The large battle was too hard at its first size,* as was fight 25, while most others were too easy. That may be a first sign of row C, or only a bad guess of mine. The other players on the same starts will tell.
- *In the large battle `army/careful` commanding all, with `wait`, is one more player,* as Orchestrator asked.

**Result, 2026-12-28, 21:26: row B. The lesson is about the Medivacs alone, and size is not the weak spot.** 3,870 fights, `runs/army/mix/measure-*.jsonl`. Medivacs play `wait` everywhere. First `army/solo-9`, then how far each player is ahead of it, in wins and trade:

| Fight | `army/solo-9` | Tanks by the rule | Infantry by `careful` | Infantry by `step-back` | All attack-move |
|---|---|---|---|---|---|
| 23 Roaches, Ravagers | 57%, +48 | **+21, +21** | -1, -1 | -31, -42 | -56, -64 |
| 24 Marines, Tanks, Medivacs | 68%, +26 | +3, +6 | -6, -7 | +11, +11 | -57, -55 |
| 26 Zealots, Stalkers, Colossus | 74%, +53 | no Tanks | -1, -4 | -74, -83 | -74, -88 |
| 27 Zerglings, Queens | 57%, +43 | no Tanks | -13, -6 | -49, -62 | -57, -62 |
| 25, kept out: Zerglings, Banelings | 52%, +21 | **-16, -11** | +9, 0 | -36, -20 | -50, -34 |
| 28, kept out: Zealots, Stalkers, Immortal | 42%, +31 | no Tanks | +3, 0 | -40, -74 | -41, -56 |
| 29, kept out: Stalkers, Colossus | 52%, +60 | **+24, +22** | -1, -3 | -11, -15 | -47, -50 |
| 30, kept out: Zerglings, Banelings | 52%, +21 | **-18, -10** | -2, -2 | -49, -31 | -51, -36 |
| **31, the large battle** | 68%, +39 | **+14, +17** | -4, -4 | -42, -39 | -66, -61 |

| Over the four that may be taught | Wins | Trade |
|---|---|---|
| Tanks by the rule, counted as 0 where there are none | +6.1 (+2.5 to +9.7) | +6.8 (+4.3 to +9.3) |
| *The same over the two with Tanks only* | *+12.2 (+5.0 to +19.4)* | *+13.5 (+8.6 to +18.5)* |
| Infantry by `careful` | -5.3 (-10.8 to +0.3) | -4.4 (-8.6 to -0.2) |
| Infantry by `step-back` | -35.8 (-41.1 to -30.6) | -43.8 (-48.0 to -39.6) |

- **A gap in my plan.** It says "over the four fights" and forgot that two have no Tanks. As written the rule for Tanks misses 10; over the two with Tanks it would pass. That second reading was made after the numbers were known, so the plan is taken as written.
- *There is also a reason in the numbers not to teach it as it is:* against Zerglings with Banelings, both kept out, the Tanks by the rule cost 16 to 18 wins. Over all five small fights with Tanks it is only +3.1 wins (-2.0 to +8.2) and +5.7 of trade (+2.5 to +8.8) ahead.
- **What it says about Tanks:** `army/solo-9` is 14 to 24 wins behind against Roaches, Stalkers and the large Protoss army, and about 17 ahead against fast swarms. That points to *when* to siege, what it did not learn last time either, but nobody has looked at the fights themselves. The next thing for Tanks is a rule that has both, tried first without a lesson, on sizes and seeds not used here.
- **The infantry is fine as it is.** Neither other player is ahead over the four. `step-back` leads against Marines with Tanks (+11), one fight of nine, so that is a hint and no more.
- **Row C is not met.** In the large battle nobody is ahead that `army/solo-9` beats in the small ones: the rule for Tanks is ahead there, but not behind in the small ones.
- *The large battle, as Orchestrator asked:* `army/solo-9` wins 68% with a trade of +39; `army/careful` commanding all but the Medivacs 61%, +34 (-6.7 wins, -20 to +7, not told apart); attack-move 2%, -22.

**The lesson as it will be played, fixed before the trial:** everything of the last lesson as it was, its 45 fights, teachers and weights, and the six fights with Medivacs, where `medivacs-wait` teaches with weight 5, as two units in each are only about one decision in 70. Their other units are held as `army/solo-9` plays them.

#### 2. The lesson

**There is one thing to teach already: Medivacs that stay behind and stand still.** The lead is measured, +45.8 wins. The rule could go on doing it, but the user wants one policy for all units. It is also cheap: two units in each fight, no new ability, and the game goes on healing.

- From `army/solo-9`, 8 lessons, 160 fights each, 3 games. The 45 fights of the last lesson stay in as they were. New: the four fights of mixes 1 and 2, and two of the healing fights, 17 Roaches and 5 Immortals. In all six `wait` teaches the Medivacs, and whoever won in part A teaches its part; all others stay as they were.
- **To be built first, by me, small:** `wait` as a rule in `lessons.py`, for Medivacs only. And in lessons the game must heal: `army_env.py` now switches automatic healing off, as it does for every ability, so Medivacs would be taught to stand still in fights where nobody is healed. Both with tests.
- *Trial, stop rule and memory* as in the last lesson: thrown away; below 3 GB free or after 75 minutes; one attempt.

#### 3. What the new model has to meet

The first miss stops all. The Medivacs are now played by the model itself.

| | Against | Starts | Limit |
|---|---|---|---|
| *Quick check* of Ghosts and Reapers | `army/solo-9` | 144 fights | -7, +2, -7 |
| **Medivacs:** the four taught mixes and two healing fights | `army/solo-9` alone | 540 | at least half of the lead of `wait`, range above 0 |
| Kept out: 6 Zealots + 2 Colossi, Zerglings + Banelings, and those of mixes 1 to 3 | `army/solo-9` with `wait` | 90 each | trades at most 10 worse, each |
| What part A taught, if anything | `army/solo-9` with `wait` | 360 | at least half of that teacher's lead, range above 0 |
| The large battle | `army/solo-9` with `wait` | 90 | reported |
| *Then* all rows of the healing plan from "the four siege fights" on | `army/solo-9`, v1 also `army/careful` | as there | as there, with Cyclones at most 4 and v1 at most 2 |

- *A second look* once, only for single kept-out fights and those against siege.
- *Tempests* are reported, as before. Whether to siege in a mix is not taught here. If the Tanks by the rule win part A, the five fights against siege stay in with weight 3.

*What I expect:* that the Medivacs are learned, and that Tanks by the rule are not far ahead, as they were taught by it. About the infantry and the large battle I have no expectation.

*Time, going by the last ones:* sizes 25 minutes, measurement 55 in two places, building 20, trial and lesson 35, tests 2.5 hours, sharpy 60. *Not in it:* Widow Mines, Ghost abilities, repair, pickup. They come mix by mix after this one.

**The lesson and its result, 2026-12-28: `army/solo-10` is not adopted, `army/solo-9` stays the best model.** Lesson from 21:36 to 22:03, 1.15 million decisions, lowest free memory 3.4 GB. Tests stopped at the first miss, as planned; only the rows that had begun were finished.

| | Against | Starts | Result, wins and trade | Limit | |
|---|---|---|---|---|---|
| Ghosts and Reapers, quick check | `army/solo-9` | 144 fights | +1.4, -3.7, -0.6 | -7, +2, -7 | met |
| Medivacs, the four taught mixes and two healing fights | `army/solo-9` alone | 540 | +32.2 (+27.4 to +36.9), +31.4 (+27.9 to +34.7) | half of the lead of `wait`: has 0.81 of the wins, 0.78 of the trade | met |
| *The same against the rule* | `army/solo-9` with `wait` | 540 | -7.6 (-12.0 to -3.1), -9.0 (-12.1 to -5.9) | none | |
| Kept out: 32 Zerglings, 11 Banelings | the same | 90 | -3.3, -1.6 | trade -10 | met |
| Kept out: 6 Zealots, 2 Colossi | the same | 90 | -5.6, -6.3 | -10 | met |
| Kept out: Zerglings, Banelings | `army/solo-9` with `wait` | 90 | -2.2, -2.9 | trade -10 | met |
| Kept out: Zealots, Stalkers, Immortal | the same | 90 | +5.6, -6.2 | -10 | met |
| **Kept out: 12 Stalkers, 1 Colossus** | the same | 180 | **-18.9 (-27.2 to -10.6), -18.8 (-25.8 to -11.7)** | -10 | **missed** |
| Kept out, all four kinds: Zerglings, Banelings | the same | 90 | -14.4, -6.3 | -10 | met |
| The large battle | the same | 90 | -3.3, -5.4 | reported | |

- *The second look made it clearer, not better:* 40 and 63% won on the 90 new starts, 38 and 52% on the first.
- **It did learn Medivacs:** alone it is far better than `army/solo-9` alone. But `army/solo-9` with the rule `wait` is better still, and the bot can have that today.
- Not played: siege, against siege, Cyclones, v1 and all other rows. Nothing is known about them.

#### 4. Why does army/solo-10 lose against 12 Stalkers + 1 Colossus? Causes written before looking

*Written on 2026-12-28 at about 22:40, after the first 90 starts (won 38 and 52%, trade -17.7) and before any replay or decision was looked at.* In the taught fight with a Colossus, against Zealots and Stalkers, it is also behind `army/solo-9` with `wait`: -17.8 wins, trade -25.1. So the two may have one cause.

| | Possible cause | What would show it |
|---|---|---|
| 1 | **The Medivacs do not leave in time.** Stalkers shoot at air. The rule leaves when hurt and in reach, which is a rare moment, and the model copies only 84% of all decisions | Medivacs die earlier and more often than with `wait`; the decisions that differ are those of hurt Medivacs. With `wait` for its Medivacs, `army/solo-10` is level |
| 2 | **The Medivacs do not stand still, or not near enough,** so that the game heals less | They live as long, but fewer decisions stand beside somebody hurt; less health is healed |
| 3 | **The Marines and Marauders changed,** though they were held | `army/solo-10` with `wait` is still behind; with the infantry of `army/solo-9` it is not |
| 4 | **The Tanks changed:** they siege less or later against few strong enemies | As 3, but it goes away with the Tanks of `army/solo-9`. It can not explain the taught fight, which has no Tanks |
| 5 | **Chance,** with the worst of eleven fights looked at | The second look says so |

*How:* first the decisions, in fights that are played again on the same starts: Medivacs, infantry and Tanks of `army/solo-10` against what `army/solo-9` and the rule would do in the same situation. Then, for the parts, 90 starts for each exchange, on the 90 of the first look and the 90 of the second. **What I expect:** cause 1.

**The first test of the study decides more, written on 2026-12-28 at 23:05, before it is played.** The user agreed, through Orchestrator: if it succeeds, `army/solo-9` becomes a frozen base, and units that need it get a specialist of their own, first the raid lesson. If it misses, one shared model stays for the moment, and the user decides again with the row of `army/solo-10` with `wait` beside it.

*Played:* 12 Stalkers + 1 Colossus against 10 Marines, 3 Marauders, 2 Tanks and 2 Medivacs, hidden map, on the 180 starts of the two looks above (seeds 290000 and 291000).

| Player | Medivacs | All others |
|---|---|---|
| **The test** | `army/solo-10` | `army/solo-9` |
| Reference, played already | `wait` | `army/solo-9` |
| Reference, played already | `army/solo-10` | `army/solo-10` |
| Beside it, no limit: causes 3 and 4 | `wait` | `army/solo-10` |

**Success needs both:** (1) it trades at most 10 worse than `army/solo-9` with `wait`, on the mean; (2) it trades better than `army/solo-10` playing all, range above 0.

*Beside it, without a limit:* the two new players in the taught fight with a Colossus, 6 Zealots + 4 Stalkers + 1 Colossus, on its 90 starts.

- **These starts were seen before,** but only with other players, and the first limit is the old one that `army/solo-10` missed. The first 90 are also the ones on which this fight was picked as the worst of eleven, which makes the second condition a little easier there. So both conditions are also reported for the second 90 alone, without a limit.
- *What a success says:* the lesson harmed the other units, and freezing them avoids that harm. It is one fight and one lesson.
- *What a miss says, and what not:* that the Medivacs of `army/solo-10` play badly themselves. **It would not speak against a frozen base,** as nothing can harm units that do not learn. A miss with `army/solo-10` + `wait` level with `army/solo-9` + `wait` would mean exactly this. Agreed with Orchestrator before the first fight.

**Result of the test, 2026-12-28, 23:33: it missed, both conditions.** `runs/army/solo10-tests/parts-*.jsonl`. Counted by me and by Orchestrator, with the same result.

| 12 Stalkers + 1 Colossus, 180 starts | Wins | Trade | |
|---|---|---|---|
| (1) Medivacs of `army/solo-10`, rest `army/solo-9`, against `army/solo-9` with `wait` | -10.0 (-18.9 to -1.1) | -12.8 (-19.8 to -5.5) | limit -10: **missed** |
| (2) the same against `army/solo-10` playing all | +8.9 (+1.1 to +17.2) | +6.1 (-1.0 to +13.3) | range above 0: **missed** |
| *Beside it:* `army/solo-10` with `wait` against `army/solo-9` with `wait` | +0.6 (-8.3 to +10.0) | -1.6 (-8.2 to +5.1) | |
| `army/solo-10` with `wait` against `army/solo-10` playing all | +19.4 (+11.1 to +27.8) | +17.2 (+10.2 to +24.0) | |

*The second 90 alone, no limit:* (1) trade -15.4 (-25.3 to -5.5), (2) +4.6 (-4.0 to +13.6), and with `wait` -4.7 (-14.1 to +4.7).

| The taught fight: 6 Zealots + 4 Stalkers + 1 Colossus, 90 starts, no limit | Wins | Trade |
|---|---|---|
| (1) | -20.0 (-32.2 to -7.8) | -28.8 (-38.1 to -19.6) |
| (2) | -2.2 (-14.4 to +10.0) | -3.6 (-12.9 to +5.4) |
| `army/solo-10` with `wait` against `army/solo-9` with `wait` | -4.4 (-15.6 to +6.7) | -6.4 (-14.9 to +2.0) |
| `army/solo-10` with `wait` against `army/solo-10` playing all | +13.3 (+2.2 to +24.4) | +18.7 (+9.3 to +27.9) |

**So the loss is in the Medivacs, and there is no clear sign that the lesson harmed the others.** A harm of up to about 8, or 15 in the taught fight, can not be excluded. By itself this speaks neither for nor against a frozen base. The user decides.

**The causes:**

| | | |
|---|---|---|
| 1 | They leave too late, *my guess* | **No.** Hurt and in reach were 7 of 19,472 decisions, and 1.99 of 2 survive |
| 2 | They do not stand near enough | **It fits.** See below |
| 3 | The infantry changed | No clear sign. It decides as `army/solo-9` would in 91% |
| 4 | The Tanks changed | They did: 69% as `army/solo-9` would, mostly another target. It costs nothing that can be seen here |
| 5 | Chance | No, the second look and the taught fight say the same |

| `army/solo-9` plays all others, 90 starts each | Medivacs by `wait` | by `army/solo-10` |
|---|---|---|
| From the middle of the group, mean | 2.4 | 3.2 |
| One decision in ten is farther than | 3.7 | 6.6 |
| Somebody to treat is near | 56% | 47% |

- **What it did not learn is to follow.** With somebody hurt near it does what the rule does in 99%, which is to stand still. With nobody to treat, only in 41%: it stands still in 75%, the rule in 47%, and otherwise walks behind the group.
- *Why the lesson did not show it:* it reported 84% the same, but most of these decisions are to stand still, which is easy. **For any later lesson: report how often it is right where the rule moves, on its own.**
- *Not proven:* that the distance costs the fights. The two go together, and nobody has changed only the distance.
- *If Medivacs are taught again,* the decisions in which the rule walks should count more. That is an idea for a plan, not a plan.

## 22. Step C: boost, pickup and drop, first by rules

Written on 2026-12-27, before any of them played a fight. No training. In this order, after sections 20 and 21: Marines + Siege Tanks, healing, repair, boost, pickup.

- **`boost`:** to reach a patient more than 4 away, or to leave when the Medivac is hurt and can be hit, or has somebody inside and an enemy within 8.
- **`carry`:** lift out an ally within 4 that has less than 40% of its health and is losing it, the one worth most. Not when the Medivac itself is hurt and can be hit. Then away from all enemies, and let everyone out once none is within 8, or when there is no way left. Healing goes on from there by `heal`.
- *First guesses:* 4, 40% and 8. *What the rule cannot know:* if the weapon of the one inside is ready, and how many enemies can shoot at air beyond the nearest eight. *A known risk:* everyone inside dies with the Medivac.
- *Measured in steps,* so that each shows its own gain: `step-back-heal`, then with `boost`, then with `carry` (`step-back-boost`, `step-back-carry`, `step-back-medivac` for all). Each is compared with the one before it, not with the automatic version. The fights are those of healing in section 21.
- *Where it may be wrong:* picking up against enemies that shoot at air (Marines, Stalkers); each unit inside is also one that does not shoot. Against Roaches and Zealots, which cannot reach the Medivac, it should gain most.
- *Limits as in section 20.* Two changes with nothing gained and it waits.

## 23. Step C: Widow Mines, Snipe and EMP, first by rules

Written on 2026-12-27, before any of them played a fight. No training. Last in step C, after pickup.

- **`mine`:** burrow when an enemy is within 13. Burrowing takes 53 frames, in which most units walk about 8, so it is ready when he is within 5. In practice that is when the first enemy is seen. Shoot at the enemy where most value dies in the circle, less what our own there lose. Come up when nobody is within 15. The game also shoots by itself, which the rule can not stop: friends beside the target are hurt then.
- **`ghost`:** EMP where it takes at least 150 shields in all, otherwise Snipe the living enemy of which its 130 damage destroys the most value, at least 75. Snipe only if the Ghost lost no health in the last second and no enemy has it in reach, as being hurt ends it.
- *First guesses:* 13, 15, 150 and 75. (The first version said 9 and 11, from a time of 28 frames that Inputs corrected on the same day, before any fight.) A new Ghost has 75 energy, enough for one of the two.
- *Fights with Mines:* Marines + Marauders + Mines, as in step D. **At least half of them have an Overseer with the enemy,** so that they do not flatter us: without a detector, nobody shoots at a burrowed Mine. Both kinds are reported apart, and the ones with an Overseer decide. No Observers or Dark Templar as enemies, as the game refuses our orders to them.
- *Fights with Ghosts:* Ghosts + Marines against High Templars + Zealots, Stalkers + Zealots (EMP), Hydralisks + Zerglings and Ultralisks (Snipe).
- *Where they may be wrong:* Mines beside our own Marines against Zerglings; Snipe against many cheap enemies, where a Ghost shoots nobody for two seconds.
- *Limits as in section 20.*

## 24. Nobody goes to an enemy that cannot be seen

Written on 2026-12-27, before any fight of it. No training. Found by the Viewer's session: with hidden enemies, `army/steady` against itself ended by time on Pylon in 12 of 12 fights and on Ley Lines in 6 of 12, both armies about 20 apart.

- *Why, from the code:* the view allows attack-move only when an enemy is known. All our rules say attack-move when they have nobody to shoot, so without a known enemy they say something impossible and the unit stands still. A test shows it for `step-back`. Lessons drop such decisions, so no lesson ever taught what to do then. *Not shown yet:* that this is also why the model stands still.
- *Why no measurement showed it:* all scripts attack-move, so the enemy always came to us.
- *New opponent `wait`:* it stands still until one of ours is within 10 or one of its own is hurt, then it attack-moves.
- *New rule `advance`:* without any known enemy, attack-move to the place of the mission, which is where enemies were last seen or started. `step-back-advance` is `step-back` with it. `step-back` itself stays as it is, so that its measurements stay valid.
- *Part 1, hidden enemies, against `wait`:* `attack-move` as control, `step-back`, `step-back-advance`, `army/steady`, `army/careful`, `army/stim`. Fights "20 Marine vs 20 Marine" and "16 Marine vs 8 Zealot", on Ley Lines, Pylon and Torches, open ground, chokes and ramps, 36 same starts each. Shown: wins, trade, fights in which nobody met, and the share of our units that ever see an enemy. A fight stops after one minute if none of ours has seen an enemy by then. `research/wait_probe.py`.
- *A switch, off by default:* `army_test.py --advance` sends each unit of a model to the place of the mission while no enemy is known, whatever the model says. An enemy out of sight counts as known for the 5 seconds that the view remembers it, so nobody runs back in after a moment of lost sight. After these 5 seconds he does go back, to where the enemy was last seen. `steady`, `careful` and `stim` play part 1 with it too. It shows how much of the loss is only this.
- *Part 2, against `attack-move`:* `step-back`, `step-back-advance`, `careful` and `careful` with the switch, the same starts. To see that going there does no harm. The switch is harmless if it trades at most 5 worse (lower end of the range).
- *Known without the game* (Inputs, `research/no_enemy_known.py`): `marksman`, `steady`, `stim` and `careful` give "attack-move to the place" 0% and take single steps, mostly in the same two directions wherever the place is. Allowing attack-move without an enemy would not help, as they would not choose it. So the way is to use the action that exists, not to change what is allowed.
- *At the place, and still nobody:* the unit stands there. Where to look next is up to the commander, who gives the next mission. That is not solved here.
- *Part 3, the cause:* what is chosen while no enemy is known, if moves lead towards the mission, and what the inputs of the mission and the time say then. `steady` and `careful` with the whole map visible. And since which model it happens: the older ones on Pylon, 24 starts.
- *Is the test itself right?* `attack-move` has to meet the enemy in at least 95% of its fights, and no waiting unit may walk more than 1 before anybody meets. Otherwise the test is repaired first.
- *A policy passes* if at most 5% of its fights end without meeting, or by time, and at least 90% of its units ever see an enemy, or as many as with `attack-move` if that is less.
- *The rule is good enough as a teacher* if it passes, and trades against `attack-move` at most 5 worse than `step-back` (lower end of the range). If not, it is changed once and measured again on other seeds. If a model fails and the rule is good enough, a lesson is proposed to the user together with step B.
- **Results of parts 1 and 2** (2026-12-27, code a369824, 72 same starts each):

  | Against `wait` | Wins | Trade | Nobody met | Units that ever see an enemy |
  |---|---|---|---|---|
  | `attack-move`, the control | 24% | -19 | 0% | 99% |
  | `step-back` | 0% | 0 | 100% | 0% |
  | `step-back-advance` | 76% | +26 | 0% | 99% |
  | `steady` | 12% | +8 | 82% | 18% |
  | `careful` | 12% | +6 | 82% | 18% |
  | `steady` with the switch | 74% | +34 | 0% | 99% |
  | `careful` with the switch | 79% | +36 | 0% | 99% |
  | `stim` | 14% | +6 | 82% | 18% |
  | `stim` with the switch | 72% | +31 | 0% | 99% |
  | `steady`, sees the whole map | 81% | +35 | 0% | 99% |
  | `careful`, sees the whole map | 76% | +33 | 0% | 99% |

  The test is right: the control always meets the enemy, and no waiting unit walked. `steady`, `careful` and `step-back` fail. Both models fight as well with the switch as when they see everything (`careful` +2.8 wins, -5.6 to 11.1), so this step is all that is missing. While they know nobody they only take single steps, on average neither towards the mission nor away from it.
  Against `attack-move`: `step-back-advance` trades 1.8 less than `step-back` (-10.3 to 6.7), `careful` with the switch 4.2 less than without (-11.3 to 2.4). **By the limit, harmless is not shown.** That was to be expected: with 72 starts the range is about 8 to each side, so even an equal rule would have missed it. My mistake in the plan.
- **Part 3, since when** (Pylon, 48 fights each, hidden enemies, against `wait`; in the order of the runs):

  | Model | Trained with hidden enemies | Nobody met | Wins |
  |---|---|---|---|
  | `first` | no | 33% | 6% |
  | `third` | no | 48% | 23% |
  | `fourth` | no | 21% | 54% |
  | `fifth` | yes, the first | 67% | 21% |
  | `sixth` | yes | 81% | 15% |
  | `aimed` | yes | 81% | 10% |
  | `seventh` | yes | 83% | 8% |
  | `marksman` | yes | 85% | 8% |

  No model was ever good at it. The largest step for the worse is from `fourth` to `fifth`, which learned on from it with hidden enemies. That fits the cause: in every training the enemy came by itself, so with nobody in sight waiting was as good as going, or better. Two models that differ in one training do not prove it. `first` is the only one that chose to attack the place, in half of its decisions.
- *Repeated, written before it was played:* part 2 with the same four players and the same limits, 432 starts each, other seeds (80000). The rule is not changed. Only these fights count, and there is no third try. If the limit is missed again, the switch and the rule are used only where the enemy may wait, and the user sees the cost.
- **Result: the limit is missed, going there has a cost** (432 same starts each; the script broke after the first map as a replay got too large, and the other two were played with the same settings). Against `attack-move`, with going there less without:

  | | Wins | Trade |
  |---|---|---|
  | `step-back` | -6.7 (-11.1 to -2.3) | -5.6 (-8.7 to -2.5) |
  | `careful` | -6.0 (-10.0 to -2.1) | -6.3 (-9.0 to -3.7) |
  | `careful`, 20 Marines against 20 | -12.0 (-19.5 to -4.6) | -13.1 (-17.8 to -8.5) |
  | `careful`, 16 Marines against 8 Zealots | 0.0 | +0.5 (-1.4 to 2.5) |

  The same on all three maps. So as written: no third try, and it is used only where the enemy may wait. In numbers for `careful`: against one who waits it gains 29.8 in trade, against one who comes it loses 6.3. It pays if more than about one enemy in six waits (6.3 of 36.1), as far as these two fights speak for others.
  *Proposal:* go when the mission is to attack, stand and wait when it is to defend. The commander decides that, and the input for it exists. All our tests so far say "attack".
- *Standing before an empty place* (written before it was counted). Inputs found, without the game: for the 5 seconds that an enemy out of sight is remembered, `steady` and `careful` keep 6 to 7 away from his old place, even when they see that nobody is there. Counted in 72 fights each against `attack-move` and against `wait`: the share of a unit's decisions in which it only remembers enemies and the place of the nearest is well inside its sight (7 from edge to edge; one who just stepped out of sight is at the edge of it). *Rule changed by Orchestrator after the check for harm and before this count:* Inputs builds "forget whom we see gone" only if in at least 10% of the fights against `attack-move` half or more of our living units do so for 2 seconds or longer in all (32 frames, as the view counts seconds). It said before: if it is more than 5% of the decisions, or if the check for harm fails. The reason: the harm is in 20 Marines against 20 and not against Zealots, which does not point to remembered enemies. Such fights flatter: these enemies never slip away, as real ones do.
  **Result: not built.** Against `attack-move`, half or more of the units stood before an empty place for 2 seconds in 1 of 72 fights with `steady`, 1 of 72 with `careful` and none with the switch. The limit was 10%. As shares of all decisions: 0.7%, 0.4% and 0.
- *What the loss is, if there is one* (written before it was looked at, after step A). Either whoever attacks gives up a defender's advantage, or our units arrive one after the other. Counted at the first shot that hurts, 20 Marines against 20, the starts of the check for harm: how deep our army is along the way to the enemy, and which share of it is near enough to shoot, against the same for the enemy. If with the switch we are at least a quarter deeper than without it, or a smaller share of ours than of theirs can shoot, going together is tried as a rule: nobody walks on who is more than 3 ahead of the middle of the group. Otherwise it is the price of attacking.
  *A first look, by the way, from the 36 starts of the count above, not the planned ones:* `careful` stands 1.01 deep without the switch and 1.29 with it, 28% deeper, and 20% against 16% of its units can shoot. The enemy who comes is just as deep (1.29) and as many of his can shoot (16%). So with the switch both sides are alike, and without it we have the better line. Both explanations are part of it. The planned starts decide.
  **Result: the price of attacking** (216 starts, `careful`). With the switch our army is 20% deeper at the first shot (16 to 24; the limit was 25), 1.22 against 1.02, and 17% of it can shoot, as many as of the enemy's (17%). Without it 20% of ours and 16% of theirs can. So nobody arrives one after the other more than the enemy does; we only give up the line that whoever stands has. Going as a group is not tried now.
- *It does not enter step B by itself.* That waits for the user's yes as it was written.
