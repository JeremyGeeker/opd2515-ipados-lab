# 变更日志

本文件记录对外可见的版本变化。实现细节、实机证据与证据边界见对应版本的 Release 说明与 [docs/](docs/README.md)。

## 未发布

- 新增[密码设置入口的源码补丁和主机测试](docs/passcode.md)。独立构建已从 NEXT 验证能打开输入页，实机密码保存与解锁待测。一键安装和已发布包保持不变。

## v0.1.6.3 · r3 · 2027-01-01

- 重新发布[完整源码包与一键安装工具](README.md#下载与校验)。两者均附[非商业许可 1.0](LICENSE)，保留[上游原许可及历史授权](UPSTREAM.md#许可范围)。
- 安装器检查修订号和两份清单的许可标识，云构建使用 r3 源码摘要。r3 与 r2 工作目录分开。内核、设备补丁正文及启动配置保持不变，已完成 r2 安装的设备无需重装。

## 主线许可变更 · 2027-01-01

本项目自有的原创代码、补丁和文档改用[非商业许可 1.0](LICENSE)，禁止第三方商用。原有版权声明和上游许可见[许可范围](UPSTREAM.md#许可范围)。变更自本次提交起生效，已发布的 v0.1.6.3 r1、r2 归档和既有授权保持不变。

## v0.1.6.3 · r2 · 2027-01-01

- [正式版实测](docs/release-0.1.6.3.md)覆盖抖音首开、切换和重开。保留 ag01，只有进程名 `Aweme` 选择独立图形插件。
- 补充加速度计和陀螺仪设备树节点，机内重启后两项系统能力及 Core Motion 均正常。临时版实测《QQ飞车》的「获取」恢复可用，未确认下载安装。
- [一键安装工具](docs/oneclick-install.md)将两项修复纳入正式 NEXT。支持已有标准单、双版本菜单，保持首次启动流程和升级前备份。该修订使用独立工作目录并保留旧版回退资料。

- [#19](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/19) 新增 [Windows 个人云构建](docs/cloud-build.md)。可由个人私仓的 macOS 运行器打包，WSL2 本地校验与设备绑定。首装所需的大系统卷在本地组装。完整私仓实编和实机写入仍待验证。

## [v0.1.6.3] — 2027-01-01 · 抖音卡首帧修复（r1 历史版本，可选 nt04）

[下载源码包](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.6.3) · [实测、构建与回退](docs/release-0.1.6.3.md)

- [#6 抖音 41.7.0](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/6) 在 OPD2515 上首次播放、换片、返回和重开均通过。仅给进程名 `Aweme` 选择 NativeMetal-A829。
- 补齐插件本地构建、四份板级增量和临时镜像组装校验。保留原有 98 项，另加 3 个插件文件。测试后已回到机内版并移除新增文件。
- nt04 仅从内存引导过。常规安装器继续部署 v0.1.6.2，菜单、默认驱动和回退入口保持原有行为。该版 r1 附件的本地构建流程使用 Mac。
- 临时双图标菜单的 ColorOS 入口仍有问题，未纳入发布。

## [v0.1.6.2] — 2026-12-31 · 自动全屏、内置录音、微信登录后修复

[下载本版](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.6.2) · [详细实测、方法和限制](docs/release-0.1.6.2.md)

- **#9 通用应用画布**　新增一组两条显示规则。哔哩哔哩通用版和王者的窗口从 834 × 1194 变成 840 × 1260 点。哔哩哔哩上下各 57 像素黑边消失，重开和点击通过。王者横屏摇杆和技能触控通过。未排除任何特定包名，SenPlayer、微信输入法待测。
- **#15 内置麦克风**　移植 ADSP 通信协调，修正熄屏与唤醒状态、输入增益。内置录音跨熄屏及回放通过，掉样、溢出增量均为 0。
- **#14 微信 8.0.81**　保留 #4 的启动规则，补齐 GPU 渲染器属性。独立图形版完成登录，组合版进入主界面和切换标签正常。
- **打包**　0.1.6.1 是本机 ag01 验收基线。v0.1.6.2 公开源码与安装工具，内核由使用者本地重建。OPD 更新 App 已搁置，不再发布 IPA。
- **机内验收**　全屏版已写入 NEXT。首次脱线启动验证王者、哔哩哔哩全屏触控、微信和跨熄屏录音。切至单版本后第二次启动，哔哩哔哩满屏、微信正常。第三次只改一行菜单标题，完整回读后脱线启动，确认 `iPad OS - v0.1.6.2` 显示完整并进入桌面。
- **[工具修订 r1](README.md#下载与校验)**　在原发布页新增带 `-r1` 的附件，内核和版本号不变。`inspect-menu --image` 只读检查本机备份。升级保留原单版本或双版本布局。同一首装任务首次升级 NEXT 后只显示一个版本，保留五个 Stable 文件。
- **边界**　上述实机部署和改名由手工完成。r1 自动化全流程及第二台设备从零首装仍需验证。系统显示缩放、其他音频路由和长期存储稳定性仍需单独测试。

## [v0.1.6] — 2026-12-31 · OPD 更新 iPadOS App 与 Mac 安全桥接

**发布类型**：平板更新交付 + 原生 iPadOS App + Mac 安全桥接（`release_kind=tablet_update_bridge_and_ipados_app`；内核二进制、6 文件 Next 包与维护者设备不变）。

**Release**：<https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.6>

### 新增

- **OPD 更新 iPadOS App**：`OPDUpdate-0.1.6.ipa`（包内 `dist/OPDUpdate-0.1.6.ipa`；bundle `org.unixnu.opdupdate`，显示名 `OPD 更新`，可执行文件 `OPDUpdate`，版本 `0.1.6` build `1`，最低 iOS 17，arm64e，ad-hoc 4 KiB 页签名）。IPA 为 343,982 B，SHA-256 `1740a5024999c08c397edbf2bbacaa67689e74766d1a0ba7201b47b720ecb3ff`，CDHash `fe0609a3ce80af95a2d9fc7337b59ccb3e03668c`（`Page size=4096`，`Signature=adhoc`，entitlements ORGUNIXNU app id/team + `get-task-allow`；`codesign --verify --strict --deep` 通过）。显示本机 OS/内核 `build_id`/启动方式/供电；从 Mac 拉取并验证 ECDSA P-256 签名清单，首次连接按 TOFU 核对并固定公钥指纹；用户确认后 POST ack，仅在 `ok=true`、`reboot=true`、`dry_run=false` 时调用 `opd-debugd` `/v1/power` 重启到 ColorOS；回到 iPadOS 后显示“已应用”与结果。**App 不写任何分区、不嵌 token、不接收更新包字节**。源码与构建脚本在 [`tools/ios/OPDUpdate/`](tools/ios/OPDUpdate/)。
- **Mac 安全桥接**：[`skills/opd2515-ipados27-install/scripts/opd_bridge.py`](skills/opd2515-ipados27-install/scripts/opd_bridge.py)。校验本地 6 文件 `esp-update`、state 与已应用状态；仅提供签名清单/状态/确认三个 token 作用域 JSON 路由；ECDSA P-256 / SHA-256 签名（原始 65 字节 X9.63 公钥 + DER 签名）；收到合法 ack 并等待 ColorOS ADB、型号、root、电量就绪后，以固定命令 `install --mode next --confirm-write --force-install` 重放 one-click 引擎，备份 p17、原子写 NEXT、6/6 冷读与全盘回读；`--check`、`--no-apply` 演练、`--allow-reapply`、`--reset-token`、`--notes-file` 等选项。桥接本身不写 p17。
- 新文档 [docs/tablet-updater.md](docs/tablet-updater.md)：四步流程、安全模型、安装/使用/排障、AppSyncProbe 关系、为什么不做 iPad 内 OTA、验证表与边界；[docs/README.md](docs/README.md) 索引与阅读路径、README、AGENT_README、INSTALL_FROM_ZERO、SECURITY、[docs/oneclick-install.md](docs/oneclick-install.md) 与 [SKILL.md](skills/opd2515-ipados27-install/SKILL.md) 同步到 v0.1.6。
- 新测试：`tests/test_opd_bridge.py`（桥接 HTTP/签名/ack/状态机/脱敏/配置等离线测试，**68 项通过**）与 `tests/test_opd_update_ipa.py`（IPA 布局、Info.plist、Mach-O、codesign、页大小与无秘密检查，**25 项通过**）；`tests/test_oneclick_install.py` 扩充 `--force-install` 覆盖（**25 项通过**）；全量主机测试 **230 项通过**。
- **v0.1.6 共 13 项发布资产**：`README.md`、`AGENT_README.md`、`INSTALL_FROM_ZERO.md`、`kernel-next.macho`、`kernel-next.macho.sha256`、`manifest.json`、`SHA256SUMS`、`opd2515-ipados-lab-0.1.6.tar.gz`、`opd2515-ipados-lab-0.1.6.tar.gz.sha256`、`opd2515-ipados27-install-skill-0.1.6.zip`、`opd2515-ipados27-install-skill-0.1.6.zip.sha256`、`OPDUpdate-0.1.6.ipa`（343,982 B；SHA-256 `1740a502…`；CDHash `fe0609a3…`）、`OPDUpdate-0.1.6.ipa.sha256`。

### 变更

- `opd2515_oneclick_install.py` 新增 `--force-install`（仅桥接使用）：跳过 `install` 阶段“已安装则跳过”的早退，但仍要求 `--confirm-write`、`package` 完成、设备/BL/root/电量门禁、preflight、本地 dry-run、p17 备份与回读；普通行为保持不变。first-time 设备还需 `first_boot_done` 或已完成的 Next 安装。
- `skills/opd2515-ipados27-install/release.json` 更新到 `0.1.6` / `v0.1.6`，新增 `tablet_updater` 元数据（App bundle/版本/IPA 资产与路径、桥接脚本、文档、协议 schema 1、`real_apply_verified=false`）；独立 skill zip 现包含 `opd_bridge.py`（`bundled=false` 时由发布脚本写入 tarball SHA-256/字节数）。
- `tools/verify_release.py` 更新到 `0.1.6` / `v0.1.6` 与 `release_kind=tablet_update_bridge_and_ipados_app`，新增 IPA、桥接、`docs/tablet-updater.md`、`release.json` 的 `tablet_updater` 与新增测试校验；`tools/check_docs.py` 版本同步纳入 `docs/tablet-updater.md`。
- 平板更新是**可选**路径：原有 0→1 构建、首次 p16/p17、微信 `0004` 自动应用、6 文件 `esp-update` 与 6/6 冷读全部保持有效；v0.1.5 的安装说明不被替换。

### 安全

- **受信任家庭局域网 HTTP**：桥接无 TLS、无多用户认证；32 字符随机 URL token（`secrets.token_urlsafe(24)`）与 ECDSA P-256 签名清单防止随意访问与清单篡改，但不能防同网段嗅探 token。不得暴露端口到公网；跨不可信网络需可信 VPN/WireGuard 或后续 HTTPS。
- **TOFU 首次指纹确认**：Mac 与 App 显示 `XXXX-XXXX-XXXX-XXXX` 公钥指纹；首次必须逐字核对并固定，key 变化时 App 拒绝，需“重置配对”。`--reset-token` 可作废旧 URL。
- **最小暴露面**：桥接只提供 `feed.json`、`status`、`ack` 三个 JSON 路由，无静态文件/目录列表；ADT/vroot/addon/trustcache/toml 字节、debugd token、P-256 私钥、备份路径与日志均不出现在 HTTP 响应中；状态消息为生成/脱敏文本。更新包字节**始终留在 Mac**。
- **App 无写盘、无令牌**：仅调用 `opd-debugd` `/v1/hwinfo` 与 `/v1/power`（`{"mode":"android"}`），不调用 `/v1/exec`/`/v1/fs/write`，IPA 不嵌 debugd token、桥接 token、私钥、ADT 或更新包字节；`/v1/power` 仅在真实 ack 且 `reboot:true`、`dry_run:false` 时触发。
- **写盘仍走审计过的 one-click 引擎**：ack 绑定当前 `feed_id` 与 `bundle_sha256`；`--no-apply` 不调用 ADB/不写盘/不重启；真实模式有互斥 `flock`、包哈希重校验、设备型号/root/电量门禁、p17 备份、6/6 冷读与全盘回读；只写 Next，Stable 不动；失败/超时进入 `failed`/`timeout`，不会声称成功。
- **AppSyncProbe 保持独立**：`OPD 更新` 不替代 AppSyncProbe，两者可同时安装。

### 验证

- **主机已验证**：App 共享逻辑（签名/清单/TOFU/电量门禁）自测 **143 项检查通过**；`tests/test_opd_bridge.py` 桥接离线测试 **68 项通过**；`tests/test_opd_update_ipa.py` IPA 构建/静态检查 **25 项通过**；`tests/test_oneclick_install.py` **25 项通过**；全量主机测试 **230 项通过**。IPA 签名/静态检查（arm64e、ad-hoc、`Page size=4096`、`codesign --verify --strict --deep`、Info.plist/ATS/本地网络、无秘密）与校验值见 [docs/tablet-updater.md](docs/tablet-updater.md#验证与边界)。
- **6 文件更新包**：真实 6 文件 demo 包（kernel + 微信修复 ADT + vroot + 219eddb addon/trust + `unixnu.toml` + `SHA256SUMS`，不公开、未写设备）通过上游 `atomic_upgrade_p17.py --slot next --dry-run`（`ok=true`，6 文件）；`opd_bridge.py --check` 与签名 HTTP feed 验证在该真实状态上通过。
- **真机 `--no-apply` 演练 ✅ 通过（2026-12-31 维护者设备实测）**：在维护者 OPD2515 / iPadOS 27.0.1（24A446）上安装并启动 `OPDUpdate-0.1.6.ipa`；首次局域网请求触发 iOS“本地网络”权限，允许后重试“保存并检查”成功；签名 feed 验证通过，TOFU 指纹 `F593-F565-C11F-0583` 与 Mac 桥接一致；App 显示 hwinfo（内核 `a37fbc5a-wakeindex02`、电量 73% 充电中）；`--no-apply` 确认后桥接 `/status` 为 `phase=dry_run`、`dry_run=true`、`can_apply=false`，记录 ack（app/device 信息），App 显示“演练完成（未写盘、未重启）”；设备 uptime 连续（未重启），未调用 ADB/安装器，未写 p17。

### 边界

- **真实 ack → 重启 → 自动写盘整链尚未实机验证**：真机 `--no-apply` 演练只验证了 App/桥接的确认与演练路径，未触发重启或写盘；完整链路需要一次机主在场、受监督的真实写入/重启，桥接与 one-click 写盘路径已有主机测试与既有实机流程，但整链未执行。长期/异常恢复（断电、ADB 掉线、ColorOS 写入失败、桥接中断）亦未实机演练。
- **仍需人工**：Mac 写入后必须长按音量上+电源选择 `iPadOS 27 → NEXT`；App 不自更新；首次 p16/p17、`INIT`/`STABLE` 首次启动、BL 解锁与 p16 创建仍按原流程；桥接不能把 App 变为 iPad 内直接写盘。
- **维护者设备状态**：**v0.1.6 未写入维护者设备的 p17**（仅安装 `OPD 更新` App 做 `--no-apply` 演练）；设备仍为 p17 Next = v0.1.1 内核 + 219eddb 运行层 + 微信修复 ADT（p17 `7ec6ac0d…`），组合与哈希不变。应用兼容 issue 状态不变：#4 微信、#5 哔哩哔哩已关闭；#6 抖音、#10 AirDrop、#11 多账号 FairPlay 仍 open（本版未处理）。
- **v0.1.5 skill 边界保持不变**：尚未在第二台干净设备 + 新 IPSW 上完成端到端硬件验证；BL 解锁与 p16 创建仍人工。

### 未改变 / 不包含

- 内核二进制（`02486c97…`，172 补丁，构建号 `a37fbc5a-wakeindex02`）、维护者当前 vroot（`73d974be…`）与 219eddb 运行层字节均未改变；v0.1.5 的 6 文件 `esp-update`、微信 `0004` 自动应用与 ADT 校验逻辑未改变。
- **公开包仍不包含 ADT、运行层 addon/trust、vroot、p17/p16 镜像、IPSW/OS 镜像或设备身份**；这些由 skill 在本机生成并只留在本机。v0.1.6 新增的公开 IPA 是 ad-hoc 签名 App，不含 token、私钥、ADT 或更新包字节；桥接 token、P-256 私钥、apply 日志、demo 更新包与 state 目录不随发布。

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
