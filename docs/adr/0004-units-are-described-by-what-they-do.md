# Units and abilities are described by what they do

A unit sees others by their properties (cost, range, speed, damage, health) and abilities by one table that we write
ourselves (`abilities.py`), never by name. The user approved this on 2026-12-25. A new unit type or ability is then a new row,
not a new input or action, so models do not have to start over. The price is that the table must be right: the game does not
tell what an ability does, so tests measure each row in the real game, and one fails when a unit of ours has an ability
without a row.

We considered giving each unit type and ability an input of its own. That is easier to learn from, but every new one changes
the number of inputs, and a model knows nothing about types it was not trained with.
