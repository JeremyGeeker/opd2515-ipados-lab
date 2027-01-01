// SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
// OPDUpdate — refuses HTTP redirects so a bridge token in the URL is never forwarded elsewhere.
#import <Foundation/Foundation.h>

NS_ASSUME_NONNULL_BEGIN

@interface OPDNoRedirectDelegate : NSObject <NSURLSessionTaskDelegate>
@end

NS_ASSUME_NONNULL_END
