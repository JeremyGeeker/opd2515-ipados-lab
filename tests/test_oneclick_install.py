# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Offline tests for the OPD2515 one-click install skill engine."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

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
        adt.write_text("\n".join(m.WECHAT_RULES) + "\n", encoding="utf-8")
        if corrupt_adt:
            adt.write_text(m.WECHAT_RULES[0] + "\n", encoding="utf-8")
        vroot = artifacts / "kernel-next.macho.vroot"
        vroot.write_bytes(b"VROOT")
        for name in ("appsync-addon.bin", "appsync-owner-trust.bundle", "build_auth_runtime.json"):
            (auth / name).write_bytes(b"x")
        files = {
            "kernel-next.macho": kernel.read_bytes(),
            "kernel-next.macho.adt": adt.read_bytes(),
            "kernel-next.macho.vroot": vroot.read_bytes(),
            "kernel-next.macho.gpuaddon": b"addon",
            "kernel-next.macho.trustcache": b"trust",
            "unixnu.toml": b"toml",
        }
        sums = []
        for name, blob in files.items():
            (esp / name).write_bytes(blob)
            sums.append(f"{hashlib.sha256(blob).hexdigest()}  {name}")
        (esp / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n", encoding="utf-8")
        state_doc = {
            "schema": 1, "skill": m.SKILL_NAME, "skill_version": m.SKILL_VERSION,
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
                "patches": {"status": "done"},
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


if __name__ == "__main__":
    unittest.main()
