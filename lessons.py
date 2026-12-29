"""Teaches a policy to play like a rule that is written by hand, before it learns from fights by itself."""
import copy
import time
from functools import partial

import numpy as np
import torch

import offers
import skills
import trade
from missions import known_to
from terrain import DIRECTIONS
from view import ATTACK_ENEMY, ATTACK_MOVE, BLOCKS, INPUTS, N_ACTIONS, N_INPUTS, STEPS, USE

RATE, BATCH, EPOCHS = 1e-3, 1024, 10
VALUE_EPOCHS = 2  # a fight has one end, so there is less to learn from, and more would only learn it by heart
OUT = 0.95  # share of its period that a unit steps back in. Before that its shot is not out yet. 0.8 until 2026-12-27
THREAT = 2.0  # how far beyond its reach an enemy makes a unit step back
STIM_REACH = 1.0  # how far beyond its range an enemy may be when a unit uses Stimpack
HELD_BACK = 0.1  # share of the decisions that only measure how well it learned
AS_IT_WAS = -2  # what a rule says to teach what the model did before the lessons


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


def step_back(inputs, allowed, share=OUT, shoot=None):
    """Shoot the weakest enemy in range, or whom `shoot` says, and between shots step away from the enemies that reach less far. Like `kite`, for
    any unit: that one fits a Marine, as it only steps away from melee enemies, and only in the last 11 frames."""
    actions = (shoot or attack_near)(inputs, allowed)
    enemies = inputs[:, BLOCKS["enemies"]].reshape(len(inputs), 8, -1)
    there, gap, reach = (enemies[:, :, k] for k in (0, 5, 9))
    unit = {name: inputs[:, INPUTS.index(f"unit.{name}")] for name in ("cooldown", "period", "range")}
    threats = (there > 0) & (reach < unit["range"][:, None] - 0.05) & (gap < reach + THREAT / 10)
    between = (unit["cooldown"] > 0) & (unit["cooldown"] < share * unit["period"])
    away = trade.step_away(inputs, allowed, threats & between[:, None])
    return np.where(away >= 0, away, actions)


def trade_well(inputs, allowed):
    """Step back like `step_back`, but shoot whom it pays most to kill, and leave when the next hits would kill."""
    leave = trade.pull_back(inputs, allowed)
    return np.where(leave >= 0, leave, step_back(inputs, allowed, shoot=trade.shoot_best))


def step_back_with(*rules):
    """Step back like `step_back`, but use an ability where one of these rules of skills.py says so, the first before the
    others."""
    def rule(inputs, allowed):
        actions = step_back(inputs, allowed)
        for skill in reversed(rules):
            use = skill(inputs, allowed)
            actions = np.where(use >= 0, use, actions)
        return actions
    return rule


def for_tanks(rule):
    """The rule for Siege Tanks alone, no opinion, -1, on all others, so that somebody else can teach these in the same
    fight. A Tank is known by its weapon and an ability that changes its form, as Hellions with an Armory have too."""
    def play(inputs, allowed):
        tanks = (inputs[:, INPUTS.index("abilities1.changes_form")] > 0) & (inputs[:, INPUTS.index("unit.range")] > 0)
        actions = np.full(len(inputs), -1)
        if tanks.any():
            actions[tanks] = np.asarray(rule(inputs[tanks], allowed[tanks]))
        return actions
    return play


def attack_near(inputs, allowed):
    """Attack the weakest enemy in range, otherwise attack-move, and never step back. For units that have to touch their
    enemy, as SCVs do."""
    enemies = inputs[:, BLOCKS["enemies"]].reshape(len(inputs), 8, -1)
    can = allowed[:, ATTACK_ENEMY : ATTACK_ENEMY + 8] & (enemies[:, :, 5] <= inputs[:, [INPUTS.index("unit.range")]])
    weakest = np.where(can, enemies[:, :, 6], np.inf).argmin(axis=1)
    return np.where(can.any(axis=1), ATTACK_ENEMY + weakest, ATTACK_MOVE)


def aim(inputs, allowed):
    """Shoot the weakest enemy in range. Has no opinion, -1, on units that can not shoot now or have nobody in range."""
    actions = np.full(len(inputs), -1)
    loaded = inputs[:, INPUTS.index("unit.cooldown")] <= 0
    shots = np.array(kite(inputs[loaded], allowed[loaded]), dtype=int)
    actions[loaded] = np.where((shots >= ATTACK_ENEMY) & (shots < ATTACK_ENEMY + 8), shots, -1)
    return actions


def kite_with_stim(inputs, allowed):
    """Kite, but first use Stimpack as `stim` says."""
    use = stim(inputs, allowed)
    return np.where(use == USE, USE, kite(inputs, allowed))


def stim(inputs, allowed):
    """Use Stimpack when an enemy is in range or almost, if the unit has more than twice what it costs. No opinion, -1,
    on all else, so also none on leaving it."""
    column = {name: inputs[:, INPUTS.index(name)] for name in (
        "unit.range", "unit.health", "abilities1.speeds_up", "abilities1.health", "enemies1.present", "enemies1.distance",
    )}
    close = (column["enemies1.present"] > 0) & (
        column["enemies1.distance"] * 10 <= column["unit.range"] * 10 + STIM_REACH)
    healthy = column["unit.health"] * 100 > 2 * column["abilities1.health"] * 30
    use = allowed[:, USE] & (column["abilities1.speeds_up"] > 0) & close & healthy  # not allowed while it is active
    return np.where(use, USE, -1)


def no_stim(inputs, allowed):
    """Where `stim` would use it: do what the model did before the lessons. For fights in which Stimpack costs more than
    it gives, with a model that hardly uses it."""
    return np.where(stim(inputs, allowed) == USE, AS_IT_WAS, -1)


def _enemy_in_range(inputs, allowed):
    """If each unit has an enemy in range that it may attack."""
    gaps = inputs[:, BLOCKS["enemies"]].reshape(len(inputs), 8, -1)[:, :, 5]
    can = allowed[:, ATTACK_ENEMY : ATTACK_ENEMY + 8]
    return (can & (gaps <= inputs[:, [INPUTS.index("unit.range")]])).any(axis=1)


def between(inputs, allowed):
    """Kite while the weapon reloads with an enemy in range. No opinion, -1, on all else."""
    say = (inputs[:, INPUTS.index("unit.cooldown")] > 0) & _enemy_in_range(inputs, allowed)
    return _only(say, inputs, allowed)


def approach(inputs, allowed):
    """Kite with nobody in range, so attack-move unless a melee enemy is near. No opinion, -1, on all else."""
    return _only(~_enemy_in_range(inputs, allowed), inputs, allowed)


def _only(say, inputs, allowed):
    actions = np.full(len(inputs), -1)
    if say.any():
        actions[say] = kite(inputs[say], allowed[say])
    return actions


RULES = {"kiting": kite, "aim": aim, "between": between, "approach": approach, "stim": stim, "no-stim": no_stim,
         "kiting-stim": kite_with_stim, "step-back": step_back, "melee": attack_near, "trade": trade_well,
         "siege": skills.siege, "lock-on": skills.lock_on, "step-back-siege": step_back_with(skills.siege),
         "step-back-lock": step_back_with(skills.lock_on),
         "heal": skills.heal, "repair": skills.repair, "step-back-heal": step_back_with(skills.heal),
         "step-back-repair": step_back_with(skills.repair),
         "boost": skills.boost, "carry": skills.carry, "step-back-boost": step_back_with(skills.boost, skills.heal),
         "step-back-carry": step_back_with(skills.carry, skills.heal),
         "mine": skills.mine, "ghost": skills.ghost, "step-back-mine": step_back_with(skills.mine),
         "step-back-ghost": step_back_with(skills.ghost),
         "advance": skills.advance, "step-back-advance": step_back_with(skills.advance),
         "step-back-medivac": step_back_with(skills.boost, skills.carry, skills.heal),
         "raid": step_back_with(skills.raid), "raid-old": step_back_with(partial(skills.raid, far=1, share=1)),  # as first written
         "medivacs-wait": skills.let_heal,  # only where the game heals
         "tanks-siege": for_tanks(step_back_with(skills.siege)), "tanks-step-back": for_tanks(step_back)}
STAY = "stay"  # in the place of a rule: the model as it was teaches, so that a fight can be held with more weight
LIKE = "like"  # the same with another model, the one of `like`: all its decisions are learned from, not only a share


def returns_of(rewards: np.ndarray, dones: np.ndarray, gamma: float) -> tuple[np.ndarray, np.ndarray]:
    """What each row still got until its fight ended, and whether that end was seen. All arrays are [step, row]."""
    returns, seen = np.zeros_like(rewards), np.zeros_like(dones)
    coming, ended = np.zeros(rewards.shape[1], rewards.dtype), np.zeros(rewards.shape[1], bool)
    for step in reversed(range(len(rewards))):
        coming = rewards[step] + gamma * np.where(dones[step], 0, coming)
        ended = ended | dones[step]
        returns[step], seen[step] = coming, ended
    return returns, seen


def as_an_attack(observations: np.ndarray) -> np.ndarray:
    """What units on a raid would see if they were told to attack the same place, as ModelPolicy shows it to models that were
    not taught raids."""
    seen, raid, attack = observations.copy(), INPUTS.index("mission.raid"), INPUTS.index("mission.attack")
    seen[:, attack] += seen[:, raid]
    seen[:, raid] = 0
    return seen


def fights_of(dones: np.ndarray, infos: list[list[dict]], seats: int) -> np.ndarray:
    """The name of the fight of each row at each step, None if its end was not seen. infos: of each step, by row."""
    names, now = np.full(dones.shape, None, dtype=object), np.full(dones.shape[1], None, dtype=object)
    for step in reversed(range(len(dones))):
        for row in np.flatnonzero(dones[step]):
            now[row] = infos[step][row - row % seats]["fight"]  # only the first seat of a game tells
        names[step] = now
    return names


def record(
    rows, rules, fights: int, gamma: float, player=None, other=None, only=((),), like=(None, ()), raids: int | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, float, dict]:
    """Observations of living units, what to do there, the number of the rule that said so (from 1, or 0), the name of
    the fight, what the unit still got, the share of fights won, and how the raids went.

    rows: a SeatRows. player: chooses what is really played, the first rule if None. Else the examples also hold
    situations that only the pupil gets into. only: the fights in which each rule teaches. other: shows what to do in
    all other fights, and also in these when no rule has an opinion (-1). Of several rules with one, the first is taken.
    Without `other` there is one rule, for all fights. like: who shows it instead of `other`, and in which fights.

    raids: how many of them the last game plays, None if it plays fights like the others. A game rests once there are enough
    battles of its kind. On a raid it is as in its test, whoever plays: units walk to the minerals by `reach_the_raid`, and back by
    `go_back` when they are called. The first is not learned, as it is not up to the policy. The second is what everyone shows."""
    instead, there = like
    begin, wanted, kind = time.perf_counter(), [fights, raids or 0], np.zeros(rows.num_envs, int)
    if raids is not None:
        kind[-rows.seats :] = 1
        rows.set_attr("resting", False)
    now, kept, ends, needed, on_raids = rows.reset(), [], ([], []), np.array([True, True]), 0
    while True:
        still = np.array([len(e) < n for e, n in zip(ends, wanted)])
        if not still.any():
            break
        if raids is not None and (still != needed).any():
            games = [g for g in range(rows.games) if not still[kind[g * rows.seats]]]
            rows.set_attr("resting", True, indices=games)
            needed = still
        living = np.flatnonzero(rows.living & still[kind])
        on_raids += int(kind[living].sum())
        seen = now[living]
        as_it_was = other(seen) if other else None
        inputs, allowed = seen[:, :N_INPUTS], seen[:, N_INPUTS:] > 0.5
        shown = [np.asarray(rule(inputs, allowed)) if rule else as_it_was for rule in rules]
        if other:
            shown = [np.where(says == AS_IT_WAS, as_it_was, says) for says in shown]
        shown.append(as_it_was if other else shown[0])
        played = shown[0] if player is None else player(seen)
        shown.append(instead(seen) if instead else shown[-1])
        learns = np.ones(len(living), bool)
        if raids is not None:
            walks, back = skills.reach_the_raid(inputs, allowed), skills.go_back(inputs, allowed)
            shown = [np.where(back >= 0, back, says) for says in shown]
            played, learns = np.where(back >= 0, back, np.where(walks >= 0, walks, played)), walks < 0
        actions = np.zeros(rows.num_envs, dtype=int)
        actions[living] = played
        now, rewards, dones, infos = rows.step(actions)
        kept.append((living[learns], seen[learns], [says[learns] for says in shown], rewards.copy(), dones.copy(), infos))
        for row, info in enumerate(infos):
            if "episode" in info and still[kind[row]]:
                ends[kind[row]].append(info)
    minutes = (time.perf_counter() - begin) / 60  # of all games together
    dones = np.array([k[4] for k in kept])
    returns, ended = returns_of(np.array([k[3] for k in kept]), dones, gamma)
    names = fights_of(dones, [k[5] for k in kept], rows.seats) if other else np.full(dones.shape, None, dtype=object)
    by_rule = [np.isin(names, list(o)) for o in only] if other else [ended]
    elsewhere, examples = np.isin(names, list(there)), []
    for step, (living, seen, shown, *_) in enumerate(kept):
        *by_rules, shown, another = shown
        shown, taught = np.where(elsewhere[step, living], another, shown), np.zeros(len(living), int)
        for number, (where, says) in enumerate(zip(by_rule, by_rules), 1):
            now_taught = where[step, living] & (says >= 0) & (taught == 0)
            taught, shown = np.where(now_taught, number, taught), np.where(now_taught, says, shown)
        # The rule may want a step that is blocked when all of them are. That can not be learned
        use = ended[step, living] & (seen[np.arange(len(seen)), N_INPUTS + shown] > 0.5)
        for k in (0, 1) if raids is not None else (0,):
            some = use & (kind[living] == k)
            examples.append((step, k, (seen[some], shown[some], taught[some], names[step, living][some], returns[step, living][some])))
    if raids is not None:
        # The last examples of all only measure how well it learned. One kind can take longer, and they must not be all of that kind
        last = [max((step for step, of, part in examples if of == k and len(part[0])), default=0) + 1 for k in (0, 1)]
        examples.sort(key=lambda e: e[0] / last[e[1]])
    won, net = [float(info["won"]) for info in ends[0]], [info["net_value"] for info in ends[1]]
    told = {"raids": len(net), "minutes": round(minutes, 2), "decisions": on_raids, "net_value": round(float(np.mean(net)), 1), "won": round(float(np.mean([v > 0 for v in net])), 3),
            "workers_killed": round(float(np.mean([info["workers_killed"] for info in ends[1]])), 2)} if net else {}
    return *(np.concatenate(part) for part in zip(*(e[2] for e in examples))), float(np.mean(won)) if won else 0.0, told


def _train(policy, loss_of, parts: tuple, seed: int, epochs: int = EPOCHS):
    """parts: arrays with a row per example. Leaves the last ones out."""
    rng, known = np.random.default_rng(seed), _known(parts[0])
    data = [part if isinstance(part, Small) else torch.as_tensor(part) for part in parts]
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


def teach_actions(policy, observations: np.ndarray, actions: np.ndarray, seed: int = 0, taught=None, weight=1,
                  epochs: int = EPOCHS, other_weight: float = 1) -> dict:
    """Train the policy to pick these actions. taught: the number of the rule that chose each, 0 if none did: those only
    keep the policy as it was. weight: how much each decision of a rule counts, one number for all or one for each."""
    taught = np.ones(len(actions), int) if taught is None else np.asarray(taught, int)
    weights = np.atleast_1d(np.asarray(weight, float))
    counts = np.append(other_weight, weights if len(weights) > 1 else np.repeat(weights, max(taught.max(), 1)))[taught]
    counts = counts.astype(np.float32)
    _train(policy, lambda values, chance, entropy, count: -(chance * count).sum() / count.sum(),
           (observations, actions, counts), seed, epochs)
    chance, same, by = [], [], taught[_known(actions) :]
    with torch.no_grad():
        for start in range(_known(actions), len(actions), offers.CHUNK):  # to save memory
            some = slice(start, start + offers.CHUNK)
            seen, shown = torch.as_tensor(observations[some]), torch.as_tensor(actions[some])
            chance.append(policy.evaluate_actions(seen, shown)[1])
            same.append(policy.get_distribution(seen).mode() == shown)
    chance, same = torch.cat(chance), torch.cat(same).numpy()
    return {"examples": len(actions), "same_first_choice": round(float(same.mean()), 3),
            "same_where_the_rule_teaches": round(float(same[by > 0].mean()), 3) if by.any() else None,
            "same_by_rule": [round(float(same[by == n].mean()), 3) if (by == n).any() else None
                             for n in range(1, taught.max() + 1)],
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


class Small:
    """Observations that take half the memory: the inputs in 2 bytes, which is exact to 0.001 as they are all within -3 and 3,
    and the flags in 1. Whoever takes some of them gets them as the policy wants them."""

    def __init__(self, inputs: np.ndarray, flags: np.ndarray):
        self.inputs, self.flags = inputs, flags

    def __len__(self) -> int:
        return len(self.inputs)

    def __getitem__(self, some) -> torch.Tensor:
        return torch.as_tensor(np.concatenate([self.inputs[some], self.flags[some]], axis=1, dtype=np.float32))


class Kept:
    """The examples of all lessons so far, in the order of play, so that whole fights are held back. The inputs are one
    array that grows in its place: they take most of the memory, and a second copy would not fit."""

    def __init__(self):
        self.inputs, self.flags = np.zeros((0, N_INPUTS), np.float16), np.zeros((0, N_ACTIONS), bool)
        self.shown, self.taught = np.zeros(0, int), np.zeros(0, int)

    def add(self, seen, shown, taught):
        before = len(self.inputs)
        self.inputs.resize((before + len(seen), N_INPUTS), refcheck=False)
        self.inputs[before:] = seen[:, :N_INPUTS]
        self.flags = np.concatenate([self.flags, seen[:, N_INPUTS:] > 0.5])
        self.shown, self.taught = np.concatenate([self.shown, shown]), np.concatenate([self.taught, taught])

    def offered(self, abilities) -> Small:
        """The observations as a pupil with these abilities sees them. Valid until the next `add`."""
        return Small(self.inputs, offers.limit(self.inputs, self.flags.copy(), abilities))


def give_lessons(model, rule, fights: int, lessons: int, seed: int = 0, only: tuple = (), weight=1,
                 epochs: int = EPOCHS, keep: float = 1, like: tuple = (None, ()), raids: tuple = ((), 0)) -> list[dict]:
    """The rule plays the first lesson. The pupil plays the others, and learns what the rule would have done there. At
    the end the pupil plays once more, to learn what its own play earns.

    only: the names of the fights in which the rule teaches. In the others the pupil, which knows them already, learns
    to go on as it was: what it was most likely to do before the lessons. It then plays from the first lesson on.
    weight: how much a decision of the rule counts, next to one that stays as it was.
    keep: the share of the decisions that stay as they were which is learned from. They count more, so that all together
    weigh the same. This saves memory.

    like: another model, and the fights that the pupil learns to play as that one does, instead of as it did itself. They
    count as decisions that stay. A rule can teach some units there, if it has no opinion on the others.

    Rules get all abilities that the game offers. The pupil gets those that it was taught before, and from the next lesson
    on also those that a rule has used here. Their names are in model.abilities, which its file keeps.

    raids: the names of the raids that the last game plays, and how many in each lesson. A model that was not taught raids sees a
    mission to attack there, also when it shows what stays as it was. The pupil sees the raid from the second lesson on, and
    model.missions says so. There is no lesson on what a raid earns, as it has no reward yet.

    Several rules can teach, each in its own fights: then rule, only and weight are lists with one entry for each."""
    if isinstance(rule, str):
        rule, only, weight = [rule], [only], [weight]
    some, rng = any(only), np.random.default_rng(seed)
    model.policy.action_dist.distribution = None  # left from its last use, and in the way of a copy
    before = copy.deepcopy(model.policy) if some else None
    had = offers.of(model)
    model.abilities = sorted(had)
    missions = model.missions = list(known_to(model))
    on_raids, raids = raids

    def mission(seen, known):
        return seen if not on_raids or "raid" in known else as_an_attack(seen)

    def as_before(seen):
        return before.predict(offers.limit_rows(mission(seen, missions).copy(), had), deterministic=True)[0]

    def as_another(seen):
        """An older model gets only the inputs that it knows, which are the first ones."""
        known = like[0].policy.features_extractor.inputs
        seen = offers.limit_rows(mission(seen, known_to(like[0])).copy(), offers.of(like[0]))
        return like[0].predict(np.concatenate([seen[:, :known], seen[:, N_INPUTS:]], axis=1), deterministic=True)[0]

    def all_as_another(inputs, allowed):
        return as_another(np.concatenate([inputs, allowed], axis=1, dtype=np.float32))

    def pupil(seen):
        return model.predict(offers.limit_rows(mission(seen, model.missions).copy(), model.abilities), deterministic=False)[0]

    def play(player, raids=raids):
        rules = [None if r == STAY else all_as_another if r == LIKE else RULES[r] for r in rule]
        return record(model.get_env(), rules, fights, model.gamma, player, as_before if some else None, only,
                      (as_another if like[0] else None, like[1]), raids if on_raids else None)

    kept, report = Kept(), []
    for number in range(lessons):
        seen, shown, taught, names, _, won, raided = play(pupil if number or some else None)
        in_raid = np.isin(names, list(on_raids))
        if keep < 1:
            use = (taught > 0) | (rng.random(len(taught)) < keep)
            seen, shown, taught, in_raid = seen[use], shown[use], taught[use], in_raid[use]
        if on_raids:
            counts = np.append(1 / keep, weight)[taught]
            raided |= {"examples": int(in_raid.sum()), "share_of_weight": round(float(counts[in_raid].sum() / counts.sum()), 3)}
        by_rule = taught > 0
        uses = offers.used(seen[by_rule, :N_INPUTS], shown[by_rule])
        model.abilities = sorted({*model.abilities, *uses})
        model.missions = [*missions, *(kind for kind in ("raid", "retreat") if on_raids and kind not in missions)]
        kept.add(seen, shown, taught)
        del seen
        learned = teach_actions(model.policy, kept.offered(model.abilities), kept.shown, seed, kept.taught, weight, epochs,
                                1 / keep)
        report.append({"lesson": number + 1, "won": round(won, 3), "abilities": model.abilities,
                       "uses_shown": uses} | ({"on_raids": raided} if on_raids else {}) | learned)
        print(report[-1], flush=True)
    del kept  # its memory, before the last fights are recorded
    seen, shown, _, _, returns, won, _ = play(pupil, raids=0)
    report.append({"lesson": "value", "won": round(won, 3)} | teach_values(
        model.policy, offers.limit_rows(seen, model.abilities), shown, returns, seed))
    print(report[-1], flush=True)
    return report
