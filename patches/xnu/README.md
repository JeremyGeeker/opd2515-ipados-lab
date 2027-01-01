# XNU 增量补丁（0056–0061）与构建说明

这六个补丁是 OPD2515 iPadOS 27.0.1（24A446）XNU 构建系列在 166 补丁基线上追加的增量，位于 `source/board/opd2515/patches/xnu-ipados27/`，按 `series` 顺序应用后得到 **172 补丁内核**（`kernel-next.macho`，构建号 `a37fbc5a-wakeindex02`，SHA-256 `02486c9729ad78137c278e7cfe71fbede8cf7aead54997471995baf3cf5ff5c1`）。

| 序号 | 补丁 | SHA-256 | 作用 |
|---|---|---|---|
| 0056 | [0056-opd2515-apple-auth-store-inject.patch](0056-opd2515-apple-auth-store-inject.patch) | `ecfea2270ab12a5767c779859d40894c9a8a9b1aa9de92dc3b89ed82f4f803b7` | `ios-auth-compat=1` / `ios-store-compat=1` 的 DYLD 注入与 AMFI CSID 兼容；内置 `PE_builtin_boot_args` 默认启用 |
| 0057 | [0057-opd2515-csops-entitlements-teamid.patch](0057-opd2515-csops-entitlements-teamid.patch) | `8ed082bf8681d1860d641db80b5780ae94f931801f7e8dc8ac2804ae5a3043d2` | 重基 `csops-entitlements-teamid`，让 CS_OPS_ENTITLEMENTS_BLOB / CS_OPS_TEAMID 读取嵌入式 XML entitlements/TeamID |
| 0058 | [0058-opd2515-vmm-hide-expand.patch](0058-opd2515-vmm-hide-expand.patch) | `9c93525c40c9d682ff6d35c1cc63abcef60665af2a971382a756e6dae80a7d26` | 扩展 `vmm-hide` 缓冲与默认进程列表（含 App Store/ams/accountsd 等） |
| 0059 | [0059-opd2515-apple-auth-store-mount.patch](0059-opd2515-apple-auth-store-mount.patch) | `cd347c82aa126981ba7e9410d51e4b365fc9026e81ea63ce1e374de267302335` | 在 exec 路径以 union 方式挂载 `/private/var/ngpu/{lib,bin}` 到 `/usr/lib`、`/usr/libexec` |
| 0060 | [0060-opd2515-jetpack-cache-sandbox.patch](0060-opd2515-jetpack-cache-sandbox.patch) | `6b585ac0fa6c15b213976e532edcf4fecf44f20177dcd8b03b01eef236edd401` | 对 Apple JetEngine/Store 平台二进制放行只读 JetPackCache 访问（fuxi 来源） |
| 0061 | [0061-opd2515-launchservices-index-rebuild.patch](0061-opd2515-launchservices-index-rebuild.patch) | `f5e55f7dcc45beebb3ae7515450e754dba84d8f9832bb2ca319e01d79a510284` | 启动预检通过时，把唯一匹配的 LaunchServices `.csstore` 改名为 `.opd-ls02-…bak`，由 `lsd` 重建应用索引；条件不满足或匹配不唯一时跳过。修复 issue #2（[验证记录](../../docs/wakeroll02-verification.md)） |

另有一个**不是 XNU 补丁**的构建期文件修改：

| 文件 | SHA-256 | 作用 |
|---|---|---|
| [KeyStoreProbe-bootargs.diff](KeyStoreProbe-bootargs.diff) | `fb5cdacfb2698013e59e11ade588d12a038b6258cbc2213c89cae65ec0c1269c` | 把 iPadOS 分支的内置启动参数改为 `ios-auth-compat=1 ios-store-compat=1 unixnu-fp-pager=1 …`；iOS 的 `vmm-hide` 由 0058 提供，macOS 分支保留原列表。对 Build #51.7 工作区根目录用 `git apply`。 |

显示唤醒修复（issue #1）是板级源码补丁 [patches/0001-display-wake.patch](../0001-display-wake.patch)，修改 `board/opd2515/package/Opd2515DpuProbe.cpp`，同样在 v0.1.1 内核中。

## 0061 的 `ls-store-rebuilt-4` 前置（#7）与 v0.1.5 skill

0061 在重建索引前要求 `/private/var/ngpu/ls-store-rebuilt-4` 已存在；在从未以 `appsync=0` 启动过的全新 Data 卷上，首次直接启动 172 补丁 Next 可能打印 `[opd-index] skipped precheck` / `ls_status=-3`，随后 SpringBoard 因旧 `.csstore` 循环崩溃（issue #7）。**先在同一个 Data 卷上用 Build #51.7 基线 Stable（`appsync=0`）启动一次**，再切 Next，即可产生该标记。v0.1.5 的一键 skill 将这一顺序固化为 first-time 流程：首次启动菜单默认 `INIT`（写新 SHNGROOT 时）或 `STABLE`，完成首次启动后才允许升级 Next；`verify` 会检查日志中的 `skipped precheck` / `ls_status=-3`。0061 的内核逻辑本身未放宽，仍保留标记前置。

README 与 `INSTALL_FROM_ZERO.md` 的 §5 说明如何在 `series` 中保留 0056–0061；v0.1.5 的 `skills/opd2515-ipados27-install/scripts/apply_lab_patches.py` 会幂等复制这些补丁、追加 `series` 并校验顺序。

## 重要依赖

**内核不能单独启动。** 0056 会向 `akd`、`accountsd`、`appstored`、`installd` 等进程注入 `/usr/lib/libunixnu_apple_auth_store.dylib`，0059 会挂载 `/private/var/ngpu/lib` 与 `/private/var/ngpu/bin`。如果 Next 槽运行层 addon / owner trust 不包含对应的 AppleAuthStore 兼容库、daemon 与信任哈希，相关进程可能无法启动。请与匹配的运行层一起使用；不要只替换 `kernel-next.macho`。运行层的本地构建与合并见 [INSTALL_FROM_ZERO.md](../../INSTALL_FROM_ZERO.md) §6。

0061 的上下文依赖 `0047-opd2515-ipados27-runtime-perf-and-diag.patch`（`native_ls_store_drop` 所在位置），必须排在 0055 之后、按 `series` 顺序应用。`./unixnu kernel` 每次会重新准备 XNU 源码并只应用 `series` 中的补丁；**不写进 `series` 的本地修改会在重建时丢失**。v0.1.0 内核在 AppleAuthStore Phase 0 重建时正是因此丢失了 0001 与索引修复，v0.1.1 已恢复。

## 来源与许可

- 基线与前序补丁来自 OPD2515 iPadOS 27 的 UniXNU 构建树；见仓库 [UPSTREAM.md](../../UPSTREAM.md) 与 `upstreams.json`。
- 0056/0059 参考 `UniXNU/UniXNU-fuxi#122` 的注入/挂载思路；0060 来自 fuxi 的 JetPackCache sandbox 放行；0061 来自本项目 wakeroll02 测试内核的 LaunchServices 索引重建补丁（已实机验证）。
- 完整 XNU 源码树、166 个前序补丁与 Apple iPadOS 源码/镜像**不包含在本仓库中**；本目录只提供本项目增量补丁，便于审计与构建对应内核产物。详见 [INSTALL_FROM_ZERO.md](../../INSTALL_FROM_ZERO.md) 的本地组装说明。
- 原代码、上下文、上游补丁（包括 0060）和受上游条款约束的修改保留其原有许可与署名。只有本项目有权独立授权的原创增量适用[非商业许可](../../LICENSE)，详见[许可范围](../../UPSTREAM.md#许可范围)。Apple、OPPO 及其他专有固件/二进制不在本仓库中。
