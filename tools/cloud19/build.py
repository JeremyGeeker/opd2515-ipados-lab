# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""Private, build-only half of the OPD2515 installer. No device is attached."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tomllib

from .common import (ARCHIVE, FW, HEADERS, INPUT, ROOT, SCHEMA, check_profile, digest,
                     exact_files, expected, installer as inst, release_digest, require,
                     seal_delivery, unpack, zip_files)

SOURCE = "https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/download/v0.1.6.3/"
IPSW = ("https://updates.cdn-apple.com/2026FallFCS/6074e110-d48d-40c2-b0e8-b611520941a3/"
        "iPad17,1,iPad17,2,iPad17,3,iPad17,4_27.0.1_24A446_Restore.ipsw")
TARGET = "ipados-27.0.1-24A446"


def read_request(job, rid):
    src = job / "firmware"
    unpack(job / "request.zip", src, request=True)
    exact_files(src, INPUT)
    manifest = src / "request.json"
    require(manifest.stat().st_size < 16384, "Request metadata too large")
    data = json.loads(manifest.read_bytes())
    require(set(data) == {"schema", "recipient", "files", "profile"} and data["schema"] == SCHEMA,
            "Bad request schema")
    profile = data["profile"]
    check_profile(profile)
    require(profile["request_id"] == rid, "Wrong dispatch")
    require(data["files"] == {n: digest(src/n) for n in FW}, "Bad firmware digest")
    recipient = data["recipient"]
    # Only one native age recipient. No plugins, paths, or command line options.
    require(isinstance(recipient, str) and re.fullmatch(
        r"age1(?:[a-z0-9]{58}|pq1[a-z0-9]{1952})", recipient), "Expected an age recipient")
    return profile, recipient


def release(job):
    # The locally extracted public archive contains its own verified sources,
    # never a digest of itself. Actions always require the checkout's pin.
    if (ROOT / "manifest.json").is_file():
        require(not (ROOT / ".git").exists() and os.environ.get("GITHUB_ACTIONS") != "true",
                "Use a clean checkout in Actions")
        return ROOT
    sha256 = release_digest()
    path = job / ARCHIVE
    subprocess.run(["curl", "-q", "-fsSL", "--proto", "=https", "--proto-redir", "=https",
                    "--retry", "3", "-o", path, SOURCE + ARCHIVE], check=True)
    require(digest(path) == sha256, "Unexpected public release")
    with tarfile.open(path) as tar:
        tar.extractall(job, filter="data")
    return job / ARCHIVE.removesuffix(".tar.gz")


class Cloud(inst.Context):
    def python(self):
        return sys.executable

    def probe_device(self, *args, **kwargs):
        raise RuntimeError("Cloud builders cannot access a device")

    def build_env(self, extra=None):
        # Use the exact environment checked by setup-macos. Resolving python3
        # via another symlink outside this venv loses its site-packages.
        env = dict(os.environ)
        for name in ("SDKROOT", "A829_REPO", "MESA_REPO", "AWEME_BUNDLE"):
            env.pop(name, None)
        env.update(UNIXNU_IPSW=IPSW, UNIXNU_IPSW_JOBS="8", PYTHONDONTWRITEBYTECODE="1")
        env.update(extra or {})
        return env


def build_context(job):
    # No local overrides on a hosted Mac. The installer resolves the two
    # fixed Git commits and builds the Aweme plug-in from public sources.
    require(not any(os.environ.get(n) for n in ("A829_REPO", "MESA_REPO", "AWEME_BUNDLE")),
            "Custom sources and plug-ins are not supported in cloud builds")
    args = inst.build_parser().parse_args([
        "package", "--work", str(job / "board"), "--state-dir", str(job / "state"),
        "--release-dir", str(release(job)), "--clang-bin", os.environ["CLANG_BIN"]])
    return Cloud(args)


def compile_kits(job, profile, progress):
    progress("release")
    ctx = build_context(job)
    progress("bootstrap")
    inst.stage_bootstrap(ctx)
    unixnu = ctx.work / "work/UniXNU"
    config = unixnu / "profiles/os" / TARGET / "profile.toml"
    require(tomllib.loads(config.read_text())["ipsw"]["url"] == IPSW, "Different system image")
    flow, size = profile["flow"], profile["data_gib"]
    ctx.state.update(flow=flow, data_gib=size, device=profile, ipsw=IPSW)
    ctx.save()
    progress("prepare")
    inst.prepare_sources(ctx, job / "firmware", IPSW, size, flow, profile["sku"])
    progress("runtime")
    inst.stage_runtime(ctx)
    output = job / "delivery"
    output.mkdir()
    if flow == "first-time":
        progress("baseline")
        inst.stage_baseline(ctx, defer_shngroot=True)
        shutil.copytree(ctx.first_time_kit, output / "first-time-kit")
        if not profile["shngroot_present"]:
            vroot = (unixnu / "out/opd2515" / TARGET /
                     "opd2515_ipados27/tree/build/verified-root-24A446")
            for name in HEADERS:
                header = vroot / Path(name).relative_to("vroot")
                require(header.stat().st_size == 544, "Unexpected system header")
                (output / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(header, output / name)
    for stage in (inst.stage_patches, inst.stage_build, inst.stage_auth, inst.stage_package):
        progress(stage.__name__.removeprefix("stage_"))
        stage(ctx)
    progress("verify")
    require(inst.verify_artifacts(ctx)["ok"], "Local artifact validation failed")
    shutil.copytree(ctx.esp_update_dir, output / "esp-update")


def package(job, rid, progress):
    progress("input")
    profile, recipient = read_request(job, rid)
    compile_kits(job, profile, progress)
    progress("delivery")
    root = job / "delivery"
    seal_delivery(root, profile)
    archive = job / "output.zip"
    zip_files(root, archive, expected(profile) | {"delivery.json"})
    subprocess.run(["age", "-r", recipient, "-o", job / "delivery.age", archive], check=True)


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--job", type=Path, required=True)
    parser.add_argument("--id", required=True)
    args = parser.parse_args()
    job = args.job.resolve()
    # Only the fixed stage names leave this job. Never publish raw subprocess logs.
    with (job / "stage").open("x") as status:
        def progress(label):
            print(label, file=status, flush=True)
        package(job, args.id, progress)


if __name__ == "__main__":
    main()
