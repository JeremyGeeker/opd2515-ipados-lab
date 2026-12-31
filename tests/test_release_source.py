"""Offline tests for the source-only release and the private kernel check."""
from __future__ import annotations

import hashlib
import importlib.util
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("release_source", ROOT / "tools/verify_release.py")
verifier = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(verifier)


class SourceBundleTests(unittest.TestCase):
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
