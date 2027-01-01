#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""Merge locally built AppleAuthStore 4 KiB artifacts into an OPD2515 Next runtime.

Inputs are all local: a base AppSync runtime addon/owner-trust (built by the
upstream UniXNU/flasher flow) and an AppleAuthStore `runtime-stage` directory
built from the `opd2515-phase2` fork branch.  The script never touches a
device or p17.  It:

  1. appends the three AppleAuthStore launchd jobs to the base launchd cache,
     re-signs the plist with a 4096-byte page detached signature;
  2. overlays lib/, bin/ (AppleAuthStore + FP engines + GKCentralCache.momd)
     onto the base addon;
  3. appends the resulting CDHashes as one new owner-trust module.

Usage:
  python3 tools/build_auth_runtime.py \
    --base-addon <runtime>/appsync-addon.bin \
    --base-trust <runtime>/appsync-owner-trust.bundle \
    --auth-stage <AppleAuthStore>/build/runtime-stage \
    --unixnu <workspace>/work/UniXNU \
    --out-dir ./auth-runtime
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import plistlib
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

# CDHashes from the verified 2026-12-30 opd2515-phase2 build (4 KiB pages).
VERIFIED_AUTH_CDHASHES = {
    "compat": "fe54468104a458ab8f7b1c8aa473553b16cda9fe",
    "anisetted": "78b31e533da9ad363d1c99546a081592c30750c8",
    "nacd": "36e715380f4f8fa121b479ac0f94e346a1519318",
    "sapd": "5426e012a9973069df54d7146237cf4af3763d59",
}
VERIFIED_LAUNCHD_CDHASH = "960466da2b45f36613cb22bcb821979cf53c5e2a"
DAEMONS = {
    "org.unixnu.anisetted": "org.unixnu.anisetted.plist",
    "org.unixnu.nacd": "org.unixnu.nacd.plist",
    "org.unixnu.sapd": "org.unixnu.sapd.plist",
}
AUTH_FILES = {
    "compat": "lib/libunixnu_apple_auth_store.dylib",
    "anisetted": "bin/unixnu-anisetted",
    "nacd": "bin/unixnu-nacd",
    "sapd": "bin/unixnu-sapd",
}
EXPECTED_NEW = {
    "lib/libunixnu_apple_auth_store.dylib",
    "bin/unixnu-anisetted",
    "bin/unixnu-nacd",
    "bin/unixnu-sapd",
    "bin/unixnu-fp-engines/libCoreFP.so",
    "bin/unixnu-fp-engines/libstoreapi.so",
    "bin/unixnu-fp-engines/AOSKit_x86_64.zlib",
    "bin/GKCentralCache.momd/VersionInfo.plist",
    "bin/GKCentralCache.momd/GKCentralCache.mom",
    "bin/GKCentralCache.momd/GKCentralCache.omo",
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(8 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def run(*args, capture: bool = False):
    return subprocess.run([str(a) for a in args], check=True, text=True, capture_output=capture)


def addon_entries(unixnu: Path, path: Path):
    spec = importlib.util.spec_from_file_location("addon_add_dir", unixnu / "scripts/addon-add-dir.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return {name: (mode, body) for name, mode, body in mod.read(path)}


def trust_hashes(path: Path):
    data = path.read_bytes()
    count = struct.unpack_from("<I", data, 0)[0]
    offsets = list(struct.unpack_from(f"<{count}I", data, 4)) + [len(data)]
    modules, hashes = [], []
    for i in range(count):
        mod = data[offsets[i]:offsets[i + 1]]
        version, _, entries = struct.unpack_from("<I16sI", mod, 0)
        stride = {0: 20, 1: 22, 2: 24}[version]
        assert len(mod) == 24 + entries * stride, f"corrupt trust module {i}"
        modules.append(mod)
        hashes += [mod[24 + j * stride:44 + j * stride].hex() for j in range(entries)]
    return modules, hashes


def cdhash(path: Path, detached: Path | None = None) -> str:
    opts = ["--detached", str(detached)] if detached else []
    run("codesign", "--verify", "--strict", *opts, path)
    out = run("codesign", "--display", "--verbose=4", *opts, path, capture=True).stderr
    m = re.search(r"^CDHash=([0-9a-f]{40})$", out, re.M)
    if not m:
        raise SystemExit(f"no CDHash for {path}")
    return m.group(1)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--base-addon", required=True, type=Path, help="Base AppSync runtime addon (appsync-addon.bin)")
    p.add_argument("--base-trust", required=True, type=Path, help="Base owner trust bundle (owner-trust.bundle)")
    p.add_argument("--auth-stage", required=True, type=Path, help="AppleAuthStore runtime-stage directory")
    p.add_argument("--unixnu", required=True, type=Path, help="UniXNU repository root (uses scripts/addon-add-dir.py and trust-append-module.py)")
    p.add_argument("--out-dir", default=Path("auth-runtime"), type=Path, help="Output directory (default: ./auth-runtime)")
    p.add_argument("--require-verified-cdhashes", action="store_true",
                   help="Fail unless the four AppleAuthStore CDHashes match the verified 4 KiB build.")
    p.add_argument("--no-daemon-logs", action="store_true",
                   help="Do not add StandardOutPath/StandardErrorPath to the three daemon jobs.")
    args = p.parse_args()

    base_addon, base_trust = args.base_addon.resolve(), args.base_trust.resolve()
    auth_stage, unixnu = args.auth_stage.resolve(), args.unixnu.resolve()
    out_dir = args.out_dir.resolve()
    for f in (base_addon, base_trust):
        if not f.is_file():
            raise SystemExit(f"missing input: {f}")
    for rel in list(AUTH_FILES.values()):
        if not (auth_stage / rel).is_file():
            raise SystemExit(f"missing auth-stage file: {auth_stage / rel}")
    for filename in DAEMONS.values():
        if not (auth_stage / "daemons" / filename).is_file():
            raise SystemExit(f"missing auth-stage file: {auth_stage / 'daemons' / filename}")
    for rel in ("bin/unixnu-fp-engines/libCoreFP.so", "bin/unixnu-fp-engines/libstoreapi.so",
                "bin/unixnu-fp-engines/AOSKit_x86_64.zlib",
                "bin/GKCentralCache.momd/VersionInfo.plist", "bin/GKCentralCache.momd/GKCentralCache.mom",
                "bin/GKCentralCache.momd/GKCentralCache.omo"):
        if not (auth_stage / rel).is_file():
            raise SystemExit(f"missing auth-stage file: {auth_stage / rel}")
    for helper in ("scripts/addon-add-dir.py", "scripts/trust-append-module.py"):
        if not (unixnu / helper).is_file():
            raise SystemExit(f"missing UniXNU helper: {unixnu / helper}")

    actual_cdhashes = {name: cdhash(auth_stage / rel) for name, rel in AUTH_FILES.items()}
    verified_match = actual_cdhashes == VERIFIED_AUTH_CDHASHES
    print("AppleAuthStore CDHashes:")
    for k in sorted(actual_cdhashes):
        mark = "MATCH" if actual_cdhashes[k] == VERIFIED_AUTH_CDHASHES[k] else "DIFF"
        print(f"  {k:10s} {actual_cdhashes[k]}  [{mark} verified]")
    if args.require_verified_cdhashes and not verified_match:
        raise SystemExit("REFUSED: AppleAuthStore CDHashes differ from the verified build; "
                         "use branch opd2515-phase2 @ 808f303 with --pagesize 4096.")

    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    work = out_dir / "stage-addon"
    (work / "lib").mkdir(parents=True)
    (work / "bin").mkdir(parents=True)
    (work / "xpc").mkdir(parents=True)

    base_addon_sha, base_trust_sha = sha256(base_addon), sha256(base_trust)
    print(f"base addon sha256: {base_addon_sha}")
    print(f"base trust sha256: {base_trust_sha}")
    base_entries = addon_entries(unixnu, base_addon)
    if "xpc/launchd.plist" not in base_entries or "xpc/launchd.plist.sig" not in base_entries:
        raise SystemExit("base addon has no xpc/launchd.plist(.sig); build the upstream runtime first")
    old_launchd_count = len(plistlib.loads(base_entries["xpc/launchd.plist"][1])["LaunchDaemons"])
    print(f"base launchd jobs: {old_launchd_count}")

    # 1. Launchd cache: preserve every base job and append the three AppleAuthStore jobs.
    merged = plistlib.loads(base_entries["xpc/launchd.plist"][1])
    jobs = merged["LaunchDaemons"]
    for label, filename in DAEMONS.items():
        job = plistlib.loads((auth_stage / "daemons" / filename).read_bytes())
        if job.get("Label") != label:
            raise SystemExit(f"{filename}: Label {job.get('Label')!r} != {label!r}")
        key = f"/System/Library/LaunchDaemons/{label}.plist"
        if key in jobs:
            raise SystemExit(f"base launchd cache already contains {key}")
        job = dict(job)
        if not args.no_daemon_logs:
            job["StandardOutPath"] = f"/private/var/tmp/{label.split('.')[-1]}.log"
            job["StandardErrorPath"] = f"/private/var/tmp/{label.split('.')[-1]}.log"
        jobs[key] = job
    new_plist = work / "xpc/launchd.plist"
    new_sig = work / "xpc/launchd.plist.sig"
    new_plist.write_bytes(plistlib.dumps(merged, fmt=plistlib.FMT_XML, sort_keys=False))
    run("plutil", "-convert", "binary1", new_plist)
    if plistlib.loads(new_plist.read_bytes()) != merged:
        raise SystemExit("launchd plist round-trip mismatch")
    run("codesign", "--force", "--sign", "-", "--pagesize", "4096",
        "--digest-algorithm", "sha256", "--identifier", "org.unixnu.wifi.launchd-cache",
        "--detached", new_sig, new_plist)
    plist_cdhash = cdhash(new_plist, new_sig)
    print(f"launchd total jobs={len(jobs)} (base {old_launchd_count} + 3) cdhash={plist_cdhash}")
    (out_dir / "launchd").mkdir()
    shutil.copy2(new_plist, out_dir / "launchd/launchd.plist")
    shutil.copy2(new_sig, out_dir / "launchd/launchd.plist.sig")

    # 2. Overlay AppleAuthStore lib/bin into the addon.
    shutil.copy2(auth_stage / "lib/libunixnu_apple_auth_store.dylib",
                 work / "lib/libunixnu_apple_auth_store.dylib")
    for name in ("unixnu-anisetted", "unixnu-nacd", "unixnu-sapd"):
        shutil.copy2(auth_stage / "bin" / name, work / "bin" / name)
    shutil.copytree(auth_stage / "bin/unixnu-fp-engines", work / "bin/unixnu-fp-engines")
    shutil.copytree(auth_stage / "bin/GKCentralCache.momd", work / "bin/GKCentralCache.momd")
    for f in work.rglob("*"):
        if f.is_file():
            f.chmod(0o755 if f.name in AUTH_FILES.values() or f.name in (
                "libunixnu_apple_auth_store.dylib", "unixnu-anisetted", "unixnu-nacd", "unixnu-sapd") else 0o644)

    out_addon = out_dir / "appsync-addon.bin"
    run(sys.executable, unixnu / "scripts/addon-add-dir.py", base_addon, out_addon,
        "lib", work / "lib", "bin", work / "bin", "xpc", work / "xpc")
    entries = addon_entries(unixnu, out_addon)
    changed = [n for n, (m, b) in base_entries.items()
               if n not in ("xpc/launchd.plist", "xpc/launchd.plist.sig") and entries.get(n) != (m, b)]
    if changed:
        raise SystemExit(f"base addon entries changed unexpectedly: {changed}")
    missing = sorted(EXPECTED_NEW - set(entries))
    if missing:
        raise SystemExit(f"merged addon is missing expected files: {missing}")
    if len(entries) != len(base_entries) + len(EXPECTED_NEW):
        raise SystemExit(f"unexpected addon entry count: {len(entries)} vs base {len(base_entries)} + {len(EXPECTED_NEW)}")
    print(f"addon files={len(entries)} (base {len(base_entries)} + {len(EXPECTED_NEW)} new)")

    # 3. Owner trust: append one v2 module with the new CDHashes.
    needed = sorted(set(actual_cdhashes.values()) | {plist_cdhash})
    old_modules, known = trust_hashes(base_trust)
    missing_hashes = [h for h in needed if h not in known]
    out_trust = out_dir / "appsync-owner-trust.bundle"
    run(sys.executable, unixnu / "scripts/trust-append-module.py", base_trust, out_trust, *missing_hashes)
    new_modules, new_known = trust_hashes(out_trust)
    if new_modules[:len(old_modules)] != old_modules:
        raise SystemExit("old owner-trust modules changed unexpectedly")
    if not set(missing_hashes) <= set(new_known):
        raise SystemExit("appended trust hashes missing from output")
    if len(new_modules) != len(old_modules) + 1:
        raise SystemExit(f"unexpected trust module count: {len(new_modules)} vs {len(old_modules)} + 1")
    print(f"trust modules={len(old_modules)} -> {len(new_modules)}; appended hashes={missing_hashes}")

    meta = {
        "built_at": dt.datetime.now().astimezone().isoformat(),
        "base_addon_sha256": base_addon_sha,
        "base_trust_sha256": base_trust_sha,
        "addon_sha256": sha256(out_addon),
        "addon_bytes": out_addon.stat().st_size,
        "addon_files": len(entries),
        "launchd_jobs": len(jobs),
        "launchd_plist_cdhash": plist_cdhash,
        "trust_sha256": sha256(out_trust),
        "trust_modules": len(new_modules),
        "trust_module_hashes_total": len(new_known),
        "auth_cdhashes": {**actual_cdhashes, "launchd_plist": plist_cdhash},
        "verified_auth_cdhashes_match": verified_match,
        "verified_launchd_cdhash_match": plist_cdhash == VERIFIED_LAUNCHD_CDHASH,
    }
    (out_dir / "build_auth_runtime.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
