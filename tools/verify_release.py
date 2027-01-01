#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""Offline integrity check for the OPD2515 iPadOS Lab release bundle.

Run from anywhere with python3 tools/verify_release.py. To additionally
compare a separate, private copy of the exact tested kernel, pass its path
with --reference-kernel. A fresh local build may have a different digest.
The verifier never accesses a device or writes to the release directory.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

PROJECT_LICENSE = "LicenseRef-OPD2515-NC-1.0"
EXPECTED_VERSION = "0.1.6.3"
EXPECTED_TAG = "v0.1.6.3"
INSTALLER_REVISION = "r2"
EXPECTED_RELEASE_KIND = "ag01_aweme_motion"
# The onboard ag01 kernel is unchanged. The NEXT configuration and driver are new.
EXPECTED_KERNEL_RELEASE = "v0.1.6.3"
MENU_TITLE = "iPad OS - v0.1.6.3"
TARBALL_NAME = f"opd2515-ipados-lab-{EXPECTED_VERSION}-{INSTALLER_REVISION}.tar.gz"
STANDALONE_ASSET = f"opd2515-ipados27-install-skill-{EXPECTED_VERSION}-{INSTALLER_REVISION}.zip"
REPOSITORY = "https://github.com/JeremyGeeker/opd2515-ipados-lab"
PINNED_MENUS = {
    "reference/unixnu.toml": "47478ce34a2f5d86c2fc378efc2f6087c3650dff9ac1a81a0ba3ab19df3bef01",
    "reference/next-single.toml": "542ab1cbe6ca1d7e8195ae5b7417075e6c1179b6a73466e42901ed84b5b78652",
    "reference/next-dual.toml": "592f4e47285e0b7e0e4eaebe38fbfeb6b0b4762e5e411dcb8d417065de507b41",
}
BUILD_ID = "a37fbc5a-ag01"
KERNEL_SHA256 = "458acf4300009bdca183fbcbae773187f1f53deb81863bb485f94aeb3f7a1038"
KERNEL_SIZE = 97320960
FULLSCREEN_PATCH = "patches/fullscreen/auto-canvas-24A446.patch"
FULLSCREEN_RULES = [
    "dyld_shared_cache_arm64e.36,456bcc8,f62100374100e094f40300aa20030034,96000036605640f9a02dffb50c010014",
    "dyld_shared_cache_arm64e.36,456bcd8,3a00e094401ca24e611ca34e,140300343900e0941c000014",
]
# Match the ordered board-level changes against the sources used for the
# physical tests. Local builds need not reproduce the reference kernel hash.
AG01_PATCHES = {
    "patches/audio-ram/01-adsp-wpss.patch": "2107ed8500aaf66f4dd0876234bb6a4cdd429fe29d165cfd6218625424904895",
    "patches/audio-ram/02-audio-wake.patch": "607801def74fc239327c51abe6cad49584d38ae7cb0c7b0249a193f645b62dc0",
    "patches/audio-ram/03-mic-gain.patch": "be4d9112641c57414fdab27d6f97c9fda147e0562fcf795fb88dc23dce4ddb35",
    "patches/ag01/04-gles01.patch": "e5612682bdeb7be17bbdb1b896d4f19c3e0080370a11416721669eb6e1eaf71f",
}
NT04_PATCHES = {
    "patches/nt04/route.patch": "1ec69f03b0c78d1c58995482e5c40edc37043c54e447c4d9e033c7195dcb191e",
    "patches/nt04/cold.patch": "ef02bf1d5477497454595377a2fbb414320a7d38318235abdc6cc718c4a0833d",
    "patches/nt04/touch.patch": "d742b5645b64df7a26556f0b1cdded43ac71aea827a190eee270f56d5d12f5e1",
    "patches/nt04/idle-span.patch": "cbf4b40041deb753c7ad810982ed92bec75aed330e7adb077c1b92f7470a6c71",
    "tools/nt04/driver/ipados.patch": "b223c7bebf695e6368b8e2f2579751a329cbfc92c3531af332caf5bb42b880d6",
}
MOTION_PATCH = "patches/nt04/motion-nodes.patch"
PROFILE = {
    "motion_patch": MOTION_PATCH,
    "motion_nodes": ["accel", "gyro"],
    "aweme_args": ["agx-nmone=0", "agx-nmv2=Aweme", "nm-disk-cache=0"],
}
PINNED_PATCHES = {
    MOTION_PATCH: "89d8d914b82906c07a1fd5fcbbab107ec57336870cd60a53acec4948e7ea3970",
    **NT04_PATCHES,
    **AG01_PATCHES,
    FULLSCREEN_PATCH: "1abc59e586a8b3b1ea5f3007311e13fd6c5b7e46a5ddf1894be114d37d103098",
    "patches/0004-wechat-8.0.81-text-fixups.patch": "a7ecdb66d34f27adf7728e6321560f4f96383ec7252c8114eaa812fedca8e53f",
}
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
    BUILD_ID,
    "[audio] micFlags:",
    "[rproc] audLink",
    "[ddr] panel_audio",
    "IOGLESBundleName",
    "IOGLESMetalBundleName",
    "IOGLESDefaultUseMetal",
    "AppleMetalGLRenderer",
]
FORBIDDEN_KERNEL_MARKERS = ["opd-debugd"]
# Files that must never be shipped in the public bundle (device secrets/runtime).
FORBIDDEN_SUFFIXES = (
    ".macho", ".ipa", ".dmg", ".aea", ".ipsw", ".dylib", ".raw", ".gpt",
    ".img",
    ".token",
    ".gpuaddon",
    ".trustcache",
    ".bin",
    ".ips",
    ".log",
    ".adt",
    ".vroot",
    ".pem",
    ".key",
)
FORBIDDEN_NAMES = {
    "IDENTITY.BIN",
    "AGENT_LOG.md", "SHARED_MEMORY.md", "AGENTS.md",
    "opd-debugd",
    "runtime-appsync-addon.bin",
    "appsync-owner-trust.bundle",
    "state.json",
    "token",
    "ecdsa-p256.pem",
    "apply.lock",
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


def verify_reference(path: Path) -> list[str]:
    """Optionally compare only the exact tested artifact stored outside this bundle."""
    if not path.is_file() or path.is_symlink() or path.resolve().is_relative_to(ROOT.resolve()):
        return ["--reference-kernel must be a regular file outside the release directory"]
    if path.stat().st_size != KERNEL_SIZE:
        return [f"reference kernel must be {KERNEL_SIZE} bytes"]
    data = path.read_bytes()
    errors = []
    if len(data) != KERNEL_SIZE or hashlib.sha256(data).hexdigest() != KERNEL_SHA256:
        errors.append("reference kernel size or SHA-256 mismatch")
    for marker in [*REQUIRED_MARKERS, "apple-auth-store"]:
        if marker.encode("utf-8") not in data:
            errors.append(f"reference kernel missing marker {marker!r}")
    for marker in FORBIDDEN_KERNEL_MARKERS:
        if marker.encode("utf-8") in data:
            errors.append(f"reference kernel contains forbidden marker {marker!r}")
    return errors


def verify_sources(root: Path) -> list[str]:
    errors = []
    for name, expected in PINNED_PATCHES.items():
        path = root / name
        if not path.is_file() or path.is_symlink() or sha256_file(path) != expected:
            errors.append(f"missing or modified tested patch: {name}")
    return errors


def verify_menus(root: Path) -> list[str]:
    """Pin the baseline separately from both upgrade layouts."""
    errors = []
    for name, digest in PINNED_MENUS.items():
        path = root / name
        if not path.is_file() or path.is_symlink() or sha256_file(path) != digest:
            errors.append(f"missing or modified boot menu: {name}")
    return errors


def verify_revision(manifest: dict, skill: dict) -> list[str]:
    """Keep the shipped installer revision distinct from the tested OS build."""
    release_url = f"{REPOSITORY}/releases/tag/{EXPECTED_TAG}"
    sections = [
        ("manifest", manifest, {
            "license": PROJECT_LICENSE,
            "version": EXPECTED_VERSION, "tag": EXPECTED_TAG, "release_url": release_url,
            "installer_revision": INSTALLER_REVISION,
            "kernel_release": EXPECTED_KERNEL_RELEASE,
        }),
        ("manifest.oneclick_install", manifest.get("oneclick_install"), {
            "version": EXPECTED_VERSION, "standalone_asset": STANDALONE_ASSET,
            "menu_title": MENU_TITLE, "device_end_to_end_verified": False,
            "auto_aweme_fix": True, "auto_motion_nodes": True, **PROFILE,
        }),
        ("manifest.device_state", manifest.get("device_state"), {
            "persistent_fullscreen_verified": True, "prior_0162_untethered_boot_count": 3,
            "persistent_aweme_verified": True, "persistent_motion_verified": True,
            "onboard": "single", "tested_title": MENU_TITLE,
        }),
        ("skill release.json", skill, {
            "license": PROJECT_LICENSE,
            **PROFILE,
            "version": EXPECTED_VERSION, "tag": EXPECTED_TAG, "release_url": release_url,
            "installer_revision": INSTALLER_REVISION,
            "menu_title": MENU_TITLE, "tarball_name": TARBALL_NAME,
            "release_tarball_asset": TARBALL_NAME,
            "tarball_url": f"{REPOSITORY}/releases/download/{EXPECTED_TAG}/{TARBALL_NAME}",
        }),
    ]
    errors = []
    for section, data, fields in sections:
        if not isinstance(data, dict):
            errors.append(f"{section} must be an object")
            continue
        for field, expected in fields.items():
            value = data.get(field)
            if type(value) is not type(expected) or value != expected:
                errors.append(f"{section}.{field}={value!r}, expected {expected!r}")
    return errors


def inventory_errors(root: Path, actual_files: set[str]) -> list[str]:
    """Reject private files even when the package inventories list them."""
    errors = []
    blocked_names = {n.lower() for n in FORBIDDEN_NAMES}
    for rel in sorted(actual_files):
        name = Path(rel).name
        lower = name.lower()
        if (lower in blocked_names
                or lower.endswith(FORBIDDEN_SUFFIXES) or ".macho." in lower
                or rel.lower().startswith("kernel/")):
            errors.append(f"forbidden device-secret/runtime artifact found in bundle: {rel}")
        # Also reject renamed Mach-O executables, disk payloads and IPA/ZIP files.
        with (root / rel).open("rb") as stream:
            prefix = stream.read(8)
        if prefix.startswith((b"\xcf\xfa\xed\xfe", b"\xfe\xed\xfa\xcf", b"PK\x03\x04", b"ANDROID!")):
            errors.append(f"unexpected binary payload in source release: {rel}")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference-kernel", type=Path,
                        help="optional path to the private tested ag01 build")
    args = parser.parse_args()
    errors: list[str] = []
    notes: list[str] = []

    def check(cond: bool, msg: str) -> None:
        if not cond:
            errors.append(msg)

    manifest_path = ROOT / "manifest.json"
    sums_path = ROOT / "SHA256SUMS"
    for path in ROOT.rglob("*"):
        if ".git" in path.relative_to(ROOT).parts:
            print("FAIL: package includes private Git metadata")
            return 1
        if path.is_symlink() or not (path.is_dir() or path.is_file()):
            print(f"FAIL: non-regular or linked item: {path.relative_to(ROOT)}")
            return 1
    for p in (manifest_path, sums_path):
        if not p.is_file():
            print(f"FAIL: missing required file: {p.relative_to(ROOT)}")
            return 1

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        print(f"FAIL: manifest.json is not valid JSON: {exc}")
        return 1

    # --- Version / identity fields -------------------------------------------------
    check(manifest.get("release_kind") == EXPECTED_RELEASE_KIND,
          f"manifest.release_kind={manifest.get('release_kind')!r}, expected {EXPECTED_RELEASE_KIND!r}")
    check(manifest.get("agent_guide") == "AGENT_README.md",
          f"manifest.agent_guide={manifest.get('agent_guide')!r}, expected 'AGENT_README.md'")
    check(manifest.get("install_guide") == "INSTALL_FROM_ZERO.md",
          f"manifest.install_guide={manifest.get('install_guide')!r}")
    check(manifest.get("docs_index") == "docs/README.md",
          f"manifest.docs_index={manifest.get('docs_index')!r}, expected 'docs/README.md'")
    check(manifest.get("package_layout") == "repository-mirror",
          f"manifest.package_layout={manifest.get('package_layout')!r}, expected 'repository-mirror'")
    check(bool(manifest.get("quick_start")), "manifest.quick_start must not be empty")
    nt04 = manifest.get("nt04")
    check(isinstance(nt04, dict) and nt04.get("deployment") == "opt-in-ram"
          and nt04.get("installed_by_default") is False
          and nt04.get("arguments") == ["agx-nmone=0", "agx-nmv2=Aweme", "nm-disk-cache=0"]
          and nt04.get("build_id") == "a37fbc5a-nt04"
          and nt04.get("patches") == list(NT04_PATCHES),
          "nt04 configuration must be opt-in and scoped to Aweme")
    target = manifest.get("target") or {}
    for field in ("device", "os", "kernel_build_id"):
        check(bool(target.get(field)), f"manifest.target.{field} is missing")
    check(target.get("xnu_patch_count") == 172, "expected the 172-patch XNU base")
    check(target.get("kernel_build_id") == BUILD_ID,
          f"unexpected kernel_build_id: {target.get('kernel_build_id')!r}")

    # --- Kernel metadata / markers -------------------------------------------------
    kmeta = manifest.get("kernel") or {}
    check(kmeta.get("included") is False and "path" in kmeta and kmeta["path"] is None,
          "manifest.kernel must describe a private reference only (included=false, path=null)")
    check(kmeta.get("build_id") == BUILD_ID, "manifest.kernel.build_id missing/wrong")
    check(kmeta.get("sha256") == KERNEL_SHA256, f"manifest.kernel.sha256={kmeta.get('sha256')!r}")
    check(kmeta.get("size") == KERNEL_SIZE, f"manifest.kernel.size={kmeta.get('size')!r}")

    disclosure = manifest.get("disclosure") or {}
    check(disclosure.get("local_build_path_occurrences") == 0,
          "source release must not include kernel build paths")
    errors.extend(verify_sources(ROOT))
    errors.extend(verify_menus(ROOT))
    if args.reference_kernel is not None:
        ref_errors = verify_reference(args.reference_kernel)
        errors.extend(ref_errors)
        if not ref_errors:
            notes.append(f"private reference kernel verified: {KERNEL_SIZE} bytes, "
                         f"SHA-256 {KERNEL_SHA256}, {len(REQUIRED_MARKERS)} markers")

    # --- File inventory ------------------------------------------------------------
    actual_files = {
        p.relative_to(ROOT).as_posix()
        for p in ROOT.rglob("*")
        if p.is_file()
    }
    errors.extend(inventory_errors(ROOT, actual_files))

    # Keep historical source-only examples subject to the existing source checks.
    for path in (ROOT / "tools/ios/OPDUpdate").glob("*"):
        if path.suffix not in (".h", ".m") or path.name == "HostSelfTest.m":
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for marker in ("X-OPD-Token", "opd2515-dev-token", "/v1/exec", "/v1/fs/write",
                       "/v1/run-bin", "/v1/reboot", "/v1/usb-otg", "-----BEGIN"):
            check(marker not in text, f"{path.name} contains forbidden app-source marker {marker!r}")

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
        "UPSTREAM.md",
        "upstreams.json",
        "LICENSE",
        "LICENSES/BSD-2-Clause-Patent.md",
        "skills/opd2515-ipados27-install/references/license.md",
        "docs/release-0.1.6.2.md",
        "docs/release-0.1.6.3.md",
        "tools/nt04/prepare.py",
        "tools/nt04/driver/README.md",
        "tools/nt04/driver/build.sh",
        "tools/nt04/driver/ios-bindings.h",
        "tests/test_nt04.py",
        "skills/opd2515-ipados27-install/scripts/aweme_runtime.py",
        "skills/opd2515-ipados27-install/scripts/motion_adt.py",
        "tests/test_release_source.py",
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
        "skills/opd2515-ipados27-install/scripts/p17_menu.py",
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
        "tests/check_ag01.py",
        "tests/check_audio_ram.py",
        "patches/fullscreen/verify_config.py",
        "patches/fullscreen/make_policy.py",
        "patches/fullscreen/replay_auto.py",
        "patches/fullscreen/layout_info.py",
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

    # --- One-click installer, board patches and automatic display rules -------------
    skill_manifest = manifest.get("oneclick_install")
    if not isinstance(skill_manifest, dict):
        skill_manifest = {}
    check(skill_manifest.get("skill_path") == "skills/opd2515-ipados27-install/SKILL.md",
          "manifest.oneclick_install.skill_path missing/wrong")
    check(skill_manifest.get("auto_wechat_fix") is True,
          "manifest.oneclick_install.auto_wechat_fix must be true")
    check(skill_manifest.get("wechat_patch") == "patches/0004-wechat-8.0.81-text-fixups.patch",
          "manifest.oneclick_install.wechat_patch missing/wrong")
    check(skill_manifest.get("auto_fullscreen_fix") is True,
          "manifest.oneclick_install.auto_fullscreen_fix must be true")
    check("tablet_updater" not in manifest and "bridge_script" not in skill_manifest
          and "tablet_updater_doc" not in skill_manifest,
          "retired tablet updater must not be advertised by the release")
    skill_dir = ROOT / "skills/opd2515-ipados27-install"
    skill_release = {}
    if (skill_dir / "release.json").is_file():
        try:
            skill_release = json.loads((skill_dir / "release.json").read_text(encoding="utf-8"))
            if not isinstance(skill_release, dict):
                raise ValueError("expected a JSON object")
        except Exception as exc:  # noqa: BLE001
            skill_release = {}
            errors.append(f"skill release.json invalid: {exc}")
        check(skill_release.get("skill") == "opd2515-ipados27-install",
              "skill release.json skill name wrong")
        check(skill_release.get("wechat_fixups") == WECHAT_RULES,
              "skill release.json WeChat rules wrong")
        check(skill_release.get("wechat_patch") == skill_manifest.get("wechat_patch"),
              "skill release.json WeChat patch wrong")
        check(skill_release.get("fullscreen_patch") == FULLSCREEN_PATCH
              and skill_release.get("fullscreen_fixups") == FULLSCREEN_RULES,
              "skill release.json fullscreen patch or rules wrong")
        check(skill_release.get("ag01_patches") == list(AG01_PATCHES)
              and skill_release.get("build_id") == BUILD_ID,
              "skill release.json ag01 board patches or build ID wrong")
        check("tablet_updater" not in skill_release,
              "skill release.json advertises the retired tablet updater")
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
    errors.extend(verify_revision(manifest, skill_release))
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
        for rule in FULLSCREEN_RULES:
            check(rule in apply_text, "apply_lab_patches.py missing fullscreen rule constant")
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
    outputs = runtime.get("files") or {}
    names = {"kernel-next.macho.gpuaddon", "kernel-next.macho.trustcache"}
    check(runtime.get("allowed_driver_entries") == [99, 101] and isinstance(outputs, dict)
          and set(outputs) == names and all(isinstance(value, dict) and
              value.get("included") is False and value.get("digest_source") == "local-build"
              and value.get("p17_path") == "EFI/UniXNU/Payloads/" + key
              for key, value in outputs.items()), "expected two locally built A829 runtime components")
    runtime_files = runtime.get("baseline_0162") or {}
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
        print(f"FAIL: release {EXPECTED_TAG} verification found {len(errors)} problem(s):")
        for err in errors:
            print(f"  - {err}")
        return 1
    print(f"PASS: source release {EXPECTED_TAG} verified ({len(actual_files)} files, "
          f"{len(PINNED_PATCHES)} pinned board/configuration patches, {len(PINNED_MENUS)} menus)")
    print("NOTE: build the kernel, matching runtime addon and owner trust locally. "
          f"The reference hash covers the {EXPECTED_KERNEL_RELEASE} ag01 kernel. "
          "NEXT includes the Aweme-only plugin and motion nodes. nt04 remains a separate RAM build.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
