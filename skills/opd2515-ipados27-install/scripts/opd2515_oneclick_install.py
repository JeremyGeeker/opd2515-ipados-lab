#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""OPD2515 iPadOS 27 one-click agent installer (0 -> 1, after BL unlock + p16).

This script is the deterministic engine behind the `opd2515-ipados27-install`
skill.  It is intentionally stdlib-only for its own logic (Python 3.11+) and
delegates device writes to the pinned upstream flasher scripts (MITNC-1.0)
and the public release tools.

Safety posture
--------------
* Host-only stages never touch the device.
* Device writes require ``--confirm-write``; p16 SHNGROOT writes additionally
  require ``--allow-p16-write``.
* Existing p17 Next upgrades always back up p17 first and use the upstream
  atomic write + cold-read verifier.  Stable is never written.
* WeChat 8.0.81 text fixups are applied by default and the built ADT is
  inspected for both rules; a build missing them fails hard.
"""
from __future__ import annotations

import argparse
import datetime as dt
import contextlib
import hashlib
import json
import os
import platform
import re
import secrets
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any, Iterable

# Support direct CLI invocation and host tools loading this entrypoint by path.
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import aweme_runtime
import motion_adt
import p17_menu as menu

SKILL_NAME = "opd2515-ipados27-install"
INSTALLER_REVISION = "r3"
PROJECT_LICENSE = "LicenseRef-OPD2515-NC-1.0"
SKILL_VERSION = "0.1.6.3"
RELEASE_TAG = "v0.1.6.3"

FLASHER_REPO = "https://github.com/aigogogo123/opd2515-ipados27-flasher.git"
FLASHER_COMMIT = "f87ae55a6fc3d476d13d2828f30e204149156407"
FLASHER_MANIFEST_SHA256 = "5222859446fbb0f8e2ca1dbbbe0be1e6a7009f85911e1d9791433304f38a5b0c"
FLASHER_APPLY_SHA256 = "736cb0fe14ff8290425a557e5c461a2c799426363ee510035064f5ccb6f63904"
FLASHER_SCRIPT_DIR = "skills/opd2515-ipados27-flasher/scripts"

WECHAT_RULES = [
    "WeChat,16484000,cc2300d18c1140d1fe030daa8d0140f9,cc2300d18c0540d1fe030daa8d0140f9",
    "WeChat,16484010,ebff9f926b3140918c010b8a,8c7fff101f2003d51f2003d5",
]
WECHAT_RULE_PREFIXES = ("WeChat,16484000,", "WeChat,16484010,")

FULLSCREEN_RULES = [
    "dyld_shared_cache_arm64e.36,456bcc8,f62100374100e094f40300aa20030034,96000036605640f9a02dffb50c010014",
    "dyld_shared_cache_arm64e.36,456bcd8,3a00e094401ca24e611ca34e,140300343900e0941c000014",
]
DEFAULT_BUILD_ID = "a37fbc5a-ag01"
REFERENCE_MENU_SHA256 = "47478ce34a2f5d86c2fc378efc2f6087c3650dff9ac1a81a0ba3ab19df3bef01"

REQUIRED_KERNEL_MARKERS = [
    "_csops_extract_teamid_from_blob",
    "_csops_extract_xml_entitlement_string",
    "_native_jetpack_cache_vnode_allowed",
    "___mac_syscall.ios_auth_amfi",
    "_exec_extract_strings.ios_auth_enabled",
    "[apple-auth-store] lib mount",
    "DYLD_INSERT_LIBRARIES=",
    "ios-auth-compat=1",
    "ios-store-compat=1",
    "unixnu-fp-pager=1",
    "[opd-index] scanned=",
    ".opd-ls02-",
    "[opd-files] present=",
    "[opd-apps] union_stage=",
    "[dpu] wake bl fallback",
    "[rproc] audLink ",
    "[ddr] panel_audio ",
    "[audio] micFlags: postNZ=",
    "IOGLESBundleName",
    "IOGLESMetalBundleName",
    "IOGLESDefaultUseMetal",
    "AppleMetalGLRenderer",
]
SERIAL_WECHAT_APPLIED = [
    "text-fixup: WeChat+0x16484000 (16 bytes) applied",
    "text-fixup: WeChat+0x16484010 (12 bytes) applied",
]

SECTOR = 4096
GIB = 1 << 30
MIB = 1 << 20
P17_BYTES = 512 * MIB
UNIXNU_MAX_P16 = 0

EXIT_OK = 0
EXIT_FAILURE = 1
EXIT_USAGE = 2
EXIT_BLOCKED = 3
EXIT_USER_ACTION = 10

STAGE_ORDER = [
    "bootstrap",
    "prepare",
    "runtime",
    "baseline",
    "patches",
    "build",
    "auth",
    "package",
    "install",
    "verify",
]


# ---------------------------------------------------------------------------
# Small utilities
# ---------------------------------------------------------------------------


def now() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(8 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: Any, mode: int = 0o600) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".tmp-{os.getpid()}")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.chmod(tmp, mode)
    os.replace(tmp, path)


def looks_like_hex(value: str, length: int) -> bool:
    return bool(re.fullmatch(rf"[0-9a-fA-F]{{{length}}}", value or ""))


def parse_json_output(text: str) -> Any:
    """Extract the first JSON object/array from mixed tool output."""
    dec = json.JSONDecoder()
    for idx, ch in enumerate(text):
        if ch not in "{[":
            continue
        try:
            obj, _ = dec.raw_decode(text[idx:])
            return obj
        except json.JSONDecodeError:
            continue
    raise ValueError("no JSON payload found in command output")


def min_unixnu_bytes(data_gib: int) -> int:
    pages = (data_gib * GIB) // SECTOR
    bitmap_blocks = (pages + 32767) // 32768
    return 20 * GIB + (1 + bitmap_blocks + pages) * SECTOR + 1 * GIB


def detect_storage_sku(lun0_bytes: int) -> dict[str, Any]:
    gib = lun0_bytes / GIB
    if lun0_bytes >= 400 * GIB:
        return {"sku": "512GB", "lun0_bytes": lun0_bytes, "lun0_gib": round(gib, 2),
                "default_data_gib": 306, "recommended_p16_gib": [328]}
    if 200 * GIB <= lun0_bytes < 400 * GIB:
        return {"sku": "256GB", "lun0_bytes": lun0_bytes, "lun0_gib": round(gib, 2),
                "default_data_gib": 128, "recommended_p16_gib": [150, 118, 86]}
    return {"sku": "unknown", "lun0_bytes": lun0_bytes, "lun0_gib": round(gib, 2),
            "default_data_gib": 128, "recommended_p16_gib": []}


def pick_data_gib(sku: str, p16_bytes: int | None, p17_present: bool,
                  explicit: int | None = None) -> int:
    if explicit is not None:
        return explicit
    if sku == "512GB":
        return 306
    if sku == "256GB":
        if p16_bytes:
            reserve = 0 if p17_present else P17_BYTES
            for candidate in (128, 96, 64):
                if p16_bytes - reserve >= min_unixnu_bytes(candidate):
                    return candidate
        return 128
    return 128


def validate_data_gib(data_gib: int, sku: str, p16_bytes: int | None,
                      p17_present: bool) -> None:
    if not (3 <= data_gib <= 1024):
        raise UsageError(f"--data-gib must be in 3..1024 (got {data_gib})")
    if sku == "512GB" and data_gib != 306:
        raise SafetyError("512 GB 设备应使用 --data-gib 306（与 328 GiB p16 配套）")
    if sku == "256GB" and data_gib not in (128, 96, 64):
        raise SafetyError("256 GB 设备建议 --data-gib 128/96/64（与 150/118/86 GiB p16 配套）")
    if p16_bytes:
        reserve = 0 if p17_present else P17_BYTES
        available = p16_bytes - reserve
        need = min_unixnu_bytes(data_gib)
        if available < need:
            raise SafetyError(
                f"p16 空间不足：可用 {available / GIB:.3f} GiB < {data_gib} GiB Data 种子严格下限 "
                f"{need / GIB:.3f} GiB（p16={p16_bytes / GIB:.3f} GiB，p17 reserve={reserve / MIB:.0f} MiB）"
            )


class OpdError(Exception):
    exit_code = EXIT_FAILURE


class UsageError(OpdError):
    exit_code = EXIT_USAGE


class SafetyError(OpdError):
    exit_code = EXIT_BLOCKED


class BlockedError(OpdError):
    exit_code = EXIT_BLOCKED


# ---------------------------------------------------------------------------
# board.toml / unixnu.toml pure helpers (unit-tested)
# ---------------------------------------------------------------------------


def _section_bounds(lines: list[str], header: str) -> tuple[int, int] | None:
    start = None
    for i, line in enumerate(lines):
        if line.strip() == header:
            start = i
            break
    if start is None:
        return None
    end = len(lines)
    for j in range(start + 1, len(lines)):
        if lines[j].lstrip().startswith("[") and lines[j].strip().endswith("]"):
            end = j
            break
    return start, end


def set_toml_section_key(text: str, header: str, key: str, value: str) -> str:
    lines = text.splitlines(keepends=True)
    bounds = _section_bounds(lines, header)
    if bounds is None:
        raise ValueError(f"section not found: {header}")
    start, end = bounds
    pat = re.compile(rf"^(\s*){re.escape(key)}\s*=\s*.*$")
    for i in range(start + 1, end):
        if pat.match(lines[i].rstrip("\n")):
            newline = "\n" if lines[i].endswith("\n") else ""
            lines[i] = f"{key} = {value}{newline}"
            return "".join(lines)
    insert_at = start + 1
    lines.insert(insert_at, f"{key} = {value}\n")
    return "".join(lines)


def add_toml_section_array_value(text: str, header: str, key: str, value: str) -> str:
    lines = text.splitlines(keepends=True)
    bounds = _section_bounds(lines, header)
    if bounds is None:
        raise ValueError(f"section not found: {header}")
    start, end = bounds
    key_re = re.compile(rf"^\s*{re.escape(key)}\s*=\s*\[")
    arr_start = None
    for i in range(start + 1, end):
        if key_re.match(lines[i]):
            arr_start = i
            break
    if arr_start is None:
        lines.insert(start + 1, f"{key} = [\n  \"{value}\",\n]\n")
        return "".join(lines)
    arr_end = None
    for j in range(arr_start, end):
        if "]" in lines[j]:
            arr_end = j
            break
    if arr_end is None:
        raise ValueError(f"unterminated array {key} in {header}")
    if re.search(rf'"[^"]*{re.escape(value)}[^"]*"', "".join(lines[arr_start:arr_end + 1])):
        return text
    if arr_start == arr_end:
        # single-line array
        before, _, after = lines[arr_start].partition("]")
        stripped = before.rstrip()
        sep = "" if stripped.endswith("[") else ", "
        lines[arr_start] = f'{stripped}{sep}"{value}",]' + after
        return "".join(lines)
    indent = "  "
    for i in range(arr_start + 1, arr_end):
        m = re.match(r"^(\s*)\S", lines[i])
        if m:
            indent = m.group(1)
            break
    lines.insert(arr_end, f'{indent}"{value}",\n')
    return "".join(lines)


def remove_toml_section_array_value(text: str, header: str, key: str, value: str) -> str:
    lines = text.splitlines(keepends=True)
    bounds = _section_bounds(lines, header)
    if bounds is None:
        return text
    start, end = bounds
    key_re = re.compile(rf"^\s*{re.escape(key)}\s*=\s*\[")
    arr_start = None
    for i in range(start + 1, end):
        if key_re.match(lines[i]):
            arr_start = i
            break
    if arr_start is None:
        return text
    arr_end = None
    for j in range(arr_start, end):
        if "]" in lines[j]:
            arr_end = j
            break
    if arr_end is None:
        return text
    target = f'"{value}"'
    if arr_start == arr_end:
        line = lines[arr_start]
        before, sep, after = line.partition("]")
        body = before
        body = re.sub(rf"\s*,\s*{re.escape(target)}", "", body)
        body = re.sub(rf"{re.escape(target)}\s*,\s*", "", body)
        body = body.replace(target, "")
        body = re.sub(r"\[\s*,", "[", body)
        body = re.sub(r",\s*,", ",", body)
        body = re.sub(r",\s*$", "", body)
        lines[arr_start] = body + "]" + after
        return "".join(lines)
    out = []
    for i, line in enumerate(lines):
        if arr_start <= i <= arr_end and target in line:
            continue
        out.append(line)
    return "".join(out)


def get_toml_section_key(text: str, header: str, key: str) -> str | None:
    lines = text.splitlines()
    bounds = _section_bounds(lines, header)
    if bounds is None:
        return None
    start, end = bounds
    pat = re.compile(rf"^\s*{re.escape(key)}\s*=\s*(.+?)\s*$")
    for i in range(start + 1, end):
        m = pat.match(lines[i])
        if m:
            return m.group(1)
    return None


def toggle_runtime_on(text: str, data_gib: int) -> tuple[str, dict[str, bool]]:
    """Enable iPadOS runtime build and add AdrenoMetal (returns text + undo info)."""
    runtime_hdr = '[os_overrides."ipados-27.0.1-24A446".payload.runtime]'
    comp_hdr = '[os_overrides."ipados-27.0.1-24A446".components]'
    top_comp_hdr = "[components]"
    original_enabled = get_toml_section_key(text, runtime_hdr, "enabled")
    text = set_toml_section_key(text, runtime_hdr, "enabled", "true")
    text = set_toml_section_key(text, runtime_hdr, "data_gib", str(data_gib))
    info = {"enabled_present": original_enabled is not None,
            "original_enabled": original_enabled or "false",
            "added_override": False, "added_top": False}
    # AdrenoMetal must be in the effective (overrides) include list; add to the
    # top-level list as well for older UniXNU trees whose merge semantics differ.
    if '"AdrenoMetal"' not in text:
        text = add_toml_section_array_value(text, comp_hdr, "include", "AdrenoMetal")
        info["added_override"] = True
        info["added_top"] = True
        text = add_toml_section_array_value(text, top_comp_hdr, "include", "AdrenoMetal")
    else:
        # Present globally; make sure it is present in the effective override too.
        lines = text.splitlines()
        bounds = _section_bounds(lines, comp_hdr)
        eff = "\n".join(lines[bounds[0]:bounds[1]]) if bounds else ""
        if '"AdrenoMetal"' not in eff:
            text = add_toml_section_array_value(text, comp_hdr, "include", "AdrenoMetal")
            info["added_override"] = True
    return text, info


def toggle_runtime_off(text: str, info: dict[str, bool]) -> str:
    runtime_hdr = '[os_overrides."ipados-27.0.1-24A446".payload.runtime]'
    comp_hdr = '[os_overrides."ipados-27.0.1-24A446".components]'
    top_comp_hdr = "[components]"
    text = set_toml_section_key(text, runtime_hdr, "enabled", "false")
    if info.get("added_override"):
        text = remove_toml_section_array_value(text, comp_hdr, "include", "AdrenoMetal")
    if info.get("added_top"):
        text = remove_toml_section_array_value(text, top_comp_hdr, "include", "AdrenoMetal")
    return text


def ipados_text_fixups(text: str) -> list[str]:
    """Return quoted entries of the iPadOS payload.text_fixups list."""
    lines = text.splitlines()
    header = '[os_overrides."ipados-27.0.1-24A446".payload]'
    bounds = _section_bounds(lines, header)
    if bounds is None:
        return []
    start, end = bounds
    arr_start = None
    for i in range(start + 1, end):
        if re.match(r"^\s*text_fixups\s*=\s*\[", lines[i]):
            arr_start = i
            break
    if arr_start is None:
        return []
    arr_end = None
    for j in range(arr_start, end):
        if "]" in lines[j]:
            arr_end = j
            break
    if arr_end is None:
        return []
    block = "\n".join(lines[arr_start:arr_end + 1])
    return re.findall(r'"([^"\n]*)"', block)


def wechat_fixup_status(text: str) -> dict[str, Any]:
    entries = ipados_text_fixups(text)
    counts = {rule: entries.count(rule) for rule in WECHAT_RULES}
    prefixes = {rule: sum(1 for e in entries if e.startswith(prefix))
                for rule, prefix in zip(WECHAT_RULES, WECHAT_RULE_PREFIXES)}
    return {
        "entries": len(entries),
        "rules": counts,
        "prefix_counts": prefixes,
        "ok": all(counts[r] == 1 for r in WECHAT_RULES) and all(prefixes[r] == 1 for r in WECHAT_RULES),
    }


def check_release_metadata(meta: dict[str, Any]) -> None:
    name = f"opd2515-ipados-lab-{SKILL_VERSION}-{INSTALLER_REVISION}.tar.gz"
    repository = "https://github.com/JeremyGeeker/opd2515-ipados-lab"
    required = {
        "schema": 1, "skill": SKILL_NAME, "version": SKILL_VERSION, "tag": RELEASE_TAG,
        "license": PROJECT_LICENSE, "installer_revision": INSTALLER_REVISION, "menu_title": menu.TITLE,
        "repository": repository, "release_url": f"{repository}/releases/tag/{RELEASE_TAG}",
        "build_id": DEFAULT_BUILD_ID, "motion_patch": "patches/nt04/motion-nodes.patch",
        "motion_nodes": ["accel", "gyro"], "aweme_args": menu.AWEME_FLAGS.split(),
        "wechat_fixups": WECHAT_RULES, "fullscreen_fixups": FULLSCREEN_RULES,
        "tarball_name": name, "release_tarball_asset": name,
        "tarball_url": f"{repository}/releases/download/{RELEASE_TAG}/{name}",
    }
    for key, expected in required.items():
        if type(meta.get(key)) is not type(expected) or meta[key] != expected:
            raise SafetyError(f"安装工具与 release.json 不匹配: {key}")
    if meta.get("bundled") is not True and (
            not re.fullmatch("[a-f0-9]{64}", str(meta.get("tarball_sha256"))) or
            type(meta.get("tarball_bytes")) is not int or meta["tarball_bytes"] <= 0):
        raise SafetyError("独立安装工具缺少固定的构建包 SHA-256 和长度")


def next_menu(reference: bytes, layout: str = "single") -> bytes:
    """Derive both pinned upgrade layouts from the unchanged public baseline."""
    if menu.sha(reference) != REFERENCE_MENU_SHA256 or layout not in menu.TEMPLATES:
        raise SafetyError("参考菜单或布局未知，停止生成 NEXT 包")
    try:
        result = menu.render(reference, layout)
    except menu.LayoutError as exc:
        raise SafetyError(str(exc)) from exc
    if menu.sha(result) != menu.TEMPLATES[layout]:
        raise SafetyError("NEXT 菜单校验不一致")
    return result


def adt_rules(adt: bytes) -> list[str]:
    """Validate the packed device tree property, including lengths and exact order."""
    key = b"text-fixups".ljust(32, b"\0")
    error = "ADT 需要原 19 条、2 条全屏和 2 条 WeChat 修复，缺失、重复或顺序不符"
    if adt.count(key) != 1:
        raise SafetyError(error)
    pos = adt.index(key) + len(key)
    length = int.from_bytes(adt[pos:pos + 4], "little")
    prop = adt[pos + 4:pos + 4 + length]
    if len(prop) != length or not prop.endswith(b"\0") or not prop.isascii():
        raise SafetyError(error)
    rules = prop[:-1].decode("ascii").split("\0")
    if (len(rules) != 23 or len(set(rules)) != 23 or "" in rules
            or rules[19:] != FULLSCREEN_RULES + WECHAT_RULES):
        raise SafetyError(error)
    try:
        motion_adt.validate(adt)
    except ValueError as exc:
        raise SafetyError(f"ADT 运动传感器节点未通过校验: {exc}") from exc
    return rules


def make_first_boot_toml(reference_text: str, add_init: bool) -> str:
    """Make the baseline kit default to Stable (never Next).

    * add_init=True: add a one-time ``data-reset=1`` entry that the user must
      select manually once.  The default remains Stable, so an unattended
      reboot cannot re-run data-reset and wipe the freshly created Data volume.
    * add_init=False: Stable is the only first-boot choice.
    """
    out = reference_text
    if not re.search(r'(?m)^default\s*=\s*"ipados-next"\s*$', out):
        raise ValueError("reference unixnu.toml has no default = \"ipados-next\"")
    out = re.sub(r'(?m)^default\s*=\s*"ipados-next"\s*$', 'default = "ipados-stable"', out, count=1)
    if not add_init:
        if 'id = "ipados-stable"' not in out:
            raise ValueError("reference unixnu.toml has no ipados-stable entry")
        return out
    entries = list(re.finditer(r'(?m)^\[\[entry\]\]\s*$', out))
    stable_block = None
    stable_start = stable_end = None
    for idx, m in enumerate(entries):
        end = entries[idx + 1].start() if idx + 1 < len(entries) else len(out)
        block = out[m.start():end]
        if 'id = "ipados-stable"' in block:
            stable_start, stable_end, stable_block = m.start(), end, block
            break
    if stable_block is None:
        raise ValueError("reference unixnu.toml has no ipados-stable entry")
    m = re.search(r'(?m)^args\s*=\s*"([^"]*)"\s*$', stable_block)
    if not m:
        raise ValueError("ipados-stable entry has no args string")
    args = m.group(1) + " data-reset=1"
    if len(args.encode("utf-8")) >= 1020:
        raise ValueError(f"data-reset args would be {len(args.encode('utf-8'))} bytes (limit 1020)")
    init_block = (
        "[[entry]]\n"
        'id = "ipados-init"\n'
        'title = "INIT - iPadOS 27 (one-time data-reset=1)"\n'
        'type = "xnu"\n'
        'path = "Payloads/kernel-stable.macho"\n'
        'initrd = "Payloads/scratch-data.img"\n'
        f'args = "{args}"\n\n'
    )
    return out[:stable_end] + init_block + out[stable_end:]


# ---------------------------------------------------------------------------
# Context and command execution
# ---------------------------------------------------------------------------


class Context:
    def __init__(self, args: argparse.Namespace):
        self.args = args
        self.work = Path(args.work).expanduser().resolve()
        self.state_dir = Path(args.state_dir).expanduser().resolve()
        self.state_path = self.state_dir / "state.json"
        self.logs_dir = self.state_dir / "logs"
        self.backups_dir = self.state_dir / "backups"
        self.artifacts_dir = self.state_dir / "artifacts"
        self.state = self._load_state()
        self.state_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        self.backups_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.artifacts_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        self._python: str | None = None
        self._build_env: dict[str, str] | None = None

    def _load_state(self) -> dict[str, Any]:
        if self.state_path.is_file():
            data = read_json(self.state_path)
            if (data.get("release_version", data.get("skill_version")) != SKILL_VERSION or
                    data.get("installer_revision") != INSTALLER_REVISION):
                raise UsageError("旧版任务不可跨版本续跑。安装工具修订号也必须匹配。请保留原备份，指定新的 --state-dir 和 --work。")
            if data.get("work") and Path(data["work"]).resolve() != self.work:
                raise UsageError(
                    f"state {self.state_path} belongs to work={data['work']}, not {self.work}; "
                    "use a separate --state-dir for another workspace"
                )
            return data
        return {
            "schema": 1,
            "skill": SKILL_NAME,
            "skill_version": SKILL_VERSION,
            "installer_revision": INSTALLER_REVISION,
            "release_version": SKILL_VERSION,
            "created_at": now(),
            "updated_at": now(),
            "work": str(self.work),
            "state_dir": str(self.state_dir),
            "stages": {},
            "flow": None,
            "first_boot_done": False,
            "unique_chip_id": None,
            "build_id": None,
        }

    def save(self) -> None:
        self.state["updated_at"] = now()
        self.state["work"] = str(self.work)
        self.state["state_dir"] = str(self.state_dir)
        self.state["skill_version"] = SKILL_VERSION
        self.state["installer_revision"] = INSTALLER_REVISION
        write_json(self.state_path, self.state)

    def stage(self, name: str) -> dict[str, Any]:
        return self.state.setdefault("stages", {}).setdefault(name, {})

    def stage_done(self, name: str) -> bool:
        return self.state.get("stages", {}).get(name, {}).get("status") == "done"

    def mark_stage(self, name: str, **fields: Any) -> None:
        s = self.stage(name)
        s.update(fields)
        s["status"] = fields.get("status", "done")
        s["completed_at"] = now()
        self.save()

    def fail_stage(self, name: str, message: str, **fields: Any) -> None:
        s = self.stage(name)
        s.update(fields)
        s["status"] = "failed"
        s["error"] = message
        s["failed_at"] = now()
        self.save()

    def log(self, stage: str, message: str) -> None:
        line = f"[{now()}] {message}"
        print(line, file=sys.stderr if getattr(self.args, "json", False) else sys.stdout, flush=True)
        with (self.logs_dir / f"{stage}.log").open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")

    def log_file(self, stage: str) -> Path:
        return self.logs_dir / f"{stage}.log"

    @property
    def release_dir(self) -> Path:
        return Path(self.state.get("release_dir") or (self.state_dir / "release"))

    @property
    def flasher_dir(self) -> Path:
        return Path(self.state.get("flasher_dir") or (self.state_dir / "flasher"))

    @property
    def flasher_scripts(self) -> Path:
        return self.flasher_dir / FLASHER_SCRIPT_DIR

    @property
    def esp_update_dir(self) -> Path:
        return self.state_dir / "esp-update"

    @property
    def first_time_kit(self) -> Path:
        return self.state_dir / "first-time-kit"

    @property
    def auth_runtime_dir(self) -> Path:
        return self.state_dir / "auth-runtime"

    @property
    def serial(self) -> str | None:
        return self.args.serial or self.state.get("adb_serial")

    @property
    def force_install(self) -> bool:
        """True only when the bridge explicitly asks to replay an already built Next package."""
        return bool(getattr(self.args, "force_install", False))

    def python(self) -> str:
        if self._python:
            return self._python
        candidates = [
            Path("/opt/homebrew/opt/python@3.12/libexec/bin/python3"),
            Path("/opt/homebrew/opt/python@3.12/bin/python3.12"),
            Path("/opt/homebrew/bin/python3.12"),
        ]
        for cand in candidates:
            if cand.is_file():
                self._python = str(cand)
                return self._python
        if sys.version_info >= (3, 11):
            self._python = sys.executable
            return self._python
        found = shutil.which("python3.12") or shutil.which("python3.11")
        if found:
            self._python = found
            return self._python
        raise BlockedError("需要 Python 3.11+（推荐 brew install python@3.12）")

    def build_env(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        if self._build_env is None:
            env = dict(os.environ)
            env.pop("SDKROOT", None)
            parts: list[str] = []
            # A python3 shim that resolves to 3.12 for ./unixnu's shebang.
            shim = self.state_dir / "bin"
            shim.mkdir(parents=True, exist_ok=True)
            py312 = self.python()
            link = shim / "python3"
            if not link.exists() or link.resolve() != Path(py312).resolve():
                try:
                    if link.exists() or link.is_symlink():
                        link.unlink()
                    link.symlink_to(py312)
                except OSError:
                    pass
            # UniXNU's build scripts invoke `cargo +1.98.0` / `rustc +1.98.0`.
            # A bare toolchain cargo binary does not understand `+toolchain`;
            # provide rustup-run wrappers in the shim directory.
            rustup_bin = shutil.which("rustup")
            if rustup_bin:
                for tool in ("cargo", "rustc"):
                    wrapper = shim / tool
                    body = (
                        "#!/bin/sh\n"
                        "# generated by opd2515-oneclick-install\n"
                        'toolchain="1.98.0"\n'
                        'case "${1:-}" in\n'
                        '  +*) toolchain="${1#+}"; shift ;;\n'
                        "esac\n"
                        f'exec {shlex.quote(rustup_bin)} run "$toolchain" {tool} "$@"\n'
                    )
                    try:
                        if not wrapper.is_file() or wrapper.read_text(encoding="utf-8") != body:
                            wrapper.write_text(body, encoding="utf-8")
                        os.chmod(wrapper, 0o755)
                    except OSError:
                        pass
            parts.append(str(shim))
            parts += [
                "/opt/homebrew/opt/python@3.12/libexec/bin",
                "/opt/homebrew/opt/python@3.12/bin",
                "/opt/homebrew/opt/llvm/bin",
                "/opt/homebrew/bin",
                "/usr/local/bin",
                str(Path.home() / ".cargo" / "bin"),
            ]
            rustup = shutil.which("rustup")
            if rustup:
                try:
                    cargo = subprocess.run([rustup, "which", "cargo"], capture_output=True,
                                           text=True, timeout=15)
                    if cargo.returncode == 0:
                        parts.append(str(Path(cargo.stdout.strip()).parent))
                except Exception:
                    pass
            existing = env.get("PATH", "")
            merged: list[str] = []
            for p in parts + existing.split(":"):
                if p and p not in merged:
                    merged.append(p)
            env["PATH"] = ":".join(merged)
            env["PYTHONDONTWRITEBYTECODE"] = "1"
            self._build_env = env
        out = dict(self._build_env)
        if extra:
            out.update(extra)
        return out

    def run_stream(self, stage: str, cmd: list[str], cwd: Path | None = None,
                   env: dict[str, str] | None = None, timeout: float | None = None,
                   tee: bool = True) -> tuple[int, str]:
        log_path = self.log_file(stage)
        display = " ".join(str(c) for c in cmd)
        self.log(stage, f"$ {display}  (cwd={cwd or Path.cwd()})")
        tail: list[str] = []
        with log_path.open("a", encoding="utf-8") as log:
            proc = subprocess.Popen(
                [str(c) for c in cmd], cwd=str(cwd) if cwd else None, env=env,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1,
            )
            try:
                assert proc.stdout is not None
                for line in proc.stdout:
                    log.write(line)
                    log.flush()
                    tail.append(line.rstrip("\n"))
                    if len(tail) > 200:
                        tail.pop(0)
                    if tee:
                        print(line, end="", flush=True)
                rc = proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                proc.kill()
                rc = 124
                msg = f"command timed out after {timeout}s"
                log.write(msg + "\n")
                tail.append(msg)
        if rc != 0:
            self.log(stage, f"command exited with {rc}: {display}")
        return rc, "\n".join(tail)

    def run_json(self, stage: str, cmd: list[str], cwd: Path | None = None,
                 env: dict[str, str] | None = None, timeout: float | None = None,
                 allow_failure: bool = False) -> tuple[int, Any]:
        log_path = self.log_file(stage)
        display = " ".join(str(c) for c in cmd)
        self.log(stage, f"$ {display}  (cwd={cwd or Path.cwd()})")
        proc = subprocess.run(
            [str(c) for c in cmd], cwd=str(cwd) if cwd else None, env=env,
            capture_output=True, text=True, timeout=timeout,
        )
        with log_path.open("a", encoding="utf-8") as log:
            log.write(f"$ {display}\n")
            if proc.stdout:
                log.write(proc.stdout)
                if not proc.stdout.endswith("\n"):
                    log.write("\n")
            if proc.stderr:
                log.write("[stderr]\n" + proc.stderr)
                if not proc.stderr.endswith("\n"):
                    log.write("\n")
        obj: Any = None
        if proc.stdout.strip():
            try:
                obj = parse_json_output(proc.stdout)
            except Exception as exc:  # noqa: BLE001
                self.log(stage, f"WARNING: could not parse JSON output: {exc}")
        if proc.returncode != 0 and not allow_failure:
            err = ""
            if isinstance(obj, dict):
                err = str(obj.get("error") or obj.get("errors") or "")
            if not err:
                lines = (proc.stderr or proc.stdout).strip().splitlines()
                err = lines[-1] if lines else ""
            raise OpdError(f"命令失败 ({proc.returncode}): {display}\n{err}")
        return proc.returncode, obj

    def run_text(self, stage: str, cmd: list[str], cwd: Path | None = None,
                 env: dict[str, str] | None = None, timeout: float | None = None,
                 allow_failure: bool = False) -> tuple[int, str, str]:
        display = " ".join(str(c) for c in cmd)
        self.log(stage, f"$ {display}  (cwd={cwd or Path.cwd()})")
        proc = subprocess.run([str(c) for c in cmd], cwd=str(cwd) if cwd else None, env=env,
                              capture_output=True, text=True, timeout=timeout)
        with self.log_file(stage).open("a", encoding="utf-8") as log:
            log.write(f"$ {display}\n")
            if proc.stdout:
                log.write(proc.stdout)
            if proc.stderr:
                log.write("[stderr]\n" + proc.stderr)
        if proc.returncode != 0 and not allow_failure:
            raise OpdError(f"命令失败 ({proc.returncode}): {display}\n"
                           f"{(proc.stderr or proc.stdout).strip()[-1000:]}")
        return proc.returncode, proc.stdout, proc.stderr

    def probe_device(self, required: bool = True) -> dict[str, Any] | None:
        """Read-only ADB probe. Returns None if no Android ADB device and not required."""
        adb = shutil.which("adb")
        if not adb:
            if required:
                raise BlockedError("未找到 adb；请安装 Android Platform-Tools（brew install android-platform-tools）")
            return None
        cmd = [adb] + (["-s", self.serial] if self.serial else []) + ["get-state"]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        if proc.returncode != 0 or proc.stdout.strip() != "device":
            if required:
                raise BlockedError(
                    "ADB 未发现设备。请将平板重启到 ColorOS（Android）、开启 USB 调试并授权本机；"
                    f"adb 输出: {(proc.stdout + proc.stderr).strip()}"
                )
            return None

        def sh(args: list[str], timeout: int = 20) -> subprocess.CompletedProcess[str]:
            return subprocess.run([adb] + (["-s", self.serial] if self.serial else []) + args,
                                  capture_output=True, text=True, timeout=timeout)

        def prop(name: str) -> str:
            return sh(["shell", "getprop", name]).stdout.strip()

        def su(script: str, timeout: int = 30) -> subprocess.CompletedProcess[str]:
            # adb shell joins argv into one remote shell command; keep the whole
            # `su -c <script>` as a single properly quoted argument.
            return sh(["shell", f"su -c {shlex.quote(script)}"], timeout=timeout)

        info: dict[str, Any] = {
            "model": prop("ro.product.model"),
            "device": prop("ro.product.device"),
            "build": prop("ro.build.display.id"),
            "flash_locked": prop("ro.boot.flash.locked"),
            "verified_boot_state": prop("ro.boot.verifiedbootstate"),
        }
        id_res = su("id")
        info["root"] = id_res.returncode == 0 and "uid=0" in id_res.stdout
        geom = su("blockdev --getsize64 /dev/block/sda && blockdev --getss /dev/block/sda")
        try:
            vals = [int(x.strip()) for x in geom.stdout.split() if x.strip().isdigit()]
            info["lun0_bytes"], info["sector_size"] = vals[0], vals[1]
        except Exception:
            info["lun0_bytes"], info["sector_size"] = 0, 0
        info["storage"] = detect_storage_sku(info["lun0_bytes"]) if info["lun0_bytes"] else {
            "sku": "unknown", "lun0_bytes": 0, "lun0_gib": 0.0,
            "default_data_gib": 128, "recommended_p16_gib": [],
        }
        p16_out = su("sgdisk --info=16 /dev/block/sda 2>&1 || true").stdout
        p17_out = su("sgdisk --info=17 /dev/block/sda 2>&1 || true").stdout

        def parse_sg(out: str) -> dict[str, Any] | None:
            if not out or "does not exist" in out.lower() or "out of range" in out.lower():
                return None
            g = re.search(r"Partition GUID code:\s*([0-9A-Fa-f-]+)\s*\(([^)]*)\)", out)
            u = re.search(r"Partition unique GUID:\s*([0-9A-Fa-f-]+)", out)
            f = re.search(r"First sector:\s*(\d+)", out)
            l = re.search(r"Last sector:\s*(\d+)", out)
            n = re.search(r"Partition name:\s*'([^']*)'", out)
            if not (g and f and l):
                return None
            first, last = int(f.group(1)), int(l.group(1))
            return {
                "type_guid": g.group(1).upper(), "type_desc": g.group(2).strip(),
                "unique_guid": u.group(1).upper() if u else "",
                "first_lba": first, "last_lba": last,
                "size_bytes": (last - first + 1) * SECTOR,
                "name": n.group(1) if n else "",
            }

        info["p16"] = parse_sg(p16_out)
        info["p17"] = parse_sg(p17_out)
        info["p16_ok"] = bool(info["p16"] and info["p16"]["name"] == "unixnu")
        info["p17_ok"] = bool(info["p17"] and info["p17"]["name"] == "unixnu_esp")
        info["p17_exists"] = info["p17"] is not None
        info["shngroot_present"] = False
        if info["p16_ok"]:
            magic = su(
                "dd if=/dev/block/by-name/unixnu bs=4096 count=1 2>/dev/null | head -c 8 | od -An -tx1"
            ).stdout
            hexmagic = "".join(magic.split()).lower()
            info["shngroot_present"] = hexmagic.startswith("53484e47524f4f54")  # SHNGROOT
        bat = su("dumpsys battery 2>/dev/null | grep -m1 'level:'")
        mb = re.search(r"level:\s*(\d+)", bat.stdout)
        info["battery_level"] = int(mb.group(1)) if mb else None
        info["bootloader_unlocked"] = (
            info["flash_locked"] == "0" and info["verified_boot_state"].lower() == "orange"
        )
        info["device_ok"] = info["model"] == "OPD2515" and info["device"] == "OP6548L1"
        return info

    def check_device_gate(self, info: dict[str, Any]) -> None:
        if not info.get("device_ok"):
            raise SafetyError(
                f"设备身份不匹配：model={info.get('model')!r} device={info.get('device')!r}；"
                "只支持 OPPO Pad Mini OPD2515 / OP6548L1"
            )
        if not info.get("bootloader_unlocked"):
            raise SafetyError(
                f"Bootloader 未解锁：flash.locked={info.get('flash_locked')!r}, "
                f"verifiedbootstate={info.get('verified_boot_state')!r}；先按原项目完成 BL 解锁"
            )
        if not info.get("root"):
            raise SafetyError("需要 ColorOS Root ADB（su -c id -> uid=0）")
        if info.get("p17"):
            t = info["p17"]["type_guid"]
            if t == "C12A7328-F81F-11D2-BA4B-00A0C93EC93B" or t.upper().startswith("C12A7328"):
                raise SafetyError("p17 是禁止的 EF00（EFI System Partition）；绝不能继续写盘")
            if t != "EBD0A0A2-B9E5-4433-87C0-68B6B72699C7":
                raise SafetyError(f"p17 GPT type 不是 0700: {t}")
            if info["p17"]["name"] != "unixnu_esp":
                raise SafetyError(f"p17 名称不是 unixnu_esp: {info['p17']['name']!r}")
            if info["p17"]["size_bytes"] < P17_BYTES:
                raise SafetyError("p17 小于 512 MiB")
        if info.get("p16_ok") and info["p16"]["size_bytes"] < 50 * GIB:
            raise SafetyError(f"p16 unixnu 只有 {info['p16']['size_bytes'] / GIB:.2f} GiB，空间异常")

    # -- release / flasher bootstrap ---------------------------------------

    def _verify_release_dir(self, path: Path) -> dict[str, Any]:
        manifest_path = path / "manifest.json"
        verifier = path / "tools" / "verify_release.py"
        if not manifest_path.is_file() or not verifier.is_file():
            raise SafetyError(f"release 目录缺少 manifest.json/tools/verify_release.py: {path}")
        check_release_metadata(read_json(path / "skills" / SKILL_NAME / "release.json"))
        manifest = read_json(manifest_path)
        if manifest.get("license") != PROJECT_LICENSE:
            raise SafetyError(f"发行清单的许可标识与安装工具不一致，应为 {PROJECT_LICENSE}")
        if (manifest.get("version") != SKILL_VERSION or manifest.get("tag") != RELEASE_TAG or
                manifest.get("installer_revision") != INSTALLER_REVISION):
            raise SafetyError(
                f"需要 {RELEASE_TAG} 安装工具 {INSTALLER_REVISION} 对应的构建包。 "
                "请使用与 skill 匹配的 release 包"
            )
        rc, _, _ = self.run_text("bootstrap", [self.python(), str(verifier)], cwd=path,
                                 timeout=120, allow_failure=True)
        if rc != 0:
            raise SafetyError(f"release 离线校验失败: {path}（见 {self.log_file('bootstrap')}）")
        return manifest

    def _resolve_release(self) -> Path:
        if self.args.release_dir:
            cand = Path(self.args.release_dir).expanduser().resolve()
            self._verify_release_dir(cand)
            return cand
        if self.state.get("release_dir") and Path(self.state["release_dir"]).is_dir():
            cand = Path(self.state["release_dir"])
            try:
                self._verify_release_dir(cand)
                return cand
            except Exception:
                pass
        # If the skill is used from inside an extracted release, walk up.
        here = Path(__file__).resolve()
        for parent in [here.parent, *here.parents]:
            if (parent / "manifest.json").is_file() and (parent / "tools" / "verify_release.py").is_file():
                self._verify_release_dir(parent)
                return parent
        # Standalone skill: use release.json and download the pinned tarball.
        rel_json = here.parents[1] / "release.json"
        if not rel_json.is_file():
            raise BlockedError(f"未找到 release.json，且无法从当前 skill 定位 release: {rel_json}")
        meta = read_json(rel_json)
        check_release_metadata(meta)
        url = meta["tarball_url"]
        name = meta["tarball_name"]
        expected = (meta.get("tarball_sha256") or "").lower()
        rel_root = self.state_dir / "release"
        rel_root.mkdir(parents=True, exist_ok=True)
        tar_path = rel_root / name
        self.log("bootstrap", f"下载 release: {url}")
        if not expected or not tar_path.is_file() or sha256_file(tar_path) != expected:
            tmp = tar_path.with_suffix(".part")
            with urllib.request.urlopen(url, timeout=120) as resp, tmp.open("wb") as out:
                shutil.copyfileobj(resp, out, 8 << 20)
            if not expected:
                # Fall back to the sidecar published next to the tarball.
                with urllib.request.urlopen(url + ".sha256", timeout=30) as resp:
                    side = resp.read().decode("utf-8", "replace")
                m = re.search(r"\b([0-9a-fA-F]{64})\b", side)
                if not m:
                    raise SafetyError("无法从 .sha256 侧文件读取摘要，且 release.json 未固定 tarball_sha256")
                expected = m.group(1).lower()
            actual = sha256_file(tmp)
            if actual != expected:
                tmp.unlink(missing_ok=True)
                raise SafetyError(f"release tarball SHA-256 不匹配: got {actual}, expected {expected}")
            os.replace(tmp, tar_path)
        if not meta.get("bundled") and tar_path.stat().st_size != meta.get("tarball_bytes"):
            raise SafetyError("独立安装工具固定的压缩包长度不匹配")
        self.log("bootstrap", f"release tarball 校验通过: {sha256_file(tar_path)}")
        with tarfile.open(tar_path, "r:gz") as tf:
            try:
                tf.extractall(rel_root, filter="data")
            except TypeError:
                tf.extractall(rel_root)
        cand = rel_root / name.removesuffix(".tar.gz")
        if cand.is_symlink() or not (cand / "manifest.json").is_file():
            raise SafetyError("构建包根目录或版本不匹配")
        self._verify_release_dir(cand)
        return cand

    def ensure_release(self) -> Path:
        if self.state.get("release_dir") and Path(self.state["release_dir"]).is_dir():
            try:
                self._verify_release_dir(Path(self.state["release_dir"]))
                return Path(self.state["release_dir"])
            except Exception:
                pass
        path = self._resolve_release()
        self.state["release_dir"] = str(path)
        self.save()
        return path

    def ensure_flasher(self) -> Path:
        path = Path(self.args.flasher_dir).expanduser().resolve() if self.args.flasher_dir else \
            (Path(self.state.get("flasher_dir")) if self.state.get("flasher_dir") else self.state_dir / "flasher")
        if path.exists():
            if not (path / ".git").exists():
                raise SafetyError(f"{path} 已存在但不是 git checkout；请删除或指定另一个 --flasher-dir")
            _, head, _ = self.run_text("bootstrap", ["git", "-C", str(path), "rev-parse", "HEAD"],
                                       timeout=30)
            if head.strip() != FLASHER_COMMIT:
                raise SafetyError(
                    f"flasher checkout {head.strip()[:12]} != 固定提交 {FLASHER_COMMIT[:12]}；"
                    f"请使用干净的新目录 {path}"
                )
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            self.run_stream("bootstrap", ["git", "clone", FLASHER_REPO, str(path)])
            self.run_text("bootstrap", ["git", "-C", str(path), "checkout", "--detach", FLASHER_COMMIT],
                          timeout=120)
        manifest = path / "patches" / "build51_7" / "manifest.json"
        apply = path / FLASHER_SCRIPT_DIR / "apply_build50_patches.py"
        if not manifest.is_file() or not apply.is_file():
            raise SafetyError(f"flasher 目录结构不完整: {path}")
        if sha256_file(manifest) != FLASHER_MANIFEST_SHA256:
            raise SafetyError("flasher Build #51.7 manifest SHA-256 与固定值不符；拒绝使用")
        if sha256_file(apply) != FLASHER_APPLY_SHA256:
            raise SafetyError("flasher apply_build50_patches.py SHA-256 与固定值不符；拒绝使用")
        rc, report = self.run_json("bootstrap", [self.python(), str(apply), "--verify-only", "--json"],
                                   cwd=path, timeout=120)
        if not isinstance(report, dict) or not report.get("ok"):
            raise SafetyError("flasher Build #51.7 补丁离线校验失败")
        self.state["flasher_dir"] = str(path)
        self.save()
        return path

    def ensure_workspace(self) -> None:
        work = self.work
        if work.exists() and any(work.iterdir()):
            board = work / "board" / "opd2515" / "board.toml"
            if not (work / ".git").exists() or not board.is_file():
                raise SafetyError(
                    f"workspace {work} 非空且不是 Board 工作区；请使用新的空目录或已有 Build #51.7 工作区"
                )
            if 'os_profile = "ipados-27.0.1-24A446"' not in board.read_text(encoding="utf-8"):
                raise SafetyError(f"{work} 存在但不是已应用 Build #51.7 的 iPadOS 工作区")
            return
        work.parent.mkdir(parents=True, exist_ok=True)
        if work.exists():
            # empty dir is fine
            pass
        apply = self.flasher_dir / FLASHER_SCRIPT_DIR / "apply_build50_patches.py"
        rc, report = self.run_json(
            "bootstrap",
            [self.python(), str(apply), "--workspace", str(work), "--clone", "--apply", "--json"],
            cwd=self.flasher_dir, timeout=3600,
        )
        if not isinstance(report, dict) or not report.get("ok"):
            raise OpdError("apply_build50_patches 克隆/应用失败；见日志")
        if not (work / "board" / "opd2515" / "board.toml").is_file():
            raise OpdError("克隆后的 workspace 缺少 board/opd2515/board.toml")

    # -- unixnu.local.toml -------------------------------------------------

    def write_local_config(self, runtime: dict[str, str] | None = None) -> Path:
        unixnu = self.work / "work" / "UniXNU"
        cfg = unixnu / "unixnu.local.toml"
        marker = "# generated by opd2515-oneclick-install"
        if cfg.exists() and marker not in cfg.read_text(encoding="utf-8", errors="replace"):
            raise SafetyError(
                f"{cfg} 已存在且不是本 skill 生成；为避免覆盖用户配置，请先备份/移除它，或使用全新 workspace"
            )
        chip_id = self.state.get("unique_chip_id")
        if not chip_id:
            chip_id = (self.args.chip_id or "").lower() or secrets.token_hex(8)
            if not looks_like_hex(chip_id, 16):
                raise UsageError("--chip-id 必须是 16 位 hex（8 字节），且不要复用维护者的值")
            self.state["unique_chip_id"] = chip_id
            self.save()
        clang_bin = self.args.clang_bin or "/opt/homebrew/opt/llvm/bin"
        lines = [
            marker,
            "[build]",
            f'device = "{self.work / "board" / "opd2515"}"',
            f'clang_bin = "{clang_bin}"',
            f'unique_chip_id = "{chip_id}"',
        ]
        if runtime:
            lines += [
                f'owner_trust_cache = "{runtime["trust_cache"]}"',
                f'gpu_addon = "{runtime["gpu_addon"]}"',
                f'data_ramdisk = "{runtime["data_ramdisk"]}"',
            ]
        cfg.write_text("\n".join(lines) + "\n", encoding="utf-8")
        os.chmod(cfg, 0o600)
        return cfg


# ---------------------------------------------------------------------------
# Stages
# ---------------------------------------------------------------------------


def cmd_doctor(ctx: Context) -> int:
    errors: list[str] = []
    warnings: list[str] = []
    info: dict[str, Any] = {"skill": SKILL_NAME, "version": SKILL_VERSION, "installer_revision": INSTALLER_REVISION}

    info["host"] = {"platform": sys.platform, "machine": platform.machine(), "python": sys.version.split()[0]}
    if sys.platform != "darwin" or platform.machine() != "arm64":
        errors.append("仅支持 Apple Silicon macOS 宿主机（iPadOS 27 构建需要 Xcode/arm64e SDK）")
    if sys.version_info < (3, 11):
        errors.append("运行本脚本需要 Python 3.11+（推荐 brew install python@3.12）")

    tools = ["git", "xcrun", "codesign", "plutil", "hdiutil", "mtype", "mcopy", "mdir", "rustup",
             "meson", "ninja", "cmake", "dtc", "unifdef", "ipsw", "make", "clang"]
    tool_paths: dict[str, str | None] = {}
    for tool in tools:
        p = shutil.which(tool)
        if tool == "hdiutil":
            p = p or ("/usr/bin/hdiutil" if Path("/usr/bin/hdiutil").is_file() else None)
        if tool == "plutil":
            p = p or ("/usr/bin/plutil" if Path("/usr/bin/plutil").is_file() else None)
        tool_paths[tool] = p
    info["tools"] = tool_paths
    for tool in ("git", "xcrun", "codesign", "mtype", "mcopy", "mdir", "rustup", "meson", "ninja",
                 "cmake", "dtc", "unifdef", "ipsw"):
        if not tool_paths.get(tool):
            errors.append(f"缺少宿主工具: {tool}（先看 INSTALL_FROM_ZERO §2.2 / 上游 BUILD_FROM_SOURCE.md）")
    if tool_paths.get("hdiutil") is None:
        errors.append("缺少 hdiutil（需要从已解密的 24A446 OS.dmg 提取 GKCentralCache/launchd plist）")

    for sdk in ("iphoneos", "macosx"):
        if tool_paths.get("xcrun"):
            rc, out, _ = ctx.run_text("doctor", ["xcrun", "--sdk", sdk, "--show-sdk-path"],
                                      timeout=30, allow_failure=True)
            if rc != 0 or not Path(out.strip()).exists():
                errors.append(f"Xcode {sdk} SDK 不可用；请安装完整 Xcode 并 xcode-select")
    if tool_paths.get("rustup"):
        rc, out, _ = ctx.run_text("doctor", ["rustup", "toolchain", "list"], timeout=30, allow_failure=True)
        if "1.98.0" not in out:
            errors.append("缺少 Rust 1.98.0 工具链（rustup toolchain install 1.98.0 --profile minimal --component rust-src）")
    try:
        cargo = subprocess.run([shutil.which("rustup") or "rustup", "which", "cargo"],
                               capture_output=True, text=True, timeout=20)
        info["cargo"] = cargo.stdout.strip() if cargo.returncode == 0 else None
    except Exception:
        info["cargo"] = None

    # Python 3.12 available for uniXNU (we create a shim in ctx.build_env()).
    try:
        info["unixnu_python"] = ctx.python()
    except Exception as exc:  # noqa: BLE001
        errors.append(str(exc))

    for label, path in (("state", ctx.state_dir), ("work", ctx.work)):
        probe = path
        while not probe.exists() and probe != probe.parent:
            probe = probe.parent
        try:
            free = shutil.disk_usage(probe).free
            gib = free / GIB
            info[f"disk_free_{label}_gib"] = round(gib, 1)
            if gib < 55:
                errors.append(f"{label} 所在卷剩余 {gib:.1f} GiB < 55 GiB 最低要求")
            elif gib < 100:
                warnings.append(f"{label} 所在卷剩余 {gib:.1f} GiB，建议 ≥120 GiB 以容纳 IPSW 解密、两次内核构建与 SHNGROOT")
        except OSError:
            warnings.append(f"无法检查 {label} 卷剩余空间")

    if ctx.args.ipsw:
        p = Path(ctx.args.ipsw).expanduser()
        info["ipsw"] = str(p)
        if not p.is_file():
            errors.append(f"--ipsw 不存在: {p}")
        elif p.stat().st_size < 1 * GIB:
            errors.append(f"--ipsw 文件过小（{p.stat().st_size} B），不像完整 IPSW")
        elif "24A446" not in p.name:
            warnings.append("IPSW 文件名未包含 24A446；请确认是 iPadOS 27.0.1 24A446")
    else:
        warnings.append("尚未通过 --ipsw 提供 iPadOS 27.0.1 (24A446) 官方 IPSW")

    if ctx.args.device or ctx.args.doctor_device:
        try:
            dev = ctx.probe_device(required=False)
            info["device"] = dev
            if dev:
                ctx.check_device_gate(dev)
            else:
                warnings.append("未检测到 Android ADB 设备（构建前需在 ColorOS 下连接）")
        except OpdError as exc:
            errors.append(str(exc))

    info["errors"] = errors
    info["warnings"] = warnings
    info["ok"] = not errors
    if ctx.args.json:
        print(json.dumps(info, ensure_ascii=False, indent=2))
    else:
        print(f"OPD2515 one-click installer doctor ({SKILL_NAME} {SKILL_VERSION})")
        print(f"  host: {info['host']['platform']}/{info['host']['machine']} python={info['host']['python']}")
        print(f"  python for UniXNU: {info.get('unixnu_python')}")
        for tool in tools:
            mark = "OK" if tool_paths.get(tool) else "MISSING"
            print(f"  tool {tool:8s}: {mark} {tool_paths.get(tool) or ''}")
        for key in ("disk_free_state_gib", "disk_free_work_gib"):
            if key in info:
                print(f"  {key}: {info[key]}")
        for w in warnings:
            print(f"WARN: {w}")
        for e in errors:
            print(f"ERROR: {e}")
        print("READY" if info["ok"] else "BLOCKED")
    return EXIT_OK if info["ok"] else EXIT_BLOCKED


def stage_bootstrap(ctx: Context) -> None:
    if ctx.stage_done("bootstrap"):
        release = Path(ctx.state["release_dir"])
        if release.is_dir() and (ctx.work / "board/opd2515/board.toml").is_file():
            return
    ctx.log("bootstrap", f"bootstrap: release={SKILL_VERSION}, workspace={ctx.work}")
    release = ctx.ensure_release()
    ctx.log("bootstrap", f"release 已校验: {release}")
    ctx.ensure_flasher()
    ctx.ensure_workspace()
    ctx.mark_stage("bootstrap", release_dir=str(release), flasher_dir=str(ctx.flasher_dir),
                   flasher_commit=FLASHER_COMMIT, workspace=str(ctx.work))


def _copy_file(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def _find_one(root: Path, patterns: Iterable[str]) -> Path | None:
    for pat in patterns:
        hits = sorted(root.glob(pat))
        if hits:
            return hits[0]
    return None


def align_firmware_pins(ctx: Context) -> list[dict[str, str]]:
    """Align local firmware pin manifests to the owner's extracted blobs."""
    board = ctx.work / "board" / "opd2515"
    pins_map = [
        (board / "configs" / "gpu-firmware.pins", ctx.work / "inputs" / "gpu-firmware"),
        (board / "configs" / "wifi-bdf.pins", ctx.work / "inputs" / "wifi-bdf"),
        (board / "configs" / "video-firmware.pins", ctx.work / "inputs"),
        (board / "configs" / "sensors-registry.pins", ctx.work / "inputs" / "sensors-registry"),
    ]
    backup_dir = ctx.backups_dir / "pins-original"
    changes: list[dict[str, str]] = []
    for pins, base in pins_map:
        if not pins.is_file():
            continue
        original = pins.read_text(encoding="utf-8")
        lines = original.splitlines()
        new_lines: list[str] = []
        modified = False
        for line in lines:
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                new_lines.append(line)
                continue
            m = re.match(r"^([0-9a-fA-F]{64})\s+(\d+)\s+(\S+)\s*$", stripped)
            if not m:
                new_lines.append(line)
                continue
            expected_sha, expected_size, fname = m.group(1).lower(), int(m.group(2)), m.group(3)
            fpath = base / fname
            if not fpath.is_file():
                raise BlockedError(
                    f"固件 pin 期望 {fname}（{pins.name}），但输入目录缺少 {fpath}；"
                    "请重新运行 extract_vendor_fw.py --mode build 并检查 ColorOS 固件"
                )
            actual_sha, actual_size = sha256_file(fpath), fpath.stat().st_size
            if actual_sha != expected_sha or actual_size != expected_size:
                if not (backup_dir / pins.name).is_file():
                    backup_dir.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(pins, backup_dir / pins.name)
                changes.append({
                    "file": pins.name, "name": fname,
                    "old": f"{expected_sha} {expected_size}", "new": f"{actual_sha} {actual_size}",
                })
                new_lines.append(f"{actual_sha}  {actual_size}  {fname}")
                modified = True
            else:
                new_lines.append(line)
        if modified:
            pins.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    if changes:
        ctx.log("prepare", "已将本地固件 pin 对齐到本机提取的固件（原件备份在 backups/pins-original/）:")
        for c in changes:
            ctx.log("prepare", f"  {c['file']}: {c['name']} {c['old']} -> {c['new']}")
    return changes


def stage_prepare(ctx: Context) -> None:
    if ctx.stage_done("prepare") and not ctx.args.force_prepare:
        return
    if not ctx.stage_done("bootstrap"):
        raise UsageError("先运行 bootstrap")
    ipsw_arg = ctx.args.ipsw or ctx.state.get("ipsw")
    if not ipsw_arg:
        raise UsageError("缺少 --ipsw <iPadOS 27.0.1 24A446 官方 IPSW>")
    ipsw = Path(ipsw_arg).expanduser().resolve()
    if not ipsw.is_file():
        raise UsageError(f"--ipsw 不存在: {ipsw}")
    if ipsw.stat().st_size < 1 * GIB:
        raise UsageError(f"--ipsw 文件过小: {ipsw}")

    dev = ctx.probe_device(required=True)
    assert dev is not None
    ctx.check_device_gate(dev)
    if not dev.get("p16_ok"):
        raise BlockedError(
            "未发现 p16 'unixnu' 分区。BL 解锁与 p16 创建是高风险设备前置步骤，本 skill 不自动改 Android GPT/F2FS；"
            "请先按 INSTALL_FROM_ZERO.md §3.3（或 references/first-time-p16.md）创建 p16，然后重跑。"
        )
    if dev.get("battery_level") is not None and dev["battery_level"] < 50:
        raise SafetyError(f"电量 {dev['battery_level']}% < 50%；请先充电到 ≥50% 再继续")
    if dev.get("p17_exists") and not dev.get("p17_ok"):
        raise SafetyError("检测到 p17 但名称/GPT 类型不是 unixnu_esp/0700；拒绝继续，先人工核对")
    sku = dev["storage"]["sku"]
    p16_bytes = dev["p16"]["size_bytes"] if dev.get("p16") else None
    p17_present = bool(dev.get("p17_exists"))
    data_gib = pick_data_gib(sku, p16_bytes, p17_present, ctx.args.data_gib)
    if ctx.args.storage and f"{ctx.args.storage}GB" != sku:
        raise UsageError(f"--storage {ctx.args.storage} 与设备自动检测 {sku} 不一致")
    validate_data_gib(data_gib, sku, p16_bytes, p17_present)
    ctx.log("prepare", f"device OK: {dev['model']}/{dev['device']}, {sku}, "
                       f"p16={dev['p16']['size_bytes'] / GIB:.2f} GiB, p17={'yes' if p17_present else 'no'}, "
                       f"data_gib={data_gib}, battery={dev.get('battery_level')}%")

    # Flow selection.  A first-time flow remains first-time across reboots.
    prior_flow = ctx.state.get("flow")
    install_status = ctx.state.get("stages", {}).get("install", {}).get("status")
    first_time_active = (
        prior_flow == "first-time"
        or install_status in ("baseline_installed", "p17_phase2_pending")
    )
    flow = "first-time" if (first_time_active or not p17_present) else "upgrade"
    ctx.state["flow"] = flow
    ctx.state["device"] = {
        "model": dev["model"], "device": dev["device"], "build": dev["build"],
        "bootloader_unlocked": dev["bootloader_unlocked"], "root": dev["root"],
        "sku": sku, "lun0_bytes": dev["lun0_bytes"], "sector_size": dev["sector_size"],
        "p16": dev.get("p16"), "p17": dev.get("p17"), "p17_ok": dev.get("p17_ok"),
        "p16_ok": dev.get("p16_ok"), "shngroot_present": dev.get("shngroot_present"),
        "battery_level": dev.get("battery_level"),
    }
    ctx.state["data_gib"] = data_gib
    ctx.state["ipsw"] = str(ipsw)
    ctx.save()
    ctx.log("prepare", f"flow={flow}")

    # 1. Extract own-device firmware (read-only ADB).
    fw_dir = ctx.state_dir / "vendor-fw-build"
    if ctx.args.skip_firmware and (ctx.work / "inputs").exists():
        ctx.log("prepare", "跳过固件提取（--skip-firmware）")
    elif not (fw_dir / "manifest.json").is_file() or ctx.args.force_fw:
        ctx.log("prepare", "从 ColorOS 只读提取本机固件（GPU/Wi-Fi/VPU/sensor registry）...")
        rc, report = ctx.run_json("prepare", [
            ctx.python(), str(ctx.flasher_scripts / "extract_vendor_fw.py"),
            "--mode", "build", "--out", str(fw_dir), "--json",
        ] + (["--serial", ctx.serial] if ctx.serial else []), timeout=600)
        if not isinstance(report, dict) or not report.get("ok"):
            raise OpdError("extract_vendor_fw 失败；请确认设备在 ColorOS Root ADB 且固件完整")
    else:
        ctx.log("prepare", f"复用已提取固件: {fw_dir}")
    prepare_sources(ctx, fw_dir, ipsw, data_gib, flow, sku)


def prepare_sources(ctx: Context, fw_dir: Path, ipsw: str | Path, data_gib: int,
                    flow: str, sku: str) -> None:
    """Build-only path, shared by local preparation and the isolated runner."""
    # 2. Stage firmware into workspace paths.
    gpu_src = fw_dir / "gpu-firmware"
    wifi_src = fw_dir / "wifi-bdf"
    video_src = _find_one(fw_dir, ["video-firmware/vpu40_1v.mbn", "vpu40_1v.mbn"])
    sensor_src = _find_one(fw_dir, ["sensors-registry/sensors_registry.bin", "sensors_registry.bin"])
    if not gpu_src.is_dir() or not wifi_src.is_dir() or not video_src or not sensor_src:
        raise OpdError("固件输出结构不完整；请重新运行 extract_vendor_fw.py --mode build")
    for src in sorted(gpu_src.glob("*")):
        if src.is_file():
            _copy_file(src, ctx.work / "inputs" / "gpu-firmware" / src.name)
    for src in sorted(wifi_src.glob("*")):
        if src.is_file():
            _copy_file(src, ctx.work / "inputs" / "wifi-bdf" / src.name)
    _copy_file(video_src, ctx.work / "inputs" / "video-firmware" / "vpu40_1v.mbn")
    _copy_file(video_src, ctx.work / "vendor-fw-out" / "vpu40_1v.mbn")
    _copy_file(sensor_src, ctx.work / "inputs" / "sensors-registry" / "sensors_registry.bin")
    _copy_file(sensor_src, ctx.work / "vendor-fw-out" / "sensors_registry.bin")
    pin_changes = align_firmware_pins(ctx)

    # 3. unixnu.local.toml (initial; runtime paths are pinned after --init-data).
    ctx.write_local_config()

    unixnu = ctx.work / "work" / "UniXNU"
    env = ctx.build_env()
    # defconfig is cheap and idempotent.
    ctx.log("prepare", "unixnu defconfig opd2515_ipados27_defconfig")
    rc, _ = ctx.run_stream("prepare", ["./unixnu", "defconfig", "opd2515_ipados27_defconfig"],
                           cwd=unixnu, env=env)
    if rc != 0:
        raise OpdError("unixnu defconfig 失败")
    if not ctx.state.get("fetch_done") or ctx.args.force_fetch:
        ctx.log("prepare", "unixnu fetch（拉取固定开源组件，首次较慢）...")
        rc, _ = ctx.run_stream("prepare", ["./unixnu", "fetch"], cwd=unixnu, env=env)
        if rc != 0:
            raise OpdError("unixnu fetch 失败；见日志")
        ctx.state["fetch_done"] = True
        ctx.save()
    else:
        ctx.log("prepare", "复用已 fetch 的组件")

    out_ipsw = unixnu / "out" / "ipsw" / "24A446"
    have_ipsw = (out_ipsw / "kernelcache.decompressed").is_file() and (
        any(out_ipsw.glob("*.dmg")) or any(out_ipsw.glob("*.dmg.aea"))
    )
    if not have_ipsw or ctx.args.force_ipsw:
        ctx.log("prepare", "unixnu ipsw fetch（使用你自己的 24A446 IPSW）...")
        rc, _ = ctx.run_stream("prepare", ["./unixnu", "ipsw", "fetch", "--ipsw", str(ipsw)],
                               cwd=unixnu, env=env)
        if rc != 0:
            raise OpdError("unixnu ipsw fetch 失败；确认 IPSW 为 iPadOS 27.0.1 (24A446)")
    else:
        ctx.log("prepare", f"复用已解包 IPSW: {out_ipsw}")

    ctx.mark_stage("prepare", ipsw=str(ipsw), fw_dir=str(fw_dir), data_gib=data_gib, flow=flow,
                   sku=sku, pin_changes=pin_changes, device=ctx.state["device"])
    ctx.log("prepare", "prepare 完成；下一步 runtime 构建 / 或先做基线构建（首次 p17 设备）")


def _parse_generated_runtime(unixnu: Path) -> dict[str, str]:
    out_dir = unixnu / "out" / "opd2515" / "ipados-27.0.1-24A446" / "opd2515_ipados27"
    gen_path = out_dir / "runtime" / "generated.json"
    if not gen_path.is_file():
        raise OpdError(f"缺少 runtime/generated.json: {gen_path}")
    data = read_json(gen_path)
    result: dict[str, str] = {}
    for key in ("data_ramdisk", "gpu_addon", "trust_cache"):
        raw = data.get(key)
        if not raw:
            raise OpdError(f"runtime/generated.json 缺少 {key}")
        p = Path(raw)
        if not p.is_absolute():
            p = (unixnu / p).resolve()
        if not p.is_file():
            raise OpdError(f"runtime 产物不存在: {key}={p}")
        result[key] = str(p.resolve())
    result["generated_json"] = str(gen_path)
    return result


def stage_runtime(ctx: Context) -> None:
    unixnu = ctx.work / "work" / "UniXNU"
    board = ctx.work / "board" / "opd2515" / "board.toml"
    if ctx.stage_done("runtime") and not ctx.args.force_runtime:
        return
    runtime_dir = unixnu / "out" / "opd2515" / "ipados-27.0.1-24A446" / "opd2515_ipados27" / "runtime"
    gen_path = runtime_dir / "generated.json"
    data_gib = int(ctx.state.get("data_gib") or 128)
    if gen_path.is_file():
        try:
            runtime = _parse_generated_runtime(unixnu)
            # Ensure board.toml is left in the safe disabled state.
            text = board.read_text(encoding="utf-8")
            text = toggle_runtime_off(text, {"added_override": True, "added_top": True})
            board.write_text(text, encoding="utf-8")
            ctx.write_local_config(runtime)
            ctx.mark_stage("runtime", generated=runtime, data_gib=data_gib, reused=True)
            ctx.log("runtime", "复用已生成的基准 runtime（generated.json 校验通过）")
            return
        except Exception as exc:  # noqa: BLE001
            ctx.log("runtime", f"已有 runtime 不完整（{exc}），重新初始化")
    if not (unixnu / "patches" / "mesa").is_dir():
        raise BlockedError(f"缺少 {unixnu / 'patches' / 'mesa'}；UniXNU 子模块/源码不完整")
    text = board.read_text(encoding="utf-8")
    backup = ctx.backups_dir / "board.toml.before-runtime"
    if not backup.is_file():
        shutil.copy2(board, backup)
    toggled, undo = toggle_runtime_on(text, data_gib)
    board.write_text(toggled, encoding="utf-8")
    env = ctx.build_env()
    rc = 1
    try:
        ctx.log("runtime", "unixnu runtime --init-data（首次编译 Turnip/AdrenoMetal、收集 TrustCache、生成 Data 种子，耗时较长）...")
        rc, _ = ctx.run_stream("runtime", ["./unixnu", "runtime", "--init-data"], cwd=unixnu, env=env)
    finally:
        # Always restore the safe kernel-build configuration, even on failure.
        current = board.read_text(encoding="utf-8")
        board.write_text(toggle_runtime_off(current, undo), encoding="utf-8")
    if rc != 0:
        raise OpdError("unixnu runtime --init-data 失败；board.toml 已恢复 enabled=false；见日志")
    runtime = _parse_generated_runtime(unixnu)
    ctx.write_local_config(runtime)
    ctx.mark_stage("runtime", generated=runtime, data_gib=data_gib, reused=False)
    ctx.log("runtime", f"runtime 完成: addon={Path(runtime['gpu_addon']).name}, trust={Path(runtime['trust_cache']).name}")


def _kernel_payload_paths(ctx: Context) -> tuple[Path, Path, Path]:
    out = ctx.work / "work" / "UniXNU" / "out" / "opd2515" / "ipados-27.0.1-24A446" / "opd2515_ipados27"
    return out / "kernel" / "kernel.macho", out / "payload" / "payload.img", out / "payload" / "payload.json"


def _extract_from_payload(ctx: Context, payload: Path, remote: str, out: Path, stage: str) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    env = ctx.build_env()
    proc = subprocess.run(["mtype", "-i", str(payload), remote], capture_output=True, env=env,
                          timeout=120)
    if proc.returncode != 0 or not proc.stdout:
        raise OpdError(f"mtype 提取 {remote} 失败: {proc.stderr.decode('utf-8', 'replace')[:300]}")
    out.write_bytes(proc.stdout)
    return out


def _verify_kernel_markers(kernel: Path) -> list[str]:
    data = kernel.read_bytes()
    return [m for m in REQUIRED_KERNEL_MARKERS if m.encode("utf-8") not in data]


def _build_kernel_and_payload(ctx: Context, stage: str, build_id: str | None,
                              require_172: bool) -> dict[str, Any]:
    unixnu = ctx.work / "work" / "UniXNU"
    kernel, payload, payload_json = _kernel_payload_paths(ctx)
    env = ctx.build_env({"OPD_BUILD_ID": build_id} if build_id else None)
    ctx.log(stage, "unixnu kernel" + (f" (OPD_BUILD_ID={build_id})" if build_id else " (baseline)"))
    rc, _ = ctx.run_stream(stage, ["./unixnu", "kernel"], cwd=unixnu, env=env)
    if rc != 0:
        raise OpdError("unixnu kernel 失败；见日志")
    ctx.log(stage, "unixnu payload")
    rc, _ = ctx.run_stream(stage, ["./unixnu", "payload"], cwd=unixnu, env=env)
    if rc != 0:
        raise OpdError("unixnu payload 失败；见日志")
    if not kernel.is_file() or not payload.is_file() or not payload_json.is_file():
        raise OpdError("unixnu 构建输出缺失（kernel/payload/payload.json）")
    meta = read_json(payload_json)
    actual_sha = sha256_file(kernel)
    if meta.get("kernel_sha256") != actual_sha:
        raise OpdError(
            f"payload.json kernel_sha256={meta.get('kernel_sha256')} != 实际内核 {actual_sha}"
        )
    if require_172:
        missing = _verify_kernel_markers(kernel)
        if missing:
            raise OpdError("内核缺少关键标记: " + ", ".join(missing))
    return {"kernel": str(kernel), "kernel_sha256": actual_sha,
            "kernel_bytes": kernel.stat().st_size, "payload": str(payload),
            "payload_json": meta}


def stage_baseline(ctx: Context, *, defer_shngroot: bool = False) -> None:
    if ctx.state.get("flow") != "first-time":
        return
    if ctx.stage_done("baseline") and not ctx.args.force_baseline:
        return
    if not ctx.stage_done("runtime"):
        raise UsageError("先运行 runtime")
    # Baseline must be built before lab patches are applied.
    board_toml = ctx.work / "board" / "opd2515" / "board.toml"
    wx = wechat_fixup_status(board_toml.read_text(encoding="utf-8"))
    if wx["entries"] > 19:
        raise BlockedError(
            "workspace 的 board.toml 已经包含额外 text_fixups（可能已应用 0004）；"
            "基线构建必须在应用项目补丁之前。请使用全新 workspace 或改用已有 p17 升级路径。"
        )
    ctx.log("baseline", "构建 Build #51.7 基线内核与 payload（首次 p17：Stable/Next 均为基线）...")
    base = _build_kernel_and_payload(ctx, "baseline", build_id=None, require_172=False)
    ctx.log("baseline", f"baseline kernel sha256={base['kernel_sha256'][:16]}...")

    dev = ctx.state.get("device") or {}
    need_shngroot = (not bool(dev.get("shngroot_present"))) or bool(ctx.args.force_shngroot)
    shngroot_info: dict[str, Any] = {"needed": need_shngroot}
    unixnu = ctx.work / "work" / "UniXNU"
    if need_shngroot and defer_shngroot:
        # The personal runner supplies the two headers, the owner assembles the
        # full image locally. Keep the first-boot menu consistent with a new p16.
        shngroot_info["deferred"] = True
    elif need_shngroot:
        out_ipsw = unixnu / "out" / "ipsw" / "24A446"
        vroot = unixnu / "out" / "opd2515" / "ipados-27.0.1-24A446" / "opd2515_ipados27" / "tree" / "build" / "verified-root-24A446"
        image = ctx.state_dir / "shngroot-opd2515-24A446.img"
        ctx.log("baseline", "构建 SHNGROOT v2（~14.67 GiB，首次 p16 需要）...")
        rc, report = ctx.run_json("baseline", [
            ctx.python(), str(ctx.flasher_scripts / "extract_ipsw_ipados27.py"),
            "--mode", "build-shngroot", "--decrypted-dir", str(out_ipsw),
            "--vroot-dir", str(vroot), "--out", str(image), "--json",
        ], timeout=3600)
        if rc != 0 or not isinstance(report, dict) or not report.get("ok"):
            raise OpdError("build-shngroot 失败；见日志")
        shngroot_info.update({"image": str(image), "manifest_sha256": report.get("manifest_sha256"),
                              "image_sha256": sha256_file(image), "image_bytes": image.stat().st_size})
    else:
        ctx.log("baseline", "p16 已有 SHNGROOT；跳过 SHNGROOT 构建与写入")

    # First-boot menu must default to Stable, never Next (INIT is opt-in to
    # avoid a second unattended data-reset on a freshly created Data volume).
    ref = ctx.release_dir / "reference" / "unixnu.toml"
    if not ref.is_file():
        raise OpdError(f"release 缺少 reference/unixnu.toml: {ref}")
    first_toml = ctx.artifacts_dir / "unixnu-first-boot.toml"
    if sha256_file(ref) != REFERENCE_MENU_SHA256:
        raise SafetyError("首次启动模板不匹配")
    first_toml.write_text(make_first_boot_toml(ref.read_text(encoding="utf-8"), add_init=need_shngroot),
                          encoding="utf-8")
    os.chmod(first_toml, 0o600)

    boot_img = ctx.artifacts_dir / "baseline-opd2515-ipados27.img"
    ctx.log("baseline", "pack_bootimg 生成基线 boot 镜像...")
    rc, out = ctx.run_stream("baseline", [
        ctx.python(), "scripts/pack_bootimg.py",
        "--unixnu-efi", "releases/efi/UniXNU.efi",
        "--payload", str(base["payload"]),
        "--darwinboot-efi", "releases/efi/DarwinBoot.efi",
        "--no-identity-bin", "--output", str(boot_img),
    ], cwd=ctx.work, env=ctx.build_env())
    if rc != 0 or not boot_img.is_file():
        raise OpdError("pack_bootimg 失败；见日志")
    kit = ctx.first_time_kit
    if kit.exists():
        shutil.rmtree(kit)
    rc, report = ctx.run_json("baseline", [
        ctx.python(), str(ctx.flasher_scripts / "extract_esp_kit.py"),
        "--boot-img", str(boot_img), "--mode", "full-kit", "--out", str(kit),
        "--unixnu-toml", str(first_toml), "--json",
    ])
    if rc != 0 or not isinstance(report, dict) or not report.get("ok"):
        raise OpdError("extract_esp_kit full-kit 失败；见日志")
    ctx.mark_stage("baseline", kernel=base, shngroot=shngroot_info, boot_img=str(boot_img),
                   kit=str(kit), first_boot_toml=str(first_toml), needs_shngroot=need_shngroot)
    ctx.log("baseline", "baseline 构建完成；继续 patches/build/auth/package")


def stage_patches(ctx: Context) -> None:
    if ctx.stage_done("patches") and not ctx.args.force_patches:
        return
    script = Path(__file__).resolve().parent / "apply_lab_patches.py"
    if not script.is_file():
        raise BlockedError(f"缺少补丁应用器: {script}")
    rc, report = ctx.run_json("patches", [
        ctx.python(), str(script), "--release-dir", str(ctx.release_dir),
        "--workspace", str(ctx.work), "--json",
    ], cwd=ctx.state_dir, timeout=600)
    if rc != 0 or not isinstance(report, dict) or not report.get("ok"):
        detail = report.get("errors") if isinstance(report, dict) else None
        raise OpdError(f"apply_lab_patches 失败: {detail}")
    wx = report.get("wechat_fixups") or {}
    if not wx.get("ok"):
        raise OpdError(f"微信 text_fixups 未通过校验: {wx}")
    fs = report.get("fullscreen_fixups") or {}
    if not fs.get("ok") or fs.get("rules") != FULLSCREEN_RULES or wx.get("count") != 23:
        raise OpdError("全屏与微信规则组合未通过校验")
    motion = report.get("motion_nodes") or {}
    if motion.get("ok") is not True:
        raise OpdError("加速度计和陀螺仪补丁未通过校验")
    ctx.mark_stage("patches", report=report, wechat_fixups=wx, fullscreen_fixups=fs,
                   motion_nodes=motion)
    ctx.log("patches", "补丁已应用并校验；ag01 驱动、运动传感器和 iPadOS 23 条规则（含全屏、微信各两条）已就绪")
    ctx.log("patches", "注意：./unixnu kernel 每次重编都会重新准备 XNU。后续不要手工替换 board.toml；重建请重跑本 skill 或应用器。")


def stage_build(ctx: Context) -> None:
    if ctx.stage_done("build") and not ctx.args.force_build:
        return
    if not ctx.stage_done("patches"):
        raise UsageError("先运行 patches")
    build_id = ctx.args.build_id or ctx.state.get("build_id") or DEFAULT_BUILD_ID
    ctx.state["build_id"] = build_id
    ctx.log("build", f"构建 172 补丁内核与 payload（OPD_BUILD_ID={build_id}）...")
    base = _build_kernel_and_payload(ctx, "build", build_id=build_id, require_172=True)
    kernel = Path(base["kernel"])
    payload = Path(base["payload"])
    meta = base["payload_json"]
    # Build log evidence for 0061 / series (best effort, warning only).
    log_blob = ctx.log_file("build").read_text(encoding="utf-8", errors="replace")
    saw_0061 = "0061-opd2515-launchservices-index-rebuild.patch" in log_blob
    if not saw_0061:
        ctx.log("build", "WARNING: 构建日志未直接出现 0061 文件名；已用内核标记与 series 校验兜底")
    adt = _extract_from_payload(ctx, payload, "::/EFI/UniXNU/Payloads/kernel.macho.adt",
                                ctx.artifacts_dir / "kernel-next.macho.adt", "build")
    vroot = _extract_from_payload(ctx, payload, "::/EFI/UniXNU/Payloads/kernel.macho.vroot",
                                  ctx.artifacts_dir / "kernel-next.macho.vroot", "build")
    adt_sha = sha256_file(adt)
    if meta.get("adt_sha256") and meta["adt_sha256"] != adt_sha:
        raise OpdError(f"提取的 ADT 哈希 {adt_sha} 与 payload.json {meta['adt_sha256']} 不一致")
    try:
        packed_rules = adt_rules(adt.read_bytes())
        import tomllib
        board = tomllib.loads((ctx.work / "board/opd2515/board.toml").read_text(encoding="utf-8"))
        if packed_rules != board["os_overrides"]["ipados-27.0.1-24A446"]["payload"]["text_fixups"]:
            raise SafetyError("实际 ADT 与 board.toml 中 24A446 规则不一致")
    except (SafetyError, ValueError, KeyError) as exc:
        ctx.fail_stage("build", str(exc), adt_sha256=adt_sha)
        raise SafetyError(f"构建出的 ADT 未通过校验，停止安装。{exc}") from exc
    # Copy kernel for packaging; keep build outputs in work tree as well.
    kernel_copy = ctx.artifacts_dir / "kernel-next.macho"
    shutil.copy2(kernel, kernel_copy)
    vroot_sha = sha256_file(vroot)
    ctx.mark_stage(
        "build", build_id=build_id, kernel=str(kernel), kernel_copy=str(kernel_copy),
        kernel_sha256=base["kernel_sha256"], kernel_bytes=base["kernel_bytes"],
        payload=str(payload), payload_sha256=sha256_file(payload),
        adt=str(adt), adt_sha256=adt_sha, adt_bytes=adt.stat().st_size,
        vroot=str(vroot), vroot_sha256=vroot_sha,
        markers_ok=True, wechat_fixups_present=packed_rules[-2:], fullscreen_fixups_present=packed_rules[19:21],
        saw_0061_in_log=saw_0061,
    )
    ctx.log("build", f"内核完成: sha256={base['kernel_sha256'][:16]}..., ADT={adt_sha[:16]}... "
                     f"(共 {len(packed_rules)} 条，含全屏和 WeChat 各两条)")


def _aweme_input(ctx: Context) -> dict[str, Any] | None:
    """Identify a requested local bundle by both its path and its exact contents."""
    supplied = getattr(ctx.args, "aweme_bundle", None)
    if not supplied:
        return None
    root = Path(supplied).expanduser().absolute()
    expected = set(aweme_runtime.MODES) | {"_CodeSignature"}
    if root.is_symlink() or not root.is_dir() or root.name != "NMAdrenoMetal.bundle":
        raise SafetyError("本地 A829 插件目录无效")
    entries = {p.relative_to(root).as_posix(): p for p in root.rglob("*")}
    if (set(entries) != expected or any(p.is_symlink() for p in entries.values())
            or not all(entries[name].is_file() for name in aweme_runtime.MODES)):
        raise SafetyError("本地 A829 插件文件清单无效")
    return {"path": str(root), "sha256": {k: sha256_file(entries[k]) for k in aweme_runtime.MODES}}


def _check_auth_request(ctx: Context) -> None:
    cached = ctx.stage("auth")
    if getattr(ctx.args, "strict_cdhashes", False) and cached.get("strict_cdhashes") is not True:
        raise SafetyError("缓存未启用严格校验，请使用 --force-auth --strict-cdhashes 重新生成")
    requested = _aweme_input(ctx)
    if requested and cached.get("aweme_input") != requested:
        raise SafetyError("指定的本地 A829 插件与缓存不一致，请使用 --force-auth 重新生成")


def stage_auth(ctx: Context) -> None:
    if ctx.stage_done("auth") and not ctx.args.force_auth:
        _check_auth_request(ctx)
        cached = ctx.stage("auth")
        for field in ("addon", "trust"):
            path = Path(cached.get(field) or "")
            if (not cached.get("aweme_cdhash") or path.is_symlink() or not path.is_file()
                    or sha256_file(path) != cached.get(field + "_sha256")):
                raise SafetyError("A829 运行层缓存缺失或已变动，请用 --force-auth 重新生成")
        return
    if ctx.stage_done("package"):
        ctx.mark_stage("package", status="stale")
    ctx.mark_stage("auth", status="building")
    try:
        ctx.ensure_release()
        _build_auth(ctx)
    except (OpdError, OSError, ValueError, subprocess.SubprocessError) as exc:
        ctx.fail_stage("auth", str(exc))
        raise


def _build_auth(ctx: Context) -> None:
    local_input = _aweme_input(ctx)
    script = Path(__file__).resolve().parent / "auth_runtime.py"
    if not script.is_file():
        raise BlockedError(f"缺少运行层构建辅助: {script}")
    cmd = [
        ctx.python(), str(script),
        "--work", str(ctx.work), "--state-dir", str(ctx.state_dir),
        "--release-dir", str(ctx.release_dir), "--json",
    ]
    if ctx.args.auth_src:
        cmd += ["--auth-src", str(Path(ctx.args.auth_src).expanduser().resolve())]
    if ctx.args.strict_cdhashes:
        cmd += ["--strict-cdhashes"]
    if ctx.args.force_auth:
        cmd += ["--force"]
    rc, report = ctx.run_json("auth", cmd, cwd=ctx.state_dir, timeout=None)
    if rc != 0 or not isinstance(report, dict) or not report.get("ok"):
        detail = report.get("error") if isinstance(report, dict) else None
        raise OpdError(f"auth_runtime 失败: {detail}")
    addon = ctx.auth_runtime_dir / "appsync-addon.bin"
    trust = ctx.auth_runtime_dir / "appsync-owner-trust.bundle"
    for p in (addon, trust):
        if not p.is_file():
            raise OpdError(f"auth-runtime 输出缺失: {p}")
    ctx.log("auth", "准备 Aweme 专用 A829 插件并校验合并后的运行层…")
    try:
        driver_hash = aweme_runtime.prepare(ctx, addon, trust)
    except (ValueError, KeyError, OSError, subprocess.SubprocessError, OpdError) as exc:
        message = f"A829 插件构建或配套校验失败，停止生成 NEXT 包。{exc}"
        raise BlockedError(message) from exc
    if _aweme_input(ctx) != local_input:
        raise SafetyError("本地 A829 插件在组装期间发生变化，停止生成 NEXT 包")
    addon = ctx.state_dir / "aweme-runtime" / aweme_runtime.ADDON
    trust = ctx.state_dir / "aweme-runtime" / aweme_runtime.TRUST
    ctx.mark_stage("auth", report=report, addon=str(addon), trust=str(trust),
                   aweme_cdhash=driver_hash, aweme_input=local_input,
                   addon_sha256=sha256_file(addon), trust_sha256=sha256_file(trust),
                   strict_cdhashes=bool(ctx.args.strict_cdhashes))
    ctx.log("auth", f"运行层合并完成: addon={sha256_file(addon)[:16]}..., trust={sha256_file(trust)[:16]}...")
    meta = report.get("build_auth_runtime") or report
    if isinstance(meta, dict) and meta.get("verified_auth_cdhashes_match") is False:
        ctx.log("auth", "提示：AppleAuthStore CDHash 与本机参考不同（跨工具链常见）；已通过 codesign 与 4096 页校验。"
                        "详见 auth-runtime/build_auth_runtime.json")


def check_next_payload(esp: Path, built: dict[str, Any], auth: dict[str, Any],
                       layout: str = "single") -> dict[str, str]:
    """Never allow upstream's fallback from missing NEXT files to Stable names."""
    expected = {
        "kernel-next.macho": built.get("kernel_sha256"),
        "kernel-next.macho.adt": built.get("adt_sha256"),
        "kernel-next.macho.vroot": built.get("vroot_sha256"),
        "kernel-next.macho.gpuaddon": auth.get("addon_sha256"),
        "kernel-next.macho.trustcache": auth.get("trust_sha256"),
        "unixnu.toml": menu.TEMPLATES[layout],
    }
    if (esp.is_symlink() or not esp.is_dir() or
            {p.name for p in esp.iterdir()} != set(expected) | {"SHA256SUMS.txt"} or
            any(p.is_symlink() or not p.is_file() for p in esp.iterdir())):
        raise SafetyError("更新目录必须仅包含 NEXT 五个文件、菜单和摘要清单")
    for name, digest in expected.items():
        if not (esp / name).stat().st_size or sha256_file(esp / name) != digest:
            raise SafetyError(f"NEXT 包与本次构建或发布菜单不一致: {name}")
    sums = (esp / "SHA256SUMS.txt").read_text().splitlines()
    if sorted(sums) != sorted(f"{digest}  {name}" for name, digest in expected.items()):
        raise SafetyError("更新目录摘要清单与本次构建不一致")
    adt_rules((esp / "kernel-next.macho.adt").read_bytes())
    try:
        driver_hash = aweme_runtime.validate((esp / "kernel-next.macho.gpuaddon").read_bytes(),
                                             (esp / "kernel-next.macho.trustcache").read_bytes())
    except ValueError as exc:
        raise SafetyError(f"NEXT 的 A829 插件或配套清单校验失败: {exc}") from exc
    if auth.get("aweme_cdhash", driver_hash) != driver_hash:
        raise SafetyError("NEXT 的 A829 插件与当前运行层不一致")
    return expected


def stage_package(ctx: Context) -> None:
    if ctx.stage_done("package") and not ctx.args.force_package:
        if not ctx.stage_done("build") or not ctx.stage_done("auth"):
            raise UsageError("先运行 build 与 auth")
        _check_auth_request(ctx)
        check_next_payload(ctx.esp_update_dir, ctx.stage("build"), ctx.stage("auth"))
        return
    # A failed or interrupted replacement must not leave a previous dry run marked done.
    ctx.mark_stage("package", status="building")
    try:
        if not ctx.stage_done("build") or not ctx.stage_done("auth"):
            raise UsageError("先运行 build 与 auth")
        _check_auth_request(ctx)
        _build_package(ctx)
    except (OpdError, OSError, ValueError, subprocess.SubprocessError) as exc:
        ctx.fail_stage("package", str(exc))
        raise


def _build_package(ctx: Context) -> None:
    build_stage = ctx.state["stages"]["build"]
    auth_stage = ctx.state["stages"]["auth"]
    ref_toml = ctx.release_dir / "reference" / "unixnu.toml"
    if not ref_toml.is_file():
        raise OpdError(f"release 缺少 reference/unixnu.toml: {ref_toml}")
    menu_bytes = next_menu(ref_toml.read_bytes())
    adt_rules(Path(build_stage["adt"]).read_bytes())
    esp = ctx.esp_update_dir
    if esp.exists():
        shutil.rmtree(esp)
    esp.mkdir(parents=True)
    files = {
        "kernel-next.macho": Path(build_stage["kernel_copy"]),
        "kernel-next.macho.adt": Path(build_stage["adt"]),
        "kernel-next.macho.vroot": Path(build_stage["vroot"]),
        "kernel-next.macho.gpuaddon": Path(auth_stage["addon"]),
        "kernel-next.macho.trustcache": Path(auth_stage["trust"]),
        "unixnu.toml": ref_toml,
    }
    sums: list[str] = []
    for name, src in files.items():
        dst = esp / name
        if name == "unixnu.toml":
            dst.write_bytes(menu_bytes)
        elif src.resolve() != dst.resolve():
            shutil.copy2(src, dst)
        sums.append(f"{sha256_file(dst)}  {name}")
    (esp / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n", encoding="utf-8")
    check_next_payload(esp, build_stage, auth_stage)
    # Upstream dry-run validates the 6-file bundle + unixnu.toml safety rules.
    rc, report = ctx.run_json("package", [
        ctx.python(), str(ctx.flasher_scripts / "atomic_upgrade_p17.py"),
        "--upgrade-dir", str(esp), "--slot", "next", "--dry-run", "--json",
    ] + (["--serial", ctx.serial] if ctx.serial else []), timeout=120)
    if rc != 0 or not isinstance(report, dict) or not report.get("ok"):
        raise OpdError("esp-update 未通过 atomic_upgrade_p17 --dry-run；见日志")
    ctx.mark_stage("package", esp_update=str(esp), files={
        name: {"bytes": (esp / name).stat().st_size, "sha256": sha256_file(esp / name)}
        for name in list(files) + ["SHA256SUMS.txt"]
    }, dry_run_report=report)
    ctx.log("package", f"Next 更新包已生成（6 文件 + SHA256SUMS.txt）: {esp}")


def _adb_p17(ctx: Context) -> list[str]:
    adb = shutil.which("adb")
    if not adb:
        raise BlockedError("缺少 adb")
    return [adb] + (["-s", ctx.serial] if ctx.serial else [])


def _device_digest(ctx: Context) -> str:
    cmd = ("test $(blockdev --getsize64 /dev/block/sda17) = 536870912 && "
           "sha256sum /dev/block/sda17")
    proc = subprocess.run(_adb_p17(ctx) + ["shell", "su -c " + shlex.quote(cmd)],
                          capture_output=True, text=True, timeout=240)
    match = re.fullmatch(r"([0-9a-f]{64})\s+/dev/block/sda17", proc.stdout.strip())
    if proc.returncode or not match:
        raise SafetyError("无法确认 512 MiB p17 设备摘要")
    return match[1]


def _snapshot(ctx: Context, phase: str) -> dict[str, Any]:
    """Stream directly into a new private local file, never a shared Android path."""
    digest = _device_digest(ctx)
    with tempfile.NamedTemporaryFile(prefix=f"p17-{phase}-", suffix=".img",
                                     dir=ctx.backups_dir, delete=False) as f:
        path = Path(f.name)
        proc = subprocess.run(_adb_p17(ctx) + ["exec-out", "su -c 'cat /dev/block/sda17'"],
                              stdout=f, stderr=subprocess.PIPE, timeout=300)
        f.flush()
        os.fsync(f.fileno())
    if (proc.returncode or path.stat().st_size != menu.SIZE or
            sha256_file(path) != digest or _device_digest(ctx) != digest):
        raise SafetyError("启动分区备份或回读校验失败，请勿重启。保留副本供排查")
    path.chmod(0o400)
    ctx.log("install", f"p17 {phase} 整分区校验通过，文件 {path.name}")
    return {"path": str(path), "bytes": menu.SIZE, "sha256": digest}


def _backup_p17(ctx: Context) -> dict[str, Any]:
    return _snapshot(ctx, "before")


def _full_p17_readback(ctx: Context) -> dict[str, Any]:
    return _snapshot(ctx, "readback")


def _target_layout(info: dict, finishing_setup: bool) -> str:
    if info["layout"] == "baseline":
        if not finishing_setup:
            raise SafetyError("发现首装临时菜单，请先在原首装流程确认已完成首次启动")
        return "single"
    if finishing_setup:
        raise SafetyError("实际启动菜单与首装阶段不符，停止自动更新")
    return info["layout"]


@contextlib.contextmanager
def _prepared_bundle(ctx: Context, layout: str):
    """Keep the default single-version package immutable and stage dual only for dual."""
    esp = ctx.esp_update_dir
    if layout == "single":
        yield esp
        return
    if layout != "dual":
        raise SafetyError("未知菜单类型")
    with tempfile.TemporaryDirectory(prefix="next-dual-", dir=ctx.state_dir) as folder:
        staged = Path(folder)
        for name in menu.NEXT:
            shutil.copyfile(esp / name, staged / name)
        reference = (ctx.release_dir / "reference" / "unixnu.toml").read_bytes()
        (staged / "unixnu.toml").write_bytes(next_menu(reference, "dual"))
        sums = "".join(f"{sha256_file(staged / name)}  {name}\n" for name in menu.DEST)
        (staged / "SHA256SUMS.txt").write_text(sums)
        yield staged


def _validate_cold_report(report: dict, hashes: dict[str, str]) -> None:
    files = report.get("files")
    if (report.get("slot") != "next" or report.get("rotate_to_next") or report.get("dry_run") or
            not isinstance(files, dict) or set(files) != set(hashes) or
            report.get("identity_check", {}).get("untouched") is not True):
        raise SafetyError("缺少 NEXT 或身份文件冷读凭据，请勿重启")
    for name, expected in hashes.items():
        entry = files[name]
        if (entry.get("cold_verified") is not True or entry.get("cold_sha256") != expected or
                entry.get("esp_rel") != menu.DEST[name]):
            raise SafetyError(f"升级报告不匹配 {name}，请勿重启")


def _dry_next(ctx: Context, esp: Path) -> None:
    rc, dry = ctx.run_json("install", [
        ctx.python(), str(ctx.flasher_scripts / "atomic_upgrade_p17.py"),
        "--upgrade-dir", str(esp), "--slot", "next", "--dry-run", "--json",
    ], timeout=120)
    if rc != 0 or not isinstance(dry, dict) or not dry.get("ok"):
        raise SafetyError("更新包本地 dry-run 失败")


def install_next(ctx: Context) -> int:
    if not ctx.stage_done("package"):
        raise UsageError("先运行 package")
    if not ctx.stage_done("build") or not ctx.stage_done("auth"):
        raise UsageError("构建或运行层未就绪，请重新生成更新包")
    _check_auth_request(ctx)
    install_status = ctx.state.get("stages", {}).get("install", {}).get("status")
    if install_status == "done" and not ctx.force_install:
        ctx.log("install", "install 阶段已完成；跳过重复写入。")
        return EXIT_OK
    if install_status == "done" and ctx.force_install:
        ctx.log("install", "--force-install：允许对已完成的 Next 更新包重新写入"
                          "（保留现有布局，备份 p17 并全盘回读）。")
    cli = "python3 <skill>/scripts/opd2515_oneclick_install.py run --confirm-write"
    if not ctx.args.confirm_write:
        check_next_payload(ctx.esp_update_dir, ctx.stage("build"), ctx.stage("auth"))
        ctx.log("install", "dry-run：已完成本地构建与包校验；未写设备。")
        ctx.log("install", f"确认后重跑并加 --confirm-write：{cli}")
        return EXIT_OK
    dev = ctx.probe_device(required=True)
    assert dev is not None
    ctx.check_device_gate(dev)
    ctx.ensure_release()
    if not dev.get("p17_exists"):
        raise BlockedError("未发现 p17 unixnu_esp；这是首次安装，请使用 first-time 流程（去掉已有 p17 前提）")
    if dev["p17"]["size_bytes"] != menu.SIZE:
        raise SafetyError(f"{INSTALLER_REVISION} 自动升级仅支持标准 512 MiB 启动分区")
    if ctx.state.get("flow") == "first-time":
        status = ctx.state.get("stages", {}).get("install", {}).get("status")
        first_boot = bool(ctx.args.first_boot_done or ctx.state.get("first_boot_done"))
        # --force-install also lets a device whose first-time flow already
        # finished (install done + first_boot_done) replay the Next package;
        # the first-boot gate below is still mandatory.
        allowed_statuses = ("baseline_installed", "done") if ctx.force_install else ("baseline_installed",)
        if status not in allowed_statuses:
            raise BlockedError("first-time 流程尚未完成基线安装；请先完成首次启动")
        if not first_boot:
            raise BlockedError(
                "请先完成首次启动：重启平板 → 若刚写入 SHNGROOT 先手动选择 INIT 一次，再选择 STABLE 进入桌面 → "
                "重启回 ColorOS → 重跑 `run --first-boot-done --confirm-write`。"
            )
    # Authoritative upstream preflight.
    rc, pre = ctx.run_json("install", [
        ctx.python(), str(ctx.flasher_scripts / "preflight_check.py"),
        "--json", "--data-gib", str(ctx.state.get("data_gib") or 128),
    ] + (["--serial", ctx.serial] if ctx.serial else []), timeout=120)
    if rc != 0 or not isinstance(pre, dict) or not pre.get("ok"):
        raise SafetyError("preflight_check 未通过；见日志（可能 p16 空间/GPT/p17 类型不满足）")
    # Reject stale, extra or incomplete local payloads before accessing p17.
    build, auth = ctx.stage("build"), ctx.stage("auth")
    check_next_payload(ctx.esp_update_dir, build, auth)
    _dry_next(ctx, ctx.esp_update_dir)
    backup = _backup_p17(ctx)
    current, inventory = menu.inspect(Path(backup["path"]))
    finishing_setup = (ctx.state.get("flow") == "first-time" and
                       install_status == "baseline_installed")
    layout = _target_layout(current, finishing_setup)
    ctx.log("install", f"p17 菜单 {current['layout']} → {layout}，保留 {current['stable_files']} 个 Stable 文件")
    with _prepared_bundle(ctx, layout) as esp:
        hashes = check_next_payload(esp, build, auth, layout)
        expected = menu.expected_files(inventory, hashes)
        if layout == "dual":
            _dry_next(ctx, esp)
        if (sha256_file(Path(backup["path"])) != backup["sha256"] or
                _device_digest(ctx) != backup["sha256"]):
            raise SafetyError("启动分区或备份在确认后发生变化，未执行升级")
        rc, report = ctx.run_json("install", [
            ctx.python(), str(ctx.flasher_scripts / "atomic_upgrade_p17.py"),
            "--upgrade-dir", str(esp), "--slot", "next", "--json",
        ] + (["--serial", ctx.serial] if ctx.serial else []), timeout=600)
        if rc != 0 or not isinstance(report, dict) or not report.get("ok"):
            raise OpdError("atomic_upgrade_p17 失败，请勿重启，保留备份和日志")
        _validate_cold_report(report, hashes)
    readback = _full_p17_readback(ctx)
    installed, files = menu.inspect(Path(readback["path"]))
    if (files != expected or installed["layout"] != layout or installed["title"] != menu.TITLE or
            installed["stable_files"] != current["stable_files"]):
        raise SafetyError("回读的启动菜单、NEXT 或保留文件与计划不一致，请勿重启")
    ctx.state["first_boot_done"] = True
    ctx.mark_stage("install", status="done", mode="next-upgrade", backup=backup,
                   p17_after_full_sha256=readback["sha256"], readback=readback,
                   menu_before=current, menu_after=installed,
                   report={"slot": "next", "cold_verified_files": len(hashes),
                           "identity_check": report["identity_check"], "files": report["files"]})
    ctx.state["install"] = ctx.stage("install")
    ctx.save()
    ctx.log("install", f"升级通过，整盘 {len(files)} 份文件已核对，菜单 {menu.TITLE}")
    ctx.log("install", f"重启进入 iPadOS 27 后，让 {menu.TITLE} 自动启动。")
    return EXIT_OK


def _write_shngroot(ctx: Context) -> dict[str, Any]:
    baseline = ctx.state["stages"].get("baseline") or {}
    info = baseline.get("shngroot") or {}
    image = Path(info.get("image") or "")
    expected_manifest = info.get("manifest_sha256")
    if not image.is_file() or not expected_manifest:
        raise OpdError("缺少 SHNGROOT 镜像或 manifest_sha256；重跑 baseline 阶段")
    if not ctx.args.allow_p16_write:
        raise BlockedError(
            "p16 尚无 SHNGROOT，需要写入约 14.67 GiB 的 SHNGROOT v2（会占用 p16 开头，不触碰 Android userdata）。"
            "确认已备份且接受后，加 --allow-p16-write 再运行。"
        )
    adb = shutil.which("adb")
    serial_args = ["-s", ctx.serial] if ctx.serial else []
    dev = ctx.probe_device(required=True)
    assert dev is not None
    ctx.check_device_gate(dev)
    if dev.get("battery_level") is not None and dev["battery_level"] < 50:
        raise SafetyError(f"电量 {dev['battery_level']}% < 50%；先充电")
    if not dev.get("p16_ok"):
        raise BlockedError("p16 不存在，无法写入 SHNGROOT")
    ctx.log("install", f"写入 SHNGROOT → p16 /dev/block/by-name/unixnu（{image.stat().st_size} B）...")
    cmd = [adb, *serial_args, "exec-in", "su -c 'dd of=/dev/block/by-name/unixnu bs=4194304 conv=fsync'"]
    with image.open("rb") as fh:
        proc = subprocess.run(cmd, stdin=fh, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=3600)
    if proc.returncode != 0:
        raise OpdError(f"SHNGROOT 写入失败: {proc.stderr.decode('utf-8', 'replace')[:500]}")
    # Read back the 4096-byte SHNGROOT manifest header.
    proc = subprocess.run([adb, *serial_args, "exec-out",
                           "su -c 'dd if=/dev/block/by-name/unixnu bs=4096 count=1 2>/dev/null'"],
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
    if proc.returncode != 0 or len(proc.stdout) != 4096:
        raise OpdError(f"SHNGROOT manifest 回读失败: rc={proc.returncode}, bytes={len(proc.stdout)}")
    actual = hashlib.sha256(proc.stdout).hexdigest()
    if actual != expected_manifest:
        raise OpdError(f"SHNGROOT manifest 回读哈希 {actual} != {expected_manifest}")
    ctx.log("install", f"SHNGROOT 回读校验通过 (manifest_sha256={actual[:16]}...)")
    return {"written": True, "manifest_sha256": actual, "image": str(image),
            "image_bytes": image.stat().st_size}


def _first_boot_instructions(ctx: Context, needs_shngroot: bool) -> None:
    if needs_shngroot:
        ctx.log("install", "首次启动（必须）：重启平板 → 音量上+电源 → iPadOS 27 → 默认是 STABLE；"
                          "请手动选择 INIT - iPadOS 27 (one-time data-reset=1) 启动一次；")
        ctx.log("install", "                     进入桌面后重启 → 选/默认 STABLE - iPadOS 27 确认桌面/Data；"
                          "INIT 只在第一次选择，不要再次选择。")
    else:
        ctx.log("install", "首次启动（必须）：重启平板 → 音量上+电源 → iPadOS 27 → 默认 STABLE - iPadOS 27；"
                          "进入桌面后再重启。")
    ctx.log("install", "这是为了让基线 Stable（appsync=0）初始化 Data 与 ls-store-rebuilt-4 标记，"
                      "避免 0061 在全新 Data 上出现 skipped precheck / SpringBoard 循环。")
    ctx.log("install", "完成后回到 ColorOS Root ADB，重跑：run --first-boot-done --confirm-write")


def install_first_time(ctx: Context) -> int:
    if ctx.state.get("flow") != "first-time":
        raise UsageError("当前不是 first-time 流程")
    if not ctx.stage_done("baseline"):
        raise UsageError("先运行 baseline")
    if not ctx.stage_done("package"):
        raise UsageError("先运行 package")
    if not ctx.stage_done("build") or not ctx.stage_done("auth"):
        raise UsageError("构建或运行层未就绪，请重新生成更新包")
    _check_auth_request(ctx)
    check_next_payload(ctx.esp_update_dir, ctx.stage("build"), ctx.stage("auth"))
    baseline = ctx.state["stages"].get("baseline") or {}
    kit = Path(baseline.get("kit") or ctx.first_time_kit)
    first_toml = Path(baseline.get("first_boot_toml") or "")
    if not kit.is_dir() or not first_toml.is_file():
        raise OpdError("缺少 first-time-kit 或 first-boot unixnu.toml；重跑 baseline")
    if not ctx.args.confirm_write:
        ctx.log("install", "dry-run：首次安装尚未写设备；确认后重跑并加 --confirm-write。")
        if ctx.state.get("stages", {}).get("baseline", {}).get("needs_shngroot"):
            ctx.log("install", "若 p16 尚无 SHNGROOT，还需 --allow-p16-write。")
        return EXIT_OK
    dev = ctx.probe_device(required=True)
    assert dev is not None
    ctx.check_device_gate(dev)
    if dev.get("p17_exists"):
        # p17 may already exist if the previous setup call created it.
        status = ctx.state.get("stages", {}).get("install", {}).get("status")
        if status == "baseline_installed":
            ctx.log("install", "基线 p17 已安装；请先完成首次启动（INIT/STABLE），再重跑 "
                              "`run --first-boot-done --confirm-write`。")
            return EXIT_USER_ACTION
        if status not in ("p17_phase2_pending", "baseline_installed"):
            raise BlockedError("p17 已存在，但 first-time 安装状态异常；拒绝覆盖。先人工核对设备状态。")
    # Write SHNGROOT if needed.
    needs_shngroot = bool(baseline.get("needs_shngroot"))
    shngroot_write: dict[str, Any] = {"written": False}
    already_written = bool(((baseline.get("shngroot") or {}).get("written")))
    if needs_shngroot and not already_written:
        shngroot_write = _write_shngroot(ctx)
        ctx.state["stages"]["baseline"]["shngroot"]["written"] = True
        ctx.save()
        shngroot_write["written"] = True
    elif needs_shngroot and already_written:
        if not dev.get("shngroot_present"):
            raise BlockedError("状态记录 SHNGROOT 已写入，但当前 p16 未检测到 SHNGROOT magic；请人工核对")
        shngroot_write = {"written": True, "resumed": True}
    else:
        if not dev.get("shngroot_present"):
            raise BlockedError("baseline 预期 p16 已有 SHNGROOT，但当前未检测到；重跑 prepare/baseline 或人工核对")
    # Device backup (GPT, efisp, BOOTENTRIES); required by setup_dualboot_p17.
    backup_dir = ctx.backups_dir / "device"
    if (backup_dir / "SHA256SUMS.txt").is_file():
        ctx.log("install", f"复用已校验的设备备份: {backup_dir}")
    else:
        ctx.log("install", "执行只读设备备份（GPT/efisp/BOOTENTRIES）...")
        rc, report = ctx.run_json("install", [
            ctx.python(), str(ctx.flasher_scripts / "backup_device.py"),
            "--out", str(backup_dir), "--json",
        ] + (["--serial", ctx.serial] if ctx.serial else []), timeout=600)
        if rc != 0 or not isinstance(report, dict) or not report.get("ok"):
            raise OpdError("backup_device 失败；见日志")
    # Phase 2 after reboot if needed.
    setup_base = [
        ctx.python(), str(ctx.flasher_scripts / "setup_dualboot_p17.py"),
        "--backup-dir", str(backup_dir), "--payload-dir", str(kit),
        "--unixnu-toml", str(first_toml), "--data-gib", str(ctx.state.get("data_gib") or 128),
        "--json",
    ] + (["--serial", ctx.serial] if ctx.serial else [])
    status = ctx.state.get("stages", {}).get("install", {}).get("status")
    if status == "p17_phase2_pending":
        ctx.log("install", "继续 p17 Phase 2（--skip-partition --format-p17）...")
        rc, report = ctx.run_json("install", setup_base + ["--skip-partition", "--format-p17"],
                                  timeout=1200)
    else:
        rc, report = ctx.run_json("install", setup_base + ["--dry-run"], timeout=120)
        if rc != 0 or not isinstance(report, dict) or not report.get("ok"):
            raise SafetyError("setup_dualboot_p17 dry-run 未通过；见日志")
        ctx.log("install", "执行首次 p17 无损双系统安装（创建 0700 p17，写基线 Stable/Next）...")
        rc, report = ctx.run_json("install", setup_base, timeout=1800)
    if rc != 0 or not isinstance(report, dict) or not report.get("ok"):
        err = report.get("error") if isinstance(report, dict) else ""
        raise OpdError(f"setup_dualboot_p17 失败: {err}")
    if report.get("reboot_required"):
        ctx.mark_stage("install", status="p17_phase2_pending", mode="first-time",
                       shngroot_write=shngroot_write, backup_dir=str(backup_dir))
        ctx.state["install"] = ctx.stage("install")
        ctx.save()
        ctx.log("install", "Phase 1 完成：p17 已创建但 Android 尚未暴露 sda17。请执行 adb reboot；"
                          "重启回 ColorOS 后重跑同一条 run 命令，skill 会自动完成 Phase 2。")
        return EXIT_USER_ACTION
    ctx.mark_stage("install", status="baseline_installed", mode="first-time",
                   shngroot_write=shngroot_write, backup_dir=str(backup_dir),
                   cold_verified_files=report.get("cold_verified_files"),
                   bootentries_line=report.get("bootentries_line"))
    ctx.state["install"] = ctx.stage("install")
    ctx.save()
    ctx.log("install", "基线 p17 安装成功；Stable/Next 均为 Build #51.7 基线，Next 还将在首次启动后升级。")
    _first_boot_instructions(ctx, needs_shngroot)
    return EXIT_USER_ACTION


def stage_install(ctx: Context) -> int:
    install_stage = ctx.state.get("stages", {}).get("install", {})
    if install_stage.get("status") == "done":
        if not ctx.force_install:
            ctx.log("install", "install 阶段已完成；跳过重复写入。")
            return EXIT_OK
        ctx.log("install", "--force-install：绕过 install 已完成跳过（仍走全部写盘安全门）。")
    if ctx.args.mode == "next":
        return install_next(ctx)
    if ctx.args.mode == "first-time":
        if install_stage.get("status") == "done" and ctx.force_install:
            # --force-install only replays Next; never re-run the first-time
            # baseline installer for an already completed state.
            raise BlockedError(
                "first-time 流程已完成；--force-install 仅用于重放 Next（--mode next），拒绝重新执行 first-time 安装"
            )
        return install_first_time(ctx)
    if ctx.state.get("flow") == "first-time":
        status = install_stage.get("status")
        if status == "done" and ctx.force_install:
            # First-time-origin device whose Next upgrade already completed:
            # replay Next only if the first-boot gate passes.
            return install_next(ctx)
        if status in ("baseline_installed", "p17_phase2_pending"):
            if status == "p17_phase2_pending":
                return install_first_time(ctx)
            if ctx.args.first_boot_done or ctx.state.get("first_boot_done"):
                if ctx.args.confirm_write:
                    ctx.state["first_boot_done"] = True
                    ctx.save()
                return install_next(ctx)
            ctx.log("install", "等待首次启动完成：请按提示手动选 INIT（如需）并启动 STABLE，再回到 ColorOS 重跑 "
                              "`run --first-boot-done --confirm-write`。")
            return EXIT_USER_ACTION
        return install_first_time(ctx)
    return install_next(ctx)


def verify_artifacts(ctx: Context) -> dict[str, Any]:
    errors: list[str] = []
    checks: dict[str, Any] = {}
    for name in ("build", "auth", "package"):
        if not ctx.stage_done(name):
            errors.append(f"{name} 阶段未完成")
    if errors:
        return {"ok": False, "errors": errors, "checks": checks}
    try:
        _check_auth_request(ctx)
    except (SafetyError, OSError) as exc:
        errors.append(str(exc))
    b = ctx.state["stages"]["build"]
    kernel = Path(b["kernel_copy"])
    adt = Path(b["adt"])
    vroot = Path(b["vroot"])
    checks["kernel_sha256"] = sha256_file(kernel) if kernel.is_file() else None
    checks["adt_sha256"] = sha256_file(adt) if adt.is_file() else None
    checks["vroot_sha256"] = sha256_file(vroot) if vroot.is_file() else None
    if checks["kernel_sha256"] != b.get("kernel_sha256"):
        errors.append("内核产物哈希与 build 记录不一致")
    if checks["adt_sha256"] != b.get("adt_sha256"):
        errors.append("ADT 哈希与 build 记录不一致")
    if checks["vroot_sha256"] != b.get("vroot_sha256"):
        errors.append("vroot 哈希与 build 记录不一致")
    if kernel.is_file():
        missing = _verify_kernel_markers(kernel)
        checks["kernel_markers_missing"] = missing
        if missing:
            errors.append("内核缺少标记: " + ", ".join(missing))
    if adt.is_file():
        try:
            rules = adt_rules(adt.read_bytes())
            checks["wechat_rules_present"] = rules[-2:]
            checks["fullscreen_rules_present"] = rules[19:21]
        except SafetyError as exc:
            errors.append(str(exc))
    esp = ctx.esp_update_dir
    if esp.is_dir():
        try:
            check_next_payload(esp, b, ctx.stage("auth"))
        except SafetyError as exc:
            errors.append(str(exc))
        else:
            checks["esp_files"] = list(menu.DEST)
    else:
        errors.append("esp-update 目录不存在")
    auth = ctx.auth_runtime_dir
    for name in ("appsync-addon.bin", "appsync-owner-trust.bundle", "build_auth_runtime.json"):
        if not (auth / name).is_file():
            errors.append(f"auth-runtime 缺少 {name}")
    checks["ok"] = not errors
    return {"ok": not errors, "errors": errors, "checks": checks}


def scan_serial_log(path: Path, build_id: str | None) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8", errors="replace")
    findings: list[str] = []
    errors: list[str] = []
    for line in SERIAL_WECHAT_APPLIED:
        if line in text:
            findings.append(line)
        else:
            errors.append(f"串口日志缺少: {line}")
    if build_id and f"build_id={build_id}" in text:
        findings.append(f"build_id={build_id}")
    elif build_id and "[opd-id]" in text:
        errors.append(f"串口日志未确认 build_id={build_id}")
    if "[opd-index] skipped precheck" in text or "ls_status=-3" in text:
        errors.append("检测到 [opd-index] skipped precheck / ls_status=-3；全新 Data 应先启动 STABLE 一次生成 "
                      "ls-store-rebuilt-4 标记，再切 NEXT（见 troubleshooting）")
    if "ls_status=-4" in text or "roll=1" in text:
        findings.append("0061 index rebuild marker/roll observed")
    return {"ok": not errors, "findings": findings, "errors": errors,
            "wechat_applied": not any("WeChat" in e for e in errors)}


def cmd_verify(ctx: Context) -> int:
    local = verify_artifacts(ctx)
    serial_result: dict[str, Any] | None = None
    if ctx.args.serial_log:
        log = Path(ctx.args.serial_log).expanduser().resolve()
        if not log.is_file():
            local["errors"].append(f"--serial-log 不存在: {log}")
            local["ok"] = False
        else:
            serial_result = scan_serial_log(log, ctx.state.get("build_id"))
            if not serial_result["ok"]:
                local["errors"] += serial_result["errors"]
                local["ok"] = False
    report = {"ok": local["ok"], "local": local, "serial_log": serial_result,
              "device_checks_pending": serial_result is None}
    if local["ok"]:
        ctx.mark_stage("verify", local_ok=True, serial_log=str(ctx.args.serial_log) if ctx.args.serial_log else None,
                       serial_ok=bool(serial_result and serial_result["ok"]))
    else:
        ctx.fail_stage("verify", "verification failed", details=local.get("errors"))
    if ctx.args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        for err in local.get("errors", []):
            print(f"ERROR: {err}")
        if local.get("ok"):
            print("PASS: local artifacts (kernel markers, ADT WeChat rules, vroot, esp-update, auth runtime) verified.")
            if serial_result:
                print("PASS: serial log verified WeChat fixups applied and no 0061 skipped-precheck signature.")
            else:
                print("NOTE: device boot/WeChat verification is still pending; capture serial log and run:")
                print("      verify --serial-log <boot-serial.log>")
        else:
            print("FAIL: verification failed")
    return EXIT_OK if report["ok"] else EXIT_FAILURE


# ---------------------------------------------------------------------------
# run / status
# ---------------------------------------------------------------------------


def stage_list(ctx: Context) -> list[str]:
    return [s for s in STAGE_ORDER if s != "verify"]


def run_until(ctx: Context, until: str | None) -> int:
    if until and until not in STAGE_ORDER:
        raise UsageError(f"--until 必须是 {STAGE_ORDER} 之一")
    ctx.log("run", f"OPD2515 one-click install {SKILL_VERSION} {INSTALLER_REVISION} — work={ctx.work} state={ctx.state_dir}")
    # Host/software doctor first (no device required).
    rc = cmd_doctor(ctx)
    if rc != EXIT_OK:
        ctx.log("run", "doctor 未通过；修复后重跑")
        return rc
    for name in STAGE_ORDER:
        if until and STAGE_ORDER.index(name) > STAGE_ORDER.index(until):
            break
        if name == "verify":
            if until == "verify":
                return cmd_verify(ctx)
            break
        if name == "baseline" and ctx.state.get("flow") != "first-time":
            continue
        if name == "bootstrap":
            stage_bootstrap(ctx)
        elif name == "prepare":
            stage_prepare(ctx)
        elif name == "runtime":
            stage_runtime(ctx)
        elif name == "baseline":
            stage_baseline(ctx)
        elif name == "patches":
            stage_patches(ctx)
        elif name == "build":
            stage_build(ctx)
        elif name == "auth":
            stage_auth(ctx)
        elif name == "package":
            stage_package(ctx)
        elif name == "install":
            rc = stage_install(ctx)
            if rc != EXIT_OK:
                return rc
    # If we built and packaged but did not install, tell the agent what remains.
    if not ctx.args.confirm_write and until in (None, "install"):
        ctx.log("run", "本地构建与校验已完成；未写设备。确认后重跑并加 --confirm-write。")
        ctx.log("run", "首次 p17 设备还需要在首次启动后重跑 `run --first-boot-done --confirm-write`。")
    return EXIT_OK


def cmd_status(ctx: Context) -> int:
    info = {
        "skill": SKILL_NAME, "version": SKILL_VERSION, "installer_revision": INSTALLER_REVISION,
        "work": str(ctx.work), "state_dir": str(ctx.state_dir),
        "flow": ctx.state.get("flow"), "release_version": ctx.state.get("release_version"),
        "stages": {k: {"status": v.get("status"), "completed_at": v.get("completed_at"),
                       "error": v.get("error")}
                   for k, v in ctx.state.get("stages", {}).items()},
        "unique_chip_id_set": bool(ctx.state.get("unique_chip_id")),
        "build_id": ctx.state.get("build_id"),
    }
    next_step = "run --ipsw <24A446.ipsw>"
    if not ctx.stage_done("bootstrap"):
        next_step = "run --ipsw <24A446.ipsw>"
    elif not ctx.stage_done("prepare"):
        next_step = "run --ipsw <24A446.ipsw>"
    elif ctx.state.get("flow") == "first-time":
        status = ctx.state.get("stages", {}).get("install", {}).get("status")
        if status == "p17_phase2_pending":
            next_step = "adb reboot 回 ColorOS 后：run --confirm-write"
        elif status == "baseline_installed":
            if not (ctx.args.first_boot_done or ctx.state.get("first_boot_done")):
                next_step = "启动 INIT（如需，手动选择）与 STABLE 后：run --first-boot-done --confirm-write"
            else:
                next_step = "run --first-boot-done --confirm-write"
        elif not ctx.stage_done("package"):
            next_step = "run --ipsw <24A446.ipsw> --allow-p16-write --confirm-write"
        else:
            next_step = "run --allow-p16-write --confirm-write（首次 p17 安装）"
    elif not ctx.stage_done("package"):
        next_step = "run --ipsw <24A446.ipsw>"
    elif ctx.state.get("stages", {}).get("install", {}).get("status") != "done":
        next_step = "run --confirm-write"
    else:
        next_step = "verify --serial-log <boot-serial.log>"
    info["next_step"] = next_step
    if ctx.args.json:
        print(json.dumps(info, ensure_ascii=False, indent=2))
    else:
        print(f"OPD2515 one-click install {SKILL_VERSION} {INSTALLER_REVISION}")
        print(f"  work: {ctx.work}")
        print(f"  state: {ctx.state_dir}")
        print(f"  flow: {info['flow']}")
        for s in STAGE_ORDER:
            st = info["stages"].get(s)
            print(f"  {s:10s}: {st['status'] if st else '-'}")
        print(f"  next: {next_step}")
    return EXIT_OK


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description=(
            "OPD2515 iPadOS 27 one-click installer (0->1 after BL unlock + p16).\n"
            f"{menu.TITLE} {INSTALLER_REVISION} 使用 ag01、Aweme 专用驱动和运动传感器节点。"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例：\n"
            "  opd2515_oneclick_install.py doctor --device\n"
            "  opd2515_oneclick_install.py run --ipsw /path/iPadOS_27.0.1_24A446_Restore.ipsw --confirm-write\n"
            "  opd2515_oneclick_install.py run --first-boot-done --confirm-write\n"
            "  opd2515_oneclick_install.py verify --serial-log boot.log\n"
        ),
    )
    ap.add_argument("command", nargs="?", default="run", choices=[
        "doctor", "run", "bootstrap", "prepare", "runtime", "baseline", "patches", "build",
        "auth", "package", "install", "verify", "status", "inspect-menu",
    ])
    ap.add_argument("--image", help="本机 512 MiB p17 备份路径，仅供 inspect-menu 只读检查")
    ap.add_argument("--work", default=str(Path.home() / f"opd2515-work-{INSTALLER_REVISION}"),
                    help="workspace (Build #51.7 checkout); default ~/opd2515-work-r3")
    ap.add_argument("--state-dir", default=str(Path.home() / f"opd2515-oneclick-{INSTALLER_REVISION}"),
                    help="state/logs/backups/release/flasher dir; default ~/opd2515-oneclick-r3")
    ap.add_argument("--release-dir", default=None,
                    help="extracted release root (contains manifest.json and tools/)")
    ap.add_argument("--flasher-dir", default=None,
                    help="pinned opd2515-ipados27-flasher checkout; cloned if absent")
    ap.add_argument("--ipsw", default=None, help="official iPadOS 27.0.1 (24A446) IPSW")
    ap.add_argument("--serial", default=None, help="ADB serial (-s)")
    ap.add_argument("--storage", choices=("256", "512"), default=None,
                    help="optional storage SKU assertion (auto-detected)")
    ap.add_argument("--data-gib", type=int, default=None,
                    help="SHNGDATA size: 306 for 512GB; 128/96/64 for 256GB")
    ap.add_argument("--chip-id", default=None, help="16-hex unique_chip_id (random if omitted; never reuse maintainer's)")
    ap.add_argument("--build-id", default=None, help="kernel OPD_BUILD_ID (default a37fbc5a-ag01)")
    ap.add_argument("--clang-bin", default="/opt/homebrew/opt/llvm/bin",
                    help="LLVM bin dir for unixnu.local.toml")
    ap.add_argument("--auth-src", default=None, help="existing AppleAuthStore checkout (opd2515-phase2 @ 808f303)")
    ap.add_argument("--a829-repo", default=os.environ.get("A829_REPO"),
                    help="本机 NativeMetal-A829 仓库（A829_REPO），默认下载固定提交")
    ap.add_argument("--mesa-repo", default=os.environ.get("MESA_REPO"),
                    help="本机 Mesa 仓库（MESA_REPO），默认下载固定提交")
    ap.add_argument("--aweme-bundle", default=os.environ.get("AWEME_BUNDLE"),
                    help="本机已构建的 NMAdrenoMetal.bundle（AWEME_BUNDLE），仍须通过签名与版本校验")
    ap.add_argument("--auth-stage", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--strict-cdhashes", action="store_true",
                    help="fail unless the four AppleAuthStore CDHashes equal the maintainer reference; "
                         "launchd cache CDHash is recorded (clean-base job count differs)")
    ap.add_argument("--confirm-write", action="store_true", help="allow device writes (p17, and p16 if also allowed)")
    ap.add_argument("--allow-p16-write", action="store_true", help="allow writing SHNGROOT v2 to empty p16")
    ap.add_argument("--first-boot-done", action="store_true",
                    help="confirm first Stable/INIT boot completed; resume with final Next upgrade")
    ap.add_argument("--until", choices=STAGE_ORDER, default=None, help="run stops after this stage")
    ap.add_argument("--mode", choices=("auto", "next", "first-time"), default="auto",
                    help="install mode (auto detects)")
    ap.add_argument("--force-prepare", action="store_true")
    ap.add_argument("--force-fw", action="store_true")
    ap.add_argument("--force-fetch", action="store_true")
    ap.add_argument("--force-ipsw", action="store_true")
    ap.add_argument("--force-runtime", action="store_true")
    ap.add_argument("--force-baseline", action="store_true")
    ap.add_argument("--force-shngroot", action="store_true")
    ap.add_argument("--force-patches", action="store_true")
    ap.add_argument("--force-build", action="store_true")
    ap.add_argument("--force-auth", action="store_true")
    ap.add_argument("--force-package", action="store_true")
    ap.add_argument("--force-install", action="store_true",
                    help="allow the bridge to re-apply the already built Next package when install.status is done; "
                         "still requires --confirm-write, package done, device/BL/root gates, p17 backup and readback")
    ap.add_argument("--skip-firmware", action="store_true")
    ap.add_argument("--serial-log", default=None, help="captured boot serial log for verify")
    ap.add_argument("--device", action="store_true", help="doctor: include read-only ADB probe")
    ap.add_argument("--doctor-device", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--json", action="store_true", dest="json", help="machine-readable output where supported")
    return ap


def main(argv: list[str] | None = None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)
    try:
        cmd = args.command
        if cmd == "inspect-menu":
            if not args.image or args.confirm_write or args.force_install or args.allow_p16_write:
                raise UsageError("inspect-menu --image <p17.img> 只检查本机文件，不接受写入选项")
            info, _ = menu.inspect(Path(args.image).expanduser())
            print(json.dumps({"ok": True, **info}, ensure_ascii=False))
            return EXIT_OK
        if args.image:
            raise UsageError("--image 仅供 inspect-menu")
        ctx = Context(args)
        if cmd == "doctor":
            return cmd_doctor(ctx)
        if cmd == "status":
            return cmd_status(ctx)
        if cmd == "verify":
            return cmd_verify(ctx)
        if cmd == "run":
            return run_until(ctx, args.until)
        stage_map = {
            "bootstrap": stage_bootstrap,
            "prepare": stage_prepare,
            "runtime": stage_runtime,
            "baseline": stage_baseline,
            "patches": stage_patches,
            "build": stage_build,
            "auth": stage_auth,
            "package": stage_package,
        }
        if cmd in stage_map:
            # Individual stage commands bootstrap their prerequisites defensively.
            if cmd in ("prepare", "runtime", "baseline", "patches", "build", "auth", "package") \
                    and not ctx.stage_done("bootstrap"):
                stage_bootstrap(ctx)
            stage_map[cmd](ctx)
            if args.json:
                print(json.dumps({"ok": True, "stage": cmd, "state": ctx.state}, ensure_ascii=False, indent=2))
            return EXIT_OK
        if cmd == "install":
            return stage_install(ctx)
        raise UsageError(f"unknown command: {cmd}")
    except OpdError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return exc.exit_code
    except menu.LayoutError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return EXIT_BLOCKED
    except KeyboardInterrupt:
        print("INTERRUPTED: 已中止；状态已保存，可重跑续航。", file=sys.stderr)
        return 130
    except Exception as exc:  # noqa: BLE001
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return EXIT_FAILURE


if __name__ == "__main__":
    raise SystemExit(main())
