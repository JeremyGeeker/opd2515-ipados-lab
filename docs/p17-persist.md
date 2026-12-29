# p17 持久化：Next 槽写入与持久启动验证

日期：2026-12-30（Asia/Shanghai）

设备：OPPO Pad Mini（OPD2515，SM8845P）  
系统：iPadOS 27.0.1（24A446）

p17（`unixnu_esp`，512 MiB FAT32）的 Next 槽已从 debugd 版更新为 AppleAuthStore Phase 2 运行层，并完成持久启动验证。写入前的 RAM-only 实测见 [商店 Phase 2 实测](store-phase2.md)。

> **后续状态（2026-12-30，v0.1.1）**：本页记录的是 v0.1.0 写入与持久启动。随后发现 v0.1.0 内核在 AppleAuthStore 重建时丢失了唤醒（0001）与 LaunchServices 索引重建（0061）两项修复；v0.1.1 已重建 172 补丁内核（`02486c97…`，构建号 `a37fbc5a-wakeindex02`）并准备 5 文件 Next 更新包（dry-run 通过）。机主选择暂不写入设备，因此当前 p17 仍为 `930f40c5…`、当前内核仍为 `07d7eb09…`（v0.1.0）。候选 p17 镜像（主机侧）为 `e6efc902…`，实际写入后的整盘哈希以回读为准。升级步骤见 [从 0 到 1 安装指南](../INSTALL_FROM_ZERO.md) §7。

## 结果摘要

- **已持久启动**：串口 `[opd-id] build_id=a37fbc5a-8c066d76 release=v0.5.0 git=a37fbc5a boot=esp slot=unknown`，`[sys] health` 报 `fault_mask=0x0 smmu_err=0`。
- **商店配置生效**：`unixnu-anisetted /health` 返回 `store_align=guid`；`amsengagementd`、`itunesstored`、`appstored`、`accountsd`、`AppStore`、`storekitd` 均记录 `store alignment mode=0x1 guid_len=12`。
- **登录会话保留**：重启后 App Store 自动恢复；iTunesStore 账号保持活跃，凭证校验成功（03:01:00），购买历史加载成功。开机时首次静默校验出现过一次 301，随后成功。
- **应用保留**：QQ 音乐、微信、抖音、王者荣耀、AppSyncProbe 的安装包都在；王者荣耀进程在重启后运行中，无 smoba 崩溃报告。
- **尚未复测**：重启后新的 App Store 下载/安装、应用更新、长时间多轮重启稳定性。微信启动崩溃与抖音视频画面卡顿仍在，均非商店链路。

## p17 写入信息

| 项目 | 值 |
|---|---|
| 写入前 p17 SHA-256 | `75b4e7a2fd2f88dc75ee71bd16e878f068d482ab43ebde90e1d8b7b27fbd5ab1`（AppSync + `opd-debugd`，内核 `a37fbc5a-wakeroll02`） |
| 写入后 p17 SHA-256 | `930f40c54674d2940206a5c8381b5602983722accae9c8bfdf3f8ccfa2bad04c` |
| `kernel-next.macho` | `07d7eb0910f7959481413886c90d96cd692faa454976556c362996fd25d8b9a5`（171 补丁 AppleAuthStore 内核，构建号 `a37fbc5a-8c066d76`） |
| `kernel-next.macho.gpuaddon` | `2174b0e027ed4c5562d3d1e864a31558f6dc178e89e8294908f1fd9e2b802fa6`（Phase 2 运行层 addon） |
| `kernel-next.macho.trustcache` | `fd4dfc5f910a0d798a6dfea07302cbe5b27c330df002a5373476996db067a7e7`（8 模块，含 compat/anisetted/nacd/sapd 与 launchd 哈希） |
| 变化文件 | 仅上述 3 个 Next 槽文件 |
| 未改变 | Stable 槽全部文件、`unixnu.toml`、Next 的 ADT/vroot、`scratch-data.img`、`IDENTITY.BIN`、`UniXNU.efi`、`DarwinBoot.efi`、GPT、p16 根卷/数据卷头、ColorOS |
| 写入范围 | 69 个 4 KiB 区段，共 124,448,768 字节 |
| 回读校验 | 完整 512 MiB p17 读回 SHA-256 与目标一致；GPT/ColorOS/root/loader/data 保护检查通过 |
| 主机侧校验 | 新旧镜像仅 3 个目标文件不同；`fsck_msdos -n` 通过 |

写入在 ColorOS root ADB 下完成：写入前逐区段校验旧内容与整个 p17 哈希；写入后逐区段校验并全盘回读。旧的 `75b4e7a2…` 镜像已归档，可回滚到 debugd 版；第二层菜单的 `STABLE - iPadOS 27` 保持原版回退。回滚脚本为 `apple-auth-phase2/p17_rollback.py`。

`/private/var/db/unixnu-auth/store_align.txt` 在数据卷上保持为 `guid`，因此 Phase 2 运行层（默认 `guid,dt,ua`、实验开关可调）在本次持久启动中只启用 GUID 对齐。上游源码的默认值已改为 `guid`（见 [PR #13](https://github.com/UniXNU/AppleAuthStore/pull/13)）。

设备专属 p17 镜像、addon、trust 与备份含 `opd-debugd` token，不进入本仓库；这里只记录哈希、配置和脱敏验证结果。

## 持久启动验证

- 串口：`[opd-id] build_id=a37fbc5a-8c066d76 … boot=esp`、`[sys] health: … fault_mask=0x0 smmu_err=0`。
- 运行进程：`SpringBoard`、`accountsd`、`appstored`、`AppStore`、`akd`、`amsaccountsd`、`itunescloudd`、`amsengagementd`、`unixnu-anisetted`、`unixnu-nacd`、`unixnu-sapd` 均在运行。
- 兼容层：[Phase 2](store-phase2.md) 的 GUID 对齐日志覆盖 6 个商店/账号进程；`auth_native` 走 `ua_mac=0 lu=0`，保持原生 iOS UA。
- 商店会话：App Store 自动启动，账号保持活跃，凭证校验成功，购买历史加载成功。
- 应用：QQ 音乐、微信、抖音、王者荣耀安装包保留；王者荣耀重启后运行中。微信仍出现启动崩溃报告；抖音视频画面卡顿未变。
- 脱敏证据：[store-phase2-evidence.md](store-phase2-evidence.md)。

## 后续

1. 在持久启动状态下再下载/安装一个免费应用，确认重启后的新购买、下载、安装与收据流程。
2. 多轮正常重启与长时间稳定性验证；核对 `store_align` 配置与会话长期保留。
3. 微信启动崩溃与抖音视频画面卡顿分别按应用/系统兼容性和视频渲染路径跟进。
