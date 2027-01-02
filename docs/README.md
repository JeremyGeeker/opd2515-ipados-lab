# 文档索引与阅读路径

本页是仓库与发布包内所有文档的入口。先看[当前状态快照](#当前状态快照)，再按你的身份选择阅读路径。

> **v0.1.6.3 · 2027-01-01** · OPD2515 · iPadOS 27.0.1（24A446）。先看[正式版实测和回退](release-0.1.6.3.md)。r3 的 NEXT 同时包含抖音专用图形插件和运动传感器修复。
>
> 本版提供源码补丁、工具和本地构建流程。每台平板需单独生成内核、设备树与匹配的运行层。v0.1.6 的 OPD 更新 App 和 Mac 桥接已搁置，本版不发 IPA。

## 当前状态快照

按开发顺序查阅 [ag01 机内基线](ag01-checkpoint.md)、[全屏候选的构建和回退](fullscreen-candidate.md) 与 [v0.1.6.2 实机结果](release-0.1.6.2.md)。

| 项目 | 状态 | 详情 |
|---|---|---|
| Windows 云构建 | 主分支实验功能，私仓构建、WSL2 校验，仍需实际安装验收 | [免自备 Mac 指南](cloud-build.md) |
| 最新发布 | [v0.1.6.3](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.6.3) · [r3 下载与校验](../README.md#下载与校验) | [发布说明](release-0.1.6.3.md) · [变更日志](../CHANGELOG.md) |
| 内核 | `a37fbc5a-ag01`，172 项 XNU 补丁和 4 项板级增量 | [构建与验收](../INSTALL_FROM_ZERO.md) · [维护指南](../AGENT_README.md) |
| 自动全屏 | 王者荣耀和哔哩哔哩通用版 9.25.1 的窗口均从 834 × 1194 变为 840 × 1260 点 | 全屏版已写入 NEXT，双版本、单版本均通过脱线验收 |
| 启动菜单 | 正式版显示 `iPad OS - v0.1.6.3`，三秒后启动 NEXT | [布局兼容与回退](oneclick-install.md) |
| 录音与微信 | 内置麦克风录音跨熄屏和唤醒，回放有声。微信已登录主界面可正常切页 | [验证范围与未测项](known-issues.md) · [微信两阶段修复](wechat-8.0.81.md) |
| 一键安装 / 外部设备（[#7](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/7)） | 🧪 skill 主机测试与包校验通过；四类 #7 问题已修复；**尚未**在第二台干净设备 + 新 IPSW 上完成端到端硬件验证；BL 解锁与 p16 创建仍人工 | [一键安装 Agent Skill](oneclick-install.md) · [SKILL.md](../skills/opd2515-ipados27-install/SKILL.md) · [known-issues · issue #7](known-issues.md#外部设备安装问题issue-7v015-已修复) |
| 原生 App Store | 此前版本已实测免费应用登录、获取、下载、安装，本次未重测 | [商店 Phase 2 实测](store-phase2.md) |
| 显示唤醒 / 应用索引 | ✅ 已在 v0.1.1 内核中实机启动验证 | [wakeroll02 验证](wakeroll02-verification.md) · [唤醒](display-wake.md) · [索引](app-index.md) |
| 应用兼容 | ✅ [#4 微信](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/4)（已关闭）、[#5 哔哩哔哩](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/5)（已关闭）已解决；✅ [#6 抖音卡首帧](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/6) 在 机内版通过；QQ 飞车下载不兼容、自带 Music 无法正常播放待处理；社区 [#10 AirDrop](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/10)、[#11 多账号 FairPlay](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/11) 仍 open（本版未处理） | [known-issues](known-issues.md#应用兼容问题) · [微信 8.0.81 修复](wechat-8.0.81.md) |
| 仍未验证 | r3 自动化全流程、长期待机、第二台设备使用全新 IPSW 的从零安装 | [当前问题](known-issues.md) · [后续工作](../AGENT_README.md#5-仍需完成handoff-todo) |

> **证据边界**：本仓库把“主机侧测试通过”“实机验证”“推断/待确认”分开记录。历史报告保留当时结论，并用顶部状态注记指向后续变化；不要把历史记录当作当前设备状态。统一约定见[文档约定](#文档约定)。

## 按身份选择阅读路径

### 1. 第一次接触本项目（设备机主 / 读者）

1. [README](../README.md) — 项目是什么、当前能做什么、不能做什么。
2. [机内实测](release-0.1.6.2.md) — 区分临时启动、机内两轮功能测试和第三次标题验证。
3. [一键安装 Agent Skill](oneclick-install.md) — 交给 Agent 复核并本地构建。BL 解锁与 p16 创建仍需人工完成。
4. [从 0 到 1 安装指南](../INSTALL_FROM_ZERO.md) — 只有 BL 解锁本身参考原项目；解锁后的 GBL/Root 核验、p16 分区、SHNGROOT、Data 种子、p17、172 补丁内核、AppleAuthStore、Next 更新、验收与回滚全部直接收录；也可作为 skill 的手工复核路径。
5. [当前问题与验收方法](known-issues.md) — 复测条件和各应用的已知限制。
6. [下载带 `-r3` 的发布包与独立 Skill](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.6.3) — 不含设备专用内核、系统镜像或更新 IPA。

### 2. 接手执行的 AI Agent / 维护者

1. [AGENT_README](../AGENT_README.md) — 包内容、校验值、硬性约束、Step 0–7 与交接清单。
2. **一键安装 skill** — [SKILL.md](../skills/opd2515-ipados27-install/SKILL.md) 与 [oneclick-install.md](oneclick-install.md)；先运行 `doctor --device`，不加 `--confirm-write` 的 `run` 只做宿主构建与包校验，不写设备。
3. [实机验收](release-0.1.6.2.md) — 对照内核、设备树规则数及窗口尺寸，区分 RAM 验证和 NEXT 持久启动。
4. [INSTALL_FROM_ZERO](../INSTALL_FROM_ZERO.md) — 每一步命令与门禁（手工执行或复核 skill 时的权威依据）。
5. 发布包内 `manifest.json` 与 `reference/unixnu.toml` — 机器可读清单与启动菜单参考。
6. 运行 `python3 tools/verify_release.py`、`python3 -B -m unittest discover -s tests -v`、`python3 tools/check_docs.py`。
7. 设备写入前先读[硬性约束](../AGENT_README.md#3-硬性约束必须遵守)、[安装红线](../skills/opd2515-ipados27-install/references/safety-redlines.md)和[安全规范](../SECURITY.md)。未满足条件时停在离线校验。

### 3. 复核结论 / 审计证据

- 商店链路：[商店 Phase 2 实测](store-phase2.md) 与 [脱敏证据](store-phase2-evidence.md)。
- 自动全屏、微信和录音的实测对照见[机内验收](release-0.1.6.2.md)。历史更新器记录见 [v0.1.6 平板更新](tablet-updater.md)。
- 一键安装与外部设备修复：[一键安装 Agent Skill](oneclick-install.md)（交付物、阶段、安全门、自动应用 `0004`、6 文件 Next 包与仍人工的边界）、[`SKILL.md`](../skills/opd2515-ipados27-install/SKILL.md) 与 [issue #7 记录](known-issues.md#外部设备安装问题issue-7v015-已修复)。
- 微信 8.0.81 的启动修复与登录后图形初始化修复分别见[两阶段记录](wechat-8.0.81.md)。
- 持久启动：[p17 持久化记录](p17-persist.md)。
- 唤醒与索引：[wakeroll02 实机验证](wakeroll02-verification.md)、[锁屏唤醒记录](display-wake.md)、[应用索引诊断](app-index.md)。
- 历史对照：[App Store 移植评估](store-port.md)。
- 构建来源与许可：[UPSTREAM](../UPSTREAM.md)、[INSTALL §12 参考项目与致谢](../INSTALL_FROM_ZERO.md#12-参考项目与致谢)、[CHANGELOG](../CHANGELOG.md)。

### 4. 贡献者

1. [CONTRIBUTING](../CONTRIBUTING.md) — 可提交内容、证据标准、测试命令、隐私红线、发布流程。
2. [SECURITY](../SECURITY.md) — 敏感信息、`opd-debugd`、漏洞报告方式。
3. 在电脑上运行主机测试与文档检查（见 [README · 在电脑上复现](../README.md#在电脑上复现)）。
4. Issue 模板与 PR 模板见 `.github/`。

## 文档清单

| 文档 | 性质 | 当前是否代表最新结论 | 内容 |
|---|---|---|---|
| [README](../README.md) | 项目总览 | ✅ 当前 | 快速开始、下载、实机状态、应用问题、文档导航、复现 |
| [非商业许可](../LICENSE) · [许可范围](../UPSTREAM.md#许可范围) | 许可证 | 当前 | 原创代码、补丁和文档的非商业使用条件，上游及旧版本例外 |
| [免责声明与非商业引用声明](disclaimer.md) | 项目声明 | 当前 | 商用与商业引用限制、既有许可、设备风险与责任范围 |
| [INSTALL_FROM_ZERO](../INSTALL_FROM_ZERO.md) | 执行指南 | ✅ 当前 | BL 解锁后完整安装、构建、写入、验收与回滚 |
| [AGENT_README](../AGENT_README.md) | Agent 执行指南 | ✅ 当前 | 包内容、版本、约束、Step 0–7、Handoff TODO |
| [release-0.1.6.3.md](release-0.1.6.3.md) | 正式版 | 当前 | 抖音、运动传感器、[A829 插件](../tools/nt04/driver/README.md)、实测与回退 |
| [release-0.1.6.2.md](release-0.1.6.2.md) | 版本验收 | 机内基线 | 窗口尺寸、触控、录放、微信和回退边界 |
| [oneclick-install.md](oneclick-install.md) | 安装说明 | 当前 | 设备本地构建、补丁应用与更新流程 |
| [tablet-updater.md](tablet-updater.md) | 历史记录 | 已搁置 | v0.1.6 OPD 更新 App 与 Mac 桥接 |
| [SKILL.md](../skills/opd2515-ipados27-install/SKILL.md) | Agent skill 入口 | ✅ 当前 | 交给 Agent 的主入口：前置边界、阶段、安全门、验收、排障；配套 `references/`（`safety-redlines.md`、`troubleshooting.md`、`first-time-p16.md`） |
| [CHANGELOG](../CHANGELOG.md) | 发布历史 | ✅ 当前 | 各版本新增、变更、未改变项 |
| [CONTRIBUTING](../CONTRIBUTING.md) | 贡献规范 | ✅ 当前 | 提交与验证流程、证据标准、发布流程 |
| [SECURITY](../SECURITY.md) | 安全与隐私 | ✅ 当前 | 敏感信息边界、`opd-debugd`、平板更新桥接安全提示、漏洞报告 |
| [known-issues](known-issues.md) | 问题跟踪 | 当前 | 已验证的范围、待复测应用和其他设备的适用条件 |
| [wechat-8.0.81.md](wechat-8.0.81.md) | 修复与验证 | 当前 | 启动页修复 #4 和登录后图形初始化修复 #14 |
| [store-phase2.md](store-phase2.md) | 实测报告 | ⚠️ 历史记录 + 状态注记 | v0.1.0 持久栈的 App Store 根因、配置与实测 |
| [store-phase2-evidence.md](store-phase2-evidence.md) | 脱敏证据 | ⚠️ 历史记录 | 与 Phase 2 对应的可机读状态摘要 |
| [p17-persist.md](p17-persist.md) | 实机记录 | ⚠️ 历史记录 + 后续注记 | v0.1.0 p17 Next 写入、回读与持久启动 |
| [wakeroll02-verification.md](wakeroll02-verification.md) | 实机验证 | ⚠️ 测试内核记录 | 唤醒 0001 与索引 0061 的三次启动验证 |
| [passcode.md](passcode.md) | 源码补丁 | 实机已验证输入页 | iPadOS 凭据服务和软件密钥包的复核、重建与验证范围 |
| [display-wake.md](display-wake.md) | 修复说明 | ⚠️ 历史记录 + 状态注记 | 锁屏唤醒修复、补丁与验证 |
| [app-index.md](app-index.md) | 诊断与修复 | ⚠️ 历史记录 + 状态注记 | LaunchServices 索引重建与复现方法 |
| [store-port.md](store-port.md) | 调研记录 | ⚠️ 历史评估 | 与其他移植路线对照、历史排查 |
| [0004-wechat-8.0.81-text-fixups.patch](../patches/0004-wechat-8.0.81-text-fixups.patch) | 源码补丁 | ✅ 当前 | 只改 iPadOS profile 的 `payload.text_fixups`（19→21 条），由 skill 自动应用并在 build 阶段断言 |
| [patches/xnu/README.md](../patches/xnu/README.md) | 补丁说明 | ✅ 当前 | XNU 0056–0061 与构建注意事项 |

## 文档约定

1. **状态与日期**：每份实测文档在顶部写明日期、设备/内核/p17 状态和适用范围；后续状态变化以顶部状态注记或链接到当前文档为准。
2. **证据分级**：区分“主机测试通过”“编译/标记校验”“实机验证”“推断”“待确认”。未验证项写入 `unverified` 或 issue 的“待确认”。
3. **不修改历史结论**：新发现优先在文首加“后续状态”注记，并在 `CHANGELOG` 与相关当前文档中更新；不静默改写旧数据。
4. **脱敏**：只记录公开可复现的哈希、状态码、时间线、应用 ID/版本与脱敏日志摘要。账号、验证码、Cookie、DSID、ECID、序列号、token、设备镜像、运行层和完整串口日志永不进入仓库或 issue。
5. **可执行**：命令中的 `<WORK>`、`<release>`、`<flasher>` 等占位符必须在同页定义或解释；高风险写盘命令必须写明前置门禁和回滚。
6. **链接可验证**：文档内相对链接与锚点由 `python3 tools/check_docs.py` 检查，CI 与发布构建都会运行。
7. **版本同步**：`tools/verify_release.py`、`README.md`、`AGENT_README.md`、`INSTALL_FROM_ZERO.md`、`CHANGELOG.md`、`docs/README.md`、`docs/oneclick-install.md`、`docs/tablet-updater.md`、`skills/opd2515-ipados27-install/SKILL.md` 与 `release.json` 的版本号必须一致；发布包内 `manifest.json` 是机器可读事实来源。
