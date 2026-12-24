# How do we present a varying number of enemies?

Label: wayfinder:grilling
Type: grilling
Status: open
Blocked by: 01, 02

## Question

Today: the 3 nearest enemies, closest first, zeros when absent. Slots 2 and 3 are always empty in training.

How many slots, in what order, and does the model get a summary of the enemies that do not fit (count, centre, nearest distance)? Order matters twice: units swapping slots makes inputs jump, and ATTACK and GRENADE always target slot 1.
