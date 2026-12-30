# 微信 8.0.81 启动崩溃修复（4 KiB 页回调跳板）

> 日期：2026-12-30 晚 · 设备：OPPO Pad Mini（OPD2515，SM8845P）· iPadOS 27.0.1（24A446）  
> 状态：**已修复并实机验证**（v0.1.1 内核 + 新 ADT；issue [#4](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/4) 已关闭）  
> v0.1.5：修复不再只是文档——[一键安装 Agent Skill](oneclick-install.md) 通过 [`patches/0004-wechat-8.0.81-text-fixups.patch`](../patches/0004-wechat-8.0.81-text-fixups.patch) 在每次构建自动应用到 iPadOS profile 的 `payload.text_fixups`（19→21 条），并从 `payload.img` 提取 ADT 断言两条规则存在，缺失即失败。维护者设备组合不变（v0.1.1 内核 + 219eddb 运行层 + 微信修复 ADT），**v0.1.5 未写入设备**。
> 适用应用：微信 8.0.81（8.0.81.35，`com.tencent.xin`，主程序 Mach-O UUID `4594C25C-3EB2-3723-BC39-BDE00C472847`）
> 2026-12-31：登录后崩溃（[issue #14](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/14)）的根因也已定位，修复候选通过隔离 RAM 内核和一次受控登录验证；**尚未纳入正式内核与发布**，见下文“登录后崩溃（#14）”。

## 结论

微信 8.0.81 启动闪退由 **16 KiB 回调跳板（trampoline）模板与 4 KiB 页内核不匹配** 引起。  
OPD2515 iPadOS 27 内核的 `vm_page_size` 为 4096，而微信模板按 16 KiB 页布局计算数据页地址；在
`-[UINavigationController initWithRootViewController:]` 触发微信回调时访问到未映射地址，产生
`EXC_BAD_ACCESS / SIGSEGV`。

修复方式是给内核的 `text_fixups` 增加两条 WeChat 规则，不修改微信 IPA、不改内核二进制、不改运行层：

```toml
# board.toml（[os_overrides."ipados-27.0.1-24A446".payload].text_fixups；与现有条目同表）
"WeChat,16484000,cc2300d18c1140d1fe030daa8d0140f9,cc2300d18c0540d1fe030daa8d0140f9",
"WeChat,16484010,ebff9f926b3140918c010b8a,8c7fff101f2003d51f2003d5",
```

修复后维护者设备上微信启动到登录页并保持运行；串口确认两条 fixup 已应用。机主确认微信修复成功。

> 公开 Release **不包含** ADT（设备树包含设备专属 `unique-chip-id`）。**v0.1.5 起推荐直接使用[一键安装 Agent Skill](oneclick-install.md)**：`0004` 会自动把上面两条写入你自己的 `board.toml`（iPadOS profile 的 `payload.text_fixups`），并在 `build` 阶段断言 ADT 含两条规则；缺失时在写设备前失败。手工加入两条并重建 payload/ADT 的路径仍保留，详见[复现步骤](#复现步骤)。

## v0.1.5：自动应用与校验（推荐）

- **补丁**：[`patches/0004-wechat-8.0.81-text-fixups.patch`](../patches/0004-wechat-8.0.81-text-fixups.patch) 只修改 `board/opd2515/board.toml` 中 iPadOS profile 的 `payload.text_fixups`，把规则数从 19 条增加到 21 条，并在旁边保留 4 KiB 布局的说明注释；不改顶层数组、内核或运行层。
- **应用**：skill 的 `patches` 阶段调用 [`scripts/apply_lab_patches.py`](../skills/opd2515-ipados27-install/scripts/apply_lab_patches.py) 幂等应用 `0001`、`0002`、XNU `0056`–`0061`、`KeyStoreProbe` 与 `0004`；若规则已存在则不重复添加，遇到半应用或重复规则会拒绝继续。
- **校验**：`build` 阶段先 `./unixnu kernel`（172 补丁）与 `./unixnu payload`，再从 `payload.img` 提取 ADT，检查其与 `payload.json` 一致，并用 `strings` 断言 `WeChat,16484000…` 与 `WeChat,16484010…` 两条规则存在；**任一条缺失即构建失败，不会进入 `package`/`install`，也不会写设备**。
- **Next 包**：v0.1.5 的 `esp-update` 为 **6 文件**（内核、ADT、从本次 `payload.img` 提取的 `kernel-next.macho.vroot`、addon、trustcache、`unixnu.toml`），`atomic_upgrade_p17.py --slot next` 冷读 **6/6**；v0.1.4 手工写入时的 5 文件/5/5 记录保留为历史。
- **边界**：skill 整体尚未在第二台干净设备 + 新 IPSW 上完成端到端硬件验证；本页的两条规则、ADT 校验与实机启动结果来自已完成的 v0.1.4 验证。BL 解锁与 p16 创建仍人工；详见 [oneclick-install.md](oneclick-install.md) 与 [known-issues · issue #7](known-issues.md#外部设备安装问题issue-7v015-已修复)。

## 崩溃现场

- 本地 9 份 `WeChat-2026-12-30-*.ips`（跨四次开机）均为同一故障指令与同一 trampoline 槽位：
  - 主线程 `EXC_BAD_ACCESS / SIGSEGV / KERN_INVALID_ADDRESS`；
  - frame 0 为匿名 RWX 动态代码，PC `0x121bb500c`，FAR/x12 `0x121bb10b8`，x17 `0x121bb50b8`；
  - frame 1 `-[UINavigationController initWithRootViewController:]+152`，frame 2 WeChat `+0x158ed240`；
  - 崩溃线程 `x1` 指向 WeChat `+0x1916eabf` 的 `wc_pushViewController:animated:`。
- 故障指令为 `ldr x13, [x12]`（公共头 `+0xc`）。`x17` 是动态代码槽位 `+0xb8`，`x12 = x30 - 8 - 0x4000`
  本应落在 per-slot 数据页，却落在了 `0x3000` 空洞后的未映射页边界之前。
- 与社区 8.0.80.34 的记录同类：模板硬编码 **16 KiB slot 距离（0x4000）与 16 KiB header mask**；
  真实分配器遵循 `vm_page_size`，在 4 KiB 页上把数据页与代码页放在相邻 4 KiB。

## 8.0.81 的定位

- 16 KiB 模板位于 WeChat 主程序文件偏移 **`0x16484000`**（`__TEXT`），与社区 8.0.80.34 模板
  **逐字节一致**：40 字节公共头 + 2043 个 8 字节槽（每槽 `mov x13,x30; bl 公共头`），总计 `0x4000`。
  8.0.81 不再使用 8.0.80 的 `0x160b0000`；表基址后移 `0x3d4000`。
- 4 KiB 布局下实际分配器暴露 507 个槽（模板第一个 4 KiB 页），数据页位于代码页 `-0x1000`。
- 两条 fixup 修改公共头：
  1. `+0x16484000`：`sub x12,x12,#4,lsl #12` → `sub x12,x12,#1,lsl #12`，把 slot 距离改为 `0x1000`；
  2. `+0x16484010`：把 16 KiB mask 的三条指令
     （`mov x11,#-0x10000; add x11,x11,#0xc,lsl #12; and x12,x12,x11`）
     替换为 `adr x12,#-0x1010; nop; nop`，使 `x12` 指向数据页基址，再由既有 `ldr x12,[x12]; br x12`
     跳转到回调目标。
- 这两条与 [NSR-XINE/UniXNU-uke](https://github.com/NSR-XINE/UniXNU-uke/blob/84197ad85a0c9a952d012ae9fafd451cd2c437e1/docs/zh/devices/uke-nsr-xine.md)
  为 8.0.80.34 记录的 `text_fixups` 字节相同，仅文件偏移按 8.0.81 重新定位；`old` 字节在 8.0.81
  模板中各只出现一次，内核按 vnode 名 `WeChat` 匹配。

## 验证

### 主机侧

- 8.0.81 模板与社区模板逐字节一致（`0x4000` 字节）；两条 `old` 字节精确唯一匹配。
- 独立 Unicorn 4 KiB 布局模拟：修复后 4 个对齐相位 × 507 个槽 = **2028/2028** 例全部跳转到目标，
  并保持 x30、其余通用寄存器、栈与返回地址；原模板 4 个相位全部失败。
- 修复后的头反汇编为：`sub x12,x30,#8; sub x12,x12,#1,lsl #12; mov x30,x13; ldr x13,[x12];
  adr x12,#-0x1010; nop; nop; ldr x12,[x12]; br x12; nop`。
- ADT 重建对比：与未加微信条目的基线重建相比，仅 `/chosen/text-fixups`（19→21 条）与
  `/chosen/random-seed`（构建时刷新）变化；内核、运行层、vroot、Data seed 均未改变。

### 实机

- 维护者设备（v0.1.4）：`p17 Next` 写入 5 文件升级包（仅 ADT 变化），5/5 冷读通过、`IDENTITY.BIN` 未动。v0.1.5 的 skill 改用 6 文件包（含本次 payload 提取的 vroot）并做 6/6 冷读；**v0.1.5 未写入维护者设备**。
- 启动 NEXT 后，`[opd-id] build_id=a37fbc5a-wakeindex02`，Data 正常挂载；设备树
  `/chosen/text-fixups` 为 1222 字节（与含 21 条规则的 ADT 一致）。
- 启动微信 8.0.81 后串口出现：
  - `text-fixup: WeChat+0x16484000 (16 bytes) applied`
  - `text-fixup: WeChat+0x16484010 (12 bytes) applied`
- 微信进程存活并进入登录页（先显示“请在手机上轻触确认登录”，随后显示“用手机微信扫码登录”），
  AGX 日志出现 WeChat 的 Metal 命令提交；未产生新的微信崩溃报告。

### 第二阶段：Flutter Metal Impeller / MTLB 2.2

WeChat 8.0.81 主程序内嵌 3 个 MTLB 2.2 金属库（`0x18378690` / `0x183b5b70` / `0x183b8c00`，共 62 个函数），
省略了 2.3+ 的 extended-header tag list。社区 8.0.80.34 在跳板修复后曾在此处触发
`FlutterDarwinContextMetalImpeller.mm:41`。

本机运行层 **219eddb** 已包含
`0100-air-optional-mtlb-extended-header.patch`（在 AdrenoMetal `bridge/patches/`、构建脚本补丁清单和
translator 缓存中均核对；缓存 `mtlb.rs` = 修复后 blob `212c73c5…`）。主机对照：仅撤掉 0100 时三个库
3/3 报 `Container(BadTag)`，恢复后 62/62 个函数可枚举、解码并核对 ABI，124 条 metadata 记录与 62 个
bitcode SHA-256 全部通过。**运行层未改动，实机未出现 Impeller 崩溃。**

## 复现步骤

> **v0.1.5 推荐路径**：直接使用[一键安装 Agent Skill](oneclick-install.md)，无需手工执行本节；skill 会自动应用 `0004` 并在 `build` 阶段校验 ADT 中两条 WeChat 规则。以下手工步骤保留用于复核、自定义构建或无法使用 skill 的场景。

1. 在本地 `board.toml` 的 `os_overrides."ipados-27.0.1-24A446".payload.text_fixups` 中加入上面两条。
   注意：顶层 `/payload` 数组被 profiles 的 iPadOS overrides 整表替换，**不要只加到顶层数组**。
2. 用本机原有 Data seed、运行层与 `unique-chip-id` 重新生成 payload/ADT（不重编内核二进制）：

   ```sh
   cd "<WORK>/work/UniXNU"
   python3 ./unixnu payload --gpu-addon ... --owner-trust-cache ... --data-ramdisk ...
   ```

   实际参数按你的构建记录填写；构建输出 `payload/payload.img` 与 `payload/payload.json`。
   记录新的 `adt_sha256`。
3. 从 `payload/payload.img` 取出 `EFI/UniXNU/Payloads/kernel.macho.adt`，替换 p17 Next 更新包中的
   `kernel-next.macho.adt`，重算 `SHA256SUMS.txt`；`kernel-next.macho` 与运行层文件保持原样。
   v0.1.5 的 Next 包为 6 文件，还需从本次 `payload.img` 提取 `kernel-next.macho.vroot` 一并写入（跨机/重编后不得复用旧 vroot）；v0.1.4 的 5 文件包是历史记录。
4. 先 `atomic_upgrade_p17.py --upgrade-dir ... --slot next --dry-run`；在 ColorOS root ADB 下先备份
   p17，再 `--slot next` 冷读写入，确认 `IDENTITY.BIN` 未动、6/6 冷读通过（v0.1.4 的 5 文件写入为 5/5）。
5. 启动 NEXT，串口确认两条 `text-fixup: WeChat+0x16484000/0x16484010` 日志，打开微信确认进入登录页。
   回滚路径：恢复写入前的 p17 备份，或 Boot Menu 选 `STABLE - iPadOS 27`。

> 不要把他人的 ADT 或整盘 p17 直接套用到你的设备：ADT 写入 `unique-chip-id` 等平台身份，整盘 p17 还包含
> 设备专属 `IDENTITY.BIN` 与数据卷。公开 Release 只提供本说明与规则；ADT 与运行层必须本地生成。

## 登录后崩溃（#14，2026-12-31）

> 状态：**根因已定位，修复候选已通过隔离 RAM 内核与一次受控登录实测；正式内核集成和发布待完成**。v0.1.6 及此前发布不包含此修复。

### 与 #4 的区别

[issue #14](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/14) 报告：应用两条 `WeChat` `text_fixups` 后可正常启动到扫码页；扫码登录进入主界面后约 30 秒内，`MB.AdBrandSer` 线程触发 `EXC_CRASH / SIGABRT`（`[MBRELEASE_ASSERT]`），重启后复现。崩溃栈的 WeChat 偏移为 `+0x15e74964 / +0x15e57e18 / +0x15e5aea8`。这是登录后 MagicBrush 渲染栈的独立问题，不是 #4 的登录前 16 KiB trampoline 崩溃。

### 根因

对微信 8.0.81（UUID `4594C25C-3EB2-3723-BC39-BDE00C472847`）的静态反汇编与 OPD2515 运行时探针相互印证：

1. `MB.AdBrandSer` 线程执行 MagicBrush `RenderThread::OnStart`（`render_thread.cc`），在初始化 `OpenGLContextManager`（`opengl_context_manager.cc`）时请求创建 OpenGL ES 3 的 `EAGLContext`。
2. OPD2515 的 GPU publisher（`Opd2515AgxAccelerator.cpp` 的 `agx_personality_add()`）只发布 `MetalPluginName`/`MetalPluginClassName`，**没有发布** `IOGLESBundleName`、`IOGLESMetalBundleName`、`IOGLESDefaultUseMetal`。
3. 因此 `EAGLContext` 创建返回 nil；`OpenGLContextManager` 触发 `root_ctx_ != nullptr` 的 release assert（输出 `[MBRELEASE_ASSERT] failed. [%s] `），随后调用 `_abort`，即报告中的 `SIGABRT`。
4. 修复前在 OPD2515 上只读执行 `IOServiceMatching("IOAcceleratorES")` 可见 `MetalPluginName=NativeAdrenoMetal`，但三个 `IOGLES*` 属性均缺失；独立探针中 ES1/ES2/ES3 的 `EAGLContext` 全部返回 nil。

这与社区同型先例一致：UniXNU-uke 在 Xiaomi Pad 7 / iPadOS 27.0.1 上记录了同一 `MB.AdBrandSer` 断言（[GPU-GLES-DISCOVERY-20261130.md](https://github.com/NSR-XINE/UniXNU-uke/blob/84197ad85a0c9a952d012ae9fafd451cd2c437e1/docs/GPU-GLES-DISCOVERY-20261130.md)）；vphone-cli 在 iOS 27.0.1 guest 上记录了 `[MBRELEASE_ASSERT] OpenGLContextManager: root_ctx_ != nullptr` 及全 nil 的 `EAGLContext`（[#793](https://github.com/Lakr233/vphone-cli/issues/793)、[PR #798](https://github.com/Lakr233/vphone-cli/pull/798)）；hackios-redmi-k90 记录了补齐 `IOGLES*` 后 context 恢复、完整 GLES 还需第二层 GLD/AIR 与渲染状态支持（[G40 RCA](https://github.com/iola1999/hackios-redmi-k90-annibale/blob/fe9f47e97f734c2eae177bec8ed3fe06c44d31fd/docs/analysis/2026-12-14-rca-g40-opengles-registry.md)）。

### 修复候选与实测

候选改动是在 `Opd2515AgxAccelerator.cpp` 的 personality 中新增：

- `IOGLESBundleName = AppleMetalGLRenderer`（字符串）
- `IOGLESMetalBundleName = AppleMetalGLRenderer`（字符串）
- `IOGLESDefaultUseMetal = true`（布尔）

保留原有 `MetalPluginName=NativeAdrenoMetal`/`MetalPluginClassName=NativeAdrenoMetalDevice`；不修改微信 IPA。在隔离基线源码中应用该改动，构建临时内核 `gles01`，经机主进入 GBL 后以 `fastboot boot` 一次性引导（**未写 p17/Next、未刷写、未改持久配置**）：

- `IOAcceleratorES` 属性从 13 项变为 16 项，三个 `IOGLES*` 键存在且类型正确。
- ES1、ES2、ES3 `EAGLContext` 全部创建成功（修复前均 nil）；`GL_VENDOR=Apple Inc.`，`GL_RENDERER=Adreno (TM) 829 (raytracing disabled)`，`GL_VERSION=OpenGL ES 1.1/2.0/3.0 Metal - 105`。
- 机主同意并亲自扫码一次完成受控登录：微信登录成功，主界面（“我”页）稳定停留约 2 分钟；微信 PID 未变化；无新增 `WeChat-*.ips`；串口与 OSLog 中无 `MBRELEASE_ASSERT`、`OpenGLContextManager`、`root_ctx_`、`context init failed` 或 `SIGABRT`。未保存或公开二维码、聊天与账号内容。

因此，#14 的直接崩溃链（EAGLContext 创建失败 → `root_ctx_ != nullptr` → abort）在补齐 GPU publisher 三键后未再出现；这是对根因的实机验证。

### 边界（勿外推）

- **修复尚未进入正式内核/发布**：上述结果来自隔离 RAM 测试内核；正式构建、发布、安装流程与回归仍待维护者完成。
- **完整 GLES 栈未验证**：测试探针中 ES2/ES3 最小 FBO 返回 `GL_FRAMEBUFFER_UNSUPPORTED`（`0x8CDD`），ES1 shader 编译失败；GLD shader/AIR、pipeline/encoder 状态等第二层问题本次未继续评估。微信主界面可用不代表小程序、视频、游戏等全部 GLES 功能可用。
- **覆盖范围有限**：未验证后台切回、冷启动、长时间使用、聊天/音视频通话/支付；未回归 Camera 等可能受新增 `IOGLES*` 键影响的 Metal 客户端。
- 微信 IPA 与 8.0.81 二进制本身未修改；本次没有保存原始崩溃报告、二维码或账号/聊天数据。

## 仍未覆盖

- 登录后的聊天、支付、音视频通话与长期稳定性未在公开记录中展开；#4 的结论限于“启动不再崩溃并到达登录页”。#14 的候选修复目前只验证到“登录成功并稳定停留主界面约 2 分钟”，完整功能与长期稳定性仍未验证（见上文“登录后崩溃（#14）”）。
- v0.1.5 的 skill 整体（含自动应用 `0004`、ADT 断言、6 文件 Next 包）尚未在第二台干净设备 + 新 IPSW 上完成端到端硬件验证；微信规则与 ADT 的实机证据来自维护者设备上的 v0.1.4 验证。BL 解锁与 p16 创建仍人工，详见 [oneclick-install.md](oneclick-install.md)。
- 抖音卡首帧（[#6](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/6)）、QQ 飞车下载“设备不兼容”、
  自带 Music 无法正常播放与微信修复相互独立，仍按各自 issue/文档跟踪。
