#import <Foundation/Foundation.h>
/// 카카오모빌리티 길안내 SDK에서 단속 위치와 교차로 그림만 받아 웹에 넘긴다. 화면과 음성은 쓰지 않고, 받은 것은 저장하지 않는다
@interface KNBridge : NSObject
@property (nonatomic, copy) void (^ _Nullable out)(NSString * _Nonnull json);
- (void)on:(NSDictionary * _Nonnull)o;
- (void)halt;
@end
