# Measure what the new actions are worth

Label: wayfinder:task
Type: task
Status: resolved
Blocked by: 08, 10, 11

## Question

Train with all actions, without target choice, without the new throws, and without both (the actions of [the first ablation](08-input-ablation.md)). 3 runs each, scored as in [Which fights do we judge inputs on?](02-benchmark-fights.md).

The version without both is trained again instead of reusing the first ablation, because the **targeted** input is new. It could not be reused anyway: these runs use 3 games instead of 4, to leave 3 GB of memory for rendering videos. That is the same for every run here and in [the input recheck](13-recheck-inputs.md).

    docker run --rm --init -v "C:/Workspace/MicroDRL/runs/actions:/ablation" microdrl python -B /ablation/ablate.py run all without-targets-throws without-targets without-throws

## Comments

- Added while 8 of the 12 runs were done, because the benchmark fights are nearly always won: a second test of the same models on harder fights they never trained on (8 and 10 Zerglings, 2 Zealots, a Zealot with 4 or 6 Zerglings). It is extra evidence. The benchmark score still decides. Runner: [harder.py](../research/harder.py), next to `ablate.py`.

## Answer

**No clear gain from either action group after 500,000 decisions.** No difference is larger than the spread between runs, so by our rule nothing is proven either way.

Average wins, 3 runs each:

| Actions | Benchmark fights | Each run | Harder fights | Each run |
|---|---|---|---|---|
| old only | 95% | 98, 100, 88 | 10% | 8, 19, 2 |
| old and target choice | 97% | 94, 100, 96 | 3% | 1, 2, 5 |
| old and new throws | 84% | 77, 99, 75 | 11% | 0, 33, 0 |
| all | 92% | 100, 92, 84 | 10% | 27, 2, 0 |

- **New throws: a wide spread, not a clear loss or gain.** The two best models on the harder fights both have them: 100% and 89% against 8 Zerglings, 66% and 48% against a Zealot with 4. The best model with only the old actions reached 70% and 27%. But the other four models with new throws won none of the fights against 8 Zerglings, and at most 10% against a Zealot with 4. A possible reason, not tested: throws are harder to learn, and 500,000 decisions are too few.
- **Target choice: nothing speaks for it.** The averages with and without it are within the spread in both tests.
- The enemy Reaper, never seen in training, was beaten in 40 to 48% of fights, within the spread.
- The harder fights were never trained on. No model beat 10 Zerglings or a Zealot with 6, and 2 Zealots were beaten once in 1,200 fights, so only two of the five harder fights tell the models apart.
- Do not compare these numbers with [the first ablation](08-input-ablation.md): these runs use 3 games instead of 4 and one more input.
- The throws do hit. In 10 recorded fights each against 8 Zerglings, the best model with new throws hit 6 to 11 times per fight, and one with only the old throw 0 or 1 time. These are picked models, not a comparison.

[The input recheck](13-recheck-inputs.md) waits: it only makes sense if the new actions stay.
