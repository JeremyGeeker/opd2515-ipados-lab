// SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
#import "OPDCrypto.h"

#import <CommonCrypto/CommonDigest.h>
#import <limits.h>

NSString *const OPDErrorDomain = @"org.unixnu.opdupdate";

NSError *OPDErrorMessage(NSString *message) {
    NSString *text = message.length ? message : @"操作失败，请重试。";
    return [NSError errorWithDomain:OPDErrorDomain
                               code:OPDErrorCodeGeneric
                           userInfo:@{NSLocalizedDescriptionKey: text}];
}

NSError *OPDUserCancelledFingerprintError(void) {
    return [NSError errorWithDomain:OPDErrorDomain
                               code:OPDErrorCodeUserCancelledFingerprint
                           userInfo:@{NSLocalizedDescriptionKey: @"用户取消信任桥接指纹。"}];
}

NSData *OPDSHA256Data(NSData *data) {
    unsigned char digest[CC_SHA256_DIGEST_LENGTH];
    CC_SHA256_CTX ctx;
    CC_SHA256_Init(&ctx);
    const uint8_t *bytes = (const uint8_t *)data.bytes;
    NSUInteger offset = 0;
    while (offset < data.length) {
        NSUInteger chunk = MIN(data.length - offset, (NSUInteger)UINT32_MAX);
        CC_SHA256_Update(&ctx, bytes + offset, (CC_LONG)chunk);
        offset += chunk;
    }
    CC_SHA256_Final(digest, &ctx);
    return [NSData dataWithBytes:digest length:sizeof(digest)];
}

static NSString *OPDHexString(const unsigned char *bytes, NSUInteger length, BOOL uppercase) {
    static const char *lowerDigits = "0123456789abcdef";
    static const char *upperDigits = "0123456789ABCDEF";
    const char *digits = uppercase ? upperDigits : lowerDigits;
    char out[CC_SHA256_DIGEST_LENGTH * 2 + 1];
    if (length > CC_SHA256_DIGEST_LENGTH) length = CC_SHA256_DIGEST_LENGTH;
    for (NSUInteger i = 0; i < length; i++) {
        out[i * 2] = digits[(bytes[i] >> 4) & 0x0F];
        out[i * 2 + 1] = digits[bytes[i] & 0x0F];
    }
    out[length * 2] = '\0';
    return [NSString stringWithUTF8String:out] ?: @"";
}

NSString *OPDSHA256Hex(NSData *data) {
    NSData *digest = OPDSHA256Data(data);
    return OPDHexString((const unsigned char *)digest.bytes, digest.length, NO);
}

BOOL OPDIsValidRawP256PublicKey(NSData *raw) {
    if (![raw isKindOfClass:[NSData class]]) return NO;
    if (raw.length != 65) return NO;
    const uint8_t *bytes = (const uint8_t *)raw.bytes;
    if (bytes == NULL) return NO;
    return bytes[0] == 0x04;
}

NSString *OPDKeyIdFromRawPublicKey(NSData *raw) {
    // Protocol §2/§3: key_id is the first 16 lowercase hex characters (8 bytes) of SHA-256(raw).
    NSData *digest = OPDSHA256Data(raw ?: [NSData data]);
    return OPDHexString((const unsigned char *)digest.bytes, 8, NO);
}

NSString *OPDFingerprintFromRawPublicKey(NSData *raw) {
    // Protocol §2/§3: uppercase key_id grouped 4-4-4-4, e.g. A1B2-C3D4-E5F6-0718.
    NSString *keyId = [OPDKeyIdFromRawPublicKey(raw) uppercaseString];
    if (keyId.length != 16) return keyId;
    return [NSString stringWithFormat:@"%@-%@-%@-%@",
            [keyId substringWithRange:NSMakeRange(0, 4)],
            [keyId substringWithRange:NSMakeRange(4, 4)],
            [keyId substringWithRange:NSMakeRange(8, 4)],
            [keyId substringWithRange:NSMakeRange(12, 4)]];
}

BOOL OPDConstantTimeEqualData(NSData *a, NSData *b) {
    if (![a isKindOfClass:[NSData class]] || ![b isKindOfClass:[NSData class]]) return NO;
    if (a.length == 0 || a.length != b.length) return NO;
    const uint8_t *pa = (const uint8_t *)a.bytes;
    const uint8_t *pb = (const uint8_t *)b.bytes;
    if (pa == NULL || pb == NULL) return NO;
    uint8_t diff = 0;
    for (NSUInteger i = 0; i < a.length; i++) {
        diff |= (uint8_t)(pa[i] ^ pb[i]);
    }
    return diff == 0;
}

NSData *OPDStrictBase64Decode(NSString *base64, NSUInteger maxBytes, NSError **error) {
    if (![base64 isKindOfClass:[NSString class]] || base64.length == 0) {
        if (error) *error = OPDErrorMessage(@"更新清单字段不是有效的 Base64 编码（内容为空）。");
        return nil;
    }
    if (maxBytes == 0) maxBytes = 1;
    // Reject inputs that cannot possibly decode within the limit before touching the decoder.
    NSUInteger maxEncoded = (maxBytes / 3 + 1) * 4 + 4;
    if (base64.length > maxEncoded) {
        if (error) *error = OPDErrorMessage(@"更新清单字段超出允许的大小，已拒绝。");
        return nil;
    }
    if ((base64.length % 4) != 0) {
        if (error) *error = OPDErrorMessage(@"更新清单字段不是有效的 Base64 编码（长度不合法）。");
        return nil;
    }
    NSUInteger padding = 0;
    const char *utf8 = base64.UTF8String;
    if (utf8 == NULL) {
        if (error) *error = OPDErrorMessage(@"更新清单字段不是有效的 Base64 编码。");
        return nil;
    }
    NSUInteger length = strlen(utf8);
    if (length != base64.length) {
        // Embedded NUL or non-ASCII UTF-16 content: never valid strict base64.
        if (error) *error = OPDErrorMessage(@"更新清单字段不是有效的 Base64 编码。");
        return nil;
    }
    for (NSUInteger i = 0; i < length; i++) {
        unsigned char c = (unsigned char)utf8[i];
        BOOL alpha = (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9')
                     || c == '+' || c == '/';
        if (alpha) {
            if (padding > 0) {
                if (error) *error = OPDErrorMessage(@"更新清单字段不是有效的 Base64 编码。");
                return nil;
            }
            continue;
        }
        if (c == '=') {
            padding++;
            if (padding > 2 || i < length - 2) {
                if (error) *error = OPDErrorMessage(@"更新清单字段不是有效的 Base64 编码。");
                return nil;
            }
            continue;
        }
        if (error) *error = OPDErrorMessage(@"更新清单字段不是有效的 Base64 编码。");
        return nil;
    }
    // The strict character scan above already excluded unknown characters; option 0 keeps
    // the decoder strict as well so malformed padding is rejected.
    NSData *decoded = [[NSData alloc] initWithBase64EncodedString:base64 options:0];
    if (decoded == nil) {
        if (error) *error = OPDErrorMessage(@"更新清单字段不是有效的 Base64 编码。");
        return nil;
    }
    if (decoded.length > maxBytes) {
        if (error) *error = OPDErrorMessage(@"更新清单字段超出允许的大小，已拒绝。");
        return nil;
    }
    return decoded;
}

SecKeyRef OPDCreatePublicKeyFromRawX963(NSData *raw, NSError **error) {
    if (!OPDIsValidRawP256PublicKey(raw)) {
        if (error) {
            *error = OPDErrorMessage(@"公钥格式无效：需要 65 字节未压缩 X9.63 P-256 公钥（以 0x04 开头）。");
        }
        return NULL;
    }
    NSDictionary *attrs = @{
        (__bridge id)kSecAttrKeyType: (__bridge id)kSecAttrKeyTypeECSECPrimeRandom,
        (__bridge id)kSecAttrKeyClass: (__bridge id)kSecAttrKeyClassPublic,
        (__bridge id)kSecAttrKeySizeInBits: @256,
    };
    CFErrorRef cfError = NULL;
    SecKeyRef key = SecKeyCreateWithData((__bridge CFDataRef)raw,
                                         (__bridge CFDictionaryRef)attrs,
                                         &cfError);
    if (key == NULL) {
        if (cfError != NULL) CFRelease(cfError);
        if (error) {
            *error = OPDErrorMessage(@"无法载入 P-256 公钥（点不在曲线上或格式无效）。");
        }
        return NULL;
    }
    return key;
}

BOOL OPDVerifyECDSAP256SHA256Signature(NSData *rawPublicKey,
                                       NSData *message,
                                       NSData *derSignature,
                                       NSError **error) {
    if (![message isKindOfClass:[NSData class]] || ![derSignature isKindOfClass:[NSData class]]) {
        if (error) *error = OPDErrorMessage(@"签名校验失败：缺少待校验数据或签名。");
        return NO;
    }
    // DER ECDSA P-256 signatures are 70-72 bytes (theoretically 8..72); reject empty or absurd blobs.
    if (derSignature.length < 8 || derSignature.length > 128) {
        if (error) *error = OPDErrorMessage(@"签名格式无效：不是有效的 DER ECDSA P-256 签名。");
        return NO;
    }
    NSError *keyError = nil;
    SecKeyRef key = OPDCreatePublicKeyFromRawX963(rawPublicKey, &keyError);
    if (key == NULL) {
        if (error) *error = keyError;
        return NO;
    }
    CFErrorRef cfError = NULL;
    BOOL ok = SecKeyVerifySignature(key,
                                    kSecKeyAlgorithmECDSASignatureMessageX962SHA256,
                                    (__bridge CFDataRef)message,
                                    (__bridge CFDataRef)derSignature,
                                    &cfError);
    CFRelease(key);
    if (!ok) {
        if (cfError != NULL) CFRelease(cfError);
        if (error) *error = OPDErrorMessage(@"签名校验失败：数据或签名不匹配。");
        return NO;
    }
    return YES;
}
