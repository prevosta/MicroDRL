# Terran ground units: what each needs before we train it

Written on 2026-12-27, before any new probe. The user wants each Terran ground unit trained by itself against diverse enemies, then mixed
armies. SCVs and landed Vikings are in, and the policy learns repair and all that Medivacs do (the user, 2026-12-27). Fights, teachers and the order of training are Curriculum's.

**In short**

- **Eight of the twelve can be staged and trained with their weapons as the code is:** Marine, Marauder, Reaper, Hellion, Hellbat, Siege Tank
  (not sieged), Thor and landed Viking. So can the SCV and the Ghost, without repair and without their abilities. The **Cyclone** can too, but it
  casts Lock On by itself, so that is not "weapons only". Only the **Widow Mine** cannot: without burrowing it does nothing.
- **Actions stay 61. Inputs grow from 379 to 437** (2026-12-27), before any training used the new ones. Old models load and get only what they knew. They
  also play the old fights identically, if two rules are kept, which are under "What to build".
- **The weapon values come from the game's own data, and real hits agree** (2026-12-27, [facts](../../docs/facts.md)), but for Cyclones, which use Lock On by themselves.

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
*Repair* works only on machines and buildings (memory), so it is worth nothing next to Marines, only next to Hellions, Tanks, Thors, Medivacs and other SCVs.
The policy is to learn it: see "Repair, healing and Medivacs".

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
| 5 | Repair, healing, boost, pickup and drop: see "Repair, healing and Medivacs" | SCV, Medivac | see there |
| 6 | Damage by abilities counts for the unit that did it. Curriculum's lessons do not use it now, a training with rewards would | Cyclone, Mine, Ghost, Reaper | `army_env.py` |

**Two rules that keep the old fights identical:**

1. *An ability with damage and a radius also shows on enemies that have it.* EMP must therefore not be written as damage, or the inputs change in our fight against
   6 Ghosts. For the same reason, no splash row for Hellions: 7 of them are in a fight too.
2. *New blocks on actions* only apply to what no unit of ours had before: speed 0, too near, wrong kind of target.

After each step, `army/steady` and `army/stim` play the old fights with old and new code, as was done for upgrades. All must be identical.

**What stays hard to see for a model:**

- Damage inputs end at 90. Lock On, Snipe and the Mine's hit all look the same there. They still differ in range, energy, cooldown and duration.
- **Cloak and detection:** a unit now knows that it is hidden, and how far each enemy detects. Our staged enemies have no detectors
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
| **5. SCV** | Whom enemies shoot first with SCVs and Marines side by side; repair by itself and ordered: rate, cost, whom it works on | 5 minutes |
| **7. Healing** | Rate, energy for each point of health, range; whether it goes on during a move; whether auto-cast can be switched off; an order on an unhurt or far ally | 5 minutes |
| **8. Boost** | Speed, duration, cooldown | 3 minutes |
| **9. Pickup and drop** | Time and range to load, also a unit that walks or shoots; time to unload one and several; **whether the weapon is ready when dropped**; what the game says when a full Medivac dies | 10 minutes |
| **6. Nothing old changed** | The old fights with old and new code, after each step | 10 minutes each |

So about 40 minutes for probes 1 to 5, and 20 for 7 to 9. What they measure goes to `docs/facts.md` and into tests in `tests/test_view_in_game.py`, as for the present rows.

**All probes but 6 ran on 2026-12-27**; the numbers are in [facts](../../docs/facts.md). What they mean for building:

- "Changing form" follows the unit's order, as the type changes long before the unit is ready.
- The inputs show splash for the sieged Tank, Ultralisk, Archon and Colossus.
- Fights with SCVs need minerals and gas, or nothing is repaired.
- An SCV or Medivac told to move stops repairing or healing, so the policy has to leave it at its work.
- Pickup does not make a weapon ready sooner. It saves a hurt unit, and the weapon loads on inside.
- All passengers die with their Medivac, and the game reports it, so losses are counted right.
- A Cyclone locks on by itself when it attack-moves, not when told to attack one target.
- Still open: how long a Mine needs to be ready again, how a Mine's circle hurts friends, whether a Cyclone keeps its lock when it is told to attack another, and a Thor's splash in the air.

## Who changes what, agreed with Curriculum on 2026-12-27

- **Inputs:** `abilities.py`, `view.py`, `upgrades.py`, `battle.py`, `sight.py`, the credit for damage in `army_env.py`, their tests, `docs/facts.md`.
- **Curriculum:** `lessons.py`, `train.py`, fights and sets in `army_test.py`, `training-proposals.md`, the rest of `army_env.py`. This includes a
  new kiting rule beside the old one: the old one steps back only in the last 11 frames of the cooldown, which fits a Marine but not a Hellion.

## Repair, healing and Medivacs

The user decided on 2026-12-27, as passed on by the Orchestrator, that the policy itself learns repair, healing, pickup and drop, and the boost. Before,
healing and repair were to stay automatic. Repair, healing, the boost, pickup and drop were built on 2026-12-27. No model or rule has played with them yet.

### Repair and healing

- **A row each, aimed at an ally.** That kind of aim is there already, one action for each of the four ally slots.
- **Auto-cast is switched off** for Medivacs, once, when we first see them. The game can only toggle it, and that of new SCVs is off already, so theirs is left alone. Else the game heals too, and the policy cannot learn
  what its own choice was worth. Scripts and the enemy keep auto-cast. The order to switch it is of another kind than those that `view.py` gives now, so whoever
  sends orders has to pass it on (`battle.py`, the bot).
- **The four nearest are not enough.** In a group of ten, the one who is dying is often not among them. *Only for units that heal or repair,* the slots first hold the
  hurt allies near it that it can treat, most hurt first, then the nearest. All other units keep their slots. No fight of ours has had a healing
  unit, so old models play them identically.
- **Whom it works on** is a column of the table: Medivacs treat living units, SCVs machines and buildings. Snipe needs the same column.
- **No limit by range for these two.** The game walks or flies there by itself, and an SCV has to touch what it repairs.
- *"Has no weapon"* blocks only the attacks, which is right. Abilities and the 8 moves are not blocked by it. With auto-cast off, an attack-move would do nothing
  for a Medivac that a move does not.
- *Rewards:* healing already counts for the army, as life regained is the opposite of life lost. The healer's own part needs the credit of step 6.
- *Repair costs* minerals and gas (memory), so staged fights must give us some. The cost is not counted in army value.

### Three slots for four abilities

The Orchestrator's guess holds, and it is even simpler: **load and unload share a slot without excluding each other.** Each slot has an action "on itself" and four
"on an ally". On itself means unload here, on an ally means pick it up. A Medivac with one unit inside can still pick up a second. As built: slot 1 heal, 2 boost,
3 cargo. The row needs a second order for "on itself". Dropping at another spot than below the Medivac is left out at first: it can fly there.

### Units inside

**Built as the table below says, except** "What tells the Medivac": it sees how full its hold is, and that someone is inside, but not who or how
hurt. A drop lets everyone out below the Medivac.

**Before that** (from the code): the unit leaves the game's list. We only take units out when the game says that they died, so it
stays in our army as we last saw it. It counts as alive, for army value and for the end of the fight, and is neither lost nor saved in the reward. But the
inputs show it, to itself and to others, **standing where it was picked up,** and it goes on getting orders there. That is wrong and has to be changed first.

| Question | Proposal |
|---|---|
| Who is inside | The game tells for each of our Medivacs: which units, with health and energy |
| What it sees and does | Nothing. Its seat is empty, as for a dead unit, and it gets no orders |
| Lessons and rewards | They already skip empty seats, and give what happens meanwhile to the unit's last decision. A seat that fills again works too, by the code; a test has to show it |
| Army value, end of a fight | Alive, with the health it has inside. A Medivac with a fighter inside can still fight. Hiding until the time runs out is not a win, as before |
| Army totals in the inputs | Not counted while inside, as it cannot shoot |
| If the Medivac dies | Those inside die too (memory). If the game does not report these deaths, we must, **or the fight would only end by time** |
| What tells the Medivac | Those inside take ally slots, the most hurt first, at most two of the four, at distance 0. The cargo slot shows "active" while someone is inside |
| What tells the others | Nothing more. A picked up ally is simply gone for a while |

**The hard part is that two units decide.** The Medivac picks up, but the picked one knows nothing of it and may walk away, and after the drop it has to fight on. So
the first teacher should be a rule for the Medivac alone: pick up the most hurt ally that is under fire, drop it at once, a little away from the enemy.

### Flying

Mostly there: no walls, a straight way to the mission's place, sight over cliffs (checked), and each enemy slot says how hard and how far it can hit *this* unit, so
0 for enemies that cannot shoot up. Open: at the edge of the map all 8 moves are allowed. *Following the army* needs no new action: the direction of the army's
centre is an input, and the 8 moves lead there. The mission's place is where the enemies are, so "move to the place" is a bad habit for a Medivac, which a
teacher must not show.

Medivacs alone count as a beaten army, which is right. But each costs as much as four Marines, so "value left" looks good in lost fights. Compare by wins there.

### Order

After forms and Lock On: **repair and healing together,** as they share all the code. Then the **boost,** one row. Then **pickup and drop,** which alone changes `battle.py`,
`army_env.py` and `policy.py`. I see no better order. Pickup should wait until the boost is measured, as dropping under fire may depend on it.

| Step | Files |
|---|---|
| 5a. Repair and healing | `abilities.py`, `view.py`, `battle.py` (auto-cast, resources) |
| 5b. Boost | `abilities.py`, `view.py` (its speed, as for Stimpack) |
| 5c. Pickup and drop | `abilities.py`, `view.py`, `battle.py`, `policy.py`, `army_env.py`; and the dashboard and videos, if they follow units |

After the Siege Tank's forms: a frozen policy as an opponent in tests. After the first mixed armies: older versions as opponents in training. Both are in [self-play.md](self-play.md).
