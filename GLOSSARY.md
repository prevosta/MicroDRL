# MicroDRL

Training a policy to control StarCraft II units in small battles, and playing it on the aiarena Micro ladder.

## Language

**Fight**:
One training battle, from spawn until a side is dead or time runs out.
_Avoid_: Episode, match

**Round**:
One battle staged by the ladder map itself, with armies chosen by its script.
_Avoid_: Fight (for ladder battles)

**Observation**:
Everything the policy is told about the battle at one **Decision**.
_Avoid_: State, features

**Decision**:
One moment at which the policy reads an **Observation** and picks an action.
_Avoid_: Step, tick

**Enemy slot**:
A fixed place in the **Observation** that describes one enemy, or is marked empty.

**Benchmark fight**:
A **Fight** setup used to compare **Observations**, hard enough that winning is not guaranteed.

**Held-out fight**:
A **Fight** setup never used in training, played only to test whether the policy copes with an unfamiliar enemy.
