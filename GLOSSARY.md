# MicroDRL

Training a policy to control StarCraft II units in small battles, and playing it on the aiarena Micro ladder.

## Language

### Battles

**Fight**:
One training or test battle, from spawn until a side is dead, neither side has dealt damage for a while, or time runs out. It is won when every enemy is dead and our unit is alive.
_Avoid_: Episode, match, game (a game holds many fights)

**Round**:
One battle staged by the ladder map itself, with armies chosen by its script.
_Avoid_: Fight (for ladder battles)

**Arena**:
The flat, walled rectangle in which every **Fight**, **Raid** and **Round** takes place.

**Enemy group**:
The enemy units our unit faces in one **Fight**.
_Avoid_: Mix, army, group (unqualified)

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
A timed attack by our unit on the workers of a defended mineral line. It ends when time runs out, our unit is dead or no worker is left, and is judged by its **Net value** instead of won or lost.
_Avoid_: Fight (for raids), harassment, rush

**Defender**:
An enemy unit in a **Raid** that is not a worker. Some are there from the start, others arrive during the raid.
_Avoid_: Guard, enemy group (for raids)

**Net value**:
What a **Raid** was worth, in workers: those killed, minus 3 if our unit died. Never attacking is worth 0.
_Avoid_: Score, economic damage

**Wall**:
Ground that our unit cannot cross.

**Cliff**:
Ground that walking units cannot cross. Our unit jumps some of them, which are then no **Wall** to it.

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

**Input group**:
**Inputs** that are hidden together to measure what they are worth.
_Avoid_: Group (unqualified)

**Action**:
One of the fixed choices the **Policy** has at a **Decision**.
_Avoid_: Command, move (for actions in general)

**Action group**:
**Actions** that are left out together to measure what they are worth.
_Avoid_: Group (unqualified)

**Order**:
What a unit is currently carrying out in the game. Most **Actions** give our unit a new one; keeping lets the current one continue.
_Avoid_: Action (for what the unit is doing)

**Throw**:
An **Action** that sends a grenade to a spot: at an enemy, ahead of it, or at our own feet.

**Reload**:
The estimated time until an enemy can hit us again. The game hides the real value.
_Avoid_: Cooldown (which is known, and only for our own unit)

### Training

**Run**:
One training from start to finish, with the **Model** and results it leaves behind.
_Avoid_: Experiment, session

**Curriculum**:
A way of training in which **Fights** and **Raids** get harder as the **Policy** succeeds in them.

**Track**:
A line of **Levels** in the **Curriculum** that advances separately from the others. It is open once its **Levels** can be played.
_Avoid_: Path, branch, unlocked (say open)

**Level**:
One **Fight kind**, or one **Raid** with a given defense, in a **Track**. It is slightly harder than the one before it.
_Avoid_: Step, stage

**Mastered**:
Said of a **Level** whose latest **Fights** were won, or **Raids** reached their **Raid goal**, often enough for its **Track** to move on.
_Avoid_: Beaten, passed

**Raid goal**:
The **Net value** from which a **Raid** counts as a success in the **Curriculum**.
_Avoid_: Won (for raids)

**Upgrade**:
An improvement from the game's research that all enemies of a type have during a **Fight**.
_Avoid_: Research, ability
