# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""Strict interchange format for OPD2515 personal builds. Contains no device I/O."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import stat
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "skills/opd2515-ipados27-install/scripts"))
import opd2515_oneclick_install as installer

FW = {
    "gpu-firmware/gen80900_gmu.bin", "gpu-firmware/gen80900_sqe.fw",
    "gpu-firmware/gen80900_zap.mbn", "wifi-bdf/bdwlan.elf", "wifi-bdf/regdb.bin",
    "video-firmware/vpu40_1v.mbn", "sensors-registry/sensors_registry.bin",
}
NEXT = set(installer.menu.DEST) | {"SHA256SUMS.txt"}
FIRST = {"kernel-stable.macho" + ext for ext in installer.menu.SUFFIXES} | {
    "UniXNU.efi", "DarwinBoot.efi", "scratch-data.img", "unixnu.toml", "SHA256SUMS.txt"}
HEADERS = {"vroot/" + name + "/manifest.header.bin" for name in ("OS", "SystemOS")}
INPUT = FW | {"request.json"}
MIB = 1024 ** 2
# Previous revisions used the same version but different archives and licensing metadata.
SCHEMA = "opd2515-personal-24A446-r3"
ARCHIVE = "opd2515-ipados-lab-0.1.6.3-r3.tar.gz"


def require(ok, why):
    if not ok:
        raise ValueError(why)


def release_digest():
    """Only Git checkouts pin the final tarball. Never trust a downloaded sidecar."""
    pin = ROOT / "tools/cloud19/release.sha256"
    require(pin.is_file() and not pin.is_symlink() and pin.stat().st_size < 256,
            "Missing source pin. Use the r3 main checkout")
    match = re.fullmatch(r"([0-9a-f]{64})  " + re.escape(ARCHIVE) + r"\n?", pin.read_text("ascii"))
    require(match and int(match[1], 16), "Unexpected public source pin")
    require(ARCHIVE == f"opd2515-ipados-lab-{installer.SKILL_VERSION}-{installer.INSTALLER_REVISION}.tar.gz",
            "Cloud sources do not match the installer")
    return match[1]


def check_profile(p):
    require(isinstance(p, dict) and set(p) == {
        "flow", "sku", "data_gib", "shngroot_present", "request_id"}, "Invalid request fields")
    require(p["flow"] in ("first-time", "upgrade") and p["sku"] in ("256GB", "512GB")
            and type(p["data_gib"]) is int and type(p["shngroot_present"]) is bool
            and (p["flow"] != "upgrade" or p["shngroot_present"])
            and isinstance(p["request_id"], str) and re.fullmatch("[0-9a-f]{32}", p["request_id"]),
            "Invalid device profile or missing installation")
    installer.validate_data_gib(p["data_gib"], p["sku"], None, p["flow"] == "upgrade")


def expected(profile):
    check_profile(profile)
    paths = {"esp-update/" + n for n in NEXT}
    if profile["flow"] == "first-time":
        paths.update("first-time-kit/" + n for n in FIRST)
        if not profile["shngroot_present"]:
            paths.update(HEADERS)
    return paths


def digest(path):
    return installer.sha256_file(path)


def exact_files(root, allowed):
    require(root.is_dir() and not root.is_symlink(), "Expected a real directory")
    dirs = {str(p) for n in allowed for p in Path(n).parents if str(p) != "."}
    found = set()
    for path in root.rglob("*"):
        rel = path.relative_to(root).as_posix()
        require(not path.is_symlink(), "Link in package")
        if path.is_dir():
            require(rel in dirs, "Unexpected directory")
            continue
        require(rel in allowed and path.is_file() and path.stat().st_nlink == 1 and
                0 < path.stat().st_size <= 256*MIB, "Unexpected, linked or empty file")
        found.add(rel)
    require(found == allowed, "Incomplete package")


def zip_files(root, dest, allowed):
    exact_files(root, allowed)
    with zipfile.ZipFile(dest, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=2) as z:
        for n in sorted(allowed):
            z.write(root / n, n)


def unpack(src, dest, *, request):
    """No extractall, external modes, links, duplicate entries or unbounded expansion."""
    limit = (64 if request else 700) * MIB
    require(src.is_file() and not src.is_symlink() and src.stat().st_size <= limit, "Bad archive")
    with zipfile.ZipFile(src) as z:
        items = z.infolist()
        names = {i.filename for i in items}
        require(len(names) == len(items) and sum(i.file_size for i in items) <= limit,
                "Duplicate file or archive too large")
        for info in items:
            kind = stat.S_IFMT(info.external_attr >> 16)
            require(kind in (0, stat.S_IFREG) and 0 < info.file_size <= 256*MIB
                    and info.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED),
                    "Non-regular or unsupported archive member")
        if request:
            allowed = INPUT
        else:
            require("delivery.json" in names and z.getinfo("delivery.json").file_size < 32768,
                    "Missing delivery manifest")
            allowed = expected(json.loads(z.read("delivery.json"))["profile"]) | {"delivery.json"}
        require(names == allowed, "File list does not match this operation")
        dest.mkdir(mode=0o700)
        for n in sorted(allowed):
            path = dest / n
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with z.open(n) as source, path.open("xb") as target:
                shutil.copyfileobj(source, target)
    exact_files(dest, allowed)


def verify_delivery(path):
    manifest = path / "delivery.json"
    require(not path.is_symlink() and not manifest.is_symlink() and manifest.is_file()
            and manifest.stat().st_size < 32768, "No valid delivery manifest")
    data = json.loads(manifest.read_bytes())
    require(set(data) == {"schema", "profile", "files", "version", "revision"} and
            data["schema"] == SCHEMA and data["version"] == installer.SKILL_VERSION and
            data["revision"] == installer.INSTALLER_REVISION,
            "Different version or format")
    profile = data["profile"]
    paths = expected(profile)
    exact_files(path, paths | {"delivery.json"})
    require(data["files"] == {n: digest(path / n) for n in paths}, "Delivery digest mismatch")
    for folder, names in (("esp-update", NEXT), ("first-time-kit", FIRST)):
        directory = path / folder
        if not directory.exists():
            continue
        lines = (directory / "SHA256SUMS.txt").read_text().splitlines()
        require(sorted(lines) == sorted(data["files"][folder + "/" + n] + "  " + n
                                         for n in names - {"SHA256SUMS.txt"}), "Bad kit checksums")
    require(digest(path / "esp-update/unixnu.toml") == installer.menu.TEMPLATES["single"],
            "Unexpected NEXT menu")
    if profile["flow"] == "first-time":
        ref = ROOT / "reference/unixnu.toml"
        require(digest(ref) == installer.REFERENCE_MENU_SHA256, "Invalid reference menu")
        menu = installer.make_first_boot_toml(ref.read_text(), not profile["shngroot_present"])
        require((path / "first-time-kit/unixnu.toml").read_bytes() == menu.encode(),
                "First-boot menu does not match device state")
    return profile


def seal_delivery(root, profile):
    names = expected(profile)
    exact_files(root, names)
    with (root / "delivery.json").open("x") as f:
        json.dump({"schema": SCHEMA, "version": installer.SKILL_VERSION,
                   "revision": installer.INSTALLER_REVISION, "profile": profile,
                   "files": {n: digest(root/n) for n in sorted(names)}}, f, sort_keys=True)
    verify_delivery(root)
