# One policy commands each unit, and all units share it

Every unit gets its own inputs and picks its own action, with the same network. The user approved this on 2026-12-25. A
model then works for any number and mix of units, and one fight of 10 Marines gives the experience of 10 units. The price
is that nobody commands the army as a whole: units act together only through what they see of each other, and through
half of the reward, which is the army's. The other half is what the unit did itself.

Every unit has a seat, a row of its own for the learning algorithm (`seats.py`). A dead unit's seat is empty and nothing
is learned from it.

We considered one policy that commands the whole army at once. Its number of actions grows with the army, and it would
have to be trained again for each army size.

In training the whole map is visible, so that the reward can count damage to every enemy. A policy trained like this has
never lost sight of an enemy, as it will in a real game.
