"""The table of abilities: one row for each, whoever has it. The game does not tell what an ability does, so we do.

Times are in game frames, 16 a second. How each value was checked is in docs/facts.md, "Abilities".
"""
from dataclasses import dataclass

from s2clientprotocol.data_pb2 import Biological, Mechanical
from sc2.ids.ability_id import AbilityId as A
from sc2.ids.buff_id import BuffId
from sc2.ids.effect_id import EffectId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.ids.upgrade_id import UpgradeId


@dataclass(frozen=True)
class Ability:
    name: str
    users: tuple[int, ...]  # unit types
    order: int | None = None  # what the game calls it. None if units never get an order for it
    upgrade: int | None = None  # that has to be researched first
    aims: frozenset[str] = frozenset()  # any of "self", "enemy", "ally" and "spot"
    range: float = 0.0
    radius: float = 0.0
    damage: float = 0.0  # all of it, to a unit that stays, without the bonus
    light: float = 0.0  # the bonus against light units
    shields: float = 0.0  # that it takes only from shields. Apart, as `damage` shows on the enemies that have the ability
    health: float = 0.0  # what it costs
    energy: float = 0.0
    cooldown: int = 0
    delay: int = 0  # from when it can be seen until it hits
    duration: int = 0
    buff: int | None = None  # that it leaves on the unit
    effect: int | None = None  # how it shows on the ground
    thrown: int | None = None  # the unit type that lies on the ground until it hits
    hurts_friends: bool = False
    heals: bool = False
    works_on: frozenset[int] = frozenset()  # attributes, of which its target needs one. Empty: any
    comes: bool = False  # the unit goes to its target by itself, so any distance will do
    alone: bool = False  # the game refuses it on a target that another unit already uses it on
    drops: int | None = None  # it takes allies in, and with this order the unit lets them all out where it is
    by_itself: bool = False  # the game uses it by itself until that is switched off. It can only be toggled, not set
    speeds_up: bool = False
    changes_form: bool = False  # then range, radius and damage are of the weapon it leads to, and duration is of the change
    on_target: bool = False  # `buff` is on the enemy it was used on, not on the unit


ABILITIES = (
    Ability(
        "Stimpack (Marine)", (U.MARINE.value,), A.EFFECT_STIM_MARINE.value, UpgradeId.STIMPACK.value,
        frozenset({"self"}), health=10, duration=239, buff=BuffId.STIMPACK.value, speeds_up=True,
    ),
    Ability(
        "Stimpack (Marauder)", (U.MARAUDER.value,), A.EFFECT_STIM_MARAUDER.value, UpgradeId.STIMPACK.value,
        frozenset({"self"}), health=20, duration=239, buff=BuffId.STIMPACKMARAUDER.value, speeds_up=True,
    ),
    Ability(
        "KD8 Charge", (U.REAPER.value,), A.KD8CHARGE_KD8CHARGE.value, aims=frozenset({"spot"}), range=5, radius=2,
        damage=5, cooldown=320, delay=24, thrown=U.KD8CHARGE.value, hurts_friends=True,
    ),
    Ability(
        "Siege", (U.SIEGETANK.value,), A.SIEGEMODE_SIEGEMODE.value, aims=frozenset({"self"}), range=13, radius=1.25, damage=40,
        duration=68, hurts_friends=True, changes_form=True,
    ),
    Ability(
        "Unsiege", (U.SIEGETANKSIEGED.value,), A.UNSIEGE_UNSIEGE.value, aims=frozenset({"self"}), range=7, damage=15,
        duration=60, changes_form=True,
    ),
    Ability(  # no radius: a Hellbat hits in a cone, a Hellion along a line. Both ways need an Armory
        "To Hellbat", (U.HELLION.value,), A.MORPH_HELLBAT.value, aims=frozenset({"self"}), range=2, damage=18, duration=66,
        changes_form=True,
    ),
    Ability(
        "To Hellion", (U.HELLIONTANK.value,), A.MORPH_HELLION.value, aims=frozenset({"self"}), range=5, damage=8, duration=66,
        changes_form=True,
    ),
    Ability(  # auto-cast is off for SCVs that are created, so it must not be toggled
        "Repair", (U.SCV.value,), A.EFFECT_REPAIR_SCV.value, aims=frozenset({"ally"}), heals=True,
        works_on=frozenset({Mechanical}), comes=True,
    ),
    Ability(
        "Heal", (U.MEDIVAC.value,), A.MEDIVACHEAL_HEAL.value, aims=frozenset({"ally"}), range=4, heals=True,
        works_on=frozenset({Biological}), comes=True, alone=True, by_itself=True,
    ),
    Ability(
        "Boost", (U.MEDIVAC.value,), A.EFFECT_MEDIVACIGNITEAFTERBURNERS.value, aims=frozenset({"self"}), cooldown=320,
        duration=128, buff=BuffId.MEDIVACSPEEDBOOST.value, speeds_up=True,
    ),
    Ability(
        "Cargo", (U.MEDIVAC.value,), A.LOAD_MEDIVAC.value, aims=frozenset({"self", "ally"}), range=1, comes=True,
        drops=A.UNLOADALLAT_MEDIVAC.value,
    ),
    Ability(
        "Burrow", (U.WIDOWMINE.value,), A.BURROWDOWN_WIDOWMINE.value, aims=frozenset({"self"}), range=5, radius=1.75, damage=125,
        shields=35, duration=53, hurts_friends=True, changes_form=True,
    ),
    Ability(
        "Unburrow", (U.WIDOWMINEBURROWED.value,), A.BURROWUP_WIDOWMINE.value, aims=frozenset({"self"}), duration=20,
        changes_form=True,
    ),
    Ability(  # the game also uses it by itself. Others in the circle lose 40
        "Sentinel Missile", (U.WIDOWMINEBURROWED.value,), A.WIDOWMINEATTACK_WIDOWMINEATTACK.value, aims=frozenset({"enemy"}),
        range=5, radius=1.75, damage=125, shields=35, cooldown=640, hurts_friends=True,
    ),
    Ability(  # 33 frames long, and it ends without cost when the Ghost is hurt
        "Snipe", (U.GHOST.value,), A.EFFECT_GHOSTSNIPE.value, aims=frozenset({"enemy"}), range=10, damage=130, energy=50,
        delay=33, duration=33, works_on=frozenset({Biological}), buff=BuffId.CHANNELSNIPECOMBAT.value,
    ),
    Ability(  # no `damage`: rows with it and a radius show on enemies. It also takes 100 energy
        "EMP", (U.GHOST.value,), A.EMP_EMP.value, aims=frozenset({"spot"}), range=10, radius=1.5, shields=100, energy=75,
        hurts_friends=True,
    ),
    # No order of ours ends the lock, and the weapon is silent meanwhile. It breaks when the target is more than 15 away, burrows
    # or dies. The cooldown of 64 starts when it ends, so this is the longest time between two
    Ability(
        "Lock On", (U.CYCLONE.value,), A.LOCKON_LOCKON.value, aims=frozenset({"enemy"}), range=7, damage=500, cooldown=385,
        duration=321, buff=BuffId.LOCKON.value, on_target=True,
    ),
    Ability("Explosion", (U.BANELING.value, U.BANELINGBURROWED.value), range=0.25, radius=2.2, damage=16, light=19),
    Ability(
        "Psionic Storm", (U.HIGHTEMPLAR.value,), A.PSISTORM_PSISTORM.value, aims=frozenset({"spot"}), range=9, radius=1.5,
        damage=80, energy=75, duration=64, effect=EffectId.PSISTORMPERSISTENT.value, hurts_friends=True,
    ),
    Ability(
        "Corrosive Bile", (U.RAVAGER.value,), A.EFFECT_CORROSIVEBILE.value, aims=frozenset({"spot"}), range=9, radius=0.5,
        damage=60, cooldown=112, delay=50, effect=EffectId.RAVAGERCORROSIVEBILECP.value, hurts_friends=True,
    ),
)

# How near an enemy may be, from edge to edge, for weapons that cannot hit what stands next to them. The game does not tell;
# measured on 2026-12-27: a sieged Tank refuses at 1.56 and shoots at 2.06
NEAREST = {U.SIEGETANKSIEGED.value: 2.0}

# How far around its target a weapon hurts others, from its middle to their edge, and if that includes friends. The game does
# not tell; measured on 2026-12-27 (docs/facts.md). Hellions, Hellbats and Lurkers hit along a line or in a cone, which a
# radius cannot say, so they are left out
SPLASH = {
    U.SIEGETANKSIEGED.value: (1.25, True), U.ULTRALISK.value: (2.0, False), U.ARCHON.value: (1.0, False),
    U.COLOSSUS.value: (1.4, False),
}

# Orders to change form. The type changes long before the unit is ready (a sieging Tank after 11 of 68 frames), its order stays
CHANGES = {
    A[name].value for name in (
        "SIEGEMODE_SIEGEMODE", "UNSIEGE_UNSIEGE", "MORPH_VIKINGFIGHTERMODE", "MORPH_VIKINGASSAULTMODE",
        "BURROWDOWN_WIDOWMINE", "BURROWUP_WIDOWMINE", "MORPH_THORHIGHIMPACTMODE", "MORPH_THOREXPLOSIVEMODE",
        "MORPH_HELLBAT", "MORPH_HELLION",
    )
}

# What the game offers our units besides: orders that the actions already cover, or that have nothing to do with fighting
PLAIN = {
    A[name].value for name in (
        "SMART", "STOP_STOP", "HOLDPOSITION_HOLD", "MOVE_MOVE", "PATROL_PATROL", "SCAN_MOVE", "ATTACK_ATTACK",
        "ATTACK", "STOP", "HOLDPOSITION", "PATROL", "MOVE",
    )
}
# Known, but not offered to a policy yet
LEFT_OUT = {
    A[name].value for name in ("BEHAVIOR_HOLDFIREON_GHOST", "BEHAVIOR_HOLDFIREOFF_GHOST", "BEHAVIOR_CLOAKON_GHOST")
}


def of(unit_type: int) -> list[Ability]:
    """The abilities that this unit type can be ordered to use."""
    return [a for a in ABILITIES if unit_type in a.users and a.order is not None]


def area_damage(unit_type: int) -> Ability | None:
    """The ability of this unit type that hurts everyone in a circle. Not what its weapon does in another form."""
    return next(
        (a for a in ABILITIES if unit_type in a.users and a.damage and a.radius and not a.changes_form), None)
