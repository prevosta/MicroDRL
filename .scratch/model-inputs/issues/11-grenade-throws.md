# Where can the model throw a grenade?

Label: wayfinder:grilling
Type: grilling
Status: resolved

## Question

The grenade always goes to where the nearest enemy is now, but explodes 34 game frames after the order. Where else should it be able to go?

## Answer

Three throws: **at** the nearest enemy, **ahead** of it (where it will be at the explosion, at its current velocity), and **at our own feet**. A throw at or ahead of an enemy does nothing when the spot is beyond the range of 5.

Hits on one enemy chasing a retreating Reaper:

| Throw | Zealot | Zergling |
|---|---|---|
| at the enemy | 0 of 31 | about 1 in 8 of 34 |
| ahead | 31 of 31 | 34 of 34 |
| at our feet | 31 of 31 | 34 of 34 |
