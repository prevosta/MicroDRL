# Measure which inputs earn their place

Label: wayfinder:task
Type: task
Status: resolved
Blocked by: 02, 03, 04, 05, 06, 07

## Question

Train on the benchmark fights with all candidate inputs, then again with one input group removed at a time, 3 runs each. Input groups: walls, own state, enemy type, memory, grenades, health and shield.

Score as decided in [Which fights do we judge inputs on?](02-benchmark-fights.md), including the held-out fight. The training environment only supports one Zealot today, so it first needs the five fight kinds. Walls are included because their evidence is one run each way. Keep the experiment code apart from any training run in progress.

## Comments

- The environment now has the five fight kinds. Runner: [ablate.py](../research/ablate.py), copied with the frozen code to `runs/ablation/`. If interrupted, start it again and it skips the finished runs:

      docker run --rm --init -v "${PWD}/runs/ablation:/ablation" microdrl python -B /ablation/ablate.py run

- Replace `run` with `table` to see the results so far.

## Answer

**Keep every input group for now.** Only the grenade inputs showed no benefit, and [the input recheck](13-recheck-inputs.md) tests them again with the new throws before they are dropped.

Average wins over the five benchmark fight kinds, 3 runs each, after 500,000 decisions:

| Hidden input group | Average wins | Each run | Health left | Runs that reached 90% wins in training |
|---|---|---|---|---|
| none | 98% | 97, 99, 99 | 71% | 3 of 3 |
| memory | 58% | 55, 77, 43 | 27% | 0 of 3 |
| walls | 76% | 77, 72, 78 | 39% | 0 of 3 |
| health | 77% | 86, 97, 50 | 44% | 1 of 3 |
| own | 85% | 89, 90, 75 | 64% | 0 of 3 |
| type | 85% | 72, 92, 90 | 70% | 1 of 3 |
| grenade | 98% | 95, 100, 100 | 72% | 3 of 3 |

- **Proven by our rule** (difference larger than the spread between runs): memory and walls.
- **Likely, not proven:** health, own and type. Their runs vary more than the difference, though each of the 9 scored below all 3 runs with every input. For health the closest was 96.6% against 97.0%.
- **No benefit seen:** grenade.
- The losses are in the fights with Zealots and Zerglings, where kiting wins. The Marine fight was won 99 to 100% of the time by every model, so it tells the inputs apart no longer.
- The enemy Reaper, never seen in training, was beaten in 49% of fights with every input. The other averages, 37 to 58%, are within the spread, so this says nothing about any input.
- Memory hides velocity and reload together, so this does not say which of the two matters. The input recheck separates them.
- These models had the old actions: one attack and one throw.
