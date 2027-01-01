# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""Offline tests for the source-only release and the private kernel check."""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("release_source", ROOT / "tools/verify_release.py")
verifier = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(verifier)


class SourceBundleTests(unittest.TestCase):
    def test_first_party_license_and_preserved_notices(self):
        license_text = (ROOT / "LICENSE").read_text(encoding="utf-8")
        skill = ROOT / "skills/opd2515-ipados27-install"
        self.assertIn(verifier.PROJECT_LICENSE, license_text.splitlines())
        self.assertEqual((skill / "references/license.md").read_text(encoding="utf-8"), license_text)
        # Keep all four historical notices and the complete upstream grant.
        prior = (ROOT / "LICENSES/BSD-2-Clause-Patent.md").read_text(encoding="utf-8")
        self.assertEqual(hashlib.sha256(prior.encode()).hexdigest(),
                         "5f1bbeea7f1410ef4afe33b83759b23fdabb4c5f5b1f885eec869822f73fdba8")
        self.assertIn("+// SPDX-License-Identifier: BSD-2-Clause-Patent",
                      (ROOT / "patches/audio-ram/01-adsp-wpss.patch").read_text(encoding="utf-8"))

    def test_boot_menu_pins_and_layouts(self):
        self.assertEqual(verifier.verify_menus(ROOT), [])
        reference = ROOT / "reference"
        base = tomllib.loads((reference / "unixnu.toml").read_text(encoding="utf-8"))
        self.assertEqual(base["boot"], {"timeout": 3, "default": "ipados-next"})
        stable, next_os = [e for e in base["entry"] if e["type"] == "xnu"]
        self.assertEqual([stable["id"], next_os["id"]], ["ipados-stable", "ipados-next"])
        stable["title"] = "STABLE"
        next_os["title"] = "iPad OS - v0.1.6.3"
        next_os["args"] += " agx-nmone=0 agx-nmv2=Aweme nm-disk-cache=0"
        self.assertEqual(tomllib.loads((reference / "next-dual.toml").read_text(encoding="utf-8")), base)
        base["entry"].remove(stable)
        self.assertEqual(tomllib.loads((reference / "next-single.toml").read_text(encoding="utf-8")), base)
        with tempfile.TemporaryDirectory() as temp:
            dest = Path(temp)
            shutil.copytree(reference, dest / "reference")
            single = dest / "reference/next-single.toml"
            single.write_bytes((reference / "next-dual.toml").read_bytes())
            self.assertEqual(len(verifier.verify_menus(dest)), 1)
            (dest / "reference/next-dual.toml").unlink()
            self.assertEqual(len(verifier.verify_menus(dest)), 2)

    def test_r3_installer_targets_the_onboard_profile(self):
        manifest = {
            "license": verifier.PROJECT_LICENSE,
            "version": "0.1.6.3", "kernel_release": "v0.1.6.3", "tag": "v0.1.6.3",
            "installer_revision": "r3",
            "release_url": f"{verifier.REPOSITORY}/releases/tag/v0.1.6.3",
            "device_state": {
                "persistent_fullscreen_verified": True, "prior_0162_untethered_boot_count": 3,
                "persistent_aweme_verified": True, "persistent_motion_verified": True,
                "onboard": "single", "tested_title": "iPad OS - v0.1.6.3",
            },
            "oneclick_install": {
                "version": "0.1.6.3", "menu_title": "iPad OS - v0.1.6.3",
                "standalone_asset": "opd2515-ipados27-install-skill-0.1.6.3-r3.zip",
                "device_end_to_end_verified": False,
                "auto_aweme_fix": True, "auto_motion_nodes": True, **verifier.PROFILE,
            },
        }
        path = ROOT / "skills/opd2515-ipados27-install/release.json"
        skill = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(verifier.verify_revision(manifest, skill), [])
        for section, name, bad in [
            (manifest, "license", "BSD-2-Clause-Patent"),
            (skill, "license", "MIT"),
            (manifest, "kernel_release", "v0.1.6.2-r1"),
            (manifest, "kernel_release", "v0.1.6.2"),
            (manifest, "version", "0.1.6.2"),
            (manifest, "tag", "v0.1.6.2"),
            (manifest, "tag", "v0.1.6.3-r1"),
            (manifest, "installer_revision", "r2"),
            (skill, "installer_revision", "r2"),
            (manifest, "installer_revision", "r0"),
            (skill, "installer_revision", "r0"),
            (skill, "version", "0.1.6.2"),
            (skill, "tag", "v0.1.6.2"),
            (manifest["device_state"], "persistent_fullscreen_verified", False),
            (manifest["device_state"], "prior_0162_untethered_boot_count", 1),
            (manifest["device_state"], "tested_title", "0.1.6.2"),
            (manifest["device_state"], "tested_title", "iPad OS - v0.1.6.2"),
            (manifest["oneclick_install"], "auto_motion_nodes", False),
            (manifest["oneclick_install"], "auto_aweme_fix", False),
            (skill, "installer_revision", "r1"),
            (skill, "motion_nodes", ["accel"]),
            (skill, "aweme_args", ["agx-nmv2=Other"]),
            (manifest["oneclick_install"], "device_end_to_end_verified", True),
            (manifest["oneclick_install"], "menu_title", "0.1.6.2 NEXT"),
            (manifest["oneclick_install"], "standalone_asset", "old.zip"),
            (skill, "menu_title", "iPadOS - v0.1.6.2"),
            (skill, "tarball_name", "opd2515-ipados-lab-0.1.6.2-r1.tar.gz"),
            (skill, "tarball_name", "opd2515-ipados-lab-0.1.6.3.tar.gz"),
            (skill, "tarball_url", "old.tar.gz"),
        ]:
            with self.subTest(field=name), patch.dict(section, {name: bad}):
                self.assertEqual(len(verifier.verify_revision(manifest, skill)), 1)

    def test_cli_exposes_private_reference_option(self):
        proc = subprocess.run(
            [sys.executable, "-B", str(ROOT / "tools/verify_release.py"), "--help"],
            check=True, capture_output=True, text=True,
        )
        self.assertIn("--reference-kernel", proc.stdout)

    def test_tested_patch_set_and_one_byte_change(self):
        self.assertEqual(verifier.verify_sources(ROOT), [])
        with tempfile.TemporaryDirectory() as directory:
            copy = Path(directory)
            for name in verifier.PINNED_PATCHES:
                dest = copy / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / name, dest)
            self.assertEqual(verifier.verify_sources(copy), [])
            path = copy / verifier.FULLSCREEN_PATCH
            data = path.read_bytes()
            path.write_bytes(data[:-1] + b"x")
            self.assertEqual(len(verifier.verify_sources(copy)), 1)
            (copy / next(iter(verifier.AG01_PATCHES))).unlink()
            self.assertEqual(len(verifier.verify_sources(copy)), 2)

    def test_private_files_and_renamed_payloads_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name, data in [
                ("kernel-next.macho", b""), ("COPY.MACHO.OLD", b""),
                ("agent_log.md", b""), ("private.ADT", b""), ("old.ipa", b""),
                ("payload", b"ANDROID!"), ("renamed.dat", bytes.fromhex("cffaedfe")),
                ("release.txt", b"PK\x03\x04"),
            ]:
                with self.subTest(name=name):
                    (root / name).write_bytes(data)
                    self.assertTrue(verifier.inventory_errors(root, {name}))
            (root / "guide.md").write_text("source release")
            self.assertEqual(verifier.inventory_errors(root, {"guide.md"}), [])

    def test_optional_private_reference_rejects_mutation_and_in_tree_copy(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "bundle"
            root.mkdir()
            outside = root.parent / "reference"
            body = "\n".join([*verifier.REQUIRED_MARKERS, "apple-auth-store"]).encode()
            outside.write_bytes(body)
            inside = root / "reference"
            inside.write_bytes(body)
            with patch.multiple(verifier, ROOT=root, KERNEL_SIZE=len(body),
                                KERNEL_SHA256=hashlib.sha256(body).hexdigest()):
                self.assertEqual(verifier.verify_reference(outside), [])
                self.assertTrue(verifier.verify_reference(inside))
                outside.write_bytes(body[:-1] + b"x")
                self.assertTrue(verifier.verify_reference(outside))


if __name__ == "__main__":
    unittest.main()
