"""Does a policy go to an enemy that it cannot see? Section 24 of training-proposals.md. Nobody learns. In the microdrl image, from /app:

    python -B FILE [--seed=70000] OUT MAPS EACH OPPONENT PLAYER...       a player: attack-move, a rule, or NAME for /models/NAME/model.zip. NAME+all sees the
                                                    whole map, NAME+advance goes to the mission's place while no enemy is known. EACH places of each kind, once from each side, for each of FIGHTS

Each fight is one line in OUT. A fight is stopped after a minute if none of ours has seen an enemy by then, as nothing changes any more: "never met".
Beside the result: which share of our units ever saw an enemy, and what was chosen, and with which inputs, while no enemy was known."""
import sys; sys.path[:0] = ["/app"]
import collections
import json
from pathlib import Path

import numpy as np

import battle
from army_test import FIGHTS
from lessons import RULES
from policy import ModelPolicy
from sight import Sight, visible
from terrain import DIRECTIONS
from view import ACTION_KINDS, ATTACK_ENEMY, BLOCKS, INPUTS, STEPS, View

NAMES = "20 Marine vs 20 Marine", "16 Marine vs 8 Zealot"
MINUTE = battle.TIME_LIMIT // 2
LONGEST = 120_000  # game frames in one replay: one above 4 MiB breaks the connection to the game when it is saved
# A model with the name of a rule, as stim, is written ./stim
SHOWN = [k for k, name in enumerate(INPUTS) if name.startswith("mission.")]
ENEMY = [name.split(".")[1] for name in INPUTS if name.startswith("enemies1.")]
GAP, UNSEEN = ENEMY.index("distance"), ENEMY.index("unseen")
SIGHT, WELL_INSIDE = 8.5, 7.0  # from edge to edge. Marines see 9. One who just stepped out of sight is at the edge, and not gone
AT = {name: INPUTS.index(f"mission.{name}") for name in ("path_x", "path_y", "x", "y")}


class Watched(ModelPolicy):
    """A policy that writes down what it does while it knows no enemy."""

    def reset(self):
        super().reset()
        self.chosen, self.rows, self.towards = collections.Counter(), [], []
        # Decisions of units: all, those in which all known enemies are only remembered, and those of them in which the unit itself sees the
        # place of the nearest one, so that it is empty. Then what they do there
        self.memory, self.at_empty = collections.Counter(), collections.Counter()
        self.stood, self.most = collections.Counter(), 0.0  # by unit: how often so far. The largest share of the living with 2 seconds or more

    def __call__(self, ours, theirs):
        predict = self.model.predict

        def watched(rows, **options):
            actions, state = predict(rows, **options)
            unknown = rows[:, BLOCKS["enemies"]].reshape(len(rows), 8, -1)[:, :, 0].max(axis=1) <= 0
            slots = rows[:, BLOCKS["enemies"]].reshape(len(rows), 8, -1)
            there, gap, gone = slots[:, :, 0] > 0, slots[:, :, GAP] * 10, slots[:, :, UNSEEN] > 0
            only = there.any(axis=1) & (gone | ~there).all(axis=1)
            nearest = np.where(there, gap, np.inf).min(axis=1)
            empty = only & (nearest < WELL_INSIDE)
            self.memory.update({"all": len(rows), "only remembered": int(only.sum()), "in sight": int((only & (nearest < SIGHT)).sum()), "place empty": int(empty.sum())})
            self.stood.update(u.tag for u, e in zip(ours, empty) if e)
            self.most = max(self.most, float(np.mean([self.stood[u.tag] * battle.GAME_STEP >= 2 * battle.FRAMES_PER_SECOND for u in ours])))
            for action in np.asarray(actions)[empty]:
                self.at_empty[next(kind for kind, those in ACTION_KINDS.items() if action in those)] += 1
            for row, action in zip(rows[unknown], np.asarray(actions)[unknown]):
                self.chosen[next(kind for kind, those in ACTION_KINDS.items() if action in those)] += 1
                self.rows.append(row[SHOWN])
                if STEPS <= action < ATTACK_ENEMY:
                    way = row[[AT["path_x"], AT["path_y"]]]
                    self.towards.append(float(DIRECTIONS[action - STEPS] @ way / max(np.hypot(*way), 1e-6)))
            return actions, state

        self.model.predict = watched
        try:
            return super().__call__(ours, theirs)
        finally:
            self.model.predict = predict


def player_of(game, name: str):
    if name in battle.SCRIPTS:
        return battle.SCRIPTS[name](game.types)
    name, _, how = name.partition("+")
    return Watched(game, name if name in RULES else f"/models/{name}/model.zip", fog=how != "all", advance=how == "advance")


def middle(side) -> np.ndarray:
    return np.mean([(u.pos.x, u.pos.y) for u in side], axis=0)


def shape(ours, theirs) -> dict:
    """How an army stands towards the other one: how far its units are spread along the way there and across it (standard
    deviation), and the share of them that are within 6 of an enemy, so that they can shoot."""
    at, others = (np.array([(u.pos.x, u.pos.y) for u in side]) for side in (ours, theirs))
    way = others.mean(axis=0) - at.mean(axis=0)
    way = way / max(np.hypot(*way), 1e-6)
    off = at - at.mean(axis=0)
    gaps = np.hypot(*(at[:, None] - others[None]).transpose(2, 0, 1)).min(axis=1)
    return {"deep": round(float((off @ way).std()), 2), "wide": round(float((off @ np.array([-way[1], way[0]])).std()), 2),
            "shoots": round(float((gaps <= 6).mean()), 2)}


def play(game, kinds, terrain, policy, enemy) -> dict:
    """Like Game.fight, and watches who sees whom, and if the enemy moves before anybody met."""
    policy.reset(), enemy.reset()
    first, waiting = len(game.outside), {u.tag: (u.pos.x, u.pos.y) for u in game.theirs.values()}
    start, saw, walked = float(np.hypot(*(middle(game.ours.values()) - middle(game.theirs.values())))), set(), 0.0
    met, first_shot, whole = None, {}, None
    while not game.over and (met is not None or game.frames < MINUTE):
        ours, theirs = list(game.outside.values()), list(game.theirs.values())
        for u in ours:
            if u.tag not in saw and visible([u], theirs, kinds, terrain).any():
                saw.add(u.tag)
        if saw and met is None:
            met = game.frames
        alive = [sum(battle.life(u) for u in side) for side in (ours, theirs)]
        whole = whole or alive
        for side, now, before in zip(("ours", "theirs"), alive, whole):
            if now < before and f"{side}_hurt_at" not in first_shot:
                first_shot[f"{side}_hurt_at"] = game.frames
                if "ours" not in first_shot:
                    first_shot |= {"ours": shape(ours, theirs), "theirs": shape(theirs, ours)}
        if not getattr(enemy, "awake", True):
            walked = max([walked, *(float(np.hypot(u.pos.x - waiting[u.tag][0], u.pos.y - waiting[u.tag][1])) for u in theirs)])
        game.step(policy(ours, theirs) + enemy(theirs, ours))
    result = game.result()
    if met is None:
        result["end"] = "never met"
    return {**result, "apart": start, "met": met, "saw": len(saw) / first, "enemy_walked": walked, "first_shot": first_shot}


if __name__ == "__main__":
    rest = sys.argv[1:]
    seed = int(rest.pop(0).removeprefix("--seed=")) if rest[0].startswith("--seed=") else 70000
    out, maps, each, opponent, *names = rest
    game = battle.Game()
    with open(out, "a", buffering=1) as lines:
        for map_name in maps.split(","):
            part, view = 0, None

            def begin():
                """Start the map, and again for each replay."""
                global view, enemy, players, part
                game.start(Path(f"/maps/{map_name}.SC2Map"))
                view, part = View(game.unit_data, game.start_raw), part + 1
                enemy, players = battle.SCRIPTS[opponent](game.types), {}
                for name in names:
                    try:
                        players[name] = player_of(game, name)
                    except Exception as error:  # a model from before the inputs that we have now
                        print(name, "cannot play:", repr(error)[:200], flush=True)

            def save():
                replay = f"{Path(out).stem}-{map_name}-{part}.SC2Replay"
                try:
                    game.save_replay(Path(out).with_name(replay), Path("/replay-maps"))
                except Exception as error:
                    print(f"No replay {replay}: {error}", flush=True)

            begin()
            for number, place in enumerate(p for p in game.places(int(each)) if p.kind != "base"):
                if game.frame > LONGEST:
                    save(), begin()
                for kind in NAMES:
                    fight = FIGHTS[kind]
                    for side in (1, 2):
                        for name, policy in list(players.items()):
                            game.stage(fight.ours, fight.theirs, place, side, seed + number, fight.enemy_race, fight.upgrades)
                            start = game.frame
                            try:
                                result = play(game, view.kinds, view.terrain, policy, enemy)
                            except Exception as error:
                                print(name, "stopped:", repr(error)[:300], flush=True)
                                del players[name]
                                continue
                            price = game.types.army_value
                            seen = {} if not getattr(policy, "rows", None) else {
                                "chosen": dict(policy.chosen), "towards": policy.towards and float(np.mean(policy.towards)),
                                "inputs": {INPUTS[k]: round(float(v), 3) for k, v in zip(SHOWN, np.mean(policy.rows, axis=0))}}
                            lines.write(json.dumps({
                                "player": name, "opponent": opponent, "map": map_name, "place": place.name, "side": side, "seed": seed + number,
                                "fight": kind, "part": part, "start_frame": start, "end_frame": game.frame, "ours_value": price(fight.ours),
                                "theirs_value": price(fight.theirs), "ours_value_left": price(result["ours_left"]),
                                "theirs_value_left": price(result["theirs_left"]), **result, **seen,
                                **({"memory": dict(policy.memory), "at_empty": dict(policy.at_empty), "stood": round(policy.most, 3)} if hasattr(policy, "memory") else {})}) + "\n")
            save()
    game.close()
