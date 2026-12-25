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
- Protoss defends with an Adept most of the time, and with a Zealot in some raids for variety.
- The Bunker and the Shield Battery stay out of stage 1.
- The raid inputs and the terrain inputs of ticket 01 go in as one change, so that models are trained again only once.

## Timings, with sources (2026-12-25)

Times are game clock at "Faster" (22.4 frames per second). Build times come from the game data in [sc2-techtree](https://github.com/BurnySc2/sc2-techtree) (`data/data.json`). The rest are build orders written down from games or by players, patches 4.11 and 5.0.11. We play 4.10, so check the build times against our own game.

**The first Reaper arrives at about 2:25.**

- Its production starts at 1:28 in a professional game: [Astrea v jheffe](https://lotv.spawningtool.com/build/126471/). It takes 32 s, so it is out at 2:00. A Protoss guide says the same: [Trap's opening](https://lotv.spawningtool.com/build/149968/).
- The start locations of the six full maps in `maps/` are 111 to 146 apart in a straight line. At 5.25 per second that takes 21 to 28 s, so it arrives between 2:21 and 2:28. The real path is longer: treat this as the earliest.
- No source gave an arrival time. This one is calculated.

**What the defender has.** Seconds are counted from the start of the raid at 2:25. "Calculated" means order time plus build time.

| Race | At the start | During the raid | Source |
|---|---|---|---|
| Zerg | 4 Zerglings | 2 Queens at 18 s, one per base. The third comes only at 71 s, after the raid | [16/18/17](https://lotv.spawningtool.com/build/124625/): 4 Zerglings ordered 2:09, Queens 2:07 and 3:00. [BassetYT](https://lotv.spawningtool.com/build/178850/): "4 lings and 2 queens" as soon as the pool is ready |
| Protoss | nothing, or an Adept just finishing | Adept at 3 to 6 s, earlier with Chrono Boost. Stalker, or a second Adept, at 22 to 26 s, also earlier with Chrono Boost | Adept ordered 1:58 to 2:01, Stalker 2:20 to 2:24: [Trap](https://lotv.spawningtool.com/build/149968/), [Parting](https://lotv.spawningtool.com/build/140634/), [3 gate Colossi](https://lotv.spawningtool.com/build/163793/) |
| Terran | 1 Marine | second Marine at 14 s, Bunker at 22 s | [Astrea v jheffe](https://lotv.spawningtool.com/build/126471/): Marines ordered 2:00 and 2:21, Bunker 2:18. This is a game against Protoss: no Terran against Terran build could be read |

- **No Protoss build we read makes a Zealot.** All those with an army start with an Adept.
- Two Protoss builds also put a Shield Battery in the mineral line, done at 2:35 to 2:38. Trap's guide calls it "safe vs Reapers", but optional.
- Zergling speed is ordered at 2:09 and takes 79 s, so it is not ready during the raid.
- **Workers:** a Zerg has 22 to 24 Drones at 2:40 ([BassetYT](https://lotv.spawningtool.com/build/178850/)). Protoss is at 27 supply at 2:24 ([3 gate Colossi](https://lotv.spawningtool.com/build/163793/)), about 23 of it Probes. Two workers for each of the 8 mineral fields makes 16 in one mineral line.

**The most one Reaper can kill.** It deals 8 damage per volley, one volley every 17.6 frames. A Drone or Probe (40 health and shields) takes 5 volleys, an SCV (45) takes 6. Shooting without a pause for 60 s kills at most 15 Drones or Probes, or 12 SCVs, plus what grenades add.

## Plan for stage 1

Nothing is built or tested yet. A raid lasts 1,344 frames, or 336 decisions.

1. **Probe the game first**, because the rest depends on it. Can debug commands create a town hall, mineral fields and creep on the arena? Do workers ordered to gather really mine? Do Queens get creep to walk on (they are very slow without it)? If mining fails, walk the workers between two spots.
2. **Setup.** Town hall and a line of 8 mineral fields at one side of the arena, 16 workers, the Reaper about 20 away. Sides swapped at random. Defenders appear at the town hall at the times above, shifted by a few seconds at random.
3. **Workers.** Most mine. When a worker is hit, those near it react in a way drawn per raid: keep mining, flee, or up to 6 fight back for a few seconds.
4. **End.** After 336 decisions, or when the Reaper dies. No end for quiet periods.
5. **Reward.** In worker values: 1 per kill, of which 0.2 is paid as damage is dealt, and -3 for losing the Reaper. Scaled so that a good raid is worth about as much as a won fight.
6. **Results in `eval`.** Workers killed, Reaper survived, health left and net value, each on its own.
7. **Inputs and actions**, discussed with the owner of `micro.py`:
   - input group "raid": whether this is a raid, time left (1 down to 0), and per slot whether the enemy is a worker. All zero in a fight;
   - defenders fill the slots first, nearest first, then the nearest workers. At least 2 slots stay for workers, so that 5 defenders fit (4 Zerglings and a Queen);
   - a new action attacks the nearest worker. `ATTACK` and the throws aim at the nearest defender, or at the nearest worker when no defender is left. Nothing changes in fights;
   - `Observer` gets every enemy, workers too, or it blames worker hits on defenders;
   - workers are left out of the order to attack our Reaper, unless they fight back.
8. **Script to beat.** Attack the nearest worker, retreat below 20 health, come back once healed. 100 raids per race.
9. **Curriculum**, later: workers only, one defender, then the full defence. The Mastered rule needs a target other than a win, for example a net value above the script's.

## Stage 1 is built (2026-12-25)

On branch `raids`, in `raids.py` and `env.py`. Not merged. No model was trained on raids.

**What the game allows** (probed in 4.10): debug commands create town halls, mineral fields and creep on the arena, and workers really mine there. Town halls and mineral fields show up in the pathing grid. The mineral line copies the layout of 5 of the 6 ladder maps.

**What the setup leaves out:** vespene geysers and their workers, Adept shades, and Queens after the first one, as the second belongs to the other base. Defenders go home when the Reaper is more than 16 from the town hall. The Reaper has to come in from the front, past the defenders. Real ones jump in over a cliff, which needs stage 2.

**Scripts,** 100 raids per race, seed 12345. Net is in workers: those killed, minus 3 if the Reaper dies.

| Script | Zerg | Protoss | Terran |
|---|---|---|---|
| Random actions | -3.00 | -3.00 | -3.00 |
| Simple: nearest worker, retreat below 20 health | -2.82 ± 0.14 | -2.13 ± 0.26 | -1.87 ± 0.29 |
| Careful: close defenders first, back away while reloading | +0.16 ± 0.25 | -1.33 ± 0.34 | +0.12 ± 0.12 |
| Careful, workers killed | 0.55 | 0.59 | 0.21 |
| Careful, Reaper survives | 87% | 36% | 97% |

- **A Reaper that never attacks nets 0,** so the simple script of "Done when" is too low a mark. Proposed instead: a net value clearly above both 0 and the careful script, for each race.
- **Speed:** 526 to 546 decisions per second with 4 games and no learning, using about 6 GB.

**Proposed training,** not started, waits for the user:

1. A raid track in the curriculum, so that the model first learns that workers are worth killing: workers only, then one defender, then the full defense. Without it, staying away is the first thing that a model which dies in every early raid can learn.
2. A level counts as mastered when 80% of the last 30 raids net more than a target, for example 2 workers without defenders and more than 0 with them. The targets are guesses until a first run.
3. Raids mixed with fights in one run, then the benchmark fights again, to check that those did not get worse.
4. 2 million decisions, as the earlier curriculum runs. Those ran at about 575 decisions per second. If raids slow learning to about 400, that is about 85 minutes, plus tests. This is an estimate, not a measurement.
