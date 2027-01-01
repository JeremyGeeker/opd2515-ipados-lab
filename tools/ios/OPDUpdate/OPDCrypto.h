// SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
// OPDUpdate — pure Foundation/Security crypto helpers.
// Shared verbatim between the shipped iOS app and the non-shipping macOS self-test harness.
#import <Foundation/Foundation.h>
#import <Security/Security.h>

NS_ASSUME_NONNULL_BEGIN

extern NSString *const OPDErrorDomain;
typedef NS_ENUM(NSInteger, OPDErrorCode) {
    OPDErrorCodeGeneric = 1,
    OPDErrorCodeUserCancelledFingerprint = 1001,
};

/// Builds an NSError whose localizedDescription is a user-presentable Chinese sentence.
NSError *OPDErrorMessage(NSString *message);
NSError *OPDUserCancelledFingerprintError(void);

/// SHA-256 helpers.
NSData *OPDSHA256Data(NSData *data);
NSString *OPDSHA256Hex(NSData *data);

/// Uncompressed X9.63 P-256 public key: exactly 65 bytes, first byte 0x04.
BOOL OPDIsValidRawP256PublicKey(NSData * _Nullable raw);

/// key_id = first 16 lowercase hex chars of SHA-256(raw_public_key).
NSString *OPDKeyIdFromRawPublicKey(NSData *raw);

/// fingerprint = uppercase key_id grouped 4-4-4-4 (e.g. A1B2-C3D4-E5F6-0718).
NSString *OPDFingerprintFromRawPublicKey(NSData *raw);

/// Constant-time equality for equal-length pinned keys (NO for nil/length mismatch).
BOOL OPDConstantTimeEqualData(NSData * _Nullable a, NSData * _Nullable b);

/// Strict base64: only A-Z a-z 0-9 + / with correct padding; rejects whitespace/garbage
/// and decoded payloads larger than maxBytes. Empty input is rejected.
NSData * _Nullable OPDStrictBase64Decode(NSString * _Nullable base64,
                                         NSUInteger maxBytes,
                                         NSError * _Nullable * _Nullable error);

/// Creates a Security.framework EC P-256 public key from a raw 65-byte X9.63 point.
/// The caller owns the returned SecKeyRef (CFRelease).
SecKeyRef _Nullable OPDCreatePublicKeyFromRawX963(NSData * _Nullable raw,
                                                  NSError * _Nullable * _Nullable error)
    CF_RETURNS_RETAINED;

/// Verifies an ASN.1 DER ECDSA P-256 SHA-256 signature over the exact message bytes.
/// Uses kSecKeyAlgorithmECDSASignatureMessageX962SHA256 (message is hashed by Security).
BOOL OPDVerifyECDSAP256SHA256Signature(NSData * _Nullable rawPublicKey,
                                       NSData * _Nullable message,
                                       NSData * _Nullable derSignature,
                                       NSError * _Nullable * _Nullable error);

NS_ASSUME_NONNULL_END
