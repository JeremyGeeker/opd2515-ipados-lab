// SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
#import "OPDUIComponents.h"
#import <QuartzCore/QuartzCore.h>

@implementation OPDGradientView

+ (Class)layerClass {
    return [CAGradientLayer class];
}

- (instancetype)initWithFrame:(CGRect)frame {
    self = [super initWithFrame:frame];
    if (self) {
        CAGradientLayer *gradient = (CAGradientLayer *)self.layer;
        gradient.colors = @[
            (__bridge id)[UIColor colorWithRed:0.055 green:0.090 blue:0.255 alpha:1.0].CGColor,
            (__bridge id)[UIColor colorWithRed:0.060 green:0.235 blue:0.380 alpha:1.0].CGColor,
            (__bridge id)[UIColor colorWithRed:0.050 green:0.470 blue:0.420 alpha:1.0].CGColor,
        ];
        gradient.locations = @[@0.0, @0.56, @1.0];
        gradient.startPoint = CGPointMake(0.0, 0.0);
        gradient.endPoint = CGPointMake(1.0, 1.0);
        self.layer.cornerRadius = 22.0;
        self.layer.cornerCurve = kCACornerCurveContinuous;
        self.layer.borderWidth = 1.0;
        self.layer.borderColor = [[UIColor whiteColor] colorWithAlphaComponent:0.12].CGColor;
        self.clipsToBounds = YES;
    }
    return self;
}

@end

@implementation OPDPillLabel

- (instancetype)initWithFrame:(CGRect)frame {
    self = [super initWithFrame:frame];
    if (self) {
        _contentInsets = UIEdgeInsetsMake(4.0, 9.0, 4.0, 9.0);
        self.textAlignment = NSTextAlignmentCenter;
        self.numberOfLines = 1;
        self.lineBreakMode = NSLineBreakByTruncatingTail;
    }
    return self;
}

- (void)drawTextInRect:(CGRect)rect {
    [super drawTextInRect:UIEdgeInsetsInsetRect(rect, self.contentInsets)];
}

- (CGSize)intrinsicContentSize {
    CGSize size = [super intrinsicContentSize];
    return CGSizeMake(size.width + self.contentInsets.left + self.contentInsets.right,
                      size.height + self.contentInsets.top + self.contentInsets.bottom);
}

- (CGSize)sizeThatFits:(CGSize)size {
    CGSize inner = CGSizeMake(MAX(0.0, size.width - self.contentInsets.left - self.contentInsets.right),
                              MAX(0.0, size.height - self.contentInsets.top - self.contentInsets.bottom));
    CGSize fitted = [super sizeThatFits:inner];
    return CGSizeMake(fitted.width + self.contentInsets.left + self.contentInsets.right,
                      fitted.height + self.contentInsets.top + self.contentInsets.bottom);
}

@end

@interface OPDStepRowView ()
@property (nonatomic, strong) UIImageView *iconView;
@property (nonatomic, strong) UIStackView *textStack;
@end

@implementation OPDStepRowView

- (instancetype)initWithTitle:(NSString *)title
                      caption:(NSString *)caption
                   identifier:(NSString *)identifier {
    self = [super initWithFrame:CGRectZero];
    if (self) {
        self.translatesAutoresizingMaskIntoConstraints = NO;
        self.layer.cornerRadius = 11.0;
        self.layer.cornerCurve = kCACornerCurveContinuous;
        self.accessibilityIdentifier = [identifier stringByAppendingString:@".row"];

        _iconView = [[UIImageView alloc] init];
        _iconView.translatesAutoresizingMaskIntoConstraints = NO;
        _iconView.contentMode = UIViewContentModeScaleAspectFit;

        _titleLabel = [[UILabel alloc] init];
        _titleLabel.translatesAutoresizingMaskIntoConstraints = NO;
        _titleLabel.font = [UIFont systemFontOfSize:14.5 weight:UIFontWeightSemibold];
        _titleLabel.numberOfLines = 0;
        _titleLabel.text = title;
        _titleLabel.accessibilityIdentifier = identifier;

        _captionLabel = [[UILabel alloc] init];
        _captionLabel.translatesAutoresizingMaskIntoConstraints = NO;
        _captionLabel.font = [UIFont systemFontOfSize:12.0 weight:UIFontWeightRegular];
        _captionLabel.textColor = [UIColor secondaryLabelColor];
        _captionLabel.numberOfLines = 0;
        _captionLabel.text = caption;
        _captionLabel.accessibilityIdentifier = [identifier stringByAppendingString:@".caption"];

        _textStack = [[UIStackView alloc] initWithArrangedSubviews:@[_titleLabel, _captionLabel]];
        _textStack.translatesAutoresizingMaskIntoConstraints = NO;
        _textStack.axis = UILayoutConstraintAxisVertical;
        _textStack.alignment = UIStackViewAlignmentFill;
        _textStack.spacing = 1.0;

        [self addSubview:_iconView];
        [self addSubview:_textStack];
        [NSLayoutConstraint activateConstraints:@[
            [_iconView.leadingAnchor constraintEqualToAnchor:self.leadingAnchor constant:8.0],
            [_iconView.topAnchor constraintEqualToAnchor:self.topAnchor constant:9.0],
            [_iconView.widthAnchor constraintEqualToConstant:20.0],
            [_iconView.heightAnchor constraintEqualToConstant:20.0],

            [_textStack.leadingAnchor constraintEqualToAnchor:_iconView.trailingAnchor constant:8.0],
            [_textStack.trailingAnchor constraintEqualToAnchor:self.trailingAnchor constant:-8.0],
            [_textStack.topAnchor constraintEqualToAnchor:self.topAnchor constant:7.0],
            [_textStack.bottomAnchor constraintEqualToAnchor:self.bottomAnchor constant:-7.0],
        ]];
        [self applyState:OPDStepStatePending];
    }
    return self;
}

- (void)setCaptionText:(NSString *)caption {
    self.captionLabel.text = caption;
}

- (void)applyState:(OPDStepState)state {
    UIImageSymbolConfiguration *symbolConfig =
        [UIImageSymbolConfiguration configurationWithPointSize:16.0 weight:UIImageSymbolWeightSemibold];
    NSString *symbol = @"circle";
    UIColor *iconColor = [UIColor tertiaryLabelColor];
    UIColor *titleColor = [UIColor secondaryLabelColor];
    UIColor *captionColor = [UIColor tertiaryLabelColor];
    UIColor *background = [UIColor clearColor];

    switch (state) {
        case OPDStepStateActive:
            symbol = @"circle.inset.filled";
            iconColor = [UIColor systemBlueColor];
            titleColor = [UIColor labelColor];
            captionColor = [UIColor secondaryLabelColor];
            background = [[UIColor systemBlueColor] colorWithAlphaComponent:0.09];
            break;
        case OPDStepStateDone:
            symbol = @"checkmark.circle.fill";
            iconColor = [UIColor systemGreenColor];
            titleColor = [UIColor labelColor];
            captionColor = [UIColor secondaryLabelColor];
            background = [UIColor clearColor];
            break;
        case OPDStepStateFailed:
            symbol = @"xmark.circle.fill";
            iconColor = [UIColor systemRedColor];
            titleColor = [UIColor systemRedColor];
            captionColor = [UIColor secondaryLabelColor];
            background = [[UIColor systemRedColor] colorWithAlphaComponent:0.08];
            break;
        case OPDStepStatePending:
        default:
            break;
    }
    self.iconView.image = [UIImage systemImageNamed:symbol withConfiguration:symbolConfig];
    self.iconView.tintColor = iconColor;
    self.titleLabel.textColor = titleColor;
    self.captionLabel.textColor = captionColor;
    self.backgroundColor = background;
    self.accessibilityValue = @(state).stringValue;
}

@end

UIView *OPDMakeCardView(void) {
    UIView *card = [[UIView alloc] init];
    card.translatesAutoresizingMaskIntoConstraints = NO;
    card.backgroundColor = [UIColor secondarySystemGroupedBackgroundColor];
    card.layer.cornerRadius = 20.0;
    card.layer.cornerCurve = kCACornerCurveContinuous;
    card.layer.shadowColor = [UIColor blackColor].CGColor;
    card.layer.shadowOpacity = 0.07;
    card.layer.shadowRadius = 10.0;
    card.layer.shadowOffset = CGSizeMake(0.0, 3.0);
    return card;
}
