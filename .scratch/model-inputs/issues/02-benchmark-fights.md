# Which fights do we judge inputs on?

Label: wayfinder:grilling
Type: grilling
Status: resolved

## Question

Reaper against one Zealot is won 10 of 10, so it can no longer separate good inputs from useless ones. Which enemy types and counts form the benchmark fights, such that one Reaper can win but does not always?

Also settle what is recorded: decisions to reach 90% wins, health left, and what to compare if 90% is never reached. See [facts](../facts.md) for the enemies Reapers meet on the ladder.

## Answer

**Benchmark fights.** One Reaper in one of five fight kinds, each with its own enemy group:

1. 1 Zealot
2. 3 to 7 Zerglings
3. 1 Zealot and 2 or 3 Zerglings
4. 1 Marine
5. 1 Marine and 1 Zergling

They need different tactics: a scripted Reaper beats Zerglings only by kiting, but beats a Marine more reliably by standing and shooting. Fights that neither script ever won are left out. Evidence: [facts](../facts.md).

**Training.** One mixed training: every fight draws one of the five kinds with equal chance, from random starting positions.

**Held-out fight.** 1 enemy Reaper, never seen in training, used only for testing. It attacks and throws no grenades.

**Score**, in this order:

1. Win rate after 500,000 decisions: 100 test fights per fight kind, averaged over the five. The held-out fight is reported separately.
2. Decisions to reach 90% wins, where that happens.
3. Health left.

3 seeds each. A difference counts only if it is larger than the spread between seeds.
