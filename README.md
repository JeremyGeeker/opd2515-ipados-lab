# OPD2515 iPadOS Lab

[![主机回归测试](https://github.com/JeremyGeeker/opd2515-ipados-lab/actions/workflows/check.yml/badge.svg)](https://github.com/JeremyGeeker/opd2515-ipados-lab/actions/workflows/check.yml)
[![最新发布](https://img.shields.io/github/v/release/JeremyGeeker/opd2515-ipados-lab?label=release)](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases)
[![License](https://img.shields.io/badge/license-BSD--2--Clause--Patent-blue)](LICENSE)
![设备](https://img.shields.io/badge/device-OPD2515%20%7C%20iPadOS%2027.0.1%20(24A446)-1f6feb)
[![App Store](https://img.shields.io/badge/App%20Store-working-brightgreen)](docs/store-phase2.md)
[![Honor of Kings](https://img.shields.io/badge/Honor%20of%20Kings-120%20FPS-brightgreen)](docs/store-phase2.md)
[![Agent guide](https://img.shields.io/badge/agent-guide%200.1.6-blue)](AGENT_README.md)
[![One-click skill](https://img.shields.io/badge/oneclick-skill%200.1.6-blue)](docs/oneclick-install.md)
[![OPD 更新](https://img.shields.io/badge/OPD%20Update-0.1.6-blue)](docs/tablet-updater.md)
[![Install 0→1](https://img.shields.io/badge/install-0%E2%86%921-blue)](INSTALL_FROM_ZERO.md)

**OPPO Pad Mini（OPD2515，SM8845P）iPadOS 27 社区移植的增量补丁、主机回归测试与实机记录。**

> **当前快照（2026-12-31 凌晨）**：原生 App Store 登录、获取/购买、下载、安装已打通；王者荣耀实机 **120 FPS**；QQ 音乐完整可用；B 站 HD 3.75.2 / 通用版 9.25.1 正常；**微信 8.0.81 启动闪退已修复**（两条 WeChat `text_fixups` + 重建 ADT，启动到扫码登录页）。维护者设备已运行 **v0.1.1 内核 + 219eddb 运行层 + 微信修复 ADT**（p17 Next `7ec6ac0d…`）；显示唤醒与索引修复已随 v0.1.1 实机启动验证。当前已知问题：[#6 抖音 41.7.0 卡首帧](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/6)、QQ 飞车下载提示设备不兼容、自带 Music 无法正常播放；社区 [#10 AirDrop](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/10) 与 [#11 多账号 FairPlay](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/11) 仍 open。最新发布 **[v0.1.6](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.6)**（**OPD 更新** iPadOS App + Mac 安全桥接；内核二进制与 v0.1.1 相同；维护者设备仅安装 App 做 `--no-apply` 演练、未写入 v0.1.6；**真机 `--no-apply` 演练已通过（未写盘、未重启），真实 ack → 重启 → 自动写盘整链尚未实机验证**）。

> [!WARNING]
> **OPD 更新已决定搁置（自下一版本起）**：v0.1.6 的 OPD 更新仍需要 Mac——在 Mac 上构建设备专属的 6 文件更新包，并由 Mac 桥接在 ColorOS 以 root 写 p17；iPad App 只验签清单并请求重启，不写盘、不接收更新包字节。当前没有可供单设备拉取的签名更新包，也没有 iPadOS 侧签名 OTA 写盘服务，回到 `NEXT` 仍需手动启动菜单选择。机主已决定下个版本搁置 OPD 更新；v0.1.6 的 App、桥接与 13 项资产保留作历史/审计，详见 [docs/tablet-updater.md](docs/tablet-updater.md)。NEXT 更新请继续使用[一键安装 Agent Skill](docs/oneclick-install.md) / [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md)。

## 从这里开始

| 我想…… | 推荐路径 |
|---|---|
| 更新 NEXT（OPD 更新已搁置，需 Mac） | 下个版本不再提供或推荐 OPD 更新；请用[一键安装 Agent Skill](docs/oneclick-install.md) 或 [从 0 到 1 安装指南](INSTALL_FROM_ZERO.md)。v0.1.6 历史设计见 [tablet-updater.md](docs/tablet-updater.md)（勿用于真实更新） |
| 把安装交给 Agent 执行 | [一键安装 Agent Skill](docs/oneclick-install.md) → [SKILL.md](skills/opd2515-ipados27-install/SKILL.md) → [排障参考](skills/opd2515-ipados27-install/references/troubleshooting.md) |
| 安装 / 升级设备（手工或复核） | [v0.1.6 发布包](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.6) → [从 0 到 1 安装指南](INSTALL_FROM_ZERO.md) → [Agent 执行指南](AGENT_README.md) |
| 判断当前状态与证据 | [实机状态](#实机状态) → [文档索引](docs/README.md) → [已知问题](docs/known-issues.md) |
| 复现 / 贡献 / 了解发布流程 | [CHANGELOG](CHANGELOG.md) → [CONTRIBUTING](CONTRIBUTING.md) → [SECURITY](SECURITY.md) |
| 查来源、许可与致谢 | [UPSTREAM](UPSTREAM.md) → [INSTALL §12 参考项目与致谢](INSTALL_FROM_ZERO.md#12-参考项目与致谢) |

## 下载与 Agent 执行包（v0.1.6）

**[v0.1.6 Release](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.6)** · **[OPD 更新 App 与安全桥接](docs/tablet-updater.md)** · **[一键安装 Agent Skill](docs/oneclick-install.md)** · **[从 0 到 1 安装指南](INSTALL_FROM_ZERO.md)** · **[Agent / 维护者执行指南](AGENT_README.md)** · **[内核说明与披露](AGENT_README.md#3-硬性约束必须遵守)**

> **v0.1.6 是平板更新交付：OPD 更新 iPadOS App + Mac 安全桥接**。新增原生 iPadOS App **OPD 更新**（Release 资产 `OPDUpdate-0.1.6.ipa`，bundle `org.unixnu.opdupdate`，版本 0.1.6，源码 [`tools/ios/OPDUpdate/`](tools/ios/OPDUpdate/)；详见 [docs/tablet-updater.md](docs/tablet-updater.md)）、Mac 桥接 [`skills/opd2515-ipados27-install/scripts/opd_bridge.py`](skills/opd2515-ipados27-install/scripts/opd_bridge.py) 与 [docs/tablet-updater.md](docs/tablet-updater.md)。App 只验签 Mac 提供的 ECDSA P-256 清单（首次 TOFU 核对指纹），确认后通知 Mac 并调用 `opd-debugd` `/v1/power` 重启到 ColorOS；**更新包字节始终留在 Mac，App 不写 p17、不嵌 token**。Mac 桥接收到合法 ack 并检测 ColorOS ADB/型号/root/电量后，才调用 one-click 引擎 `install --mode next --confirm-write --force-install`，自动备份 p17、原子写 NEXT、6/6 冷读与回读；支持 `--check`、`--no-apply` 演练与 `--allow-reapply`。**主机已验证**：App 共享逻辑自测 **143 项**、桥接离线测试 **68 项**、IPA 构建/静态检查 **25 项**、`--force-install`/one-click **25 项**，全量主机测试 **230 项通过**；真实 6 文件 demo 包通过上游 `atomic_upgrade_p17.py --slot next --dry-run`（`ok=true`，6 文件）；`opd_bridge.py --check` 与签名 HTTP feed 验证通过。**真机 `--no-apply` 演练已通过（2026-12-31 维护者设备实测）：签名 feed 与 TOFU 指纹一致、hwinfo 显示正常、`/status` 为 `dry_run`、App 显示“演练完成（未写盘、未重启）”，设备未重启、未写 p17。**内核二进制（`02486c97…`，172 补丁，构建号 `a37fbc5a-wakeindex02`）与 6 文件 Next 包仍与 v0.1.5 相同；维护者设备仍运行 v0.1.1 + 219eddb 运行层 + 微信修复 ADT（p17 `7ec6ac0d…`），v0.1.6 未写入 p17（仅安装 App 做 `--no-apply` 演练）。** v0.1.5 的一键安装 skill、微信 `0004` 自动应用与 issue #7 修复全部保持有效。
>
> **v0.1.6 安全与边界**：桥接是**受信任家庭局域网 HTTP**（无 TLS、无多用户认证）；URL token 与 ECDSA 签名不等于传输加密，不要暴露到公网，首次务必逐字核对 `XXXX-XXXX-XXXX-XXXX` 指纹。**真机 `--no-apply` 演练已通过（未写盘、未重启）；真实 ack → 重启 → 自动写盘整链尚未实机验证**；首次真实运行应由机主在场监督并保留 p17 备份与日志。Mac 写入后仍需**手动**长按音量上+电源选择 `iPadOS 27 → NEXT`；App 不自更新、不替代 AppSyncProbe；首次 p16/p17 安装、BL 解锁与 p16 创建（[INSTALL §3.3](INSTALL_FROM_ZERO.md#33-创建-p16-unixnu-分区仅当不存在时高危)）仍人工。详见 [docs/tablet-updater.md](docs/tablet-updater.md) 与 [known-issues · 平板更新](docs/known-issues.md#平板更新与安全桥接v016)。v0.1.1–v0.1.5 保留供审计。

发布附件提供可直接交给其他 Agent 执行的成品包 `opd2515-ipados-lab-0.1.6.tar.gz`（内含 `skills/` 与 `dist/`）、可独立下载交给 Agent 的 `opd2515-ipados27-install-skill-0.1.6.zip`、独立 `OPDUpdate-0.1.6.ipa`，以及独立内核、总览、Agent 指南、安装指南和校验文件。**v0.1.6 共 13 项发布资产**：`README.md`、`AGENT_README.md`、`INSTALL_FROM_ZERO.md`、`kernel-next.macho`、`kernel-next.macho.sha256`、`manifest.json`、`SHA256SUMS`、`opd2515-ipados-lab-0.1.6.tar.gz`、`opd2515-ipados-lab-0.1.6.tar.gz.sha256`、`opd2515-ipados27-install-skill-0.1.6.zip`、`opd2515-ipados27-install-skill-0.1.6.zip.sha256`、`OPDUpdate-0.1.6.ipa`、`OPDUpdate-0.1.6.ipa.sha256`。

- `kernel/kernel-next.macho` — 172 补丁内核（AppleAuthStore + 唤醒修正 + LaunchServices 索引重建；构建号 `a37fbc5a-wakeindex02`，97,271,808 B，SHA-256 `02486c9729ad78137c278e7cfe71fbede8cf7aead54997471995baf3cf5ff5c1`）
- `dist/OPDUpdate-0.1.6.ipa`（Release 独立资产 `OPDUpdate-0.1.6.ipa`）— **OPD 更新** iPadOS App：`org.unixnu.opdupdate`、版本 0.1.6（build 1）、ad-hoc 4 KiB 页签名；源码与构建脚本 [`tools/ios/OPDUpdate/`](tools/ios/OPDUpdate/)；不含 token、私钥、ADT 或更新包字节
- `skills/opd2515-ipados27-install/` — **一键安装 Agent Skill + Mac 安全桥接**：`SKILL.md`、可续跑引擎 `opd2515_oneclick_install.py`、桥接 `opd_bridge.py`、补丁应用器 `apply_lab_patches.py`、运行层辅助 `auth_runtime.py`、安全/排障/首次 p16 参考与 `release.json`；独立附件 `opd2515-ipados27-install-skill-0.1.6.zip` 可单独交给 Agent
- `docs/tablet-updater.md` — v0.1.6 核心说明：四步更新流程、安全模型（TOFU/签名/token/无包字节传输）、安装/使用/排障、AppSyncProbe 与 iPad 内 OTA 的边界、验证表
- `docs/oneclick-install.md` — skill 交付物、使用方式、微信 `0004` 自动应用与 ADT 校验、6 文件 Next 包、issue #7 四类修复、v0.1.6 平板更新流程与仍人工的边界
- `INSTALL_FROM_ZERO.md` — 详细 0→1 安装指南：BL 解锁前置仅参考原项目；解锁后 GBL/Root 核验、p16 分区、SHNGROOT、本地组装 iPadOS 源码/资产、172 补丁内核、AppleAuthStore 运行层、Next 更新、验收与回滚全部直接收录（参考项目与作者致谢见 §12）
- `README.md`（项目总览）、`AGENT_README.md`（Agent 执行指南）、`CHANGELOG.md`、`CONTRIBUTING.md`、`SECURITY.md` 与 `docs/` — 状态、约束、Step 0–7、回滚、变更记录、贡献与安全规范、已知边界与脱敏证据（含 [docs/README.md](docs/README.md) 索引）
- `patches/` 与 `patches/xnu/` — 项目补丁（含微信 0004）、6 个 XNU 增量补丁（0056–0061）与 `KeyStoreProbe-bootargs.diff`
- `tests/` 与全部 `tools/` — 主机回归测试（含一键安装、桥接、IPA 静态检查、补丁应用、运行层辅助与文档检查）、文档检查、离线校验、运行层本地合并与只读检查工具
- `manifest.json`、`SHA256SUMS` — 机器可读清单与包内文件完整性
- `reference/unixnu.toml` — 已验证的启动菜单参考；`.github/` — issue/PR 模板与 CI 配置；`UPSTREAM.md`、`upstreams.json`、`LICENSE` — 来源与许可

解压后先运行（全部离线；`check_wake.py --fetch` 可选且需要网络）：

```sh
python3 tools/verify_release.py
python3 -B -m unittest discover -s tests -v
python3 tools/check_docs.py
```

> [!WARNING]
> **内核不能单独刷入。** 完整的 Next 槽还需要匹配的 AppleAuthStore 运行层 addon 与 owner trust；它们包含设备专属 `opd-debugd` token，**未包含在本发布中**，可按 [0→1 指南 §6](INSTALL_FROM_ZERO.md) 在本地构建或合并。没有匹配运行层时只做离线校验与阅读，不要写入 p17。发布包同样不包含 iPadOS 源码/IPSW/镜像、p17 镜像/备份、设备身份文件、账号数据或完整串口日志。
>
> **跨机不能复用预编译内核与 vroot。** 发布内核绑定构建机的 `unique_chip_id` 与卷 UUID，ADT/vroot 也随本机构建生成；v0.1.5 的 [一键安装 skill](docs/oneclick-install.md) 始终在目标机器本地重编内核、ADT 与 vroot，并以 6 文件 `esp-update` 做 6/6 冷读（issue #7）。其他设备请勿直接刷入发布包内的 `kernel/kernel-next.macho`。
>
> **OPD 更新 App 不是 iPad 内写盘工具。** 它只验签清单、调用 `opd-debugd` 的 `/v1/hwinfo` 与 `/v1/power`，**从不写 p17**，也收不到更新包字节；更新包始终留在 Mac，由 one-click 引擎在收到合法 ack 并核对 ColorOS 设备/root/电量后写入。桥接只用于**受信任家庭局域网 HTTP**（无 TLS）；URL 含 bearer token，请勿分享或暴露到公网，首次连接必须核对公钥指纹。**真实写盘整链尚未实机验证**；先 `--no-apply` 演练；写入后必须**手动**在启动菜单选 `iPadOS 27 → NEXT`；App 不自更新，也不替代 AppSyncProbe。

> **从 0 到 1**：**BL 解锁本身**参考原项目 [GuangYiDing/OPPO-Pad-Mini-macOS-Release](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/blob/a37fbc5ac46bce28b51e70884ec14977ab74fd40/docs/UNLOCK_AND_ROOT_GUIDE.md)；**解锁后的 GBL/Root 核验、p16 分区、SHNGROOT、构建、p17、运行层与 Next 更新已直接写入 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) §3.2–§8**。iPadOS 27 源码、IPSW、固件与运行层必须在本地组装，不随发布；参考项目与作者致谢见该指南 §12。v0.1.5 的 [一键安装 skill](docs/oneclick-install.md) 自动执行解锁后的构建与 Next 写入，但 **BL 解锁与 p16 分区创建（§3.3）仍须人工**；p16 缺失时 skill 会在 `prepare` 干净停止，建好后可续跑。

> **发布包命名**：从 v0.1.3 起，包内文件名与仓库一致（`README.md` 为项目总览，`AGENT_README.md` 为 Agent 执行指南）；独立附件 `README-AGENT.md` 退役，改用 `AGENT_README.md`。

> **v0.1.5 包变化（历史）**：新增 `skills/` 与 `docs/oneclick-install.md`，Next 更新包由 5 文件扩展为 6 文件（新增从本次 payload 提取的 `kernel-next.macho.vroot`）；v0.1.4 及更早的 5 文件记录保留在 [CHANGELOG](CHANGELOG.md) 与 [微信修复记录](docs/wechat-8.0.81.md)。

> **v0.1.6 包变化**：新增公开 IPA `OPDUpdate-0.1.6.ipa`、源码 `tools/ios/OPDUpdate/`、桥接 `skills/opd2515-ipados27-install/scripts/opd_bridge.py` 与 `docs/tablet-updater.md`，发布资产由 11 项增至 **13 项**；v0.1.5 的一键 skill、微信 `0004` 自动应用、6 文件 `esp-update` 与内核二进制保持不变。

## 实机状态

| 能力 | 状态 | 证据 / 说明 |
|---|---|---|
| App Store 登录、购买、下载、安装 | ✅ 已实测 | Apple ID 登录与双重认证、免费应用获取/下载/安装；默认 `guid` 模式；[Phase 2 实测](docs/store-phase2.md) |
| p17 Next 槽持久启动 | ✅ 已写入并实机验证 | v0.1.1 内核 `a37fbc5a-wakeindex02`（172 补丁）+ 219eddb 运行层 + 微信修复 ADT（p17 `7ec6ac0d…`）；重启后登录会话、已安装应用与微信修复保留；[p17 持久化记录](docs/p17-persist.md) · [微信修复](docs/wechat-8.0.81.md) |
| 王者荣耀 `com.tencent.smoba` | ✅ 120 FPS | 安装成功；机主实测 120 帧流畅运行；进程运行中，无 smoba 崩溃报告 |
| QQ 音乐 `com.tencent.QQMusic` | ✅ 完整可用 | 购买 → 下载 → 安装 → 打开/播放正常（MacAppStore 明文 IPA 路径，`guid,dt,ua` 模式） |
| QQ / 英雄联盟手游 | ✅ 运行未发现异常 | 机主确认；未单独采集日志 |
| 抖音 `com.ss.iphone.ugc.Aweme` | ⚠️ 卡首帧 | 41.7.0；有声音、首帧可见但画面停住；[issue #6](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/6) |
| 微信 `com.tencent.xin` | ✅ 启动闪退已修复 | 8.0.81；两条 WeChat `text_fixups` + 重建 ADT 后启动到扫码登录页，无新崩溃；机主确认修复成功；[issue #4](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/4) · [修复记录](docs/wechat-8.0.81.md) |
| 哔哩哔哩 `tv.danmaku.bilianime` / HD | ✅ 视频播放正常 | HD 3.75.2 与通用版 9.25.1 使用 renderer=0 补丁包，冷启动与播放正常；[issue #5](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/5)（已关闭） |
| QQ 飞车 / 自带 Music | ⚠️ 已知问题 | QQ 飞车下载提示“设备不兼容”；自带 Music 无法正常播放；待复现/定位 |
| 锁屏唤醒 OLED | ✅ 已修复并实机验证 | wakeroll02 三次启动通过；v0.1.1 内核已在本机 NEXT 实机启动验证；[验证记录](docs/wakeroll02-verification.md) · [补丁 0001](patches/0001-display-wake.patch) |
| 重启后主屏应用索引 | ✅ 已修复并三轮验证 | 三次启动均 8 应用/16 项文件通过、索引备份成功；v0.1.1 内核已重新包含 XNU 0061 并实机启动；根因仍在追踪，[诊断与修复](docs/app-index.md) |
| 相机数码变焦 | ⏳ 待实现 | [当前问题与验收方法](docs/known-issues.md#相机与变焦) |

> 上述应用均为正常授权的免费应用；账号、密码、验证码、令牌、设备身份与完整串口日志不会写入仓库。  
> 2026-12-30 已将 p17 Next 升级到 v0.1.1 内核 + 219eddb 运行层 + 微信修复 ADT，并完成重启验收；Stable 保持原版回退。微信修复只改 ADT 中的 `text_fixups`（内核/运行层字节不变）。重启后新下载/安装与长期多轮重启稳定性待补测。**v0.1.6 未写入维护者设备 p17**（仅安装 App 做 `--no-apply` 演练），设备组合与 p17 哈希保持不变。

> **一键安装 Agent Skill（v0.1.5 起，v0.1.6 保持）**：主机侧测试、补丁应用、微信规则校验与发布包校验通过；**尚未**在第二台干净设备 + 新 IPSW 上完成端到端硬件验证（底层构建命令来自已验证的 v0.1.1/v0.1.4 流程，微信 ADT 已实机验证）。BL 解锁与 p16 创建仍人工，首次启动需人在场；首次真实运行应作为受控维护操作，保留 p17 备份与日志。详见 [docs/oneclick-install.md](docs/oneclick-install.md)、[issue #7 已知问题](docs/known-issues.md#外部设备安装问题issue-7v015-已修复) 与 [SKILL.md](skills/opd2515-ipados27-install/SKILL.md)。

### 平板更新（v0.1.6，可选）

> **状态：已搁置（自下一版本起）。** 以下 v0.1.6 主机/真机演练记录保留作历史；该功能依赖 Mac，不再作为可用或推荐路径。

| 能力 | 状态 | 证据 / 说明 |
|---|---|---|
| Mac 安全桥接 `opd_bridge.py` | ✅ 主机离线测试 **68 项** + 真实 6 文件 demo 包与签名 feed 验证通过；**真实写盘链未实机验证** | 签名 feed、token/App/feed/bundle 校验、重复 ack、演练/已应用/重建包、包篡改、工作线程状态机与响应脱敏；真实 6 文件 demo 包通过上游 `atomic_upgrade_p17.py --slot next --dry-run`（`ok=true`，6 文件）；`opd_bridge.py --check` 与签名 HTTP feed 验证通过 |
| OPD 更新 iPadOS App（`OPDUpdate-0.1.6.ipa`） | ✅ 主机自测 **143 项** + IPA 构建/静态检查 **25 项** + **真机 `--no-apply` 演练通过**（2026-12-31 维护者设备实测；未写盘/未重启） | P-256 原始 65 字节公钥/DER 验签、篡改被拒、TOFU 与重启门禁；IPA ad-hoc 4 KiB 页签名（343,982 B，SHA-256 `1740a502…`，CDHash `fe0609a3…`）；**不写 p17、不嵌 token、不收更新包字节**；演练中签名 feed/TOFU 指纹（`F593-F565-C11F-0583`）一致、hwinfo 正常、`/status` 为 `dry_run`、设备未重启未写盘；[验证表](docs/tablet-updater.md#验证与边界) |
| 真实 ack → 重启 → 自动写盘 | ⏳ **未实机验证** | 需要一次机主在场、受监督的真实写入/重启；`--no-apply` 演练已通过；首次真实运行按受控维护操作保留 p17 备份与日志 |
| 维护者设备 | 未写入 v0.1.6（仅安装 App 做 `--no-apply` 演练） | 仍运行 v0.1.1 内核 + 219eddb 运行层 + 微信修复 ADT（p17 `7ec6ac0d…`）；组合与 p17 哈希不变 |

> **安全与边界**：桥接只用于**受信任家庭局域网 HTTP**（无 TLS）；URL token 与 ECDSA 签名不能防止同网段嗅探，请勿暴露端口到公网或分享含 token 的 URL；首次连接必须逐字核对 `XXXX-XXXX-XXXX-XXXX` 指纹。更新包始终留在 Mac，App 只调用 `/v1/hwinfo` 与 `/v1/power`；Mac 写入后必须**手动**在启动菜单选 `iPadOS 27 → NEXT`；App 不自更新、不替代 AppSyncProbe；首次 p16/p17 安装仍按 skill/INSTALL 人工流程。详见 [docs/tablet-updater.md](docs/tablet-updater.md) 与 [SECURITY.md](SECURITY.md#平板更新桥接v016安全提示)。

### 应用兼容问题（当前状态）

| Issue | 现象 | 已确认原因 / 证据 |
|---|---|---|
| [#4 微信启动崩溃](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/4) | ✅ 已修复并关闭 | 16 KiB 回调跳板模板与 4 KiB 页布局不兼容；两条 WeChat `text_fixups` 后启动到登录页、无新崩溃；[修复记录](docs/wechat-8.0.81.md) |
| [#5 哔哩哔哩视频无法播放](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/5) | ✅ 已解决并关闭 | renderer=0（AVSampleBufferDisplayLayer/系统合成）补丁包使 HD 3.75.2 与通用版 9.25.1 正常播放 |
| [#6 抖音只有声音没有画面](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/6) | ⚠️ 仍 open：有声音、首帧可见但停在首帧 | 受控 spindump：首帧后 TTVideoEngine 未再向 Metal 前端提交新帧；`render-pipeline-label` 实验无效并已回滚 |

完整日志证据与验收项见 [known-issues.md · 应用兼容问题](docs/known-issues.md#应用兼容问题2026-12-30最新状态) 与各 issue。

社区 issue [#10 AirDrop](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/10) 与 [#11 多账号 FairPlay](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/11) 仍 open，本版未处理，详见各 issue。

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
| [文档索引与阅读路径](docs/README.md) | 当前状态快照、按身份阅读路径、全部文档的性质与“是否代表最新结论”、文档约定 |
| [iPad 端 OPD 更新 App 与 Mac 安全桥接](docs/tablet-updater.md) | v0.1.6 新增：四步更新流程、安全模型（签名清单/TOFU/token/无包字节传输）、安装/使用/排障、AppSyncProbe 关系、验证表与边界 |
| [一键安装 Agent Skill](docs/oneclick-install.md) | skill 交付物、使用方式、微信 `0004` 自动应用与 ADT 校验、6 文件 Next 包、issue #7 四类修复、v0.1.6 平板更新流程与仍人工的边界；主入口 [`SKILL.md`](skills/opd2515-ipados27-install/SKILL.md) |
| [从 0 到 1 安装指南](INSTALL_FROM_ZERO.md) | 完整安装流程：BL 解锁前置仅参考原项目；解锁后 GBL/Root 核验、p16 分区、SHNGROOT、本地组装 iPadOS 源码/资产、172 补丁内核、AppleAuthStore 运行层、Next 更新、验收与回滚直接收录；§12 参考项目与致谢 |
| [Agent / 维护者执行指南](AGENT_README.md) | v0.1.6 成品包说明、skill 与桥接快速入口、校验值、硬性约束、Step 0–8 执行流程、回滚与交接清单 |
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

- **2026-12-31** — 发布 **[v0.1.6](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.6)**（OPD 更新 iPadOS App + Mac 安全桥接，13 项发布资产）：新增 `OPDUpdate-0.1.6.ipa`（`org.unixnu.opdupdate`；343,982 B；SHA-256 `1740a502…`；CDHash `fe0609a3…`；源码 [`tools/ios/OPDUpdate/`](tools/ios/OPDUpdate/)）、`skills/opd2515-ipados27-install/scripts/opd_bridge.py` 与 [docs/tablet-updater.md](docs/tablet-updater.md)；one-click 引擎新增仅桥接使用的 `--force-install` 重放开关。**主机验证**：App 共享逻辑自测 143 项、桥接离线测试 68 项、IPA 构建/静态检查 25 项、`--force-install`/one-click 25 项，全量主机测试 230 项通过；真实 6 文件 demo 包通过上游 `atomic_upgrade_p17.py --slot next --dry-run`（`ok=true`，6 文件）；`opd_bridge.py --check` 与签名 HTTP feed 验证通过。**真机 `--no-apply` 演练通过**（2026-12-31 维护者设备实测）：签名 feed 与 TOFU 指纹一致、hwinfo 显示正常、`/status` 为 `dry_run`、App 显示“演练完成（未写盘、未重启）”，设备未重启、未写 p17。**边界**：受信任家庭局域网 HTTP（无 TLS）；**真实 ack → 重启 → 自动写盘整链未实机验证**；写入后需手动选 `iPadOS 27 → NEXT`；App 不自更新；维护者设备未写入 v0.1.6（仅安装 App 做 `--no-apply` 演练），内核/运行层/ADT/6 文件 Next 包均不变。
- **2026-12-30** — 发布 **[v0.1.5](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.5)**（一键安装 Agent Skill + 微信补丁自动化 + 外部设备复测修复）：新增 [`skills/opd2515-ipados27-install/`](skills/opd2515-ipados27-install/SKILL.md) 与独立 skill zip、[docs/oneclick-install.md](docs/oneclick-install.md)、[patches/0004](patches/0004-wechat-8.0.81-text-fixups.patch)；skill 每次构建自动应用并校验两条 WeChat `text_fixups`（ADT 缺失即中止），始终本地重编内核/ADT/vroot，Next 包改为 6 文件（含本次 vroot）。修复 issue #7 的四类外部设备问题：全新 Data 的首次启动顺序（0061 标记前置保留、内核逻辑未改）、跨机 kernel/UUID/vroot、`daemons` 目录顺序、干净 base addon 缺 `xpc/launchd.plist(.sig)`（含跨工具链 CDHash 记录与可选 `--strict-cdhashes`）。BL 解锁与 p16 创建仍人工；skill 尚未在第二台干净设备 + 新 IPSW 上完成端到端硬件验证；维护者设备未写入 v0.1.5，内核/运行层/ADT 组合不变。
- **2026-12-30** — 发布 **[v0.1.4](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.4)**（微信修复 + 文档更新）：新增 [微信 8.0.81 启动崩溃修复](docs/wechat-8.0.81.md) 记录与两条 `WeChat` `text_fixups`；维护者设备已升级 v0.1.1 + 219eddb + 微信修复 ADT；B 站与微信问题已解决关闭，已知问题更新为抖音卡首帧、QQ 飞车下载不兼容、自带 Music 无法播放。内核二进制仍与 v0.1.1 相同。
- **2026-12-30** — 发布 **[v0.1.3](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.3)**（文档与打包更新）：发布包改为镜像公开仓库结构，首次包含 `tests/`、全部 `tools/`、`docs/README.md`、CHANGELOG/CONTRIBUTING/SECURITY 与 GitHub 模板；新增 `tools/check_docs.py`、`tests/test_docs.py` 并接入 CI；README 英文概览修正应用状态、新增“从这里开始”导航；独立指南附件改用仓库同名 `AGENT_README.md`。内核、ADT、运行层哈希与设备状态均与 v0.1.1 相同。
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
python3 tools/check_docs.py
python3 tools/check_wake.py --fetch
```

第一条运行全部主机回归测试（含一键安装、v0.1.6 桥接与 IPA 静态检查、补丁应用、运行层辅助与文档链接/版本同步检查）；第二条校验文档相对链接、锚点、代码围栏、敏感信息模式与版本同步，不需要网络；第三条从 GitHub 读取固定版本的公开文件，核验摘要后在临时目录编译驱动回调，需要网络。商店服务离线检查见 [商店移植评估](docs/store-port.md#复现服务保留检查)。macOS 上还可运行 `python3 tools/ios/OPDUpdate/run_crypto_selftest.py` 复核 App 共享的签名/清单/TOFU/电量门禁逻辑（需要 Xcode clang 与 `openssl`；非随包组件）。

## 仓库内容

- `docs/` — 实机记录、验收方法、脱敏证据与发布说明（含 [一键安装 Agent Skill 说明](docs/oneclick-install.md) 与 [平板更新说明](docs/tablet-updater.md)）
- `docs/README.md` — 文档索引、当前状态快照、阅读路径与文档约定
- `tools/ios/OPDUpdate/` — **OPD 更新** iPadOS App 源码（Objective-C/UIKit）与 `build_ipa.py`；产物 `dist/OPDUpdate-0.1.6.ipa`
- `skills/opd2515-ipados27-install/` — 一键安装 Agent Skill + Mac 安全桥接：`SKILL.md`、可续跑引擎、`opd_bridge.py`、补丁应用器、运行层构建辅助、安全/排障参考与 `release.json`；详见 [SKILL.md](skills/opd2515-ipados27-install/SKILL.md)
- `patches/` — 增量补丁（显示唤醒、商店种子父目录、AppleAuthStore GUID 对齐、微信 8.0.81 `text_fixups` 0004）；`patches/xnu/` 收录 6 个 XNU 增量补丁、`KeyStoreProbe-bootargs.diff` 与说明
- `tests/`、`tools/` — 主机回归测试（含一键安装、桥接、IPA 静态检查、补丁应用、运行层辅助与文档检查）、只读检查工具、发布包离线校验器 `verify_release.py` 与本地运行层合并工具 `build_auth_runtime.py`
- `AGENT_README.md` — 面向其他 Agent 与维护者的 v0.1.6 执行指南（发布包内同名；`README.md` 为项目总览），含 skill 与桥接快速入口
- `INSTALL_FROM_ZERO.md` — 详细 0→1 安装指南
- `CHANGELOG.md`、`CONTRIBUTING.md`、`SECURITY.md`、`.github/` — 版本历史、贡献规范、安全与隐私策略、issue/PR 模板与 CI
- `UPSTREAM.md`、`upstreams.json`、`LICENSE` — 构建来源、提交号与许可

## 参与和发布范围

- 反馈请注明机型、构建号、启动方式、复现步骤和结果；日志只贴与现象有关的脱敏摘要，避免上传账号、密码、验证码、序列号、设备身份文件或完整串口记录。Issue 模板见 [`.github/ISSUE_TEMPLATE/`](.github/ISSUE_TEMPLATE/)，提交流程与证据标准见 [CONTRIBUTING.md](CONTRIBUTING.md)，隐私/安全边界见 [SECURITY.md](SECURITY.md)。
- 提交补丁时请附上可复现的失败用例，并分开记录主机测试、编译和实机验收。主机测试通过只能说明对应代码路径符合预期。
- 仓库本体与 Release 成品包只包含公开源码差异、一键安装 skill、OPD 更新 App 源码与 IPA、Mac 安全桥接、测试、诊断文档、工具与已验证内核二进制；Release 另提供镜像仓库结构的 tar.gz、独立 skill zip、IPA 与内核等独立附件。发布范围不包含 Apple iPadOS 源码/IPSW/OS 镜像、可刷写完整系统、运行层 addon/trust、ADT、vroot、p17 镜像或备份、厂商固件、他人备份、设备身份与 token；v0.1.5 skill 生成的 ADT、运行层与 vroot 只留在本机，v0.1.6 桥接的 token、P-256 私钥、apply 日志、demo 更新包与 state 目录也不随发布。涉及 iPadOS 源码/Apple 资产的部分必须按 [0→1 指南](INSTALL_FROM_ZERO.md) 在本地组装（参考项目脚本，见该指南 §12 致谢），或交给 skill 在本地执行。内核产物披露见 [Agent 执行指南](AGENT_README.md#3-硬性约束必须遵守)。

<details>
<summary><strong>English overview</strong></summary>

Community bring-up of iPadOS 27.0.1 (24A446) on the OPPO Pad Mini (OPD2515, SM8845P).

**Current snapshot (2026-12-31 early morning).** Native App Store sign-in, free-app purchase, download and installation work; Honor of Kings runs at 120 FPS; QQ Music works end to end; Bilibili HD 3.75.2 and universal 9.25.1 play video with the renderer=0 patched IPAs; **WeChat 8.0.81 no longer crashes at launch** after two WeChat `text_fixups` and an ADT rebuild (reaches the QR login screen). The maintainer tablet runs v0.1.1 (172-patch kernel, build `a37fbc5a-wakeindex02`, SHA-256 `02486c97…`) + the 219eddb runtime + the WeChat-fix ADT (p17 Next `7ec6ac0d…`); Stable remains the fallback. **v0.1.6 was not written to the maintainer device** (the app was installed only for the `--no-apply` rehearsal); that dry-run passed without reboot or p17 write, while the real ack → reboot → auto-write chain is not yet hardware-verified. Display wake (`0001`) and LaunchServices index rebuild (`0061`) are merged into that kernel and were verified on the maintainer device.

**Known issues.** [#6 Douyin 41.7.0](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/6) shows audio and the first video frame but freezes on that frame (TTVideoEngine stops submitting new frames after the first frame; the `render-pipeline-label` experiment was reverted). QQ Speed cannot download (“device incompatible”) and the built-in Music app does not play properly. Community issues [#10 AirDrop](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/10) and [#11 multi-account FairPlay](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/11) remain open. [#4 WeChat launch crash](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/4) and [#5 Bilibili playback](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/5) are fixed and closed; see [docs/wechat-8.0.81.md](docs/wechat-8.0.81.md).

**Releases.** **v0.1.6** is the tablet-update release: it adds the native **OPD 更新** iPadOS app (`OPDUpdate-0.1.6.ipa`, bundle `org.unixnu.opdupdate`, version 0.1.6, source in `tools/ios/OPDUpdate/`), the Mac bridge `skills/opd2515-ipados27-install/scripts/opd_bridge.py`, and [docs/tablet-updater.md](docs/tablet-updater.md). The app only verifies an ECDSA P-256 signed manifest (TOFU fingerprint on first contact), asks the user to confirm, and calls `opd-debugd` `/v1/power` to reboot to ColorOS; it never writes p17 and never receives the update-bundle bytes. The Mac bridge keeps the six-file bundle local, waits for ColorOS ADB/model/root/battery, then replays the audited one-click engine with `install --mode next --confirm-write --force-install` (p17 backup, atomic Next write, 6/6 cold read, full readback; Stable untouched). `--check`, `--no-apply` and `--allow-reapply` are supported. **Host-verified:** 143 app shared-logic checks, 68 bridge tests, 25 IPA build/static tests, 25 `--force-install`/one-click tests and 230 host tests in total; a real six-file demo package passed upstream `atomic_upgrade_p17.py --slot next --dry-run` (`ok=true`, 6 files); `opd_bridge.py --check` and the signed HTTP feed verified. **On-device `--no-apply` rehearsal passed on 2026-12-31** (signed feed and TOFU fingerprint matched, hwinfo shown, `/status` reached `dry_run`, app showed the dry-run-complete state; no reboot, no ADB/installer call, no p17 write). The kernel binary, the six-file Next bundle and the maintainer-device p17 are unchanged. **v0.1.5** was the one-click skill, WeChat-patch automation and issue #7 external-device fix release; **v0.1.4** recorded the WeChat fix; **v0.1.3** was a documentation refresh; **v0.1.2** made the 0→1 guide direct; **v0.1.1** restored the wake/index fixes lost in v0.1.0.

**Boundaries.** **Bootloader unlock and p16 `unixnu` partition creation remain manual**, and the skill stops cleanly when p16 is missing; users must supply the official iPadOS 27.0.1 (24A446) IPSW, and the first boot needs a person present. **The on-device `--no-apply` rehearsal passed, but the v0.1.6 real tablet-update chain (app ack → reboot to ColorOS → automatic host write → manual boot to iPadOS NEXT) has NOT been hardware-verified.** The bridge is plain **trusted-LAN HTTP** (no TLS, no multi-user auth): the bearer URL token and signed manifest are not transport encryption — do not expose the port to the internet, do not share the token URL, and compare the `XXXX-XXXX-XXXX-XXXX` fingerprint on first contact. The update bundle never crosses the LAN; the app never writes p17; after the host write a person must hold Vol-Up+Power and choose `iPadOS 27 → NEXT`. The app is not self-updating, does not replace AppSyncProbe, and cannot do first-time p16/p17 installation. **v0.1.5 has not yet been end-to-end hardware-verified on a second clean device with a fresh IPSW**; the underlying build/upgrade commands come from the verified v0.1.1/v0.1.4 flow and the WeChat ADT fix was verified on hardware. The kernel is **not standalone**: the matching device-specific runtime addon and owner trust are intentionally excluded because they contain the `opd-debugd` token; build or merge them locally as described in the guide. **iPadOS source, IPSW/OS images, vendor firmware and runtime binaries are not included and must be assembled locally.** The maintainer device is on v0.1.1 + the 219eddb runtime + the WeChat-fix ADT; its p17 (`7ec6ac0d…`) and ADT (`82df2c4c…`) hashes are device-specific and not portable. No device images, credentials, tokens, ADT/runtime/vroot artifacts, bridge tokens/private keys/apply logs, p17 backups or complete serial logs are published. The kernel binary embeds local build-machine source paths (`/Users/...`, 2,449 occurrences); no token, account identifier or device identity was found in it. Start with the [documentation index](docs/README.md) for Chinese reading paths; key entry points and [AGENT_README.md](AGENT_README.md) include English summaries.

</details>

[BSD-2-Clause-Patent](LICENSE) · [上游与许可范围](UPSTREAM.md#许可范围)
