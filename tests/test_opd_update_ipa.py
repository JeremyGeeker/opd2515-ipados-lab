# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""Offline validation for the native OPDUpdate IPA and its source/build guardrails.

The IPA artifact checks are skipped cleanly when dist/OPDUpdate-0.1.6.ipa is absent
(CI checkouts omit gitignored build outputs). Set OPDUPDATE_IPA to validate a copy
elsewhere (e.g. an extracted release tarball). All Python zip/plist/Mach-O checks run
on Linux as well; codesign strict/pagesize checks and the macOS openssl P-256 harness
are skipped with an explicit message on non-macOS hosts.
"""
from __future__ import annotations

import functools
import importlib.util
import os
import plistlib
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP_DIR = ROOT / "tools" / "ios" / "OPDUpdate"
DEFAULT_IPA = ROOT / "dist" / "OPDUpdate-0.1.6.ipa"

EXPECTED_BUNDLE_ID = "org.unixnu.opdupdate"
EXPECTED_DISPLAY_NAME = "OPD 更新"
EXPECTED_VERSION = "0.1.6"
EXPECTED_BUILD = "1"
EXPECTED_EXECUTABLE = "OPDUpdate"
EXPECTED_TEAM = "ORGUNIXNU"
EXPECTED_APP_PREFIX = f"Payload/{EXPECTED_EXECUTABLE}.app/"
EXPECTED_ENTITLEMENTS = {
    "application-identifier": f"{EXPECTED_TEAM}.{EXPECTED_BUNDLE_ID}",
    "com.apple.developer.team-identifier": EXPECTED_TEAM,
    "get-task-allow": True,
}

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
HEADER_SOURCES = [
    "OPDAppDelegate.h",
    "OPDUpdateViewController.h",
    "OPDUIComponents.h",
    "OPDCrypto.h",
    "OPDFeed.h",
    "OPDHwInfo.h",
    "OPDPinStore.h",
    "OPDDebugdClient.h",
    "OPDBridgeClient.h",
    "OPDNoRedirectDelegate.h",
]
HOST_ONLY_FILES = ["HostSelfTest.m", "run_crypto_selftest.py"]

A11Y_IDS = [
    "opd.statusLabel",
    "opd.phaseLabel",
    "opd.statusDot",
    "opd.heroCard",
    "opd.hw.card",
    "opd.hw.stateLabel",
    "opd.hw.osLabel",
    "opd.hw.kernelLabel",
    "opd.hw.bootLabel",
    "opd.hw.powerLabel",
    "opd.hw.batteryLabel",
    "opd.bridge.urlField",
    "opd.bridge.pasteButton",
    "opd.bridge.saveCheckButton",
    "opd.bridge.resetPairingButton",
    "opd.bridge.fingerprintLabel",
    "opd.bridge.progressLabel",
    "opd.update.releaseLabel",
    "opd.update.dryRunBadge",
    "opd.update.buildLabel",
    "opd.update.slotLabel",
    "opd.update.filesLabel",
    "opd.update.signatureLabel",
    "opd.update.bundleShaLabel",
    "opd.update.notesLabel",
    "opd.update.instructionsLabel",
    "opd.update.manifestButton",
    "opd.update.placeholderLabel",
    "opd.action.primaryButton",
    "opd.action.explanationLabel",
    "opd.action.progressView",
    "opd.action.progressLabel",
    "opd.action.statusMessageLabel",
    "opd.action.step1",
    "opd.action.step2",
    "opd.action.step3",
    "opd.action.step4",
    "opd.action.resultTitle",
    "opd.action.resultDetail",
    "opd.action.nextStepsLabel",
    "opd.footer.safetyLabel",
    "opd.footer.versionLabel",
]

FORBIDDEN_BINARY_PATTERNS = [
    b"-----BEGIN ",
    b"BEGIN PRIVATE KEY",
    b"BEGIN EC PRIVATE KEY",
    b"BEGIN RSA PRIVATE KEY",
    b"ecdsa-p256.pem",
    b"public-key.raw",
    b"X-OPD-Token",
    b"x-opd-token",
    b"debugd_token",
    b"debugd token",
    b"bridge/token",
    b"HostSelfTest",
    b"openssl",
    b"SecKeyCreateRandomKey",
    b"SecItemCopyMatching",
]

KNOWN_UPDATE_FILES = {
    "kernel-next.macho",
    "kernel-next.macho.adt",
    "kernel-next.macho.gpuaddon",
    "kernel-next.macho.trustcache",
    "kernel-next.macho.vroot",
    "unixnu.toml",
}

MACOS_ONLY_MESSAGE = "codesign/pagesize verification requires macOS (skipped on Linux CI)"


@functools.lru_cache(maxsize=1)
def load_build_module():
    spec = importlib.util.spec_from_file_location("opd_update_build_ipa", APP_DIR / "build_ipa.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def locate_ipa() -> Path:
    override = os.environ.get("OPDUPDATE_IPA")
    if override:
        return Path(override).expanduser()
    return DEFAULT_IPA


def read_source(name: str) -> str:
    return (APP_DIR / name).read_text(encoding="utf-8")


def method_body(source: str, start_marker: str, end_marker: str) -> str:
    start = source.index(start_marker)
    end = source.index(end_marker, start)
    return source[start:end]


def png_chunks(data: bytes) -> dict[bytes, bytes]:
    assert data[:8] == b"\x89PNG\r\n\x1a\n", "bad PNG signature"
    pos = 8
    chunks: dict[bytes, bytes] = {}
    while pos + 8 <= len(data):
        length, tag = struct.unpack_from(">I4s", data, pos)
        payload = data[pos + 8:pos + 8 + length]
        chunks[tag] = payload
        pos += 12 + length
    return chunks


def parse_png_header(data: bytes) -> dict:
    chunks = png_chunks(data)
    width, height, bit_depth, color_type, compression, filter_method, interlace = struct.unpack(">IIBBBBB", chunks[b"IHDR"])
    return {
        "width": width,
        "height": height,
        "bit_depth": bit_depth,
        "color_type": color_type,
        "compression": compression,
        "filter": filter_method,
        "interlace": interlace,
        "chunks": chunks,
    }


def expected_icon_size(filename: str) -> int:
    match = re.fullmatch(r"AppIcon([0-9.]+)x\1(?:@([0-9])x)?\.png", filename)
    assert match is not None, f"unexpected icon filename {filename}"
    base = float(match.group(1))
    scale = int(match.group(2) or "1")
    return int(round(base * scale))


def parse_macho(data: bytes) -> dict:
    magic, cputype, cpusubtype, filetype, ncmds, sizeofcmds, flags, reserved = struct.unpack_from("<IIIIIIII", data, 0)
    info = {
        "magic": magic,
        "cputype": cputype,
        "cpusubtype": cpusubtype,
        "filetype": filetype,
        "ncmds": ncmds,
        "sizeofcmds": sizeofcmds,
        "flags": flags,
        "reserved": reserved,
        "dylibs": [],
        "build_versions": [],
        "has_code_signature": False,
        "has_main": False,
        "has_encryption_info": False,
    }
    offset = 32
    for _ in range(ncmds):
        cmd, cmdsize = struct.unpack_from("<II", data, offset)
        if cmdsize < 8 or offset + cmdsize > len(data):
            raise AssertionError("corrupt Mach-O load command")
        if cmd == 0x32:  # LC_BUILD_VERSION
            platform, minos_raw, sdk_raw, ntools = struct.unpack_from("<IIII", data, offset + 8)
            info["build_versions"].append({
                "platform": platform,
                "minos": (minos_raw >> 16, (minos_raw >> 8) & 0xFF, minos_raw & 0xFF),
                "sdk": (sdk_raw >> 16, (sdk_raw >> 8) & 0xFF, sdk_raw & 0xFF),
                "ntools": ntools,
            })
        elif cmd == 0x0C:  # LC_LOAD_DYLIB
            name_offset = struct.unpack_from("<I", data, offset + 8)[0]
            end = data.find(b"\x00", offset + name_offset)
            if end < 0:
                raise AssertionError("unterminated dylib name")
            info["dylibs"].append(data[offset + name_offset:end].decode("utf-8", "replace"))
        elif cmd == 0x1D:  # LC_CODE_SIGNATURE
            info["has_code_signature"] = True
        elif cmd == 0x80000028:  # LC_MAIN
            info["has_main"] = True
        elif cmd == 0x21:  # LC_ENCRYPTION_INFO_64
            info["has_encryption_info"] = True
        offset += cmdsize
    return info


# ---------------------------------------------------------------------------
# Source-level guardrails (always run, including on Linux without the IPA)
# ---------------------------------------------------------------------------


class OPDUpdateSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.build = load_build_module()

    def test_required_sources_present(self):
        for name in SHIPPED_SOURCES + HEADER_SOURCES + HOST_ONLY_FILES:
            with self.subTest(file=name):
                self.assertTrue((APP_DIR / name).is_file(), f"missing {name}")
        self.assertTrue((APP_DIR / "build_ipa.py").is_file())
        self.assertFalse((APP_DIR / ".token").exists())
        self.assertFalse((APP_DIR / "ecdsa-p256.pem").exists())
        self.assertFalse((APP_DIR / "public-key.raw").exists())
        for path in APP_DIR.iterdir():
            if path.is_file():
                self.assertNotIn(path.suffix, {".pem", ".key", ".der", ".adt", ".vroot", ".trustcache", ".gpuaddon", ".img", ".bin", ".ipa"},
                                   f"unexpected binary/secret material in app sources: {path.name}")

    def test_build_script_configuration(self):
        self.assertEqual(self.build.BUNDLE_ID, EXPECTED_BUNDLE_ID)
        self.assertEqual(self.build.DISPLAY_NAME, EXPECTED_DISPLAY_NAME)
        self.assertEqual(self.build.VERSION, EXPECTED_VERSION)
        self.assertEqual(self.build.BUILD, EXPECTED_BUILD)
        self.assertEqual(self.build.MIN_IOS, "17.0")
        self.assertEqual(self.build.TEAM_ID, EXPECTED_TEAM)
        self.assertEqual(self.build.TARGET_TRIPLE, "arm64e-apple-ios27.0")
        self.assertEqual(self.build.DEFAULT_OUT, DEFAULT_IPA)
        self.assertEqual(set(self.build.SHIPPED_SOURCES), set(SHIPPED_SOURCES))
        self.assertNotIn("HostSelfTest.m", self.build.SHIPPED_SOURCES)
        self.assertIn("HostSelfTest.m", self.build.NON_SHIPPING_SOURCES)
        for name in self.build.SHIPPED_SOURCES:
            self.assertTrue((APP_DIR / name).is_file(), name)

        source = read_source("build_ipa.py")
        for flag in ["-fobjc-arc", "-O2", "-Wall", "-Wextra", "-Werror", "-fstack-protector-strong",
                     "-target", "arm64e-apple-ios27.0", "--pagesize", "4096",
                     "--digest-algorithm", "sha256", "--verify", "--strict", "--deep",
                     "--entitlements", "--identifier", "plutil", "-lint"]:
            with self.subTest(flag=flag):
                self.assertIn(flag, source)
        for offline_marker in ["pad_debug", "install-ipa", "devicectl", "simctl", "adb "]:
            self.assertNotIn(offline_marker, source, f"build script must not install on device: {offline_marker}")
        self.assertIn("--out", source)
        self.assertIn("Not installed on any device", source)
        self.assertNotIn("shell=True", source)

    def test_plist_and_entitlements_builders(self):
        info = self.build.build_info_plist()
        self.assertEqual(info["CFBundleIdentifier"], EXPECTED_BUNDLE_ID)
        self.assertEqual(info["CFBundleDisplayName"], EXPECTED_DISPLAY_NAME)
        self.assertEqual(info["CFBundleExecutable"], EXPECTED_EXECUTABLE)
        self.assertEqual(info["CFBundleShortVersionString"], EXPECTED_VERSION)
        self.assertEqual(info["CFBundleVersion"], EXPECTED_BUILD)
        self.assertEqual(info["CFBundleName"], EXPECTED_EXECUTABLE)
        self.assertEqual(info["CFBundlePackageType"], "APPL")
        self.assertEqual(info["MinimumOSVersion"], "17.0")
        self.assertEqual(info["UIDeviceFamily"], [1, 2])
        self.assertTrue(info["LSRequiresIPhoneOS"])
        self.assertFalse(info["UIRequiresFullScreen"])
        self.assertIn("UIDeviceFamily", info)
        self.assertIn("UILaunchScreen", info)
        self.assertIn("UIInterfaceOrientationPortrait", info["UISupportedInterfaceOrientations"])
        ipad = info["UISupportedInterfaceOrientations~ipad"]
        self.assertIn("UIInterfaceOrientationPortrait", ipad)
        self.assertIn("UIInterfaceOrientationLandscapeLeft", ipad)
        self.assertIn("UIInterfaceOrientationLandscapeRight", ipad)
        scene = info["UIApplicationSceneManifest"]
        self.assertFalse(scene["UIApplicationSupportsMultipleScenes"])
        session = scene["UISceneConfigurations"]["UIWindowSceneSessionRoleApplication"][0]
        self.assertEqual(session["UISceneDelegateClassName"], "OPDSceneDelegate")
        self.assertEqual(session["UISceneConfigurationName"], "Default Configuration")

        description = info["NSLocalNetworkUsageDescription"]
        self.assertIsInstance(description, str)
        self.assertGreater(len(description), 10)
        self.assertIn("本地网络", description)
        self.assertIn("opd_bridge.py", description)
        ats = info["NSAppTransportSecurity"]
        self.assertIs(ats.get("NSAllowsLocalNetworking"), True)
        self.assertIsNot(ats.get("NSAllowsArbitraryLoads"), True)

        icons = info["CFBundleIcons"]["CFBundlePrimaryIcon"]["CFBundleIconFiles"]
        self.assertEqual(icons, ["AppIcon60x60", "AppIcon76x76", "AppIcon83.5x83.5"])
        self.assertEqual(info["CFBundleIcons~ipad"]["CFBundlePrimaryIcon"]["CFBundleIconFiles"], icons)

        entitlements = self.build.build_entitlements()
        self.assertEqual(entitlements, EXPECTED_ENTITLEMENTS)
        self.assertEqual(entitlements["application-identifier"], "ORGUNIXNU.org.unixnu.opdupdate")
        self.assertEqual(entitlements["com.apple.developer.team-identifier"], "ORGUNIXNU")
        self.assertIs(entitlements["get-task-allow"], True)
        self.assertNotIn("keychain-access-groups", entitlements)
        self.assertNotIn("com.apple.developer.networking.multicast", entitlements)

    def test_icon_renderer_produces_opaque_supersampled_rgb_png(self):
        size = 60
        data = self.build.render_app_icon_png(size)
        header = parse_png_header(data)
        self.assertEqual((header["width"], header["height"]), (size, size))
        self.assertEqual(header["bit_depth"], 8)
        self.assertEqual(header["color_type"], 2, "icon must be opaque RGB (no alpha channel)")
        self.assertEqual(header["compression"], 0)
        self.assertEqual(header["filter"], 0)
        self.assertEqual(header["interlace"], 0)
        raw = zlib.decompress(header["chunks"][b"IDAT"])
        self.assertEqual(len(raw), size * (1 + size * 3))
        pixels = set()
        for y in range(0, size, 3):
            row_start = y * (1 + size * 3) + 1
            for x in range(0, size, 3):
                pixels.add(raw[row_start + x * 3:row_start + x * 3 + 3])
        self.assertGreater(len(pixels), 20, "icon should contain gradient + emblem detail")
        # 120px (60@2x) and 180px renderers must also work for each icon slot.
        for name, px in self.build.ICON_FILES:
            with self.subTest(icon=name):
                self.assertGreater(px, 0)
                self.assertEqual(expected_icon_size(name), px)
        source = read_source("build_ipa.py")
        self.assertIn("supersample = 3 if size <= 256 else 2", source)
        self.assertIn("AppIcon83.5x83.5@2x.png", source)

    def test_version_and_identity_constants_consistent(self):
        feed = read_source("OPDFeed.h") + read_source("OPDFeed.m")
        for text in ['@"org.unixnu.opdupdate"', '@"0.1.6"', '@"1"', '@"ecdsa-p256-sha256-der"',
                     '@"opd2515-bridge-feed"', '@"org.unixnu.opdupdate"', '@"org.unixnu.opdcontrol"']:
            self.assertIn(text, feed)
        vc = read_source("OPDUpdateViewController.m")
        self.assertIn("v0.1.6", vc)
        self.assertIn("OPDUpdate v0.1.6 (1)", vc)
        self.assertIn("opd2515-bridge-bundle-v1", read_source("OPDFeed.m"))
        self.assertIn("opd2515-bridge-bundle-v1", read_source("HostSelfTest.m"))

    def test_crypto_uses_security_framework_and_raw_x963_keys(self):
        crypto = read_source("OPDCrypto.m")
        for needle in [
            "SecKeyCreateWithData",
            "SecKeyVerifySignature",
            "kSecKeyAlgorithmECDSASignatureMessageX962SHA256",
            "kSecAttrKeyTypeECSECPrimeRandom",
            "kSecAttrKeyClassPublic",
            "kSecAttrKeySizeInBits",
            "raw.length != 65",
            "bytes[0] == 0x04",
            "CC_SHA256",
            "OPDHexString((const unsigned char *)digest.bytes, 8, NO)",
            "[OPDKeyIdFromRawPublicKey(raw) uppercaseString]",
        ]:
            with self.subTest(needle=needle):
                self.assertIn(needle, crypto)
        self.assertNotIn("kSecAttrKeyClassPrivate", crypto)
        self.assertNotIn("SecKeyCreateRandomKey", crypto)
        self.assertNotIn("SecItem", crypto)
        self.assertNotIn("SecKeyCreateSignature", crypto)
        feed = read_source("OPDFeed.m")
        verify_pos = feed.index("OPDVerifyECDSAP256SHA256Signature(rawPublicKey, payloadBytes, signature")
        parse_pos = feed.index("OPDParseFeedPayload(payloadBytes")
        self.assertLess(verify_pos, parse_pos, "payload must only be parsed after signature verification")
        self.assertIn("[computedKeyId isEqualToString:keyId]", feed)
        self.assertIn("OPDStrictBase64Decode", feed)
        self.assertIn("strict", read_source("OPDCrypto.m").lower())
        self.assertIn("OPDConstantTimeEqualData", crypto)

    def test_feed_parser_enforces_protocol_fields(self):
        feed = read_source("OPDFeed.m")
        for needle in [
            "OPDRequiredFileNames",
            "kernel-next.macho",
            "kernel-next.macho.adt",
            "kernel-next.macho.gpuaddon",
            "kernel-next.macho.trustcache",
            "kernel-next.macho.vroot",
            "unixnu.toml",
            "bundle_bytes 与文件大小之和不一致",
            "bundle_sha256 与 release/build_id/文件列表不一致",
            "feed_id 与 session/bundle 信息不一致",
            "文件列表必须恰好包含 6 个更新包文件",
            "文件列表未按名称升序排列",
            "目标槽位不是 NEXT",
            "目标设备不是 OPD2515",
            "重启模式不是 android",
            "OPDComputeBundleSha256",
            "OPDComputeFeedId",
            "ecdsa-p256-sha256-der",
        ]:
            with self.subTest(needle=needle):
                self.assertIn(needle, feed)
        self.assertIn("if (!OPDJSONBool(dict[@\"dry_run\"], &dryRun))", feed)
        self.assertIn("OPDIsLowerHex(session, 16)", feed)
        self.assertIn("OPDIsLowerHex(feedId, 32)", feed)
        self.assertIn("OPDIsLowerHex(bundleSha, 64)", feed)

    def test_power_gate_blocks_unless_all_conditions_hold(self):
        feed = read_source("OPDFeed.m")
        gate = method_body(feed, "BOOL OPDShouldInvokePower(", "\nNSData *OPDBuildAckBody(")
        for needle in [
            "if (httpStatus != 200) return NO;",
            "if (feedDryRun) return NO;",
            'if (!OPDJSONBool(ackJSON[@"ok"], &ok) || !ok) return NO;',
            'if (!OPDJSONBool(ackJSON[@"accepted"], &accepted) || !accepted) return NO;',
            'if (!OPDJSONBool(ackJSON[@"reboot"], &reboot) || !reboot) return NO;',
            'if (!OPDJSONBool(ackJSON[@"dry_run"], &dryRun)) return NO;',
            "if (dryRun) return NO;",
            'if (![feedId isKindOfClass:[NSString class]] || ![(NSString *)feedId isEqualToString:expectedFeedId]) return NO;',
        ]:
            with self.subTest(needle=needle):
                self.assertIn(needle, gate)

        vc = read_source("OPDUpdateViewController.m")
        submit = method_body(vc, "- (void)submitAckAndMaybePower {", "- (void)handleAckFailureWithMessage:")
        self.assertIn("BOOL dryRun = ack.dryRun || envelope.payload.dryRun;", submit)
        self.assertIn("BOOL shouldPower = OPDShouldInvokePower(httpStatus, json, envelope.payload.feedId, envelope.payload.dryRun);", submit)
        self.assertLess(submit.index("BOOL dryRun = "), submit.index("if (dryRun) {"))
        self.assertLess(submit.index("if (dryRun) {"), submit.index("if (shouldPower) {"))
        self.assertLess(submit.index("if (shouldPower) {"), submit.index("[self performPowerAndroid];"))
        self.assertLess(submit.index("OPDShouldInvokePower("), submit.index("[self performPowerAndroid];"))
        self.assertEqual(vc.count("[self performPowerAndroid]"), 1, "only one guarded power call site")
        self.assertEqual(vc.count("performPowerAndroid"), 2, "declaration/definition + single guarded call")
        power = method_body(vc, "- (void)performPowerAndroid {", "#pragma mark - Text field / gestures")
        self.assertEqual(power.count("powerAndroidWithCompletion"), 1)
        self.assertIn("[OPDDebugdClient sharedClient]", power)

        debugd = read_source("OPDDebugdClient.m")
        self.assertEqual(debugd.count("powerAndroidWithCompletion"), 1)
        self.assertEqual(debugd.count('@"/v1/power"'), 1)
        self.assertIn('@{@"mode": @"android"}', debugd)
        self.assertNotIn("dry_run", debugd)
        self.assertNotIn("dryRun", debugd)

    def test_debugd_client_uses_only_safe_loopback_routes_with_header_fallback(self):
        debugd = read_source("OPDDebugdClient.m")
        self.assertIn('static NSString *const OPDDebugdBaseURLString = @"http://127.0.0.1:2727";', debugd)
        routes = set(re.findall(r'"/v1/[a-z0-9-]+"', debugd))
        self.assertEqual(routes, {'"/v1/hwinfo"', '"/v1/power"'})
        self.assertNotIn("/v1/reboot", debugd)
        self.assertNotIn("/v1/usb-otg", debugd)
        self.assertNotIn("/v1/ps", debugd)
        self.assertNotIn("/v1/ping", debugd)
        self.assertIn('@"X-OPD-Client"', debugd)
        self.assertIn('@"X-OPD-Confirm"', debugd)
        self.assertNotIn("X-OPD-Token", debugd)
        self.assertIn("@[OPDDebugdClientHeaderNew, OPDDebugdClientHeaderLegacy]", debugd)
        self.assertIn("http.statusCode == 401 && allowFallback", debugd)
        self.assertIn("self.cachedHeaderIndex = index;", debugd)
        self.assertIn("self.acceptedClientHeader = self.candidateHeaders[index];", debugd)
        feed_h = read_source("OPDFeed.h")
        self.assertIn('extern NSString *const OPDDebugdClientHeaderNew;     // org.unixnu.opdupdate', feed_h)
        self.assertIn('extern NSString *const OPDDebugdClientHeaderLegacy;  // org.unixnu.opdcontrol', feed_h)
        feed_m = read_source("OPDFeed.m")
        self.assertIn('NSString *const OPDDebugdClientHeaderNew = @"org.unixnu.opdupdate";', feed_m)
        self.assertIn('NSString *const OPDDebugdClientHeaderLegacy = @"org.unixnu.opdcontrol";', feed_m)
        # Public API exposes only hwinfo + power; no arbitrary path/host/token parameter.
        header = read_source("OPDDebugdClient.h")
        self.assertIn("fetchHwInfoWithCompletion", header)
        self.assertIn("powerAndroidWithCompletion", header)
        self.assertNotIn("token", header.lower())
        # No redirects (bridge token must never be forwarded).
        self.assertIn("completionHandler(nil);", read_source("OPDNoRedirectDelegate.m"))
        self.assertIn("OPDNoRedirectDelegate", read_source("OPDDebugdClient.m"))
        self.assertIn("OPDNoRedirectDelegate", read_source("OPDBridgeClient.m"))

    def test_bridge_client_is_route_limited_and_token_free(self):
        bridge = read_source("OPDBridgeClient.m")
        self.assertIn("endpoint.feedURL", bridge)
        self.assertIn("endpoint.statusURL", bridge)
        self.assertIn("endpoint.ackURL", bridge)
        self.assertIn("HTTPShouldSetCookies = NO", bridge)
        self.assertIn("HTTPCookieAcceptPolicy = NSHTTPCookieAcceptPolicyNever", bridge)
        self.assertIn("URLCache = nil", bridge)
        self.assertNotIn("X-OPD-Token", bridge)
        for forbidden in ["NSAllowsArbitraryLoads", "setValue:ep.token", "token forHTTPHeaderField"]:
            self.assertNotIn(forbidden, bridge)
        self.assertNotIn("arbitrary", bridge.lower())
        self.assertLessEqual(bridge.count("dataTaskWithRequest"), 1, "single send helper")
        self.assertIn("maxBytes", bridge)

    def test_tofu_first_contact_confirmation_and_reset(self):
        vc = read_source("OPDUpdateViewController.m")
        fetch = method_body(vc, "- (void)fetchVerifiedEnvelopeForEndpoint:", "- (void)fetchSessionForEndpoint:")
        verify_pos = fetch.index("OPDParseAndVerifyFeedEnvelope(data, &parseError)")
        pin_lookup_pos = fetch.index("[self.pinStore pinStateForOrigin:endpoint.origin rawKey:&pinnedKey]")
        self.assertLess(verify_pos, pin_lookup_pos, "verify feed before TOFU pin lookup")
        self.assertIn("OPDConstantTimeEqualData(pinnedKey, envelope.rawPublicKey)", fetch)
        self.assertIn("桥接公钥已变化", fetch)
        self.assertIn("请点按“重置配对”", fetch)
        prompt_pos = fetch.index("[self presentFingerprintPromptForEnvelope:envelope endpoint:endpoint completion:")
        pin_pos = fetch.index("[self.pinStore pinRawKey:envelope.rawPublicKey forOrigin:endpoint.origin]")
        self.assertLess(prompt_pos, pin_pos, "only pin after explicit user confirmation")
        self.assertIn("if (!trusted)", fetch)
        self.assertIn("OPDUserCancelledFingerprintError()", fetch)
        self.assertIn("OPDPinStateCorrupt", fetch)
        prompt = method_body(vc, "- (void)presentFingerprintPromptForEnvelope:", "#pragma mark - Actions")
        for needle in ["首次连接：核对桥接指纹", "请与 Mac 终端打印的指纹逐位核对", "信任并固定", "取消",
                       "envelope.fingerprint", "endpoint.origin", "固定后若公钥变化，本 App 将拒绝连接"]:
            with self.subTest(needle=needle):
                self.assertIn(needle, prompt)
        reset = method_body(vc, "- (void)performResetPairing {", "- (NSString *)manifestSummaryText {")
        self.assertIn("[self.pinStore removeAllPins];", reset)
        self.assertIn("self.envelope = nil;", reset)
        self.assertIn("已重置配对", reset)
        self.assertIn("- (void)onResetPairingTapped", vc)
        self.assertIn('@"重置"', vc)
        pins = read_source("OPDPinStore.m")
        self.assertIn("OPDPinStoreDefaultsKey", pins)
        self.assertIn("OPDIsValidRawP256PublicKey(raw)", pins)
        self.assertIn("OPDPinStateCorrupt", pins)
        self.assertIn("normalizedOrigin", pins)
        self.assertNotIn("token", pins.lower())

    def test_ui_copy_responsive_layout_and_accessibility(self):
        vc = read_source("OPDUpdateViewController.m")
        components = read_source("OPDUIComponents.m")
        combined = vc + "\n" + components
        for identifier in A11Y_IDS:
            with self.subTest(accessibility_identifier=identifier):
                self.assertIn(f'@"{identifier}"', combined)
        self.assertIn('self.urlField.accessibilityIdentifier = @"opd.bridge.urlField";', vc)
        self.assertIn('self.pasteButton.accessibilityIdentifier = @"opd.bridge.pasteButton";', vc)
        self.assertIn('self.saveCheckButton.accessibilityIdentifier = @"opd.bridge.saveCheckButton";', vc)
        self.assertIn('self.resetPairingButton.accessibilityIdentifier = @"opd.bridge.resetPairingButton";', vc)
        self.assertIn('self.primaryButton.accessibilityIdentifier = @"opd.action.primaryButton";', vc)
        for needle in [
            "UIPasteboard.generalPasteboard.string",
            "一键拉取并更新",
            "演练：模拟拉取",
            "重试重启到 ColorOS",
            "确认更新 NEXT 槽？",
            "备份 p17",
            "Stable 槽不会被改动",
            "USB-C 连接",
            "长按 音量上+电源",
            "不会写盘、不会重启",
            "签名已验证 · 已固定公钥指纹",
            "查看更新包清单",
            "冷读校验",
            "p17 新哈希",
            "备份哈希",
            "完成时间",
            "NEXT 已写入并通过回读校验",
            "本 App 不写任何系统分区",
            "只调用 opd-debugd 本地接口 /v1/hwinfo 与 /v1/power",
            "更新包留在 Mac，不通过局域网传输",
            "请确认 Mac bridge 正在运行、iPad 与 Mac 在同一网络、URL 尾缀为 /feed.json，且系统已允许“本地网络”访问。",
            "首次连接请与 Mac 终端逐位核对指纹",
        ]:
            with self.subTest(needle=needle):
                self.assertIn(needle, combined)
        # 4-step progress copy.
        for step_title in ["确认更新", "重启到 ColorOS", "Mac 写 NEXT / 回读", "手动回到 iPadOS NEXT"]:
            self.assertIn(step_title, combined)
        # Responsive: 3 columns at >=1000pt (landscape 1260x840), single column otherwise (portrait 840x1260).
        self.assertIn("self.view.bounds.size.width >= 1000.0", vc)
        self.assertIn("columns.axis = UILayoutConstraintAxisHorizontal;", vc)
        self.assertIn("columns.distribution = UIStackViewDistributionFillEqually;", vc)
        self.assertIn("UIStackView *col1 = OPDMakeVerticalStack(@[self.bridgeCard, self.hardwareCard], 16.0);", vc)
        self.assertIn("UIStackView *col2 = OPDMakeVerticalStack(@[self.updateCard], 16.0);", vc)
        self.assertIn("UIStackView *col3 = OPDMakeVerticalStack(@[self.actionCard], 16.0);", vc)
        self.assertIn("for (UIView *card in @[self.hardwareCard, self.bridgeCard, self.updateCard, self.actionCard])", vc)
        self.assertIn("viewDidLayoutSubviews", vc)
        self.assertIn("self.scrollView.alwaysBounceVertical = YES;", vc)
        self.assertIn("constraintLessThanOrEqualToConstant:1240.0", vc)
        self.assertIn("self.scrollView.keyboardDismissMode = UIScrollViewKeyboardDismissModeOnDrag;", vc)
        self.assertIn("inputAccessoryView", vc)
        self.assertIn("self.refreshControl", vc)
        # Dry-run badge and disabled/explanation states.
        self.assertIn("dryRunBadge.hidden = !(hasEnvelope && self.envelope.payload.dryRun);", vc)
        self.assertIn("本机 opd-debugd 电源接口不可用，无法重启到 ColorOS，已禁用更新", vc)
        self.assertIn("NEXT 已写入并通过 %ld/6 冷读校验", vc)
        self.assertIn("演练完成：Mac 已记录请求，未写盘、未重启。", vc)
        self.assertIn("状态刷新失败，正在重试", vc)
        self.assertIn("2.0", vc)

    def test_no_system_writes_or_direct_debugd_calls_in_ui(self):
        vc = read_source("OPDUpdateViewController.m")
        for forbidden in ["NSFileManager", "writeToFile", "NSLog", "openURL", "NSTask", "posix_spawn",
                          "system(", "popen", "ioctl", "sysctlbyname(", "sysctl(", "reboot(", "mount(", "dlopen",
                          "UIApplicationDidBecomeActiveNotification", "URLWithString", "NSURLComponents",
                          "dataTaskWithRequest", "NSURLSession"]:
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, vc)
        # UI only talks to debugd through the guarded client methods (the loopback address and
        # /v1/hwinfo, /v1/power appear in VC only as user-facing diagnostic/footer strings).
        self.assertEqual(vc.count("fetchHwInfoWithCompletion"), 1)
        self.assertEqual(vc.count("powerAndroidWithCompletion"), 1)
        # Bridge access only through OPDBridgeClient methods.
        self.assertIn("fetchFeedForEndpoint", vc)
        self.assertIn("fetchStatusForEndpoint", vc)
        self.assertIn("postAckForEndpoint", vc)
        self.assertNotIn("NSURLSession", vc)
        self.assertNotIn("dataTaskWithRequest", vc)
        self.assertNotIn("fetchFeedForEndpoint:endpoint", vc.lower())
        # No logging in any shipped source (tokens appear in the feed URL).
        for name in SHIPPED_SOURCES:
            self.assertNotIn("NSLog", read_source(name), name)

    def test_no_secret_or_host_test_material_in_shipped_sources(self):
        combined = "\n".join(read_source(name) for name in SHIPPED_SOURCES + HEADER_SOURCES)
        for forbidden in ["-----BEGIN", "ecdsa-p256.pem", "X-OPD-Token", "debugd_token", "bridge/token",
                          "HostSelfTest.m", "opd_bridge.py; ", "SecKeyCreateRandomKey", "SecItemCopyMatching"]:
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, combined)
        self.assertNotIn("X-OPD-Token", combined)
        self.assertNotRegex(combined, r"/u/[A-Za-z0-9_-]{16,}")
        # URL query token is never logged or passed in headers; only endpoint URLs carry it.
        # Host-only harness exists and exercises raw-65-byte keys + openssl + tamper + policy.
        harness = read_source("HostSelfTest.m")
        for needle in [
            "openssl",
            "SecKeyCreateWithData accepts raw 65-byte X9.63 public key",
            "Security.framework verifies openssl DER ECDSA P-256 SHA-256 signature over message",
            "tampered payload rejected for valid signature",
            "tampered signature rejected for valid payload",
            "64-byte raw key (no 0x04 prefix) rejected by SecKey path",
            "SPKI DER (91 bytes) rejected: app requires raw 65-byte key",
            "power gate ALLOWS only 200 + ok + accepted + reboot + dry_run=false + matching feed_id + non-dry feed",
            "power gate blocks dry-run feed session even if ack claims reboot",
            "signed feed wrapper parses and verifies",
            "TOFU: reset pairing clears all pins",
            "ALL PASS",
        ]:
            with self.subTest(needle=needle):
                self.assertIn(needle, harness)
        driver = read_source("run_crypto_selftest.py")
        self.assertIn("HostSelfTest.m", driver)
        self.assertIn('"-framework", "Security"', driver)
        self.assertNotIn("OPDUpdateViewController.m", driver)
        self.assertIn("SHARED_SOURCES", driver)
        self.assertIn("OPDUpdate host self-test: ALL PASS", driver)

    @unittest.skipUnless(sys.platform == "darwin", "host crypto harness requires macOS (Foundation/Security); skipped on Linux CI")
    def test_crypto_harness_with_openssl(self):
        if not shutil.which("openssl"):
            self.skipTest("openssl CLI not available; host crypto harness skipped")
        if not (shutil.which("xcrun") or shutil.which("clang")):
            self.skipTest("clang/xcrun not available; host crypto harness skipped")
        proc = subprocess.run(
            [sys.executable, "-B", str(APP_DIR / "run_crypto_selftest.py")],
            text=True, capture_output=True, timeout=240, check=False,
        )
        output = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, msg=output)
        for needle in [
            "SecKeyCreateWithData accepts raw 65-byte X9.63 public key (no SPKI wrapper)",
            "Security.framework verifies openssl DER ECDSA P-256 SHA-256 signature over message",
            "tampered payload rejected for valid signature",
            "tampered signature rejected for valid payload",
            "tampered payload bytes with original signature rejected",
            "tampered signature bytes rejected",
            "power gate ALLOWS only",
            "power gate blocks dry-run feed session even if ack claims reboot",
            "TOFU: reset pairing clears all pins",
            "ALL PASS",
        ]:
            self.assertIn(needle, output)


# ---------------------------------------------------------------------------
# Built IPA artifact checks (skipped cleanly when dist IPA is absent)
# ---------------------------------------------------------------------------


class OPDUpdateIPATests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ipa = locate_ipa()
        if not cls.ipa.is_file():
            raise unittest.SkipTest(
                f"{cls.ipa} is not built; IPA artifact checks skipped (build with: python3 tools/ios/OPDUpdate/build_ipa.py)"
            )
        cls.ipa_bytes = cls.ipa.read_bytes()
        with zipfile.ZipFile(cls.ipa, "r") as zf:
            cls.infos = zf.infolist()
            cls.names = [info.filename for info in cls.infos]
            cls.file_contents = {info.filename: zf.read(info.filename)
                                 for info in cls.infos if not info.is_dir()}
        cls.app_prefix = EXPECTED_APP_PREFIX
        info_bytes = cls.file_contents.get(cls.app_prefix + "Info.plist", b"")
        try:
            cls.plist = plistlib.loads(info_bytes)
        except Exception:
            cls.plist = {}
        cls.executable = cls.file_contents.get(cls.app_prefix + EXPECTED_EXECUTABLE, b"")

    def require_macos_codesign(self):
        if sys.platform != "darwin" or not shutil.which("codesign"):
            self.skipTest(MACOS_ONLY_MESSAGE)

    def extract_app(self) -> tuple[tempfile.TemporaryDirectory, Path]:
        temp = tempfile.TemporaryDirectory(prefix="opdupdate-test-")
        self.addCleanup(temp.cleanup)
        with zipfile.ZipFile(self.ipa, "r") as zf:
            zf.extractall(temp.name)
        app = Path(temp.name) / "Payload" / f"{EXPECTED_EXECUTABLE}.app"
        exe = app / EXPECTED_EXECUTABLE
        if exe.is_file():
            exe.chmod(0o755)
        return temp, app

    def test_zip_layout_is_payload_only_and_bounded(self):
        self.assertGreater(len(self.ipa_bytes), 100_000)
        self.assertLess(len(self.ipa_bytes), 2_000_000, "IPA must not embed update bundle bytes")
        self.assertEqual(len(self.names), len(set(self.names)), "duplicate zip entries")
        for info in self.infos:
            name = info.filename
            with self.subTest(entry=name):
                self.assertFalse(name.startswith("/"), "absolute zip path")
                self.assertNotIn("..", Path(name).parts, "zip traversal")
                self.assertTrue(name == "Payload/" or name.startswith(self.app_prefix), f"unexpected entry {name}")
                mode = (info.external_attr >> 16) & 0o170000
                self.assertNotEqual(mode, 0o120000, "symlink in IPA")
                self.assertNotIn("\\", name)
        required = {
            self.app_prefix + "Info.plist",
            self.app_prefix + EXPECTED_EXECUTABLE,
            self.app_prefix + "PkgInfo",
            self.app_prefix + "_CodeSignature/CodeResources",
            self.app_prefix + "AppIcon60x60@2x.png",
            self.app_prefix + "AppIcon60x60@3x.png",
            self.app_prefix + "AppIcon76x76@2x.png",
            self.app_prefix + "AppIcon83.5x83.5@2x.png",
            self.app_prefix + "AppIcon1024x1024.png",
        }
        self.assertTrue(required.issubset(set(self.names)), f"missing: {sorted(required - set(self.names))}")
        allowed_files = {
            "Info.plist", EXPECTED_EXECUTABLE, "PkgInfo", "_CodeSignature/CodeResources",
            *[name for name, _px in load_build_module().ICON_FILES],
        }
        actual_files = {name[len(self.app_prefix):] for name in self.names
                        if name.startswith(self.app_prefix) and not name.endswith("/")}
        self.assertEqual(actual_files, allowed_files)
        allowed_dirs = {"Payload/", self.app_prefix, self.app_prefix + "_CodeSignature/"}
        actual_dirs = {name for name in self.names if name.endswith("/")}
        self.assertTrue(actual_dirs.issubset(allowed_dirs), f"unexpected dirs: {actual_dirs - allowed_dirs}")
        total_uncompressed = sum(info.file_size for info in self.infos)
        self.assertLess(total_uncompressed, 4_000_000, "uncompressed app should stay small (no bundle/ADT)")
        exe_info = next(i for i in self.infos if i.filename == self.app_prefix + EXPECTED_EXECUTABLE)
        self.assertTrue(((exe_info.external_attr >> 16) & 0o111) != 0, "executable bit missing in zip entry")

    def test_no_update_bundle_private_keys_or_tokens_in_ipa(self):
        for name in self.names:
            lower = name.lower()
            with self.subTest(entry=name):
                self.assertNotIn("/u/", lower)
                for bad in ["kernel-next", "unixnu.toml", "sha256sums", ".adt", ".gpuaddon", ".trustcache",
                            ".vroot", "token", "ecdsa", "private", ".pem", ".key", "identity"]:
                    if bad == "kernel-next":
                        self.assertNotIn(bad, lower)
                    elif bad in {"token"}:
                        # No token file; Info.plist/binary stay token-free (checked below).
                        self.assertFalse(lower.endswith("/token") or lower.endswith(".token"), name)
                    else:
                        self.assertNotIn(bad, lower, f"{name} should not contain {bad}")
        self.assertNotIn(self.app_prefix + "unixnu.toml", self.names)
        self.assertNotIn(self.app_prefix + "SHA256SUMS.txt", self.names)

        all_bytes = self.ipa_bytes
        for pattern in FORBIDDEN_BINARY_PATTERNS:
            with self.subTest(pattern=pattern.decode("utf-8", "replace")):
                self.assertNotIn(pattern, all_bytes, f"forbidden bytes {pattern!r} found in IPA")
        # No embedded 32-char bridge token path (app only has format templates).
        self.assertIsNone(re.search(rb"/u/[A-Za-z0-9_-]{16,}", all_bytes), "bridge token embedded in IPA")
        self.assertNotIn(b"http://192.168.2.101:8787/u/", all_bytes)
        self.assertIsNone(re.search(rb"https?://192\.168\.\d+\.\d+:8787/u/[A-Za-z0-9_-]{8,}", all_bytes))

    def test_info_plist_matches_contract(self):
        plist = self.plist
        self.assertTrue(plist, "Info.plist missing or invalid")
        self.assertEqual(plist.get("CFBundleIdentifier"), EXPECTED_BUNDLE_ID)
        self.assertEqual(plist.get("CFBundleDisplayName"), EXPECTED_DISPLAY_NAME)
        self.assertEqual(plist.get("CFBundleExecutable"), EXPECTED_EXECUTABLE)
        self.assertEqual(plist.get("CFBundleName"), EXPECTED_EXECUTABLE)
        self.assertEqual(plist.get("CFBundleShortVersionString"), EXPECTED_VERSION)
        self.assertEqual(plist.get("CFBundleVersion"), EXPECTED_BUILD)
        self.assertEqual(plist.get("CFBundlePackageType"), "APPL")
        self.assertEqual(plist.get("MinimumOSVersion"), "17.0")
        self.assertEqual(plist.get("UIDeviceFamily"), [1, 2])
        self.assertIs(plist.get("LSRequiresIPhoneOS"), True)
        self.assertIn("UIDeviceFamily", plist)
        self.assertIn("UILaunchScreen", plist)
        self.assertEqual(self.file_contents.get(self.app_prefix + "PkgInfo"), b"APPL????")

        # Local networking ATS + usage description.
        description = plist.get("NSLocalNetworkUsageDescription", "")
        self.assertIsInstance(description, str)
        self.assertIn("本地网络", description)
        self.assertIn("opd_bridge.py", description)
        ats = plist.get("NSAppTransportSecurity", {})
        self.assertIs(ats.get("NSAllowsLocalNetworking"), True)
        self.assertIsNot(ats.get("NSAllowsArbitraryLoads"), True)
        self.assertIsNot(ats.get("NSAllowsArbitraryLoadsInWebContent"), True)

        # Scene lifecycle matches the shipped delegate class.
        scene = plist.get("UIApplicationSceneManifest", {})
        self.assertIs(scene.get("UIApplicationSupportsMultipleScenes"), False)
        config = scene["UISceneConfigurations"]["UIWindowSceneSessionRoleApplication"][0]
        self.assertEqual(config["UISceneDelegateClassName"], "OPDSceneDelegate")
        self.assertEqual(config["UISceneConfigurationName"], "Default Configuration")
        self.assertIn("OPDSceneDelegate", read_source("OPDAppDelegate.h"))

        # Portrait-friendly + landscape support on iPad (1260x840 logical landscape target).
        self.assertIn("UIInterfaceOrientationPortrait", plist.get("UISupportedInterfaceOrientations", []))
        ipad = plist.get("UISupportedInterfaceOrientations~ipad", [])
        for orientation in ["UIInterfaceOrientationPortrait", "UIInterfaceOrientationPortraitUpsideDown",
                             "UIInterfaceOrientationLandscapeLeft", "UIInterfaceOrientationLandscapeRight"]:
            self.assertIn(orientation, ipad)

        # Icon metadata references files that exist at @2x/@3x sizes.
        icons = plist.get("CFBundleIcons", {}).get("CFBundlePrimaryIcon", {}).get("CFBundleIconFiles", [])
        self.assertIn("AppIcon60x60", icons)
        self.assertIn("AppIcon76x76", icons)
        self.assertIn("AppIcon83.5x83.5", icons)
        for base in icons:
            candidates = [f"{base}@2x.png", f"{base}@3x.png", f"{base}.png"]
            self.assertTrue(any((self.app_prefix + c) in self.names for c in candidates),
                            f"no icon file for {base}")
        self.assertIn(self.app_prefix + "AppIcon1024x1024.png", self.names)

        # The builder's in-memory Info.plist matches the signed IPA payload.
        built = load_build_module().build_info_plist()
        self.assertEqual(plist, built)

    def test_icons_are_opaque_rgb_pngs_with_expected_dimensions(self):
        icon_names = [name for name in self.names if name.startswith(self.app_prefix + "AppIcon")]
        self.assertEqual({name[len(self.app_prefix):] for name in icon_names},
                         {name for name, _px in load_build_module().ICON_FILES})
        for name in icon_names:
            filename = name[len(self.app_prefix):]
            data = self.file_contents[name]
            with self.subTest(icon=filename):
                header = parse_png_header(data)
                expected = expected_icon_size(filename)
                self.assertEqual((header["width"], header["height"]), (expected, expected))
                self.assertEqual(header["bit_depth"], 8)
                self.assertEqual(header["color_type"], 2, "app icons must be opaque RGB")
                self.assertIn(b"IDAT", header["chunks"])

    def test_macho_is_arm64e_ios_executable(self):
        data = self.executable
        self.assertGreater(len(data), 100_000, "executable missing or too small")
        self.assertEqual(struct.unpack_from("<I", data, 0)[0], 0xFEEDFACF, "not a thin 64-bit Mach-O")
        macho = parse_macho(data)
        self.assertEqual(macho["cputype"], 0x0100000C, "CPU_TYPE_ARM64")
        self.assertEqual(macho["cpusubtype"] & 0x00FFFFFF, 2, "CPU_SUBTYPE_ARM64E")
        self.assertEqual(macho["filetype"], 2, "MH_EXECUTE")
        self.assertTrue(macho["flags"] & 0x200000, "MH_PIE flag missing")
        self.assertTrue(macho["has_code_signature"], "LC_CODE_SIGNATURE missing")
        self.assertTrue(macho["has_main"], "LC_MAIN missing")
        self.assertFalse(macho["has_encryption_info"])
        self.assertEqual(len(macho["build_versions"]), 1)
        build_version = macho["build_versions"][0]
        self.assertEqual(build_version["platform"], 2, "LC_BUILD_VERSION platform must be iOS")
        self.assertGreaterEqual(build_version["minos"], (17, 0, 0), "Mach-O minos below iOS 17")
        self.assertEqual(build_version["minos"], (27, 0, 0), "target arm64e-apple-ios27.0")

        # System-framework-only linkage: no private frameworks, no embedded dylibs.
        allowed_prefixes = ("/System/Library/Frameworks/", "/usr/lib/")
        for dylib in macho["dylibs"]:
            self.assertTrue(dylib.startswith(allowed_prefixes), f"unexpected dylib {dylib}")
        expected = {
            "/System/Library/Frameworks/UIKit.framework/UIKit",
            "/System/Library/Frameworks/Foundation.framework/Foundation",
            "/System/Library/Frameworks/Security.framework/Security",
        }
        self.assertTrue(expected.issubset(set(macho["dylibs"])), f"missing frameworks: {expected - set(macho['dylibs'])}")
        self.assertFalse(any("Private" in d or "MobileCoreServices" in d for d in macho["dylibs"]))

        # Security.framework ECDSA primitives are linked; no private-key generation APIs.
        for symbol in [b"_SecKeyVerifySignature", b"_SecKeyCreateWithData",
                       b"_kSecKeyAlgorithmECDSASignatureMessageX962SHA256"]:
            self.assertIn(symbol, data.split(b"\x00") and data, f"missing symbol {symbol!r}")
        self.assertNotIn(b"_SecKeyCreateRandomKey", data)
        self.assertNotIn(b"_SecItemCopyMatching", data)

        # Only safe debugd routes are present in the shipped binary.
        routes = set(re.findall(rb"/v1/[a-z0-9-]+", data))
        self.assertEqual(routes, {b"/v1/hwinfo", b"/v1/power"})
        self.assertIn(b"X-OPD-Client", data)
        self.assertIn(b"X-OPD-Confirm", data)
        self.assertNotIn(b"X-OPD-Token", data)
        self.assertNotIn(b"HostSelfTest", self.ipa_bytes)
        self.assertNotIn(b"openssl", data)
        self.assertNotIn(b"devicectl", data)

    def test_ipa_contains_no_readable_secrets_or_host_paths(self):
        secrets = [b"-----BEGIN", b"X-OPD-Token", b"ecdsa-p256.pem", b"HostSelfTest"]
        for name, content in self.file_contents.items():
            for secret in secrets:
                with self.subTest(entry=name, secret=secret.decode("utf-8", "replace")):
                    self.assertNotIn(secret, content)
        # No host-specific usernames/paths embedded.
        for path_fragment in [b"/Users/", b"jeremy-ms", b"opd2515-recovery", b"/tmp/opdupdate"]:
            with self.subTest(path=path_fragment.decode("utf-8", "replace")):
                self.assertNotIn(path_fragment, self.ipa_bytes)

    # --- macOS-only codesign checks (skipped cleanly on Linux) ---

    def test_codesign_strict_deep_verify_succeeds(self):
        self.require_macos_codesign()
        _temp, app = self.extract_app()
        proc = subprocess.run(
            ["codesign", "--verify", "--strict", "--deep", "--verbose=4", str(app)],
            text=True, capture_output=True, check=False,
        )
        output = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, msg=output)
        self.assertIn("valid on disk", output)
        self.assertIn("satisfies its Designated Requirement", output)

    def test_codesign_pagesize_4096_sha256_adhoc_and_arm64e(self):
        self.require_macos_codesign()
        _temp, app = self.extract_app()
        proc = subprocess.run(["codesign", "--display", "--verbose=4", str(app)], text=True, capture_output=True, check=False)
        output = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, msg=output)
        fields = {}
        for line in output.splitlines():
            if "=" in line:
                key, value = line.split("=", 1)
                fields.setdefault(key.strip(), value.strip())
        self.assertEqual(fields.get("Identifier"), EXPECTED_BUNDLE_ID)
        self.assertEqual(fields.get("Format"), "app bundle with Mach-O thin (arm64e)")
        self.assertEqual(fields.get("Page size"), "4096", "ad-hoc signature must use 4 KiB pages")
        self.assertTrue(fields.get("Hash type", "").startswith("sha256"), fields.get("Hash type"))
        self.assertEqual(fields.get("Signature"), "adhoc")
        self.assertEqual(fields.get("TeamIdentifier"), "not set")
        self.assertRegex(fields.get("CDHash", ""), r"^[0-9a-f]{40}$")
        self.assertGreater(int(fields.get("Sealed Resources version", "0").split()[0]), 0) if fields.get("Sealed Resources version") else None

    def test_codesign_entitlements_match_appsyncprobe(self):
        self.require_macos_codesign()
        _temp, app = self.extract_app()
        proc = subprocess.run(
            ["codesign", "--display", "--entitlements", "-", "--xml", str(app)],
            text=True, capture_output=True, check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stdout + proc.stderr)
        xml = proc.stdout
        start = xml.find("<?xml")
        self.assertGreaterEqual(start, 0, msg="no XML entitlements in codesign output")
        entitlements = plistlib.loads(xml[start:].encode("utf-8"))
        self.assertEqual(entitlements, EXPECTED_ENTITLEMENTS)
        self.assertEqual(entitlements["application-identifier"], "ORGUNIXNU.org.unixnu.opdupdate")
        self.assertEqual(entitlements["com.apple.developer.team-identifier"], "ORGUNIXNU")
        self.assertIs(entitlements["get-task-allow"], True)
        self.assertEqual(set(entitlements), {"application-identifier", "com.apple.developer.team-identifier", "get-task-allow"})

    def test_codesign_cdhash_consistent_between_extraction_and_zip(self):
        self.require_macos_codesign()
        _temp, app = self.extract_app()
        exe = app / EXPECTED_EXECUTABLE
        results = {}
        for target in (app, exe):
            proc = subprocess.run(["codesign", "--display", "--verbose=4", str(target)], text=True, capture_output=True, check=False)
            output = proc.stdout + proc.stderr
            self.assertEqual(proc.returncode, 0, msg=output)
            cdhash = None
            for line in output.splitlines():
                if line.startswith("CDHash="):
                    cdhash = line.split("=", 1)[1].strip()
            self.assertIsNotNone(cdhash)
            results[str(target)] = cdhash
        self.assertEqual(len(set(results.values())), 1, f"CDHash mismatch: {results}")


if __name__ == "__main__":
    unittest.main()
