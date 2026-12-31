# OPD2515 iPadOS Lab v0.1.6.2 · Agent 与维护者指南

2026-12-31 · OPPO Pad Mini（OPD2515）· iPadOS 27.0.1（24A446）

**先看[本次发布和实机验收](docs/release-0.1.6.2.md)。** ag01 合入三项音频改动和一项 GPU 改动。设备树新增两条全屏规则。维护者设备验证了机内 ag01 和临时全屏版本，尚未将自动全屏写入 NEXT。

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
| 抖音 `com.ss.iphone.ugc.Aweme` | ⚠️ 卡首帧 | 41.7.0；有声音、首帧可见但画面停住；首帧后 TTVideoEngine 未继续提交新帧；[issue #6](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/6) |
| 微信 8.0.81 | [启动和登录后崩溃](docs/wechat-8.0.81.md) | 先前隔离版完成登录，本轮已登录账户主界面与通讯录切换正常 |
| 哔哩哔哩通用版 9.25.1 | 列表上下各 57 像素黑边降到 0，重开与上下点击、滑动正常 | 本轮核对自动布局。历史 #5 视频播放问题见[应用兼容记录](docs/known-issues.md) |
| 内置麦克风 | 语音备忘录跨熄屏连续录音，回放有声 | 驱动确认一次熄屏唤醒，处理 2,723 个周期，输入未静音，掉样和溢出均为 0 |
| QQ / 英雄联盟手游 | ✅ 运行未发现异常 | 机主确认 |
| QQ 飞车 / 自带 Music | ⚠️ 已知问题 | QQ 飞车下载提示“设备不兼容”；自带 Music 无法正常播放 |
| 显示唤醒（issue #1） | ✅ 已修复并实机验证 | 补丁 0001；wakeroll02 三次启动（两次全程拔线）恢复画面并解锁；v0.1.1 已在本机 NEXT 实机启动验证。[验证记录](docs/wakeroll02-verification.md) |
| 应用索引（issue #2） | ✅ 已修复并三轮验证 | XNU 补丁 0061；三次启动均 8 应用/16 项文件通过、`matched=1 saved=1 failed=0 roll=1`；v0.1.1 已在本机 NEXT 实机启动验证。[验证记录](docs/wakeroll02-verification.md) |
| NEXT 与 RAM | 机内为 ag01 和 21 条规则 | 23 条规则的组合从内存引导一次通过。未持久部署全屏规则 |
| 一键安装 Agent Skill | [设备本地重建](docs/oneclick-install.md) | 尚未在另一台干净设备和新 IPSW 上完成端到端实测 |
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
| `reference/unixnu.toml` | 已验证的 OPD2515 p17 启动菜单参考；**不要盲目覆盖你设备上的配置** |
| `.github/` | Issue 表单、PR 模板与 Host regression CI 配置 |
| `UPSTREAM.md`、`upstreams.json`、`LICENSE` | 构建来源、版本校验与许可 |

**下载**　选择 [v0.1.6.2](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.6.2) 的完整源码发行包或独立 Skill。先核对对应的 SHA-256。下列命令在解压后的完整发行包根目录执行，GitHub 自动生成的源码归档没有发行清单。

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
| ADT | 机内基线为 21 条、1,222 字节。全屏版为 23 条、1,410 字节 | 构建匹配设备的 ADT。核对原有 19 条、两条显示规则、末尾两条微信规则 |
| vroot | 与当前内核和设备对应 | 从本次 payload 提取 |
| addon 与 trustcache | 219eddb 运行层 | 按[安装指南](INSTALL_FROM_ZERO.md) §6 在本机组装 |
| 菜单 | 正常重启回机内 NEXT，原 Stable 可选 | 自动组包使用参考配置，NEXT 标题改为 `0.1.6.2 NEXT`。自定义菜单需按 §7 手工保留 |

单看 `ag01` 构建号或串口的 `boot=esp` 无法区分这两套配置。还需比对活动设备树、实际窗口尺寸和启动记录。

- Next 启动参数（保留原 `unixnu.toml`）：`… appsync=1 lite=1`；Stable 保持 `appsync=0`
- 内核内置 `PE_builtin_boot_args` 默认启用 `ios-auth-compat=1 ios-store-compat=1 unixnu-fp-pager=1`，不依赖 `unixnu.toml` 显式出现
- 持久化配置：`/private/var/db/unixnu-auth/store_align.txt` = `guid`（数据卷上）；上游源码默认同样是 `guid`
- 本次临时测试没有写 p17。正常重启会退出本次显示实验，但应用仍使用原数据卷。保留机内基线与原 Stable 两个回退选项。

---

## 3. 硬性约束（必须遵守）

1. **不碰 Stable**：Stable 槽保持原版/基线回退。只更新 Next 槽；不要写 GPT、loader、p16 根卷/数据卷头或 ColorOS 分区。
2. **不公开设备秘密**：运行层 addon/trustcache、p17/p16 镜像与备份、`opd-debugd` token、完整串口日志、账号、邮箱、密码、验证码、Cookie、DSID、ECID、序列号、`store_guid` 具体值均不得进入公开仓库、issue、release 或聊天记录。**v0.1.6 桥接的 URL token、`<state-dir>/bridge/identity/` 私钥、`bridge/apply-*.log`、demo 6 文件包与 `state.json`** 同样只留在本机；含 token 的 URL 不要截图或粘贴到公开渠道。备份只留在本机。
3. **内核不能单独刷入**：没有匹配的 AppleAuthStore 运行层时，不要将单独构建的 `kernel-next.macho` 写入 p17；相关进程可能因注入缺失/信任缺失而无法启动。
4. **iPadOS 源码/Apple 资产必须本地组装，不得出现在发布包**：Apple IPSW/DMG/OS 镜像、VROOT/SHNGROOT、Data seed、厂商固件、XNU/UniXNU 源码树与完整上游补丁集、AppleAuthStore 构建产物均不在本发布中。按 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) 在本机组装，产物只留本机。
5. **重建陷阱**：`./unixnu kernel` 每次重新准备 XNU 并只应用 `series` 补丁；`0001` 不在 `series` 中（需直接应用板级补丁），`0061` 必须写入 `series`。v0.1.0 内核就是因此丢失了两项修复；重建后必须检查标记与源码（见 §4 Step 4）。
6. **写入窗口**：p17 写入只在 **ColorOS root ADB** 下进行；先完整备份 p17；推荐用上游 `atomic_upgrade_p17.py --slot next` 做原子写入、冷读校验与 `IDENTITY.BIN` 不变检查；再做整盘回读。不要在 iPadOS 运行时直接写 p17。v0.1.6 的 `--force-install` 只供桥接重放，不绕过 `--confirm-write` 或其它门禁；真实写盘完成后仍需人工在启动菜单选 NEXT。
7. **BL 解锁前置 / 解锁后安装**：**BL 解锁本身**（降级、部署 GBL、解锁 Bootloader、KernelSU Root 方法）参考原项目 `GuangYiDing/OPPO-Pad-Mini-macOS-Release` 的 [UNLOCK_AND_ROOT_GUIDE.md](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/blob/a37fbc5ac46bce28b51e70884ec14977ab74fd40/docs/UNLOCK_AND_ROOT_GUIDE.md)；**解锁后的完整安装流程已直接写在 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) §3.2–§8**（GBL/Root 核验、p16 创建、SHNGROOT、构建、p17、运行层、Next 更新、验收/回滚）。本发布不提供解锁工具、降级 ROM 或厂商固件，也不复制绕过官方校验的步骤。未完成 BL 解锁前停止。
8. **授权与合规**：这是非官方社区移植实验。仅使用设备所有者本人的 Apple ID、仅安装/使用有权使用的应用，遵守 Apple 条款与当地法律；不要用于绕过他人账号、付费内容或 DRM。
9. **不要滥用调试服务**：`opd-debugd` 监听局域网 TCP/UDP，无 TLS；不是启动/商店所必需；不要暴露到公网或分享 `.token`；仅安装你有权使用的 IPA。
10. **避免泄露设备信息。** 预链接内核可能包含构建路径和设备绑定值。发布时只提供参考摘要，不上传内核、启动包或引导分区副本。
11. **跨机不复用内核、ADT、vroot。** 换设备时须匹配目标芯片标识和卷 UUID，重新构建并从本次 payload 提取配套文件。跨机复用可能导致根卷无法挂载，见 [#7](docs/known-issues.md#外部设备安装问题issue-7v015-已修复)。
12. **使用 skill 的门禁**：不加 `--confirm-write` 时 `run` 只做宿主构建与包校验，不写设备；写 p16 SHNGROOT 还需 `--allow-p16-write`；首次安装必须先手动选择 `INIT`（仅当刚写入新 SHNGROOT）并完成基线 `STABLE` 首次启动，回 ColorOS 后再用 `run --first-boot-done --confirm-write` 升级 Next（见 [SKILL §3](skills/opd2515-ipados27-install/SKILL.md#3-first-time-device-no-p17-yet)）。`verify` 报 `skipped precheck`/`ls_status=-3` 时先启动 Stable 一次；`--strict-cdhashes` 仅强制四个 AppleAuthStore 参考 CDHash（launchd 缓存 CDHash 在 clean base 上本就不同，仅记录；跨工具链差异默认记录）。
13. **菜单核对。** 安装工具会使用发行包的参考菜单。若现有菜单有自定义项，请先停在构建阶段，改按手工步骤组包并复核差异。

---

## 4. 其他 Agent 执行流程（详细步骤见 INSTALL_FROM_ZERO.md）

> 仅在具备以下全部条件时继续：设备所有者在场/已授权；已按原项目完成 BL 解锁/GBL/Root；能够进入 ColorOS 并使用 root ADB；已取得或本地构建与内核匹配的运行层；已备份 p17。任一条件不满足：**停在离线校验**。

> 推荐使用 [v0.1.6.2 安装工具](docs/oneclick-install.md)。首次安装和已有 NEXT 的升级顺序不同。先确认设备状态与备份，再按[安装指南](INSTALL_FROM_ZERO.md)选择路线。

### Step 0 — 离线校验（所有 Agent 必做）

```sh
python3 tools/verify_release.py
python3 -B -m unittest discover -s tests -v
python3 tools/check_docs.py
```

遇到校验失败先排除版本或文件不匹配。可选的 `python3 tools/check_wake.py --fetch` 需要网络。

**Skill 快速入口**

```sh
# 只读检查宿主工具与设备（不写设备）
python3 skills/opd2515-ipados27-install/scripts/opd2515_oneclick_install.py doctor --device

# 已有 p17：不加 --confirm-write 时只做宿主构建与包校验
python3 skills/opd2515-ipados27-install/scripts/opd2515_oneclick_install.py run \
  --ipsw /path/to/iPadOS_27.0.1_24A446_Restore.ipsw
```

确认上述结果后再按需加 `--confirm-write`（首次 p17 另加 `--allow-p16-write`，并在首次启动后运行 `run --first-boot-done --confirm-write`）。完整阶段、退出码与排障见 [docs/oneclick-install.md](docs/oneclick-install.md)、[`SKILL.md`](skills/opd2515-ipados27-install/SKILL.md) 与 [`references/troubleshooting.md`](skills/opd2515-ipados27-install/references/troubleshooting.md)；写盘红线见 [`references/safety-redlines.md`](skills/opd2515-ipados27-install/references/safety-redlines.md)。

### Step 1 — 读取约束与指南

阅读 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md)、[docs/oneclick-install.md](docs/oneclick-install.md)、[`SKILL.md`](skills/opd2515-ipados27-install/SKILL.md)、`manifest.json`、[docs/p17-persist.md](docs/p17-persist.md)、[docs/wakeroll02-verification.md](docs/wakeroll02-verification.md) 与 `reference/unixnu.toml`。确认设备型号、系统版本、BL/Root/GBL 状态与目标一致；若使用安装工具，先阅读 [`references/safety-redlines.md`](skills/opd2515-ipados27-install/references/safety-redlines.md)、[`references/first-time-p16.md`](skills/opd2515-ipados27-install/references/first-time-p16.md) 与 [SECURITY.md](SECURITY.md#平板更新桥接v016安全提示)。

### Step 2 — 设备前置与备份（只读/本地）

按 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) §2–§3 核验设备、BL/GBL/Root 与 p16/p17；p16 不存在时按 §3.3 直接创建（含 GPT/在线 F2FS 缩容/回读验收）——**这一步 skill 不自动执行**，p16 缺失时 `prepare` 会明确停止，建好后重跑即可；对当前 p17 做完整 512 MiB 备份并记录 SHA-256；对 GPT/efisp/BOOTENTRIES 使用上游 `backup_device.py`。备份含设备秘密，**不得上传**。使用 skill 时，`prepare` 会只读探测设备/p16/p17/Data 余量，并在写 p17 前自动备份整盘。

### Step 3 — 本地组装基线（如尚未完成）

按 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) §4：克隆固定上游 flasher 与 6 个锁定仓库，应用 Build #51.7 补丁；只读提取本机固件；从官方 24A446 IPSW 本地解密、组装 SHNGROOT v2 并写入 p16、生成 Data 种子（§4.5）；构建基线运行层、内核与启动镜像；安装/验证 p17 基线双槽（Stable 与 Next 均为基线）。**所有 iPadOS 源码/资产/产物只留在本机。** 使用 skill 时，`bootstrap`/`prepare`/`runtime`/`baseline` 阶段自动完成本节与首次 p17 基线双槽安装；首次启动菜单默认 `STABLE`、不默认 NEXT；写新 SHNGROOT 时另含一次性 `INIT` 条目，由用户手动选择一次，避免无人值守重启反复触发 `data-reset=1`。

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

按 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) §7 组装六文件包，包含同一构建的内核、ADT、vroot、配套 addon、trustcache 和已核准的菜单。先核对原菜单并完整备份，再执行 `atomic_upgrade_p17.py --upgrade-dir ./esp-update --slot next --dry-run`。确认无误、机主授权后才可写入。核对六项冷读结果、原 Stable、`IDENTITY.BIN` 与其他文件。不要使用 `--rotate-to-next`。

### Step 7 — 重启验收与交接

在已完成首次初始化的设备上，进入启动菜单，依次选 iPadOS 27 和 NEXT。按[验收步骤](INSTALL_FROM_ZERO.md) §8 检查实际内核、活动设备树、应用索引、锁屏唤醒及商店状态，再分别复测王者荣耀、哔哩哔哩、录音和微信。异常时先选择 Stable，按 §7.4 核对本机回退材料。

> **首次 p17（p16 已建好、尚无 p17）**：不要直接按默认 NEXT 启动。从 v0.1.5 起，安装工具会先安装 Build #51.7 基线 Stable/Next，并使用默认 `STABLE`、另含一次性 `INIT` 条目（写新 SHNGROOT 时）的首次启动菜单；完成首次启动（手动选择 INIT 一次后回到 STABLE 一次，或已有 SHNGROOT 时 STABLE 一次）并回 ColorOS 后，运行 `run --first-boot-done --confirm-write` 才升级 Next。若串口出现 `[opd-index] skipped precheck` / `ls_status=-3`，先启动 `STABLE - iPadOS 27` 一次生成 `ls-store-rebuilt-4` 标记再切 NEXT（见 [known-issues · issue #7](docs/known-issues.md#外部设备安装问题issue-7v015-已修复)）。`verify --serial-log <log>` 会自动检查这两类日志及两条 WeChat fixup。

更新文档/issue 时只写脱敏摘要：命令结果、状态码、哈希、应用 ID/名称、时间线；不要附完整串口日志、镜像、addon、token、账号或设备身份信息。回滚步骤见 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) §7.4。

## 5. 仍需完成（Handoff TODO）

1. 先区分[本版实测](docs/release-0.1.6.2.md)和未验证场景。全屏配置持久启动、脱线冷启动、长待机及多轮唤醒仍待验证。
2. 在另一台干净设备和新 IPSW 上验证整套工具。SenPlayer、微信输入法、第三方语音客户端、微信通话与支付需单独验收。
3. 在持久启动状态下再下载/安装一个免费 App，补齐“重启后新下载/安装”验收。
4. 多轮重启与长时间稳定性；核对登录会话、收据持久化与应用更新。
5. 已解决：#4 微信启动崩溃（见 [微信修复记录](docs/wechat-8.0.81.md)）与 #5 哔哩哔哩视频播放；#7 的四类外部设备问题已在 v0.1.5 skill 中修复（设备端到端待验证）。仍未解决：抖音卡首帧（#6）、QQ 飞车下载提示设备不兼容、自带 Music 无法正常播放；社区 #10 AirDrop 与 #11 多账号 FairPlay 仍 open、本版未处理；均属应用/系统兼容或应用自研运行时问题，非商店链路。
6. 付费购买/订阅/内购、未登录浏览商店未验证。
7. 应用索引旧缓存跨启动失效的根因；`0061` 的 `ls-store-rebuilt-4` 标记前置仍保留（流程已由 skill 固化）；唤醒的连续十次/整夜/低电量/全亮度范围。
8. 如需公开、可独立重建的完整运行层：把设备 token 从运行层剥离/改为可配置，并产出不含 token 的 addon/trust 重建流程；本发布有意未包含。

---

## 6. 来源与链接

- 项目仓库：https://github.com/JeremyGeeker/opd2515-ipados-lab
- [本版本发布](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.6.2)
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

- 本仓库原创工具/文档/补丁采用 [BSD-2-Clause-Patent](LICENSE)；上游组件与补丁保留各自许可（见 [UPSTREAM.md](UPSTREAM.md)）。
- v0.1.6 中的 `OPD 更新` 和 `opd_bridge.py` 仅保留历史源码。本版不提供更新 IPA。旧版生成的桥接私钥只保留在本机。
- 本发布不包含 Apple、OPPO 或其他厂商的专有固件、iPadOS 源码/IPSW/OS 镜像、账号数据、设备身份文件或 DRM 内容；不包含运行层 addon、trustcache、p17 镜像/备份或 `opd-debugd` token。
- 本地重建的 AG01 内核使用 OPD2515 UniXNU/XNU 构建树与社区补丁。请核对各上游许可。
- 这是非官方社区实验，与 Apple、OPPO、Qualcomm 无隶属或认可关系；使用风险由使用者自行承担。

---

## English quick summary (for agents)

- **v0.1.6.2 is a source release.** Build the kernel, device tree, vroot and device-specific runtime locally. Keep Stable unchanged. The v0.1.6 updater is shelved.
- Apply the 172 XNU series and the four ag01 board changes. Apply the WeChat board patch before the display patch. The final 24A446 configuration contains 23 entries, including the two display rules and the two WeChat rules.
- One RAM boot verified the game controls, Bilibili layout, WeChat tab switching and a microphone recording across sleep. The ag01 kernel also ran on NEXT with the older 21-entry configuration. Persistence of the new display rules remains untested.
- Verify the archive, back up the current device and review menu differences before any authorized update. For custom menus, use the manual workflow in [INSTALL_FROM_ZERO](INSTALL_FROM_ZERO.md).
