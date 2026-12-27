# What a unit sees and can do

Status: ready-for-agent (approved by the user on 2026-12-25). Built in `view.py`, `terrain.py`, `abilities.py` and
`missions.py`

One policy controls every unit of ours, one unit at a time ([the plan](spec.md), decision 3). At each decision, each unit
gets its own 437 inputs and picks 1 of 61 actions. The design is for battles on real maps. The micro arena uses the
same inputs: flat ground and no buildings are just the simplest case.

Units, buildings and abilities are described by what they do, never by name. So a new unit type, building or ability
adds a row to a table, not an input, an action or a special case.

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

## Inputs: 437 per unit

| Block | Each | Inputs |
|---|---|---|
| **The unit itself** | 16 | Cost, is a worker, health as a share and in points, energy, weapon cooldown, time between shots, range, speed, armour, health lost in the last second, flying; current order (attacking, moving, direction x and y) |
| **Terrain** | 19 | In 8 directions: distance to the nearest wall, and how much higher or lower the ground is 5 away. Chokes: width of the passage here, width at the narrowest point ahead on the way to the mission's place, distance to that point |
| **Mission** | 11 | Attack, defend, retreat, raid (one of them is 1); direction of the walking path to the place (x, y); walking distance to the edge of its area, 0 inside; straight line to its centre (x, y); radius of the area; time left |
| **Armies** | 3 x 6 | For the units that share this unit's mission, for all of ours and for the enemy, without harmless buildings: number of units, total cost, total health, total damage per second, direction of the centre (x, y) |
| **Ability slots** | 3 x 15 | Ready, active now, share of the cooldown left, cost in health, cost in energy, range, radius, damage, heals, speeds up, changes form, duration, aimed at itself, at a unit, at a spot |
| **Enemy slots**, nearest first | 8 x 23 | Present, cost, is a worker, x, y, distance, health in points, damage of our hit on it, damage of its hit on us, its reach, time between its shots, speed, velocity (x, y), is our target, allies attacking it, others close to it, how much higher or lower it stands, time since we last saw it; its area ability: damage, range, radius, looks ready |
| **Ally slots**, nearest first | 4 x 12 | Present, cost, is a worker, shares this unit's mission, x, y, health as a share and in points, range, weapon cooldown, energy, how much higher or lower it stands |
| **Building slots**, nearest first | 2 x 7 | Enemy buildings that cannot shoot: present, cost, x, y, distance to its edge, health in points, damage of our hit on it |
| **Danger slots**, nearest first | 3 x 8 | Present, x, y, distance to its edge, radius, damage, time until it hits, time until it is gone |

| **Added later: the unit** | 6 | How near is too near for its weapon, how far around its target it hurts others, if that includes friends, is hidden (cloaked or burrowed), is changing its form, how full its hold is |
| **Added later: enemy slots** | 8 x 4 | Shields in points, energy, how far around its target it hurts others, how far it detects hidden units |
| **Added later: ally slots** | 4 x 2 | Health lost in the last second, is inside a Medivac (always 0: units inside take no slot) |
| **Added later: ability slots** | 3 x 1 | Damage that only shields take |
| **Added last: Lock On** | 1 + 8 | If an enemy Cyclone has locked on to the unit; for each enemy, from how far it can lock on (0 if it cannot) |

**The rows "added later" stay at the end,** after all 379 inputs from before 2026-12-27, and new ones go after them. So the place of an input never changes. A
model from before gets only the inputs that it knows, and plays exactly as before. When it goes on learning, it gets the new ones with weight 0.

Cost is minerals plus gas. It tells which target is worth more, in every fight.  
Workers take at most 4 of the 8 enemy slots, so that a mineral line does not push out its defenders.  
Distances to units and buildings are measured to their edge, as a Planetary Fortress is 5.5 wide.  
The damage of a hit is worked out for each pair of units, with armour and bonus damage. It is 0 when the unit cannot hit
the other at all, such as a Marauder and an air unit.

Not in this list: a network with `mark_weakest` also works out, from these inputs, a mark on the weakest enemy that the unit may attack and has in range (`policy.weakest_in_range`, from `army/marksman` on).

## Actions: 61, impossible ones blocked

| Action | Count | Blocked when |
|---|---|---|
| Keep the current order | 1 | never |
| Attack-move to the nearest enemy | 1 | the unit has no weapon |
| Attack-move along the path to the mission's place | 1 | the unit has no weapon |
| Move along the path to the mission's place | 1 | already in the middle of it |
| Move, in 8 directions | 8 | a wall is right there |
| Attack enemy slot 1 to 8 | 8 | the slot is empty, or it cannot be hit |
| Attack building slot 1 or 2 | 2 | the slot is empty |
| Use ability slot 1 to 3 on: itself or its own spot, enemy slot 1 to 8, ally slot 1 to 4 | 3 x 13 | not ready, wrong kind of target, out of reach, or already active |

- Repair, healing, pickup and drop, and the Medivac's boost are to be learned by the policy (2026-12-27, see the end). Built, but not yet used by a model: the
  plan is in [terran-units.md](terran-units.md). A Zealot's charge stays automatic.
- Not possible yet: aiming at a free spot, as a Stalker's blink needs. No Terran unit we plan for first needs it. It
  would add 8 directions per ability slot.
- With one flat list of actions, each can be blocked exactly. Two separate choices (what, then at whom) would be shorter,
  but whether a target is possible depends on the ability.

## Real ground

- **High ground:** an enemy above us disappears from what the game shows, while it still sees and shoots us. So an enemy
  that we lost sight of keeps its slot for a few seconds, at the last place we saw it, with the time since then. The
  height inputs show where the high ground is.
- **Ramps** need nothing of their own: a direction that is open and rises is a ramp, one that is blocked and rises is a
  cliff.
- **Chokes:** an army that walks through a narrow passage one by one loses. The width ahead and the totals of both armies
  let a unit wait, or fight in front of it.
- **Side and time left are part of the mission,** not inputs of their own. Defending is a kind of mission, and the time
  left is the time to complete it. On a real map without a limit it stays at 1.

## Buildings, on both sides

- **As obstacles:** they are walls. The game's walking map includes every building, and we read it at every decision, so
  the wall distances and the path to a mission's place follow buildings that appear or die.
- **As dangers:** a building that shoots takes an enemy slot like any unit: health, damage, reach, speed 0. It counts as
  harmless while it is unfinished, or without power.
- **As targets:** harmless buildings get 2 slots of their own. In the enemy slots, a row of Supply Depots would push out
  the Marines behind them.
- **Ours:** those that shoot take an ally slot. The others only are walls. Entering a Bunker for cover can later become
  a row in the table of abilities, aimed at a unit.
- **An enemy Bunker** needs a row in our table. The game says neither that it can shoot nor how many are inside, so we
  assume it is full of Marines.

## Missions

The [commander](spec.md) gives each unit a mission: attack, defend, retreat or raid, and a place, which is a point with a
radius. One unit can be sent somewhere alone; usually several share a mission. The reward below is agreed with
Curriculum. Its numbers are guesses to start from.

**The direction follows the walking path.** Once per place, we work out the walking distance from everywhere on the map
to it. Each unit then reads which way that distance shrinks, so it is led around cliffs and buildings. This took 5 ms on
a made-up map of 200 x 200. Flying units get the straight direction. The straight line to the centre is there too, so
that a unit knows where the place is, not only how to walk there.

**A unit may leave its place as far as it needs,** to fight or to dodge. Nothing is taken off for it. What counts is the
result of the mission, so leaving only costs when the place is lost by it. We do record how far units stray, to see it.

**How following is measured, and rewarded:**

| Mission | Result, once, at the end, for all units that share it |
|---|---|
| Attack | share of the enemy's value that is dead, buildings included, of all that were in the area at any time |
| Defend | 1 when one of ours lives and no enemy is in the area, otherwise 0. The enemy must really come, or doing nothing wins |
| Raid (later) | economic damage done, minus the cost of our units lost. Set by the raids section of the [plan](spec.md) |
| Retreat | share of our army value that reached the area alive. Damage dealt pays half as much, or units stay and shoot |

- The fight itself stays the largest part of the reward. A mission's result counts for about 0.3 of a won fight.
- Getting closer to the place than ever before in this mission earns a little. So nothing is earned twice by walking to
  and fro.
- Nothing is ever paid for standing in the place, and dying costs the same everywhere. So standing still and dying is
  the worst choice, also when defending.
- The test that units listen: the same fight, once with place A and once with place B. The army must end up where it was
  told.
- To compare fairly, attack-moving then means attack-moving to the mission's place.

**The first commander is a script:**

| Where | Rule |
|---|---|
| Micro arena, we attack | Attack the centre of the enemy army, with a radius that covers it. The place moves along with them |
| Micro arena, we defend | Defend the place where our army started, radius 8. The enemy has to come, as we get the point when time runs out |
| Test fights, to be won by killing everyone | Attack the centre of the enemy army, or where it was last seen |
| Test fights for missions | Fixed per fight: attack, defend or retreat, at a given place |

**A raid is a fourth kind of mission:** "raid there", with the enemy's mineral line as the place. That alone tells a unit
that workers and buildings are the goal and that getting out alive counts. The inputs are there from the start, but no raid
is trained at first, so that input stays 0.

The micro arena never needs a retreat. Units with different missions in one fight come after one shared mission works.

**A learned commander needs no other inputs:** it would only choose the kind and the place for each unit, which the
unit already sees.

**Training adds missions one at a time.** At first every unit has "attack where the enemy is", so the inputs are filled
but nothing else varies. Once that beats attack-moving, other places come in, then defending, then retreating, then
missions that change halfway through a fight.

## Slots now, any number of units later

8 enemy slots cover the enemies a unit can act on soon, and the totals stand for the rest. I would move to a network that
takes any number of units when one of these shows, each with 3 trainings:

- 12 enemy slots win clearly more test fights than 8;
- the gain over attack-moving shrinks as the armies grow, while the policy still wins the small fights;
- units often pass by a better target that is in none of their slots.

It costs speed and a network of our own, so it needs a reason.

## Fog: the change after the first training

Status: proposal, by Inputs. The hiding is built (`sight.py`) but off, and only for playing a saved model:
`python army_test.py --policy MODEL.zip --fog`. Training does not use it. The user decides that after seeing what it costs.

The first training shows the whole map, so units always know where every enemy is. In a real game they do not.

**Recommendation: keep the map shown in the game, and hide from the policy the enemies that our units could not see.** The
number of inputs and actions stays the same, so a trained model can go on learning. The scripts, the reward and the
references in `docs/facts.md` stay as they are.

### Why not the game's own fog

One program plays both sides, and gets only what our side sees. Measured with [fog_probe.py](research/fog_probe.py):

| With the game's fog, an enemy out of sight | What breaks |
|---|---|
| is missing from the data | the enemy script does not know its own units. `stage` waits for both armies to appear, and fails |
| refuses orders (code 2) | the enemy script cannot move it. The armies start 20 to 27 apart, and Marines see 9 far: nobody would come |
| dies without being reported | the reward misses it, and a fight can go on after its last enemy died |

- **Switching the fog on and off within a decision does not work:** each switch takes 3 frames to show, and a decision is 4.
- **A second program for the enemy** would solve all this and give real fog, but takes about 1.2 GB more for each game. That is
  half as many games at once.

### The rule for what we see

An enemy is visible when one of our units is near enough, and not too far below it:

- distance up to the unit's sight range (in the game's data, 9 for a Marine) plus 0.6;
- the ground there at most 1.4 higher than under our unit. For flying units the height does not matter.

Compared with the game's own fog for one Marine at about 144 spots on Pylon and Ley Lines ([sight_probe.py](research/sight_probe.py)):

| Ground | Seen in the game |
|---|---|
| Level, up to 0.5 beyond the sight range | 96% to 100% |
| Level, 0.75 or more beyond it | 0% to 1% |
| Up to 1 higher | 100% |
| 1 to 1.75 higher, such as a ramp | 62% to 84% |
| 1.75 or more higher, such as a cliff | 0% |

A Medivac, tried at about 72 spots, saw all ground in range, whatever its height.

### What to build

| Where | Change |
|---|---|
| `battle.py` | After each observation, work out the tags of the hidden enemies with the rule. The scripts and `theirs` keep everything |
| `view.py` | `observe` gets these tags and treats the enemies as out of sight. Their deaths are not told either. The memory of 5 seconds and the blocked attack on an unseen enemy exist already. The bot passes no tags, as its game has real fog |
| `missions.py` | **The commander must not know more than the units.** Today the mission's place is the true middle of the enemy army, which gives it away. With fog: the middle of the enemies that are visible, otherwise the last place it had, and at the start the place where the enemy army begins, told once |
| `army_env.py` | The reward keeps using the full data: it only judges, the policy never sees it. "Closer than ever before" follows the new mission's place |
| `army_test.py` | An option for it, and a field in every record, as results with and without fog must not be mixed |
| Buildings | The same rule. Buildings seen once stay known, as in the game |

### How to judge it

1. **First without training:** play the first model in the same test fights with and without hiding. That shows what fog costs a
   model that never met it, at the price of two tests.
2. **Then train with it,** changing nothing else, and compare in the test fights with fog. A claim needs 3 trainings of each.

A first look with the kiting rule in place of a model ([fog_cost.py](research/fog_cost.py)), 10 Marines, 48 fights each on
Pylon and Ley Lines:

| Enemy | Everything shown | Out of sight hidden | Decisions without any known enemy |
|---|---|---|---|
| 20 Zerglings | 100% | 100% | 12% |
| 4 Zealots, 1 Stalker | 56% | 35% | 14% |

48 fights are few: the loss in the second row is likely but not certain. A model can lose more or less than this rule.
Working out what is hidden takes 0.2 ms per decision.

### What stays different from a real game

- The game itself still shows our units everything. On attack-move they may shoot an enemy on a cliff that they could not
  see. In the one case tried it made no difference: with real fog our Marauder could shoot back at the Marine above it too.
- The scripts know more than the policy: attack-moving walks straight to an enemy that it cannot see. So the references are
  slightly too strong, never too weak.
- The enemy always knows where we are. An enemy that has to search comes later.
- Cloaked units and detection are not covered. The walking map shows enemy buildings that nobody has seen yet.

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
  frames (1 second) 52. A bile lands 50 frames after its sign appears, and the sign is gone after 32. (An earlier version
  of this page took the end of the sign for the hit.)
- **A thrown EMP or Fungal Growth is not shown in flight,** so nobody can react to it, only spread out beforehand.
- **A Baneling has no weapon in the game's data,** so its damage must come from the table.
- **In the micro arena** we get Stimpack in 4 of the 30 rounds (9-10 against Protoss and Terran, not against Zerg), the
  grenade in 4, and repair in 2. Tanks, Medivacs and Ghosts only matter for goal 1.
- **The walking map follows buildings** of both sides within a frame of appearing or dying, when read after an
  observation. A lowered Supply Depot leaves the ground open.
- **Photon Cannon, Spine Crawler, Planetary Fortress and Missile Turret** have their damage and range in the game's data,
  like units. A Bunker has no weapon there.
- **High ground:** a Marine of ours on a cliff shot an enemy Marauder 5 below it, which never shot back. The other way
  round, the enemy on the cliff was visible for the first 4 to 5 seconds, then missing from the data.

Assumed, not tested:

- That following a mission can be rewarded without making units fight worse. The first trainings must compare the same
  test fights with and without the mission's part of the reward.
- That the walking path is good enough around other units, which the walking map does not show, and around enemy
  buildings that we have not seen yet. The checks above were made with the whole map visible.
- That an enemy Bunker hides how many are inside: I did not get a Marine into one.
- That the first seconds of sight up the cliff came from how the test placed its units. Shooting may also reveal a unit.
- That blocking impossible actions helps. About 39% of the Reaper model's choices in fights were impossible.
- That 8, 4 and 3 slots are enough, and that the policy learns to use descriptions as well as it would use names.
- That "looks ready" is a good guess for enemies without energy, such as Ravagers.
- That the bot keeps up with 40 units on aiarena's time limit. To be measured with the real code.

## To build it

- Our training library (Stable-Baselines3) cannot block actions by itself. Its add-on `sb3-contrib` can, but is not
  installed. The bot can block them without it. Curriculum and I choose between the add-on and a small addition to
  `seats.py`.
- Unit types: the Marine first, with the ability slots present from the start but Stimpack as the only row in use. Then the
  model does not have to start over when abilities are added.
- Each block can be hidden in a training, to measure what it is worth, as before.

## Decided by the user on 2026-12-25

1. One table of abilities, written by us, manages them all.
2. ~~Healing, repair and similar abilities stay automatic.~~ Replaced on 2026-12-27, see below.
3. We start without aiming at free spots.
4. Leaving the mission's place costs nothing by itself: only the mission's result counts.

## Decided by the user on 2026-12-27

As passed on by the Orchestrator. It replaces decision 2 above: **the policy itself learns** SCV repair, Medivac healing, picking up and dropping
units ("drop kiting": a hurt unit is picked up and dropped back) and the Medivac's boost. How is in
[terran-units.md](terran-units.md), "Repair, healing and Medivacs".

**Enemies show shields and health apart** (the user, passed on by the Orchestrator). "Health in points" stays the sum of both, as the rules, the mark on the weakest
enemy and all models use it. The shields have an input of their own, and health alone is the difference. The other inputs "added later" came in the same
step, so that the number of inputs changes once: Siege Tanks, hidden units, Ghosts and Medivacs need them ([terran-units.md](terran-units.md)).

- *The totals of the armies* are not split. A unit decides about the enemies in its slots.
- *"Damage of our hit" is not quite right against shields.* It takes off the armour, which the game does only for health, and knows no shield upgrades. For a Marine
  shooting at the shields of a Zealot it says 5 instead of 6. This is left as it is, as correcting it would change how old models play.
