# OPD2515 iPadOS 27 从 0 到 1 安装指南（Agent / 维护者执行版）

> 版本：**v0.1.6**（2026-12-31；OPD 更新 iPadOS App + Mac 安全桥接；内核二进制仍为 v0.1.1 的 172 补丁版本，v0.1.5 的一键安装 skill、微信 `0004` 自动化与 issue #7 修复保持不变）
> 目标设备：**OPPO Pad Mini（OPD2515 / OP6548L1，SM8845P，256 GB / 512 GB）**  
> 目标系统：**iPadOS 27.0.1（24A446）**  
> 目标结果：从原厂设备出发，完成解锁/Root/GBL、p16/p17 双系统、**本地组装**的 172 补丁内核与 AppleAuthStore 运行层，在 **Next 槽持久启动**，打通原生 App Store 登录、获取/购买、下载与安装。

> **发布状态说明（2026-12-31 凌晨）**：v0.1.6 为**平板更新交付**：新增原生 iPadOS App **OPD 更新**（`OPDUpdate-0.1.6.ipa`，`org.unixnu.opdupdate`，0.1.6 build 1；源码 `tools/ios/OPDUpdate/`）与 Mac 安全桥接 `skills/opd2515-ipados27-install/scripts/opd_bridge.py`，详见 [docs/tablet-updater.md](docs/tablet-updater.md)。App 只验签 ECDSA P-256 清单（首次 TOFU 核对指纹）、确认后经 `opd-debugd` `/v1/power` 重启到 ColorOS；**不写 p17、不接收更新包字节**。Mac 桥接在收到合法 ack 并核对 ColorOS ADB/型号/root/电量后，以 `install --mode next --confirm-write --force-install` 重放 one-click 引擎：备份 p17 → 写 NEXT → 6/6 冷读 → 回读；支持 `--check`、`--no-apply`、`--allow-reapply`。**主机已验证**：App 共享逻辑自测 **143 项**、桥接离线测试 **68 项**、IPA 构建/静态检查 **25 项**、`--force-install`/one-click **25 项**，全量主机测试 **230 项通过**；真实 6 文件 demo 包通过上游 `atomic_upgrade_p17.py --slot next --dry-run`（`ok=true`，6 文件）；`opd_bridge.py --check` 与签名 HTTP feed 验证通过。**真机 `--no-apply` 演练已通过（2026-12-31 维护者设备实测；签名 feed/TOFU 指纹/hwinfo/`dry_run` 状态，未重启、未写 p17）；真实 ack → 重启 → 自动写盘整链尚未实机验证**。内核二进制（`02486c97…`，172 补丁，构建号 `a37fbc5a-wakeindex02`）、6 文件 Next 包、219eddb 运行层与维护者 p17 均未改变（v0.1.6 未写入 p17，仅安装 App 做 `--no-apply` 演练；仍为 v0.1.1 + 219eddb + 微信修复 ADT，p17 `7ec6ac0d…`）。v0.1.5 的一键 skill、微信 `0004` 自动应用与 issue #7 修复继续有效（首次启动菜单默认 `STABLE`、写新 SHNGROOT 时手动选 `INIT` 一次；0061 内核逻辑未改）；公开发布包仍不包含 ADT、运行层、vroot 或 p17/p16 镜像。本版 skill 尚未在第二台干净设备 + 新 IPSW 上完成端到端硬件验证。

> **本指南直接包含 BL 解锁后的安装过程**：只有 **BL 解锁本身**（降级、部署 GBL、解锁 Bootloader、KernelSU Root 方法）需要参考原项目 `GuangYiDing/OPPO-Pad-Mini-macOS-Release` 的解锁教程；解锁/Root/GBL 就绪之后，从 GBL/Root 核验（§3.2）、p16 分区创建（§3.3）、iPadOS 资产与 SHNGROOT v2（§4）、172 补丁内核（§5）、AppleAuthStore 运行层（§6）到 Next 更新（§7）与验收（§8）**全部直接写在本指南内**，无需再跳转原项目。参考项目与作者致谢见 [§12](#12-参考项目与致谢)。

> [!WARNING]
> **OPD 更新已决定搁置（自下一版本起）**：v0.1.6 的 OPD 更新仍需要 Mac（构建**设备专属** 6 文件包 + Mac 桥接在 ColorOS 写 p17）；iPad App 只验签清单并请求重启，不写盘、不接收更新包字节。当前没有可单设备拉取的签名更新包与 iPadOS 签名 OTA 写盘服务，回到 `NEXT` 仍需手动启动菜单。下个版本不再发布或推荐 OPD 更新；v0.1.6 的 App、桥接与资产保留作历史（详见 [docs/tablet-updater.md](docs/tablet-updater.md)）。NEXT 更新请继续使用[一键安装 Agent Skill](docs/oneclick-install.md) 或本指南的 p17 升级流程。

> [!CAUTION]
> 这是非官方社区移植实验，不是 Apple / OPPO / Qualcomm 的官方流程。解锁、降级、改分区与写启动分区都可能导致**数据清空、保修失效、TEE/DRM 功能降级或设备无法启动**。请先完整备份个人数据，确认设备所有者本人在场并同意，仅使用本人 Apple ID 与有权使用的应用，并遵守所在地法律与 Apple 条款。风险由使用者自行承担。

> [!IMPORTANT]
> **发布包不包含 iPadOS 源码、Apple IPSW/DMG/OS 镜像、AppleAuthStore 运行层或任何厂商固件。** 凡涉及 iPadOS 源码、Apple 二进制与设备固件的步骤，必须由 Agent 在本机按照上游项目脚本**本地组装**；产物只留在本机，**不得进入公开仓库、Release 或聊天记录**。本指南只描述流程、约束与验收方法，不附带这些材料。

---

## 0. 交付边界：什么是公开的，什么必须本地组装

### 0.1 v0.1.6 发布包含

| 内容 | 位置 | 说明 |
|---|---|---|
| 重建并主机校验的内核 | `kernel/kernel-next.macho` | 172 补丁，构建号 `a37fbc5a-wakeindex02`，SHA-256 `02486c97…`；与 v0.1.1 相同；**不能单独刷入**；v0.1.1 二进制已在维护者设备 NEXT 实机启动 |
| 项目总览、Agent 指南与本指南 | `README.md`、`AGENT_README.md`、`INSTALL_FROM_ZERO.md` | 概览与导航、执行约束/Step 0–7、完整安装流程 |
| 版本、贡献与安全文档 | `CHANGELOG.md`、`CONTRIBUTING.md`、`SECURITY.md` | 发布历史、贡献与证据标准、安全与隐私边界 |
| 一键安装 Agent Skill | `skills/opd2515-ipados27-install/`（独立资产 `opd2515-ipados27-install-skill-0.1.6.zip`，含桥接） | 交给 Agent 执行的 0→1 流程：`SKILL.md`、一键引擎、补丁应用器、AppleAuthStore 构建辅助、安全/排障参考；详见 [docs/oneclick-install.md](docs/oneclick-install.md) |
| **OPD 更新 iPadOS App**（v0.1.6） | Release 独立资产 `OPDUpdate-0.1.6.ipa`；包内 `dist/OPDUpdate-0.1.6.ipa`；源码 `tools/ios/OPDUpdate/` | 原生 App（`org.unixnu.opdupdate`，显示名 `OPD 更新`，版本 0.1.6 build 1，ad-hoc 4 KiB 页签名）：显示本机状态、拉取并验签清单（ECDSA P-256 + TOFU）、确认后通知 Mac 并调用 `opd-debugd` `/v1/power` 重启到 ColorOS；**不写 p17、不嵌 token、不收更新包字节**；详见 [docs/tablet-updater.md](docs/tablet-updater.md) |
| **Mac 安全桥接**（v0.1.6） | `skills/opd2515-ipados27-install/scripts/opd_bridge.py` | 校验本地 6 文件 `esp-update`；仅提供签名清单/状态/确认三个 JSON 路由；收到合法 ack 并检测 ColorOS ADB/型号/root/电量后，调用 one-click 引擎 `install --mode next --confirm-write --force-install` 备份 p17、写 NEXT、6/6 冷读与回读；`--check`/`--no-apply`/`--allow-reapply`；真实写盘整链未实机验证 |
| 文档索引与实测文档 | `docs/README.md`、`docs/` | 阅读路径、当前状态快照；`tablet-updater.md`、`oneclick-install.md`、`wechat-8.0.81.md`、`store-phase2.md`、`p17-persist.md`、`wakeroll02-verification.md` 等 |
| 源码补丁 | `patches/0001…0004`、`patches/xnu/0056…0061`、`patches/xnu/KeyStoreProbe-bootargs.diff` | 项目补丁、**微信 8.0.81 `text_fixups`（0004）**、XNU 增量补丁与构建期 boot args 修改 |
| 测试与全部公开工具 | `tests/`、`tools/`（含 `tools/ios/OPDUpdate/`） | 主机回归测试（含桥接、IPA 静态检查与文档检查）、离线校验、文档检查、运行层合并、只读检查工具与 App 源码/构建脚本 |
| 启动菜单参考 | `reference/unixnu.toml` | 已验证的 OPD2515 p17 菜单；不要直接套用到其他设备 |
| GitHub 模板与 CI | `.github/` | Issue 表单、PR 模板与 Host regression 工作流 |
| 来源与许可 | `UPSTREAM.md`、`upstreams.json`、`LICENSE` | 固定上游提交与许可 |

解压后先做离线自检（前三条不需要网络；详见发布包内 `README.md` / `AGENT_README.md`）：

```sh
python3 tools/verify_release.py
python3 -B -m unittest discover -s tests -v
python3 tools/check_docs.py
```

### 0.2 必须本地组装、不得进入发布包的内容

| 材料 | 本地来源 | 参考步骤 |
|---|---|---|
| iPadOS 27.0.1（24A446）IPSW、解密后的 OS/SystemOS、VROOT01、SHNGROOT v2、Data seed | Apple 官方 IPSW；上游脚本本地解密/组装 | 上游 flasher `references/asset-extraction.md`、`BUILD_FROM_SOURCE.md` |
| OPD2515 硬件固件（GPU/Wi-Fi/视频/传感器校准） | 从**自己的**已 Root 平板只读提取 | `extract_vendor_fw.py` |
| 上游源码（OPPO-Pad-Mini-macOS-Release、UniXNU、AdrenoMetal、GopFramebuffer、SoftwareAES、XnuPrelink 等） | 按固定 commit 克隆并打上游 Build #51.7 纯文本补丁 | `apply_build50_patches.py`、`BUILD_FROM_SOURCE.md` |
| AppleAuthStore 4 KiB 产物（compat、anisetted、nacd、sapd） | 从公开 fork/PR 源码本地交叉编译 | 本指南 §6、fork `opd2515-phase2` |
| Apple Music FP 引擎（`libCoreFP.so`、`libstoreapi.so`）、`AOSKit_x86_64.zlib`、`GKCentralCache.momd` | 由 fork 脚本从 Apple 官方分发包/APK 拉取，或从自己本地的 24A446 OS 镜像提取 | 本指南 §6 |
| 运行层 `gpuaddon`、`trustcache` | 由本地基准运行层与本地 AppleAuthStore 产物合并；含设备专属 `opd-debugd` token | `tools/build_auth_runtime.py` |
| p16/p17 镜像、p17/p16 备份、`IDENTITY.BIN`、`opd-debugd` token | 本机生成或备份 | 本指南 §4、§7 |
| 账号、密码、验证码、Cookie、DSID、ECID、序列号、`store_guid` 具体值、完整串口日志 | 设备与账号自身 | 永不公开 |

> **关于 iPadOS 源码**：本仓库的公开补丁只覆盖本项目增量（显示唤醒、应用索引、AppleAuthStore 注入/挂载/csops/vmm-hide/JetPackCache 等）。完整的 166 补丁基线、XNU/UniXNU 源码树、Apple 24A446 镜像与私有组件都必须由 Agent 在本地通过上游项目重建。这部分**不会出现在发布包中，也不应被上传**。

### 0.3 关键版本与哈希（v0.1.6 平板更新 / v0.1.1 内核 + 微信修复 ADT）

| 项 | 值 |
|---|---|
| 内核 | `kernel/kernel-next.macho`，97,271,808 B，SHA-256 `02486c9729ad78137c278e7cfe71fbede8cf7aead54997471995baf3cf5ff5c1` |
| 内核构建号 / 补丁数 | `a37fbc5a-wakeindex02` / 172（166 基线 + 0056–0061） |
| 内核 ADT（微信修复） | `82df2c4c9bb009b81d289e3585d8bd9c120d78b186af26f8b3db14f20819f1ae`（24,908 B；`/chosen/text-fixups` 1222 B / 21 条；写入 Next 槽，vroot 保持 `73d974be…`；含本机 `unique-chip-id`，不随公开包发布） |
| Next 运行层 addon | `849b5af11c01d7b02c073cd464f4fa97e0460f7fb4abbd1bd29cdda15879715b`（37,921,296 B，219eddb 运行层） |
| Next 运行层 trustcache | `cf109d3ff9e8b4910c050f4149e319aa7989e7740dc4a03b7565cd47fe447662`（89,800 B，219eddb 运行层） |
| 已验证 p17（当前设备，v0.1.1 + 微信修复 ADT） | `7ec6ac0d869ffedf4f1e3a79bba6f4de2aa2ad29d2eb5923f74eca3eaecb0d52` |
| 回滚备份 p17（v0.1.1 旧 ADT） | `deb6abb1df44bfc0db0388833e47505e8a54ea352a1fe3448dbde64609ec6969`（`artifacts/p17-v011-before-video2.img`；仅维护者设备） |
| 启动菜单参考 | `reference/unixnu.toml`，SHA-256 `47478ce34a2f5d86c2fc378efc2f6087c3650dff9ac1a81a0ba3ab19df3bef01` |
| **OPD 更新 IPA（v0.1.6）** | Release 资产 `OPDUpdate-0.1.6.ipa`（包内 `dist/OPDUpdate-0.1.6.ipa`）；343,982 B；SHA-256 `1740a5024999c08c397edbf2bbacaa67689e74766d1a0ba7201b47b720ecb3ff`；CDHash `fe0609a3ce80af95a2d9fc7337b59ccb3e03668c`；`arm64e`、ad-hoc、`Page size=4096`、entitlements ORGUNIXNU + `get-task-allow`；`codesign --verify --strict --deep` 通过；不含 token/私钥/ADT/更新包字节 |
| **桥接脚本（v0.1.6）** | `skills/opd2515-ipados27-install/scripts/opd_bridge.py`（SHA-256 见 `manifest.json`）；运行时在 `<state-dir>/bridge/` 生成 token 与 P-256 密钥，均只留在本机、不随发布 |

> 这些 p17 整盘哈希只适用于维护者这台设备。其他设备的 `IDENTITY.BIN`、数据卷与 FAT 元数据不同，整盘哈希必然不同；不要把哈希套用到别的设备或从本发布重建整盘 p17。v0.1.6 没有写入维护者设备的 p17（仅安装 App 做 `--no-apply` 演练），以上内核/ADT/addon/trust/vroot/p17 哈希与 v0.1.5 相同。

### 0.4 一键安装 Agent Skill 与平板更新桥接（v0.1.5 新增 skill；v0.1.6 扩展）

把 [skills/opd2515-ipados27-install/SKILL.md](skills/opd2515-ipados27-install/SKILL.md) 交给 Agent，即可按下面的单命令入口执行。Skill 把本指南 §4–§8 的宿主侧构建与 p17 写入整理为可续跑阶段：

```sh
python3 skills/opd2515-ipados27-install/scripts/opd2515_oneclick_install.py doctor --device
python3 skills/opd2515-ipados27-install/scripts/opd2515_oneclick_install.py run \
  --ipsw /path/to/iPadOS_27.0.1_24A446_Restore.ipsw \
  --confirm-write
```

- **已有 p17**：`run --confirm-write` 自动完成 bootstrap → prepare → runtime → patches（含 0004）→ build（172 补丁内核 + ADT/vroot）→ auth（AppleAuthStore 4K）→ package（6 文件）→ 备份 p17 → Next 原子升级 → 本地/回读校验；Stable 不动。
- **首次安装（p16 已存在、无 p17）**：加 `--allow-p16-write --confirm-write`。Skill 先用 Build #51.7 基线安装 p17（Stable/Next 均基线）；首次启动菜单**默认 STABLE**、不默认 NEXT；写新 SHNGROOT 时另含一次性 `INIT` 条目，用户需手动选择 INIT 一次，避免无人值守重启反复触发 `data-reset=1`。完成首次启动并回 ColorOS 后运行 `run --first-boot-done --confirm-write`，才升级 Next。
- **不写设备**：去掉 `--confirm-write` 即只做宿主构建与包校验。`--until <stage>` 可停在任何阶段；`status --json` 显示状态与下一步。
- **微信修复自动进入构建**：`patches/0004-wechat-8.0.81-text-fixups.patch` 由 `apply_lab_patches.py` 幂等应用；`build` 阶段从 `payload.img` 提取 ADT 并断言两条规则，缺失即失败。手工执行 §5.5 仍可用，但不再是唯一途径。
- **机器与状态**：默认工作区 `~/opd2515-work`，状态/日志/备份/独立 release 缓存 `~/opd2515-oneclick/`，可用 `--work` / `--state-dir` 覆盖。日志在 `logs/`，p17 备份在 `backups/`。
- **仍未自动化的前置**：BL 解锁与 p16 分区创建（§3.3）仍须按原项目/本指南人工完成；p16 缺失时 `prepare` 会明确停止，建好后重跑即可。详见 [docs/oneclick-install.md](docs/oneclick-install.md) 与 [references/first-time-p16.md](skills/opd2515-ipados27-install/references/first-time-p16.md)。
- **独立 skill zip**：Release 资产 `opd2515-ipados27-install-skill-0.1.6.zip` 可单独下载交给 Agent（含 `opd_bridge.py`）；其 `release.json` 固定匹配 release tarball 的 URL 与 SHA-256，并含 `tablet_updater` 元数据。

#### OPD 更新 App + Mac 安全桥接（v0.1.6，可选）

适用于**已有 p17、已完成首次启动**的设备。App 只负责验签、确认与通知重启；写盘仍由 Mac 上的同一套 one-click 引擎完成（`install --mode next --confirm-write --force-install`）。完整说明、安全模型与排障见 [docs/tablet-updater.md](docs/tablet-updater.md)。

```sh
# 1) 只构建/校验 6 文件包，不写设备（不要加 --confirm-write）
python3 skills/opd2515-ipados27-install/scripts/opd2515_oneclick_install.py run \
  --ipsw /path/to/iPadOS_27.0.1_24A446_Restore.ipsw

# 2) 只读预检（不启动 HTTP、不写盘）
python3 skills/opd2515-ipados27-install/scripts/opd_bridge.py --check

# 3) 演练：ack 返回 dry_run=true / reboot=false；不调用 ADB、不写盘、不重启
python3 skills/opd2515-ipados27-install/scripts/opd_bridge.py --no-apply

# 4) 真实模式（首次真实运行须机主在场监督；先读验证表与边界）
python3 skills/opd2515-ipados27-install/scripts/opd_bridge.py
```

- **iPad 端**：安装 `OPDUpdate-0.1.6.ipa`（AppSync / `unixnu-appinst`），打开 **OPD 更新** 并允许本地网络（首次局域网请求会触发系统权限；允许后如检查未继续再点“保存并检查”）；粘贴桥接打印的 feed URL（含 token，**勿分享**）；“保存并检查” → 首次核对 `XXXX-XXXX-XXXX-XXXX` 指纹 → 信任；“一键拉取并更新”（演练模式为“演练：模拟拉取”）。
- **边界**：桥接是受信任家庭局域网 HTTP（无 TLS）；更新包字节始终留在 Mac；App **不写 p17**，只调用 `/v1/hwinfo` 与 `/v1/power`；**真机 `--no-apply` 演练已通过（未写盘、未重启）；真实 ack → 重启 → 自动写盘整链尚未实机验证**；Mac 写入后必须**手动**在启动菜单选 `iPadOS 27 → NEXT`；App 不自更新、不替代 AppSyncProbe；首次 p16/p17 安装与 `INIT`/`STABLE` 首次启动仍按本指南人工完成；`failed`/`timeout`/`applied` 后需重启桥接开始新会话（`--allow-reapply` 才允许重放已应用的同包）。

---

## 1. 全流程总览与路线选择

```text
[S0] ColorOS 16.0.8.310 + 部署 GBL + 解锁 BL + Root
      └─ 仅 BL 解锁前置参考原项目 GuangYiDing/OPPO-Pad-Mini-macOS-Release（§3.1）
[S1] p16 unixnu 分区、SHNGROOT v2、SHNGDATA 数据种子
      ├─ BL 解锁后核验 GBL/Root（§3.2）
      ├─ p16 分区创建：命令直接写在 §3.3（参考原项目第 2 步）
      └─ iPadOS SHNGROOT v2 + Data 种子：直接写在 §4.5（本地从官方 24A446 IPSW 组装）
[S2] 本地构建 Build #51.7 基线内核/运行层/启动镜像（§4）
[S3] 安装 p17（Stable + Next 均基线），首启初始化数据卷（§4.6）
[S4] 应用本项目补丁（0001 + 0002 + XNU 0056–0061 + KeyStoreProbe + 微信 0004），重建 172 补丁内核（§5）
[S5] 本地构建 AppleAuthStore 4 KiB 产物并合并运行层/trust（§6）
[S6] 组装 6 文件 Next 更新包（含 vroot），用原子升级写入 p17 Next（Stable 不动）（§7）
[S7] 启动 Next，验收 App Store、登录、下载/安装与两项修复（§8）
```

> **想少敲命令？** v0.1.5 起推荐直接把 [一键安装 skill](docs/oneclick-install.md) 交给 Agent；它按上表自动执行 S2–S7（首次 p17 会先做基线 S2/S3 再升级），并强制校验微信 0004。已有 p17 且首次启动完成的设备，还可在 [OPD 更新 App + Mac 安全桥接](docs/tablet-updater.md) 中由 iPad 确认更新（真机 `--no-apply` 演练已通过；真实写盘整链尚未实机验证，先 `--no-apply` 演练）。下面各节仍是完整、可手工复核的权威步骤。

### 路线选择

| 设备当前状态 | 应走路线 |
|---|---|
| 全新/未解锁 OPD2515 | **S0 → S7**。S0 的 BL 解锁前置按原项目教程；解锁后的 S1–S7 全部直接按本指南执行。 |
| 已解锁/Root/GBL，已有 p16 `unixnu`（含足够空间）但未装 p17 | **S1（SHNGROOT/数据种子）→ S7** |
| 已装好 p17 基线与 Stable 回退（例如本仓库此前设备） | **S4 → S7**；跳过重分区，只更新 Next。 |
| 已运行 v0.1.0 内核（`07d7eb09…`） | **S4 → S7**；v0.1.0 内核丢失了唤醒与索引修复，应升级到 v0.1.1。 |
| 想交给 Agent 从空宿主机自动跑通 | **直接使用 [一键安装 skill](docs/oneclick-install.md)**；BL 解锁与 p16 创建仍人工，其余由 skill 执行。 |
| 已有 p17，想在 iPad 上确认更新 NEXT（v0.1.6） | 先用 skill 构建/校验 6 文件包（不加 `--confirm-write`）→ `opd_bridge.py --check` → `--no-apply` 演练 → 真实模式 + OPD 更新 App；真机 `--no-apply` 演练已通过（未写盘/未重启）；**真实 ack → 重启 → 自动写盘整链尚未实机验证**，详见 [docs/tablet-updater.md](docs/tablet-updater.md)。 |

> **推荐安全配置**：先安装上游 Build #51.7 基线到 p17 的两个槽，保留 Stable 为基线回退；再用本指南把 **Next** 升级为 172 补丁内核 + AppleAuthStore 运行层。**不要**把未经测试的二进制写进 Stable，也不要修改 GPT/loader/p16 根与数据卷头/ColorOS。

---

## 2. 前置条件与验收门

### 2.1 设备与状态检查（在 ColorOS，Root ADB）

```sh
adb devices
adb -d shell 'getprop ro.product.model; getprop ro.product.device; getprop ro.boot.flash.locked; getprop ro.boot.verifiedbootstate; getprop ro.boot.slot_suffix'
adb -d shell 'su -c "id; blockdev --getss /dev/block/sda; sgdisk --info=16 /dev/block/sda; sgdisk --info=17 /dev/block/sda"'
```

必须满足：

- 型号 `OPD2515`，device `OP6548L1`（其他型号停止）。
- `ro.boot.flash.locked=0`，`ro.boot.verifiedbootstate=orange`。
- `su -c id` 返回 `uid=0(root)`。
- 逻辑扇区 `4096`。
- 若已有 p16：名称为 `unixnu`，有足够空间（`setup_dualboot_p17.py` 会在尾部再缩小 512 MiB）；若 p16 不存在，先执行 §3.3 的 p16 创建步骤。
- 若已有 p17：名称为 `unixnu_esp`，GPT 类型必须为 `0700`（禁止 `EF00`）。

GBL Fastboot 检查（需要时）：

1. 关机，按住 **音量上 + 电源**，看到 `Entering Boot Menu` 松开，等 3 秒。
2. 选择 `Enter Fastboot` → 屏幕显示 `FASTBOOT MODE`。
3. 电脑运行：

```sh
fastboot devices
fastboot getvar product    # 必须是 canoe
```

> **禁止** `adb reboot bootloader` 或电源+音量下进入原厂 ABL Fastboot（`product` 不是 `canoe`，不能启动 UniXNU）。RAM 测试只用 `fastboot boot`，**绝不 `fastboot flash`**。日常升级与安装 p17 走 ColorOS Root ADB，不需要 Fastboot。

### 2.2 宿主机要求

- Apple Silicon Mac（macOS 15+），完整 Xcode，`xcode-select -s /Applications/Xcode.app`。
- 首次构建预留 **≥ 55 GiB** 磁盘；设备电量建议 ≥ 50%，稳定 USB-C 数据线。
- Python 3.11+（上游构建用 `python@3.12`），LLVM/lld、`zstd`、`mtools`、`dtc`、`cmake`、`unifdef`、`android-platform-tools`、`blacktop/tap/ipsw`、`bison`、`glslang`、`shaderc`、`spirv-tools`、`meson`、`ninja`；首次构建 AdrenoMetal 还需 Rust 1.98.0 + `rust-src`。上游完整命令：

```sh
brew install python@3.12 llvm lld zstd mtools dtc cmake unifdef android-platform-tools blacktop/tap/ipsw bison glslang shaderc spirv-tools meson ninja
rustup toolchain install 1.98.0 --profile minimal --component rust-src
export PATH="/opt/homebrew/opt/python@3.12/bin:/opt/homebrew/opt/llvm/bin:$PATH"
```

- Apple Silicon Mac 首次连接 Android/GBL 设备时，如弹出 “Allow accessory to connect?” 请允许；否则 `adb devices`/`fastboot devices` 为空。

### 2.3 备份与隐私门

- 完整备份个人数据（解锁/降级会清空数据）。
- 对任何写盘动作先只读备份；p17 完整备份与 `backup_device.py` 的 4 项底层备份都只留在本机。
- 不把 `backup-*`、`vendor-fw-*`、`inputs/`、`local-ipados27-kit/`、`esp-update/`、`shngroot-*.img`、运行层、token、日志或截图提交/上传/发送。

---

## 3. BL 解锁后：GBL / Root 核验与 p16 分区

> **分工说明**：**BL 解锁本身**（降级到 ColorOS 16.0.8.310、部署 GBL、解锁 Bootloader、KernelSU Root）只参考原项目 [GuangYiDing/OPPO-Pad-Mini-macOS-Release](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/blob/a37fbc5ac46bce28b51e70884ec14977ab74fd40/docs/UNLOCK_AND_ROOT_GUIDE.md)；**BL 解锁/Root/GBL 就绪后的安装过程全部直接写在本指南**（§3.2 起：GBL/Root 核验 → p16 分区 → iPadOS 资产与 SHNGROOT → 基线 p17 → 172 补丁内核 → AppleAuthStore → Next 更新 → 验收/回滚），不再要求 Agent 跳转原项目文档。原项目作者与上游作者致谢见 [§12](#12-参考项目与致谢)。

**本仓库与发布包不提供 BL 解锁工具、降级 ROM、提权模块或第三方闭源工具，也不复制绕过官方校验的操作步骤。** 若设备尚未解锁，请先按原项目教程完成；只有解锁、Root、GBL 都就绪后才继续 §3.2。

### 3.1 唯一需要参考的原项目（BL 解锁前置）

- 解锁 / 降级 / GBL / KernelSU Root 教程：[UNLOCK_AND_ROOT_GUIDE.md](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/blob/a37fbc5ac46bce28b51e70884ec14977ab74fd40/docs/UNLOCK_AND_ROOT_GUIDE.md)
- 原项目从零安装总览：[FIRST_TIME_INSTALL.md](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/blob/a37fbc5ac46bce28b51e70884ec14977ab74fd40/docs/FIRST_TIME_INSTALL.md)（本指南 §3.3 的 p16 分区命令即参考其第 2 步；但**不要**照搬其 macOS SHNGROOT 步骤，iPadOS 的 SHNGROOT v2 在 §4.5 构建）
- 原教程列出的上游参考（请从原项目页面获取最新链接并自行核对许可/风险）：`ByteJuno/OPPO-Pad-Mini-Root-Research`、`gbl_root_canoe`（ditvelo / SuperTurtleDev 等）、`koaaN/x9u-preload-builder`、`tiann/KernelSU`、ColorOS 助手。

原项目教程覆盖：ColorOS 17 → `OPD2515_16.0.8.310(CN01)` 降级、临时提权、12 分区备份、部署 GBL、解锁 Bootloader（会清空数据）、KernelSU 3.3.0 LKM 永久 Root，以及官方降级通道现状。**以上 BL 解锁前置不在本指南复制；完成后继续 §3.2。**

### 3.2 BL 解锁后硬门（ColorOS Root ADB）

```sh
adb devices
adb -d shell 'getprop ro.product.model; getprop ro.product.device; getprop ro.boot.flash.locked; getprop ro.boot.verifiedbootstate; getprop ro.boot.slot_suffix; id'
adb -d shell 'su -c "id; blockdev --getss /dev/block/sda; sgdisk --info=16 /dev/block/sda; sgdisk --info=17 /dev/block/sda"'
```

必须满足：`OPD2515 / OP6548L1`；`ro.boot.flash.locked=0`；`ro.boot.verifiedbootstate=orange`；`su -c id` 为 `uid=0(root)`；`blockdev --getss /dev/block/sda` 为 `4096`。

GBL Fastboot 核验（需要时）：关机 → 按住**音量上 + 电源** → 看到 `Entering Boot Menu` 松开 → 等 3 秒 → 选 `Enter Fastboot` → 电脑执行：

```sh
fastboot devices
fastboot getvar product    # 必须是 canoe
```

**禁止** `adb reboot bootloader`、电源+音量下进入原厂 ABL Fastboot。原项目红线同样适用：不照抄 `_a/_b` 槽位；不混用 `ABL_normal` 版本；不触碰 `Unlock Critical`、`Lock Device`、`Write DeviceInfo`、`ARB Tools`；解锁/降级会清空数据，2FA/TOTP、照片、聊天记录必须先备份。

不满足以上任一条件：停止，回 §3.1 原项目完成 BL 解锁/GBL/Root。

### 3.3 创建 p16 unixnu 分区（仅当不存在时，高危）

> 若 `sgdisk --info=16 /dev/block/sda` 已存在名为 `unixnu` 的分区且容量达标（见下表），**跳过 §3.3**，直接做 §3.4 与 §4。  
> 本节会修改 LUN0 GPT、在线缩小 Android `userdata`，属高危操作；必须先完整备份个人数据、电量 ≥ 50%、使用稳定数据线。流程与命令参考原项目 `FIRST_TIME_INSTALL.md` 第 2 步及 UniXNU `scripts/dual_sys/{gpt.py,f2fs-shrink.c}`；`gpt.py`/`f2fs-shrink.c` 可从 §4.2 的 `<WORK>/work/UniXNU/scripts/dual_sys/` 取得，亦可先完成 §4.1–4.2 再回来执行本节。

| 机型 | 推荐 Data 种子 | p15 userdata（Android 剩余） | p16 unixnu | p16 严格下限 |
|---|---:|---:|---:|---:|
| 12+512 GB | `306 GiB` | ~129.59 GiB | **328.00 GiB** | 327.01 GiB |
| 12+256 GB（优先） | `128 GiB` | ~69 GiB | **150.00 GiB** | 149.004 GiB |
| 12+256 GB（均衡） | `96 GiB` | ~101 GiB | **118.00 GiB** | 117.003 GiB |
| 12+256 GB（轻量） | `64 GiB` | ~133 GiB | **86.00 GiB** | 85.002 GiB |

p16 之后还要在尾部再缩 512 MiB 给 p17（`setup_dualboot_p17.py` 执行），上表已预留。

#### 3.3.1 备份原始 GPT（ColorOS Root ADB）

```sh
mkdir -p backup-gpt-orig
adb -d shell 'su -c "
  dd if=/dev/block/sda of=/data/local/tmp/sda-gpt-primary.orig bs=4096 count=6
  LAST_LBA=\$(( \$(blockdev --getsize64 /dev/block/sda) / 4096 ))
  dd if=/dev/block/sda of=/data/local/tmp/sda-gpt-backup.orig bs=4096 skip=\$((LAST_LBA - 5)) count=5
  blockdev --getsize64 /dev/block/sda
  blockdev --getsize64 /dev/block/by-name/userdata
"'
adb -d pull /data/local/tmp/sda-gpt-primary.orig backup-gpt-orig/
adb -d pull /data/local/tmp/sda-gpt-backup.orig  backup-gpt-orig/
shasum -a 256 backup-gpt-orig/* > backup-gpt-orig/SHA256SUMS.txt
```

记录 `blockdev --getsize64 /dev/block/sda` 为 `TOTAL_BYTES`。

#### 3.3.2 宿主机离线规划新 GPT（只读，0 写盘）

```sh
python3 - <<'PY'
import pathlib, sys
sys.path.insert(0, "<WORK>/work/UniXNU/scripts/dual_sys")  # 或原项目 work/UniXNU/scripts/dual_sys
from gpt import GPT, size_bytes

TOTAL_BYTES = 509272391680  # 替换为 3.3.1 实测值；256 GB 机型不同
SIZE_GIB    = "328"         # 512 GB 用 328；256 GB 用 150 / 118 / 86
sector = 4096
total_lba = TOTAL_BYTES // sector
primary = pathlib.Path("backup-gpt-orig/sda-gpt-primary.orig").read_bytes()
backup  = pathlib.Path("backup-gpt-orig/sda-gpt-backup.orig").read_bytes()
g = GPT(primary, backup, sector, total_lba)
new_p, new_b, layout = g.split(size_bytes(SIZE_GIB), userdata_index=15)
pathlib.Path("backup-gpt-orig/gpt-primary.after").write_bytes(new_p)
pathlib.Path("backup-gpt-orig/gpt-backup.after").write_bytes(new_b)
print("OLD_BYTES    =", layout["old_userdata_bytes"])
print("NEW_BYTES    =", layout["new_userdata_bytes"])
print("LIMIT_BLOCKS =", layout["new_userdata_bytes"] // 4096)
print("UNIXNU_BYTES =", layout["unixnu_bytes"])
print("UNIXNU_LBA   =", layout["unixnu_start"], "..", layout["unixnu_end"])
print("BACKUP_LBA   =", g.total - 1 - g.h["blocks"])
PY
```

记下 `OLD_BYTES`、`NEW_BYTES`、`LIMIT_BLOCKS`、`UNIXNU_BYTES`、`UNIXNU_LBA` 与 `BACKUP_LBA`。GPT 规划器保持 MBR、p1–p14 与 p15 起始 LBA/Type GUID/属性不变。

#### 3.3.3 在线收缩 F2FS（ColorOS Root ADB）

从 `<WORK>/work/UniXNU/scripts/dual_sys/f2fs-shrink.c` 静态编译 ARM64 版（Android NDK 或 musl 均可）：

> 下面命令中的 `<OLD_BYTES>`、`<OLD_BLOCKS>`、`<LIMIT_BLOCKS>`、`<BACKUP_LBA>` 是占位符，必须替换为 §3.3.1/§3.3.2 与 probe 的实测数值后再执行；不要原样复制。

```sh
aarch64-linux-android34-clang -O2 -static -o f2fs-shrink <WORK>/work/UniXNU/scripts/dual_sys/f2fs-shrink.c
adb -d push f2fs-shrink /data/local/tmp/f2fs-shrink
adb -d shell 'su -c "chmod 700 /data/local/tmp/f2fs-shrink && /data/local/tmp/f2fs-shrink probe /dev/block/by-name/userdata"'
```

确认 probe 的 `partition_bytes == OLD_BYTES`，记下 `blocks` 为 `OLD_BLOCKS`。然后执行在线缩容（数分钟，保持亮屏供电，勿操作大读写）：

```sh
adb -d shell 'su -c "/data/local/tmp/f2fs-shrink shrink /dev/block/by-name/userdata <OLD_BYTES> <OLD_BLOCKS> <LIMIT_BLOCKS>"'
adb -d shell 'su -c "/data/local/tmp/f2fs-shrink probe /dev/block/by-name/userdata"'
```

**写 GPT 前硬门**：probe 输出的新 `blocks * 4096 <= NEW_BYTES`（即 `blocks <= LIMIT_BLOCKS`）。不满足就严禁继续，用正确的 `LIMIT_BLOCKS` 重新缩容。

#### 3.3.4 先备后主提交 GPT、回读并立即重启

```sh
adb -d push backup-gpt-orig/gpt-primary.after /data/local/tmp/
adb -d push backup-gpt-orig/gpt-backup.after  /data/local/tmp/
shasum -a 256 backup-gpt-orig/gpt-primary.after backup-gpt-orig/gpt-backup.after
adb -d shell 'su -c "sha256sum /data/local/tmp/gpt-primary.after /data/local/tmp/gpt-backup.after"'
```

两端 SHA-256 必须逐字一致。然后提交（把 `BACKUP_LBA` 换成 3.3.2 输出；512 GB 通常 124334075，**不要照抄**）：

```sh
adb -d shell 'su -c "
set -eu
BACKUP_LBA=<BACKUP_LBA>
dd if=/dev/block/sda of=/data/local/tmp/p.cur bs=4096 count=6 2>/dev/null
dd if=/dev/block/sda of=/data/local/tmp/b.cur bs=4096 skip=\$BACKUP_LBA count=5 2>/dev/null
cmp /data/local/tmp/p.cur /data/local/tmp/sda-gpt-primary.orig
cmp /data/local/tmp/b.cur /data/local/tmp/sda-gpt-backup.orig
sync
dd if=/data/local/tmp/gpt-backup.after of=/dev/block/sda bs=4096 seek=\$BACKUP_LBA conv=notrunc
sync
dd if=/dev/block/sda of=/data/local/tmp/b.chk bs=4096 skip=\$BACKUP_LBA count=5 2>/dev/null
cmp /data/local/tmp/b.chk /data/local/tmp/gpt-backup.after
dd if=/data/local/tmp/gpt-primary.after of=/dev/block/sda bs=4096 seek=0 conv=notrunc
sync
dd if=/dev/block/sda of=/data/local/tmp/p.chk bs=4096 count=6 2>/dev/null
cmp /data/local/tmp/p.chk /data/local/tmp/gpt-primary.after
echo GPT_COMMIT_AND_READBACK_OK
"'
```

看到 `GPT_COMMIT_AND_READBACK_OK` 后**立刻重启**：

```sh
adb -d reboot
```

切勿 `umount /data`、`partprobe` 或 `blockdev --rereadpt`。任意 `cmp` 失败时不要重启，可用备份 GPT 按同样偏移 `dd` 还原后排查。

#### 3.3.5 重启回 ColorOS 后验收

```sh
adb -d shell 'su -c "
  ls -l /dev/block/by-name/unixnu
  blockdev --getsize64 /dev/block/by-name/userdata /dev/block/by-name/unixnu
  sgdisk --verify /dev/block/sda
  /data/local/tmp/f2fs-shrink probe /dev/block/by-name/userdata
"'
```

预期：`sgdisk --verify` 输出 `No problems found`；`unixnu` 指向 `/dev/block/sda16` 且容量 = `UNIXNU_BYTES`；F2FS `partition_bytes == NEW_BYTES` 且 `blocks * 4096 <= partition_bytes`。通过后进入 §4；p16 的 SHNGROOT/数据种子在 §4.5 写入。

### 3.4 进入 §4 前的总检查

- `OPD2515 / OP6548L1`，iPadOS 27.0.1（24A446）目标；
- BL 已解锁（`flash.locked=0`、`verifiedbootstate=orange`），Root 可用，GBL `product=canoe`（需要时）；
- p16 `unixnu` 已存在且有足够空间（§3.3 完成或原本已有）；
- 所有个人数据已备份；p16/p17 的写盘方案与回滚材料已准备。

---

## 4. 本地组装 iPadOS 27 资产与基线系统（不随发布）

> 本节所有源码、IPSW、固件、SHNGROOT 与启动镜像都在本机生成。对外只记录命令、结果与脱敏哈希；**不要上传产物**。

### 4.1 获取上游刷机项目（固定提交）

```sh
git clone https://github.com/aigogogo123/opd2515-ipados27-flasher.git "$HOME/opd2515-ipados27-flasher"
cd "$HOME/opd2515-ipados27-flasher"
git checkout f87ae55a6fc3d476d13d2828f30e204149156407
export FLASHER="$PWD"
export S="$FLASHER/skills/opd2515-ipados27-flasher/scripts"
python3 "$S/apply_build50_patches.py" --verify-only --json
```

期望离线校验 6 份 Build #51.7 补丁全部通过。详细说明见上游 [README](https://github.com/aigogogo123/opd2515-ipados27-flasher/blob/f87ae55a6fc3d476d13d2828f30e204149156407/README.md) 与 [BUILD_FROM_SOURCE.md](https://github.com/aigogogo123/opd2515-ipados27-flasher/blob/f87ae55a6fc3d476d13d2828f30e204149156407/skills/opd2515-ipados27-flasher/references/BUILD_FROM_SOURCE.md)。

### 4.2 克隆并打补丁到本地工作区

```sh
python3 "$S/apply_build50_patches.py" \
  --workspace "$HOME/opd2515-work" --clone --apply --json
```

这会克隆 6 个固定上游仓库（OPPO-Pad-Mini-macOS-Release、UniXNU、AdrenoMetal、GopFramebuffer、SoftwareAES、XnuPrelink）及 UniXNU 子模块，并原子应用 Build #51.7 的 6 份纯文本补丁。后续命令中 `<WORK>` 指该目录，`<release>` 指解压后的发布包根目录（含 `patches/`、`tools/`、`reference/`），`<flasher>` 指 §4.1 的 `$FLASHER` 目录；新开终端请重新设置这些变量。

### 4.3 提取自己设备的固件（只读）

在 ColorOS Root ADB 下：

```sh
python3 "$S/extract_vendor_fw.py" \
  --mode build --out "$HOME/opd2515-fw-build" --dry-run
python3 "$S/extract_vendor_fw.py" \
  --mode build --out "$HOME/opd2515-fw-build"
```

按上游 `BUILD_FROM_SOURCE.md` §Step 2 将 `gpu-firmware/`、`wifi-bdf/`、`vpu40_1v.mbn`、`sensors_registry.bin` 复制到 `<WORK>/inputs/...` 与 `<WORK>/vendor-fw-out/`。不同 ColorOS 小版本的 `gen80900_zap.mbn` 可能有不同签名，若 `build-opd2515-drivers.py` 报 pin 不匹配，按上游说明更新 `board/opd2515/configs/gpu-firmware.pins`。这些固件来自你自己的平板，**不得上传**。

### 4.4 配置工作区、拉取开源依赖与官方 IPSW

```sh
cd "$HOME/opd2515-work/work/UniXNU"
export PATH="/opt/homebrew/opt/python@3.12/bin:/opt/homebrew/opt/llvm/bin:$PATH"
unset SDKROOT

cat > unixnu.local.toml <<'EOF'
[build]
device = "../../board/opd2515"
clang_bin = "/opt/homebrew/opt/llvm/bin"
unique_chip_id = "0000000000000001"   # 换成你自己的 16 位 hex；不要复用维护者的值
EOF

./unixnu defconfig opd2515_ipados27_defconfig
./unixnu fetch
./unixnu ipsw fetch --ipsw /path/to/iPad17,1,iPad17,2,iPad17,3,iPad17,4_27.0.1_24A446_Restore.ipsw
```

- 官方 IPSW 从 Apple 获取，核对 build 为 `24A446`。`./unixnu ipsw fetch --ipsw <...>` 会按需提取成员；随后运行 `./unixnu runtime` / `./unixnu kernel` 时，工具会自动把 `OS` 与 `Cryptex1,SystemOS` 的 `.dmg.aea` 解密为原始 APFS 镜像并缓存到 `<WORK>/work/UniXNU/out/ipsw/24A446/`（本机为 `043-68950-668.dmg` 与 `043-69086-713.dmg`；AEA key 由 `ipsw` 工具获取，macOS 使用 `/usr/bin/aea` 解密）。如手动处理，参考上游 `references/asset-extraction.md`；确保解密后的原始 APFS 镜像位于该目录或 `--decrypted-dir` 指向的位置（脚本优先找 `OS.dmg` / `SystemOS.dmg`，也按文件字节数匹配）。`--vroot-dir` 使用 `./unixnu kernel` 生成的 VROOT01 目录，默认 `<WORK>/work/UniXNU/out/opd2515/ipados-27.0.1-24A446/opd2515_ipados27/tree/build/verified-root-24A446`（含 `OS/manifest.header.bin` 与 `SystemOS/manifest.header.bin`）。
- 如需由 Agent 从头 fetch 官方开源组件（XNU 等），使用 `./unixnu fetch`；不要从本发布包寻找这些源码。

### 4.5 构建基准运行层、SHNGROOT v2 与基线内核

以下命令在 `<WORK>/work/UniXNU`（即 `$HOME/opd2515-work/work/UniXNU`）执行；先按 §4.4 设置 `PATH` 并 `unset SDKROOT`。

#### 4.5.1 首次生成 Data 种子与基准运行层（只做一次）

1. 编辑 `<WORK>/board/opd2515/board.toml`：
   - 在 `[os_overrides."ipados-27.0.1-24A446".payload.runtime]` 临时把 `enabled = true`；
   - 设置 `data_gib`：**512 GB 机型 `306`；256 GB 机型 `128`（推荐）/ `96` / `64`**。它决定 `data.dbr` 的逻辑大小，必须与 §3.3 的 p16 大小配套（306→328 GiB、128→150 GiB、96→118 GiB、64→86 GiB）；
   - 在 `[components] include` 临时加入 `"AdrenoMetal"`，并确认 `patches/mesa` 链接存在（`ls -ld <WORK>/work/UniXNU/patches/mesa`）。
2. 运行首次 runtime 初始化（编译 Turnip/AdrenoMetal、收集 24A446 TrustCache、生成 Data 种子并绑定 Data UUID，耗时较长）：

```sh
./unixnu runtime --init-data
```

   产物在 `out/opd2515/ipados-27.0.1-24A446/opd2515_ipados27/runtime/`：`data.dbr` 已是所选容量的完整 `DBRDISK1` 种子（512 GB 实机为 306 GiB），另有 addon 与 owner trust。实际文件名以 `runtime/generated.json` 的 `data_ramdisk` / `gpu_addon` / `trust_cache` 为准（不同上游提交可能是 `appsync-addon.bin` 或 `gpuaddon.bin`）。
3. 完成后把 `board.toml` 的 `enabled` 改回 `false`，并从 `[components] include` 移除 `"AdrenoMetal"`（保留会导致后续 `./unixnu kernel` 请求 Adreno740）。
4. 在 `unixnu.local.toml` 的 `[build]` 段固定刚生成的三个路径（不要重建种子）：

```toml
owner_trust_cache = "<WORK>/work/UniXNU/out/opd2515/ipados-27.0.1-24A446/opd2515_ipados27/runtime/<generated trust>"
gpu_addon         = "<WORK>/work/UniXNU/out/opd2515/ipados-27.0.1-24A446/opd2515_ipados27/runtime/<generated addon>"
data_ramdisk      = "<WORK>/work/UniXNU/out/opd2515/ipados-27.0.1-24A446/opd2515_ipados27/runtime/data.dbr"
```

> **Data 种子说明**：`./unixnu runtime --init-data` 会直接按 `data_gib` 生成完整 `data.dbr`，此时**无需再 grow**。如果你使用的是上游 2 GiB 基础种子 `data-ram2g.dbr`，才需要 `grow_data_seed.py` 向上扩容：`python3 "$S/grow_data_seed.py" --mode inspect --base ./data-ram2g.dbr --json`、`--mode grow --base ./data-ram2g.dbr --out ./data-306g.dbr --gib 306`（256 GB 用 128/96/64），然后把 `data_ramdisk` 指向生成的 `.dbr`。**已有数据卷或已初始化种子绝不可缩小/替换**。

#### 4.5.2 构建基线内核与 payload

```sh
cd "$HOME/opd2515-work/work/UniXNU"
./unixnu kernel
./unixnu payload
```

内核构建会生成 VROOT01 头目录 `.../tree/build/verified-root-24A446/`（含 `OS/manifest.header.bin` 与 `SystemOS/manifest.header.bin`），并产出 `payload/payload.img`。

#### 4.5.3 构建并写入 iPadOS 27 `SHNGROOT v2`（仅当 p16 尚无 iPadOS SHNGROOT）

p16 分区本身由 §3.3 创建。以下命令先在宿主机生成镜像，再在 ColorOS Root ADB 下写入 p16；**只写 p16，不要碰 `userdata`/`efisp`**。

```sh
# 4a. 核对本地已解密的 OS/SystemOS 与 VROOT01 头（路径以实际构建输出为准）
DEC="$HOME/opd2515-work/work/UniXNU/out/ipsw/24A446"
VROOT="$HOME/opd2515-work/work/UniXNU/out/opd2515/ipados-27.0.1-24A446/opd2515_ipados27/tree/build/verified-root-24A446"
ls -lh "$DEC" "$VROOT/OS/manifest.header.bin" "$VROOT/SystemOS/manifest.header.bin"

# 4b. 构建 SHNGROOT v2（host-only；脚本拒绝直接写 /dev/*）
cd "$HOME/opd2515-work"
python3 "$S/extract_ipsw_ipados27.py" --mode build-shngroot \
  --decrypted-dir "$DEC" --vroot-dir "$VROOT" \
  --out ./shngroot-opd2515-24A446.img --dry-run
python3 "$S/extract_ipsw_ipados27.py" --mode build-shngroot \
  --decrypted-dir "$DEC" --vroot-dir "$VROOT" \
  --out ./shngroot-opd2515-24A446.img
# 记下 shngroot-opd2515-24A446.json 中的 manifest_sha256

# 4c. 在 ColorOS Root ADB 下写入 p16，并回读前 4 KiB manifest
adb -d shell 'su -c "ls -l /dev/block/by-name/unixnu && blockdev --getsize64 /dev/block/by-name/unixnu"'
adb exec-in "su -c 'dd of=/dev/block/by-name/unixnu bs=4194304 conv=fsync'" < ./shngroot-opd2515-24A446.img
adb exec-out "su -c 'dd if=/dev/block/by-name/unixnu bs=4096 count=1 2>/dev/null'" | shasum -a 256
```

回读 SHA-256 必须等于 JSON 中的 `manifest_sha256`（即 4096 B 的 SHNGROOT v2 manifest 哈希）。`build-shngroot` 会校验 VROOT01 镜像/表 SHA-256 与解密镜像大小，且只写主机文件。

> `setup_dualboot_p17.py` 假设 p16 `unixnu` 已存在且有空间，仅从 p16 尾部再缩 512 MiB 并创建/写入 p17；**p16 的创建已在 §3.3 直接给出，SHNGROOT v2 与 Data 种子已在 §4.5 直接给出**。

### 4.6 安装基线 p17（Stable + Next 都为基线）

先打包基线启动镜像并生成 `local-ipados27-kit`：

```sh
cd "$HOME/opd2515-work"
python3 scripts/pack_bootimg.py \
  --unixnu-efi releases/efi/UniXNU.efi \
  --payload work/UniXNU/out/opd2515/ipados-27.0.1-24A446/opd2515_ipados27/payload/payload.img \
  --darwinboot-efi releases/efi/DarwinBoot.efi \
  --no-identity-bin \
  --output out/opd2515-ipados27.img

S="${FLASHER:?请先按 §4.1 设置 FLASHER}/skills/opd2515-ipados27-flasher/scripts"
python3 "$S/extract_esp_kit.py" \
  --boot-img out/opd2515-ipados27.img --mode full-kit --out ./local-ipados27-kit
```

只读预检、备份、预演并安装 p17：

```sh
S="$FLASHER/skills/opd2515-ipados27-flasher/scripts"
python3 "$S/preflight_check.py" --json
python3 "$S/backup_device.py" --out ./opd2515-backup
python3 "$S/setup_dualboot_p17.py" --backup-dir ./opd2515-backup \
  --payload-dir ./local-ipados27-kit --unixnu-toml "<release>/reference/unixnu.toml" --dry-run
python3 "$S/setup_dualboot_p17.py" --backup-dir ./opd2515-backup \
  --payload-dir ./local-ipados27-kit --unixnu-toml "<release>/reference/unixnu.toml"
```

- 如果 Android 未暴露 `/dev/block/sda17`（`BLKRRPART EBUSY`），脚本会提示重启；重启后运行带 `--skip-partition --format-p17` 的第二阶段。
- 首次在全新空白 p16 上启动时，按上游 SKILL Workflow 2：需一次 `data-reset=1` 初始化 `SHNGDATA`（临时加一个一次性菜单项或临时参数，**只启动一次**，之后移除）。已经初始化过的数据卷不要加 `data-reset=1`。
- 完成后重启验证基线 Stable/Next 能进入 iPadOS；此时先不要安装账号或重要数据。

> **v0.1.5 first-time skill 流程**：`opd2515_oneclick_install.py` 会自动执行本节：生成 `unixnu-first-boot.toml`，**默认 `STABLE - iPadOS 27`**（绝不默认 NEXT）；写新 SHNGROOT 时另加入一次性 `INIT - iPadOS 27 (one-time data-reset=1)` 条目，由用户手动选择一次（不设为默认，避免无人值守重启重复 `data-reset=1`）；首次启动完成并回到 ColorOS 后才允许升级 Next。手工执行本节时也请保持这个顺序：先手动选择 INIT（仅当写入新 SHNGROOT）一次，再以 Stable（`appsync=0`）启动一次，产生 Data 与 `ls-store-rebuilt-4` 标记，再切 Next。否则可能在全新 Data 上触发 `0061` 的 `skipped precheck` / SpringBoard 循环（#7）。详见 [docs/oneclick-install.md](docs/oneclick-install.md)。

---

## 5. 应用本项目补丁并构建 172 补丁内核

> 这一步是本仓库相对上游 Build #51.7 的增量。**`./unixnu kernel` 每次都会从 feed 重新准备 XNU 源码并只应用 `series` 中的补丁**；不写进 `series` 的本地改动会在重建时丢失（v0.1.0 的唤醒/索引回归就是这样发生的）。务必逐项验证。

### 5.1 应用显示唤醒补丁（0001）

```sh
git -C "<WORK>" apply --check "<release>/patches/0001-display-wake.patch"
git -C "<WORK>" apply "<release>/patches/0001-display-wake.patch"
```

确认 `board/opd2515/package/Opd2515DpuProbe.cpp` 中：

```cpp
static void wakeBlFallbackAsync(thread_call_param_t, thread_call_param_t seqParam) {
    const uint32_t expectedSeq = static_cast<uint32_t>(reinterpret_cast<uintptr_t>(seqParam));
```

### 5.2 安装 XNU 补丁 0056–0061 并写入 series

```sh
X="<WORK>/board/opd2515/patches/xnu-ipados27"
cp "<release>/patches/xnu/0056-"*.patch "<release>/patches/xnu/0057-"*.patch \
   "<release>/patches/xnu/0058-"*.patch "<release>/patches/xnu/0059-"*.patch \
   "<release>/patches/xnu/0060-"*.patch "<release>/patches/xnu/0061-"*.patch "$X/"

SERIES="$X/series"
for p in 0056-opd2515-apple-auth-store-inject.patch \
         0057-opd2515-csops-entitlements-teamid.patch \
         0058-opd2515-vmm-hide-expand.patch \
         0059-opd2515-apple-auth-store-mount.patch \
         0060-opd2515-jetpack-cache-sandbox.patch \
         0061-opd2515-launchservices-index-rebuild.patch; do
  grep -qxF "$p" "$SERIES" || printf '%s\n' "$p" >> "$SERIES"
done
```

结束后 `series` 应在 `0055-opd2515-ipados27-cs-lazy-lock-shard.patch` 之后依次包含 `0056…0061`，且无重复。`0061` 的上下文依赖 `0047-opd2515-ipados27-runtime-perf-and-diag.patch`，不要改变顺序。

### 5.3 修改 `KeyStoreProbe.cpp` 的内置启动参数

应用补丁：

```sh
git -C "<WORK>" apply --check "<release>/patches/xnu/KeyStoreProbe-bootargs.diff"
git -C "<WORK>" apply "<release>/patches/xnu/KeyStoreProbe-bootargs.diff"
```

其作用是在 iPadOS 分支的 `PE_builtin_boot_args` 中加入 `ios-auth-compat=1 ios-store-compat=1 unixnu-fp-pager=1`，并把 iOS 的 `vmm-hide` 列表交给 0058；macOS 分支保持原样。如果不使用补丁，可手动修改 `board/opd2515/package/KeyStoreProbe.cpp`，但必须保留 macOS 分支原列表。

### 5.4 重建内核与 payload

```sh
cd "<WORK>/work/UniXNU"
export PATH="/opt/homebrew/opt/python@3.12/bin:/opt/homebrew/opt/llvm/bin:$PATH"
unset SDKROOT
export OPD_BUILD_ID=a37fbc5a-wakeindex02   # 可用自己的唯一后缀；不同 build id 会改变内核哈希
./unixnu kernel
./unixnu payload
```

- 发布参考内核构建号 `a37fbc5a-wakeindex02`，172 补丁，SHA-256 `02486c97…`。在另一台主机上因 build id、工具链路径等不同，重建产物哈希可以不同；应验证语义标记与功能，而不是强求字节相同。**不要在其他设备上直接刷入发布包里的预编译 `kernel/kernel-next.macho`**：构建流程会把源机独有的 `CONFIG_XNU_OWNER_DATA_VOLUME_UUID` 与 `unique_chip_id` 编进内核，跨机启动会报 `Failed to mount root device @IOKitBSDInit.cpp:1001`（#7）；请用你自己的 `unique_chip_id` / UUID 本地重编，并同时使用本地构建的 ADT 与 vroot。
- **补丁 `0061` 的启动前标记（全新 Data 尤其注意）**：`0061` 会先检查 `/private/var/ngpu/ls-store-rebuilt-4`；缺失时会打印 `[opd-index] skipped precheck` / `ls_status=-3`，跳过旧 `.csstore` 清理，在部分已有 Data 卷上会导致 SpringBoard 连续 `NSException` 崩溃并回 UniXNU（#7）。首次使用 Next 前，先用 **Build #51.7 基线 Stable（`appsync=0`）** 启动一次，让该标记产生，再切 Next；v0.1.5 的 [一键安装 skill](docs/oneclick-install.md) 已把这一顺序固化为首次流程。不要为绕过它而随意清空 Data 卷。
- 检查构建日志确认 172 个 patch 全部应用，特别是 `0061-opd2515-launchservices-index-rebuild.patch`。
- 对新内核做标记检查（应全部命中）：

```sh
KFILE="<WORK>/work/UniXNU/out/opd2515/ipados-27.0.1-24A446/opd2515_ipados27/kernel/kernel.macho"
python3 - "$KFILE" <<'PY'
import sys
d = open(sys.argv[1], 'rb').read()
need = [
    b'_csops_extract_teamid_from_blob', b'_csops_extract_xml_entitlement_string',
    b'_native_jetpack_cache_vnode_allowed', b'___mac_syscall.ios_auth_amfi',
    b'_exec_extract_strings.ios_auth_enabled', b'[apple-auth-store] lib mount',
    b'DYLD_INSERT_LIBRARIES=', b'ios-auth-compat=1', b'ios-store-compat=1',
    b'unixnu-fp-pager=1', b'[opd-index] scanned=', b'.opd-ls02-',
    b'[opd-files] present=', b'[opd-apps] union_stage=', b'[dpu] wake bl fallback',
]
missing = [m.decode() for m in need if m not in d]
print('kernel bytes:', len(d), 'missing:', missing)
assert not missing
PY
```

- 同时确认 `payload/payload.json` 中的 `kernel_sha256` 与本机内核一致，并记录新的 `adt_sha256`（v0.1.1 旧 ADT 为 `ef84e2bc…`；v0.1.4/v0.1.5 微信修复后的维护者 ADT 为 `82df2c4c…`，每次构建的 `random-seed` 不同，哈希以本次 `payload.json` 为准）。维护者设备的 `vroot` 仍为 `73d974be…`；**其他设备/重新构建时应从本次 `payload.img` 提取 `kernel-next.macho.vroot` 并随 Next 包一起写入**（§7.1），不要再假设 vroot 跨机相同。

### 5.5 微信 8.0.81 兼容性修复（v0.1.4 新增；v0.1.5 自动化）

> **v0.1.5 推荐路径**：使用 [一键安装 skill](docs/oneclick-install.md) 时，`patches/0004-wechat-8.0.81-text-fixups.patch` 会自动应用；`build` 阶段从 `payload.img` 提取 ADT 并断言两条规则，缺失即失败。手工执行本节的命令仍然有效，适合复核或自定义构建。`apply_lab_patches.py` 也可单独完成补丁应用与 `--check` 校验。

若目标设备要运行微信 8.0.81，需在 **iPadOS profile 的 `payload.text_fixups`** 中加入两条规则。原因、二进制定位与完整验证见 [微信 8.0.81 修复记录](docs/wechat-8.0.81.md)。

1. 在 `board.toml` 的 `os_overrides."ipados-27.0.1-24A446".payload.text_fixups` 末尾加入：

   ```toml
   # WeChat 8.0.81: 16 KiB trampoline template at file offset 0x16484000; adapt header for 4 KiB pages.
   "WeChat,16484000,cc2300d18c1140d1fe030daa8d0140f9,cc2300d18c0540d1fe030daa8d0140f9",
   "WeChat,16484010,ebff9f926b3140918c010b8a,8c7fff101f2003d51f2003d5",
   ```

   注意：`profiles.py` 对列表做整表替换，顶层 `/payload.text_fixups` 会被 iPadOS overrides 覆盖；只加顶层不会生效。
2. 重新执行 `./unixnu payload`（不重编内核二进制）。构建后检查：

   ```sh
   python3 - <<'PY'
   import json
   d = json.load(open('out/opd2515/ipados-27.0.1-24A446/opd2515_ipados27/payload/payload.json'))
   print(d['kernel_sha256'], d['adt_sha256'])
   PY
   mtype -i out/opd2515/ipados-27.0.1-24A446/opd2515_ipados27/payload/payload.img \
     ::/EFI/UniXNU/Payloads/kernel.macho.adt > /tmp/kernel.macho.adt
   strings /tmp/kernel.macho.adt | grep '^WeChat,'
   ```

   应看到两条 `WeChat,16484000/16484010` 规则；维护者构建的 `text-fixups` 表为 1222 B（21 条），ADT 为 `82df2c4c…`（你的 `unique-chip-id` / `random-seed` 不同，ADT 哈希会不同）。
3. 在 §7.1 的 Next 包中，用新 ADT 替换 `kernel-next.macho.adt` 并重算 `SHA256SUMS.txt`；内核、vroot 与运行层文件按 §7.1 的 6 文件清单配套。
4. 写入并启动 NEXT 后验证：`/chosen/text-fixups` 为 1222 B；串口出现
   `text-fixup: WeChat+0x16484000 (16 bytes) applied` 与 `text-fixup: WeChat+0x16484010 (12 bytes) applied`；
   微信 8.0.81 启动到扫码登录页且无新崩溃报告。第二阶段 Flutter MTLB 2.2 需要运行层已含
   `0100-air-optional-mtlb-extended-header.patch`（219eddb 运行层已包含）。

---

## 6. 本地构建 AppleAuthStore 4 KiB 运行层并合并

> AppleAuthStore 提供 App Store 的 iCloud/APNs/Anisette、Mescal/FairPlay 与原生商店链路。它包含 Apple 平台二进制与需要本地构建的组件，**不随本发布**。只使用设备所有者本人 Apple ID 与有权使用的应用。

### 6.1 获取源码分支

```sh
git clone -b opd2515-phase2 https://github.com/JeremyGeeker/AppleAuthStore.git AppleAuthStore
git -C AppleAuthStore checkout 808f30363e053c0cc85ffdbd89b9cb2bf82c053b
git -C AppleAuthStore log --oneline -3
```

该分支包含上游 [PR #12](https://github.com/UniXNU/AppleAuthStore/pull/12) 基线、两个主机兼容修正（`dfd3c72`）和 GUID 对齐修复（`808f303`，上游 [PR #13](https://github.com/UniXNU/AppleAuthStore/pull/13)，`b96fad0`）。也可以从 PR #13 分支应用本发布 `patches/0003-apple-auth-store-guid-align.patch`，但需自行补齐主机兼容修正。

### 6.2 构建 4 KiB 签名产物与主机测试

AppleAuthStore 的交叉编译脚本默认签名页大小是 16384；**OPD2515 iPadOS 27 内核是 4 KiB 页，必须使用 `--pagesize 4096`**。

```sh
cd AppleAuthStore
mkdir -p build/runtime-stage/bin build/runtime-stage/daemons build/runtime-stage/lib

python3 scripts/build-compat.py --output build/runtime-stage --pagesize 4096
python3 scripts/build-anisetted.py --output build/runtime-stage/bin/unixnu-anisetted --pagesize 4096 --sign
python3 nacd/scripts/build-nacd.py --output build/runtime-stage/bin/unixnu-nacd --pagesize 4096 --sign
python3 sapd/scripts/build-sapd.py --output build/runtime-stage/bin/unixnu-sapd --pagesize 4096 --sign

mkdir -p build/runtime-stage/daemons
cp anisetted/org.unixnu.anisetted.plist build/runtime-stage/daemons/
cp nacd/org.unixnu.nacd.plist build/runtime-stage/daemons/
cp sapd/org.unixnu.sapd.plist build/runtime-stage/daemons/
```

> `build-compat.py` 会重建 `build/runtime-stage`，因此 `daemons/` 目录必须在四个 `build-*.py` 之后、复制 plist 之前创建（#7 复现要点 3）。v0.1.5 的 `skills/opd2515-ipados27-install/scripts/auth_runtime.py` 已按此顺序自动执行。

拉取 FairPlay 引擎（本地缓存/本地构建，不公开分发）：

```sh
python3 sapd/scripts/fetch-fp-engines.py --cache-dir .cache/fp-engines \
  --output build/runtime-stage/bin/unixnu-fp-engines
python3 sapd/scripts/fetch-aoskit.py --cache-dir .cache/aoskit \
  --output build/runtime-stage/bin/unixnu-fp-engines
```

将本机 24A446 OS 镜像（本地解密后的 dmg）中的 `/usr/libexec/GKCentralCache.momd` 复制到：

```sh
cp -R <path-to-decrypted-OS>/usr/libexec/GKCentralCache.momd \
  build/runtime-stage/bin/GKCentralCache.momd
```

AppleAuthStore 自身的主机测试（在 **AppleAuthStore 源码目录**执行，不是本发布包的 `tests/`；上游 README 列出；按需安装 OpenSSL 3、MbedTLS 3.6.2、`pkg-config`；`test_fpdec_crypto` 需 `-Wno-unused-function`）：

```sh
clang -std=c11 -Wall -Wextra -Werror -fsanitize=address,undefined tests/test_anisetted_http.c -o /tmp/t1 && /tmp/t1
clang -std=c11 -Wall -Wextra -Werror -fsanitize=address,undefined tests/test_absinthe_nac.c sapd/absinthe_nac.c -o /tmp/t2 && /tmp/t2
clang -std=c11 -Wall -Wextra -Werror -fsanitize=address,undefined tests/test_fairplay_pager.c -o /tmp/t3 && /tmp/t3
clang -std=c11 -Wall -Wextra -Werror -Wno-unused-function -fsanitize=address,undefined -DUNIXNU_FPDEC_LIBRARY_ONLY tests/test_fpdec_crypto.c anisetted/fpdec.c -o /tmp/t4 && /tmp/t4
clang -std=c11 -Wall -Wextra -Werror -fsanitize=address,undefined tests/test_compat_policy.c -o /tmp/t5 && /tmp/t5
clang -fobjc-arc -Wall -Wextra -Werror -fsanitize=address,undefined -framework Foundation tests/test_fp_dead_xpc.m -o /tmp/t6 && /tmp/t6
python3 tests/test_fp_enroll_host.py --mbedtls-dir /path/to/mbedtls-3.6.2
clang++ -std=c++20 -Wall -Wextra -fsanitize=address,undefined tests/test_apns_zero_vm_host.cpp -lcrypto -lssl -o /tmp/t7 && /tmp/t7
```

核对四个产物的 CDHash（`codesign --display --verbose=4 <file>`）应与经验证的 4 KiB 构建一致：

| 产物 | 经验证 CDHash |
|---|---|
| `lib/libunixnu_apple_auth_store.dylib` | `fe54468104a458ab8f7b1c8aa473553b16cda9fe` |
| `bin/unixnu-anisetted` | `78b31e533da9ad363d1c99546a081592c30750c8` |
| `bin/unixnu-nacd` | `36e715380f4f8fa121b479ac0f94e346a1519318` |
| `bin/unixnu-sapd` | `5426e012a9973069df54d7146237cf4af3763d59` |

若不一致，先检查分支 commit、`--pagesize 4096` 与源码是否被改动。**跨工具链（例如不同 Xcode/macOS 版本）重建的 4 KiB 产物 CDHash 可能不同**；外部设备复测（#7）在 GitHub Actions `macos-26` / Xcode 26.6 下得到不同 CDHash，但 `codesign --verify --strict` 与 `Page size=4096` 通过、实机运行正常。确认签名与页大小后，可不加 `--require-verified-cdhashes` 合并；v0.1.5 的 `auth_runtime.py` 默认记录差异并验证签名/页大小，`--strict-cdhashes` 仅强制四个 AppleAuthStore 参考 CDHash。**launchd 合并缓存 CDHash 会随 base addon 的 launchd job 数变化**（纯净 base 715 jobs + 3 = 718，维护者含 `opd-debugd` 为 716 + 3 = 719），因此不纳入 strict 失败，只做记录。

### 6.3 准备基准运行层

- 从 §4.5 的 `./unixnu runtime --init-data` 输出取得基准 addon 与 owner trust；以 `runtime/generated.json` 的 `gpu_addon` / `trust_cache` 为准（本机基准为 `gpuaddon.bin` / `owner-trust.bundle`，不同上游提交也可能产出 `appsync-addon.bin`）。本机已验证的 AppleAuth 基准 addon/trust（含可选 `opd-debugd`）哈希为 `20e6bc7a…` / `71606eac…`；上游纯净构建可能不含 `opd-debugd`，哈希会不同，但合并流程相同。
- `opd-debugd` 是开发者 TCP 调试守护进程，**不是启动、App Store 或日常使用所必需**；不要把它暴露到公网或公开其 `.token`。

### 6.4 合并运行层与 owner trust

本发布提供泛化工具，输入全部来自本机：

```sh
cd "<release>"
RUNTIME="<WORK>/work/UniXNU/out/opd2515/ipados-27.0.1-24A446/opd2515_ipados27/runtime"
BASE_ADDON="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["gpu_addon"])' "$RUNTIME/generated.json")"
BASE_TRUST="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["trust_cache"])' "$RUNTIME/generated.json")"
python3 tools/build_auth_runtime.py \
  --base-addon "$BASE_ADDON" \
  --base-trust "$BASE_TRUST" \
  --auth-stage "<path>/AppleAuthStore/build/runtime-stage" \
  --unixnu "<WORK>/work/UniXNU" \
  --out-dir ./auth-runtime \
  --require-verified-cdhashes
```

工具会：向基准 launchd 缓存加入 3 个 AppleAuthStore daemon 并 4 KiB 签名；把 `lib/`、`bin/`、FP 引擎、`GKCentralCache.momd` 叠加到基准 addon；把 5 个 CDHash 追加为 1 个 owner trust 模块。产物在 `./auth-runtime/appsync-addon.bin` 与 `./auth-runtime/appsync-owner-trust.bundle`，元数据在 `build_auth_runtime.json`。

- 使用维护者当前已验证的 219eddb 基准运行时，输出应为 `849b5af1…` / `cf109d3f…`；旧 v0.1.0 基准为 `2174b0e0…` / `fd4dfc5f…`。使用不同的基准运行时（例如没有 `opd-debugd`）时，输出 addon/trust 哈希会不同，这是预期的。只要 4 个 AppleAuthStore CDHash 与 launchd 新缓存 CDHash 正确加入 trust，即可用于你自己的设备。
- **纯净 Build #51.7 基准 addon 的 launchd 缓存（#7 复现要点 4）**：若 `--base-addon` 来自纯净上游缓存的 `appsync-addon.bin`，可能不含 `xpc/launchd.plist` / `xpc/launchd.plist.sig`，直接运行 `build_auth_runtime.py` 会报 `base addon has no xpc/launchd.plist(.sig)`。先从本机解密的 `24A446` `OS.dmg`（只读挂载）提取 `/System/Library/xpc/launchd.plist`，执行：
  ```sh
  codesign --force --sign - --pagesize 4096 --digest-algorithm sha256 \
    --identifier org.unixnu.wifi.launchd-cache --detached launchd.plist.sig launchd.plist
  ```
  再经 `<WORK>/work/UniXNU/scripts/addon-add-dir.py` 把 `xpc/`（`launchd.plist` + `.sig`）打包进临时 base addon，然后把该临时 addon 作为 `--base-addon` 传入。`auth_runtime.py` 已自动完成提取、签名、打包与清理，手工流程仅用于复核。
- 启动时 `lsof`/日志会显示 `store alignment mode=0x1 guid_len=12`（六个商店/账号进程）。

---

## 7. 组装 Next 更新包并写入 p17

> 只在 **ColorOS Root ADB** 下写 p17。**Stable 槽不动**。先备份当前 p17（512 MiB），再写入，最后做全盘回读。

### 7.1 准备 `esp-update`（6 文件，含 vroot）

使用 §5 的内核与 ADT、§6 的合并运行层、发布参考菜单：

```sh
mkdir -p ./esp-update
T="<WORK>/work/UniXNU/out/opd2515/ipados-27.0.1-24A446/opd2515_ipados27"
cp "$T/kernel/kernel.macho" ./esp-update/kernel-next.macho
mtype -i "$T/payload/payload.img" ::/EFI/UniXNU/Payloads/kernel.macho.adt > ./esp-update/kernel-next.macho.adt
mtype -i "$T/payload/payload.img" ::/EFI/UniXNU/Payloads/kernel.macho.vroot > ./esp-update/kernel-next.macho.vroot
cp ./auth-runtime/appsync-addon.bin ./esp-update/kernel-next.macho.gpuaddon
cp ./auth-runtime/appsync-owner-trust.bundle ./esp-update/kernel-next.macho.trustcache
cp "<release>/reference/unixnu.toml" ./esp-update/unixnu.toml
(cd ./esp-update && shasum -a 256 kernel-next.macho kernel-next.macho.adt kernel-next.macho.vroot \
  kernel-next.macho.gpuaddon kernel-next.macho.trustcache unixnu.toml > SHA256SUMS.txt)
```

> **v0.1.5 起固定包含 `kernel-next.macho.vroot`**，与 kernel/ADT/addon/trust 一起做 6/6 冷读。外部设备复测（#7）表明，重建内核时若 `unique_chip_id` / 数据卷 UUID 与源机不同，vroot 也可能不同；发布包不再假设 vroot 跨机一致。维护者设备自己的 vroot 仍为 `73d974be…`，但 skill 对任何设备都从本次 payload 提取并写入，避免跨机根卷不匹配。
>
> 不要用 `--rotate-to-next`：它会把 Stable 复制到 Next；本流程只需要更新 Next。`unixnu.toml` 使用 `reference/unixnu.toml`：Stable `appsync=0`、Next `appsync=1`、默认 Next。

### 7.2 主机端 dry-run 和备份

```sh
S="${FLASHER:?请先按 §4.1 设置 FLASHER}/skills/opd2515-ipados27-flasher/scripts"
python3 "$S/atomic_upgrade_p17.py" --upgrade-dir ./esp-update --slot next --dry-run
```

在 ColorOS Root ADB 下先备份 p17：

```sh
adb -d shell 'su -c "dd if=/dev/block/sda17 of=/data/local/tmp/p17.before.img bs=4M"'
adb -d pull /data/local/tmp/p17.before.img ./p17.before.img
shasum -a 256 ./p17.before.img
```

备份哈希应是当前 p17 全盘哈希（v0.1.0 原机为 `930f40c5…`；v0.1.1 旧 ADT 为 `deb6abb1…`；v0.1.4 微信修复后当前为 `7ec6ac0d…`）。备份含设备身份/token，留在本机，不要上传。

### 7.3 执行 Next 槽原子升级

```sh
python3 "$S/atomic_upgrade_p17.py" --upgrade-dir ./esp-update --slot next
```

脚本会验证设备型号、解锁 BL、root、p17 type `0700`；把文件推到设备并逐项校验 SHA-256；在 p17 上以 `.tmp → sync → mv` 写入 6 个文件（Next 内核、ADT、vroot、gpuaddon、trustcache、菜单）；重新挂载只读后冷读校验 6/6，并确认 `IDENTITY.BIN` 哈希未变。

建议追加全盘回读（脚本本身只冷读写入文件，不是整盘回读）：

```sh
adb -d exec-out 'su -c "dd if=/dev/block/sda17 bs=4M 2>/dev/null"' | shasum -a 256
```

记录实际读回哈希。由于 FAT 目录项/时间戳可能因写入方式不同，读回哈希以实测为准。维护者设备当前 p17 为 `7ec6ac0d…`（v0.1.1 + 微信修复 ADT；旧 v0.1.1 备份 `deb6abb1…`）；更早 v0.1.0→v0.1.1 的主机侧候选 `e6efc902…` 仅作历史记录，不代表当前设备状态。写入后请把实际回读哈希记录到本机交接文档。

### 7.4 回滚

- **菜单回退**：重启进入第二层菜单，在 3 秒内手动选择 **Stable - iPadOS 27**（原版回退内核，未启用 AppSync/AppleAuth）。
- **恢复 p17**：在 ColorOS Root ADB 下把备份的 512 MiB `p17.before.img` 写回 `/dev/block/sda17`，做全盘回读；或重新运行 `setup_dualboot_p17.py` 用基线 kit。
- 不要用清除数据卷或重刷 GPT 作为常规回滚；不要使用旧 macOS 初始化/回滚脚本。

---

## 8. 启动与验收

### 8.1 启动

1. 重启平板；按住 **音量上 + 电源**，看到 `Entering Boot Menu` 松开。
2. 第一层选 **iPadOS 27**；第二层默认 **NEXT - iPadOS 27**（或按音量键选择 Next 后按电源）。
3. 若无法启动，第二层选 **Stable - iPadOS 27** 或按 §7.4 回滚。

### 8.2 期望的内核与商店状态

- 串口/健康信息：`[opd-id] build_id=a37fbc5a-wakeindex02 release=…`（维护者设备多次 NEXT 启动日志记录为 `boot=ramdisk slot=ramdisk`；请结合启动菜单、ADT 与 debugd 状态确认，不要只凭该字段判断槽位）。
- `unixnu-anisetted /health`：`store_align: "guid"`，服务 provisioned。
- 六个商店/账号进程（`amsengagementd`、`itunesstored`、`appstored`、`accountsd`、`AppStore`、`storekitd`）日志出现 `store alignment mode=0x1 guid_len=12`。
- App Store 可打开；使用设备所有者本人 Apple ID 登录（含双重认证）；购买历史加载；免费应用获取/购买 → 下载 → 安装成功。
- 设置 `store_align.txt` 默认为 `guid`（或不存在即默认）；不要改为 `guid,dt,ua` 除非明确需要并接受 iOS-only 应用 `OsIncompatible` 风险。

### 8.3 内核修复与微信修复的验收（v0.1.1 + v0.1.5）

- 应用索引：串口应出现 `[opd-files] present=0xffff`、`[opd-apps] union_stage=5 union_status=0 ls_status=-4`、`[opd-index] scanned=… matched=1 saved=1 failed=0 ignored=0 errno=0 roll=1`；缓存目录出现 `.opd-ls02-…bak`；主屏/搜索可打开预装应用（相机、Safari 等）。
- 亮屏：锁屏后短按电源应恢复画面并解锁；串口可观察 `[dpu] wake bl fallback`（若系统已自行恢复亮度，该日志可以没有）。长时间、低电量与不同亮度仍需自行复测。
- 微信 8.0.81：`/chosen/text-fixups` 为 1222 B（v0.1.5 skill 已自动应用 0004；手工流程见 §5.5）；启动微信后串口出现 `text-fixup: WeChat+0x16484000 (16 bytes) applied` 与 `text-fixup: WeChat+0x16484010 (12 bytes) applied`；微信进入扫码登录页、无新崩溃报告。用 skill 安装时可运行 `verify --serial-log <boot.log>` 自动核对；详见 [微信修复记录](docs/wechat-8.0.81.md)。
- 参考：[wakeroll02 实机验证](docs/wakeroll02-verification.md)、[唤醒记录](docs/display-wake.md)、[应用索引](docs/app-index.md)。

### 8.4 验收边界（不要过度声称）

已验证：免费应用登录/获取/下载/安装、王者荣耀 120 FPS、QQ/英雄联盟手游运行未发现异常、p17 Next 已升级 v0.1.1 + 219eddb 运行层 + 微信修复 ADT 并实机启动、wakeroll02 两项修复（三次启动、两次全程拔线）、B 站 HD 3.75.2/通用版 9.25.1 播放正常、微信 8.0.81 启动至扫码登录页（机主确认修复成功）。

**v0.1.5 新增边界**：一键 skill 的主机测试、补丁应用/幂等、微信规则检查、构建配置切换、打包 dry-run 与发布校验已覆盖；底层构建/写入命令和微信 ADT 来自既有实机验证流程。**尚未**在第二台干净设备 + 新 IPSW 上完成一次从零到桌面（含微信）的 skill 端到端硬件验证；首次使用应保留 p17 备份与完整日志。PR #8 外部设备复测（#7）的 4 类问题已进入 skill/文档，但外部设备对新流程的复测仍待确认。

**v0.1.6 新增边界**：平板更新 App 的共享签名/清单/TOFU/电量门禁自测（143 项）、桥接离线测试（68 项）、IPA 构建/静态检查（25 项）、`--force-install` 单测（25 项）、全量主机测试（230 项）、真实 6 文件 demo 包上游 `atomic_upgrade_p17.py --slot next --dry-run`（`ok=true`，6 文件）、`opd_bridge.py --check` 与签名 HTTP feed 验证均已通过；**真机 `--no-apply` 演练已通过（2026-12-31 维护者设备实测；未写盘、未重启），真实 ack → 重启 → 自动写盘整链尚未实机验证**。桥接为受信任家庭局域网 HTTP（无 TLS）；App 不写 p17、不嵌 token、不接收更新包字节；写入后需人工在启动菜单选 `iPadOS 27 → NEXT`；App 不自更新、不替代 AppSyncProbe；长期/异常恢复未实机演练。详见 [docs/tablet-updater.md](docs/tablet-updater.md#验证与边界) 与 [known-issues.md · 平板更新](docs/known-issues.md#平板更新与安全桥接v016)。

仍未验证/已知问题：重启后的新 App Store 下载/安装；应用更新与收据持久化（部分安装 `Code=5002`）；长期多轮重启与未登录浏览；付费购买/订阅/内购；抖音卡首帧（[#6](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/6)）、QQ 飞车下载提示“设备不兼容”、自带 Music 无法正常播放（均为应用/系统兼容问题，非商店链路；微信 #4 与哔哩哔哩 #5 已修复关闭）；应用索引旧缓存失效根因；唤醒的连续十次/整夜/低电量/全亮度范围。详见 `docs/known-issues.md` 与 `docs/store-phase2.md`。

---

## 9. 故障排查与安全边界

| 现象 | 处理 |
|---|---|
| `adb devices` 为空 / unauthorized | 解锁平板并允许 USB 调试；macOS 允许配件连接；换数据线；`adb kill-server` 后重试。 |
| 进入 Fastboot 后 `product` 不是 `canoe` | 这是原厂 ABL Fastboot，执行 `fastboot reboot`，按 §2.1 重新用音量上+电源进 GBL。 |
| `setup_dualboot_p17.py` 提示 `BLKRRPART EBUSY` | 正常的两阶段：重启 ColorOS 后用 `--skip-partition --format-p17` 继续。 |
| 内核构建缺 `strstr` 隐式声明 | 0060 之前的 0056 已把 `strstr` 换成内联 `strncmp`；确认补丁版本正确。 |
| 内核重建后索引/唤醒失效 | 检查 `0001` 是否应用、`0061` 是否在 `series`；`./unixnu kernel` 会重建 XNU，未进 `series` 的本地修改会丢失。 |
| 全新 Data 上 `[opd-index] skipped precheck` / `ls_status=-3`，SpringBoard 循环重启 | 先用基线 Stable（`appsync=0`）启动一次创建 `/private/var/ngpu/ls-store-rebuilt-4`，再切 Next；v0.1.5 skill 的 first-time 流程已固化该顺序。不要为绕过而清空 Data 卷。 |
| `base addon has no xpc/launchd.plist(.sig)` | 纯净 Build #51.7 base addon 缺 launchd 缓存；用 `auth_runtime.py` 自动提取/签名/合并，或按 §6.4 手工处理。 |
| AppleAuth CDHash 不一致 | 检查 fork commit `808f303`、`--pagesize 4096`、4 个构建脚本；不要混用 16 KiB 产物。不同 Xcode/macOS 工具链可能产生不同 CDHash（#7 已实机验证），确认签名与 4096 页后可不加 `--require-verified-cdhashes` 合并。 |
| 微信 ADT 提取后没有 `WeChat,16484…` 规则 | 规则必须位于 iPadOS profile 的 `payload.text_fixups`（不是顶层）；用 `apply_lab_patches.py` 应用 0004 后重跑 `build`。Skill 的 `build` 阶段会直接拒绝缺少规则的 ADT。 |
| 商店/FairPlay 报错 | 确认 3 个 daemon 已启动、`/health` 正常、运行层 addon/trust 与内核匹配；先回滚 Stable 排查。 |
| 启动黑屏/无法进入 | 菜单选 Stable；或 ColorOS 下写回 `p17.before.img`；不要清数据卷试探。 |
| 首次启动 `disk2 not ready` / 黑屏 | 检查 p16 SHNGROOT v2、SHNGDATA 种子；写新 SHNGROOT 后需在菜单手动选择一次 `INIT`（`data-reset=1`），默认 STABLE 不会自动重置；参考上游 troubleshooting。 |
| OPD 更新 App 无法连接桥接 / 首次指纹不一致 | 见 [tablet-updater.md 故障排查](docs/tablet-updater.md#故障排查)：确认桥接仍在运行、iPad 与 Mac 同一 Wi-Fi、URL 以 `/feed.json` 结尾、Mac 防火墙、App 已允许“本地网络”；指纹不一致时不要信任，核对后“重置配对”。 |
| 桥接提示“已应用” / 等待 ColorOS 超时 / 写入失败 | “已应用”：重建包或桥接加 `--allow-reapply`；超时：未写盘，修复 ADB 后**重启桥接**（`failed`/`timeout`/`applied` 后新 ack 返回 409）；失败：看终端与 `<state-dir>/bridge/apply-*.log`、`backups/`，按 §7.4 回滚。真实写盘整链尚未实机验证。 |
| 桥接拒绝 state/包 | 运行 `opd_bridge.py --check`；确认 `package` done、6 文件 + `SHA256SUMS.txt` 无额外/改动、首次启动已完成（`first_boot_done`）；详见 [tablet-updater.md](docs/tablet-updater.md#故障排查)。 |

硬性边界：不碰 Stable（除非明确回滚）、不改 GPT/loader/p16 头/ColorOS；不在 iPadOS 运行中写 p17；不公开 token/账号/镜像/运行层/完整日志；只使用本人 Apple ID 与有权应用。

---

## 10. Agent 执行清单

- [ ] 设备所有者已授权；型号 OPD2515、系统 24A446、电量与备份满足条件。
- [ ] BL 解锁按原项目教程完成；解锁后 GBL（`product=canoe`）与 Root 已按 §3.2 验收；p16 分区已按 §3.3 创建/验收（或原本已存在）。
- [ ] 本地组装：上游 flasher 固定提交 + 6 个锁定仓库 + 自己设备的固件 + 官方 24A446 IPSW；产物未进入公开仓库。
- [ ] 基线 Build #51.7 内核/运行层/启动镜像构建成功；p17 基线安装成功并首启验证。
- [ ] 应用 `patches/0001`、XNU `0056–0061`（写入 `series`）、`KeyStoreProbe-bootargs.diff`；重建 172 补丁内核；标记检查全部通过（含 `.opd-ls02-`、`[opd-index]`、`[dpu] wake bl fallback`）。
- [ ] 使用 v0.1.5/v0.1.6 skill 时：确认 `patches/0004-wechat-8.0.81-text-fixups.patch` 已应用、`build` 阶段 ADT 含两条 `WeChat` 规则、`esp-update` 含本次 `kernel-next.macho.vroot`（6 文件）。
- [ ] AppleAuthStore `opd2515-phase2` 4 KiB 产物构建；4 个 CDHash 与已验证值一致；主机测试通过。
- [ ] `tools/build_auth_runtime.py` 合并成功；addon/trust 生成且 CDHash 已追加（维护者当前 219eddb 基准下应为 `849b5af1…` / `cf109d3f…`；旧 v0.1.0 基准为 `2174b0e0…` / `fd4dfc5f…`）。
- [ ] 微信 8.0.81：v0.1.5 skill 会自动应用 0004 并校验 ADT；若手工构建，按 §5.5 加入两条 `WeChat` 规则并重建 ADT；启动后串口确认两条 `text-fixup: WeChat+…` 并验证微信到登录页。
- [ ] `atomic_upgrade_p17.py --slot next --dry-run` 通过（6 文件）；p17 全盘备份完成；Next 升级并冷读/回读校验通过；`IDENTITY.BIN` 未变；Stable 未动。
- [ ] Next 启动检验：`build_id=a37fbc5a-wakeindex02`、Data 干净挂载、App Store 登录/获取/下载/安装、两项内核修复日志、微信修复（如已加入）、主屏/搜索/锁屏唤醒。
- [ ] 使用 v0.1.6 平板更新时：已构建/校验 6 文件包（未加 `--confirm-write`）；`opd_bridge.py --check` 与 `--no-apply` 演练通过（真机演练 2026-12-31 已确认；首次可能需允许“本地网络”权限后重试检查）；首次连接核对指纹；**真实 ack → 重启 → 自动写盘整链尚未实机验证**，首次真实运行须机主在场监督、保留 p17 备份与 `bridge/apply-*.log`；写入后手动选 `iPadOS 27 → NEXT`。
- [ ] 交接记录只写脱敏摘要；回滚路径可用；公开文档不含任何设备秘密或 Apple 源码/二进制。

---

## 11. 来源与许可

- 项目仓库与发布：<https://github.com/JeremyGeeker/opd2515-ipados-lab> · <https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.6>
- 上游 iPadOS 刷机项目（Build #51.7，commit `f87ae55a…`）：<https://github.com/aigogogo123/opd2515-ipados27-flasher>
- 上游基础项目（解锁/分区/源码基线，commit `a37fbc5a…`）：<https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release>
- AppleAuthStore：<https://github.com/UniXNU/AppleAuthStore> · 本机 fork 分支：<https://github.com/JeremyGeeker/AppleAuthStore/tree/opd2515-phase2>
- 本项目原创工具/文档/补丁：BSD-2-Clause-Patent（`LICENSE`）；上游组件与补丁保留各自许可（`UPSTREAM.md`、`upstreams.json`、`patches/xnu/README.md`）。
- v0.1.6 的 `OPD 更新` App 源码/IPA 与 `opd_bridge.py` 为本仓库原创交付；IPA 为 ad-hoc 签名，桥接 P-256 密钥由用户本机生成；不包含第三方私有二进制或设备绑定密钥。
- 本发布不包含 Apple、OPPO、Qualcomm 或其他厂商的专有固件、Apple iPadOS 源码/IPSW/OS 镜像、运行层 addon/trust、p17 镜像/备份、`IDENTITY.BIN`、账号数据或 token。AppleAuthStore 及其依赖的原作者与许可证见上游仓库。
- 这是非官方社区实验，与 Apple、OPPO、Qualcomm、Google 无隶属或认可关系。

---

## 12. 参考项目与致谢

本指南的**安装流程与命令参考了以下开源项目**；BL 解锁/降级/GBL/Root 前置、p16 分区思路、iPadOS 资产提取与 Build #51.7 构建、双系统安装/回滚与安全门禁均来自这些项目的公开工作。**BL 解锁方法与工具归原项目作者所有，本指南仅声明参考并致谢，不重新分发其工具或固件。** 谨向项目作者与所有贡献者致谢：

- **[GuangYiDing/OPPO-Pad-Mini-macOS-Release](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release)**（作者 **GuangYiDing** 及贡献者）：OPD2515 硬件底包、双系统分区方案、`gpt.py`/`f2fs-shrink.c`、BL 解锁/Root/GBL 教程与 `FIRST_TIME_INSTALL.md` 的 p16/从零安装思路。感谢原作者与社区把这条移植路线走通并公开。
- **[aigogogo123/opd2515-ipados27-flasher](https://github.com/aigogogo123/opd2515-ipados27-flasher)**（作者 **aigogogo123** 及贡献者）：iPadOS 27.0.1 Build #51.7 的本地资产提取、纯文本源码补丁集、p17 双系统安装、原子升级、安全红线与故障排查脚本/文档。本指南 §3.3、§4、§7 的命令与流程大量参考该项目。
- **[UniXNU](https://github.com/UniXNU/UniXNU)** 及 UniXNU 社区（`UniXNU-sheng`、`DarwinBoot`、`XnuPrelink`、`AdrenoMetal`、`GopFramebuffer`、`SoftwareAES`、`ArmSmmu4K`、`QcomIris` 等组件作者与贡献者）：UEFI 引导链、内核预链接、4K 页适配、图形/显示/存储/安全基座；没有这些上游工作就没有本项目的运行基础。
- **[UniXNU/AppleAuthStore](https://github.com/UniXNU/AppleAuthStore)**（及 PR #12、#13 作者与贡献者）：Apple ID/Anisette/NAC/APNs/App Store/FairPlay 兼容栈与 GUID 对齐修复；`JeremyGeeker/AppleAuthStore` 的 `opd2515-phase2` 分支是本指南 §6 的构建来源。
- **UniXNU 相关组件与衍生项目**：[AdrenoMetal](https://github.com/UniXNU/AdrenoMetal)、[ShengUfs](https://github.com/UniXNU/ShengUfs)、[QcomBaseband](https://github.com/UniXNU/QcomBaseband)、[UniXNU-iceland](https://github.com/mzakamin-hub/UniXNU-iceland) 等项目的作者与贡献者：Adreno 829 的 Metal-on-Vulkan 渲染、UFS 存储、基带与图形/音频/USB 适配。感谢你们让 iPadOS 27 在 OPD2515 上真正可用。
- **其他上游**：Apple 开源 XNU/IOStorageFamily/IOHIDFamily 等、Mesa/Freedreno Turnip、Rust AdrenoMetal bridge、EDK2/TianoCore、SuperTurtleDev/gbl_root_canoe、ByteJuno/OPPO-Pad-Mini-Root-Research、tiann/KernelSU 等（完整固定提交与许可见 `UPSTREAM.md`、`upstreams.json` 与各上游仓库）。感谢所有让 OPD2515 移植成为可能的社区作者。

**说明**：本发布不重新分发上述项目的源码或脚本；流程与命令为便于 Agent 执行而整理并注明来源。使用上游脚本/补丁前请阅读其各自许可证与安全说明（OPPO-Pad-Mini-macOS-Release：BSD-2-Clause-Patent，部分组件 GPL；opd2515-ipados27-flasher：MITNC-1.0，补丁保留各自上游许可；UniXNU 等见上游仓库）。
