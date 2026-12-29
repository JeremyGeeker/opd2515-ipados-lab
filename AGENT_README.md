# OPD2515 iPadOS Lab v0.1.0 — Agent / 维护者执行指南

> 面向其他 AI Agent 与维护者的执行文档。  
> 版本：**0.1.0**（2026-12-30） · 目标设备：**OPPO Pad Mini（OPD2515，SM8845P）** · 系统：**iPadOS 27.0.1（24A446）**

本包交付：**已验证内核、完整文档、源码补丁与离线校验工具**。用于在已有的 OPD2515 双系统 NEXT/p17 环境中校验、复现或继续推进 AppleAuthStore 与商店修复。

> [!WARNING]
> **内核不能单独刷入。** 它要求 Next 槽同时存在匹配的 AppleAuthStore 运行层 addon 与 owner trust。二者包含设备专属 `opd-debugd` token，**不包含在本发布中**。没有匹配运行层时只能做离线校验和阅读，**不要写入 p17**。

---

## 0. 当前已验证状态（2026-12-30）

| 项目 | 状态 | 证据 |
|---|---|---|
| 原生 App Store 登录、获取/购买、下载、安装（免费应用） | ✅ 已实测 | [商店 Phase 2 实测](docs/store-phase2.md) |
| 王者荣耀 `com.tencent.smoba` | ✅ **120 FPS** | 安装成功；机主实测 120 帧流畅运行；进程运行中，无 smoba 崩溃报告 |
| QQ 音乐 `com.tencent.QQMusic` | ✅ 完整可用 | 购买 → 下载 → 安装 → 打开/播放正常（`guid,dt,ua` 模式） |
| 抖音 `com.ss.iphone.ugc.Aweme` | ✅ 可运行 | 声音正常，视频画面卡顿（视频渲染路径，非商店链路） |
| 微信 `com.tencent.xin` | ⚠️ 安装成功 / 启动崩溃 | 购买、下载、安装及 `WeChat.sinf` 成功；启动崩溃在 UIKit 初始化阶段，非商店链路 |
| p17 Next 槽持久化 | ✅ 已验证 | `boot=esp`、内核 `a37fbc5a-8c066d76`；重启后登录会话与已安装应用保留；[p17 持久化记录](docs/p17-persist.md) |
| 重启后新的 App Store 下载/安装 | ⏳ 待补测 | 持久启动后账号会话已保留、购买历史已加载；新下载尚未复测 |
| 未登录状态浏览商店 | ⏳ 本轮未复测 | 前期基线记录见 [商店移植评估](docs/store-port.md) |

**不在本轮范围 / 已知问题**：微信启动崩溃、抖音视频画面卡顿、部分安装的收据获取 `Code=5002`（安装仍成功）、付费购买/订阅/内购未测试、长期多轮重启稳定性未测试。

---

## 1. 包内容与校验值

发布包根目录（解压后）：

| 路径 | 说明 |
|---|---|
| `README.md` | 本文件 |
| `manifest.json` | 机器可读的版本、文件哈希、兼容性与执行约束 |
| `SHA256SUMS` | 包内所有文件的 SHA-256 |
| `kernel/kernel-next.macho` | **171 补丁 AppleAuthStore 内核**，97,271,808 B，SHA-256 `07d7eb0910f7959481413886c90d96cd692faa454976556c362996fd25d8b9a5` |
| `docs/` | `p17-persist.md`、`store-phase2.md`、`store-phase2-evidence.md`、`known-issues.md`、`store-port.md`、`display-wake.md`、`app-index.md` |
| `patches/0001-display-wake.patch`、`0002-store-seed-parents.patch`、`0003-apple-auth-store-guid-align.patch` | 项目增量补丁 |
| `patches/xnu/0056…0060` | 本项目的 5 个 AppleAuthStore XNU 补丁（见 [patches/xnu/README.md](patches/xnu/README.md)） |
| `tools/verify_release.py` | 离线校验脚本（哈希、内核构建标记） |
| `reference/unixnu.toml` | 已验证的 OPD2515 p17 启动菜单参考；**不要盲目覆盖你设备上的配置** |
| `UPSTREAM.md`、`upstreams.json`、`LICENSE` | 构建来源、版本校验与许可 |

离线校验（任何 Agent 都可以先执行）：

```sh
python3 tools/verify_release.py
```

预期输出 `PASS: release 0.1.0 verified ...`。脚本会核对全部文件 SHA-256、内核大小与 SHA-256，并检查内核中的关键构建标记（`_csops_extract_teamid_from_blob`、`[apple-auth-store] lib mount`、`ios-auth-compat=1`、`ios-store-compat=1`、`unixnu-fp-pager=1` 等）。

---

## 2. 已验证的完整组合（p17 Next 槽）

本发布只包含**内核**。完整可启动组合中，Next 槽的另外两个文件属于设备专属运行层，**未随包发布**：

| 文件（p17 `unixnu_esp` 内） | SHA-256 | 是否随包发布 |
|---|---|---|
| `EFI/UniXNU/Payloads/kernel-next.macho` | `07d7eb0910f7959481413886c90d96cd692faa454976556c362996fd25d8b9a5` | ✅ `kernel/kernel-next.macho` |
| `EFI/UniXNU/Payloads/kernel-next.macho.gpuaddon` | `2174b0e027ed4c5562d3d1e864a31558f6dc178e89e8294908f1fd9e2b802fa6` | ❌ 含 `opd-debugd` token |
| `EFI/UniXNU/Payloads/kernel-next.macho.trustcache` | `fd4dfc5f910a0d798a6dfea07302cbe5b27c330df002a5373476996db067a7e7` | ❌ owner trust |

其他已确认事实：

- 写入前 p17（AppSync + `opd-debugd` 基线）SHA-256：`75b4e7a2fd2f88dc75ee71bd16e878f068d482ab43ebde90e1d8b7b27fbd5ab1`
- 写入后 p17 SHA-256：`930f40c54674d2940206a5c8381b5602983722accae9c8bfdf3f8ccfa2bad04c`
- 内核构建号：`a37fbc5a-8c066d76`；`boot=esp`
- Next 启动参数（保留原 `unixnu.toml`，无需修改）：`… appsync=1 lite=1`
- 内核内置 `PE_builtin_boot_args` 默认启用 `ios-auth-compat=1 ios-store-compat=1 unixnu-fp-pager=1`，不依赖 `unixnu.toml` 显式出现
- 未改变的文件：Stable 槽全部文件、`unixnu.toml`、Next 的 ADT/vroot、`scratch-data.img`、`IDENTITY.BIN`、`UniXNU.efi`、`DarwinBoot.efi`、GPT、p16 根卷/数据卷头、ColorOS
- 持久化配置：`/private/var/db/unixnu-auth/store_align.txt` = `guid`（数据卷上）；上游源码默认同样是 `guid`

> 其余 OPD2515 设备的 p17 会因设备身份文件而不同；不要把上面的 p17 整盘哈希套用到别的设备，也不要试图从本发布重建整盘 p17。只按第 4 节流程更新 Next 槽文件。

---

## 3. 硬性约束（必须遵守）

1. **不碰 Stable**：Stable 槽保持原版回退。只更新 Next 槽中的运行层/内核文件；不要写 GPT、loader、p16 根卷/数据卷头或 ColorOS 分区。
2. **不公开设备秘密**：运行层 addon/trustcache、p17 镜像/备份、`opd-debugd` token、完整串口日志、账号、邮箱、密码、验证码、Cookie、DSID、ECID、序列号、`store_guid` 具体值均不得进入公开仓库、issue、release 或聊天记录。备份请只留在本机。
3. **内核不能单独刷入**：没有匹配的 AppleAuthStore 运行层时，不要将 `kernel/kernel-next.macho` 写入 p17；相关进程可能因注入缺失/信任缺失而无法启动。
4. **写入窗口**：p17 写入只在 **ColorOS root ADB** 下进行；先在主机侧验证当前 p17 哈希与备份，再写入；每条区段的旧内容、新内容与最终 512 MiB 读回都要校验。不要在 iPadOS 运行时直接写 p17。
5. **授权与合规**：这是非官方社区移植实验。仅使用设备所有者本人的 Apple ID、仅安装/使用有权使用的应用，遵守 Apple 条款与当地法律；不要用于绕过他人账号、付费内容或 DRM。公开分发前请自行核对所在地法律与许可要求。
6. **不要滥用调试服务**：`opd-debugd` 监听局域网 TCP/UDP，无 TLS；不要暴露到公网；仅安装你有权使用的 IPA。
7. **内核产物披露**：发布的内核为本地构建的 prelinked XNU；其中包含构建机本地源码路径（`/Users/...`）用于符号/调试信息。已抽查不含 `opd-debugd` token、账号标识、设备身份文件、ECID/序列号；如你需要路径完全脱敏的内核，请从源码树以 `-fdebug-prefix-map`/`-ffile-prefix-map` 重新构建并重新验证，而不是修改本二进制。

---

## 4. 其他 Agent 执行流程

> 仅在具备以下全部条件时继续：设备所有者在场/已授权；能够进入 ColorOS 并使用 root ADB；已取得与内核匹配的 AppleAuthStore 运行层 addon + owner trust（哈希见第 2 节）；已备份 p17。任一条件不满足：**停在第 0 步，只做离线校验**。

### Step 0 — 离线校验（所有 Agent 必做）

```sh
python3 tools/verify_release.py
```

不要跳过失败项。确认包内 `kernel/kernel-next.macho` 的 SHA-256 为 `07d7eb09…`。

### Step 1 — 读取并确认约束

阅读 `manifest.json`、[docs/p17-persist.md](docs/p17-persist.md)、[docs/store-phase2.md](docs/store-phase2.md) 与 `reference/unixnu.toml`。确认设备型号、系统版本与目标一致。

### Step 2 — 备份 p17（只读）

进入 ColorOS，确认 root ADB 可用；备份完整 `/dev/block/sda17`（512 MiB）到本机私有目录并校验 SHA-256。备份含设备 token/身份与引导数据，**不得上传/提交/发送**。记录：
- `blockdev --getss /dev/block/sda17` 应为 `4096`；
- p17 旧 SHA-256（本例基线为 `75b4e7a2…`；若你的设备不同，先分析差异，不要盲写）。

如你是在维护者工作区内操作，已有 `apple-auth-phase2/p17_apply.py` 及配套 guard/回滚脚本；该脚本含设备专属路径与预期哈希，未随公开包发布。使用前先做干跑（不带 `--write`）。

### Step 3 — 取得并核验匹配运行层

取得 AppleAuthStore 运行层 `gpuaddon` 与 `trustcache`（哈希见第 2 节）；它们必须与本次内核匹配，且来源可信（维护者私有包或从公开源重新构建）。若没有匹配运行层或哈希不一致：**停止，不要继续写 p17**。

可复现来源：
- 上游 PR：[UniXNU/AppleAuthStore #13](https://github.com/UniXNU/AppleAuthStore/pull/13)
- 本机实测分支：[JeremyGeeker/AppleAuthStore `opd2515-phase2`](https://github.com/JeremyGeeker/AppleAuthStore/tree/opd2515-phase2)
- 内核源码增量补丁：[patches/xnu/](patches/xnu/)（完整 171 补丁树与构建流程不在本发布内）

### Step 4 — 组装并校验新 Next 槽

以你自己的 p17 备份为基底，只替换 Next 槽的三个文件：
- `EFI/UniXNU/Payloads/kernel-next.macho` → 包内 `kernel/kernel-next.macho`
- `EFI/UniXNU/Payloads/kernel-next.macho.gpuaddon` → 匹配运行层 addon
- `EFI/UniXNU/Payloads/kernel-next.macho.trustcache` → 匹配 owner trust

保留 `unixnu.toml`、Stable 槽、Next 的 ADT/vroot、`scratch-data.img`、`IDENTITY.BIN`、`UniXNU.efi`、`DarwinBoot.efi` 等不变。主机侧验证：
- 新旧镜像仅 3 个文件不同；
- 目标文件哈希与第 2 节一致；
- `fsck_msdos -n` 通过；
- 记录新 p17 的 SHA-256（本例为 `930f40c5…`）。

### Step 5 — 只写 Next 槽并做三重校验

在 ColorOS root ADB 下写入。推荐使用经验证的分块写入器（仅写入新旧镜像不同的 4 KiB 区段）并执行：
1. 写前校验：设备 p17 全盘哈希 == 备份哈希；每个旧区段哈希匹配；
2. 写入后逐区段校验新区段哈希；
3. 写完全盘 512 MiB 回读，SHA-256 必须等于预期新 p17 哈希；
4. 保护检查：GPT、ColorOS 引导、p16 根卷/数据卷头、loader 哈希不变。

任何一步不匹配立即停止，不要继续写入。写入记录与 p17 备份只保存在本机。

### Step 6 — 重启并验收（iPadOS NEXT）

1. 重启，长按音量上+电源进入第一层菜单，选 **iPadOS 27**；第二层保持默认 **NEXT**（不要选 Stable）。
2. 预期串口/健康信息：
   - `[opd-id] build_id=a37fbc5a-8c066d76 … boot=esp`
   - `[sys] health … fault_mask=0x0 smmu_err=0`
   - `unixnu-anisetted /health` 返回 `store_align: "guid"`，服务已 provisioned
   - `amsengagementd`、`itunesstored`、`appstored`、`accountsd`、`AppStore`、`storekitd` 日志出现 `store alignment mode=0x1 guid_len=12`
   - App Store 自动恢复，账号会话活跃，已安装应用保留
3. 若失败：第二层菜单选 **STABLE - iPadOS 27** 回退；或在 ColorOS root ADB 下写回备份 p17 并全盘回读校验。

### Step 7 — 交接记录

更新文档/issue 时只写脱敏摘要：命令结果、状态码、哈希、应用 ID/名称、时间线；不要附完整串口日志、镜像、addon、token、账号或设备身份信息。

---

## 5. 仍需完成（Handoff TODO）

1. 在持久启动状态下再下载/安装一个免费 App，补齐“重启后新下载/安装”验收。
2. 多轮重启与长时间稳定性；核对登录会话、收据持久化与应用更新。
3. 微信启动崩溃（UIKit 初始化阶段，非商店链路）与抖音视频画面卡顿（视频渲染路径）分别定位。
4. 付费购买/订阅/内购、未登录浏览商店未验证。
5. 如需公开、可独立重建的完整运行层：需要把设备 token 从运行层剥离/改为可配置，并产出不含 token 的 addon/trust 重建流程；本发布有意未包含。

---

## 6. 来源与链接

- 项目仓库：https://github.com/JeremyGeeker/opd2515-ipados-lab
- 本版本发布：https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.0
- 商店 Phase 2：[docs/store-phase2.md](docs/store-phase2.md)
- p17 持久化：[docs/p17-persist.md](docs/p17-persist.md)
- 脱敏证据：[docs/store-phase2-evidence.md](docs/store-phase2-evidence.md)
- 已知问题：[docs/known-issues.md](docs/known-issues.md)
- AppleAuthStore 上游修复：[PR #13](https://github.com/UniXNU/AppleAuthStore/pull/13)
- 实测分支：[JeremyGeeker/AppleAuthStore `opd2515-phase2`](https://github.com/JeremyGeeker/AppleAuthStore/tree/opd2515-phase2)

## 7. 许可与免责声明

- 本仓库原创工具/文档/补丁采用 [BSD-2-Clause-Patent](LICENSE)；上游组件与补丁保留各自许可（见 [UPSTREAM.md](UPSTREAM.md)）。
- 本发布不包含 Apple、OPPO 或其他厂商的专有固件、账号数据、设备身份文件或 DRM 内容；不包含运行层 addon、trustcache、p17 镜像/备份或 `opd-debugd` token。
- 本内核二进制由开源的 OPD2515 UniXNU/XNU 构建树编译，并带有社区补丁与本地构建路径（见第 3 节第 7 条）；使用者需自行确认分发与使用符合适用许可与法律。
- 这是非官方社区实验，与 Apple、OPPO、Qualcomm 无隶属或认可关系；使用风险由使用者自行承担。

---

## English quick summary (for agents)

- **Release 0.1.0** contains the verified 171-patch `kernel-next.macho` (SHA-256 `07d7eb09…`), documentation, source patches and `tools/verify_release.py`.
- Verified on OPD2515 / iPadOS 27.0.1 (24A446): native App Store sign-in, purchase, download and installation work; Honor of Kings runs at 120 FPS; p17 Next slot was updated and verified on a persistent `boot=esp` boot (login session and installed apps retained).
- **The kernel is not standalone.** It requires the matching AppleAuthStore runtime addon (`2174b0e0…`) and owner trust (`fd4dfc5f…`). Those are device-specific and contain an `opd-debugd` token, so they are intentionally **excluded** from this public release. Do not write the kernel to p17 without them.
- Never publish addons, trust caches, p17 images/backups, tokens, account data, ECIDs/serials or full serial logs. Never touch the Stable slot.
- Run `python3 tools/verify_release.py` first. Follow sections 4–7 of the Chinese guide above for the guarded p17 procedure and rollback.
- Known boundaries: WeChat installs but crashes during launch; Douyin video rendering stutters; a new App Store download after the persistent reboot and long-term stability are not yet re-tested.
- The kernel binary embeds local build-machine source paths (`/Users/...`); no token, account identifier, or device identity was found in it.
