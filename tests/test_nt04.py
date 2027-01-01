# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""Offline checks for the opt-in OPD2515 nt04 RAM recipe."""
import struct
import subprocess
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.nt04 import prepare as nt

BASE = b"""[boot]
default = "xnu"
timeout = 3
[[entry]]
type = "xnu"
id = "xnu"
path = "Payloads/kernel.macho"
title = "Baseline"
args = "gpu-addon=1 cpus=8 data-persist=2"
[[entry]]
type = "action"
id = "reset"
title = "Restart"
"""


class Nt04Tests(unittest.TestCase):
    def test_only_aweme(self):
        got = nt.menu(BASE)
        doc = tomllib.loads(BASE.decode())
        doc["entry"][0]["args"] += " agx-nmone=0 agx-nmv2=Aweme nm-disk-cache=0"
        doc["entry"][0]["title"] = "iPad OS - v0.1.6.3"
        self.assertEqual(tomllib.loads(got.decode()), doc)
        with self.assertRaises(ValueError):
            nt.menu(got)

    def test_refuse_overrides_and_init(self):
        for arg in [b"data-reset=1", b"data-reset", b"data-persist=0", b"gpu-addon=0",
                    b"nm-disk-cache=1", b"agx-nmv2=/", b"agx-nmone=1", b"x=" + b"1"*950]:
            with self.subTest(arg=arg[:18]), self.assertRaises(ValueError):
                nt.menu(BASE.replace(b"cpus=8", arg))

    def test_refuse_other_layouts(self):
        for src, dst in [(b"xnu", b"ipados-next"), (b"gpu-addon=1", b"gpu-addon=0"),
                         (b"kernel.macho", b"kernel-next.macho"), (b"timeout = 3", b"timeout = 5"),
                         (b'type = "action"', b'type = "xnu"'), (b"Restart", b"Baseline")]:
            with self.subTest(src=src), self.assertRaises(ValueError):
                nt.menu(BASE.replace(src, dst))

    def test_plugin_layout_fails_closed(self):
        with tempfile.TemporaryDirectory() as d, patch.object(subprocess, "run") as run:
            p = Path(d) / "NMAdrenoMetal.bundle"
            p.mkdir()
            (p / "other").write_bytes(b"")
            with self.assertRaises(ValueError):
                nt.bundle(p)
            (p / "other").unlink()
            (p / "_CodeSignature").mkdir()
            (p / "Info.plist").touch()
            (p / "_CodeSignature/CodeResources").touch()
            (p / nt.PLUGIN).symlink_to(p / "Info.plist")
            with self.assertRaises(ValueError):
                nt.bundle(p)
            run.assert_not_called()

    def test_addon_preserves_all_prior_bytes(self):
        def make_delta(path, extra):
            path.write_bytes(bytes(24) + b"new")
        with tempfile.TemporaryDirectory() as d:
            base, out = Path(d) / "base", Path(d) / "out"
            prefix = struct.pack("<8sIIQ", b"NGPUADD2", 98, 0, 27)
            base.write_bytes(prefix + b"old")
            before = [("addons/NativeAdrenoMetal.publish", 420, b"")] + [
                (f"addons/{i}", 420, b"") for i in range(97)]
            extra = [(nt.PREFIX + n, m, b"") for n, m in nt.MODES.items()]
            helper = {"read": lambda p: before if p == base else before + extra, "write": make_delta}
            nt.merge_addon(base, out, extra, helper)
            self.assertEqual(base.read_bytes(), prefix + b"old")
            self.assertEqual(out.read_bytes(), struct.pack("<8sIIQ", b"NGPUADD2", 101, 0, 30) + b"oldnew")
            before[-1] = extra[0]
            with self.assertRaises(ValueError):
                nt.merge_addon(base, out, extra, helper)

    def test_reject_inconsistent_module_offsets(self):
        self.assertEqual(nt.modules(struct.pack("<III", 2, 12, 13) + b"ab"), [b"a", b"b"])
        for bad in (0, 12, 14, 1000):
            with self.subTest(offset=bad), self.assertRaises(ValueError):
                nt.modules(struct.pack("<III", 2, 12, bad) + b"ab")
