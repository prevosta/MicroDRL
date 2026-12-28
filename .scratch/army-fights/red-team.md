# The red team: downloaded bots against our AI

Status: in progress

The seven micro arena bots in `runs/ladder/opponents/` (see `docs/facts.md`), as opponents in our fights on real maps
(part 1, which decides) and in the micro arena (part 2, only a benchmark).

## Part 1: as the enemy in our own fights

**Answer: yes for the three sharpy bots and a_move_bot.** They get a game of their own that is joined to ours, and command
the whole enemy army from the first frame. Not built yet as an `--opponent`; the plan is below.

### What each bot does

Measured on 2026-12-27 with `red_team.py`, on Pylon at an open place, a choke, a ramp and a base, from both sides. One game
plays all fights of a race. Our army attack-moves without Stimpack.

| Bot | Works | Why, or what it does | Seconds a fight |
|---|---|---|---|
| sharpy-micro-T | **yes** | gives orders to all enemies in all 48 fights. Uses Stimpack. Decides every 2 frames | 2.6 to 5.2 |
| sharpy-micro-P | **yes** | the same program as sharpy-micro-T, set to Protoss | 2.5 and 5.5 |
| sharpy-micro-Z | **yes** | the same program, set to Zerg | 2.9 and 4.2 |
| a_move_bot | **yes** | attack-moves once with every unit: adds nothing to our own `attack-move` | 0.7 to 1.3 |
| kiss | no | joins and sees our units (it writes "I see Marine" in the chat), but never sent an order in 48 fights. Its units only shoot back. It is a compiled program, so the reason is not known | |
| angler | no, from reading its code | does nothing unless both sides have a Pylon, and uses fixed places of the arena map. Not run | |
| Nani-Z | no, from reading its code | brings a library for Python 3.11 only, our image has 3.12. Commands only Zerglings and Roaches. Not run | |

**In all fights below, the bots saw our whole army all the time, so they were stronger than in a ladder game on a real map.** (The micro arena has no fog, there they see it too.)

Fights that our attack-moving army won. **These are too few to say how strong a bot is**; they only show that the bots fight:

| Enemies | sharpy, joined as that race | sharpy-micro-T, joined as Terran | a_move_bot |
|---|---|---|---|
| 10 Marines, 5 Marauders, against the same | 6 of 8 | 3 of 4 | 5 of 8 |
| the same, both with Stimpack, Combat Shield and Concussive Shells | 1 of 8 | 3 of 4 | 3 of 8 |
| 5 Zealots, 3 Stalkers, against 16 Marines | 0 of 8 | 0 of 4 | 4 of 8 |
| 8 Zealots with Charge, against 16 Marines | 1 of 8 | 0 of 4 | 1 of 8 |
| 7 Roaches, 16 Zerglings, against 12 Marines, 4 Marauders | 4 of 8 | 1 of 4 | 5 of 8 |
| 40 fast Zerglings, against 16 Marines | 0 of 8 | 0 of 4 | 0 of 8 |

The first column is sharpy-micro-T, which can join as any race (a first, shorter run of 4 Terran fights is left out: 1 won). sharpy-micro-P and -Z had 0, 1, 5 and 0 of 8 in their four fights.

### What a second player costs and changes

| | One player | Second player that only attack-moves | sharpy |
|---|---|---|---|
| Start and join | 7 s | 9.5 s | 9.5 to 12 s |
| A fight of 10 Marines and 5 Marauders on each side | 0.46 s | 1.0 to 1.3 s | 3.4 to 3.9 s |
| Peak memory of the container | 1.0 GB | 2.0 GB | up to 2.2 GB |

- **Nothing limits the fights.** Staging, places, upgrades for both armies and many fights in one game work as before.
- **One sharpy serves all races.** sharpy-micro-T joined as Terran gave orders to all Protoss and Zerg units too.
- **The bot has no fog.** It sees all our units from the first frame, because one revealed map counts for both players (measured by
  Inputs, `docs/facts.md`, "What our staged fights show or allow that a ladder game does not"). So bots are stronger here than in a
  ladder game on a real map (not than in the micro arena, which has no fog), and every result against one must say so, until the map can be hidden during the fight.
- **A bot that ends or stops answering is a problem, never our win.** Both were tried with small bots of our own: reported
  after 0.8 s and after 60 s.
- **Not tried:** Ley Lines and other maps, spell casters, Medivacs, Siege Tanks and other units, more than 40 enemies, and a
  trained model of ours as the other side.

### How it becomes an `--opponent`

1. **Name:** `--opponent bot-sharpy-micro-T`, written as "FIGHT against bot-sharpy-micro-T", as agreed in `self-play.md`. Only
   this one: P and Z are the same program, a_move_bot is our own `attack-move`, and the others do not work.
2. **`Game.start` takes a second player** (built and played on 2026-12-27). `opponent(name)` in `second.py` makes it: `BotPlayer`
   for a bot, `ModelPlayer` for a frozen model of ours. sharpy played on two maps after each other in one container, and
   `army/steady` played 24 mirror fights on two maps, in which both players had the same units with the same health.
3. **The container** (built, not yet played): `army_test.py --opponent bot-NAME` mounts only our Python files, in `/root`, where the
   bot's user cannot look, and not the project folder. The results folder is there too, so the bot cannot write into it. No
   network, no new privileges.
4. **`Relay` stays between the bot and the game:** no cheats, no leaving, our ports, and no chat, because our maps turn chat
   messages into upgrades.
5. **The record** gets `"opponent": "bot-sharpy-micro-T"`, `"opponent_fog": false` and `opponent_file`, the start of the
   file's hash. A fight with a problem counts for nobody, is shown apart, and the test goes on in a new game. It stops after 3
   problems, or later when more than 5% of the fights had one.
6. **Fights:** all of `army_test.py` with Terran, Protoss or Zerg enemies can be started. Before the first table, count for
   each kind of unit whether sharpy gives it orders and uses its spells, as only 6 kinds have been tried.
7. **Cost:** 100 fights of this size take about 4 to 9 minutes in one container. 2 GB, and more with our model in it, so no
   second container next to a training without asking.

Only for tests: a training against it would be about 8 times slower than against a script, before any learning.

### First finding with a second player: `army/steady` waits for the enemy

With fog, `army/steady` does not go to an enemy that it cannot see (2026-12-27). Against itself, 18 of 24 fights ended without a
single loss when the time was up: all 12 on Pylon, 6 of 12 on Ley Lines. In a traced fight, both armies moved to a place and stayed
there about 20 apart, with no enemy in sight. The model on our usual side did the same as the second player, so it is not
caused by how the second player joins. Every script comes to us, so no test before could show it. Against an enemy that waits too, such fights end by time and count as not won.
Not known: whether `careful` does the same, and what in the training causes it. A mirror fight says little until then.

### The first real test, fixed on 2026-12-27 before any of it was played

**Question:** do our models do better against `bot-sharpy-micro-T` than a simple rule and than attack-moving, and how much do
they lose when the enemy is no longer a script?

- **Set `sharpy-v1`**, six fights, two for each enemy race. sharpy is known to command all of their units:
  - 10 Marine + 5 Marauder vs 10 Marine + 5 Marauder, without upgrades
  - the same, both with Combat Shield, Concussive Shells and Stimpack
  - 16 Marine vs 5 Zealot + 3 Stalker
  - 16 Marine [Combat Shield & Stimpack] vs 8 Zealot [Charge]
  - 12 Marine + 4 Marauder vs 7 Roach + 16 Zergling
  - 16 Marine [Combat Shield & Stimpack] vs 40 Zergling [Zergling speed]
- **Where:** all six maps, one open place, one choke and one ramp on each, from both sides, seed 0. That is 36 of each fight, 216
  for each policy, always from the same starts.
- **Who plays our army,** decided with Orchestrator before the first fight: `attack-move`, `kiting-stim+fog+advance`,
  `army/steady+fog`, `army/steady+fog+advance` and `army/careful+fog+advance`. The rule gets `--advance` because without it its units stand
  still while they know of no enemy, which would make it an unfair teacher to compare with.
- **The map:** hidden for both sides against sharpy (`--hidden-map`, always on for this set against a bot; the opponent is then
  called `bot-sharpy-micro-T+hidden-map`). So sharpy sees only what its units see, as in a ladder game on a real map. Against the script the map stays
  revealed, and our own `attack-move` is told where all enemies are in both.
- **Against:** `bot-sharpy-micro-T`, and the same starts against `attack-move`.
- **What counts:** the trade (value destroyed minus value lost) for each 100 of our army, and the share of fights won, both over
  all 216. Next to them each kind of fight.
- **Differences below 13 points of fights won are no findings.** As independent samples, two policies at 216 fights each differ by up to
  9.4 points by chance alone (95%), and a true difference of 13.5 is found four times out of five. With five policies there are ten
  comparisons, so one could look real by chance. This answers whether a model is much better than attack-moving or than
  the rule, not whether `careful` is a little better than `steady`: 864 fights each would find 6.7 points. Single kinds of fights
  (36) only show differences of more than 23 points.
- **What decides,** written before the first counted fight:
  - One policy is better than another if it wins at least 13 points more, or if the 99.5% interval of the difference in trade (two
    independent samples of 216, normal approximation) does not contain 0. 99.5% instead of 95% because of the ten comparisons.
  - If wins and trade point in opposite directions, neither is called better; both are reported.
  - Three questions, in this order: is `careful+fog+advance` or `steady+fog+advance` better than `attack-move`? Better than
    `kiting-stim+fog+advance`? Does `steady` gain from `--advance`? All else, such as single maps and kinds of fights, is only described.
  - `attack-move` is told where all enemies are and the others are not, so a tie with it is not a defeat of the model's micro.
  - All 1,080 fights count, also those by time. The same numbers without the fights in which nobody was hurt stand next to them, but do not decide.
  - No verdict before all 30 parts are played, and no part is played again because of its result. A part that did not finish is put
    aside whole and played again; the report says how many.
- **Cost:** a model needed about 7.6 seconds a fight against sharpy (6 fights, with other containers running), attack-moving about 4.
  So about 30 minutes for each model or rule and 16 for attack-moving: about 2 hours 20 minutes for the five policies against sharpy, one
  container, in 30 parts of one policy on one map, all policies on a map before the next map. Against the script about 3 minutes for each.
- **Not fight by fight:** with a second player, the same fight does not repeat (Inputs: 72 fights played twice, none the same, 37 and
  42 won). So two policies are compared as if their starts were different, by the shares over all 216.
- **Shown apart:** fights in which the time was up and nobody was hurt. They do not tell how well a policy fights.
- **Stop** if more than 5% of the first 50 fights have a problem.

### Result of sharpy-v1 (2026-12-27): `careful` is clearly better than attack-moving and than the rule

216 fights for each, 1,080 in all, against sharpy-micro-T with a hidden map, no problems. All played the code of 19b470c.

| Our army is commanded by | Fights won | Trade for each 100 | Nobody hurt | Without those: won / trade |
|---|---|---|---|---|
| `attack-move` | 30% | -18 | 0 | 30% / -18 |
| `kiting-stim+fog+advance` | 33% | -7 | 3 | 33% / -7 |
| `army/steady+fog` | 9% | -1 | 165 | 39% / -4 |
| `army/steady+fog+advance` | 38% | -8 | 10 | 40% / -8 |
| **`army/careful+fog+advance`** | **54%** | **+8** | 20 | 60% / +9 |

The three questions, by the rules above (won: at least 13 points; trade: 99.5% interval without 0):

| Compared | Won | Trade | Verdict |
|---|---|---|---|
| `careful` with attack-move | +25 points | +27 (17 to 36) | **better** |
| `steady+advance` with attack-move | +9 | +10 (0.4 to 20) | better, only just, by trade alone |
| `careful` with the rule kiting-stim | +21 | +16 (7 to 24) | **better** |
| `steady+advance` with the rule kiting-stim | +6 | 0 (-10 to 9) | no difference found |
| `steady` with `--advance` and without | +29 | -7 (-15 to 1) | opposite directions, so neither is called better |

The last line has a plain reason: without `--advance`, `steady` stands still in 165 of 216 fights, and nobody is hurt. That loses no units, but wins nothing either.
Also, though not among the questions: `careful` is better than `steady+advance` (+16 points, +16 trade, 6 to 26).

Fights won and trade by fight, 36 each; these are only described:

| Fight | attack-move | kiting-stim | steady+advance | careful |
|---|---|---|---|---|
| 10 Marine + 5 Marauder, mirror | 72% / +14 | 58% / +9 | 86% / +25 | 72% / +16 |
| The same with Stimpack and the other upgrades | 36% / -19 | 72% / +13 | 33% / -21 | 92% / +30 |
| 16 Marine vs 5 Zealot + 3 Stalker | 14% / -17 | 3% / -28 | 36% / +7 | 39% / +4 |
| 16 Marine [Stimpack] vs 8 Zealot [Charge] | 6% / -45 | 25% / -15 | 8% / -28 | 53% / +13 |
| 12 Marine + 4 Marauder vs 7 Roach + 16 Zergling | 47% / -7 | 31% / -14 | 67% / +16 | 64% / +9 |
| 16 Marine [Stimpack] vs 40 Zergling | 3% / -35 | 8% / -8 | 0% / -45 | 6% / -20 |

- **Stimpack makes the difference between the two models.** Over the three fights without it, `steady+advance` wins 63% (+16) and `careful` 58% (+9);
  over the three with it, 14% (-31) and 50% (+8). This line decides nothing. `steady` was offered Stimpack without having been taught it, so its rows
  hold for the code of 19b470c only. Since the fix, a model gets only abilities it was taught; `careful`, the rule and attack-move are not touched.
- **On maps never trained on** (Magannatha, Ultralove) `careful` wins 64% and 58%, on the four others 47% to 56%.
- **Limits:** `careful` was trained on four of these six fights, against an enemy that only attack-moves; the two it never saw are 5 Zealot + 3 Stalker
  and 7 Roach + 16 Zergling. Six fights with Marines and Marauders against one bot are not all of the ladder. The intervals take all fights
  as independent, but there are only 18 starts for each fight, 2 sides each.
- **40 Zerglings are still lost** by all, `careful` too: 2 of 36 won.
- **How it went:** the judging was run once by mistake after 16 of 30 parts. Rules, parts and order were fixed before and did not change.
  One part was stopped after 1 fight for lack of memory, put aside, and played again whole.

### Next: the next model that meets its limits, in sharpy-v1

Written for `army/solo-3` before any result; it missed the stop limit of its lesson (Reapers 81% as taught, limit 85%) and was not played here. The same 216 fights with `--fog --advance`, on the code of its own test, in 6 parts by map, about 25 minutes. Compared with the
216 fights of `careful` above, whose play the changes since 19b470c do not touch (Inputs: 160 old fights identical).
- **The question:** the model learned something new. Has it kept careful's play with Marines and Marauders? Our side has no other units in this set.
- **What decides about adoption** is the limit in `training-proposals.md`, set before its lesson. For solo-3 it was: it loses at most 5 points of fights won and at
  most 5 of trade against careful's 54.2% and +8.5. If it loses more in either, it is not adopted. So it needs at least 49.2% (107 of 216) and +3.5.
- **How sure the difference is,** only as a description next to it: *clearly worse* is at least 13 points fewer fights won, or a 95% interval of the
  difference in trade all below 0 (95%, as it is one comparison); *clearly better* the same the other way round; neither if they point
  in opposite directions; otherwise *no difference found*. This changes nothing about adoption: at -8 points it is not adopted, also without a clear difference.
- **The limit is narrower than chance:** a model exactly as good as careful would lose more than 5 points of wins in about 15 of 100 such tests, and
  more than 5 of trade in about 6. And one that is truly 5 points worse would pass the limit on wins about every second time.
- No verdict before all 6 parts are played, and none is played again because of its result.

### Result of `army/solo-6`: it meets the limit, and no difference to `careful` was found

Played on 2026-12-28 by the rule above, 216 fights with `--fog --advance`, no problems. `solo-6` on 8f1861c, the code of its own tests; `careful` on
19b470c (36 fights) and 20880a3 (180). Ranges are 95%.

| | `army/careful` | `army/solo-6` | Difference | Limit |
|---|---|---|---|---|
| Fights won | 117 = 54.2% (48 to 61) | 122 = 56.5% (50 to 63) | +2.3 (-7.1 to +11.7) | at least -5: met |
| Trade | +8.5 (+4.1 to +12.8) | +9.6 (+5.4 to +13.9) | +1.2 (-4.9 to +7.3) | at least -5: met |

| Fight, 36 each | `careful` won, trade | `solo-6` won, trade |
|---|---|---|
| 10 Marine + 5 Marauder with upgrades, the same against it | 33, +30 | 33, +28 |
| 10 Marine + 5 Marauder, the same against it | 26, +16 | 29, +21 |
| 12 Marine + 4 Marauder vs 7 Roach + 16 Zergling | 23, +9 | 18, +6 |
| 16 Marine with Stimpack vs 40 Zergling with speed | 2, -20 | 3, -21 |
| 16 Marine with Stimpack vs 8 Zealot with Charge | 19, +13 | 25, +19 |
| 16 Marine vs 5 Zealot + 3 Stalker | 14, +4 | 14, +5 |

- **It has kept the old play, and is not shown to be better here.** This set has only Marines and Marauders on our side, so it cannot show what `solo-6`
  learned about Reapers and Ghosts.
- **The small lead in wins comes from fewer fights in which nobody was hurt:** 10 against 20. Without them it is 59.2% against 59.7%.
- No single fight differs clearly. With 36 tries each a difference can be off by 13 to 23 points.
- **Worth watching:** on the two maps no lesson has, `solo-6` won 37 of 72 and `careful` 44, trade +6 against +15. The range of the difference
  in wins is -26 to +6, so it can be chance.
- **The two worst fights go as with `careful`** (next part, same probe). Against 5 Zealots + 3 Stalkers: in all 22 losses all Zealots died, then 10 Marines
  stood against 3 Stalkers from 5.9 away, 26% of them in range. Against 40 Zerglings: 6.9 killed in the first 3 seconds, `careful` 7.3.

### Result of `army/solo-7`: it meets the limit narrowly, with the lowest numbers of the three

Played on 2026-12-28 on 72249ea, which plays the same as 8f1861c. The last test of its second try. 216 fights, no problems. Ranges are 95%.

| | `army/careful` | `army/solo-6` | `army/solo-7` | `solo-7` less `careful` | Limit | `solo-7` less `solo-6`, no limit |
|---|---|---|---|---|---|---|
| Fights won | 117 = 54.2% | 122 = 56.5% | 108 = 50.0% (43 to 57) | -4.2 (-13.6 to +5.2) | at least -5: met | -6.5 (-15.9 to +2.9) |
| Trade | +8.5 | +9.6 | +7.2 (+2.7 to +11.7) | -1.3 (-7.5 to +5.0) | at least -5: met | -2.4 (-8.6 to +3.8) |

| Fight, 36 each | `careful` | `solo-6` | `solo-7` |
|---|---|---|---|
| 10 Marine + 5 Marauder with upgrades, the same against it | 33, +30 | 33, +28 | 32, +29 |
| 10 Marine + 5 Marauder, the same against it | 26, +16 | 29, +21 | 25, +14 |
| 12 Marine + 4 Marauder vs 7 Roach + 16 Zergling | 23, +9 | 18, +6 | 16, +3 |
| 16 Marine with Stimpack vs 40 Zergling with speed | 2, -20 | 3, -21 | 2, -20 |
| 16 Marine with Stimpack vs 8 Zealot with Charge | 19, +13 | 25, +19 | 24, +18 |
| 16 Marine vs 5 Zealot + 3 Stalker | 14, +4 | 14, +5 | 9, -1 |

- **Met with one fight to spare:** 108 won, 107 needed. No difference to either model was found, but 216 fights cannot tell a small loss from none: a model
  that is truly 5 points worse meets this limit about every second time.
- **Against `solo-6`, today's best model, it is 6.5 points lower.** No limit was set for that, and it can be chance.
- **Without the fights in which nobody was hurt** the difference to `careful` is -7.3 (-16.9 to +2.4) in wins, not -4.2: `careful` had 20 of them, `solo-7` 10.
  The limit was set on all fights.
- On the two maps no lesson has: 36 of 72, `solo-6` 37, `careful` 44.
- This set has no Marauders alone and no Reapers or Ghosts, so what `solo-7` learned is not in it.
- *Two maps were started twice.* At 06:21 the guard for memory stopped both containers, after 12 and 2 fights. These 14 were set aside unread, and the maps
  were played from the start.

### The plan: sharpy-v1 once more with `army/solo-7` and `army/solo-6`

Written on 2026-12-28, before the first of these fights. Asked for by Orchestrator, as `solo-7` passed so narrowly and on a second try. `solo-7` is adopted,
and this does not take that back.
- **It decides only one thing.** Over all 432 fights of each model, the 216 above and 216 new ones: if `solo-7` wins less than `solo-6` with the 95%
  range of the difference below 0, or trades less with its range below 0, the next lesson starts from `solo-6`. If not, the start stays open, and
  Orchestrator chooses it with Curriculum's plan, by how much room is left in v1.
- **The range:** difference of two independent samples, 1.96 standard errors, as in the tables above.
- **How it is played:** the same six fights, maps and places, with new starts: seed 200000, the same for both models. `--fog --advance --hidden-map`,
  both on 72249ea, one container, map by map with both models in turn. No verdict before all 12 parts are played, and no part is played again because of its result.
- **What it can see:** about 7 points of wins or 4.5 of trade. A smaller loss stays unseen, so finding none will not mean that `solo-7` is as good.
- **Known beforehand:** the first half, in which `solo-7` was 6.5 points lower. It counts, so the rule leans towards `solo-6` as far as that was chance.
- The new halves are also reported by themselves, without a decision.
- **Compared start by start as well, without a decision** (added while the round was played, before any of its results was read; Dashboard pointed it out).
  Both models play the same starts, so this is valid too, and narrower: the first half gives -6.5 (-12.9 to -0.1) in wins and -2.4 (-6.9 to +2.0) in
  trade, instead of -15.9 to +2.9 and -8.6 to +3.8. The rule keeps the range that it was written with, as it is known by now which model the other one
  would favour. If the two disagree at the end, the rule finds no loss, the start stays open, and the paired range belongs to what Orchestrator weighs.
  The next plan should name the paired range from the beginning.
- *Changed before the first fight:* 25e39bf had the old starts again, and `solo-7` as the start if no loss is found. Curriculum pointed out the first,
  Orchestrator decided both. sharpy does not repeat itself, though: of 14 fights that `solo-7` played twice on the same start, none ended the same.

### Result of the second round: no loss of `army/solo-7` against `army/solo-6` found

Played on 2026-12-28 from 06:48 to 07:39 by the plan above, no problems. By its rule the start of the next lesson stays open, and Orchestrator chooses it.

| | `army/solo-6` | `army/solo-7` | `solo-7` less `solo-6`, the range that decides | Compared start by start, information only |
|---|---|---|---|---|
| **Both rounds, 432 each: won** | 242 = 56.0% | 228 = 52.8% | -3.2 (-9.9 to +3.4) | -8.0 to +1.5 |
| **Both rounds: trade** | +9.1 | +8.9 | -0.2 (-4.6 to +4.1) | -3.3 to +2.9 |
| New round, 216 each: won | 120 = 55.6% | 120 = 55.6% | 0.0 (-9.4 to +9.4) | -6.9 to +6.9 |
| New round: trade | +8.6 | +10.6 | +2.0 (-4.2 to +8.2) | -2.3 to +6.3 |

| Fight, 72 each, both rounds | `solo-6` | `solo-7` |
|---|---|---|
| 10 Marine + 5 Marauder with upgrades, the same against it | 64, +26 | 63, +26 |
| 10 Marine + 5 Marauder, the same against it | 56, +19 | 49, +14 |
| 12 Marine + 4 Marauder vs 7 Roach + 16 Zergling | 39, +7 | 39, +7 |
| 16 Marine with Stimpack vs 40 Zergling with speed | 8, -19 | 5, -18 |
| 16 Marine with Stimpack vs 8 Zealot with Charge | 53, +22 | 48, +19 |
| 16 Marine vs 5 Zealot + 3 Stalker | 22, -1 | 24, +6 |

- **The 6.5 points of the first round did not come again** on new starts. That the first round's paired range ended right at 0 was most likely chance.
- **A loss of up to about 8 to 10 points of wins is not ruled out,** nor is it shown. In trade the two are alike.
- **Single fights turn with chance:** 16 Marines against 5 Zealots + 3 Stalkers gave `solo-7` 9 and then 15 of 36, `solo-6` 14 and then 8.
- *Two parts were played again whole, by a mistake of ours in playing them.* At 07:12:55 two containers started in the same second, `solo-6` on Magannatha and on
  Pylon. Results are named by the second, so both went into one file, and when it was set aside 69 of its 72 records were overwritten. No result of
  either was read. Both were played from the start at 07:22, and starts were kept apart from then on. `army_test.py` is fixed in 27d4bd8.
- *Checked afterwards:* 12 files with 36 fights each, one map and one model in each, 432 different starts and none twice, all on 72249ea, and the same
  fights, places and sides as in the first round. For a while two containers played at once, not one as planned.

### How `careful` loses its two worst fights

From the replays of sharpy-v1, without the fights in which nobody was hurt (`research/sharpy_losses.py`). Looked at afterwards: hints for lessons, no
findings. "In range" means at most 5 between the edges, the range of a Marine.

**16 Marine vs 5 Zealot + 3 Stalker** (14 of 34 won): the Zealots are beaten, the three Stalkers win the rest.
- In all 20 losses all 5 Zealots died, and at that moment 10 of our 16 Marines lived on average, with all 3 Stalkers still alive.
- While Zealots live, the Stalkers take almost no damage: 27 of their 480, against 745 to the Zealots.
- After that the nearest Marine is 6.0 away from a Stalker on average, which is a Stalker's range and one more than ours. Only 24% of our Marines
  have an enemy in range. The Stalkers are also faster.
- The shots are spread: in the losses the Stalkers took 357 damage, enough for two of them, but only 0.4 died. Part of it is shields that grew back.
- With 11 Marines or fewer left after the Zealots `careful` won 9 of 27, with 12 or more 5 of 7. Attack-moving and the rule have 9 left and win less.

**16 Marine [Stimpack] vs 40 Zergling** (2 of 32 won): too few shots at the start.
- Stimpack is no problem: first used at the first hit (0.1 s before it), and 94% of our Marines have it in the first 3 seconds.
- In those 3 seconds `careful` kills 7.3 Zerglings, attack-moving 8.7 without any Stimpack, and the rule kiting-stim 10.3. Over the whole fight 24, 20 and 28.
- So its steps back cost about as many shots as Stimpack gives: 8.8 damage for each second of a living Marine, attack-moving 8.9.
  What it gains is time: 23% of the Marines have a Zergling beside them, with attack-moving 44%.
- Our Marines stand equally close together with all three: 1.5 from their middle on average, 0.9 to the nearest three.

## Part 2: our AI in the micro arena against the seven

**Played on 2026-12-27, against attack-moving and against sharpy.** `build_zip.py` packs a model with `ladder_bot.py`, and
`ladder_test.py` plays it in a container without a network. Nothing was uploaded.

### Result against attack-moving: both models win twice as many rounds as attack-moving

10 games for each race and model (seeds 0 to 9), 300 rounds each; attack-moving has 900 rounds from 2026-12-25. No round had a problem or
ended by time. The arena has no fog: our bot saw the whole enemy army at the start of all 600 rounds.

| Rounds won | attack-moving | `army/steady` | `army/careful` |
|---|---|---|---|
| Against Terran | 46% | 69% | 71% |
| Against Protoss | 32% | 62% | 68% |
| Against Zerg | 14% | 61% | 53% |
| **All** | **31%** | **64%** | **64%** |
| Defended rounds | 25% | 65% | 67% |
| Attacked rounds | 37% | 63% | 61% |
| Trade for each 100 of our army | -17 | +22 | +27 |

| By our units | attack-moving | `army/steady` | `army/careful` |
|---|---|---|---|
| Only Marines and Marauders (20 of 30 rounds): the model commands all | 32% | 75% | 78% |
| With Hellions beside them (4 rounds) | 32% | 45% | 42% |
| Only Hellions, Reapers and SCVs (6 rounds): the bot only attack-moves | 27% | 40% | 32% |

- **Where it comes from:** the gain is in the rounds with Marines and Marauders. Ten of the 13 rounds that attack-moving never won in 30
  tries were won at least once. The other three have Hellions or Reapers in them: Protoss 7, Zerg 7 and Zerg 8.
- **What would help most next:** commanding Hellions and Reapers, which are in 10 of the 30 rounds.
- **Limits:** the ten rounds of a game are always the same armies, so these numbers are about these 30 fights and not about others.
  Single rounds have only 10 tries. `careful` won all 40 tries of the four rounds with Marauders and Marines against Zealots and Stalkers
  or against the same army, `steady` 18; this was picked out afterwards, so it is a hint. The six rounds without a model's
  units should be as good as attack-moving; 40% against 27% is within what chance does now and then.

### Result against sharpy-micro-T: we still lose most rounds

10 games for each model, all Terran against Terran, 100 rounds each; attack-moving has 90 rounds from before. No round had a problem.

| | attack-moving | `army/steady` | `army/careful` |
|---|---|---|---|
| Rounds won | 19 of 90 (21%) | 23 of 100 (23%) | 32 of 100 (32%) |
| Defended / attacked | 24% / 18% | 24% / 22% | 32% / 32% |
| Only Marines and Marauders | 6 of 36 | 10 of 40 | 18 of 40 |
| - of these, 5 Marauders and 10 Marines | 0 of 18 | 0 of 20 | 9 of 20 |
| Trade for each 100 of our army | -36 | -31 | -24 |

- `steady` is not better than attack-moving here, although it wins twice as many rounds against an enemy that attack-moves.
- `careful` over all rounds: 32% against 21% can be chance. Its lead with Marauders fits what was seen against attack-moving, but the
  split was looked at afterwards and has few tries. sharpy-v1 has three fights with Marauders and tells more.

### The plan: the same rounds with a model that commands Reapers

Written on 2026-12-28 before any round. The same 300 rounds against attack-moving (10 games for each race, seeds 0 to 9), next to `careful`'s above.
- **Which model:** the first after `army/careful` that met its whole table is `army/solo-6`. If `army/solo-7` (Marauders alone) meets its own, it plays
  instead, so that one test covers both lessons. If not, `solo-6` plays.
- **The model commands exactly** Marines, Marauders, Reapers and Ghosts (no round has a Ghost). Hellions and SCVs attack-move as before.
- **Looked at apart, chosen now, with `careful`'s result:**

| Rounds | Tries | `careful` |
|---|---|---|
| Only Reapers: Zerg 7 and 8, 8 and 10 Reapers against 20 and 27 Zerglings | 20 | 0, attack-moving |
| Reapers beside Hellions: Terran 5 and 6 | 20 | 8, attack-moving |
| Only Marauders: Protoss 3 and 4, Zerg 5 and 6 | 40 | 22, commanded by the model |
| Only Marines, or Marines with Marauders | 160 | 134 |

- Reapers beside other units were in no lesson, so Terran 5 and 6 show something new and are no test of the lesson.
- This is the benchmark and decides about no model: the goal is fights as in ladder games.

### Result of `army/solo-6`: 70% of the rounds, and the gain is in the rounds with only Reapers

Played on 2026-12-28 by the plan above, code 14ccaab. `army/solo-7` missed its table, so `solo-6` played. No round had a problem or ended by time.
Trade is for each 100 of our army, ranges are 95%.

| Rounds | Tries | `army/careful` | `army/solo-6` | Difference in wins | In trade |
|---|---|---|---|---|---|
| **All** | 300 | **64%**, +27 | **70%** (211), +32 | +6 (-1 to +14) | +5 (-3 to +13) |
| Only Reapers | 20 | 0, -80 | 10, -14 | +50 (+28 to +72) | +66 (+49 to +83) |
| Reapers beside Hellions | 20 | 8, -7 | 7, -5 | -5 (-35 to +25) | +2 (-25 to +29) |
| Only Marauders | 40 | 22, +34 | 23, +41 | +2 (-19 to +24) | +7 (-18 to +31) |
| Only Marines, or Marines with Marauders | 160 | 134, +52 | 145, +54 | +7 (0 to +14) | +1 (-6 to +9) |
| Hellions beside Marines | 40 | 17, -3 | 14, -11 | -8 (-29 to +14) | -8 (-24 to +8) |
| Hellions and SCVs, which only attack-move | 20 | 11, +7 | 12, +4 | +5 (-26 to +36) | -3 (-26 to +20) |

Against Terran 71% (`careful` 71%), Protoss 70% (68%), Zerg 70% (53%). Defended 74% (67%), attacked 67% (61%).

- **Reapers alone are the clear gain:** 10 of the 19 more rounds won. 8 Reapers beat 20 Zerglings 9 times in 10, a round that no one of ours had won
  before; 10 Reapers beat 27 Zerglings once. Part of it is that the Reapers are commanded at all: `careful`'s only attack-moved.
- **Over all rounds the lead of 6 points can be chance.** The other parts show no clear difference either.
- **Reapers beside Hellions gained nothing.** The lesson had Reapers only alone, and these Hellions attack-move by themselves.
- **Where most is still lost:** the 8 rounds with Hellions, 33 of 80 won. The model does not command the Hellions.
- The limits named above hold here too: 30 fixed fights, 10 tries each.

### The plan: the same rounds with `army/solo-7`

Written on 2026-12-28 before any round. The same 300 rounds, units and parts as for `solo-6`. Compared with `solo-6`, and with `careful` as information, with
the same unpaired ranges as above. The part that its lesson was about is *only Marauders* (40 tries: `solo-6` 23, `careful` 22). It decides nothing.

### Result of `army/solo-7`: 73% of the rounds, no difference to `solo-6` found

Played on 2026-12-28 by the plan above, code ee0bdbc. No round had a problem or ended by time. Trade is for each 100 of our army, ranges are 95%, unpaired.

| Rounds | Tries | `careful` | `solo-6` | `solo-7` | `solo-7` less `solo-6`, wins | In trade |
|---|---|---|---|---|---|---|
| **All** | 300 | 192 = 64%, +27 | 211 = 70%, +32 | **219 = 73%**, +34 | +3 (-5 to +10) | +3 (-5 to +10) |
| **Only Marauders,** what its lesson was about | 40 | 22, +34 | 23, +41 | 24, +36 | +3 (-19 to +24) | -4 (-27 to +19) |
| Only Reapers | 20 | 0, -80 | 10, -14 | 13, -4 | +15 (-15 to +45) | +10 (-14 to +35) |
| Reapers beside Hellions | 20 | 8, -7 | 7, -5 | 10, +6 | +15 (-15 to +45) | +11 (-16 to +37) |
| Only Marines, or Marines with Marauders | 160 | 134, +52 | 145, +54 | 143, +55 | -1 (-8 to +6) | +1 (-6 to +8) |
| Hellions beside Marines | 40 | 17, -3 | 14, -11 | 18, -1 | +10 (-11 to +31) | +10 (-6 to +26) |
| Hellions and SCVs, which only attack-move | 20 | 11, +7 | 12, +4 | 11, +4 | -5 (-36 to +26) | 0 (-25 to +25) |

Against Terran 73%, Protoss 68%, Zerg 78% (`solo-6` 71%, 70%, 70%). Defended 75%, attacked 71% (74%, 67%).

- **The Marauder lesson does not show here:** 24 of 40 against 23. The four rounds: 11 Marauders against 12 Stalkers 2 of 10 (`solo-6` 2), 6 against 6 Stalkers 9
  (10), 5 against 14 Zerglings and 2 Queens 6 (10), 5 against 13 and 2 Queens 7 (1). 40 tries see only a gain of 20 points or more.
- **Against `careful` it is ahead over all rounds:** +9 points of wins (+2 to +16), trade +8 (0 to +15). 13 of the 27 more rounds won are Reapers alone,
  which `careful`'s bot only attack-moved.
- **What stays weakest:** 11 Marauders against 12 Stalkers, and Hellions beside Marines against 5 Zealots and 3 Stalkers (4 of 20).
- The benchmark decides nothing, and the limits named above hold: 30 fixed fights, 10 tries each.

### The plan: the same rounds with `army/solo-9`

Written on 2026-12-28 before any round. `army/solo-9` is our best model since today. The same 300 rounds, units and parts as for `solo-6` and `solo-7`. Compared with `solo-7`, and with
`solo-6` and `careful` as information, with the same unpaired 95% ranges as above. Its lesson was about Siege Tanks, which no round has, so no gain is expected. Looked at besides all rounds:
*only Marauders* and *only Reapers*, to see that nothing was lost there. Played once, whatever comes out. It decides nothing, and nothing is uploaded.

### Result of `army/solo-9`: 69% of the rounds, no difference to `solo-7` found

Played on 2026-12-28 by the plan above, code abc9349. No round had a problem, one ended by time. Trade is for each 100 of our army, ranges are 95%, unpaired.

| Rounds | Tries | `careful` | `solo-6` | `solo-7` | `solo-9` | `solo-9` less `solo-7`, wins | In trade |
|---|---|---|---|---|---|---|---|
| **All** | 300 | 192 = 64%, +27 | 211 = 70%, +32 | 219 = 73%, +34 | **208 = 69%**, +31 | -4 (-11 to +4) | -3 (-10 to +4) |
| **Only Marauders** | 40 | 22, +34 | 23, +41 | 24, +36 | 24, +37 | 0 (-21 to +21) | +1 (-19 to +21) |
| **Only Reapers** | 20 | 0, -80 | 10, -14 | 13, -4 | 15, +2 | +10 (-18 to +38) | +6 (-18 to +29) |
| Reapers beside Hellions | 20 | 8, -7 | 7, -5 | 10, +6 | 9, -2 | -5 (-36 to +26) | -8 (-34 to +18) |
| Only Marines, or Marines with Marauders | 160 | 134, +52 | 145, +54 | 143, +55 | 137, +52 | -4 (-11 to +3) | -3 (-10 to +4) |
| Hellions beside Marines | 40 | 17, -3 | 14, -11 | 18, -1 | 12, -11 | -15 (-36 to +6) | -10 (-26 to +6) |
| Hellions and SCVs, which only attack-move | 20 | 11, +7 | 12, +4 | 11, +4 | 11, -1 | 0 (-31 to +31) | -5 (-31 to +21) |

Against Terran 68%, Protoss 68%, Zerg 72% (`solo-7` 73%, 68%, 78%). Defended 72%, attacked 67% (75%, 71%).

- **Nothing was lost where we looked for it:** only Marauders 24 of 40 as before, only Reapers 15 of 20. So few tries see only large losses.
- **No gain, as expected:** the lesson was about Siege Tanks, and no round has any.
- **Over all rounds a small loss is not ruled out,** and the lead over `careful` is no longer clear: +5 points of wins (-2 to +13); `solo-7` had +9 (+2 to +16).
- **What stays weakest:** 11 Marauders against 12 Stalkers (2 of 10), and Hellions beside Marines against 5 Zealots and 3 Stalkers (2 of 20). The Hellions attack-move by themselves.
- The benchmark decides nothing, and the limits named above hold: 30 fixed fights, 10 tries each.

### How it is built

1. **`ladder_bot.py`**, a python-sc2 bot that plays `ModelPolicy`'s part in a game that it did not start. `ModelPolicy`
   cannot be used as it is: it gets everything from `battle.Game`, whose calls to the game wait for each other in a way
   that is not possible inside a bot. The bot uses `View`, `PPO.load` and `View.orders` directly:

   | `ModelPolicy` takes from `battle.Game` | In the arena |
   |---|---|
   | `unit_data`, `start_raw` | the game data and game info that python-sc2 has asked for. `start_raw` after the first observation |
   | `client`, `observation` | the same, from python-sc2 |
   | our units | our living units that are not buildings |
   | which enemies are hidden | none: the game's own fog hides them |
   | the mission: where the visible enemies are, or were last known | the same. At the start of a round, before anything is seen, the place where the enemy's units start |
   | `frames` and `TIME_LIMIT` for the time left | the round's own clock, which starts again at each kill |

2. **`build_zip.py`** again, for a model of `runs/army/`. In the zip: `run.py`, `ladder.py`, `ladder_bot.py`, `policy.py`,
   `view.py`, `sight.py`, `terrain.py`, `missions.py`, `battlefield.py`, `battle.py`, `abilities.py`, `upgrades.py`,
   `lessons.py`, `attack_move.py`, `seats.py` (the model's file refers to it), and the model. It loads the packed bot once in a container, as the user without a name, before it
   writes the zip. Never `.env`.
3. **A new round** is when units of ours appear that were not there before: then `View.reset()`.
4. **Units the model was not trained with**, such as Hellions and Reapers, attack-move. `army/steady` and
   `army/careful` learned with Marines and Marauders.

5. **An old model gets only the inputs that it knows**, as in `ModelPolicy`: `steady` and `careful` know 379 of today's 437.

### What will differ from training, so look at it first

- **The clock.** The model learned with 2,688 frames for a whole fight. A round ends 960 frames after the last kill, and
  then the defender wins. The model has no input for being the defender. First try: tell it the time that is left as a
  share of 2,688 frames, so that the same number means the same time.
- **The fog is real.** The models have been tested with `--fog`, which imitates it, so this should not surprise them.
- **The ground:** one flat, open field. All its walls are read from the map.

### Order of work, and what it costs

1. The bot and the packer, with fast tests. Done.
2. One game against attack-moving, to see that the model really commands every round: `ladder_test.py` already counts the
   steps on which a bot failed, if the bot logs "Micro failed".
3. 10 games for each race against attack-moving, next to the numbers in `docs/facts.md`: 30 games of about 12 seconds.
4. 10 games against sharpy-micro-T, about 30 seconds a game. The old reference is attack-moving with 21% of 90 rounds. Two
   games in one container.

Nothing is uploaded and no aiarena match is requested.

## `army/solo-9` in sharpy-v1, plan

Written on 2026-12-28, before any fight of it was played. It starts when Curriculum writes that the last row before it is met.

- **Played:** the 432 starts that `army/solo-7` has (seeds 0 to 2 and 200000 to 200002, 216 each), with the same code (72249ea), `--advance`, hidden map, in one container. Each part is checked to have the same starts.
- **Limits:** `army/solo-9` loses at most 5 points of wins and at most 5 of trade, against `army/solo-7` on all 432 starts, and against `army/careful` on the 216 that it has (seeds 0 to 2). The measured difference decides, not its range.
- **Ranges:** 95%, paired by start, fixed now. They are reported and decide nothing.
- **No verdict before all 12 parts are played, and no second look.** A part that breaks off is set aside unread and played again whole.
- *Not tested here:* Siege Tanks, which this lesson is about. Our armies in sharpy-v1 are Marines and Marauders only.

### Result of `army/solo-9`: both limits are met, and no difference to `solo-7` found

Played on 2026-12-28 from 16:38 to 17:32, code 72249ea, all 12 parts whole at the first try, the same starts, none with a problem. Lowest free memory 3.9 GB.

| | Starts | Before | `army/solo-9` | Wins, difference | Trade, difference | Limit -5 and -5 |
|---|---|---|---|---|---|---|
| **Against `army/solo-7`** | 432 | 228 = 52.8%, +8.9 | 240 = 55.6%, +10.7 | +2.8 (-2.1 to 7.6) | +1.8 (-1.1 to 4.8) | met |
| **Against `army/careful`** | 216 | 117 = 54.2%, +8.5 | 128 = 59.3%, +12.1 | +5.1 (-1.5 to 11.7) | +3.6 (-0.5 to 7.8) | met |

- **Not shown to be better either:** all four ranges include 0.
- *The two halves differ:* on the seeds 0 to 2 it won 9.3 points more than `army/solo-7`, on the new ones 3.7 less. From the first half to the second `army/solo-7` rose from 50.0% to 55.6% and `army/solo-9` fell from 59.3% to 51.9%. `careful` played only the first half, where `army/solo-9` did best, so the +5.1 may flatter.
- *No single fight or map* has a range that leaves 0 out. The two weak fights stay weak: 29 of 72 against 5 Zealots + 3 Stalkers, 7 of 72 against 40 fast Zerglings.
- *Not tested:* Siege Tanks, as our armies here have none.
