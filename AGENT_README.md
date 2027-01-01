# OPD2515 iPadOS Lab v0.1.6.3 · Agent 与维护者指南

2026-12-31 · OPPO Pad Mini（OPD2515）· iPadOS 27.0.1（24A446）

**v0.1.6.3 r2** 使用机内 ag01，默认配置[抖音专用插件和运动传感器节点](docs/release-0.1.6.3.md)。旧任务请保留备份并另选新的 `--work` 和 `--state-dir`。仅用于历史对照的 nt04 临时镜像不能写到 p17。

**先看[机内部署与三次脱线验收](docs/release-0.1.6.2.md)。** 前两轮验证双版本和单版本，NEXT 标题均为 `0.1.6.2`。第三轮只改标题，确认 `iPad OS - v0.1.6.2` 完整显示并进入桌面。内核版本保持不变。手工验证结果不涵盖 r2 自动化全流程。

无自备 Mac 时，见[Windows 与个人私有云构建](docs/cloud-build.md)。此路径只打包常规安装目标，上传前须取得设备所有人对个人私仓处理固件和 Actions 费用的授权。

本版提供补丁、[一键安装工具](docs/oneclick-install.md)、手工构建步骤、验证脚本和测试。内核及其他设备专属文件须用目标平板对应的本地材料重建。v0.1.6 的 OPD 更新和 Mac 桥接已搁置，本版不发 IPA。

> [!WARNING]
> **内核不能单独刷入。** 它要求 Next 槽同时存在匹配的 AppleAuthStore 运行层 addon 与 owner trust。二者包含设备专属 `opd-debugd` token，**不包含在本发布中**。没有匹配运行层时只能做离线校验和阅读，**不要写入 p17**。

> [!IMPORTANT]
> 保留显示唤醒 `0001` 及应用索引 `0061`。v0.1.0 曾在重编时丢失这两项修复。保留旧版[实测记录](docs/wakeroll02-verification.md)，构建后逐项核对标记。

---

## 0. 当前状态（2026-12-31）

| 项目 | 状态 | 证据 |
|---|---|---|
| 原生 App Store 登录、获取/购买、下载、安装（免费应用） | ✅ 已实测 | [商店 Phase 2 实测](docs/store-phase2.md) |
| 王者荣耀 | 横屏满屏，摇杆和技能触控正常 | 本次核对窗口和操作，历史版本报告的 120 FPS 本轮未重测 |
| QQ 音乐 `com.tencent.QQMusic` | ✅ 完整可用 | 购买 → 下载 → 安装 → 打开/播放正常（`guid,dt,ua` 模式） |
| 抖音 `com.ss.iphone.ugc.Aweme` | 机内版通过 | 41.7.0 首开、换片、返回和重开均正常。[实测与回退](docs/release-0.1.6.3.md) |
| 微信 8.0.81 | [启动和登录后崩溃](docs/wechat-8.0.81.md) | 先前隔离版完成登录，本轮已登录账户主界面与通讯录切换正常 |
| 哔哩哔哩通用版 9.25.1 | 临时版上下各 57 像素黑边降到 0 | 机内首轮窗口达到 840 × 1260 点，第二轮机主确认满屏。历史 #5 见[应用兼容记录](docs/known-issues.md) |
| 内置麦克风 | 语音备忘录跨熄屏连续录音，回放有声 | 机内首轮处理 2,922 个周期，输入未静音，掉样和溢出均为 0。单版本复测未重复录音 |
| QQ / 英雄联盟手游 | ✅ 运行未发现异常 | 机主确认 |
| 加速度计与陀螺仪 | 机内版通过 | 系统能力和 Core Motion 两路回调均已核验 |
| QQ 飞车 / 自带 Music | 待继续验证 | 临时版 QQ 飞车「获取」已可点，未验下载；自带 Music 仍有播放问题 |
| 显示唤醒（issue #1） | ✅ 已修复并实机验证 | 补丁 0001；wakeroll02 三次启动（两次全程拔线）恢复画面并解锁；v0.1.1 已在本机 NEXT 实机启动验证。[验证记录](docs/wakeroll02-verification.md) |
| 应用索引（issue #2） | ✅ 已修复并三轮验证 | XNU 补丁 0061；三次启动均 8 应用/16 项文件通过、`matched=1 saved=1 failed=0 roll=1`；v0.1.1 已在本机 NEXT 实机启动验证。[验证记录](docs/wakeroll02-verification.md) |
| 机内 NEXT | 23 条规则，1,410 字节 | 全屏配置已写入。双版本、单版本及改名后三次脱线启动均能进入桌面 |
| 一键安装 Agent Skill | [设备本地重建](docs/oneclick-install.md) | 尚未在另一台干净设备和新 IPSW 上完成端到端实测 |
| issue #7 外部设备四类问题 | 🛠️ 已在 v0.1.5 skill 中修复（主机/包校验）；设备端到端待验证 | 0061 标记前置保留；首次启动顺序、跨机 kernel/UUID/vroot、`daemons` 目录顺序、launchd 缓存与跨工具链 CDHash；[known-issues · issue #7](docs/known-issues.md#外部设备安装问题issue-7v015-已修复) |
| 重启后新的 App Store 下载/安装 | ⏳ 待补测 | 持久启动后账号会话已保留、购买历史已加载；新下载尚未复测 |
| 未登录状态浏览商店 | ⏳ 本轮未复测 | 前期基线记录见 [商店移植评估](docs/store-port.md) |

**验证范围**　应用兼容性与待复测项见[已知问题](docs/known-issues.md)。本轮未重测商店首次安装、支付或长期待机。旧更新器仅做过无写盘演练，历史边界见[平板更新与桥接](docs/tablet-updater.md)。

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
| `patches/audio-ram/` 和 `patches/ag01/` | ag01 的四个板级补丁，直接应用在项目源码树 |
| `patches/fullscreen/` | 24A446 的显示规则补丁、生成器和离线检查 |
| `docs/README.md` | 文档索引、当前状态快照、按身份阅读路径与文档约定 |
| `skills/opd2515-ipados27-install/` | 一键安装入口、本地构建、补丁应用与设备检查 |
| `docs/` | `tablet-updater.md`、`oneclick-install.md`、`wechat-8.0.81.md`、`wakeroll02-verification.md`、`p17-persist.md`、`store-phase2.md`、`store-phase2-evidence.md`、`known-issues.md`、`store-port.md`、`display-wake.md`、`app-index.md` |
| `patches/0001-display-wake.patch`、`0002-store-seed-parents.patch`、`0003-apple-auth-store-guid-align.patch`、`0004-wechat-8.0.81-text-fixups.patch` | 项目增量补丁；`0004` 只改 iPadOS profile 的 `payload.text_fixups`（19→21 条），由 skill 自动应用与校验 |
| `patches/xnu/0056…0061` | 6 个 XNU 增量补丁（AppleAuthStore 5 个 + LaunchServices 索引重建 1 个），见 [patches/xnu/README.md](patches/xnu/README.md) |
| `patches/xnu/KeyStoreProbe-bootargs.diff` | 构建期内置启动参数修改（`ios-auth-compat=1 ios-store-compat=1 unixnu-fp-pager=1`） |
| `tools/verify_release.py` | 离线检查发行清单、文件摘要、补丁和工具完整性 |
| `tools/check_docs.py` | 文档相对链接/锚点/代码围栏、敏感信息模式与版本同步检查 |
| `tools/build_auth_runtime.py` | 本地运行层合并工具（AppleAuthStore 4 KiB 产物 + 基准 addon/trust → 新 addon/trust） |
| `tools/check_apps.py`、`tools/check_store.py`、`tools/check_wake.py`、`tools/make_app_probe.py` | 只读检查与唤醒回归工具（`check_wake.py --fetch` 需要网络） |
| `tests/` | 主机回归测试（含一键安装、`test_opd_bridge.py`、`test_opd_update_ipa.py`、补丁应用、运行层辅助、`test_docs.py` 与 `test_probe.py` 等）；离线运行 |
| `reference/unixnu.toml` | 生成首装过渡菜单的双入口参考。不要直接覆盖已有菜单 |
| `reference/next-single.toml`、`reference/next-dual.toml` | r2 单版本和双版本菜单样例，按 §2.1 识别实际布局后对照 |
| `.github/` | Issue 表单、PR 模板与 Host regression CI 配置 |
| `UPSTREAM.md`、`upstreams.json`、`LICENSE` | 构建来源、版本校验与许可 |

**下载**　选择 [v0.1.6.3](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.6.3) 的 `opd2515-ipados-lab-0.1.6.3-r2.tar.gz` 或 `opd2515-ipados27-install-skill-0.1.6.3-r2.zip`。先核对对应的 SHA-256。下列命令在完整包解压目录 `opd2515-ipados-lab-0.1.6.3-r2/` 执行。GitHub 自动生成的源码归档没有发行清单。

离线校验与自检（任何 Agent 都可以先执行；前三条不需要网络）：

```sh
python3 tools/verify_release.py
python3 -B -m unittest discover -s tests -v
python3 tools/check_docs.py
```

所有检查都应通过。发布清单中的参考内核摘要用于标记验证过的构建。包中没有预编译的内核。

---

## 2. 本机重建和验证组合

| 部分 | 维护者实测 | 对其他设备的要求 |
|---|---|---|
| 内核 | `a37fbc5a-ag01`，97,320,960 字节，SHA-256 `458acf4300009bdca183fbcbae773187f1f53deb81863bb485f94aeb3f7a1038` | 172 项 XNU 补丁和 4 项板级增量，本地重建 |
| ADT | 原 ag01 为 21 条、1,222 字节。机内全屏版为 23 条、1,410 字节 | 构建匹配设备的 ADT。核对原有 19 条、两条显示规则、末尾两条微信规则 |
| vroot | 与当前内核和设备对应 | 从本次 payload 提取 |
| addon 与 trustcache | 219eddb 运行层 | 按[安装指南](INSTALL_FROM_ZERO.md) §6 在本机组装 |
| 菜单 | 双版本一次，单版本两次，含一次改名验证 | 更新前按下表核对布局。默认 `ipados-next`，3 秒倒计时。第一层 ColorOS 入口不变 |

单看 `ag01` 构建号或串口的 `boot=esp` 无法区分这两套配置。还需比对活动设备树、实际窗口尺寸和启动记录。

- NEXT 保留原持久化启动参数。仅首装初始化阶段使用一次性 INIT。已初始化设备禁止重置数据。
- 内核内置 `PE_builtin_boot_args` 默认启用 `ios-auth-compat=1 ios-store-compat=1 unixnu-fp-pager=1`，不依赖 `unixnu.toml` 显式出现
- 持久化配置：`/private/var/db/unixnu-auth/store_align.txt` = `guid`（数据卷上）；上游源码默认同样是 `guid`

### 2.1 安装工具 r2 的菜单选择

| 当前 p17 布局 | 升级完成时显示的版本 | 原 Stable 文件 |
|---|---|---|
| 单版本，11 个文件 | `iPad OS - v0.1.6.3` | 不补建 |
| 单版本，16 个文件，含五个 Stable 文件 | `iPad OS - v0.1.6.3` | 保留，不添加菜单入口 |
| 标准双版本，16 个文件 | `iPad OS - v0.1.6.3` 和 `STABLE` | 保留 |
| 同一首次安装任务完成基线首启后 | `iPad OS - v0.1.6.3` | 保留，不显示入口 |

工具不自动删除 Stable。实机第二轮的 11 文件布局来自单独、经授权的维护操作。若需恢复 Stable，先从第一层 `Normal Boot` 回 ColorOS，按[回退步骤](INSTALL_FROM_ZERO.md#74-回滚)核对本机备份。单版本没有可直接点选的 Stable。

---

## 3. 硬性约束（必须遵守）

1. **升级范围**　只更新 NEXT 文件和匹配菜单。原有 Stable 文件保持不变。不要改 GPT、底层引导、p16 根卷或数据卷头、ColorOS 分区。
2. **不公开设备秘密**：运行层 addon/trustcache、p17/p16 镜像与备份、`opd-debugd` token、完整串口日志、账号、邮箱、密码、验证码、Cookie、DSID、ECID、序列号、`store_guid` 具体值均不得进入公开仓库、issue、release 或聊天记录。**v0.1.6 桥接的 URL token、`<state-dir>/bridge/identity/` 私钥、`bridge/apply-*.log`、demo 6 文件包与 `state.json`** 同样只留在本机；含 token 的 URL 不要截图或粘贴到公开渠道。备份只留在本机。
3. **内核不能单独刷入**：没有匹配的 AppleAuthStore 运行层时，不要将单独构建的 `kernel-next.macho` 写入 p17；相关进程可能因注入缺失/信任缺失而无法启动。
4. **iPadOS 源码/Apple 资产必须本地组装，不得出现在发布包**：Apple IPSW/DMG/OS 镜像、VROOT/SHNGROOT、Data seed、厂商固件、XNU/UniXNU 源码树与完整上游补丁集、AppleAuthStore 构建产物均不在本发布中。按 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) 在本机组装，产物只留本机。
5. **重建陷阱**：`./unixnu kernel` 每次重新准备 XNU 并只应用 `series` 补丁；`0001` 不在 `series` 中（需直接应用板级补丁），`0061` 必须写入 `series`。v0.1.0 内核就是因此丢失了两项修复；重建后必须检查标记与源码（见 §4 Step 4）。
6. **写入窗口**　只在 ColorOS Root ADB 下操作。升级前完整备份 p17 和检查布局。升级后冷读 6 项，核对 `IDENTITY.BIN` 与保留文件，再回读完整 512 MiB 分区。检查失败应停留在 ColorOS，不得继续重启。
7. **BL 解锁前置 / 解锁后安装**：**BL 解锁本身**（降级、部署 GBL、解锁 Bootloader、KernelSU Root 方法）参考原项目 `GuangYiDing/OPPO-Pad-Mini-macOS-Release` 的 [UNLOCK_AND_ROOT_GUIDE.md](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/blob/a37fbc5ac46bce28b51e70884ec14977ab74fd40/docs/UNLOCK_AND_ROOT_GUIDE.md)；**解锁后的完整安装流程已直接写在 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) §3.2–§8**（GBL/Root 核验、p16 创建、SHNGROOT、构建、p17、运行层、Next 更新、验收/回滚）。本发布不提供解锁工具、降级 ROM 或厂商固件，也不复制绕过官方校验的步骤。未完成 BL 解锁前停止。
8. **授权与合规**：这是非官方社区移植实验。仅使用设备所有者本人的 Apple ID、仅安装/使用有权使用的应用，遵守 Apple 条款与当地法律；不要用于绕过他人账号、付费内容或 DRM。
9. **不要滥用调试服务**：`opd-debugd` 监听局域网 TCP/UDP，无 TLS；不是启动/商店所必需；不要暴露到公网或分享 `.token`；仅安装你有权使用的 IPA。
10. **避免泄露设备信息。** 预链接内核可能包含构建路径和设备绑定值。发布时只提供参考摘要，不上传内核、启动包或引导分区副本。
11. **跨机不复用内核、ADT、vroot。** 换设备时须匹配目标芯片标识和卷 UUID，重新构建并从本次 payload 提取配套文件。跨机复用可能导致根卷无法挂载，见 [#7](docs/known-issues.md#外部设备安装问题issue-7v015-已修复)。
12. **首装门槛**　仅全新 SHNGROOT 需要手动选择一次 INIT。基线 Stable 进桌面后，回 ColorOS 以 `run --first-boot-done --confirm-write` 完成首次 NEXT 升级，沿用本次任务的新目录。`--allow-p16-write` 仅用于已授权写入全新 SHNGROOT。
13. **菜单核对**　用 `inspect-menu --image` 离线检查本机备份。发现自定义菜单、无效引用或缺失一部分 Stable 文件时停止自动升级，先核实差异。

---

## 4. 其他 Agent 执行流程（详细步骤见 INSTALL_FROM_ZERO.md）

> 写入须有机主授权，并已完成 BL 解锁、GBL 与 Root 验证。确认 ColorOS Root ADB 可用，已备妥匹配的运行层。已有 p17 的设备还要先备份当前 p17。条件不满足时停在检查阶段。

> 推荐使用 [v0.1.6.3 发布页中的 r2 安装工具](docs/oneclick-install.md)。首次安装和已有 NEXT 的升级顺序不同。按[安装指南](INSTALL_FROM_ZERO.md)选择路线。

### Step 0 — 离线校验（所有 Agent 必做）

```sh
python3 tools/verify_release.py
python3 -B -m unittest discover -s tests -v
python3 tools/check_docs.py
```

遇到校验失败先排除版本或文件不匹配。可选的 `python3 tools/check_wake.py --fetch` 需要网络。

**工具入口**　r2 使用新的 `--work` 和 `--state-dir`。保留旧任务与备份，不复用旧菜单和构建缓存。以下命令在完整发行包根目录运行。同一任务后续仍须指定同一对目录。

```sh
tool="$PWD/skills/opd2515-ipados27-install/scripts/opd2515_oneclick_install.py"
work="$HOME/opd2515-work-r2"
state="$HOME/opd2515-oneclick-r2"
python3 -B "$tool" doctor --device --work "$work" --state-dir "$state"
python3 -B "$tool" run --work "$work" --state-dir "$state" \
  --ipsw /path/to/iPadOS_27.0.1_24A446_Restore.ipsw
```

上例不写入平板。若已有本机 p17 完整备份，可直接运行 `python3 -B "$tool" inspect-menu --image /path/to/p17.before.img`，无需连接设备。确认各阶段结果并取得授权后，再按[工具使用说明](docs/oneclick-install.md)继续。另见[安全要求](skills/opd2515-ipados27-install/references/safety-redlines.md)与[故障排查](skills/opd2515-ipados27-install/references/troubleshooting.md)。

### Step 1 — 读取约束与指南

阅读 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md)、[docs/oneclick-install.md](docs/oneclick-install.md)、[`SKILL.md`](skills/opd2515-ipados27-install/SKILL.md)、`manifest.json`、[docs/p17-persist.md](docs/p17-persist.md)、[docs/wakeroll02-verification.md](docs/wakeroll02-verification.md) 与 `reference/unixnu.toml`。确认设备型号、系统版本、BL/Root/GBL 状态与目标一致；若使用安装工具，先阅读 [`references/safety-redlines.md`](skills/opd2515-ipados27-install/references/safety-redlines.md)、[`references/first-time-p16.md`](skills/opd2515-ipados27-install/references/first-time-p16.md) 与 [SECURITY.md](SECURITY.md#平板更新桥接v016安全提示)。

### Step 2 — 设备前置与备份（只读/本地）

按 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) §2–§3 检查设备、BL/GBL/Root、p16 和 p17。缺 p16 时停止并按 §3.3 单独处理。已存在 p17 时先做完整备份并记录 SHA-256。GPT、efisp 和 BOOTENTRIES 可由上游 `backup_device.py` 备份。全部备份只留在本机。

### Step 3 — 本地组装基线（如尚未完成）

按 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) §4 取固定上游、本机固件和官方 24A446 IPSW。已有 p17 的升级跳过写系统、初始化和首装步骤。首次安装才部署 Build #51.7 双版本基线，默认 Stable。仅当新写入 SHNGROOT 时另外提供手动 INIT。先完成初始化和 Stable 首启，确认可用后再回 ColorOS。构建产物只留本机。

### Step 4 — 应用本项目补丁并重建 172 补丁内核

按 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) §5：
- 应用 [patches/0001-display-wake.patch](patches/0001-display-wake.patch)；
- 把 `patches/xnu/0056…0061` 复制进工作区并在 `series` 中按顺序追加（`0061` 必须在 `0055` 之后）；
- 应用 [patches/xnu/KeyStoreProbe-bootargs.diff](patches/xnu/KeyStoreProbe-bootargs.diff)；
- 在项目板级源码上依次应用 `patches/audio-ram/01-adsp-wpss.patch`、`02-audio-wake.patch`、`03-mic-gain.patch`、[04-gles01.patch](patches/ag01/04-gles01.patch)。这四项不计入 XNU 的 `series`。
- 在 24A446 的设备树配置先应用[微信补丁](patches/0004-wechat-8.0.81-text-fixups.patch)，再应用[自动全屏补丁](patches/fullscreen/auto-canvas-24A446.patch)。第二份补丁依赖第一份的上下文。
- 执行 `./unixnu kernel && ./unixnu payload`，确认 172 项 XNU 补丁全部应用，再按 §5.4 和 §5.5 检查内核与 ADT。

- **0061 标记前置（全新 Data，issue #7）**：`0061` 启动前检查 `/private/var/ngpu/ls-store-rebuilt-4`；缺失时会打印 `[opd-index] skipped precheck` / `ls_status=-3`，在部分 Data 卷上导致 SpringBoard 循环。首次使用 Next 前先用 **Build #51.7 基线 Stable（`appsync=0`）** 启动一次；v0.1.5 skill 的 first-time 流程已固化该顺序，并拒绝在首次启动确认前升级 Next。**0061 内核逻辑未改，标记前置保留**；详见 [known-issues · issue #7](docs/known-issues.md#外部设备安装问题issue-7v015-已修复)。

只加两条微信规则可处理 #4 的启动问题。登录后的 #14 还需要驱动侧的三个 GLES 属性。完整验证见[微信 8.0.81](docs/wechat-8.0.81.md)。

若是在维护者工作区内操作，已有 `apple-auth-phase2/p17_apply.py` 等设备专属脚本；它们未随公开包发布。公开流程优先使用上游工具与 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) 的命令。

### Step 5 — 本地构建并合并 AppleAuthStore 运行层

按 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) §6：从 `JeremyGeeker/AppleAuthStore` 分支 `opd2515-phase2`（`808f303`）以 `--pagesize 4096` 构建 4 个产物，核对 CDHash；用 [tools/build_auth_runtime.py](tools/build_auth_runtime.py) 把产物合并进你的基准运行层，生成 `appsync-addon.bin` 与 `appsync-owner-trust.bundle`。维护者当前 219eddb 运行层下输出为 `849b5af1…` / `cf109d3f…`（旧 v0.1.0 基准为 `2174b0e0…` / `fd4dfc5f…`）；若你使用不同的基准运行层，输出哈希会不同，但 AppleAuthStore CDHash 必须一致。

- **干净 Build #51.7 base addon 与 CDHash（issue #7）**：纯净 base addon 可能缺 `xpc/launchd.plist(.sig)`；v0.1.5 的 [`scripts/auth_runtime.py`](skills/opd2515-ipados27-install/scripts/auth_runtime.py) 会从本机解密 24A446 OS 镜像提取 `/System/Library/xpc/launchd.plist`，以 `org.unixnu.wifi.launchd-cache` 做 4 KiB detached 签名并打包临时 base addon，同时修正 `build/runtime-stage/daemons` 的创建顺序（在四个 build 脚本之后）。默认校验签名与 4096 页并**记录**跨工具链 CDHash 差异（不失败）；`--strict-cdhashes` 仅强制四个 AppleAuthStore 参考 CDHash；launchd 合并缓存 CDHash 因 clean base 的 job 数不同（718 vs 维护者 719）只记录、不作 strict 失败条件。手工复核见 INSTALL §6.4 与 [`references/troubleshooting.md`](skills/opd2515-ipados27-install/references/troubleshooting.md)。

### Step 6 — 只更新 Next 槽

按 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) §7 组装六文件包。同一设备的内核、ADT、vroot、addon 和 trustcache 需配合已核准的菜单。先核对原菜单并完整备份，再执行 `atomic_upgrade_p17.py --upgrade-dir ./esp-update --slot next --dry-run`。取得授权后再写入，冷读核对 6 项并回读整个 p17。已存在的 Stable 文件与其他保留文件应不变。不要使用 `--rotate-to-next`。

### Step 7 — 重启验收与交接

完成初始化后，拔线关机，按住音量上再按电源。出现 `Entering Boot Menu` 后松开，选择 `iPadOS 27`。确认第二层的 `iPad OS - v0.1.6.3` 自动启动。按[验收步骤](INSTALL_FROM_ZERO.md) §8 检查实际内核、活动设备树、应用索引、锁屏唤醒及商店状态，再分别复测王者荣耀、哔哩哔哩、录音和微信。异常时按 §7.4 核对当前布局和本机备份。

> 首装时若出现 `[opd-index] skipped precheck` 或 `ls_status=-3`，先复核基线首次启动及 `ls-store-rebuilt-4` 标记。不要在已安装的单版本设备上重复执行 INIT。详见 [issue #7](docs/known-issues.md#外部设备安装问题issue-7v015-已修复)。

更新文档/issue 时只写脱敏摘要：命令结果、状态码、哈希、应用 ID/名称、时间线；不要附完整串口日志、镜像、addon、token、账号或设备身份信息。回滚步骤见 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) §7.4。

## 5. 仍需完成（Handoff TODO）

1. 对照[机内实测](docs/release-0.1.6.2.md)，继续核验 r2 自动化首装、单版本和双版本升级、长待机及多轮唤醒。
2. 在另一台干净设备和新 IPSW 上验证整套工具。SenPlayer、微信输入法、第三方语音客户端、微信通话与支付需单独验收。
3. 在持久启动状态下再下载/安装一个免费 App，补齐“重启后新下载/安装”验收。
4. 多轮重启与长时间稳定性；核对登录会话、收据持久化与应用更新。
5. 已解决：#4 微信启动崩溃（见 [微信修复记录](docs/wechat-8.0.81.md)）与 #5 哔哩哔哩视频播放；#7 的四类外部设备问题已在 v0.1.5 skill 中修复（设备端到端待验证）。抖音卡首帧（#6）在机内正式版复测通过。待处理的有 QQ 飞车安装和运行验证、自带 Music 无法正常播放；社区 #10 AirDrop 与 #11 多账号 FairPlay 仍 open、本版未处理；均属应用/系统兼容或应用自研运行时问题，非商店链路。
6. 付费购买/订阅/内购、未登录浏览商店未验证。
7. 应用索引旧缓存跨启动失效的根因；`0061` 的 `ls-store-rebuilt-4` 标记前置仍保留（流程已由 skill 固化）；唤醒的连续十次/整夜/低电量/全亮度范围。
8. 如需公开、可独立重建的完整运行层：把设备 token 从运行层剥离/改为可配置，并产出不含 token 的 addon/trust 重建流程；本发布有意未包含。

---

## 6. 来源与链接

- 项目仓库：https://github.com/JeremyGeeker/opd2515-ipados-lab
- [本版本发布](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.6.3)
- 文档索引：https://github.com/JeremyGeeker/opd2515-ipados-lab/blob/main/docs/README.md
- 变更日志：https://github.com/JeremyGeeker/opd2515-ipados-lab/blob/main/CHANGELOG.md
- 贡献与安全：https://github.com/JeremyGeeker/opd2515-ipados-lab/blob/main/CONTRIBUTING.md · https://github.com/JeremyGeeker/opd2515-ipados-lab/blob/main/SECURITY.md
- [自动全屏、音频和微信实测](docs/release-0.1.6.2.md) · [历史更新器资料](docs/tablet-updater.md)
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

- 遵守[免责声明与非商业引用声明](docs/disclaimer.md)。第三方不得以营利或商业目的引用本仓库，也不得以项目方名义招揽收费服务。向机主说明实测条件和恢复风险，避免承诺安装结果。
- 主线自有原创代码、补丁和文档适用[非商业许可 1.0](LICENSE)。不得将其用于收费代装等商业服务。区分[上游材料和旧版本](UPSTREAM.md#许可范围)，不要替换上游许可或把历史版本的许可沿用到新内容。
- v0.1.6 中的 `OPD 更新` 和 `opd_bridge.py` 仅保留历史源码。本版不提供更新 IPA。旧版生成的桥接私钥只保留在本机。
- 本发布不包含 Apple、OPPO 或其他厂商的专有固件、iPadOS 源码/IPSW/OS 镜像、账号数据、设备身份文件或 DRM 内容；不包含运行层 addon、trustcache、p17 镜像/备份或 `opd-debugd` token。
- 本地重建的 AG01 内核使用 OPD2515 UniXNU/XNU 构建树与社区补丁。请核对各上游许可。
- 这是非官方社区实验，与 Apple、OPPO、Qualcomm 无隶属或认可关系；使用风险由使用者自行承担。

---

## English quick summary (for agents)

- **v0.1.6.3, installer r2.** The final NEXT build uses ag01 with the Aweme-only A829 driver and two sensor nodes. See [tests and rollback](docs/release-0.1.6.3.md). Use fresh work and state directories. Build the kernel, device tree, vroot and matching runtime locally.
- Apply the 172 XNU series and the four ag01 board changes. Apply the WeChat board patch before the display patch. The final 24A446 configuration contains 23 entries, including the two display rules and the two WeChat rules. Then apply the two sensor nodes and verify their HID usages separately from the 23 rules.
- The full-screen build booted without USB three times. The first two boots used the title `0.1.6.2`, first with two iPadOS entries and then with one. After a manual title-only change, the third boot displayed `iPad OS - v0.1.6.2` in full and reached the desktop. The complete r2 installer still needs hardware validation.
- Inspect a complete local p17 backup before updating. Keep existing single or dual layouts and leave any Stable files intact. A fresh installation first boots Stable, then shows only the new version after the initial NEXT update. For unsupported layouts, stop and check the [recovery instructions](INSTALL_FROM_ZERO.md#74-回滚).
