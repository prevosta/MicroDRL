# Choose the model's inputs

Label: wayfinder:map

## Destination

A spec of the observation: the exact list of inputs for one Reaper against varied enemy types and counts, each with its scaling and reason.

## Notes

- Skills for every session: grilling, domain-modeling. Use the terms in `GLOSSARY.md`.
- Measured API, terrain and ladder facts: [facts.md](facts.md). Read it before any ticket.
- Agreed while charting:
  - The result is a spec. Small training experiments are allowed to settle disputes.
  - Derived memory is allowed as a few explicit numbers. No frame stacking or recurrent network.
  - An input earns its place by ablation: one group at a time, 3 seeds each.
- The user asked for implementation too (2026-12-24), so this map also covers building the inputs, not only the spec.
- Every input must be available to the ladder bot, computed by the same code as in training.
- Research findings go in `research/` next to this map instead of a branch.

## Decisions so far

<!-- one line per closed ticket -->

- [What do published StarCraft II micro agents observe?](issues/01-published-observations.md): fixed, unsorted enemy slots with offsets, health, shield and a one-hot type; enemy health matters most, and no source found tests type stats, facing, orders, velocity or grenades.
- [Which fights do we judge inputs on?](issues/02-benchmark-fights.md): five kinds of fight mixed in one training, an enemy Reaper held out for testing, scored by win rate after 500,000 steps.
- [What should the model know about its own unit?](issues/03-own-state.md): add the current order and the grenade wait; leave out facing.
- [How do we present a varying number of enemies?](issues/04-enemy-slots.md): 7 slots, nearest first, no summary of the rest.
- [How do we describe what kind of enemy it is?](issues/05-enemy-type.md): stats (reach, speed, damage, period, armor), no label.
- [Which remembered numbers do we add?](issues/06-memory-inputs.md): velocity, and estimated time until each enemy can hit us again.
- [How should the model see live grenades?](issues/07-grenade-inputs.md): the nearest live one of our side, with its remaining life.

## Not yet specified

- Scaling and clipping: whether fixed divisors still suit the final inputs, or running normalisation is needed.
- Whether unit stats read from the 4.10 training game match those on the ladder.
- Whether the network shape must change to suit the enemy slots.

## Out of scope

- Allies and squad coordination: a separate effort. This matters soon, because the ladder never fields a lone Reaper (see [facts](facts.md)).
- Units other than the Reaper as the controlled unit.
- Reward and action changes.
- A terrain grid: the arena is an empty, flat rectangle, so wall distances describe it fully.
- Dodging enemy grenades: no benchmark or held-out fight contains them (see [Which fights do we judge inputs on?](issues/02-benchmark-fights.md)).
