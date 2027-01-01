# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""Offline tests for the OPD2515 one-click install skill engine."""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import importlib.util
import json
import os
import plistlib
import runpy
import struct
import zlib
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills" / "opd2515-ipados27-install" / "scripts" / "opd2515_oneclick_install.py"


def load_module():
    spec = importlib.util.spec_from_file_location("opd2515_oneclick_install_t", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


m = load_module()


BASE_BOARD = '''schema_version = 2
os_profile = "ipados-27.0.1-24A446"

[components]
include = [
  "ArmCpu",
  "DarwinBoot",
]

[os_overrides."ipados-27.0.1-24A446".components]
include = [
  "ArmCpu",
  "DarwinBoot",
]

[os_overrides."ipados-27.0.1-24A446".payload.runtime]
enabled = false
data_gib = 128

[os_overrides."ipados-27.0.1-24A446".payload]
text_fixups = [
  "dyld_shared_cache_arm64e.01,4063b54,88101037,1f2003d5",
  "dyld_shared_cache_arm64e.15,6682040,003c4039,20008052",
  "WeChat,16484000,cc2300d18c1140d1fe030daa8d0140f9,cc2300d18c0540d1fe030daa8d0140f9",
  "WeChat,16484010,ebff9f926b3140918c010b8a,8c7fff101f2003d51f2003d5",
]

[os_overrides."ipados-27.0.1-24A446".payload.adt]
foo = 1
'''

REFERENCE_TOML = '''version = 1

[boot]
timeout = 3
default = "ipados-next"

[ui]
scale = 4

[[entry]]
id = "ipados-stable"
title = "STABLE - iPadOS 27"
type = "xnu"
path = "Payloads/kernel-stable.macho"
initrd = "Payloads/scratch-data.img"
args = "cpus=8 smp=1 appsync=0 lite=1"

[[entry]]
id = "ipados-next"
title = "NEXT - iPadOS 27"
type = "xnu"
path = "Payloads/kernel-next.macho"
initrd = "Payloads/scratch-data.img"
args = "cpus=8 smp=1 appsync=1 lite=1"

[[entry]]
id = "reset"
title = "Restart to Android"
type = "action"
action = "reset"
'''


motion = runpy.run_path(str(ROOT / "tests/test_motion_adt.py"))


def synthetic_adt(rules=None, *, missing=False):
    default = [f"fixture,{x},aa,bb" for x in range(19)] + m.FULLSCREEN_RULES + m.WECHAT_RULES
    data = ("\0".join(default if rules is None else rules) + "\0").encode()
    return motion["tree"](children=[motion["ACCEL"]] if missing else [motion["ACCEL"], motion["GYRO"]],
                          others=[motion["node"](b"chosen", [(b"text-fixups", data)])])


def synthetic_runtime(optional=True):
    """Tiny non-executable layout fixture with one page and two resources."""
    driver = m.aweme_runtime
    info = plistlib.dumps({"CFBundleIdentifier": driver.IDENTIFIER,
                           "CFBundleExecutable": driver.PLUGIN,
                           "CFBundleShortVersionString": "0.1.6.3",
                           "MetalPluginClassName": "NMAdrenoMetalDevice"})
    resource = b"test resource"
    ident = driver.IDENTIFIER.encode() + b"\0"
    hashes = 40 + len(ident) + 3 * 32
    total = 20 + hashes + 32
    page = struct.pack("<12I", 0xfeedfacf, 0x100000c, 2, 8, 1, 16, 0, 0, 0x1d, 16, 48, total)
    directory = struct.pack(">9I4B", 0xfade0c02, total - 20, 0, 0, hashes, 40, 3, 1, 48, 32, 2, 0, 12)
    directory += ident + hashlib.sha256(resource).digest() + bytes(32)
    directory += hashlib.sha256(info).digest() + hashlib.sha256(page).digest()
    image = page + struct.pack(">5I", 0xfade0cc0, total, 1, 0, 20) + directory
    digest = hashlib.sha256(directory).digest()[:20]
    entries = [(name, 0o644, b"x") for name in sorted(driver.REQUIRED_BASE)]
    entries.extend((f"fixture/{i}", 0o644, b"x") for i in range(96 - len(entries)))
    if optional:
        entries.extend((name, 0o755, b"x") for name in ("sbin/opd-debugd", "sbin/opd-debug-exec"))
    entries.extend((driver.PREFIX + key, mode, value) for (key, mode), value in
                   zip(driver.MODES.items(), (image, info, resource)))
    blob = b""
    for name, mode, data in entries:
        key, packed = name.encode() + b"\0", zlib.compress(data)
        blob += struct.pack("<IIQQ", len(key), mode, len(data), len(packed))
        blob += key + bytes(-len(key) % 8) + packed + bytes(-len(packed) % 8)
    addon = struct.pack("<8sIIQ", b"NGPUADD2", len(entries), 0, 24 + len(blob)) + blob
    trust = struct.pack("<III", 2, 12, 36) + bytes(24 + 20) + struct.pack("<I", 1) + digest + bytes((2, 0, 0, 0))
    return addon, trust


class FullscreenTests(unittest.TestCase):
    def test_wrong_rule_count_order_overlaps_and_malformed_property(self):
        blob = synthetic_adt()
        rules = m.adt_rules(blob)
        self.assertEqual(len(rules), 23)
        self.assertEqual(rules[-4:], m.FULLSCREEN_RULES + m.WECHAT_RULES)
        for invalid in [blob[:-1], blob + blob, synthetic_adt(missing=True), synthetic_adt(rules[:19] + rules[-2:]),
                        synthetic_adt(rules[:19] + rules[-2:] + rules[19:21]),
                        synthetic_adt([rules[-1]] + rules[1:])]:
            with self.assertRaises(m.SafetyError):
                m.adt_rules(invalid)

    def test_exact_menu_variants(self):
        source = (ROOT / "reference/unixnu.toml").read_bytes()
        for variant in ("single", "dual"):
            expected = (ROOT / f"reference/next-{variant}.toml").read_bytes()
            self.assertEqual(m.next_menu(source, variant), expected)
            self.assertEqual(expected.count(b'title = "iPad OS - v0.1.6.3"'), 1)
            self.assertEqual(expected.count(m.menu.AWEME_FLAGS.encode()), 1)
            self.assertEqual(b'ipados-stable' in expected, variant == "dual")
            with self.assertRaises(m.SafetyError):
                m.next_menu(source + b"extra", variant)

    def test_same_version_old_revision_cannot_skip_upgrade(self):
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "state.json").write_text(json.dumps({"release_version": m.SKILL_VERSION, "installer_revision": "r2"}))
            with self.assertRaises(m.UsageError):
                m.Context(argparse.Namespace(work=td, state_dir=td))

    def test_old_build_state_requires_separate_workspace(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "state.json").write_text(json.dumps({"release_version": "0.1.6"}))
            with self.assertRaises(m.UsageError):
                m.Context(argparse.Namespace(work=td, state_dir=td))


class AwemeTests(unittest.TestCase):
    def test_metadata_and_overrides(self):
        meta = json.loads((SCRIPT.parents[1] / "release.json").read_text())
        m.check_release_metadata(meta)
        standalone = dict(meta, bundled=False, tarball_sha256="f" * 64, tarball_bytes=2048)
        m.check_release_metadata(standalone)
        for key, wrong in (("version", "0.1.6.2"), ("installer_revision", "r1"),
                           ("installer_revision", "r2"), ("license", "BSD-2-Clause-Patent"),
                           ("menu_title", "old"), ("tarball_url", "https://example.org/archive"),
                           ("tarball_name", "old.tar.gz"), ("release_tarball_asset", "other.tar.gz"),
                           ("motion_nodes", ["accel"]), ("aweme_args", []),
                           ("tarball_sha256", ""), ("tarball_bytes", 0)):
            with self.subTest(key=key), self.assertRaises(m.SafetyError):
                m.check_release_metadata({**standalone, key: wrong})
        with mock.patch.dict(os.environ, A829_REPO="a", MESA_REPO="m", AWEME_BUNDLE="b"):
            args = m.build_parser().parse_args([])
            self.assertEqual((args.a829_repo, args.mesa_repo, args.aweme_bundle), ("a", "m", "b"))
            self.assertTrue(args.work.endswith("work-r3") and args.state_dir.endswith("oneclick-r3"))
            override = m.build_parser().parse_args(["--a829-repo", "x", "--mesa-repo", "y", "--aweme-bundle", "z"])
            self.assertEqual((override.a829_repo, override.mesa_repo, override.aweme_bundle), ("x", "y", "z"))

    def test_wrong_source_license_stops_before_verifier(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            skill = root / "skills" / m.SKILL_NAME
            skill.mkdir(parents=True)
            (skill / "release.json").write_bytes((SCRIPT.parents[1] / "release.json").read_bytes())
            (root / "tools").mkdir()
            (root / "tools/verify_release.py").touch()
            ctx = mock.Mock()
            for license_id in (None, "BSD-2-Clause-Patent"):
                manifest = dict(version=m.SKILL_VERSION, tag=m.RELEASE_TAG,
                                installer_revision=m.INSTALLER_REVISION, license=license_id)
                (root / "manifest.json").write_text(json.dumps(manifest))
                with self.assertRaisesRegex(m.SafetyError, "许可标识"):
                    m.Context._verify_release_dir(ctx, root)
            ctx.run_text.assert_not_called()

    def test_pinned_sources_and_no_fallback(self):
        rt = m.aweme_runtime
        with tempfile.TemporaryDirectory() as td:
            ctx = mock.Mock(state_dir=Path(td))
            miss = (1, "", "")
            hit = (0, rt.A829[1], "")
            ctx.run_text.side_effect = [(0, "", ""), miss, (0, "", ""), hit]
            repo = rt._repository(ctx, "a829", None, rt.A829, {})
            self.assertEqual(repo, Path(td) / "sources/a829")
            self.assertEqual(ctx.run_text.call_args_list[2].args[1][-5:],
                             ["fetch", "--no-tags", "--depth=1", *rt.A829])
            ctx.run_text.reset_mock()
            ctx.run_text.side_effect = [miss]
            with self.assertRaisesRegex(ValueError, "--mesa-repo"):
                rt._repository(ctx, "mesa", td, rt.MESA, {})
            self.assertEqual(ctx.run_text.call_count, 1)
            ctx.run_text.side_effect = [(0, "", ""), miss, (0, "", ""), (0, "wrong", "")]
            with self.assertRaisesRegex(ValueError, "--mesa-repo"):
                rt._repository(ctx, "mesa", None, rt.MESA, {})

    def test_use_local_driver_without_fetch_and_abort_on_build_error(self):
        rt = m.aweme_runtime
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ctx = mock.Mock(state_dir=root, release_dir=root, work=root)
            ctx.args.aweme_bundle = str(root / "NMAdrenoMetal.bundle")
            with mock.patch.object(rt, "assemble", return_value="ok") as merge:
                self.assertEqual(rt.prepare(ctx, root / "gpu", root / "trust"), "ok")
                ctx.run_text.assert_not_called()
                ctx.run_stream.assert_not_called()
                merge.assert_called_once()
                ctx.args.aweme_bundle = None
                ctx.build_env.return_value = {"PATH": "/usr/bin"}
                ctx.run_stream.return_value = (1, "failure")
                with mock.patch.object(rt, "_repository", return_value=root), self.assertRaisesRegex(ValueError, "A829"):
                    rt.prepare(ctx, root / "gpu", root / "trust")
                merge.assert_called_once()
                self.assertEqual(ctx.run_stream.call_args.args[1][1], str(root / "tools/nt04/driver/build.sh"))

    def test_runtime_inventory_cannot_be_replaced_by_same_count(self):
        for optional in (False, True):
            addon, trust = synthetic_runtime(optional=optional)
            for name in ([b"addons/NativeAdrenoMetal.publish", b"xpc/launchd.plist"] +
                         ([b"sbin/opd-debugd", b"sbin/opd-debug-exec"] if optional else [])):
                wrong = addon.replace(name + b"\0", b"X" + name[1:] + b"\0")
                self.assertNotEqual(wrong, addon)
                with self.assertRaisesRegex(ValueError, "base inventory"):
                    m.aweme_runtime.validate(wrong, trust)

    def test_driver_and_manifest_match(self):
        rt = m.aweme_runtime
        addon, trust = synthetic_runtime()
        self.assertEqual(rt.validate(addon, trust), trust[-24:-4].hex())
        self.assertEqual(rt.validate(*synthetic_runtime(optional=False)), trust[-24:-4].hex())
        wrong_name = addon.replace(b"NMAdrenoMetal.bundle", b"XXAdrenoMetal.bundle")
        for a, t in ((addon[:24], trust), (wrong_name, trust), (addon, trust[:-1]),
                     (addon, trust[:-24] + bytes(20) + trust[-4:]), (addon, b"")):
            with self.assertRaises(ValueError):
                rt.validate(a, t)
        for item in rt.MODES:
            files = rt._plugin(addon)
            files[item] += b" " if item != rt.PLUGIN else b""
            if item == rt.PLUGIN:
                files[item] = files[item][:24] + b"x" + files[item][25:]
            with self.assertRaises(ValueError):
                rt._driver_digest(files)

    def test_auth_failure_invalidates_old_package(self):
        with tempfile.TemporaryDirectory() as td:
            args = m.build_parser().parse_args(["auth", "--work", td, "--state-dir", td, "--force-auth"])
            ctx = m.Context(args)
            ctx.ensure_release = mock.Mock()
            ctx.run_json = mock.Mock(return_value=(0, {"ok": True}))
            ctx.mark_stage("auth")
            ctx.mark_stage("package")
            ctx.auth_runtime_dir.mkdir()
            for name in (m.aweme_runtime.ADDON, m.aweme_runtime.TRUST):
                (ctx.auth_runtime_dir / name).write_bytes(b"base")
            with mock.patch.object(m.aweme_runtime, "prepare", side_effect=ValueError("no driver")), \
                    self.assertRaises(m.BlockedError):
                m.stage_auth(ctx)
            self.assertFalse(ctx.stage_done("package"))
            self.assertFalse(ctx.stage_done("auth"))


class BoardConfigHelperTests(unittest.TestCase):
    def test_wechat_rules_in_ipados_payload(self):
        status = m.wechat_fixup_status(BASE_BOARD)
        self.assertTrue(status["ok"])
        self.assertEqual(status["entries"], 4)
        self.assertEqual(status["prefix_counts"], {
            m.WECHAT_RULES[0]: 1, m.WECHAT_RULES[1]: 1,
        })

    def test_wechat_rules_only_in_top_level_is_not_accepted(self):
        text = BASE_BOARD.replace(
            '  "WeChat,16484000,cc2300d18c1140d1fe030daa8d0140f9,cc2300d18c0540d1fe030daa8d0140f9",\n'
            '  "WeChat,16484010,ebff9f926b3140918c010b8a,8c7fff101f2003d51f2003d5",\n', ''
        )
        top = 'text_fixups = [\n' + ''.join(f'  "{r}",\n' for r in m.WECHAT_RULES) + ']\n'
        status = m.wechat_fixup_status(top + "\n" + text)
        self.assertFalse(status["ok"])
        self.assertEqual(status["entries"], 2)

    def test_duplicate_wechat_rule_is_not_accepted(self):
        text = BASE_BOARD.replace(
            '  "WeChat,16484010,ebff9f926b3140918c010b8a,8c7fff101f2003d51f2003d5",\n',
            '  "WeChat,16484010,ebff9f926b3140918c010b8a,8c7fff101f2003d51f2003d5",\n'
            '  "WeChat,16484010,ebff9f926b3140918c010b8a,8c7fff101f2003d51f2003d5",\n',
        )
        status = m.wechat_fixup_status(text)
        self.assertFalse(status["ok"])
        self.assertEqual(status["prefix_counts"][m.WECHAT_RULES[1]], 2)

    def test_runtime_toggle_round_trip(self):
        toggled, info = m.toggle_runtime_on(BASE_BOARD, 306)
        hdr = '[os_overrides."ipados-27.0.1-24A446".payload.runtime]'
        self.assertEqual(m.get_toml_section_key(toggled, hdr, "enabled"), "true")
        self.assertEqual(m.get_toml_section_key(toggled, hdr, "data_gib"), "306")
        override = toggled.split('[os_overrides."ipados-27.0.1-24A446".components]')[1].split(
            '[os_overrides."ipados-27.0.1-24A446".payload.runtime]')[0]
        self.assertIn('"AdrenoMetal"', override)
        restored = m.toggle_runtime_off(toggled, info)
        self.assertEqual(m.get_toml_section_key(restored, hdr, "enabled"), "false")
        self.assertEqual(restored.count('"AdrenoMetal"'), 0)
        self.assertEqual(restored.replace("data_gib = 306", "data_gib = 128"), BASE_BOARD)

    def test_single_line_array_add_remove(self):
        text = "[components]\ninclude = [\"ArmCpu\", \"DarwinBoot\"]\n"
        added = m.add_toml_section_array_value(text, "[components]", "include", "AdrenoMetal")
        self.assertIn('"AdrenoMetal"', added)
        removed = m.remove_toml_section_array_value(added, "[components]", "include", "AdrenoMetal")
        self.assertEqual(removed, text)

    def test_first_boot_toml_defaults(self):
        with_init = m.make_first_boot_toml(REFERENCE_TOML, add_init=True)
        # INIT is opt-in; the default must remain Stable so an unattended reboot
        # cannot run data-reset a second time.
        self.assertIn('default = "ipados-stable"', with_init)
        self.assertNotIn('default = "ipados-init"', with_init)
        self.assertNotIn('default = "ipados-next"', with_init)
        self.assertIn('id = "ipados-init"', with_init)
        self.assertIn("data-reset=1", with_init)
        self.assertIn("appsync=0", with_init)
        stable_only = m.make_first_boot_toml(REFERENCE_TOML, add_init=False)
        self.assertIn('default = "ipados-stable"', stable_only)
        self.assertNotIn('id = "ipados-init"', stable_only)
        # Reference parser / safety checks in upstream tools reject malformed toml.
        self.assertTrue(with_init.count("[[entry]]") == REFERENCE_TOML.count("[[entry]]") + 1)


class StorageAndSerialTests(unittest.TestCase):
    def test_data_gib_selection(self):
        self.assertEqual(m.pick_data_gib("512GB", 328 * m.GIB, True), 306)
        self.assertEqual(m.pick_data_gib("256GB", 150 * m.GIB, False), 128)
        self.assertEqual(m.pick_data_gib("256GB", 118 * m.GIB, False), 96)
        self.assertEqual(m.pick_data_gib("256GB", 86 * m.GIB, False), 64)
        self.assertEqual(m.pick_data_gib("256GB", 150 * m.GIB, False, 96), 96)

    def test_data_gib_headroom_refusal(self):
        with self.assertRaises(m.SafetyError):
            m.validate_data_gib(306, "512GB", 326 * m.GIB, True)
        with self.assertRaises(m.SafetyError):
            m.validate_data_gib(128, "256GB", 86 * m.GIB, False)
        m.validate_data_gib(128, "256GB", 150 * m.GIB, False)

    def test_parse_json_output(self):
        self.assertEqual(m.parse_json_output("noise\n{\"ok\": true, \"n\": 1}\n"), {"ok": True, "n": 1})
        self.assertEqual(m.parse_json_output("x\n[1, 2]\n"), [1, 2])
        with self.assertRaises(ValueError):
            m.parse_json_output("no json here")

    def test_serial_log_scan(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "boot.log"
            p.write_text(
                "[opd-id] build_id=a37fbc5a-wakeindex02\n"
                + "\n".join(m.SERIAL_WECHAT_APPLIED) + "\n"
                "[opd-index] scanned=40 matched=0 saved=0 failed=0 ignored=0 errno=0 roll=0\n",
                encoding="utf-8",
            )
            res = m.scan_serial_log(p, "a37fbc5a-wakeindex02")
            self.assertTrue(res["ok"], res)
            self.assertTrue(res["wechat_applied"])
            p.write_text(m.SERIAL_WECHAT_APPLIED[0] + "\n"
                         "[opd-index] skipped precheck\n", encoding="utf-8")
            res = m.scan_serial_log(p, None)
            self.assertFalse(res["ok"])
            self.assertTrue(any("skipped precheck" in e for e in res["errors"]))


class LocalVerificationTests(unittest.TestCase):
    def _make_ctx(self, root: Path, *, corrupt_adt: bool = False):
        work = root / "work"
        state = root / "state"
        work.mkdir()
        state.mkdir()
        artifacts = state / "artifacts"
        auth = state / "auth-runtime"
        esp = state / "esp-update"
        for d in (artifacts, auth, esp):
            d.mkdir(parents=True)
        kernel = artifacts / "kernel-next.macho"
        kernel.write_bytes(("noise " + " ".join(m.REQUIRED_KERNEL_MARKERS)).encode())
        adt = artifacts / "kernel-next.macho.adt"
        adt.write_bytes(synthetic_adt())
        if corrupt_adt:
            adt.write_text(m.WECHAT_RULES[0] + "\n", encoding="utf-8")
        vroot = artifacts / "kernel-next.macho.vroot"
        vroot.write_bytes(b"VROOT")
        for name in ("appsync-addon.bin", "appsync-owner-trust.bundle", "build_auth_runtime.json"):
            (auth / name).write_bytes(b"x")
        addon, trust = synthetic_runtime()
        files = {
            "kernel-next.macho": kernel.read_bytes(),
            "kernel-next.macho.adt": adt.read_bytes(),
            "kernel-next.macho.vroot": vroot.read_bytes(),
            "kernel-next.macho.gpuaddon": addon,
            "kernel-next.macho.trustcache": trust,
            "unixnu.toml": (ROOT / "reference/next-single.toml").read_bytes(),
        }
        sums = []
        for name, blob in files.items():
            (esp / name).write_bytes(blob)
            sums.append(f"{hashlib.sha256(blob).hexdigest()}  {name}")
        (esp / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n", encoding="utf-8")
        state_doc = {
            "schema": 1, "skill": m.SKILL_NAME, "skill_version": m.SKILL_VERSION, "installer_revision": m.INSTALLER_REVISION,
            "work": str(work), "state_dir": str(state), "stages": {
                "build": {
                    "status": "done",
                    "kernel_copy": str(kernel),
                    "kernel_sha256": hashlib.sha256(kernel.read_bytes()).hexdigest(),
                    "adt": str(adt),
                    "adt_sha256": hashlib.sha256(adt.read_bytes()).hexdigest(),
                    "vroot": str(vroot),
                    "vroot_sha256": hashlib.sha256(vroot.read_bytes()).hexdigest(),
                },
                "auth": {"status": "done", "addon_sha256": m.menu.sha(addon),
                         "trust_sha256": m.menu.sha(trust)},
                "patches": {"status": "done"},
                "package": {"status": "done"},
            },
        }
        (state / "state.json").write_text(json.dumps(state_doc), encoding="utf-8")
        args = argparse.Namespace(work=str(work), state_dir=str(state))
        return m.Context(args)

    def test_verify_artifacts_passes_and_detects_missing_rule(self):
        with tempfile.TemporaryDirectory() as td:
            ctx = self._make_ctx(Path(td))
            res = m.verify_artifacts(ctx)
            self.assertTrue(res["ok"], res)
            self.assertEqual(res["checks"]["wechat_rules_present"], m.WECHAT_RULES)

        with tempfile.TemporaryDirectory() as td:
            ctx = self._make_ctx(Path(td), corrupt_adt=True)
            res = m.verify_artifacts(ctx)
            self.assertFalse(res["ok"])
            self.assertTrue(any("WeChat" in e for e in res["errors"]))

    def test_stale_or_failed_stage_cannot_verify(self):
        with tempfile.TemporaryDirectory() as td:
            ctx = self._make_ctx(Path(td))
            for name in ("auth", "package"):
                for status in ("stale", "failed", "building"):
                    ctx.mark_stage(name, status=status)
                    self.assertFalse(m.verify_artifacts(ctx)["ok"])
                ctx.mark_stage(name)
            self.assertTrue(m.verify_artifacts(ctx)["ok"])

    def test_force_package_dry_run_failure_invalidates_prior_success(self):
        with tempfile.TemporaryDirectory() as td:
            ctx = self._make_ctx(Path(td))
            ctx.args.force_package = True
            ctx.args.serial = None
            ctx.state["release_dir"] = str(ROOT)
            for key, suffix in (("addon", ".gpuaddon"), ("trust", ".trustcache")):
                src = ctx.esp_update_dir / ("kernel-next.macho" + suffix)
                local = ctx.artifacts_dir / key
                local.write_bytes(src.read_bytes())
                ctx.stage("auth")[key] = str(local)
            ctx.run_json = mock.Mock(return_value=(1, {"ok": False}))
            with self.assertRaisesRegex(m.OpdError, "dry-run"):
                m.stage_package(ctx)
            self.assertEqual(ctx.stage("package")["status"], "failed")
            self.assertFalse(m.verify_artifacts(ctx)["ok"])
            ctx.args.force_package = False
            ctx.run_json.return_value = (0, {"ok": True})
            m.stage_package(ctx)
            self.assertTrue(m.verify_artifacts(ctx)["ok"])
            self.assertEqual(ctx.run_json.call_count, 2)

    def test_cached_auth_checks_strict_mode_and_bundle_content(self):
        with tempfile.TemporaryDirectory() as td:
            ctx = self._make_ctx(Path(td))
            ctx.args.force_auth = False
            ctx.args.strict_cdhashes = True
            ctx.mark_stage("auth", addon=str(ctx.esp_update_dir / "kernel-next.macho.gpuaddon"),
                           trust=str(ctx.esp_update_dir / "kernel-next.macho.trustcache"),
                           aweme_cdhash="checked", strict_cdhashes=False)
            with self.assertRaisesRegex(m.SafetyError, "strict-cdhashes"):
                m.stage_auth(ctx)
            self.assertFalse(m.verify_artifacts(ctx)["ok"])
            ctx.mark_stage("auth", strict_cdhashes=True)
            m.stage_auth(ctx)
            bundle = Path(td) / "NMAdrenoMetal.bundle"
            (bundle / "_CodeSignature").mkdir(parents=True)
            for name in m.aweme_runtime.MODES:
                (bundle / name).write_bytes(b"test")
            ctx.args.aweme_bundle = str(bundle)
            with self.assertRaisesRegex(m.SafetyError, "force-auth"):
                m.stage_auth(ctx)
            ctx.mark_stage("auth", aweme_input=m._aweme_input(ctx))
            m.stage_auth(ctx)
            (bundle / "NMAdrenoMetal").write_bytes(b"changed")
            with self.assertRaisesRegex(m.SafetyError, "force-auth"):
                m.stage_auth(ctx)

    def test_mark_stage_preserves_non_done_status(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            work = root / "work"
            state = root / "state"
            work.mkdir()
            args = argparse.Namespace(work=str(work), state_dir=str(state))
            ctx = m.Context(args)
            ctx.mark_stage("install", status="baseline_installed", slot="next")
            self.assertEqual(ctx.state["stages"]["install"]["status"], "baseline_installed")
            reloaded = m.Context(args)
            self.assertEqual(reloaded.state["stages"]["install"]["status"], "baseline_installed")
            reloaded.mark_stage("install", status="done")
            self.assertEqual(reloaded.state["stages"]["install"]["status"], "done")


FORCE_ESP_FILES = (
    "kernel-next.macho",
    "kernel-next.macho.adt",
    "kernel-next.macho.gpuaddon",
    "kernel-next.macho.trustcache",
    "kernel-next.macho.vroot",
    "unixnu.toml",
)


class ForceInstallTests(unittest.TestCase):
    """Offline tests for protocol section 8 (--force-install replay support).

    The device probe, release/copy helpers, upstream flasher scripts, p17
    backup and full readback are all mocked; no adb/device/network is used.
    """

    OLD_TIME = "2000-01-01T00:00:00+00:00"
    OLD_HASH = "a" * 64
    PKG_TIME = "2026-12-31T00:30:00+08:00"
    NEW_HASH = "e" * 64

    def _setup(
        self,
        *,
        flow: str = "upgrade",
        install_status: str | None = "done",
        install_mode: str = "next-upgrade",
        state_first_boot: bool = False,
        flag_first_boot: bool = False,
        confirm_write: bool = True,
        force_install: bool = True,
        mode: str = "next",
        install_time: str = OLD_TIME,
        p17_hash: str | None = OLD_HASH,
        preflight_ok: bool = True,
        local_dry_ok: bool = True,
        layout: str = "single",
    ):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        root = Path(td.name).resolve()
        work = root / "work"
        work.mkdir()
        state = root / "state"
        state.mkdir()
        esp = state / "esp-update"
        esp.mkdir()
        adt = synthetic_adt()
        (esp / "kernel-next.macho.adt").write_bytes(adt)
        (esp / "kernel-next.macho").write_bytes(b"fixture")
        (esp / "unixnu.toml").write_bytes((ROOT / "reference/next-single.toml").read_bytes())
        addon, trust = synthetic_runtime()
        (esp / "kernel-next.macho.gpuaddon").write_bytes(addon)
        (esp / "kernel-next.macho.trustcache").write_bytes(trust)
        (esp / "kernel-next.macho.vroot").write_bytes(b".vroot")
        (esp / "SHA256SUMS.txt").write_text("".join(
            f"{m.sha256_file(esp / k)}  {k}\n" for k in FORCE_ESP_FILES))
        stages = {
            "build": {"status": "done", "adt_sha256": hashlib.sha256(adt).hexdigest(),
                      "kernel_sha256": hashlib.sha256(b"fixture").hexdigest(),
                      "vroot_sha256": m.menu.sha(b".vroot")},
            "auth": {"status": "done", "addon_sha256": m.menu.sha(addon),
                     "trust_sha256": m.menu.sha(trust)},
            "package": {"status": "done", "completed_at": self.PKG_TIME, "esp_update": str(esp)},
        }
        if install_status is not None:
            install = {
                "status": install_status,
                "mode": install_mode,
                "completed_at": install_time,
                "backup": {"path": str(root / "backups" / "old.img"), "bytes": 512 * 1024 * 1024,
                           "sha256": "b" * 64},
                "report": {"slot": "next", "cold_verified_files": 6, "files": []},
            }
            if p17_hash is not None:
                install["p17_after_full_sha256"] = p17_hash
            stages["install"] = install
        doc = {
            "schema": 1,
            "skill": m.SKILL_NAME,
            "skill_version": m.SKILL_VERSION, "installer_revision": m.INSTALLER_REVISION,
            "release_version": m.SKILL_VERSION, "release_dir": str(ROOT),
            "work": str(work),
            "state_dir": str(state),
            "flow": flow,
            "first_boot_done": state_first_boot,
            "build_id": "a37fbc5a-wakeindex02",
            "stages": stages,
        }
        (state / "state.json").write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        argv = ["install", "--mode", mode, "--state-dir", str(state), "--work", str(work)]
        if confirm_write:
            argv.append("--confirm-write")
        if force_install:
            argv.append("--force-install")
        if flag_first_boot:
            argv.append("--first-boot-done")
        args = m.build_parser().parse_args(argv)
        ctx = m.Context(args)

        harness = {
            "ctx": ctx,
            "root": root,
            "work": work,
            "state": state,
            "json_calls": [],
            "probes": [],
            "backups": [],
            "readbacks": [],
            "dev": {
                "device_ok": True,
                "model": "OPD2515",
                "device": "OP6548L1",
                "flash_locked": "0",
                "verified_boot_state": "orange",
                "root": True,
                "p17_exists": True,
                "p16_ok": False,
                "battery_level": 88,
                "p17": {
                    "type_guid": "EBD0A0A2-B9E5-4433-87C0-68B6B72699C7",
                    "name": "unixnu_esp",
                    "size_bytes": m.P17_BYTES,
                },
            },
            "preflight_ok": preflight_ok,
            "local_dry_ok": local_dry_ok,
        }

        def fake_probe(required: bool = True):
            harness["probes"].append(required)
            dev = dict(harness["dev"])
            dev["device_ok"] = dev.get("model") == "OPD2515" and dev.get("device") == "OP6548L1"
            dev["bootloader_unlocked"] = (
                dev.get("flash_locked") == "0"
                and str(dev.get("verified_boot_state", "")).lower() == "orange"
            )
            return dev

        def fake_ensure_release():
            return root / "release"

        def fake_run_json(stage, cmd, cwd=None, env=None, timeout=None, allow_failure=False):
            cmd_s = [str(c) for c in cmd]
            joined = " ".join(cmd_s)
            harness["json_calls"].append(cmd_s)
            if "preflight_check.py" in joined:
                return 0, {"ok": harness["preflight_ok"]}
            if "atomic_upgrade_p17.py" in joined:
                if "--dry-run" in cmd_s:
                    return 0, {"ok": harness["local_dry_ok"], "slot": "next"}
                sent = Path(cmd_s[cmd_s.index("--upgrade-dir") + 1])
                hashes = {k: m.sha256_file(sent / k) for k in FORCE_ESP_FILES}
                harness["actual"] = hashes
                return 0, {
                    "ok": True, "slot": "next", "identity_check": {"untouched": True},
                    "files": {name: {"esp_rel": m.menu.DEST[name], "cold_sha256": h,
                                     "cold_verified": True} for name, h in hashes.items()},
                }
            raise AssertionError(f"unexpected upstream command in test: {joined}")

        backup = state / "fake-before.img"
        backup.write_bytes(b"before")
        digest = m.sha256_file(backup)

        def fake_backup(c):
            harness["backups"].append(c)
            return {"path": str(backup), "bytes": m.menu.SIZE, "sha256": digest}

        def fake_readback(c):
            harness["readbacks"].append(c)
            return {"path": str(state / "fake-after.img"), "bytes": m.menu.SIZE, "sha256": self.NEW_HASH}

        def fake_inspect(path):
            files = {name: "d" * 64 for name in (m.menu.SINGLE if layout == "single" else m.menu.DUAL)}
            if path == backup:
                return {"layout": layout, "stable_files": len(files)-11}, files
            after = m.menu.expected_files(files, harness["actual"])
            if harness.get("changed_efi"):
                after["EFI/BOOT/BOOTAA64.EFI"] = "c" * 64
            return {"layout": "single" if layout == "baseline" else layout,
                    "stable_files": len(files)-11, "title": m.menu.TITLE}, after

        ctx.probe_device = fake_probe
        ctx.ensure_release = fake_ensure_release
        ctx.run_json = fake_run_json
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(mock.patch.object(m.menu, "inspect", fake_inspect))
        stack.enter_context(mock.patch.object(m, "_device_digest", return_value=digest))
        stack.enter_context(mock.patch.object(m, "_backup_p17", fake_backup))
        stack.enter_context(mock.patch.object(m, "_full_p17_readback", fake_readback))
        return harness

    def _state(self, harness) -> dict:
        return json.loads((harness["state"] / "state.json").read_text(encoding="utf-8"))

    # -- CLI / default behaviour -------------------------------------------

    def test_install_cannot_silently_reuse_non_strict_auth(self):
        harness = self._setup(install_status=None)
        ctx = harness["ctx"]
        ctx.args.strict_cdhashes = True
        with self.assertRaisesRegex(m.SafetyError, "strict-cdhashes"):
            m.stage_install(ctx)
        self.assertEqual(harness["probes"], [])

    def test_rehashed_r1_addon_rejected_before_install(self):
        for first in (False, True):
            harness = self._setup(flow="first-time" if first else "upgrade",
                                  mode="first-time" if first else "next",
                                  install_status=None, confirm_write=False)
            ctx = harness["ctx"]
            if first:
                ctx.mark_stage("baseline")
            esp = ctx.esp_update_dir
            plugin = esp / "kernel-next.macho.gpuaddon"
            old = plugin.read_bytes()
            plugin.write_bytes(old[:8] + struct.pack("<I", 98) + old[12:])
            ctx.mark_stage("auth", addon_sha256=m.sha256_file(plugin))
            (esp / "SHA256SUMS.txt").write_text("".join(
                f"{m.sha256_file(esp / k)}  {k}\n" for k in FORCE_ESP_FILES))
            with self.assertRaisesRegex(m.SafetyError, "A829"):
                m.stage_install(ctx)
            self.assertEqual(harness["probes"], [])
            self.assertEqual(harness["backups"], [])

    def test_force_install_flag_parsed_and_default_false(self):
        parser = m.build_parser()
        self.assertFalse(parser.parse_args(["status"]).force_install)
        self.assertFalse(parser.parse_args(["install", "--mode", "next", "--confirm-write"]).force_install)
        parsed = parser.parse_args(["install", "--mode", "next", "--confirm-write", "--force-install"])
        self.assertTrue(parsed.force_install)
        self.assertEqual(parsed.mode, "next")
        self.assertTrue(parser.parse_args(["run", "--force-install"]).force_install)

    def test_default_skip_when_done_is_unchanged(self):
        harness = self._setup(force_install=False)
        self.assertEqual(m.stage_install(harness["ctx"]), m.EXIT_OK)
        self.assertEqual(harness["probes"], [])
        self.assertEqual(harness["json_calls"], [])
        self.assertEqual(harness["backups"], [])
        self.assertEqual(harness["readbacks"], [])
        st = self._state(harness)["stages"]["install"]
        self.assertEqual(st["completed_at"], self.OLD_TIME)
        self.assertEqual(st["p17_after_full_sha256"], self.OLD_HASH)
        # Direct install_next call also keeps the early skip.
        self.assertEqual(m.install_next(harness["ctx"]), m.EXIT_OK)
        self.assertEqual(harness["probes"], [])

    def test_default_skip_unchanged_for_first_time_done(self):
        harness = self._setup(flow="first-time", state_first_boot=True, force_install=False)
        self.assertEqual(m.stage_install(harness["ctx"]), m.EXIT_OK)
        self.assertEqual(harness["probes"], [])
        self.assertEqual(harness["json_calls"], [])
        st = self._state(harness)["stages"]["install"]
        self.assertEqual(st["completed_at"], self.OLD_TIME)
        self.assertEqual(st["p17_after_full_sha256"], self.OLD_HASH)

    def test_dual_uses_second_dry_run_and_preserves_package(self):
        h = self._setup(layout="dual")
        self.assertEqual(m.stage_install(h["ctx"]), m.EXIT_OK)
        self.assertEqual(h["actual"]["unixnu.toml"], m.menu.TEMPLATES["dual"])
        self.assertEqual(len([cmd for cmd in h["json_calls"] if "--dry-run" in cmd]), 2)
        self.assertEqual(m.sha256_file(h["ctx"].esp_update_dir / "unixnu.toml"), m.menu.TEMPLATES["single"])

    def test_first_boot_approval_is_required_for_baseline_menu(self):
        h = self._setup(layout="baseline")
        with self.assertRaises(m.SafetyError):
            m.stage_install(h["ctx"])
        self.assertNotIn("actual", h)
        self.assertEqual(m._target_layout({"layout": "baseline"}, True), "single")

    def test_cold_report_cannot_substitute_a_count_for_file_proofs(self):
        files = {name: {"cold_verified": True, "cold_sha256": "d" * 64, "esp_rel": dest}
                 for name, dest in m.menu.DEST.items()}
        report = {"slot": "next", "files": files, "identity_check": {"untouched": True}}
        expected = {name: "d" * 64 for name in files}
        m._validate_cold_report(report, expected)
        for change in ({"dry_run": True}, {"slot": "stable"}, {"rotate_to_next": True},
                       {"identity_check": {"untouched": False}}, {"files": {}, "cold_verified_files": 6}):
            with self.assertRaises(m.SafetyError):
                m._validate_cold_report({**report, **change}, expected)
        files["unixnu.toml"]["cold_sha256"] = "a" * 64
        with self.assertRaises(m.SafetyError):
            m._validate_cold_report(report, expected)

    def test_disk_change_after_backup_prevents_write(self):
        h = self._setup()
        with mock.patch.object(m, "_device_digest", return_value="0" * 64):
            with self.assertRaises(m.SafetyError):
                m.install_next(h["ctx"])
        self.assertNotIn("actual", h)

    def test_changed_other_file_rejects_readback(self):
        h = self._setup()
        h["changed_efi"] = True
        with self.assertRaises(m.SafetyError):
            m.stage_install(h["ctx"])
        self.assertEqual(self._state(h)["stages"]["install"]["p17_after_full_sha256"], self.OLD_HASH)

    def test_never_accept_missing_next_and_stable_substitution(self):
        h = self._setup()
        esp = h["ctx"].esp_update_dir
        (esp / "kernel-next.macho.vroot").rename(esp / "kernel-stable.macho.vroot")
        with self.assertRaises(m.SafetyError):
            m.stage_install(h["ctx"])
        self.assertEqual(h["backups"], [])

    # -- force-install replay ----------------------------------------------

    def test_force_install_replays_next_with_all_gates(self):
        harness = self._setup(force_install=True, confirm_write=True)
        ctx = harness["ctx"]
        self.assertEqual(m.stage_install(ctx), m.EXIT_OK)
        # Device probe + identity/BL/root gates were exercised.
        self.assertEqual(harness["probes"], [True])
        # Upstream preflight, local dry-run, then the real Next write.
        joined = [" ".join(c) for c in harness["json_calls"]]
        self.assertEqual(len(joined), 3, joined)
        self.assertIn("preflight_check.py", joined[0])
        self.assertIn("atomic_upgrade_p17.py", joined[1])
        self.assertIn("--dry-run", joined[1])
        self.assertIn("atomic_upgrade_p17.py", joined[2])
        self.assertNotIn("--dry-run", joined[2])
        for cmd in harness["json_calls"]:
            self.assertNotIn("stable", " ".join(cmd).lower())
            if "atomic_upgrade_p17.py" in " ".join(cmd):
                self.assertIn("--slot", cmd)
                self.assertEqual(cmd[cmd.index("--slot") + 1], "next")
        self.assertEqual(len(harness["backups"]), 1)
        self.assertEqual(harness["readbacks"], [ctx])
        doc = self._state(harness)
        install = doc["stages"]["install"]
        self.assertEqual(install["status"], "done")
        self.assertEqual(install["mode"], "next-upgrade")
        self.assertEqual(install["p17_after_full_sha256"], self.NEW_HASH)
        self.assertEqual(install["backup"]["sha256"], m.menu.sha(b"before"))
        self.assertEqual(install["report"]["slot"], "next")
        self.assertEqual(install["report"]["cold_verified_files"], 6)
        self.assertNotEqual(install["completed_at"], self.OLD_TIME)
        self.assertTrue(doc["first_boot_done"])
        self.assertEqual(doc["stages"]["package"]["status"], "done")
        # Without --force-install, the now-done install stage skips again.
        plain_args = m.build_parser().parse_args(
            ["install", "--mode", "next", "--state-dir", str(harness["state"]), "--work", str(harness["work"])]
        )
        plain_ctx = m.Context(plain_args)
        probes_before = len(harness["probes"])
        self.assertEqual(m.stage_install(plain_ctx), m.EXIT_OK)
        self.assertEqual(len(harness["probes"]), probes_before)

    def test_force_install_without_confirm_write_still_dry_run(self):
        harness = self._setup(force_install=True, confirm_write=False)
        self.assertEqual(m.install_next(harness["ctx"]), m.EXIT_OK)
        self.assertEqual(harness["probes"], [])
        self.assertEqual(harness["json_calls"], [])
        self.assertEqual(harness["backups"], [])
        self.assertEqual(harness["readbacks"], [])
        doc = self._state(harness)
        self.assertEqual(doc["stages"]["install"]["completed_at"], self.OLD_TIME)
        self.assertEqual(doc["stages"]["install"]["p17_after_full_sha256"], self.OLD_HASH)

    def test_force_install_still_requires_package_done(self):
        harness = self._setup(force_install=True)
        harness["ctx"].state["stages"]["package"]["status"] = "failed"
        with self.assertRaises(m.UsageError):
            m.install_next(harness["ctx"])
        self.assertEqual(harness["probes"], [])
        self.assertEqual(harness["json_calls"], [])
        self.assertEqual(harness["backups"], [])

    def test_force_install_still_enforces_device_gates(self):
        cases = [
            ("wrong-model", {"model": "OTHER", "device": "OTHER"}, m.SafetyError),
            ("wrong-device", {"model": "OPD2515", "device": "OTHER"}, m.SafetyError),
            ("bootloader-locked", {"flash_locked": "1"}, m.SafetyError),
            ("verified-boot-green", {"verified_boot_state": "green"}, m.SafetyError),
            ("no-root", {"root": False}, m.SafetyError),
            ("no-p17", {"p17_exists": False, "p17": None}, m.BlockedError),
        ]
        for name, changes, exc_type in cases:
            with self.subTest(name=name):
                harness = self._setup(force_install=True)
                harness["dev"].update(changes)
                with self.assertRaises(exc_type):
                    m.install_next(harness["ctx"])
                self.assertEqual(harness["json_calls"], [])
                self.assertEqual(harness["backups"], [])
                self.assertEqual(harness["readbacks"], [])

    def test_force_install_still_runs_preflight_and_local_dry_run(self):
        harness = self._setup(force_install=True, preflight_ok=False)
        with self.assertRaises(m.SafetyError):
            m.install_next(harness["ctx"])
        self.assertEqual(len(harness["json_calls"]), 1)
        self.assertEqual(harness["backups"], [])
        self.assertEqual(harness["readbacks"], [])

        harness = self._setup(force_install=True, local_dry_ok=False)
        with self.assertRaises(m.SafetyError):
            m.install_next(harness["ctx"])
        self.assertEqual(len(harness["json_calls"]), 2)
        self.assertEqual(harness["backups"], [])
        self.assertEqual(harness["readbacks"], [])

    # -- first-time gates ---------------------------------------------------

    def test_force_install_first_time_done_with_first_boot_allowed(self):
        harness = self._setup(
            flow="first-time", install_status="done", install_mode="next-upgrade",
            state_first_boot=True, force_install=True, mode="auto",
        )
        self.assertEqual(m.stage_install(harness["ctx"]), m.EXIT_OK)
        self.assertEqual(harness["probes"], [True])
        self.assertEqual(len(harness["backups"]), 1)
        doc = self._state(harness)
        self.assertEqual(doc["flow"], "first-time")
        self.assertTrue(doc["first_boot_done"])
        self.assertEqual(doc["stages"]["install"]["p17_after_full_sha256"], self.NEW_HASH)

        # --first-boot-done flag also satisfies the gate when state is stale.
        harness = self._setup(
            flow="first-time", install_status="done", install_mode="next-upgrade",
            state_first_boot=False, flag_first_boot=True, force_install=True, mode="next",
        )
        self.assertEqual(m.install_next(harness["ctx"]), m.EXIT_OK)
        doc = self._state(harness)
        self.assertTrue(doc["first_boot_done"])
        self.assertEqual(doc["stages"]["install"]["p17_after_full_sha256"], self.NEW_HASH)

    def test_force_install_first_time_done_without_first_boot_refused(self):
        harness = self._setup(
            flow="first-time", install_status="done", install_mode="next-upgrade",
            state_first_boot=False, force_install=True, mode="auto",
        )
        with self.assertRaises(m.BlockedError):
            m.stage_install(harness["ctx"])
        # Device identity/BL/root gates still run (read-only); no writes occur.
        self.assertEqual(harness["probes"], [True])
        self.assertEqual(harness["json_calls"], [])
        self.assertEqual(harness["backups"], [])
        with self.assertRaises(m.BlockedError):
            m.install_next(harness["ctx"])
        self.assertEqual(harness["probes"], [True, True])
        doc = self._state(harness)
        self.assertEqual(doc["stages"]["install"]["completed_at"], self.OLD_TIME)
        self.assertEqual(doc["stages"]["install"]["p17_after_full_sha256"], self.OLD_HASH)
        self.assertFalse(doc["first_boot_done"])

    def test_force_install_first_time_baseline_not_ready_refused(self):
        for status in ("p17_phase2_pending", "failed", None):
            with self.subTest(status=status):
                harness = self._setup(
                    flow="first-time", install_status=status, install_mode="first-time",
                    state_first_boot=False, force_install=True, mode="next",
                )
                with self.assertRaises(m.BlockedError):
                    m.install_next(harness["ctx"])
                # Identity/BL/root gates still run before the first-time gate.
                self.assertEqual(harness["probes"], [True])
                self.assertEqual(harness["json_calls"], [])
                self.assertEqual(harness["backups"], [])

        # --mode first-time with --force-install never re-runs the first-time
        # baseline installer for an already completed state.
        harness = self._setup(
            flow="first-time", install_status="done", install_mode="next-upgrade",
            state_first_boot=True, flag_first_boot=True, force_install=True, mode="first-time",
        )
        with self.assertRaises(m.BlockedError):
            m.stage_install(harness["ctx"])
        self.assertEqual(harness["probes"], [])
        self.assertEqual(harness["backups"], [])
        self.assertEqual(self._state(harness)["stages"]["install"]["completed_at"], self.OLD_TIME)

    def test_force_install_first_time_baseline_installed_still_supported(self):
        harness = self._setup(
            flow="first-time", install_status="baseline_installed", install_mode="first-time",
            state_first_boot=True, force_install=True, mode="next", p17_hash=None, layout="baseline",
        )
        self.assertEqual(m.install_next(harness["ctx"]), m.EXIT_OK)
        doc = self._state(harness)
        self.assertEqual(doc["stages"]["install"]["p17_after_full_sha256"], self.NEW_HASH)
        self.assertEqual(len(harness["backups"]), 1)
        self.assertTrue(doc["first_boot_done"])

    def test_force_install_first_time_baseline_installed_requires_first_boot(self):
        harness = self._setup(
            flow="first-time", install_status="baseline_installed", install_mode="first-time",
            state_first_boot=False, force_install=True, mode="auto",
        )
        # Existing auto path returns EXIT_USER_ACTION without writing.
        self.assertEqual(m.stage_install(harness["ctx"]), m.EXIT_USER_ACTION)
        self.assertEqual(harness["probes"], [])
        self.assertEqual(harness["backups"], [])
        with self.assertRaises(m.BlockedError):
            m.install_next(harness["ctx"])
        self.assertEqual(harness["backups"], [])


if __name__ == "__main__":
    unittest.main()
