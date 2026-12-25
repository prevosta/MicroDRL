# Fights last as long as on the ladder

Fights in training and tests end after 960 game frames, the round timer of the ladder's micro map. The user decided this on 2026-12-25, after a longer limit had been tried. Raids are not played on the ladder and have their own limit of 60 seconds.

## Considered options

- **Up to 4 times longer, while there is fighting.** We did this for one training and dropped it. Tested with the longer limit, that model won 11 and 12 Zerglings, 3 Zealots, and 1 Zealot with 6 Zerglings nearly always, but never within 960 frames. Over all levels it won no more within 960 frames than the model trained with the ladder's limit (59.8% against 63.2%, one training each, see [RESULTS.md](../../RESULTS.md)).

## Consequences

- Some levels can be won, but not in time. A low win rate there does not mean that the model dies.
- Win rates measured with the longer limit do not compare with others.
