# NLabSim

NLabSim（NeuroLab Simulation）是本地 Qt 桌面工作台，用来集中管理神经工程项目、详细参数、实验流程、运行记录、科学图形与学术解释。它不替代 MATLAB、k-Wave、PROTEUS、SimNIBS、fMRIPrep 等研究级引擎。

当前源码版本为 `0.5.0`。目录包含 A 13 项、B 17 项、C 10 项、D 12 项，共 52 项；全部项目都有结构化参数和实验流程，其中 14 项提供只依赖标准库的确定性内置降阶模型。真实多通道 EEG/MEG 分析由独立 MNE worker 执行；A02 另提供首个真实 EEG 逐步实验播放器。二者都需安装 `neuro` 可选依赖并提供真实数据文件。

> A/B/C/D 是组内映射，不是公开网页中的官方分组名称。公开资料只用来核实研究方向、论文与工具边界。

## 当前功能

- 使用项目 Logo 的欢迎页、窗口图标和 Windows 桌面快捷方式图标。
- 52 项任务目录、A/B/C/D 分组过滤与项目详情。
- 每项显示任务类型、阶段、输入、输出、依赖、可信边界与公开依据。
- 52 项共 550 个详细参数字段，按数值、整数、选项、布尔、文件、目录和文本显示默认值、单位、范围、步长、分区与学术说明。
- 52 项各有 4 步“原理—输入—计算/操作—输出—分析边界”结构；14 个内置模型的每次真实运行另保存 5 个带实际参数和指标的计算步骤。
- 14 个内置降阶模型可从 Qt 直接运行；参数快照、参数 SHA-256、运行器、版本、指标、过程、图形和总体分析作为一条实验记录原子保存。
- 参数单位只读；非法数值、错误单位、`NaN`、`Inf`、布尔指标和跨字段运行约束会被拒绝。
- 结果图支持折线、散点、正负柱状图、对称热图和加权网络；图旁显示学术解释与适用边界。
- 屏幕和导出共用同一 Qt 绘制路径；支持高分辨率 PNG、无损 SVG、结构化 JSON 和跨记录 CSV。
- A02 通过 MNE-Python/Matplotlib 从真实 MNE 文件生成多通道 stacked raw、sensor layout、PSD、ERP/ERF 蝶形图与 GFP/RMS、evoked image/joint topomap 或 TFR；EEG、磁强计、梯度计始终分单位展示。兼容矩阵为 `raw_qc=Raw`、`psd=Raw/Epochs`、`evoked=Raw/Epochs/Evoked`、`tfr=Raw/Epochs`。`raw_qc` 直接查看源文件 samples，其余模式才在内存副本上预处理。Raw 分段的 `events_file` 仅接受 `mne.read_events` 可读的 MNE events 文件，留空则使用 `Raw.annotations`；Raw/Epochs 的 `event_id=all` 会显式合并全部可用条件，多条件 Evoked 必须指定精确 condition 名或零基索引；v0.4 不解析任意 TSV/CSV 事件表。
- A02 v0.5 的“EEG 实验播放器”通过独立 QProcess 载入一个真实 MNE Epoch，按采样率播放 0.25×–4×；实验阶段、最多 12 个空间代表通道的真实 µV 波形和全部 EEG 电极的瞬时头皮电位共用一个游标。支持暂停、单采样点步进、重置和试次切换。`ds003626` 同目录 `events.dat` 只有在行数与 Epoch 数完全一致时才绑定条件、方向和 session；新版 CSV 与数据集发布版的旧 N×4 NumPy-pickle 格式均可读取。
- 播放器在紧凑窗口中使用显式纵向滚动保留可视化画布与流程区各自的最低可读高度，不允许两个区域因强制压缩而相互覆盖。
- 头图固定鼻尖朝上。文件没有电极坐标、但通道名兼容 BioSemi 128 时，播放器使用 MNE 标准帽模板并明确标为“非个体数字化坐标”。电极点和额/中央/顶/枕/颞标签只描述头皮采样位置，不能解释为脑区；脑区级展示必须进入 A04 前向/逆向源定位。
- PySide6 负责项目、参数、任务状态和 artifact 索引。A02 v0.4 当前只输出科学 PNG、自包含 MNE HTML 和 JSON manifest；不会保存派生 FIF/HDF5/CSV/TSV/PDF/SVG。源文件和这些输出留在外部目录，`data.json` 只保存引用、哈希、参数和摘要。
- 研究级外部任务只登记依赖与状态，不显示虚假的“运行成功”。
- 本地 JSON 导入/导出；导入前确认并自动保留 `.before-import-时间戳.json`。
- JSON 语法损坏会备份为 `.corrupt-时间戳.json` 后恢复；不支持的 schema 会停止并保留原文件。
- v0.1.6/v0.2.0 数据按项目 ID 幂等补齐目录与缺失参数；已有参数值、记录和自定义非空路径保留，schema 仍为 v1。

## ABCD 任务目录

### A 组：电生理与闭环电刺激（13 项）

| ID | 任务 | 当前能力 |
|---|---|---|
| A01 | 单通道合成 EEG 节律与噪声 | 内置降阶可运行；幅值投影不是 PSD |
| A02 | EEG / MEG 多通道质量控制、频谱与诱发响应 | v0.4 MNE worker + v0.5 EEG 实验播放器；需 `neuro` 可选依赖和真实文件 |
| A03 | 离散脑状态转移降阶预演 | 内置 Markov 状态带、占有率和转移计数；不生成头皮拓扑 |
| A04 | EEG / MEG 前向模型与逆向源定位 | MNE 外部流程已登记，尚未接入执行 |
| A05 | 神经反馈一阶闭环预演 | 内置单向非负控制；目标不得低于初值 |
| A06 | 闭环指令链软件在环 | 协议待实现；具体设备场景归 C 组 |
| A07 | tACS / TES / TI 波形与协议 | 协议模型待实现 |
| A08 | tDCS / tACS / HD-TES 个体电场 | SimNIBS 外部流程 |
| A09 | TES 电极阵列与靶向优化 | SimNIBS 外部优化 |
| A10 | 电时域干涉包络预演 | 内置标量解析模型 |
| A11 | TI 并发 EEG 与多设备同步压力测试 | 论文/设备协议待实现 |
| A12 | TMS-EEG 响应与刺激靶向 | SimNIBS / MNE / TVB 外部流程 |
| A13 | 刺激—脑网络动力学 | TVB / Brian2 独立环境 |

### B 组：神经影像、脑图谱与医学 AI（17 项）

| ID | 任务 | 当前能力 |
|---|---|---|
| B01 | BIDS / fMRI 预处理调度 | fMRIPrep 外部流程 |
| B02 | 脑图谱与 ROI 时序提取 | NiBabel / Nilearn 待接入 |
| B03 | 静态功能连接 | Nilearn 待接入 |
| B04 | CAP 共激活模式 | 内置合成真值状态预演，不执行聚类 |
| B05 | 动态功能连接双 ROI 预演 | 内置有符号滑窗相关；脑状态分析后续 |
| B06 | 个体化功能分区 | Nilearn / Workbench / FreeSurfer 外部流程 |
| B07 | dMRI 纤维追踪与结构连接 | DIPY / MRtrix3 外部流程 |
| B08 | 结构—功能混合分区 | 论文复现待实现 |
| B09 | 四节点疾病传播降阶预演 | 内置固定线性扩散—清除模型 |
| B10 | EEG / fMRI 疾病状态统计分析 | 科学 Python 独立环境 |
| B11 | 疾病分类与分层 | scikit-learn 外部训练流程 |
| B12 | 脑指纹与行为预测 | 纵向数据与方法待接入 |
| B13 | MRI / dMRI / EEG 多模态融合 | 方向占位 |
| B14 | 医学影像分割与生成 | 复现方案待实现，未来独立 GPU 环境 |
| B15 | 脑网络中介与因果候选 | 方法与数据待实现 |
| B16 | 影像—转录组 / 受体空间关联 | 通用扩展候选，待内部确认 |
| B17 | 个体化全脑虚拟患者 | TVB 独立环境 |

B 组包含分析、训练和调度任务，不把所有真实数据工作流误称为物理仿真。

### C 组：视觉诱发脑机接口与设备控制（10 项）

| ID | 任务 | 当前能力 |
|---|---|---|
| C01 | VEP / SSVEP 信号生成与扰动 | 内置降阶可运行 |
| C02 | VEP / SSVEP 离线解码基准 | 内置四类各 6 次平衡投影基线与混淆矩阵 |
| C03 | VEP 伪在线吞吐与时延统计预演 | 输出步长与独立选择周期分开；连续回放待外接 |
| C04 | 视觉刺激频率—帧量化预演 | 内置单频刷新率量化；动态/AR 待外接 |
| C05 | AI 共享控制与命令丢失降阶预演 | 内置一维模型；干预按步骤去重并限制在 100% 内 |
| C06 | 脑控地面移动平台 / 驾驶 | 2D 场景待实现 |
| C07 | 脑控机械臂选择、规划与抓取 | 运动学/URDF 待实现 |
| C08 | 脑控无人机与 IoT 远程控制 | 场景与控制器待实现 |
| C09 | 脑控手外骨骼运动学与安全约束 | 设备规格待实现 |
| C10 | 增量学习、深度网络与 LLM-BMI 复现沙箱 | 方向占位 |

Qt 动画不作为研究级视觉刺激器；真实刺激呈现仍需 PsychoPy/Psychtoolbox、显示器时序与光电二极管验收。内置 C02/C05 也不冒充 FBCCA、TRCA、HMCL、PPO、SAC 或组内专有算法复现。

### D 组：超声、微泡与多物理场神经调控（12 项）

| ID | 任务 | 当前能力 |
|---|---|---|
| D01 | 多微泡双频耦合动力学 | MATLAB 外部短程/20 周期已验证 |
| D02 | 单泡 / 包膜微泡非线性动力学与空化图谱 | 论文复现待实现 |
| D03 | k-Wave 1.4.1 声场传播与聚焦基线 | 外部引擎待接入 |
| D04 | 均匀介质线阵聚焦解析预演 | 个体化经颅、颅骨与相位校正待外接 |
| D05 | 双频声压标量包络预演 | TI-tFUS 空间场与微泡耦合待外接 |
| D06 | BBB 开放 / 空化剂量与安全代理 | 缺实验标定，仅占位 |
| D07 | PROTEUS 造影超声 / 超分辨成像仿真 | 外部环境待接入 |
| D08 | 超声热效应、消融与微泡溶栓 | 多物理场与实验标定待实现 |
| D09 | 换能器设计与三维声场扫描数字孪生 | 外部场与测量导入待接入 |
| D10 | 无创声遗传多尺度模型 | 方向占位 |
| D11 | 闭环经颅声—磁刺激控制孪生 | 专利方向占位 |
| D12 | 超声脑机接口闭环系统 | 方向占位 |

PROTEUS 是造影超声（CEUS）模拟器，链路是血流 → 微泡轨迹 → 声传播 → 非线性散射，不是通用经颅聚焦超声模块。D07 必须使用独立 k-Wave 1.3 环境；不得用 D03 的 k-Wave 1.4.1 静默替换。未核实的“磁热”方向不进入目录；D11 仅保留有公开依据的声—磁闭环占位。

## 状态含义

- `内置降阶可运行`：NLabSim 自带、确定性、教学/参数预演级模型。
- `外部短程/20 周期已验证`：只适用于现有 D01 MATLAB 验收，不外推到长程或实验物理有效性。
- `外部引擎已登记/待接入`：NLabSim 记录任务与依赖，但尚未启动研究级引擎。
- `独立环境已登记/待接入`：已登记 Python/CPU/GPU 环境，尚未安装到项目隔离环境或接入执行。
- `协议模型待实现`：方向成立，但具体参数、数据或设备协议尚未定义为 runner。
- `论文复现待实现`：有论文方向，缺少完整代码、数据、场景或逐项验证。
- `方向占位（缺代码/数据/协议）`：只登记接口和边界，绝不显示运行成功。

## 本地运行

```powershell
py -3.11 -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -e .
& .\.venv\Scripts\python.exe -m nlabsim
```

要运行 A02 真实 EEG/MEG 分析或 EEG 实验播放器，改用：

```powershell
& .\.venv\Scripts\python.exe -m pip install -e ".[neuro]"
```

## 验证

```powershell
& .\.venv\Scripts\python.exe -m unittest discover -s tests -v
& .\.venv\Scripts\python.exe -m compileall -q nlabsim tests scripts
$env:QT_QPA_PLATFORM = 'offscreen'
& .\.venv\Scripts\python.exe scripts\qt_smoke.py
```

验证必须覆盖 52 项目录、550 个参数、77 个可视化规格和 208 个静态流程。当前基础套件为 92 项；Qt 冒烟继续验证内置图。A02 另以真实或受跟踪测试 FIF 验证 MNE worker、播放器事件绑定、鼻尖朝上几何、分类型图形、artifact manifest 和失败不写入语义。

## 数据与安全边界

- 默认数据：`%LOCALAPPDATA%\NLabSim\data.json`。
- EEG 播放 payload 只存在于当前界面和系统临时目录，后台完成或失败后清理，不写入 `data.json`，也不改写源 FIF/`events.dat`。
- JSON 保存参数、少量下采样绘图数据、结论、学术分析、流程和来源信息。大型源 `.fif`、`.h5`、`.mat`、NIfTI、声场矩阵、模型权重、视频和缓存继续放在项目目录，只由路径与 SHA-256 引用；A02 v0.4 的新增输出严格限于 PNG、自包含 HTML 和 JSON manifest。
- 内置模型不用于患者诊断、疗效判断、BBB 是否开放或安全剂量决策。
- EEG/VEP runner 检查 Nyquist；干涉模型处理同频相位；内置计算设工作量上限，避免极端参数长期冻结 GUI。
- Qt 图支持正负值，同名不同单位的指标不会混在同一序列；跨记录连线和散点会明确提醒它们不自动构成连续过程、显著性或因果证据。
- 14 个内置降阶模型继续使用轻量 Qt 图。A02 的真实多通道 M/EEG 图使用 MNE/Matplotlib 的领域原生绘图；A04、SimNIBS、NIfTI、三维声场和视频等仍须等对应执行适配器真实接入后才能展示结果。
- 后续外部适配器应使用 Qt `QProcess`、固定入口脚本和参数白名单，并保留日志、取消、超时与结果哈希。

## 公开方向依据

- [闫天翼教师页](https://smt.bit.edu.cn/szdw/jsml/bssds/fbd58ee1889c4dc684a1023842e0f389.htm)
- [裴广盈教师页](https://smt.bit.edu.cn/szdw/jsml/sssds/d1844a93e8204bc4bdc6467d38cf7105.htm)
- [刘田田教师页](https://smt.bit.edu.cn/szdw/jsml/bssds/36696ee6b577417d90af896d09a96152.htm)
- [索鼎杰教师页](https://smt.bit.edu.cn/szdw/jsml/bssds/ab6f75b02c234182baa8d56976578afd.htm)
- [PROTEUS 官方仓库](https://github.com/PROTEUS-SIM/PROTEUS)
- [k-Wave 1.4.1](https://www.mathworks.com/matlabcentral/fileexchange/120178-k-wave)
- [MNE-Python：M/EEG 分析总览](https://mne.tools/stable/auto_tutorials/intro/10_overview.html)
- [MNE-Python：Raw 波形、PSD 与传感器布局](https://mne.tools/stable/auto_tutorials/raw/40_visualize_raw.html)
- [MNE-Python：传感器空间时频分析](https://mne.tools/stable/auto_tutorials/time-freq/20_sensors_time_frequency.html)
- [MNE-Python：前向模型](https://mne.tools/stable/auto_tutorials/forward/30_forward.html)
- [OpenNeuro ds003626](https://openneuro.org/datasets/ds003626)
- [ds003626 官方代码与下载工具](https://github.com/N-Nieto/Inner_Speech_Dataset)
- [Thinking out loud 数据论文](https://doi.org/10.1038/s41597-022-01147-2)

每个项目的具体公开依据可在 NLabSim 项目详情中打开。
