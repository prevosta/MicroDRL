# Let the model see terrain

Status: needs-triage

## Why

On a real map the model must know where cliffs, ramps and walls are. Today it only knows the four wall distances of the flat ladder arena (`LEFT`, `BOTTOM`, `RIGHT`, `TOP` in `micro.py`). Runs with and without those walls show how much this matters: see [facts](../../model-inputs/facts.md).

## What

Replace the four wall distances with inputs that work on any map. Suggestion: the distance to the nearest unwalkable ground in each of the 8 move directions, read from the game's pathing grid. On the current arena they carry about the same information.

## Notes

- Reapers jump cliffs, so "unwalkable" differs between our unit and most enemies. Measure what the pathing grid and pathing queries say for a Reaper.
- Height matters: ground units cannot see up a cliff, unless the map is revealed as in training.
- Changes the inputs, so every model has to be trained again.
- `.scratch/model-inputs/map.md` puts a terrain grid out of scope because the arena is flat. This ticket reopens that for complex maps.

## Done when

A model trained with the new inputs on the benchmark fights wins as often as one with the wall distances, within the spread between seeds.
