# What a unit sees and can do

Status: needs-triage (the user reviews this before any training)

One policy controls every unit of ours, one unit at a time ([the plan](spec.md), decision 3). At each decision, each unit
gets its own 286 inputs and picks 1 of 57 actions. Units and abilities are described by what they do, never by name.
So a new unit type or ability adds a row to a table, not an input, an action or a special case.

## How abilities are managed

**One table of abilities, for both sides.** The game tells how an ability is aimed, its cast range, and whether our unit
can use it now. It does not tell the rest, so each ability gets one row in a table that we write:

| Column | Stimpack (Marine) | Grenade (Reaper) | Psionic Storm | Corrosive Bile | Baneling |
|---|---|---|---|---|---|
| Used by | Marine | Reaper | High Templar | Ravager | Baneling |
| Shows in the game as | a buff on the unit | a unit on the ground | a ground effect | a ground effect | the unit itself |
| Radius, damage | none | from the table | from the table | from the table | from the table |
| Costs | 10 health | nothing | 75 energy | nothing | its life |
| Cooldown | none | 20 s | none | from the table | none |
| Time until it hits | at once | 1.75 s | at once | 2 s | on contact |
| Effect | faster, for a while | damage, knocks back | damage over 3.4 s | damage | damage |

"From the table" are values that I still have to look up and check in the game. A test fails when the game offers one of
our units an ability that has no row, so none can be forgotten.

- **Ours:** each unit has 3 ability slots, filled from the table. An action is "use slot k on that target". The game
  says which are ready, and the others are blocked.
- **The enemy's, before use:** each enemy slot says what area damage that enemy can do, how far, how wide, and whether
  it looks ready: enough energy, or enough time since we last saw it used.
- **The enemy's, once used:** 3 danger slots hold the nearest dangers on the ground, whatever they are.

### The three required cases

| Case | What the unit sees | What it does |
|---|---|---|
| **Stimpack** | Its slot: ready, costs health, speeds up, aimed at itself, already active or not. Its own health, and the enemies near it | "Slot 1 on myself". Blocked while already active: the game would allow it and take another 10 health |
| **Our grenade** (later EMP, or the tank's change of form) | Its slot: ready, range, radius, damage, aimed at a spot. Per enemy, how many others stand close to it | "Slot 1 at enemy 3" throws it at that enemy's position. The most crowded enemy is the best target |
| **Stepping out of a storm or bile** | A danger slot: direction, distance to its edge (negative when inside), damage, time until it hits | One of the 8 moves. The same slot serves storms, biles and grenades. A Baneling is an enemy slot with area damage and short range |

## Inputs: 286 per unit

| Block | Each | Inputs |
|---|---|---|
| **The unit itself** | 23 | Health as a share and in points, energy, weapon cooldown, time between shots, range, speed, armour, health lost in the last second; current order (attacking, moving, direction x and y); distance to walls in 8 directions; defending, time left |
| **Both armies** | 10 | For each side: number of units, total health, total damage per second, direction of its centre (x, y) |
| **Ability slots** | 3 x 15 | Ready, active now, share of the cooldown left, cost in health, cost in energy, range, radius, damage, heals, speeds up, changes form, duration, aimed at itself, at a unit, at a spot |
| **Enemy slots**, nearest first | 8 x 19 | Present, x, y, distance, health in points, damage of our hit on it, damage of its hit on us, its reach, time between its shots, speed, velocity (x, y), is our target, allies attacking it, others close to it; its area ability: damage, range, radius, looks ready |
| **Ally slots**, nearest first | 4 x 8 | Present, x, y, health as a share and in points, range, weapon cooldown, energy |
| **Danger slots**, nearest first | 3 x 8 | Present, x, y, distance to its edge, radius, damage, time until it hits, time until it is gone |

The damage of a hit is worked out for each pair of units, with armour and bonus damage. It is 0 when the unit cannot hit
the other at all, such as a Marauder and an air unit.

## Actions: 57, impossible ones blocked

| Action | Count | Blocked when |
|---|---|---|
| Keep the current order | 1 | never |
| Attack-move to the nearest enemy | 1 | the unit has no weapon |
| Move, in 8 directions | 8 | a wall is right there |
| Attack enemy slot 1 to 8 | 8 | the slot is empty, or it cannot be hit |
| Use ability slot 1 to 3 on: itself or its own spot, enemy slot 1 to 8, ally slot 1 to 4 | 3 x 13 | not ready, wrong kind of target, out of reach, or already active |

- Abilities that the game uses well by itself stay automatic: healing, repair, a Zealot's charge.
- Not possible yet: aiming at a free spot, as a Stalker's blink needs. No Terran unit we plan for first needs it. It
  would add 8 directions per ability slot.
- With one flat list of actions, each can be blocked exactly. Two separate choices (what, then at whom) would be shorter,
  but whether a target is possible depends on the ability.

## Slots now, any number of units later

8 enemy slots cover the enemies a unit can act on soon, and the totals stand for the rest. I would move to a network that
takes any number of units when one of these shows, each with 3 trainings:

- 12 enemy slots win clearly more test fights than 8;
- the gain over attack-moving shrinks as the armies grow, while the policy still wins the small fights;
- units often pass by a better target that is in none of their slots.

It costs speed and a network of our own, so it needs a reason.

## Checked in the game, and assumed

Checked on 2026-12-25 in StarCraft II 4.10 (scripts in [research](research/)):

- For our units, the game lists the abilities that are ready. One on cooldown or without its upgrade is missing. For
  enemies the list is always empty.
- **Stimpack:** the buff shows on our units and on the enemy's, but not how long it lasts. It can be used again while
  active, 10 health each time, and is refused at 5 health.
- **An enemy's energy and buffs are visible.** Its weapon cooldown and orders are not.
- **Storms and biles** show their position and side. The radius is always given as 0 and no time is given: we need the
  table and must remember when we first saw them.
- **Stepping out pays.** A Marauder that stayed in a storm lost 84 health. One that left after 1 frame lost 30, after 16
  frames (1 second) 52. A bile lands 30 to 32 frames after it appears, and leaving even after 24 frames avoided it.
- **A thrown EMP or Fungal Growth is not shown in flight,** so nobody can react to it, only spread out beforehand.
- **A Baneling has no weapon in the game's data,** so its damage must come from the table.
- **In the micro arena** we get Stimpack in 4 of the 30 rounds (9-10 against Protoss and Terran, not against Zerg), the
  grenade in 4, and repair in 2. Tanks, Medivacs and Ghosts only matter for goal 1.

Assumed, not tested:

- That blocking impossible actions helps. About 39% of the Reaper model's choices in fights were impossible.
- That 8, 4 and 3 slots are enough, and that the policy learns to use descriptions as well as it would use names.
- That "looks ready" is a good guess for enemies without energy, such as Ravagers.
- That the bot keeps up with 40 units on aiarena's time limit. To be measured with the real code.

## To build it

- Our training library (Stable-Baselines3) cannot block actions by itself. Its add-on `sb3-contrib` can, but is not
  installed. The bot can block them without it. Curriculum and I choose between the add-on and a small addition to
  `seats.py`.
- Order: the Marine first, with the ability slots present from the start but Stimpack as the only row in use. Then the
  model does not have to start over when abilities are added.
- Each block can be hidden in a training, to measure what it is worth, as before.

## For the user to decide

1. Is one table of abilities, written by us, the right way to manage them all? The alternative is that the model learns
   each ability by its name, which needs new training for every new one.
2. May healing, repair and similar abilities stay automatic?
3. Is it fine to start without aiming at free spots?
