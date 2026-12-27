"""Teaches a policy to play like a rule that is written by hand, before it learns from fights by itself."""
import copy

import numpy as np
import torch

from terrain import DIRECTIONS
from view import ATTACK_ENEMY, ATTACK_MOVE, BLOCKS, INPUTS, N_INPUTS, STEPS, USE

RATE, BATCH, EPOCHS = 1e-3, 1024, 10
VALUE_EPOCHS = 2  # a fight has one end, so there is less to learn from, and more would only learn it by heart
STIM_REACH = 1.0  # how far beyond its range an enemy may be when a unit uses Stimpack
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


def aim(inputs, allowed):
    """Shoot the weakest enemy in range. Has no opinion, -1, on units that can not shoot now or have nobody in range."""
    actions = np.full(len(inputs), -1)
    loaded = inputs[:, INPUTS.index("unit.cooldown")] <= 0
    shots = np.array(kite(inputs[loaded], allowed[loaded]), dtype=int)
    actions[loaded] = np.where((shots >= ATTACK_ENEMY) & (shots < ATTACK_ENEMY + 8), shots, -1)
    return actions


def kite_with_stim(inputs, allowed):
    """Kite, but first use Stimpack when an enemy is in range or almost, if the unit has more than twice what it costs."""
    column = {name: inputs[:, INPUTS.index(name)] for name in (
        "unit.range", "unit.health", "abilities1.speeds_up", "abilities1.health", "enemies1.present", "enemies1.distance",
    )}
    close = (column["enemies1.present"] > 0) & (
        column["enemies1.distance"] * 10 <= column["unit.range"] * 10 + STIM_REACH)
    healthy = column["unit.health"] * 100 > 2 * column["abilities1.health"] * 30
    use = allowed[:, USE] & (column["abilities1.speeds_up"] > 0) & close & healthy  # not allowed while it is active
    return np.where(use, USE, kite(inputs, allowed))


RULES = {"kiting": kite, "aim": aim, "kiting-stim": kite_with_stim}


def returns_of(rewards: np.ndarray, dones: np.ndarray, gamma: float) -> tuple[np.ndarray, np.ndarray]:
    """What each row still got until its fight ended, and whether that end was seen. All arrays are [step, row]."""
    returns, seen = np.zeros_like(rewards), np.zeros_like(dones)
    coming, ended = np.zeros(rewards.shape[1], rewards.dtype), np.zeros(rewards.shape[1], bool)
    for step in reversed(range(len(rewards))):
        coming = rewards[step] + gamma * np.where(dones[step], 0, coming)
        ended = ended | dones[step]
        returns[step], seen[step] = coming, ended
    return returns, seen


def fights_of(dones: np.ndarray, infos: list[list[dict]], seats: int) -> np.ndarray:
    """The name of the fight of each row at each step, None if its end was not seen. infos: of each step, by row."""
    names, now = np.full(dones.shape, None, dtype=object), np.full(dones.shape[1], None, dtype=object)
    for step in reversed(range(len(dones))):
        for row in np.flatnonzero(dones[step]):
            now[row] = infos[step][row - row % seats]["fight"]  # only the first seat of a game tells
        names[step] = now
    return names


def record(
    rows, rule, fights: int, gamma: float, player=None, other=None, only=(),
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, float]:
    """Observations of living units, what to do there, if the rule said so, the name of the fight, what the unit still
    got, and the share of fights won.

    rows: a SeatRows. player: chooses what is really played, the rule itself if None. Then the examples also hold
    situations that only the pupil gets into. other: shows what to do in all fights but `only`, where the rule does,
    and also there when the rule has no opinion (-1)."""
    now, kept, won = rows.reset(), [], []
    while len(won) < fights:
        living = np.flatnonzero(rows.living)
        seen = now[living]
        shown = np.asarray(rule(seen[:, :N_INPUTS], seen[:, N_INPUTS:] > 0.5))
        shown = (shown, other(seen) if other else shown)
        actions = np.zeros(rows.num_envs, dtype=int)
        actions[living] = shown[0] if player is None else player(seen)
        now, rewards, dones, infos = rows.step(actions)
        kept.append((living, seen, shown, rewards.copy(), dones.copy(), infos))
        won += [info["won"] for info in infos if "episode" in info]
    dones = np.array([k[4] for k in kept])
    returns, ended = returns_of(np.array([k[3] for k in kept]), dones, gamma)
    names = fights_of(dones, [k[5] for k in kept], rows.seats) if other else np.full(dones.shape, None, dtype=object)
    by_rule = np.isin(names, list(only)) if other else ended
    examples = []
    for step, (living, seen, shown, *_) in enumerate(kept):
        taught = by_rule[step, living] & (shown[0] >= 0)
        shown = np.where(taught, *shown)
        # The rule may want a step that is blocked when all of them are. That can not be learned
        use = ended[step, living] & (seen[np.arange(len(seen)), N_INPUTS + shown] > 0.5)
        examples.append((seen[use], shown[use], taught[use], names[step, living][use], returns[step, living][use]))
    return *(np.concatenate(part) for part in zip(*examples)), float(np.mean(won))


def _train(policy, loss_of, parts: tuple, seed: int, epochs: int = EPOCHS):
    """parts: arrays with a row per example. Leaves the last ones out."""
    rng, known = np.random.default_rng(seed), _known(parts[0])
    data = [torch.as_tensor(part) for part in parts]
    optimizer = torch.optim.Adam(policy.parameters(), lr=RATE)  # its own: the one of PPO starts fresh
    policy.set_training_mode(True)
    for _ in range(epochs):
        order = rng.permutation(known)
        for start in range(0, known, BATCH):
            loss = loss_of(*policy.evaluate_actions(*(part[order[start : start + BATCH]] for part in data[:2])),
                           data[2][order[start : start + BATCH]])
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(policy.parameters(), 0.5)
            optimizer.step()
    policy.set_training_mode(False)
    policy.zero_grad(set_to_none=True)


def _known(examples: np.ndarray) -> int:
    """How many of the examples are learned from. The others, whole fights at the end, measure how well it went."""
    return int(len(examples) * (1 - HELD_BACK))


def teach_actions(policy, observations: np.ndarray, actions: np.ndarray, seed: int = 0, taught=None, weight: float = 1,
                  epochs: int = EPOCHS) -> dict:
    """Train the policy to pick these actions. taught: which of them the rule chose. Each counts as much as `weight` of
    the others, which only keep the policy as it was."""
    taught = np.ones(len(actions), bool) if taught is None else taught
    counts = np.where(taught, weight, 1).astype(np.float32)
    _train(policy, lambda values, chance, entropy, count: -(chance * count).sum() / count.sum(),
           (observations, actions, counts), seed, epochs)
    seen, shown = (torch.as_tensor(part[_known(actions) :]) for part in (observations, actions))
    with torch.no_grad():
        chance = policy.evaluate_actions(seen, shown)[1]
        first = policy.get_distribution(seen).mode()
    same, by_rule = (first == shown).numpy(), taught[_known(actions) :]
    return {"examples": len(actions), "same_first_choice": round(float(same.mean()), 3),
            "same_where_the_rule_teaches": round(float(same[by_rule].mean()), 3) if by_rule.any() else None,
            "mean_probability": round(float(chance.exp().mean()), 3)}


def teach_values(policy, observations: np.ndarray, actions: np.ndarray, returns: np.ndarray, seed: int = 0) -> dict:
    """Train only the policy's guess of what a unit will still get. Bad guesses would spoil the first updates of PPO."""
    returns = returns.astype(np.float32)
    guess = torch.nn.functional.mse_loss
    _train(policy, lambda values, chance, entropy, got: guess(values.flatten(), got), (observations, actions, returns),
           seed, VALUE_EPOCHS)
    known = _known(actions)
    with torch.no_grad():
        values = policy.predict_values(torch.as_tensor(observations[known:])).flatten().numpy()
    missed, spread = ((returns[known:] - values) ** 2).mean(), returns[known:].var()
    return {"examples": len(actions), "value_explained": round(float(1 - missed / spread), 3),
            "value_error": round(float(missed**0.5), 3), "returns_spread": round(float(spread**0.5), 3)}


def give_lessons(model, rule: str, fights: int, lessons: int, seed: int = 0, only: tuple = (), weight: float = 1,
                 epochs: int = EPOCHS) -> list[dict]:
    """The rule plays the first lesson. The pupil plays the others, and learns what the rule would have done there. At
    the end the pupil plays once more, to learn what its own play earns.

    only: the names of the fights in which the rule teaches. In the others the pupil, which knows them already, learns
    to go on as it was: what it was most likely to do before the lessons. It then plays from the first lesson on.
    weight: how much a decision of the rule counts, next to one that stays as it was."""
    model.policy.action_dist.distribution = None  # left from its last use, and in the way of a copy
    before = copy.deepcopy(model.policy) if only else None

    def as_before(seen):
        return before.predict(seen, deterministic=True)[0]

    def pupil(seen):
        return model.predict(seen, deterministic=False)[0]

    def play(player):
        return record(model.get_env(), RULES[rule], fights, model.gamma, player, as_before if only else None, only)

    examples, report = [], []
    for number in range(lessons):
        seen, shown, taught, _, _, won = play(pupil if number or only else None)
        examples.append((seen, shown, taught))  # in the order of play, so that whole fights are held back
        merged = [np.concatenate(part) for part in zip(*examples)]
        learned = teach_actions(model.policy, *merged[:2], seed, merged[2], weight, epochs)
        report.append({"lesson": number + 1, "won": round(won, 3)} | learned)
        print(report[-1], flush=True)
    seen, shown, _, _, returns, won = play(pupil)
    report.append({"lesson": "value", "won": round(won, 3)} | teach_values(model.policy, seen, shown, returns, seed))
    print(report[-1], flush=True)
    return report
