# 变更日志

本文件记录对外可见的版本变化。实现细节、实机证据与证据边界见对应版本的 Release 说明与 [docs/](docs/README.md)。

- 版本号规则：`v0.1.x` 为同一套 OPD2515 iPadOS 27 移植基础之上的增量发布；内核版本单独以构建号与 SHA-256 标识。
- 当前内核产物：**v0.1.1 内核**（`a37fbc5a-wakeindex02`，172 补丁，SHA-256 `02486c9729ad78137c278e7cfe71fbede8cf7aead54997471995baf3cf5ff5c1`）。v0.1.2–v0.1.5 均未改变内核二进制；v0.1.4 的微信修复位于 ADT `text_fixups`，v0.1.5 起由 skill 通过 `0004` 自动应用并在构建阶段断言。
- 当前维护者设备：运行 **v0.1.1 内核 + 219eddb 运行层 + 微信修复 ADT**（p17 Next `7ec6ac0d…`）；v0.1.0/v0.1.1 旧组与 `deb6abb1…` 回滚备份保留。**v0.1.5 未写入设备**（设备组合与 p17 哈希不变）。

## [v0.1.5] — 2026-12-30 · 一键安装 Agent Skill 与微信 8.0.81 补丁自动化

**发布类型**：一键安装 Agent Skill + 微信补丁自动化 + 外部设备复测修复（`release_kind=oneclick_install_skill_and_wechat_patch`；内核二进制不变）。
**Release**：<https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.5>

### 新增

- **一键安装 Agent Skill**：[`skills/opd2515-ipados27-install/`](skills/opd2515-ipados27-install/SKILL.md)，含 `SKILL.md`、可续跑引擎 `scripts/opd2515_oneclick_install.py`（`doctor/run/status/verify/...`，阶段 `bootstrap`–`verify`）、幂等补丁应用器 `scripts/apply_lab_patches.py`、运行层构建辅助 `scripts/auth_runtime.py`、`references/safety-redlines.md`、`references/troubleshooting.md`、`references/first-time-p16.md` 与 `release.json`。从空宿主机工作区完成 Build #51.7 工作区、项目补丁、内核/ADT/vroot、AppleAuthStore 4 KiB 运行层、Next 更新包与 p17 备份/原子升级/校验；不加 `--confirm-write` 时只做宿主构建与包校验。
- 新文档 [docs/oneclick-install.md](docs/oneclick-install.md)：skill 交付物、使用方式、四类问题修复与仍人工的边界；[docs/README.md](docs/README.md) 文档索引与阅读路径同步列出。
- 新补丁 [patches/0004-wechat-8.0.81-text-fixups.patch](patches/0004-wechat-8.0.81-text-fixups.patch)：只改 iPadOS profile 的 `payload.text_fixups`（19→21 条）。
- 独立发布资产 `opd2515-ipados27-install-skill-0.1.5.zip`（及 `.sha256`），可单独下载交给 Agent；`release.json` 固定匹配 release tarball 的 URL 与 SHA-256。

### 修复 / 自动化

- **微信 8.0.81 修复不再只是文档**：skill 每次构建自动应用 `0004` 到 iPadOS profile 的 `payload.text_fixups`（19→21 条）；`build` 阶段从 `payload.img` 提取 ADT 并断言两条 `WeChat` 规则存在，缺失即失败并在写设备前中止。
- **`esp-update` 从 5 文件升级为 6 文件**：新增从本次 `payload.img` 提取的 `kernel-next.macho.vroot`，与内核/ADT/addon/trust/toml 一起做 `atomic_upgrade_p17.py --slot next` 的 6/6 冷读校验，适配跨机/跨 UUID 设备。
- **issue [#7](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/7) 四类外部设备问题**：
  1. **全新 Data 缺 `ls-store-rebuilt-4` 标记**：first-time 流程先构建/安装 Build #51.7 基线 Stable/Next，首次启动菜单默认 `STABLE`、不默认 NEXT（写新 SHNGROOT 时另含一次性 `INIT` 条目，需手动选择一次，避免无人值守重启重复 `data-reset=1`）；确认首次启动（`--first-boot-done`）前拒绝升级 Next；`verify` 检测 `skipped precheck`/`ls_status=-3` 并提示先启动 Stable。**0061 内核逻辑未改，标记前置保留。**
  2. **跨机 kernel/UUID/vroot**：skill 始终用本机随机 `unique_chip_id` 本地重编内核；`package` 固定包含本次 vroot。
  3. **auth 构建目录顺序**：`daemons` 目录改在四个 build 脚本之后创建。
  4. **干净 Build #51.7 base addon 缺 `xpc/launchd.plist(.sig)`**：`auth_runtime.py` 从本机解密 24A446 OS 镜像提取 `launchd.plist`，以标识符 `org.unixnu.wifi.launchd-cache` 做 4 KiB detached 签名并打包临时 base addon；默认校验签名与 4096 页、记录跨工具链 CDHash 差异但不失败；`--strict-cdhashes` 仅强制四个 AppleAuthStore 参考 CDHash，launchd 缓存 CDHash 因 base job 数不同只记录。
- 文档同步：README、AGENT_README、docs 索引、[微信 8.0.81 修复记录](docs/wechat-8.0.81.md) 与 [known-issues](docs/known-issues.md) 更新到 v0.1.5，并写明 skill 整体尚未在第二台干净设备 + 新 IPSW 上完成端到端实机验证。

### 发布包与校验

- `tools/verify_release.py` 更新到 `0.1.5` / `v0.1.5` 与 `release_kind=oneclick_install_skill_and_wechat_patch`，新增对 skill 文件、`patches/0004`、`release.json` 版本/固定上游/两条微信规则、文档与技能版本串的校验；`tools/check_docs.py` 的版本同步纳入 `docs/oneclick-install.md` 与 skill 文件。
- **v0.1.5 共 11 项发布资产**：`README.md`、`AGENT_README.md`、`INSTALL_FROM_ZERO.md`、`kernel-next.macho`、`kernel-next.macho.sha256`、`manifest.json`、`SHA256SUMS`、`opd2515-ipados-lab-0.1.5.tar.gz`、`opd2515-ipados-lab-0.1.5.tar.gz.sha256`、`opd2515-ipados27-install-skill-0.1.5.zip`、`opd2515-ipados27-install-skill-0.1.5.zip.sha256`。发布包继续镜像公开仓库结构，并新增 `skills/`、`docs/oneclick-install.md` 与 `0004`。
- 维护者设备状态不变：仍运行 v0.1.1 内核 + 219eddb 运行层 + 微信修复 ADT（p17 Next `7ec6ac0d…`）；**v0.1.5 未写入设备**。应用兼容 issue #4 微信、#5 哔哩哔哩已关闭；#6 抖音、#10 AirDrop、#11 多账号 FairPlay 仍 open（本版未处理）。

### 边界

- **BL 解锁与 p16 分区创建（§3.3）仍人工**：skill 在 p16 缺失时干净停止，建好后可续跑；需要用户自备官方 24A446 IPSW；首次启动需人在场（`INIT`/`STABLE` 与 `--first-boot-done` 门禁）。
- **v0.1.5 skill 尚未在第二台干净设备 + 新 IPSW 上完成端到端硬件验证**：底层构建命令来自已验证的 v0.1.1/v0.1.4 流程，微信 `0004` 与 ADT 已实机验证；首次真实运行应作为受控维护操作，保留 p17 备份与完整日志。
- `0061` 内核逻辑与 `ls-store-rebuilt-4` 标记前置未改（由 first-time 流程保证顺序）；跨机不复用发布包预编译内核、他人 ADT 或 vroot。**v0.1.5 未写入维护者设备**。

### 未改变 / 不包含

- 内核二进制（`02486c97…`，172 补丁，构建号 `a37fbc5a-wakeindex02`）、维护者当前 vroot（`73d974be…`）与 219eddb 运行层字节均未改变。
- **公开包仍不包含 ADT、运行层 addon/trust、vroot、p17/p16 镜像、IPSW/OS 镜像或设备身份**；这些由 skill 在本机生成并只留在本机。

## [v0.1.4] — 2026-12-30 · 微信 8.0.81 启动闪退修复与状态更新

**发布类型**：应用兼容修复 + 文档更新（内核二进制不变；ADT `text_fixups` 与实机状态更新）。
**Release**：<https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.4>

### 新增 / 修复

- 新增 [docs/wechat-8.0.81.md](docs/wechat-8.0.81.md)：记录微信 8.0.81 启动崩溃的根因（16 KiB 回调跳板模板与 4 KiB 页内核不兼容）、8.0.81 模板定位（文件偏移 `0x16484000`）、两条 `WeChat` `text_fixups`、ADT 重建步骤以及主机/实机验证。
- 维护者设备在 iPadOS profile 的 `payload.text_fixups` 加入两条规则并重建 ADT（`82df2c4c…`，`/chosen/text-fixups` 1222 B / 21 条），写入 p17 Next 后微信 8.0.81 启动至扫码登录页且无新崩溃；机主确认修复成功。串口出现 `text-fixup: WeChat+0x16484000 (16 bytes) applied` 与 `+0x16484010 (12 bytes) applied`。
- 第二阶段 Flutter Metal Impeller / MTLB 2.2：确认 219eddb 运行层已包含 `0100-air-optional-mtlb-extended-header.patch`，WeChat 内嵌 3 个 MTLB 2.2 库（62 个函数）可加载；无需重建运行层。
- 应用兼容状态更新：**#4 微信启动崩溃**与 **#5 哔哩哔哩视频播放**已修复并关闭；**#6 抖音**仍为卡首帧（有声音、首帧可见但画面停住）；QQ 飞车下载提示“设备不兼容”、自带 Music 无法正常播放列为已知问题。
- 文档同步当前实机状态：维护者设备已运行 v0.1.1 内核 + 219eddb 运行层 + 微信修复 ADT（p17 `7ec6ac0d…`）；B 站 HD 3.75.2/通用版 9.25.1、QQ、王者荣耀、英雄联盟手游均验证正常。

### 发布包与校验

- `tools/verify_release.py` 更新到 `0.1.4` / `v0.1.4`，新增 `docs/wechat-8.0.81.md` 必需文件，并把 `runtime_requirements` 的已核验 219eddb 运行层哈希更新为 `849b5af1…` / `cf109d3f…`。
- 发布包继续镜像公开仓库结构，包含 `README.md`、`AGENT_README.md`、`INSTALL_FROM_ZERO.md`、`docs/`、`patches/`、`tests/`、全部公开 `tools/`、`.github/`、`reference/unixnu.toml` 与内核。

### 未改变 / 不包含

- 内核二进制（`02486c97…`，172 补丁，构建号 `a37fbc5a-wakeindex02`）、vroot（`73d974be…`）与 219eddb 运行层字节均未改变。
- **公开包不包含 ADT、运行层 addon/trust、vroot、p17/p16 镜像或设备身份**；微信修复的 ADT 含本机 `unique-chip-id`，请按文档在你自己的 `board.toml` 加入两条规则并重建 ADT（v0.1.5 起由 skill 自动应用 `0004` 并校验）。

## [v0.1.3] — 2026-12-30 · 文档与发布结构整理

**发布类型**：文档与打包更新（内核与设备状态不变）。  
**Release**：<https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.3>

### 新增（仓库结构）

- `docs/README.md`：统一文档索引、当前状态快照、按身份阅读路径与文档约定。
- `CHANGELOG.md`、`CONTRIBUTING.md`、`SECURITY.md`：发布历史、贡献规范与安全/隐私边界。
- `.github/ISSUE_TEMPLATE/`：Bug 报告与应用兼容问题表单；`.github/PULL_REQUEST_TEMPLATE.md`：提交检查清单。
- `tools/check_docs.py`、`tests/test_docs.py`：校验 Markdown 相对链接、锚点、代码围栏与敏感信息模式，并检查版本号同步；CI 已接入。

### 变更（发布成品）

- **发布包改为镜像公开仓库结构**：包内保留 `README.md`（项目总览）、`AGENT_README.md`（Agent 执行指南）、`INSTALL_FROM_ZERO.md`、`docs/`、`patches/`、`tests/`、全部 `tools/`、`.github/`、`reference/unixnu.toml`、`kernel/` 与来源/许可文件。
- 发布包首次包含 `tests/`、全部公开检查工具与文档索引，解压后即可离线运行 `verify_release.py`、主机单元测试与文档检查，不再需要回仓库补齐。
- 独立指南附件使用与仓库一致的文件名 `AGENT_README.md`、`README.md`、`INSTALL_FROM_ZERO.md`；原先的 `README-AGENT.md` 附件名退役。发布包内不再把 Agent 指南重命名为 `README.md`。
- `manifest.json` 增补 `docs_index`、`package_layout`、`quick_start` 等机器可读字段；`verify_release.py` 校验新增文件与发布包布局。
- README 英文概览修正应用兼容状态：抖音为只有声音没有画面（#6），哔哩哔哩为自研播放器无画面（#5），微信为启动崩溃（#4）；并补充“从这里开始”导航。
- GitHub 仓库描述、主页链接与 topics 同步到 v0.1.3（发布后更新）。

### 未改变

- 内核二进制、ADT、vroot、运行层 addon/trust 哈希与 v0.1.1 相同。
- 维护者设备未写入 p17，仍运行 v0.1.0 内核；应用兼容 #4/#5/#6 仍 open。
- 运行层 addon/trust、Apple 源码/IPSW/OS 镜像、p17/p16 镜像与备份、设备身份与 token 仍不随发布。

## [v0.1.2] — 2026-12-30 · 文档更新

**发布类型**：文档更新（内核与设备状态不变）。  
**Release**：<https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.2>

### 新增

- `INSTALL_FROM_ZERO.md` 直接收录 **BL 解锁后的完整安装流程**：GBL/Root 核验（§3.2）、p16 分区（§3.3，含 GPT 备份/规划、F2FS 在线缩容、先备后主 GPT 提交/回读）、SHNGROOT v2 与 Data 种子（§4.5）、基线 p17（§4.6）、172 补丁内核（§5）、AppleAuthStore 运行层（§6）、Next 更新与回滚（§7）、验收（§8）。
- §12 “参考项目与致谢”：向 `GuangYiDing/OPPO-Pad-Mini-macOS-Release`、`aigogogo123/opd2515-ipados27-flasher`、UniXNU 社区、AppleAuthStore、AdrenoMetal、ShengUfs、QcomBaseband、UniXNU-iceland 等参考项目与上游作者致谢；明确 BL 解锁方法与工具归原作者，不重新分发。
- 应用兼容 issues：[#4 微信启动崩溃](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/4)、[#5 哔哩哔哩视频无法播放](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/5)、[#6 抖音只有声音没有画面](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/6)，均带 `bug` 与 `app-compat` 标签并交叉引用。
- README / AGENT_README / known-issues 同步应用兼容状态与证据边界；`docs/known-issues.md` 新增“应用兼容问题”章节。

### 变更

- 指南中的 Data 种子流程对齐实际构建：`./unixnu runtime --init-data` 直接按 `data_gib` 生成完整 `data.dbr`（512 GB 档 306 GiB）；2 GiB `data-ram2g.dbr` 仅作为可选的向上 grow 起点。
- 指南中的 SHNGROOT 流程使用本地已解密 24A446 镜像与 `verified-root-24A446` 目录；用上游 `extract_ipsw_ipados27.py --mode build-shngroot --dry-run` 复核规划大小 `15,753,805,824 B` 与实机一致。
- 版本号与离线校验器升级到 0.1.2；发布包与独立内核沿用 v0.1.1 的同一二进制。

### 未改变

- 内核二进制、ADT、vroot、运行层 addon/trust 哈希与 v0.1.1 相同；维护者设备仍运行 v0.1.0。

## [v0.1.1] — 2026-12-30 · 恢复唤醒/索引修复，新增 0→1 指南

**Release**：<https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.1>

### 新增

- 初版 `INSTALL_FROM_ZERO.md` 与离线校验器 `tools/verify_release.py`、运行层合并工具 `tools/build_auth_runtime.py`。
- XNU 增量补丁 `0061-opd2515-launchservices-index-rebuild.patch` 与 `KeyStoreProbe-bootargs.diff`。
- 172 补丁内核（`a37fbc5a-wakeindex02`，`02486c97…`）：在 AppleAuthStore 补丁基础上恢复显示唤醒补丁 `0001` 与 LaunchServices 索引重建补丁 `0061`。
- 5 文件 Next 更新包；主机侧候选 p17 镜像 `e6efc902…`（未写入设备）。

### 修复

- v0.1.0 内核在 AppleAuthStore Phase 0 重建时丢失唤醒 `0001` 与索引 `0061` 的回归。
- 关闭 issue [#1 锁屏唤醒](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/1) 与 [#2 重启后应用索引](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/2)；实机验证见 `docs/wakeroll02-verification.md`。

### 未改变 / 边界

- 维护者设备未写入 v0.1.1 更新，仍运行 v0.1.0；应用索引旧缓存根因、连续十次唤醒等边界仍保留。

## [v0.1.0] — 2026-12-30 · App Store 打通与 p17 持久化

**Release**：<https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.0>（内核已被 v0.1.1 取代，发布保留供审计）

### 新增

- 原生 App Store 登录、获取/购买、下载、安装链路打通（AppleAuthStore Phase 2，`guid` 对齐修复）。
- 171 补丁内核（`a37fbc5a-8c066d76`，`07d7eb09…`）与 Phase 2 运行层写入 p17 Next 槽；`boot=esp` 持久启动验证通过，登录会话与已安装应用保留。
- Agent 执行指南、主机回归测试、XNU 增量补丁 0056–0060 与离线校验器。

### 已知问题

- v0.1.0 内核缺少唤醒 `0001` 与索引 `0061` 修复；请使用 v0.1.1/v0.1.2/v0.1.3 的同一 172 补丁内核，或按指南重建。
- 微信启动崩溃、抖音画面问题、哔哩哔哩视频问题后来分别记录为 #4/#5/#6。

## 早期预发布标签

- [store-phase2-2026-12-30](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/store-phase2-2026-12-30)：App Store 登录/下载打通与王者荣耀 120 FPS 阶段记录。
- [store-p17-persist-2026-12-30](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/store-p17-persist-2026-12-30)：p17 持久启动阶段记录。

[v0.1.5]: https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.5
[v0.1.3]: https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.3
[v0.1.2]: https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.2
[v0.1.1]: https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.1
[v0.1.0]: https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.0
