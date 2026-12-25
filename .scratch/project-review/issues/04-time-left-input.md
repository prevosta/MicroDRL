# Tell the policy how much time a fight has left

Status: ready-for-agent
Blocked by: varied-fights 01 (the 3 + 3 comparison must finish first, as this changes the inputs)

## Why

Tested with the longer limit, the three models of 2026-12-25 win 78-81% of the 46 levels, but only 57-63% within the ladder's 960 frames. In a fight the policy cannot see the clock, and running out of time is treated as if the fight went on. Raids already have `raid_time`.

## What

- One input: the share of the fight's time still to go, in its own input group so it can be hidden.
- Decide and record how time running out is counted: as a loss that ends the fight, or as today.
- Compare 3 trainings with it to 3 without, on wins within 960 frames.

## Done when

The comparison is recorded, with error bars, and the input stays or goes.
