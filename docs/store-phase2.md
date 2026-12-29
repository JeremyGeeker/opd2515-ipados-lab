# 商店 Phase 2：购买、下载、安装与启动实测

日期：2026-12-30（Asia/Shanghai）

设备：OPPO Pad Mini（OPD2515，SM8845P）  
系统：iPadOS 27.0.1（24A446），RAM-only 启动（`fastboot boot`，未写入 p17）  
内核构建：`a37fbc5a-8c066d76`

本页记录 AppleAuthStore Phase 2 对原生 App Store 链路的修复与实测。前期失败记录保留在[当前问题与验收方法](known-issues.md#商店连接与登录)和[商店移植评估](store-port.md)。

> 2026-12-30 更新：本页结果采集于 RAM-only Phase 2 会话；随后 Phase 2 运行层已写入 p17 Next 槽并完成持久启动验证，详见 [p17 持久化记录](p17-persist.md)。

> 机主实测确认（2026-12-30）：Apple ID 登录与双重认证正常，App Store 可正常获取并下载应用；**王者荣耀 120 FPS 流畅运行**。以下为本轮修复与详细记录。

## 结果摘要

| 应用 | Bundle / Adam ID | 模式 | 购买、下载、安装 | 启动与使用 |
|---|---|---|---|---|
| QQ 音乐 | `com.tencent.QQMusic` / `414603431` | `guid,dt,ua`（可选实验） | 购买 200；428,229,971 B 通用 IPA；下载与占位/正式安装均成功；`SC_Info/QQMusic.sinf` 齐全 | 机主确认打开、播放正常；主进程与两个 Widget 扩展运行，ODR 资源已加载 |
| 抖音 | `com.ss.iphone.ugc.Aweme` / `1142110895` | `guid`（默认） | 购买成功；下载、安装成功（02:28:35 `Install (New)` Success） | 可运行；声音正常，视频画面持续卡顿（视频渲染路径，非商店链路） |
| 微信 | `com.tencent.xin` / `414478124` | `guid`（默认） | 购买 200；902,875,570 B IPA；02:28:02 安装成功；`WeChat.sinf` 齐全 | 启动崩溃（SIGSEGV，UIKit 初始化阶段）；见[已知边界](#已知边界与遗留问题) |
| 王者荣耀 | `com.tencent.smoba` / `989673964` | `guid`（默认） | 购买成功；下载、安装成功（02:29:37 `Install (New)` Success） | 机主实测 **120 FPS 流畅运行**；进程运行中，无 smoba 崩溃报告 |

结论：**原生 App Store 的登录、购买、下载、安装链路已打通**。默认 `guid` 模式下 iOS-only 应用也能正常获取、下载、安装；王者荣耀 120 FPS 流畅运行。微信启动崩溃与抖音视频画面卡顿属于应用/系统兼容问题，另行定位。

上述结果在 RAM-only Phase 2 会话中采集；随后已将同一运行层写入 p17 Next 槽并验证持久启动，见 [p17 持久化记录](p17-persist.md)。

## 根因与修复

### 修复前的失败

购买授权成功后，App Store 会重试 `p15-buy.itunes.apple.com/WebObjects/MZBuy.woa/wa/buyProduct`。在未对齐的 iOS 会话里，认证成功后的重试固定返回 **HTTP 500**：

- `AMSErrorDomain Code=301 "Invalid Status Code ... AMSStatusCode=500"`；
- `appstored` 取消安装协调器，界面退回“获取”；
- 下载尚未开始，因此与 FairPlay 解密、SINF 写入或 `installd` 无关。

诊断发现身份不一致：

- `+[AMSDevice deviceGUID]` 与 `+[AMSDevice uniqueDeviceId]` 返回 40 位十六进制设备 GUID；
- `-[SSDevice uniqueDeviceIdentifier]` 也为 40 位值或 `nil`；
- `unixnu-anisetted` 的持久 `store_guid` 为 12 位十六进制，kbsync、FairPlay 注册和购买会话均绑定该 12 位值。

### 修复内容

上游修复：[UniXNU/AppleAuthStore#13](https://github.com/UniXNU/AppleAuthStore/pull/13)（`b96fad0`；本机实测分支为 [JeremyGeeker/AppleAuthStore `opd2515-phase2`](https://github.com/JeremyGeeker/AppleAuthStore/tree/opd2515-phase2)，提交 `808f303`）。补丁副本见 [0003-apple-auth-store-guid-align.patch](../patches/0003-apple-auth-store-guid-align.patch)。

1. `unixnu-anisetted` 的 loopback `/health` 增加 `store_guid` 与 `store_align` 字段，并读取可选配置 `/private/var/db/unixnu-auth/store_align.txt`。
2. `compat` 增加三个钩子，把 `+[AMSDevice deviceGUID]`、`+[AMSDevice uniqueDeviceId]`、`-[SSDevice uniqueDeviceIdentifier]` 对齐为持久 12 位 `store_guid`（从 `/health` 获取，失败时回退 `adi/state.json`）。
3. 默认配置是 `guid`：只对齐 GUID，保留原生 iOS UA 与 FairPlay `dt`。这修复了 `buyProduct` 重试 HTTP 500，也避免把 iOS-only 应用挡在 `MZCommerce.OsIncompatible`。
4. `dt:1` 与 MacAppStore `(dt:1)` UA 保留为显式实验开关（`guid,dt`、`guid,dt,ua`），默认关闭。

## 配置与切换

配置文件：`/private/var/db/unixnu-auth/store_align.txt`（权限 0644 即可）。缺失时默认为 `guid`。

| 值 | 行为 |
|---|---|
| 缺失 / `guid` | **推荐默认**：仅对齐 GUID，保留原生 iOS UA 与 FairPlay `dt` |
| `guid,dt` | 额外返回 `dt:1`（实验） |
| `guid,dt,ua` | 额外在 `/auth/v1/native/fast` 与 `buyProduct` 使用 MacAppStore `(dt:1)` UA（实验；可让 Mac 兼容应用取得明文 IPA，但部分 iOS-only 应用会收到 `MZCommerce.OsIncompatible`） |
| `none` | 关闭所有对齐 |
| `noacd`、`noacd_guid`、`noacd_dt`、`noacd_ua` | 仅对 `accountsd` 关闭对应项，可与上面的值用逗号组合 |

模式在进程内缓存；修改文件后需要重启 `accountsd`、`appstored`、`AppStore` 等进程，或重新启动系统。诊断日志只记录请求头的存在性位图（如 `hdrs=0x...`），不记录头值、凭据或账号信息。`/health` 只监听回环地址。

## 实测记录

时间均为 2026-12-30（Asia/Shanghai）。日志仅摘录与状态判断有关的行，未保留完整串口流、账号资料或令牌。

### 账号与登录（机主实测）

机主确认在“设置”和 App Store 中完成 Apple ID 登录与双重认证，App Store 可正常获取并下载应用。本轮测试均为正常授权的免费应用；付费购买、订阅与应用内购买未测试。

### 基线：未对齐会话

- 购买首次 `buyProduct` 返回 200，用户收到“已购买”邮件并完成认证；
- 随后重试 `buyProduct` 返回 500；
- `installcoordinationd` 收到取消原因 `AMSErrorDomain 301`，安装协调器被取消，界面回到购买前样式。

### `guid,dt,ua` 对照（MacAppStore 会话）

- 02:20:10 开始购买 `com.tencent.smoba`；
- 02:20:23 `Authentication finished (success: 1)`，随后 `AMSURLSession: Retrying the request...`；
- 02:20:24 重试 `AMSPurchaseProtocolHandler ... StatusCode: 200`，`BuyProduct` 不再返回 500；
- 02:20:24 Apple 返回 `MZCommerce.OsIncompatible`（王者荣耀）；
- 微信同样在后续测试中返回 `MZCommerce.OsIncompatible`。

同一模式下，QQ 音乐（`com.tencent.QQMusic`）于 02:23:18 完成购买：

- 02:23:19 `AMSPurchaseProtocolHandler ... StatusCode: 200`、`AMSPurchaseTask ... Purchase completed successfully`；
- 导入 428 MB 通用 IPA（`Importing AppStore Redownload`），开始下载；
- `AppInstallDownloadTask completing with success`；
- `installd`：`Install (Placeholder)` 与 `Install (New)` 均 `Success`；
- `Finished progress with reason: Install complete`，应用路径下 `SC_Info/QQMusic.sinf` 等文件齐全；
- 机主确认打开、播放正常；后续 ODR 资源下载成功。

### 默认 `guid` 模式

- 02:27:04 购买微信（`com.tencent.xin`）：
  - 认证成功（`Authentication finished (success: 1)`）；
  - 重试 `AMSPurchaseProtocolHandler ... StatusCode: 200`；
  - 下载 902,875,570 B 通用 IPA；
  - 02:28:02 安装完成，`SC_Info/WeChat.sinf` 齐全；
  - 启动时崩溃：异常 `EXC_BAD_ACCESS / SIGSEGV`，触发线程为 `com.apple.main-thread`，回溯经过 `-[UINavigationController initWithRootViewController:]`；本轮至少出现 3 份 `WeChat-2026-12-30-0228*.ips`。
- 02:27:24 购买抖音（`com.ss.iphone.ugc.Aweme`）：
  - 购买、下载、安装成功（02:28:35 `Install (New)` Success）；
  - 机主反馈可运行，声音正常，视频画面卡顿。该现象位于抖音的视频解码/显示路径（同一设备上王者荣耀可 120 FPS），不属于商店链路。
- 02:27:40 购买王者荣耀（`com.tencent.smoba`）：
  - 安装成功（02:29:37 `Install (New)` Success）；
  - 机主实测 120 FPS 流畅运行；复核时 `smoba` 进程仍在运行，未发现 smoba 崩溃报告。

### 其他观察

- 静默凭证校验（`AMSVerifyCredentialsTask`）在部分时刻出现 HTTP 429，但未阻止交互认证和购买；例如 `guid` 模式下 02:26:48/51 的静默校验为 429，而 02:27:04 的购买认证成功。原因未定，可能涉及服务端限流，后续需继续观察。
- 微信、抖音、王者荣耀的安装日志出现 `Writing receipt failed - invalid or missing data (0 B)` 与 `Failed fetching receipt ... ASDServerErrorDomain Code=5002`；安装本身均完成。应用收据的持久化、后续更新和需要收据的流程需要单独验证。
- 早期的 `guid,dt,ua` 实验中，`accountsd` 的 `/auth/v1/native/fast` 曾因缺少与 MacAppStore 会话匹配的 `X-Apple-I-MD-LU` 返回 429；补充 LU 后仍可能被限流。默认 `guid` 模式不使用该 UA 改动，购买认证可正常完成。

## 已知边界与遗留问题

1. **微信启动崩溃**：安装与 `WeChat.sinf` 均成功，应用已由 `fpdec` 解密并重签，但启动进入 UIKit 初始化阶段崩溃。此项属于应用/系统兼容性或应用自身完整性检查，不是 App Store 购买、下载或安装链路；本轮未修复。
2. **抖音视频画面卡顿**：应用可运行且声音正常，画面持续卡顿；同一设备上王者荣耀可 120 FPS 流畅运行，因此更可能是抖音的视频解码/显示路径问题，而非通用 GPU 渲染性能不足；需单独定位。
3. **可选 `guid,dt,ua` 模式**：只建议用于需要明文 IPA 的 Mac 兼容应用；iOS-only 应用会收到 `MZCommerce.OsIncompatible`。默认 `guid` 是当前推荐配置。
4. **收据持久化**：如上述 `Code=5002` 日志所示，收据写入失败不影响安装完成，但可能影响更新、恢复购买等流程。
5. **p17 持久化验证范围**：2026-12-30 已把 Phase 2 运行层写入 p17 Next 槽并完成持久启动验证（`boot=esp`，登录会话与已安装应用保留，见 [p17 持久化记录](p17-persist.md)）。重启后新的下载/安装、应用更新与长期多轮重启稳定性仍待补测；Stable 槽保持原版回退。
6. **未登录浏览**：本轮重点验证已登录账号下的购买、下载、安装；未登录状态下的首页/搜索/详情浏览未重新验收。
7. **测试范围**：均为免费应用；付费购买、订阅与应用内购买未验证。

## 发布与复现位置

- 上游 PR：[UniXNU/AppleAuthStore#13](https://github.com/UniXNU/AppleAuthStore/pull/13)（基于 `main`，`b96fad0`）
- 本机实测分支：[JeremyGeeker/AppleAuthStore `opd2515-phase2`](https://github.com/JeremyGeeker/AppleAuthStore/tree/opd2515-phase2)（`808f303`，基于 PR #12 运行层与 host compat 提交）
- 补丁副本：[patches/0003-apple-auth-store-guid-align.patch](../patches/0003-apple-auth-store-guid-align.patch)
- p17 持久启动记录：[p17-persist.md](p17-persist.md)
- 主机测试：上述 `main` 基线上 `build-compat.py`、`build-anisetted.py` 均编译成功；`test_anisetted_http`、`test_absinthe_nac`、`test_fairplay_pager`、`test_fpdec_crypto`、`test_compat_policy`、`test_fp_dead_xpc` 全部通过。
- 脱敏证据摘要：[store-phase2-evidence.md](store-phase2-evidence.md)。

设备专属 RAM 镜像、addon、owner trust、daemon token、完整串口日志及账号/设备身份信息不进入本仓库；仓库只保留源码差异、测试、文档和脱敏状态记录。
