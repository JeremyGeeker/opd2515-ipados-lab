# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""Validate packed motion nodes with small synthetic trees, no device required."""
import importlib.util
from pathlib import Path
import struct
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills/opd2515-ipados27-install/scripts/motion_adt.py"
spec = importlib.util.spec_from_file_location("motion_adt", SCRIPT)
motion = importlib.util.module_from_spec(spec)
spec.loader.exec_module(motion)


def node(name, properties=(), children=()):
    pairs = [(b"name", name + b"\0"), *properties]
    data = struct.pack("<II", len(pairs), len(children))
    for key, value in pairs:
        data += struct.pack("<32sI", key, len(value)) + value + bytes(-len(value) % 4)
    return data + b"".join(children)


def sensor(name, usage, page=0xff00, extra=(), children=()):
    return node(name, [(b"device-usage-page", struct.pack("<I", page)),
                       (b"device-usage", struct.pack("<I", usage)), *extra], children)


ACCEL = sensor(b"accel", 3)
GYRO = sensor(b"gyro", 9)


def tree(children=(ACCEL, GYRO), others=()):
    return node(b"device-tree", children=[node(b"arm-io", children=children), *others])


class MotionTreeTests(unittest.TestCase):
    def test_valid_nodes_with_unrelated_content(self):
        result = motion.validate(tree([node(b"isp"), GYRO, ACCEL], [node(b"chosen")]))
        self.assertEqual(result, {"ok": True, "nodes": ["accel", "gyro"]})
        self.assertEqual(len(ACCEL + GYRO), 264)

    def test_reject_missing_misplaced_or_ambiguous(self):
        for nodes in ([], [ACCEL], [GYRO], [GYRO, ACCEL, GYRO], [GYRO, node(b"accel")],
                      [sensor(b"accel", 9), GYRO], [ACCEL, sensor(b"gyro", 9, 0x00ff)],
                      [sensor(b"accel", 3, extra=[(b"reg", bytes(4))]), GYRO],
                      [ACCEL, sensor(b"gyro", 9, extra=[(b"device-usage", bytes(4))])],
                      [GYRO, sensor(b"accel", 3, children=[node(b"child")])],
                      [ACCEL, node(b"alt", children=[GYRO])],
                      [node(b"dummy", [(b"blob", GYRO + ACCEL)])]):
            with self.assertRaises(ValueError):
                motion.validate(tree(nodes))
        with self.assertRaises(ValueError):
            motion.validate(tree(others=[GYRO]))

    def test_invalid_binary(self):
        data = tree()
        for i in range(len(data)):
            with self.assertRaises(ValueError):
                motion.validate(data[:i])
        for bad in (None, data + bytes(4), data.replace(b"gyro", b"gy/o"),
                    data.replace(b"accel\0", b"accelX"), data.replace(b"name\0", b"nameX"),
                    data.replace(b"device-tree", b"anotherroot"), b"\xff"*8):
            with self.assertRaises(ValueError):
                motion.validate(bad)
