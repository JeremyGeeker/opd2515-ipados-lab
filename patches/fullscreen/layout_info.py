# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""Read-only access to the local 24A446 geometry implementation."""

import os
import subprocess

d = os.environ["d"]


def read(address, size):
    return subprocess.check_output(
        ["ipsw", "dyld", "dump", d, hex(address), "-s", str(size), "-b"],
        stderr=subprocess.DEVNULL,
    )
