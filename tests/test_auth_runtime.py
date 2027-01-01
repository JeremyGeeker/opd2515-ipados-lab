# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""Offline tests for the AppleAuthStore runtime build helper.

These tests run on Linux CI without network, hdiutil, codesign or plutil.
They exercise the pure helpers in
``skills/opd2515-ipados27-install/scripts/auth_runtime.py`` and use mocks for
macOS-only commands.  The real build scripts are *not* executed.
"""
from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import json
import os
import plistlib
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills" / "opd2515-ipados27-install" / "scripts" / "auth_runtime.py"


def _load_auth_runtime():
    spec = importlib.util.spec_from_file_location("auth_runtime_under_test", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # Register before exec: dataclasses on Python <3.14 looks up the module in
    # sys.modules while resolving annotations.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


ar = _load_auth_runtime()

AUTH_KEYS = ("compat", "anisetted", "nacd", "sapd")


# ---------------------------------------------------------------------------
# Fixture helpers (minimal NGPUADD2 addon, fake UniXNU helper, launchd plists)
# ---------------------------------------------------------------------------


def _pad(data: bytes) -> bytes:
    return data + bytes(-len(data) % 8)


def write_addon(path: Path, entries) -> None:
    """Write a minimal NGPUADD2 addon (independent test-side implementation)."""
    blob = b""
    for name, mode, body in entries:
        raw = name.encode("utf-8") + b"\0"
        packed = zlib.compress(body, 9)
        blob += struct.pack("<IIQQ", len(raw), int(mode), len(body), len(packed))
        blob += _pad(raw) + _pad(packed)
    Path(path).write_bytes(b"NGPUADD2" + struct.pack("<IIQ", len(entries), 0, 24 + len(blob)) + blob)


def read_addon(path: Path):
    """Independent test-side NGPUADD2 reader."""
    data = Path(path).read_bytes()
    assert data[:8] == b"NGPUADD2", "not an addon"
    count = struct.unpack_from("<I", data, 8)[0]
    at = 24
    files = []
    for _ in range(count):
        plen, mode, size, packed = struct.unpack_from("<IIQQ", data, at)
        at += 24
        name = data[at:at + plen - 1].decode("utf-8")
        at += (plen + 7) & ~7
        body = zlib.decompress(data[at:at + packed])
        assert len(body) == size
        at += (packed + 7) & ~7
        files.append((name, mode, body))
    return files


FAKE_ADDON_HELPER = '''"""Minimal addon-add-dir.py read() test double."""
import struct
import zlib
from pathlib import Path


def read(path):
    data = Path(path).read_bytes()
    assert data[:8] == b"NGPUADD2", "not an addon"
    count = struct.unpack_from("<I", data, 8)[0]
    at = 24
    files = []
    for _ in range(count):
        plen, mode, size, packed = struct.unpack_from("<IIQQ", data, at)
        at += 24
        name = data[at:at + plen - 1].decode()
        at += (plen + 7) & ~7
        body = zlib.decompress(data[at:at + packed])
        assert len(body) == size
        at += (packed + 7) & ~7
        files.append((name, mode, body))
    return files
'''


def write_fake_addon_helper(unixnu: Path) -> Path:
    helper = Path(unixnu) / "scripts" / "addon-add-dir.py"
    helper.parent.mkdir(parents=True, exist_ok=True)
    helper.write_text(FAKE_ADDON_HELPER, encoding="utf-8")
    return helper


def launchd_plist_bytes(jobs: int = 1) -> bytes:
    daemons = {
        f"/System/Library/LaunchDaemons/test{i}.plist": {"Label": f"test{i}", "Program": f"/usr/libexec/test{i}"}
        for i in range(jobs)
    }
    return plistlib.dumps({"LaunchDaemons": daemons}, fmt=plistlib.FMT_XML)


def make_base_addon(
    path: Path,
    *,
    launchd: str = "both",
    jobs: int = 1,
    plist_body: bytes | None = None,
) -> None:
    """Create a minimal base addon.

    ``launchd``: ``both`` (plist+sig), ``plist`` (no sig), ``sig`` (sig only),
    ``none`` (no launchd cache entries).
    """
    entries = [
        ("addons/Test.bundle/Info.plist", 0o644, b"info"),
        ("wallpaper/index.xml", 0o644, b"wallpaper"),
        ("sbin/BlueTool", 0o755, b"bluetool"),
    ]
    if launchd in ("both", "plist"):
        entries.append(("xpc/launchd.plist", 0o644, plist_body if plist_body is not None else launchd_plist_bytes(jobs)))
    if launchd in ("both", "sig"):
        entries.append(("xpc/launchd.plist.sig", 0o644, b"fake-detached-signature"))
    write_addon(path, entries)


def make_auth_stage(stage: Path, *, skip=()) -> None:
    stage = Path(stage)
    for rel in ar.AUTH_STAGE_REQUIRED:
        if rel in skip:
            continue
        path = stage / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"artifact:" + rel.encode("utf-8"))


def silent_log(tmp: Path, name: str = "auth-runtime.log"):
    log = ar.RuntimeLogger(Path(tmp) / "logs" / name, console=False)
    return log


def make_minimal_work(tmp: Path, *, launchd: str = "both", jobs: int = 1):
    work = Path(tmp) / "work"
    unixnu = work / "work" / "UniXNU"
    write_fake_addon_helper(unixnu)
    runtime = unixnu / "out" / "opd2515" / "ipados-27.0.1-24A446" / "opd2515_ipados27" / "runtime"
    runtime.mkdir(parents=True)
    addon = runtime / "gpuaddon.bin"
    trust = runtime / "owner-trust.bundle"
    make_base_addon(addon, launchd=launchd, jobs=jobs)
    trust.write_bytes(b"base-owner-trust-bundle")
    generated = runtime / "generated.json"
    generated.write_text(json.dumps({"gpu_addon": str(addon), "trust_cache": str(trust)}), encoding="utf-8")
    (unixnu / "out" / "ipsw" / "24A446").mkdir(parents=True)
    return work, unixnu, runtime, addon, trust, generated


# ---------------------------------------------------------------------------
# Build step plan: ordering trap and exact documented commands
# ---------------------------------------------------------------------------


class BuildPlanTests(unittest.TestCase):
    def test_mkdir_happens_after_four_builds_and_before_plist_copies(self):
        src = Path("/tmp/AppleAuthStore")
        plan = ar.build_step_plan(src)
        kinds = [step["kind"] for step in plan]
        self.assertEqual(kinds, ["run", "run", "run", "run", "mkdir", "copy", "copy", "copy", "run", "run"])

        build_indices = [i for i, step in enumerate(plan) if step["kind"] == "run" and i < 4]
        mkdir_indices = [i for i, step in enumerate(plan) if step["kind"] == "mkdir"]
        copy_indices = [i for i, step in enumerate(plan) if step["kind"] == "copy"]
        fetch_indices = [i for i, step in enumerate(plan) if step["kind"] == "run" and i > 4]
        self.assertEqual(len(build_indices), 4)
        self.assertEqual(len(mkdir_indices), 1)
        self.assertEqual(len(copy_indices), 3)
        self.assertEqual(len(fetch_indices), 2)
        self.assertGreater(min(mkdir_indices), max(build_indices))
        self.assertLess(min(mkdir_indices), min(copy_indices))
        self.assertLess(max(copy_indices), min(fetch_indices))
        mkdir = plan[mkdir_indices[0]]
        self.assertIn("build/runtime-stage/daemons", mkdir["paths"])

    def test_four_build_commands_match_documented_flags(self):
        src = Path("/tmp/AppleAuthStore")
        plan = ar.build_step_plan(src)
        by_script = {}
        for step in plan:
            if step["kind"] == "run":
                by_script[step["argv"][1]] = step
        expected = {
            "scripts/build-compat.py": ("build/runtime-stage", False),
            "scripts/build-anisetted.py": ("build/runtime-stage/bin/unixnu-anisetted", True),
            "nacd/scripts/build-nacd.py": ("build/runtime-stage/bin/unixnu-nacd", True),
            "sapd/scripts/build-sapd.py": ("build/runtime-stage/bin/unixnu-sapd", True),
        }
        for script, (out, needs_sign) in expected.items():
            argv = by_script[script]["argv"]
            self.assertEqual(argv[0], sys.executable)
            self.assertEqual(by_script[script]["cwd"], str(src.resolve()))
            self.assertIn("--pagesize", argv)
            self.assertEqual(argv[argv.index("--pagesize") + 1], "4096")
            self.assertEqual(argv[argv.index("--output") + 1], out)
            self.assertEqual("--sign" in argv, needs_sign, script)
        self.assertEqual(by_script["sapd/scripts/build-sapd.py"]["argv"].count("--sign"), 1)

    def test_daemon_plist_copies_and_fetch_commands(self):
        plan = ar.build_step_plan(Path("/tmp/AppleAuthStore"))
        copies = {step["src"]: step["dst"] for step in plan if step["kind"] == "copy"}
        self.assertEqual(copies, {
            "anisetted/org.unixnu.anisetted.plist": "build/runtime-stage/daemons/org.unixnu.anisetted.plist",
            "nacd/org.unixnu.nacd.plist": "build/runtime-stage/daemons/org.unixnu.nacd.plist",
            "sapd/org.unixnu.sapd.plist": "build/runtime-stage/daemons/org.unixnu.sapd.plist",
        })
        fetch = {step["argv"][1]: step["argv"] for step in plan if step["kind"] == "run" and "fetch" in step["argv"][1]}
        self.assertEqual(
            fetch["sapd/scripts/fetch-fp-engines.py"],
            [sys.executable, "sapd/scripts/fetch-fp-engines.py", "--cache-dir", ".cache/fp-engines",
             "--output", "build/runtime-stage/bin/unixnu-fp-engines"],
        )
        self.assertEqual(
            fetch["sapd/scripts/fetch-aoskit.py"],
            [sys.executable, "sapd/scripts/fetch-aoskit.py", "--cache-dir", ".cache/aoskit",
             "--output", "build/runtime-stage/bin/unixnu-fp-engines"],
        )

    def test_custom_stage_dir_is_passed_absolute(self):
        with tempfile.TemporaryDirectory() as tmp:
            auth_src = Path(tmp) / "AppleAuthStore"
            auth_src.mkdir()
            stage = Path(tmp) / "elsewhere" / "runtime-stage"
            plan = ar.build_step_plan(auth_src, stage_dir=stage)
            compat = plan[0]
            self.assertEqual(compat["argv"][compat["argv"].index("--output") + 1], str(stage.resolve()))
            copy = next(step for step in plan if step["kind"] == "copy")
            self.assertEqual(copy["dst"], f"{stage.resolve()}/daemons/org.unixnu.anisetted.plist")
            mkdir = next(step for step in plan if step["kind"] == "mkdir")
            self.assertIn(str(stage.resolve()), mkdir["paths"])

    def test_missing_auth_stage_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            stage = Path(tmp) / "build" / "runtime-stage"
            self.assertEqual(ar.missing_auth_stage_files(stage), list(ar.AUTH_STAGE_REQUIRED))
            make_auth_stage(stage)
            self.assertEqual(ar.missing_auth_stage_files(stage), [])
            (stage / "bin/unixnu-anisetted").write_bytes(b"")
            self.assertEqual(ar.missing_auth_stage_files(stage), ["bin/unixnu-anisetted"])
            (stage / "daemons/org.unixnu.nacd.plist").unlink()
            self.assertEqual(
                ar.missing_auth_stage_files(stage),
                ["bin/unixnu-anisetted", "daemons/org.unixnu.nacd.plist"],
            )


# ---------------------------------------------------------------------------
# generated.json / workspace discovery
# ---------------------------------------------------------------------------


class WorkspaceConfigTests(unittest.TestCase):
    def test_resolve_unixnu_root_layouts(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            standard = base / "work" / "UniXNU"
            standard.mkdir(parents=True)
            self.assertEqual(ar.resolve_unixnu_root(base), standard.resolve())

        with tempfile.TemporaryDirectory() as tmp:
            alt = Path(tmp) / "UniXNU"
            alt.mkdir()
            self.assertEqual(ar.resolve_unixnu_root(Path(tmp)), alt.resolve())

        with tempfile.TemporaryDirectory() as tmp:
            direct = Path(tmp)
            (direct / "scripts").mkdir()
            (direct / "scripts" / "addon-add-dir.py").write_text("def read(p): return []\n", encoding="utf-8")
            self.assertEqual(ar.resolve_unixnu_root(direct), direct.resolve())

        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ar.AuthRuntimeError):
                ar.resolve_unixnu_root(Path(tmp))

    def test_find_generated_json_preferred_fallback_and_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            unixnu = Path(tmp)
            preferred = unixnu / "out/opd2515/ipados-27.0.1-24A446/opd2515_ipados27/runtime/generated.json"
            preferred.parent.mkdir(parents=True)
            preferred.write_text("{}", encoding="utf-8")
            other = unixnu / "out/opd2515/other-board/other-profile/runtime/generated.json"
            other.parent.mkdir(parents=True)
            other.write_text("{}", encoding="utf-8")
            self.assertEqual(ar.find_generated_json(unixnu), preferred.resolve())

            preferred.unlink()
            self.assertEqual(ar.find_generated_json(unixnu), other.resolve())

            third = unixnu / "out/opd2515/another/board/runtime/generated.json"
            third.parent.mkdir(parents=True)
            third.write_text("{}", encoding="utf-8")
            with self.assertRaises(ar.AuthRuntimeError):
                ar.find_generated_json(unixnu)

        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ar.AuthRuntimeError):
                ar.find_generated_json(Path(tmp))

    def test_resolve_runtime_assets_absolute_and_relative(self):
        with tempfile.TemporaryDirectory() as tmp:
            work, unixnu, runtime, addon, trust, generated = make_minimal_work(Path(tmp))
            assets = ar.resolve_runtime_assets(generated)
            self.assertEqual(assets["base_addon"], addon.resolve())
            self.assertEqual(assets["base_trust"], trust.resolve())
            self.assertEqual(assets["gpu_addon"], addon.resolve())
            self.assertEqual(assets["trust_cache"], trust.resolve())
            self.assertEqual(assets["runtime_dir"], runtime.resolve())
            self.assertEqual(assets["unixnu"], unixnu.resolve())

            # Relative paths: first relative to the runtime directory...
            generated.write_text(json.dumps({"gpu_addon": "gpuaddon.bin", "trust_cache": "owner-trust.bundle"}))
            assets = ar.resolve_runtime_assets(generated, unixnu=unixnu)
            self.assertEqual(assets["base_addon"], addon.resolve())
            self.assertEqual(assets["base_trust"], trust.resolve())

            # ...and then relative to the UniXNU root.
            rel_addon = addon.relative_to(unixnu).as_posix()
            rel_trust = trust.relative_to(unixnu).as_posix()
            generated.write_text(json.dumps({"gpu_addon": rel_addon, "trust_cache": rel_trust}))
            assets = ar.resolve_runtime_assets(generated, unixnu=unixnu)
            self.assertEqual(assets["base_addon"], addon.resolve())
            self.assertEqual(assets["base_trust"], trust.resolve())

    def test_resolve_runtime_assets_rejects_bad_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            work, unixnu, runtime, addon, trust, generated = make_minimal_work(Path(tmp))
            generated.write_text(json.dumps({"gpu_addon": str(addon)}))
            with self.assertRaises(ar.AuthRuntimeError) as ctx:
                ar.resolve_runtime_assets(generated)
            self.assertIn("trust_cache", str(ctx.exception))

            generated.write_text(json.dumps({"gpu_addon": str(runtime / "missing.bin"), "trust_cache": str(trust)}))
            with self.assertRaises(ar.AuthRuntimeError) as ctx:
                ar.resolve_runtime_assets(generated)
            self.assertIn("missing.bin", str(ctx.exception))

            generated.write_text("not json")
            with self.assertRaises(ar.AuthRuntimeError):
                ar.resolve_runtime_assets(generated)

            generated.write_text("[]")
            with self.assertRaises(ar.AuthRuntimeError):
                ar.resolve_runtime_assets(generated)

            generated.write_text(json.dumps({"gpu_addon": "", "trust_cache": str(trust)}))
            with self.assertRaises(ar.AuthRuntimeError):
                ar.resolve_runtime_assets(generated)


# ---------------------------------------------------------------------------
# Launchd cache / addon entry checks
# ---------------------------------------------------------------------------


class LaunchdAndAddonTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.unixnu = self.tmp / "unixnu"
        write_fake_addon_helper(self.unixnu)

    def test_launchd_cache_status(self):
        status = ar.launchd_cache_status([])
        self.assertFalse(status["complete"])
        self.assertEqual(status["missing"], ["xpc/launchd.plist", "xpc/launchd.plist.sig"])
        self.assertEqual(status["duplicates"], [])

        status = ar.launchd_cache_status(["xpc/launchd.plist"])
        self.assertFalse(status["complete"])
        self.assertEqual(status["present"], ["xpc/launchd.plist"])
        self.assertEqual(status["missing"], ["xpc/launchd.plist.sig"])

        status = ar.launchd_cache_status(["foo", "xpc/launchd.plist.sig", "xpc/launchd.plist"])
        self.assertTrue(status["complete"])
        self.assertEqual(status["missing"], [])
        self.assertEqual(status["present"], ["xpc/launchd.plist", "xpc/launchd.plist.sig"])

        status = ar.launchd_cache_status(["xpc/launchd.plist", "xpc/launchd.plist", "xpc/launchd.plist.sig"])
        self.assertTrue(status["complete"])
        self.assertEqual(status["duplicates"], ["xpc/launchd.plist"])

    def test_plan_launchd_repair(self):
        both = ar.launchd_cache_status(["xpc/launchd.plist", "xpc/launchd.plist.sig"])
        plist_only = ar.launchd_cache_status(["xpc/launchd.plist"])
        sig_only = ar.launchd_cache_status(["xpc/launchd.plist.sig"])
        neither = ar.launchd_cache_status([])
        self.assertEqual(ar.plan_launchd_repair(both), "none")
        self.assertEqual(ar.plan_launchd_repair(plist_only), "sign_existing_plist")
        self.assertEqual(ar.plan_launchd_repair(sig_only), "extract_from_os")
        self.assertEqual(ar.plan_launchd_repair(neither), "extract_from_os")
        duplicate = ar.launchd_cache_status(["xpc/launchd.plist", "xpc/launchd.plist", "xpc/launchd.plist.sig"])
        with self.assertRaises(ar.AuthRuntimeError):
            ar.plan_launchd_repair(duplicate)

    def test_read_addon_entries_via_unixnu_helper(self):
        path = self.tmp / "base.bin"
        make_base_addon(path, launchd="both")
        entries = ar.read_addon_entries(self.unixnu, path)
        self.assertIn("xpc/launchd.plist", entries)
        self.assertIn("xpc/launchd.plist.sig", entries)
        self.assertEqual(entries["sbin/BlueTool"], (0o755, b"bluetool"))
        self.assertEqual(entries["xpc/launchd.plist.sig"][1], b"fake-detached-signature")

        listing = ar.read_addon_file_list(self.unixnu, path)
        self.assertEqual([name for name, _, _ in listing], [name for name, _, _ in read_addon(path)])

        with self.assertRaises(ar.AuthRuntimeError):
            ar.read_addon_entries(self.tmp / "missing-unixnu", path)
        (self.tmp / "bad.bin").write_bytes(b"not an addon")
        with self.assertRaises(ar.AuthRuntimeError):
            ar.read_addon_entries(self.unixnu, self.tmp / "bad.bin")

    def test_inspect_base_addon_classifies_launchd_cache(self):
        both = self.tmp / "both.bin"
        make_base_addon(both, launchd="both", jobs=2)
        info = ar.inspect_base_addon(self.unixnu, both)
        self.assertEqual(info["action"], "none")
        self.assertEqual(info["status"]["launchd_jobs"], 2)
        self.assertTrue(info["status"]["complete"])
        self.assertEqual(info["launchd_jobs"], 2)
        self.assertEqual(info["sha256"], hashlib.sha256(both.read_bytes()).hexdigest())

        plist_only = self.tmp / "plist-only.bin"
        make_base_addon(plist_only, launchd="plist", jobs=3)
        info = ar.inspect_base_addon(self.unixnu, plist_only)
        self.assertEqual(info["action"], "sign_existing_plist")
        self.assertEqual(info["launchd_jobs"], 3)
        self.assertFalse(info["status"]["complete"])

        none = self.tmp / "none.bin"
        make_base_addon(none, launchd="none")
        info = ar.inspect_base_addon(self.unixnu, none)
        self.assertEqual(info["action"], "extract_from_os")
        self.assertIsNone(info["launchd_jobs"])
        self.assertFalse(info["status"]["complete"])

        sig_only = self.tmp / "sig-only.bin"
        make_base_addon(sig_only, launchd="sig")
        info = ar.inspect_base_addon(self.unixnu, sig_only)
        self.assertEqual(info["action"], "extract_from_os")

        duplicate = self.tmp / "duplicate.bin"
        entries = read_addon(both)
        entries.append(("xpc/launchd.plist", 0o644, launchd_plist_bytes(1)))
        write_addon(duplicate, entries)
        with self.assertRaises(ar.AuthRuntimeError):
            ar.inspect_base_addon(self.unixnu, duplicate)

        bad_plist = self.tmp / "bad-plist.bin"
        make_base_addon(bad_plist, launchd="both", plist_body=b"not a plist")
        with self.assertRaises(ar.AuthRuntimeError):
            ar.inspect_base_addon(self.unixnu, bad_plist)

        no_jobs = self.tmp / "no-jobs.bin"
        make_base_addon(no_jobs, launchd="both", plist_body=plistlib.dumps({"LaunchDaemons": {}}))
        with self.assertRaises(ar.AuthRuntimeError):
            ar.inspect_base_addon(self.unixnu, no_jobs)

    def test_verify_launchd_merge(self):
        base = ["a", "b", "c"]
        merged = base + ["xpc/launchd.plist", "xpc/launchd.plist.sig"]
        self.assertEqual(ar.verify_launchd_merge(base, merged), list(ar.LAUNCHD_ENTRIES))

        base_plist_only = ["a", "xpc/launchd.plist"]
        merged2 = base_plist_only + ["xpc/launchd.plist.sig"]
        # addon-add-dir would remove and append the existing plist; order of non-launchd is unchanged.
        merged2 = ["a", "xpc/launchd.plist.sig", "xpc/launchd.plist"]
        self.assertEqual(ar.verify_launchd_merge(base_plist_only, merged2), list(ar.LAUNCHD_ENTRIES))

        with self.assertRaises(ar.AuthRuntimeError):
            ar.verify_launchd_merge(base, base + ["xpc/launchd.plist", "xpc/launchd.plist"])
        with self.assertRaises(ar.AuthRuntimeError):
            ar.verify_launchd_merge(base, ["b", "a", "xpc/launchd.plist", "xpc/launchd.plist.sig"])
        with self.assertRaises(ar.AuthRuntimeError):
            ar.verify_launchd_merge(base, ["a", "b"])

    def test_merge_launchd_into_addon_preserves_base_and_dedupes(self):
        log = silent_log(self.tmp)
        self.addCleanup(log.close)
        base = self.tmp / "base.bin"
        make_base_addon(base, launchd="none")
        original_hash = hashlib.sha256(base.read_bytes()).hexdigest()
        xpc = self.tmp / "base-addon" / "xpc"
        xpc.mkdir(parents=True)
        (xpc / "launchd.plist").write_bytes(launchd_plist_bytes(2))
        (xpc / "launchd.plist.sig").write_bytes(b"detached-signature")
        out = self.tmp / "base-addon" / "appsync-addon.bin"
        calls = []

        def fake_streaming(argv, *, logger=None, cwd=None, env=None, display_argv=None):
            calls.append([str(a) for a in argv])
            src_base, target, prefix, xpc_dir = argv[2], argv[3], argv[4], Path(argv[5])
            files = read_addon(src_base)
            for path in sorted(xpc_dir.iterdir()):
                if path.is_file():
                    name = f"{prefix}/{path.name}"
                    files = [item for item in files if item[0] != name] + [(name, 0o644, path.read_bytes())]
            write_addon(target, files)

        with mock.patch.object(ar, "run_streaming", side_effect=fake_streaming):
            result = ar.merge_launchd_into_addon(self.unixnu, base, out, xpc, log)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][1], str(self.unixnu / "scripts/addon-add-dir.py"))
        self.assertEqual(calls[0][2], str(base))
        self.assertEqual(calls[0][3], str(out))
        self.assertEqual(calls[0][4:], ["xpc", str(xpc)])
        self.assertEqual(hashlib.sha256(base.read_bytes()).hexdigest(), original_hash)
        self.assertEqual(result["added"], list(ar.LAUNCHD_ENTRIES))
        self.assertEqual(result["replaced"], [])
        self.assertEqual(result["base_files"], 3)
        self.assertEqual(result["merged_files"], 5)
        names = [name for name, _, _ in read_addon(out)]
        self.assertEqual(names.count("xpc/launchd.plist"), 1)
        self.assertEqual(names.count("xpc/launchd.plist.sig"), 1)
        self.assertEqual([n for n in names if n not in ar.LAUNCHD_ENTRIES],
                         [n for n in [name for name, _, _ in read_addon(base)] if n not in ar.LAUNCHD_ENTRIES])

        with self.assertRaises(ar.AuthRuntimeError):
            ar.merge_launchd_into_addon(self.unixnu, base, base, xpc, log)

        (xpc / "unexpected.txt").write_text("stale")
        with self.assertRaises(ar.AuthRuntimeError):
            ar.merge_launchd_into_addon(self.unixnu, base, out, xpc, log)

    def test_sign_launchd_plist_command_and_cdhash(self):
        log = silent_log(self.tmp)
        self.addCleanup(log.close)
        xpc = self.tmp / "base-addon" / "xpc"
        xpc.mkdir(parents=True)
        (xpc / "launchd.plist").write_bytes(launchd_plist_bytes(1))
        cdhash = "a" * 40
        recorded = []

        def fake_streaming(argv, *, logger=None, cwd=None, env=None, display_argv=None):
            recorded.append((list(argv), cwd))
            (Path(cwd) / "xpc" / "launchd.plist.sig").write_bytes(b"sig")

        display_out = f"Executable=x\nPage size=4096\nCDHash={cdhash}\n"
        with mock.patch.object(ar, "run_streaming", side_effect=fake_streaming), \
                mock.patch.object(ar, "run_capture", side_effect=[
                    ar.CmdResult([], 0, "", ""),
                    ar.CmdResult([], 0, "", display_out),
                ]) as capture:
            info = ar.sign_launchd_plist(xpc, log)
        expected_argv = [
            "codesign", "--force", "--sign", "-", "--pagesize", "4096",
            "--digest-algorithm", "sha256", "--identifier", "org.unixnu.wifi.launchd-cache",
            "--detached", "xpc/launchd.plist.sig", "xpc/launchd.plist",
        ]
        self.assertEqual(recorded[0][0], expected_argv)
        self.assertEqual(recorded[0][1], xpc.parent)
        self.assertEqual(info["cdhash"], cdhash)
        self.assertEqual(info["page_size"], 4096)
        self.assertTrue(info["signature_verified"])
        verify_argv = capture.call_args_list[0][0][0]
        self.assertEqual(verify_argv[:3], ["codesign", "--verify", "--strict"])
        self.assertIn("--detached", verify_argv)
        display_argv = capture.call_args_list[1][0][0]
        self.assertIn("--verbose=4", display_argv)

        # A wrong page size must be rejected even if the signature verifies.
        with mock.patch.object(ar, "run_streaming", side_effect=fake_streaming), \
                mock.patch.object(ar, "run_capture", side_effect=[
                    ar.CmdResult([], 0, "", ""),
                    ar.CmdResult([], 0, "", f"Page size=16384\nCDHash={cdhash}\n"),
                ]):
            with self.assertRaises(ar.AuthRuntimeError):
                ar.sign_launchd_plist(xpc, log)

    def test_prepare_effective_base_addon_keeps_complete_base_unchanged(self):
        log = silent_log(self.tmp)
        self.addCleanup(log.close)
        base = self.tmp / "base.bin"
        make_base_addon(base, launchd="both", jobs=2)
        info = ar.inspect_base_addon(self.unixnu, base)
        state = self.tmp / "state"
        result = ar.prepare_effective_base_addon(self.unixnu, base, info, state, self.tmp / "ipsw", log)
        self.assertFalse(result["augmented"])
        self.assertEqual(Path(result["effective_addon"]), base)
        self.assertEqual(result["launchd_cache_source"], "base-addon")
        self.assertEqual(result["effective_addon_sha256"], info["sha256"])
        self.assertEqual(result["xpc_added"], [])
        self.assertFalse((state / "base-addon").exists())

    def _fake_augment_runner(self, base: Path, prefix: str = "xpc"):
        calls = []

        def fake_streaming(argv, *, logger=None, cwd=None, env=None, display_argv=None):
            calls.append([str(a) for a in argv])
            src_base, target, pfx, xpc_dir = argv[2], argv[3], argv[4], Path(argv[5])
            files = read_addon(src_base)
            for path in sorted(xpc_dir.iterdir()):
                if path.is_file():
                    name = f"{pfx}/{path.name}"
                    files = [item for item in files if item[0] != name] + [(name, 0o644, path.read_bytes())]
            write_addon(target, files)

        return calls, fake_streaming

    def test_prepare_effective_base_addon_extracts_and_merges_into_state(self):
        log = silent_log(self.tmp)
        self.addCleanup(log.close)
        base = self.tmp / "base.bin"
        make_base_addon(base, launchd="none")
        original_sha = hashlib.sha256(base.read_bytes()).hexdigest()
        info = ar.inspect_base_addon(self.unixnu, base)
        state = self.tmp / "state"
        calls, fake_streaming = self._fake_augment_runner(base)

        def fake_extract(decrypted_dir, *, gk_dest=None, launchd_dest=None, mount_factory=None, logger=None):
            self.assertEqual(Path(decrypted_dir), self.tmp / "ipsw")
            self.assertIsNone(gk_dest)
            self.assertIsNotNone(launchd_dest)
            Path(launchd_dest).parent.mkdir(parents=True, exist_ok=True)
            Path(launchd_dest).write_bytes(launchd_plist_bytes(5))
            return {
                "launchd_copied": True,
                "launchd_source": "/System/Library/xpc/launchd.plist",
                "launchd_jobs": 5,
                "dmg": str(self.tmp / "ipsw/043-68950-668.dmg"),
            }

        sign_calls = []

        def fake_sign(xpc_dir, logger=None):
            sign_calls.append(Path(xpc_dir))
            sig = Path(xpc_dir) / "launchd.plist.sig"
            sig.write_bytes(b"detached-sig")
            return {"cdhash": "c" * 40, "sig": str(sig), "plist": str(Path(xpc_dir) / "launchd.plist"),
                    "page_size": 4096, "signature_verified": True}

        with mock.patch.object(ar, "extract_os_image_assets", side_effect=fake_extract), \
                mock.patch.object(ar, "sign_launchd_plist", side_effect=fake_sign), \
                mock.patch.object(ar, "run_streaming", side_effect=fake_streaming):
            result = ar.prepare_effective_base_addon(self.unixnu, base, info, state, self.tmp / "ipsw", log)

        self.assertTrue(result["augmented"])
        self.assertEqual(result["launchd_cache_source"], "os-image")
        self.assertEqual(result["launchd_jobs"], 5)
        self.assertEqual(result["base_launchd_cache_cdhash"], "c" * 40)
        self.assertEqual(result["xpc_added"], list(ar.LAUNCHD_ENTRIES))
        self.assertEqual(sign_calls, [state / "base-addon" / "xpc"])
        effective = Path(result["effective_addon"])
        self.assertTrue(effective.is_file())
        self.assertEqual(effective.parent, state / "base-addon")
        self.assertEqual(hashlib.sha256(base.read_bytes()).hexdigest(), original_sha)
        self.assertEqual(result["effective_addon_sha256"], hashlib.sha256(effective.read_bytes()).hexdigest())
        merged = read_addon(effective)
        names = [name for name, _, _ in merged]
        self.assertEqual(names.count("xpc/launchd.plist"), 1)
        self.assertEqual(names.count("xpc/launchd.plist.sig"), 1)
        self.assertEqual([n for n in names if n not in ar.LAUNCHD_ENTRIES],
                         [n for n in [name for name, _, _ in read_addon(base)] if n not in ar.LAUNCHD_ENTRIES])
        self.assertEqual(len(calls), 1)

    def test_prepare_effective_base_addon_signs_existing_plist_without_replacing_jobs(self):
        log = silent_log(self.tmp)
        self.addCleanup(log.close)
        base = self.tmp / "base.bin"
        original_plist = plistlib.dumps({"LaunchDaemons": {"/System/Library/LaunchDaemons/custom.plist": {"Label": "custom"}}})
        make_base_addon(base, launchd="plist", plist_body=original_plist)
        info = ar.inspect_base_addon(self.unixnu, base)
        state = self.tmp / "state"
        calls, fake_streaming = self._fake_augment_runner(base)
        seen_plist = {}

        def fake_sign(xpc_dir, logger=None):
            path = Path(xpc_dir) / "launchd.plist"
            seen_plist["bytes"] = path.read_bytes()
            (Path(xpc_dir) / "launchd.plist.sig").write_bytes(b"sig")
            return {"cdhash": "d" * 40, "sig": str(Path(xpc_dir) / "launchd.plist.sig"),
                    "plist": str(path), "page_size": 4096, "signature_verified": True}

        with mock.patch.object(ar, "extract_os_image_assets") as extract, \
                mock.patch.object(ar, "sign_launchd_plist", side_effect=fake_sign), \
                mock.patch.object(ar, "run_streaming", side_effect=fake_streaming):
            result = ar.prepare_effective_base_addon(self.unixnu, base, info, state, self.tmp / "ipsw", log)
        extract.assert_not_called()
        self.assertEqual(seen_plist["bytes"], original_plist)
        self.assertEqual(result["launchd_cache_source"], "base-addon")
        self.assertEqual(result["xpc_added"], ["xpc/launchd.plist.sig"])
        self.assertEqual(result["xpc_replaced"], ["xpc/launchd.plist"])
        self.assertTrue(result["augmented"])
        self.assertEqual(len(calls), 1)

    def test_prepare_effective_base_addon_reuses_cached_launchd(self):
        log = silent_log(self.tmp)
        self.addCleanup(log.close)
        base = self.tmp / "base.bin"
        make_base_addon(base, launchd="none")
        info = ar.inspect_base_addon(self.unixnu, base)
        state = self.tmp / "state"
        xpc = state / "base-addon" / "xpc"
        xpc.mkdir(parents=True)
        (xpc / "launchd.plist").write_bytes(launchd_plist_bytes(4))
        (xpc / "launchd.plist.sig").write_bytes(b"stale-sig")
        calls, fake_streaming = self._fake_augment_runner(base)

        def fake_sign(xpc_dir, logger=None):
            self.assertFalse((Path(xpc_dir) / "launchd.plist.sig").exists())
            (Path(xpc_dir) / "launchd.plist.sig").write_bytes(b"new-sig")
            return {"cdhash": "e" * 40, "sig": str(Path(xpc_dir) / "launchd.plist.sig"),
                    "plist": str(Path(xpc_dir) / "launchd.plist"), "page_size": 4096, "signature_verified": True}

        with mock.patch.object(ar, "extract_os_image_assets") as extract, \
                mock.patch.object(ar, "sign_launchd_plist", side_effect=fake_sign), \
                mock.patch.object(ar, "run_streaming", side_effect=fake_streaming):
            result = ar.prepare_effective_base_addon(self.unixnu, base, info, state, self.tmp / "ipsw", log)
        extract.assert_not_called()
        self.assertEqual(result["launchd_cache_source"], "reused-state")
        self.assertEqual(result["launchd_jobs"], 4)
        self.assertEqual(len(calls), 1)


# ---------------------------------------------------------------------------
# Decrypted OS image discovery, read-only mount and extraction helpers
# ---------------------------------------------------------------------------


class OsImageTests(unittest.TestCase):
    def test_scan_and_rank_os_dmg_candidates(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "big-unknown.dmg").write_bytes(b"x" * 256)
            (d / "043-68950-668.dmg").write_bytes(b"x" * 64)
            (d / "043-68950-668.dmg.aea.json").write_text(json.dumps({"component": "OS"}))
            (d / "043-69086-713.dmg").write_bytes(b"x" * 128)
            (d / "043-69086-713.dmg.aea.json").write_text(json.dumps({"component": "Cryptex1,SystemOS"}))
            (d / "043-68950-668.dmg.aea").write_bytes(b"aea")
            (d / "notes.txt").write_text("ignore")
            (d / "subdir.dmg").mkdir()
            # A dmg using the .dmg.json fallback metadata.
            (d / "os-by-json.dmg").write_bytes(b"x" * 8)
            (d / "os-by-json.dmg.json").write_text(json.dumps({"component": "OS"}))
            names = [p.name for p in ar.os_dmg_candidates(d)]
            self.assertEqual(names[:2], ["043-68950-668.dmg", "os-by-json.dmg"])
            self.assertIn("big-unknown.dmg", names)
            self.assertIn("043-69086-713.dmg", names)
            self.assertNotIn("043-68950-668.dmg.aea", names)
            self.assertNotIn("notes.txt", names)
            self.assertNotIn("subdir.dmg", names)
            # Within preferred OS candidates, size desc; non-preferred after by size desc.
            self.assertLess(names.index("big-unknown.dmg"), names.index("043-69086-713.dmg"))

        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "OS.dmg").write_bytes(b"x" * 8)
            (d / "huge.dmg").write_bytes(b"x" * 512)
            self.assertEqual(ar.os_dmg_candidates(d), [d / "OS.dmg", d / "huge.dmg"])
        self.assertEqual(ar.os_dmg_candidates(Path("/nonexistent-dir-xyz")), [])

    def test_parse_hdiutil_attach_plist(self):
        plist_out = plistlib.dumps({
            "system-entities": [
                {"content-hint": "GUID_partition_scheme", "dev-entry": "/dev/disk9"},
                {"content-hint": "Apple_APFS", "dev-entry": "/dev/disk9s1"},
                {"content-hint": "APFS", "dev-entry": "/dev/disk10s1", "mount-point": "/Volumes/Rave24A446.Test"},
            ],
            "plist-version": "1.0",
        }, fmt=plistlib.FMT_XML).decode("utf-8")
        mounted = ar.parse_hdiutil_attach_plist(plist_out, dmg=Path("/tmp/os.dmg"))
        self.assertEqual(mounted.mount_points, [Path("/Volumes/Rave24A446.Test")])
        self.assertIn("/dev/disk9", mounted.devices)
        self.assertEqual(mounted.dmg, Path("/tmp/os.dmg"))
        with self.assertRaises(ar.AuthRuntimeError):
            ar.parse_hdiutil_attach_plist("not a plist")
        with self.assertRaises(ar.AuthRuntimeError):
            ar.parse_hdiutil_attach_plist(plistlib.dumps({"system-entities": [{"dev-entry": "/dev/disk1"}]}).decode())
        with self.assertRaises(ar.AuthRuntimeError):
            ar.parse_hdiutil_attach_plist(plistlib.dumps({"foo": "bar"}).decode())

    def test_hdiutil_attach_is_readonly_and_parses_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            dmg = Path(tmp) / "os.dmg"
            dmg.write_bytes(b"fake")
            plist_out = plistlib.dumps({
                "system-entities": [{"dev-entry": "/dev/disk7", "mount-point": "/Volumes/OS"}]
            }).decode()
            with mock.patch.object(ar, "run_capture", return_value=ar.CmdResult([], 0, plist_out, "")) as capture:
                mounted = ar.hdiutil_attach(dmg)
            argv = capture.call_args[0][0]
            self.assertEqual(argv[:2], ["hdiutil", "attach"])
            for flag in ("-readonly", "-nobrowse", "-noverify", "-plist"):
                self.assertIn(flag, argv)
            self.assertNotIn("-readwrite", argv)
            self.assertEqual(argv[-1], str(dmg))
            self.assertEqual(mounted.mount_points, [Path("/Volumes/OS")])

            with mock.patch.object(ar, "run_capture", return_value=ar.CmdResult([], 1, "", "attach failed: busy")):
                with self.assertRaises(ar.CommandError) as ctx:
                    ar.hdiutil_attach(dmg)
            self.assertIn("attach failed: busy", str(ctx.exception))
            with self.assertRaises(ar.AuthRuntimeError):
                ar.hdiutil_attach(Path(tmp) / "missing.dmg")

    def test_mounted_dmg_readonly_detaches_even_on_error(self):
        mounted = ar.MountedImage(dmg=Path("/tmp/os.dmg"), mount_points=[Path("/Volumes/OS")], devices=["/dev/disk9"])
        detach_calls = []

        def fake_capture(argv, **kwargs):
            detach_calls.append(list(argv))
            return ar.CmdResult(list(argv), 0, "", "")

        with mock.patch.object(ar, "hdiutil_attach", return_value=mounted), \
                mock.patch.object(ar, "run_capture", side_effect=fake_capture):
            with self.assertRaises(RuntimeError):
                with ar.mounted_dmg_readonly(Path("/tmp/os.dmg")):
                    raise RuntimeError("boom")
        self.assertEqual(detach_calls, [["hdiutil", "detach", "/Volumes/OS"]])

        detach_calls.clear()
        with mock.patch.object(ar, "hdiutil_attach", return_value=mounted), \
                mock.patch.object(ar, "run_capture", side_effect=fake_capture):
            with ar.mounted_dmg_readonly(Path("/tmp/os.dmg")) as got:
                self.assertIs(got, mounted)
        self.assertEqual(detach_calls, [["hdiutil", "detach", "/Volumes/OS"]])

    def test_hdiutil_detach_force_fallback_and_already_gone_tolerance(self):
        mounted = ar.MountedImage(dmg=Path("/tmp/os.dmg"), mount_points=[Path("/Volumes/OS")], devices=["/dev/disk9"])
        calls = []

        def busy_then_ok(argv, **kwargs):
            calls.append(list(argv))
            if "-force" not in argv:
                return ar.CmdResult(list(argv), 1, "", "resource busy")
            return ar.CmdResult(list(argv), 0, "", "")

        with mock.patch.object(ar, "run_capture", side_effect=busy_then_ok):
            ar.hdiutil_detach(mounted)
        self.assertEqual(calls, [["hdiutil", "detach", "/Volumes/OS"], ["hdiutil", "detach", "-force", "/Volumes/OS"]])

        busy_calls = []
        with mock.patch.object(ar, "run_capture", side_effect=lambda argv, **kw: (
                busy_calls.append(list(argv)) or ar.CmdResult(list(argv), 1, "", "resource busy"))):
            with self.assertRaises(ar.CommandError):
                ar.hdiutil_detach(mounted)
        self.assertEqual(len(busy_calls), 2)

    def _make_volume(self, root: Path, *, launchd_jobs: int | None = 2) -> None:
        gk = root / "usr/libexec/GKCentralCache.momd"
        gk.mkdir(parents=True)
        (gk / "VersionInfo.plist").write_bytes(b"version")
        (gk / "GKCentralCache.mom").write_bytes(b"mom")
        (gk / "GKCentralCache.omo").write_bytes(b"omo")
        if launchd_jobs is not None:
            xpc = root / "System/Library/xpc"
            xpc.mkdir(parents=True)
            (xpc / "launchd.plist").write_bytes(launchd_plist_bytes(launchd_jobs))

    def test_extract_assets_from_volume_copies_and_validates(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            volume = tmp_path / "volume"
            self._make_volume(volume, launchd_jobs=3)
            before = {str(p.relative_to(volume)): p.read_bytes() for p in volume.rglob("*") if p.is_file()}
            dest = tmp_path / "stage"
            result = ar.extract_assets_from_volume(
                volume, gk_dest=dest / "GKCentralCache.momd", launchd_dest=dest / "launchd.plist"
            )
            self.assertTrue(result["gk_copied"])
            self.assertTrue(result["launchd_copied"])
            self.assertEqual(result["launchd_jobs"], 3)
            self.assertEqual(result["gk_source"], "/usr/libexec/GKCentralCache.momd")
            self.assertEqual(result["launchd_source"], "/System/Library/xpc/launchd.plist")
            for name in ar.GK_REQUIRED_FILES:
                self.assertEqual((dest / "GKCentralCache.momd" / name).read_bytes(), (volume / "usr/libexec/GKCentralCache.momd" / name).read_bytes())
            self.assertEqual((dest / "launchd.plist").read_bytes(), launchd_plist_bytes(3))
            after = {str(p.relative_to(volume)): p.read_bytes() for p in volume.rglob("*") if p.is_file()}
            self.assertEqual(before, after)

            # A stale file in the destination directory is removed by the atomic copy.
            (dest / "GKCentralCache.momd" / "stale.txt").write_text("stale")
            ar.extract_assets_from_volume(volume, gk_dest=dest / "GKCentralCache.momd")
            self.assertFalse((dest / "GKCentralCache.momd" / "stale.txt").exists())

            # Missing assets are reported, not raised, so the caller can try the next image.
            empty_volume = tmp_path / "empty-volume"
            (empty_volume / "usr/libexec").mkdir(parents=True)
            missing = ar.extract_assets_from_volume(
                empty_volume, gk_dest=dest / "gk2", launchd_dest=dest / "lp2"
            )
            self.assertFalse(missing["gk_copied"])
            self.assertFalse(missing["launchd_copied"])
            self.assertFalse((dest / "gk2").exists())
            self.assertFalse((dest / "lp2").exists())

            # Invalid launchd plist raises before copying anything.
            bad_volume = tmp_path / "bad-volume"
            (bad_volume / "System/Library/xpc").mkdir(parents=True)
            (bad_volume / "System/Library/xpc/launchd.plist").write_bytes(b"not a plist")
            with self.assertRaises(ar.AuthRuntimeError):
                ar.extract_assets_from_volume(bad_volume, launchd_dest=dest / "lp3")
            self.assertFalse((dest / "lp3").exists())

            # Refuse to write inside the mounted volume.
            with self.assertRaises(ar.AuthRuntimeError):
                ar.extract_assets_from_volume(volume, gk_dest=volume / "usr/libexec/GKCentralCache.momd")
            with self.assertRaises(ar.AuthRuntimeError):
                ar.extract_assets_from_volume(volume)

    def test_extract_os_image_assets_falls_back_to_next_candidate(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            decrypted = tmp_path / "24A446"
            decrypted.mkdir()
            big = decrypted / "cryptex-first.dmg"
            big.write_bytes(b"x" * 256)
            small = decrypted / "os-second.dmg"
            small.write_bytes(b"x" * 32)
            volume_big = tmp_path / "vol-big"
            (volume_big / "usr/libexec").mkdir(parents=True)
            volume_small = tmp_path / "vol-small"
            self._make_volume(volume_small, launchd_jobs=4)
            volumes = {big: volume_big, small: volume_small}
            mounted = []

            @contextlib.contextmanager
            def fake_mount(dmg):
                mounted.append(dmg)
                yield volumes[dmg]

            out = tmp_path / "out"
            info = ar.extract_os_image_assets(
                decrypted,
                gk_dest=out / "GKCentralCache.momd",
                launchd_dest=out / "launchd.plist",
                mount_factory=fake_mount,
            )
            self.assertEqual(mounted, [big, small])
            self.assertEqual(info["gk_dmg"], str(small))
            self.assertEqual(info["launchd_dmg"], str(small))
            self.assertTrue(info["gk_copied"])
            self.assertTrue(info["launchd_copied"])
            self.assertEqual(len(info["attempts"]), 2)
            self.assertFalse(info["attempts"][0]["gk_copied"])
            self.assertTrue(info["attempts"][1]["gk_copied"])
            self.assertTrue((out / "GKCentralCache.momd" / "GKCentralCache.mom").is_file())
            self.assertTrue((out / "launchd.plist").is_file())

    def test_extract_os_image_assets_prefers_metadata_os_and_handles_mount_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            decrypted = tmp_path / "24A446"
            decrypted.mkdir()
            os_dmg = decrypted / "043-68950-668.dmg"
            os_dmg.write_bytes(b"x" * 16)
            (decrypted / "043-68950-668.dmg.aea.json").write_text(json.dumps({"component": "OS"}))
            cryptex = decrypted / "043-69086-713.dmg"
            cryptex.write_bytes(b"x" * 4096)
            (decrypted / "043-69086-713.dmg.aea.json").write_text(json.dumps({"component": "Cryptex1,SystemOS"}))
            volume = tmp_path / "vol"
            self._make_volume(volume, launchd_jobs=5)
            mounted = []

            @contextlib.contextmanager
            def fake_mount(dmg):
                mounted.append(dmg)
                if dmg == cryptex:
                    raise ar.AuthRuntimeError("should not mount cryptex first")
                yield volume

            out = tmp_path / "out"
            info = ar.extract_os_image_assets(decrypted, gk_dest=out / "gk", mount_factory=fake_mount)
            self.assertEqual(mounted, [os_dmg])
            self.assertEqual(info["gk_dmg"], str(os_dmg))
            self.assertIsNone(info["launchd_dmg"])
            self.assertTrue(info["gk_copied"])
            self.assertFalse(info["launchd_copied"])
            self.assertEqual(len(info["attempts"]), 1)
            self.assertTrue((out / "gk" / "VersionInfo.plist").is_file())

            # A mount failure on the only candidate is reported with its stderr summary.
            @contextlib.contextmanager
            def failing_mount(_dmg):
                raise ar.AuthRuntimeError("hdiutil attach failed: busy")
                yield  # pragma: no cover

            with self.assertRaises(ar.AuthRuntimeError) as ctx:
                ar.extract_os_image_assets(decrypted, gk_dest=out / "gk2", mount_factory=failing_mount)
            self.assertIn("busy", str(ctx.exception))

            # Assets absent from all candidates.
            decrypted2 = tmp_path / "empty-ipsw"
            decrypted2.mkdir()
            (decrypted2 / "empty.dmg").write_bytes(b"x")
            empty_volume = tmp_path / "empty-vol"
            empty_volume.mkdir()

            @contextlib.contextmanager
            def empty_mount(_dmg):
                yield empty_volume

            with self.assertRaises(ar.AuthRuntimeError) as ctx:
                ar.extract_os_image_assets(decrypted2, gk_dest=out / "gk3", mount_factory=empty_mount)
            self.assertIn("GKCentralCache.momd", str(ctx.exception))

            with self.assertRaises(ar.AuthRuntimeError):
                ar.extract_os_image_assets(tmp_path / "no-such-dir", gk_dest=out / "gk4")
            with self.assertRaises(ar.AuthRuntimeError):
                ar.extract_os_image_assets(decrypted2)


# ---------------------------------------------------------------------------
# AppleAuthStore source checkout verification (local git only; no network)
# ---------------------------------------------------------------------------


GIT_AVAILABLE = shutil.which("git") is not None
GIT_TEST_ENV = {
    **os.environ,
    "GIT_AUTHOR_NAME": "Test",
    "GIT_AUTHOR_EMAIL": "test@example.invalid",
    "GIT_COMMITTER_NAME": "Test",
    "GIT_COMMITTER_EMAIL": "test@example.invalid",
    "GIT_TERMINAL_PROMPT": "0",
    "LC_ALL": "C",
}


def git_run(path: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(path), "-c", "user.name=Test", "-c", "user.email=test@example.invalid", *args],
        check=True,
        capture_output=True,
        text=True,
        env=GIT_TEST_ENV,
    )
    return proc.stdout.strip()


def make_git_repo(path: Path, *, branch: str = "opd2515-phase2", commits: int = 1):
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "-C", str(path), "init", "-q"], check=True, env=GIT_TEST_ENV)
    git_run(path, "checkout", "-q", "-b", branch)
    shas = []
    for index in range(commits):
        (path / f"file{index}.txt").write_text(f"commit {index}\n", encoding="utf-8")
        git_run(path, "add", f"file{index}.txt")
        git_run(path, "commit", "-q", "-m", f"commit {index}")
        shas.append(git_run(path, "rev-parse", "HEAD"))
    return shas


@unittest.skipUnless(GIT_AVAILABLE, "git is required for local checkout tests")
class AuthSourceTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.state = self.tmp / "state"
        self.log = silent_log(self.tmp)
        self.addCleanup(self.log.close)

    def test_clone_fresh_checks_out_pinned_commit_when_branch_tip_moved(self):
        origin = self.tmp / "origin"
        shas = make_git_repo(origin, commits=2)
        info = ar.ensure_auth_source(
            self.state, None, repo=str(origin), commit=shas[0], logger=self.log
        )
        self.assertEqual(info["source"], "cloned")
        self.assertEqual(info["head"], shas[0])
        self.assertEqual(info["commit_expected"], shas[0])
        self.assertTrue(info["commit_ok"])
        self.assertEqual(info["branch"], None)  # detached at the pinned commit
        self.assertTrue(info["clean"])
        self.assertEqual(git_run(self.state / "AppleAuthStore", "rev-parse", "HEAD"), shas[0])
        self.assertEqual(git_run(self.state / "AppleAuthStore", "show", "-s", "--format=%s", "HEAD"), "commit 0")

    def test_clone_at_branch_tip_verifies_head(self):
        origin = self.tmp / "origin"
        shas = make_git_repo(origin, commits=2)
        info = ar.ensure_auth_source(
            self.state, None, repo=str(origin), commit=shas[1], logger=self.log
        )
        self.assertEqual(info["source"], "cloned")
        self.assertEqual(info["head"], shas[1])
        self.assertEqual(info["branch"], "opd2515-phase2")

    def test_existing_checkout_wrong_commit_is_refused_and_untouched(self):
        checkout = self.state / "AppleAuthStore"
        shas = make_git_repo(checkout, commits=1)
        before = (checkout / "file0.txt").read_bytes()
        with self.assertRaises(ar.AuthRuntimeError) as ctx:
            ar.ensure_auth_source(self.state, None, commit="f" * 40, logger=self.log)
        self.assertIn(shas[0], str(ctx.exception))
        self.assertIn("f" * 40, str(ctx.exception))
        self.assertIn("refusing", str(ctx.exception).lower())
        self.assertEqual(git_run(checkout, "rev-parse", "HEAD"), shas[0])
        self.assertEqual((checkout / "file0.txt").read_bytes(), before)

    def test_existing_valid_checkout_reused_and_skip_clone(self):
        checkout = self.state / "AppleAuthStore"
        shas = make_git_repo(checkout, commits=1)
        info = ar.ensure_auth_source(self.state, None, commit=shas[0], skip_clone=True, logger=self.log)
        self.assertEqual(info["source"], "existing")
        self.assertEqual(info["head"], shas[0])
        self.assertTrue(info["commit_ok"])
        self.assertEqual(info["branch"], "opd2515-phase2")

    def test_auth_src_provided_is_verified_and_never_cloned(self):
        checkout = self.tmp / "provided"
        shas = make_git_repo(checkout, commits=1)
        info = ar.ensure_auth_source(self.state, checkout, commit=shas[0], logger=self.log)
        self.assertEqual(info["source"], "provided")
        self.assertEqual(info["path"], str(checkout.resolve()))
        self.assertFalse((self.state / "AppleAuthStore").exists())

        with self.assertRaises(ar.AuthRuntimeError):
            ar.ensure_auth_source(self.state, checkout, commit="0" * 40, logger=self.log)
        self.assertEqual(git_run(checkout, "rev-parse", "HEAD"), shas[0])

        with self.assertRaises(ar.AuthRuntimeError):
            ar.ensure_auth_source(self.state, self.tmp / "missing", logger=self.log)

    def test_skip_clone_when_missing_raises(self):
        with self.assertRaises(ar.AuthRuntimeError) as ctx:
            ar.ensure_auth_source(self.state, None, skip_clone=True, logger=self.log)
        self.assertIn("skip-clone", str(ctx.exception).lower() + str(ctx.exception).lower().replace("--", ""))

    def test_dirty_tracked_tree_warns_but_verifies(self):
        checkout = self.state / "AppleAuthStore"
        shas = make_git_repo(checkout, commits=1)
        (checkout / "file0.txt").write_text("dirty\n", encoding="utf-8")
        info = ar.ensure_auth_source(self.state, None, commit=shas[0], logger=self.log)
        self.assertTrue(info["commit_ok"])
        self.assertFalse(info["clean"])
        self.assertTrue(any("file0.txt" in line for line in info["tracked_changes"]))
        self.assertTrue(any("uncommitted tracked changes" in warning for warning in self.log.warnings))

    def test_non_git_directory_is_rejected(self):
        (self.state / "AppleAuthStore").mkdir(parents=True)
        with self.assertRaises(ar.AuthRuntimeError):
            ar.ensure_auth_source(self.state, None, skip_clone=True, logger=self.log)

    def test_redact_url_credentials_and_sanitize_repo(self):
        self.assertEqual(
            ar.redact_url_credentials("https://user:secret@example.com/x/y.git"),
            "https://***@example.com/x/y.git",
        )
        self.assertEqual(ar.redact_url_credentials("plain/path"), "plain/path")
        self.assertEqual(
            ar.sanitize_repo_url("https://u:p@example.com/repo.git?token=abc#frag"),
            "https://***@example.com/repo.git",
        )


# ---------------------------------------------------------------------------
# Release tool command, metadata validation and CDHash reporting
# ---------------------------------------------------------------------------


class ToolAndSummaryTests(unittest.TestCase):
    def _meta(self, **overrides):
        meta = {
            "addon_sha256": "a" * 64,
            "trust_sha256": "b" * 64,
            "launchd_plist_cdhash": ar.LAUNCHD_CDHASH_VERIFIED,
            "auth_cdhashes": {**ar.AUTH_CDHASHES_VERIFIED, "launchd_plist": ar.LAUNCHD_CDHASH_VERIFIED},
            "verified_auth_cdhashes_match": True,
            "verified_launchd_cdhash_match": True,
        }
        meta.update(overrides)
        return meta

    def test_build_tool_command_default_and_strict(self):
        args = dict(
            release_dir=Path("/release"),
            base_addon=Path("/state/base-addon/appsync-addon.bin"),
            base_trust=Path("/runtime/owner-trust.bundle"),
            auth_stage=Path("/state/AppleAuthStore/build/runtime-stage"),
            unixnu=Path("/work/work/UniXNU"),
            out_dir=Path("/state/auth-runtime"),
        )
        argv = ar.build_tool_command(**args)
        self.assertEqual(argv[0], sys.executable)
        self.assertEqual(argv[1], "/release/tools/build_auth_runtime.py")
        self.assertNotIn("--require-verified-cdhashes", argv)
        expected_pairs = {
            "--base-addon": "/state/base-addon/appsync-addon.bin",
            "--base-trust": "/runtime/owner-trust.bundle",
            "--auth-stage": "/state/AppleAuthStore/build/runtime-stage",
            "--unixnu": "/work/work/UniXNU",
            "--out-dir": "/state/auth-runtime",
        }
        for flag, value in expected_pairs.items():
            self.assertEqual(argv[argv.index(flag) + 1], value)

        strict_argv = ar.build_tool_command(**args, strict_cdhashes=True)
        self.assertEqual(strict_argv[-1], "--require-verified-cdhashes")
        self.assertEqual(strict_argv[:-1], argv)

    def test_collect_outputs_and_load_metadata_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "auth-runtime"
            (out / "launchd").mkdir(parents=True)
            addon = out / "appsync-addon.bin"
            trust = out / "appsync-owner-trust.bundle"
            addon.write_bytes(b"addon-data")
            trust.write_bytes(b"trust-data")
            (out / "launchd/launchd.plist").write_bytes(b"plist")
            (out / "launchd/launchd.plist.sig").write_bytes(b"sig")
            meta = {
                "addon_sha256": hashlib.sha256(b"addon-data").hexdigest(),
                "trust_sha256": hashlib.sha256(b"trust-data").hexdigest(),
                "addon_bytes": len(b"addon-data"),
                "launchd_plist_cdhash": ar.LAUNCHD_CDHASH_VERIFIED,
                "auth_cdhashes": {**ar.AUTH_CDHASHES_VERIFIED, "launchd_plist": ar.LAUNCHD_CDHASH_VERIFIED},
                "verified_auth_cdhashes_match": True,
                "verified_launchd_cdhash_match": True,
            }
            (out / "build_auth_runtime.json").write_text(json.dumps(meta))
            outputs = ar.collect_outputs(out)
            self.assertEqual(set(outputs), {"addon", "trust", "build_json", "launchd_plist", "launchd_sig"})
            self.assertEqual(outputs["addon"]["sha256"], meta["addon_sha256"])
            self.assertEqual(outputs["addon"]["bytes"], len(b"addon-data"))
            loaded = ar.load_auth_tool_metadata(out)
            self.assertEqual(loaded["addon_sha256"], meta["addon_sha256"])

            meta["addon_sha256"] = "0" * 64
            (out / "build_auth_runtime.json").write_text(json.dumps(meta))
            with self.assertRaises(ar.AuthRuntimeError):
                ar.load_auth_tool_metadata(out)

            meta["addon_sha256"] = outputs["addon"]["sha256"]
            del meta["auth_cdhashes"]
            (out / "build_auth_runtime.json").write_text(json.dumps(meta))
            with self.assertRaises(ar.AuthRuntimeError):
                ar.load_auth_tool_metadata(out)

            (out / "build_auth_runtime.json").unlink()
            with self.assertRaises(ar.AuthRuntimeError):
                ar.collect_outputs(out)

    def test_summarize_cdhashes_all_match(self):
        summary = ar.summarize_cdhashes(self._meta())
        self.assertTrue(summary["verified_auth_cdhashes_match"])
        self.assertTrue(summary["verified_launchd_cdhash_match"])
        self.assertTrue(summary["computed_auth_cdhashes_match"])
        self.assertTrue(summary["computed_launchd_cdhash_match"])
        self.assertEqual(summary["cdhash_differences"], {})
        self.assertEqual(summary["warnings"], [])
        self.assertEqual(summary["auth_cdhashes"]["compat"], ar.AUTH_CDHASHES_VERIFIED["compat"])
        self.assertIn("match", summary["cdhash_note"].lower())

    def test_summarize_cdhashes_auth_mismatch_is_cross_toolchain(self):
        actual = {**ar.AUTH_CDHASHES_VERIFIED, "compat": "1" * 40, "launchd_plist": "2" * 40}
        meta = self._meta(
            auth_cdhashes=actual,
            verified_auth_cdhashes_match=False,
            verified_launchd_cdhash_match=False,
            launchd_plist_cdhash="2" * 40,
        )
        summary = ar.summarize_cdhashes(meta)
        self.assertFalse(summary["verified_auth_cdhashes_match"])
        self.assertFalse(summary["verified_launchd_cdhash_match"])
        self.assertFalse(summary["computed_auth_cdhashes_match"])
        self.assertFalse(summary["computed_launchd_cdhash_match"])
        self.assertEqual(set(summary["cdhash_differences"]), {"compat", "launchd_plist"})
        self.assertEqual(summary["cdhash_differences"]["compat"]["actual"], "1" * 40)
        self.assertEqual(summary["cdhash_differences"]["compat"]["expected"], ar.AUTH_CDHASHES_VERIFIED["compat"])
        note = summary["cdhash_note"]
        self.assertIn("cross-toolchain", note)
        self.assertIn("跨工具链", note)
        self.assertIn("likely", note.lower())
        self.assertIn("--strict-cdhashes", note)

    def test_summarize_cdhashes_launchd_only_difference_is_not_cross_toolchain(self):
        actual = {**ar.AUTH_CDHASHES_VERIFIED, "launchd_plist": "3" * 40}
        meta = self._meta(
            auth_cdhashes=actual,
            verified_auth_cdhashes_match=True,
            verified_launchd_cdhash_match=False,
            launchd_plist_cdhash="3" * 40,
        )
        summary = ar.summarize_cdhashes(meta)
        self.assertTrue(summary["verified_auth_cdhashes_match"])
        self.assertFalse(summary["verified_launchd_cdhash_match"])
        self.assertTrue(summary["computed_auth_cdhashes_match"])
        self.assertFalse(summary["computed_launchd_cdhash_match"])
        self.assertEqual(set(summary["cdhash_differences"]), {"launchd_plist"})
        note = summary["cdhash_note"]
        self.assertIn("not by itself a cross-toolchain", note)
        self.assertIn("715", note)
        self.assertIn("716", note)
        self.assertNotIn("likely a cross-toolchain", note)

    def test_summarize_cdhashes_reports_tool_disagreement_and_missing_values(self):
        actual = {**ar.AUTH_CDHASHES_VERIFIED, "compat": "4" * 40, "launchd_plist": ar.LAUNCHD_CDHASH_VERIFIED}
        meta = self._meta(auth_cdhashes=actual, verified_auth_cdhashes_match=True)  # tool says match, actually not
        summary = ar.summarize_cdhashes(meta)
        self.assertTrue(summary["verified_auth_cdhashes_match"])  # recorded as reported by the tool
        self.assertFalse(summary["computed_auth_cdhashes_match"])
        self.assertTrue(any("disagrees" in warning for warning in summary["warnings"]))

        broken = {**ar.AUTH_CDHASHES_VERIFIED, "launchd_plist": ar.LAUNCHD_CDHASH_VERIFIED}
        del broken["compat"]
        with self.assertRaises(ar.AuthRuntimeError):
            ar.summarize_cdhashes(self._meta(auth_cdhashes=broken))

        with self.assertRaises(ar.AuthRuntimeError):
            ar.summarize_cdhashes(self._meta(auth_cdhashes=None))

    def test_format_human_summary(self):
        summary = ar.summarize_cdhashes(self._meta())
        result = {
            "auth_src": "/state/AppleAuthStore",
            "auth_source": "cloned",
            "auth_head": ar.AUTH_COMMIT,
            "auth_head_ok": True,
            "auth_stage": "/state/AppleAuthStore/build/runtime-stage",
            "build_status": "built",
            "base_addon": "/runtime/gpuaddon.bin",
            "base_addon_sha256": "0" * 64,
            "base_addon_augmented": True,
            "launchd_cache_source": "os-image",
            "base_trust": "/runtime/owner-trust.bundle",
            "base_trust_sha256": "1" * 64,
            "out_dir": "/state/auth-runtime",
            "addon_sha256": "2" * 64,
            "addon_bytes": 123,
            "trust_sha256": "3" * 64,
            "launchd_plist_cdhash": ar.LAUNCHD_CDHASH_VERIFIED,
            "auth_cdhashes": summary["auth_cdhashes"],
            "expected_auth_cdhashes": summary["expected_auth_cdhashes"],
            "verified_auth_cdhashes_match": True,
            "verified_launchd_cdhash_match": True,
            "cdhash_note": summary["cdhash_note"],
            "warnings": [],
            "log_path": "/state/logs/auth-runtime.log",
        }
        text = ar.format_human_summary(result)
        self.assertIn("2" * 64, text)
        self.assertIn("3" * 64, text)
        self.assertIn("[MATCH]", text)
        self.assertIn("/state/logs/auth-runtime.log", text)
        self.assertIn("os-image", text)
        result["verified_auth_cdhashes_match"] = False
        result["auth_cdhashes"] = {**summary["auth_cdhashes"], "compat": "9" * 40}
        result["cdhash_note"] = "cross-toolchain note"
        text = ar.format_human_summary(result)
        self.assertIn("[DIFF]", text)
        self.assertIn("cross-toolchain note", text)


# ---------------------------------------------------------------------------
# Offline pipeline integration (mocked tool and codesign/hdiutil boundaries)
# ---------------------------------------------------------------------------


class PipelineIntegrationTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.work, self.unixnu, self.runtime, self.base_addon, self.base_trust, self.generated = (
            make_minimal_work(self.tmp, launchd="both", jobs=2)
        )
        self.state = self.tmp / "state"
        self.auth_path = self.state / "AppleAuthStore"
        make_auth_stage(self.auth_path / "build" / "runtime-stage")
        self.auth_info = {
            "path": str(self.auth_path),
            "source": "existing",
            "head": ar.AUTH_COMMIT,
            "commit_expected": ar.AUTH_COMMIT,
            "commit_ok": True,
            "branch": "opd2515-phase2",
            "tracked_changes": [],
            "clean": True,
        }
        self.page_sizes = {key: 4096 for key in ("compat", "anisetted", "nacd", "sapd")}

    def _run(self, meta, *, strict=False, skip_build=True):
        out_dir_holder = {}

        def fake_run_tool(out_dir, command, logger=None):
            out = Path(out_dir)
            out.mkdir(parents=True, exist_ok=True)
            addon_bytes = b"merged-addon-bytes"
            trust_bytes = b"merged-trust-bytes"
            (out / "appsync-addon.bin").write_bytes(addon_bytes)
            (out / "appsync-owner-trust.bundle").write_bytes(trust_bytes)
            (out / "launchd").mkdir(exist_ok=True)
            (out / "launchd" / "launchd.plist").write_bytes(launchd_plist_bytes(3))
            (out / "launchd" / "launchd.plist.sig").write_bytes(b"sig")
            built = dict(meta)
            built["addon_sha256"] = hashlib.sha256(addon_bytes).hexdigest()
            built["trust_sha256"] = hashlib.sha256(trust_bytes).hexdigest()
            built["addon_bytes"] = len(addon_bytes)
            (out / "build_auth_runtime.json").write_text(json.dumps(built, indent=2), encoding="utf-8")
            out_dir_holder["out"] = out
            return built

        with mock.patch.object(ar, "ensure_auth_source", side_effect=lambda *a, **k: dict(self.auth_info)), \
                mock.patch.object(ar, "verify_auth_pagesizes", return_value=dict(self.page_sizes)), \
                mock.patch.object(ar, "run_auth_tool", side_effect=fake_run_tool):
            result = ar.build_auth_runtime(
                self.work, self.state, ROOT,
                skip_build=skip_build, strict_cdhashes=strict, console=False,
            )
        return result

    def _meta(self, *, auth_match=True, launchd_match=False, launchd_hash="5" * 40, compat=None):
        auth = dict(ar.AUTH_CDHASHES_VERIFIED)
        if compat is not None:
            auth["compat"] = compat
        return {
            "auth_cdhashes": {**auth, "launchd_plist": launchd_hash},
            "launchd_plist_cdhash": launchd_hash,
            "verified_auth_cdhashes_match": auth_match,
            "verified_launchd_cdhash_match": launchd_match,
        }

    def test_pipeline_summary_records_cross_toolchain_mismatch(self):
        meta = self._meta(auth_match=False, launchd_match=False, compat="9" * 40)
        result = self._run(meta)
        self.assertTrue(result["ok"])
        self.assertEqual(result["build_status"], "skipped_by_flag")
        self.assertFalse(result["base_addon_augmented"])
        self.assertEqual(result["launchd_cache_source"], "base-addon")
        self.assertEqual(result["base_addon"], str(self.base_addon.resolve()))
        self.assertEqual(result["base_addon_sha256"], hashlib.sha256(self.base_addon.read_bytes()).hexdigest())
        self.assertEqual(result["addon_sha256"], hashlib.sha256(b"merged-addon-bytes").hexdigest())
        self.assertEqual(result["trust_sha256"], hashlib.sha256(b"merged-trust-bytes").hexdigest())
        self.assertEqual(result["outputs"]["addon"]["sha256"], result["addon_sha256"])
        self.assertEqual(result["verified_auth_cdhashes_match"], False)
        self.assertEqual(result["verified_launchd_cdhash_match"], False)
        self.assertEqual(result["computed_auth_cdhashes_match"], False)
        self.assertIn("compat", result["cdhash_differences"])
        self.assertIn("launchd_plist", result["cdhash_differences"])
        self.assertNotIn("--require-verified-cdhashes", result["auth_tool_command"])
        self.assertIn("cross-toolchain", result["cdhash_note"])
        self.assertIn("跨工具链", result["cdhash_note"])
        self.assertTrue(any("AppleAuthStore CDHashes differ" in warning for warning in result["warnings"]))
        self.assertEqual(result["auth_cdhashes"]["compat"], "9" * 40)
        self.assertEqual(result["auth_head"], ar.AUTH_COMMIT)
        self.assertTrue(result["auth_stage_complete"])
        self.assertEqual(result["auth_page_sizes"], self.page_sizes)
        self.assertEqual(result["build_auth_runtime"]["verified_auth_cdhashes_match"], False)
        self.assertEqual(result["build_auth_runtime"]["launchd_plist_cdhash"], "5" * 40)
        self.assertTrue(Path(result["log_path"]).is_file())
        self.assertEqual(result["state_dir"], str(self.state.resolve()))
        # The base addon is never rewritten by the pipeline.
        self.assertEqual(hashlib.sha256(self.base_addon.read_bytes()).hexdigest(), result["base_addon_sha256"])
        # Entire result must be JSON-serializable for --json mode.
        encoded = json.dumps(result)
        self.assertIn("verified_auth_cdhashes_match", encoded)

    def test_pipeline_strict_mode_allows_clean_base_launchd_difference(self):
        # Clean public base: 715 OS launchd jobs + 3 auth jobs = 718, so the
        # merged launchd CDHash legitimately differs from the maintainer's 719-job
        # base (which included opd-debugd).  --strict-cdhashes pins the four
        # AppleAuthStore CDHashes (via the release tool), not the launchd hash.
        meta = self._meta(auth_match=True, launchd_match=False, launchd_hash="6" * 40)
        result = self._run(meta, strict=True)
        self.assertTrue(result["ok"])
        self.assertTrue(result["strict_cdhashes"])
        self.assertEqual(result["auth_tool_command"][-1], "--require-verified-cdhashes")
        self.assertTrue(result["verified_auth_cdhashes_match"])
        self.assertTrue(result["computed_auth_cdhashes_match"])
        self.assertFalse(result["verified_launchd_cdhash_match"])
        self.assertFalse(result["computed_launchd_cdhash_match"])
        self.assertEqual(set(result["cdhash_differences"]), {"launchd_plist"})
        self.assertTrue(any("launchd cache CDHash differs" in warning for warning in result["warnings"]))
        self.assertIn("not by itself a cross-toolchain", result["cdhash_note"])
        self.assertIn("715", result["cdhash_note"])
        self.assertIn("716", result["cdhash_note"])

    def test_pipeline_strict_mode_fails_on_auth_cdhash_mismatch(self):
        meta = self._meta(auth_match=False, launchd_match=True,
                          launchd_hash=ar.LAUNCHD_CDHASH_VERIFIED, compat="8" * 40)
        with self.assertRaises(ar.AuthRuntimeError) as ctx:
            self._run(meta, strict=True)
        self.assertIn("--strict-cdhashes", str(ctx.exception))
        self.assertIn("AppleAuthStore CDHashes", str(ctx.exception))
        self.assertTrue(Path(getattr(ctx.exception, "log_path")).is_file())
        self.assertEqual(getattr(ctx.exception, "stage"), "summarize")

    def test_pipeline_detects_tampered_base_runtime_files(self):
        original_fake = self._meta(auth_match=True, launchd_match=True, launchd_hash=ar.LAUNCHD_CDHASH_VERIFIED)

        def tampering_run_tool(out_dir, command, logger=None):
            self.base_addon.write_bytes(b"tampered")
            return original_fake

        with mock.patch.object(ar, "ensure_auth_source", side_effect=lambda *a, **k: dict(self.auth_info)), \
                mock.patch.object(ar, "verify_auth_pagesizes", return_value=dict(self.page_sizes)), \
                mock.patch.object(ar, "run_auth_tool", side_effect=tampering_run_tool):
            with self.assertRaises(ar.AuthRuntimeError) as ctx:
                ar.build_auth_runtime(self.work, self.state, ROOT, skip_build=True, console=False)
        self.assertIn("base addon changed", str(ctx.exception))


# ---------------------------------------------------------------------------
# CLI contract: --help and a single JSON object on stdout for --json
# ---------------------------------------------------------------------------


class CliTests(unittest.TestCase):
    def test_help_lists_expected_flags(self):
        proc = subprocess.run(
            [sys.executable, "-B", str(SCRIPT), "--help"],
            capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        for flag in ("--work", "--state-dir", "--release-dir", "--auth-src", "--strict-cdhashes",
                     "--force", "--skip-clone", "--skip-build", "--json"):
            self.assertIn(flag, proc.stdout)

    def test_json_failure_is_single_object_with_log_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            state = tmp_path / "state"
            proc = subprocess.run(
                [sys.executable, "-B", str(SCRIPT),
                 "--work", str(tmp_path / "missing-work"),
                 "--state-dir", str(state),
                 "--release-dir", str(ROOT),
                 "--json"],
                capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(proc.returncode, 1, proc.stderr)
            obj, end = json.JSONDecoder().raw_decode(proc.stdout.lstrip())
            self.assertEqual(proc.stdout.lstrip()[end:].strip(), "", "stdout must contain exactly one JSON object")
            self.assertIsInstance(obj, dict)
            self.assertFalse(obj["ok"])
            self.assertEqual(obj["tool"], "auth_runtime")
            self.assertEqual(obj["error_type"], "AuthRuntimeError")
            self.assertIn("work directory not found", obj["error"])
            self.assertEqual(obj["stage"], "resolve-workspace")
            self.assertEqual(obj["log_path"], str((state / "logs" / "auth-runtime.log").resolve()))
            self.assertTrue(Path(obj["log_path"]).is_file())
            self.assertIn("FAILED", Path(obj["log_path"]).read_text(encoding="utf-8"))
            self.assertIn("ERROR", proc.stderr)
            self.assertNotIn("Traceback", proc.stderr)


if __name__ == "__main__":
    unittest.main()
