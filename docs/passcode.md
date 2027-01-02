# OPD2515 密码设置入口

2027-01-02，OPD2515，iPadOS 27.0.1（24A446），基于 v0.1.6.3-r3 的独立构建。**实机已验证「设置 → 密码 → Turn Passcode On」可弹出新密码输入页。** 没有在平板上输入密码，实机保存、锁屏解锁和重启解锁仍待验证。这里使用软件密钥包，设备没有 Apple Secure Enclave，无法提供原装 iPad 的硬件密钥和文件保护。

## 现象与验证

| 构建 | 实机操作和观察 |
|---|---|
| 仅接入 AppleKeyStore 的对照构建 | 设置页入口为蓝色，点三次均无弹窗。临时诊断显示每次点击都有一次设备状态查询（选择器 17），返回成功。「屏幕使用时间」允许修改密码。 |
| `a37fbc5a-r3acm` 临时启动 | AppleCredentialManager 和 AppleKeyStore 均注册成功，点击一次即出现「Enter your new passcode」、四个空位和数字键盘。 |
| 同一内核从 NEXT 启动 | 从 ColorOS 重启后选择 iPadOS 27，核对 `build_id` 和启动来源。重复上述操作，点 × 后设置页按钮区域与点击前逐字节一致。系统报告 `fault_mask=0x0`、`smmu_err=0`。 |

iPadOS 可以将输入保存在凭据上下文中，把临时引用交给密钥包。两份补丁一起接入上下文解析、密码校验和锁定状态通知。无效引用会被拒绝，防止临时引用被保存成密码。该对照覆盖整组改动，无法单独判定设置进程内部哪一步阻止了弹窗。

## 源码复核

本改动独立于 r3 的一键安装流程，未改变默认构建。使用 macOS、Clang、Git 和 Python 3.11 或更新版本。从 Lab 根目录运行。需先设置下列绝对路径。各源码的版本和许可见[来源与致谢](../UPSTREAM.md#密码设置入口)。

- `WORK` 指向[安装指南](../INSTALL_FROM_ZERO.md)第 5.4 节已应用板级补丁的独立工作区，含 Build 51.7、KeyStoreProbe 启动参数和 ag01。
- `AKS` 指向 [AppleKeyStoreState](https://github.com/UniXNU/AppleKeyStoreState/tree/25b0619fcd700be9e3d0289c7a6b7404a6f69df5) 在 `25b0619fcd700be9e3d0289c7a6b7404a6f69df5` 的干净工作树。保留板级工程原有的模块版本，编译时用 `--local-module` 指定这份副本。
- `AMETHYST` 指向含下列固定提交的 [UniXNU-amethyst](https://github.com/IOS4Amethyst/UniXNU-amethyst) Git 仓库。只导出其中六个凭据服务源文件。

```bash
(
  set -euo pipefail
  LAB="$PWD"
  ACM="$WORK/board/opd2515/package/acm"
  REV=b3e156b112565f45cebd78af8533a817a2862b55
  mkdir "$ACM"
  git -C "$AMETHYST" archive "$REV:package/acm" | tar -xf - -C "$ACM"

  git -C "$WORK" apply --check --whitespace=error "$LAB/patches/passcode/board.patch"
  git -C "$AKS" apply --check --whitespace=error "$LAB/patches/passcode/AppleKeyStoreState.patch"
  git -C "$WORK" apply --whitespace=error "$LAB/patches/passcode/board.patch"
  git -C "$AKS" apply --whitespace=error "$LAB/patches/passcode/AppleKeyStoreState.patch"

  (cd "$AKS" && python3 -B test_closed_boundary.py && python3 -B test_keybag_crypto.py)
  python3 -B tests/check_passcode.py "$AKS" "$WORK/board/opd2515"
)
```

主机测试把板级存储映射到独立临时文件，使用合成输入调用两个真实的用户客户端。覆盖挂载前等待、八路并发首开、无效凭据、两种输入方式、锁定、跨进程重新加载、错误密码拒绝、正确密码解锁和状态通知。测试刻意放宽临时文件的权限来检查拒绝访问和原文件保留，出现一次 `keybag read error` 符合预期。测试不会连接设备。

## 内核重建与边界

使用同一工作区已有的 24A446 本机输入，替换第 5.4 节中的两条构建命令。

```bash
(
  set -eu
  cd "$WORK/work/UniXNU"
  export OPD_BUILD_ID=a37fbc5a-r3acm
  ./unixnu kernel --local-module "AppleKeyStoreState=$AKS"
  ./unixnu payload --local-module "AppleKeyStoreState=$AKS"
)
```

本页命令到构建为止。实测时使用同机已验证的 r3 设备树、根卷策略、运行层和信任缓存。通过 ColorOS 备份 p17 后只更新 NEXT，冷读核对 6 个文件，再回读整个分区核对 16 个文件。对照前一次安装，只有 NEXT 内核的内容变化。未更改 STABLE、设备身份、分区表或数据卷布局。

写入、备份和回退沿用[安装指南](../INSTALL_FROM_ZERO.md)第 7 节。请勿直接写入单独的内核或复用他人构建产物。回退验证只覆盖未设置密码的设备。已设密码时旧驱动的兼容性尚未实测。
