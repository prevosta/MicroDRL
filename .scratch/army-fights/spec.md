# Win army fights

Status: ready-for-agent

The project's objective since 2026-12-25, set by the user. It replaces training one Reaper, which is kept on the branch
`reaper-master`. Start from [the lessons](../../docs/lessons.md).

## Goals, in this order

1. **A bot that wins complex fights as they happen in standard ladder games:** armies of several unit types, on real
   maps. Only the fighting: no base, no production.
2. **A bot that competes in micro arena matches** on aiarena: the map's own rounds, 10 per match, against real bots.

**Goal 1 decides** (the user, 2026-12-25): winning battles as they happen in a real ladder game, on a real map. The micro
arena is only a benchmark. When the two pull apart, in design, training or time spent, goal 1 wins, and nothing is
built or trained for the micro arena alone.

**Out of scope** (the user, 2026-12-25): everything of a standard game that is not the battle, such as building a base,
economy, production, scouting and choosing when to attack. We do not play full games, not even as a test. Battles are
staged to look like those of real games: uneven armies, reinforcements that arrive during the battle, buildings, and
real places. The commander only gives missions inside a battle.

## What is known

- A policy must control many units of several types at once, and see its allies.
- Micro arena rounds (`docs/facts.md`): we get units of our own race. As Terran: Marines in 20 of 30 rounds, Marauders
  in 12, Hellions in 8, Reapers in 4. When time runs out the defender gets the point, and the timer restarts at each
  kill, so a policy needs its side and the time left.
- Seven real micro arena opponents can be run locally.

## Decided by the user on 2026-12-25

We are a Terran bot and can face any race.

1. **Goal 1 is measured on test fights** on real maps, at many places, each played twice with the sides swapped.
   - Mirrored fights, the same Terran army on both sides: equal play gives about 50%.
   - Fights against Protoss and Zerg armies. There the sides are not equal, so the reference is what attack-moving
     reaches with the same armies.
   - Numbers: win rate, then army value left. Enemies: attack-moving first, then a script that focuses fire and steps
     back from melee units between shots. (Not when hurt: with 10 Marines on both sides that won 1 of 48 fights
     against attack-moving, as the enemy just follows.) Some maps and armies are kept out of training.
2. **Marines first,** then Marines with Marauders, then Medivacs or Tanks.
3. **One policy per unit, shared by all units** (`seats.py`). Each unit also sees totals for its army, and part of its
   reward comes from the group. Write the ADR when it is built.
4. **A unit sees** units by their properties (range, speed, damage, health, armour) instead of by type, its side, the
   time left, and walls read from the map. **It can** move in 8 directions, attack a chosen enemy, attack-move, keep,
   and use one ability; impossible actions are blocked. Write the ADR when it is built.
5. **Goal 1 is shown** by the table of test fights. Videos of the same fights, policy next to attack-moving, are picked
   by a rule (the median result and the clearest loss), never the best one.

## Raids (the user brings them back, 2026-12-25)

A **raid** is a battle against an enemy's economy: workers and buildings, usually defended. It is not won or lost but
scored by its **net value**: the economic damage done minus the cost of our units lost. This is the only economics in
the project, and it is only a score.

- Any unit or group can raid, not only a Reaper. Costs are counted in minerals and gas, the same as army value left.
- Raids come after the first fights work. Then change that one thing only, and choose their share by decisions, not by
  battles: in the Reaper work raids were 30% of battles but about 70% of decisions.
- From the start, the inputs must show what a unit costs and whether it is a worker, so that raids need no new inputs.
- **A worker counts 100, not its price of 50** (decided by the user on 2026-12-27): its price and about one minute of the
  mining that it no longer does. On both sides. It replaces a Reaper at 3 workers, from the Reaper work. Only the net
  value counts it so; army value left stays the price. See section 19 of `training-proposals.md`.

## Abilities (required by the user on 2026-12-25)

The policy must **use its own units' abilities** and **react to the enemy's**. Abilities differ in number per unit, in
what they do, and in how and when they are used, so the inputs and actions need one way to handle them all, not a
special case per ability. The design of inputs and actions (`.scratch/army-fights/inputs-and-actions.md`, by Inputs,
reviewed by the user before any training) must show how, and must be tried on at least: Stimpack (on itself, costs
health), a thrown or placed area ability of ours, and an enemy area ability to step out of (Baneling, Psionic Storm or
Corrosive Bile).

## Missions (approved by the user on 2026-12-25)

A layer above the units, the commander, looks at the whole battle and gives units a **mission**: what to do **and
where**, such as "attack there" or "defend there". Every unit has its own mission, so one unit can be sent somewhere
alone; units of a group usually get the same one. Each unit decides for itself how to achieve it with what is around
it: terrain, enemies, allies and buildings (as obstacles, cover or targets, on both sides).

- **From the first training on,** every unit has its mission among its inputs: the kind (attack, defend, retreat) and
  the place, as direction and distance from the unit, with the size of the area. Adding this later would mean
  retraining every model.
- **A script is the commander at first,** with few and obviously right missions. In the micro arena: attack the enemy as
  attacker, defend a place as defender. Training varies kinds and places, so that units learn to follow them, and the
  reward must include following the mission.
- **A learned commander comes later,** once the test fights show that units fight well and that group decisions lose
  fights.

To settle in the design: how much a unit may leave its place to fight or dodge, and how following is measured.

## Order of work

1. **Measure, without any training:**
   - speed and memory with 20, 40 and 80 units in one game (Curriculum);
   - the goal 1 test with its two scripted enemies (Curriculum);
   - the goal 2 test: every micro arena round against all three races, with attack-moving, then against the seven
     downloaded opponents in `runs/ladder/opponents/` (Inputs). It first confirms the round table of `docs/facts.md`.
   - Every test writes one line of JSON per fight or round, one file per session: model, commit, opponent, map, round,
     side, both armies, won, time ran out, seed. `KEYS` in `dashboard/collect.py` is the full list. The dashboard reads
     these (Dashboard).
2. **Then the first training,** on real maps, on the smallest fight that the goal 1 test shows is winnable but not won by
   attack-moving.
   Inputs and actions (Inputs), training loop (Curriculum), video tool for armies (Viewer).

## The first training (approved by the user on 2026-12-25)

10 Marines, on real maps, with the mission "attack where the enemy is". The enemy attack-moves. References are in
`docs/facts.md`.

1. **Against 20 Zerglings:** attack-moving wins 11%, our script 100%. This shows that the setup learns, not that it beats
   the script.
2. **Then against 4 Zealots and 1 Stalker:** 6% and 40%. Here a model can beat the script.
3. **25 Zerglings are only a test,** never trained on: 3% and 16%.

A model is judged by `army_test.py`, next to both scripts. Claims that one variant is better need 3 trainings of each.

## The red team

The opponents every bot of ours is tested against, as the user asked:

- **The game's own AI,** at several difficulties and as each race. On the micro arena map it plays the rounds (seen in
  local games at the easiest difficulty). On a real map without a base it is no use: it walks its army
  home and only fights when caught, at every difficulty (`docs/facts.md`). Not tried yet: with a base.
- **Our scripts:** attack-moving, and focusing fire while stepping back from melee units between shots.
- **The seven downloaded micro arena bots** in `runs/ladder/opponents/`, covering all three races.

No aiarena match is requested without the user's approval, each time.
