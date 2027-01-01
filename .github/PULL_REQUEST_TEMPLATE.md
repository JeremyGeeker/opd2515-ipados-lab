## 改动摘要

<!-- 说明改了什么、为什么改，以及影响范围。 -->

## 改动类型

- [ ] 文档 / 阅读路径
- [ ] 工具 / 测试 / CI
- [ ] 源码补丁（需附实机证据）
- [ ] 发布 / 版本 / 打包
- [ ] 其他：

## 验证记录

请勾选实际执行过的检查，并写明结果；未执行的不要勾选。

- [ ] `python3 -B -m unittest discover -s tests -v`（主机测试）
- [ ] `python3 tools/check_docs.py`（链接、锚点、围栏、敏感模式、版本同步）
- [ ] `python3 tools/verify_release.py`（仅发布包内）
- [ ] `python3 tools/check_wake.py --fetch`（需要网络）
- [ ] 实机验证（请写设备型号、iPadOS 构建、内核 build_id、启动槽、操作步骤与脱敏日志）
- [ ] 未做实机验证；本次仅为文档/主机侧/工具改动

测试/验证输出摘要：

```text
（贴最小输出摘要）
```

## 证据边界与风险

- 哪些是实测、哪些是推断、哪些仍待确认？
- 是否涉及 p16/p17 写入、GPT、F2FS、运行层或回滚路径？如涉及，写清门禁与回滚。
- 是否改变内核/运行层哈希或设备状态？

## 文档与版本同步

- [ ] 已检查 `README.md`、`docs/README.md` 与相关历史文档顶部注记
- [ ] 如本次为发布变更：已同步 `CHANGELOG.md`、`tools/verify_release.py`、`README.md`、`AGENT_README.md`、`INSTALL_FROM_ZERO.md`
- [ ] 如新增/修改命令：占位符已定义，高风险写盘命令写清前置与回滚

## 隐私与合规

- [ ] 内容不含账号、邮箱、密码、验证码、Cookie、DSID、ECID、序列号、`store_guid` 具体值、token、运行层 addon/trust、p16/p17 镜像/备份、完整串口日志或未脱敏截图
- [ ] 不含 Apple 源码/IPSW/OS 镜像、厂商固件、他人备份或未授权 IPA
- [ ] 我有权按项目非商业许可提供自己的原创代码、补丁和文档
- [ ] 已注明引入的上游内容与来源，保留原有许可和署名，核对过 `LICENSE` 和 `UPSTREAM.md`
- [ ] 不包含绕过官方校验、DRM 或未授权访问的步骤

## 关联 Issue

<!-- Closes #... / Related to #... -->
