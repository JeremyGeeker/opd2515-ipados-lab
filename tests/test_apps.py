# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
import subprocess
import sys
import unittest
from pathlib import Path

from tools.check_apps import summarize

CHECK = Path(__file__).resolve().parents[1] / "tools" / "check_apps.py"
NEW = "[opd-apps] union_stage=5 union_status=0 ls_status=-2"
OLD = "[ls-store] dropped 3 caches across 19 containers"


class AppLogTests(unittest.TestCase):
    def test_unknown(self):
        for lines in ([], ["[opd-id] build_id=abc"], ["echo " + NEW], [NEW + " other"]):
            self.assertIn("无法判断应用挂载或缓存", summarize(lines))

    def test_no_sensitive_data(self):
        p = subprocess.run([sys.executable, "-B", str(CHECK)], input="token=SECRET\n" + NEW,
                           text=True, capture_output=True, check=True)
        self.assertNotIn("SECRET", p.stdout + p.stderr)
        self.assertNotIn(NEW, p.stdout)
        self.assertIn("跳过", p.stdout)
        p = subprocess.run([sys.executable, "-B", str(CHECK), "/missing/SECRET/data"],
                           text=True, capture_output=True)
        self.assertEqual(p.returncode, 2)
        self.assertNotIn("SECRET", p.stdout + p.stderr)

    def test_old(self):
        out = summarize(["[  17.2] kernel: " + OLD + "\r\n"])
        self.assertIn("19 个容器", out)
        self.assertIn("移除 3", out)
        self.assertIn("无法判断应用挂载", out)

    def test_file(self):
        # 直接把本测试源码当作含有示例字符串的文件，确保不会将其当作真实日志。
        p = subprocess.run([sys.executable, "-B", str(CHECK), __file__], text=True,
                           capture_output=True, check=True)
        self.assertIn("无法判断应用挂载或缓存", p.stdout)
        self.assertNotIn(__file__, p.stdout + p.stderr)

    def test_counts(self):
        self.assertIn("超过", summarize(["[ls-store] dropped 9 caches across 1 containers"]))
        self.assertIn("移除 0", summarize(["[ls-store] dropped 0 caches across 0 containers"]))

    def test_last_only(self):
        out = summarize([NEW, OLD])
        self.assertNotIn("挂载检查通过", out)
        self.assertNotIn("跳过", out)
        out = summarize([OLD, NEW])
        self.assertIn("挂载检查通过", out)
        self.assertNotIn("19 个容器", out)
        self.assertIn("不能判断缓存是否有效", out)
        self.assertIn("无法判断", summarize([NEW, "[opd-apps] union_stage=5"]))

    def test_boot_boundary(self):
        self.assertIn("无法判断", summarize([NEW, "Darwin Kernel Version 26.0.0"]))
        self.assertIn("无法判断", summarize(["[sys] snap: uptime_ms=987", NEW,
                                            "[sys] health: uptime=145ms subsys=15"]))

    def test_partial_check(self):
        out = summarize(["[opd-apps] union_stage=4 union_status=2 ls_status=3019"])
        self.assertNotIn("挂载检查通过", out)
        self.assertIn("19 个容器", out)
        self.assertIn("移除 3", out)


if __name__ == "__main__":
    unittest.main()
