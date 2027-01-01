# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""Host-only p17 regression tests with synthetic FAT data and mocked mtools."""
from __future__ import annotations

import hashlib
import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills/opd2515-ipados27-install/scripts"
REF = ROOT / "reference"
SINGLE = (REF / "next-single.toml").read_bytes()
DUAL = (REF / "next-dual.toml").read_bytes()
HISTORICAL = (REF / "unixnu.toml").read_bytes()
TITLE = "iPad OS - v0.1.6.3"
OLD_TITLE = b"iPad OS - v0.1.6.2"
FLAGS = b" agx-nmone=0 agx-nmv2=Aweme nm-disk-cache=0"
PREVIOUS_SINGLE = SINGLE.replace(TITLE.encode(), OLD_TITLE).replace(FLAGS, b"")
PREVIOUS_DUAL = DUAL.replace(TITLE.encode(), OLD_TITLE).replace(FLAGS, b"")


def load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    with mock.patch.object(sys, "path", [str(SCRIPTS), *sys.path]):
        spec.loader.exec_module(module)
    return module


menu = load("p17_menu")
installer = load("opd2515_oneclick_install")


def digest(data):
    return hashlib.sha256(data).hexdigest()


class MenuLayoutTests(unittest.TestCase):
    def test_known_single_and_dual_layouts(self):
        self.assertEqual(menu.TITLE, TITLE)
        self.assertEqual(menu.render(HISTORICAL), SINGLE)
        self.assertEqual(menu.render(HISTORICAL, layout="dual"), DUAL)
        for template, names, kind, stable_entry, stable_files, total in (
            (SINGLE, menu.SINGLE, "single", False, 0, 11),
            (SINGLE, menu.DUAL, "single", False, 5, 16),
            (DUAL, menu.DUAL, "dual", True, 5, 16),
        ):
            with self.subTest(kind=kind, total=total):
                self.assertEqual(menu.layout(template, names), {
                    "layout": kind, "title": TITLE, "default": "ipados-next",
                    "stable_entry": stable_entry, "stable_files": stable_files, "files": total,
                })

    def test_only_next_changes_from_preceding_profiles(self):
        for kind, previous, current in (("single", PREVIOUS_SINGLE, SINGLE),
                                        ("dual", PREVIOUS_DUAL, DUAL)):
            self.assertEqual(digest(previous), menu.PREVIOUS_TEMPLATES[kind])
            expected = tomllib.loads(previous.decode())
            target, = [e for e in expected["entry"] if e["id"] == "ipados-next"]
            target["title"] = TITLE
            target["args"] += FLAGS.decode()
            self.assertEqual(len(target["args"].encode()), 953)
            self.assertEqual(tomllib.loads(current.decode()), expected)
            self.assertEqual(digest(current), menu.TEMPLATES[kind])
        self.assertEqual(digest(SINGLE), "542ab1cbe6ca1d7e8195ae5b7417075e6c1179b6a73466e42901ed84b5b78652")

    def test_render_rejects_modified_reference_and_layout(self):
        for bad in (SINGLE, DUAL, HISTORICAL + b" ", HISTORICAL.replace(b"timeout = 3", b"timeout = 4")):
            with self.assertRaises(menu.LayoutError):
                menu.render(bad)
        with self.assertRaises(menu.LayoutError):
            menu.render(HISTORICAL, "baseline")

    def test_reject_mixed_old_and_new_profiles(self):
        for args, names in ((SINGLE, menu.SINGLE), (DUAL, menu.DUAL)):
            for bad in (args.replace(FLAGS, b""), args.replace(FLAGS, FLAGS + FLAGS),
                        args.replace(b"Aweme", b"Other"), args.replace(TITLE.encode(), OLD_TITLE),
                        args.replace(b"agx-nmone=0", b"agx-nmone=1"),
                        args.replace(b"nm-disk-cache=0", b"nm-disk-cache=1")):
                with self.assertRaises(menu.LayoutError):
                    menu.layout(bad, names)
        with self.assertRaises(menu.LayoutError):
            menu.layout(DUAL.replace(b'"STABLE"', b'"51.7 STABLE"'), menu.DUAL)

    def test_known_old_titles_are_recognized_without_changing_the_input(self):
        for original, names, title in (
            (PREVIOUS_SINGLE, menu.SINGLE, OLD_TITLE.decode()),
            (PREVIOUS_DUAL, menu.DUAL, OLD_TITLE.decode()),
            (PREVIOUS_SINGLE.replace(OLD_TITLE, b"0.1.6.2"), menu.SINGLE, "0.1.6.2"),
            (PREVIOUS_DUAL.replace(OLD_TITLE, b"0.1.6.2"), menu.DUAL, "0.1.6.2"),
            (HISTORICAL, menu.DUAL, "NEXT - iPadOS 27"),
            (HISTORICAL.replace(b"NEXT - iPadOS 27", b"0.1.6.2 NEXT"), menu.DUAL, "0.1.6.2 NEXT"),
            (PREVIOUS_DUAL.replace(OLD_TITLE, b"51.7-ag01 NEXT").replace(b'"STABLE"', b'"51.7 STABLE"'),
             menu.DUAL, "51.7-ag01 NEXT"),
        ):
            with self.subTest(title=title, files=len(names)):
                status = menu.layout(original, names)
                self.assertEqual(status["title"], title)
                self.assertEqual(status["layout"], "single" if names == menu.SINGLE else "dual")

    def test_baseline_uses_stable_and_allows_only_the_two_known_first_boot_templates(self):
        actual = set()
        for init in (False, True):
            with self.subTest(init=init):
                data = installer.make_first_boot_toml(HISTORICAL.decode(), add_init=init).encode()
                actual.add(digest(data))
                result = menu.layout(data, menu.DUAL)
                self.assertEqual(result["layout"], "baseline")
                self.assertEqual(result["default"], "ipados-stable")
                self.assertEqual(b'id = "ipados-init"' in data, init)
                with self.assertRaises(menu.LayoutError):
                    menu.layout(data, menu.SINGLE)
                with self.assertRaises(menu.LayoutError):
                    menu.layout(data.replace(b"timeout = 3", b"timeout = 6"), menu.DUAL)
        self.assertEqual(actual, menu.FIRST_BOOT)

    def test_missing_extra_and_incomplete_stable_files(self):
        for names in (menu.SINGLE, menu.DUAL):
            for missing in names:
                with self.subTest(files=len(names), missing=missing), self.assertRaises(menu.LayoutError):
                    menu.layout(SINGLE, names - {missing})
        with self.assertRaises(menu.LayoutError):
            menu.layout(DUAL, menu.SINGLE)
        with self.assertRaises(menu.LayoutError):
            menu.layout(SINGLE, menu.SINGLE | {"EFI/UniXNU/unknown.efi"})

    def test_custom_malformed_and_reset_menus_fail_closed(self):
        for data in (
            b"\xff", b"[[bad", b"version = 1",
            SINGLE.replace(TITLE.encode(), b"Custom title"),
            SINGLE.replace(b'default = "ipados-next"', b'default = "reset"'),
            SINGLE.replace(b"kernel-next.macho", b"other.macho"),
            SINGLE.replace(b"data-persist=2", b"data-reset=1"),
            SINGLE.replace(b'id = "tools"', b'id = "ipados-next"'),
            SINGLE.replace(b'id = "ipados-next"', b'id = "unknown"'),
        ):
            with self.subTest(prefix=digest(data)[:8]), self.assertRaises(menu.LayoutError):
                menu.layout(data, menu.SINGLE)


class ReadbackTests(unittest.TestCase):
    def test_only_next_payloads_and_menu_are_replaced(self):
        for names in (menu.SINGLE, menu.DUAL):
            before = {name: digest(name.encode()) for name in names}
            package = {name: digest(("new-" + name).encode()) for name in menu.DEST}
            actual = menu.expected_files(before.copy(), package)
            self.assertEqual(set(actual), names)
            changed = {k for k in names if actual[k] != before[k]}
            self.assertEqual(changed, {menu.MENU, *(menu.PAYLOAD + name for name in menu.NEXT)})
            self.assertEqual(len(changed), 6)
            for name, value in package.items():
                self.assertEqual(actual[menu.DEST[name]], value)

    def test_reject_partial_inventory_and_unexpected_or_invalid_update(self):
        before = dict.fromkeys(menu.SINGLE, "a" * 64)
        package = dict.fromkeys(menu.DEST, "b" * 64)
        for invalid in (
            {k: v for k, v in package.items() if k != "kernel-next.macho.vroot"},
            {**package, "kernel-stable.macho": "d" * 64},
            {**package, "unixnu.toml": "g" * 64},
            {**package, "unixnu.toml": "b" * 63},
        ):
            with self.assertRaises(menu.LayoutError):
                menu.expected_files(before, invalid)
        del before[menu.MENU]
        with self.assertRaises(menu.LayoutError):
            menu.expected_files(before, package)


class OfflineImageTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.image = Path(directory) / "synthetic.img"
        self.assertEqual(menu.SIZE, 512 * 1024**2)
        # Only the boot sector and two FATs are read directly. Keep the test file small.
        self.enterContext(mock.patch.object(menu, "SIZE", 8 * 4096))
        self.data = bytearray(menu.SIZE)
        self.data[11:13] = (4096).to_bytes(2, "little")
        self.data[13] = 1
        self.data[14:16] = (1).to_bytes(2, "little")
        self.data[16] = 2
        self.data[32:36] = (8).to_bytes(4, "little")
        self.data[36:40] = (1).to_bytes(4, "little")
        self.data[82:90] = b"FAT32   "
        self.data[510:512] = b"\x55\xaa"
        self.image.write_bytes(self.data)
        self.which = self.enterContext(mock.patch.object(menu.shutil, "which", return_value="mock"))
        self.run = self.enterContext(mock.patch.object(menu.subprocess, "run", side_effect=self.mtools))
        self.contents = {name: name.encode() for name in menu.SINGLE}
        self.contents[menu.MENU] = SINGLE
        self.extra_lines = []

    def mtools(self, cmd, **kwargs):
        self.assertEqual(cmd[1:3], ["-i", str(self.image.resolve())])
        if cmd[0] == "mdir":
            self.assertEqual(cmd[3:], ["-a", "-b", "-s", "::/"])
            lines = ["::/EFI/", "::/EFI/UniXNU/", *("::/" + p for p in self.contents), *self.extra_lines]
            data = ("\n".join(lines) + "\n").encode()
        else:
            self.assertEqual(cmd[0], "mcopy")
            self.assertTrue(cmd[3].startswith("::/"))
            self.assertEqual(cmd[4:], ["-"])
            data = self.contents[cmd[3][3:]]
        return subprocess.CompletedProcess(cmd, 0, stdout=data)

    def test_read_only_single_and_dual_directory_and_digests(self):
        for kind, template, names in (("single", SINGLE, menu.SINGLE), ("dual", DUAL, menu.DUAL)):
            self.contents = {name: name.encode() for name in names}
            self.contents[menu.MENU] = template
            result, digests = menu.inspect(self.image)
            self.assertEqual(result["layout"], kind)
            self.assertEqual(digests, {k: digest(v) for k, v in self.contents.items()})
        self.assertEqual(self.image.read_bytes(), self.data)

    def test_reject_duplicate_unknown_empty_or_missing_files(self):
        for extra in ("::/" + menu.MENU, "::/EFI/temp.tmp"):
            self.extra_lines = [extra]
            with self.assertRaises(menu.LayoutError):
                menu.inspect(self.image)
        self.extra_lines = []
        self.contents[menu.MENU] = b""
        with self.assertRaises(menu.LayoutError):
            menu.inspect(self.image)
        del self.contents[menu.MENU]
        with self.assertRaises(menu.LayoutError):
            menu.inspect(self.image)

    def test_bad_geometry_or_disagreeing_fat_stops_before_mtools(self):
        alias = self.image.with_name("alias.img")
        alias.symlink_to(self.image)
        with self.assertRaises(menu.LayoutError):
            menu.inspect(alias)
        for position in (11, 13, 14, 16, 32, 36, 82, 510, 8192):
            data = self.data.copy()
            data[position] ^= 1
            self.image.write_bytes(data)
            with self.subTest(position=position), self.assertRaises(menu.LayoutError):
                menu.inspect(self.image)
        self.image.write_bytes(self.data[:-1])
        with self.assertRaises(menu.LayoutError):
            menu.inspect(self.image)
        self.run.assert_not_called()

    def test_missing_or_failed_mtools_stops_inspection(self):
        self.which.return_value = None
        with self.assertRaises(menu.LayoutError):
            menu.inspect(self.image)
        self.run.assert_not_called()
        self.which.return_value = "mock"
        self.run.side_effect = None
        self.run.return_value = subprocess.CompletedProcess([], 1, stdout=b"")
        with self.assertRaises(menu.LayoutError):
            menu.inspect(self.image)


if __name__ == "__main__":
    unittest.main()
