# OPD2515 当前问题与验收方法

适用于 iPadOS 27.0.1（24A446），基于 [Build #51.7](../UPSTREAM.md)。当前维护者设备运行 p17 Next = **v0.1.1 内核**（`a37fbc5a-wakeindex02`）+ **219eddb 运行层** + **微信修复 ADT**（p17 整盘 `7ec6ac0d…`），v0.1.1 已在本机实机启动并验证；**v0.1.6 未写入设备 p17**（仅安装 `OPD 更新` App 做 `--no-apply` 演练），组合与哈希不变。下列观察来自同一台设备。P0 优先处理，P1 保留独立验证路径。

> 2026-12-31 凌晨更新（v0.1.6）：新增原生 iPadOS App **OPD 更新**（`OPDUpdate-0.1.6.ipa`）与 Mac 安全桥接 [`opd_bridge.py`](../skills/opd2515-ipados27-install/scripts/opd_bridge.py)，见 [tablet-updater.md](tablet-updater.md) 与[平板更新与安全桥接（v0.1.6）](#平板更新与安全桥接v016)。**主机侧**：App 共享自测 **143 项**、桥接离线测试 **68 项**、IPA 构建/静态检查 **25 项**、`--force-install` **25 项**、全量主机测试 **230 项通过**；真实 6 文件 demo 包上游 dry-run（`ok=true`，6 文件）、`opd_bridge.py --check` 与签名 HTTP feed 验证通过。**真机 `--no-apply` 演练已通过（2026-12-31 维护者设备实测；未写盘、未重启）**；**真实 ack → 重启 → 自动写盘整链未实机验证**；维护者设备未写入 v0.1.6 的 p17（仅安装 App 做演练；仍为 v0.1.1 + 219eddb + 微信修复 ADT，p17 `7ec6ac0d…`）。安全边界见 [SECURITY.md](../SECURITY.md#平板更新桥接v016安全提示)。
>
> 2026-12-30 晚更新（v0.1.5，历史）：新增 [一键安装 Agent Skill](oneclick-install.md) 与 `patches/0004-wechat-8.0.81-text-fixups.patch`，微信 8.0.81 修复改由 skill 每次构建自动应用并在 ADT 中校验。**issue [#7](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/7) 的四类外部设备问题已在 v0.1.5 的 skill 中修复**：全新 Data 的 `0061` 标记前置改为 first-time 流程（默认 STABLE、不默认 NEXT；写新 SHNGROOT 时手动选 INIT 一次，再基线 STABLE 首次启动，之后才升级 Next；**0061 内核逻辑未改，标记前置保留**）、跨机 kernel/UUID/vroot（始终本地重编 + 6 文件 `esp-update` 含本次 vroot）、`daemons` 目录顺序、干净 base addon 缺 `xpc/launchd.plist(.sig)`（从本机解密 24A446 OS 镜像提取并 4 KiB detached 签名；跨工具链 CDHash 默认记录差异，`--strict-cdhashes` 仅强制四个 AppleAuthStore 参考 CDHash，launchd 缓存因 job 数不同只记录）。**边界：v0.1.5 尚未在第二台干净设备 + 新 IPSW 上完成端到端硬件验证；BL 解锁与 p16 创建（§3.3）仍人工；维护者设备未写入 v0.1.5。** 详见[外部设备安装问题（issue #7）](#外部设备安装问题issue-7v015-已修复)与 [oneclick-install.md](oneclick-install.md)。
>
> 2026-12-30 晚更新（v0.1.4）：维护者设备已升级 p17 Next 到 v0.1.1 内核 + AppleAuthStore 219eddb 运行层 + 微信修复 ADT（`82df2c4c…`）；**#4 微信 8.0.81 启动崩溃已修复并关闭**，**#5 哔哩哔哩视频播放已解决并关闭**；剩余已知问题为 **#6 抖音卡首帧**、**QQ 飞车下载提示“设备不兼容”**、**自带 Music 无法正常播放**。微信修复细节见 [wechat-8.0.81.md](wechat-8.0.81.md)。
>
> 此前记录（保留）：AppleAuthStore Phase 2 已打通原生 App Store 的登录、购买、下载、安装与启动；机主实测王者荣耀 **120 FPS** 流畅运行；Phase 2 运行层已写入 p17 Next 槽并完成持久启动验证（登录会话与已安装应用保留）。最新结果与配置见 [商店 Phase 2 实测](store-phase2.md) 与 [p17 持久化记录](p17-persist.md)。下方「商店连接与登录」保留此前失败记录。
>
> 同日 v0.1.1 发布：v0.1.0 内核在 AppleAuthStore 重建时丢失了显示唤醒与 LaunchServices 索引两项修复；v0.1.1（172 补丁）已在源码与内核中恢复并通过构建标记检查，Next 更新包已准备（dry-run 通过），待写入当前设备；wakeroll02 三轮实机证据见 [验证记录](wakeroll02-verification.md)。请勿继续使用 v0.1.0 内核。
>
> v0.1.2/v0.1.3 为文档与打包更新：内核与设备状态不变；应用兼容问题已分别建立 #4/#5/#6。文档入口与历史文档状态见 [docs/README.md](README.md)。

| 优先级 | 问题 | 当前证据 | 验收 |
|---|---|---|---|
| 已完成 | [App Store 登录、购买、下载与安装](store-phase2.md) | 2026-12-30 Phase 2：Apple ID 登录/双重认证正常，购买重试恢复 200，下载与安装成功；王者荣耀 **120 FPS** 流畅运行，QQ 音乐完整可用；已写入 p17 Next 槽，`boot=esp` 持久启动后登录会话与应用保留 | 已由机主实测；重启后新下载/安装与收据持久化、长期稳定性仍待补测 |
| 已完成 | [显示唤醒](display-wake.md) / [应用索引](app-index.md) | wakeroll02 三次启动（两次全程拔线）亮屏恢复与解锁通过；三次均应用可打开、索引匹配备份成功；v0.1.1 内核已在本机 NEXT 实机启动验证 | 已由机主实测；连续十次/整夜/低电量与索引根因仍待后续（见 [wakeroll02 验证](wakeroll02-verification.md)） |
| 已完成 | [#4 微信 8.0.81 启动崩溃](#4-微信-8081-启动崩溃) | 16 KiB 回调跳板模板与 4 KiB 页内核不兼容；加入两条 `WeChat` `text_fixups` 并重建 ADT 后启动到登录页、无新崩溃 | 机主确认修复成功；[微信修复记录](wechat-8.0.81.md) |
| 已完成 | [#5 哔哩哔哩 9.25.1 视频无法播放](#5-哔哩哔哩-9251-视频无法播放) | renderer=0 补丁包（AVSampleBufferDisplayLayer/系统合成）在 B 站 HD 3.75.2 与通用版 9.25.1 播放正常 | 机主确认；issue #5 已关闭 |
| 跟踪中 | [#6 抖音 41.7.0 卡首帧](#6-抖音-4170-卡首帧) | 41.7.0；声音正常、首帧可见但画面停住；冻结时 spindump 显示首帧后 TTVideoEngine 未继续提交新帧，`render-pipeline-label` 实验无效并已回滚 | 见 [issue #6](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/6)；下一步覆盖全部 commit/present、VideoToolbox 回调与解码/送显区分 |
| 已修复（skill，端到端待验证） | [外部设备安装问题（#7）](#外部设备安装问题issue-7v015-已修复) | v0.1.5 修复四类外部设备问题：首次 Data 的 0061 标记前置流程、跨机 kernel/UUID/vroot、`daemons` 目录顺序、干净 base addon 的 launchd 缓存与跨工具链 CDHash；**尚未**在第二台干净设备 + 新 IPSW 上端到端验证 | 见该节与 [issue #7](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/7) |
| 跟踪中 | [#10 AirDrop](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/10) | 社区反馈，仍 open；本页与 v0.1.5/v0.1.6 未展开处理 | 见 issue #10 |
| 跟踪中 | [#11 多账号 FairPlay](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/11) | 社区实测 `select_cred_for_sinf` 支持双账号 `.cred` 共存（8 个 `.cred` / 2 账号自动解密 `cryptid=0`）；当前门控按目录非空跳过新账号自动登记 | 见 issue #11；待改为按账号判定 |
| 跟踪中 | [#14 微信 8.0.81 登录后崩溃](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/14) | 扫码前修复（#4）已生效；扫码登录进入主界面后约 30s 触发 `MB.AdBrandSer` 线程 `EXC_CRASH / SIGABRT` | 见 issue #14；待定位第二阶段崩溃 |
| 跟踪中 | [#16 显示缩放/更大字体黑屏](#16-显示缩放更大字体黑屏与恢复) | 开启后 `com.apple.iokit.IOMobileGraphicsFamily.plist` 被改为 `1536×2048`，引发 `verify_swap failed` 持续黑屏；删除该文件并干净重启可无损恢复 | 见 issue #16；待加文档提示或内核保护 |
| 真机演练通过；真实写盘待验证 | [平板更新与安全桥接（v0.1.6）](#平板更新与安全桥接v016) | 主机：App 自测 143 项、桥接 68 项、IPA 25 项、oneclick 25 项、全量 230 项、真实 6 文件 demo 包 dry-run 与 `--check` 通过；真机 `--no-apply` 演练通过（2026-12-31；未写盘/未重启）；**真实 ack → 重启 → 自动写盘整链未实机验证** | 见该节与 [tablet-updater.md](tablet-updater.md#验证与边界) |
| 已知问题 | QQ 飞车 / 自带 Music | QQ 飞车无法下载并提示“设备不兼容”；自带 Music 无法正常播放；暂未单独立 issue | 待复现/定位 |
| P0 | [界面流畅度](#界面流畅度) | 内屏约 120 Hz。切页与连续滚动的帧间隔分布不同；王者荣耀可 120 FPS 运行。视频无画面问题单列在应用兼容 #6 | 在同一套操作下对比响应时间和帧间隔，复测功耗与温度；视频路径按 issue 定位 |
| P1 | [相机不能变焦](#相机与变焦) | 前后摄通过虚拟 UVC 接入，已找到对焦和曝光处理，未见变焦控制 | 后摄可调数码变焦，预览和成片取景一致，恢复 1× 正常 |

## 应用兼容问题（2026-12-30，最新状态）

以下问题属于应用/自研运行时与当前 OPD2515 iPadOS 27 环境的兼容性，不是 App Store 购买/下载/安装链路。当前状态：#4 微信、#5 哔哩哔哩已解决并关闭；#6 抖音仍 open；QQ 飞车与自带 Music 为已知问题。

### #4 微信 8.0.81 启动崩溃

- Issue：[#4](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/4)（**已关闭**）· 修复与验证见 [wechat-8.0.81.md](wechat-8.0.81.md)。
- **根因（已确认）**：WeChat 的 16 KiB 回调跳板模板（文件偏移 `0x16484000`，与社区 8.0.80.34 模板逐字节一致）按 16 KiB 页布局计算数据页地址；OPD2515 内核 `vm_page_size=4096`，真实分配器把数据页与代码页放在相邻 4 KiB。9 份崩溃均为同一故障指令/槽位（`ldr x13,[x12]`，PC `0x121bb500c`、FAR `0x121bb10b8`、slot `+0xb8`）。
- **修复**：在 iPadOS profile 的 `payload.text_fixups` 增加两条 `WeChat` 规则，把 slot 距离 `0x4000` 改为 `0x1000`，并以 `adr x12,#-0x1010; nop; nop` 取代 16 KiB mask；`./unixnu payload` 重建 ADT 后写入 Next。
- **实机验证**：串口出现 `text-fixup: WeChat+0x16484000 (16 bytes) applied` 与 `+0x16484010 (12 bytes) applied`；微信启动至扫码登录页并保持运行，无新崩溃；机主确认修复成功。第二阶段 Flutter MTLB 2.2 由 219eddb 运行层的 `0100` 补丁覆盖，未改运行层。
- **v0.1.5 自动化**：[`patches/0004-wechat-8.0.81-text-fixups.patch`](../patches/0004-wechat-8.0.81-text-fixups.patch) 只改 iPadOS profile 的 `payload.text_fixups`（19→21 条）；[一键安装 skill](oneclick-install.md) 每次构建自动应用，`build` 阶段从 `payload.img` 提取 ADT 并断言两条规则，缺失即失败并在写设备前中止。手工步骤仍保留在 [INSTALL_FROM_ZERO §5.5](../INSTALL_FROM_ZERO.md#55-微信-8081-兼容性修复v014-新增v015-自动化) 与 [wechat-8.0.81.md](wechat-8.0.81.md)。
- **后续边界（#14）**：外部设备验证两条规则命中并顺利扫码登录后，在进入主界面约 30 秒内连续触发新的 `EXC_CRASH / SIGABRT`（故障线程 `MB.AdBrandSer`，偏移 `WeChat + 0x15e74964 / 0x15e57e18 / 0x15e5aea8`），与 #4 不同，详见 [issue #14](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/14)。

### #5 哔哩哔哩 9.25.1 视频无法播放

- Issue：[#5](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/5)（**已关闭**）· 证据：2026-12-30 03:13:56–03:14:43 日志。
- **已确认**：`videocodecd` 为 PID 408 创建 4 个 AV1 硬解会话，分别 `decoded 401/74/83/386 dropped 0`；Metal 着色器编译成功；系统 `VTIsHardwareDecodeSupported` 为 `avc1=1, hvc1=1, av01=1`；同一时间 smoba 的 AVPlayer H.264 正常解码显示。
- **原因判定**：AV1 解码与 Metal 编译正常；问题在哔哩哔哩**自研 IJK/自定义播放器渲染/呈现链**没有把解码帧显示出来，而不是解码器、网络或商店链路。
- **解决**：使用 renderer=0（AVSampleBufferDisplayLayer/系统合成）补丁包后，B 站 HD 3.75.2 与通用版 9.25.1 在 v0.1.1 + 219eddb 上播放正常；设备主程序补丁字节已确认生效，issue #5 已关闭。

### #6 抖音 41.7.0 卡首帧

- Issue：[#6](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/6)。
- **当前现象（2026-12-30 晚）**：41.7.0 有声音、首帧可见，但画面停在该视频第一帧；弹幕/评论/UI 正常。
- **已确认**：App Store 安装、启动与音频正常，无 Aweme 崩溃报告；VT 探测 H.264/HEVC/AV1 硬解均可用，系统 AVPlayer H.264 可显示，王者荣耀 120 FPS；Aweme 包含 `TTFFmpeg`、`bytevc0/bytevc1enc`、`libvcn`、`AWEDemaciaPlayer`、`AWEMediumVideoImpl`、`AWEVideoFeed`、`ByteBenchCol-Metal` 等自研视频栈。
- **受控 spindump（冻结时 3 秒采样）**：`m2v-*` GPU 工作线程已空闲 33.6 秒；Aweme 无线程阻塞在 `NativeAdrenoMetal`；`VDecod2/VOutle2/Playe2/AOutle2`、Looper 与 VideoToolbox 回调均在条件等待，主线程空闲。结论：首帧后 TTVideoEngine 未再向 Metal 前端提交新帧，问题在解码/播放/显示链路，而非 PSO 标签或驱动等待。
- **实验**：已构建并实机测试含 `render-pipeline-label` 与 video-stats 的运行层，未改善，已完整回滚至 219eddb 运行层。
- **下一步**：扩展统计覆盖全部 commit/present、`nextDrawable`/绑定与 VideoToolbox 解码回调，区分“不再解码”与“解码但不送显”。

### QQ 飞车无法下载

- 现象：下载时提示“设备不兼容”。未另开 issue；需复现并定位商店/设备兼容判定来源。

### 自带 Music 无法正常播放

- 现象：自带 Music 无法正常播放。未另开 issue；需采集播放失败时的日志与具体表现，区分解码、音频输出或渲染路径。

## 外部设备安装问题（issue #7，v0.1.5 已修复）

2026-12-30 在另一台干净设备 + 新 IPSW 上复测时暴露四类“下一位用户”问题，记录于 [issue #7](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/7)。v0.1.5 把修复固化进 [一键安装 Agent Skill](oneclick-install.md)（[`SKILL.md`](../skills/opd2515-ipados27-install/SKILL.md)）。**主机测试与包校验通过，但尚未在第二台干净设备 + 新 IPSW 上完成端到端硬件验证。**

1. **全新 Data 缺 `ls-store-rebuilt-4` 标记（#7 第 1 点）**
   - `0061` 启动时先检查 `/private/var/ngpu/ls-store-rebuilt-4`；缺失会打印 `[opd-index] skipped precheck` / `ls_status=-3`，跳过旧 `.csstore` 清理，在部分 Data 卷上导致 SpringBoard 连续 `NSException` 崩溃并回 UniXNU。**0061 内核逻辑本身未改，标记前置保留。**
   - v0.1.5 first-time 流程：先构建/安装 **Build #51.7 基线** Stable/Next；首次启动菜单默认 `STABLE`、不默认 NEXT；写新 SHNGROOT 时另含一次性 `INIT` 条目（需手动选择一次，避免无人值守重启重复 `data-reset=1`）；首次启动确认（`--first-boot-done`）前拒绝升级 Next；`verify` 检测 `skipped precheck`/`ls_status=-3` 并提示先启动 Stable 一次。
   - 验收：全新 Data 先手动选择 `INIT`（如需）并启动基线 `STABLE` 一次，再切 NEXT；串口无 `[opd-index] skipped precheck` 与 `ls_status=-3`，主屏应用正常。详见 [SKILL §3](../skills/opd2515-ipados27-install/SKILL.md#3-first-time-device-no-p17-yet) 与 [`troubleshooting.md`](../skills/opd2515-ipados27-install/references/troubleshooting.md)。

2. **跨机 kernel / UUID / vroot 不匹配（#7 第 2 点）**
   - 内核绑定源机的 `unique_chip_id` 与卷 UUID；跨机直接使用发布包预编译内核会报 `Failed to mount root device @IOKitBSDInit.cpp:1001`。
   - v0.1.5：skill 始终用本机随机 `unique_chip_id` 本地重编内核；`package` 固定包含从本次 `payload.img` 提取的 `kernel-next.macho.vroot`，`esp-update` 为 **6 文件**（内核、ADT、vroot、addon、trustcache、`unixnu.toml`），`atomic_upgrade_p17.py --slot next` 冷读 **6/6**。不要复用发布包预编译内核、他人 ADT 或 vroot。

3. **`auth` 构建的 `daemons` 目录顺序（#7 第 3 点）**
   - 干净 AppleAuthStore 构建在复制 daemon plist 时失败，因为 `build/runtime-stage/daemons` 尚未创建。
   - v0.1.5 的 [`scripts/auth_runtime.py`](../skills/opd2515-ipados27-install/scripts/auth_runtime.py) 在四个 build 脚本之后、复制 plist 之前创建该目录。

4. **干净 Build #51.7 base addon 缺 launchd 缓存；跨工具链 CDHash 差异（#7 第 4 点）**
   - 纯净 base addon 可能缺 `xpc/launchd.plist` / `xpc/launchd.plist.sig`。
   - v0.1.5：`auth_runtime.py` 从本机解密的 `24A446` OS 镜像只读提取 `/System/Library/xpc/launchd.plist`，以 `org.unixnu.wifi.launchd-cache`、4096 页做 detached 签名，并打包进临时 base addon 后再合并。默认校验签名与 4096 页、记录跨工具链 CDHash 差异但不失败（`verified_auth_cdhashes_match=false`）；`--strict-cdhashes` 仅强制四个 AppleAuthStore 参考 CDHash；launchd 缓存 CDHash 因 base addon 的 job 数不同（clean base 718 vs 维护者 719）只记录、不作为 strict 失败条件。

**证据边界**：以上修复的底层命令来自 v0.1.1/v0.1.4 已验证流程，微信 `0004`/ADT 已实机验证；skill 整体（含上述 #7 修复）**尚未**在第二台干净设备 + 新 IPSW 上完成一次从零到桌面（含微信）的端到端硬件验证。**BL 解锁与 p16 分区创建（[INSTALL_FROM_ZERO §3.3](../INSTALL_FROM_ZERO.md#33-创建-p16-unixnu-分区仅当不存在时高危)）仍人工**，skill 在 p16 缺失时干净停止；需用户自备官方 24A446 IPSW；首次启动需人在场。v0.1.5 **未写入维护者设备**，维护者设备组合与 p17 哈希不变。首次真实运行应按受控维护操作，保留 p17 备份与完整日志。

## 平板更新与安全桥接（v0.1.6）

> [!WARNING]
> **已决定搁置（自下一版本起）**：OPD 更新仍依赖 Mac 桥接（设备专属更新包构建 + ColorOS 写盘），单设备更新尚未实现；下个版本不再发布或推荐 OPD 更新。以下为 v0.1.6 的历史状态与限制，保留供审计；评估依据见 [tablet-updater.md](tablet-updater.md#安全边界与后续路线)。

v0.1.6 新增原生 iPadOS App **OPD 更新** 与 Mac 安全桥接 [`opd_bridge.py`](../skills/opd2515-ipados27-install/scripts/opd_bridge.py)（完整说明见 [tablet-updater.md](tablet-updater.md)）。它把“确认更新”放到 iPad，但写盘仍只在 Mac 的 one-click 引擎内发生。当前状态与限制：

- **验证边界**：主机侧已通过 App 共享逻辑自测（**143 项**）、桥接离线测试（`tests/test_opd_bridge.py` **68 项**）、IPA 构建/静态检查（`tests/test_opd_update_ipa.py` **25 项**）、`--force-install` 测试（`tests/test_oneclick_install.py` **25 项**）、全量主机测试（**230 项**）、真实 6 文件 demo 包上游 `atomic_upgrade_p17.py --slot next --dry-run`（`ok=true`，6 文件）、`opd_bridge.py --check` 与签名 HTTP feed 验证；详见 [tablet-updater.md](tablet-updater.md#验证与边界)。**真机 `--no-apply` 演练已通过（2026-12-31 维护者设备实测）：在维护者 OPD2515 / iPadOS 27.0.1（24A446）上安装并启动 IPA；首次局域网请求触发“本地网络”权限，允许后重试“保存并检查”成功；签名 feed 与 TOFU 指纹（`F593-F565-C11F-0583`）匹配；hwinfo 显示内核 `a37fbc5a-wakeindex02`、电量 73% 充电中；`/status` 为 `phase=dry_run`、`dry_run=true`、`can_apply=false`，App 显示“演练完成（未写盘、未重启）”；设备未重启、未调用 ADB/安装器、未写 p17。** **真实 ack → 重启 → 自动写盘整链尚未实机验证**；维护者设备未写入 v0.1.6 的 p17（仅安装 App 做演练）。
- **受信任家庭局域网 HTTP**：桥接无 TLS；32 字符随机 URL token（`secrets.token_urlsafe(24)`）与 ECDSA P-256 签名能防随意访问与清单篡改，但不能防同网段嗅探 token。不要暴露端口到公网；不要在公共/不可信 Wi-Fi 使用；跨不可信网络需可信 VPN/WireGuard 或未来 HTTPS。
- **TOFU 首次确认**：首次连接必须逐字核对 Mac 终端与 App 显示的 `XXXX-XXXX-XXXX-XXXX` 指纹；不核对就直接信任仍可能被冒充。更换 state 目录或重置身份会改变指纹与 URL，需要“重置配对”。
- **桥接本地秘密**：`<state-dir>/bridge/token`、`<state-dir>/bridge/identity/`（P-256 私钥）、`bridge/apply-*.log`、`<state-dir>/backups/` 与 demo 6 文件包都是本机敏感文件，不得公开或截图；URL 含 token，不要分享。可用 `--reset-token` 轮换（旧 URL 失效）。
- **App 不写 p17**：App 只调用 `opd-debugd` `/v1/hwinfo` 与 `/v1/power`（仅真实 ack 且 `reboot:true`、`dry_run:false` 时），不调用 `/v1/exec`/`/v1/fs/write`，不嵌 debugd/桥接 token；更新包字节不通过 HTTP 传输，始终留在 Mac。
- **桥接会重放写盘**：收到合法 ack 并检测 ColorOS ADB、设备型号、root 与电量后，以固定命令运行 `install --mode next --confirm-write --force-install`；仍有 BL、p17 `0700`、preflight、本地 dry-run、p17 备份、6/6 冷读与回读。`--force-install` 仅跳过“已安装跳过”，不绕过其余门禁；`--allow-reapply` 才允许对已应用的同包重放。
- **失败/超时/已应用需重启桥接**：`failed`/`timeout`/`applied`（未加 `--allow-reapply`）阶段的新 ack 返回 409；`timeout` 表示未写盘。修正后重启桥接开始新会话；重复 ack 不会启动第二次写入。
- **仍需人工**：真实写盘后必须长按音量上+电源选择 `iPadOS 27 → NEXT`；App 不自更新；首次 p16/p17、`INIT`/`STABLE` 首次启动、BL 解锁与 p16 创建仍按原流程；AppSyncProbe 保持独立。真实链未验证前不要把它当作日常无人值守更新手段。第一次输入 URL 时可用键盘工具栏的“完成”收起键盘，再点“保存并检查”；首次连接需允许“本地网络”并再次点按检查。
- **异常恢复未演练**：断电、ADB 掉线、ColorOS 写入失败、桥接进程中断等未做实机演练；回退按 [INSTALL_FROM_ZERO.md §7.4](../INSTALL_FROM_ZERO.md#74-回滚) 选 Stable 或写回 p17 备份，不要清空 Data。

**证据边界**：真机 `--no-apply` 演练已在维护者设备实测通过（2026-12-31）；**真实写盘整链保持“未实机验证”**。测试数量与主机证据见 [tablet-updater.md](tablet-updater.md#验证与边界) 与 Release 说明。

## 商店购买与下载（已通过）

AppleAuthStore Phase 2 已在本机打通原生 App Store 的登录、购买、下载、安装与启动，并已写入 p17 Next 槽完成持久启动验证，详见 [商店 Phase 2 实测](store-phase2.md) 与 [p17 持久化记录](p17-persist.md)。要点：

- **登录与下载**：机主确认在“设置”和 App Store 中完成 Apple ID 登录与双重认证，App Store 可正常获取并下载应用。本轮测试均为免费应用，付费购买/订阅/内购未验证。
- **根因**：`AMSDevice.deviceGUID` / `SSDevice.uniqueDeviceIdentifier` 与持久 12 位 `store_guid` 不一致，导致认证后的 `buyProduct` 重试返回 HTTP 500；不是网络、时区或 FairPlay 解密问题。
- **修复**：把 AMS/SS 设备标识对齐到 `store_guid`；默认配置 `guid`。购买重试恢复 200，之后由正常的 `AppInstallDownloadTask` 下载并安装。
- **实测**：王者荣耀安装成功并实测 **120 FPS** 流畅运行；QQ 音乐完整可用；抖音可运行（后确认卡首帧，见 #6）；微信/哔哩哔哩后续已通过各自修复解决（见上）。
- **持久化**：v0.1.0 时将 p17 Next 槽更新为 Phase 2 运行层，全盘回读 SHA-256 `930f40c5…`；重启后 `boot=esp`、内核 `a37fbc5a-8c066d76`，六个商店/账号进程均加载 `guid` 对齐，账号会话保持活跃，已安装应用保留。Stable 槽保持原版回退。2026-12-30 晚已进一步升级到 **v0.1.1 + 219eddb + 微信修复 ADT**（p17 `7ec6ac0d…`）；当前状态见文首与 [微信修复记录](wechat-8.0.81.md)。
- **边界**：抖音卡首帧（#6）、QQ 飞车下载不兼容、自带 Music 无法正常播放与收据 `Code=5002` 属应用/系统兼容或后续验证项，不影响“购买、下载、安装”结论。微信（#4）与哔哩哔哩（#5）已分别修复（微信登录后新崩溃见 #14）。
- 上游修复：[UniXNU/AppleAuthStore #13](https://github.com/UniXNU/AppleAuthStore/pull/13)；本仓库补丁 [0003-apple-auth-store-guid-align.patch](../patches/0003-apple-auth-store-guid-align.patch)。

## 外部设备补充问题（#11 / #13 / #16）

以下均来自外部 OPD2515（iPadOS 27.0.1 / 24A446）实机复测，供用户避坑与后续修复参考：

### #16 显示缩放/更大字体黑屏与恢复

- **现象与根因**：在系统设置中切换「显示缩放 / 更大字体」并重启后，`/private/var/mobile/Library/Preferences/com.apple.iokit.IOMobileGraphicsFamily.plist` 会被写入 `{'canvas_width': 1536, 'canvas_height': 2048}`，与 OPD2515 原生 `1680×2520` 模式不匹配，导致 `NativeLegacyDisplay: verify_swap failed` 持续刷屏并进入 `SCREEN OFF` 黑屏（USB 串口与 `opd-debugd` 仍在线，未死机）。
- **无损恢复（已实机验证）**：先备份并移除 `/private/var/mobile/Library/Preferences/com.apple.iokit.IOMobileGraphicsFamily.plist`（仅重启 `backboardd` 不足以清缓存），再执行一次干净重启即可恢复原生 `1680×2520` 显示，`verify_swap failed` 归零，应用与数据不变。暂勿在设备上切换显示缩放/更大字体。

### #11 多 Apple ID 共存说明

- 底层 `fpdec.c` 的 `select_cred_for_sinf` 已支持多个账号的 `.cred` 同时存放在 `/private/var/db/unixnu-auth/fairplay/` 并按 `user_id`/`key_id` 匹配解密。
- 当前 `fuxi_fp_enroll_decide_gate` 与 `appstored` 的 `.fpdec_armed` 检查按“目录非空即跳过”，导致切换第 2 个 Apple ID 后新装应用停留在 `cryptid=1` 启动闪退。实测一次性备份暂移已有 `.cred` 与 `.fpdec_armed` 完成第 2 个账号登记，再将原 `.cred` 合并回来后，双账号 **8 个 `.cred`** 可长期共存并自动解密（会占用第 2 个账号的 1 台已授权电脑名额）。

### #13 VPN `ne_vpn_compat` 开关说明

- 在无锁屏密码环境下，代理类应用首次添加 VPN 配置时可能直接跳转到“设置 → VPN”手动配置页。
- `AppleAuthStoreCompat.mm` 已内置开关：向 `/private/var/db/unixnu-auth/ne_vpn_compat`（及备用路径 `/private/var/preferences/com.apple.networkextension.unixnu_compat`）写入 `1\n`（`0644`）即可跳过 `shouldPromptForLocalAuthentication` 拦截，详情见 [issue #13](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/13)。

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

抖音在默认 `guid` 模式下可启动并正常出声，最初观察到视频画面持续卡顿；后续机主报告为卡首帧（有声音、首帧可见但画面停住），已更新 [#6](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/6)。同一设备上王者荣耀可稳定 **120 FPS** 运行、系统 AVPlayer H.264 显示正常、AV1 硬解正常，因此问题更可能位于抖音自研视频引擎的解码/播放/显示路径，而非通用 GPU 性能、解码器缺失或商店链路；受控 spindump 见上文。

微信启动崩溃与哔哩哔哩视频无法播放已分别修复（[微信修复记录](wechat-8.0.81.md)）；它们与抖音、QQ 飞车、自带 Music 同属应用/系统兼容或应用自研运行时问题，非商店下载与安装链路。

## 相机与变焦

系统相机可以打开。根据 Opd2515VirtualUvc.cpp，后摄 SC1320CS 和前摄 SC820CS 由虚拟 UVC 层提供视频流。Build #51.7 的 adreno-metal.patch 把摄像头标为前后内置广角。Opd2515UvcProto.h 和适配补丁有后摄对焦、测光与曝光处理，当前未找到从相机界面到传感器或图像裁切的变焦控制链。界面缺少变焦也不能单独证明相机应用被替换。

1. 先读取前后摄的可用变焦范围与当前格式，核实是否只报 1×，并比较系统相机与独立预览表现。
2. 建议先做后摄 1×–2× 数码变焦原型，保持画幅比例，在已有缩放步骤处理中心裁切。对焦点和测光位置同步换算到原始取景范围。该范围是测试目标，不代表已支持光学变焦。
3. 在同一场景对比 1×、中间倍率、2×、回到 1×。检查横竖屏、前后切换、预览与照片和录像的一致性、点按对焦及发热。本轮没有开启摄像头或采集图像。
