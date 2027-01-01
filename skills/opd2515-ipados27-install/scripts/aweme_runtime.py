# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""Build the r2 Aweme driver on Mac and verify NEXT on any host, without USB."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import plistlib
import runpy
import struct
import subprocess
import sys
import tempfile
from xml.parsers.expat import ExpatError
import zlib

A829 = ("https://github.com/Weverses/NativeMetal-A829.git",
        "9f2197324cabb64b8ae1f18028b92e6d210c0b8f")
MESA = ("https://gitlab.freedesktop.org/mesa/mesa.git",
        "1b7dfc3d56f45fedf0c2c76cf12c6804b3c45e49")
PLUGIN = "NMAdrenoMetal"
IDENTIFIER = "local.a829.NMAdrenoMetal"
PREFIX = "addons/NMAdrenoMetal.bundle/"
INFO, RESOURCES = "Info.plist", "_CodeSignature/CodeResources"
MODES = {PLUGIN: 0o755, INFO: 0o644, RESOURCES: 0o644}
ADDON, TRUST = "appsync-addon.bin", "appsync-owner-trust.bundle"


def require(condition, message):
    if not condition:
        raise ValueError(message)


# Stock builds omit the two optional development helpers. Never create
# or remove those files here. Preserve the exact input inventory instead.
REQUIRED_BASE = frozenset({
    "addons/NativeAdrenoMetal.publish",
    "addons/NativeAdrenoMetal.bundle/Info.plist",
    "addons/NativeAdrenoMetal.bundle/NativeAdrenoMetal",
    "addons/NativeAdrenoMetal.bundle/_CodeSignature/CodeResources",
    "addons/NativeAdrenoMetal.bundle/libvulkan_freedreno.dylib",
    "xpc/launchd.plist", "xpc/launchd.plist.sig",
    "lib/libunixnu_apple_auth_store.dylib", "bin/unixnu-anisetted",
    "bin/unixnu-nacd", "bin/unixnu-sapd",
    "bin/unixnu-fp-engines/libCoreFP.so", "bin/unixnu-fp-engines/libstoreapi.so",
    "bin/unixnu-fp-engines/AOSKit_x86_64.zlib", "bin/GKCentralCache.momd/GKCentralCache.mom",
    "bin/GKCentralCache.momd/GKCentralCache.omo", "bin/GKCentralCache.momd/VersionInfo.plist",
})
OPTIONAL_PAIR = {"sbin/opd-debugd", "sbin/opd-debug-exec"}


def _base(names):
    helpers = names & OPTIONAL_PAIR
    require(REQUIRED_BASE <= names and (not helpers or helpers == OPTIONAL_PAIR)
            and len(names) == 96 + len(helpers), "unexpected ag01 base inventory")


def _plugin(data: bytes) -> dict[str, bytes]:
    """Read just the appended records. Do not extract archive paths on the host."""
    magic, count, reserved, length = struct.unpack_from("<8sIIQ", data)
    require(magic == b"NGPUADD2" and not reserved and length == len(data) and count in (99, 101),
            "expected a verified ag01 base plus 3 A829 files")
    names, base_names, files = set(), set(), {}
    pos = 24
    for index in range(count):
        n, mode, size, compressed = struct.unpack_from("<IIQQ", data, pos)
        pos += 24
        require(1 < n <= 4096 and data[pos + n - 1:pos + n] == b"\0", "invalid addon path")
        name = data[pos:pos + n - 1].decode("utf-8")
        key = name.casefold()
        require(key not in names and "\0" not in name, "duplicate or invalid addon path")
        names.add(key)
        pos += (n + 7) & ~7
        start, pos = pos, pos + ((compressed + 7) & ~7)
        require(0 < compressed and pos <= len(data), "truncated addon")
        require(not name.startswith("/") and not set(name.split("/")) & {"", ".", ".."},
                "invalid relative path")
        if index < count - 3:
            base_names.add(name)
            require(not (key + "/").startswith(PREFIX.casefold()), "A829 in base addon")
            continue
        leaf = name.removeprefix(PREFIX)
        require(name.startswith(PREFIX) and MODES.get(leaf) == mode, "wrong A829 file or mode")
        require(0 < size <= (128 << 20 if leaf == PLUGIN else 1 << 20), "wrong A829 size")
        reader = zlib.decompressobj()
        body = reader.decompress(data[start:start + compressed], size + 1)
        require(len(body) == size and reader.eof and not reader.unused_data, "bad A829 record")
        files[leaf] = body
    _base(base_names)
    require(pos == len(data) and "addons/nativeadrenometal.publish" in names and
            files.keys() == MODES.keys(), "incomplete addon")
    return files


def _driver_digest(files: dict[str, bytes]) -> bytes:
    """Match the embedded arm64e CodeDirectory and its file hashes, also on WSL."""
    info = plistlib.loads(files[INFO])
    require(isinstance(info, dict) and info.get("CFBundleIdentifier") == IDENTIFIER and
            info.get("CFBundleExecutable") == PLUGIN and info.get("CFBundleShortVersionString") == "0.1.6.3"
            and info.get("MetalPluginClassName") == "NMAdrenoMetalDevice", "wrong A829 Info.plist")
    image = files[PLUGIN]
    magic, cpu, subtype, kind, count, length = struct.unpack_from("<6I", image)
    require((magic, cpu, subtype & 0xffffff, kind) == (0xfeedfacf, 0x100000c, 2, 8)
            and count <= length // 8 and 32 + length < len(image), "expected arm64e bundle")
    pos = 32
    signature = None
    for _ in range(count):
        cmd, size = struct.unpack_from("<II", image, pos)
        require(8 <= size <= 32 + length - pos, "bad load command")
        if cmd == 0x1d:  # LC_CODE_SIGNATURE
            require(signature is None and size == 16, "ambiguous driver signature")
            offset, total = struct.unpack_from("<II", image, pos + 8)
            require(32 + length <= offset and offset + total <= len(image), "bad signature range")
            signature = image[offset:offset + total]
        pos += size
    require(pos == 32 + length and signature, "missing driver signature")
    magic, n, count = struct.unpack_from(">III", signature)
    require(magic == 0xfade0cc0 and 12 + 8 * count <= n <= len(signature), "bad signature table")
    slots = [struct.unpack_from(">II", signature, 12 + 8 * i) for i in range(count)]
    dirs = [start for kind, start in slots if kind == 0]
    require(len(dirs) == 1, "missing or ambiguous CodeDirectory")
    start = dirs[0]
    magic, length, _, _, hashes, ident, special, pages, limit, width, alg, _, page = (
        struct.unpack_from(">9I4B", signature, start))
    require(magic == 0xfade0c02 and start + length <= n and (width, alg, page) == (32, 2, 12)
            and special >= 3 and hashes >= special * width and hashes + pages * width <= length
            and limit == offset and pages == (limit + 4095) // 4096, "bad driver CodeDirectory")
    directory = signature[start:start + length]
    require(directory[ident:].startswith(IDENTIFIER.encode() + b"\0"), "wrong signed driver")
    for i, data in ((-1, files[INFO]), (-3, files[RESOURCES])):
        at = hashes + i * width
        require(directory[at:at + width] == hashlib.sha256(data).digest(), "changed driver resources")
    for i in range(pages):
        at = hashes + i * width
        chunk = image[i * 4096:min(limit, (i + 1) * 4096)]
        require(directory[at:at + width] == hashlib.sha256(chunk).digest(), "changed driver code")
    return hashlib.sha256(directory).digest()[:20]


def validate(addon: bytes, trust: bytes) -> str:
    """Require the plugin and matching final module, even if all outer hashes agree."""
    try:
        digest = _driver_digest(_plugin(addon))
        count, = struct.unpack_from("<I", trust)
        require(1 < count < 256, "missing driver module")
        offsets = [*struct.unpack_from(f"<{count}I", trust, 4), len(trust)]
        require(offsets[0] == (count + 1) * 4 and offsets == sorted(set(offsets)),
                "bad module table")
        last = trust[offsets[-2]:]
        require(len(last) == 48 and last[20:] == struct.pack("<I", 1) + digest + bytes((2, 0, 0, 0)),
                "driver module mismatch")
        return digest.hex()
    except (struct.error, zlib.error, plistlib.InvalidFileException, ExpatError, TypeError, OverflowError) as exc:
        raise ValueError("malformed A829 payload") from exc


def assemble(root: Path, unixnu: Path, bundle: Path, addon: Path, trust: Path, output: Path):
    """Use the existing Mac verifier, addon merger and pinned upstream module tool."""
    require(__debug__, "run with Python checks enabled")
    nt = runpy.run_path(str(root / "tools/nt04/prepare.py"))
    add, append = (unixnu / "scripts" / name for name in
                   ("addon-add-dir.py", "trust-append-module.py"))
    for helper in (add, append):
        key = "work/UniXNU/scripts/" + helper.name
        require(nt["sha"](nt["file_bytes"](helper)) == nt["TOOLS"][key],
                "upstream tool mismatch: " + helper.name)
    try:
        extra, signed = nt["bundle"](bundle)
        original = nt["file_bytes"](addon)
        count, = struct.unpack_from("<I", original, 8)
        require(count in (96, 98), "unexpected base count")
        before = nt["modules"](nt["file_bytes"](trust))
    except (struct.error, plistlib.InvalidFileException, ExpatError, TypeError) as exc:
        raise ValueError("malformed bundle or base module table") from exc
    output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(not output.is_symlink() and output.resolve() not in (addon.parent.resolve(), trust.parent.resolve()),
            "use a separate output directory")
    with tempfile.TemporaryDirectory(dir=output.parent) as stage:
        new_addon, new_trust = Path(stage) / ADDON, Path(stage) / TRUST
        nt["merge_addon"](addon, new_addon, extra, runpy.run_path(str(add)), base_count=count)
        require(new_addon.read_bytes()[24:len(original)] == original[24:], "base files changed")
        _plugin(new_addon.read_bytes())
        subprocess.run([sys.executable, "-B", append, trust, new_trust, signed],
                       check=True, stdout=subprocess.DEVNULL)
        after = nt["modules"](new_trust.read_bytes())
        require(after[:-1] == before, "base modules changed")
        require(validate(new_addon.read_bytes(), new_trust.read_bytes()) == signed,
                "driver digest differs from codesign")
        output.mkdir(mode=0o700, exist_ok=True)
        for path in (new_addon, new_trust):
            path.chmod(0o600)
            os.replace(path, output / path.name)
    return signed


def _repository(ctx, name, supplied, pin, env):
    """Fetch just the pinned commit on a cache miss. Never edit a user checkout."""
    url, commit = pin
    path = Path(supplied).expanduser().resolve() if supplied else ctx.state_dir / "sources" / name
    hint = f"需要包含 {commit} 的 {name} Git 仓库，使用 --{name}-repo 指定本地副本"
    if supplied:
        require(path.is_dir(), hint)
    elif not path.exists():
        path.parent.mkdir(mode=0o700, exist_ok=True)
        ctx.run_text("auth", ["git", "init", "--bare", str(path)], env=env)
    git = ["git", "-C", str(path)]

    def pinned():
        rc, rev, _ = ctx.run_text("auth", git + ["rev-parse", "--verify", commit + "^{commit}"],
                                  env=env, allow_failure=True)
        return rc == 0 and rev.strip() == commit

    if not pinned():
        require(not supplied, hint)
        rc, _, _ = ctx.run_text("auth", git + ["fetch", "--no-tags", "--depth=1", url, commit],
                                env=env, timeout=1800, allow_failure=True)
        require(rc == 0 and pinned(), hint)
    return path


def prepare(ctx, addon: Path, trust: Path):
    """Resolve explicitly provided local inputs, otherwise build from pinned sources."""
    root = ctx.release_dir
    unixnu = ctx.work / "work/UniXNU"
    output = ctx.state_dir / "aweme-runtime"
    opts = ctx.args
    if opts.aweme_bundle:
        bundle = Path(opts.aweme_bundle).expanduser().absolute()
        return assemble(root, unixnu, bundle, addon, trust, output)
    env = ctx.build_env({"GIT_NO_REPLACE_OBJECTS": "1", "GIT_NO_LAZY_FETCH": "1",
                         "GIT_TERMINAL_PROMPT": "0"})
    # Use the Mesa toolchain prepared by this workspace when present.
    # The global Python shim may point to a Homebrew Python without Mako.
    cache = unixnu / "out/opd2515/ipados-27.0.1-24A446/opd2515_ipados27/tree/.cache"
    bins = [cache / "mesa-tools/bin", cache / "mesa-venv/bin"]
    if env.get("VIRTUAL_ENV"):
        bins.append(Path(env["VIRTUAL_ENV"]) / "bin")
    bins.extend([Path("/opt/homebrew/opt/bison/bin"), Path("/opt/homebrew/opt/flex/bin")])
    env["PATH"] = os.pathsep.join([*(str(p) for p in bins if p.is_dir()), env["PATH"]])
    a829 = _repository(ctx, "a829", opts.a829_repo, A829, env)
    mesa = _repository(ctx, "mesa", opts.mesa_repo, MESA, env)
    with tempfile.TemporaryDirectory(dir=ctx.state_dir, prefix="a829-") as temp:
        build = Path(temp) / "build"
        cmd = ["bash", str(root / "tools/nt04/driver/build.sh"), str(a829), str(mesa),
               str(unixnu / "scripts"), str(build)]
        rc, _ = ctx.run_stream("auth", cmd, cwd=ctx.state_dir, env=env, tee=not opts.json)
        require(rc == 0, "A829 构建失败，请检查 auth.log 和 tools/nt04/driver/README.md 中的依赖")
        return assemble(root, unixnu, build / (PLUGIN + ".bundle"), addon, trust, output)
