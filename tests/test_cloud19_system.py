# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""Tiny ZIP and stand-in converter only. No real firmware, network or device."""

from __future__ import annotations

import contextlib
import hashlib
import io
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock
import zipfile

from tools.cloud19 import system


class TestSystem(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.source = self.base / "archive with spaces.ipsw"
        self.output = self.base / "new images"
        self.files = {"OS.dmg": b"raw-os", "SystemOS.dmg": b"raw-systemos"}
        self.members = tuple((member, name, hashlib.sha256(self.files[name]).hexdigest())
                             for member, name, _ in system.IMAGES)
        with zipfile.ZipFile(self.source, "w") as z:
            for member, name, _ in self.members:
                z.writestr("nested/" + member, b"packed-" + self.files[name])
            z.writestr("unrelated", b"unused")
        self.patch(system, "IPSW_BYTES", self.source.stat().st_size)
        self.patch(system, "IPSW_SHA256", self.digest())
        self.patch(system, "IMAGES", self.members)
        self.which = self.patch(system.shutil, "which", mock.Mock(return_value="/usr/bin/ipsw"))
        self.disk = self.patch(system.shutil, "disk_usage", mock.Mock(return_value=mock.Mock(free=system.MIN_FREE)))
        self.run = self.patch(system.subprocess, "run", mock.Mock(side_effect=self.convert))
        capture = contextlib.redirect_stdout(io.StringIO())
        capture.__enter__()
        self.addCleanup(capture.__exit__, None, None, None)

    def patch(self, target, field, value):
        patch = mock.patch.object(target, field, value)
        self.addCleanup(patch.stop)
        return patch.start()

    def digest(self):
        return hashlib.sha256(self.source.read_bytes()).hexdigest()

    def convert(self, cmd, *, cwd, stdin, stdout, stderr):
        member, name, _ = self.members[self.run.call_count - 1]
        self.assertEqual(cmd[1:], ["fw", "aea", member, "--output", "."])
        self.assertEqual([stdin, stdout, stderr], [subprocess.DEVNULL] * 3)
        self.assertEqual(list(cwd.glob("*.aea")), [cwd / member])
        self.assertEqual((cwd / member).read_bytes(), b"packed-" + self.files[name])
        self.assertFalse((cwd / "unrelated").exists())
        self.assertFalse(self.output.exists())
        (cwd / member).with_suffix("").write_bytes(self.files[name])
        return subprocess.CompletedProcess(cmd, 0)

    def test_success(self):
        system.prepare(self.source, self.output)
        self.assertEqual(self.run.call_count, 2)
        self.assertEqual({f.name: f.read_bytes() for f in self.output.iterdir()}, self.files)
        self.assertEqual(self.digest(), system.IPSW_SHA256)
        self.assertEqual(set(self.base.iterdir()), {self.source, self.output})

    def test_existing_outputs_untouched(self):
        self.output.mkdir()
        marker = self.output / "keep"
        marker.write_text("keep")
        with self.assertRaisesRegex(ValueError, "尚不存在"):
            system.prepare(self.source, self.output)
        self.assertEqual(marker.read_text(), "keep")
        link = self.base / "dangling"
        link.symlink_to(self.base / "missing")
        with self.assertRaisesRegex(ValueError, "尚不存在"):
            system.prepare(self.source, link)
        self.run.assert_not_called()

    def test_disk_and_tool_preflight(self):
        self.disk.return_value.free -= 1
        with self.assertRaisesRegex(ValueError, "20 GiB"):
            system.prepare(self.source, self.output)
        self.disk.return_value.free += 1
        self.which.return_value = None
        with self.assertRaisesRegex(ValueError, "blacktop/ipsw"):
            system.prepare(self.source, self.output)
        self.run.assert_not_called()

    def test_input_size_and_digest(self):
        data = self.source.read_bytes()
        for bad in [data[:-1], data[:-1] + b"!"]:
            self.source.write_bytes(bad)
            with self.assertRaises(ValueError):
                system.prepare(self.source, self.output)
        self.run.assert_not_called()
        self.assertEqual(list(self.base.iterdir()), [self.source])

    def test_wrong_second_image_removes_all_scratch(self):
        def corrupt(*args, **kwargs):
            proc = self.convert(*args, **kwargs)
            if self.run.call_count == 2:
                (kwargs["cwd"] / args[0][3]).with_suffix("").write_bytes(b"bad")
            return proc

        self.run.side_effect = corrupt
        with self.assertRaisesRegex(ValueError, "SystemOS.dmg SHA-256"):
            system.prepare(self.source, self.output)
        self.assertEqual(list(self.base.iterdir()), [self.source])

    def test_missing_or_duplicate_member(self):
        for folders in ([], ["a", "b"]):
            with zipfile.ZipFile(self.source, "w") as z:
                for folder in folders:
                    z.writestr(folder + "/" + self.members[0][0], b"packed")
            with mock.patch.multiple(system, IPSW_BYTES=self.source.stat().st_size, IPSW_SHA256=self.digest()):
                with self.assertRaisesRegex(ValueError, "缺失或重复"):
                    system.prepare(self.source, self.output)
            self.assertEqual(list(self.base.iterdir()), [self.source])
        self.run.assert_not_called()

    def test_converter_error_or_missing_image(self):
        for code in (0, 1):
            self.run.side_effect = None
            self.run.return_value = subprocess.CompletedProcess([], code)
            with self.assertRaisesRegex(ValueError, "ipsw 未能生成"):
                system.prepare(self.source, self.output)
            self.assertEqual(list(self.base.iterdir()), [self.source])


if __name__ == "__main__":
    unittest.main()
