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


def without_rounds(path: Path) -> bytes:
    """The map file's bytes, with every trigger of the round script switched off."""
    archive = mpyq.MPQArchive(str(path))
    # The archive's indexes store file sizes, so blank text out instead of removing it.
    # Without its comments, the script still compresses to no more than its old size.
    script = _blank(rb"//[^\r\n]*", archive.read_file(SCRIPT))
    active = script
    script = _blank(rb"(?<=void lib1_InitTriggers \(\) \{).*?(?=\n\})", script)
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
