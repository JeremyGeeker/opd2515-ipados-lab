#!/bin/bash
# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
# Rebuild the nt04 iPadOS plug-in from pinned local Git objects. No device access.
set -euo pipefail
umask 077
if [[ $# != 4 ]]; then
    echo "Usage: bash build.sh A829_REPO MESA_REPO UNIXNU_SCRIPTS NEW_OUTPUT" >&2
    exit 2
fi
here=$(cd "$(dirname "$0")" && pwd -P)
driver=$(cd "$1" && pwd -P)
mesa=$(cd "$2" && pwd -P)
scripts=$(cd "$3" && pwd -P)
driver_rev=9f2197324cabb64b8ae1f18028b92e6d210c0b8f
pac_hash=a138b706f0738124472322643ec55738d980bbeef5a65f2f73465e9ea21ec48a
export GIT_NO_REPLACE_OBJECTS=1 GIT_NO_LAZY_FETCH=1
export CARGO_NET_OFFLINE=true PYTHONDONTWRITEBYTECODE=1
export RUSTUP_TOOLCHAIN=1.98.0 RUSTUP_AUTO_INSTALL=0
unset SDKROOT
[[ $(shasum -a 256 "$scripts/rust-pac-rewrite.py" | cut -d ' ' -f1) == "$pac_hash" ]] ||
    { echo "Unexpected UniXNU rust-pac-rewrite.py" >&2; exit 1; }
for tool in git xcrun meson ninja cargo rustc llvm-objcopy python3; do
    command -v "$tool" >/dev/null || { echo "Missing $tool" >&2; exit 1; }
done
mkdir "$4"
out=$(cd "$4" && pwd -P)
mkdir "$out"/{driver,mesa,objs,tmp,cache}
export TMPDIR="$out/tmp/" CLANG_MODULE_CACHE_PATH="$out/cache"
export CARGO_TARGET_DIR="$out/cargo"
git -C "$driver" archive "$driver_rev" | tar -xf - -C "$out/driver"
cd "$out/driver"
source tools/a830-build-config
source tools/a830-pac
[[ $(git -C "$mesa" rev-parse "$MESA_BASE^{tree}") == "$MESA_TREE" ]] ||
    { echo "Mesa tree does not match A829" >&2; exit 1; }
git -C "$mesa" archive "$MESA_BASE" | tar -xf - -C "$out/mesa"
sdk=$(xcrun --sdk iphoneos --show-sdk-path)
target=arm64e-apple-ios27.0
cat > "$out/arm64e.ini" <<INI
[binaries]
c = ['xcrun', 'clang', '-target', '$target', '-isysroot', '$sdk']
cpp = ['xcrun', 'clang++', '-target', '$target', '-isysroot', '$sdk']
objc = ['xcrun', 'clang', '-target', '$target', '-isysroot', '$sdk']
objcpp = ['xcrun', 'clang++', '-target', '$target', '-isysroot', '$sdk']
ar = ['xcrun', 'ar']
strip = ['xcrun', 'strip']
[host_machine]
system = 'darwin'
cpu_family = 'aarch64'
cpu = 'arm64e'
endian = 'little'
[properties]
needs_exe_wrapper = true
INI
# Keep git apply inside the exported directories, even under another Git checkout.
export GIT_CEILING_DIRECTORIES="$out"
prepare_mesa "$out/mesa" "$out/mesa-build" -Dlibunwind=disabled -Dspirv-tools=disabled --cross-file "$out/arm64e.ini"

export RUSTC_BOOTSTRAP=1 IPHONEOS_DEPLOYMENT_TARGET=27.0
python3 - <<'PY'
from pathlib import Path
for name in ['backend-xnu-adreno/src/lib.rs', 'backend-xnu-adreno/src/transport.rs',
             'native-metal-v2-ffi/src/lib.rs']:
    path = Path('rust') / name
    text = path.read_text()
    if 'target_os = "macos"' not in text:
        raise SystemExit(f'Unexpected platform guard in {path}')
    path.write_text(text.replace('target_os = "macos"', 'any(target_os = "macos", target_os = "ios")'))
PY
# rust-src includes the standard library's pinned vendor directory.
vendor_config="$(rustc +1.98.0 --print sysroot)/lib/rustlib/src/rust/library/.cargo/config.toml"
[[ -f "$vendor_config" ]] || { echo 'Install rust-src for Rust 1.98.0' >&2; exit 1; }
cargo +1.98.0 build --config "$vendor_config" --frozen --release --target arm64e-apple-ios -p native-metal-v2-ffi -Z build-std=std,panic_unwind
prepare_rust_pac "$CARGO_TARGET_DIR/arm64e-apple-ios/release/libnative_metal_v2_ffi.a" "$out/librust_pac.a"

TAG=$( { echo "$MESA_TREE"; cat tools/a830-build-config patches/*.patch "${AIR_SOURCES[@]}" cpp/air-to-nir/src/*.hpp \
    cpp/air-to-nir/include/air_to_nir/*; } | shasum -a 256 | cut -c1-12)
compiler_flags "$out/mesa" "$out/mesa-build" "$TAG"
CF=(-target "$target" -isysroot "$sdk" -arch arm64e -std=c++20 -O2 -Wall -Wextra -Wno-deprecated-declarations
    -Wno-missing-field-initializers -Wno-unused-parameter)
printf '#import <Metal/Metal.h>\nMTLForwardProgressUsage probe;\n' > "$out/probe.mm"
xcrun clang++ "${CF[@]}" -fsyntax-only "$out/probe.mm" 2> /dev/null || CF+=(-DNM_SDK_NO_FORWARD_PROGRESS_USAGE)
xcrun clang -target "$target" -isysroot "$sdk" -std=c11 -O2 -c objc/NativeAdrenoMetalV2/RustPacBoundary.c -o "$out/objs/pac.o"
pids=()
for s in "${PM4_SOURCES[@]}"; do xcrun clang++ "${CF[@]}" "${PM4_FLAGS[@]}" -c "$s" -o "$out/objs/${s##*/}.o" & pids+=($!); done
for s in "${AIR_SOURCES[@]}"; do xcrun clang++ "${CF[@]}" "${AIR_FLAGS[@]}" -c "$s" -o "$out/objs/${s##*/}.o" & pids+=($!); done
for p in "${pids[@]}";do wait "$p"; done

# Match the iOS front end without importing Mesa headers into Objective-C++.
git apply --no-index "$here/ipados.patch"
front=objc/NativeAdrenoMetalV2
front_flags=()
for flag in "${AIR_FLAGS[@]}"; do
    if [[ "$flag" == -isystem ]]; then break; fi
    front_flags+=("$flag")
done
cp "$here/ios-bindings.h" "$out/"
cp "$front/NativeAdrenoMetalV2.mm" "$out/iOS-stage.mm"
echo "120fca63f62f85718551167c17e9e63f6f0b60dd0ccd8a8df3a3dcf726acd700  $out/iOS-stage.mm" | shasum -a 256 -c -
xcrun clang++ "${CF[@]}" "${PM4_FLAGS[@]}" "${front_flags[@]}" -iquote "$front" \
    -fobjc-arc "$out/iOS-stage.mm" -c -o "$out/nmstage.o"

B="$out/NMAdrenoMetal.bundle"
BIN="$B/NMAdrenoMetal"
mkdir "$B"
xcrun clang++ -target "$target" -isysroot "$sdk" -arch arm64e -bundle -Wl,-fixup_chains -Wl,-undefined,error -Wl,-dead_strip \
    -Wl,-map,"$out/link.map" -framework Metal -framework IOSurface \
    -framework IOKit -framework Foundation -framework CoreFoundation -lz "$out/objs/"*.o "$out/nmstage.o" "$out/librust_pac.a" "${MESA_LIBS[@]}" -o "$BIN"
cp "$scripts/rust-pac-rewrite.py" "$out/"
[ "$(shasum -a 256 "$out/rust-pac-rewrite.py" | cut -d' ' -f1)" = "$pac_hash" ] || { echo "FAIL: not the pinned rust-pac-rewrite.py" >&2; exit 1; }
python3 "$out/rust-pac-rewrite.py" "$BIN" "$out/link.map" librust_pac.a | tee "$out/pac-rewrite.txt"
grep -q '^PASS' "$out/pac-rewrite.txt"
cp "$BIN" "$out/NMAdrenoMetal.unstripped"   # for symbolicating crash reports
strip -x "$BIN"
test "$(lipo -archs "$BIN")" = arm64e
xcrun vtool -show-build "$BIN" | grep -q 'minos 27.0'
otool -L "$BIN" > "$out/otool-L.txt"; nm -m "$BIN" > "$out/nm.txt"
if grep -iE 'vulkan|turnip|llvm|homebrew' "$out/otool-L.txt"; then echo "FAIL: unexpected library" >&2; exit 1; fi
if grep -E '(^|[ _])(vk[A-Z]|_?tu_|LLVM)' "$out/nm.txt"; then echo "FAIL: unexpected symbol" >&2; exit 1; fi
cat > "$B/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleExecutable</key><string>NMAdrenoMetal</string>
<key>CFBundleIdentifier</key><string>local.a829.NMAdrenoMetal</string>
<key>CFBundlePackageType</key><string>BNDL</string>
<key>CFBundleShortVersionString</key><string>0.1.6.3</string>
<key>CFBundleVersion</key><string>1</string>
<key>MinimumOSVersion</key><string>27.0</string>
<key>MetalPluginClassName</key><string>NMAdrenoMetalDevice</string>
<key>MetalPluginName</key><string>NMAdrenoMetal</string>
<key>NSPrincipalClass</key><string>NMAdrenoMetalDevice</string>
</dict></plist>
PLIST
codesign --force --sign - --pagesize 4096 --identifier local.a829.NMAdrenoMetal "$B"
chmod 755 "$BIN"
chmod 644 "$B/Info.plist" "$B/_CodeSignature/CodeResources"
codesign --verify --strict "$B"
xcrun vtool -show-build "$BIN"
xcrun dwarfdump --uuid "$BIN"
shasum -a 256 "$BIN"
