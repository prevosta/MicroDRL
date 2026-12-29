# A frozen base with specialists, a design

Written on 2026-12-29 by Inputs, on request of Orchestrator. **Nothing of it is built.** It counts only if the test in [training-proposals.md](training-proposals.md) succeeds, in which `army/solo-10` plays the Medivacs and `army/solo-9` all others.

**In short:** `army/solo-9` never learns again. A specialist is a copy of it that learns one thing and commands only the units for which it was made. So a lesson cannot harm what we have, the raid lesson needs none of the 45 old fights, and the cost is small. What we give up is one policy for all units.

## Who commands a unit

By mission and kind of unit, both. A list is read from the top, and the first line that fits the unit counts:

| Mission | Kinds | Commanded by |
|---|---|---|
| raid, retreat | Reaper, Hellion | the raid specialist |
| raid, retreat | all others | the rule `raid`, as the bot does now |
| any | Medivac | a Medivac specialist, if there is one |
| any | the kinds that the base was taught | the base |
| any | all others | attack-move, as the bot does now |

- It is asked anew at every decision, as a unit can get another mission. A model has no memory, so a change needs nothing.
- The order to go back and the walk to the minerals stay with the switches, whoever commands.
- A specialist is only for units and missions that were in its lessons. Marines on a raid stay with the rule until they were taught.

## The file

One zip with the models as they are now, and a `team.json` with the list above. So `--policy` and the bot still take one file. Each model keeps its own abilities, missions and number of inputs, and is offered only its own abilities. **A zip without `team.json` is an old single model,** which is a team of one, and plays exactly as today. Results name the team, and `team.json` holds the checksum of each model.

*One thing to watch:* whether the game heals by itself is set for all units at once. Only Medivacs heal, so it follows the model that commands them.

## Lessons

- **Only units that the specialist commands learn.** All others are played by the frozen base and are not kept as examples.
- **The raid specialist needs no ordinary fight at all.** It never commands a unit without a raid, so nothing of the old fights can be lost, and there is no 20% limit either. It learns from the three raids, and Hellions against Stalkers is held.
- *By the probe:* 400 raids take at most about 33 minutes, and their 0.23 million decisions about 0.25 GB. The two ordinary games are gone. **To be measured first:** the lowest free memory and raids per minute with the raid game alone. A second raid game beside it would need other ports, which are fixed today.
- *A Medivac specialist* needs only the fights with Medivacs, as the others are played by the base.
- **Tests get shorter too.** A team with a raid specialist gives the same orders as `army/solo-9` in every fight without a raid. One fast test shows that, instead of playing all old fights again. Raids are tested as planned. With a Medivac specialist, all fights with Medivacs have to be played, as the others then meet other situations.

## What it costs

| | One model | Up to four |
|---|---|---|
| Time of the networks for a decision of 30 units, estimated | 0.6 ms | at most 2.5 ms, less as each gets only its own units |
| Memory of the networks | 1.5 MB | 6 MB |
| Size in the bot's zip, of 50 MB | 1.5 MB | 6 MB |

The time comes from multiplying matrices of the same size, not from the models themselves, so it has to be measured with a team. Beside it, working out what the units see takes 2 to 3 ms and the game's own step 6 to 11 ms (`docs/facts.md`), however many models there are.

## What speaks against it

- **What one specialist learns, the others do not.** Better raiding does not make Reapers better in a fight, and a weakness of the base stays until a specialist takes over.
- Each pair of mission and kind that nobody planned falls to the base, the rule or attack-move. The list must be tested as a whole.
- Units of two models never learned together. The base knows only partners that play like itself.
- The user wanted one policy for all units. That would then be given up, at least for raids.

## To build, if the test succeeds

1. The team file and the list, in `policy.py` and `ladder_bot.py`, with the test that a team of one plays as before.
2. Lessons in which only the specialist's units learn, and that can do without ordinary fights: `lessons.py`, `train.py`, together with Curriculum.
3. The probe again with the raid game alone, then the trial, then the lesson.
