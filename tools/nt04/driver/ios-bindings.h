// iPhoneOS 27.3 exports the IOKit C functions but omits the IOKitLib header.
// These prototypes follow IOKitLib.h and IOReturn.h. No non-system implementation.
#pragma once
#include <mach/mach.h>
#include <mach/vm_map.h>
#include <TargetConditionals.h>
#if !TARGET_OS_IOS || TARGET_OS_SIMULATOR || !defined(__arm64e__)
#error iPadOS arm64e device only
#endif

#if __has_include(<IOKit/IOKitLib.h>)
#include <IOKit/IOKitLib.h>
#else
using io_object_t = mach_port_t;
using io_connect_t = io_object_t;
using io_service_t = io_object_t;
using IOReturn = kern_return_t;
static constexpr IOReturn kIOReturnSuccess = KERN_SUCCESS;
static constexpr IOReturn kIOReturnError = static_cast<IOReturn>(0xe00002bcu);
static constexpr IOReturn kIOReturnNoMemory = static_cast<IOReturn>(0xe00002bdu);
static constexpr IOReturn kIOReturnNotReady = static_cast<IOReturn>(0xe00002d8u);
static constexpr IOReturn kIOReturnNotFound = static_cast<IOReturn>(0xe00002f0u);
static constexpr unsigned kIOMapWriteCombineCache = 4u << 8;
extern "C" {
kern_return_t IOObjectRelease(io_object_t);
kern_return_t IOObjectRetain(io_object_t);
kern_return_t IORegistryEntryGetRegistryEntryID(io_object_t, uint64_t *);
kern_return_t IOServiceClose(io_connect_t);
kern_return_t IOServiceOpen(io_service_t, task_port_t, uint32_t, io_connect_t *);
kern_return_t IOConnectCallScalarMethod(mach_port_t, uint32_t, const uint64_t *, uint32_t, uint64_t *, uint32_t *);
}
#endif
// iOS exposes vm_region_recurse_64, not mach/mach_vm.h. Use distinct storage
// for vm_* types even when their width is the same as the mach_vm_* types.
static inline kern_return_t opd_region_recurse(vm_map_read_t map, mach_vm_address_t *base,
        mach_vm_size_t *length, natural_t *level, vm_region_recurse_info_t region,
        mach_msg_type_number_t *count) {
    vm_address_t a = *base;
    vm_size_t size = *length;
    static_assert(sizeof(a) == sizeof(*base) && sizeof(size) == sizeof(*length));
    const auto result = vm_region_recurse_64(map, &a, &size, level, region, count);
    if (result == KERN_SUCCESS) {
        *base = a;
        *length = size;
    }
    return result;
}
// Values from SDK MTLCommandEncoder.h and MTLPixelFormat.h. The original
// encoder implements its own barrier. D24S8 still fails its A829 guard.
static constexpr auto kOpdScopeRT = static_cast<MTLBarrierScope>(1u << 2);
static constexpr auto kOpdD24S8 = static_cast<MTLPixelFormat>(255);
