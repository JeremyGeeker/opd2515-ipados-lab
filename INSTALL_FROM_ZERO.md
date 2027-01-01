# OPD2515 iPadOS 27 从 0 到 1 安装指南（Agent / 维护者执行版）

> [!IMPORTANT]
> 安装前请阅读[免责声明与非商业引用声明](docs/disclaimer.md)。[非商业许可](LICENSE)禁止任何第三方将本项目的原创代码、补丁和文档用于收费代装等商业活动。请先备份数据并确认能从同机备份恢复。

> **v0.1.6.3 · 工具修订 r3** · OPD2515 本地构建与单版本升级
> 目标设备：**OPPO Pad Mini（OPD2515 / OP6548L1，SM8845P，256 GB / 512 GB）**  
> 目标系统：**iPadOS 27.0.1（24A446）**  
> **没有 Mac 的 Windows 用户**请先读[个人云构建指南](docs/cloud-build.md)。该实验路径通过 WSL2 和个人私仓运行，仍需先在本地完成 BL、Root 和 p16 准备。下文的本地编译步骤使用 Mac。常规 NEXT 目标为 [v0.1.6.3 正式版](docs/release-0.1.6.3.md)。用 r3 完整包或独立安装工具，保留旧任务和备份，改用新的 `--work` 和 `--state-dir`。请先准备 [A829 构建依赖](docs/oneclick-install.md#准备抖音插件)。
>
> **机内基线实测**　全屏版已写入机内 NEXT。第一次脱线启动保留双入口，验证了王者荣耀、哔哩哔哩、微信和跨熄屏录音。第二次仅保留一个 iPadOS 版本，复核了哔哩哔哩和微信。第三次只改标题，确认 `iPad OS - v0.1.6.2` 完整显示并进入桌面。详见[实机记录](docs/release-0.1.6.2.md)。

> **本指南直接包含 BL 解锁后的安装过程**：只有 **BL 解锁本身**（降级、部署 GBL、解锁 Bootloader、KernelSU Root 方法）需要参考原项目 `GuangYiDing/OPPO-Pad-Mini-macOS-Release` 的解锁教程；解锁/Root/GBL 就绪之后，从 GBL/Root 核验（§3.2）、p16 分区创建（§3.3）、iPadOS 资产与 SHNGROOT v2（§4）、172 补丁内核（§5）、AppleAuthStore 运行层（§6）到 Next 更新（§7）与验收（§8）**全部直接写在本指南内**，无需再跳转原项目。参考项目与作者致谢见 [§12](#12-参考项目与致谢)。

> [!WARNING]
> **本版只提供源码和本地构建工具。** 不分发预编译内核、设备树或 OPD 更新 IPA。v0.1.6 的[平板更新与桥接](docs/tablet-updater.md)已搁置。

> [!CAUTION]
> 这是非官方社区移植实验，不是 Apple / OPPO / Qualcomm 的官方流程。解锁、降级、改分区与写启动分区都可能导致**数据清空、保修失效、TEE/DRM 功能降级或设备无法启动**。请先完整备份个人数据，确认设备所有者本人在场并同意，仅使用本人 Apple ID 与有权使用的应用，并遵守所在地法律与 Apple 条款。风险由使用者自行承担。

> [!IMPORTANT]
> **发布包不包含 iPadOS 源码、Apple IPSW/DMG/OS 镜像、AppleAuthStore 运行层或任何厂商固件。** 凡涉及 iPadOS 源码、Apple 二进制与设备固件的步骤，必须由 Agent 在本机按照上游项目脚本**本地组装**；产物只留在本机，**不得进入公开仓库、Release 或聊天记录**。本指南只描述流程、约束与验收方法，不附带这些材料。

---

## 0. 交付边界：什么是公开的，什么必须本地组装

### 0.1 v0.1.6.3 发行包

在 [v0.1.6.3 发布页](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.6.3) 选 `opd2515-ipados-lab-0.1.6.3-r3.tar.gz` 和同名 `.sha256`。GitHub 自动生成的源码快照缺少发行清单。

```sh
shasum -a 256 -c opd2515-ipados-lab-0.1.6.3-r3.tar.gz.sha256 &&
tar -xzf opd2515-ipados-lab-0.1.6.3-r3.tar.gz &&
cd opd2515-ipados-lab-0.1.6.3-r3
```

下文的 `<release>` 指这个解压目录，`<flasher>` 指 §4.1 的上游仓库，`<WORK>` 指 §4.2 的源码工作区。请使用绝对路径。

| 内容 | 位置 | 说明 |
|---|---|---|
| ag01 和全屏增量 | `patches/audio-ram/`、`patches/ag01/`、`patches/fullscreen/` | 音频三项、GPU 一项、24A446 显示规则两条 |
| 项目总览、Agent 指南与本指南 | `README.md`、`AGENT_README.md`、`INSTALL_FROM_ZERO.md` | 概览与导航、执行约束/Step 0–7、完整安装流程 |
| 版本、贡献与安全文档 | `CHANGELOG.md`、`CONTRIBUTING.md`、`SECURITY.md` | 发布历史、贡献与证据标准、安全与隐私边界 |
| 一键安装 Agent Skill | `skills/opd2515-ipados27-install/` 和独立 Skill 压缩包 | 宿主构建、校验与分阶段安装。步骤见[工具使用说明](docs/oneclick-install.md) |
| 文档索引与实测文档 | `docs/README.md`、`docs/` | 阅读路径、当前状态快照；`tablet-updater.md`、`oneclick-install.md`、`wechat-8.0.81.md`、`store-phase2.md`、`p17-persist.md`、`wakeroll02-verification.md` 等 |
| 源码补丁 | `patches/0001…0004`、`patches/xnu/0056…0061`、`patches/xnu/KeyStoreProbe-bootargs.diff` | 项目补丁、**微信 8.0.81 `text_fixups`（0004）**、XNU 增量补丁与构建期 boot args 修改 |
| 测试与公开工具 | `tests/` 和 `tools/` | 补丁校验、主机回归、文档检查和运行层构建 |
| 启动菜单参考 | `reference/unixnu.toml` | 生成首装过渡菜单的双入口基准，不要直接写入设备 |
| 升级菜单样例 | `reference/next-single.toml`、`reference/next-dual.toml` | 分别对应单版本和双版本。使用前核对当前 p17 备份 |
| GitHub 模板与 CI | `.github/` | Issue 表单、PR 模板与 Host regression 工作流 |
| 来源与许可 | `UPSTREAM.md`、`upstreams.json`、`LICENSE` | 固定上游提交与许可 |

解压后先做离线自检（前三条不需要网络；详见发布包内 `README.md` / `AGENT_README.md`）：

```sh
python3 tools/verify_release.py
python3 -B -m unittest discover -s tests -v
python3 tools/check_docs.py
```

### 0.2 必须本地组装、不得进入发布包的内容

| 材料 | 本地来源 | 参考步骤 |
|---|---|---|
| iPadOS 27.0.1（24A446）IPSW、解密后的 OS/SystemOS、VROOT01、SHNGROOT v2、Data seed | Apple 官方 IPSW；上游脚本本地解密/组装 | 上游 flasher `references/asset-extraction.md`、`BUILD_FROM_SOURCE.md` |
| OPD2515 硬件固件（GPU/Wi-Fi/视频/传感器校准） | 从**自己的**已 Root 平板只读提取 | `extract_vendor_fw.py` |
| 上游源码（OPPO-Pad-Mini-macOS-Release、UniXNU、AdrenoMetal、GopFramebuffer、SoftwareAES、XnuPrelink 等） | 按固定 commit 克隆并打上游 Build #51.7 纯文本补丁 | `apply_build50_patches.py`、`BUILD_FROM_SOURCE.md` |
| AppleAuthStore 4 KiB 产物（compat、anisetted、nacd、sapd） | 从公开 fork/PR 源码本地交叉编译 | 本指南 §6、fork `opd2515-phase2` |
| Apple Music FP 引擎（`libCoreFP.so`、`libstoreapi.so`）、`AOSKit_x86_64.zlib`、`GKCentralCache.momd` | 由 fork 脚本从 Apple 官方分发包/APK 拉取，或从自己本地的 24A446 OS 镜像提取 | 本指南 §6 |
| 运行层 `gpuaddon`、`trustcache` | 由本地基准运行层与本地 AppleAuthStore 产物合并；如带可选调试工具则含设备专属 `opd-debugd` token | `tools/build_auth_runtime.py` |
| p16/p17 镜像、p17/p16 备份、`IDENTITY.BIN`、`opd-debugd` token | 本机生成或备份 | 本指南 §4、§7 |
| 账号、密码、验证码、Cookie、DSID、ECID、序列号、`store_guid` 具体值、完整串口日志 | 设备与账号自身 | 永不公开 |

> **关于 iPadOS 源码**：本仓库的公开补丁只覆盖本项目增量（显示唤醒、应用索引、AppleAuthStore 注入/挂载/csops/vmm-hide/JetPackCache 等）。完整的 166 补丁基线、XNU/UniXNU 源码树、Apple 24A446 镜像与私有组件都必须由 Agent 在本地通过上游项目重建。这部分**不会出现在发布包中，也不应被上传**。

### 0.3 v0.1.6.2 参考构建与校验

| 项 | 值 |
|---|---|
| 维护者实测内核 | 97,320,960 字节，SHA-256 `458acf4300009bdca183fbcbae773187f1f53deb81863bb485f94aeb3f7a1038`，仅供识别同次构建 |
| 构建号与补丁 | `a37fbc5a-ag01`，172 项 XNU 补丁（166 项基线和 0056–0061）及 4 项板级增量 |
| 全屏组合 | ADT 25,096 字节，`/chosen/text-fixups` 为 1,410 字节、23 条。升级前的 ag01 为 1,222 字节、21 条 |
| Next 运行层 addon | `849b5af11c01d7b02c073cd464f4fa97e0460f7fb4abbd1bd29cdda15879715b`（37,921,296 B，219eddb 运行层） |
| Next 运行层 trustcache | `cf109d3ff9e8b4910c050f4149e319aa7989e7740dc4a03b7565cd47fe447662`（89,800 B，219eddb 运行层） |
| 启动菜单参考 | `reference/unixnu.toml`，SHA-256 `47478ce34a2f5d86c2fc378efc2f6087c3650dff9ac1a81a0ba3ab19df3bef01`，不作为自定义菜单的替换件 |

上表只列参考构建。内核可能含设备绑定值与本机路径，设备树也包含硬件标识。其他设备须本机重建，以自己的内核、运行层和卷为准。请勿上传这些文件或设备备份。

### 0.4 一键安装 Agent Skill

r3 需要**全新的 `--work` 和 `--state-dir`**。保留旧备份，不复用上版任务记录、菜单或构建缓存。在完整发行包根目录运行以下命令。把示例路径换成自己的路径，后续同一任务始终使用同一对目录。

```sh
tool="$PWD/skills/opd2515-ipados27-install/scripts/opd2515_oneclick_install.py"
work="$HOME/opd2515-work-r3"
state="$HOME/opd2515-oneclick-r3"
python3 -B "$tool" doctor --device --work "$work" --state-dir "$state"
python3 -B "$tool" run --work "$work" --state-dir "$state" \
  --ipsw /path/to/iPadOS_27.0.1_24A446_Restore.ipsw
```

上例只做检查和本地构建。写入前请确认当前设备、数据备份、回退路径和机主授权。

| p17 当前状态 | r3 更新后的 iPadOS 版本选项 | Stable 文件 |
|---|---|---|
| 单版本，11 个文件 | `iPad OS - v0.1.6.3` | 不补建文件 |
| 单版本，16 个文件，含完整的 5 个 Stable 文件 | `iPad OS - v0.1.6.3` | 五个文件保留，菜单继续隐藏 Stable |
| 已有标准双版本，16 个文件 | `iPad OS - v0.1.6.3` 和 `STABLE` | 原件保留 |
| 在同一任务中从零首装 | 首次启动阶段默认 Stable，首次升级后只显示 `iPad OS - v0.1.6.3` | 五个文件留在机内 |

重启、关机和工具项保留。**工具不自动删除 Stable 文件。** 定制菜单、无效引用或残缺的 Stable 文件组须先检查，停止自动写入。

- **已有 p17**　用 §7.2 的 `inspect-menu` 核对本机备份，再按[升级说明](docs/oneclick-install.md)确认写入。不要重新分区或初始化数据卷。
- **首次安装**　仅适用于已有 p16、尚无 p17 的设备。需要写入全新 SHNGROOT 时，除 `--confirm-write` 外还需要 `--allow-p16-write`。按 §4.6 完成基线首启，回 ColorOS 后才可运行 `python3 -B "$tool" run --work "$work" --state-dir "$state" --first-boot-done --confirm-write`。
- **独立工具**　发行页另提供 `opd2515-ipados27-install-skill-0.1.6.3-r3.zip`。检查 `release.json` 的构建包地址与摘要。详见[安装工具说明](skills/opd2515-ipados27-install/SKILL.md)。BL 解锁与创建 p16 仍需按 §3 处理。

---

## 1. 全流程总览与路线选择

```text
[S0] ColorOS 16.0.8.310 + 部署 GBL + 解锁 BL + Root
      └─ 仅 BL 解锁前置参考原项目 GuangYiDing/OPPO-Pad-Mini-macOS-Release（§3.1）
[S1] p16 unixnu 分区、SHNGROOT v2、SHNGDATA 数据种子
      ├─ BL 解锁后核验 GBL/Root（§3.2）
      ├─ p16 分区创建：命令直接写在 §3.3（参考原项目第 2 步）
      └─ iPadOS SHNGROOT v2 + Data 种子：直接写在 §4.5（本地从官方 24A446 IPSW 组装）
[S2] 本地构建 Build #51.7 基线内核/运行层/启动镜像（§4）
[S3] 安装 p17（Stable + Next 均为基线），首启初始化数据卷（§4.6）
[S4] 应用 §5 的唤醒、XNU、音频和 GLES 补丁，加入微信与显示规则，重建内核和 payload
[S5] 本地构建 AppleAuthStore 4 KiB 产物并合并运行层/trust（§6）
[S6] 组装六文件 Next 更新包（含 vroot），核准菜单后仅更新 p17 Next（§7）
[S7] 启动 Next，复核版本、实际窗口、录音和既有功能（§8）
```

> 首次使用 [r3 安装工具](docs/oneclick-install.md)时，请按 §0.4 指定独立工作和状态目录。

### 路线选择

| 设备当前状态 | 应走路线 |
|---|---|
| 全新/未解锁 OPD2515 | **S0 → S7**。S0 的 BL 解锁前置按原项目教程；解锁后的 S1–S7 全部直接按本指南执行。 |
| 已解锁/Root/GBL，已有 p16 `unixnu`（含足够空间）但未装 p17 | **S1（SHNGROOT/数据种子）→ S7** |
| 已有 p17 单版本，无 Stable 或已隐藏 Stable | **S4 → S7**。升级时保留单版本。 |
| 已有 p17 标准双版本 | **S4 → S7**。只更新 NEXT，保留 STABLE 入口和文件。 |
| 旧版 NEXT 或仅有 21 条规则的 ag01 | **S4 → S7**。先识别原布局并备份旧 NEXT，跳过重分区和初始化。 |
| 想交给 Agent 从空宿主机自动跑通 | **直接使用 [一键安装 skill](docs/oneclick-install.md)**；BL 解锁与 p16 创建仍人工，其余由 skill 执行。 |
| 自定义菜单或启动项异常 | 停止自动升级，核对原配置、文件清单和恢复材料。不要套用参考菜单。 |

> **已有 p17 的升级**只改 NEXT 对应文件和菜单。无需创建分区、格式化、写入 SHNGROOT 或初始化数据。首装需先完成 §4.6 的基线启动。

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
- 若已有 p16：名称为 `unixnu`，有足够空间（`setup_dualboot_p17.py` 会在尾部再缩小 512 MiB）；若 p16 不存在，先执行 §3.3 的 p16 创建步骤。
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
brew install python@3.12 llvm lld zstd mtools dtc cmake unifdef android-platform-tools blacktop/tap/ipsw bison glslang shaderc spirv-tools meson ninja flex rustup
export PATH="$(brew --prefix rustup)/bin:$(brew --prefix bison)/bin:$(brew --prefix flex)/bin:$(brew --prefix llvm)/bin:$(brew --prefix lld)/bin:$PATH"
rustup toolchain install 1.98.0 --profile minimal --component rust-src
python3.12 -m venv "$HOME/.venvs/opd2515-r3"
. "$HOME/.venvs/opd2515-r3/bin/activate"
python3 -m pip install meson==1.9.1 Mako==1.3.10 MarkupSafe==3.0.4 packaging==25.0 PyYAML==6.0.3 ply==3.11
```

- Apple Silicon Mac 首次连接 Android/GBL 设备时，如弹出 “Allow accessory to connect?” 请允许；否则 `adb devices`/`fastboot devices` 为空。

### 2.3 备份与隐私门

- 完整备份个人数据（解锁/降级会清空数据）。
- 对任何写盘动作先只读备份；p17 完整备份与 `backup_device.py` 的 4 项底层备份都只留在本机。
- 不把 `backup-*`、`vendor-fw-*`、`inputs/`、`local-ipados27-kit/`、`esp-update/`、`shngroot-*.img`、运行层、token、日志或截图提交/上传/发送。

---

## 3. BL 解锁后：GBL / Root 核验与 p16 分区

> **分工说明**：**BL 解锁本身**（降级到 ColorOS 16.0.8.310、部署 GBL、解锁 Bootloader、KernelSU Root）只参考原项目 [GuangYiDing/OPPO-Pad-Mini-macOS-Release](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/blob/a37fbc5ac46bce28b51e70884ec14977ab74fd40/docs/UNLOCK_AND_ROOT_GUIDE.md)；**BL 解锁/Root/GBL 就绪后的安装过程全部直接写在本指南**（§3.2 起：GBL/Root 核验 → p16 分区 → iPadOS 资产与 SHNGROOT → 基线 p17 → 172 补丁内核 → AppleAuthStore → Next 更新 → 验收/回滚），不再要求 Agent 跳转原项目文档。原项目作者与上游作者致谢见 [§12](#12-参考项目与致谢)。

**本仓库与发布包不提供 BL 解锁工具、降级 ROM、提权模块或第三方闭源工具，也不复制绕过官方校验的操作步骤。** 若设备尚未解锁，请先按原项目教程完成；只有解锁、Root、GBL 都就绪后才继续 §3.2。

### 3.1 唯一需要参考的原项目（BL 解锁前置）

- 解锁 / 降级 / GBL / KernelSU Root 教程：[UNLOCK_AND_ROOT_GUIDE.md](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/blob/a37fbc5ac46bce28b51e70884ec14977ab74fd40/docs/UNLOCK_AND_ROOT_GUIDE.md)
- 原项目从零安装总览：[FIRST_TIME_INSTALL.md](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/blob/a37fbc5ac46bce28b51e70884ec14977ab74fd40/docs/FIRST_TIME_INSTALL.md)（本指南 §3.3 的 p16 分区命令即参考其第 2 步；但**不要**照搬其 macOS SHNGROOT 步骤，iPadOS 的 SHNGROOT v2 在 §4.5 构建）
- 原教程列出的上游参考（请从原项目页面获取最新链接并自行核对许可/风险）：`ByteJuno/OPPO-Pad-Mini-Root-Research`、`gbl_root_canoe`（ditvelo / SuperTurtleDev 等）、`koaaN/x9u-preload-builder`、`tiann/KernelSU`、ColorOS 助手。

原项目教程覆盖：ColorOS 17 → `OPD2515_16.0.8.310(CN01)` 降级、临时提权、12 分区备份、部署 GBL、解锁 Bootloader（会清空数据）、KernelSU 3.3.0 LKM 永久 Root，以及官方降级通道现状。**以上 BL 解锁前置不在本指南复制；完成后继续 §3.2。**

### 3.2 BL 解锁后硬门（ColorOS Root ADB）

```sh
adb devices
adb -d shell 'getprop ro.product.model; getprop ro.product.device; getprop ro.boot.flash.locked; getprop ro.boot.verifiedbootstate; getprop ro.boot.slot_suffix; id'
adb -d shell 'su -c "id; blockdev --getss /dev/block/sda; sgdisk --info=16 /dev/block/sda; sgdisk --info=17 /dev/block/sda"'
```

必须满足：`OPD2515 / OP6548L1`；`ro.boot.flash.locked=0`；`ro.boot.verifiedbootstate=orange`；`su -c id` 为 `uid=0(root)`；`blockdev --getss /dev/block/sda` 为 `4096`。

GBL Fastboot 核验（需要时）：关机 → 按住**音量上 + 电源** → 看到 `Entering Boot Menu` 松开 → 等 3 秒 → 选 `Enter Fastboot` → 电脑执行：

```sh
fastboot devices
fastboot getvar product    # 必须是 canoe
```

**禁止** `adb reboot bootloader`、电源+音量下进入原厂 ABL Fastboot。原项目红线同样适用：不照抄 `_a/_b` 槽位；不混用 `ABL_normal` 版本；不触碰 `Unlock Critical`、`Lock Device`、`Write DeviceInfo`、`ARB Tools`；解锁/降级会清空数据，2FA/TOTP、照片、聊天记录必须先备份。

不满足以上任一条件：停止，回 §3.1 原项目完成 BL 解锁/GBL/Root。

### 3.3 创建 p16 unixnu 分区（仅当不存在时，高危）

> 若 `sgdisk --info=16 /dev/block/sda` 已存在名为 `unixnu` 的分区且容量达标（见下表），**跳过 §3.3**，直接做 §3.4 与 §4。  
> 本节会修改 LUN0 GPT、在线缩小 Android `userdata`，属高危操作；必须先完整备份个人数据、电量 ≥ 50%、使用稳定数据线。流程与命令参考原项目 `FIRST_TIME_INSTALL.md` 第 2 步及 UniXNU `scripts/dual_sys/{gpt.py,f2fs-shrink.c}`；`gpt.py`/`f2fs-shrink.c` 可从 §4.2 的 `<WORK>/work/UniXNU/scripts/dual_sys/` 取得，亦可先完成 §4.1–4.2 再回来执行本节。

| 机型 | 推荐 Data 种子 | p15 userdata（Android 剩余） | p16 unixnu | p16 严格下限 |
|---|---:|---:|---:|---:|
| 12+512 GB | `306 GiB` | ~129.59 GiB | **328.00 GiB** | 327.01 GiB |
| 12+256 GB（优先） | `128 GiB` | ~69 GiB | **150.00 GiB** | 149.004 GiB |
| 12+256 GB（均衡） | `96 GiB` | ~101 GiB | **118.00 GiB** | 117.003 GiB |
| 12+256 GB（轻量） | `64 GiB` | ~133 GiB | **86.00 GiB** | 85.002 GiB |

p16 之后还要在尾部再缩 512 MiB 给 p17（`setup_dualboot_p17.py` 执行），上表已预留。

#### 3.3.1 备份原始 GPT（ColorOS Root ADB）

```sh
mkdir -p backup-gpt-orig
adb -d shell 'su -c "
  dd if=/dev/block/sda of=/data/local/tmp/sda-gpt-primary.orig bs=4096 count=6
  LAST_LBA=\$(( \$(blockdev --getsize64 /dev/block/sda) / 4096 ))
  dd if=/dev/block/sda of=/data/local/tmp/sda-gpt-backup.orig bs=4096 skip=\$((LAST_LBA - 5)) count=5
  blockdev --getsize64 /dev/block/sda
  blockdev --getsize64 /dev/block/by-name/userdata
"'
adb -d pull /data/local/tmp/sda-gpt-primary.orig backup-gpt-orig/
adb -d pull /data/local/tmp/sda-gpt-backup.orig  backup-gpt-orig/
shasum -a 256 backup-gpt-orig/* > backup-gpt-orig/SHA256SUMS.txt
```

记录 `blockdev --getsize64 /dev/block/sda` 为 `TOTAL_BYTES`。

#### 3.3.2 宿主机离线规划新 GPT（只读，0 写盘）

```sh
python3 - <<'PY'
import pathlib, sys
sys.path.insert(0, "<WORK>/work/UniXNU/scripts/dual_sys")  # 或原项目 work/UniXNU/scripts/dual_sys
from gpt import GPT, size_bytes

TOTAL_BYTES = 509272391680  # 替换为 3.3.1 实测值；256 GB 机型不同
SIZE_GIB    = "328"         # 512 GB 用 328；256 GB 用 150 / 118 / 86
sector = 4096
total_lba = TOTAL_BYTES // sector
primary = pathlib.Path("backup-gpt-orig/sda-gpt-primary.orig").read_bytes()
backup  = pathlib.Path("backup-gpt-orig/sda-gpt-backup.orig").read_bytes()
g = GPT(primary, backup, sector, total_lba)
new_p, new_b, layout = g.split(size_bytes(SIZE_GIB), userdata_index=15)
pathlib.Path("backup-gpt-orig/gpt-primary.after").write_bytes(new_p)
pathlib.Path("backup-gpt-orig/gpt-backup.after").write_bytes(new_b)
print("OLD_BYTES    =", layout["old_userdata_bytes"])
print("NEW_BYTES    =", layout["new_userdata_bytes"])
print("LIMIT_BLOCKS =", layout["new_userdata_bytes"] // 4096)
print("UNIXNU_BYTES =", layout["unixnu_bytes"])
print("UNIXNU_LBA   =", layout["unixnu_start"], "..", layout["unixnu_end"])
print("BACKUP_LBA   =", g.total - 1 - g.h["blocks"])
PY
```

记下 `OLD_BYTES`、`NEW_BYTES`、`LIMIT_BLOCKS`、`UNIXNU_BYTES`、`UNIXNU_LBA` 与 `BACKUP_LBA`。GPT 规划器保持 MBR、p1–p14 与 p15 起始 LBA/Type GUID/属性不变。

#### 3.3.3 在线收缩 F2FS（ColorOS Root ADB）

从 `<WORK>/work/UniXNU/scripts/dual_sys/f2fs-shrink.c` 静态编译 ARM64 版（Android NDK 或 musl 均可）：

> 下面命令中的 `<OLD_BYTES>`、`<OLD_BLOCKS>`、`<LIMIT_BLOCKS>`、`<BACKUP_LBA>` 是占位符，必须替换为 §3.3.1/§3.3.2 与 probe 的实测数值后再执行；不要原样复制。

```sh
aarch64-linux-android34-clang -O2 -static -o f2fs-shrink <WORK>/work/UniXNU/scripts/dual_sys/f2fs-shrink.c
adb -d push f2fs-shrink /data/local/tmp/f2fs-shrink
adb -d shell 'su -c "chmod 700 /data/local/tmp/f2fs-shrink && /data/local/tmp/f2fs-shrink probe /dev/block/by-name/userdata"'
```

确认 probe 的 `partition_bytes == OLD_BYTES`，记下 `blocks` 为 `OLD_BLOCKS`。然后执行在线缩容（数分钟，保持亮屏供电，勿操作大读写）：

```sh
adb -d shell 'su -c "/data/local/tmp/f2fs-shrink shrink /dev/block/by-name/userdata <OLD_BYTES> <OLD_BLOCKS> <LIMIT_BLOCKS>"'
adb -d shell 'su -c "/data/local/tmp/f2fs-shrink probe /dev/block/by-name/userdata"'
```

**写 GPT 前硬门**：probe 输出的新 `blocks * 4096 <= NEW_BYTES`（即 `blocks <= LIMIT_BLOCKS`）。不满足就严禁继续，用正确的 `LIMIT_BLOCKS` 重新缩容。

#### 3.3.4 先备后主提交 GPT、回读并立即重启

```sh
adb -d push backup-gpt-orig/gpt-primary.after /data/local/tmp/
adb -d push backup-gpt-orig/gpt-backup.after  /data/local/tmp/
shasum -a 256 backup-gpt-orig/gpt-primary.after backup-gpt-orig/gpt-backup.after
adb -d shell 'su -c "sha256sum /data/local/tmp/gpt-primary.after /data/local/tmp/gpt-backup.after"'
```

两端 SHA-256 必须逐字一致。然后提交（把 `BACKUP_LBA` 换成 3.3.2 输出；512 GB 通常 124334075，**不要照抄**）：

```sh
adb -d shell 'su -c "
set -eu
BACKUP_LBA=<BACKUP_LBA>
dd if=/dev/block/sda of=/data/local/tmp/p.cur bs=4096 count=6 2>/dev/null
dd if=/dev/block/sda of=/data/local/tmp/b.cur bs=4096 skip=\$BACKUP_LBA count=5 2>/dev/null
cmp /data/local/tmp/p.cur /data/local/tmp/sda-gpt-primary.orig
cmp /data/local/tmp/b.cur /data/local/tmp/sda-gpt-backup.orig
sync
dd if=/data/local/tmp/gpt-backup.after of=/dev/block/sda bs=4096 seek=\$BACKUP_LBA conv=notrunc
sync
dd if=/dev/block/sda of=/data/local/tmp/b.chk bs=4096 skip=\$BACKUP_LBA count=5 2>/dev/null
cmp /data/local/tmp/b.chk /data/local/tmp/gpt-backup.after
dd if=/data/local/tmp/gpt-primary.after of=/dev/block/sda bs=4096 seek=0 conv=notrunc
sync
dd if=/dev/block/sda of=/data/local/tmp/p.chk bs=4096 count=6 2>/dev/null
cmp /data/local/tmp/p.chk /data/local/tmp/gpt-primary.after
echo GPT_COMMIT_AND_READBACK_OK
"'
```

看到 `GPT_COMMIT_AND_READBACK_OK` 后**立刻重启**：

```sh
adb -d reboot
```

切勿 `umount /data`、`partprobe` 或 `blockdev --rereadpt`。任意 `cmp` 失败时不要重启，可用备份 GPT 按同样偏移 `dd` 还原后排查。

#### 3.3.5 重启回 ColorOS 后验收

```sh
adb -d shell 'su -c "
  ls -l /dev/block/by-name/unixnu
  blockdev --getsize64 /dev/block/by-name/userdata /dev/block/by-name/unixnu
  sgdisk --verify /dev/block/sda
  /data/local/tmp/f2fs-shrink probe /dev/block/by-name/userdata
"'
```

预期：`sgdisk --verify` 输出 `No problems found`；`unixnu` 指向 `/dev/block/sda16` 且容量 = `UNIXNU_BYTES`；F2FS `partition_bytes == NEW_BYTES` 且 `blocks * 4096 <= partition_bytes`。通过后进入 §4；p16 的 SHNGROOT/数据种子在 §4.5 写入。

### 3.4 进入 §4 前的总检查

- `OPD2515 / OP6548L1`，iPadOS 27.0.1（24A446）目标；
- BL 已解锁（`flash.locked=0`、`verifiedbootstate=orange`），Root 可用，GBL `product=canoe`（需要时）；
- p16 `unixnu` 已存在且有足够空间（§3.3 完成或原本已有）；
- 所有个人数据已备份；p16/p17 的写盘方案与回滚材料已准备。

---

## 4. 本地组装 iPadOS 27 资产与基线系统（不随发布）

> 本节所有源码、IPSW、固件、SHNGROOT 与启动镜像都在本机生成。对外只记录命令、结果与脱敏哈希；**不要上传产物**。

### 4.1 获取上游刷机项目（固定提交）

```sh
git clone https://github.com/aigogogo123/opd2515-ipados27-flasher.git "$HOME/opd2515-ipados27-flasher"
cd "$HOME/opd2515-ipados27-flasher"
git checkout f87ae55a6fc3d476d13d2828f30e204149156407
export FLASHER="$PWD"
export S="$FLASHER/skills/opd2515-ipados27-flasher/scripts"
python3 "$S/apply_build50_patches.py" --verify-only --json
```

期望离线校验 6 份 Build #51.7 补丁全部通过。详细说明见上游 [README](https://github.com/aigogogo123/opd2515-ipados27-flasher/blob/f87ae55a6fc3d476d13d2828f30e204149156407/README.md) 与 [BUILD_FROM_SOURCE.md](https://github.com/aigogogo123/opd2515-ipados27-flasher/blob/f87ae55a6fc3d476d13d2828f30e204149156407/skills/opd2515-ipados27-flasher/references/BUILD_FROM_SOURCE.md)。

### 4.2 克隆并打补丁到本地工作区

```sh
python3 "$S/apply_build50_patches.py" \
  --workspace "$HOME/opd2515-work-r3" --clone --apply --json
```

这会克隆 6 个固定上游仓库（OPPO-Pad-Mini-macOS-Release、UniXNU、AdrenoMetal、GopFramebuffer、SoftwareAES、XnuPrelink）及 UniXNU 子模块，并原子应用 Build #51.7 的 6 份纯文本补丁。后续命令中 `<WORK>` 指该目录，`<release>` 指解压后的发布包根目录（含 `patches/`、`tools/`、`reference/`），`<flasher>` 指 §4.1 的 `$FLASHER` 目录；新开终端请重新设置这些变量。

### 4.3 提取自己设备的固件（只读）

在 ColorOS Root ADB 下：

```sh
python3 "$S/extract_vendor_fw.py" \
  --mode build --out "$HOME/opd2515-fw-build" --dry-run
python3 "$S/extract_vendor_fw.py" \
  --mode build --out "$HOME/opd2515-fw-build"
```

按上游 `BUILD_FROM_SOURCE.md` §Step 2 将 `gpu-firmware/`、`wifi-bdf/`、`vpu40_1v.mbn`、`sensors_registry.bin` 复制到 `<WORK>/inputs/...` 与 `<WORK>/vendor-fw-out/`。不同 ColorOS 小版本的 `gen80900_zap.mbn` 可能有不同签名，若 `build-opd2515-drivers.py` 报 pin 不匹配，按上游说明更新 `board/opd2515/configs/gpu-firmware.pins`。这些固件来自你自己的平板，**不得上传**。

### 4.4 配置工作区、拉取开源依赖与官方 IPSW

```sh
cd "$HOME/opd2515-work-r3/work/UniXNU"
python3.12 -m venv "$HOME/.venvs/opd2515-r3"
. "$HOME/.venvs/opd2515-r3/bin/activate"
python3 -m pip install meson==1.9.1 Mako==1.3.10 MarkupSafe==3.0.4 packaging==25.0 PyYAML==6.0.3 ply==3.11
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

- 官方 IPSW 从 Apple 获取，核对 build 为 `24A446`。`./unixnu ipsw fetch --ipsw <...>` 会按需提取成员；随后运行 `./unixnu runtime` / `./unixnu kernel` 时，工具会自动把 `OS` 与 `Cryptex1,SystemOS` 的 `.dmg.aea` 解密为原始 APFS 镜像并缓存到 `<WORK>/work/UniXNU/out/ipsw/24A446/`（本机为 `043-68950-668.dmg` 与 `043-69086-713.dmg`；AEA key 由 `ipsw` 工具获取，macOS 使用 `/usr/bin/aea` 解密）。如手动处理，参考上游 `references/asset-extraction.md`；确保解密后的原始 APFS 镜像位于该目录或 `--decrypted-dir` 指向的位置（脚本优先找 `OS.dmg` / `SystemOS.dmg`，也按文件字节数匹配）。`--vroot-dir` 使用 `./unixnu kernel` 生成的 VROOT01 目录，默认 `<WORK>/work/UniXNU/out/opd2515/ipados-27.0.1-24A446/opd2515_ipados27/tree/build/verified-root-24A446`（含 `OS/manifest.header.bin` 与 `SystemOS/manifest.header.bin`）。
- 如需由 Agent 从头 fetch 官方开源组件（XNU 等），使用 `./unixnu fetch`；不要从本发布包寻找这些源码。

### 4.5 构建基准运行层、SHNGROOT v2 与基线内核

以下命令在 `<WORK>/work/UniXNU`（即 `$HOME/opd2515-work-r3/work/UniXNU`）执行；先按 §4.4 设置 `PATH` 并 `unset SDKROOT`。

#### 4.5.1 首次生成 Data 种子与基准运行层（只做一次）

1. 编辑 `<WORK>/board/opd2515/board.toml`：
   - 在 `[os_overrides."ipados-27.0.1-24A446".payload.runtime]` 临时把 `enabled = true`；
   - 设置 `data_gib`：**512 GB 机型 `306`；256 GB 机型 `128`（推荐）/ `96` / `64`**。它决定 `data.dbr` 的逻辑大小，必须与 §3.3 的 p16 大小配套（306→328 GiB、128→150 GiB、96→118 GiB、64→86 GiB）；
   - 在 `[components] include` 临时加入 `"AdrenoMetal"`，并确认 `patches/mesa` 链接存在（`ls -ld <WORK>/work/UniXNU/patches/mesa`）。
2. 运行首次 runtime 初始化（编译 Turnip/AdrenoMetal、收集 24A446 TrustCache、生成 Data 种子并绑定 Data UUID，耗时较长）：

```sh
./unixnu runtime --init-data
```

   产物在 `out/opd2515/ipados-27.0.1-24A446/opd2515_ipados27/runtime/`：`data.dbr` 已是所选容量的完整 `DBRDISK1` 种子（512 GB 实机为 306 GiB），另有 addon 与 owner trust。实际文件名以 `runtime/generated.json` 的 `data_ramdisk` / `gpu_addon` / `trust_cache` 为准（不同上游提交可能是 `appsync-addon.bin` 或 `gpuaddon.bin`）。
3. 完成后把 `board.toml` 的 `enabled` 改回 `false`，并从 `[components] include` 移除 `"AdrenoMetal"`（保留会导致后续 `./unixnu kernel` 请求 Adreno740）。
4. 在 `unixnu.local.toml` 的 `[build]` 段固定刚生成的三个路径（不要重建种子）：

```toml
owner_trust_cache = "<WORK>/work/UniXNU/out/opd2515/ipados-27.0.1-24A446/opd2515_ipados27/runtime/<generated trust>"
gpu_addon         = "<WORK>/work/UniXNU/out/opd2515/ipados-27.0.1-24A446/opd2515_ipados27/runtime/<generated addon>"
data_ramdisk      = "<WORK>/work/UniXNU/out/opd2515/ipados-27.0.1-24A446/opd2515_ipados27/runtime/data.dbr"
```

> **Data 种子说明**：`./unixnu runtime --init-data` 会直接按 `data_gib` 生成完整 `data.dbr`，此时**无需再 grow**。如果你使用的是上游 2 GiB 基础种子 `data-ram2g.dbr`，才需要 `grow_data_seed.py` 向上扩容：`python3 "$S/grow_data_seed.py" --mode inspect --base ./data-ram2g.dbr --json`、`--mode grow --base ./data-ram2g.dbr --out ./data-306g.dbr --gib 306`（256 GB 用 128/96/64），然后把 `data_ramdisk` 指向生成的 `.dbr`。**已有数据卷或已初始化种子绝不可缩小/替换**。

#### 4.5.2 构建基线内核与 payload

```sh
cd "$HOME/opd2515-work-r3/work/UniXNU"
./unixnu kernel
./unixnu payload
```

内核构建会生成 VROOT01 头目录 `.../tree/build/verified-root-24A446/`（含 `OS/manifest.header.bin` 与 `SystemOS/manifest.header.bin`），并产出 `payload/payload.img`。

#### 4.5.3 构建并写入 iPadOS 27 `SHNGROOT v2`（仅当 p16 尚无 iPadOS SHNGROOT）

p16 分区本身由 §3.3 创建。以下命令先在宿主机生成镜像，再在 ColorOS Root ADB 下写入 p16；**只写 p16，不要碰 `userdata`/`efisp`**。

```sh
# 4a. 核对本地已解密的 OS/SystemOS 与 VROOT01 头（路径以实际构建输出为准）
DEC="$HOME/opd2515-work-r3/work/UniXNU/out/ipsw/24A446"
VROOT="$HOME/opd2515-work-r3/work/UniXNU/out/opd2515/ipados-27.0.1-24A446/opd2515_ipados27/tree/build/verified-root-24A446"
ls -lh "$DEC" "$VROOT/OS/manifest.header.bin" "$VROOT/SystemOS/manifest.header.bin"

# 4b. 构建 SHNGROOT v2（host-only；脚本拒绝直接写 /dev/*）
cd "$HOME/opd2515-work-r3"
python3 "$S/extract_ipsw_ipados27.py" --mode build-shngroot \
  --decrypted-dir "$DEC" --vroot-dir "$VROOT" \
  --out ./shngroot-opd2515-24A446.img --dry-run
python3 "$S/extract_ipsw_ipados27.py" --mode build-shngroot \
  --decrypted-dir "$DEC" --vroot-dir "$VROOT" \
  --out ./shngroot-opd2515-24A446.img
# 记下 shngroot-opd2515-24A446.json 中的 manifest_sha256

# 4c. 在 ColorOS Root ADB 下写入 p16，并回读前 4 KiB manifest
adb -d shell 'su -c "ls -l /dev/block/by-name/unixnu && blockdev --getsize64 /dev/block/by-name/unixnu"'
adb exec-in "su -c 'dd of=/dev/block/by-name/unixnu bs=4194304 conv=fsync'" < ./shngroot-opd2515-24A446.img
adb exec-out "su -c 'dd if=/dev/block/by-name/unixnu bs=4096 count=1 2>/dev/null'" | shasum -a 256
```

回读 SHA-256 必须等于 JSON 中的 `manifest_sha256`（即 4096 B 的 SHNGROOT v2 manifest 哈希）。`build-shngroot` 会校验 VROOT01 镜像/表 SHA-256 与解密镜像大小，且只写主机文件。

> `setup_dualboot_p17.py` 假设 p16 `unixnu` 已存在且有空间，仅从 p16 尾部再缩 512 MiB 并创建/写入 p17；**p16 的创建已在 §3.3 直接给出，SHNGROOT v2 与 Data 种子已在 §4.5 直接给出**。

### 4.6 安装基线 p17（Stable + Next 都为基线）

本节仅用于没有 p17 的首装。优先按 §0.4 使用工具。若手工复核，以下 `<first-boot-menu>` 是核准的过渡菜单绝对路径。工具在 `<state-dir>/artifacts/unixnu-first-boot.toml` 生成该文件，默认选择基线 Stable。请勿直接使用默认 NEXT 的 `reference/unixnu.toml`。

先打包基线启动镜像并生成 `local-ipados27-kit`。

```sh
cd "$HOME/opd2515-work-r3"
python3 scripts/pack_bootimg.py \
  --unixnu-efi releases/efi/UniXNU.efi \
  --payload work/UniXNU/out/opd2515/ipados-27.0.1-24A446/opd2515_ipados27/payload/payload.img \
  --darwinboot-efi releases/efi/DarwinBoot.efi \
  --no-identity-bin \
  --output out/opd2515-ipados27.img

S="${FLASHER:?请先按 §4.1 设置 FLASHER}/skills/opd2515-ipados27-flasher/scripts"
python3 "$S/extract_esp_kit.py" \
  --boot-img out/opd2515-ipados27.img --mode full-kit --out ./local-ipados27-kit --unixnu-toml "<first-boot-menu>"
```

只读预检、备份、预演并安装 p17：

```sh
S="$FLASHER/skills/opd2515-ipados27-flasher/scripts"
python3 "$S/preflight_check.py" --json
python3 "$S/backup_device.py" --out ./opd2515-backup
python3 "$S/setup_dualboot_p17.py" --backup-dir ./opd2515-backup \
  --payload-dir ./local-ipados27-kit --unixnu-toml "<first-boot-menu>" --dry-run
python3 "$S/setup_dualboot_p17.py" --backup-dir ./opd2515-backup \
  --payload-dir ./local-ipados27-kit --unixnu-toml "<first-boot-menu>"
```

- 如果 Android 未暴露 `/dev/block/sda17`（`BLKRRPART EBUSY`），脚本会提示重启；重启后运行带 `--skip-partition --format-p17` 的第二阶段。
- 仅当本次写入了全新 SHNGROOT，手动选择 `INIT` 一次，完成初始化后重启。已初始化过的设备切勿选择 INIT 或添加 `data-reset=1`。
- 让默认的 Stable 进入桌面一次，确认 Data 可用后回到 ColorOS。这一步让系统生成 `ls-store-rebuilt-4`，避免首次启动补丁 `0061` 时因缺少标记而反复重启。
- 在同一首装任务中确认 `--first-boot-done` 后，工具才执行首次 NEXT 升级。正式菜单只显示 `iPad OS - v0.1.6.3`，不再显示 INIT 或 STABLE。五个 Stable 文件保留在分区内。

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

### 5.4 应用板级增量并重建内核与 payload

下列步骤适用于已完成 §5.1–5.3、尚未加入四项 ag01 改动和微信、全屏规则的独立工作区。若已使用本版工具，转到 §5.5 核对结果。手工执行时，任一补丁上下文不匹配即停止，不要强套、跳过或重复追加。

```sh
(
  set -eu
  SRC="<WORK>"
  PKG="<release>"
  for item in audio-ram/01-adsp-wpss.patch audio-ram/02-audio-wake.patch \
              audio-ram/03-mic-gain.patch ag01/04-gles01.patch \
              0004-wechat-8.0.81-text-fixups.patch fullscreen/auto-canvas-24A446.patch
  do
    git -C "$SRC" apply --check "$PKG/patches/$item"
    git -C "$SRC" apply "$PKG/patches/$item"
  done
)
```

确认六份增量都已成功应用后再继续。前四份改动位于板级源码，不加入 XNU 的 `series`。最后两份修改 24A446 的 `payload.text_fixups`。先加入微信规则，再由全屏补丁在它们之前插入两条显示规则。不要叠加早期实验补丁。

```sh
cd "<WORK>/work/UniXNU"
python3.12 -m venv "$HOME/.venvs/opd2515-r3"
. "$HOME/.venvs/opd2515-r3/bin/activate"
python3 -m pip install meson==1.9.1 Mako==1.3.10 MarkupSafe==3.0.4 packaging==25.0 PyYAML==6.0.3 ply==3.11
unset SDKROOT
export OPD_BUILD_ID=a37fbc5a-ag01   # 自行修改构建号时保留实际记录
./unixnu kernel
./unixnu payload
```

- 依据 §0.3 对照 172 项 XNU 补丁和四项板级改动。本地构建号、工具链、路径与目标设备的绑定值会改变摘要。跨机复用内核可能导致 `Failed to mount root device @IOKitBSDInit.cpp:1001`。`CONFIG_XNU_OWNER_DATA_VOLUME_UUID` 和 `unique_chip_id` 应与目标设备匹配，ADT 与 vroot 应来自同一次构建。
- **补丁 `0061` 的启动前标记（全新 Data 尤其注意）**：`0061` 会先检查 `/private/var/ngpu/ls-store-rebuilt-4`；缺失时会打印 `[opd-index] skipped precheck` / `ls_status=-3`，跳过旧 `.csstore` 清理，在部分已有 Data 卷上会导致 SpringBoard 连续 `NSException` 崩溃并回 UniXNU（#7）。首次使用 Next 前，先用 **Build #51.7 基线 Stable（`appsync=0`）** 启动一次，让该标记产生，再切 Next；v0.1.5 的 [一键安装 skill](docs/oneclick-install.md) 已把这一顺序固化为首次流程。不要为绕过它而随意清空 Data 卷。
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

- 在本机构建目录复核 `payload/payload.json` 里的 `kernel_sha256` 和 `adt_sha256`。从本次 payload 提取设备树与 vroot，不复用旧版产物。

### 5.5 微信与自动全屏的设备树校验

顶层配置会被 iPadOS profile 整表替换。请检查 `board/opd2515/board.toml` 的 `os_overrides."ipados-27.0.1-24A446".payload.text_fixups` 和最终镜像。原始 19 条、全屏两条、微信两条，按这个顺序共 23 条。

以下使用 Python 3.11 以上和 mtools，在 Mac 只读检查本地构建结果。脚本解析项目补丁取出四条规则，并逐字节核对设备树对应属性。

```sh
python3 - "<WORK>" "<release>" <<'PY'
import hashlib, json, pathlib, re, struct, subprocess, sys, tomllib
if not __debug__:
    raise SystemExit("Run without -O")
src, pkg = map(pathlib.Path, sys.argv[1:])
target = src / "work/UniXNU/out/opd2515/ipados-27.0.1-24A446/opd2515_ipados27"
board = tomllib.loads((src / "board/opd2515/board.toml").read_text())
rules = board["os_overrides"]["ipados-27.0.1-24A446"]["payload"]["text_fixups"]
def added(name):
    rows = re.findall(r'^\+  "([^"]+)",$', (pkg / "patches" / name).read_text(), re.M)
    assert len(rows) == 2
    return rows
expected = added("fullscreen/auto-canvas-24A446.patch") + added("0004-wechat-8.0.81-text-fixups.patch")
assert len(rules) == 23 and rules[-4:] == expected
assert all(rules.count(r) == 1 for r in expected)
payload = target / "payload"
adt = subprocess.check_output(["mtype", "-i", str(payload / "payload.img"), "::/EFI/UniXNU/Payloads/kernel.macho.adt"])
info = json.loads((payload / "payload.json").read_text())
assert hashlib.sha256(adt).hexdigest() == info["adt_sha256"]
assert hashlib.sha256((target / "kernel/kernel.macho").read_bytes()).hexdigest() == info["kernel_sha256"]
key = b"text-fixups".ljust(32, b"\0")
assert adt.count(key) == 1
i = adt.index(key) + len(key)
size, = struct.unpack_from("<I", adt, i)
assert size == 1410 and adt[i+4:i+4+size] == ("\0".join(rules) + "\0").encode()
print("PASS", len(rules), size)
PY
```

若只读到 21 条或 1,222 字节，仍缺全屏规则。回到 §5.4 检查两个设备树补丁的顺序及所选 profile，勿用他人的 ADT 替换。微信登录后的图形初始化还依赖 ag01 的 GLES 改动，详见[微信两阶段修复](docs/wechat-8.0.81.md)。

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

mkdir -p build/runtime-stage/daemons
cp anisetted/org.unixnu.anisetted.plist build/runtime-stage/daemons/
cp nacd/org.unixnu.nacd.plist build/runtime-stage/daemons/
cp sapd/org.unixnu.sapd.plist build/runtime-stage/daemons/
```

> `build-compat.py` 会重建 `build/runtime-stage`，因此 `daemons/` 目录必须在四个 `build-*.py` 之后、复制 plist 之前创建（#7 复现要点 3）。v0.1.5 的 `skills/opd2515-ipados27-install/scripts/auth_runtime.py` 已按此顺序自动执行。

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

AppleAuthStore 自身的主机测试（在 **AppleAuthStore 源码目录**执行，不是本发布包的 `tests/`；上游 README 列出；按需安装 OpenSSL 3、MbedTLS 3.6.2、`pkg-config`；`test_fpdec_crypto` 需 `-Wno-unused-function`）：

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

若不一致，先检查分支 commit、`--pagesize 4096` 与源码是否被改动。**跨工具链（例如不同 Xcode/macOS 版本）重建的 4 KiB 产物 CDHash 可能不同**；外部设备复测（#7）在 GitHub Actions `macos-26` / Xcode 26.6 下得到不同 CDHash，但 `codesign --verify --strict` 与 `Page size=4096` 通过、实机运行正常。确认签名与页大小后，可不加 `--require-verified-cdhashes` 合并；v0.1.5 的 `auth_runtime.py` 默认记录差异并验证签名/页大小，`--strict-cdhashes` 仅强制四个 AppleAuthStore 参考 CDHash。**launchd 合并缓存 CDHash 会随 base addon 的 launchd job 数变化**（纯净 base 715 jobs + 3 = 718，维护者含 `opd-debugd` 为 716 + 3 = 719），因此不纳入 strict 失败，只做记录。

### 6.3 准备基准运行层

- 从 §4.5 的 `./unixnu runtime --init-data` 输出取得基准 addon 与 owner trust；以 `runtime/generated.json` 的 `gpu_addon` / `trust_cache` 为准（本机基准为 `gpuaddon.bin` / `owner-trust.bundle`，不同上游提交也可能产出 `appsync-addon.bin`）。本机已验证的 AppleAuth 基准 addon/trust（含可选 `opd-debugd`）哈希为 `20e6bc7a…` / `71606eac…`；上游纯净构建可能不含 `opd-debugd`，哈希会不同，但合并流程相同。
- `opd-debugd` 是开发者 TCP 调试守护进程，**不是启动、App Store 或日常使用所必需**；不要把它暴露到公网或公开其 `.token`。

### 6.4 合并运行层与 owner trust

本发布提供泛化工具，输入全部来自本机：

```sh
cd "<release>"
RUNTIME="<WORK>/work/UniXNU/out/opd2515/ipados-27.0.1-24A446/opd2515_ipados27/runtime"
BASE_ADDON="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["gpu_addon"])' "$RUNTIME/generated.json")"
BASE_TRUST="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["trust_cache"])' "$RUNTIME/generated.json")"
python3 tools/build_auth_runtime.py \
  --base-addon "$BASE_ADDON" \
  --base-trust "$BASE_TRUST" \
  --auth-stage "<path>/AppleAuthStore/build/runtime-stage" \
  --unixnu "<WORK>/work/UniXNU" \
  --out-dir ./auth-runtime \
  --require-verified-cdhashes
```

工具会：向基准 launchd 缓存加入 3 个 AppleAuthStore daemon 并 4 KiB 签名；把 `lib/`、`bin/`、FP 引擎、`GKCentralCache.momd` 叠加到基准 addon；把 5 个 CDHash 追加为 1 个 owner trust 模块。产物在 `./auth-runtime/appsync-addon.bin` 与 `./auth-runtime/appsync-owner-trust.bundle`，元数据在 `build_auth_runtime.json`。

- 使用维护者当前已验证的 219eddb 基准运行时，输出应为 `849b5af1…` / `cf109d3f…`；旧 v0.1.0 基准为 `2174b0e0…` / `fd4dfc5f…`。使用不同的基准运行时（例如没有 `opd-debugd`）时，输出 addon/trust 哈希会不同，这是预期的。只要 4 个 AppleAuthStore CDHash 与 launchd 新缓存 CDHash 正确加入 trust，即可用于你自己的设备。
- **纯净 Build #51.7 基准 addon 的 launchd 缓存（#7 复现要点 4）**：若 `--base-addon` 来自纯净上游缓存的 `appsync-addon.bin`，可能不含 `xpc/launchd.plist` / `xpc/launchd.plist.sig`，直接运行 `build_auth_runtime.py` 会报 `base addon has no xpc/launchd.plist(.sig)`。先从本机解密的 `24A446` `OS.dmg`（只读挂载）提取 `/System/Library/xpc/launchd.plist`，执行：
  ```sh
  codesign --force --sign - --pagesize 4096 --digest-algorithm sha256 \
    --identifier org.unixnu.wifi.launchd-cache --detached launchd.plist.sig launchd.plist
  ```
  再经 `<WORK>/work/UniXNU/scripts/addon-add-dir.py` 把 `xpc/`（`launchd.plist` + `.sig`）打包进临时 base addon，然后把该临时 addon 作为 `--base-addon` 传入。`auth_runtime.py` 已自动完成提取、签名、打包与清理，手工流程仅用于复核。
- 启动时 `lsof`/日志会显示 `store alignment mode=0x1 guid_len=12`（六个商店/账号进程）。

---
### 6.5 r3 的抖音插件与运动节点

一键安装的 `patches` 和 `build` 会应用并检查[运动传感器节点](patches/nt04/motion-nodes.patch)。`auth` 在原运行层上增加 A829 插件和配套模块。使用 `package` 时请选择同一任务完成的产物，旧版 98 项运行层不能搭配 r3 菜单。

手工维护时，请在完整包根目录准备与本机匹配的 [A829 插件](tools/nt04/driver/README.md)。以下仅在本地生成配套文件，`WORK` 指向本次板级构建目录，`AWEME_BUNDLE` 指向本机构建的插件。使用 `export WORK AWEME_BUNDLE` 将已设置的变量传给 Python。要求 §6.4 的两个原文件已在 `auth-runtime`，输出另存至新目录。

```sh
PYTHONPATH=skills/opd2515-ipados27-install/scripts python3 -B - <<'PYCODE'
import os
from pathlib import Path
import aweme_runtime
out = Path("aweme-runtime")
if out.exists():
    raise SystemExit("请保留已有产物并换用新目录")
aweme_runtime.assemble(Path.cwd(), Path(os.environ["WORK"]) / "work/UniXNU",
                       Path(os.environ["AWEME_BUNDLE"]),
                       Path("auth-runtime/appsync-addon.bin"),
                       Path("auth-runtime/appsync-owner-trust.bundle"), out)
PYCODE
```

---
## 7. 组装 Next 更新包并写入 p17

> 只在 **ColorOS Root ADB** 下写 p17。先用 §7.2 的只读步骤备份 512 MiB 引导分区并核对布局，再组包。原有的 Stable 文件保持不变。单版本设备无需补齐另一套启动文件。

### 7.1 准备 `esp-update`（6 文件，含 vroot）

使用 §5 的本机内核与 ADT、§6 的配套运行层及已核准的菜单。`<reviewed-menu>` 代表已复核的目标配置路径。先按 §7.2 备份并识别当前布局，再对照 §0.4 选择 `reference/next-single.toml` 或 `reference/next-dual.toml`。逐项核对路径、参数和动作后再组包。

- 默认项 `ipados-next`，标题严格写作 `iPad OS - v0.1.6.3`，倒计时 3 秒。内核仍指向 `Payloads/kernel-next.macho`，保留数据持久化参数，移除初始化项。
- 单版本菜单只含一个 XNU 系统项。已有标准双版本的升级继续显示 `STABLE`。不得将单版本菜单误判为首次安装。
- 保留第一层 ColorOS 入口、第二层的重启、关机和工具动作。定制菜单停止自动写入。

```sh
mkdir -p ./esp-update
T="<WORK>/work/UniXNU/out/opd2515/ipados-27.0.1-24A446/opd2515_ipados27"
cp "$T/kernel/kernel.macho" ./esp-update/kernel-next.macho
mtype -i "$T/payload/payload.img" ::/EFI/UniXNU/Payloads/kernel.macho.adt > ./esp-update/kernel-next.macho.adt
mtype -i "$T/payload/payload.img" ::/EFI/UniXNU/Payloads/kernel.macho.vroot > ./esp-update/kernel-next.macho.vroot
cp ./aweme-runtime/appsync-addon.bin ./esp-update/kernel-next.macho.gpuaddon
cp ./aweme-runtime/appsync-owner-trust.bundle ./esp-update/kernel-next.macho.trustcache
cp "<reviewed-menu>" ./esp-update/unixnu.toml
(cd ./esp-update && shasum -a 256 kernel-next.macho kernel-next.macho.adt kernel-next.macho.vroot \
  kernel-next.macho.gpuaddon kernel-next.macho.trustcache unixnu.toml > SHA256SUMS.txt)
```

> **v0.1.5 起固定包含 `kernel-next.macho.vroot`**，与 kernel/ADT/addon/trust 一起做 6/6 冷读。外部设备复测（#7）表明，重建内核时若 `unique_chip_id` / 数据卷 UUID 与源机不同，vroot 也可能不同；发布包不再假设 vroot 跨机一致。维护者设备自己的 vroot 仍为 `73d974be…`，但 skill 对任何设备都从本次 payload 提取并写入，避免跨机根卷不匹配。
>
> 请勿使用 `--rotate-to-next`。`reference/unixnu.toml` 仅用于比较，不可直接覆盖。非标准布局请停止自动升级，保留本机配置。

### 7.2 主机端 dry-run 和备份

先在已核对的 ColorOS Root ADB 下备份。本例假定只接入一台目标平板，p17 已卸载，当前目录是本机新建的受限目录。请将 `<release>` 替换为完整发行包目录。

```sh
umask 077
tool="<release>/skills/opd2515-ipados27-install/scripts/opd2515_oneclick_install.py"
test ! -e ./p17.before.img &&
adb -d exec-out 'su -c "dd if=/dev/block/sda17 bs=4M 2>/dev/null"' > ./p17.before.img &&
test "$(wc -c < ./p17.before.img | tr -d ' ')" = 536870912 &&
shasum -a 256 ./p17.before.img &&
adb -d shell 'su -c "sha256sum /dev/block/sda17"'
```

确认两份摘要一致后再继续。已有完整备份时可直接在 Mac 离线检查。下列命令不连接或改写平板。

```sh
python3 -B "$tool" inspect-menu --image ./p17.before.img
```

对照 §0.4 核实菜单、NEXT 与 Stable 文件的对应关系。布局不能识别时停止。备份包含本机专属材料，禁止上传。

确认布局后按 §7.1 组包，最后执行本地 dry-run。修改菜单后应重新生成 `SHA256SUMS.txt` 并再次验证。

```sh
S="${FLASHER:?请先按 §4.1 设置 FLASHER}/skills/opd2515-ipados27-flasher/scripts"
python3 "$S/atomic_upgrade_p17.py" --upgrade-dir ./esp-update --slot next --dry-run
```

### 7.3 执行 Next 槽原子升级

```sh
python3 "$S/atomic_upgrade_p17.py" --upgrade-dir ./esp-update --slot next
```

脚本会验证设备型号、解锁 BL、root、p17 type `0700`；把文件推到设备并逐项校验 SHA-256；在 p17 上以 `.tmp → sync → mv` 写入 6 个文件（Next 内核、ADT、vroot、gpuaddon、trustcache、菜单）；重新挂载只读后冷读校验 6/6，并确认 `IDENTITY.BIN` 哈希未变。

上游脚本只校验本次写入的文件及身份信息。手工升级还须完整回读，核对回读文件与平板上的当前分区摘要。

```sh
test ! -e ./p17.after.img &&
adb -d exec-out 'su -c "dd if=/dev/block/sda17 bs=4M 2>/dev/null"' > ./p17.after.img &&
test "$(wc -c < ./p17.after.img | tr -d ' ')" = 536870912 &&
shasum -a 256 ./p17.after.img &&
adb -d shell 'su -c "sha256sum /dev/block/sda17"' &&
python3 -B "$tool" inspect-menu --image ./p17.after.img
```

核对升级后的完整摘要及文件清单。六项升级文件必须与本地包一致，其余原有文件应原样保留。单版本不得重新出现 Stable 入口。完整分区摘要会随内容、目录布局及时间戳变化。任何校验失败都请停在 ColorOS，保留备份和本次回读。

### 7.4 回滚

- **已有标准双入口**　可在第二层倒计时内选择 `STABLE`。两个入口共用系统和数据卷，切换引导不会恢复用户数据。
- **单版本且保留五个 Stable 文件**　菜单无法直接选 Stable。先从第一层选 `Normal Boot` 回 ColorOS，核对设备、备份、当前布局及五个原文件，确认齐全且匹配后才可按原备份恢复对应入口。
- **单版本且没有 Stable 文件**　恢复 Stable 需要这台设备对应的 Mac 备份。先备份现状，再从有 Stable 的历史副本恢复并校验原五个文件，最后恢复匹配的菜单。只含 11 个文件的备份能恢复当时的单版本状态，不能恢复缺少的 Stable。
- **恢复上一版 NEXT**　按原备份匹配内核、ADT、vroot、运行层与菜单。任何恢复前均应重新取得授权并核对同一设备和分区，恢复后完整回读。不要把清数据、重建 GPT 或重新执行首装作为普通回退步骤。

---

## 8. 启动与验收

### 8.1 启动

1. 拔掉 USB，在 ColorOS 正常关机，黑屏约 10 秒后先按住音量上再按电源，看到 `Entering Boot Menu` 就松手。
2. 第一层选 **iPadOS 27**。更新后应在第二层看到 `iPad OS - v0.1.6.3`，等待 3 秒自动进入。尚在基线初始化阶段时请按 §4.6 操作。
3. 解锁并打开设置，确认桌面可交互后再接回 Mac。若启动异常，按 §7.4 区分单版本和双版本的回退路径。

### 8.2 期望的内核与商店状态

- 串口和健康信息应匹配本机构建号，维护者实测为 `a37fbc5a-ag01`。结合启动菜单、设备树和本次启动时间判定，避免单看 `boot=esp` 误认全屏配置已持久化。
- `unixnu-anisetted /health`：`store_align: "guid"`，服务 provisioned。
- 六个商店/账号进程（`amsengagementd`、`itunesstored`、`appstored`、`accountsd`、`AppStore`、`storekitd`）日志出现 `store alignment mode=0x1 guid_len=12`。
- App Store 可打开；使用设备所有者本人 Apple ID 登录（含双重认证）；购买历史加载；免费应用获取/购买 → 下载 → 安装成功。
- 设置 `store_align.txt` 默认为 `guid`（或不存在即默认）；不要改为 `guid,dt,ua` 除非明确需要并接受 iOS-only 应用 `OsIncompatible` 风险。

### 8.3 v0.1.6.3 验收

核对 NEXT 标题、`ag01`、两个运动节点和完整运行层（原清单加 3 个插件文件，共 99 或 101 项）。检查传感器能力和实际取样，复测抖音首开、切片、返回和重开。具体结果见[机内记录](docs/release-0.1.6.3.md)。

#### 旧版 v0.1.6.2 验收

- 应用索引：串口应出现 `[opd-files] present=0xffff`、`[opd-apps] union_stage=5 union_status=0 ls_status=-4`、`[opd-index] scanned=… matched=1 saved=1 failed=0 ignored=0 errno=0 roll=1`；缓存目录出现 `.opd-ls02-…bak`；主屏/搜索可打开预装应用（相机、Safari 等）。
- 亮屏：锁屏后短按电源应恢复画面并解锁；串口可观察 `[dpu] wake bl fallback`（若系统已自行恢复亮度，该日志可以没有）。长时间、低电量与不同亮度仍需自行复测。
- 微信 8.0.81 应可正常启动。确认原有两条微信规则仍在。登录后主界面和通讯录切换正常，复测无需分享二维码、截图或聊天内容。
- 自动全屏应以 `/chosen/text-fixups` 的 23 条、1,410 字节及两条显示规则为准。直接从桌面启动两款应用，检查竖屏列表顶部与底栏、横屏摇杆与技能触点。系统画布应由 834 × 1194 到 840 × 1260 点。无需改系统显示缩放。
- 断开音频配件，用内置麦克风录轻敲声，录音中熄屏，唤醒后再次轻敲。停止并回放，确认前后均有声音，检查驱动掉样和溢出计数。
- 参考：[wakeroll02 实机验证](docs/wakeroll02-verification.md)、[唤醒记录](docs/display-wake.md)、[应用索引](docs/app-index.md)。

### 8.4 验收边界（不要过度声称）

[本次实测](docs/release-0.1.6.2.md)包含一次临时引导和三次机内脱线启动。机内第一轮验证了两款应用的 840 × 1260 点窗口、触控、微信与内置录音。第二轮以单版本启动，复核哔哩哔哩满屏和微信。前两轮的 NEXT 标题都是 `0.1.6.2`。

第三轮手工将菜单标题改成 `iPad OS - v0.1.6.2`。回读 512 MiB 后确认仅菜单改了一行，其他 10 份文件保持原样。脱线启动后新标题显示完整，可进桌面。第二台全新设备的完整安装、SenPlayer、微信输入法和其他录音路由仍待实测。

历史版本曾完成商店免费应用获取、安装、游戏帧率与视频播放测试。本次没有重跑这些项目。

测试机曾单独备份并移除五个 Stable 原文件。r3 升级保留已有 Stable 文件。手工部署结果不能替代对新版安装脚本的端到端实测。

v0.1.6 的更新器与桥接仅做过无写盘演练，历史资料见[平板更新说明](docs/tablet-updater.md)。

仍未验证/已知问题：重启后的新 App Store 下载/安装；应用更新与收据持久化（部分安装 `Code=5002`）；长期多轮重启与未登录浏览；付费购买/订阅/内购；QQ 飞车下载及游戏运行、自带 Music 无法正常播放（均为应用/系统兼容问题，非商店链路；微信 #4 与哔哩哔哩 #5 已修复关闭）；应用索引旧缓存失效根因；唤醒的连续十次/整夜/低电量/全亮度范围。详见 `docs/known-issues.md` 与 `docs/store-phase2.md`。

---

## 9. 故障排查与安全边界

| 现象 | 处理 |
|---|---|
| `adb devices` 为空 / unauthorized | 解锁平板并允许 USB 调试；macOS 允许配件连接；换数据线；`adb kill-server` 后重试。 |
| 进入 Fastboot 后 `product` 不是 `canoe` | 这是原厂 ABL Fastboot，执行 `fastboot reboot`，按 §2.1 重新用音量上+电源进 GBL。 |
| `setup_dualboot_p17.py` 提示 `BLKRRPART EBUSY` | 正常的两阶段：重启 ColorOS 后用 `--skip-partition --format-p17` 继续。 |
| 内核构建缺 `strstr` 隐式声明 | 0060 之前的 0056 已把 `strstr` 换成内联 `strncmp`；确认补丁版本正确。 |
| 内核重建后索引/唤醒失效 | 检查 `0001` 是否应用、`0061` 是否在 `series`；`./unixnu kernel` 会重建 XNU，未进 `series` 的本地修改会丢失。 |
| 全新 Data 上 `[opd-index] skipped precheck` / `ls_status=-3`，SpringBoard 循环重启 | 先用基线 Stable（`appsync=0`）启动一次创建 `/private/var/ngpu/ls-store-rebuilt-4`，再切 Next；v0.1.5 skill 的 first-time 流程已固化该顺序。不要为绕过而清空 Data 卷。 |
| `base addon has no xpc/launchd.plist(.sig)` | 纯净 Build #51.7 base addon 缺 launchd 缓存；用 `auth_runtime.py` 自动提取/签名/合并，或按 §6.4 手工处理。 |
| AppleAuth CDHash 不一致 | 检查 fork commit `808f303`、`--pagesize 4096`、4 个构建脚本；不要混用 16 KiB 产物。不同 Xcode/macOS 工具链可能产生不同 CDHash（#7 已实机验证），确认签名与 4096 页后可不加 `--require-verified-cdhashes` 合并。 |
| 微信 ADT 提取后没有 `WeChat,16484…` 规则 | 规则必须位于 iPadOS profile 的 `payload.text_fixups`（不是顶层）；用 `apply_lab_patches.py` 应用 0004 后重跑 `build`。Skill 的 `build` 阶段会直接拒绝缺少规则的 ADT。 |
| 商店或音频服务异常 | 先核对本机运行层、内核与配套组件，按 §7.4 确认可用的回退路径。 |
| 启动黑屏或无法进入桌面 | 有 STABLE 入口时才可直接选它。单版本请从第一层回 ColorOS，核对本机备份。不要清空数据卷。 |
| 首次启动 `disk2 not ready` / 黑屏 | 检查 p16 SHNGROOT v2、SHNGDATA 种子；写新 SHNGROOT 后需在菜单手动选择一次 `INIT`（`data-reset=1`），默认 STABLE 不会自动重置；参考上游 troubleshooting。 |
| 窗口仍为 834 × 1194 | 先按 §5.5 检查活动 ADT 及对应配置，确认应用走目标兼容路径。不要切换系统缩放或清空 Data |
| 板级改动未生效 | 复核设备、构建号、四项板级差异和当前实际内核，检查是否跳过重编 |

硬性边界：不碰 Stable（除非明确回滚）、不改 GPT/loader/p16 头/ColorOS；不在 iPadOS 运行中写 p17；不公开 token/账号/镜像/运行层/完整日志；只使用本人 Apple ID 与有权应用。

---

## 10. Agent 执行清单

- [ ] 设备所有者已授权；型号 OPD2515、系统 24A446、电量与备份满足条件。
- [ ] BL 解锁按原项目教程完成；解锁后 GBL（`product=canoe`）与 Root 已按 §3.2 验收；p16 分区已按 §3.3 创建/验收（或原本已存在）。
- [ ] 本地组装：上游 flasher 固定提交 + 6 个锁定仓库 + 自己设备的固件 + 官方 24A446 IPSW；产物未进入公开仓库。
- [ ] 基线 Build #51.7 内核/运行层/启动镜像构建成功；p17 基线安装成功并首启验证。
- [ ] 应用 `patches/0001`、XNU `0056–0061`（写入 `series`）、`KeyStoreProbe-bootargs.diff`；重建 172 补丁内核；标记检查全部通过（含 `.opd-ls02-`、`[opd-index]`、`[dpu] wake bl fallback`）。
- [ ] 重建前按 §5.4 应用四项板级增量和两份设备树补丁，按 §5.5 验证共 23 项和顺序。
- [ ] AppleAuthStore `opd2515-phase2` 4 KiB 产物构建；4 个 CDHash 与已验证值一致；主机测试通过。
- [ ] `tools/build_auth_runtime.py` 合并成功；addon/trust 生成且 CDHash 已追加（维护者当前 219eddb 基准下应为 `849b5af1…` / `cf109d3f…`；旧 v0.1.0 基准为 `2174b0e0…` / `fd4dfc5f…`）。
- [ ] 已用 `inspect-menu --image` 检查本机 p17 副本，区分单版本和双版本。自定义菜单或残缺文件组停止自动写入。
- [ ] 六项均来自本次设备的构建或已核准配置，dry-run、512 MiB 备份、冷读和完整回读通过。身份信息及原有 Stable 文件保持不变。
- [ ] Next 实际构建与设备树匹配，逐项记录主屏、索引、锁屏、录放、全屏、微信与商店的实测和未测结果。
- [ ] 交接记录只写脱敏摘要；回滚路径可用；公开文档不含任何设备秘密或 Apple 源码/二进制。

---

## 11. 来源与许可

- [项目仓库](https://github.com/JeremyGeeker/opd2515-ipados-lab) · [v0.1.6.3 发行包](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.6.3)
- 上游 iPadOS 刷机项目（Build #51.7，commit `f87ae55a…`）：<https://github.com/aigogogo123/opd2515-ipados27-flasher>
- 上游基础项目（解锁/分区/源码基线，commit `a37fbc5a…`）：<https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release>
- AppleAuthStore：<https://github.com/UniXNU/AppleAuthStore> · 本机 fork 分支：<https://github.com/JeremyGeeker/AppleAuthStore/tree/opd2515-phase2>
- 主线原创代码、补丁和文档适用[非商业许可 1.0](LICENSE)。上游材料保留原有许可，已发布版本沿用各自条款。参阅[许可范围与来源](UPSTREAM.md#许可范围)和 [XNU 补丁说明](patches/xnu/README.md#来源与许可)。
- v0.1.6 中的 `OPD 更新` 和 `opd_bridge.py` 仅保留历史源码。本版不提供更新 IPA。旧版生成的桥接私钥只保留在本机。
- 本发布不包含 Apple、OPPO、Qualcomm 或其他厂商的专有固件、Apple iPadOS 源码/IPSW/OS 镜像、运行层 addon/trust、p17 镜像/备份、`IDENTITY.BIN`、账号数据或 token。AppleAuthStore 及其依赖的原作者与许可证见上游仓库。
- 这是非官方社区实验，与 Apple、OPPO、Qualcomm、Google 无隶属或认可关系。

---

## 12. 参考项目与致谢

本指南的**安装流程与命令参考了以下开源项目**；BL 解锁/降级/GBL/Root 前置、p16 分区思路、iPadOS 资产提取与 Build #51.7 构建、双系统安装/回滚与安全门禁均来自这些项目的公开工作。**BL 解锁方法与工具归原项目作者所有，本指南仅声明参考并致谢，不重新分发其工具或固件。** 谨向项目作者与所有贡献者致谢：

- **[GuangYiDing/OPPO-Pad-Mini-macOS-Release](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release)**（作者 **GuangYiDing** 及贡献者）：OPD2515 硬件底包、双系统分区方案、`gpt.py`/`f2fs-shrink.c`、BL 解锁/Root/GBL 教程与 `FIRST_TIME_INSTALL.md` 的 p16/从零安装思路。感谢原作者与社区把这条移植路线走通并公开。
- **[aigogogo123/opd2515-ipados27-flasher](https://github.com/aigogogo123/opd2515-ipados27-flasher)**（作者 **aigogogo123** 及贡献者）：iPadOS 27.0.1 Build #51.7 的本地资产提取、纯文本源码补丁集、p17 双系统安装、原子升级、安全红线与故障排查脚本/文档。本指南 §3.3、§4、§7 的命令与流程大量参考该项目。
- **[UniXNU](https://github.com/UniXNU/UniXNU)** 及 UniXNU 社区（`UniXNU-sheng`、`DarwinBoot`、`XnuPrelink`、`AdrenoMetal`、`GopFramebuffer`、`SoftwareAES`、`ArmSmmu4K`、`QcomIris` 等组件作者与贡献者）：UEFI 引导链、内核预链接、4K 页适配、图形/显示/存储/安全基座；没有这些上游工作就没有本项目的运行基础。
- **[UniXNU/AppleAuthStore](https://github.com/UniXNU/AppleAuthStore)**（及 PR #12、#13 作者与贡献者）：Apple ID/Anisette/NAC/APNs/App Store/FairPlay 兼容栈与 GUID 对齐修复；`JeremyGeeker/AppleAuthStore` 的 `opd2515-phase2` 分支是本指南 §6 的构建来源。
- **UniXNU 相关组件与衍生项目**：[AdrenoMetal](https://github.com/UniXNU/AdrenoMetal)、[ShengUfs](https://github.com/UniXNU/ShengUfs)、[QcomBaseband](https://github.com/UniXNU/QcomBaseband)、[UniXNU-iceland](https://github.com/mzakamin-hub/UniXNU-iceland) 等项目的作者与贡献者：Adreno 829 的 Metal-on-Vulkan 渲染、UFS 存储、基带与图形/音频/USB 适配。感谢你们让 iPadOS 27 在 OPD2515 上真正可用。
- **其他上游**：Apple 开源 XNU/IOStorageFamily/IOHIDFamily 等、Mesa/Freedreno Turnip、Rust AdrenoMetal bridge、EDK2/TianoCore、SuperTurtleDev/gbl_root_canoe、ByteJuno/OPPO-Pad-Mini-Root-Research、tiann/KernelSU 等（完整固定提交与许可见 `UPSTREAM.md`、`upstreams.json` 与各上游仓库）。感谢所有让 OPD2515 移植成为可能的社区作者。

**说明**：本发布不重新分发上述项目的源码或脚本；流程与命令为便于 Agent 执行而整理并注明来源。使用上游脚本/补丁前请阅读其各自许可证与安全说明（OPPO-Pad-Mini-macOS-Release：BSD-2-Clause-Patent，部分组件 GPL；opd2515-ipados27-flasher：MITNC-1.0，补丁保留各自上游许可；UniXNU 等见上游仓库）。
