# Measure what the new actions are worth

Label: wayfinder:task
Type: task
Status: claimed
Blocked by: 08, 10, 11

## Question

Train with all actions, without target choice, without the new throws, and without both (the actions of [the first ablation](08-input-ablation.md)). 3 runs each, scored as in [Which fights do we judge inputs on?](02-benchmark-fights.md).

The version without both is trained again instead of reusing the first ablation, because the **targeted** input is new. It could not be reused anyway: these runs use 3 games instead of 4, to leave 3 GB of memory for rendering videos. That is the same for every run here and in [the input recheck](13-recheck-inputs.md).

    docker run --rm --init -v "C:/Workspace/MicroDRL/runs/actions:/ablation" microdrl python -B /ablation/ablate.py run all without-targets-throws without-targets without-throws

## Comments

- Added while 8 of the 12 runs were done, because the benchmark fights are nearly always won: a second test of the same models on harder fights they never trained on (8 and 10 Zerglings, 2 Zealots, a Zealot with 4 or 6 Zerglings). It is extra evidence. The benchmark score still decides. Runner: [harder.py](../research/harder.py), next to `ablate.py`.
