// SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
#import "OPDBridgeClient.h"
#import "OPDCrypto.h"
#import "OPDNoRedirectDelegate.h"

static const NSUInteger OPDMaxFeedBytes = 1024 * 1024;
static const NSUInteger OPDMaxSmallResponseBytes = 256 * 1024;

@interface OPDBridgeClient ()
@property (nonatomic, strong) NSURLSession *session;
@end

@implementation OPDBridgeClient

- (instancetype)init {
    self = [super init];
    if (self) {
        NSURLSessionConfiguration *cfg = [NSURLSessionConfiguration ephemeralSessionConfiguration];
        cfg.timeoutIntervalForRequest = 8.0;
        cfg.timeoutIntervalForResource = 20.0;
        cfg.waitsForConnectivity = NO;
        cfg.HTTPShouldSetCookies = NO;
        cfg.HTTPCookieAcceptPolicy = NSHTTPCookieAcceptPolicyNever;
        cfg.URLCache = nil;
        cfg.connectionProxyDictionary = @{};
        OPDNoRedirectDelegate *delegate = [[OPDNoRedirectDelegate alloc] init];
        _session = [NSURLSession sessionWithConfiguration:cfg delegate:delegate delegateQueue:nil];
    }
    return self;
}

- (NSURLRequest *)requestForURL:(NSURL *)url
                         method:(NSString *)method
                           body:(NSData * _Nullable)body
                        timeout:(NSTimeInterval)timeout {
    NSMutableURLRequest *request = [NSMutableURLRequest requestWithURL:url
                                                           cachePolicy:NSURLRequestReloadIgnoringLocalCacheData
                                                       timeoutInterval:timeout];
    request.HTTPMethod = method;
    [request setValue:@"application/json" forHTTPHeaderField:@"Accept"];
    [request setValue:@"no-cache" forHTTPHeaderField:@"Cache-Control"];
    request.HTTPShouldHandleCookies = NO;
    if (body != nil) {
        request.HTTPBody = body;
        [request setValue:@"application/json" forHTTPHeaderField:@"Content-Type"];
    }
    return request;
}

- (void)sendRequest:(NSURLRequest *)request
           maxBytes:(NSUInteger)maxBytes
         completion:(OPDBridgeHTTPCompletion)completion {
    NSURLSessionDataTask *task = [self.session dataTaskWithRequest:request
                                                 completionHandler:^(NSData *data, NSURLResponse *response, NSError *error) {
        NSHTTPURLResponse *http = [response isKindOfClass:[NSHTTPURLResponse class]] ? (NSHTTPURLResponse *)response : nil;
        if (error != nil) {
            dispatch_async(dispatch_get_main_queue(), ^{
                completion(nil, 0, error);
            });
            return;
        }
        if (http == nil) {
            dispatch_async(dispatch_get_main_queue(), ^{
                completion(nil, 0, OPDErrorMessage(@"Mac 桥接未返回 HTTP 响应，请确认更新地址正确。"));
            });
            return;
        }
        NSData *body = data ?: [NSData data];
        if (body.length > maxBytes) {
            dispatch_async(dispatch_get_main_queue(), ^{
                completion(nil, http.statusCode, OPDErrorMessage(@"Mac 桥接响应过大，已拒绝。"));
            });
            return;
        }
        dispatch_async(dispatch_get_main_queue(), ^{
            completion(body, http.statusCode, nil);
        });
    }];
    [task resume];
}

- (void)fetchFeedForEndpoint:(OPDBridgeEndpoint *)endpoint completion:(OPDBridgeHTTPCompletion)completion {
    NSURLRequest *request = [self requestForURL:endpoint.feedURL method:@"GET" body:nil timeout:6.0];
    [self sendRequest:request maxBytes:OPDMaxFeedBytes completion:completion];
}

- (void)fetchStatusForEndpoint:(OPDBridgeEndpoint *)endpoint completion:(OPDBridgeHTTPCompletion)completion {
    NSURLRequest *request = [self requestForURL:endpoint.statusURL method:@"GET" body:nil timeout:6.0];
    [self sendRequest:request maxBytes:OPDMaxSmallResponseBytes completion:completion];
}

- (void)postAckForEndpoint:(OPDBridgeEndpoint *)endpoint
                      body:(NSData *)body
                completion:(OPDBridgeHTTPCompletion)completion {
    NSURLRequest *request = [self requestForURL:endpoint.ackURL method:@"POST" body:body timeout:15.0];
    [self sendRequest:request maxBytes:OPDMaxSmallResponseBytes completion:completion];
}

@end
