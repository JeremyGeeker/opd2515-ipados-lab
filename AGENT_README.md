# OPD2515 iPadOS Lab v0.1.6（一键安装 Skill + OPD 更新 App + Mac 安全桥接） — Agent / 维护者执行指南

> 面向其他 AI Agent 与维护者的执行文档。  
> 版本：**0.1.6**（2026-12-31；OPD 更新 iPadOS App + Mac 安全桥接；内核二进制仍为 v0.1.1 的 172 补丁版本，v0.1.5 的一键安装 skill、微信 `0004` 自动化与 issue #7 修复保持不变） · 目标设备：**OPPO Pad Mini（OPD2515，SM8845P）** · 系统：**iPadOS 27.0.1（24A446）**

本包交付：**已验证内核、一键安装 Agent Skill（`skills/opd2515-ipados27-install/`）、OPD 更新 iPadOS App（`dist/OPDUpdate-0.1.6.ipa`）、Mac 安全桥接（`skills/opd2515-ipados27-install/scripts/opd_bridge.py`）、从 0 到 1 安装指南、项目总览、完整文档、源码补丁、主机测试、全部公开工具、本地运行层合并工具与离线校验工具**。用于在 OPD2515 双系统环境中校验、复现或继续推进 AppleAuthStore 与商店修复。**BL 解锁本身仅参考原项目；BL 解锁后的 GBL/Root 核验、p16 创建、SHNGROOT、构建、p17、运行层与 Next 更新全部直接写在 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) 中**（参考项目与作者致谢见该指南 §12）。推荐直接把 [一键安装 Agent Skill](docs/oneclick-install.md)（主入口 [`SKILL.md`](skills/opd2515-ipados27-install/SKILL.md)）交给 Agent 执行宿主侧构建与 Next 写入；**BL 解锁与 p16 分区创建仍须人工**，skill 在 p16 缺失时干净停止。已有 p17 的设备可选用 v0.1.6 的 [OPD 更新 App + Mac 桥接](docs/tablet-updater.md) 在 iPad 上确认更新（**真实写盘整链尚未实机验证**，先 `--no-apply` 演练）。

> **v0.1.6 是平板更新交付：OPD 更新 iPadOS App + Mac 安全桥接**：新增公开 IPA `OPDUpdate-0.1.6.ipa`（bundle `org.unixnu.opdupdate`，显示名 `OPD 更新`，版本 0.1.6 build 1；源码 [`tools/ios/OPDUpdate/`](tools/ios/OPDUpdate/)）、Mac 桥接 [`opd_bridge.py`](skills/opd2515-ipados27-install/scripts/opd_bridge.py) 与 [docs/tablet-updater.md](docs/tablet-updater.md)。App 验证 Mac 的 ECDSA P-256 签名清单（首次 TOFU 核对 `XXXX-XXXX-XXXX-XXXX` 指纹），确认后调用 `opd-debugd` `/v1/power` 重启到 ColorOS；**App 不写 p17、不嵌 token、不接收更新包字节**。Mac 桥接收到合法 ack 并核对 ColorOS ADB/型号/root/电量后，以固定命令 `install --mode next --confirm-write --force-install` 重放 one-click 引擎：备份 p17 → 原子写 NEXT → 6/6 冷读 → 全盘回读；`--check`、`--no-apply`、`--allow-reapply` 可用。**主机已验证**：App 共享逻辑自测 **143 项**、桥接离线测试 **68 项**、IPA 构建/静态检查 **25 项**、`--force-install`/one-click **25 项**，全量主机测试 **230 项通过**；真实 6 文件 demo 包通过上游 `atomic_upgrade_p17.py --slot next --dry-run`（`ok=true`，6 文件）；`opd_bridge.py --check` 与签名 HTTP feed 验证通过。**真机 `--no-apply` 演练已通过（2026-12-31 维护者设备实测）：签名 feed 与 TOFU 指纹一致、hwinfo 显示正常、`/status` 为 `dry_run`、App 显示“演练完成（未写盘、未重启）”，设备未重启、未写 p17。**内核二进制（`02486c97…`）与 6 文件 Next 包仍与 v0.1.5 相同；维护者设备仍运行 v0.1.1 内核 + 219eddb 运行层 + 微信修复 ADT（p17 `7ec6ac0d…`），v0.1.6 未写入 p17（仅安装 App 做 `--no-apply` 演练）。** **边界**：桥接是受信任家庭局域网 HTTP（无 TLS）；**真机 `--no-apply` 演练已通过（未写盘、未重启），真实 ack → 重启 → 自动写盘整链尚未实机验证**；Mac 写入后需手动选 `iPadOS 27 → NEXT`；App 不自更新、不替代 AppSyncProbe；BL 解锁与 p16 创建仍人工。v0.1.5 是一键安装 Agent Skill + 微信补丁自动化 + 外部设备修复（见 [CHANGELOG](CHANGELOG.md)），其安装说明继续有效；v0.1.1–v0.1.4 保留供审计。

> [!WARNING]
> **OPD 更新已决定搁置（自下一版本起）**：v0.1.6 的 OPD 更新仍需要 Mac（构建**设备专属** 6 文件包 + Mac 桥接在 ColorOS 写 p17）；iPad App 只验签清单并请求重启，不写盘、不接收更新包字节。当前没有可供单设备拉取的签名更新包与 iPadOS 签名 OTA 写盘服务，回到 `NEXT` 仍需手动选槽。下个版本不再发布或推荐 OPD 更新；v0.1.6 的 App、桥接与资产保留作历史（详见 [docs/tablet-updater.md](docs/tablet-updater.md)）。NEXT 更新请继续使用 [一键安装 Agent Skill](docs/oneclick-install.md) / [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md)。

> [!WARNING]
> **内核不能单独刷入。** 它要求 Next 槽同时存在匹配的 AppleAuthStore 运行层 addon 与 owner trust。二者包含设备专属 `opd-debugd` token，**不包含在本发布中**。没有匹配运行层时只能做离线校验和阅读，**不要写入 p17**。

> [!IMPORTANT]
> **v0.1.1 重要修正**：v0.1.0 内核（`07d7eb09…`，构建号 `a37fbc5a-8c066d76`）在 AppleAuthStore Phase 0 重建时**丢失了显示唤醒补丁（0001）与 LaunchServices 索引重建补丁**。v0.1.1 内核（`02486c97…`，构建号 `a37fbc5a-wakeindex02`，172 补丁）已重新合并这两项修复与 AppleAuthStore 补丁，并已在维护者设备的 NEXT 槽实机启动验证（2026-12-30）。v0.1.2/v0.1.3 未改变内核二进制；v0.1.4 的微信修复只改 ADT `text_fixups`；v0.1.5 改由 skill 通过 `0004` 自动写入并校验 ADT；v0.1.6 新增平板更新 App/桥接但不改内核或 p17 写入路径，内核二进制仍与 v0.1.1 相同。原因与验证见 [wakeroll02 实机验证](docs/wakeroll02-verification.md) 与 [微信修复记录](docs/wechat-8.0.81.md)。

---

## 0. 当前状态（2026-12-31）

| 项目 | 状态 | 证据 |
|---|---|---|
| 原生 App Store 登录、获取/购买、下载、安装（免费应用） | ✅ 已实测 | [商店 Phase 2 实测](docs/store-phase2.md) |
| 王者荣耀 `com.tencent.smoba` | ✅ **120 FPS** | 安装成功；机主实测 120 帧流畅运行；进程运行中，无 smoba 崩溃报告 |
| QQ 音乐 `com.tencent.QQMusic` | ✅ 完整可用 | 购买 → 下载 → 安装 → 打开/播放正常（`guid,dt,ua` 模式） |
| 抖音 `com.ss.iphone.ugc.Aweme` | ⚠️ 卡首帧 | 41.7.0；有声音、首帧可见但画面停住；首帧后 TTVideoEngine 未继续提交新帧；[issue #6](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/6) |
| 微信 `com.tencent.xin` | ✅ 启动闪退已修复 | 8.0.81；两条 WeChat `text_fixups` + 重建 ADT 后启动到扫码登录页，无新崩溃；机主确认修复成功；[issue #4](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/4) · [修复记录](docs/wechat-8.0.81.md) |
| 哔哩哔哩 `tv.danmaku.bilianime` / HD | ✅ 播放正常 | HD 3.75.2 与通用版 9.25.1 使用 renderer=0 补丁包，冷启动与播放正常；[issue #5](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/5)（已关闭） |
| QQ / 英雄联盟手游 | ✅ 运行未发现异常 | 机主确认 |
| QQ 飞车 / 自带 Music | ⚠️ 已知问题 | QQ 飞车下载提示“设备不兼容”；自带 Music 无法正常播放 |
| 显示唤醒（issue #1） | ✅ 已修复并实机验证 | 补丁 0001；wakeroll02 三次启动（两次全程拔线）恢复画面并解锁；v0.1.1 已在本机 NEXT 实机启动验证。[验证记录](docs/wakeroll02-verification.md) |
| 应用索引（issue #2） | ✅ 已修复并三轮验证 | XNU 补丁 0061；三次启动均 8 应用/16 项文件通过、`matched=1 saved=1 failed=0 roll=1`；v0.1.1 已在本机 NEXT 实机启动验证。[验证记录](docs/wakeroll02-verification.md) |
| p17 Next 槽持久化 | ✅ 已写入并实机验证 | v0.1.1 内核 `a37fbc5a-wakeindex02` + 219eddb 运行层 + 微信修复 ADT（p17 `7ec6ac0d…`）；App Store 会话与已安装应用保留；[p17 记录](docs/p17-persist.md) |
| Mac 安全桥接 `opd_bridge.py`（v0.1.6） | ✅ 主机离线测试 **68 项** + 真实 6 文件 demo 包与签名 feed 验证通过；**真实写盘链未实机验证** | 签名 feed/token/ack/状态机/响应脱敏离线测试；真实 6 文件 demo 包通过上游 `atomic_upgrade_p17.py --slot next --dry-run`（`ok=true`，6 文件）；`opd_bridge.py --check` 与签名 HTTP feed 验证通过；[tablet-updater](docs/tablet-updater.md) |
| OPD 更新 iPadOS App（v0.1.6） | ✅ 主机自测 **143 项** + IPA 构建/静态检查 **25 项** + **真机 `--no-apply` 演练通过**（2026-12-31 维护者设备实测；未写盘/未重启） | P-256 原始公钥/DER 验签、篡改被拒、TOFU 与重启门禁；IPA ad-hoc 4 KiB 页签名（343,982 B；SHA-256 `1740a502…`；CDHash `fe0609a3…`）；App 不写 p17、不嵌 token；真机演练：签名 feed/TOFU 指纹（`F593-F565-C11F-0583`）一致、hwinfo 正常、`/status` 为 `dry_run`、未重启未写盘；[tablet-updater](docs/tablet-updater.md) |
| 平板更新真实链（App 确认 → 重启 → 自动写盘） | ⏳ **未实机验证** | 需要机主在场、受监督的一次真实写入/重启；`--no-apply` 演练已通过；写入后手动选 NEXT；维护者设备未写入 v0.1.6（仅安装 App 做演练） |
| 一键安装 Agent Skill（v0.1.5） | 🧪 主机测试与发布包校验通过；**端到端实机待验证** | 尚未在第二台干净设备 + 新 IPSW 上跑通全流程；BL 解锁与 p16 创建仍人工；[oneclick-install](docs/oneclick-install.md) · [SKILL](skills/opd2515-ipados27-install/SKILL.md) |
| issue #7 外部设备四类问题 | 🛠️ 已在 v0.1.5 skill 中修复（主机/包校验）；设备端到端待验证 | 0061 标记前置保留；首次启动顺序、跨机 kernel/UUID/vroot、`daemons` 目录顺序、launchd 缓存与跨工具链 CDHash；[known-issues · issue #7](docs/known-issues.md#外部设备安装问题issue-7v015-已修复) |
| 重启后新的 App Store 下载/安装 | ⏳ 待补测 | 持久启动后账号会话已保留、购买历史已加载；新下载尚未复测 |
| 未登录状态浏览商店 | ⏳ 本轮未复测 | 前期基线记录见 [商店移植评估](docs/store-port.md) |

**不在本轮范围 / 已知问题**：抖音卡首帧（#6）、QQ 飞车下载提示设备不兼容、自带 Music 无法正常播放、部分安装的收据获取 `Code=5002`（安装仍成功）、付费购买/订阅/内购未测试、长期多轮重启稳定性未测试、应用索引旧缓存失效根因未定位、唤醒未覆盖连续十次/整夜/低电量/全亮度范围。微信（#4）与哔哩哔哩（#5）已修复并关闭；社区 [#10 AirDrop](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/10) 与 [#11 多账号 FairPlay](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/11) 仍 open，本版未处理。应用兼容问题的证据与待验证项见 [known-issues.md 应用兼容问题](docs/known-issues.md#应用兼容问题2026-12-30最新状态)。#7 的四类外部设备问题已在 v0.1.5 skill 中修复（见 [known-issues · issue #7](docs/known-issues.md#外部设备安装问题issue-7v015-已修复)）；skill 整体尚未在第二台干净设备 + 新 IPSW 上端到端实机验证。**v0.1.6 平板更新边界**：受信任家庭局域网 HTTP（无 TLS）；真机 `--no-apply` 演练已通过（未写盘、未重启）；真实 ack → 重启 → 自动写盘整链未实机验证；App 不自更新、不替代 AppSyncProbe；写入后需手动选 NEXT；详见 [known-issues · 平板更新](docs/known-issues.md#平板更新与安全桥接v016)。

---

## 1. 包内容与校验值

发布包根目录（解压后）：

| 路径 | 说明 |
|---|---|
| `README.md` | 项目总览：当前快照、从这里开始、下载与校验、实机状态、文档导航 |
| `AGENT_README.md` | 本文件（Agent / 维护者执行指南） |
| `INSTALL_FROM_ZERO.md` | **详细 0→1 安装指南**：BL 解锁前置仅参考原项目；解锁后 GBL/Root 核验、p16 分区、SHNGROOT、本地组装 iPadOS 源码/资产、172 补丁内核与运行层、Next 更新、验收/回滚全部直接收录；§12 参考项目与致谢 |
| `CHANGELOG.md` | 版本历史、发布类型（内核更新 / 文档更新 / 打包更新）与未改变项 |
| `CONTRIBUTING.md`、`SECURITY.md` | 贡献规范、证据标准、测试/发布流程、敏感信息边界与漏洞报告 |
| `manifest.json` | 机器可读的版本、文件哈希、兼容性与执行约束 |
| `SHA256SUMS` | 包内所有文件的 SHA-256 |
| `kernel/kernel-next.macho` | **172 补丁 AppleAuthStore + 唤醒 + 索引修复内核**，97,271,808 B，SHA-256 `02486c9729ad78137c278e7cfe71fbede8cf7aead54997471995baf3cf5ff5c1`，构建号 `a37fbc5a-wakeindex02` |
| `dist/OPDUpdate-0.1.6.ipa`（Release 独立资产 `OPDUpdate-0.1.6.ipa`） | **OPD 更新** iPadOS App：bundle `org.unixnu.opdupdate`，版本 0.1.6（build 1），ad-hoc 4 KiB 页签名；343,982 B，SHA-256 `1740a5024999c08c397edbf2bbacaa67689e74766d1a0ba7201b47b720ecb3ff`，CDHash `fe0609a3ce80af95a2d9fc7337b59ccb3e03668c`；仅验签签名清单并调用 `opd-debugd` `/v1/hwinfo` 与 `/v1/power`，**不写 p17**；不含 token、私钥、ADT 或更新包字节 |
| `docs/README.md` | 文档索引、当前状态快照、按身份阅读路径与文档约定 |
| `skills/opd2515-ipados27-install/` | **一键安装 Agent Skill + Mac 安全桥接**：`SKILL.md`、可续跑引擎 `scripts/opd2515_oneclick_install.py`、桥接 `scripts/opd_bridge.py`、幂等补丁应用器 `scripts/apply_lab_patches.py`、运行层构建辅助 `scripts/auth_runtime.py`、`references/`（`safety-redlines.md`、`troubleshooting.md`、`first-time-p16.md`）与 `release.json`；独立附件 `opd2515-ipados27-install-skill-0.1.6.zip`（含桥接） |
| `docs/` | `tablet-updater.md`、`oneclick-install.md`、`wechat-8.0.81.md`、`wakeroll02-verification.md`、`p17-persist.md`、`store-phase2.md`、`store-phase2-evidence.md`、`known-issues.md`、`store-port.md`、`display-wake.md`、`app-index.md` |
| `patches/0001-display-wake.patch`、`0002-store-seed-parents.patch`、`0003-apple-auth-store-guid-align.patch`、`0004-wechat-8.0.81-text-fixups.patch` | 项目增量补丁；`0004` 只改 iPadOS profile 的 `payload.text_fixups`（19→21 条），由 skill 自动应用与校验 |
| `patches/xnu/0056…0061` | 6 个 XNU 增量补丁（AppleAuthStore 5 个 + LaunchServices 索引重建 1 个），见 [patches/xnu/README.md](patches/xnu/README.md) |
| `patches/xnu/KeyStoreProbe-bootargs.diff` | 构建期内置启动参数修改（`ios-auth-compat=1 ios-store-compat=1 unixnu-fp-pager=1`） |
| `tools/ios/OPDUpdate/` | **OPD 更新** App 源码（Objective-C/UIKit 共享逻辑、App/场景/图标资源与 `build_ipa.py`）；非随包组件 `run_crypto_selftest.py` / `HostSelfTest.m` 用于主机自测 |
| `tools/verify_release.py` | 离线校验脚本（哈希、内核构建标记、敏感文件排除、包布局、skill/桥接/IPA/文档校验） |
| `tools/check_docs.py` | 文档相对链接/锚点/代码围栏、敏感信息模式与版本同步检查 |
| `tools/build_auth_runtime.py` | 本地运行层合并工具（AppleAuthStore 4 KiB 产物 + 基准 addon/trust → 新 addon/trust） |
| `tools/check_apps.py`、`tools/check_store.py`、`tools/check_wake.py`、`tools/make_app_probe.py` | 只读检查与唤醒回归工具（`check_wake.py --fetch` 需要网络） |
| `tests/` | 主机回归测试（含一键安装、`test_opd_bridge.py`、`test_opd_update_ipa.py`、补丁应用、运行层辅助、`test_docs.py` 与 `test_probe.py` 等）；离线运行 |
| `reference/unixnu.toml` | 已验证的 OPD2515 p17 启动菜单参考；**不要盲目覆盖你设备上的配置** |
| `.github/` | Issue 表单、PR 模板与 Host regression CI 配置 |
| `UPSTREAM.md`、`upstreams.json`、`LICENSE` | 构建来源、版本校验与许可 |

**v0.1.6 共 13 项发布资产**：`README.md`、`AGENT_README.md`、`INSTALL_FROM_ZERO.md`、`kernel-next.macho`、`kernel-next.macho.sha256`、`manifest.json`、`SHA256SUMS`、`opd2515-ipados-lab-0.1.6.tar.gz`、`opd2515-ipados-lab-0.1.6.tar.gz.sha256`、`opd2515-ipados27-install-skill-0.1.6.zip`、`opd2515-ipados27-install-skill-0.1.6.zip.sha256`、`OPDUpdate-0.1.6.ipa`、`OPDUpdate-0.1.6.ipa.sha256`。其中独立 skill zip 可单独交给 Agent（含 `opd_bridge.py`），`release.json` 固定匹配 release tarball 的 URL 与 SHA-256，并含 `tablet_updater` 元数据；tarball 内保留 `bundled=true` 的副本。IPA 是独立公开资产，包内路径为 `dist/OPDUpdate-0.1.6.ipa`（343,982 B；SHA-256 `1740a502…`；CDHash `fe0609a3…`；arm64e、ad-hoc、Page size 4096、entitlements ORGUNIXNU + `get-task-allow`）。

离线校验与自检（任何 Agent 都可以先执行；前三条不需要网络）：

```sh
python3 tools/verify_release.py
python3 -B -m unittest discover -s tests -v
python3 tools/check_docs.py
```

预期输出 `PASS: release 0.1.6 verified ...`、全部主机测试通过、`PASS: documentation checks passed ...`。`verify_release.py` 会核对全部文件 SHA-256、包内必需文件（含 `skills/` 与 `opd_bridge.py`、`docs/tablet-updater.md`、`docs/oneclick-install.md`、`patches/0004`、`dist/OPDUpdate-0.1.6.ipa`、`tools/ios/OPDUpdate/`、`tests/test_opd_bridge.py`、`tests/test_opd_update_ipa.py`）、内核关键构建标记（AppleAuthStore 10 项 + 索引/唤醒 5 项）、skill `release.json` 版本/两条微信规则/`tablet_updater` 元数据与 IPA 资产；`check_docs.py` 核对链接、锚点、代码围栏、敏感信息模式与版本号同步（含 `docs/tablet-updater.md`、`docs/oneclick-install.md` 与 skill 文件）。可选运行 `python3 tools/check_wake.py --fetch`（从 GitHub 读取固定版本上游文件并在临时目录编译）以及 macOS 上的 `python3 tools/ios/OPDUpdate/run_crypto_selftest.py`（143 项 App 共享逻辑自测，需要 Xcode clang 与 `openssl`）。全量主机测试共 **230 项**（bridge 68、IPA 25、oneclick 25 等）；真机 `--no-apply` 演练已通过（见 [tablet-updater](docs/tablet-updater.md#验证与边界)）。

---

## 2. 目标完整组合（v0.1.1 内核 / v0.1.5 微信修复 / v0.1.6 平板更新）与当前设备状态

> **当前设备状态（2026-12-31 凌晨）**：维护者平板运行 p17 Next 的 **v0.1.1 内核**（`a37fbc5a-wakeindex02`，172 补丁）+ **219eddb 运行层** + **微信修复 ADT**（`82df2c4c…`，添加两条 WeChat `text_fixups`）；p17 整盘 `7ec6ac0d…`。NEXT 启动、Data 挂载、App Store、QQ、王者荣耀、英雄联盟手游、B 站与微信（启动至登录页，机主确认修复）均已验证；Stable 保持旧组回退。微信修复只改 ADT，内核二进制与运行层未变。**v0.1.6 未写入维护者设备的 p17**（仅安装 `OPD 更新` App 做 `--no-apply` 演练），以上组合与哈希保持不变；v0.1.6 的平板更新只新增 App/桥接，不改变 p17 文件。详见 [微信修复记录](docs/wechat-8.0.81.md) 与 [平板更新说明](docs/tablet-updater.md)。

本发布包含**内核、一键安装 skill、OPD 更新 App（IPA）、Mac 安全桥接、完整文档、补丁、主机测试与全部公开工具**。完整可启动组合中，Next 槽其余文件属于设备专属运行层或本机构建产物，**未随包发布**：

| 文件（p17 `unixnu_esp` 内） | SHA-256 | 是否随包发布 |
|---|---|---|
| `EFI/UniXNU/Payloads/kernel-next.macho` | `02486c9729ad78137c278e7cfe71fbede8cf7aead54997471995baf3cf5ff5c1` | ✅ `kernel/kernel-next.macho` |
| `EFI/UniXNU/Payloads/kernel-next.macho.adt` | `82df2c4c9bb009b81d289e3585d8bd9c120d78b186af26f8b3db14f20819f1ae` | ❌ 由本地内核构建 `./unixnu payload` 生成，从 payload 提取；含本机 `unique-chip-id` |
| `EFI/UniXNU/Payloads/kernel-next.macho.vroot` | `73d974be70a2e6951b60c6e114049dfdfafcf050514e88bcf5360dd38d5d0db8`（维护者当前构建） | ❌ 每次从本次 `payload.img` 提取，并随 v0.1.5/v0.1.6 的 6 文件 `esp-update` 写入；跨机/跨 UUID 不可复用 |
| `EFI/UniXNU/Payloads/kernel-next.macho.gpuaddon` | `849b5af11c01d7b02c073cd464f4fa97e0460f7fb4abbd1bd29cdda15879715b` | ❌ 含 `opd-debugd` token；用 `tools/build_auth_runtime.py` 本地合成（219eddb 运行层） |
| `EFI/UniXNU/Payloads/kernel-next.macho.trustcache` | `cf109d3ff9e8b4910c050f4149e319aa7989e7740dc4a03b7565cd47fe447662` | ❌ 设备专属 owner trust；随运行层本地生成（219eddb 运行层） |

其他已确认事实：

- 当前 p17（v0.1.1 + 微信修复 ADT）SHA-256：`7ec6ac0d869ffedf4f1e3a79bba6f4de2aa2ad29d2eb5923f74eca3eaecb0d52`；回滚备份（v0.1.1 旧 ADT）为 `deb6abb1df44bfc0db0388833e47505e8a54ea352a1fe3448dbde64609ec6969`（仅维护者设备；不跨设备通用）
- 内核 ADT：`82df2c4c9bb009b81d289e3585d8bd9c120d78b186af26f8b3db14f20819f1ae`（`/chosen/text-fixups` 1222 B，21 条；v0.1.5 由 `0004` 自动加入两条 WeChat 规则）；维护者当前 `vroot` 为 `73d974be70a2e6951b60c6e114049dfdfafcf050514e88bcf5360dd38d5d0db8`，其他设备/重新构建必须使用本次 payload 提取的 vroot
- 内核构建号：`a37fbc5a-wakeindex02`；172 补丁；当前设备 NEXT 已确认 `build_id=a37fbc5a-wakeindex02` 并正常挂载 Data
- Next 启动参数（保留原 `unixnu.toml`）：`… appsync=1 lite=1`；Stable 保持 `appsync=0`
- 内核内置 `PE_builtin_boot_args` 默认启用 `ios-auth-compat=1 ios-store-compat=1 unixnu-fp-pager=1`，不依赖 `unixnu.toml` 显式出现
- 未改变的文件（v0.1.4 维护者写入时）：Stable 槽、`unixnu.toml`、Next 的 ADT 之外的 vroot、`scratch-data.img`、`IDENTITY.BIN`、`UniXNU.efi`、`DarwinBoot.efi`、GPT、p16 根卷/数据卷头、ColorOS。**v0.1.5/v0.1.6 skill/桥接的 Next 包为 6 文件，会把本次 payload 提取的 vroot 一并写入**（`atomic_upgrade_p17.py` 6/6 冷读，`IDENTITY.BIN` 不变）；维护者设备尚未执行该写入
- 持久化配置：`/private/var/db/unixnu-auth/store_align.txt` = `guid`（数据卷上）；上游源码默认同样是 `guid`
- 微信 Next 更新（v0.1.4，5 文件）只改 `kernel-next.macho.adt`（`atomic_upgrade_p17.py --slot next` 会重写同样的 addon/trust/toml 内容，但文件哈希不变；Stable 不动）；5/5 冷读通过、`IDENTITY.BIN` 未动。串口出现 `text-fixup: WeChat+0x16484000 (16 bytes) applied` 与 `+0x16484010 (12 bytes) applied`。v0.1.5 skill 走 6 文件包（含本次 vroot）与 6/6 冷读，首次把微信修复纳入全自动构建（详情见 [oneclick-install](docs/oneclick-install.md)）；v0.1.6 桥接沿用同一 6 文件包，只是触发方式改为 App 确认 + `--force-install` 重放。
- **v0.1.6 平板更新不改变 p17 内容**：App 只验签清单并调用 debugd `/v1/hwinfo`、`/v1/power`；Mac 桥接仍用同一 6 文件 `esp-update` 与 `atomic_upgrade_p17.py --slot next`（6/6 冷读），只是触发方式改为 App 确认 + `--force-install` 重放。真实 6 文件 demo 包（不公开、未写设备）已通过上游 `atomic_upgrade_p17.py --slot next --dry-run`（`ok=true`，6 文件）；`opd_bridge.py --check` 与签名 HTTP feed 验证通过。**真机 `--no-apply` 演练已通过（2026-12-31 维护者设备实测；未写盘、未重启）；真实 ack → 重启 → 自动写盘整链尚未实机验证。**

> 其余 OPD2515 设备的 p17 会因设备身份文件、数据卷与 FAT 元数据而不同；不要把上面的 p17 整盘哈希套用到别的设备，也不要试图从本发布重建整盘 p17。按 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) 只更新 Next 槽文件；跨机时不要复用发布包预编译内核或他人的 ADT/vroot（issue #7），直接使用 [一键安装 skill](docs/oneclick-install.md) 在本机重编。

---

## 3. 硬性约束（必须遵守）

1. **不碰 Stable**：Stable 槽保持原版/基线回退。只更新 Next 槽；不要写 GPT、loader、p16 根卷/数据卷头或 ColorOS 分区。
2. **不公开设备秘密**：运行层 addon/trustcache、p17/p16 镜像与备份、`opd-debugd` token、完整串口日志、账号、邮箱、密码、验证码、Cookie、DSID、ECID、序列号、`store_guid` 具体值均不得进入公开仓库、issue、release 或聊天记录。**v0.1.6 桥接的 URL token、`<state-dir>/bridge/identity/` 私钥、`bridge/apply-*.log`、demo 6 文件包与 `state.json`** 同样只留在本机；含 token 的 URL 不要截图或粘贴到公开渠道。备份只留在本机。
3. **内核不能单独刷入**：没有匹配的 AppleAuthStore 运行层时，不要将 `kernel/kernel-next.macho` 写入 p17；相关进程可能因注入缺失/信任缺失而无法启动。
4. **iPadOS 源码/Apple 资产必须本地组装，不得出现在发布包**：Apple IPSW/DMG/OS 镜像、VROOT/SHNGROOT、Data seed、厂商固件、XNU/UniXNU 源码树与完整上游补丁集、AppleAuthStore 构建产物均不在本发布中。按 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) 在本机组装，产物只留本机。
5. **重建陷阱**：`./unixnu kernel` 每次重新准备 XNU 并只应用 `series` 补丁；`0001` 不在 `series` 中（需直接应用板级补丁），`0061` 必须写入 `series`。v0.1.0 内核就是因此丢失了两项修复；重建后必须检查标记与源码（见 §4 Step 4）。
6. **写入窗口**：p17 写入只在 **ColorOS root ADB** 下进行；先完整备份 p17；推荐用上游 `atomic_upgrade_p17.py --slot next` 做原子写入、冷读校验与 `IDENTITY.BIN` 不变检查；再做整盘回读。不要在 iPadOS 运行时直接写 p17。v0.1.6 的 `--force-install` 只供桥接重放，不绕过 `--confirm-write` 或其它门禁；真实写盘完成后仍需人工在启动菜单选 NEXT。
7. **BL 解锁前置 / 解锁后安装**：**BL 解锁本身**（降级、部署 GBL、解锁 Bootloader、KernelSU Root 方法）参考原项目 `GuangYiDing/OPPO-Pad-Mini-macOS-Release` 的 [UNLOCK_AND_ROOT_GUIDE.md](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/blob/a37fbc5ac46bce28b51e70884ec14977ab74fd40/docs/UNLOCK_AND_ROOT_GUIDE.md)；**解锁后的完整安装流程已直接写在 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) §3.2–§8**（GBL/Root 核验、p16 创建、SHNGROOT、构建、p17、运行层、Next 更新、验收/回滚）。本发布不提供解锁工具、降级 ROM 或厂商固件，也不复制绕过官方校验的步骤。未完成 BL 解锁前停止。
8. **授权与合规**：这是非官方社区移植实验。仅使用设备所有者本人的 Apple ID、仅安装/使用有权使用的应用，遵守 Apple 条款与当地法律；不要用于绕过他人账号、付费内容或 DRM。
9. **不要滥用调试服务**：`opd-debugd` 监听局域网 TCP/UDP，无 TLS；不是启动/商店所必需；不要暴露到公网或分享 `.token`；仅安装你有权使用的 IPA。
10. **内核产物披露**：发布内核为本地构建的 prelinked XNU；其中包含构建机本地源码路径（`/Users/...`，本版共 2,449 处）用于符号/调试信息。已抽查不含 `opd-debugd` token、账号标识、设备身份文件、ECID/序列号；如需要路径完全脱敏的内核，请从源码树以 `-fdebug-prefix-map`/`-ffile-prefix-map` 重新构建并重新验证，而不是修改本二进制。
11. **跨机不复用内核/ADT/vroot**：发布包 `kernel/kernel-next.macho` 与任何他人的 ADT、`kernel-next.macho.vroot`、运行层都绑定构建机的 `unique_chip_id` / 卷 UUID；换设备或重编后必须本地重建三者，并随 6 文件 `esp-update` 一起写入（v0.1.5 skill 自动完成，issue #7）。跨机直接刷入会报 `Failed to mount root device @IOKitBSDInit.cpp:1001` 或启动失败。
12. **使用 skill 的门禁**：不加 `--confirm-write` 时 `run` 只做宿主构建与包校验，不写设备；写 p16 SHNGROOT 还需 `--allow-p16-write`；首次安装必须先手动选择 `INIT`（仅当刚写入新 SHNGROOT）并完成基线 `STABLE` 首次启动，回 ColorOS 后再用 `run --first-boot-done --confirm-write` 升级 Next（见 [SKILL §3](skills/opd2515-ipados27-install/SKILL.md#3-first-time-device-no-p17-yet)）。`verify` 报 `skipped precheck`/`ls_status=-3` 时先启动 Stable 一次；`--strict-cdhashes` 仅强制四个 AppleAuthStore 参考 CDHash（launchd 缓存 CDHash 在 clean base 上本就不同，仅记录；跨工具链差异默认记录）。
13. **平板更新桥接（v0.1.6）**：桥接仅用于受信任家庭局域网 HTTP（无 TLS）；不要暴露端口到公网，不要分享含 token 的 URL/截图；首次连接必须逐字核对 `XXXX-XXXX-XXXX-XXXX` 指纹。更新包字节始终留在 Mac，App 不写 p17、不嵌 token；真实写盘前先 `--check` 与 `--no-apply` 演练。**真实 ack → 重启 → 自动写盘整链尚未实机验证**；首次真实运行须机主在场监督、保留 p17 备份与 `bridge/apply-*.log`；写入后由人手动选 `iPadOS 27 → NEXT`。App 不自更新、不替代 AppSyncProbe。

---

## 4. 其他 Agent 执行流程（详细步骤见 INSTALL_FROM_ZERO.md）

> 仅在具备以下全部条件时继续：设备所有者在场/已授权；已按原项目完成 BL 解锁/GBL/Root；能够进入 ColorOS 并使用 root ADB；已取得或本地构建与内核匹配的运行层；已备份 p17。任一条件不满足：**停在离线校验**。

> **推荐路径（v0.1.5/v0.1.6）**：把 [一键安装 skill](docs/oneclick-install.md)（[`SKILL.md`](skills/opd2515-ipados27-install/SKILL.md)）交给 Agent，由 skill 在本地自动执行 Step 0 后的宿主侧构建、补丁（含微信 0004）、内核/ADT/vroot、运行层合并、6 文件 Next 包、p17 备份/原子升级与校验。已有 p17 的设备若想在 iPad 上确认更新，见 [Step 8](#step-8--可选opd-更新-app--mac-桥接v016)。**Step 1 的约束与本节门禁仍然适用**；BL 解锁与 p16 创建（§3.3）仍人工。下面 Step 0–8 是手工执行与逐项复核的权威步骤。

### Step 0 — 离线校验（所有 Agent 必做）

```sh
python3 tools/verify_release.py
python3 -B -m unittest discover -s tests -v
python3 tools/check_docs.py
```

不要跳过失败项。确认包内 `kernel/kernel-next.macho` 的 SHA-256 为 `02486c97…`；`python3 tools/check_wake.py --fetch` 为可选网络检查。

**Skill 快速入口（v0.1.5 起推荐，v0.1.6 保持）**：

```sh
# 只读检查宿主工具与设备（不写设备）
python3 skills/opd2515-ipados27-install/scripts/opd2515_oneclick_install.py doctor --device

# 已有 p17：不加 --confirm-write 时只做宿主构建与包校验
python3 skills/opd2515-ipados27-install/scripts/opd2515_oneclick_install.py run \
  --ipsw /path/to/iPadOS_27.0.1_24A446_Restore.ipsw
```

确认上述结果后再按需加 `--confirm-write`（首次 p17 另加 `--allow-p16-write`，并在首次启动后运行 `run --first-boot-done --confirm-write`）。完整阶段、退出码与排障见 [docs/oneclick-install.md](docs/oneclick-install.md)、[`SKILL.md`](skills/opd2515-ipados27-install/SKILL.md) 与 [`references/troubleshooting.md`](skills/opd2515-ipados27-install/references/troubleshooting.md)；写盘红线见 [`references/safety-redlines.md`](skills/opd2515-ipados27-install/references/safety-redlines.md)。

**平板更新桥接快速入口（v0.1.6，可选；已有 p17 且首次启动完成）**：

```sh
# 1) 只构建/校验 6 文件包，不写设备（不要加 --confirm-write）
python3 skills/opd2515-ipados27-install/scripts/opd2515_oneclick_install.py run \
  --ipsw /path/to/iPadOS_27.0.1_24A446_Restore.ipsw
# 2) 只读预检
python3 skills/opd2515-ipados27-install/scripts/opd_bridge.py --check
# 3) 演练（不调用 ADB/不写盘/不重启）
python3 skills/opd2515-ipados27-install/scripts/opd_bridge.py --no-apply
# 4) 真实模式（先读 docs/tablet-updater.md 的验证表与边界）
python3 skills/opd2515-ipados27-install/scripts/opd_bridge.py
```

### Step 1 — 读取约束与指南

阅读 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md)、[docs/tablet-updater.md](docs/tablet-updater.md)、[docs/oneclick-install.md](docs/oneclick-install.md)、[`SKILL.md`](skills/opd2515-ipados27-install/SKILL.md)、`manifest.json`、[docs/p17-persist.md](docs/p17-persist.md)、[docs/wakeroll02-verification.md](docs/wakeroll02-verification.md) 与 `reference/unixnu.toml`。确认设备型号、系统版本、BL/Root/GBL 状态与目标一致；若使用 skill 或桥接，先阅读 [`references/safety-redlines.md`](skills/opd2515-ipados27-install/references/safety-redlines.md)、[`references/first-time-p16.md`](skills/opd2515-ipados27-install/references/first-time-p16.md) 与 [SECURITY.md](SECURITY.md#平板更新桥接v016安全提示)。

### Step 2 — 设备前置与备份（只读/本地）

按 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) §2–§3 核验设备、BL/GBL/Root 与 p16/p17；p16 不存在时按 §3.3 直接创建（含 GPT/在线 F2FS 缩容/回读验收）——**这一步 skill 不自动执行**，p16 缺失时 `prepare` 会明确停止，建好后重跑即可；对当前 p17 做完整 512 MiB 备份并记录 SHA-256；对 GPT/efisp/BOOTENTRIES 使用上游 `backup_device.py`。备份含设备秘密，**不得上传**。使用 skill 时，`prepare` 会只读探测设备/p16/p17/Data 余量，并在写 p17 前自动备份整盘。

### Step 3 — 本地组装基线（如尚未完成）

按 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) §4：克隆固定上游 flasher 与 6 个锁定仓库，应用 Build #51.7 补丁；只读提取本机固件；从官方 24A446 IPSW 本地解密、组装 SHNGROOT v2 并写入 p16、生成 Data 种子（§4.5）；构建基线运行层、内核与启动镜像；安装/验证 p17 基线双槽（Stable 与 Next 均为基线）。**所有 iPadOS 源码/资产/产物只留在本机。** 使用 skill 时，`bootstrap`/`prepare`/`runtime`/`baseline` 阶段自动完成本节与首次 p17 基线双槽安装；首次启动菜单默认 `STABLE`、不默认 NEXT；写新 SHNGROOT 时另含一次性 `INIT` 条目，由用户手动选择一次，避免无人值守重启反复触发 `data-reset=1`。

### Step 4 — 应用本项目补丁并重建 172 补丁内核

按 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) §5：
- 应用 [patches/0001-display-wake.patch](patches/0001-display-wake.patch)；
- 把 `patches/xnu/0056…0061` 复制进工作区并在 `series` 中按顺序追加（`0061` 必须在 `0055` 之后）；
- 应用 [patches/xnu/KeyStoreProbe-bootargs.diff](patches/xnu/KeyStoreProbe-bootargs.diff)；
- 应用 [patches/0004-wechat-8.0.81-text-fixups.patch](patches/0004-wechat-8.0.81-text-fixups.patch)（v0.1.5 skill 的 `patches` 阶段自动幂等应用，拒绝半应用/重复规则）；
- `./unixnu kernel && ./unixnu payload`，确认 172 个 patch 应用、`OPD_BUILD_ID` 自定，并检查 §5.4 列出的全部标记（含 `.opd-ls02-`、`[opd-index]`、`[opd-apps]`、`[dpu] wake bl fallback`）。

- **0061 标记前置（全新 Data，issue #7）**：`0061` 启动前检查 `/private/var/ngpu/ls-store-rebuilt-4`；缺失时会打印 `[opd-index] skipped precheck` / `ls_status=-3`，在部分 Data 卷上导致 SpringBoard 循环。首次使用 Next 前先用 **Build #51.7 基线 Stable（`appsync=0`）** 启动一次；v0.1.5 skill 的 first-time 流程已固化该顺序，并拒绝在首次启动确认前升级 Next。**0061 内核逻辑未改，标记前置保留**；详见 [known-issues · issue #7](docs/known-issues.md#外部设备安装问题issue-7v015-已修复)。

若要启用微信 8.0.81 兼容性修复：v0.1.5 起推荐直接由 skill 自动完成（`patches` 阶段应用 `0004`，`build` 阶段从 `payload.img` 提取 ADT 并断言两条 `WeChat` 规则存在，缺失即中止）；手工路径仍有效：按 [docs/wechat-8.0.81.md](docs/wechat-8.0.81.md) 与 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) §5.5，在 `os_overrides."ipados-27.0.1-24A446".payload.text_fixups` 加入两条 `WeChat` 规则后重新生成 payload/ADT（内核二进制不需要重编）。

若是在维护者工作区内操作，已有 `apple-auth-phase2/p17_apply.py` 等设备专属脚本；它们未随公开包发布。公开流程优先使用上游工具与 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) 的命令。

### Step 5 — 本地构建并合并 AppleAuthStore 运行层

按 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) §6：从 `JeremyGeeker/AppleAuthStore` 分支 `opd2515-phase2`（`808f303`）以 `--pagesize 4096` 构建 4 个产物，核对 CDHash；用 [tools/build_auth_runtime.py](tools/build_auth_runtime.py) 把产物合并进你的基准运行层，生成 `appsync-addon.bin` 与 `appsync-owner-trust.bundle`。维护者当前 219eddb 运行层下输出为 `849b5af1…` / `cf109d3f…`（旧 v0.1.0 基准为 `2174b0e0…` / `fd4dfc5f…`）；若你使用不同的基准运行层，输出哈希会不同，但 AppleAuthStore CDHash 必须一致。

- **干净 Build #51.7 base addon 与 CDHash（issue #7）**：纯净 base addon 可能缺 `xpc/launchd.plist(.sig)`；v0.1.5 的 [`scripts/auth_runtime.py`](skills/opd2515-ipados27-install/scripts/auth_runtime.py) 会从本机解密 24A446 OS 镜像提取 `/System/Library/xpc/launchd.plist`，以 `org.unixnu.wifi.launchd-cache` 做 4 KiB detached 签名并打包临时 base addon，同时修正 `build/runtime-stage/daemons` 的创建顺序（在四个 build 脚本之后）。默认校验签名与 4096 页并**记录**跨工具链 CDHash 差异（不失败）；`--strict-cdhashes` 仅强制四个 AppleAuthStore 参考 CDHash；launchd 合并缓存 CDHash 因 clean base 的 job 数不同（718 vs 维护者 719）只记录、不作 strict 失败条件。手工复核见 INSTALL §6.4 与 [`references/troubleshooting.md`](skills/opd2515-ipados27-install/references/troubleshooting.md)。

### Step 6 — 只更新 Next 槽

按 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) §7：组装 **6 文件** `esp-update`（新内核、payload 中提取的新 ADT、**从本次 payload 提取的 `kernel-next.macho.vroot`**、合并 addon/trust、参考 `unixnu.toml`）与 `SHA256SUMS.txt`；`atomic_upgrade_p17.py --upgrade-dir ./esp-update --slot next --dry-run` 后执行；确认 `IDENTITY.BIN` 未变、冷读 **6/6** 通过、Stable 与其他文件未动；建议再做 512 MiB 全盘回读。**不要使用 `--rotate-to-next`**（该选项针对 Stable 升级路径）。v0.1.5 skill 的 `package`/`install` 阶段会自动完成这些步骤；`vroot` 每次从本机 payload 提取，**不要跨机复用**（issue #7）。v0.1.4 的 5 文件/5/5 记录保留在 [CHANGELOG](CHANGELOG.md)。

### Step 7 — 重启验收与交接

从 ColorOS 重启，第一层选 **iPadOS 27**，第二层保持默认 **NEXT**。按 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) §8 验收：`build_id=a37fbc5a-wakeindex02`、`/health store_align=guid`、六个商店/账号进程 `store alignment mode=0x1 guid_len=12`、App Store 登录/购买/下载/安装、`[opd-index]`/`[opd-apps]`/`[opd-files]` 指标与锁屏唤醒；如已加入微信修复，确认 `/chosen/text-fixups` 为 1222 B，串口出现两条 `text-fixup: WeChat+0x16484000/0x16484010` 且微信启动至扫码登录页（维护者设备 NEXT 日志中 `[opd-id]` 的 `boot=` 字段为 `ramdisk`，请结合启动菜单/ADT/debugd 判断）。失败则选 **STABLE - iPadOS 27** 或写回 p17 备份。

> **首次 p17（p16 已建好、尚无 p17）**：不要直接按默认 NEXT 启动。v0.1.5 skill 会先安装 Build #51.7 基线 Stable/Next，并使用默认 `STABLE`、另含一次性 `INIT` 条目（写新 SHNGROOT 时）的首次启动菜单；完成首次启动（手动选择 INIT 一次后回到 STABLE 一次，或已有 SHNGROOT 时 STABLE 一次）并回 ColorOS 后，运行 `run --first-boot-done --confirm-write` 才升级 Next。若串口出现 `[opd-index] skipped precheck` / `ls_status=-3`，先启动 `STABLE - iPadOS 27` 一次生成 `ls-store-rebuilt-4` 标记再切 NEXT（见 [known-issues · issue #7](docs/known-issues.md#外部设备安装问题issue-7v015-已修复)）。`verify --serial-log <log>` 会自动检查这两类日志及两条 WeChat fixup。

更新文档/issue 时只写脱敏摘要：命令结果、状态码、哈希、应用 ID/名称、时间线；不要附完整串口日志、镜像、addon、token、账号或设备身份信息。回滚步骤见 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) §7.4。

### Step 8 — 可选：OPD 更新 App + Mac 桥接（v0.1.6）

> [!WARNING]
> **已搁置（自下一版本起）**：该功能仍需要 Mac 构建设备专属包并写盘；下个版本不再发布或推荐。以下 v0.1.6 步骤仅作历史记录，请勿据此执行更新；NEXT 更新改用一键安装 skill / [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md)。

> 适用于**已有 p17 且首次启动完成**的设备。真实 ack → 重启 → 自动写盘整链**尚未实机验证**；首次真实运行前先完成 `--check` 与 `--no-apply` 演练。完整说明、安全模型与排障见 [docs/tablet-updater.md](docs/tablet-updater.md)。

1. **构建/校验 6 文件包（不写设备）**：`run --ipsw <...>` **不加 `--confirm-write`**，确认 `package` 为 `done` 且该包尚未应用（`package.completed_at > install.completed_at`，或 install 未完成）。
2. **只读预检**：`opd_bridge.py --state-dir ~/opd2515-oneclick --check`；核对 release/build、6 文件哈希、state 资格与 P-256 指纹；不启动 HTTP、不写盘。
3. **演练**：`opd_bridge.py --no-apply`；在 iPad 安装 `OPDUpdate-0.1.6.ipa`（AppSync / `unixnu-appinst`），打开 **OPD 更新**。把终端打印的 feed URL（含 token，**勿分享**）粘贴进去后，先点键盘工具栏的“完成”收起键盘，再点“保存并检查”。首次局域网连接会触发 iOS“本地网络”权限：允许后**再次点按“保存并检查”**；随后逐字核对 `XXXX-XXXX-XXXX-XXXX` 指纹并信任。App 显示本机状态与 6 文件清单；点“演练：模拟拉取”后桥接 `/status` 为 `phase=dry_run`、`dry_run=true`、`can_apply=false`（记录 ack 的 app/device 信息；不触发重启），**平板保持 iPadOS，不重启、不写盘**。维护者设备 2026-12-31 真机演练即为此流程并通过。
4. **真实模式**：去掉 `--no-apply` 重启桥接；App 点“一键拉取并更新”并确认。只有 ack 返回 `ok=true`、`reboot=true`、`dry_run=false` 时 App 才调用 `/v1/power` 重启到 ColorOS。Mac 等待 ADB 就绪并核对 OPD2515/OP6548L1、root 与电量，随后自动备份 p17、原子写 NEXT、6/6 冷读与全盘回读。
5. **手动回 iPadOS NEXT**：长按 **音量上 + 电源** → `iPadOS 27` → `NEXT - iPadOS 27`；打开 App 查看“已应用”与回读结果。失败/回退选 Stable 或写回 p17 备份（[INSTALL §7.4](INSTALL_FROM_ZERO.md#74-回滚)）。
6. **禁项/边界**：不要暴露桥接端口到公网；不要跳过指纹确认；不要分享含 token 的 URL/截图；不要把 demo 6 文件包、token、私钥、`bridge/apply-*.log` 或 state 目录公开；App 不写 p17、不能自更新、不能完成首次 p16/p17 或 `INIT`/`STABLE` 首次启动；`--force-install` 仅供桥接调用且仍要求 `--confirm-write` 与全部门禁。`failed`/`timeout`/`applied`（未加 `--allow-reapply`）后新 ack 返回 409，需重启桥接开始新会话。

---

## 5. 仍需完成（Handoff TODO）

1. **完成 v0.1.6 平板更新的受监督真实写入验证**：真机 `--no-apply` 演练已通过（2026-12-31 维护者设备实测；签名 feed、TOFU、hwinfo、`dry_run` 状态，未重启/未写盘）；**真实 ack → 重启 → 自动写盘整链**（App 确认 → debugd `/v1/power` → ColorOS ADB → 自动备份/写 NEXT/6 文件冷读 → 手动回 NEXT → App 状态）尚未执行，需要机主在场、一次合法的 p17 写入/重启。长期/异常恢复（断电、ADB 掉线、写入失败、桥接中断）也未实机演练；App 不自更新、不替代 AppSyncProbe。详见 [tablet-updater](docs/tablet-updater.md#验证与边界)。
2. **在第二台干净设备 + 新 IPSW 上完成 v0.1.5/v0.1.6 skill 从零到桌面（含微信）的端到端硬件验证**：底层构建/升级命令来自已验证的 v0.1.1/v0.1.4 流程，微信 fixup 与 ADT 已实机验证，但 skill 整体尚未实机跑通；BL 解锁与 p16 创建仍人工，首次真实运行应按受控维护操作保留 p17 备份与完整日志。
3. 在持久启动状态下再下载/安装一个免费 App，补齐“重启后新下载/安装”验收。
4. 多轮重启与长时间稳定性；核对登录会话、收据持久化与应用更新。
5. 已解决：#4 微信启动崩溃（见 [微信修复记录](docs/wechat-8.0.81.md)）与 #5 哔哩哔哩视频播放；#7 的四类外部设备问题已在 v0.1.5 skill 中修复（设备端到端待验证）。仍未解决：抖音卡首帧（#6）、QQ 飞车下载提示设备不兼容、自带 Music 无法正常播放；社区 #10 AirDrop 与 #11 多账号 FairPlay 仍 open、本版未处理；均属应用/系统兼容或应用自研运行时问题，非商店链路。
6. 付费购买/订阅/内购、未登录浏览商店未验证。
7. 应用索引旧缓存跨启动失效的根因；`0061` 的 `ls-store-rebuilt-4` 标记前置仍保留（流程已由 skill 固化）；唤醒的连续十次/整夜/低电量/全亮度范围。
8. 如需公开、可独立重建的完整运行层：把设备 token 从运行层剥离/改为可配置，并产出不含 token 的 addon/trust 重建流程；本发布有意未包含。

---

## 6. 来源与链接

- 项目仓库：https://github.com/JeremyGeeker/opd2515-ipados-lab
- 本版本发布：https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.6
- 文档索引：https://github.com/JeremyGeeker/opd2515-ipados-lab/blob/main/docs/README.md
- 变更日志：https://github.com/JeremyGeeker/opd2515-ipados-lab/blob/main/CHANGELOG.md
- 贡献与安全：https://github.com/JeremyGeeker/opd2515-ipados-lab/blob/main/CONTRIBUTING.md · https://github.com/JeremyGeeker/opd2515-ipados-lab/blob/main/SECURITY.md
- **OPD 更新 App 与 Mac 安全桥接（v0.1.6）**：[docs/tablet-updater.md](docs/tablet-updater.md) · [`scripts/opd_bridge.py`](skills/opd2515-ipados27-install/scripts/opd_bridge.py) · [`tools/ios/OPDUpdate/`](tools/ios/OPDUpdate/) · [known-issues · 平板更新](docs/known-issues.md#平板更新与安全桥接v016) · [SECURITY · 平板更新桥接](SECURITY.md#平板更新桥接v016安全提示)
- 一键安装 Agent Skill：[docs/oneclick-install.md](docs/oneclick-install.md) · [`SKILL.md`](skills/opd2515-ipados27-install/SKILL.md) · [排障](skills/opd2515-ipados27-install/references/troubleshooting.md) · [安全红线](skills/opd2515-ipados27-install/references/safety-redlines.md)
- 微信 8.0.81 补丁：[patches/0004-wechat-8.0.81-text-fixups.patch](patches/0004-wechat-8.0.81-text-fixups.patch) · [修复记录](docs/wechat-8.0.81.md)
- 从 0 到 1 安装指南：[INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md)
- 商店 Phase 2：[docs/store-phase2.md](docs/store-phase2.md)
- p17 持久化：[docs/p17-persist.md](docs/p17-persist.md)
- 唤醒/索引验证：[docs/wakeroll02-verification.md](docs/wakeroll02-verification.md)
- 已知问题：[docs/known-issues.md](docs/known-issues.md)
- 应用兼容 issues：[#4 微信启动崩溃（已关闭）](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/4) · [#5 哔哩哔哩视频无法播放（已关闭）](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/5) · [#6 抖音卡首帧](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/6) · [#10 AirDrop](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/10) · [#11 多账号 FairPlay](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/11)
- 外部设备安装问题：[issue #7](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/7) · [known-issues · issue #7](docs/known-issues.md#外部设备安装问题issue-7v015-已修复)
- 上游解锁/Root/分区教程：[GuangYiDing/OPPO-Pad-Mini-macOS-Release](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/blob/a37fbc5ac46bce28b51e70884ec14977ab74fd40/docs/UNLOCK_AND_ROOT_GUIDE.md)
- 上游 iPadOS 刷机 Build #51.7：[aigogogo123/opd2515-ipados27-flasher](https://github.com/aigogogo123/opd2515-ipados27-flasher)
- AppleAuthStore 上游修复：[PR #13](https://github.com/UniXNU/AppleAuthStore/pull/13)
- 实测分支：[JeremyGeeker/AppleAuthStore `opd2515-phase2`](https://github.com/JeremyGeeker/AppleAuthStore/tree/opd2515-phase2)

## 7. 许可与免责声明

- 本仓库原创工具/文档/补丁采用 [BSD-2-Clause-Patent](LICENSE)；上游组件与补丁保留各自许可（见 [UPSTREAM.md](UPSTREAM.md)）。
- v0.1.6 的 `OPD 更新` App 源码、IPA 与 `opd_bridge.py` 为本仓库原创交付；IPA 为 ad-hoc 签名（无 Apple 开发者签名或私钥），桥接的 P-256 密钥在用户本机生成并只留在本机；不包含任何第三方私有二进制或设备绑定密钥。
- 本发布不包含 Apple、OPPO 或其他厂商的专有固件、iPadOS 源码/IPSW/OS 镜像、账号数据、设备身份文件或 DRM 内容；不包含运行层 addon、trustcache、p17 镜像/备份或 `opd-debugd` token。
- 本内核二进制由开源的 OPD2515 UniXNU/XNU 构建树编译，并带有社区补丁与本地构建路径（见第 3 节第 10 条）；使用者需自行确认分发与使用符合适用许可与法律。
- 这是非官方社区实验，与 Apple、OPPO、Qualcomm 无隶属或认可关系；使用风险由使用者自行承担。

---

## English quick summary (for agents)

- **Release 0.1.6 is the tablet-update release: native OPD Update iPadOS app + Mac safe bridge.** It adds the public IPA `OPDUpdate-0.1.6.ipa` (bundle `org.unixnu.opdupdate`, display `OPD 更新`, version 0.1.6 build 1, source in `tools/ios/OPDUpdate/`), the Mac bridge [`opd_bridge.py`](skills/opd2515-ipados27-install/scripts/opd_bridge.py) and [docs/tablet-updater.md](docs/tablet-updater.md). The app verifies an ECDSA P-256 signed manifest (raw 65-byte X9.63 key + DER signature; TOFU fingerprint confirmation on first contact), asks the user to confirm, and calls `opd-debugd` `/v1/power` to reboot to ColorOS only when the ack says `ok=true`, `reboot=true`, `dry_run=false`; **it never writes p17 and never receives bundle bytes**. The bridge keeps the six-file bundle local, serves only token-scoped signed `feed.json`/`status`/`ack`, waits for ColorOS ADB + OPD2515/OP6548L1 + root + battery, then replays `install --mode next --confirm-write --force-install` (p17 backup, atomic Next write, 6/6 cold read, full readback; Stable untouched). `--check`, `--no-apply`, `--allow-reapply` and `--reset-token` are supported. **Host-verified:** 143 app shared-logic checks, 68 bridge tests, 25 IPA build/static tests, 25 one-click/`--force-install` tests and 230 host tests in total; a real six-file demo package passed upstream `atomic_upgrade_p17.py --slot next --dry-run` (`ok=true`, 6 files); `opd_bridge.py --check` and the signed HTTP feed verified. **On-device `--no-apply` rehearsal passed on 2026-12-31** (signed feed and TOFU fingerprint matched, hwinfo shown, `/status` reached `dry_run`, app showed the dry-run-complete state; no reboot, no ADB/installer call, no p17 write). The kernel binary (`kernel-next.macho`, SHA-256 `02486c97…`, build `a37fbc5a-wakeindex02`) and the six-file Next bundle are still the **same v0.1.5/v0.1.1 artifacts**; ADT, runtime and vroot are still not shipped. The maintainer tablet's p17 is unchanged (v0.1.1 + the 219eddb runtime + the WeChat-fix ADT, p17 Next `7ec6ac0d…`); **v0.1.6 was not written to it** (only the OPD Update app was installed for the `--no-apply` rehearsal).
- **Tablet-updater boundaries:** the bridge is plain **trusted-LAN HTTP** (no TLS, no multi-user auth); the URL token and signed manifest are not transport encryption. Do not expose the port to the internet, do not share the token URL, and verify the `XXXX-XXXX-XXXX-XXXX` fingerprint on first contact. **The real ack → reboot → automatic host-write chain has NOT been hardware-verified**; the on-device `--no-apply` rehearsal is pending maintainer confirmation. After the host writes p17, a person must hold Vol-Up+Power and choose `iPadOS 27 → NEXT`; the app is not self-updating, does not replace AppSyncProbe, and cannot perform first-time p16/p17 installs. Use `--no-apply` first; treat the first real run as supervised maintenance with a p17 backup and logs.
- **Release 0.1.5 was the one-click install skill, WeChat-patch automation and external-device fix release.** It adds the agent-executable skill (`skills/opd2515-ipados27-install/`; v0.1.6 attaches it as `opd2515-ipados27-install-skill-0.1.6.zip`) and [docs/oneclick-install.md](docs/oneclick-install.md). Every skill build applies [patches/0004-wechat-8.0.81-text-fixups.patch](patches/0004-wechat-8.0.81-text-fixups.patch) to the iPadOS profile's `payload.text_fixups` (19→21 rules), extracts the ADT from `payload.img` and **fails before any device write if either WeChat rule is missing**. The Next bundle is **6 files** (adding the locally extracted `kernel-next.macho.vroot`) with 6/6 cold-read verification, and the skill fixes the four [issue #7](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/7) external-device findings: fresh-Data first-boot order around the `0061` marker (the kernel logic itself is unchanged), cross-machine kernel/UUID/vroot, the `daemons` build directory order, and the clean base-addon launchd plist cache / cross-toolchain CDHash handling. Release 0.1.4 recorded the WeChat fix and verified device state; 0.1.3 was a documentation and packaging refresh; 0.1.2 made the 0→1 installation guide direct; 0.1.1 restored the wake and LaunchServices index fixes lost in 0.1.0.
- v0.1.0's kernel (`07d7eb09…`) had lost the wake and LaunchServices index fixes during the AppleAuthStore rebuild. v0.1.1 restores both in source and binary, and the maintainer device has now booted the exact combined v0.1.1 binary on its NEXT slot (2026-12-30); the earlier hardware verification (three boots, two fully unplugged; wakeroll02) is documented in `docs/wakeroll02-verification.md`.
- **The kernel is not standalone.** It requires the matching AppleAuthStore runtime addon (`849b5af1…` with the 219eddb runtime) and owner trust (`cf109d3f…`). Those are device-specific, contain an `opd-debugd` token, and are intentionally **excluded** from this public release; the same applies to the ADT and vroot. Follow `INSTALL_FROM_ZERO.md` §6 to build the runtime locally; the v0.1.5/v0.1.6 skill rebuilds the kernel/ADT/vroot locally with a random `unique_chip_id` and applies the two WeChat `text_fixups` automatically, and expands the Next bundle to 6 files with 6/6 cold verification. Never reuse the prebuilt release kernel, another device's ADT or another build's vroot. Do not write the kernel to p17 without the matching runtime.
- **iPadOS source and Apple binaries must be assembled locally.** This release contains no Apple IPSW/OS images, XNU/UniXNU source trees, vendor firmware, runtime addons, p17 images or Data seeds. Never publish addons, trust caches, p17/p16 images/backups, tokens, account data, ECIDs/serials or full serial logs.
- **Bootloader unlock itself is the only precondition that references the original project** ([GuangYiDing/OPPO-Pad-Mini-macOS-Release](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/blob/a37fbc5ac46bce28b51e70884ec14977ab74fd40/docs/UNLOCK_AND_ROOT_GUIDE.md)). **Everything after BL unlock — GBL/root verification, p16 partitioning, SHNGROOT v2, local iPadOS assembly, patched kernel, AppleAuthStore runtime, p17 baseline and Next update — is now included directly in `INSTALL_FROM_ZERO.md` (§3.2–§8)**, with the reference projects and authors credited in §12. This project still ships no unlock tools, downgrade ROMs or vendor firmware and does not reproduce the unlock exploit steps. Only proceed on the owner's own device with explicit authorization. **Bootloader unlock and p16 partition creation remain manual even with the v0.1.5/v0.1.6 skill and updater**; the skill stops cleanly when p16 is missing, the bridge refuses fresh first-time devices until first boot is done, users must supply the official 24A446 IPSW, and the first boot needs a person present.
- **The v0.1.5 skill has not yet been end-to-end hardware-verified on a second clean device with a fresh IPSW, and the v0.1.6 real tablet-update chain (app ack → reboot → automatic host write → manual boot to NEXT) has not been hardware-verified either.** Their underlying build/upgrade commands come from the verified v0.1.1/v0.1.4 flow and the WeChat fixup/ADT was verified on the maintainer device; the updater's device `--no-apply` rehearsal passed on 2026-12-31 (no reboot, no p17 write), while its real chain remains unverified. Treat the first real run of either as a supervised maintenance operation with the p17 backup and full logs retained.
- App-compatibility status: [#4 WeChat launch crash](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/4) and [#5 Bilibili playback](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/5) are fixed and closed; [#6 Douyin](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/6) remains open (audio and first frame visible, then frozen). Community issues [#10 AirDrop](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/10) and [#11 multi-account FairPlay](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/11) also remain open and are not addressed in this release. QQ Speed download incompatibility and built-in Music playback failure are tracked in `docs/known-issues.md`.
- Never touch the Stable slot. Write p17 only under ColorOS root ADB, with a verified backup, per-file cold verification, `IDENTITY.BIN` check and full readback. Use `atomic_upgrade_p17.py --slot next`; do not use `--rotate-to-next`.
- Run `python3 tools/verify_release.py`, `python3 -B -m unittest discover -s tests -v` and `python3 tools/check_docs.py` first (the optional `tools/check_wake.py --fetch` needs network; on macOS `python3 tools/ios/OPDUpdate/run_crypto_selftest.py` runs the 143 app shared-logic checks; full host suite: 230 tests). Known boundaries: the v0.1.6 real tablet-update chain and the v0.1.5 second-device skill run are not yet hardware-verified (the v0.1.6 `--no-apply` rehearsal did pass); Douyin freezes on the first frame (#6); QQ Speed download reports device incompatibility; built-in Music does not play properly; a new App Store download after the persistent reboot, app updates, receipt persistence (`Code=5002` on some installs), long-term stability and unauthenticated/paid store flows are not yet verified.
- The kernel binary embeds local build-machine source paths (`/Users/...`, 2,449 occurrences); no token, account identifier or device identity was found in it. Rebuild from source with prefix mapping if a path-stripped kernel is required; do not edit this binary.
