// SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
#import "OPDFeed.h"
#import "OPDCrypto.h"

NSString *const OPDAppBundleIdentifier = @"org.unixnu.opdupdate";
NSString *const OPDAppVersion = @"0.1.6";
NSString *const OPDAppBuild = @"1";
NSString *const OPDFeedAlgorithm = @"ecdsa-p256-sha256-der";
NSString *const OPDFeedKind = @"opd2515-bridge-feed";
NSString *const OPDDebugdClientHeaderNew = @"org.unixnu.opdupdate";
NSString *const OPDDebugdClientHeaderLegacy = @"org.unixnu.opdcontrol";

static const NSUInteger OPDMaxFeedResponseBytes = 1024 * 1024;
static const NSUInteger OPDMaxPayloadBytes = 256 * 1024;
static const NSUInteger OPDMaxStatusResponseBytes = 256 * 1024;
static const unsigned long long OPDMaxBundleBytes = 64ULL * 1024ULL * 1024ULL * 1024ULL;

static NSArray<NSString *> *OPDRequiredFileNames(void) {
    static NSArray<NSString *> *names = nil;
    static dispatch_once_t onceToken;
    dispatch_once(&onceToken, ^{
        names = @[
            @"kernel-next.macho",
            @"kernel-next.macho.adt",
            @"kernel-next.macho.gpuaddon",
            @"kernel-next.macho.trustcache",
            @"kernel-next.macho.vroot",
            @"unixnu.toml",
        ];
    });
    return names;
}

#pragma mark - JSON helpers

static BOOL OPDJSONBool(id _Nullable obj, BOOL * _Nullable out) {
    if (![obj isKindOfClass:[NSNumber class]]) return NO;
    if (CFGetTypeID((__bridge CFTypeRef)obj) != CFBooleanGetTypeID()) return NO;
    if (out) *out = [(NSNumber *)obj boolValue];
    return YES;
}

static BOOL OPDJSONInteger(id _Nullable obj, long long * _Nullable out) {
    if (![obj isKindOfClass:[NSNumber class]]) return NO;
    if (CFGetTypeID((__bridge CFTypeRef)obj) == CFBooleanGetTypeID()) return NO;
    NSNumber *number = (NSNumber *)obj;
    double d = number.doubleValue;
    if (!isfinite(d) || floor(d) != d) return NO;
    if (d < -9.0e18 || d > 9.0e18) return NO;
    if (out) *out = number.longLongValue;
    return YES;
}

static BOOL OPDJSONUnsigned(id _Nullable obj, unsigned long long * _Nullable out) {
    long long value = 0;
    if (!OPDJSONInteger(obj, &value)) return NO;
    if (value < 0) return NO;
    if (out) *out = (unsigned long long)value;
    return YES;
}

static BOOL OPDIsLowerHex(NSString * _Nullable text, NSUInteger length) {
    if (![text isKindOfClass:[NSString class]] || text.length != length) return NO;
    for (NSUInteger i = 0; i < text.length; i++) {
        unichar c = [text characterAtIndex:i];
        BOOL hex = (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f');
        if (!hex) return NO;
    }
    return YES;
}

/// Non-empty display text without control characters (newline/tab allowed), within maxLen UTF-16 units.
static BOOL OPDIsSafeText(NSString * _Nullable text, NSUInteger minLen, NSUInteger maxLen) {
    if (![text isKindOfClass:[NSString class]]) return NO;
    if (text.length < minLen || text.length > maxLen) return NO;
    for (NSUInteger i = 0; i < text.length; i++) {
        unichar c = [text characterAtIndex:i];
        if (c == '\n' || c == '\t') continue;
        if (c < 0x20 || c == 0x7F) return NO;
    }
    return YES;
}

static BOOL OPDIsSafeFileName(NSString * _Nullable name) {
    if (![name isKindOfClass:[NSString class]] || name.length == 0 || name.length > 100) return NO;
    if ([name isEqualToString:@"."] || [name isEqualToString:@".."]) return NO;
    if ([name rangeOfString:@".."].location != NSNotFound) return NO;
    for (NSUInteger i = 0; i < name.length; i++) {
        unichar c = [name characterAtIndex:i];
        BOOL ok = (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9')
                  || c == '.' || c == '_' || c == '-';
        if (!ok) return NO;
        if (i == 0 && !((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9'))) return NO;
    }
    return YES;
}

static NSString *OPDTrimmed(NSString *text) {
    return [text stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
}

static BOOL OPDIsTokenSegment(NSString * _Nullable token) {
    if (![token isKindOfClass:[NSString class]] || token.length == 0 || token.length > 128) return NO;
    for (NSUInteger i = 0; i < token.length; i++) {
        unichar c = [token characterAtIndex:i];
        BOOL ok = (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9')
                  || c == '_' || c == '-';
        if (!ok) return NO;
    }
    return YES;
}

static NSString *OPDStringOrEmpty(id _Nullable obj, NSUInteger maxLen) {
    if (![obj isKindOfClass:[NSString class]]) return @"";
    NSString *text = (NSString *)obj;
    if (text.length > maxLen) text = [text substringToIndex:maxLen];
    return text;
}

#pragma mark - Models

@interface OPDBridgeEndpoint ()
@property (nonatomic, copy, readwrite) NSString *normalizedInput;
@property (nonatomic, copy, readwrite) NSString *origin;
@property (nonatomic, copy, readwrite) NSString *scheme;
@property (nonatomic, copy, readwrite) NSString *host;
@property (nonatomic, assign, readwrite) NSInteger port;
@property (nonatomic, copy, readwrite) NSString *token;
@property (nonatomic, strong, readwrite) NSURL *feedURL;
@property (nonatomic, strong, readwrite) NSURL *statusURL;
@property (nonatomic, strong, readwrite) NSURL *ackURL;
@end

@implementation OPDFileEntry
@end

@implementation OPDFeedApplyInfo
@end

@implementation OPDFeedPayload
@end

@implementation OPDFeedEnvelope
@end

@implementation OPDStatusResult
@end

@implementation OPDStatus
@end

@implementation OPDAckResponse
@end

#pragma mark - Bridge endpoint normalization

@implementation OPDBridgeEndpoint

+ (instancetype)endpointFromInput:(NSString *)input error:(NSError **)error {
    NSString *trimmed = OPDTrimmed(input ?: @"");
    if (trimmed.length == 0) {
        if (error) {
            *error = OPDErrorMessage(@"请输入 Mac 桥接的更新地址（以 /feed.json 结尾，例如 http://192.168.2.101:8787/u/<令牌>/feed.json）。");
        }
        return nil;
    }
    if (trimmed.length > 2048) {
        if (error) *error = OPDErrorMessage(@"桥接地址过长，请确认复制的是 Mac 终端打印的完整更新地址。");
        return nil;
    }
    NSURLComponents *components = [NSURLComponents componentsWithString:trimmed];
    if (components == nil) {
        if (error) *error = OPDErrorMessage(@"地址格式无效：请复制 Mac 终端打印的完整更新地址（以 /feed.json 结尾）。");
        return nil;
    }
    NSString *scheme = components.scheme.lowercaseString ?: @"";
    if (!([scheme isEqualToString:@"http"] || [scheme isEqualToString:@"https"])) {
        if (error) *error = OPDErrorMessage(@"地址格式无效：请以 http:// 或 https:// 开头，并填写 Mac 的 IP 或主机名。");
        return nil;
    }
    if (components.user != nil || components.password != nil) {
        if (error) *error = OPDErrorMessage(@"地址格式无效：请不要在地址中包含用户名或密码。");
        return nil;
    }
    if (components.query != nil || components.fragment != nil) {
        if (error) *error = OPDErrorMessage(@"地址格式无效：请不要包含 ? 查询参数或 # 片段；请复制 Mac 终端打印的完整更新地址。");
        return nil;
    }
    NSString *rawHost = components.host.lowercaseString ?: @"";
    // Newer Foundation SDKs return IPv6 hosts with brackets ("[fe80::1]"); strip them for the
    // stored host and re-add brackets when composing URLs and the pin-store origin.
    BOOL hostWasBracketed = rawHost.length >= 2 && [rawHost hasPrefix:@"["] && [rawHost hasSuffix:@"]"];
    NSString *host = hostWasBracketed
        ? [rawHost substringWithRange:NSMakeRange(1, rawHost.length - 2)]
        : rawHost;
    if (host.length == 0) {
        if (error) *error = OPDErrorMessage(@"地址格式无效：缺少 Mac 的主机名或 IP 地址。");
        return nil;
    }
    NSCharacterSet *forbiddenHost = [NSCharacterSet characterSetWithCharactersInString:@" \t\r\n/@?#"];
    if ([host rangeOfCharacterFromSet:forbiddenHost].location != NSNotFound) {
        if (error) *error = OPDErrorMessage(@"地址格式无效：Mac 主机名或 IP 地址包含不支持的字符。");
        return nil;
    }
    NSString *hostForURL = hostWasBracketed || [host rangeOfString:@":"].location != NSNotFound
        ? [NSString stringWithFormat:@"[%@]", host]
        : host;
    NSInteger port = 0;
    if (components.port != nil) {
        port = components.port.integerValue;
    } else {
        port = [scheme isEqualToString:@"https"] ? 443 : 80;
    }
    if (port <= 0 || port > 65535) {
        if (error) *error = OPDErrorMessage(@"地址格式无效：端口号必须在 1–65535 之间。");
        return nil;
    }
    NSString *path = components.path ?: @"";
    while (path.length > 1 && [path hasSuffix:@"/"]) {
        path = [path substringToIndex:path.length - 1];
    }
    NSArray<NSString *> *parts = [path componentsSeparatedByString:@"/"];
    NSString *token = nil;
    if (parts.count == 4 && [parts[1] isEqualToString:@"u"] && [parts[3] isEqualToString:@"feed.json"]) {
        token = parts[2];
    } else if (parts.count == 3 && [parts[1] isEqualToString:@"u"]) {
        token = parts[2];
    } else {
        if (error) {
            *error = OPDErrorMessage(@"地址格式无效：URL 路径应以 /feed.json 结尾，或为 /u/<令牌>；请复制 Mac 终端打印的完整更新地址。");
        }
        return nil;
    }
    if (!OPDIsTokenSegment(token)) {
        if (error) {
            *error = OPDErrorMessage(@"地址格式无效：/u/ 后的访问令牌格式不正确；请复制 Mac 终端打印的完整更新地址。");
        }
        return nil;
    }
    NSString *tokenBasePath = [NSString stringWithFormat:@"/u/%@", token];
    NSURL * (^makeURL)(NSString *) = ^NSURL *(NSString *suffix) {
        NSURLComponents *c = [[NSURLComponents alloc] init];
        c.scheme = scheme;
        c.host = hostForURL;
        c.port = @(port);
        c.path = [tokenBasePath stringByAppendingString:suffix];
        return c.URL;
    };
    NSURL *feedURL = makeURL(@"/feed.json");
    NSURL *statusURL = makeURL(@"/status");
    NSURL *ackURL = makeURL(@"/ack");
    if (feedURL == nil || statusURL == nil || ackURL == nil) {
        if (error) *error = OPDErrorMessage(@"地址格式无效：无法解析 Mac 主机名或端口。");
        return nil;
    }
    NSString *origin = [NSString stringWithFormat:@"%@://%@:%ld", scheme, hostForURL, (long)port];

    OPDBridgeEndpoint *endpoint = [[OPDBridgeEndpoint alloc] init];
    endpoint.normalizedInput = feedURL.absoluteString ?: trimmed;
    endpoint.origin = origin;
    endpoint.scheme = scheme;
    endpoint.host = host;
    endpoint.port = port;
    endpoint.token = token;
    endpoint.feedURL = feedURL;
    endpoint.statusURL = statusURL;
    endpoint.ackURL = ackURL;
    return endpoint;
}

@end

OPDBridgeEndpoint *OPDNormalizeBridgeInput(NSString *input, NSError **error) {
    return [OPDBridgeEndpoint endpointFromInput:input error:error];
}

#pragma mark - Signed feed parsing

static void OPDAppendUTF8(NSMutableData *buffer, NSString *text) {
    NSData *data = [text dataUsingEncoding:NSUTF8StringEncoding];
    if (data) [buffer appendData:data];
}

static NSString *OPDComputeBundleSha256(NSString *release, NSString *buildId, NSArray<OPDFileEntry *> *files) {
    NSMutableData *buffer = [NSMutableData data];
    OPDAppendUTF8(buffer, @"opd2515-bridge-bundle-v1\n");
    OPDAppendUTF8(buffer, [NSString stringWithFormat:@"release=%@\n", release]);
    OPDAppendUTF8(buffer, [NSString stringWithFormat:@"build_id=%@\n", buildId]);
    const uint8_t nul = 0;
    for (OPDFileEntry *file in files) {
        OPDAppendUTF8(buffer, file.name);
        [buffer appendBytes:&nul length:1];
        OPDAppendUTF8(buffer, [NSString stringWithFormat:@"%llu", file.bytes]);
        [buffer appendBytes:&nul length:1];
        OPDAppendUTF8(buffer, file.sha256);
        OPDAppendUTF8(buffer, @"\n");
    }
    return OPDSHA256Hex(buffer);
}

static NSString *OPDComputeFeedId(NSString *session, NSString *bundleSha256, NSString *release, NSString *buildId) {
    NSMutableData *buffer = [NSMutableData data];
    OPDAppendUTF8(buffer, [NSString stringWithFormat:@"%@\n%@\n%@\n%@", session, bundleSha256, release, buildId]);
    NSString *hex = OPDSHA256Hex(buffer);
    return hex.length >= 32 ? [hex substringToIndex:32] : hex;
}

static OPDFileEntry * _Nullable OPDParseStrictFileEntry(id obj, NSError **error) {
    if (![obj isKindOfClass:[NSDictionary class]]) {
        if (error) *error = OPDErrorMessage(@"更新清单内容校验失败：文件条目格式无效。");
        return nil;
    }
    NSDictionary *dict = (NSDictionary *)obj;
    NSString *name = dict[@"name"];
    if (!OPDIsSafeFileName(name)) {
        if (error) *error = OPDErrorMessage(@"更新清单内容校验失败：文件名包含非法字符。");
        return nil;
    }
    unsigned long long bytes = 0;
    if (!OPDJSONUnsigned(dict[@"bytes"], &bytes) || bytes > OPDMaxBundleBytes) {
        if (error) *error = OPDErrorMessage(@"更新清单内容校验失败：文件大小字段无效。");
        return nil;
    }
    NSString *sha = dict[@"sha256"];
    if (!OPDIsLowerHex(sha, 64)) {
        if (error) *error = OPDErrorMessage(@"更新清单内容校验失败：文件 SHA-256 字段无效。");
        return nil;
    }
    OPDFileEntry *entry = [[OPDFileEntry alloc] init];
    entry.name = name;
    entry.bytes = bytes;
    entry.sha256 = sha;
    return entry;
}

static OPDFeedPayload * _Nullable OPDParseFeedPayload(NSData *payloadData, NSError **error) {
    id parsed = nil;
    NSError *jsonError = nil;
    parsed = [NSJSONSerialization JSONObjectWithData:payloadData options:0 error:&jsonError];
    if (![parsed isKindOfClass:[NSDictionary class]]) {
        if (error) *error = OPDErrorMessage(@"更新清单签名有效，但载荷不是有效的 JSON 对象，已拒绝。");
        return nil;
    }
    NSDictionary *dict = (NSDictionary *)parsed;

    long long schema = 0;
    if (!OPDJSONInteger(dict[@"schema"], &schema) || schema != 1) {
        if (error) *error = OPDErrorMessage(@"更新清单载荷版本不受支持（schema 必须为 1）。");
        return nil;
    }
    NSString *kind = dict[@"kind"];
    if (![kind isKindOfClass:[NSString class]] || ![(NSString *)kind isEqualToString:OPDFeedKind]) {
        if (error) *error = OPDErrorMessage(@"更新清单载荷类型不受支持（kind 不匹配）。");
        return nil;
    }
    NSString *session = dict[@"session"];
    if (!OPDIsLowerHex(session, 16)) {
        if (error) *error = OPDErrorMessage(@"更新清单内容校验失败：session 格式无效。");
        return nil;
    }
    NSString *feedId = dict[@"feed_id"];
    if (!OPDIsLowerHex(feedId, 32)) {
        if (error) *error = OPDErrorMessage(@"更新清单内容校验失败：feed_id 格式无效。");
        return nil;
    }
    NSString *generatedAt = dict[@"generated_at"];
    if (!OPDIsSafeText(generatedAt, 1, 64)) {
        if (error) *error = OPDErrorMessage(@"更新清单内容校验失败：generated_at 格式无效。");
        return nil;
    }
    NSString *release = dict[@"release"];
    if (!OPDIsSafeText(release, 1, 64)) {
        if (error) *error = OPDErrorMessage(@"更新清单内容校验失败：release 格式无效。");
        return nil;
    }
    NSString *buildId = dict[@"build_id"];
    if (!OPDIsSafeText(buildId, 1, 128)) {
        if (error) *error = OPDErrorMessage(@"更新清单内容校验失败：build_id 格式无效。");
        return nil;
    }
    NSString *targetSlot = dict[@"target_slot"];
    if (![targetSlot isKindOfClass:[NSString class]] || ![(NSString *)targetSlot isEqualToString:@"next"]) {
        if (error) *error = OPDErrorMessage(@"更新清单目标槽位不是 NEXT，已拒绝（本 App 仅支持更新 NEXT 槽）。");
        return nil;
    }
    NSString *device = dict[@"device"];
    if (![device isKindOfClass:[NSString class]] || ![(NSString *)device isEqualToString:@"OPD2515"]) {
        if (error) *error = OPDErrorMessage(@"更新清单目标设备不是 OPD2515，已拒绝。");
        return nil;
    }
    NSString *bundleSha = dict[@"bundle_sha256"];
    if (!OPDIsLowerHex(bundleSha, 64)) {
        if (error) *error = OPDErrorMessage(@"更新清单内容校验失败：bundle_sha256 格式无效。");
        return nil;
    }
    unsigned long long bundleBytes = 0;
    if (!OPDJSONUnsigned(dict[@"bundle_bytes"], &bundleBytes) || bundleBytes == 0 || bundleBytes > OPDMaxBundleBytes) {
        if (error) *error = OPDErrorMessage(@"更新清单内容校验失败：bundle_bytes 字段无效。");
        return nil;
    }
    NSArray *rawFiles = dict[@"files"];
    if (![rawFiles isKindOfClass:[NSArray class]] || rawFiles.count != 6) {
        if (error) *error = OPDErrorMessage(@"更新清单内容校验失败：文件列表必须恰好包含 6 个更新包文件。");
        return nil;
    }
    NSMutableArray<OPDFileEntry *> *files = [NSMutableArray arrayWithCapacity:6];
    unsigned long long sum = 0;
    for (id rawFile in rawFiles) {
        OPDFileEntry *entry = OPDParseStrictFileEntry(rawFile, error);
        if (entry == nil) return nil;
        [files addObject:entry];
        sum += entry.bytes;
        if (sum > OPDMaxBundleBytes) {
            if (error) *error = OPDErrorMessage(@"更新清单内容校验失败：文件大小总和超出范围。");
            return nil;
        }
    }
    NSArray<NSString *> *requiredNames = OPDRequiredFileNames();
    for (NSUInteger i = 0; i < files.count; i++) {
        if (![files[i].name isEqualToString:requiredNames[i]]) {
            if (error) {
                *error = OPDErrorMessage(@"更新清单内容校验失败：文件列表必须为 6 个指定更新包文件并按名称排序。");
            }
            return nil;
        }
        if (i > 0 && [files[i - 1].name compare:files[i].name] != NSOrderedAscending) {
            if (error) *error = OPDErrorMessage(@"更新清单内容校验失败：文件列表未按名称升序排列。");
            return nil;
        }
    }
    if (sum != bundleBytes) {
        if (error) *error = OPDErrorMessage(@"更新清单内容校验失败：bundle_bytes 与文件大小之和不一致。");
        return nil;
    }
    BOOL dryRun = NO;
    if (!OPDJSONBool(dict[@"dry_run"], &dryRun)) {
        if (error) *error = OPDErrorMessage(@"更新清单内容校验失败：dry_run 必须为布尔值。");
        return nil;
    }
    NSDictionary *applyDict = [dict[@"apply"] isKindOfClass:[NSDictionary class]] ? dict[@"apply"] : nil;
    if (applyDict == nil) {
        if (error) *error = OPDErrorMessage(@"更新清单内容校验失败：缺少 apply 信息。");
        return nil;
    }
    BOOL requiresHost = NO;
    if (!OPDJSONBool(applyDict[@"requires_host"], &requiresHost)) {
        if (error) *error = OPDErrorMessage(@"更新清单内容校验失败：apply.requires_host 必须为布尔值。");
        return nil;
    }
    NSString *rebootMode = applyDict[@"reboot_mode"];
    if (![rebootMode isKindOfClass:[NSString class]] || ![(NSString *)rebootMode isEqualToString:@"android"]) {
        if (error) *error = OPDErrorMessage(@"更新清单重启模式不是 android，已拒绝（本 App 仅支持重启到 ColorOS）。");
        return nil;
    }
    long long ackTimeout = 0;
    if (!OPDJSONInteger(applyDict[@"ack_timeout_s"], &ackTimeout) || ackTimeout < 1 || ackTimeout > 86400) {
        if (error) *error = OPDErrorMessage(@"更新清单内容校验失败：apply.ack_timeout_s 无效。");
        return nil;
    }
    NSArray *rawInstructions = applyDict[@"instructions"];
    if (![rawInstructions isKindOfClass:[NSArray class]] || rawInstructions.count < 1 || rawInstructions.count > 8) {
        if (error) *error = OPDErrorMessage(@"更新清单内容校验失败：apply.instructions 格式无效。");
        return nil;
    }
    NSMutableArray<NSString *> *instructions = [NSMutableArray arrayWithCapacity:rawInstructions.count];
    for (id rawInstruction in rawInstructions) {
        if (!OPDIsSafeText(rawInstruction, 1, 300)) {
            if (error) *error = OPDErrorMessage(@"更新清单内容校验失败：apply.instructions 含非法条目。");
            return nil;
        }
        [instructions addObject:(NSString *)rawInstruction];
    }
    NSArray *rawNotes = dict[@"notes"];
    if (![rawNotes isKindOfClass:[NSArray class]] || rawNotes.count > 8) {
        if (error) *error = OPDErrorMessage(@"更新清单内容校验失败：notes 格式无效。");
        return nil;
    }
    NSMutableArray<NSString *> *notes = [NSMutableArray arrayWithCapacity:rawNotes.count];
    for (id rawNote in rawNotes) {
        if (!OPDIsSafeText(rawNote, 1, 200)) {
            if (error) *error = OPDErrorMessage(@"更新清单内容校验失败：notes 含非法条目。");
            return nil;
        }
        [notes addObject:(NSString *)rawNote];
    }
    NSString *transportNote = dict[@"transport_note"];
    if (!OPDIsSafeText(transportNote, 1, 300)) {
        if (error) *error = OPDErrorMessage(@"更新清单内容校验失败：transport_note 格式无效。");
        return nil;
    }

    // Cross-check the derived digests defined by protocol §3.2.
    NSString *expectedBundleSha = OPDComputeBundleSha256(release, buildId, files);
    if (![expectedBundleSha isEqualToString:bundleSha]) {
        if (error) *error = OPDErrorMessage(@"更新清单内容校验失败：bundle_sha256 与 release/build_id/文件列表不一致。");
        return nil;
    }
    NSString *expectedFeedId = OPDComputeFeedId(session, bundleSha, release, buildId);
    if (![expectedFeedId isEqualToString:feedId]) {
        if (error) *error = OPDErrorMessage(@"更新清单内容校验失败：feed_id 与 session/bundle 信息不一致。");
        return nil;
    }

    OPDFeedPayload *payload = [[OPDFeedPayload alloc] init];
    payload.schema = 1;
    payload.kind = OPDFeedKind;
    payload.session = session;
    payload.feedId = feedId;
    payload.generatedAt = generatedAt;
    payload.releaseTag = release;
    payload.buildId = buildId;
    payload.targetSlot = targetSlot;
    payload.device = device;
    payload.bundleSha256 = bundleSha;
    payload.bundleBytes = bundleBytes;
    payload.files = files;
    payload.dryRun = dryRun;
    OPDFeedApplyInfo *apply = [[OPDFeedApplyInfo alloc] init];
    apply.requiresHost = requiresHost;
    apply.rebootMode = rebootMode;
    apply.ackTimeoutS = (NSInteger)ackTimeout;
    apply.instructions = instructions;
    payload.apply = apply;
    payload.notes = notes;
    payload.transportNote = transportNote;
    return payload;
}

OPDFeedEnvelope *OPDParseAndVerifyFeedEnvelope(NSData *responseData, NSError **error) {
    if (![responseData isKindOfClass:[NSData class]] || responseData.length == 0) {
        if (error) *error = OPDErrorMessage(@"Mac 桥接返回了空的更新清单。请确认更新地址正确并重试。");
        return nil;
    }
    if (responseData.length > OPDMaxFeedResponseBytes) {
        if (error) *error = OPDErrorMessage(@"更新清单响应过大，已拒绝。");
        return nil;
    }
    id parsed = nil;
    NSError *jsonError = nil;
    parsed = [NSJSONSerialization JSONObjectWithData:responseData options:0 error:&jsonError];
    if (![parsed isKindOfClass:[NSDictionary class]]) {
        if (error) {
            *error = OPDErrorMessage(@"更新清单格式无效：Mac 桥接返回的不是 JSON 对象。请确认 Mac 上运行的是 v0.1.6 opd_bridge.py。");
        }
        return nil;
    }
    NSDictionary *wrapper = (NSDictionary *)parsed;

    long long schema = 0;
    if (!OPDJSONInteger(wrapper[@"schema"], &schema) || schema != 1) {
        if (error) *error = OPDErrorMessage(@"更新清单版本不受支持（schema 必须为 1）。");
        return nil;
    }
    NSString *alg = wrapper[@"alg"];
    if (![alg isKindOfClass:[NSString class]] || ![(NSString *)alg isEqualToString:OPDFeedAlgorithm]) {
        if (error) *error = OPDErrorMessage(@"更新清单签名算法不受支持（alg 必须为 ecdsa-p256-sha256-der）。");
        return nil;
    }
    NSString *keyId = wrapper[@"key_id"];
    if (!OPDIsLowerHex(keyId, 16)) {
        if (error) *error = OPDErrorMessage(@"更新清单 key_id 格式无效（需要 16 位小写十六进制）。");
        return nil;
    }
    NSString *publicKeyB64 = wrapper[@"public_key"];
    NSString *payloadB64 = wrapper[@"payload"];
    NSString *signatureB64 = wrapper[@"signature"];
    if (![publicKeyB64 isKindOfClass:[NSString class]] || ![payloadB64 isKindOfClass:[NSString class]]
        || ![signatureB64 isKindOfClass:[NSString class]]) {
        if (error) *error = OPDErrorMessage(@"更新清单格式无效：缺少 public_key/payload/signature 字段。");
        return nil;
    }

    NSError *decodeError = nil;
    NSData *rawPublicKey = OPDStrictBase64Decode(publicKeyB64, 65, &decodeError);
    if (rawPublicKey == nil) {
        if (error) *error = decodeError ?: OPDErrorMessage(@"更新清单公钥不是有效的 Base64 编码。");
        return nil;
    }
    if (!OPDIsValidRawP256PublicKey(rawPublicKey)) {
        if (error) *error = OPDErrorMessage(@"更新清单公钥无效：需要 65 字节未压缩 X9.63 P-256 公钥（0x04 开头）。");
        return nil;
    }
    NSData *payloadBytes = OPDStrictBase64Decode(payloadB64, OPDMaxPayloadBytes, &decodeError);
    if (payloadBytes == nil || payloadBytes.length == 0) {
        if (error) *error = decodeError ?: OPDErrorMessage(@"更新清单 payload 不是有效的 Base64 编码。");
        return nil;
    }
    NSData *signature = OPDStrictBase64Decode(signatureB64, 128, &decodeError);
    if (signature == nil) {
        if (error) *error = decodeError ?: OPDErrorMessage(@"更新清单 signature 不是有效的 Base64 编码。");
        return nil;
    }

    NSString *computedKeyId = OPDKeyIdFromRawPublicKey(rawPublicKey);
    if (![computedKeyId isEqualToString:keyId]) {
        if (error) *error = OPDErrorMessage(@"更新清单公钥标识不匹配（key_id 与公钥不符），已拒绝。");
        return nil;
    }

    NSError *verifyError = nil;
    if (!OPDVerifyECDSAP256SHA256Signature(rawPublicKey, payloadBytes, signature, &verifyError)) {
        if (error) {
            *error = OPDErrorMessage(@"更新清单签名校验失败，已拒绝该清单。请确认 Mac 上运行的是 v0.1.6 opd_bridge.py 并重新复制更新地址。");
        }
        return nil;
    }

    // Only after the signature over the exact payload bytes verifies do we parse the payload.
    NSError *payloadError = nil;
    OPDFeedPayload *payload = OPDParseFeedPayload(payloadBytes, &payloadError);
    if (payload == nil) {
        if (error) *error = payloadError ?: OPDErrorMessage(@"更新清单载荷校验失败。");
        return nil;
    }

    OPDFeedEnvelope *envelope = [[OPDFeedEnvelope alloc] init];
    envelope.rawPublicKey = rawPublicKey;
    envelope.keyId = computedKeyId;
    envelope.fingerprint = OPDFingerprintFromRawPublicKey(rawPublicKey);
    envelope.algorithm = alg;
    envelope.payload = payload;
    return envelope;
}

#pragma mark - Status parsing

static NSArray<OPDFileEntry *> *OPDParseResultFilesLenient(id _Nullable obj) {
    NSMutableArray<OPDFileEntry *> *out = [NSMutableArray array];
    if (![obj isKindOfClass:[NSArray class]]) return out;
    for (id item in (NSArray *)obj) {
        if (![item isKindOfClass:[NSDictionary class]]) continue;
        NSDictionary *dict = (NSDictionary *)item;
        NSString *name = dict[@"name"];
        unsigned long long bytes = 0;
        NSString *sha = dict[@"sha256"];
        if (!OPDIsSafeFileName(name)) continue;
        if (!OPDJSONUnsigned(dict[@"bytes"], &bytes)) continue;
        if (!OPDIsLowerHex(sha, 64)) continue;
        OPDFileEntry *entry = [[OPDFileEntry alloc] init];
        entry.name = name;
        entry.bytes = bytes;
        entry.sha256 = sha;
        [out addObject:entry];
    }
    return out;
}

static OPDStatusResult * _Nullable OPDParseStatusResult(NSDictionary *dict, NSError **error) {
    OPDStatusResult *result = [[OPDStatusResult alloc] init];
    result.coldVerifiedFiles = -1;
    id p17 = dict[@"p17_after_full_sha256"];
    if ([p17 isKindOfClass:[NSString class]] && OPDIsLowerHex(p17, 64)) result.p17AfterFullSha256 = p17;
    id backup = dict[@"backup_sha256"];
    if ([backup isKindOfClass:[NSString class]] && OPDIsLowerHex(backup, 64)) result.backupSha256 = backup;
    long long cold = 0;
    if (OPDJSONInteger(dict[@"cold_verified_files"], &cold) && cold >= 0 && cold <= 64) {
        result.coldVerifiedFiles = (NSInteger)cold;
    }
    id slot = dict[@"slot"];
    if ([slot isKindOfClass:[NSString class]] && OPDIsSafeText(slot, 1, 32)) result.slot = (NSString *)slot;
    result.files = OPDParseResultFilesLenient(dict[@"files"]);
    (void)error;
    return result;
}

OPDStatus *OPDParseStatusDictionary(NSDictionary *dict, NSError **error) {
    if (![dict isKindOfClass:[NSDictionary class]]) {
        if (error) *error = OPDErrorMessage(@"Mac 桥接状态不是有效的 JSON 对象。");
        return nil;
    }
    BOOL ok = NO;
    if (!OPDJSONBool(dict[@"ok"], &ok) || !ok) {
        if (error) *error = OPDErrorMessage(@"Mac 桥接状态无效（ok 不为 true）。");
        return nil;
    }
    NSString *feedId = dict[@"feed_id"];
    if (!OPDIsLowerHex(feedId, 32)) {
        if (error) *error = OPDErrorMessage(@"Mac 桥接状态缺少有效的 feed_id。");
        return nil;
    }
    NSString *phase = dict[@"phase"];
    if (!OPDIsSafeText(phase, 1, 32)) {
        if (error) *error = OPDErrorMessage(@"Mac 桥接状态缺少有效的 phase 字段。");
        return nil;
    }
    OPDStatus *status = [[OPDStatus alloc] init];
    status.ok = YES;
    status.feedId = feedId;
    status.session = OPDStringOrEmpty(dict[@"session"], 64);
    status.phase = phase;
    status.message = OPDStringOrEmpty(dict[@"message"], 1000);
    status.releaseTag = OPDStringOrEmpty(dict[@"release"], 64);
    status.buildId = OPDStringOrEmpty(dict[@"build_id"], 128);
    status.targetSlot = OPDStringOrEmpty(dict[@"target_slot"], 32);
    status.bundleSha256 = [dict[@"bundle_sha256"] isKindOfClass:[NSString class]] ? dict[@"bundle_sha256"] : @"";
    unsigned long long bundleBytes = 0;
    if (OPDJSONUnsigned(dict[@"bundle_bytes"], &bundleBytes)) status.bundleBytes = bundleBytes;
    BOOL dryRun = NO;
    if (OPDJSONBool(dict[@"dry_run"], &dryRun)) status.dryRun = dryRun;
    if ([dict[@"accepted_at"] isKindOfClass:[NSString class]]) status.acceptedAt = OPDStringOrEmpty(dict[@"accepted_at"], 64);
    if ([dict[@"started_at"] isKindOfClass:[NSString class]]) status.startedAt = OPDStringOrEmpty(dict[@"started_at"], 64);
    if ([dict[@"finished_at"] isKindOfClass:[NSString class]]) status.finishedAt = OPDStringOrEmpty(dict[@"finished_at"], 64);
    if ([dict[@"updated_at"] isKindOfClass:[NSString class]]) status.updatedAt = OPDStringOrEmpty(dict[@"updated_at"], 64);
    if ([dict[@"ack"] isKindOfClass:[NSDictionary class]]) status.ack = dict[@"ack"];
    BOOL canApply = NO;
    if (OPDJSONBool(dict[@"can_apply"], &canApply)) status.canApply = canApply;

    NSDictionary *progress = [dict[@"progress"] isKindOfClass:[NSDictionary class]] ? dict[@"progress"] : nil;
    if (progress != nil) {
        status.hasProgress = YES;
        long long step = 0, total = 0;
        if (OPDJSONInteger(progress[@"step"], &step) && step >= 0 && step <= 1000) status.progressStep = (NSInteger)step;
        if (OPDJSONInteger(progress[@"total"], &total) && total >= 0 && total <= 1000) status.progressTotal = (NSInteger)total;
        status.progressLabel = OPDStringOrEmpty(progress[@"label"], 300);
    }

    if ([dict[@"result"] isKindOfClass:[NSDictionary class]]) {
        status.result = OPDParseStatusResult((NSDictionary *)dict[@"result"], NULL);
    }
    NSMutableArray<NSString *> *steps = [NSMutableArray array];
    if ([dict[@"next_steps"] isKindOfClass:[NSArray class]]) {
        for (id item in (NSArray *)dict[@"next_steps"]) {
            if ([item isKindOfClass:[NSString class]] && OPDIsSafeText(item, 1, 300) && steps.count < 16) {
                [steps addObject:(NSString *)item];
            }
        }
    }
    status.nextSteps = steps;
    return status;
}

OPDStatus *OPDParseStatusData(NSData *responseData, NSError **error) {
    if (![responseData isKindOfClass:[NSData class]] || responseData.length == 0) {
        if (error) *error = OPDErrorMessage(@"Mac 桥接返回了空的状态响应。");
        return nil;
    }
    if (responseData.length > OPDMaxStatusResponseBytes) {
        if (error) *error = OPDErrorMessage(@"Mac 桥接状态响应过大，已拒绝。");
        return nil;
    }
    id parsed = [NSJSONSerialization JSONObjectWithData:responseData options:0 error:nil];
    if (![parsed isKindOfClass:[NSDictionary class]]) {
        if (error) *error = OPDErrorMessage(@"Mac 桥接状态不是有效的 JSON，请确认运行的是 v0.1.6 opd_bridge.py。");
        return nil;
    }
    return OPDParseStatusDictionary((NSDictionary *)parsed, error);
}

#pragma mark - Ack parsing and power safety policy

OPDAckResponse *OPDParseAckResponse(NSDictionary *json, NSString *expectedFeedId, NSError **error) {
    if (![json isKindOfClass:[NSDictionary class]]) {
        if (error) *error = OPDErrorMessage(@"Mac 桥接确认回执不是有效的 JSON 对象。");
        return nil;
    }
    BOOL ok = NO, accepted = NO, duplicate = NO, dryRun = NO, reboot = NO;
    if (!OPDJSONBool(json[@"ok"], &ok) || !OPDJSONBool(json[@"accepted"], &accepted)
        || !OPDJSONBool(json[@"duplicate"], &duplicate) || !OPDJSONBool(json[@"dry_run"], &dryRun)
        || !OPDJSONBool(json[@"reboot"], &reboot)) {
        if (error) {
            *error = OPDErrorMessage(@"Mac 桥接确认回执格式无效（缺少 ok/accepted/duplicate/dry_run/reboot 布尔字段）。请确认运行的是 v0.1.6 opd_bridge.py。");
        }
        return nil;
    }
    if (!ok || !accepted) {
        NSString *serverMessage = [json[@"message"] isKindOfClass:[NSString class]] ? json[@"message"] : nil;
        if ([json[@"error"] isKindOfClass:[NSString class]]) serverMessage = json[@"error"];
        if (serverMessage.length > 0) {
            if (error) {
                *error = OPDErrorMessage([NSString stringWithFormat:@"Mac 桥接未接受确认：%@", OPDStringOrEmpty(serverMessage, 200)]);
            }
        } else if (error) {
            *error = OPDErrorMessage(@"Mac 桥接未接受本次确认请求。");
        }
        return nil;
    }
    NSString *feedId = json[@"feed_id"];
    if (![feedId isKindOfClass:[NSString class]] || ![expectedFeedId isKindOfClass:[NSString class]]
        || ![(NSString *)feedId isEqualToString:expectedFeedId]) {
        if (error) *error = OPDErrorMessage(@"确认回执与当前更新清单不匹配（feed_id 不一致），已忽略。请重新检查更新。");
        return nil;
    }
    NSInteger ackTimeout = 0;
    long long timeoutValue = 0;
    if (OPDJSONInteger(json[@"ack_timeout_s"], &timeoutValue) && timeoutValue >= 0 && timeoutValue <= 86400) {
        ackTimeout = (NSInteger)timeoutValue;
    }
    OPDStatus *status = nil;
    if (json[@"status"] != nil && json[@"status"] != [NSNull null]) {
        if (![json[@"status"] isKindOfClass:[NSDictionary class]]) {
            if (error) *error = OPDErrorMessage(@"确认回执中的 status 字段格式无效。");
            return nil;
        }
        NSError *statusError = nil;
        status = OPDParseStatusDictionary((NSDictionary *)json[@"status"], &statusError);
        if (status == nil) {
            if (error) *error = statusError ?: OPDErrorMessage(@"确认回执中的 status 字段无效。");
            return nil;
        }
        if (![status.feedId isEqualToString:expectedFeedId]) {
            if (error) *error = OPDErrorMessage(@"确认回执中的会话状态与当前更新清单不一致，已忽略。");
            return nil;
        }
    }
    OPDAckResponse *response = [[OPDAckResponse alloc] init];
    response.ok = ok;
    response.accepted = accepted;
    response.duplicate = duplicate;
    response.dryRun = dryRun;
    response.reboot = reboot;
    response.feedId = (NSString *)feedId;
    response.applyId = OPDStringOrEmpty(json[@"apply_id"], 64);
    response.ackTimeoutS = ackTimeout;
    response.message = OPDStringOrEmpty(json[@"message"], 500);
    response.status = status;
    return response;
}

BOOL OPDShouldInvokePower(NSInteger httpStatus,
                          NSDictionary *ackJSON,
                          NSString *expectedFeedId,
                          BOOL feedDryRun) {
    // Fail closed: every condition must hold, and dry_run must be an explicit JSON false.
    if (httpStatus != 200) return NO;
    if (feedDryRun) return NO;
    if (![expectedFeedId isKindOfClass:[NSString class]] || expectedFeedId.length != 32) return NO;
    if (![ackJSON isKindOfClass:[NSDictionary class]]) return NO;
    BOOL ok = NO, accepted = NO, reboot = NO, dryRun = YES;
    if (!OPDJSONBool(ackJSON[@"ok"], &ok) || !ok) return NO;
    if (!OPDJSONBool(ackJSON[@"accepted"], &accepted) || !accepted) return NO;
    if (!OPDJSONBool(ackJSON[@"reboot"], &reboot) || !reboot) return NO;
    if (!OPDJSONBool(ackJSON[@"dry_run"], &dryRun)) return NO; // missing/non-bool => do not reboot
    if (dryRun) return NO;
    id feedId = ackJSON[@"feed_id"];
    if (![feedId isKindOfClass:[NSString class]] || ![(NSString *)feedId isEqualToString:expectedFeedId]) return NO;
    return YES;
}

NSData *OPDBuildAckBody(OPDFeedPayload *payload, OPDDeviceAckInfo *device, NSError **error) {
    if (payload == nil || device == nil) {
        if (error) *error = OPDErrorMessage(@"无法生成确认请求：缺少更新清单或本机信息。");
        return nil;
    }
    if (!OPDIsLowerHex(payload.feedId, 32) || !OPDIsLowerHex(payload.bundleSha256, 64)) {
        if (error) *error = OPDErrorMessage(@"无法生成确认请求：更新清单标识无效。");
        return nil;
    }
    NSString *(^clean)(NSString *, NSUInteger) = ^NSString *(NSString *value, NSUInteger maxLength) {
        if (![value isKindOfClass:[NSString class]]) return @"unknown";
        NSString *trimmed = OPDTrimmed(value);
        if (trimmed.length == 0) return @"unknown";
        if (trimmed.length > maxLength) trimmed = [trimmed substringToIndex:maxLength];
        return trimmed;
    };
    NSDictionary *body = @{
        @"schema": @1,
        @"feed_id": payload.feedId,
        @"bundle_sha256": payload.bundleSha256,
        @"app": @{
            @"bundle_id": OPDAppBundleIdentifier,
            @"version": OPDAppVersion,
            @"build": OPDAppBuild,
        },
        @"device": @{
            @"os_version": clean(device.osVersion, 32),
            @"os_build": clean(device.osBuild, 32),
            @"kernel_build_id": clean(device.kernelBuildId, 128),
            @"boot": clean(device.boot, 32),
            @"power_available": @(device.powerAvailable),
        },
    };
    NSError *jsonError = nil;
    NSData *data = [NSJSONSerialization dataWithJSONObject:body options:0 error:&jsonError];
    if (data == nil) {
        if (error) *error = OPDErrorMessage(@"无法序列化确认请求。");
        return nil;
    }
    if (data.length > 16384) {
        if (error) *error = OPDErrorMessage(@"确认请求超出 16 KiB 限制。");
        return nil;
    }
    return data;
}

BOOL OPDPhaseAllowsPolling(NSString *phase) {
    if (![phase isKindOfClass:[NSString class]]) return NO;
    return [phase isEqualToString:@"accepted"]
        || [phase isEqualToString:@"waiting_device"]
        || [phase isEqualToString:@"applying"];
}

BOOL OPDPhaseIsTerminal(NSString *phase) {
    if (![phase isKindOfClass:[NSString class]]) return NO;
    return [phase isEqualToString:@"applied"]
        || [phase isEqualToString:@"failed"]
        || [phase isEqualToString:@"timeout"]
        || [phase isEqualToString:@"dry_run"];
}
