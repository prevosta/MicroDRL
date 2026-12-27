"""What the game tells about the enemy's units, next to the same units of ours. For models as opponents (self-play.md).
Run in the image with /maps: python .scratch/army-fights/research/enemy_side_probe.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent)); sys.path.insert(0, ".")
from sc2.ids.ability_id import AbilityId as A
from sc2.ids.unit_typeid import UnitTypeId as U
from units_probe import ATTACK, ENERGY, MOVE, Lab
from s2clientprotocol import debug_pb2

FIELDS = ("weapon_cooldown", "energy", "energy_max", "engaged_target_tag", "cargo_space_max", "attack_upgrade_level",
          "armor_upgrade_level", "is_burrowed", "cloak", "detect_range", "radar_range", "is_active", "display_type")
lab = Lab()
lab.debug(debug_pb2.DebugCommand(game_state=debug_pb2.upgrade))


def tell(name, tag):
    u = lab.unit(tag)
    print(f"  {name:7}", "orders", [(lab.names.get(o.ability_id, o.ability_id), bool(o.target_unit_tag)) for o in u.orders], "buffs", list(u.buff_ids),
          {f: round(getattr(u, f), 2) for f in FIELDS}, "offered", sorted(lab.names[a] for a in lab.offered(tag)), flush=True)


for kind, use in ((U.MARINE, A.EFFECT_STIM_MARINE), (U.SIEGETANK, A.SIEGEMODE_SIEGEMODE), (U.GHOST, None), (U.REAPER, None), (U.CYCLONE, None)):
    ours, theirs = lab.scene((kind, 1, -3, 0), (kind, 2, 3, 0)); lab.set(ours, ENERGY, 120); lab.set(theirs, ENERGY, 120)
    print(f"== {kind.name}: attacking each other", lab.order(ours, ATTACK, target=theirs), lab.order(theirs, ATTACK, target=ours))
    lab.step(4); tell("ours", ours); tell("theirs", theirs)
    print("   moving", lab.order(ours, MOVE, x=-5), lab.order(theirs, MOVE, x=5)); lab.step(2); tell("ours", ours); tell("theirs", theirs)
    if use:
        print("  ", use.name, lab.order(ours, use), lab.order(theirs, use)); lab.step(4); tell("ours", ours); tell("theirs", theirs)
ours, theirs = lab.scene((U.GHOST, 1, -3, 0), (U.GHOST, 2, 3, 0))
print("== cloaked Ghosts", lab.order(ours, A.BEHAVIOR_CLOAKON_GHOST), lab.order(theirs, A.BEHAVIOR_CLOAKON_GHOST)); lab.step(20)
for name, tag in (("ours", ours), ("theirs", theirs)): tell(name, tag) if lab.unit(tag) else print("  ", name, "not in the observation")
raw = lab.g.observation.raw_data
print("== upgrades listed for us:", len(raw.player.upgrade_ids), "; fields of the player:", [f.name for f, _ in raw.player.ListFields()])
lab.g.close()
