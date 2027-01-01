#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""Non-shipping macOS self-test harness for OPDUpdate's shared crypto/feed/policy code.

Compiles the real shared Objective-C sources (OPDCrypto.m, OPDFeed.m, OPDHwInfo.m,
OPDPinStore.m, OPDDebugdClient.m, OPDBridgeClient.m, OPDNoRedirectDelegate.m) together
with HostSelfTest.m for macOS, generates P-256 keys and DER signatures with the
`openssl` CLI, and verifies defaults, tamper rejection, raw X9.63 key handling,
signed-feed parsing, TOFU pinning and the reboot safety matrix.

Nothing here is included in OPDUpdate.app. Usage: python3 run_crypto_selftest.py
"""
from __future__ import annotations

import argparse
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SHARED_SOURCES = [
    "OPDCrypto.m",
    "OPDFeed.m",
    "OPDHwInfo.m",
    "OPDPinStore.m",
    "OPDDebugdClient.m",
    "OPDBridgeClient.m",
    "OPDNoRedirectDelegate.m",
]
HARNESS_SOURCE = "HostSelfTest.m"


def find_clang() -> str | None:
    xcrun = shutil.which("xcrun")
    if xcrun:
        proc = subprocess.run([xcrun, "--find", "clang"], capture_output=True, text=True, check=False)
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout.strip()
    return shutil.which("clang")


def find_macos_sdk() -> str | None:
    xcrun = shutil.which("xcrun")
    if xcrun:
        proc = subprocess.run([xcrun, "--sdk", "macosx", "--show-sdk-path"],
                              capture_output=True, text=True, check=False)
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout.strip()
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--binary-out", type=Path, default=None, help="Keep the compiled host test binary here")
    args = parser.parse_args(argv)

    if sys.platform != "darwin":
        print("SKIP: OPDUpdate host self-test requires macOS (Foundation/Security/openssl).")
        return 0
    clang = find_clang()
    if not clang:
        print("ERROR: no clang/xcrun found; install Xcode command line tools.", file=sys.stderr)
        return 2
    if not shutil.which("openssl"):
        print("ERROR: openssl CLI not found (required for P-256 keygen/signing).", file=sys.stderr)
        return 2

    missing = [name for name in [*SHARED_SOURCES, HARNESS_SOURCE] if not (HERE / name).is_file()]
    if missing:
        print(f"ERROR: missing sources: {', '.join(missing)}", file=sys.stderr)
        return 2

    macos_sdk = find_macos_sdk()
    sdk_flags = ["-isysroot", macos_sdk] if macos_sdk else []

    with tempfile.TemporaryDirectory(prefix="opdupdate-selftest-build-") as td:
        binary = Path(td) / "opdupdate-host-selftest"
        cmd = [
            clang,
            *sdk_flags,
            "-fobjc-arc",
            "-O2",
            "-Wall",
            "-Wextra",
            "-Werror",
            f"-I{HERE}",
            "-framework", "Foundation",
            "-framework", "Security",
            "-framework", "CoreFoundation",
            *[str(HERE / name) for name in SHARED_SOURCES],
            str(HERE / HARNESS_SOURCE),
            "-o", str(binary),
        ]
        print("$", " ".join(cmd))
        compile_proc = subprocess.run(cmd, text=True, capture_output=True, check=False)
        if compile_proc.stdout:
            sys.stdout.write(compile_proc.stdout)
        if compile_proc.stderr:
            sys.stderr.write(compile_proc.stderr)
        if compile_proc.returncode != 0:
            print(f"ERROR: host self-test compile failed (exit {compile_proc.returncode})", file=sys.stderr)
            return 1

        env = dict(os.environ)
        env["PATH"] = "/opt/homebrew/bin:/usr/local/bin:" + env.get("PATH", "/usr/bin:/bin")
        run_proc = subprocess.run([str(binary)], text=True, capture_output=True, check=False, env=env)
        sys.stdout.write(run_proc.stdout)
        if run_proc.stderr:
            sys.stderr.write(run_proc.stderr)
        if args.binary_out:
            shutil.copy2(binary, args.binary_out)
            print(f"kept binary: {args.binary_out}")
        if run_proc.returncode != 0 or "ALL PASS" not in run_proc.stdout:
            print(f"ERROR: host self-test failed (exit {run_proc.returncode})", file=sys.stderr)
            return 1
    print("OPDUpdate host self-test: ALL PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
