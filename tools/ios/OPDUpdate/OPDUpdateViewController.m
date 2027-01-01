// SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
// OPDUpdate — signed-feed update client UI for OPD2515 (native UIKit, portrait + landscape).
#import "OPDUpdateViewController.h"
#import "OPDUIComponents.h"
#import "OPDCrypto.h"
#import "OPDFeed.h"
#import "OPDHwInfo.h"
#import "OPDPinStore.h"
#import "OPDDebugdClient.h"
#import "OPDBridgeClient.h"
#import <QuartzCore/QuartzCore.h>

static NSString *const OPDSavedURLDefaultsKey = @"org.unixnu.opdupdate.bridgeURL.v1";

#pragma mark - Small helpers

static UIColor *OPDHeroGreenColor(void) {
    return [UIColor colorWithRed:0.43 green:0.95 blue:0.72 alpha:1.0];
}

static UIColor *OPDHeroBlueColor(void) {
    return [UIColor colorWithRed:0.49 green:0.83 blue:0.99 alpha:1.0];
}

static UIColor *OPDHeroOrangeColor(void) {
    return [UIColor colorWithRed:0.99 green:0.79 blue:0.45 alpha:1.0];
}

static UIColor *OPDHeroRedColor(void) {
    return [UIColor colorWithRed:0.99 green:0.64 blue:0.64 alpha:1.0];
}

static UIColor *OPDHeroGrayColor(void) {
    return [UIColor colorWithRed:0.78 green:0.82 blue:0.88 alpha:1.0];
}

static NSString *OPDTruncate(NSString *text, NSUInteger maxLength) {
    if (![text isKindOfClass:[NSString class]]) return @"";
    if (text.length <= maxLength) return text;
    if (maxLength <= 1) return @"…";
    return [[text substringToIndex:maxLength - 1] stringByAppendingString:@"…"];
}

static NSString *OPDShortHash(NSString *hash, NSUInteger prefixLength) {
    if (![hash isKindOfClass:[NSString class]]) return @"--";
    if (hash.length <= prefixLength) return hash;
    return [[hash substringToIndex:prefixLength] stringByAppendingString:@"…"];
}

static NSString *OPDFormatBytes(unsigned long long bytes) {
    return [NSByteCountFormatter stringFromByteCount:(long long)bytes countStyle:NSByteCountFormatterCountStyleFile];
}

static NSString *OPDFormatTimestamp(NSString *raw) {
    if (raw.length == 0) return @"";
    NSISO8601DateFormatter *parser = [[NSISO8601DateFormatter alloc] init];
    parser.formatOptions = NSISO8601DateFormatWithInternetDateTime;
    NSDate *date = [parser dateFromString:raw];
    if (date == nil) {
        parser.formatOptions = NSISO8601DateFormatWithInternetDateTime | NSISO8601DateFormatWithFractionalSeconds;
        date = [parser dateFromString:raw];
    }
    if (date == nil) return raw;
    NSDateFormatter *formatter = [[NSDateFormatter alloc] init];
    formatter.locale = [NSLocale localeWithLocaleIdentifier:@"en_US_POSIX"];
    formatter.dateFormat = @"yyyy-MM-dd HH:mm:ss";
    return [formatter stringFromDate:date] ?: raw;
}

static UIConfigurationTextAttributesTransformer OPDTextAttributes(UIFont *font) {
    return ^NSDictionary<NSAttributedStringKey, id> *(NSDictionary<NSAttributedStringKey, id> *attributes) {
        NSMutableDictionary<NSAttributedStringKey, id> *out = [attributes mutableCopy];
        if (out == nil) out = [NSMutableDictionary dictionary];
        out[NSFontAttributeName] = font;
        return [out copy];
    };
}

static UILabel *OPDMakeLabel(UIFont *font, UIColor *color, NSString *text) {
    UILabel *label = [[UILabel alloc] init];
    label.translatesAutoresizingMaskIntoConstraints = NO;
    label.font = font;
    label.textColor = color;
    label.text = text;
    label.numberOfLines = 0;
    return label;
}

static UIImageView *OPDMakeSymbolView(NSString *symbol, CGFloat pointSize, UIImageSymbolWeight weight, UIColor *tint) {
    UIImageSymbolConfiguration *config =
        [UIImageSymbolConfiguration configurationWithPointSize:pointSize weight:weight];
    UIImageView *view = [[UIImageView alloc] initWithImage:[UIImage systemImageNamed:symbol withConfiguration:config]];
    view.translatesAutoresizingMaskIntoConstraints = NO;
    view.tintColor = tint;
    view.contentMode = UIViewContentModeScaleAspectFit;
    return view;
}

static UIStackView *OPDMakeVerticalStack(NSArray<UIView *> *views, CGFloat spacing) {
    UIStackView *stack = [[UIStackView alloc] initWithArrangedSubviews:views];
    stack.translatesAutoresizingMaskIntoConstraints = NO;
    stack.axis = UILayoutConstraintAxisVertical;
    stack.alignment = UIStackViewAlignmentFill;
    stack.spacing = spacing;
    return stack;
}

static UIStackView *OPDMakeHorizontalStack(NSArray<UIView *> *views, CGFloat spacing) {
    UIStackView *stack = [[UIStackView alloc] initWithArrangedSubviews:views];
    stack.translatesAutoresizingMaskIntoConstraints = NO;
    stack.axis = UILayoutConstraintAxisHorizontal;
    stack.alignment = UIStackViewAlignmentCenter;
    stack.spacing = spacing;
    return stack;
}

static NSArray<NSString *> *OPDDefaultStepCaptions(void) {
    return @[
        @"核对已签名清单并向 Mac 发送确认",
        @"由 opd-debugd 一次性引导（仅确认后）",
        @"备份 p17 · 写入 6 个文件 · 6/6 冷读",
        @"长按 音量上+电源 → 选择 iPadOS 27 → NEXT",
    ];
}

#pragma mark - View controller

@interface OPDUpdateViewController () <UITextFieldDelegate, UIGestureRecognizerDelegate>
// Layout
@property (nonatomic, strong) UIScrollView *scrollView;
@property (nonatomic, strong) UIRefreshControl *refreshControl;
@property (nonatomic, strong) UIView *container;
@property (nonatomic, strong) UIStackView *rootStack;
@property (nonatomic, assign) BOOL landscapeColumns;

// Cards
@property (nonatomic, strong) OPDGradientView *heroView;
@property (nonatomic, strong) UIView *hardwareCard;
@property (nonatomic, strong) UIView *bridgeCard;
@property (nonatomic, strong) UIView *updateCard;
@property (nonatomic, strong) UIView *actionCard;
@property (nonatomic, strong) UIStackView *footerStack;

// Hero
@property (nonatomic, strong) UIView *statusDot;
@property (nonatomic, strong) UILabel *statusLabel;
@property (nonatomic, strong) OPDPillLabel *phaseLabel;

// 本机状态
@property (nonatomic, strong) OPDPillLabel *hwStateLabel;
@property (nonatomic, strong) UILabel *hwOSLabel;
@property (nonatomic, strong) UILabel *hwOSDetailLabel;
@property (nonatomic, strong) UILabel *hwKernelLabel;
@property (nonatomic, strong) UILabel *hwKernelDetailLabel;
@property (nonatomic, strong) UILabel *hwBootLabel;
@property (nonatomic, strong) UILabel *hwBootDetailLabel;
@property (nonatomic, strong) UILabel *hwPowerLabel;
@property (nonatomic, strong) UILabel *hwPowerDetailLabel;
@property (nonatomic, strong) UILabel *hwBatteryLabel;
@property (nonatomic, strong) UILabel *hwBatteryDetailLabel;

// Mac 桥接
@property (nonatomic, strong) OPDPillLabel *tofuBadge;
@property (nonatomic, strong) UITextField *urlField;
@property (nonatomic, strong) UIButton *pasteButton;
@property (nonatomic, strong) UIButton *saveCheckButton;
@property (nonatomic, strong) UIButton *resetPairingButton;
@property (nonatomic, strong) UILabel *fingerprintLabel;
@property (nonatomic, strong) UILabel *bridgeProgressLabel;

// 可用更新
@property (nonatomic, strong) UILabel *updatePlaceholderLabel;
@property (nonatomic, strong) UIStackView *updateContentStack;
@property (nonatomic, strong) UILabel *updateReleaseLabel;
@property (nonatomic, strong) OPDPillLabel *slotTagLabel;
@property (nonatomic, strong) OPDPillLabel *dryRunBadge;
@property (nonatomic, strong) UILabel *updateBuildLabel;
@property (nonatomic, strong) UILabel *updateSlotLabel;
@property (nonatomic, strong) UILabel *updateFilesLabel;
@property (nonatomic, strong) UILabel *updateSignatureLabel;
@property (nonatomic, strong) UILabel *updateBundleShaLabel;
@property (nonatomic, strong) UILabel *updateNotesLabel;
@property (nonatomic, strong) UILabel *updateInstructionsLabel;
@property (nonatomic, strong) UILabel *updateTransportLabel;
@property (nonatomic, strong) UIButton *manifestButton;

// 执行更新
@property (nonatomic, strong) UIButton *primaryButton;
@property (nonatomic, strong) UILabel *actionExplanationLabel;
@property (nonatomic, strong) UILabel *statusMessageLabel;
@property (nonatomic, strong) UIProgressView *progressView;
@property (nonatomic, strong) UILabel *progressLabel;
@property (nonatomic, strong) NSArray<OPDStepRowView *> *stepRows;
@property (nonatomic, strong) UIView *resultBox;
@property (nonatomic, strong) UILabel *resultTitleLabel;
@property (nonatomic, strong) UILabel *resultDetailLabel;
@property (nonatomic, strong) UILabel *nextStepsLabel;

// Footer
@property (nonatomic, strong) UILabel *safetyLabel;
@property (nonatomic, strong) UILabel *versionLabel;

// State
@property (nonatomic, strong) NSUserDefaults *defaults;
@property (nonatomic, strong) OPDPinStore *pinStore;
@property (nonatomic, strong) OPDDebugdClient *debugd;
@property (nonatomic, strong) OPDBridgeClient *bridgeClient;
@property (nonatomic, copy) NSString *savedURLString;
@property (nonatomic, strong, nullable) OPDBridgeEndpoint *endpoint;
@property (nonatomic, strong, nullable) OPDFeedEnvelope *envelope;
@property (nonatomic, strong, nullable) OPDStatus *status;
@property (nonatomic, strong, nullable) OPDHwSnapshot *hwSnapshot;
@property (nonatomic, copy, nullable) NSString *hwError;
@property (nonatomic, assign) BOOL hwLoading;
@property (nonatomic, copy, nullable) NSString *bridgeError;
@property (nonatomic, copy, nullable) NSString *bridgeErrorShort;
@property (nonatomic, copy, nullable) NSString *bridgeInfoText;
@property (nonatomic, assign) BOOL bridgeInfoIsWarning;
@property (nonatomic, assign) BOOL bridgeOnline;
@property (nonatomic, assign) BOOL checking;
@property (nonatomic, assign) BOOL checkUserInitiated;
@property (nonatomic, assign) BOOL ackBusy;
@property (nonatomic, assign) BOOL powerBusy;
@property (nonatomic, assign) BOOL sessionRefreshing;
@property (nonatomic, assign) BOOL pollInFlight;
@property (nonatomic, copy, nullable) NSString *lastActionError;
@property (nonatomic, copy, nullable) NSString *statusRefreshError;
@property (nonatomic, strong, nullable) NSTimer *pollTimer;
@property (nonatomic, assign) BOOL didInitialAutoCheck;

@end

@implementation OPDUpdateViewController

#pragma mark - Lifecycle

- (void)dealloc {
    [self.pollTimer invalidate];
    [[NSNotificationCenter defaultCenter] removeObserver:self];
}

- (void)viewDidLoad {
    [super viewDidLoad];
    self.title = @"OPD 更新";
    self.navigationItem.largeTitleDisplayMode = UINavigationItemLargeTitleDisplayModeNever;
    self.view.backgroundColor = [UIColor systemGroupedBackgroundColor];

    self.defaults = [NSUserDefaults standardUserDefaults];
    self.pinStore = [[OPDPinStore alloc] initWithUserDefaults:self.defaults];
    self.debugd = [OPDDebugdClient sharedClient];
    self.bridgeClient = [[OPDBridgeClient alloc] init];
    self.savedURLString = [self.defaults stringForKey:OPDSavedURLDefaultsKey] ?: @"";

    [self buildLayout];
    [self loadSavedStateIntoField];
    [self refreshUI];
    [self refreshHwInfo];

    [[NSNotificationCenter defaultCenter] addObserver:self
                                             selector:@selector(onAppForeground)
                                                 name:UIApplicationWillEnterForegroundNotification
                                               object:nil];
    [[NSNotificationCenter defaultCenter] addObserver:self
                                             selector:@selector(onAppBackground)
                                                 name:UIApplicationDidEnterBackgroundNotification
                                               object:nil];
}

- (void)viewDidAppear:(BOOL)animated {
    [super viewDidAppear:animated];
    if (!self.didInitialAutoCheck) {
        self.didInitialAutoCheck = YES;
        if (self.savedURLString.length > 0) {
            [self checkBridgeUserInitiated:NO];
        }
    }
    [self startPollingIfNeeded];
}

- (void)viewWillDisappear:(BOOL)animated {
    [super viewWillDisappear:animated];
    [self stopPolling];
}

- (void)viewDidLayoutSubviews {
    [super viewDidLayoutSubviews];
    BOOL wantLandscape = self.view.bounds.size.width >= 1000.0;
    if (wantLandscape != self.landscapeColumns) {
        self.landscapeColumns = wantLandscape;
        [self rebuildRootLayout];
    }
}

- (void)onAppBackground {
    [self stopPolling];
    [self.view endEditing:YES];
}

- (void)onAppForeground {
    [self refreshHwInfo];
    if (self.checking || self.ackBusy || self.powerBusy) return;
    if (self.envelope != nil && self.status != nil && self.endpoint != nil) {
        [self startPollingIfNeeded];
        [self refreshStatusNow];
    } else if (self.savedURLString.length > 0 && !self.isSessionActive) {
        [self checkBridgeUserInitiated:NO];
    }
}

#pragma mark - Layout construction

- (void)buildLayout {
    self.scrollView = [[UIScrollView alloc] init];
    self.scrollView.translatesAutoresizingMaskIntoConstraints = NO;
    self.scrollView.alwaysBounceVertical = YES;
    self.scrollView.showsVerticalScrollIndicator = YES;
    self.scrollView.keyboardDismissMode = UIScrollViewKeyboardDismissModeOnDrag;
    self.scrollView.contentInsetAdjustmentBehavior = UIScrollViewContentInsetAdjustmentAutomatic;
    self.scrollView.accessibilityIdentifier = @"opd.scrollView";
    [self.view addSubview:self.scrollView];

    self.refreshControl = [[UIRefreshControl alloc] init];
    [self.refreshControl addTarget:self action:@selector(refreshAll) forControlEvents:UIControlEventValueChanged];
    self.scrollView.refreshControl = self.refreshControl;

    self.container = [[UIView alloc] init];
    self.container.translatesAutoresizingMaskIntoConstraints = NO;
    [self.scrollView addSubview:self.container];

    self.rootStack = [[UIStackView alloc] init];
    self.rootStack.translatesAutoresizingMaskIntoConstraints = NO;
    self.rootStack.axis = UILayoutConstraintAxisVertical;
    self.rootStack.alignment = UIStackViewAlignmentFill;
    self.rootStack.spacing = 16.0;
    [self.container addSubview:self.rootStack];

    UILayoutGuide *frameGuide = self.scrollView.frameLayoutGuide;
    UILayoutGuide *contentGuide = self.scrollView.contentLayoutGuide;
    NSLayoutConstraint *widthMatch = [self.container.widthAnchor constraintEqualToAnchor:frameGuide.widthAnchor];
    widthMatch.priority = UILayoutPriorityDefaultHigh;

    [NSLayoutConstraint activateConstraints:@[
        [self.scrollView.topAnchor constraintEqualToAnchor:self.view.topAnchor],
        [self.scrollView.leadingAnchor constraintEqualToAnchor:self.view.leadingAnchor],
        [self.scrollView.trailingAnchor constraintEqualToAnchor:self.view.trailingAnchor],
        [self.scrollView.bottomAnchor constraintEqualToAnchor:self.view.bottomAnchor],

        [self.container.topAnchor constraintEqualToAnchor:contentGuide.topAnchor],
        [self.container.bottomAnchor constraintEqualToAnchor:contentGuide.bottomAnchor],
        [self.container.centerXAnchor constraintEqualToAnchor:frameGuide.centerXAnchor],
        [self.container.widthAnchor constraintLessThanOrEqualToConstant:1240.0],
        widthMatch,

        [self.rootStack.topAnchor constraintEqualToAnchor:self.container.topAnchor constant:10.0],
        [self.rootStack.leadingAnchor constraintEqualToAnchor:self.container.leadingAnchor constant:20.0],
        [self.rootStack.trailingAnchor constraintEqualToAnchor:self.container.trailingAnchor constant:-20.0],
        [self.rootStack.bottomAnchor constraintEqualToAnchor:self.container.bottomAnchor constant:-24.0],
    ]];

    [self buildHeroView];
    [self buildHardwareCard];
    [self buildBridgeCard];
    [self buildUpdateCard];
    [self buildActionCard];
    [self buildFooter];
    self.landscapeColumns = (self.view.bounds.size.width >= 1000.0);
    [self rebuildRootLayout];

    UITapGestureRecognizer *tap = [[UITapGestureRecognizer alloc] initWithTarget:self action:@selector(onBackgroundTapped)];
    tap.cancelsTouchesInView = NO;
    tap.delegate = self;
    [self.scrollView addGestureRecognizer:tap];
}

- (void)rebuildRootLayout {
    for (UIView *view in [self.rootStack.arrangedSubviews copy]) {
        [self.rootStack removeArrangedSubview:view];
        [view removeFromSuperview];
    }
    for (UIView *card in @[self.hardwareCard, self.bridgeCard, self.updateCard, self.actionCard]) {
        [card removeFromSuperview];
    }
    [self.rootStack addArrangedSubview:self.heroView];
    [self.rootStack setCustomSpacing:14.0 afterView:self.heroView];

    if (self.landscapeColumns) {
        UIStackView *col1 = OPDMakeVerticalStack(@[self.bridgeCard, self.hardwareCard], 16.0);
        UIStackView *col2 = OPDMakeVerticalStack(@[self.updateCard], 16.0);
        UIStackView *col3 = OPDMakeVerticalStack(@[self.actionCard], 16.0);
        UIStackView *columns = [[UIStackView alloc] initWithArrangedSubviews:@[col1, col2, col3]];
        columns.translatesAutoresizingMaskIntoConstraints = NO;
        columns.axis = UILayoutConstraintAxisHorizontal;
        columns.alignment = UIStackViewAlignmentTop;
        columns.distribution = UIStackViewDistributionFillEqually;
        columns.spacing = 16.0;
        [self.rootStack addArrangedSubview:columns];
        [self.rootStack setCustomSpacing:12.0 afterView:columns];
    } else {
        for (UIView *card in @[self.hardwareCard, self.bridgeCard, self.updateCard, self.actionCard]) {
            [self.rootStack addArrangedSubview:card];
        }
        [self.rootStack setCustomSpacing:12.0 afterView:self.actionCard];
    }
    [self.rootStack addArrangedSubview:self.footerStack];
}

- (UIStackView *)makeCardHeaderWithSymbol:(NSString *)symbol
                                     tint:(UIColor *)tint
                                    title:(NSString *)title
                                accessory:(UIView *)accessory {
    UIView *badge = [[UIView alloc] init];
    badge.translatesAutoresizingMaskIntoConstraints = NO;
    badge.backgroundColor = [tint colorWithAlphaComponent:0.14];
    badge.layer.cornerRadius = 9.0;
    badge.layer.cornerCurve = kCACornerCurveContinuous;
    UIImageView *icon = OPDMakeSymbolView(symbol, 15.0, UIImageSymbolWeightSemibold, tint);
    [badge addSubview:icon];
    [NSLayoutConstraint activateConstraints:@[
        [badge.widthAnchor constraintEqualToConstant:30.0],
        [badge.heightAnchor constraintEqualToConstant:30.0],
        [icon.centerXAnchor constraintEqualToAnchor:badge.centerXAnchor],
        [icon.centerYAnchor constraintEqualToAnchor:badge.centerYAnchor],
    ]];
    UILabel *titleLabel = OPDMakeLabel([UIFont systemFontOfSize:17.0 weight:UIFontWeightBold],
                                       [UIColor labelColor], title);
    titleLabel.numberOfLines = 1;
    [titleLabel setContentCompressionResistancePriority:UILayoutPriorityDefaultHigh
                                                 forAxis:UILayoutConstraintAxisHorizontal];
    NSMutableArray<UIView *> *views = [NSMutableArray arrayWithObjects:badge, titleLabel, nil];
    if (accessory != nil) {
        UIView *spacer = [[UIView alloc] init];
        spacer.translatesAutoresizingMaskIntoConstraints = NO;
        [spacer setContentHuggingPriority:UILayoutPriorityDefaultLow forAxis:UILayoutConstraintAxisHorizontal];
        [views addObject:spacer];
        [views addObject:accessory];
    }
    return OPDMakeHorizontalStack(views, 9.0);
}

- (UIView *)makeHardwareRowWithSymbol:(NSString *)symbol
                                 tint:(UIColor *)tint
                                title:(UILabel * __strong *)outTitle
                               detail:(UILabel * __strong *)outDetail {
    UIView *row = [[UIView alloc] init];
    row.translatesAutoresizingMaskIntoConstraints = NO;

    UIImageView *icon = OPDMakeSymbolView(symbol, 17.0, UIImageSymbolWeightMedium, tint);
    UILabel *title = OPDMakeLabel([UIFont systemFontOfSize:14.0 weight:UIFontWeightSemibold],
                                  [UIColor labelColor], @"读取中…");
    title.numberOfLines = 1;
    title.lineBreakMode = NSLineBreakByTruncatingTail;
    title.accessibilityIdentifier = @"opd.hw.value";
    UILabel *detail = OPDMakeLabel([UIFont systemFontOfSize:12.0 weight:UIFontWeightRegular],
                                   [UIColor secondaryLabelColor], @"--");
    detail.numberOfLines = 1;
    detail.lineBreakMode = NSLineBreakByTruncatingTail;

    UIStackView *textStack = OPDMakeVerticalStack(@[title, detail], 1.0);
    [row addSubview:icon];
    [row addSubview:textStack];
    [NSLayoutConstraint activateConstraints:@[
        [icon.leadingAnchor constraintEqualToAnchor:row.leadingAnchor constant:2.0],
        [icon.topAnchor constraintEqualToAnchor:row.topAnchor constant:8.0],
        [icon.widthAnchor constraintEqualToConstant:22.0],
        [icon.heightAnchor constraintEqualToConstant:22.0],
        [textStack.leadingAnchor constraintEqualToAnchor:icon.trailingAnchor constant:10.0],
        [textStack.trailingAnchor constraintEqualToAnchor:row.trailingAnchor constant:-2.0],
        [textStack.topAnchor constraintEqualToAnchor:row.topAnchor constant:5.5],
        [textStack.bottomAnchor constraintEqualToAnchor:row.bottomAnchor constant:-5.5],
    ]];
    *outTitle = title;
    *outDetail = detail;
    return row;
}

- (UIView *)makeSeparator {
    UIView *sep = [[UIView alloc] init];
    sep.translatesAutoresizingMaskIntoConstraints = NO;
    sep.backgroundColor = [UIColor separatorColor];
    [sep.heightAnchor constraintEqualToConstant:0.5].active = YES;
    return sep;
}

- (UIView *)makeKeyValueRowWithCaption:(NSString *)caption valueView:(UIView *)valueView {
    UILabel *captionLabel = OPDMakeLabel([UIFont systemFontOfSize:12.5 weight:UIFontWeightMedium],
                                         [UIColor secondaryLabelColor], caption);
    captionLabel.numberOfLines = 1;
    [captionLabel setContentHuggingPriority:UILayoutPriorityRequired forAxis:UILayoutConstraintAxisHorizontal];
    [captionLabel setContentCompressionResistancePriority:UILayoutPriorityRequired
                                                  forAxis:UILayoutConstraintAxisHorizontal];
    [captionLabel.widthAnchor constraintEqualToConstant:86.0].active = YES;
    UIStackView *row = OPDMakeHorizontalStack(@[captionLabel, valueView], 10.0);
    row.alignment = UIStackViewAlignmentCenter;
    return row;
}

- (void)buildHeroView {
    self.heroView = [[OPDGradientView alloc] init];
    self.heroView.translatesAutoresizingMaskIntoConstraints = NO;
    self.heroView.accessibilityIdentifier = @"opd.heroCard";

    UIView *iconBadge = [[UIView alloc] init];
    iconBadge.translatesAutoresizingMaskIntoConstraints = NO;
    iconBadge.backgroundColor = [[UIColor whiteColor] colorWithAlphaComponent:0.16];
    iconBadge.layer.cornerRadius = 12.0;
    iconBadge.layer.cornerCurve = kCACornerCurveContinuous;
    UIImageView *icon = OPDMakeSymbolView(@"arrow.triangle.2.circlepath", 21.0, UIImageSymbolWeightBold, [UIColor whiteColor]);
    [iconBadge addSubview:icon];
    [NSLayoutConstraint activateConstraints:@[
        [iconBadge.widthAnchor constraintEqualToConstant:42.0],
        [iconBadge.heightAnchor constraintEqualToConstant:42.0],
        [icon.centerXAnchor constraintEqualToAnchor:iconBadge.centerXAnchor],
        [icon.centerYAnchor constraintEqualToAnchor:iconBadge.centerYAnchor],
    ]];

    UILabel *title = OPDMakeLabel([UIFont systemFontOfSize:22.0 weight:UIFontWeightBold], [UIColor whiteColor], @"安全桥接更新");
    title.numberOfLines = 1;
    UILabel *subtitle = OPDMakeLabel([UIFont systemFontOfSize:12.5 weight:UIFontWeightMedium],
                                     [[UIColor whiteColor] colorWithAlphaComponent:0.78],
                                     @"iPadOS 27 ⇄ ColorOS · 仅写入 NEXT 槽");
    subtitle.numberOfLines = 1;
    subtitle.lineBreakMode = NSLineBreakByTruncatingTail;
    UIStackView *titleStack = OPDMakeVerticalStack(@[title, subtitle], 2.0);

    OPDPillLabel *versionPill = [[OPDPillLabel alloc] init];
    versionPill.translatesAutoresizingMaskIntoConstraints = NO;
    versionPill.contentInsets = UIEdgeInsetsMake(4.0, 8.0, 4.0, 8.0);
    versionPill.font = [UIFont systemFontOfSize:11.0 weight:UIFontWeightBold];
    versionPill.textColor = [UIColor whiteColor];
    versionPill.backgroundColor = [[UIColor whiteColor] colorWithAlphaComponent:0.16];
    versionPill.layer.cornerRadius = 9.0;
    versionPill.layer.masksToBounds = YES;
    versionPill.text = @"v0.1.6";
    versionPill.accessibilityIdentifier = @"opd.hero.versionLabel";
    [versionPill setContentHuggingPriority:UILayoutPriorityRequired forAxis:UILayoutConstraintAxisHorizontal];
    [versionPill setContentCompressionResistancePriority:UILayoutPriorityRequired forAxis:UILayoutConstraintAxisHorizontal];

    UIView *topSpacer = [[UIView alloc] init];
    topSpacer.translatesAutoresizingMaskIntoConstraints = NO;
    UIStackView *topRow = OPDMakeHorizontalStack(@[iconBadge, titleStack, topSpacer, versionPill], 10.0);
    topRow.alignment = UIStackViewAlignmentCenter;

    self.statusDot = [[UIView alloc] init];
    self.statusDot.translatesAutoresizingMaskIntoConstraints = NO;
    self.statusDot.layer.cornerRadius = 4.5;
    self.statusDot.backgroundColor = OPDHeroGrayColor();
    self.statusDot.accessibilityIdentifier = @"opd.statusDot";
    [NSLayoutConstraint activateConstraints:@[
        [self.statusDot.widthAnchor constraintEqualToConstant:9.0],
        [self.statusDot.heightAnchor constraintEqualToConstant:9.0],
    ]];

    self.statusLabel = OPDMakeLabel([UIFont systemFontOfSize:14.5 weight:UIFontWeightSemibold], [UIColor whiteColor], @"正在启动…");
    self.statusLabel.numberOfLines = 2;
    self.statusLabel.accessibilityIdentifier = @"opd.statusLabel";
    [self.statusLabel setContentCompressionResistancePriority:UILayoutPriorityDefaultLow
                                                       forAxis:UILayoutConstraintAxisHorizontal];

    self.phaseLabel = [[OPDPillLabel alloc] init];
    self.phaseLabel.translatesAutoresizingMaskIntoConstraints = NO;
    self.phaseLabel.contentInsets = UIEdgeInsetsMake(5.0, 10.0, 5.0, 10.0);
    self.phaseLabel.font = [UIFont systemFontOfSize:11.5 weight:UIFontWeightBold];
    self.phaseLabel.textColor = [UIColor whiteColor];
    self.phaseLabel.backgroundColor = [[UIColor whiteColor] colorWithAlphaComponent:0.18];
    self.phaseLabel.layer.cornerRadius = 10.0;
    self.phaseLabel.layer.masksToBounds = YES;
    self.phaseLabel.text = @"启动中";
    self.phaseLabel.accessibilityIdentifier = @"opd.phaseLabel";
    [self.phaseLabel setContentHuggingPriority:UILayoutPriorityRequired forAxis:UILayoutConstraintAxisHorizontal];
    [self.phaseLabel setContentCompressionResistancePriority:UILayoutPriorityRequired forAxis:UILayoutConstraintAxisHorizontal];

    UIView *statusSpacer = [[UIView alloc] init];
    statusSpacer.translatesAutoresizingMaskIntoConstraints = NO;
    UIStackView *statusRow = OPDMakeHorizontalStack(@[self.statusDot, self.statusLabel, statusSpacer, self.phaseLabel], 8.0);
    statusRow.alignment = UIStackViewAlignmentCenter;

    UIStackView *content = OPDMakeVerticalStack(@[topRow, statusRow], 9.0);
    [self.heroView addSubview:content];
    [NSLayoutConstraint activateConstraints:@[
        [content.topAnchor constraintEqualToAnchor:self.heroView.topAnchor constant:13.0],
        [content.leadingAnchor constraintEqualToAnchor:self.heroView.leadingAnchor constant:15.0],
        [content.trailingAnchor constraintEqualToAnchor:self.heroView.trailingAnchor constant:-15.0],
        [content.bottomAnchor constraintEqualToAnchor:self.heroView.bottomAnchor constant:-13.0],
    ]];
}

- (void)buildHardwareCard {
    self.hardwareCard = OPDMakeCardView();
    self.hardwareCard.accessibilityIdentifier = @"opd.hw.card";

    self.hwStateLabel = [[OPDPillLabel alloc] init];
    self.hwStateLabel.translatesAutoresizingMaskIntoConstraints = NO;
    self.hwStateLabel.contentInsets = UIEdgeInsetsMake(4.0, 8.0, 4.0, 8.0);
    self.hwStateLabel.font = [UIFont systemFontOfSize:11.5 weight:UIFontWeightBold];
    self.hwStateLabel.layer.cornerRadius = 9.0;
    self.hwStateLabel.layer.masksToBounds = YES;
    self.hwStateLabel.accessibilityIdentifier = @"opd.hw.stateLabel";
    [self.hwStateLabel setContentHuggingPriority:UILayoutPriorityRequired forAxis:UILayoutConstraintAxisHorizontal];
    [self.hwStateLabel setContentCompressionResistancePriority:UILayoutPriorityRequired forAxis:UILayoutConstraintAxisHorizontal];

    UIStackView *header = [self makeCardHeaderWithSymbol:@"ipad.and.iphone" tint:[UIColor systemIndigoColor]
                                                   title:@"本机状态" accessory:self.hwStateLabel];

    UIView *osRow = [self makeHardwareRowWithSymbol:@"ipad" tint:[UIColor systemIndigoColor]
                                              title:&_hwOSLabel detail:&_hwOSDetailLabel];
    UIView *kernelRow = [self makeHardwareRowWithSymbol:@"cpu" tint:[UIColor systemPurpleColor]
                                                  title:&_hwKernelLabel detail:&_hwKernelDetailLabel];
    UIView *bootRow = [self makeHardwareRowWithSymbol:@"power" tint:[UIColor systemOrangeColor]
                                                title:&_hwBootLabel detail:&_hwBootDetailLabel];
    UIView *powerRow = [self makeHardwareRowWithSymbol:@"bolt.horizontal.circle" tint:[UIColor systemGreenColor]
                                                 title:&_hwPowerLabel detail:&_hwPowerDetailLabel];
    UIView *batteryRow = [self makeHardwareRowWithSymbol:@"battery.75" tint:[UIColor systemGreenColor]
                                                   title:&_hwBatteryLabel detail:&_hwBatteryDetailLabel];

    self.hwOSLabel.accessibilityIdentifier = @"opd.hw.osLabel";
    self.hwKernelLabel.accessibilityIdentifier = @"opd.hw.kernelLabel";
    self.hwBootLabel.accessibilityIdentifier = @"opd.hw.bootLabel";
    self.hwPowerLabel.accessibilityIdentifier = @"opd.hw.powerLabel";
    self.hwBatteryLabel.accessibilityIdentifier = @"opd.hw.batteryLabel";

    UIStackView *rows = OPDMakeVerticalStack(@[
        osRow, [self makeSeparator],
        kernelRow, [self makeSeparator],
        bootRow, [self makeSeparator],
        powerRow, [self makeSeparator],
        batteryRow,
    ], 0.0);

    UIStackView *content = OPDMakeVerticalStack(@[header, rows], 8.0);
    [self.hardwareCard addSubview:content];
    [NSLayoutConstraint activateConstraints:@[
        [content.topAnchor constraintEqualToAnchor:self.hardwareCard.topAnchor constant:14.0],
        [content.leadingAnchor constraintEqualToAnchor:self.hardwareCard.leadingAnchor constant:15.0],
        [content.trailingAnchor constraintEqualToAnchor:self.hardwareCard.trailingAnchor constant:-15.0],
        [content.bottomAnchor constraintEqualToAnchor:self.hardwareCard.bottomAnchor constant:-12.0],
    ]];
}

- (void)buildBridgeCard {
    self.bridgeCard = OPDMakeCardView();
    self.bridgeCard.accessibilityIdentifier = @"opd.bridge.card";

    self.tofuBadge = [[OPDPillLabel alloc] init];
    self.tofuBadge.translatesAutoresizingMaskIntoConstraints = NO;
    self.tofuBadge.contentInsets = UIEdgeInsetsMake(4.0, 8.0, 4.0, 8.0);
    self.tofuBadge.font = [UIFont systemFontOfSize:11.0 weight:UIFontWeightSemibold];
    self.tofuBadge.textColor = [UIColor secondaryLabelColor];
    self.tofuBadge.backgroundColor = [UIColor tertiarySystemFillColor];
    self.tofuBadge.layer.cornerRadius = 9.0;
    self.tofuBadge.layer.masksToBounds = YES;
    self.tofuBadge.text = @"TOFU 固定";
    self.tofuBadge.accessibilityIdentifier = @"opd.bridge.tofuBadge";
    [self.tofuBadge setContentHuggingPriority:UILayoutPriorityRequired forAxis:UILayoutConstraintAxisHorizontal];
    [self.tofuBadge setContentCompressionResistancePriority:UILayoutPriorityRequired forAxis:UILayoutConstraintAxisHorizontal];

    UIStackView *header = [self makeCardHeaderWithSymbol:@"wifi" tint:[UIColor systemBlueColor]
                                                   title:@"Mac 桥接" accessory:self.tofuBadge];

    UILabel *hint = OPDMakeLabel([UIFont systemFontOfSize:12.5 weight:UIFontWeightRegular],
                                 [UIColor secondaryLabelColor],
                                 @"运行 opd_bridge.py 后，把终端打印的更新地址粘贴或输入到下方。");
    hint.accessibilityIdentifier = @"opd.bridge.hintLabel";

    self.urlField = [[UITextField alloc] init];
    self.urlField.translatesAutoresizingMaskIntoConstraints = NO;
    self.urlField.borderStyle = UITextBorderStyleNone;
    self.urlField.backgroundColor = [UIColor tertiarySystemFillColor];
    self.urlField.layer.cornerRadius = 12.0;
    self.urlField.layer.cornerCurve = kCACornerCurveContinuous;
    self.urlField.font = [UIFont systemFontOfSize:14.0 weight:UIFontWeightRegular];
    self.urlField.textColor = [UIColor labelColor];
    self.urlField.tintColor = [UIColor systemBlueColor];
    self.urlField.autocapitalizationType = UITextAutocapitalizationTypeNone;
    self.urlField.autocorrectionType = UITextAutocorrectionTypeNo;
    self.urlField.spellCheckingType = UITextSpellCheckingTypeNo;
    self.urlField.smartQuotesType = UITextSmartQuotesTypeNo;
    self.urlField.smartDashesType = UITextSmartDashesTypeNo;
    self.urlField.smartInsertDeleteType = UITextSmartInsertDeleteTypeNo;
    self.urlField.keyboardType = UIKeyboardTypeURL;
    self.urlField.returnKeyType = UIReturnKeyGo;
    self.urlField.clearButtonMode = UITextFieldViewModeWhileEditing;
    self.urlField.delegate = self;
    self.urlField.accessibilityIdentifier = @"opd.bridge.urlField";
    self.urlField.accessibilityLabel = @"Mac 桥接更新地址";
    self.urlField.attributedPlaceholder = [[NSAttributedString alloc]
        initWithString:@"http://<Mac-IP>:8787/u/<令牌>/feed.json"
            attributes:@{
                NSForegroundColorAttributeName: [UIColor tertiaryLabelColor],
                NSFontAttributeName: [UIFont systemFontOfSize:13.0 weight:UIFontWeightRegular],
            }];
    UIView *leftPadding = [[UIView alloc] initWithFrame:CGRectMake(0.0, 0.0, 12.0, 44.0)];
    self.urlField.leftView = leftPadding;
    self.urlField.leftViewMode = UITextFieldViewModeAlways;
    [self.urlField addTarget:self action:@selector(onURLFieldChanged) forControlEvents:UIControlEventEditingChanged];
    [self.urlField.heightAnchor constraintEqualToConstant:46.0].active = YES;
    self.urlField.inputAccessoryView = [self makeURLKeyboardToolbar];

    self.pasteButton = [UIButton buttonWithType:UIButtonTypeSystem];
    self.pasteButton.translatesAutoresizingMaskIntoConstraints = NO;
    self.pasteButton.accessibilityIdentifier = @"opd.bridge.pasteButton";
    self.pasteButton.accessibilityLabel = @"粘贴剪贴板中的更新地址";
    self.pasteButton.accessibilityHint = @"将剪贴板中的 Mac 桥接地址填入输入框";
    UIButtonConfiguration *pasteConfig = [UIButtonConfiguration tintedButtonConfiguration];
    pasteConfig.title = @"粘贴";
    pasteConfig.image = [UIImage systemImageNamed:@"doc.on.clipboard"];
    pasteConfig.imagePadding = 4.0;
    pasteConfig.cornerStyle = UIButtonConfigurationCornerStyleLarge;
    pasteConfig.contentInsets = NSDirectionalEdgeInsetsMake(11.0, 10.0, 11.0, 12.0);
    pasteConfig.baseForegroundColor = [UIColor systemBlueColor];
    pasteConfig.titleTextAttributesTransformer = OPDTextAttributes([UIFont systemFontOfSize:14.0 weight:UIFontWeightSemibold]);
    pasteConfig.preferredSymbolConfigurationForImage = [UIImageSymbolConfiguration configurationWithPointSize:13.0 weight:UIImageSymbolWeightSemibold];
    self.pasteButton.configuration = pasteConfig;
    [self.pasteButton addTarget:self action:@selector(onPasteTapped) forControlEvents:UIControlEventTouchUpInside];
    [self.pasteButton setContentHuggingPriority:UILayoutPriorityRequired forAxis:UILayoutConstraintAxisHorizontal];
    [self.pasteButton setContentCompressionResistancePriority:UILayoutPriorityRequired forAxis:UILayoutConstraintAxisHorizontal];
    [self.pasteButton.heightAnchor constraintEqualToConstant:46.0].active = YES;

    UIStackView *urlRow = OPDMakeHorizontalStack(@[self.urlField, self.pasteButton], 8.0);
    urlRow.alignment = UIStackViewAlignmentFill;
    [self.urlField setContentHuggingPriority:UILayoutPriorityDefaultLow forAxis:UILayoutConstraintAxisHorizontal];

    self.saveCheckButton = [UIButton buttonWithType:UIButtonTypeSystem];
    self.saveCheckButton.translatesAutoresizingMaskIntoConstraints = NO;
    self.saveCheckButton.accessibilityIdentifier = @"opd.bridge.saveCheckButton";
    [self.saveCheckButton addTarget:self action:@selector(onSaveCheckTapped) forControlEvents:UIControlEventTouchUpInside];
    [self.saveCheckButton.heightAnchor constraintEqualToConstant:44.0].active = YES;

    UILabel *fpCaption = OPDMakeLabel([UIFont systemFontOfSize:12.0 weight:UIFontWeightMedium],
                                      [UIColor secondaryLabelColor], @"已固定公钥指纹");
    fpCaption.numberOfLines = 1;
    self.fingerprintLabel = OPDMakeLabel([UIFont monospacedSystemFontOfSize:14.5 weight:UIFontWeightSemibold],
                                         [UIColor secondaryLabelColor], @"尚未固定");
    self.fingerprintLabel.numberOfLines = 1;
    self.fingerprintLabel.adjustsFontSizeToFitWidth = YES;
    self.fingerprintLabel.minimumScaleFactor = 0.8;
    self.fingerprintLabel.accessibilityIdentifier = @"opd.bridge.fingerprintLabel";
    self.fingerprintLabel.accessibilityLabel = @"已固定公钥指纹";
    UIStackView *fpText = OPDMakeVerticalStack(@[fpCaption, self.fingerprintLabel], 2.0);
    [fpText setContentCompressionResistancePriority:UILayoutPriorityDefaultHigh
                                            forAxis:UILayoutConstraintAxisHorizontal];

    self.resetPairingButton = [UIButton buttonWithType:UIButtonTypeSystem];
    self.resetPairingButton.translatesAutoresizingMaskIntoConstraints = NO;
    self.resetPairingButton.accessibilityIdentifier = @"opd.bridge.resetPairingButton";
    self.resetPairingButton.accessibilityLabel = @"重置配对";
    UIButtonConfiguration *resetConfig = [UIButtonConfiguration borderedButtonConfiguration];
    resetConfig.title = @"重置配对";
    resetConfig.image = [UIImage systemImageNamed:@"arrow.counterclockwise"];
    resetConfig.imagePadding = 3.0;
    resetConfig.cornerStyle = UIButtonConfigurationCornerStyleLarge;
    resetConfig.contentInsets = NSDirectionalEdgeInsetsMake(7.0, 9.0, 7.0, 10.0);
    resetConfig.baseForegroundColor = [UIColor systemRedColor];
    resetConfig.titleTextAttributesTransformer = OPDTextAttributes([UIFont systemFontOfSize:12.5 weight:UIFontWeightSemibold]);
    resetConfig.preferredSymbolConfigurationForImage = [UIImageSymbolConfiguration configurationWithPointSize:11.0 weight:UIImageSymbolWeightSemibold];
    self.resetPairingButton.configuration = resetConfig;
    [self.resetPairingButton addTarget:self action:@selector(onResetPairingTapped) forControlEvents:UIControlEventTouchUpInside];
    [self.resetPairingButton setContentHuggingPriority:UILayoutPriorityRequired forAxis:UILayoutConstraintAxisHorizontal];
    [self.resetPairingButton setContentCompressionResistancePriority:UILayoutPriorityRequired forAxis:UILayoutConstraintAxisHorizontal];

    UIView *fpSpacer = [[UIView alloc] init];
    fpSpacer.translatesAutoresizingMaskIntoConstraints = NO;
    [fpSpacer setContentHuggingPriority:UILayoutPriorityDefaultLow forAxis:UILayoutConstraintAxisHorizontal];
    UIStackView *fpRow = OPDMakeHorizontalStack(@[fpText, fpSpacer, self.resetPairingButton], 8.0);
    fpRow.alignment = UIStackViewAlignmentCenter;

    self.bridgeProgressLabel = OPDMakeLabel([UIFont systemFontOfSize:13.0 weight:UIFontWeightRegular],
                                            [UIColor secondaryLabelColor],
                                            @"输入或粘贴 Mac 终端打印的更新地址后点按“保存并检查”。");
    self.bridgeProgressLabel.accessibilityIdentifier = @"opd.bridge.progressLabel";

    UILabel *securityNote = OPDMakeLabel([UIFont systemFontOfSize:11.5 weight:UIFontWeightRegular],
                                         [UIColor tertiaryLabelColor],
                                         @"首次连接请与 Mac 终端逐位核对指纹；地址含访问令牌，请勿分享。");
    securityNote.accessibilityIdentifier = @"opd.bridge.securityNoteLabel";

    UIStackView *content = OPDMakeVerticalStack(@[
        header, hint, urlRow, self.saveCheckButton, fpRow, self.bridgeProgressLabel, securityNote,
    ], 9.0);
    [content setCustomSpacing:11.0 afterView:hint];
    [content setCustomSpacing:11.0 afterView:self.saveCheckButton];
    [self.bridgeCard addSubview:content];
    [NSLayoutConstraint activateConstraints:@[
        [content.topAnchor constraintEqualToAnchor:self.bridgeCard.topAnchor constant:14.0],
        [content.leadingAnchor constraintEqualToAnchor:self.bridgeCard.leadingAnchor constant:15.0],
        [content.trailingAnchor constraintEqualToAnchor:self.bridgeCard.trailingAnchor constant:-15.0],
        [content.bottomAnchor constraintEqualToAnchor:self.bridgeCard.bottomAnchor constant:-13.0],
    ]];
}

- (void)buildUpdateCard {
    self.updateCard = OPDMakeCardView();
    self.updateCard.accessibilityIdentifier = @"opd.update.card";

    self.dryRunBadge = [[OPDPillLabel alloc] init];
    self.dryRunBadge.translatesAutoresizingMaskIntoConstraints = NO;
    self.dryRunBadge.contentInsets = UIEdgeInsetsMake(4.0, 8.0, 4.0, 8.0);
    self.dryRunBadge.font = [UIFont systemFontOfSize:11.0 weight:UIFontWeightBold];
    self.dryRunBadge.textColor = [UIColor systemOrangeColor];
    self.dryRunBadge.backgroundColor = [[UIColor systemOrangeColor] colorWithAlphaComponent:0.15];
    self.dryRunBadge.layer.cornerRadius = 9.0;
    self.dryRunBadge.layer.masksToBounds = YES;
    self.dryRunBadge.text = @"演练模式";
    self.dryRunBadge.accessibilityIdentifier = @"opd.update.dryRunBadge";
    self.dryRunBadge.hidden = YES;
    [self.dryRunBadge setContentHuggingPriority:UILayoutPriorityRequired forAxis:UILayoutConstraintAxisHorizontal];
    [self.dryRunBadge setContentCompressionResistancePriority:UILayoutPriorityRequired forAxis:UILayoutConstraintAxisHorizontal];

    UIStackView *header = [self makeCardHeaderWithSymbol:@"shippingbox.fill" tint:[UIColor systemTealColor]
                                                   title:@"可用更新" accessory:self.dryRunBadge];

    self.updatePlaceholderLabel = OPDMakeLabel([UIFont systemFontOfSize:13.5 weight:UIFontWeightRegular],
                                               [UIColor secondaryLabelColor],
                                               @"尚未获取更新清单。\n配置 Mac 桥接并点按“保存并检查”后，这里会显示已签名验证的版本、文件与说明。");
    self.updatePlaceholderLabel.accessibilityIdentifier = @"opd.update.placeholderLabel";

    self.updateReleaseLabel = OPDMakeLabel([UIFont systemFontOfSize:24.0 weight:UIFontWeightBold],
                                           [UIColor labelColor], @"v0.1.6");
    self.updateReleaseLabel.numberOfLines = 1;
    self.updateReleaseLabel.accessibilityIdentifier = @"opd.update.releaseLabel";

    self.slotTagLabel = [[OPDPillLabel alloc] init];
    self.slotTagLabel.translatesAutoresizingMaskIntoConstraints = NO;
    self.slotTagLabel.contentInsets = UIEdgeInsetsMake(4.0, 8.0, 4.0, 8.0);
    self.slotTagLabel.font = [UIFont systemFontOfSize:11.0 weight:UIFontWeightBold];
    self.slotTagLabel.textColor = [UIColor systemIndigoColor];
    self.slotTagLabel.backgroundColor = [[UIColor systemIndigoColor] colorWithAlphaComponent:0.14];
    self.slotTagLabel.layer.cornerRadius = 9.0;
    self.slotTagLabel.layer.masksToBounds = YES;
    self.slotTagLabel.text = @"NEXT 槽";
    self.slotTagLabel.accessibilityIdentifier = @"opd.update.slotTagLabel";
    [self.slotTagLabel setContentHuggingPriority:UILayoutPriorityRequired forAxis:UILayoutConstraintAxisHorizontal];
    [self.slotTagLabel setContentCompressionResistancePriority:UILayoutPriorityRequired forAxis:UILayoutConstraintAxisHorizontal];

    UIView *releaseSpacer = [[UIView alloc] init];
    releaseSpacer.translatesAutoresizingMaskIntoConstraints = NO;
    UIStackView *releaseRow = OPDMakeHorizontalStack(@[self.updateReleaseLabel, self.slotTagLabel, releaseSpacer], 8.0);
    releaseRow.alignment = UIStackViewAlignmentCenter;

    self.updateBuildLabel = OPDMakeLabel([UIFont monospacedSystemFontOfSize:13.0 weight:UIFontWeightMedium],
                                         [UIColor labelColor], @"--");
    self.updateBuildLabel.accessibilityIdentifier = @"opd.update.buildLabel";
    self.updateSlotLabel = OPDMakeLabel([UIFont systemFontOfSize:14.0 weight:UIFontWeightRegular],
                                        [UIColor labelColor], @"NEXT（next）· Stable 不受影响");
    self.updateSlotLabel.accessibilityIdentifier = @"opd.update.slotLabel";
    self.updateFilesLabel = OPDMakeLabel([UIFont systemFontOfSize:14.0 weight:UIFontWeightRegular],
                                         [UIColor labelColor], @"--");
    self.updateFilesLabel.accessibilityIdentifier = @"opd.update.filesLabel";
    self.updateBundleShaLabel = OPDMakeLabel([UIFont monospacedSystemFontOfSize:13.0 weight:UIFontWeightMedium],
                                             [UIColor labelColor], @"--");
    self.updateBundleShaLabel.accessibilityIdentifier = @"opd.update.bundleShaLabel";

    UIImageView *sigIcon = OPDMakeSymbolView(@"checkmark.shield.fill", 15.0, UIImageSymbolWeightSemibold, [UIColor systemGreenColor]);
    self.updateSignatureLabel = OPDMakeLabel([UIFont systemFontOfSize:14.0 weight:UIFontWeightSemibold],
                                             [UIColor labelColor], @"签名已验证 · 已固定公钥指纹");
    self.updateSignatureLabel.accessibilityIdentifier = @"opd.update.signatureLabel";
    [self.updateSignatureLabel setContentCompressionResistancePriority:UILayoutPriorityDefaultLow
                                                                forAxis:UILayoutConstraintAxisHorizontal];
    UIStackView *sigRow = OPDMakeHorizontalStack(@[sigIcon, self.updateSignatureLabel], 6.0);
    sigRow.alignment = UIStackViewAlignmentCenter;
    [sigIcon setContentHuggingPriority:UILayoutPriorityRequired forAxis:UILayoutConstraintAxisHorizontal];

    NSArray<UIView *> *kvRows = @[
        [self makeKeyValueRowWithCaption:@"目标构建" valueView:self.updateBuildLabel],
        [self makeKeyValueRowWithCaption:@"目标槽位" valueView:self.updateSlotLabel],
        [self makeKeyValueRowWithCaption:@"更新包" valueView:self.updateFilesLabel],
        [self makeKeyValueRowWithCaption:@"签名状态" valueView:sigRow],
        [self makeKeyValueRowWithCaption:@"包 SHA-256" valueView:self.updateBundleShaLabel],
    ];
    UIStackView *kvStack = OPDMakeVerticalStack(kvRows, 7.0);

    UILabel *notesCaption = OPDMakeLabel([UIFont systemFontOfSize:12.5 weight:UIFontWeightSemibold],
                                         [UIColor secondaryLabelColor], @"更新说明");
    notesCaption.numberOfLines = 1;
    self.updateNotesLabel = OPDMakeLabel([UIFont systemFontOfSize:13.5 weight:UIFontWeightRegular],
                                         [UIColor labelColor], @"--");
    self.updateNotesLabel.accessibilityIdentifier = @"opd.update.notesLabel";
    UILabel *instructionsCaption = OPDMakeLabel([UIFont systemFontOfSize:12.5 weight:UIFontWeightSemibold],
                                                [UIColor secondaryLabelColor], @"操作步骤");
    instructionsCaption.numberOfLines = 1;
    self.updateInstructionsLabel = OPDMakeLabel([UIFont systemFontOfSize:13.5 weight:UIFontWeightRegular],
                                                [UIColor labelColor], @"--");
    self.updateInstructionsLabel.accessibilityIdentifier = @"opd.update.instructionsLabel";

    self.updateTransportLabel = OPDMakeLabel([UIFont systemFontOfSize:11.5 weight:UIFontWeightRegular],
                                             [UIColor tertiaryLabelColor], @"--");
    self.updateTransportLabel.accessibilityIdentifier = @"opd.update.transportLabel";

    self.manifestButton = [UIButton buttonWithType:UIButtonTypeSystem];
    self.manifestButton.translatesAutoresizingMaskIntoConstraints = NO;
    self.manifestButton.accessibilityIdentifier = @"opd.update.manifestButton";
    UIButtonConfiguration *manifestConfig = [UIButtonConfiguration borderedButtonConfiguration];
    manifestConfig.title = @"查看更新包清单";
    manifestConfig.image = [UIImage systemImageNamed:@"list.bullet.rectangle"];
    manifestConfig.imagePadding = 6.0;
    manifestConfig.cornerStyle = UIButtonConfigurationCornerStyleLarge;
    manifestConfig.contentInsets = NSDirectionalEdgeInsetsMake(9.0, 12.0, 9.0, 12.0);
    manifestConfig.baseForegroundColor = [UIColor systemBlueColor];
    manifestConfig.titleTextAttributesTransformer = OPDTextAttributes([UIFont systemFontOfSize:14.0 weight:UIFontWeightSemibold]);
    manifestConfig.preferredSymbolConfigurationForImage = [UIImageSymbolConfiguration configurationWithPointSize:13.0 weight:UIImageSymbolWeightSemibold];
    self.manifestButton.configuration = manifestConfig;
    [self.manifestButton addTarget:self action:@selector(onManifestTapped) forControlEvents:UIControlEventTouchUpInside];
    [self.manifestButton.heightAnchor constraintEqualToConstant:40.0].active = YES;

    self.updateContentStack = OPDMakeVerticalStack(@[
        releaseRow, kvStack,
        notesCaption, self.updateNotesLabel,
        instructionsCaption, self.updateInstructionsLabel,
        self.updateTransportLabel, self.manifestButton,
    ], 7.0);
    [self.updateContentStack setCustomSpacing:9.0 afterView:releaseRow];
    [self.updateContentStack setCustomSpacing:9.0 afterView:kvStack];
    [self.updateContentStack setCustomSpacing:9.0 afterView:self.updateNotesLabel];
    [self.updateContentStack setCustomSpacing:10.0 afterView:self.updateInstructionsLabel];
    [self.updateContentStack setCustomSpacing:9.0 afterView:self.updateTransportLabel];
    self.updateContentStack.hidden = YES;
    self.updateContentStack.accessibilityIdentifier = @"opd.update.contentStack";

    UIStackView *content = OPDMakeVerticalStack(@[header, self.updatePlaceholderLabel, self.updateContentStack], 9.0);
    [content setCustomSpacing:10.0 afterView:header];
    [self.updateCard addSubview:content];
    [NSLayoutConstraint activateConstraints:@[
        [content.topAnchor constraintEqualToAnchor:self.updateCard.topAnchor constant:14.0],
        [content.leadingAnchor constraintEqualToAnchor:self.updateCard.leadingAnchor constant:15.0],
        [content.trailingAnchor constraintEqualToAnchor:self.updateCard.trailingAnchor constant:-15.0],
        [content.bottomAnchor constraintEqualToAnchor:self.updateCard.bottomAnchor constant:-14.0],
    ]];
}

- (void)buildActionCard {
    self.actionCard = OPDMakeCardView();
    self.actionCard.accessibilityIdentifier = @"opd.action.card";

    UIStackView *header = [self makeCardHeaderWithSymbol:@"play.circle.fill" tint:[UIColor systemBlueColor]
                                                   title:@"执行更新" accessory:nil];

    self.primaryButton = [UIButton buttonWithType:UIButtonTypeSystem];
    self.primaryButton.translatesAutoresizingMaskIntoConstraints = NO;
    self.primaryButton.accessibilityIdentifier = @"opd.action.primaryButton";
    self.primaryButton.accessibilityLabel = @"一键拉取并更新";
    [self.primaryButton addTarget:self action:@selector(onPrimaryButtonTapped) forControlEvents:UIControlEventTouchUpInside];
    [self.primaryButton.heightAnchor constraintGreaterThanOrEqualToConstant:52.0].active = YES;

    self.actionExplanationLabel = OPDMakeLabel([UIFont systemFontOfSize:13.0 weight:UIFontWeightRegular],
                                               [UIColor secondaryLabelColor],
                                               @"请先配置 Mac 桥接并检查更新。");
    self.actionExplanationLabel.accessibilityIdentifier = @"opd.action.explanationLabel";

    self.statusMessageLabel = OPDMakeLabel([UIFont systemFontOfSize:14.5 weight:UIFontWeightMedium],
                                           [UIColor labelColor], @"等待桥接状态…");
    self.statusMessageLabel.accessibilityIdentifier = @"opd.action.statusMessageLabel";

    self.progressView = [[UIProgressView alloc] initWithProgressViewStyle:UIProgressViewStyleDefault];
    self.progressView.translatesAutoresizingMaskIntoConstraints = NO;
    self.progressView.trackTintColor = [UIColor systemFillColor];
    self.progressView.progressTintColor = [UIColor systemBlueColor];
    self.progressView.accessibilityIdentifier = @"opd.action.progressView";
    [self.progressView.heightAnchor constraintEqualToConstant:5.0].active = YES;

    self.progressLabel = OPDMakeLabel([UIFont systemFontOfSize:12.0 weight:UIFontWeightRegular],
                                      [UIColor secondaryLabelColor], @"步骤 0/4 · 等待开始");
    self.progressLabel.accessibilityIdentifier = @"opd.action.progressLabel";

    NSArray<NSString *> *defaultCaptions = OPDDefaultStepCaptions();
    OPDStepRowView *step1 = [[OPDStepRowView alloc] initWithTitle:@"确认更新"
                                                          caption:defaultCaptions[0]
                                                       identifier:@"opd.action.step1"];
    OPDStepRowView *step2 = [[OPDStepRowView alloc] initWithTitle:@"重启到 ColorOS"
                                                          caption:defaultCaptions[1]
                                                       identifier:@"opd.action.step2"];
    OPDStepRowView *step3 = [[OPDStepRowView alloc] initWithTitle:@"Mac 写 NEXT / 回读"
                                                          caption:defaultCaptions[2]
                                                       identifier:@"opd.action.step3"];
    OPDStepRowView *step4 = [[OPDStepRowView alloc] initWithTitle:@"手动回到 iPadOS NEXT"
                                                          caption:defaultCaptions[3]
                                                       identifier:@"opd.action.step4"];
    self.stepRows = @[step1, step2, step3, step4];
    UIStackView *steps = OPDMakeVerticalStack((NSArray<UIView *> *)self.stepRows, 5.0);
    steps.accessibilityIdentifier = @"opd.action.stepsContainer";

    self.resultBox = [[UIView alloc] init];
    self.resultBox.translatesAutoresizingMaskIntoConstraints = NO;
    self.resultBox.backgroundColor = [[UIColor systemGreenColor] colorWithAlphaComponent:0.11];
    self.resultBox.layer.cornerRadius = 14.0;
    self.resultBox.layer.cornerCurve = kCACornerCurveContinuous;
    self.resultBox.accessibilityIdentifier = @"opd.action.resultBox";
    self.resultBox.hidden = YES;

    self.resultTitleLabel = OPDMakeLabel([UIFont systemFontOfSize:15.0 weight:UIFontWeightBold],
                                         [UIColor labelColor], @"NEXT 已写入并通过回读校验");
    self.resultTitleLabel.accessibilityIdentifier = @"opd.action.resultTitle";
    self.resultDetailLabel = OPDMakeLabel([UIFont systemFontOfSize:12.5 weight:UIFontWeightRegular],
                                          [UIColor labelColor], @"--");
    self.resultDetailLabel.accessibilityIdentifier = @"opd.action.resultDetail";
    self.nextStepsLabel = OPDMakeLabel([UIFont systemFontOfSize:12.5 weight:UIFontWeightMedium],
                                       [UIColor secondaryLabelColor], @"--");
    self.nextStepsLabel.accessibilityIdentifier = @"opd.action.nextStepsLabel";
    UIStackView *resultStack = OPDMakeVerticalStack(@[self.resultTitleLabel, self.resultDetailLabel, self.nextStepsLabel], 4.0);
    [self.resultBox addSubview:resultStack];
    [NSLayoutConstraint activateConstraints:@[
        [resultStack.topAnchor constraintEqualToAnchor:self.resultBox.topAnchor constant:11.0],
        [resultStack.leadingAnchor constraintEqualToAnchor:self.resultBox.leadingAnchor constant:12.0],
        [resultStack.trailingAnchor constraintEqualToAnchor:self.resultBox.trailingAnchor constant:-12.0],
        [resultStack.bottomAnchor constraintEqualToAnchor:self.resultBox.bottomAnchor constant:-11.0],
    ]];

    UIStackView *content = OPDMakeVerticalStack(@[
        header, self.primaryButton, self.actionExplanationLabel,
        self.statusMessageLabel, self.progressView, self.progressLabel,
        steps, self.resultBox,
    ], 9.0);
    [content setCustomSpacing:10.0 afterView:header];
    [content setCustomSpacing:7.0 afterView:self.primaryButton];
    [content setCustomSpacing:11.0 afterView:self.actionExplanationLabel];
    [content setCustomSpacing:6.0 afterView:self.statusMessageLabel];
    [content setCustomSpacing:5.0 afterView:self.progressView];
    [content setCustomSpacing:12.0 afterView:self.progressLabel];
    [content setCustomSpacing:11.0 afterView:steps];
    [self.actionCard addSubview:content];
    [NSLayoutConstraint activateConstraints:@[
        [content.topAnchor constraintEqualToAnchor:self.actionCard.topAnchor constant:14.0],
        [content.leadingAnchor constraintEqualToAnchor:self.actionCard.leadingAnchor constant:15.0],
        [content.trailingAnchor constraintEqualToAnchor:self.actionCard.trailingAnchor constant:-15.0],
        [content.bottomAnchor constraintEqualToAnchor:self.actionCard.bottomAnchor constant:-14.0],
    ]];
}

- (void)buildFooter {
    self.safetyLabel = OPDMakeLabel([UIFont systemFontOfSize:11.5 weight:UIFontWeightRegular],
                                    [UIColor secondaryLabelColor],
                                    @"本 App 不写任何系统分区；只调用 opd-debugd 本地接口 /v1/hwinfo 与 /v1/power。更新包留在 Mac，不通过局域网传输。");
    self.safetyLabel.textAlignment = NSTextAlignmentCenter;
    self.safetyLabel.accessibilityIdentifier = @"opd.footer.safetyLabel";
    self.versionLabel = OPDMakeLabel([UIFont systemFontOfSize:11.0 weight:UIFontWeightRegular],
                                     [UIColor tertiaryLabelColor],
                                     @"OPDUpdate v0.1.6 (1) · 签名清单校验 · TOFU 公钥固定");
    self.versionLabel.textAlignment = NSTextAlignmentCenter;
    self.versionLabel.accessibilityIdentifier = @"opd.footer.versionLabel";
    self.footerStack = OPDMakeVerticalStack(@[self.safetyLabel, self.versionLabel], 3.0);
    self.footerStack.alignment = UIStackViewAlignmentFill;
}

- (UIToolbar *)makeURLKeyboardToolbar {
    UIToolbar *toolbar = [[UIToolbar alloc] initWithFrame:CGRectMake(0.0, 0.0, 320.0, 44.0)];
    toolbar.barStyle = UIBarStyleDefault;
    UIBarButtonItem *paste = [[UIBarButtonItem alloc] initWithTitle:@"粘贴"
                                                              style:UIBarButtonItemStylePlain
                                                             target:self
                                                             action:@selector(onPasteTapped)];
    paste.accessibilityIdentifier = @"opd.bridge.keyboardPasteButton";
    UIBarButtonItem *flexible = [[UIBarButtonItem alloc] initWithBarButtonSystemItem:UIBarButtonSystemItemFlexibleSpace
                                                                              target:nil
                                                                              action:nil];
    UIBarButtonItem *done = [[UIBarButtonItem alloc] initWithTitle:@"完成"
                                                             style:UIBarButtonItemStyleProminent
                                                            target:self
                                                            action:@selector(dismissKeyboard)];
    done.accessibilityIdentifier = @"opd.bridge.keyboardDoneButton";
    toolbar.items = @[paste, flexible, done];
    [toolbar sizeToFit];
    return toolbar;
}

#pragma mark - Saved URL

- (void)loadSavedStateIntoField {
    if (self.savedURLString.length > 0) {
        self.urlField.text = self.savedURLString;
    }
}

- (void)saveURLString:(NSString *)url {
    self.savedURLString = url;
    if (url.length > 0) {
        [self.defaults setObject:url forKey:OPDSavedURLDefaultsKey];
    } else {
        [self.defaults removeObjectForKey:OPDSavedURLDefaultsKey];
    }
}

#pragma mark - State helpers

- (BOOL)isBusy {
    return self.checking || self.ackBusy || self.powerBusy;
}

- (BOOL)isSessionActive {
    return self.envelope != nil && self.status != nil && OPDPhaseAllowsPolling(self.status.phase);
}

- (nullable NSString *)currentOriginForDisplay {
    OPDBridgeEndpoint *parsed = OPDNormalizeBridgeInput(self.urlField.text ?: @"", NULL);
    if (parsed != nil) return parsed.origin;
    if (self.endpoint != nil) return self.endpoint.origin;
    return nil;
}

- (NSString *)shortTitleForBridgeError:(NSString *)message {
    if ([message containsString:@"签名"]) return @"签名校验失败";
    if ([message containsString:@"公钥"] || [message containsString:@"指纹"] || [message containsString:@"配对"]) return @"公钥指纹异常";
    if ([message containsString:@"无法连接"] || [message containsString:@"超时"] || [message containsString:@"离线"]) return @"Mac 桥接离线";
    if ([message containsString:@"404"]) return @"地址或令牌无效";
    if ([message containsString:@"清单"] || [message containsString:@"载荷"]) return @"更新清单无效";
    if ([message containsString:@"地址"]) return @"桥接地址无效";
    return @"桥接检查失败";
}

- (NSString *)phaseDisplayNameForPhase:(NSString *)phase {
    if ([phase isEqualToString:@"ready"]) return @"等待确认";
    if ([phase isEqualToString:@"dry_run"]) return @"演练完成";
    if ([phase isEqualToString:@"accepted"]) return @"已确认";
    if ([phase isEqualToString:@"waiting_device"]) return @"等待设备";
    if ([phase isEqualToString:@"applying"]) return @"写入中";
    if ([phase isEqualToString:@"applied"]) return @"已完成";
    if ([phase isEqualToString:@"failed"]) return @"失败";
    if ([phase isEqualToString:@"timeout"]) return @"超时";
    return phase.length ? phase : @"未知";
}

- (UIColor *)phasePillColorForPhase:(NSString *)phase {
    if ([phase isEqualToString:@"applied"]) return [[UIColor systemGreenColor] colorWithAlphaComponent:0.78];
    if ([phase isEqualToString:@"failed"] || [phase isEqualToString:@"timeout"]) return [[UIColor systemRedColor] colorWithAlphaComponent:0.78];
    if ([phase isEqualToString:@"dry_run"]) return [[UIColor systemOrangeColor] colorWithAlphaComponent:0.82];
    if ([phase isEqualToString:@"accepted"] || [phase isEqualToString:@"waiting_device"] || [phase isEqualToString:@"applying"]) {
        return [[UIColor systemBlueColor] colorWithAlphaComponent:0.72];
    }
    return [[UIColor whiteColor] colorWithAlphaComponent:0.18];
}

- (OPDDeviceAckInfo *)currentDeviceAckInfo {
    NSString *fallback = UIDevice.currentDevice.systemVersion;
    if (self.hwSnapshot != nil) {
        return [self.hwSnapshot deviceAckInfoWithFallbackOSVersion:fallback];
    }
    return OPDFallbackDeviceAckInfo(fallback);
}

#pragma mark - Refresh UI

- (void)refreshUI {
    [self refreshHeroUI];
    [self refreshHardwareUI];
    [self refreshBridgeUI];
    [self refreshUpdateUI];
    [self refreshActionUI];
}

- (void)refreshHeroUI {
    UIColor *dotColor = OPDHeroGrayColor();
    UIColor *pillColor = [[UIColor whiteColor] colorWithAlphaComponent:0.18];
    NSString *statusText = @"尚未配置 Mac 桥接";
    NSString *phaseText = @"未配置";
    NSString *rawPhase = @"none";

    if (self.checking) {
        statusText = @"正在连接 Mac 桥接并校验更新清单…";
        phaseText = @"检查中";
        rawPhase = @"checking";
        dotColor = OPDHeroBlueColor();
    } else if (self.bridgeError != nil) {
        statusText = self.bridgeErrorShort.length ? self.bridgeErrorShort : @"桥接检查失败";
        phaseText = @"异常";
        rawPhase = @"error";
        dotColor = OPDHeroRedColor();
        pillColor = [[UIColor systemRedColor] colorWithAlphaComponent:0.72];
    } else if (self.envelope != nil && self.status != nil) {
        OPDStatus *st = self.status;
        NSString *phase = st.phase;
        rawPhase = phase;
        dotColor = OPDHeroBlueColor();
        pillColor = [self phasePillColorForPhase:phase];
        if (self.statusRefreshError != nil) {
            statusText = @"状态刷新失败，正在重试…";
            phaseText = [self phaseDisplayNameForPhase:phase];
            dotColor = OPDHeroOrangeColor();
        } else if ([phase isEqualToString:@"ready"]) {
            phaseText = self.envelope.payload.dryRun ? @"演练就绪" : @"等待确认";
            if (self.envelope.payload.dryRun) {
                statusText = @"演练模式：更新包已就绪，等待确认";
                dotColor = OPDHeroOrangeColor();
                pillColor = [[UIColor systemOrangeColor] colorWithAlphaComponent:0.78];
            } else {
                statusText = @"桥接在线 · 更新包已就绪，等待确认";
                dotColor = OPDHeroGreenColor();
            }
        } else if ([phase isEqualToString:@"dry_run"]) {
            statusText = @"演练完成（未写盘、未重启）";
            phaseText = @"演练完成";
            dotColor = OPDHeroOrangeColor();
            pillColor = [[UIColor systemOrangeColor] colorWithAlphaComponent:0.82];
        } else if ([phase isEqualToString:@"accepted"]) {
            statusText = @"已确认，等待平板重启到 ColorOS…";
            phaseText = @"已确认";
        } else if ([phase isEqualToString:@"waiting_device"]) {
            statusText = @"等待 ColorOS ADB 上线…";
            phaseText = @"等待设备";
        } else if ([phase isEqualToString:@"applying"]) {
            statusText = @"Mac 正在备份并写入 NEXT…";
            phaseText = @"写入中";
        } else if ([phase isEqualToString:@"applied"]) {
            statusText = @"NEXT 已写入并回读校验；请手动重启回 iPadOS NEXT";
            phaseText = @"已完成";
            dotColor = OPDHeroGreenColor();
            pillColor = [[UIColor systemGreenColor] colorWithAlphaComponent:0.78];
        } else if ([phase isEqualToString:@"failed"]) {
            statusText = @"Mac 写入失败，请查看说明";
            phaseText = @"失败";
            dotColor = OPDHeroRedColor();
            pillColor = [[UIColor systemRedColor] colorWithAlphaComponent:0.78];
        } else if ([phase isEqualToString:@"timeout"]) {
            statusText = @"等待 ColorOS 上线超时";
            phaseText = @"超时";
            dotColor = OPDHeroRedColor();
            pillColor = [[UIColor systemRedColor] colorWithAlphaComponent:0.78];
        } else {
            statusText = st.message.length ? OPDTruncate(st.message, 80) : @"桥接已连接";
            phaseText = [self phaseDisplayNameForPhase:phase];
            dotColor = OPDHeroBlueColor();
        }
    } else if (self.envelope != nil) {
        statusText = @"更新清单已验证，正在读取桥接状态…";
        phaseText = @"检查中";
        rawPhase = @"checking";
        dotColor = OPDHeroBlueColor();
    } else if (self.bridgeInfoIsWarning) {
        statusText = @"桥接需要重新检查并核对指纹";
        phaseText = @"待配对";
        rawPhase = @"unpaired";
        dotColor = OPDHeroOrangeColor();
    } else if (self.urlField.text.length > 0) {
        statusText = @"已填写桥接地址，等待检查";
        phaseText = @"待检查";
        rawPhase = @"idle";
    }

    self.statusDot.backgroundColor = dotColor;
    self.statusLabel.text = statusText;
    self.phaseLabel.text = phaseText;
    self.phaseLabel.backgroundColor = pillColor;
    self.phaseLabel.accessibilityValue = rawPhase;
}

- (void)refreshHardwareUI {
    OPDHwSnapshot *snap = self.hwSnapshot;
    if (snap != nil) {
        BOOL power = snap.powerAvailable;
        self.hwStateLabel.text = power ? @"opd-debugd 已连接" : @"重启接口不可用";
        self.hwStateLabel.textColor = power ? [UIColor systemGreenColor] : [UIColor systemOrangeColor];
        self.hwStateLabel.backgroundColor = power ? [[UIColor systemGreenColor] colorWithAlphaComponent:0.14]
                                                   : [[UIColor systemOrangeColor] colorWithAlphaComponent:0.16];

        NSString *osVersion = snap.osVersion.length ? snap.osVersion : @"未知版本";
        NSString *osBuild = snap.osBuild.length ? snap.osBuild : @"未知构建";
        self.hwOSLabel.text = [NSString stringWithFormat:@"iPadOS %@（%@）", osVersion, osBuild];
        self.hwOSDetailLabel.text = @"系统版本 / 构建 · 来自 /v1/hwinfo";

        self.hwKernelLabel.text = snap.kernelBuildId.length ? [NSString stringWithFormat:@"内核 %@", snap.kernelBuildId]
                                                             : @"内核构建 ID 未知";
        NSMutableArray<NSString *> *kernelParts = [NSMutableArray array];
        if (snap.releaseTag.length) [kernelParts addObject:[NSString stringWithFormat:@"release %@", snap.releaseTag]];
        if (snap.gitSha.length) [kernelParts addObject:[NSString stringWithFormat:@"git %@", OPDShortHash(snap.gitSha, 8)]];
        if (snap.slot.length) [kernelParts addObject:[NSString stringWithFormat:@"slot %@", snap.slot]];
        self.hwKernelDetailLabel.text = kernelParts.count ? [kernelParts componentsJoinedByString:@" · "] : @"未提供内核发布信息";

        self.hwBootLabel.text = snap.boot.length ? [NSString stringWithFormat:@"启动来源 %@", snap.boot] : @"启动来源未知";
        self.hwBootDetailLabel.text = snap.slot.length ? [NSString stringWithFormat:@"当前槽位 %@", snap.slot]
                                                        : @"来自 kern.opd2515.build_info";

        self.hwPowerLabel.text = power ? @"重启接口可用" : @"重启接口不可用";
        self.hwPowerDetailLabel.text = power ? @"opd-debugd /v1/power · 仅确认后调用"
                                              : @"当前内核未暴露重启 sysctl，无法切换到 ColorOS";

        if (snap.batteryValid) {
            NSString *state = snap.batteryChargeLimitPaused ? @"限充暂停"
                : (snap.batteryCharging ? @"充电中" : (snap.batteryUsbOnline ? @"USB 供电" : @"电池供电"));
            self.hwBatteryLabel.text = [NSString stringWithFormat:@"电量 %ld%% · %@", (long)snap.batterySocPct, state];
            self.hwBatteryDetailLabel.text = [NSString stringWithFormat:@"电池 %.1f°C · 来自 opd-debugd 遥测", snap.batteryTempC];
        } else {
            self.hwBatteryLabel.text = @"电池遥测不可用";
            self.hwBatteryDetailLabel.text = @"opd-debugd 暂未提供电量计数据";
        }
        return;
    }

    if (self.hwLoading) {
        self.hwStateLabel.text = @"读取中…";
        self.hwStateLabel.textColor = [UIColor secondaryLabelColor];
        self.hwStateLabel.backgroundColor = [UIColor tertiarySystemFillColor];
        self.hwOSLabel.text = @"正在读取本机 opd-debugd…";
        self.hwOSDetailLabel.text = @"GET 127.0.0.1:2727/v1/hwinfo";
        self.hwKernelLabel.text = @"--";
        self.hwKernelDetailLabel.text = @"等待内核构建信息";
        self.hwBootLabel.text = @"--";
        self.hwBootDetailLabel.text = @"等待启动来源";
        self.hwPowerLabel.text = @"--";
        self.hwPowerDetailLabel.text = @"等待电源接口状态";
        self.hwBatteryLabel.text = @"--";
        self.hwBatteryDetailLabel.text = @"等待电池遥测";
        return;
    }

    self.hwStateLabel.text = @"opd-debugd 离线";
    self.hwStateLabel.textColor = [UIColor systemRedColor];
    self.hwStateLabel.backgroundColor = [[UIColor systemRedColor] colorWithAlphaComponent:0.14];
    self.hwOSLabel.text = @"未连接本机 opd-debugd";
    self.hwOSDetailLabel.text = self.hwError.length ? self.hwError
                                                    : @"无法连接 opd-debugd（127.0.0.1:2727）。请确认当前运行带 debugd 的内核后下拉刷新。";
    self.hwKernelLabel.text = @"--";
    self.hwKernelDetailLabel.text = @"请确认当前运行的是已启用 debugd 的 iPadOS 内核";
    self.hwBootLabel.text = @"--";
    self.hwBootDetailLabel.text = @"--";
    self.hwPowerLabel.text = @"重启接口不可用";
    self.hwPowerDetailLabel.text = @"opd-debugd 未连接，无法重启到 ColorOS";
    self.hwBatteryLabel.text = @"--";
    self.hwBatteryDetailLabel.text = @"--";
}

- (void)refreshBridgeUI {
    BOOL editable = !(self.isBusy || self.isSessionActive);
    self.urlField.enabled = editable;
    self.pasteButton.enabled = editable;
    self.resetPairingButton.enabled = editable;
    self.saveCheckButton.enabled = editable;

    NSString *origin = [self currentOriginForDisplay];
    NSString *fpText = @"尚未固定";
    UIColor *fpColor = [UIColor secondaryLabelColor];
    if (origin.length > 0) {
        NSData *pinnedKey = nil;
        OPDPinState state = [self.pinStore pinStateForOrigin:origin rawKey:&pinnedKey];
        if (state == OPDPinStateValid) {
            fpText = OPDFingerprintFromRawPublicKey(pinnedKey);
            fpColor = [UIColor labelColor];
        } else if (state == OPDPinStateCorrupt) {
            fpText = @"配对数据损坏，请重置";
            fpColor = [UIColor systemRedColor];
        }
    }
    self.fingerprintLabel.text = fpText;
    self.fingerprintLabel.textColor = fpColor;

    UIButtonConfiguration *saveConfig = [UIButtonConfiguration tintedButtonConfiguration];
    saveConfig.title = self.checking ? @"正在检查…" : @"保存并检查";
    saveConfig.image = [UIImage systemImageNamed:@"checkmark.shield.fill"];
    saveConfig.imagePadding = 7.0;
    saveConfig.cornerStyle = UIButtonConfigurationCornerStyleLarge;
    saveConfig.contentInsets = NSDirectionalEdgeInsetsMake(11.0, 14.0, 11.0, 14.0);
    saveConfig.baseForegroundColor = [UIColor systemBlueColor];
    saveConfig.showsActivityIndicator = self.checking;
    saveConfig.titleTextAttributesTransformer = OPDTextAttributes([UIFont systemFontOfSize:15.5 weight:UIFontWeightSemibold]);
    saveConfig.preferredSymbolConfigurationForImage = [UIImageSymbolConfiguration configurationWithPointSize:14.5 weight:UIImageSymbolWeightSemibold];
    self.saveCheckButton.configuration = saveConfig;
    self.saveCheckButton.enabled = editable;
    self.saveCheckButton.accessibilityValue = self.checking ? @"checking" : @"idle";

    NSString *text = @"";
    UIColor *color = [UIColor secondaryLabelColor];
    if (self.checking) {
        text = @"正在连接 Mac 桥接并校验更新清单与签名…";
        color = [UIColor systemBlueColor];
    } else if (self.bridgeError.length > 0) {
        text = self.bridgeError;
        color = [UIColor systemRedColor];
    } else if (self.bridgeInfoText.length > 0) {
        text = self.bridgeInfoText;
        color = self.bridgeInfoIsWarning ? [UIColor systemOrangeColor] : [UIColor secondaryLabelColor];
    } else if (self.envelope != nil && self.status != nil) {
        text = @"签名已验证 · 已固定公钥指纹 · 桥接在线";
        color = [UIColor systemGreenColor];
    } else if (self.envelope != nil) {
        text = @"更新清单已验证，正在读取桥接状态…";
        color = [UIColor systemBlueColor];
    } else if (self.urlField.text.length > 0) {
        text = @"已填写地址，点按“保存并检查”校验签名与公钥指纹。";
        color = [UIColor secondaryLabelColor];
    } else {
        text = @"输入或粘贴 Mac 终端打印的更新地址后点按“保存并检查”。";
        color = [UIColor secondaryLabelColor];
    }
    self.bridgeProgressLabel.text = text;
    self.bridgeProgressLabel.textColor = color;
}

- (void)refreshUpdateUI {
    BOOL hasEnvelope = (self.envelope != nil);
    self.updatePlaceholderLabel.hidden = hasEnvelope;
    self.updateContentStack.hidden = !hasEnvelope;
    self.dryRunBadge.hidden = !(hasEnvelope && self.envelope.payload.dryRun);
    if (!hasEnvelope) return;

    OPDFeedPayload *payload = self.envelope.payload;
    self.updateReleaseLabel.text = payload.releaseTag;
    self.updateBuildLabel.text = payload.buildId;
    self.updateSlotLabel.text = @"NEXT（next）· Stable 不受影响";
    self.updateFilesLabel.text = [NSString stringWithFormat:@"%lu 个文件 · %@",
                                  (unsigned long)payload.files.count, OPDFormatBytes(payload.bundleBytes)];
    self.updateSignatureLabel.text = @"签名已验证 · 已固定公钥指纹";
    self.updateBundleShaLabel.text = [NSString stringWithFormat:@"%@（前 16 位）", OPDShortHash(payload.bundleSha256, 16)];

    if (payload.notes.count > 0) {
        NSMutableArray<NSString *> *lines = [NSMutableArray arrayWithCapacity:payload.notes.count];
        for (NSString *note in payload.notes) {
            [lines addObject:[@"• " stringByAppendingString:note]];
        }
        self.updateNotesLabel.text = [lines componentsJoinedByString:@"\n"];
    } else {
        self.updateNotesLabel.text = @"（Mac 未提供附加说明）";
    }

    if (payload.apply.instructions.count > 0) {
        NSMutableArray<NSString *> *lines = [NSMutableArray arrayWithCapacity:payload.apply.instructions.count];
        NSUInteger index = 1;
        for (NSString *instruction in payload.apply.instructions) {
            [lines addObject:[NSString stringWithFormat:@"%lu. %@", (unsigned long)index, instruction]];
            index++;
        }
        self.updateInstructionsLabel.text = [lines componentsJoinedByString:@"\n"];
    } else {
        self.updateInstructionsLabel.text = @"（Mac 未提供操作步骤）";
    }
    self.updateTransportLabel.text = payload.transportNote;
    self.updateTransportLabel.hidden = (payload.transportNote.length == 0);
}

- (void)refreshActionUI {
    BOOL busy = self.ackBusy || self.powerBusy;
    BOOL hwPowerOk = (self.hwSnapshot != nil && self.hwSnapshot.powerAvailable);
    NSString *title = @"一键拉取并更新";
    NSString *image = @"arrow.down.circle.fill";
    UIColor *tint = [UIColor systemBlueColor];
    BOOL enabled = NO;
    BOOL spinner = busy;
    NSString *explanation = @"";
    UIColor *explainColor = [UIColor secondaryLabelColor];
    NSString *statusMessage = @"";

    BOOL hasFeed = (self.envelope != nil && self.status != nil && self.endpoint != nil && self.bridgeError == nil);

    if (self.checking) {
        title = @"一键拉取并更新";
        spinner = YES;
        explanation = @"正在检查 Mac 桥接与更新清单，请稍候…";
        statusMessage = @"正在校验签名与公钥指纹…";
    } else if (busy) {
        title = self.ackBusy ? @"正在发送确认…" : @"正在请求重启…";
        spinner = YES;
        explanation = @"正在与 Mac 桥接和 opd-debugd 通信，请稍候…";
        statusMessage = self.status.message.length ? OPDTruncate(self.status.message, 300) : @"正在处理…";
    } else if (!hasFeed) {
        if (self.bridgeError.length > 0) {
            explanation = @"无法更新：请先解决上方 Mac 桥接检查失败的问题，然后重新点按“保存并检查”。";
            explainColor = [UIColor systemRedColor];
            statusMessage = @"桥接未就绪，更新按钮已禁用。";
        } else if (self.envelope != nil && self.status == nil) {
            explanation = @"正在读取 Mac 桥接状态…";
            statusMessage = @"更新清单已验证，等待桥接状态。";
        } else if (self.urlField.text.length == 0) {
            explanation = @"请先填写或粘贴 Mac 终端打印的更新地址，并点按“保存并检查”。";
            statusMessage = @"尚未配置 Mac 桥接。";
        } else {
            explanation = @"等待桥接检查完成；签名与指纹校验通过后更新按钮才会启用。";
            statusMessage = @"尚未检查 Mac 桥接。";
        }
    } else {
        OPDFeedPayload *payload = self.envelope.payload;
        OPDStatus *st = self.status;
        NSString *phase = st.phase;
        BOOL dry = payload.dryRun;
        statusMessage = st.message.length ? OPDTruncate(st.message, 300) : @"—";

        if ([phase isEqualToString:@"ready"]) {
            if (dry) {
                title = @"演练：模拟拉取";
                image = @"play.circle.fill";
                tint = [UIColor systemIndigoColor];
                enabled = YES;
                if (self.lastActionError.length > 0) {
                    explanation = [NSString stringWithFormat:@"上次确认失败：%@ 可再次点按“演练：模拟拉取”重试。", self.lastActionError];
                    explainColor = [UIColor systemOrangeColor];
                } else {
                    explanation = @"演练模式：Mac 只记录请求，不会写盘、不会重启。更新包文件不通过局域网传输。";
                }
            } else if (!hwPowerOk) {
                enabled = NO;
                explanation = @"本机 opd-debugd 电源接口不可用，无法重启到 ColorOS，已禁用更新。请确认已启动带 debugd 的内核后下拉刷新。";
                explainColor = [UIColor systemRedColor];
            } else if (self.lastActionError.length > 0) {
                enabled = YES;
                explanation = [NSString stringWithFormat:@"上次确认失败：%@ 可再次点按“一键拉取并更新”重试。", self.lastActionError];
                explainColor = [UIColor systemOrangeColor];
            } else {
                enabled = YES;
                explanation = @"确认后 Mac 会先备份 p17，再写入 NEXT 的 6 个文件并回读校验；Stable 槽不会改动。请保持 USB-C 连接与供电。";
            }
        } else if ([phase isEqualToString:@"accepted"] || [phase isEqualToString:@"waiting_device"]) {
            if (dry) {
                title = @"等待 Mac 状态";
                enabled = NO;
                explanation = @"演练会话不会重启设备。";
            } else if (hwPowerOk) {
                title = @"重试重启到 ColorOS";
                image = @"arrow.clockwise.circle.fill";
                tint = [UIColor systemOrangeColor];
                enabled = YES;
                if (self.lastActionError.length > 0) {
                    explanation = [NSString stringWithFormat:@"重启请求失败：%@ 可点按“重试重启到 ColorOS”；重复确认不会重复写入。", self.lastActionError];
                    explainColor = [UIColor systemOrangeColor];
                } else {
                    explanation = @"Mac 已收到确认，等待平板重启到 ColorOS。若平板尚未重启，可点按“重试重启到 ColorOS”。";
                }
            } else {
                title = @"等待 Mac 状态";
                enabled = NO;
                explanation = @"Mac 已收到确认，但本机 opd-debugd 重启接口不可用；请在 Mac 终端重启 bridge 后重新检查。";
                explainColor = [UIColor systemRedColor];
            }
        } else if ([phase isEqualToString:@"applying"]) {
            title = @"Mac 正在写入 NEXT…";
            image = @"hourglass";
            enabled = NO;
            explanation = @"Mac 正在备份 p17 并写入 NEXT，请勿断开 USB-C 或断电。进度每 2 秒自动刷新。";
        } else if ([phase isEqualToString:@"applied"]) {
            title = @"更新已完成";
            image = @"checkmark.circle.fill";
            tint = [UIColor systemGreenColor];
            enabled = NO;
            NSInteger cold = st.result != nil ? st.result.coldVerifiedFiles : -1;
            if (cold >= 0) {
                explanation = [NSString stringWithFormat:@"NEXT 已写入并通过 %ld/6 冷读校验。请长按 音量上+电源 → 选择 iPadOS 27 → NEXT 手动回到 iPadOS。", (long)cold];
            } else {
                explanation = @"NEXT 已写入并完成回读校验。请长按 音量上+电源 → 选择 iPadOS 27 → NEXT 手动回到 iPadOS。";
            }
        } else if ([phase isEqualToString:@"failed"]) {
            title = @"写入失败";
            image = @"xmark.circle.fill";
            tint = [UIColor systemRedColor];
            enabled = NO;
            explanation = [NSString stringWithFormat:@"写入失败：%@ 请查看 Mac 终端日志；修复后在 Mac 重启 bridge 并重新点按“保存并检查”。",
                           OPDTruncate(st.message.length ? st.message : @"Mac 报告写入失败", 180)];
            explainColor = [UIColor systemRedColor];
        } else if ([phase isEqualToString:@"timeout"]) {
            title = @"等待超时";
            image = @"clock.badge.exclamationmark";
            tint = [UIColor systemRedColor];
            enabled = NO;
            explanation = @"等待 ColorOS ADB 上线超时。请检查 USB-C 连接与供电，然后在 Mac 重启 bridge 并重新点按“保存并检查”。";
            explainColor = [UIColor systemRedColor];
        } else if ([phase isEqualToString:@"dry_run"]) {
            title = @"演练已完成";
            image = @"checkmark.circle.fill";
            tint = [UIColor systemOrangeColor];
            enabled = NO;
            explanation = @"演练完成：Mac 已记录请求，未写盘、未重启。";
            explainColor = [UIColor systemOrangeColor];
        } else {
            title = @"不可用";
            enabled = NO;
            explanation = st.message.length ? OPDTruncate(st.message, 200) : @"Mac 桥接返回了未知的会话阶段，请重新检查更新。";
        }
        if (self.statusRefreshError.length > 0) {
            explanation = [NSString stringWithFormat:@"%@ 状态刷新失败：%@", explanation, self.statusRefreshError];
            explainColor = [UIColor systemOrangeColor];
        }
    }

    UIButtonConfiguration *config = [UIButtonConfiguration filledButtonConfiguration];
    config.title = title;
    config.image = [UIImage systemImageNamed:image];
    config.imagePadding = 8.0;
    config.contentInsets = NSDirectionalEdgeInsetsMake(14.0, 18.0, 14.0, 18.0);
    config.cornerStyle = UIButtonConfigurationCornerStyleLarge;
    config.baseBackgroundColor = tint;
    config.baseForegroundColor = [UIColor whiteColor];
    config.showsActivityIndicator = spinner;
    config.titleTextAttributesTransformer = OPDTextAttributes([UIFont systemFontOfSize:17.0 weight:UIFontWeightBold]);
    config.preferredSymbolConfigurationForImage = [UIImageSymbolConfiguration configurationWithPointSize:16.0 weight:UIImageSymbolWeightSemibold];
    self.primaryButton.configuration = config;
    self.primaryButton.enabled = enabled;
    self.primaryButton.accessibilityLabel = title;
    self.primaryButton.accessibilityValue = self.status.phase ?: @"none";

    self.actionExplanationLabel.text = explanation;
    self.actionExplanationLabel.textColor = explainColor;
    self.statusMessageLabel.text = statusMessage.length ? statusMessage : @"—";

    [self updateProgressUI];
    [self updateStepsUI];
    [self updateResultUI];
}

- (void)updateProgressUI {
    float progress = 0.0f;
    UIColor *tint = [UIColor systemBlueColor];
    NSString *label = @"步骤 0/4 · 等待开始";

    if (self.envelope != nil && self.status != nil) {
        OPDStatus *st = self.status;
        NSInteger total = st.progressTotal > 0 ? st.progressTotal : 4;
        NSInteger step = st.progressStep;
        if (st.hasProgress && st.progressTotal > 0) {
            NSInteger clamped = MAX(0, MIN(step, total));
            progress = (float)clamped / (float)total;
            label = [NSString stringWithFormat:@"步骤 %ld/%ld · %@", (long)step, (long)total,
                     st.progressLabel.length ? st.progressLabel : @"处理中"];
        } else if ([st.phase isEqualToString:@"ready"]) {
            progress = 0.0f;
            label = @"步骤 0/4 · 等待 iPad 确认";
        } else if ([st.phase isEqualToString:@"accepted"] || [st.phase isEqualToString:@"waiting_device"]) {
            progress = 0.25f;
            label = @"步骤 1/4 · 已确认，等待 ColorOS";
        } else if ([st.phase isEqualToString:@"applying"]) {
            progress = 0.5f;
            label = @"步骤 2/4 · Mac 正在写入 NEXT";
        } else if ([st.phase isEqualToString:@"applied"]) {
            progress = 0.75f;
            label = @"步骤 3/4 · 已写入并回读校验";
        } else if ([st.phase isEqualToString:@"dry_run"]) {
            progress = 0.25f;
            label = @"步骤 1/4 · 演练完成（未写盘、未重启）";
        } else if ([st.phase isEqualToString:@"failed"]) {
            progress = 0.5f;
            label = @"失败 · 请查看说明";
        } else if ([st.phase isEqualToString:@"timeout"]) {
            progress = 0.25f;
            label = @"超时 · ColorOS 未上线";
        } else {
            label = @"步骤 0/4 · 等待桥接状态";
        }
        if ([st.phase isEqualToString:@"applied"]) {
            tint = [UIColor systemGreenColor];
        } else if ([st.phase isEqualToString:@"failed"] || [st.phase isEqualToString:@"timeout"]) {
            tint = [UIColor systemRedColor];
        } else if ([st.phase isEqualToString:@"dry_run"]
                   || (self.envelope.payload.dryRun && [st.phase isEqualToString:@"ready"])) {
            tint = [UIColor systemOrangeColor];
        }
    } else if (self.checking) {
        label = @"正在校验更新清单…";
    }
    self.progressView.progress = progress;
    self.progressView.progressTintColor = tint;
    self.progressLabel.text = label;
}

- (void)updateStepsUI {
    OPDStepState s1 = OPDStepStatePending, s2 = OPDStepStatePending, s3 = OPDStepStatePending, s4 = OPDStepStatePending;
    if (self.envelope != nil && self.status != nil) {
        OPDStatus *st = self.status;
        NSString *phase = st.phase;
        if ([phase isEqualToString:@"ready"]) {
            s1 = OPDStepStateActive;
        } else if ([phase isEqualToString:@"dry_run"]) {
            s1 = OPDStepStateDone;
        } else if ([phase isEqualToString:@"accepted"] || [phase isEqualToString:@"waiting_device"]) {
            s1 = OPDStepStateDone;
            s2 = OPDStepStateActive;
        } else if ([phase isEqualToString:@"applying"]) {
            s1 = OPDStepStateDone;
            s2 = OPDStepStateDone;
            s3 = OPDStepStateActive;
        } else if ([phase isEqualToString:@"applied"]) {
            s1 = OPDStepStateDone;
            s2 = OPDStepStateDone;
            s3 = OPDStepStateDone;
            s4 = OPDStepStateActive;
        } else if ([phase isEqualToString:@"failed"]) {
            NSInteger step = st.hasProgress ? st.progressStep : 2;
            if (step >= 2) {
                s1 = OPDStepStateDone;
                s2 = OPDStepStateDone;
                s3 = OPDStepStateFailed;
            } else if (step == 1) {
                s1 = OPDStepStateDone;
                s2 = OPDStepStateFailed;
            } else {
                s1 = OPDStepStateFailed;
            }
        } else if ([phase isEqualToString:@"timeout"]) {
            s1 = OPDStepStateDone;
            s2 = OPDStepStateFailed;
        }
    }
    NSArray<NSNumber *> *states = @[@(s1), @(s2), @(s3), @(s4)];
    NSArray<NSString *> *captions = OPDDefaultStepCaptions();
    BOOL dryPreview = (self.envelope != nil && self.envelope.payload.dryRun && self.status != nil
                       && ([self.status.phase isEqualToString:@"ready"] || [self.status.phase isEqualToString:@"dry_run"]));
    if (dryPreview) {
        captions = @[captions[0], @"演练模式：不会重启到 ColorOS", @"演练模式：不会写入 NEXT", captions[3]];
    }
    for (NSUInteger i = 0; i < self.stepRows.count; i++) {
        [self.stepRows[i] applyState:(OPDStepState)states[i].integerValue];
        [self.stepRows[i] setCaptionText:captions[i]];
    }
}

- (void)updateResultUI {
    OPDStatus *st = self.status;
    BOOL show = (self.envelope != nil && st != nil && [st.phase isEqualToString:@"applied"]);
    self.resultBox.hidden = !show;
    if (!show) return;

    self.resultTitleLabel.text = @"NEXT 已写入并通过回读校验";
    OPDStatusResult *result = st.result;
    NSMutableArray<NSString *> *lines = [NSMutableArray array];
    if (result != nil) {
        if (result.coldVerifiedFiles >= 0) {
            NSString *slot = result.slot.length ? result.slot.uppercaseString : @"NEXT";
            [lines addObject:[NSString stringWithFormat:@"冷读校验：%ld/6 · 槽位：%@",
                              (long)result.coldVerifiedFiles, slot]];
        }
        if (result.p17AfterFullSha256.length > 0) {
            [lines addObject:[NSString stringWithFormat:@"p17 新哈希：%@", OPDShortHash(result.p17AfterFullSha256, 16)]];
        }
        if (result.backupSha256.length > 0) {
            [lines addObject:[NSString stringWithFormat:@"备份哈希：%@", OPDShortHash(result.backupSha256, 16)]];
        }
    } else {
        [lines addObject:@"Mac 报告 NEXT 写入成功并完成回读校验；详细哈希请查看 Mac 终端。"];
    }
    NSString *timeRaw = st.finishedAt.length ? st.finishedAt : st.updatedAt;
    if (timeRaw.length > 0) {
        [lines addObject:[NSString stringWithFormat:@"完成时间：%@", OPDFormatTimestamp(timeRaw)]];
    }
    self.resultDetailLabel.text = [lines componentsJoinedByString:@"\n"];

    NSArray<NSString *> *nextSteps = st.nextSteps.count > 0 ? st.nextSteps : @[
        @"长按 音量上+电源 → 选择 iPadOS 27 → NEXT - iPadOS 27",
        @"回到桌面后打开本 App 查看完成状态",
    ];
    NSMutableArray<NSString *> *stepLines = [NSMutableArray array];
    NSUInteger index = 1;
    for (NSString *step in nextSteps) {
        if (stepLines.count >= 6) break;
        [stepLines addObject:[NSString stringWithFormat:@"%lu. %@", (unsigned long)index, step]];
        index++;
    }
    self.nextStepsLabel.text = [@"下一步：\n" stringByAppendingString:[stepLines componentsJoinedByString:@"\n"]];
}

#pragma mark - Hardware refresh

- (void)refreshHwInfo {
    self.hwLoading = YES;
    if (self.hwSnapshot == nil) {
        [self refreshHardwareUI];
    }
    __weak typeof(self) weakSelf = self;
    [self.debugd fetchHwInfoWithCompletion:^(OPDHwSnapshot *snapshot, NSString *errorMessage) {
        __strong typeof(weakSelf) self = weakSelf;
        if (!self) return;
        self.hwLoading = NO;
        self.hwSnapshot = snapshot;
        self.hwError = snapshot != nil ? nil : (errorMessage.length ? errorMessage : @"无法读取本机硬件信息。");
        [self refreshHardwareUI];
        [self refreshActionUI];
    }];
}

- (void)refreshAll {
    [self.refreshControl endRefreshing];
    [self refreshHwInfo];
    if (self.checking || self.ackBusy || self.powerBusy) return;
    if (self.envelope != nil && self.status != nil && self.endpoint != nil) {
        [self startPollingIfNeeded];
        [self refreshStatusNow];
    } else if (self.urlField.text.length > 0 && !self.isSessionActive) {
        [self checkBridgeUserInitiated:YES];
    }
}

- (void)onRefreshTapped {
    [self refreshAll];
}

#pragma mark - Network error mapping

- (NSString *)networkErrorMessage:(NSError *)error {
    if ([error.domain isEqualToString:OPDErrorDomain]) {
        return error.localizedDescription ?: @"操作失败，请重试。";
    }
    if ([error.domain isEqualToString:NSURLErrorDomain]) {
        if (error.code == NSURLErrorTimedOut) {
            return @"连接 Mac 桥接超时。请确认 Mac bridge 正在运行、iPad 与 Mac 在同一网络、URL 尾缀为 /feed.json，且系统已允许“本地网络”访问。";
        }
        if (error.code == NSURLErrorAppTransportSecurityRequiresSecureConnection) {
            return @"系统阻止了本地网络 HTTP 访问（ATS）。请确认已允许“本地网络”访问后重试。";
        }
    }
    return @"无法连接 Mac 桥接。请确认 Mac bridge 正在运行、iPad 与 Mac 在同一网络、URL 尾缀为 /feed.json，且系统已允许“本地网络”访问。";
}

- (NSString *)bridgeHTTPErrorForStatus:(NSInteger)status data:(NSData *)data context:(NSString *)context {
    NSDictionary *json = nil;
    if (data.length > 0) {
        id parsed = [NSJSONSerialization JSONObjectWithData:data options:0 error:nil];
        if ([parsed isKindOfClass:[NSDictionary class]]) json = (NSDictionary *)parsed;
    }
    NSString *serverMessage = @"";
    id rawError = json[@"error"];
    if (![rawError isKindOfClass:[NSString class]]) rawError = json[@"message"];
    if ([rawError isKindOfClass:[NSString class]]) {
        NSString *trimmed = [(NSString *)rawError stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
        serverMessage = OPDTruncate(trimmed, 180);
    }

    if (status == 404) {
        return @"Mac 桥接返回 404（地址或令牌无效）。请从 Mac 终端重新复制最新更新地址，并确认 bridge 正在运行、iPad 与 Mac 在同一网络、URL 尾缀为 /feed.json。";
    }
    if (status == 403) {
        return @"Mac 桥接拒绝了请求（HTTP 403，App 标识不符）。请确认 Mac 上运行的是 v0.1.6 opd_bridge.py。";
    }
    if (status == 409) {
        if ([context isEqualToString:@"提交确认"]) {
            if (serverMessage.length > 0) {
                return [NSString stringWithFormat:@"当前桥接会话不可确认（HTTP 409：%@）。可能已写入完成、失败或超时；请在 Mac 重启 bridge 后重新点按“保存并检查”。", serverMessage];
            }
            return @"当前桥接会话不可确认（HTTP 409）。可能已写入完成、失败或超时；请在 Mac 重启 bridge 后重新点按“保存并检查”。";
        }
        if (serverMessage.length > 0) {
            return [NSString stringWithFormat:@"Mac 桥接返回冲突（HTTP 409：%@）。请重新检查更新。", serverMessage];
        }
        return @"Mac 桥接返回冲突（HTTP 409）。请重新检查更新。";
    }
    if (status == 400) {
        if (serverMessage.length > 0) {
            return [NSString stringWithFormat:@"Mac 桥接认为请求无效（HTTP 400：%@）。请重新检查更新。", serverMessage];
        }
        return @"Mac 桥接认为请求无效（HTTP 400）。请重新检查更新。";
    }
    if (status >= 500) {
        return [NSString stringWithFormat:@"Mac 桥接暂时不可用（HTTP %ld）。请查看 Mac 终端日志后重试。", (long)status];
    }
    if (serverMessage.length > 0) {
        return [NSString stringWithFormat:@"Mac 桥接返回异常响应（HTTP %ld：%@）。", (long)status, serverMessage];
    }
    return [NSString stringWithFormat:@"Mac 桥接返回异常响应（HTTP %ld）。请确认运行的是 v0.1.6 opd_bridge.py。", (long)status];
}

#pragma mark - Check flow

- (void)onURLFieldChanged {
    OPDBridgeEndpoint *parsed = OPDNormalizeBridgeInput(self.urlField.text ?: @"", NULL);
    BOOL sameAsEndpoint = (self.endpoint != nil && parsed != nil
                           && [self.endpoint.normalizedInput isEqualToString:parsed.normalizedInput]);
    if (self.endpoint != nil && !sameAsEndpoint) {
        [self stopPolling];
        self.endpoint = nil;
        self.envelope = nil;
        self.status = nil;
        self.bridgeOnline = NO;
        self.bridgeError = nil;
        self.bridgeErrorShort = nil;
        self.lastActionError = nil;
        self.statusRefreshError = nil;
        self.bridgeInfoText = nil;
        self.bridgeInfoIsWarning = NO;
    } else if (self.envelope == nil && self.bridgeInfoText != nil) {
        self.bridgeInfoText = nil;
        self.bridgeInfoIsWarning = NO;
    }
    [self refreshUI];
}

- (void)onSaveCheckTapped {
    [self.view endEditing:YES];
    [self checkBridgeUserInitiated:YES];
}

- (void)checkBridgeUserInitiated:(BOOL)userInitiated {
    if (self.checking || self.ackBusy || self.powerBusy) return;
    if (self.isSessionActive) return;
    [self.view endEditing:YES];
    self.checkUserInitiated = userInitiated;

    NSError *normalizeError = nil;
    OPDBridgeEndpoint *endpoint = OPDNormalizeBridgeInput(self.urlField.text ?: @"", &normalizeError);
    if (endpoint == nil) {
        [self stopPolling];
        self.checking = NO;
        self.endpoint = nil;
        self.envelope = nil;
        self.status = nil;
        self.bridgeOnline = NO;
        self.lastActionError = nil;
        self.statusRefreshError = nil;
        self.bridgeInfoText = nil;
        self.bridgeInfoIsWarning = NO;
        self.bridgeErrorShort = @"地址格式无效";
        self.bridgeError = normalizeError.localizedDescription ?: @"桥接地址格式无效。";
        [self refreshUI];
        if (userInitiated) {
            [self showAlertWithTitle:@"桥接地址无效" message:self.bridgeError];
        }
        return;
    }

    self.endpoint = endpoint;
    self.savedURLString = endpoint.normalizedInput;
    [self saveURLString:endpoint.normalizedInput];
    self.urlField.text = endpoint.normalizedInput;
    self.bridgeError = nil;
    self.bridgeErrorShort = nil;
    self.bridgeInfoText = nil;
    self.bridgeInfoIsWarning = NO;
    self.statusRefreshError = nil;
    self.lastActionError = nil;
    self.checking = YES;
    [self stopPolling];
    [self refreshUI];

    __weak typeof(self) weakSelf = self;
    [self fetchSessionForEndpoint:endpoint interactive:YES allowRefetch:YES
                       completion:^(OPDFeedEnvelope *envelope, OPDStatus *status, NSError *error) {
        __strong typeof(weakSelf) self = weakSelf;
        if (!self) return;
        if (self.endpoint != endpoint) {
            self.checking = NO;
            [self refreshUI];
            return;
        }
        self.checking = NO;
        if (envelope == nil || status == nil) {
            if (error != nil && error.code == OPDErrorCodeUserCancelledFingerprint
                && [error.domain isEqualToString:OPDErrorDomain]) {
                [self applyCancelledFingerprint];
                return;
            }
            [self applyCheckFailure:(error ?: OPDErrorMessage(@"桥接检查失败，请重试。"))];
            if (self.checkUserInitiated && self.bridgeError.length > 0) {
                [self showAlertWithTitle:@"桥接检查失败" message:self.bridgeError];
            }
            return;
        }
        [self applySession:envelope status:status];
    }];
}

- (void)fetchVerifiedEnvelopeForEndpoint:(OPDBridgeEndpoint *)endpoint
                             interactive:(BOOL)interactive
                              completion:(void (^)(OPDFeedEnvelope * _Nullable envelope, NSError * _Nullable error))completion {
    __weak typeof(self) weakSelf = self;
    [self.bridgeClient fetchFeedForEndpoint:endpoint completion:^(NSData *data, NSInteger httpStatus, NSError *error) {
        __strong typeof(weakSelf) self = weakSelf;
        if (!self) return;
        if (error != nil) {
            completion(nil, OPDErrorMessage([self networkErrorMessage:error]));
            return;
        }
        if (httpStatus != 200) {
            completion(nil, OPDErrorMessage([self bridgeHTTPErrorForStatus:httpStatus data:data context:@"读取更新清单"]));
            return;
        }
        NSError *parseError = nil;
        OPDFeedEnvelope *envelope = OPDParseAndVerifyFeedEnvelope(data, &parseError);
        if (envelope == nil) {
            completion(nil, parseError ?: OPDErrorMessage(@"更新清单校验失败。"));
            return;
        }
        NSData *pinnedKey = nil;
        OPDPinState state = [self.pinStore pinStateForOrigin:endpoint.origin rawKey:&pinnedKey];
        if (state == OPDPinStateValid) {
            if (!OPDConstantTimeEqualData(pinnedKey, envelope.rawPublicKey)) {
                NSString *pinnedFingerprint = OPDFingerprintFromRawPublicKey(pinnedKey);
                NSString *message = [NSString stringWithFormat:
                    @"桥接公钥已变化：当前指纹 %@ 与已固定指纹 %@ 不一致，已拒绝连接。若你刚在 Mac 上重置了身份，请点按“重置配对”后重新检查；否则请警惕中间人攻击。",
                    envelope.fingerprint, pinnedFingerprint];
                completion(nil, OPDErrorMessage(message));
                return;
            }
            completion(envelope, nil);
            return;
        }
        if (state == OPDPinStateCorrupt) {
            completion(nil, OPDErrorMessage(@"已保存的桥接公钥配对数据损坏，无法校验。请点按“重置配对”，再重新检查并核对指纹。"));
            return;
        }
        if (!interactive) {
            completion(nil, OPDErrorMessage(@"桥接会话已变化，且本机尚未固定公钥；请重新点按“保存并检查”。"));
            return;
        }
        [self presentFingerprintPromptForEnvelope:envelope endpoint:endpoint completion:^(BOOL trusted) {
            __strong typeof(weakSelf) self = weakSelf;
            if (!self) return;
            if (!trusted) {
                completion(nil, OPDUserCancelledFingerprintError());
                return;
            }
            if (![self.pinStore pinRawKey:envelope.rawPublicKey forOrigin:endpoint.origin]) {
                completion(nil, OPDErrorMessage(@"无法保存桥接公钥指纹，请检查设备存储后重试。"));
                return;
            }
            completion(envelope, nil);
        }];
    }];
}

- (void)fetchSessionForEndpoint:(OPDBridgeEndpoint *)endpoint
                     interactive:(BOOL)interactive
                    allowRefetch:(BOOL)allowRefetch
                      completion:(void (^)(OPDFeedEnvelope * _Nullable envelope,
                                           OPDStatus * _Nullable status,
                                           NSError * _Nullable error))completion {
    __weak typeof(self) weakSelf = self;
    [self fetchVerifiedEnvelopeForEndpoint:endpoint interactive:interactive
                                completion:^(OPDFeedEnvelope *envelope, NSError *error) {
        __strong typeof(weakSelf) self = weakSelf;
        if (!self) return;
        if (envelope == nil) {
            completion(nil, nil, error);
            return;
        }
        [self fetchStatusForEnvelope:envelope endpoint:endpoint allowRefetch:allowRefetch completion:completion];
    }];
}

- (void)fetchStatusForEnvelope:(OPDFeedEnvelope *)envelope
                      endpoint:(OPDBridgeEndpoint *)endpoint
                 allowRefetch:(BOOL)allowRefetch
                    completion:(void (^)(OPDFeedEnvelope * _Nullable envelope,
                                         OPDStatus * _Nullable status,
                                         NSError * _Nullable error))completion {
    __weak typeof(self) weakSelf = self;
    [self.bridgeClient fetchStatusForEndpoint:endpoint completion:^(NSData *data, NSInteger httpStatus, NSError *error) {
        __strong typeof(weakSelf) self = weakSelf;
        if (!self) return;
        if (error != nil) {
            completion(nil, nil, OPDErrorMessage([self networkErrorMessage:error]));
            return;
        }
        if (httpStatus != 200) {
            completion(nil, nil, OPDErrorMessage([self bridgeHTTPErrorForStatus:httpStatus data:data context:@"读取更新进度"]));
            return;
        }
        NSError *parseError = nil;
        OPDStatus *status = OPDParseStatusData(data, &parseError);
        if (status == nil) {
            completion(nil, nil, parseError ?: OPDErrorMessage(@"Mac 桥接状态无效。"));
            return;
        }
        if (![status.feedId isEqualToString:envelope.payload.feedId]) {
            if (!allowRefetch) {
                completion(nil, nil, OPDErrorMessage(@"更新清单与桥接会话不一致（feed_id 不匹配），请重新检查。"));
                return;
            }
            [self fetchVerifiedEnvelopeForEndpoint:endpoint interactive:NO
                                        completion:^(OPDFeedEnvelope *freshEnvelope, NSError *freshError) {
                __strong typeof(weakSelf) self = weakSelf;
                if (!self) return;
                if (freshEnvelope == nil) {
                    completion(nil, nil, freshError ?: OPDErrorMessage(@"刷新桥接会话失败，请重新检查。"));
                    return;
                }
                [self fetchStatusForEnvelope:freshEnvelope endpoint:endpoint allowRefetch:NO completion:completion];
            }];
            return;
        }
        completion(envelope, status, nil);
    }];
}

- (void)applyCancelledFingerprint {
    self.checking = NO;
    self.envelope = nil;
    self.status = nil;
    self.bridgeOnline = NO;
    self.bridgeError = nil;
    self.bridgeErrorShort = nil;
    self.lastActionError = nil;
    self.statusRefreshError = nil;
    self.bridgeInfoText = @"已取消信任桥接指纹，未固定公钥。请与 Mac 终端打印的指纹核对一致后重新点按“保存并检查”。";
    self.bridgeInfoIsWarning = YES;
    [self stopPolling];
    [self refreshUI];
}

- (void)applyCheckFailure:(NSError *)error {
    self.checking = NO;
    self.bridgeOnline = NO;
    self.envelope = nil;
    self.status = nil;
    self.lastActionError = nil;
    self.statusRefreshError = nil;
    self.bridgeInfoText = nil;
    self.bridgeInfoIsWarning = NO;
    NSString *message = error.localizedDescription.length ? error.localizedDescription : @"桥接检查失败，请重试。";
    self.bridgeError = message;
    self.bridgeErrorShort = [self shortTitleForBridgeError:message];
    [self stopPolling];
    [self refreshUI];
}

- (void)applySession:(OPDFeedEnvelope *)envelope status:(OPDStatus *)status {
    self.checking = NO;
    self.bridgeOnline = YES;
    self.envelope = envelope;
    self.status = status;
    self.bridgeError = nil;
    self.bridgeErrorShort = nil;
    self.bridgeInfoText = nil;
    self.bridgeInfoIsWarning = NO;
    self.statusRefreshError = nil;
    self.lastActionError = nil;
    [self refreshUI];
    if (OPDPhaseAllowsPolling(status.phase)) {
        [self startPollingIfNeeded];
    } else {
        [self stopPolling];
    }
}

#pragma mark - Polling

- (void)startPollingIfNeeded {
    [self stopPolling];
    if (self.envelope == nil || self.status == nil || self.endpoint == nil) return;
    if (!OPDPhaseAllowsPolling(self.status.phase)) return;
    __weak typeof(self) weakSelf = self;
    NSTimer *timer = [NSTimer timerWithTimeInterval:2.0 repeats:YES block:^(NSTimer *timer) {
        (void)timer;
        [weakSelf refreshStatusNow];
    }];
    [[NSRunLoop mainRunLoop] addTimer:timer forMode:NSRunLoopCommonModes];
    self.pollTimer = timer;
}

- (void)stopPolling {
    [self.pollTimer invalidate];
    self.pollTimer = nil;
}

- (void)refreshStatusNow {
    if (self.pollInFlight || self.checking || self.ackBusy || self.powerBusy || self.sessionRefreshing) return;
    if (self.endpoint == nil || self.envelope == nil || self.status == nil) return;
    OPDBridgeEndpoint *endpoint = self.endpoint;
    OPDFeedEnvelope *envelope = self.envelope;
    self.pollInFlight = YES;
    __weak typeof(self) weakSelf = self;
    [self.bridgeClient fetchStatusForEndpoint:endpoint completion:^(NSData *data, NSInteger httpStatus, NSError *error) {
        __strong typeof(weakSelf) self = weakSelf;
        if (!self) return;
        self.pollInFlight = NO;
        if (self.endpoint != endpoint || self.envelope != envelope) return;
        if (error != nil) {
            self.statusRefreshError = [self networkErrorMessage:error];
            [self refreshUI];
            return;
        }
        if (httpStatus != 200) {
            self.statusRefreshError = [self bridgeHTTPErrorForStatus:httpStatus data:data context:@"刷新进度"];
            [self refreshUI];
            return;
        }
        NSError *parseError = nil;
        OPDStatus *fresh = OPDParseStatusData(data, &parseError);
        if (fresh == nil) {
            self.statusRefreshError = parseError.localizedDescription ?: @"Mac 桥接状态无效。";
            [self refreshUI];
            return;
        }
        if (![fresh.feedId isEqualToString:envelope.payload.feedId]) {
            self.statusRefreshError = nil;
            [self stopPolling];
            [self refreshSessionSilently];
            return;
        }
        self.statusRefreshError = nil;
        self.status = fresh;
        if (!OPDPhaseAllowsPolling(fresh.phase)) {
            [self stopPolling];
        }
        [self refreshUI];
    }];
}

- (void)refreshSessionSilently {
    if (self.checking || self.sessionRefreshing || self.endpoint == nil) return;
    self.sessionRefreshing = YES;
    OPDBridgeEndpoint *endpoint = self.endpoint;
    __weak typeof(self) weakSelf = self;
    [self fetchSessionForEndpoint:endpoint interactive:NO allowRefetch:YES
                       completion:^(OPDFeedEnvelope *envelope, OPDStatus *status, NSError *error) {
        __strong typeof(weakSelf) self = weakSelf;
        if (!self) return;
        self.sessionRefreshing = NO;
        if (self.endpoint != endpoint) return;
        if (envelope == nil || status == nil) {
            [self applyCheckFailure:(error ?: OPDErrorMessage(@"刷新更新会话失败，请重新检查。"))];
            return;
        }
        [self applySession:envelope status:status];
    }];
}

#pragma mark - Alerts

- (void)presentAlert:(UIAlertController *)alert {
    if (self.presentedViewController != nil) return;
    [self presentViewController:alert animated:YES completion:nil];
}

- (void)showAlertWithTitle:(NSString *)title message:(NSString *)message {
    if (title.length == 0 || message.length == 0) return;
    if (self.presentedViewController != nil) return;
    UIAlertController *alert = [UIAlertController alertControllerWithTitle:title
                                                                   message:message
                                                            preferredStyle:UIAlertControllerStyleAlert];
    [alert addAction:[UIAlertAction actionWithTitle:@"好" style:UIAlertActionStyleDefault handler:nil]];
    [self presentViewController:alert animated:YES completion:nil];
}

- (void)presentFingerprintPromptForEnvelope:(OPDFeedEnvelope *)envelope
                                   endpoint:(OPDBridgeEndpoint *)endpoint
                                 completion:(void (^)(BOOL trusted))completion {
    if (self.presentedViewController != nil) {
        completion(NO);
        return;
    }
    NSString *message = [NSString stringWithFormat:
        @"首次连接该 Mac 桥接，请核对公钥指纹：\n\n%@\n\n桥接：%@\n请与 Mac 终端打印的指纹逐位核对。一致才点按“信任并固定”；不一致请点按“取消”。\n固定后若公钥变化，本 App 将拒绝连接。",
        envelope.fingerprint, endpoint.origin];
    UIAlertController *alert = [UIAlertController alertControllerWithTitle:@"首次连接：核对桥接指纹"
                                                                   message:message
                                                            preferredStyle:UIAlertControllerStyleAlert];
    __block BOOL resolved = NO;
    UIAlertAction *cancel = [UIAlertAction actionWithTitle:@"取消" style:UIAlertActionStyleCancel
                                                   handler:^(UIAlertAction *action) {
        (void)action;
        if (resolved) return;
        resolved = YES;
        completion(NO);
    }];
    UIAlertAction *trust = [UIAlertAction actionWithTitle:@"信任并固定" style:UIAlertActionStyleDefault
                                                 handler:^(UIAlertAction *action) {
        (void)action;
        if (resolved) return;
        resolved = YES;
        completion(YES);
    }];
    [alert addAction:cancel];
    [alert addAction:trust];
    alert.preferredAction = trust;
    [self presentViewController:alert animated:YES completion:nil];
}

#pragma mark - Actions

- (void)onPasteTapped {
    if (self.isBusy || self.isSessionActive) return;
    NSString *clipboard = UIPasteboard.generalPasteboard.string;
    NSString *trimmed = [clipboard stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
    if (trimmed.length == 0) {
        self.bridgeInfoText = @"剪贴板中没有可用文本，请先在 Mac 终端复制更新地址。";
        self.bridgeInfoIsWarning = YES;
        [self refreshUI];
        return;
    }
    self.urlField.text = trimmed;
    [self onURLFieldChanged];
    if (self.envelope == nil) {
        self.bridgeInfoText = @"已粘贴地址，请点按“保存并检查”校验签名与公钥指纹。";
        self.bridgeInfoIsWarning = NO;
    }
    [self refreshUI];
}

- (void)onResetPairingTapped {
    if (self.isBusy || self.isSessionActive) return;
    NSString *origin = [self currentOriginForDisplay];
    NSString *message = origin.length > 0
        ? [NSString stringWithFormat:@"将清除本机为此桥接保存的公钥指纹（%@）。\n\n下次检查时会重新显示指纹并要求你与 Mac 终端核对。已填写的更新地址会保留。", origin]
        : @"将清除本机保存的所有 Mac 桥接公钥指纹。\n\n下次检查时会重新显示指纹并要求你与 Mac 终端核对。";
    UIAlertController *alert = [UIAlertController alertControllerWithTitle:@"重置配对？"
                                                                   message:message
                                                            preferredStyle:UIAlertControllerStyleAlert];
    [alert addAction:[UIAlertAction actionWithTitle:@"取消" style:UIAlertActionStyleCancel handler:nil]];
    __weak typeof(self) weakSelf = self;
    [alert addAction:[UIAlertAction actionWithTitle:@"重置" style:UIAlertActionStyleDestructive
                                           handler:^(UIAlertAction *action) {
        (void)action;
        [weakSelf performResetPairing];
    }]];
    [self presentAlert:alert];
}

- (void)performResetPairing {
    [self.pinStore removeAllPins];
    [self stopPolling];
    self.checking = NO;
    self.envelope = nil;
    self.status = nil;
    self.bridgeOnline = NO;
    self.bridgeError = nil;
    self.bridgeErrorShort = nil;
    self.lastActionError = nil;
    self.statusRefreshError = nil;
    self.bridgeInfoText = @"已重置配对：本机保存的桥接公钥指纹已清除。请重新点按“保存并检查”，并与 Mac 终端指纹逐位核对。";
    self.bridgeInfoIsWarning = YES;
    [self refreshUI];
    [self showAlertWithTitle:@"已重置配对" message:@"桥接公钥指纹已清除。请重新点按“保存并检查”并核对 Mac 终端打印的指纹。"];
}

- (NSString *)manifestSummaryText {
    OPDFeedPayload *payload = self.envelope.payload;
    NSMutableArray<NSString *> *lines = [NSMutableArray array];
    [lines addObject:[NSString stringWithFormat:@"%@ · 目标构建 %@ · 槽位 NEXT", payload.releaseTag, payload.buildId]];
    [lines addObject:[NSString stringWithFormat:@"共 %lu 个文件 · 合计 %llu 字节（%@）",
                      (unsigned long)payload.files.count, payload.bundleBytes, OPDFormatBytes(payload.bundleBytes)]];
    [lines addObject:[NSString stringWithFormat:@"bundle SHA-256：\n%@", payload.bundleSha256]];
    [lines addObject:@""];
    for (OPDFileEntry *file in payload.files) {
        [lines addObject:[NSString stringWithFormat:@"• %@\n  %llu 字节 · SHA-256 %@",
                          file.name, file.bytes, OPDShortHash(file.sha256, 12)]];
    }
    [lines addObject:@""];
    [lines addObject:@"更新包文件不通过局域网传输；本 App 仅展示 Mac 本地校验后的清单，不接收、不写入任何更新包数据。"];
    return [lines componentsJoinedByString:@"\n"];
}

- (void)onManifestTapped {
    if (self.envelope == nil) return;
    UIAlertController *alert = [UIAlertController alertControllerWithTitle:@"更新包清单"
                                                                   message:[self manifestSummaryText]
                                                            preferredStyle:UIAlertControllerStyleAlert];
    [alert addAction:[UIAlertAction actionWithTitle:@"好" style:UIAlertActionStyleDefault handler:nil]];
    [self presentAlert:alert];
}

- (void)onPrimaryButtonTapped {
    if (self.ackBusy || self.powerBusy || self.checking) return;
    if (self.envelope == nil || self.status == nil || self.endpoint == nil || self.bridgeError != nil) return;
    NSString *phase = self.status.phase;
    if ([phase isEqualToString:@"ready"]) {
        [self presentUpdateConfirmation];
    } else if ([phase isEqualToString:@"accepted"] || [phase isEqualToString:@"waiting_device"]) {
        [self presentRetryPowerConfirmation];
    }
}

- (void)presentUpdateConfirmation {
    OPDFeedPayload *payload = self.envelope.payload;
    BOOL dry = payload.dryRun;
    NSInteger timeout = payload.apply.ackTimeoutS;
    NSString *timeoutText = timeout >= 60
        ? [NSString stringWithFormat:@"%ld 分钟", (long)(timeout / 60)]
        : [NSString stringWithFormat:@"%ld 秒", (long)timeout];
    NSMutableString *message = [NSMutableString string];
    if (dry) {
        [message appendString:@"【演练模式】本次仅记录确认请求，不会写盘、不会重启。\n\n"];
    }
    [message appendFormat:@"即将通知 Mac 处理 %@（构建 %@），目标为 NEXT 槽。\n", payload.releaseTag, payload.buildId];
    if (dry) {
        [message appendString:@"• 实际更新时：Mac 会先备份 p17，再写入 NEXT 的 6 个文件并回读校验；Stable 槽不会被改动。\n"];
    } else {
        [message appendString:@"• Mac 会先备份 p17，再写入 NEXT 的 6 个文件并回读校验；Stable 槽不会被改动。\n"];
    }
    [message appendString:@"• 请保持 USB-C 连接 Mac 与供电，不要断开或让平板休眠。\n"];
    [message appendString:@"• 完成后需手动重启：长按 音量上+电源 → 选择 iPadOS 27 → NEXT。\n"];
    [message appendFormat:@"• Mac 最多等待约 %@ 让平板重启到 ColorOS。\n", timeoutText];
    [message appendString:@"• 更新包文件不通过局域网传输；本 App 不写任何系统分区。"];
    if (dry) {
        [message appendString:@"\n• 演练不会重启到 ColorOS，也不会写入 NEXT。"];
    }
    UIAlertController *alert = [UIAlertController alertControllerWithTitle:@"确认更新 NEXT 槽？"
                                                                   message:message
                                                            preferredStyle:UIAlertControllerStyleAlert];
    [alert addAction:[UIAlertAction actionWithTitle:@"取消" style:UIAlertActionStyleCancel handler:nil]];
    __weak typeof(self) weakSelf = self;
    UIAlertAction *confirm = [UIAlertAction actionWithTitle:(dry ? @"开始演练" : @"确认并继续")
                                                     style:UIAlertActionStyleDefault
                                                   handler:^(UIAlertAction *action) {
        (void)action;
        [weakSelf submitAckAndMaybePower];
    }];
    [alert addAction:confirm];
    alert.preferredAction = confirm;
    [self presentAlert:alert];
}

- (void)presentRetryPowerConfirmation {
    if (self.envelope == nil || self.envelope.payload.dryRun) return;
    UIAlertController *alert = [UIAlertController alertControllerWithTitle:@"重试重启到 ColorOS？"
                                                                   message:@"将再次向 Mac 确认本次更新并调用 opd-debugd 重启到 ColorOS。\n\n• 若 Mac 已在写入 NEXT，重复确认不会触发第二次写入或重启。\n• 请保持 USB-C 连接与供电。"
                                                            preferredStyle:UIAlertControllerStyleAlert];
    [alert addAction:[UIAlertAction actionWithTitle:@"取消" style:UIAlertActionStyleCancel handler:nil]];
    __weak typeof(self) weakSelf = self;
    UIAlertAction *confirm = [UIAlertAction actionWithTitle:@"重试重启" style:UIAlertActionStyleDefault
                                                   handler:^(UIAlertAction *action) {
        (void)action;
        [weakSelf submitAckAndMaybePower];
    }];
    [alert addAction:confirm];
    alert.preferredAction = confirm;
    [self presentAlert:alert];
}

- (void)submitAckAndMaybePower {
    if (self.ackBusy || self.powerBusy || self.checking) return;
    if (self.endpoint == nil || self.envelope == nil || self.status == nil) return;
    OPDFeedEnvelope *envelope = self.envelope;
    OPDBridgeEndpoint *endpoint = self.endpoint;
    NSString *phase = self.status.phase;
    BOOL ready = [phase isEqualToString:@"ready"];
    BOOL retryPower = [phase isEqualToString:@"accepted"] || [phase isEqualToString:@"waiting_device"];
    if (!ready && !retryPower) return;

    if (!envelope.payload.dryRun && !(self.hwSnapshot != nil && self.hwSnapshot.powerAvailable)) {
        NSString *message = @"本机 opd-debugd 电源接口不可用，无法重启到 ColorOS，已取消更新。请确认已启动带 debugd 的内核后下拉刷新重试。";
        self.lastActionError = message;
        [self refreshUI];
        [self showAlertWithTitle:@"无法执行更新" message:message];
        return;
    }

    NSError *bodyError = nil;
    NSData *body = OPDBuildAckBody(envelope.payload, [self currentDeviceAckInfo], &bodyError);
    if (body == nil) {
        NSString *message = bodyError.localizedDescription.length ? bodyError.localizedDescription : @"无法生成确认请求。";
        self.lastActionError = message;
        [self refreshUI];
        [self showAlertWithTitle:@"无法提交确认" message:message];
        return;
    }

    self.ackBusy = YES;
    self.lastActionError = nil;
    [self refreshUI];
    __weak typeof(self) weakSelf = self;
    [self.bridgeClient postAckForEndpoint:endpoint body:body completion:^(NSData *data, NSInteger httpStatus, NSError *error) {
        __strong typeof(weakSelf) self = weakSelf;
        if (!self) return;
        self.ackBusy = NO;
        if (self.endpoint != endpoint || self.envelope != envelope) {
            [self refreshUI];
            return;
        }
        if (error != nil) {
            [self handleAckFailureWithMessage:[self networkErrorMessage:error]];
            return;
        }
        NSDictionary *json = nil;
        if (data.length > 0) {
            id parsed = [NSJSONSerialization JSONObjectWithData:data options:0 error:nil];
            if ([parsed isKindOfClass:[NSDictionary class]]) json = (NSDictionary *)parsed;
        }
        if (httpStatus != 200) {
            [self handleAckFailureWithMessage:[self bridgeHTTPErrorForStatus:httpStatus data:data context:@"提交确认"]];
            return;
        }
        if (json == nil) {
            [self handleAckFailureWithMessage:@"Mac 桥接返回的确认回执不是有效 JSON，已忽略。请重新检查更新。"];
            return;
        }
        NSError *ackError = nil;
        OPDAckResponse *ack = OPDParseAckResponse(json, envelope.payload.feedId, &ackError);
        if (ack == nil) {
            [self handleAckFailureWithMessage:(ackError.localizedDescription.length ? ackError.localizedDescription : @"Mac 桥接确认回执无效。")];
            return;
        }

        self.bridgeOnline = YES;
        self.bridgeError = nil;
        self.bridgeErrorShort = nil;
        self.bridgeInfoText = nil;
        self.bridgeInfoIsWarning = NO;
        self.statusRefreshError = nil;
        self.lastActionError = nil;
        if (ack.status != nil) {
            self.status = ack.status;
        }

        BOOL dryRun = ack.dryRun || envelope.payload.dryRun;
        BOOL shouldPower = OPDShouldInvokePower(httpStatus, json, envelope.payload.feedId, envelope.payload.dryRun);

        if (dryRun) {
            [self refreshUI];
            NSString *message = ack.message.length > 0 ? ack.message : @"演练模式：Mac 已记录请求，不会写盘、不会重启。";
            [self showAlertWithTitle:@"演练完成" message:message];
            [self startPollingIfNeeded];
            return;
        }
        if (shouldPower) {
            [self refreshUI];
            [self performPowerAndroid];
            return;
        }

        [self refreshUI];
        if (self.status != nil && OPDPhaseAllowsPolling(self.status.phase)) {
            [self startPollingIfNeeded];
            [self refreshStatusNow];
        }
        if (ack.reboot) {
            [self showAlertWithTitle:@"已阻止自动重启"
                             message:@"确认回执未满足重启条件（需同时为 HTTP 200、ok/accepted/reboot=true、dry_run=false 且 feed_id 一致，并且更新清单不是演练模式），本 App 不会调用 opd-debugd 重启。请检查 Mac 桥接状态后重试。"];
        } else if (ack.message.length > 0 && ack.status != nil && !OPDPhaseAllowsPolling(ack.status.phase)) {
            [self showAlertWithTitle:@"Mac 桥接状态" message:ack.message];
        }
    }];
}

- (void)handleAckFailureWithMessage:(NSString *)message {
    NSString *text = message.length ? message : @"无法提交确认，请重试。";
    self.lastActionError = text;
    [self refreshUI];
    [self showAlertWithTitle:@"无法提交确认" message:text];
}

- (void)performPowerAndroid {
    if (self.powerBusy) return;
    self.powerBusy = YES;
    [self refreshUI];
    __weak typeof(self) weakSelf = self;
    [[OPDDebugdClient sharedClient] powerAndroidWithCompletion:^(BOOL ok, BOOL alreadyScheduled, NSString *message) {
        __strong typeof(weakSelf) self = weakSelf;
        if (!self) return;
        (void)alreadyScheduled;
        self.powerBusy = NO;
        if (!ok) {
            NSString *failure = message.length ? message : @"opd-debugd 重启请求失败。";
            self.lastActionError = failure;
            [self startPollingIfNeeded];
            [self refreshUI];
            [self refreshStatusNow];
            NSString *alertMessage = [NSString stringWithFormat:
                @"%@\n\nMac 已收到确认。修复后可点按“重试重启到 ColorOS”；重复确认不会重复写入 NEXT。", failure];
            [self showAlertWithTitle:@"重启请求失败" message:alertMessage];
            return;
        }
        self.lastActionError = nil;
        [self refreshUI];
        [self startPollingIfNeeded];
        [self refreshStatusNow];
    }];
}

#pragma mark - Text field / gestures

- (BOOL)textFieldShouldReturn:(UITextField *)textField {
    (void)textField;
    if (!self.isBusy && !self.isSessionActive) {
        [self onSaveCheckTapped];
    }
    return YES;
}

- (void)dismissKeyboard {
    [self.view endEditing:YES];
}

- (void)onBackgroundTapped {
    [self.view endEditing:YES];
}

- (BOOL)gestureRecognizer:(UIGestureRecognizer *)gestureRecognizer shouldReceiveTouch:(UITouch *)touch {
    (void)gestureRecognizer;
    UIView *view = touch.view;
    while (view != nil) {
        if ([view isKindOfClass:[UIControl class]]) return NO;
        view = view.superview;
    }
    return YES;
}

@end
