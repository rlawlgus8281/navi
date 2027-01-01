#import "KNBridge.h"
#import <UIKit/UIKit.h>
#import <CoreLocation/CoreLocation.h>
#import <KNSDK/KNSDK.h>

@interface KNBridge () <KNGuidance_GuideStateDelegate, KNGuidance_LocationGuideDelegate, KNGuidance_RouteGuideDelegate, KNGuidance_SafetyGuideDelegate, KNGuidance_VoiceGuideDelegate>
@end
@implementation KNBridge {
    BOOL _ok, _busy, _on, _simul; NSString *_key; void (^_then)(void); NSMutableDictionary<NSNumber *, NSArray *> *_trips; NSMutableArray<NSNumber *> *_ids; KNImageDirection *_img; NSInteger _cur, _turn;
}
static NSUserDefaults *ud(void) { return NSUserDefaults.standardUserDefaults; }
static void tries(NSInteger n) { [ud() setInteger:n forKey:@"knTry"]; [ud() synchronize]; }
- (instancetype)init { if ((self = [super init])) { _key = @""; _trips = [NSMutableDictionary new]; _ids = [NSMutableArray new]; } return self; }
- (void)send:(NSDictionary *)d {
    NSData *j = [NSJSONSerialization dataWithJSONObject:d options:0 error:nil]; if (!j) return; NSString *s = [[NSString alloc] initWithData:j encoding:NSUTF8StringEncoding];
    if (NSThread.isMainThread) { if (self.out) self.out(s); } else dispatch_async(dispatch_get_main_queue(), ^{ if (self.out) self.out(s); });
}
- (void)on:(NSDictionary *)o {
    NSString *a = [o[@"a"] isKindOfClass:NSString.class] ? o[@"a"] : @"", *k = [o[@"key"] isKindOfClass:NSString.class] ? [o[@"key"] stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet] : @"";
    @try {
        if ([a isEqual:@"info"]) { if (_ok || !k.length) [self st:_ok code:nil msg:nil bad:NO]; else [self start:k then:nil]; }
        else if ([a isEqual:@"init"]) { if ([o[@"re"] integerValue] == 1) tries(0); [self start:k then:nil]; }
        else if ([a isEqual:@"route"]) [self start:k then:^{ [self route:o]; }];
        else if ([a isEqual:@"go"]) [self go:[o[@"id"] integerValue] sim:[o[@"sim"] integerValue] == 1];
        // 모의주행: 카카오 모의 안내를 갈림길 앞으로 건너뛰게 해 그림만 받는다
        else if ([a isEqual:@"jump"]) { if (_on && _simul) { KNSimulGuidance *s = [[KNSDK sharedInstance] sharedSimulGuidance]; [s jumpSimulWithRate:[o[@"r"] floatValue]]; [s resumeSimul]; } }
        else if ([a isEqual:@"idle"]) { if (_on && _simul) [[[KNSDK sharedInstance] sharedSimulGuidance] pauseSimul]; }
        else if ([a isEqual:@"stop"]) [self halt];
        else if ([a isEqual:@"self"]) { IntPoint q = [[KNSDK sharedInstance] convertWGS84ToKATECWithLongitude:128.6811 latitude:35.2279]; DoublePoint w = [[KNSDK sharedInstance] convertKATECToWGS84WithX:q.x y:q.y]; [self send:@{@"k": @"self", @"v": [NSString stringWithFormat:@"%d,%d → %f,%f", (int)q.x, (int)q.y, w.x, w.y]}]; }
    } @catch (NSException *e) { [self st:NO code:@"APP" msg:[@"앱 연결 오류 " stringByAppendingString:e.name] bad:YES]; }
}

#pragma mark 켜기
- (void)st:(BOOL)good code:(NSString *)c msg:(NSString *)m bad:(BOOL)bad {
    NSMutableDictionary *d = [@{@"k": @"st", @"ok": good ? @1 : @0, @"pkg": NSBundle.mainBundle.bundleIdentifier ?: @""} mutableCopy]; if (bad) d[@"bad"] = @1; if (c) d[@"code"] = c; if (m) d[@"msg"] = m; [self send:d];
}
- (void)start:(NSString *)key then:(void (^)(void))then {
    if (!key.length) return;
    if (_ok && [key isEqual:_key]) { if (then) then(); else [self st:YES code:nil msg:nil bad:NO]; return; }
    CLAuthorizationStatus s = [CLLocationManager new].authorizationStatus;
    if (s != kCLAuthorizationStatusAuthorizedAlways && s != kCLAuthorizationStatusAuthorizedWhenInUse) { [self st:NO code:nil msg:@"위치 권한을 먼저 켜 주세요" bad:NO]; return; }
    if (then) _then = then; if (_busy) return;
    // 켜다가 앱이 꺼진 일이 두 번 이어지면 쉬게 해서, 이 기능 때문에 앱을 못 여는 일을 막는다
    NSInteger n = [ud() integerForKey:@"knTry"]; if (n >= 2) { [self st:NO code:nil msg:@"카카오 기능을 켜다 앱이 꺼진 적이 있어 쉬고 있습니다. 키 저장을 누르면 다시 켭니다" bad:YES]; return; }
    tries(n + 1); _busy = YES; NSInteger w = ++_turn;
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 90 * NSEC_PER_SEC), dispatch_get_main_queue(), ^{ if (self->_busy && w == self->_turn) { self->_busy = NO; tries(0); [self st:NO code:nil msg:@"카카오 서버가 답하지 않습니다" bad:NO]; } }); // 서버에 닿지 않으면 SDK가 오래 답하지 않는다
    NSString *v = NSBundle.mainBundle.infoDictionary[@"CFBundleShortVersionString"] ?: @"1";
    [[KNSDK sharedInstance] initializeWithAppKey:key clientVersion:v csId:nil appUserId:@"kiro" langType:KNLanguageType_KOREAN mapType:KNMapType_CloudMap completion:^(KNError *e) { dispatch_async(dispatch_get_main_queue(), ^{
        self->_busy = NO; dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 5 * NSEC_PER_SEC), dispatch_get_main_queue(), ^{ tries(0); });
        void (^t)(void) = self->_then; self->_then = nil;
        if (e) { self->_ok = NO; NSString *c = e.code; NSString *m = e.msg ?: @""; NSRange g = [m rangeOfString:@" - "];
            // C103은 서버에 못 닿은 때에도 온다. 뒤에 이유가 붙어 있어야 서버가 거절한 것이다
            BOOL no = [c isEqual:@"G401"] || ([c isEqual:@"C103"] && g.location != NSNotFound), net = [c isEqual:@"C020"] || [c isEqual:@"C111"] || [c hasPrefix:@"G5"] || ([c isEqual:@"C103"] && !no);
            [self st:NO code:c msg:no ? [@"인증 실패. 키와 등록한 고유 이름을 확인해 주세요" stringByAppendingString:g.location == NSNotFound ? @"" : [@" · " stringByAppendingString:[m substringFromIndex:NSMaxRange(g)]]] : net ? @"카카오 서버에 연결하지 못했습니다" : m bad:!net]; return; }
        self->_ok = YES; self->_key = key; [self st:YES code:nil msg:nil bad:NO]; if (t) t();
    }); }];
}

#pragma mark 길과 단속
static KNPOI *poi(NSString *n, NSArray *p) { IntPoint q = [[KNSDK sharedInstance] convertWGS84ToKATECWithLongitude:[p[0] doubleValue] latitude:[p[1] doubleValue]]; return [[KNPOI alloc] initWithName:n x:q.x y:q.y]; }
static NSNumber *r6(double v) { return [NSDecimalNumber decimalNumberWithString:[NSString stringWithFormat:@"%.6f", v]]; }
static NSArray *wgs(KNLocation *l) { DoublePoint p = [[KNSDK sharedInstance] convertKATECToWGS84WithX:(SInt32)lround(l.pos.x) y:(SInt32)lround(l.pos.y)]; return @[r6(p.x), r6(p.y)]; }
- (void)fail:(NSInteger)i err:(KNError *)e at:(NSString *)w { [self send:@{@"k": @"rt", @"id": @(i), @"err": e ? [NSString stringWithFormat:@"%@ %@ %@", w, e.code, e.msg ?: @""] : w}]; }
- (void)route:(NSDictionary *)o {
    NSInteger i = [o[@"id"] integerValue]; NSMutableArray *v = [NSMutableArray new]; for (NSArray *p in o[@"v"]) [v addObject:poi(@"경유지", p)];
    KNRoutePriority pr = (KNRoutePriority)MAX(0, MIN(2, [o[@"pri"] integerValue])); SInt32 av = [o[@"toll"] integerValue] == 1 ? KNRouteAvoidOption_Fare : KNRouteAvoidOption_None; NSNumber *night = o[@"night"] ?: @0;
    [[KNSDK sharedInstance] makeTripWithStart:poi(@"출발", o[@"s"]) goal:poi(@"도착", o[@"g"]) vias:v completion:^(KNError *e, KNTrip *t) { dispatch_async(dispatch_get_main_queue(), ^{
        if (e || !t) { [self fail:i err:e at:@"여정"]; return; }
        [t routeWithPriority:pr avoidOptions:av completion:^(KNError *e2, NSArray<KNRoute *> *rs) { dispatch_async(dispatch_get_main_queue(), ^{
            if (e2 || !rs.count) { [self fail:i err:e2 at:@"경로"]; return; }
            self->_trips[@(i)] = @[t, @(pr), @(av), night]; [self->_ids addObject:@(i)]; while (self->_ids.count > 4) { if (self->_ids[0].integerValue != i) [self->_trips removeObjectForKey:self->_ids[0]]; [self->_ids removeObjectAtIndex:0]; }
            KNRoute *r = rs[0]; dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{ @try { [self send:@{@"k": @"rt", @"id": @(i), @"r": @[[KNBridge pack:r]]}]; } @catch (NSException *x) { [self fail:i err:nil at:[@"읽기 " stringByAppendingString:x.name]]; } });
        }); }];
    }); }];
}
+ (NSDictionary *)pack:(KNRoute *)r {
    NSMutableArray *pl = [NSMutableArray new], *sf = [NSMutableArray new], *zn = [NSMutableArray new]; SInt32 T = r.totalDist; NSString *ks = @"";
    for (id m in r.routePolylineWGS84) { double x = 0, y = 0; BOOL dic = [m isKindOfClass:NSDictionary.class]; if (dic && !ks.length) ks = [[m allKeys] componentsJoinedByString:@","];
        // 점마다 경도·위도 말고 다른 숫자도 섞여 온다. 이름과 우리나라 범위로 위도를 가린다
        for (id q in ([m conformsToProtocol:@protocol(NSFastEnumeration)] ? m : @[])) { id v = dic ? m[q] : q; if (![v respondsToSelector:@selector(doubleValue)]) continue; double d = [v doubleValue]; NSString *k = dic ? [[q description] lowercaseString] : @""; if (x == 0 && d > 120 && d < 135) x = d; else if (d > 30 && d < 45 && (y == 0 || [k isEqual:@"y"] || [k containsString:@"lat"])) y = d; }
        if (x > 0 && y > 0) [pl addObject:@[r6(x), r6(y)]]; }
    for (KNSafety *s in r.safetyList) { if (!s.location) continue; NSArray *p = wgs(s.location); [sf addObject:@[@(s.code), @([s isKindOfClass:KNSafety_Camera.class] ? ((KNSafety_Camera *)s).speedLimit : 0), p[0], p[1], @(T - [r remainDistFromLocation:s.location])]]; }
    for (KNSafetyZone *z in r.safetyZoneList) [zn addObject:@[@(z.safetyZoneType == KNSafetyZoneType_SchoolZone ? 0 : 1), @(T - [r remainDistFromLocation:z.fromLocation]), @(T - [r remainDistFromLocation:z.toLocation])]];
    return @{@"n": @(T), @"ks": ks, @"pl": pl, @"saf": sf, @"zn": zn};
}

#pragma mark 교차로 그림
- (void)go:(NSInteger)i sim:(BOOL)sim {
    NSArray *t = _trips[@(i)]; KNGuidance *g = !_ok ? nil : sim ? (KNGuidance *)[[KNSDK sharedInstance] sharedSimulGuidance] : (KNGuidance *)[[KNSDK sharedInstance] sharedGuidance]; if (!t || !g || (_on && _cur == i)) return;
    if (_on) [self halt]; tries([ud() integerForKey:@"knTry"] + 1); dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 8 * NSEC_PER_SEC), dispatch_get_main_queue(), ^{ tries(0); });
    _cur = i; _on = YES; _simul = sim; g.guideStateDelegate = self; g.locationGuideDelegate = self; g.routeGuideDelegate = self; g.safetyGuideDelegate = self; g.voiceGuideDelegate = self;
    if (!sim) ((KNDriveGuidance *)g).useAutoReroute = NO; // 벗어나면 Kiro가 다시 찾아 알려 준다
    g.guideImgType = [t[3] integerValue] ? KNGuideImgType_NightLarge : KNGuideImgType_DayLarge; if (sim) [(KNSimulGuidance *)g startWithTrip:t[0] priority:(KNRoutePriority)[t[1] intValue] avoidOptions:[t[2] intValue]]; else [(KNDriveGuidance *)g startWithTrip:t[0] priority:(KNRoutePriority)[t[1] intValue] avoidOptions:[t[2] intValue]];
}
- (void)halt { if (!_on) return; _on = NO; _cur = 0; _img = nil; @try { if (_simul) { [[[KNSDK sharedInstance] sharedSimulGuidance] stop]; [[KNSDK sharedInstance] remvoeSharedSimulGuidance]; } else [[[KNSDK sharedInstance] sharedGuidance] stop]; } @catch (NSException *e) {} }
- (void)guidance:(KNGuidance *)g didUpdateRouteGuide:(KNGuide_Route *)r {
    KNImageDirection *d = r.imgDirection; if (!_on || d == _img) return;
    if (!d.directionImg) { if (_img) [self send:@{@"k": @"img"}]; _img = nil; return; }
    _img = d; NSData *b = UIImageJPEGRepresentation(d.directionImg, .88); NSArray *p = wgs(d.location); if (b) [self send:@{@"k": @"img", @"x": p[0], @"y": p[1], @"src": [@"data:image/jpeg;base64," stringByAppendingString:[b base64EncodedStringWithOptions:0]]}];
}
// 음성은 Kiro 것을 쓴다
- (BOOL)guidance:(KNGuidance *)g shouldPlayVoiceGuide:(KNGuide_Voice *)v replaceSndData:(NSData **)n { return NO; }
- (void)guidance:(KNGuidance *)g willPlayVoiceGuide:(KNGuide_Voice *)v {}
- (void)guidance:(KNGuidance *)g didFinishPlayVoiceGuide:(KNGuide_Voice *)v {}
- (void)guidance:(KNGuidance *)g didUpdateLocation:(KNGuide_Location *)l {}
- (void)guidance:(KNGuidance *)g didUpdateSafetyGuide:(KNGuide_Safety *)s {}
- (void)guidance:(KNGuidance *)g didUpdateAroundSafeties:(NSArray<__kindof KNSafety *> *)s {}
- (void)guidanceGuideStarted:(KNGuidance *)g {}
- (void)guidanceCheckingRouteChange:(KNGuidance *)g {}
- (void)guidanceOutOfRoute:(KNGuidance *)g {}
- (void)guidanceRouteUnchanged:(KNGuidance *)g {}
- (void)guidance:(KNGuidance *)g routeUnchangedWithError:(KNError *)e {}
- (void)guidanceRouteChanged:(KNGuidance *)g fromRoute:(KNRoute *)a fromLocation:(KNLocation *)b toRoute:(KNRoute *)c toLocation:(KNLocation *)d reason:(KNGuideRouteChangeReason)r {}
- (void)guidanceGuideEnded:(KNGuidance *)g {}
- (void)guidance:(KNGuidance *)g didUpdateRoutes:(NSArray<KNRoute *> *)r multiRouteInfo:(KNMultiRouteInfo *)m {}
- (void)guidance:(KNGuidance *)g didUpdateIndoorRoute:(KNRoute *)r {}
@end
