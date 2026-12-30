# 一键安装 Agent Skill（v0.1.5）

> 适用版本：**v0.1.5**（2026-12-30）· 设备：OPPO Pad Mini（OPD2515 / OP6548L1）· 目标：iPadOS 27.0.1（24A446）

v0.1.5 把此前需要人工逐条执行的 0→1 构建/安装流程整理成可交给 Agent 执行的 skill：**`skills/opd2515-ipados27-install/`**。它从空宿主机工作区开始，自动完成上游 Build #51.7 工作区、项目增量补丁、微信 8.0.81 修复、内核/ADT/vroot、AppleAuthStore 4 KiB 运行层、Next 更新包与 p17 写入校验。

**最重要的变化：微信 8.0.81 修复不再只是文档步骤。** 每次构建都会自动应用并校验两条 `WeChat` `text_fixups`；ADT 里缺少任一条时，skill 会在写设备前直接失败。下一个按 skill 安装的用户不会因为忘记手工改 `board.toml` 而再次遇到微信启动闪退。

## 交付物

| 交付物 | 位置 | 说明 |
|---|---|---|
| Agent Skill | [`skills/opd2515-ipados27-install/SKILL.md`](../skills/opd2515-ipados27-install/SKILL.md) | 交给 Agent 的主入口：前置边界、阶段、安全门、验收、故障排查 |
| 一键引擎 | [`scripts/opd2515_oneclick_install.py`](../skills/opd2515-ipados27-install/scripts/opd2515_oneclick_install.py) | 可续跑的分阶段执行器（`doctor/run/status/verify/...`） |
| 补丁应用器 | [`scripts/apply_lab_patches.py`](../skills/opd2515-ipados27-install/scripts/apply_lab_patches.py) | 幂等应用 0001、0002、XNU 0056–0061、KeyStoreProbe、微信 0004 并校验规则位置 |
| 运行层构建辅助 | [`scripts/auth_runtime.py`](../skills/opd2515-ipados27-install/scripts/auth_runtime.py) | AppleAuthStore 4K 构建、FP 引擎拉取、clean base addon 的 launchd 缓存补齐、运行层合并 |
| 微信补丁 | [`patches/0004-wechat-8.0.81-text-fixups.patch`](../patches/0004-wechat-8.0.81-text-fixups.patch) | 只改 iPadOS profile 的 `payload.text_fixups`（19→21 条） |
| 独立 Skill 压缩包 | Release 资产 `opd2515-ipados27-install-skill-0.1.5.zip` | 可单独下载并直接交给 Agent；`release.json` 固定 release tarball URL 与 SHA-256 |
| 安全/排障参考 | [`references/safety-redlines.md`](../skills/opd2515-ipados27-install/references/safety-redlines.md)、[`references/troubleshooting.md`](../skills/opd2515-ipados27-install/references/troubleshooting.md)、[`references/first-time-p16.md`](../skills/opd2515-ipados27-install/references/first-time-p16.md) | 写盘红线、常见故障、BL/p16 边界 |

## 使用方式（交给 Agent）

```sh
# 在解压后的 release 包内（或把独立 skill zip 解压后）
python3 skills/opd2515-ipados27-install/scripts/opd2515_oneclick_install.py doctor --device
python3 skills/opd2515-ipados27-install/scripts/opd2515_oneclick_install.py run \
  --ipsw /path/to/iPadOS_27.0.1_24A446_Restore.ipsw \
  --confirm-write
```

- **不加 `--confirm-write` 时只做宿主侧构建与包校验，不写设备。**
- 已有 p17 的设备：一条 `run --confirm-write` 完成本地重建、备份 p17、原子升级 Next、全盘回读；Stable 不动。
- 全新设备（p16 已建好、尚无 p17）：加 `--allow-p16-write --confirm-write` 走首次流程；按提示用 `INIT`（如需）与 `STABLE` 完成首次启动，再运行 `run --first-boot-done --confirm-write` 完成 Next 最终升级。
- 状态、日志、备份在 `~/opd2515-oneclick/`，工作区默认 `~/opd2515-work`，可用 `--state-dir` / `--work` 覆盖。`status --json` 给出当前阶段与下一步；中断后可继续跑。

## 它解决的四类“下一位用户”问题

1. **微信 8.0.81 修复未进入安装流程（v0.1.4 遗留）**
   - 新增 `patches/0004`；`apply_lab_patches.py` 幂等应用；`build` 从 `payload.img` 提取 ADT 并用 `strings` 断言两条规则存在；缺失则中止。
   - 仍然不修改微信 IPA、不改内核二进制（微信修复在 ADT `text_fixups`）。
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

- **BL 解锁**与 **p16 `unixnu` 分区创建**（GPT 修改 + F2FS 在线缩容）仍按原项目与 [INSTALL_FROM_ZERO.md](../INSTALL_FROM_ZERO.md) §3.3 人工完成。它们不可逆且设备/固件相关，skill 不自动执行；p16 不存在时会在 `prepare` 明确停止，建好后续跑即可。详见 [`references/first-time-p16.md`](../skills/opd2515-ipados27-install/references/first-time-p16.md)。
- 用户必须自备官方 **iPadOS 27.0.1（24A446）IPSW**；Apple/OPPO/Qualcomm 二进制与设备身份信息不随发布包分发。
- 首次启动必须由人在场选择菜单（`INIT`/`STABLE`），并在回 ColorOS 后触发最终 Next 升级。
- 本版**尚未**在第二台干净设备 + 新 IPSW 上完成一次从零到桌面（含微信）的完整端到端硬件验证；底层构建命令来自已验证的 v0.1.1/v0.1.4 流程，WeChat fixup 与 ADT 已实机验证。首次真实运行应作为受控维护操作，保留 p17 备份与完整日志。验证边界见 [known-issues.md](known-issues.md)。

## 校验与发布

发布前仓库与发布包均执行：

```sh
python3 tools/verify_release.py
python3 -B -m unittest discover -s tests -v
python3 tools/check_docs.py
```

`verify_release.py` 会额外检查 v0.1.5 的 skill 文件、`patches/0004-wechat-8.0.81-text-fixups.patch`、`release.json` 版本与微信两条规则。发布资产包含：

- `README.md`、`AGENT_README.md`、`INSTALL_FROM_ZERO.md`
- `kernel-next.macho`、`kernel-next.macho.sha256`
- `manifest.json`、`SHA256SUMS`
- `opd2515-ipados-lab-0.1.5.tar.gz`、`opd2515-ipados-lab-0.1.5.tar.gz.sha256`
- `opd2515-ipados27-install-skill-0.1.5.zip`、`opd2515-ipados27-install-skill-0.1.5.zip.sha256`

公开包仍然**不包含** ADT、运行层 addon/trust、vroot、p17/p16 镜像或任何设备身份；这些由 skill 在本机生成并只留在本机。

## 相关文档

- [从 0 到 1 安装指南](../INSTALL_FROM_ZERO.md) — 每一步命令、边界与回滚。
- [Agent / 维护者执行指南](../AGENT_README.md) — 包内容、硬性约束、Step 0–7。
- [微信 8.0.81 修复记录](wechat-8.0.81.md) — 根因、两条 fixups 与实机证据。
- [已知问题](known-issues.md) — 当前限制与证据边界。
