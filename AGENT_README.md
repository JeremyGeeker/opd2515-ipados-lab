# OPD2515 iPadOS Lab v0.1.4（微信修复 + 文档更新） — Agent / 维护者执行指南

> 面向其他 AI Agent 与维护者的执行文档。  
> 版本：**0.1.4**（2026-12-30；微信 8.0.81 启动闪退修复 + 状态文档更新，内核二进制仍为 v0.1.1 的 172 补丁版本） · 目标设备：**OPPO Pad Mini（OPD2515，SM8845P）** · 系统：**iPadOS 27.0.1（24A446）**

本包交付：**已验证内核、从 0 到 1 安装指南、项目总览、完整文档、源码补丁、主机测试、全部公开工具、本地运行层合并工具与离线校验工具**。用于在 OPD2515 双系统环境中校验、复现或继续推进 AppleAuthStore 与商店修复。**BL 解锁本身仅参考原项目；BL 解锁后的 GBL/Root 核验、p16 创建、SHNGROOT、构建、p17、运行层与 Next 更新全部直接写在 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) 中**（参考项目与作者致谢见该指南 §12）。

> **v0.1.4 是微信兼容性与文档更新**：新增 [微信 8.0.81 启动崩溃修复](docs/wechat-8.0.81.md) 的两条 `WeChat` `text_fixups`、重建 ADT 的步骤与实机验证；同步当前设备状态（v0.1.1 内核 + 219eddb 运行层 + 微信修复 ADT）与剩余已知问题。**内核二进制（`02486c97…`）仍与 v0.1.1 相同；ADT、运行层与 vroot 不随公开包发布。** 发布包继续镜像公开仓库结构，包含 `tests/`、全部公开 `tools/`、文档索引、CHANGELOG/CONTRIBUTING/SECURITY 与 GitHub 模板。v0.1.1–v0.1.3 保留供审计。

> [!WARNING]
> **内核不能单独刷入。** 它要求 Next 槽同时存在匹配的 AppleAuthStore 运行层 addon 与 owner trust。二者包含设备专属 `opd-debugd` token，**不包含在本发布中**。没有匹配运行层时只能做离线校验和阅读，**不要写入 p17**。

> [!IMPORTANT]
> **v0.1.1 重要修正**：v0.1.0 内核（`07d7eb09…`，构建号 `a37fbc5a-8c066d76`）在 AppleAuthStore Phase 0 重建时**丢失了显示唤醒补丁（0001）与 LaunchServices 索引重建补丁**。v0.1.1 内核（`02486c97…`，构建号 `a37fbc5a-wakeindex02`，172 补丁）已重新合并这两项修复与 AppleAuthStore 补丁，并已在维护者设备的 NEXT 槽实机启动验证（2026-12-30）。v0.1.2/v0.1.3 未改变内核二进制；v0.1.4 的微信修复只改 ADT `text_fixups`，内核二进制仍与 v0.1.1 相同。原因与验证见 [wakeroll02 实机验证](docs/wakeroll02-verification.md) 与 [微信修复记录](docs/wechat-8.0.81.md)。

---

## 0. 当前状态（2026-12-30）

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
| 重启后新的 App Store 下载/安装 | ⏳ 待补测 | 持久启动后账号会话已保留、购买历史已加载；新下载尚未复测 |
| 未登录状态浏览商店 | ⏳ 本轮未复测 | 前期基线记录见 [商店移植评估](docs/store-port.md) |

**不在本轮范围 / 已知问题**：抖音卡首帧（#6）、QQ 飞车下载提示设备不兼容、自带 Music 无法正常播放、部分安装的收据获取 `Code=5002`（安装仍成功）、付费购买/订阅/内购未测试、长期多轮重启稳定性未测试、应用索引旧缓存失效根因未定位、唤醒未覆盖连续十次/整夜/低电量/全亮度范围。微信（#4）与哔哩哔哩（#5）已修复并关闭。应用兼容问题的证据与待验证项见 [known-issues.md 应用兼容问题](docs/known-issues.md#应用兼容问题2026-12-30最新状态)。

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
| `docs/README.md` | 文档索引、当前状态快照、按身份阅读路径与文档约定 |
| `docs/` | `wechat-8.0.81.md`、`wakeroll02-verification.md`、`p17-persist.md`、`store-phase2.md`、`store-phase2-evidence.md`、`known-issues.md`、`store-port.md`、`display-wake.md`、`app-index.md` |
| `patches/0001-display-wake.patch`、`0002-store-seed-parents.patch`、`0003-apple-auth-store-guid-align.patch` | 项目增量补丁 |
| `patches/xnu/0056…0061` | 6 个 XNU 增量补丁（AppleAuthStore 5 个 + LaunchServices 索引重建 1 个），见 [patches/xnu/README.md](patches/xnu/README.md) |
| `patches/xnu/KeyStoreProbe-bootargs.diff` | 构建期内置启动参数修改（`ios-auth-compat=1 ios-store-compat=1 unixnu-fp-pager=1`） |
| `tools/verify_release.py` | 离线校验脚本（哈希、内核构建标记、敏感文件排除、包布局） |
| `tools/check_docs.py` | 文档相对链接/锚点/代码围栏、敏感信息模式与版本同步检查 |
| `tools/build_auth_runtime.py` | 本地运行层合并工具（AppleAuthStore 4 KiB 产物 + 基准 addon/trust → 新 addon/trust） |
| `tools/check_apps.py`、`tools/check_store.py`、`tools/check_wake.py`、`tools/make_app_probe.py` | 只读检查与唤醒回归工具（`check_wake.py --fetch` 需要网络） |
| `tests/` | 主机回归测试（含 `test_docs.py` 与 `test_probe.py` 等）；离线运行 |
| `reference/unixnu.toml` | 已验证的 OPD2515 p17 启动菜单参考；**不要盲目覆盖你设备上的配置** |
| `.github/` | Issue 表单、PR 模板与 Host regression CI 配置 |
| `UPSTREAM.md`、`upstreams.json`、`LICENSE` | 构建来源、版本校验与许可 |

离线校验与自检（任何 Agent 都可以先执行；前三条不需要网络）：

```sh
python3 tools/verify_release.py
python3 -B -m unittest discover -s tests -v
python3 tools/check_docs.py
```

预期输出 `PASS: release 0.1.4 verified ...`、全部主机测试通过、`PASS: documentation checks passed ...`。`verify_release.py` 会核对全部文件 SHA-256、包内必需文件与内核关键构建标记（AppleAuthStore 10 项 + 索引/唤醒 5 项）；`check_docs.py` 核对链接、锚点、代码围栏、敏感信息模式与版本号同步。可选运行 `python3 tools/check_wake.py --fetch`（从 GitHub 读取固定版本上游文件并在临时目录编译）。

---

## 2. 目标完整组合（v0.1.1 内核 / v0.1.4 微信修复）与当前设备状态

> **当前设备状态（2026-12-30 晚）**：维护者平板已升级 p17 Next 到 **v0.1.1 内核**（`a37fbc5a-wakeindex02`，172 补丁）+ **219eddb 运行层** + **微信修复 ADT**（`82df2c4c…`，添加两条 WeChat `text_fixups`）；p17 整盘 `7ec6ac0d…`。NEXT 启动、Data 挂载、App Store、QQ、王者荣耀、英雄联盟手游、B 站与微信（启动至登录页，机主确认修复）均已验证；Stable 保持旧组回退。微信修复只改 ADT，内核二进制与运行层未变。详见 [微信修复记录](docs/wechat-8.0.81.md)。

本发布包含**内核、完整文档、补丁、主机测试与全部公开工具**。完整可启动组合中，Next 槽其余文件属于设备专属运行层，**未随包发布**：

| 文件（p17 `unixnu_esp` 内） | SHA-256 | 是否随包发布 |
|---|---|---|
| `EFI/UniXNU/Payloads/kernel-next.macho` | `02486c9729ad78137c278e7cfe71fbede8cf7aead54997471995baf3cf5ff5c1` | ✅ `kernel/kernel-next.macho` |
| `EFI/UniXNU/Payloads/kernel-next.macho.adt` | `82df2c4c9bb009b81d289e3585d8bd9c120d78b186af26f8b3db14f20819f1ae` | ❌ 由本地内核构建 `./unixnu payload` 生成，从 payload 提取；含本机 `unique-chip-id` |
| `EFI/UniXNU/Payloads/kernel-next.macho.gpuaddon` | `849b5af11c01d7b02c073cd464f4fa97e0460f7fb4abbd1bd29cdda15879715b` | ❌ 含 `opd-debugd` token；用 `tools/build_auth_runtime.py` 本地合成（219eddb 运行层） |
| `EFI/UniXNU/Payloads/kernel-next.macho.trustcache` | `cf109d3ff9e8b4910c050f4149e319aa7989e7740dc4a03b7565cd47fe447662` | ❌ 设备专属 owner trust；随运行层本地生成（219eddb 运行层） |

其他已确认事实：

- 当前 p17（v0.1.1 + 微信修复 ADT）SHA-256：`7ec6ac0d869ffedf4f1e3a79bba6f4de2aa2ad29d2eb5923f74eca3eaecb0d52`；回滚备份（v0.1.1 旧 ADT）为 `deb6abb1df44bfc0db0388833e47505e8a54ea352a1fe3448dbde64609ec6969`（仅维护者设备；不跨设备通用）
- 内核 ADT：`82df2c4c9bb009b81d289e3585d8bd9c120d78b186af26f8b3db14f20819f1ae`（`/chosen/text-fixups` 1222 B，21 条）；`vroot` 保持 `73d974be70a2e6951b60c6e114049dfdfafcf050514e88bcf5360dd38d5d0db8`
- 内核构建号：`a37fbc5a-wakeindex02`；172 补丁；当前设备 NEXT 已确认 `build_id=a37fbc5a-wakeindex02` 并正常挂载 Data
- Next 启动参数（保留原 `unixnu.toml`）：`… appsync=1 lite=1`；Stable 保持 `appsync=0`
- 内核内置 `PE_builtin_boot_args` 默认启用 `ios-auth-compat=1 ios-store-compat=1 unixnu-fp-pager=1`，不依赖 `unixnu.toml` 显式出现
- 未改变的文件：Stable 槽、`unixnu.toml`、Next 的 ADT 之外的 vroot、`scratch-data.img`、`IDENTITY.BIN`、`UniXNU.efi`、`DarwinBoot.efi`、GPT、p16 根卷/数据卷头、ColorOS
- 持久化配置：`/private/var/db/unixnu-auth/store_align.txt` = `guid`（数据卷上）；上游源码默认同样是 `guid`
- 微信 Next 更新只改 `kernel-next.macho.adt`（`atomic_upgrade_p17.py --slot next` 会重写同样的 addon/trust/toml 内容，但文件哈希不变；Stable 不动）；5/5 冷读通过、`IDENTITY.BIN` 未动。串口出现 `text-fixup: WeChat+0x16484000 (16 bytes) applied` 与 `+0x16484010 (12 bytes) applied`。

> 其余 OPD2515 设备的 p17 会因设备身份文件、数据卷与 FAT 元数据而不同；不要把上面的 p17 整盘哈希套用到别的设备，也不要试图从本发布重建整盘 p17。按 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) 只更新 Next 槽文件。

---

## 3. 硬性约束（必须遵守）

1. **不碰 Stable**：Stable 槽保持原版/基线回退。只更新 Next 槽；不要写 GPT、loader、p16 根卷/数据卷头或 ColorOS 分区。
2. **不公开设备秘密**：运行层 addon/trustcache、p17/p16 镜像与备份、`opd-debugd` token、完整串口日志、账号、邮箱、密码、验证码、Cookie、DSID、ECID、序列号、`store_guid` 具体值均不得进入公开仓库、issue、release 或聊天记录。备份只留在本机。
3. **内核不能单独刷入**：没有匹配的 AppleAuthStore 运行层时，不要将 `kernel/kernel-next.macho` 写入 p17；相关进程可能因注入缺失/信任缺失而无法启动。
4. **iPadOS 源码/Apple 资产必须本地组装，不得出现在发布包**：Apple IPSW/DMG/OS 镜像、VROOT/SHNGROOT、Data seed、厂商固件、XNU/UniXNU 源码树与完整上游补丁集、AppleAuthStore 构建产物均不在本发布中。按 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) 在本机组装，产物只留本机。
5. **重建陷阱**：`./unixnu kernel` 每次重新准备 XNU 并只应用 `series` 补丁；`0001` 不在 `series` 中（需直接应用板级补丁），`0061` 必须写入 `series`。v0.1.0 内核就是因此丢失了两项修复；重建后必须检查标记与源码（见 §4 Step 4）。
6. **写入窗口**：p17 写入只在 **ColorOS root ADB** 下进行；先完整备份 p17；推荐用上游 `atomic_upgrade_p17.py --slot next` 做原子写入、冷读校验与 `IDENTITY.BIN` 不变检查；再做整盘回读。不要在 iPadOS 运行时直接写 p17。
7. **BL 解锁前置 / 解锁后安装**：**BL 解锁本身**（降级、部署 GBL、解锁 Bootloader、KernelSU Root 方法）参考原项目 `GuangYiDing/OPPO-Pad-Mini-macOS-Release` 的 [UNLOCK_AND_ROOT_GUIDE.md](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/blob/a37fbc5ac46bce28b51e70884ec14977ab74fd40/docs/UNLOCK_AND_ROOT_GUIDE.md)；**解锁后的完整安装流程已直接写在 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) §3.2–§8**（GBL/Root 核验、p16 创建、SHNGROOT、构建、p17、运行层、Next 更新、验收/回滚）。本发布不提供解锁工具、降级 ROM 或厂商固件，也不复制绕过官方校验的步骤。未完成 BL 解锁前停止。
8. **授权与合规**：这是非官方社区移植实验。仅使用设备所有者本人的 Apple ID、仅安装/使用有权使用的应用，遵守 Apple 条款与当地法律；不要用于绕过他人账号、付费内容或 DRM。
9. **不要滥用调试服务**：`opd-debugd` 监听局域网 TCP/UDP，无 TLS；不是启动/商店所必需；不要暴露到公网或分享 `.token`；仅安装你有权使用的 IPA。
10. **内核产物披露**：发布内核为本地构建的 prelinked XNU；其中包含构建机本地源码路径（`/Users/...`，本版共 2,449 处）用于符号/调试信息。已抽查不含 `opd-debugd` token、账号标识、设备身份文件、ECID/序列号；如需要路径完全脱敏的内核，请从源码树以 `-fdebug-prefix-map`/`-ffile-prefix-map` 重新构建并重新验证，而不是修改本二进制。

---

## 4. 其他 Agent 执行流程（详细步骤见 INSTALL_FROM_ZERO.md）

> 仅在具备以下全部条件时继续：设备所有者在场/已授权；已按原项目完成 BL 解锁/GBL/Root；能够进入 ColorOS 并使用 root ADB；已取得或本地构建与内核匹配的运行层；已备份 p17。任一条件不满足：**停在离线校验**。

### Step 0 — 离线校验（所有 Agent 必做）

```sh
python3 tools/verify_release.py
python3 -B -m unittest discover -s tests -v
python3 tools/check_docs.py
```

不要跳过失败项。确认包内 `kernel/kernel-next.macho` 的 SHA-256 为 `02486c97…`；`python3 tools/check_wake.py --fetch` 为可选网络检查。

### Step 1 — 读取约束与指南

阅读 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md)、`manifest.json`、[docs/p17-persist.md](docs/p17-persist.md)、[docs/wakeroll02-verification.md](docs/wakeroll02-verification.md) 与 `reference/unixnu.toml`。确认设备型号、系统版本、BL/Root/GBL 状态与目标一致。

### Step 2 — 设备前置与备份（只读/本地）

按 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) §2–§3 核验设备、BL/GBL/Root 与 p16/p17；p16 不存在时按 §3.3 直接创建（含 GPT/在线 F2FS 缩容/回读验收）；对当前 p17 做完整 512 MiB 备份并记录 SHA-256；对 GPT/efisp/BOOTENTRIES 使用上游 `backup_device.py`。备份含设备秘密，**不得上传**。

### Step 3 — 本地组装基线（如尚未完成）

按 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) §4：克隆固定上游 flasher 与 6 个锁定仓库，应用 Build #51.7 补丁；只读提取本机固件；从官方 24A446 IPSW 本地解密、组装 SHNGROOT v2 并写入 p16、生成 Data 种子（§4.5）；构建基线运行层、内核与启动镜像；安装/验证 p17 基线双槽（Stable 与 Next 均为基线）。**所有 iPadOS 源码/资产/产物只留在本机。**

### Step 4 — 应用本项目补丁并重建 172 补丁内核

按 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) §5：
- 应用 [patches/0001-display-wake.patch](patches/0001-display-wake.patch)；
- 把 `patches/xnu/0056…0061` 复制进工作区并在 `series` 中按顺序追加（`0061` 必须在 `0055` 之后）；
- 应用 [patches/xnu/KeyStoreProbe-bootargs.diff](patches/xnu/KeyStoreProbe-bootargs.diff)；
- `./unixnu kernel && ./unixnu payload`，确认 172 个 patch 应用、`OPD_BUILD_ID` 自定，并检查 §5.4 列出的全部标记（含 `.opd-ls02-`、`[opd-index]`、`[opd-apps]`、`[dpu] wake bl fallback`）。

若要启用微信 8.0.81 兼容性修复：按 [docs/wechat-8.0.81.md](docs/wechat-8.0.81.md) 与 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) §5.5，在 `os_overrides."ipados-27.0.1-24A446".payload.text_fixups` 加入两条 `WeChat` 规则后重新生成 payload/ADT（内核二进制不需要重编）。

若是在维护者工作区内操作，已有 `apple-auth-phase2/p17_apply.py` 等设备专属脚本；它们未随公开包发布。公开流程优先使用上游工具与 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) 的命令。

### Step 5 — 本地构建并合并 AppleAuthStore 运行层

按 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) §6：从 `JeremyGeeker/AppleAuthStore` 分支 `opd2515-phase2`（`808f303`）以 `--pagesize 4096` 构建 4 个产物，核对 CDHash；用 [tools/build_auth_runtime.py](tools/build_auth_runtime.py) 把产物合并进你的基准运行层，生成 `appsync-addon.bin` 与 `appsync-owner-trust.bundle`。维护者当前 219eddb 运行层下输出为 `849b5af1…` / `cf109d3f…`（旧 v0.1.0 基准为 `2174b0e0…` / `fd4dfc5f…`）；若你使用不同的基准运行层，输出哈希会不同，但 AppleAuthStore CDHash 必须一致。

### Step 6 — 只更新 Next 槽

按 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) §7：组装 5 文件 `esp-update`（新内核、payload 中提取的新 ADT、合并 addon/trust、参考 `unixnu.toml`、`SHA256SUMS.txt`）；`atomic_upgrade_p17.py --upgrade-dir ./esp-update --slot next --dry-run` 后执行；确认 `IDENTITY.BIN` 未变、冷读 5/5 通过、Stable 与其他文件未动；建议再做 512 MiB 全盘回读。**不要使用 `--rotate-to-next`**（该选项针对 Stable 升级路径）。

### Step 7 — 重启验收与交接

从 ColorOS 重启，第一层选 **iPadOS 27**，第二层保持默认 **NEXT**。按 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) §8 验收：`build_id=a37fbc5a-wakeindex02`、`/health store_align=guid`、六个商店/账号进程 `store alignment mode=0x1 guid_len=12`、App Store 登录/购买/下载/安装、`[opd-index]`/`[opd-apps]`/`[opd-files]` 指标与锁屏唤醒；如已加入微信修复，确认 `/chosen/text-fixups` 为 1222 B，串口出现两条 `text-fixup: WeChat+0x16484000/0x16484010` 且微信启动至扫码登录页（维护者设备 NEXT 日志中 `[opd-id]` 的 `boot=` 字段为 `ramdisk`，请结合启动菜单/ADT/debugd 判断）。失败则选 **STABLE - iPadOS 27** 或写回 p17 备份。

更新文档/issue 时只写脱敏摘要：命令结果、状态码、哈希、应用 ID/名称、时间线；不要附完整串口日志、镜像、addon、token、账号或设备身份信息。回滚步骤见 [INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md) §7.4。

---

## 5. 仍需完成（Handoff TODO）

1. 在持久启动状态下再下载/安装一个免费 App，补齐“重启后新下载/安装”验收。
2. 多轮重启与长时间稳定性；核对登录会话、收据持久化与应用更新。
3. 已解决：#4 微信启动崩溃（见 [微信修复记录](docs/wechat-8.0.81.md)）与 #5 哔哩哔哩视频播放。仍未解决：抖音卡首帧（#6）、QQ 飞车下载提示设备不兼容、自带 Music 无法正常播放；均属应用/系统兼容或应用自研运行时问题，非商店链路。
4. 付费购买/订阅/内购、未登录浏览商店未验证。
5. 应用索引旧缓存跨启动失效的根因；唤醒的连续十次/整夜/低电量/全亮度范围。
6. 如需公开、可独立重建的完整运行层：把设备 token 从运行层剥离/改为可配置，并产出不含 token 的 addon/trust 重建流程；本发布有意未包含。

---

## 6. 来源与链接

- 项目仓库：https://github.com/JeremyGeeker/opd2515-ipados-lab
- 本版本发布：https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.4
- 文档索引：https://github.com/JeremyGeeker/opd2515-ipados-lab/blob/main/docs/README.md
- 变更日志：https://github.com/JeremyGeeker/opd2515-ipados-lab/blob/main/CHANGELOG.md
- 贡献与安全：https://github.com/JeremyGeeker/opd2515-ipados-lab/blob/main/CONTRIBUTING.md · https://github.com/JeremyGeeker/opd2515-ipados-lab/blob/main/SECURITY.md
- 从 0 到 1 安装指南：[INSTALL_FROM_ZERO.md](INSTALL_FROM_ZERO.md)
- 商店 Phase 2：[docs/store-phase2.md](docs/store-phase2.md)
- p17 持久化：[docs/p17-persist.md](docs/p17-persist.md)
- 唤醒/索引验证：[docs/wakeroll02-verification.md](docs/wakeroll02-verification.md)
- 已知问题：[docs/known-issues.md](docs/known-issues.md)
- 应用兼容 issues：[#4 微信启动崩溃（已关闭）](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/4) · [#5 哔哩哔哩视频无法播放（已关闭）](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/5) · [#6 抖音卡首帧](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/6)
- 上游解锁/Root/分区教程：[GuangYiDing/OPPO-Pad-Mini-macOS-Release](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/blob/a37fbc5ac46bce28b51e70884ec14977ab74fd40/docs/UNLOCK_AND_ROOT_GUIDE.md)
- 上游 iPadOS 刷机 Build #51.7：[aigogogo123/opd2515-ipados27-flasher](https://github.com/aigogogo123/opd2515-ipados27-flasher)
- AppleAuthStore 上游修复：[PR #13](https://github.com/UniXNU/AppleAuthStore/pull/13)
- 实测分支：[JeremyGeeker/AppleAuthStore `opd2515-phase2`](https://github.com/JeremyGeeker/AppleAuthStore/tree/opd2515-phase2)

## 7. 许可与免责声明

- 本仓库原创工具/文档/补丁采用 [BSD-2-Clause-Patent](LICENSE)；上游组件与补丁保留各自许可（见 [UPSTREAM.md](UPSTREAM.md)）。
- 本发布不包含 Apple、OPPO 或其他厂商的专有固件、iPadOS 源码/IPSW/OS 镜像、账号数据、设备身份文件或 DRM 内容；不包含运行层 addon、trustcache、p17 镜像/备份或 `opd-debugd` token。
- 本内核二进制由开源的 OPD2515 UniXNU/XNU 构建树编译，并带有社区补丁与本地构建路径（见第 3 节第 10 条）；使用者需自行确认分发与使用符合适用许可与法律。
- 这是非官方社区实验，与 Apple、OPPO、Qualcomm 无隶属或认可关系；使用风险由使用者自行承担。

---

## English quick summary (for agents)

- **Release 0.1.4 is a WeChat-compatibility and documentation update.** It ships the **same 172-patch kernel binary as v0.1.1** (`kernel-next.macho`, SHA-256 `02486c97…`, build `a37fbc5a-wakeindex02`) and adds [docs/wechat-8.0.81.md](docs/wechat-8.0.81.md): the two `WeChat` `text_fixups`, the rebuilt ADT (`82df2c4c…`, not shipped; contains this device's `unique-chip-id`), host/device evidence and reproduction steps. The maintainer tablet runs v0.1.1 + the 219eddb runtime + the WeChat-fix ADT (p17 Next `7ec6ac0d…`); Stable remains the fallback. Bilibili (#5) and WeChat (#4) are fixed and closed; Douyin first-frame freeze (#6), QQ Speed incompatibility and built-in Music playback remain known issues. The release package still mirrors the public repository layout, including `tests/`, all public `tools/`, `docs/`, patches and `.github/` templates. Release 0.1.3 was a documentation and packaging refresh; 0.1.2 made the 0→1 installation guide direct; 0.1.1 restored the wake and LaunchServices index fixes lost in 0.1.0.
- v0.1.0's kernel (`07d7eb09…`) had lost the wake and LaunchServices index fixes during the AppleAuthStore rebuild. v0.1.1 restores both in source and binary, and the maintainer device has now booted the exact combined v0.1.1 binary on its NEXT slot (2026-12-30); the earlier hardware verification (three boots, two fully unplugged; wakeroll02) is documented in `docs/wakeroll02-verification.md`.
- **The kernel is not standalone.** It requires the matching AppleAuthStore runtime addon (`849b5af1…` with the 219eddb runtime) and owner trust (`cf109d3f…`). Those are device-specific, contain an `opd-debugd` token, and are intentionally **excluded** from this public release; the same applies to the ADT, which embeds the device's `unique-chip-id`. Follow `INSTALL_FROM_ZERO.md` §6 to build them locally, and add the two WeChat `text_fixups` before rebuilding the ADT. Do not write the kernel to p17 without them.
- **iPadOS source and Apple binaries must be assembled locally.** This release contains no Apple IPSW/OS images, XNU/UniXNU source trees, vendor firmware, runtime addons, p17 images or Data seeds. Never publish addons, trust caches, p17/p16 images/backups, tokens, account data, ECIDs/serials or full serial logs.
- **Bootloader unlock itself is the only precondition that references the original project** ([GuangYiDing/OPPO-Pad-Mini-macOS-Release](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/blob/a37fbc5ac46bce28b51e70884ec14977ab74fd40/docs/UNLOCK_AND_ROOT_GUIDE.md)). **Everything after BL unlock — GBL/root verification, p16 partitioning, SHNGROOT v2, local iPadOS assembly, patched kernel, AppleAuthStore runtime, p17 baseline and Next update — is now included directly in `INSTALL_FROM_ZERO.md` (§3.2–§8)**, with the reference projects and authors credited in §12. This project still ships no unlock tools, downgrade ROMs or vendor firmware and does not reproduce the unlock exploit steps. Only proceed on the owner's own device with explicit authorization.
- App-compatibility status: [#4 WeChat launch crash](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/4) and [#5 Bilibili playback](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/5) are fixed and closed; [#6 Douyin](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/6) remains open (audio and first frame visible, then frozen). QQ Speed download incompatibility and built-in Music playback failure are tracked in `docs/known-issues.md`.
- Never touch the Stable slot. Write p17 only under ColorOS root ADB, with a verified backup, per-file cold verification, `IDENTITY.BIN` check and full readback. Use `atomic_upgrade_p17.py --slot next`; do not use `--rotate-to-next`.
- Run `python3 tools/verify_release.py`, `python3 -B -m unittest discover -s tests -v` and `python3 tools/check_docs.py` first (the optional `tools/check_wake.py --fetch` needs network). Known boundaries: Douyin freezes on the first frame (#6); QQ Speed download reports device incompatibility; built-in Music does not play properly; a new App Store download after the persistent reboot, app updates, receipt persistence (`Code=5002` on some installs), long-term stability and unauthenticated/paid store flows are not yet verified.
- The kernel binary embeds local build-machine source paths (`/Users/...`, 2,449 occurrences); no token, account identifier or device identity was found in it. Rebuild from source with prefix mapping if a path-stripped kernel is required; do not edit this binary.
