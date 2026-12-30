# iPad 端 OPD 更新 App 与 Mac 安全桥接（v0.1.6）

> 适用版本：**v0.1.6**（2026-12-31）· 设备：OPPO Pad Mini（OPD2515 / OP6548L1）· 系统：iPadOS 27.0.1（24A446）
> 目标：在 iPad 上安装原生 **OPD 更新** App，后续在 App 里确认一次，即可由 Mac 桥接自动完成 Next 槽的备份、写入与 6/6 回读；回到 iPadOS 的 NEXT 仍由人在硬件启动菜单选择。
> 内核二进制仍为 v0.1.1 的 172 补丁版本（`02486c97…`，构建号 `a37fbc5a-wakeindex02`）；v0.1.6 没有改内核或运行层；维护者设备仅安装 App 做 `--no-apply` 演练、未写入 p17。**真机 `--no-apply` 演练已通过（未写盘、未重启）；真实 ack → 重启 → 自动写盘整链尚未实机验证**，详见[验证与边界](#验证与边界)。

> [!WARNING]
> **已搁置（2026-12-31 决定，自下一版本起）**：v0.1.6 的 OPD 更新仍需要 Mac——在 Mac 上构建**设备专属**的 6 文件更新包，并由 Mac 桥接在 ColorOS 以 root 写 p17；iPad App 只验签清单并请求重启，**不下载更新包字节、不写盘**。当前没有可供单设备拉取的签名更新包，也没有 iPadOS 侧签名 OTA 写盘服务；回到 `NEXT` 仍需人工启动菜单选择。机主已决定**下个版本搁置 OPD 更新**（v0.1.6 的 App、桥接与 13 项资产保留作历史/审计，不再推荐用于真实更新）。NEXT 更新请继续使用 [一键安装 Agent Skill](oneclick-install.md) 或 [INSTALL_FROM_ZERO.md](../INSTALL_FROM_ZERO.md)。评估依据见[安全边界与后续路线](#安全边界与后续路线)。

## 这是什么

v0.1.6 新增两个配套组件：

| 组件 | 位置 | 作用 |
|---|---|---|
| **OPD 更新** iPadOS App | Release 资产 `OPDUpdate-0.1.6.ipa`（包内 `dist/OPDUpdate-0.1.6.ipa`） | 显示本机内核/系统信息；从 Mac 拉取并验证**签名的更新清单**；确认后通知 Mac，并调用 `opd-debugd` `/v1/power` 重启到 ColorOS；回到 iPadOS 后显示更新结果 |
| **Mac 更新桥接** | [`skills/opd2515-ipados27-install/scripts/opd_bridge.py`](../skills/opd2515-ipados27-install/scripts/opd_bridge.py) | 读取 one-click skill 的本地 6 文件 `esp-update` 包；仅通过局域网提供签名清单/状态/确认三个 JSON 接口；收到 App 确认并检测到 ColorOS ADB 后，自动调用 one-click skill 备份 p17、写入 NEXT、6/6 冷读回读 |

- **App 身份**：bundle id `org.unixnu.opdupdate`，显示名 `OPD 更新`，可执行文件 `OPDUpdate`，版本 `0.1.6`（build `1`），最低 iOS 17，arm64e，ad-hoc 签名（4 KiB 页、SHA-256）；源码与构建脚本在 [`tools/ios/OPDUpdate/`](../tools/ios/OPDUpdate/)。
- **桥接运行条件**：Python 3.11+ 与 `openssl` 命令行工具；默认监听 `0.0.0.0:8787`（仅受信任的家庭局域网）。
- **协议**：schema 1；签名算法 `ecdsa-p256-sha256-der`（原始 65 字节 X9.63 公钥 + DER ECDSA-SHA256 签名），只签名三份路由：`GET /u/<token>/feed.json`、`POST /u/<token>/ack`、`GET /u/<token>/status`。

### 发布资产与 IPA 校验值（v0.1.6）

v0.1.6 共 13 项发布资产（完整清单见 [docs/oneclick-install.md](oneclick-install.md#校验与发布) 与 Release 页面）。其中 IPA 的公开校验值：

| 项 | 值 |
|---|---|
| 资产 / 包内路径 | `OPDUpdate-0.1.6.ipa` / `dist/OPDUpdate-0.1.6.ipa` |
| 大小 / SHA-256 | 343,982 B / `1740a5024999c08c397edbf2bbacaa67689e74766d1a0ba7201b47b720ecb3ff` |
| CDHash / 页大小 | `fe0609a3ce80af95a2d9fc7337b59ccb3e03668c` / `Page size=4096`（SHA-256，ad-hoc） |
| 架构 / 目标 | `arm64e`（thin），iOS 27.0；最低 iOS 17.0，UIDeviceFamily `[1,2]` |
| 签名 / Entitlements | `Signature=adhoc`、`TeamIdentifier=not set`；`codesign --verify --strict --deep` 在解包后的 `OPDUpdate.app` 上通过；entitlements 为 ORGUNIXNU app id/team + `get-task-allow`（与已验证的 AppSyncProbe 安装模型一致） |
| 源码 / 构建 | [`tools/ios/OPDUpdate/`](../tools/ios/OPDUpdate/) 与 `build_ipa.py` |

**它不是什么：**

- 不是把 ADT、vroot、运行层、`unixnu.toml` 的字节通过局域网传给 iPad。**设备专属更新包始终留在 Mac**，App 只拉取并验证清单（文件名、大小、SHA-256、bundle SHA-256、说明）和实时状态。HTTP 响应里没有静态文件、目录列表或包内容下载。
- 不是 iPad 直接写 p17。App 不包含任何写盘路径，只调用 `opd-debugd` 的两个安全回环接口：`/v1/hwinfo`（只读）与 `/v1/power`（已有的控制 App 重启接口）。IPA 内不嵌入 `opd-debugd` token、桥接 token 或任何更新包字节。
- 不是全新的安装器。桥接只用于**已有 p17、已完成首次启动**的升级场景；首次 p16/p17 安装仍走 [one-click skill](oneclick-install.md) 与 [INSTALL_FROM_ZERO.md](../INSTALL_FROM_ZERO.md)。`flow=first-time` 且尚未完成首次启动的设备会被桥接明确拒绝。
- 不是 App 自更新。将来更新 App 本身仍需安装新 IPA；它更新的是 iPadOS 内核/ADT/vroot/运行层这套 6 文件 NEXT 组合。

> **与 AppSyncProbe 的关系**：AppSyncProbe 是约 9.5 KB 的安装探针（“AppSync Probe OK”），没有网络或更新逻辑。`OPD 更新` 是独立的原生 IPA（`org.unixnu.opdupdate`），两者可以同时安装，互不替代；AppSyncProbe 保持不变。
>
> **为什么不做成 iPad 内全自动 OTA**：当前 `opd-debugd` 没有签名 OTA / 写 p17 接口；iPadOS 侧 `kern.opd2515.esp_rw_lease=0`、`/sbin/mount_msdos` 不可用，直接写盘需要新增受租约与签名清单保护的 root 更新服务及挂载/回滚实现。v0.1.6 选择“安全桥接”：把有审计历史的写盘动作留在 Mac 的 one-click skill，把一键触发放到 iPad App。详见[安全边界与后续路线](#安全边界与后续路线)。

## 一次更新的完整流程

```text
iPad（OPD 更新 App）                  Mac（opd_bridge.py + one-click skill）
──────────────────────                  ─────────────────────────────────────
1. 检查更新
   拉取 /feed.json
   验签 ECDSA P-256 + 固定公钥
   显示版本、构建号、6 文件哈希等
                                        2. 启动时已校验本地 esp-update，
                                           只提供签名清单/状态/确认接口
3. 用户确认“一键拉取并更新”
   POST /ack
   ────────────────────────────────▶   4. 收到确认；等待平板重启到 ColorOS
   调用 debugd /v1/power (android)
   （平板开始重启）                     5. 检测到 ColorOS ADB 就绪、root、电量
                                          自动运行 one-click install --mode next \
                                            --confirm-write --force-install
                                          备份 p17 → 原子写 Next → 6/6 冷读
                                          全盘回读 → 记录状态
6. 手动长按 音量上+电源
   → iPadOS 27 → NEXT
   打开 App 拉取 /status
   ◀────────────────────────────────   7. App 显示“已应用”、回读哈希与完成时间
```

四步速览：

1. **Mac 准备更新包**：用 one-click skill 构建并校验 6 文件 `esp-update`（不加 `--confirm-write`，停在“待写设备”）。
2. **Mac 启动桥接**：`opd_bridge.py` 校验 state 与包哈希，打印 feed URL 与公钥指纹；先 `--check` 只读检查。
3. **iPad 确认**：在 `OPD 更新` 里“保存并检查” → 首次连接核对指纹 → 点“一键拉取并更新”；Mac 自动备份 p17、写入 NEXT、6/6 冷读并回读。
4. **手动回到 iPadOS NEXT**：长按 **音量上 + 电源** → `iPadOS 27` → `NEXT - iPadOS 27`；打开 App 查看“已应用”。

**“一键”覆盖到哪里**：App 侧确认一次，Mac 自动完成备份、写入、回读；不需要在 Mac 上再敲命令。**最后回到 iPadOS 的 `NEXT` 仍需要手动按音量上+电源选择启动项**，这是当前硬件启动菜单的限制，桥接不会自动伪造按键或重启回 iPadOS。

## 安全模型

### 能保证的

1. **更新清单经过 ECDSA P-256 签名**：Mac 首次运行生成独立 P-256 密钥（`<state-dir>/bridge/identity/`）；`/feed.json` 返回 `public_key`、`payload`、`signature`。App 用 Security.framework 的 `kSecKeyAlgorithmECDSASignatureMessageX962SHA256` 验证签名后才解析清单；篡改 payload/签名、错误密钥或格式都会被拒绝。
2. **首次接触需人工核对指纹（TOFU + 指纹确认）**：Mac 终端和 App 都显示 `XXXX-XXXX-XXXX-XXXX` 公钥指纹（`key_id` 为原始公钥 SHA-256 前 16 位十六进制）；首次连接时 App 要求用户确认，之后按 `scheme://host:port` 固定该公钥。更换 state 目录或重置身份后指纹变化，App 会拒绝，必须“重置配对”并重新核对。
3. **URL 即 bearer token**：接口路径含 32 字符随机 token（保存在 `<state-dir>/bridge/token`，文件权限 `0600`，跨重启保持不变；`--reset-token` 可立即作废旧 URL）；错误/缺失 token 一律 404。token 与私钥文件永不进入 HTTP 响应或公开包。
4. **局域网只传元数据**：桥接只有 `feed.json`、`status`、`ack` 三个 JSON 路由；没有静态文件、目录列表或文件下载。ADT/vroot/addon/trustcache/`unixnu.toml` 字节、调试 token、P-256 私钥、备份路径都不会出现在响应中；状态消息只使用生成的脱敏文本，不返回日志尾部、主机路径、用户名或命令行。
5. **App 不写盘、不持 token**：App 只访问 `127.0.0.1:2727` 的 `/v1/hwinfo` 与 `/v1/power`，不调用 `/v1/exec`、`/v1/fs/write` 等需要 `X-OPD-Token` 的接口；IPA 内不嵌入 `opd-debugd` token、桥接 token 或任何更新包字节。Power 请求仅在“用户确认 + 桥接明确返回 `reboot:true` 且 `dry_run:false`”时发送（`/v1/power` 使用 `{"mode":"android"}` 与 `X-OPD-Confirm: 1`）。若 `/v1/hwinfo` 报告 `power_available=false`，App 会禁用/取消真实更新（演练模式除外），不会在无法重启的情况下写入。
6. **写盘只走固定命令**：桥接只在收到合法 ack 且检测到 ColorOS 后，以固定参数调用 `opd2515_oneclick_install.py install --mode next --confirm-write --force-install`；不拼接 shell、不接受任意命令。写入前再次核对包哈希、设备型号（OPD2515 / OP6548L1）、解锁状态、root、p17 类型、电量（默认 ≥30%）；用 `flock` 文件锁防止并发；只写 Next，Stable 不动；自动备份 p17 并 6/6 冷读与全盘回读。
7. **防重复触发**：同一包已写入后，桥接默认拒绝再次更新（需 `--allow-reapply` 或重建新包使 `package.completed_at` 更新）；确认请求绑定 `feed_id` 与 `bundle_sha256`；重复 ack 不会启动第二次写入（`accepted`/`waiting_device` 阶段的重复 ack 返回 `duplicate:true, reboot:true`，便于 App 重试重启；`applying`/`dry_run` 阶段返回 `reboot:false`）。
8. **演练模式**：`--no-apply` 下所有接口可联调，但 ack 返回 `dry_run:true`、`reboot:false`，不调用 ADB、不启动安装器、不写盘，App 也不会触发重启。
9. **写入失败可回退**：安装命令失败、超时或状态未推进时桥接进入 `failed`/`timeout`，不会声称成功；备份保留在 `<state-dir>/backups/`，可按 [INSTALL_FROM_ZERO.md §7.4](../INSTALL_FROM_ZERO.md#74-回滚) 用启动菜单选 Stable 或写回备份。

### 不能保证的 / 使用边界

- **传输不加密**：桥接是局域网 HTTP。URL token 与 ECDSA 签名防止随意访问和清单篡改，但不能防止同网段嗅探/中间人读取 token；**不要在公共/不可信 Wi-Fi 使用，不要把端口映射到公网**。若需跨不可信网络，请使用可信 VPN/WireGuard 隧道或后续 HTTPS 方案。
- **首次指纹确认不可省**：首次连接时，如果用户不核对 Mac 终端指纹就直接信任，仍可能信任到冒充的桥接。请逐字核对指纹。
- **主机安全仍是边界**：拥有 Mac 账户或 `state-dir` 写权限的人可以控制更新包与桥接；桥接不提供多用户隔离。请按 [SECURITY.md](../SECURITY.md) 保护 token、私钥、备份与调试日志。
- **真机 `--no-apply` 演练已通过，但未执行真实写入/重启**：维护者设备上的演练验证了 App 安装、签名 feed、TOFU 指纹、hwinfo、ack 与 `dry_run` 状态（见[验证与边界](#验证与边界)）；**真实 ack → 重启 → 自动写盘整链尚未实机验证**。首次真实运行应作为机主在场监督的受控维护操作。
- **硬件启动菜单不能自动选择**：Mac 完成写入后，必须由人通过音量上+电源进入 Boot Menu 选择 `iPadOS 27 → NEXT`；不选 NEXT 就会继续停在 ColorOS 或其它槽位。

## 前置条件

- **设备**：OPPO Pad Mini OPD2515，iPadOS 27.0.1（24A446），已安装并运行过 p17 Next；**首次 p16/p17 尚未完成的设备不能使用桥接**（先把 [one-click skill](oneclick-install.md) 的首次流程走完）。Next 运行层需含 `opd-debugd`（当前 219eddb 运行层/维护者组合包含）：App 通过 `127.0.0.1:2727` 的 `/v1/hwinfo` 读取本机状态与 `power_available`，`power_available` 不可用时真实更新会被禁用（`--no-apply` 演练仍可联调）。
- **Mac**：已有 v0.1.6 包内的 one-click skill 与有效的 state 目录；`state.json` 的 `flow` 为 `upgrade`，或 `first-time` 但已完成首次启动（`first_boot_done=true` 或 install 已完成）。
- **更新包**：`package` 阶段已完成，`<state-dir>/esp-update`（或 state 中 `stages.package.esp_update`）存在且恰好包含 6 个文件 + `SHA256SUMS.txt`：`kernel-next.macho`、`kernel-next.macho.adt`、`kernel-next.macho.vroot`、`kernel-next.macho.gpuaddon`、`kernel-next.macho.trustcache`、`unixnu.toml`。桥接启动时逐个核对 SHA-256、state 记录的 `files` 与包目录（不允许额外文件）；任何改动/多余文件都会拒绝服务。
- **连接**：Mac 与 iPad 在**同一局域网**；Mac 已安装 `adb`（Android Platform-Tools）与 `openssl`；随后用 **USB-C 数据线连接 Mac**（ColorOS ADB 需要 USB）。iPad 首次连接会请求“本地网络”权限，需要允许；若权限弹窗出现在检查过程中，允许后重新点按“保存并检查”即可（见[第三步](#第三步在-ipad-上配置并一键更新)）。
- **电量与权限**：ColorOS 中已授权本机 USB 调试、`su -c id` 为 root；电量建议 ≥50%，桥接默认拒绝 <30% 的写入（`--min-battery` 可调）。iPad 首次连接会请求“本地网络”权限，需要允许。
- **App 安装**：从 Release 下载 `OPDUpdate-0.1.6.ipa`，用你现有的 AppSync / `unixnu-appinst` 安装方式安装（与 AppSyncProbe 相同）。公开包不含任何 token；IPA 是 ad-hoc 签名（4 KiB 页、SHA-256），面向当前双系统环境，不适合普通未越狱 iPad。

## 第一步：在 Mac 上准备更新包

### 已有 p17、尚未写本次包

在 release 解压目录（或 skill 目录）执行；**不要加 `--confirm-write`**，让 skill 只构建/校验并停在“待写设备”：

```sh
python3 skills/opd2515-ipados27-install/scripts/opd2515_oneclick_install.py doctor --device
python3 skills/opd2515-ipados27-install/scripts/opd2515_oneclick_install.py run \
  --ipsw /path/to/iPadOS_27.0.1_24A446_Restore.ipsw
```

完成后确认 `package` 阶段为 `done`，并且 `install` 尚未把本次包写入（或 `package.completed_at` 晚于上次 `install.completed_at`）：

```sh
python3 skills/opd2515-ipados27-install/scripts/opd2515_oneclick_install.py status --json
python3 - <<'PY'
import json, pathlib
s = json.loads(pathlib.Path.home().joinpath("opd2515-oneclick/state.json").read_text())
print("flow:", s.get("flow"), "build_id:", s.get("build_id"))
print("package:", s["stages"]["package"]["status"], s["stages"]["package"].get("completed_at"))
print("install:", s["stages"].get("install", {}).get("status"), s["stages"].get("install", {}).get("completed_at"))
PY
```

> 默认 state 目录为 `~/opd2515-oneclick/`、工作区为 `~/opd2515-work/`；用 `--state-dir` / `--work` 自定义时，后续桥接要使用同一 state 目录。首次使用建议先按 [one-click skill](oneclick-install.md) 的 `doctor --device` 与不加 `--confirm-write` 的 `run` 完成构建。

### 后续版本/重建同一包

桥接的“待应用”判断是：`package.completed_at > install.completed_at`（或 install 尚未完成）。安装过一次后，若要再次构建新包并交给桥接：

- 用同一 state 目录重建并强制刷新包（根据变更选择 `--force-*`；首次验证建议在干净的 `--state-dir` 下完整跑一次），如：
  ```sh
  python3 skills/opd2515-ipados27-install/scripts/opd2515_oneclick_install.py run \
    --ipsw /path/to/iPadOS_27.0.1_24A446_Restore.ipsw \
    --force-patches --force-build --force-auth --force-package
  ```
  不要加 `--confirm-write`。完成后 `package` 时间戳会更新，桥接启动即视为新待更新包。
- 仅想对**当前已应用过的同一个包**再写一次：桥接加 `--allow-reapply`（会再次备份、写入、回读；仍需确认与安全门）。
- 如果希望更换一套包/身份/配对，使用新的 `--state-dir` 并让 App“重置配对”（指纹与 URL 会变化）；仅更换 token 用 `--reset-token` 即可，无需重置配对。

也可以先跑桥接的只读检查：

```sh
python3 skills/opd2515-ipados27-install/scripts/opd_bridge.py --check
```

它会校验 state、包哈希、签名密钥并打印摘要（`--json` 输出机器可读 JSON）；不会启动 HTTP、不会写盘。`--check` 已在真实 6 文件 demo 状态上验证通过。

## 第二步：启动 Mac 桥接

```sh
# 与 skill 相同的 state；默认 ~/opd2515-oneclick
python3 skills/opd2515-ipados27-install/scripts/opd_bridge.py
```

常用选项（与 `--help` 一致）：

| 选项 | 说明 |
|---|---|
| `--state-dir PATH` | 指定 one-click state 目录（与构建时一致；默认 `~/opd2515-oneclick`） |
| `--work PATH` | 可选工作区覆盖；若给出必须与 `state.work` 一致 |
| `--host 0.0.0.0` / `--host 127.0.0.1` | 监听地址；默认 `0.0.0.0`（局域网可达）。改为回环时 App 无法从 iPad 访问（仅供本机测试） |
| `--port 8787` | 监听端口 |
| `--advertise-host HOST` | 打印 URL 时使用的 Mac 地址（多网卡时指定） |
| `--no-apply` | **演练模式**：接受 ack 但绝不调用 ADB/写盘/重启；App 不重启。用于 UI/联调 |
| `--allow-reapply` | 允许对已应用过的同一包再次执行 Next 写入 |
| `--reset-token` | 生成新 URL token；旧 URL 立即失效（桥接每次启动默认沿用已保存 token） |
| `--serial SERIAL` | 指定 ColorOS ADB 序列号（多设备时） |
| `--min-battery N` | 写入所需最低电量百分比（默认 30） |
| `--ack-timeout SEC` | 等待 ColorOS ADB 上线的最长时间（默认 900 秒） |
| `--apply-timeout SEC` | 单次安装命令的最长执行时间（默认 1800 秒；超时终止安装进程并标记失败） |
| `--poll SEC` | 轮询 ADB 的间隔（默认 2.0 秒） |
| `--notes-file PATH` | 在 App 中显示的更新说明（最多 8 行短文本，每行 ≤180 字符） |
| `--release TAG` | 覆盖 feed 中的 release 标识（默认取 state 的 `release_version`，如 `v0.1.6`） |
| `--check` | 只读校验 state/包/密钥并打印摘要后退出（不启动 HTTP） |
| `--json` | 配合 `--check` 输出 JSON 摘要 |

启动后终端会打印（实际输出以脚本为准）：

```text
OPD2515 OPD 更新桥接服务 v0.1.6（协议 schema 1）
状态目录: .../opd2515-oneclick
更新包: release=v0.1.6 build_id=a37fbc5a-wakeindex02 target=next files=6 bytes=...
bundle SHA-256: <前 16 位>…（完整值见 /feed.json）
模式: 真实写入（收到 iPad 确认后自动备份 p17 并写入 NEXT）
公钥指纹: XXXX-XXXX-XXXX-XXXX（首次配对请在 iPad App 上与显示值核对）
iPad App「OPD 更新」请填写以下 feed URL（任选其一）:
  http://192.168.x.x:8787/u/<token>/feed.json
安全提示：URL 含访问令牌，请勿分享此 URL；仅限受信任的家庭局域网，切勿暴露到公网；更新包字节不会通过局域网传输。
等待 iPad 确认…（Ctrl-C 退出；写盘进行中会等待完成，请勿断电）
```

- 三种启动模式：**真实写入**（等待确认后自动备份并写 NEXT）、**演练模式**（`--no-apply`）、**已应用**（该包已经写入过，不会再写；如需重放请用 `--allow-reapply` 重启）。
- **保持 Mac 桥接运行**，直到平板回到 iPadOS 并在 App 里看到“已应用”。写入进行中按 Ctrl-C 会等安装结束再退出，不会中断 p17 写入；演练模式可立即退出。
- 若显示“已应用”：说明 `state.install.status=done` 且包时间早于等于安装时间。重建包或 `--allow-reapply`（见上）。
- 若显示“首次安装尚未完成”：请先用 one-click skill 完成首次启动与 Next 升级；桥接不会在未完成首次启动的设备上执行写入。
- **安全提示**：URL 含 bearer token；不要粘贴到公开聊天或截图中。演练/测试结束后可用 `--reset-token` 旋转 token（旧 URL 失效，App 需粘贴新 URL；同一 `host:port` 的公钥固定不受影响）。

## 第三步：在 iPad 上配置并一键更新

1. 确认已通过 AppSync / `unixnu-appinst` 安装 `OPDUpdate-0.1.6.ipa`，桌面出现 **OPD 更新** 图标。首次打开如提示“本地网络”，选择**允许**。
2. 把桥接终端打印的完整 URL（以 `/feed.json` 结尾）粘贴到“Mac 桥接”输入框（可点输入框旁的“粘贴”按钮从剪贴板填入）。**输入/粘贴后先点键盘上方工具栏的“完成”收起键盘，再点“保存并检查”**。URL 含 token，请勿截图分享。
3. 点 **保存并检查**：
   - 首次局域网连接可能触发 iOS“本地网络”权限弹窗；选择**允许**。若此时检查停在连接中，允许后重新点按“保存并检查”即可。
   - 首次连接会弹出公钥指纹确认；逐字核对 Mac 终端显示的 `XXXX-XXXX-XXXX-XXXX`，确认一致后点“信任并继续”。以后连接同一个 `host:port` 不再询问；如更换 state 或重置身份密钥，需要“重置配对”；仅用 `--reset-token` 旋转 URL 时只需更新地址，公钥固定不受影响。
   - App 验证 ECDSA 签名与清单字段，显示 release、目标 build、目标槽位 NEXT、6 个文件的大小/哈希、bundle 哈希与说明。
   - 若桥接处于 `--no-apply`，界面显示“演练模式”；此时按钮执行的是模拟拉取，不会重启。
4. 点 **一键拉取并更新**（演练模式为“演练：模拟拉取”）：
   - 弹窗再次说明：会重启到 ColorOS；Mac 自动备份 p17、写入 NEXT、6/6 冷读；Stable 不改动；需要保持 USB-C 连接和供电；完成后需手动长按音量上+电源选 NEXT。
   - 确认后 App 先 POST `/ack`，只有桥接返回 HTTP 200、`ok=true`、`reboot=true` 且 `dry_run=false`，才调用 `/v1/power` 切到 Android。
   - 演练模式：桥接返回 `dry_run=true`，App 显示演练完成，**不会**调用 `/v1/power`，平板保持 iPadOS。
5. 真实模式：平板重启进入 ColorOS。Mac 终端显示等待 ADB → 检测到设备/电量/root → 备份 p17 → 写入/回读。**不要拔线或休眠 Mac**。完成后终端会打印下一步。
6. 平板更新完成后，长按 **音量上 + 电源** 进入 Boot Menu，选择 **iPadOS 27 → NEXT - iPadOS 27**。回到桌面后打开 OPD 更新，App 会拉取 `/status`，显示“已应用”、冷读文件数与回读哈希。
7. 若要回退，按 [INSTALL_FROM_ZERO.md §7.4](../INSTALL_FROM_ZERO.md#74-回滚) 进入第二层菜单选 **Stable - iPadOS 27**；Mac 上同时保留本次 p17 备份 `backups/p17-before-*.img`。

> **注意**：确认后如果重启失败或平板没有进入 ColorOS，Mac 会等待到 `--ack-timeout` 后标记超时，不会写盘；修复 ADB/重启后需**重启桥接**（同一 state 目录）开始新会话再确认（`timeout`/`failed`/`applied` 阶段的新 ack 会返回 409）。若 App 与桥接在确认后失联，先看 Mac 终端状态；不要重复拔插/强退。

## App 界面说明

- **本机状态**：iPadOS 版本/构建、内核 `build_id`、启动方式、电量/供电、`power_available`（来自 debugd `/v1/hwinfo`）。
- **Mac 桥接**：URL 输入、“粘贴”、“保存并检查”、“重置配对”、当前会话状态与固定公钥指纹。
- **可用更新**：release、目标 build、NEXT 槽、6 文件总大小与数量、bundle SHA-256、签名/固定公钥状态、说明；可点“查看更新包清单”查看每个文件的大小与短哈希。
- **操作按钮**：主按钮为“一键拉取并更新”；演练模式显示“演练：模拟拉取”；ack 已接受但重启失败时显示“重试重启到 ColorOS”；完成后显示“演练已完成”或“已应用”。
- **进度**：确认 → 重启到 ColorOS → Mac 写入/回读 → 手动回到 iPadOS NEXT；`applied` 后显示结果。
- **底部安全说明**：本 App 不写任何系统分区；只调用 `opd-debugd` 本地接口；更新包留在 Mac，不通过局域网传输。

> 以上按钮/文案与 v0.1.6 发布 IPA 对齐；本页不提供含 token 的截图。

## 验证与边界

v0.1.6 的验证分层记录（主机证据与实机证据分开）：

| 层面 | 状态 | 证据 |
|---|---|---|
| App 共享逻辑（签名/清单/TOFU/电量门禁） | ✅ 主机自测通过 | **143 项检查通过**（`tools/ios/OPDUpdate/run_crypto_selftest.py` 与 `HostSelfTest.m`，非随包组件）；覆盖 P-256 原始 65 字节公钥、DER 签名验签、篡改被拒、TOFU 固定与重启安全矩阵 |
| 桥接 HTTP / 签名 / ack / 状态机 | ✅ 主机离线测试通过 | `tests/test_opd_bridge.py` **68 项通过**；签名 HTTP feed 验证通过；错误 token 404、错误 App/feed/bundle、重复 ack、演练模式、已应用/重建包、包篡改、工作线程状态转换、响应脱敏等 |
| `--force-install` 重放与 one-click 门禁 | ✅ 主机单测通过 | `tests/test_oneclick_install.py` **25 项通过**；普通模式保持“已安装跳过”，force 仍要求 `--confirm-write`、包完成、设备/BL/root/电量门禁与 first-time 首次启动确认 |
| 6 文件更新包与 `--check` | ✅ 主机验证 | 真实 6 文件 demo 包（不公开、未写设备）通过上游 `atomic_upgrade_p17.py --slot next --dry-run`（`ok=true`，6 文件）；`opd_bridge.py --check` 与签名 HTTP feed 验证在该真实状态上通过 |
| IPA 构建、签名与静态检查 | ✅ 主机验证 | `tools/ios/OPDUpdate/build_ipa.py` 构建；`tests/test_opd_update_ipa.py` **25 项通过**；`codesign --verify --strict --deep`、`Page size=4096`、SHA-256 CDHash、Info.plist/ATS/本地网络说明、无 debugd token/桥接 token/私钥/ADT/更新包字节；校验值见[发布资产与 IPA 校验值](#发布资产与-ipa-校验值v016) |
| 全量主机测试 | ✅ **230 项通过** | `python3 -B -m unittest discover -s tests -v`；含 bridge 68、IPA 25、oneclick 25 与其余套件 |
| 真机 App + 桥接演练（`--no-apply`） | ✅ **通过**（2026-12-31 维护者设备实测） | 维护者 OPD2515 / iPadOS 27.0.1（24A446）：安装并启动 `OPDUpdate-0.1.6.ipa`；首次局域网连接触发 iOS“本地网络”权限，允许后重试“保存并检查”成功；签名 feed 验证通过，TOFU 指纹 `F593-F565-C11F-0583` 与 Mac 桥接一致；App 显示 hwinfo（内核 build `a37fbc5a-wakeindex02`、电量 73% 充电中）；`--no-apply` 确认后桥接 `/status` 为 `phase=dry_run`、`dry_run=true`、`can_apply=false`，记录 ack（app/device 信息）；App 显示“演练完成（未写盘、未重启）”；设备 uptime 连续（未重启），未调用 ADB/安装器，未写 p17 |
| 真实 ack → 重启 → 自动写盘 | ❌ 未实机验证 | 需要一次机主在场、受监督的真实写入/重启；桥接与 one-click 写盘路径已有主机测试与既有实机流程，但整链尚未执行 |
| 长期/异常恢复 | ⏳ 未验证 | 断电、ADB 掉线、ColorOS 写入失败、桥接进程中断等异常未实机演练；走 p17 备份与 Stable 回退 |

> **真机 `--no-apply` 演练记录（2026-12-31，维护者设备实测）**：在维护者 OPD2515 / iPadOS 27.0.1（24A446）上安装并启动 IPA（343,982 B；SHA-256 `1740a502…`；CDHash `fe0609a3…`）；首次局域网请求触发 iOS“本地网络”权限弹窗，允许后再次点按“保存并检查”即成功。App 验证了签名 feed 与 TOFU 指纹（`F593-F565-C11F-0583` 与 Mac 终端一致），显示本机 hwinfo（内核 `a37fbc5a-wakeindex02`、电量 73% 充电中）。在 `--no-apply` 模式下确认后，桥接 `/status` 为 `phase=dry_run`、`dry_run=true`、`can_apply=false`，并记录包含 app/device 信息的 ack；App 显示“演练完成（未写盘、未重启）”。演练期间设备 uptime 连续（**未重启**），**未调用 ADB/安装器，未写 p17**。**真实 ack → 重启 → 自动写盘整链仍未实机验证。**
>
> **本次真机演练核对项**：IPA 安装并启动 ✅；本地网络权限允许后重试成功 ✅；签名 feed 验证通过 ✅；TOFU 指纹与 Mac 一致 ✅；hwinfo 显示 OS/build、内核 `build_id`、boot、电量/供电 ✅；`/status` 为 `phase=dry_run`、`dry_run=true`、`can_apply=false` ✅；App 显示“演练完成（未写盘、未重启）” ✅；未重启、未调用 ADB/安装器、未写 p17 ✅。

**维护者设备状态**：v0.1.6 未写入维护者设备的 p17；维护者设备仅安装 `OPD 更新` App 做 `--no-apply` 演练；p17 Next 仍为 v0.1.1 内核 + 219eddb 运行层 + 微信修复 ADT（`7ec6ac0d…`），组合与哈希不变。**App 不是自更新**：将来更新 App 本身仍需重新安装 IPA。

## 安全边界与后续路线

- **App 不在 iPad 上写 p17**：当前 iPadOS 侧可看到 `Opd2515EspBlockDevice`（`/dev/disk4`，512 MiB），但 `kern.opd2515.esp_rw_lease=0`、`/sbin/mount_msdos` 不可用、`opd-debugd` 无签名 OTA API。直接做 iPad 内 OTA 需要新增受租约/签名清单保护的 root 更新服务与挂载/回滚实现，属于后续方案；v0.1.6 不引入任何新的内核/运行层写盘路径。
- **上游参考**：周边/上游已有 macOS 侧的签名清单 + 租约写 p17 设计（macOS AppKit App + root 守护），验证了“签名清单 + 租约写 Next”的可行性；它不是 iPadOS IPA，不能直接安装到 iPad，本版也没有复用其二进制或设备绑定密钥。
- **后续可做**：账号/设备绑定签名、HTTPS、App 自更新、iPad 内直接 OTA、更新进度 WebSocket/SSE、失败自动重试与更细的健康检查；当前版本优先把“不传秘密、不新增写盘面、可回退”的桥接路径做实。
- **与首次安装的边界**：桥接不执行 BL 解锁、p16 创建、首次 p17 建立或 `INIT`/`STABLE` 首次启动；这些仍按 [INSTALL_FROM_ZERO.md](../INSTALL_FROM_ZERO.md) 与 [SKILL.md](../skills/opd2515-ipados27-install/SKILL.md) 人工/skill 完成。首次 p16/p17 安装与 AppSyncProbe 均不在桥接范围内。

> **2026-12-31 单设备可行性复核（搁置依据）**：v0.1.1 内核实际已有 `kern.opd2515.esp_rw_lease` 门控的 ESP 写窗口（默认关闭；补丁 0037），但 App 沙盒不能设置 root sysctl 或打开 `/dev/disk4`，`opd-debugd` 只有通用 root 路由、没有签名 OTA / ESP 写盘 API，系统也没有 `mount_msdos`。同时 6 文件包是设备专属产物（内核 `unique_chip_id`/卷 UUID、本机 vroot/ADT、含 debugd token 的 addon），公开 Release 不含这些文件，也不存在单设备签名包发布渠道。做成单设备更新需要新增 OTA 专用 root 守护、用户态 FAT32/原始块写入与备份/回滚、iPadOS 启动健康回退、设备包分发，并处理人工启动菜单限制；粗估 3–6 工程师周且风险高。ColorOS 本机 root 更新器同样需要新的 root 组件与设备包发布渠道，且本地 `su`、ColorOS Wi-Fi 与自动进入 ColorOS 均未验证。故本周期搁置；若未来重启，先做“租约写入 + 回读”的硬件可行性验证，再单独立项 OTA 守护、写入器与分发。

## 故障排查

| 现象 | 处理 |
|---|---|
| App 提示无法连接桥接 | 确认 Mac 桥接仍在运行；iPad 与 Mac 同一 Wi-Fi；URL 含正确端口与 `/feed.json`；Mac 防火墙允许 Python/该端口；App 设置中已允许“本地网络”。用 Mac 本机 `curl <feed URL>` 先验证。错误提示通常建议：“请确认 Mac bridge 正在运行、iPad 与 Mac 在同一网络、URL 尾缀为 /feed.json，且系统已允许‘本地网络’访问。” |
| 首次检查停在连接中 / 弹出“本地网络”权限 | 选择**允许**，然后重新点按“保存并检查”；首次连接触发本地网络权限属正常行为（维护者真机演练同样先触发、允许后重试成功） |
| 首次输入 URL 后点不到“保存并检查”/没有反应 | 先点键盘上方工具栏的“完成”收起键盘，再点“保存并检查”；首次局域网连接还需允许“本地网络”权限并再次点按“保存并检查”（维护者真机演练即为此流程） |
| 首次连接指纹不一致 | 不要信任。确认你连接的是自己 Mac 的桥接；检查 Mac 终端指纹；若更换/重建了 state 目录，使用新的 URL 与指纹，或在 App“重置配对”后重新核对 |
| 提示签名无效 / 公钥已变化 | 不要绕过。可能 feed 被篡改、桥接身份目录被替换或 state 目录变化；在 Mac 上核对 `--check` 的指纹与终端；必要时用新的 state 目录并重置配对 |
| 提示“已应用” | 该包已经写入过。重建新包（`package.completed_at` 更新）或由维护者在桥接加 `--allow-reapply` 重启；App 端无需改 URL |
| 桥接拒绝 state/包 | 检查 `package` 是否 done、6 文件 + `SHA256SUMS.txt` 是否齐全且未被改动、是否有额外文件；运行 `opd_bridge.py --check` 查看原因；重新运行 skill 的 `package`/校验阶段。首次启动未完成的设备会被拒绝，先用 skill 完成首次流程 |
| App 显示“opd-debugd 离线”/“重启接口不可用” | 确认当前启动的是带 `opd-debugd` 的 Next 内核/运行层（219eddb 包含）；在 App 下拉刷新重读 `/v1/hwinfo`；真实更新要求 `power_available=true`，否则 App 会禁用或取消更新；`--no-apply` 演练不调用 `/v1/power` |
| 桥接一直等待 ColorOS | 确认平板确实重启到 ColorOS；USB-C 数据线直连 Mac；ColorOS 已开 USB 调试并授权本机；`adb devices` 可见；`su -c id` 为 root；电量 ≥30%；等待超时后桥接停止（`timeout`），不会写盘；修复后**重启桥接**再试 |
| 写入失败/回读失败 | 看 Mac 终端与 `<state-dir>/bridge/apply-*.log`；p17 备份在 `<state-dir>/backups/`；按 [INSTALL §7.4](../INSTALL_FROM_ZERO.md#74-回滚) 用菜单选 Stable 或回写备份；修复后重启桥接再试（`failed` 阶段的新 ack 返回 409） |
| 更新后回 iPadOS 黑屏/循环 | 长按音量上+电源 → 第二层菜单选 **Stable - iPadOS 27**；按 [known-issues](known-issues.md#平板更新与安全桥接v016) 检查 0061 标记；不要清空 Data |
| 演练模式没有重启 | 预期行为：`--no-apply` 下 ack 返回 `dry_run:true`、`reboot:false`，不调用 `/v1/power`、不写盘。真实模式需去掉 `--no-apply` 重启桥接，首次建议仍先演练 |
| Mac 休眠/断网导致 App 状态不更新 | 保持 Mac 唤醒与桥接运行；重新打开 App 或点刷新；状态由 Mac 的 `state.json` 还原，不会重复写盘 |
| 旧 URL 突然 404 | 桥接可能执行了 `--reset-token` 或换用了新的 state 目录；在 Mac 终端获取新 URL 并在 App 中更新。仅 `--reset-token` 轮换 URL 时公钥固定不变、无需重置配对；换用新 state/身份密钥才需重置配对 |

## 相关文档

- [一键安装 Agent Skill](oneclick-install.md) — 构建 6 文件包与首次/常规安装，以及 v0.1.6 桥接在本流程中的位置。
- [SKILL.md](../skills/opd2515-ipados27-install/SKILL.md) — Agent 入口（含 Tablet updater 章节）。
- [从 0 到 1 安装指南](../INSTALL_FROM_ZERO.md) — 完整安装、验收与回滚。
- [已知问题](known-issues.md#平板更新与安全桥接v016) — 当前限制与证据边界。
- [安全与隐私](../SECURITY.md) — token、私钥、设备身份与日志边界。
- [变更日志](../CHANGELOG.md) — v0.1.6 发布内容与验证记录。
