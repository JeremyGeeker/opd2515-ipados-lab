#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""Exercise the iPadOS board and driver callbacks together on macOS in an isolated directory."""
from __future__ import annotations

import argparse
import importlib.util
from pathlib import Path
import subprocess
import tempfile

HEADERS = (
    "IOKit/IOLib.h", "IOKit/IOMemoryDescriptor.h", "IOKit/IOLocks.h", "kern/clock.h", "sys/systm.h", "sys/vnode_if.h",
    "sys/vnode.h", "sys/mount.h", "sys/random.h", "pexpert/pexpert.h",
)
FIXTURE = Path(__file__).with_name("opd2515_keybag.cpp")


def check(aks: Path, board: Path) -> None:
    spec = importlib.util.spec_from_file_location("aks_tests", aks / "test_keybag_crypto.py")
    upstream = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(upstream)
    with tempfile.TemporaryDirectory() as name:
        root = Path(name)
        upstream.write_iokit_stubs(root)
        for stub in HEADERS:
            (root / stub).parent.mkdir(exist_ok=True)
            (root / stub).write_text("#pragma once\n")

        def run(*args):
            subprocess.run(args, check=True, cwd=root)

        flags = ("-O1", "-fsanitize=address,undefined", "-fno-sanitize-recover=all")
        run("clang", "-std=c11", *flags, "-c", board / "package/acm/AcmStore.c", "-o", "acm.o")
        run("clang++", "-std=c++17", *flags, "-I", root, "-I", aks, "-I", board / "package",
            FIXTURE, "acm.o", "-o", "ios")
        run("./ios", "enroll")
        bag = root / "fixture-bag"
        assert bag.stat().st_size == 8192 and bag.stat().st_mode & 0o777 == 0o600
        original = bag.read_bytes()
        assert b"unit-test-only" not in original

        # The driver must reject a readable but over-permissive file without replacing it.
        bag.chmod(0o644)
        run("./ios", "reject")
        assert bag.read_bytes() == original
        bag.chmod(0o600)
        run("./ios", "reopen")
        # Start another, independent keybag with iPadOS credential contexts.
        bag.unlink()
        run("./ios", "acm-enroll")
        assert bag.stat().st_size == 8192 and bag.stat().st_mode & 0o777 == 0o600
        assert b"unit-test-only" not in bag.read_bytes()
        run("./ios", "acm-reopen")
    print("PASS OPD2515 mount readiness, concurrent opens, permissions, direct and ACM enrollment, "
          "lock, restart, rejection, unlock, notifications")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("driver", type=Path)
    parser.add_argument("board", type=Path)
    args = parser.parse_args()
    check(args.driver.resolve(), args.board.resolve())
