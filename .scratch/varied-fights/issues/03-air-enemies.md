# Mix air units into the enemy groups

Status: needs-triage

## What the user asked for

Add air units to groups of ground enemies, even though a Reaper cannot attack them, to see whether it still kills the ground units, or does its best to.

## What

- A fight is won once every ground enemy is dead and our unit is alive. Air units do not have to die.
- Reward only counts damage to units we can attack.
- `ATTACK` and `GRENADE` target the nearest enemy, so an air unit in front would block them. They must target the nearest enemy we can attack.
- Tell the model which enemies it can attack: one new input per enemy slot. Air units need slots too, because their damage and reach matter for dodging.
- The bot drops flying enemies in `nearest_enemies` in `micro.py`. It must treat them exactly as training does.

## Notes

- Start with one weak air unit next to a ground enemy group that is already won. Many air units will simply kill a lone Reaper: probe first with a script, like `fight_probe.py`.
- Fits the curriculum as a new track in `curriculum.py`.
- Changes the inputs, so do it together with ticket 01 to retrain only once.

## Done when

The curriculum has an air track, and `eval` reports how many of the ground enemies die, not only wins.
