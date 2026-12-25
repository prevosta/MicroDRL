# Lock the observation and action spec

Label: wayfinder:grilling
Type: grilling
Status: resolved
Blocked by: 08, 12, 13

## Question

Given the measurements, which inputs and actions stay? Produce `../spec.md`: every input in order, with its source, scaling, value when absent, and reason. Old models stop loading once the observation size changes, so state that too.

## Answer

**No separate spec: `micro.py` is the spec.** `OWN_INPUTS`, `ENEMY_INPUTS` and `ACTION_GROUPS` name every input and action group in order, and the code next to them holds the scaling. The reasons are in the tickets listed in [the map](../map.md). Every input group stays, as decided in [the input ablation](08-input-ablation.md), and the user dropped target choice from training.

The recheck of ticket 13 was not done, so what the grenade, velocity and reload inputs are each worth is not known.
