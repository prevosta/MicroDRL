# Spend less training on levels nobody wins

Status: needs-triage

## Problem

All three models of 2026-12-25 win 0% of: 2 and 3 Marines, the Zealot with Charge, 3 Zerglings with speed, 4 to 6 fast Zerglings. A track that is stuck keeps its full share of the fights, half of it on the level it cannot win.

## First measure

From the logs of the terrain comparison: the share of training fights spent on levels that ended below 5% wins.

## Options

- Shrink the share of a level whose wins have not moved for a while, and restore it when they do.
- Add levels in between: the same enemies with less health, or starting farther away.
- Drop levels that a script with perfect kiting cannot win either, and say so in `facts.md`.

## Done when

The measured share is recorded and one option is chosen with the user.
