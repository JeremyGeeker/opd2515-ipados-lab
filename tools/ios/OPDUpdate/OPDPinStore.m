// SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
#import "OPDPinStore.h"
#import "OPDCrypto.h"

static NSString *const OPDPinStoreDefaultsKey = @"org.unixnu.opdupdate.pinnedKeys.v1";

@interface OPDPinStore ()
@property (nonatomic, strong) NSUserDefaults *defaults;
@end

@implementation OPDPinStore

- (instancetype)init {
    return [self initWithUserDefaults:[NSUserDefaults standardUserDefaults]];
}

- (instancetype)initWithUserDefaults:(NSUserDefaults *)defaults {
    self = [super init];
    if (self) {
        _defaults = defaults ?: [NSUserDefaults standardUserDefaults];
    }
    return self;
}

- (NSString *)normalizedOrigin:(NSString *)origin {
    if (![origin isKindOfClass:[NSString class]]) return @"";
    return [origin stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]].lowercaseString;
}

- (NSDictionary<NSString *, NSString *> *)pinnedEntries {
    id raw = [self.defaults objectForKey:OPDPinStoreDefaultsKey];
    if (![raw isKindOfClass:[NSDictionary class]]) return @{};
    NSMutableDictionary<NSString *, NSString *> *out = [NSMutableDictionary dictionary];
    for (id key in (NSDictionary *)raw) {
        id value = ((NSDictionary *)raw)[key];
        if ([key isKindOfClass:[NSString class]] && [value isKindOfClass:[NSString class]] && [(NSString *)key length] > 0) {
            out[key] = value;
        }
    }
    return out;
}

- (OPDPinState)pinStateForOrigin:(NSString *)origin rawKey:(NSData **)outRawKey {
    if (outRawKey) *outRawKey = nil;
    NSString *key = [self normalizedOrigin:origin];
    if (key.length == 0) return OPDPinStateNone;
    NSDictionary<NSString *, NSString *> *entries = [self pinnedEntries];
    NSString *encoded = entries[key];
    if (encoded == nil) return OPDPinStateNone;
    NSError *decodeError = nil;
    NSData *raw = OPDStrictBase64Decode(encoded, 65, &decodeError);
    if (raw == nil || !OPDIsValidRawP256PublicKey(raw)) {
        return OPDPinStateCorrupt;
    }
    if (outRawKey) *outRawKey = raw;
    return OPDPinStateValid;
}

- (BOOL)pinRawKey:(NSData *)rawKey forOrigin:(NSString *)origin {
    NSString *key = [self normalizedOrigin:origin];
    if (key.length == 0) return NO;
    if (!OPDIsValidRawP256PublicKey(rawKey)) return NO;
    NSMutableDictionary<NSString *, NSString *> *entries = [[self pinnedEntries] mutableCopy];
    entries[key] = [rawKey base64EncodedStringWithOptions:0];
    [self.defaults setObject:[entries copy] forKey:OPDPinStoreDefaultsKey];
    return YES;
}

- (void)removePinForOrigin:(NSString *)origin {
    NSString *key = [self normalizedOrigin:origin];
    if (key.length == 0) return;
    NSMutableDictionary<NSString *, NSString *> *entries = [[self pinnedEntries] mutableCopy];
    if (entries[key] == nil) return;
    [entries removeObjectForKey:key];
    if (entries.count == 0) {
        [self.defaults removeObjectForKey:OPDPinStoreDefaultsKey];
    } else {
        [self.defaults setObject:[entries copy] forKey:OPDPinStoreDefaultsKey];
    }
}

- (void)removeAllPins {
    [self.defaults removeObjectForKey:OPDPinStoreDefaultsKey];
}

@end
