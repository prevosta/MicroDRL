# The armies of real Terran fights

Written on 2026-12-27 for step D of section 18 in `training-proposals.md`: which mixed armies are worth lessons, because real games have them.

**In short**

- *Marines + Siege Tanks* is the mix to start with: it is in the fights of 52% of the games against Zerg, 69% against Protoss, 93% against Terran.
- Against Protoss it is *Marines + Marauders* (76% of the games), later with Ghosts, Widow Mines, Liberators or Vikings.
- *Marauders with Marines and Tanks* are common against Protoss (47%), less so against Zerg (22%) and Terran (10%).
- *Hellbats + Thors* are rare: 7% of the games against Zerg, none against the others.
- *Widow Mines and Liberators beside Marines and Marauders* are missing in our plan and more common than most of what is in it.
- Medivacs are nearly always there, with about 2 to 4 of them. A mix without them is not what is played.
- From minute 8, Stimpack is there in 96% or more of the fights with Marines or Marauders, and level 1 weapons in 79 to 94%.

## Where it comes from

1,195 tournament replays of 2017 to 2019 (SC2ReSet 2.0.0, in `runs/pro-replays`), 535 of them with a Terran, all from professional players. A fight is a group of deaths, of fighters or workers, with less than 8 seconds and 12 cells between one and the next. Counted here are 5,452 fights in 513 games in which 500 or more of value was seen on each side. A fight of two Terrans is counted once for each of them.

The scripts: `pro_fights.py` reads the replays in a container without network, `pro_fights_table.py --families` gives the tables of pairs, and `pro_fights_planned.py` the table of the plan and the upgrades.

**Shares are of games,** as in "in at least one fight of the game, this made up a tenth of our value or more". One long game can have twenty fights with the same army, so shares of fights would say less.

## How sure "in the area" is

A replay without the game gives a unit's place only when it is born, kills or dies, and every 15 seconds if it dealt or took damage. So each army is given as what was *seen* there, and what lived with *nothing known* about it:

| Share of the living army's value | Seen in the fight | Nothing known | Reported elsewhere |
|---|---|---|---|
| Terran | 48% | 20% | 33% |
| Enemy | 46% | 26% | 28% |

- *What is seen was there, or close to it.* A unit reported up to 15 seconds after the fight counts if it can have walked there from it, so a few may be from a fight nearby.
- *What is seen is not all.* Of units that died late in a fight, so that were surely there, an earlier report in the same fight had shown 67%. Units that live to the end without firing are missed more often.
- *The middle army* is worth 2,000 as seen, and about 3,200 if all with nothing known were there too. The real one is between.
- *Kinds of units are safer than their numbers, but not certain:* if all units with nothing known were there too, the kind of army would stay the same in 66% of the fights for Terran and 55% for the enemy.
- *Medivacs, Ravens and Observers are missed most,* as they hardly deal or take damage. In fights with Marines or Marauders from minute 6, a Medivac is seen in 42 to 56%, and seen or with nothing known in 74 to 93%.

## What we planned, against what is played

Share of games, by enemy. "Minute" is the middle one of the fights, on the game's clock.

| Mix | Zerg (261 games) | Protoss (210) | Terran (42) | Minute | In step D |
|---|---|---|---|---|---|
| Marines, Siege Tanks (Marauders or not) | 52% | 69% | 93% | 8 to 11 | only with Marauders |
| Marines, Marauders | 31% | 76% | 10% | 10 to 15 | with Medivacs |
| Marines, Marauders, Siege Tanks | 22% | 47% | 10% | 9 to 14 | yes |
| Marines or Marauders, Widow Mines | 17% | 47% | 2% | 9 to 12 | **no** |
| Marines or Marauders, Liberators | 21% | 36% | 31% | 12 to 16 | **no** |
| Marines or Marauders, Ghosts | 6% | 35% | 0% | 14 to 20 | yes |
| Marines, Vikings | 13% | 45% | 86% | 11 to 17 | landed only |
| Hellions, Cyclones | 26% | 1% | 31% | 6 to 12 | yes |
| Hellions, Reapers | 18% | 4% | 31% | 4 to 5 | for goal 2 |
| Battlecruisers | 20% | 0% | 10% | 12 to 22 | no |
| Hellbats, Thors | 7% | 0% | 0% | 16 | yes |

Vikings were counted in the air and landed together. Most stand against Colossi, Tempests or other Vikings, so this does not show that landed ones are common. Tanks or Thors carried by Medivacs, and repair in a fight, cannot be seen in these records. Four or more SCVs were seen in about 20% of the fights, mostly not early, and it is not known whether they fought or were only hit.

## The most common real fights

Each row is a pair of army kinds. A kind has a seventh or more of the value. The armies are those of one real fight, the nearest to the middle of its row, as seen. So Medivacs and some others are too few in them. *Trade* is value killed minus lost, for each 100 of ours that was seen there. Its 95% range draws whole games again.

**Against Zerg**

| Ours | Theirs | Fights in games | Minute | Trade |
|---|---|---|---|---|
| 15 Marines, 1 Medivac | 18 Zerglings, 3 Queens | 83 in 48 | 7-10 | +20 (12 to 30) |
| 19 Marines, 2 Siege Tanks | 40 Zerglings, 10 Banelings | 62 in 38 | 8-11 | +2 (-3 to 9) |
| 16 Marines | 22 Zerglings, 1 Baneling | 50 in 35 | 8-10 | +5 (0 to 11) |
| 24 Marines, 1 Siege Tank, 1 Medivac | 26 Zerglings, 3 Queens, 3 Banelings | 47 in 32 | 8-9 | +34 (26 to 45) |
| 6 Hellions | 12 Zerglings, 4 Queens | 37 in 30 | 5-7 | +29 (13 to 46) |
| 6 Cyclones, 6 Hellions | 10 Roaches, 3 Ravagers | 41 in 25 | 10-14 | -6 (-14 to 0) |
| 8 Cyclones, 8 Hellions | 19 Zerglings, 5 Ravagers, 2 Roaches, 2 Banelings | 57 in 21 | 11-14 | 0 (-6 to 12) |
| 46 Marines, 3 Siege Tanks, 1 Medivac, 1 Reaper | 52 Zerglings, 8 Hydralisks, 7 Banelings, 2 Queens | 44 in 20 | 10-12 | +4 (-6 to 16) |
| 18 Marines, 3 Siege Tanks | 13 Roaches, 7 Ravagers | 35 in 17 | 9-13 | +1 (-11 to 11) |

Also common: 2 Battlecruisers against 7 Queens (47 fights in 27 games) or 3 against 11 Corruptors (47 in 19), and Marines against Zerglings with Mutalisks (27 in 17).

**Against Protoss**

| Ours | Theirs | Fights in games | Minute | Trade |
|---|---|---|---|---|
| 10 Marines, 3 Marauders, 1 Widow Mine | 7 Stalkers | 106 in 63 | 8-12 | +6 (-4 to 18) |
| 18 Marines, 6 Marauders | 6 Stalkers, 6 Zealots, 1 Colossus, 1 Immortal, 1 High Templar, 1 Sentry | 85 in 52 | 9-12 | +8 (-2 to 18) |
| 15 Marines, 2 Siege Tanks, 1 Marauder | 6 Stalkers | 47 in 32 | 6-9 | -7 (-15 to 3) |
| 6 Marines, 5 Marauders, 3 Widow Mines, 1 Medivac | 6 Stalkers, 1 Zealot, 1 Observer | 43 in 29 | 8-10 | +8 (0 to 20) |
| 6 Marines, 6 Marauders, 1 Siege Tank | 6 Stalkers, 1 Colossus, 1 Zealot | 46 in 29 | 8-10 | +2 (-8 to 16) |
| 16 Marines, 14 Marauders, 4 Ghosts | 7 Stalkers, 5 High Templars, 2 Immortals, 4 Zealots, 1 Sentry, 1 Observer | 41 in 22 | 12-16 | +3 (-5 to 13) |
| 16 Marines, 5 Marauders, 2 Ghosts, 1 Medivac | 11 Stalkers, 8 Zealots, 2 Immortals, 2 Sentries, 1 Archon, 1 Oracle, 1 Disruptor | 28 in 21 | 11-14 | -3 (-18 to 10) |
| 19 Marines, 8 Marauders, 4 Vikings, 1 Widow Mine | 8 Stalkers, 6 Zealots, 1 Colossus, 2 Sentries | 27 in 20 | 10-13 | +8 (-3 to 25) |

**Against Terran** (only 42 games, one row for each pair)

| Ours | Theirs | Fights in games | Minute | Trade |
|---|---|---|---|---|
| 18 Marines, 5 Siege Tanks, 3 Vikings | 25 Marines, 5 Siege Tanks, 2 Medivacs | 32 in 18 | 9-13 | +8 (-6 to 26) |
| 29 Marines, 2 Siege Tanks, 1 Medivac | 21 Marines, 2 Siege Tanks | 27 in 16 | 9-13 | 0, as both sides count |
| 40 Marines, 8 Vikings, 4 Siege Tanks | 19 Marines, 5 Vikings, 4 Siege Tanks, 1 Raven | 24 in 15 | 10-13 | 0, as both sides count |
| 21 Marines | 14 Marines, 3 Siege Tanks | 17 in 10 | 10-14 | +8 (-7 to 32) |

## Upgrades known in fights with Marines or Marauders

| | Zerg, minute 6-8 | 8-11 | 11-15 | Protoss, 6-8 | 8-11 | 11-15 | Terran, 6-8 | 8-11 | 11-15 |
|---|---|---|---|---|---|---|---|---|---|
| Stimpack | 83% | 98% | 99% | 61% | 96% | 100% | 38% | 99% | 100% |
| Combat Shield | 40% | 89% | 98% | 45% | 89% | 99% | 7% | 65% | 95% |
| Concussive Shells | 0% | 9% | 38% | 18% | 70% | 82% | 0% | 2% | 6% |
| Infantry weapons 1 | 36% | 94% | 99% | 42% | 87% | 99% | 10% | 79% | 99% |
| Infantry armor 1 | 24% | 89% | 98% | 0% | 51% | 97% | 1% | 72% | 99% |

The enemy, in all fights of minute 8 to 11: Zergling speed 98%, Baneling speed 62%, melee attack 1 60%, ground armor 1 65%; Charge 72%, Blink 68%, Protoss ground weapons 1 67%.

## What we suggest for step D

A proposal, for Curriculum to decide. Numbers of units still have to be sized as in step A.

1. *First, Marines + Siege Tanks + Medivacs,* with Stimpack and Combat Shield, against Zerglings + Banelings, and against Marines + Siege Tanks. Marauders only in the version against Protoss.
2. *Then Marines + Marauders + Medivacs* against Stalkers + Zealots with a Colossus or an Immortal.
3. *Marines + Marauders + Ghosts* against Stalkers, Zealots, Immortals and High Templars, as planned.
4. *Add Marines + Marauders + Widow Mines* against Stalkers + Zealots. It is as common there as the Tank mix.
5. *Hellions + Cyclones* against Roaches + Ravagers, as planned. The Cyclone has changed since 2019, so its share today is not known.
6. *Hellbats + Thors last,* or not at all.
7. *Enemies should be mixed too.* Queens stand with the Zerglings in most early fights against Zerg, and none of the enemies in our goal 1 test has them.
8. *Level 1 weapons and armor on both sides* would fit minute 8 and later.

## What this does not say

- *It is an old game.* The replays are from versions 3.19 to 4.10. Costs, the Cyclone and other units have changed, and today's players may choose other mixes. The most common armies of a race probably changed less than the numbers, but that is a guess.
- *The trade does not say how good an army is.* Players choose when to fight, a third of the enemy's army may stand outside the count, and a fight with losses on one side only is counted as well as an even one. Where the range includes 0, nothing is shown.
- *Not only open fights:* in 28% of the fights we have a base or defensive buildings near, in 36% only the enemy does, and 35% are in the open.
- *The best players only:* with the 13 best known Terrans alone the most common mixes stay the same: Marines + Siege Tanks against Zerg, Marines + Marauders against Protoss. Widow Mines and Ghosts are more common with them than Tanks against Protoss.
- *Prices* are written down from general knowledge of today's game, not read from it, and not from the replays' versions. A worker counts 100.
- *Illusions* of Sentries may be counted as units. That was not looked at.
