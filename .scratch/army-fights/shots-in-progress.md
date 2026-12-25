# Do units break off their own shots?

Status: resolved on 2026-12-25: hardly ever, so nothing is changed.

**Answer.** The 4.0 million snapshot, 10 Marines against 20 Zerglings on Pylon, 48 fights for each way of choosing
([shot_probe.py](research/shot_probe.py)):

| | Shots fired | Moves while an attack was under way | Share of both |
|---|---|---|---|
| Always its first choice | 5,868 | 46 | 1% |
| By chance, as in training | 5,981 | 97 | 2% |

Even if each of these moves lost a shot, that is far below the limit of 1 in 10. How long a shot takes was not measured: that
part of the test did not work, and the decision does not need it. When units move with a loaded weapon, they were nearly
always moving already: they do not break off attacks, they do not begin them. What that costs is in
[retreat.md](research/retreat.md). The rest of this page is the proposal as it was.

**The question.** After 4 million decisions, units with a ready weapon and an enemy in range (none near) still move in 45% of
decisions. If an attack had just begun, the move breaks it off and the shot is lost. The kiting rule never does this: it
attacks until the weapon starts to reload.

**Recommendation: measure first how often it happens.** We only know that units move when they could shoot. We do not know how
many of those moves broke off an attack, or came before one was even ordered. In the second case neither fix below helps.

## What the game tells

An attack has begun, but not fired, when all of these hold for one of our units:

| Sign | In the game's data | In our inputs |
|---|---|---|
| The weapon is ready | `weapon_cooldown` is 0. It goes up when the unit shoots, which the reward already uses | yes |
| It is told to attack | the first of its `orders` | yes |
| At whom | the order's target, if it was told to attack one enemy | yes, `our_target` |
| At whom, on attack-move | `engaged_target_tag`: the order only has a position | **no** |
| The target is in range | positions, radius and range | yes |
| It has turned to the target | `facing` | **no** |

So for an attack on a chosen enemy the inputs already nearly tell it. This corrects the findings of the first training, which
said that they do not. Only on attack-move is the target missing.

No field says "a shot is on its way". The signs say that it should be. How many frames pass from the order to the shot,
and whether a move in between really loses it, has not been measured. Our script `focus-fire` allows 2 decisions (8 frames)
for a shot with turning, which is a guess that works, not a measurement.

## The two fixes

| | Block moves until the shot | Tell it in the inputs |
|---|---|---|
| How | All moves are blocked while the signs hold, for at most 2 decisions after the attack was ordered | `our_target` also marks the enemy that a unit engages on attack-move |
| Number of inputs and actions | the same | the same, but an input changes its meaning slightly |
| For it | Works at once, also early in training, when most choices are random moves and would break off most attacks | Forbids nothing. The unit can still decide to dodge |
| Against it | Forbids what is sometimes right: leaving a storm, a bile or a Baneling. For slow weapons, such as a Siege Tank's, 2 decisions may be too short | The model must learn to use it. For attacks on a chosen enemy it has nearly all of this already, and still moves |
| Models trained before | would play under new rules, so start again | should start again too |

**If the measurement shows a real loss, I would block,** with two limits:

- never while a danger on the ground reaches the unit, or an enemy with area damage is near;
- only until the weapon fires, and at most as long as measured, so that a unit whose target walks away is not stuck.

The input is the better choice if units mostly lose shots on attack-move. The two can be combined, but not tried at once: one
change at a time.

## What to measure

One small game, a few minutes, no training:

1. **How long a shot takes.** One Marine and one enemy in range: frames from the order until the cooldown starts and until the
   enemy loses health, when facing it, and when facing away. The same for a Marauder.
2. **Whether a move loses the shot.** The same, with a move 1, 2, 4 and 8 frames after the order.
3. **How often the model does it.** Let the 4.0 million snapshot play 48 fights, and count for every move with a ready weapon
   and an enemy in range: was an attack under way, by a chosen enemy or on attack-move, or had none been ordered?

## How to decide

- **A shot nearly always fires within one decision (4 frames):** then moves cannot break it off, and the 45% is a choice the
  model has not learned yet. Change nothing here. More training or another reward is the thing to look at.
- **Moves break off fewer than about 1 in 10 shots:** not worth a change.
- **More than that:** ask the user for the block, then train 3 times with it and 3 times without, and compare in the test
  fights. The limit of 1 in 10 is my judgment.
