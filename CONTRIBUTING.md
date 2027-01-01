# 贡献指南

感谢愿意改进 OPD2515 iPadOS 27 移植、文档或工具。本项目是**非官方社区实验**，所有贡献都应遵守设备所有权、软件许可、隐私与安全边界。

> 先读：[README](README.md) · [文档索引](docs/README.md) · [硬性约束](AGENT_README.md#3-硬性约束必须遵守) · [安全与隐私](SECURITY.md)

## 可以贡献什么

| 类型 | 适合内容 | 入口 |
|---|---|---|
| 实机验证 | 复测唤醒/索引、App Store 下载/更新、重启稳定性、应用兼容 | [Issue 模板](.github/ISSUE_TEMPLATE/bug_report.yml) 或 [应用兼容模板](.github/ISSUE_TEMPLATE/app_compat.yml) |
| 兼容性定位 | 新应用/新版本在黑屏、无声、崩溃、图形栈方面的复现与日志 | 应用兼容 Issue；先查 [known-issues](docs/known-issues.md) |
| 文档修正 | 命令错误、过时状态、缺失的占位符/前置条件、阅读路径改进 | Pull Request 或 documentation Issue |
| 工具与测试 | 离线检查、回归测试、链接/隐私检查、发布校验 | Pull Request；附失败用例 |
| 源码补丁 | 可复现的内核/板级修复 | Pull Request + 主机测试 + 实机证据（如适用） |

**不接收**：绕过官方校验/DRM、分发 Apple 源码或 IPSW/OS 镜像、分发设备专属运行层或 p16/p17 镜像、泄露账号/设备身份/token、来源不明的闭源二进制或解锁工具。

## 提交前必须遵守

1. **设备所有权与授权**：只在自己的设备上操作；写入 p17/p16 前确认所有者授权、电力与备份条件满足。
2. **不公开秘密**：账号、邮箱、密码、验证码、Cookie、DSID、ECID、序列号、`store_guid` 具体值、token、运行层 addon/trustcache、p16/p17 镜像与备份、完整串口日志、登录截图永不进入 Issue、PR、Release 或聊天。
3. **日志最小化**：只摘录与现象相关的脱敏片段；保留时间线、状态码、应用 ID/版本、构建号与哈希。不要粘贴整份日志或 `.ips` 中的设备标识段。
4. **不夸大结论**：区分“主机测试通过”“编译/标记校验”“实机验证”“推断”“待确认”。没有证据的部分请写进“待确认”。
5. **保留上游许可与署名**：补丁保留原驱动/上游许可头与来源；新引入代码必须兼容 [LICENSE](LICENSE) 与 [UPSTREAM.md](UPSTREAM.md)。
6. **不提交产物**：本版不发布带有本机路径或设备信息的内核；PR 不提交 `.img`、`.bin`、`.dylib`、`.ipa`、`.dmg`、`.aea`、`.token` 等二进制或镜像。

## 本地开发与检查

需要 Python 3.10+；运行唤醒回调编译检查还需要 Git 与支持 C++17 的编译器。以下命令在仓库根目录执行，无需平板、系统镜像或管理员权限：

```sh
# 1. 主机单元测试（含文档链接/版本同步检查）
python3 -B -m unittest discover -s tests -v

# 2. 文档相对链接、锚点、代码围栏与敏感信息模式
python3 tools/check_docs.py

# 3. 可选：从固定上游拉取源码并在临时目录编译唤醒回调
python3 tools/check_wake.py --fetch
```

在**发布包**内额外可运行：

```sh
python3 tools/verify_release.py
```

`verify_release.py` 只校验已解压成品包，不写入设备；`check_wake.py --fetch` 需要访问 GitHub 读取固定版本公开文件。

## 证据标准

提交修复或验证结果时，请分别写清楚：

| 层级 | 应包含 | 不能替代 |
|---|---|---|
| 主机单元测试 | 命令、用例数、通过结果、失败用例 | 不能证明实机行为 |
| 构建/标记校验 | 构建号、补丁数、SHA-256、关键标记计数、编译日志摘要 | 不能证明已启动 |
| 实机验证 | 设备型号、iPadOS 构建、内核构建号、启动槽、操作步骤、时间线、可观测日志/状态码 | 不能由主机测试推断 |
| 推断/根因 | 证据链、竞争解释、已排除项、待确认项 | 不能写成既成事实 |

应用兼容问题请说明：应用名/版本/build、Bundle ID、来源、是否崩溃报告、系统解码/图形能力探测、应用自研播放器/运行时证据、设备是否锁屏、是否取得失败瞬间日志。

## Pull Request 流程

1. 开一个小而聚焦的分支，避免混入无关改动。
2. 修改文档时同步检查：`README.md`、`docs/README.md`、相关历史文档顶部注记、`CHANGELOG.md`、版本号（如适用于新版本）。
3. 运行上面的测试与检查；在 PR 描述中写明命令与结果。
4. 若改动安装/写入/回滚步骤，附上风险、门禁、回滚路径与证据边界。
5. 使用 [PR 模板](.github/PULL_REQUEST_TEMPLATE.md) 的检查清单；涉及敏感信息时先读 [SECURITY.md](SECURITY.md)。
6. 维护者会复核证据与许可；没有实机证据的改动可以合并为“主机侧/工具/文档”改动，但不得因此宣称实机修复。

## 文档风格

- 先结论、后证据；开头给出适用版本/日期/设备状态。
- 历史记录不静默改写：新变化在顶部加“后续状态”注记，并更新当前文档与 [CHANGELOG](CHANGELOG.md)。
- 命令必须可复制执行；占位符（`<WORK>`、`<release>`、`<flasher>` 等）在附近定义。
- 高风险写盘步骤必须写清前置门禁、校验和回滚。
- 中文为主；面向 Agent/维护者的关键说明同步英文摘要或使用清晰英文术语。

## 发布流程（维护者）

1. 更新版本号：`tools/verify_release.py`（`EXPECTED_VERSION`/`EXPECTED_TAG`）、`README.md`、`AGENT_README.md`、`INSTALL_FROM_ZERO.md`、`CHANGELOG.md`。
2. 跑 `python3 -B -m unittest discover -s tests -v` 与 `python3 tools/check_docs.py`。
3. 提交并推送 `main`；确认 `Host regression` CI 通过。
4. 用维护者工作区的 `build_release.py` 构建发布包；该脚本打包仓库公开文件 + `reference/unixnu.toml`，生成 `manifest.json`/`SHA256SUMS`，并在包内复跑 `verify_release.py`、单元测试与文档检查。
5. 打 tag（`vX.Y.Z`）并推送；发布 GitHub Release，上传 tarball、独立安装工具 ZIP、`README.md`、`AGENT_README.md`、`INSTALL_FROM_ZERO.md`、`manifest.json`、`SHA256SUMS` 及其 `.sha256` 文件。
6. 从 GitHub 重新下载资产复验，检查 Latest 与 CI；给上一版 Release 说明加“最新版见 vX.Y.Z”提示。
7. 更新仓库描述、主页链接与 topics；只有内核/运行层实际变化时才更新内核哈希与设备状态。

发布前核对 `manifest.json` 与安装工具 `release.json` 的 `license` 均为 `LicenseRef-OPD2515-NC-1.0`，不要沿用历史清单里的 BSD 标识。完整包保留 `LICENSE`、`LICENSES/BSD-2-Clause-Patent.md` 和 `UPSTREAM.md`。独立安装 ZIP 中的 `references/license.md` 与根许可全文保持一致。旧版归档保持原样。

## 许可

对外引用项目名称、文档和实测记录时，请阅读[免责声明与非商业引用声明](docs/disclaimer.md)。参与贡献不代表获得以项目名义推广商品或服务的授权。

提交你自己的原创代码、补丁或文档，即表示你有权并同意按[本项目非商业许可 1.0](LICENSE)提供这些贡献。第三方不得将授权内容用于商业目的。你保留自己贡献的著作权。

引入或修改他人材料时，请在 PR 中注明来源、版本、适用许可和改动范围，保留原有版权声明及许可文本。请勿把非商业条款附加到上游部分，或提交无法同时满足各项分发条件的组合。参阅[来源与许可范围](UPSTREAM.md#许可范围)和 [XNU 补丁说明](patches/xnu/README.md#来源与许可)。
