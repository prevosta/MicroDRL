"""The micro ladder arena, without its round script, so training can stage its own fights.

The ladder map spawns its own armies, clears the field whenever an army dies and ends the game
after 10 rounds. Only the script changes: terrain and unit data stay those of the ladder.
"""
import bz2
import hashlib
import re
from pathlib import Path

import mpyq

SCRIPT = "MapScript.galaxy"
BZIP2 = b"\x10"  # MPQ compression type
# Sets an upgrade when someone writes "upgrade PLAYER NAME LEVEL" in the chat. The game's own debug command can only
# switch on all upgrades at once, and never off.
UPGRADE_LISTENER = b"""bool upgrade_Func (bool testConds, bool runActions) {
    string s = EventChatMessage(false);
    libNtve_gf_SetUpgradeLevelForPlayer(StringToInt(StringWord(s, 2)), StringWord(s, 3), StringToInt(StringWord(s, 4)));
    return true;
}
void lib1_InitTriggers () {
    TriggerAddEventChatMessage(TriggerCreate("upgrade_Func"), c_playerAny, "upgrade", false);
}"""


def without_rounds(path: Path, upgrades: bool = False) -> bytes:
    """The map file's bytes, with every trigger of the round script switched off.

    upgrades: let the chat set upgrades. This makes another map, and replays only open on the map they were played on.
    """
    archive = mpyq.MPQArchive(str(path))
    # The archive's indexes store file sizes, so blank text out instead of removing it.
    # Without its comments, the script still compresses to no more than its old size.
    script = _blank(rb"//[^\r\n]*", archive.read_file(SCRIPT))
    active = script
    script = _blank(rb"(?<=void lib1_InitTriggers \(\) \{).*?(?=\n\})", script)
    if upgrades:
        size = len(script)
        script = re.sub(rb"void lib1_InitTriggers \(\) \{.*?\n\}", lambda _: UPGRADE_LISTENER, script, flags=re.DOTALL)
        # Make room by dropping the blanked comments
        script = re.sub(rb" +(?=\r?\n)", b"", script).ljust(size)
        if UPGRADE_LISTENER not in script or len(script) != size:
            raise ValueError(f"Cannot add upgrades to {path.name}")
    block = archive.block_table[archive.get_hash_table_entry(SCRIPT).block_table_index]
    packed = BZIP2 + bz2.compress(script)
    if script == active or len(packed) > block.archived_size:
        raise ValueError(f"Cannot switch off the rounds of {path.name}")
    packed = packed.ljust(block.archived_size, b"\0")

    data = bytearray(path.read_bytes())
    start = archive.header["offset"] + block.offset
    checksum = hashlib.md5(packed).digest()  # stored right after the file
    data[start : start + len(packed) + len(checksum)] = packed + checksum
    return bytes(data)


def _blank(pattern: bytes, text: bytes) -> bytes:
    return re.sub(pattern, lambda match: b" " * len(match[0]), text, flags=re.DOTALL)
