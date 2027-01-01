// SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
#import "OPDNoRedirectDelegate.h"

@implementation OPDNoRedirectDelegate

- (void)URLSession:(NSURLSession *)session
              task:(NSURLSessionTask *)task
willPerformHTTPRedirection:(NSHTTPURLResponse *)response
        newRequest:(NSURLRequest *)request
 completionHandler:(void (^)(NSURLRequest * _Nullable))completionHandler {
    (void)session;
    (void)task;
    (void)response;
    (void)request;
    // Do not follow redirects: the feed URL contains an unguessable bridge token.
    completionHandler(nil);
}

@end
