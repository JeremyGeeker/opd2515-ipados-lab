#!/usr/bin/env python3
"""Offline integrity check for the OPD2515 iPadOS Lab release bundle.

Run from anywhere:  python3 tools/verify_release.py
The script only reads the extracted bundle; it never touches a device or p17.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

EXPECTED_VERSION = "0.1.5"
EXPECTED_TAG = "v0.1.5"
EXPECTED_RELEASE_KIND = "oneclick_install_skill_and_wechat_patch"
EXPECTED_KERNEL_RELEASE = "v0.1.1"
KERNEL_PATH = "kernel/kernel-next.macho"
KERNEL_SHA256 = "02486c9729ad78137c278e7cfe71fbede8cf7aead54997471995baf3cf5ff5c1"
KERNEL_SIZE = 97271808
WECHAT_RULES = [
    "WeChat,16484000,cc2300d18c1140d1fe030daa8d0140f9,cc2300d18c0540d1fe030daa8d0140f9",
    "WeChat,16484010,ebff9f926b3140918c010b8a,8c7fff101f2003d51f2003d5",
]
REQUIRED_MARKERS = [
    "_csops_extract_teamid_from_blob",
    "_csops_extract_xml_entitlement_string",
    "_native_jetpack_cache_vnode_allowed",
    "___mac_syscall.ios_auth_amfi",
    "_exec_extract_strings.ios_auth_enabled",
    "[apple-auth-store] lib mount",
    "DYLD_INSERT_LIBRARIES=",
    "ios-auth-compat=1",
    "ios-store-compat=1",
    "unixnu-fp-pager=1",
    "[opd-index] scanned=",
    ".opd-ls02-",
    "[opd-files] present=",
    "[opd-apps] union_stage=",
    "[dpu] wake bl fallback",
]
FORBIDDEN_KERNEL_MARKERS = ["opd-debugd"]
# Files that must never be shipped in the public bundle (device secrets/runtime).
FORBIDDEN_SUFFIXES = (
    ".img",
    ".token",
    ".gpuaddon",
    ".trustcache",
    ".bin",
    ".ips",
    ".log",
)
FORBIDDEN_NAMES = {
    "IDENTITY.BIN",
    "opd-debugd",
    "runtime-appsync-addon.bin",
    "appsync-owner-trust.bundle",
}

ROOT = Path(__file__).resolve().parent.parent


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_sums(path: Path) -> dict[str, str]:
    entries: dict[str, str] = {}
    for lineno, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(None, 1)
        if len(parts) != 2:
            raise ValueError(f"SHA256SUMS:{lineno}: malformed line: {raw!r}")
        digest, rel = parts[0].lower(), parts[1].lstrip("*").strip()
        if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
            raise ValueError(f"SHA256SUMS:{lineno}: bad sha256: {digest!r}")
        if rel.startswith("/") or ".." in Path(rel).parts or "\\" in rel:
            raise ValueError(f"SHA256SUMS:{lineno}: unsafe path: {rel!r}")
        if rel in entries:
            raise ValueError(f"SHA256SUMS:{lineno}: duplicate path: {rel!r}")
        entries[rel] = digest
    return entries


def main() -> int:
    errors: list[str] = []
    notes: list[str] = []

    def check(cond: bool, msg: str) -> None:
        if not cond:
            errors.append(msg)

    manifest_path = ROOT / "manifest.json"
    sums_path = ROOT / "SHA256SUMS"
    kernel_path = ROOT / KERNEL_PATH
    for p in (manifest_path, sums_path, kernel_path):
        if not p.is_file():
            print(f"FAIL: missing required file: {p.relative_to(ROOT)}")
            return 1

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        print(f"FAIL: manifest.json is not valid JSON: {exc}")
        return 1

    # --- Version / identity fields -------------------------------------------------
    check(manifest.get("version") == EXPECTED_VERSION,
          f"manifest.version={manifest.get('version')!r}, expected {EXPECTED_VERSION!r}")
    check(manifest.get("tag") == EXPECTED_TAG,
          f"manifest.tag={manifest.get('tag')!r}, expected {EXPECTED_TAG!r}")
    check(manifest.get("release_kind") == EXPECTED_RELEASE_KIND,
          f"manifest.release_kind={manifest.get('release_kind')!r}, expected {EXPECTED_RELEASE_KIND!r}")
    check(manifest.get("kernel_release") == EXPECTED_KERNEL_RELEASE,
          f"manifest.kernel_release={manifest.get('kernel_release')!r}, expected {EXPECTED_KERNEL_RELEASE!r}")
    check(manifest.get("agent_guide") == "AGENT_README.md",
          f"manifest.agent_guide={manifest.get('agent_guide')!r}, expected 'AGENT_README.md'")
    check(manifest.get("install_guide") == "INSTALL_FROM_ZERO.md",
          f"manifest.install_guide={manifest.get('install_guide')!r}")
    check(manifest.get("docs_index") == "docs/README.md",
          f"manifest.docs_index={manifest.get('docs_index')!r}, expected 'docs/README.md'")
    check(manifest.get("package_layout") == "repository-mirror",
          f"manifest.package_layout={manifest.get('package_layout')!r}, expected 'repository-mirror'")
    check(bool(manifest.get("quick_start")), "manifest.quick_start must not be empty")
    target = manifest.get("target") or {}
    for field in ("device", "os", "kernel_build_id"):
        check(bool(target.get(field)), f"manifest.target.{field} is missing")
    check(target.get("kernel_build_id") in ("a37fbc5a-wakeindex02", "a37fbc5a"),
          f"unexpected kernel_build_id: {target.get('kernel_build_id')!r}")

    # --- Kernel metadata / markers -------------------------------------------------
    kmeta = manifest.get("kernel") or {}
    check(kmeta.get("path") == KERNEL_PATH, f"manifest.kernel.path={kmeta.get('path')!r}")
    check(kmeta.get("sha256") == KERNEL_SHA256, f"manifest.kernel.sha256={kmeta.get('sha256')!r}")
    check(kmeta.get("size") == KERNEL_SIZE, f"manifest.kernel.size={kmeta.get('size')!r}")

    actual_kernel_sha = sha256_file(kernel_path)
    actual_kernel_size = kernel_path.stat().st_size
    check(actual_kernel_size == KERNEL_SIZE,
          f"kernel size {actual_kernel_size}, expected {KERNEL_SIZE}")
    check(actual_kernel_sha == KERNEL_SHA256,
          f"kernel sha256 {actual_kernel_sha}, expected {KERNEL_SHA256}")

    data = kernel_path.read_bytes()
    check(len(data) == KERNEL_SIZE, f"kernel read length {len(data)}, expected {KERNEL_SIZE}")
    for marker in REQUIRED_MARKERS:
        check(marker.encode("utf-8") in data, f"kernel marker missing: {marker}")
    for marker in FORBIDDEN_KERNEL_MARKERS:
        check(marker.encode("utf-8") not in data, f"kernel contains forbidden marker: {marker}")
    check(b"apple-auth-store" in data, "kernel expected 'apple-auth-store' string not found")

    # Disclosed local build paths (informational, must match the manifest disclosure).
    local_users = data.count(b"/Users/")
    local_username = data.count(b"/Users/jeremy-ms/")
    notes.append(f"kernel discloses /Users/ local build paths: {local_users} occurrences "
                 f"({local_username} under /Users/jeremy-ms/)")
    disclosure = manifest.get("disclosure") or {}
    if "local_build_path_occurrences" in disclosure:
        check(local_users == disclosure["local_build_path_occurrences"],
              f"manifest disclosure local_build_path_occurrences="
              f"{disclosure['local_build_path_occurrences']} but kernel has {local_users}")

    # --- File inventory ------------------------------------------------------------
    actual_files = {
        p.relative_to(ROOT).as_posix()
        for p in ROOT.rglob("*")
        if p.is_file() and ".git" not in p.relative_to(ROOT).parts
    }
    for rel in sorted(actual_files):
        name = Path(rel).name
        lower = name.lower()
        if rel == "kernel/kernel-next.macho":
            continue
        if name in FORBIDDEN_NAMES or lower.endswith(FORBIDDEN_SUFFIXES):
            errors.append(f"forbidden device-secret/runtime artifact found in bundle: {rel}")

    manifest_files = manifest.get("files")
    check(isinstance(manifest_files, list) and bool(manifest_files),
          "manifest.files must be a non-empty list")
    listed: dict[str, tuple[int, str]] = {}
    if isinstance(manifest_files, list):
        for item in manifest_files:
            if not isinstance(item, dict) or "path" not in item:
                errors.append(f"malformed manifest.files entry: {item!r}")
                continue
            rel = str(item["path"])
            if rel.startswith("/") or ".." in Path(rel).parts:
                errors.append(f"unsafe manifest.files path: {rel!r}")
                continue
            if rel in listed:
                errors.append(f"duplicate manifest.files path: {rel!r}")
                continue
            listed[rel] = (int(item.get("size", -1)), str(item.get("sha256", "")))

    expected_payload = actual_files - {"SHA256SUMS", "manifest.json"}
    check(set(listed) == expected_payload,
          "manifest.files does not match bundle payload; "
          f"missing={sorted(expected_payload - set(listed))} "
          f"extra={sorted(set(listed) - expected_payload)}")
    for rel, (size, digest) in sorted(listed.items()):
        p = ROOT / rel
        if not p.is_file():
            errors.append(f"manifest.files entry missing on disk: {rel}")
            continue
        actual_size = p.stat().st_size
        actual_digest = sha256_file(p)
        check(actual_size == size, f"{rel}: size {actual_size} != manifest {size}")
        check(actual_digest == digest, f"{rel}: sha256 mismatch")

    # --- SHA256SUMS ----------------------------------------------------------------
    try:
        sums = parse_sums(sums_path)
    except Exception as exc:  # noqa: BLE001
        print(f"FAIL: SHA256SUMS invalid: {exc}")
        return 1
    expected_sums = actual_files - {"SHA256SUMS"}
    check(set(sums) == expected_sums,
          "SHA256SUMS does not cover exactly the bundle files; "
          f"missing={sorted(expected_sums - set(sums))} extra={sorted(set(sums) - expected_sums)}")
    check("SHA256SUMS" not in sums, "SHA256SUMS must not list itself")
    for rel, digest in sorted(sums.items()):
        p = ROOT / rel
        if p.is_file():
            actual_digest = sha256_file(p)
            check(actual_digest == digest, f"SHA256SUMS mismatch for {rel}")
    check(sha256_file(manifest_path) == sums.get("manifest.json"),
          "manifest.json hash missing or mismatched in SHA256SUMS")

    # --- Required documentation / patches / tools / tests --------------------------
    required = [
        "README.md",
        "AGENT_README.md",
        "CHANGELOG.md",
        "CONTRIBUTING.md",
        "SECURITY.md",
        "manifest.json",
        "SHA256SUMS",
        "kernel/kernel-next.macho",
        "UPSTREAM.md",
        "upstreams.json",
        "LICENSE",
        "reference/unixnu.toml",
        "tools/verify_release.py",
        "tools/check_docs.py",
        "tools/check_apps.py",
        "tools/check_store.py",
        "tools/check_wake.py",
        "tools/make_app_probe.py",
        "patches/xnu/README.md",
        "docs/README.md",
        "docs/oneclick-install.md",
        "docs/wechat-8.0.81.md",
        "docs/store-phase2.md",
        "docs/store-phase2-evidence.md",
        "docs/p17-persist.md",
        "docs/known-issues.md",
        "docs/store-port.md",
        "docs/display-wake.md",
        "docs/app-index.md",
        "docs/wakeroll02-verification.md",
        "INSTALL_FROM_ZERO.md",
        "tools/build_auth_runtime.py",
        "patches/0001-display-wake.patch",
        "patches/0002-store-seed-parents.patch",
        "patches/0003-apple-auth-store-guid-align.patch",
        "patches/0004-wechat-8.0.81-text-fixups.patch",
        "skills/opd2515-ipados27-install/SKILL.md",
        "skills/opd2515-ipados27-install/release.json",
        "skills/opd2515-ipados27-install/references/safety-redlines.md",
        "skills/opd2515-ipados27-install/references/troubleshooting.md",
        "skills/opd2515-ipados27-install/references/first-time-p16.md",
        "skills/opd2515-ipados27-install/scripts/opd2515_oneclick_install.py",
        "skills/opd2515-ipados27-install/scripts/apply_lab_patches.py",
        "skills/opd2515-ipados27-install/scripts/auth_runtime.py",
        "tests/test_apps.py",
        "tests/test_apply_lab_patches.py",
        "tests/test_auth_runtime.py",
        "tests/test_docs.py",
        "tests/test_oneclick_install.py",
        "tests/test_probe.py",
        "tests/test_store.py",
        "tests/test_store_seed.py",
        "tests/wake.cpp",
        ".github/workflows/check.yml",
        ".github/PULL_REQUEST_TEMPLATE.md",
        ".github/ISSUE_TEMPLATE/bug_report.yml",
        ".github/ISSUE_TEMPLATE/app_compat.yml",
        ".github/ISSUE_TEMPLATE/config.yml",
    ] + [f"patches/xnu/{name}" for name in (
        "0056-opd2515-apple-auth-store-inject.patch",
        "0057-opd2515-csops-entitlements-teamid.patch",
        "0058-opd2515-vmm-hide-expand.patch",
        "0059-opd2515-apple-auth-store-mount.patch",
        "0060-opd2515-jetpack-cache-sandbox.patch",
        "0061-opd2515-launchservices-index-rebuild.patch",
        "KeyStoreProbe-bootargs.diff",
    )]
    for rel in required:
        check((ROOT / rel).is_file(), f"required bundle file missing: {rel}")

    # --- Layout / version consistency ---------------------------------------------
    readme = (ROOT / "README.md").read_text(encoding="utf-8") if (ROOT / "README.md").is_file() else ""
    agent = (ROOT / "AGENT_README.md").read_text(encoding="utf-8") if (ROOT / "AGENT_README.md").is_file() else ""
    install = (ROOT / "INSTALL_FROM_ZERO.md").read_text(encoding="utf-8") if (ROOT / "INSTALL_FROM_ZERO.md").is_file() else ""
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8") if (ROOT / "CHANGELOG.md").is_file() else ""
    docs_index = (ROOT / "docs/README.md").read_text(encoding="utf-8") if (ROOT / "docs/README.md").is_file() else ""
    check("## 从这里开始" in readme, "README.md must be the project overview (missing '## 从这里开始')")
    check("Agent / 维护者执行指南" in agent, "AGENT_README.md must be the agent/maintainer guide")
    check("文档索引与阅读路径" in docs_index, "docs/README.md must be the documentation index")
    for rel, text in (
        ("README.md", readme),
        ("AGENT_README.md", agent),
        ("INSTALL_FROM_ZERO.md", install),
        ("CHANGELOG.md", changelog),
        ("docs/README.md", docs_index),
        ("docs/oneclick-install.md", (ROOT / "docs/oneclick-install.md").read_text(encoding="utf-8")
         if (ROOT / "docs/oneclick-install.md").is_file() else ""),
        ("skills/opd2515-ipados27-install/SKILL.md",
         (ROOT / "skills/opd2515-ipados27-install/SKILL.md").read_text(encoding="utf-8")
         if (ROOT / "skills/opd2515-ipados27-install/SKILL.md").is_file() else ""),
        ("skills/opd2515-ipados27-install/release.json",
         (ROOT / "skills/opd2515-ipados27-install/release.json").read_text(encoding="utf-8")
         if (ROOT / "skills/opd2515-ipados27-install/release.json").is_file() else ""),
    ):
        check(f"v{EXPECTED_VERSION}" in text, f"{rel} does not mention v{EXPECTED_VERSION}")
    check(f"releases/tag/{EXPECTED_TAG}" in readme, f"README.md does not link release {EXPECTED_TAG}")

    # --- v0.1.5 one-click skill and automatic WeChat fixup -------------------------
    skill_manifest = manifest.get("oneclick_install") or {}
    check(skill_manifest.get("skill_path") == "skills/opd2515-ipados27-install/SKILL.md",
          "manifest.oneclick_install.skill_path missing/wrong")
    check(skill_manifest.get("auto_wechat_fix") is True,
          "manifest.oneclick_install.auto_wechat_fix must be true")
    check(skill_manifest.get("standalone_asset") == f"opd2515-ipados27-install-skill-{EXPECTED_VERSION}.zip",
          "manifest.oneclick_install.standalone_asset missing/wrong")
    skill_dir = ROOT / "skills/opd2515-ipados27-install"
    if (skill_dir / "release.json").is_file():
        try:
            skill_release = json.loads((skill_dir / "release.json").read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            skill_release = {}
            errors.append(f"skill release.json invalid: {exc}")
        check(skill_release.get("version") == EXPECTED_VERSION,
              f"skill release.json version={skill_release.get('version')!r}")
        check(skill_release.get("tag") == EXPECTED_TAG,
              f"skill release.json tag={skill_release.get('tag')!r}")
        check(skill_release.get("skill") == "opd2515-ipados27-install",
              "skill release.json skill name wrong")
        check(skill_release.get("wechat_fixups") == WECHAT_RULES,
              "skill release.json WeChat rules wrong")
        flasher = skill_release.get("flasher") or {}
        check(flasher.get("commit") == "f87ae55a6fc3d476d13d2828f30e204149156407",
              "skill release.json flasher commit wrong")
        check(flasher.get("manifest_sha256") == "5222859446fbb0f8e2ca1dbbbe0be1e6a7009f85911e1d9791433304f38a5b0c",
              "skill release.json flasher manifest hash wrong")
        if skill_release.get("bundled") is True:
            check(skill_release.get("tarball_sha256") in ("", None),
                  "bundled release.json must not pin a self-referential tarball hash")
        else:
            check(bool(re.fullmatch(r"[0-9a-f]{64}", str(skill_release.get("tarball_sha256", "")))),
                  "standalone skill release.json must pin tarball_sha256")
    patch_path = ROOT / "patches/0004-wechat-8.0.81-text-fixups.patch"
    if patch_path.is_file():
        patch_text = patch_path.read_text(encoding="utf-8")
        for rule in WECHAT_RULES:
            check(rule in patch_text, f"0004 patch missing WeChat rule: {rule[:32]}...")
        diff_headers = [line for line in patch_text.splitlines() if line.startswith("diff --git ")]
        check(diff_headers == ["diff --git a/board/opd2515/board.toml b/board/opd2515/board.toml"],
              f"0004 patch must only touch board.toml (got {diff_headers})")
    apply_path = skill_dir / "scripts/apply_lab_patches.py"
    if apply_path.is_file():
        apply_text = apply_path.read_text(encoding="utf-8")
        for rule in WECHAT_RULES:
            check(rule in apply_text, "apply_lab_patches.py missing WeChat rule constant")
    skill_text = (skill_dir / "SKILL.md").read_text(encoding="utf-8") if (skill_dir / "SKILL.md").is_file() else ""
    check("0004-wechat-8.0.81-text-fixups.patch" in skill_text,
          "SKILL.md must reference patches/0004-wechat-8.0.81-text-fixups.patch")
    check("p16" in skill_text and "Bootloader unlock" in skill_text,
          "SKILL.md must state the BL-unlock/p16 boundary")
    install_text = install
    check("0004-wechat-8.0.81-text-fixups.patch" in install_text or "0004" in install_text,
          "INSTALL_FROM_ZERO.md must mention the automatic WeChat patch 0004")
    check("vroot" in install_text, "INSTALL_FROM_ZERO.md must mention the 6-file / vroot bundle")

    # --- Runtime dependency disclosure --------------------------------------------
    runtime = manifest.get("runtime_requirements") or {}
    check(runtime.get("included") is False,
          "manifest.runtime_requirements.included must be false")
    runtime_files = runtime.get("files") or {}
    check(runtime_files.get("kernel-next.macho.gpuaddon", {}).get("sha256")
          == "849b5af11c01d7b02c073cd464f4fa97e0460f7fb4abbd1bd29cdda15879715b",
          "manifest runtime addon sha256 missing/wrong")
    check(runtime_files.get("kernel-next.macho.trustcache", {}).get("sha256")
          == "cf109d3ff9e8b4910c050f4149e319aa7989e7740dc4a03b7565cd47fe447662",
          "manifest runtime trustcache sha256 missing/wrong")

    check(bool(manifest.get("warnings")), "manifest.warnings must not be empty")
    check(bool(manifest.get("verified")), "manifest.verified must not be empty")
    check(bool(manifest.get("unverified")), "manifest.unverified must not be empty")

    # --- Result ---------------------------------------------------------------------
    for note in notes:
        print(f"INFO: {note}")
    if errors:
        print(f"FAIL: release {EXPECTED_VERSION} verification found {len(errors)} problem(s):")
        for err in errors:
            print(f"  - {err}")
        return 1
    print(f"PASS: release {EXPECTED_VERSION} verified ({len(actual_files)} files; "
          f"kernel {actual_kernel_size} bytes sha256 {actual_kernel_sha}; "
          f"markers {len(REQUIRED_MARKERS)}/{len(REQUIRED_MARKERS)})")
    print("NOTE: kernel is NOT standalone; matching runtime addon + owner trust are required "
          "and intentionally excluded from this public release.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
