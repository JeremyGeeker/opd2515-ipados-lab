#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""Check the four ag01 changes in a temporary directory. Never access hardware."""
import argparse
import hashlib
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PATCHES = [ROOT / "patches" / rel for rel in (
    "audio-ram/01-adsp-wpss.patch",
    "audio-ram/02-audio-wake.patch",
    "audio-ram/03-mic-gain.patch",
    "ag01/04-gles01.patch",
)]


def snapshot(root, paths):
    return {p: hashlib.sha256((root/p).read_bytes()).digest() if (root/p).is_file() else None
            for p in paths}


def verify(source, built):
    paths = {Path(v) for patch in PATCHES for v in
             re.findall(r"^(?:--- a/|\+\+\+ b/)([^\n]+)$", patch.read_text(), re.M)}
    if not paths or not all(p.parts[:2] == ("board", "opd2515") and ".." not in p.parts for p in paths):
        raise ValueError("Unexpected patch roots")
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp)
        for rel in paths:
            (copy/rel).parent.mkdir(parents=True, exist_ok=True)
            if (source/rel).is_file():
                shutil.copyfile(source/rel, copy/rel)
        original = snapshot(copy, paths)

        def apply(path, reverse=False):
            args = ["git", "apply", "--no-index", "--whitespace=error"]
            if reverse:
                args.append("--reverse")
            for flags in (["--check"], []):
                subprocess.run([*args, *flags, str(path)], cwd=copy, check=True)

        for patch in PATCHES:
            apply(patch)
        if built and snapshot(copy, paths) != snapshot(built, paths):
            raise ValueError("Applied sources differ from the tested build")
        gpu = (copy/"board/opd2515/package/Opd2515AgxAccelerator.cpp").read_text()
        for prop in ("IOGLESBundleName", "IOGLESMetalBundleName", "IOGLESDefaultUseMetal", "AppleMetalGLRenderer"):
            if prop not in gpu:
                raise ValueError(prop)
        for patch in reversed(PATCHES):
            apply(patch, reverse=True)
        if original != snapshot(copy, paths):
            raise ValueError("Reverse series changed the original files")
        print(f"PASS ag01 forward and reverse, {len(paths)} paths, build compared={bool(built)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--built", type=Path)
    opts = parser.parse_args()
    verify(opts.source, opts.built)
