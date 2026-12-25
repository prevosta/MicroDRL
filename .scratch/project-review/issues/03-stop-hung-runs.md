# Stop hung games in the training code, and keep the run script in git

Status: resolved

## Problem

A game that freezes gives no error, so training waits forever. Today only `runs/terrain-comparison/run.sh` guards against it, by killing the container when the log stands still. `runs/` is ignored by git, so the script that produced the comparison is not versioned.

## What

- `ParallelEnvs` in `train.py` waits for each step with a time limit, and ends with an error that names the game. Choose the limit from the slowest legitimate step, such as waiting for creep to go away.
- Move the run script into the repo, with the memory rule (3 GB left free) and the four tests it runs.

## Done when

A test freezes one game on purpose and the run ends with an error within the limit.

## Answer

Done on branch `review-fixes`, not yet in `main`. A game that gives no answer for 120 seconds ends the run with an error that names it; the slowest normal answer measured was 11 seconds. Inputs tested it with a real game that it froze. The run script is `experiment.sh`, tested with a stand-in for Docker, not yet with a real training.
