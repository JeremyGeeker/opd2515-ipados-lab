// SPDX-License-Identifier: BSD-2-Clause-Patent
// ACM request layouts from UniXNU-amethyst b3e156b (see UPSTREAM.md).
#define __STDC_WANT_LIB_EXT1__ 1
// Fixture for tests/check_passcode.py. Never opens the host key store.
#include <cassert>
#include <cerrno>
#include <cstdio>
#include <cstring>
#include <cstdlib>
#include <fcntl.h>
#include <unistd.h>
#include <sys/stat.h>
#include <sys/uio.h>
#include <sys/types.h>
#include <thread>
#include <mutex>
#include <atomic>
#include <ctime>
#include <chrono>
#include <string>
#include <IOKit/IOService.h>
#include <IOKit/IOUserClient.h>
// Drive the same OPD2515 and iOS code, including vnode checks, on a temporary host file.
#define KERNEL 1
#define OPD2515_AKS 1
#define IOMallocType(T) static_cast<T *>(calloc(1, sizeof(T)))
#define IOFreeType(p, T) free(p)
#define IOMallocData(s) malloc(s)
#define IOMallocZeroData(s) calloc(1, s)
#define IOFreeData(ptr, s) free(ptr)
#define IOLog(...) printf(__VA_ARGS__)
#define IOLock std::mutex
#define IOLockAlloc() new std::mutex
#define IOLockFree(p) delete p
#define IOLockLock(p) (p)->lock()
#define IOLockUnlock(p) (p)->unlock()
using clock_sec_t = uint64_t;
using clock_nsec_t = uint64_t;
using user_addr_t = uint64_t;
using vnode_t = int *;
using vfs_context_t = void *;
static int fakeDevice = 17;
static std::atomic<int> reads;
struct vnode_attr {
    unsigned va_uid, va_mode;
    uint64_t va_nlink, va_data_size;
};
#define VATTR_INIT(a) memset(a, 0, sizeof(*a))
#define VATTR_WANTED(a, b)
#define VATTR_IS_SUPPORTED(a, b) true
#define NODEV ((dev_t) - 1)
#define VREG 1
#define MNT_WAIT 1
#define VNODE_LOOKUP_NOFOLLOW_ANY O_NOFOLLOW
#define UIO_READ 0
#define UIO_WRITE 1
#define IO_UNIT 1
#define UIO_SYSSPACE 1
#define vfs_context_kernel() nullptr
#define vfs_context_ucred(ctx) nullptr
#define vfs_context_proc(ctx) nullptr
#define vnode_mount(vp) (vp)
#define vnode_specrdev(d) fakeDevice
#define vfs_devvp(m) (&fakeDevice)
#define vnode_put(d) ((void)0)
#define vnode_vtype(v) VREG
#define VNOP_FSYNC(vp, m, ctx) (fsync(*vp) ? errno : 0)
#define VNOP_IOCTL(vp, cmd, p, f, ctx) ENOTSUP
#define PE_parse_boot_argn(a, b, c) false
#define read_random(p, n) arc4random_buf(p, n)
void clock_get_system_nanotime(uint64_t *s, uint64_t *ns) {
    *s = time(nullptr);
    *ns = 0;
}
int copyin(uint64_t p, void *dst, size_t s) {
    memcpy(dst, (const void *)p, s);
    return 0;
}
int vnode_getattr(vnode_t v, struct vnode_attr *a, void *) {
    struct stat st{};
    if (fstat(*v, &st))
        return errno;
    assert(st.st_uid == getuid());
    a->va_uid = 0;
    a->va_mode = st.st_mode;
    a->va_nlink = st.st_nlink;
    a->va_data_size = st.st_size;
    return 0;
}
int vnode_open(const char *path, int flags, int mode, int options, vnode_t *vp, void *) {
    const bool directory = flags & O_DIRECTORY;
    assert(!strcmp(path, directory ? "/private/var" : "/private/var/.unixnu-aks-keybag-v1"));
    if (!(flags & FWRITE) && !directory)
        ++reads;
    int fd = open(directory ? "." : "fixture-bag",
                  ((flags & FWRITE) ? O_RDWR : O_RDONLY) |
                      (flags & (O_CREAT | O_EXCL | O_NONBLOCK | O_DIRECTORY)) | options,
                  mode);
    if (fd < 0)
        return errno;
    *vp = new int(fd);
    return 0;
}
int vnode_close(vnode_t v, int, void *) {
    int rv = close(*v);
    delete v;
    return rv ? errno : 0;
}
int vn_rdwr(int mode, vnode_t v, char *buf, int n, off_t off, int, int, void *, int *resid, void *) {
    ssize_t rc = mode == UIO_READ ? pread(*v, buf, n, off) : pwrite(*v, buf, n, off);
    if (rc < 0)
        return errno;
    *resid = n - rc;
    return 0;
}
uint64_t mach_absolute_time() {
    using namespace std::chrono;
    return duration_cast<nanoseconds>(steady_clock::now().time_since_epoch()).count();
}
void absolutetime_to_nanoseconds(uint64_t t, uint64_t *out) { *out = t; }
#include "acm/AcmStart.cpp"
#include "acm/AmethystAcm.cpp"
#include "Opd2515Keybag.h"
#include "NativeKeyStoreEvents.cpp"
extern "C" {
volatile dev_t native_owner_data_device = 17;
volatile int native_owner_data_stage = 0;
volatile int native_owner_data_status = 0;
volatile int native_owner_data_readonly = 0;
void native_keyevents_open_refused() {}
bool native_aks_state_enabled() {
    return true;
}
uint32_t native_aks_lock_state() {
    return 3;
}
static std::string events;
void native_aks_state_event(uint32_t message) {
    assert(message == kEventLockState || message == kEventFirstUnlock);
    events += message == kEventLockState ? 'L' : 'F';
}
void native_aks_call(uint32_t, int32_t) {}
void native_aks_opened() {}
size_t native_aks_device_id(uint8_t *out, size_t cap) {
    assert(cap >= 8);
    memset(out, 0x56, 8);
    return 8;
}
}
static void state(bool expected, bool lock) {
    bool has = false, locked = false;
    native_aks_query_keybag_state(&has, &locked, nullptr, nullptr);
    assert(expected == has && locked == lock);
}
// Synthetic inputs through the actual ACM user client and both board callback sets.
struct Context {
    uint8_t bytes[ACM_HANDLE] = {};
};

static Context context(IOUserClient *client, const char *sample = nullptr) {
    uint8_t create[8] = {1, 0, 0, 0, 0x24}, response[21] = {};
    IOExternalMethodArguments args{};
    args.structureInput = create;
    args.structureInputSize = sizeof create;
    args.structureOutput = response;
    args.structureOutputSize = sizeof response;
    assert(client->externalMethod(0, &args) == 0 && args.structureOutputSize == sizeof response);
    Context ctx;
    memcpy(ctx.bytes, response, sizeof ctx.bytes);
    if (sample) {
        uint8_t put[32 + 256] = {1, 0, 0, 0, 0x28};
        const size_t n = strlen(sample);
        assert(n <= 255);
        memcpy(put + 8, ctx.bytes, sizeof ctx.bytes);
        put[24] = 5;
        put[28] = static_cast<uint8_t>(n);
        memcpy(put + 32, sample, n);
        args = {};
        args.structureInput = put;
        args.structureInputSize = 32 + n;
        assert(client->externalMethod(0, &args) == 0);
    }
    return ctx;
}

static void exerciseAcm(IOUserClient *aks, IOUserClient *acm, bool enroll) {
    constexpr auto sample = "unit-test-only";
    const auto entered = context(acm, sample);
    uint64_t bag = 0, flags = 0;
    IOExternalMethodArguments query{&bag, 1, &flags, 1};
    assert(aks->externalMethod(7, &query) == 0 && (flags & kBagFromXart));
    if (enroll) {
        state(false, false);
        const auto empty = context(acm);
        const Context unknown{};
        uint64_t args[12] = {}, result = 1;
        args[3] = reinterpret_cast<uintptr_t>(empty.bytes);
        args[4] = sizeof empty.bytes;
        args[5] = reinterpret_cast<uintptr_t>(unknown.bytes);
        args[6] = sizeof unknown.bytes;
        args[11] = kChangeSecretAcm;
        IOExternalMethodArguments set{args, 12, &result, 1};
        assert(aks->externalMethod(15, &set) != 0 && events.empty());
        state(false, false);
        args[5] = reinterpret_cast<uintptr_t>(entered.bytes);
        set = {args, 12, &result, 1};
        assert(aks->externalMethod(15, &set) == 0 && result == 0 && events == "L");
        state(true, false);
        IOExternalMethodArguments lock{&bag, 1};
        assert(aks->externalMethod(8, &lock) == 0 && events == "LL");
        assert(aks->externalMethod(8, &lock) == 0 && events == "LL");
        state(true, true);
    } else {
        state(true, true);
        const auto wrong = context(acm, "different-test-input");
        uint64_t args[4] = {0, reinterpret_cast<uintptr_t>(wrong.bytes), sizeof wrong.bytes, 1};
        IOExternalMethodArguments unlock{args, 4};
        assert(aks->externalMethod(9, &unlock) == unixnu::aks_keybag::kStatusWrongPasscode && events == "L");
        state(true, true);
        args[1] = reinterpret_cast<uintptr_t>(entered.bytes);
        assert(aks->externalMethod(9, &unlock) == 0 && events == "LFL");
        state(true, false);
    }
}

int main(int argc, char **argv) {
    assert(argc == 2 && opd2515_aks::initialize());
    assert(opd2515_acm_start(nullptr));
    IOService *acmService = IOService::lastRegistered;
    auto releaseAcm = [acmService] {
        acmService->release();
        IOLockFree(acm_lock);
        IOFreeData(acm_store, sizeof(AcmStore));
    };
    assert(acmService && native_aks_acm_ready());
    auto *dev = static_cast<AppleKeyStore *>(native_keyevents_allocate());
    assert(dev->start(nullptr));
    IOUserClient *c = nullptr;
    assert(dev->newUserClient(nullptr, nullptr, 0, nullptr, &c) == kIOReturnNotReady && !c);
    native_owner_data_stage = 4;
    if (!strcmp(argv[1], "reject")) {
        assert(dev->newUserClient(nullptr, nullptr, 0, nullptr, &c) == kIOReturnNotReady && !c);
        dev->release();
        releaseAcm();
        delete opd2515_aks::loadLock;
        delete opd2515_aks::stateLock;
        return 0;
    }
    std::thread clients[8];
    for (auto &th : clients)
        th = std::thread([dev]() {
            IOUserClient *x = nullptr;
            assert(dev->newUserClient(nullptr, nullptr, 0, nullptr, &x) == 0 && x);
            x->release();
        });
    for (auto &th : clients)
        th.join();
    assert(dev->newUserClient(nullptr, nullptr, 0, nullptr, &c) == 0 && reads == 1);
    const uint8_t sample[] = "unit-test-only";
    if (!strncmp(argv[1], "acm-", 4)) {
        IOUserClient *acm = nullptr;
        assert(acmService->newUserClient(nullptr, nullptr, 0, nullptr, &acm) == 0 && acm);
        exerciseAcm(c, acm, !strcmp(argv[1], "acm-enroll"));
        acm->release();
    } else if (!strcmp(argv[1], "enroll")) {
        state(false, false);
        uint64_t input[12] = {}, result = 1;
        input[5] = reinterpret_cast<uintptr_t>(sample);
        input[6] = sizeof(sample) - 1;
        IOExternalMethodArguments set{input, 12, &result, 1};
        assert(c->externalMethod(15, &set) == 0 && result == 0);
        IOExternalMethodArguments epilogue{};
        assert(c->externalMethod(105, &epilogue) == 0);
        state(true, false);
        uint64_t keybag = 0;
        IOExternalMethodArguments lock{&keybag, 1};
        assert(c->externalMethod(8, &lock) == 0);
        state(true, true);
    } else {
        state(true, true);
        uint64_t input[4] = {0, reinterpret_cast<uintptr_t>(sample), sizeof(sample) - 1, 0};
        IOExternalMethodArguments unlock{input, 4};
        assert(c->externalMethod(9, &unlock) == 0);
        state(true, false);
    }
    c->release();
    dev->release();
    releaseAcm();
    delete opd2515_aks::stateLock;
    delete opd2515_aks::loadLock;
}
