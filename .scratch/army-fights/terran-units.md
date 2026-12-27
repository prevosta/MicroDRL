# Terran ground units: what each needs before we train it

Written on 2026-12-27, before any new probe. The user wants each Terran ground unit trained by itself against diverse enemies, then mixed
armies. SCVs and landed Vikings are in (the user, 2026-12-27). Fights, teachers and the order of training are Curriculum's.

**In short**

- **Eight of the twelve can be staged and trained with their weapons as the code is:** Marine, Marauder, Reaper, Hellion, Hellbat, Siege Tank
  (not sieged), Thor and landed Viking. So can the SCV and the Ghost, without repair and without their abilities. The **Cyclone** can too, but it
  casts Lock On by itself, so that is not "weapons only". Only the **Widow Mine** cannot: without burrowing it does nothing.
- **Nothing here needs a new input or action.** They stay 379 and 61, so old models load. They also play the old fights identically, if two rules are
  kept, which are under "What to build".
- **The weapon values come from the game's own data.** I know of no wrong one among these units, but not all were checked with real hits. Probe 1
  does that, in about 10 minutes, and should come before Curriculum's first measurement.

## The units

"Measured" was seen in our 4.10 game on 2026-12-25 ([abilities_probe.py](research/abilities_probe.py)). "Notes" is from Blizzard's
[4.7.1 patch notes](https://news.blizzard.com/en-us/article/22771167/starcraft-ii-4-7-1-patch-notes), "memory" is my own knowledge. Both have to be
measured before they go into `abilities.py`. Ranges are to the target's edge.

| Unit, and its name in a fight | Weapons and abilities | Missing in the code | Trainable today |
|---|---|---|---|
| **Marine** | Range 5. Stimpack | nothing | yes |
| **Marauder** | Range 6, more against armoured. Stimpack, slowing shells | nothing | yes |
| **Reaper** | Range 5. Grenade, which has its row. Jumps cliffs | Cliffs count as walls for it, so it is told of no jumps | yes, also the grenade |
| **Hellion** | Range 5, 8 damage, a shot every 40 frames (measured), hits all in a line (memory). Turns into a Hellbat | The line, and the change of form | yes |
| **Hellbat**, `HellionTank` | Range 2, hits all in a cone (memory) | The same | yes |
| **Siege Tank**, `SiegeTank` | Range 7 (memory). Sieged: range 13, 40 damage, every 48 frames, speed 0 (measured). It hurts friends and cannot hit within 2 (memory) | Both forms | not sieged: yes |
| **Thor** | Range 7 against ground (memory). A second mode, only for its weapon against air | The mode | yes |
| **Viking, landed**, `VikingAssault` | Shoots ground only. Lifts off | The other form | yes |
| **SCV** | Melee, weak. Repair | Repair | yes |
| **Cyclone** | Range 5, 18 damage. Lock On: 400 damage in 14 seconds (notes), from 7 away, **cast automatically** (measured) | Lock On | yes, but unseen by the model |
| **Ghost** | Range 6, more against light (memory). EMP and Snipe, both from 10 away (measured). Cloak | All three abilities | weapon only |
| **Widow Mine**, `WidowMine` | No weapon in the game's data, burrowed or not. Its attack is an ability with range 5, cast automatically (measured) | Everything | **no** |

**For Curriculum's measurement with weapons only:**

- **Cyclone:** attack-moving Cyclones should lock on by themselves. While they do, the inputs show a loaded weapon that does not shoot. Measure it, but do
  not call it "weapons only", or wait for its row.
- **Hellion, Hellbat:** the hit is right for one target, but no input tells that it hits others. The enemy's `crowd` input shows who stands close.
- **Large units** (Thor, Siege Tank): walls and narrow passages are measured for the ground, not for the size of the unit. They may get stuck where the inputs
  say that there is room. Look at the fights that end by time.

**SCV: what "is a worker" does on our side.** Very little. The limit of four worker slots is only for enemies. Ours count as fighters in the end of a fight, and
only carry the flag in their own inputs and in their allies'. Whether attack-moving enemies prefer other targets to SCVs is the game's choice; probe 5 looks.
*Repair* is off unless switched on, works only on machines and buildings, and costs minerals and gas (memory). As the user decided on 2026-12-25 that it stays
automatic, it needs one order at the start of a fight that switches auto-cast on, some resources, and no action. It is worth nothing in an army of
SCVs with Marines, only next to Hellions, Tanks, Thors and the like.

**Viking: nothing has to be blocked.** The policy can only use abilities with a row, and lift-off has none. The test that every ability has a row needs
to be told that we leave it out on purpose.

## What to build

In the table, for any unit. No unit is named in `view.py`.

| Step | What | For | Files |
|---|---|---|---|
| 1 | **Forms.** One row for each direction, with the existing `changes_form`. Range, radius and damage in that row tell of the form it leads to. A unit with speed 0 gets no moves and no attack beyond its range. A new column says how near is too near | Siege Tank; later Viking, Hellion and Hellbat, Thor | `abilities.py`, `view.py` |
| 2 | **Lock On** as a row aimed at an enemy, with its cooldown, and whether it is going on | Cyclone | `abilities.py`, perhaps `view.py` |
| 3 | **Burrowing** as a form of step 1, and the mine's attack as a row aimed at an enemy. The game may keep casting it by itself | Widow Mine | `abilities.py` |
| 4 | **Snipe,** with a new column for whom it works on (only living units). **EMP,** with a new column for shields. Cloak later | Ghost | `abilities.py`, `view.py` |
| 5 | Auto-cast switched on at the start, and resources | SCV | `battle.py` |
| 6 | Damage by abilities counts for the unit that did it. Curriculum's lessons do not use it now, a training with rewards would | Cyclone, Mine, Ghost, Reaper | `army_env.py` |

**Two rules that keep the old fights identical:**

1. *An ability with damage and a radius also shows on enemies that have it.* EMP must therefore not be written as damage, or the inputs change in our fight against
   6 Ghosts. For the same reason, no splash row for Hellions: 7 of them are in a fight too.
2. *New blocks on actions* only apply to what no unit of ours had before: speed 0, too near, wrong kind of target.

After each step, `army/steady` and `army/stim` play the old fights with old and new code, as was done for upgrades. All must be identical.

**What stays hard to see for a model:**

- Damage inputs end at 90. Lock On, Snipe and the Mine's hit all look the same there. They still differ in range, energy, cooldown and duration.
- Health and shields are one number, so a Ghost cannot tell whom EMP hurts most. That would be new inputs. An old model can get them with weight 0, as
  was done for the mark on the weakest enemy.
- **Cloak and detection are not covered.** Burrowed Mines and cloaked Ghosts are not told whether the enemy can see them. Our staged enemies have no detectors
  unless we add them, so such fights would flatter us. Take detectors into some of the Mine's fights.
- A Tank sieged at range 13 shoots farther than it sees (memory: 11), so it needs allies in front. By itself it can only use part of it.
- The Mine shoots about twice a minute (memory) and fights last two minutes. Judge it by value destroyed too, not only by wins.

**Order.** Curriculum's is by gain: Tank, Mine, Ghost, Cyclone, Reaper, Thor, SCV. By effort I would only change two things: **the Reaper's grenade first,** as it
needs nothing from me, and **Lock On beside the Tank,** as it is one row and the Cyclone uses it anyway. Thor modes last: they only matter against air.
**No new upgrades at first.** Those of vehicles, and of Hellions, Mines, Cyclones and Ghosts, are not in `upgrades.py`.

## Probes in the game

All in one container, in a place that Curriculum says is free, never during lessons. The times are estimates, for writing, running and correcting. They follow
the earlier probes, of which most ran for 1 to 3 minutes.

| Probe | What it settles | Time |
|---|---|---|
| **1. Weapons** | Data of all units in all forms: cost, speed, size, weapons, offered abilities. One hit and the time to the next, against a light and an armoured target, next to what the inputs say | 10 minutes |
| **2. Forms** | Time to siege, unsiege, burrow and lift; which orders are refused meanwhile and after; the nearest range of a sieged Tank; its circle, on friends too; whether the cost stays the same | 10 minutes |
| **3. Lock On** | When the game casts it: on attack-move, on a chosen target, while walking. Damage over time, at what distance it breaks, cooldown, how it shows, whether the weapon shoots meanwhile | 5 minutes |
| **4. Mine and Ghost** | Mine: damage, circle, friends, cooldown, whether burrowed Mines can be hit. Snipe: cost, damage, what breaks it. EMP: circle, shields, energy | 10 minutes |
| **5. SCV** | Whom enemies shoot first with SCVs and Marines side by side; auto-cast of repair, its cost, whether it works on attack-move | 5 minutes |
| **6. Nothing old changed** | The old fights with old and new code, after each step | 10 minutes each |

So about 40 minutes for probes 1 to 5. What they measure goes to `docs/facts.md` and into tests in `tests/test_view_in_game.py`, as for the present rows.

## Who changes what, agreed with Curriculum on 2026-12-27

- **Inputs:** `abilities.py`, `view.py`, `upgrades.py`, `battle.py`, `sight.py`, the credit for damage in `army_env.py`, their tests, `docs/facts.md`.
- **Curriculum:** `lessons.py`, `train.py`, fights and sets in `army_test.py`, `training-proposals.md`, the rest of `army_env.py`. This includes a
  new kiting rule beside the old one: the old one steps back only in the last 11 frames of the cooldown, which fits a Marine but not a Hellion.

## Kept for later: Medivacs

From reading the code, not planned further:

- The 379 inputs and 61 actions would do. An ability can already be aimed at one of the four nearest allies, and flying is covered.
- **Healing is cast automatically** (measured, from 4 away, 50 energy at the start), and the user decided that it stays so. It probably stops during a plain move. So a
  Medivac needs an order that heals on the way, and today attack-moves are blocked for units without a weapon.
- The game already counts an army of only Medivacs as beaten. But they cost as much as four Marines each, so "value left" would look good in lost fights.
