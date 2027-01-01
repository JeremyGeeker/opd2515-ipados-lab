// SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
// OPDUpdate — HTTP client for the Mac bridge routes under /u/<token>/ only:
// GET feed.json, GET status, POST ack. No cookies, no cache, no redirects, no token headers.
#import <Foundation/Foundation.h>
#import "OPDFeed.h"

NS_ASSUME_NONNULL_BEGIN

typedef void (^OPDBridgeHTTPCompletion)(NSData * _Nullable data, NSInteger httpStatus, NSError * _Nullable error);

@interface OPDBridgeClient : NSObject
- (void)fetchFeedForEndpoint:(OPDBridgeEndpoint *)endpoint completion:(OPDBridgeHTTPCompletion)completion;
- (void)fetchStatusForEndpoint:(OPDBridgeEndpoint *)endpoint completion:(OPDBridgeHTTPCompletion)completion;
- (void)postAckForEndpoint:(OPDBridgeEndpoint *)endpoint
                      body:(NSData *)body
                completion:(OPDBridgeHTTPCompletion)completion;
@end

NS_ASSUME_NONNULL_END
