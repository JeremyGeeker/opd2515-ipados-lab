#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""Apply and verify the OPD2515 iPadOS Lab increments on a Build #51.7 workspace.

This is the post-Build-#51.7 companion to the upstream flasher's
``apply_build50_patches.py``.  It is host-only, offline and Python 3.9+
stdlib-only: it never talks to a device, never accesses the network and never
writes inside ``--release-dir``.

Increments managed here, in application order:

  * ``patches/0001-display-wake.patch``              -> workspace root
  * ``patches/0002-store-seed-parents.patch``        -> ``work/UniXNU``
  * ``patches/xnu/0056..0061``                       -> copied into
    ``board/opd2515/patches/xnu-ipados27/`` and appended, once and in order
    after ``0055-opd2515-ipados27-cs-lazy-lock-shard.patch``, to
    ``board/opd2515/patches/xnu-ipados27/series``
  * ``patches/xnu/KeyStoreProbe-bootargs.diff``      -> workspace root
  * ``patches/0004-wechat-8.0.81-text-fixups.patch`` -> ``board/opd2515/board.toml``
    (the two WeChat 8.0.81 rules appended to the *iPadOS payload*
    ``text_fixups`` array, never the default/macOS array)
  * ``patches/fullscreen/auto-canvas-24A446.patch`` -> the same iPadOS profile
  * audio-ram 01 through 03 and ag01 04 -> the board drivers
  * ``patches/nt04/motion-nodes.patch`` -> iPadOS accel and gyro nodes

``patches/0003-apple-auth-store-guid-align.patch`` is intentionally not applied
to the Build #51.7 workspace: the verified AppleAuthStore ``opd2515-phase2``
branch already carries that GUID-alignment fix at commit ``808f303`` (upstream
PR #13).  Build AppleAuthStore from that branch as described in
INSTALL_FROM_ZERO.md section 6.1.

Usage::

    python3 apply_lab_patches.py --release-dir <release> --workspace <WORK>
    python3 apply_lab_patches.py --release-dir <release> --workspace <WORK> --check
    python3 apply_lab_patches.py --release-dir <release> --workspace <WORK> --json

``--release-dir`` defaults to the release/repository root three levels above
this script.

Behaviour:
  * Apply mode is idempotent.  Git patches are classified with
    ``git apply --reverse --check`` first (already applied) and then
    ``git apply --check`` (ready to apply); anything else is an explicit
    conflict.  XNU copies are compared byte-for-byte and the series is checked
    for duplicates/order; only missing entries are appended.
  * The two WeChat rules are validated by content in the iPadOS payload
    ``text_fixups`` array: both present exactly once and no copies elsewhere
    with 21 entries before fullscreen and 23 after it. Both missing from a
    19-entry baseline is "ready for 0004"; one rule, duplicates, rules in the
    wrong profile, or an unexpected count are hard errors.
  * Every action is preflighted before any write.  If a write or the final
    re-verification fails, files touched by this invocation are restored
    (rolled back).  Partial states that are safely completable (for example
    0001 already applied, or 0056/0057 already at the end of the series) are
    resumed without repeating work.
  * ``--check`` leaves the workspace and release untouched. The overlapping
    ag01 driver series and dependent fullscreen patch use a temporary copy; it exits 0 only when every increment is already in its
    final verified state.

Exit codes: 0 = ok; 1 = validation/apply failure; 2 = CLI/path usage error.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath
from typing import Any, Dict, List, Optional, Sequence, Tuple

EXIT_OK = 0
EXIT_FAILURE = 1
EXIT_USAGE = 2

IPADOS_PROFILE = "ipados-27.0.1-24A446"
IPADOS_PAYLOAD_TABLE: Tuple[str, ...] = ("os_overrides", IPADOS_PROFILE, "payload")

WECHAT_RULES: Tuple[str, ...] = (
    "WeChat,16484000,cc2300d18c1140d1fe030daa8d0140f9,cc2300d18c0540d1fe030daa8d0140f9",
    "WeChat,16484010,ebff9f926b3140918c010b8a,8c7fff101f2003d51f2003d5",
)
FULLSCREEN_RULES = (
    "dyld_shared_cache_arm64e.36,456bcc8,f62100374100e094f40300aa20030034,96000036605640f9a02dffb50c010014",
    "dyld_shared_cache_arm64e.36,456bcd8,3a00e094401ca24e611ca34e,140300343900e0941c000014",
)
FULLSCREEN_PATCH = "patches/fullscreen/auto-canvas-24A446.patch"
MOTION_PATCH = "patches/nt04/motion-nodes.patch"
AG01_PATCHES = (
    "patches/audio-ram/01-adsp-wpss.patch",
    "patches/audio-ram/02-audio-wake.patch",
    "patches/audio-ram/03-mic-gain.patch",
    "patches/ag01/04-gles01.patch",
)
BOARD_DIGESTS = {
    MOTION_PATCH: "89d8d914b82906c07a1fd5fcbbab107ec57336870cd60a53acec4948e7ea3970",
    "patches/audio-ram/01-adsp-wpss.patch": "2107ed8500aaf66f4dd0876234bb6a4cdd429fe29d165cfd6218625424904895",
    "patches/audio-ram/02-audio-wake.patch": "607801def74fc239327c51abe6cad49584d38ae7cb0c7b0249a193f645b62dc0",
    "patches/audio-ram/03-mic-gain.patch": "be4d9112641c57414fdab27d6f97c9fda147e0562fcf795fb88dc23dce4ddb35",
    "patches/ag01/04-gles01.patch": "e5612682bdeb7be17bbdb1b896d4f19c3e0080370a11416721669eb6e1eaf71f",
    "patches/fullscreen/auto-canvas-24A446.patch": "1abc59e586a8b3b1ea5f3007311e13fd6c5b7e46a5ddf1894be114d37d103098",
}
FINAL_FIXUPS = 23
BASELINE_TEXT_FIXUPS_COUNT = 19
EXPECTED_TEXT_FIXUPS_COUNT = 21

PATCH_0001 = "0001-display-wake.patch"
PATCH_0002 = "0002-store-seed-parents.patch"
PATCH_0003 = "0003-apple-auth-store-guid-align.patch"
PATCH_0004 = "0004-wechat-8.0.81-text-fixups.patch"
KEYSTORE_PATCH = "KeyStoreProbe-bootargs.diff"

XNU_PATCHES: Tuple[str, ...] = (
    "0056-opd2515-apple-auth-store-inject.patch",
    "0057-opd2515-csops-entitlements-teamid.patch",
    "0058-opd2515-vmm-hide-expand.patch",
    "0059-opd2515-apple-auth-store-mount.patch",
    "0060-opd2515-jetpack-cache-sandbox.patch",
    "0061-opd2515-launchservices-index-rebuild.patch",
)
XNU_SERIES_ANCHOR = "0055-opd2515-ipados27-cs-lazy-lock-shard.patch"
XNU_DIR_RELPATH = Path("board/opd2515/patches/xnu-ipados27")
XNU_DIR_POSIX = "board/opd2515/patches/xnu-ipados27"
BOARD_RELPATH = "board/opd2515/board.toml"

GIT_PATCH_SPECS: Dict[str, Dict[str, Any]] = {
    PATCH_0001: {
        "name": PATCH_0001,
        "rel": "patches/0001-display-wake.patch",
        "target_root": ".",
        "expected_files": ("board/opd2515/package/Opd2515DpuProbe.cpp",),
    },
    PATCH_0002: {
        "name": PATCH_0002,
        "rel": "patches/0002-store-seed-parents.patch",
        "target_root": "work/UniXNU",
        "expected_files": ("scripts/make-data-seed.py",),
    },
    KEYSTORE_PATCH: {
        "name": KEYSTORE_PATCH,
        "rel": "patches/xnu/KeyStoreProbe-bootargs.diff",
        "target_root": ".",
        "expected_files": ("board/opd2515/package/KeyStoreProbe.cpp",),
    },
    PATCH_0004: {
        "name": PATCH_0004,
        "rel": "patches/0004-wechat-8.0.81-text-fixups.patch",
        "target_root": ".",
        "expected_files": (BOARD_RELPATH,),
    },
}

PATCH_OUTPUT_ORDER: Tuple[str, ...] = (
    PATCH_0001,
    PATCH_0002,
    *XNU_PATCHES,
    KEYSTORE_PATCH,
    PATCH_0004,
    *AG01_PATCHES,
    FULLSCREEN_PATCH,
    MOTION_PATCH,
)

SKIPPED_PATCHES: Tuple[Dict[str, str], ...] = (
    {
        "name": PATCH_0003,
        "status": "external",
        "handled_by": "AppleAuthStore branch opd2515-phase2 @ 808f30363e053c0cc85ffdbd89b9cb2bf82c053b",
        "reason": (
            "The verified AppleAuthStore opd2515-phase2 branch already carries the GUID alignment fix "
            "(upstream PR #13); this patch is not applied to the Build #51.7 workspace. "
            "Build AppleAuthStore from that branch (INSTALL_FROM_ZERO.md section 6.1)."
        ),
    },
)

NOTES: Tuple[str, ...] = (
    (
        "0003-apple-auth-store-guid-align.patch is supplied by the AppleAuthStore branch "
        "opd2515-phase2 @ 808f303 (upstream PR #13) and is intentionally skipped here; "
        "no workspace patch is applied for it."
    ),
    (
        "Host-only and offline: apply mode modifies only files under --workspace; "
        "the release directory is read-only input. --check writes nothing."
    ),
)

GIT_BINARY_RE = re.compile(r"^(?:GIT binary patch|Binary files .* differ)$", re.MULTILINE)
HEX64_RE = re.compile(r"\b[0-9a-fA-F]{64}\b")


class TomlScanError(ValueError):
    """Raised when the small board.toml text_fixups scanner cannot parse a list."""


class ApplyError(RuntimeError):
    """Raised when executing a preflighted action fails."""


# ---------------------------------------------------------------------------
# Small shared helpers
# ---------------------------------------------------------------------------

def default_release_dir() -> Path:
    """Return the release/repository root three levels above this script."""
    return Path(__file__).resolve().parents[3]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def _git_env() -> Dict[str, str]:
    env = os.environ.copy()
    env["LC_ALL"] = "C"
    env["GIT_TERMINAL_PROMPT"] = "0"
    return env


def _git_message(result: subprocess.CompletedProcess) -> str:
    text = (result.stderr or result.stdout or "").strip()
    return text if text else "(no output)"


def run_git_apply(
    target_dir: Path,
    patch_path: Path,
    *,
    check: bool,
    reverse: bool = False,
) -> subprocess.CompletedProcess:
    """Run ``git -C <target_dir> apply [--check] [--reverse] <patch>``."""
    cmd = ["git", "-C", str(target_dir), "apply"]
    if check:
        cmd.append("--check")
    if reverse:
        cmd.append("--reverse")
    cmd.append(str(patch_path))
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        env=_git_env(),
        timeout=120,
    )


def git_patch_state(target_dir: Path, patch_path: Path) -> Dict[str, str]:
    """Classify a patch against a working tree without modifying it.

    ``--reverse --check`` is tried first: a patch whose post-image is already
    present is reported as ``already_applied`` even for append-shaped diffs
    where a forward ``--check`` could also succeed (and would duplicate lines).
    """
    try:
        reverse = run_git_apply(target_dir, patch_path, check=True, reverse=True)
    except (OSError, subprocess.SubprocessError) as exc:
        return {
            "status": "conflict",
            "forward_detail": "",
            "reverse_detail": f"git apply --reverse --check could not run: {exc}",
        }
    if reverse.returncode == 0:
        return {"status": "already_applied", "forward_detail": "", "reverse_detail": ""}
    try:
        forward = run_git_apply(target_dir, patch_path, check=True)
    except (OSError, subprocess.SubprocessError) as exc:
        return {
            "status": "conflict",
            "forward_detail": f"git apply --check could not run: {exc}",
            "reverse_detail": _git_message(reverse),
        }
    if forward.returncode == 0:
        return {"status": "not_applied", "forward_detail": "", "reverse_detail": ""}
    return {
        "status": "conflict",
        "forward_detail": _git_message(forward),
        "reverse_detail": _git_message(reverse),
    }


def _safe_patch_relpath(raw: str) -> str:
    rel = raw.strip()
    if not rel or rel in (".", ".."):
        raise ValueError(f"unsafe empty patch path: {raw!r}")
    pure = PurePosixPath(rel)
    if pure.is_absolute() or ".." in pure.parts:
        raise ValueError(f"unsafe patch path {rel!r} (absolute or parent traversal)")
    return pure.as_posix()


def parse_patch_target_paths(patch_text: str) -> List[str]:
    """Extract and de-duplicate target paths from ``---``/``+++``/``diff --git`` headers.

    Only regular text-diff paths are accepted; absolute paths and ``..``
    components are rejected so a malformed patch cannot touch unrelated files.
    """
    paths: List[str] = []

    def add(raw: str) -> None:
        rel = _safe_patch_relpath(raw)
        if rel not in paths:
            paths.append(rel)

    lines = patch_text.splitlines()
    for idx, line in enumerate(lines):
        if line.startswith("diff --git "):
            parts = line.split()
            if len(parts) >= 4:
                for token in (parts[2], parts[3]):
                    if token == "/dev/null":
                        continue
                    if token.startswith(("a/", "b/")):
                        token = token[2:]
                    add(token)
        if line.startswith("--- ") and idx + 1 < len(lines) and lines[idx + 1].startswith("+++ "):
            for raw in (line[4:], lines[idx + 1][4:]):
                raw = raw.split("\t")[0].strip()
                if not raw or raw == "/dev/null":
                    continue
                if raw.startswith(("a/", "b/")):
                    raw = raw[2:]
                add(raw)
    return paths


def parse_xnu_readme_hashes(readme_text: str, names: Sequence[str]) -> Dict[str, str]:
    """Read SHA-256 values for ``names`` from the Markdown table in patches/xnu/README.md."""
    wanted = set(names)
    found: Dict[str, str] = {}
    for line in readme_text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        for name in wanted:
            if name in found or name not in stripped:
                continue
            match = HEX64_RE.search(stripped)
            if match:
                found[name] = match.group(0).lower()
    return found


def read_release_version(release_dir: Path) -> Optional[str]:
    """Optionally read ``version`` from ``<release>/manifest.json``."""
    manifest = release_dir / "manifest.json"
    if not manifest.is_file():
        return None
    try:
        document = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return None
    if isinstance(document, dict):
        version = document.get("version")
        if isinstance(version, (str, int, float)):
            return str(version)
    return None


# ---------------------------------------------------------------------------
# board.toml text_fixups / WeChat rule analysis
# ---------------------------------------------------------------------------

def _strip_toml_comment(line: str) -> str:
    """Remove a trailing ``#`` comment, respecting single/double quoted strings."""
    quote: Optional[str] = None
    escaped = False
    for idx, char in enumerate(line):
        if quote is not None:
            if quote == '"':
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == '"':
                    quote = None
            elif char == "'":
                quote = None
        else:
            if char in ('"', "'"):
                quote = char
            elif char == "#":
                return line[:idx]
    return line


def _split_toml_key_path(header_content: str) -> Tuple[str, ...]:
    """Split a TOML table header such as ``os_overrides."x".payload`` into key segments."""
    parts: List[str] = []
    buf: List[str] = []
    quote: Optional[str] = None
    escaped = False
    for char in header_content:
        if quote is not None:
            if quote == '"':
                if escaped:
                    buf.append(char)
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == '"':
                    quote = None
                else:
                    buf.append(char)
            elif char == "'":
                quote = None
            else:
                buf.append(char)
        else:
            if char in ('"', "'"):
                quote = char
            elif char == ".":
                parts.append("".join(buf).strip())
                buf = []
            else:
                buf.append(char)
    parts.append("".join(buf).strip())
    return tuple(parts)


def _table_header(line: str) -> Optional[Tuple[str, ...]]:
    stripped = _strip_toml_comment(line).strip()
    if not stripped.startswith("["):
        return None
    if stripped.startswith("[["):
        if not stripped.endswith("]]"):
            return None
        content = stripped[2:-2].strip()
    else:
        if not stripped.endswith("]"):
            return None
        content = stripped[1:-1].strip()
    if not content or content[0] in ('"', "'", "{", "["):
        return None
    return _split_toml_key_path(content)


def format_table_path(path: Tuple[str, ...]) -> str:
    if not path:
        return "<root>"
    parts: List[str] = []
    for segment in path:
        if re.fullmatch(r"[A-Za-z0-9_-]+", segment):
            parts.append(segment)
        else:
            parts.append(json.dumps(segment))
    return ".".join(parts)


def _scan_string_array(
    lines: List[str], start_line: int, start_col: int
) -> Tuple[List[str], int]:
    """Scan a TOML array starting just after ``[`` and return (entries, end_line).

    Only string entries at the top level of the array are counted.  Comments
    (including quoted rule-like text inside them) and nested arrays are ignored.
    """
    entries: List[str] = []
    depth = 1
    line_idx = start_line
    col = start_col
    quote: Optional[str] = None
    buf: List[str] = []
    escaped = False
    while line_idx < len(lines):
        line = lines[line_idx]
        while col < len(line):
            char = line[col]
            if quote is not None:
                if quote == '"':
                    if escaped:
                        escaped = False
                        mapping = {
                            "n": "\n",
                            "t": "\t",
                            "r": "\r",
                            "b": "\b",
                            "f": "\f",
                            '"': '"',
                            "\\": "\\",
                            "/": "/",
                        }
                        buf.append(mapping.get(char, char))
                    elif char == "\\":
                        escaped = True
                    elif char == '"':
                        if depth == 1:
                            entries.append("".join(buf))
                        quote = None
                        buf = []
                    else:
                        buf.append(char)
                else:
                    if char == "'":
                        if depth == 1:
                            entries.append("".join(buf))
                        quote = None
                        buf = []
                    else:
                        buf.append(char)
            else:
                if char == "#":
                    break
                if char in ('"', "'"):
                    quote = char
                    buf = []
                elif char == "[":
                    depth += 1
                elif char == "]":
                    depth -= 1
                    if depth == 0:
                        return entries, line_idx
                # commas, whitespace and any non-string tokens are ignored
            col += 1
        line_idx += 1
        col = 0
    raise TomlScanError(f"unterminated array starting at line {start_line + 1}")


def parse_text_fixups(text: str) -> List[Dict[str, Any]]:
    """Return every ``text_fixups = [...]`` array in a board.toml-like document.

    Each result records the enclosing table path (a tuple of unquoted key
    segments), its display form, the string entries (comments excluded) and the
    1-based start/end line numbers.
    """
    lines = text.splitlines()
    results: List[Dict[str, Any]] = []
    current_table: Tuple[str, ...] = ()
    idx = 0
    while idx < len(lines):
        line = lines[idx]
        header = _table_header(line)
        if header is not None:
            current_table = header
            idx += 1
            continue
        stripped = _strip_toml_comment(line)
        match = re.match(r"^\s*text_fixups\s*=\s*\[", stripped)
        if match:
            entries, end_line = _scan_string_array(lines, idx, match.end())
            results.append(
                {
                    "table": current_table,
                    "table_display": format_table_path(current_table),
                    "entries": entries,
                    "start_line": idx + 1,
                    "end_line": end_line + 1,
                }
            )
            idx = end_line + 1
            continue
        idx += 1
    return results


def _empty_wechat_report() -> Dict[str, Any]:
    return {
        "rules": list(WECHAT_RULES),
        "count": None,
        "expected_count": EXPECTED_TEXT_FIXUPS_COUNT,
        "baseline_count": BASELINE_TEXT_FIXUPS_COUNT,
        "state": "missing_payload",
        "applied": False,
        "ok": False,
        "in_ipados_payload": False,
        "occurrences": {rule: 0 for rule in WECHAT_RULES},
        "payload_occurrences": {rule: 0 for rule in WECHAT_RULES},
        "positions": {rule: [] for rule in WECHAT_RULES},
        "locations": {rule: [] for rule in WECHAT_RULES},
        "errors": [],
    }


def analyze_wechat_fixups(text: str) -> Dict[str, Any]:
    """Validate the two WeChat 8.0.81 rules in the iPadOS payload text_fixups.

    States:
      * ``applied``          both rules exactly once in the iPadOS payload array,
                             nowhere else, with 21 entries or 23 after fullscreen;
      * ``missing``          neither rule appears anywhere and the payload list has
                             the 19-entry baseline (safe to apply 0004);
      * ``partial``          exactly one rule is present in the payload;
      * ``duplicate``        a rule appears more than once anywhere;
      * ``wrong_location``   a rule appears only outside the iPadOS payload array
                             (for example the default ``[payload]`` or a macOS
                             override);
      * ``count_mismatch``   both rules are correct but the total is not 21;
      * ``unexpected_count`` no rules and a non-19 payload count;
      * ``missing_payload``  the iPadOS payload text_fixups array is absent or
                             unparseable.
    """
    report = _empty_wechat_report()
    try:
        arrays = parse_text_fixups(text)
    except TomlScanError as exc:
        report["state"] = "invalid"
        report["errors"].append(
            f"board.toml: cannot parse text_fixups arrays: {exc}. "
            "Hint: restore the Build #51.7 board.toml before re-running."
        )
        return report

    for rule in WECHAT_RULES:
        for array in arrays:
            for entry_idx, entry in enumerate(array["entries"]):
                if entry == rule:
                    report["occurrences"][rule] += 1
                    report["locations"][rule].append(
                        f"{array['table_display']}.text_fixups[{entry_idx}]"
                    )

    payload_arrays = [a for a in arrays if a["table"] == IPADOS_PAYLOAD_TABLE]
    if not payload_arrays:
        report["state"] = "missing_payload"
        report["errors"].append(
            'board.toml: missing [os_overrides."ipados-27.0.1-24A446".payload].text_fixups. '
            "Hint: use the Build #51.7 baseline board.toml; the default [payload] text_fixups "
            "list is replaced by the iPadOS override."
        )
        return report
    if len(payload_arrays) > 1:
        report["state"] = "invalid"
        lines = ", ".join(str(a["start_line"]) for a in payload_arrays)
        report["errors"].append(
            'board.toml: multiple text_fixups keys in [os_overrides."ipados-27.0.1-24A446".payload] '
            f"(lines {lines}). Hint: restore the single baseline list."
        )
        return report

    payload = payload_arrays[0]
    payload_entries = payload["entries"]
    report["count"] = len(payload_entries)
    for rule in WECHAT_RULES:
        positions = [i for i, entry in enumerate(payload_entries) if entry == rule]
        report["positions"][rule] = positions
        report["payload_occurrences"][rule] = len(positions)
    report["in_ipados_payload"] = all(
        report["payload_occurrences"][rule] >= 1 for rule in WECHAT_RULES
    )

    duplicate_rules = [rule for rule in WECHAT_RULES if report["occurrences"][rule] > 1]
    if duplicate_rules:
        report["state"] = "duplicate"
        for rule in duplicate_rules:
            report["errors"].append(
                f"WeChat rule appears {report['occurrences'][rule]} times (must be exactly once): {rule}; "
                f"locations: {', '.join(report['locations'][rule])}. Hint: keep one copy in "
                '[os_overrides."ipados-27.0.1-24A446".payload].text_fixups and remove any duplicate or copy '
                "from the default [payload] / macOS override lists."
            )
        return report

    wrong_location_rules = [
        rule
        for rule in WECHAT_RULES
        if report["occurrences"][rule] == 1 and report["payload_occurrences"][rule] == 0
    ]
    if wrong_location_rules:
        report["state"] = "wrong_location"
        for rule in wrong_location_rules:
            report["errors"].append(
                f"WeChat rule is present outside the iPadOS payload text_fixups array: {rule}; "
                f"found at {', '.join(report['locations'][rule])}. Hint: profiles.py replaces the whole "
                'list with the iPadOS override, so the rule must be in '
                '[os_overrides."ipados-27.0.1-24A446".payload].text_fixups (not the default [payload] '
                "and not a macOS override)."
            )
        return report

    in_payload_count = sum(report["payload_occurrences"][rule] for rule in WECHAT_RULES)
    if 0 < in_payload_count < len(WECHAT_RULES):
        report["state"] = "partial"
        missing_rules = [rule for rule in WECHAT_RULES if report["payload_occurrences"][rule] == 0]
        report["errors"].append(
            "only one of the two WeChat 8.0.81 rules is present in the iPadOS payload text_fixups; "
            f"missing: {', '.join(missing_rules)}. Hint: apply patches/{PATCH_0004} or add both rules "
            f"together at the end of the list (expected total {EXPECTED_TEXT_FIXUPS_COUNT})."
        )
        return report

    if in_payload_count == 0:
        if report["count"] == BASELINE_TEXT_FIXUPS_COUNT:
            report["state"] = "missing"
            return report
        report["state"] = "unexpected_count"
        report["errors"].append(
            f"iPadOS payload text_fixups has {report['count']} entries before the WeChat rules; expected "
            f"the Build #51.7 baseline of {BASELINE_TEXT_FIXUPS_COUNT} with both rules absent. "
            "Hint: restore the baseline list before applying 0004; refusing to guess where the rules belong."
        )
        return report

    display = [e for a in arrays for e in a["entries"]
               if e.startswith(("dyld_shared_cache_arm64e.36,456bcc8,", "dyld_shared_cache_arm64e.36,456bcd8,"))]
    if display:
        if (tuple(display) != FULLSCREEN_RULES or report["count"] != FINAL_FIXUPS
                or tuple(payload_entries[19:]) != FULLSCREEN_RULES + WECHAT_RULES):
            report["state"] = "conflict"
            report["errors"].append("Unexpected fullscreen rules. Require both 24A446 entries immediately before WeChat.")
            return report
        report["expected_count"] = FINAL_FIXUPS
    if report["count"] != report["expected_count"]:
        report["state"] = "count_mismatch"
        report["errors"].append(
            f"iPadOS payload text_fixups has {report['count']} entries; expected "
            f"{EXPECTED_TEXT_FIXUPS_COUNT} after adding the two WeChat rules. Hint: restore the Build #51.7 "
            "baseline (19 entries) and re-apply 0004; fix missing/extra entries manually."
        )
        return report

    report["state"] = "applied"
    report["applied"] = True
    report["ok"] = True
    return report


# ---------------------------------------------------------------------------
# XNU series analysis
# ---------------------------------------------------------------------------

def parse_series_entries(text: str) -> List[Tuple[int, str]]:
    """Return ``(line_number, entry)`` pairs from a patch series file.

    Blank lines and whole-line ``#`` comments are ignored; entries are stripped
    of surrounding whitespace but otherwise compared exactly (as the upstream
    ``grep -qxF`` flow does).
    """
    entries: List[Tuple[int, str]] = []
    for line_no, raw in enumerate(text.splitlines(), 1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        entries.append((line_no, stripped))
    return entries


def analyze_xnu_series(
    text: str,
    required: Sequence[str] = XNU_PATCHES,
    anchor: str = XNU_SERIES_ANCHOR,
) -> Dict[str, Any]:
    """Check the 0056..0061 series entries for duplicates, order and anchor."""
    required_list = list(required)
    parsed = parse_series_entries(text)
    values = [value for _, value in parsed]
    line_numbers = [line_no for line_no, _ in parsed]
    report: Dict[str, Any] = {
        "required": required_list,
        "anchor": anchor,
        "anchor_line": None,
        "present": [],
        "missing": list(required_list),
        "duplicates": {},
        "to_append": [],
        "needs_append": False,
        "already_applied": False,
        "order_ok": False,
        "after_anchor": False,
        "status": "conflict",
        "errors": [],
    }

    # A required patch listed through another relative path would be applied
    # twice if we appended the bare filename; flag it instead of guessing.
    for line_no, value in parsed:
        for name in required_list:
            if value != name and (
                value.endswith("/" + name) or value.endswith(":" + name)
            ):
                report["errors"].append(
                    f"series line {line_no} references {name} as {value!r}; expected the bare filename "
                    f"{name!r}. Hint: fix the series manually so the patch is not applied twice."
                )

    positions: Dict[str, List[int]] = {
        name: [i for i, value in enumerate(values) if value == name]
        for name in required_list
    }
    duplicates: Dict[str, List[int]] = {
        name: [line_numbers[i] for i in pos]
        for name, pos in positions.items()
        if len(pos) > 1
    }
    report["duplicates"] = duplicates
    for name, lines in duplicates.items():
        report["errors"].append(
            f"series contains {name} {len(lines)} times (lines {', '.join(map(str, lines))}); "
            "duplicates are not removed automatically. Hint: keep exactly one entry and re-run."
        )

    anchor_positions = [i for i, value in enumerate(values) if value == anchor]
    if not anchor_positions:
        report["errors"].append(
            f"series anchor {anchor} not found. Hint: --workspace must be a Build #51.7 source tree; "
            "restore board/opd2515/patches/xnu-ipados27/series or apply Build #51.7 first."
        )
    elif len(anchor_positions) > 1:
        anchor_lines = ", ".join(str(line_numbers[i]) for i in anchor_positions)
        report["errors"].append(
            f"series anchor {anchor} appears {len(anchor_positions)} times (lines {anchor_lines}); "
            "expected exactly once. Hint: restore the baseline series."
        )

    present = [name for name in required_list if positions[name]]
    missing = [name for name in required_list if not positions[name]]
    report["present"] = present
    report["missing"] = missing

    prefix_len = 0
    while prefix_len < len(required_list) and positions[required_list[prefix_len]]:
        prefix_len += 1
    prefix_ok = present == required_list[:prefix_len]

    order_errors: List[str] = []
    if len(anchor_positions) == 1:
        anchor_idx = anchor_positions[0]
        report["anchor_line"] = line_numbers[anchor_idx]
        present_positions = [
            (name, positions[name][0]) for name in required_list if positions[name]
        ]
        for name, idx in present_positions:
            if idx < anchor_idx:
                order_errors.append(
                    f"{name} (line {line_numbers[idx]}) appears before {anchor} "
                    f"(line {line_numbers[anchor_idx]}); required patches must follow {anchor}"
                )
        previous_name: Optional[str] = None
        previous_idx: Optional[int] = None
        for name, idx in present_positions:
            if previous_idx is not None and idx < previous_idx:
                order_errors.append(
                    f"{name} (line {line_numbers[idx]}) appears before {previous_name} "
                    f"(line {line_numbers[previous_idx]}); required order is 0056..0061"
                )
            previous_name, previous_idx = name, idx
        report["after_anchor"] = all(idx > anchor_idx for _, idx in present_positions)
    else:
        report["after_anchor"] = False

    if not prefix_ok:
        missing_before = [name for name in required_list if not positions[name]]
        order_errors.append(
            f"series contains {', '.join(present)} but is missing earlier required entries "
            f"({', '.join(missing_before)}); cannot append missing entries at the end without breaking "
            "order. Hint: fix the partial series manually or restore it."
        )
    report["order_ok"] = not order_errors
    if order_errors:
        report["errors"].extend(order_errors)

    if report["errors"]:
        report["status"] = "conflict"
        return report

    if not missing:
        report["status"] = "already_applied"
        report["already_applied"] = True
        return report

    report["to_append"] = missing
    report["needs_append"] = True
    report["status"] = "partial" if present else "not_applied"
    return report


def apply_series_entries(text: str, entries: Sequence[str]) -> str:
    """Append series entries without duplicating existing ones or losing a final newline."""
    if not entries:
        return text
    prefix = text
    if prefix and not prefix.endswith("\n"):
        prefix += "\n"
    return prefix + "".join(f"{entry}\n" for entry in entries)


# ---------------------------------------------------------------------------
# Read-only evaluation / preflight
# ---------------------------------------------------------------------------

def _workspace_target_display(spec: Dict[str, Any]) -> str:
    root = str(spec["target_root"])
    expected = list(spec["expected_files"])
    if root in ("", "."):
        joined = expected
    else:
        joined = [f"{root.rstrip('/')}/{rel}" for rel in expected]
    return joined[0] if len(joined) == 1 else ", ".join(joined)


def _read_patch_file(
    spec: Dict[str, Any], release_dir: Path, errors: List[str]
) -> Tuple[Dict[str, Any], bool]:
    patch_path = release_dir / spec["rel"]
    info: Dict[str, Any] = {
        "path": patch_path,
        "sha256": None,
        "text": None,
        "files": [],
    }
    if not patch_path.is_file():
        errors.append(
            f"release patch missing: {patch_path} ({spec['name']}). Hint: pass --release-dir pointing at "
            "a complete release/repository root (it must contain patches/ and patches/xnu/)."
        )
        return info, False
    try:
        raw = patch_path.read_bytes()
    except OSError as exc:
        errors.append(f"cannot read release patch {patch_path}: {exc}")
        return info, False
    info["sha256"] = sha256_bytes(raw)
    if b"\x00" in raw:
        errors.append(
            f"{spec['name']}: binary NUL byte in patch; refusing to apply. Hint: use the unmodified release patch."
        )
        return info, False
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        errors.append(f"{spec['name']}: patch is not UTF-8 ({exc}); refusing to apply.")
        return info, False
    info["text"] = text
    if GIT_BINARY_RE.search(text):
        errors.append(f"{spec['name']}: binary diff hunk detected; refusing to apply.")
        return info, False
    try:
        files = parse_patch_target_paths(text)
    except ValueError as exc:
        errors.append(f"{spec['name']}: invalid patch paths: {exc}")
        return info, False
    if not files:
        errors.append(f"{spec['name']}: could not determine target files from patch headers.")
        return info, False
    info["files"] = files
    expected = list(spec["expected_files"])
    if sorted(files) != sorted(expected):
        errors.append(
            f"{spec['name']}: patch touches unexpected file(s) {files}; expected only {expected}. "
            "Hint: use the unmodified release patch and do not apply hand-edited diffs."
        )
        return info, False
    return info, True


def _inspect_git_patch(
    spec: Dict[str, Any],
    release_dir: Path,
    workspace: Path,
    errors: List[str],
    pending: List[str],
    actions: List[Dict[str, Any]],
    *,
    expected_sha256: Optional[str] = None,
    require_expected_hash: bool = False,
) -> Dict[str, Any]:
    entry: Dict[str, Any] = {
        "name": spec["name"],
        "target": _workspace_target_display(spec),
        "target_root": spec["target_root"],
        "status": "error",
        "sha256": None,
        "files": [],
    }
    if expected_sha256 is not None:
        entry["expected_sha256"] = expected_sha256
    info, ok = _read_patch_file(spec, release_dir, errors)
    entry["sha256"] = info["sha256"]
    if info["files"]:
        entry["files"] = list(info["files"])

    if require_expected_hash:
        if expected_sha256 is None:
            errors.append(
                f"{spec['name']}: no expected SHA-256 in patches/xnu/README.md; refusing to use an "
                "unverified patch. Hint: restore the release README table."
            )
            ok = False
        elif info["sha256"] is not None and info["sha256"] != expected_sha256:
            errors.append(
                f"{spec['name']}: SHA-256 mismatch (got {info['sha256']}, README expects "
                f"{expected_sha256}). Hint: re-extract the release package; refusing to use an unverified patch."
            )
            ok = False
    if not ok:
        entry["status"] = "error"
        return entry

    target_root_dir = workspace if spec["target_root"] == "." else workspace / spec["target_root"]
    if not target_root_dir.is_dir():
        errors.append(
            f"{spec['name']}: target directory missing: {spec['target_root']} in workspace {workspace}. "
            "Hint: --workspace must be the Build #51.7 source root; clone pinned UniXNU into work/UniXNU "
            "and apply Build #51.7 first."
        )
        entry["status"] = "conflict"
        return entry

    missing_files = [rel for rel in info["files"] if not (target_root_dir / rel).is_file()]
    if missing_files:
        errors.append(
            f"{spec['name']}: target file(s) missing under {spec['target_root']}: "
            f"{', '.join(missing_files)}. Hint: restore the Build #51.7 baseline (run the upstream "
            "apply_build50_patches.py --workspace <WORK> --apply) before applying lab patches."
        )
        entry["status"] = "conflict"
        return entry

    state = git_patch_state(target_root_dir, info["path"])
    entry["status"] = state["status"]
    if state["status"] == "already_applied":
        return entry
    if state["status"] == "not_applied":
        pending.append(f"{spec['name']} -> {entry['target']}")
        actions.append(
            {
                "type": "git_apply",
                "name": spec["name"],
                "target_root": spec["target_root"],
                "patch": str(info["path"]),
                "files": list(info["files"]),
            }
        )
        return entry

    errors.append(
        f"{spec['name']}: cannot apply or reverse-apply {entry['target']} (context conflict or partial "
        "modification). Hint: restore the affected file(s) to the Build #51.7 baseline or reconcile the "
        "change manually, then re-run. "
        f"git apply --check said: {state.get('forward_detail') or '(no output)'}; "
        f"git apply --reverse --check said: {state.get('reverse_detail') or '(no output)'}"
    )
    return entry


def _inspect_xnu(
    release_dir: Path,
    workspace: Path,
    readme_hashes: Dict[str, str],
    errors: List[str],
    pending: List[str],
    actions: List[Dict[str, Any]],
) -> Tuple[Dict[str, Dict[str, Any]], Dict[str, Any]]:
    entries: Dict[str, Dict[str, Any]] = {}
    xnu_target_dir = workspace / XNU_DIR_RELPATH
    target_dir_ok = xnu_target_dir.is_dir()
    if not target_dir_ok:
        errors.append(
            f"workspace directory missing: {XNU_DIR_POSIX}. Hint: --workspace must be a Build #51.7 source "
            "tree with the board XNU patch directory; run apply_build50_patches.py --workspace <WORK> --apply first."
        )

    for name in XNU_PATCHES:
        target_rel = f"{XNU_DIR_POSIX}/{name}"
        expected = readme_hashes.get(name)
        entry: Dict[str, Any] = {
            "name": name,
            "target": target_rel,
            "target_root": XNU_DIR_POSIX,
            "status": "error",
            "sha256": None,
            "expected_sha256": expected,
            "files": [target_rel],
        }
        entries[name] = entry
        source_path = release_dir / "patches" / "xnu" / name
        if not source_path.is_file():
            errors.append(
                f"release XNU patch missing: {source_path}. Hint: pass --release-dir pointing at a complete "
                "release/repository root."
            )
            continue
        try:
            raw = source_path.read_bytes()
        except OSError as exc:
            errors.append(f"cannot read release XNU patch {source_path}: {exc}")
            continue
        actual = sha256_bytes(raw)
        entry["sha256"] = actual
        if expected is None:
            errors.append(
                f"{name}: no SHA-256 row in patches/xnu/README.md; refusing to copy an unverified source. "
                "Hint: restore the release README table."
            )
            continue
        if actual != expected:
            errors.append(
                f"{name}: source SHA-256 mismatch (got {actual}, README expects {expected}). Hint: re-extract "
                "the release package; refusing to copy an unverified patch."
            )
            continue
        if not target_dir_ok:
            entry["status"] = "conflict"
            continue

        target_path = xnu_target_dir / name
        if target_path.is_file():
            try:
                target_sha = sha256_file(target_path)
            except OSError as exc:
                errors.append(f"cannot read existing XNU target {target_rel}: {exc}")
                entry["status"] = "conflict"
                continue
            if target_sha == actual:
                entry["status"] = "already_applied"
            else:
                entry["status"] = "conflict"
                errors.append(
                    f"XNU patch target conflict: {target_rel} exists but differs from release patch {name} "
                    f"(target sha256 {target_sha}, release sha256 {actual}). Hint: remove or restore this "
                    "target file; refusing to overwrite existing content."
                )
        elif target_path.exists():
            entry["status"] = "conflict"
            errors.append(
                f"XNU patch target is not a regular file: {target_rel}. Hint: remove it and re-run."
            )
        else:
            entry["status"] = "not_applied"
            pending.append(f"XNU copy {name} -> {target_rel}")
            actions.append(
                {
                    "type": "copy_xnu",
                    "name": name,
                    "source": str(source_path),
                    "target_path": str(target_path),
                    "sha256": actual,
                }
            )

    series_rel = f"{XNU_DIR_POSIX}/series"
    series_path = xnu_target_dir / "series"
    series_report: Dict[str, Any] = {
        "path": series_rel,
        "required": list(XNU_PATCHES),
        "anchor": XNU_SERIES_ANCHOR,
        "anchor_line": None,
        "present": [],
        "missing": list(XNU_PATCHES),
        "to_append": [],
        "needs_append": False,
        "already_applied": False,
        "order_ok": False,
        "after_anchor": False,
        "duplicates": {},
        "status": "conflict",
        "appended_this_run": [],
        "errors": [],
    }
    series_text: Optional[str] = None
    if target_dir_ok:
        if not series_path.is_file():
            msg = (
                f"XNU series file missing: {series_rel}. Hint: restore the baseline series from Build #51.7 "
                "before re-running."
            )
            errors.append(msg)
            series_report["errors"].append(msg)
        else:
            try:
                series_text = series_path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError) as exc:
                msg = f"cannot read XNU series {series_rel}: {exc}"
                errors.append(msg)
                series_report["errors"].append(msg)
    if series_text is not None:
        analysis = analyze_xnu_series(series_text)
        series_report.update(analysis)
        series_report["path"] = series_rel
        series_report["appended_this_run"] = []
        for msg in analysis["errors"]:
            errors.append(f"XNU series ({series_rel}): {msg}")
        if not analysis["errors"] and analysis["needs_append"]:
            pending.append(
                f"XNU series append: {', '.join(analysis['to_append'])} -> {series_rel}"
            )
            actions.append(
                {
                    "type": "append_series",
                    "path": str(series_path),
                    "entries": list(analysis["to_append"]),
                }
            )
    return entries, series_report


def _inspect_wechat_patch(
    release_dir: Path,
    workspace: Path,
    errors: List[str],
    pending: List[str],
    actions: List[Dict[str, Any]],
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    spec = GIT_PATCH_SPECS[PATCH_0004]
    entry: Dict[str, Any] = {
        "name": PATCH_0004,
        "target": BOARD_RELPATH,
        "target_root": ".",
        "status": "error",
        "sha256": None,
        "files": [BOARD_RELPATH],
    }
    info, patch_ok = _read_patch_file(spec, release_dir, errors)
    entry["sha256"] = info["sha256"]
    if info["files"]:
        entry["files"] = list(info["files"])
    patch_valid = patch_ok
    if info["text"] is not None:
        for rule in WECHAT_RULES:
            count = info["text"].count(rule)
            if count != 1:
                errors.append(
                    f"{PATCH_0004}: release patch must add the WeChat rule exactly once, found {count}: {rule}. "
                    "Hint: re-extract the release; the 0004 patch file is inconsistent."
                )
                patch_valid = False

    board_path = workspace / BOARD_RELPATH
    wechat_report = _empty_wechat_report()
    if not board_path.is_file():
        errors.append(
            f"workspace board.toml not found: {board_path}. Hint: --workspace must be the Build #51.7 source "
            "root containing board/opd2515/board.toml."
        )
        entry["status"] = "conflict"
        return entry, wechat_report
    try:
        board_text = board_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        errors.append(f"cannot read workspace board.toml {board_path}: {exc}")
        entry["status"] = "conflict"
        return entry, wechat_report

    wechat_report = analyze_wechat_fixups(board_text)
    state = wechat_report["state"]
    if state == "applied":
        entry["status"] = "already_applied"
        return entry, wechat_report
    if state == "missing":
        if not patch_valid:
            entry["status"] = "error"
            return entry, wechat_report
        git_state = git_patch_state(workspace, info["path"])
        if git_state["status"] == "not_applied":
            entry["status"] = "not_applied"
            pending.append(
                "0004 WeChat 8.0.81 rules (both) in "
                '[os_overrides."ipados-27.0.1-24A446".payload].text_fixups -> board/opd2515/board.toml'
            )
            actions.append(
                {
                    "type": "git_apply",
                    "name": PATCH_0004,
                    "target_root": ".",
                    "patch": str(info["path"]),
                    "files": list(entry["files"]),
                }
            )
        elif git_state["status"] == "already_applied":
            entry["status"] = "conflict"
            errors.append(
                f"{PATCH_0004}: git apply --reverse --check says the patch is already applied, but the WeChat "
                "rules are absent from the iPadOS payload text_fixups. Hint: board.toml is inconsistent; "
                "restore the baseline and re-run."
            )
        else:
            entry["status"] = "conflict"
            errors.append(
                f"{PATCH_0004}: WeChat rules are missing and the patch does not apply cleanly to "
                "board/opd2515/board.toml (context conflict or partial edit). Hint: restore the Build #51.7 "
                "board.toml and re-run. "
                f"git apply --check said: {git_state.get('forward_detail') or '(no output)'}; "
                f"git apply --reverse --check said: {git_state.get('reverse_detail') or '(no output)'}"
            )
        return entry, wechat_report

    entry["status"] = "conflict"
    for msg in wechat_report["errors"]:
        if msg not in errors:
            errors.append(msg)
    return entry, wechat_report


def _verify_motion_nodes(text: str) -> None:
    """The pinned patch supplies the exact values. Reject duplicate or conflicting declarations."""
    prefix = ("os_overrides", IPADOS_PROFILE, "adt", "arm-io")
    names = ("accel", "gyro")
    paths = [_table_header(line) for line in text.splitlines()]
    motion = [path for path in paths if path and any(n in path for n in names)]
    if motion != [(*prefix, n, "u32") for n in names]:
        raise ApplyError("Expected a single 24A446 arm-io table per motion endpoint")
    if sys.version_info >= (3, 11):
        # On installer hosts also detect dotted keys, quoted aliases and inline tables.
        import tomllib
        node = tomllib.loads(text)
        for key in prefix:
            if not isinstance(node, dict) or key not in node:
                raise ApplyError("Missing 24A446 arm-io table")
            node = node[key]
        for name, usage in zip(names, (3, 9)):
            if node.get(name) != {"u32": {"device-usage-page": 0xff00, "device-usage": usage}}:
                raise ApplyError(f"Unexpected properties for the {name} motion node")


def _inspect_board_series(release_dir, workspace, patches, pending, actions):
    """Check interdependent patches in a scratch copy before any workspace change.

    The two middle audio patches need context introduced by the preceding
    patches. Check the installed state backwards, then replay in build order.
    Each real change goes through the same FileBackup as 0004 and XNU.
    """
    paths = set()
    series = (*AG01_PATCHES, FULLSCREEN_PATCH, MOTION_PATCH)
    for rel in series:
        src = release_dir / rel
        if not src.is_file() or sha256_file(src) != BOARD_DIGESTS[rel]:
            raise ApplyError(f"Missing or modified release patch: {rel}")
        files = parse_patch_target_paths(src.read_text(encoding="utf-8"))
        if not files or any(not f.startswith("board/opd2515/") for f in files):
            raise ApplyError(f"Unexpected board patch target in {rel}")
        paths.update(files)
        patches[rel] = dict(name=rel, sha256=BOARD_DIGESTS[rel], target=", ".join(files),
                            files=files, target_root=".", status="conflict")
    with tempfile.TemporaryDirectory(prefix="opd2515-ag01-") as tmp:
        trial = Path(tmp)
        for rel in sorted(paths):
            src = workspace / rel
            if (rel == "board/opd2515/package/Opd2515RprocProto.h" and not src.exists()
                    and not src.is_symlink() and src.resolve() == workspace.resolve() / rel):
                continue  # created by 01-adsp-wpss.patch
            if not src.is_file() or src.resolve() != workspace.resolve() / rel:
                raise ApplyError(f"Missing or symlinked board source: {rel}")
            (trial / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, trial / rel)
        if patches[PATCH_0004]["status"] == "not_applied":
            first = run_git_apply(trial, release_dir / "patches" / PATCH_0004, check=False)
            if first.returncode:
                raise ApplyError(f"Cannot stage 0004: {_git_message(first)}")
        existing = set()
        for rel in reversed(series):
            src = release_dir / rel
            if run_git_apply(trial, src, check=True, reverse=True).returncode == 0:
                if run_git_apply(trial, src, check=False, reverse=True).returncode:
                    raise ApplyError(f"Cannot reverse {rel} in preflight")
                existing.add(rel)
        for rel in series:
            src = release_dir / rel
            result = run_git_apply(trial, src, check=False)
            if result.returncode:
                raise ApplyError(f"Cannot replay {rel}: {_git_message(result)}")
            entry = patches[rel]
            if rel in existing:
                entry["status"] = "already_applied"
            else:
                entry["status"] = "not_applied"
                pending.append(rel)
                actions.append(dict(type="git_apply", name=rel, target_root=".",
                                    patch=str(src), sha256=BOARD_DIGESTS[rel], files=entry["files"]))
        board_text = (trial / BOARD_RELPATH).read_text(encoding="utf-8")
        _verify_motion_nodes(board_text)
        result = analyze_wechat_fixups(board_text)
        if not result["ok"] or result["count"] != FINAL_FIXUPS:
            raise ApplyError("Expected 19 base, 2 fullscreen and 2 WeChat rules in 24A446")


def evaluate_workspace(release_dir: Path, workspace: Path) -> Dict[str, Any]:
    """Read-only evaluation of every lab increment and its release inputs."""
    release_dir = Path(release_dir)
    workspace = Path(workspace)
    errors: List[str] = []
    pending: List[str] = []
    actions: List[Dict[str, Any]] = []
    patches: Dict[str, Dict[str, Any]] = {}
    release_version = read_release_version(release_dir)

    readme_path = release_dir / "patches" / "xnu" / "README.md"
    readme_hashes: Dict[str, str] = {}
    if not readme_path.is_file():
        errors.append(
            f"patches/xnu/README.md missing in release ({readme_path}); cannot verify XNU patch SHA-256s. "
            "Hint: pass --release-dir pointing at a complete release/repository root."
        )
    else:
        try:
            readme_text = readme_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            errors.append(f"cannot read {readme_path}: {exc}")
            readme_text = None
        if readme_text is not None:
            readme_hashes = parse_xnu_readme_hashes(
                readme_text, (*XNU_PATCHES, KEYSTORE_PATCH)
            )
            for name in (*XNU_PATCHES, KEYSTORE_PATCH):
                if name not in readme_hashes:
                    errors.append(
                        f"patches/xnu/README.md has no SHA-256 row for {name}; refusing to use an unverified "
                        "source. Hint: restore the release README table."
                    )

    patches[PATCH_0001] = _inspect_git_patch(
        GIT_PATCH_SPECS[PATCH_0001], release_dir, workspace, errors, pending, actions
    )
    patches[PATCH_0002] = _inspect_git_patch(
        GIT_PATCH_SPECS[PATCH_0002], release_dir, workspace, errors, pending, actions
    )
    xnu_entries, xnu_series = _inspect_xnu(
        release_dir, workspace, readme_hashes, errors, pending, actions
    )
    patches.update(xnu_entries)
    patches[KEYSTORE_PATCH] = _inspect_git_patch(
        GIT_PATCH_SPECS[KEYSTORE_PATCH],
        release_dir,
        workspace,
        errors,
        pending,
        actions,
        expected_sha256=readme_hashes.get(KEYSTORE_PATCH),
        require_expected_hash=True,
    )
    entry_0004, wechat_report = _inspect_wechat_patch(
        release_dir, workspace, errors, pending, actions
    )
    patches[PATCH_0004] = entry_0004
    if entry_0004["status"] in ("already_applied", "not_applied"):
        try:
            _inspect_board_series(release_dir, workspace, patches, pending, actions)
        except (ApplyError, OSError, ValueError, subprocess.SubprocessError) as exc:
            errors.append(f"Board patch preflight failed: {exc}")
    display_ok = patches.get(FULLSCREEN_PATCH, {}).get("status") == "already_applied"
    motion_ok = not errors and patches.get(MOTION_PATCH, {}).get("status") == "already_applied"

    return {
        "release_dir": release_dir,
        "workspace": workspace,
        "release_version": release_version,
        "patches": patches,
        "xnu_series": xnu_series,
        "wechat_fixups": wechat_report,
        "fullscreen_fixups": {"rules": list(FULLSCREEN_RULES), "ok": display_ok},
        "motion_nodes": {"nodes": ["accel", "gyro"], "ok": motion_ok},
        "skipped_patches": [dict(item) for item in SKIPPED_PATCHES],
        "notes": list(NOTES),
        "errors": errors,
        "pending": pending,
        "actions": actions,
    }


# ---------------------------------------------------------------------------
# Transactional apply
# ---------------------------------------------------------------------------

def _write_file_atomic(path: Path, data: bytes, mode: Optional[int] = None) -> None:
    fd, tmp_name = tempfile.mkstemp(prefix=".apply-lab-patches-", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        if mode is not None:
            os.chmod(tmp_path, mode)
        os.replace(tmp_path, path)
    except BaseException:
        try:
            tmp_path.unlink()
        except OSError:
            pass
        raise


class FileBackup:
    """Record pre-images of files touched by one apply invocation."""

    def __init__(self) -> None:
        self._items: Dict[Path, Optional[Tuple[bytes, int]]] = {}

    def backup(self, path: Path) -> None:
        path = Path(path)
        if path in self._items:
            return
        if path.exists():
            if not path.is_file():
                raise ApplyError(f"refusing to back up non-regular path: {path}")
            mode = stat.S_IMODE(path.stat().st_mode)
            self._items[path] = (path.read_bytes(), mode)
        else:
            self._items[path] = None

    def restore(self) -> List[str]:
        restore_errors: List[str] = []
        for path, saved in reversed(list(self._items.items())):
            try:
                if saved is None:
                    if path.exists() or path.is_symlink():
                        path.unlink()
                else:
                    data, mode = saved
                    _write_file_atomic(path, data, mode)
            except OSError as exc:
                restore_errors.append(f"{path}: {exc}")
        return restore_errors


def execute_actions(
    actions: Sequence[Dict[str, Any]], workspace: Path, backup: FileBackup
) -> Dict[str, Any]:
    applied: Dict[str, Any] = {"patches": [], "xnu_files": [], "xnu_series": []}
    for action in actions:
        kind = action["type"]
        if kind == "git_apply":
            target_dir = (
                workspace
                if action["target_root"] == "."
                else workspace / action["target_root"]
            )
            patch_path = Path(action["patch"])
            if "sha256" in action and sha256_file(patch_path) != action["sha256"]:
                raise ApplyError(f"Patch changed after preflight: {action['name']}")
            for rel in action["files"]:
                backup.backup(target_dir / rel)
            result = run_git_apply(target_dir, patch_path, check=False)
            if result.returncode != 0:
                raise ApplyError(
                    f"git apply failed for {action['name']}: {_git_message(result)}. "
                    "Hint: fix the reported conflict, then re-run."
                )
            state = git_patch_state(target_dir, patch_path)
            if state["status"] != "already_applied":
                raise ApplyError(
                    f"post-apply verification for {action['name']} reported {state['status']} instead of "
                    "already_applied; rolling back"
                )
            applied["patches"].append(action["name"])
        elif kind == "copy_xnu":
            source = Path(action["source"])
            target = Path(action["target_path"])
            if not target.parent.is_dir():
                raise ApplyError(f"target directory vanished before copying: {target.parent}")
            backup.backup(target)
            raw = source.read_bytes()
            if sha256_bytes(raw) != action["sha256"]:
                raise ApplyError(
                    f"source XNU patch {source.name} changed during apply (SHA-256 mismatch); rolling back"
                )
            mode = stat.S_IMODE(source.stat().st_mode)
            _write_file_atomic(target, raw, mode)
            if sha256_file(target) != action["sha256"]:
                raise ApplyError(
                    f"copied XNU patch {target} failed SHA-256 verification; rolling back"
                )
            applied["xnu_files"].append(action["name"])
        elif kind == "append_series":
            series_path = Path(action["path"])
            backup.backup(series_path)
            original = series_path.read_text(encoding="utf-8")
            new_text = apply_series_entries(original, action["entries"])
            if new_text == original:
                raise ApplyError("series append was planned but produced no change")
            mode = stat.S_IMODE(series_path.stat().st_mode)
            _write_file_atomic(series_path, new_text.encode("utf-8"), mode)
            check = analyze_xnu_series(new_text)
            if check["errors"] or not check["already_applied"]:
                raise ApplyError(
                    "post-append series verification failed: "
                    f"{check['errors'] or check['status']}; rolling back"
                )
            applied["xnu_series"].extend(action["entries"])
        else:
            raise ApplyError(f"unknown action type: {kind!r}")
    return applied


def _rollback_and_fail(
    release_dir: Path,
    workspace: Path,
    backup: FileBackup,
    message: str,
) -> Dict[str, Any]:
    rollback_errors = backup.restore()
    current = evaluate_workspace(release_dir, workspace)
    errors = list(current["errors"])
    errors.append(message)
    if rollback_errors:
        errors.append(
            "rollback encountered errors: " + "; ".join(rollback_errors)
        )
    else:
        errors.append(
            "Hint: all writes made by this run were rolled back; fix the reported conflict above and re-run."
        )
    current["errors"] = errors
    current["ok"] = False
    return current


def apply_lab_patches(
    release_dir: Path, workspace: Path, *, check: bool = False
) -> Dict[str, Any]:
    """Evaluate and (when ``check`` is false) apply the lab increments."""
    report = evaluate_workspace(release_dir, workspace)
    if check:
        for item in report["pending"]:
            report["errors"].append(
                f"not applied: {item} (re-run without --check to apply)"
            )
        report["ok"] = not report["errors"] and not report["pending"]
        return report

    if report["errors"]:
        report["ok"] = False
        return report
    if not report["actions"]:
        report["ok"] = not report["pending"]
        return report

    backup = FileBackup()
    try:
        applied = execute_actions(report["actions"], workspace, backup)
    except Exception as exc:  # noqa: BLE001 - roll back any action failure
        return _rollback_and_fail(
            release_dir, workspace, backup, f"apply failed: {exc}"
        )

    after = evaluate_workspace(release_dir, workspace)
    if after["errors"] or after["pending"]:
        detail = (
            "; ".join(after["errors"])
            if after["errors"]
            else "pending actions remain: " + "; ".join(after["pending"])
        )
        return _rollback_and_fail(
            release_dir, workspace, backup, f"post-apply verification failed: {detail}"
        )

    for name in applied["patches"]:
        if name in after["patches"]:
            after["patches"][name]["status"] = "applied"
    for name in applied["xnu_files"]:
        if name in after["patches"]:
            after["patches"][name]["status"] = "applied"
    if applied["xnu_series"]:
        after["xnu_series"]["status"] = "applied"
    after["xnu_series"]["appended_this_run"] = list(applied["xnu_series"])
    after["errors"] = []
    after["pending"] = []
    after["ok"] = True
    return after


# ---------------------------------------------------------------------------
# Reporting and CLI
# ---------------------------------------------------------------------------

def build_public_report(report: Dict[str, Any], mode: str) -> Dict[str, Any]:
    ordered_patches = [
        report["patches"][name]
        for name in PATCH_OUTPUT_ORDER
        if name in report.get("patches", {})
    ]
    return {
        "ok": bool(report.get("ok", False)),
        "mode": mode,
        "workspace": str(report.get("workspace", "")),
        "release_dir": str(report.get("release_dir", "")),
        "release_version": report.get("release_version"),
        "patches": ordered_patches,
        "xnu_series": report.get("xnu_series", {}),
        "wechat_fixups": report.get("wechat_fixups", {}),
        "fullscreen_fixups": report.get("fullscreen_fixups", {}),
        "motion_nodes": report.get("motion_nodes", {}),
        "skipped_patches": report.get("skipped_patches", []),
        "notes": report.get("notes", []),
        "pending": report.get("pending", []),
        "errors": report.get("errors", []),
    }


def render_human(public: Dict[str, Any]) -> str:
    lines: List[str] = []
    header = (
        f"apply_lab_patches: mode={public['mode']} workspace={public['workspace']} "
        f"release_dir={public['release_dir']}"
    )
    if public.get("release_version") is not None:
        header += f" release_version={public['release_version']}"
    lines.append(header)
    for entry in public.get("patches", []):
        sha = f" sha256={entry.get('sha256')}" if entry.get("sha256") else ""
        lines.append(f"[{entry.get('status')}] {entry.get('name')} -> {entry.get('target')}{sha}")
    series = public.get("xnu_series") or {}
    if series:
        if series.get("status") == "conflict" or series.get("errors"):
            lines.append(
                f"XNU series: {series.get('status', 'conflict')}; errors: "
                + "; ".join(series.get("errors", []))
            )
        elif series.get("missing"):
            lines.append(
                f"XNU series: {series.get('status')} after {series.get('anchor')} "
                f"(line {series.get('anchor_line')}); missing="
                + ", ".join(series.get("missing", []))
                + "; to_append="
                + ", ".join(series.get("to_append", []))
            )
        else:
            lines.append(
                "XNU series: "
                + str(series.get("status"))
                + f"; 0056..0061 each present once, in order after {series.get('anchor')} "
                f"(line {series.get('anchor_line')}); no duplicates"
            )
    wechat = public.get("wechat_fixups") or {}
    if wechat:
        rules = list(wechat.get("rules", []))
        payload_occurrences = wechat.get("payload_occurrences", {})
        rules_once = sum(1 for rule in rules if payload_occurrences.get(rule) == 1)
        lines.append(
            f"WeChat fixups: state={wechat.get('state')} count={wechat.get('count')} "
            f"expected={wechat.get('expected_count')} in_ipados_payload="
            f"{str(wechat.get('in_ipados_payload')).lower()} rules_once={rules_once}/{len(rules)}"
        )
    for note in public.get("notes", []):
        lines.append(f"Note: {note}")
    for pending in public.get("pending", []):
        lines.append(f"Pending: {pending}")
    for error in public.get("errors", []):
        lines.append(f"ERROR: {error}")
    if public.get("ok"):
        if public.get("mode") == "check":
            lines.append(
                "PASS: all lab increments are already applied and verified (no files written)."
            )
        else:
            lines.append("PASS: all lab increments are applied and verified.")
    else:
        lines.append(
            "FAIL: not all lab increments are in the verified final state; "
            "no unverified writes were kept (see errors above)."
        )
    return "\n".join(lines)


def _setup_failure_report(
    mode: str,
    release_dir: Path,
    workspace: Path,
    message: str,
) -> Dict[str, Any]:
    return {
        "ok": False,
        "mode": mode,
        "workspace": str(workspace),
        "release_dir": str(release_dir),
        "release_version": read_release_version(release_dir)
        if release_dir.is_dir()
        else None,
        "patches": [],
        "xnu_series": {},
        "wechat_fixups": _empty_wechat_report(),
        "skipped_patches": [dict(item) for item in SKIPPED_PATCHES],
        "notes": list(NOTES),
        "pending": [],
        "errors": [message],
    }


def _emit(public: Dict[str, Any], as_json: bool) -> None:
    if as_json:
        print(json.dumps(public, ensure_ascii=False, indent=2))
    else:
        print(render_human(public))


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Apply or check the OPD2515 iPadOS Lab increments (0001, 0002, XNU 0056..0061 + "
            "series, KeyStoreProbe bootargs, WeChat, ag01 drivers, fullscreen, motion nodes) on a Build #51.7 workspace. "
            "Host-only, offline, idempotent; 0003 comes from the AppleAuthStore branch."
        ),
        epilog=(
            "Exit codes: 0 = all increments applied/verified (or already applied in --check); "
            "1 = validation/apply failure; 2 = CLI/path usage error. "
            "0003-apple-auth-store-guid-align.patch is supplied by AppleAuthStore branch "
            "opd2515-phase2 @ 808f303 and is not applied to the workspace by this script."
        ),
    )
    parser.add_argument(
        "--release-dir",
        type=Path,
        default=default_release_dir(),
        help=(
            "release/repository root containing patches/ (default: repository root three "
            "levels above this script)"
        ),
    )
    parser.add_argument(
        "--workspace",
        type=Path,
        required=True,
        help="Build #51.7 source workspace root (contains board/opd2515/board.toml and work/UniXNU)",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="read-only verification: write nothing and exit 0 only if everything is already applied",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="emit a single JSON object on stdout (no human summary)",
    )
    args = parser.parse_args(argv)

    mode = "check" if args.check else "apply"
    release_dir = args.release_dir.expanduser().resolve()
    workspace = args.workspace.expanduser().resolve()

    setup_error: Optional[str] = None
    if shutil.which("git") is None:
        setup_error = (
            "git executable not found in PATH; this script needs git for `git apply --check`/`--reverse`. "
            "Hint: install Git and re-run."
        )
    elif not release_dir.is_dir():
        setup_error = (
            f"release directory not found: {release_dir}. Hint: pass --release-dir pointing at an extracted "
            "release or repository root containing patches/."
        )
    elif not (release_dir / "patches").is_dir():
        setup_error = (
            f"release directory has no patches/ directory: {release_dir}. Hint: pass --release-dir pointing "
            "at an extracted release or repository root."
        )
    elif not workspace.is_dir():
        setup_error = (
            f"workspace directory not found: {workspace}. Hint: pass --workspace as the Build #51.7 source "
            "workspace root (for example $HOME/opd2515-work)."
        )

    if setup_error is not None:
        public = _setup_failure_report(mode, release_dir, workspace, setup_error)
        _emit(public, args.json)
        return EXIT_USAGE

    report = apply_lab_patches(release_dir, workspace, check=args.check)
    public = build_public_report(report, mode)
    _emit(public, args.json)
    return EXIT_OK if public["ok"] else EXIT_FAILURE


if __name__ == "__main__":
    sys.exit(main())
