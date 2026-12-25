# Decide what the project aims at: the ladder, or showing what one Reaper can learn

Status: ready-for-agent

## Decided

The user chose the ladder (2026-12-25). The "If the ladder" list below is the plan; the showcase part is kept only as the road not taken.

Known since: the micro ladder competitions on aiarena are closed, so the ladder means requested matches on `Tier1MicroAIArena_v6` (30 requests per 30 days), see `facts.md`. The local test must therefore run on v6, whose round script lives inside the map.

The user cancelled the five remaining comparison trainings of the cliff inputs (2026-12-25): the ladder arena is flat. The one running (`runs/terrain-comparison/all-inputs-0`) and the short check without raids finish. Several Reapers sharing one policy comes next.

## Why it has to be decided

`facts.md`: on the micro ladder a Reaper never fights alone. It plays 6 Reapers and 3 Hellions against the same, or 8 to 10 Reapers against 20 to 27 Zerglings with speed. Training has one Reaper, no inputs for allies, and wins 0% against 4 to 6 fast Zerglings. Raids and real maps lead away from the ladder; allies and fast Zerglings lead towards it.

## If the ladder

- Ticket 01 first.
- A test on the ladder map with its round script left on, so the real rounds are played: the number to improve.
- Then inputs for allies and several Reapers sharing one policy (`map.md` of model-inputs already names this).

## If the showcase

- Say so in the README, and keep the bot working as a side product only.
- Raids on real bases (varied-fights 02 and stage 2 of 05) come next.
