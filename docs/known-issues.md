# OPD2515 当前问题与验收方法

适用于 iPadOS 27.0.1（24A446），基于 [Build #51.7](../UPSTREAM.md)。当前实机测试包括 NEXT 的本机测试版 wakeroll02，以及已写入 p17 Next 槽的 AppleAuthStore Phase 2 持久启动（当前设备运行 v0.1.0 内核 `a37fbc5a-8c066d76`）。v0.1.1 内核 `a37fbc5a-wakeindex02` 已重建并通过主机校验，Next 更新包 dry-run 通过，但 2026-12-30 机主选择暂不写入设备。下列观察来自同一台设备。P0 优先处理，P1 保留独立验证路径。

> 2026-12-30 更新：AppleAuthStore Phase 2 已打通原生 App Store 的登录、购买、下载、安装与启动；机主实测王者荣耀 **120 FPS** 流畅运行；Phase 2 运行层已写入 p17 Next 槽并完成持久启动验证（登录会话与已安装应用保留）。最新结果与配置见 [商店 Phase 2 实测](store-phase2.md) 与 [p17 持久化记录](p17-persist.md)。下方「商店连接与登录」保留此前失败记录。
>
> 同日 v0.1.1 发布：v0.1.0 内核在 AppleAuthStore 重建时丢失了显示唤醒与 LaunchServices 索引两项修复；v0.1.1（172 补丁）已在源码与内核中恢复并通过构建标记检查，Next 更新包已准备（dry-run 通过），待写入当前设备；wakeroll02 三轮实机证据见 [验证记录](wakeroll02-verification.md)。请勿继续使用 v0.1.0 内核。
>
> v0.1.2/v0.1.3 为文档与打包更新：内核与设备状态不变；应用兼容问题已分别建立 #4/#5/#6。文档入口与历史文档状态见 [docs/README.md](README.md)。

| 优先级 | 问题 | 当前证据 | 验收 |
|---|---|---|---|
| 已完成 | [App Store 登录、购买、下载与安装](store-phase2.md) | 2026-12-30 Phase 2：Apple ID 登录/双重认证正常，购买重试恢复 200，下载与安装成功；王者荣耀 **120 FPS** 流畅运行，QQ 音乐完整可用；已写入 p17 Next 槽，`boot=esp` 持久启动后登录会话与应用保留 | 已由机主实测；重启后新下载/安装与收据持久化、长期稳定性仍待补测 |
| 已完成 | [显示唤醒](display-wake.md) / [应用索引](app-index.md) | wakeroll02 三次启动（两次全程拔线）亮屏恢复与解锁通过；三次均应用可打开、索引匹配备份成功；v0.1.1 已在源码与内核中恢复两项修复（当前设备 p17 待写入） | 已由机主实测；连续十次/整夜/低电量与索引根因仍待后续（见 [wakeroll02 验证](wakeroll02-verification.md)） |
| 跟踪中 | [应用兼容问题](#应用兼容问题2026-12-30open)：[#4 微信](#4-微信-8081-启动崩溃) · [#5 哔哩哔哩](#5-哔哩哔哩-9251-视频无法播放) · [#6 抖音](#6-抖音-4170-只有声音没有画面) | 微信启动 SIGSEGV（4K 页边界/RWX 动态代码）；Bilibili AV1 硬解成功但自研播放器无画面；抖音只有声音无画面（TTVideoEngine 渲染链，待日志确认具体点） | 见各 issue 验收项；微信可进登录页、Bilibili/抖音可正常出画面且无崩溃 |
| P0 | [界面流畅度](#界面流畅度) | 内屏约 120 Hz。切页与连续滚动的帧间隔分布不同；王者荣耀可 120 FPS 运行。视频无画面问题单列在应用兼容 #4/#5/#6 | 在同一套操作下对比响应时间和帧间隔，复测功耗与温度；视频路径按应用兼容 issues 定位 |
| P1 | [相机不能变焦](#相机与变焦) | 前后摄通过虚拟 UVC 接入，已找到对焦和曝光处理，未见变焦控制 | 后摄可调数码变焦，预览和成片取景一致，恢复 1× 正常 |

## 应用兼容问题（2026-12-30，open）

以下问题已分别建立 GitHub issue，均属于应用/自研运行时与当前 OPD2515 iPadOS 27 环境的兼容性，不是 App Store 购买/下载/安装链路：

### #4 微信 8.0.81 启动崩溃

- Issue：[#4](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/4) · 证据：4 份 `WeChat-2026-12-30-*.ips`（模式一致）。
- **直接原因**：主线程从 WeChat `+0x158ed240` 调用 `-[UINavigationController initWithRootViewController:]` 后进入**匿名 RWX 动态代码页**，访问 4K 映射页末端 `+0xb8` 的未映射空洞，触发 `EXC_BAD_ACCESS / SIGSEGV`；不是安装/解密失败。
- **根因判断**：WeChat 动态代码/JIT/反篡改跳板与 OPD2515 **4K 页布局**的兼容性问题（FAR/PC 在 4 份崩溃中固定落在 4K 页边界附近）；具体动态代码生成者待符号化确认。

### #5 哔哩哔哩 9.25.1 视频无法播放

- Issue：[#5](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/5) · 证据：2026-12-30 03:13:56–03:14:43 日志。
- **已确认**：`videocodecd` 为 PID 408 创建 4 个 AV1 硬解会话，分别 `decoded 401/74/83/386 dropped 0`；Metal 着色器编译成功；系统 `VTIsHardwareDecodeSupported` 为 `avc1=1, hvc1=1, av01=1`；同一时间 smoba 的 AVPlayer H.264 正常解码显示。
- **原因判定**：AV1 解码与 Metal 编译正常；问题在哔哩哔哩**自研 IJK/自定义播放器渲染/呈现链**没有把解码帧显示出来，而不是解码器、网络或商店链路。

### #6 抖音 41.7.0 只有声音没有画面

- Issue：[#6](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/6)。
- **已确认**：App Store 安装、启动与音频正常，无 Aweme 崩溃报告；VT 探测 H.264/HEVC/AV1 硬解均可用，系统 AVPlayer H.264 可显示，王者荣耀 120 FPS；Aweme 包含 `TTFFmpeg`、`bytevc0/bytevc1enc`、`libvcn`、`AWEDemaciaPlayer`、`AWEMediumVideoImpl`、`AWEVideoFeed`、`ByteBenchCol-Metal` 等自研视频栈。
- **原因判定**：排除安装/音频/通用 GPU/解码器缺失；问题定位在 **TTVideoEngine/AWEDemaciaPlayer 自研视频解码输出或 Metal 渲染链**（与 Bilibili 自定义播放器同类）。调查时设备已锁屏，未取得失败瞬间的 Aweme/videocodecd/mediaplaybackd 日志；具体失败点在 issue 中列为待复现确认项。

## 商店购买与下载（已通过）

AppleAuthStore Phase 2 已在本机打通原生 App Store 的登录、购买、下载、安装与启动，并已写入 p17 Next 槽完成持久启动验证，详见 [商店 Phase 2 实测](store-phase2.md) 与 [p17 持久化记录](p17-persist.md)。要点：

- **登录与下载**：机主确认在“设置”和 App Store 中完成 Apple ID 登录与双重认证，App Store 可正常获取并下载应用。本轮测试均为免费应用，付费购买/订阅/内购未验证。
- **根因**：`AMSDevice.deviceGUID` / `SSDevice.uniqueDeviceIdentifier` 与持久 12 位 `store_guid` 不一致，导致认证后的 `buyProduct` 重试返回 HTTP 500；不是网络、时区或 FairPlay 解密问题。
- **修复**：把 AMS/SS 设备标识对齐到 `store_guid`；默认配置 `guid`。购买重试恢复 200，之后由正常的 `AppInstallDownloadTask` 下载并安装。
- **实测**：王者荣耀安装成功并实测 **120 FPS** 流畅运行；QQ 音乐完整可用；抖音可运行（后确认只有声音没有画面，见 #6）；微信安装成功但启动崩溃（见 #4）。
- **持久化**：p17 Next 槽已更新为 Phase 2 运行层，全盘回读 SHA-256 `930f40c5…`；重启后 `boot=esp`、内核 `a37fbc5a-8c066d76`，六个商店/账号进程均加载 `guid` 对齐，账号会话保持活跃，已安装应用保留。Stable 槽保持原版回退。
- **边界**：微信启动崩溃（#4）、哔哩哔哩视频无法播放（#5）、抖音只有声音没有画面（#6）与收据 `Code=5002` 属应用/系统兼容或后续验证项，不影响“购买、下载、安装”结论。
- 上游修复：[UniXNU/AppleAuthStore #13](https://github.com/UniXNU/AppleAuthStore/pull/13)；本仓库补丁 [0003-apple-auth-store-guid-align.patch](../patches/0003-apple-auth-store-guid-align.patch)。

## 商店连接与登录

以下保留 2026-12-30 之前的商店连接与登录排查记录；最新实测结果见[上一节](#商店购买与下载已通过)与 [商店 Phase 2 实测](store-phase2.md)。

将两个现象分开记录。先确认商店内容能加载，再判断账号会话。收到双重认证提示只说明请求到达了认证流程的一部分。

1. 在较早的 wakeindex01 上，Safari 能访问 Apple 中国网站。App Store 首页不能正常加载，登录久等后出现双重认证提示，随后仍显示 Cannot Connect。更正时区没有解决问题。同一 Wi-Fi 下的 iPhone 能打开商店。
2. wakeroll02 脱线重启后用户确认时区保留。原 Wi-Fi 和手机热点下均无法加载商店，复测时没有再次要求登录。复核时无线驱动处于已连接状态，硬件时钟与 Mac 按秒比较一致。两版诊断目录及本轮网络对照前后均无 AppStore 或 appstored 崩溃报告，akd 报告数均为 1。早前报告的时间戳无法与这次登录对应。未检查账号、令牌和验证码。
3. [Apple 的连接排查说明](https://support.apple.com/zh-cn/108093)建议对比不同网络。本机换网络后仍可复现，下一步区分商店内容请求与账号会话。[Apple 网络文档](https://support.apple.com/en-us/101555)将商店内容和账号认证分别列出，普通网页成功不足以证明商店接口可用。
4. 板级 Opd2515BootPolicy.c 中的 lite=1 停用了部分后台服务，尚不能据此确认故障原因。先记录与复现时间一致的进程错误域和错误码。没有关联证据前，保持服务、安全和证书设置不变。
5. 拔开 USB 后，Safari 可以显示 [App Store 中国区网页](https://apps.apple.com/cn/)，同机原生 App Store 仍报无法连接。无线局域网和 App Store 的设置页均未显示单独的联网开关。网页对照无法验证原生商店的请求是否成功。

### 2026-12-30 opd-debugd 复测：内容可加载，购买/下载失败于 Mescal/SAP

在 NEXT（AppSync + opd-debugd，内核 `a37fbc5a-wakeroll02`）上重新打开原生 App Store：

- **商店内容已能加载。** AppStore 进程日志出现到 Apple 服务的 TLS 握手与 HTTP 200 响应；串口截图显示 Today 栏目和抖音商品详情页（含评分、截图）。当前不是 Wi-Fi、DNS 或系统时间问题。
- **登录/购买流程失败。** akd 日志出现 `Anisette succeeded, but BAA failed`（`SecKeyCreateRandomKey -26276`、`CryptoTokenKit -2`、`MobileActivation.ErrorDomain -1`），与 PR #16 记录的无 SEP 限制一致；随后有 `AKAuthenticationError -7012` / `-7023`，并提示 `No existing AuthKit account`、`No altDSID, DSID or username`。未确认登录成功，也未读取或保存任何账号凭据。
- **购买/下载请求失败在签名阶段。** AppStore 日志：`AMSMescalFairPlay: SAPExchange failed: -42036`、`AMSErrorDomain 304 "Mescal Failed Bad SAP signature"`、`AMSURLRequestEncoder: Failed to add Mescal headers`、`AMSMediaTokenService: Token request encoding failed`；内核同时打印 `FairPlayIOKit/.../FairPlayCryptoUtilities.cpp:233: Assertion failure: status == -22`。`AMSUIAuthenticateTask` 报 `AMSErrorDomain Code=100`，`Purchase failed with error`；重复尝试仍得到相同 SAP 失败。
- **结论：** 原生商店内容网络可达，但 Mescal/FairPlay SAP 签名在本机失败，购买与下载无法完成；官方 App Store 安装路径在当前构建上不可用。修复需要 FairPlay/Mescal SAP 签名能力（涉及硬件安全模块/设备认证），不是网络或时区设置能解决。本次未修改系统服务、启动参数、证书或账号状态。
- 账号输入界面截图已在本地删除，未写入归档或文档。
- 已反馈：[本仓库 #3](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/3) · [上游 iPadOS 刷机 #5](https://github.com/aigogogo123/opd2515-ipados27-flasher/issues/5)（并补充到该仓库 #3 评论）。类似项目对照见 [商店移植评估](store-port.md#2026-12-30-类似移植项目对照)。

### 对照其他移植项目

详见[商店移植评估与离线检查](store-port.md)。当前 OPD2515 未通过原生商店浏览验收。已核实的对照机型中，小米 13 有作者报告的下载及启动结果，尚未在本机复现。

在 [iDroid #804](https://github.com/tiann/iDroid/issues/804) 中，恢复四个被裁剪的后台服务后，测试者能看到 Today 页面框架。[修复 #1192](https://github.com/tiann/iDroid/pull/1192) 保留了这些服务的按需启动。此结果未覆盖账号会话或下载。

本机 24A446 系统镜像中，下列四项都有可执行文件和启动注册。镜像记录和 NEXT 启动参数对应的精简策略均未禁用这些服务。另已核对 `com.apple.xpc.amsaccountsd` 的服务注册。静态核对无法证明启动后它们可正常响应请求。

| 后台服务 | 注册的 Mach 服务数 |
|---|---:|
| amsaccountsd | 6 |
| appstored | 19 |
| itunesstored | 8 |
| jetpackassetd | 2 |

早期脚本只取了前 10 项。上表已改用系统卷启动注册表中的完整计数。

[iDroid #1122](https://github.com/tiann/iDroid/pull/1122) 修复了该项目接口名字段过短导致地图误判离线的问题。本机 XNU 已使用 24 字节接口名，驱动源码里也有 Wi-Fi 接口子类型声明。这两项静态核对无法证明运行时的网络路径判断正确。

### 一次性内存启动的实测结果

`storestat01` 沿用 wakeroll02 的亮屏与应用索引修复，仅通过 GBL 临时启动。没有更新启动分区。测试时不输入账号、不下载，计数器不记录地址、网址、报文或凭据。

打开商店前，四个对照服务和 `storekitd` 已有启动记录。测试窗口中这五个后台进程共发起 8 次 TCP 连接，观察到 8 次进入已连接状态。未观察到 `appstorecomponentsd` 启动，尚不清楚这几个界面是否需要它。下表只统计 `AppStore` 主进程。

| 操作窗口 | 新发起 TCP 连接 | 进入已连接状态 | 记录到的连接错误 | 平板画面 |
|---|---:|---:|---:|---|
| 首页、重试和搜索 | 7 | 7 | 0 | 首页和搜索均无法连接 |
| 从 Safari 跳入微信商品详情 | 2 | 2 | 0 | 网页可见，原生商店无法连接 |
| 再次重试 | 2 | 2 | 0 | 仅记录连接增量 |

六个进程在本次采样中均未记录到退出。TCP 连接成功只能说明有套接字进入已连接状态，无法据此确定连接目标，也无法确认 TLS、HTTP、商店配置或账号会话是否成功。时间窗口包含后台活动，连接复用、委托其他进程、数据报和计数槽冲突可能导致漏记。下一步需要同一复现时段内的商店应用层错误码。不能据此认定需要调整认证、证书或系统服务开关。

串口可见的诊断目录中，按上述七个进程名分别查询均未发现本轮生成的 `.ips`。本轮未取得 `sysdiagnose` 压缩包，也未取得应用层错误码。商店连接及登录问题仍待解决。

后续的 [JetPackCache 对照](store-port.md#jetpackcache-对照测试)也未恢复原生页面。前两轮都有读取成功的记录，移开旧缓存后仍复现。第三轮缺少串口回读，暂不能判定是否命中错误码转换条件。未改动机内引导项，未验证登录和下载。

## 界面流畅度

在 wakeindex01 上各取一次代表性窗口。统计的是完成显示锁存的画面间隔。时间分桶宽 0.25 毫秒，31.75 毫秒起进入最后一桶，超过 100 毫秒的间隔单独计数。不同场景停顿比例不同，结果不宜直接当作动画帧率。

| 场景 | 帧间隔中位数 | P95 | 单列的长间隔 |
|---|---:|---:|---:|
| 连续滑动设置列表 | 约 8.37 ms | 约 8.37 ms | 5 |
| 在通用、显示与亮度、墙纸间切换 | 约 16.62 ms | ≥31.75 ms | 36 |

### 新版复测

wakeroll02 三次启动后显示接口计数约为 119.8 Hz。新版复测时用户报告这次切页较流畅。下表按累计计数的差值统计，包含打开页面、停顿及重复操作，没有记录屏幕内容或用户输入。分段根据计数变化选取，未与单次点击同步。

| 按采样起点分段 | 发起同步等待 | 等待至少 8 ms 后就绪 | 显示接口频率 |
|---|---:|---:|---:|
| 0–2.60 s | 150 | 61 | 119.80 Hz |
| 2.60–16.45 s | 224 | 4 | 119.86 Hz |
| 16.45–36.38 s | 916 | 0 | 119.79 Hz |

显示同步等待集中在前段。计数器在等待开始和完成时分别更新，跨窗口边界会有偏差。这里的 8 ms 是驱动计数门槛，不能直接折算成掉帧数。这次没有稳定复现明显的卡顿。两次测试使用了不同版本、操作与指标，不能据此判断新版比旧版快了多少。

### 测量限制与下一步

- 板级 LegacyDisplayProbe.cpp 的 light 模式不采集画面摘要，也不测从输入到显示的延迟。build-opd2515-drivers.py 生成的直接提交路径中，部分模式下 pendingFenceWaitUs 没有逐帧刷新。轻量模式显示的 fence_max_us 不适合用于排除 GPU 等待。切换页面时先比较 fb stats 中 fwaits、f8ms 和 fsum 的前后差值，排除重启、计数回绕与跨界等待，避免把启动以来的最大值当成这次操作的峰值。
- [上游同步讨论](https://github.com/aigogogo123/opd2515-ipados27-flasher/issues/1#issuecomment-8155681400)提到 Core Image 和异步提交。当前补丁已经含 iPadOS 的 CI_ENABLE_MPS 默认处理，启动配置也未显式关闭异步提交。尚未确认运行时每一条路径，不宜重复叠加参数。
- 下一轮在相同亮度、温度和帧率下，把首次打开、重复切页、连续滚动分成三组。记录按下到选中高亮、松手到右侧内容首帧两个时间。可用高速外摄只拍手指与无个人信息的测试区域，或用只记事件时刻的诊断版并和外摄交叉验证。对比修复前后的 P50、P95、超长等待与漏样数量，同时复测锁屏和应用保留。

### 视频播放与渲染（2026-12-30）

抖音在默认 `guid` 模式下可启动并正常出声，最初观察到视频画面持续卡顿；后续机主报告为**只有声音没有画面**，已单独开 [#6](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/6)。同一设备上王者荣耀可稳定 **120 FPS** 运行、系统 AVPlayer H.264 显示正常、AV1 硬解正常，因此问题更可能位于抖音自研视频引擎的渲染/显示路径，而非通用 GPU 性能、解码器缺失或商店链路；具体失败点待解锁复现日志确认。

微信在重启后的持久启动环境中仍出现启动崩溃报告，已开 [#4](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/4)；哔哩哔哩视频无法播放已开 [#5](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/5)。三者均属于应用/系统兼容性或应用自研运行时问题，非商店下载与安装链路。

## 相机与变焦

系统相机可以打开。根据 Opd2515VirtualUvc.cpp，后摄 SC1320CS 和前摄 SC820CS 由虚拟 UVC 层提供视频流。Build #51.7 的 adreno-metal.patch 把摄像头标为前后内置广角。Opd2515UvcProto.h 和适配补丁有后摄对焦、测光与曝光处理，当前未找到从相机界面到传感器或图像裁切的变焦控制链。界面缺少变焦也不能单独证明相机应用被替换。

1. 先读取前后摄的可用变焦范围与当前格式，核实是否只报 1×，并比较系统相机与独立预览表现。
2. 建议先做后摄 1×–2× 数码变焦原型，保持画幅比例，在已有缩放步骤处理中心裁切。对焦点和测光位置同步换算到原始取景范围。该范围是测试目标，不代表已支持光学变焦。
3. 在同一场景对比 1×、中间倍率、2×、回到 1×。检查横竖屏、前后切换、预览与照片和录像的一致性、点按对焦及发热。本轮没有开启摄像头或采集图像。
