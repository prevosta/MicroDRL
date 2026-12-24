# What do published StarCraft II micro agents observe?

Label: wayfinder:research
Type: research
Status: resolved

## Question

Which numbers do SMAC, SMACv2 and comparable micro environments give each unit about itself, its enemies and the terrain? How do they scale them, describe unit types, and handle a varying number of enemies? Which inputs did their authors show to matter, by ablation or otherwise?

Use primary sources: papers and the environments' source code. Write the findings to `../research/published-observations.md`.

## Answer

SMAC and SMACv2 give each enemy a fixed slot: attackable, distance, relative x and y, health, shield and a one-hot type, scaled by sight range or the unit's own maximum. Absent enemies are zeros and slots are not sorted. Own cooldown is missing from SMAC's observation, but most other sources include it.

- **Shown to matter:** enemy health is the most important single input in SMACv2, and memory was crucial for kiting in SMAC, where the unit cannot see its own cooldown. Pooling all enemies into one summary did worse than slots.
- **No evidence found:** sorted slots, type label versus stats, facing, current order, velocity, time since last hit, and seeing live grenades. Our own ablations must settle these.

Details and sources: [published observations](../research/published-observations.md).
