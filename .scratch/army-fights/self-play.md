# Fighting against ourselves

Status: planned, nothing built. The user approved both steps, in this order, on 2026-12-27.

Our training enemies are scripts, and most attack-move. A policy can learn their habits and still lose to an enemy that kites, focuses fire,
retreats or sieges.

## Step 1: a frozen policy as an opponent in tests only

**When:** after the Siege Tank can change form.

**What it answers:** how our best model does against an enemy that kites, and so whether there is a weakness for training to fix.

To settle first, with a probe:

- One client commands both armies already (`debug_control_enemy` in `battle.py`), so orders are no problem.
- `view.py` builds inputs only for units with our alliance. It needs to work from the other side: whose units are ours, the mission, buildings, dangers on
  the ground and hidden units.
- Whether the game tells us the enemy's orders, cooldowns and energy, and which abilities its units are offered. Without these the enemy's policy would
  see less than it was trained with, and the test would flatter us.
- What it costs in speed.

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

## Who

Step 1 changes `view.py` and `battle.py` (Inputs) and the opponents in `army_test.py` (Curriculum). Step 2 is a training, so Curriculum plans it.
