# Raid a defended mineral line

Status: ready-for-agent

Stage 1 only. Stage 2 is blocked by 01 and 02.

## What the user asked for

Fight setups where our Reaper does as much economic damage as possible to an enemy mineral line that has some defence, such as a Marine, a Queen or a Zealot. They should mimic the timing of a normal Reaper scout or rush.

## What

- A raid has a set length. It does not end when the defenders die, and killing them is not the goal.
- The result is economic damage: the minerals and gas value of the workers killed, minus that of our Reaper if it dies. Report workers killed, whether the Reaper survived, and its health left separately, so they are never hidden in one number.
- Reward follows the same value: a kill counts, damage to a worker that survives counts little, and losing the Reaper costs more than one worker.
- The defence is what each race normally has when the first Reaper arrives, and grows during the raid as it would in a game:
  - Terran: a Marine, then more Marines or a Reaper.
  - Zerg: a few Zerglings, then a Queen, then a second one.
  - Protoss: a Zealot, then an Adept or a Stalker.
- Take the arrival time, worker counts and defenders from real games or a build order, not from memory. Write the source down here.
- Workers mine until attacked. Then some keep mining, some flee and some fight back, varied between raids.

## Two stages

1. On the flat arena: a town hall and workers walking between it and the minerals. Can start without tickets 01 and 02.
2. On full ladder maps, in real mineral lines, with cliffs to jump in and out by. Blocked by 01 and 02.

## Notes

- Not yet known: whether the game's debug commands can create mineral fields on the arena. If not, order the workers back and forth between two spots.
- The model has 7 enemy slots, filled with the nearest enemies. A mineral line has more workers than slots, so workers could push a dangerous defender out. Defenders need slots of their own, or priority.
- `ATTACK` and the throws aim at the nearest enemy, which may be the defender. Raids need the target choice actions, or an action for the nearest worker.
- The model must tell a raid from a fight, and know how much time is left: new inputs, zero in a fight. Add them together with those of 01 and 03 to retrain only once.
- The quiet-period rule that ends fights would end a raid in which the model waits for an opening. Raids need their own rule.
- Fits the curriculum as a track: workers only, then one defender, then a defence that grows.
- In the glossary a fight is won when every enemy is dead, which does not fit here. Proposed term: **Raid**, a battle judged by economic damage.
- The micro ladder has no raids, so check that results on the benchmark fights do not get worse.

## Done when

On raids against each race, the model does more economic damage on average than a script that attacks the nearest worker and retreats at low health.

## Decided with the user (2026-12-25)

- Losing the Reaper costs as much as 3 workers.
- A raid lasts 60 seconds at normal game speed, with the Reaper starting at the edge of the base.
- Stage 1 starts once the two curriculum runs with the new throws (old and longer time limit) have their results.
