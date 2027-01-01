#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""Offline OPD2515 adaptation of the daemon-preservation rule from iDroid #1192.

Read an extracted OS volume, board policy and boot entry. Print only public
service names and aggregate status. Never edit the image or open a device.
"""
import argparse
from pathlib import Path
import plistlib
import re
import shlex
import sys

REQUIRED = {
    "com.apple.amsaccountsd": "com.apple.xpc.amsaccountsd",
    "com.apple.appstored": "com.apple.appstored.xpc.storequeue",
    "com.apple.itunesstored": "com.apple.itunesstored.xpc",
    "com.apple.jetpackassetd": "com.apple.jetpackassetd.xpc",
}


def lite_jobs(policy):
    """Read only the literal CSV used by the Build 51.7 board policy."""
    bodies = re.findall(r"static\s+const\s+char\s+lite_jobs\[\][^;=]*=([^;]*);", policy)
    if len(bodies) != 1 or not re.fullmatch(r'(?:\s*"[a-zA-Z0-9_.,-]*")+\s*', bodies[0]):
        raise ValueError("无法识别板级精简策略")
    return set("".join(re.findall(r'"([^"]*)"', bodies[0])).split(",")) - {""}


def options(args):
    selected = {}
    for token in shlex.split(args):
        name, sep, value = token.partition("=")
        if name not in {"lite", "disable-jobs", "enable-jobs"}:
            continue
        if name in selected or not sep:
            raise ValueError("启动参数缺失或重复")
        if name == "lite":
            if value not in {"0", "1", "2"}:
                raise ValueError("无法识别精简等级")
        elif len(value) >= 256 or not re.fullmatch(r"[A-Za-z0-9.,-]*", value):
            raise ValueError("无法识别服务列表")
        selected[name] = value
    return selected


def system_file(system, relative):
    path = system / relative
    if ".." in Path(relative).parts or not path.resolve().is_relative_to(system):
        raise ValueError("文件路径超出系统卷")
    return path


def check(system, policy, args):
    system = system.resolve(strict=True)
    if system == Path("/"):
        raise ValueError("只检查离线系统卷")
    data = system_file(system, "System/Library/xpc/launchd.plist")
    registry = plistlib.loads(data.read_bytes()).get("LaunchDaemons")
    if not isinstance(registry, dict):
        raise ValueError("缺少启动注册表")
    flags = options(args)
    light = lite_jobs(policy) if flags.get("lite") in {"1", "2"} else set()
    disabled = set(flags.get("disable-jobs", "").split(","))
    enabled = list(filter(None, flags.get("enable-jobs", "").split(",")))
    conflicts = disabled.intersection(enabled).intersection(REQUIRED)
    rows, restore = [], []
    for label, endpoint in REQUIRED.items():
        matches = [j for j in registry.values() if isinstance(j, dict) and j.get("Label") == label]
        if len(matches) != 1:
            rows.append((label, 0, "注册缺失或重复"))
            continue
        job = matches[0]
        program = job.get("Program") or (job.get("ProgramArguments") or [None])[0]
        services = job.get("MachServices", {})
        if not isinstance(services, dict):
            raise ValueError("无法识别 Mach 服务表")
        if not isinstance(program, str) or not program.startswith("/") or not system_file(
            system, program.lstrip("/")
        ).is_file():
            status = "缺少可执行文件"
        elif not services.get(endpoint) and not isinstance(services.get(endpoint), dict):
            status = "缺少关键 Mach 服务"
        elif job.get("Disabled"):
            status = "原始注册已禁用"
        elif label in conflicts:
            status = "显式选项冲突"
        elif label in disabled:
            status = "启动参数显式禁用"
        elif label in light and label not in enabled:
            status = "被精简策略禁用"
            restore.append(label)
        else:
            status = "通过"
        rows.append((label, len(services), status))
    # Do not suggest overriding an explicit disable or incomplete registration.
    suggestion = None
    if restore and all(status in {"通过", "被精简策略禁用"} for _, _, status in rows):
        merged = ",".join(enabled + restore)
        if len(merged) < 256:
            suggestion = "enable-jobs=" + merged
    return rows, suggestion


def main():
    import tomllib
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("system", "policy", "menu"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--entry", default="ipados-next")
    opt = parser.parse_args()
    try:
        menu = tomllib.loads(opt.menu.read_text())
        entry, = [e for e in menu["entry"] if e["type"] == "xnu" and e["id"] == opt.entry]
        rows, suggestion = check(opt.system, opt.policy.read_text(), entry["args"])
    except (OSError, KeyError, TypeError, ValueError, AttributeError, plistlib.InvalidFileException):
        print("无法核实系统卷、精简策略或指定启动项。", file=sys.stderr)
        return 2
    for label, count, status in rows:
        print(f"{label}  Mach 服务 {count}  {status}")
    if suggestion:
        print("候选替换参数（未写入）", suggestion)
    if any(status != "通过" for _, _, status in rows):
        return 1
    print("四项服务均已保留。未验证账号、下载或运行。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
