// SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
// OPDUpdate — loopback-only client for opd-debugd on http://127.0.0.1:2727.
// Only two safe routes are ever exposed: GET /v1/hwinfo and POST /v1/power {"mode":"android"}.
#import <Foundation/Foundation.h>
#import "OPDHwInfo.h"

NS_ASSUME_NONNULL_BEGIN

@interface OPDDebugdClient : NSObject
+ (instancetype)sharedClient;

/// Client header that last succeeded ("org.unixnu.opdupdate" or legacy "org.unixnu.opdcontrol").
@property (nonatomic, copy, readonly, nullable) NSString *acceptedClientHeader;

/// Fetches GET /v1/hwinfo. Tries X-OPD-Client: org.unixnu.opdupdate first, then retries once
/// with the legacy org.unixnu.opdcontrol on HTTP 401, caching the accepted header.
/// Completion is delivered on the main queue.
- (void)fetchHwInfoWithCompletion:(void (^)(OPDHwSnapshot * _Nullable snapshot, NSString * _Nullable errorMessage))completion;

/// POST /v1/power with {"mode":"android"}, X-OPD-Client + X-OPD-Confirm: 1.
/// Callers MUST gate this behind OPDShouldInvokePower(); this class never decides to reboot.
/// Completion is delivered on the main queue.
- (void)powerAndroidWithCompletion:(void (^)(BOOL ok, BOOL alreadyScheduled, NSString * _Nullable message))completion;
@end

NS_ASSUME_NONNULL_END
