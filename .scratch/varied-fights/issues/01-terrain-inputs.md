# Let the model see terrain

Status: ready-for-agent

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

## Comments

### Design, 2026-12-25

On branch `terrain`, started from `actions`. Written and tested without the game. Not checked in the game yet, and no model is trained with it.

**Inputs.** 120 become 155, and 19 actions become 20.

| Input | Per | What it says |
|---|---|---|
| `wall_*`, 8 directions | us | Distance to ground that a Reaper cannot cross. Four of them replace the old wall distances, with the same values on the arena |
| `cliff_*`, 8 directions | us | Distance to ground that walking units cannot cross. A wall farther away than the cliff means we can jump there |
| `above` | enemy | How much higher the ground below it is than below us |
| `detour` | enemy | How much farther it has to walk to us than on open ground. 0 on the arena and for units that cross cliffs |
| `raid`, `raid_time` | us | For raids, see ticket 05. 0 in a fight |
| `worker` | enemy | The same |

- Distances and paths come from the pathing grid and height map that the game sends at the start, so there are no extra requests during a fight.
- Unwalkable ground counts as a cliff when it is at most 5 wide and the ground behind it is at least 1 higher or lower. **These two limits are assumptions, to be checked in the game.**
- Input groups `walls`, `cliffs` and `raid`, and action group `workers`, can be left out to measure what they are worth.

**Checked without the game**

- On a made-up arena, the four old wall distances are the same at 2,000 random spots.
- A made-up map with a cliff, a ramp and a wall gives the right distances and detours.
- An older model decides exactly as before the change: on 1,658 recorded decisions, every input and every decision is
  identical. 9 of them (0.5%) do not match the orders in the replay, the same 9 with the code from before the change. In
  all 9 the model wants a move or a throw, and the replay shows no order. Why is not known, but it is not the inputs.
- Cost per decision on a large made-up map: 0.15 ms for walls and cliffs, 2 ms for detours, and those only when something is in the way. A decision takes about 7 ms now.

**To check in the game**

- Whether the pathing grid of the arena has its walls at the same places as before.
- Which cliffs a Reaper really jumps, how wide and how high, with path requests and by ordering it across.
- Whether a move order of 3 is enough to jump, or stops at the edge.
- Whether minerals, town halls and destructible rocks are in the grid, also after they are gone.
- The cost per decision on the arena and on a full map.
