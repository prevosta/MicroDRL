# Choose the model's inputs

Label: wayfinder:map

## Destination

A spec of the observation and the actions: the exact list of inputs and actions for one Reaper against varied enemy types and counts, each with its reason.

## Notes

- Skills for every session: grilling, domain-modeling. Use the terms in `GLOSSARY.md`.
- Measured API, terrain and ladder facts: [facts.md](facts.md). Read it before any ticket.
- Agreed while charting:
  - The result is a spec. A few runs are allowed to settle disputes.
  - Derived memory is allowed as a few explicit numbers. No frame stacking or recurrent network.
  - An input earns its place by ablation: one input group at a time, 3 runs each.
- The user asked for implementation too (2026-12-24), so this map also covers building the inputs, not only the spec.
- Target choice and grenade throws were out of scope at first. The user added them on 2026-12-24.
- Every input must be available to the ladder bot, computed by the same code as in training.
- Research findings go in `research/` next to this map instead of a branch.

## Decisions so far

<!-- one line per closed ticket -->

- [What do published StarCraft II micro agents observe?](issues/01-published-observations.md): fixed, unsorted enemy slots with offsets, health, shield and a one-hot type; enemy health matters most, and no source found tests type stats, facing, orders, velocity or grenades.
- [Which fights do we judge inputs on?](issues/02-benchmark-fights.md): five fight kinds mixed in one run, an enemy Reaper held out for testing, scored by win rate after 500,000 decisions.
- [What should the model know about its own unit?](issues/03-own-state.md): add the current order and the grenade wait; leave out facing.
- [How do we present a varying number of enemies?](issues/04-enemy-slots.md): 7 slots, nearest first, no summary of the rest.
- [How do we describe what kind of enemy it is?](issues/05-enemy-type.md): stats (reach, speed, damage, period, armor), no label.
- [Which remembered numbers do we add?](issues/06-memory-inputs.md): velocity, and estimated time until each enemy can hit us again.
- [How should the model see live grenades?](issues/07-grenade-inputs.md): the nearest live one of our side, with its remaining life.
- [Measure which inputs earn their place](issues/08-input-ablation.md): keep all for now. Memory and walls are proven, health, own and type likely, grenade showed no benefit and is tested again with the new throws.
- [Which enemies can the model choose to attack?](issues/10-target-choice.md): any of the 7 enemy slots, and it sees which one it is attacking.
- [Where can the model throw a grenade?](issues/11-grenade-throws.md): at the nearest enemy, ahead of it, or at our own feet. Throws at a chasing enemy almost never hit.
- [Measure what the new actions are worth](issues/12-action-ablation.md): no clear gain after 500,000 decisions. The two best models on harder fights have the new throws, but most models with them do worse.

## Not yet specified

- Scaling and clipping: whether fixed divisors still suit the final inputs, or running normalisation is needed.
- Whether unit stats read from the 4.10 training game match those on the ladder.
- Whether the network shape must change to suit the enemy slots.

## Out of scope

- Allies and squad coordination: a separate effort. This matters soon, because the ladder never fields a lone Reaper (see [facts](facts.md)).
- Units other than the Reaper as the controlled unit.
- Reward changes.
- A terrain grid: the arena is an empty, flat rectangle, so wall distances describe it fully.
- Dodging enemy grenades: no benchmark or held-out fight contains them (see [Which fights do we judge inputs on?](issues/02-benchmark-fights.md)).
