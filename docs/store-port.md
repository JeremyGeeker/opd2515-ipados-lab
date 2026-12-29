# App Store 移植评估

> 2026-12-30 更新：AppleAuthStore Phase 2 已在本机打通原生 App Store 的登录、购买、下载、安装与启动；机主实测王者荣耀 **120 FPS** 流畅运行；Phase 2 运行层已写入 p17 Next 槽并完成持久启动验证（登录会话与应用保留）。最新结果、配置和证据边界见 [商店 Phase 2 实测](store-phase2.md)、[p17 持久化记录](p17-persist.md) 与 [已知问题](known-issues.md#商店购买与下载已通过)。本文其余内容保留前期移植评估、失败记录和对照调查；其中“未通过”等结论仅对应当时的基线。

测试对象是 OPPO Pad Mini OPD2515、iPadOS 27.0.1（24A446）、Build #51.7。早期目标是让未登录用户能从原生商店打开首页、搜索和商品详情；在 AppleAuthStore Phase 2 之前，三项均未通过。[实机记录](known-issues.md#商店连接与登录)覆盖原 Wi-Fi、手机热点、Safari 网页和从网页跳转原生商店的对照。

## 哪些工作可以复用

| 项目 | 公开证据 | OPD2515 的处理 |
|---|---|---|
| [小米 13 UniXNU-fuxi #122](https://github.com/UniXNU/UniXNU-fuxi/pull/122) | 草案作者报告在 SM8550、iOS 27.0.1（24A446）上完成登录、双重认证、App Store 下载与启动。没有本机或重启后会话保留的证据 | 采用相同的分步验收方法。上游[设备配置](https://github.com/UniXNU/UniXNU-fuxi/blob/25e76d5b592fb7e00ecc36c8ce263c1711d4c757/board.toml)使用 16 KiB 页。本机板级配置是 4 KiB，设备、系统及运行组件均有差异。不能用该机的内核或整包替换本机。 |
| [小米 13 #51](https://github.com/UniXNU/UniXNU-fuxi/pull/51) | 处理商店与音乐重新打开时的白屏问题，同批还有其他变更。未见只改此项就修复登录的实机对照 | 已适配首次安装的容器目录准备工作。本机首次打开就报无法连接，缓存查找和读取需分开验证。保持原有沙盒策略。 |
| [iDroid #804](https://github.com/tiann/iDroid/issues/804) 和 [#1192](https://github.com/tiann/iDroid/pull/1192) | 恢复四个服务后能渲染 Today 页面框架，内容仍加载不全 | 已将“精简时保留四项原生服务”适配为离线检查。当前两个入口都满足，不产生额外参数。 |
| [iDroid #1122](https://github.com/tiann/iDroid/pull/1122) | 该项目重写网络接口结构时使用了 16 字节名称，导致系统读取错误的接口类型 | 本机使用 XNU 的 24 字节名称。无需改动结构体。 |

安装、启动与冷启动后保留会话是不同的验收项。[另一条安装反馈](https://github.com/tiann/iauth/issues/15)记录了不同应用结果不一致，不能用单个应用的成功推断普遍兼容性。上述对照没有引入第三方账号服务，也没有改变凭据、证书、设备身份、内容授权或签名检查。

## 复现服务保留检查

使用 Python 3.11 以上。将下列三个环境变量分别指向已只读挂载或解出的 24A446 系统卷根目录、应用 #51.7 补丁后的板级源码根目录和本机引导菜单文件。不要提交镜像或菜单。

```sh
python3 tools/check_store.py --system "$SYSTEM_ROOT" \
    --policy "$BOARD/package/Opd2515BootPolicy.c" \
    --menu "$MENU" --entry ipados-next
```

复核回退入口时将最后一个参数改为 `ipados-stable`。检查从系统卷 `System/Library/xpc/launchd.plist` 读取四项原始注册，核对程序文件、各自的关键 Mach 服务和菜单参数。不会连接平板或修改文件。返回 0 表示这组静态条件满足，1 表示至少一项不满足，2 表示输入无法核实。

仅在服务注册完整且唯一问题是 `lite_jobs` 精简误删时，工具才输出合并后的候选 `enable-jobs` 参数。保留其他启用项，遇到显式禁用、缺失文件或不完整注册时不建议覆盖。使用本机 24A446 镜像、当前板级策略和两个入口的参数，分别检出 6、19、8、2 个 Mach 服务。此检查不覆盖用户数据卷上后续产生的策略或进程响应能力。

## 与本机数据卷的关系

对本机首装模板副本与原始系统镜像做只读对照，确认四项服务的注册用户均为 mobile。模板中 mobile 目录与其 Library 的属主、属组是 501 和 20，原始镜像是 501 和 501，目录模式均为 0711。模板中新建的 containers 目录是 501 和 20，模式 0700，原始镜像没有同名目录可作基准。这些是首次启动前的值。启动时系统会创建容器，板级代码还会修正部分属主，不能据此推断运行中的目录无法访问。没有修改目录或重建数据卷。

### 小米 13 和本机的启动方式

[UniXNU-fuxi](https://github.com/UniXNU/UniXNU-fuxi#build--boot) 通过 UEFI 启动，OPD2515 经 GBL、UniXNU 和 DarwinBoot 启动 XNU。在启动 iPadOS 时不需要 Android 在后台运行。通过 Fastboot 向内存临时发送引导镜像也属于这条路径。[iDroid](https://github.com/tiann/iDroid#readme) 在 Android 应用中使用 ikernel 来承载系统，应用能直接执行 ARM64 指令。两者的内核改动不能通用。

### JetPackCache 对照测试

参考 [fuxi 的首装脚本](https://github.com/UniXNU/UniXNU-fuxi/blob/main/scripts/prepare-fuxi-data-seed.py#L940-L957)，[候选补丁 0002](../patches/0002-store-seed-parents.patch)只用于已应用 #51.7 补丁的 UniXNU 源码树里的 `scripts/make-data-seed.py`。仅在新建 24A446 安装模板时预建六个容器父目录。不会为系统服务生成 UUID 或写入缓存。主机临时树已通过补丁应用、重复执行、已有文件保留和符号链接拒绝测试。未在新设备验证。不要为已有安装重建 Data 卷。

在已使用的 OPD2515 上通过 GBL 从内存启动 `jetprobe01`。启动时两处 InternalDaemon 父目录下合计发现 1 个 JetPackCache。六项目录中有四项在启动早期确认为目录，未确认的是 `containers/Data/InternalDaemon` 和 `mobile/Containers/Temp`。这次检查没有区分缺失、链接或其他查询失败，不能据此修改目录。

首次打开和从多任务退出后重新打开，原生商店均提示无法连接。每次主进程查找缓存路径时观察到 6 次成功、1 次 EPERM，打开 2 次成功，读取 14 次成功。两轮合计，后台服务 jetpackassetd 的 12 次打开、30 次读取、4 次内存映射均成功。查找与打开可能是同一请求的两个阶段，计数不能相加。未捕获主进程的映射事件。

计数只覆盖路径中含完整 JetPackCache 目录名的请求及所关联的打开文件。相对路径、缓存命中、共享描述符、其他服务代读和固定容量表项冲突可能漏记。单次 EPERM 不能区分具体策略，也不代表后续 HTTP 请求结果。不记录完整路径、应用数据、账号或网络内容。

第二次临时启动 `jetcache02` 在确认缓存目录唯一、路径无符号链接、备份名空闲后，将原目录改名为同级的 `JetPackCache.opd-jet01.saved`，返回码为 0。改名会保留在 Data 卷上，普通重启不会还原。系统可能清理 Caches 中的文件，这份副本不能替代独立备份。随后观测到后台服务打开新路径 16 次、读取 41 次、映射 4 次，均成功。这些计数不能证明新缓存中的资源完整。

本轮的首次打开、搜索、重开和从 Safari 跳入原生详情均失败。两次启动 App Store 主进程合计 4 次打开、28 次读取成功，每次启动各有一次原始路径查找返回 EPERM。两次均为 `lstat64`（系统调用 340、LOOKUP 0）。这一步只查询文件属性。单独移开旧缓存没有恢复商店，也没有重现小米 13 报告的重开白屏。

第三次临时镜像 `jetmiss03` 以第一版为基础，取消第二版的改名操作。仅对主进程 AppStore 在指定 InternalDaemon 容器的 JetPackCache 目录或其子路径执行 `lstat64` 时已经被拒绝的 LOOKUP，尝试把 EPERM 改成 ENOENT。两者都表示失败，均不返回文件属性。其余进程、读写和映射的权限保持原样。该对照没有引入小米 13 补丁中的只读访问例外，因此不能用来判断完整补丁是否有效。

主机测试覆盖 3,202,128 个进程、目标、操作、系统调用与返回码组合，未见错误变为成功。另行检查了路径边界、目录名、UUID、备份名和停用行为。诊断窗口内先记录原始错误，再单独统计改为 ENOENT 的次数。最迟在正常重启进入机内版本后，实验行为停止。机内 NEXT 和 Stable 未更新。

GBL 已接受 `fastboot boot`，机主随后进入系统，反馈首页、搜索和原生详情仍然无法连接。USB 串口未重新出现，未能核对运行中的构建号和错误码转换次数。无计数时记录为未知，不能记作零次命中，也不能据此排除缓存权限问题。

这三次测试均未通过商店内容验收，不建议并入 NEXT。后续先确认实际运行版本及对应观测窗口。若查找失败的返回码已按预期转换而页面仍失败，应优先区分商店资源装载、请求和响应处理各阶段的应用层错误，避免重复移走缓存。未采集账号、请求内容或完整诊断包。

## 后续验收

1. 在不输入账号的情况下分别验证原生首页内容、搜索结果、商品详情和截图。普通网页和 TCP 连接成功不能替代这一项。
2. 仅在内容加载稳定后，由机主在可信环境中验证系统登录、双重认证和重新打开后的会话保留。
3. 用正常授权的免费应用分别验证获取、安装、打开及再次启动。完整关机后再核对应用和会话是否保留。

截至 2026-12-30：已登录环境下的购买、下载、安装与部分应用启动已由 AppleAuthStore Phase 2 打通，王者荣耀实测 120 FPS（见文末与 [商店 Phase 2 实测](store-phase2.md)）；Phase 2 运行层已写入 p17 Next 槽并完成持久启动验证，登录会话与已安装应用保留（见 [p17 持久化记录](p17-persist.md)）。未登录浏览、重启后的新下载/更新、应用更新、收据持久化与长期多轮重启稳定性仍需补测。

## 2026-12-30 opd-debugd 实测补充

在 wakeroll02 + AppSync + opd-debugd 上，App Store 页面与商品详情可以加载（AppStore 进程 TLS 握手成功、HTTP 200；串口截图可见 Today 栏目和抖音详情页）。但购买/下载请求在 `AMSMescalFairPlay SAPExchange` 失败（`-42036`），并出现 `AMSErrorDomain 304 "Mescal Failed Bad SAP signature"`；内核同时报告 `FairPlayIOKit/.../FairPlayCryptoUtilities.cpp:233: Assertion failure: status == -22`。BAA/DeviceIdentity 也因无 SEP 失败（`SecKeyCreateRandomKey -26276`），日志标记为 non-blocking。因此当前阻塞不是网络、时区或 JetPackCache，而是缺少可用的 Mescal/FairPlay SAP 签名路径；Apple ID 登录也尚未确认成功。详细记录见[已知问题](known-issues.md#2026-12-30-opd-debugd-复测内容可加载购买下载失败于-mescalsap)。

## 2026-12-30 类似移植项目对照

- **UniXNU-fuxi / Xiaomi 13（SM8550，iOS 27.0.1 24A446）**：`UniXNU/AppleAuthStore#12` + `UniXNU/UniXNU-fuxi#122` 仍为 open；PR 说明声称验证 Apple ID 登录、2FA、APNs、App Store 下载/启动。`AppleAuthStore` README 明确标注面向 non-SEP iOS/iPadOS 27，包含 App Store/AMS/Mescal/FairPlay guards、`installd` 同步解密、可选 `sapd`。与本机 iOS 版本和 SoC 平台最接近，但尚未合入，也未在 OPD2515 验证。
- **iDroid iOS 27.2.1 + iAuth 0.7.0**：iAuth（`tiann/iauth`）文档报告登录/2FA、iCloud、App Store 浏览/搜索/下载/安装可用（测试于 Xiaomi 17）；打开加密 App 需从自己的 Apple Silicon Mac 或已越狱 iPhone 导入授权后重装。iAuth 明确不支持 iPadOS/macOS。iDroid 基础仓库 owner 在 #859 说明 v0.7.1 商店虽能打开，但加密 App 不能运行；仍有用户反馈 Cannot Connect / AMS Mescal failure。
- **HakiOS `sapd`**：用 ipatool 的 SAP 引擎（macOS CoreFP 经 Unicorn）替代 AMS Mescal 签名，README 验证商店内容/天气；完整登录/购买/下载尚未作为已验收结论，也未在 OPD2515 验证。
- **Redmi K90 / hackios-redmi-k90-annibale**：issue #46 为外置登录 + 安装后离线解密的 RFC，owner 暂不实现；需用户自己的授权，尚无原生 FairPlay。
- **OneiOS / S23 Ultra**：issue #10 记录登录仍失败（AKAnisetteError -8004 / AKAuthenticationError -7029），镜像已带 sapd 组件。
- **Scion kernel**：README 明确不含 Apple ID、iCloud、App Store，非目标。
- **同机型 Max1ne-Caulfield/opd2515-ipados27**：README 状态为 Apple ID 2FA 可显示、最终验证仍在实测中，未见下载成功记录。

结论：有成功先例，但没有现成的 OPD2515 iPadOS 方案；最接近的是 fuxi/AppleAuthStore 路径，其次是仅限 iDroid iPhone 系统的 iAuth。已向本仓库 issue #3、上游 iPadOS 刷机仓库 #5（及 #3 评论）反馈。

## 2026-12-30 AppleAuthStore Phase 2：GUID 对齐修复

Phase 2 运行层（AppleAuthStore PR #12 + host compat 修复 + 本次 GUID 对齐）在 OPD2515 的 RAM-only 启动中完成了原生 App Store 登录、购买、下载和安装：

- **根因**：购买首次请求返回 200 并完成授权，但认证后的 `buyProduct` 重试返回 HTTP 500（`AMSErrorDomain 301`）。诊断显示 `AMSDevice.deviceGUID` / `SSDevice.uniqueDeviceIdentifier` 返回 40 位设备 GUID，而 kbsync、FairPlay 登记和购买会话绑定 `unixnu-anisetted` 的持久 12 位 `store_guid`；两者不一致使重试无法通过。
- **修复**：把 `AMSDevice.deviceGUID`、`AMSDevice.uniqueDeviceId` 和 `SSDevice.uniqueDeviceIdentifier` 对齐到 12 位 `store_guid`（从 anisetted 回环 `/health` 读取）。默认配置为 `guid`，保留原生 iOS UA 与 FairPlay `dt`；`dt:1` 和 MacAppStore UA 仅作为显式实验开关。
- **实测结果**：机主确认 Apple ID 登录与双重认证正常，App Store 可获取/下载应用；默认 `guid` 模式下，微信（902 MB）与王者荣耀安装成功，王者荣耀实测 **120 FPS** 流畅运行，抖音安装成功并可运行（视频画面卡顿、声音正常）；可选 `guid,dt,ua` 模式下 QQ 音乐端到端成功并可正常使用，但 iOS-only 应用会收到 `MZCommerce.OsIncompatible`。完整时间线、应用 ID、日志摘要和边界见 [商店 Phase 2 实测](store-phase2.md)。
- **p17 持久化**：Phase 2 运行层已写入 p17 Next 槽，全盘回读 SHA-256 `930f40c5…`；仅 Next 的 kernel、gpuaddon、trustcache 变化，Stable 与其余文件未改。持久启动 `boot=esp`、内核 `a37fbc5a-8c066d76`，登录会话与已安装应用保留。详见 [p17 持久化记录](p17-persist.md)。
- **代码**：上游 [UniXNU/AppleAuthStore #13](https://github.com/UniXNU/AppleAuthStore/pull/13)（基于 `main`，`b96fad0`）；本机实测分支为 [JeremyGeeker/AppleAuthStore `opd2515-phase2`](https://github.com/JeremyGeeker/AppleAuthStore/tree/opd2515-phase2)（`808f303`）；补丁副本 [0003-apple-auth-store-guid-align.patch](../patches/0003-apple-auth-store-guid-align.patch)。
- **仍需分开处理**：微信启动崩溃（UIKit 初始化阶段，非商店链路）、抖音视频画面卡顿（视频解码/显示路径；同一设备王者荣耀可 120 FPS）、部分安装的收据获取 `Code=5002`，以及重启后的新下载/更新、长期多轮重启稳定性。测试范围为免费应用，付费购买/订阅/内购未验证。
