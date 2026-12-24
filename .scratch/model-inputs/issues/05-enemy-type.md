# How do we describe what kind of enemy it is?

Label: wayfinder:grilling
Type: grilling
Status: resolved
Blocked by: 01, 02

## Question

Today the model cannot tell a Zealot from a Zergling. Do we give it a type label (one-hot), or stats such as range, speed, damage, attack period, armor and radius? Stats can carry over to enemies never seen in training; labels cannot.

If stats: which ones, and how are upgrades such as Zergling speed reflected?

## Answer

**Stats, no label**, read from the game's own unit data: reach (weapon range plus both radii), speed, damage of a full attack on our unit, time between attacks, and armor. Stats can describe a type never seen in training.

Upgrades are not reflected in the stats. A speed upgrade does show in the measured velocity.

Decided by recommendation, at the user's request.
