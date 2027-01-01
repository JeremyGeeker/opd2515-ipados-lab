#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""Host test for the optional OPD2515 iPadOS relative gain map."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
PACKAGE = Path("board/opd2515/package")
TEST = Path("tests/mic_gain_host_test.cpp")
FILES = [PACKAGE / ("Opd2515" + x) for x in
         ("MicGain.h", "MicSource.h", "AudioDevice.cpp", "AudioVolume.h", "AudioDsp.h")] + [TEST]


def chunk(text, left, right):
    if text.count(left) != 1:
        raise ValueError("Unexpected source layout for " + left)
    start = text.index(left)
    return text[start:text.index(right, start)]


def extract(root):
    src = (root/PACKAGE/"Opd2515AudioDevice.cpp").read_text()
    pieces = [
        chunk(src, "constexpr char kMicName[]", "const IOOptionBits kShared"),
        chunk(src, "bool setNumber(OSDictionary", "void setNumber(IORegistryEntry"),
        chunk(src, "#if !defined(XNU_TARGET_OS_OSX) || !XNU_TARGET_OS_OSX\nOSArray *makeMicControls(",
              "bool reparentMeta("),
        chunk(src, "OSArray *Opd2515AudioDevice::controls()", "void Opd2515AudioDevice::publish("),
        chunk(src, "IOReturn Opd2515AudioDevice::setControl(", "IOReturn Opd2515AudioDevice::setMultiControl("),
    ]
    (root/"device.inc").write_text("".join(pieces))
    fixture = (root/TEST).read_text()
    (root/"tests/fixture.inc").write_text(fixture[:fixture.index("int main() {")])


def run_test(root, source, patch):
    env = dict(os.environ, TMPDIR=str(root), GIT_CEILING_DIRECTORIES=str(root.parent),
               CLANG_MODULE_CACHE_PATH=str(root/"modules"), ASAN_OPTIONS="halt_on_error=1",
               UBSAN_OPTIONS="halt_on_error=1")
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"):
        env.pop(key, None)

    def run(*cmd, check=True, **kwargs):
        return subprocess.run(cmd, cwd=root, env=env, check=check, **kwargs)

    for path in FILES:
        (root/path.parent).mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source/path, root/path)
    run("git", "apply", "--check", "--whitespace=error", patch)
    for fixed in (False, True):
        if fixed:
            run("git", "apply", "--whitespace=error", patch)
        extract(root)
        for name, flags in (("iPadOS", []), ("macOS", ["-DXNU_TARGET_OS_OSX=1"])):
            exe = root/"relative-test"
            run("clang++", "-std=c++17", "-O1", "-Wall", "-Wextra", "-Werror",
                "-fsanitize=address,undefined", "-fno-sanitize-recover=all", "-fno-omit-frame-pointer",
                "-I", root, "-I", root/PACKAGE, *flags, HERE/"mic_scale_host.cpp", "-o", exe)
            outcome = run(exe, text=True, stdout=subprocess.PIPE, check=False)
            print(("patched " if fixed else "original ") + name + ":", outcome.stdout.strip(), flush=True)
            if not fixed and name == "iPadOS":
                if outcome.returncode != 2 or "FAIL iPadOS metadata" not in outcome.stdout:
                    raise SystemExit("Original iPadOS metadata mismatch not reproduced")
            elif outcome.returncode:
                raise SystemExit("Unexpected host regression")
    run("git", "apply", "--reverse", "--check", patch)
    run("git", "apply", "--reverse", patch)
    if any((source/p).read_bytes() != (root/p).read_bytes() for p in FILES):
        raise SystemExit("Reversal mismatch")
    print("Patch apply and byte-exact reversal OK. Original sources untouched.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--patch", type=Path, default=HERE.parent/"patches/experimental-mic-scale.patch")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as td:
        run_test(Path(td), args.source.resolve(), args.patch.resolve())
