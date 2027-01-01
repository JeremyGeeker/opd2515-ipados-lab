# /// script
# requires-python = ">=3.11"
# dependencies = ["unicorn==2.1.4"]
# ///
# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""OPD2515 #9. Replay only the offline 24A446 iPad screen geometry decisions.

Give the path of the local, read-only iPad dyld cache. Requires ipsw 3.1.764.
No device connection, cache modification, code export or app launch. The test
supplies synthetic App and OS responses. Outputs are predictions, not device measurements.
"""

import argparse
import hashlib
import subprocess
from functools import lru_cache
from pathlib import Path
from struct import pack, unpack

from unicorn import UC_ARCH_ARM64, UC_HOOK_CODE, UC_MODE_ARM, Uc
from unicorn.arm64_const import (
    UC_ARM64_REG_D0,
    UC_ARM64_REG_LR,
    UC_ARM64_REG_PC,
    UC_ARM64_REG_SP,
    UC_ARM64_REG_X0,
    UC_ARM64_REG_X22,
)

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("cache", type=Path)
args = parser.parse_args()
d = str(args.cache.resolve(strict=True))
if not args.cache.is_file() or not __debug__:
    raise SystemExit("Provide the main cache file and use Python without -O.")


def read(a, n):
    return subprocess.check_output(
        ["ipsw", "dyld", "dump", d, hex(a), "-s", str(n), "-b"],
        stderr=subprocess.DEVNULL,
    )


def dis(a, n=0):
    return subprocess.check_output(
        ["ipsw", "dyld", "disass", d, "-q", "-a", hex(a)]
        + (["-c", str(n)] if n else []),
        text=True,
        stderr=subprocess.DEVNULL,
    )


read = lru_cache(None)(read)
dis = lru_cache(None)(dis)
# Order: layout ivars, standard sizes, jump table, then the six methods below.
parts = [
    (0x26CF6F798, 20),
    (0x19A22CEC8, 16 * 34),
    (0x224B52364, 26 * 4),
    (0x2253D54A8, 0x27C),
    (0x224969FF4, 0x1FC),
    (0x224BAE868, 0xBD0),
    (0x22496A1F0, 0x2000),
    (0x224BAD444, 0x600),
    (0x224BAF438, 0x1C0),
]
if (
    hashlib.sha256(b"".join(read(a, n) for a, n in parts)).hexdigest()
    != "ab601be44ee32a20dbf713f3565bca5d8ffe0bd25bb0148089dff6bff64fb4a9"
):
    raise SystemExit("Unrecognized geometry implementation. No replay performed.")


def dbl(x):
    return unpack("<d", pack("<Q", x))[0]


def bits(x):
    return unpack("<Q", pack("<d", x))[0]


import os

os.environ["d"] = d
import make_policy as policy

BILI = "tv.danmaku.bilianime"
GAME = "com.tencent.smoba"
assert policy.render() == policy.PATCH.read_text()
replacement, ops = policy.policy()
labels = {}
for i, line in enumerate(ops):
    addr = policy.SITE + i * 4
    token = line.split()[0]
    value = hex(addr + int(line.split("#")[-1])) if token == "bl" else ""
    labels[addr] = (token, value)


def run(
    w,
    h,
    modern=True,
    system=False,
    tablet=True,
    gestures=True,
    medusa=True,
    bundle=BILI,
    patched=False,
    context=True,
):
    u = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    mapped = set()

    def put(a, b):
        for p in range(a & ~4095, a + len(b), 4096):
            if p not in mapped:
                u.mem_map(p, 4096)
                mapped.add(p)
        u.mem_write(a, b)

    OBJ = 0x610000
    IDENT = 0x614000
    fallback_hits = []
    put(OBJ, bytes(4096))
    put(OBJ + 0xA8, pack("<Q", IDENT if bundle else 0))
    put(0x620000, bytes(4096))
    put(0x268194BF0, pack("<Q", 0x600088))
    put(0x26CF6F798, read(0x26CF6F798, 20))
    put(0x268186F00, pack("<Q", 0x19A22CEC8))
    put(0x19A22CEC8, read(0x19A22CEC8, 16 * 34))
    put(0x224B52364, read(0x224B52364, 26 * 4))
    x = UC_ARM64_REG_X0
    y = UC_ARM64_REG_D0
    done = False
    r = u.reg_read
    wr = u.reg_write

    def mask():
        return unpack("<Q", u.mem_read(OBJ + 0xC8, 8))[0]

    m = 0

    def step(uc, addr, size, data):
        nonlocal done
        ins, op = inst[addr]
        if addr == policy.SITE and r(UC_ARM64_REG_X22) & 1:
            fallback_hits.append(True)
        if ins in ("retab", "ret"):
            done = True
            uc.emu_stop()
        # The harness models method calls as ordinary function calls. No OS runs.
        if ins in ("pacibsp", "autibsp"):
            wr(UC_ARM64_REG_PC, addr + 4)
        if ins == "b" and op == "0x2280d6960":
            wr(x, int(system))
            done = True
            uc.emu_stop()
        if ins != "bl":
            return
        dest = int(op, 16)
        if patched and addr in labels:
            # Verify that each newly assembled BL really reaches the method
            # which the harness is about to emulate, including negative offsets.
            word = unpack("<I", u.mem_read(addr, 4))[0]
            assert word >> 26 == 0b100101
            signed = ((word & 0x3FFFFFF) ^ 0x2000000) - 0x2000000
            assert addr + signed * 4 == dest
        # SpringBoard context, SplashBoard launch, and supported-type policy.
        if dest == 0x22816BDD0:
            wr(x, int(context))
        elif dest in (
            0x2280015A0,
            0x228019480,
            0x22813C010,
            0x22813A900,
            0x22813A910,
            0x22813A920,
            0x22813A8F0,
            0x22813A8E0,
            0x22813A8D0,
            0x22813A930,
            0x22813A940,
        ):
            wr(x, 0x600088)
        elif dest in (0x228101BE0, 0x2280B4DF0):
            wr(x, 1)
        # Device class and home button type are independent of the application.
        elif dest == 0x2280169C0:
            wr(x, 1)
        elif dest == 0x22816BA50:
            wr(x, 2)
        elif dest == 0x22816B610:
            wr(x, 2 if gestures else 1)
        elif dest == 0x224969FF4:
            wr(x, bypass)
        elif dest == 0x22496D728 or dest in (0x2280C3610, 0x2280CA590):
            wr(x, 0)
        elif dest == 0x2280982B0:
            wr(x, m)
        elif dest in (0x22816BDC0, 0x228061BF0):
            for i, v in enumerate((0, 0, w, h)):
                wr(y + i, bits(v))
        elif dest == 0x228146AF0:
            assert dbl(r(y + 2)) == 1 and dbl(r(y)) == w and dbl(r(y + 1)) == h
        # BaseBoard's componentwise comparisons on integer point sizes.
        elif dest in (0x228168AC0, 0x22816D3D0, 0x22816D3E0):
            a, b, c, e = [dbl(r(y + i)) for i in range(4)]
            z = {
                0x228168AC0: (a == c and b == e),
                0x22816D3D0: (a >= c and b >= e),
                0x22816D3E0: (a < c and b < e),
            }[dest]
            wr(x, int(z))
        elif dest == 0x2280AFD20:
            wr(x, int(bool(mask() & r(x + 2))))
        # SDK-link predicates for a synthetic modern build.
        elif dest in (
            0x2253D5434,
            0x2280D37D0,
            0x2280D3EB0,
            0x2280D5440,
            0x2280D55D0,
            0x2280D58A0,
            0x2280D58B0,
            0x2280D6570,
            0x2280D6920,
            0x2280D6A40,
            0x2280D7170,
        ):
            wr(x, int(modern))
        elif dest == 0x2280C02A0:
            wr(x, int(medusa))
        else:
            raise ValueError((hex(addr), hex(dest)))
        wr(UC_ARM64_REG_PC, addr + 4)

    inst = {}
    u.hook_add(UC_HOOK_CODE, step)

    def call(a, n=0, v=0):
        nonlocal done, inst
        done = False
        inst = {}
        for line in dis(a, n).splitlines():
            fields = line.split()
            if len(fields) >= 6 and fields[0].startswith("0x"):
                inst[int(fields[0].strip(":"), 16)] = (
                    fields[5],
                    fields[6] if len(fields) > 6 else "",
                )
        end = a + dict(parts)[a]
        assert set(inst) == set(range(a, end, 4))
        put(a, read(a, end - a))
        if patched and a == 0x22496A1F0:
            assert u.mem_read(policy.SITE, len(replacement)) == policy.ORIGINAL
            put(policy.SITE, replacement)
            inst.update(labels)
        wr(UC_ARM64_REG_SP, 0x621000)
        wr(UC_ARM64_REG_LR, 0)
        wr(x, OBJ)
        wr(x + 2, v)
        try:
            u.emu_start(a, end, count=3000)
        except Exception:
            print("Geometry simulation stopped at unexpected instruction")
            raise
        assert done
        return r(x)

    put(OBJ + 0xC8, pack("<Q", 3 if tablet else 1))
    # Simulate _calculateSupportedTypesForSplashBoard. For the minimal
    # case leave only the original family bits. This is not a real app.
    if modern:
        call(0x2253D54A8)
    bypass = call(0x224969FF4)  # _bypassesClassicMode
    assert bypass == int(system)
    typ = call(0x224BAE868)  # _supportedTypeForClassicModeNone
    m = call(0x22496A1F0)  # _classicModeFromSupportedTypes
    close = call(
        0x224BAD444
    )  # isClassicAppScaledWithAspectRatioCloseEnoughToBeTreatedAsFullScreen
    if m:
        call(0x224BAF438, v=m)  # _defaultLaunchingSizeForClassicMode:
        dims = tuple(int(dbl(r(y + i))) for i in range(2))
    else:
        dims = (w, h)  # Mode 0 uses the display configuration bounds.
    return typ, m, dims, close, len(fallback_hits)


# These regression expectations record the first observed replay. They
# are not independent evidence of the actual configuration on any tablet.
cases = [
    ("OPD / universal", (840, 1260), {}, 19, (834, 1194)),
    ("system", (840, 1260), {"system": True}, 0, (840, 1260)),
    ("phone only", (840, 1260), {"tablet": False}, 3, (375, 667)),
    ("family bits only", (840, 1260), {"modern": False}, 14, (768, 1024)),
    ("Medusa false", (840, 1260), {"medusa": False}, 19, (834, 1194)),
    ("home type 1", (840, 1260), {"gestures": False}, 15, (834, 1112)),
]
for size in [(834, 1194), (834, 1210), (820, 1180), (1032, 1376), (1024, 1366)]:
    cases.append(("standard", size, {}, 0, size))


def verify(label, size, options, expected=None, canvas=None):
    before = run(*size, **options)
    if expected is not None:
        assert before[1:3] == (expected, canvas)
    after = run(*size, **options, patched=True)
    restored = run(*size, **options)
    assert before == restored
    validate(before, after, size, options.get("bundle", BILI))
    print(
        f"{label:19} {str(size):14} {before[1]:2} -> {after[1]:2} -> {restored[1]:2} | {after[2]}"
    )


def validate(before, after, size, identifier):
    assert before[4] == after[4] <= 1 and before[0] == after[0]
    if before[4] and identifier:
        assert before[1] == 19 and after[1:3] == (0, size), (before, after)
    else:
        assert before == after, (before, after)


for item in cases:
    verify(*item)
verify("other provider", (840, 1260), dict(context=False))
count = 0
for size in [
    (840, 1260),
    (834, 1194),
    (834, 1210),
    (820, 1180),
    (1032, 1376),
    (1024, 1366),
    (744, 1133),
    (768, 1024),
    (810, 1080),
    (834, 1112),
    (970, 1389),
    (1192, 1590),
    (1200, 1600),
    (841, 1261),
    (818, 1179),
    (1024, 1300),
]:
    for profile in [
        {},
        {"tablet": False},
        {"modern": False},
        {"system": True},
        {"gestures": False},
        {"medusa": False},
    ]:
        for context in (True, False):
            ref = run(*size, **profile, context=context)
            for name in [None, GAME, GAME + ".extra", BILI]:
                alt = run(*size, **profile, context=context, bundle=name, patched=True)
                validate(ref, alt, size, name)
                count += 1

# Synthetic universal iPad profiles. This does not run either app binary.
for context in (True, False):
    for bid in (GAME, BILI, None, GAME + ".lite", "example.other"):
        before = run(840, 1260, bundle=bid, context=context)
        after = run(840, 1260, bundle=bid, context=context, patched=True)
        assert before[1:3] == (19, (834, 1194))
        assert after[1:3] == ((0, (840, 1260)) if bid else (19, (834, 1194)))
        assert run(840, 1260, bundle=bid, context=context) == before
print("PASS", count, "profile and identity checks plus 10 ordinary launch probes")


def prediction(identifier):
    size = run(840, 1260, bundle=identifier, patched=True)[2]
    return f"{size[0]}x{size[1]}"


print(
    f"Ordinary launch prediction: Bilibili {prediction(BILI)}, game {prediction(GAME)}, nil identifier {prediction(None)}"
)
