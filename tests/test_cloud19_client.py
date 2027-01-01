# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""Offline tests for cloud import. No ADB, real devices or network."""
import argparse
import contextlib
import io
import hashlib
import runpy
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools.cloud19 import client, common

inst = client.inst
fixtures = runpy.run_path(str(Path(__file__).with_name("test_oneclick_install.py")))


def checksums(folder):
    rows = [f"{inst.sha256_file(p)}  {p.name}" for p in sorted(folder.iterdir())
            if p.name != "SHA256SUMS.txt"]
    (folder / "SHA256SUMS.txt").write_text("\n".join(rows) + "\n")


class ClientTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.enterContext(contextlib.redirect_stderr(io.StringIO()))
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.profile = dict(flow="upgrade", sku="256GB", data_gib=128,
                            shngroot_present=True, request_id="a" * 32)
        self.binding = dict(request_id="a" * 32, p16_guid_sha256=hashlib.sha256(b"ABCD").hexdigest())
        self.device = dict(storage={"sku": "256GB"}, sector_size=4096,
                           p16=dict(unique_guid="abcd", size_bytes=150 * inst.GIB,
                                    last_lba=160 * inst.GIB // inst.SECTOR - 1), p16_ok=True,
                           p17=dict(size_bytes=inst.menu.SIZE), p17_exists=True, p17_ok=True,
                           battery_level=77, shngroot_present=True)
        self.delivery = root / "delivery"
        self.state = root / "state"
        self.binding_path = root / "binding.json"
        inst.write_json(self.binding_path, self.binding)
        self.args = ["--delivery", str(self.delivery), "--state-dir", str(self.state),
                     "--binding", str(self.binding_path)]
        self.esp = self.delivery / "esp-update"
        self.esp.mkdir(parents=True)
        self.template = Path(inst.__file__).resolve().parents[3] / "reference" / "unixnu.toml"
        (self.esp / "unixnu.toml").write_bytes(inst.next_menu(self.template.read_bytes()))
        addon, trust = fixtures["synthetic_runtime"]()
        for name in inst.menu.NEXT:
            (self.esp / name).write_bytes(b"test")
        (self.esp / "kernel-next.macho.adt").write_bytes(fixtures["synthetic_adt"]())
        (self.esp / "kernel-next.macho.gpuaddon").write_bytes(addon)
        (self.esp / "kernel-next.macho.trustcache").write_bytes(trust)
        (self.esp / "kernel-next.macho").write_bytes(" ".join(inst.REQUIRED_KERNEL_MARKERS).encode())
        checksums(self.esp)

    def test_binding_and_profile(self):
        self.assertEqual(client.read_binding(self.binding_path, self.profile), self.binding)
        with self.assertRaises(inst.SafetyError):
            client.read_binding(self.binding_path, dict(self.profile, request_id="b" * 32))

    def test_rejects_rehashed_payload_without_motion_or_aweme_runtime(self):
        client.validate_next(self.esp)
        for suffix, payload in (("adt", fixtures["synthetic_adt"](missing=True)),
                                ("gpuaddon", b"old runtime"), ("trustcache", b"wrong runtime")):
            with self.subTest(suffix=suffix):
                path = self.esp / ("kernel-next.macho." + suffix)
                original = path.read_bytes()
                path.write_bytes(payload)
                checksums(self.esp)
                with self.assertRaises(inst.SafetyError):
                    client.validate_next(self.esp)
                path.write_bytes(original)

    def test_wrong_device_or_layout(self):
        for change in ({"p16": {"unique_guid": "BAD"}}, {"battery_level": None},
                       {"p17_exists": False}, {"shngroot_present": False},
                       {"sector_size": 512}, {"p17": {"size_bytes": 12345}}):
            with self.subTest(change=change), self.assertRaises(inst.SafetyError):
                client.validate_device(dict(self.device, **change), self.profile, self.binding, None)

    def test_first_time_transitions(self):
        self.profile.update(flow="first-time", shngroot_present=False)
        blank = dict(self.device, p17_exists=False, p17=None, p17_ok=False, shngroot_present=False)
        client.validate_device(blank, self.profile, self.binding, None)
        with self.assertRaises(inst.SafetyError):
            client.validate_device(self.device, self.profile, self.binding, None)
        for stage in ("p17_phase2_pending", "baseline_installed", "done"):
            client.validate_device(self.device, self.profile, self.binding, stage)
            with self.assertRaises(inst.SafetyError):
                client.validate_device(blank, self.profile, self.binding, stage)

    def offline(self):
        self.enterContext(mock.patch.object(client.Client, "ensure_flasher"))
        self.enterContext(mock.patch.object(client.Client, "run_text", return_value=(0, "", "")))
        self.enterContext(mock.patch.object(inst, "_dry_next"))
        self.enterContext(mock.patch.object(client.Client, "probe_device",
                                            side_effect=AssertionError("unexpected device probe")))
        self.enterContext(mock.patch.object(inst, "stage_install",
                                            side_effect=AssertionError("unexpected install")))

    def test_host_only_repeat_and_payload_change(self):
        self.offline()
        common.seal_delivery(self.delivery, self.profile)
        self.assertEqual(client.main(self.args), 0)
        self.assertEqual(client.main(self.args), 0)
        (self.esp / "kernel-next.macho.vroot").write_bytes(b"changed")
        checksums(self.esp)
        (self.delivery / "delivery.json").unlink()
        common.seal_delivery(self.delivery, self.profile)
        self.assertNotEqual(client.main(self.args), 0)

    def test_untrusted_state_and_interruption(self):
        self.offline()
        common.seal_delivery(self.delivery, self.profile)
        self.state.mkdir(mode=0o700)
        junk = self.state / "state.json"
        inst.write_json(junk, {})
        self.assertNotEqual(client.main(self.args), 0)
        junk.unlink()
        self.assertEqual(client.main(self.args), 0)
        inst.write_json(junk, dict(inst.read_json(junk), write_in_progress=True))
        self.assertNotEqual(client.main(self.args + ["--confirm-write"]), 0)

    def make_first_kit(self):
        self.profile.update(flow="first-time")
        kit = self.delivery / "first-time-kit"
        kit.mkdir()
        for name in ("UniXNU.efi", "DarwinBoot.efi", "scratch-data.img",
                     *("kernel-stable.macho" + suf for suf in inst.menu.SUFFIXES)):
            (kit / name).write_bytes(b"test")
        (kit / "unixnu.toml").write_text(inst.make_first_boot_toml(self.template.read_text(), False))
        checksums(kit)
        common.seal_delivery(self.delivery, self.profile)
        return kit

    def test_first_kit_menu_must_match_profile(self):
        self.offline()
        kit = self.make_first_kit()
        self.assertEqual(client.main(self.args), 0)
        (self.delivery / "delivery.json").unlink()
        (kit / "unixnu.toml").write_text(inst.make_first_boot_toml(self.template.read_text(), True))
        checksums(kit)
        with self.assertRaises(ValueError):
            common.seal_delivery(self.delivery, self.profile)
        self.assertNotEqual(client.main(self.args), 0)

    def test_first_setup_reboot_and_device_binding(self):
        self.make_first_kit()
        part = dict(name="unixnu_esp", size_bytes=inst.menu.SIZE,
                    type_guid="EBD0A0A2-B9E5-4433-87C0-68B6B72699C7", unique_guid="example")
        dev = dict(self.device, p17=None, p17_exists=False, p17_ok=False,
                   device_ok=True, root=True, bootloader_unlocked=True)
        calls = []

        def upstream(stage, cmd, **kwargs):
            if "setup_dualboot_p17.py" in cmd[1] and "--dry-run" not in cmd:
                if "--skip-partition" not in cmd:
                    calls.append("partition")
                    dev.update(p17=part, p17_exists=True, p17_ok=True)
                    return 0, {"ok": True, "reboot_required": True}
                self.assertIn("--format-p17", cmd)
                calls.append("format")
            return 0, {"ok": True}

        self.enterContext(mock.patch.object(client.Client, "ensure_flasher"))
        self.enterContext(mock.patch.object(client.Client, "run_text", return_value=(0, "", "")))
        self.enterContext(mock.patch.object(client.Client, "run_json", side_effect=upstream))
        self.enterContext(mock.patch.object(client.Client, "probe_device", return_value=dev))
        self.enterContext(mock.patch.object(client.shutil, "which", return_value="mock"))
        run = self.enterContext(mock.patch.object(client.subprocess, "run"))
        run.return_value.stdout = "example"
        advance = self.enterContext(mock.patch.object(inst, "install_next", return_value=0))
        write = self.args + ["--confirm-write"]
        self.assertEqual(client.main(write), inst.EXIT_USER_ACTION)
        self.assertEqual(calls, ["partition"])
        dev["p17"] = dict(part, unique_guid="different")
        self.assertNotEqual(client.main(write), 0)
        self.assertEqual(calls, ["partition"])
        dev["p17"] = part
        self.assertEqual(client.main(write), inst.EXIT_USER_ACTION)
        self.assertEqual(calls, ["partition", "format"])
        self.assertNotEqual(client.main(write), 0)
        advance.assert_not_called()
        self.assertEqual(client.main(write + ["--first-boot-done"]), 0)
        advance.assert_called_once()
        self.assertEqual(calls, ["partition", "format"])

    @mock.patch.object(client.shutil, "which", return_value="mock")
    @mock.patch.object(client.subprocess, "run")
    @mock.patch.object(inst, "stage_install")
    def test_p16_requires_explicit_approval_and_zero_header(self, stage, run, which):
        ctx = mock.Mock()
        ctx.stage.return_value = {}
        ctx.profile = dict(self.profile, flow="first-time", shngroot_present=False)
        ctx.state, ctx.serial = {}, None
        serial = mock.Mock(stdout="example")
        opts = argparse.Namespace(confirm_write=True, first_boot_done=False, allow_p16_write=False)
        run.return_value = serial
        with self.assertRaises(inst.SafetyError):
            client.handoff(ctx, opts)
        opts.allow_p16_write = True
        for header in (bytes(1), b"x" * 4096):
            run.side_effect = [serial, mock.Mock(stdout=header)]
            with self.assertRaises(inst.SafetyError):
                client.handoff(ctx, opts)
        stage.assert_not_called()

    @mock.patch.object(client.shutil, "which", return_value="mock")
    @mock.patch.object(client.subprocess, "run")
    @mock.patch.object(inst, "stage_install")
    def test_device_check_and_explicit_write(self, stage, run, which):
        ctx = mock.Mock()
        ctx.stage.return_value = {}
        ctx.profile = self.profile
        ctx.state = {}
        ctx.serial = None
        run.return_value.stdout = "example"
        opts = argparse.Namespace(check_device=True, confirm_write=False, first_boot_done=False)
        self.assertEqual(client.handoff(ctx, opts), 0)
        stage.assert_not_called()
        opts.confirm_write = True
        stage.return_value = 0
        self.assertEqual(client.handoff(ctx, opts), 0)
        stage.assert_called_once_with(ctx)
        self.assertFalse(ctx.state["write_in_progress"])


if __name__ == "__main__":
    unittest.main()
