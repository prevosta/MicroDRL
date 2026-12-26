# Why "fourth" loses equal fights against ranged enemies: what is known, and what to measure on "fifth"

**What is known.** With hidden enemies, "fourth" wins 42% of 288 equal Terran fights against an attack-moving army (36 to 47%):
10 Marines 40%, 20 Marines 40%, 10 Marines + 5 Marauders 45%. Attack-moving itself wins 45 to 58% there, `focus-fire` 62% and 63% with
10 and 20 Marines (144 fights each), 56% and 54% in a later test of 48 each. It loses the same at open places, chokes and ramps.

**Backing off is not a habit against one ranged enemy.** Asked about recorded situations with the Stalker, most likely action
([ranged_ask.py](ranged_ask.py), no game):

| "fourth" at 5.0 million | Stalker is the only one left | A Zealot is nearest |
|---|---|---|
| Loaded, in range: moves away | 0% of 47 | 10% of 1,004 |
| 1 to 10 frames before it is loaded: moves away | 1% of 368 | 57% of 4,327 |
| Just shot: moves away | 0% of 100 | 65% of 1,248 |

So it tells ranged from melee enemies. But it has only ever met one ranged enemy, and these situations come from the copy's fights.
Ten Marines at once are new to it, and it may do something else there.

**Poor aim alone explains only half.** It would make "fourth" worse than `focus-fire`. To be worse than attack-moving, it must also waste
shots or meet the enemy badly. That is reasoning, not measured.

**Arriving one by one is open.** One hint: loaded with nothing in range, "fourth" orders an attack on one chosen enemy in 35% of the 65
situations with the Stalker alone (the rule: never). That may pull units forward one at a time.

## The test, after "fifth"

[ranged_probe.py](ranged_probe.py), written and not yet run. 10 Marines, and 10 Marines + 5 Marauders, on both sides, 288 fights each way,
same starts, hidden enemies as in training. "fourth" and "fifth" each play as they are, and with one part replaced:

| Part replaced | Tests |
|---|---|
| attack-move until the first enemy is in range | arriving one by one |
| always shoot when loaded and in range | backing off |
| always aim at the weakest in range | not focusing |

It also tells how many of ours shoot within a second of our first shot, the life lost on both sides three seconds after it, and how
often it moves with a loaded weapon. Attack-moving and `focus-fire` play the same starts. **Fixed now:** a part explains the loss if
replacing it alone wins at least 10 points more, with the 95% range above 0.
