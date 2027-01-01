// SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
// Include the actual driver callback, with host-side stand-ins for I/O and the
// brightness curve. We test the dispatch decision, not photometry or timing.
#include <cstdint>
#include <cstdio>
#include <cstdlib>

using thread_call_param_t = void *;
static uint32_t gWakeSeq, gWakeHostBlWritten, gBlSavedDbv, gBlTarget;
static int32_t gBlCurPct;
static bool asleep;
static unsigned dispatches;
static constexpr uint32_t kMaskBlSet = 1;
static bool opd2515_buttons_is_screen_off() { return asleep; }
static void sm8845_usbcon_printf(const char *, ...) {}
static void launchWorker(uint32_t mask) {
    if (mask != kMaskBlSet) std::abort();
    ++dispatches;
}
namespace opd2515_bl {
    constexpr unsigned kWakeBlFallbackMs = 500;
    static uint32_t clampPhysDbv(uint32_t v) { return v; }
    static uint32_t pctFromPhysDbv(uint32_t v) { return v == 1371 ? 55 : 0; }
}

#include "callback.inc"

static bool check(const char *name, uint32_t queued, uint32_t current,
                  bool host, bool off, bool expected) {
    gWakeSeq = current;
    gWakeHostBlWritten = host;
    gBlSavedDbv = 1371;
    gBlTarget = host ? 120 : 0;
    gBlCurPct = -1;
    asleep = off;
    dispatches = 0;
    // XNU calls func(allocation_parameter, per_call_parameter).
    wakeBlFallbackAsync(nullptr, reinterpret_cast<void *>(uintptr_t(queued)));
    const bool ok = dispatches == unsigned(expected)
        && gBlTarget == (expected ? 1371u : (host ? 120u : 0u))
        && gBlCurPct == (expected ? 55 : -1);
    std::printf("%s %s\n", ok ? "PASS" : "FAIL", name);
    return ok;
}

int main() {
    bool ok = check("missing-host-ramp", 2, 2, false, false, true);
    ok &= check("stale-wake", 2, 4, false, false, false);
    ok &= check("host-in-control", 4, 4, true, false, false);
    ok &= check("sleep-again", 4, 4, false, true, false);
    ok &= check("sequence-wrap", UINT32_MAX - 1, 0, false, false, false);
    return ok ? 0 : 1;
}
