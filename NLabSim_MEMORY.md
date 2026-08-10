# NLabSim MEMORY

更新时间：2026-08-10

## 1. 项目定位

NLabSim（NeuroLab Simulation）是语颂源参与的各类神经工程与生物医学仿真的本地统一工作台。它管理“项目—参数—实验记录—结果可视化”，但不替代 MATLAB、k-Wave、Proteus 等真实仿真引擎。

## 2. 已确定的产品流程

1. 欢迎页：显示 NeuroLab Simulation，并进入项目管理。
2. 项目管理：查看、选择和打开仿真项目。
3. 项目操作：查看项目说明与后续执行入口。
4. 实验记录 / 参数调整：保存每次仿真的参数、结论与关键指标。
5. 可视化：直接在 Qt 控件中画已记录的数值结果。

## 3. 技术约束

- 本地桌面应用，不使用网页或 WebView。
- Python 3.11+、PySide6、Qt Widgets。
- 首版不引入 React、Electron、数据库、Matplotlib 或复杂插件系统。
- 本地 JSON 原子保存；默认路径为 `%LOCALAPPDATA%\NLabSim\data.json`。
- MATLAB 接入必须通过以后新增的本机进程适配器完成；界面不得假装浏览器能执行 MATLAB。
- 源码放在 Augusta 的“文档”目录，桌面只放快捷方式。

## 4. 首批项目

### 4.1 多微泡双频超声散射（当前活动）

原始 MATLAB 代码位置：`Documents\DGroup_Ultrasound\01_microbubble\mmc1`。

已确认的模型参数包括：平衡半径 3 μm；高频 5 MHz；低频 0.6 MHz；两路声压各 5000 Pa；剪切模量 20 kPa；双泡间距 60 μm。

已记录验收：

- 2 个高频周期冒烟测试通过：双泡和单泡各 16001 点；双泡半径范围 3–3.03441863 μm；相互作用差异 0.761270114 nm；运行 0.124093 s。
- 20 个高频周期（2.4 个低频周期）三档收敛测试通过：参考半径范围 2.94391445803–3.04269972635 μm；相互作用信号 10.7716616431 nm；半步长变化占信号 `5.81901290384e-10%`；对称误差 0 pm；运行 1.163923 s。
- 解释：在现有最大步长主导的求解设置下，旧容差、收紧容差和半步长结果已数值收敛；这证明当前短时模型数值实现稳定，不等于完整 800 周期模型、声场推导或实验物理有效性已全部验证。

### 4.2 k-Wave 1.4.1

计划目录：`Documents\DGroup_Ultrasound\02_kwave_1.4.1`。当前仅登记，尚未接入运行适配器。

### 4.3 Proteus-kWave 1.3

计划目录：`Documents\DGroup_Ultrasound\03_proteus_kwave_1.3`。当前仅登记，尚未接入运行适配器。

## 5. 数据边界

- 项目参数和实验记录由 NLabSim 管理。
- 大体积 MATLAB 输出、声场矩阵、视频和中间缓存继续保存在各仿真项目目录，不复制进 NLabSim JSON。
- 每条实验记录保存可读结论和少量关键指标；后续再增加外部结果文件引用与哈希。

## 6. 下一阶段（尚未实现）

1. MATLAB 执行适配器：限定脚本、参数白名单、进程日志、取消与超时。
2. 导入 `.mat` / CSV 结果并建立外部文件引用。
3. 将真实散射声场曲线、频谱和参数扫描图加入 Qt 可视化。
4. 在需求明确后再设计仿真模板或插件接口。

## 7. Augusta 首次构建故障复盘

### 7.1 六次失败及根因

| 引导版本 | 直接报错 | 实际原因 | 当时遗漏的验证 |
|---|---|---|---|
| `v0.1.0` | `unknown command "auth status" for "gh"` | PowerShell 把 `@('auth','status')` 作为一个位置参数传入函数，`gh` 最终收到单个参数 `auth status` | 多参数原生命令是否逐项传递 |
| `v0.1.1` | `You cannot call a method on a null-valued expression` | 空远端执行 `git ls-remote --heads origin main` 时成功返回零行；脚本却直接对空值调用 `.Trim()` | 成功但 stdout 为空 |
| `v0.1.2` | HTTPS 连接 `github.com:443` 超时 | `gh auth setup-git` 不会改写已克隆仓库的 `origin`；旧空克隆仍指向 HTTPS，而且联网检查位于本地构建之前 | 旧协议迁移和断网顺序 |
| `v0.1.3` | `fatal: Needed a single revision`，随后 `NativeCommandError` | 空克隆没有 `HEAD` 本是正常状态；预期失败的 `git rev-parse --verify HEAD` 写 stderr，Windows PowerShell 5.1 在脚本读取 `$LASTEXITCODE` 前便因 `Stop` 终止 | 空仓库状态与 Windows PowerShell 5.1 native stderr 语义 |
| `v0.1.4` | `fatal: your current branch 'main' does not have any commits yet` | CRLF 使空分支标记未被 LF-only 行尾正则识别，脚本把空 `main` 误判为已有 `HEAD`，继而错误执行 `git log` | Linux Git stdout 与 Python 模拟不能替代真实 PowerShell 输出重组控制流 |
| `v0.1.5` | Python `SyntaxError`，实际源码变成 `print(f{sys.version_info...})` | 安装器把含内嵌双引号的 Python 源码作为 `-c` 参数交给原生进程。Windows PowerShell 5.1 将参数重新拼成 Win32 命令行时没有保留这些双引号；具名 `-Arguments` 只修复函数绑定，不能保证 native argv 字符保真 | 没有在 Windows PowerShell 5.1 中执行真实的 `PowerShell → py.exe → Python -c` 边界；同型风险还潜伏在 Qt smoke 的第二段 `-c` |

六次失败均不是 ZIP 损坏。共同根因是把不同层次的验证混为一谈：文件一致、Python/Git 事实测试、PowerShell 语法解析、PowerShell 函数绑定、Win32 native argv、Windows Qt 与 COM 都是独立门槛；前一层通过不能替后一层背书。Microsoft 的 [about_Parsing](https://learn.microsoft.com/powershell/module/microsoft.powershell.core/about/about_parsing) 明确说明旧版 Windows PowerShell 会先解析 native 参数再拼成单一命令行；Python 官方命令行文档则提供无需内联代码的 `--version` 与直接执行脚本文件两条路径。

### 7.2 Augusta 当前可恢复状态

`v0.1.5` 已在 `C:\Users\kimda\Documents\NLabSim` 创建干净的本地 `main` 根提交 `a0a0106`，共 13 个受跟踪文件。失败发生在解释器版本探针：尚未创建 `.venv`，尚未执行 pip、18 项新版测试、`compileall`、Qt smoke、快捷方式、`NLABSIM_LOCAL_SETUP=PASS`、远端终检或 push。`origin` 已规范化为 SSH。因为远端状态可能在两次运行间变化，新版仍须实时查询，不能仅凭本次调用顺序永久假设远端为空。

此目录不得删除。`v0.1.5` 载荷的确定性 Git tree 为 `5191bd2bc091680450dbacbc8847b2ccf7e4747f`；新版只在 `main + 1 个根提交 + 原主题 + 干净工作树 + 该精确 tree + 无 origin/main tracking ref + 实时远端 main 为空` 全部成立时接管并 amend。任一条件不符均停止，不覆盖、不 reset、不强推。

## 8. `v0.1.6` 修正策略

1. 保留已验证有效的 v0.1.5 Git/PowerShell 修复：删除 `gh`；固定 SSH；统一 native wrapper；显式处理空 stdout、stderr、退出码、CRLF、无 `HEAD`、upstream 与 remote-tracking ref 的差异。
2. Python launcher 发现与版本检查提前到 clone、复制、commit 或 amend 之前。版本改用 `py.exe -3 --version` / `python.exe --version`，不再执行 Python `-c`。
3. 安装器中的 Python `-c` 数量必须为零。Qt smoke 改成受跟踪的 `scripts/qt_smoke.py` 并按单一文件路径执行；统一 native wrapper 对任何含字面双引号的参数直接给出明确错误，防止以后重新引入同型缺陷。
4. 修复不只处理已经触发的版本探针，还审计并移除了尚未触发的 Qt smoke 同型风险。以后发现一种边界缺陷时，必须搜索所有同构调用点。
5. 使用 v0.1.5 精确 tree 安全接管 Augusta 当前未推送根提交。迁移前实时确认远端仍空；只复制受跟踪载荷文件，`git add --all` 后以 `commit --amend --no-edit --no-gpg-sign` 保持单根提交；随后逐文件 SHA-256 验证新版载荷。
6. 从源码仓库直接运行时，复制清单取自 `git ls-files`；从 ZIP 运行时只枚举规定的 tracked roots。不得复制 `.git`、`.venv`、build、egg-info 或 `__pycache__`。
7. 构建阶段增加可读检查点：`PYTHON_VERSION`、`VENV=PASS`、`DEPENDENCIES=PASS`、`TESTS=PASS`、`COMPILE=PASS`、`QT_SMOKE=PASS`、`SHORTCUT=PASS`、`NLABSIM_LOCAL_SETUP=PASS`。下一次失败可直接定位阶段，不再由一个总标记掩盖。
8. 首次提交和 amend 都显式 `--no-gpg-sign`，避免全局签名设置干扰自动恢复；这不改变以后人工提交的签名偏好。
9. 只有全部本地测试、编译、Qt 建窗和快捷方式反读完成后，才实时复核远端并 push。若远端被独立初始化且 SHA 不同，输出 `REMOTE_MAIN_CHANGED` 并停止；禁止 force、自动 reset 或合并无关根提交。
10. clone、pip、pull、ls-remote、push 采用三次有限重试；本地状态、文件、测试与语法错误不重试，以免掩盖确定性缺陷。
11. `-Launch` 只是在全部成功后的便利动作。快捷方式已经反读验收后，即使系统拒绝自动拉起，也只输出 `LAUNCH=FAILED_NONFATAL`；不得把已经完成并可能已推送的构建重新标成失败。

## 9. 安装器排雷指南

### 9.1 原生命令与跨语言边界

- 具名 `-Program/-Arguments` 只证明 PowerShell 函数层没有把数组合并；它不证明 Windows PowerShell 5.1 生成的 Win32 命令行能逐字符保真。
- 不从 Windows PowerShell 5.1 向 Python `-c` 传递复杂源码。优先用 `--version`、`-m module` 或受跟踪的 `.py` 文件。不要用 `--%`、`Start-Process -ArgumentList` 或自写转义器掩盖设计问题。
- 本项目 native 参数不需要字面双引号；wrapper 遇到此类参数必须停止。Windows 路径本身不能包含 `"`，因此该防呆不排除合法仓库路径。
- stdout、stderr、退出码是三个独立信号。stdout 为空不等于失败；stderr 有内容不能代替退出码；Windows PowerShell 5.1 native stderr 须在 wrapper 内降级处理。
- CRLF 与 LF 不得混用行尾正则推断 Git 状态。输出先归一化，再拆行并精确识别唯一 `branch.oid`。
- 能用成功命令返回状态时，不使用故意失败的探针。空仓库使用 porcelain，不执行预期失败的 `rev-parse --verify HEAD`。
- 脚本不得绕过统一函数直接执行 `& git.exe` / `& gh.exe`。新增任何 native 调用时，必须审计空参数、空输出、stderr、非零退出、空格路径及字面引号。

### 9.2 Git 状态、跨版本恢复与安全边界

- `无 HEAD`、`upstream 配置存在但 tracking ref 不存在`、`tracking ref 存在`、`实时远端 main 为空/非空` 是不同状态。
- 已有正常 upstream 的仓库只允许 `pull --ff-only`；脏工作树在 pull、复制、amend 或安装前停止。
- 当前载荷的未推送提交只有在 `main + 1 commit + 固定主题 + 完整 tracked 清单与逐文件 SHA-256 相同` 时可续跑。
- 跨版本迁移必须额外匹配已发布旧版的确定性 Git tree，并实时确认远端仍空。不得以短 commit、文件数或主题单独作为迁移授权。
- 首次 push 不使用 `--force`。远端竞态只报告并停止，两端均保持不变。
- 网络或构建失败后保留已经识别的本地提交、`.venv` 和快捷方式；网络恢复后原地重跑，不删除仓库。

### 9.3 每个新引导包的发布门槛

必须至少验证：

1. 源码和解压后两个 PowerShell 脚本均通过完整语法树解析；所有 `else` / `elseif` 保持 `} else {` 形式。
2. 安装器没有 Python `-c`；版本使用 `--version`，Qt smoke 脚本可独立 `compile()`，所有 native 参数通过字面双引号防呆。
3. Python 检查发生在首个仓库写入之前；解释器问题不得再次留下新的 Git 半状态。
4. 空本地仓库的 Windows CRLF porcelain 输出识别为 `(initial)`，缺失或重复 `branch.oid` 时明确停止。
5. 空 bare 远端查询成功且 stdout 为空；含空格的仓库与远端路径仍为单参数。
6. Fresh install 可形成一个根提交；本地、tracking ref、远端 SHA 一致；干净重跑不新增提交。
7. 精确重建 Augusta 当前状态：v0.1.5 tree `5191bd…`、本地根提交、无 `.venv`、无 tracking ref、远端空。新版必须安全 amend 为当前载荷，仍只有一个根提交。
8. 覆盖 amend 后中断、已有 `.venv` 后中断、push 后干净重跑；被忽略的缓存不得污染载荷识别。
9. 脏工作树、未知旧 tree、远端竞态和两个无关根提交均安全停止；不覆盖用户文件。
10. 单元测试、`compileall nlabsim tests scripts`、PySide6 导入、Qt offscreen 建窗和快捷方式 COM 写入后反读全部通过。
11. `PYTHON_VERSION → VENV → DEPENDENCIES → TESTS → COMPILE → QT_SMOKE → SHORTCUT → LOCAL_SETUP` 的检查点顺序完整；首次远端写入只在 `NLABSIM_LOCAL_SETUP=PASS` 后。
12. ZIP 顶层安装器、payload 安装器与源码安装器逐字一致；ZIP 完整、无缓存；解压后再次执行测试、编译和语法解析。
13. 三份安装器一致只能证明包装没有漂移，不能证明共同实现正确；Windows 实机端到端仍是单独门槛。
14. 真实 Windows PowerShell 5.1 必须运行解压后的顶层安装器；Linux Python 模拟、tree-sitter 和 Git 矩阵不得表述为 Windows E2E。
15. 可选自动启动失败不得改变安装器退出码；桌面快捷方式可人工双击，远端和本地成功状态不回滚。

## 10. 验证账本

### 2026-08-10，`v0.1.4` 本地验证（已被实机反证）

`14/14 PASS` 只证明 Python 业务测试和 Linux Git 状态事实；没有执行 Windows PowerShell 5.1 的真实控制流。Augusta 随后用 CRLF 误判反证该版本，`v0.1.4` 作废。

### 2026-08-10，`v0.1.5` 本地验证（已被实机反证）

- 当时的 `16/16 PASS`、PowerShell 语法解析、Git 生命周期、ZIP 完整性和三份脚本一致性均真实，但只覆盖 Linux/静态层。
- 当时环境没有 Windows PowerShell 5.1、`pwsh`、Wine、Windows `py.exe`、Qt 或 COM；因此从未验证 native argv、Windows venv、Qt plugin、快捷方式与实际安装器控制流。
- Augusta 实机已证明版本探针的双引号在 native argv 边界丢失。`v0.1.5` 作废；三份脚本一致只是把同一缺陷一致打包。
- 本次实机同时证明 Git 前半段已成功：根提交 `a0a0106` 已形成；由于 push 严格位于本地构建之后，失败时尚未推送。

### 2026-08-10，`v0.1.6` 候选源码验证

- Python 模型、存储与安装器回归测试：`18/18 PASS`；新增 native Python 零 `-c` 边界、解释器检查前置，以及 v0.1.5 精确 tree 迁移顺序断言。
- `python -m compileall -q nlabsim tests scripts`：`PASS`；`scripts/qt_smoke.py` 可独立编译。
- tree-sitter PowerShell 全文件语法解析：`POWERSHELL_PARSE=PASS`。
- 本地精确恢复矩阵：从 v0.1.5 ZIP 重建 tree `5191bd2bc091680450dbacbc8847b2ccf7e4747f`、单根提交、远端空、无 tracking ref；复制当前载荷并 amend 后仍为 1 个提交，测试/编译通过；加入被忽略的 `.venv` 后工作树仍干净；首次 push 后本地、远端与 tracking ref SHA 一致。标记：`EXACT_AUGUSTA_RESUME=PASS`。
- 静态审计：安装器内无 Python `-c`、无 `gh.exe`、无 `Test-Native`、无失败型 HEAD 探针、无直接 `& git.exe`、无 `--force`；Python 检查先于首个仓库写入；Qt smoke 改为文件路径。
- 以上仍不是 Windows E2E。当前环境没有 Windows PowerShell 5.1、Windows `py.exe`、PySide6、WScript.Shell COM 或 `.lnk`；只有 Augusta 回传 `QT_SMOKE=PASS`、`SHORTCUT=PASS`、`NLABSIM_SETUP=PASS` 后才能把首次构建记为完成。
