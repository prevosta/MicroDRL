# Fight at random spots of a complex map

Status: needs-triage
Blocked by: 01

## What the user asked for

Pick a spot on a more complex map, place both teams close to it, and send them against each other there. If they cannot reach each other, switch early to another spot.

## What

- Pick a random walkable spot, then a start for each team close to it, on opposite sides where possible.
- Before spawning, ask the game for a path from each team to the spot. If there is none, or it is much longer than the straight line, pick another spot. This costs no fight time.
- During a fight, if no unit has got closer or dealt damage for a while, stop and move to another spot. Such a fight counts neither as won nor lost, and must not count towards the curriculum.

## Notes

- `maps/` already holds six full ladder maps: LeyLines, Magannatha, Persephone, Pylon, Torches and Ultralove.
- `env.py`, `train.py` and `clip.py` all assume the single arena map. `without_rounds` in `arena.py` only suits the micro maps. Full maps may also need their starting bases and mineral fields handled.
- A model that runs away also causes "no progress". Stop early only when there is no path, or the model learns to escape losing fights.
- Keep training on the flat arena too: it is what the micro ladder uses.

## Done when

Training runs on at least two full maps, and no fight is lost or timed out only because the teams could not reach each other.
