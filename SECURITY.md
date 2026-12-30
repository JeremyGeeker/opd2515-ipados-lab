# 安全与隐私策略

本项目是非官方社区移植实验，涉及 Bootloader 解锁、内核补丁、设备专属运行层与启动分区写入。请把本页当作**设备安全与信息公开边界**的第一入口。

> 相关文档：[贡献指南](CONTRIBUTING.md) · [Agent 硬性约束](AGENT_README.md#3-硬性约束必须遵守) · [安装指南的安全边界](INSTALL_FROM_ZERO.md#9-故障排查与安全边界) · [已知问题](docs/known-issues.md)

## 支持的版本

| 版本 | 状态 | 说明 |
|---|---|---|
| **v0.1.3**（最新） | 文档与打包更新 | 内核与 v0.1.1 相同；包含完整安装指南、测试与工具 |
| v0.1.2 | 文档更新 | 保留供审计；建议使用 v0.1.3 的完整发布包 |
| v0.1.1 | 内核基线 | 172 补丁内核；v0.1.2/v0.1.3 均未改变该内核 |
| v0.1.0 | 已被取代 | 内核缺少唤醒 `0001` 与索引 `0061` 修复，请勿继续使用其内核 |

设备当前状态与内核版本不同步：维护者设备仍运行 v0.1.0，Next 更新待写入。发布新包不等于设备已完成升级。

## 安全模型与信任边界

- **设备所有者自行承担风险**：解锁、降级、改分区、写 p16/p17 都可能导致数据清空、保修失效、TEE/DRM 降级或设备无法启动。仅在本人设备、本人数据备份与明确授权下操作。
- **BL 解锁前置**：解锁/降级/GBL/KernelSU Root 方法参考原项目 `GuangYiDing/OPPO-Pad-Mini-macOS-Release`；本仓库不分发解锁工具、降级 ROM 或厂商固件。
- **内核不是独立刷机包**：必须与匹配的 AppleAuthStore 运行层 addon 与 owner trust 一起使用；未匹配时不要写入 p17。
- **Stable 槽是回退路径**：不要写 Stable；不要写 GPT/loader/p16 根卷/数据卷头或 ColorOS。
- **只读优先**：先离线校验、备份、dry-run、逐字节/冷读回读；不要用清数据卷作为常规排错手段。
- **运行层含设备秘密**：`kernel-next.macho.gpuaddon` 含 `opd-debugd` token，`trustcache` 为设备专属 owner trust；均由本机生成，绝不公开。
- **文档与 Release 不含**：Apple iPadOS 源码、IPSW/DMG/OS/Cryptex 镜像、XNU/UniXNU 源码树、厂商固件、运行层 addon/trustcache、p16/p17 镜像或备份、`IDENTITY.BIN`、账号数据或完整串口日志。

## 敏感信息清单（禁止公开）

以下内容不得出现在仓库、Issue、PR、Release、聊天截图或日志附件中：

- 账号/邮箱/手机号/密码/验证码/2FA 种子；Cookie、DSID、会话令牌、`store_guid` 具体值。
- ECID、序列号、设备身份文件（`IDENTITY.BIN` 等）、完整设备地址或可关联到个人的设备标识。
- `opd-debugd` token、运行层 addon/trustcache、p17/p16 镜像与备份、完整串口日志。
- 官方 IPSW/OS 镜像、Apple 专有源码或二进制、厂商固件、他人备份或未授权的 IPA。
- 任何私钥、GitHub token、API key 或 `.env` 内容。

> 本文档中的示例哈希、构建号与状态码均为公开可复现的构建/验证信息，不是账号或设备秘密。

## `opd-debugd` 特别说明

- `opd-debugd` 是开发者诊断守护进程，**不是启动、App Store 或日常使用所必需**。
- 它在局域网监听，**无 TLS**；token 位于运行层中。不要暴露到公网、不要做端口转发、不要把 `.token` 发给他人或上传截图。
- 仅在可信局域网、仅安装你有权使用的 IPA；使用完毕可按需关闭或移除相关运行层。公开分享日志前先删除 token、IP、账号与设备标识。

## 报告安全问题

如果你发现以下任一情况，请**优先使用 GitHub 私密漏洞报告**（仓库 `Security` → `Advisories` → `Report a vulnerability`）：

- 运行层/内核/镜像中的设备 secret、token 或账号信息被意外公开；
- 发布包或脚本存在会把设备秘密写入公开位置的行为；
- 安装/写入/回滚流程存在超出文档说明的破坏性风险；
- 运行层默认配置可被局域网/公网滥用的风险；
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
5. 确认内核与运行层 addon/trust 匹配；冷读校验、`IDENTITY.BIN` 未变、Stable 与其他文件未动；必要时整盘回读。
6. 回滚路径：第二层菜单选 Stable，或在 ColorOS 下写回 p17 备份；不要清数据卷试探。

## 发布与供应链

- Release 资产由维护者在本机构建，`manifest.json` 与 `SHA256SUMS` 覆盖包内文件；下载后先运行 `python3 tools/verify_release.py`。
- 构建机内核包含本地 `/Users/...` 源码路径（用于符号/调试，共 2,449 处）；已抽查不含 token、账号标识或设备身份。若需路径脱敏，请从源码以 `-fdebug-prefix-map`/`-ffile-prefix-map` 重建并重新验证，而不是修改现有二进制。
- 上游参考项目与许可证见 [UPSTREAM.md](UPSTREAM.md)；本项目不重新分发其源码/脚本。
