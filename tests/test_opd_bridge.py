# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""Offline tests for the OPD2515 v0.1.6 Mac bridge (opd_bridge.py).

Everything here is host-only and device-free: temporary state/package
directories, synthetic ``esp-update`` files, openssl-generated P-256 keys, a
real HTTP server bound to ``127.0.0.1:0``, plus fake ``adb`` and fake installer
executables.  No test touches a real iPad, runs real adb writes, writes p17,
or invokes the real one-click installer.

The ECDSA checks include an independent pure-Python P-256 verifier (r/s DER +
uncompressed X9.63 point) so the feed signature/raw-key format is validated
the same way the iPadOS app validates it, in addition to ``openssl dgst``.
"""
from __future__ import annotations

import base64
import contextlib
import copy
import fcntl
import getpass
import hashlib
import http.client
import importlib.util
import io
import json
import os
import queue
import re
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills" / "opd2515-ipados27-install" / "scripts" / "opd_bridge.py"
ENGINE_SCRIPT = ROOT / "skills" / "opd2515-ipados27-install" / "scripts" / "opd2515_oneclick_install.py"


def _load_bridge():
    spec = importlib.util.spec_from_file_location("opd_bridge_under_test", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


b = _load_bridge()

REQUIRED_FILES = [
    "kernel-next.macho",
    "kernel-next.macho.adt",
    "kernel-next.macho.gpuaddon",
    "kernel-next.macho.trustcache",
    "kernel-next.macho.vroot",
    "unixnu.toml",
]
APP_BUNDLE = "org.unixnu.opdupdate"
DEFAULT_BUILD_ID = "a37fbc5a-wakeindex02"
PKG_TIME = "2026-12-31T00:30:00+08:00"
INSTALL_TIME = "2026-12-31T00:40:00+08:00"
OLD_P17_HASH = "a" * 64
NEW_P17_HASH = "c" * 64
BACKUP_HASH = "d" * 64


# ---------------------------------------------------------------------------
# Independent pure-Python P-256 ECDSA verification (app-side semantics)
# ---------------------------------------------------------------------------

P256_P = 0xFFFFFFFF00000001000000000000000000000000FFFFFFFFFFFFFFFFFFFFFFFF
P256_A = P256_P - 3
P256_B = 0x5AC635D8AA3A93E7B3EBBD55769886BC651D06B0CC53B0F63BCE3C3E27D2604B
P256_N = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
P256_G = (
    0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296,
    0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5,
)


def _point_add(p, q):
    if p is None:
        return q
    if q is None:
        return p
    x1, y1 = p
    x2, y2 = q
    if x1 == x2 and (y1 + y2) % P256_P == 0:
        return None
    if p == q:
        lam = (3 * x1 * x1 + P256_A) * pow(2 * y1, -1, P256_P) % P256_P
    else:
        lam = (y2 - y1) * pow((x2 - x1) % P256_P, -1, P256_P) % P256_P
    x3 = (lam * lam - x1 - x2) % P256_P
    y3 = (lam * (x1 - x3) - y1) % P256_P
    return (x3, y3)


def _point_mul(k, point):
    result = None
    addend = point
    while k:
        if k & 1:
            result = _point_add(result, addend)
        addend = _point_add(addend, addend)
        k >>= 1
    return result


def _parse_der_tlv(data: bytes, pos: int):
    if pos >= len(data):
        raise ValueError("truncated DER")
    tag = data[pos]
    pos += 1
    if pos >= len(data):
        raise ValueError("truncated DER length")
    first = data[pos]
    pos += 1
    if first & 0x80:
        n = first & 0x7F
        if n == 0 or n > 4 or pos + n > len(data):
            raise ValueError("bad DER length")
        length = int.from_bytes(data[pos:pos + n], "big")
        pos += n
    else:
        length = first
    end = pos + length
    if end > len(data):
        raise ValueError("truncated DER value")
    return tag, data[pos:end], end


def parse_der_ecdsa_signature(sig: bytes) -> tuple[int, int]:
    tag, seq, end = _parse_der_tlv(sig, 0)
    if tag != 0x30 or end != len(sig):
        raise ValueError("signature is not one SEQUENCE")
    tag, r_bytes, pos = _parse_der_tlv(seq, 0)
    if tag != 0x02:
        raise ValueError("missing r INTEGER")
    tag2, s_bytes, pos2 = _parse_der_tlv(seq, pos)
    if tag2 != 0x02 or pos2 != len(seq):
        raise ValueError("missing s INTEGER")
    for raw in (r_bytes, s_bytes):
        if not raw or raw[0] & 0x80:
            raise ValueError("negative/empty INTEGER")
    r = int.from_bytes(r_bytes, "big")
    s = int.from_bytes(s_bytes, "big")
    return r, s


def verify_ecdsa_p256_raw(raw_public_key: bytes, payload: bytes, signature: bytes) -> bool:
    """Verify DER ECDSA-SHA256 over exact payload bytes with raw X9.63 key."""

    try:
        if len(raw_public_key) != 65 or raw_public_key[0] != 0x04:
            return False
        x = int.from_bytes(raw_public_key[1:33], "big")
        y = int.from_bytes(raw_public_key[33:65], "big")
        if (y * y - (x * x * x + P256_A * x + P256_B)) % P256_P != 0:
            return False
        r, s = parse_der_ecdsa_signature(signature)
        if not (1 <= r < P256_N and 1 <= s < P256_N):
            return False
        z = int.from_bytes(hashlib.sha256(payload).digest(), "big")
        w = pow(s, -1, P256_N)
        u1 = (z * w) % P256_N
        u2 = (r * w) % P256_N
        point = _point_add(_point_mul(u1, P256_G), _point_mul(u2, (x, y)))
        if point is None:
            return False
        return (point[0] % P256_N) == r
    except (ValueError, ZeroDivisionError):
        return False


def assert_wrapper_signature(wrapper: dict) -> tuple[dict, bytes, bytes]:
    """Validate the signed feed wrapper exactly like the app must; return (payload, payload_bytes, raw)."""

    assert set(wrapper) >= {"schema", "alg", "key_id", "public_key", "payload", "signature"}, sorted(wrapper)
    assert wrapper["schema"] == 1
    assert wrapper["alg"] == "ecdsa-p256-sha256-der"
    raw = base64.b64decode(wrapper["public_key"], validate=True)
    assert len(raw) == 65 and raw[0] == 0x04, "raw public key must be 65-byte uncompressed X9.63"
    key_id = hashlib.sha256(raw).hexdigest()[:16]
    assert wrapper["key_id"] == key_id, (wrapper["key_id"], key_id)
    payload_bytes = base64.b64decode(wrapper["payload"], validate=True)
    signature = base64.b64decode(wrapper["signature"], validate=True)
    assert verify_ecdsa_p256_raw(raw, payload_bytes, signature), "raw-key ECDSA verification failed"
    payload = json.loads(payload_bytes.decode("utf-8"))
    assert isinstance(payload, dict)
    return payload, payload_bytes, raw


def openssl_verify_raw(raw: bytes, payload: bytes, signature: bytes) -> bool:
    """Independent openssl check: rebuild SPKI from the raw 65-byte point."""

    der = bytes.fromhex("3059301306072a8648ce3d020106082a8648ce3d030107034200") + raw
    b64 = base64.b64encode(der).decode("ascii")
    pem = "-----BEGIN PUBLIC KEY-----\n" + "\n".join(b64[i:i + 64] for i in range(0, len(b64), 64))
    pem += "\n-----END PUBLIC KEY-----\n"
    with tempfile.TemporaryDirectory() as td:
        p = Path(td)
        (p / "pub.pem").write_text(pem, encoding="ascii")
        (p / "payload").write_bytes(payload)
        (p / "sig").write_bytes(signature)
        proc = subprocess.run(
            ["openssl", "dgst", "-sha256", "-verify", str(p / "pub.pem"),
             "-signature", str(p / "sig"), str(p / "payload")],
            capture_output=True, text=True, timeout=30,
        )
        return proc.returncode == 0


# ---------------------------------------------------------------------------
# Fixture helpers: synthetic six-file package, state.json, fake adb/installer
# ---------------------------------------------------------------------------


def package_file_bytes(name: str) -> bytes:
    base = {
        "kernel-next.macho": b"KERNEL-NEXT-" + bytes(range(200)) * 2,
        "kernel-next.macho.adt": b"ADT-NEXT-" + bytes(range(120)),
        "kernel-next.macho.gpuaddon": b"GPUADDON-" + bytes(range(80)),
        "kernel-next.macho.trustcache": b"TRUSTCACHE-" + bytes(range(48)),
        "kernel-next.macho.vroot": b"VROOT-" + bytes(range(24)),
        "unixnu.toml": b'version = 1\n\n[boot]\ndefault = "ipados-next"\n',
    }
    return base[name]


def write_package(esp: Path, *, files: dict[str, bytes] | None = None) -> dict:
    files = dict(files or {name: package_file_bytes(name) for name in REQUIRED_FILES})
    esp.mkdir(parents=True, exist_ok=True)
    sums = []
    meta = {}
    for name in REQUIRED_FILES:
        blob = files[name]
        (esp / name).write_bytes(blob)
        digest = hashlib.sha256(blob).hexdigest()
        sums.append(f"{digest}  {name}")
        meta[name] = {"bytes": len(blob), "sha256": digest}
    sums_path = esp / "SHA256SUMS.txt"
    sums_path.write_text("\n".join(sums) + "\n", encoding="utf-8")
    meta["SHA256SUMS.txt"] = {
        "bytes": sums_path.stat().st_size,
        "sha256": hashlib.sha256(sums_path.read_bytes()).hexdigest(),
    }
    return meta


def make_install_stage(
    *,
    completed_at: str = INSTALL_TIME,
    p17_hash: str | None = OLD_P17_HASH,
    status: str = "done",
    mode: str = "next-upgrade",
    backup_path: str = "/Users/someone/secret/backups/p17-before.img",
    report_files: list[dict] | None = None,
) -> dict:
    install: dict = {
        "status": status,
        "mode": mode,
        "completed_at": completed_at,
        "backup": {"path": backup_path, "bytes": 536870912, "sha256": "b" * 64},
        "report": {
            "slot": "next",
            "cold_verified_files": 6,
            "files": report_files if report_files is not None else [],
        },
    }
    if p17_hash is not None:
        install["p17_after_full_sha256"] = p17_hash
    return install


def make_fixture(
    root: Path,
    *,
    flow: str = "upgrade",
    first_boot_done: bool = False,
    install: dict | None = None,
    applied: bool = False,
    install_completed_at: str = INSTALL_TIME,
    package_completed_at: str = PKG_TIME,
    release_version: str | None = "0.1.6",
    build_id: str | None = DEFAULT_BUILD_ID,
    with_env: bool = False,
    with_release: bool = True,
    state_overrides: dict | None = None,
    package_overrides: dict | None = None,
):
    """Create a temp root with state/, work/, esp-update/ and optional env."""

    root = Path(root).resolve()
    state_dir = root / "state"
    work = root / "work"
    esp = state_dir / "esp-update"
    state_dir.mkdir(parents=True, exist_ok=True)
    work.mkdir(parents=True, exist_ok=True)
    meta = write_package(esp)
    stages: dict = {
        "build": {"status": "done"},
        "auth": {"status": "done"},
        "package": {
            "status": "done",
            "completed_at": package_completed_at,
            "esp_update": str(esp),
            "files": meta,
        },
    }
    if applied:
        report_files = [
            {"name": "/host/secret/report/" + name, "bytes": meta[name]["bytes"], "sha256": meta[name]["sha256"]}
            for name in REQUIRED_FILES
        ]
        stages["install"] = make_install_stage(
            completed_at=install_completed_at,
            p17_hash=OLD_P17_HASH,
            report_files=report_files,
        )
    elif install is not None:
        stages["install"] = copy.deepcopy(install)

    flasher_sha = None
    release_dir = None
    if with_env:
        flasher = root / "flasher"
        scripts = flasher / b.FLASHER_SCRIPT_DIR
        scripts.mkdir(parents=True, exist_ok=True)
        apply_script = scripts / "apply_build50_patches.py"
        apply_script.write_text("# fake pinned flasher script (test fixture)\n", encoding="utf-8")
        (scripts / "preflight_check.py").write_text("# fake preflight\n", encoding="utf-8")
        (scripts / "atomic_upgrade_p17.py").write_text("# fake atomic upgrade\n", encoding="utf-8")
        flasher_sha = hashlib.sha256(apply_script.read_bytes()).hexdigest()
        if with_release:
            release_dir = root / "release"
            (release_dir / "tools").mkdir(parents=True, exist_ok=True)
            (release_dir / "manifest.json").write_text(json.dumps({"version": "0.1.6"}), encoding="utf-8")
            (release_dir / "tools" / "verify_release.py").write_text("# fake verifier\n", encoding="utf-8")
        stages.setdefault("_env", {})
        stages.pop("_env")

    doc: dict = {
        "schema": 1,
        "skill": "opd2515-ipados27-install",
        "skill_version": "0.1.6",
        "work": str(work),
        "state_dir": str(state_dir),
        "flow": flow,
        "first_boot_done": first_boot_done,
        "stages": stages,
    }
    if release_version is not None:
        doc["release_version"] = release_version
    if build_id is not None:
        doc["build_id"] = build_id
    if with_env:
        doc["flasher_dir"] = str(flasher)
        if release_dir is not None:
            doc["release_dir"] = str(release_dir)
    if state_overrides:
        doc.update(state_overrides)
    if package_overrides:
        doc["stages"]["package"].update(package_overrides)
    state_path = state_dir / "state.json"
    state_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    files = sorted(
        (
            b.PackageFile(
                name=name,
                bytes=meta[name]["bytes"],
                sha256=meta[name]["sha256"],
            )
            for name in REQUIRED_FILES
        ),
        key=lambda f: f.name,
    )
    expected_bundle = b.compute_bundle_sha256("v0.1.6", build_id or "unknown", files)
    return {
        "root": root,
        "state_dir": state_dir,
        "state_path": state_path,
        "work": work,
        "esp": esp,
        "meta": meta,
        "flasher": root / "flasher" if with_env else None,
        "flasher_sha": flasher_sha,
        "release_dir": release_dir,
        "expected_bundle": expected_bundle,
        "release": "v0.1.6",
    }


def rewrite_state(fx: dict, mutate) -> dict:
    doc = json.loads(fx["state_path"].read_text(encoding="utf-8"))
    mutate(doc)
    fx["state_path"].write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return doc


FAKE_ADB_SCRIPT = r'''#!/usr/bin/env python3
import json, sys
from pathlib import Path

here = Path(__file__).resolve().parent
cfg = json.loads((here / "adb-config.json").read_text(encoding="utf-8"))
counter = here / "adb-counter"
DEVICES = cfg.get("devices", [{"serial": "TESTSERIAL", "state": "device"}])
args = sys.argv[1:]


def bump():
    n = int(counter.read_text()) if counter.exists() else 0
    n += 1
    counter.write_text(str(n))
    return n


def ready_now():
    return bump() > int(cfg.get("ready_after", 0))


if args == ["devices"]:
    print("List of devices attached")
    if ready_now():
        for d in DEVICES:
            print(d["serial"] + "\t" + d["state"])
    sys.exit(0)

serial = None
if len(args) >= 2 and args[0] == "-s":
    serial = args[1]
    rest = args[2:]
else:
    rest = args

if rest == ["get-state"]:
    if not ready_now():
        sys.stderr.write("error: device not found\n")
        sys.exit(1)
    found = [d for d in DEVICES if d["serial"] == serial]
    if found and found[0].get("state") == "device":
        print("device")
        sys.exit(0)
    sys.stderr.write("error: device not found\n")
    sys.exit(1)

if len(rest) >= 3 and rest[0] == "shell" and rest[1] == "getprop":
    props = {
        "sys.boot_completed": cfg.get("boot_completed", "1"),
        "ro.product.model": cfg.get("model", "OPD2515"),
        "ro.product.device": cfg.get("device", "OP6548L1"),
    }
    print(props.get(rest[2], ""))
    sys.exit(0)

if len(rest) >= 2 and rest[0] == "shell":
    joined = " ".join(rest[1:])
    if "su -c" in joined and "id" in joined:
        if cfg.get("root", True):
            print("uid=0(root) gid=0(root) context=u:r:su:s0")
        else:
            print("uid=2000(shell) gid=2000(shell)")
        sys.exit(0)
    if "dumpsys battery" in joined:
        battery = cfg.get("battery", "level: 80")
        if battery:
            print(battery)
        sys.exit(0)

sys.exit(1)
'''


def write_fake_adb(base_dir: Path, **cfg) -> Path:
    root = Path(base_dir).resolve()
    script = root / "fake-adb"
    script.write_text(FAKE_ADB_SCRIPT, encoding="utf-8")
    os.chmod(script, 0o755)
    counter = root / "adb-counter"
    if counter.exists():
        counter.unlink()
    (root / "adb-config.json").write_text(json.dumps(cfg), encoding="utf-8")
    return script


FAKE_INSTALLER_SCRIPT = r'''#!/usr/bin/env python3
import json, os, sys, time
from pathlib import Path

cfg = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
state_path = Path(cfg["state_path"])

if cfg.get("invocation_log"):
    with open(cfg["invocation_log"], "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"argv": sys.argv, "cwd": os.getcwd(), "pid": os.getpid()}) + "\n")
if cfg.get("pid_file"):
    Path(cfg["pid_file"]).write_text(str(os.getpid()), encoding="utf-8")


def say(line):
    print(line, flush=True)


def write_state(doc):
    tmp = state_path.with_name(state_path.name + ".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, state_path)


DEFAULT_MARKERS = [
    "$ /tmp/fake/preflight_check.py --json --data-gib 128",
    "$ /tmp/fake/atomic_upgrade_p17.py --slot next --dry-run --json",
    "备份 p17（512 MiB）到本机...",
    "$ /tmp/fake/atomic_upgrade_p17.py --slot next --json",
    "p17 全盘回读: p17-readback.img (512 B, sha256=...)",
    "Next 槽升级完成：6/6 冷读通过，Stable 未改动。",
]
mode = cfg.get("mode", "success")
delay = float(cfg.get("line_delay", 0.015))

if mode == "hang":
    say("备份 p17（512 MiB）到本机...")
    time.sleep(30)
    sys.exit(0)

if cfg.get("wait_file"):
    say("备份 p17（512 MiB）到本机...")
    if cfg.get("ready_file"):
        Path(cfg["ready_file"]).write_text("ready", encoding="utf-8")
    deadline = time.time() + 20
    while not Path(cfg["wait_file"]).exists():
        if time.time() > deadline:
            say("ERROR: waited too long for release")
            sys.exit(2)
        time.sleep(0.01)

if mode in ("fail", "fail_fallback"):
    lines = cfg.get("lines") or [
        "$ /tmp/fake/atomic_upgrade_p17.py --slot next --json",
        "backup ok",
        "fatal: device vanished mid-write",
    ]
    for line in lines:
        say(line)
    sys.exit(1)

for line in (cfg.get("lines") or DEFAULT_MARKERS):
    say(line)
    time.sleep(delay)

if mode == "success":
    doc = json.loads(state_path.read_text(encoding="utf-8"))
    stages = doc.setdefault("stages", {})
    pkg_files = stages.get("package", {}).get("files", {})
    report_files = []
    for name in [
        "kernel-next.macho",
        "kernel-next.macho.adt",
        "kernel-next.macho.gpuaddon",
        "kernel-next.macho.trustcache",
        "kernel-next.macho.vroot",
        "unixnu.toml",
    ]:
        meta = pkg_files.get(name, {})
        report_files.append({
            "name": "/host/secret/report/" + name,
            "bytes": meta.get("bytes", 1),
            "sha256": meta.get("sha256", "0" * 64),
        })
    install = stages.setdefault("install", {})
    install.update({
        "status": "done",
        "mode": "next-upgrade",
        "completed_at": cfg.get("new_completed_at", "2026-12-31T02:00:00+08:00"),
        "p17_after_full_sha256": cfg.get("new_hash", "c" * 64),
        "backup": {
            "path": cfg.get("backup_path", "/host/secret/backups/p17-before.img"),
            "bytes": 536870912,
            "sha256": "d" * 64,
        },
        "report": {
            "slot": "next",
            "cold_verified_files": 6,
            "files": report_files,
        },
    })
    doc["first_boot_done"] = True
    write_state(doc)
    sys.exit(0)
if mode == "not_advanced":
    sys.exit(0)
if mode == "status_not_done":
    doc = json.loads(state_path.read_text(encoding="utf-8"))
    doc.setdefault("stages", {})["install"] = {
        "status": "failed",
        "mode": "next-upgrade",
        "completed_at": cfg.get("new_completed_at", "2026-12-31T02:00:00+08:00"),
    }
    write_state(doc)
    sys.exit(0)
if mode == "corrupt_state":
    state_path.write_text("{not json", encoding="utf-8")
    sys.exit(0)
sys.exit(0)
'''


def write_fake_installer(root: Path, fx: dict, **cfg) -> dict:
    root = Path(root).resolve()
    script = root / "fake-installer"
    script.write_text(FAKE_INSTALLER_SCRIPT, encoding="utf-8")
    os.chmod(script, 0o755)
    config = root / "installer-config.json"
    base = {
        "state_path": str(fx["state_path"]),
        "invocation_log": str(root / "installer-invocations.log"),
        "backup_path": str(root / "backups" / "private-secret-backup.img"),
        "new_hash": NEW_P17_HASH,
    }
    base.update(cfg)
    config.write_text(json.dumps(base), encoding="utf-8")
    return {
        "script": script,
        "config": config,
        "invocation_log": root / "installer-invocations.log",
        "pid_file": cfg.get("pid_file"),
    }


def update_installer_config(inst: dict, **changes) -> None:
    cfg = json.loads(inst["config"].read_text(encoding="utf-8"))
    cfg.update(changes)
    inst["config"].write_text(json.dumps(cfg), encoding="utf-8")


def installer_invocations(inst: dict) -> list[dict]:
    log = Path(inst["invocation_log"])
    if not log.is_file():
        return []
    return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line.strip()]


# ---------------------------------------------------------------------------
# App / HTTP / ack helpers
# ---------------------------------------------------------------------------


def make_app(fx: dict, **overrides):
    cfg = {
        "state_dir": fx["state_dir"],
        "host": "127.0.0.1",
        "port": 0,
        "echo": False,
        "stdout": io.StringIO(),
    }
    cfg.update(overrides)
    return b.BridgeApp(b.BridgeConfig(**cfg))


def make_worker_app(root: Path, fx: dict, *, adb_cfg: dict | None = None,
                    installer_cfg: dict | None = None, **app_overrides):
    adb = write_fake_adb(root, **(adb_cfg or {}))
    inst = write_fake_installer(root, fx, **(installer_cfg or {}))
    cfg = {
        "state_dir": fx["state_dir"],
        "host": "127.0.0.1",
        "port": 0,
        "echo": False,
        "stdout": io.StringIO(),
        "expected_flasher_sha256": fx["flasher_sha"],
        "adb_bin": str(adb),
        "worker_command": [sys.executable, str(inst["script"]), str(inst["config"])],
        "ack_timeout": 2.0,
        "poll": 0.01,
        "apply_timeout": 5.0,
    }
    cfg.update(app_overrides)
    app = b.BridgeApp(b.BridgeConfig(**cfg))
    return app, adb, inst


def make_ack(payload: dict, **overrides) -> dict:
    ack = {
        "schema": 1,
        "feed_id": payload["feed_id"],
        "bundle_sha256": payload["bundle_sha256"],
        "app": {"bundle_id": APP_BUNDLE, "version": "0.1.6", "build": "1"},
        "device": {
            "os_version": "27.0.1",
            "os_build": "24A446",
            "kernel_build_id": payload["build_id"],
            "boot": "ramdisk",
            "power_available": True,
        },
    }
    for key, value in overrides.items():
        ack[key] = value
    return ack


def ack_bytes(ack: dict) -> bytes:
    return json.dumps(ack, ensure_ascii=False).encode("utf-8")


def app_ack(app, **overrides) -> tuple[int, dict]:
    status, body = app.dispatch(
        "POST", f"/u/{app.token}/ack", body=ack_bytes(make_ack(app.payload, **overrides))
    )
    return status, body


class LocalClient:
    def __init__(self, port: int):
        self.port = port

    def raw(self, method: str, path: str, body: bytes | None = None,
            headers: dict | None = None) -> tuple[int, dict, bytes]:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.request(method, path, body=body, headers=headers or {})
            resp = conn.getresponse()
            data = resp.read()
            return resp.status, {k.lower(): v for k, v in resp.getheaders()}, data
        finally:
            conn.close()

    def json(self, method: str, path: str, obj: dict | None = None):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8") if obj is not None else None
        headers = {"Content-Type": "application/json"} if body is not None else {}
        status, hdrs, data = self.raw(method, path, body=body, headers=headers)
        parsed = None
        if data:
            try:
                parsed = json.loads(data.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                parsed = None
        return status, hdrs, parsed, data


@contextlib.contextmanager
def running_server(app):
    server = b.make_http_server(app, "127.0.0.1", 0)
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
    thread.start()
    try:
        yield LocalClient(int(server.server_address[1]))
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def raw_http(port: int, request: bytes, timeout: float = 5.0) -> bytes:
    with socket.create_connection(("127.0.0.1", port), timeout=timeout) as sock:
        sock.sendall(request)
        sock.shutdown(socket.SHUT_WR)
        chunks = []
        while True:
            try:
                data = sock.recv(65536)
            except socket.timeout:
                break
            if not data:
                break
            chunks.append(data)
    return b"".join(chunks)


def raw_response_status_body(raw: bytes) -> tuple[int, dict, bytes]:
    head, _, body = raw.partition(b"\r\n\r\n")
    lines = head.decode("iso-8859-1").split("\r\n")
    status = int(lines[0].split()[1])
    headers = {}
    for line in lines[1:]:
        if ":" in line:
            k, v = line.split(":", 1)
            headers[k.strip().lower()] = v.strip()
    return status, headers, body


def wait_for(predicate, timeout: float = 8.0, interval: float = 0.01, desc: str = "condition") -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(interval)
    raise AssertionError(f"timed out waiting for {desc}")


def finish_worker(app, timeout: float = 12.0) -> dict:
    assert app.join_worker(timeout=timeout), "apply worker did not finish in time"
    return app.status()


def get_feed(client: LocalClient, app) -> tuple[dict, dict, bytes]:
    status, hdrs, data = client.raw("GET", f"/u/{app.token}/feed.json")
    assert status == 200, (status, data)
    wrapper = json.loads(data.decode("utf-8"))
    payload, payload_bytes, raw = assert_wrapper_signature(wrapper)
    return wrapper, payload, raw


def fetch_feed_direct(app) -> tuple[dict, dict, bytes]:
    status, wrapper = app.dispatch("GET", f"/u/{app.token}/feed.json")
    assert status == 200
    payload, payload_bytes, raw = assert_wrapper_signature(wrapper)
    return wrapper, payload, raw


# ---------------------------------------------------------------------------
# Pure helpers / sanitization
# ---------------------------------------------------------------------------


class SanitizationHelperTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.root = Path(self.td.name).resolve()
        self.state_dir = self.root / "state"
        self.state_dir.mkdir()
        self.work_dir = self.root / "work"
        self.work_dir.mkdir()
        self.token = "A" * 32

    def _redact(self, text: str) -> str:
        return b.redact_text(
            text,
            state_dir=self.state_dir,
            work_dir=self.work_dir,
            bridge_dir=self.state_dir / "bridge",
            token=self.token,
        )

    def test_redact_removes_paths_token_user_host_and_private_key(self):
        user = getpass.getuser()
        secret = (
            f"failed at {self.state_dir}/esp-update/file.img and {self.work_dir}/x; "
            f"user={user}; token={self.token}; /Users/alice/private/p17.img; /tmp/foo/bar; "
            f"-----BEGIN PRIVATE KEY-----\nMIIEsecret\n-----END PRIVATE KEY-----"
        )
        cleaned = self._redact(secret)
        self.assertNotIn(str(self.state_dir), cleaned)
        self.assertNotIn(str(self.work_dir), cleaned)
        self.assertNotIn(self.token, cleaned)
        self.assertNotIn("/Users/alice", cleaned)
        self.assertNotIn("/tmp/foo", cleaned)
        self.assertNotIn("MIIEsecret", cleaned)
        if len(user) >= 4:
            self.assertNotIn(user, cleaned)
        self.assertIn("<路径>", cleaned)
        self.assertNotIn("PRIVATE KEY", cleaned)

    def test_redact_preserves_plain_chinese_and_versions(self):
        text = "NEXT 已写入并回读校验；版本 v0.1.6 build_id a37fbc5a-wakeindex02。"
        self.assertEqual(self._redact(text), text)

    def test_notes_file_parsing_rules(self):
        token = "B" * 32
        notes_path = self.root / "notes.md"
        lines = [
            "# 标题应忽略",
            "## 二级标题也忽略",
            "",
            "- 第一条说明",
            "* 第二条说明",
            "+ 第三条说明",
            "> 引用的说明",
            "> - 引用里的列表",
            "  - 带缩进的列表",
            "---",
            "- " + "长" * 250,
            "plain line with path /Users/alice/secret and token " + token,
            "- 第六",
            "- 第七",
            "- 第八",
            "- 第九（超出 8 条）",
        ]
        notes_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        notes = b.parse_notes_file(
            notes_path,
            state_dir=self.state_dir,
            work_dir=self.work_dir,
            bridge_dir=self.state_dir / "bridge",
            token=token,
        )
        self.assertLessEqual(len(notes), 8)
        self.assertEqual(notes[0], "第一条说明")
        self.assertEqual(notes[1], "第二条说明")
        self.assertEqual(notes[2], "第三条说明")
        self.assertEqual(notes[3], "引用的说明")
        self.assertEqual(notes[4], "引用里的列表")
        self.assertEqual(notes[5], "带缩进的列表")
        self.assertLessEqual(len(notes[6]), 180)
        self.assertNotIn("/Users/alice", notes[7])
        self.assertNotIn(token, notes[7])
        self.assertNotIn("第九", " ".join(notes))

    def test_default_notes_limits(self):
        fx = make_fixture(self.root / "fx")
        app = make_app(fx, no_apply=True)
        notes = app.payload["notes"]
        self.assertTrue(1 <= len(notes) <= 8)
        for note in notes:
            self.assertIsInstance(note, str)
            self.assertTrue(note)
            self.assertLessEqual(len(note), 200)
        joined = " ".join(notes)
        self.assertIn("NEXT", joined)
        self.assertIn("a37fbc5a", joined)
        self.assertIn("6", joined)

    def test_extract_error_line_prefers_error_and_redacts(self):
        fx = make_fixture(self.root / "fx")
        app = make_app(fx, no_apply=True)
        lines = [
            "$ /opt/private/python /skill/opd2515_oneclick_install.py install --force-install",
            "some progress line",
            f"ERROR: failed writing /Users/alice/secret/p17.img with token {app.token}",
            "cleanup complete",
        ]
        chosen = app._extract_error_line(lines)
        self.assertIn("ERROR", chosen)
        self.assertNotIn("/Users/alice", chosen)
        self.assertNotIn(app.token, chosen)
        self.assertNotIn(str(fx["state_dir"]), chosen)
        self.assertEqual(app._extract_error_line(["$ /bin/foo --bar", "Traceback (most recent call last):",
                                                  '  File "/tmp/x.py", line 1']), "")
        self.assertEqual(app._extract_error_line(["$ /bin/foo", "fatal: device vanished"]),
                         "fatal: device vanished")
        self.assertEqual(app._extract_error_line([]), "")

    def test_result_building_omits_paths_and_falls_back(self):
        fx = make_fixture(self.root / "fx", applied=True, with_env=True)
        app = make_app(fx, expected_flasher_sha256=fx["flasher_sha"])
        status = app.status()
        self.assertEqual(status["phase"], "applied")
        result = status["result"]
        self.assertEqual(result["p17_after_full_sha256"], OLD_P17_HASH)
        self.assertEqual(result["backup_sha256"], "b" * 64)
        self.assertEqual(result["cold_verified_files"], 6)
        self.assertEqual(result["slot"], "next")
        self.assertEqual([f["name"] for f in result["files"]], sorted(REQUIRED_FILES))
        raw = json.dumps(status, ensure_ascii=False)
        self.assertNotIn("/Users/", raw)
        self.assertNotIn("/host/secret", raw)
        self.assertNotIn("backup_path", raw)
        # Missing fields become null; report files with host paths are basenamed.
        state = {"stages": {"install": {"status": "done", "report": {
            "slot": "next", "cold_verified_files": 6,
            "files": [{"name": "/host/secret/" + n, "bytes": 1, "sha256": "e" * 64} for n in REQUIRED_FILES],
        }}}}
        pkg = app.package
        res = b.build_result(state, pkg)
        self.assertIsNone(res["p17_after_full_sha256"])
        self.assertIsNone(res["backup_sha256"])
        self.assertEqual([f["name"] for f in res["files"]], sorted(REQUIRED_FILES))
        self.assertNotIn("/host/secret", json.dumps(res))
        # Missing report files fall back to validated package files.
        res2 = b.build_result({"stages": {}}, pkg)
        self.assertEqual(len(res2["files"]), 6)

    def test_safe_ack_field_strips_slashes_and_token(self):
        fx = make_fixture(self.root / "fx")
        app = make_app(fx, no_apply=True)
        cleaned = app._safe_ack_field(f"27.0.1 / {app.token} \\ secret\nline", 80)
        self.assertNotIn("/", cleaned)
        self.assertNotIn("\\", cleaned)
        self.assertNotIn(app.token, cleaned)
        self.assertNotIn("\n", cleaned)
        self.assertLessEqual(len(app._safe_ack_field("x" * 200, 40)), 40)

    def test_package_bundle_formula_and_feed_id(self):
        fx = make_fixture(self.root / "fx")
        pkg = b.validate_package(fx["state_dir"], json.loads(fx["state_path"].read_text()))
        files = [{"name": n, "bytes": fx["meta"][n]["bytes"], "sha256": fx["meta"][n]["sha256"]}
                 for n in sorted(REQUIRED_FILES)]
        h = hashlib.sha256()
        h.update(b"opd2515-bridge-bundle-v1\nrelease=v0.1.6\nbuild_id=a37fbc5a-wakeindex02\n")
        for f in files:
            h.update(f"{f['name']}\0{f['bytes']}\0{f['sha256']}\n".encode())
        self.assertEqual(pkg.bundle_sha256, h.hexdigest())
        self.assertEqual(pkg.bundle_bytes, sum(f["bytes"] for f in files))
        self.assertEqual(fx["expected_bundle"], h.hexdigest())
        feed_id = hashlib.sha256(
            f"0123456789abcdef\n{pkg.bundle_sha256}\nv0.1.6\na37fbc5a-wakeindex02".encode()
        ).hexdigest()[:32]
        self.assertEqual(b.compute_feed_id("0123456789abcdef", pkg.bundle_sha256, "v0.1.6",
                                           "a37fbc5a-wakeindex02"), feed_id)

    def test_release_and_build_id_normalization(self):
        self.assertEqual(b.normalize_release({"release_version": "0.1.6"}, None), "v0.1.6")
        self.assertEqual(b.normalize_release({"release_version": "v0.1.6"}, None), "v0.1.6")
        self.assertEqual(b.normalize_release({"release_version": "0.1.5"}, "0.1.9"), "v0.1.9")
        self.assertEqual(b.normalize_release({"release_version": "0.1.5"}, "v0.1.9"), "v0.1.9")
        with self.assertRaises(b.RefusedError):
            b.normalize_release({}, None)
        with self.assertRaises(b.UsageError):
            b.normalize_release({}, "bad release/with slash")
        self.assertEqual(b.normalize_build_id({}), "unknown")
        self.assertEqual(b.normalize_build_id({"build_id": "abc"}), "abc")
        self.assertEqual(b.normalize_build_id({"build_id": "/etc/passwd"}), "unknown")
        self.assertEqual(b.normalize_build_id({"build_id": "x/y"}), "unknown")
        self.assertEqual(b.normalize_build_id({"build_id": "x y"}), "unknown")

    def test_feed_id_formula_matches_app(self):
        fx = make_fixture(self.root / "fx")
        app = make_app(fx, no_apply=True)
        expected = hashlib.sha256(
            f"{app.session}\n{app.package.bundle_sha256}\nv0.1.6\na37fbc5a-wakeindex02".encode()
        ).hexdigest()[:32]
        self.assertEqual(app.feed_id, expected)
        self.assertEqual(len(app.session), 16)
        self.assertEqual(len(app.feed_id), 32)

    def test_fingerprint_format(self):
        kid = "a1b2c3d4e5f60718"
        self.assertEqual(b.fingerprint_for_key_id(kid), "A1B2-C3D4-E5F6-0718")

    def test_output_marker_labels(self):
        self.assertEqual(b.label_for_output_line("备份 p17（512 MiB）到本机..."), b.BACKUP_LABEL)
        self.assertEqual(b.label_for_output_line("$ /x/atomic_upgrade_p17.py --slot next"), b.WRITE_LABEL)
        self.assertEqual(b.label_for_output_line("$ /x/preflight_check.py --json"), b.WRITE_LABEL)
        self.assertEqual(b.label_for_output_line("p17 全盘回读: x.img"), b.READBACK_LABEL)
        self.assertEqual(b.label_for_output_line("readback sha256=..."), b.READBACK_LABEL)
        self.assertEqual(b.label_for_output_line("Next 槽升级完成：6/6 冷读通过"), b.FINISHING_LABEL)
        self.assertIsNone(b.label_for_output_line("random progress line"))

    def test_resolve_feed_hosts(self):
        self.assertEqual(b.resolve_feed_hosts("127.0.0.1"), ["127.0.0.1"])
        self.assertEqual(b.resolve_feed_hosts("localhost"), ["localhost"])
        self.assertEqual(b.resolve_feed_hosts("192.168.2.101"), ["192.168.2.101"])
        self.assertEqual(b.resolve_feed_hosts("0.0.0.0", detected=["192.168.2.101", "10.0.0.5"]),
                         ["192.168.2.101", "10.0.0.5"])
        self.assertEqual(b.resolve_feed_hosts("0.0.0.0", "bridge.local", detected=["192.168.2.101"]),
                         ["bridge.local"])
        self.assertEqual(b.resolve_feed_hosts("0.0.0.0", detected=[]), ["127.0.0.1"])
        urls = b.feed_urls_for_hosts(["192.168.2.101"], 8787, "T" * 32)
        self.assertEqual(urls, [f"http://192.168.2.101:8787/u/{'T' * 32}/feed.json"])
        self.assertEqual(b.feed_urls_for_hosts(["192.168.2.101"], 0, "T" * 32), [])

    def test_default_install_command_contract(self):
        cmd = b.default_install_command(Path("/state"), Path("/work"), "SER123")
        self.assertEqual(cmd[0], sys.executable)
        self.assertEqual(cmd[1], str(SCRIPT.parent / "opd2515_oneclick_install.py"))
        self.assertEqual(cmd[2:], [
            "install", "--mode", "next", "--confirm-write", "--force-install",
            "--state-dir", "/state", "--work", "/work", "--serial", "SER123",
        ])
        cmd_no_serial = b.default_install_command(Path("/state"), Path("/work"), None)
        self.assertNotIn("--serial", cmd_no_serial)
        self.assertIn("--force-install", cmd_no_serial)

    def test_der_spki_extraction_and_rejection(self):
        # Real openssl P-256 key -> SPKI DER -> raw 65 bytes.
        with tempfile.TemporaryDirectory() as td:
            key = Path(td) / "k.pem"
            subprocess.run(["openssl", "genpkey", "-algorithm", "EC", "-pkeyopt",
                            "ec_paramgen_curve:P-256", "-out", str(key)],
                           check=True, capture_output=True, timeout=30)
            der = subprocess.run(["openssl", "pkey", "-in", str(key), "-pubout", "-outform", "DER"],
                                 check=True, capture_output=True, timeout=30).stdout
            raw = b.extract_p256_raw_from_spki(der)
            self.assertEqual(len(raw), 65)
            self.assertEqual(raw[0], 4)
            self.assertEqual(b.public_key_pem_from_der(der).startswith(b"-----BEGIN PUBLIC KEY-----\n"), True)
            # Non-P256 key (P-384) must be rejected.
            key384 = Path(td) / "k384.pem"
            subprocess.run(["openssl", "genpkey", "-algorithm", "EC", "-pkeyopt",
                            "ec_paramgen_curve:P-384", "-out", str(key384)],
                           check=True, capture_output=True, timeout=30)
            der384 = subprocess.run(["openssl", "pkey", "-in", str(key384), "-pubout", "-outform", "DER"],
                                    check=True, capture_output=True, timeout=30).stdout
            with self.assertRaises(ValueError):
                b.extract_p256_raw_from_spki(der384)
        for bad in (b"", b"\x30\x00", b"\x30\x59" + b"\x00" * 70, der[:-1] if "der" in dir() else b"\x30"):
            with self.assertRaises(ValueError):
                b.extract_p256_raw_from_spki(bad)

    def test_parse_iso_timestamp_and_applied_helpers(self):
        self.assertEqual(b.parse_iso_timestamp("2026-12-31T00:30:00+08:00"), "2026-12-31T00:30:00+08:00")
        self.assertEqual(b.parse_iso_timestamp("2026-12-30T16:30:00Z"), "2026-12-30T16:30:00Z")
        for bad in (None, 123, "", "not-a-date", "2026-12-31T00:30:00+08:00extra" + "x" * 60):
            self.assertIsNone(b.parse_iso_timestamp(bad))


# ---------------------------------------------------------------------------
# Config / CLI argument validation
# ---------------------------------------------------------------------------


class ConfigTests(unittest.TestCase):
    def _cfg(self, **overrides):
        base = {"state_dir": "/tmp/opd-state", "echo": False}
        base.update(overrides)
        return b.BridgeConfig(**base)

    def test_defaults_and_parser(self):
        args = b.build_parser().parse_args([])
        cfg = b.config_from_args(args)
        self.assertEqual(cfg.host, "0.0.0.0")
        self.assertEqual(cfg.port, 8787)
        self.assertEqual(cfg.min_battery, 30)
        self.assertEqual(cfg.ack_timeout, 900.0)
        self.assertEqual(cfg.apply_timeout, 1800.0)
        self.assertEqual(cfg.poll, 2.0)
        self.assertFalse(cfg.no_apply)
        self.assertFalse(cfg.allow_reapply)
        self.assertFalse(cfg.reset_token)
        self.assertFalse(cfg.check)
        self.assertEqual(cfg.state_dir, Path.home() / "opd2515-oneclick")
        self.assertEqual(cfg.expected_flasher_sha256, b.FLASHER_APPLY_SHA256)

    def test_parser_flags(self):
        args = b.build_parser().parse_args([
            "--state-dir", "/s", "--work", "/w", "--host", "127.0.0.1", "--port", "9900",
            "--advertise-host", "192.168.2.101", "--no-apply", "--allow-reapply",
            "--reset-token", "--serial", "SER", "--min-battery", "45",
            "--ack-timeout", "12.5", "--apply-timeout", "60", "--poll", "0.5",
            "--notes-file", "/tmp/notes.md", "--release", "0.1.9", "--check", "--json",
        ])
        cfg = b.config_from_args(args)
        self.assertTrue(cfg.no_apply and cfg.allow_reapply and cfg.reset_token and cfg.check and cfg.json)
        self.assertEqual(cfg.host, "127.0.0.1")
        self.assertEqual(cfg.port, 9900)
        self.assertEqual(cfg.advertise_host, "192.168.2.101")
        self.assertEqual(cfg.serial, "SER")
        self.assertEqual(cfg.min_battery, 45)
        self.assertEqual(cfg.ack_timeout, 12.5)
        self.assertEqual(cfg.apply_timeout, 60.0)
        self.assertEqual(cfg.poll, 0.5)
        self.assertEqual(cfg.work, Path("/w"))
        self.assertEqual(cfg.notes_file, Path("/tmp/notes.md"))
        self.assertEqual(cfg.release, "0.1.9")

    def test_invalid_config_values(self):
        cases = [
            {"port": -1}, {"port": 70000}, {"port": "8787"}, {"host": ""}, {"host": "bad host"},
            {"host": "http://x"}, {"advertise_host": "http://x"}, {"advertise_host": "a/b"},
            {"min_battery": -1}, {"min_battery": 101}, {"min_battery": True},
            {"ack_timeout": 0}, {"ack_timeout": -1}, {"ack_timeout": float("nan")},
            {"apply_timeout": 0}, {"poll": 0}, {"poll": float("inf")},
            {"serial": "   "}, {"serial": "a b"}, {"release": "bad release"},
            {"release": "v" + "x" * 50}, {"notes_file": "/definitely/not/here.md"},
            {"worker_command": []}, {"worker_command": [""]},
            {"expected_flasher_sha256": "xyz"}, {"adb_bin": "  "},
        ]
        for overrides in cases:
            with self.subTest(overrides=overrides):
                with self.assertRaises(b.UsageError):
                    b.BridgeApp(self._cfg(**overrides))

    def test_valid_boundary_config_values(self):
        b.validate_config(self._cfg(port=0))
        b.validate_config(self._cfg(port=65535))
        b.validate_config(self._cfg(min_battery=0))
        b.validate_config(self._cfg(min_battery=100))
        b.validate_config(self._cfg(ack_timeout=0.1, apply_timeout=0.1, poll=0.001))
        b.validate_config(self._cfg(advertise_host="bridge.local"))
        b.validate_config(self._cfg(serial="ABC-123"))
        b.validate_config(self._cfg(release="v0.1.6"))
        b.validate_config(self._cfg(worker_command=["/bin/true", "--x"]))

    def test_missing_state_dir_refused(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(b.RefusedError) as ctx:
                b.BridgeApp(self._cfg(state_dir=Path(td) / "missing", no_apply=True))
            self.assertEqual(ctx.exception.exit_code, 3)

    def test_missing_openssl_dependency_error(self):
        with tempfile.TemporaryDirectory() as td:
            fx = make_fixture(Path(td))
            with mock.patch.object(b.shutil, "which", return_value=None):
                with self.assertRaises(b.DependencyError) as ctx:
                    make_app(fx, no_apply=True)
            self.assertEqual(ctx.exception.exit_code, 2)
            self.assertIn("openssl", str(ctx.exception))


# ---------------------------------------------------------------------------
# Identity, signed feed, notes, startup output
# ---------------------------------------------------------------------------


class IdentityAndFeedTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.root = Path(self.td.name).resolve()

    def test_identity_files_permissions_and_public_key_binding(self):
        fx = make_fixture(self.root / "fx")
        app = make_app(fx, no_apply=True)
        bridge_dir = fx["state_dir"] / "bridge"
        identity_dir = bridge_dir / "identity"
        self.assertEqual(stat.S_IMODE(bridge_dir.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(identity_dir.stat().st_mode), 0o700)
        key_path = identity_dir / "ecdsa-p256.pem"
        self.assertEqual(stat.S_IMODE(key_path.stat().st_mode), 0o600)
        self.assertIn("PRIVATE KEY", key_path.read_text(encoding="utf-8"))
        token_path = bridge_dir / "token"
        self.assertEqual(stat.S_IMODE(token_path.stat().st_mode), 0o600)
        self.assertEqual(token_path.read_text(encoding="utf-8").strip(), app.token)
        self.assertRegex(app.token, r"^[A-Za-z0-9_-]{32}$")

        raw = (identity_dir / "public-key.raw").read_bytes()
        der = (identity_dir / "public-key.der").read_bytes()
        pem = (identity_dir / "public-key.pem").read_bytes()
        txt = (identity_dir / "public-key.txt").read_text(encoding="utf-8")
        self.assertEqual(len(raw), 65)
        self.assertEqual(raw[0], 0x04)
        self.assertEqual(b.extract_p256_raw_from_spki(der), raw)
        self.assertEqual(pem, b.public_key_pem_from_der(der))
        b64_raw = base64.b64encode(raw).decode("ascii")
        self.assertEqual(app.identity.raw_public_key, raw)
        self.assertEqual(app.identity.public_key_b64, b64_raw)
        self.assertEqual(app.identity.key_id, hashlib.sha256(raw).hexdigest()[:16])
        self.assertRegex(app.identity.key_id, r"^[0-9a-f]{16}$")
        self.assertRegex(app.identity.fingerprint, r"^[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}$")
        self.assertIn(b64_raw, txt)
        self.assertIn(app.identity.fingerprint, txt)
        self.assertIn(app.identity.key_id, txt)
        wrapper, payload, wrapper_raw = fetch_feed_direct(app)
        self.assertEqual(wrapper_raw, raw)
        self.assertEqual(wrapper["key_id"], app.identity.key_id)
        self.assertEqual(wrapper["public_key"], b64_raw)
        self.assertEqual(wrapper["alg"], "ecdsa-p256-sha256-der")
        self.assertEqual(wrapper["schema"], 1)
        # Private key bytes are never part of the wrapper/feed.
        wrapper_text = json.dumps(wrapper, ensure_ascii=False)
        self.assertNotIn("PRIVATE KEY", wrapper_text)
        self.assertNotIn("ecdsa-p256.pem", wrapper_text)
        self.assertNotIn(app.token, wrapper_text)

    def test_feed_signature_verifies_with_raw_key_and_openssl(self):
        fx = make_fixture(self.root / "fx")
        app = make_app(fx, no_apply=True)
        wrapper, payload, raw = fetch_feed_direct(app)
        payload_bytes = base64.b64decode(wrapper["payload"])
        signature = base64.b64decode(wrapper["signature"])
        self.assertTrue(verify_ecdsa_p256_raw(raw, payload_bytes, signature))
        self.assertTrue(openssl_verify_raw(raw, payload_bytes, signature))
        # Tampered payload must fail both verifiers.
        tampered_payload = payload_bytes + b" "
        self.assertFalse(verify_ecdsa_p256_raw(raw, tampered_payload, signature))
        self.assertFalse(openssl_verify_raw(raw, tampered_payload, signature))
        # Tampered signature must fail.
        bad_sig = bytearray(signature)
        bad_sig[-1] ^= 0x01
        self.assertFalse(verify_ecdsa_p256_raw(raw, payload_bytes, bytes(bad_sig)))
        # A different P-256 key must not verify the feed.
        with tempfile.TemporaryDirectory() as td:
            other_key = Path(td) / "other.pem"
            subprocess.run(["openssl", "genpkey", "-algorithm", "EC", "-pkeyopt",
                            "ec_paramgen_curve:P-256", "-out", str(other_key)],
                           check=True, capture_output=True, timeout=30)
            other_der = subprocess.run(
                ["openssl", "pkey", "-in", str(other_key), "-pubout", "-outform", "DER"],
                check=True, capture_output=True, timeout=30,
            ).stdout
            other_raw = b.extract_p256_raw_from_spki(other_der)
            self.assertFalse(verify_ecdsa_p256_raw(other_raw, payload_bytes, signature))
        # key_id mismatch is caught by the app-style wrapper check.
        bad_wrapper = dict(wrapper)
        bad_wrapper["key_id"] = "0" * 16
        with self.assertRaises(AssertionError):
            assert_wrapper_signature(bad_wrapper)
        bad_wrapper = dict(wrapper)
        bad_wrapper["payload"] = base64.b64encode(tampered_payload).decode("ascii")
        with self.assertRaises(AssertionError):
            assert_wrapper_signature(bad_wrapper)
        bad_wrapper = dict(wrapper)
        sig_bytes = bytearray(base64.b64decode(wrapper["signature"]))
        sig_bytes[-1] ^= 0x01
        bad_wrapper["signature"] = base64.b64encode(bytes(sig_bytes)).decode("ascii")
        with self.assertRaises(AssertionError):
            assert_wrapper_signature(bad_wrapper)

    def test_feed_payload_contract(self):
        fx = make_fixture(self.root / "fx")
        app = make_app(fx, no_apply=True)
        wrapper, payload, raw = fetch_feed_direct(app)
        self.assertEqual(payload["schema"], 1)
        self.assertEqual(payload["kind"], "opd2515-bridge-feed")
        self.assertRegex(payload["session"], r"^[0-9a-f]{16}$")
        self.assertEqual(payload["session"], app.session)
        self.assertRegex(payload["feed_id"], r"^[0-9a-f]{32}$")
        self.assertEqual(payload["feed_id"], app.feed_id)
        self.assertIsNotNone(b.parse_iso_timestamp(payload["generated_at"]))
        self.assertEqual(payload["release"], "v0.1.6")
        self.assertEqual(payload["build_id"], DEFAULT_BUILD_ID)
        self.assertEqual(payload["target_slot"], "next")
        self.assertEqual(payload["device"], "OPD2515")
        self.assertEqual(payload["bundle_sha256"], fx["expected_bundle"])
        self.assertEqual(payload["bundle_bytes"], sum(fx["meta"][n]["bytes"] for n in REQUIRED_FILES))
        self.assertEqual([f["name"] for f in payload["files"]], sorted(REQUIRED_FILES))
        for f in payload["files"]:
            self.assertEqual(set(f), {"name", "bytes", "sha256"})
            self.assertEqual(f["bytes"], fx["meta"][f["name"]]["bytes"])
            self.assertEqual(f["sha256"], fx["meta"][f["name"]]["sha256"])
        self.assertTrue(payload["dry_run"])
        self.assertEqual(payload["apply"], {
            "requires_host": True,
            "reboot_mode": "android",
            "ack_timeout_s": 900,
            "instructions": [
                "保持 USB-C 连接 Mac 与供电",
                "确认后 App 会通知 Mac 并重启到 ColorOS",
                "Mac 自动备份 p17 并写入 NEXT（6/6 冷读）",
                "完成后长按 音量上+电源 → iPadOS 27 → NEXT",
            ],
        })
        self.assertIsInstance(payload["apply"]["ack_timeout_s"], int)
        self.assertEqual(payload["transport_note"], "更新包文件不通过局域网传输；Mac 在本地校验并写入。")
        self.assertTrue(1 <= len(payload["notes"]) <= 8)
        for note in payload["notes"]:
            self.assertLessEqual(len(note), 200)
        # No host paths, usernames, hostnames, tokens or key material in feed.
        payload_text = json.dumps(payload, ensure_ascii=False)
        forbidden = [str(fx["state_dir"]), str(fx["work"]), str(fx["root"]), app.token,
                     "PRIVATE KEY", "ecdsa-p256.pem", "apply.lock"]
        user = getpass.getuser()
        if len(user) >= 4:
            forbidden.append(user)
        for forbidden in forbidden:
            self.assertNotIn(forbidden, payload_text)
        self.assertNotIn("/Users/", payload_text)
        self.assertNotIn("/home/", payload_text)

    def test_token_and_identity_persist_across_restarts(self):
        fx = make_fixture(self.root / "fx")
        app1 = make_app(fx, no_apply=True)
        token, key_id, fingerprint, raw = app1.token, app1.identity.key_id, app1.identity.fingerprint, app1.identity.raw_public_key
        self.assertEqual(len(token), 32)
        # New process (new app instance) reuses token + key, new session/feed id.
        app2 = make_app(fx, no_apply=True)
        self.assertEqual(app2.token, token)
        self.assertEqual(app2.identity.key_id, key_id)
        self.assertEqual(app2.identity.fingerprint, fingerprint)
        self.assertEqual(app2.identity.raw_public_key, raw)
        self.assertNotEqual(app2.session, app1.session)
        self.assertNotEqual(app2.feed_id, app1.feed_id)
        self.assertEqual(app2.dispatch("GET", f"/u/{token}/status")[0], 200)
        # --reset-token rotates only the URL token, never the identity.
        app3 = make_app(fx, no_apply=True, reset_token=True)
        self.assertNotEqual(app3.token, token)
        self.assertRegex(app3.token, r"^[A-Za-z0-9_-]{32}$")
        self.assertEqual(app3.identity.fingerprint, fingerprint)
        self.assertEqual(app3.identity.raw_public_key, raw)
        self.assertEqual((fx["state_dir"] / "bridge" / "token").read_text().strip(), app3.token)
        status, body = app3.dispatch("GET", f"/u/{token}/status")
        self.assertEqual(status, 404)
        self.assertEqual(body, {"ok": False, "error": "not found"})
        self.assertEqual(app3.dispatch("GET", f"/u/{app3.token}/status")[0], 200)

    def test_notes_file_is_sanitized_and_bounded(self):
        fx = make_fixture(self.root / "fx")
        app1 = make_app(fx, no_apply=True)
        token = app1.token
        user = getpass.getuser()
        notes_path = self.root / "notes.md"
        notes_path.write_text(
            "# 标题应忽略\n"
            "- 第一条说明\n"
            "> - 第二条（引用+列表）\n"
            f"- 路径 {fx['state_dir']}/esp-update/kernel-next.macho\n"
            f"- 用户 {user} token {token}\n"
            "-----BEGIN PRIVATE KEY-----\nMIIEsecretmaterial\n-----END PRIVATE KEY-----\n"
            "- " + "长" * 300 + "\n"
            "- 第七条\n- 第八条\n- 第九条\n- 第十条不应出现\n",
            encoding="utf-8",
        )
        app2 = make_app(fx, no_apply=True, notes_file=notes_path)
        notes = app2.payload["notes"]
        self.assertLessEqual(len(notes), 8)
        self.assertEqual(notes[0], "第一条说明")
        self.assertEqual(notes[1], "第二条（引用+列表）")
        joined = "\n".join(notes)
        self.assertNotIn("第十条不应出现", joined)
        self.assertNotIn("标题应忽略", joined)
        self.assertNotIn(str(fx["state_dir"]), joined)
        self.assertNotIn(token, joined)
        if len(user) >= 4:
            self.assertNotIn(user, joined)
        self.assertNotIn("PRIVATE KEY", joined)
        self.assertNotIn("MIIEsecretmaterial", joined)
        self.assertTrue(all(len(n) <= 180 for n in notes))
        feed_text = json.dumps(fetch_feed_direct(app2)[0], ensure_ascii=False)
        self.assertNotIn(token, feed_text)
        self.assertNotIn(str(fx["state_dir"]), feed_text)
        self.assertNotIn("MIIEsecretmaterial", feed_text)

    def test_release_override_and_missing_release(self):
        fx = make_fixture(self.root / "fx")
        app = make_app(fx, no_apply=True, release="0.1.9")
        self.assertEqual(app.payload["release"], "v0.1.9")
        expected_feed_id = hashlib.sha256(
            f"{app.session}\n{app.package.bundle_sha256}\nv0.1.9\n{DEFAULT_BUILD_ID}".encode()
        ).hexdigest()[:32]
        self.assertEqual(app.feed_id, expected_feed_id)
        vfx = make_fixture(self.root / "vfx", release_version="v0.1.6")
        self.assertEqual(make_app(vfx, no_apply=True).payload["release"], "v0.1.6")
        mfx = make_fixture(self.root / "mfx", release_version=None)
        with self.assertRaises(b.RefusedError):
            make_app(mfx, no_apply=True)
        nfx = make_fixture(self.root / "nfx", build_id=None)
        npkg = make_app(nfx, no_apply=True)
        self.assertEqual(npkg.payload["build_id"], "unknown")
        with self.assertRaises(b.UsageError):
            make_app(fx, no_apply=True, release="bad release")

    def test_identity_corruption_refusals_and_reset(self):
        fx = make_fixture(self.root / "fx")
        app = make_app(fx, no_apply=True)
        identity_dir = fx["state_dir"] / "bridge" / "identity"
        key_path = identity_dir / "ecdsa-p256.pem"
        # Corrupt private key -> refuse (never silently regenerate identity).
        good_key = key_path.read_bytes()
        key_path.write_bytes(b"not a key\n")
        with self.assertRaises(b.RefusedError):
            make_app(fx, no_apply=True)
        # Missing key with existing public files -> refuse.
        key_path.unlink()
        with self.assertRaises(b.RefusedError) as ctx:
            make_app(fx, no_apply=True)
        self.assertIn("identity", str(ctx.exception))
        # Restore key -> works again.
        key_path.write_bytes(good_key)
        self.assertEqual(make_app(fx, no_apply=True).identity.fingerprint, app.identity.fingerprint)
        # Malformed token file -> refuse unless --reset-token.
        token_path = fx["state_dir"] / "bridge" / "token"
        token_path.write_text("short\n", encoding="utf-8")
        with self.assertRaises(b.RefusedError):
            make_app(fx, no_apply=True)
        recovered = make_app(fx, no_apply=True, reset_token=True)
        self.assertRegex(recovered.token, r"^[A-Za-z0-9_-]{32}$")
        self.assertEqual(recovered.identity.fingerprint, app.identity.fingerprint)

    def test_invalid_state_json_refusals(self):
        fx = make_fixture(self.root / "fx")
        fx["state_path"].write_text("{not json", encoding="utf-8")
        with self.assertRaises(b.RefusedError):
            make_app(fx, no_apply=True)
        fx["state_path"].write_text("[]", encoding="utf-8")
        with self.assertRaises(b.RefusedError):
            make_app(fx, no_apply=True)
        fx["state_path"].unlink()
        with self.assertRaises(b.RefusedError):
            make_app(fx, no_apply=True)

    def test_startup_and_check_output(self):
        fx = make_fixture(self.root / "fx")
        out = io.StringIO()
        app = make_app(fx, no_apply=True, stdout=out, port=8787)
        app.print_check()
        check_text = out.getvalue()
        self.assertEqual(check_text.count(app.token), 1)
        out = io.StringIO()
        app2 = make_app(fx, no_apply=True, stdout=out, port=8787)
        app2.print_startup(port=8787)
        startup_text = out.getvalue()
        self.assertEqual(startup_text.count(app2.token), 1)
        out = io.StringIO()
        app = make_app(fx, no_apply=True, stdout=out, port=8787)
        app.print_check()
        app.print_startup(port=8787)
        text = out.getvalue()
        self.assertIn(app.identity.fingerprint, text)
        self.assertIn("v0.1.6", text)
        self.assertIn(app.package.bundle_sha256, text)
        self.assertIn(f"http://127.0.0.1:8787/u/{app.token}/feed.json", text)
        self.assertIn("请勿分享", text)
        self.assertIn("演练模式", text)
        self.assertIn("等待 iPad 确认", text)
        self.assertNotIn("PRIVATE KEY", text)
        self.assertNotIn("ecdsa-p256.pem", text)
        # Applied real-mode startup summary.
        afx = make_fixture(self.root / "afx", applied=True, with_env=True)
        aout = io.StringIO()
        aapp = make_app(afx, expected_flasher_sha256=afx["flasher_sha"], stdout=aout, port=8787)
        aapp.print_startup(port=8787)
        atext = aout.getvalue()
        self.assertIn("已应用", atext)
        self.assertIn("服务继续运行", atext)
        self.assertEqual(aapp.status()["progress"]["label"], b.APPLIED_LABEL)
        # Real ready mode.
        rfx = make_fixture(self.root / "rfx", with_env=True)
        rout = io.StringIO()
        rapp = make_app(rfx, expected_flasher_sha256=rfx["flasher_sha"], stdout=rout, port=8787)
        rapp.print_startup(port=8787)
        self.assertIn("真实写入", rout.getvalue())
        # --check summary JSON is stable and secret-free.
        summary = rapp.summary()
        self.assertEqual(summary["ok"], True)
        self.assertEqual(summary["bundle_sha256"], rfx["expected_bundle"])
        self.assertEqual(summary["phase"], "ready")
        self.assertEqual(summary["fingerprint"], rapp.identity.fingerprint)
        self.assertEqual(len(summary["files"]), 6)
        summary_text = json.dumps(summary, ensure_ascii=False)
        self.assertNotIn("PRIVATE KEY", summary_text)
        self.assertNotIn("ecdsa-p256.pem", summary_text)


# ---------------------------------------------------------------------------
# Real HTTP server (127.0.0.1:0): routing, headers, ack validation, dry-run
# ---------------------------------------------------------------------------


STATUS_KEYS = {
    "schema", "ok", "feed_id", "session", "phase", "message", "release", "build_id",
    "target_slot", "bundle_sha256", "bundle_bytes", "dry_run", "accepted_at",
    "started_at", "finished_at", "updated_at", "ack", "progress", "result",
    "can_apply", "next_steps",
}


class HTTPDryRunTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.root = Path(self.td.name).resolve()
        self.fx = make_fixture(self.root / "fx")
        self.app = make_app(self.fx, no_apply=True)
        self.state_before = self.fx["state_path"].read_bytes()

    def _assert_json_headers(self, headers: dict, body_len: int):
        self.assertEqual(headers.get("content-type"), "application/json; charset=utf-8")
        self.assertEqual(headers.get("cache-control"), "no-store")
        self.assertEqual(headers.get("x-content-type-options"), "nosniff")
        self.assertEqual(headers.get("connection"), "close")
        self.assertEqual(headers.get("content-length"), str(body_len))
        self.assertNotIn("access-control-allow-origin", headers)
        self.assertNotIn("access-control-allow-methods", headers)
        self.assertNotIn("set-cookie", headers)
        self.assertTrue(headers.get("server", "").startswith("OPDBridge/"))
        self.assertNotIn("Python", headers.get("server", ""))

    def test_headers_and_signed_feed_over_http(self):
        app = self.app
        with running_server(app) as client:
            status, hdrs, data = client.raw("GET", f"/u/{app.token}/feed.json")
            self.assertEqual(status, 200)
            self._assert_json_headers(hdrs, len(data))
            wrapper = json.loads(data.decode("utf-8"))
            payload, payload_bytes, raw = assert_wrapper_signature(wrapper)
            self.assertTrue(openssl_verify_raw(raw, payload_bytes, base64.b64decode(wrapper["signature"])))
            self.assertEqual(raw, app.identity.raw_public_key)
            self.assertEqual(payload["feed_id"], app.feed_id)
            self.assertEqual(payload["build_id"], DEFAULT_BUILD_ID)
            # Status endpoint.
            status, hdrs, data = client.raw("GET", f"/u/{app.token}/status")
            self.assertEqual(status, 200)
            self._assert_json_headers(hdrs, len(data))
            body = json.loads(data.decode("utf-8"))
            self.assertEqual(set(body), STATUS_KEYS)
            self.assertEqual(body["schema"], 1)
            self.assertEqual(body["ok"], True)
            self.assertEqual(body["feed_id"], app.feed_id)
            self.assertEqual(body["session"], app.session)
            self.assertEqual(body["phase"], "ready")
            self.assertEqual(body["message"], b.READY_MESSAGE)
            self.assertEqual(body["release"], "v0.1.6")
            self.assertEqual(body["build_id"], DEFAULT_BUILD_ID)
            self.assertEqual(body["target_slot"], "next")
            self.assertEqual(body["bundle_sha256"], self.fx["expected_bundle"])
            self.assertEqual(body["bundle_bytes"], payload["bundle_bytes"])
            self.assertTrue(body["dry_run"])
            self.assertIsNone(body["accepted_at"])
            self.assertIsNone(body["started_at"])
            self.assertIsNone(body["finished_at"])
            self.assertIsNone(body["ack"])
            self.assertIsNone(body["result"])
            self.assertEqual(body["progress"], {"step": 0, "total": 4, "label": b.READY_LABEL})
            self.assertTrue(body["can_apply"])
            self.assertEqual(body["next_steps"], b.READY_NEXT_STEPS)
            self.assertIsNotNone(b.parse_iso_timestamp(body["updated_at"]))
            # No public key material in status.
            self.assertNotIn(app.identity.public_key_b64, data.decode("utf-8"))

    def test_wrong_token_and_unknown_paths_are_generic_404(self):
        app = self.app
        token = app.token
        bad = "Z" * 32
        paths = [
            "/", "/feed.json", "/status", "/ack", "/index.html", "/u", "/u/", f"/u/{token}",
            f"/u/{token}/", f"/u/{token}/feed.json/", f"/u/{token}/feed.json?x=1",
            f"/u/{token}/feed.json#frag", f"/u/{token}/../status", f"/u/{bad}/feed.json",
            f"/u/{bad}/status", f"/u/{token}x/status", f"/u/{token}/unknown",
            f"/u/{token}/feed.json%20",
        ]
        # Direct dispatch is stricter than http.server, which may normalize a
        # leading "//" before the handler sees the request target.
        self.assertEqual(app.dispatch("GET", f"//u/{token}/status")[0], 404)
        with running_server(app) as client:
            for path in paths:
                with self.subTest(path=path):
                    status, hdrs, data = client.raw("GET", path)
                    self.assertEqual(status, 404, data)
                    self._assert_json_headers(hdrs, len(data))
                    self.assertEqual(json.loads(data.decode("utf-8")), {"ok": False, "error": "not found"})
            for path in (f"/u/{bad}/ack", f"/u/{bad}/status"):
                with self.subTest(method="POST", path=path):
                    status, hdrs, data = client.raw("POST", path, body=b"{}", headers={"Content-Type": "application/json"})
                    self.assertEqual(status, 404, data)
                    self.assertEqual(json.loads(data.decode("utf-8")), {"ok": False, "error": "not found"})
            # Wrong method on wrong token still 404 (token checked first).
            status, _, data = client.raw("PUT", f"/u/{bad}/status")
            self.assertEqual(status, 404)
            self.assertEqual(json.loads(data.decode("utf-8")), {"ok": False, "error": "not found"})

    def test_method_rejections(self):
        app = self.app
        with running_server(app) as client:
            cases = [
                ("POST", f"/u/{app.token}/feed.json"),
                ("POST", f"/u/{app.token}/status"),
                ("GET", f"/u/{app.token}/ack"),
                ("PUT", f"/u/{app.token}/status"),
                ("PUT", f"/u/{app.token}/ack"),
                ("DELETE", f"/u/{app.token}/feed.json"),
                ("PATCH", f"/u/{app.token}/ack"),
                ("OPTIONS", f"/u/{app.token}/feed.json"),
                ("TRACE", f"/u/{app.token}/status"),
            ]
            for method, path in cases:
                with self.subTest(method=method, path=path):
                    status, hdrs, data = client.raw(method, path)
                    self.assertEqual(status, 405, data)
                    self._assert_json_headers(hdrs, len(data))
                    self.assertEqual(json.loads(data.decode("utf-8")),
                                     {"ok": False, "error": "method not allowed"})
            status, hdrs, data = client.raw("HEAD", f"/u/{app.token}/feed.json")
            self.assertEqual(status, 405)
            self.assertEqual(data, b"")
            self.assertEqual(hdrs.get("content-type"), "application/json; charset=utf-8")
        # No state change from rejected requests.
        self.assertEqual(app.status()["phase"], "ready")
        self.assertEqual(app.status()["phase"], "ready")
        self.assertEqual(len(app.phase_history), 1)

    def test_bad_json_oversized_and_body_limits(self):
        app = self.app
        ack_path = f"/u/{app.token}/ack"
        valid_ack = make_ack(app.payload)
        with running_server(app) as client:
            for label, raw_body in [
                ("empty", b""),
                ("not-json", b"not json at all"),
                ("array", b"[1, 2]"),
                ("string", b'"hello"'),
                ("invalid-utf8", b"\xff\xfe\x00"),
            ]:
                with self.subTest(label=label):
                    status, hdrs, data = client.raw(
                        "POST", ack_path, body=raw_body, headers={"Content-Type": "application/json"}
                    )
                    self.assertEqual(status, 400, data)
                    self._assert_json_headers(hdrs, len(data))
                    obj = json.loads(data.decode("utf-8"))
                    self.assertFalse(obj["ok"])
                    self.assertFalse(obj["reboot"])
                    self.assertTrue(obj["dry_run"])
            # Exactly 16 KiB is allowed through the parser (then fails as JSON).
            status, hdrs, data = client.raw(
                "POST", ack_path, body=b" " * 16384, headers={"Content-Type": "application/json"}
            )
            self.assertEqual(status, 400, data)
            # Wrong schema values.
            for schema in (2, 0, True, "1"):
                ack = copy.deepcopy(valid_ack)
                ack["schema"] = schema
                status, _, parsed, _ = client.json("POST", ack_path, ack)
                self.assertEqual(status, 400, parsed)
                self.assertFalse(parsed["ok"])
            # Raw HTTP edge cases: missing/invalid Content-Length, oversized body.
            raw_missing_cl = (
                f"POST {ack_path} HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n"
            ).encode("ascii")
            status, hdrs, body = raw_response_status_body(raw_http(client.port, raw_missing_cl))
            self.assertEqual(status, 400, body)
            self._assert_json_headers(hdrs, len(body))
            self.assertFalse(json.loads(body)["ok"])
            raw_bad_cl = (
                f"POST {ack_path} HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Length: abc\r\n"
                "Connection: close\r\n\r\n"
            ).encode("ascii")
            status, hdrs, body = raw_response_status_body(raw_http(client.port, raw_bad_cl))
            self.assertEqual(status, 400, body)
            self._assert_json_headers(hdrs, len(body))
            raw_too_big = (
                f"POST {ack_path} HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Length: 20000\r\n"
                "Connection: close\r\n\r\n"
            ).encode("ascii")
            status, hdrs, body = raw_response_status_body(raw_http(client.port, raw_too_big))
            self.assertEqual(status, 413, body)
            self._assert_json_headers(hdrs, len(body))
            obj = json.loads(body)
            self.assertFalse(obj["ok"])
            self.assertFalse(obj["reboot"])
            self.assertFalse(obj["dry_run"] is True and obj["ok"])
            # Oversized body on a wrong token still gets generic 404.
            raw_wrong_token = (
                f"POST /u/{'Q' * 32}/ack HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Length: 20000\r\n"
                "Connection: close\r\n\r\n"
            ).encode("ascii")
            status, _, body = raw_response_status_body(raw_http(client.port, raw_wrong_token))
            self.assertEqual(status, 404, body)
            self.assertEqual(json.loads(body), {"ok": False, "error": "not found"})
            # Direct dispatch also enforces the limit.
            status, obj = app.dispatch("POST", ack_path, body=b"x" * 16385)
            self.assertEqual(status, 413)
        self.assertEqual(app.status()["phase"], "ready")
        self.assertEqual(app.phase_history, ["ready"])

    def test_ack_validation_errors(self):
        app = self.app
        ack_path = f"/u/{app.token}/ack"
        base = make_ack(app.payload)
        cases = []

        def case(name, mutate, expected):
            ack = copy.deepcopy(base)
            mutate(ack)
            cases.append((name, ack, expected))

        case("wrong-feed", lambda a: a.__setitem__("feed_id", "0" * 32), 409)
        case("wrong-bundle", lambda a: a.__setitem__("bundle_sha256", "0" * 64), 409)
        case("missing-feed", lambda a: a.pop("feed_id"), 409)
        case("missing-bundle", lambda a: a.pop("bundle_sha256"), 409)
        case("feed-not-string", lambda a: a.__setitem__("feed_id", 123), 409)
        case("bundle-null", lambda a: a.__setitem__("bundle_sha256", None), 409)
        case("wrong-app", lambda a: a["app"].__setitem__("bundle_id", "org.example.evil"), 403)
        case("missing-app", lambda a: a.pop("app"), 403)
        case("app-not-object", lambda a: a.__setitem__("app", "x"), 403)
        case("wrong-app-feed-priority", lambda a: (a.__setitem__("feed_id", "0" * 32),
                                                   a["app"].__setitem__("bundle_id", "evil")), 409)
        case("missing-device", lambda a: a.pop("device"), 400)
        case("device-list", lambda a: a.__setitem__("device", []), 400)
        case("device-null", lambda a: a.__setitem__("device", None), 400)
        with running_server(app) as client:
            for name, ack, expected in cases:
                with self.subTest(name=name):
                    status, hdrs, parsed, data = client.json("POST", ack_path, ack)
                    self.assertEqual(status, expected, (name, parsed, data))
                    self._assert_json_headers(hdrs, len(data))
                    self.assertFalse(parsed["ok"])
                    self.assertFalse(parsed["reboot"])
                    self.assertTrue(parsed["error"])
        # No error ack may transition the session.
        self.assertEqual(app.status()["phase"], "ready")
        self.assertEqual(app.phase_history, ["ready"])
        self.assertIsNone(app.status()["ack"])
        self.assertEqual(self.fx["state_path"].read_bytes(), self.state_before)

    def test_dry_run_ack_duplicate_status_and_secret_scan(self):
        app = self.app
        token = app.token
        responses: list[tuple[str, bytes]] = []
        with running_server(app) as client:
            ack_path = f"/u/{token}/ack"
            status, hdrs, parsed, data = client.json("POST", ack_path, make_ack(app.payload))
            self.assertEqual(status, 200, data)
            self._assert_json_headers(hdrs, len(data))
            responses.append(("ack", data))
            self.assertEqual(set(parsed), {"ok", "accepted", "duplicate", "dry_run", "reboot", "feed_id",
                                          "apply_id", "ack_timeout_s", "message", "status"})
            self.assertEqual(parsed["ok"], True)
            self.assertEqual(parsed["accepted"], True)
            self.assertEqual(parsed["duplicate"], False)
            self.assertEqual(parsed["dry_run"], True)
            self.assertEqual(parsed["reboot"], False)
            self.assertEqual(parsed["feed_id"], app.feed_id)
            self.assertRegex(parsed["apply_id"], r"^[0-9a-f]{16}$")
            self.assertEqual(parsed["ack_timeout_s"], 900)
            self.assertIsInstance(parsed["ack_timeout_s"], int)
            self.assertEqual(parsed["message"], b.DRY_RUN_ACK_MESSAGE)
            st = parsed["status"]
            self.assertEqual(set(st), STATUS_KEYS)
            self.assertEqual(st["phase"], "dry_run")
            self.assertEqual(st["message"], b.DRY_RUN_STATUS_MESSAGE)
            self.assertTrue(st["dry_run"])
            self.assertFalse(st["can_apply"])
            self.assertEqual(st["progress"], {"step": 1, "total": 4, "label": b.DRY_RUN_LABEL})
            self.assertEqual(st["next_steps"], b.DRY_RUN_NEXT_STEPS)
            self.assertIsNotNone(st["accepted_at"])
            self.assertIsNotNone(st["finished_at"])
            self.assertIsNone(st["started_at"])
            self.assertIsNone(st["result"])
            ack_info = st["ack"]
            self.assertEqual(ack_info["app"], {"bundle_id": APP_BUNDLE, "version": "0.1.6", "build": "1"})
            self.assertEqual(ack_info["device"], {
                "os_version": "27.0.1", "os_build": "24A446",
                "kernel_build_id": DEFAULT_BUILD_ID, "boot": "ramdisk", "power_available": True,
            })
            self.assertIsNotNone(b.parse_iso_timestamp(ack_info["received_at"]))

            # Duplicate ack: no second transition, same apply id, never reboot.
            status, hdrs, parsed2, data2 = client.json("POST", ack_path, make_ack(app.payload))
            self.assertEqual(status, 200, data2)
            responses.append(("ack2", data2))
            self.assertEqual(parsed2["ok"], True)
            self.assertEqual(parsed2["accepted"], True)
            self.assertEqual(parsed2["duplicate"], True)
            self.assertEqual(parsed2["dry_run"], True)
            self.assertEqual(parsed2["reboot"], False)
            self.assertEqual(parsed2["apply_id"], parsed["apply_id"])
            self.assertEqual(parsed2["message"], b.DRY_RUN_ACK_MESSAGE)
            self.assertEqual(parsed2["status"]["phase"], "dry_run")
            self.assertEqual(app.phase_history, ["ready", "dry_run"])
            self.assertIsNone(app._worker_thread)

            # Status after dry-run.
            status, hdrs, data = client.raw("GET", f"/u/{token}/status")
            self.assertEqual(status, 200)
            responses.append(("status", data))
            st2 = json.loads(data.decode("utf-8"))
            self.assertEqual(st2["phase"], "dry_run")
            self.assertFalse(st2["can_apply"])
            self.assertEqual(st2["ack"], ack_info)
            # Feed remains immutable and signed after the ack.
            status, _, data = client.raw("GET", f"/u/{token}/feed.json")
            self.assertEqual(status, 200)
            responses.append(("feed", data))
            wrapper = json.loads(data.decode("utf-8"))
            assert_wrapper_signature(wrapper)
            self.assertEqual(json.loads(base64.b64decode(wrapper["payload"]))["feed_id"], app.feed_id)
            # Error responses for the secret scan.
            status, _, data = client.raw("GET", f"/u/{'X' * 32}/status")
            self.assertEqual(status, 404)
            responses.append(("404", data))
            status, _, data = client.raw("POST", ack_path, body=b"nope")
            self.assertEqual(status, 400)
            responses.append(("400", data))
            status, _, data = client.raw("POST", ack_path, body=ack_bytes(make_ack(app.payload, app={
                "bundle_id": "evil.app", "version": "1", "build": "1"})))
            # phase dry_run is terminal for duplicates; wrong app still 403 (validation first).
            self.assertEqual(status, 403, data)
            responses.append(("403", data))
            status, _, data = client.raw("POST", ack_path, body=ack_bytes(make_ack(app.payload, feed_id="0" * 32)))
            self.assertEqual(status, 409, data)
            responses.append(("409", data))
            status, _, data = client.raw("GET", ack_path)
            self.assertEqual(status, 405)
            responses.append(("405", data))

        # Dry-run must not touch state.json or spawn any worker.
        self.assertEqual(self.fx["state_path"].read_bytes(), self.state_before)
        self.assertIsNone(app._worker_thread)
        # No secrets in any HTTP response body or header.
        private_key = (self.fx["state_dir"] / "bridge" / "identity" / "ecdsa-p256.pem").read_text(encoding="utf-8")
        key_body_line = [ln for ln in private_key.splitlines() if ln and not ln.startswith("-----")][0]
        forbidden = [
            token, "PRIVATE KEY", key_body_line, str(self.fx["state_dir"]), str(self.fx["work"]),
            str(self.fx["root"]), str(self.fx["state_dir"] / "bridge"), "apply.lock",
            "ecdsa-p256.pem", "apply-" + app.session + ".log",
        ]
        user = getpass.getuser()
        hostname = socket.gethostname()
        if len(user) >= 4:
            forbidden.append(user)
        if len(hostname) >= 4:
            forbidden.append(hostname)
        for label, data in responses:
            text = data.decode("utf-8", "replace")
            for secret in forbidden:
                self.assertNotIn(secret, text, f"secret {secret[:20]!r} leaked in {label}")
            for path_fragment in ("/Users/", "/home/", "/private/", "/tmp/", "/var/folders/"):
                self.assertNotIn(path_fragment, text, f"path fragment {path_fragment} in {label}")
        for label, data in responses:
            if label != "feed":
                self.assertNotIn(app.identity.public_key_b64, data.decode("utf-8", "replace"), label)

    def test_initial_applied_over_http_ack_409(self):
        fx = make_fixture(self.root / "applied", applied=True, with_env=True)
        app = make_app(fx, expected_flasher_sha256=fx["flasher_sha"])
        state_before = fx["state_path"].read_bytes()
        with running_server(app) as client:
            status, _, data = client.raw("GET", f"/u/{app.token}/status")
            self.assertEqual(status, 200)
            st = json.loads(data.decode("utf-8"))
            self.assertEqual(st["phase"], "applied")
            self.assertFalse(st["can_apply"])
            self.assertFalse(st["dry_run"])
            self.assertEqual(st["progress"], {"step": 3, "total": 4, "label": b.APPLIED_LABEL})
            self.assertEqual(st["next_steps"], b.APPLIED_NEXT_STEPS)
            self.assertEqual(st["accepted_at"], None)
            self.assertEqual(st["started_at"], None)
            self.assertEqual(st["finished_at"], INSTALL_TIME)
            self.assertEqual(st["result"]["p17_after_full_sha256"], OLD_P17_HASH)
            self.assertEqual(st["result"]["backup_sha256"], "b" * 64)
            self.assertEqual(len(st["result"]["files"]), 6)
            status, hdrs, data = client.raw("POST", f"/u/{app.token}/ack",
                                            body=ack_bytes(make_ack(app.payload)),
                                            headers={"Content-Type": "application/json"})
            self.assertEqual(status, 409, data)
            self._assert_json_headers(hdrs, len(data))
            parsed = json.loads(data.decode("utf-8"))
            self.assertFalse(parsed["ok"])
            self.assertFalse(parsed["reboot"])
            self.assertEqual(parsed.get("phase"), "applied")
            # Feed still served, but no reboot/apply ever starts.
            status, _, data = client.raw("GET", f"/u/{app.token}/feed.json")
            self.assertEqual(status, 200)
            assert_wrapper_signature(json.loads(data.decode("utf-8")))
        self.assertEqual(fx["state_path"].read_bytes(), state_before)
        self.assertIsNone(app._worker_thread)
        self.assertEqual(app.phase_history, ["applied"])


# ---------------------------------------------------------------------------
# Eligibility, package tampering, applied/rebuilt detection, real-mode env
# ---------------------------------------------------------------------------


class EligibilityAndValidationTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.root = Path(self.td.name).resolve()

    def _real_app(self, fx: dict, **kw):
        return make_app(fx, expected_flasher_sha256=fx["flasher_sha"], **kw)

    def test_package_tamper_cases_refused(self):
        def rewrite_sums(fx, fn):
            p = fx["esp"] / "SHA256SUMS.txt"
            lines = p.read_text(encoding="utf-8").splitlines()
            p.write_text("\n".join(fn(lines)) + "\n", encoding="utf-8")

        def flip_kernel(fx):
            p = fx["esp"] / "kernel-next.macho"
            data = bytearray(p.read_bytes())
            data[0] ^= 0xFF
            p.write_bytes(data)

        def extra_file(fx):
            (fx["esp"] / "extra.bin").write_bytes(b"x")

        def extra_dir(fx):
            (fx["esp"] / "nested").mkdir()

        def missing_file(fx):
            (fx["esp"] / "unixnu.toml").unlink()

        def symlink_file(fx):
            p = fx["esp"] / "unixnu.toml"
            p.unlink()
            p.symlink_to(fx["esp"] / "kernel-next.macho")

        def sums_flip(fx):
            rewrite_sums(fx, lambda lines: ["0" * 64 + "  " + lines[0].split(None, 1)[1]] + lines[1:])

        def sums_blank(fx):
            p = fx["esp"] / "SHA256SUMS.txt"
            p.write_text(p.read_text(encoding="utf-8") + "\n", encoding="utf-8")

        def sums_dup(fx):
            rewrite_sums(fx, lambda lines: lines + [lines[0]])

        def sums_path(fx):
            rewrite_sums(fx, lambda lines: ["0" * 64 + "  ../kernel-next.macho"] + lines[1:])

        def sums_unknown(fx):
            rewrite_sums(fx, lambda lines: lines + ["a" * 64 + "  evil.bin"])

        def sums_malformed(fx):
            rewrite_sums(fx, lambda lines: ["deadbeef  kernel-next.macho"] + lines[1:])

        def sums_missing_line(fx):
            rewrite_sums(fx, lambda lines: lines[:-1])

        def state_sha(fx):
            rewrite_state(fx, lambda d: d["stages"]["package"]["files"]["kernel-next.macho"].__setitem__("sha256", "0" * 64))

        def state_bytes(fx):
            def mut(d):
                meta = d["stages"]["package"]["files"]["kernel-next.macho"]
                meta["bytes"] = meta["bytes"] + 1
            rewrite_state(fx, mut)

        def state_sums_sha(fx):
            rewrite_state(fx, lambda d: d["stages"]["package"]["files"]["SHA256SUMS.txt"].__setitem__("sha256", "0" * 64))

        def state_unknown_entry(fx):
            rewrite_state(fx, lambda d: d["stages"]["package"]["files"].__setitem__(
                "evil.bin", {"bytes": 1, "sha256": "a" * 64}))

        def state_files_not_dict(fx):
            rewrite_state(fx, lambda d: d["stages"]["package"].__setitem__("files", "nope"))

        def state_files_entry_not_dict(fx):
            rewrite_state(fx, lambda d: d["stages"]["package"]["files"].__setitem__("kernel-next.macho", "nope"))

        def state_files_missing_bytes(fx):
            rewrite_state(fx, lambda d: d["stages"]["package"]["files"]["kernel-next.macho"].pop("bytes"))

        def package_status_failed(fx):
            rewrite_state(fx, lambda d: d["stages"]["package"].__setitem__("status", "failed"))

        def package_stage_missing(fx):
            rewrite_state(fx, lambda d: d["stages"].pop("package"))

        def esp_missing(fx):
            shutil.rmtree(fx["esp"])

        def esp_override_missing(fx):
            rewrite_state(fx, lambda d: d["stages"]["package"].__setitem__("esp_update", "/nonexistent/esp"))

        cases = [
            ("byte-flip", flip_kernel),
            ("extra-file", extra_file),
            ("extra-dir", extra_dir),
            ("missing-file", missing_file),
            ("symlink-file", symlink_file),
            ("sums-hash-mismatch", sums_flip),
            ("sums-blank-line", sums_blank),
            ("sums-duplicate", sums_dup),
            ("sums-path-name", sums_path),
            ("sums-unknown-name", sums_unknown),
            ("sums-malformed", sums_malformed),
            ("sums-missing-line", sums_missing_line),
            ("state-sha-mismatch", state_sha),
            ("state-bytes-mismatch", state_bytes),
            ("state-sums-mismatch", state_sums_sha),
            ("state-unknown-entry", state_unknown_entry),
            ("state-files-not-dict", state_files_not_dict),
            ("state-entry-not-dict", state_files_entry_not_dict),
            ("state-missing-bytes", state_files_missing_bytes),
            ("package-status-failed", package_status_failed),
            ("package-stage-missing", package_stage_missing),
            ("esp-missing", esp_missing),
            ("esp-override-missing", esp_override_missing),
        ]
        for name, mutate in cases:
            with self.subTest(name=name):
                fx = make_fixture(self.root / name)
                mutate(fx)
                with self.assertRaises(b.RefusedError) as ctx:
                    make_app(fx, no_apply=True)
                self.assertEqual(ctx.exception.exit_code, 3)

        # Subset of the six in stages.package.files that matches disk is fine,
        # and an older state without stages.package.files is also fine.
        fx = make_fixture(self.root / "state-subset")
        rewrite_state(fx, lambda d: d["stages"]["package"]["files"].pop("SHA256SUMS.txt"))
        self.assertEqual(make_app(fx, no_apply=True).package.bundle_sha256, fx["expected_bundle"])
        fx = make_fixture(self.root / "state-no-files")
        rewrite_state(fx, lambda d: d["stages"]["package"].pop("files"))
        self.assertEqual(make_app(fx, no_apply=True).package.bundle_sha256, fx["expected_bundle"])

    def test_first_time_gate_matrix(self):
        # Fresh first-time install: no first boot -> refused even in dry-run.
        fx = make_fixture(self.root / "fresh", flow="first-time", first_boot_done=False)
        for no_apply in (True, False):
            with self.subTest(no_apply=no_apply):
                with self.assertRaises(b.RefusedError) as ctx:
                    make_app(fx, no_apply=no_apply)
                self.assertIn("first-time", str(ctx.exception))
                self.assertIn("首次启动", str(ctx.exception))
        # first_boot_done truthy -> allowed.
        fx = make_fixture(self.root / "booted", flow="first-time", first_boot_done=True)
        app = make_app(fx, no_apply=True)
        self.assertEqual(app.phase, "ready")
        # first_boot_done false but install mode next-upgrade + done -> allowed.
        fx = make_fixture(
            self.root / "next-done", flow="first-time", first_boot_done=False,
            install=make_install_stage(completed_at=INSTALL_TIME),
            package_completed_at="2026-12-31T00:50:00+08:00",
        )
        app = make_app(fx, no_apply=True)
        self.assertEqual(app.phase, "ready")
        self.assertTrue(app.status()["can_apply"])
        # done via first-time mode (not next-upgrade) does not satisfy flow gate.
        fx = make_fixture(
            self.root / "done-other-mode", flow="first-time", first_boot_done=False,
            install=make_install_stage(completed_at=INSTALL_TIME, mode="first-time"),
        )
        with self.assertRaises(b.RefusedError):
            make_app(fx, no_apply=True)
        # Missing / unknown flow refused.
        for name, flow in (("none", None), ("other", "upgrade-ish")):
            fx = make_fixture(self.root / name, flow=flow)
            with self.assertRaises(b.RefusedError):
                make_app(fx, no_apply=True)
        # Upgrade flow allowed (ready with fresh state).
        fx = make_fixture(self.root / "upgrade", flow="upgrade")
        self.assertEqual(make_app(fx, no_apply=True).phase, "ready")

    def test_applied_detection_matrix(self):
        # Default applied: package <= install -> applied and non-applicable.
        fx = make_fixture(self.root / "applied", applied=True, with_env=True)
        before = fx["state_path"].read_bytes()
        app = self._real_app(fx)
        st = app.status()
        self.assertEqual(st["phase"], "applied")
        self.assertFalse(st["can_apply"])
        self.assertFalse(st["dry_run"])
        self.assertEqual(st["message"], b.APPLIED_INITIAL_MESSAGE)
        self.assertEqual(st["progress"], {"step": 3, "total": 4, "label": b.APPLIED_LABEL})
        self.assertEqual(st["next_steps"], b.APPLIED_NEXT_STEPS)
        self.assertIsNone(st["accepted_at"])
        self.assertIsNone(st["started_at"])
        self.assertEqual(st["finished_at"], INSTALL_TIME)
        self.assertEqual(st["result"]["p17_after_full_sha256"], OLD_P17_HASH)
        self.assertEqual(st["result"]["backup_sha256"], "b" * 64)
        self.assertEqual(st["result"]["cold_verified_files"], 6)
        self.assertEqual(st["result"]["slot"], "next")
        self.assertEqual(len(st["result"]["files"]), 6)
        self.assertEqual(app.phase_history, ["applied"])
        self.assertEqual(app.progress_history, [b.APPLIED_LABEL])
        self.assertFalse(app.payload["dry_run"])
        self.assertEqual(fx["state_path"].read_bytes(), before)
        status, body = app_ack(app)
        self.assertEqual(status, 409)
        self.assertFalse(body["ok"])
        self.assertFalse(body["reboot"])
        self.assertEqual(body.get("phase"), "applied")
        self.assertIsNone(app._worker_thread)
        self.assertEqual(app.phase_history, ["applied"])
        st_text = json.dumps(app.status(), ensure_ascii=False)
        self.assertNotIn(str(fx["state_dir"]), st_text)
        self.assertNotIn("/Users/", st_text)
        self.assertNotIn("/host/secret", st_text)

        # Equal timestamps count as applied (<=).
        fx = make_fixture(self.root / "equal", applied=True, with_env=True,
                          install_completed_at=PKG_TIME, package_completed_at=PKG_TIME)
        self.assertEqual(self._real_app(fx).phase, "applied")

        # Package rebuilt after install -> ready and re-applicable.
        fx = make_fixture(self.root / "rebuilt", applied=True, with_env=True,
                          install_completed_at=INSTALL_TIME,
                          package_completed_at="2026-12-31T00:50:00+08:00")
        app = self._real_app(fx)
        st = app.status()
        self.assertEqual(st["phase"], "ready")
        self.assertTrue(st["can_apply"])
        self.assertIsNone(st["result"])
        self.assertIsNone(st["finished_at"])
        self.assertIsNone(app.applied_warning)

        # install done without p17 hash -> not treated as applied.
        fx = make_fixture(self.root / "no-hash", applied=True, with_env=True)
        rewrite_state(fx, lambda d: d["stages"]["install"].pop("p17_after_full_sha256"))
        app = self._real_app(fx)
        self.assertEqual(app.phase, "ready")
        self.assertIsNone(app.applied_warning)

        # Missing/unparseable timestamps -> not applied, with a warning.
        fx = make_fixture(self.root / "no-pkg-time", applied=True, with_env=True)
        rewrite_state(fx, lambda d: d["stages"]["package"].pop("completed_at"))
        app = self._real_app(fx)
        self.assertEqual(app.phase, "ready")
        self.assertIsNotNone(app.applied_warning)
        fx = make_fixture(self.root / "bad-inst-time", applied=True, with_env=True)
        rewrite_state(fx, lambda d: d["stages"]["install"].__setitem__("completed_at", "not-a-date"))
        app = self._real_app(fx)
        self.assertEqual(app.phase, "ready")
        self.assertIsNotNone(app.applied_warning)

        # --allow-reapply forces ready even for an applied package.
        fx = make_fixture(self.root / "reapply", applied=True, with_env=True)
        app = self._real_app(fx, allow_reapply=True)
        st = app.status()
        self.assertEqual(st["phase"], "ready")
        self.assertTrue(st["can_apply"])
        self.assertIsNone(st["result"])
        self.assertTrue(app.config.allow_reapply)
        # --no-apply also starts ready even when the package is applied.
        fx = make_fixture(self.root / "dry-applied", applied=True)
        app = make_app(fx, no_apply=True)
        st = app.status()
        self.assertEqual(st["phase"], "ready")
        self.assertTrue(st["can_apply"])
        self.assertTrue(st["dry_run"])

        # First-time-origin completed devices: applied detection still applies.
        fx = make_fixture(self.root / "ft-applied", flow="first-time", first_boot_done=True,
                          applied=True, with_env=True)
        self.assertEqual(self._real_app(fx).phase, "applied")
        fx = make_fixture(self.root / "ft-next-done", flow="first-time", first_boot_done=False,
                          applied=True, with_env=True)
        self.assertEqual(self._real_app(fx).phase, "applied")
        fx = make_fixture(self.root / "ft-reapply", flow="first-time", first_boot_done=True,
                          applied=True, with_env=True)
        self.assertEqual(self._real_app(fx, allow_reapply=True).phase, "ready")

    def test_real_env_requirements(self):
        # Full env passes.
        fx = make_fixture(self.root / "ok", with_env=True)
        app = self._real_app(fx)
        self.assertIsNotNone(app.runtime_env)
        self.assertEqual(app.runtime_env.work, fx["work"].resolve())
        # Missing work dir refuses real mode; dry-run ignores env.
        shutil.rmtree(fx["work"])
        with self.assertRaises(b.RefusedError):
            self._real_app(fx)
        self.assertEqual(make_app(fx, no_apply=True).phase, "ready")
        # Completely env-less fixture is fine for --no-apply but not real mode.
        fx2 = make_fixture(self.root / "noenv")
        shutil.rmtree(fx2["work"])
        self.assertEqual(make_app(fx2, no_apply=True).phase, "ready")
        with self.assertRaises(b.RefusedError):
            self._real_app(fx2)
        # Missing flasher dir.
        fx = make_fixture(self.root / "no-flasher", with_env=True)
        shutil.rmtree(fx["flasher"])
        with self.assertRaises(b.RefusedError):
            self._real_app(fx)
        self.assertEqual(make_app(fx, no_apply=True).phase, "ready")
        # Wrong pinned flasher hash (CLI default pin) must refuse.
        fx = make_fixture(self.root / "bad-pin", with_env=True)
        with self.assertRaises(b.RefusedError) as ctx:
            make_app(fx, expected_flasher_sha256=b.FLASHER_APPLY_SHA256)
        self.assertIn("SHA-256", str(ctx.exception))
        # Missing required flasher helper script.
        fx = make_fixture(self.root / "no-preflight", with_env=True)
        (fx["flasher"] / b.FLASHER_SCRIPT_DIR / "preflight_check.py").unlink()
        with self.assertRaises(b.RefusedError) as ctx:
            self._real_app(fx)
        self.assertIn("preflight_check.py", str(ctx.exception))
        # Release directory resolution: absent -> refuse; download fallback -> warn/allow.
        fx = make_fixture(self.root / "no-release", with_env=True)
        shutil.rmtree(fx["release_dir"])
        with mock.patch.object(b, "_resolve_release_dir", return_value=(None, None)):
            with self.assertRaises(b.RefusedError) as ctx:
                self._real_app(fx)
            self.assertIn("release", str(ctx.exception))
        with mock.patch.object(b, "_resolve_release_dir", return_value=(None, "需联网下载 release")):
            app = self._real_app(fx)
            self.assertIsNone(app.runtime_env.release_dir)
            self.assertTrue(any("需联网下载 release" in w for w in app.warnings))
            self.assertNotIn("需联网下载 release", json.dumps(app.status(), ensure_ascii=False))
            self.assertNotIn("需联网下载 release", json.dumps(app.wrapper, ensure_ascii=False))
        # --work override must match state.work.
        fx = make_fixture(self.root / "work-mismatch", with_env=True)
        other = self.root / "other-work"
        other.mkdir()
        with self.assertRaises(b.UsageError):
            make_app(fx, no_apply=True, work=other)
        self.assertEqual(make_app(fx, no_apply=True, work=fx["work"]).work_dir, fx["work"].resolve())
        fx = make_fixture(self.root / "work-real", with_env=True)
        self.assertEqual(self._real_app(fx, work=fx["work"]).work_dir, fx["work"].resolve())

    def test_applied_initial_status_has_no_secret_even_in_json(self):
        fx = make_fixture(self.root / "applied", applied=True, with_env=True)
        app = self._real_app(fx)
        for blob in (app.status(), app.feed_response(), app.summary()):
            text = json.dumps(blob, ensure_ascii=False)
            self.assertNotIn(app.token, text)
            self.assertNotIn("PRIVATE KEY", text)
            self.assertNotIn("ecdsa-p256.pem", text)
            self.assertNotIn(str(fx["state_dir"] / "bridge"), text)


# ---------------------------------------------------------------------------
# Apply worker (fake adb + fake installer; real env fixture, no device)
# ---------------------------------------------------------------------------


class WorkerApplyTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.root = Path(self.td.name).resolve()
        self.fx = make_fixture(self.root / "fx", with_env=True)

    def test_success_phase_transitions_result_and_logs(self):
        out = io.StringIO()
        app, adb, inst = make_worker_app(
            self.root, self.fx, adb_cfg={"ready_after": 2}, echo=True, stdout=out,
        )
        status, resp = app_ack(app)
        self.assertEqual(status, 200, resp)
        self.assertTrue(resp["ok"])
        self.assertTrue(resp["accepted"])
        self.assertFalse(resp["duplicate"])
        self.assertFalse(resp["dry_run"])
        self.assertTrue(resp["reboot"])
        self.assertEqual(resp["message"], b.ACK_MESSAGE)
        self.assertRegex(resp["apply_id"], r"^[0-9a-f]{16}$")
        self.assertEqual(resp["ack_timeout_s"], 2)
        self.assertEqual(resp["status"]["phase"], "accepted")
        self.assertEqual(resp["status"]["progress"],
                         {"step": 1, "total": 4, "label": b.ACCEPTED_LABEL})
        self.assertFalse(resp["status"]["can_apply"])
        self.assertIsNotNone(resp["status"]["accepted_at"])
        self.assertIsNone(resp["status"]["started_at"])

        st = finish_worker(app)
        self.assertEqual(st["phase"], "applied")
        self.assertEqual(app.phase_history, ["ready", "accepted", "waiting_device", "applying", "applied"])
        self.assertEqual(app.progress_history, [
            b.READY_LABEL, b.ACCEPTED_LABEL, b.WAITING_LABEL, b.APPLYING_LABEL,
            b.WRITE_LABEL, b.BACKUP_LABEL, b.WRITE_LABEL, b.READBACK_LABEL,
            b.FINISHING_LABEL, b.APPLIED_LABEL,
        ])
        self.assertEqual(st["message"], b.APPLIED_MESSAGE)
        self.assertEqual(st["progress"], {"step": 3, "total": 4, "label": b.APPLIED_LABEL})
        self.assertEqual(st["next_steps"], b.APPLIED_NEXT_STEPS)
        self.assertFalse(st["can_apply"])
        self.assertFalse(st["dry_run"])
        self.assertIsNotNone(st["accepted_at"])
        self.assertIsNotNone(st["started_at"])
        self.assertIsNotNone(st["finished_at"])
        self.assertIsNotNone(st["updated_at"])
        self.assertEqual(st["ack"]["app"]["bundle_id"], APP_BUNDLE)
        result = st["result"]
        self.assertEqual(result["p17_after_full_sha256"], NEW_P17_HASH)
        self.assertEqual(result["backup_sha256"], BACKUP_HASH)
        self.assertEqual(result["cold_verified_files"], 6)
        self.assertEqual(result["slot"], "next")
        expected_files = [
            {"name": n, "bytes": self.fx["meta"][n]["bytes"], "sha256": self.fx["meta"][n]["sha256"]}
            for n in sorted(REQUIRED_FILES)
        ]
        self.assertEqual(result["files"], expected_files)
        result_text = json.dumps(st, ensure_ascii=False)
        for forbidden in ("/host/secret", "private-secret-backup", str(self.fx["state_dir"]),
                          str(self.fx["work"]), str(self.root), app.token, "PRIVATE KEY",
                          "ecdsa-p256.pem", "apply.lock"):
            self.assertNotIn(forbidden, result_text)
        # Installer ran exactly once with the injected command; cwd is state dir.
        invocations = installer_invocations(inst)
        self.assertEqual(len(invocations), 1)
        self.assertEqual(invocations[0]["argv"][1], str(inst["config"]))
        self.assertEqual(Path(invocations[0]["cwd"]).resolve(), self.fx["state_dir"])
        # State was advanced by the installer (bridge never writes state.json).
        doc = json.loads(self.fx["state_path"].read_text(encoding="utf-8"))
        self.assertEqual(doc["stages"]["install"]["status"], "done")
        self.assertEqual(doc["stages"]["install"]["p17_after_full_sha256"], NEW_P17_HASH)
        # Raw apply log is bridge-owned and 0600; status never includes it.
        log_path = app.bridge_dir / f"apply-{app.session}.log"
        self.assertTrue(log_path.is_file())
        self.assertEqual(stat.S_IMODE(log_path.stat().st_mode), 0o600)
        log_text = log_path.read_text(encoding="utf-8")
        self.assertIn("备份 p17", log_text)
        self.assertIn("Next 槽升级完成", log_text)
        self.assertNotIn(app.token, log_text)
        # Terminal output has Chinese progress lines and no token/private key.
        text = out.getvalue()
        for marker in ("[确认]", "[等待]", "[设备]", "[写入]", "[完成]", "备份 p17", "Next 槽升级完成"):
            self.assertIn(marker, text)
        self.assertNotIn(app.token, text)
        self.assertNotIn("PRIVATE KEY", text)
        # Bridge keeps serving after apply; feed remains available, ack is 409.
        self.assertEqual(fetch_feed_direct(app)[1]["feed_id"], app.feed_id)
        status, body = app_ack(app)
        self.assertEqual(status, 409)
        self.assertEqual(body.get("phase"), "applied")
        self.assertFalse(body["reboot"])
        self.assertEqual(app.phase_history, ["ready", "accepted", "waiting_device", "applying", "applied"])
        self.assertEqual(len(installer_invocations(inst)), 1)

    def test_duplicate_ack_in_accepted_phase_returns_reboot_true(self):
        app, adb, inst = make_worker_app(self.root, self.fx)
        started = threading.Event()
        release = threading.Event()
        calls = []

        def blocking_worker():
            calls.append("entered")
            started.set()
            release.wait(5)

        app._run_worker = blocking_worker
        status, resp = app_ack(app)
        self.assertEqual(status, 200)
        self.assertTrue(resp["reboot"])
        self.assertTrue(started.wait(3))
        self.assertEqual(app.status()["phase"], "accepted")
        status, resp2 = app_ack(app)
        self.assertEqual(status, 200, resp2)
        self.assertTrue(resp2["ok"])
        self.assertTrue(resp2["accepted"])
        self.assertTrue(resp2["duplicate"])
        self.assertTrue(resp2["reboot"])
        self.assertFalse(resp2["dry_run"])
        self.assertEqual(resp2["apply_id"], resp["apply_id"])
        self.assertEqual(resp2["message"], b.ACK_MESSAGE)
        self.assertEqual(resp2["status"]["phase"], "accepted")
        self.assertEqual(calls, ["entered"])
        release.set()
        self.assertTrue(app.join_worker(3))
        self.assertEqual(app.phase_history, ["ready", "accepted"])
        self.assertEqual(installer_invocations(inst), [])

    def test_duplicate_ack_while_waiting_keeps_reboot_and_cancel_is_safe(self):
        app, adb, inst = make_worker_app(
            self.root, self.fx, adb_cfg={"ready_after": 1000}, ack_timeout=5.0, poll=0.01,
        )
        status, resp = app_ack(app)
        self.assertEqual(status, 200)
        self.assertTrue(resp["reboot"])
        wait_for(lambda: app.phase == "waiting_device", desc="waiting_device")
        status, resp2 = app_ack(app)
        self.assertEqual(status, 200, resp2)
        self.assertTrue(resp2["duplicate"])
        self.assertTrue(resp2["reboot"])
        self.assertTrue(resp2["accepted"])
        self.assertEqual(resp2["apply_id"], resp["apply_id"])
        self.assertEqual(resp2["message"], b.ACK_MESSAGE)
        self.assertEqual(resp2["status"]["phase"], "waiting_device")
        self.assertEqual(resp2["status"]["progress"],
                         {"step": 1, "total": 4, "label": b.WAITING_LABEL})
        self.assertEqual(app.phase_history, ["ready", "accepted", "waiting_device"])
        # Ctrl-C before any write: cancel the pre-write wait safely.
        self.assertEqual(app.initiate_shutdown(), "wait")
        self.assertTrue(app.join_worker(5))
        st = app.status()
        self.assertEqual(st["phase"], "failed")
        self.assertIn("已取消", st["message"])
        self.assertEqual(st["progress"]["label"], "已取消")
        self.assertEqual(st["next_steps"], b.FAILED_NEXT_STEPS)
        self.assertIsNotNone(st["finished_at"])
        self.assertFalse(st["can_apply"])
        self.assertEqual(app.phase_history, ["ready", "accepted", "waiting_device", "failed"])
        self.assertEqual(installer_invocations(inst), [])
        self.assertFalse((app.bridge_dir / "apply.lock").exists())
        self.assertFalse((app.bridge_dir / f"apply-{app.session}.log").exists())
        status, body = app_ack(app)
        self.assertEqual(status, 409)
        self.assertEqual(body.get("phase"), "failed")

    def test_timeout_waiting_for_device(self):
        app, adb, inst = make_worker_app(
            self.root, self.fx, adb_cfg={"ready_after": 1000}, ack_timeout=0.12, poll=0.01,
        )
        start = time.monotonic()
        status, resp = app_ack(app)
        self.assertEqual(status, 200)
        st = finish_worker(app)
        elapsed = time.monotonic() - start
        self.assertEqual(st["phase"], "timeout")
        self.assertIn("超时", st["message"])
        self.assertIn("0.12", st["message"])
        self.assertIn("ColorOS", st["message"])
        self.assertEqual(st["progress"], {"step": 1, "total": 4, "label": "等待超时"})
        self.assertEqual(st["next_steps"], b.TIMEOUT_NEXT_STEPS)
        self.assertFalse(st["can_apply"])
        self.assertIsNone(st["result"])
        self.assertIsNotNone(st["accepted_at"])
        self.assertIsNone(st["started_at"])
        self.assertIsNotNone(st["finished_at"])
        self.assertEqual(app.phase_history, ["ready", "accepted", "waiting_device", "timeout"])
        self.assertEqual(installer_invocations(inst), [])
        self.assertGreaterEqual(elapsed, 0.1)
        self.assertLess(elapsed, 4.0)
        status, body = app_ack(app)
        self.assertEqual(status, 409)
        self.assertEqual(body.get("phase"), "timeout")
        self.assertEqual(fetch_feed_direct(app)[1]["feed_id"], app.feed_id)

    def test_wrong_device_fails_immediately_without_write(self):
        app, adb, inst = make_worker_app(
            self.root, self.fx,
            adb_cfg={"model": "OTHERMODEL", "device": "OTHERDEV", "ready_after": 0},
            ack_timeout=5.0, poll=0.5,
        )
        start = time.monotonic()
        status, resp = app_ack(app)
        self.assertEqual(status, 200)
        st = finish_worker(app)
        elapsed = time.monotonic() - start
        self.assertEqual(st["phase"], "failed")
        self.assertIn("OPD2515", st["message"])
        self.assertIn("OP6548L1", st["message"])
        self.assertIn("OTHERMODEL", st["message"])
        self.assertEqual(st["progress"]["label"], "更新失败")
        self.assertEqual(st["next_steps"], b.FAILED_NEXT_STEPS)
        self.assertIsNone(st["started_at"])
        self.assertLess(elapsed, 2.5, "wrong device must fail immediately, not wait for ack-timeout")
        self.assertEqual(installer_invocations(inst), [])
        self.assertFalse((app.bridge_dir / "apply.lock").exists())
        message = st["message"]
        self.assertNotIn(str(self.fx["state_dir"]), message)
        self.assertNotIn("/Users/", message)
        self.assertNotIn("/tmp/", message)

    def test_battery_gates(self):
        cases = [
            ("low", "level: 12", "failed", ["12%", "30%"]),
            ("unknown", "", "failed", ["电量"]),
            ("boundary", "level: 30", "applied", []),
        ]
        for name, battery, expected_phase, fragments in cases:
            with self.subTest(name=name):
                sub = self.root / name
                sub.mkdir()
                fx = make_fixture(sub / "fx", with_env=True)
                app, adb, inst = make_worker_app(
                    sub, fx, adb_cfg={"battery": battery}, min_battery=30,
                    ack_timeout=1.0, poll=0.01,
                )
                start = time.monotonic()
                status, resp = app_ack(app)
                self.assertEqual(status, 200)
                st = finish_worker(app)
                elapsed = time.monotonic() - start
                self.assertEqual(st["phase"], expected_phase, st)
                for fragment in fragments:
                    self.assertIn(fragment, st["message"])
                if expected_phase == "applied":
                    self.assertEqual(len(installer_invocations(inst)), 1)
                    self.assertEqual(st["result"]["p17_after_full_sha256"], NEW_P17_HASH)
                else:
                    self.assertEqual(installer_invocations(inst), [])
                    self.assertLess(elapsed, 2.5, "battery gate must not wait for ack-timeout")

    def test_no_root_waits_until_timeout(self):
        app, adb, inst = make_worker_app(
            self.root, self.fx, adb_cfg={"root": False}, ack_timeout=0.12, poll=0.01,
        )
        status, resp = app_ack(app)
        self.assertEqual(status, 200)
        st = finish_worker(app)
        self.assertEqual(st["phase"], "timeout")
        self.assertIn("超时", st["message"])
        self.assertEqual(installer_invocations(inst), [])

    def test_multiple_devices_require_serial(self):
        two = [{"serial": "S1", "state": "device"}, {"serial": "S2", "state": "device"}]
        # No serial + multiple devices -> fail clearly immediately.
        sub = self.root / "multi"
        sub.mkdir()
        fx = make_fixture(sub / "fx", with_env=True)
        app, adb, inst = make_worker_app(
            sub, fx, adb_cfg={"devices": two}, ack_timeout=5.0, poll=0.5,
        )
        status, resp = app_ack(app)
        self.assertEqual(status, 200)
        start = time.monotonic()
        st = finish_worker(app)
        self.assertEqual(st["phase"], "failed")
        self.assertIn("多台", st["message"])
        self.assertIn("--serial", st["message"])
        self.assertLess(time.monotonic() - start, 2.5)
        self.assertEqual(installer_invocations(inst), [])
        # With --serial S2 the right device is selected and applied.
        sub2 = self.root / "serial"
        sub2.mkdir()
        fx2 = make_fixture(sub2 / "fx", with_env=True)
        app2, adb2, inst2 = make_worker_app(
            sub2, fx2, adb_cfg={"devices": two}, serial="S2", ack_timeout=1.0, poll=0.01,
        )
        status, resp = app_ack(app2)
        self.assertEqual(status, 200)
        st2 = finish_worker(app2)
        self.assertEqual(st2["phase"], "applied", st2)
        self.assertEqual(len(installer_invocations(inst2)), 1)
        # state.adb_serial is used when --serial is not given.
        sub3 = self.root / "state-serial"
        sub3.mkdir()
        fx3 = make_fixture(sub3 / "fx", with_env=True, state_overrides={"adb_serial": "S2"})
        app3, adb3, inst3 = make_worker_app(
            sub3, fx3, adb_cfg={"devices": two}, ack_timeout=1.0, poll=0.01,
        )
        status, resp = app_ack(app3)
        self.assertEqual(status, 200)
        st3 = finish_worker(app3)
        self.assertEqual(st3["phase"], "applied", st3)
        self.assertEqual(len(installer_invocations(inst3)), 1)

    def test_no_adb_fails_clearly(self):
        app, adb, inst = make_worker_app(
            self.root, self.fx, adb_bin=str(self.root / "missing-adb"), ack_timeout=5.0, poll=0.5,
        )
        status, resp = app_ack(app)
        self.assertEqual(status, 200)
        start = time.monotonic()
        st = finish_worker(app)
        self.assertEqual(st["phase"], "failed")
        self.assertIn("adb", st["message"])
        self.assertLess(time.monotonic() - start, 2.5)
        self.assertEqual(installer_invocations(inst), [])

    def test_default_install_command_and_serial_selection(self):
        real_default = b.default_install_command
        # Auto-selected single device.
        sub = self.root / "auto"
        sub.mkdir()
        fx = make_fixture(sub / "fx", with_env=True)
        adb = write_fake_adb(sub, devices=[{"serial": "AUTO1", "state": "device"}])
        inst = write_fake_installer(sub, fx)
        captured = {}

        def spy(state_dir, work, serial, **kw):
            cmd = real_default(state_dir, work, serial, **kw)
            captured.update(state_dir=state_dir, work=work, serial=serial, cmd=cmd)
            return [sys.executable, str(inst["script"]), str(inst["config"])]

        with mock.patch.object(b, "default_install_command", side_effect=spy):
            app = b.BridgeApp(b.BridgeConfig(
                state_dir=fx["state_dir"], host="127.0.0.1", port=0, echo=False, stdout=io.StringIO(),
                expected_flasher_sha256=fx["flasher_sha"], adb_bin=str(adb),
                ack_timeout=1.0, poll=0.01, apply_timeout=5.0,
            ))
            status, resp = app_ack(app)
            self.assertEqual(status, 200)
            st = finish_worker(app)
        self.assertEqual(st["phase"], "applied", st)
        self.assertEqual(captured["serial"], "AUTO1")
        self.assertEqual(captured["state_dir"], fx["state_dir"])
        self.assertEqual(captured["work"], fx["work"].resolve())
        self.assertEqual(captured["cmd"], [
            sys.executable,
            str(SCRIPT.parent / "opd2515_oneclick_install.py"),
            "install", "--mode", "next", "--confirm-write", "--force-install",
            "--state-dir", str(fx["state_dir"]), "--work", str(fx["work"]), "--serial", "AUTO1",
        ])
        # Explicit --serial wins over state adb_serial and multiple devices.
        sub2 = self.root / "explicit"
        sub2.mkdir()
        fx2 = make_fixture(sub2 / "fx", with_env=True, state_overrides={"adb_serial": "S1"})
        adb2 = write_fake_adb(sub2, devices=[{"serial": "S1", "state": "device"},
                                             {"serial": "S2", "state": "device"}])
        inst2 = write_fake_installer(sub2, fx2)
        captured2 = {}

        def spy2(state_dir, work, serial, **kw):
            cmd = real_default(state_dir, work, serial, **kw)
            captured2.update(state_dir=state_dir, work=work, serial=serial, cmd=cmd)
            return [sys.executable, str(inst2["script"]), str(inst2["config"])]

        with mock.patch.object(b, "default_install_command", side_effect=spy2):
            app2 = b.BridgeApp(b.BridgeConfig(
                state_dir=fx2["state_dir"], host="127.0.0.1", port=0, echo=False, stdout=io.StringIO(),
                expected_flasher_sha256=fx2["flasher_sha"], adb_bin=str(adb2), serial="S2",
                ack_timeout=1.0, poll=0.01, apply_timeout=5.0,
            ))
            status, resp = app_ack(app2)
            self.assertEqual(status, 200)
            st2 = finish_worker(app2)
        self.assertEqual(st2["phase"], "applied", st2)
        self.assertEqual(captured2["serial"], "S2")
        self.assertEqual(captured2["cmd"][-2:], ["--serial", "S2"])

    def test_command_failure_sanitizes_error_line(self):
        out = io.StringIO()
        app, adb, inst = make_worker_app(self.root, self.fx, echo=True, stdout=out)
        user = getpass.getuser()
        err_line = (
            f"ERROR: atomic_upgrade_p17 failed at {self.fx['state_dir']}/esp-update/kernel-next.macho "
            f"for {user}; token={app.token}"
        )
        update_installer_config(
            inst, mode="fail",
            lines=[
                "$ /host/secret/python /skill/opd2515_oneclick_install.py install --force-install",
                "some progress line",
                err_line,
                "cleanup complete",
            ],
        )
        status, resp = app_ack(app)
        self.assertEqual(status, 200)
        st = finish_worker(app)
        self.assertEqual(st["phase"], "failed")
        msg = st["message"]
        self.assertIn("安装失败", msg)
        self.assertIn("退出码 1", msg)
        self.assertIn("atomic_upgrade_p17 failed", msg)
        self.assertLessEqual(len(msg), 300)
        forbidden = [str(self.fx["state_dir"]), str(self.fx["work"]), str(self.root),
                     "/Users/", "/host/secret", "/tmp/", "/private/", app.token,
                     "some progress line", "cleanup complete"]
        if len(user) >= 4:
            forbidden.append(user)
        for forbidden in forbidden:
            self.assertNotIn(forbidden, msg)
        self.assertIn("<路径>", msg)
        self.assertIn("<令牌>", msg)
        self.assertEqual(st["progress"]["label"], "更新失败")
        self.assertEqual(st["next_steps"], b.FAILED_NEXT_STEPS)
        self.assertIsNone(st["result"])
        self.assertIsNotNone(st["finished_at"])
        self.assertFalse(st["can_apply"])
        self.assertEqual(len(installer_invocations(inst)), 1)
        log_path = app.bridge_dir / f"apply-{app.session}.log"
        self.assertTrue(log_path.is_file())
        self.assertEqual(stat.S_IMODE(log_path.stat().st_mode), 0o600)
        raw_log = log_path.read_text(encoding="utf-8")
        self.assertIn("atomic_upgrade_p17 failed at", raw_log)
        self.assertIn("cleanup complete", raw_log)
        self.assertIn("[失败]", out.getvalue())
        status, body = app_ack(app)
        self.assertEqual(status, 409)
        self.assertEqual(body.get("phase"), "failed")
        self.assertEqual(fetch_feed_direct(app)[1]["feed_id"], app.feed_id)

    def test_command_failure_falls_back_to_last_non_empty_line(self):
        sub = self.root / "fallback"
        sub.mkdir()
        fx = make_fixture(sub / "fx", with_env=True)
        app, adb, inst = make_worker_app(sub, fx)
        update_installer_config(
            inst, mode="fail_fallback",
            lines=["$ /host/secret/python /skill/x.py", "", "fatal: device vanished mid-write"],
        )
        status, _ = app_ack(app)
        self.assertEqual(status, 200)
        st = finish_worker(app)
        self.assertEqual(st["phase"], "failed")
        self.assertIn("fatal: device vanished mid-write", st["message"])
        self.assertNotIn("/host/secret", st["message"])
        self.assertNotIn(str(fx["state_dir"]), st["message"])

    def test_rc0_without_state_advancement_fails(self):
        # (a) rc 0 but install stage never reaches done.
        sub = self.root / "not-done"
        sub.mkdir()
        fx = make_fixture(sub / "fx", with_env=True)
        app, adb, inst = make_worker_app(sub, fx, installer_cfg={"mode": "not_advanced"})
        status, _ = app_ack(app)
        self.assertEqual(status, 200)
        st = finish_worker(app)
        self.assertEqual(st["phase"], "failed")
        self.assertIn("非 done", st["message"])
        self.assertEqual(len(installer_invocations(inst)), 1)
        self.assertIsNone(st["result"])

        # (b) rc 0 + status done but completed_at/hash unchanged -> not advanced.
        sub = self.root / "not-advanced"
        sub.mkdir()
        fx = make_fixture(
            sub / "fx", with_env=True, applied=True, install_completed_at=INSTALL_TIME,
            package_completed_at="2026-12-31T00:50:00+08:00",
        )
        app, adb, inst = make_worker_app(sub, fx, installer_cfg={"mode": "not_advanced"})
        self.assertEqual(app.phase, "ready")
        status, _ = app_ack(app)
        self.assertEqual(status, 200)
        st = finish_worker(app)
        self.assertEqual(st["phase"], "failed")
        self.assertIn("未推进", st["message"])
        self.assertEqual(len(installer_invocations(inst)), 1)
        doc = json.loads(fx["state_path"].read_text(encoding="utf-8"))
        self.assertEqual(doc["stages"]["install"]["completed_at"], INSTALL_TIME)
        self.assertEqual(doc["stages"]["install"]["p17_after_full_sha256"], OLD_P17_HASH)

        # (c) rc 0 but install stage status is failed.
        sub = self.root / "status-failed"
        sub.mkdir()
        fx = make_fixture(sub / "fx", with_env=True)
        app, adb, inst = make_worker_app(sub, fx, installer_cfg={"mode": "status_not_done"})
        status, _ = app_ack(app)
        self.assertEqual(status, 200)
        st = finish_worker(app)
        self.assertEqual(st["phase"], "failed")
        self.assertIn("非 done", st["message"])
        self.assertIn("failed", st["message"])

        # (d) rc 0 but state.json becomes unreadable.
        sub = self.root / "corrupt"
        sub.mkdir()
        fx = make_fixture(sub / "fx", with_env=True)
        app, adb, inst = make_worker_app(sub, fx, installer_cfg={"mode": "corrupt_state"})
        status, _ = app_ack(app)
        self.assertEqual(status, 200)
        st = finish_worker(app)
        self.assertEqual(st["phase"], "failed")
        self.assertIn("无法读取 state.json", st["message"])
        self.assertNotIn(str(fx["state_dir"]), st["message"])

    def test_apply_timeout_kills_process_and_marks_failed(self):
        pid_file = self.root / "installer.pid"
        app, adb, inst = make_worker_app(
            self.root, self.fx,
            installer_cfg={"mode": "hang", "pid_file": str(pid_file)},
            ack_timeout=1.0, poll=0.01, apply_timeout=0.4,
        )
        start = time.monotonic()
        status, resp = app_ack(app)
        self.assertEqual(status, 200)
        st = finish_worker(app, timeout=10.0)
        elapsed = time.monotonic() - start
        self.assertEqual(st["phase"], "failed")
        self.assertIn("超时", st["message"])
        self.assertIn("--apply-timeout", st["message"])
        self.assertEqual(st["progress"]["label"], "更新失败")
        self.assertEqual(st["next_steps"], b.FAILED_NEXT_STEPS)
        self.assertIsNone(st["result"])
        self.assertLess(elapsed, 6.0)
        self.assertTrue(pid_file.is_file())
        pid = int(pid_file.read_text().strip())
        wait_for(lambda: not _pid_alive(pid), timeout=5.0, desc="installer process to die")
        self.assertEqual(len(installer_invocations(inst)), 1)
        log_path = app.bridge_dir / f"apply-{app.session}.log"
        self.assertIn("安装超时", log_path.read_text(encoding="utf-8"))
        status, body = app_ack(app)
        self.assertEqual(status, 409)
        self.assertEqual(body.get("phase"), "failed")

    def test_lock_busy_fails_without_running_installer(self):
        app, adb, inst = make_worker_app(self.root, self.fx)
        lock_path = app.bridge_dir / "apply.lock"
        fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
        self.addCleanup(lambda: os.close(fd))
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        status, resp = app_ack(app)
        self.assertEqual(status, 200)
        st = finish_worker(app)
        self.assertEqual(st["phase"], "failed")
        self.assertIn("apply.lock", st["message"])
        self.assertIn("另一个更新进程", st["message"])
        self.assertEqual(st["progress"]["label"], "更新失败")
        self.assertEqual(installer_invocations(inst), [])
        self.assertFalse((app.bridge_dir / f"apply-{app.session}.log").exists())
        self.assertIsNotNone(st["started_at"])
        self.assertFalse(st["can_apply"])
        # Releasing the lock does not resurrect a terminal session.
        fcntl.flock(fd, fcntl.LOCK_UN)
        status, body = app_ack(app)
        self.assertEqual(status, 409)

    def test_revalidation_detects_package_change(self):
        app, adb, inst = make_worker_app(self.root, self.fx)
        kernel = self.fx["esp"] / "kernel-next.macho"
        kernel.write_bytes(kernel.read_bytes() + b"tampered-after-start")
        status, resp = app_ack(app)
        self.assertEqual(status, 200)
        st = finish_worker(app)
        self.assertEqual(st["phase"], "failed")
        self.assertIn("更新包", st["message"])
        self.assertIn("变化", st["message"])
        self.assertEqual(installer_invocations(inst), [])
        self.assertFalse((app.bridge_dir / "apply.lock").exists())
        self.assertNotIn(str(self.fx["state_dir"]), st["message"])

    def test_revalidation_detects_already_applied_during_session(self):
        app, adb, inst = make_worker_app(self.root, self.fx)

        def mark_applied(doc):
            doc["stages"]["install"] = make_install_stage(completed_at=INSTALL_TIME)

        rewrite_state(self.fx, mark_applied)
        status, resp = app_ack(app)
        self.assertEqual(status, 200)
        st = finish_worker(app)
        self.assertEqual(st["phase"], "failed")
        self.assertIn("已被应用", st["message"])
        self.assertIn("--allow-reapply", st["message"])
        self.assertEqual(installer_invocations(inst), [])
        doc = json.loads(self.fx["state_path"].read_text(encoding="utf-8"))
        self.assertEqual(doc["stages"]["install"]["p17_after_full_sha256"], OLD_P17_HASH)

    def test_allow_reapply_first_time_completed_device(self):
        sub = self.root / "reapply"
        sub.mkdir()
        fx = make_fixture(
            sub / "fx", flow="first-time", first_boot_done=True, applied=True, with_env=True,
        )
        app, adb, inst = make_worker_app(sub, fx, allow_reapply=True, ack_timeout=1.0, poll=0.01)
        self.assertEqual(app.phase, "ready")
        status, resp = app_ack(app)
        self.assertEqual(status, 200, resp)
        self.assertTrue(resp["reboot"])
        st = finish_worker(app)
        self.assertEqual(st["phase"], "applied", st)
        self.assertEqual(st["result"]["p17_after_full_sha256"], NEW_P17_HASH)
        self.assertEqual(len(installer_invocations(inst)), 1)
        doc = json.loads(fx["state_path"].read_text(encoding="utf-8"))
        self.assertEqual(doc["flow"], "first-time")
        self.assertTrue(doc["first_boot_done"])
        self.assertEqual(doc["stages"]["install"]["p17_after_full_sha256"], NEW_P17_HASH)

    def test_rebuilt_package_worker_reapplies_without_allow_reapply(self):
        sub = self.root / "rebuilt"
        sub.mkdir()
        fx = make_fixture(
            sub / "fx", applied=True, with_env=True, install_completed_at=INSTALL_TIME,
            package_completed_at="2026-12-31T00:50:00+08:00",
        )
        app, adb, inst = make_worker_app(sub, fx, ack_timeout=1.0, poll=0.01)
        self.assertEqual(app.phase, "ready")
        status, resp = app_ack(app)
        self.assertEqual(status, 200, resp)
        st = finish_worker(app)
        self.assertEqual(st["phase"], "applied", st)
        self.assertEqual(st["result"]["p17_after_full_sha256"], NEW_P17_HASH)
        self.assertEqual(len(installer_invocations(inst)), 1)

    def test_cancel_during_applying_waits_for_write(self):
        release_file = self.root / "release-apply"
        ready_file = self.root / "applying-ready"
        app, adb, inst = make_worker_app(
            self.root, self.fx,
            installer_cfg={"wait_file": str(release_file), "ready_file": str(ready_file)},
            ack_timeout=1.0, poll=0.01, apply_timeout=8.0,
        )
        status, resp = app_ack(app)
        self.assertEqual(status, 200)
        wait_for(lambda: app.phase == "applying", desc="phase applying")
        wait_for(lambda: ready_file.exists(), desc="installer running")
        pid = installer_invocations(inst)[0]["pid"]
        self.assertTrue(_pid_alive(pid))
        # Ctrl-C during the actual write: must NOT kill or cancel the write.
        self.assertEqual(app.initiate_shutdown(), "wait")
        self.assertEqual(app.initiate_shutdown(), "wait")
        time.sleep(0.15)
        self.assertTrue(app.worker_active)
        self.assertTrue(_pid_alive(pid))
        self.assertEqual(app.status()["phase"], "applying")
        release_file.write_text("go", encoding="utf-8")
        st = finish_worker(app, timeout=10.0)
        self.assertEqual(st["phase"], "applied", st)
        self.assertEqual(st["result"]["p17_after_full_sha256"], NEW_P17_HASH)
        self.assertEqual(len(installer_invocations(inst)), 1)
        self.assertEqual(app.phase_history, ["ready", "accepted", "waiting_device", "applying", "applied"])

    def test_duplicate_ack_over_http_while_applying(self):
        release_file = self.root / "release-http"
        ready_file = self.root / "ready-http"
        app, adb, inst = make_worker_app(
            self.root, self.fx,
            installer_cfg={"wait_file": str(release_file), "ready_file": str(ready_file)},
            ack_timeout=1.0, poll=0.01, apply_timeout=8.0,
        )
        with running_server(app) as client:
            wrapper, payload, raw = get_feed(client, app)
            ack = make_ack(payload)
            ack_path = f"/u/{app.token}/ack"
            status, hdrs, parsed, data = client.json("POST", ack_path, ack)
            self.assertEqual(status, 200, data)
            self.assertTrue(parsed["reboot"])
            self.assertFalse(parsed["duplicate"])
            apply_id = parsed["apply_id"]
            wait_for(lambda: app.phase == "applying", desc="phase applying")
            wait_for(lambda: ready_file.exists(), desc="installer running")
            status, _, data = client.raw("GET", f"/u/{app.token}/status")
            st = json.loads(data.decode("utf-8"))
            self.assertEqual(st["phase"], "applying")
            self.assertEqual(st["progress"], {"step": 2, "total": 4, "label": b.BACKUP_LABEL})
            self.assertFalse(st["can_apply"])
            status, hdrs, dup, data = client.json("POST", ack_path, ack)
            self.assertEqual(status, 200, data)
            self.assertTrue(dup["ok"])
            self.assertTrue(dup["accepted"])
            self.assertTrue(dup["duplicate"])
            self.assertFalse(dup["reboot"])
            self.assertFalse(dup["dry_run"])
            self.assertEqual(dup["apply_id"], apply_id)
            self.assertEqual(dup["message"], b.APPLYING_ACK_MESSAGE)
            self.assertEqual(dup["status"]["phase"], "applying")
            release_file.write_text("go", encoding="utf-8")
            wait_for(lambda: app.phase == "applied", timeout=10.0, desc="phase applied")
            status, _, data = client.raw("GET", f"/u/{app.token}/status")
            st = json.loads(data.decode("utf-8"))
            self.assertEqual(st["phase"], "applied")
            self.assertEqual(st["result"]["p17_after_full_sha256"], NEW_P17_HASH)
            self.assertEqual(st["next_steps"], b.APPLIED_NEXT_STEPS)
            status, hdrs, again, data = client.json("POST", ack_path, ack)
            self.assertEqual(status, 409, data)
            self.assertEqual(again.get("phase"), "applied")
            self.assertFalse(again["reboot"])
            status, _, data = client.raw("GET", f"/u/{app.token}/feed.json")
            self.assertEqual(status, 200)
            assert_wrapper_signature(json.loads(data.decode("utf-8")))
            self.assertNotIn(app.token, data.decode("utf-8", "replace"))
        self.assertEqual(len(installer_invocations(inst)), 1)
        self.assertEqual(app.phase_history, ["ready", "accepted", "waiting_device", "applying", "applied"])


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


class BridgeProcess:
    """Small helper to run the CLI bridge as a subprocess and read its stdout."""

    def __init__(self, args: list[str]):
        env = dict(os.environ)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        self.proc = subprocess.Popen(
            [sys.executable, "-B", str(SCRIPT), *args],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            env=env,
            start_new_session=True,
        )
        self.q: queue.Queue = queue.Queue()
        self.stdout_lines: list[str] = []
        self.stderr_lines: list[str] = []
        self._threads = []
        for stream, tag in ((self.proc.stdout, "out"), (self.proc.stderr, "err")):
            t = threading.Thread(target=self._pump, args=(stream, tag), daemon=True)
            t.start()
            self._threads.append(t)

    def _pump(self, stream, tag):
        try:
            for line in iter(stream.readline, ""):
                if tag == "out":
                    self.stdout_lines.append(line)
                else:
                    self.stderr_lines.append(line)
                self.q.put((tag, line))
        finally:
            self.q.put((tag, None))

    def wait_for_url(self, timeout: float = 20.0) -> tuple[str, int, str]:
        pattern = re.compile(r"(http://127\.0\.0\.1:(\d+)/u/([A-Za-z0-9_-]{32})/feed\.json)")
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            remaining = max(0.05, deadline - time.monotonic())
            try:
                tag, line = self.q.get(timeout=min(0.5, remaining))
            except queue.Empty:
                if self.proc.poll() is not None:
                    break
                continue
            if tag == "out" and line:
                m = pattern.search(line)
                if m:
                    return m.group(1), int(m.group(2)), m.group(3)
            if tag == "err" and line:
                raise AssertionError(f"bridge wrote stderr before URL: {line!r}")
        raise AssertionError(
            f"bridge did not print a loopback feed URL; rc={self.proc.poll()} "
            f"stdout={''.join(self.stdout_lines)!r} stderr={''.join(self.stderr_lines)!r}"
        )

    def stop(self, sig=signal.SIGINT, timeout: float = 10.0) -> int:
        if self.proc.poll() is None:
            self.proc.send_signal(sig)
        try:
            rc = self.proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            self.kill()
            raise
        for t in self._threads:
            t.join(timeout=3)
        self._close_streams()
        return rc

    def kill(self):
        if self.proc.poll() is None:
            try:
                os.killpg(self.proc.pid, signal.SIGKILL)
            except OSError:
                try:
                    self.proc.kill()
                except OSError:
                    pass
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
        for t in self._threads:
            t.join(timeout=1)
        self._close_streams()

    def _close_streams(self):
        for stream in (self.proc.stdout, self.proc.stderr):
            try:
                if stream is not None:
                    stream.close()
            except Exception:
                pass

    def stdout(self) -> str:
        return "".join(self.stdout_lines)

    def stderr(self) -> str:
        return "".join(self.stderr_lines)


class CLIEndToEndTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.root = Path(self.td.name).resolve()

    def _run(self, args: list[str], timeout: float = 30.0) -> subprocess.CompletedProcess:
        env = dict(os.environ)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        return subprocess.run(
            [sys.executable, "-B", str(SCRIPT), *args],
            capture_output=True, text=True, timeout=timeout, env=env,
        )

    def test_check_cli_human_and_json(self):
        fx = make_fixture(self.root / "fx")
        res = self._run(["--state-dir", str(fx["state_dir"]), "--no-apply", "--host", "127.0.0.1", "--check"])
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stderr, "")
        self.assertIn("--check", res.stdout)
        self.assertIn(fx["expected_bundle"], res.stdout)
        self.assertIn("v0.1.6", res.stdout)
        self.assertIn("OPD2515", res.stdout)
        self.assertIn("请勿分享", res.stdout)
        self.assertNotIn("PRIVATE KEY", res.stdout)
        self.assertNotIn("ecdsa-p256.pem", res.stdout)
        token = (fx["state_dir"] / "bridge" / "token").read_text().strip()
        self.assertRegex(token, r"^[A-Za-z0-9_-]{32}$")
        self.assertIn(f"http://127.0.0.1:8787/u/{token}/feed.json", res.stdout)
        self.assertEqual(stat.S_IMODE((fx["state_dir"] / "bridge").stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE((fx["state_dir"] / "bridge" / "token").stat().st_mode), 0o600)
        self.assertEqual(
            stat.S_IMODE((fx["state_dir"] / "bridge" / "identity" / "ecdsa-p256.pem").stat().st_mode), 0o600
        )
        # JSON mode.
        res = self._run(["--state-dir", str(fx["state_dir"]), "--no-apply", "--host", "127.0.0.1",
                         "--check", "--json"])
        self.assertEqual(res.returncode, 0, res.stderr)
        summary = json.loads(res.stdout)
        self.assertEqual(summary["ok"], True)
        self.assertEqual(summary["bundle_sha256"], fx["expected_bundle"])
        self.assertEqual(summary["release"], "v0.1.6")
        self.assertEqual(summary["build_id"], DEFAULT_BUILD_ID)
        self.assertEqual(summary["phase"], "ready")
        self.assertEqual(summary["dry_run"], True)
        self.assertEqual(summary["can_apply"], True)
        self.assertEqual(summary["key_id"], summary["key_id"].lower())
        self.assertEqual(len(summary["files"]), 6)
        self.assertEqual(summary["feed_urls"], [f"http://127.0.0.1:8787/u/{token}/feed.json"])
        self.assertNotIn("PRIVATE KEY", res.stdout)
        # Existing state.json is never modified by --check.
        self.assertEqual(json.loads(fx["state_path"].read_text())["stages"]["package"]["status"], "done")

    def test_check_cli_refuses_invalid_state_and_env(self):
        # Real mode with a non-pinned flasher script must refuse (exit 3).
        fx = make_fixture(self.root / "real", with_env=True)
        res = self._run(["--state-dir", str(fx["state_dir"]), "--check"])
        self.assertEqual(res.returncode, 3, (res.stdout, res.stderr))
        self.assertIn("SHA-256", res.stderr)
        self.assertFalse((fx["state_dir"] / "bridge").exists())
        # Missing state -> exit 3.
        res = self._run(["--state-dir", str(self.root / "missing"), "--no-apply", "--check"])
        self.assertEqual(res.returncode, 3)
        self.assertIn("state", res.stderr)
        # --work mismatch -> exit 2.
        fx = make_fixture(self.root / "mismatch")
        other = self.root / "other-work"
        other.mkdir()
        res = self._run(["--state-dir", str(fx["state_dir"]), "--work", str(other),
                         "--no-apply", "--check"])
        self.assertEqual(res.returncode, 2)
        self.assertIn("work", res.stderr)
        # Bad CLI values -> argparse exit 2.
        res = self._run(["--state-dir", str(fx["state_dir"]), "--no-apply", "--port", "not-a-port", "--check"])
        self.assertEqual(res.returncode, 2)
        res = self._run(["--state-dir", str(fx["state_dir"]), "--no-apply", "--min-battery", "101", "--check"])
        self.assertEqual(res.returncode, 2)
        res = self._run(["--state-dir", str(fx["state_dir"]), "--no-apply", "--notes-file", "/no/such/notes.md",
                         "--check"])
        self.assertEqual(res.returncode, 2)

    def test_live_cli_no_apply_http_end_to_end(self):
        fx = make_fixture(self.root / "fx")
        state_before = fx["state_path"].read_bytes()
        bp = BridgeProcess([
            "--state-dir", str(fx["state_dir"]), "--no-apply", "--host", "127.0.0.1", "--port", "0",
        ])
        try:
            # A cold hosted macOS VM can take over 30 seconds to start the
            # first loopback HTTP server. Keep the local and HTTP deadlines.
            hosted_mac = sys.platform == "darwin" and os.getenv("GITHUB_ACTIONS") == "true"
            url, port, token = bp.wait_for_url(timeout=90.0 if hosted_mac else 20.0)
            client = LocalClient(port)
            # Feed: signed with raw key, verifiable by both pure Python and openssl.
            status, hdrs, data = client.raw("GET", f"/u/{token}/feed.json")
            self.assertEqual(status, 200)
            self.assertEqual(hdrs.get("content-type"), "application/json; charset=utf-8")
            wrapper = json.loads(data.decode("utf-8"))
            payload, payload_bytes, raw = assert_wrapper_signature(wrapper)
            self.assertTrue(openssl_verify_raw(raw, payload_bytes, base64.b64decode(wrapper["signature"])))
            status, _, st_data = client.raw("GET", f"/u/{token}/status")
            st = json.loads(st_data.decode("utf-8"))
            self.assertEqual(payload["feed_id"], st["feed_id"])
            self.assertEqual(st["phase"], "ready")
            self.assertTrue(st["dry_run"])
            self.assertTrue(st["can_apply"])
            # Wrong token is generic 404.
            status, _, data = client.raw("GET", f"/u/{'W' * 32}/status")
            self.assertEqual(status, 404)
            self.assertEqual(json.loads(data.decode("utf-8")), {"ok": False, "error": "not found"})
            # Ack (dry-run) -> dry_run phase; duplicate -> duplicate true, no reboot.
            ack_path = f"/u/{token}/ack"
            status, _, parsed, data = client.json("POST", ack_path, make_ack(payload))
            self.assertEqual(status, 200, data)
            self.assertTrue(parsed["ok"])
            self.assertTrue(parsed["dry_run"])
            self.assertFalse(parsed["reboot"])
            self.assertFalse(parsed["duplicate"])
            self.assertEqual(parsed["message"], b.DRY_RUN_ACK_MESSAGE)
            self.assertEqual(parsed["status"]["phase"], "dry_run")
            status, _, dup, data = client.json("POST", ack_path, make_ack(payload))
            self.assertEqual(status, 200, data)
            self.assertTrue(dup["duplicate"])
            self.assertFalse(dup["reboot"])
            self.assertEqual(dup["apply_id"], parsed["apply_id"])
            status, _, data = client.raw("GET", f"/u/{token}/status")
            st = json.loads(data.decode("utf-8"))
            self.assertEqual(st["phase"], "dry_run")
            self.assertEqual(st["progress"]["label"], b.DRY_RUN_LABEL)
            text = data.decode("utf-8", "replace")
            for secret in (token, "PRIVATE KEY", str(fx["state_dir"]), str(fx["work"]),
                           str(fx["root"]), "/tmp/", "/private/"):
                self.assertNotIn(secret, text)
            rc = bp.stop()
            self.assertEqual(rc, 0, bp.stderr())
            out = bp.stdout()
            self.assertIn("OPD2515 OPD 更新桥接服务", out)
            self.assertIn("演练模式", out)
            self.assertIn("请勿分享", out)
            self.assertIn("已退出桥接服务", out)
            self.assertIn("等待 iPad 确认", out)
            self.assertIn("[演练]", out)
            self.assertEqual(out.count(token), 1)
            self.assertNotIn("PRIVATE KEY", out)
            self.assertNotIn("ecdsa-p256.pem", out)
            self.assertEqual(bp.stderr(), "")
        finally:
            bp.kill()
        self.assertEqual(fx["state_path"].read_bytes(), state_before)

    def test_cli_bind_error_exit_4(self):
        fx = make_fixture(self.root / "fx")
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(("127.0.0.1", 0))
            sock.listen(1)
            port = sock.getsockname()[1]
            res = self._run(["--state-dir", str(fx["state_dir"]), "--no-apply",
                             "--host", "127.0.0.1", "--port", str(port)], timeout=20)
        finally:
            sock.close()
        self.assertEqual(res.returncode, 4, (res.stdout, res.stderr))
        self.assertIn("无法监听", res.stderr)
        self.assertEqual(res.stdout, "")


if __name__ == "__main__":
    unittest.main()
