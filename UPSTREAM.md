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

## 其他直接参考

- [上游音频修复 PR #116](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/pull/116) 为 [ADSP 与 WPSS 协调增量](patches/audio-ram/01-adsp-wpss.patch)提供参考，相关代码保留上游许可。Frame9 的窗口对照实验和 DSH 的 GLES 排查支撑了本次适配。

- [Apple XNU](https://github.com/apple-oss-distributions/xnu/blob/ac9718fb1af618d5ce8678d0dc6e8a58f252216f/osfmk/kern/thread_call.c) 提供本次核对延时回调参数顺序的实现。感谢 [UniXNU](https://github.com/UniXNU/UniXNU) 与 [DarwinBoot](https://github.com/UniXNU/DarwinBoot) 社区的启动和内核工作。
- 蓝牙适配参考 [Huarch 的文档 PR #4](https://github.com/aigogogo123/opd2515-ipados27-flasher/pull/4)。[板级 BlueTool.c](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/blob/a37fbc5ac46bce28b51e70884ec14977ab74fd40/board/opd2515/tools/BlueTool.c) 标明其来源为 [UniXNU/QcaBluetooth](https://github.com/UniXNU/QcaBluetooth)。
- 当前构建沿用[板级 EFI 文件](https://github.com/GuangYiDing/OPPO-Pad-Mini-macOS-Release/tree/a37fbc5ac46bce28b51e70884ec14977ab74fd40/releases/efi)，相关贡献还包括 [TianoCore EDK2](https://github.com/tianocore/edk2) 和 UniXNURamDiskDxe。
- 双系统启动方案参考 [GuangYiDing/gbl_root_canoe](https://github.com/GuangYiDing/gbl_root_canoe) 和 [SuperTurtleDev/gbl_root_canoe](https://github.com/SuperTurtleDev/gbl_root_canoe)。本仓库不分发引导程序。
- [Max1ne-Caulfield/opd2515-ipados27](https://github.com/Max1ne-Caulfield/opd2515-ipados27) 是同机型的另一条移植路线，列作对照阅读，未计入上述六项构建依赖。

## 许可范围

[免责声明与非商业引用声明](docs/disclaimer.md)说明项目方对商业引用和冒名宣传的要求，不改变本仓库及上游材料的许可条款。

本仓库的原创工具、文档和显示补丁采用 [BSD-2-Clause-Patent](LICENSE)。补丁保留原驱动的许可和署名。上游[源码补丁说明](https://github.com/aigogogo123/opd2515-ipados27-flasher/blob/f87ae55a6fc3d476d13d2828f30e204149156407/patches/build51_7/LICENSE.md)单独列出各组件的许可。刷机项目的脚本、技能和文档另有[仓库许可](https://github.com/aigogogo123/opd2515-ipados27-flasher/blob/f87ae55a6fc3d476d13d2828f30e204149156407/LICENSE)，这里只引用链接。

Apple、OPPO 和 Qualcomm 的系统、固件及其他专有文件均未收录。项目由社区独立维护，与厂商无隶属关系。
