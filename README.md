# OPD2515 iPadOS Lab

[![主机回归测试](https://github.com/JeremyGeeker/opd2515-ipados-lab/actions/workflows/check.yml/badge.svg)](https://github.com/JeremyGeeker/opd2515-ipados-lab/actions/workflows/check.yml)
[![最新发布](https://img.shields.io/github/v/release/JeremyGeeker/opd2515-ipados-lab?label=release)](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases)
[![License](https://img.shields.io/badge/license-BSD--2--Clause--Patent-blue)](LICENSE)
![设备](https://img.shields.io/badge/device-OPD2515%20%7C%20iPadOS%2027.0.1%20(24A446)-1f6feb)
[![App Store](https://img.shields.io/badge/App%20Store-working-brightgreen)](docs/store-phase2.md)
[![Honor of Kings](https://img.shields.io/badge/Honor%20of%20Kings-120%20FPS-brightgreen)](docs/store-phase2.md)
[![Agent guide](https://img.shields.io/badge/agent-guide%200.1.2-blue)](AGENT_README.md)
[![Install 0→1](https://img.shields.io/badge/install-0%E2%86%921-blue)](INSTALL_FROM_ZERO.md)

**OPPO Pad Mini（OPD2515，SM8845P）iPadOS 27 社区移植的增量补丁、主机回归测试与实机记录。**

> **2026-12-30 里程碑：原生 App Store 登录、购买、下载、安装链路打通；王者荣耀实测 120 FPS 流畅运行；Phase 2 运行层已写入 p17 Next 槽并完成持久启动验证（`boot=esp`）。最新发布 [v0.1.2](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.2)（文档更新）：把 BL 解锁后的完整安装流程直接写入 [从 0 到 1 安装指南](INSTALL_FROM_ZERO.md)，并新增应用兼容 issues #4/#5/#6；内核与运行层哈希不变，仍为 v0.1.1 的 172 补丁内核（已构建、主机校验，Next 更新包 dry-run 通过；机主暂缓写入设备）。**
> 详细根因、配置与实测记录见 [商店 Phase 2 实测](docs/store-phase2.md)、[p17 持久化记录](docs/p17-persist.md)、[wakeroll02 实机验证](docs/wakeroll02-verification.md) 和 [最新发布 v0.1.2](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.2)。v0.1.1 首次包含 172 补丁内核与 0→1 指南；v0.1.0 保留可审计，但其内核缺少唤醒/索引修复，请勿继续使用其内核。

## 下载与 Agent 执行包（v0.1.2）

**[v0.1.2 Release](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.2)** · **[从 0 到 1 安装指南](INSTALL_FROM_ZERO.md)** · **[Agent / 维护者执行指南](AGENT_README.md)** · **[内核说明与披露](AGENT_README.md#3-硬性约束必须遵守)**

> **v0.1.2 是文档更新发布**：发布包与独立内核文件均沿用 v0.1.1 的同一内核二进制（`02486c97…`）、ADT、运行层哈希与设备状态。升级安装内容主要在本指南与发布包内文档，不涉及新的设备写入。v0.1.1 仍保留供审计。

发布附件提供可直接交给其他 Agent 执行的成品包 `opd2515-ipados-lab-0.1.2.tar.gz`，以及独立内核、安装指南和校验文件：

- `kernel/kernel-next.macho` — 172 补丁内核（AppleAuthStore + 唤醒修正 + LaunchServices 索引重建；构建号 `a37fbc5a-wakeindex02`，97,271,808 B，SHA-256 `02486c9729ad78137c278e7cfe71fbede8cf7aead54997471995baf3cf5ff5c1`）
- `INSTALL_FROM_ZERO.md` — 详细 0→1 安装指南：BL 解锁前置仅参考原项目；解锁后 GBL/Root 核验、p16 分区、SHNGROOT、本地组装 iPadOS 源码/资产、172 补丁内核、AppleAuthStore 运行层、Next 更新、验收与回滚全部直接收录（参考项目与作者致谢见 §12）
- `AGENT_README.md`（包内为 `README.md`）与 `docs/` — 状态表、硬性约束、Step 0–7 流程、回滚、已知边界与脱敏证据（含 `wakeroll02-verification.md`）
- `patches/` 与 `patches/xnu/` — 项目补丁、6 个 XNU 增量补丁（0056–0061）与 `KeyStoreProbe-bootargs.diff`
- `tools/verify_release.py`、`tools/build_auth_runtime.py`、`manifest.json`、`SHA256SUMS` — 离线校验、运行层本地合并与完整性清单
- `reference/unixnu.toml` — 已验证的启动菜单参考；`UPSTREAM.md`、`upstreams.json`、`LICENSE` — 来源与许可

解压后先运行：

```sh
python3 tools/verify_release.py
```

> [!WARNING]
> **内核不能单独刷入。** 完整的 Next 槽还需要匹配的 AppleAuthStore 运行层 addon 与 owner trust；它们包含设备专属 `opd-debugd` token，**未包含在本发布中**，可按 [0→1 指南 §6](INSTALL_FROM_ZERO.md) 在本地构建或合并。没有匹配运行层时只做离线校验与阅读，不要写入 p17。发布包同样不包含 iPadOS 源码/IPSW/镜像、p17 镜像/备份、设备身份文件、账号数据或完整串口日志。

> **从 0 到 1**：**BL 解锁本身**参考原项目 [GuangYiDing/OPPO-Pad-Mini-macOS-Release](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/blob/a37fbc5ac46bce28b51e70884ec14977ab74fd40/docs/UNLOCK_AND_ROOT_GUIDE.md)；**解锁后的 GBL/Root 核验、p16 分区、SHNGROOT、构建、p17、运行层与 Next 更新已直接写入 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) §3.2–§8**。iPadOS 27 源码、IPSW、固件与运行层必须在本地组装，不随发布；参考项目与作者致谢见该指南 §12。

## 实机状态

| 能力 | 状态 | 证据 / 说明 |
|---|---|---|
| App Store 登录、购买、下载、安装 | ✅ 已实测 | Apple ID 登录与双重认证、免费应用获取/下载/安装；默认 `guid` 模式；[Phase 2 实测](docs/store-phase2.md) |
| p17 Next 槽持久启动 | ✅ v0.1.0 已验证 / v0.1.1 待写入 | v0.1.0：`boot=esp`、内核 `a37fbc5a-8c066d76`，重启后登录会话与已安装应用保留；[p17 持久化记录](docs/p17-persist.md)。v0.1.1 内核 `a37fbc5a-wakeindex02`（172 补丁）已构建并通过主机校验，Next 更新包 dry-run 通过，机主暂缓写入 |
| 王者荣耀 `com.tencent.smoba` | ✅ 120 FPS | 安装成功；机主实测 120 帧流畅运行；进程运行中，无 smoba 崩溃报告 |
| QQ 音乐 `com.tencent.QQMusic` | ✅ 完整可用 | 购买 → 下载 → 安装 → 打开/播放正常（MacAppStore 明文 IPA 路径，`guid,dt,ua` 模式） |
| 抖音 `com.ss.iphone.ugc.Aweme` | ⚠️ 只有声音没有画面 | 41.7.0；启动与音频正常，自研 TTVideoEngine/渲染链无画面；[issue #6](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/6) |
| 微信 `com.tencent.xin` | ⚠️ 安装成功 / 启动崩溃 | 8.0.81；购买、下载、安装及 `WeChat.sinf` 成功；主线程进入匿名 RWX 动态代码后访问 4K 页边界外地址（SIGSEGV）；[issue #4](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/4) |
| 哔哩哔哩 `tv.danmaku.bilianime` | ⚠️ 视频无法播放 | 9.25.1；AV1 硬解 401/74/83/386 帧（dropped 0）且 Metal 编译成功，但自研播放器渲染无画面；[issue #5](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/5) |
| 锁屏唤醒 OLED | ✅ 已修复并实机验证 | wakeroll02 三次启动（两次全程拔线）通过；v0.1.1 已重新包含（当前设备 p17 待写入）；[验证记录](docs/wakeroll02-verification.md) · [补丁 0001](patches/0001-display-wake.patch) |
| 重启后主屏应用索引 | ✅ 已修复并三轮验证 | 三次启动均 8 应用/16 项文件通过、索引备份成功；v0.1.1 已重新包含 XNU 0061（当前设备 p17 待写入）；根因仍在追踪，[诊断与修复](docs/app-index.md) |
| 相机数码变焦 | ⏳ 待实现 | [当前问题与验收方法](docs/known-issues.md#相机与变焦) |

> 上述应用均为正常授权的免费应用；账号、密码、验证码、令牌、设备身份与完整串口日志不会写入仓库。  
> 2026-12-30 已将 Phase 2 运行层写入 p17 Next 槽并持久启动验证：登录会话与已安装应用保留；Stable 保持原版回退。v0.1.1 进一步把 v0.1.0 重建时丢失的唤醒与索引修复合并回内核；候选 p17 相对当前 `930f40c5…` 只改 Next 槽的 kernel 与 ADT，已通过上游 dry-run，但机主选择暂不写入，当前设备仍运行 v0.1.0 内核。重启后新下载/安装与长期多轮重启稳定性待补测。

### 应用兼容问题（open issues）

| Issue | 现象 | 已确认原因 / 证据 |
|---|---|---|
| [#4 微信启动崩溃](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/4) | 8.0.81 启动即闪退 | 4 份 `.ips` 模式一致：主线程经 `-[UINavigationController initWithRootViewController:]` 进入匿名 RWX 动态代码，FAR 恒为 4K 映射页末端 +0xb8，触发 SIGSEGV；指向 WeChat 动态代码/JIT/反篡改与 4K 页布局兼容性，非安装/商店链路 |
| [#5 哔哩哔哩视频无法播放](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/5) | 9.25.1 打开视频无画面 | `videocodecd` 显示 AV1 硬解成功（401/74/83/386 帧，dropped 0）、Metal 编译成功；系统 AVPlayer H.264 显示正常；问题在 Bilibili 自研 IJK 播放器渲染/呈现链 |
| [#6 抖音只有声音没有画面](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/6) | 41.7.0 有声音无画面 | 排除安装、音频、通用 GPU 与解码器缺失（VT 探测 H.264/HEVC/AV1=1）；问题定位在 TTVideoEngine/AWEDemaciaPlayer 自研视频渲染链；具体解码/渲染失败点待解锁复现日志确认 |

完整日志证据与验收项见 [known-issues.md · 应用兼容问题](docs/known-issues.md#应用兼容问题2026-12-30open) 与各 issue。

## 为什么能打通 App Store

原生商店的首次购买请求会返回 200 并进入认证；修复前，认证成功后的重试 `buyProduct` 返回 **HTTP 500**，导致安装协调器被取消、界面退回“获取”。根因是：

- `+[AMSDevice deviceGUID]` / `+[AMSDevice uniqueDeviceId]` / `-[SSDevice uniqueDeviceIdentifier]` 返回 40 位设备 GUID；
- kbsync、FairPlay 登记与购买会话使用 `unixnu-anisetted` 的持久 12 位 `store_guid`；
- 两者不一致使认证后的购买重试失败。

修复把 AMS/SS 设备标识对齐到 `store_guid`。默认配置 `guid` 只做 GUID 对齐，保留原生 iOS UA 与 FairPlay `dt`；因此 iOS-only 应用也能正常购买、下载和安装。

```mermaid
flowchart LR
  A["App Store 登录 / 购买"] --> B["appstored / accountsd"]
  B --> C["AMSDevice / SSDevice GUID 钩子"]
  C -->|"12-hex store_guid"| D["unixnu-anisetted"]
  D --> E["buyProduct HTTP 200"]
  E --> F["AppInstallDownloadTask"]
  F --> G["fpdec 解密 / 重签"]
  G --> H["installd 安装 + SINF"]
  H --> I["SpringBoard 启动"]
```

- 上游修复 PR：[UniXNU/AppleAuthStore #13](https://github.com/UniXNU/AppleAuthStore/pull/13)（`b96fad0`）
- 本机实测分支：[JeremyGeeker/AppleAuthStore `opd2515-phase2`](https://github.com/JeremyGeeker/AppleAuthStore/tree/opd2515-phase2)（`808f303`）
- 补丁副本：[patches/0003-apple-auth-store-guid-align.patch](patches/0003-apple-auth-store-guid-align.patch)

## 文档导航

| 文档 | 内容 |
|---|---|
| [从 0 到 1 安装指南](INSTALL_FROM_ZERO.md) | 完整安装流程：BL 解锁前置仅参考原项目；解锁后 GBL/Root 核验、p16 分区、SHNGROOT、本地组装 iPadOS 源码/资产、172 补丁内核、AppleAuthStore 运行层、Next 更新、验收与回滚直接收录；§12 参考项目与致谢 |
| [Agent / 维护者执行指南](AGENT_README.md) | v0.1.2 成品包说明、校验值、硬性约束、Step 0–7 执行流程、回滚与交接清单 |
| [唤醒与索引实机验证](docs/wakeroll02-verification.md) | wakeroll02 三次启动（两次全程拔线）的亮屏、应用索引与数据记录；v0.1.0 回归与 v0.1.1 恢复说明 |
| [商店 Phase 2 实测](docs/store-phase2.md) | 根因、配置、应用实测结果、边界与遗留问题 |
| [p17 持久化记录](docs/p17-persist.md) | p17 Next 槽写入信息、全盘回读与持久启动验证 |
| [商店 Phase 2 脱敏证据](docs/store-phase2-evidence.md) | 可机读的脱敏状态记录 |
| [当前问题与验收方法](docs/known-issues.md) | P0/P1 问题、复现记录与证据边界 |
| [App Store 移植评估](docs/store-port.md) | 与小米 13、iDroid 等对照，以及历史排查 |
| [锁屏唤醒记录](docs/display-wake.md) | 显示唤醒修复与实机验证 |
| [应用索引诊断](docs/app-index.md) | 重启后主屏应用可见性检查 |
| [XNU 补丁 0056–0061](patches/xnu/README.md) | AppleAuthStore 注入/挂载、csops entitlements、vmm-hide、JetPackCache 沙箱、LaunchServices 索引重建与构建说明 |
| [上游来源与致谢](UPSTREAM.md) · [版本校验值](upstreams.json) | 构建基线、上游项目与许可 |

## 近期更新

- **2026-12-30** — 发布 **[v0.1.2](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.2)**（文档更新）：将 **BL 解锁后的完整安装过程直接写入 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md)**——GBL/Root 核验、p16 分区（GPT/F2FS 在线缩容命令）、SHNGROOT v2/Data 种子、基线 p17、172 补丁内核、AppleAuthStore、Next 更新与验收全部在本项目内；仅 BL 解锁前置声明参考原项目，并在 §12 向参考项目与上游作者致谢。同步新增应用兼容 issues：[#4 微信启动崩溃](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/4)、[#5 哔哩哔哩视频无法播放](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/5)、[#6 抖音只有声音没有画面](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/6)。内核二进制、ADT 与运行层哈希与 v0.1.1 相同；设备仍运行 v0.1.0，Next 更新仍待机主写入。
- **2026-12-30** — 发布 **[v0.1.1](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.1)**：新增初版 [从 0 到 1 安装指南](INSTALL_FROM_ZERO.md)（当时的指南仅把 BL 解锁前置交由原项目；v0.1.2 已直接收录 BL 解锁后的完整流程）；恢复 v0.1.0 内核丢失的唤醒 0001 与索引 0061 修复，重建 172 补丁内核（`02486c97…`）；新增可复现运行层合并工具 `tools/build_auth_runtime.py`、XNU 0061 与 `KeyStoreProbe-bootargs.diff`；关闭 issue #1/#2。v0.1.0 保留但内核已被取代。
- **2026-12-30** — 发布 **[v0.1.0](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.0)**：新增 [Agent 执行指南](AGENT_README.md)，打包已验证内核、完整文档、XNU 增量补丁与离线校验工具 `tools/verify_release.py`；p17 持久启动与商店 Phase 2 结果纳入发布说明。旧发布 [store-p17-persist-2026-12-30](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/store-p17-persist-2026-12-30) 与 [store-phase2-2026-12-30](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/store-phase2-2026-12-30) 保留。
- **2026-12-30** — Phase 2 运行层写入 p17 Next 槽并完成持久启动验证：`boot=esp`、登录会话/应用保留、商店对齐生效；发布 [store-p17-persist-2026-12-30](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/store-p17-persist-2026-12-30)。
- **2026-12-30** — 原生 App Store 登录、购买、下载、安装打通；王者荣耀 **120 FPS** 流畅运行；QQ 音乐完整可用；发布 [store-phase2-2026-12-30](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/store-phase2-2026-12-30)。
- **2026-12-30** — 新增商店离线服务检查工具、种子父目录补丁与主机回归测试。
- 此前 — 锁屏唤醒修复、重启后应用索引重建与诊断工具。

## 在电脑上复现

需要 Python 3.10 以上、Git 和支持 C++17 的编译器。以下命令在本仓库根目录执行，无需平板、系统镜像或管理员权限。

```sh
python3 -B -m unittest discover -s tests -v
python3 tools/check_wake.py --fetch
```

第一条运行主机回归测试（当前 20 项）；第二条从 GitHub 读取固定版本的公开文件，核验摘要后在临时目录编译驱动回调。商店服务离线检查见 [商店移植评估](docs/store-port.md#复现服务保留检查)。

## 仓库内容

- `docs/` — 实机记录、验收方法、脱敏证据与发布说明
- `patches/` — 增量补丁（显示唤醒、商店种子父目录、AppleAuthStore GUID 对齐）；`patches/xnu/` 收录 6 个 XNU 增量补丁、`KeyStoreProbe-bootargs.diff` 与说明
- `tests/`、`tools/` — 主机回归测试、只读检查工具、发布包离线校验器 `verify_release.py` 与本地运行层合并工具 `build_auth_runtime.py`
- `AGENT_README.md` — 面向其他 Agent 与维护者的 v0.1.2 执行指南（发布包内作为 `README.md`）
- `INSTALL_FROM_ZERO.md` — 详细 0→1 安装指南（发布包内同名）
- `UPSTREAM.md`、`upstreams.json` — 构建来源、提交号与许可

## 参与和发布范围

- 反馈请注明机型、构建号、启动方式、复现步骤和结果；日志只贴与现象有关的脱敏摘要，避免上传账号、密码、验证码、序列号、设备身份文件或完整串口记录。
- 提交补丁时请附上可复现的失败用例，并分开记录主机测试、编译和实机验收。主机测试通过只能说明对应代码路径符合预期。
- 仓库本体仅收录源码差异、测试、诊断文档与工具；Release 附件额外提供已验证内核二进制。发布范围不包含 Apple iPadOS 源码/IPSW/OS 镜像、可刷写完整系统、运行层 addon/trust、p17 镜像或备份、厂商固件、他人备份、设备身份与 token。涉及 iPadOS 源码/Apple 资产的部分必须按 [0→1 指南](INSTALL_FROM_ZERO.md) 在本地组装（参考项目脚本，见该指南 §12 致谢）。内核产物披露见 [Agent 执行指南](AGENT_README.md#3-硬性约束必须遵守)。

<details>
<summary><strong>English overview</strong></summary>

Community bring-up of iPadOS 27.0.1 (24A446) on the OPPO Pad Mini (OPD2515, SM8845P).

As of 2026-12-30, native App Store sign-in, purchase, download and installation are working; Honor of Kings runs at 120 FPS; QQ Music works end to end; Douyin runs (video rendering stutters); WeChat installs but crashes during UIKit startup. The store fix aligns `AMSDevice` / `SSDevice` GUIDs with the persistent 12-hex `store_guid` (upstream [UniXNU/AppleAuthStore #13](https://github.com/UniXNU/AppleAuthStore/pull/13)). The Phase 2 runtime has been written to the p17 Next slot and verified on a persistent `boot=esp` boot (login session and installed apps retained; Stable remains the original fallback).

Release **v0.1.2** is a documentation refresh: it repackages the same v0.1.1 **172-patch** kernel (build `a37fbc5a-wakeindex02`, SHA-256 `02486c97…`), ADT and runtime hashes, unchanged. v0.1.1 superseded v0.1.0 and restored the display-wake fix (`0001`) and the LaunchServices index-rebuild patch (`0061`) that v0.1.0 had lost during its rebuild, alongside the AppleAuthStore patches. v0.1.2 updates `INSTALL_FROM_ZERO.md` so that **only bootloader unlock itself** references the original project (`GuangYiDing/OPPO-Pad-Mini-macOS-Release`); **everything after BL unlock** — GBL/root verification, p16 partitioning, SHNGROOT v2, local iPadOS assembly, patched kernel, AppleAuthStore runtime, baseline p17 and Next update — is now written directly in the guide (§3.2–§8), with reference projects and authors credited in §12. The 5-file Next update bundle passed the upstream dry-run; the owner deferred writing it, so the maintainer tablet still runs the v0.1.0 kernel and the candidate host-side p17 image (`e6efc902…`) is not a device-verified hash. The kernel is **not standalone**: the matching device-specific runtime addon and owner trust are intentionally excluded because they contain the `opd-debugd` token; build or merge them locally as described in the guide. **iPadOS source, IPSW/OS images, vendor firmware and runtime binaries are not included and must be assembled locally.** Three app-compatibility issues are open: [#4 WeChat launch crash](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/4), [#5 Bilibili playback](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/5), [#6 Douyin audio-only](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/6). No device images, credentials, tokens, p17 backups or complete serial logs are published. The kernel binary embeds local build-machine source paths (`/Users/...`, 2,449 occurrences); no token, account identifier or device identity was found in it.

</details>

[BSD-2-Clause-Patent](LICENSE) · [上游与许可范围](UPSTREAM.md#许可范围)
