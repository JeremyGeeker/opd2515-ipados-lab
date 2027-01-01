# 在 Mac 本地构建 0.1.6.3 的 A829 插件

在项目根目录运行以下命令。脚本只构建 iPadOS 27.0 arm64e 的独立插件，不连接设备。它按固定提交从本机 Git 仓库导出源码，所有补丁都在新目录内应用。

```sh
bash tools/nt04/driver/build.sh "$A829_REPO" "$MESA_REPO" "$UNIXNU_SCRIPTS" "$NEW_OUTPUT"
codesign --verify --strict "$NEW_OUTPUT/NMAdrenoMetal.bundle"
```

- `A829_REPO` 指向 [Weverses/NativeMetal-A829](https://github.com/Weverses/NativeMetal-A829/tree/9f2197324cabb64b8ae1f18028b92e6d210c0b8f) 的本地仓库，需有提交 `9f2197324cabb64b8ae1f18028b92e6d210c0b8f`。
- `MESA_REPO` 指向 [Mesa](https://gitlab.freedesktop.org/mesa/mesa) 的本地仓库，需有提交 `1b7dfc3d56f45fedf0c2c76cf12c6804b3c45e49`。使用 A829 的 `tools/a830-build-config` 核对源码树并应用该版本自带的三份补丁。
- `UNIXNU_SCRIPTS` 指向本项目上游 UniXNU 的 `scripts` 目录。脚本会核对 `rust-pac-rewrite.py` 的 SHA-256。
- `NEW_OUTPUT` 是尚不存在的目录，父目录应已创建。失败后换一个新目录重试。将生成的 `NMAdrenoMetal.bundle` 通过 `--aweme-bundle` 交给 r2 安装器，构建目录不要上传。

测试使用 Xcode 的 iPhoneOS 27.3 SDK、Rust 1.98.0（rustup、rust-src 和 rust-src 自带的 vendor 依赖）、LLVM 的 `llvm-objcopy`、Python 3.12、Meson 1.9.1、Ninja、Mako、PyYAML、packaging、Bison 和 Flex。请先将这些命令和 Mesa 所用 Python 环境加入 `PATH`。构建关闭 Cargo 联网，禁用 Meson 自动下载。两份 Git 仓库的对象须在本地齐全。

[前端补丁](ipados.patch)和[兼容声明](ios-bindings.h)沿用 nt04 的扁平 bundle、iOS Metal 设备发现和 IOKit 接口。插件记录设备创建阶段及每秒呈现调用汇总，不记录画面。该计数不能代表实际屏幕帧率。插件自带的 ad hoc 签名只供本地组装，构建脚本不会安装插件或修改启动配置。

上游 A829 仓库采用 BSD-2-Clause-Patent，Objective-C++ 前端和构建工具按文件保留 MIT 标注。iOS 适配参考 [FengCi0 的构建脚本](https://github.com/FengCi0/UniXNU-erhai-ipados/blob/a27484afacc99abfd338ef7c42e58e140b424337/scripts/build-native-metal-plugin.py)。Mesa、Rust 及各依赖沿用各自许可。本目录仅提供构建脚本、声明和差异。[本项目非商业许可](../../../LICENSE)只适用于有权单独授权的原创部分，保留上游代码、接口声明和补丁上下文的原有条款。

一轮本机复核使用相同工具链并对齐 Cargo 缓存路径，三个文件均与 nt04 实测插件逐字节相同，实测主文件 SHA-256 为 `c72287b03f13b9dccdb952fea29d5aac50920761e4a436dcabd6725f73ba2788`。另一次全新目录构建的代码段与实测版相同，链接器生成的跳转桩和签名有差异。Rust 还会嵌入部分源码路径，更换缓存目录也会改变摘要。跨机组装须以本地签名为准，勿照搬此摘要。
