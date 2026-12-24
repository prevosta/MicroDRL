# Agility challenge: cross the map past enemies

Status: needs-triage
Blocked by: 01, 02

## What the user asked for

Our unit must navigate around the map, with enemies on the way, as effectively as possible. In order of importance:

1. as fast as possible
2. taking as little damage as possible
3. dealing as much damage as possible

## What

- The model gets a goal: a chain of waypoints. It succeeds by reaching the last one alive.
- New inputs: direction and walking distance to the next waypoint, all zero in a fight, so one model can learn both.
- Reward: progress along the walking path, a time cost, then smaller weights for damage taken and dealt. Weights only approximate a strict order.
- Test results report the three measures separately, in the user's order, so they are never hidden in one number: time against the unhindered walking time, health left, damage dealt.

## Decided with the user (2026-12-24)

- Dying fails the challenge outright.
- One model learns both fights and agility. Split them only if fights get worse.

## Notes

- Levels for the curriculum: no enemies, then slow melee ones, then ranged ones, then larger enemy groups.
- The ladder has no such goal. The gain there would be better movement, so check that results on the benchmark fights do not get worse.

## Done when

The model reaches the end more often, and faster, than a script that walks straight to each waypoint.
