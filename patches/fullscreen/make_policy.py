# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""Generate the OPD2515 24A446 mode-19 canvas policy. No app exclusions.

Adapted from Frame9 #9. Only the candidate size's decision site changes.
Reuse the screen context already checked in w20 and the stock common copy
of d2:d3. An absent identifier conservatively retains the original mode.
The source tree and the local read-only OS image are never edited here.
"""
import difflib
import os
from pathlib import Path
import re
import struct
import subprocess as sp
import tempfile
from layout_info import d, read

HERE = Path(__file__).resolve().parent
SOURCE = Path(os.environ["OPD_SOURCE"]).resolve(strict=True)
BOARD = "board/opd2515/board.toml"
BASE = 0x224960000
SHARED = "dyld_shared_cache_arm64e.36"
PATCH = HERE / "auto-canvas-24A446.patch"
SITE = BASE + 0xBCC8
OFFSET = 0x4560000 + SITE - BASE
ORIGINAL = bytes.fromhex("f62100374100e094f40300aa200300343a00e094401ca24e611ca34e")
if not __debug__:
    raise SystemExit("Assertions required")


def validate():
    assert read(0x22498E0F4, 8).hex() == "005440f9c0035fd6"  # bundle ID getter
    assert read(BASE + 0xC104, 8).hex() == "7302805251f8ff17"
    assert read(BASE + 0xA284, 8).hex() == "130080d2f1ffff17"
    assert read(SITE - 8, 8).hex() == "540000370f3bdf94"
    assert read(BASE + 0xBD50, 8).hex() == "401ca24e611ca34e"
    assert read(SITE, len(ORIGINAL)) == ORIGINAL
    with Path(d + ".36").open("rb") as f:
        f.seek(OFFSET)
        assert f.read(len(ORIGINAL)) == ORIGINAL


def policy():
    validate()
    rows = [
        "tbz w22, #0, #16",                         # continue checking other sizes
        "ldr x0, [x19, #0xa8]",                    # any non-nil application ID
        f"cbnz x0, #{BASE + 0xA284 - (SITE + 8)}",  # native bounds
        f"b #{BASE + 0xC104 - (SITE + 12)}",        # nil ID keeps mode 19
        f"cbz w20, #{BASE + 0xBD38 - (SITE + 16)}",
        f"bl #{0x22816BDC0 - (SITE + 20)}",
        f"b #{BASE + 0xBD50 - (SITE + 24)}",
    ]
    with tempfile.TemporaryDirectory() as td:
        obj = Path(td) / "layout.o"
        sp.run(
            ["xcrun", "clang", "-arch", "arm64", "-x", "assembler", "-c", "-", "-o", obj],
            input=".text\n" + "\n".join(rows) + "\n", text=True, check=True,
        )
        output = sp.check_output(["otool", "-t", obj], text=True)
        words = [
            int(w, 16)
            for line in output.splitlines()
            if re.match(r"^[0-9a-f]{16}\s", line)
            for w in line.split()[1:]
        ]
    assert len(words) == len(rows) == 7
    compiled = struct.pack("<7I", *words)
    assert len(compiled) == len(ORIGINAL) and SITE // 4096 == (SITE + 27) // 4096
    return compiled, rows


def fixups():
    compiled, _ = policy()
    entries = []
    for start in (0, 16):
        old = ORIGINAL[start : start + 16]
        new = compiled[start : start + 16]
        entries.append(f"{SHARED},{OFFSET + start:x},{old.hex()},{new.hex()}")
    return entries


def render():
    source = (SOURCE / BOARD).read_text()
    anchor = '  "dyld_shared_cache_arm64e.03,774b9e8,0000000000207040,0000000000607340",\n'
    assert source.count(anchor) == 1
    extra = """  # OPD2515 #9, 24A446. Native canvas for the 834x1194 fallback.
  # No package exclusions. Keep the existing path for a missing identifier.
  # Apply or remove these two rows together.
""" + "".join(f'  "{entry}",\n' for entry in fixups())
    new = source.replace(anchor, anchor + extra)
    return "".join(
        difflib.unified_diff(
            source.splitlines(True), new.splitlines(True), "a/" + BOARD, "b/" + BOARD
        )
    )


if __name__ == "__main__":
    assert PATCH.read_text() == render()
    print("PASS: two 24A446 fullscreen entries, no package exclusions")
