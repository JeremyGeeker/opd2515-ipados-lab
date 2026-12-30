# 变更日志

本文件记录对外可见的版本变化。实现细节、实机证据与证据边界见对应版本的 Release 说明与 [docs/](docs/README.md)。

- 版本号规则：`v0.1.x` 为同一套 OPD2515 iPadOS 27 移植基础之上的增量发布；内核版本单独以构建号与 SHA-256 标识。
- 当前内核产物：**v0.1.1 内核**（`a37fbc5a-wakeindex02`，172 补丁，SHA-256 `02486c9729ad78137c278e7cfe71fbede8cf7aead54997471995baf3cf5ff5c1`）。v0.1.2–v0.1.4 均未改变内核二进制；v0.1.4 的微信修复位于 ADT `text_fixups`。
- 当前维护者设备：运行 **v0.1.1 内核 + 219eddb 运行层 + 微信修复 ADT**（p17 Next `7ec6ac0d…`）；v0.1.0/v0.1.1 旧组与 `deb6abb1…` 回滚备份保留。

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
- **公开包不包含 ADT、运行层 addon/trust、vroot、p17/p16 镜像或设备身份**；微信修复的 ADT 含本机 `unique-chip-id`，请按文档在你自己的 `board.toml` 加入两条规则并重建 ADT。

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

[v0.1.3]: https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.3
[v0.1.2]: https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.2
[v0.1.1]: https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.1
[v0.1.0]: https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.0
