# What should the model know about its own unit?

Label: wayfinder:grilling
Type: grilling
Status: open

## Question

Today: health, weapon cooldown, grenade ready, four wall distances. Which of these should be added?

- **Current order.** The KEEP action continues the previous order, but the model cannot see what that order is.
- **Facing.** Turning takes time before a shot.
- **Time until the next grenade**, instead of only ready or not. The API gives only ready or not, so this has to be tracked.
