# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""Validate the separate OPD2515 configuration diff without touching the source tree."""

from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
import tomllib
import sys

HERE = Path(__file__).resolve().parent
PATCH = HERE / "auto-canvas-24A446.patch"
REL = Path("board/opd2515/board.toml")
import re

FIXES = re.findall(r'^\+  "([^"]+)",$', PATCH.read_text(), re.M)
assert len(FIXES) == 2 and len(set(FIXES)) == 2
FIX = FIXES[0]


def verify(src):
    original = (src / REL).read_bytes()
    with TemporaryDirectory() as tmp:
        board = Path(tmp) / REL
        board.parent.mkdir(parents=True)
        board.write_bytes(original)

        def apply(*opts):
            return run(
                ["git", "apply", "--no-index", *opts, str(PATCH)], cwd=tmp, capture_output=True
            ).returncode

        assert apply("--check") == 0 and apply() == 0
        assert apply("--check") != 0, "duplicate patch accepted"
        old = tomllib.loads(original.decode())
        new = tomllib.loads(board.read_text())
        assert (
            new["board"]["name"] == "opd2515"
            and new["board"]["os_profile"] == "ipados-27.0.1-24A446"
        )

        def locate(data, path=()):
            if isinstance(data, dict):
                for k, v in data.items():
                    if k == "text_fixups" and FIX in v:
                        yield path, v
                    else:
                        yield from locate(v, path + (k,))

        ((path, array),) = locate(new)
        assert any("24A446" in p for p in path)
        assert array[19:21] == FIXES and len(array) == 23
        assert all(entry.startswith("WeChat,") for entry in array[21:])
        assert all(entry.startswith("dyld_shared_cache_arm64e.36,") for entry in FIXES)
        spans = []
        for entry in array:
            name, off, before, after = entry.split(",")
            a = int(off, 16)
            width = len(bytes.fromhex(before))
            assert width == len(bytes.fromhex(after)) and 1 <= width <= 16
            assert a // 4096 == (a + width - 1) // 4096
            for file, start, end in spans:
                assert name != file or a >= end or a + width <= start
            spans.append((name, a, a + width))
        del array[19:21]
        assert new == old
        assert apply("--check", "-R") == 0 and apply("-R") == 0
        assert board.read_bytes() == original
    print(
        "PASS: isolated apply, duplicate rejected, two 24A446 entries, no overlap, byte-identical reverse"
    )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Do not use -O")
    verify(Path(sys.argv[1]))
