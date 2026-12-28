# Facts measured during the Reaper work (2026-12-24 and 25)

The scripts and result files named here are on the branch `reaper-master` or in `runs/`, which is not in git.

## Raw unit data (StarCraft II 4.10, one Reaper against one Zealot)

- **Visible for our unit:** position, facing, radius, health, weapon cooldown, orders, buffs.
- **Visible for enemies:** position, facing, radius, type, health, shield, buffs.
- **Hidden for enemies:** weapon cooldown stayed 0, orders stayed empty and the engaged target never named our Reaper, even while the Zealot was hitting it.
- **By type, from game data:** speed, armor, and weapon range, damage, attacks and period. Reaper: speed 3.75, range 5. Zealot: speed 2.25, range 0.1.
- **Grenade:** a thrown KD8 charge appeared as unit type 830 for 6 decisions (24 game frames). The cooldown is 320 game frames.
- **Turning:** the Reaper faces a new direction within 1 to 2 game frames.

## Terrain

Walkable area is x 12-60, y 16-40: an empty 48 x 24 rectangle at a single height.

## Evidence on walls

With 3 trainings each, hiding the wall distances cost 22.7 ± 6.8 points of benchmark wins. A first look with one training each (0 against 10 wins of 10 against 1 Zealot) was not conclusive by itself. See `RESULTS.md` on `reaper-master`.

## Reapers on the ladder

Read from the round scripts of the Tier 1 and Tier 2 micro maps, which agree on this:

| Round function | Reaper side | Other side |
|---|---|---|
| `TvTT1R56` | 6 Reapers, 3 Hellions | the same |
| `TvZT1R78` | 10 Reapers | 27 Zerglings with speed |
| a Zerg-against-Terran round | 8 Reapers | 20 Zerglings with speed |

A Reaper never fights alone, and never meets a Zealot.

## All rounds of the micro arena

Read from the script inside `Tier1MicroAIArena_v6`. All 30 rounds were seen in the game on 2026-12-25, with these armies. The upgrades were not checked there.

- A match has 10 rounds. Each setup is played twice in a row, once as attacker and once as defender.
- We get units of our own race; the opponent's race decides the setups.
- One point per round, for whoever kills the other army. When the time runs out, the defender gets the point.
- The timer is 60 game seconds, 960 frames, and starts again whenever a unit kills an enemy.
- In odd rounds player 2 attacks, in even rounds player 1.
- **There is no fog.** The script turns it off at the start (`VisEnable(c_visTypeFog, false)`), also in v3 and in `Tier2MicroAIArena_v1`. Checked in v6 on 2026-12-27, one game as Terran against Terran: in each of the 10 rounds the bot had the whole enemy army in its first observation, 27 to 30 away, and all 6,848 sightings of enemies had `display_type` 1. Viewer saw the same in all 600 rounds of the arena games of that day, 200 against each race. So fights with a revealed map are like the arena, and fights with a hidden map are like real maps.

| Rounds | Against Protoss | Against Terran (same army) | Against Zerg |
|---|---|---|---|
| 1-2 | 14 or 13 Marines, 4 Stalkers | 10 Marines | 5 Marines, 10 Zerglings; then 8, 17 |
| 3-4 | 6 Marauders, 6 Stalkers; then 11, 12 | 8 SCVs, 4 Hellions | 12 or 11 Marines, 5 Roaches |
| 5-6 | 17 or 16 Marines, 7 Zealots, 3 Adepts | 6 Reapers, 3 Hellions | 5 Marauders, 2 Queens, 13 or 14 Zerglings |
| 7-8 | 6 or 5 Marines, 6 Hellions, 5 Zealots, 3 Stalkers | 10 Marines, 4 Hellions, 2 Marauders | 10 Reapers, 27 fast Zerglings; then 8, 20 |
| 9-10 | 10 or 9 Marines, 5 Marauders, 6 Zealots, 5 Stalkers | 10 Marines, 5 Marauders | 10 Marines, 5 Marauders, 25 Zerglings, 10 Banelings |

Our units come first, as a Terran bot. As attacker first, as defender second, where the numbers differ. The last setups have upgrades.

Rounds in which a Terran bot commands each unit, of the 30 in the three matchups: Marines 20, Marauders 12, Hellions 8, Reapers 4, SCVs 2.

## Which fights one Reaper can win (scripted probe)

One Reaper controlled by a script, against enemies ordered to attack it, on the ladder's spawn zones, with the training time limit. **Kite** shoots when ready, backs off otherwise, avoids walls and throws grenades. **Attack** only attacks. These are baselines, not the best possible play. Script: `.scratch/model-inputs/research/fight_probe.py` on `reaper-master`.

| Enemies | Kite wins | Attack wins | How kiting failed |
|---|---|---|---|
| 1 Zealot | 47 of 47 | 0 of 15 | |
| 2 Zealots | 0 of 30 | 0 of 10 | ran out of time |
| 1 Zergling | 47 of 47 | 15 of 15 | |
| 2 Zerglings | 46 of 46 | 0 of 15 | |
| 3 Zerglings | 46 of 46 | 0 of 15 | |
| 4 Zerglings | 31 of 31 | 0 of 10 | |
| 5 Zerglings | 29 of 31 | 0 of 10 | died |
| 6 Zerglings | 34 of 39 | 0 of 12 | died |
| 7 Zerglings | 30 of 38 | 0 of 12 | died |
| 8 Zerglings | 3 of 37 | 0 of 12 | 22 ran out of time, 12 died |
| 10 Zerglings | 0 of 37 | 0 of 12 | 15 ran out of time, 22 died |
| 1 Zealot + 2 Zerglings | 30 of 30 | 0 of 10 | |
| 1 Zealot + 3 Zerglings | 32 of 32 | 0 of 10 | |
| 1 Zealot + 4 Zerglings | 1 of 32 | 0 of 10 | 30 ran out of time, 1 died |
| 1 Marine | 41 of 62 | 20 of 20 | died |
| 1 Marine + 1 Zergling | 43 of 60 | 0 of 19 | died |
| 1 Zealot + 1 Marine | 1 of 60 | 0 of 19 | died |
| 1 enemy Reaper | 0 of 62 | 13 of 20 | died |
| 2 Marines, or 1 Hellion, Roach, Adept, Marauder or Stalker | 0 of 54 or more each | 0 of 17 or more each | died |

Zerglings had no speed upgrade; on the ladder, those facing Reapers do. The enemy Reaper only attacked and threw no grenades.

## Attack-moving in the micro arena (measured on 2026-12-25)

What our side wins when all it does is attack-move (`python ladder_test.py`). Every policy has to beat this.

| Opponent | Rounds per race | Against Terran | Against Protoss | Against Zerg |
|---|---|---|---|---|
| Attack-moving | 300 | 46% | 32% | 14% |
| The game's own AI, very easy | 100 | 60% | 31% | 15% |
| The same, medium | 100 | 64% | 36% | 18% |
| The same, very hard | 100 | 58% | 40% | 17% |
| sharpy-micro-T, 9 games | 90 | 21% | | |

- **Our packed models win 64% of all rounds against attack-moving, attack-moving itself 31%** (`army/steady` and `army/careful`, 300 rounds
  each, 2026-12-27). With only Marines and Marauders 75% and 78%, against 32%. Against sharpy-micro-T they win only 23%
  and 32% of 100 rounds each, attack-moving 21% of 90. Details: `.scratch/army-fights/red-team.md`, part 2.
  `army/solo-6` wins 70% of the 300 rounds against attack-moving (2026-12-28). The clear gain is in the rounds with only Reapers: 10 of 20, before 0.
  `army/solo-7` wins 73% (2026-12-28), no difference to `solo-6` found, also not with only Marauders (24 of 40, `solo-6` 23).
  `army/solo-9` wins 69% (2026-12-28), no difference to `solo-7` found. No round has the Siege Tanks that its lesson was about.
- **On real maps against sharpy-micro-T, with a hidden map, `army/careful` wins 54% of 216 fights, attack-moving 30%** (trade +8 and -18 for
  each 100; the rule kiting-stim 33% and -7; `army/steady` 38% and -8; 2026-12-27). Marines and Marauders only. Details: `.scratch/army-fights/red-team.md`.
  `army/solo-6` wins 56% of the same 216 fights, trade +10 (2026-12-28): no difference to `careful` found, and it keeps its play with Marines and Marauders.
  `army/solo-7` wins 50%, trade +7: within its limit of 5 points against `careful`, with one fight to spare.
  On 216 new starts both won 120. Over all 432 fights `solo-6` has 56% and `solo-7` 53%, trade +9 each: no difference found.
  `army/solo-9` wins 56% of the same 432, trade +11 (2026-12-28): within its limits of 5 points, no difference to `solo-7` found.
- The game's own AI is about as strong as attack-moving, whatever its difficulty. sharpy-micro-T is clearly stronger.
- Against an attack-moving enemy, 13 of the 30 rounds were never won in 30 tries: rounds 5, 6, 7, 9 and 10 against
  Protoss, and all but 3 and 4 against Zerg. Whether they can be won at all is not known.
- A game takes about 12 seconds, or 30 against another bot.

## The map aiarena plays on now (read on 2026-12-25)

aiarena plays requested micro matches on `Tier1MicroAIArena_v6`, not the v3 we train on. The Micro ladder itself closed on 2026-03-17. Read from the map files, not yet checked in the game:

| | v3 (training) | v6 (aiarena) |
|---|---|---|
| Map size | 72 x 56 | 88 x 72 |
| Round timer | 60 game seconds, 960 frames. It starts again whenever a unit is killed by the other side | the same |
| Rounds with Reapers | 6 with 3 Hellions against the same, 10 or 8 against Zerglings | still 6, 10 and 8 Reapers |
| Round script | in `MapScript.galaxy` | in `scripts/*.galaxy` inside the map |

Measured in the game by Inputs (`runs/terrain-comparison/v6/v6.py`, one game of 10 rounds, none with Reapers):

| | v3 | v6 |
|---|---|---|
| Walkable | x 12-60, y 16-40 (48 x 24) | x 19-69, y 23-49 (50 x 26), 4 of its 1,300 cells are not |
| Units start around | x 20 and 52, y 28 | x about 28 and 60, y about 36 |
| Ground | flat | flat, the same height |

So v6 is nearly the same arena, shifted by 7 to 9. Code that has the v3 walls as fixed numbers is wrong there; code that reads them from the map is not. The v6 maps are in `runs/ladder/maps/`, downloaded with the API.

### Opponents we can run ourselves

Of the 129 bots of the two closed micro competitions, 16 publish their zip (list with elo and win rate: `runs/ladder/opponents/downloadable.json`). The seven worth playing are downloaded to `runs/ladder/opponents/`:

| Bot | Race | Elo | Wins | Kind |
|---|---|---|---|---|
| Nani-Z | Zerg | 1993 | 64% | Python |
| sharpy-micro-P | Protoss | 1944 | 65% | Python |
| sharpy-micro-T | Terran | 1880 | 50% | Python, the one we lost to |
| angler | Protoss | 1742 | 40% | Python |
| kiss | Random | 1694 | 33% | Linux program |
| sharpy-micro-Z | Zerg | 1599 | 33% | Python |
| a_move_bot | Terran | 1463 | 17% | Python, attacks blindly: the floor |

The sharpy zips bring their own libraries, built for Python 3.11 to 3.13; our image has 3.12.

In our own fights on real maps (`red_team.py`, 2026-12-27), the three sharpy bots and a_move_bot command the whole enemy army. sharpy-micro-T does so for all three races. kiss never gives an order. angler and Nani-Z were not run: by their code they need the arena's Pylons, and Python 3.11. A second player raises a fight of 30 units from 0.46 s to about 1.1 s, with sharpy to about 3.5 s, and the memory from 1.0 to 2.2 GB. Details: `.scratch/army-fights/red-team.md`.

## Armies on real maps (measured on 2026-12-25)

### Speed and memory

One game, both sides attack-moving with Marines and Marauders, one decision per 4 game frames, on Ley Lines and Pylon. A stand-in network is included, building real inputs and learning are not. A second container ran during part of it.

| Units on the map | Decisions a second, full armies | Decisions a second, whole fights | Our living units, average | Memory |
|---|---|---|---|---|
| 20 | 194 to 206 | 221 to 223 | 5 to 6 | 1.2 to 1.3 GB |
| 40 | 153 to 165 | 186 to 196 | 10 | the same |
| 80 | 106 to 124 | 145 to 170 | 19 to 20 | the same |
| 160 | 54 to 56 | 82 to 86 | 41 to 44 | the same |

Setting up a fight takes less than 0.1 seconds.

### How scripts fare against attack-moving

Fights won, 48 of each, at 12 places on Ley Lines and Torches with the sides swapped. Focus fire: every unit shoots the weakest enemy in range.

| Ours | Enemy | Attack-moving | Focus fire | and stepping back from melee units between shots |
|---|---|---|---|---|
| 10 Marines | 20 Zerglings | 15% | 21% | 100% |
| 10 Marines | 4 Zealots, 1 Stalker | 8% | 23% | 44% |
| 10 Marines, 5 Marauders | 6 Zealots, 3 Stalkers | 81% | 100% | 98% |
| 10 Marines | the same | 58% | 52% | 75%, although it gives the same orders as focus fire here |
| 10 Marines, 5 Marauders | the same | 42% | 50% | 50% |

- **48 fights are too few** to tell two policies apart: see the fourth row.
- **Stepping back when hurt** (below 35% health) won 1 of 48 with 10 Marines on both sides, and 1 of 48 with 5 Marauders more.
- **Neither player has an advantage:** attack-moving on both sides won 46% and 53% of 192 fights each.
- **A few units decide:** attack-moving, 16 Marines won 100% against 28 Zerglings, 29% against 34 and 4% against 40 (24 fights each).

### The reference for goal 1

From `army_test.py`: 72 places on six maps, both sides, 144 fights of each kind. The share our side won. The range in which the true win rate lies is up to 8 points to either side. Files: `runs/tests/army-fights/20261225-105616` to `20261225-114507`, commits f6a8d0f and c142cc5.

| Ours | Enemy | Both attack-move | Ours focus fire | Enemy focuses fire |
|---|---|---|---|---|
| 10 Marines | the same | 51% | 62% | 42% |
| 20 Marines | the same | 47% | 63% | 39% |
| 10 Marines, 5 Marauders | the same | 54% | 45% | 59% |
| 14 Marines, 3 Marauders (held out) | the same | 49% | 49% | 50% |
| 16 Marines | 34 Zerglings | 22% | 100% | 24% |
| 16 Marines | 5 Roaches, 14 Zerglings | 92% | 100% | 92% |
| 12 Marines, 4 Marauders | 7 Roaches, 16 Zerglings | 81% | 97% | 85% |
| 12 Marines, 4 Marauders | 7 Banelings, 18 Zerglings (held out) | 33% | 97% | 34% |
| 16 Marines | 8 Zealots | 24% | 81% | 19% |
| 16 Marines | 5 Zealots, 3 Stalkers | 51% | 85% | 54% |
| 12 Marines, 4 Marauders | 7 Zealots, 3 Stalkers | 35% | 61% | 28% |
| 12 Marines, 4 Marauders | 7 Adepts, 3 Stalkers (held out) | 63% | 73% | 69% |
| **First training:** 10 Marines | 20 Zerglings | 11% | 100% | |
| 10 Marines | 25 Zerglings | 3% | 16% | |
| 10 Marines | 4 Zealots, 1 Stalker | 6% | 40% | |

- "Focus fire" is the script `focus-fire`, which also steps back from melee units between shots.
- **It is a strong bar for us, but hardly a harder enemy.** Commanding melee units, it does the same as attack-moving. In mirrored Terran fights its gain is not conclusive: it seems to help with only Marines, and not with Marauders.
- **Open ground is hardest:** attack-moving on both sides won 39% there, 57% at chokes and 56% at ramps (576 fights each). With focus fire this difference is gone, 75% to 77%.
- **The ranges of single fights hold, those of all fights together only for these 72 places.** Results at the same place go together: they vary 2.15 times as much between places as chance gives when both attack-move, 1.51 times when the enemy focuses fire, and 0.93 times when we do. Chance alone gives about 0.7 to 1.3. Why places differ was not looked into.

### At a base with buildings

All 15 fights at 24 bases, 4 on each of six maps, both sides, 48 fights of each kind. The army at the first end stands among a town hall, 2 production and 3 supply buildings of its own race. Commit cdf51b3.

| Our share of wins | Attack-moving | Focus fire |
|---|---|---|
| All fights | 50% of 720 | 74% of 720 |
| The same Terran army on both sides, we stand in our base | 32% of 96 | 29% of 96 |
| The same, the enemy stands in its base | 75% of 96 | 75% of 96 |
| Against Zerg, in our base | 58% of 144 | 90% of 144 |
| Against Zerg, in theirs | 44% of 144 | 87% of 144 |
| Against Protoss, in our base | 52% of 120 | 81% of 120 |
| Against Protoss, in theirs | 42% of 120 | 68% of 120 |

- **Standing among buildings is bad against ranged units** and seems good against melee units. Why was not looked into; a likely reason is that buildings pull an army apart but also keep melee units from surrounding it.
- Buildings are not counted as part of an army, and nobody has to destroy them. None of them shoots.

### Shooting without waste

A version of `focus-fire` that counts the damage already on its way, so that fewer shots hit a dying enemy, against attack-moving, 192 fights each on the four training maps: with 5 Marauders and 10 Marines on both sides 64% instead of 42%, with 4 Marauders and 12 Marines against 7 Zealots and 3 Stalkers 57% instead of 45%, but with 16 Marines against 8 Zealots 58% instead of 79%. With only Marines on both sides it made no difference. Neither is better everywhere, so `focus-fire` stayed as it is.

### The game's own AI without a base

It walks its army away, to 65 to 78 from us, about where its start position is, and fights only when it is caught. Ours was 10 Marines that stood still or attack-moved, against small armies of each race on Ley Lines, at VeryEasy, Medium, Hard, VeryHard and CheatInsane, 6 fights each. While we stood still, our units were hurt in 7 of 90 fights. The difficulty made no visible difference. With a base it was not tried.

## Abilities (measured on 2026-12-25)

These are the values in `abilities.py`. `tests/test_view_in_game.py` measures them again. Times are in game frames.

| Ability | Cost | Hits | Lasts | Damage | Circle |
|---|---|---|---|---|---|
| Stimpack | 10 health for a Marine, 20 for a Marauder | | 239 | | |
| KD8 Charge | 320 cooldown | 24 after it lies on the ground | | 5 | 2 |
| Psionic Storm | 75 energy | at once | 64, its sign only 54 | 80 | 1.5 |
| Corrosive Bile | 112 cooldown (not measured) | 50 after its sign appears, which is gone after 32 | | 60 | 0.5 |
| Baneling | its life | on contact | | 16, and 19 more to light units | 2.2 (not measured) |

- **All of them hurt units whose body touches the circle,** not only those whose middle is inside. For the Baneling this was
  not measured.
- **KD8 Charge, storm and bile hurt their own side too.**
- A storm or a bile still hurts after its sign is gone from the data, so units have to remember it.

### Speed of the inputs

Time to build the inputs of all our units for one decision, on Pylon, with the question to the game about ready
abilities. Our units acted at random. Other programs were running on the computer.

| Our units | Enemies | Building the inputs | Orders | The game's own step |
|---|---|---|---|---|
| 10 Marines | 20 Zerglings | 1.8 to 2.0 ms | 0.2 ms | 6 ms |
| 10 Marines, 10 Marauders | 8 Zealots, 6 Stalkers | 1.9 to 2.1 ms | 0.2 ms | 7 ms |
| 30 Marines, 10 Marauders | 40 Zerglings, 8 Roaches | 2.2 to 2.9 ms | 0.4 to 0.5 ms | 9 to 11 ms |

These are medians of whole fights, in which units die. The first ten decisions, with nearly full armies, took up to 2.2, 2.5
and 4.3 ms. Asking about abilities costs 0.5 ms of it, and is left out while none is researched.

### The inputs and actions are enough to kite

A rule that knows only the inputs, and picks only from the allowed actions, shoots the weakest enemy in range and steps
away from Zerglings between shots. With 10 Marines against 20 Zerglings it won 18 of 18 fights at 9 places on Pylon, with 3
to 8 Marines left. Attack-moving wins 11% of such fights.

## What the training's reward says about policies we know

Played through `army_env.py` with the real inputs on Pylon, 24 fights each, on 2026-12-25. The mean reward of a unit in a fight ranks the policies as their wins do, and running away earns less than fighting:

| Policy | 20 Zerglings: won | reward | 4 Zealots + 1 Stalker: won | reward |
|---|---|---|---|---|
| Kite: shoot when ready, else step away (hand-written, in `tests/test_view_in_game.py`) | 100% | +2.09 | 67% | +1.21 |
| Always attack-move | 25% | +0.17 | 12% | -0.19 |
| Always walk away | 17% | -0.12 | 0% | -0.78 |
| Random | 0% | -0.85 | 0% | -1.03 |

## The first training: 10 Marines against 20 Zerglings

`army/first`, 5,000,015 decisions in 42 minutes on 2026-12-25, from commit 8aee1ef, 6 games. Its result, the average of the last five snapshots on the four training maps, is 67%, with single snapshots from 57% to 82% (96 fights each).

`best.zip`, saved at about 4,350,000 decisions, on all six maps with its most likely actions, 144 fights each:

| Enemies | Model | Attack-moving | Focus-fire |
|---|---|---|---|
| 20 Zerglings (trained) | 67% (65% of 48 on the two held-out maps) | 11% | 100% |
| 25 Zerglings | 20% | 3% | 16% |
| 4 Zealots + 1 Stalker | 16% | 6% | 40% |

### Drawn actions win more than the most likely ones

Same places and starts on the four training maps, 288 fights each, with 95% ranges:

| Model | Most likely action | Drawn by probability |
|---|---|---|
| Final | 64.9% ± 5.5 | 77.8% ± 4.8 |
| Snapshot at 1,505,186 | 25.7% ± 5.0 | 36.5% ± 5.6 |
| Snapshot at 2,006,136 | 23.6% ± 4.9 | 28.8% ± 5.2 |
| The same, played through `army_env.py` at other places | 19.1% ± 4.5 | 24.3% ± 5.0 |

The differences of the final model and of the snapshot at 1,505,186 are beyond chance, those of the other are not by themselves. At 1,505,186 this explains why training fights, which use drawn actions, were won about 40% of the time and the 96 test fights 21%. The goal 1 test and the bot use the most likely action. Every training now tests its final model both ways.

### A snapshot can fall into a dip

The 2,006,136 snapshot won 22% in its test, while the training fights within 150,000 decisions were won 46% of the time. The test was not wrong: `policy.py` and `army_env.py` gave identical inputs and orders in 1,914 decisions. The policy itself had a dip when it was saved. Training fights won: 70% at 1.90 to 1.95 million decisions, 27% at 2.00 to 2.05 million, 76% at 2.15 to 2.20 million.

### Changing maps costs speed

Loading a map takes 3 to 6 seconds, and the other games wait for it. Six games, 600,000 decisions from the same model, one run each on 2026-12-25 with nothing else running. Speed is from 50,000 decisions on:

| Maps | Decisions a second | Fights on each map |
|---|---|---|
| Drawn at random, 100 fights each | 2,346 | 16 to 323 |
| In turn, 50 fights each (chosen) | 2,168 | 143 to 218 |
| In turn, 25 fights each | 1,813 | 165 to 185 |

## Terran units: weapons, ranges and large units (measured on 2026-12-27)

By [units_probe.py](../.scratch/army-fights/research/units_probe.py), all parts, in our 4.10 game. Outputs in `runs/army/units/`.

- **Damage and time between shots in the inputs are right** for Marine, Marauder, Reaper, Hellion, Hellbat, Siege Tank and Viking (both forms), Thor (both forms), SCV and Ghost, against light and armoured targets, on the ground and in the air where they can shoot there. Damage was exact. The time between shots was between 0.2 frames shorter and 1.4 frames longer than the data's.
- **Ranges are right.** Walking up to a standing target, the first shot came 0 to 0.26 inside the stated range, measured from edge to edge. A sieged Tank shot at targets 2.06 to 12.56 away and refused those at 1.56 and 13.56, so its limits of 2 and 13 fit, also from edge to edge.
- **A Cyclone uses Lock On by itself**, even after its auto-cast was toggled: in 3 of 4 tries it did 20 damage every 12.9 frames. In the fourth its weapon did what the inputs say (17 every 16.8 frames against armoured).
- **Large units pass our places.** A Marine, an unsieged Tank and a Thor, each alone, walked between the ends of all 24 places without a base on PylonAIE_v4. The Thor took 17 to 30% longer than the Marine.
- **A Thor can need a long way round** where the other units tried go straight: 12 from its target, it first walked away from it for more than 100 frames.
- **Splash**, from the middle of the target to the edge of the others: a sieged Tank hurts both sides within about 1.25 (a light target loses 20 near the middle and 10 further out). An Ultralisk hurts only its enemies within 2, an Archon within 1, a Colossus within 1.4 across its shot. Hellions and burrowed Lurkers hit along a line and Hellbats in a cone, which our input, a radius, cannot say. Thors and unsieged Tanks hurt no one else on the ground. The radii are the game's known values; the Marines we placed around the target only bracket them.

**Changing form**, in frames until the unit is ready and takes other orders (part `durations`, two tries each, as we stage fights: nothing researched):

| Change | Ready after | With the tech tree unlocked |
|---|---|---|
| Tank sieges, unsieges | 67, 59 | 70, 59 |
| Mine burrows, comes up | 53, 20 | 28, 11 |
| Hellion to Hellbat, and back | 66, 66 | 31, 31 |
| Thor, either way | 42 | 15 |
| Viking takes off, lands | 38 to 44, 39 to 42 | 29, 25 |

The debug command that unlocks the tech tree also researches everything, so nothing that is measured with it holds for our fights. Orders given to a Hellion or Hellbat during the change wait until it is over (14 tries). **Hellions and Hellbats need an Armory of ours on the map, both ways.** `Game.stage` puts one at the base spot farthest from the fight when our army has them. It is gone with the next fight.

Older, **with the tech tree unlocked,** so mostly too short: frames until the unit has its new type, and until it walked when told to right away:

| Change | New type after | Walked after |
|---|---|---|
| Tank sieges | 11 | cannot walk |
| Tank unsieges | 3 | 64 |
| Viking takes off | 3 | 32 |
| Viking lands | 2 | not seen: orders were done after 24 |
| Mine burrows | 3, and is burrowed after 28 | cannot walk |
| Mine comes up | 2 | 13 |
| Thor, either way | 15 | 20 |
| Hellion to Hellbat | 1 | 34 |

A sieging Tank fired its first shot 78 frames after the order, with a target in range. So the type changes long before the unit is ready: what tells is its order, which stays until the change is over (frame 68 for the sieging Tank).

**Lock On** (Cyclone; parts `keeps` and `locking` on 2026-12-27, two tries for each case with the same end; held by `test_what_ends_a_lock`):

| During the lock | What happens |
|---|---|
| Any order of ours: stop, hold, move, attack-move, attack the target or another, once or every 4 frames | The lock goes on to its end |
| Lock On again, at the same or another target | Refused, the lock goes on |
| Nothing breaks it | It lasts 321 frames and does 500 damage to an Ultralisk, 20 about every 13 frames |
| The Cyclone or its target walks away | Ends when they are a little more than 15 apart, edge to edge |
| The target burrows (a Mine) | Ends when it is burrowed |
| The target dies | Ends |

- **It is ready again 64 frames after the lock ends,** however it ended.
- **One target at a time:** the weapon is silent during the lock, also when ordered to attack somebody else.
- **Range 7 to begin.** Ordered from farther away, the Cyclone walks up and locks at about 6.9. Ordering it again every 4 frames on the way costs nothing.
- **It locks on by itself** when it is ready and an enemy is near: standing, holding its position, moving or attack-moving. It did not when ordered to attack a target.
- **Two Cyclones can lock on to the same target,** and both do damage: 300 in 100 frames.
- **With a hidden map, as on real maps, losing sight ends it too.** A Cyclone alone sees about 10.6 far (edge to edge), so it lost the lock there and not at 15 (4 of 4 tries). With an Overseer of ours above the target the lock went on (1 try). See "What our staged fights show or allow".
- **Not checked:** a target that cloaks without burrowing, or gets into a Medivac.
- Until 2026-12-27 the table said 229 frames and 400 damage, so the input "active" ended too early. No model has been trained with it.

**Widow Mine**: attacks by itself, 23 frames after a target comes near, and hits 14 frames later. It can fire again 640 frames after it began to. It does 125 to its target and 40 to all others, our own too, whose edge is within about 1.75 of the target's middle (hurt at 1.17, spared at 1.94). Units do not attack a burrowed Mine that they cannot see.

**Ghost**: Snipe costs 50 energy and does 130 after 33 frames. It ends without cost when the Ghost is hurt, but not when it is told to move: the move waits. It is refused on machines. EMP costs 75, takes 100 from shields and energy, 8 frames after the order at a distance of 8. It hits our own units too, those whose edge is within about 1.5.

**SCVs**: attack-moving enemies shot at the Marine first in 6 of 6 tries for each of five types, when an SCV stood as near. Repair by itself needs auto-cast and resources, and works while the SCV has no order or attack-moves, not when it holds its position. With no minerals and gas nothing is repaired: fights with SCVs need resources.

| Repaired by one SCV | Health in 16 frames |
|---|---|
| Thor | 6.6 |
| Siege Tank | 3.9 |
| Medivac | 3.6 |
| Hellion | 3.0 |
| SCV | 2.7 |

An SCV walks to its target by itself. Marines are refused.

**Medivac healing**: 9 health in 16 frames, for 1 energy per about 4 health. It flies to a target 7.7 away by itself. Refused on units that are not hurt, on machines, and on a unit that another Medivac already heals ("AlreadyTargeted"). Auto-cast can be switched off. An order to move ends repair and healing at once.

**Boost**: 4.25 instead of 2.5, until 128 frames after the order, offered again 320 after it (both to within 4 frames).

**Pickup and drop**: a Marauder within about 1 is inside 1 frame after the order. The Medivac flies to one further away by itself. A drop where it hovers puts one unit out 1 frame later, and four Marines out 16 frames apart. The weapon goes on loading while the unit is inside, so a pickup neither shortens nor resets it. A unit keeps its tag. If the Medivac is shot down, all passengers die with it, and the game reports each of their deaths.

**A sieged Tank** shoots by itself. The game refuses to let it attack-move ("must target a unit") or hold its position, so it is only offered single targets in range and to unsiege.

## A match ends by itself after about 524,000 frames (seen by Curriculum on 2026-12-27)

Twice a match ended as a defeat for both sides, in fights that began at frames 523,944 and 524,074, so probably at 2^19 = 524,288. Fights had gone on normally until then. `army_test.py` and the lessons change maps long before; a script that plays about 700 fights or more on one map should start it again earlier, for example at 450,000. After such an end, starting on the same process can fail with "Cannot write to closing transport"; a new `Game` works.

**A replay that is too big breaks the connection to the game** (2026-12-27). Saving one of 524,074 frames worked, 4.1 MB. Saving others failed with "Connection already closed", among them one of only 395,286 frames, in which a model gave the orders. The library accepts 4 MiB in one message, which is probably the reason; it was not tested by itself. The results are not lost, but the game must be started anew. `units_alone.py` now loads the map again after 150,000 frames.

## Orders to enemies that are hidden are refused (measured on 2026-12-27)

We command both armies from one player. An enemy that is cloaked and that none of our units detects shows up without health, detection range and new positions, and the game refuses orders to it (result 2, "NotSupported"). With a Raven of ours next to it, the same Observer moved. So staged enemies cannot have Observers, Dark Templar or cloaked Ghosts that move, until a second player commands them.

For fights with Mines, the fair detector is an **Overseer** (detects within 11, not cloaked, can be shot), next to any enemy army. The scripts keep it above its army, as the game also refuses to let units without a weapon attack-move.

## What our policies do when they know of no enemy (2026-12-27)

By [no_enemy_known.py](../.scratch/army-fights/research/no_enemy_known.py), without the game: 10 Marines on an open flat field, 0 to 40 from the mission's place, with no enemy ever seen, or none for 120 frames (units remember enemies for 80).

- **The inputs tell where to go:** that it is an attack, the direction and length of the way, the offset, and the radius of the place. "Attack the place" is allowed at every distance, also in its middle.
- **All four fighting rules (`kiting`, `kiting-stim`, `step-back`, `melee`) choose an impossible action:** an attack-move, which needs a known enemy. `View.orders` then gives no order.
- **`marksman`, `steady`, `stim` and `careful` always take single steps,** and give "attack the place" 0% (rounded). Two of the eight directions make up most of the steps, wherever the place is. Allowing the attack-move there would change nothing: they would not choose it.
- **Lessons leave these moments out,** as `record` drops examples whose action is not allowed.
- **With enemies that were seen 40 frames ago** they do attack-move towards where these were, unless they stand within about 4 of the mission's place.

### Enemies that are only remembered, at a place that we see to be empty

By [remembered_enemy.py](../.scratch/army-fights/research/remembered_enemy.py) (it needs Curriculum's `skills.py`), a simple simulation without the game: 10 Marines on an open flat field see 10 Marines, which are gone a moment later. 12 starts each from 4, 8 and 14 away; output in `runs/army/units/remembered_enemy.txt`.

- **The view keeps a remembered enemy for its 5 seconds, even when our units stand there and see nobody.** Its place stays where it was last seen, only "unseen" rises.
- **`steady` and `careful` keep about 6 to 7 away from the empty place** in that time. They switch between an attack-move towards it and steps, as if somebody stood there.
- **After the 5 seconds,** without the switch `--advance`, they wander off: about 16 away after 15 seconds. With it they go to the place within 2 seconds and stay. So a unit that has stepped back does go back to where the enemy was.
- **`step-back`** walks to the empty place at once and stays there, with or without the switch.
- **If the view forgot an enemy as soon as we see its place empty** (tried in the simulation only), both models with the switch would go straight to the place. It must not forget burrowed or cloaked enemies, which are still there. And it changes the inputs of old fights, so it would have to be measured.
- **`--advance` acts by the mission,** unit by unit (`GO_TO_THE_ENEMY` in `missions.py`). *Attack and raid:* the unit goes to the place when it knows of no enemy; in a raid because workers and buildings do not come to us. *Defend and retreat:* the switch says nothing and the model decides; who defends would give up his line, and who retreats is not to look for a fight. Measured by Curriculum with `careful`: going gains 29.8 in trade against an enemy who waits, and costs 6.3 against one who comes. All fights so far have the mission "attack", so older results with the switch stay valid.
- **The packed ladder bot always does it,** for real maps, which hide enemies; `army_test.py` only with `--advance`. In the micro arena it hardly matters, as there is no fog: in one game it acted in 3% of the decisions, all in observations without any enemy. The bot's mission is "attack" in every round there, also in those that it defends and wins by waiting. A rule for those rounds was considered and left out for the same reason.
- **Decided on 2026-12-27** (Orchestrator, with Curriculum): the inputs stay as they are if Curriculum's check of `--advance` against enemies that come to us shows no harm. If it does, or if units often stand before an empty place in the usual fights, forgetting is built as a switch, off by default, and `steady` and `careful` are measured before and after on the same starts, before the lesson.
- **Result: not built for this lesson.** The limit, set before the count: at least 10% of the usual fights against an enemy that comes, in which half or more of our living units stand before an empty place for 2 seconds or longer in all. Curriculum counted 1 of 72 fights with `steady`, 1 of 72 with `careful` and 0 of 72 with `careful` and `--advance`. *Not shown by this:* the enemies in these fights never slip away on purpose, as real ones do, so it may matter later in real games or against models.
- *To respect when it is built:* an enemy that has just stepped out of sight is still near, and its last place is at the edge of what we see. So a place should only count as empty when it is well inside our sight.
- **At the place nothing tells them where to look next,** as the mission stays there. That is the commander's part.

## A game with a second player is fair (2026-12-27)

By [mirror_fight.py](../.scratch/army-fights/research/mirror_fight.py), table by `mirror_table.py`, fights in `runs/army/units/mirror-advance.jsonl`. The same rule on both sides, each with its own StarCraft II and only what its units see: the kiting rule, but going to the mission's place when no enemy is known. 576 fights on Pylon and Ley Lines, three equal armies, 12 places on each map without a base, each start from both ends.

- **Our seat won 49.3%** (95% range 46.1 to 52.5%). So an advantage of a seat, if there is one, is at most about 4 points. The number of fights was fixed after the first 8 fights, before any total.
- No map, end, army or kind of place is clearly off 50%. The lowest is 10 against 10 Marines with 46.4% (40.7 to 52.0%).
- All fights ended by kills, so both sides do meet. A fight took about 0.9 s (mean of the first 144), the container 2.3 GB.
- Not checked: other maps, armies with abilities, and models in place of the rule.
- **Such fights do not repeat exactly,** unlike those with one player. The same 72 fights played twice with the same code had no result in common (units left and length), and our seat won 37 and 42 of them. Why is not known. So the same starts do not make two players comparable fight by fight: it takes as many fights as with different starts, and "identical to before" cannot be a check.

## What our staged fights show or allow that a ladder game does not (2026-12-27)

"Ladder" here means a game on a real map. The micro arena has no fog, so what the table says about a revealed map does not apply there.

The first four rows are measured by [real_fog.py](../.scratch/army-fights/research/real_fog.py), with a second player and the map hidden and revealed, output in `runs/army/units/real_fog.txt`. The others follow from our code and from what is written above. The most harmful come first, by my judgement.

| In our fights | On the ladder | What it could spoil |
|---|---|---|
| **The map is revealed, so units shoot farther than they see.** A sieged Tank alone hit a target 12.1 away 3 times in 140 frames (2 of 2 tries) | It did not shoot (2 of 2). With an Overseer near the target it did (1 of 1) | Sieged Tanks without anybody in front look too strong. `--fog` hides enemies only from the policy, not from the Tank |
| **A lock holds until about 15** | It ends at about 10.6, when the Cyclone alone no longer sees its target | A rule or policy learns to step back too far, and loses the lock |
| **Both players see everything,** also with a second player: one revealed map counts for both | With the map hidden, neither saw the other 42 apart | Bots like sharpy know where we are, so they are stronger than on the ladder |
| **Cloaked enemies cannot be fought:** the game refuses our orders to them | They come. A Dark Templar of a second player killed a Marine that could not see it | Our policies never met one. They have no detection of their own to learn with |
| **Scripts know where all our units are,** and come straight to us | An enemy has to search, waits or goes elsewhere | Policies never learned to look for an enemy: see "What our policies do when they know of no enemy" |
| **Enemies use no abilities,** except those that the game casts by itself, and Stimpack in one script | Storms, biles, sieged Tanks, blinking Stalkers | Our inputs for dangers are hardly trained. Fights against such armies are too easy |
| **We are told once where the enemy army starts,** also with `--fog` | Nobody tells us | The commander needs a place to send the army. A policy may trust that place too much |
| **Two fixed armies on an empty map,** fight over after 2,688 frames | Reinforcements, retreats, buildings, a fight that is not worth taking | Policies learn to fight to the end, not when to leave |
| **Help for our side only:** resources for fights with SCVs, an Armory for Hellions and Hellbats | Both have to be earned | Only the rules on what is available. Repair looks cheaper than it is |

**Fights with a hidden map** can be staged since 2026-12-27: `Game.start(..., second=..., hidden_map=True)`, off by default. In 24 fights in one game on Pylon, in places of each kind, neither player saw an enemy at the start, and all ended by kills ([hidden_map.py](../.scratch/army-fights/research/hidden_map.py)). It takes a second player that tells its own units, as our game reports neither enemies nor deaths out of sight. It is needed before a lesson for Tanks or Cyclones.

Not a difference: an enemy's cooldowns, orders and upgrades are hidden in both. Not checked: how often a ladder fight has nobody in front of the Tanks, so how much the first row matters there.

## What happens in a raid (2026-12-28)

By [raid_probe.py](../.scratch/army-fights/research/raid_probe.py), on Pylon unless it says otherwise. Lines in `runs/raids/trial/trial.jsonl`.

- **Workers stand still when they are created.** After one order to gather all 16 mine and go on by themselves, for all three races: they took 415 minerals in 30 seconds.
- **A Spine Crawler, a Photon Cannon with a Pylon, a Bunker with 4 Marines and a Queen shoot,** each against a Reaper and a Marauder. A Cannon without a Pylon and an empty Bunker do not. A Spine Crawler shoots without creep. Marines go into a Bunker by the order "smart".
- **Attack-moving units stop at the first building in range and shoot it.** 6 Hellions stood at a Barracks for the whole 32 seconds, 12 from the workers. So with attack-moving only 1 of 32 raids ever came within 8 of a worker, and `careful`, told to attack the mineral line, in 7 of 32.
- **Running to the far side of the town hall can lead workers to the raiders,** who come from the open side. Single tries: at one start 6 Hellions killed all 16 that ran and 11 that mined. In `raids.py` they run to the spot around the town hall that is farthest from the raiders.
- **With two players the game lists its minerals in another order in every game,** with the same map and seed, and `Ground.bases` chooses by that order. So two runs raided different bases until `raids.py` sorted them. With one player the order was the same in 9 games on two maps, so our fights in bases are not touched.
- **Bases with a side that Reapers can jump:** a start 22 to 32 or 36 to 50 away where the jump saves at least 8, by the game's own path finder for a Marine and a Reaper. Only the way was asked for, not if the base has room for a raid.

| Map | Bases | With such a start | Near | Far |
|---|---|---|---|---|
| Ley Lines | 18 | 10 | 6 | 8 |
| Pylon | 14 | 10 | 6 | 4 |
| Persephone | 15 | 6 | 2 | 4 |
| Magannatha | 16 | 6 | 3 | 6 |
| Ultralove | 14 | 6 | 2 | 4 |
| Torches | 14 | 4 | 2 | 2 |
