# 一键安装 Agent Skill 与平板更新桥接（v0.1.6）

> 适用版本：**v0.1.6**（2026-12-31）· 设备：OPPO Pad Mini（OPD2515 / OP6548L1）· 目标：iPadOS 27.0.1（24A446）

v0.1.5 把此前需要人工逐条执行的 0→1 构建/安装流程整理成可交给 Agent 执行的 skill：**`skills/opd2515-ipados27-install/`**。它从空宿主机工作区开始，自动完成上游 Build #51.7 工作区、项目增量补丁、微信 8.0.81 修复、内核/ADT/vroot、AppleAuthStore 4 KiB 运行层、Next 更新包与 p17 写入校验。

**最重要的变化：微信 8.0.81 修复不再只是文档步骤。** 每次构建都会自动应用并校验两条 `WeChat` `text_fixups`；ADT 里缺少任一条时，skill 会在写设备前直接失败。下一个按 skill 安装的用户不会因为忘记手工改 `board.toml` 而再次遇到微信启动闪退。

v0.1.6 在 skill 之上新增可选的**平板更新路径**：原生 iPadOS App **OPD 更新**（`OPDUpdate-0.1.6.ipa`）+ Mac 侧安全桥接 **`opd_bridge.py`**（[docs/tablet-updater.md](tablet-updater.md)）。它不改变上述 0→1 构建流程、内核二进制或 6 文件更新包格式；App 不写 p17、不接收更新包字节。主机测试 230 项与真机 `--no-apply` 演练（2026-12-31，未写盘/未重启）已通过；真实 ack → 重启 → 自动写盘整链**尚未实机验证**。

> [!WARNING]
> **OPD 更新已决定搁置（自下一版本起）**：v0.1.6 的 OPD 更新仍需要 Mac（构建**设备专属** 6 文件包 + Mac 桥接在 ColorOS 写 p17）；iPad App 只验签清单并请求重启，不写盘、不接收更新包字节。当前没有可单设备拉取的签名更新包，也没有 iPadOS 侧签名 OTA 写盘服务。下个版本不再发布或推荐 OPD 更新；v0.1.6 的 App、桥接与资产保留作历史（详见 [tablet-updater.md](tablet-updater.md)）。NEXT 更新请继续使用本 skill 的一键构建/升级流程或 [INSTALL_FROM_ZERO.md](../INSTALL_FROM_ZERO.md)。

## 交付物

| 交付物 | 位置 | 说明 |
|---|---|---|
| Agent Skill | [`skills/opd2515-ipados27-install/SKILL.md`](../skills/opd2515-ipados27-install/SKILL.md) | 交给 Agent 的主入口：前置边界、阶段、安全门、验收、故障排查 |
| 一键引擎 | [`scripts/opd2515_oneclick_install.py`](../skills/opd2515-ipados27-install/scripts/opd2515_oneclick_install.py) | 可续跑的分阶段执行器（`doctor/run/status/verify/...`）；v0.1.6 新增仅桥接使用的 `--force-install` 重放开关（仍要求 `--confirm-write` 与全部安全门） |
| 补丁应用器 | [`scripts/apply_lab_patches.py`](../skills/opd2515-ipados27-install/scripts/apply_lab_patches.py) | 幂等应用 0001、0002、XNU 0056–0061、KeyStoreProbe、微信 0004 并校验规则位置 |
| 运行层构建辅助 | [`scripts/auth_runtime.py`](../skills/opd2515-ipados27-install/scripts/auth_runtime.py) | AppleAuthStore 4K 构建、FP 引擎拉取、clean base addon 的 launchd 缓存补齐、运行层合并 |
| **Mac 安全桥接**（v0.1.6） | [`scripts/opd_bridge.py`](../skills/opd2515-ipados27-install/scripts/opd_bridge.py) | 校验本地 6 文件 `esp-update`；仅提供签名清单/状态/确认三个 JSON 接口；收到 App 确认并检测 ColorOS ADB 后调用 one-click 引擎备份 p17、写 NEXT、6/6 冷读回读；支持 `--check`、`--no-apply`、`--allow-reapply` |
| **OPD 更新** iPadOS App（v0.1.6） | Release 资产 `OPDUpdate-0.1.6.ipa`（343,982 B；SHA-256 `1740a502…`；CDHash `fe0609a3…`）；包内 `dist/OPDUpdate-0.1.6.ipa`；源码 [`tools/ios/OPDUpdate/`](../tools/ios/OPDUpdate/) | bundle `org.unixnu.opdupdate`，显示名 OPD 更新，版本 0.1.6（build 1）；显示本机状态、拉取并验签清单（ECDSA P-256 + TOFU 指纹）、确认后通知 Mac 并调用 `opd-debugd` `/v1/power` 重启到 ColorOS；**不写 p17**、不嵌 token、不接收更新包字节 |
| 微信补丁 | [`patches/0004-wechat-8.0.81-text-fixups.patch`](../patches/0004-wechat-8.0.81-text-fixups.patch) | 只改 iPadOS profile 的 `payload.text_fixups`（19→21 条） |
| 平板更新文档（v0.1.6） | [docs/tablet-updater.md](tablet-updater.md) | 四步流程、安全模型、安装/使用/排障、AppSyncProbe 关系、为什么不做 iPad 内 OTA、验证表与边界 |
| 独立 Skill 压缩包 | Release 资产 `opd2515-ipados27-install-skill-0.1.6.zip` | 可单独下载并直接交给 Agent（v0.1.6 起含 `opd_bridge.py`）；`release.json` 固定 release tarball URL 与 SHA-256，并含 `tablet_updater` 元数据 |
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

## 安装完成后：用 OPD 更新 App 一键更新 NEXT（v0.1.6，可选）

> [!WARNING]
> **已搁置（自下一版本起）**：该路径仍需要 Mac 桥接与 ColorOS ADB 写盘，单设备无法完成；下个版本不再发布或推荐。以下 v0.1.6 内容仅作历史记录，请勿据此执行更新；NEXT 更新请使用上方 `run` / `install --mode next --confirm-write` 流程。

适用于**已有 p17、已完成首次启动**的设备。App 只负责“验签 + 确认 + 通知重启”；写盘仍由 Mac 上的同一套 one-click 引擎完成（`install --mode next --confirm-write --force-install`）。完整用法、界面说明与排障见 [docs/tablet-updater.md](tablet-updater.md)。

```sh
# 1) 只构建/校验 6 文件更新包，不写设备（注意：不要加 --confirm-write）
python3 skills/opd2515-ipados27-install/scripts/opd2515_oneclick_install.py run \
  --ipsw /path/to/iPadOS_27.0.1_24A446_Restore.ipsw

# 2) 只读预检：state、包哈希、P-256 密钥（不启动 HTTP、不写盘）
python3 skills/opd2515-ipados27-install/scripts/opd_bridge.py --check

# 3) 先演练：ack 返回 dry_run=true / reboot=false，不调用 ADB、不写盘、不重启
python3 skills/opd2515-ipados27-install/scripts/opd_bridge.py --no-apply

# 4) 真实模式（开始前请阅读边界；首次真实运行应由机主在场监督）
python3 skills/opd2515-ipados27-install/scripts/opd_bridge.py
```

1. 在 iPad 上安装 Release 资产 `OPDUpdate-0.1.6.ipa`（用现有 AppSync / `unixnu-appinst` 方式），打开 **OPD 更新** 并允许“本地网络”。
2. 把 Mac 桥接打印的 feed URL（含 token，请勿分享）粘贴到 App；点键盘工具栏的“完成”收起键盘，再点“保存并检查”。首次连接会触发“本地网络”权限，允许后需再次点“保存并检查”；随后核对 `XXXX-XXXX-XXXX-XXXX` 指纹并信任；App 验证签名后显示 release、build、目标 NEXT 槽与 6 文件清单。
3. 点“一键拉取并更新”并确认：App 先 POST `/ack`；只有 `ok=true`、`reboot=true`、`dry_run=false` 才调用 debugd `/v1/power` 重启到 ColorOS。Mac 等待 ADB 就绪并核对型号/root/电量后，自动备份 p17、原子写 NEXT、6/6 冷读与全盘回读。
4. 完成后长按 **音量上 + 电源** → `iPadOS 27` → `NEXT - iPadOS 27`；回到桌面打开 App 查看“已应用”与回读结果。回退按 [INSTALL_FROM_ZERO.md §7.4](../INSTALL_FROM_ZERO.md#74-回滚) 选 Stable 或写回备份。

**边界（必须与成功路径一起阅读）**：

- 桥接是**受信任家庭局域网 HTTP**（无 TLS）；URL token 与 ECDSA 签名不等于 TLS，不要暴露端口到公网，不要分享含 token 的 URL/截图，首次务必逐字核对指纹。
- 更新包（ADT/vroot/addon/trustcache/toml）**始终留在 Mac**，不通过局域网传输；App **从不写 p17**，只调用 `/v1/hwinfo` 与 `/v1/power`；`Stable` 不动。
- **真机 `--no-apply` 演练已通过（2026-12-31 维护者设备实测；未写盘、未重启）**；**真实 ack → 重启 → 自动写盘整链尚未实机验证**。本版已验证主机逻辑、签名、6 文件 demo 包 dry-run、`--check` 与签名 feed。首次真实运行按受控维护操作，保留 p17 备份与日志。
- 最后回到 iPadOS NEXT 必须**手动**在硬件启动菜单选择；App **不自更新**，也不替代 AppSyncProbe；首次 p16/p17 安装与 `INIT`/`STABLE` 首次启动不能由桥接完成。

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
- **平板更新（v0.1.6）仍不是全自动 OTA**：BL 解锁与 p16 创建仍人工；App 不能写 p17、不能自更新；真机 `--no-apply` 演练已通过（未写盘、未重启）；真实 ack → 重启 → 自动写盘整链与长期/异常恢复尚未实机验证；维护者设备未写入 p17（仅安装 App 做演练）。详见 [docs/tablet-updater.md](tablet-updater.md) 与 [known-issues.md](known-issues.md#平板更新与安全桥接v016)。

## 校验与发布

发布前仓库与发布包均执行：

```sh
python3 tools/verify_release.py
python3 -B -m unittest discover -s tests -v
python3 tools/check_docs.py
```

`verify_release.py` 会额外检查 v0.1.6 的 skill 文件（含 `scripts/opd_bridge.py`）、`patches/0004`、`release.json` 版本/微信两条规则/`tablet_updater` 元数据、`docs/tablet-updater.md`、IPA 资产与新增测试。**v0.1.6 共 13 项发布资产**：

- `README.md`、`AGENT_README.md`、`INSTALL_FROM_ZERO.md`
- `kernel-next.macho`、`kernel-next.macho.sha256`
- `manifest.json`、`SHA256SUMS`
- `opd2515-ipados-lab-0.1.6.tar.gz`、`opd2515-ipados-lab-0.1.6.tar.gz.sha256`
- `opd2515-ipados27-install-skill-0.1.6.zip`、`opd2515-ipados27-install-skill-0.1.6.zip.sha256`
- `OPDUpdate-0.1.6.ipa`（343,982 B；SHA-256 `1740a5024999c08c397edbf2bbacaa67689e74766d1a0ba7201b47b720ecb3ff`；CDHash `fe0609a3ce80af95a2d9fc7337b59ccb3e03668c`；包内路径 `dist/OPDUpdate-0.1.6.ipa`）、`OPDUpdate-0.1.6.ipa.sha256`

公开包仍然**不包含** ADT、运行层 addon/trust、vroot、p17/p16 镜像或任何设备身份；这些由 skill 在本机生成并只留在本机（桥接也不会通过 HTTP 提供它们）。IPA 是公开的 ad-hoc 签名 App，不含 token、私钥、ADT 或更新包字节。

## 相关文档

- [从 0 到 1 安装指南](../INSTALL_FROM_ZERO.md) — 每一步命令、边界与回滚。
- [Agent / 维护者执行指南](../AGENT_README.md) — 包内容、硬性约束、Step 0–7。
- [iPad 端 OPD 更新 App 与 Mac 安全桥接](tablet-updater.md) — v0.1.6 更新流程、安全模型、排障与验证边界。
- [微信 8.0.81 修复记录](wechat-8.0.81.md) — 根因、两条 fixups 与实机证据。
- [已知问题](known-issues.md) — 当前限制与证据边界（含[平板更新与安全桥接](known-issues.md#平板更新与安全桥接v016)）。
