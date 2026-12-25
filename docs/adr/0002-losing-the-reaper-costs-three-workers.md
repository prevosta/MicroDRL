# Losing the Reaper costs three workers

A raid is judged by economic damage, so workers killed and a lost Reaper need one common unit. The user decided on 2026-12-25 that losing the Reaper costs as much as 3 workers: the net value of a raid is the workers killed, minus 3 if the Reaper dies. It had to cost more than one worker, or trading the Reaper for a single kill would be worth it. The number 3 was a proposal that the user accepted. No calculation behind it was written down in [the ticket](../../.scratch/varied-fights/issues/05-mineral-line-raids.md).

## Consequences

- The reward in training, the goals of the raid levels and the net value in the tests all depend on this number. Changing it means training the raid models again, and older net values no longer compare.
- Staying away is worth 0, so a raid that kills fewer than 3 workers and loses the Reaper is worse than doing nothing.
- Tests report workers killed, survival and health left separately, so results can be judged with another cost.
