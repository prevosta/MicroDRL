# How should the model see live grenades?

Label: wayfinder:grilling
Type: grilling
Status: resolved
Blocked by: 02

## Question

A thrown KD8 charge is visible as its own unit (type 830) for about 6 decisions, but the model does not see it. Do we add its relative position and time to detonation, for how many grenades?

Only our own grenades count: no benchmark fight contains enemy grenades.

## Answer

The **nearest live grenade of our side**: whether there is one, its offset, and the share of its 24-frame life left. One is enough, because a Reaper's cooldown is far longer than a grenade's life.

Enemy grenades stay out, and the ladder bot no longer mistakes one for an enemy unit to attack.

Decided by recommendation, at the user's request.
