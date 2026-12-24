# What should the model know about its own unit?

Label: wayfinder:grilling
Type: grilling
Status: resolved

## Question

Today: health, weapon cooldown, grenade ready, four wall distances. Which of these should be added?

- **Current order.** The KEEP action continues the previous order, but the model cannot see what that order is.
- **Facing.** Turning takes time before a shot.
- **Time until the next grenade**, instead of only ready or not. The API gives only ready or not, so this has to be tracked.

## Answer

- **Add the current order:** whether it is an attack, and for a move or throw the offset to its target. KEEP continues it.
- **Add the grenade wait:** share of the 320-frame cooldown still to go, tracked from the moment the grenade stops being ready.
- **Leave out facing:** the Reaper turns fully in 1 to 2 game frames and a decision lasts 4, so it hardly affects anything.
- Health, weapon cooldown, grenade ready and the four wall distances stay.

Decided by recommendation, at the user's request.
