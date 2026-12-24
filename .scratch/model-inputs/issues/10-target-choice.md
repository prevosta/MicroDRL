# Which enemies can the model choose to attack?

Label: wayfinder:grilling
Type: grilling
Status: resolved

## Question

ATTACK always targets the nearest enemy, so the model cannot finish off a wounded one or reach a Marine behind a Zergling. How does it choose?

## Answer

**One attack action per enemy slot**, 1 to 7, replacing the single one. The first is still the nearest enemy. An empty slot does nothing, like other impossible actions.

Each slot also gets an input, **targeted**: our current order is to attack this enemy. Otherwise KEEP would continue an attack whose target the model cannot see.
