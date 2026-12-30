# 文档索引与阅读路径

本页是仓库与发布包内所有文档的入口。先看[当前状态快照](#当前状态快照)，再按你的身份选择阅读路径。

> 适用版本：**v0.1.5**（2026-12-30，一键安装 Agent Skill + 微信 8.0.81 补丁 `0004` 自动应用 + issue #7 外部设备修复；内核二进制仍为 v0.1.1 的 172 补丁版本）。版本历史见 [CHANGELOG](../CHANGELOG.md)。

## 当前状态快照

| 项目 | 状态 | 详情 |
|---|---|---|
| 最新发布 | **v0.1.5**（一键安装 Agent Skill + 微信补丁自动化 + 外部设备复测修复） | [Release](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.5) · [CHANGELOG](../CHANGELOG.md) |
| 当前内核产物 | v0.1.1 内核，172 补丁，`a37fbc5a-wakeindex02`，SHA-256 `02486c97…` | v0.1.2–v0.1.5 未改变内核二进制；v0.1.4 的微信修复在 ADT `text_fixups`，v0.1.5 起由 skill 通过 `0004` 自动应用并断言；见 [AGENT_README §2](../AGENT_README.md#2-目标完整组合v011-内核--v015-微信修复与当前设备状态) |
| 维护者设备当前状态 | 运行 **v0.1.1** + 219eddb 运行层 + 微信修复 ADT（内核 `a37fbc5a-wakeindex02`、p17 `7ec6ac0d…`） | 2026-12-30 已升级 Next；**v0.1.5 未写入设备**；[微信 8.0.81 修复](wechat-8.0.81.md) |
| 一键安装 / 外部设备（[#7](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/7)） | 🧪 skill 主机测试与包校验通过；四类 #7 问题已修复；**尚未**在第二台干净设备 + 新 IPSW 上完成端到端硬件验证；BL 解锁与 p16 创建仍人工 | [一键安装 Agent Skill](oneclick-install.md) · [SKILL.md](../skills/opd2515-ipados27-install/SKILL.md) · [known-issues · issue #7](known-issues.md#外部设备安装问题issue-7v015-已修复) |
| 原生 App Store | ✅ 登录、获取/购买、下载、安装已实测 | [商店 Phase 2 实测](store-phase2.md) |
| 显示唤醒 / 应用索引 | ✅ 已在 v0.1.1 内核中实机启动验证 | [wakeroll02 验证](wakeroll02-verification.md) · [唤醒](display-wake.md) · [索引](app-index.md) |
| 应用兼容 | ✅ [#4 微信](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/4)（已关闭）、[#5 哔哩哔哩](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/5)（已关闭）已解决；⚠️ [#6 抖音卡首帧](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/6) 仍 open；QQ 飞车下载不兼容、自带 Music 无法正常播放待处理；社区 [#10 AirDrop](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/10)、[#11 多账号 FairPlay](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/11) 仍 open（本版未处理） | [known-issues](known-issues.md#应用兼容问题2026-12-30最新状态) · [微信 8.0.81 修复](wechat-8.0.81.md) |
| 仍未验证 | v0.1.5 skill 的第二台干净设备 + 新 IPSW 端到端验证、重启后新下载/更新、长期多轮重启、付费/订阅、部分收据 `Code=5002` 等 | [known-issues](known-issues.md) · [AGENT_README §5](../AGENT_README.md#5-仍需完成handoff-todo) |

> **证据边界**：本仓库把“主机侧测试通过”“实机验证”“推断/待确认”分开记录。历史报告保留当时结论，并用顶部状态注记指向后续变化；不要把历史记录当作当前设备状态。统一约定见[文档约定](#文档约定)。

## 按身份选择阅读路径

### 1. 第一次接触本项目（设备机主 / 读者）

1. [README](../README.md) — 项目是什么、当前能做什么、不能做什么。
2. [一键安装 Agent Skill](oneclick-install.md) — v0.1.5 新增的推荐路径：把 [SKILL.md](../skills/opd2515-ipados27-install/SKILL.md) 交给 Agent 自动完成解锁后的构建与 Next 写入（自动应用并校验微信 `0004`）；BL 解锁与 p16 创建仍人工。
3. [从 0 到 1 安装指南](../INSTALL_FROM_ZERO.md) — 只有 BL 解锁本身参考原项目；解锁后的 GBL/Root 核验、p16 分区、SHNGROOT、Data 种子、p17、172 补丁内核、AppleAuthStore、Next 更新、验收与回滚全部直接收录；也可作为 skill 的手工复核路径。
4. [当前问题与验收方法](known-issues.md) — 已知缺陷、证据和验收标准（含 issue #7）。
5. [Release](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/latest) — 下载成品包（或独立 skill zip）并先做离线校验。

### 2. 接手执行的 AI Agent / 维护者

1. [AGENT_README](../AGENT_README.md) — 包内容、校验值、硬性约束、Step 0–7 与交接清单。
2. **一键安装 skill（v0.1.5 推荐入口）** — [SKILL.md](../skills/opd2515-ipados27-install/SKILL.md) 与 [oneclick-install.md](oneclick-install.md)；先运行 `doctor --device`，不加 `--confirm-write` 的 `run` 只做宿主构建与包校验，不写设备。
3. [INSTALL_FROM_ZERO](../INSTALL_FROM_ZERO.md) — 每一步命令与门禁（手工执行或复核 skill 时的权威依据）。
4. 发布包内 `manifest.json` 与 `reference/unixnu.toml` — 机器可读清单与启动菜单参考。
5. 运行 `python3 tools/verify_release.py`、`python3 -B -m unittest discover -s tests -v`、`python3 tools/check_docs.py`。
6. 若涉及设备写入：先读 [AGENT_README §3 硬性约束](../AGENT_README.md#3-硬性约束必须遵守) 与 skill 的 [`references/safety-redlines.md`](../skills/opd2515-ipados27-install/references/safety-redlines.md)；未满足条件时停在离线校验。

### 3. 复核结论 / 审计证据

- 商店链路：[商店 Phase 2 实测](store-phase2.md) 与 [脱敏证据](store-phase2-evidence.md)。
- 一键安装与外部设备修复：[一键安装 Agent Skill](oneclick-install.md)（交付物、阶段、安全门、自动应用 `0004`、6 文件 Next 包与仍人工的边界）、[`SKILL.md`](../skills/opd2515-ipados27-install/SKILL.md) 与 [issue #7 记录](known-issues.md#外部设备安装问题issue-7v015-已修复)。
- 微信 8.0.81：[修复与验证记录](wechat-8.0.81.md)（4 KiB 页回调跳板 + 重新定位的 `text_fixups` + v0.1.5 `0004` 自动应用与校验）。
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
| [INSTALL_FROM_ZERO](../INSTALL_FROM_ZERO.md) | 执行指南 | ✅ 当前 | BL 解锁后完整安装、构建、写入、验收与回滚 |
| [AGENT_README](../AGENT_README.md) | Agent 执行指南 | ✅ 当前 | 包内容、版本、约束、Step 0–7、Handoff TODO |
| [oneclick-install.md](oneclick-install.md) | 交付说明 | ✅ 当前 | v0.1.5 一键安装 Agent Skill：交付物、使用方式、微信 `0004` 自动应用与 ADT 校验、6 文件 Next 包、#7 四类修复与仍人工的边界 |
| [SKILL.md](../skills/opd2515-ipados27-install/SKILL.md) | Agent skill 入口 | ✅ 当前 | 交给 Agent 的主入口：前置边界、阶段、安全门、验收、排障；配套 `references/`（`safety-redlines.md`、`troubleshooting.md`、`first-time-p16.md`） |
| [CHANGELOG](../CHANGELOG.md) | 发布历史 | ✅ 当前 | 各版本新增、变更、未改变项 |
| [CONTRIBUTING](../CONTRIBUTING.md) | 贡献规范 | ✅ 当前 | 提交与验证流程、证据标准、发布流程 |
| [SECURITY](../SECURITY.md) | 安全与隐私 | ✅ 当前 | 敏感信息边界、`opd-debugd`、漏洞报告 |
| [known-issues](known-issues.md) | 问题跟踪 | ✅ 当前 | 应用兼容、issue #7 外部设备问题、P0/P1、验收方法、证据边界 |
| [wechat-8.0.81.md](wechat-8.0.81.md) | 修复与验证 | ✅ 当前 | 微信 8.0.81 启动闪退根因、两条 `text_fixups`、v0.1.5 由 `0004` 自动应用与 skill 校验、主机/实机证据与复现步骤 |
| [store-phase2.md](store-phase2.md) | 实测报告 | ⚠️ 历史记录 + 状态注记 | v0.1.0 持久栈的 App Store 根因、配置与实测 |
| [store-phase2-evidence.md](store-phase2-evidence.md) | 脱敏证据 | ⚠️ 历史记录 | 与 Phase 2 对应的可机读状态摘要 |
| [p17-persist.md](p17-persist.md) | 实机记录 | ⚠️ 历史记录 + 后续注记 | v0.1.0 p17 Next 写入、回读与持久启动 |
| [wakeroll02-verification.md](wakeroll02-verification.md) | 实机验证 | ⚠️ 测试内核记录 | 唤醒 0001 与索引 0061 的三次启动验证 |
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
7. **版本同步**：`tools/verify_release.py`、`README.md`、`AGENT_README.md`、`INSTALL_FROM_ZERO.md`、`CHANGELOG.md`、`docs/README.md`、`docs/oneclick-install.md`、`skills/opd2515-ipados27-install/SKILL.md` 与 `release.json` 的版本号必须一致；发布包内 `manifest.json` 是机器可读事实来源。
