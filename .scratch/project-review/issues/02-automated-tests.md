# Add automated tests

Status: ready-for-agent

## Problem

There are none. Three sessions edit `micro.py`, `env.py` and `train.py`, and bugs so far showed up as long runs failing: a hang of 40 minutes on 2026-12-25, the minerals bug in the terrain inputs.

## What

**Without the game, seconds to run:**
- `micro.Terrain` on a made-up map with a wall, a cliff and a ramp: `look`, `landings`, `detours`. Ticket varied-fights 01 did this by hand; keep it.
- `micro.in_slots` and `micro.command`: defenders first, two slots for workers, illegal actions give None.
- `micro.visible_inputs` and `available_actions` against the input and action counts.
- `curriculum.Curriculum`: mastering, tracks that open, weights that sum to 1, with and without raids.
- `raids`: arrivals, `Workers.react`, `RaidScript` on hand-made observations.
- Bot and training give the same order for the same observation (see ticket 01).

**With the game, about a minute:** a few hundred decisions of fights, raids and upgrades together in one env, then save a replay and find its fights with `clip.find_fights`.

Use pytest. One command runs the fast tests, another the game test in Docker; name both in the README.

## Done when

Both commands pass on `main`, and sessions run the fast one before every commit.
