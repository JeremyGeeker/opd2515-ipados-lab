# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""WSL2 request creation, private dispatch and result retrieval for OPD2515."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess as sp
import tempfile
import time
import uuid

from .client import check_blank_header, validate_device, validate_next
from .common import (FW, INPUT, SCHEMA, ROOT, check_profile, digest, installer as inst,
                     release_digest, require, unpack, verify_delivery, zip_files)


def profile_for(dev, data_gib=None):
    require(dev["device_ok"] and dev["root"] and dev["bootloader_unlocked"] and
            dev["p16_ok"] and dev["sector_size"] == inst.SECTOR, "Check OPD2515, root and p16")
    require((dev.get("battery_level") or 0) >= 50, "Charge to 50% or more")
    upgrade = dev["p17_exists"]
    if upgrade:
        require(dev["p17_ok"] and dev["p17"]["size_bytes"] == inst.P17_BYTES,
                "Only standard 512 MiB unixnu_esp is supported")
    sku, size = dev["storage"]["sku"], dev["p16"]["size_bytes"]
    count = inst.pick_data_gib(sku, size, upgrade, data_gib)
    inst.validate_data_gib(count, sku, size, upgrade)
    guid = dev["p16"]["unique_guid"].upper()
    require(str(uuid.UUID(guid)).upper() == guid and uuid.UUID(guid).int, "Invalid p16 GUID")
    p = dict(flow="upgrade" if upgrade else "first-time", data_gib=count, sku=sku,
             shngroot_present=dev["shngroot_present"], request_id=secrets.token_hex(16))
    check_profile(p)
    binding = dict(request_id=p["request_id"], p16_guid_sha256=hashlib.sha256(guid.encode()).hexdigest())
    validate_device(dev, p, binding, None)
    return p, binding


def keypair(path):
    sp.run(["age-keygen", "-o", path], check=True, stderr=sp.DEVNULL)
    return sp.check_output(["age-keygen", "-y", path], text=True).strip()


def make_request(job, fw, profile, binding):
    check_profile(profile)
    recipient = keypair(job / "input.key")
    local = keypair(job / "result.key")
    with tempfile.TemporaryDirectory(dir=job) as d:
        base = Path(d)
        root = base / "request"
        for name in FW:
            src, target = fw / name, root / name
            require(src.is_file() and not src.is_symlink() and not src.parent.is_symlink() and
                    0 < src.stat().st_size <= 32 * 1024**2, "Missing or invalid firmware " + name)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, target)
        data = {"schema": SCHEMA, "profile": profile, "recipient": local,
                "files": {n: digest(root / n) for n in sorted(FW)}}
        (root / "request.json").write_text(json.dumps(data))
        archive = base / "request.zip"
        zip_files(root, archive, INPUT)
        sp.run(["age", "-r", recipient, "-o", job / "request.age", archive], check=True)
    (job / "binding.json").write_text(json.dumps(binding))


def collect(args):
    job = args.job.resolve()
    require(not job.is_relative_to(ROOT), "Keep private data outside the checkout")
    require(not args.job.is_symlink() and not job.exists(), "Use a new job path")
    with tempfile.TemporaryDirectory(dir=job.parent) as d:
        opts = inst.build_parser().parse_args(["prepare", "--work", d + "/work",
                                               "--state-dir", d + "/state"])
        opts.serial, opts.flasher_dir = args.serial, args.flasher_dir
        ctx = inst.Context(opts)
        ctx.ensure_flasher()
        ctx.run_text("bootstrap", ["git", "-C", str(ctx.flasher_dir), "diff", "--exit-code",
                                   "--quiet", "HEAD", "--", inst.FLASHER_SCRIPT_DIR])
        ctx.args.serial = sp.check_output(inst._adb_p17(ctx) + ["get-serialno"],
                                          text=True, timeout=15).strip()
        require(ctx.serial and ctx.serial != "unknown" and not any(c.isspace() for c in ctx.serial),
                "Require one authorized tablet")
        dev = ctx.probe_device()
        ctx.check_device_gate(dev)
        profile, binding = profile_for(dev, args.data_gib)
        if not profile["shngroot_present"]:
            check_blank_header(ctx)
        folder = Path(d) / "fw"
        command = [ctx.python(), str(ctx.flasher_scripts / "extract_vendor_fw.py"),
                   "--out", str(folder), "--mode", "build", "--json"]
        if ctx.serial:
            command.extend(["--serial", ctx.serial])
        rc, report = ctx.run_json("prepare", command, timeout=600)
        require(rc == 0 and report["ok"], "Firmware extraction failed")
        after = ctx.probe_device()
        ctx.check_device_gate(after)
        current, bound = profile_for(after, args.data_gib)
        require(bound["p16_guid_sha256"] == binding["p16_guid_sha256"] and
                dict(current, request_id=profile["request_id"]) == profile, "Device changed")
        staging = Path(d) / "completed"
        staging.mkdir(mode=0o700)
        make_request(staging, folder, profile, binding)
        staging.rename(job)
        print("Local package ready.", profile["flow"], profile["sku"], profile["data_gib"], "GiB")


def gh(*args, data=None):
    return sp.check_output(["gh", *args], input=data, text=True).strip()


def private_repo(repo, check_commit):
    require(re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo), "Use owner/repository")
    user = gh("api", "user", "--jq", ".login")
    info = json.loads(gh("api", "repos/" + repo))
    require(info["private"] is True and info["visibility"] == "private" and not info["fork"]
            and info["owner"]["login"] == user and info["owner"]["type"] == "User"
            and info["full_name"].lower() == repo.lower() and info["default_branch"] == "main",
            "Use your own independent PRIVATE repository with main as default")
    if check_commit:
        # Fail before sending a request when using a pre-r3 or unpacked tree.
        release_digest()
        others = gh("api", "--paginate", f"repos/{repo}/collaborators", "--jq", ".[].login")
        require(not set(others.splitlines()) - {user}, "Use a private repo without collaborators")
        require(not sp.check_output(["git", "status", "--porcelain"], cwd=ROOT).strip(),
                "Use a clean checkout")
        head = sp.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        require(gh("api", f"repos/{repo}/commits/main", "--jq", ".sha") == head,
                "Private main and local source do not match")
        require(json.loads(gh("api", f"repos/{repo}/actions/permissions"))["enabled"],
                "Enable Actions in your private repository")


def request_id(job):
    rid = json.loads((job / "binding.json").read_bytes())["request_id"]
    require(re.fullmatch("[0-9a-f]{32}", rid), "Bad local request ID")
    return rid


def submit(args):
    job, repo = args.job, args.repo
    rid = request_id(job)
    require(args.accept_cloud, "Review the data transfer and billing notice. Pass --accept-cloud to send.")
    private_repo(repo, True)
    asset, key = job / "request.age", job / "input.key"
    require(asset.is_file() and not asset.is_symlink() and asset.stat().st_size <= 65 * 1024**2
            and key.is_file() and not key.is_symlink() and key.stat().st_size < 4096,
            "Missing encrypted input or private key")
    with asset.open("rb") as f:
        require(f.readline(32) == b"age-encryption.org/v1\n", "Expected encrypted input")
    lines = [line for line in key.read_text().splitlines() if not line.startswith("#")]
    require(len(lines) == 1 and re.fullmatch(r"AGE-SECRET-KEY-(?:PQ-)?1[A-Z0-9]{58}", lines[0]),
            "Invalid input identity")
    secret = "OPD_INPUT_" + rid.upper()
    tag = "input-" + rid
    gh("secret", "set", secret, "--repo", repo, data=lines[0])
    gh("release", "create", tag, "--repo", repo, "--target", "main", "--prerelease",
       "--title", "Personal build input", "--notes", "Encrypted input. Keep private.", str(asset))
    private_repo(repo, True)
    gh("workflow", "run", "personal-build.yml", "--repo", repo, "--ref", "main",
       "-f", "request_id=" + rid, "-f", "input_sha256=" + digest(asset))
    print(f"https://github.com/{repo}/actions/workflows/personal-build.yml")
    print("Request", rid)


def receive(args):
    rid = request_id(args.job)
    private_repo(args.repo, False)
    require(args.run > 0, "Use the successful Actions run number from the run URL")
    run = json.loads(gh("api", f"repos/{args.repo}/actions/runs/{args.run}"))
    head = sp.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    require(run["event"] == "workflow_dispatch" and run["conclusion"] == "success" and
            run["head_sha"] == head and run["path"] == ".github/workflows/personal-build.yml",
            "Run did not pass or differs from local checkout")
    dest = args.job / "delivery"
    require(not dest.exists() and not dest.is_symlink(), "Delivery already exists")
    with tempfile.TemporaryDirectory(dir=args.job) as d:
        gh("run", "download", str(args.run), "--repo", args.repo, "-n", "opd-" + rid, "-D", d)
        encrypted = Path(d) / "delivery.age"
        require(encrypted.is_file() and not encrypted.is_symlink(), "Missing encrypted delivery")
        archive = Path(d) / "result.zip"
        sp.run(["age", "-d", "-i", args.job / "result.key", "-o", archive, encrypted], check=True)
        staged = Path(d) / "verified"
        unpack(archive, staged, request=False)
        profile = verify_delivery(staged)
        require(profile["request_id"] == rid, "Request ID mismatch")
        validate_next(staged / "esp-update")
        staged.rename(dest)
    print("Verified", profile["flow"], profile["sku"], "No device writes.")
    print("Remove the dedicated secret OPD_INPUT_" + rid.upper(), "and private input release input-" + rid)


def direct_build(args):
    """Collect, start one private run, wait, and download. Never call the writer."""
    require(args.accept_cloud, "Review the data transfer and billing notice before --accept-cloud")
    private_repo(args.repo, True)
    collect(args)
    submit(args)
    rid = request_id(args.job)
    endpoint = f"repos/{args.repo}/actions/workflows/personal-build.yml/runs"
    for _ in range(30):
        page = json.loads(gh("api", endpoint + "?event=workflow_dispatch&branch=main"))
        matches = [run for run in page["workflow_runs"]
                   if run["display_title"] == "Personal build " + rid]
        if matches:
            require(len(matches) == 1, "Multiple runs. Check Actions and use receive")
            break
        time.sleep(5)
    else:
        raise ValueError("No matching run found. Check Actions and use receive. Do not resubmit")
    args.run = int(matches[0]["id"])
    print(f"https://github.com/{args.repo}/actions/runs/{args.run}", flush=True)
    print("Waiting for your package. Interrupting this client does not cancel the cloud job.", flush=True)
    previous = None
    for _ in range(960):
        run = json.loads(gh("api", f"repos/{args.repo}/actions/runs/{args.run}"))
        if run["status"] != previous:
            previous = run["status"]
            print(previous, flush=True)
        if previous == "completed":
            require(run["conclusion"] == "success", "Check Actions for the failing stage")
            receive(args)
            return
        time.sleep(30)
    raise ValueError("Still waiting. Check Actions and use receive. Do not resubmit")


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(required=True)
    for cmd, func in (("build", direct_build), ("prepare", collect),
                      ("submit", submit), ("receive", receive)):
        sub = subs.add_parser(cmd)
        sub.set_defaults(func=func)
        sub.add_argument("--job", required=True, type=Path)
        if cmd in ("prepare", "build"):
            sub.add_argument("--data-gib", type=int, choices=[64, 96, 128, 306])
            sub.add_argument("--flasher-dir")
            sub.add_argument("--serial")
        if cmd != "prepare":
            sub.add_argument("--repo", required=True)
        if cmd in ("submit", "build"):
            sub.add_argument("--accept-cloud", action="store_true")
        if cmd == "receive":
            sub.add_argument("--run", required=True, type=int)
    args = parser.parse_args()
    try:
        args.func(args)
    except (ValueError, OSError, KeyError, TypeError, sp.SubprocessError, inst.OpdError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
