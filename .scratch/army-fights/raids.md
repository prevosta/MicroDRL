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
- **Help comes.** After 20 seconds a second group of defenders arrives from the side of the enemy's army. So staying for ever is punished, as in a real game.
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

The numbers are guesses, and are sized on one map before the measurement: with the better of the two players, a raid should end near a net value of 0 on average, so that there is room both ways. The last two are not sized. In them it is right to turn back.

## The score

Net value for each 100 of our army: what we destroyed, less what we lost. A worker counts 100 on both sides (the user's decision), all else its price. A building counts only when it is destroyed. Never going in is worth 0.

*Reported beside it, without a limit:* workers killed, units that got out, and how long the workers did not mine. That last one is real damage too, but counting it needs a number that nobody has decided.

## Who plays

1. **Our best model,** told to *attack* the mineral line. It has never seen the mission *raid*, so what it does with that input is chance. It is played with it as well, and only reported.
2. **Attack-moving** to the mineral line: the reference. It stops to shoot at buildings on its way, as the game does, so it may never reach the workers. For every player it is counted how often it did not come within 8 of one.
3. **The rule `raid`:**
   - go to the mineral line when nobody is in reach;
   - shoot the worker in range with the least health, before any defender;
   - step back from a defender that can hit, as `step-back` does, but around him and not away from the workers, if there is room;
   - leave when the unit has less than 40% of its health, or when the defenders that can hit it are worth more than our units near it. Who leaves does not turn around.
   
   40% and "worth more" are first guesses. The rule may be changed once on other starts, then it is judged on new ones.

*Written as `raid` in `skills.py` and `lessons.py`, tested without the game:* it needs only the mission *raid* with the middle of the mineral line as its place, and what each unit sees. Three things it does that are not above:

- It walks past defenders that can not hit it yet, instead of fighting them on the way.
- With only defenders left to shoot it plays like `step-back`.
- It has no memory. Who left because of the defenders comes back once they are out of reach; who left because it is hurt stays away, but a Reaper heals by itself and then returns. If that costs us raids, the replays show it.

## What decides, 90 starts for each raid and player

| Result | What follows |
|---|---|
| Over the six raids, the rule is at least 20 ahead of our best model in net value, range above 0, and not worse than -10 in the two where it is better not to go in | There is something to teach: a plan for a lesson, with raids as a small share **of the decisions** and not of the battles. In the Reaper work they were 30% of the battles and about 70% of the decisions |
| The rule is not ahead, and our best model is above 0 | Raids work without a lesson. They become a test that every new model plays |
| Neither is above 0 | The rule is not good enough to teach. Replays show why, and it is changed once |

- *Only for some units:* if the rule is ahead with one kind of raider only, that one is taught.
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
