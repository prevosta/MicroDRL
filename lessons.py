"""Teaches a new policy to play like a rule that is written by hand, before it learns from fights by itself."""
import numpy as np
import torch

from terrain import DIRECTIONS
from view import ATTACK_ENEMY, ATTACK_MOVE, BLOCKS, INPUTS, N_INPUTS, STEPS

RATE, BATCH, EPOCHS = 1e-3, 1024, 10
HELD_BACK = 0.1  # share of the decisions that only measure how well it learned


def kite(inputs, allowed, rng=None):
    """Shoot the weakest enemy in range, and step away from melee enemies between shots. Knows only the inputs."""
    actions = []
    for row, can in zip(inputs, allowed):
        enemies = row[BLOCKS["enemies"]].reshape(8, -1)
        there, x, y, gap, health, reach = enemies[:, [0, 3, 4, 5, 6, 9]].T
        near = (there > 0) & (reach < 0.1) & (gap < 0.2)
        cooldown = row[INPUTS.index("unit.cooldown")] * 20
        if near.any() and 0 < cooldown < 11:
            away = -(np.stack([x, y])[:, near] / np.hypot(x, y)[near] ** 2).sum(axis=1)
            score = np.where(can[STEPS : STEPS + 8], DIRECTIONS @ away, -np.inf)
            actions.append(STEPS + score.argmax())
            continue
        in_range = np.flatnonzero(can[ATTACK_ENEMY : ATTACK_ENEMY + 8] & (gap <= row[INPUTS.index("unit.range")]))
        actions.append(ATTACK_ENEMY + min(in_range, key=lambda k: health[k]) if len(in_range) else ATTACK_MOVE)
    return actions


RULES = {"kiting": kite}


def returns_of(rewards: np.ndarray, dones: np.ndarray, gamma: float) -> tuple[np.ndarray, np.ndarray]:
    """What each row still got until its fight ended, and whether that end was seen. All arrays are [step, row]."""
    returns, seen = np.zeros_like(rewards), np.zeros_like(dones)
    coming, ended = np.zeros(rewards.shape[1], rewards.dtype), np.zeros(rewards.shape[1], bool)
    for step in reversed(range(len(rewards))):
        coming = rewards[step] + gamma * np.where(dones[step], 0, coming)
        ended = ended | dones[step]
        returns[step], seen[step] = coming, ended
    return returns, seen


def record(rows, rule, fights: int, gamma: float, player=None) -> tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    """Observations of living units, what the rule does there, what the unit still got, and the share of fights won.

    rows: a SeatRows. player: chooses what is really played, the rule itself if None. Then the examples also hold
    situations that only the pupil gets into."""
    now, kept, won = rows.reset(), [], []
    while len(won) < fights:
        living = np.flatnonzero(rows.living)
        seen = now[living]
        shown = np.asarray(rule(seen[:, :N_INPUTS], seen[:, N_INPUTS:] > 0.5))
        actions = np.zeros(rows.num_envs, dtype=int)
        actions[living] = shown if player is None else player(seen)
        now, rewards, dones, infos = rows.step(actions)
        kept.append((living, seen, shown, rewards.copy(), dones.copy()))
        won += [info["won"] for info in infos if "episode" in info]
    returns, ended = returns_of(np.array([k[3] for k in kept]), np.array([k[4] for k in kept]), gamma)
    examples = []
    for step, (living, seen, shown, _, _) in enumerate(kept):
        # The rule may want a step that is blocked when all of them are. That can not be learned
        use = ended[step, living] & (seen[np.arange(len(seen)), N_INPUTS + shown] > 0.5)
        examples.append((seen[use], shown[use], returns[step, living][use]))
    return *(np.concatenate(part) for part in zip(*examples)), float(np.mean(won))


def teach(policy, observations: np.ndarray, actions: np.ndarray, returns: np.ndarray, seed: int = 0) -> dict:
    """Train the policy to pick these actions, and its value to be these returns. Says how well it does on the last
    part of the examples, which it does not learn from."""
    rng = np.random.default_rng(seed)
    known = int(len(actions) * (1 - HELD_BACK))
    data = [torch.as_tensor(a) for a in (observations, actions, returns.astype(np.float32))]
    optimizer = torch.optim.Adam(policy.parameters(), lr=RATE)  # its own: the one of PPO starts fresh
    policy.set_training_mode(True)
    for _ in range(EPOCHS):
        order = rng.permutation(known)
        for start in range(0, known, BATCH):
            seen, shown, got = (part[order[start : start + BATCH]] for part in data)
            values, chance, _ = policy.evaluate_actions(seen, shown)
            loss = -chance.mean() + 0.5 * torch.nn.functional.mse_loss(values.flatten(), got)
            optimizer.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(policy.parameters(), 0.5)
            optimizer.step()
    policy.set_training_mode(False)
    seen, shown, got = (part[known:] for part in data)
    with torch.no_grad():
        values, chance, _ = policy.evaluate_actions(seen, shown)
        first = policy.get_distribution(seen).mode()
    explained = 1 - float(((got - values.flatten()) ** 2).mean() / got.var())
    return {"examples": len(actions), "same_first_choice": round(float((first == shown).float().mean()), 3),
            "mean_probability": round(float(chance.exp().mean()), 3), "value_explained": round(explained, 3)}


def give_lessons(model, rule: str, fights: int, lessons: int, seed: int = 0) -> list[dict]:
    """The rule plays the first lesson. The pupil plays the others, and learns what the rule would have done there."""
    def pupil(seen):
        return model.predict(seen, deterministic=False)[0]

    examples, report = [], []
    for number in range(lessons):
        *new, won = record(model.get_env(), RULES[rule], fights, model.gamma, pupil if number else None)
        examples.append(new)  # in the order of play, so that whole fights are held back
        merged = [np.concatenate(part) for part in zip(*examples)]
        report.append({"lesson": number + 1, "won": round(won, 3)} | teach(model.policy, *merged, seed=seed))
        print(f"Lesson {report[-1]}", flush=True)
    return report
