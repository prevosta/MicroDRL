# Measure which inputs earn their place

Label: wayfinder:task
Type: task
Status: claimed
Blocked by: 02, 03, 04, 05, 06, 07

## Question

Train on the benchmark fights with all candidate inputs, then again with one group removed at a time, 3 seeds each. Groups: walls, own state, enemy type, memory, grenades, health and shield.

Score as decided in [Which fights do we judge inputs on?](02-benchmark-fights.md), including the held-out fight. The training environment only supports one Zealot today, so it first needs the five kinds of fight. Walls are included because their evidence is one run each way. Keep the experiment code apart from any training run in progress.

## Comments

- The environment now has the five kinds of fight. Runner: [ablate.py](../research/ablate.py), copied with the frozen code to `runs/ablation/`. If interrupted, start it again and it skips the finished runs:

      docker run --rm --init -v "${PWD}/runs/ablation:/ablation" microdrl python -B /ablation/ablate.py run

- Replace `run` with `table` to see the results so far.
