// SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
// OPDUpdate — parsing for opd-debugd /v1/hwinfo (loopback only, read-only).
#import <Foundation/Foundation.h>

NS_ASSUME_NONNULL_BEGIN

/// Device block sent with POST /u/<token>/ack. Fields are informational for the Mac bridge.
@interface OPDDeviceAckInfo : NSObject
@property (nonatomic, copy) NSString *osVersion;
@property (nonatomic, copy) NSString *osBuild;
@property (nonatomic, copy) NSString *kernelBuildId;
@property (nonatomic, copy) NSString *boot;
@property (nonatomic, assign) BOOL powerAvailable;
@end

/// Fallback used for ack when /v1/hwinfo is unavailable (dry-run only in practice).
OPDDeviceAckInfo *OPDFallbackDeviceAckInfo(NSString * _Nullable osVersion);

/// Snapshot parsed from opd-debugd's GET /v1/hwinfo response.
@interface OPDHwSnapshot : NSObject
@property (nonatomic, copy) NSString *osVersion;
@property (nonatomic, copy) NSString *osBuild;
@property (nonatomic, copy) NSString *kernelBuildId;
@property (nonatomic, copy) NSString *boot;
@property (nonatomic, copy) NSString *slot;
@property (nonatomic, copy) NSString *releaseTag;
@property (nonatomic, copy) NSString *gitSha;
@property (nonatomic, assign) BOOL powerAvailable;
@property (nonatomic, assign) BOOL batteryValid;
@property (nonatomic, assign) NSInteger batterySocPct;
@property (nonatomic, assign) BOOL batteryCharging;
@property (nonatomic, assign) BOOL batteryUsbOnline;
@property (nonatomic, assign) BOOL batteryChargeLimitPaused;
@property (nonatomic, assign) double batteryTempC;
- (OPDDeviceAckInfo *)deviceAckInfoWithFallbackOSVersion:(NSString * _Nullable)fallbackOSVersion;
@end

OPDHwSnapshot * _Nullable OPDParseHwInfoJSON(NSDictionary * _Nullable json, NSError * _Nullable * _Nullable error);

NS_ASSUME_NONNULL_END
