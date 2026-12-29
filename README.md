# OPD2515 iPadOS Lab

[![主机回归测试](https://github.com/JeremyGeeker/opd2515-ipados-lab/actions/workflows/check.yml/badge.svg)](https://github.com/JeremyGeeker/opd2515-ipados-lab/actions/workflows/check.yml)
[![最新发布](https://img.shields.io/github/v/release/JeremyGeeker/opd2515-ipados-lab?label=release)](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases)
[![License](https://img.shields.io/badge/license-BSD--2--Clause--Patent-blue)](LICENSE)
![设备](https://img.shields.io/badge/device-OPD2515%20%7C%20iPadOS%2027.0.1%20(24A446)-1f6feb)
[![App Store](https://img.shields.io/badge/App%20Store-working-brightgreen)](docs/store-phase2.md)
[![Honor of Kings](https://img.shields.io/badge/Honor%20of%20Kings-120%20FPS-brightgreen)](docs/store-phase2.md)
[![Agent guide](https://img.shields.io/badge/agent-guide%201.0-blue)](AGENT_README.md)

**OPPO Pad Mini（OPD2515，SM8845P）iPadOS 27 社区移植的增量补丁、主机回归测试与实机记录。**

> **2026-12-30 里程碑：原生 App Store 登录、购买、下载、安装链路打通；王者荣耀实测 120 FPS 流畅运行；Phase 2 运行层已写入 p17 Next 槽并完成持久启动验证（`boot=esp`）。同日发布 [v0.1.0](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.0)：面向其他 Agent 的文档 + 已验证内核 + 补丁 + 离线校验工具。**
> 详细根因、配置与实测记录见 [商店 Phase 2 实测](docs/store-phase2.md)、[p17 持久化记录](docs/p17-persist.md) 和 [最新发布 v0.1.0](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.0)。

## 下载与 Agent 执行包（v0.1.0）

**[v0.1.0 Release](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.0)** · **[Agent / 维护者执行指南](AGENT_README.md)** · **[内核说明与披露](AGENT_README.md#3-硬性约束必须遵守)**

发布附件提供可直接交给其他 Agent 执行的成品包 `opd2515-ipados-lab-0.1.0.tar.gz`，以及独立内核和校验文件：

- `kernel/kernel-next.macho` — 171 补丁 AppleAuthStore 内核（构建号 `a37fbc5a-8c066d76`，97,271,808 B，SHA-256 `07d7eb0910f7959481413886c90d96cd692faa454976556c362996fd25d8b9a5`）
- `AGENT_README.md`（包内为 `README.md`）与 `docs/` — 状态表、硬性约束、Step 0–7 写入/验收流程、回滚、已知边界与脱敏证据
- `patches/` 与 `patches/xnu/` — 项目补丁和 5 个 AppleAuthStore XNU 增量补丁
- `tools/verify_release.py`、`manifest.json`、`SHA256SUMS` — 离线校验包完整性与内核构建标记
- `reference/unixnu.toml` — 已验证的启动菜单参考；`UPSTREAM.md`、`upstreams.json`、`LICENSE` — 来源与许可

解压后先运行：

```sh
python3 tools/verify_release.py
```

> [!WARNING]
> **内核不能单独刷入。** 完整的 Next 槽还需要匹配的 AppleAuthStore 运行层 addon 与 owner trust；它们包含设备专属 `opd-debugd` token，**未包含在本发布中**。没有匹配运行层时只做离线校验与阅读，不要写入 p17。发布包同样不包含 p17 镜像/备份、设备身份文件、账号数据或完整串口日志。

## 实机状态

| 能力 | 状态 | 证据 / 说明 |
|---|---|---|
| App Store 登录、购买、下载、安装 | ✅ 已实测 | Apple ID 登录与双重认证、免费应用获取/下载/安装；默认 `guid` 模式；[Phase 2 实测](docs/store-phase2.md) |
| p17 Next 槽持久启动 | ✅ 已验证 | `boot=esp`、内核 `a37fbc5a-8c066d76`；重启后登录会话与已安装应用保留；[p17 持久化记录](docs/p17-persist.md) |
| 王者荣耀 `com.tencent.smoba` | ✅ 120 FPS | 安装成功；机主实测 120 帧流畅运行；进程运行中，无 smoba 崩溃报告 |
| QQ 音乐 `com.tencent.QQMusic` | ✅ 完整可用 | 购买 → 下载 → 安装 → 打开/播放正常（MacAppStore 明文 IPA 路径，`guid,dt,ua` 模式） |
| 抖音 `com.ss.iphone.ugc.Aweme` | ✅ 可运行 | 安装成功、可启动运行；声音正常，视频画面卡顿（视频渲染路径，非商店链路） |
| 微信 `com.tencent.xin` | ⚠️ 安装成功 / 启动崩溃 | 购买、下载、安装及 `WeChat.sinf` 成功；启动在 UIKit 初始化阶段崩溃，另行定位 |
| 锁屏唤醒 OLED | ✅ 已修复 | [唤醒记录](docs/display-wake.md) · [补丁 0001](patches/0001-display-wake.patch) |
| 重启后主屏应用索引 | ✅ 测试版已修复 | 三轮实测可打开应用；旧索引失效原因继续追踪，[分层检查](docs/app-index.md) |
| 相机数码变焦 | ⏳ 待实现 | [当前问题与验收方法](docs/known-issues.md#相机与变焦) |

> 上述应用均为正常授权的免费应用；账号、密码、验证码、令牌、设备身份与完整串口日志不会写入仓库。  
> 2026-12-30 已将 Phase 2 运行层写入 p17 Next 槽并持久启动验证：登录会话与已安装应用保留；Stable 保持原版回退。重启后新下载/安装与长期多轮重启稳定性待补测。

## 为什么能打通 App Store

原生商店的首次购买请求会返回 200 并进入认证；修复前，认证成功后的重试 `buyProduct` 返回 **HTTP 500**，导致安装协调器被取消、界面退回“获取”。根因是：

- `+[AMSDevice deviceGUID]` / `+[AMSDevice uniqueDeviceId]` / `-[SSDevice uniqueDeviceIdentifier]` 返回 40 位设备 GUID；
- kbsync、FairPlay 登记与购买会话使用 `unixnu-anisetted` 的持久 12 位 `store_guid`；
- 两者不一致使认证后的购买重试失败。

修复把 AMS/SS 设备标识对齐到 `store_guid`。默认配置 `guid` 只做 GUID 对齐，保留原生 iOS UA 与 FairPlay `dt`；因此 iOS-only 应用也能正常购买、下载和安装。

```mermaid
flowchart LR
  A["App Store 登录 / 购买"] --> B["appstored / accountsd"]
  B --> C["AMSDevice / SSDevice GUID 钩子"]
  C -->|"12-hex store_guid"| D["unixnu-anisetted"]
  D --> E["buyProduct HTTP 200"]
  E --> F["AppInstallDownloadTask"]
  F --> G["fpdec 解密 / 重签"]
  G --> H["installd 安装 + SINF"]
  H --> I["SpringBoard 启动"]
```

- 上游修复 PR：[UniXNU/AppleAuthStore #13](https://github.com/UniXNU/AppleAuthStore/pull/13)（`b96fad0`）
- 本机实测分支：[JeremyGeeker/AppleAuthStore `opd2515-phase2`](https://github.com/JeremyGeeker/AppleAuthStore/tree/opd2515-phase2)（`808f303`）
- 补丁副本：[patches/0003-apple-auth-store-guid-align.patch](patches/0003-apple-auth-store-guid-align.patch)

## 文档导航

| 文档 | 内容 |
|---|---|
| [Agent / 维护者执行指南](AGENT_README.md) | v0.1.0 成品包说明、校验值、硬性约束、Step 0–7 执行流程、回滚与交接清单 |
| [商店 Phase 2 实测](docs/store-phase2.md) | 根因、配置、应用实测结果、边界与遗留问题 |
| [p17 持久化记录](docs/p17-persist.md) | p17 Next 槽写入信息、全盘回读与持久启动验证 |
| [商店 Phase 2 脱敏证据](docs/store-phase2-evidence.md) | 可机读的脱敏状态记录 |
| [当前问题与验收方法](docs/known-issues.md) | P0/P1 问题、复现记录与证据边界 |
| [App Store 移植评估](docs/store-port.md) | 与小米 13、iDroid 等对照，以及历史排查 |
| [锁屏唤醒记录](docs/display-wake.md) | 显示唤醒修复与实机验证 |
| [应用索引诊断](docs/app-index.md) | 重启后主屏应用可见性检查 |
| [XNU 补丁 0056–0060](patches/xnu/README.md) | AppleAuthStore 注入/挂载、csops entitlements、vmm-hide、JetPackCache 沙箱补丁与哈希 |
| [上游来源与致谢](UPSTREAM.md) · [版本校验值](upstreams.json) | 构建基线、上游项目与许可 |

## 近期更新

- **2026-12-30** — 发布 **[v0.1.0](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/v0.1.0)**：新增 [Agent 执行指南](AGENT_README.md)，打包已验证内核、完整文档、XNU 增量补丁与离线校验工具 `tools/verify_release.py`；p17 持久启动与商店 Phase 2 结果纳入发布说明。旧发布 [store-p17-persist-2026-12-30](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/store-p17-persist-2026-12-30) 与 [store-phase2-2026-12-30](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/store-phase2-2026-12-30) 保留。
- **2026-12-30** — Phase 2 运行层写入 p17 Next 槽并完成持久启动验证：`boot=esp`、登录会话/应用保留、商店对齐生效；发布 [store-p17-persist-2026-12-30](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/store-p17-persist-2026-12-30)。
- **2026-12-30** — 原生 App Store 登录、购买、下载、安装打通；王者荣耀 **120 FPS** 流畅运行；QQ 音乐完整可用；发布 [store-phase2-2026-12-30](https://github.com/JeremyGeeker/opd2515-ipados-lab/releases/tag/store-phase2-2026-12-30)。
- **2026-12-30** — 新增商店离线服务检查工具、种子父目录补丁与主机回归测试。
- 此前 — 锁屏唤醒修复、重启后应用索引重建与诊断工具。

## 在电脑上复现

需要 Python 3.10 以上、Git 和支持 C++17 的编译器。以下命令在本仓库根目录执行，无需平板、系统镜像或管理员权限。

```sh
python3 -B -m unittest discover -s tests -v
python3 tools/check_wake.py --fetch
```

第一条运行主机回归测试（当前 20 项）；第二条从 GitHub 读取固定版本的公开文件，核验摘要后在临时目录编译驱动回调。商店服务离线检查见 [商店移植评估](docs/store-port.md#复现服务保留检查)。

## 仓库内容

- `docs/` — 实机记录、验收方法、脱敏证据与发布说明
- `patches/` — 增量补丁（显示唤醒、商店种子父目录、AppleAuthStore GUID 对齐）；`patches/xnu/` 收录 5 个 AppleAuthStore XNU 增量补丁与说明
- `tests/`、`tools/` — 主机回归测试、只读检查工具与发布包离线校验器 `verify_release.py`
- `AGENT_README.md` — 面向其他 Agent 与维护者的 v0.1.0 执行指南（发布包内作为 `README.md`）
- `UPSTREAM.md`、`upstreams.json` — 构建来源、提交号与许可

## 参与和发布范围

- 反馈请注明机型、构建号、启动方式、复现步骤和结果；日志只贴与现象有关的脱敏摘要，避免上传账号、密码、验证码、序列号、设备身份文件或完整串口记录。
- 提交补丁时请附上可复现的失败用例，并分开记录主机测试、编译和实机验收。主机测试通过只能说明对应代码路径符合预期。
- 仓库本体仅收录源码差异、测试、诊断文档与校验工具；Release 附件额外提供已验证内核二进制。发布范围不包含可刷写完整系统、运行层 addon/trust、p17 镜像或备份、厂商固件、他人备份、设备身份与 token。内核产物披露见 [Agent 执行指南](AGENT_README.md#3-硬性约束必须遵守)。

<details>
<summary><strong>English overview</strong></summary>

Community bring-up of iPadOS 27.0.1 (24A446) on the OPPO Pad Mini (OPD2515, SM8845P).

As of 2026-12-30, native App Store sign-in, purchase, download and installation are working; Honor of Kings runs at 120 FPS; QQ Music works end to end; Douyin runs (video rendering stutters); WeChat installs but crashes during UIKit startup. The store fix aligns `AMSDevice` / `SSDevice` GUIDs with the persistent 12-hex `store_guid` (upstream [UniXNU/AppleAuthStore #13](https://github.com/UniXNU/AppleAuthStore/pull/13)). The Phase 2 runtime has been written to the p17 Next slot and verified on a persistent `boot=esp` boot (login session and installed apps retained; Stable remains the original fallback).

Release **v0.1.0** packages the verified 171-patch kernel, documentation, source patches and an offline verifier (`tools/verify_release.py`) for other agents; see the [agent / maintainer guide](AGENT_README.md). The kernel is **not standalone**: the matching device-specific runtime addon and owner trust are intentionally excluded because they contain the `opd-debugd` token. No device images, credentials, tokens, p17 backups or complete serial logs are published. The kernel binary embeds local build-machine source paths (`/Users/...`); no token, account identifier or device identity was found in it.

</details>

[BSD-2-Clause-Patent](LICENSE) · [上游与许可范围](UPSTREAM.md#许可范围)
