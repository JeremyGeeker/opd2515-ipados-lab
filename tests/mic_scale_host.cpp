// SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
// Host-only synthetic samples. No real capture, kernel client or device.
#include "tests/fixture.inc"
#define OPD2515_AUDIO_HOST_TEST 1
#include "Opd2515AudioDevice.cpp"
#include "Opd2515MicSource.h"

using OSDictionary=Dict;
using OSNumber=Num;
using OSArray=Arr;
struct OSString : Obj {
    static OSString *withCString(const char *) { return new OSString; }
};
template <typename T> void OSSafeReleaseNULL(T *&x) { if (x) x->release(); x=nullptr; }
static Bool *kOSBooleanFalse, *kOSBooleanTrue;
using IOReturn=int;
constexpr int kIOReturnSuccess=0, kIOReturnBadArgument=-1;
constexpr uint32_t kRate=48000;
static void IOLockLock(int) {}
static void IOLockUnlock(int) {}
static void sm8845_usbcon_printf(const char *,...) { std::abort(); }
static Dict *makeControl(bool, uint32_t) { std::abort(); } // never output
struct Opd2515AudioDevice {
    int lock=0;
    bool isInput=true, volMute=false;
    volatile uint32_t volWant=12;
    uint32_t volRaw=12;
    opd2515_audio::MicSelectorState micSel=opd2515_audio::makeDefaultMicSelectorState();
    unsigned publishes=0;
    void publish(Opd2515AudioDevice *) { ++publishes; }
    OSArray *controls();
    IOReturn setControl(uint32_t, uint64_t, uint32_t *);
};
// Real controls(), makeMicControls(), setControl(), fixed64(), setNumber(), setString().
#include "device.inc"

static double db32(uint64_t raw) {
    int64_t signedBits;
    std::memcpy(&signedBits, &raw, sizeof(raw));
    return static_cast<double>(signedBits)/4294967296.0;
}

int main() {
    // Original suites, including failure injection and the 10 ms mute ramp.
    samples();
    control();
    assert(alive==0);
    made=failAt=0;
    kOSBooleanTrue = new Bool;
    kOSBooleanFalse = new Bool;
    Opd2515AudioDevice dev;
    double startDb=0, dbStep=0;
    for (uint32_t step=0;step<=20;++step) {
        uint32_t returned=55;
        assert(dev.setControl(4,step,&returned)==kIOReturnSuccess);
        assert(dev.volWant==step && dev.volRaw==step && returned==step);
        auto *list=dev.controls();
        assert(list && list->v.size()==2);
        const auto *source=dynamic_cast<Dict *>(list->v.front());
        const auto *c=dynamic_cast<Dict *>(list->v.back());
        assert(source && source->number("class")==0x64737263u);
#if defined(XNU_TARGET_OS_OSX) && XNU_TARGET_OS_OSX
        assert(source->number("control ID")==3 && source->number("value")==0x696d6963);
#else
        assert(source->number("control ID")==2 && source->m.at("multi-selector")==kOSBooleanTrue);
        const auto *sel=dynamic_cast<Arr *>(source->m.at("value"));
        assert(sel && sel->v.size()==1 && dynamic_cast<Num *>(sel->v.at(0))->v==0x696d6963);
#endif
        assert(c && c->number("control ID")==4 && c->number("value")==step);
        assert(c->number("minimum value")==0 && c->number("maximum value")==20);
        assert(c->m.at("read only")==kOSBooleanFalse);
        const auto *map=dynamic_cast<Arr *>(c->m.at("range map"));
        assert(map && map->v.size()==1);
        const auto *range=dynamic_cast<Dict *>(map->v.front());
        assert(range && range->number("integer steps")==20 && range->number("start int value")==0);
        const double from=db32(range->number("start db value",64));
        const double delta=db32(range->number("db per step",64));
        if (step==0) {startDb=from; dbStep=delta;}
        assert(startDb==from && dbStep==delta && delta==1.5);
        list->release();

        // Reference values follow the fixed +18 dB analog stage and the 1.5 dB ladder.
        // Step zero is a special mute endpoint. No step gets rewritten by the driver.
        int16_t frame[]={1000,-1000};
        Ramp ramp;
        start(ramp,dev.volWant);
        apply(ramp,dev.volWant,frame,2,1);
        if (step==0) assert(frame[0]==0 && frame[1]==0);
        else {
            const double g=std::pow(10.0,(1.5*step-18.0)/20.0);
            assert(std::abs(frame[0]-1000*g)<1.0 && std::abs(frame[1]+1000*g)<1.0);
        }
    }
    assert(dev.setControl(4,21,nullptr)==kIOReturnBadArgument && dev.volRaw==20);
    assert(dev.setControl(4,UINT64_MAX,nullptr)==kIOReturnBadArgument && dev.volWant==20);
    assert(dev.publishes==21);
    kOSBooleanFalse->release(); kOSBooleanTrue->release();
    assert(alive==0);
    const double unityStep=-startDb/dbStep;
    std::printf("21 raw steps and mute OK, range=%g..%g dB, zero_dB_step=%g\n",
                startDb, startDb+20.0*dbStep, unityStep);
#if defined(XNU_TARGET_OS_OSX) && XNU_TARGET_OS_OSX
    assert(startDb==0.0 && unityStep==0.0);
#else
    if (unityStep!=12.0 || startDb!=-18.0 || startDb+20.0*dbStep!=12.0) {
        std::puts("FAIL iPadOS metadata: unity requires raw step 12");
        return 2;
    }
#endif
    return 0;
}
