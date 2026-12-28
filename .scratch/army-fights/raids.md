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
- *Still open:* what a raid scores in which all turn back for good. `research/raid_turn_back.py`, after the measurement: at the first sight of a defender, and when the defenders that were seen are worth more than ours. If even that is far below -10 in the two raids, the raid or the limit is wrong and not the rule. The limit stays as it is for this measurement.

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
