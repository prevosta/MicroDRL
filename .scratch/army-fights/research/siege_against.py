"""Where is siege mode wrong? Enemies from the side, with air units, with a long reach, or upon us at once. Hidden map, against a
second player. training-proposals.md, section 20.

    python siege_against.py OUT SEED EACH MAP,MAP... NUMBER:FACTOR...     in the container, from /app. It runs two games
    --players=NAME,NAME... before OUT: others of OURS than the first two. "/m/NAME.zip" is a model, which goes to the enemy as `advance`
    does. "/m/NAME.zip+RULE": it commands all units but the Tanks, and RULE of OURS these. There may be more parts, see
    `player`: "infantry:NAME", or one for MEDIVACS: "heal", or with the game healing by itself "automatic", they attack-move, or "follow", they stay behind the others, or "wait", the same, but
    they stand still while somebody near is hurt. The game also
    heals for a model that was not taught to

A replay of each fight on each map is saved next to OUT if /replay-maps is there."""
import functools
import json
import math
import sys
from pathlib import Path

sys.path[:0] = ["/app", "/app/.scratch/army-fights/research"]
import battle  # noqa: E402
import lessons  # noqa: E402
import numpy as np  # noqa: E402
import offers  # noqa: E402
import skills  # noqa: E402
import trade  # noqa: E402
from policy import ModelPolicy  # noqa: E402
from second import ModelPlayer  # noqa: E402
from skills_measure import TANKS, sized, text  # noqa: E402
from view import ATTACK_PLACE, INPUTS, KEEP, USE  # noqa: E402

FEW = {"Marine": 4, "SiegeTank": 3}
THREE = {"Marine": 10, "Marauder": 3, "SiegeTank": 2, "Medivac": 2}
LARGE = {"Marine": 20, "Marauder": 6, "SiegeTank": 3, "Medivac": 4}
BIO, OURS_HAVE = {"Marine": 12, "Marauder": 4, "Medivac": 2}, ("Stimpack", "Combat Shield")  # as players have them with Medivacs
# Ours, theirs before they are sized, their race, their upgrades, if half of them come from the side
FIGHTS = [
    (TANKS, {"Zealot": 7, "Stalker": 6}, "Protoss", (), True),
    (TANKS, {"Zergling": 40}, "Zerg", ("Zergling speed",), True),
    (TANKS, {"Marine": 26}, "Terran", (), True),
    (TANKS, {"Marine": 12, "Banshee": 3}, "Terran", (), False),
    (TANKS, {"Zergling": 20, "Mutalisk": 6}, "Zerg", (), False),
    (TANKS, {"Zealot": 6, "VoidRay": 3}, "Protoss", (), False),
    (TANKS, {"Zealot": 5, "Tempest": 2}, "Protoss", (), False),
    (TANKS, {"Zealot": 10}, "Protoss", ("Charge",), False),
    (FEW, {"Zealot": 7}, "Protoss", ("Charge",), False),
    # From here on for the changed rule: 9 to 12 as in siege_hidden.py, 13 to 15 never seen before it was changed
    (TANKS, {"Zealot": 13}, "Protoss", (), False),
    (TANKS, {"Roach": 12, "Ravager": 2}, "Zerg", (), False),
    (TANKS, {"Zergling": 32, "Baneling": 11}, "Zerg", (), False),
    (TANKS, {"Marine": 14, "SiegeTank": 4}, "Terran", (), False),
    (TANKS, {"Adept": 9}, "Protoss", (), False),
    (TANKS, {"Zealot": 4, "Immortal": 3}, "Protoss", (), False),
    (TANKS, {"Marauder": 6, "HellionTank": 5}, "Terran", (), True),
    (TANKS, {"Zergling": 34}, "Zerg", ("Zergling speed",), False),  # as the second, but from the front, so that lessons can stage it
    # 17 to 23: with Medivacs, section 21. Ours have OURS_HAVE there
    (BIO, {"Roach": 14}, "Zerg", (), False),
    (BIO, {"Marine": 16, "Marauder": 6}, "Terran", ("Stimpack", "Combat Shield"), False),
    (BIO, {"Zealot": 7, "Stalker": 5}, "Protoss", ("Charge",), False),
    (BIO, {"Zergling": 26, "Baneling": 9}, "Zerg", ("Zergling speed",), False),
    (BIO, {"Immortal": 5}, "Protoss", (), False),
    (BIO, {"Zealot": 6, "Colossus": 2}, "Protoss", ("Charge",), False),
    (TANKS | {"Medivac": 2}, {"Roach": 14, "Ravager": 3}, "Zerg", (), False),
    # 23 to 31: mixed armies, section 21. No lesson has 25, 28 and all after it
    (TANKS | {"Medivac": 2}, {"Marine": 14, "SiegeTank": 3, "Medivac": 2}, "Terran", ("Stimpack", "Combat Shield"), False),
    (TANKS | {"Medivac": 2}, {"Zergling": 32, "Baneling": 11}, "Zerg", ("Zergling speed",), False),
    (BIO, {"Zealot": 6, "Stalker": 4, "Colossus": 1}, "Protoss", ("Charge",), False),
    (BIO, {"Zergling": 24, "Queen": 3}, "Zerg", ("Zergling speed",), False),
    (BIO, {"Zealot": 6, "Stalker": 4, "Immortal": 1}, "Protoss", ("Charge",), False),
    (THREE, {"Stalker": 8, "Colossus": 1}, "Protoss", (), False),
    (THREE, {"Zergling": 30, "Baneling": 10}, "Zerg", ("Zergling speed",), False),
    (LARGE, {"Zealot": 10, "Stalker": 8, "Immortal": 2, "Colossus": 2}, "Protoss", ("Charge",), False),
]
uses, theirs_now, side_of = 0, None, None
place_units = battle.spots


def from_the_side(ground, ours, enemy):
    """As far from us as the enemy, as near to a right angle as possible, with free ground straight to us. None if there is none."""
    away = np.subtract(enemy, ours)
    for scale in (1, 0.85, 0.7):
        for turn in (90, -90, 75, -75, 105, -105, 60, -60, 120, -120):
            a = math.radians(turn)
            there = scale * np.array([away[0] * math.cos(a) - away[1] * math.sin(a), away[0] * math.sin(a) + away[1] * math.cos(a)])
            way = np.add(ours, np.linspace(0, 1, 40)[:, None] * there)
            cells = way.astype(int)
            if (cells < 0).any() or (cells >= np.array(ground.room.shape)[::-1]).any():
                continue
            room = ground.room[cells[:, 1], cells[:, 0]]
            if room.min() >= 1.5 and room[-1] >= 3:
                return tuple(float(v) for v in way[-1])
    return None


def spots(army, middle, rng):
    if army is not theirs_now or side_of is None:
        return place_units(army, middle, rng)
    half = {name: count // 2 for name, count in army.items()}
    rest = {name: count - half[name] for name, count in army.items()}
    return place_units(rest, middle, rng) + place_units(half, side_of, rng)


battle.spots = spots


def counted(rule):
    def play(inputs, allowed):
        global uses
        actions = rule(inputs, allowed)
        uses += int((actions >= USE).sum())
        return actions
    return play


def melee(inputs, allowed):
    go = skills.advance(inputs, allowed)
    actions = np.where(go >= 0, go, lessons.attack_near(inputs, allowed))
    return np.where(skills._is_medivac(inputs), ATTACK_PLACE, actions)


def siege_if(**options):
    return lessons.step_back_with(functools.partial(skills.siege, **options), skills.advance)


OURS = {
    "step-back-advance": lessons.step_back_with(skills.advance), "step-back-siege-advance": siege_if(), "siege many": siege_if(many=6),
    "siege time": siege_if(time=2.5), "siege many time": siege_if(many=6, time=2.5), "attack-move": melee,
}


def attack_move(inputs, allowed):
    """`allowed` forbids it to units without a weapon, but the game takes the order, and heals on the way."""
    return np.full(len(inputs), ATTACK_PLACE)


def follow(inputs, allowed):
    """Stay behind the group, or keep still there, so that the game can heal. Leave as in the rule `heal`."""
    leave = trade.step_away(inputs, allowed, skills._in_danger(inputs))
    return np.where(leave >= 0, leave, skills._stay_behind(inputs, allowed))


def wait(inputs, allowed):
    """Exactly the rule `heal`, but whom it would treat is left to the game: it stands still, as a step would end the healing."""
    actions = skills.heal(inputs, allowed)
    return np.where(actions >= USE, KEEP, actions)


MEDIVACS = {"heal": skills.heal, "automatic": attack_move, "follow": follow, "wait": wait}
BY_THE_GAME = "automatic", "follow", "wait"  # who leaves healing to it


def model(path: str):
    """A model in the place of a rule. It is offered only what it was taught."""
    from stable_baselines3 import PPO

    model = PPO.load(path, device="cpu")
    known, taught = model.policy.features_extractor.inputs, offers.of(model, Path(path))

    def play(inputs, allowed):
        offered = offers.limit(inputs, allowed.copy(), taught)
        rows = np.concatenate([inputs[:, :known], offered], axis=1).astype(np.float32)
        actions, go = model.predict(rows, deterministic=True)[0], skills.advance(inputs, allowed)
        return np.where(go >= 0, go, actions)
    return play


def player(name: str):
    """NAME+PART+PART...: who commands all, and then who commands a part of the army instead. NAME is a model's file or one of OURS. A PART
    is one of MEDIVACS for these, "infantry:NAME" for all but Tanks and Medivacs, or one of OURS for the Tanks."""
    def one(name):
        return OURS[name] if name in OURS else model(name)

    first, *parts = name.split("+")
    everybody, instead = one(first), []
    for part in parts:
        kind, _, who = part.rpartition(":")
        instead.append(("Medivacs", MEDIVACS[part]) if part in MEDIVACS else (kind or "Tanks", one(who)))

    def play(inputs, allowed):
        medivacs = skills._is_medivac(inputs)
        tanks = (inputs[:, INPUTS.index("abilities1.changes_form")] > 0) & (inputs[:, INPUTS.index("unit.range")] > 0)
        units = {"Medivacs": medivacs, "Tanks": tanks, "infantry": ~medivacs & ~tanks}
        actions = np.asarray(everybody(inputs, allowed))
        for kind, rule in instead:
            actions = np.where(units[kind], rule(inputs, allowed), actions)
        return actions
    return play


class Enemy(ModelPlayer):
    """Attack-moves. If he has Medivacs, the game heals for him, as for anybody who attack-moves."""

    async def begin(self, game):
        await super().begin(game)
        self.policy.view.left |= {"Heal"}


if __name__ == "__main__":
    names = sys.argv.pop(1)[10:].split(",") if sys.argv[1].startswith("--players=") else list(OURS)[:2]
    out, seed, each, maps, *fights = sys.argv[1:]
    seed = int(seed)
    lessons.RULES.update({name: counted(player(name)) for name in names} | {"melee-advance": melee})
    game = battle.Game()
    with open(out, "a", buffering=1) as lines:
        for fight in fights:  # the enemy's race is fixed when a game starts
            number, factor = fight.split(":")
            ours, enemy, race, theirs_have, flank = FIGHTS[int(number)]
            theirs_now = theirs = sized(enemy, float(factor))
            for map_name in maps.split(","):
                replay = f"{Path(out).stem}-{number}-{map_name}.SC2Replay" if Path("/replay-maps").is_dir() else None
                try:
                    game.start(Path(f"/maps/{map_name}.SC2Map"), race, second=Enemy("melee-advance"), hidden_map=True)
                    value = game.types.army_value
                    players = {name: ModelPolicy(game, name, fog=True) for name in names}
                    for name, policy in players.items():
                        if "heal" not in name.split("+"):  # the game heals, as with a model that can not
                            policy.view.left |= {"Heal"}
                    for n, place in enumerate(p for p in game.places(int(each)) if p.kind != "base"):
                        for side in (1, 2):
                            us, them = place.ends if side == 1 else place.ends[::-1]
                            side_of = from_the_side(game.ground, us, them) if flank else None
                            if flank and side_of is None:
                                print(map_name, fight, place.name, side, "no room at the side", flush=True)
                                continue
                            for name, policy in players.items():
                                game.stage(ours, theirs, place, side, seed + n, race, upgrades=(OURS_HAVE if "Medivac" in ours else (), theirs_have))
                                uses, start = 0, game.frame
                                result = game.fight(policy)
                                lines.write(json.dumps({
                                    "number": int(number), "factor": float(factor), "fight": f"{text(ours)} vs {text(theirs)}", "player": name,
                                    "flank": side_of, "upgrades": theirs_have, "map": map_name, "place": place.name, "side": side,
                                    "seed": seed + n, "replay": replay, "uses": uses, "start_frame": start, "end_frame": game.frame,
                                    "ours_value": value(ours), "theirs_value": value(theirs), "ours_value_left": value(result["ours_left"]),
                                    "theirs_value_left": value(result["theirs_left"]), **result}) + "\n")
                    if replay:
                        try:
                            game.save_replay(Path(out).with_name(replay), Path("/replay-maps"))
                        except Exception as error:  # the results are safe
                            print(f"No replay {replay}: {error}", flush=True)
                    print(map_name, fight, "done", flush=True)
                except Exception as error:
                    print(json.dumps({"fight": fight, "map": map_name, "stopped": repr(error)[:300]}), flush=True)
                    game.close()
                    game = battle.Game()
    game.close()
