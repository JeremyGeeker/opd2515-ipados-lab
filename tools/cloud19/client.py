# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""Import one private cloud delivery in WSL2 and resume the stock installer."""
from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from tools.cloud19.common import installer as inst, verify_delivery, check_profile
from tools.cloud19.system import IMAGES


def require(ok, message):
    if not ok:
        raise inst.SafetyError(message)


def read_binding(path, profile):
    check_profile(profile)
    require(path.is_file() and not path.is_symlink(), "需要采集时保留在本机的绑定文件")
    b = inst.read_json(path)
    require(isinstance(b, dict) and set(b) == {"request_id", "p16_guid_sha256"} and
            b["request_id"] == profile["request_id"] and
            re.fullmatch("[0-9a-f]{64}", b["p16_guid_sha256"]), "本机请求与交付包不匹配")
    return b


def validate_device(device, profile, binding, status):
    p16 = device.get("p16") or {}
    guid = p16.get("unique_guid", "").upper()
    require(guid and hashlib.sha256(guid.encode("ascii")).hexdigest() == binding["p16_guid_sha256"],
            "当前平板与采集时的 p16 不匹配")
    require(device["storage"]["sku"] == profile["sku"] and device["sector_size"] == inst.SECTOR
            and device["p16_ok"], "设备容量、扇区或 p16 不符合请求")
    require((device.get("battery_level") or 0) >= 50, "未确认电量至少 50%")
    upgrade = profile["flow"] == "upgrade"
    require(status in ((None, "done") if upgrade else
                       (None, "p17_phase2_pending", "baseline_installed", "done")),
            "无法识别本地安装状态")
    expect_p17 = upgrade or status is not None
    require(device["p17_exists"] == expect_p17, "p17 与当前安装阶段不符，停止自动安装")
    if expect_p17:
        require(device["p17_ok"] and device["p17"]["size_bytes"] == inst.menu.SIZE,
                "仅支持标准 512 MiB p17")
    else:
        # The pinned setup script rounds p17's start down to a MiB boundary.
        # Refuse before touching p16 if that would produce a nonstandard p17.
        require((p16["last_lba"] + 1) * inst.SECTOR % inst.MIB == 0,
                "p16 末尾未按 MiB 对齐，首装无法生成标准 512 MiB p17")
    require(device["shngroot_present"] == (expect_p17 or profile["shngroot_present"]),
            "SHNGROOT 状态变化，停止自动安装")
    inst.validate_data_gib(profile["data_gib"], profile["sku"], p16["size_bytes"], expect_p17)


class Client(inst.Context):
    """Use the verified checkout's menu and the immutable delivery, never cloud state."""

    @property
    def esp_update_dir(self):
        return self.delivery / "esp-update"

    @property
    def first_time_kit(self):
        return self.delivery / "first-time-kit"

    def log(self, stage, message):
        if stage == "install":
            message = message.replace("run --first-boot-done --confirm-write",
                                      "本客户端原参数加 --first-boot-done --confirm-write")
            message = message.replace("同一条 run 命令", "本客户端原命令")
        super().log(stage, message)

    def ensure_release(self):
        root = Path(inst.__file__).resolve().parents[3]
        if (root / "manifest.json").is_file():
            self._verify_release_dir(root)
        ref = root / "reference" / "unixnu.toml"
        require(inst.sha256_file(ref) == inst.REFERENCE_MENU_SHA256, "本地参考菜单摘要不匹配")
        self.state["release_dir"] = str(root)
        return root

    def check_device_gate(self, info):
        super().check_device_gate(info)
        status = self.stage("install").get("status")
        validate_device(info, self.profile, self.binding, status)
        if status in ("p17_phase2_pending", "baseline_installed"):
            # The second phase may format p17. Pin the partition created in phase one.
            part = info["p17"]
            require(part.get("unique_guid"), "未读取到首装 p17 标识")
            identity = inst.sha256_text(part["unique_guid"].upper())
            if "created_p17" not in self.state and self.state.get("write_in_progress"):
                self.state["created_p17"] = identity
            require(self.state.get("created_p17") == identity, "p17 与首装创建的分区不匹配")


def validate_next(esp):
    """Check the kernel, motion nodes and A829 payload without Apple tools or ADB."""
    kernel = esp / "kernel-next.macho"
    require(not inst._verify_kernel_markers(kernel), "内核标记不完整")

    def digest(suffix):
        return inst.sha256_file(esp / (kernel.name + suffix))

    build = dict(kernel_sha256=digest(""), adt_sha256=digest(".adt"), vroot_sha256=digest(".vroot"))
    auth = dict(addon_sha256=digest(".gpuaddon"), trust_sha256=digest(".trustcache"))
    inst.check_next_payload(esp, build, auth)
    return build, auth


def prepare_next(ctx):
    esp = ctx.esp_update_dir
    build, auth = validate_next(esp)
    inst._dry_next(ctx, esp)
    ctx.mark_stage("build", **build)
    ctx.mark_stage("auth", **auth)
    ctx.mark_stage("package", esp_update=str(esp))


def prepare_baseline(ctx, raw):
    kit = ctx.first_time_kit
    need = not ctx.profile["shngroot_present"]
    # verify_delivery checked all kit files, sums and the exact INIT/Stable menu.
    menu = kit / "unixnu.toml"
    root = {"needed": need}
    if need:
        image = ctx.state_dir / "shngroot-24A446.img"
        previous = ctx.stage("baseline").get("shngroot") or {}
        if previous:
            require(image.is_file() and not image.is_symlink() and
                    inst.sha256_file(image) == previous.get("image_sha256"),
                    "本地 SHNGROOT 缺失或已改变，停止续接")
            root = dict(previous, image=str(image))
        else:
            require(raw and raw.is_dir(), "首次组装 SHNGROOT 需要 --decrypted-dir（OS 和 SystemOS 原始 DMG）")
            require(not image.exists() and not image.is_symlink(), "发现来源不明的 SHNGROOT")
            for _, name, wanted in IMAGES:
                source = raw / name
                require(source.is_file() and not source.is_symlink() and
                        inst.sha256_file(source) == wanted, "本机系统卷摘要不匹配")
            _, report = ctx.run_json("baseline", [
                ctx.python(), str(ctx.flasher_scripts / "extract_ipsw_ipados27.py"),
                "--mode", "build-shngroot", "--decrypted-dir", str(raw.resolve()),
                "--os-dmg", str((raw / "OS.dmg").resolve()),
                "--systemos-dmg", str((raw / "SystemOS.dmg").resolve()),
                "--vroot-dir", str(ctx.delivery / "vroot"), "--out", str(image), "--json",
            ], timeout=3600)
            require(report and report.get("ok") and report.get("build") == "24A446" and
                    report.get("image_bytes") == image.stat().st_size, "本地 SHNGROOT 构建失败")
            with image.open("rb") as fh:
                manifest = hashlib.sha256(fh.read(4096)).hexdigest()
            require(manifest == report.get("manifest_sha256"), "SHNGROOT 表头不匹配")
            root.update(image=str(image), image_sha256=inst.sha256_file(image), manifest_sha256=manifest)
    ctx.mark_stage("baseline", kit=str(kit), first_boot_toml=str(menu),
                   shngroot=root, needs_shngroot=need)


def check_blank_header(ctx):
    # An unreadable header must never count as an empty p16.
    probe = subprocess.run(inst._adb_p17(ctx) + [
        "exec-out", "su -c 'dd if=/dev/block/by-name/unixnu bs=4096 count=1 2>/dev/null'"
    ], capture_output=True, timeout=30, check=True)
    require(probe.stdout == bytes(4096), "p16 开头并非空白，停止写入并人工核实")


def handoff(ctx, args):
    status = ctx.stage("install").get("status")
    if status == "done":
        print("此交付的安装已经完成，不重复写入。")
        return inst.EXIT_OK
    if not (args.confirm_write or args.check_device):
        print("交付包本地校验通过。未连接平板。")
        return inst.EXIT_OK
    require(all(shutil.which(name) for name in ("adb", "mdir", "mcopy")),
            "请在 WSL2 内安装 Linux 版 adb 和 mtools")
    # Pin all calls, including the upstream subprocesses, to one ADB transport.
    proc = subprocess.run(inst._adb_p17(ctx) + ["get-serialno"], capture_output=True,
                          text=True, timeout=15, check=True)
    serial = proc.stdout.strip()
    require(serial and serial != "unknown" and not any(c.isspace() for c in serial),
            "未能确认唯一的 ADB 设备")
    ctx.args.serial = serial
    ctx.check_device_gate(ctx.probe_device(required=True))
    initialize = ctx.profile["flow"] == "first-time" and not status and not ctx.profile["shngroot_present"]
    if initialize:
        if args.confirm_write:
            require(args.allow_p16_write, "新建 SHNGROOT 需另行确认 --allow-p16-write")
        check_blank_header(ctx)
    if not args.confirm_write:
        print("本地交付与设备只读检查通过，未写入。")
        return inst.EXIT_OK
    require(not args.first_boot_done or status == "baseline_installed", "当前阶段不能确认首次启动")
    if status == "baseline_installed" and not args.first_boot_done:
        raise inst.BlockedError("请先完成基线启动并回到 ColorOS，再加 --first-boot-done")
    # A killed process or uncertain write may not be replayed automatically.
    ctx.state["write_in_progress"] = True
    ctx.save()
    rc = inst.stage_install(ctx)
    require(rc in (inst.EXIT_OK, inst.EXIT_USER_ACTION), "安装结果不明确，请人工核实")
    if rc == inst.EXIT_USER_ACTION:
        ctx.check_device_gate(ctx.probe_device(required=True))
    ctx.state["write_in_progress"] = False
    ctx.save()
    if rc == inst.EXIT_USER_ACTION:
        print("完成上述人工步骤后，请继续用本客户端、原绑定文件和状态目录，勿切换到 Mac 的 run 命令。")
    return rc


def run(args):
    if os.name != "posix":
        raise inst.BlockedError("请在 WSL2 内运行本客户端")
    import fcntl
    delivery = args.delivery.resolve(strict=True)
    require(not args.delivery.is_symlink(), "拒绝符号链接交付目录")
    profile = verify_delivery(delivery)
    binding = read_binding(args.binding, profile)
    state = args.state_dir.resolve()
    require(not args.state_dir.is_symlink() and not state.is_relative_to(delivery)
            and not delivery.is_relative_to(state), "状态目录必须与交付目录相互独立")
    state.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(state.stat().st_uid == os.getuid() and not state.stat().st_mode & 0o077,
            "请使用 WSL 主目录下仅本人可访问的独立状态目录（0700）")
    fd = os.open(state, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return locked_run(args, delivery, profile, binding, state)
    finally:
        os.close(fd)


def locked_run(args, delivery, profile, binding, state):
    # Pin the exact payload across reboots, including a rebuild for the same request.
    stamp = {"profile": profile, "binding": binding,
             "manifest_sha256": inst.sha256_file(delivery / "delivery.json")}
    marker = state / "cloud19.json"
    require(not (state / "state.json").is_symlink(), "拒绝使用链接状态文件")
    if any(state.iterdir()):
        require(marker.is_file() and not marker.is_symlink() and inst.read_json(marker) == stamp,
                "目录中已有其它任务或交付内容改变，拒绝复用")
    else:
        inst.write_json(marker, stamp)
    options = inst.build_parser().parse_args(["install", "--work", str(state / "work"),
                                              "--state-dir", str(state)])
    for key in ("confirm_write", "allow_p16_write", "first_boot_done", "serial", "flasher_dir"):
        setattr(options, key, getattr(args, key))
    ctx = Client(options)
    ctx.delivery, ctx.profile, ctx.binding = delivery, profile, binding
    require(not ctx.state.get("write_in_progress"), "上次写入中断或未确认，请保留备份并人工核实，勿重试")
    ctx.state.update(flow=profile["flow"], data_gib=profile["data_gib"])
    ctx.ensure_release()
    ctx.ensure_flasher()
    ctx.run_text("bootstrap", ["git", "-C", str(ctx.flasher_dir), "diff", "--exit-code",
                               "--quiet", "HEAD", "--", inst.FLASHER_SCRIPT_DIR])
    prepare_next(ctx)
    if profile["flow"] == "first-time":
        prepare_baseline(ctx, args.decrypted_dir)
    if args.confirm_write:
        # Building SHNGROOT can take minutes. Recheck the delivery just before device access.
        require(verify_delivery(delivery) == profile and
                inst.sha256_file(delivery / "delivery.json") == stamp["manifest_sha256"],
                "交付包在本地准备期间发生变化")
    return handoff(ctx, args)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    ap.add_argument("--delivery", type=Path, required=True, help="已解包的本次交付目录")
    ap.add_argument("--binding", type=Path, required=True, help="采集时保留在电脑上的绑定 JSON")
    ap.add_argument("--state-dir", type=Path, required=True, help="WSL 主目录下本次任务专用的新目录，续接复用")
    ap.add_argument("--flasher-dir", type=Path, help="已检出固定版本的本地目录，缺省时自动获取")
    ap.add_argument("--decrypted-dir", type=Path, help="首装缺少 SHNGROOT 时提供 OS 和 SystemOS 原始 DMG")
    ap.add_argument("--serial", help="指定本地 ADB 序列号")
    ap.add_argument("--check-device", action="store_true", help="另行只读核查设备")
    ap.add_argument("--confirm-write", action="store_true", help="明确允许本阶段的设备写入")
    ap.add_argument("--allow-p16-write", action="store_true", help="另行允许首次建立 SHNGROOT")
    ap.add_argument("--first-boot-done", action="store_true", help="确认已完成基线首次启动并回到 ColorOS")
    args = ap.parse_args(argv)
    if (args.allow_p16_write or args.first_boot_done) and not args.confirm_write:
        ap.error("写入附加选项需要 --confirm-write")
    try:
        return run(args)
    except (inst.OpdError, inst.menu.LayoutError, OSError, ValueError, KeyError, TypeError,
            RuntimeError, subprocess.SubprocessError) as exc:
        print(f"停止：{exc}", file=sys.stderr)
        return getattr(exc, "exit_code", 1)


if __name__ == "__main__":
    raise SystemExit(main())
