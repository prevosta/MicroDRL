# How good Terran players' units fight

Written on 2026-12-27. It asks what professional Terran players' units do in fights that our rules and models do not, or do differently. The full tables are in [pro-play-tables.md](pro-play-tables.md).

**In short**

- *Stepping back:* our models already do it far more than the players. With a melee enemy nearest, the players' Marines move in 22% of their reload, ours in 62 to 66%.
- *Targets:* the players mostly shoot the nearest enemy and hardly look for the weakest. Our models shoot the weakest clearly more often (45 to 54% for Marines, against 26%).
- *Marauders:* the players' shoot the most expensive enemy in 50% of the cases, ours in 10 to 20%, less than by chance (about 40%). Whether the players' choice is more than chance (37%) is not certain. This is the difference most worth a test.
- *Banelings beside Zerglings* get fewer shots than by chance, from the players and from our models.
- *Workers beside other enemies* are mostly left alone by Marines and Marauders.
- *Hurt units:* no clear sign that the players pull hurt Marines or Marauders out of a fight.
- *Tanks* stand about 4.6 behind the middle of the infantry, Medivacs about 2.3.

**This shows what players do, not what wins.** A person cannot move every unit after every shot, and nothing here compares results. The kiting rule moves for 95% of the reload and won 79.5% against 62.2% on 672 same starts (measured by Curriculum, for Marauders, Reapers, Hellions, Ghosts and Tanks alone). So a difference from the players is a reason to test something, never a reason to change it.

## Where it comes from

26 games of HomeStory Cup XIX (2019), played again in game version 4.9.2 and written down every 4 frames in the fights: 16 against Zerg, 8 against Protoss, 2 between Terrans. The players are uThermal (8 games), Bunny (8), InZaNe (5), Kas (3), Clem (3) and souL (1); the two Terran games count for both players. A 27th game had no fight that was large enough.

- *Ranges* are 95% and redraw whole games, because the fights of one game are alike. Below 5 games there is only a number.
- *Ours* is one test replay each of `army/steady`, `army/stim` and `army/careful`, with 24 fights. Their ranges redraw fights, as each is a new start.
- *"By chance"* is what a unit would do that picks at random among the enemies in its range.

**Ours and theirs are not the same fights.** Ours are in the open, in version 4.10, without bases, workers, Tanks or Medivacs. Rows for those have no number of ours. The mixes of enemies differ too, so compare each share with its own chance, not directly with the other side.

## Stepping back

Share of the reload in which a unit moves, in any direction, and how much further it then is from where the nearest enemy stood:

| Unit | Nearest enemy | Players: moving | Players: further back | `army/steady`: moving | `army/steady`: further back |
|---|---|---|---|---|---|
| Marine | melee | 22% (19 to 25) | 0.04 (0.01 to 0.08) | 66% (60 to 73) | 0.97 (0.80 to 1.15) |
| Marauder | melee | 30% (26 to 33) | 0.18 (0.10 to 0.31) | 67% (55 to 78) | 1.54 (1.11 to 2.01) |
| Marine | shoots, shorter range | 28% (19 to 35) | -0.04 (-0.08 to -0.01) | 4% (1 to 6) | -0.01 (-0.03 to 0.01) |
| Marauder | shoots, shorter range | 45% (27 to 56) | 0.02 (-0.39 to 0.10) | 10% (5 to 21) | 0.04 (-0.07 to 0.15) |
| Marine | same or longer range | 32% (25 to 40) | -0.21 (-0.28 to -0.13) | 34% (26 to 44) | -0.07 (-0.11 to -0.03) |
| Hellion | melee | 53% (48 to 58) | 1.63 (1.00 to 2.15) | – | – |
| Reaper | melee | 44% (35 to 47) | 0.59 (0.11 to 1.02) | – | – |
| Cyclone | melee | 36% (20 to 51) | 0.07 (-0.09 to 0.22) | – | – |

`army/stim` and `army/careful` are like `army/steady` here: 62% for Marines against melee, 3 to 4% against shorter range.

- *When they move, they move at once:* the players' Marines about 0.12 s after the shot, Hellions 0.34 s. We look every 0.18 s, so these times are rough.
- *Closer enemies do not make Marines step back more.* They move in 13% of the reload with a melee enemy below distance 1, and in 28% between 4 and 5. When it has reached them, they stand and shoot.
- *Against enemies that shoot, the movement is not backwards.* With an enemy of the same or longer range they end up closer.

Only where the kiting rule acts, with an enemy of shorter range (by more than 0.5) within 2 of hitting the unit:

| Unit | Players: moving | Players: further back |
|---|---|---|
| Hellion | 48% (45 to 53) | 1.81 (0.87 to 2.69) |
| Reaper | 43% (32 to 53) | 1.04 (0.55 to 1.30) |
| Cyclone | 31% (16 to 53) | 0.08 (-0.23 to 0.28) |
| Marauder | 30% (25 to 33) | 0.25 (0.11 to 0.47) |
| Marine | 20% (15 to 24) | 0.07 (0.04 to 0.11) |
| Siege Tank, not sieged | 14% (7 to 24) | 0.06 (-0.02 to 0.13) |

## Targets

With two or more kinds of enemies in range:

| Unit | Who | The weakest (by chance) | The nearest (by chance) | The most expensive (by chance) |
|---|---|---|---|---|
| Marine | players | 26%, 22 to 30 (20%) | 67%, 60 to 73 (24%) | 32%, 26 to 37 (33%) |
| Marine | `army/steady` | 45%, 33 to 61 (18%) | 52%, 37 to 66 (27%) | 19%, 11 to 26 (35%) |
| Marauder | players | 28%, 23 to 44 (28%) | 66%, 58 to 70 (30%) | 50%, 32 to 57 (37%) |
| Marauder | `army/steady` | 56%, 40 to 69 (18%) | 59%, 48 to 69 (28%) | 20%, 11 to 29 (39%) |
| Siege Tank | players | 24%, 21 to 29 (18%) | 49%, 42 to 56 (20%) | 33%, 26 to 41 (32%) |

An enemy can be more than one of these at once. The players' Marauders are only 8 games, and their range for the most expensive (32 to 57%) still includes chance (37%).

Pairs, as the share of shots at the first of the two when one of them is shot. Only pairs of 5 or more games have ranges:

| Both in range | Players, at the first | By chance |
|---|---|---|
| Baneling or Zergling | 22% (16 to 26) | 33% (26 to 39) |
| Immortal or Stalker | 76% (67 to 84) | 44% (28 to 53) |
| Stalker or Zealot | 29% (17 to 47) | 46% (37 to 56) |
| Sentry or Zealot | 13% (4 to 28) | 31% (24 to 40) |
| Immortal or Zealot | 25% (16 to 43) | 39% (23 to 45) |
| Queen or Zergling | 29% (25 to 35) | 24% (22 to 27) |

In our two fights with Banelings and Zerglings, `army/steady` shot Banelings in 20% of the cases, by chance 35%.

- *Changing targets:* when the enemy still lives, the next shot goes at the same one in 81% (78 to 84) of the Marines' cases and 76% (71 to 78) of the Marauders'. For `army/steady` it is 70% (58 to 81) and 74% (61 to 82), so no clear difference.
- *Workers with other enemies in range:* Marines shoot workers in 21% (15 to 25) of the cases, by chance 53%. Marauders in 3% (4 games). Hellions, which often come for the workers, in 80% (53 to 95), by chance 60%.

## Hurt units

How far a unit went back in the 2 seconds after it fell below 35% of its health, next to the healthy units beside it:

| Unit | Hurt | Healthy beside it | Alive after 2 s | Alive at the end |
|---|---|---|---|---|
| Marine | 0.66 (-0.16 to 1.46) | 0.58 (0.18 to 1.08) | 25% (21 to 30) | 14% (10 to 19) |
| Marauder | 0.32 (-0.42 to 2.18) | -0.26 (-0.83 to 1.27) | 40% (18 to 47) | 23% (6 to 27) |
| Hellion | 3.40 (0.88 to 4.44) | 2.42 (0.82 to 3.26) | 25% (20 to 37) | 6% (3 to 13) |
| Siege Tank | -0.19 (-2.10 to 0.96) | -0.10 (-0.91 to 0.57) | 9% (3 to 17) | 7% (2 to 13) |

No kind of unit clearly leaves more than its healthy neighbours. The distance is known only for units that lived for 2 seconds, which most did not. That makes hurt units look better at leaving than they are, and still nothing shows. Cyclones have too few cases to say. About 4% of the Marines were in a Medivac 2 seconds later.

Our models show no clear difference at 35% either, for example `army/steady`'s Marines: 0.72 (0.12 to 1.47) against 0.59 (0.12 to 1.18). None of them was taught to pull hurt units out.

## Stimpack, spread, and what stands behind

- *Stimpack:* Marines take it at 95% health, and often early: only 37% (29 to 46) of the time with an enemy within 6, and 28% of the time with nobody within 14. `army/stim` has an enemy within 6 in 80% (66 to 93) of its uses. Players also use it to run between places, which our fights do not have.
- *Spread:* the players do not stand further apart when Banelings are near. The next unit is 0.75 away (0.72 to 0.80), and 0.77 (0.73 to 0.81) without any splash near. `army/steady` stands at 0.80 (0.76 to 0.84). This is a middle value once a second; a split in the last half second before the Banelings arrive would not show.
- *Behind the middle of the infantry:* Tanks 4.6 (3.2 to 5.8), Medivacs 2.3 (1.6 to 2.9). Of the Tanks near fights, 70% were sieged.

## What could be tested

1. **Marauders and value.** The players' Marauders tend to shoot what is expensive, and prefer Immortals to Stalkers. Ours avoid the expensive enemy. The trade rule in `trade.py` already weighs value, so its results will say whether that pays.
2. **Moving while enemies of shorter range shoot.** The players' Marines and Marauders move there, ours hardly do. But the players gain no distance by it, so it may only be walking to a better place.

## What to be careful about

- Six players of one tournament in 2019, and uThermal and Bunny are 16 of the 26 games.
- The enemy is recorded only while the player could see it. Buildings without weapons are not recorded, so shots at them are left out.
- 4 frames are 0.18 s. Shorter movements are missed, and a target that changed within them can be wrong.
- There are many comparisons here, so one that is just outside chance can be luck.

## How to run it again

The game image is built from `pro.Dockerfile`. The recordings are in `runs/pro-replays/fights` (not in git), with `jobs.json` and `jobs_ours.json`.

    python pro_jobs.py armies.jsonl PACK PACK_IN_CONTAINER jobs.json GAME...     which moments to record
    python pro_record.py OUT jobs.json                     in the game container, about 1 minute a game
    python pro_play.py runs/pro-replays/fights/????????-*.npz > measures.jsonl
    python pro_play_table.py measures.jsonl                --by-fight for our own replays
