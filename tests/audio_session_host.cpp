// SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
// IOAudio mock and synthetic samples only. No physical microphone access.
#include "audio_control.inc"
#include <cstdarg>
#include <cstring>

static char line[120];

static void __attribute__((format(printf, 1, 2))) inspect_printf(const char *fmt, ...) {
    va_list args;
    va_start(args, fmt);
    int n = vsnprintf(line, sizeof(line), fmt, args);
    va_end(args);
    assert(n > 0 && n < static_cast<int>(sizeof(line)));
}

int main() {
    samples();
    control();
    Opd2515AudioDevice device;
    auto *gMicDev = &device;
    auto &volWant = device.volWant;
    auto &volRaw = device.volRaw;
    constexpr uint32_t kPeriodFrames = 256, kMicChannels = 1;
    auto channels = [] { return 1u; };
    int16_t at[kPeriodFrames] = {};
    opd2515_micgain::Ramp micRamp;
    auto boot = [&](bool running) {
        opd2515_micgain::start(micRamp, volWant);
#include "audio_session.inc"
    };
    auto stop = [] {
#include "audio_stop.inc"
    };
    auto process = [&] {
#include "audio_period.inc"
    };
    unsigned checks = 0;
    auto check = [&](unsigned nonzero, unsigned muted, unsigned unmuted, unsigned now, unsigned initial) {
#include "audio_flags.inc"
        char expected[120];
        snprintf(expected, sizeof(expected),
                 "[audio] micFlags: postNZ=%u wroteZero=%u wroteNZ=%u zeroNow=%u zeroAtStart=%u\r\n",
                 nonzero, muted, unmuted, now, initial);
        assert(!strcmp(expected, line));
        ++checks;
    };
    auto set = [&](uint32_t value) {
        assert(device.setControl(4, value, nullptr) == kIOReturnSuccess);
        assert(volRaw == value && volWant == value);
    };

    check(0, 0, 0, 0, 0);
    set(0);
    check(0, 0, 0, 1, 0);
    boot(true);
    check(0, 0, 0, 1, 1);
    at[0] = 2500;
    process();
    assert(at[0] == 0);
    check(0, 0, 0, 1, 1);
    assert(device.setControl(4, 21, nullptr) == kIOReturnBadArgument);
    check(0, 0, 0, 1, 1);
    set(0);
    check(0, 1, 0, 1, 1);
    set(12);
    check(0, 1, 1, 0, 1);
    process();
    process();
    check(0, 1, 1, 0, 1);
    at[kPeriodFrames - 1] = -1;
    process();
    check(1, 1, 1, 0, 1);
    assert(at[kPeriodFrames - 1] == -1);
    set(0);
    for (int period = 0; period < 3; ++period) process();
    assert(at[kPeriodFrames - 1] == 0);
    check(1, 1, 1, 1, 1);
    stop();
    set(12);
    check(1, 1, 1, 0, 1);
    // A failed start must not overwrite the last successful session.
    boot(false);
    check(1, 1, 1, 0, 1);
    boot(true);
    check(0, 0, 0, 0, 0);
    set(12);
    check(0, 0, 1, 0, 0);
    at[0] = 15;
    process();
    check(1, 0, 1, 0, 0);
    stop();
    set(0);
    check(1, 0, 1, 1, 0);
    boot(true);
    check(0, 0, 0, 1, 1);
    stop();
    assert(checks == 17);
}
