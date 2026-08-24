# NLabSim MEMORY

更新时间：2026-08-23

## 1. 项目定位

NLabSim（NeuroLab Simulation）是语颂源参与的神经工程与生物医学仿真本地工作台。它统一管理“任务目录—参数—运行记录—标量结果”，但不替代 MATLAB、k-Wave、PROTEUS、SimNIBS、fMRIPrep、TVB 等研究级工具。

固定产品约束：

- Windows 本地桌面应用；Python 3.11+、PySide6、Qt Widgets。
- PySide6/Qt Widgets 是工作台 shell；不使用网页、WebView、Electron、数据库或动态插件系统。
- 轻量内置降阶结果可继续用 Qt 原生绘图；真实多通道 M/EEG 使用独立 MNE-Python/Matplotlib worker 生成领域标准 artifacts，再由 Qt 索引、预览和打开。禁止为了“全 Qt”重画并缩水为不符合学术惯例的替代图。
- 数据原子保存到 `%LOCALAPPDATA%\NLabSim\data.json`。
- 大型原始数据和研究 artifacts 留在外部项目目录；用路径和 SHA-256 引用，不塞进应用状态。A02 v0.4 当前只生成科学 PNG、自包含 MNE HTML 和 JSON manifest，不生成派生 FIF/HDF5/CSV/TSV/PDF/SVG；这些格式只能作为后续适配器的预期能力。
- 外部进程使用 Qt `QProcess`、固定入口与参数白名单，不拼 shell 命令，不阻塞 GUI；A02 MNE worker 是 v0.4 首个落地实例。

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

### 2.1 Augusta 已验证更新：v0.2.0

2026-08-11，Augusta 从 v0.1.6 精确根提交成功应用 `NLabSim_ABCD_Update_v0.2.0`：

- `46/46` 测试、依赖重装、compileall、两次 Qt smoke 与启动全部通过。
- 功能分支：`feature/abcd-simulation-catalog-v0.2.0`。
- HEAD：`5856b08b9dedc0f296100fac26bf40c6ee2c505f`。
- 提交主题：`feat: add ABCD simulation catalog and built-in models`。
- `PUSHED=False`：该提交只存在 Augusta 本地，不能假设远端已有这个对象。
- 下一更新必须从上述本地分支和精确 HEAD 创建普通子分支；默认仍不推送。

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

### 4.5 v0.3.0 可视实验工作台

2026-08-11 的当前实现把“目录—参数—计算—数据—图—解释”连成一条可追溯链：

- 用户提供的 `nls_logo1.png` 原图按 SHA-256 `0765c1d0260e3e39320566e69ddb585364000bae88dade4392df5ee5172c4daf` 原样打包，并生成多尺寸 Windows ICO；欢迎页、关于页、窗口和桌面快捷方式统一使用。
- 52 项全部拥有结构化参数：合计 518 个字段，包含类型、默认值、单位、范围、步长、选项、分区、必填条件和科学说明。旧值按参数名保留，只补缺项。
- 52 项全部拥有四步静态学术流程：原理、输入、计算/操作、输出、分析与可信边界，共 208 步。外部/计划任务明确标注未执行。
- 14 个内置 runner 每次运行生成五步动态解释，步骤引用本次实际参数和指标；每条新记录同时保存总体学术分析。
- 记录保存参数快照、参数 SHA-256、runner、应用版本和引擎名称。schema 仍为 1；旧记录缺少这些可选字段时仍合法。
- 图 schema 支持 line、scatter、bar、heatmap、network；每张图强制携带非空学术分析。屏幕、PNG 和 SVG 共用同一 QPainter 渲染路径；结构化图数据可导出 JSON，跨记录数据可导出 CSV。
- 内置结果保存有限、下采样的绘图数据；大型外部 artifacts 继续只存外部文件，后续用路径和哈希引用。
- C02 已改为四类各 6 次的平衡基准和 4×4 混淆矩阵；C03 命令输出率使用 `step`、有效 ITR 使用独立 `selection_interval`；C05 同一步干预去重，干预率不超过 100%。

v0.3.0 当时尚未增加 Matplotlib 或其他重量级绘图库；这是历史实现状态，不再是永久限制。自 v0.4.0 起，真实多通道 M/EEG 允许并要求使用 MNE-Python/Matplotlib 的领域原生图形；尚未接入的 A04、SimNIBS、NIfTI、三维体场和视频仍不能展示伪结果。

### 4.6 v0.4.0 M/EEG 学术可视化边界

本轮在不新增目录、不改变 52 项 ID 和 A13/B17/C10/D12 计数的前提下重划 A01–A04：

- A01 只是单通道 α/β 正弦加高斯噪声。其频率图是离散正弦/余弦幅值投影扫描，单位 μV；不是多通道 EEG，也不是 Welch/多锥 PSD 或 μV²/Hz。
- A02 是真实文件驱动的 EEG/MEG 多通道工作台。v0.4 MNE worker 在安装 `neuro` 可选依赖并提供真实 Raw/Epochs/Evoked 文件后可运行；EEG、磁强计 `mag`、梯度计 `grad` 必须分别 pick、缩放、绘图和汇总。
- A02 的 v0.4 标准 artifacts 为：按 channel type 分开的 stacked raw、sensor layout、PSD、ERP/ERF butterfly + EEG GFP/MEG RMS、evoked image/joint topomap 或 TFR PNG，另加内嵌 PNG 的自包含 MNE HTML 与单一 JSON/SHA-256 manifest。当前不保存派生 FIF/HDF5、Spectrum、Evoked、AverageTFR、CSV、TSV、PDF 或 SVG。
- `raw_qc` 直接显示源文件 samples，只增加坏道标记和显示缩放；滤波、EEG 重参考、已有 SSP、坏道排除、重采样、epoch/baseline 与拒绝阈值只作用于 `psd`、`evoked`、`tfr` 的内存副本。源文件始终不改写。
- Raw 分段的 `events_file` 只通过 `mne.read_events` 读取 MNE events 文件（如 `-eve.fif`/`.eve`）；留空时使用 `Raw.annotations`。v0.4 不解析任意 TSV/CSV 事件表。
- A02 的参数契约覆盖源对象类型、MNE 文件、事件、通道 picks、显示窗、滤波/参考/伪迹策略、epoch/baseline 和分类型拒绝阈值、Welch/多锥 PSD、Morlet/多锥 TFR 频率/周期数/decim/基线模式以及 artifact 目录。
- A03 只是合成 Markov 状态链；输出生成状态 ribbon、占有率和有向转移计数。它不从 M/EEG 拟合微状态，任何头皮图都属于错误表达。
- A04 扩展为 EEG、MEG 或联合模态的 forward/inverse 配置，显式登记 head↔MRI trans、BEM、源空间、噪声协方差、rank、方向约束和可选 SourceMorph；仍是待接入 MNE 工作流，不能误标为已执行。
- A01–A04 的目录依据使用 MNE 官方文档。不得为了响应“MEG 可视化”另造一个没有数据、协议和执行链的新 MEG 项目。

v0.4 元数据总计 550 个参数、77 个可视化规格和 208 个静态流程；52 项目录及各组数量不变。

### 4.7 v0.5.0 EEG 实验播放器

- A02 新增真实 Epoch 逐步播放器，目标数据首先固定为 OpenNeuro `ds003626` 的 `*_eeg-epo.fif`；不增加新的任务 ID。
- MNE/NumPy/pandas 仅由独立 `nlabsim.eeg_player_worker` 后台进程延迟导入；Qt 主进程接收经过边界校验的临时 JSON payload。
- 时间线、最多 12 个空间代表通道的真实 µV 波形、全部 EEG 电极的瞬时电位和当前实验阶段使用同一播放索引；支持 0.25×–4×、暂停、单步与重置。
- `events.dat` 同时兼容 CSV 与数据集发布版的旧 N×4 NumPy pickle；四列依次为采样点、方向类别、实验条件和 session。行数必须与 Epoch 数完全一致，否则拒绝绑定外部标签。
- ds003626 的 Epoch 以方向提示为 0：集中注视 −0.5–0 s、提示 0–0.5 s、执行 0.5–3 s、放松 3–4 s；对应论文中的试次绝对时间 0–4.5 s。
- 文件无坐标而通道兼容 BioSemi 128 时使用 MNE 标准帽模板，必须显示“非个体数字化坐标”。电极/头皮分区不等于脑区；脑区级空间解释归 A04 源定位。
- 播放器不再滤波、不重参考、不运行 ICA 或分类器，不生成即时解码结果，也不写入 `data.json`。
- 播放器的真实波形/头图画布与流程说明区保留独立最低高度；窗口高度不足时由外层纵向滚动承载，禁止分割器把两个区域压到重叠。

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

## 7. 验证账本

### 7.1 v0.3.0 Augusta 基线

- 分支 `feature/visual-workbench-v0.3.0`，HEAD `70c0a0bcf1b8a5f1a7e2e7e68760371111f14c42`，主题 `feat: add visual experiment workbench and branding`。
- 已推送到 Draft PR #1；v0.4 继续在同一分支增加普通直接子提交，不改写 v0.3 历史。

### 7.2 v0.4.0 当前验证

- Linux/scratch：`87/87 PASS`，其中没有安装 MNE 时 4 个真实科学绘图测试按设计 skip；`compileall PASS`。
- MNE 1.12.1 集成检查点：`85/85 PASS`；科学测试实际覆盖 EEG 传感器坐标/annotations/topomap、Epochs TFR、mag/grad 分型与无坐标不伪造 topomap，以及 Epochs/Evoked 条件选择不静默混合。随后新增的 A03 轨迹与 TFR 报告措辞回归不依赖 MNE，并已纳入当前 87 项基础套件。
- 52 项、550 参数、77 个可视化规格、208 个静态流程逐项校验；14 个内置 runner 继续确定性通过。
- artifact schema、文件/目录 SHA-256、模型与 JSON 往返、MNE 失败删除旧 manifest、延迟导入、QProcess 源码边界和 PNG 预览均有回归。
- 当前 scratch 没有 PySide6，不能在此实际运行 Qt；Windows 更新器必须在提交前执行增强 `qt_smoke.py`，包括五类 Qt 图导出和 A02 artifact 预览/哈希校验。

### 7.3 v0.5.0 开发验证

- 分支：`feature/eeg-experiment-player-v0.5.0`，基线为 `2268073 feat: add M/EEG scientific workbench`。
- 无科学依赖基础套件：`92/92 PASS`，其中 5 项 MNE 科学测试按设计 skip；`compileall PASS`。
- 隔离环境 MNE 1.12.1 / pandas 2.3.3 / PySide6 6.11.2：`92/92 PASS`，包括真实 Epoch、CSV 事件标签、µV 数据一致性和鼻尖朝上坐标测试。
- 当前 Linux 容器缺少系统 `libEGL.so.1`，因此 Qt smoke 在导入 PySide6 时停止；这不是代码测试通过的替代。Augusta 合入后必须重新运行 Windows Qt smoke 和人工播放验收。

## 8. 发布与更新规则

v0.4.0 必须：

1. 只接受 `feature/visual-workbench-v0.3.0` 的精确 v0.3 HEAD `70c0a0bcf1b8a5f1a7e2e7e68760371111f14c42`，新提交主题固定为 `feat: add M/EEG scientific workbench`，并且是该 HEAD 的单一直接子提交。
2. 脏工作树或异常快捷方式立即停止；不 force、不 reset、不 pull、不改写已有历史。仅允许与 payload 字节一致的可识别断点续跑。
3. payload 使用精确文件白名单并逐文件比较 SHA-256/Git blob；提交后的 diff 文件集必须与白名单完全一致。
4. 使用 `pip install -e "[仓库路径][neuro]"` 安装 MNE/Matplotlib 可选依赖；完整测试、compile 和增强 Qt smoke 全部在提交前通过。
5. 测试期间真实 `%LOCALAPPDATA%\NLabSim\data.json` 哈希必须不变；失败不得写入半条 M/EEG 实验记录。
6. 默认不 push；只有显式 `-Push` 才更新同一远端分支和现有 Draft PR。
7. 成功后反读并核验桌面快捷方式；已有 target、arguments 或 working directory 异常时不得覆盖。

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

1. 在 Augusta 下载 `ds003626/sub-01/ses-01` 的 EEG 与 events derivatives，完成 v0.5 真实播放验收。
2. 接入同试次 EXG（EOG/EMG）并显示污染控制，不把外周信号当脑信号。
3. 增加可解释的滤波/特征/分类步骤播放器与严格 train/test 拆分，不即时伪造结果。
4. A04 源定位接入后再增加脑区级视图；模板电极图不得升级措辞为脑区激活。
5. D01/D03/D07 外部引擎启动器与验证继续并行推进。
