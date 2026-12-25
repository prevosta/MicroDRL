# Back up the repository and the results

Status: needs-info

## Problem

The repository has no remote. `runs/` holds 639 MB of models, replays, videos and test results outside git. A disk failure loses all of it.

## Needs from the user

Where to: a private remote for the code, and a folder or drive for `runs/`. Nothing is pushed anywhere without that answer.

## Then

- Push all branches to the remote. The version is the number of commits, so never squash.
- Copy `runs/` on a schedule, skipping `worktrees/` and the `code/` copies.
