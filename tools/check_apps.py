#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""只读分析 OPD2515 的预装应用挂载与 LaunchServices 日志。"""
import argparse
import re
import sys
from collections.abc import Iterable

# 仅接受完整事件。拒绝嵌在聊天内容、命令回显或带附加字段的行。
PREFIX = re.compile(r"^(?:\[\s*[0-9]{1,10}(?:\.[0-9]{1,9})?\]\s+)?(?:kernel:\s+)?")
OLD = re.compile(r"\[ls-store\] dropped ([0-9]{1,4}) caches across ([0-9]{1,3}) containers")
NEW = re.compile(r"\[opd-apps\] union_stage=([0-5]) union_status=(-?[0-9]{1,4}) ls_status=(-?[0-9]{1,7})")
UPTIME = re.compile(r"\[sys\] (?:health: uptime=([0-9]{1,20})ms|snap: uptime_ms=([0-9]{1,20}))(?:\s|$)")


def cache_report(dropped: int, scanned: int) -> str:
    # Build #51.7 每个父目录最多查 128 个容器，每个容器最多检查 8 个文件。
    if scanned > 3 * 128 or dropped > 8 * scanned:
        return "计数超过此版本的扫描范围，无法判断缓存状态。"
    return f"LaunchServices 扫描了 {scanned} 个容器，移除 {dropped} 个缓存文件。"


def summarize(lines: Iterable[str]) -> str:
    """仅采用最后一条完整记录，绝不跨行拼接挂载和缓存结论。"""
    last = None
    count = 0
    uptime = None
    for raw in lines:
        line = PREFIX.sub("", raw.strip(), count=1)
        if line.startswith("Darwin Kernel Version "):
            last, count, uptime = None, 0, None
            continue
        tick = UPTIME.match(line)
        if tick:
            now = int(tick[1] or tick[2])
            if uptime is not None and now < uptime:
                last, count = None, 0
            uptime = now
            continue
        match = NEW.fullmatch(line) or OLD.fullmatch(line)
        if match:
            count += 1
            last = tuple(map(int, match.groups()))
        elif line.startswith(("[opd-apps]", "[ls-store]")):
            last = None  # 最新标记损坏时不能借用更早的结果
    if last is None:
        return "未找到可用的完整标记，无法判断应用挂载或缓存状态。"
    result = [f"识别到 {count} 条完整记录，仅解释最后一条。日志可能来自不同启动。"]
    if len(last) == 2:
        dropped, scanned = last
        result.append("这条旧格式记录只包含缓存信息，无法判断应用挂载状态。")
        result.append(cache_report(dropped, scanned))
    else:
        stage, status, ls = last
        if (stage, status) == (5, 0):
            result.append("挂载检查通过，设置和天气的应用信息文件在检查时均可见。")
        else:
            result.append(f"挂载检查未确认成功（阶段 {stage}，状态 {status}）。")
        if ls == -2:
            result.append("检测到旧标记，跳过 LaunchServices 缓存清理。不能判断缓存是否有效。")
        elif ls >= 0:
            dropped, scanned = divmod(ls, 1000)
            result.append(cache_report(dropped, scanned))
        else:
            result.append(f"无法确认缓存清理结果（状态 {ls}）。")
    result.append("这些记录无法证明应用已注册或图标已显示，请在 App 资源库搜索「天气」。")
    return "\n".join(result)


class SafeParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        # argparse 的默认错误可能包含用户传入的完整路径。
        self.exit(2, "参数错误，请提供一份日志或使用标准输入。\n")


def main() -> int:
    parser = SafeParser(description=__doc__)
    parser.add_argument("log", nargs="?", default="-", help="本地日志，省略或使用 - 从标准输入读取")
    args = parser.parse_args()
    try:
        if args.log == "-":
            report = summarize(sys.stdin)
        else:
            with open(args.log, encoding="utf-8-sig", errors="replace") as stream:
                report = summarize(stream)
    except (OSError, UnicodeError, ValueError):
        print("无法读取日志，请检查文件及读取权限。", file=sys.stderr)
        return 2
    print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
