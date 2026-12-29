# OPD2515 iPadOS Lab

[![主机回归测试](https://github.com/JeremyGeeker/opd2515-ipados-lab/actions/workflows/check.yml/badge.svg)](https://github.com/JeremyGeeker/opd2515-ipados-lab/actions/workflows/check.yml)

为 **OPPO Pad Mini** 的 iPadOS 社区移植维护增量补丁、主机回归测试和实机复现记录。当前验证范围为 OPD2515（SM8845P）、iPadOS 27.0.1（24A446）、Build #51.7。

本项目从 [aigogogo123 的 Build #51.7](https://github.com/aigogogo123/opd2515-ipados27-flasher) 出发，沿用 [GuangYiDing 的板级驱动](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release) 和 [UniXNU 构建链](https://github.com/GuangYiDing/UniXNU)。感谢各项目作者和测试者。

[上游项目与致谢](UPSTREAM.md) · [版本及校验值](upstreams.json) · [报告问题](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues)

## 当前进展

- **App Store 购买、下载与安装已打通（2026-12-30）**：AppleAuthStore Phase 2 修复了购买认证后的 `buyProduct` 重试 HTTP 500。默认 `guid` 模式下抖音可运行（视频渲染卡顿另计）、微信可安装（启动崩溃待查）、王者荣耀可安装，QQ 音乐可完整使用。详见[商店 Phase 2 实测](docs/store-phase2.md)。
- **剩余重点**：[界面流畅度（含视频渲染）与相机变焦](docs/known-issues.md)。前期商店排查记录保留在[当前问题与验收方法](docs/known-issues.md#商店连接与登录)和[商店移植评估](docs/store-port.md)。

## 实机问题

| 现象 | 当前进展 | 验证方法 |
|---|---|---|
| App Store 购买、下载与安装 | **已打通（2026-12-30）**：购买重试 200、下载与安装成功；应用启动/渲染兼容性另计 | [商店 Phase 2 实测](docs/store-phase2.md) |
| [#1 锁屏唤醒后 OLED 仍然黑屏](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/1) | 修正延时回调参数。实机三轮启动后均验证了唤醒，其中两轮全程拔线。长待机待测 | [唤醒记录](docs/display-wake.md) · [补丁 0001](patches/0001-display-wake.patch) |
| [#2 重启后主屏只剩设置](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/2) | 本机测试版 wakeroll02 在检查通过后备份并重建应用索引，三轮均能打开应用。旧索引为何失效仍待查 | [分层检查与日志工具](docs/app-index.md) |

## 在电脑上复现

需要 Python 3.10 以上、Git 和支持 C++17 的编译器。以下命令在本仓库根目录执行。无需平板、系统镜像或管理员权限。

```sh
python3 -B -m unittest discover -s tests -v
python3 tools/check_wake.py --fetch
```

第一条验证日志处理和诊断补丁生成器。第二条从 GitHub 读取两个固定版本的公开文件，核验摘要后在临时目录编译驱动回调。先看到原版的两项预期失败，再看到修复版五项通过，程序以状态码 0 退出。已有准备好的源码时可改用[离线测试](docs/display-wake.md#复现与测试)。

## 参与和发布范围

- 反馈请注明机型、构建号、启动方式、复现步骤和结果。日志只贴与现象有关的脱敏摘要，避免上传账户、序列号、设备身份文件或完整串口记录。
- 提交补丁时请附上可复现的失败用例，并分开记录主机测试、编译和实机验收。主机测试通过只能说明对应的代码路径符合预期。
- 仓库仅收录源码差异、测试和诊断文档。没有可刷写系统、厂商固件、他人备份或设备专属构建产物。

[BSD-2-Clause-Patent](LICENSE) · [上游与许可范围](UPSTREAM.md#许可范围)
