# OPD2515 iPadOS Lab

[![主机回归测试](https://github.com/JeremyGeeker/opd2515-ipados-lab/actions/workflows/check.yml/badge.svg)](https://github.com/JeremyGeeker/opd2515-ipados-lab/actions/workflows/check.yml)
[![最新发布](https://img.shields.io/github/v/release/JeremyGeeker/opd2515-ipados-lab?label=release)](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases)
[![原创内容仅限非商业使用](https://img.shields.io/badge/License-Noncommercial-orange)](LICENSE)
![设备](https://img.shields.io/badge/device-OPD2515%20%7C%20iPadOS%2027.0.1%20(24A446)-1f6feb)
[![App Store](https://img.shields.io/badge/App%20Store-working-brightgreen)](docs/store-phase2.md)
[![Honor of Kings](https://img.shields.io/badge/Honor%20of%20Kings-120%20FPS-brightgreen)](docs/store-phase2.md)
[![Agent guide](https://img.shields.io/badge/agent-guide%200.1.6.3-blue)](AGENT_README.md)
[![安装工具](https://img.shields.io/badge/install-0.1.6.3%20r3-blue)](docs/oneclick-install.md)

**OPPO Pad Mini（OPD2515）上的 iPadOS 27.0.1 社区移植。** 本仓库提供相对上游 Build #51.7 的增量补丁、主机构建工具和实机记录。

> [!IMPORTANT]
> **本项目的原创代码、补丁和文档仅限非商业使用。任何第三方不得以营利或其他商业目的使用或引用这些内容。** 禁止用于收费刷机、预装销售、付费教程、广告引流或企业生产经营。即使免费提供工具或未实际盈利，也不能用于上述商业活动。
>
> 允许个人自用、非商业研究、修改和分享。详见[非商业许可全文](LICENSE)与[免责声明](docs/disclaimer.md)。[上游及第三方材料](UPSTREAM.md#许可范围)保留原许可，此次变更不追溯既往版本。

**[v0.1.6.3 发布包](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.6.3)** · [抖音、运动传感器修复与实测](docs/release-0.1.6.3.md) · [更新日志](CHANGELOG.md)

**v0.1.6.3 正式版已修复抖音卡首帧，以及加速度计和陀螺仪可用却被系统报告为不支持的问题。** 一键安装工具 r3 默认将两项修复装入 NEXT。已在同一台 OPD2515 上验证正常重启和传感器取样。

从桌面打开哔哩哔哩和《王者荣耀》即可满屏。内置录音可以跨熄屏持续，微信 8.0.81 登录后的图形初始化崩溃已有修复。前版的[三次脱线启动记录](docs/release-0.1.6.2.md)涵盖单、双版本布局。

## 从这里开始

| 你想做什么 | 入口 |
|---|---|
| 确认效果和未解决的问题 | [实机状态](#实机状态) · [已知问题](docs/known-issues.md) |
| 准备首次安装或从旧版升级 | [从 0 到 1](INSTALL_FROM_ZERO.md) · [安装工具](docs/oneclick-install.md) |
| 审核构建、备份与回退条件 | [Agent / 维护者执行指南](AGENT_README.md) · [安全边界](SECURITY.md) |
| 参与开发与复测 | [在电脑上复现](#在电脑上复现) · [贡献指南](CONTRIBUTING.md) |

仅面向 OPD2515、iPadOS 27.0.1（24A446）。这是非官方实验项目。解锁、分区和写入可能清空数据或导致无法启动。安装前请确认备份、恢复路径、设备归属和软件使用权。

## 下载与校验

**只有 Windows？** 请从主分支的[个人云构建指南](docs/cloud-build.md)开始。WSL2 采集和接收，个人私有 GitHub Actions 负责 macOS 编译，无需自备 Mac。最终 NEXT 目标为 v0.1.6.3，尚待真实私有构建和 Windows 实机验收。[进度 #19](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/19)

**本地 Mac 构建**请使用 v0.1.6.3 的 r3 附件。源码包和独立工具都附有[非商业许可 1.0](LICENSE)。r3 沿用 r2 的内核、补丁和启动配置，已安装 r2 的设备无需为许可更新重装。历史 r1、r2 仍按各自发布时的条款使用。

**请选择带 `-r3` 的附件。** 完整包适合本地构建和审阅源码，独立 ZIP 用于一键安装，会获取相同的源码包。两者均保留原有 Stable 文件。请使用新的工作目录，保留旧版备份。GitHub 自动生成的源码快照不含发行清单。

- [源码构建包 r3](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/download/v0.1.6.3/opd2515-ipados-lab-0.1.6.3-r3.tar.gz) · [SHA-256](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/download/v0.1.6.3/opd2515-ipados-lab-0.1.6.3-r3.tar.gz.sha256)
- [独立安装工具 r3](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/download/v0.1.6.3/opd2515-ipados27-install-skill-0.1.6.3-r3.zip) · [SHA-256](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/download/v0.1.6.3/opd2515-ipados27-install-skill-0.1.6.3-r3.zip.sha256)

将第一个压缩包和对应校验文件下载到同一目录。在 Mac 上先核对摘要，再解包验证。这组命令不会访问平板。

```sh
shasum -a 256 -c opd2515-ipados-lab-0.1.6.3-r3.tar.gz.sha256 &&
tar -xzf opd2515-ipados-lab-0.1.6.3-r3.tar.gz &&
cd opd2515-ipados-lab-0.1.6.3-r3 &&
python3 -B tools/verify_release.py
```

本地安装请选择 Release 附件。GitHub 自动生成的源码快照没有发行清单。内核与设备专用组件须按设备构建，公开包不含预编译内核、系统镜像、设备身份、备份或 IPA。v0.1.6 的 [OPD 更新](docs/tablet-updater.md) 已搁置。

## 实机状态

| 项目 | 最近已验证的结果 |
|---|---|
| [通用 iPad 布局 #9](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/9) | 哔哩哔哩 9.25.1 和王者的窗口从 834 × 1194 变为 840 × 1260 点。哔哩哔哩上下各 57 像素黑边归零，王者横屏摇杆、技能点按正常 |
| [内置麦克风 #15](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/15) | 语音备忘录跨熄屏连续录音、唤醒及回放通过，掉样和溢出增量均为 0 |
| [微信 8.0.81 #14](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/14) | 保留登录前的两条兼容规则，补齐 GLES 属性。独立版完成登录，组合版主界面和切页通过 |
| 启动与数据 | [双版本、单版本](docs/release-0.1.6.2.md#两轮脱线启动)和[改名后的第三次启动](docs/release-0.1.6.2.md#第三次脱线启动与菜单改名)均通过。单版本没有可选的 Stable，请保存[本机回退备份](docs/release-0.1.6.2.md#启动与回退) |
| [历史功能验证](docs/store-phase2.md) | 先前版本已测 App Store 单账号登录、获取与安装，以及王者 120 FPS。此轮未复测帧率或完整下载安装 |
| [唤醒和索引](docs/wakeroll02-verification.md) | 早期版本三轮启动通过。本次临时版和首轮机内版均确认跨熄屏录音与唤醒 |
| [抖音卡首帧 #6](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/6) | 仅为进程名 `Aweme` 启用 A829。机内版首开、换片、返回和退出重开均可连续播放 |
| [加速度计、陀螺仪](docs/release-0.1.6.3.md) | 机内版两路均可用。临时版测试时《QQ飞车》恢复显示可点的「获取」，尚未验证安装和游戏运行 |
| 尚未解决 | [隔空投送接收](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/10)、[系统大字体黑屏](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/16)等，详见[问题清单](docs/known-issues.md) |

## 为什么能打通 App Store

本节保留早期单账号测试的背景。多账号和 Apple Music 问题仍在跟踪。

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
| [文档索引与阅读路径](docs/README.md) | 当前状态快照、按身份阅读路径、全部文档的性质与“是否代表最新结论”、文档约定 |
| [一键安装 Agent Skill](docs/oneclick-install.md) | 既有设备和全新设备的区分、补丁顺序、六文件校验、人工确认 |
| [从 0 到 1 安装指南](INSTALL_FROM_ZERO.md) | 完整安装流程：BL 解锁前置仅参考原项目；解锁后 GBL/Root 核验、p16 分区、SHNGROOT、本地组装 iPadOS 源码/资产、172 补丁内核、AppleAuthStore 运行层、Next 更新、验收与回滚直接收录；§12 参考项目与致谢 |
| [Agent / 维护者执行指南](AGENT_README.md) | v0.1.6.3 本机构建、约束、校验与交接 |
| [变更日志](CHANGELOG.md) | 各版本新增/变更/未改变项与发布链接 |
| [贡献指南](CONTRIBUTING.md) · [安全与隐私策略](SECURITY.md) | 可贡献内容、证据标准、测试与发布流程、敏感信息边界与漏洞报告 |
| [唤醒与索引实机验证](docs/wakeroll02-verification.md) | wakeroll02 三次启动（两次全程拔线）的亮屏、应用索引与数据记录；v0.1.0 回归与 v0.1.1 恢复说明 |
| [商店 Phase 2 实测](docs/store-phase2.md) | 根因、配置、应用实测结果、边界与遗留问题 |
| [p17 持久化记录](docs/p17-persist.md) | p17 Next 槽写入信息、全盘回读与持久启动验证 |
| [商店 Phase 2 脱敏证据](docs/store-phase2-evidence.md) | 可机读的脱敏状态记录 |
| [当前问题与验收方法](docs/known-issues.md) | P0/P1 问题、应用兼容、issue #7 外部设备安装问题、v0.1.6 平板更新限制、复现记录与证据边界 |
| [微信 8.0.81 修复记录](docs/wechat-8.0.81.md) | 启动闪退根因、两条 `text_fixups`、v0.1.5 由 `0004` 自动应用与 skill 校验、主机/实机验证与复现步骤 |
| [App Store 移植评估](docs/store-port.md) | 与小米 13、iDroid 等对照，以及历史排查 |
| [锁屏唤醒记录](docs/display-wake.md) | 显示唤醒修复与实机验证 |
| [应用索引诊断](docs/app-index.md) | 重启后主屏应用可见性检查 |
| [微信 8.0.81 补丁 0004](patches/0004-wechat-8.0.81-text-fixups.patch) | 只改 iPadOS profile 的 `payload.text_fixups`（19→21 条），由 skill 自动应用并在 build 阶段断言 |
| [XNU 补丁 0056–0061](patches/xnu/README.md) | AppleAuthStore 注入/挂载、csops entitlements、vmm-hide、JetPackCache 沙箱、LaunchServices 索引重建与构建说明 |
| [上游来源与致谢](UPSTREAM.md) · [版本校验值](upstreams.json) | 构建基线、上游项目与许可 |

## 近期更新

- **工具修订 r3**　源码包和安装工具均附非商业许可，安装器校验两份清单的许可标识。
- **工具修订 r2**　可用 [`inspect-menu --image`](INSTALL_FROM_ZERO.md#72-主机端-dry-run-和备份) 只读检查本机启动分区备份。已有单版本升级后仍为单版本。
- **v0.1.6.3**　[抖音插件和运动节点已纳入常规升级](docs/release-0.1.6.3.md)。首次安装仍先完成 Stable 引导。
- **v0.1.6.2**　新增自动全屏、内置录音及微信登录后图形修复。[实测数据](docs/release-0.1.6.2.md)
- **v0.1.6**　历史版 OPD 更新 App 与 Mac 桥接，后续已搁置。
- **v0.1.5 及更早版本**　安装工具、微信启动修复、应用索引和唤醒等变化见[完整更新日志](CHANGELOG.md)。

## 在电脑上复现

使用 Python 3.11 或更高版本、Git 和支持 C++17 的编译器。前两项在仓库根目录离线运行，第三项会获取固定版本的公开上游文件。

```sh
python3 -B -m unittest discover -s tests -v
python3 -B tools/check_docs.py
python3 -B tools/check_wake.py --fetch
```

[音频及 GLES 主机测试](docs/ag01-checkpoint.md#源码复核)、[密码设置入口](docs/passcode.md#源码复核)和[全屏回放](docs/fullscreen-candidate.md#本机复核)需要相应的本地开发输入。请勿将设备专用产物提交到 Git。

## 仓库内容

- [板级增量](patches/audio-ram/) · [GPU 属性](patches/ag01/) · [全屏与离线回放](patches/fullscreen/) · [XNU 说明](patches/xnu/README.md)
- [安装脚本](skills/opd2515-ipados27-install/) · [主机测试](tests/) · [校验工具](tools/)

## 参与和发布范围

反馈时请附设备型号、系统版本、启动方式、复现步骤与脱敏结果。不要发送密码、账号、设备标识、完整日志、镜像或密钥。第三方组件的来源和许可见 [UPSTREAM.md](UPSTREAM.md)。
