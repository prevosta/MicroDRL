# Win army fights

Status: needs-triage

The project's objective since 2026-12-25, set by the user. It replaces training one Reaper, which is kept on the branch
`reaper-master`. Start from [the lessons](../../docs/lessons.md).

## Goals, in this order

1. **A bot that wins complex fights as they happen in standard ladder games:** armies of several unit types, on real
   maps. Only the fighting: no base, no production.
2. **A bot that competes in micro arena matches** on aiarena: the map's own rounds, 10 per match, against real bots.

## What is known

- A policy must control many units of several types at once, and see its allies.
- Micro arena rounds (`docs/facts.md`): we get units of our own race. As Terran: Marines in 20 of 30 rounds, Marauders
  in 12, Hellions in 8, Reapers in 4. When time runs out the defender gets the point, and the timer restarts at each
  kill, so a policy needs its side and the time left.
- Seven real micro arena opponents can be run locally.

## To decide before any training

1. **What "wins complex fights" is measured on.** Which armies, on which maps, against what enemy: the game's own AI,
   scripted play, or other bots. This is the number goal 1 improves, with attack-moving as the reference.
2. **Which units first.** Marines decide the most micro arena rounds and are the core of Terran armies.
3. **One policy per unit, shared by all** (as `seats.py` allows), or one policy that commands the whole army.
4. **What a unit sees and can do** when the unit types differ: abilities, ranges, allies, terrain.
5. **How goal 1 is shown.** There is no ladder for fights alone: a set of test fights, videos, or fights cut out of
   full games.

## First steps

1. The test for each goal, with attack-moving and a simple script as references. For goal 2: every round of the
   micro arena map, against the downloaded opponents.
2. Answers to the decisions above, each recorded where it belongs: terms in `GLOSSARY.md`, hard-to-reverse choices in
   `docs/adr/`.
3. Only then the first training, on the smallest fight that the tests show is winnable but not won by attack-moving.
