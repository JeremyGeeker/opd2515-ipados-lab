# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""Offline tests for the WeChat 0004 patch and apply_lab_patches.py.

The integration tests build a small temporary release/workspace fixture from the
real public patch files and a minimal Build #51.7-shaped board.toml.  They never
download upstream repositories, touch a device or depend on any /tmp tree.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills/opd2515-ipados27-install/scripts/apply_lab_patches.py"
PATCH_DIR = ROOT / "patches"
PATCH_0004 = PATCH_DIR / "0004-wechat-8.0.81-text-fixups.patch"
GIT = shutil.which("git")
NEEDS_GIT = unittest.skipUnless(GIT, "git is required for patch application tests")

_module_spec = importlib.util.spec_from_file_location("apply_lab_patches", SCRIPT)
labs = importlib.util.module_from_spec(_module_spec)
sys.modules["apply_lab_patches"] = labs
_module_spec.loader.exec_module(labs)

PROFILE = labs.IPADOS_PROFILE
PROFILE_TABLE = f'os_overrides."{PROFILE}".payload'
RULES = labs.WECHAT_RULES
RULE_0, RULE_1 = RULES

# Last three entries of the real Build #51.7 iPadOS payload text_fixups list;
# the 0004 hunk uses them (and the following "]"/"kernel_args = [") as context.
CONTEXT_ENTRIES = (
    "dyld_shared_cache_arm64e.03,774b9f8,0000000000788940,0000000000688a40",
    "dyld_shared_cache_arm64e.01,62112e0,0000000000788940,0000000000688a40",
    "dyld_shared_cache_arm64e.03,774b9e8,0000000000207040,0000000000607340",
)
FILLER_16 = tuple(f"fixture,{index:02d},aa,bb" for index in range(16))
BASELINE_ENTRIES = FILLER_16 + CONTEXT_ENTRIES
APPLIED_ENTRIES = BASELINE_ENTRIES + RULES

HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def _git_init_and_commit(root: Path) -> None:
    subprocess.run(["git", "-C", str(root), "init", "-q"], check=True, capture_output=True, text=True)
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True, capture_output=True, text=True)
    subprocess.run(
        [
            "git", "-C", str(root),
            "-c", "user.name=Lab Test",
            "-c", "user.email=lab@example.invalid",
            "commit", "-qm", "fixture baseline",
        ],
        check=True,
        capture_output=True,
        text=True,
    )


def _preimage_from_patch(patch_text: str) -> str:
    """Reconstruct a pre-image file consisting of the patch hunk context lines."""
    hunks = []
    current = None
    for line in patch_text.splitlines():
        match = HUNK_RE.match(line)
        if match:
            current = {"start": int(match.group(1)), "old": []}
            hunks.append(current)
            continue
        if current is None:
            continue
        if line.startswith(" "):
            current["old"].append(line[1:])
        elif line.startswith("-"):
            current["old"].append(line[1:])
        elif line.startswith("+"):
            continue
        elif line.startswith("\\"):
            continue
        elif line.startswith("diff --git ") or line.startswith("--- ") or line.startswith("+++ "):
            current = None
    if not hunks:
        raise ValueError("patch has no hunks")
    end = max(hunk["start"] - 1 + len(hunk["old"]) for hunk in hunks)
    lines = ["// fixture filler (omitted upstream content)"] * end
    for hunk in hunks:
        start = hunk["start"] - 1
        lines[start:start + len(hunk["old"])] = hunk["old"]
    return "\n".join(lines) + "\n"


def _baseline_board_text() -> str:
    """A 679-line-shaped board.toml whose 0004 hunk context matches line 518."""
    lines = [
        "[payload]",
        "text_fixups = [",
        '  "default,1,aa,bb",',
        "]",
        "",
        f'[os_overrides."{PROFILE}".payload]',
        "text_fixups = [",
    ]
    lines += [f'  "{entry}",' for entry in FILLER_16]
    lines += ["# fixture filler"] * (517 - len(lines))
    lines += [f'  "{entry}",' for entry in CONTEXT_ENTRIES]
    lines += ["]", "kernel_args = [", '  "cpus=8",', "]"]
    lines += [
        f'[os_overrides."{PROFILE}".adt.arm-io.isp.u32]',
        '"camera-front" = 1', '"camera-rear" = 1', "",
        f'[os_overrides."{PROFILE}".adt.buttons.string]',
        '"compatible" = "buttons"', '"device_type" = "buttons"',
    ]
    return "\n".join(lines) + "\n"


def _board_text(
    entries=BASELINE_ENTRIES,
    *,
    top=("default,1,aa,bb",),
    root=None,
    ipados=True,
    payload_text_fixups=True,
) -> str:
    lines = []
    if root is not None:
        lines += ["text_fixups = [", *[f'  "{rule}",' for rule in root], "]", ""]
    lines += ["[payload]", "text_fixups = [", *[f'  "{rule}",' for rule in top], "]", ""]
    if ipados:
        lines.append(f'[os_overrides."{PROFILE}".payload]')
        if payload_text_fixups:
            lines += ["text_fixups = [", *[f'  "{entry}",' for entry in entries], "]"]
        else:
            lines += ["tools = false"]
        lines += ["kernel_args = [", '  "cpus=8",', "]"]
    return "\n".join(lines) + "\n"


def _add_comment_after_payload_header(text: str, comment: str) -> str:
    marker = f'[os_overrides."{PROFILE}".payload]\ntext_fixups = [\n'
    if marker not in text:
        raise ValueError("marker not found")
    if not comment.endswith("\n"):
        comment += "\n"
    return text.replace(marker, marker + comment, 1)


def _release_fixture(root: Path) -> Path:
    release = root / "release"
    shutil.copytree(PATCH_DIR, release / "patches")
    (release / "manifest.json").write_text(
        json.dumps({"version": "0.1.4-test"}), encoding="utf-8"
    )
    return release


def _driver_sources(workspace):
    """Reconstruct only the public diff context, merging overlapping hunks backwards."""
    files = {}
    for rel in reversed(labs.AG01_PATCHES):
        parts = re.split(r"^--- (.+)\n\+\+\+ b/(.+)\n", (ROOT / rel).read_text(), flags=re.M)
        for old, path, diff in zip(parts[1::3], parts[2::3], parts[3::3]):
            if old == "/dev/null":
                continue
            lines = files.setdefault(path, [])
            hunks = []
            for line in diff.splitlines():
                m = HUNK_RE.match(line)
                if m:
                    hunks.append((int(m[3]) - 1, int(m[4] or "1"), []))
                elif line.startswith((" ", "-")):
                    hunks[-1][2].append(line[1:])
            for start, size, preimage in reversed(hunks):
                lines.extend(["// fixture"] * (start + size - len(lines)))
                lines[start:start + size] = preimage
    for path, lines in files.items():
        dest = workspace / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text("\n".join(lines) + "\n")


def _baseline_workspace(root: Path) -> Path:
    workspace = root / "workspace"
    (workspace / "board/opd2515/package").mkdir(parents=True)
    (workspace / "board/opd2515/patches/xnu-ipados27").mkdir(parents=True)
    (workspace / "work/UniXNU/scripts").mkdir(parents=True)
    (workspace / labs.BOARD_RELPATH).write_text(_baseline_board_text(), encoding="utf-8")
    targets = (
        ("board/opd2515/package/Opd2515DpuProbe.cpp", PATCH_DIR / "0001-display-wake.patch"),
        ("board/opd2515/package/KeyStoreProbe.cpp", PATCH_DIR / "xnu/KeyStoreProbe-bootargs.diff"),
        ("work/UniXNU/scripts/make-data-seed.py", PATCH_DIR / "0002-store-seed-parents.patch"),
    )
    for rel, patch in targets:
        text = _preimage_from_patch(patch.read_text(encoding="utf-8"))
        (workspace / rel).write_text(text, encoding="utf-8")
    series = (
        "# fixture series\n"
        "0050-ipados27-perf-strip-dev-overhead.patch\n"
        f"{labs.XNU_SERIES_ANCHOR}\n"
    )
    (workspace / labs.XNU_DIR_RELPATH / "series").write_text(series, encoding="utf-8")
    _driver_sources(workspace)
    _git_init_and_commit(workspace)
    return workspace


def _snapshot(root: Path) -> dict:
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*"))
        if path.is_file() and ".git" not in path.parts
    }


def _cli(release: Path, workspace: Path, *extra: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [
            sys.executable,
            "-B",
            str(SCRIPT),
            "--release-dir",
            str(release),
            "--workspace",
            str(workspace),
            *extra,
        ],
        capture_output=True,
        text=True,
        timeout=180,
    )


def _statuses(report: dict) -> dict:
    return {entry["name"]: entry["status"] for entry in report["patches"]}


class WeChatFixupAnalysisTests(unittest.TestCase):
    def test_applied_exactly_once_in_ipados_payload(self):
        report = labs.analyze_wechat_fixups(_board_text(APPLIED_ENTRIES))
        self.assertTrue(report["ok"])
        self.assertTrue(report["applied"])
        self.assertEqual(report["state"], "applied")
        self.assertTrue(report["in_ipados_payload"])
        self.assertEqual(report["count"], 21)
        self.assertEqual(report["expected_count"], 21)
        self.assertEqual(report["occurrences"], {RULE_0: 1, RULE_1: 1})
        self.assertEqual(report["payload_occurrences"], {RULE_0: 1, RULE_1: 1})
        self.assertEqual(report["positions"][RULE_0], [19])
        self.assertEqual(report["positions"][RULE_1], [20])
        self.assertEqual(report["errors"], [])
        self.assertEqual(report["locations"][RULE_0], [f'{PROFILE_TABLE}.text_fixups[19]'])
        self.assertEqual(report["locations"][RULE_1], [f'{PROFILE_TABLE}.text_fixups[20]'])

    def test_applied_is_independent_of_comment_lines(self):
        comment = (
            f'  # "{RULE_0}" is documented here only (16 KiB template -> 4 KiB page), ] not an entry\n'
            "  # WeChat 8.0.81 callback comment with a quote \" and a bracket ]\n"
        )
        text = _add_comment_after_payload_header(_board_text(APPLIED_ENTRIES), comment)
        report = labs.analyze_wechat_fixups(text)
        self.assertTrue(report["ok"], report["errors"])
        self.assertEqual(report["state"], "applied")
        self.assertEqual(report["count"], 21)
        self.assertEqual(report["occurrences"], {RULE_0: 1, RULE_1: 1})

        baseline_comment = _add_comment_after_payload_header(
            _baseline_board_text(), f'  # "{RULE_0}"\n  # "{RULE_1}"\n'
        )
        baseline = labs.analyze_wechat_fixups(baseline_comment)
        self.assertEqual(baseline["state"], "missing", baseline["errors"])
        self.assertEqual(baseline["count"], 19)
        self.assertEqual(baseline["occurrences"], {RULE_0: 0, RULE_1: 0})

    def test_parser_finds_payload_and_profile_lists(self):
        arrays = labs.parse_text_fixups(_baseline_board_text())
        by_table = {array["table_display"]: array for array in arrays}
        self.assertEqual(set(by_table), {"payload", PROFILE_TABLE})
        self.assertEqual(by_table["payload"]["entries"], ["default,1,aa,bb"])
        self.assertEqual(by_table[PROFILE_TABLE]["entries"], list(BASELINE_ENTRIES))
        self.assertEqual(by_table[PROFILE_TABLE]["start_line"], 7)
        self.assertEqual(by_table[PROFILE_TABLE]["end_line"], 521)

    def test_missing_rules_on_19_entry_baseline_is_ready_for_0004(self):
        report = labs.analyze_wechat_fixups(_board_text(BASELINE_ENTRIES))
        self.assertFalse(report["ok"])
        self.assertFalse(report["applied"])
        self.assertEqual(report["state"], "missing")
        self.assertEqual(report["count"], 19)
        self.assertFalse(report["in_ipados_payload"])
        self.assertEqual(report["occurrences"], {RULE_0: 0, RULE_1: 0})
        self.assertEqual(report["errors"], [])

    def test_one_rule_only_fails(self):
        for rule in RULES:
            with self.subTest(rule=rule[:24]):
                report = labs.analyze_wechat_fixups(
                    _board_text(BASELINE_ENTRIES + (rule,))
                )
                self.assertFalse(report["ok"])
                self.assertEqual(report["state"], "partial")
                self.assertFalse(report["in_ipados_payload"])
                self.assertEqual(report["count"], 20)
                self.assertTrue(report["errors"])
                self.assertIn("only one of the two", report["errors"][0])

    def test_duplicate_rule_fails(self):
        report = labs.analyze_wechat_fixups(
            _board_text(APPLIED_ENTRIES + (RULE_0,))
        )
        self.assertFalse(report["ok"])
        self.assertEqual(report["state"], "duplicate")
        self.assertEqual(report["occurrences"][RULE_0], 2)
        self.assertEqual(report["count"], 22)
        self.assertTrue(any("appears 2 times" in error for error in report["errors"]))

    def test_rules_only_in_default_payload_fail_wrong_location(self):
        report = labs.analyze_wechat_fixups(
            _board_text(BASELINE_ENTRIES, top=("default,1,aa,bb", *RULES))
        )
        self.assertFalse(report["ok"])
        self.assertFalse(report["applied"])
        self.assertEqual(report["state"], "wrong_location")
        self.assertFalse(report["in_ipados_payload"])
        self.assertEqual(report["payload_occurrences"], {RULE_0: 0, RULE_1: 0})
        self.assertEqual(report["count"], 19)
        self.assertEqual(len(report["errors"]), 2)
        self.assertTrue(all("outside the iPadOS payload" in error for error in report["errors"]))
        self.assertTrue(any("payload.text_fixups[1]" in loc for loc in report["locations"][RULE_0]))

    def test_rules_only_in_root_level_array_fail_wrong_location(self):
        report = labs.analyze_wechat_fixups(
            _board_text(BASELINE_ENTRIES, root=RULES)
        )
        self.assertFalse(report["ok"])
        self.assertEqual(report["state"], "wrong_location")
        self.assertFalse(report["in_ipados_payload"])
        self.assertTrue(any("<root>.text_fixups" in loc for loc in report["locations"][RULE_0]))

    def test_rules_in_macos_override_fail_wrong_location(self):
        text = _board_text(BASELINE_ENTRIES) + (
            '\n[os_overrides."macos-27.3-26C5035r".payload]\n'
            "text_fixups = [\n"
            f'  "{RULE_0}",\n'
            f'  "{RULE_1}",\n'
            "]\n"
        )
        report = labs.analyze_wechat_fixups(text)
        self.assertFalse(report["ok"])
        self.assertFalse(report["applied"])
        self.assertEqual(report["state"], "wrong_location")
        self.assertFalse(report["in_ipados_payload"])
        self.assertEqual(report["count"], 19)
        self.assertTrue(
            any('macos-27.3-26C5035r' in loc for loc in report["locations"][RULE_0])
        )

    def test_one_rule_in_payload_and_one_in_default_payload_fails(self):
        report = labs.analyze_wechat_fixups(
            _board_text(BASELINE_ENTRIES + (RULE_0,), top=("default,1,aa,bb", RULE_1))
        )
        self.assertFalse(report["ok"])
        self.assertFalse(report["applied"])
        self.assertEqual(report["state"], "wrong_location")
        self.assertFalse(report["in_ipados_payload"])
        self.assertEqual(report["occurrences"], {RULE_0: 1, RULE_1: 1})
        self.assertEqual(report["payload_occurrences"], {RULE_0: 1, RULE_1: 0})
        self.assertTrue(report["errors"])

    def test_rules_in_payload_plus_default_copy_fail_duplicate(self):
        report = labs.analyze_wechat_fixups(
            _board_text(APPLIED_ENTRIES, top=("default,1,aa,bb", RULE_0))
        )
        self.assertFalse(report["ok"])
        self.assertEqual(report["state"], "duplicate")
        self.assertEqual(report["occurrences"][RULE_0], 2)
        self.assertTrue(any("payload.text_fixups" in error for error in report["errors"]))

    def test_count_mismatch_with_both_rules_fails(self):
        short = FILLER_16[:15] + CONTEXT_ENTRIES + RULES
        self.assertEqual(len(short), 20)
        report = labs.analyze_wechat_fixups(_board_text(short))
        self.assertFalse(report["ok"])
        self.assertFalse(report["applied"])
        self.assertEqual(report["state"], "count_mismatch")
        self.assertEqual(report["count"], 20)
        self.assertTrue(any("expected 21" in error for error in report["errors"]))

    def test_unexpected_count_without_rules_fails(self):
        report = labs.analyze_wechat_fixups(_board_text(BASELINE_ENTRIES + ("extra,1,aa,bb",)))
        self.assertFalse(report["ok"])
        self.assertEqual(report["state"], "unexpected_count")
        self.assertEqual(report["count"], 20)
        self.assertTrue(any("expected the Build #51.7 baseline of 19" in error for error in report["errors"]))

    def test_missing_ipados_payload_fails(self):
        without_profile = labs.analyze_wechat_fixups(
            _board_text(BASELINE_ENTRIES, ipados=False, top=("default,1,aa,bb", *RULES))
        )
        self.assertFalse(without_profile["ok"])
        self.assertEqual(without_profile["state"], "missing_payload")
        self.assertTrue(any("missing [os_overrides" in error for error in without_profile["errors"]))

        no_key = labs.analyze_wechat_fixups(
            _board_text(BASELINE_ENTRIES, payload_text_fixups=False)
        )
        self.assertFalse(no_key["ok"])
        self.assertEqual(no_key["state"], "missing_payload")


class XnuSeriesTests(unittest.TestCase):
    def _series(self, entries=(), *, anchor=labs.XNU_SERIES_ANCHOR) -> str:
        lines = ["# fixture series", "0050-ipados27-perf-strip-dev-overhead.patch"]
        if anchor is not None:
            lines.append(anchor)
        lines.extend(entries)
        return "\n".join(lines) + "\n"

    def test_baseline_appends_all_six_after_anchor_in_order(self):
        text = self._series()
        report = labs.analyze_xnu_series(text)
        self.assertEqual(report["status"], "not_applied")
        self.assertEqual(report["to_append"], list(labs.XNU_PATCHES))
        self.assertTrue(report["needs_append"])
        self.assertFalse(report["already_applied"])
        self.assertTrue(report["order_ok"])
        self.assertEqual(report["anchor_line"], 3)
        self.assertEqual(report["present"], [])
        self.assertEqual(report["duplicates"], {})
        self.assertEqual(report["errors"], [])

        updated = labs.apply_series_entries(text, report["to_append"])
        final = labs.analyze_xnu_series(updated)
        self.assertTrue(final["already_applied"])
        self.assertEqual(final["status"], "already_applied")
        self.assertEqual(final["to_append"], [])
        entries = [value for _, value in labs.parse_series_entries(updated)]
        self.assertEqual(entries[-6:], list(labs.XNU_PATCHES))
        for name in labs.XNU_PATCHES:
            self.assertEqual(entries.count(name), 1)

    def test_partial_prefix_appends_only_missing_suffix(self):
        text = self._series(labs.XNU_PATCHES[:2])
        report = labs.analyze_xnu_series(text)
        self.assertEqual(report["status"], "partial")
        self.assertEqual(report["present"], list(labs.XNU_PATCHES[:2]))
        self.assertEqual(report["to_append"], list(labs.XNU_PATCHES[2:]))
        self.assertTrue(report["needs_append"])
        self.assertEqual(report["errors"], [])
        updated = labs.apply_series_entries(text, report["to_append"])
        final = labs.analyze_xnu_series(updated)
        self.assertTrue(final["already_applied"])
        for name in labs.XNU_PATCHES:
            self.assertEqual(updated.splitlines().count(name), 1)

    def test_complete_series_is_already_applied_and_not_modified(self):
        text = self._series(labs.XNU_PATCHES)
        report = labs.analyze_xnu_series(text)
        self.assertTrue(report["already_applied"])
        self.assertEqual(report["status"], "already_applied")
        self.assertEqual(report["to_append"], [])
        self.assertFalse(report["needs_append"])
        self.assertTrue(report["order_ok"])
        self.assertEqual(labs.apply_series_entries(text, report["to_append"]), text)

    def test_duplicates_fail_instead_of_being_rewritten(self):
        text = self._series((*labs.XNU_PATCHES, labs.XNU_PATCHES[0]))
        report = labs.analyze_xnu_series(text)
        self.assertEqual(report["status"], "conflict")
        self.assertFalse(report["already_applied"])
        self.assertEqual(report["to_append"], [])
        self.assertEqual(len(report["duplicates"][labs.XNU_PATCHES[0]]), 2)
        self.assertTrue(any("duplicates are not removed automatically" in error for error in report["errors"]))

    def test_wrong_order_fails(self):
        ordered = list(labs.XNU_PATCHES)
        ordered[-2], ordered[-1] = ordered[-1], ordered[-2]
        report = labs.analyze_xnu_series(self._series(ordered))
        self.assertEqual(report["status"], "conflict")
        self.assertFalse(report["order_ok"])
        self.assertFalse(report["already_applied"])
        self.assertTrue(any("appears before" in error for error in report["errors"]))

    def test_entry_before_anchor_fails(self):
        lines = [labs.XNU_PATCHES[0], labs.XNU_SERIES_ANCHOR, *labs.XNU_PATCHES[1:]]
        report = labs.analyze_xnu_series("\n".join(lines) + "\n")
        self.assertEqual(report["status"], "conflict")
        self.assertFalse(report["after_anchor"])
        self.assertTrue(any("appears before" in error for error in report["errors"]))

    def test_gap_in_prefix_fails_instead_of_reordering(self):
        report = labs.analyze_xnu_series(
            self._series((labs.XNU_PATCHES[0], labs.XNU_PATCHES[2]))
        )
        self.assertEqual(report["status"], "conflict")
        self.assertEqual(report["to_append"], [])
        self.assertTrue(any("missing earlier required entries" in error for error in report["errors"]))

    def test_missing_anchor_fails(self):
        report = labs.analyze_xnu_series(self._series(labs.XNU_PATCHES, anchor=None))
        self.assertEqual(report["status"], "conflict")
        self.assertTrue(any("anchor" in error for error in report["errors"]))

    def test_non_bare_relative_entry_fails(self):
        report = labs.analyze_xnu_series(self._series((f"../xnu/{labs.XNU_PATCHES[0]}",)))
        self.assertEqual(report["status"], "conflict")
        self.assertTrue(any("expected the bare filename" in error for error in report["errors"]))

    def test_apply_series_entries_handles_missing_trailing_newline(self):
        base = labs.XNU_SERIES_ANCHOR
        appended = labs.apply_series_entries(
            base, (labs.XNU_PATCHES[0], labs.XNU_PATCHES[1])
        )
        self.assertEqual(
            appended,
            base + "\n" + labs.XNU_PATCHES[0] + "\n" + labs.XNU_PATCHES[1] + "\n",
        )
        self.assertEqual(labs.apply_series_entries(base, ()), base)


@NEEDS_GIT
class GitPatchStateTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def _repo(self, files):
        root = self.root / "repo"
        for rel, content in files.items():
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        _git_init_and_commit(root)
        return root

    def test_replace_patch_roundtrip_and_conflict(self):
        root = self._repo({"f.txt": "one\ntwo\n"})
        patch = self.root / "replace.patch"
        patch.write_text(
            "--- a/f.txt\n+++ b/f.txt\n@@ -1,2 +1,2 @@\n-one\n+ONE\n two\n",
            encoding="utf-8",
        )
        self.assertEqual(labs.git_patch_state(root, patch)["status"], "not_applied")
        result = labs.run_git_apply(root, patch, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(labs.git_patch_state(root, patch)["status"], "already_applied")
        (root / "f.txt").write_text("one\nTWO\n", encoding="utf-8")
        conflict = labs.git_patch_state(root, patch)
        self.assertEqual(conflict["status"], "conflict")
        self.assertTrue(conflict["forward_detail"] or conflict["reverse_detail"])

    def test_append_patch_is_detected_as_already_applied(self):
        # Forward --check can also succeed for an append-shaped diff after it
        # was applied; reverse-first classification prevents duplicate lines.
        root = self._repo({"a.txt": "a\n"})
        patch = self.root / "append.patch"
        patch.write_text(
            "--- a/a.txt\n+++ b/a.txt\n@@ -1,1 +1,2 @@\n a\n+b\n",
            encoding="utf-8",
        )
        self.assertEqual(labs.git_patch_state(root, patch)["status"], "not_applied")
        result = labs.run_git_apply(root, patch, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        before = (root / "a.txt").read_text(encoding="utf-8")
        self.assertEqual(labs.git_patch_state(root, patch)["status"], "already_applied")
        self.assertEqual((root / "a.txt").read_text(encoding="utf-8"), before)

    def test_patch_path_parser_rejects_traversal(self):
        with self.assertRaises(ValueError):
            labs.parse_patch_target_paths(
                "--- a/../outside\n+++ b/../outside\n@@ -1 +1 @@\n-a\n+b\n"
            )
        with self.assertRaises(ValueError):
            labs.parse_patch_target_paths(
                "--- a//etc/passwd\n+++ b//etc/passwd\n@@ -1 +1 @@\n-a\n+b\n"
            )


class Patch0004Tests(unittest.TestCase):
    def test_patch_file_exists_rules_and_only_board_toml(self):
        self.assertTrue(PATCH_0004.is_file())
        raw = PATCH_0004.read_text(encoding="utf-8")
        self.assertEqual(labs.parse_patch_target_paths(raw), [labs.BOARD_RELPATH])
        diff_headers = [line for line in raw.splitlines() if line.startswith("diff --git ")]
        self.assertEqual(
            diff_headers,
            [f"diff --git a/{labs.BOARD_RELPATH} b/{labs.BOARD_RELPATH}"],
        )
        self.assertNotIn("--- /dev/null", raw)
        self.assertNotIn("+++ /dev/null", raw)
        for rule in RULES:
            self.assertEqual(raw.count(rule), 1, rule)
            self.assertIn(f'+  "{rule}",', raw)
        added = [
            line for line in raw.splitlines()
            if line.startswith("+") and not line.startswith("+++")
        ]
        removed = [
            line for line in raw.splitlines()
            if line.startswith("-") and not line.startswith("---")
        ]
        self.assertEqual(len(added), 12)
        self.assertEqual(removed, [])
        self.assertTrue(any(line.startswith("+  #") for line in added))
        self.assertIn("16 KiB", raw)
        self.assertIn("4 KiB", raw)

    @NEEDS_GIT
    def test_patch_applies_to_baseline_fixture_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp) / "workspace"
            (workspace / "board/opd2515").mkdir(parents=True)
            board = workspace / labs.BOARD_RELPATH
            board.write_text(_baseline_board_text(), encoding="utf-8")
            _git_init_and_commit(workspace)

            before_text = board.read_text(encoding="utf-8")
            before = labs.analyze_wechat_fixups(before_text)
            self.assertEqual(before["state"], "missing")
            self.assertEqual(before["count"], 19)
            self.assertEqual(labs.git_patch_state(workspace, PATCH_0004)["status"], "not_applied")

            result = labs.run_git_apply(workspace, PATCH_0004, check=False)
            self.assertEqual(result.returncode, 0, result.stderr)
            after_text = board.read_text(encoding="utf-8")
            after = labs.analyze_wechat_fixups(after_text)
            self.assertTrue(after["ok"], after["errors"])
            self.assertEqual(after["state"], "applied")
            self.assertEqual(after["count"], 21)
            self.assertTrue(after["in_ipados_payload"])
            self.assertEqual(after["positions"][RULE_0], [19])
            self.assertEqual(after["positions"][RULE_1], [20])
            self.assertEqual(labs.git_patch_state(workspace, PATCH_0004)["status"], "already_applied")

            arrays = {array["table_display"]: array for array in labs.parse_text_fixups(after_text)}
            self.assertEqual(arrays["payload"]["entries"], ["default,1,aa,bb"])
            self.assertEqual(arrays[PROFILE_TABLE]["entries"][-2:], list(RULES))
            self.assertEqual(len(arrays[PROFILE_TABLE]["entries"]), 21)


@NEEDS_GIT
class ApplyLabPatchesCliTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.release = _release_fixture(self.root)
        self.workspace = _baseline_workspace(self.root)

    def _series_entries(self):
        series = (self.workspace / labs.XNU_DIR_RELPATH / "series").read_text(encoding="utf-8")
        return [value for _, value in labs.parse_series_entries(series)]

    def test_clean_check_apply_idempotent_then_check(self):
        release_before = _snapshot(self.release)
        workspace_before = _snapshot(self.workspace)

        # 1. --check on the clean baseline fails and writes nothing.
        result = _cli(self.release, self.workspace, "--check", "--json")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        data = json.loads(result.stdout)
        self.assertFalse(data["ok"])
        self.assertEqual(data["mode"], "check")
        self.assertTrue(any(error.startswith("not applied:") for error in data["errors"]))
        self.assertEqual(_snapshot(self.workspace), workspace_before)
        self.assertEqual(_snapshot(self.release), release_before)
        self.assertEqual(_statuses(data)[labs.PATCH_0004], "not_applied")
        self.assertFalse(data["motion_nodes"]["ok"])
        self.assertEqual(data["wechat_fixups"]["state"], "missing")
        self.assertEqual(data["wechat_fixups"]["count"], 19)
        self.assertFalse(data["wechat_fixups"]["in_ipados_payload"])

        # 2. Apply from the clean baseline.
        result = _cli(self.release, self.workspace, "--json")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        data = json.loads(result.stdout)
        self.assertTrue(data["ok"], data["errors"])
        self.assertEqual(data["mode"], "apply")
        self.assertEqual(data["release_version"], "0.1.4-test")
        self.assertEqual(data["workspace"], str(self.workspace.resolve()))
        for field in ("ok", "workspace", "release_version", "patches", "xnu_series", "wechat_fixups", "errors"):
            self.assertIn(field, data)
        for entry in data["patches"]:
            for key in ("name", "target", "status", "sha256"):
                self.assertIn(key, entry)
        statuses = _statuses(data)
        for name in (
            labs.PATCH_0001,
            labs.PATCH_0002,
            labs.KEYSTORE_PATCH,
            labs.PATCH_0004,
            *labs.XNU_PATCHES,
        ):
            self.assertEqual(statuses[name], "applied", name)
        self.assertEqual(data["xnu_series"]["status"], "applied")
        self.assertEqual(data["xnu_series"]["appended_this_run"], list(labs.XNU_PATCHES))
        self.assertEqual(data["wechat_fixups"]["state"], "applied")
        self.assertEqual(data["wechat_fixups"]["count"], 23)
        self.assertTrue(data["fullscreen_fixups"]["ok"])
        self.assertTrue(data["motion_nodes"]["ok"])
        for name in (*labs.AG01_PATCHES, labs.FULLSCREEN_PATCH, labs.MOTION_PATCH):
            self.assertEqual(statuses[name], "applied")
        self.assertTrue(data["wechat_fixups"]["in_ipados_payload"])
        self.assertEqual(data["wechat_fixups"]["occurrences"], {RULE_0: 1, RULE_1: 1})
        self.assertEqual(data["skipped_patches"][0]["name"], labs.PATCH_0003)
        self.assertTrue(any(labs.PATCH_0003 in note for note in data["notes"]))
        self.assertEqual(data["errors"], [])
        self.assertEqual(_snapshot(self.release), release_before)

        # Verify every workspace artifact.
        board_text = (self.workspace / labs.BOARD_RELPATH).read_text(encoding="utf-8")
        arrays = {array["table_display"]: array for array in labs.parse_text_fixups(board_text)}
        self.assertEqual(arrays["payload"]["entries"], ["default,1,aa,bb"])
        self.assertEqual(len(arrays[PROFILE_TABLE]["entries"]), 23)
        self.assertEqual(arrays[PROFILE_TABLE]["entries"][-4:], list(labs.FULLSCREEN_RULES + RULES))
        for rule in RULES:
            self.assertEqual(board_text.count(rule), 1)

        entries = self._series_entries()
        positions = [entries.index(name) for name in labs.XNU_PATCHES]
        self.assertEqual(positions, sorted(positions))
        self.assertLess(entries.index(labs.XNU_SERIES_ANCHOR), positions[0])
        for name in labs.XNU_PATCHES:
            self.assertEqual(entries.count(name), 1)
            self.assertEqual(
                (self.workspace / labs.XNU_DIR_RELPATH / name).read_bytes(),
                (self.release / "patches/xnu" / name).read_bytes(),
            )

        dpu = (self.workspace / "board/opd2515/package/Opd2515DpuProbe.cpp").read_text(encoding="utf-8")
        self.assertEqual(
            dpu.count(
                "static void wakeBlFallbackAsync(thread_call_param_t, thread_call_param_t seqParam)"
            ),
            1,
        )
        self.assertNotIn(
            "static void wakeBlFallbackAsync(thread_call_param_t seqParam, thread_call_param_t)",
            dpu,
        )
        seed = (self.workspace / "work/UniXNU/scripts/make-data-seed.py").read_text(encoding="utf-8")
        self.assertEqual(seed.count("def prepare_store_parents(mount):"), 1)
        keystore = (self.workspace / "board/opd2515/package/KeyStoreProbe.cpp").read_text(encoding="utf-8")
        self.assertIn(
            "ios-auth-compat=1 ios-store-compat=1 unixnu-fp-pager=1", keystore
        )

        # 3. Applying again is a no-op reported as already_applied.
        applied_snapshot = _snapshot(self.workspace)
        result = _cli(self.release, self.workspace, "--json")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        data = json.loads(result.stdout)
        self.assertTrue(data["ok"], data["errors"])
        second_statuses = _statuses(data)
        self.assertEqual(set(second_statuses), set(statuses))
        for name, status in second_statuses.items():
            self.assertEqual(status, "already_applied", name)
        self.assertEqual(data["xnu_series"]["status"], "already_applied")
        self.assertEqual(data["xnu_series"]["appended_this_run"], [])
        self.assertEqual(_snapshot(self.workspace), applied_snapshot)
        entries = self._series_entries()
        for name in labs.XNU_PATCHES:
            self.assertEqual(entries.count(name), 1)
        self.assertEqual(seed.count("def prepare_store_parents(mount):"), 1)

        # 4. --check now passes and still writes nothing.
        result = _cli(self.release, self.workspace, "--check", "--json")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        data = json.loads(result.stdout)
        self.assertTrue(data["ok"], data["errors"])
        self.assertEqual(data["mode"], "check")
        self.assertEqual(_snapshot(self.workspace), applied_snapshot)

        human = _cli(self.release, self.workspace, "--check")
        self.assertEqual(human.returncode, 0, human.stdout + human.stderr)
        self.assertIn("PASS:", human.stdout)
        self.assertIn("already_applied", human.stdout)
        self.assertEqual(_snapshot(self.workspace), applied_snapshot)

    def test_partial_state_resumes_without_duplicating_0001_or_series(self):
        # Simulate an interrupted run: 0001 applied and 0056 copied + listed.
        result = labs.run_git_apply(
            self.workspace,
            self.release / "patches" / labs.PATCH_0001,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        xnu_dir = self.workspace / labs.XNU_DIR_RELPATH
        shutil.copy2(
            self.release / "patches/xnu" / labs.XNU_PATCHES[0],
            xnu_dir / labs.XNU_PATCHES[0],
        )
        series_path = xnu_dir / "series"
        series_path.write_text(
            series_path.read_text(encoding="utf-8") + labs.XNU_PATCHES[0] + "\n",
            encoding="utf-8",
        )

        result = _cli(self.release, self.workspace, "--check", "--json")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        data = json.loads(result.stdout)
        self.assertFalse(data["ok"])
        partial_statuses = _statuses(data)
        self.assertEqual(partial_statuses[labs.PATCH_0001], "already_applied")
        self.assertEqual(partial_statuses[labs.XNU_PATCHES[0]], "already_applied")
        self.assertEqual(partial_statuses[labs.PATCH_0002], "not_applied")
        self.assertEqual(data["xnu_series"]["status"], "partial")
        self.assertEqual(data["xnu_series"]["to_append"], list(labs.XNU_PATCHES[1:]))

        result = _cli(self.release, self.workspace, "--json")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        data = json.loads(result.stdout)
        self.assertTrue(data["ok"], data["errors"])
        statuses = _statuses(data)
        self.assertEqual(statuses[labs.PATCH_0001], "already_applied")
        self.assertEqual(statuses[labs.XNU_PATCHES[0]], "already_applied")
        self.assertEqual(statuses[labs.PATCH_0002], "applied")
        self.assertEqual(statuses[labs.PATCH_0004], "applied")
        self.assertEqual(data["xnu_series"]["status"], "applied")
        self.assertEqual(data["xnu_series"]["appended_this_run"], list(labs.XNU_PATCHES[1:]))
        self.assertEqual(data["wechat_fixups"]["state"], "applied")

        dpu = (self.workspace / "board/opd2515/package/Opd2515DpuProbe.cpp").read_text(encoding="utf-8")
        self.assertEqual(
            dpu.count(
                "static void wakeBlFallbackAsync(thread_call_param_t, thread_call_param_t seqParam)"
            ),
            1,
        )
        seed = (self.workspace / "work/UniXNU/scripts/make-data-seed.py").read_text(encoding="utf-8")
        self.assertEqual(seed.count("def prepare_store_parents(mount):"), 1)
        entries = self._series_entries()
        for name in labs.XNU_PATCHES:
            self.assertEqual(entries.count(name), 1)
        positions = [entries.index(name) for name in labs.XNU_PATCHES]
        self.assertEqual(positions, sorted(positions))

        result = _cli(self.release, self.workspace, "--check", "--json")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(json.loads(result.stdout)["ok"])

    def test_motion_patch_must_be_pinned(self):
        before = _snapshot(self.workspace)
        patch = self.release / labs.MOTION_PATCH
        patch.write_bytes(patch.read_bytes().replace(b"0xff00", b"0xffff"))
        report = labs.apply_lab_patches(self.release, self.workspace)
        self.assertFalse(report["ok"])
        self.assertFalse(report["motion_nodes"]["ok"])
        self.assertEqual(before, _snapshot(self.workspace))

    def test_motion_node_collision_stops_before_any_write(self):
        board = self.workspace / labs.BOARD_RELPATH
        board.write_text(board.read_text() + f'[os_overrides."{PROFILE}".adt.arm-io.accel.u32]\n')
        before = _snapshot(self.workspace)
        report = labs.apply_lab_patches(self.release, self.workspace)
        self.assertFalse(report["ok"])
        self.assertFalse(report["motion_nodes"]["ok"])
        self.assertEqual(before, _snapshot(self.workspace))

    def test_upgrade_fullscreen_board_changes_only_the_motion_nodes(self):
        self.assertTrue(labs.apply_lab_patches(self.release, self.workspace)["ok"])
        expected = _snapshot(self.workspace)
        undone = labs.run_git_apply(self.workspace, self.release / labs.MOTION_PATCH,
                                    reverse=True, check=False)
        self.assertEqual(undone.returncode, 0)
        before = _snapshot(self.workspace)
        report = labs.apply_lab_patches(self.release, self.workspace, check=True)
        self.assertFalse(report["motion_nodes"]["ok"])
        self.assertEqual(report["pending"], [labs.MOTION_PATCH])
        self.assertEqual(before, _snapshot(self.workspace))
        result = labs.apply_lab_patches(self.release, self.workspace)
        self.assertTrue(result["ok"], result["errors"])
        self.assertTrue(result["motion_nodes"]["ok"])
        self.assertEqual(expected, _snapshot(self.workspace))

    def test_corrupt_display_input_stops_before_any_write(self):
        before = _snapshot(self.workspace)
        src = self.release / labs.FULLSCREEN_PATCH
        src.write_text(src.read_text().replace(labs.FULLSCREEN_RULES[1], "bad"))
        result = _cli(self.release, self.workspace, "--json")
        self.assertEqual(result.returncode, 1)
        self.assertIn("modified release patch", result.stdout)
        self.assertEqual(_snapshot(self.workspace), before)

    def test_resume_existing_wechat_only(self):
        r = labs.run_git_apply(self.workspace, PATCH_0004, check=False)
        self.assertEqual(r.returncode, 0)
        result = _cli(self.release, self.workspace, "--json")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        data = json.loads(result.stdout)
        self.assertTrue(data["fullscreen_fixups"]["ok"])
        self.assertEqual(_statuses(data)[labs.PATCH_0004], "already_applied")
        self.assertEqual(_statuses(data)[labs.FULLSCREEN_PATCH], "applied")

    def test_wrong_location_board_fails_without_writing_anything(self):
        board = self.workspace / labs.BOARD_RELPATH
        baseline = _baseline_board_text()
        top = (
            "[payload]\n"
            "text_fixups = [\n"
            '  "default,1,aa,bb",\n'
            f'  "{RULE_0}",\n'
            f'  "{RULE_1}",\n'
            "]\n"
        )
        old_top = (
            "[payload]\n"
            "text_fixups = [\n"
            '  "default,1,aa,bb",\n'
            "]\n"
        )
        self.assertEqual(baseline.count(old_top), 1)
        board.write_text(baseline.replace(old_top, top, 1), encoding="utf-8")
        before = _snapshot(self.workspace)

        result = _cli(self.release, self.workspace, "--json")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        data = json.loads(result.stdout)
        self.assertFalse(data["ok"])
        self.assertEqual(data["wechat_fixups"]["state"], "wrong_location")
        self.assertFalse(data["wechat_fixups"]["in_ipados_payload"])
        self.assertTrue(
            any("outside the iPadOS payload" in error for error in data["errors"])
        )
        self.assertEqual(_statuses(data)[labs.PATCH_0004], "conflict")
        self.assertEqual(_statuses(data)[labs.PATCH_0001], "not_applied")
        self.assertEqual(_statuses(data)[labs.XNU_PATCHES[0]], "not_applied")
        # Nothing at all was written: no partial 0001/0002/XNU changes.
        self.assertEqual(_snapshot(self.workspace), before)
        self.assertFalse((self.workspace / labs.XNU_DIR_RELPATH / labs.XNU_PATCHES[0]).exists())
        self.assertNotIn(labs.XNU_PATCHES[0], self._series_entries())

    def test_git_context_conflict_blocks_all_writes(self):
        dpu_path = self.workspace / "board/opd2515/package/Opd2515DpuProbe.cpp"
        dpu_path.write_text(
            dpu_path.read_text(encoding="utf-8").replace(
                "static void wakeBlFallbackAsync(thread_call_param_t seqParam, thread_call_param_t) {",
                "static void wakeBlFallbackAsync(thread_call_param_t changed, thread_call_param_t) {",
            ),
            encoding="utf-8",
        )
        before = _snapshot(self.workspace)
        series_before = (self.workspace / labs.XNU_DIR_RELPATH / "series").read_text(
            encoding="utf-8"
        )

        result = _cli(self.release, self.workspace, "--json")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        data = json.loads(result.stdout)
        self.assertFalse(data["ok"])
        statuses = _statuses(data)
        self.assertEqual(statuses[labs.PATCH_0001], "conflict")
        self.assertEqual(statuses[labs.PATCH_0002], "not_applied")
        self.assertEqual(statuses[labs.XNU_PATCHES[0]], "not_applied")
        self.assertEqual(statuses[labs.PATCH_0004], "not_applied")
        self.assertTrue(any("0001-display-wake.patch" in e for e in data["errors"]))
        self.assertTrue(
            any("cannot apply or reverse-apply" in e for e in data["errors"])
        )
        # A context conflict in 0001 must not leave 0002/XNU/0004 half-applied.
        self.assertEqual(_snapshot(self.workspace), before)
        self.assertEqual(
            (self.workspace / labs.XNU_DIR_RELPATH / "series").read_text(encoding="utf-8"),
            series_before,
        )
        self.assertFalse((self.workspace / labs.XNU_DIR_RELPATH / labs.XNU_PATCHES[0]).exists())


if __name__ == "__main__":
    unittest.main()
