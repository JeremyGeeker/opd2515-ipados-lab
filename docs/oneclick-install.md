# 本机安装与升级工具 · v0.1.6.2

仅限 OPD2515、iPadOS 27.0.1（24A446）。先阅读[实机边界](release-0.1.6.2.md)、[安装指南](../INSTALL_FROM_ZERO.md)和[安全要求](../SECURITY.md)。

## 交付物

[下载发布包](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.6.2)。构建包带有 `skills/opd2515-ipados27-install/`。独立工具 ZIP 中的 `release.json` 固定构建包的下载地址、大小和 SHA-256。GitHub 自动生成的源码快照缺少发行清单。

v0.1.6.2 在保留 172 项 XNU 基线和微信启动修复的同时，合入三份音频补丁、一份 GLES 补丁和两条自动全屏规则。参考设备的最终配置有 23 条规则，包含原有 19 条、微信 2 条、显示 2 条。内核和设备配套组件须在本机生成。

## 使用方式（交给 Agent）

先按[下载与校验](../README.md#下载与校验)核对附件。从解压后的构建包根目录运行以下只读检查。

```sh
python3 -B tools/verify_release.py
python3 -B skills/opd2515-ipados27-install/scripts/opd2515_oneclick_install.py doctor --device
```

请依据 [SKILL.md](../skills/opd2515-ipados27-install/SKILL.md) 选择已有安装升级或首次安装。已有设备先核对本机备份、回退入口和当前分区。使用新的构建目录，避免复用旧版本产物。准备阶段不要传入写入确认参数。升级前核对所选设备和全部六个文件，保留 Stable。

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

Bootloader 解锁和分区准备依然需要人工完成。系统文件由使用者自行提供。初次引导需要现场确认。一次实机 RAM 启动不覆盖另一台全新设备从零安装，也不覆盖多轮重启。v0.1.6 的 [OPD 更新桥接](tablet-updater.md) 已搁置。

## 校验与发布

校验器会核对版本、文件清单、补丁及摘要，拒绝混入内核镜像或设备专用文件。主机测试和实机案例分别见[本机复核](fullscreen-candidate.md#本机复核)及[实机报告](release-0.1.6.2.md)。

## 相关文档

[维护指南](../AGENT_README.md) · [安装指南](../INSTALL_FROM_ZERO.md) · [更新日志](../CHANGELOG.md)
