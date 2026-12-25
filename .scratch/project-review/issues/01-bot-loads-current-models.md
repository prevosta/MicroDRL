# Make the ladder bot play the current models

Status: resolved

## Problem

`bot.py` refuses any model whose action count is not `micro.N_ACTIONS` (20). Every model since the new throws was trained with `--without-actions targets`, so it has 14, as `runs/terrain-comparison/all-inputs-0` shows. The bot also passes the model's action number straight to `micro.command`, while training translates it first (`self.actions[action]` in `env.py`). Removing the check alone would give wrong orders.

## What

- The bot finds out which action groups a model lacks, from its action count or from a file saved next to the model, and translates like `env.py` does. `thoughts.py` already maps counts to action sets (`ACTION_SETS`): share that, do not copy it.
- The same for hidden input groups: the README says "the ladder bot always sees everything", which is wrong for a model trained with `--without`.
- `build_zip.py` fails when the bot could not load the model it packs.

## Done when

A test builds the bot with a 14-action model and gets the same order as `env.py` for the same observation, and `bot.zip` built from the newest model plays a local game on the ladder map without falling back to attack-move.

## Answer

Done on branch `review-fixes` (d126cba, 97abae1), not yet in `main`. `player.py` translates a model's actions and hides the inputs it was trained without; the action sets are in `micro.py`. Inputs reports a full local ladder match with a 14-action model without falling back. The orchestrator read the change and ran the 28 fast tests: all pass. Models trained before this do not record hidden input groups: `build_zip.py PATH.zip --without GROUP`.
