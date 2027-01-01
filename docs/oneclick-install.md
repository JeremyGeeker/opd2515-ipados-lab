# 本机安装与升级工具 · v0.1.6.3 · r1

Windows 可使用主分支的[私有云构建流程](cloud-build.md)，无需自备 Mac，仍待实机验收。下文介绍在 Mac 上运行的安装工具。安装器部署 v0.1.6.2 的机内基线。要复测抖音，请另按[nt04 临时构建说明](release-0.1.6.3.md)操作。

仅限 OPD2515、iPadOS 27.0.1（24A446）。先阅读[实机边界](release-0.1.6.2.md)、[安装指南](../INSTALL_FROM_ZERO.md)和[安全要求](../SECURITY.md)。

## 交付物

[下载发布包](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.6.3)。在同一页面选择带 `-r1` 的构建包或独立安装工具。构建包带有 `skills/opd2515-ipados27-install/`。独立工具 ZIP 中的 `release.json` 固定构建包的下载地址、大小和 SHA-256。GitHub 自动生成的源码快照缺少发行清单。

v0.1.6.2 在保留 172 项 XNU 基线和微信启动修复的同时，合入三份音频补丁、一份 GLES 补丁和两条自动全屏规则。参考设备的最终配置有 23 条规则，包含原有 19 条、微信 2 条、显示 2 条。内核和设备配套组件须在本机生成。

## 使用方式（交给 Agent）

先按[下载与校验](../README.md#下载与校验)核对附件。从解压后的构建包根目录运行以下只读检查。

```sh
python3 -B tools/verify_release.py
python3 -B skills/opd2515-ipados27-install/scripts/opd2515_oneclick_install.py doctor --device
```

请依据 [SKILL.md](../skills/opd2515-ipados27-install/SKILL.md) 选择已有安装升级或首次安装。已有设备先核对本机备份、回退入口和当前分区。使用新的构建目录，避免复用旧版本产物。准备阶段不要传入写入确认参数。升级前核对所选设备和全部六个文件。两个版本即使同为 r1，也请使用不同的 `--work` 与 `--state-dir`，保留原备份。

## 菜单和升级

第二层显示 **`iPad OS - v0.1.6.2`**，内部标识仍为 `ipados-next`，3 秒后默认启动。ColorOS 保留在第一层。可在 Mac 上安装 mtools 后，离线检查已有的完整启动分区备份。此命令不需要平板，不会写入设备或创建安装任务。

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
   - 新增 `patches/0004`；`apply_lab_patches.py` 幂等应用；`build` 从 `payload.img` 提取 ADT 并用 `strings` 断言两条规则存在；缺失则中止。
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

校验器会核对版本、文件清单、补丁及摘要，拒绝混入内核镜像或设备专用文件。主机测试和实机案例分别见[本机复核](fullscreen-candidate.md#本机复核)及[实机报告](release-0.1.6.2.md)。

## 相关文档

[维护指南](../AGENT_README.md) · [安装指南](../INSTALL_FROM_ZERO.md) · [更新日志](../CHANGELOG.md)
