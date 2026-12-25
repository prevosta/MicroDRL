# Do the grenade, velocity and reload inputs matter with the new actions?

Label: wayfinder:task
Type: task
Status: wontfix
Blocked by: 12

## Question

Better throws may make seeing the live grenade worth more, and the first ablation hid velocity and reload together. Train without each of the three, 3 runs each, and compare with all inputs and actions.

    docker run --rm --init -v "C:/Workspace/MicroDRL/runs/actions:/ablation" microdrl python -B /ablation/ablate.py run without-grenade without-velocity without-reload

If reload matters, consider its two gaps: it misses attacks that did not hurt us, and 0 means both "ready" and "never attacked".

## Comments

Closed without running it, agreed by the user on 2026-12-25. The inputs and fights had changed since this was written, and the Reaper work was then frozen. **The question was never tested:** nothing says whether the grenade, velocity and reload inputs help with the new throws.
