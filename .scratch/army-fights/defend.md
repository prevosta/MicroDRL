# Fights in which we defend

Status: proposal by Inputs, 2026-12-27, asked for by Orchestrator. Agreed with Curriculum on the same day.

**Decided by Orchestrator on the same day:** the enemy who lures comes in a second step, once a model listens to its mission. Until then half of the fights are
against one who comes and half against one who stays away, counted apart. Steps 1 and 2 of the order below may be done; 3 and 4 wait for the result of 2.

**Built, off by default:** `Game.stage(..., defends=True, limit=1344)`, "held" in the result, and the mission for every `ModelPolicy`. *Not yet:* in trainings
(`army_env.py`) and as the name of a fight.

**Why.** Without a known enemy, a unit should go if it attacks and stand if it defends: going gains 29.8 in trade against an enemy who waits and costs 6.3
against one who comes (`careful`, [training proposals](training-proposals.md), section 24). The inputs show which of the two it is, but every fight so far said
"attack". So no model has ever seen the input "defend" at 1, or "attack" at 0, and what one does then is unknown.

**Kept from what was agreed before** ([inputs and actions](inputs-and-actions.md), "Missions"): a unit may leave its place as far as it needs, nothing is taken off
for it. The place is held if one of ours lives and no enemy is in the area. The enemy must really come, or doing nothing wins.

## The fight

| | Proposal |
|---|---|
| **Place** | The spot where our army starts, radius 8, on the same open, choke and ramp places as today, from both sides. It never moves, so it tells nothing about the enemy. *Later:* in our base, with the town hall as the middle and a radius of 13. The staging can already build it |
| **Enemy** | Starts at the other end, 20 to 27 away and out of sight, as today. Hidden from our units |
| **End** | An army is dead, or the time is up. **One minute** (1,344 frames) instead of two, as an enemy that stays away would otherwise fill the training with standing about |
| **The same fight with "attack"** | Always played too, with the same armies and start. Only the mission differs |

## Which enemies

| Enemy | What it does | What is right for us | Share now | Share with the lure |
|---|---|---|---|---|
| **Comes** | `attack-move`, exists | Fight at the place, in line | 1/2 | 1/2 |
| **Stays away** | `wait`, exists: stands until one of ours is within 10 | Stand. Whoever goes loses the better line | 1/2 | 1/4 |
| **Lures** | *New script.* The fastest quarter of the army comes into range, shoots for 2 seconds, runs back to the others, and comes again. The others `wait`. After 30 seconds, or as soon as nobody of ours is in the area, all attack | Shoot whoever is in range, do not follow, still be in line when all come | none | 1/4 |

The shares are a first guess, counted in decisions and not in fights. The 30 seconds and the quarter are guesses too. Not in the first step: enemies that shoot at the place from
outside our range, as sieged Tanks do. Standing is wrong against them, so they would blur the lesson.

## What counts

1. **Trade**, as everywhere, is what decides.
2. **Held:** the share of fights in which the place is held at the end. It is a limit beside the trade, not mixed into it.
3. **An enemy who stays away counts apart.** Standing gives a trade of 0 there and "held" for nothing. So those fights only show whether we lose by going, and never count as wins.
   Standing there also ends without a result when the time is up. If the task is to win, that is wrong, and the mission should have been "attack": the commander's choice, not the unit's.
4. **Does it listen?** The share of units outside the area while no enemy is known, with "defend" and with "attack" in the same fight. Against an enemy who
   stays away it should be near 0 with "defend" and near 1 with "attack".
5. **How far units stray** is recorded and not judged.

For PPO, if it comes back, the agreed reward stays: the place held counts 0.3 of a won fight. Today's code pays the attacker's share for every mission.

## The rule that would teach it

`step-back`, with two changes when the mission is "defend":

- **Nobody known:** outside the area attack-move to the place, inside stand. Going all the way to the middle would push the army into a heap.
- **Not following** (second lesson, together with the lure, as two new habits in one lesson could not be told apart): attack nobody who is out of range and more than *L* outside the area, unless it can hit us from there. Go back instead. *L* is measured with 0, 3 and 6.

## What is missing

**Inputs: none, as far as I see.** Units already have the mission's kind, the place, its radius, the way back to its edge and the time left, and for each enemy its position, its velocity and its
reach. How far an enemy is from the place follows from two of them. *Not covered:* our own buildings are not among the inputs. That matters only once a base is defended.

**Actions: perhaps one, "hold position", and not for the first lesson.** Measured with [stand_probe.py](research/stand_probe.py) (Marine, Marauder, Hellion, Siege Tank; one try of each, output in
`runs/army/units/stand.txt`), "keep" for a unit without an order:

- *An enemy who stays out of range* is ignored. So standing works against who stays away.
- *An enemy who comes into range and leaves again* is followed, 16 to 18 far until the test ended after 400 frames. A unit that holds its position shoots and stays.

So against a lure "keep" is a trap. The rule can give "move to place" there as a way out. A new action would change every model's outputs, so it is the last resort.

**Code,** all off by default, so that old results stay the same:

| What | Whose |
|---|---|
| The mission as part of a fight, and a commander that keeps giving "defend" with its place. Today `Sight` always says "attack" | Inputs |
| The script `lure`, the shorter time, "held" in the result | Inputs |
| The name of such a fight, records, and the rule above | Curriculum |
| The reward for a held place, only for PPO | Inputs and Curriculum, not now |

## Order, each step only if the one before says so

1. **The game's own habit** with "keep": done, see above.
2. **What the models do today** when told "defend": `steady` and `careful`, both missions, the two enemies, 72 starts each. It shows what there is to teach. With 72 starts
   the trade is only known to about 8 on each side, enough for "who listens", not for small gains.
   **Added on the same day at the wish of Orchestrator,** after 487 of the 864 fights were seen (told to defend, `steady` and `careful` take steps nearly always and walk out of the area),
   and before this player played: **`+hold`**, the model with a switch, the counterpart of `--advance`. Told to defend and with nobody known, a unit inside the area
   gets no order, and one outside comes back step by step. Everything else is the model's. Off by default (`ModelPolicy(..., hold=True)`).
   - *In step 2* it plays the same 72 starts, as a first look. That can not decide: the range is about 8 to each side or more.
   - *What decides* are new starts (seed 120000), `careful` only, the model told to defend with and without the switch: 216 starts for each enemy, 108 in each of
     the two fights, about half an hour with one game. Agreed with Orchestrator before the switch played:
     - **Against who comes:** the lower end of the 95% range of the trade difference is above -5, Curriculum's limit for the rule. It is only called a gain if that end is above 0. The
       reason: an order that is obeyed at equal trade is already worth having, and 216 starts may not show a small gain.
     - **Against who stays away:** the place is held in at least 95% of the fights, and the enemy is met in at most 5%. The trade there is reported too, as the price of obeying. Whether
       to attack a weaker enemy is for whoever gives the mission.
   - *Why the trade does not decide against who stays away* (the numbers of the 487 fights were known when this was written): who stands gets 0 there by definition. The models that wander off meet him in about 30% of the fights, and gain by it against 8 Zealots, who are
     weaker, and lose by it against 20 Marines. A comparison of the trade would reward leaving the place where the enemy happens to be weak.
   - *If it passes,* the packed bot gets it for "defend". If it misses one condition, it does not, and the lesson has to teach it.
   **Results of 2026-12-27** (`runs/army/defend/first-look.txt` and `decision.txt`; trade for each 100 of our army, 95% range):

   *First look, told to defend, without the switch* (36 starts for each fight and enemy). While nobody is known, `careful` and `steady` take steps in nearly all decisions. Against who
   stays away, 64 to 66% of the units are outside the area in the first 15 seconds and 88 to 92% later, against 32 to 37% and 63 to 72% when told to attack.

   *The decision,* `careful` with the switch and without it, 216 same starts for each enemy:

   | Enemy | Trade with | Trade without | Difference | Held with | Held without | Met with | Met without |
   |---|---|---|---|---|---|---|---|
   | Comes | 40.6 | 36.6 | +4.0 (-0.1 to 8.0) | 88% | 86% | all | all |
   | Stays away | 0 | 8.4 | -8.4 (-11.9 to -4.8) | 100% | 90% | 0% | 32% |

   **Both conditions are met, so the packed bot gets the switch for "defend".** Against who comes it is not worse than allowed, but no gain is shown, as the range just includes 0. Against who
   stays away the trade is the price of obeying: all of it comes from 8 Zealots (-18.5), whom the wandering model sometimes met and beat. Against 20 Marines it is +1.8 (-1.8 to 5.4).

   *Seen by the way, and not planned, so only a guess to test:* the word "defend" itself may make the models fight worse once the enemy is there. Against 8 Zealots who come,
   both trade about 5 less when told to defend than when told to attack (`careful` -5.6, -10.8 to -0.3; `steady` -4.9, -8.7 to -1.0; 36 starts each), and the switch does not mend it. Against 20 Marines
   nothing is shown. No model has learned with that input.

   **The test of it, written down before it played** (agreed with Orchestrator): the switch holds the units as before, but the model sees the mission that it would have if it attacked, with
   the enemy as the place (`+disguised` in [defend_probe.py](research/defend_probe.py)). `careful`, against who comes, 216 new starts (seed 130000), 108 each with 20 Marines against 20 and with 16 Marines against 8 Zealots,
   which are also shown apart. **The packed bot does it only if the trade is better than with the switch alone, 95% range over both fights above 0.** Otherwise nothing changes.

   **Result: met, so the bot does it** (`runs/army/defend/word.txt`). The model that sees "attack" trades 5.3 better, 2.4 to 8.2: 44.5 against 39.1. With 20 Marines +5.8 (0.8 to 10.9), against 8 Zealots +4.8 (1.8 to 7.8).
   It holds the place in 91% of the fights instead of 87%. `ModelPolicy(..., hold=True)` now works this way. So "defend" as an input does harm to a model that has not learned it, and a lesson has to teach it
   or keep it from the model. No commander tells the packed bot to defend yet.
3. **Is the rule right?** Against `step-back` with "attack" in the same fights, 432 starts for each enemy. The rule speaks only while no enemy is known. *Good enough to teach:* against who comes, "defend" is better than "attack" with the rule that goes, range
   above 0, or the mission would make no difference (Curriculum measured 5.6 with `step-back`, 2.5 to 8.7). Compared with `step-back` that stands, its trade is at most 5 worse (lower end of the range).
   432 starts tell it to about 3 on each side, so an equally good rule passes nearly always, and with a limit of 3 it would fail half the time. If it misses, it is changed once and measured on new seeds.
4. **Then a lesson,** planned by Curriculum with its own limits, and shown to the user first if it is longer than the agreed two hours.

## The lesson, as Curriculum wants it

- **The same fight with both missions,** same armies and start, so that the mission is the only input that differs. All four cases: attack and defend, each against who comes and who
  stays away. The right answer while nobody is known depends on the mission only.
- **Fights in which the difference is large:** 20 Marines against 20 shows all of the loss by going, 16 Marines against 8 Zealots none.
