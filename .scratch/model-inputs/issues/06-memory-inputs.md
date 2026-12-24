# Which remembered numbers do we add?

Label: wayfinder:grilling
Type: grilling
Status: resolved
Blocked by: 01

## Question

Agreed: a few explicit derived numbers, no frame stacking or recurrent network. Which ones?

Candidates: enemy velocity, whether an enemy is closing in, and time since it last hit us (a stand-in for its hidden weapon cooldown). With several enemies, a loss of health does not say who dealt it.

Also settle what the values are on the first frame and when a unit first appears, and how training and the ladder bot share the tracking code.

## Answer

Per enemy:

- **Velocity**, measured from its last position. Closing in follows from velocity and offset, so it gets no input of its own.
- **Reload**, the estimated time until it can hit us again. When we lose health, the nearest enemies that were in reach and ready are blamed, until their damage covers the loss.

Everything is 0 when a unit first appears. The `Observer` class in `micro.py` does the tracking, for training and the ladder bot alike. Checked on the ladder map: all 348 health losses in two games were blamed on an enemy.

Decided by recommendation, at the user's request.
