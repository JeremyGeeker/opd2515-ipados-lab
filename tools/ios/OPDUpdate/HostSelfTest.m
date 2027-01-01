// SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
// NON-SHIPPING macOS host self-test for the real shared OPDUpdate crypto/feed/policy code.
// Compiled and run by run_crypto_selftest.py; never included in OPDUpdate.app.
#import <Foundation/Foundation.h>
#import "OPDCrypto.h"
#import "OPDFeed.h"
#import "OPDHwInfo.h"
#import "OPDPinStore.h"

static int gPass = 0;
static int gFail = 0;
static int gToolStatus = 0;
static NSData *gToolStdout = nil;
static NSData *gToolStderr = nil;

static void OPDCheck(BOOL condition, NSString *label) {
    if (condition) {
        gPass++;
        printf("[PASS] %s\n", label.UTF8String);
    } else {
        gFail++;
        printf("[FAIL] %s\n", label.UTF8String);
    }
    fflush(stdout);
}

static void OPDCheckEqual(NSString *actual, NSString *expected, NSString *label) {
    BOOL ok = actual != nil && expected != nil && [actual isEqualToString:expected];
    if (!ok) {
        printf("       expected=%s actual=%s\n", expected.UTF8String ?: "(null)", actual.UTF8String ?: "(null)");
    }
    OPDCheck(ok, label);
}

static void OPDCheckRejectedEnvelope(NSData *wrapper, NSString *label) {
    NSError *error = nil;
    OPDFeedEnvelope *envelope = OPDParseAndVerifyFeedEnvelope(wrapper, &error);
    BOOL rejected = (envelope == nil && error != nil);
    if (!rejected) {
        printf("       unexpectedly accepted or missing error: %s\n", error.localizedDescription.UTF8String ?: "(none)");
    }
    OPDCheck(rejected, label);
}

static void OPDCheckValidEnvelope(NSData *wrapper, NSString *label) {
    NSError *error = nil;
    OPDFeedEnvelope *envelope = OPDParseAndVerifyFeedEnvelope(wrapper, &error);
    if (envelope == nil) {
        printf("       rejected: %s\n", error.localizedDescription.UTF8String ?: "(no error)");
    }
    OPDCheck(envelope != nil, label);
}

static BOOL OPDRunOpenSSL(NSArray<NSString *> *args) {
    NSTask *task = [[NSTask alloc] init];
    task.executableURL = [NSURL fileURLWithPath:@"/usr/bin/env"];
    NSMutableArray<NSString *> *full = [NSMutableArray arrayWithObject:@"openssl"];
    [full addObjectsFromArray:args];
    task.arguments = full;
    NSPipe *outPipe = [NSPipe pipe];
    NSPipe *errPipe = [NSPipe pipe];
    task.standardOutput = outPipe;
    task.standardError = errPipe;
    NSError *launchError = nil;
    if (![task launchAndReturnError:&launchError]) {
        gToolStatus = -1;
        gToolStdout = [NSData data];
        gToolStderr = [launchError.localizedDescription dataUsingEncoding:NSUTF8StringEncoding] ?: [NSData data];
        fprintf(stderr, "openssl launch failed: %s\n", launchError.localizedDescription.UTF8String);
        return NO;
    }
    NSData *outData = [[outPipe fileHandleForReading] readDataToEndOfFile];
    NSData *errData = [[errPipe fileHandleForReading] readDataToEndOfFile];
    [task waitUntilExit];
    gToolStatus = task.terminationStatus;
    gToolStdout = outData ?: [NSData data];
    gToolStderr = errData ?: [NSData data];
    if (gToolStatus != 0) {
        NSString *errText = [[NSString alloc] initWithData:gToolStderr encoding:NSUTF8StringEncoding] ?: @"";
        fprintf(stderr, "openssl %s failed (status %d): %s\n",
                [args componentsJoinedByString:@" "].UTF8String, gToolStatus, errText.UTF8String);
        return NO;
    }
    return YES;
}

static BOOL OPDWriteData(NSData *data, NSString *path) {
    NSError *error = nil;
    if (![data writeToFile:path options:NSDataWritingAtomic error:&error]) {
        fprintf(stderr, "cannot write %s: %s\n", path.UTF8String, error.localizedDescription.UTF8String);
        return NO;
    }
    return YES;
}

static NSData *OPDSignData(NSData *data, NSString *keyPath, NSString *tmpDir, NSString *tag) {
    NSString *msgPath = [tmpDir stringByAppendingPathComponent:[NSString stringWithFormat:@"sign-%@.bin", tag]];
    NSString *sigPath = [tmpDir stringByAppendingPathComponent:[NSString stringWithFormat:@"sign-%@.der", tag]];
    [[NSFileManager defaultManager] removeItemAtPath:sigPath error:nil];
    if (!OPDWriteData(data, msgPath)) return nil;
    if (!OPDRunOpenSSL(@[@"dgst", @"-sha256", @"-sign", keyPath, @"-out", sigPath, msgPath])) return nil;
    NSData *sig = [NSData dataWithContentsOfFile:sigPath];
    return sig.length > 0 ? sig : nil;
}

static NSData *OPDBuildWrapper(NSData *payloadData, NSData *rawKey, NSString *keyId, NSData *signature) {
    NSDictionary *wrapper = @{
        @"schema": @1,
        @"alg": OPDFeedAlgorithm,
        @"key_id": keyId,
        @"public_key": [rawKey base64EncodedStringWithOptions:0],
        @"payload": [payloadData base64EncodedStringWithOptions:0],
        @"signature": [signature base64EncodedStringWithOptions:0],
    };
    return [NSJSONSerialization dataWithJSONObject:wrapper options:0 error:nil];
}

static NSData *OPDSignPayloadToWrapper(NSDictionary *payload, NSString *keyPath, NSData *rawKey,
                                       NSString *keyId, NSString *tmpDir, NSString *tag) {
    NSData *payloadData = [NSJSONSerialization dataWithJSONObject:payload options:0 error:nil];
    if (payloadData == nil) return nil;
    NSData *sig = OPDSignData(payloadData, keyPath, tmpDir, tag);
    if (sig == nil) return nil;
    return OPDBuildWrapper(payloadData, rawKey, keyId, sig);
}

static void OPDAppendUTF8(NSMutableData *buffer, NSString *text) {
    NSData *data = [text dataUsingEncoding:NSUTF8StringEncoding];
    if (data) [buffer appendData:data];
}

static NSDictionary *OPDMakeTestFeedPayload(BOOL dryRun) {
    NSArray<NSArray *> *specs = @[
        @[@"kernel-next.macho", @97271808ULL],
        @[@"kernel-next.macho.adt", @24908ULL],
        @[@"kernel-next.macho.gpuaddon", @37921296ULL],
        @[@"kernel-next.macho.trustcache", @89800ULL],
        @[@"kernel-next.macho.vroot", @1139ULL],
        @[@"unixnu.toml", @3170ULL],
    ];
    NSMutableArray<NSDictionary *> *files = [NSMutableArray array];
    unsigned long long sum = 0;
    for (NSArray *spec in specs) {
        NSString *name = spec[0];
        unsigned long long bytes = [spec[1] unsignedLongLongValue];
        sum += bytes;
        NSString *sha = OPDSHA256Hex([name dataUsingEncoding:NSUTF8StringEncoding]);
        [files addObject:@{@"name": name, @"bytes": @(bytes), @"sha256": sha}];
    }
    NSString *release = @"v0.1.6";
    NSString *buildId = @"a37fbc5a-wakeindex02";
    NSString *session = @"0123456789abcdef";
    NSMutableData *bundleBuf = [NSMutableData data];
    OPDAppendUTF8(bundleBuf, @"opd2515-bridge-bundle-v1\n");
    OPDAppendUTF8(bundleBuf, [NSString stringWithFormat:@"release=%@\n", release]);
    OPDAppendUTF8(bundleBuf, [NSString stringWithFormat:@"build_id=%@\n", buildId]);
    const uint8_t nul = 0;
    for (NSDictionary *file in files) {
        OPDAppendUTF8(bundleBuf, file[@"name"]);
        [bundleBuf appendBytes:&nul length:1];
        OPDAppendUTF8(bundleBuf, [NSString stringWithFormat:@"%llu", [file[@"bytes"] unsignedLongLongValue]]);
        [bundleBuf appendBytes:&nul length:1];
        OPDAppendUTF8(bundleBuf, file[@"sha256"]);
        OPDAppendUTF8(bundleBuf, @"\n");
    }
    NSString *bundleSha = OPDSHA256Hex(bundleBuf);
    NSData *feedBuf = [[NSString stringWithFormat:@"%@\n%@\n%@\n%@", session, bundleSha, release, buildId]
        dataUsingEncoding:NSUTF8StringEncoding];
    NSString *feedId = [OPDSHA256Hex(feedBuf) substringToIndex:32];
    NSDictionary *apply = @{
        @"requires_host": @YES,
        @"reboot_mode": @"android",
        @"ack_timeout_s": @900,
        @"instructions": @[
            @"保持 USB-C 连接 Mac 与供电",
            @"确认后 App 会通知 Mac 并重启到 ColorOS",
            @"Mac 自动备份 p17 并写入 NEXT（6/6 冷读）",
            @"完成后长按 音量上+电源 → iPadOS 27 → NEXT",
        ],
    };
    NSArray *notes = @[
        @"目标槽位：next",
        @"构建：a37fbc5a-wakeindex02",
        @"6 个文件共 126.1 MB",
        @"Mac 本地写入并冷读回读",
        @"完成后需手动选择 NEXT 启动",
    ];
    return @{
        @"schema": @1,
        @"kind": OPDFeedKind,
        @"session": session,
        @"feed_id": feedId,
        @"generated_at": @"2026-12-31T01:23:45+08:00",
        @"release": release,
        @"build_id": buildId,
        @"target_slot": @"next",
        @"device": @"OPD2515",
        @"bundle_sha256": bundleSha,
        @"bundle_bytes": @(sum),
        @"files": files,
        @"dry_run": @(dryRun),
        @"apply": apply,
        @"notes": notes,
        @"transport_note": @"更新包文件不通过局域网传输；Mac 在本地校验并写入。",
    };
}

#pragma mark - Primitive checks

static void OPDTestPrimitives(void) {
    OPDCheckEqual(OPDSHA256Hex([@"abc" dataUsingEncoding:NSUTF8StringEncoding]),
                  @"ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
                  @"SHA-256 known-answer vector (\"abc\")");
    OPDCheckEqual(OPDSHA256Hex([NSData data]),
                  @"e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
                  @"SHA-256 known-answer vector (empty)");

    // Deterministic KAT independently computed with Python hashlib: 0x04 || 0x01..0x40.
    uint8_t rawBytes[65];
    rawBytes[0] = 0x04;
    for (int i = 1; i < 65; i++) rawBytes[i] = (uint8_t)i;
    NSData *katRaw = [NSData dataWithBytes:rawBytes length:65];
    OPDCheckEqual(OPDKeyIdFromRawPublicKey(katRaw), @"0ed3a6ab957ff6f5", @"key_id is first 16 lowercase hex of SHA-256(raw)");
    OPDCheckEqual(OPDFingerprintFromRawPublicKey(katRaw), @"0ED3-A6AB-957F-F6F5", @"fingerprint is uppercase 4-4-4-4 grouping");

    OPDCheck(OPDIsValidRawP256PublicKey(katRaw), @"raw 65-byte X9.63 key accepted by validator");
    OPDCheck(!OPDIsValidRawP256PublicKey([katRaw subdataWithRange:NSMakeRange(1, 64)]), @"64-byte raw key rejected by validator");
    uint8_t compressed[65];
    memcpy(compressed, rawBytes, sizeof(compressed));
    compressed[0] = 0x02;
    OPDCheck(!OPDIsValidRawP256PublicKey([NSData dataWithBytes:compressed length:65]), @"compressed/non-0x04 key rejected by validator");

    // Strict base64.
    NSError *b64Error = nil;
    NSData *b64 = OPDStrictBase64Decode(@"AQID", 16, &b64Error);
    OPDCheck(b64.length == 3 && ((const uint8_t *)b64.bytes)[0] == 1 && ((const uint8_t *)b64.bytes)[2] == 3,
             @"strict base64 decodes canonical input");
    OPDCheck(OPDStrictBase64Decode(@"AQID\n", 16, &b64Error) == nil, @"strict base64 rejects trailing newline");
    OPDCheck(OPDStrictBase64Decode(@"AQID====", 16, &b64Error) == nil, @"strict base64 rejects excess padding");
    OPDCheck(OPDStrictBase64Decode(@"", 16, &b64Error) == nil, @"strict base64 rejects empty input");
    OPDCheck(OPDStrictBase64Decode(@"!!!!", 16, &b64Error) == nil, @"strict base64 rejects non-alphabet chars");
    OPDCheck(OPDStrictBase64Decode(@"AQID", 2, &b64Error) == nil, @"strict base64 rejects decoded payload over maxBytes");

    // Constant-time equality semantics.
    NSData *a = [NSData dataWithBytes:"abcd" length:4];
    NSData *b = [NSData dataWithBytes:"abcd" length:4];
    NSData *c = [NSData dataWithBytes:"abce" length:4];
    OPDCheck(OPDConstantTimeEqualData(a, b), @"constant-time compare equal data");
    OPDCheck(!OPDConstantTimeEqualData(a, c), @"constant-time compare differing data");
    OPDCheck(!OPDConstantTimeEqualData(a, nil), @"constant-time compare nil fails closed");
    OPDCheck(!OPDConstantTimeEqualData(a, [NSData data]), @"constant-time compare empty/length mismatch fails closed");

    // Phase helpers.
    OPDCheck(OPDPhaseAllowsPolling(@"accepted") && OPDPhaseAllowsPolling(@"waiting_device") && OPDPhaseAllowsPolling(@"applying"),
             @"polling phases accepted/waiting_device/applying");
    OPDCheck(!OPDPhaseAllowsPolling(@"ready") && !OPDPhaseAllowsPolling(@"applied") && !OPDPhaseAllowsPolling(@"failed")
             && !OPDPhaseAllowsPolling(@"timeout") && !OPDPhaseAllowsPolling(@"dry_run") && !OPDPhaseAllowsPolling(nil),
             @"polling disabled for ready/terminal/unknown phases");
    OPDCheck(OPDPhaseIsTerminal(@"applied") && OPDPhaseIsTerminal(@"failed") && OPDPhaseIsTerminal(@"timeout") && OPDPhaseIsTerminal(@"dry_run"),
             @"terminal phases applied/failed/timeout/dry_run");
    OPDCheck(!OPDPhaseIsTerminal(@"ready") && !OPDPhaseIsTerminal(@"accepted") && !OPDPhaseIsTerminal(@"applying"),
             @"non-terminal phases ready/accepted/applying");
}

#pragma mark - URL normalization checks

static void OPDTestURLNormalization(void) {
    NSString *token = @"AbCdEf0123456789_-abcdefghijklmnop";
    NSError *error = nil;
    NSString *input = [NSString stringWithFormat:@"http://192.168.2.101:8787/u/%@/feed.json", token];
    OPDBridgeEndpoint *ep = OPDNormalizeBridgeInput(input, &error);
    OPDCheck(ep != nil, @"normalizes canonical feed URL");
    OPDCheckEqual(ep.origin, @"http://192.168.2.101:8787", @"origin is scheme://host:port");
    OPDCheckEqual(ep.normalizedInput, input, @"canonical feed URL preserved");
    OPDCheckEqual(ep.statusURL.absoluteString, [NSString stringWithFormat:@"http://192.168.2.101:8787/u/%@/status", token], @"status URL derived");
    OPDCheckEqual(ep.ackURL.absoluteString, [NSString stringWithFormat:@"http://192.168.2.101:8787/u/%@/ack", token], @"ack URL derived");
    OPDCheckEqual(ep.token, token, @"token parsed");

    OPDBridgeEndpoint *shortEp = OPDNormalizeBridgeInput([NSString stringWithFormat:@"  http://192.168.2.101:8787/u/%@  ", token], &error);
    OPDCheck(shortEp != nil && [shortEp.normalizedInput isEqualToString:input], @"/u/<token> input appends /feed.json");
    OPDBridgeEndpoint *slashEp = OPDNormalizeBridgeInput([NSString stringWithFormat:@"http://192.168.2.101:8787/u/%@/", token], &error);
    OPDCheck(slashEp != nil && [slashEp.normalizedInput isEqualToString:input], @"/u/<token>/ trailing slash normalized");
    OPDBridgeEndpoint *upperEp = OPDNormalizeBridgeInput([NSString stringWithFormat:@"HTTP://Example.LOCAL:8787/u/%@/feed.json", token], &error);
    OPDCheckEqual(upperEp.origin, @"http://example.local:8787", @"scheme/host lowercased for origin pin key");
    OPDBridgeEndpoint *defaultPortEp = OPDNormalizeBridgeInput([NSString stringWithFormat:@"http://example.local/u/%@", token], &error);
    OPDCheck(defaultPortEp != nil && [defaultPortEp.origin isEqualToString:@"http://example.local:80"], @"default http port included in origin");
    OPDBridgeEndpoint *httpsEp = OPDNormalizeBridgeInput([NSString stringWithFormat:@"https://example.local/u/%@", token], &error);
    OPDCheck(httpsEp != nil && [httpsEp.origin isEqualToString:@"https://example.local:443"], @"default https port included in origin");
    OPDBridgeEndpoint *v6Ep = OPDNormalizeBridgeInput([NSString stringWithFormat:@"http://[fe80::1]:8787/u/%@/feed.json", token], &error);
    OPDCheck(v6Ep != nil && [v6Ep.origin isEqualToString:@"http://[fe80::1]:8787"], @"IPv6 origin formats bracketed host");
    OPDCheck(v6Ep != nil && v6Ep.statusURL != nil && v6Ep.ackURL != nil, @"IPv6 endpoint URLs parse");

    OPDCheck(OPDNormalizeBridgeInput(@"", &error) == nil, @"empty URL rejected");
    OPDCheck(OPDNormalizeBridgeInput(@"   ", &error) == nil, @"whitespace URL rejected");
    OPDCheck(OPDNormalizeBridgeInput(@"192.168.2.101:8787/u/token/feed.json", &error) == nil, @"scheme-less URL rejected");
    OPDCheck(OPDNormalizeBridgeInput(@"ftp://example.local/u/token/feed.json", &error) == nil, @"non-http scheme rejected");
    OPDCheck(OPDNormalizeBridgeInput(@"http://example.local/", &error) == nil, @"root path rejected");
    OPDCheck(OPDNormalizeBridgeInput(@"http://example.local/u/token/status", &error) == nil, @"non-feed suffix rejected");
    OPDCheck(OPDNormalizeBridgeInput(@"http://example.local/u/token/feed.json?x=1", &error) == nil, @"query string rejected");
    OPDCheck(OPDNormalizeBridgeInput(@"http://example.local/u/token/feed.json#frag", &error) == nil, @"fragment rejected");
    OPDCheck(OPDNormalizeBridgeInput(@"http://user:pass@example.local/u/token/feed.json", &error) == nil, @"credentials rejected");
    OPDCheck(OPDNormalizeBridgeInput(@"http://example.local/u/tok.en/feed.json", &error) == nil, @"invalid token chars rejected");
    OPDCheck(OPDNormalizeBridgeInput(@"http://example.local/u/token/../feed.json", &error) == nil, @"path traversal rejected");
    OPDCheck(OPDNormalizeBridgeInput(@"http://example.local/u/", &error) == nil, @"empty token rejected");
    OPDCheck(OPDNormalizeBridgeInput(@"http://example.local/u/token//feed.json", &error) == nil, @"double-slash path rejected");
    NSString *longURL = [NSString stringWithFormat:@"http://example.local:8787/u/%@/feed.json", [@"" stringByPaddingToLength:300 withString:@"a" startingAtIndex:0]];
    OPDCheck(OPDNormalizeBridgeInput(longURL, &error) == nil, @"oversized token/URL rejected");
}

#pragma mark - OpenSSL crypto and signed feed checks

static void OPDTestOpenSSLCryptoAndFeed(NSString *tmpDir) {
    NSString *key1 = [tmpDir stringByAppendingPathComponent:@"ecdsa-p256-1.pem"];
    NSString *key2 = [tmpDir stringByAppendingPathComponent:@"ecdsa-p256-2.pem"];
    NSString *pub1Pem = [tmpDir stringByAppendingPathComponent:@"pub1.pem"];
    NSString *pub2Pem = [tmpDir stringByAppendingPathComponent:@"pub2.pem"];
    NSString *pub1Der = [tmpDir stringByAppendingPathComponent:@"pub1.der"];
    NSString *pub2Der = [tmpDir stringByAppendingPathComponent:@"pub2.der"];
    NSString *raw1Path = [tmpDir stringByAppendingPathComponent:@"raw1.bin"];
    NSString *raw2Path = [tmpDir stringByAppendingPathComponent:@"raw2.bin"];

    BOOL keygen1 = OPDRunOpenSSL(@[@"ecparam", @"-name", @"prime256v1", @"-genkey", @"-noout", @"-out", key1])
        && OPDRunOpenSSL(@[@"pkey", @"-in", key1, @"-pubout", @"-out", pub1Pem])
        && OPDRunOpenSSL(@[@"pkey", @"-pubin", @"-in", pub1Pem, @"-outform", @"DER", @"-out", pub1Der]);
    OPDCheck(keygen1, @"openssl generated P-256 keypair and SPKI DER");
    BOOL keygen2 = OPDRunOpenSSL(@[@"ecparam", @"-name", @"prime256v1", @"-genkey", @"-noout", @"-out", key2])
        && OPDRunOpenSSL(@[@"pkey", @"-in", key2, @"-pubout", @"-out", pub2Pem])
        && OPDRunOpenSSL(@[@"pkey", @"-pubin", @"-in", pub2Pem, @"-outform", @"DER", @"-out", pub2Der]);
    OPDCheck(keygen2, @"openssl generated second P-256 keypair");
    if (!keygen1 || !keygen2) return;

    NSData *spki1 = [NSData dataWithContentsOfFile:pub1Der];
    NSData *spki2 = [NSData dataWithContentsOfFile:pub2Der];
    NSData *raw1 = spki1.length == 91 ? [spki1 subdataWithRange:NSMakeRange(26, 65)] : nil;
    NSData *raw2 = spki2.length == 91 ? [spki2 subdataWithRange:NSMakeRange(26, 65)] : nil;
    OPDCheck(raw1.length == 65 && ((const uint8_t *)raw1.bytes)[0] == 0x04,
             @"extracted raw X9.63 public key is 65 bytes starting 0x04");
    OPDCheck(OPDIsValidRawP256PublicKey(raw1) && OPDIsValidRawP256PublicKey(raw2), @"raw keys pass app validator");
    if (raw1 == nil || raw2 == nil) return;
    OPDWriteData(raw1, raw1Path);
    OPDWriteData(raw2, raw2Path);

    // Cross-check key_id/fingerprint against `openssl dgst -sha256 raw.bin` (independent of CommonCrypto).
    BOOL hashOk = OPDRunOpenSSL(@[@"dgst", @"-sha256", raw1Path]);
    OPDCheck(hashOk, @"openssl dgst -sha256 raw public key");
    NSString *opensslOut = [[NSString alloc] initWithData:gToolStdout encoding:NSUTF8StringEncoding] ?: @"";
    NSString *opensslHex = [[opensslOut componentsSeparatedByString:@" "] lastObject];
    opensslHex = [opensslHex stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
    NSString *expectedKeyId = opensslHex.length >= 16 ? [opensslHex substringToIndex:16] : @"?";
    NSString *keyId1 = OPDKeyIdFromRawPublicKey(raw1);
    OPDCheckEqual(keyId1, expectedKeyId, @"key_id matches openssl SHA-256 of raw public key");
    NSString *fp1 = OPDFingerprintFromRawPublicKey(raw1);
    OPDCheck(fp1.length == 19 && [fp1 isEqualToString:[fp1 uppercaseString]] && [[fp1 componentsSeparatedByString:@"-"] count] == 4,
             @"fingerprint is uppercase XXXX-XXXX-XXXX-XXXX");

    // Raw key format accepted by SecKeyCreateWithData (the critical format check).
    NSError *keyError = nil;
    SecKeyRef secKey = OPDCreatePublicKeyFromRawX963(raw1, &keyError);
    OPDCheck(secKey != NULL, @"SecKeyCreateWithData accepts raw 65-byte X9.63 public key (no SPKI wrapper)");
    if (secKey != NULL) CFRelease(secKey);
    OPDCheck(OPDCreatePublicKeyFromRawX963([raw1 subdataWithRange:NSMakeRange(1, 64)], &keyError) == NULL
             && keyError != nil, @"64-byte raw key (no 0x04 prefix) rejected by SecKey path");
    OPDCheck(OPDCreatePublicKeyFromRawX963(spki1, &keyError) == NULL && keyError != nil,
             @"SPKI DER (91 bytes) rejected: app requires raw 65-byte key");
    OPDCheck(OPDCreatePublicKeyFromRawX963(spki2, &keyError) == NULL && keyError != nil,
             @"second SPKI DER rejected by raw-key path");

    // Direct message/signature verification using openssl dgst -sha256 -sign.
    NSData *message = [@"OPDUpdate host crypto self-test payload\n" dataUsingEncoding:NSUTF8StringEncoding];
    NSData *signature = OPDSignData(message, key1, tmpDir, @"msg");
    OPDCheck(signature.length > 0, @"openssl dgst -sha256 -sign produced DER signature");
    if (signature == nil) return;
    OPDCheck(OPDVerifyECDSAP256SHA256Signature(raw1, message, signature, &keyError),
             @"Security.framework verifies openssl DER ECDSA P-256 SHA-256 signature over message");
    NSMutableData *tamperedMessage = [message mutableCopy];
    ((uint8_t *)tamperedMessage.mutableBytes)[0] ^= 0x01;
    OPDCheck(!OPDVerifyECDSAP256SHA256Signature(raw1, tamperedMessage, signature, &keyError) && keyError != nil,
             @"tampered payload rejected for valid signature");
    NSMutableData *tamperedSignature = [signature mutableCopy];
    ((uint8_t *)tamperedSignature.mutableBytes)[signature.length / 2] ^= 0x80;
    OPDCheck(!OPDVerifyECDSAP256SHA256Signature(raw1, message, tamperedSignature, &keyError) && keyError != nil,
             @"tampered signature rejected for valid payload");
    OPDCheck(!OPDVerifyECDSAP256SHA256Signature(raw1, message, [NSData data], &keyError) && keyError != nil,
             @"empty signature rejected");
    OPDCheck(!OPDVerifyECDSAP256SHA256Signature(raw1, message, [signature subdataWithRange:NSMakeRange(0, 4)], &keyError) && keyError != nil,
             @"truncated signature rejected");
    OPDCheck(!OPDVerifyECDSAP256SHA256Signature(raw2, message, signature, &keyError) && keyError != nil,
             @"signature rejected under a different P-256 public key");

    // Cross-check openssl verify agrees with Security.
    NSString *sigPath = [tmpDir stringByAppendingPathComponent:@"sign-msg.der"];
    NSString *msgPath = [tmpDir stringByAppendingPathComponent:@"sign-msg.bin"];
    BOOL opensslVerifyOk = OPDRunOpenSSL(@[@"dgst", @"-sha256", @"-verify", pub1Pem, @"-signature", sigPath, msgPath]);
    NSString *verifyOut = [[NSString alloc] initWithData:gToolStdout encoding:NSUTF8StringEncoding] ?: @"";
    OPDCheck(opensslVerifyOk && [verifyOut containsString:@"Verified OK"], @"openssl confirms the same signature (cross-check)");

    // --- Signed feed wrapper tests ---
    NSDictionary *base = OPDMakeTestFeedPayload(NO);
    NSData *goodWrapper = OPDSignPayloadToWrapper(base, key1, raw1, keyId1, tmpDir, @"feed-good");
    OPDCheck(goodWrapper != nil, @"openssl signed valid feed payload bytes");
    if (goodWrapper == nil) return;
    OPDCheckValidEnvelope(goodWrapper, @"valid signed feed wrapper parses and verifies");
    NSError *parseError = nil;
    OPDFeedEnvelope *env = OPDParseAndVerifyFeedEnvelope(goodWrapper, &parseError);
    OPDCheck(env != nil && [env.keyId isEqualToString:keyId1] && [env.fingerprint isEqualToString:fp1]
             && [env.rawPublicKey isEqualToData:raw1] && [env.algorithm isEqualToString:OPDFeedAlgorithm],
             @"verified envelope exposes key_id/fingerprint/raw key/alg");
    OPDCheck(env != nil && [env.payload.releaseTag isEqualToString:@"v0.1.6"]
             && [env.payload.buildId isEqualToString:@"a37fbc5a-wakeindex02"]
             && [env.payload.files count] == 6 && env.payload.bundleBytes == 135312121ULL
             && env.payload.apply.ackTimeoutS == 900 && [env.payload.notes count] == 5
             && [env.payload.apply.instructions count] == 4 && !env.payload.dryRun,
             @"payload parsed: release/build/files/bytes/apply/notes/dry_run=false");

    // Signature/wrapper tampering.
    NSData *payloadData = [NSJSONSerialization dataWithJSONObject:base options:0 error:nil];
    NSData *validSig = OPDSignData(payloadData, key1, tmpDir, @"feed-valid");
    OPDCheck(validSig != nil, @"re-signed payload for wrapper mutation checks");
    if (validSig == nil) return;

    NSMutableDictionary *mutatedPayloadDict = [base mutableCopy];
    mutatedPayloadDict[@"release"] = @"v9.9.9";
    NSData *mutatedPayload = [NSJSONSerialization dataWithJSONObject:mutatedPayloadDict options:0 error:nil];
    OPDCheckRejectedEnvelope(OPDBuildWrapper(mutatedPayload, raw1, keyId1, validSig),
                             @"tampered payload bytes with original signature rejected");

    NSMutableData *badSig = [validSig mutableCopy];
    ((uint8_t *)badSig.mutableBytes)[0] ^= 0x01;
    OPDCheckRejectedEnvelope(OPDBuildWrapper(payloadData, raw1, keyId1, badSig),
                             @"tampered signature bytes rejected");

    NSDictionary *wrongKeyIdWrapper = @{
        @"schema": @1, @"alg": OPDFeedAlgorithm, @"key_id": @"0000000000000000",
        @"public_key": [raw1 base64EncodedStringWithOptions:0],
        @"payload": [payloadData base64EncodedStringWithOptions:0],
        @"signature": [validSig base64EncodedStringWithOptions:0],
    };
    OPDCheckRejectedEnvelope([NSJSONSerialization dataWithJSONObject:wrongKeyIdWrapper options:0 error:nil],
                             @"key_id mismatch rejected");
    NSDictionary *wrongAlgWrapper = @{
        @"schema": @1, @"alg": @"rsa-pss-sha256", @"key_id": keyId1,
        @"public_key": [raw1 base64EncodedStringWithOptions:0],
        @"payload": [payloadData base64EncodedStringWithOptions:0],
        @"signature": [validSig base64EncodedStringWithOptions:0],
    };
    OPDCheckRejectedEnvelope([NSJSONSerialization dataWithJSONObject:wrongAlgWrapper options:0 error:nil],
                             @"unsupported alg rejected");
    NSDictionary *wrongSchemaWrapper = @{
        @"schema": @2, @"alg": OPDFeedAlgorithm, @"key_id": keyId1,
        @"public_key": [raw1 base64EncodedStringWithOptions:0],
        @"payload": [payloadData base64EncodedStringWithOptions:0],
        @"signature": [validSig base64EncodedStringWithOptions:0],
    };
    OPDCheckRejectedEnvelope([NSJSONSerialization dataWithJSONObject:wrongSchemaWrapper options:0 error:nil],
                             @"unsupported wrapper schema rejected");
    NSDictionary *wrongKeyWrapper = @{
        @"schema": @1, @"alg": OPDFeedAlgorithm, @"key_id": keyId1,
        @"public_key": [raw2 base64EncodedStringWithOptions:0],
        @"payload": [payloadData base64EncodedStringWithOptions:0],
        @"signature": [validSig base64EncodedStringWithOptions:0],
    };
    OPDCheckRejectedEnvelope([NSJSONSerialization dataWithJSONObject:wrongKeyWrapper options:0 error:nil],
                             @"different embedded public key rejected");
    NSDictionary *shortKeyWrapper = @{
        @"schema": @1, @"alg": OPDFeedAlgorithm, @"key_id": keyId1,
        @"public_key": [[raw1 subdataWithRange:NSMakeRange(1, 64)] base64EncodedStringWithOptions:0],
        @"payload": [payloadData base64EncodedStringWithOptions:0],
        @"signature": [validSig base64EncodedStringWithOptions:0],
    };
    OPDCheckRejectedEnvelope([NSJSONSerialization dataWithJSONObject:shortKeyWrapper options:0 error:nil],
                             @"64-byte public_key rejected (requires 65-byte X9.63)");
    NSDictionary *spkiKeyWrapper = @{
        @"schema": @1, @"alg": OPDFeedAlgorithm, @"key_id": keyId1,
        @"public_key": [spki1 base64EncodedStringWithOptions:0],
        @"payload": [payloadData base64EncodedStringWithOptions:0],
        @"signature": [validSig base64EncodedStringWithOptions:0],
    };
    OPDCheckRejectedEnvelope([NSJSONSerialization dataWithJSONObject:spkiKeyWrapper options:0 error:nil],
                             @"SPKI DER public_key rejected (requires raw X9.63)");
    NSDictionary *whitespaceB64Wrapper = @{
        @"schema": @1, @"alg": OPDFeedAlgorithm, @"key_id": keyId1,
        @"public_key": [raw1 base64EncodedStringWithOptions:0],
        @"payload": [[payloadData base64EncodedStringWithOptions:0] stringByAppendingString:@"\n"],
        @"signature": [validSig base64EncodedStringWithOptions:0],
    };
    OPDCheckRejectedEnvelope([NSJSONSerialization dataWithJSONObject:whitespaceB64Wrapper options:0 error:nil],
                             @"non-strict base64 (whitespace) in payload rejected");
    OPDCheckRejectedEnvelope([@"not json" dataUsingEncoding:NSUTF8StringEncoding], @"non-JSON feed rejected");
    OPDCheckRejectedEnvelope([NSData data], @"empty feed rejected");

    // Validly re-signed payloads with semantic violations must still be rejected.
    void (^rejectMutated)(NSString *, NSDictionary *) = ^(NSString *label, NSDictionary *payload) {
        NSData *wrapper = OPDSignPayloadToWrapper(payload, key1, raw1, keyId1, tmpDir, @"mut");
        if (wrapper == nil) {
            OPDCheck(NO, [label stringByAppendingString:@" (signing failed)"]);
            return;
        }
        OPDCheckRejectedEnvelope(wrapper, label);
    };
    NSMutableDictionary *m = [base mutableCopy];
    NSMutableArray *swapped = [m[@"files"] mutableCopy];
    [swapped exchangeObjectAtIndex:0 withObjectAtIndex:1];
    m[@"files"] = swapped;
    rejectMutated(@"signed feed with unsorted/swapped files rejected", m);

    m = [base mutableCopy];
    m[@"files"] = [m[@"files"] subarrayWithRange:NSMakeRange(0, 5)];
    rejectMutated(@"signed feed with only 5 files rejected", m);

    m = [base mutableCopy];
    m[@"bundle_sha256"] = [@"0" stringByPaddingToLength:64 withString:@"0" startingAtIndex:0];
    rejectMutated(@"signed feed with mismatched bundle_sha256 rejected", m);

    m = [base mutableCopy];
    m[@"bundle_bytes"] = @([m[@"bundle_bytes"] unsignedLongLongValue] + 1);
    rejectMutated(@"signed feed with bundle_bytes != file sum rejected", m);

    m = [base mutableCopy];
    m[@"feed_id"] = @"ffffffffffffffffffffffffffffffff";
    rejectMutated(@"signed feed with inconsistent feed_id rejected", m);

    m = [base mutableCopy];
    m[@"target_slot"] = @"stable";
    rejectMutated(@"signed feed targeting non-NEXT slot rejected", m);

    m = [base mutableCopy];
    m[@"device"] = @"OTHER";
    rejectMutated(@"signed feed for wrong device rejected", m);

    m = [base mutableCopy];
    NSMutableDictionary *applyMut = [m[@"apply"] mutableCopy];
    applyMut[@"reboot_mode"] = @"fastboot";
    m[@"apply"] = applyMut;
    rejectMutated(@"signed feed with non-android reboot_mode rejected", m);

    m = [base mutableCopy];
    m[@"dry_run"] = @"false";
    rejectMutated(@"signed feed with non-boolean dry_run rejected", m);

    m = [base mutableCopy];
    m[@"kind"] = @"other-kind";
    rejectMutated(@"signed feed with wrong kind rejected", m);

    m = [base mutableCopy];
    m[@"schema"] = @2;
    rejectMutated(@"signed feed with payload schema 2 rejected", m);

    m = [base mutableCopy];
    NSMutableArray *travFiles = [m[@"files"] mutableCopy];
    NSMutableDictionary *travEntry = [travFiles[0] mutableCopy];
    travEntry[@"name"] = @"../kernel-next.macho";
    travFiles[0] = travEntry;
    m[@"files"] = travFiles;
    rejectMutated(@"signed feed with traversal file name rejected", m);

    m = [base mutableCopy];
    NSMutableArray *extraFiles = [m[@"files"] mutableCopy];
    [extraFiles addObject:@{@"name": @"unity.toml", @"bytes": @1, @"sha256": OPDSHA256Hex([@"x" dataUsingEncoding:NSUTF8StringEncoding])}];
    m[@"files"] = extraFiles;
    rejectMutated(@"signed feed with 7 files rejected", m);

    // Dry-run payload parses and surfaces dry_run=true.
    NSDictionary *dryPayload = OPDMakeTestFeedPayload(YES);
    NSData *dryWrapper = OPDSignPayloadToWrapper(dryPayload, key1, raw1, keyId1, tmpDir, @"feed-dry");
    NSError *dryError = nil;
    OPDFeedEnvelope *dryEnv = dryWrapper ? OPDParseAndVerifyFeedEnvelope(dryWrapper, &dryError) : nil;
    OPDCheck(dryEnv != nil && dryEnv.payload.dryRun, @"signed dry_run feed parses with dry_run=true");

    // --- Ack body and power safety policy ---
    OPDHwSnapshot *snap = OPDParseHwInfoJSON(@{
        @"ok": @YES,
        @"os": @{@"product_version": @"27.0.1", @"build_version": @"24A446"},
        @"build": @{@"build_id": @"a37fbc5a-wakeindex02", @"boot": @"ramdisk", @"release": @"v0.1.6",
                    @"git": @"1bacad3", @"slot": @"next"},
        @"build_info": @"release=v0.1.6 git=1bacad3 boot=ramdisk model=OPD2515 build_id=a37fbc5a-wakeindex02 slot=next",
        @"battery": @{@"valid": @YES, @"soc_pct": @68, @"charging": @YES, @"usb_online": @YES, @"temp_c": @31.4},
        @"power_available": @YES,
    }, &parseError);
    OPDCheck(snap != nil && [snap.osVersion isEqualToString:@"27.0.1"] && [snap.osBuild isEqualToString:@"24A446"]
             && [snap.kernelBuildId isEqualToString:@"a37fbc5a-wakeindex02"] && [snap.boot isEqualToString:@"ramdisk"]
             && [snap.slot isEqualToString:@"next"] && [snap.releaseTag isEqualToString:@"v0.1.6"] && snap.powerAvailable
             && snap.batteryValid && snap.batterySocPct == 68,
             @"/v1/hwinfo JSON parsed (OS/build/kernel/boot/slot/power/battery)");
    // Real debugd shape: battery flags are JSON numbers 0/1 (`@(int)`), not booleans.
    OPDHwSnapshot *numericBatterySnap = OPDParseHwInfoJSON(@{
        @"ok": @YES,
        @"os": @{@"product_version": @"27.0.1", @"build_version": @"24A446"},
        @"build": @{@"build_id": @"a37fbc5a-wakeindex02", @"boot": @"ramdisk", @"slot": @"next"},
        @"battery": @{@"valid": @1, @"soc_pct": @73, @"charging": @1, @"usb_online": @1,
                      @"charge_limit_paused": @0, @"temp_c": @32.1},
        @"power_available": @YES,
    }, &parseError);
    OPDCheck(numericBatterySnap != nil && numericBatterySnap.batteryValid
             && numericBatterySnap.batterySocPct == 73 && numericBatterySnap.batteryCharging
             && numericBatterySnap.batteryUsbOnline && !numericBatterySnap.batteryChargeLimitPaused,
             @"debugd numeric 0/1 battery flags parsed (valid/soc/charging/usb_online/charge_limit_paused)");
    OPDHwSnapshot *pausedBatterySnap = OPDParseHwInfoJSON(@{
        @"ok": @YES,
        @"os": @{@"product_version": @"27.0.1", @"build_version": @"24A446"},
        @"build": @{},
        @"battery": @{@"valid": @1, @"soc_pct": @80, @"charging": @0, @"usb_online": @1,
                      @"charge_limit_paused": @1, @"temp_c": @30.0},
        @"power_available": @YES,
    }, &parseError);
    OPDCheck(pausedBatterySnap != nil && pausedBatterySnap.batteryValid && pausedBatterySnap.batteryChargeLimitPaused
             && !pausedBatterySnap.batteryCharging && pausedBatterySnap.batteryUsbOnline,
             @"debugd numeric charge_limit_paused=1 parsed as paused");
    OPDHwSnapshot *numericPowerSnap = OPDParseHwInfoJSON(@{
        @"ok": @YES, @"os": @{}, @"build": @{}, @"battery": @{@"valid": @0}, @"power_available": @1,
    }, &parseError);
    OPDCheck(numericPowerSnap == nil && parseError != nil,
             @"power_available keeps strict boolean parsing (numeric 1 rejected)");

    OPDHwSnapshot *fallbackSnap = OPDParseHwInfoJSON(@{
        @"ok": @YES,
        @"os": @{@"product_version": @"27.0.1", @"build_version": @"24A446"},
        @"build": @{},
        @"build_info": @"release=v0.1.6 git=1bacad3 boot=ramdisk model=OPD2515 build_id=fallbackbuild slot=next",
        @"battery": @{@"valid": @NO},
        @"power_available": @NO,
    }, &parseError);
    OPDCheck(fallbackSnap != nil && [fallbackSnap.kernelBuildId isEqualToString:@"fallbackbuild"]
             && [fallbackSnap.boot isEqualToString:@"ramdisk"] && !fallbackSnap.powerAvailable && !fallbackSnap.batteryValid,
             @"/v1/hwinfo build_info token fallback and power_available=false parsed");

    OPDDeviceAckInfo *device = [snap deviceAckInfoWithFallbackOSVersion:@"27.0"];
    NSError *ackBodyError = nil;
    NSData *ackBody = OPDBuildAckBody(env.payload, device, &ackBodyError);
    NSDictionary *ackBodyDict = ackBody ? [NSJSONSerialization JSONObjectWithData:ackBody options:0 error:nil] : nil;
    OPDCheck(ackBodyDict != nil && [ackBodyDict[@"schema"] isEqual:@1]
             && [ackBodyDict[@"feed_id"] isEqualToString:env.payload.feedId]
             && [ackBodyDict[@"bundle_sha256"] isEqualToString:env.payload.bundleSha256]
             && [ackBodyDict[@"app"][@"bundle_id"] isEqualToString:@"org.unixnu.opdupdate"]
             && [ackBodyDict[@"app"][@"version"] isEqualToString:@"0.1.6"]
             && [ackBodyDict[@"app"][@"build"] isEqualToString:@"1"]
             && [ackBodyDict[@"device"][@"os_version"] isEqualToString:@"27.0.1"]
             && [ackBodyDict[@"device"][@"os_build"] isEqualToString:@"24A446"]
             && [ackBodyDict[@"device"][@"kernel_build_id"] isEqualToString:@"a37fbc5a-wakeindex02"]
             && [ackBodyDict[@"device"][@"boot"] isEqualToString:@"ramdisk"]
             && [ackBodyDict[@"device"][@"power_available"] isEqual:@YES]
             && ackBody.length <= 16384,
             @"POST /ack body carries app identity + informational device block");
    OPDDeviceAckInfo *fallbackDevice = OPDFallbackDeviceAckInfo(@"27.0.1");
    NSData *fallbackBody = OPDBuildAckBody(env.payload, fallbackDevice, &ackBodyError);
    NSDictionary *fallbackBodyDict = fallbackBody ? [NSJSONSerialization JSONObjectWithData:fallbackBody options:0 error:nil] : nil;
    OPDCheck(fallbackBodyDict != nil && [fallbackBodyDict[@"device"][@"os_version"] isEqualToString:@"27.0.1"]
             && [fallbackBodyDict[@"device"][@"os_build"] isEqualToString:@"unknown"]
             && [fallbackBodyDict[@"device"][@"power_available"] isEqual:@NO],
             @"fallback device ack info uses safe unknown fields");

    // Status parsing.
    NSDictionary *readyStatus = @{
        @"schema": @1, @"ok": @YES, @"feed_id": env.payload.feedId, @"session": env.payload.session,
        @"phase": @"ready", @"message": @"更新包已就绪，等待 iPad 确认。", @"release": @"v0.1.6",
        @"build_id": @"a37fbc5a-wakeindex02", @"target_slot": @"next",
        @"bundle_sha256": env.payload.bundleSha256, @"bundle_bytes": @(env.payload.bundleBytes),
        @"dry_run": @NO, @"accepted_at": [NSNull null], @"started_at": [NSNull null],
        @"finished_at": [NSNull null], @"updated_at": @"2026-12-31T01:23:45+08:00", @"ack": [NSNull null],
        @"progress": @{@"step": @0, @"total": @4, @"label": @"等待 iPad 确认"},
        @"result": [NSNull null], @"can_apply": @YES,
        @"next_steps": @[@"在 App 点按“一键拉取并更新”并确认"],
    };
    NSData *readyData = [NSJSONSerialization dataWithJSONObject:readyStatus options:0 error:nil];
    OPDStatus *ready = OPDParseStatusData(readyData, &parseError);
    OPDCheck(ready != nil && [ready.phase isEqualToString:@"ready"] && ready.canApply && !ready.dryRun
             && ready.hasProgress && ready.progressStep == 0 && ready.progressTotal == 4
             && [ready.progressLabel isEqualToString:@"等待 iPad 确认"] && ready.nextSteps.count == 1
             && ready.result == nil,
             @"GET /status ready parsed (phase/progress/can_apply/next_steps)");
    OPDCheck(OPDParseStatusData([@"{}" dataUsingEncoding:NSUTF8StringEncoding], &parseError) == nil,
             @"status missing ok/feed_id/phase rejected");

    NSDictionary *appliedStatus = @{
        @"schema": @1, @"ok": @YES, @"feed_id": env.payload.feedId, @"phase": @"applied",
        @"message": @"NEXT 已写入并回读校验；请重启回 iPadOS NEXT。", @"dry_run": @NO,
        @"progress": @{@"step": @3, @"total": @4, @"label": @"NEXT 已写入并回读校验；请重启回 iPadOS NEXT"},
        @"result": @{
            @"p17_after_full_sha256": [@"a" stringByPaddingToLength:64 withString:@"a" startingAtIndex:0],
            @"backup_sha256": [@"b" stringByPaddingToLength:64 withString:@"b" startingAtIndex:0],
            @"cold_verified_files": @6, @"slot": @"next",
            @"files": @[@{@"name": @"unixnu.toml", @"bytes": @3170, @"sha256": OPDSHA256Hex([@"u" dataUsingEncoding:NSUTF8StringEncoding])}],
        },
        @"can_apply": @NO, @"finished_at": @"2026-12-31T01:40:00+08:00",
        @"next_steps": @[@"长按 音量上+电源 → 选择 iPadOS 27 → NEXT - iPadOS 27", @"回到桌面后打开本 App 查看完成状态"],
    };
    OPDStatus *applied = OPDParseStatusDictionary(appliedStatus, &parseError);
    OPDCheck(applied != nil && [applied.phase isEqualToString:@"applied"] && !applied.canApply
             && applied.result != nil && applied.result.coldVerifiedFiles == 6
             && applied.result.p17AfterFullSha256.length == 64 && applied.result.backupSha256.length == 64
             && [applied.result.slot isEqualToString:@"next"] && applied.nextSteps.count == 2
             && [applied.finishedAt isEqualToString:@"2026-12-31T01:40:00+08:00"],
             @"GET /status applied parsed with 6/6 result hashes and next steps");

    // Ack response parsing + reboot safety matrix.
    NSDictionary *ackJSON = @{
        @"ok": @YES, @"accepted": @YES, @"duplicate": @NO, @"dry_run": @NO, @"reboot": @YES,
        @"feed_id": env.payload.feedId, @"apply_id": @"0123456789abcdef", @"ack_timeout_s": @900,
        @"message": @"Mac 已收到确认。平板即将重启到 ColorOS；请保持 USB-C 连接与供电。",
        @"status": @{
            @"schema": @1, @"ok": @YES, @"feed_id": env.payload.feedId, @"phase": @"accepted",
            @"message": @"已收到确认，等待平板重启到 ColorOS", @"dry_run": @NO,
            @"progress": @{@"step": @1, @"total": @4, @"label": @"已收到确认，等待平板重启到 ColorOS"},
            @"can_apply": @NO,
        },
    };
    OPDAckResponse *ack = OPDParseAckResponse(ackJSON, env.payload.feedId, &parseError);
    OPDCheck(ack != nil && ack.ok && ack.accepted && !ack.duplicate && ack.reboot && !ack.dryRun
             && [ack.feedId isEqualToString:env.payload.feedId] && [ack.applyId isEqualToString:@"0123456789abcdef"]
             && ack.ackTimeoutS == 900 && ack.status != nil && [ack.status.phase isEqualToString:@"accepted"],
             @"200 ack response parsed (accepted, reboot=true, dry_run=false, status)");
    OPDCheck(OPDShouldInvokePower(200, ackJSON, env.payload.feedId, NO),
             @"power gate ALLOWS only 200 + ok + accepted + reboot + dry_run=false + matching feed_id + non-dry feed");

    NSMutableDictionary *pm = [ackJSON mutableCopy];
    pm[@"dry_run"] = @YES;
    OPDCheck(!OPDShouldInvokePower(200, pm, env.payload.feedId, NO), @"power gate blocks dry_run=true");
    pm = [ackJSON mutableCopy];
    [pm removeObjectForKey:@"dry_run"];
    OPDCheck(!OPDShouldInvokePower(200, pm, env.payload.feedId, NO), @"power gate blocks missing dry_run");
    pm = [ackJSON mutableCopy];
    pm[@"dry_run"] = @0;
    OPDCheck(!OPDShouldInvokePower(200, pm, env.payload.feedId, NO), @"power gate blocks non-boolean dry_run");
    pm = [ackJSON mutableCopy];
    pm[@"reboot"] = @NO;
    OPDCheck(!OPDShouldInvokePower(200, pm, env.payload.feedId, NO), @"power gate blocks reboot=false");
    pm = [ackJSON mutableCopy];
    pm[@"reboot"] = @"true";
    OPDCheck(!OPDShouldInvokePower(200, pm, env.payload.feedId, NO), @"power gate blocks string reboot");
    pm = [ackJSON mutableCopy];
    pm[@"ok"] = @NO;
    OPDCheck(!OPDShouldInvokePower(200, pm, env.payload.feedId, NO), @"power gate blocks ok=false");
    pm = [ackJSON mutableCopy];
    pm[@"ok"] = @1;
    OPDCheck(!OPDShouldInvokePower(200, pm, env.payload.feedId, NO), @"power gate blocks numeric ok");
    pm = [ackJSON mutableCopy];
    pm[@"accepted"] = @NO;
    OPDCheck(!OPDShouldInvokePower(200, pm, env.payload.feedId, NO), @"power gate blocks accepted=false");
    pm = [ackJSON mutableCopy];
    [pm removeObjectForKey:@"accepted"];
    OPDCheck(!OPDShouldInvokePower(200, pm, env.payload.feedId, NO), @"power gate blocks missing accepted");
    OPDCheck(!OPDShouldInvokePower(201, ackJSON, env.payload.feedId, NO), @"power gate blocks non-200 HTTP status");
    OPDCheck(!OPDShouldInvokePower(409, ackJSON, env.payload.feedId, NO), @"power gate blocks 409 conflict");
    OPDCheck(!OPDShouldInvokePower(200, ackJSON, env.payload.feedId, YES), @"power gate blocks dry-run feed session even if ack claims reboot");
    OPDCheck(!OPDShouldInvokePower(200, ackJSON, @"ffffffffffffffffffffffffffffffff", NO), @"power gate blocks feed_id mismatch");
    OPDCheck(!OPDShouldInvokePower(200, ackJSON, nil, NO), @"power gate blocks missing expected feed_id");
    OPDCheck(!OPDShouldInvokePower(200, nil, env.payload.feedId, NO), @"power gate blocks nil ack JSON");
    NSMutableDictionary *noFid = [ackJSON mutableCopy];
    [noFid removeObjectForKey:@"feed_id"];
    OPDCheck(!OPDShouldInvokePower(200, noFid, env.payload.feedId, NO), @"power gate blocks missing feed_id");

    NSMutableDictionary *dupAck = [ackJSON mutableCopy];
    dupAck[@"duplicate"] = @YES;
    OPDAckResponse *dup = OPDParseAckResponse(dupAck, env.payload.feedId, &parseError);
    OPDCheck(dup != nil && dup.duplicate && dup.reboot && OPDShouldInvokePower(200, dupAck, env.payload.feedId, NO),
             @"duplicate ack during accepted/waiting_device preserves reboot=true for power retry");
    NSMutableDictionary *dryAck = [ackJSON mutableCopy];
    dryAck[@"dry_run"] = @YES;
    dryAck[@"reboot"] = @NO;
    OPDAckResponse *dryResp = OPDParseAckResponse(dryAck, env.payload.feedId, &parseError);
    OPDCheck(dryResp != nil && dryResp.dryRun && !dryResp.reboot
             && !OPDShouldInvokePower(200, dryAck, env.payload.feedId, NO),
             @"dry-run ack response parsed and power blocked");
    NSMutableDictionary *wrongFidAck = [ackJSON mutableCopy];
    wrongFidAck[@"feed_id"] = @"ffffffffffffffffffffffffffffffff";
    OPDCheck(OPDParseAckResponse(wrongFidAck, env.payload.feedId, &parseError) == nil,
             @"ack response with wrong feed_id rejected");
    NSDictionary *errorAck = @{@"ok": @NO, @"accepted": @NO, @"duplicate": @NO, @"dry_run": @NO, @"reboot": @NO,
                               @"error": @"phase applied does not accept ack"};
    OPDCheck(OPDParseAckResponse(errorAck, env.payload.feedId, &parseError) == nil
             && [parseError.localizedDescription containsString:@"phase applied"],
             @"error ack response rejected with server message surfaced");
    NSMutableDictionary *badBoolAck = [ackJSON mutableCopy];
    badBoolAck[@"reboot"] = @"yes";
    OPDCheck(OPDParseAckResponse(badBoolAck, env.payload.feedId, &parseError) == nil,
             @"ack response with non-boolean reboot rejected");
}

#pragma mark - Pin store checks

static void OPDTestPinStore(void) {
    NSString *suite = [NSString stringWithFormat:@"org.unixnu.opdupdate.selftest.%@", NSUUID.UUID.UUIDString];
    NSUserDefaults *defaults = [[NSUserDefaults alloc] initWithSuiteName:suite];
    [defaults removePersistentDomainForName:suite];
    OPDPinStore *store = [[OPDPinStore alloc] initWithUserDefaults:defaults];

    uint8_t rawBytes[65];
    rawBytes[0] = 0x04;
    for (int i = 1; i < 65; i++) rawBytes[i] = (uint8_t)(i * 3);
    NSData *key = [NSData dataWithBytes:rawBytes length:65];
    uint8_t otherBytes[65];
    memcpy(otherBytes, rawBytes, sizeof(otherBytes));
    otherBytes[64] ^= 0x55;
    NSData *otherKey = [NSData dataWithBytes:otherBytes length:65];
    NSString *origin = @"http://192.168.2.101:8787";

    NSData *out = nil;
    OPDCheck([store pinStateForOrigin:origin rawKey:&out] == OPDPinStateNone && out == nil,
             @"TOFU: unknown origin has no pin");
    OPDCheck([store pinRawKey:key forOrigin:origin], @"TOFU: pin raw key for origin succeeds");
    OPDCheck([store pinStateForOrigin:origin rawKey:&out] == OPDPinStateValid && [out isEqualToData:key],
             @"TOFU: pinned key round-trips as valid");
    NSData *stored = nil;
    OPDCheck([store pinStateForOrigin:@"HTTP://192.168.2.101:8787" rawKey:&stored] == OPDPinStateValid
             && [stored isEqualToData:key], @"TOFU: origin lookup is case-insensitive");
    OPDCheck([store pinStateForOrigin:@"http://192.168.2.101:8788" rawKey:&out] == OPDPinStateNone,
             @"TOFU: pins are scoped per origin (port included)");
    OPDCheck(!OPDConstantTimeEqualData(stored, otherKey), @"TOFU: changed bridge key detected by constant-time compare");
    OPDCheck(![store pinRawKey:[NSData dataWithBytes:"x" length:1] forOrigin:origin],
             @"TOFU: refuses to pin malformed raw key");
    OPDCheck([store pinRawKey:otherKey forOrigin:origin]
             && [store pinStateForOrigin:origin rawKey:&out] == OPDPinStateValid && [out isEqualToData:otherKey],
             @"TOFU: re-pin after explicit user trust updates key");

    // Simulate a corrupted persisted pin -> Corrupt state; UI requires reset.
    [defaults setObject:@{origin: @"not-valid-base64!!"} forKey:@"org.unixnu.opdupdate.pinnedKeys.v1"];
    OPDCheck([store pinStateForOrigin:origin rawKey:&out] == OPDPinStateCorrupt && out == nil,
             @"TOFU: corrupted stored pin reported as Corrupt (requires reset)");

    OPDCheck([store pinRawKey:key forOrigin:origin], @"TOFU: pin again before reset checks");
    [store removeAllPins];
    OPDCheck([store pinStateForOrigin:origin rawKey:&out] == OPDPinStateNone && [[store pinnedEntries] count] == 0,
             @"TOFU: reset pairing clears all pins");

    OPDCheck([store pinRawKey:key forOrigin:origin] && [store pinRawKey:key forOrigin:@"http://other.local:8787"],
             @"TOFU: pins for two origins");
    [store removePinForOrigin:origin];
    OPDCheck([store pinStateForOrigin:origin rawKey:&out] == OPDPinStateNone
             && [store pinStateForOrigin:@"http://other.local:8787" rawKey:&out] == OPDPinStateValid,
             @"TOFU: removePinForOrigin removes only that origin");

    [defaults removePersistentDomainForName:suite];
}

int main(void) {
    @autoreleasepool {
        NSString *tmpDir = [NSTemporaryDirectory() stringByAppendingPathComponent:
                            [NSString stringWithFormat:@"opdupdate-selftest-%@", NSUUID.UUID.UUIDString]];
        NSError *dirError = nil;
        if (![[NSFileManager defaultManager] createDirectoryAtPath:tmpDir withIntermediateDirectories:YES attributes:nil error:&dirError]) {
            fprintf(stderr, "cannot create temp dir: %s\n", dirError.localizedDescription.UTF8String);
            return 2;
        }
        setenv("PATH", [[NSString stringWithFormat:@"/opt/homebrew/bin:/usr/local/bin:%s", getenv("PATH") ?: "/usr/bin:/bin"] UTF8String], 1);
        printf("== OPDUpdate host crypto/feed/policy self-test ==\n");
        OPDTestPrimitives();
        OPDTestURLNormalization();
        OPDTestOpenSSLCryptoAndFeed(tmpDir);
        OPDTestPinStore();
        [[NSFileManager defaultManager] removeItemAtPath:tmpDir error:nil];
        printf("SUMMARY: %d passed, %d failed\n", gPass, gFail);
        if (gFail == 0) {
            printf("ALL PASS (%d checks)\n", gPass);
            return 0;
        }
        printf("SELF-TEST FAILED\n");
        return 1;
    }
}
