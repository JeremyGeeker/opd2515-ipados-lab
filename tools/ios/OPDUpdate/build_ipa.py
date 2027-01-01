#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""Build, ad-hoc sign, verify and package tools/ios/OPDUpdate -> dist/OPDUpdate-0.1.6.ipa.

Targets arm64e-apple-ios27.0 with -fobjc-arc -O2 -Wall -Wextra -Werror. Uses only system
frameworks (UIKit/Foundation/Security/CoreGraphics/QuartzCore) and never embeds bridge
tokens, debugd tokens, private keys, update bundle bytes or the ADT.

Signing: ad-hoc, 4 KiB pages, SHA-256, entitlements compatible with the proven AppSyncProbe
install (ORGUNIXNU / get-task-allow). Verification: `codesign --verify --strict --deep` on
the app bundle AND on the app extracted from the final IPA; the CDHash is compared.

The build does NOT install anything on a device. Device installation is a separate manual
step owned by the maintainer.
"""
from __future__ import annotations

import argparse
import hashlib
import math
import plistlib
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
DEFAULT_OUT = REPO / "dist" / "OPDUpdate-0.1.6.ipa"

APP_NAME = "OPDUpdate"
DISPLAY_NAME = "OPD 更新"
BUNDLE_ID = "org.unixnu.opdupdate"
VERSION = "0.1.6"
BUILD = "1"
MIN_IOS = "17.0"
TEAM_ID = "ORGUNIXNU"
TARGET_TRIPLE = "arm64e-apple-ios27.0"

SHIPPED_SOURCES = [
    "main.m",
    "OPDAppDelegate.m",
    "OPDUpdateViewController.m",
    "OPDUIComponents.m",
    "OPDCrypto.m",
    "OPDFeed.m",
    "OPDHwInfo.m",
    "OPDPinStore.m",
    "OPDDebugdClient.m",
    "OPDBridgeClient.m",
    "OPDNoRedirectDelegate.m",
]
# Non-shipping host-only sources that must never be compiled into the app.
NON_SHIPPING_SOURCES = {"HostSelfTest.m"}

ICON_FILES = [
    ("AppIcon20x20@2x.png", 40),
    ("AppIcon20x20@3x.png", 60),
    ("AppIcon29x29@2x.png", 58),
    ("AppIcon29x29@3x.png", 87),
    ("AppIcon40x40@2x.png", 80),
    ("AppIcon40x40@3x.png", 120),
    ("AppIcon60x60@2x.png", 120),
    ("AppIcon60x60@3x.png", 180),
    ("AppIcon76x76@2x.png", 152),
    ("AppIcon83.5x83.5@2x.png", 167),
    ("AppIcon1024x1024.png", 1024),
]


class BuildError(RuntimeError):
    pass


def run(args: list[object], capture: bool = True) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run([str(a) for a in args], text=True, capture_output=capture, check=False)
    if proc.returncode != 0:
        detail = ""
        if capture:
            detail = (proc.stderr or "") + (proc.stdout or "")
        raise BuildError(f"command failed ({proc.returncode}): {' '.join(str(a) for a in args)}\n{detail.strip()}")
    return proc


def _png_chunk(tag: bytes, payload: bytes) -> bytes:
    crc = zlib.crc32(tag + payload) & 0xFFFFFFFF
    return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", crc)


def render_app_icon_png(size: int) -> bytes:
    """Render an opaque, crisp, supersampled app icon: indigo->teal gradient with a tablet
    outline and two opposing update arrows (white / mint). Pure stdlib RGB PNG."""
    supersample = 3 if size <= 256 else 2
    inv = 1.0 / float(size)
    offsets = [((i + 0.5) / supersample) - 0.5 for i in range(supersample)]
    sample_count = float(supersample * supersample)
    rows = bytearray()
    for y in range(size):
        rows.append(0)  # PNG filter: None
        for x in range(size):
            r_acc = g_acc = b_acc = 0.0
            for oy in offsets:
                ny = (y + 0.5 + oy) * inv
                dy = ny - 0.5
                ady = dy if dy >= 0.0 else -dy
                for ox in offsets:
                    nx = (x + 0.5 + ox) * inv
                    dx = nx - 0.5
                    adx = dx if dx >= 0.0 else -dx

                    # Diagonal midnight-indigo -> teal gradient.
                    t = 0.55 * nx + 0.75 * ny - 0.15
                    if t < 0.0:
                        t = 0.0
                    elif t > 1.0:
                        t = 1.0
                    r = 14.0 + 16.0 * t
                    g = 22.0 + 86.0 * t
                    b = 56.0 + 108.0 * (1.0 - 0.35 * t)

                    # Soft radial glow behind the emblem (squared falloff, no sqrt).
                    d2 = dx * dx + dy * dy
                    glow = 1.0 - d2 * 4.6
                    if glow > 0.0:
                        g2 = glow * glow
                        r += 13.0 * g2
                        g += 48.0 * g2
                        b += 42.0 * g2

                    arrow_r = arrow_g = arrow_b = 0.0
                    arrow_hit = False
                    outline_hit = False

                    # Tablet outline: rounded rect centered at (0, 0), 0.49 x 0.37, radius 0.062.
                    if adx <= 0.285 and ady <= 0.215:
                        hw = 0.245 - 0.062
                        hh = 0.185 - 0.062
                        qx = adx - hw
                        qy = ady - hh
                        ox2 = qx if qx > 0.0 else 0.0
                        oy2 = qy if qy > 0.0 else 0.0
                        inner = qx if qx > qy else qy
                        if inner > 0.0:
                            inner = 0.0
                        sdf = math.sqrt(ox2 * ox2 + oy2 * oy2) + inner - 0.062
                        if -0.026 <= sdf <= 0.026:
                            outline_hit = True

                    # Top arrow (white, pointing right).
                    if -0.145 <= dx <= 0.155 and -0.112 <= dy <= 0.008:
                        in_shaft = (-0.135 <= dx <= 0.078) and (-0.074 <= dy <= -0.030)
                        in_head = False
                        if 0.070 <= dx <= 0.150:
                            half_h = (0.150 - dx) * 0.72
                            in_head = (-0.052 - half_h) <= dy <= (-0.052 + half_h)
                        if in_shaft or in_head:
                            arrow_hit = True
                            arrow_r, arrow_g, arrow_b = 247.0, 250.0, 255.0

                    # Bottom arrow (mint, pointing left).
                    if -0.155 <= dx <= 0.145 and -0.008 <= dy <= 0.112:
                        in_shaft = (-0.078 <= dx <= 0.135) and (0.030 <= dy <= 0.074)
                        in_head = False
                        if -0.150 <= dx <= -0.070:
                            half_h = (dx + 0.150) * 0.72
                            in_head = (0.052 - half_h) <= dy <= (0.052 + half_h)
                        if in_shaft or in_head:
                            arrow_hit = True
                            arrow_r, arrow_g, arrow_b = 92.0, 242.0, 180.0

                    if arrow_hit:
                        r, g, b = arrow_r, arrow_g, arrow_b
                    elif outline_hit:
                        r, g, b = 247.0, 250.0, 255.0

                    r_acc += r
                    g_acc += g
                    b_acc += b
            rows.append(max(0, min(255, int(r_acc / sample_count + 0.5))))
            rows.append(max(0, min(255, int(g_acc / sample_count + 0.5))))
            rows.append(max(0, min(255, int(b_acc / sample_count + 0.5))))

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)  # 8-bit RGB, opaque
    idat = zlib.compress(bytes(rows), level=6)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )


def build_info_plist() -> dict:
    icon_files = ["AppIcon60x60", "AppIcon76x76", "AppIcon83.5x83.5"]
    return {
        "CFBundleDevelopmentRegion": "zh_CN",
        "CFBundleDisplayName": DISPLAY_NAME,
        "CFBundleExecutable": APP_NAME,
        "CFBundleIdentifier": BUNDLE_ID,
        "CFBundleInfoDictionaryVersion": "6.0",
        "CFBundleName": APP_NAME,
        "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": VERSION,
        "CFBundleVersion": BUILD,
        "CFBundleSupportedPlatforms": ["iPhoneOS"],
        "LSRequiresIPhoneOS": True,
        "MinimumOSVersion": MIN_IOS,
        "UIDeviceFamily": [1, 2],
        "UIRequiresFullScreen": False,
        "UILaunchScreen": {},
        "UISupportedInterfaceOrientations": [
            "UIInterfaceOrientationPortrait",
        ],
        "UISupportedInterfaceOrientations~ipad": [
            "UIInterfaceOrientationPortrait",
            "UIInterfaceOrientationPortraitUpsideDown",
            "UIInterfaceOrientationLandscapeLeft",
            "UIInterfaceOrientationLandscapeRight",
        ],
        "UIApplicationSceneManifest": {
            "UIApplicationSupportsMultipleScenes": False,
            "UISceneConfigurations": {
                "UIWindowSceneSessionRoleApplication": [
                    {
                        "UISceneConfigurationName": "Default Configuration",
                        "UISceneDelegateClassName": "OPDSceneDelegate",
                    }
                ]
            },
        },
        "CFBundleIcons": {
            "CFBundlePrimaryIcon": {
                "CFBundleIconFiles": icon_files,
            }
        },
        "CFBundleIcons~ipad": {
            "CFBundlePrimaryIcon": {
                "CFBundleIconFiles": icon_files,
            }
        },
        "NSLocalNetworkUsageDescription": (
            "OPD 更新需要访问本地网络，以连接同一 Wi-Fi 下 Mac 上运行的 opd_bridge.py "
            "更新桥接服务，获取已签名的更新清单与进度。"
        ),
        "NSAppTransportSecurity": {
            "NSAllowsLocalNetworking": True,
        },
    }


def build_entitlements() -> dict:
    # Matches the proven AppSyncProbe install: ORGUNIXNU app id/team + get-task-allow.
    return {
        "application-identifier": f"{TEAM_ID}.{BUNDLE_ID}",
        "com.apple.developer.team-identifier": TEAM_ID,
        "get-task-allow": True,
    }


def _zip_info(name: str, date_time: tuple[int, int, int, int, int, int], is_dir: bool, mode: int) -> zipfile.ZipInfo:
    info = zipfile.ZipInfo(name, date_time=date_time)
    info.create_system = 3  # Unix, so external_attr permissions are honoured
    info.compress_type = zipfile.ZIP_DEFLATED
    if is_dir:
        info.external_attr = ((0o040000 | mode) << 16) | 0x10
    else:
        info.external_attr = (0o100000 | mode) << 16
    return info


def package_ipa(payload_dir: Path, out_ipa: Path) -> None:
    date_time = (2026, 12, 31, 0, 0, 0)
    with zipfile.ZipFile(out_ipa, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        zf.writestr(_zip_info("Payload/", date_time, True, 0o755), b"")
        for item in sorted(payload_dir.rglob("*")):
            rel = item.relative_to(payload_dir.parent).as_posix()
            if item.is_dir():
                zf.writestr(_zip_info(rel + "/", date_time, True, 0o755), b"")
            else:
                mode = 0o755 if (item.stat().st_mode & 0o111) else 0o644
                zf.writestr(_zip_info(rel, date_time, False, mode), item.read_bytes())


def verify_extracted_ipa(ipa_path: Path, expected_cdhash: str, work_dir: Path) -> dict:
    """Extract the final IPA and re-run strict/deep codesign verification on the app."""
    extract_dir = work_dir / "ipa-verify"
    if extract_dir.exists():
        shutil.rmtree(extract_dir)
    extract_dir.mkdir(parents=True)
    with zipfile.ZipFile(ipa_path, "r") as zf:
        for info in zf.infolist():
            name = info.filename
            if name.startswith("/") or ".." in Path(name).parts:
                raise BuildError(f"unsafe zip entry: {name}")
            zf.extract(info, extract_dir)
    app = extract_dir / "Payload" / f"{APP_NAME}.app"
    exe = app / APP_NAME
    if not exe.is_file():
        raise BuildError("extracted IPA is missing Payload/OPDUpdate.app/OPDUpdate")
    exe.chmod(0o755)
    run(["codesign", "--verify", "--strict", "--deep", "--verbose=2", app])
    info = codesign_info(app)
    if info.get("cdhash") != expected_cdhash:
        raise BuildError(f"extracted IPA CDHash mismatch: {info.get('cdhash')} != {expected_cdhash}")
    if info.get("page_size") != "4096":
        raise BuildError(f"extracted IPA page size is {info.get('page_size')}, expected 4096")
    return info


def codesign_info(app: Path) -> dict:
    proc = run(["codesign", "--display", "--verbose=4", app])
    text = (proc.stdout or "") + (proc.stderr or "")
    info: dict[str, str] = {}
    for line in text.splitlines():
        if line.startswith("Identifier="):
            info["identifier"] = line.split("=", 1)[1].strip()
        elif line.startswith("Format="):
            info["format"] = line.split("=", 1)[1].strip()
        elif line.startswith("CDHash="):
            info["cdhash"] = line.split("=", 1)[1].strip()
        elif line.startswith("Page size="):
            info["page_size"] = line.split("=", 1)[1].strip()
        elif line.startswith("Signature="):
            info["signature"] = line.split("=", 1)[1].strip()
        elif line.startswith("TeamIdentifier="):
            info["team"] = line.split("=", 1)[1].strip()
        elif line.startswith("Hash type="):
            info["hash_type"] = line.split("=", 1)[1].strip()
    return info


def codesign_entitlements(app: Path) -> dict:
    proc = run(["codesign", "--display", "--entitlements", "-", "--xml", app])
    xml = proc.stdout or ""
    start = xml.find("<?xml")
    if start < 0:
        raise BuildError("could not extract entitlements from codesign output")
    return plistlib.loads(xml[start:].encode("utf-8"))


def verify_macho(exe: Path) -> dict:
    """Minimal Mach-O sanity check (arm64e, iOS platform, PIE) without otool."""
    data = exe.read_bytes()
    magic, cputype, cpusubtype, filetype, ncmds, sizeofcmds, flags = struct.unpack_from("<IIIIIII", data, 0)
    if magic != 0xFEEDFACF:
        raise BuildError("executable is not a thin 64-bit Mach-O")
    if cputype != 0x0100000C:
        raise BuildError(f"unexpected Mach-O cputype 0x{cputype:x}")
    if (cpusubtype & 0x00FFFFFF) != 2:
        raise BuildError(f"executable is not arm64e (cpusubtype 0x{cpusubtype:x})")
    if filetype != 2:
        raise BuildError("executable is not MH_EXECUTE")
    if (flags & 0x200000) == 0:
        raise BuildError("executable is not PIE")
    offset = 32
    platform = None
    minos = None
    dylibs: list[str] = []
    for _ in range(ncmds):
        cmd, cmdsize = struct.unpack_from("<II", data, offset)
        if cmdsize < 8:
            raise BuildError("corrupt Mach-O load command")
        if cmd == 0x32:  # LC_BUILD_VERSION
            platform, minos_raw, sdk_raw = struct.unpack_from("<III", data, offset + 8)
            minos = (minos_raw >> 16, (minos_raw >> 8) & 0xFF, minos_raw & 0xFF)
        elif cmd == 0x0C:  # LC_LOAD_DYLIB
            name_offset = struct.unpack_from("<I", data, offset + 8)[0]
            end = data.find(b"\x00", offset + name_offset)
            dylibs.append(data[offset + name_offset:end].decode("utf-8", "replace"))
        offset += cmdsize
    if platform != 2:
        raise BuildError(f"Mach-O platform is {platform}, expected 2 (iOS)")
    return {
        "cpusubtype": cpusubtype,
        "minos": ".".join(str(p) for p in minos) if minos else "unknown",
        "platform": platform,
        "dylibs": dylibs,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help=f"Output .ipa path (default: {DEFAULT_OUT})")
    parser.add_argument("--verbose", action="store_true", help="Print every compile/codesign command")
    args = parser.parse_args(argv)

    if sys.platform != "darwin":
        print("ERROR: building the IPA requires macOS with Xcode (clang, codesign, plutil).", file=sys.stderr)
        return 2

    out_ipa = args.out.resolve()
    out_ipa.parent.mkdir(parents=True, exist_ok=True)

    sources = [HERE / name for name in SHIPPED_SOURCES]
    missing = [p.name for p in sources if not p.is_file()]
    if missing:
        print(f"ERROR: missing sources: {', '.join(missing)}", file=sys.stderr)
        return 2
    if any(p.name in NON_SHIPPING_SOURCES for p in sources):
        print("ERROR: non-shipping host test source must not be compiled into the app.", file=sys.stderr)
        return 2

    sdk = run(["xcrun", "--sdk", "iphoneos", "--show-sdk-path"]).stdout.strip()

    with tempfile.TemporaryDirectory(prefix="opdupdate-ipa-") as td:
        work = Path(td)
        payload = work / "Payload"
        app = payload / f"{APP_NAME}.app"
        app.mkdir(parents=True)

        exe = app / APP_NAME
        compile_cmd: list[object] = [
            "xcrun", "clang",
            "-target", TARGET_TRIPLE,
            "-isysroot", sdk,
            "-fobjc-arc",
            "-O2",
            "-Wall", "-Wextra", "-Werror",
            "-fstack-protector-strong",
            "-framework", "UIKit",
            "-framework", "Foundation",
            "-framework", "Security",
            "-framework", "CoreGraphics",
            "-framework", "QuartzCore",
            *sources,
            "-o", exe,
        ]
        if args.verbose:
            print("$", " ".join(str(c) for c in compile_cmd))
        run(compile_cmd)

        (app / "PkgInfo").write_bytes(b"APPL????")
        info_plist = build_info_plist()
        info_path = app / "Info.plist"
        info_path.write_bytes(plistlib.dumps(info_plist, fmt=plistlib.FMT_XML, sort_keys=True))
        run(["plutil", "-lint", info_path])

        icon_cache: dict[int, bytes] = {}
        for name, px in ICON_FILES:
            if px not in icon_cache:
                icon_cache[px] = render_app_icon_png(px)
            (app / name).write_bytes(icon_cache[px])

        entitlements = build_entitlements()
        ent_path = work / f"{APP_NAME}.entitlements"
        ent_path.write_bytes(plistlib.dumps(entitlements, fmt=plistlib.FMT_XML, sort_keys=True))

        sign_cmd: list[object] = [
            "codesign", "--force", "--sign", "-",
            "--pagesize", "4096",
            "--digest-algorithm", "sha256",
            "--identifier", BUNDLE_ID,
            "--entitlements", ent_path,
            app,
        ]
        if args.verbose:
            print("$", " ".join(str(c) for c in sign_cmd))
        sign_proc = run(sign_cmd, capture=False) if args.verbose else run(sign_cmd)
        sign_warnings = ((sign_proc.stdout or "") + (sign_proc.stderr or "")).strip()

        # Strict verification before packaging.
        verify_proc = run(["codesign", "--verify", "--strict", "--deep", "--verbose=2", app])
        info = codesign_info(app)
        if info.get("identifier") != BUNDLE_ID:
            raise BuildError(f"codesign identifier is {info.get('identifier')!r}, expected {BUNDLE_ID!r}")
        if "arm64e" not in info.get("format", ""):
            raise BuildError(f"unexpected codesign format: {info.get('format')!r}")
        if info.get("page_size") != "4096":
            raise BuildError(f"page size is {info.get('page_size')!r}, expected '4096'")
        if info.get("signature") != "adhoc":
            raise BuildError(f"signature is {info.get('signature')!r}, expected adhoc")
        if not info.get("hash_type", "").startswith("sha256"):
            raise BuildError(f"hash type is {info.get('hash_type')!r}, expected sha256")
        if "cdhash" not in info:
            raise BuildError("codesign output is missing CDHash")
        signed_entitlements = codesign_entitlements(app)
        if signed_entitlements != entitlements:
            raise BuildError(f"signed entitlements mismatch: {signed_entitlements!r} != {entitlements!r}")

        macho = verify_macho(exe)
        unexpected = [d for d in macho["dylibs"]
                      if not (d.startswith("/System/Library/Frameworks/") or d.startswith("/usr/lib/"))]
        if unexpected:
            raise BuildError(f"unexpected non-system dylibs: {unexpected}")

        tmp_ipa = work / f"{APP_NAME}.ipa"
        package_ipa(payload, tmp_ipa)
        extracted = verify_extracted_ipa(tmp_ipa, info["cdhash"], work)
        shutil.move(str(tmp_ipa), str(out_ipa))

    data = out_ipa.read_bytes()
    sha256 = hashlib.sha256(data).hexdigest()

    print(f"PASS: built {out_ipa} ({len(data):,} B)")
    print(f"  sha256: {sha256}")
    print(f"  CDHash: {info['cdhash']}")
    print(f"  Format: {info.get('format', '?')}")
    print(f"  Identifier: {info.get('identifier', '?')}")
    print(f"  Page size: {info.get('page_size', '?')}  Hash type: {info.get('hash_type', '?')}  Signature: {info.get('signature', '?')}")
    print(f"  MinimumOSVersion: {MIN_IOS}  Version: {VERSION} ({BUILD})  Bundle: {BUNDLE_ID}")
    print(f"  Mach-O: arm64e cpusubtype=0x{macho['cpusubtype']:x} platform=iOS minos={macho['minos']} dylibs={len(macho['dylibs'])}")
    print(f"  Entitlements: application-identifier={signed_entitlements['application-identifier']}, "
          f"team={signed_entitlements['com.apple.developer.team-identifier']}, get-task-allow={signed_entitlements['get-task-allow']}")
    verify_out = ((verify_proc.stdout or "") + (verify_proc.stderr or "")).strip()
    print(f"  codesign --verify --strict --deep: OK (app and extracted IPA; extracted CDHash={extracted['cdhash']})")
    if verify_out:
        print(f"  verify output: {verify_out}")
    if sign_warnings:
        print(f"  signer output: {sign_warnings}")
    print("  Not installed on any device (manual install only).")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except BuildError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
