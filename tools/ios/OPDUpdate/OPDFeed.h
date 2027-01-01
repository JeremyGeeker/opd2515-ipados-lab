// SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
// OPDUpdate — signed feed wrapper/payload, bridge URL normalization, ack/status models
// and the pure power-invocation safety policy from updater-bridge-protocol.md §3–§5, §11.
#import <Foundation/Foundation.h>
#import "OPDHwInfo.h"

NS_ASSUME_NONNULL_BEGIN

extern NSString *const OPDAppBundleIdentifier;       // org.unixnu.opdupdate
extern NSString *const OPDAppVersion;                // 0.1.6
extern NSString *const OPDAppBuild;                  // 1
extern NSString *const OPDFeedAlgorithm;             // ecdsa-p256-sha256-der
extern NSString *const OPDFeedKind;                  // opd2515-bridge-feed
extern NSString *const OPDDebugdClientHeaderNew;     // org.unixnu.opdupdate
extern NSString *const OPDDebugdClientHeaderLegacy;  // org.unixnu.opdcontrol

/// Bridge URL normalized to the canonical feed URL + origin used as the TOFU pin-store key.
@interface OPDBridgeEndpoint : NSObject
@property (nonatomic, copy, readonly) NSString *normalizedInput;
@property (nonatomic, copy, readonly) NSString *origin; // scheme://host:port
@property (nonatomic, copy, readonly) NSString *scheme;
@property (nonatomic, copy, readonly) NSString *host;
@property (nonatomic, assign, readonly) NSInteger port;
@property (nonatomic, copy, readonly) NSString *token;   // sensitive capability; never log
@property (nonatomic, strong, readonly) NSURL *feedURL;
@property (nonatomic, strong, readonly) NSURL *statusURL;
@property (nonatomic, strong, readonly) NSURL *ackURL;
+ (nullable instancetype)endpointFromInput:(nullable NSString *)input
                                     error:(NSError * _Nullable * _Nullable)error;
@end

@interface OPDFileEntry : NSObject
@property (nonatomic, copy) NSString *name;
@property (nonatomic, assign) unsigned long long bytes;
@property (nonatomic, copy) NSString *sha256;
@end

@interface OPDFeedApplyInfo : NSObject
@property (nonatomic, assign) BOOL requiresHost;
@property (nonatomic, copy) NSString *rebootMode;
@property (nonatomic, assign) NSInteger ackTimeoutS;
@property (nonatomic, copy) NSArray<NSString *> *instructions;
@end

/// Parsed, signature-verified payload (OPDFeedPayload inside the signed envelope).
@interface OPDFeedPayload : NSObject
@property (nonatomic, assign) NSInteger schema;
@property (nonatomic, copy) NSString *kind;
@property (nonatomic, copy) NSString *session;
@property (nonatomic, copy) NSString *feedId;
@property (nonatomic, copy) NSString *generatedAt;
@property (nonatomic, copy) NSString *releaseTag;
@property (nonatomic, copy) NSString *buildId;
@property (nonatomic, copy) NSString *targetSlot;
@property (nonatomic, copy) NSString *device;
@property (nonatomic, copy) NSString *bundleSha256;
@property (nonatomic, assign) unsigned long long bundleBytes;
@property (nonatomic, copy) NSArray<OPDFileEntry *> *files;
@property (nonatomic, assign) BOOL dryRun;
@property (nonatomic, strong) OPDFeedApplyInfo *apply;
@property (nonatomic, copy) NSArray<NSString *> *notes;
@property (nonatomic, copy) NSString *transportNote;
@end

/// Verified signed feed envelope.
@interface OPDFeedEnvelope : NSObject
@property (nonatomic, copy) NSData *rawPublicKey;
@property (nonatomic, copy) NSString *keyId;
@property (nonatomic, copy) NSString *fingerprint;
@property (nonatomic, copy) NSString *algorithm;
@property (nonatomic, strong) OPDFeedPayload *payload;
@end

/// Mirrors the sanitized `result` object of GET /status on success.
@interface OPDStatusResult : NSObject
@property (nonatomic, copy, nullable) NSString *p17AfterFullSha256;
@property (nonatomic, copy, nullable) NSString *backupSha256;
@property (nonatomic, assign) NSInteger coldVerifiedFiles; // -1 when absent
@property (nonatomic, copy, nullable) NSString *slot;
@property (nonatomic, copy) NSArray<OPDFileEntry *> *files;
@end

@interface OPDStatus : NSObject
@property (nonatomic, assign) BOOL ok;
@property (nonatomic, copy) NSString *feedId;
@property (nonatomic, copy) NSString *session;
@property (nonatomic, copy) NSString *phase;
@property (nonatomic, copy) NSString *message;
@property (nonatomic, copy) NSString *releaseTag;
@property (nonatomic, copy) NSString *buildId;
@property (nonatomic, copy) NSString *targetSlot;
@property (nonatomic, copy) NSString *bundleSha256;
@property (nonatomic, assign) unsigned long long bundleBytes;
@property (nonatomic, assign) BOOL dryRun;
@property (nonatomic, copy, nullable) NSString *acceptedAt;
@property (nonatomic, copy, nullable) NSString *startedAt;
@property (nonatomic, copy, nullable) NSString *finishedAt;
@property (nonatomic, copy, nullable) NSString *updatedAt;
@property (nonatomic, strong, nullable) NSDictionary *ack;
@property (nonatomic, assign) BOOL hasProgress;
@property (nonatomic, assign) NSInteger progressStep;
@property (nonatomic, assign) NSInteger progressTotal;
@property (nonatomic, copy) NSString *progressLabel;
@property (nonatomic, strong, nullable) OPDStatusResult *result;
@property (nonatomic, assign) BOOL canApply;
@property (nonatomic, copy) NSArray<NSString *> *nextSteps;
@end

@interface OPDAckResponse : NSObject
@property (nonatomic, assign) BOOL ok;
@property (nonatomic, assign) BOOL accepted;
@property (nonatomic, assign) BOOL duplicate;
@property (nonatomic, assign) BOOL dryRun;
@property (nonatomic, assign) BOOL reboot;
@property (nonatomic, copy) NSString *feedId;
@property (nonatomic, copy) NSString *applyId;
@property (nonatomic, assign) NSInteger ackTimeoutS;
@property (nonatomic, copy) NSString *message;
@property (nonatomic, strong, nullable) OPDStatus *status;
@end

/// Normalizes user input to a canonical bridge endpoint. Accepts URLs ending in /feed.json
/// or /u/<token>; rejects credentials, query strings, fragments and unknown paths.
OPDBridgeEndpoint * _Nullable OPDNormalizeBridgeInput(NSString * _Nullable input,
                                                       NSError * _Nullable * _Nullable error);

/// Parses and cryptographically verifies the signed feed wrapper (key_id, raw X9.63 key,
/// ECDSA P-256 SHA-256 DER signature over the exact payload bytes). Only after the
/// signature verifies is the payload JSON parsed and structurally validated.
OPDFeedEnvelope * _Nullable OPDParseAndVerifyFeedEnvelope(NSData * _Nullable responseData,
                                                          NSError * _Nullable * _Nullable error);

OPDStatus * _Nullable OPDParseStatusData(NSData * _Nullable responseData, NSError * _Nullable * _Nullable error);
OPDStatus * _Nullable OPDParseStatusDictionary(NSDictionary * _Nullable dict, NSError * _Nullable * _Nullable error);

OPDAckResponse * _Nullable OPDParseAckResponse(NSDictionary * _Nullable json,
                                               NSString *expectedFeedId,
                                               NSError * _Nullable * _Nullable error);

/// THE reboot safety gate. Returns YES only when the ack HTTP response is 200 and the raw
/// JSON has ok==true, accepted==true, reboot==true, dry_run==false, feed_id==expectedFeedId,
/// all as real JSON booleans, and the signed feed itself was not a dry-run session.
BOOL OPDShouldInvokePower(NSInteger httpStatus,
                          NSDictionary * _Nullable ackJSON,
                          NSString * _Nullable expectedFeedId,
                          BOOL feedDryRun);

/// Builds the POST /ack body (app identity + informational device block) as UTF-8 JSON.
NSData * _Nullable OPDBuildAckBody(OPDFeedPayload * _Nullable payload,
                                   OPDDeviceAckInfo * _Nullable device,
                                   NSError * _Nullable * _Nullable error);

/// Polling/phase helpers shared with the UI and the host harness.
BOOL OPDPhaseAllowsPolling(NSString * _Nullable phase); // accepted | waiting_device | applying
BOOL OPDPhaseIsTerminal(NSString * _Nullable phase);    // applied | failed | timeout | dry_run

NS_ASSUME_NONNULL_END
