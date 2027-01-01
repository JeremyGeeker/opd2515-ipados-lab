#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""Prepare a local, opt-in nt04 RAM image for a verified v0.1.6.2 installation.

No USB, network, flashing, or on-device cleanup. Keep all
inputs and the output private. Only use your own known-good OPD2515 images.
"""
import argparse
import contextlib
import hashlib
import io
import os
from pathlib import Path
import plistlib
import re
import runpy
import struct
import subprocess
import sys
import tempfile
import tomllib

FLAGS = ("agx-nmone=0", "agx-nmv2=Aweme", "nm-disk-cache=0")
TITLE = "iPad OS - v0.1.6.3"
KERNEL = "Payloads/kernel.macho"
ADDON = KERNEL + ".gpuaddon"
TRUST = KERNEL + ".trustcache"
CONF = "unixnu.toml"
ROOT = "::/EFI/UniXNU/"
NAMES = {CONF, KERNEL, ADDON, TRUST, KERNEL + ".adt", KERNEL + ".vroot",
         "Payloads/scratch-data.img", "IDENTITY.BIN", "Drivers/DarwinBoot.efi"}
PLUGIN = "NMAdrenoMetal"
PREFIX = f"addons/{PLUGIN}.bundle/"
MODES = {PLUGIN: 0o755, "Info.plist": 0o644, "_CodeSignature/CodeResources": 0o644}
TOOLS = {
    "scripts/pack_bootimg.py": "0262a7ca1dc59b5b91ddc3ade1a3185c5c9b9570e9133c0465ac10dde9210ad2",
    "work/UniXNU/scripts/addon-add-dir.py": "1786f7d73d3a5c180c659019a42b8dd1262ebc4f24a35d0b13d203363e455417",
    "work/UniXNU/scripts/trust-append-module.py": "5de6c87ea926e2c9b6eefba8ecf643dec656e693d24aa51d7c06f7fb0e57fa4d",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def file_bytes(path):
    require(path.is_file() and not path.is_symlink(), "regular local files required")
    return path.read_bytes()


def menu(raw):
    doc = tomllib.loads(raw.decode())
    entries = [e for e in doc["entry"] if e["type"] == "xnu"]
    require(len(entries) == 1 and doc["boot"] == {"default": "xnu", "timeout": 3},
            "expected a single xnu RAM entry and a 3-second timer")
    entry = entries[0]
    require(entry["id"] == "xnu" and entry["path"] == KERNEL and
            sum(e["id"] == "xnu" for e in doc["entry"]) == 1, "unexpected RAM layout")
    old = entry["args"]
    parts = old.split()
    require(old == " ".join(parts) and all(re.fullmatch(
        r"[A-Za-z0-9_.-]+(=[A-Za-z0-9_.,/:=-]+)?", p) for p in parts), "noncanonical args")
    keys = [p.partition("=")[0] for p in parts]
    require(all(keys.count(k) == 1 and f"{k}={v}" in parts
                for k, v in (("data-persist", 2), ("gpu-addon", 1))),
            "requires persistent Data and an enabled GPU addon")
    require(not any(k.lstrip("-").startswith(("agx-nm", "nm-disk-cache", "data-reset"))
                    for k in keys), "reset flag or existing driver override")
    args = " ".join([*parts, *FLAGS])
    require(len(args.encode("ascii")) <= 1000, "command line too long")
    title = entry["title"]
    require(title and raw.count(old.encode()) == raw.count(title.encode()) == 1,
            "ambiguous title or arguments")
    edited = raw.replace(old.encode(), args.encode()).replace(title.encode(), TITLE.encode())
    entry.update(title=TITLE, args=args)
    require(tomllib.loads(edited.decode()) == doc, "unrelated menu change")
    return edited


def bundle(path):
    require(path.name == PLUGIN + ".bundle" and path.is_dir() and not path.is_symlink(),
            "wrong bundle directory")
    items = {p.relative_to(path).as_posix(): p for p in path.rglob("*")}
    require(set(items) == set(MODES) | {"_CodeSignature"} and
            not any(p.is_symlink() for p in items.values()), "unexpected plugin content")
    files = [(PREFIX + key, mode, file_bytes(items[key])) for key, mode in MODES.items()]
    info = plistlib.loads(files[1][2])
    require(info["CFBundleExecutable"] == PLUGIN and info["CFBundleShortVersionString"] == "0.1.6.3"
            and info["MetalPluginClassName"] == "NMAdrenoMetalDevice", "wrong driver")
    subprocess.run(["codesign", "--verify", "--strict", path], check=True)
    detail = subprocess.check_output(["codesign", "--display", "--verbose=4", path],
                                     stderr=subprocess.STDOUT, text=True)
    match = re.search(r"^CDHash=([a-f0-9]{40})$", detail, re.M)
    require(match and "Identifier=local.a829.NMAdrenoMetal\n" in detail
            and "Page size=4096\n" in detail, "check local signing settings")
    return files, match[1]


def merge_addon(source, dest, extra, helper, *, base_count=98):
    # Historical RAM builds use 98 files. Formal installs also accept the
    # clean 96-file profile after checking its required contents.
    require(base_count in (96, 98) and len(extra) == 3, "unexpected profile")
    old = file_bytes(source)
    require(old[:24] == struct.pack("<8sIIQ", b"NGPUADD2", base_count, 0, len(old)),
            "unexpected base layout")
    before = helper["read"](source)
    names = {name.casefold() for name, _, _ in before}
    require(len(names) == len(before) == base_count and "addons/nativeadrenometal.publish" in names
            and not any((n + "/").startswith(PREFIX.casefold()) for n in names),
            "ambiguous addon or plugin already present")
    delta = dest.with_suffix(".delta")
    helper["write"](delta, extra)
    # Preserve even the original compression and padding of the existing files.
    records = old[24:] + delta.read_bytes()[24:]
    dest.write_bytes(struct.pack("<8sIIQ", b"NGPUADD2", base_count + len(extra), 0, 24 + len(records)) + records)
    require(helper["read"](dest) == before + extra, "addon readback mismatch")


def modules(data):
    count, = struct.unpack_from("<I", data)
    require(0 < count < 256, "unexpected module count")
    offsets = [*struct.unpack_from(f"<{count}I", data, 4), len(data)]
    require(offsets[0] == 4 * (count + 1) and offsets == sorted(set(offsets)), "bad module table")
    return [data[a:b] for a, b in zip(offsets, offsets[1:])]


def inventory(fat):
    paths = subprocess.check_output(["mdir", "-i", fat, "-a", "-b", "-s", "::/"],
                                    text=True).splitlines()
    files = [p for p in paths if not p.endswith("/")]
    require(len(files) == len(NAMES) and set(files) == {ROOT + n for n in NAMES},
            "unexpected payload inventory")
    return {n: sha(read_entry(fat, n)) for n in NAMES}


def read_entry(fat, name):
    return subprocess.check_output(["mcopy", "-i", fat, ROOT + name, "-"])


def unpack(image, tmp):
    require(image.is_file() and not image.is_symlink() and
            4096 < image.stat().st_size < 256 * 1024**2, "expected a local RAM boot image")
    with image.open("rb") as f:
        h = f.read(4096)
        k, addr, n, ram, second, _, tags, page, ver = struct.unpack_from("<9I", h, 8)
        offset = 4096 + (k + 4095) // 4096 * 4096
        require(h[:8] == b"ANDROID!" and k > 0 and offset + n == image.stat().st_size
                and (addr, ram, second, tags, page, ver) ==
                (0x10008000, 0x11000000, 0, 0x10000100, 4096, 0)
                and not any(h[64:576]) and not any(h[608:1632]), "unsupported RAM header")
        efi = tmp / "UniXNU.efi"
        efi.write_bytes(f.read(k))
        f.seek(offset)
        fat = tmp / "payload.fat"
        fat.write_bytes(f.read())
    return efi, fat, offset


def prepare(opts, tmp):
    pack, addon, sign = (opts.work / name for name in TOOLS)
    for name, digest in TOOLS.items():
        require(sha(file_bytes(opts.work / name)) == digest, "upstream tool mismatch: " + name)
    extra, cdhash = bundle(opts.bundle)
    efi, fat, offset = unpack(opts.base, tmp)
    before = inventory(fat)
    require(b"a37fbc5a-ag01" in read_entry(fat, KERNEL), "expected ag01 RAM baseline")
    kernel = file_bytes(opts.kernel)
    require(kernel[:4] == b"\xcf\xfa\xed\xfe" and b"a37fbc5a-nt04" in kernel and
            b"agx: nmv2 route selected" in kernel, "expected nt04 kernel")
    new = {n: tmp / Path(n).name for n in (CONF, KERNEL, ADDON, TRUST)}
    new[KERNEL].write_bytes(kernel)
    new[CONF].write_bytes(menu(read_entry(fat, CONF)))
    old_addon, old_trust = tmp / "base.addon", tmp / "base.trust"
    old_addon.write_bytes(read_entry(fat, ADDON))
    old_trust.write_bytes(read_entry(fat, TRUST))
    merge_addon(old_addon, new[ADDON], extra, runpy.run_path(str(addon)))
    subprocess.run([sys.executable, "-B", sign, old_trust, new[TRUST], cdhash],
                   check=True, stdout=subprocess.DEVNULL)
    before_modules = modules(old_trust.read_bytes())
    after = modules(new[TRUST].read_bytes())
    require(after[:-1] == before_modules and len(after[-1]) == 48 and
            after[-1][20:] == struct.pack("<I", 1) + bytes.fromhex(cdhash) + bytes((2, 0, 0, 0)),
            "unexpected local signing manifest change")
    for name, path in new.items():
        subprocess.run(["mcopy", "-o", "-i", fat, path, ROOT + name], check=True)
    result = tmp / "nt04.img"
    with contextlib.redirect_stdout(io.StringIO()):
        runpy.run_path(str(pack))["pack_and_verify"](
            efi, fat, result, 0x10000000, 0x8000, 0x01000000, 0x100, "")
    verify = tmp / "verify"
    verify.mkdir()
    stub, readback, end = unpack(result, verify)
    require(end == offset and stub.read_bytes() == efi.read_bytes(), "EFI changed")
    expected = {**before, **{n: sha(p.read_bytes()) for n, p in new.items()}}
    require(inventory(readback) == expected, "packed image failed readback")
    result.chmod(0o600)
    os.link(result, opts.output)  # Atomic and refuses any existing destination.
    print("nt04 RAM image verified. 98 originals + 3 plugin files. Route: Aweme.")
    print("Local SHA-256", sha(result.read_bytes()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("work", "base", "kernel", "bundle", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    opts = parser.parse_args()
    if not __debug__ or opts.output.exists() or opts.output.is_symlink():
        parser.error("checks must be enabled and output must be new")
    os.umask(0o077)
    with tempfile.TemporaryDirectory(dir=opts.output.parent) as d:
        prepare(opts, Path(d))


if __name__ == "__main__":
    main()
