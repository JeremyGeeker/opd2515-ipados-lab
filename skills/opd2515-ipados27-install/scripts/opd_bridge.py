#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""OPD2515 v0.1.6 Mac-side safe bridge for the ``OPD 更新`` iPadOS app.

This is the reference implementation of the Mac half of
``docs/updater-bridge-protocol.md`` (frozen protocol schema 1):

* validates the local six-file ``esp-update`` package and the one-click skill
  state (``flow`` / ``first_boot_done`` / package hashes / timestamps);
* serves only three token-scoped JSON endpoints (signed feed, sanitized
  status, acknowledgement) - never package bytes, ADT/vroot/addon/trustcache,
  ``unixnu.toml``, debugd tokens, bridge token files, private keys or any
  static file;
* signs the exact UTF-8 payload bytes with ECDSA P-256 / SHA-256 (ASN.1 DER)
  via the ``openssl`` CLI and publishes the 65-byte raw X9.63 public key;
* after a valid ack, waits for ColorOS ADB readiness, re-validates everything,
  takes an exclusive ``fcntl.flock`` on ``bridge/apply.lock`` and invokes the
  one-click engine with ``install --mode next --confirm-write --force-install``;
* reports only generated / sanitized progress and a state-derived result.

The bridge itself never writes p17 (or any block device); all device writes
stay inside the audited one-click engine.  Stdlib-only Python 3.11+ plus the
``openssl`` command line tool.  The module is intentionally structured around
plain classes/functions so that it can be unit-tested offline without any
device, and so that the HTTP layer can be driven on ``127.0.0.1:0``.

Exit codes (CLI): 0 ok, 2 usage/config, 3 refused state/package/safety,
4 HTTP bind/startup error.
"""
from __future__ import annotations

import argparse
import base64
import copy
import dataclasses
import datetime as dt
import fcntl
import getpass
import hashlib
import hmac
import ipaddress
import json
import math
import os
import re
import secrets
import shlex
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence, TextIO

# ---------------------------------------------------------------------------
# Protocol constants
# ---------------------------------------------------------------------------

BRIDGE_VERSION = "0.1.6"
FEED_SCHEMA = 1
FEED_ALG = "ecdsa-p256-sha256-der"
FEED_KIND = "opd2515-bridge-feed"
APP_BUNDLE_ID = "org.unixnu.opdupdate"
TARGET_SLOT = "next"
DEVICE_NAME = "OPD2515"
EXPECTED_DEVICE_MODEL = "OPD2515"
EXPECTED_DEVICE_DEVICE = "OP6548L1"

REQUIRED_FILES: tuple[str, ...] = (
    "kernel-next.macho",
    "kernel-next.macho.adt",
    "kernel-next.macho.gpuaddon",
    "kernel-next.macho.trustcache",
    "kernel-next.macho.vroot",
    "unixnu.toml",
)
SUMS_FILE = "SHA256SUMS.txt"
EXPECTED_PACKAGE_NAMES: tuple[str, ...] = tuple(sorted(REQUIRED_FILES + (SUMS_FILE,)))

DEFAULT_HOST = "0.0.0.0"
DEFAULT_PORT = 8787
DEFAULT_MIN_BATTERY = 30
DEFAULT_ACK_TIMEOUT_S = 900.0
DEFAULT_APPLY_TIMEOUT_S = 1800.0
DEFAULT_POLL_S = 2.0
MAX_BODY_BYTES = 16384
MAX_NOTES = 8
MAX_NOTE_CHARS = 180
MAX_STATUS_MESSAGE_CHARS = 300

# Pinned flasher script (same pins as opd2515_oneclick_install.py).  The bridge
# only checks the pinned script; the engine re-verifies the full flasher.
FLASHER_SCRIPT_DIR = "skills/opd2515-ipados27-flasher/scripts"
FLASHER_APPLY_SHA256 = "736cb0fe14ff8290425a557e5c461a2c799426363ee510035064f5ccb6f63904"
FLASHER_REQUIRED_SCRIPTS = ("apply_build50_patches.py", "preflight_check.py", "atomic_upgrade_p17.py")

EXIT_OK = 0
EXIT_INTERNAL = 1
EXIT_USAGE = 2
EXIT_REFUSED = 3
EXIT_HTTP = 4

# Fixed feed content per protocol section 3.2.
APPLY_INSTRUCTIONS: tuple[str, ...] = (
    "保持 USB-C 连接 Mac 与供电",
    "确认后 App 会通知 Mac 并重启到 ColorOS",
    "Mac 自动备份 p17 并写入 NEXT（6/6 冷读）",
    "完成后长按 音量上+电源 → iPadOS 27 → NEXT",
)
TRANSPORT_NOTE = "更新包文件不通过局域网传输；Mac 在本地校验并写入。"
BUNDLE_DOMAIN = "opd2515-bridge-bundle-v1"

# Status text (generated, fixed strings only - never raw log output).
READY_LABEL = "等待 iPad 确认"
READY_MESSAGE = "更新包已就绪，等待 iPad 确认。"
READY_NEXT_STEPS = ["在 App 点按“一键拉取并更新”并确认"]
ACCEPTED_LABEL = "已收到确认，等待平板重启到 ColorOS"
ACCEPTED_MESSAGE = "已收到 iPad 确认，等待平板重启到 ColorOS。"
WAITING_LABEL = "等待 ColorOS ADB 上线"
WAITING_MESSAGE = "已收到确认，正在等待 ColorOS ADB 上线。"
APPLYING_LABEL = "Mac 正在备份并写入 NEXT"
APPLYING_MESSAGE = "Mac 正在备份并写入 NEXT，请保持 USB-C 连接与供电。"
BACKUP_LABEL = "正在备份 p17…"
WRITE_LABEL = "正在写入 NEXT…"
READBACK_LABEL = "正在回读校验…"
FINISHING_LABEL = "写入完成，正在收尾…"
APPLIED_LABEL = "NEXT 已写入并回读校验；请重启回 iPadOS NEXT"
APPLIED_MESSAGE = "NEXT 已写入并回读校验；请重启回 iPadOS NEXT。"
APPLIED_INITIAL_MESSAGE = "更新包已应用：NEXT 已写入并回读校验；请重启回 iPadOS NEXT。"
APPLIED_NEXT_STEPS = [
    "长按 音量上+电源 → 选择 iPadOS 27 → NEXT - iPadOS 27",
    "回到桌面后打开本 App 查看完成状态",
]
RUNNING_NEXT_STEPS = [
    "保持 USB-C 连接与供电",
    "等待 Mac 备份 p17、写入 NEXT 并回读校验",
]
FAILED_NEXT_STEPS = [
    "检查 Mac 终端输出的错误信息并修复原因",
    "重启 bridge 开始新的更新会话",
]
TIMEOUT_NEXT_STEPS = [
    "确认平板已重启到 ColorOS、USB 调试已授权且电量充足",
    "重启 bridge 开始新的更新会话",
]
DRY_RUN_LABEL = "演练完成（未写盘、未重启）"
DRY_RUN_STATUS_MESSAGE = "演练模式：已记录确认，未写盘、未重启。"
DRY_RUN_ACK_MESSAGE = "演练模式：Mac 已记录请求，不会写盘、不会重启。"
DRY_RUN_NEXT_STEPS = [
    "演练完成：未写盘、未重启",
    "如需真实更新，请重启 bridge 并去掉 --no-apply",
]
ACK_MESSAGE = "Mac 已收到确认。平板即将重启到 ColorOS；请保持 USB-C 连接与供电。"
APPLYING_ACK_MESSAGE = "Mac 正在备份并写入 NEXT；请勿断开 USB-C 或断电。"

PHASE_CONFLICT_MESSAGES = {
    "applied": "当前会话已应用完成；如需再次更新，请重启 bridge 开始新会话。",
    "failed": "当前会话更新失败；请检查 Mac 终端并修复原因后重启 bridge。",
    "timeout": "当前会话等待设备超时；请确认平板在 ColorOS 且 ADB 可用后重启 bridge。",
}

# Progress label marker table (protocol section 6 step 4).  Order matters:
# more specific markers first; only fixed labels are ever stored/served.
APPLY_LABEL_MARKERS: tuple[tuple[str, str], ...] = (
    ("备份 p17", BACKUP_LABEL),
    ("全盘回读", READBACK_LABEL),
    ("readback", READBACK_LABEL),
    ("Next 槽升级完成", FINISHING_LABEL),
    ("atomic_upgrade_p17.py", WRITE_LABEL),
    ("preflight_check", WRITE_LABEL),
)

# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------


class BridgeError(Exception):
    """Base class for expected, user-facing bridge errors."""

    exit_code = EXIT_INTERNAL


class UsageError(BridgeError):
    """Bad CLI arguments / configuration (exit 2)."""

    exit_code = EXIT_USAGE


class DependencyError(UsageError):
    """Missing host tool such as openssl (exit 2)."""


class RefusedError(BridgeError):
    """Refused state, package, environment or safety gate (exit 3)."""

    exit_code = EXIT_REFUSED


class BindError(BridgeError):
    """HTTP bind / startup error (exit 4)."""

    exit_code = EXIT_HTTP


# ---------------------------------------------------------------------------
# Small pure helpers
# ---------------------------------------------------------------------------


def now_iso() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def fmt_number(value: int | float) -> str:
    """Render integral timeout values without a trailing ``.0``."""

    try:
        f = float(value)
    except (TypeError, ValueError):
        return str(value)
    return str(int(f)) if f.is_integer() else f"{f:g}"


def json_number(value: int | float) -> int | float:
    """Keep wire integers as JSON integers when the value is integral."""

    f = float(value)
    return int(f) if f.is_integer() else f


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def is_hex(value: Any, length: int) -> bool:
    return isinstance(value, str) and bool(re.fullmatch(rf"[0-9a-fA-F]{{{length}}}", value))


def lower_hex(value: Any, length: int) -> str | None:
    if not is_hex(value, length):
        return None
    return str(value).lower()


def atomic_write(path: Path, data: bytes, mode: int) -> None:
    """Atomically create/replace ``path`` with exact ``mode`` permissions."""

    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def public_key_pem_from_der(der: bytes) -> bytes:
    b64 = base64.b64encode(der).decode("ascii")
    body = "\n".join(b64[i:i + 64] for i in range(0, len(b64), 64))
    return ("-----BEGIN PUBLIC KEY-----\n" + body + "\n-----END PUBLIC KEY-----\n").encode("ascii")


def extract_p256_raw_from_spki(der: bytes) -> bytes:
    """Extract the 65-byte uncompressed X9.63 point from a P-256 SPKI DER.

    Validates the minimal ASN.1 structure (SEQUENCE { AlgorithmIdentifier
    { id-ecPublicKey, prime256v1 }, BIT STRING }).  Raises ``ValueError`` for
    anything that is not a P-256 public key.
    """

    def read_tlv(buf: bytes, pos: int) -> tuple[int, bytes, int]:
        if pos >= len(buf):
            raise ValueError("truncated DER")
        tag = buf[pos]
        pos += 1
        if pos >= len(buf):
            raise ValueError("truncated DER length")
        first = buf[pos]
        pos += 1
        if first & 0x80:
            n = first & 0x7F
            if n == 0 or n > 4 or pos + n > len(buf):
                raise ValueError("unsupported DER length")
            length = int.from_bytes(buf[pos:pos + n], "big")
            pos += n
        else:
            length = first
        end = pos + length
        if end > len(buf):
            raise ValueError("truncated DER value")
        return tag, buf[pos:end], end

    tag, outer, end = read_tlv(der, 0)
    if tag != 0x30 or end != len(der):
        raise ValueError("SPKI is not a single SEQUENCE")
    tag, alg, pos = read_tlv(outer, 0)
    if tag != 0x30:
        raise ValueError("missing AlgorithmIdentifier")
    tag, bits, pos2 = read_tlv(outer, pos)
    if tag != 0x03 or pos2 != len(outer):
        raise ValueError("missing subjectPublicKey BIT STRING")
    tag, oid_ec, apos = read_tlv(alg, 0)
    if tag != 0x06 or oid_ec != bytes.fromhex("2a8648ce3d0201"):
        raise ValueError("not an id-ecPublicKey SPKI")
    tag, oid_curve, apos = read_tlv(alg, apos)
    if tag != 0x06 or oid_curve != bytes.fromhex("2a8648ce3d030107") or apos != len(alg):
        raise ValueError("not a prime256v1 (P-256) public key")
    if len(bits) != 1 + 65 or bits[0] != 0:
        raise ValueError("unexpected P-256 BIT STRING length")
    raw = bits[1:]
    if raw[0] != 0x04:
        raise ValueError("public key is not an uncompressed X9.63 point")
    return raw


def key_id_from_raw(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()[:16]


def fingerprint_for_key_id(key_id: str) -> str:
    upper = key_id.upper()
    return "-".join(upper[i:i + 4] for i in range(0, 16, 4))


def normalize_release(state: Mapping[str, Any], override: str | None) -> str:
    pattern = re.compile(r"^v?[A-Za-z0-9._+-]{1,40}$")
    if override is not None:
        text = str(override).strip()
        if not pattern.fullmatch(text):
            raise UsageError("--release 格式不合法（示例：v0.1.6）")
        return text if text.startswith("v") else "v" + text
    raw = state.get("release_version")
    if raw is None or str(raw).strip() == "":
        raise RefusedError("state.json 缺少 release_version；请使用 --release 指定发布版本（例如 --release v0.1.6）。")
    text = str(raw).strip()
    if not pattern.fullmatch(text):
        raise RefusedError("state release_version 格式不合法；请使用 --release 指定发布版本。")
    return text if text.startswith("v") else "v" + text


def normalize_build_id(state: Mapping[str, Any]) -> str:
    raw = state.get("build_id")
    if raw is None or str(raw).strip() == "":
        return "unknown"
    original = str(raw).strip()
    # Path-like or whitespace-bearing values are never echoed into the feed.
    if any(ch in original for ch in "/\\") or any(ch.isspace() for ch in original):
        return "unknown"
    text = re.sub(r"[^A-Za-z0-9._:+-]", "_", original)[:80]
    if not text or set(text) == {"_"}:
        return "unknown"
    return text


def compute_bundle_sha256(release: str, build_id: str, files: Iterable["PackageFile"]) -> str:
    h = hashlib.sha256()
    h.update(f"{BUNDLE_DOMAIN}\nrelease={release}\nbuild_id={build_id}\n".encode("utf-8"))
    for f in sorted(files, key=lambda item: item.name):
        h.update(f"{f.name}\0{f.bytes}\0{f.sha256}\n".encode("utf-8"))
    return h.hexdigest()


def compute_feed_id(session: str, bundle_sha256: str, release: str, build_id: str) -> str:
    return hashlib.sha256(f"{session}\n{bundle_sha256}\n{release}\n{build_id}".encode("utf-8")).hexdigest()[:32]


def is_truthy(value: Any) -> bool:
    if isinstance(value, str):
        return value.strip().lower() not in ("", "0", "false", "no", "off", "none", "null")
    return bool(value)


def parse_iso_timestamp(value: Any) -> str | None:
    """Parse an ISO-8601 timestamp safely; return stripped text or None."""

    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text or len(text) > 64:
        return None
    candidate = text[:-1] + "+00:00" if text.endswith("Z") else text
    try:
        dt.datetime.fromisoformat(candidate)
    except ValueError:
        return None
    return text


# ---------------------------------------------------------------------------
# Package / state validation (protocol section 6)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PackageFile:
    name: str
    bytes: int
    sha256: str


@dataclass(frozen=True)
class PackageInfo:
    directory: Path
    files: tuple[PackageFile, ...]
    bundle_sha256: str
    bundle_bytes: int
    sums_sha256: str


_SUM_LINE_RE = re.compile(r"^([0-9a-fA-F]{64})\s+\*?(.+)$")


def validate_package(
    state_dir: Path,
    state: Mapping[str, Any],
    *,
    release: str | None = None,
    build_id: str | None = None,
) -> PackageInfo:
    """Validate the local six-file ``esp-update`` package strictly.

    Checks package stage ``done``, exactly six required files plus
    ``SHA256SUMS.txt`` (no extra entries, no symlinks/non-regular files), every
    checksum line, and ``stages.package.files`` (when present) against disk.
    """

    stages = state.get("stages")
    if not isinstance(stages, dict):
        raise RefusedError("state.json 缺少 stages；请先运行终端一键安装 skill。")
    pkg_stage = stages.get("package")
    if not isinstance(pkg_stage, dict):
        raise RefusedError("state.json 缺少 package 阶段；请先运行终端一键安装 skill 的 package 阶段。")
    if pkg_stage.get("status") != "done":
        raise RefusedError(
            f"package 阶段尚未完成（status={pkg_stage.get('status')!r}）；请先在终端完成 package 阶段。"
        )

    raw_esp = pkg_stage.get("esp_update")
    if raw_esp is not None and not isinstance(raw_esp, str):
        raise RefusedError("state stages.package.esp_update 字段类型异常；拒绝使用。")
    esp = Path(raw_esp).expanduser() if raw_esp else (Path(state_dir) / "esp-update")
    if not esp.is_absolute():
        esp = Path(state_dir) / esp
    esp = esp.resolve()
    if not esp.is_dir():
        raise RefusedError(f"更新包目录不存在：{esp}；请先运行终端一键安装 skill 的 package 阶段。")

    expected_set = set(EXPECTED_PACKAGE_NAMES)
    try:
        entries = sorted(os.listdir(esp))
    except OSError as exc:
        raise RefusedError(f"无法读取更新包目录：{esp}（{exc.strerror or 'OSError'}）") from exc
    extras = [name for name in entries if name not in expected_set]
    if extras:
        shown = "、".join(extras[:8]) + ("…" if len(extras) > 8 else "")
        raise RefusedError(f"更新包目录包含多余文件/条目（只允许 6 个文件 + {SUMS_FILE}）：{shown}")
    missing = [name for name in EXPECTED_PACKAGE_NAMES if name not in entries]
    if missing:
        raise RefusedError("更新包目录缺少必需文件：" + "、".join(missing))
    for name in entries:
        path = esp / name
        try:
            st = os.lstat(path)
        except OSError as exc:
            raise RefusedError(f"无法检查更新包文件 {name}（{exc.strerror or 'OSError'}）") from exc
        if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode):
            raise RefusedError(f"更新包条目 {name} 不是普通文件（拒绝符号链接/目录/设备）；请重新生成更新包。")

    # SHA256SUMS.txt must list exactly the six payload files, once each.
    sums_path = esp / SUMS_FILE
    try:
        sums_text = sums_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise RefusedError(f"无法读取 {SUMS_FILE}（需 UTF-8）：{type(exc).__name__}") from exc
    recorded: dict[str, str] = {}
    for lineno, line in enumerate(sums_text.splitlines(), 1):
        if not line.strip():
            raise RefusedError(f"{SUMS_FILE} 第 {lineno} 行为空行；拒绝格式异常的校验清单。")
        m = _SUM_LINE_RE.match(line)
        if not m:
            raise RefusedError(f"{SUMS_FILE} 第 {lineno} 行格式异常；拒绝校验清单。")
        digest, name = m.group(1).lower(), m.group(2)
        if name not in REQUIRED_FILES:
            raise RefusedError(f"{SUMS_FILE} 第 {lineno} 行包含非更新包文件名；拒绝校验清单。")
        if name in recorded:
            raise RefusedError(f"{SUMS_FILE} 重复记录 {name}；拒绝校验清单。")
        recorded[name] = digest
    missing_sums = [name for name in REQUIRED_FILES if name not in recorded]
    if missing_sums:
        raise RefusedError(f"{SUMS_FILE} 缺少必需文件条目：" + "、".join(missing_sums))

    files: list[PackageFile] = []
    disk_meta: dict[str, tuple[int, str]] = {}
    for name in REQUIRED_FILES:
        path = esp / name
        try:
            size = path.stat().st_size
            digest = sha256_file(path)
        except OSError as exc:
            raise RefusedError(f"无法读取更新包文件 {name}（{exc.strerror or 'OSError'}）") from exc
        if digest != recorded[name]:
            raise RefusedError(f"更新包文件校验失败：{name} 的 SHA-256 与 {SUMS_FILE} 不一致；请在终端重新生成 package。")
        files.append(PackageFile(name=name, bytes=size, sha256=digest))
        disk_meta[name] = (size, digest)
    sums_size = sums_path.stat().st_size
    sums_digest = sha256_file(sums_path)
    disk_meta[SUMS_FILE] = (sums_size, sums_digest)

    # stages.package.files (when present) must match the files on disk.
    state_files = pkg_stage.get("files")
    if state_files is not None:
        if not isinstance(state_files, dict):
            raise RefusedError("state stages.package.files 不是对象；拒绝使用。")
        for name, meta in state_files.items():
            if name not in disk_meta:
                raise RefusedError(f"state stages.package.files 含未知条目 {name!r}；拒绝使用。")
            if not isinstance(meta, dict):
                raise RefusedError(f"state stages.package.files[{name}] 不是对象；拒绝使用。")
            expected_size, expected_digest = disk_meta[name]
            st_bytes = meta.get("bytes")
            st_sha = meta.get("sha256")
            if isinstance(st_bytes, bool) or not isinstance(st_bytes, int) or st_bytes != expected_size:
                raise RefusedError(f"state stages.package.files[{name}].bytes 与磁盘文件不一致；请重新生成 package。")
            if not isinstance(st_sha, str) or st_sha.lower() != expected_digest:
                raise RefusedError(f"state stages.package.files[{name}].sha256 与磁盘文件不一致；请重新生成 package。")

    files_sorted = tuple(sorted(files, key=lambda item: item.name))
    rel = release if release is not None else normalize_release(state, None)
    bid = build_id if build_id is not None else normalize_build_id(state)
    bundle_sha = compute_bundle_sha256(rel, bid, files_sorted)
    bundle_bytes = sum(f.bytes for f in files_sorted)
    return PackageInfo(
        directory=esp,
        files=files_sorted,
        bundle_sha256=bundle_sha,
        bundle_bytes=bundle_bytes,
        sums_sha256=sums_digest,
    )


def check_flow_eligibility(state: Mapping[str, Any]) -> str:
    """Return the allowed flow name or raise ``RefusedError`` (section 6)."""

    flow = state.get("flow")
    stages = state.get("stages")
    install = stages.get("install") if isinstance(stages, dict) else None
    install = install if isinstance(install, dict) else {}
    if flow == "upgrade":
        return "upgrade"
    if flow == "first-time":
        first_boot = is_truthy(state.get("first_boot_done"))
        next_upgrade_done = install.get("mode") == "next-upgrade" and install.get("status") == "done"
        if first_boot or next_upgrade_done:
            return "first-time"
        raise RefusedError(
            "state 处于 first-time 流程但尚未完成首次启动（first_boot_done 为假 / 尚无 Next 升级记录）；"
            "请先在平板上按终端提示完成 INIT（如需）与 STABLE 首次启动，重启回 ColorOS 后运行 "
            "`run --first-boot-done --confirm-write`，完成后再使用桥接更新。"
        )
    raise RefusedError(
        f"state flow={flow!r} 不是受支持的 upgrade/first-time；请先完成终端一键安装 skill 的 prepare/package 阶段。"
    )


@dataclass(frozen=True)
class AppliedState:
    applied: bool
    warning: str | None = None


def detect_applied(state: Mapping[str, Any], package: PackageInfo) -> AppliedState:
    """Detect an already applied package per section 6.

    Requires install status ``done``, a non-empty ``p17_after_full_sha256`` and
    ``package.completed_at <= install.completed_at`` (ISO strings compared
    lexicographically, parsed safely).  Missing/unparseable timestamps are
    treated as *not applied* with a warning (the engine still re-validates and
    the write path keeps its backup/readback gates).
    """

    stages = state.get("stages") if isinstance(state.get("stages"), dict) else {}
    install = stages.get("install") if isinstance(stages.get("install"), dict) else {}
    pkg_stage = stages.get("package") if isinstance(stages.get("package"), dict) else {}
    if install.get("status") != "done":
        return AppliedState(False)
    p17_hash = install.get("p17_after_full_sha256")
    if not isinstance(p17_hash, str) or not p17_hash.strip():
        return AppliedState(False)
    pkg_at = parse_iso_timestamp(pkg_stage.get("completed_at"))
    inst_at = parse_iso_timestamp(install.get("completed_at"))
    if pkg_at is None or inst_at is None:
        return AppliedState(
            False,
            "state 缺少可解析的 package/install completed_at，无法判定更新包是否已应用；按未应用处理。",
        )
    return AppliedState(pkg_at <= inst_at)


@dataclass(frozen=True)
class RuntimeEnv:
    work: Path
    flasher_dir: Path | None
    flasher_scripts: Path | None
    release_dir: Path | None
    warnings: tuple[str, ...] = ()


def _resolve_release_dir(state_dir: Path, state: Mapping[str, Any]) -> tuple[Path | None, str | None]:
    """Locate a release directory the one-click engine can use, or warn."""

    candidates: list[Path] = []
    raw = state.get("release_dir")
    if isinstance(raw, str) and raw.strip():
        cand = Path(raw).expanduser()
        if not cand.is_absolute():
            cand = state_dir / cand
        candidates.append(cand)
    candidates.append(state_dir / "release")
    here = Path(__file__).resolve()
    for parent in [here.parent, *here.parents]:
        if (parent / "manifest.json").is_file() and (parent / "tools" / "verify_release.py").is_file():
            candidates.append(parent)
            break
    for cand in candidates:
        if cand.is_dir() and (cand / "manifest.json").is_file() and (cand / "tools" / "verify_release.py").is_file():
            return cand.resolve(), None
    # Standalone skill: release.json lets the engine fetch the pinned tarball
    # on demand.  Allow that, but warn clearly that network will be needed.
    rel_json = here.parents[1] / "release.json" if len(here.parents) > 1 else None
    if rel_json is not None and rel_json.is_file():
        try:
            meta = json.loads(rel_json.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            meta = None
        if isinstance(meta, dict) and str(meta.get("tarball_url") or "").strip():
            return None, "尚未在本地解压 release；写入时将按 release.json 下载固定 tarball（需要网络与 SHA-256 校验）。"
    return None, None


def validate_runtime_env(
    state_dir: Path,
    state: Mapping[str, Any],
    *,
    expected_flasher_sha256: str | None = FLASHER_APPLY_SHA256,
    work_dir: Path | None = None,
) -> RuntimeEnv:
    """Validate host-side prerequisites for a real apply (section 6)."""

    warnings: list[str] = []

    raw_work = state.get("work")
    if work_dir is not None:
        work = Path(work_dir).expanduser().resolve()
    elif isinstance(raw_work, str) and raw_work.strip():
        work = Path(raw_work).expanduser()
        if not work.is_absolute():
            work = Path(state_dir) / work
        work = work.resolve()
    else:
        raise RefusedError("state 缺少 work 路径，无法真实写入；请先运行终端一键安装 skill。")
    if not work.is_dir():
        raise RefusedError(f"work 目录不存在：{work}；请先运行终端一键安装 skill 准备构建工作区。")

    raw_flasher = state.get("flasher_dir")
    if isinstance(raw_flasher, str) and raw_flasher.strip():
        flasher = Path(raw_flasher).expanduser()
        if not flasher.is_absolute():
            flasher = Path(state_dir) / flasher
    else:
        flasher = Path(state_dir) / "flasher"
    flasher = flasher.resolve()
    if not flasher.is_dir():
        raise RefusedError("flasher 目录不存在；请先运行终端一键安装 skill 的 bootstrap 阶段，再启动 bridge。")
    scripts = flasher / FLASHER_SCRIPT_DIR
    pinned = scripts / "apply_build50_patches.py"
    if not pinned.is_file():
        raise RefusedError("flasher 缺少固定脚本 apply_build50_patches.py；请重新 bootstrap flasher。")
    if expected_flasher_sha256:
        actual = sha256_file(pinned)
        if actual != expected_flasher_sha256.lower():
            raise RefusedError("flasher 固定脚本 apply_build50_patches.py 的 SHA-256 与固定值不符；拒绝写入。")
    for extra in FLASHER_REQUIRED_SCRIPTS:
        if not (scripts / extra).is_file():
            raise RefusedError(f"flasher 缺少 {extra}；请重新 bootstrap flasher。")

    release_dir, release_warning = _resolve_release_dir(Path(state_dir), state)
    if release_dir is None:
        if release_warning is None:
            raise RefusedError(
                "未找到可用的 release 目录（state.release_dir / state_dir/release / skill 旁 manifest.json）；"
                "请先在终端完成 release 校验或运行 bootstrap。"
            )
        warnings.append(release_warning)
        warnings.append("若离线环境，请先在终端完成 release 下载/校验后再用真实模式启动 bridge。")
    return RuntimeEnv(
        work=work,
        flasher_dir=flasher,
        flasher_scripts=scripts,
        release_dir=release_dir,
        warnings=tuple(warnings),
    )


def read_state(state_dir: Path) -> dict[str, Any]:
    path = Path(state_dir) / "state.json"
    if not path.is_file():
        raise RefusedError(
            f"未找到 state.json（{path}）；请先在终端运行一键安装 skill（至少完成 package 阶段）。"
        )
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RefusedError(f"无法读取/解析 state.json（{type(exc).__name__}）；请先在终端运行一键安装 skill。") from exc
    if not isinstance(data, dict):
        raise RefusedError("state.json 顶层不是 JSON 对象；拒绝使用。")
    return data


# ---------------------------------------------------------------------------
# Identity: P-256 key files, signing, token
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Identity:
    identity_dir: Path
    key_path: Path
    openssl: str
    raw_public_key: bytes
    public_key_der: bytes
    public_key_pem: bytes
    key_id: str
    fingerprint: str
    public_key_b64: str


def find_openssl() -> str:
    found = shutil.which("openssl")
    if not found:
        raise DependencyError(
            "未找到 openssl CLI；桥接需要 OpenSSL 生成 P-256 密钥并签名更新清单（macOS: brew install openssl；"
            "Ubuntu: apt-get install openssl）。"
        )
    return found


def _run_openssl(cmd: Sequence[str], *, input_bytes: bytes | None = None, timeout: float = 30.0) -> subprocess.CompletedProcess[bytes]:
    try:
        return subprocess.run(
            [str(c) for c in cmd],
            input=input_bytes,
            capture_output=True,
            timeout=timeout,
        )
    except OSError as exc:
        raise DependencyError(f"无法执行 openssl：{exc.strerror or type(exc).__name__}") from exc
    except subprocess.TimeoutExpired as exc:
        raise RefusedError("openssl 命令超时；请检查系统负载后重试。") from exc


def _derive_public_der(openssl: str, key_path: Path) -> bytes:
    attempts = [
        [openssl, "pkey", "-in", str(key_path), "-pubout", "-outform", "DER"],
        [openssl, "ec", "-in", str(key_path), "-pubout", "-outform", "DER"],
    ]
    for cmd in attempts:
        proc = _run_openssl(cmd, timeout=30)
        if proc.returncode == 0 and proc.stdout:
            return proc.stdout
    raise RefusedError(
        "无法从身份私钥推导 P-256 公钥（私钥可能损坏或不是 EC 密钥）；请恢复备份或删除 identity 目录后重新配对。"
    )


def sign_payload(openssl: str, key_path: Path, payload: bytes) -> bytes:
    """Return an ASN.1 DER ECDSA-SHA256 signature over the exact payload bytes."""

    proc = _run_openssl([openssl, "dgst", "-sha256", "-sign", str(key_path)], input_bytes=payload, timeout=30)
    if proc.returncode != 0 or not proc.stdout:
        raise RefusedError("openssl 对更新清单签名失败；请检查身份私钥与 openssl 安装。")
    sig = proc.stdout
    if len(sig) < 8 or len(sig) > 128 or sig[0] != 0x30:
        raise RefusedError("openssl 返回的 ECDSA 签名不是合法的 ASN.1 DER；请检查 openssl 版本。")
    return sig


def _verify_signature_with_openssl(openssl: str, pub_pem_path: Path, payload: bytes, signature: bytes) -> bool:
    fd, sig_tmp = tempfile.mkstemp(prefix=".sig-", suffix=".der", dir=str(pub_pem_path.parent))
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(signature)
        proc = _run_openssl(
            [openssl, "dgst", "-sha256", "-verify", str(pub_pem_path), "-signature", sig_tmp],
            input_bytes=payload,
            timeout=30,
        )
        return proc.returncode == 0 and b"Verified OK" in (proc.stdout or b"")
    finally:
        try:
            os.unlink(sig_tmp)
        except OSError:
            pass


def ensure_identity(bridge_dir: Path, openssl: str) -> Identity:
    """Load or create the persistent P-256 signing identity under bridge/identity."""

    identity_dir = Path(bridge_dir) / "identity"
    if identity_dir.exists() and not identity_dir.is_dir():
        raise RefusedError(f"bridge identity 路径不是目录：{identity_dir}")
    try:
        identity_dir.mkdir(parents=True, exist_ok=True)
        os.chmod(identity_dir, 0o700)
    except OSError as exc:
        raise RefusedError(f"无法创建/保护 bridge identity 目录（{exc.strerror or 'OSError'}）。") from exc

    key_path = identity_dir / "ecdsa-p256.pem"
    der_path = identity_dir / "public-key.der"
    pem_path = identity_dir / "public-key.pem"
    raw_path = identity_dir / "public-key.raw"
    txt_path = identity_dir / "public-key.txt"
    public_paths = (der_path, pem_path, raw_path, txt_path)

    if key_path.is_symlink():
        raise RefusedError("bridge 身份私钥不能是符号链接；请恢复真实密钥文件。")

    if not key_path.exists():
        if any(p.exists() or p.is_symlink() for p in public_paths):
            raise RefusedError(
                "检测到 bridge 身份公钥文件但缺少私钥 ecdsa-p256.pem；为保护已配对的指纹，拒绝静默更换密钥。"
                "请恢复私钥备份，或备份并删除 identity 目录后让 iPad 重新配对。"
            )
        fd, tmp_key = tempfile.mkstemp(prefix=".key-", suffix=".pem", dir=str(identity_dir))
        os.close(fd)
        tmp_path = Path(tmp_key)
        try:
            gen_cmds = [
                [openssl, "genpkey", "-algorithm", "EC", "-pkeyopt", "ec_paramgen_curve:P-256", "-out", str(tmp_path)],
                [openssl, "ecparam", "-name", "prime256v1", "-genkey", "-noout", "-out", str(tmp_path)],
            ]
            generated = False
            last_err = ""
            for cmd in gen_cmds:
                proc = _run_openssl(cmd, timeout=30)
                if proc.returncode == 0 and tmp_path.is_file() and tmp_path.stat().st_size > 0:
                    generated = True
                    break
                last_err = (proc.stderr or b"").decode("utf-8", "replace").strip().splitlines()[-1:] or [""]
                last_err = last_err[0]
            if not generated:
                raise RefusedError(
                    "openssl 生成 P-256 密钥失败；请确认 openssl 可用且版本支持 EC P-256"
                    + (f"（{last_err[:120]}）" if last_err else "")
                )
            os.chmod(tmp_path, 0o600)
            # Derive before installing so a failure never leaves a half identity.
            der = _derive_public_der(openssl, tmp_path)
            extract_p256_raw_from_spki(der)
            os.replace(tmp_path, key_path)
            os.chmod(key_path, 0o600)
        except ValueError as exc:
            raise RefusedError(f"openssl 生成的公钥不是 P-256/65 字节 X9.63 点：{exc}") from exc
        finally:
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass
    else:
        try:
            os.chmod(key_path, 0o600)
        except OSError as exc:
            raise RefusedError(f"无法将身份私钥权限设为 0600（{exc.strerror or 'OSError'}）。") from exc

    der = _derive_public_der(openssl, key_path)
    try:
        raw = extract_p256_raw_from_spki(der)
    except ValueError as exc:
        raise RefusedError(f"身份私钥不是 P-256/prime256v1 密钥或公钥格式异常：{exc}") from exc
    pem = public_key_pem_from_der(der)
    key_id = key_id_from_raw(raw)
    fingerprint = fingerprint_for_key_id(key_id)
    raw_b64 = base64.b64encode(raw).decode("ascii")
    txt = (
        "OPD2515 bridge identity (public)\n"
        f"alg: {FEED_ALG}\n"
        f"key_id: {key_id}\n"
        f"fingerprint: {fingerprint}\n"
        f"raw_public_key_base64: {raw_b64}\n"
    ).encode("utf-8")

    # Public artifacts are derived from the private key; keep them in sync.
    wanted: tuple[tuple[Path, bytes, int], ...] = (
        (der_path, der, 0o644),
        (pem_path, pem, 0o644),
        (raw_path, raw, 0o644),
        (txt_path, txt, 0o644),
    )
    for path, data, mode in wanted:
        try:
            same = path.is_file() and not path.is_symlink() and path.read_bytes() == data
        except OSError:
            same = False
        if not same:
            try:
                atomic_write(path, data, mode)
            except OSError as exc:
                raise RefusedError(f"无法写入身份公钥文件 {path.name}（{exc.strerror or 'OSError'}）。") from exc

    # Self-test: sign/verify with the freshly loaded key before serving.
    probe = b"opd2515-bridge-identity-selftest-v1\n"
    sig = sign_payload(openssl, key_path, probe)
    if not _verify_signature_with_openssl(openssl, pem_path, probe, sig):
        raise RefusedError("P-256 签名自检失败；请检查 openssl 与身份文件。")

    return Identity(
        identity_dir=identity_dir,
        key_path=key_path,
        openssl=openssl,
        raw_public_key=raw,
        public_key_der=der,
        public_key_pem=pem,
        key_id=key_id,
        fingerprint=fingerprint,
        public_key_b64=raw_b64,
    )


_TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{32}$")


def load_or_create_token(bridge_dir: Path, *, reset: bool = False) -> str:
    """Persist/load the 32-char URL token under bridge/token (0600)."""

    bridge_dir = Path(bridge_dir)
    bridge_dir.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(bridge_dir, 0o700)
    except OSError as exc:
        raise RefusedError(f"无法设置 bridge 目录权限为 0700（{exc.strerror or 'OSError'}）。") from exc
    token_path = bridge_dir / "token"
    if reset or not token_path.exists():
        token = secrets.token_urlsafe(24)
        if not _TOKEN_RE.fullmatch(token):
            token = secrets.token_urlsafe(24)
        try:
            atomic_write(token_path, (token + "\n").encode("ascii"), 0o600)
        except OSError as exc:
            raise RefusedError(f"无法写入 bridge token 文件（{exc.strerror or 'OSError'}）。") from exc
        return token
    if token_path.is_symlink() or not token_path.is_file():
        raise RefusedError("bridge token 路径异常（不是普通文件）；请检查 state-dir/bridge 或使用 --reset-token。")
    try:
        raw = token_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise RefusedError("无法读取 bridge token 文件；请使用 --reset-token 重新生成。") from exc
    token = raw.strip()
    if not _TOKEN_RE.fullmatch(token):
        raise RefusedError("bridge token 文件格式异常（应为 32 位 URL-safe 字符）；请使用 --reset-token 重新生成。")
    try:
        os.chmod(token_path, 0o600)
    except OSError as exc:
        raise RefusedError(f"无法将 bridge token 权限设为 0600（{exc.strerror or 'OSError'}）。") from exc
    return token


# ---------------------------------------------------------------------------
# Text sanitization (feed notes, ack, status messages, errors)
# ---------------------------------------------------------------------------

_GENERIC_PATH_RE = re.compile(
    r"(?<![\w./:-])(?:~|\.{1,2})?/[A-Za-z0-9._~@%+,\-]+(?:/[A-Za-z0-9._~@%+,\-]+)*"
)
_WINDOWS_PATH_RE = re.compile(r"\b[A-Za-z]:\\[^\s\"']+")
_KEY_BLOCK_RE = re.compile(
    r"-{2,}\s*BEGIN [A-Z0-9 ]*PRIVATE KEY-{2,}.*?-{2,}\s*END [A-Z0-9 ]*PRIVATE KEY-{2,}",
    re.DOTALL,
)
_KEY_MARKER_RE = re.compile(r"-{2,}\s*(?:BEGIN|END) [A-Z0-9 ]*PRIVATE KEY-{2,}")
_KEY_BEGIN_RE = re.compile(r"^-{2,}\s*BEGIN [A-Z0-9 ]*PRIVATE KEY-{2,}$")
_KEY_END_RE = re.compile(r"^-{2,}\s*END [A-Z0-9 ]*PRIVATE KEY-{2,}$")


def _clean_control(text: str) -> str:
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]+", " ", text)


def _sensitive_values(
    state_dir: Path,
    work_dir: Path | None,
    bridge_dir: Path | None,
    token: str | None,
) -> list[str]:
    values: list[str] = []
    for p in (state_dir, work_dir, bridge_dir, Path(__file__).resolve().parent, Path(__file__).resolve().parent.parent):
        if p is not None:
            values.append(str(p))
    try:
        values.append(str(Path.home()))
    except Exception:
        pass
    if token:
        values.append(token)
    return sorted({v for v in values if v and len(v) >= 3}, key=len, reverse=True)


def redact_text(
    text: str,
    *,
    state_dir: Path,
    work_dir: Path | None = None,
    bridge_dir: Path | None = None,
    token: str | None = None,
    extra_secrets: Iterable[str] = (),
) -> str:
    """Remove host paths, usernames, hostnames, tokens and key material."""

    if not text:
        return ""
    out = text
    for secret in extra_secrets:
        if secret:
            out = out.replace(secret, "<已隐藏>")
    out = _KEY_BLOCK_RE.sub("<已隐藏私钥>", out)
    out = _KEY_MARKER_RE.sub("<已隐藏私钥>", out)
    for value in _sensitive_values(state_dir, work_dir, bridge_dir, token):
        out = out.replace(value, "<路径>" if value != token else "<令牌>")
    out = _WINDOWS_PATH_RE.sub("<路径>", out)
    out = _GENERIC_PATH_RE.sub("<路径>", out)
    try:
        hostname = socket.gethostname()
        if hostname and len(hostname) >= 4:
            out = re.sub(re.escape(hostname), "<主机>", out, flags=re.IGNORECASE)
    except Exception:
        pass
    try:
        user = getpass.getuser()
        if user and len(user) >= 4:
            out = out.replace(user, "<用户>")
            # Also handle the common case of a home basename like /Users/alice.
            out = out.replace(f"/Users/{user}", "<路径>")
            out = out.replace(f"/home/{user}", "<路径>")
    except Exception:
        pass
    out = _clean_control(out)
    out = re.sub(r"\s+", " ", out).strip()
    return out


def sanitize_note_line(
    text: str,
    *,
    state_dir: Path,
    work_dir: Path | None = None,
    bridge_dir: Path | None = None,
    token: str | None = None,
) -> str:
    cleaned = redact_text(
        text,
        state_dir=state_dir,
        work_dir=work_dir,
        bridge_dir=bridge_dir,
        token=token,
    )
    return cleaned[:MAX_NOTE_CHARS]


def parse_notes_file(
    path: Path,
    *,
    state_dir: Path,
    work_dir: Path | None,
    bridge_dir: Path | None,
    token: str | None,
) -> list[str]:
    """Parse up to 8 Markdown-ish note lines from ``--notes-file``."""

    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise UsageError(f"无法读取 --notes-file：{path}（{exc.strerror or 'OSError'}）") from exc
    notes: list[str] = []
    in_key_block = False
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        # Never treat PEM private-key material as notes (and skip the whole
        # block, even if Markdown-ish leading dashes look like a bullet).
        if _KEY_BEGIN_RE.match(line):
            in_key_block = True
            continue
        if in_key_block:
            if _KEY_END_RE.match(line):
                in_key_block = False
            continue
        if _KEY_END_RE.match(line) or _KEY_MARKER_RE.fullmatch(line):
            continue
        if line.startswith("#"):
            continue
        if len(line) >= 3 and set(line) <= set("-*_ "):
            continue
        # Strip Markdown blockquote markers and bullet markers (repeatable).
        # A bullet marker must be followed by whitespace so that e.g.
        # "----" rules / key markers are never mangled into content.
        for _ in range(6):
            before = line
            line = line.lstrip()
            if line.startswith(">"):
                line = line[1:].lstrip()
                continue
            m = re.match(r"^(?:[-*+•]\s+)", line)
            if m and m.end() > 0:
                line = line[m.end():].lstrip()
                continue
            if line == before:
                break
        if not line or line.startswith("#"):
            continue
        if _KEY_MARKER_RE.fullmatch(line):
            continue
        note = sanitize_note_line(
            line,
            state_dir=state_dir,
            work_dir=work_dir,
            bridge_dir=bridge_dir,
            token=token,
        )
        if not note:
            continue
        notes.append(note)
        if len(notes) >= MAX_NOTES:
            break
    return notes


def default_notes(release: str, build_id: str, package: PackageInfo) -> list[str]:
    notes = [
        "目标槽位：NEXT；Stable 不会被修改",
        f"版本：{release} · build_id：{build_id}",
        f"更新包：{len(package.files)} 个文件，共 {package.bundle_bytes} 字节",
        "Mac 在本地备份 p17、写入 NEXT，并做 6/6 全盘回读校验",
        "完成后长按 音量上+电源 → 选择 iPadOS 27 → NEXT",
    ]
    return [note[:MAX_NOTE_CHARS] for note in notes[:MAX_NOTES]]


# ---------------------------------------------------------------------------
# Feed payload / wrapper and result building
# ---------------------------------------------------------------------------


def build_feed_payload(
    *,
    session: str,
    feed_id: str,
    release: str,
    build_id: str,
    package: PackageInfo,
    dry_run: bool,
    ack_timeout_s: float,
    notes: list[str],
    generated_at: str | None = None,
) -> dict[str, Any]:
    return {
        "schema": FEED_SCHEMA,
        "kind": FEED_KIND,
        "session": session,
        "feed_id": feed_id,
        "generated_at": generated_at or now_iso(),
        "release": release,
        "build_id": build_id,
        "target_slot": TARGET_SLOT,
        "device": DEVICE_NAME,
        "bundle_sha256": package.bundle_sha256,
        "bundle_bytes": package.bundle_bytes,
        "files": [{"name": f.name, "bytes": f.bytes, "sha256": f.sha256} for f in package.files],
        "dry_run": bool(dry_run),
        "apply": {
            "requires_host": True,
            "reboot_mode": "android",
            "ack_timeout_s": json_number(ack_timeout_s),
            "instructions": list(APPLY_INSTRUCTIONS),
        },
        "notes": list(notes),
        "transport_note": TRANSPORT_NOTE,
    }


def build_feed_wrapper(
    identity: Identity,
    payload: dict[str, Any],
    *,
    openssl: str | None = None,
) -> tuple[dict[str, Any], bytes]:
    """Serialize payload bytes, sign them and return (wrapper, payload_bytes)."""

    payload_bytes = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    sig = sign_payload(openssl or identity.openssl, identity.key_path, payload_bytes)
    wrapper = {
        "schema": FEED_SCHEMA,
        "alg": FEED_ALG,
        "key_id": identity.key_id,
        "public_key": identity.public_key_b64,
        "payload": base64.b64encode(payload_bytes).decode("ascii"),
        "signature": base64.b64encode(sig).decode("ascii"),
    }
    return wrapper, payload_bytes


def _sanitize_result_files(candidate: Any) -> list[dict[str, Any]] | None:
    """Return six clean {name,bytes,sha256} entries or None."""

    if not isinstance(candidate, list):
        return None
    by_name: dict[str, dict[str, Any]] = {}
    for item in candidate:
        if not isinstance(item, dict):
            continue
        raw_name = item.get("name")
        if not isinstance(raw_name, str):
            continue
        name = Path(raw_name.replace("\\", "/")).name
        if name not in REQUIRED_FILES or name in by_name:
            continue
        size = item.get("bytes")
        digest = item.get("sha256")
        if isinstance(size, bool) or not isinstance(size, int) or size < 0:
            continue
        if not is_hex(digest, 64):
            continue
        by_name[name] = {"name": name, "bytes": size, "sha256": str(digest).lower()}
    if set(by_name) != set(REQUIRED_FILES):
        return None
    return [by_name[name] for name in sorted(REQUIRED_FILES)]


def build_result(state: Mapping[str, Any], package: PackageInfo) -> dict[str, Any]:
    """Build the sanitized ``result`` object from state + validated package."""

    stages = state.get("stages") if isinstance(state.get("stages"), dict) else {}
    install = stages.get("install") if isinstance(stages.get("install"), dict) else {}
    report = install.get("report") if isinstance(install.get("report"), dict) else {}
    backup = install.get("backup") if isinstance(install.get("backup"), dict) else {}

    p17_hash = lower_hex(install.get("p17_after_full_sha256"), 64)
    backup_hash = lower_hex(backup.get("sha256"), 64) or lower_hex(install.get("backup_sha256"), 64)

    cold_raw = report.get("cold_verified_files", install.get("cold_verified_files"))
    cold: int | None = None
    if isinstance(cold_raw, int) and not isinstance(cold_raw, bool) and 0 <= cold_raw <= 6:
        cold = cold_raw

    raw_slot = report.get("slot", install.get("slot"))
    slot = "next"
    if isinstance(raw_slot, str) and raw_slot.strip() == "next":
        slot = "next"

    files = _sanitize_result_files(report.get("files"))
    if files is None:
        files = _sanitize_result_files(install.get("files"))
    if files is None:
        files = [{"name": f.name, "bytes": f.bytes, "sha256": f.sha256} for f in package.files]

    return {
        "p17_after_full_sha256": p17_hash,
        "backup_sha256": backup_hash,
        "cold_verified_files": cold,
        "slot": slot,
        "files": files,
    }


def label_for_output_line(line: str) -> str | None:
    for marker, label in APPLY_LABEL_MARKERS:
        if marker in line:
            return label
    return None


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------


@dataclass
class BridgeConfig:
    state_dir: Path
    work: Path | None = None
    host: str = DEFAULT_HOST
    port: int = DEFAULT_PORT
    advertise_host: str | None = None
    no_apply: bool = False
    allow_reapply: bool = False
    reset_token: bool = False
    serial: str | None = None
    min_battery: int = DEFAULT_MIN_BATTERY
    ack_timeout: float = DEFAULT_ACK_TIMEOUT_S
    apply_timeout: float = DEFAULT_APPLY_TIMEOUT_S
    poll: float = DEFAULT_POLL_S
    notes_file: Path | None = None
    release: str | None = None
    check: bool = False
    json: bool = False
    # Injectable for offline tests; CLI always uses defaults.
    adb_bin: str | None = None
    worker_command: list[str] | None = None
    expected_flasher_sha256: str | None = FLASHER_APPLY_SHA256
    echo: bool = True
    stdout: TextIO | None = None


def config_from_args(args: argparse.Namespace) -> BridgeConfig:
    return BridgeConfig(
        state_dir=Path(args.state_dir),
        work=Path(args.work) if getattr(args, "work", None) else None,
        host=args.host,
        port=args.port,
        advertise_host=args.advertise_host,
        no_apply=bool(args.no_apply),
        allow_reapply=bool(args.allow_reapply),
        reset_token=bool(args.reset_token),
        serial=args.serial,
        min_battery=args.min_battery,
        ack_timeout=args.ack_timeout,
        apply_timeout=args.apply_timeout,
        poll=args.poll,
        notes_file=Path(args.notes_file) if getattr(args, "notes_file", None) else None,
        release=args.release,
        check=bool(args.check),
        json=bool(getattr(args, "json", False)),
    )


def validate_config(config: BridgeConfig) -> None:
    def bad(msg: str) -> None:
        raise UsageError(msg)

    try:
        state_dir = Path(config.state_dir)
    except TypeError:
        bad("--state-dir 必须是路径")
    if not str(state_dir).strip():
        bad("--state-dir 不能为空")
    if config.work is not None:
        try:
            Path(config.work)
        except TypeError:
            bad("--work 必须是路径")
    host = str(config.host or "").strip()
    if not host or any(ch.isspace() for ch in host) or "/" in host:
        bad("--host 不是合法的主机/IP 地址")
    if config.advertise_host is not None:
        adv = str(config.advertise_host).strip()
        if not adv or any(ch.isspace() for ch in adv) or "://" in adv or "/" in adv:
            bad("--advertise-host 只接受主机名或 IP（不要带协议/路径）")
    if isinstance(config.port, bool) or not isinstance(config.port, int) or not (0 <= config.port <= 65535):
        bad("--port 必须在 0..65535（默认 8787）")
    if isinstance(config.min_battery, bool) or not isinstance(config.min_battery, int) or not (0 <= config.min_battery <= 100):
        bad("--min-battery 必须在 0..100（默认 30）")
    for name, value in (
        ("--ack-timeout", config.ack_timeout),
        ("--apply-timeout", config.apply_timeout),
        ("--poll", config.poll),
    ):
        try:
            f = float(value)
        except (TypeError, ValueError):
            bad(f"{name} 必须是正数")
        if not math.isfinite(f) or f <= 0:
            bad(f"{name} 必须是正数")
    if config.serial is not None:
        serial = str(config.serial).strip()
        if not serial or any(ch.isspace() for ch in serial):
            bad("--serial 不能为空或包含空白字符")
    if config.release is not None:
        release = str(config.release).strip()
        if not release or not re.fullmatch(r"v?[A-Za-z0-9._+-]{1,40}", release):
            bad("--release 格式不合法（示例：v0.1.6）")
    if config.notes_file is not None:
        p = Path(config.notes_file).expanduser()
        if not p.is_file():
            bad(f"--notes-file 不存在或不是普通文件：{p}")
    if config.worker_command is not None:
        if not isinstance(config.worker_command, (list, tuple)) or not config.worker_command:
            bad("worker_command 必须是非空参数列表")
        if any(not isinstance(x, str) or not x for x in config.worker_command):
            bad("worker_command 每项必须是非空字符串")
        config.worker_command = list(config.worker_command)
    if config.expected_flasher_sha256 is not None:
        if not is_hex(config.expected_flasher_sha256, 64):
            bad("expected_flasher_sha256 必须是 64 位十六进制")
        config.expected_flasher_sha256 = str(config.expected_flasher_sha256).lower()
    if config.adb_bin is not None:
        if not isinstance(config.adb_bin, str) or not config.adb_bin.strip():
            bad("adb_bin 必须是非空路径")
    if not isinstance(config.echo, bool):
        bad("echo 必须是布尔值")


# ---------------------------------------------------------------------------
# URL helpers
# ---------------------------------------------------------------------------


def detect_lan_ipv4() -> list[str]:
    found: list[str] = []

    def add(ip: str) -> None:
        try:
            addr = ipaddress.IPv4Address(ip)
        except ValueError:
            return
        if addr.is_loopback or addr.is_link_local or addr.is_unspecified or addr.is_multicast:
            return
        text = str(addr)
        if text not in found:
            found.append(text)

    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            add(str(info[4][0]))
    except OSError:
        pass
    for target in (("10.255.255.255", 1), ("8.8.8.8", 80)):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.connect(target)
            add(str(sock.getsockname()[0]))
        except OSError:
            pass
        finally:
            sock.close()
    return found


def resolve_feed_hosts(
    host: str,
    advertise_host: str | None = None,
    detected: Sequence[str] | None = None,
) -> list[str]:
    """Choose advertised feed-URL hosts (advertise override > bind host > LAN)."""

    if advertise_host:
        return [str(advertise_host).strip()]
    h = str(host or "").strip()
    if h in ("127.0.0.1", "localhost", "::1", "[::1]"):
        return [h.strip("[]")]
    if h not in ("0.0.0.0", "::", "", "*"):
        return [h]
    ips = list(detected) if detected is not None else detect_lan_ipv4()
    return ips or ["127.0.0.1"]


def _url_host_part(host: str) -> str:
    if ":" in host and not host.startswith("["):
        return f"[{host}]"
    return host


def feed_urls_for_hosts(hosts: Sequence[str], port: int, token: str) -> list[str]:
    if port <= 0:
        return []
    return [
        f"http://{_url_host_part(h)}:{port}/u/{token}/feed.json"
        for h in hosts
    ]


# ---------------------------------------------------------------------------
# Device readiness & command helpers
# ---------------------------------------------------------------------------


@dataclass
class DeviceResult:
    kind: str  # "ready" | "wait" | "failed" | "timeout" | "cancelled"
    message: str = ""
    serial: str | None = None
    battery: int | None = None
    model: str | None = None
    device: str | None = None


class DeviceProbeError(Exception):
    pass


@dataclass
class CommandResult:
    returncode: int
    timed_out: bool
    tail: list[str]


def default_install_command(
    state_dir: Path,
    work: Path,
    serial: str | None,
    *,
    python: str | None = None,
    script: str | None = None,
) -> list[str]:
    py = python or sys.executable
    sc = script or str(Path(__file__).resolve().parent / "opd2515_oneclick_install.py")
    cmd = [
        py,
        sc,
        "install",
        "--mode",
        "next",
        "--confirm-write",
        "--force-install",
        "--state-dir",
        str(state_dir),
        "--work",
        str(work),
    ]
    if serial:
        cmd += ["--serial", serial]
    return cmd


def label_for_marker_line(line: str) -> str | None:  # pragma: no cover - alias kept for clarity
    return label_for_output_line(line)


# ---------------------------------------------------------------------------
# BridgeApp: state machine, feed/ack/status, apply worker
# ---------------------------------------------------------------------------


class BridgeApp:
    """Protocol state machine + apply worker, independent of HTTP plumbing."""

    def __init__(self, config: BridgeConfig):
        validate_config(config)
        self.config = config
        self._out_stream: TextIO = config.stdout if config.stdout is not None else sys.stdout
        self._print_lock = threading.Lock()
        self._lock = threading.RLock()

        self.state_dir = Path(config.state_dir).expanduser()
        if not self.state_dir.exists() or not self.state_dir.is_dir():
            raise RefusedError(
                f"state 目录不存在：{self.state_dir}；请先在终端运行一键安装 skill（至少完成 package 阶段）。"
            )
        self.state_dir = self.state_dir.resolve()
        self.state = read_state(self.state_dir)

        # --work override must match state.work (section 7).
        state_work_raw = self.state.get("work")
        state_work: Path | None = None
        if isinstance(state_work_raw, str) and state_work_raw.strip():
            state_work = Path(state_work_raw).expanduser()
            if not state_work.is_absolute():
                state_work = self.state_dir / state_work
            state_work = state_work.resolve()
        if config.work is not None:
            cli_work = Path(config.work).expanduser().resolve()
            if state_work is not None and state_work != cli_work:
                raise UsageError(
                    f"state 属于 work={state_work}，与 --work {cli_work} 不一致；请使用匹配的 --state-dir/--work。"
                )
            self.work_dir: Path | None = cli_work
        else:
            self.work_dir = state_work

        self.release = normalize_release(self.state, config.release)
        self.build_id = normalize_build_id(self.state)
        self.package = validate_package(
            self.state_dir,
            self.state,
            release=self.release,
            build_id=self.build_id,
        )
        self.flow = check_flow_eligibility(self.state)

        self.runtime_env: RuntimeEnv | None = None
        self.warnings: list[str] = []
        if not config.no_apply:
            self.runtime_env = validate_runtime_env(
                self.state_dir,
                self.state,
                expected_flasher_sha256=config.expected_flasher_sha256,
                work_dir=self.work_dir,
            )
            self.warnings.extend(self.runtime_env.warnings)

        self.dry_run = bool(config.no_apply)
        self.ack_timeout = float(config.ack_timeout)
        self.apply_timeout = float(config.apply_timeout)
        self.poll = float(config.poll)
        self.min_battery = int(config.min_battery)
        self._explicit_serial: str | None = (
            str(config.serial).strip() if config.serial is not None else None
        )
        if self._explicit_serial is None:
            raw_serial = self.state.get("adb_serial")
            if isinstance(raw_serial, str) and raw_serial.strip():
                self._explicit_serial = raw_serial.strip()

        # Bridge-owned files under <state-dir>/bridge/.
        self.bridge_dir = self.state_dir / "bridge"
        try:
            self.bridge_dir.mkdir(parents=True, exist_ok=True)
            os.chmod(self.bridge_dir, 0o700)
        except OSError as exc:
            raise RefusedError(f"无法创建/保护 bridge 目录（{exc.strerror or 'OSError'}）。") from exc
        self.openssl = find_openssl()
        self.identity = ensure_identity(self.bridge_dir, self.openssl)
        self.token = load_or_create_token(self.bridge_dir, reset=bool(config.reset_token))

        # Session + immutable signed feed.
        self.session = secrets.token_hex(8)
        self.feed_id = compute_feed_id(self.session, self.package.bundle_sha256, self.release, self.build_id)
        notes: list[str] = []
        if config.notes_file is not None:
            notes = parse_notes_file(
                Path(config.notes_file).expanduser(),
                state_dir=self.state_dir,
                work_dir=self.work_dir,
                bridge_dir=self.bridge_dir,
                token=self.token,
            )
        if not notes:
            notes = default_notes(self.release, self.build_id, self.package)
        self.notes = notes[:MAX_NOTES]
        self.payload = build_feed_payload(
            session=self.session,
            feed_id=self.feed_id,
            release=self.release,
            build_id=self.build_id,
            package=self.package,
            dry_run=self.dry_run,
            ack_timeout_s=self.ack_timeout,
            notes=self.notes,
        )
        self.payload_bytes = json.dumps(self.payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        sig = sign_payload(self.openssl, self.identity.key_path, self.payload_bytes)
        self.wrapper: dict[str, Any] = {
            "schema": FEED_SCHEMA,
            "alg": FEED_ALG,
            "key_id": self.identity.key_id,
            "public_key": self.identity.public_key_b64,
            "payload": base64.b64encode(self.payload_bytes).decode("ascii"),
            "signature": base64.b64encode(sig).decode("ascii"),
        }

        # Initial protocol state (section 6 "already applied" detection).
        applied = detect_applied(self.state, self.package)
        self.applied_warning = applied.warning
        self._apply_id: str | None = None
        self._ack: dict[str, Any] | None = None
        self._result: dict[str, Any] | None = None
        self._accepted_at: str | None = None
        self._started_at: str | None = None
        self._finished_at: str | None = None
        self._updated_at = now_iso()
        self._can_apply = True
        self._progress: dict[str, Any] = {"step": 0, "total": 4, "label": READY_LABEL}
        self._message = READY_MESSAGE
        self._next_steps: list[str] = list(READY_NEXT_STEPS)
        self._phase_history: list[str] = []
        self._progress_history: list[str] = []
        self._worker_thread: threading.Thread | None = None
        self._cancel_event = threading.Event()
        self.shutdown_requested = False

        if applied.applied and not self.dry_run and not config.allow_reapply:
            self.phase = "applied"
            self._can_apply = False
            self._result = build_result(self.state, self.package)
            self._message = APPLIED_INITIAL_MESSAGE
            self._progress = {"step": 3, "total": 4, "label": APPLIED_LABEL}
            self._next_steps = list(APPLIED_NEXT_STEPS)
            stages = self.state.get("stages") if isinstance(self.state.get("stages"), dict) else {}
            install = stages.get("install") if isinstance(stages.get("install"), dict) else {}
            self._finished_at = parse_iso_timestamp(install.get("completed_at"))
        else:
            self.phase = "ready"
        self._record_phase_locked(self.phase)
        self._record_progress_locked(self._progress["label"])

        self.url_hosts = resolve_feed_hosts(config.host, config.advertise_host)

    # -- output helpers -----------------------------------------------------

    def _out(self, text: str) -> None:
        """Write directly to the configured stdout (used for startup/check)."""

        with self._print_lock:
            try:
                self._out_stream.write(text + ("" if text.endswith("\n") else "\n"))
                self._out_stream.flush()
            except Exception:
                pass

    def _raw_out(self, text: str) -> None:
        with self._print_lock:
            try:
                self._out_stream.write(text)
                self._out_stream.flush()
            except Exception:
                pass

    def say(self, message: str) -> None:
        """Print a terminal progress line when ``echo`` is enabled."""

        if not self.config.echo:
            return
        with self._print_lock:
            try:
                self._out_stream.write(message + ("" if message.endswith("\n") else "\n"))
                self._out_stream.flush()
            except Exception:
                pass

    # -- sanitization helpers ----------------------------------------------

    def redact(self, text: str) -> str:
        return redact_text(
            text,
            state_dir=self.state_dir,
            work_dir=self.work_dir,
            bridge_dir=self.bridge_dir,
            token=self.token,
        )

    def _sanitize_status_message(self, message: str, maxlen: int = MAX_STATUS_MESSAGE_CHARS) -> str:
        clean = self.redact(message)
        return clean[:maxlen]

    def _extract_error_line(self, lines: Sequence[str]) -> str:
        candidates = [ln.strip() for ln in lines if ln and ln.strip()]
        chosen = ""
        for ln in reversed(candidates):
            if re.match(r"^ERROR\s*[:：]", ln) or re.search(r"\bERROR\s*[:：]", ln):
                chosen = ln
                break
        if not chosen:
            for ln in reversed(candidates):
                if ln.startswith("$ ") or ln.startswith("Traceback (most recent call last)") or re.match(r'^\s*File "', ln):
                    continue
                if ln.startswith("^") or set(ln) <= set("~^ "):
                    continue
                chosen = ln
                break
        if not chosen:
            return ""
        chosen = self.redact(chosen)
        if chosen.startswith("$ "):
            return ""
        return chosen[:300]

    # -- logging/state recording (lock held) -------------------------------

    def _record_phase_locked(self, phase: str) -> None:
        if not self._phase_history or self._phase_history[-1] != phase:
            self._phase_history.append(phase)

    def _record_progress_locked(self, label: str) -> None:
        if not self._progress_history or self._progress_history[-1] != label:
            self._progress_history.append(label)

    def _set_progress_locked(self, step: int, label: str) -> None:
        self._progress = {"step": step, "total": 4, "label": label}
        self._updated_at = now_iso()
        self._record_progress_locked(label)

    def _update_applying_label(self, label: str) -> None:
        with self._lock:
            if self.phase != "applying":
                return
            if self._progress.get("label") == label:
                return
            self._progress = {"step": 2, "total": 4, "label": label}
            self._updated_at = now_iso()
            self._record_progress_locked(label)

    # -- inspection properties (tests / shutdown) ---------------------------

    @property
    def phase(self) -> str:
        return self._phase

    @phase.setter
    def phase(self, value: str) -> None:
        self._phase = value

    @property
    def phase_history(self) -> list[str]:
        with self._lock:
            return list(self._phase_history)

    @property
    def progress_history(self) -> list[str]:
        with self._lock:
            return list(self._progress_history)

    @property
    def worker_active(self) -> bool:
        t = self._worker_thread
        return t is not None and t.is_alive()

    def join_worker(self, timeout: float | None = None) -> bool:
        t = self._worker_thread
        if t is None:
            return True
        t.join(timeout=timeout)
        return not t.is_alive()

    # -- feed URLs / summaries ---------------------------------------------

    def feed_urls_for(self, port: int | None = None) -> list[str]:
        p = int(self.config.port if port is None else port)
        hosts = resolve_feed_hosts(self.config.host, self.config.advertise_host, detected=self.url_hosts)
        if self.config.advertise_host:
            hosts = [str(self.config.advertise_host).strip()]
        return feed_urls_for_hosts(hosts, p, self.token)

    def summary(self) -> dict[str, Any]:
        return {
            "ok": True,
            "schema": FEED_SCHEMA,
            "bridge_version": BRIDGE_VERSION,
            "state_dir": str(self.state_dir),
            "work": str(self.work_dir) if self.work_dir is not None else None,
            "release": self.release,
            "build_id": self.build_id,
            "target_slot": TARGET_SLOT,
            "files": [{"name": f.name, "bytes": f.bytes, "sha256": f.sha256} for f in self.package.files],
            "bundle_sha256": self.package.bundle_sha256,
            "bundle_bytes": self.package.bundle_bytes,
            "phase": self.phase,
            "can_apply": bool(self._can_apply),
            "dry_run": self.dry_run,
            "allow_reapply": bool(self.config.allow_reapply),
            "key_id": self.identity.key_id,
            "fingerprint": self.identity.fingerprint,
            "feed_id": self.feed_id,
            "feed_urls": self.feed_urls_for(self.config.port),
            "notes": list(self.notes),
            "warnings": list(self.warnings) + ([self.applied_warning] if self.applied_warning else []),
        }

    def print_check(self) -> None:
        urls = self.feed_urls_for(self.config.port)
        lines = [
            "OPD2515 OPD 更新桥接检查（--check）— 通过",
            f"  版本: bridge v{BRIDGE_VERSION}（协议 schema 1）",
            f"  state-dir: {self.state_dir}",
            f"  work: {self.work_dir or '(state 未记录)'}",
            f"  更新包: release={self.release} build_id={self.build_id} target={TARGET_SLOT} files={len(self.package.files)} bytes={self.package.bundle_bytes}",
            f"  bundle_sha256: {self.package.bundle_sha256}",
            f"  初始阶段: {self.phase}（can_apply={str(self._can_apply).lower()}，dry_run={str(self.dry_run).lower()}，allow_reapply={str(bool(self.config.allow_reapply)).lower()}）",
            f"  公钥指纹: {self.identity.fingerprint}（key_id={self.identity.key_id}）",
            "  openssl: 可用（签名自检通过）",
        ]
        for f in self.package.files:
            lines.append(f"    - {f.name}  {f.bytes} B  {f.sha256[:16]}…")
        if self.applied_warning:
            lines.append(f"  注意: {self.applied_warning}")
        for warning in self.warnings:
            lines.append(f"  注意: {warning}")
        if self.runtime_env is not None:
            lines.append(f"  flasher: {self.runtime_env.flasher_dir}")
            if self.runtime_env.release_dir is not None:
                lines.append(f"  release: {self.runtime_env.release_dir}")
        if urls:
            lines.append("  iPad App 输入用 feed URL（与启动时一致）:")
            lines.extend(f"    {u}" for u in urls)
            lines.append("  安全提示：URL 含访问令牌，请勿分享；仅限受信任的家庭局域网。")
        else:
            lines.append("  iPad feed URL: 启动服务时按实际监听端口生成（--port 0 自动分配）")
        self._out("\n".join(lines))

    def print_startup(self, port: int | None = None) -> None:
        p = int(self.config.port if port is None else port)
        urls = self.feed_urls_for(p)
        if self.dry_run:
            mode = "演练模式（--no-apply：不写盘、不重启、不调用 ADB/安装器）"
        elif self.phase == "applied":
            mode = "已应用（该更新包已写入并回读校验；不会再次写入；如需重放请加 --allow-reapply）"
        else:
            mode = "真实写入（收到 iPad 确认后自动备份 p17 并写入 NEXT）"
            if self.config.allow_reapply:
                mode += "；已启用 --allow-reapply"
        if self.phase == "applied":
            waiting = "该更新包已应用；服务继续运行，供 App 查看完成状态（Ctrl-C 退出）。"
        elif self.dry_run:
            waiting = "等待 iPad 确认（演练模式；Ctrl-C 退出）…"
        else:
            waiting = "等待 iPad 确认…（Ctrl-C 退出；写盘进行中会等待完成，请勿断电）"
        lines = [
            f"OPD2515 OPD 更新桥接服务 v{BRIDGE_VERSION}（协议 schema 1）",
            f"状态目录: {self.state_dir}",
            f"更新包: release={self.release} build_id={self.build_id} target={TARGET_SLOT} files={len(self.package.files)} bytes={self.package.bundle_bytes}",
            f"bundle SHA-256: {self.package.bundle_sha256[:16]}…（完整值见 /feed.json）",
            f"模式: {mode}",
            f"公钥指纹: {self.identity.fingerprint}（首次配对请在 iPad App 上与显示值核对）",
        ]
        if self.applied_warning:
            lines.append(f"注意: {self.applied_warning}")
        for warning in self.warnings:
            lines.append(f"注意: {warning}")
        if urls:
            lines.append("iPad App「OPD 更新」请填写以下 feed URL（任选其一）:")
            lines.extend(f"  {u}" for u in urls)
        else:
            lines.append("iPad feed URL: 需要有效端口（当前端口为 0，实际端口将在绑定后输出）")
        lines.extend([
            "安全提示：URL 含访问令牌，请勿分享此 URL；仅限受信任的家庭局域网，切勿暴露到公网；更新包字节不会通过局域网传输。",
            waiting,
        ])
        self._out("\n".join(lines))

    # -- status / feed ------------------------------------------------------

    def status(self) -> dict[str, Any]:
        with self._lock:
            return self._status_locked()

    def _status_locked(self) -> dict[str, Any]:
        return {
            "schema": FEED_SCHEMA,
            "ok": True,
            "feed_id": self.feed_id,
            "session": self.session,
            "phase": self.phase,
            "message": self._message,
            "release": self.release,
            "build_id": self.build_id,
            "target_slot": TARGET_SLOT,
            "bundle_sha256": self.package.bundle_sha256,
            "bundle_bytes": self.package.bundle_bytes,
            "dry_run": self.dry_run,
            "accepted_at": self._accepted_at,
            "started_at": self._started_at,
            "finished_at": self._finished_at,
            "updated_at": self._updated_at,
            "ack": copy.deepcopy(self._ack),
            "progress": dict(self._progress),
            "result": copy.deepcopy(self._result),
            "can_apply": bool(self._can_apply),
            "next_steps": list(self._next_steps),
        }

    def feed_response(self) -> dict[str, Any]:
        return copy.deepcopy(self.wrapper)

    # -- HTTP dispatch ------------------------------------------------------

    def _match_route(self, raw_target: str) -> tuple[str | None, str | None]:
        if not isinstance(raw_target, str) or not raw_target.startswith("/"):
            return None, None
        if "?" in raw_target or "#" in raw_target or "%" in raw_target:
            return None, None
        parts = raw_target.split("/")
        if len(parts) != 4 or parts[0] != "" or parts[1] != "u":
            return None, None
        route = parts[3]
        if route not in ("feed.json", "ack", "status"):
            return None, None
        return parts[2], route

    def _ack_error(self, status: int, message: str, *, extra: Mapping[str, Any] | None = None) -> tuple[int, dict[str, Any]]:
        obj: dict[str, Any] = {
            "ok": False,
            "error": message,
            "reboot": False,
            "dry_run": self.dry_run,
        }
        if extra:
            obj.update(extra)
        return status, obj

    def dispatch(
        self,
        method: str,
        raw_target: str,
        *,
        body: bytes | None = None,
        oversized: bool = False,
        body_error: str | None = None,
    ) -> tuple[int, dict[str, Any]]:
        """Route one request; returns ``(http_status, json_object)``.

        This is the whole HTTP semantics without sockets, so unit tests can
        call it directly while the real server uses the same path.
        """

        token, route = self._match_route(raw_target)
        if route is None or token is None:
            return 404, {"ok": False, "error": "not found"}
        try:
            token_ok = hmac.compare_digest(token.encode("utf-8"), self.token.encode("utf-8"))
        except (UnicodeEncodeError, TypeError):
            token_ok = False
        if not token_ok:
            return 404, {"ok": False, "error": "not found"}
        expected_method = {"feed.json": "GET", "status": "GET", "ack": "POST"}[route]
        if method != expected_method:
            return 405, {"ok": False, "error": "method not allowed"}
        if route == "feed.json":
            return 200, self.feed_response()
        if route == "status":
            return 200, self.status()
        # route == "ack"
        if oversized or (body is not None and len(body) > MAX_BODY_BYTES):
            return self._ack_error(413, "payload too large")
        if body_error:
            return self._ack_error(400, body_error)
        raw_body = body or b""
        if not raw_body:
            return self._ack_error(400, "invalid json")
        try:
            doc = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return self._ack_error(400, "invalid json")
        if not isinstance(doc, dict):
            return self._ack_error(400, "invalid json object")
        return self._handle_ack(doc)

    # -- ack validation / transitions --------------------------------------

    def _safe_ack_field(self, value: Any, maxlen: int) -> str | None:
        if value is None:
            return None
        text = str(value)
        text = re.sub(r"[\x00-\x1f\x7f]+", " ", text)
        text = text.replace("/", " ").replace("\\", " ")
        text = self.redact(text)
        text = re.sub(r"\s+", " ", text).strip()
        return text[:maxlen] if text else None

    def _sanitize_ack(self, app_obj: Mapping[str, Any], device_obj: Mapping[str, Any], received_at: str) -> dict[str, Any]:
        power = device_obj.get("power_available")
        return {
            "app": {
                "bundle_id": APP_BUNDLE_ID,
                "version": self._safe_ack_field(app_obj.get("version"), 40),
                "build": self._safe_ack_field(app_obj.get("build"), 40),
            },
            "device": {
                "os_version": self._safe_ack_field(device_obj.get("os_version"), 40),
                "os_build": self._safe_ack_field(device_obj.get("os_build"), 40),
                "kernel_build_id": self._safe_ack_field(device_obj.get("kernel_build_id"), 80),
                "boot": self._safe_ack_field(device_obj.get("boot"), 40),
                "power_available": power if isinstance(power, bool) else None,
            },
            "received_at": received_at,
        }

    def _ack_response(
        self,
        *,
        duplicate: bool,
        reboot: bool,
        message: str,
        accepted: bool = True,
    ) -> dict[str, Any]:
        return {
            "ok": True,
            "accepted": accepted,
            "duplicate": duplicate,
            "dry_run": self.dry_run,
            "reboot": reboot,
            "feed_id": self.feed_id,
            "apply_id": self._apply_id,
            "ack_timeout_s": json_number(self.ack_timeout),
            "message": message,
            "status": self._status_locked(),
        }

    def _handle_ack(self, doc: Mapping[str, Any]) -> tuple[int, dict[str, Any]]:
        schema = doc.get("schema", FEED_SCHEMA)
        if isinstance(schema, bool) or not isinstance(schema, int) or schema != FEED_SCHEMA:
            return self._ack_error(400, "unsupported schema")
        feed_id = doc.get("feed_id")
        if not isinstance(feed_id, str) or not hmac.compare_digest(
            feed_id.encode("utf-8", "surrogatepass"), self.feed_id.encode("utf-8")
        ):
            return self._ack_error(409, "feed_id 与当前会话不匹配；请重新获取更新清单。")
        bundle = doc.get("bundle_sha256")
        if not isinstance(bundle, str) or not hmac.compare_digest(
            bundle.encode("utf-8", "surrogatepass"), self.package.bundle_sha256.encode("utf-8")
        ):
            return self._ack_error(409, "bundle_sha256 与当前更新包不匹配；请重新获取更新清单。")
        app_obj = doc.get("app")
        if not isinstance(app_obj, dict) or app_obj.get("bundle_id") != APP_BUNDLE_ID:
            return self._ack_error(403, "forbidden app")
        device_obj = doc.get("device")
        if not isinstance(device_obj, dict):
            return self._ack_error(400, "invalid device")

        ts = now_iso()
        sanitized_ack = self._sanitize_ack(app_obj, device_obj, ts)
        start_worker = False
        dry_run_ack = False
        immediately_continue = False
        with self._lock:
            phase = self.phase
            if phase == "ready":
                self._apply_id = secrets.token_hex(8)
                self._ack = sanitized_ack
                self._accepted_at = ts
                self._can_apply = False
                self._next_steps = list(RUNNING_NEXT_STEPS)
                if self.dry_run:
                    self.phase = "dry_run"
                    self._finished_at = ts
                    self._message = DRY_RUN_STATUS_MESSAGE
                    self._next_steps = list(DRY_RUN_NEXT_STEPS)
                    self._set_progress_locked(1, DRY_RUN_LABEL)
                    self._record_phase_locked("dry_run")
                    response = self._ack_response(
                        duplicate=False,
                        reboot=False,
                        message=DRY_RUN_ACK_MESSAGE,
                    )
                    dry_run_ack = True
                else:
                    self.phase = "accepted"
                    self._message = ACCEPTED_MESSAGE
                    self._set_progress_locked(1, ACCEPTED_LABEL)
                    self._record_phase_locked("accepted")
                    response = self._ack_response(
                        duplicate=False,
                        reboot=True,
                        message=ACK_MESSAGE,
                    )
                    start_worker = True
            elif phase in ("accepted", "waiting_device"):
                response = self._ack_response(
                    duplicate=True,
                    reboot=True,
                    message=ACK_MESSAGE,
                )
                immediately_continue = True
            elif phase == "applying":
                response = self._ack_response(
                    duplicate=True,
                    reboot=False,
                    message=APPLYING_ACK_MESSAGE,
                )
                immediately_continue = True
            elif phase == "dry_run":
                response = self._ack_response(
                    duplicate=True,
                    reboot=False,
                    message=DRY_RUN_ACK_MESSAGE,
                )
                immediately_continue = True
            else:
                return self._ack_error(
                    409,
                    PHASE_CONFLICT_MESSAGES.get(phase, "当前会话状态不允许新的确认；请重启 bridge 开始新会话。"),
                    extra={"phase": phase},
                )
        # Outside the lock: start one worker or emit a terminal progress line.
        if dry_run_ack:
            self.say("[演练] 已收到 iPad 确认：演练模式，不写盘、不重启。")
        elif start_worker:
            try:
                self._start_worker()
            except Exception:
                with self._lock:
                    self._finish_failed_locked(
                        "无法启动后台更新线程；请重启 bridge 并检查 Mac 终端。",
                        step=1,
                        label="更新失败",
                    )
                return self._ack_error(500, "无法启动后台更新线程；请检查 Mac 终端。")
            self.say("[确认] 已收到 iPad 确认；等待平板重启到 ColorOS（请保持 USB-C 连接与供电）…")
        elif immediately_continue:
            self.say(f"[确认] 重复确认（当前阶段 {self.phase}）；不会重复写入。")
        return 200, response

    # -- shutdown / worker lifecycle ---------------------------------------

    def _start_worker(self) -> None:
        thread = threading.Thread(target=self._run_worker, name="opd-bridge-apply", daemon=True)
        self._worker_thread = thread
        thread.start()

    def initiate_shutdown(self) -> str:
        """Handle Ctrl-C: return ``"exit"`` or ``"wait"`` (never kills a write)."""

        self.shutdown_requested = True
        if not self.worker_active:
            return "exit"
        with self._lock:
            phase = self.phase
        if phase == "applying":
            self.say("[提示] 正在写入 NEXT：不会中断写盘，等待安装完成后自动退出（请勿断电）…")
            return "wait"
        if phase in ("accepted", "waiting_device"):
            self._cancel_event.set()
            self.say("[提示] 尚未开始写盘：已取消等待，等待后台探测退出…")
            return "wait"
        return "wait"

    def finish_shutdown(self) -> None:
        self.shutdown_requested = True
        if self.worker_active:
            with self._lock:
                phase = self.phase
            if phase in ("accepted", "waiting_device"):
                self._cancel_event.set()
            self.join_worker(timeout=self.apply_timeout + 30)
        self.say("已退出桥接服务。")

    # -- failure/timeout/success transitions (lock managed) -----------------

    def _finish_failed_locked(self, message: str, *, step: int, label: str, phase: str = "failed") -> None:
        """Set a terminal failed/timeout state; caller must hold ``self._lock``."""

        clean = self._sanitize_status_message(message)
        ts = now_iso()
        self.phase = phase
        self._finished_at = ts
        self._updated_at = ts
        self._can_apply = False
        self._message = clean
        self._result = None
        self._set_progress_locked(step, label)
        self._next_steps = list(TIMEOUT_NEXT_STEPS if phase == "timeout" else FAILED_NEXT_STEPS)
        self._record_phase_locked(phase)

    def _finish_failed(self, message: str, *, step: int, label: str, phase: str = "failed", tag: str = "失败") -> None:
        with self._lock:
            self._finish_failed_locked(message, step=step, label=label, phase=phase)
            clean = self._message
        self.say(f"[{tag}] {clean}")

    def _finish_timeout(self, message: str) -> None:
        self._finish_failed(message, step=1, label="等待超时", phase="timeout", tag="超时")

    def _finish_applied(self, result: dict[str, Any]) -> None:
        ts = now_iso()
        with self._lock:
            self.phase = "applied"
            self._finished_at = ts
            self._updated_at = ts
            self._can_apply = False
            self._result = result
            self._message = APPLIED_MESSAGE
            self._next_steps = list(APPLIED_NEXT_STEPS)
            self._set_progress_locked(3, APPLIED_LABEL)
            self._record_phase_locked("applied")
            p17 = result.get("p17_after_full_sha256") or "n/a"
            backup = result.get("backup_sha256") or "n/a"
            cold = result.get("cold_verified_files")
        cold_txt = f"{cold}/6 冷读" if isinstance(cold, int) else "回读校验"
        self.say(
            f"[完成] NEXT 已写入并回读校验（{cold_txt}）：p17_after_full_sha256={p17}，backup_sha256={backup}。"
            "请在 iPad 上按提示手动重启回 iPadOS NEXT。"
        )

    # -- ADB readiness gates (section 6 step 2) -----------------------------

    def _resolve_adb(self) -> str | None:
        if self.config.adb_bin:
            p = Path(self.config.adb_bin)
            if p.is_file() and os.access(p, os.X_OK):
                return str(p)
            return None
        return shutil.which("adb")

    def _adb_run(self, adb: str, args: Sequence[str], timeout: float = 15.0) -> subprocess.CompletedProcess[str]:
        try:
            return subprocess.run(
                [adb, *args],
                capture_output=True,
                text=True,
                timeout=timeout,
                encoding="utf-8",
                errors="replace",
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise DeviceProbeError(type(exc).__name__) from exc

    def _list_adb_devices(self, adb: str) -> list[tuple[str, str]]:
        proc = self._adb_run(adb, ["devices"], timeout=10)
        if proc.returncode != 0:
            return []
        entries: list[tuple[str, str]] = []
        for line in (proc.stdout or "").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("List of devices") or stripped.startswith("*"):
                continue
            parts = stripped.split()
            if len(parts) >= 2:
                entries.append((parts[0], parts[1]))
        return entries

    def _getprop(self, adb: str, serial: str, name: str) -> str:
        proc = self._adb_run(adb, ["-s", serial, "shell", "getprop", name], timeout=10)
        if proc.returncode != 0:
            return ""
        return (proc.stdout or "").strip()

    def _su_shell(self, adb: str, serial: str, script: str, timeout: float = 15.0) -> subprocess.CompletedProcess[str]:
        return self._adb_run(adb, ["-s", serial, "shell", f"su -c {shlex.quote(script)}"], timeout=timeout)

    def _probe_device_once(self, adb: str, explicit_serial: str | None) -> DeviceResult:
        serial = explicit_serial
        if not serial:
            try:
                entries = self._list_adb_devices(adb)
            except DeviceProbeError:
                return DeviceResult("wait")
            if not entries:
                return DeviceResult("wait")
            if len(entries) > 1:
                return DeviceResult(
                    "failed",
                    "检测到多台 ADB 设备；请断开多余设备，或重启 bridge 并用 --serial 指定目标平板后再试。",
                )
            serial, state = entries[0]
            if state != "device":
                return DeviceResult("wait")
        else:
            try:
                proc = self._adb_run(adb, ["-s", serial, "get-state"], timeout=10)
            except DeviceProbeError:
                return DeviceResult("wait")
            if proc.returncode != 0 or (proc.stdout or "").strip() != "device":
                return DeviceResult("wait")

        try:
            model = self._getprop(adb, serial, "ro.product.model")
            device = self._getprop(adb, serial, "ro.product.device")
        except DeviceProbeError:
            return DeviceResult("wait")
        if (model and model != EXPECTED_DEVICE_MODEL) or (device and device != EXPECTED_DEVICE_DEVICE):
            safe_model = re.sub(r"[^A-Za-z0-9._-]", "", model)[:40] or "?"
            safe_device = re.sub(r"[^A-Za-z0-9._-]", "", device)[:40] or "?"
            return DeviceResult(
                "failed",
                f"已连接的 ADB 设备不是 OPD2515/OP6548L1（model={safe_model}，device={safe_device}）；"
                "拒绝写入，请断开错误设备后重启 bridge。",
            )
        if not model or not device:
            return DeviceResult("wait")
        try:
            boot = self._getprop(adb, serial, "sys.boot_completed")
        except DeviceProbeError:
            return DeviceResult("wait")
        if boot != "1":
            return DeviceResult("wait")
        try:
            id_proc = self._su_shell(adb, serial, "id")
        except DeviceProbeError:
            return DeviceResult("wait")
        if id_proc.returncode != 0 or "uid=0" not in (id_proc.stdout or ""):
            return DeviceResult("wait")
        try:
            bat_proc = self._su_shell(adb, serial, "dumpsys battery 2>/dev/null | grep -m1 'level:'")
        except DeviceProbeError:
            return DeviceResult("wait")
        m = re.search(r"level:\s*(\d+)", bat_proc.stdout or "")
        if not m:
            return DeviceResult(
                "failed",
                "设备已连接并已 root，但无法读取电量（dumpsys battery）；为安全起见拒绝写入，"
                "请检查 ColorOS Root ADB 后重启 bridge。",
            )
        level = int(m.group(1))
        if level < self.min_battery:
            return DeviceResult(
                "failed",
                f"电量 {level}% 低于最低要求 {self.min_battery}%；请充电后重启 bridge 再试。",
            )
        return DeviceResult(
            "ready",
            serial=serial,
            battery=level,
            model=model,
            device=device,
        )

    def _timeout_message(self) -> str:
        return (
            f"等待 ColorOS ADB 就绪超时（{fmt_number(self.ack_timeout)} 秒）；"
            "请确认平板已重启到 ColorOS、已开启 USB 调试并授权本机、USB-C 连接正常，然后重启 bridge 重试。"
        )

    def _wait_for_device(self) -> DeviceResult:
        adb = self._resolve_adb()
        if not adb:
            return DeviceResult(
                "failed",
                "未找到 adb；请安装 Android Platform-Tools（macOS: brew install android-platform-tools）后重启 bridge。",
            )
        deadline = time.monotonic() + self.ack_timeout
        while True:
            if self._cancel_event.is_set():
                return DeviceResult("cancelled", "已取消：尚未开始写入设备。")
            try:
                result = self._probe_device_once(adb, self._explicit_serial)
            except Exception:
                result = DeviceResult("wait")
            if result.kind in ("ready", "failed"):
                return result
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return DeviceResult("timeout", self._timeout_message())
            wait_for = min(self.poll, remaining)
            if self._cancel_event.wait(wait_for):
                return DeviceResult("cancelled", "已取消：尚未开始写入设备。")

    # -- apply lock ---------------------------------------------------------

    def _acquire_apply_lock(self) -> int:
        path = self.bridge_dir / "apply.lock"
        try:
            fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
        except OSError as exc:
            raise RefusedError(f"无法打开写盘锁（{exc.strerror or 'OSError'}）；拒绝写入。") from exc
        try:
            os.chmod(path, 0o600)
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            os.close(fd)
            raise RefusedError(
                "另一个更新进程正在写入（apply.lock 被占用）；请关闭其他 bridge / 安装进程后重启 bridge。"
            ) from exc
        except OSError as exc:
            os.close(fd)
            raise RefusedError(f"无法获取写盘锁（{exc.strerror or 'OSError'}）；拒绝写入。") from exc
        try:
            os.ftruncate(fd, 0)
            os.write(fd, f"{os.getpid()} {self._apply_id or '-'} {now_iso()}\n".encode("utf-8"))
        except OSError:
            pass
        return fd

    def _release_apply_lock(self, fd: int) -> None:
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        except OSError:
            pass
        try:
            os.close(fd)
        except OSError:
            pass

    # -- install command execution -----------------------------------------

    def _run_install_command(self, cmd: Sequence[str]) -> CommandResult:
        log_path = self.bridge_dir / f"apply-{self.session}.log"
        try:
            fd = os.open(log_path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            os.chmod(log_path, 0o600)
            log_fh = os.fdopen(fd, "a", encoding="utf-8", errors="replace", buffering=1)
        except OSError as exc:
            raise RefusedError(f"无法打开 apply 日志文件（{exc.strerror or 'OSError'}）；拒绝写入。") from exc
        tail: deque[str] = deque(maxlen=400)
        env = dict(os.environ)
        env["PYTHONUNBUFFERED"] = "1"
        # Engine/child output is Chinese; keep it UTF-8 even under a C locale.
        env.setdefault("PYTHONUTF8", "1")
        env["PYTHONIOENCODING"] = "utf-8"
        env.setdefault("PYTHONDONTWRITEBYTECODE", "1")
        adb = self._resolve_adb()
        if adb:
            adb_dir = str(Path(adb).resolve().parent)
            env["PATH"] = adb_dir + os.pathsep + env.get("PATH", "")
        proc: subprocess.Popen[str] | None = None
        reader: threading.Thread | None = None
        timed_out = False
        rc = -1
        try:
            try:
                log_fh.write(
                    f"# {now_iso()} apply_id={self._apply_id or '-'} session={self.session}\n"
                    f"# cmd: {' '.join(shlex.quote(str(c)) for c in cmd)}\n"
                )
                log_fh.flush()
            except OSError:
                pass
            self.say("[写入] 开始执行一键安装引擎：install --mode next --confirm-write --force-install")
            try:
                proc = subprocess.Popen(
                    [str(c) for c in cmd],
                    cwd=str(self.state_dir),
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    bufsize=1,
                    start_new_session=True,
                )
            except OSError as exc:
                self.say(f"[失败] 无法启动安装命令（{type(exc).__name__}）。")
                raise RefusedError("无法启动一键安装命令；请检查 Python 解释器与 skill 脚本是否存在。") from exc

            def pump() -> None:
                assert proc is not None and proc.stdout is not None
                try:
                    for raw_line in proc.stdout:
                        line = raw_line.rstrip("\r\n")
                        try:
                            log_fh.write(line + "\n")
                            log_fh.flush()
                        except OSError:
                            pass
                        tail.append(line)
                        if self.config.echo:
                            self._raw_out(line + "\n")
                        label = label_for_output_line(line)
                        if label:
                            self._update_applying_label(label)
                except Exception:
                    pass
                finally:
                    try:
                        proc.stdout.close()
                    except Exception:
                        pass

            reader = threading.Thread(target=pump, name="opd-bridge-apply-log", daemon=True)
            reader.start()
            deadline = time.monotonic() + self.apply_timeout
            while True:
                rc_poll = proc.poll()
                if rc_poll is not None:
                    rc = rc_poll
                    break
                if time.monotonic() > deadline:
                    timed_out = True
                    try:
                        log_fh.write(f"# bridge: 安装超时（--apply-timeout {fmt_number(self.apply_timeout)} 秒），终止进程组\n")
                        log_fh.flush()
                    except OSError:
                        pass
                    self._kill_process_tree(proc)
                    try:
                        rc = proc.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        try:
                            proc.kill()
                        except OSError:
                            pass
                        rc = -9
                    break
                time.sleep(0.05)
            if reader is not None:
                reader.join(timeout=15)
        finally:
            try:
                log_fh.close()
            except Exception:
                pass
        return CommandResult(returncode=rc, timed_out=timed_out, tail=list(tail))

    @staticmethod
    def _kill_process_tree(proc: subprocess.Popen[str]) -> None:
        if hasattr(os, "killpg"):
            try:
                os.killpg(proc.pid, signal.SIGKILL)
                return
            except (ProcessLookupError, PermissionError, OSError):
                pass
        try:
            proc.kill()
        except OSError:
            pass

    # -- worker -------------------------------------------------------------

    def _run_worker(self) -> None:
        try:
            self._run_worker_inner()
        except Exception as exc:  # noqa: BLE001 - worker must never die silently
            try:
                self._finish_failed(
                    f"后台更新任务内部错误（{type(exc).__name__}）；请检查 Mac 终端并重启 bridge。",
                    step=1,
                    label="更新失败",
                )
            except Exception:
                pass

    def _run_worker_inner(self) -> None:
        # 1. accepted -> waiting_device
        with self._lock:
            if self.phase != "accepted":
                return
            self.phase = "waiting_device"
            self._message = WAITING_MESSAGE
            self._next_steps = list(RUNNING_NEXT_STEPS)
            self._set_progress_locked(1, WAITING_LABEL)
            self._record_phase_locked("waiting_device")
        self.say(f"[等待] 正在等待 ColorOS ADB 上线（超时 {fmt_number(self.ack_timeout)} 秒；每 {fmt_number(self.poll)} 秒检测）…")

        # 2. ADB readiness gates
        ready = self._wait_for_device()
        if ready.kind == "cancelled":
            self._finish_failed("已取消：尚未开始写入设备。", step=1, label="已取消", tag="取消")
            return
        if ready.kind == "timeout":
            self._finish_timeout(ready.message or self._timeout_message())
            return
        if ready.kind != "ready":
            self._finish_failed(ready.message or "设备未就绪，拒绝写入。", step=1, label="更新失败")
            return
        serial = ready.serial
        self.say(
            f"[设备] ColorOS ADB 已就绪（OPD2515/OP6548L1，电量 {ready.battery}%）；开始写入 NEXT 阶段。"
        )

        # 3. applying: atomically transition unless a pre-write cancel arrived.
        with self._lock:
            if self._cancel_event.is_set():
                cancelled = True
            else:
                cancelled = False
                self.phase = "applying"
                self._started_at = now_iso()
                self._message = APPLYING_MESSAGE
                self._next_steps = list(RUNNING_NEXT_STEPS)
                self._set_progress_locked(2, APPLYING_LABEL)
                self._record_phase_locked("applying")
        if cancelled:
            self._finish_failed("已取消：尚未开始写入设备。", step=1, label="已取消", tag="取消")
            return

        # 3a. Re-validate package/state/environment before touching anything.
        try:
            state_now = read_state(self.state_dir)
            release_now = normalize_release(state_now, self.config.release)
            build_now = normalize_build_id(state_now)
            try:
                pkg_now = validate_package(self.state_dir, state_now, release=release_now, build_id=build_now)
            except RefusedError as exc:
                raise RefusedError(
                    "更新包在会话期间发生变化或已损坏（拒绝写入，请重启 bridge 重新校验）：" + str(exc)
                ) from exc
            if pkg_now.bundle_sha256 != self.package.bundle_sha256:
                raise RefusedError(
                    "更新包在会话期间发生变化（bundle SHA-256 已改变）；拒绝写入，请重启 bridge 重新校验。"
                )
            check_flow_eligibility(state_now)
            applied_now = detect_applied(state_now, pkg_now)
            if applied_now.applied and not self.config.allow_reapply:
                raise RefusedError(
                    "当前更新包在会话期间已被应用；如确需再次写入 NEXT，请重启 bridge 并加 --allow-reapply。"
                )
            if not self.config.no_apply:
                validate_runtime_env(
                    self.state_dir,
                    state_now,
                    expected_flasher_sha256=self.config.expected_flasher_sha256,
                    work_dir=self.work_dir,
                )
            stages_now = state_now.get("stages") if isinstance(state_now.get("stages"), dict) else {}
            install_before = stages_now.get("install") if isinstance(stages_now.get("install"), dict) else {}
            before_at = install_before.get("completed_at")
            before_hash = install_before.get("p17_after_full_sha256")
        except BridgeError as exc:
            self._finish_failed(str(exc), step=2, label="更新失败")
            return

        # 4. Exclusive lock + install command.
        try:
            lock_fd = self._acquire_apply_lock()
        except BridgeError as exc:
            self._finish_failed(str(exc), step=2, label="更新失败")
            return
        try:
            try:
                if self.config.worker_command is not None:
                    cmd = list(self.config.worker_command)
                else:
                    if self.work_dir is None:
                        raise RefusedError("state 缺少 work 路径，无法调用一键安装引擎。")
                    cmd = default_install_command(self.state_dir, self.work_dir, serial)
                cmd_result = self._run_install_command(cmd)
            except BridgeError as exc:
                self._finish_failed(str(exc), step=2, label="更新失败")
                return
        finally:
            self._release_apply_lock(lock_fd)

        # 5. Evaluate command + state.
        if cmd_result.timed_out:
            self._finish_failed(
                f"安装超时（--apply-timeout {fmt_number(self.apply_timeout)} 秒），已终止安装进程；"
                "请检查 Mac 终端/日志与设备状态后重启 bridge。",
                step=2,
                label="更新失败",
            )
            return
        if cmd_result.returncode != 0:
            detail = self._extract_error_line(cmd_result.tail)
            if detail:
                msg = f"安装失败（退出码 {cmd_result.returncode}）：{detail}"
            else:
                msg = f"安装失败（退出码 {cmd_result.returncode}）；详见 Mac 终端或日志。"
            self._finish_failed(msg, step=2, label="更新失败")
            return
        try:
            state_after = read_state(self.state_dir)
        except BridgeError:
            self._finish_failed(
                "安装命令结束后无法读取 state.json；请检查 Mac 终端与状态文件。",
                step=2,
                label="更新失败",
            )
            return
        stages_after = state_after.get("stages") if isinstance(state_after.get("stages"), dict) else {}
        install_after = stages_after.get("install") if isinstance(stages_after.get("install"), dict) else {}
        after_at = install_after.get("completed_at")
        after_hash = install_after.get("p17_after_full_sha256")
        if install_after.get("status") != "done":
            self._finish_failed(
                f"安装命令返回成功，但 install 阶段状态为 {install_after.get('status')!r}（非 done）；"
                "请检查 Mac 终端/日志。",
                step=2,
                label="更新失败",
            )
            return
        advanced = (after_at != before_at) or (after_hash != before_hash)
        if not advanced:
            self._finish_failed(
                "安装命令返回成功，但 install 阶段未推进（completed_at 与 p17 哈希均未变化）；"
                "请检查 Mac 终端/日志。",
                step=2,
                label="更新失败",
            )
            return
        result = build_result(state_after, self.package)
        self._finish_applied(result)


# ---------------------------------------------------------------------------
# HTTP server
# ---------------------------------------------------------------------------


class BridgeRequestHandler(BaseHTTPRequestHandler):
    """Strict JSON-only handler for the three token-scoped routes."""

    server_version = f"OPDBridge/{BRIDGE_VERSION}"
    sys_version = ""
    protocol_version = "HTTP/1.1"
    timeout = 15  # seconds, closes stalled LAN clients

    # Never write request lines (they contain the URL token) anywhere.
    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    def version_string(self) -> str:
        return self.server_version

    def do_GET(self) -> None:  # noqa: N802
        self._serve("GET")

    def do_POST(self) -> None:  # noqa: N802
        self._serve("POST")

    def do_HEAD(self) -> None:  # noqa: N802
        self._serve("HEAD")

    def do_PUT(self) -> None:  # noqa: N802
        self._serve("PUT")

    def do_DELETE(self) -> None:  # noqa: N802
        self._serve("DELETE")

    def do_PATCH(self) -> None:  # noqa: N802
        self._serve("PATCH")

    def do_OPTIONS(self) -> None:  # noqa: N802
        self._serve("OPTIONS")

    def do_TRACE(self) -> None:  # noqa: N802
        self._serve("TRACE")

    def _serve(self, method: str) -> None:
        app: BridgeApp = self.server.app  # type: ignore[attr-defined]
        body = b""
        oversized = False
        body_error: str | None = None
        if method == "POST":
            raw_length = self.headers.get("Content-Length")
            if raw_length is None:
                body_error = "missing content-length"
            else:
                try:
                    length = int(str(raw_length).strip())
                except (TypeError, ValueError):
                    length = -1
                if length < 0:
                    body_error = "invalid content-length"
                elif length > MAX_BODY_BYTES:
                    oversized = True
                else:
                    chunks: list[bytes] = []
                    remaining = length
                    try:
                        while remaining > 0:
                            chunk = self.rfile.read(remaining)
                            if not chunk:
                                break
                            chunks.append(chunk)
                            remaining -= len(chunk)
                        body = b"".join(chunks)
                        if len(body) != length:
                            body_error = "incomplete body"
                    except OSError:
                        body_error = "incomplete body"
        try:
            status, obj = app.dispatch(
                method,
                self.path,
                body=body,
                oversized=oversized,
                body_error=body_error,
            )
        except Exception:
            status, obj = 500, {"ok": False, "error": "internal error"}
        self._send_json(status, obj, head=(method == "HEAD"))

    def _send_json(self, status: int, obj: Mapping[str, Any], *, head: bool = False) -> None:
        try:
            data = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        except (TypeError, ValueError):
            status = 500
            data = b'{"ok":false,"error":"internal error"}'
        try:
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Connection", "close")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            if not head:
                self.wfile.write(data)
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        self.close_connection = True

    def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
        # Malformed HTTP / unsupported methods still get strict JSON headers.
        err = "bad request" if 400 <= code < 500 else "http error"
        self._send_json(code, {"ok": False, "error": err})


class BridgeHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, server_address: tuple[str, int], app: BridgeApp):
        self.app = app
        super().__init__(server_address, BridgeRequestHandler)


def make_http_server(app: BridgeApp, host: str, port: int) -> BridgeHTTPServer:
    try:
        return BridgeHTTPServer((str(host), int(port)), app)
    except OSError as exc:
        raise BindError(
            f"无法监听 {host}:{port}（{exc.strerror or type(exc).__name__}）；请检查端口是否被占用或 --host 是否本机地址。"
        ) from exc
    except (OverflowError, ValueError) as exc:
        raise UsageError(f"--port/--host 不合法：{host}:{port}") from exc


def serve_bridge(app: BridgeApp, server: BridgeHTTPServer) -> int:
    """Serve until Ctrl-C; never interrupt an in-flight p17 write."""

    actual_port = int(server.server_address[1])
    app.print_startup(port=actual_port)
    http_thread = threading.Thread(
        target=server.serve_forever,
        kwargs={"poll_interval": 0.1},
        name="opd-bridge-http",
        daemon=True,
    )
    http_thread.start()
    interrupted = False
    try:
        while True:
            if interrupted and not app.worker_active:
                break
            try:
                time.sleep(0.2)
            except KeyboardInterrupt:
                interrupted = True
                action = app.initiate_shutdown()
                if action == "exit":
                    break
    finally:
        try:
            app.finish_shutdown()
        except Exception:
            pass
        try:
            server.shutdown()
        except Exception:
            pass
        try:
            server.server_close()
        except Exception:
            pass
        http_thread.join(timeout=5)
    return EXIT_OK


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="opd_bridge.py",
        description="OPD2515 OPD 更新 Mac 端安全桥接服务（v0.1.6 / 协议 schema 1）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例：\n"
            "  opd_bridge.py --state-dir ~/opd2515-oneclick --check\n"
            "  opd_bridge.py --state-dir ~/opd2515-oneclick --no-apply --host 127.0.0.1\n"
            "  opd_bridge.py --state-dir ~/opd2515-oneclick --allow-reapply\n"
        ),
    )
    ap.add_argument("--state-dir", default=str(Path.home() / "opd2515-oneclick"),
                    help="one-click skill state dir (contains state.json); default ~/opd2515-oneclick")
    ap.add_argument("--work", default=None,
                    help="optional workspace override; must match state.work if given")
    ap.add_argument("--host", default=DEFAULT_HOST, help="bind address (default 0.0.0.0; loopback: 127.0.0.1)")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT, help="TCP port (default 8787)")
    ap.add_argument("--advertise-host", default=None,
                    help="hostname/IP to print in feed URLs instead of detected LAN IPv4")
    ap.add_argument("--no-apply", action="store_true",
                    help="dry-run mode: record ack only; no ADB, no installer, no write, no reboot")
    ap.add_argument("--allow-reapply", action="store_true",
                    help="start ready even if this package is already applied (replay Next)")
    ap.add_argument("--reset-token", action="store_true", help="rotate the URL token (old URLs stop working)")
    ap.add_argument("--serial", default=None, help="ADB serial (-s); default from state adb_serial or auto")
    ap.add_argument("--min-battery", type=int, default=DEFAULT_MIN_BATTERY,
                    help="minimum ColorOS battery level for apply (default 30)")
    ap.add_argument("--ack-timeout", type=float, default=DEFAULT_ACK_TIMEOUT_S,
                    help="seconds to wait for ColorOS ADB readiness (default 900)")
    ap.add_argument("--apply-timeout", type=float, default=DEFAULT_APPLY_TIMEOUT_S,
                    help="watchdog seconds for the install command (default 1800)")
    ap.add_argument("--poll", type=float, default=DEFAULT_POLL_S,
                    help="ADB polling interval in seconds (default 2.0)")
    ap.add_argument("--notes-file", default=None,
                    help="Markdown/text file with up to 8 short notes for the feed")
    ap.add_argument("--release", default=None, help="override release label for demos/tests (e.g. v0.1.6)")
    ap.add_argument("--check", action="store_true",
                    help="validate state/package/key, print resolved summary and exit (no server)")
    ap.add_argument("--json", action="store_true", help="with --check: print machine-readable JSON summary")
    return ap


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            reconfigure = getattr(stream, "reconfigure", None)
            if callable(reconfigure):
                reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        config = config_from_args(args)
        app = BridgeApp(config)
    except BridgeError as exc:
        print(f"错误：{exc}", file=sys.stderr, flush=True)
        return exc.exit_code
    except OSError as exc:
        print(
            f"错误：启动失败（{exc.strerror or type(exc).__name__}）；请检查 state/bridge 目录权限与磁盘空间。",
            file=sys.stderr,
            flush=True,
        )
        return EXIT_REFUSED
    except Exception as exc:  # noqa: BLE001 - keep startup failures inside documented exit codes
        print(f"错误：启动失败（{type(exc).__name__}）；请检查 state/更新包后重试。", file=sys.stderr, flush=True)
        return EXIT_REFUSED
    if args.check:
        if args.json:
            print(json.dumps(app.summary(), ensure_ascii=False, indent=2))
        else:
            app.print_check()
        return EXIT_OK
    try:
        server = make_http_server(app, config.host, config.port)
    except BridgeError as exc:
        print(f"错误：{exc}", file=sys.stderr, flush=True)
        return exc.exit_code
    try:
        return serve_bridge(app, server)
    except BridgeError as exc:
        print(f"错误：{exc}", file=sys.stderr, flush=True)
        return exc.exit_code
    except OSError as exc:
        print(f"错误：桥接服务运行异常（{exc.strerror or type(exc).__name__}）。", file=sys.stderr, flush=True)
        return EXIT_HTTP
    except Exception as exc:  # noqa: BLE001 - keep the bridge failure concise
        print(f"错误：桥接服务内部错误（{type(exc).__name__}）；请检查终端输出后重试。", file=sys.stderr, flush=True)
        return EXIT_INTERNAL


if __name__ == "__main__":
    raise SystemExit(main())
