# How the models of the first training decide

Read on 2026-12-25 with [read_model.py](read_model.py) from the snapshots of `runs/army/first`: 10 Marines against 20
Zerglings, on Pylon only, 48 fights for each snapshot and way of choosing, so win rates are good to about 14 points. The
last snapshot was not finished, as memory ran short.

## The jump between 2.0 and 2.5 million decisions: it learned to shoot when the weapon is ready

What units do first of all with a Zergling near (within 2):

| Snapshot | Weapon ready: attack | Weapon ready: step away | Reloading (more than 4 frames left): step away | Wins |
|---|---|---|---|---|
| 0.5M | 36% | 62% | 33% | 8% |
| 2.0M | 23% | 72% | 50% | 17% |
| 2.5M | 67% | 31% | 56% | 75% |
| 4.0M | 70% | 27% | 53% | 83% |

"Attack" is attacking an enemy in range, or attack-moving. At 2.0M units ran from Zerglings even with a loaded weapon. At
2.5M they shoot, then step away while reloading. The stepping away was mostly there before, the shooting was new.

The use of the weapon cooldown grew with it. Swapping it with that of another decision changed 7%, 15%, 25% and 28% of the
choice in the four snapshots. At 4.0M it is the input that matters most.

## What is still weak at 4.0M

- **Units often move when they could shoot.** With a ready weapon, an enemy in range and none near, the first choice is to
  move in 45% of decisions. The kiting rule, which wins all these fights, always shoots then. Some of these moves may break
  off an attack that has just begun. How to find out, and what to do then: [shots-in-progress.md](../shots-in-progress.md).
- **It never becomes sure.** The probability of its first choice stays at 44% to 50% (median), from 0.5M to 4.0M.

## Inputs and blocking

- **Used most:** the enemy slots (59% to 60% of the choice changes when they are swapped), then the unit itself (17% growing to
  34%), the mission (18% to 26%), the ground (13% to 20%), army totals (6% to 15%) and allies (7% to 13%).
- **Not used:** abilities, buildings and dangers, 0%. They never varied in this training, so this says nothing about them.
- **Blocking is needed:** without it, 39% of the choices at 0.5M would be impossible, and still 25% at 4.0M.

Swapping shows what a model uses, not whether that helps it win.

## Training wins more than the test at 2.0M: not explained here

About 44% in training against 22% in the test. Checked:

- **Not only the way of choosing.** On Pylon the snapshot won 17% with its first choice and 23% by chance, as in training.
- **Not the maps or kinds of places.** The gap is there on every map and kind that can be compared. On Pylon: 49% of 95
  fights in training, 8% of 24 in the test.
- It is there at 1.5M too (43% against 21%), smaller at 2.5M (69% against 61%), and gone at 4.0M (81% against 82%) and at the
  end (64% against 68%).
