// SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
// OPDUpdate — TOFU pin store: origin (scheme://host:port) -> raw X9.63 public key (base64).
#import <Foundation/Foundation.h>

NS_ASSUME_NONNULL_BEGIN

typedef NS_ENUM(NSInteger, OPDPinState) {
    OPDPinStateNone = 0,     // no pin stored for this origin
    OPDPinStateValid = 1,    // stored raw 65-byte key decoded successfully
    OPDPinStateCorrupt = 2,  // a pin exists but is not a valid raw P-256 key -> require reset
};

@interface OPDPinStore : NSObject
- (instancetype)initWithUserDefaults:(NSUserDefaults *)defaults NS_DESIGNATED_INITIALIZER;
- (instancetype)init;

- (OPDPinState)pinStateForOrigin:(NSString *)origin rawKey:(NSData * _Nullable * _Nullable)outRawKey;
- (BOOL)pinRawKey:(NSData *)rawKey forOrigin:(NSString *)origin;
- (void)removePinForOrigin:(NSString *)origin;
- (void)removeAllPins;
- (NSDictionary<NSString *, NSString *> *)pinnedEntries;
@end

NS_ASSUME_NONNULL_END
