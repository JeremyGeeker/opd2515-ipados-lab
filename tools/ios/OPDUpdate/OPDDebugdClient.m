// SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
#import "OPDDebugdClient.h"
#import "OPDFeed.h"
#import "OPDCrypto.h"
#import "OPDNoRedirectDelegate.h"

static NSString *const OPDDebugdBaseURLString = @"http://127.0.0.1:2727";

static BOOL OPDDebugdBool(id _Nullable obj, BOOL * _Nullable out) {
    if (![obj isKindOfClass:[NSNumber class]]) return NO;
    if (CFGetTypeID((__bridge CFTypeRef)obj) != CFBooleanGetTypeID()) return NO;
    if (out) *out = [(NSNumber *)obj boolValue];
    return YES;
}

static NSString *OPDDebugdSanitizedServerError(NSDictionary * _Nullable json) {
    id raw = json[@"error"];
    if (![raw isKindOfClass:[NSString class]]) return @"";
    NSString *text = (NSString *)raw;
    NSMutableString *out = [NSMutableString string];
    for (NSUInteger i = 0; i < text.length && out.length < 200; i++) {
        unichar c = [text characterAtIndex:i];
        if (c == '\n' || c == '\r' || c == '\t') c = ' ';
        if (c < 0x20 || c == 0x7F) continue;
        [out appendFormat:@"%C", c];
    }
    return out;
}

@interface OPDDebugdClient ()
@property (nonatomic, strong) NSURLSession *session;
@property (nonatomic, assign) NSInteger cachedHeaderIndex; // -1 unknown, 0 new, 1 legacy
@property (nonatomic, copy, readwrite, nullable) NSString *acceptedClientHeader;
@end

@implementation OPDDebugdClient

+ (instancetype)sharedClient {
    static OPDDebugdClient *shared = nil;
    static dispatch_once_t onceToken;
    dispatch_once(&onceToken, ^{
        shared = [[OPDDebugdClient alloc] init];
    });
    return shared;
}

- (instancetype)init {
    self = [super init];
    if (self) {
        _cachedHeaderIndex = -1;
        NSURLSessionConfiguration *cfg = [NSURLSessionConfiguration ephemeralSessionConfiguration];
        cfg.timeoutIntervalForRequest = 5.0;
        cfg.timeoutIntervalForResource = 8.0;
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

- (NSArray<NSString *> *)candidateHeaders {
    return @[OPDDebugdClientHeaderNew, OPDDebugdClientHeaderLegacy];
}

- (NSURLRequest *)buildRequestForPath:(NSString *)path
                               method:(NSString *)method
                                 body:(NSData * _Nullable)body
                              confirm:(BOOL)confirm
                          headerIndex:(NSInteger)index
                              timeout:(NSTimeInterval)timeout {
    NSURL *url = [NSURL URLWithString:[OPDDebugdBaseURLString stringByAppendingString:path]];
    NSMutableURLRequest *request = [NSMutableURLRequest requestWithURL:url
                                                           cachePolicy:NSURLRequestReloadIgnoringLocalCacheData
                                                       timeoutInterval:timeout];
    request.HTTPMethod = method;
    [request setValue:self.candidateHeaders[index] forHTTPHeaderField:@"X-OPD-Client"];
    [request setValue:@"application/json" forHTTPHeaderField:@"Accept"];
    if (confirm) {
        [request setValue:@"1" forHTTPHeaderField:@"X-OPD-Confirm"];
    }
    if (body != nil) {
        request.HTTPBody = body;
        [request setValue:@"application/json" forHTTPHeaderField:@"Content-Type"];
    }
    return request;
}

typedef void (^OPDDebugdRawCompletion)(NSHTTPURLResponse * _Nullable response,
                                       NSDictionary * _Nullable json,
                                       NSError * _Nullable error);

- (void)sendPath:(NSString *)path
          method:(NSString *)method
            body:(NSData * _Nullable)body
         confirm:(BOOL)confirm
     headerIndex:(NSInteger)index
   allowFallback:(BOOL)allowFallback
         timeout:(NSTimeInterval)timeout
      completion:(OPDDebugdRawCompletion)completion {
    NSURLRequest *request = [self buildRequestForPath:path method:method body:body confirm:confirm headerIndex:index timeout:timeout];
    NSURLSessionDataTask *task = [self.session dataTaskWithRequest:request
                                                 completionHandler:^(NSData *data, NSURLResponse *response, NSError *error) {
        NSHTTPURLResponse *http = [response isKindOfClass:[NSHTTPURLResponse class]] ? (NSHTTPURLResponse *)response : nil;
        if (error != nil) {
            dispatch_async(dispatch_get_main_queue(), ^{
                completion(http, nil, error);
            });
            return;
        }
        NSDictionary *json = nil;
        if (data.length > 0) {
            id parsed = [NSJSONSerialization JSONObjectWithData:data options:0 error:nil];
            if ([parsed isKindOfClass:[NSDictionary class]]) json = (NSDictionary *)parsed;
        }
        if (http.statusCode == 401 && allowFallback) {
            NSInteger other = (index == 0) ? 1 : 0;
            [self sendPath:path method:method body:body confirm:confirm headerIndex:other allowFallback:NO timeout:timeout completion:completion];
            return;
        }
        dispatch_async(dispatch_get_main_queue(), ^{
            if (http.statusCode == 200) {
                BOOL ok = NO;
                if (OPDDebugdBool(json[@"ok"], &ok) && ok) {
                    self.cachedHeaderIndex = index;
                    self.acceptedClientHeader = self.candidateHeaders[index];
                }
            }
            completion(http, json, nil);
        });
    }];
    [task resume];
}

- (void)performPath:(NSString *)path
             method:(NSString *)method
               body:(NSData * _Nullable)body
            confirm:(BOOL)confirm
            timeout:(NSTimeInterval)timeout
         completion:(OPDDebugdRawCompletion)completion {
    NSInteger start = (self.cachedHeaderIndex >= 0) ? self.cachedHeaderIndex : 0;
    [self sendPath:path method:method body:body confirm:confirm headerIndex:start allowFallback:YES timeout:timeout completion:completion];
}

- (NSString *)networkErrorMessageForError:(NSError *)error {
    if ([error.domain isEqualToString:NSURLErrorDomain] && error.code == NSURLErrorTimedOut) {
        return @"连接本机 opd-debugd 超时（127.0.0.1:2727）。请确认 debugd 正在运行后重试。";
    }
    return @"无法连接本机 opd-debugd（127.0.0.1:2727）。请确认当前运行的是已启用 debugd 的 iPadOS 内核，然后下拉刷新重试。";
}

- (void)fetchHwInfoWithCompletion:(void (^)(OPDHwSnapshot * _Nullable, NSString * _Nullable))completion {
    [self performPath:@"/v1/hwinfo" method:@"GET" body:nil confirm:NO timeout:3.5
           completion:^(NSHTTPURLResponse *response, NSDictionary *json, NSError *error) {
        if (error != nil) {
            completion(nil, [self networkErrorMessageForError:error]);
            return;
        }
        NSInteger status = response.statusCode;
        if (status == 401) {
            completion(nil, @"本机 opd-debugd 未接受客户端标识（HTTP 401）。请确认 debugd 与内核版本匹配。");
            return;
        }
        if (status != 200) {
            NSString *serverError = OPDDebugdSanitizedServerError(json);
            if (serverError.length > 0) {
                completion(nil, [NSString stringWithFormat:@"opd-debugd 返回错误（HTTP %ld）：%@", (long)status, serverError]);
            } else {
                completion(nil, [NSString stringWithFormat:@"opd-debugd 返回异常响应（HTTP %ld）。", (long)status]);
            }
            return;
        }
        NSError *parseError = nil;
        OPDHwSnapshot *snapshot = OPDParseHwInfoJSON(json, &parseError);
        if (snapshot == nil) {
            completion(nil, parseError.localizedDescription ?: @"opd-debugd 返回的本机状态无效。");
            return;
        }
        completion(snapshot, nil);
    }];
}

- (void)powerAndroidWithCompletion:(void (^)(BOOL, BOOL, NSString * _Nullable))completion {
    NSError *jsonError = nil;
    NSData *body = [NSJSONSerialization dataWithJSONObject:@{@"mode": @"android"} options:0 error:&jsonError];
    if (body == nil) {
        completion(NO, NO, @"无法生成 opd-debugd 重启请求。");
        return;
    }
    [self performPath:@"/v1/power" method:@"POST" body:body confirm:YES timeout:5.0
           completion:^(NSHTTPURLResponse *response, NSDictionary *json, NSError *error) {
        if (error != nil) {
            completion(NO, NO, [self networkErrorMessageForError:error]);
            return;
        }
        NSInteger status = response.statusCode;
        if (status == 200) {
            BOOL ok = NO;
            if (OPDDebugdBool(json[@"ok"], &ok) && ok) {
                BOOL already = NO;
                OPDDebugdBool(json[@"already_scheduled"], &already);
                NSString *message = already
                    ? @"opd-debugd 已安排重启，平板即将进入 ColorOS。"
                    : @"重启指令已下发，平板即将重启到 ColorOS。";
                completion(YES, already, message);
                return;
            }
            NSString *serverError = OPDDebugdSanitizedServerError(json);
            completion(NO, NO, serverError.length ? [NSString stringWithFormat:@"opd-debugd 未确认重启请求：%@", serverError]
                                                  : @"opd-debugd 未确认重启请求（ok 不为 true）。");
            return;
        }
        if (status == 401) {
            completion(NO, NO, @"opd-debugd 拒绝了重启请求（HTTP 401，客户端标识鉴权失败）。请确认 debugd 版本与内核匹配。");
            return;
        }
        if (status == 403) {
            completion(NO, NO, @"opd-debugd 拒绝了非回环地址的重启请求（HTTP 403）。");
            return;
        }
        NSString *serverError = OPDDebugdSanitizedServerError(json);
        if (serverError.length > 0) {
            completion(NO, NO, [NSString stringWithFormat:@"opd-debugd 无法执行重启（HTTP %ld）：%@", (long)status, serverError]);
        } else {
            completion(NO, NO, [NSString stringWithFormat:@"opd-debugd 无法执行重启（HTTP %ld）。", (long)status]);
        }
    }];
}

@end
