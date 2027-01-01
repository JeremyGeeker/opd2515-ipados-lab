#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""Read-only Markdown/repository hygiene checks for OPD2515 iPadOS Lab.

Checks:
  * relative Markdown links resolve inside the repository/package;
  * `#fragment` anchors match headings in the target Markdown file;
  * code fences are balanced;
  * text files do not contain obvious credentials, device identifiers or emails;
  * release version constants stay synchronized with the current docs.

The checker never edits files and never opens a device. It is run in CI, in the
release builder, and by tests/test_docs.py.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
from pathlib import Path
from typing import Any

SKIP_DIRS = {".git", "__pycache__", ".venv", "node_modules"}
TEXT_SUFFIXES = {".md", ".yml", ".yaml", ".json"}
LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)\n]+)\)")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
FENCE_OPEN_RE = re.compile(r"^(`{3,}|~{3,})")
EXTERNAL_PREFIXES = ("http://", "https://", "mailto:", "tel:", "data:", "//")

SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("GitHub token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("private key block", re.compile(r"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----")),
    (
        "device identifier assignment",
        re.compile(r"(?im)\b(?:ecid|serial(?:[_-]?number)?|dsid)\s*[:=]\s*[A-Za-z0-9+/._-]{8,}"),
    ),
    (
        "token assignment",
        re.compile(
            r"(?im)\b(?:opd[-_]debugd[-_]?token|auth[-_]?token|api[-_]?key|access[-_]?token|secret)\s*[:=]\s*[\"']?[A-Za-z0-9+/._-]{12,}"
        ),
    ),
]
EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")


def _iter_files(root: Path, suffixes: set[str] | None = None) -> list[Path]:
    result: list[Path] = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        rel_parts = path.relative_to(root).parts
        if any(part in SKIP_DIRS for part in rel_parts):
            continue
        if suffixes is not None and path.suffix.lower() not in suffixes:
            continue
        result.append(path)
    return sorted(result)


def slugify(heading: str) -> str:
    """Approximate GitHub's heading slug for the Unicode headings used here."""
    text = heading.strip()
    text = re.sub(r"`([^`]*)`", r"\1", text)
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = text.strip().lower()
    out: list[str] = []
    for ch in text:
        if ch.isalnum() or ch in "-_":
            out.append(ch)
        elif ch == " ":
            out.append("-")
    return "".join(out)


def strip_code(text: str) -> str:
    """Replace fenced and inline code with spaces while preserving line structure."""
    lines: list[str] = []
    fence_char = ""
    fence_len = 0
    for line in text.splitlines():
        stripped = line.lstrip()
        if fence_char:
            closing = re.match(
                r"^" + re.escape(fence_char) + "{" + str(fence_len) + r",}\s*$", stripped
            )
            if closing:
                fence_char = ""
                fence_len = 0
            lines.append("")
            continue
        opening = FENCE_OPEN_RE.match(stripped)
        if opening:
            fence_char = opening.group(1)[0]
            fence_len = len(opening.group(1))
            lines.append("")
            continue
        lines.append(re.sub(r"`+[^`\n]*`+", lambda m: " " * len(m.group(0)), line))
    return "\n".join(lines)


def fence_errors(text: str, rel: str) -> list[str]:
    errors: list[str] = []
    fence_char = ""
    fence_len = 0
    for lineno, line in enumerate(text.splitlines(), 1):
        stripped = line.lstrip()
        if fence_char:
            if re.match(
                r"^" + re.escape(fence_char) + "{" + str(fence_len) + r",}\s*$", stripped
            ):
                fence_char = ""
                fence_len = 0
            continue
        opening = FENCE_OPEN_RE.match(stripped)
        if opening:
            fence_char = opening.group(1)[0]
            fence_len = len(opening.group(1))
            fence_start = lineno
    if fence_char:
        errors.append(f"{rel}:{fence_start}: unclosed code fence")
    return errors


def headings_for(text: str) -> set[str]:
    anchors: set[str] = set()
    counts: dict[str, int] = {}
    for line in strip_code(text).splitlines():
        match = HEADING_RE.match(line)
        if not match:
            continue
        base = slugify(match.group(2))
        count = counts.get(base, 0)
        counts[base] = count + 1
        anchors.add(base if count == 0 else f"{base}-{count}")
    return anchors


def _parse_link(raw: str) -> str:
    target = raw.strip()
    if target.startswith("<") and ">" in target:
        return target[1 : target.index(">")]
    return target.split()[0] if target else ""


def check_markdown_links(root: Path, files: list[Path]) -> tuple[int, list[str]]:
    errors: list[str] = []
    anchor_cache: dict[Path, set[str]] = {}
    checked = 0
    for path in files:
        rel = path.relative_to(root).as_posix()
        text = path.read_text(encoding="utf-8")
        errors.extend(fence_errors(text, rel))
        for match in LINK_RE.finditer(strip_code(text)):
            href = _parse_link(match.group(1))
            if not href or href.startswith(EXTERNAL_PREFIXES):
                continue
            checked += 1
            if href.startswith("/"):
                errors.append(f"{rel}: absolute local link is not allowed: {href}")
                continue
            target_part, _, fragment = href.partition("#")
            target = (path.parent / target_part).resolve() if target_part else path.resolve()
            try:
                target.relative_to(root)
            except ValueError:
                errors.append(f"{rel}: link escapes repository root: {href}")
                continue
            if not target.exists():
                errors.append(f"{rel}: missing link target: {href}")
                continue
            if target.is_dir():
                if fragment:
                    errors.append(f"{rel}: anchor on directory is not allowed: {href}")
                continue
            if fragment and target.suffix.lower() == ".md":
                if target not in anchor_cache:
                    anchor_cache[target] = headings_for(target.read_text(encoding="utf-8"))
                if fragment not in anchor_cache[target]:
                    errors.append(f"{rel}: missing anchor {fragment!r} in {target.relative_to(root)}")
    return checked, errors


def check_privacy(root: Path, files: list[Path]) -> list[str]:
    errors: list[str] = []
    for path in files:
        rel = path.relative_to(root).as_posix()
        text = path.read_text(encoding="utf-8", errors="replace")
        for lineno, line in enumerate(text.splitlines(), 1):
            for label, pattern in SECRET_PATTERNS:
                if pattern.search(line):
                    errors.append(f"{rel}:{lineno}: possible {label} in public document")
            for match in EMAIL_RE.finditer(line):
                errors.append(f"{rel}:{lineno}: email address in public document ({match.group(0)})")
    return errors


def _load_verify_release(root: Path) -> Any | None:
    path = root / "tools" / "verify_release.py"
    if not path.is_file():
        return None
    spec = importlib.util.spec_from_file_location("_opd_verify_release", path)
    if spec is None or spec.loader is None:
        return None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def check_version_sync(root: Path) -> list[str]:
    """Check that release constants and current-facing documents agree."""
    errors: list[str] = []
    verify = _load_verify_release(root)
    if verify is None:
        return ["tools/verify_release.py is missing"]
    version = getattr(verify, "EXPECTED_VERSION", None)
    tag = getattr(verify, "EXPECTED_TAG", None)
    if not version or not tag:
        return ["tools/verify_release.py must define EXPECTED_VERSION and EXPECTED_TAG"]
    if tag != f"v{version}":
        errors.append(f"verify_release: EXPECTED_TAG {tag!r} != v{version!r}")

    checks = [
        ("README.md", f"releases/tag/{tag}"),
        ("README.md", f"v{version}"),
        ("AGENT_README.md", f"v{version}"),
        ("INSTALL_FROM_ZERO.md", f"v{version}"),
        ("CHANGELOG.md", f"v{version}"),
        ("docs/README.md", f"v{version}"),
        ("docs/oneclick-install.md", f"v{version}"),
        (f"docs/release-{version}.md", f"v{version}"),
        # The retired app and bridge keep their matching historical protocol version.
        ("docs/tablet-updater.md", "v0.1.6"),
        ("skills/opd2515-ipados27-install/SKILL.md", f"v{version}"),
        ("skills/opd2515-ipados27-install/release.json", f'"version": "{version}"'),
        ("skills/opd2515-ipados27-install/scripts/opd_bridge.py", 'BRIDGE_VERSION = "0.1.6"'),
        ("tools/ios/OPDUpdate/OPDFeed.m", 'OPDAppVersion = @"0.1.6"'),
        ("tools/verify_release.py", f'EXPECTED_VERSION = "{version}"'),
    ]
    for rel, needle in checks:
        path = root / rel
        if not path.is_file():
            errors.append(f"version sync: missing {rel}")
            continue
        if needle not in path.read_text(encoding="utf-8"):
            errors.append(f"version sync: {rel} does not mention {needle!r}")
    return errors


def check_repository(root: Path) -> dict[str, Any]:
    root = root.resolve()
    markdown_files = _iter_files(root, {".md"})
    text_files = _iter_files(root, TEXT_SUFFIXES)
    links_checked, link_errors = check_markdown_links(root, markdown_files)
    privacy_errors = check_privacy(root, text_files)
    version_errors = check_version_sync(root)
    errors = link_errors + privacy_errors + version_errors
    return {
        "root": str(root),
        "markdown_files": len(markdown_files),
        "text_files": len(text_files),
        "links_checked": links_checked,
        "errors": errors,
        "ok": not errors,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not args.root.is_dir():
        print(f"FAIL: root is not a directory: {args.root}", file=sys.stderr)
        return 2
    report = check_repository(args.root)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    elif report["errors"]:
        print(f"FAIL: {len(report['errors'])} documentation check(s) failed", file=sys.stderr)
        for error in report["errors"]:
            print(f"  - {error}", file=sys.stderr)
    else:
        print(
            "PASS: documentation checks passed "
            f"({report['markdown_files']} Markdown files, {report['links_checked']} relative links, "
            f"{report['text_files']} text files scanned)"
        )
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
