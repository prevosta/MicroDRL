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

[ranged_probe.py](ranged_probe.py). 10 Marines, and 10 Marines + 5 Marauders, on both sides, 288 fights each way,
same starts, hidden enemies as in training. "fourth" and "fifth" each play as they are, and with one part replaced:

| Part replaced | Tests |
|---|---|
| attack-move until the first enemy is in range | arriving one by one |
| always shoot when loaded and in range | backing off |
| always aim at the weakest in range | not focusing |

It also tells how many of ours shoot within a second of our first shot, the life lost on both sides three seconds after it, and how
often it moves with a loaded weapon. Attack-moving and `focus-fire` play the same starts. **Fixed now:** a part explains the loss if
replacing it alone wins at least 10 points more, with the 95% range above 0.

## The result

Won of 288 fights each way on Ley Lines, Persephone and Pylon, hidden enemies, most likely actions. In brackets: the 95% range of the
difference from the model as it is, in points.

| | "fifth": 10 Marines | "fifth": 10 Marines + 5 Marauders | "fourth": 10 Marines | "fourth": 10 Marines + 5 Marauders |
|---|---|---|---|---|
| As it is | 68% | 56% | 39% | 42% |
| Attack-move until contact | 65% (-10 to +3) | 59% (-3 to +10) | 35% (-10 to +3) | 38% (-10 to +3) |
| Always shoot when loaded | 69% (-1 to +3) | 61% (-1 to +12) | 39% (no change) | 42% (no change) |
| Always aim at the weakest | 74% (0 to +13) | **69% (+6 to +19)** | 43% (-2 to +10) | 44% (-4 to +9) |
| Attack-moving | 50% | 54% | same starts, not repeated | |
| `focus-fire` | 60% | 46% | same starts, not repeated | |

- **"fourth": none of the three explains its losses.** It never moves with a loaded weapon there, arriving together does not help, and
  neither does better aim.
- **"fifth" with Marauders: aim is a cause,** by the limit set beforehand: +12 points. With Marines only it is +7, below the limit.
- **What sets "fifth" apart:** between shots, with an enemy in range, it moves or waits in 23% and 21% of decisions, "fourth" in 0.0%
  and 0.2%. And 62% of its Marines shoot within a second of the first shot, against 46%. Whether that movement is what wins is not
  tested; it is the next part to replace.
- **"fifth" aims worse than "fourth"** with Marauders, 55% against 75% of its loaded shots at the weakest, and still wins more. As in the
  third run, a training found better movement and lost aim on the way.

## Is it the movement between shots?

Written before the test. The same 288 fights, but only the play between shots is replaced: not loaded, and an enemy in range.

| | "fifth" | "fourth" |
|---|---|---|
| still: where it would move or wait, it stands and attacks the weakest | yes | it never moves there |
| borrow: it does what the other model would do | plays like "fourth" there | plays like "fifth" there |

**Fixed now:** the movement is a cause if "still" loses at least 10 points, or "borrow" loses ("fifth") or gains ("fourth") at least 10
points, with the 95% range leaving out 0. The two fights are judged apart.

"sixth" (as "fifth", with a smaller entropy bonus) is played too, borrowing from "fifth", with the limit of "fourth": a gain of at least
10 points. Also written before the test.

### The result

**Yes, the movement between shots is a cause, in both fights.** Won of 288 fights each, in brackets the 95% range of the difference from
the model as it is, in points. Bold: meets the limit.

| | "fifth": 10 Marines | with 5 Marauders | "fourth": 10 Marines | with 5 Marauders | "sixth": 10 Marines | with 5 Marauders |
|---|---|---|---|---|---|---|
| As it is | 68% | 56% | 39% | 42% | 60% | 61% |
| Still | **53% (-21 to -8)** | **40% (-23 to -9)** | 38% (-6 to +4) | 41% (-7 to +6) | 45% (-22 to -9) | 39% (-29 to -15) |
| Borrow | 59% (-16 to -2) | **44% (-19 to -5)** | **52% (+7 to +20)** | 49% (0 to +15) | 59% (-8 to +5) | 57% (-11 to +3) |

"sixth" had a limit for "borrow" only; its "still" was not judged beforehand.

- **It is stepping back.** Nearly all the movement goes away from the nearest enemy. Share of decisions between shots, as it is:

| | "fourth" | "fifth" | "sixth" |
|---|---|---|---|
| Steps away: 10 Marines / with Marauders | 0.0% / 0.2% | 23% / 21% | 20% / 16% |
| Sideways, toward or waits | 0% / 0% | 0.4% / 0.7% | 0% / 0.1% |
| Loaded shots at the weakest | 70% / 75% | 68% / 55% | 59% / 48% |

- **It is about half of what "fifth" gained on "fourth":** borrowing gives "fourth" 14 of the 29 points it is behind with Marines, and 8 of
  the 15 with Marauders (this one misses the limit). The rest is not explained.
- **"sixth" did find the movement.** It borrows nothing useful from "fifth" and loses 16 and 22 points when it stands. Over both fights
  together it wins 61%, "fifth" 62%.
- **"sixth" aims worst of the three.** Better aim gained "fifth" 7 and 12 points; it was not tried on "sixth".
- Limits of the test: "still" and "borrow" can also change the target attacked between shots, not only the movement.

## How much would better aim give "sixth"?

Written before the test. "sixth" as it is, and always aiming at the weakest in range when loaded, 288 fights each way, same starts and
settings as above. **Fixed now** (by Curriculum): if both equal fights together gain at least 5 points, with the 95% range above 0, the
next training teaches "sixth" only the aim. Otherwise it gets the whole kiting rule as its teacher in the equal fights.
12 Marines + 4 Marauders against 7 Zealots + 3 Stalkers is played too, to see whether aim should be taught there. It has no limit.

### The result

**The limit is met: +8.9 points over both equal fights together (+4.4 to +13.3).** Most of it comes from the Marines.

| | As it is | Always aim at the weakest | Difference |
|---|---|---|---|
| 10 Marines | 60% | 74% | +14 (+8 to +20) |
| 10 Marines + 5 Marauders | 61% | 65% | +4 (-3 to +10) |
| 12 Marines + 4 Marauders vs 7 Zealots + 3 Stalkers | 94% | 97% | +2 (-1 to +5) |

- With Marauders the gain alone is not shown to be more than chance.
- Against Zealots and Stalkers there is little left to win, and no gain is shown. "sixth" moves or waits in 36% of loaded decisions
  there, which this test leaves alone.
- Among enemies with equally little life, the test takes the first in the list. A lesson that breaks ties differently may give something else.

## What did "seventh" lose?

Written before the test. The lessons gave "aimed" the aim (68% of the equal fights, "sixth" 61%); "seventh", trained on from it, lost
the gain (58 to 63% at its snapshots). "aimed" and "seventh" at 0.8 and 4.0 million play the two equal fights as they are, 288 each, same
starts as above: a description of aim and steps. "seventh" at 4.0 million also plays with the aim replaced. **Fixed now:** lost aim explains
the loss if its share of loaded shots at the weakest falls back near "sixth" (59% and 48%), and replacing the aim gains at least 5 points
over both fights together, with the 95% range above 0.

### The result

**It lost the aim, and that explains the loss:** both parts of the limit are met. 288 fights each, "sixth" from the tests above.

| 10 Marines / with 5 Marauders | "sixth" | "aimed" | "seventh" 0.8M | "seventh" 4.0M | "seventh" 4.0M, aim replaced |
|---|---|---|---|---|---|
| Won | 60% / 61% | 68% / 62% | 63% / 51% | 58% / 58% | 72% / 65% |
| Both together | 61% | 65% | 57% | 58% | **69%, +10.9 (+6.4 to +15.5)** |
| Loaded shots at the weakest | 59% / 48% | 66% / 55% | 62% / 51% | 61% / 50% | replaced |
| Steps away between shots | 20% / 16% | 20% / 17% | 19% / 16% | 14% / 12% | 14% / 12% |

- **The aim faded early:** more than half of what the lessons gave was gone at 0.8 million, while the steps were still the same.
- **The rest of its play is not worse for winning:** with the aim replaced "seventh" wins 69%, "sixth" 70%.
- **It also steps back less at 4.0 million.** No cost of that shows here, but stepping back wins fights, so it should not go on.
- **The lessons gave only part of the aim:** "aimed" is far from always shooting at the weakest. Holding a policy near "aimed" keeps
  what it has; it does not give the rest.

## How much is there to gain for "aimed"?

Written before the test: step 0 of section 12 of the [training proposals](../training-proposals.md). "aimed" as it is, with every loaded
shot at the weakest, and the same with a loaded unit that always shoots when an enemy is in range. 288 fights each way, same starts as
above. The plan goes on only if better aim gains at least 5 points over the two equal fights together, with the 95% range above 0.
20 Marines on both sides, and 12 Marines + 4 Marauders against 7 Adepts + 3 Stalkers, are played too and have no limit.

### The result

**The limit is met: +8.7 points over the two equal fights together (+4.4 to +13.0 of 576).** 288 fights each, in brackets the 95% range of
the difference from "aimed" as it is, in points.

| | As it is | Always the weakest | The same, and always shooting when loaded |
|---|---|---|---|
| 10 Marines | 68% | 78% (+5 to +16) | 78% (+5 to +16) |
| 10 Marines + 5 Marauders | 62% | 69% (0 to +13) | 69% (0 to +13) |
| 20 Marines | 47% | 65% (+12 to +24) | 62% (+9 to +22) |
| 12 Marines + 4 Marauders vs 7 Adepts + 3 Stalkers | 54% | 62% (+1 to +15) | 69% (+8 to +22) |

- **Aim matters most with 20 Marines,** a fight it was never taught.
- **Held fire is not the main cause against Adepts:** it moves or waits in 2.3% of its loaded decisions there. Always shooting gains 6.9
  points on top of the aim (-0.1 to +14.0), which is not shown to be more than chance. In the equal fights it adds nothing.
