# MicroDRL

Training a policy to control StarCraft II units in small battles, and playing it on the aiarena Micro ladder.

## Language

### Battles

**Fight**:
One training or test battle, from spawn until a side has no unit left that can kill, or time runs out. It is won when only our side still has such units.
_Avoid_: Episode, match, game (a game holds many fights)

**Round**:
One battle staged by the ladder map itself, with armies chosen by its script.
_Avoid_: Fight (for ladder battles)

**Arena**:
The flat, walled rectangle in which every **Fight** and **Round** takes place.

**Enemy group**:
The enemy units our unit faces in one **Fight**.
_Avoid_: Mix, army, group (unqualified)

**Place**:
Two spots on a real map where the armies of a **Fight** start, and the ground between them: open, a choke, a ramp, or a base, where the army at the first spot stands among its own buildings.
_Avoid_: Location, position, area

**Mirrored fight**:
A **Fight** with the same army on both sides. Equal play wins half of them.

**Fight kind**:
A named **Fight** setup: which **Enemy group** appears, and with which **Upgrades**.
_Avoid_: Fight type, scenario

**Benchmark fight**:
A **Fight kind** used to train and compare **Models**, hard enough that winning is not guaranteed.
_Avoid_: Usual fight, normal fight

**Held-out fight**:
A **Fight kind** never used in training, played only to test whether the **Policy** copes with an unfamiliar enemy.

**Test fight**:
A **Fight** played to measure a **Policy**, which learns nothing from it. It can be of any **Fight kind**.

**Raid**:
A battle against the enemy's economy: workers and buildings, usually with **Defenders**. It is judged by its **Net value** instead of won or lost.
_Avoid_: Fight (for raids), harassment, rush

**Defender**:
An enemy unit or building in a **Raid** that can fight back.
_Avoid_: Guard, enemy group (for raids)

**Net value**:
What a **Raid** was worth: the economic damage done, minus the cost of our units lost. Never attacking is worth 0.
_Avoid_: Score, economic damage (which is only the first half)

**Wall**:
Ground that our unit cannot cross.

### Playing

**Policy**:
Anything that picks an **Action** at every **Decision**: a **Model**, or a simple rule such as always attacking.
_Avoid_: Agent, AI

**Model**:
A **Policy** learned in a **Run**, which can be saved and loaded.
_Avoid_: Network, brain

**Decision**:
One moment at which the **Policy** reads an **Observation** and picks an **Action**. The length of a training is counted in these.
_Avoid_: Step, tick

**Observation**:
Everything the **Policy** is told about the battle at one **Decision**.
_Avoid_: State, features

**Input**:
One number in the **Observation**.
_Avoid_: Feature

**Enemy slot**:
A fixed place in the **Observation** that describes one enemy, or is marked empty.

**Ally**:
Another living unit on our side, of any type.
_Avoid_: Friend, teammate

**Ally slot**:
A fixed place in the **Observation** that describes one **Ally**, or is marked empty.

**Danger**:
Something on the ground that hurts whoever stands in its circle, now or soon, such as a storm.
_Avoid_: Effect, hazard

**Input group**:
**Inputs** that are hidden together to measure what they are worth.
_Avoid_: Group (unqualified)

**Action**:
One of the fixed choices the **Policy** has at a **Decision**.
_Avoid_: Command, move (for actions in general)

**Blocked action**:
An **Action** that is impossible at this **Decision**, so the **Policy** cannot pick it.
_Avoid_: Masked, illegal, invalid

**Action group**:
**Actions** that are left out together to measure what they are worth.
_Avoid_: Group (unqualified)

**Order**:
What a unit is currently carrying out in the game. Most **Actions** give our unit a new one; keeping lets the current one continue.
_Avoid_: Action (for what the unit is doing)

**Mission**:
What one of our units is told to do, and where, such as attacking or defending a place. Units of a group usually share it. Each unit decides for itself how.
_Avoid_: Order (which is what one unit is carrying out), command, objective

**Commander**:
Whatever gives the **Missions**: a script, or later a **Model**.
_Avoid_: Strategic layer, brain

**Reload**:
The estimated time until an enemy can hit us again. The game hides the real value.
_Avoid_: Cooldown (which is known, and only for our own unit)

### Training

**Run**:
One training from start to finish, with the **Model** and results it leaves behind.
_Avoid_: Experiment, session

**Curriculum**:
A way of training in which **Fights** get harder as the **Policy** succeeds in them.

**Track**:
A line of **Levels** in the **Curriculum** that advances separately from the others. It is open once its **Levels** can be played.
_Avoid_: Path, branch, unlocked (say open)

**Level**:
One **Fight kind** in a **Track**. It is slightly harder than the one before it.
_Avoid_: Step, stage

**Mastered**:
Said of a **Level** whose latest **Fights** were won often enough for its **Track** to move on.
_Avoid_: Beaten, passed

**Upgrade**:
An improvement from the game's research that one side has during a **Fight**, for all its units that it concerns.
_Avoid_: Research, ability
