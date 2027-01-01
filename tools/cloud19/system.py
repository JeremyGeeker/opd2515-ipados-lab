#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""WSL 本地准备 OPD2515 的 24A446 系统镜像。只处理用户提供的原版 IPSW。"""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

# Original iPad17,1 … iPad17,4 27.0.1 (24A446) restore ZIP. Pinning the whole
# file also authenticates BuildManifest.plist and both named ZIP members.
IPSW_BYTES = 11_654_176_243
IPSW_SHA256 = "fa93b653cc03c80ee5009302545479cb3b0f7bbaaa43f43a25e70cc328575b7a"
# UniXNU profiles/os/ipados-27.0.1-24A446/profile.toml [root].
IMAGES = (
    ("043-68950-668.dmg.aea", "OS.dmg",
     "8a12cdad43f8f0d33dadcf01a800a560222baf40c05f71374c460ba57ba3a739"),
    ("043-69086-713.dmg.aea", "SystemOS.dmg",
     "d5b4873d35c85f96eaafaa31c59602b485afe33b5067eff1af67ba31204cdb4a"),
)
MIN_FREE = 20 * 1024**3  # Process the larger member first, one archive at a time.


def prepare(ipsw: Path, output: Path) -> None:
    """Convert both members in private staging, publish only verified images."""
    if sys.version_info < (3, 11):
        raise ValueError("需要 Python 3.11 或更高版本")
    if not ipsw.is_file() or ipsw.stat().st_size != IPSW_BYTES:
        raise ValueError("需要本地原版 iPadOS 27.0.1 (24A446) iPad17,3 IPSW，文件不存在或大小不符")
    if output.exists() or output.is_symlink():
        raise ValueError("输出目录必须是尚不存在的新路径")
    parent = output.parent.resolve(strict=True)
    if not parent.is_dir() or any(parent.is_relative_to(d) for d in ("/dev", "/proc", "/sys")):
        raise ValueError("请在本地普通目录下准备镜像")
    if shutil.disk_usage(parent).free < MIN_FREE:
        raise ValueError("准备系统镜像需要至少 20 GiB 可用空间，后续组装还需另留约 15 GiB")
    tool = shutil.which("ipsw")
    if not tool:
        raise ValueError("找不到 blacktop/ipsw，请在 WSL 中安装 Linux 版并检查 PATH")
    tool = str(Path(tool).resolve())

    print("核对 24A446 IPSW 整包 SHA-256 …", flush=True)
    with ipsw.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != IPSW_SHA256:
            raise ValueError("整包 SHA-256 不符，已停止。请检查原版 IPSW 的版本和完整性")
        source.seek(0)
        with zipfile.ZipFile(source) as archive, tempfile.TemporaryDirectory(
            prefix=".opd-system-", dir=parent
        ) as scratch:
            staging = Path(scratch)
            ready = staging / "verified"
            ready.mkdir(mode=0o700)
            for member, name, expected in IMAGES:
                print(f"准备并校验 {name} …", flush=True)
                entries = [i for i in archive.infolist() if Path(i.filename).name == member]
                if len(entries) != 1:
                    raise ValueError(f"IPSW 中的 {name} 成员缺失或重复")
                packed = staging / member
                with archive.open(entries[0]) as src, packed.open("xb") as dst:
                    shutil.copyfileobj(src, dst, length=4 * 1024**2)
                # Use the upstream conversion as-is. Keep its output private.
                proc = subprocess.run(
                    [tool, "fw", "aea", member, "--output", "."], cwd=staging,
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                packed.unlink()
                image = packed.with_suffix("")
                if proc.returncode or image.is_symlink() or not image.is_file():
                    raise ValueError(
                        f"ipsw 未能生成 {name}。请检查工具版本、联网条件与可用空间，"
                        "或将已备妥的同版原始镜像目录直接交给 --decrypted-dir"
                    )
                with image.open("rb") as raw:
                    if hashlib.file_digest(raw, "sha256").hexdigest() != expected:
                        raise ValueError(f"{name} SHA-256 与上游 24A446 配置不符，已停止")
                image.chmod(0o600)
                image.rename(ready / name)
            if output.exists() or output.is_symlink():
                raise ValueError("输出路径已被占用，已停止")
            ready.rename(output)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ipsw", type=Path, required=True, help="本地原版 24A446 IPSW")
    parser.add_argument("--output", type=Path, required=True, help="新目录，父目录需已存在")
    args = parser.parse_args()
    try:
        prepare(args.ipsw, args.output)
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        print(f"系统镜像准备失败，{exc}", file=sys.stderr)
        return 1
    print("OS.dmg 和 SystemOS.dmg 校验通过。下一步将此目录传给 --decrypted-dir。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
