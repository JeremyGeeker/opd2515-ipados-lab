# OPD2515 iPadOS 27 从 0 到 1 安装指南（Agent / 维护者执行版）

> 版本：**v0.1.1**（2026-12-30）  
> 目标设备：**OPPO Pad Mini（OPD2515 / OP6548L1，SM8845P，256 GB / 512 GB）**  
> 目标系统：**iPadOS 27.0.1（24A446）**  
> 目标结果：从原厂设备出发，完成解锁/Root/GBL、p16/p17 双系统、**本地组装**的 172 补丁内核与 AppleAuthStore 运行层，在 **Next 槽持久启动**，打通原生 App Store 登录、获取/购买、下载与安装。

> **发布状态说明（2026-12-30）**：v0.1.1 内核（`02486c97…`，172 补丁）已重建并通过主机侧标记校验；5 文件 Next 更新包已组装、上游 `atomic_upgrade_p17.py --slot next --dry-run` 通过；主机侧候选 p17 镜像 `e6efc902…` 已生成并通过 FAT 校验。**机主选择暂不更新设备**，因此维护者平板当前仍运行 v0.1.0 内核（`07d7eb09…`）与 p17 `930f40c5…`，v0.1.1 的合并内核尚未在设备上实机启动。两项修复本身已在 wakeroll02 实机验证（三次启动、两次全程拔线），AppleAuthStore Phase 2 已在 v0.1.0 实机验证；本指南给出把它们合并后的完整重建/写入流程。

> [!CAUTION]
> 这是非官方社区移植实验，不是 Apple / OPPO / Qualcomm 的官方流程。解锁、降级、改分区与写启动分区都可能导致**数据清空、保修失效、TEE/DRM 功能降级或设备无法启动**。请先完整备份个人数据，确认设备所有者本人在场并同意，仅使用本人 Apple ID 与有权使用的应用，并遵守所在地法律与 Apple 条款。风险由使用者自行承担。

> [!IMPORTANT]
> **发布包不包含 iPadOS 源码、Apple IPSW/DMG/OS 镜像、AppleAuthStore 运行层或任何厂商固件。** 凡涉及 iPadOS 源码、Apple 二进制与设备固件的步骤，必须由 Agent 在本机按照上游项目脚本**本地组装**；产物只留在本机，**不得进入公开仓库、Release 或聊天记录**。本指南只描述流程、约束与验收方法，不附带这些材料。

---

## 0. 交付边界：什么是公开的，什么必须本地组装

### 0.1 v0.1.1 发布包含

| 内容 | 位置 | 说明 |
|---|---|---|
| 重建并主机校验的内核 | `kernel/kernel-next.macho` | 172 补丁，构建号 `a37fbc5a-wakeindex02`，SHA-256 `02486c97…`；**不能单独刷入**；合并后的 v0.1.1 二进制尚未在设备启动 |
| 本文档与执行指南 | `INSTALL_FROM_ZERO.md`、`README.md`（即仓库 `AGENT_README.md`） | 流程、约束、验收、回滚 |
| 实测与诊断文档 | `docs/` | `store-phase2.md`、`p17-persist.md`、`wakeroll02-verification.md` 等 |
| 源码补丁 | `patches/0001…0003`、`patches/xnu/0056…0061`、`patches/xnu/KeyStoreProbe-bootargs.diff` | 项目补丁、XNU 增量补丁与构建期 boot args 修改 |
| 运行层合并工具 | `tools/build_auth_runtime.py` | 把本地构建的 AppleAuthStore 4 KiB 产物合并进基准运行层；不产生 Apple 二进制 |
| 离线校验器 | `tools/verify_release.py` | 校验发布包哈希与内核标记 |
| 启动菜单参考 | `reference/unixnu.toml` | 已验证的 OPD2515 p17 菜单；不要直接套用到其他设备 |
| 来源与许可 | `UPSTREAM.md`、`upstreams.json`、`LICENSE` | 固定上游提交与许可 |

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

### 0.3 关键版本与哈希（v0.1.1）

| 项 | 值 |
|---|---|
| 内核 | `kernel/kernel-next.macho`，97,271,808 B，SHA-256 `02486c9729ad78137c278e7cfe71fbede8cf7aead54997471995baf3cf5ff5c1` |
| 内核构建号 / 补丁数 | `a37fbc5a-wakeindex02` / 172（166 基线 + 0056–0061） |
| 内核 ADT | `ef84e2bcb606b65ef31af79764dbb8d05f48cba543277e49b7fa248eafc10bc3`（写入 Next 槽，vroot 保持 `73d974be…`） |
| Next 运行层 addon | `2174b0e027ed4c5562d3d1e864a31558f6dc178e89e8294908f1fd9e2b802fa6`（37,918,840 B） |
| Next 运行层 trustcache | `fd4dfc5f910a0d798a6dfea07302cbe5b27c330df002a5373476996db067a7e7`（89,724 B） |
| 已验证 p17（更新前） | `930f40c54674d2940206a5c8381b5602983722accae9c8bfdf3f8ccfa2bad04c` |
| 主机侧候选 p17（尚未写入设备） | `e6efc902d7cff2a3eaf296b813789d734f0e6c3afa96484f37008457aec11dc5`（由 `930f40c5…` 仅替换 `kernel-next.macho` 与 `kernel-next.macho.adt`；实际设备写入后的整盘哈希以回读为准） |
| 启动菜单参考 | `reference/unixnu.toml`，SHA-256 `47478ce34a2f5d86c2fc378efc2f6087c3650dff9ac1a81a0ba3ab19df3bef01` |

> 这些 p17 整盘哈希只适用于维护者这台设备。其他设备的 `IDENTITY.BIN`、数据卷与 FAT 元数据不同，整盘哈希必然不同；不要把哈希套用到别的设备或从本发布重建整盘 p17。

---

## 1. 全流程总览与路线选择

```text
[S0] ColorOS 16.0.8.310 + 部署 GBL + 解锁 BL + Root
      └─ 由原项目 GuangYiDing/OPPO-Pad-Mini-macOS-Release 的解锁/Root 教程负责（§3）
[S1] p16 unixnu 分区、SHNGROOT v2、SHNGDATA 数据种子
      ├─ p16 分区创建：原项目 FIRST_TIME_INSTALL.md 第 2 步
      └─ iPadOS SHNGROOT v2：上游 flasher 本地从官方 24A446 IPSW 组装（§4）
[S2] 本地构建 Build #51.7 基线内核/运行层/启动镜像（§4）
[S3] 安装 p17（Stable + Next 均基线），首启初始化数据卷（§4.6）
[S4] 应用本项目补丁（0001 + XNU 0056–0061 + KeyStoreProbe），重建 172 补丁内核（§5）
[S5] 本地构建 AppleAuthStore 4 KiB 产物并合并运行层/trust（§6）
[S6] 组装 5 文件 Next 更新包，用原子升级写入 p17 Next（Stable 不动）（§7）
[S7] 启动 Next，验收 App Store、登录、下载/安装与两项修复（§8）
```

### 路线选择

| 设备当前状态 | 应走路线 |
|---|---|
| 全新/未解锁 OPD2515 | **S0 → S7**。S0 与 S1 的分区部分严格按原项目教程处理。 |
| 已解锁/Root/GBL，已有 p16 `unixnu`（含足够空间）但未装 p17 | **S1（SHNGROOT/数据种子）→ S7** |
| 已装好 p17 基线与 Stable 回退（例如本仓库此前设备） | **S4 → S7**；跳过重分区，只更新 Next。 |
| 已运行 v0.1.0 内核（`07d7eb09…`） | **S4 → S7**；v0.1.0 内核丢失了唤醒与索引修复，应升级到 v0.1.1。 |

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
- 若已有 p16：名称为 `unixnu`，有足够空间（`setup_dualboot_p17.py` 会在尾部再缩小 512 MiB）；若 p16 不存在，先走 §3/§4 的 p16 创建步骤。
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

## 3. BL 解锁、GBL 与 Root：交由原项目处理

**本仓库与发布包不提供 BL 解锁工具、降级 ROM、提权模块或第三方闭源工具，也不复制绕过官方校验的操作步骤。** 设备必须先由原项目完成以下前置；没有完成就停止，不要继续本指南。

### 3.1 原项目指引（必须阅读）

- 解锁 / 降级 / GBL / KernelSU Root 教程：[GuangYiDing/OPPO-Pad-Mini-macOS-Release · docs/UNLOCK_AND_ROOT_GUIDE.md](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/blob/a37fbc5ac46bce28b51e70884ec14977ab74fd40/docs/UNLOCK_AND_ROOT_GUIDE.md)
- 从零安装总览（含第 1 步前置与第 2 步 p16 分区）：[GuangYiDing/OPPO-Pad-Mini-macOS-Release · docs/FIRST_TIME_INSTALL.md](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/blob/a37fbc5ac46bce28b51e70884ec14977ab74fd40/docs/FIRST_TIME_INSTALL.md)
- 原教程列出的上游参考（请从原项目页面获取最新链接并自行核对许可/风险）：`ByteJuno/OPPO-Pad-Mini-Root-Research`、`gbl_root_canoe`（ditvelo / SuperTurtleDev 等）、`koaaN/x9u-preload-builder`、`tiann/KernelSU`、ColorOS 助手。

原项目教程覆盖：从 ColorOS 17 降级到 `OPD2515_16.0.8.310(CN01)`、临时提权、12 分区备份、部署 GBL、解锁 Bootloader（会清空数据）、KernelSU 3.3.0 LKM 永久 Root。教程也说明了官方降级通道受服务端策略影响的情况。

### 3.2 Agent 必须遵守

1. 仅在设备所有者确认并授权后继续；不代替所有者做法律/保修决策。
2. 不从未知来源下载解锁工具、ROM 或第三方闭源套件；按原项目文档走官方/上游渠道。
3. 原项目教程中的红线同样适用：不照抄 `_a/_b` 槽位；不混用 `ABL_normal` 版本；不触碰 `Unlock Critical`、`Lock Device`、`Write DeviceInfo`、`ARB Tools`。
4. 解锁/降级/首次 GBL 解锁会**清空数据**；2FA/TOTP 验证器、照片、聊天记录等必须先备份。
5. 如果设备已解锁、已 Root、已具备 GBL，可直接进入 §4；否则先回原项目完成。

### 3.3 进入 §4 前的硬门

- `ro.product.model` 含 `OPD2515`；
- `ro.boot.flash.locked=0` 且 `ro.boot.verifiedbootstate=orange`；
- `su -c id` 返回 `uid=0`；
- GBL Fastboot `fastboot getvar product` 返回 `canoe`（需要时）；
- 原项目已完成 p16 前置或你准备按原项目第 2 步创建 p16。

---

## 4. 本地组装 iPadOS 27 资产与基线系统（不随发布）

> 本节所有源码、IPSW、固件、SHNGROOT 与启动镜像都在本机生成。对外只记录命令、结果与脱敏哈希；**不要上传产物**。

### 4.1 获取上游刷机项目（固定提交）

```sh
git clone https://github.com/aigogogo123/opd2515-ipados27-flasher.git
cd opd2515-ipados27-flasher
git checkout f87ae55a6fc3d476d13d2828f30e204149156407
python3 skills/opd2515-ipados27-flasher/scripts/apply_build50_patches.py --verify-only --json
```

期望离线校验 6 份 Build #51.7 补丁全部通过。详细说明见上游 [README](https://github.com/aigogogo123/opd2515-ipados27-flasher/blob/f87ae55a6fc3d476d13d2828f30e204149156407/README.md) 与 [BUILD_FROM_SOURCE.md](https://github.com/aigogogo123/opd2515-ipados27-flasher/blob/f87ae55a6fc3d476d13d2828f30e204149156407/skills/opd2515-ipados27-flasher/references/BUILD_FROM_SOURCE.md)。

### 4.2 克隆并打补丁到本地工作区

```sh
python3 skills/opd2515-ipados27-flasher/scripts/apply_build50_patches.py \
  --workspace "$HOME/opd2515-work" --clone --apply --json
```

这会克隆 6 个固定上游仓库（OPPO-Pad-Mini-macOS-Release、UniXNU、AdrenoMetal、GopFramebuffer、SoftwareAES、XnuPrelink）及 UniXNU 子模块，并原子应用 Build #51.7 的 6 份纯文本补丁。后续命令中 `<WORK>` 指该目录。

### 4.3 提取自己设备的固件（只读）

在 ColorOS Root ADB 下：

```sh
python3 skills/opd2515-ipados27-flasher/scripts/extract_vendor_fw.py \
  --mode build --out "$HOME/opd2515-fw-build" --dry-run
python3 skills/opd2515-ipados27-flasher/scripts/extract_vendor_fw.py \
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

- 官方 IPSW 从 Apple 获取，核对 build 为 `24A446`。按上游 `references/asset-extraction.md` 解密 `OS` 与 `Cryptex1,SystemOS` 的 `.dmg.aea`（macOS 用 `/usr/bin/aea`，其他平台用 `ipsw fw aea`），并在本地准备 VROOT/verified-root 目录。
- 如需由 Agent 从头 fetch 官方开源组件（XNU 等），使用 `./unixnu fetch`；不要从本发布包寻找这些源码。

### 4.5 构建基准运行层与基线内核

按上游 `BUILD_FROM_SOURCE.md` §Step 4–6：

1. 首次 `./unixnu runtime --init-data`（需临时启用 runtime 并在 `components.include` 加入 `AdrenoMetal`，完成后改回 `enabled = false` 并移除 `AdrenoMetal`）。
2. 按需要调整 Data 种子大小（512 GB 机型推荐 `306 GiB`；256 GB 机型 `128/96/64 GiB`），并将 `owner_trust_cache`、`gpu_addon`、`data_ramdisk` 写入 `unixnu.local.toml`。
3. 构建基线内核与 payload：

```sh
cd "$HOME/opd2515-work/work/UniXNU"
./unixnu kernel
./unixnu payload
```

4. 若 p16 上尚无 iPadOS 的 `SHNGROOT v2`：先从 `./unixnu kernel` 生成的 VROOT01 头与本地解密的 24A446 镜像构建（上游 `references/asset-extraction.md` Step 2 的 `extract_ipsw_ipados27.py --mode build-shngroot`，或上游 `scripts/build_shngroot_ipados27.py`），再写入 `/dev/block/by-name/unixnu` 并校验 `manifest_sha256`。**p16 分区本身**若不存在，按原项目 `FIRST_TIME_INSTALL.md` 第 2 步先创建（F2FS 在线缩容 + GPT），不要跳过备份与边界门禁。

> 上游 flasher 的 `setup_dualboot_p17.py` **假设 p16 `unixnu` 已存在且空间足够**；它只负责从 p16 尾部再缩 512 MiB 并创建/写入 p17。p16 的创建与 SHNGROOT 写入由原项目/上游资产步骤负责。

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

python3 <flasher>/skills/opd2515-ipados27-flasher/scripts/extract_esp_kit.py \
  --boot-img out/opd2515-ipados27.img --mode full-kit --out ./local-ipados27-kit
```

只读预检、备份、预演并安装 p17：

```sh
S=<flasher>/skills/opd2515-ipados27-flasher/scripts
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

- 发布参考内核构建号 `a37fbc5a-wakeindex02`，172 补丁，SHA-256 `02486c97…`。在另一台主机上因 build id、工具链路径等不同，重建产物哈希可以不同；应验证语义标记与功能，而不是强求字节相同。要使用发布内核，直接取 `kernel/kernel-next.macho`。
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

- 同时确认 `payload/payload.json` 中的 `kernel_sha256` 与本机内核一致，并记录新的 `adt_sha256`（v0.1.1 为 `ef84e2bc…`）。`vroot` 仍为 `73d974be…`。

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

cp anisetted/org.unixnu.anisetted.plist build/runtime-stage/daemons/
cp nacd/org.unixnu.nacd.plist build/runtime-stage/daemons/
cp sapd/org.unixnu.sapd.plist build/runtime-stage/daemons/
```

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

主机测试（上游 README 列出；按需安装 OpenSSL 3、MbedTLS 3.6.2、`pkg-config`；`test_fpdec_crypto` 需 `-Wno-unused-function`）：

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

若不一致，检查分支 commit、`--pagesize 4096` 与源码是否被改动；不要将不一致的产物当成已验证组合。

### 6.3 准备基准运行层

- 从 §4.5 的 `./unixnu runtime --init-data` 输出取得基准 `appsync-addon.bin`、`owner-trust.bundle`。本机已验证基准 addon/truest（含可选 `opd-debugd`）哈希为 `20e6bc7a…` / `71606eac…`；上游纯净构建可能不含 `opd-debugd`，哈希会不同，但合并流程相同。
- `opd-debugd` 是开发者 TCP 调试守护进程，**不是启动、App Store 或日常使用所必需**；不要把它暴露到公网或公开其 `.token`。

### 6.4 合并运行层与 owner trust

本发布提供泛化工具，输入全部来自本机：

```sh
cd "<release>"
python3 tools/build_auth_runtime.py \
  --base-addon "<WORK>/work/UniXNU/out/opd2515/ipados-27.0.1-24A446/opd2515_ipados27/runtime/appsync-addon.bin" \
  --base-trust "<WORK>/work/UniXNU/out/opd2515/ipados-27.0.1-24A446/opd2515_ipados27/runtime/owner-trust.bundle" \
  --auth-stage "<path>/AppleAuthStore/build/runtime-stage" \
  --unixnu "<WORK>/work/UniXNU" \
  --out-dir ./auth-runtime \
  --require-verified-cdhashes
```

工具会：向基准 launchd 缓存加入 3 个 AppleAuthStore daemon 并 4 KiB 签名；把 `lib/`、`bin/`、FP 引擎、`GKCentralCache.momd` 叠加到基准 addon；把 5 个 CDHash 追加为 1 个 owner trust 模块。产物在 `./auth-runtime/appsync-addon.bin` 与 `./auth-runtime/appsync-owner-trust.bundle`，元数据在 `build_auth_runtime.json`。

- 使用维护者已验证基准运行时，输出应与发布记录的 `2174b0e0…` / `fd4dfc5f…` 逐字节一致；使用不同的基准运行时（例如没有 `opd-debugd`）时，输出 addon/trust 哈希会不同，这是预期的。只要 4 个 AppleAuthStore CDHash 与 launchd 新缓存 CDHash 正确加入 trust，即可用于你自己的设备。
- 启动时 `lsof`/日志会显示 `store alignment mode=0x1 guid_len=12`（六个商店/账号进程）。

---

## 7. 组装 Next 更新包并写入 p17

> 只在 **ColorOS Root ADB** 下写 p17。**Stable 槽不动**。先备份当前 p17（512 MiB），再写入，最后做全盘回读。

### 7.1 准备 `esp-update`（5 文件）

使用 §5 的内核与 ADT、§6 的合并运行层、发布参考菜单：

```sh
mkdir -p ./esp-update
T="<WORK>/work/UniXNU/out/opd2515/ipados-27.0.1-24A446/opd2515_ipados27"
cp "$T/kernel/kernel.macho" ./esp-update/kernel-next.macho
mtype -i "$T/payload/payload.img" ::/EFI/UniXNU/Payloads/kernel.macho.adt > ./esp-update/kernel-next.macho.adt
cp ./auth-runtime/appsync-addon.bin ./esp-update/kernel-next.macho.gpuaddon
cp ./auth-runtime/appsync-owner-trust.bundle ./esp-update/kernel-next.macho.trustcache
cp "<release>/reference/unixnu.toml" ./esp-update/unixnu.toml
(cd ./esp-update && shasum -a 256 kernel-next.macho kernel-next.macho.adt \
  kernel-next.macho.gpuaddon kernel-next.macho.trustcache unixnu.toml > SHA256SUMS.txt)
```

> 只有当你重建的 `.vroot` 与设备现有 Next 槽不同时才需要额外包含 `kernel-next.macho.vroot`（并在 `SHA256SUMS.txt` 中列出）。v0.1.1 构建的 vroot 仍为 `73d974be…`，无需更改。
>
> 不要用 `--rotate-to-next`：它会把 Stable 复制到 Next；本流程只需要更新 Next。`unixnu.toml` 使用 `reference/unixnu.toml`：Stable `appsync=0`、Next `appsync=1`、默认 Next。

### 7.2 主机端 dry-run 和备份

```sh
S=<flasher>/skills/opd2515-ipados27-flasher/scripts
python3 "$S/atomic_upgrade_p17.py" --upgrade-dir ./esp-update --slot next --dry-run
```

在 ColorOS Root ADB 下先备份 p17：

```sh
adb -d shell 'su -c "dd if=/dev/block/sda17 of=/data/local/tmp/p17.before.img bs=4M"'
adb -d pull /data/local/tmp/p17.before.img ./p17.before.img
shasum -a 256 ./p17.before.img
```

备份哈希应是当前 p17 全盘哈希（v0.1.1 更新前为 `930f40c5…`）。备份含设备身份/token，留在本机，不要上传。

### 7.3 执行 Next 槽原子升级

```sh
python3 "$S/atomic_upgrade_p17.py" --upgrade-dir ./esp-update --slot next
```

脚本会验证设备型号、解锁 BL、root、p17 type `0700`；把文件推到设备并逐项校验 SHA-256；在 p17 上以 `.tmp → sync → mv` 写入 5 个文件（Next 内核、ADT、gpuaddon、trustcache、解除菜单）；重新挂载只读后冷读校验 5/5，并确认 `IDENTITY.BIN` 哈希未变。

建议追加全盘回读（脚本本身只冷读写入文件，不是整盘回读）：

```sh
adb -d exec-out 'su -c "dd if=/dev/block/sda17 bs=4M 2>/dev/null"' | shasum -a 256
```

记录实际读回哈希。由于 FAT 目录项/时间戳可能因写入方式不同，读回哈希以实测为准。本发布准备的主机侧候选 p17 镜像 SHA-256 为 `e6efc902…`；截至 2026-12-30 维护者设备尚未写入，当前 p17 仍为 `930f40c5…`（v0.1.0）。写入后请把实际回读哈希记录到本机交接文档。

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

- 串口/健康信息：`[opd-id] build_id=a37fbc5a-wakeindex02 release=… boot=esp`。
- `unixnu-anisetted /health`：`store_align: "guid"`，服务 provisioned。
- 六个商店/账号进程（`amsengagementd`、`itunesstored`、`appstored`、`accountsd`、`AppStore`、`storekitd`）日志出现 `store alignment mode=0x1 guid_len=12`。
- App Store 可打开；使用设备所有者本人 Apple ID 登录（含双重认证）；购买历史加载；免费应用获取/购买 → 下载 → 安装成功。
- 设置 `store_align.txt` 默认为 `guid`（或不存在即默认）；不要改为 `guid,dt,ua` 除非明确需要并接受 iOS-only 应用 `OsIncompatible` 风险。

### 8.3 两项修复的验收（v0.1.1 特有）

- 应用索引：串口应出现 `[opd-files] present=0xffff`、`[opd-apps] union_stage=5 union_status=0 ls_status=-4`、`[opd-index] scanned=… matched=1 saved=1 failed=0 ignored=0 errno=0 roll=1`；缓存目录出现 `.opd-ls02-…bak`；主屏/搜索可打开预装应用（相机、Safari 等）。
- 亮屏：锁屏后短按电源应恢复画面并解锁；串口可观察 `[dpu] wake bl fallback`（若系统已自行恢复亮度，该日志可以没有）。长时间、低电量与不同亮度仍需自行复测。
- 参考：[wakeroll02 实机验证](docs/wakeroll02-verification.md)、[唤醒记录](docs/display-wake.md)、[应用索引](docs/app-index.md)。

### 8.4 验收边界（不要过度声称）

已验证：免费应用登录/获取/下载/安装、王者荣耀 120 FPS、p17 持久启动、wakeroll02 两项修复（三次启动、两次全程拔线）。

仍未验证/已知问题：重启后的新 App Store 下载/安装；应用更新与收据持久化（部分安装 `Code=5002`）；长期多轮重启与未登录浏览；付费购买/订阅/内购；微信启动崩溃与抖音视频画面卡顿（应用/系统兼容问题，非商店链路）；应用索引旧缓存失效根因；唤醒的连续十次/整夜/低电量/全亮度范围。详见 `docs/known-issues.md` 与 `docs/store-phase2.md`。

---

## 9. 故障排查与安全边界

| 现象 | 处理 |
|---|---|
| `adb devices` 为空 / unauthorized | 解锁平板并允许 USB 调试；macOS 允许配件连接；换数据线；`adb kill-server` 后重试。 |
| 进入 Fastboot 后 `product` 不是 `canoe` | 这是原厂 ABL Fastboot，执行 `fastboot reboot`，按 §2.1 重新用音量上+电源进 GBL。 |
| `setup_dualboot_p17.py` 提示 `BLKRRPART EBUSY` | 正常的两阶段：重启 ColorOS 后用 `--skip-partition --format-p17` 继续。 |
| 内核构建缺 `strstr` 隐式声明 | 0060 之前的 0056 已把 `strstr` 换成内联 `strncmp`；确认补丁版本正确。 |
| 内核重建后索引/唤醒失效 | 检查 `0001` 是否应用、`0061` 是否在 `series`；`./unixnu kernel` 会重建 XNU，未进 `series` 的本地修改会丢失。 |
| AppleAuth CDHash 不一致 | 检查 fork commit `808f303`、`--pagesize 4096`、4 个构建脚本；不要混用 16 KiB 产物。 |
| 商店/FairPlay 报错 | 确认 3 个 daemon 已启动、`/health` 正常、运行层 addon/trust 与内核匹配；先回滚 Stable 排查。 |
| 启动黑屏/无法进入 | 菜单选 Stable；或 ColorOS 下写回 `p17.before.img`；不要清数据卷试探。 |
| 首次启动 `disk2 not ready` / 黑屏 | 检查 p16 SHNGROOT v2、SHNGDATA 种子与首启 `data-reset=1`（仅首次）；参考上游 troubleshooting。 |

硬性边界：不碰 Stable（除非明确回滚）、不改 GPT/loader/p16 头/ColorOS；不在 iPadOS 运行中写 p17；不公开 token/账号/镜像/运行层/完整日志；只使用本人 Apple ID 与有权应用。

---

## 10. Agent 执行清单

- [ ] 设备所有者已授权；型号 OPD2515、系统 24A446、电量与备份满足条件。
- [ ] BL 解锁、GBL（`product=canoe`）、Root 已按原项目完成并验收；p16 分区按原项目第 2 步准备好（或已存在）。
- [ ] 本地组装：上游 flasher 固定提交 + 6 个锁定仓库 + 自己设备的固件 + 官方 24A446 IPSW；产物未进入公开仓库。
- [ ] 基线 Build #51.7 内核/运行层/启动镜像构建成功；p17 基线安装成功并首启验证。
- [ ] 应用 `patches/0001`、XNU `0056–0061`（写入 `series`）、`KeyStoreProbe-bootargs.diff`；重建 172 补丁内核；标记检查全部通过（含 `.opd-ls02-`、`[opd-index]`、`[dpu] wake bl fallback`）。
- [ ] AppleAuthStore `opd2515-phase2` 4 KiB 产物构建；4 个 CDHash 与已验证值一致；主机测试通过。
- [ ] `tools/build_auth_runtime.py` 合并成功；addon/trust 生成且 CDHash 已追加（维护者基准下应与 `2174b0e0…` / `fd4dfc5f…` 一致）。
- [ ] `atomic_upgrade_p17.py --slot next --dry-run` 通过；p17 全盘备份完成；Next 升级并冷读/回读校验通过；`IDENTITY.BIN` 未变；Stable 未动。
- [ ] Next 启动检验：`build_id=a37fbc5a-wakeindex02`、App Store 登录/获取/下载/安装、两项修复日志、主屏/搜索/锁屏唤醒。
- [ ] 交接记录只写脱敏摘要；回滚路径可用；公开文档不含任何设备秘密或 Apple 源码/二进制。

---

## 11. 来源与许可

- 项目仓库与发布：<https://github.com/JeremyGeeker/opd2515-ipados-lab> · <https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.1>
- 上游 iPadOS 刷机项目（Build #51.7，commit `f87ae55a…`）：<https://github.com/aigogogo123/opd2515-ipados27-flasher>
- 上游基础项目（解锁/分区/源码基线，commit `a37fbc5a…`）：<https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release>
- AppleAuthStore：<https://github.com/UniXNU/AppleAuthStore> · 本机 fork 分支：<https://github.com/JeremyGeeker/AppleAuthStore/tree/opd2515-phase2>
- 本项目原创工具/文档/补丁：BSD-2-Clause-Patent（`LICENSE`）；上游组件与补丁保留各自许可（`UPSTREAM.md`、`upstreams.json`、`patches/xnu/README.md`）。
- 本发布不包含 Apple、OPPO、Qualcomm 或其他厂商的专有固件、Apple iPadOS 源码/IPSW/OS 镜像、运行层 addon/trust、p17 镜像/备份、`IDENTITY.BIN`、账号数据或 token。AppleAuthStore 及其依赖的原作者与许可证见上游仓库。
- 这是非官方社区实验，与 Apple、OPPO、Qualcomm、Google 无隶属或认可关系。
