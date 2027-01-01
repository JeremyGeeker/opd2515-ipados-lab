# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
import plistlib
import tempfile
import unittest
from pathlib import Path

from tools.check_store import REQUIRED, check, lite_jobs, options


class StoreTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.system = Path(work.name) / "os"
        self.db = self.system / "System/Library/xpc/launchd.plist"
        self.db.parent.mkdir(parents=True)
        self.entries = {}
        for label, service in REQUIRED.items():
            (self.system / label).touch()
            self.entries[label] = dict(Label=label, Program="/" + label,
                                       MachServices={service: {}})
        self.target = "com.apple.jetpackassetd"

    def audit(self, lite="", args="lite=1"):
        self.db.write_bytes(plistlib.dumps({"LaunchDaemons": self.entries}))
        before = self.db.read_bytes()
        policy = ('static const char lite_jobs[] __attribute__((used)) =\n'
                  ' "com.apple.companion_proxy,"\n "' + lite + '";')
        result = check(self.system, policy, args)
        self.assertEqual(before, self.db.read_bytes())
        return result

    def test_keep_existing_defaults(self):
        self.entries[self.target]["MachServices"].update({str(i): True for i in range(20)})
        rows, plan = self.audit(self.target + ".helper")
        self.assertTrue(all(status == "通过" for _, _, status in rows))
        self.assertIn((self.target, 21, "通过"), rows)
        self.assertIsNone(plan)

    def test_restore_only_jobs_removed_by_lite(self):
        args = "lite=2 enable-jobs=com.apple.existing"
        rows, plan = self.audit(self.target, args)
        self.assertEqual(plan, "enable-jobs=com.apple.existing," + self.target)
        rows, plan = self.audit(self.target, "lite=2 " + plan)
        self.assertTrue(all(row[2] == "通过" for row in rows))
        self.assertIsNone(plan)
        self.assertIsNone(self.audit(self.target, "lite=0")[1])

    def test_no_override_of_explicit_policy(self):
        rows, plan = self.audit(self.target, "lite=1 disable-jobs=" + self.target)
        self.assertIn((self.target, 1, "启动参数显式禁用"), rows)
        self.assertIsNone(plan)
        self.entries[self.target]["Disabled"] = True
        self.assertIsNone(self.audit(self.target)[1])

    def test_missing_or_ambiguous_jobs(self):
        record = self.entries.pop(self.target)
        self.assertIn((self.target, 0, "注册缺失或重复"), self.audit()[0])
        self.entries.update(first=record, second=record)
        self.assertIn((self.target, 0, "注册缺失或重复"), self.audit()[0])

    def test_missing_registration_or_program_cannot_be_repaired_by_flags(self):
        self.entries[self.target]["MachServices"] = {"unrelated": True}
        rows, plan = self.audit(self.target)
        self.assertIn((self.target, 1, "缺少关键 Mach 服务"), rows)
        self.assertIsNone(plan)
        (self.system / self.target).unlink()
        self.assertIn((self.target, 1, "缺少可执行文件"), self.audit()[0])

    def test_reject_paths_outside_input(self):
        (self.system / self.target).unlink()
        (self.system / self.target).symlink_to(self.system.parent / "other")
        with self.assertRaises(ValueError):
            self.audit()

    def test_no_guess_on_invalid_input(self):
        with self.assertRaises(ValueError):
            lite_jobs('static const char lite_jobs[] = ' + '"a,"\n ' * 100 + 'UNKNOWN;')
        for args in ("lite=1 lite=0", "disable-jobs=a;b", "enable-jobs=" + "a" * 256):
            with self.assertRaises(ValueError):
                options(args)
        self.assertIsNone(self.audit(self.target, "lite=1 enable-jobs=" + "a" * 252)[1])
