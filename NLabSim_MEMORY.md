# NLabSim MEMORY

更新时间：2026-08-10

## 1. 项目定位

NLabSim（NeuroLab Simulation）是语颂源参与的神经工程与生物医学仿真本地工作台。它统一管理“任务目录—参数—运行记录—标量结果”，但不替代 MATLAB、k-Wave、PROTEUS、SimNIBS、fMRIPrep、TVB 等研究级工具。

固定产品约束：

- Windows 本地桌面应用；Python 3.11+、PySide6、Qt Widgets。
- 不使用网页、WebView、Electron、数据库、Matplotlib 或动态插件系统。
- 数据原子保存到 `%LOCALAPPDATA%\NLabSim\data.json`。
- 大型结果继续留在外部项目目录；以后用路径和 SHA-256 引用，不塞进 JSON。
- 外部进程以后使用 Qt `QProcess`、固定入口与参数白名单，不拼 shell 命令，不阻塞 GUI。

## 2. Augusta 已验证基线：v0.1.6

2026-08-10，Augusta 实机从 `NLabSim_Augusta_Bootstrap_v0.1.6.zip` 完成首次安装与远端初始化：

- ZIP SHA-256：`8c7325bb11be851fc769d665894ca845603705bb3c9b25f9ba45784d72b91fe8`。
- Python：`3.11.9`。
- 依赖：PySide6 / Essentials / Addons / shiboken6 `6.11.1`，editable `nlabsim 0.1.0`。
- `18/18` 测试、`compileall`、Qt offscreen 建窗、快捷方式创建与反读全部通过。
- `NLABSIM_LOCAL_SETUP=PASS`、`NLABSIM_SETUP=PASS`、`LAUNCH=PASS`、安装器退出码 `0`。
- 本地仓库：`C:\Users\kimda\Documents\NLabSim`。
- 桌面快捷方式：`C:\Users\kimda\Desktop\NLabSim.lnk`，目标是仓库 `.venv\Scripts\pythonw.exe`。
- GitHub：`git@github.com:Etymodes/NLabSim.git`，`main` 已建立 upstream。
- 已发布根提交：`8a892e6c80cd161f78c3d270d38d481b17f04322`，主题 `feat: initialize NLabSim Qt desktop app`。

Qt 输出过“找不到 PySide6 自带 fonts 目录”的警告，但 Qt 已不随包提供字体；本次建窗和启动均通过。只有实际出现中文缺字时才需要随包提供字体。

## 3. ABCD 映射与证据边界

公开网页没有把团队正式命名为 A/B/C/D。应用中的字母是组内映射；公开来源只核实方向、论文和工具边界。

| 组 | 组内工作边界 | 目录数量 |
|---|---|---:|
| A | EEG / 脑状态、神经反馈、TES/tACS/TI、电生理闭环 | 13 |
| B | MRI/EEG、个体化分区与脑图谱、连接组、疾病机制、医学 AI | 17 |
| C | VEP/SSVEP、脑控机器人/无人机/外骨骼、共享控制 | 10 |
| D | 聚焦超声、微泡、声场、经颅校正、声遗传、超声 BCI | 12 |

A/B 的主要公开方向依据来自闫天翼、裴广盈、刘田田教师页；C 的设备控制线由闫天翼方向页及 VEP 脑控机器人论文核实；D 的超声线由索鼎杰教师页和相关论文核实。王丽横跨影像机制与无创调控，属于 A/B 桥接，不应因作者姓名被硬拆到单一组。

## 4. v0.2.0 已实现内容

### 4.1 任务目录

`nlabsim/catalog.py` 登记 52 项任务，完整名称见 `README.md`。每项含：

- `code`、`group`、`job_type`、`phase`；
- `run_mode`、`fidelity`、依赖和公开依据；
- 输入、输出、项目核心字段、默认参数；
- 可选的内置 runner 名称。

任务类型区分仿真、分析、训练、调度和混合任务。B 组真实数据工作流不能统一称为物理仿真。

### 4.2 14 个内置降阶模型

| 组 | 内置任务 |
|---|---|
| A | A01 合成 EEG、A03 微状态转移、A05 闭环控制、A10 电 TI 包络 |
| B | B04 合成 CAP、B05 动态连接、B09 网络扩散 |
| C | C01 VEP 合成、C02 单频投影解码、C03 吞吐统计、C04 单频帧量化、C05 一维共享控制/命令丢失 |
| D | D04 均匀介质阵列预演、D05 双频标量声压包络 |

这些实现只使用 Python 标准库，确定性运行并输出有限标量指标；有科学意义的负 SNR 或负相关会保留符号。它们是算法冒烟、参数预演或教学级降阶模型，不得外推为个体生理、临床疗效或安全性结论。

### 4.3 数据兼容

- schema 保持 `1`，避免旧 loader 将新版本误判为损坏并重置。
- `load` 和 `import` 按项目 ID 追加缺失项目、刷新 catalog 所有的文案字段并补充缺失参数。
- 合并幂等；已有参数值、实验记录、旧参数和自定义非空 `source_path` 不覆盖。
- 合法导入会先确认，并自动备份当前数据为 `.before-import-时间戳.json`。
- JSON 语法损坏才进入 `.corrupt` 恢复；不支持 schema 或业务校验失败时原文件不改写。
- 指标拒绝 `NaN`、`Inf`、布尔值与结构错误；参数名和记录 ID 必须唯一。
- 内置运行先在内存副本上校验和计算，成功保存后才替换当前状态，失败不留下半条记录。

### 4.4 UI

- 52 项任务可按 A/B/C/D 过滤。
- 详情显示任务类型、阶段、引擎、状态、输入输出、依赖、可信边界和公开依据。
- 只有配置了 runner 的项目显示“运行内置降阶演示”。
- 参数名称和单位只读，参数值可改。
- 运行结果写入现有实验记录和 Qt 原生正负柱状图；同名不同单位分开显示。

## 5. D 组当前外部项目事实

### D01 多微泡双频耦合动力学

源码：`Documents\DGroup_Ultrasound\01_microbubble\mmc1`；外部引擎 MATLAB R2026a / ODE45。

固定初始参数：平衡半径 3 μm；高频 5 MHz；低频 0.6 MHz；两路 5000 Pa；剪切模量 20 kPa；泡间距 60 μm。

已验证：

- 2 高频周期：双泡和单泡各 16001 点；双泡半径 3–3.03441863 μm；相互作用信号 0.761270114 nm；运行 0.124093 s。
- 20 高频周期：覆盖 2.4 个低频周期；参考半径 2.94391445803–3.04269972635 μm；相互作用信号 10.7716616431 nm；半步长变化占信号 `5.81901290384e-10%`；运行 1.163923 s。

边界：只证明当前短程与 20 周期数值实现稳定，不证明 800 周期、声场推导或实验物理有效性。

### D03 k-Wave 1.4.1

计划目录：`Documents\DGroup_Ultrasound\02_kwave_1.4.1`。当前只登记，尚未完成 2D 均匀介质 smoke 或外部启动器验收。

### D07 PROTEUS + k-Wave 1.3

计划目录：`Documents\DGroup_Ultrasound\03_proteus_kwave_1.3`。PROTEUS 是 CEUS/超分辨成像模拟器，四模块为血流、血管内微泡轨迹、声传播、非线性微泡散射。它不是通用经颅 FUS 软件，必须使用独立 k-Wave 1.3 环境，不能静默换成 D03 的 1.4.1。

### 未纳入方向

未找到可核实的 D 组“磁热”方向，因此不建立磁热任务。D11 仅登记有公开专利方向依据的闭环声—磁刺激，且保持占位状态。

## 6. 状态词固定含义

- `内置降阶可运行`：NLabSim 自带的简化模型。
- `外部短程/20 周期已验证`：仅 D01 的已回传验收。
- `外部引擎已登记/待接入`：已知引擎和输入输出，尚未完成本机启动、监控和导入。
- `独立环境已登记/待接入`：科学 Python/CPU/GPU 环境尚未隔离安装和接入。
- `协议模型待实现`：具体参数、数据或设备协议尚未定义为 runner。
- `论文复现待实现`：有公开论文，缺代码、数据、场景或逐图验证。
- `方向占位（缺代码/数据/协议）`：有公开方向，尚不足以实现。
- `未核实/不展示`：不进入任务目录。

## 7. v0.2.0 验证账本

当前 Linux/scratch 验证：

- 单元与回归测试：`46/46 PASS`。
- `python -m compileall -q nlabsim tests scripts`：`PASS`。
- 14 个 runner 均以默认参数运行两次，结果完全确定且指标有限。
- catalog ID 唯一，计数固定为 A13 / B17 / C10 / D12。
- 旧数据 load/import 合并、幂等和保留用户值已覆盖。
- 外部项目拒绝走内置 runner；错误单位、非有限参数、Nyquist、相位、转换率和工作量边界已覆盖。

当前环境没有 PySide6，因此增强后的 Qt smoke 尚未在此环境执行。下一次 Augusta 验收必须确认：52 项目录、四组过滤、A10 运行、JSON 重新读取、快捷方式和正常启动。

## 8. 发布与更新规则

v0.1.6 已是远端正常根提交。v0.2.0 必须：

1. 从 `8a892e6c80cd161f78c3d270d38d481b17f04322` 创建普通功能分支。
2. 不再 amend 根提交，不增加 `LegacyBootstrapTrees`，不重复执行“空远端初始化”。
3. 脏工作树停止；已有 upstream 只允许 `pull --ff-only`。
4. 更新源码后先安装、46 项测试、compile、增强 Qt smoke，再提交。
5. 未经用户明确操作不 force、不 reset、不自动合并无关历史。
6. 推送后 Augusta 通过 fast-forward 获取；保留 `%LOCALAPPDATA%\NLabSim\data.json`，由应用幂等补齐目录。

## 9. 安装器故障史与永久防线

v0.1.0–v0.1.5 的失败依次暴露：PowerShell 数组绑定、空 stdout、旧 HTTPS origin、无 HEAD 探针、CRLF 空分支识别、Windows PowerShell 5.1 到 Python `-c` 的 Win32 argv 引号丢失。v0.1.6 已在 Augusta 实机闭环通过。

永久规则：

- 安装器内 Python `-c` 数量保持为零；用 `--version`、`-m module` 或受跟踪 `.py` 文件。
- stdout、stderr、退出码独立处理；空 stdout 不等于失败。
- Git porcelain 输出先统一 CRLF/LF；无 HEAD、upstream、tracking ref、实时远端是不同状态。
- 网络检查不能先于本地可验证工作；本地测试通过后才写远端。
- 不使用 `--force`、自动 reset 或无关根提交合并。
- ZIP 文件一致性、PowerShell 静态解析、Linux 测试与 Windows E2E 是不同门槛，不能互相代替。

## 10. 后续优先级

1. D01 MATLAB 启动器、日志、取消/超时与 `.mat`/CSV 结果导入。
2. D03 k-Wave 1.4.1 的 2D 均匀介质 smoke。
3. D04 时间反演与等程双焦的公开 2D 复现。
4. D07 独立 k-Wave 1.3 环境检查和 PROTEUS 官方样例。
5. A08 SimNIBS、B04/B05 真实数据分析、C01→C05 最小闭环的独立适配器。
6. 曲线、矩阵、图像和外部结果路径/哈希 schema；只在真实需求明确后设计。
