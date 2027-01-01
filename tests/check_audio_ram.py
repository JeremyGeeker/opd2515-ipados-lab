#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""Apply the three RAM audio patches in isolation and exercise the resulting source."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from check_mic_scale import FILES, PACKAGE, extract

HERE = Path(__file__).resolve().parent
PATCHES = HERE.parent / "patches/audio-ram"
SERIES = ("01-adsp-wpss.patch", "02-audio-wake.patch", "03-mic-gain.patch")
PROTO = PACKAGE / "Opd2515RprocProto.h"
INPUTS = set(FILES) | {PACKAGE / name for name in (
    "Opd2515Rproc.cpp", "Opd2515Rproc.h", "Opd2515Sensors.cpp", "Opd2515Sensors.h",
    "Opd2515PowerProto.h", "Opd2515ThermalPower.cpp", "qcom/QcomGlink.c", "qcom/QcomGlink.h",
)} | {Path("board/opd2515/scripts/build-opd2515-drivers.py")}


def section(text, start, end):
    left = text.index(start)
    return text[left:text.index(end, left + len(start))]


def excerpts(root, baseline):
    """Compile the actual patched branches, stubbing only the surrounding hardware."""
    folder = root / PACKAGE
    rproc = (folder / "Opd2515Rproc.cpp").read_text()
    audio = (folder / "Opd2515AudioDevice.cpp").read_text()
    power = (folder / "Opd2515ThermalPower.cpp").read_text()
    send = "if (!pktLen || opd2515_glink_send(gGprChan, pkt, pktLen) != 0) break;" if baseline else (
        "if (!pktLen) break;\n        // Publish before")
    parts = {
        "submit": section(rproc, send, "        gAud.writesSent++;"),
        "complete": section(rproc, "if (slot < kAudioSlots && __atomic_exchange_n(&gAud.slotBusy[slot]",
                            "        __atomic_fetch_add(&gAud.writesDone"),
        "state": section(power, "struct DdrBcmState {", "static void ufsPreReadDdrBoost(void);"),
        "diag": section(power, "static void dumpDdrStatus() {" if baseline else "struct PanelAudioGuard {",
                        "static const char *thermalProfileName("),
        "gov": section(power, "static void govTickDdrAuto(", "    if (swaps == 0u) return;") + "}\n",
        "io": "" if baseline else section(audio, 'extern "C" int opd2515_audio_panel_io(',
                                          'extern "C" int opd2515_audio_dp_is_running('),
    }
    if not baseline:
        parts["control"] = (HERE / "mic_scale_host.cpp").read_text().split("static double db32(", 1)[0]
        parts["session"] = section(audio, "// run() must acquire this lock",
                                   "            __atomic_store_n(&gMicRunning, running")
        parts["stop"] = section(audio, "__atomic_fetch_and(&gMicSessionFlags",
                                "            __atomic_store_n(&gMicRunning, 0u")
        parts["period"] = section(audio, "opd2515_micgain::apply(micRamp", "gMicPeriods = gMicPeriods")
        parts["flags"] = section(audio, "const uint32_t mf = __atomic_load_n(&gMicSessionFlags",
                                 'sm8845_usbcon_printf("[audio] dp:').replace("sm8845_usbcon_printf", "inspect_printf")
        parts["watch"] = section(rproc, "struct AudioWatch {", "// A6.2 Independent DisplayPort")
        parts["restart"] = "".join(section(rproc, token, "\n}") + "\n}\n"
                                   for token in ("bool runWpssStop() {", "void runWpssRestart() {"))
        if rproc.count("resetEdgeGlinkSmem(e);") != 1 or "resetEdgeGlinkSmem(e);" not in parts["restart"]:
            raise RuntimeError("Unexpected shared FIFO reset outside confirmed stop")
        if rproc.count("audioPumpTick();") != 1:
            raise RuntimeError("Unexpected number of playback pump callers")
    for name, text in parts.items():
        (root / f"audio_{name}.inc").write_text(text)


def verify(root, source):
    env = dict(os.environ, TMPDIR=str(root), CLANG_MODULE_CACHE_PATH=str(root / "modules"),
               GIT_CEILING_DIRECTORIES=str(root.parent))
    for name in ("GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE", "GIT_COMMON_DIR"):
        env.pop(name, None)

    def run(*command, check=True):
        return subprocess.run(command, check=check, env=env, cwd=root)

    def check_host(target, *flags, expected=0):
        result = root / target
        run("clang++", "-std=c++17", "-O1", "-Wall", "-Wextra", "-Werror",
            "-Wno-unused-parameter", "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
            "-I", root, "-I", root / PACKAGE, *flags, HERE / (target + ".cpp"), "-o", result)
        rc = run(result, check=False).returncode
        if rc != expected:
            raise RuntimeError(f"{target} exited with {rc}, expected {expected}")

    def apply(name, reverse=False):
        opts = ["--reverse"] if reverse else []
        for extra in (["--check"], []):
            run("git", "apply", "--no-index", "--whitespace=error", *extra, *opts, PATCHES / name)

    if (source / PROTO).exists():
        raise ValueError("Expected the unmodified 51.7 board source without #116")
    for path in INPUTS:
        (root / path.parent).mkdir(exist_ok=True, parents=True)
        shutil.copyfile(source / path, root / path)

    apply(SERIES[0])
    excerpts(root, baseline=True)
    check_host("audio_transport_host", "-DBASELINE=1", expected=2)
    check_host("audio_panel_host", "-DBASELINE=1", expected=31)
    for name in SERIES[1:]:
        apply(name)
    excerpts(root, baseline=False)
    check_host("audio_transport_host")
    run("clang", "-std=c11", "-Wall", "-Wextra", "-Werror", "-c",
        root / PACKAGE / "qcom/QcomGlink.c", "-o", root / "glink.o")
    extract(root)
    for flags in ([], ["-DXNU_TARGET_OS_OSX=1"]):
        check_host("audio_panel_host", *flags)
        check_host("mic_scale_host", *flags)
        check_host("audio_session_host", *flags)

    for name in reversed(SERIES):
        apply(name, reverse=True)
    if (root / PROTO).exists() or any((root / p).read_bytes() != (source / p).read_bytes() for p in INPUTS):
        raise RuntimeError("Reverse application changed the baseline")
    print("PASS: WPSS, playback accounting, panel transitions, gain metadata and byte-exact rollback")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="opd-audio-") as temp:
        verify(Path(temp), args.source.resolve())
