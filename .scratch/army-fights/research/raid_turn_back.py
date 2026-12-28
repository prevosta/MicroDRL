"""How well can a raid go that is better left alone? Trains nothing, and is no version of the rule. ../raids.md.

    python raid_turn_back.py OUT     in the container, from /app: Persephone, seeds 2000 to 2002, as raid_returns.py

sight: all walk to the mineral line, and from the first defender that any of them sees all walk back to where they started, for good.
worth: the rule `raid`, until the defenders that ours have seen are together worth more than ours that live. Then the same."""
import json
import math
import sys
from pathlib import Path

sys.path[:0] = ["/app"]
import battle  # noqa: E402
from policy import ModelPolicy  # noqa: E402
from raid_test import RAIDS  # noqa: E402
from raids import Defence, RaidGame, starts_of  # noqa: E402
from sc2.ids.ability_id import AbilityId  # noqa: E402
from sc2.position import Point2  # noqa: E402
from view import WORKERS  # noqa: E402

game = RaidGame()
game.start(Path("/maps/PersephoneAIE_v4.SC2Map"), seed=2000, second=Defence(True), hidden_map=True)
rule = ModelPolicy(game, "raid", fog=True)


class TurnsBack:
    def __init__(self, by):
        self.by = by

    def reset(self):
        rule.reset()
        self.known, self.turned, self.nearest = {}, None, None

    def __call__(self, ours, theirs):
        for u in game.units:
            kind = rule.view.kinds[u.unit_type]
            if u.alliance == battle.ENEMY and u.display_type == 1 and u.unit_type not in WORKERS and kind.weapons:
                self.known[u.tag] = kind.cost
                gap = min(math.dist((u.pos.x, u.pos.y), (o.pos.x, o.pos.y)) for o in ours)
                self.nearest = gap if self.nearest is None else self.nearest
        self.known = {t: c for t, c in self.known.items() if t not in game.dead}
        worth = sum(rule.view.kinds[u.unit_type].cost for u in ours)
        if self.turned is None and (self.known if self.by == "sight" else sum(self.known.values()) > worth):
            self.turned = game.frames
        orders = rule(ours, theirs)
        go = lambda spot: [battle._order(u, AbilityId.MOVE_MOVE, Point2(spot)) for u in ours]
        if self.turned is not None:
            return go(self.home)
        return go(game.base.line) if self.by == "sight" else orders


bases = game.bases(4)
with open(sys.argv[1], "w", buffering=1) as lines:
    for seed in (2000, 2001, 2002):
        for number, base in enumerate(bases):
            for kind in ("not-reapers", "not-hellions", "reapers-queen", "hellions-stalkers"):
                raid = RAIDS[kind].sized(1)
                for way, jumps, start in starts_of(raid, base, number, seed):
                    for by in ("sight", "worth") if kind.startswith("not") else ("worth",):
                        player = TurnsBack(by)
                        player.home = start.spot
                        game.stage_raid(raid, base, start, seed, "raid")
                        result = game.fight(player)
                        lines.write(json.dumps({"by": by, "raid": kind, "way": way, "jump": jumps, "base": base.place.name, "seed": seed,
                                                "turned": player.turned, "gap": player.nearest, **result}) + "\n")
game.close()
