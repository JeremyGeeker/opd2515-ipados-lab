# 本机安装与升级工具 · v0.1.6.3 · r3

Windows 用户请先看[个人云构建流程](cloud-build.md)，该流程仍待实机验收。Mac 安装器在 NEXT 阶段默认部署[抖音、加速度计和陀螺仪修复](release-0.1.6.3.md)。

仅限 OPD2515、iPadOS 27.0.1（24A446）。先阅读[实机边界](release-0.1.6.2.md)、[安装指南](../INSTALL_FROM_ZERO.md)和[安全要求](../SECURITY.md)。

r3 的原创安装工具适用[非商业许可](../LICENSE)，禁止用于收费代装。历史附件依发布时的条款使用。请阅读[免责声明与非商业引用声明](disclaimer.md)。第三方展示本工具的运行截图，不代表项目方授权其提供收费安装服务。

## 交付物

[下载发布包](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.6.3)。在同一页面选择带 `-r3` 的构建包或独立安装工具。构建包带有 `skills/opd2515-ipados27-install/`。独立工具 ZIP 中的 `release.json` 固定构建包的下载地址、大小和 SHA-256。GitHub 自动生成的源码快照缺少发行清单。

最终配置沿用 ag01 原有的 172 项 XNU 基线、四项板级驱动改动和 23 条规则。传感器补丁单独加入两个硬件节点。只有进程名为 `Aweme` 的程序选择 A829，其他应用沿用原驱动。

r3 源码包的 `LICENSE` 和独立工具的 `references/license.md` 提供相同的许可全文。`manifest.json` 与 `release.json` 的 `license` 应均为 `LicenseRef-OPD2515-NC-1.0`。使用 r3 处理新任务，请勿混入 r2 源码或状态。已完成 r2 安装的设备无需为此次更新重装。

## 准备抖音插件

在 `auth` 阶段，工具会准备固定提交的 [NativeMetal-A829 与 Mesa](../tools/nt04/driver/README.md)，使用本机 iPhoneOS SDK 和 Rust 1.98.0 构建。先核对该页所列依赖。首次构建需要联网获取 Git 对象，标识、运行层及备份保留在本机。有两种可选输入。

- 已有这两个源码仓库时，传入 `--a829-repo` 和 `--mesa-repo`，或设置 `A829_REPO` 和 `MESA_REPO`。目录必须包含对应提交。
- 已在本机构建过插件时，传入 `--aweme-bundle` 指向 `NMAdrenoMetal.bundle`，或设置 `AWEME_BUNDLE`。仍需校验签名、版本和文件。

安装器保留原清单全部文件和权限，核验新增的 3 个插件文件与配套清单，检查设备树中两个节点的 HID 用途。缺少任一项时停止。请勿混用旧版运行层、仅替换菜单或直接写入 nt04 镜像。

基准运行层有 96 项。含两个可选调试工具时为 98 项。安装器不增删调试工具，加入插件后分别为 99 或 101 项。101 项已在一台设备上核验，99 项仅完成离线组装校验。

## 使用方式（交给 Agent）

先按[下载与校验](../README.md#下载与校验)核对附件。从解压后的构建包根目录运行以下只读检查。

```sh
python3 -B tools/verify_release.py
python3 -B skills/opd2515-ipados27-install/scripts/opd2515_oneclick_install.py doctor --device
```

请依据 [SKILL.md](../skills/opd2515-ipados27-install/SKILL.md) 选择已有安装升级或首次安装。已有设备先核对本机备份、回退入口和当前分区。使用新的构建目录，避免复用旧版本产物。准备阶段不要传入写入确认参数。升级前核对所选设备和全部六个文件。跨版本或跨修订号时请使用不同的 `--work` 与 `--state-dir`，保留原备份。

## 菜单和升级

第二层显示 **`iPad OS - v0.1.6.3`**，内部标识仍为 `ipados-next`，3 秒后默认启动。ColorOS 保留在第一层。可在 Mac 上安装 mtools 后，离线检查已有的完整启动分区备份。此命令不需要平板，不会写入设备或创建安装任务。

```sh
python3 -B skills/opd2515-ipados27-install/scripts/opd2515_oneclick_install.py inspect-menu --image /path/to/p17.img
```

| 当前布局 | 识别结果 | 升级后的系统入口 |
|---|---|---|
| 11 个文件，只有 NEXT | `single`，Stable 文件数 0 | 仍然只显示一个版本 |
| 16 个文件，只有 NEXT 入口 | `single`，Stable 文件数 5 | 仍然只显示一个版本，5 个文件原样保留 |
| 16 个文件，标准双入口 | `dual` | 新标题和 STABLE，保留原回退入口 |
| 首装过渡菜单 | `baseline` | 需先完成 INIT（若有）及 STABLE 启动，原任务确认后切到单版本菜单，保留 5 个文件 |

离线 `package` 默认生成单版本模板。实际写入前先将完整 512 MiB 启动分区直接备份到本机，校验摘要并识别布局。双入口另建临时升级包并重做预检。发现自定义参数、悬空入口、部分缺失、额外文件或未知布局时，停止自动升级。工具不会删除或补回 Stable 组件。

升级只写 NEXT 五个文件和菜单。冷读校验后再回读整个分区，核对每个文件的摘要。单版本盘若没有 Stable 入口，回退需从第一层 Normal Boot 返回 ColorOS，用本机同一台设备的备份恢复。请先保存当前状态并核对分区和资料归属。

## 它解决的四类“下一位用户”问题

1. **微信 8.0.81 修复未进入安装流程（v0.1.4 遗留）**
   - 新增 `patches/0004`；`apply_lab_patches.py` 幂等应用；`build` 从 `payload.img` 提取 ADT 并逐项核对 23 条规则和两个运动节点；缺失则中止。
   - 该项针对登录前的启动阶段。登录后图形崩溃由本版新增的板级 GLES 修复处理。
2. **跨机 kernel/UUID/vroot 不匹配（#7 第 2 点）**
   - Skill 始终用本机随机 `unique_chip_id` 在本地重编内核；不再让用户取用发布预编译内核。
   - `esp-update` 固定包含从本次 payload 提取的 `kernel-next.macho.vroot`，与 kernel/ADT/addon/trust 一起做 6/6 冷读校验。
3. **全新 Data 上 0061 预检失败导致 SpringBoard 循环（#7 第 1 点）**
   - First-time 流程先构建/安装 **Build #51.7 基线** Stable/Next；首次启动菜单默认 `STABLE`、不默认 NEXT；写新 SHNGROOT 时另含一次性 `INIT` 条目，需手动选择一次（不设为默认，避免无人值守重启重复 `data-reset=1`）。
   - 首次启动完成前 skill 拒绝升级 Next；`verify` 会检测 `skipped precheck` / `ls_status=-3` 并提示先启动 Stable 一次。
   - 0061 自身仍保留 `ls-store-rebuilt-4` 标记前置；本版通过流程保证标记先产生，内核 0061 逻辑未改。
4. **干净 base addon 缺 launchd 缓存 / 跨工具链 CDHash（#7 第 3、4 点）**
   - `auth_runtime.py` 修正 `daemons` 目录创建顺序；检测 base addon 是否缺 `xpc/launchd.plist(.sig)`，缺则从本机解密 OS 镜像提取、4 KiB detached 签名并打包进临时 base addon。
   - 默认校验签名与 4096 页并记录 CDHash 差异（跨工具链可不同）；`--strict-cdhashes` 可选强制四个 AppleAuthStore 参考 CDHash；launchd 缓存 CDHash 随 base addon job 数变化（clean base 718 vs 维护者 719），只记录、不触发 strict 失败。

## 边界：哪些仍然不是“一键”

Bootloader 解锁和分区准备依然需要人工完成。系统文件由使用者自行提供。初次引导需要现场确认。同一台设备已通过两轮机内脱线功能测试和一次改名后启动。新工具的完整写入流程、第二台空白设备首装仍待实测。v0.1.6 的 [OPD 更新桥接](tablet-updater.md) 已搁置。

## 校验与发布

校验器会核对版本、文件清单、补丁及摘要，拒绝混入内核镜像或设备专用文件。[实测和回退](release-0.1.6.3.md)列出了机内验证范围。r3 的自动写入全流程尚未在另一台设备上复测。

## 相关文档

[维护指南](../AGENT_README.md) · [安装指南](../INSTALL_FROM_ZERO.md) · [更新日志](../CHANGELOG.md)
