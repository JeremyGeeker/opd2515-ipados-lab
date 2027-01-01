#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""Build and merge the 4 KiB AppleAuthStore runtime layer for OPD2515 iPadOS 27.

This is the host-side ``auth`` stage of the ``opd2515-ipados27-install`` skill.
It is stdlib-only (Python 3.9+) and never opens ADB, never writes p16/p17 and
never modifies the baseline runtime directory produced by
``./unixnu runtime --init-data``.  Everything it creates lives under
``--state-dir`` (plus the AppleAuthStore checkout's own ``build/`` directory):

  1. parse ``<unixnu>/out/.../runtime/generated.json`` for the base addon and
     owner-trust bundle;
  2. clone ``JeremyGeeker/AppleAuthStore`` branch ``opd2515-phase2`` into
     ``<STATE>/AppleAuthStore`` (or use ``--auth-src``) and refuse to continue
     unless HEAD is exactly ``808f30363e053c0cc85ffdbd89b9cb2bf82c053b``;
  3. build ``build/runtime-stage`` with ``--pagesize 4096``.  The four build
     scripts run first, **then** ``build/runtime-stage/daemons`` is created and
     the three daemon plists are copied (``build-compat.py`` wipes the stage
     directory, so the upstream doc's mkdir order is wrong);
  4. fetch the FairPlay engines / AOSKit and copy ``GKCentralCache.momd`` out
     of the decrypted 24A446 OS image (read-only ``hdiutil`` attach, detached
     in ``finally``);
  5. if the base addon lacks ``xpc/launchd.plist(.sig)``, extract
     ``/System/Library/xpc/launchd.plist`` from the same OS image, sign it
     detached at 4096-byte pages with identifier
     ``org.unixnu.wifi.launchd-cache`` and merge it into a *temporary* base
     addon under ``<STATE>/base-addon/`` using ``addon-add-dir.py``;
  6. invoke ``<RELEASE>/tools/build_auth_runtime.py``
     (``--require-verified-cdhashes`` only with ``--strict-cdhashes``);
  7. validate and record the merged addon/trust hashes, page sizes and
     CDHashes.  Cross-toolchain CDHash differences are recorded with a warning
   by default; ``--strict-cdhashes`` only enforces the four AppleAuthStore
   reference CDHashes.  The merged launchd cache CDHash is always recorded,
   because a clean base has a different launchd job count (issue #7 was
   verified on-device with cross-toolchain CDHashes).

CLI:
  python3 auth_runtime.py --work <WORK> --state-dir <STATE> --release-dir <RELEASE> \\
      [--auth-src <dir>] [--auth-stage <dir>] [--strict-cdhashes] [--force] \\
      [--skip-clone] [--skip-build] [--json]

With ``--json`` stdout contains exactly one JSON object (logs go to stderr and
``<STATE>/logs/auth-runtime.log``).  Failures exit non-zero and include the log
path and the failing stage.

Module API for orchestrators:
  result = build_auth_runtime(work, state_dir, release_dir, auth_src=None,
                              strict_cdhashes=False, force=False,
                              skip_clone=False, skip_build=False)
The pure helpers (``build_step_plan``, ``launchd_cache_status``,
``plan_launchd_repair``, ``resolve_runtime_assets``, ``os_dmg_candidates``,
``parse_hdiutil_attach_plist``, ``summarize_cdhashes``, ...) are intentionally
side-effect free so they can be unit-tested without macOS, hdiutil or network.
"""
import argparse
import collections.abc
import contextlib
import dataclasses
import datetime as dt
import hashlib
import importlib.util
import json
import os
import plistlib
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
from collections import deque
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, Iterator, List, Mapping, Optional, Sequence, Tuple

TOOL_NAME = "auth_runtime"
TOOL_VERSION = "1.0"
SCHEMA_VERSION = 1

AUTH_REPO = "https://github.com/JeremyGeeker/AppleAuthStore.git"
AUTH_BRANCH = "opd2515-phase2"
AUTH_COMMIT = "808f30363e053c0cc85ffdbd89b9cb2bf82c053b"

OS_BUILD = "24A446"
OS_PROFILE = "ipados-27.0.1-24A446"
BOARD = "opd2515_ipados27"
DECRYPTED_REL = Path("out/ipsw") / OS_BUILD
RUNTIME_REL = Path("out/opd2515") / OS_PROFILE / BOARD / "runtime"
LOG_REL = Path("logs") / "auth-runtime.log"
AUTH_STAGE_REL = Path("build") / "runtime-stage"

AUTH_FILES = {
    "compat": "lib/libunixnu_apple_auth_store.dylib",
    "anisetted": "bin/unixnu-anisetted",
    "nacd": "bin/unixnu-nacd",
    "sapd": "bin/unixnu-sapd",
}
DAEMON_PLISTS = {
    "org.unixnu.anisetted": "org.unixnu.anisetted.plist",
    "org.unixnu.nacd": "org.unixnu.nacd.plist",
    "org.unixnu.sapd": "org.unixnu.sapd.plist",
}
DAEMON_SOURCES = {
    "org.unixnu.anisetted": "anisetted/org.unixnu.anisetted.plist",
    "org.unixnu.nacd": "nacd/org.unixnu.nacd.plist",
    "org.unixnu.sapd": "sapd/org.unixnu.sapd.plist",
}
AUTH_STAGE_REQUIRED = [
    "lib/libunixnu_apple_auth_store.dylib",
    "bin/unixnu-anisetted",
    "bin/unixnu-nacd",
    "bin/unixnu-sapd",
    "bin/unixnu-fp-engines/libCoreFP.so",
    "bin/unixnu-fp-engines/libstoreapi.so",
    "bin/unixnu-fp-engines/AOSKit_x86_64.zlib",
    "bin/GKCentralCache.momd/VersionInfo.plist",
    "bin/GKCentralCache.momd/GKCentralCache.mom",
    "bin/GKCentralCache.momd/GKCentralCache.omo",
    "daemons/org.unixnu.anisetted.plist",
    "daemons/org.unixnu.nacd.plist",
    "daemons/org.unixnu.sapd.plist",
]

LAUNCHD_ENTRIES = ("xpc/launchd.plist", "xpc/launchd.plist.sig")
LAUNCHD_IDENTIFIER = "org.unixnu.wifi.launchd-cache"
GK_CENTRAL_REL = Path("usr/libexec/GKCentralCache.momd")
GK_REQUIRED_FILES = ("VersionInfo.plist", "GKCentralCache.mom", "GKCentralCache.omo")
LAUNCHD_PLIST_REL = Path("System/Library/xpc/launchd.plist")

# Maintainer reference values from the verified 2026-12-30 opd2515-phase2
# 4 KiB build (mirrors tools/build_auth_runtime.py).
AUTH_CDHASHES_VERIFIED = {
    "compat": "fe54468104a458ab8f7b1c8aa473553b16cda9fe",
    "anisetted": "78b31e533da9ad363d1c99546a081592c30750c8",
    "nacd": "36e715380f4f8fa121b479ac0f94e346a1519318",
    "sapd": "5426e012a9973069df54d7146237cf4af3763d59",
}
LAUNCHD_CDHASH_VERIFIED = "960466da2b45f36613cb22bcb821979cf53c5e2a"
CDHASH_KEYS = ("compat", "anisetted", "nacd", "sapd", "launchd_plist")

_URL_USERINFO_RE = re.compile(r"([A-Za-z][A-Za-z0-9+.-]*://)([^/\s@]+)@")
_HEX40_RE = re.compile(r"^[0-9a-f]{40}$")
_CDHASH_RE = re.compile(r"^CDHash=([0-9a-f]{40})$", re.M)
_PAGESIZE_RE = re.compile(r"^Page size=(\d+)$", re.M)


# ---------------------------------------------------------------------------
# Errors and small utilities
# ---------------------------------------------------------------------------


class AuthRuntimeError(RuntimeError):
    """Expected, user-actionable failure in the auth runtime pipeline."""


def redact_url_credentials(value: Any) -> str:
    """Hide ``scheme://user:password@host`` userinfo before anything is logged."""
    return _URL_USERINFO_RE.sub(r"\1***@", str(value))


def sanitize_repo_url(url: str) -> str:
    """Redact credentials and query/fragment from a clone URL for display."""
    redacted = redact_url_credentials(url)
    try:
        parts = urllib.parse.urlsplit(redacted)
        if parts.query or parts.fragment:
            parts = parts._replace(query="", fragment="")
        return urllib.parse.urlunsplit(parts)
    except Exception:  # noqa: BLE001 - display helper only
        return redacted


def _stderr_summary(text: str, max_lines: int = 25, max_chars: int = 5000) -> str:
    if not text:
        return ""
    lines = str(text).splitlines()
    if len(lines) > max_lines:
        lines = lines[-max_lines:]
    out = "\n".join(lines)
    if len(out) > max_chars:
        out = "..." + out[-max_chars:]
    return out


def now_iso() -> str:
    return dt.datetime.now().astimezone().isoformat()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(8 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _is_within(path: Path, parent: Path) -> bool:
    try:
        Path(path).expanduser().resolve().relative_to(Path(parent).expanduser().resolve())
        return True
    except ValueError:
        return False


def _remove_path(path: Path) -> None:
    path = Path(path)
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)


def _write_bytes_atomic(path: Path, data: bytes, mode: int = 0o644) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp-auth-runtime")
    tmp.write_bytes(data)
    os.chmod(tmp, mode)
    os.replace(tmp, path)


def _assert_under(path: Path, parent: Path, what: str) -> None:
    if not _is_within(path, parent):
        raise AuthRuntimeError(f"refusing to write {what} outside {parent}: {path}")


class CommandError(AuthRuntimeError):
    """An external command failed; the message carries a redacted stderr tail."""

    def __init__(
        self,
        argv: Sequence[Any],
        returncode: int,
        stdout: str = "",
        stderr: str = "",
        cwd: Optional[Any] = None,
    ) -> None:
        self.argv = [str(a) for a in argv]
        self.returncode = int(returncode)
        self.stdout_tail = redact_url_credentials(stdout or "")
        self.stderr_tail = redact_url_credentials(stderr or "")
        self.cwd = str(cwd) if cwd is not None else None
        display = " ".join(shlex.quote(a) for a in self.argv)
        detail = _stderr_summary(self.stderr_tail) or _stderr_summary(self.stdout_tail)
        message = f"command failed (exit {self.returncode}): {display}"
        if self.cwd:
            message += f" (cwd={self.cwd})"
        if detail:
            message += f"\nstderr summary:\n{detail}"
        super().__init__(message)


@dataclasses.dataclass
class CmdResult:
    argv: List[str]
    returncode: int
    stdout: str
    stderr: str


@dataclasses.dataclass
class MountedImage:
    """A card image attached read-only via hdiutil."""

    dmg: Path
    mount_points: List[Path]
    devices: List[str]


class _NullLogger:
    """Silent logger used when helpers are called programmatically."""

    warnings: List[str] = []
    stage = ""

    def info(self, _message: str) -> None:
        pass

    def warn(self, message: str) -> None:
        self.warnings.append(str(message))

    def error(self, _message: str) -> None:
        pass

    def command(self, _argv: Sequence[Any], _cwd: Optional[Any] = None) -> None:
        pass


# ---------------------------------------------------------------------------
# Logging (file + streaming console; stdout stays clean in --json mode)
# ---------------------------------------------------------------------------


class RuntimeLogger:
    """Append-only log file plus optional console mirror.

    In ``--json`` mode informational lines go to stderr so stdout can carry a
    single JSON document.  Warnings and errors always go to stderr.
    """

    def __init__(self, log_path: Path, *, to_stderr: bool = False, console: bool = True) -> None:
        self.log_path = Path(log_path)
        self.to_stderr = to_stderr
        self.console = console
        self.warnings: List[str] = []
        self.stage = "init"
        self._lock = threading.Lock()
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self._fh = self.log_path.open("a", encoding="utf-8")
        self._fh.write(f"\n==== {TOOL_NAME} run {now_iso()} ====\n")
        self._fh.flush()

    def _emit(
        self,
        prefix: str,
        message: Any,
        *,
        stream: Optional[Any] = None,
        console: Optional[bool] = None,
    ) -> None:
        text = f"{prefix}{redact_url_credentials(message)}"
        with self._lock:
            if self._fh and not self._fh.closed:
                self._fh.write(text + "\n")
                self._fh.flush()
            if self.console if console is None else console:
                target = stream if stream is not None else (sys.stderr if self.to_stderr else sys.stdout)
                print(text, file=target, flush=True)

    def info(self, message: Any) -> None:
        stamp = dt.datetime.now().strftime("%H:%M:%S")
        self._emit(f"[{stamp}] [auth] ", message)

    def warn(self, message: Any) -> None:
        self.warnings.append(str(message))
        stamp = dt.datetime.now().strftime("%H:%M:%S")
        self._emit(f"[{stamp}] [auth] WARNING: ", message, stream=sys.stderr, console=self.console)

    def error(self, message: Any) -> None:
        stamp = dt.datetime.now().strftime("%H:%M:%S")
        self._emit(f"[{stamp}] [auth] ERROR: ", message, stream=sys.stderr, console=self.console)

    def command(self, argv: Sequence[Any], cwd: Optional[Any] = None) -> None:
        display = " ".join(shlex.quote(str(a)) for a in argv)
        suffix = f"  (cwd={cwd})" if cwd else ""
        self.info(f"$ {display}{suffix}")

    def close(self) -> None:
        with self._lock:
            if self._fh and not self._fh.closed:
                self._fh.close()


# ---------------------------------------------------------------------------
# Subprocess helpers
# ---------------------------------------------------------------------------


def build_env() -> Dict[str, str]:
    """Environment for cross-build subprocesses: never leak SDKROOT, no .pyc."""
    env = dict(os.environ)
    env.pop("SDKROOT", None)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def git_env() -> Dict[str, str]:
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["LC_ALL"] = "C"
    return env


def run_capture(
    argv: Sequence[Any],
    *,
    cwd: Optional[Path] = None,
    env: Optional[Mapping[str, str]] = None,
) -> CmdResult:
    """Run a command without streaming and return captured output."""
    args = [str(a) for a in argv]
    try:
        proc = subprocess.run(
            args,
            cwd=str(cwd) if cwd is not None else None,
            env=dict(env) if env is not None else None,
            capture_output=True,
            text=True,
            errors="replace",
        )
    except FileNotFoundError as exc:
        raise AuthRuntimeError(f"required executable not found: {args[0]}") from exc
    return CmdResult(argv=args, returncode=proc.returncode, stdout=proc.stdout or "", stderr=proc.stderr or "")


def _require_ok(result: CmdResult, cwd: Optional[Any] = None) -> CmdResult:
    if result.returncode != 0:
        raise CommandError(result.argv, result.returncode, result.stdout, result.stderr, cwd=cwd)
    return result


def run_streaming(
    argv: Sequence[Any],
    *,
    logger: Optional[Any] = None,
    cwd: Optional[Path] = None,
    env: Optional[Mapping[str, str]] = None,
    display_argv: Optional[Sequence[Any]] = None,
) -> None:
    """Run a long command, streaming stdout/stderr to the logger as it runs.

    On failure a :class:`CommandError` carries the stderr tail so callers can
    surface an actionable summary without dumping the entire build log.
    """
    log = logger if logger is not None else _NullLogger()
    args = [str(a) for a in argv]
    shown = [str(a) for a in display_argv] if display_argv is not None else args
    log.command(shown, cwd=cwd)
    started = time.monotonic()
    try:
        proc = subprocess.Popen(
            args,
            cwd=str(cwd) if cwd is not None else None,
            env=dict(env) if env is not None else None,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            errors="replace",
            bufsize=1,
        )
    except FileNotFoundError as exc:
        raise AuthRuntimeError(f"required executable not found: {args[0]}") from exc

    out_tail: "deque[str]" = deque(maxlen=80)
    err_tail: "deque[str]" = deque(maxlen=80)

    def pump(pipe: Any, tail: "deque[str]", prefix: str) -> None:
        try:
            for line in iter(pipe.readline, ""):
                text = line.rstrip("\n")
                tail.append(text)
                log.info(prefix + text)
        finally:
            try:
                pipe.close()
            except Exception:  # noqa: BLE001 - best effort close
                pass

    threads = [
        threading.Thread(target=pump, args=(proc.stdout, out_tail, "  | "), daemon=True),
        threading.Thread(target=pump, args=(proc.stderr, err_tail, "  ! "), daemon=True),
    ]
    for thread in threads:
        thread.start()
    returncode = proc.wait()
    for thread in threads:
        thread.join()
    elapsed = time.monotonic() - started
    if returncode != 0:
        raise CommandError(
            shown,
            returncode,
            stdout="\n".join(out_tail),
            stderr="\n".join(err_tail),
            cwd=cwd,
        )
    log.info(f"  (exit 0 in {elapsed:.1f}s)")


# ---------------------------------------------------------------------------
# Pure path / configuration helpers
# ---------------------------------------------------------------------------


def resolve_unixnu_root(work: Path) -> Path:
    """Resolve ``<WORK>/work/UniXNU`` from the workspace root (or UniXNU itself)."""
    root = Path(work).expanduser().resolve()
    candidates = [root / "work" / "UniXNU", root / "UniXNU"]
    if (root / "unixnu").exists() or (root / "scripts" / "addon-add-dir.py").is_file():
        candidates.append(root)
    for candidate in candidates:
        if candidate.is_dir():
            return candidate.resolve()
    checked = ", ".join(str(c) for c in candidates)
    raise AuthRuntimeError(
        f"UniXNU workspace not found under {root} (checked: {checked}); "
        "pass --work <WORK> (the Build #51.7 workspace that contains work/UniXNU)"
    )


def find_generated_json(unixnu: Path) -> Path:
    """Locate ``runtime/generated.json`` (canonical path first, then glob)."""
    root = Path(unixnu).expanduser().resolve()
    preferred = root / RUNTIME_REL / "generated.json"
    if preferred.is_file():
        return preferred
    patterns = ["out/opd2515/*/*/runtime/generated.json", "out/opd2515/*/runtime/generated.json"]
    found: List[Path] = []
    for pattern in patterns:
        for path in root.glob(pattern):
            if path.is_file():
                resolved = path.resolve()
                if resolved not in found:
                    found.append(resolved)
    found.sort()
    if not found:
        raise AuthRuntimeError(
            f"runtime/generated.json not found under {root}; run './unixnu runtime --init-data' first "
            f"(expected e.g. {preferred})"
        )
    if len(found) > 1:
        matching = [p for p in found if OS_PROFILE in p.parts and BOARD in p.parts]
        if len(matching) == 1:
            return matching[0]
        listing = ", ".join(str(p) for p in found)
        raise AuthRuntimeError(f"multiple runtime/generated.json candidates found; pass a cleaner workspace: {listing}")
    return found[0]


def _infer_unixnu_from_generated(generated_json: Path) -> Path:
    path = Path(generated_json).resolve()
    for ancestor in path.parents:
        if (ancestor / "scripts" / "addon-add-dir.py").is_file() or (ancestor / "unixnu").is_file():
            return ancestor
    # <unixnu>/out/opd2515/<os>/<board>/runtime/generated.json -> parents[5]
    if len(path.parents) > 5:
        return path.parents[5]
    return path.parent


def _resolve_asset(raw: Any, runtime_dir: Path, unixnu: Path, key: str) -> Path:
    if not isinstance(raw, str) or not raw.strip():
        raise AuthRuntimeError(f"runtime/generated.json key {key!r} must be a non-empty path string")
    path = Path(raw).expanduser()
    if path.is_absolute():
        return path.resolve()
    for base in (runtime_dir, unixnu):
        candidate = base / path
        if candidate.is_file():
            return candidate.resolve()
    return (runtime_dir / path).resolve()


def resolve_runtime_assets(generated_json: Path, unixnu: Optional[Path] = None) -> Dict[str, Any]:
    """Parse generated.json and resolve the base addon/trust paths.

    Relative values are resolved against the runtime directory first and then
    against the UniXNU root; absolute values (the common case) are kept.
    """
    gen = Path(generated_json).expanduser().resolve()
    if not gen.is_file():
        raise AuthRuntimeError(f"runtime/generated.json not found: {gen}")
    try:
        data = json.loads(gen.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 - report parse error clearly
        raise AuthRuntimeError(f"cannot parse {gen}: {exc}") from exc
    if not isinstance(data, dict):
        raise AuthRuntimeError(f"{gen}: expected a JSON object, got {type(data).__name__}")
    runtime_dir = gen.parent
    inferred_unixnu = Path(unixnu).expanduser().resolve() if unixnu is not None else _infer_unixnu_from_generated(gen)
    missing_keys = [key for key in ("gpu_addon", "trust_cache") if key not in data]
    if missing_keys:
        raise AuthRuntimeError(
            f"{gen} is missing required key(s) {missing_keys}; present keys: {sorted(data)} "
            "(expected gpu_addon and trust_cache from './unixnu runtime --init-data')"
        )
    base_addon = _resolve_asset(data["gpu_addon"], runtime_dir, inferred_unixnu, "gpu_addon")
    base_trust = _resolve_asset(data["trust_cache"], runtime_dir, inferred_unixnu, "trust_cache")
    missing_files = [str(p) for p in (base_addon, base_trust) if not p.is_file()]
    if missing_files:
        raise AuthRuntimeError(f"base runtime file(s) referenced by {gen} do not exist: {missing_files}")
    return {
        "generated_json": gen,
        "runtime_dir": runtime_dir,
        "unixnu": inferred_unixnu,
        "gpu_addon": base_addon,
        "trust_cache": base_trust,
        "base_addon": base_addon,
        "base_trust": base_trust,
        "data_ramdisk": data.get("data_ramdisk"),
        "raw_keys": sorted(data),
    }


def missing_auth_stage_files(stage: Path) -> List[str]:
    """Return required auth-stage artifacts that are absent or empty."""
    root = Path(stage)
    missing: List[str] = []
    for rel in AUTH_STAGE_REQUIRED:
        path = root / rel
        try:
            ok = path.is_file() and path.stat().st_size > 0
        except OSError:
            ok = False
        if not ok:
            missing.append(rel)
    return missing


def _stage_arg_for(stage_dir: Path, auth_src: Path) -> str:
    """Use a docs-style relative path when the stage lives inside the checkout."""
    try:
        rel = Path(stage_dir).resolve().relative_to(Path(auth_src).resolve())
        return rel.as_posix() or "."
    except ValueError:
        return str(Path(stage_dir).resolve())


def build_step_plan(
    auth_src: Path,
    stage_dir: Optional[Path] = None,
    python_executable: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Return the ordered build steps for the AppleAuthStore runtime-stage.

    Order is significant: ``build-compat.py`` deletes and recreates
    ``build/runtime-stage``, so the ``mkdir`` step and the daemon-plist copies
    must come *after* all four build scripts (and before the fetch steps).
    """
    src = Path(auth_src).expanduser().resolve()
    stage = Path(stage_dir).expanduser().resolve() if stage_dir is not None else src / AUTH_STAGE_REL
    stage_arg = _stage_arg_for(stage, src)
    py = python_executable or sys.executable
    cwd = str(src)
    steps: List[Dict[str, Any]] = []

    def run(label: str, argv: List[str]) -> None:
        steps.append({"kind": "run", "label": label, "argv": [str(a) for a in argv], "cwd": cwd})

    run("build-compat.py (4 KiB page signature)",
        [py, "scripts/build-compat.py", "--output", stage_arg, "--pagesize", "4096"])
    run("build-anisetted.py (4 KiB page signature)",
        [py, "scripts/build-anisetted.py", "--output", f"{stage_arg}/bin/unixnu-anisetted",
         "--pagesize", "4096", "--sign"])
    run("build-nacd.py (4 KiB page signature)",
        [py, "nacd/scripts/build-nacd.py", "--output", f"{stage_arg}/bin/unixnu-nacd",
         "--pagesize", "4096", "--sign"])
    run("build-sapd.py (4 KiB page signature)",
        [py, "sapd/scripts/build-sapd.py", "--output", f"{stage_arg}/bin/unixnu-sapd",
         "--pagesize", "4096", "--sign"])

    # build-compat.py rmtree'd the stage directory; recreate the directories it
    # does not create before copying the daemon plists.
    steps.append({
        "kind": "mkdir",
        "label": "mkdir runtime-stage directories (after build scripts, before plist copies)",
        "cwd": cwd,
        "paths": [stage_arg, f"{stage_arg}/bin", f"{stage_arg}/daemons", f"{stage_arg}/lib"],
    })

    for label, filename in DAEMON_PLISTS.items():
        source = DAEMON_SOURCES[label]
        steps.append({
            "kind": "copy",
            "label": f"copy {source} -> {stage_arg}/daemons/{filename}",
            "cwd": cwd,
            "src": source,
            "dst": f"{stage_arg}/daemons/{filename}",
        })

    run("fetch-fp-engines.py (cached FairPlay engines)",
        [py, "sapd/scripts/fetch-fp-engines.py", "--cache-dir", ".cache/fp-engines",
         "--output", f"{stage_arg}/bin/unixnu-fp-engines"])
    run("fetch-aoskit.py (cached AOSKit slice)",
        [py, "sapd/scripts/fetch-aoskit.py", "--cache-dir", ".cache/aoskit",
         "--output", f"{stage_arg}/bin/unixnu-fp-engines"])
    return steps


def build_tool_command(
    release_dir: Path,
    base_addon: Path,
    base_trust: Path,
    auth_stage: Path,
    unixnu: Path,
    out_dir: Path,
    *,
    strict_cdhashes: bool = False,
    python_executable: Optional[str] = None,
) -> List[str]:
    """Build the tools/build_auth_runtime.py command line (strict is opt-in)."""
    py = python_executable or sys.executable
    tool = Path(release_dir).expanduser().resolve() / "tools" / "build_auth_runtime.py"
    argv = [
        py,
        str(tool),
        "--base-addon", str(Path(base_addon).expanduser().resolve()),
        "--base-trust", str(Path(base_trust).expanduser().resolve()),
        "--auth-stage", str(Path(auth_stage).expanduser().resolve()),
        "--unixnu", str(Path(unixnu).expanduser().resolve()),
        "--out-dir", str(Path(out_dir).expanduser().resolve()),
    ]
    if strict_cdhashes:
        argv.append("--require-verified-cdhashes")
    return argv


# ---------------------------------------------------------------------------
# Decrypted OS image discovery and read-only DK mount / extraction
# ---------------------------------------------------------------------------


def _read_dmg_component(path: Path) -> Optional[str]:
    for meta_name in (path.name + ".aea.json", path.name + ".json"):
        meta_path = path.with_name(meta_name)
        if not meta_path.is_file():
            continue
        try:
            data = json.loads(meta_path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001 - metadata is advisory
            continue
        if isinstance(data, dict) and isinstance(data.get("component"), str):
            return data["component"]
    return None


def scan_os_dmg_entries(decrypted_dir: Path) -> List[Dict[str, Any]]:
    """Scan a decrypted-IPSW directory for ``*.dmg`` OS image candidates."""
    directory = Path(decrypted_dir)
    if not directory.is_dir():
        return []
    entries: List[Dict[str, Any]] = []
    for path in sorted(directory.iterdir()):
        if not path.is_file() or path.suffix != ".dmg" or path.name.startswith("."):
            continue
        try:
            size = path.stat().st_size
        except OSError:
            continue
        entries.append({"path": path, "size": size, "component": _read_dmg_component(path)})
    return entries


def rank_os_dmg_candidates(entries: Sequence[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """Order OS image candidates: metadata component OS / OS.dmg first, then size.

    The 24A446 OS image is the ~9.6 GB dmg; the ~6.0 GB dmg is the
    SystemCryptex image and does not contain ``/usr/libexec/GKCentralCache.momd``.
    """
    normalized: List[Dict[str, Any]] = []
    for entry in entries:
        if isinstance(entry, collections.abc.Mapping):
            path = Path(entry.get("path", ""))
            size = int(entry.get("size") or 0)
            component = entry.get("component")
        else:
            path = Path(entry)  # type: ignore[arg-type]
            size = path.stat().st_size if path.exists() else 0
            component = None
        normalized.append({"path": path, "size": size, "component": component})

    def key(entry: Dict[str, Any]) -> Tuple[int, int, str, str]:
        preferred = entry.get("component") == "OS" or entry["path"].name == "OS.dmg"
        return (0 if preferred else 1, -int(entry["size"]), entry["path"].name, str(entry["path"]))

    return sorted(normalized, key=key)


def os_dmg_candidates(decrypted_dir: Path) -> List[Path]:
    """Ordered candidate decrypted OS images under ``out/ipsw/24A446``."""
    return [entry["path"] for entry in rank_os_dmg_candidates(scan_os_dmg_entries(decrypted_dir))]


def parse_hdiutil_attach_plist(text: str, dmg: Optional[Path] = None) -> MountedImage:
    """Parse ``hdiutil attach -plist`` output into mount points and devices."""
    raw = text if isinstance(text, bytes) else str(text).encode("utf-8")
    try:
        data = plistlib.loads(raw)
    except Exception as exc:  # noqa: BLE001 - report parse error clearly
        raise AuthRuntimeError(f"cannot parse hdiutil -plist output: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("system-entities"), list):
        raise AuthRuntimeError("hdiutil -plist output has no system-entities array")
    mount_points: List[Path] = []
    devices: List[str] = []
    for entity in data["system-entities"]:
        if not isinstance(entity, dict):
            continue
        dev = entity.get("dev-entry")
        if isinstance(dev, str) and dev:
            devices.append(dev)
        mount_point = entity.get("mount-point")
        if isinstance(mount_point, str) and mount_point:
            mount_points.append(Path(mount_point))
    if not mount_points:
        raise AuthRuntimeError("hdiutil attach reported no mounted volumes")
    return MountedImage(dmg=Path(dmg) if dmg is not None else Path(""), mount_points=mount_points, devices=devices)


def hdiutil_attach(dmg: Path) -> MountedImage:
    """Attach a decrypted OS image read-only (no verify) and return mount data."""
    image = Path(dmg).expanduser()
    if not image.is_file():
        raise AuthRuntimeError(f"OS image not found: {image}")
    result = run_capture(["hdiutil", "attach", "-plist", "-nobrowse", "-readonly", "-noverify", str(image)])
    _require_ok(result)
    return parse_hdiutil_attach_plist(result.stdout, dmg=image)


def hdiutil_detach(mounted: MountedImage) -> None:
    """Detach every volume we attached; retry with ``-force`` and report failures."""
    targets = [str(mp) for mp in reversed(mounted.mount_points)]
    if not targets:
        targets = list(reversed(mounted.devices[-1:]))
    if not targets:
        raise AuthRuntimeError("cannot detach image: hdiutil reported no mount points or devices")
    errors: List[CommandError] = []
    for target in targets:
        result = run_capture(["hdiutil", "detach", target])
        if result.returncode == 0:
            continue
        combined = (result.stderr + "\n" + result.stdout).lower()
        if ("not mounted" in combined or "no such file" in combined) and not os.path.ismount(target):
            # A previous volume detach already ejected the whole image.
            continue
        forced = run_capture(["hdiutil", "detach", "-force", target])
        if forced.returncode != 0:
            errors.append(CommandError(forced.argv, forced.returncode, forced.stdout, forced.stderr))
    if errors:
        raise errors[0]


@contextlib.contextmanager
def mounted_dmg_readonly(dmg: Path) -> Iterator[MountedImage]:
    """Read-only mount context manager; always detaches in ``finally``."""
    mounted = hdiutil_attach(dmg)
    try:
        yield mounted
    finally:
        hdiutil_detach(mounted)


def _validate_launchd_plist_bytes(data: bytes, context: str) -> Dict[str, Any]:
    try:
        parsed = plistlib.loads(data)
    except Exception as exc:  # noqa: BLE001 - report parse error clearly
        raise AuthRuntimeError(f"{context}: not a valid plist: {exc}") from exc
    if not isinstance(parsed, dict):
        raise AuthRuntimeError(f"{context}: plist root is not a dictionary")
    jobs = parsed.get("LaunchDaemons")
    if not isinstance(jobs, dict) or not jobs:
        raise AuthRuntimeError(f"{context}: launchd plist has no non-empty LaunchDaemons dictionary")
    return parsed


def _copy_tree_atomic(src: Path, dest: Path) -> None:
    src = Path(src)
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.parent / (dest.name + ".tmp-extract")
    _remove_path(tmp)
    try:
        shutil.copytree(src, tmp)
        _remove_path(dest)
        os.replace(tmp, dest)
    except BaseException:
        _remove_path(tmp)
        raise


def extract_assets_from_volume(
    volume_root: Path,
    *,
    gk_dest: Optional[Path] = None,
    launchd_dest: Optional[Path] = None,
) -> Dict[str, Any]:
    """Copy the requested assets from one mounted OS volume (read-only usage).

    Missing assets are reported as ``*_copied: False`` so the caller can try
    the next candidate image; an invalid launchd plist raises.  Writes are
    refused if a destination points inside the mounted volume.
    """
    volume = Path(volume_root)
    if not volume.is_dir():
        raise AuthRuntimeError(f"mounted volume root is not a directory: {volume}")
    if gk_dest is None and launchd_dest is None:
        raise AuthRuntimeError("extract_assets_from_volume needs gk_dest and/or launchd_dest")
    for dest in (gk_dest, launchd_dest):
        if dest is not None and _is_within(Path(dest), volume):
            raise AuthRuntimeError(f"refusing to write inside the read-only mounted volume: {dest}")

    gk_src = volume / GK_CENTRAL_REL
    launchd_src = volume / LAUNCHD_PLIST_REL
    launchd_bytes: Optional[bytes] = None
    launchd_jobs: Optional[int] = None
    if launchd_dest is not None and launchd_src.is_file():
        launchd_bytes = launchd_src.read_bytes()
        parsed = _validate_launchd_plist_bytes(launchd_bytes, str(launchd_src))
        launchd_jobs = len(parsed["LaunchDaemons"])

    result: Dict[str, Any] = {
        "gk_copied": False,
        "gk_dest": str(gk_dest) if gk_dest is not None else None,
        "gk_source": None,
        "launchd_copied": False,
        "launchd_dest": str(launchd_dest) if launchd_dest is not None else None,
        "launchd_source": None,
        "launchd_jobs": None,
    }

    if gk_dest is not None and gk_src.is_dir():
        missing = [name for name in GK_REQUIRED_FILES if not (gk_src / name).is_file()]
        if missing:
            raise AuthRuntimeError(f"{gk_src}: GKCentralCache.momd is missing required files: {missing}")
        dest = Path(gk_dest)
        _copy_tree_atomic(gk_src, dest)
        missing_after = [name for name in GK_REQUIRED_FILES if not (dest / name).is_file()]
        if missing_after:
            raise AuthRuntimeError(f"{dest}: copied GKCentralCache.momd is missing files: {missing_after}")
        result["gk_copied"] = True
        result["gk_source"] = "/usr/libexec/GKCentralCache.momd"

    if launchd_dest is not None and launchd_bytes is not None:
        dest = Path(launchd_dest)
        _write_bytes_atomic(dest, launchd_bytes, 0o644)
        result["launchd_copied"] = True
        result["launchd_source"] = "/System/Library/xpc/launchd.plist"
        result["launchd_jobs"] = launchd_jobs

    return result


def _mount_points_of(mounted: Any) -> List[Path]:
    if isinstance(mounted, MountedImage):
        return list(mounted.mount_points)
    if isinstance(mounted, (str, Path)):
        return [Path(mounted)]
    points = getattr(mounted, "mount_points", None)
    if points is not None:
        return [Path(p) for p in points]
    return [Path(mounted)]


def extract_os_image_assets(
    decrypted_dir: Path,
    *,
    gk_dest: Optional[Path] = None,
    launchd_dest: Optional[Path] = None,
    mount_factory: Optional[Callable[[Path], Any]] = None,
    logger: Optional[Any] = None,
) -> Dict[str, Any]:
    """Extract GKCentralCache.momd and/or launchd.plist from the decrypted OS image.

    Candidates are tried in :func:`os_dmg_candidates` order.  Each candidate is
    mounted read-only and detached before the next one is tried.
    """
    log = logger if logger is not None else _NullLogger()
    if gk_dest is None and launchd_dest is None:
        raise AuthRuntimeError("extract_os_image_assets needs gk_dest and/or launchd_dest")
    directory = Path(decrypted_dir)
    candidates = os_dmg_candidates(directory)
    if not candidates:
        raise AuthRuntimeError(
            f"no decrypted OS image (*.dmg) found in {directory}; expected the ~9.6 GB OS dmg "
            f"(e.g. 043-68950-668.dmg) from '<unixnu>/out/ipsw/{OS_BUILD}'"
        )
    need_gk = gk_dest is not None
    need_launchd = launchd_dest is not None
    gk_done = not need_gk
    launchd_done = not need_launchd
    attempts: List[Dict[str, Any]] = []
    visited_mounts: List[str] = []
    gk_dmg: Optional[str] = None
    launchd_dmg: Optional[str] = None
    gk_mount: Optional[str] = None
    launchd_mount: Optional[str] = None

    for dmg in candidates:
        if gk_done and launchd_done:
            break
        log.info(f"mounting OS image read-only: {dmg} (hdiutil attach -nobrowse -readonly -noverify)")
        factory = mount_factory or mounted_dmg_readonly
        attempt: Dict[str, Any] = {
            "dmg": str(dmg),
            "mounted": False,
            "gk_copied": False,
            "launchd_copied": False,
            "mount_points": [],
            "error": None,
        }
        try:
            with factory(dmg) as mounted:
                attempt["mounted"] = True
                mount_points = _mount_points_of(mounted)
                attempt["mount_points"] = [str(p) for p in mount_points]
                visited_mounts.extend(str(p) for p in mount_points)
                for mount_point in mount_points:
                    gk_request = Path(gk_dest) if (need_gk and not gk_done) else None
                    launchd_request = Path(launchd_dest) if (need_launchd and not launchd_done) else None
                    if gk_request is None and launchd_request is None:
                        break
                    copied = extract_assets_from_volume(
                        mount_point, gk_dest=gk_request, launchd_dest=launchd_request
                    )
                    if copied["gk_copied"]:
                        gk_done = True
                        gk_dmg = str(dmg)
                        gk_mount = str(mount_point)
                        attempt["gk_copied"] = True
                        log.info(f"copied GKCentralCache.momd from {dmg.name}:{mount_point} -> {gk_request}")
                    if copied["launchd_copied"]:
                        launchd_done = True
                        launchd_dmg = str(dmg)
                        launchd_mount = str(mount_point)
                        attempt["launchd_copied"] = True
                        log.info(
                            f"copied launchd.plist from {dmg.name}:{mount_point} -> {launchd_request} "
                            f"({copied.get('launchd_jobs')} jobs)"
                        )
                    if gk_done and launchd_done:
                        break
        except AuthRuntimeError as exc:
            attempt["error"] = str(exc)
            log.warn(f"OS image candidate {dmg.name} failed: {exc}")
        attempts.append(attempt)

    if not (gk_done and launchd_done):
        missing: List[str] = []
        if not gk_done:
            missing.append(f"{GK_CENTRAL_REL} -> {gk_dest}")
        if not launchd_done:
            missing.append(f"{LAUNCHD_PLIST_REL} -> {launchd_dest}")
        details = "; ".join(
            f"{Path(a['dmg']).name}: {a['error'] or 'asset not present'}" for a in attempts
        )
        raise AuthRuntimeError(
            f"could not extract required OS image asset(s) {missing} from {directory} "
            f"(candidates: {[p.name for p in candidates]}; attempts: {details})"
        )

    return {
        "dmg": gk_dmg or launchd_dmg,
        "gk_dmg": gk_dmg,
        "launchd_dmg": launchd_dmg,
        "gk_copied": bool(need_gk and gk_done),
        "launchd_copied": bool(need_launchd and launchd_done),
        "gk_source": "/usr/libexec/GKCentralCache.momd" if need_gk else None,
        "launchd_source": "/System/Library/xpc/launchd.plist" if need_launchd else None,
        "gk_dest": str(gk_dest) if gk_dest is not None else None,
        "launchd_dest": str(launchd_dest) if launchd_dest is not None else None,
        "gk_mount": gk_mount,
        "launchd_mount": launchd_mount,
        "mount_points": visited_mounts,
        "attempts": attempts,
    }


# ---------------------------------------------------------------------------
# NGPUADD2 addon helpers and launchd cache repair
# ---------------------------------------------------------------------------


def _load_addon_helper(unixnu: Path) -> Any:
    helper = Path(unixnu) / "scripts" / "addon-add-dir.py"
    if not helper.is_file():
        raise AuthRuntimeError(f"missing UniXNU helper: {helper}")
    spec = importlib.util.spec_from_file_location("_auth_runtime_addon_add_dir", str(helper))
    if spec is None or spec.loader is None:
        raise AuthRuntimeError(f"cannot load UniXNU helper: {helper}")
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except Exception as exc:  # noqa: BLE001 - report helper import errors clearly
        raise AuthRuntimeError(f"failed to load {helper}: {exc}") from exc
    if not hasattr(module, "read"):
        raise AuthRuntimeError(f"{helper} does not define read()")
    return module


def read_addon_file_list(unixnu: Path, addon_path: Path) -> List[Tuple[str, int, bytes]]:
    """Read an NGPUADD2 addon with UniXNU's authoritative ``read()`` helper."""
    path = Path(addon_path)
    if not path.is_file():
        raise AuthRuntimeError(f"addon not found: {path}")
    module = _load_addon_helper(unixnu)
    try:
        raw = module.read(str(path))
    except Exception as exc:  # noqa: BLE001 - bad addon should be a clean error
        raise AuthRuntimeError(f"cannot read addon {path}: {exc}") from exc
    files: List[Tuple[str, int, bytes]] = []
    for item in raw:
        try:
            name, mode, body = item
        except Exception as exc:  # noqa: BLE001
            raise AuthRuntimeError(f"{path}: unexpected addon entry shape from addon-add-dir.py read(): {exc}") from exc
        files.append((str(name), int(mode), bytes(body)))
    return files


def read_addon_entries(unixnu: Path, addon_path: Path) -> Dict[str, Tuple[int, bytes]]:
    """Map addon entry name -> (mode, body); duplicate names collapse (use list for checks)."""
    return {name: (mode, body) for name, mode, body in read_addon_file_list(unixnu, addon_path)}


def launchd_cache_status(entry_names: Iterable[Any]) -> Dict[str, Any]:
    """Report whether both launchd cache entries exist exactly once."""
    names = [str(name) for name in entry_names]
    counts = {name: names.count(name) for name in LAUNCHD_ENTRIES}
    present = [name for name in LAUNCHD_ENTRIES if counts[name] > 0]
    missing = [name for name in LAUNCHD_ENTRIES if counts[name] == 0]
    duplicates = [name for name in LAUNCHD_ENTRIES if counts[name] > 1]
    return {
        "present": present,
        "missing": missing,
        "duplicates": duplicates,
        "complete": not missing,
        "counts": counts,
    }


def plan_launchd_repair(status: Mapping[str, Any]) -> str:
    """Decide how to repair the base addon launchd cache.

    * ``none`` — both plist and detached signature exist; never add duplicates;
    * ``sign_existing_plist`` — plist exists but signature is missing; keep the
      base plist and sign it;
    * ``extract_from_os`` — plist is missing; extract and sign from the OS image.
    """
    duplicates = list(status.get("duplicates") or [])
    if duplicates:
        raise AuthRuntimeError(f"base addon contains duplicate launchd cache entries: {duplicates}")
    if status.get("complete"):
        return "none"
    present = set(status.get("present") or [])
    if "xpc/launchd.plist" in present:
        return "sign_existing_plist"
    return "extract_from_os"


def verify_launchd_merge(base_names: Sequence[str], merged_names: Sequence[str]) -> List[str]:
    """Validate that the launchd merge added each entry exactly once and kept the rest."""
    base = [str(name) for name in base_names]
    merged = [str(name) for name in merged_names]
    errors: List[str] = []
    for name in LAUNCHD_ENTRIES:
        count = merged.count(name)
        if count != 1:
            errors.append(f"{name} appears {count} times in merged addon (expected exactly 1)")
    base_non = [name for name in base if name not in LAUNCHD_ENTRIES]
    merged_non = [name for name in merged if name not in LAUNCHD_ENTRIES]
    if base_non != merged_non:
        errors.append("non-launchd base entries changed or were reordered during launchd merge")
    if errors:
        raise AuthRuntimeError("launchd cache merge verification failed: " + "; ".join(errors))
    return list(LAUNCHD_ENTRIES)


def inspect_base_addon(unixnu: Path, base_addon: Path) -> Dict[str, Any]:
    """Read the base addon and classify its launchd cache state."""
    path = Path(base_addon)
    files = read_addon_file_list(unixnu, path)
    names = [name for name, _, _ in files]
    status = launchd_cache_status(names)
    entries = {name: (mode, body) for name, mode, body in files}
    if status["duplicates"]:
        raise AuthRuntimeError(f"base addon {path} contains duplicate launchd cache entries: {status['duplicates']}")
    action = plan_launchd_repair(status)
    jobs: Optional[int] = None
    if action in ("none", "sign_existing_plist"):
        parsed = _validate_launchd_plist_bytes(
            entries["xpc/launchd.plist"][1], f"{path}:xpc/launchd.plist"
        )
        jobs = len(parsed["LaunchDaemons"])
        status["launchd_jobs"] = jobs
        if action == "none":
            sig_body = entries["xpc/launchd.plist.sig"][1]
            if not sig_body:
                raise AuthRuntimeError(f"{path}: xpc/launchd.plist.sig is empty")
            status["launchd_sig_bytes"] = len(sig_body)
    return {
        "path": path,
        "sha256": sha256_file(path),
        "status": status,
        "action": action,
        "entries": entries,
        "file_count": len(files),
        "launchd_jobs": jobs,
    }


def sign_launchd_plist(xpc_dir: Path, logger: Optional[Any] = None) -> Dict[str, Any]:
    """Create the 4 KiB detached signature for ``xpc/launchd.plist`` and verify it."""
    log = logger if logger is not None else _NullLogger()
    directory = Path(xpc_dir)
    plist = directory / "launchd.plist"
    sig = directory / "launchd.plist.sig"
    if not plist.is_file():
        raise AuthRuntimeError(f"missing launchd plist for signing: {plist}")
    if sig.exists():
        sig.unlink()
    # Match the documented command: run from the parent of the xpc directory
    # with relative ``xpc/launchd.plist`` paths.
    workdir = directory.parent
    rel_dir = directory.name
    rel_plist = f"{rel_dir}/launchd.plist"
    rel_sig = f"{rel_dir}/launchd.plist.sig"
    sign_argv = [
        "codesign",
        "--force",
        "--sign", "-",
        "--pagesize", "4096",
        "--digest-algorithm", "sha256",
        "--identifier", LAUNCHD_IDENTIFIER,
        "--detached", rel_sig,
        rel_plist,
    ]
    run_streaming(sign_argv, logger=log, cwd=workdir)
    verify_argv = ["codesign", "--verify", "--strict", "--detached", rel_sig, rel_plist]
    log.command(verify_argv, cwd=workdir)
    verify = run_capture(verify_argv, cwd=workdir)
    if verify.returncode != 0:
        raise CommandError(verify.argv, verify.returncode, verify.stdout, verify.stderr, cwd=str(workdir))
    display_argv = [
        "codesign", "--display", "--verbose=4",
        "--detached", rel_sig, rel_plist,
    ]
    log.command(display_argv, cwd=workdir)
    display = run_capture(display_argv, cwd=workdir)
    if display.returncode != 0:
        raise CommandError(display.argv, display.returncode, display.stdout, display.stderr, cwd=str(workdir))
    output = (display.stderr or "") + "\n" + (display.stdout or "")
    match = _CDHASH_RE.search(output)
    if not match:
        raise AuthRuntimeError(f"could not read CDHash of signed launchd cache {plist}")
    page_size = parse_codesign_pagesize(output)
    if page_size is not None and page_size != 4096:
        raise AuthRuntimeError(
            f"launchd cache {plist} was signed with page size {page_size}, expected 4096"
        )
    if not sig.is_file() or sig.stat().st_size == 0:
        raise AuthRuntimeError(f"codesign did not produce a detached signature: {sig}")
    cdhash = match.group(1)
    log.info(f"launchd cache signed: plist={plist} sig={sig} CDHash={cdhash} (page_size={page_size})")
    return {
        "cdhash": cdhash,
        "plist": str(plist),
        "sig": str(sig),
        "page_size": page_size,
        "signature_verified": True,
        "argv": sign_argv,
    }


def merge_launchd_into_addon(
    unixnu: Path,
    base_addon: Path,
    out_addon: Path,
    xpc_dir: Path,
    logger: Optional[Any] = None,
) -> Dict[str, Any]:
    """Merge ``xpc/launchd.plist(.sig)`` into a *temporary* base addon copy."""
    log = logger if logger is not None else _NullLogger()
    base = Path(base_addon)
    out = Path(out_addon)
    xpc = Path(xpc_dir)
    helper = Path(unixnu) / "scripts" / "addon-add-dir.py"
    if not helper.is_file():
        raise AuthRuntimeError(f"missing UniXNU helper: {helper}")
    if out.resolve() == base.resolve():
        raise AuthRuntimeError(f"refusing to overwrite the original base addon in place: {base}")
    if not xpc.is_dir():
        raise AuthRuntimeError(f"launchd cache directory not found: {xpc}")
    actual_files = {p.name for p in xpc.iterdir() if p.is_file()}
    expected_files = {"launchd.plist", "launchd.plist.sig"}
    if actual_files != expected_files:
        raise AuthRuntimeError(
            f"unexpected files in launchd cache directory {xpc}: {sorted(actual_files)} (expected {sorted(expected_files)})"
        )
    for name in expected_files:
        if (xpc / name).stat().st_size <= 0:
            raise AuthRuntimeError(f"launchd cache file is empty: {xpc / name}")
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        _remove_path(out)
    argv = [sys.executable, str(helper), str(base), str(out), "xpc", str(xpc)]
    run_streaming(argv, logger=log)
    base_files = read_addon_file_list(unixnu, base)
    merged_files = read_addon_file_list(unixnu, out)
    base_names = [name for name, _, _ in base_files]
    merged_names = [name for name, _, _ in merged_files]
    verify_launchd_merge(base_names, merged_names)
    base_map = {name: (mode, body) for name, mode, body in base_files if name not in LAUNCHD_ENTRIES}
    merged_map = {name: (mode, body) for name, mode, body in merged_files if name not in LAUNCHD_ENTRIES}
    if base_map != merged_map:
        raise AuthRuntimeError("non-launchd base entries changed content or mode during launchd merge")
    added = [name for name in LAUNCHD_ENTRIES if name not in base_names]
    replaced = [name for name in LAUNCHD_ENTRIES if name in base_names]
    log.info(
        f"base addon augmented with launchd cache: files={len(merged_names)} "
        f"(base {len(base_names)}, added {len(added)}, replaced {len(replaced)})"
    )
    return {
        "out_addon": str(out),
        "base_files": len(base_files),
        "merged_files": len(merged_files),
        "added": added,
        "replaced": replaced,
        "sha256": sha256_file(out),
    }


def _prepare_xpc_dir(xpc_dir: Path, *, keep_plist: bool) -> None:
    xpc_dir = Path(xpc_dir)
    xpc_dir.mkdir(parents=True, exist_ok=True)
    for child in list(xpc_dir.iterdir()):
        if keep_plist and child.name == "launchd.plist" and child.is_file():
            continue
        _remove_path(child)


def _launchd_plist_usable(path: Path) -> bool:
    try:
        if not path.is_file():
            return False
        _validate_launchd_plist_bytes(path.read_bytes(), str(path))
        return True
    except (AuthRuntimeError, OSError):
        return False


def prepare_effective_base_addon(
    unixnu: Path,
    base_addon: Path,
    base_info: Mapping[str, Any],
    state_dir: Path,
    decrypted_dir: Path,
    logger: Optional[Any] = None,
    *,
    launchd_pre_extracted: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    """Return the base addon to pass to the merge tool, repairing launchd cache.

    If the base addon already contains both launchd cache entries it is used
    unchanged.  Otherwise a temporary addon is created under
    ``<STATE>/base-addon/``; the original runtime addon is never modified.
    """
    log = logger if logger is not None else _NullLogger()
    base = Path(base_addon)
    state = Path(state_dir)
    status = dict(base_info.get("status") or {})
    action = base_info.get("action") or plan_launchd_repair(status)
    if action == "none":
        log.info(
            f"base addon already has xpc/launchd.plist(.sig) ({status.get('launchd_jobs')} jobs); "
            "using it unchanged (no duplicate entries added)"
        )
        return {
            "effective_addon": base,
            "effective_addon_sha256": base_info.get("sha256") or sha256_file(base),
            "augmented": False,
            "launchd_cache_source": "base-addon",
            "base_launchd_cache_cdhash": None,
            "launchd_jobs": status.get("launchd_jobs"),
            "xpc_dir": None,
            "xpc_added": [],
            "xpc_replaced": [],
            "merge": None,
            "os_image": None,
        }

    base_dir = state / "base-addon"
    xpc_dir = base_dir / "xpc"
    effective = base_dir / "appsync-addon.bin"
    _assert_under(effective, state, "temporary base addon")
    _assert_under(xpc_dir, state, "launchd cache staging directory")
    plist = xpc_dir / "launchd.plist"
    extraction: Optional[Dict[str, Any]] = None
    source: str

    if action == "sign_existing_plist":
        _prepare_xpc_dir(xpc_dir, keep_plist=False)
        body = base_info["entries"]["xpc/launchd.plist"][1]
        _write_bytes_atomic(plist, body, 0o644)
        source = "base-addon"
        log.info("base addon has xpc/launchd.plist without xpc/launchd.plist.sig; preserving it and signing a 4 KiB detached signature")
    elif action == "extract_from_os":
        pre = bool(
            launchd_pre_extracted
            and launchd_pre_extracted.get("launchd_copied")
            and plist.is_file()
        )
        if pre:
            _prepare_xpc_dir(xpc_dir, keep_plist=True)
            source = "os-image"
            extraction = dict(launchd_pre_extracted or {})
            log.info(f"using launchd.plist extracted from the OS image during this run: {plist}")
        elif _launchd_plist_usable(plist):
            _prepare_xpc_dir(xpc_dir, keep_plist=True)
            source = "reused-state"
            log.info(f"reusing cached launchd.plist from a previous run: {plist}")
        else:
            _prepare_xpc_dir(xpc_dir, keep_plist=False)
            log.info("base addon lacks xpc/launchd.plist(.sig); extracting /System/Library/xpc/launchd.plist from the OS image")
            extraction = extract_os_image_assets(
                decrypted_dir, gk_dest=None, launchd_dest=plist, logger=log
            )
            if not extraction.get("launchd_copied"):
                raise AuthRuntimeError(f"OS image extraction did not produce {plist}")
            source = "os-image"
    else:
        raise AuthRuntimeError(f"unknown launchd repair action: {action!r}")

    parsed = _validate_launchd_plist_bytes(plist.read_bytes(), str(plist))
    launchd_jobs = len(parsed["LaunchDaemons"])
    if action == "extract_from_os" and launchd_jobs != (status.get("launchd_jobs") or launchd_jobs):
        # Only informational; base had no usable plist, so trust the OS image.
        pass

    sign_info = sign_launchd_plist(xpc_dir, log)
    merge_info = merge_launchd_into_addon(unixnu, base, effective, xpc_dir, log)
    if sha256_file(base) != base_info.get("sha256"):
        raise AuthRuntimeError(f"original base addon was modified during launchd cache repair: {base}")
    return {
        "effective_addon": effective,
        "effective_addon_sha256": merge_info["sha256"],
        "augmented": True,
        "launchd_cache_source": source,
        "base_launchd_cache_cdhash": sign_info["cdhash"],
        "launchd_jobs": launchd_jobs,
        "xpc_dir": str(xpc_dir),
        "xpc_plist": str(plist),
        "xpc_sig": str(sign_info["sig"]),
        "xpc_added": merge_info["added"],
        "xpc_replaced": merge_info["replaced"],
        "merge": merge_info,
        "os_image": extraction,
    }


# ---------------------------------------------------------------------------
# AppleAuthStore source checkout
# ---------------------------------------------------------------------------


def git_head(path: Path) -> str:
    result = run_capture(["git", "-C", str(path), "rev-parse", "HEAD"], env=git_env())
    if result.returncode != 0:
        raise AuthRuntimeError(
            f"{path} is not a readable git checkout (git rev-parse HEAD failed): "
            f"{_stderr_summary(result.stderr or result.stdout) or 'no output'}"
        )
    head = result.stdout.strip()
    if not _HEX40_RE.match(head):
        raise AuthRuntimeError(f"{path}: unexpected git HEAD value {head!r}")
    return head


def git_branch(path: Path) -> Optional[str]:
    result = run_capture(["git", "-C", str(path), "rev-parse", "--abbrev-ref", "HEAD"], env=git_env())
    if result.returncode != 0:
        return None
    branch = result.stdout.strip()
    return None if branch in ("", "HEAD") else branch


def git_tracked_changes(path: Path) -> List[str]:
    result = run_capture(
        ["git", "-C", str(path), "status", "--porcelain", "--untracked-files=no"], env=git_env()
    )
    if result.returncode != 0:
        return []
    return [line for line in result.stdout.splitlines() if line.strip()]


def ensure_auth_source(
    state_dir: Path,
    auth_src: Optional[Path] = None,
    *,
    repo: str = AUTH_REPO,
    branch: str = AUTH_BRANCH,
    commit: str = AUTH_COMMIT,
    skip_clone: bool = False,
    logger: Optional[Any] = None,
) -> Dict[str, Any]:
    """Clone/reuse the AppleAuthStore checkout and verify its pinned HEAD.

    An existing directory whose HEAD is not the pinned commit is never
    overwritten or reset: it is an error.
    """
    log = logger if logger is not None else _NullLogger()
    state = Path(state_dir).expanduser().resolve()
    if auth_src is not None:
        path = Path(auth_src).expanduser().resolve()
        if not path.exists():
            raise AuthRuntimeError(f"--auth-src does not exist: {path}")
        if not path.is_dir():
            raise AuthRuntimeError(f"--auth-src is not a directory: {path}")
        source = "provided"
    else:
        path = state / "AppleAuthStore"
        if path.exists():
            if not path.is_dir():
                raise AuthRuntimeError(f"AppleAuthStore path exists but is not a directory: {path}")
            source = "existing"
        else:
            if skip_clone:
                raise AuthRuntimeError(
                    f"AppleAuthStore checkout missing at {path} and cloning was skipped "
                    "(--skip-clone/--skip-build); pre-clone it or pass --auth-src"
                )
            source = "cloned"

    if source == "cloned":
        path.parent.mkdir(parents=True, exist_ok=True)
        shown_repo = sanitize_repo_url(repo)
        log.info(f"cloning AppleAuthStore branch {branch} from {shown_repo} -> {path}")
        clone_argv = ["git", "clone", "--branch", branch, "--single-branch", repo, str(path)]
        shown_argv = ["git", "clone", "--branch", branch, "--single-branch", shown_repo, str(path)]
        try:
            run_streaming(clone_argv, logger=log, env=git_env(), display_argv=shown_argv)
            head = git_head(path)
            if head != commit:
                log.info(f"branch tip is {head}; checking out pinned commit {commit}")
                run_streaming(
                    ["git", "-C", str(path), "checkout", "--detach", commit],
                    logger=log,
                    env=git_env(),
                )
                head = git_head(path)
                if head != commit:
                    raise AuthRuntimeError(
                        f"fresh AppleAuthStore clone at {path} is at {head}, expected {commit}; "
                        "the pinned commit is not available in the cloned branch"
                    )
        except BaseException:
            # Only a directory created by this run is cleaned up; pre-existing
            # checkouts are never touched.
            try:
                _remove_path(path)
            except Exception:  # noqa: BLE001 - best effort cleanup
                pass
            raise
    else:
        head = git_head(path)
        if head != commit:
            raise AuthRuntimeError(
                f"AppleAuthStore checkout at {path} is at commit {head}, expected pinned {commit}; "
                "refusing to overwrite or reset an existing checkout. Check out the pinned commit "
                "manually or point --state-dir/--auth-src at a clean checkout."
            )
        log.info(f"using existing AppleAuthStore checkout {path} at {head}")

    branch_name = git_branch(path)
    changes = git_tracked_changes(path)
    if changes:
        log.warn(
            f"AppleAuthStore checkout has uncommitted tracked changes ({len(changes)} file(s)); "
            "CDHashes may differ from a clean build"
        )
        for line in changes[:10]:
            log.warn(f"  {line}")
    log.info(f"AppleAuthStore HEAD verified: {head} (expected {commit})")
    return {
        "path": str(path),
        "source": source,
        "head": head,
        "commit_expected": commit,
        "commit_ok": head == commit,
        "branch": branch_name,
        "tracked_changes": changes,
        "clean": not changes,
    }


# ---------------------------------------------------------------------------
# Building and verifying the auth-stage
# ---------------------------------------------------------------------------


def execute_build_plan(steps: Sequence[Mapping[str, Any]], logger: Optional[Any] = None) -> None:
    log = logger if logger is not None else _NullLogger()
    total = len(steps)
    for index, step in enumerate(steps, 1):
        kind = step.get("kind")
        cwd = Path(step["cwd"])
        label = step.get("label") or str(kind)
        log.info(f"[{index}/{total}] {label}")
        if kind == "run":
            run_streaming(step["argv"], logger=log, cwd=cwd, env=build_env())
        elif kind == "mkdir":
            for rel in step.get("paths", []):
                target = Path(rel) if Path(rel).is_absolute() else cwd / rel
                target.mkdir(parents=True, exist_ok=True)
                log.info(f"  mkdir -p {rel}")
        elif kind == "copy":
            src = Path(step["src"]) if Path(step["src"]).is_absolute() else cwd / step["src"]
            dst = Path(step["dst"]) if Path(step["dst"]).is_absolute() else cwd / step["dst"]
            if not src.is_file():
                raise AuthRuntimeError(f"missing source for build copy: {src}")
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            log.info(f"  cp {step['src']} -> {step['dst']}")
        else:
            raise AuthRuntimeError(f"unknown build step kind: {kind!r}")


def parse_codesign_pagesize(output: str) -> Optional[int]:
    match = _PAGESIZE_RE.search(output or "")
    return int(match.group(1)) if match else None


def verify_auth_pagesizes(auth_stage: Path, logger: Optional[Any] = None) -> Dict[str, Optional[int]]:
    """Verify the four signed auth artifacts use 4096-byte code-signature pages."""
    log = logger if logger is not None else _NullLogger()
    stage = Path(auth_stage)
    sizes: Dict[str, Optional[int]] = {}
    for name, rel in AUTH_FILES.items():
        path = stage / rel
        if not path.is_file():
            raise AuthRuntimeError(f"missing auth artifact for page-size check: {path}")
        result = run_capture(["codesign", "--display", "--verbose=4", str(path)])
        if result.returncode != 0:
            raise CommandError(result.argv, result.returncode, result.stdout, result.stderr)
        size = parse_codesign_pagesize((result.stderr or "") + "\n" + (result.stdout or ""))
        sizes[name] = size
        if size is None:
            log.warn(f"could not determine codesign page size for {rel}; expected 4096")
        elif size != 4096:
            raise AuthRuntimeError(
                f"{rel} is signed with page size {size}, expected 4096; rebuild the AppleAuthStore "
                "runtime-stage with --pagesize 4096 (all four build scripts)"
            )
        else:
            log.info(f"codesign page size OK: {rel} = 4096")
    return sizes


def build_auth_stage(
    auth_src: Path,
    auth_stage: Path,
    *,
    force: bool,
    skip_build: bool,
    state_dir: Path,
    unixnu: Path,
    decrypted_dir: Path,
    launchd_action: str,
    logger: Optional[Any] = None,
) -> Dict[str, Any]:
    """Build (or reuse) the AppleAuthStore runtime-stage and extract OS assets."""
    log = logger if logger is not None else _NullLogger()
    src = Path(auth_src)
    stage = Path(auth_stage)
    missing_before = missing_auth_stage_files(stage)
    if skip_build:
        if missing_before:
            raise AuthRuntimeError(
                f"--skip-build requested but auth-stage is incomplete: {stage} is missing {missing_before}"
            )
        log.info(f"--skip-build: existing runtime-stage is complete: {stage}")
        return {
            "status": "skipped_by_flag",
            "missing_before": missing_before,
            "os_image": None,
            "launchd_extraction": None,
        }
    if not force and not missing_before:
        log.info(f"existing complete auth-stage found: {stage}; skipping build (use --force to rebuild)")
        return {
            "status": "skipped_existing",
            "missing_before": [],
            "os_image": None,
            "launchd_extraction": None,
        }
    if missing_before:
        log.info(f"auth-stage incomplete ({len(missing_before)} required file(s) missing); building {stage}")
    else:
        log.info(f"--force: rebuilding auth-stage {stage}")
    steps = build_step_plan(src, stage_dir=stage)
    execute_build_plan(steps, log)

    gk_dest = stage / "bin" / "GKCentralCache.momd"
    launchd_dest: Optional[Path] = None
    if launchd_action == "extract_from_os":
        launchd_dest = Path(state_dir) / "base-addon" / "xpc" / "launchd.plist"
        launchd_dest.parent.mkdir(parents=True, exist_ok=True)
    log.info(
        "extracting OS image asset(s): GKCentralCache.momd"
        + (" + launchd.plist" if launchd_dest is not None else "")
    )
    os_info = extract_os_image_assets(
        decrypted_dir, gk_dest=gk_dest, launchd_dest=launchd_dest, logger=log
    )
    missing_after = missing_auth_stage_files(stage)
    if missing_after:
        raise AuthRuntimeError(f"auth-stage is incomplete after build: {stage} is missing {missing_after}")
    log.info(f"auth-stage build complete: {stage}")
    return {
        "status": "built",
        "missing_before": missing_before,
        "os_image": os_info,
        "launchd_extraction": os_info if launchd_dest is not None else None,
    }


# ---------------------------------------------------------------------------
# Release merge tool invocation and CDHash reporting
# ---------------------------------------------------------------------------


def collect_outputs(out_dir: Path) -> Dict[str, Dict[str, Any]]:
    """Validate required merge-tool outputs exist and return their hashes."""
    directory = Path(out_dir)
    addon = directory / "appsync-addon.bin"
    trust = directory / "appsync-owner-trust.bundle"
    meta_path = directory / "build_auth_runtime.json"
    missing = [str(p) for p in (addon, trust, meta_path) if not p.is_file() or p.stat().st_size <= 0]
    if missing:
        raise AuthRuntimeError(f"auth-runtime outputs missing or empty: {missing}")
    outputs: Dict[str, Dict[str, Any]] = {
        "addon": {"path": str(addon), "sha256": sha256_file(addon), "bytes": addon.stat().st_size},
        "trust": {"path": str(trust), "sha256": sha256_file(trust), "bytes": trust.stat().st_size},
        "build_json": {"path": str(meta_path), "sha256": sha256_file(meta_path), "bytes": meta_path.stat().st_size},
    }
    launchd_plist = directory / "launchd" / "launchd.plist"
    launchd_sig = directory / "launchd" / "launchd.plist.sig"
    if launchd_plist.is_file():
        outputs["launchd_plist"] = {
            "path": str(launchd_plist), "sha256": sha256_file(launchd_plist), "bytes": launchd_plist.stat().st_size
        }
    if launchd_sig.is_file():
        outputs["launchd_sig"] = {
            "path": str(launchd_sig), "sha256": sha256_file(launchd_sig), "bytes": launchd_sig.stat().st_size
        }
    return outputs


def load_auth_tool_metadata(out_dir: Path) -> Dict[str, Any]:
    """Parse build_auth_runtime.json and cross-check it against the output files."""
    directory = Path(out_dir)
    outputs = collect_outputs(directory)
    meta_path = directory / "build_auth_runtime.json"
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise AuthRuntimeError(f"cannot parse {meta_path}: {exc}") from exc
    if not isinstance(meta, dict):
        raise AuthRuntimeError(f"{meta_path}: expected a JSON object, got {type(meta).__name__}")
    required = (
        "addon_sha256",
        "trust_sha256",
        "launchd_plist_cdhash",
        "auth_cdhashes",
        "verified_auth_cdhashes_match",
        "verified_launchd_cdhash_match",
    )
    missing = [key for key in required if key not in meta]
    if missing:
        raise AuthRuntimeError(f"{meta_path} is missing key(s) {missing}; unexpected build_auth_runtime.py output")
    if meta["addon_sha256"] != outputs["addon"]["sha256"]:
        raise AuthRuntimeError(
            f"{meta_path}: addon_sha256 {meta['addon_sha256']} does not match actual appsync-addon.bin "
            f"{outputs['addon']['sha256']}"
        )
    if meta["trust_sha256"] != outputs["trust"]["sha256"]:
        raise AuthRuntimeError(
            f"{meta_path}: trust_sha256 {meta['trust_sha256']} does not match actual appsync-owner-trust.bundle "
            f"{outputs['trust']['sha256']}"
        )
    if isinstance(meta.get("addon_bytes"), int) and meta["addon_bytes"] != outputs["addon"]["bytes"]:
        raise AuthRuntimeError(
            f"{meta_path}: addon_bytes {meta['addon_bytes']} does not match actual size {outputs['addon']['bytes']}"
        )
    return meta


def run_auth_tool(out_dir: Path, command: Sequence[Any], logger: Optional[Any] = None) -> Dict[str, Any]:
    """Run tools/build_auth_runtime.py and return its parsed metadata."""
    log = logger if logger is not None else _NullLogger()
    directory = Path(out_dir)
    directory.parent.mkdir(parents=True, exist_ok=True)
    if directory.exists() or directory.is_symlink():
        # Never let a failed run leave stale outputs that look current.
        _remove_path(directory)
    log.info(f"invoking release merge tool -> {directory}")
    run_streaming(command, logger=log, env=build_env())
    return load_auth_tool_metadata(directory)


def describe_cdhash_differences(
    differences: Mapping[str, Any],
    auth_match: bool,
    launchd_match: bool,
) -> str:
    """Explain whether recorded CDHash differences are (likely) cross-toolchain."""
    auth_keys = [key for key in differences if key != "launchd_plist"]
    launchd_diff = "launchd_plist" in differences
    if auth_match and launchd_match and not differences:
        return (
            "All four AppleAuthStore CDHashes and the merged launchd cache CDHash match the "
            "maintainer-verified 4 KiB reference build."
        )
    parts: List[str] = []
    if auth_keys:
        parts.append(
            "AppleAuthStore CDHashes differ from the maintainer-verified 4 KiB build ("
            + ", ".join(sorted(auth_keys))
            + "). With the pinned commit 808f303, unmodified sources and --pagesize 4096, this is most "
            "likely a cross-toolchain difference (跨工具链差异: different Xcode/clang/codesign toolchain), "
            "not necessarily a functional mismatch; issue #7 was verified on-device with cross-toolchain "
            "CDHashes. Hashes alone cannot prove this. Non-strict mode records the difference and continues; "
            "--strict-cdhashes enforces the reference values."
        )
    if launchd_diff:
        parts.append(
            "The merged launchd cache CDHash differs from the maintainer reference "
            f"({LAUNCHD_CDHASH_VERIFIED[:12]}...). This is expected when the base addon's launchd cache "
            "differs (different base runtime or launchd jobs) and is not by itself a cross-toolchain "
            "indicator (for example the clean public base has 715 OS launchd jobs while the maintainer's "
            "AppSync base had 716 including opd-debugd); check launchd_jobs and base_addon_sha256. "
            "--strict-cdhashes pins only the four AppleAuthStore CDHashes."
        )
    if not parts:
        parts.append("CDHash state is mixed; inspect cdhash_differences.")
    return " ".join(parts)


def summarize_cdhashes(
    meta: Mapping[str, Any],
    expected_auth: Optional[Mapping[str, str]] = None,
    expected_launchd: Optional[str] = None,
) -> Dict[str, Any]:
    """Compare actual CDHashes from build_auth_runtime.json with the reference."""
    expected_auth_map = dict(expected_auth or AUTH_CDHASHES_VERIFIED)
    expected_launchd_hash = expected_launchd or LAUNCHD_CDHASH_VERIFIED
    raw = meta.get("auth_cdhashes")
    if not isinstance(raw, collections.abc.Mapping):
        raise AuthRuntimeError("build_auth_runtime.json auth_cdhashes is missing or not an object")
    actual_auth = {key: raw.get(key) for key in expected_auth_map}
    actual_launchd = raw.get("launchd_plist")
    missing = [key for key, value in actual_auth.items() if not isinstance(value, str) or not value]
    if not isinstance(actual_launchd, str) or not actual_launchd:
        missing.append("launchd_plist")
    if missing:
        raise AuthRuntimeError(f"build_auth_runtime.json auth_cdhashes is missing CDHash value(s): {missing}")

    differences: Dict[str, Dict[str, str]] = {}
    for key, expected in expected_auth_map.items():
        if actual_auth[key] != expected:
            differences[key] = {"expected": expected, "actual": actual_auth[key]}
    if actual_launchd != expected_launchd_hash:
        differences["launchd_plist"] = {"expected": expected_launchd_hash, "actual": actual_launchd}

    computed_auth = not any(key in differences for key in expected_auth_map)
    computed_launchd = "launchd_plist" not in differences
    warnings: List[str] = []
    tool_auth = meta.get("verified_auth_cdhashes_match")
    tool_launchd = meta.get("verified_launchd_cdhash_match")
    if not isinstance(tool_auth, bool):
        warnings.append("build_auth_runtime.json has no boolean verified_auth_cdhashes_match; computed from actual CDHashes")
    elif tool_auth != computed_auth:
        warnings.append(
            "build_auth_runtime.json verified_auth_cdhashes_match disagrees with the actual CDHashes; "
            "recording the tool value but enforcing the computed comparison"
        )
    if not isinstance(tool_launchd, bool):
        warnings.append("build_auth_runtime.json has no boolean verified_launchd_cdhash_match; computed from actual CDHashes")
    elif tool_launchd != computed_launchd:
        warnings.append(
            "build_auth_runtime.json verified_launchd_cdhash_match disagrees with the actual CDHashes; "
            "recording the tool value but enforcing the computed comparison"
        )
    auth_match = tool_auth if isinstance(tool_auth, bool) else computed_auth
    launchd_match = tool_launchd if isinstance(tool_launchd, bool) else computed_launchd
    note = describe_cdhash_differences(differences, auth_match, launchd_match)
    return {
        "verified_auth_cdhashes_match": auth_match,
        "verified_launchd_cdhash_match": launchd_match,
        "computed_auth_cdhashes_match": computed_auth,
        "computed_launchd_cdhash_match": computed_launchd,
        "auth_cdhashes": {**actual_auth, "launchd_plist": actual_launchd},
        "expected_auth_cdhashes": {**expected_auth_map, "launchd_plist": expected_launchd_hash},
        "cdhash_differences": differences,
        "cdhash_note": note,
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------


def _sanitize_os_info(info: Optional[Mapping[str, Any]]) -> Optional[Dict[str, Any]]:
    if not info:
        return None
    out = dict(info)
    for key in ("dmg", "gk_dmg", "launchd_dmg", "gk_dest", "launchd_dest", "gk_mount", "launchd_mount"):
        if out.get(key) is not None:
            out[key] = str(out[key])
    return out


def _run_pipeline(
    *,
    work: Any,
    state_dir: Path,
    release_dir: Any,
    auth_src: Optional[Any],
    auth_stage: Optional[Any],
    strict_cdhashes: bool,
    force: bool,
    skip_clone: bool,
    skip_build: bool,
    decrypted_dir: Optional[Any],
    auth_repo: str,
    logger: Any,
) -> Dict[str, Any]:
    log = logger
    state = Path(state_dir).expanduser().resolve()
    state.mkdir(parents=True, exist_ok=True)

    log.stage = "resolve-workspace"
    work_path = Path(work).expanduser().resolve()
    if not work_path.is_dir():
        raise AuthRuntimeError(f"work directory not found: {work_path}")
    unixnu = resolve_unixnu_root(work_path)
    release_path = Path(release_dir).expanduser().resolve()
    release_tool = release_path / "tools" / "build_auth_runtime.py"
    if not release_tool.is_file():
        raise AuthRuntimeError(f"release merge tool not found: {release_tool} (check --release-dir)")
    decrypted = Path(decrypted_dir).expanduser().resolve() if decrypted_dir is not None else unixnu / DECRYPTED_REL
    if not decrypted.is_dir():
        log.warn(f"decrypted OS image directory not found: {decrypted} (needed if the stage must be built or launchd cache extracted)")

    generated = find_generated_json(unixnu)
    assets = resolve_runtime_assets(generated, unixnu=unixnu)
    base_addon = Path(assets["base_addon"])
    base_trust = Path(assets["base_trust"])
    base_addon_sha_before = sha256_file(base_addon)
    base_trust_sha_before = sha256_file(base_trust)
    log.info(f"UniXNU root: {unixnu}")
    log.info(f"generated.json: {generated}")
    log.info(f"base addon: {base_addon} sha256={base_addon_sha_before}")
    log.info(f"base trust: {base_trust} sha256={base_trust_sha_before}")
    log.info(f"decrypted OS image dir: {decrypted}")

    log.stage = "inspect-base-addon"
    base_info = inspect_base_addon(unixnu, base_addon)
    base_status = base_info["status"]
    action = base_info["action"]
    log.info(
        f"base launchd cache: complete={base_status['complete']} present={base_status['present']} "
        f"missing={base_status['missing']} action={action}"
    )

    log.stage = "auth-source"
    effective_skip_clone = bool(skip_clone or skip_build)
    auth_info = ensure_auth_source(
        state,
        auth_src,
        repo=auth_repo,
        skip_clone=effective_skip_clone,
        logger=log,
    )
    auth_src_path = Path(auth_info["path"])
    if auth_stage is not None:
        stage = Path(auth_stage).expanduser().resolve()
    else:
        stage = auth_src_path / AUTH_STAGE_REL

    log.stage = "build-auth-stage"
    build_info = build_auth_stage(
        auth_src_path,
        stage,
        force=force,
        skip_build=skip_build,
        state_dir=state,
        unixnu=unixnu,
        decrypted_dir=decrypted,
        launchd_action=action,
        logger=log,
    )

    log.stage = "verify-auth-pagesize"
    page_sizes = verify_auth_pagesizes(stage, log)

    log.stage = "prepare-base-addon"
    base_effective = prepare_effective_base_addon(
        unixnu,
        base_addon,
        base_info,
        state,
        decrypted,
        log,
        launchd_pre_extracted=build_info.get("launchd_extraction"),
    )
    effective_addon = Path(base_effective["effective_addon"])
    if effective_addon.resolve() != base_addon.resolve():
        _assert_under(effective_addon, state, "effective base addon")

    log.stage = "merge-auth-runtime"
    out_dir = state / "auth-runtime"
    _assert_under(out_dir, state, "auth-runtime output directory")
    if out_dir.resolve() == state.resolve():
        raise AuthRuntimeError(f"refusing to use the state directory itself as --out-dir: {out_dir}")
    command = build_tool_command(
        release_path,
        effective_addon,
        base_trust,
        stage,
        unixnu,
        out_dir,
        strict_cdhashes=strict_cdhashes,
    )
    meta = run_auth_tool(out_dir, command, log)

    if sha256_file(base_addon) != base_addon_sha_before:
        raise AuthRuntimeError(f"original base addon changed unexpectedly during the merge: {base_addon}")
    if sha256_file(base_trust) != base_trust_sha_before:
        raise AuthRuntimeError(f"original base trust bundle changed unexpectedly during the merge: {base_trust}")
    outputs = collect_outputs(out_dir)

    log.stage = "summarize"
    cd_summary = summarize_cdhashes(meta)
    for warning in cd_summary["warnings"]:
        log.warn(warning)
    if not cd_summary["verified_auth_cdhashes_match"]:
        log.warn(
            "AppleAuthStore CDHashes differ from the maintainer-verified 4 KiB reference; "
            "non-strict mode records the difference and continues (likely cross-toolchain)."
        )
    if not cd_summary["verified_launchd_cdhash_match"]:
        log.warn("merged launchd cache CDHash differs from the maintainer reference.")
    if strict_cdhashes:
        if not (cd_summary["verified_auth_cdhashes_match"] and cd_summary["computed_auth_cdhashes_match"]):
            raise AuthRuntimeError(
                "--strict-cdhashes: AppleAuthStore CDHashes do not match the maintainer-verified 4 KiB reference. "
                + cd_summary["cdhash_note"]
            )
        # The release tool's --require-verified-cdhashes only pins the four
        # AppleAuthStore artifacts.  The merged launchd CDHash legitimately
        # changes when the base launchd cache differs (e.g. the clean public
        # base has 715 OS jobs vs the maintainer base's 716 with opd-debugd),
        # so it is recorded as a warning and never turned into a strict failure.
    if "launchd_plist" not in outputs:
        log.warn("auth-runtime/launchd/launchd.plist was not produced by the merge tool")

    stage_hashes = {rel: sha256_file(stage / rel) for rel in AUTH_STAGE_REQUIRED}
    launchd_cache = dict(base_status)
    if base_effective.get("launchd_jobs") is not None:
        launchd_cache["launchd_jobs"] = base_effective["launchd_jobs"]
    os_image = build_info.get("os_image") or base_effective.get("os_image")
    os_image = _sanitize_os_info(os_image)
    nested_meta = dict(meta)
    nested_meta.setdefault("verified_auth_cdhashes_match", cd_summary["verified_auth_cdhashes_match"])
    nested_meta.setdefault("verified_launchd_cdhash_match", cd_summary["verified_launchd_cdhash_match"])

    result: Dict[str, Any] = {
        "ok": True,
        "tool": TOOL_NAME,
        "schema": SCHEMA_VERSION,
        "tool_version": TOOL_VERSION,
        "built_at": now_iso(),
        "strict_cdhashes": bool(strict_cdhashes),
        "force": bool(force),
        "skip_clone": effective_skip_clone,
        "skip_build": bool(skip_build),
        "work": str(work_path),
        "unixnu": str(unixnu),
        "state_dir": str(state),
        "release_dir": str(release_path),
        "release_tool": str(release_tool),
        "runtime_dir": str(assets["runtime_dir"]),
        "generated_json": str(generated),
        "decrypted_dir": str(decrypted),
        "auth_repo": sanitize_repo_url(auth_repo),
        "auth_src": auth_info["path"],
        "auth_source": auth_info["source"],
        "auth_head": auth_info["head"],
        "auth_head_expected": auth_info["commit_expected"],
        "auth_head_ok": auth_info["commit_ok"],
        "auth_branch": auth_info["branch"],
        "auth_worktree_clean": auth_info["clean"],
        "auth_tracked_changes": auth_info["tracked_changes"],
        "auth_stage": str(stage),
        "auth_stage_complete": not missing_auth_stage_files(stage),
        "auth_stage_missing": missing_auth_stage_files(stage),
        "auth_stage_artifact_sha256": stage_hashes,
        "auth_page_sizes": page_sizes,
        "build_status": build_info["status"],
        "base_addon": str(base_addon),
        "base_addon_sha256": base_addon_sha_before,
        "base_trust": str(base_trust),
        "base_trust_sha256": base_trust_sha_before,
        "base_launchd_cache": launchd_cache,
        "base_addon_augmented": bool(base_effective["augmented"]),
        "base_addon_effective": str(effective_addon),
        "base_addon_effective_sha256": base_effective["effective_addon_sha256"],
        "launchd_cache_source": base_effective["launchd_cache_source"],
        "base_launchd_cache_cdhash": base_effective.get("base_launchd_cache_cdhash"),
        "os_image": os_image,
        "out_dir": str(out_dir),
        "auth_tool_command": list(command),
        "outputs": outputs,
        "addon_sha256": outputs["addon"]["sha256"],
        "addon_bytes": outputs["addon"]["bytes"],
        "trust_sha256": outputs["trust"]["sha256"],
        "trust_bytes": outputs["trust"]["bytes"],
        "launchd_plist_cdhash": cd_summary["auth_cdhashes"]["launchd_plist"],
        "build_auth_runtime": nested_meta,
        "verified_auth_cdhashes_match": cd_summary["verified_auth_cdhashes_match"],
        "verified_launchd_cdhash_match": cd_summary["verified_launchd_cdhash_match"],
        "computed_auth_cdhashes_match": cd_summary["computed_auth_cdhashes_match"],
        "computed_launchd_cdhash_match": cd_summary["computed_launchd_cdhash_match"],
        "auth_cdhashes": cd_summary["auth_cdhashes"],
        "expected_auth_cdhashes": cd_summary["expected_auth_cdhashes"],
        "cdhash_differences": cd_summary["cdhash_differences"],
        "cdhash_note": cd_summary["cdhash_note"],
        "log_path": str(log.log_path),
    }
    return result


def build_auth_runtime(
    work: Any,
    state_dir: Any,
    release_dir: Any,
    *,
    auth_src: Optional[Any] = None,
    auth_stage: Optional[Any] = None,
    strict_cdhashes: bool = False,
    force: bool = False,
    skip_clone: bool = False,
    skip_build: bool = False,
    decrypted_dir: Optional[Any] = None,
    auth_repo: str = AUTH_REPO,
    json_mode: bool = False,
    console: bool = True,
    log_path: Optional[Any] = None,
) -> Dict[str, Any]:
    """Build and merge the AppleAuthStore runtime layer; return a summary dict.

    Args:
        work: Build #51.7 workspace root (contains ``work/UniXNU``) or UniXNU itself.
        state_dir: Writable state directory; holds the AppleAuthStore checkout,
            logs, temporary base addon and ``auth-runtime/`` output.
        release_dir: Extracted release root containing ``tools/build_auth_runtime.py``.
        auth_src: Existing AppleAuthStore checkout (verified at the pinned commit).
        auth_stage: Optional runtime-stage override (default inside ``auth_src``).
        strict_cdhashes: Fail unless the four AppleAuthStore CDHashes match the
            maintainer reference.  The merged launchd cache CDHash is recorded
            but never fails strict mode, because the clean base has a different
            launchd job count than the maintainer base.
        force: Rebuild ``build/runtime-stage`` even if it looks complete.
        skip_clone: Reuse ``<state>/AppleAuthStore`` (or ``auth_src``); no clone.
        skip_build: Do not clone or build; reuse an existing complete stage.
        decrypted_dir: Decrypted 24A446 image directory override.
        auth_repo: AppleAuthStore clone URL override.
        json_mode: Route informational logs to stderr (stdout stays clean).
        console: Mirror logs to the console.
        log_path: Override the log file path.

    Raises:
        AuthRuntimeError (including CommandError for failed external commands).
        Every raised error carries ``log_path``, ``warnings`` and ``stage`` when
        possible so a CLI or orchestrator can report them.
    """
    state = Path(state_dir).expanduser().resolve()
    log_file = Path(log_path).expanduser().resolve() if log_path is not None else state / LOG_REL
    logger = RuntimeLogger(log_file, to_stderr=json_mode, console=console)
    logger.info(
        f"{TOOL_NAME} {TOOL_VERSION}: work={work} state={state} release={release_dir} "
        f"strict_cdhashes={strict_cdhashes} force={force} skip_clone={skip_clone} skip_build={skip_build}"
    )
    try:
        result = _run_pipeline(
            work=work,
            state_dir=state,
            release_dir=release_dir,
            auth_src=auth_src,
            auth_stage=auth_stage,
            strict_cdhashes=strict_cdhashes,
            force=force,
            skip_clone=skip_clone,
            skip_build=skip_build,
            decrypted_dir=decrypted_dir,
            auth_repo=auth_repo,
            logger=logger,
        )
        result["ok"] = True
        result["log_path"] = str(logger.log_path)
        result["warnings"] = list(logger.warnings)
        logger.info(
            f"completed: addon_sha256={result['addon_sha256']} trust_sha256={result['trust_sha256']} "
            f"log={logger.log_path}"
        )
        return result
    except BaseException as exc:
        for attr, value in (
            ("log_path", str(logger.log_path)),
            ("warnings", list(logger.warnings)),
            ("stage", logger.stage),
        ):
            try:
                setattr(exc, attr, value)
            except Exception:  # noqa: BLE001 - best effort context
                pass
        logger.error(f"FAILED at stage {logger.stage}: {exc} (log: {logger.log_path})")
        raise
    finally:
        logger.close()


# ---------------------------------------------------------------------------
# Human-readable summary and CLI
# ---------------------------------------------------------------------------


def format_human_summary(result: Mapping[str, Any]) -> str:
    lines: List[str] = []
    lines.append("AppleAuthStore auth runtime: OK")
    lines.append(f"  auth source : {result.get('auth_src')} ({result.get('auth_source')}) HEAD={result.get('auth_head')} ok={result.get('auth_head_ok')}")
    lines.append(f"  auth stage  : {result.get('auth_stage')} ({result.get('build_status')})")
    lines.append(
        f"  base addon  : {result.get('base_addon')} sha256={result.get('base_addon_sha256')} "
        f"augmented={result.get('base_addon_augmented')} launchd_source={result.get('launchd_cache_source')}"
    )
    lines.append(f"  base trust  : {result.get('base_trust')} sha256={result.get('base_trust_sha256')}")
    lines.append(f"  out dir     : {result.get('out_dir')}")
    lines.append(f"    appsync-addon.bin          sha256={result.get('addon_sha256')} ({result.get('addon_bytes')} bytes)")
    lines.append(f"    appsync-owner-trust.bundle sha256={result.get('trust_sha256')}")
    lines.append(f"    launchd cache CDHash       {result.get('launchd_plist_cdhash')}")
    lines.append("  CDHashes (actual vs maintainer 4 KiB reference):")
    expected = result.get("expected_auth_cdhashes") or {}
    actual = result.get("auth_cdhashes") or {}
    for key in CDHASH_KEYS:
        mark = "MATCH" if actual.get(key) == expected.get(key) else "DIFF"
        lines.append(f"    {key:14s} {actual.get(key)}  [{mark}]")
    if result.get("verified_auth_cdhashes_match") is False:
        lines.append("  warning: AppleAuthStore CDHashes differ from the maintainer reference (non-strict mode continues).")
    if result.get("verified_launchd_cdhash_match") is False:
        lines.append("  warning: merged launchd cache CDHash differs from the maintainer reference.")
    if result.get("cdhash_note"):
        lines.append(f"  note: {result.get('cdhash_note')}")
    shown: List[str] = []
    for warning in result.get("warnings") or []:
        if warning in shown:
            continue
        shown.append(warning)
        lines.append(f"  warning: {warning}")
    lines.append(f"  log: {result.get('log_path')}")
    return "\n".join(lines)


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--work", required=True, type=Path,
                        help="Build #51.7 workspace root (contains work/UniXNU)")
    parser.add_argument("--state-dir", required=True, type=Path,
                        help="state directory: AppleAuthStore checkout, logs, temporary base addon, auth-runtime/")
    parser.add_argument("--release-dir", required=True, type=Path,
                        help="extracted release root containing tools/build_auth_runtime.py")
    parser.add_argument("--auth-src", type=Path, default=None,
                        help="existing AppleAuthStore git checkout (HEAD must be 808f303; never overwritten)")
    parser.add_argument("--auth-stage", type=Path, default=None,
                        help="override runtime-stage directory (default: <auth-src>/build/runtime-stage)")
    parser.add_argument("--strict-cdhashes", action="store_true",
                        help="pass --require-verified-cdhashes: fail unless the four AppleAuthStore CDHashes match the maintainer reference")
    parser.add_argument("--force", action="store_true",
                        help="rebuild build/runtime-stage even if it looks complete")
    parser.add_argument("--skip-clone", action="store_true",
                        help="do not clone; reuse <state>/AppleAuthStore (or --auth-src) and verify HEAD")
    parser.add_argument("--skip-build", action="store_true",
                        help="do not clone or build; reuse an existing complete runtime-stage")
    parser.add_argument("--decrypted-dir", type=Path, default=None,
                        help=f"directory with decrypted {OS_BUILD} OS .dmg (default: <unixnu>/out/ipsw/{OS_BUILD})")
    parser.add_argument("--auth-repo", default=AUTH_REPO,
                        help="AppleAuthStore clone URL (default: %(default)s)")
    parser.add_argument("--json", action="store_true", dest="json_mode",
                        help="emit exactly one JSON object on stdout (logs go to stderr and the log file)")
    return parser


def _failure_payload(exc: BaseException, state_dir_arg: Any) -> Dict[str, Any]:
    fallback_log = str(Path(state_dir_arg).expanduser().resolve() / LOG_REL)
    return {
        "ok": False,
        "tool": TOOL_NAME,
        "schema": SCHEMA_VERSION,
        "error": redact_url_credentials(str(exc)),
        "error_type": type(exc).__name__,
        "stage": getattr(exc, "stage", None),
        "log_path": getattr(exc, "log_path", None) or fallback_log,
        "warnings": list(getattr(exc, "warnings", []) or []),
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    try:
        result = build_auth_runtime(
            args.work,
            args.state_dir,
            args.release_dir,
            auth_src=args.auth_src,
            auth_stage=args.auth_stage,
            strict_cdhashes=args.strict_cdhashes,
            force=args.force,
            skip_clone=args.skip_clone,
            skip_build=args.skip_build,
            decrypted_dir=args.decrypted_dir,
            auth_repo=args.auth_repo,
            json_mode=args.json_mode,
            console=True,
        )
    except KeyboardInterrupt:
        payload = {
            "ok": False,
            "tool": TOOL_NAME,
            "schema": SCHEMA_VERSION,
            "error": "interrupted",
            "error_type": "KeyboardInterrupt",
            "stage": None,
            "log_path": str(Path(args.state_dir).expanduser().resolve() / LOG_REL),
            "warnings": [],
        }
        if args.json_mode:
            print(json.dumps(payload, ensure_ascii=False, indent=2), flush=True)
        else:
            print("ERROR: interrupted", file=sys.stderr, flush=True)
        return 130
    except Exception as exc:  # noqa: BLE001 - CLI boundary: report cleanly and exit 1
        payload = _failure_payload(exc, args.state_dir)
        if args.json_mode:
            print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=False), flush=True)
        else:
            print(f"ERROR: {payload['error']}", file=sys.stderr, flush=True)
            if payload.get("stage"):
                print(f"Stage: {payload['stage']}", file=sys.stderr, flush=True)
            print(f"Log: {payload['log_path']}", file=sys.stderr, flush=True)
        return 1

    if args.json_mode:
        print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=False), flush=True)
    else:
        print(format_human_summary(result), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
