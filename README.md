# OPD2515 iPadOS Lab

为 OPPO Pad Mini 的 iPadOS 社区移植维护小范围修复和可复现的测试。当前对象是 **OPD2515 · iPadOS 27.0.1（24A446）· Build #51.7**。

从 [aigogogo123 的移植补丁](https://github.com/aigogogo123/opd2515-ipados27-flasher) 出发，沿用 GuangYiDing 的板级驱动和 UniXNU 构建链。[项目来源与致谢](UPSTREAM.md) 列出各组件的用途、版本和许可，[版本清单](upstreams.json) 可用于逐项核对。

## 首批实机问题

| 现象 | 已确认 | 下一步 |
|---|---|---|
| 锁屏后短按电源，屏幕仍是黑的 | 系统继续运行，补发原亮度后可以进入桌面 | 验证驱动的延时亮度恢复 |
| 第二次启动时主屏只剩设置 | 首次启动有多个 App，重启后搜索不到相机 | 核对预装应用挂载和 LaunchServices 索引 |

仓库只提供源码差异、测试和诊断记录。没有可刷写的系统、固件、设备身份文件或个人备份。可在 Mac 或 Linux 上参与回归测试，无需连接平板。

## 参与

请在 [Issues](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues) 中注明机型、系统构建号、启动方式、复现步骤和结果。请勿上传完整串口日志、设备序列号、账号、密钥、分区备份或固件。

[BSD-2-Clause-Patent](LICENSE) · [上游与许可范围](UPSTREAM.md)
