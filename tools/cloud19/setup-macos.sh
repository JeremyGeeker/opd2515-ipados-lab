#!/bin/bash
# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
# Run in a separate Actions step after setup-python (3.12 recommended).
# --preflight checks only the base image. --check verifies the installed
# environment in a later step. Neither mode installs packages or edits PATH files.
set -euo pipefail
fail() { printf 'cloud19: %s\n' "$*" >&2; exit 1; }
need() { command -v "$1" >/dev/null || fail "missing command: $1"; }
mode=${1:---install}
case "$mode" in
    --install|--preflight|--check) ;;
    *) fail "usage: bash setup-macos.sh [--preflight|--install|--check]" ;;
esac
[[ $# -le 1 ]] || fail "unexpected arguments"
[[ $(uname -s) == Darwin && $(uname -m) == arm64 ]] ||
    fail "use a native Apple Silicon macOS runner (xcode-27)"
unset SDKROOT
export HOMEBREW_NO_AUTO_UPDATE=1 HOMEBREW_NO_INSTALL_CLEANUP=1 HOMEBREW_NO_ENV_HINTS=1
export PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONDONTWRITEBYTECODE=1
for tool in brew python3 xcrun xcodebuild clang codesign hdiutil plutil git make curl tar shasum lipo nm otool strip; do need "$tool"; done
python3 -I -c 'import sys,platform,venv,tomllib
if sys.version_info < (3,11) or platform.machine() != "arm64": sys.exit(1)' ||
    fail "select arm64 Python 3.11+ with venv (setup-python 3.12)"
check_space() {
    python3 -I - "${GITHUB_WORKSPACE:-$PWD}" "${RUNNER_TEMP:-$PWD}" <<'PY'
import shutil, sys
for label, path in zip(("workspace", "temporary directory"), sys.argv[1:]):
    free = shutil.disk_usage(path).free
    print(f"{label}: {free/2**30:.1f} GiB free")
    if free < 55*2**30:
        sys.exit(f"cloud19: {label} needs at least 55 GiB free. Use a larger Mac volume.")
PY
}
xcode=$(xcodebuild -version) || fail "full Xcode required"
printf '%s\n' "$xcode"
[[ $xcode =~ ^Xcode[[:space:]]+([0-9]+) && ${BASH_REMATCH[1]} -ge 27 ]] ||
    fail "Xcode 27+ required. Choose xcode-27 or set DEVELOPER_DIR."
for sdk in macosx iphoneos; do
    root=$(xcrun --sdk "$sdk" --show-sdk-path) || fail "missing $sdk SDK"
    version=$(xcrun --sdk "$sdk" --show-sdk-version) || fail "cannot read $sdk version"
    printf '%s SDK %s\n' "$sdk" "$version"
    [[ -d "$root" && $version =~ ^([0-9]+)[.] && ${BASH_REMATCH[1]} -ge 27 ]] ||
        fail "$sdk SDK 27+ required. Choose xcode-27."
    for tool in clang clang++ ar strip; do
        xcrun --sdk "$sdk" --find "$tool" >/dev/null || fail "missing $sdk $tool"
    done
done
for tool in vtool dwarfdump; do
    xcrun --find "$tool" >/dev/null || fail "missing $tool for the A829 plug-in"
done
apple_clang() {
    [[ $(clang --version) == *"Apple clang"* ]] || fail "keep Apple clang first on PATH"
}
apple_clang
check_space
if [[ $mode == --preflight ]]; then exit 0; fi

# Match UniXNU d040838 scripts/requirements-adreno-compiler.txt.
packages=(meson==1.9.1 Mako==1.3.10 MarkupSafe==3.0.4 packaging==25.0 PyYAML==6.0.3 ply==3.11)
llvm_tools=(llvm-as llvm-objcopy llvm-nm llvm-objdump llvm-lib llvm-rc)
if [[ $mode == --install ]]; then
    [[ ${GITHUB_ACTIONS:-} == true && -d ${RUNNER_TEMP:-} && -w ${GITHUB_PATH:-} && -w ${GITHUB_ENV:-} ]] ||
        fail "--install requires an Actions job with RUNNER_TEMP, GITHUB_PATH and GITHUB_ENV"
    formulas=(llvm lld zstd mtools dtc ipsw bison flex glslang shaderc spirv-tools age)
    for tool in cmake ninja unifdef rustup; do
        command -v "$tool" >/dev/null || formulas+=("$tool")
    done
    brew install "${formulas[@]}"
    work=$(mktemp -d "$RUNNER_TEMP/cloud19.XXXXXXXX")
    python3 -m venv "$work/python"
    bin="$work/python/bin"
    "$bin/python3" -m pip install --no-cache-dir "${packages[@]}"

    # CLANGPDB needs a single directory with both LLVM and LLD tools. Keep
    # that directory off PATH so Apple clang remains the default compiler.
    LLVM_BIN="$(brew --prefix llvm)/bin"
    lld_bin="$(brew --prefix lld)/bin"
    CLANG_BIN="$work/clangpdb"
    mkdir "$CLANG_BIN"
    for tool in clang llvm-lib llvm-rc; do ln -s "$LLVM_BIN/$tool" "$CLANG_BIN/$tool"; done
    ln -s "$lld_bin/lld-link" "$CLANG_BIN/lld-link"
    for tool in "${llvm_tools[@]}"; do ln -s "$LLVM_BIN/$tool" "$bin/$tool"; done
    for tool in ld.lld lld-link; do ln -s "$lld_bin/$tool" "$bin/$tool"; done
    for tool in bison flex; do ln -s "$(brew --prefix "$tool")/bin/$tool" "$bin/$tool"; done
    if ! command -v unifdef >/dev/null; then ln -s "$(brew --prefix unifdef)/bin/unifdef" "$bin/unifdef"; fi
    # Homebrew can expose just rustup on PATH. Its cargo/rustc proxies
    # remain under the formula prefix on such runners.
    if command -v rustup >/dev/null && [[ -x "$(dirname "$(command -v rustup)")/cargo" &&
                                        -x "$(dirname "$(command -v rustup)")/rustc" ]]; then
        rustbin=$(dirname "$(command -v rustup)")
    else
        rustbin="$(brew --prefix rustup)/bin"
    fi
    for tool in rustup rustc cargo; do
        [[ -x "$rustbin/$tool" ]] || fail "missing Rust proxy $tool"
        ln -s "$rustbin/$tool" "$bin/$tool"
    done
    export PATH="$bin:$PATH"
    rustup toolchain install 1.98.0 --profile minimal --component rust-src --no-self-update
    check_space
fi

apple_clang
for tool in age age-keygen zstd dtc ipsw bison flex glslangValidator glslc spirv-val \
    cmake ninja meson unifdef mtype mcopy mdir mformat mmd rustup cargo rustc \
    ld.lld lld-link "${llvm_tools[@]}"; do need "$tool"; done
[[ -n ${LLVM_BIN:-} && -n ${CLANG_BIN:-} ]] || fail "run --install in a previous Actions step"
for tool in clang llvm-lib llvm-rc lld-link; do
    [[ -x "$CLANG_BIN/$tool" ]] || fail "missing CLANGPDB tool: $tool"
done
python3 -I - "$CLANG_BIN" "${packages[@]}" <<'PY'
from importlib.metadata import version
from pathlib import Path
import mako, mesonbuild, packaging, ply, re, subprocess, sys, yaml
for pin in sys.argv[2:]:
    name, expected = pin.split("==")
    if version(name) != expected:
        sys.exit(f"cloud19: expected {pin}, got {version(name)}")
def release(tool):
    result = subprocess.check_output([str(tool), "--version"], text=True)
    return tuple(map(int, re.search(r"\b(\d+)\.(\d+)\.(\d+)\b", result).groups()))
if release("bison") < (3, 7, 0):
    sys.exit("cloud19: Mesa requires Bison >= 3.7")
llvm, lld = (release(Path(sys.argv[1]) / cmd) for cmd in ("clang", "lld-link"))
if llvm != lld:
    sys.exit(f"cloud19: CLANGPDB needs matching LLVM and LLD releases, got {llvm} and {lld}")
print("LLVM and LLD", ".".join(map(str, llvm)))
PY
export RUSTUP_AUTO_INSTALL=0
rustup component list --toolchain 1.98.0 --installed | grep -E '^rust-src([ -]|$)' >/dev/null ||
    fail "rust-src for 1.98.0 unavailable"
cargo +1.98.0 --version
rustc +1.98.0 --version
stdlib="$(rustc +1.98.0 --print sysroot)/lib/rustlib/src/rust/library"
[[ -f "$stdlib/.cargo/config.toml" && -d "$stdlib/vendor" ]] ||
    fail "rust-src lacks the offline standard library dependencies for A829"
rustc +1.98.0 --print target-list | grep -Fx arm64e-apple-ios >/dev/null ||
    fail "arm64e iOS target unsupported"
if [[ $mode == --install ]]; then
    printf '%s\n' "$bin" >> "$GITHUB_PATH"
    printf 'LLVM_BIN=%s\nCLANG_BIN=%s\n' "$LLVM_BIN" "$CLANG_BIN" >> "$GITHUB_ENV"
fi
echo "cloud19: macOS build dependencies ready"
