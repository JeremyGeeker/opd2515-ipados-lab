// SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
// Generated includes are excerpts of the candidate drivers. All I/O below is simulated.
#include <cassert>
#include <cstdio>
#include <cstdlib>
#include <cstdint>
#include <cstdarg>
#include <cstring>
#include "Opd2515PowerProto.h"
using namespace opd2515_power;
struct IOLock {bool locked;};
struct {volatile uint32_t thermGovOn; volatile uint8_t pressure; ThermalShutdownTracker shutdown;} gGov;
volatile uint32_t gRunning, gMicRunning, native_legacy_swap_accepted_count;
#include "audio_io.inc"
#include "audio_state.inc"
static IOLock m;
static bool lpm, blank, paced, wakeInLock, micInLock, ufs, probe, fail, sawDiag;
static unsigned votes, ops;
static char report[320];
static void sm8845_usbcon_printf(const char *,...) __attribute__((format(printf,1,2)));
static void sm8845_usbcon_printf(const char *fmt,...) {
    if (!std::strstr(fmt,"panel_audio")) return;
    va_list args;
    va_start(args,fmt);
    const auto n = std::vsnprintf(report,sizeof(report),fmt,args);
    va_end(args);
    assert(n>0 && n<int(sizeof(report)));
    sawDiag=true;
}
static void IOLockLock(IOLock *p) {
    assert(p==&m && !p->locked);
    p->locked=true;
    if (wakeInLock) lpm=false;
    if (micInLock) __atomic_store_n(&gMicRunning,1u,__ATOMIC_RELEASE);
}
static void IOLockUnlock(IOLock *p) {
    assert(p==&m && p->locked && gDdr.downshifting==0u);
    p->locked=false;
}
static bool opd2515_lpm_is_sleeping() { return lpm; }
[[maybe_unused]] static bool opd2515_buttons_is_screen_off() { return blank; }
[[maybe_unused]] static bool opd2515_buttons_is_sleep_paced() { return paced; }
static unsigned sm8845_ufs_get_inflight(){ return ufs; }
static unsigned sm8845_ufs_get_io_ops(){ return ops; }
static bool ddrEnsureProbed(){ return probe; }
static constexpr DdrCpuAutoConfig kConfig{};
static int vote(bool dropDdr, bool dropAcv) {
    assert(gDdr.downshifting && m.locked);
    ++votes;
    if(fail) return -1;
    if(dropDdr) gDdr.curKbps=kConfig.lowKbps;
    if(dropAcv) gDdr.acvCurMask=0u;
    return 0;
}
static int ddrVoteBatchLocked(unsigned a,unsigned b,bool,bool,unsigned mask,bool) {
    assert(a==kConfig.lowKbps && b==a && mask==0u);
    return vote(true,true);
}
static int ddrVotePairKbpsLocked(unsigned a,unsigned b,bool,bool) {
    assert(a==kConfig.lowKbps && b==a);
    return vote(true,false);
}
static int ddrVoteAcvLocked(unsigned mask,bool) {
    assert(mask==0u);
    return vote(false,true);
}
#include "audio_diag.inc"
#include "audio_gov.inc"
static void tick(){
    govTickDdrAuto(0,0,0,false,false);
    assert(!m.locked && !gDdr.downshifting);
}
static void begin(unsigned mask) {
    blank=lpm=false;
    tick();
    gDdr.autoOn=1; native_legacy_swap_accepted_count=1;
    gDdr.voteLock=&m;
    gDdr.curKbps=kConfig.uiKbps; gDdr.acvAddr=1;gDdr.acvCurMask=kConfig.acvPerfMask;
    gDdr.autoSt={2,0,0}; gDdr.state=2;
    lpm=blank=probe=true;
    gDdr.lastUfsOps=ops=votes=0;
    gGov.thermGovOn=1; gGov.pressure=0;
    gGov.shutdown.latchedReason=0;
    wakeInLock=micInLock=sawDiag=fail=paced=ufs=false;
    __atomic_store_n(&gRunning,mask&1u,__ATOMIC_RELEASE);
    __atomic_store_n(&gMicRunning,(mask>>1u)&1u,__ATOMIC_RELEASE);
}
int main(){
    begin(2); tick(); dumpDdrStatus();
#if defined(BASELINE)
    const bool early=votes==1u;
    begin(0); wakeInLock=true; tick();
    std::printf("baseline active mic dropped=%d, stale after wake dropped=%d\n",early,votes==1u);
    return early && votes==1u ? 31 : 1;
#elif defined(XNU_TARGET_OS_OSX) && XNU_TARGET_OS_OSX
    assert(votes==1u && !sawDiag);
    assert(opd2515_audio_panel_io()==-1);
    std::puts("macOS control preserved, no panel audio telemetry");
#else
    assert(!votes && !gDdr.sleepSt.sleepDone && sawDiag);
    assert(std::strstr(report, "off=1 on=0 off_io=2 on_io=0 held=1 stale=0"));
    lpm=false; tick(); tick(); dumpDdrStatus();
    assert(std::strstr(report, "off=1 on=1 off_io=2 on_io=2 held=1 stale=0"));
    for(unsigned mask=0;mask<4;++mask){
        begin(mask); assert(static_cast<unsigned>(opd2515_audio_panel_io())==mask);
        for(unsigned n=0;n<12;++n) {
            tick();
            assert(votes==(!mask?1u:0u));
            assert(gDdr.sleepSt.sleepDone==!mask);
        }
        tick(); assert(votes==1u && gDdr.sleepSt.sleepDone); tick(); assert(votes==1u);
        begin(mask); paced=true; tick(); assert(votes==1u);
        begin(mask); gGov.thermGovOn=0; tick(); assert(votes==1u);
        begin(mask); gGov.shutdown.latchedReason=1; tick(); assert(votes==1u);
        for(unsigned p=1;p<=3;++p) {
            begin(mask); gGov.pressure=p; tick(); assert(votes==1u);
        }
        begin(mask); blank=false; tick(); assert(votes==1u);
        begin(mask); wakeInLock=true; tick();
        assert(!votes && !gDdr.sleepSt.sleepDone); dumpDdrStatus();
        assert(gPanelAudio.stale==mask+1u);
        begin(mask); blank=lpm=false; tick(); assert(!votes);
        begin(mask); probe=false; tick(); assert(!votes);
        begin(mask); gDdr.voteLock=nullptr; tick(); assert(!votes);
        begin(mask); native_legacy_swap_accepted_count=0; tick(); assert(!votes);
        begin(mask); gDdr.autoOn=0; tick(); assert(!votes);
    }
    begin(0); micInLock=true; tick(); assert(!votes);
    micInLock=false; gMicRunning=0; tick(); assert(votes==1u);
    begin(3); gDdr.autoSt.state=0; gDdr.curKbps=kConfig.lowKbps;
    tick(); assert(!votes); paced=true; tick(); assert(votes==1u && !gDdr.acvCurMask);
    begin(1); gDdr.acvCurMask=0; tick(); assert(!votes);
    gRunning=0; fail=true; tick(); assert(votes==1u && !gDdr.sleepSt.sleepDone);
    fail=false; tick(); assert(votes==2u && gDdr.sleepSt.sleepDone);
    begin(3); ufs=true; tick(); assert(!votes && !gPanelAudio.heldThisOff);
    ufs=false; ++ops; tick(); assert(!votes && !gPanelAudio.heldThisOff);
    tick(); assert(!votes && gPanelAudio.heldThisOff==1u);
    begin(3); tick(); assert(!votes); paced=true; tick(); assert(votes==1u);
    begin(3); gDdr.autoSt.state=0; gDdr.curKbps=kConfig.lowKbps; gDdr.acvCurMask=0;
    tick(); assert(!votes && gDdr.sleepSt.sleepDone && !gPanelAudio.heldThisOff);
    std::puts("iPadOS guard / counters / release / retry / pressure / stale wake tests PASS");
#endif
}
