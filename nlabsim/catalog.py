from __future__ import annotations

from copy import deepcopy
from typing import Any

from .experiment_specs import experiment_spec
from .experiment_workflows import experiment_workflow


GROUP_TITLES = {
    "A": "电生理与闭环电刺激",
    "B": "神经影像、脑图谱与医学 AI",
    "C": "视觉诱发脑机接口与设备控制",
    "D": "超声、微泡与多物理场神经调控",
}


def _parameter(name: str, value: str, unit: str) -> dict[str, str]:
    return {"name": name, "value": value, "unit": unit}


def _evidence_level(url: str) -> str:
    if "smt.bit.edu.cn/szdw/" in url:
        return "教师主页公开方向（不证明 ABCD 组名）"
    if "smt.bit.edu.cn/kjdt/" in url:
        return "校方公开报道"
    tool_markers = (
        "mne.tools", "pycrostates", "simnibs", "idossha.github.io", "thevirtualbrain",
        "fmriprep", "nilearn", "dipy", "conn-toolbox", "moabb", "labstreaminglayer",
        "psychopy", "mathworks.com", "PROTEUS-SIM", "neuromaps",
    )
    if any(marker in url for marker in tool_markers):
        return "通用工具或方法文档"
    return "论文或出版物记录"


def _entry(
    code: str,
    project_id: str,
    name: str,
    engine: str,
    status: str,
    summary: str,
    *,
    job_type: str,
    run_mode: str,
    fidelity: str,
    phase: str,
    inputs: str,
    outputs: str,
    requirements: str,
    evidence: str,
    additional_evidence: tuple[str, ...] = (),
    runner: str = "",
    source_path: str = "",
    parameters: list[dict[str, str]] | None = None,
    records: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    group = code[0]
    detail = experiment_spec(code)
    workflow = experiment_workflow(code)
    supplied_parameters = parameters or []
    specs_by_name = {spec["name"]: spec for spec in detail["parameters"]}
    for parameter in supplied_parameters:
        spec = specs_by_name.get(parameter["name"])
        if spec is None or (parameter["value"], parameter["unit"]) != (
            spec["value"],
            spec["unit"],
        ):
            raise ValueError(f"{code} 的既有参数与详细规格不一致：{parameter['name']}")
    configured_parameters = [
        {"name": spec["name"], "value": spec["value"], "unit": spec["unit"]}
        for spec in detail["parameters"]
    ]
    return {
        "code": code,
        "group": group,
        "group_title": GROUP_TITLES[group],
        "job_type": job_type,
        "run_mode": run_mode,
        "fidelity": fidelity,
        "phase": phase,
        "inputs": inputs,
        "outputs": outputs,
        "requirements": requirements,
        "evidence": evidence,
        "evidence_level": _evidence_level(evidence),
        "additional_evidence": list(additional_evidence),
        "runner": runner,
        "parameter_specs": detail["parameters"],
        "visualizations": detail["visualizations"],
        "workflow": workflow,
        "project": {
            "id": project_id,
            "name": name,
            "engine": engine,
            "status": status,
            "summary": summary,
            "source_path": source_path,
            "parameters": configured_parameters,
            "records": records or [],
        },
    }


YAN_PROFILE = "https://smt.bit.edu.cn/szdw/jsml/bssds/fbd58ee1889c4dc684a1023842e0f389.htm"
PEI_PROFILE = "https://smt.bit.edu.cn/szdw/jsml/sssds/d1844a93e8204bc4bdc6467d38cf7105.htm"
LIU_PROFILE = "https://smt.bit.edu.cn/szdw/jsml/bssds/36696ee6b577417d90af896d09a96152.htm"
SUO_PROFILE = "https://smt.bit.edu.cn/szdw/jsml/bssds/ab6f75b02c234182baa8d56976578afd.htm"


CATALOG: list[dict[str, Any]] = [
    _entry(
        "A01",
        "a01-synthetic-eeg",
        "单通道合成 EEG 节律与噪声",
        "NLabSim 标准库",
        "内置降阶可运行",
        "生成一条由 α/β 正弦分量与高斯噪声组成的单通道序列，用于离散采样和指定频率幅值投影的算法冒烟。",
        job_type="仿真",
        run_mode="builtin",
        fidelity="单通道降阶信号模型；无导联阵列、传感器空间、体积传导或 PSD 估计",
        phase="v0.2 内置",
        inputs="采样率、时长、α/β 频率与幅值、噪声、随机种子",
        outputs="单通道时序、样本数、RMS、峰峰值与离散正弦/余弦投影恢复的 α/β 幅值",
        requirements="Python 标准库；真实多通道 M/EEG 分析归 A02",
        evidence="https://mne.tools/stable/auto_tutorials/simulation/10_array_objs.html",
        runner="synthetic_eeg",
        parameters=[
            _parameter("duration", "4", "s"),
            _parameter("sample_rate", "250", "Hz"),
            _parameter("alpha_frequency", "10", "Hz"),
            _parameter("alpha_amplitude", "12", "μV"),
            _parameter("beta_frequency", "20", "Hz"),
            _parameter("beta_amplitude", "5", "μV"),
            _parameter("noise", "3", "μV"),
            _parameter("seed", "2026", "整数"),
        ],
    ),
    _entry(
        "A02", "a02-eeg-state-analysis", "EEG / MEG 多通道质量控制、频谱与诱发响应", "MNE-Python / Matplotlib",
        "可运行（需 neuro 可选依赖与真实文件）", "从真实 MNE 文件生成按 EEG、磁强计和梯度计分开的多通道 QC、PSD、ERP/ERF 与时频 PNG，并汇总为自包含 MNE HTML 和 JSON manifest；兼容矩阵为 raw_qc=Raw、psd=Raw/Epochs、evoked=Raw/Epochs/Evoked、tfr=Raw/Epochs。",
        job_type="分析", run_mode="environment", fidelity="真实文件驱动的 M/EEG 传感器空间分析；输出质量取决于源数据、通道信息、事件和参数，不能由示例数据替代", phase="v0.4 可运行 MNE worker",
        inputs="真实 MNE 可读 Raw/Epochs/Evoked 文件；Raw 分段只接受 MNE events 文件或源 Raw.annotations；另含通道选择和分析参数；raw_qc 直接显示源 samples", outputs="当前输出为分类型科学 PNG、自包含 MNE HTML 和 JSON manifest；不保存派生 FIF/HDF5/CSV/TSV/PDF/SVG",
        requirements="安装 neuro 可选依赖（MNE-Python/Matplotlib）；提供真实可读 M/EEG 文件；EEG、mag、grad 分开缩放和汇总；PNG/HTML/JSON 以外部 artifact 路径与哈希登记",
        evidence="https://mne.tools/stable/auto_tutorials/intro/10_overview.html",
        additional_evidence=(
            "https://mne.tools/stable/auto_tutorials/raw/40_visualize_raw.html",
            "https://mne.tools/stable/auto_tutorials/time-freq/20_sensors_time_frequency.html",
            "https://mne.tools/stable/generated/mne.Evoked.html",
        ),
    ),
    _entry(
        "A03", "a03-eeg-microstates", "离散脑状态转移降阶预演", "NLabSim Markov 预演",
        "内置降阶可运行", "用有限状态链生成状态序列、占有率和转移计数；不从 M/EEG 拟合微状态，也不产生头皮拓扑。",
        job_type="仿真", run_mode="builtin", fidelity="合成 Markov 状态序列；不生成、识别或连接真实 EEG 微状态拓扑", phase="v0.2 内置",
        inputs="状态数、样本步数、自保持概率、随机种子", outputs="生成状态带、各状态占有率、状态间转移计数、转换率、平均驻留与占有熵",
        requirements="Python 标准库；真实 M/EEG 数据结构和传感器分析归 A02", evidence="https://mne.tools/stable/auto_tutorials/raw/10_raw_overview.html",
        runner="microstate_markov",
        parameters=[
            _parameter("state_count", "4", "个"), _parameter("steps", "1000", "samples"),
            _parameter("self_transition", "0.92", "比例"), _parameter("seed", "2026", "整数"),
        ],
    ),
    _entry(
        "A04", "a04-eeg-source-localization", "EEG / MEG 前向模型与逆向源定位", "MNE-Python",
        "MNE 适配器已登记/待接入", "按 EEG、MEG 或联合模态建立 forward solution，并在显式噪声协方差、数据秩和坐标变换下运行最小范数或波束形成逆解。",
        job_type="仿真/分析", run_mode="environment", fidelity="真实文件驱动的 MNE 前向/逆向工作流；当前仅登记适配器契约", phase="v0.4 MNE 适配器",
        inputs="M/EEG Info 或 Evoked、head↔MRI trans、BEM、源空间、噪声协方差、rank 与逆解参数", outputs="forward solution/lead field、白化 QC、源时序/源空间图、定位误差与不确定性",
        requirements="独立 MNE-Python 环境；个体化需 MRI/FreeSurfer 结果、传感器位置与可靠配准；联合模态须正确白化",
        evidence="https://mne.tools/stable/auto_tutorials/forward/30_forward.html",
        additional_evidence=(
            "https://mne.tools/stable/auto_tutorials/inverse/30_mne_dspm_loreta.html",
            "https://mne.tools/stable/generated/mne.minimum_norm.make_inverse_operator.html",
            "https://mne.tools/stable/generated/mne.compute_rank.html",
        ),
    ),
    _entry(
        "A05", "a05-neurofeedback-twin", "神经反馈一阶闭环预演", "NLabSim 标准库；真在线接 MNE-LSL",
        "内置降阶可运行", "模拟特征—阈值—刺激控制闭环的收敛、刺激负荷和稳态误差。",
        job_type="仿真", run_mode="builtin", fidelity="单向非负一阶控制，target 必须不低于 initial；不代表生理疗效", phase="v0.2 内置",
        inputs="不低于初值的目标、初值、控制增益、响应、衰减、最大刺激、步数", outputs="终值误差、平均刺激、是否/首次进入容差、超调",
        requirements="Python 标准库；在线回放以后接 MNE-LSL", evidence="https://mne.tools/mne-lsl/stable/generated/tutorials/00_introduction.html",
        runner="closed_loop",
        parameters=[
            _parameter("target", "1.0", "a.u."), _parameter("initial", "0.2", "a.u."),
            _parameter("gain", "0.8", "比例"), _parameter("response", "0.15", "比例/step"),
            _parameter("decay", "0.03", "比例/step"), _parameter("max_stimulation", "2.0", "a.u."),
            _parameter("steps", "120", "steps"),
        ],
    ),
    _entry(
        "A06", "a06-bci-software-in-loop", "闭环指令链软件在环（设备场景归 C 组）", "Python / Qt 状态机 / MNE",
        "协议模型待实现", "以模态无关状态机压力测试解码命令、置信度、任务状态、丢包与延迟。",
        job_type="仿真", run_mode="planned", fidelity="A 组只保留闭环链路；机器人/无人机场景在 C 组", phase="第二阶段",
        inputs="解码命令、置信度、任务状态、延迟与丢包", outputs="完成率、误动作、拒识、急停与延迟",
        requirements="回放数据；硬件协议单独验收", evidence=YAN_PROFILE,
    ),
    _entry(
        "A07", "a07-tes-waveform", "tACS / TES / TI 波形与协议", "Python / SciPy",
        "协议模型待实现", "生成多通道刺激波形、ramp、burst、trigger，并核查幅频相位与占空比。",
        job_type="仿真", run_mode="planned", fidelity="尚无内置 runner；协议级，不计算个体头模电场", phase="第二阶段",
        inputs="幅值、频率、相位、ramp、burst、trigger", outputs="波形、FFT、相位差、占空与同步误差",
        requirements="独立 SciPy 环境；真实设备需示波器验收", evidence=PEI_PROFILE,
    ),
    _entry(
        "A08", "a08-simnibs-electric-field", "tDCS / tACS / HD-TES 个体电场", "SimNIBS 4.6",
        "外部引擎已登记/待接入", "由个体 T1/T2 头模计算 TES 电场、ROI 强度、方向、热点与靶向性。",
        job_type="仿真", run_mode="external", fidelity="研究级 FEM 外部引擎", phase="首版适配器",
        inputs="T1/T2、头模、电极、导电率与电流", outputs="三维电场、ROI 指标、热点与靶向性",
        requirements="独立 SimNIBS 安装", evidence="https://simnibs.github.io/simnibs/",
    ),
    _entry(
        "A09", "a09-tes-array-optimization", "TES 电极阵列与靶向优化", "SimNIBS TDCS / TesFlex optimization",
        "外部引擎已登记/待接入", "在电流和避让约束下搜索电极位置与通道电流分配。",
        job_type="仿真/优化", run_mode="external", fidelity="研究级外部优化", phase="后续",
        inputs="个体头模、目标区、避让区与电流限制", outputs="电极布局、电流、焦点性与覆盖率",
        requirements="SimNIBS 个体头模", evidence="https://simnibs.github.io/simnibs/",
    ),
    _entry(
        "A10", "a10-ti-envelope", "电时域干涉包络预演", "NLabSim 标准库；个体场接 SimNIBS / TI-Toolbox",
        "内置降阶可运行", "计算两路高频电场的拍频、包络范围和调制度；不代替矢量 FEM。",
        job_type="仿真", run_mode="builtin", fidelity="标量解析包络", phase="v0.2 内置",
        inputs="两路载频、场幅、相位", outputs="拍频、中心频率、最大/最小包络、调制度与首次峰值时刻",
        requirements="Python 标准库；个体化另接 SimNIBS/TI-Toolbox", evidence="https://idossha.github.io/TI-Toolbox/",
        runner="interference_envelope",
        parameters=[
            _parameter("frequency_1", "2000", "Hz"), _parameter("frequency_2", "2010", "Hz"),
            _parameter("field_1", "0.8", "V/m"), _parameter("field_2", "0.7", "V/m"),
            _parameter("phase_offset", "0", "degree"),
        ],
    ),
    _entry(
        "A11", "a11-ti-eeg-sync-stress", "TI 并发 EEG 与多设备同步压力测试", "MNE / MNE-LSL / SciPy",
        "论文复现待实现", "注入串扰、载频泄漏、时钟抖动和丢触发，评估滤波与同步链路。",
        job_type="仿真/测试", run_mode="planned", fidelity="需论文协议和设备测量交叉验证", phase="第二阶段",
        inputs="干净 EEG、刺激、滤波、串扰、抖动与触发", outputs="PSD 相似、伪迹抑制、泄漏、隔离与同步误差",
        requirements="MNE/MNE-LSL；真实设备和盐水模体", evidence="https://ieeexplore.ieee.org/document/11538172/",
    ),
    _entry(
        "A12", "a12-tms-eeg", "TMS-EEG 响应与刺激靶向", "SimNIBS / MNE / TVB",
        "外部引擎已登记/待接入", "联合 TMS 场、EEG 头模和网络传播，分析 TEP 与源响应。",
        job_type="仿真/分析", run_mode="external", fidelity="研究级混合外部模型", phase="后续",
        inputs="TMS 场、EEG 头模与连接网络", outputs="TEP、源响应、传播与靶点场强",
        requirements="SimNIBS、MNE；可选 TVB", evidence=PEI_PROFILE,
    ),
    _entry(
        "A13", "a13-stimulation-network-dynamics", "刺激—脑网络动力学", "The Virtual Brain / Brian2",
        "独立环境已登记/待接入", "把结构连接、神经质量模型与外加刺激耦合，模拟 EEG/BOLD 和状态转换。",
        job_type="仿真", run_mode="environment", fidelity="独立高级环境", phase="后续",
        inputs="结构连接、局部模型、电场耦合与刺激", outputs="节律、放电率、EEG/BOLD 与状态",
        requirements="独立 TVB 或 Brian2 环境", evidence="https://docs.thevirtualbrain.org/",
    ),

    _entry(
        "B01", "b01-fmriprep", "BIDS / fMRI 预处理调度", "fMRIPrep",
        "外部引擎已登记/待接入", "调度 BIDS 结构像、BOLD 和 fieldmap 预处理，并收集配准、运动与 confounds QC。",
        job_type="调度", run_mode="external", fidelity="研究级容器工作流", phase="第二阶段",
        inputs="BIDS T1w、BOLD、fieldmap", outputs="预处理影像、confounds、配准与运动 QC",
        requirements="Docker/WSL2 与 fMRIPrep", evidence="https://fmriprep.org/",
    ),
    _entry(
        "B02", "b02-atlas-roi", "脑图谱与 ROI 时序提取", "NiBabel / Nilearn",
        "独立环境已登记/待接入", "从 NIfTI/CIFTI 和图谱提取 ROI 时序，并检查覆盖率与缺失区。",
        job_type="分析", run_mode="environment", fidelity="研究级 Python 工作流", phase="首版适配器",
        inputs="NIfTI/CIFTI、图谱、confounds", outputs="ROI 时序、覆盖率、缺失区与 QC",
        requirements="独立 NiBabel/Nilearn 环境", evidence="https://nilearn.github.io/dev/connectivity/index.html",
    ),
    _entry(
        "B03", "b03-static-connectivity", "静态功能连接", "Nilearn",
        "独立环境已登记/待接入", "计算 correlation、partial correlation、precision 和 tangent connectome。",
        job_type="分析", run_mode="environment", fidelity="研究级 Python 工作流", phase="首版适配器",
        inputs="ROI 时序", outputs="连接矩阵与 QC", requirements="Nilearn",
        evidence="https://nilearn.github.io/dev/connectivity/index.html",
    ),
    _entry(
        "B04", "b04-cap", "CAP 共激活模式", "NLabSim 合成预演；研究级接 Nilearn / scikit-learn",
        "内置降阶可运行", "用已知真值的合成多脑区状态预演占有、转换与真值分离度；不执行聚类。",
        job_type="仿真", run_mode="builtin", fidelity="合成 CAP 真值状态模型，不替代真实 fMRI 聚类", phase="v0.2 内置；真实数据最高优先",
        inputs="帧数、脑区数、状态数、持续概率、噪声、随机种子", outputs="占有熵、转换率、平均驻留、状态分离比",
        requirements="Python 标准库；真实 CAP 另接 NumPy/scikit-learn", evidence="https://smt.bit.edu.cn/kjdt/6214fa5e6e19483d85fada54835b1fe9.htm",
        runner="cap_states",
        parameters=[
            _parameter("frames", "360", "frames"), _parameter("regions", "6", "个"),
            _parameter("state_count", "3", "个"), _parameter("persistence", "0.90", "比例"),
            _parameter("noise", "0.20", "a.u."), _parameter("seed", "2026", "整数"),
        ],
    ),
    _entry(
        "B05", "b05-dynamic-connectivity", "动态功能连接双 ROI 预演（脑状态分析后续）", "NLabSim 合成预演；研究级接 CONN / Nilearn",
        "内置降阶可运行", "生成耦合随时间变化的双 ROI 信号并计算滑窗相关与变异。",
        job_type="仿真", run_mode="builtin", fidelity="双 ROI 滑窗降阶模型，保留 Pearson 相关正负号", phase="v0.2 内置",
        inputs="采样点、窗长、步长、基础耦合、调制幅度、噪声、种子", outputs="窗口数、有符号平均/最大/最小相关与动态变异",
        requirements="Python 标准库；真实数据以 Nilearn 为主，CONN 为可选 MATLAB 路线", evidence="https://web.conn-toolbox.org/fmri-methods/connectivity-measures/dynamic-connectivity",
        runner="dynamic_connectivity",
        parameters=[
            _parameter("samples", "600", "samples"), _parameter("window", "80", "samples"),
            _parameter("step", "20", "samples"), _parameter("base_coupling", "0.45", "比例"),
            _parameter("modulation", "0.35", "比例"), _parameter("noise", "0.30", "a.u."),
            _parameter("seed", "2026", "整数"),
        ],
    ),
    _entry(
        "B06", "b06-personal-parcellation", "个体化功能分区", "Nilearn / Workbench / FreeSurfer",
        "外部引擎已登记/待接入", "由个体 rs-fMRI 与群体模板生成分区边界，并评估同质性、Dice 与重测信度。",
        job_type="分析", run_mode="external", fidelity="研究级外部数据流程", phase="第二阶段",
        inputs="个体 rs-fMRI、群体模板与皮层表面", outputs="标签图、边界、同质性、Dice 与信度",
        requirements="Nilearn；表面流程需 Workbench/FreeSurfer", evidence=LIU_PROFILE,
    ),
    _entry(
        "B07", "b07-dmri-tractography", "dMRI 纤维追踪与结构连接", "DIPY / MRtrix3",
        "外部引擎已登记/待接入", "由 DWI、bval/bvec 和图谱生成 tractogram、扩散指标及结构连接。",
        job_type="分析", run_mode="external", fidelity="研究级外部工作流", phase="第二阶段",
        inputs="DWI、bval/bvec、T1 与图谱", outputs="tractogram、FA/MD 与结构连接矩阵",
        requirements="DIPY 或 MRtrix3", evidence="https://docs.dipy.org/dev/examples_built/fiber_tracking/tracking_introduction_eudx_1.html",
    ),
    _entry(
        "B08", "b08-hybrid-parcellation", "结构—功能混合分区", "DIPY / MRtrix / Nilearn / scikit-learn",
        "论文复现待实现", "联合结构与功能连接对目标核团或皮层进行多模态细分。",
        job_type="分析", run_mode="planned", fidelity="需 HPP 数据与方法复现", phase="后续",
        inputs="结构连接、功能连接与目标 mask", outputs="子区、梯度、同质性、重现性与行为预测",
        requirements="多模态影像与方法复现", evidence="https://link.springer.com/article/10.1186/s12916-026-04919-4",
    ),
    _entry(
        "B09", "b09-network-topology", "四节点疾病传播降阶预演", "NLabSim 标准库；真实网络接 NetworkX / bctpy",
        "内置降阶可运行", "在小型连接图上模拟网络扩散与清除，输出传播负荷和空间离散度。",
        job_type="仿真", run_mode="builtin", fidelity="固定线性四节点扩散—清除模型，不计算网络拓扑指标", phase="v0.2 内置",
        inputs="每 step 扩散率、每 step 清除率、步数与初始负荷", outputs="总负荷、离散度、峰值节点、传播比例",
        requirements="Python 标准库；真实 connectome 接 NetworkX/bctpy", evidence=LIU_PROFILE,
        runner="network_diffusion",
        parameters=[
            _parameter("diffusion", "0.08", "比例/step"), _parameter("clearance", "0.015", "比例/step"),
            _parameter("steps", "120", "steps"), _parameter("initial_burden", "1.0", "a.u."),
        ],
    ),
    _entry(
        "B10", "b10-disease-state", "EEG / fMRI 疾病状态统计分析", "MNE / Pycrostates / Nilearn / statsmodels",
        "独立环境已登记/待接入", "比较微状态、连接和临床协变量在疾病阶段间的差异与转换。",
        job_type="分析", run_mode="environment", fidelity="队列统计工作流", phase="首版适配器",
        inputs="微状态、连接、标签与协变量", outputs="组间差异、阶段、转换、效应量",
        requirements="独立科学 Python 环境", evidence=LIU_PROFILE,
    ),
    _entry(
        "B11", "b11-disease-classification", "疾病分类与分层", "scikit-learn；可选 XGBoost",
        "独立环境已登记/待接入", "运行嵌套交叉验证、校准、混淆矩阵与解释性分析，避免数据泄漏。",
        job_type="训练", run_mode="environment", fidelity="研究级机器学习工作流", phase="首版适配器",
        inputs="连接/影像特征、临床标签与协变量", outputs="AUC、校准、混淆矩阵与解释性",
        requirements="scikit-learn；独立环境", evidence=LIU_PROFILE,
    ),
    _entry(
        "B12", "b12-connectome-fingerprint", "脑指纹与行为预测", "NumPy / scikit-learn",
        "论文复现待实现", "评估个体 connectome 识别率、行为预测相关和跨会话稳定性。",
        job_type="分析/训练", run_mode="planned", fidelity="需纵向个体数据", phase="第二阶段",
        inputs="个体 connectome、行为与量表", outputs="识别率、预测相关与稳定性",
        requirements="重复扫描与独立验证集", evidence=YAN_PROFILE,
    ),
    _entry(
        "B13", "b13-multimodal-fusion", "MRI / dMRI / EEG 多模态融合", "scikit-learn / PyTorch / MONAI",
        "方向占位（缺代码/数据/协议）", "学习共享和模态特异表示，用于诊断、分层与机制分析。",
        job_type="训练", run_mode="planned", fidelity="需数据治理与基线定义", phase="后续",
        inputs="MRI、dMRI、EEG、人口学与量表", outputs="融合表示、诊断与分层指标",
        requirements="独立 CPU/GPU 环境", evidence=LIU_PROFILE,
    ),
    _entry(
        "B14", "b14-medical-image-ai", "医学影像分割与生成", "MONAI / PyTorch",
        "方向占位（缺代码/数据/协议）", "覆盖 MRI 分割、跨模态合成与生成质量评估，不在核心 venv 安装 GPU 栈。",
        job_type="训练", run_mode="planned", fidelity="分割/生成方向已公开，但本地代码、数据和复现方案未接入", phase="后续",
        inputs="MRI、标注与跨模态图像", outputs="分割/合成结果、Dice、HD95 与生成质量",
        requirements="独立 MONAI/PyTorch GPU 环境", evidence="https://pure.bit.edu.cn/zh/publications/hmda-a-hybrid-model-with-multi-scale-deformable-attention-for-med/",
        additional_evidence=("https://pure.bit.edu.cn/en/publications/cascaded-diffusion-model-and-segment-anything-model-for-medical-i/",),
    ),
    _entry(
        "B15", "b15-network-mediation", "脑网络中介与因果候选", "statsmodels / semopy",
        "方向占位（缺代码/数据/协议）", "估计中介路径和间接效应；观察性结果只称因果候选，不宣称因果。",
        job_type="分析", run_mode="planned", fidelity="统计候选模型", phase="后续",
        inputs="网络特征、状态、行为与量表", outputs="路径、间接效应与置信区间",
        requirements="预注册模型与外部验证", evidence=LIU_PROFILE,
    ),
    _entry(
        "B16", "b16-imaging-transcriptomics", "影像—转录组 / 受体空间关联", "abagen / neuromaps / Nilearn",
        "方向占位（缺代码/数据/协议）", "将疾病脑图与 AHBA 或受体图谱关联，并使用空间 null 控制自相关。",
        job_type="分析", run_mode="planned", fidelity="通用扩展候选；缺直接组内论文或内部确认", phase="后续",
        inputs="疾病脑图、AHBA/受体图谱", outputs="PLS、spin/null 检验与富集",
        requirements="公开图谱与独立 Python 环境", evidence="https://neuromaps-main.readthedocs.io/en/latest/",
    ),
    _entry(
        "B17", "b17-virtual-patient", "个体化全脑虚拟患者", "The Virtual Brain",
        "独立环境已登记/待接入", "由个体结构连接和分区构建神经质量模型，模拟 EEG/BOLD 与干预响应。",
        job_type="仿真", run_mode="environment", fidelity="研究级外部引擎方向；未接入、未个体校准，不能预测患者疗效", phase="后续",
        inputs="结构连接、分区与局部动力学参数", outputs="模拟 EEG/BOLD、病理状态与干预响应",
        requirements="独立 TVB 环境", evidence="https://docs.thevirtualbrain.org/",
    ),

    _entry(
        "C01", "c01-vep-synthesis", "VEP / SSVEP 信号生成与扰动", "NLabSim 标准库；研究级可接 MNE",
        "内置降阶可运行", "生成基频、谐波和噪声组成的视觉诱发信号，作为解码器测试输入。",
        job_type="仿真", run_mode="builtin", fidelity="算法测试信号，不代表真实脑源", phase="v0.2 内置",
        inputs="频率、谐波、采样率、窗长、SNR 与随机种子", outputs="RMS、峰峰值、基频/二次谐波幅值与估计 SNR",
        requirements="Python 标准库", evidence="https://mne.tools/stable/auto_examples/simulation/source_simulator.html",
        runner="vep_signal",
        parameters=[
            _parameter("frequency", "10", "Hz"), _parameter("harmonic_ratio", "0.35", "比例"),
            _parameter("sample_rate", "250", "Hz"), _parameter("duration", "4", "s"),
            _parameter("signal_amplitude", "10", "μV"), _parameter("noise", "3", "μV"),
            _parameter("seed", "2026", "整数"),
        ],
    ),
    _entry(
        "C02", "c02-vep-decoder", "VEP / SSVEP 离线解码基准", "NLabSim 单频正交投影；后续 CCA / FBCCA / TRCA",
        "内置降阶可运行", "在合成信号上运行候选频率功率基线，输出解码、边际和 ITR。",
        job_type="仿真/分析", run_mode="builtin", fidelity="单通道正弦/余弦投影冒烟基线，非组内专有算法", phase="v0.2 内置",
        inputs="目标/候选频率、采样率、窗长、幅值、噪声、类别数、种子", outputs="试次数、正确率、平均功率边际与理论 ITR",
        requirements="Python 标准库；研究级另接 SSVEP Analysis Toolbox/MOABB", evidence="https://moabb.neurotechx.com/docs/auto_examples/paradigm_examples/plot_within_session_ssvep.html",
        runner="vep_decoder",
        parameters=[
            _parameter("target_frequency", "10", "Hz"), _parameter("candidate_1", "8", "Hz"),
            _parameter("candidate_2", "10", "Hz"), _parameter("candidate_3", "12", "Hz"),
            _parameter("candidate_4", "15", "Hz"), _parameter("sample_rate", "250", "Hz"),
            _parameter("duration", "3", "s"), _parameter("signal_amplitude", "10", "μV"),
            _parameter("noise", "4", "μV"), _parameter("seed", "2026", "整数"),
        ],
    ),
    _entry(
        "C03", "c03-vep-stream", "VEP 伪在线吞吐与时延统计预演", "NLabSim 代数模型；连续回放接 pylsl",
        "内置降阶可运行", "由给定准确率、拒识率、窗口、步长、处理时延和丢包率估算命令吞吐。",
        job_type="仿真", run_mode="builtin", fidelity="代数统计模型，无连续 EEG 解码、回放或自适应校准", phase="v0.2 内置；连续回放后续",
        inputs="类别、准确率、拒识、窗长、步长、处理时延、丢包", outputs="接受后准确率、接受/正确命令率、有效 ITR、端到端延迟",
        requirements="Python 标准库；真实采集需 LSL/EEG 设备", evidence="https://github.com/labstreaminglayer/pylsl",
        runner="online_bci",
        parameters=[
            _parameter("classes", "4", "个"), _parameter("accuracy", "0.88", "比例"),
            _parameter("rejection", "0.08", "比例"), _parameter("window", "2.0", "s"),
            _parameter("step", "0.5", "s"), _parameter("processing_latency", "80", "ms"),
            _parameter("packet_loss", "0.02", "比例"),
        ],
    ),
    _entry(
        "C04", "c04-stimulus-planner", "视觉刺激频率—帧量化预演（动态 / AR 待外接）", "NLabSim 帧量化；实验呈现待接 PsychoPy/Psychtoolbox",
        "内置降阶可运行", "检查单一请求频率在刷新率下的整数半周期帧、实际频率和量化误差。",
        job_type="仿真/规划", run_mode="builtin", fidelity="不含动态场景锚定、AR、相位编码、实际帧序列或显示器实测", phase="v0.2 内置",
        inputs="刷新率、请求频率、时长、估计掉帧率", outputs="半周期帧数、实际频率、频误差、计划周期与有效周期",
        requirements="Python 标准库；研究级需 PsychoPy 和光电二极管", evidence="https://psychopy.org/coder/codeStimuli.html",
        runner="stimulus_frames",
        parameters=[
            _parameter("refresh_rate", "60", "Hz"), _parameter("requested_frequency", "10", "Hz"),
            _parameter("duration", "30", "s"), _parameter("dropped_frames", "0.002", "比例"),
        ],
    ),
    _entry(
        "C05", "c05-shared-autonomy", "AI 共享控制与命令丢失降阶预演", "NLabSim 标准库；后续 Gymnasium / RL",
        "内置降阶可运行", "融合带噪 BCI 控制和自主控制，模拟一维目标收敛、命令丢失与干预。",
        job_type="仿真", run_mode="builtin", fidelity="不含时延、抖动、TTL 或网络队列，非 HMCL/PPO/SAC 复现", phase="v0.2 内置",
        inputs="初始距离、共享权重、BCI 噪声、自主增益、命令丢失概率、步数、种子", outputs="最终误差、路径、干预率、完成率与任务进度",
        requirements="Python 标准库；高保真接 Gymnasium/机器人仿真器", evidence="https://pure.bit.edu.cn/en/publications/remote-oriented-brain-controlled-unmanned-aerial-vehicle-for-iot/",
        runner="shared_control",
        parameters=[
            _parameter("initial_distance", "10", "m"), _parameter("autonomy_weight", "0.65", "比例"),
            _parameter("bci_noise", "0.25", "m/step"), _parameter("autonomy_gain", "0.18", "比例/step"),
            _parameter("command_loss", "0.05", "比例"), _parameter("steps", "80", "steps"),
            _parameter("seed", "2026", "整数"),
        ],
    ),
    _entry(
        "C06", "c06-ground-robot", "脑控地面移动平台 / 驾驶", "NLabSim 2D 运动学；高保真接 Webots / ROS2",
        "论文复现待实现", "合并移动机器人与驾驶场景，评估轨迹、碰撞、TTC、平滑和共享控制干预。",
        job_type="仿真", run_mode="planned", fidelity="等待 2D 地图与场景定义", phase="第二阶段",
        inputs="地图、障碍、位姿、BCI 命令、误差与延迟", outputs="轨迹、到达、碰撞、路径比、TTC 与 jerk",
        requirements="首版 2D 场景；高保真 Webots/ROS2", evidence="https://pure.bit.edu.cn/zh/publications/enhanced-brain-controlled-mobile-robot-based-on-se-vep-paradigm-w/",
    ),
    _entry(
        "C07", "c07-robot-arm", "脑控机械臂选择、规划与抓取", "解析运动学；后续 PyBullet / URDF",
        "论文复现待实现", "覆盖动态视觉反馈、E-VEP/HC-VEP 场景中的选择、末端轨迹与抓取任务。",
        job_type="仿真", run_mode="planned", fidelity="缺机械臂型号、URDF 与论文代码", phase="第二阶段",
        inputs="关节限位、物体/目标位姿、BCI 选择与时延", outputs="关节/末端轨迹、碰撞、成功与时长",
        requirements="明确机械臂与场景；高保真接 PyBullet", evidence="https://pure.bit.edu.cn/en/publications/pilot-to-embodier-brain-controlled-robotic-arm-with-the-e-vep-par/",
    ),
    _entry(
        "C08", "c08-uav", "脑控无人机与 IoT 远程控制", "点质量模型；后续 Webots / PyBullet",
        "论文复现待实现", "模拟航点、风、网络时延/丢包和共享控制权对无人机任务的影响。",
        job_type="仿真", run_mode="planned", fidelity="缺论文控制器和场景资产", phase="后续",
        inputs="航点、障碍、风、BCI 置信度与网络", outputs="轨迹、碰撞、能耗代理、干预与完成",
        requirements="场景和控制器；高保真外接", evidence="https://pure.bit.edu.cn/en/publications/remote-oriented-brain-controlled-unmanned-aerial-vehicle-for-iot/",
    ),
    _entry(
        "C09", "c09-hand-exoskeleton", "脑控手外骨骼运动学与安全约束", "Python 运动学；后续 MuJoCo / OpenSim",
        "论文复现待实现", "只模拟 ROM、速度、限位、误触发和急停，不预测康复效果。",
        job_type="仿真", run_mode="planned", fidelity="缺肌骨、设备和患者校准", phase="后续",
        inputs="手指 ROM、速度/扭矩界限、命令与急停", outputs="角度轨迹、动作时间、限位和安全违规",
        requirements="设备规格；生物力学外接", evidence="https://pure.bit.edu.cn/en/publications/brain-controlled-hand-exoskeleton-based-on-augmented-reality-fuse/",
    ),
    _entry(
        "C10", "c10-adaptive-ai", "增量学习、深度网络与 LLM-BMI 复现沙箱", "PyTorch / 信号工具 / LLM",
        "方向占位（缺代码/数据/协议）", "登记 ISLID、TFDE-Net、BT-MVMD-CCA 与 LLM-VEP/Copilot，逐项等待代码和数据。",
        job_type="训练", run_mode="planned", fidelity="不能冒充组内专有算法已复现", phase="后续",
        inputs="跨会话 EEG、场景图像/文本与增量样本", outputs="学习、遗忘、迁移、解码与代理任务指标",
        requirements="独立 GPU/模型服务与方法材料", evidence="https://pure.bit.edu.cn/en/publications/copilot-a-framework-for-integrating-llm-and-bmi-to-enhance-humanr/",
    ),

    _entry(
        "D01",
        "microbubble-dual-frequency",
        "多微泡双频耦合动力学",
        "MATLAB R2026a / ODE45",
        "外部短程/20 周期已验证",
        "分析黏弹性组织中气泡相互作用对双频超声散射的影响；NLabSim 管理参数与结果。",
        job_type="仿真",
        run_mode="external",
        fidelity="现有外部模型；只确认短程与 20 周期数值验收",
        phase="首版外部接入",
        inputs="泡数/半径、间距、双频/声压、组织黏弹参数、容差与时长",
        outputs="半径、壁速度、相互作用差、频谱、收敛与运行时",
        requirements="MATLAB R2026a；当前 Augusta 基础 MATLAB 可运行组内脚本",
        evidence=SUO_PROFILE,
        source_path="Documents\\DGroup_Ultrasound\\01_microbubble\\mmc1",
        parameters=[
            _parameter("R0", "3", "μm"), _parameter("f1", "5", "MHz"),
            _parameter("f2", "0.6", "MHz"), _parameter("p1", "5000", "Pa"),
            _parameter("p2", "5000", "Pa"), _parameter("G", "20", "kPa"),
            _parameter("D", "60", "μm"),
        ],
        records=[
            {
                "id": "microbubble-smoke-2-cycles", "created_at": "2026-08-09T00:00:00+00:00",
                "title": "双泡 2 高频周期冒烟测试", "status": "PASS",
                "notes": "函数解析正确；双泡完全对称；结果有限且半径保持为正。",
                "metrics": [
                    {"name": "高频周期", "value": 2.0, "unit": "cycles"},
                    {"name": "相互作用信号", "value": 0.761270114, "unit": "nm"},
                    {"name": "最大半径", "value": 3.03441863, "unit": "μm"},
                    {"name": "运行时间", "value": 0.124093, "unit": "s"},
                ],
            },
            {
                "id": "microbubble-convergence-20-cycles", "created_at": "2026-08-09T00:01:00+00:00",
                "title": "20 高频周期三档收敛验收", "status": "PASS",
                "notes": "覆盖 2.4 个低频周期；旧容差与收紧容差一致；半步长变化远小于相互作用信号。",
                "metrics": [
                    {"name": "高频周期", "value": 20.0, "unit": "cycles"},
                    {"name": "相互作用信号", "value": 10.7716616431, "unit": "nm"},
                    {"name": "最大半径", "value": 3.04269972635, "unit": "μm"},
                    {"name": "运行时间", "value": 1.163923, "unit": "s"},
                ],
            },
        ],
    ),
    _entry(
        "D02", "d02-bubble-nonlinear", "单泡 / 包膜微泡非线性动力学与空化图谱", "MATLAB ODE + KZK；可另做 SciPy 对照",
        "论文复现待实现", "复现 GAZ-PR 气-汽泡、非线性脂质壳和 KZK 场下的动力学、散射与阈值。",
        job_type="仿真", run_mode="planned", fidelity="未逐式逐图验证前不算可用", phase="后续",
        inputs="R0、频率/声压/相位、组织、EOS、壳参数与场波形", outputs="半径/壁速、泡内状态、散射、谐波与阈值",
        requirements="论文方程、MATLAB/SciPy 与复现验收", evidence=SUO_PROFILE,
    ),
    _entry(
        "D03", "kwave-1-4-1", "k-Wave 1.4.1 声场传播与聚焦基线", "MATLAB / k-Wave 1.4.1",
        "外部引擎已登记/待接入", "先做 2D 均匀介质 smoke，再扩展异质组织、非线性与 3D。",
        job_type="仿真/调度", run_mode="external", fidelity="研究级外部声场引擎", phase="首版 2D smoke",
        inputs="网格、介质、吸收、声源/阵元、波形与传感器", outputs="时空声压、焦点、FWHM、旁瓣、增益与性能",
        requirements="MATLAB + k-Wave 1.4.1；3D 需评估内存/显存", evidence="https://www.mathworks.com/matlabcentral/fileexchange/120178-k-wave",
        source_path="Documents\\DGroup_Ultrasound\\02_kwave_1.4.1",
    ),
    _entry(
        "D04", "d04-transcranial-focus", "均匀介质线阵聚焦解析预演（个体化经颅待外接）", "NLabSim 解析预演；研究级待接 k-Wave",
        "内置降阶可运行", "只计算均匀介质线阵的解析束宽与边缘延迟；CT/MRI、颅骨、TR/等程比较和相位校正必须外接。",
        job_type="仿真", run_mode="builtin", fidelity="非患者级经颅模型；默认 1 MHz 仅为演示值，不是临床或治疗推荐", phase="v0.2 内置；外部 2D 复现后续",
        inputs="频率、声速、孔径、焦深、阵元数", outputs="波长、f-number、近似 -6 dB 束宽、边缘延迟与阵列增益",
        requirements="Python 标准库；研究级接 k-Wave/CT 映射", evidence="https://pure.bit.edu.cn/en/publications/numerical-comparison-of-time-reversal-and-equal-path-methods-for-/",
        runner="array_focus",
        parameters=[
            _parameter("frequency", "1.0", "MHz"), _parameter("sound_speed", "1540", "m/s"),
            _parameter("aperture", "60", "mm"), _parameter("focus_depth", "70", "mm"),
            _parameter("elements", "32", "个"),
        ],
    ),
    _entry(
        "D05", "d05-ti-fus", "双频声压标量包络预演（TI-tFUS / 微泡耦合待外接）", "NLabSim 包络预演；研究级待接 k-Wave + MATLAB ODE",
        "内置降阶可运行", "只计算两路标量声压载波的解析包络；空间聚焦、颅骨场、泡动力学和论文复现均未内置。",
        job_type="仿真", run_mode="builtin", fidelity="不含空间场与泡动力学；默认声压仅为演示值，不是治疗参数", phase="v0.2 内置；论文复现后续",
        inputs="两路载频、声压幅值与相位", outputs="拍频、中心频率、最大/最小包络、调制度与首次峰值时刻",
        requirements="Python 标准库；研究级接 k-Wave/微泡 ODE", evidence="https://pure.bit.edu.cn/zh/publications/the-mouse-motor-cortex-stimulation-via-non-invasive-temporal-inte/",
        runner="acoustic_interference",
        parameters=[
            _parameter("frequency_1", "1.00", "MHz"), _parameter("frequency_2", "1.01", "MHz"),
            _parameter("pressure_1", "0.30", "MPa"), _parameter("pressure_2", "0.28", "MPa"),
            _parameter("phase_offset", "0", "degree"),
        ],
    ),
    _entry(
        "D06", "d06-bbb-cavitation", "BBB 开放 / 空化剂量与安全代理", "Python 后处理 + 外部声场/微泡模型",
        "方向占位（缺代码/数据/协议）", "只允许计算经实验标定的 surrogate 与不确定性；不得输出患者安全剂量或“BBB 已开放”。",
        job_type="分析", run_mode="planned", fidelity="缺动物/临床标定", phase="后续",
        inputs="声场、微泡剂量/分布、脉冲与标定阈值", outputs="空化/频谱/剂量代理、置信区间与超限警告",
        requirements="D01/D02/D03 结果与实验标定", evidence=SUO_PROFILE,
    ),
    _entry(
        "D07", "proteus-kwave-1-3", "PROTEUS 造影超声 / 超分辨成像仿真", "PROTEUS + 独立 k-Wave 1.3",
        "外部引擎已登记/待接入", "按官方四链条模拟血流、微泡轨迹、声传播与非线性散射；不是经颅 FUS。",
        job_type="仿真/调度", run_mode="external", fidelity="官方外部 CEUS 模拟器", phase="首版环境检查与官方样例",
        inputs="血管/流场、泡群轨迹、发射波形与探头几何", outputs="非线性散射、RF 通道、图像与 ULM 真值",
        requirements="MATLAB 2019b+、独立 k-Wave 1.3、Windows/Linux 预编译 C++ 二进制；CPU 可跑，GPU 强烈建议，实用场景建议 ≥8 GB 显存；不得替换为 1.4.1",
        evidence="https://github.com/PROTEUS-SIM/PROTEUS",
        source_path="Documents\\DGroup_Ultrasound\\03_proteus_kwave_1.3",
    ),
    _entry(
        "D08", "d08-thermal-thrombolysis", "超声热效应、消融与微泡溶栓", "BabelBrain / HITU / k-Wave 热模块 / COMSOL",
        "论文复现待实现", "由声场与热参数计算温升/热剂量代理；无实验标定时不预测真实溶栓率或疗效。",
        job_type="仿真", run_mode="planned", fidelity="需外部声场、流体与实验标定", phase="后续",
        inputs="声场、占空/时长、吸收/灌注/热参数与血栓模型", outputs="温升、CEM43/热剂量/损伤与溶栓代理",
        requirements="外部多物理场引擎与实验标定", evidence=SUO_PROFILE,
    ),
    _entry(
        "D09", "d09-transducer-scan", "换能器设计与三维声场扫描数字孪生", "k-Wave / FOCUS / Field II + 测量导入",
        "外部引擎已登记/待接入", "联合换能器参数、驱动相位与水听器扫描，比较仿真和测量的波束与焦点。",
        job_type="仿真/分析", run_mode="external", fidelity="物理场与仪器外部，NLabSim 管理结果", phase="后续",
        inputs="孔径/阵列/背衬/冲激、驱动/相位、扫描路径与测量", outputs="波束、焦点、声压、扫描重建与仿真—测量误差",
        requirements="外部场引擎与 LabVIEW/水听器数据", evidence=SUO_PROFILE,
    ),
    _entry(
        "D10", "d10-sonogenetics", "无创声遗传多尺度模型", "场引擎 + 定制 ODE / NEURON",
        "方向占位（缺代码/数据/协议）", "登记声场、递送载体、机械敏感通道与神经元响应的多尺度接口。",
        job_type="仿真", run_mode="planned", fidelity="公开方向明确，但无可复现组内系统模型", phase="后续",
        inputs="声场、泡/载体、表达/通道与神经元模型", outputs="通道电流、放电、响应代理与不确定性",
        requirements="场模型、表达数据与神经元验证", evidence=SUO_PROFILE,
    ),
    _entry(
        "D11", "d11-acousto-magnetic", "闭环经颅声—磁刺激控制孪生", "MATLAB/Simulink 或 Python 控制系统",
        "方向占位（缺代码/数据/协议）", "只登记闭环声磁专利方向；当前没有可核验的联合生物物理和设备模型。",
        job_type="仿真", run_mode="planned", fidelity="专利方向占位；磁热明确排除", phase="后续",
        inputs="脑状态代理、声/磁时序、延迟、传递模型与约束", outputs="跟踪、稳定性、约束违规与控制延迟",
        requirements="专利细节、设备模型与生物效应验证", evidence=SUO_PROFILE,
    ),
    _entry(
        "D12", "d12-ultrasound-bci", "超声脑机接口闭环系统", "Python 编排 + EEG/fUS/tFUS 外部系统",
        "方向占位（缺代码/数据/协议）", "官网方向明确，但读出模态、刺激协议、数据接口和安全约束尚不足以实现。",
        job_type="仿真/调度", run_mode="planned", fidelity="方向占位，绝不显示运行成功", phase="后续",
        inputs="脑状态/解码、tFUS 控制、响应、时延与安全模型", outputs="跟踪、闭环延迟、信息/控制指标与约束违规",
        requirements="明确读出模态、设备协议、数据与安全边界", evidence=SUO_PROFILE,
    ),
]


_BY_ID = {entry["project"]["id"]: entry for entry in CATALOG}


def catalog_entries() -> list[dict[str, Any]]:
    return deepcopy(CATALOG)


def project_templates() -> list[dict[str, Any]]:
    return [deepcopy(entry["project"]) for entry in CATALOG]


def project_metadata(project_id: str) -> dict[str, Any]:
    entry = _BY_ID.get(project_id)
    if entry is None:
        return {
            "code": "—",
            "group": "未分类",
            "group_title": "用户项目",
            "job_type": "未分类",
            "run_mode": "external",
            "fidelity": "用户自定义项目",
            "phase": "—",
            "inputs": "—",
            "outputs": "—",
            "requirements": "—",
            "evidence": "",
            "evidence_level": "用户自定义",
            "additional_evidence": [],
            "runner": "",
            "parameter_specs": [],
            "visualizations": [],
            "workflow": [],
        }
    return deepcopy({key: value for key, value in entry.items() if key != "project"})


def catalog_project_ids() -> list[str]:
    return [entry["project"]["id"] for entry in CATALOG]
