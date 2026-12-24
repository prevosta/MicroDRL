# How do we present a varying number of enemies?

Label: wayfinder:grilling
Type: grilling
Status: resolved
Blocked by: 01, 02

## Question

Today: the 3 nearest enemies, closest first, zeros when absent. Slots 2 and 3 are always empty in training.

How many slots, in what order, and does the model get a summary of the enemies that do not fit (count, centre, nearest distance)? Order matters twice: units swapping slots makes inputs jump, and ATTACK and GRENADE always target slot 1.

## Answer

**7 slots, nearest first, zeros when empty. No summary of the enemies that do not fit.**

- 7 is the most enemies a benchmark fight has, so every slot is used in training.
- Nearest first keeps slot 1 equal to what ATTACK and GRENADE target.
- A summary would never say anything new in training, so on the ladder the model would be reading an input it had never learned to use.

Decided by recommendation, at the user's request.
