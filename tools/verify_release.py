#!/usr/bin/env python3
"""Offline integrity check for the OPD2515 iPadOS Lab release bundle.

Run from anywhere:  python3 tools/verify_release.py
The script only reads the extracted bundle; it never touches a device or p17.
"""
from __future__ import annotations

import hashlib
import json
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

EXPECTED_VERSION = "0.1.6"
EXPECTED_TAG = "v0.1.6"
EXPECTED_RELEASE_KIND = "tablet_update_bridge_and_ipados_app"
EXPECTED_KERNEL_RELEASE = "v0.1.1"
KERNEL_PATH = "kernel/kernel-next.macho"
KERNEL_SHA256 = "02486c9729ad78137c278e7cfe71fbede8cf7aead54997471995baf3cf5ff5c1"
KERNEL_SIZE = 97271808
IPA_PATH = f"dist/OPDUpdate-{EXPECTED_VERSION}.ipa"
IPA_ASSET_NAME = f"OPDUpdate-{EXPECTED_VERSION}.ipa"
IPA_SHA256 = "1740a5024999c08c397edbf2bbacaa67689e74766d1a0ba7201b47b720ecb3ff"
IPA_BYTES = 343982
IPA_CDHASH = "fe0609a3ce80af95a2d9fc7337b59ccb3e03668c"
APP_SOURCES = [
    "tools/ios/OPDUpdate/main.m",
    "tools/ios/OPDUpdate/OPDAppDelegate.h",
    "tools/ios/OPDUpdate/OPDAppDelegate.m",
    "tools/ios/OPDUpdate/OPDUpdateViewController.h",
    "tools/ios/OPDUpdate/OPDUpdateViewController.m",
    "tools/ios/OPDUpdate/OPDUIComponents.h",
    "tools/ios/OPDUpdate/OPDUIComponents.m",
    "tools/ios/OPDUpdate/OPDCrypto.h",
    "tools/ios/OPDUpdate/OPDCrypto.m",
    "tools/ios/OPDUpdate/OPDFeed.h",
    "tools/ios/OPDUpdate/OPDFeed.m",
    "tools/ios/OPDUpdate/OPDHwInfo.h",
    "tools/ios/OPDUpdate/OPDHwInfo.m",
    "tools/ios/OPDUpdate/OPDPinStore.h",
    "tools/ios/OPDUpdate/OPDPinStore.m",
    "tools/ios/OPDUpdate/OPDDebugdClient.h",
    "tools/ios/OPDUpdate/OPDDebugdClient.m",
    "tools/ios/OPDUpdate/OPDBridgeClient.h",
    "tools/ios/OPDUpdate/OPDBridgeClient.m",
    "tools/ios/OPDUpdate/OPDNoRedirectDelegate.h",
    "tools/ios/OPDUpdate/OPDNoRedirectDelegate.m",
    "tools/ios/OPDUpdate/HostSelfTest.m",
    "tools/ios/OPDUpdate/build_ipa.py",
    "tools/ios/OPDUpdate/run_crypto_selftest.py",
]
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
    ".adt",
    ".vroot",
    ".pem",
    ".key",
)
FORBIDDEN_NAMES = {
    "IDENTITY.BIN",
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


EXPECTED_HOST_TESTS = 230
EXPECTED_BRIDGE_TESTS = 68
EXPECTED_IPA_TESTS = 25


def verify_tablet_updater(manifest: dict) -> tuple[list[str], list[str]]:
    """Verify the v0.1.6 OPD Update IPA + Mac bridge metadata and artifacts."""
    errors: list[str] = []
    notes: list[str] = []

    def check(cond: bool, msg: str) -> None:
        if not cond:
            errors.append(msg)

    tu = manifest.get("tablet_updater") or {}
    check(isinstance(tu, dict) and bool(tu), "manifest.tablet_updater missing")
    if not isinstance(tu, dict):
        return errors, notes
    check(tu.get("doc") == "docs/tablet-updater.md", "tablet_updater.doc missing/wrong")
    app = tu.get("app") or {}
    bridge = tu.get("bridge") or {}
    security = tu.get("security") or {}
    verification = tu.get("verification") or {}
    check(app.get("bundle_id") == "org.unixnu.opdupdate", "tablet_updater.app.bundle_id wrong")
    check(app.get("display_name") == "OPD 更新", "tablet_updater.app.display_name wrong")
    check(app.get("version") == EXPECTED_VERSION, "tablet_updater.app.version wrong")
    check(str(app.get("build")) == "1", "tablet_updater.app.build wrong")
    check(app.get("ipa_path") == IPA_PATH, "tablet_updater.app.ipa_path wrong")
    check(app.get("ipa_sha256") == IPA_SHA256, "tablet_updater.app.ipa_sha256 wrong")
    check(app.get("ipa_bytes") == IPA_BYTES, "tablet_updater.app.ipa_bytes wrong")
    check(app.get("cdhash") == IPA_CDHASH, "tablet_updater.app.cdhash wrong")
    check(app.get("minimum_ios") == "17.0", "tablet_updater.app.minimum_ios wrong")
    check(app.get("target") == "arm64e-apple-ios27.0", "tablet_updater.app.target wrong")

    bridge_script = ROOT / "skills/opd2515-ipados27-install/scripts/opd_bridge.py"
    check(bridge.get("script") == "skills/opd2515-ipados27-install/scripts/opd_bridge.py",
          "tablet_updater.bridge.script wrong")
    if bridge_script.is_file():
        check(bridge.get("script_sha256") == sha256_file(bridge_script),
              "tablet_updater.bridge.script_sha256 mismatch")
    check(bridge.get("manifest_alg") == "ecdsa-p256-sha256-der",
          "tablet_updater.bridge.manifest_alg wrong")
    check(bridge.get("dry_run_flag") == "--no-apply", "tablet_updater.bridge.dry_run_flag wrong")
    check(bridge.get("apply_command") ==
          "opd2515_oneclick_install.py install --mode next --confirm-write --force-install",
          "tablet_updater.bridge.apply_command wrong")
    routes = bridge.get("routes") or []
    for route in ("GET /u/<token>/feed.json", "POST /u/<token>/ack", "GET /u/<token>/status"):
        check(route in routes, f"tablet_updater.bridge.routes missing {route!r}")

    check(security.get("bundle_bytes_transferred") is False,
          "tablet_updater.security.bundle_bytes_transferred must be false")
    check(security.get("secret_files_served") is False,
          "tablet_updater.security.secret_files_served must be false")
    check(security.get("app_writes_partitions") is False,
          "tablet_updater.security.app_writes_partitions must be false")
    check(security.get("app_embeds_tokens") is False,
          "tablet_updater.security.app_embeds_tokens must be false")
    check(security.get("server_has_no_static_file_route") is True,
          "tablet_updater.security.server_has_no_static_file_route must be true")
    check(set(security.get("app_debugd_routes") or []) == {
        "/v1/hwinfo (read-only)", "/v1/power (mode=android, only after real ack reboot=true)"
    }, "tablet_updater.security.app_debugd_routes unexpected")

    check(verification.get("host_tests_total") == EXPECTED_HOST_TESTS,
          f"tablet_updater.verification.host_tests_total != {EXPECTED_HOST_TESTS}")
    check(verification.get("bridge_tests") == EXPECTED_BRIDGE_TESTS,
          f"tablet_updater.verification.bridge_tests != {EXPECTED_BRIDGE_TESTS}")
    check(verification.get("ipa_tests") == EXPECTED_IPA_TESTS,
          f"tablet_updater.verification.ipa_tests != {EXPECTED_IPA_TESTS}")
    check(verification.get("host_verified") is True,
          "tablet_updater.verification.host_verified must be true")
    check(verification.get("ipa_codesign_verified") is True,
          "tablet_updater.verification.ipa_codesign_verified must be true")
    check(verification.get("real_apply_verified") is False,
          "tablet_updater.verification.real_apply_verified must be false (not hardware-verified)")
    dev = verification.get("device_dry_run") or {}
    check(dev.get("dry_run_verified") is True,
          "tablet_updater.verification.device_dry_run.dry_run_verified must be true")
    check(dev.get("real_apply_verified") is False,
          "tablet_updater.verification.device_dry_run.real_apply_verified must be false")

    # release.json metadata must agree with the manifest.
    skill_release = ROOT / "skills/opd2515-ipados27-install/release.json"
    if skill_release.is_file():
        try:
            meta = json.loads(skill_release.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            errors.append(f"skill release.json invalid: {exc}")
            meta = {}
        rtu = meta.get("tablet_updater") if isinstance(meta, dict) else None
        check(isinstance(rtu, dict), "skill release.json missing tablet_updater metadata")
        if isinstance(rtu, dict):
            check(rtu.get("protocol_schema") == 1,
                  "skill release.json tablet_updater.protocol_schema != 1")
            rapp = rtu.get("app") or {}
            check(rapp.get("bundle_id") == app.get("bundle_id"),
                  "skill release.json tablet_updater.app.bundle_id mismatch")
            check(rapp.get("version") == EXPECTED_VERSION,
                  "skill release.json tablet_updater.app.version mismatch")
            check(rapp.get("ipa_asset") == IPA_ASSET_NAME,
                  "skill release.json tablet_updater.app.ipa_asset mismatch")
            check(rapp.get("ipa_path") == IPA_PATH,
                  "skill release.json tablet_updater.app.ipa_path mismatch")
            check(rtu.get("bridge_script") == bridge.get("script"),
                  "skill release.json tablet_updater.bridge_script mismatch")
            check(rtu.get("doc") == "docs/tablet-updater.md",
                  "skill release.json tablet_updater.doc mismatch")
            check(rtu.get("real_apply_verified") is False,
                  "skill release.json tablet_updater.real_apply_verified must be false")

    # Public documentation and skill must expose the updater safely.
    updater_doc = ROOT / "docs/tablet-updater.md"
    if updater_doc.is_file():
        text = updater_doc.read_text(encoding="utf-8")
        for needle in (IPA_ASSET_NAME, "opd_bridge.py", "--no-apply", "--allow-reapply",
                       "TOFU", "Stable", "opd-debugd"):
            check(needle in text, f"docs/tablet-updater.md missing required topic {needle!r}")
        check("未" in text and ("真实" in text or "硬件" in text),
              "docs/tablet-updater.md must state the real-write verification boundary")
    skill_md = ROOT / "skills/opd2515-ipados27-install/SKILL.md"
    if skill_md.is_file():
        check("opd_bridge.py" in skill_md.read_text(encoding="utf-8"),
              "SKILL.md must reference opd_bridge.py")
    bridge_text = bridge_script.read_text(encoding="utf-8") if bridge_script.is_file() else ""
    for needle in ('BRIDGE_VERSION = "0.1.6"',
                   'if route not in ("feed.json", "ack", "status"):',
                   "/u/{token}/feed.json",
                   "--force-install", "MAX_BODY_BYTES"):
        check(needle in bridge_text, f"opd_bridge.py missing expected marker {needle!r}")

    # Shipped app source guardrails: no tokens, private keys or privileged debugd routes.
    shipped_sources = [rel for rel in APP_SOURCES
                       if rel.endswith((".m", ".h")) and not rel.endswith("HostSelfTest.m")]
    forbidden_source_markers = (
        "X-OPD-Token", "opd2515-dev-token", "/v1/exec", "/v1/fs/write", "/v1/run-bin",
        "/v1/reboot", "/v1/usb-otg", "-----BEGIN",
    )
    for rel in shipped_sources:
        path = ROOT / rel
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for marker in forbidden_source_markers:
            check(marker not in text, f"{rel} contains forbidden app-source marker {marker!r}")

    # IPA artifact: hash, size, structure, Info.plist, secrets, optional codesign.
    ipa = ROOT / IPA_PATH
    if not ipa.is_file():
        errors.append(f"IPA missing: {IPA_PATH}")
        return errors, notes
    actual_size = ipa.stat().st_size
    actual_sha = sha256_file(ipa)
    check(actual_size == IPA_BYTES, f"IPA size {actual_size} != {IPA_BYTES}")
    check(actual_sha == IPA_SHA256, f"IPA sha256 {actual_sha} != {IPA_SHA256}")
    try:
        with zipfile.ZipFile(ipa) as zf:
            names = zf.namelist()
            info_names = [n for n in names if n == "Payload/OPDUpdate.app/Info.plist"]
            check(len(info_names) == 1, "IPA must contain exactly one Payload/OPDUpdate.app/Info.plist")
            check("Payload/OPDUpdate.app/OPDUpdate" in names,
                  "IPA missing Payload/OPDUpdate.app/OPDUpdate")
            for name in names:
                base = Path(name).name
                lower = base.lower()
                if name.endswith("/"):
                    continue
                if base in FORBIDDEN_NAMES or lower.endswith(FORBIDDEN_SUFFIXES):
                    errors.append(f"forbidden file inside IPA: {name}")
                if "hostselftest" in lower or "bridge-demo" in lower or "/bridge/" in lower:
                    errors.append(f"sensitive/host-only file inside IPA: {name}")
                data = zf.read(name)
                for marker in (b"-----BEGIN", b"X-OPD-Token", b"opd2515-dev-token"):
                    if marker in data:
                        errors.append(f"forbidden secret marker {marker!r} inside IPA entry {name}")
            total_uncompressed = sum(zf.getinfo(n).file_size for n in names)
            check(total_uncompressed < 5 * 1024 * 1024,
                  f"IPA uncompressed size {total_uncompressed} looks too large for the metadata-only app")
            if info_names:
                info = plistlib.loads(zf.read(info_names[0]))
                check(info.get("CFBundleIdentifier") == "org.unixnu.opdupdate",
                      "IPA CFBundleIdentifier wrong")
                check(info.get("CFBundleDisplayName") == "OPD 更新",
                      "IPA CFBundleDisplayName wrong")
                check(info.get("CFBundleExecutable") == "OPDUpdate",
                      "IPA CFBundleExecutable wrong")
                check(info.get("CFBundleShortVersionString") == EXPECTED_VERSION,
                      "IPA CFBundleShortVersionString wrong")
                check(str(info.get("CFBundleVersion")) == "1", "IPA CFBundleVersion wrong")
                check(info.get("MinimumOSVersion") == "17.0", "IPA MinimumOSVersion wrong")
                check(info.get("UIDeviceFamily") == [1, 2], "IPA UIDeviceFamily wrong")
                check(isinstance(info.get("NSLocalNetworkUsageDescription"), str)
                      and bool(info.get("NSLocalNetworkUsageDescription")),
                      "IPA NSLocalNetworkUsageDescription missing")
                check(info.get("NSAppTransportSecurity") == {"NSAllowsLocalNetworking": True},
                      "IPA ATS must be local-networking only")
    except (zipfile.BadZipFile, KeyError, plistlib.InvalidFileException) as exc:  # noqa: PERF203
        errors.append(f"IPA is not a valid package: {exc}")

    # Strict codesign verification is only possible on macOS; the hash/plist checks always run.
    if sys.platform == "darwin" and shutil.which("codesign"):
        with tempfile.TemporaryDirectory(prefix="opd-ipa-verify-") as td:
            work = Path(td)
            with zipfile.ZipFile(ipa) as zf:
                zf.extractall(work)
            app = work / "Payload/OPDUpdate.app"
            proc = subprocess.run(["codesign", "--verify", "--strict", "--deep", str(app)],
                                  capture_output=True, text=True, timeout=120)
            check(proc.returncode == 0,
                  f"codesign --verify --strict --deep failed: {(proc.stderr or proc.stdout).strip()[:300]}")
            sig = subprocess.run(["codesign", "--display", "--verbose=4", str(app)],
                                 capture_output=True, text=True, timeout=60)
            out = (sig.stderr or "") + (sig.stdout or "")
            fields = {}
            for line in out.splitlines():
                for key in ("Identifier", "Format", "CDHash", "Page size", "Signature"):
                    if line.startswith(key + "="):
                        fields[key] = line.split("=", 1)[1].strip()
            check(fields.get("Identifier") == "org.unixnu.opdupdate", "IPA codesign Identifier wrong")
            check("arm64e" in fields.get("Format", ""), "IPA codesign Format is not arm64e")
            check(fields.get("Page size") == "4096", "IPA Page size is not 4096")
            check(fields.get("Signature") == "adhoc", "IPA Signature is not adhoc")
            check(fields.get("CDHash") == IPA_CDHASH,
                  f"IPA CDHash {fields.get('CDHash')!r} != {IPA_CDHASH}")
            ent_proc = subprocess.run(["codesign", "-d", "--entitlements", ":-", "--xml", str(app)],
                                      capture_output=True, timeout=60)
            ent_data = ent_proc.stdout or b""
            start = ent_data.find(b"<?xml")
            if start < 0:
                start = ent_data.find(b"<plist")
            try:
                ent = plistlib.loads(ent_data[start:]) if start >= 0 else {}
            except Exception:  # noqa: BLE001
                ent = {}
            check(ent.get("application-identifier") == "ORGUNIXNU.org.unixnu.opdupdate",
                  "IPA entitlement application-identifier wrong")
            check(ent.get("com.apple.developer.team-identifier") == "ORGUNIXNU",
                  "IPA entitlement team-identifier wrong")
            check(ent.get("get-task-allow") is True, "IPA entitlement get-task-allow missing")
            check(set(ent) == {"application-identifier", "com.apple.developer.team-identifier",
                               "get-task-allow"},
                  f"IPA has unexpected entitlements: {sorted(ent)}")
            notes.append(f"IPA codesign verified: {IPA_BYTES} B, CDHash {IPA_CDHASH}, 4 KiB pages, adhoc")
    else:
        notes.append("IPA codesign structural checks skipped (codesign not available on this host)")
    return errors, notes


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
        "docs/tablet-updater.md",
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
        "skills/opd2515-ipados27-install/scripts/opd_bridge.py",
        "skills/opd2515-ipados27-install/scripts/apply_lab_patches.py",
        "skills/opd2515-ipados27-install/scripts/auth_runtime.py",
        "tests/test_apps.py",
        "tests/test_apply_lab_patches.py",
        "tests/test_auth_runtime.py",
        "tests/test_docs.py",
        "tests/test_oneclick_install.py",
        "tests/test_opd_bridge.py",
        "tests/test_opd_update_ipa.py",
        "tests/test_probe.py",
        "tests/test_store.py",
        "tests/test_store_seed.py",
        "tests/wake.cpp",
        ".github/workflows/check.yml",
        ".github/PULL_REQUEST_TEMPLATE.md",
        ".github/ISSUE_TEMPLATE/bug_report.yml",
        ".github/ISSUE_TEMPLATE/app_compat.yml",
        ".github/ISSUE_TEMPLATE/config.yml",
        IPA_PATH,
    ] + APP_SOURCES + [f"patches/xnu/{name}" for name in (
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
        ("docs/tablet-updater.md", (ROOT / "docs/tablet-updater.md").read_text(encoding="utf-8")
         if (ROOT / "docs/tablet-updater.md").is_file() else ""),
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
    check(skill_manifest.get("bridge_script") == "skills/opd2515-ipados27-install/scripts/opd_bridge.py",
          "manifest.oneclick_install.bridge_script missing/wrong")
    check(skill_manifest.get("tablet_updater_doc") == "docs/tablet-updater.md",
          "manifest.oneclick_install.tablet_updater_doc missing/wrong")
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

    # --- v0.1.6 OPD Update app + Mac safe bridge -----------------------------------
    tu_errors, tu_notes = verify_tablet_updater(manifest)
    errors.extend(tu_errors)
    notes.extend(tu_notes)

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
          f"markers {len(REQUIRED_MARKERS)}/{len(REQUIRED_MARKERS)}; "
          f"IPA {IPA_BYTES} bytes sha256 {IPA_SHA256} cdhash {IPA_CDHASH})")
    print("NOTE: kernel is NOT standalone; matching runtime addon + owner trust are required "
          "and intentionally excluded from this public release.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
