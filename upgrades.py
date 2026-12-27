"""The upgrades that an army can have in a fight, by our names, and how the map's script is told about them.

What each one does was measured in the game: see .scratch/army-fights/upgrades.md.
"""
from sc2.ids.upgrade_id import UpgradeId

# What the game calls them. A level counts only together with the levels below it
UPGRADES = {
    "Stimpack": ("Stimpack",),
    "Combat Shield": ("ShieldWall",),
    "Concussive Shells": ("PunisherGrenades",),
    "Zergling speed": ("zerglingmovementspeed",),
    "Zergling attack speed": ("zerglingattackspeed",),
    "Roach speed": ("GlialReconstitution",),
    "Baneling speed": ("CentrificalHooks",),
    "Charge": ("Charge",),
    "Adept attack speed": ("AdeptPiercingAttack",),
} | {
    f"{name} {level}": tuple(f"{game}Level{n}" for n in range(1, level + 1))
    for name, game in {
        "infantry weapons": "TerranInfantryWeapons", "infantry armor": "TerranInfantryArmors",
        "melee attacks": "ZergMeleeWeapons", "missile attacks": "ZergMissileWeapons", "carapace": "ZergGroundArmors",
        "ground weapons": "ProtossGroundWeapons", "ground armor": "ProtossGroundArmors", "shields": "ProtossShields",
    }.items()
    for level in (1, 2, 3)
}
LONGEST = 255  # letters in a chat message


def numbers(names) -> set[int]:
    """What an observation calls these upgrades."""
    return {UpgradeId[game.upper()].value for name in names for game in UPGRADES[name]}


def messages(player: int, names, level: int) -> list[str]:
    """Chat messages that make the map's script give a player upgrades (level 1) or take them back (level 0)."""
    texts = [""]
    for game in dict.fromkeys(game for name in names for game in UPGRADES[name]):
        words = f"{player} {game} {level}"
        if len(texts[-1]) + len(words) >= LONGEST:
            texts.append("")
        texts[-1] = f"{texts[-1]} {words}".strip()
    return [text for text in texts if text]
