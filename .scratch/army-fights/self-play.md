# Fighting against ourselves

Status on 2026-12-27: a frozen model can command the enemies as a second player (`ModelPlayer` in `second.py`), and both seats win equally
(576 fights, `docs/facts.md`). Before a model is tested against it, our models have to learn to go to an enemy that they do not see: see `docs/facts.md`,
"What our policies do when they know of no enemy". The user approved both steps, in this order, on 2026-12-27.

Our training enemies are scripts, and most attack-move. A policy can learn their habits and still lose to an enemy that kites, focuses fire,
retreats or sieges.

## Step 1: a frozen policy as an opponent in tests only

**When:** after the Siege Tank can change form.

**What it answers:** how our best model does against an enemy that kites, and so whether there is a weakness for training to fix.

**Measured on 2026-12-27** ([enemy_side_probe.py](research/enemy_side_probe.py), output in `runs/army/units/enemyside.txt`): we can command the enemy's units,
but the game does not tell us their orders, their weapon's cooldown or which abilities they are offered. Their health, energy and form it does tell. A model
that commands them this way could not kite, and the test would flatter us.

So **a frozen model joins as a second player,** as the bots do, with a second StarCraft II that tells it all about its own units. For it they are "ours", so
`view.py` should need no change. This waits for what Viewer finds out about games with two players: whether staging, upgrades and many fights in one game work,
and what it costs. To check then: hidden enemies must stay hidden for it, and both sides must decide equally often.

The other way, to work out cooldowns and orders ourselves from what the units do, would be cheaper but only nearly right. It is for later, if two games are too
slow for step 2.

Then a frozen model becomes one more name for `"FIGHT against NAME"`. Check: a mirror fight with the same model on both sides, each fight also with the
sides swapped, must come out even within chance.

## Step 2: older versions as opponents in training

**When:** once the single units and the first mixed armies work, and the policy reliably beats the scripts with mixed armies. Not earlier: with a new unit
and a new kind of enemy at once we could not tell which of them made a model worse.

- **Frozen older versions, not the live policy,** so that it does not chase its own latest habits in circles.
- **Mixed in:** about a quarter of the fights, the rest against scripts. The share is a first guess, to be measured.
- **Mirror fights and different armies,** with the sides swapped.
- **Judged as today:** by the fixed tests against scripts, by scripts it never trained against, and by the frozen opponent of step 1. Beating itself proves
  nothing.
- **Stop** if it gets worse on the fixed tests.
- **The user sees its plan first,** with a stop rule and the time it takes, however short it is.

## Proposal: an enemy that uses its abilities (for the user, together with step 2)

Status: proposal by Inputs, 2026-12-27. Nothing built.

**Why:** our enemies use hardly any abilities, only what the game casts by itself and Stimpack in one script. So the inputs for dangers are hardly trained, and
fights against armies with casters are easier than on the ladder. Our side of the game cannot do it for them: it does not see which abilities they are offered.

**How:** a script as a second player, in the way `ModelPlayer` joins. It is told the abilities, orders and cooldowns of its own units. It uses simple
rules by hand, like those that Curriculum writes for our units.

**Which first,** by how much a policy could learn from it and how simple the rule is. The order is a judgement, not measured:

| | Ability | Why | What our policy would have to learn |
|---|---|---|---|
| 1 | Corrosive Bile (Ravager) | Costs nothing, comes every 7 seconds, and its sign shows 50 frames before it hits. The simplest rule: throw it at the nearest group | Step out of a danger that it sees |
| 2 | Siege (Siege Tank) | Our own rule for it exists, so it only has to be used for the other side | Close in fast or stay out of range, not stand at 13 |
| 3 | Psionic Storm (High Templar) | The most harmful to groups of Marines: a Marauder that stayed lost 84 health, one that left after a second 52 | Spread out, leave at once |
| 4 | Cloak (Dark Templar) | We have never met one. It is an enemy that we cannot shoot | Run, or keep a detector near. Needs a detector in our army first |

**Test before any training:** each as an opponent of our best model in sized fights, next to the same fights without the ability. If the model loses clearly
more than a rule that steps out, there is something to learn. Only then would a lesson be proposed.

**Cost:** two StarCraft II for a game, so about 2.3 GB and half as many games at once. Enough for tests. For a training it has to be weighed.

## Naming and plugging in opponents (agreed between Inputs, Curriculum and Viewer on 2026-12-27)

- **Name:** a script keeps its name. Others get a prefix: `model-steady` for `runs/army/steady/model.zip`, `bot-NAME` for a downloaded bot. No colon or
  slash, as names go into file names. In a training it stays `"FIGHT against model-steady"`.
- **What it is, for scripts and models:** what scripts are today, a call `(its units, its enemies) -> orders`. It is made once for a game, from the game instead of only its unit
  types, and may have a `reset()` that is called before each fight, as models and bots remember things.
- **One place makes them** from their name, used by tests and trainings alike.
- **Downloaded bots join as a second player** (from Viewer, by reading the bots; none has played on our maps yet). They are finished programs that speak the
  ladder protocol, read the game themselves and step it at their own pace. So a bot is chosen before the game starts, the game has two participants, and
  nothing commands the enemies for it. What makes an opponent from its name therefore returns two parts: how it joins (nothing for scripts) and
  its call (nothing for bots).
- **Bots are untrusted:** they run beside the game in a container without network, as a user that cannot read our code, and everything they ask passes a relay
  that blocks cheats, chat and ending the game. That container gets only the files it needs, not the repository or `.env`.
- **Bots only in tests:** each game needs a second StarCraft II. Viewer measures the cost, and whether a bot also commands units of another race.
- `Game._start` in `battle.py` may be split into joining and reading the data, after Viewer's results.
- **Files** (all four points from Curriculum): the test containers get `runs/army` read-only at one fixed place, for example `/models`.
- **Hidden enemies:** a model as an opponent does not know where hidden enemies are, as ours. The records say so in `opponent_fog`, so that nobody compares
  it with a script or bot that sees everything.
- **The same model forever:** the records hold a hash of the opponent's file, as a model's folder can be overwritten.
- **An opponent that crashes or answers late** ends the fight as a "problem", never as our win.

## Who

Step 1 changes `battle.py` (Inputs) and the opponents in `army_test.py` (Curriculum); bots are Viewer's, in `red_team.py`. Step 2 is a training, so Curriculum plans it.
