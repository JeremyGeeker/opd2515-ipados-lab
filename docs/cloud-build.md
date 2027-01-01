# 在 Windows 上通过私有 GitHub Actions 构建 OPD2515

你可以在 Windows 上准备材料、接收构建结果和运行安装器。编译仍由 GitHub Actions 的 Apple Silicon Mac 执行，无需自备 Mac。平板只连接本地电脑，云端任务无法替你确认安装或写入分区。

**这是主分支的实验流程。** 仅面向 OPPO Pad Mini OPD2515 / OP6548L1 和 iPadOS 27.0.1（24A446）。安装目标为正式版 `0.1.6.3-r2`，菜单显示 `iPad OS - v0.1.6.3`。保留 ag01 的默认图形驱动，仅进程名为 `Aweme` 时选择 A829，设备树提供加速度计和陀螺仪节点。合成数据的主机测试不能证明云端完整编译、WSL2 USB 传输或另一台平板安装成功。

**请使用下文的 `main` 检出。** 云端按 `tools/cloud19/release.sha256` 核对固定的 r2 源码附件，解包后还要通过发行包校验。该摘要独立于压缩包，请勿用解包目录或旧版标签代替检出。旧的请求、交付、状态目录和 r2 不混用。正在执行旧版首装的设备应先按对应版本说明完成或恢复本次安装。

## 开始前

- 按[安装指南](../INSTALL_FROM_ZERO.md)确认 BL 已解锁、GBL 可用、ColorOS 已有 Root ADB，且已建好足够大的 p16 `unixnu`。本流程不代做这些前置操作。仅有 Windows 的全新原厂机不能直接从此处开始。电量至少 50%，先备份个人数据和原有引导，确认自己能恢复。
- 只用你本人的**独立私有仓库**，默认分支为 `main`，启用 Actions。禁止添加协作者，勿使用公开仓库、Fork、组织仓库或已有其他工作流的项目。仓库中能修改工作流的人可能读取运行时材料。先审阅本次提交中的工作流和构建脚本。
- 云端选择 `xcode-27` 和 Python 3.12。预检要求原生 arm64、Xcode 和两套 SDK 至少为 27，工作区和临时目录所在卷均须有至少 **55 GiB 可用**。工作流只在一次性 GitHub 托管虚拟机上释放闲置的 Android SDK 与模拟器空间，安装编译工具后复查。这个下限不保证托管机有足够空间完成构建。先确认账户的 Actions 配额、付费限制和可用的运行器，首次推送会触发普通 Linux 测试，预检也可能消耗额度。请查看 [GitHub Actions 用量及计费](https://docs.github.com/en/billing/concepts/product-billing/github-actions)。
- 本地把任务放在 WSL 的 Linux 主目录，避开 Git 工作树、同步盘和 `/mnt/c`。首装若需制作系统卷，在已有原版 IPSW 之外建议再留至少 40 GiB。保留交付、状态和备份目录到完成验收。

## 1. 准备 Ubuntu 和 USB

用管理员 PowerShell 安装 WSL2 的 Ubuntu 24.04 和 usbipd-win。若已安装，直接确认发行版的 VERSION 为 2。按提示重启 Windows 并完成 Ubuntu 首次初始化。

```powershell
wsl --install -d Ubuntu-24.04
winget install --exact --id dorssel.usbipd-win
wsl --list --verbose
```

打开 Ubuntu，以下 Bash 命令都在同一个 WSL 会话中执行。安装 Linux 版 ADB 和 GitHub CLI，直接使用 Linux 的 `adb`，以便它能读取 WSL 文件路径。

```bash
umask 077
sudo apt update
sudo apt install python3 git gh age adb mtools android-sdk-platform-tools-common
python3 --version
command -v adb age age-keygen gh mdir mcopy
gh auth login --hostname github.com --git-protocol https --web --scopes workflow
gh auth setup-git
gh auth status
```

使用 Python 3.12 和 age 1.1 或更新版本。已有 GitHub 登录但缺少 `workflow` 权限时，运行 `gh auth refresh -h github.com -s workflow`。请勿在终端输出或分享令牌。

只连接目标平板，保持 Ubuntu 运行。在 Windows 管理员 PowerShell 用 `usbipd list` 找到平板的 BUSID，首次共享时执行 `bind`。若已共享，跳过 `bind`。

```powershell
usbipd list
$TabletBus = Read-Host "输入平板的 BUSID"
usbipd bind --busid $TabletBus
usbipd attach --wsl --busid $TabletBus
```

回 Ubuntu 执行 `adb devices`，在平板上授权，确认恰好一台设备显示 `device`。关机、重启或重插后，先重查 BUSID，按实际状态重新连接 WSL，再检查 ADB。需要手动选设备时，`prepare` 和 `client` 都可加 `--serial`，序列号仅留在本机。

## 2. 从主分支创建个人私仓

在 Ubuntu 新目录中拉取源码。下面创建名为 `opd2515-personal` 的新私仓。若重名请换一个从未用过的名字。每条命令成功后再继续。

```bash
cd "$HOME"
git clone --branch main --single-branch https://github.com/JeremyGeeker/opd2515-ipados-lab.git opd2515-cloud
cd opd2515-cloud
git log -1 --oneline
git status --porcelain
python3 -B -c 'from tools.cloud19.common import release_digest; print(release_digest())'
REPO="$(gh api user --jq .login)/opd2515-personal"
gh repo create "$REPO" --private
git remote add personal "https://github.com/$REPO.git"
git push personal HEAD:main
gh repo view "$REPO" --json visibility,isFork,defaultBranchRef
```

确认输出为 `PRIVATE`、`isFork=false`、默认分支 `main`。若新仓的默认分支不同，推送后在仓库设置改为 `main`。确认 Actions 已启用。本地工作树须保持干净，提交必须和私仓 `main` 一致。从提交请求到接收完成，不要改动代码或更新分支。

可先单独运行环境预检。它检查托管 Mac、编译工具、Rust 1.98.0 自带的离线标准库依赖和 r2 源码包，并运行合成测试。它不使用平板材料，也不会编译可供安装的包。若预检失败，先查看日志中的 SDK、空间或工具错误。

```bash
gh workflow run cloud-check.yml --repo "$REPO" --ref main
gh run list --repo "$REPO" --workflow cloud-check.yml
```

## 3. 本地采集并确认是否上传

**只有接受下列传输与费用后才执行提交。** 请求包含本机的 7 份 GPU、Wi-Fi、视频和传感器材料，以及本次请求号、容量和安装方案。传感器材料可能含设备校准数据。脚本把 age 加密的请求上传到个人私仓的预发布附件，把本次输入私钥单独存入该仓库的 Actions Secret。运行器会解密输入并在构建时接触明文。请确认你有权在云端处理这些材料。

云端从 Apple 获取固定版本的 IPSW，从[固定提交](../tools/nt04/driver/README.md)获取 A829 与 Mesa 源码，编译专用插件并验证 NEXT 文件。不需要上传插件或源码。首装还会生成基线，缺少 SHNGROOT 时附带两份校验头。结果使用本次生成的公钥加密。

本机保留 `binding.json` 和结果私钥 `result.key`。请勿提交整个任务目录、设备备份、原始日志或系统镜像。丢失结果私钥将无法解密交付。

### 一条命令打包

账号、私仓、平板和工具准备好后，在源码根目录运行。命令会检查本地分区、只读采集、提交一次构建，等待对应的 Actions 运行，下载并校验交付包。它到此结束，不会安装或写入平板。需要先查看采集结果时，请直接使用下方分步方式。

```bash
JOB="$HOME/opd2515-job-01"
python3 -B -m tools.cloud19.request build --repo "$REPO" --job "$JOB" --accept-cloud
```

看到 `Verified` 后跳至第 4 节清理步骤。中断本地等待不会取消云端作业。若网络中断，先在 Actions 核对请求号，已启动的任务直接用第 4 节的 `receive` 接收，不要重复提交。

### 分步方式

每次构建选一个全新目录。请记住 `JOB` 和 `REPO`，更换终端后要回到源码根目录并恢复这两个变量。脚本会创建任务目录，勿提前建好。

```bash
JOB="$HOME/opd2515-job-01"
python3 -B -m tools.cloud19.request prepare --job "$JOB"
```

这一步通过 Root ADB 只读提取本机固件，检查设备和分区。默认自动选择 Data 容量，若需明确指定，可给 `prepare` 增加 `--data-gib`。256 GB 机型可选 64、96 或 128，512 GB 机型用 306，单位 GiB，仍须符合实际空间要求。检查输出的 `first-time` 或 `upgrade`、机型容量和 Data 大小。判断不符立即停止。新建 p17 要求 p16 的末尾按 MiB 对齐。需要新建 SHNGROOT 时，还要求能读出完整的 4096 字节全零首块。若遭拒绝请先人工核查，勿自行清零。

```bash
python3 -B -m tools.cloud19.request submit --repo "$REPO" --job "$JOB" --accept-cloud
gh run list --repo "$REPO" --workflow personal-build.yml --json databaseId,displayTitle,status,conclusion,url
```

## 4. 接收并清理云端材料

仅分步方式或需要恢复下载时运行下面的命令。在 Actions 中确认是本次请求对应的 `personal-build.yml`，等待成功。加密产物仅保留 **1 天**。使用运行页面地址里 `/actions/runs/` 后的数字，即上表 `databaseId`。不要填页面上的顺序号、Job ID 或预检 ID。

```bash
read -r -p "本次成功构建的 databaseId " RUN_ID
python3 -B -m tools.cloud19.request receive --repo "$REPO" --job "$JOB" --run "$RUN_ID"
python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["profile"])' "$JOB/delivery/delivery.json"
```

接收成功后会显示 `Verified`。若接收失败，保留本地任务并核对运行 ID、源码提交和结果密钥，不要解包来历不明的替代材料。接收会核对工作流、提交、成功状态和请求号，在本地解密并校验文件清单及摘要。请记录 `flow` 和 `shngroot_present`，无需公开请求号。产物只用于本次采集的平板。

### 清理本次输入

**成功接收后，或放弃已停止的构建后，删除本次云端输入。** 即使提交中途失败，也可能已创建 Secret 或预发布。先核对打印的仓库和请求号，确保仅清理本次任务。

```bash
RID="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["request_id"])' "$JOB/binding.json")"
printf '%s\n' "$REPO" "OPD_INPUT_${RID^^}" "input-$RID"
```

确认无误后逐项执行。若某项从未创建，跳过该项。

```bash
gh secret delete "OPD_INPUT_${RID^^}" --repo "$REPO"
gh release delete "input-$RID" --cleanup-tag --repo "$REPO"
```

这两条命令只清理本次输入密钥、预发布附件及其标签。构建记录和加密结果独立保留，可在接收验证后从该次 Actions 页面另行删除产物。保留本地绑定文件、解密结果和安装状态。若提交在上传后中断，先检查是否已启动同一请求。确认没有在跑的构建后，按上面的步骤删除本次云端输入和标签，再用相同的 `JOB` 提交。

## 5. 仅在首装缺少 SHNGROOT 时准备系统卷

若 `flow=upgrade` 或 `shngroot_present=true`，直接进入下一节。其余情况需本地原版 [iPadOS 27.0.1（24A446，含 iPad17,3）IPSW](https://updates.cdn-apple.com/2026FallFCS/6074e110-d48d-40c2-b0e8-b611520941a3/iPad17,1,iPad17,2,iPad17,3,iPad17,4_27.0.1_24A446_Restore.ipsw)，并在 WSL 安装 [blacktop/ipsw 的 Linux 版](https://github.com/blacktop/ipsw/releases)。转换可能需要联网。输出目录必须是新路径。

```bash
command -v ipsw
read -r -p "本地原版 IPSW 的 WSL 路径 " IPSW
python3 -B -m tools.cloud19.system --ipsw "$IPSW" --output "$JOB/raw"
```

转换工具会检查原包、`OS.dmg` 和 `SystemOS.dmg` 的摘要。转换前至少需 20 GiB 可用空间，随后组装另需约 15 GiB。若已持有同版两份原始系统卷，可在下一节直接指定其所在目录。

## 6. 导入、只读核对、选择安装分支

先定义本次任务的 Bash 数组。只在首装缺 SHNGROOT 时给数组追加 `--decrypted-dir`，本地会依据交付中的两个校验头组装镜像。安装器自动获取固定上游脚本，已有干净的固定版本检出时可加 `--flasher-dir`。

```bash
CLIENT=(python3 -B -m tools.cloud19.client --delivery "$JOB/delivery" --binding "$JOB/binding.json" --state-dir "$JOB/state")
if [[ -d "$JOB/delivery/vroot" ]]; then
    CLIENT+=(--decrypted-dir "$JOB/raw")
fi
"${CLIENT[@]}"
"${CLIENT[@]}" --check-device
```

接收和导入时都会检查内核标记、运动节点、A829 插件和配套清单，WSL 无需 Xcode。第一条调用只做主机侧准备，第二条才只读核对平板。两条都通过并且确认备份可用后，再根据 `flow` 选择下面**一个**分支。请勿合并执行所有写入命令。

若重开终端，先回到 `$HOME/opd2515-cloud`，将 `JOB` 设回原任务路径，再重建上述数组。请勿对已提交的任务重新执行 `prepare`。

### 已有标准 p17，升级 NEXT

确认 `flow=upgrade`，已有标准 512 MiB `unixnu_esp` 和可用的 SHNGROOT。确认写入后，安装器备份 p17，检查现有菜单布局，更新 NEXT 和菜单，并冷读和整盘回读比对。原有 Stable 文件保留。

```bash
"${CLIENT[@]}" --confirm-write
```

### 首次建立 p17

确认 `flow=first-time`。本阶段会调整 p16 尾部、建立并格式化 p17、写入基线和引导入口。若缺 SHNGROOT，还会写入 p16 开头约 15 GiB。首块为零不能证明整卷为空，须自行确认该区域可覆盖。

- 已有 SHNGROOT 时，仅执行 `"${CLIENT[@]}" --confirm-write`。
- 确认需新建 SHNGROOT 且接受覆盖风险时，仅执行 `"${CLIENT[@]}" --confirm-write --allow-p16-write`。

退出码 10 表示等待人工步骤。若提示 p17 尚未暴露，正常重启回 ColorOS，重新连接 WSL，确认 ADB 后用同一任务和原参数续接。若提示基线已安装，按提示进入 iPadOS。仅刚建立 SHNGROOT 时手动选择一次 INIT，它会重置 Data，切勿重复。再用 STABLE 启动并确认进入桌面。已有 SHNGROOT 时直接用 STABLE。

确认完成基线启动后，回到 ColorOS，重新连接 WSL。先执行 `"${CLIENT[@]}" --check-device`，通过后才执行最终 NEXT 更新。

```bash
"${CLIENT[@]}" --confirm-write --first-boot-done
```

### 验收和停止条件

只有最终回读成功后才按安装器提示重启，检查第二层菜单、桌面、触控和原有数据。p17 备份只覆盖引导分区，不能恢复个人数据。若设备绑定、菜单、分区或摘要不符，立即停止。写入中断或回读失败时不要重启、删除状态、换目录重试或重复 INIT。保留本地备份和日志，按[安装与恢复说明](../INSTALL_FROM_ZERO.md)人工核实。
