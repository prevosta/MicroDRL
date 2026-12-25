# Aim the curriculum at the ladder's rounds

Status: needs-triage

A proposal. No training was started, and nothing here was played: the rounds are read from the script inside `Tier1MicroAIArena_v6`, the map aiarena plays.

## What the rounds are

- A match has 10 rounds. Each setup is played twice in a row, once as attacker and once as defender.
- **We get units of our own race.** `run.py` enters the bot as Terran. The opponent's race decides the setups.
- One point per round, for whoever kills the other army. **When the time runs out, the defender gets the point.**
- The timer is 60 game seconds, 960 frames, and starts again whenever a unit kills an enemy. This is so on v3 too, although `facts.md` says only v6 does it.

| Rounds | Against Protoss | Against Terran (same army) | Against Zerg |
|---|---|---|---|
| 1-2 | 14 or 13 Marines, 4 Stalkers | 10 Marines | 5 Marines, 10 Zerglings; then 8, 17 |
| 3-4 | 6 Marauders, 6 Stalkers; then 11, 12 | 8 SCVs, 4 Hellions | 12 or 11 Marines, 5 Roaches |
| 5-6 | 17 or 16 Marines, 7 Zealots, 3 Adepts | **6 Reapers, 3 Hellions** | 5 Marauders, 2 Queens, 13 or 14 Zerglings |
| 7-8 | 6 or 5 Marines, 6 Hellions, 5 Zealots, 3 Stalkers | 10 Marines, 4 Hellions, 2 Marauders | **10 Reapers, 27 fast Zerglings; then 8, 20** |
| 9-10 | 10 or 9 Marines, 5 Marauders, 6 Zealots, 5 Stalkers | 10 Marines, 5 Marauders | 10 Marines, 5 Marauders, 25 Zerglings, 10 Banelings |

Our units come first. As attacker first, as defender second, where the numbers differ. The last setups have upgrades.

**Rounds in which we command each unit,** of the 30 in the three matchups:

| Marine | Marauder | Hellion | Reaper | SCV |
|---|---|---|---|---|
| 20 | 12 | 8 | **4** | 2 |

So a perfect Reaper policy decides 2 of 10 rounds against Terran, 2 of 10 against Zerg and none against Protoss. The bot attack-moves everything else. **Marines matter five times as often.**

## Proposal

### 1. Measure first

The ladder test that Inputs is asked for: every setup of the table, with attack-move for all units and with today's bot. It shows where points are lost, and it is the number to improve. Without it, the order below is a guess.

### 2. Reaper rounds

They are the smallest step from what exists. Several Reapers share one policy. The levels keep about the ladder's ratio, 2.5 to 2.7 fast Zerglings for each Reaper:

| Track | Levels |
|---|---|
| fast Zerglings | 1 Reaper against 1, then 2 against 4, 3 against 7, 4 against 10, 6 against 15, **8 against 20, 10 against 27** |
| Reapers | 1 against 1, 2 against 2, 4 against 4, 6 against 6 |
| Hellions as enemies | 2 Reapers against 1 Hellion, 4 against 2, 6 against 3 |
| Hellions on both sides | 2 Reapers and 1 Hellion against the same, 4 and 2, **6 and 3** |

- Bold levels are the ladder's own rounds. The allied Hellions attack-move, as the bot plays them.
- Every level is played as attacker and as defender, with the ladder's timer: it starts again at each kill, and running out loses for the attacker and wins for the defender. The policy must then see the time left and its side. This replaces how ticket 04 counts running out of time.
- Fast Zerglings outrun a Reaper, so one Reaper alone wins none of the levels with 4 or more. Whether groups can hold is not known: play the bold levels with attack-move and with a script before training.
- Leave out: Zealots, Marines, Zealot Charge and Marine upgrades as enemies. No Reaper meets them on the ladder. Keep 1 to 3 normal Zerglings as the first levels, to learn to move and shoot. This also removes most of the levels of ticket 05 that nobody wins.

### 3. Then Marines

The same policy, or one of its own, for Marines, starting with the simplest rounds: 5 Marines against 10 Zerglings, and 10 against 10 Marines. Marauders and Hellions after that. Reaper-only parts of `micro.py`, such as grenades and jumps, need a counterpart, or are switched off by unit type.

**The question for the user: Reapers first, or Marines first?** Reapers build on what exists. Marines can win more points, but need more new work.

## Raids

Share: **none** in ladder training. No round has a mineral line, and in the first run raids took most of the training decisions. The code, tests and results stay, for the time after the ladder.

## What this means for the planned runs

- **The six comparison runs no longer serve the ladder.** They measure what the cliff inputs are worth, and the ladder's ground is flat: 4 of its 1,300 cells are not walkable. They would take about 8 hours. Proposal: do not start them.
- The first run may finish, as it is almost done. Its tests show whether a policy can learn raids and fights together.
- The short run without raids is still worth its 25 minutes: it checks that the new inputs do no harm in fights, before more is built on them.

## Agreed between Curriculum and Inputs

- **Inputs:** the ladder test on v6, the inputs for allies, side and time left, and several units sharing one policy in `micro.py` and the bot.
- **Curriculum:** `env.py` with several own units, allied Hellions, the attacker and defender rule and the restarting timer; the levels, scripts to compare with, and tests.
- Each of our units is its own row in the training batch, as the bot already decides for each unit on its own. The number of rows is fixed, so the row of a dead unit waits for the end of the round. Those steps must not count as decisions to learn from.
- The reward mixes that of the whole group with the damage the unit dealt and took itself. With only a shared reward, a unit hardly sees what its own action did.
- Nothing of this is built before the user has chosen.

## Not known

- How often each race is met. With equal shares, Reapers are in 13% of rounds.
- Whether opponents attack at once, wait or retreat. Training enemies always attack.
- How fast training runs with 20 to 37 units, and how many Reapers fit in the inputs: today 7 enemy slots and no allies.

## Done when

The user has chosen the order, and the levels are built and tested against scripts.
