# Raids: a test before any training

Status: ready-for-agent. The user decided on 2026-12-28 that raids come next. Inputs builds the scene, its end, the net value and the script of the enemy, and tries the open questions first; Curriculum keeps this plan, its sizes and limits, and writes the rule

Written on 2026-12-28 at 08:12. The user asked if we practised raids. We have not, with any model of the army work. No training comes from this test by itself. What a raid is stands in `GLOSSARY.md` and `spec.md`: a battle against workers and buildings, judged by its net value.

## The question

Is there something to teach? A lesson needs a teacher that is clearly better than what we have. So first our best model and a simple rule play the same raids, without training.

## One raid

- **Where:** a base at the edge of a real map, as `army_test.py` has them already: town hall, a few buildings and the map's own mineral fields. Three maps, 4 bases on each, one start near and one far from the mineral line, so 24 starts for each seed.
- **Cliffs:** Reapers jump them, and that is the usual reason to raid with them. So of the 24 starts, those with Reapers have 12 from where the straight way to the mineral line crosses a cliff, on bases that have such a side. How many bases do is counted first. Results are reported with and without a jump. If too few bases allow it, that is said, and no raid needs one.
- **What stands there:** 16 workers that mine, and the defenders.
- **Hidden map:** both sides see only what their units see. Our units are told the place, the middle of the mineral line, as a player knows where bases are.
- **Workers run.** From the moment when one of ours is within 8 of a worker, all workers walk to the spot, of 8 around the town hall, that is farthest from the raiders they see, choose again only once they are there, and come back 5 seconds after we are gone. (Changed on 2026-12-28 before any raid was played: the far side of the town hall is often toward the raiders, as Inputs found in a trial.) Workers that never react would flatter every raider. In a second version they go on mining, as many players notice too late.
- **Help comes.** 20 seconds after the first raider was seen by a worker, a defender or a building, a second group of defenders arrives from the side of the enemy's army. So staying for ever is punished, as in a real game.
- **The end:** all of ours are dead, or all are more than 20 away from the mineral line after they had been there, or 60 seconds are over. Whoever is still inside at the end counts as lost: otherwise it would pay to stay until the clock saves us. That is a choice, and it is easy to change.

| Raiders | Defenders at the start | Help after 20 seconds |
|---|---|---|
| 4 Reapers | none | 4 Marines |
| 4 Reapers | 1 Queen | 8 Zerglings |
| 6 Hellions | 1 Queen, 1 Spine Crawler | 4 Roaches |
| 6 Hellions | 2 Stalkers | 2 Stalkers, 2 Zealots |
| 8 Marines | 1 Photon Cannon | 3 Stalkers |
| 8 Marines | 1 Bunker with 4 Marines | 6 Marines |
| 4 Reapers: *better not go in* | 4 Stalkers, 1 Photon Cannon | none |
| 6 Hellions: *better not go in* | 4 Roaches, 2 Queens | none |

The numbers are guesses, and are sized on one map before the measurement, as said next. The last two are not sized. In them it is right to turn back.

### The sizes

Changed on 2026-12-28 after the first look and before any sizing, with Inputs, who plays it. *Before,* the better of the two players was to end near 0. That is the rule, so it would be at 0 by our own choice, and a player that never goes in, worth 0, would be its equal.

- **Target:** for each of the six raids, the size at which **the middle between the rule and `army/solo-7` is nearest to a net value of 0.** So who raids well gains, who raids badly loses, and there is room both ways.
- **Which `army/solo-7`:** alone or with the switch `reach_the_raid`, whichever has the higher net value over all raids and factors of the sizing. One of the two for all six raids, and not the luckier one for each. In the measurement the better one is found anew.
- **Where:** Persephone, 4 bases, seeds from 1000 on. Neither the map nor the seeds are in the measurement.
- **What is changed:** only the number of moving defenders and of the help, by the factors 0.5, 1, 1.5, 2 and 3, 8 starts for each player. Of two factors equally near, the smaller one.
- **If at no factor the middle is within 25 of 0,** the number of raiders of that raid is changed, and it is said here.
- **Then 24 other starts** with the chosen sizes. A raid whose middle is more than 25 from 0 there goes to the next factor in the right direction, once, without another check.
- *8 starts are few:* a net value can move by some tens of points by chance. The sizes only have to be roughly right, as all players then play the same ones.
- *The sizes stay* when the rule is changed.

**4 Reapers against nobody is replaced,** decided on 2026-12-28 after the sizing and before the measurement, on the advice of Inputs. No factor and no number of raiders brought its middle within 25 of 0: nobody defends for 20 seconds, so the rule kills most of the 16 workers before help comes. There the rule was 267 ahead of `army/solo-7`. Over six raids that alone is 44 points, more than the 20 that decide, so one easy raid would have given the verdict. In its place comes **4 Reapers against 2 Marines, help Marines,** sized in the same way. The old one is still played, and only reported.

**The final sizes,** 2026-12-28, the defaults of `raid_test.py`, in the place of those in the first table. Played by Inputs on Persephone; the net values are from 24 other starts for each raid and player.

| Raid | Raiders | At the start | Help | Middle | Rule | `army/solo-7` |
|---|---|---|---|---|---|---|
| reapers-marines | 5 Reapers | 2 Marines | 4 Marines | +11 | +37 | -15 |
| reapers-queen | 4 Reapers | 1 Queen | 8 Zerglings | +16 | +49 | -17 |
| hellions-queen-spine | 6 Hellions | 1 Queen, 1 Spine Crawler | 4 Roaches | -3 | +28 | -33 |
| hellions-stalkers | 6 Hellions | 2 Stalkers | 2 Stalkers, 2 Zealots | +25 | +66 | -17 |
| marines-cannon | 8 Marines | 1 Photon Cannon | 9 Stalkers | -6 | +25 | -38 |
| marines-bunker | 14 Marines | 1 Bunker with 4 Marines | 3 Marines | -4 | +20 | -27 |

- *`army/solo-7` plays without the switch:* over all raids and factors -30, with it -43, the rule +37.
- *Two raids got one more round than written above:* marines-bunker was within 25 on 8 starts and at -48 on the 24, with no smaller factor left, so it has 14 Marines instead of 8. reapers-marines has 5 Reapers instead of 4. For marines-bunker the 24 starts had been seen before at the old size.
- *On these starts the rule is ahead in all six,* by 48 to 84. It was sized here, so this decides nothing. The open question are the two raids better left alone.

## The score

Net value for each 100 of our army: what we destroyed, less what we lost. A worker counts 100 on both sides (the user's decision), all else its price. A building counts only when it is destroyed. Never going in is worth 0.

*Reported beside it, without a limit:* workers killed, units that got out, and how long the workers did not mine. That last one is real damage too, but counting it needs a number that nobody has decided.

### Why does a player gain or lose?

Asked by Orchestrator on 2026-12-28, as it decides what a lesson would teach. In the first look (4 raids of each kind, sizes not set) the switch brought `army/solo-7` near the workers in 27 of 32 raids instead of 2, but its net value over the six raids went from -12 to -33. It killed 37 workers where the rule killed 136, and nearly all of its raids ended with everybody dead, most of them after the help had come. So it looks like both of the first two causes below, but shots and times were not recorded.

Recorded for each raid, for every player, reported and without a limit on who wins:

| Recorded | Shows |
|---|---|
| Of the shots fired while a worker and a defender or building were in range: how many went at workers, at defenders, at buildings | **it shoots the wrong ones,** if less than half go at workers, and clearly fewer than with the rule |
| The best moment: the highest value of "destroyed less lost" up to then, for each 100 of our army, counting those alive as saved, and when it was | **it stays too long,** if the best moment is on average at least 20 above the end |
| How many of ours died before the help came, and how many after | the same: whether leaving in time would have saved them |
| Seconds that ours were within 8 of the mineral line | whether there was time to kill anybody |

Both can be true, and then a lesson has to teach both. If neither is, the replays are looked at before any plan. *The best moment flatters a little:* who is alive then still has to get out.

## Who plays

*Changed on 2026-12-28 after the first look by Inputs* (32 raids for each player, sizes not set, no limit judged): `army/careful` came near a worker in 7 of 32 raids, attack-moving in 1, the rule in 28. Attack-moving units stop at the first Barracks or Supply Depot in range and shoot it. So a gap between rule and model would mostly show that the model does not get there, and that needs a switch and not a lesson. Players 2 and 3 are new.

1. **Our best model alone,** told to *attack* the mineral line. It has never seen the mission *raid*, so what it does with that input is chance. It is played with it as well, and only reported.
2. **Our best model with the switch `reach_the_raid`** (`skills.py`), as `advance` for attacks: it walks to the mineral line while no worker is in range and no defender can hit it. All else is the model. **The rule is judged against the better of players 1 and 2** over the six raids, as the switch costs no training. If the switch closes the gap, it is enough and no lesson is needed.
3. **Walking in, then attack-moving,** and **attack-moving** all the way: the references. The second is almost empty, as it stops at buildings; it stays, since that is how the game works. For every player it is counted how often it did not come within 8 of a worker.
4. **The rule `raid`:**
   - go to the mineral line when nobody is in reach;
   - shoot the worker in range with the least health, before any defender;
   - step back from a defender that can hit, as `step-back` does, but around him and not away from the workers, if there is room;
   - leave when the unit has less than 40% of its health, or when the defenders that can hit it are worth more than our units near it. Who leaves does not turn around.
   
   40% and "worth more" are first guesses. The rule may be changed once on other starts, then it is judged on new ones.

*Written as `raid` in `skills.py` and `lessons.py`, tested without the game:* it needs only the mission *raid* with the middle of the mineral line as its place, and what each unit sees. Three things it does that are not above:

- It walks past defenders that can not hit it yet, instead of fighting them on the way.
- With only defenders left to shoot it plays like `step-back`.
- It has no memory. Who left because of the defenders comes back once they are out of reach; who left because it is hurt stays away, but a Reaper heals by itself and then returns. If that costs us raids, the replays show it.

### The one change of the rule

Written on 2026-12-28, before the code was changed. From the sizing on Persephone, 8 starts for each raid and factor, 24 for the two better left alone:

- *It goes in where it should not:* -51 with the Reapers and -21 with the Hellions, limit -10. At its best moment it was at +4 and +22.
- *It stays too long:* from its best moment to the end it loses 40 to 85 points in most raids, nearly all after the help has come.
- *It does shoot the right ones:* with both in range, practically every shot goes at a worker.

Both of the first two have one likely cause. A defender counts only once he is within 1 cell of being able to hit. Against Stalkers and Roaches that is too late to get away.

**What changes: when a unit leaves,** and nothing else. It leaves when the defenders that it knows of within `far` cells beyond their reach are worth more than `share` of the units of ours beside it. Now `far` is 1 and `share` is 1.

- **Tried:** `far` 1, 3 and 5, each with `share` 1 and 0.6, on Persephone with seeds from 2000 on, with the final sizes. Six versions, of which the first is the rule as it is. All play the same starts.
- **Starts for each version:** 16 for each of the six raids, and 48 for each of the two better left alone. Judged by the spread in the sizing, chance moves the mean of these two by about 9 points either way with 48 starts, and by 15 with 16. So -10 can still be passed or missed by chance: a version at -5 or -15 is not clearly on its side of the limit, and its range is told with it.
- **Chosen:** of those that are not worse than -10 over the two raids better left alone, the one with the highest net value over the six others.
- **If none of the six gets there,** there is no seventh. The one with the highest net value over the six other raids is measured and reported, **but not taught,** and Orchestrator hears what is missing.
- **Then it is fixed** and judged in the measurement, on other maps and seeds. No second change. **The limit of -10 is judged again there;** having passed it on Persephone counts for nothing.
- **The first version stays playable** as `raid-old`, and is shown beside the new one in the measurement if a place is free.

**Result, 2026-12-28, 11:35 to 12:06, 1,152 raids: none of the six comes near -10.** So the rule is measured and reported, **but not taught,** whatever the measurement says. Chosen by the highest net value over the six raids: `far` 3, `share` 1. It is `raid` from now on. `research/raid_tries.py`.

| `far` | `share` | The two better left alone, 48 starts each | The six, 16 starts each |
|---|---|---|---|
| 1 | 1 (as first written) | -38 (-46 to -30) | +30 (22 to 40) |
| 1 | 0.6 | -45 (-54 to -36) | +4 (-8 to 16) |
| **3** | **1** | **-42 (-51 to -31)** | **+34 (24 to 44)** |
| 3 | 0.6 | -49 (-55 to -41) | -7 (-15 to 2) |
| 5 | 1 | -47 (-56 to -37) | +15 (5 to 25) |
| 5 | 0.6 | -41 (-50 to -31) | -14 (-24 to -4) |

- *The cause written above was wrong, or not enough:* counting defenders from farther off does not help in the two raids at all, and leaving when they are worth less than ours only costs elsewhere.
- *The chosen version is not shown to be better than the first:* +34 and +30, with ranges that lie on each other.

### What is missing: leaving for good

Trace of 2026-12-28, 96 raids of the chosen version on Persephone, seeds 2000 to 2002. It looks for a cause and judges nothing. `research/raid_returns.py`.

**A raider that leaves turns around again after about half a second.** Once the defenders are 3 cells beyond their reach they do not count any more, and the rule sends it in again. So it hovers at the edge of their reach and is shot there.

| | 4 Reapers, better not | 6 Hellions, better not |
|---|---|---|
| Turned to leave, on average for each raider | 15 times | 8 times |
| One leaving lasts, median | 2 looks, 0.4 seconds | 3 looks, 0.5 seconds |
| Share of its health lost before it first left | 2% | 2% |
| Share of its health lost after that | 46% at least | 70% at least |

- *"At least":* the last hit, which kills, is not seen in the trace.
- *So the first moment to leave is early enough,* and that is why `far` 3 and 5 changed nothing. They only move the edge at which the units hover.
- *They do not come back from far away:* 34 of 96 Reapers and 20 of 144 Hellions ever came 3 cells nearer again after leaving. So it is a memory of a second and more that is missing, not of the whole raid.
- *What a raid scores in which all turn back for good* is answered next.

**Can -10 be reached at all? Only from far away.** Played on 2026-12-28 at 13:39, 144 raids on Persephone, the same starts as the trace, no training. All walk home once and for good, either from the first defender that anyone sees, or by the rule until the defenders seen are worth more than ours. `research/raid_turn_back.py`. 24 starts for each number, so they are rough.

| Better left alone | Back at first sight | Back when they are worth more | The rule, for comparison |
|---|---|---|---|
| 4 Reapers | -25 (-42 to -8) | -28 (-48 to -10) | -62 |
| 6 Hellions | -8 (-21 to 0) | -12 (-25 to 0) | -24 |
| **Both** | **-17** | **-20** | **-43** |
| From the far start, 36 to 50 cells away, Reapers and Hellions | 0 and 0 | 0 and 0 | -50 and -8 |
| From the near start, 22 to 32 cells away | -50 and -17 | -56 and -25 | -75 and -40 |

- *From the far start nobody is lost.* From the near start the defenders first come in sight about 10 cells away, and Stalkers still catch about half of the Reapers, although all turn at once.
- *So -10 as the mean of both starts is not reached even by turning at first sight.* No rule could have met it here, unless it guards itself on the way out. The limit was partly wrong and not only the rule. But the rule was at -43 where about -17 to -20 was possible, and in the measurement at -63. The verdict stays.
- *In two of the good raids turning back for good costs nothing visible:* against 2 Stalkers +102 instead of +78 (difference -10 to 60), against a Queen +50 instead of +47 (-32 to 34), 16 pairs each. Fewer of ours die, 48 instead of 78% and 41 instead of 64%. Not shown to be a gain.

**Two ways to leave for good.** Compared at 12:20, before the measurement ended and before either was tried. Neither is a new version of the rule for this measurement.

| | The unit remembers | An order from above |
|---|---|---|
| What happens | who leaves goes on leaving until the defenders are out of sight or, say, 8 cells beyond their reach | whoever commands the raid changes the mission of all from *raid* to *retreat*, once and for good |
| What the policy needs | *Less than I first wrote:* it already sees the direction of its own order (`unit.order_x`, `order_y`, `moving`). A unit that walks away from the mineral line can be seen to leave, without a new input and without memory | nothing new: the mission is an input, and *retreat* is there. It has to know how to play it |
| Decides by | what one unit sees: at most 8 enemies and 4 allies | what all of ours have seen together, also what is out of sight now |
| Weak at | each unit leaves alone, and who is out of sight of the defenders goes in again. In the trace 34 of 96 Reapers did come back from 3 cells or more | needs a commander who tells it in time. In a game that is our bot, and in tests a few lines of script |
| Fits | the short hovering, half a second long | whether the raid is worth it at all, which is the commander's decision anyway |

*What I would take:* the order from above first. The two raids better left alone are lost because the raid was wrong and not because of a step, and nothing has to be taught for it if *retreat* is played well already. That is not known. Remembering by the direction of the order would come second, for the hovering in all raids.

*A next rule* is judged on new seeds, with limits written beforehand, and after it is known whether -10 can be reached at all.

*Not changed:* once all workers are dead it does not leave, which cost about 100 of 425 points in two raids that Inputs looked at. The rule has no memory: outside of the area it would turn around and go in again. *Nor for the Bunker,* where it had -62 to -86 with 8 Marines at all sizes, and +20 with the 14 of the final size. If that stays, it is a raid that the rule can not teach.

## What decides, 96 starts for each raid and player

Completed on 2026-12-28, before the measurement: the first table left results without an answer. 96 and not 90, as one seed gives 24 starts: Pylon, Ley Lines and Torches, 4 bases each, seeds 3000 to 3003.

*The lead* is the net value of the rule over the six raids less that of our best model, alone or with the switch, whichever is better. Each raid counts the same. The rows are read from the top, and the first that fits counts.

| Result | What follows |
|---|---|
| 1. The lead is at least 20, range above 0, but the rule is worse than -10 in the two raids better left alone | Not taught. Orchestrator hears what is missing |
| 2. The lead is at least 20, range above 0, but not above 0 with its range without the raid in which the rule is farthest ahead | Only the kind of raider of that raid can be taught |
| 3. The lead is at least 20, range above 0, and neither of the above | There is something to teach: a plan for a lesson, with raids as a small share **of the decisions** and not of the battles. In the Reaper work they were 30% of the battles and about 70% of the decisions |
| 4. The rule is ahead, but by less than 20 or with a range that reaches 0 | Too little to pay for a lesson. Nothing is taught, and the raids become a test that every new model plays |
| 5. The rule is not ahead, and our best model is above 0 | Raids work without a lesson. They become a test as well |
| 6. The rule is not ahead, and our best model is not above 0 | The rule is not good enough to teach. Replays show why, and Orchestrator hears it |

- *There is no other change of the rule after the measurement,* whatever the result. The one change are the six versions above.
- *The ranges* come from drawing the 12 bases again and again, and not single starts, as raids at the same base are alike. That makes them wider.
- *No single raid may carry the verdict* (row 2): added when 4 Reapers against nobody would have given it alone.
- *Reported for each kind of raider too:* Reapers, Hellions and Marines. That decides nothing beyond row 2.
- *The two raids better left alone* are the most important check. A model that always goes in would lose there what it wins elsewhere. That mistake we made with Stimpack.

## Result: ahead, but nobody leaves

Played by Inputs on 2026-12-28 from 12:24 on, 864 raids for each player, none left out, commit ceaa511. `runs/raids/measure/table.txt`. **Row 1 of the table above: the rule is far ahead, but does not turn back. It is not taught.**

| Net value | `army/solo-7` | with `reach_the_raid` | The rule |
|---|---|---|---|
| reapers-marines | -21 | -28 | +22 (13 to 31) |
| reapers-queen | -21 | -16 | +50 (34 to 66) |
| hellions-queen-spine | -31 | +20 | +41 (29 to 55) |
| hellions-stalkers | -19 | +21 | +48 (31 to 67) |
| marines-cannon | -27 | -41 | +25 (1 to 60) |
| marines-bunker | -19 | -8 | +21 (-1 to 42) |
| **The six** | -23 (-29 to -17) | -9 (-18 to 1) | **+34 (23 to 50)** |
| not-reapers | -40 | -86 | -78 |
| not-hellions | -41 | -86 | -49 |
| **The two better left alone, limit -10** | -40 (-50 to -31) | -86 (-89 to -83) | **-63 (-68 to -59)** |
| reapers-nobody, only reported | -31 | -48 | +304 |

- *The lead is 43* (34 to 52), and 39 (31 to 46) without marines-cannon, where it is largest. Reapers +58, Hellions +24, Marines +47.
- *The two better left alone are worse than on Persephone,* -63 against -42. So the limit is missed by more on other maps, not by less.

**Why,** per raid, over the six:

| | `army/solo-7` | with `reach_the_raid` | The rule |
|---|---|---|---|
| Never within 8 of a worker | 84% | 0% | 0% |
| Workers killed | 0.0 | 2.4 | 5.6 |
| Shots at workers when there was a choice | 98% | 98% | 100% |
| Best moment | +12 | +52 | +81 |
| Lost from there to the end | 35 | 61 | 47 |
| Got out | 57% | 1% | 28% |

- *`army/solo-7` alone does not raid.* It stays away, so it gets out more often, and still loses.
- *With the walk it raids and never leaves.* At its best moment it is at +52, then it loses 61, and 1% of its units get out.
- *It does not shoot the wrong ones.* So of the two causes looked for, only "it stays too long" is left, for the model as for the rule. The best moment flatters, as who is alive then still has to get out.
- *It also kills fewer workers than the rule,* 2.4 against 5.6. Leaving in time would not close that gap.

### Next: does it get out when it is told to?

Proposed by Orchestrator on 2026-12-28. No training, about an hour of games, **played only after the second siege lesson.** Written before anything of it was played.

*The question:* if a commander says *retreat* at a sensible moment, does `army/solo-7` get out alive, and is the raid then worth it? If so, raids need a commander and no lesson in leaving.

- **The order** is given once, for all of ours, and never taken back: *retreat* to where they started (`raid_test.py --back-share`, built by Inputs). It knows only what our units have seen. **Given when the defenders seen so far are worth more than ours that still live** (share 1). Workers do not count, a Bunker counts with 4 Marines.
- **After it, all simply walk,** whatever happens around them (`go_back`), and do not shoot on the way. `army/solo-7` has never been told to retreat in any lesson, so what it does by itself would be chance. Playing it by itself comes later, and only if the walk helps.
- **When it is over,** changed on 2026-12-28 before the measurement was played, for all players alike: **for 5 seconds in a row all living raiders have been more than 20 cells from the minerals and the enemy has seen none of them.** The script of the enemy hunts the nearest raider that any of its units sees, and lets go when it sees none, so seen is the same as hunted (proposed by Inputs; a distance to the defenders would let go too early of a hunter that follows from farther away). It counts what the enemy really sees. Reported beside it: how many died after they were outside, and how many were still seen when the time was up, who count as saved. The end after 60 seconds stays, and so does that who is inside then counts as lost. *Why:* Orchestrator saw in the check that a called raid ended the moment all were outside, even with Stalkers at their heels, so nobody was ever lost in the two raids better left alone. `raid_turn_back.py` did not have this fault, as its raiders had never been at the minerals, so its raids went on. The numbers of the measurement above had the same early end, for raiders that got out after having been there. So they flatter whoever leaves, and are not compared with the new ones.
- **A time as a reference:** back 15 seconds after the first enemy was seen, 5 before the help. It profits from knowing our scene, as the help always comes after 20, so it decides nothing.

| Player | Order |
|---|---|
| `army/solo-7` with `reach_the_raid` | none; share 1; after 15 seconds |
| the rule `raid` | none; share 1 |

- **Starts:** Pylon, Ley Lines and Torches, seeds 4000 and 4001: 48 for each raid and player, all from the same starts. The nine raids with their final sizes, reapers-nobody only reported. Ranges from drawing the 12 bases again and again, as before.
- **What decides,** for `army/solo-7` with share 1 against the same without an order. *The six* and *the two better left alone* count apart, each raid the same:

| Result | What follows |
|---|---|
| 1. The two are at -10 or better, and the six gain, range above 0 | The order works. It goes to the commander of our bot, and nothing has to be taught about leaving |
| 2. The two are at -10 or better, the six do not gain, but lose at most 5 | It goes to the commander as a guard against bad raids only. Leaving a good raid in time stays open |
| 3. The two gain, range above 0, but stay below -10, and the six lose at most 5 | The same as 2, and it is said that a bad raid still costs that much |
| 4. Anything else | The order at share 1 does not help. The replays show why, and Orchestrator hears it |

- *Row 3 is the likely one,* and that is known before it is played: on Persephone even turning at first sight gave -17. The limit of -10 stays as written, as rows 1 to 3 all give the order to the commander. Near and far starts are reported apart.
- *For the rule the same is reported,* and decides nothing: whether it may be taught after all would need its own plan and new seeds.
- *It is easier than in a game:* in all six raids the defenders at the start are worth less than ours, and in the two better left alone more. So share 1 tells the two kinds apart by the way that we built them. It shows whether units get out when the judgement is right, not whether the judgement is.
- *It does test something in the six:* once the help is seen, it is mostly worth more than what is left of ours. Whether leaving then is early enough is open (seen by Inputs before anything was played).
- *Limits are read on the means:* "-10 or better" and "lose at most 5". A gain of the six whose range reaches 0 is row 2.
- *What the order does not change:* the model kills fewer workers than the rule. That gap is what a lesson could teach, and its plan comes after this.

### Result: the order saves bad raids, and does not make good ones better

Played by Inputs on 2026-12-28, 432 raids for each player, none left out, commit 4983e3c. `runs/raids/order/table.txt`. **Row 3: the order at share 1 goes to the commander of our bot as a guard against bad raids. A bad raid still costs about 18.**

| Net value | The six | The two better left alone |
|---|---|---|
| `army/solo-7` with `reach_the_raid` | -12 (-22 to -1) | -88 (-91 to -85) |
| **the same with the order at share 1, decides** | -7 (-16 to 3) | **-18 (-26 to -10)** |
| the same, back after 15 seconds, reference | -1 (-6 to 6) | -86 (-89 to -82) |
| the rule | +25 (12 to 41) | -75 (-81 to -69) |
| the rule with the order at share 1, reported | +37 (24 to 55) | -14 (-20 to -8) |

*Gained by the order,* paired: `army/solo-7` +70 (62 to 77) in the two and +5 (-1 to 11) in the six; the rule +61 (51 to 70) and +12 (3 to 21).

- **It does get out when it is told to:** about 80% of its units in the two bad raids, where without the order nobody did. What is left of the loss comes from the near starts, -37 and -33, and practically nothing from the far ones. On the way home 0.9 units die for each raid. That is about what turning at the first sight reached on Persephone, -17.
- **In the six it comes too late or not at all.** The order is given 22 to 36 seconds after the first enemy was seen, so after the help has come, which is after 20. Then 1 to 44% of the units get out. Against 2 Marines it is given in only 4% of the raids, and against a Queen in 21%, as the defenders are worth less than ours there, and the Reapers still all die.
- *Leaving after 15 seconds* gains 49 and 43 with exactly these Reapers and loses 17 and 25 with the Hellions. It knows when the help comes, so it proves nothing for a game. It does show that Reapers do not need more judgement of the defenders, but an earlier end.
- **`army/solo-7` does not raid at a profit even with the order,** -7. The rule does, +37, and kills 5.5 workers for each raid instead of 1.6. So what the model lacks now is killing workers, and that is what a lesson would have to teach.
- *Not known:* how `army/solo-9` raids. All of this was played with `army/solo-7`.

**What follows,** for Orchestrator to decide, nothing of it is planned:

1. *The guard* for the bot: *retreat*, once and for good, when the defenders that were seen are worth more than the raiders that live. It is built (`go_back`, `TurnBack`).
2. *A lesson in raiding* now has a teacher that gains and does not run into bad raids: the rule together with the order. It was only reported here, so it needs new seeds and limits written before: against what turning at first sight reaches on the same starts, not a fixed -10 (Orchestrator, 2026-12-28).

## A raid lesson from army/solo-9, plan for Orchestrator to read

Written on 2026-12-28 at 18:10. **Not agreed with the user, nothing of it built or played.** How the lesson code would have to change, and what it costs, comes from Inputs, who read the code and measured the speed on the day's records.

**In short:** it can be done, but the lesson code can not stage raids today, and it is the largest piece of building since raids themselves. The first step costs no building and may end it.

### What is to be learned, and what not

- **Taught: what to do at the minerals.** The model kills 1.6 workers for each raid, the rule 5.5.
- **Not taught: when to leave.** That is the order from above. A raider that is told to retreat walks (`go_back`).
- **Not taught: the walk there.** It stays with the switch `reach_the_raid`. The walk is the easy part and the switch does it well, 0% never got there. Teaching it would take a large part of the few decisions that raids may have, and it would teach *walk past defenders,* which is wrong in every other fight. So the teacher has no opinion until a worker is in range or a defender can hit, and the switch stays on in tests and in the bot.

### Step 1: is the teacher ahead, on new starts? About 30 minutes, nothing to build

`army/solo-9` with the switch and the order at share 1, the rule with the same order, and a third player that turns back at the first defender it sees and never goes in. Pylon, Ley Lines and Torches, seeds 5000 and 5001, 48 starts for each raid, the six and the two, sizes as they are.

| Result | What follows |
|---|---|
| Over the six the rule is at least 20 ahead of `army/solo-9`, range above 0, also without the raid in which it is farthest ahead; **and in the two it is at most 10 worse than the player that turns at first sight on the same starts** | Step 2 |
| Anything else | No raid lesson |

*The second limit is new* (Orchestrator, 2026-12-28): not a fixed -10, which nobody can reach from the near starts, but what turning at first sight reaches.

**Result, 2026-12-28, 20:08: both limits are met, the rule is good enough to teach.** Played by Inputs, 384 raids for each player on d63a2a1, `runs/raids/teacher/table.txt`. The third player was stopped once for memory and played again whole.

| Net value, all with an order to retreat | The six | The two better left alone |
|---|---|---|
| `army/solo-9`, called back at share 1 | 0 (-8 to +8) | -24 (-32 to -18) |
| **Rule `raid`, called back at share 1** | **+37 (+25 to +53)** | -20 (-28 to -12) |
| Rule `raid`, turns at first sight | -6 (-10 to -3) | -14 (-21 to -7) |

- *First limit:* the rule is 36 ahead (+25 to +48), and 28 (+16 to +42) without Reapers against a Queen, where it is farthest ahead. It kills 5.4 workers in a raid, `army/solo-9` 2.2.
- *Second limit:* 7 worse than turning at first sight (-11 to -2). Met on the mean, as agreed, but the range reaches just past 10.
- **One of the four raids to be taught has nothing to teach:** Hellions against Stalkers, where `army/solo-9` has +61 and the rule +60. If a lesson comes, that raid is only held, and the lead to reach is counted over the other three.
- *What it does not say:* that a lesson would work. The rule may teach, no more.
- **Step 2 waits.** Mixed armies come first, as planned. Until then the bot could raid by the rule, which is for the user to decide.

### Step 2: what has to be built, by Inputs

| Where | What |
|---|---|
| `army_env.py` | a raid beside the ordinary fight: its scene, the mission that can change to *retreat*, its time of 60 seconds, the bases of each map |
| `lessons.py` | a number of battles for each kind, as raids are slow and would get few; the teacher with `go_back`; the old model sees *attack* instead of *raid*, as in tests, where it holds itself; raids left out of the lesson about values |
| `train.py` | names of raids beside those of fights, and how many games play them; more memory for the container |

*Then a probe of 5 minutes:* two ordinary games and one raid game, for the two numbers that could only be computed: how many decisions in a second they make together, and the lowest free memory. **Below 3 GB, or more than 75 minutes for the lesson, and it is not played like this.**

### Step 3: the lesson

- **One raid game beside two ordinary ones,** as a raid needs a second StarCraft II. That is about 400 raids in 30 to 45 minutes, computed.
- **Raids are at most 20% of the weight, however many decisions they have.** In the Reaper work they were 30% of the battles and 70% of the decisions, and that cost the other skills. Counted in the trial, and the weight set by it.
- *Memory is the tight place:* a raid game takes 1.0 to 1.2 GB more. With the 1.2 million decisions of `army/solo-9` about 2.8 to 3.0 GB would be left, too little; with 0.8 million about 3.9. So Reapers and Ghosts can not all be kept in full as last time, or raids are fewer. **That is the largest risk:** full decisions are what I think saved the Ghosts.
- *Taught:* the four raids with Reapers and Hellions. *Kept out:* the two with Marines, and the two better left alone.
- **Other bases than in the test.** The measurements used the first 4 bases of Pylon, Ley Lines and Torches, on which lessons play too. So the lesson takes the bases after these, or the test would play what was taught.
- *From `army/solo-9`,* 8 lessons, all its 45 fights stay in. A trial first; below 3 GB or after 75 minutes it stops; one attempt.

### The lesson brought up to date, 2026-12-28, for Orchestrator to read

The user agreed: until then the bot raids by the rule with the order, and this lesson comes next. **Where this differs from step 3 above, this counts.** Nothing is played before Orchestrator has read it.

**Can Ghosts and Reapers be kept in full beside a raid game? Not as lessons keep their decisions today. By computation yes, if these are stored in half the size.** In numbers:

| | |
|---|---|
| One decision in memory: 437 inputs and 61 flags at 4 bytes each, the flags once more, two numbers | 2.07 kB |
| `army/solo-10` kept 1.15 million | 2.4 GB, lowest free 3.4 GB |
| The 12 Ghost and Reaper fights in full, at about 1,100 decisions a fight as in the tests, 25 fights of each | 0.34 million, 0.7 GB |
| A raid game more than an ordinary one | 1.0 to 1.2 GB, measured by Inputs |
| 400 raids in full, guessed | 0.3 to 0.6 million, 0.6 to 1.2 GB |

- **As it is now, with everything in full:** 3.4 less 1.1 for the game and less 0.6 to 1.2 for raids leaves about 1.1 to 1.7 GB. *It does not fit.*
- **With only Ghosts, Reapers and Medivacs in full** and all other old fights at a quarter, about 1.0 to 1.3 million are left, and it ends at about 2.0 to 2.6 GB. *It does not fit either,* and the Marines, Tanks and Marauders would be shown at a quarter of what kept them so far.
- **Stored in half the size,** the inputs at 2 bytes instead of 4 and the flags at 1, a decision takes about 1.0 kB, and the 1.15 million take 1.2 GB instead of 2.4. Then all of today's decisions stay in full, and it ends at about 2.9 to 3.2 GB. *Still too near to 3.*
- **So, my proposal: half the size, and raids capped at 0.25 million decisions,** chosen at random over all raids, as they are to be at most 20% of the weight anyway. That ends at about 3.2 to 3.4 GB, as in the last lesson. Given up: part of the raid decisions, nothing of what the model can already do.

*What has to be built for that, small, by me:* `Kept` in `lessons.py` holds the inputs at 2 bytes and gives 4 back for each batch; and a cap for each kind of battle. **One trap, found while reading:** an ability is recognised by its inputs to within 0.0001, and 2 bytes only hold about 0.0005. So what is offered has to be worked out before the inputs are made small, with a test that a lesson learns the same both ways.

*How sure this is:* the size of one decision is exact. All else is computed, and free memory moves by 0.5 GB with what else the machine does. **The probe of 5 minutes has to confirm it:** the decisions of one raid, and the lowest free memory. Then the numbers above are done again, before the trial.

**What the probe measured, 2026-12-29, by Inputs.** One lesson of `army/solo-9` with 50 fights and 50 raids, two ordinary games beside the raids, on `raid-lesson` ([raid_lesson_probe.py](research/raid_lesson_probe.py), results in `runs/raids/probe/army`):

| | Measured | What follows |
|---|---|---|
| Decisions of a raid | 952 played, 578 kept: the walk there is not learned | 400 raids give 0.23 million, just under the cap of 0.25 |
| Raids in a minute | 12: 50 in 4.1 minutes | about 33 minutes for 400 |
| A new map for the raids, in which the other games wait | 5 to 12 s, of which the ways to its bases take 0.5 to 0.7 s | about 30 s of the 4.1 minutes. Saving the bases to a file would gain only 2 of them |
| Share of the weight, raids at weight 1 | 36% with as many fights as raids | about 15% with 160 fights and 50 raids in a lesson, computed |
| Lowest free memory | **not settled** | to be measured again |

- **Why the memory is not settled.** Three runs were played. The first started with 8.9 GB free and ended by a fault after 2.4 minutes, at 4.0 GB at the lowest. The second started at 6.6 GB, as Docker's file cache held about 2.7 GB, and stopped itself at 2.8 GB. The third started at 9.9 GB after that cache was cleared and played to its end, but the script had lost its watch in the first seconds, so its lowest is unknown. *Next time: clear the cache first.* The script now also writes down what the games use themselves, and ends the run if its watch fails.
- **A fault that the first run found:** the game cannot build 2 of the 39 bases of the training maps, one on Persephone, where rocks are in the way, and one on Torches. Lessons skip them. None is among the bases of the raid test, so what was measured there stands.
- *Nothing about learning:* one lesson of 50 raids is far too little for that, and nobody tested the model.

**What the probe says, 2026-12-28, 23:10,** played by Inputs with the small storage: one lesson, 2 ordinary games and one of raids, 50 fights and 50 raids.

| | Guessed | Measured |
|---|---|---|
| Decisions kept of a raid | 750 to 1,500 | 578, of 952 played |
| 400 raids | 0.3 to 0.6 million | **0.23 million, just under the cap** |
| Raids in a minute | | 12, so 33 minutes for 400 |
| Weight of raids at weight 1 | | 36% with as many fights as raids; by computation about 15% with 160 fights and 50 raids |
| Memory taken | 1.0 to 1.2 GB more than an ordinary game | **not settled.** One run fell from 6.6 to 2.8 GB free and was stopped, in its only lesson. The other was not watched |

- **Memory is tighter than I computed.** That run took 3.8 GB with almost no decisions kept yet. The last lesson took about 1.7 GB beside its decisions, 4.1 GB in all. So a raid game may cost 2 GB more, not 1.1, if the full file cache of Docker did not make it look worse.
- *Computed anew:* 3.7 GB, and 1.4 GB for 1.4 million decisions, is 5.1 GB. **To stay above 3 GB a lesson has to start with at least 8.1 GB free, better 8.6.** Tonight 8.5 to 9.9 GB were free with nothing else running, so it may fit, with nothing to spare.
- **So before the lesson:** a trial with the file cache cleared and the lowest free memory watched, and it starts only with 8.6 GB free. If the trial takes more than 3.7 GB, raids or old fights have to be fewer.

**The rest:**

- *From* `army/solo-10` if it is adopted, else from `army/solo-9`.
- *Taught:* Reapers against Marines, Reapers against a Queen, Hellions against a Queen with a Spine Crawler. **Hellions against Stalkers is only held,** as `army/solo-9` already does there what the rule does.
- *Held:* the 45 old fights with the same teachers and weights; with `army/solo-10` also the six with Medivacs, where the game heals. Then `--game-heals` stays on.
- *Everything else as in step 3:* one raid game beside two ordinary ones, 20% of the weight, other bases than in the tests, trial first, stop below 3 GB or after 75 minutes, one attempt.

**What changes in the limits below:**

| | Limit |
|---|---|
| Raids taught | at least half of the rule's lead over the three, range above 0. It was +61, +75 and +28 over `army/solo-9`, so about 27 to reach |
| Hellions against Stalkers | at most 10 worse than the model it starts from |
| **Medivacs, a row of its own, if `army/solo-10` is adopted** | the four mixes and two healing fights against `army/solo-10`, 540 starts: loses at most 5 points of wins |
| All other rows | against the model it starts from |

### What the new model has to meet

*First* the quick check of Ghosts and Reapers. *Then* raids: at least half of the rule's lead over `army/solo-9` in the four taught ones, range above 0; the two kept-out ones with Marines at most 10 worse; the two better left alone at most 10 worse than turning at first sight. *Then* every row of the healing plan ([training-proposals.md](training-proposals.md), section 21) against `army/solo-9`: siege, against siege, Cyclones, Ghosts, Reapers, v1, 20 Marines, Marauders, Stimpack, Hellions, and sharpy last.

### Is it worth it?

- **The bot can have most of it without a lesson:** the rule commands the units on a raid, the order calls them back. That is +37 over the six, today, and needs no training and no memory. Raiders are a few units with a mission of their own, so the policy would command all others as now.
- *Against that:* the user wants one policy for all units, and a rule does not get better. If raids are to be learned in the end, the building has to be done some time.
- **My advice: step 1 with `army/solo-9`, and if the rule is ahead, the bot raids by the rule for now.** Mixed armies first, as they are in every game. Step 2 when a lesson in something else needs raids anyway, or the rule turns out too weak against real opponents.

## What it does not show

- *Real opponents defend differently.* They pull workers to fight, have walls, and see a raid coming on the minimap.
- *When to raid, and with whom,* is the commander's decision, not that of the units. This only tests what they do when they are sent.
- *Drops from Medivacs* are the usual raid of a Terran player. They need the pickup and drop of section 22, so they come later.
- *Hellions kill workers in lines.* Neither the rule nor the model's inputs know how to stand for that.

## What has to be built

| | |
|---|---|
| A raid as a kind of fight: workers that mine and run, help that comes later, its own end, its net value | new, the largest part. The base and the score of a worker are there |
| The rule `raid` | written, not played yet |
| The mission *raid* for our units | there, never used |
| A second player that commands workers and defenders with a hidden map | the second player is there, its script is new |

**Tried in the game by Inputs on 2026-12-28, on Pylon, before the script was built:**

- Workers stand still when they are created. After one order to mine, all 16 go on by themselves, for all three races.
- A Spine Crawler, a Photon Cannon with a Pylon, a Bunker with 4 Marines that were told to go in, and a Queen all shoot. A Cannon without a Pylon and an empty Bunker do not.
- *Cliffs:* a jump that saves at least 8 cells exists at about half of the bases of Pylon and Ley Lines, but only at 4 of 14 on Torches. Bases with such a side are taken first.
