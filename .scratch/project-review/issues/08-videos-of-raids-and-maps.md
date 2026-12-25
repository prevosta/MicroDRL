# Make videos of raids and of fights on full maps

Status: ready-for-agent

## Problem

`clip.py` only knows arena fights. For the raid and cliff clips of 2026-12-25 it was patched by hand in a scratch copy.

## What

- Raids: workers and defenders count as units, also those that arrive later; no health bar on unhurt workers; a raid that ends on time is not "time up" but shows its net value.
- `--explain` for raids: `thoughts.recall` must pass `raid_time` and handle more than 7 enemies.
- Other maps: the camera limits and ground height are constants of the arena (`CAMERA_MIN`, `CAMERA_MAX`, `GROUND`); read them from the map. `map_of` assumes the arena.

## Done when

`.\video --full` works on a replay of raids, and on a replay recorded on a full ladder map.
