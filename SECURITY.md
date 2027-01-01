# 安全与隐私策略

本项目是非官方社区移植实验，涉及 Bootloader 解锁、内核补丁、设备专属运行层与启动分区写入。请把本页当作**设备安全与信息公开边界**的第一入口。

> 相关文档：[贡献指南](CONTRIBUTING.md) · [Agent 硬性约束](AGENT_README.md#3-硬性约束必须遵守) · [安装指南的安全边界](INSTALL_FROM_ZERO.md#9-故障排查与安全边界) · [已知问题](docs/known-issues.md)

请阅读[免责声明与非商业引用声明](docs/disclaimer.md)。第三方展示仓库链接或项目截图不能证明其获得授权。请勿向代装人员提供密码、验证码或设备身份文件。

## 支持的版本

| 版本 | 状态 | 说明 |
|---|---|---|
| **v0.1.6.3** | 当前正式构建包 | [抖音驱动与运动节点](docs/release-0.1.6.3.md)随 r3 的 NEXT 部署。请勿分享本机镜像或签名清单 |
| **v0.1.6.2** | 上一版基线 | [实机验收](docs/release-0.1.6.2.md)，内核按设备重建，未发布可直接写入的镜像 |
| v0.1.6（历史） | 平板更新 App + Mac 安全桥接 | 内核与 v0.1.1 相同；新增 `OPD 更新` IPA、`opd_bridge.py` 与 [docs/tablet-updater.md](docs/tablet-updater.md)；**真实 ack → 重启 → 自动写盘整链尚未实机验证** |
| v0.1.5 | 一键安装 skill + 微信补丁自动化 | 保留供审计；设备组合沿用 v0.1.4 |
| v0.1.4 | 微信修复 + 文档更新 | 保留供审计 |
| v0.1.3 / v0.1.2 | 文档与打包更新 | 保留供审计 |
| v0.1.1 | 内核基线 | 172 补丁内核；v0.1.2–v0.1.6 均未改变该内核 |
| v0.1.0 | 已被取代 | 内核缺少唤醒 `0001` 与索引 `0061` 修复，请勿继续使用其内核 |

全屏版已写入机内 NEXT。[三次脱线启动](docs/release-0.1.6.2.md)验证了双版本、单版本及新标题 `iPad OS - v0.1.6.2`。r1 安装脚本的自动化全流程仍待实机验证。v0.1.6 的更新 App 和桥接已搁置。

## 安全模型与信任边界

- **设备所有者自行承担风险**：解锁、降级、改分区、写 p16/p17 都可能导致数据清空、保修失效、TEE/DRM 降级或设备无法启动。仅在本人设备、本人数据备份与明确授权下操作。
- **BL 解锁前置**：解锁/降级/GBL/KernelSU Root 方法参考原项目 `GuangYiDing/OPPO-Pad-Mini-macOS-Release`；本仓库不分发解锁工具、降级 ROM 或厂商固件。
- **内核不是独立刷机包**：必须与匹配的 AppleAuthStore 运行层 addon 与 owner trust 一起使用；未匹配时不要写入 p17。
- **升级只改 NEXT 及匹配菜单。** 保留已有 Stable 文件。不要改 GPT、底层引导、p16 根卷或数据卷头、ColorOS。单版本菜单没有可直接选择的 Stable。
- **只读优先**：先离线校验、备份、dry-run、逐字节/冷读回读；不要用清数据卷作为常规排错手段。
- **运行层含设备秘密**：`kernel-next.macho.gpuaddon` 含 `opd-debugd` token，`trustcache` 为设备专属 owner trust；均由本机生成，绝不公开。
- **文档与 Release 不含**：Apple iPadOS 源码、IPSW/DMG/OS/Cryptex 镜像、XNU/UniXNU 源码树、厂商固件、运行层 addon/trustcache、p16/p17 镜像或备份、`IDENTITY.BIN`、账号数据或完整串口日志。

## 平板更新桥接（v0.1.6）安全提示

> [!WARNING]
> **已决定搁置（自下一版本起）**：该功能仍依赖 Mac 桥接（设备专属更新包构建 + ColorOS 写盘）；单设备更新尚未实现，下个版本不再发布或推荐 OPD 更新。以下为 v0.1.6 的历史安全边界，保留供审计；详见 [docs/tablet-updater.md](docs/tablet-updater.md)。

v0.1.6 新增原生 `OPD 更新` App 与 [`opd_bridge.py`](skills/opd2515-ipados27-install/scripts/opd_bridge.py)（用户流程与验证边界见 [docs/tablet-updater.md](docs/tablet-updater.md)）。它不是零信任远程更新系统，使用前请理解以下边界：

- **仅限受信任家庭局域网 HTTP**：桥接没有 TLS，也没有多用户认证。URL 中 32 字符随机 token（`secrets.token_urlsafe(24)`）与 ECDSA P-256 签名清单能防止随意访问和清单篡改，但**不能防止同网段嗅探 token**。不要把端口映射到公网，不要在公共/不可信 Wi-Fi 使用；跨不可信网络需可信 VPN/WireGuard 隧道或未来 HTTPS。
- **首次连接必须核对指纹（TOFU）**：Mac 终端与 App 都显示 `XXXX-XXXX-XXXX-XXXX` 公钥指纹；首次必须逐字核对后再信任。更换 state 目录、重置身份或 key 变化时 App 会拒绝，需“重置配对”并重新核对；**不要跳过指纹确认**。
- **桥接本地秘密只留本机**：`<state-dir>/bridge/token`（`0600`）、`<state-dir>/bridge/identity/`（P-256 私钥、公钥文件）、`bridge/apply-*.log`、`<state-dir>/backups/`、`state.json` 与 demo 6 文件更新包都不得公开、上传或截图。桥接只提供 `feed.json`、`status`、`ack` 三个 JSON 路由，**不提供**任何静态文件、目录列表、ADT/vroot/addon/trustcache/toml 字节、debugd token、私钥或备份路径。URL 含 token，请勿分享；可用 `--reset-token` 轮换（旧 URL 立即失效）。
- **App 不写 p17、不嵌 token**：`OPD 更新` 只调用 `opd-debugd` 的 `/v1/hwinfo`（只读）与 `/v1/power`（`{"mode":"android"}`，仅在用户确认且桥接返回 `ok=true`、`reboot=true`、`dry_run=false` 时）；不调用 `/v1/exec`、`/v1/fs/write`，不包含 `opd-debugd` token、桥接 token、私钥、ADT 或更新包字节。IPA 为 ad-hoc 签名（4 KiB 页、SHA-256），仅面向当前双系统环境，不适合普通未越狱 iPad。
- **写盘仍由 Mac 的 one-click 引擎完成**：桥接收到合法 ack（绑定当前 `feed_id` 与 `bundle_sha256`、App id `org.unixnu.opdupdate`）并检测到 ColorOS ADB 就绪、设备型号 OPD2515/OP6548L1、root 与电量后，才以固定命令运行 `install --mode next --confirm-write --force-install`；应用互斥锁、重新校验包哈希、备份 p17、6/6 冷读与回读，只写 Next，Stable 不动。`--force-install` 不会绕过 `--confirm-write` 或其它安全门。
- **演练与真实模式分开**：`--no-apply` 下 ack 返回 `dry_run:true`、`reboot:false`，不调用 ADB、不写盘、不重启。真实模式写完 p17 后必须由人在硬件启动菜单选择 `iPadOS 27 → NEXT`；App 不自更新，也不替代 AppSyncProbe。
- **真机 `--no-apply` 演练已通过，但真实写盘整链尚未实机验证**：v0.1.6 的主机测试（230 项）、App 共享自测（143 项）、签名校验、6 文件 demo 包 dry-run 与 `--check` 已验证；真机 `--no-apply` 演练已确认（2026-12-31；未重启、未写 p17）。**真实 ack → 重启 → 自动写盘** 仍需机主在场监督的首次实机验证。在验证前不要把桥接当作无人值守更新手段。
- **token/密钥/state 泄露或异常时**：立即停止桥接；用 `--reset-token` 轮换 URL；必要时更换 `<state-dir>/bridge/identity/` 并让 App“重置配对”；检查 `bridge/apply-*.log` 与 `backups/`，按 [INSTALL_FROM_ZERO.md §7.4](INSTALL_FROM_ZERO.md#74-回滚) 回滚。

## 敏感信息清单（禁止公开）

以下内容不得出现在仓库、Issue、PR、Release、聊天截图或日志附件中：

- 账号/邮箱/手机号/密码/验证码/2FA 种子；Cookie、DSID、会话令牌、`store_guid` 具体值。
- ECID、序列号、设备身份文件（`IDENTITY.BIN` 等）、完整设备地址或可关联到个人的设备标识。
- `opd-debugd` token、运行层 addon/trustcache、p17/p16 镜像与备份、完整串口日志。
- 桥接 URL token、`<state-dir>/bridge/identity/` 私钥与身份文件、`bridge/apply-*.log`、demo 6 文件更新包与 state 目录内容（含 `state.json`、`unique_chip_id`、ADT/vroot/addon/trustcache）。
- 官方 IPSW/OS 镜像、Apple 专有源码或二进制、厂商固件、他人备份或未授权的 IPA。
- 任何私钥、GitHub token、API key 或 `.env` 内容。

> 本文档中的示例哈希、构建号与状态码均为公开可复现的构建/验证信息，不是账号或设备秘密。

## `opd-debugd` 特别说明

- `opd-debugd` 是开发者诊断守护进程，**不是启动、App Store 或日常使用所必需**。
- 它在局域网监听，**无 TLS**；token 位于运行层中。不要暴露到公网、不要做端口转发、不要把 `.token` 发给他人或上传截图。
- 仅在可信局域网、仅安装你有权使用的 IPA；使用完毕可按需关闭或移除相关运行层。公开分享日志前先删除 token、IP、账号与设备标识。
- v0.1.6 的 `OPD 更新` App 只调用 `/v1/hwinfo`（只读）与 `/v1/power`（重启到 ColorOS）；不调用需要 `X-OPD-Token` 的 `/v1/exec`、`/v1/fs/write`。桥接也不通过 HTTP 传输任何更新包字节或 debugd token。

## 报告安全问题

如果你发现以下任一情况，请**优先使用 GitHub 私密漏洞报告**（仓库 `Security` → `Advisories` → `Report a vulnerability`）：

- 运行层/内核/镜像中的设备 secret、token 或账号信息被意外公开；
- 发布包或脚本存在会把设备秘密写入公开位置的行为；
- 安装/写入/回滚流程存在超出文档说明的破坏性风险；
- 运行层默认配置可被局域网/公网滥用的风险；
- 平板更新桥接的 token、P-256 私钥、state 目录或 demo 更新包泄露，或签名校验/TOFU 配对/`--no-apply` 边界被绕过的风险；
- 文档给出绕过官方校验、DRM 或未授权访问的可行步骤。

**公开 Issue 中不要贴任何秘密**。如果私密报告入口不可用，请只发一个不含敏感细节的 Issue，说明需要私下渠道；维护者会再提供方式。请同时写明：

- 受影响的版本/文件/平台；
- 可复现步骤（脱敏）；
- 影响范围（账号、设备、数据、启动能力）；
- 你希望公开的时间或披露限制（如有）。

本仓库为社区维护，无 SLA；会在确认后尽快修复并在 Release/CHANGELOG 中记录（不公开设备秘密）。

## 写入前的安全门禁（摘要）

完整步骤与命令见 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) 与 [AGENT_README.md](AGENT_README.md)：

1. 确认设备所有者授权、电量 ≥ 50%、数据已备份、设备型号与系统版本匹配。
2. BL 解锁、Root、GBL 与 p16 状态满足前置；未完成则停在离线校验。
3. p16 写 GPT 前，F2FS `blocks <= LIMIT_BLOCKS` 必须成立；GPT 先备后主、逐字节回读。
4. p17 只在 ColorOS root ADB 下写入；先完整备份 512 MiB p17；Next 更新用 `atomic_upgrade_p17.py --slot next`，不要用 `--rotate-to-next`。
5. 先用 `inspect-menu --image` 只读核对本机 p17 备份。11 文件单版本、16 文件单版本和标准双版本升级后保持原布局。确认内核与运行层匹配，完整回读并检查 `IDENTITY.BIN`、已有 Stable 文件和其他非目标文件都未变。
6. 只有双版本可在第二层直接选 Stable。单版本请先回 ColorOS，按[回退说明](INSTALL_FROM_ZERO.md#74-回滚)核对本机备份和文件。11 个文件的单版本备份不含 Stable。不要清数据卷试探。
7. 使用平板更新桥接时：先在 Mac 完成 6 文件包构建/校验（不加 `--confirm-write`），运行 `opd_bridge.py --check` 与 `--no-apply` 演练；核对 App 显示的指纹与更新清单；真实写入后手动选 `iPadOS 27 → NEXT`。真实写盘整链尚未实机验证，首次运行按受控维护操作执行。

## 发布与供应链

v0.1.6.3 仅提供设备本地构建所需的公开增量和工具，附参考内核摘要。[下载 r1 附件](README.md#下载与校验)时，请使用带相同修订号的 `.sha256` 核验。勿分发本机构建产物。

- Release 资产由维护者在本机构建，`manifest.json` 与 `SHA256SUMS` 覆盖包内文件；下载后先运行 `python3 tools/verify_release.py`。
- v0.1.6 新增公开 IPA `OPDUpdate-0.1.6.ipa`（343,982 B；SHA-256 `1740a5024999c08c397edbf2bbacaa67689e74766d1a0ba7201b47b720ecb3ff`；CDHash `fe0609a3ce80af95a2d9fc7337b59ccb3e03668c`；ad-hoc 签名、`Page size=4096`、`codesign --verify --strict --deep` 通过；源码见 `tools/ios/OPDUpdate/`），其 SHA-256 记录在 Release 资产 `OPDUpdate-0.1.6.ipa.sha256` 与 `manifest.json`。IPA 不含 token、私钥、ADT 或更新包字节；桥接身份、token、apply 日志与 demo 更新包不随发布。
- 旧版公开的构建机内核包含本地 `/Users/...` 源码路径（用于符号/调试，共 2,449 处）；已抽查不含 token、账号标识或设备身份。若需路径脱敏，请从源码以 `-fdebug-prefix-map`/`-ffile-prefix-map` 重建并重新验证，而不是修改现有二进制。
- 上游参考项目与许可证见 [UPSTREAM.md](UPSTREAM.md)；本项目不重新分发其源码/脚本。
