# 重启后多数预装应用消失

[跟踪问题 #2](https://github.com/JeremyGeeker/opd2515-ipados-lab/issues/2) · OPD2515 · iPadOS 27.0.1（24A446）· Build #51.7

## 已知现象

首次经 USB 临时引导时，桌面有多个应用。随后通过平板内置启动分区引导，主屏只看到「设置」，App 资源库可见日历、联系人、提醒事项和翻译，搜索找不到相机。

已在 Mac 上只读检查该版系统镜像。预装目录包含 52 个带 `Info.plist` 的应用包，含相机、Safari 和 App Store。其中有些是辅助组件，不能据此预期桌面出现 52 个图标。两次引导均带 `owner-staged-apps=1`。目前尚未查明应用在何处消失。

## 应该查哪一层

| 检查 | 能回答的问题 | 仍需确认 |
|---|---|---|
| 原始镜像的 `/private/var/staged_system_apps` | 应用包是否随系统提供 | 本次启动时能否读取 |
| `native_staged_apps_union` | 将预装目录叠加到 `/Applications` 后，设置和天气的信息文件是否可见 | 其他应用及其资源是否完整 |
| `native_ls_store_drop` | 启动时是否跳过现有的索引缓存清理 | LaunchServices 最终是否注册应用 |
| 主屏、资源库、系统搜索 | 用户能看到哪些入口 | 能否实际打开，重启后是否保留 |

板级补丁 `0041` 描述预装应用目录的挂载，`0047` 包含应用索引的处理逻辑。两者均出自 [Build #51.7](../UPSTREAM.md)。先找出差异发生在哪一层，再决定是否需要重建索引。不要用清除数据卷来试探原因。

## 只读日志分析

使用 Python 3.10 或更高版本。工具只读本机日志或标准输入，只输出状态摘要，不连接设备，不上传日志。

```sh
python3 tools/check_apps.py /path/to/one-boot.log
printf '%s\n' '[opd-apps] union_stage=5 union_status=0 ls_status=-2' | python3 tools/check_apps.py
```

第二条是合成示例，尚无对应的实机读数。建议每次只传入一次启动的日志。工具以最后一条完整记录为准，遇到可识别的内核重启会丢弃先前的结果。

- 老版本可能只有 `[ls-store] dropped …`。这条日志能说明缓存处理数量，无法据此推断应用挂载结果。
- `union_stage=5` 且 `union_status=0` 表明检查时设置和天气两个信息文件都可见。
- `ls_status=-2` 表示检测到已有重建标记并跳过清理。这个状态无法证明旧索引有效或损坏。
- 没有标记、标记不完整或数值越界时请保留「未知」结论。不要把缺少日志解释为应用挂载失败。

## 可选诊断补丁

原版不输出 `[opd-apps]`。已有本地构建环境的开发者可以在准备完 Build #51.7 的 XNU 源码后，针对自己的副本生成一个仅增加日志的差异文件。生成器会核对 `bsd/kern/kern_exec.c` 的摘要。以下命令只生成和检查差异，不会改源码、启动设备或清理缓存。

```sh
tree=/path/to/tree/.cache/xnu-work
tmp="$(mktemp -d)"
python3 tools/make_app_probe.py "$tree" > "$tmp/app-probe.patch" &&
  git -C "$tree" apply --check "$tmp/app-probe.patch"
```

诊断点位于 Data 卷准备成功之后，输出三个整数。请将生成的差异和含上游代码的构建产物留在本机。上游重新准备 XNU 源码时可能覆盖临时修改，验证时要确认使用的内核确实包含标记。

## 验收

用相同的数据卷、内核和启动参数比较两次普通启动，记录上面的三个值。若挂载检查通过而相机仍不可见，下一步检查应用注册与索引。若能从搜索启动应用而主屏仍很空，另查主屏布局。连续两次重启后都能搜索、打开相机且个人设置保留，才能判定该场景恢复。
