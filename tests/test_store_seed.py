# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""Check the first-install patch in a temporary directory with no device or disk image."""
import ast
from pathlib import Path
import tempfile
import unittest

PATCH = Path(__file__).resolve().parents[1] / "patches/0002-store-seed-parents.patch"
EXPECTED = {
    "containers/Data/InternalDaemon",
    "mobile/Containers/Data/InternalDaemon",
    "mobile/Containers/Data/Application",
    "mobile/Containers/Data/PluginKitPlugin",
    "mobile/Containers/Shared/AppGroup",
    "mobile/Containers/Temp",
}


def helper():
    patch = PATCH.read_text()
    # Execute the newly added, self-contained Python helper only.
    added = "\n".join(line[1:] for line in patch.splitlines()
                      if line.startswith("+") and not line.startswith("+++"))
    definition, call = added.split("            if args.build == '24A446':")
    if call.strip() != "prepare_store_parents(mount)":
        raise ValueError("unexpected first-install call site")
    node, = ast.parse(definition).body
    if not isinstance(node, ast.FunctionDef) or node.name != "prepare_store_parents":
        raise ValueError("unexpected patch format")
    ns = {}
    exec(compile(definition, PATCH.name, "exec"), ns)
    return ns[node.name]


class SeedLayoutTests(unittest.TestCase):
    def test_exact_parents_and_preservation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            prepare = helper()
            prepare(root)
            leaves = {p.relative_to(root).as_posix() for p in root.rglob("*")
                      if p.is_dir() and not any(p.iterdir())}
            self.assertEqual(leaves, EXPECTED)
            marker = root / "mobile/Containers/Data/InternalDaemon/keep"
            marker.write_bytes(b"unchanged")
            prepare(root)
            self.assertEqual(marker.read_bytes(), b"unchanged")

    def test_reject_symlinks_and_wrong_type(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "unrelated"
            target.mkdir()
            (root / "containers").symlink_to(target)
            with self.assertRaises(ValueError):
                helper()(root)
            self.assertEqual(list(target.iterdir()), [])
            (root / "containers").unlink()
            (root / "containers").touch()
            with self.assertRaises(FileExistsError):
                helper()(root)
