#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""Run the Build 51.7 callback before and after applying the wake patch in a temporary tree."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
DRIVER = Path("board/opd2515/package/Opd2515DpuProbe.cpp")
BASE = "d65db02e41d85b5e385407d0953f0551bcd2060b83d60bd93f962ba10e4a7dbd"
STOCK = "09b65063daa40d8a23f86dfe91694fc3df6ce0861ea2d38c46103f09b62b5129"
FIXED = "27f7f6bf8d7ed6682e14b31cc743de90ba1a8f6187f3b15d4c579839fc4615ff"


def verify(data, expected):
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("Unexpected input digest. Use the pinned Build 51.7 driver.")
    return data


def fetch(source, path, expected):
    url = f"https://raw.githubusercontent.com/{source['repo']}/{source['commit']}/{path}"
    with urlopen(url, timeout=45) as response:
        return verify(response.read(6 * 1024 * 1024), expected)


def run_test(folder, failed):
    driver = (folder / DRIVER).read_text()
    start = driver.index("static void wakeBlFallbackAsync(")
    end = driver.index("\n}", start) + 2
    if ("thread_call_allocate(wakeBlFallbackAsync, nullptr)" not in driver
            or not re.search(r"thread_call_enter1_delayed\(\s*gWakeBlFallbackCall,\s*"
                             r"reinterpret_cast<thread_call_param_t>\(static_cast<uintptr_t>\(wakeSeq\)\)", driver)):
        raise ValueError("Recheck the XNU callback contract for this driver")
    (folder / "callback.inc").write_text(driver[start:end] + "\n")
    subprocess.run([os.environ.get("CXX", "c++"), "-std=c++17", "-Wall", "-Wextra",
                    "-Werror", "-I", str(folder), str(ROOT / "tests/wake.cpp"),
                    "-o", "wake-test"], cwd=folder, check=True)
    result = subprocess.run(["./wake-test"], cwd=folder, capture_output=True, text=True)
    print(result.stdout, end="")
    failures = [line for line in result.stdout.splitlines() if line.startswith("FAIL ")]
    if result.returncode != int(bool(failed)) or failures != failed or len(result.stdout.splitlines()) != 5:
        raise RuntimeError("Unexpected regression test outcome")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    sources = cli.add_mutually_exclusive_group(required=True)
    sources.add_argument("--tree", type=Path, help="Local Build 51.7 release tree without this fix")
    sources.add_argument("--fetch", action="store_true", help="Read two pinned public source files from GitHub")
    args = cli.parse_args()
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        path = folder / DRIVER
        path.parent.mkdir(parents=True)
        if args.tree:
            path.write_bytes(verify((args.tree / DRIVER).read_bytes(), STOCK))
        else:
            lock = json.loads((ROOT / "upstreams.json").read_text())
            board = lock["components"][0]
            path.write_bytes(fetch(board, DRIVER, BASE))
            delta = fetch(lock["flasher"], "patches/build51_7/" + board["patch"], board["sha256"])
            subprocess.run(["git", "apply", "--include=" + str(DRIVER), "-"],
                           cwd=folder, check=True, input=delta)
            verify(path.read_bytes(), STOCK)
        print("Before patch (expected failures: missing-host-ramp, sequence-wrap)")
        run_test(folder, ["FAIL missing-host-ramp", "FAIL sequence-wrap"])
        subprocess.run(["git", "apply", str(ROOT / "patches/0001-display-wake.patch")],
                       cwd=folder, check=True)
        verify(path.read_bytes(), FIXED)
        print("After patch (expect all five to pass)")
        run_test(folder, [])


if __name__ == "__main__":
    main()
