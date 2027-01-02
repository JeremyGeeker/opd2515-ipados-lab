# 来源与致谢

本项目从 [aigogogo123/opd2515-ipados27-flasher](https://github.com/aigogogo123/opd2515-ipados27-flasher/tree/f87ae55a6fc3d476d13d2828f30e204149156407) 发布的 **Build #51.7**（`b51_7-39367ec1`）出发。感谢移植、驱动和测试工作。这里维护后续的小范围修复，各项验证结果仅对应文档列出的构建。

更广的参考项目、作者致谢与不重新分发声明见 [INSTALL_FROM_ZERO.md §12 参考项目与致谢](INSTALL_FROM_ZERO.md#12-参考项目与致谢)；版本与阅读路径见 [docs/README.md](docs/README.md)。

## 实际构建基线

下表链接指向应用 Build #51.7 补丁前的提交。我们对照了[上游清单](https://github.com/aigogogo123/opd2515-ipados27-flasher/blob/f87ae55a6fc3d476d13d2828f30e204149156407/patches/build51_7/manifest.json)和本地六个源码目录。[upstreams.json](upstreams.json) 记录完整提交号和各上游补丁的 SHA-256。

| 项目 | 提交 | 用途 | 上游清单标注的许可 |
|---|---|---|---|
| [GuangYiDing/OPPO-Pad-Mini-macOS-Release](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/tree/a37fbc5ac46bce28b51e70884ec14977ab74fd40) | `a37fbc5ac4` | 板级驱动、启动配置和 iPadOS 适配 | `BSD-2-Clause-Patent` |
| [GuangYiDing/UniXNU](https://github.com/GuangYiDing/UniXNU/tree/d04083801401a720873e8facd3d19a2195b94182) | `d040838014` | 构建流程、设备树与运行环境 | `BSD-2-Clause-Patent (patches/mesa/*: MIT)` |
| [GuangYiDing/AdrenoMetal](https://github.com/GuangYiDing/AdrenoMetal/tree/3259f3a09f7381f622c9a093380e07234a4061d7) | `3259f3a09f` | Adreno 图形适配 | `MIT` |
| [UniXNU/GopFramebuffer](https://github.com/UniXNU/GopFramebuffer/tree/2bb3503f0d6206a14011abe5104448e82700f19d) | `2bb3503f0d` | 显示缓冲、合成与帧同步 | `BSD-2-Clause-Patent` |
| [UniXNU/SoftwareAES](https://github.com/UniXNU/SoftwareAES/tree/e060206f9128b40569edf12b46991828fa4633d3) | `e060206f91` | 软件 AES 实现 | `BSD-2-Clause-Patent` |
| [GuangYiDing/XnuPrelink](https://github.com/GuangYiDing/XnuPrelink/tree/13de59f8d644a3748385f6f0757e0cb9cf4ba52f) | `13de59f8d6` | 内核预链接 | `BSD-2-Clause-Patent` |

## v0.1.6.3 可选抖音驱动

- [Weverses / NativeMetal-A829](https://github.com/Weverses/NativeMetal-A829/tree/9f2197324cabb64b8ae1f18028b92e6d210c0b8f) 提供 Adreno 829 的编译和执行路径。上游构建配置固定 Mesa 提交 `1b7dfc3d56f45fedf0c2c76cf12c6804b3c45e49`。
- [FengCi0 / UniXNU-erhai-ipados](https://github.com/FengCi0/UniXNU-erhai-ipados/blob/a27484afacc99abfd338ef7c42e58e140b424337/scripts/build-native-metal-plugin.py) 提供 iPhoneOS 前端适配与插件布局参考。
- 本项目提供 [iPadOS 插件构建差异](tools/nt04/driver/README.md)和 [OPD2515 的 机内验证记录](docs/release-0.1.6.3.md)。r2 通过本机源码构建选择性加载的插件。保留各上游许可与署名。

## 密码设置入口

[密码设置复核](docs/passcode.md)使用以下 BSD-2-Clause-Patent 材料。上游代码与移植修改保留原许可及署名。

- [AppleKeyStoreState 25b0619](https://github.com/UniXNU/AppleKeyStoreState/tree/25b0619fcd700be9e3d0289c7a6b7404a6f69df5) 提供软件密钥包、密码策略和主机测试。[组件补丁](patches/passcode/AppleKeyStoreState.patch)适配内核栈、静态链接、凭据处理与状态通知。
- [UniXNU-amethyst b3e156b](https://github.com/IOS4Amethyst/UniXNU-amethyst/tree/b3e156b112565f45cebd78af8533a817a2862b55) 提供凭据服务、密钥包改动和测试参考。[板级补丁](patches/passcode/board.patch)适配 OPD2515 的类注册、数据卷和构建流程，移除凭据调试输出。
- 凭据传输实现源自 [MinimalAppleACM 4869843](https://github.com/TongHuaQWQ/MinimalAppleACM/tree/4869843)。板级补丁附 UniXNU 和 MinimalAppleACM 版权声明及许可全文，传输代码直接取自上述固定版本。

## 其他直接参考

- [上游音频修复 PR #116](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/pull/116) 为 [ADSP 与 WPSS 协调增量](patches/audio-ram/01-adsp-wpss.patch)提供参考，相关代码保留上游许可。Frame9 的窗口对照实验和 DSH 的 GLES 排查支撑了本次适配。

- [Apple XNU](https://github.com/apple-oss-distributions/xnu/blob/ac9718fb1af618d5ce8678d0dc6e8a58f252216f/osfmk/kern/thread_call.c) 提供本次核对延时回调参数顺序的实现。感谢 [UniXNU](https://github.com/UniXNU/UniXNU) 与 [DarwinBoot](https://github.com/UniXNU/DarwinBoot) 社区的启动和内核工作。
- 蓝牙适配参考 [Huarch 的文档 PR #4](https://github.com/aigogogo123/opd2515-ipados27-flasher/pull/4)。[板级 BlueTool.c](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/blob/a37fbc5ac46bce28b51e70884ec14977ab74fd40/board/opd2515/tools/BlueTool.c) 标明其来源为 [UniXNU/QcaBluetooth](https://github.com/UniXNU/QcaBluetooth)。
- 当前构建沿用[板级 EFI 文件](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/tree/a37fbc5ac46bce28b51e70884ec14977ab74fd40/releases/efi)，相关贡献还包括 [TianoCore EDK2](https://github.com/tianocore/edk2) 和 UniXNURamDiskDxe。
- 双系统启动方案参考 [GuangYiDing/gbl_root_canoe](https://github.com/GuangYiDing/gbl_root_canoe) 和 [SuperTurtleDev/gbl_root_canoe](https://github.com/SuperTurtleDev/gbl_root_canoe)。本仓库不分发引导程序。
- [Max1ne-Caulfield/opd2515-ipados27](https://github.com/Max1ne-Caulfield/opd2515-ipados27) 是同机型的另一条移植路线，列作对照阅读，未计入上述六项构建依赖。

## 许可范围

本项目自有的原创代码、补丁和文档采用 [OPD2515 iPadOS Lab 非商业许可 1.0](LICENSE)（`LicenseRef-OPD2515-NC-1.0`）。任何第三方不得将这些内容用于商业目的。下表按内容来源划分范围，文件所在的目录和补丁中的 `+` 号本身不能证明归属。

| 材料 | 适用条款 |
|---|---|
| 本项目独立编写的工具、安装脚本、测试、工作流、更新应用和文档 | 本项目非商业许可。文档引用的第三方材料保留其原有权利，许可不扩展至客观事实或技术思路 |
| `patches/` 中的板级、驱动、显示和系统增量 | 仅本项目有权独立授权的原创部分适用非商业许可。上下文、移植片段及须按上游条款提供的修改保留原许可 |
| [音频补丁](patches/audio-ram/01-adsp-wpss.patch)和 [XNU 增量](patches/xnu/README.md#来源与许可) | 保留上游协议头中的 BSD 声明。来自 UniXNU-fuxi 的 0060 以及其他原有代码按各自来源处理 |
| [A829 适配](tools/nt04/driver/README.md)、SDK 接口声明和 [菜单模板](reference/) | A829、Mesa、系统接口及原菜单保留各自条款。本项目只许可独立编写且可单独授权的适配内容 |
| 外部刷机工具、驱动、依赖、固件和构建输入 | 遵循各自的许可证或使用条款。调用工具或生成组合产物不改变各组件的许可 |

分发混合成果前须同时满足各部分的许可。若上游要求衍生部分沿用原许可或禁止增加限制，应遵从该要求。若各项义务无法同时满足，请勿分发该组合。不得将本项目的非商业限制附加到上游原作上。

**历史版本**　[变更前的主线](https://github.com/JeremyGeeker/opd2515-ipados-lab/tree/9e5923be5e7b4273fc5037fecc24fc52e26f0478)及已经发布的 v0.1.6.3 r1、r2 仍按当时条款使用。[原 BSD-2-Clause-Patent 全文及四项署名](LICENSES/BSD-2-Clause-Patent.md)随仓库保留。[旧版 OPD 更新应用](https://github.com/JeremyGeeker/opd2515-ipados-lab/tree/9e5923be5e7b4273fc5037fecc24fc52e26f0478/tools/ios/OPDUpdate)中标明 MIT 的历史文件保留原授权。既有授权不自动覆盖此后仅按新许可提供的新增内容。

上游[源码补丁说明](https://github.com/aigogogo123/opd2515-ipados27-flasher/blob/f87ae55a6fc3d476d13d2828f30e204149156407/patches/build51_7/LICENSE.md)单独列出各组件的许可。刷机项目的脚本、技能和文档另有[仓库许可](https://github.com/aigogogo123/opd2515-ipados27-flasher/blob/f87ae55a6fc3d476d13d2828f30e204149156407/LICENSE)，这里只引用链接。

Apple、OPPO 和 Qualcomm 的系统、固件及其他专有文件均未收录。项目由社区独立维护，与厂商无隶属关系。
