# Upgrades and Stimpack in our fights: findings and plan

Written on 2026-12-26, before the code was changed. The probes are in [research](research). What was built, and how it went, is in section 5.

## 1. A fight can give each side its own upgrades: checked in the game

- The library that our maps already load can set the level of one upgrade for one player, and 0 takes it back. The micro arena does the same
  between its rounds. We already replace the start script of our maps, so it gets one small trigger that reads a chat message from our
  program: `1 Stimpack 1 2 Charge 1` means player, upgrade, level.
- [upgrades_probe.py](research/upgrades_probe.py) measured units of both players before, with and after each upgrade: Stimpack (Marine and
  Marauder), Combat Shield, infantry weapons 1 and armour 1, Zergling speed and attack speed, Charge, Adept glaives, Roach and Baneling
  speed, Protoss weapons 1 and shields 1, Roach attack 1. Each had its effect, for that player only, and was gone after level 0 and on a new
  map. Zergling attack level 2 worked together with level 1. Concussive Shells: checked for us only; the Zealot that is hit walks at half speed.
- Not checked: whether the chat shows in replays and videos, and the variant of the maps in which the game's computer player thinks.

## 2. What the policy sees

The game's unit data stays at the base values when an upgrade is there, and `view.py` takes speed and time between shots from it.

| | Base, what the input says | Measured with the upgrade | What tells the policy now |
|---|---|---|---|
| Marine, Marauder with Stimpack active: speed | 2.25 | 3.38 | "active" flag, for our own |
| the same: frames between shots | 13.8 / 24.0 | about 9.6 / 16.5 | "active" flag; the real cooldown is an input |
| Zergling speed | 2.95 | 4.70 | velocity |
| Zergling attack speed: frames | 11.1 | about 8.3 | nothing |
| Zealot with Charge: speed | 2.25 | 3.38 | velocity |
| Adept glaives: frames | 36 | about 25 | nothing |
| Roach speed | 2.25 | 3.00 | velocity |
| Baneling speed | 2.50 | 2.95 | velocity |
| Hit by Concussive Shells: speed | 2.25 | 1.12 | velocity |
| Combat Shield; attack and armour levels | right | | health, and the damage of a hit |

Two small errors besides: a Roach's attack level counts 2, `view.py` counts 1; the level of Protoss shields is not used.

- **None of this blocks Stimpack.** The policy already sees that it is ready and active, what it costs, and its real cooldown.
- **Cheap to fix, about 40 lines:** speed and time between shots of our own units from our known upgrades, and of all units from what shows
  on them (Stimpack, slowed). The inputs keep their number and meaning, and stay exactly the same in fights without upgrades, so every model
  still loads and plays the old fights as before.
- **Not worth it now:** an enemy's hidden upgrades. A real game does not tell them either. Velocity shows speed; attack speed would have to
  be guessed.

## 3. Three fights that are hard without Stimpack

The kiting rule, with and without this addition: a unit uses Stimpack when an enemy is in range or at most 1 beyond, it is not active,
and the unit has more than twice the health that it costs. Our army has the upgrades both times; only their use differs. 288 fights each
on Ley Lines, Persephone and Pylon, hidden enemies ([stim_probe.py](research/stim_probe.py)):

| Ours | Enemy | Without using it | Using it |
|---|---|---|---|
| 16 Marines | 40 Zerglings with speed | 0% | 54% |
| 16 Marines | 8 Zealots with Charge | 1% | 82% |
| 12 Marines + 4 Marauders | 10 Roaches, 22 Zerglings with speed | 0% | 63% |

Ours have Stimpack and Combat Shield, in the last fight also Concussive Shells. The sizes were chosen on 48 fights each on Pylon, and
matter much: 9 Zealots instead of 8 gave 13%, 11 Roaches + 24 Zerglings 2%.

**What that means for learning:** without Stimpack there is almost nothing to win, so a policy that never tried it would hardly find it by
itself. Lessons from the rule, as for `army/marksman`, fit better than PPO. The rule using Stimpack is the bar.

## 4. Plan

1. **Upgrades in fights.** `Fight` gets the upgrades of each side, `Game.stage` sets them before the units appear and takes the old ones
   back, and stops with an error if what the game shows (our upgrades, levels, health) is not as planned. They become part of a fight's
   name and of the result records, so that the dashboard does not mix fights with and without them. Fights without upgrades send
   nothing and keep their names. Tests in the game: both sides, no leak, a replay that opens.
2. **The three fights and the rule** in `army_test.py` and `lessons.py`.
3. **The cheap fix of the inputs** from section 2, with a test that fights without upgrades give the same inputs as before.
4. **Check that nothing old changed:** `army/marksman` on 10 Marines on both sides, the same starts before and after.
5. **Then a look, no training:** `army/marksman` as it is in the three fights. Whether and how to teach Stimpack is a plan of its own.

Steps 1 to 3 touch `battle.py`, `battlefield.py`, `army_test.py`, `army_env.py`, `lessons.py`, `view.py` and `dashboard/collect.py`, so
nothing else should change them meanwhile.

## 5. Built, and the results

- **Upgrades in fights:** `upgrades.py` has the names, `Fight.upgrades` says which side has which, `Game.stage` sets them. It stops with an
  error if our own are not as planned. The enemy's cannot be seen; they are sent before ours, so ours show that the message arrived.
  Records of such fights have `ours_upgrades` and `theirs_upgrades`, and the dashboard keeps them in a set of their own.
- **Inputs:** smaller than planned. Of what our infantry can have, only Stimpack and being slowed change speed or time between shots, and
  both show on the unit, ours or the enemy's. Our researched upgrades need no code for that yet. The Roach's attack level counts 2 now.
- **Nothing old changed:** `army/marksman` played 256 fights without upgrades with the old and the new code ([same_play.py](research/same_play.py):
  4 kinds of fights, Ley Lines and Pylon, both sides). Every input, possible action, order and result was the same, as it was when the old
  code played twice. The dashboard made the same rows of 48,786 old records.

The six fights, 144 each on all six maps, hidden enemies, most likely actions. In brackets: the share of our army's value left.

| Ours | Enemy | Rule without Stimpack | Rule with it | `army/marksman` |
|---|---|---|---|---|
| 16 Marines | 40 Zerglings with speed | 0% (0%) | 51% (18%) | 3% (1%) |
| 16 Marines | 8 Zealots with Charge | 1% (0%) | 83% (28%) | 19% (6%) |
| 12 Marines + 4 Marauders | 10 Roaches, 22 Zerglings with speed | 1% (0%) | 61% (21%) | 13% (4%) |
| 10 Marines, only Stimpack | 20 Zerglings | 99% (51%) | 100% (94%) | 97% (69%) |
| 10 Marines + 5 Marauders | the same, with the same upgrades | 56% (21%) | 96% (50%) | 67% (26%) |
| 12 Marines + 4 Marauders, held out | 8 Zealots with Charge, 3 Stalkers | 0% (0%) | 60% (21%) | 11% (3%) |

- The first three were sized on Pylon, one of the six maps. Without Pylon the rule with Stimpack wins 49, 82 and 60%. The held-out one was
  sized on 24 fights on Ley Lines.
- **`army/marksman` hardly uses Stimpack:** 12 times in 36 fights, though it could in over 90% of its decisions. The rule uses it 1.0 to 1.4
  times per unit and fight.
- **No fight here punishes Stimpack.** The last two open ones were meant to, but the rule keeps more of its army with it there too. So
  lessons from these fights can teach when to start it, near an enemy and not again while it is active, but not when to leave it.
- **The enemy never uses Stimpack** in the equal fight, as the scripts that command him do not know abilities.
- Not checked: whether the chat messages show in replays and videos.

## 6. An enemy that uses Stimpack, and a fight that punishes it

**The enemy:** `--opponent attack-move-stim` attack-moves as before, and each unit uses Stimpack at the same moments as `kiting-stim`: an
enemy at most 1 beyond its range, not active, more health than twice the cost. `attack-move` is unchanged. 10 Marines + 5 Marauders on
both sides with the same upgrades, 144 fights on six maps, hidden enemies:

| Won by | Enemy never uses it (section 5) | Enemy uses it |
|---|---|---|
| Rule without Stimpack | 56% | 9% |
| Rule with it | 96% | 53% |
| `army/marksman` | 67% | 10% |

So the 96% in section 5 was mostly the enemy leaving his upgrade unused.

**The search:** the rule with and without Stimpack, our army with only that upgrade ([stim_costs_probe.py](research/stim_costs_probe.py)). 17
fights on Ley Lines, 48 each way, in two rounds; the second had sizes in between. In the first two the enemy had Stimpack too. The three that looked worst for Stimpack played again on Persephone, Pylon
and Torches, 288 each. The limit, written before the search: at least 10 points fewer wins with it, 95% range below 0.

| Ours | Enemy | Without | With | Difference, in points |
|---|---|---|---|---|
| 10 Marines | 7 Hellions | 61% | 49% | **-12.8 (-20.3 to -5.4)** |
| 16 Marines | 9 Adepts | 41% | 41% | -0.7 (-7.2 to +5.8) |
| 16 Marines | 7 Adepts that shoot faster | 93% | 89% | -4.5 (-8.9 to -0.1) |

- **One fight punishes Stimpack: 7 Hellions.** It is in `army_test.py` in a group of its own, `RESTRAINT`, so that the set `upgrades-v1` stays
  as it is. On all six maps, 144 each: rule 60% without, 43% with, `army/marksman` 29%.
- A likely reason, not tested: Hellions hurt several Marines at once, and with 10 health less a Marine dies to fewer hits.
- **It is one example for lessons;** section 7 has two others, kept out of them. A policy could learn "not against Hellions" instead of when it pays. In lessons, `kiting` has to be the teacher there.
- Banelings, Reapers and Stalkers did not punish it. Banelings with Zerglings, all fast: 4% without, 69% with (48 fights).
- Not usable: sieged Siege Tanks and 2 Colossi with 2 Zealots, which the rule never beat either way. With 3 sieged tanks the game itself
  ended the match as a defeat for both, probably because nobody fought for long.
- Not tried: units that start with little health. The rule leaves Stimpack alone at 20 health or less, and staging cannot set health yet.

## 7. Two more fights that punish Stimpack, kept out of all lessons

**6 Ghosts and 3 Immortals, each against 14 Marines with only Stimpack.** Rule with and without it, 288 fights each on Persephone, Pylon and
Torches. The limit was the one of section 6, written before the search:

| Ours | Enemy | Without | With | Difference, in points |
|---|---|---|---|---|
| 14 Marines | 6 Ghosts | 63% | 9% | **-53.8 (-60.1 to -47.5)** |
| 14 Marines | 3 Immortals | 76% | 24% | **-52.8 (-59.1 to -46.5)** |

Both are in `RESTRAINT` in `army_test.py`, marked `held_out`.

**The search** ([restraint_probe.py](research/restraint_probe.py)) had 17 fights on Ley Lines, 48 each way, in two rounds:

- Round 1 changed the number of enemies, against 16 Marines. Nothing punished Stimpack, but one enemy more or less often flipped the
  fight from always to never won. There, 3 Immortals cost only 4 points and 5 Ghosts none.
- Round 2 changed the number of our Marines instead. It was added after seeing round 1. It gave the two fights above (-54 and -60 points).
- Stimpack helped clearly in 9 of the 17, most against 1 Ultralisk (4 to 100%) and 1 Thor (10 to 96%). In the other 6, Archons, Ghosts,
  Immortals or Hellbats alone, there was no clear difference.

What to keep in mind:

- **The cost depends on the size of the fight**, not only on the enemy: with 16 Marines instead of 14, Immortals hardly punish it.
- A likely reason, not tested: Ghosts and Immortals need 3 hits for a Marine with 45 health and 2 with 35, and they shoot farther than
  Marines, so moving faster does not avoid the hits. A Thor needs one volley either way, and there Stimpack only helps.
- It is the rule's way of using Stimpack that loses, at the start of the fight. Another use, or none by some Marines, was not tried.
