# AppleAuthStore XNU 补丁（0056–0060）

这五个补丁是 OPD2515 iPadOS 27.0.1（24A446）XNU 构建系列在 166 补丁基线上追加的增量，位于 `source/board/opd2515/patches/xnu-ipados27/`，按 `series` 顺序应用后得到 171 补丁内核（`kernel-next.macho`，SHA-256 `07d7eb09…`）。

| 序号 | 补丁 | SHA-256 | 作用 |
|---|---|---|---|
| 0056 | [0056-opd2515-apple-auth-store-inject.patch](0056-opd2515-apple-auth-store-inject.patch) | `ecfea2270ab12a5767c779859d40894c9a8a9b1aa9de92dc3b89ed82f4f803b7` | `ios-auth-compat=1` / `ios-store-compat=1` 的 DYLD 注入与 AMFI CSID 兼容；内置 `PE_builtin_boot_args` 默认启用 |
| 0057 | [0057-opd2515-csops-entitlements-teamid.patch](0057-opd2515-csops-entitlements-teamid.patch) | `8ed082bf8681d1860d641db80b5780ae94f931801f7e8dc8ac2804ae5a3043d2` | 重基 `csops-entitlements-teamid`，让 CS_OPS_ENTITLEMENTS_BLOB / CS_OPS_TEAMID 读取嵌入式 XML entitlements/TeamID |
| 0058 | [0058-opd2515-vmm-hide-expand.patch](0058-opd2515-vmm-hide-expand.patch) | `9c93525c40c9d682ff6d35c1cc63abcef60665af2a971382a756e6dae80a7d26` | 扩展 `vmm-hide` 缓冲与默认进程列表（含 App Store/ams/accountsd 等） |
| 0059 | [0059-opd2515-apple-auth-store-mount.patch](0059-opd2515-apple-auth-store-mount.patch) | `cd347c82aa126981ba7e9410d51e4b365fc9026e81ea63ce1e374de267302335` | 在 exec 路径以 union 方式挂载 `/private/var/ngpu/{lib,bin}` 到 `/usr/lib`、`/usr/libexec` |
| 0060 | [0060-opd2515-jetpack-cache-sandbox.patch](0060-opd2515-jetpack-cache-sandbox.patch) | `6b585ac0fa6c15b213976e532edcf4fecf44f20177dcd8b03b01eef236edd401` | 对 Apple JetEngine/Store 平台二进制放行只读 JetPackCache 访问（fuxi 来源） |

## 重要依赖

**内核不能单独启动。** 0056 会向 `akd`、`accountsd`、`appstored`、`installd` 等进程注入 `/usr/lib/libunixnu_apple_auth_store.dylib`，0059 会挂载 `/private/var/ngpu/lib` 与 `/private/var/ngpu/bin`。如果 Next 槽运行层 addon / owner trust 不包含对应的 AppleAuthStore 兼容库、daemon 与信任哈希，相关进程可能无法启动。请与匹配的运行层一起使用；不要只替换 `kernel-next.macho`。

## 来源与许可

- 基线与前序补丁来自 OPD2515 iPadOS 27 的 UniXNU 构建树；见仓库 [UPSTREAM.md](../../UPSTREAM.md) 与 `upstreams.json`。
- 0056/0059 参考 `UniXNU/UniXNU-fuxi#122` 的注入/挂载思路；0060 来自 fuxi 的 JetPackCache sandbox 放行。
- 完整 XNU 源码树和 166 个前序补丁不包含在本仓库中；本目录只提供 AppleAuthStore 相关的五个增量补丁，便于审计与本项目内核产物对应。
- 修改与补丁保留原项目许可与署名；本仓库原创内容采用 [BSD-2-Clause-Patent](../../LICENSE)。Apple、OPPO 及其他专有固件/二进制不在本仓库中。
