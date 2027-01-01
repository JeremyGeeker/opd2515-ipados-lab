// SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
// Exercise the production completion accounting and WPSS stop/restart bodies.
// Hardware callbacks are simulated. A synchronous completion forces the race.
#include <cassert>
#include <cstdint>
#include <cstring>
#include <mutex>
#include <string>
#include "Opd2515Rproc.h"
#include "Opd2515RprocProto.h"

constexpr unsigned kAudioSlots = 24;
#ifndef BASELINE
constexpr unsigned kAudioInFlight = 4;
#endif
struct {
    uint32_t inFlight;
    uint8_t slotBusy[kAudioSlots];
} gAud{};
static int gGprChan;

static void complete(unsigned slot) {
#include "audio_complete.inc"
}

enum class Response { pending, refused, immediate };
static Response response;
static int opd2515_glink_send(int, int slot, int) {
    if (response == Response::refused) return -1;
    if (response == Response::immediate) complete(slot);
    return 0;
}

static bool submit(unsigned slot, int pktLen = 42) {
    const int pkt = slot;
    do {
#include "audio_submit.inc"
        return true;
    } while (false);
    return false;
}

#ifndef BASELINE
#include "audio_watch.inc"
static std::string trace;
static std::mutex client;
static auto *gClientLock = &client;
static void IOLockLock(std::mutex *m) { m->lock(); }
static void IOLockUnlock(std::mutex *m) { m->unlock(); }
static void sm8845_usbcon_printf(const char *, ...) {}

struct P2p { int out; };
struct EdgeState {
    bool glinkStarted, handedOver, booting, sawResetClear, brokenLogged;
    uint32_t slaveBits;
    P2p p2p;
    int stopEntry, glink;
};
struct OpdGlinkHandle { void *glink; uint32_t count, head; };
static EdgeState gEdges[3];
static OpdGlinkHandle channel{}, *gWpssIpcrtrChan = &channel;
static int gWpssWlanEntry, gWpssSocWakeEntry, gWpssEpPsEntry;
static uint32_t gWpssSocWakeSeq, gWpssEpPsSeq, gWpssInWlanLast, gWpssInSocWakeLast, gWpssBigTxLen;
static bool gWpssIpcrtrUp, gWpssHelloSent, gWpssForceColdBoot;
static uint32_t gWpssWlfwNode, gWpssWlfwPort, gWpssWlfwInst, gWpssRestartFailed, gWpssRestartDoneSeq;
static opd2515_rproc::QrtrResumeQueue gWpssResumeQ{};
struct ScmResult { int64_t x0; uint64_t x1; };
static ScmResult status{};
constexpr int kPasWpss = 6, QCOM_SCM_PAS_SHUTDOWN = 11, QcomQmpOpen = 1;
static int gQmp;
static void notifyAdspSsctl(const char *peer, uint32_t event, uint32_t mode) {
    assert(!strcmp(peer, "wpss") && mode == 0 && (event == 2 || event == 3));
    trace += event == 2 ? "before " : "after ";
}
static void notifyAdspGlinkSsr(const char *peer) {
    assert(!strcmp(peer, "wpss"));
    trace += "notify ";
}
static void resetEdgeGlinkSmem(EdgeState &e) {
    assert(!e.glinkStarted && &e == &gEdges[OPD_EDGE_WPSS]);
    trace += "clear ";
}
static bool qcom_smp2p_update(P2p *, int, uint32_t, uint32_t) { trace += "stop "; return true; }
static void kickEdgeSmp2p(EdgeState &) { trace += "kick "; }
static void serviceEdgeSmp2p(EdgeState &e) { e.slaveBits |= 8u; }
static int qcom_scm_args(int, int, int, int) { return 0; }
static ScmResult callScm(int op, int, int id, int, int) {
    assert(op == QCOM_SCM_PAS_SHUTDOWN && id == kPasWpss);
    trace += "pas ";
    return status;
}
static void qcom_qmp_send(int *, const char *) { trace += "off "; }
static int qcom_qmp_step(int *) { return QcomQmpOpen; }
static void qcom_qmp_abandon(int *) { assert(false); }
template <class F> bool waitUntil(uint32_t ms, F check) {
    if (ms == 250) { trace += "delay "; return false; }
    return check();
}
static void voteWpssRails(int, int) { trace += "rails "; }
static void runWpssBringup() { assert(gWpssForceColdBoot); trace += "up"; }
#include "audio_restart.inc"

static void verifyRecovery() {
    auto &w = gEdges[OPD_EDGE_WPSS];
    auto reset = [&](uint32_t bits) {
        trace.clear();
        w = {};
        w.glinkStarted = true;
        w.slaveBits = bits;
        w.p2p.out = 1;
        gWpssForceColdBoot = false;
        gWpssRestartFailed = gWpssRestartDoneSeq = 0;
    };
    for (auto bits : {0u, 1u, 8u, 0x107u, 0x10eu}) {
        reset(bits);
        runWpssRestart();
        std::string before = bits ? "before " : "before stop kick ";
        assert(trace == before + "pas clear notify after off rails delay up");
        assert(gWpssRestartDoneSeq == 1 && !gWpssRestartFailed);
    }
    for (auto failure : {ScmResult{-1, 0}, ScmResult{0, 2}}) {
        status = failure;
        reset(1u);
        runWpssRestart();
        assert(trace == "before pas " && gWpssRestartFailed && !gWpssForceColdBoot && w.glinkStarted);
    }
    assert(gAudioWatch.wpssStops == 7);
}
#endif

int main() {
    response = Response::refused;
    assert(!submit(0) && !gAud.inFlight && !gAud.slotBusy[0]);
    response = Response::pending;
    assert(!submit(0, 0));
    assert(submit(3) && gAud.inFlight == 1);
    complete(3);
    assert(!gAud.inFlight);
    response = Response::immediate;
    assert(submit(2));
    if (gAud.inFlight || gAud.slotBusy[2]) return 2;
#ifndef BASELINE
    for (unsigned i = 0; i < 1024; ++i) assert(submit(i % 8) && !gAud.inFlight);
    AudioWatch w{};
    assert(!checkReturnQueue(w, false, true, 4, 1, 120, false));
    assert(checkReturnQueue(w, false, true, 4, 1, 121, false));
    assert(!checkReturnQueue(w, false, true, 4, 1, 370, false));
    assert(checkReturnQueue(w, false, true, 4, 1, 371, false));
    assert(!checkReturnQueue(w, false, true, 3, 1, 900, false));
    assert(!checkReturnQueue(w, true, true, 1, 90, 93, false));
    assert(checkReturnQueue(w, false, true, 1, 90, 94, false) && w.wake == 1);
    assert(!checkReturnQueue(w, false, true, 1, 90, 95, false));
    assert(!checkReturnQueue(w, true, true, 1, 90, 96, false));
    assert(!checkReturnQueue(w, false, true, 1, 90, 97, true) && w.wake == 2);
    assert(!checkReturnQueue(w, true, false, 4, 1, 1000, false));
    assert(!checkReturnQueue(w, false, false, 4, 1, 1001, false));
    verifyRecovery();
#endif
}
