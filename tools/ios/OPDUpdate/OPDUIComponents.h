// SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
// OPDUpdate — small reusable UIKit building blocks (gradient hero, pills, step rows, cards).
#import <UIKit/UIKit.h>

NS_ASSUME_NONNULL_BEGIN

typedef NS_ENUM(NSInteger, OPDStepState) {
    OPDStepStatePending = 0,
    OPDStepStateActive = 1,
    OPDStepStateDone = 2,
    OPDStepStateFailed = 3,
};

/// Rounded hero banner with a deep-indigo -> teal gradient.
@interface OPDGradientView : UIView
@end

/// Single-line label with CSS-like padding, used for badges/pills/tags.
@interface OPDPillLabel : UILabel
@property (nonatomic, assign) UIEdgeInsets contentInsets;
@end

/// One row of the 4-step update progress list.
@interface OPDStepRowView : UIView
@property (nonatomic, strong, readonly) UILabel *titleLabel;
@property (nonatomic, strong, readonly) UILabel *captionLabel;
- (instancetype)initWithTitle:(NSString *)title
                      caption:(NSString *)caption
                   identifier:(NSString *)identifier;
- (void)applyState:(OPDStepState)state;
- (void)setCaptionText:(NSString *)caption;
@end

/// System-grouped-style rounded card with a subtle shadow.
UIView *OPDMakeCardView(void);

NS_ASSUME_NONNULL_END
