# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""Checks for repository documentation navigation, links, privacy and version sync."""
from pathlib import Path
import tempfile
import unittest

from tools.check_docs import (
    check_markdown_links,
    check_privacy,
    check_repository,
    check_version_sync,
    fence_errors,
)

ROOT = Path(__file__).resolve().parents[1]


class RepositoryDocsTests(unittest.TestCase):
    def test_repository_hygiene_passes(self):
        report = check_repository(ROOT)
        self.assertTrue(report["ok"], "\n".join(report["errors"]))
        self.assertGreaterEqual(report["markdown_files"], 15)
        self.assertGreaterEqual(report["links_checked"], 80)

    def test_entry_points_are_linked_from_readme(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for target in (
            "INSTALL_FROM_ZERO.md",
            "AGENT_README.md",
            "docs/README.md",
            "CHANGELOG.md",
            "CONTRIBUTING.md",
            "SECURITY.md",
        ):
            self.assertIn(target, readme, f"README.md should link {target}")

    def test_docs_index_covers_every_doc(self):
        index = (ROOT / "docs" / "README.md").read_text(encoding="utf-8")
        docs = sorted(p.name for p in (ROOT / "docs").glob("*.md") if p.name != "README.md")
        self.assertGreaterEqual(len(docs), 8)
        for name in docs:
            self.assertIn(name, index, f"docs/README.md should list {name}")

    def test_release_version_is_synchronized(self):
        errors = check_version_sync(ROOT)
        self.assertEqual([], errors)


class LinkAndPrivacyCheckerTests(unittest.TestCase):
    def test_detects_missing_target_and_anchor(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "a.md").write_text(
                "# A\n\n[ok](b.md#heading)\n[bad](missing.md)\n[anchor](b.md#nope)\n",
                encoding="utf-8",
            )
            (root / "b.md").write_text("# Heading\n", encoding="utf-8")
            checked, errors = check_markdown_links(root, [root / "a.md", root / "b.md"])
            self.assertEqual(3, checked)
            self.assertTrue(any("missing.md" in error for error in errors), errors)
            self.assertTrue(any("nope" in error for error in errors), errors)

    def test_ignores_external_links_and_code_examples(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "a.md").write_text(
                "# A\n\n[external](https://example.com/x)\n\n"
                "```md\n[example](missing.md)\n```\n\n`[inline](missing.md)`\n",
                encoding="utf-8",
            )
            checked, errors = check_markdown_links(root, [root / "a.md"])
            self.assertEqual(0, checked)
            self.assertEqual([], errors)

    def test_rejects_links_escaping_root(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "a.md").write_text("[escape](../outside.md)\n", encoding="utf-8")
            _, errors = check_markdown_links(root, [root / "a.md"])
            self.assertTrue(any("escapes repository root" in error for error in errors), errors)

    def test_detects_unbalanced_fence(self):
        errors = fence_errors("# A\n\n```sh\necho hi\n", "a.md")
        self.assertEqual(1, len(errors))
        self.assertIn("unclosed code fence", errors[0])

    def test_detects_secret_shapes_and_email(self):
        token = "ghp_" + "A" * 24
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            doc = root / "leak.md"
            doc.write_text(
                f"token: {token}\ncontact: person@example.com\necid: 0123456789ABCDEF\n",
                encoding="utf-8",
            )
            errors = check_privacy(root, [doc])
            joined = "\n".join(errors)
            self.assertIn("GitHub token", joined)
            self.assertIn("email address", joined)
            self.assertIn("device identifier assignment", joined)


if __name__ == "__main__":
    unittest.main()
