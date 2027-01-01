# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""Read-only layout inspection for OPD2515 FAT32 boot images, never an ADB client."""
from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
import tomllib
from pathlib import Path

TITLE = "iPad OS - v0.1.6.3"
PREVIOUS_TITLE = "iPad OS - v0.1.6.2"
REFERENCE_SHA256 = "47478ce34a2f5d86c2fc378efc2f6087c3650dff9ac1a81a0ba3ab19df3bef01"
AWEME_FLAGS = "agx-nmone=0 agx-nmv2=Aweme nm-disk-cache=0"
SIZE = 512 * 1024**2
BASE = "EFI/UniXNU/"
PAYLOAD = BASE + "Payloads/"
MENU = BASE + "unixnu.toml"
SUFFIXES = ("", ".adt", ".vroot", ".gpuaddon", ".trustcache")
NEXT = tuple("kernel-next.macho" + s for s in SUFFIXES)
STABLE = {PAYLOAD + "kernel-stable.macho" + s for s in SUFFIXES}
DEST = {name: PAYLOAD + name for name in NEXT}
DEST["unixnu.toml"] = MENU
FIXED = {"EFI/BOOT/BOOTAA64.EFI", BASE + "UniXNU.efi", BASE + "Drivers/DarwinBoot.efi",
         BASE + "IDENTITY.BIN", PAYLOAD + "scratch-data.img"}
SINGLE = FIXED | set(DEST.values())
DUAL = SINGLE | STABLE
TEMPLATES = {
    "single": "542ab1cbe6ca1d7e8195ae5b7417075e6c1179b6a73466e42901ed84b5b78652",
    "dual": "592f4e47285e0b7e0e4eaebe38fbfeb6b0b4762e5e411dcb8d417065de507b41",
}
PREVIOUS_TEMPLATES = {
    "single": "b1da74a920c1dc32787df1f4481e63f7d43c80e442b9d93a26f593f50a8fdd7d",
    "dual": "3f9946cdc804e44c7d241bbf5a92e43bdca3eaba6bcb8ea90a783595977741a4",
}
# Both first-boot menus default to Stable. Only the latter contains a manual INIT.
FIRST_BOOT = {
    "0920541e5c5a2256ab6fe86cef25f1c97b2a52ae2307d6ac35f37cb5fa892732",
    "30f1817a18815a93b3eeb83c182a63ee0d2fc7be0b55673d4600ece3cf1f0ccb",
}


class LayoutError(ValueError):
    pass


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def render(reference: bytes, layout: str = "single") -> bytes:
    """Derive the exact 0.1.6.3 menu, never editing a custom user menu."""
    if (not isinstance(reference, bytes) or sha(reference) != REFERENCE_SHA256
            or not isinstance(layout, str) or layout not in TEMPLATES):
        raise LayoutError("参考菜单或布局未知，停止生成 NEXT 包")
    # First derive the old, pinned layout. Preserve spacing, padding, and STABLE args.
    result = reference.replace(b"NEXT - iPadOS 27", PREVIOUS_TITLE.encode(), 1)
    result = result.replace(b"STABLE - iPadOS 27", b"STABLE", 1)
    if layout == "single":
        first = result.index(b"[[entry]]")
        second = result.index(b"[[entry]]", first + 1)
        result = result[:first] + result[second:]
    if sha(result) != PREVIOUS_TEMPLATES[layout]:
        raise LayoutError("旧版 NEXT 菜单校验不一致")
    cfg = tomllib.loads(result.decode())
    target, = [e for e in cfg["entry"] if e["id"] == "ipados-next"]
    args = target["args"] + " " + AWEME_FLAGS
    if len(args.encode("ascii")) >= 1020:
        raise LayoutError("NEXT 启动参数过长")
    result = result.replace(PREVIOUS_TITLE.encode(), TITLE.encode(), 1)
    result = result.replace(target["args"].encode(), args.encode(), 1)
    target.update(title=TITLE, args=args)
    if sha(result) != TEMPLATES[layout] or tomllib.loads(result.decode()) != cfg:
        raise LayoutError("NEXT 菜单校验不一致")
    return result


def layout(menu: bytes, names: set[str]) -> dict:
    """Accept only complete, known layouts. No custom arguments are discarded."""
    if names != SINGLE and names != DUAL:
        raise LayoutError("启动文件缺失、部分残留或存在额外文件，保留原盘并人工核对")
    try:
        cfg = tomllib.loads(menu.decode("utf-8"))
        entries = cfg["entry"]
        targets = [e for e in entries if e["id"] == "ipados-next"]
        if len(targets) != 1 or not isinstance(targets[0]["title"], str):
            raise LayoutError("缺少唯一 NEXT 入口或标题")
        title = targets[0]["title"]
        has_entry = any(e["id"] == "ipados-stable" for e in entries)
    except (KeyError, TypeError, UnicodeError, tomllib.TOMLDecodeError) as exc:
        raise LayoutError("菜单格式不受支持") from exc
    if has_entry and names != DUAL:
        raise LayoutError("STABLE 入口指向不存在的文件，停止自动更新")
    if sha(menu) in FIRST_BOOT:
        kind = "baseline"
    else:
        kind = "dual" if has_entry else "single"
        if title == TITLE:
            # The current title is only valid with the exact current arguments.
            expected = TEMPLATES[kind]
            normalized = menu
        else:
            # Only known historical title spellings may vary in a legacy menu.
            if title not in (PREVIOUS_TITLE, "0.1.6.2", "0.1.6.2 NEXT",
                             "51.7-ag01 NEXT", "NEXT - iPadOS 27"):
                raise LayoutError("自定义启动标题，停止自动覆盖")
            normalized = menu.replace(f'title = "{title}"'.encode(),
                                      f'title = "{PREVIOUS_TITLE}"'.encode(), 1)
            for old in (b"51.7 STABLE", b"STABLE - iPadOS 27"):
                normalized = normalized.replace(b'title = "' + old + b'"', b'title = "STABLE"', 1)
            expected = PREVIOUS_TEMPLATES[kind]
        if sha(normalized) != expected:
            raise LayoutError("菜单含未识别的配置或启动参数，停止自动覆盖")
    return {"layout": kind, "title": title, "files": len(names), "stable_entry": has_entry,
            "stable_files": len(names & STABLE), "default": cfg["boot"]["default"]}


def _read(cmd: list[str]) -> bytes:
    if not shutil.which(cmd[0]):
        raise LayoutError(f"需要 {cmd[0]}，请安装 mtools")
    proc = subprocess.run(cmd, capture_output=True, timeout=90)
    if proc.returncode:
        raise LayoutError(f"{cmd[0]} 读取启动分区镜像失败")
    return proc.stdout


def inspect(image: Path) -> tuple[dict, dict[str, str]]:
    """No mounts, no writes. Reject partial backups, stale files and unknown paths."""
    if image.is_symlink() or not image.is_file() or image.stat().st_size != SIZE:
        raise LayoutError("需要完整的 512 MiB p17 镜像")
    with image.open("rb") as f:
        h = f.read(512)
        if (h[82:90] != b"FAT32   " or h[510:] != b"\x55\xaa" or
                int.from_bytes(h[11:13], "little") != 4096 or h[13] != 1 or h[16] != 2 or
                int.from_bytes(h[32:36], "little") * 4096 != SIZE):
            raise LayoutError("启动分区 FAT32 几何不匹配")
        offset = int.from_bytes(h[14:16], "little") * 4096
        size = int.from_bytes(h[36:40], "little") * 4096
        if offset < 4096 or not 0 < size <= 4 * 1024**2 or offset + 2*size >= SIZE:
            raise LayoutError("FAT 范围异常")
        f.seek(offset)
        if f.read(size) != f.read(size):
            raise LayoutError("两份 FAT 不一致")
    path = str(image.resolve())
    listing = _read(["mdir", "-i", path, "-a", "-b", "-s", "::/"]).decode().splitlines()
    files = [p.removeprefix("::/") for p in listing if not p.endswith("/")]
    if len(files) != len(set(files)) or set(files) not in (SINGLE, DUAL):
        raise LayoutError("仅支持完整的 11 或 16 文件布局，未改动设备")
    digests = {}
    for name in files:
        data = _read(["mcopy", "-i", path, "::/" + name, "-"])
        if not data:
            raise LayoutError(f"启动文件为空: {name}")
        if name == MENU:
            info = layout(data, set(files))
        digests[name] = sha(data)
    return info, digests


def expected_files(before: dict[str, str], package: dict[str, str]) -> dict[str, str]:
    if set(before) not in (SINGLE, DUAL) or set(package) != set(DEST):
        raise LayoutError("前后清单结构错误")
    if any(not re.fullmatch("[0-9a-f]{64}", value) for value in package.values()):
        raise LayoutError("更新文件摘要无效")
    return {**before, **{path: package[name] for name, path in DEST.items()}}
