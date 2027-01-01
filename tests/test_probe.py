# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
import hashlib
import unittest
from unittest.mock import patch

from tools import make_app_probe as probe


class ProbeTests(unittest.TestCase):
    def test_reject_other_baseline(self):
        with self.assertRaises(ValueError):
            probe.make_diff(b"not the pinned driver")

    def test_reject_ambiguous_source(self):
        data = probe.ANCHOR.encode() * 2
        with patch.object(probe, "SHA256", hashlib.sha256(data).hexdigest()):
            with self.assertRaises(ValueError):
                probe.make_diff(data)

    def test_only_append_diagnostic(self):
        data = ("before\n" + probe.ANCHOR + "after\n").encode()
        with patch.object(probe, "SHA256", hashlib.sha256(data).hexdigest()):
            lines = probe.make_diff(data).splitlines()[2:]
        self.assertFalse(any(line.startswith("-") for line in lines))
        added = [line[1:] for line in lines if line.startswith("+")]
        self.assertEqual(added, probe.PROBE.splitlines())
        self.assertIn("[opd-apps] union_stage=%d union_status=%d ls_status=%d", added[1])
