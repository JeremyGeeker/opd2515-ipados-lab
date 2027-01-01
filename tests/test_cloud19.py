# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""No device, GitHub account, proprietary binaries or network required."""
import argparse
import contextlib
import hashlib
import io
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import tarfile
import tempfile
import unittest
from unittest import mock
import zipfile

from tools.cloud19 import build, common as c, request

inst = c.installer
fixtures = runpy.run_path(str(Path(__file__).with_name("test_oneclick_install.py")))


def sample(profile, output):
    output.mkdir()
    for name in c.expected(profile):
        target = output / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"test" if name not in c.HEADERS else bytes(544))
    source = (c.ROOT / "reference/unixnu.toml").read_text()
    (output / "esp-update/unixnu.toml").write_bytes(inst.next_menu(source.encode()))
    kernel = output / "esp-update/kernel-next.macho"
    kernel.write_bytes(" ".join(inst.REQUIRED_KERNEL_MARKERS).encode())
    kernel.with_suffix(".macho.adt").write_bytes(fixtures["synthetic_adt"]())
    addon, trust = fixtures["synthetic_runtime"]()
    kernel.with_suffix(".macho.gpuaddon").write_bytes(addon)
    kernel.with_suffix(".macho.trustcache").write_bytes(trust)
    first = output / "first-time-kit"
    if first.exists():
        (first / "unixnu.toml").write_text(
            inst.make_first_boot_toml(source, not profile["shngroot_present"]))
    for sums in output.glob("*/SHA256SUMS.txt"):
        sums.write_text("".join(f"{c.digest(p)}  {p.name}\n"
                                for p in sums.parent.iterdir() if p != sums))


class TransferTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.dev = dict(device_ok=True, root=True, bootloader_unlocked=True, battery_level=90,
                        sector_size=4096, storage={"sku": "256GB"}, p16_ok=True,
                        p16=dict(unique_guid="60893428-A740-48D3-8ACF-C0BF0202BBE7",
                                 size_bytes=150*inst.GIB, last_lba=160*inst.GIB//4096-1),
                        p17_exists=False, shngroot_present=False)
        self.p, self.b = request.profile_for(self.dev)

    def test_capacity_and_minimized_binding(self):
        for sku, gib, wanted in [("256GB", 150, 128), ("256GB", 118, 96),
                                 ("256GB", 86, 64), ("512GB", 328, 306)]:
            d = dict(self.dev, storage={"sku": sku},
                     p16=dict(self.dev["p16"], size_bytes=gib*inst.GIB))
            p, b = request.profile_for(d)
            self.assertEqual(p["data_gib"], wanted)
            self.assertEqual(set(b), {"request_id", "p16_guid_sha256"})
            self.assertNotIn(d["p16"]["unique_guid"], json.dumps([p, b]))
        for change in ({"battery_level": None}, {"sector_size": 512},
                       {"p16": dict(self.dev["p16"], last_lba=50)}, {"p17_exists": True, "p17_ok": False}):
            with self.assertRaises((ValueError, inst.SafetyError)):
                request.profile_for(dict(self.dev, **change))

    def test_rejects_public_fork_wrong_owner_and_organization(self):
        info = dict(private=True, visibility="private", fork=False, owner=dict(login="a", type="User"),
                    full_name="a/b", default_branch="main")
        for change in ({"private": False}, {"visibility": "public"}, {"fork": True},
                       {"owner": dict(login="a", type="Organization")}, {"default_branch": "other"},
                       {"owner": dict(login="other", type="User")}):
            with mock.patch.object(request, "gh", side_effect=["a", json.dumps(dict(info, **change))]), \
                    self.assertRaises(ValueError):
                request.private_repo("a/b", False)

    def test_cloud_disabled_without_explicit_consent(self):
        (self.base / "binding.json").write_text(json.dumps(self.b))
        opts = argparse.Namespace(job=self.base, repo="a/b", accept_cloud=False)
        with mock.patch.object(request, "gh") as gh, self.assertRaises(ValueError):
            request.submit(opts)
        gh.assert_not_called()

    def test_build_follows_only_its_request_and_stops_at_receive(self):
        args = argparse.Namespace(job=self.base, repo="a/b", accept_cloud=True)
        (self.base / "binding.json").write_text(json.dumps(self.b))
        runs = [dict(display_title="other", id=10),
                dict(display_title="Personal build " + self.p["request_id"], id=20)]
        with mock.patch.object(request, "private_repo"), mock.patch.object(request, "collect"), \
                mock.patch.object(request, "submit") as submit, mock.patch.object(inst, "stage_install") as write, \
                mock.patch.object(request, "receive") as receive, contextlib.redirect_stdout(io.StringIO()), \
                mock.patch.object(request, "gh", side_effect=[json.dumps(dict(workflow_runs=runs)),
                                  json.dumps(dict(status="completed", conclusion="success"))]):
            request.direct_build(args)
            self.assertEqual(args.run, 20)
            submit.assert_called_once()
            receive.assert_called_once()
            write.assert_not_called()

    def test_hosted_toolchain_keeps_venv(self):
        with mock.patch.dict(build.os.environ, {"SDKROOT": "unused", "PATH": "/test/venv/bin:/usr/bin"}):
            env = build.Cloud.build_env(None, {"TEST_BUILD": "yes"})
        self.assertEqual(env["PATH"], "/test/venv/bin:/usr/bin")
        self.assertNotIn("SDKROOT", env)
        self.assertEqual(env["UNIXNU_IPSW"], build.IPSW)
        self.assertEqual(env["TEST_BUILD"], "yes")

    def test_checkout_requires_exact_revision_and_local_pin_before_extraction(self):
        checkout, job = self.base / "checkout", self.base / "job"
        job.mkdir()
        pin = checkout / "tools/cloud19/release.sha256"
        pin.parent.mkdir(parents=True)
        self.enterContext(mock.patch.object(c, "ROOT", checkout))
        self.enterContext(mock.patch.object(build, "ROOT", checkout))
        source = self.base / c.ARCHIVE
        prefix = c.ARCHIVE.removesuffix(".tar.gz")
        self.assertEqual(prefix, "opd2515-ipados-lab-0.1.6.3-r3")
        with tarfile.open(source, "w:gz") as archive:
            archive.addfile(tarfile.TarInfo(prefix + "/manifest.json"))
        line = c.digest(source) + "  " + c.ARCHIVE + "\n"
        def fetch(command, check):
            self.assertTrue(check)
            self.assertEqual(command[-1], build.SOURCE + c.ARCHIVE)
            shutil.copyfile(source, command[-2])
        download = self.enterContext(mock.patch.object(subprocess, "run", side_effect=fetch))
        for text in (None, line.replace("-r3.", "-r2."), line.replace("-r3.", "-r1."), line * 2, "0" * 64 + line[64:]):
            if text is not None:
                pin.write_text(text)
            with self.assertRaises(ValueError):
                build.release(job)
        download.assert_not_called()
        pin.write_text("a" * 64 + line[64:])
        with self.assertRaisesRegex(ValueError, "Unexpected public release"):
            build.release(job)
        self.assertFalse((job / prefix).exists())
        pin.write_text(line)
        self.assertTrue((build.release(job) / "manifest.json").is_file())

    def test_bundled_directory_requires_installer_verification_and_cannot_override_ci(self):
        (self.base / "manifest.json").write_text("{}")
        self.enterContext(mock.patch.object(build, "ROOT", self.base))
        self.enterContext(mock.patch.dict(build.os.environ, {"GITHUB_ACTIONS": "true"}))
        with self.assertRaisesRegex(ValueError, "clean checkout"):
            build.release(self.base)
        build.os.environ.update(GITHUB_ACTIONS="false", CLANG_BIN="clang", A829_REPO="",
                                MESA_REPO="", AWEME_BUNDLE="")
        ctx = build.build_context(self.base)
        self.assertEqual(Path(ctx.args.release_dir), self.base)
        with self.assertRaises(inst.SafetyError):
            ctx.ensure_release()
        for name in ("A829_REPO", "MESA_REPO", "AWEME_BUNDLE"):
            with mock.patch.dict(build.os.environ, {name: "override"}), self.assertRaises(ValueError):
                build.build_context(self.base)

    def test_same_version_older_installer_is_rejected(self):
        root = self.base / "package"
        sample(self.p, root)
        c.seal_delivery(root, self.p)
        path = root / "delivery.json"
        data = json.loads(path.read_bytes())
        self.assertEqual(data["revision"], "r3")
        for change in ({"revision": "r2"}, {"revision": "r1"}, {"schema": "opd2515-personal-24A446-1"}):
            path.write_text(json.dumps(dict(data, **change)))
            with self.assertRaisesRegex(ValueError, "Different version"):
                c.verify_delivery(root)

    def test_no_probe_in_cloud(self):
        with self.assertRaises(RuntimeError):
            build.Cloud.probe_device(None)

    def test_interrupted_local_collection_leaves_no_job(self):
        target = self.base / "task"
        opts = argparse.Namespace(job=target, serial=None, flasher_dir=None)
        with mock.patch.object(inst.Context, "ensure_flasher", side_effect=ValueError), \
                self.assertRaises(ValueError):
            request.collect(opts)
        self.assertFalse(target.exists())

    def test_unexpected_zip_member(self):
        z = self.base / "input.zip"
        with zipfile.ZipFile(z, "w") as files:
            for name in c.INPUT | {"../other"}:
                files.writestr(name, "test")
        with self.assertRaises(ValueError):
            c.unpack(z, self.base / "result", request=True)
        self.assertFalse((self.base / "other").exists())

    def test_rejects_bad_digest_and_wrong_recipient(self):
        for i, recipient in enumerate(["-o file", "age1" + "a"*58]):
            folder = self.base / str(i)
            folder.mkdir()
            with zipfile.ZipFile(folder / "request.zip", "w") as z:
                for n in c.FW:
                    z.writestr(n, "test")
                sha = hashlib.sha256(b"test").hexdigest() if i == 0 else "0" * 64
                z.writestr("request.json", json.dumps(dict(schema=c.SCHEMA, recipient=recipient,
                           profile=self.p, files={n: sha for n in c.FW})))
            with self.assertRaises(ValueError):
                build.read_request(folder, self.p["request_id"])

    def test_manifest_and_menu_rechecked(self):
        root = self.base / "package"
        sample(self.p, root)
        c.seal_delivery(root, self.p)
        self.assertEqual(c.verify_delivery(root), self.p)
        (root / "esp-update/unixnu.toml").write_text("wrong menu")
        with self.assertRaises(ValueError):
            c.verify_delivery(root)

    @unittest.skipUnless(shutil.which("age") and shutil.which("age-keygen"), "requires age")
    def test_age_round_trip(self):
        fw = self.base / "fw"
        fw.mkdir()
        (fw / "manifest.json").write_text("excluded")
        for n in c.FW:
            (fw / n).parent.mkdir(parents=True, exist_ok=True)
            (fw / n).write_bytes(b"sample")
        for flow, have in (("first-time", False), ("first-time", True), ("upgrade", True)):
            directory = self.base / (flow + str(have))
            directory.mkdir()
            profile = dict(self.p, flow=flow, shngroot_present=have)
            runner = directory / "cloud"
            runner.mkdir()
            request.make_request(directory, fw, profile, self.b)
            args = argparse.Namespace(job=directory, repo="a/b", accept_cloud=True, run=21)
            with mock.patch.object(request, "private_repo"), mock.patch.object(request, "gh") as gh, \
                    contextlib.redirect_stdout(io.StringIO()):
                request.submit(args)
                self.assertEqual(gh.call_count, 3)
                secret = gh.call_args_list[0].kwargs["data"]
                self.assertNotIn("#", secret)
                subprocess.run(["age", "-d", "-i", "-", "-o", runner / "request.zip",
                                directory / "request.age"], input=secret+"\n", text=True, check=True)
            def kits(job, p, progress):
                self.assertEqual(p, profile)
                c.exact_files(job / "firmware", c.INPUT)
                self.assertNotIn(self.b["p16_guid_sha256"], (job / "firmware/request.json").read_text())
                sample(p, job / "delivery")
            with mock.patch.object(build, "compile_kits", side_effect=kits):
                build.package(runner, profile["request_id"], lambda _: None)
            def fetch(*cmd):
                if cmd[0] == "api":
                    return json.dumps(dict(event="workflow_dispatch", conclusion="success", head_sha="test",
                                           path=".github/workflows/personal-build.yml"))
                self.assertIn("opd-" + profile["request_id"], cmd)
                shutil.copyfile(runner / "delivery.age", Path(cmd[-1]) / "delivery.age")
            with mock.patch.object(request, "private_repo"), mock.patch.object(request, "gh", side_effect=fetch), \
                    mock.patch.object(subprocess, "check_output", return_value="test"), \
                    contextlib.redirect_stdout(io.StringIO()):
                request.receive(args)
            self.assertEqual(c.verify_delivery(directory / "delivery"), profile)
