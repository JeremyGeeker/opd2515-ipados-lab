#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""Generate a diagnostic diff from the locally prepared Build 51.7 XNU tree, without editing it."""
import argparse
import difflib
import hashlib
from pathlib import Path
import sys

TARGET = "bsd/kern/kern_exec.c"
SHA256 = "2edf56e34c83fc0f529a4855ef19c989604676f88b50672cd129c7574710f801"
ANCHOR = "\tif (!error) native_staged_apps_prepare(p, scratch, data_mount);\n"
PROBE = (
    '\tif (!error) {\n'
    '\t\tprintf("[opd-apps] union_stage=%d union_status=%d ls_status=%d\\n",\n'
    '\t\t    native_staged_union_stage, native_staged_union_status, native_ls_store_status);\n'
    '\t}\n'
)


def make_diff(data: bytes) -> str:
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise ValueError("Expected the prepared Build 51.7 source. Nothing generated.")
    before = data.decode("utf-8")
    if before.count(ANCHOR) != 1:
        raise ValueError("Ambiguous probe location.")
    after = before.replace(ANCHOR, ANCHOR + PROBE)
    return "".join(difflib.unified_diff(
        before.splitlines(True), after.splitlines(True), "a/" + TARGET, "b/" + TARGET))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tree", type=Path, help="prepared tree/.cache/xnu-work, read only")
    args = parser.parse_args()
    try:
        patch = make_diff((args.tree / TARGET).read_bytes())
    except OSError:
        parser.error("Cannot read the local XNU tree.")
    except ValueError as exc:
        parser.error(str(exc))
    sys.stdout.write(patch)


if __name__ == "__main__":
    main()
