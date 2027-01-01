// SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
#import "OPDHwInfo.h"
#import "OPDCrypto.h"

static BOOL OPDHWJSONBool(id obj, BOOL *out) {
    if (![obj isKindOfClass:[NSNumber class]]) return NO;
    if (CFGetTypeID((__bridge CFTypeRef)obj) != CFBooleanGetTypeID()) return NO;
    if (out) *out = [(NSNumber *)obj boolValue];
    return YES;
}

/// opd-debugd emits battery flags (valid/charging/usb_online/charge_limit_paused) as JSON
/// numbers 0/1 because `@(intExpression)` boxes an integer, while ok/power_available are
/// real booleans. Accept a JSON bool OR the integer/number 0/1 for battery flags only.
static BOOL OPDHWTolerantBool(id obj, BOOL *out) {
    if (OPDHWJSONBool(obj, out)) return YES;
    if (![obj isKindOfClass:[NSNumber class]]) return NO;
    double value = [(NSNumber *)obj doubleValue];
    if (!isfinite(value) || (value != 0.0 && value != 1.0)) return NO;
    if (out) *out = (value == 1.0);
    return YES;
}

static NSString *OPDHWString(NSDictionary *dict, NSString *key, NSString *fallback) {
    id value = dict[key];
    if (![value isKindOfClass:[NSString class]]) return fallback;
    NSString *text = (NSString *)value;
    return text.length ? text : fallback;
}

/// Parses "key=value key2=value2 ..." tokens (kern.opd2515.build_info). Values never contain
/// whitespace for the keys we care about; "built=Dec 21 2026_..." is intentionally ignored.
static NSDictionary<NSString *, NSString *> *OPDHWParseBuildTokens(NSString *raw) {
    NSMutableDictionary<NSString *, NSString *> *out = [NSMutableDictionary dictionary];
    if (![raw isKindOfClass:[NSString class]] || raw.length == 0) return out;
    NSCharacterSet *ws = [NSCharacterSet whitespaceAndNewlineCharacterSet];
    for (NSString *token in [raw componentsSeparatedByCharactersInSet:ws]) {
        NSRange eq = [token rangeOfString:@"="];
        if (eq.location == NSNotFound || eq.location == 0) continue;
        NSString *key = [token substringToIndex:eq.location];
        NSString *value = [token substringFromIndex:eq.location + 1];
        if (key.length && value.length && out[key] == nil) {
            out[key] = value;
        }
    }
    return out;
}

@implementation OPDDeviceAckInfo
@end

OPDDeviceAckInfo *OPDFallbackDeviceAckInfo(NSString *osVersion) {
    OPDDeviceAckInfo *info = [[OPDDeviceAckInfo alloc] init];
    info.osVersion = osVersion.length ? osVersion : @"unknown";
    info.osBuild = @"unknown";
    info.kernelBuildId = @"unknown";
    info.boot = @"unknown";
    info.powerAvailable = NO;
    return info;
}

@implementation OPDHwSnapshot

- (OPDDeviceAckInfo *)deviceAckInfoWithFallbackOSVersion:(NSString *)fallbackOSVersion {
    OPDDeviceAckInfo *info = [[OPDDeviceAckInfo alloc] init];
    info.osVersion = self.osVersion.length ? self.osVersion : (fallbackOSVersion.length ? fallbackOSVersion : @"unknown");
    info.osBuild = self.osBuild.length ? self.osBuild : @"unknown";
    info.kernelBuildId = self.kernelBuildId.length ? self.kernelBuildId : @"unknown";
    info.boot = self.boot.length ? self.boot : @"unknown";
    info.powerAvailable = self.powerAvailable;
    return info;
}

@end

OPDHwSnapshot *OPDParseHwInfoJSON(NSDictionary *json, NSError **error) {
    if (![json isKindOfClass:[NSDictionary class]]) {
        if (error) *error = OPDErrorMessage(@"opd-debugd 返回的本机状态不是有效 JSON。");
        return nil;
    }
    BOOL ok = NO;
    if (!OPDHWJSONBool(json[@"ok"], &ok) || !ok) {
        if (error) *error = OPDErrorMessage(@"opd-debugd 返回的本机状态无效（ok 不为 true）。");
        return nil;
    }
    OPDHwSnapshot *snap = [[OPDHwSnapshot alloc] init];
    NSDictionary *os = [json[@"os"] isKindOfClass:[NSDictionary class]] ? json[@"os"] : @{};
    NSDictionary *build = [json[@"build"] isKindOfClass:[NSDictionary class]] ? json[@"build"] : @{};
    NSDictionary *battery = [json[@"battery"] isKindOfClass:[NSDictionary class]] ? json[@"battery"] : @{};
    NSString *rawBuildInfo = [json[@"build_info"] isKindOfClass:[NSString class]] ? json[@"build_info"] : @"";
    NSDictionary<NSString *, NSString *> *tokens = OPDHWParseBuildTokens(rawBuildInfo);

    NSString *osVersion = OPDHWString(os, @"product_version", @"");
    NSString *osBuild = OPDHWString(os, @"build_version", @"");
    snap.osVersion = osVersion;
    snap.osBuild = osBuild;

    NSString *buildId = OPDHWString(build, @"build_id", tokens[@"build_id"] ?: @"");
    NSString *boot = OPDHWString(build, @"boot", tokens[@"boot"] ?: @"");
    NSString *slot = OPDHWString(build, @"slot", tokens[@"slot"] ?: @"");
    NSString *release = OPDHWString(build, @"release", @"");
    if (release.length == 0) release = OPDHWString(build, @"rel", @"");
    if (release.length == 0) release = tokens[@"release"] ?: @"";
    NSString *git = OPDHWString(build, @"git", tokens[@"git"] ?: @"");
    snap.kernelBuildId = buildId;
    snap.boot = boot;
    snap.slot = slot;
    snap.releaseTag = release;
    snap.gitSha = git;

    BOOL power = NO;
    if (!OPDHWJSONBool(json[@"power_available"], &power)) {
        if (error) *error = OPDErrorMessage(@"opd-debugd 返回的本机状态缺少 power_available 字段。");
        return nil;
    }
    snap.powerAvailable = power;

    BOOL batteryValid = NO;
    OPDHWTolerantBool(battery[@"valid"], &batteryValid);
    snap.batteryValid = batteryValid;
    if (batteryValid) {
        id soc = battery[@"soc_pct"];
        snap.batterySocPct = [soc isKindOfClass:[NSNumber class]] ? [soc integerValue] : 0;
        BOOL charging = NO, usb = NO, limitPaused = NO;
        OPDHWTolerantBool(battery[@"charging"], &charging);
        OPDHWTolerantBool(battery[@"usb_online"], &usb);
        OPDHWTolerantBool(battery[@"charge_limit_paused"], &limitPaused);
        snap.batteryCharging = charging;
        snap.batteryUsbOnline = usb;
        snap.batteryChargeLimitPaused = limitPaused;
        id temp = battery[@"temp_c"];
        snap.batteryTempC = [temp isKindOfClass:[NSNumber class]] ? [temp doubleValue] : 0.0;
    }
    return snap;
}
