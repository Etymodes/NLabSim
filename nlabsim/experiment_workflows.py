from __future__ import annotations

from copy import deepcopy
import re
from typing import Any


def _s(
    step_id: str,
    title: str,
    principle: str,
    inputs: tuple[str, ...],
    operation: str,
    outputs: tuple[str, ...],
    analysis: str,
) -> dict[str, Any]:
    return {
        "id": step_id,
        "title": title,
        "principle": principle,
        "inputs": list(inputs),
        "operation": operation,
        "outputs": list(outputs),
        "analysis": analysis,
    }


EXPERIMENT_WORKFLOWS: dict[str, list[dict[str, Any]]] = {
    "A01": [
        _s("validate_signal", "约束单通道信号参数", "离散采样必须满足 Nyquist 条件，并保留随机过程的可复现性。", ("duration", "sample_rate", "α/β 频率", "α/β 幅值", "noise", "seed"), "检查两节律频率不同、均低于 sample_rate/2，且样本数位于内置工作量上限。", ("有效参数", "样本数"), "这里只验证一条数值序列的可行性，不验证真实 EEG 导联、生理范围或传感器空间。"),
        _s("synthesize_eeg", "合成单通道序列", "加性信号模型把两路确定性正弦与独立随机噪声线性叠加。", ("有效参数",), "按 x[n]=Aαsin(2πfαn/fs)+Aβsin(2πfβn/fs+0.4)+ε[n] 生成一条序列，ε 为给定种子的高斯噪声。", ("单通道合成时序",), "没有第二导联、传感器位置、脑源、体积传导、空间滤波、真实伪迹或跨通道结构。"),
        _s("measure_components", "计算时域量与离散幅值投影", "正弦/余弦离散相关可估计预先指定频率的有限窗幅值。", ("单通道时序", "α/β 频率", "sample_rate"), "计算 RMS、峰峰值，并以离散正弦/余弦投影恢复 α、β 幅值；可在离散频率网格重复同一投影用于显示。", ("RMS", "峰峰值", "恢复 α/β 幅值", "离散幅值投影扫描"), "投影扫描不是 Welch 或多锥功率谱密度，纵轴单位为 μV 而不是 μV²/Hz；有限窗仍可能泄漏。"),
        _s("interpret_smoke", "解释降阶结果", "合成真值只用于验证单通道计算链和参数敏感性。", ("信号指标", "参数快照"), "比较设置幅值与恢复幅值，核对噪声增大时误差和 RMS 的变化。", ("运行结论", "局限说明"), "PASS 只表示内置单通道计算完成；真实多通道 EEG/MEG QC、PSD、ERP/ERF 与 TFR 必须进入 A02。"),
    ],
    "A02": [
        _s("bind_meeg_artifact", "绑定真实 M/EEG 源文件", "MNE 的 Raw、Epochs 和 Evoked 表示不同分析阶段；可追溯性要求源文件、Info、事件和 artifact 版本一致。", ("source_kind", "mne_file", "events_file", "event_id", "analysis_mode", "channel_picks", "artifact_directory"), "由 v0.4 MNE worker 通过对应 reader 读取源对象并计算文件哈希；Raw 分段时仅以 mne.read_events 读取 MNE events 文件，events_file 留空则使用 Raw.annotations；核对通道、坐标、bads 和已有滤波后建立 EEG、mag、grad 独立 picks。", ("MNE 数据清单", "按类型通道清单", "输入 QC", "SHA-256 manifest"), "v0.4 不解析任意 TSV/CSV 事件表；只有安装 neuro 可选依赖并提供真实可读源文件时才可运行。"),
        _s("preprocess_and_epoch_meeg", "按模式选择源 samples 或内存预处理", "raw_qc 的职责是检查源文件 samples，不能先滤波美化。其他模式先在副本上依次处理坏道排除、EEG 重参考、带通、陷波和已有 SSP；直接分析 Raw/Epochs/Evoked 时随后按适用性重采样、epoch 拒绝和基线，Raw 的 evoked/tfr 则先分段并完成拒绝/基线，再重采样派生 Epochs。", ("analysis_mode", "MNE 源对象", "low/high_cut", "notch_frequencies", "eeg_reference", "artifact_policy", "epoch 窗", "baseline", "reject_eeg/mag/grad"), "raw_qc 保留源 samples 并标红坏道；其他模式在内存副本处理，EEG 重参考不作用于 MEG；记录 SSP 是否应用，Raw 派生 Epochs 记录 drop-log 计数，加载 Epochs 在应用阈值时记录拒绝前后 trial 数，evoked 汇总记录 nave。", ("源 samples 或内存分析对象", "JSON manifest 中的预处理/epoch/reject 摘要"), "v0.4 不保存派生 Raw/Epochs/Evoked FIF；EEG、mag、grad 的物理单位与拒绝阈值也不能混用。"),
        _s("compute_meeg_artifacts", "生成多通道科学 PNG", "连续波形、传感器布局、PSD、ERP/ERF、空间拓扑和 TFR 回答不同问题，必须保留各自的参数和单位。", ("源 samples 或内存 MNE object", "display window", "psd_method/frequency/window", "tfr_method/frequencies/cycles/decim", "channel picks"), "用 MNE/Matplotlib 分别为 EEG、mag、grad 生成 stacked raw、sensor layout、PSD、ERP/ERF butterfly+GFP/RMS、evoked image/joint topomap 或 TFR PNG。", ("分类型 PNG", "图注/指标/方法摘要", "输出 SHA-256"), "v0.4 不保存 Spectrum、Evoked、AverageTFR、CSV、TSV、PDF 或 SVG；不同 channel type 的原始幅值、功率和拓扑必须分单位显示。"),
        _s("assemble_meeg_qc", "汇总 QC 与学术解释", "可审计结论需要把数据质量、处理选择、有效样本、空间覆盖和输出文件与每张图绑定。", ("源/输出哈希", "bads/annotations", "drop log", "PSD/Evoked/TFR 摘要", "软件版本"), "生成内嵌 PNG 的自包含 MNE HTML 和单一 JSON manifest；由 artifact metadata、图注和 manifest 全局字段合并记录条件选择、channel type、单位、nave/epoch 数、预处理、方法和限制。", ("PNG", "自包含 MNE HTML", "JSON manifest", "学术解释与边界"), "图形整洁不等于信号可靠或效应显著；正式推断仍需研究设计、统计模型、多重比较控制和独立验证。"),
    ],
    "A03": [
        _s("define_markov_chain", "定义状态链", "一阶齐次 Markov 假设当前状态足以决定下一状态。", ("state_count", "self_transition", "seed"), "构造 Pii=self_transition，其余概率均匀分配给其他状态，并检查每行和为 1。", ("转移规则",), "统一自保持和均匀非自转移是强降阶假设，不代表真实微状态转移矩阵。"),
        _s("sample_states", "生成状态序列", "逆变换采样可从离散转移概率生成可复现轨迹。", ("转移规则", "steps", "seed"), "从状态 0 开始逐步采样，保存状态 ribbon，累计各状态访问次数、状态间转移计数和连续驻留段。", ("生成状态带", "状态访问计数", "转移计数矩阵", "驻留段"), "内置可运行，但不读取 M/EEG，不生成头皮拓扑，也不识别真实 EEG 微状态。"),
        _s("summarize_states", "计算生成状态统计", "占有率、转移率、驻留时间和 Shannon 熵描述该离散状态链。", ("生成状态带", "状态访问计数", "转移计数矩阵", "驻留段"), "由 count_i/steps 得到各状态占有率，保留有向转移计数，并计算 transitions/(steps−1)、平均驻留、H=−Σp log2p 和访问状态数。", ("状态占有率", "状态间转移计数", "转换率", "平均驻留", "占有熵", "访问状态数"), "无 sample_rate 时驻留只能解释为 samples；不同状态数的原始熵不可直接比较。"),
        _s("interpret_microstates", "解释微状态预演", "Markov 参数敏感性可用于预演分析管线，而非证明脑状态机制。", ("状态统计", "参数快照"), "比较 self_transition 或 state_count 扫描下的驻留与熵变化。", ("敏感性结论", "局限说明"), "真实研究须由 Pycrostates/MNE 从 EEG 拟合拓扑、分割序列并进行统计验证。"),
    ],
    "A04": [
        _s("coregister_meeg_head", "建立 M/EEG—MRI 几何关系", "源定位依赖传感器 device/head 坐标、MRI 坐标、head↔MRI trans、BEM 和源空间的一致配准。", ("modality", "MNE Info/Evoked", "subject/subjects_dir", "trans_file", "BEM", "源空间"), "按 EEG、MEG 或联合模态核对传感器位置、fiducials、坐标系、单位、传感器到头表距离、BEM/源空间完整性，并生成 alignment artifact。", ("配准头模", "trans 与几何 QC", "输入哈希"), "当前只登记 MNE 适配器；空路径、缺失传感器位置或未经检查的模板 trans 不得产生 forward。"),
        _s("solve_meeg_forward", "计算 EEG/MEG forward solution", "准静态电磁前向模型给出 y=Gq+n；EEG 与 MEG 对头模、源方向和传感器几何的敏感性不同。", ("配准头模", "modality", "源空间", "BEM", "mindist", "可选已有 forward"), "由 MNE 计算或读取 -fwd.fif，严格匹配 Info 通道；分别报告 EEG、mag、grad 通道数、源数、矩阵维度、有效秩与灵敏度诊断。", ("lead field/forward solution", "分类型 forward QC"), "EEG/MEG forward 可以共享源空间，但不能忽略各自单位和头模假设；配准和导电率误差会系统影响 G。"),
        _s("solve_meeg_inverse", "白化并估计源活动", "逆问题病态；噪声协方差和 rank 决定白化，MNE/dSPM/sLORETA/eLORETA 或 LCMV 再通过先验、正则化与方向约束估计 q̂。", ("forward", "M/EEG Evoked", "noise_cov_file", "rank", "inverse_method", "SNR", "depth/loose/orientation"), "核对 covariance、投影和通道集合，按 EEG、mag、grad 正确白化，保存 inverse/filter、STC、whitened evoked、残差和全部正则化参数。", ("白化 QC", "源时序/源空间图", "重建残差", "逆解 artifacts"), "rank 或 covariance 错配会放大噪声；不同逆解与方向输出不可按峰值大小直接横比，空间泄漏必须讨论。"),
        _s("validate_localization", "验证定位与不确定性", "有真值的仿真/模体，或显式 PSF/CTF 分析，才能量化定位偏差与空间泄漏。", ("源估计", "仿真/模体真值或测试源", "几何/白化 QC", "可选 SourceMorph"), "计算定位距离、PSF/CTF、重建残差，并对 trans、covariance、rank、头模和逆解参数做敏感性检查；组空间映射另存 morph。", ("定位误差或泄漏", "敏感性与不确定性报告", "artifact manifest"), "无真值时只能报告内部拟合、白化与稳定性，不能把皮层热点称为已验证的神经源。"),
    ],
    "A05": [
        _s("define_control_loop", "定义闭环对象", "比例控制根据目标误差生成受饱和约束的非负刺激。", ("target", "initial", "gain", "max_stimulation", "steps"), "检查 target≥initial，并定义容差和一阶响应/衰减参数。", ("闭环配置",), "这是单向非负一阶代理，不描述具体生理或设备动力学。"),
        _s("iterate_control", "迭代状态与控制", "离散闭环使用 u=min(umax,max(0,K(target−x))) 与 x←x+response·u−decay·max(0,x−x0)。", ("闭环配置", "response", "decay"), "逐步更新刺激、状态、峰值和首次进入容差的步数。", ("状态轨迹", "刺激轨迹"), "内置可运行；没有扰动、双向控制、物理时间或患者安全模型。"),
        _s("score_control", "计算闭环性能", "终值误差、控制负荷、超调和到达时间是基本控制指标。", ("状态轨迹", "刺激轨迹", "容差"), "计算终值绝对误差、平均刺激、是否/何时首次进入容差及最大超调。", ("误差", "平均刺激", "首次命中", "超调"), "首次进入容差不是严格的 settling time，因为轨迹之后可能再次离开。"),
        _s("interpret_control", "解释控制预演", "降阶闭环适合比较算法行为和边界条件，不足以推断疗效。", ("闭环指标", "参数快照"), "检查增益、响应、衰减和饱和的敏感性及稳定趋势。", ("控制解释", "局限说明"), "任何真实神经反馈必须用辨识数据、延迟、噪声和安全约束重新验证。"),
    ],
    "A06": [
        _s("define_command_protocol", "定义指令与状态机", "软件在环通过显式状态、允许转移、拒识和急停规则验证控制逻辑。", ("command_set", "confidence_threshold", "debounce_count", "timeout"), "建立命令标签、置信判定、连续确认、超时和安全停止的转移表。", ("状态机规格",), "当前为 planned 协议模型；没有适配器时只保存和检查配置。"),
        _s("inject_link_faults", "注入链路扰动", "延迟、抖动、丢包、重复和乱序会改变命令的到达顺序与时效。", ("命令回放", "latency_mean", "latency_jitter", "packet_loss", "seed"), "对带时间戳命令生成受控故障事件流并保留原始/扰动对照。", ("扰动事件流", "故障真值"), "合成故障分布必须与目标硬件实测交叉验证。"),
        _s("replay_state_machine", "回放软件状态机", "确定性回放可检查每个输入事件导致的状态转移和动作。", ("状态机规格", "扰动事件流"), "逐事件执行拒识、debounce、timeout 和急停；记录动作、原因与延迟。", ("状态轨迹", "动作日志", "安全事件"), "本步骤尚待实现；不能显示为真实设备已执行。"),
        _s("assess_command_chain", "评估指令链", "完成率、误动作、拒识和端到端延迟共同表征软件链可靠性。", ("动作日志", "故障真值", "任务真值"), "计算完成、错误动作、安全停止、拒识和延迟分布，并定位失败转移。", ("链路指标", "失败案例"), "A06 只评估模态无关链路；机器人、机械臂和无人机场景归 C 组。"),
    ],
    "A07": [
        _s("specify_waveforms", "定义多通道刺激", "TES/tACS 协议由通道电流、频率、相位、波形和电极关系共同定义。", ("channel_count", "waveform", "amplitudes", "frequencies", "phases"), "核对通道数组长度、回流电流、极性与自定义波形来源。", ("通道协议",), "planned 协议级模型不计算个体头模电场，也不直接控制设备。"),
        _s("construct_timing", "生成时序与包络", "ramp、burst、占空比和触发把连续波形映射为有限实验协议。", ("通道协议", "duration", "sample_rate", "ramp_up/down", "duty_cycle", "trigger_delay"), "按采样网格构造各通道波形、ramp、burst 门控和触发标记。", ("多通道波形", "触发序列"), "本步骤待 SciPy/设备协议适配；Qt 预览不能替代示波器。"),
        _s("check_waveform_math", "核查幅频相位", "FFT、相位差、占空与电荷代理可发现协议生成错误。", ("多通道波形", "电极面积"), "计算幅频谱、通道相位差、峰值、RMS、占空比和可定义的电流密度代理。", ("波形 QC", "频谱", "同步误差"), "安全阈值必须来自设备、伦理和具体方案，不能由数值上限自动决定。"),
        _s("interpret_protocol", "解释协议可实现性", "协议文件只证明预期命令自洽，真实输出还受硬件带宽和负载影响。", ("波形 QC", "设备规格", "实测波形"), "把生成值与设备能力和示波器/模体实测对照，标出偏差。", ("可实现性结论", "实测差异"), "没有设备实测时只可标记“配置完成”，不能标记刺激验证通过。"),
    ],
    "A08": [
        _s("prepare_head_model", "准备个体头模", "个体解剖分割、网格、组织导电率和电极几何决定 TES 边界条件。", ("m2m_directory", "电极", "电流", "导电率方案"), "由 SimNIBS 外部环境核对网格组织标签、电极接触、坐标和净电流约束。", ("SimNIBS 会话配置", "头模 QC"), "NLabSim 未内置 FEM；未绑定 SimNIBS 时只生成配置。"),
        _s("solve_electric_field", "求解准静态电场", "体积导体满足 ∇·(σ∇φ)=0，E=−∇φ，J=σE。", ("头模", "导电率", "电极边界电流"), "调用外部 SimNIBS 求解电势、电场和电流密度，保存 mesh 原生输出。", ("φ", "E 场", "J 场", "MSH"), "求解完成只证明给定模型的数值结果；导电率和分割误差仍存在。"),
        _s("map_and_measure_roi", "映射场并计算 ROI", "场可在个体体积、皮层、MNI 或 fsaverage 空间汇总，但重采样会改变局部峰值。", ("E/J 场", "roi_file", "map_space"), "映射到请求空间，计算 ROI 均值、分位数、方向分量、热点和避让区指标。", ("NIfTI/GIFTI", "ROI 指标"), "必须保留原始 mesh 和坐标变换，不能只保存截图。"),
        _s("interpret_tes_field", "解释个体电场", "模型电场用于比较靶向与热点，不直接等价于神经调控效应。", ("ROI 指标", "头模 QC", "导电率方案"), "进行导电率、电极位置和网格敏感性分析并报告不确定性。", ("场解释", "敏感性报告"), "外部 FEM 结果不自动给出剂量安全或临床疗效结论。"),
    ],
    "A09": [
        _s("define_tes_objective", "定义优化问题", "电极优化需要显式目标 ROI、方向/幅值目标、避让区和电流约束。", ("个体头模", "target_roi", "avoid_roi", "objective", "电流上限"), "把科学目标转成 SimNIBS objective、候选电极集合和可行域。", ("优化配置", "可行性检查"), "目标函数不同会产生不同“最优”；不得隐藏目标和约束。"),
        _s("compute_lead_fields", "计算电极场基底", "线性准静态 TES 可由单位通道场线性组合形成候选解。", ("头模", "候选电极", "导电率"), "由外部 SimNIBS 计算单位电极/通道 lead fields 并缓存版本化结果。", ("电场基底",), "头模或导电率改变后基底必须重算。"),
        _s("optimize_currents", "搜索电流与布局", "约束优化在目标强度、焦点性、避让和通道稀疏之间权衡。", ("电场基底", "优化配置", "optimizer"), "调用外部 TDCSoptimize/TesFlex，记录收敛、约束残差和候选解。", ("电极布局", "电流向量", "Pareto/目标值"), "当前无适配器时不能声称求解；只可保存外部任务配置。"),
        _s("validate_optimized_field", "复算并审查最优解", "最优电流必须回代完整场模型并与基线和扰动情形比较。", ("候选最优解", "完整头模", "目标/避让 ROI"), "复算场、检查电流约束、热点、目标覆盖和位置/导电率扰动。", ("验证场图", "稳健性结论"), "优化数值不等于安全或疗效最优，必须人工审查。"),
    ],
    "A10": [
        _s("validate_carriers", "校验两路载波", "两标量正弦的频率、幅值和相位决定解析叠加。", ("frequency_1/2", "field_1/2", "phase_offset"), "检查有限数、单位与幅值非负；区分同频和异频情形。", ("有效载波参数",), "内置模型只描述同一点标量，不是个体矢量电场。"),
        _s("derive_envelope", "推导干涉包络", "异频时拍频为 |f1−f2|，包络极值为 A1+A2 与 |A1−A2|；同频时用相量和。", ("有效载波参数",), "计算拍频、中心频率、最大/最小包络；同频用 √(A1²+A2²+2A1A2cosφ)。", ("拍频", "包络极值", "中心频率"), "内置解析计算可运行，但不含场方向、组织和空间焦点。"),
        _s("locate_envelope_peak", "计算相位与峰值时刻", "异频相位差平移拍频包络而不改变理想极值。", ("频差", "phase_offset"), "按相位和频差求第一个包络峰时刻，并计算调制度 (max−min)/max。", ("首次峰值时刻", "调制度"), "同频没有拍频，峰值时刻定义为零并由相位决定合成幅值。"),
        _s("interpret_ti_envelope", "解释 TI 预演", "解析包络可检查载频选择和相消/相长，但不能代表神经有效调制。", ("包络指标", "参数快照"), "比较频差、幅值失配和相位扫描下的包络。", ("参数敏感性", "局限说明"), "个体 TI 需要矢量 FEM、神经响应模型和实验验证。"),
    ],
    "A11": [
        _s("align_clean_recording", "对齐 EEG 与刺激", "并发刺激分析依赖共同时间基准和已知载频/触发真值。", ("clean_eeg_file", "stimulation_log", "采样率", "触发"), "核对时钟、时间戳、带宽和基线 EEG，建立清洁参考。", ("对齐参考数据", "同步 QC"), "当前为待实现论文复现/测试流程，不自动读取设备。"),
        _s("inject_artifacts", "注入串扰与同步故障", "线性泄漏、谐波、漂移、抖动和丢触发可构造已知真值压力测试。", ("参考 EEG", "coupling_amplitude", "clock_drift", "trigger_jitter/loss", "seed"), "生成污染 EEG 与故障触发，并保存每项扰动真值。", ("污染 EEG", "故障真值"), "合成模型必须与盐水模体/设备测量校准后才能代表硬件。"),
        _s("suppress_artifacts", "应用伪迹抑制", "带阻、谐波回归、自适应滤波和模板减除有不同信号损伤风险。", ("污染 EEG", "filter_method", "刺激参考"), "在固定参数下清洗 EEG，保存滤波器响应和中间结果。", ("清洗 EEG", "滤波日志"), "尚无内置研究级 runner；外部 MNE/SciPy 环境执行。"),
        _s("quantify_recovery", "量化保真与同步", "有效抑制应同时降低载频泄漏并保留目标频带和事件时序。", ("参考/污染/清洗 EEG", "故障真值", "evaluation_band"), "比较 PSD、时域误差、相位/频谱保真、触发偏差和丢失率。", ("伪迹抑制指标", "同步误差", "失败案例"), "单一相似度不足以证明 EEG 可解释；真实设备交叉验证是必要门槛。"),
    ],
    "A12": [
        _s("configure_tms_field", "配置 TMS 几何", "线圈模型、位置、姿态、dI/dt 和个体头模共同决定诱导场。", ("head_mesh", "coil_model", "coil_position", "didt"), "核对坐标系、线圈-头皮距离、方向和头模完整性。", ("TMS 场配置", "几何 QC"), "外部 SimNIBS 未接入时只保存配置，不能产生可信场图。"),
        _s("solve_tms_field", "求解诱导电场", "准静态 TMS FEM 把线圈矢势与体积导体响应组合为个体 E 场。", ("TMS 场配置", "导电率", "coil model"), "调用外部 SimNIBS，保存 E 场、靶点场强和原生 mesh。", ("TMS E 场", "ROI 场强"), "场强不直接等同于神经兴奋或 TEP 幅值。"),
        _s("analyze_tep", "处理 TMS-EEG 响应", "TEP 是刺激锁定 EEG，需处理脉冲、肌电、听觉和电极伪迹。", ("TMS-EEG", "epoch_window", "artifact_window", "预处理方案"), "在外部 MNE 环境分段、伪迹处理、平均并估计传感器/源空间 TEP。", ("TEP 波形", "头皮/源图", "拒绝日志"), "处理选择会强烈影响早期 TEP，必须报告对照和敏感性。"),
        _s("relate_field_and_response", "关联场与网络响应", "物理场、EEG 响应和可选 TVB 传播属于不同模型层。", ("TMS E 场", "TEP", "可选连接网络"), "比较靶点场、TEP 时空特征和网络传播模型，但分别保留证据来源。", ("跨层关联", "不确定性"), "相关不证明场导致特定网络机制；TVB 输出是模型而非实测。"),
    ],
    "A13": [
        _s("assemble_brain_network", "组装全脑网络", "区域连接权重、纤维长度、局部神经质量模型和传导速度定义延迟耦合系统。", ("connectivity_file", "local_model", "global_coupling", "conduction_speed"), "核对区域标签、矩阵方向、长度单位和局部模型参数。", ("TVB/Brian2 模型配置", "输入 QC"), "这是独立高级外部环境；NLabSim 不内置全脑求解器。"),
        _s("integrate_dynamics", "积分网络动力学", "耦合微分方程按连接和传播延迟演化，并可叠加噪声和外部刺激。", ("模型配置", "time_step", "duration", "stimulus_protocol", "seed"), "调用外部 TVB/Brian2 积分器，丢弃 transient 并记录数值稳定性。", ("脑区状态时序", "积分日志"), "局部模型和参数通常不可由单次数据唯一辨识。"),
        _s("project_observables", "生成 EEG/BOLD 观测", "监测器或前向模型把隐藏神经状态映射为时间平均、EEG 或血流动力学信号。", ("脑区状态", "monitor", "前向/血流参数"), "生成指定观测量，计算频谱、功能连接和状态统计。", ("模拟 EEG/BOLD", "网络指标"), "模拟观测不能冒充实测数据；每个 monitor 的假设必须保留。"),
        _s("validate_network_model", "校准与验证网络", "可信模型应在未用于拟合的观测上复现实证统计及其不确定性。", ("模拟观测", "经验 EEG/BOLD", "参数后验"), "比较 PSD、FC、动态状态和扰动响应，进行参数敏感性与外部验证。", ("拟合优度", "预测验证", "局限说明"), "未校准模型只可作机制探索，不能预测患者疗效。"),
    ],
    "B01": [
        _s("validate_bids", "验证 BIDS 输入", "标准化实体、元数据和场图关系是可复现预处理的前提。", ("bids_root", "participant/session", "T1w", "BOLD", "fieldmap"), "运行 BIDS/文件完整性检查，记录选择实体、镜像版本和输入哈希。", ("输入清单", "BIDS QC"), "这是外部调度任务；NLabSim 不自行修复原始数据。"),
        _s("configure_fmriprep", "生成 fMRIPrep 配置", "容器、输出空间、失真校正和资源参数共同决定衍生数据。", ("BIDS QC", "output_spaces", "processing_level", "资源", "容器摘要"), "构造可审查的外部命令和工作目录，不拼接任意 shell 文本。", ("运行配置", "命令预览"), "未安装/绑定 fMRIPrep 时只保存配置，不显示预处理完成。"),
        _s("run_preprocessing", "执行外部预处理", "fMRIPrep 组合解剖处理、运动校正、配准、失真校正和标准空间重采样。", ("运行配置", "BIDS 数据"), "由容器/WSL2 外部引擎运行，收集退出码、日志、衍生数据和 HTML 报告。", ("BIDS Derivatives", "confounds", "HTML 报告"), "fMRIPrep 默认不完成面向具体假设的后续去噪。"),
        _s("review_fmriprep_qc", "审查预处理 QC", "配准、运动、信号丢失和混杂变量须由人工与量化指标共同审核。", ("HTML 报告", "confounds", "衍生影像"), "检查配准叠加、FD/DVARS、carpet plot、异常 run 和空间覆盖。", ("QC 决策", "排除/警告日志"), "外部流程退出成功不等于数据适合后续推断。"),
    ],
    "B02": [
        _s("align_atlas", "对齐图谱与影像", "ROI 提取要求 BOLD、图谱、掩膜和坐标空间一致。", ("bold_file", "atlas_file", "labels_file", "空间/分辨率"), "核对 affine、体素/顶点数、标签唯一性，并按明确插值规则重采样。", ("对齐图谱", "覆盖 QC"), "这是外部 Nilearn/NiBabel 分析；错误空间可能产生看似合理的空时序。"),
        _s("regress_confounds", "去除混杂与删帧", "线性混杂回归、滤波、标准化和 censoring 的顺序影响剩余时序。", ("BOLD", "confounds", "删帧掩膜", "滤波/标准化"), "在一致时间轴上选择混杂列、处理缺失尖峰并执行外部 masker 清洗。", ("清洗 BOLD", "处理日志"), "去噪策略必须预先定义，不能按期望连接结果调参。"),
        _s("extract_roi_series", "提取 ROI 时序", "标签图取区内汇总，概率图以权重组合体素/顶点信号。", ("清洗 BOLD", "对齐图谱", "extraction_strategy"), "由外部 Nilearn masker 计算每个 ROI 的时序、有效体素数和覆盖率。", ("ROI 时序矩阵", "ROI 覆盖表"), "区域平均会丢失区内异质性，概率图与标签图含义不同。"),
        _s("inspect_roi_quality", "检查 ROI 质量", "覆盖率、缺失区、时序方差和离群帧决定连接分析的可信度。", ("ROI 时序", "覆盖表", "删帧日志"), "绘制时序热图，标记零方差/低覆盖 ROI，并输出可审计排除规则。", ("ROI QC 报告", "可用时序"), "本步骤是分析质量控制，不产生神经机制结论。"),
    ],
    "B03": [
        _s("validate_roi_matrix", "验证 ROI 时序", "连接估计要求样本×区域矩阵、标签顺序和有效时间点明确。", ("timeseries_file", "ROI 标签", "删帧信息"), "检查缺失、零方差、时间点数和区域顺序。", ("有效 ROI 时序", "标签表"), "当前需外部 Nilearn；低时间点/高维矩阵会不稳定。"),
        _s("estimate_connectivity", "估计连接矩阵", "相关描述边际协变；partial/precision 估计条件关联；tangent 依赖群体参考。", ("有效时序", "connectivity_kind", "reference_cohort"), "调用外部 estimator 计算 covariance/correlation/precision/tangent 矩阵，并保存拟合对象来源。", ("连接矩阵", "估计日志"), "不同 estimator 的数值和解释不可直接互换。"),
        _s("transform_and_qc", "变换与矩阵 QC", "Fisher z 可改善相关系数的组统计近似；对称性和正定性是重要数值检查。", ("连接矩阵", "fisher_z", "negative_edges"), "检查对称性、对角线、特征值与离群边；显示阈值只作用于预览。", ("原始/变换矩阵", "矩阵 QC"), "不得用显示阈值静默覆盖原始矩阵。"),
        _s("interpret_connectivity", "解释功能连接", "统计依赖不等于直接解剖连接或因果作用。", ("连接矩阵", "矩阵 QC", "研究设计"), "报告边分布、网络图和跨受试者不确定性，并与预处理敏感性对照。", ("连接解释", "局限说明"), "头动、共同驱动和间接路径都可能产生连接。"),
    ],
    "B04": [
        _s("define_cap_truth", "定义合成 CAP 真值", "已知空间原型和 Markov 持续性可测试状态统计链，而不需先聚类。", ("regions", "state_count", "persistence", "noise", "seed"), "以相位平移余弦构造状态原型，并定义均匀非自转移规则。", ("CAP 原型", "状态规则"), "原型是数学构造，不是从真实 fMRI 学得的 CAP。"),
        _s("generate_cap_frames", "生成 CAP 帧", "每帧由当前原型加高斯噪声形成，状态按持续概率转移。", ("CAP 原型", "状态规则", "frames", "seed"), "逐帧生成区域向量，记录状态、驻留和到真值原型的距离。", ("合成帧矩阵", "真值状态序列"), "内置可运行，但没有执行聚类或模型选择。"),
        _s("score_cap_states", "计算状态统计", "占有熵、转移率、驻留和类间/类内距离概括真值可分性。", ("合成帧", "真值状态", "原型"), "计算 H、transitions/(frames−1)、平均驻留和平均类间距/类内噪声距离。", ("CAP 指标",), "分离比受区域数和噪声定义影响，不是通用聚类质量阈值。"),
        _s("interpret_cap_preview", "解释 CAP 预演", "合成真值适合验证统计与可视化，不足以证明真实脑状态存在。", ("CAP 指标", "参数扫描"), "观察 persistence、noise 和 state_count 对统计的影响。", ("敏感性结论", "局限说明"), "真实 CAP 最高优先级是接入数据驱动聚类、稳定性和外部验证。"),
    ],
    "B05": [
        _s("define_dynamic_coupling", "定义时变耦合", "两个 ROI 的瞬时混合系数可构造已知动态依赖。", ("samples", "base_coupling", "modulation", "noise", "seed"), "按正弦调制生成 coupling(t)，当前内置范围截断在 0–0.95。", ("耦合真值",), "当前真值不支持负耦合；未提供 TR 时横轴只能是 samples。"),
        _s("synthesize_roi_pair", "生成双 ROI 时序", "相关混合 y=cx+√(1−c²)z 在理想独立分量下控制依赖强度。", ("耦合真值", "noise", "seed"), "生成 common 与 independent 分量，构造 left/right 时序。", ("双 ROI 时序",), "有限样本和分量频谱使实际 Pearson r 不严格等于 c。"),
        _s("slide_correlations", "计算滑窗相关", "滑窗 Pearson r 追踪局部线性依赖，但相邻窗口高度相关。", ("双 ROI 时序", "window", "step"), "对每个窗口计算有符号 Pearson r，并执行工作量上限检查。", ("窗口相关序列", "窗口中心"), "窗长决定时间分辨率与估计方差，不能只选择最显著窗。"),
        _s("interpret_dynamic_fc", "解释动态连接", "均值、范围和变异描述滑窗结果，但不自动证明离散脑状态。", ("窗口相关", "耦合真值"), "计算均值、最小、最大和 SD，并对照真值变化。", ("动态连接指标", "误差解释"), "内置双 ROI 预演不是全脑动态 FC 或 CONN/Nilearn 的研究级替代。"),
    ],
    "B06": [
        _s("prepare_surface_data", "准备个体表面数据", "个体分区需要 rs-fMRI、群体先验、皮层表面和空间配准一致。", ("rest_bold", "surface_directory", "group_prior", "confounds"), "核对表面顶点、时间点、run 划分、覆盖和输入哈希。", ("对齐表面时序", "输入 QC"), "这是外部数据分析，当前没有内置分区器。"),
        _s("fit_parcellation", "拟合个体分区", "分区算法以功能相似性、边界/梯度和空间正则构造区域标签。", ("表面时序", "algorithm", "parcel_count", "spatial_regularization", "seed"), "在独立 Nilearn/Workbench/FreeSurfer 环境运行多次初始化并保存每次标签。", ("候选个体分区", "拟合日志"), "不同算法的 parcel_count 与正则参数含义不同。"),
        _s("measure_stability", "评估分区稳定性", "可靠分区应在 run、重采样和初始化间保持边界与区内同质性。", ("候选分区", "独立 runs", "群体先验"), "计算 Dice/调整 Rand、边界距离、区内同质性和重测信度。", ("稳定性指标", "一致标签"), "只选最好初始化会高估稳定性，应报告分布。"),
        _s("interpret_personalization", "解释个体差异", "个体-群体差异可能来自真实组织，也可能来自噪声、运动和配准。", ("一致分区", "输入 QC", "稳定性"), "定位稳定差异并检验其与质量指标的关系。", ("个体化解释", "不确定性"), "低稳定或单 run 差异不能称为个体特异脑区。"),
    ],
    "B07": [
        _s("qc_diffusion_data", "检查扩散数据", "梯度方向、b 值、运动/涡流、畸变和掩膜决定后续重建。", ("DWI", "bval", "bvec", "brain_mask", "T1"), "核对梯度数量/坐标、SNR、残差、运动和空间配准。", ("清洗 DWI", "扩散 QC"), "当前由 DIPY/MRtrix 外部工作流执行。"),
        _s("reconstruct_fibers", "重建局部方向", "DTI/CSD/Q-ball 从扩散信号估计张量或纤维方向分布。", ("清洗 DWI", "reconstruction", "响应函数"), "拟合局部模型，输出 FA/MD、ODF/FOD 和拟合残差。", ("扩散标量", "方向分布", "模型 QC"), "局部方向是模型估计，不是直接观察到的轴突。"),
        _s("track_streamlines", "执行纤维追踪", "确定性/概率积分沿局部方向场生成满足停止条件的流线。", ("方向分布", "tracking", "step_size", "max_angle", "停止掩膜", "seed"), "由外部引擎生成指定数量流线并记录长度、终点和拒绝原因。", ("TRK/TCK tractogram", "追踪日志"), "流线数量受算法和播种影响，不能解释为真实纤维数。"),
        _s("build_structural_connectome", "构建结构连接", "把流线端点映射到图谱，并按计数/SIFT2/扩散指标聚合边权。", ("tractogram", "atlas_file", "connection_weight"), "计算 ROI×ROI 矩阵、密度图和覆盖 QC。", ("结构连接矩阵", "束群/覆盖指标"), "不同权重不可混用；假阳性和距离偏差必须报告。"),
    ],
    "B08": [
        _s("harmonize_modalities", "对齐结构与功能连接", "多模态融合要求相同 ROI 顺序、空间、受试者和可比尺度。", ("structural_connectivity", "functional_connectivity", "target_mask"), "检查矩阵标签、方向、归一化和目标区覆盖。", ("对齐多模态矩阵", "输入 QC"), "当前是 planned 论文复现，未接算法时只保存配置。"),
        _s("construct_joint_similarity", "构造联合相似性", "加权相似、SNF 或多视图方法在保留模态结构的同时形成共同表示。", ("对齐矩阵", "fusion_method", "structural_weight"), "按所选方法计算联合 affinity/梯度，并保留单模态基线。", ("联合表示", "单模态表示"), "融合权重和核参数会改变结果，必须预先定义或嵌套选择。"),
        _s("partition_target", "细分目标区域", "谱/梯度聚类把联合连接轮廓分成空间连续子区。", ("联合表示", "cluster_count", "spatial_contiguity", "seed"), "生成目标区标签并记录目标函数、初始化和空间约束。", ("混合分区", "聚类日志"), "没有真实唯一子区数；单次聚类不是充分证据。"),
        _s("validate_hybrid_parcels", "验证混合分区", "重采样、模态消融、重测和行为外部效度共同检验可重复性。", ("混合分区", "单模态分区", "bootstrap_count", "独立数据"), "计算 Dice、同质性、边界稳定和行为预测的外层验证。", ("稳定性报告", "模态贡献"), "缺独立数据时只能称为候选分区。"),
    ],
    "B09": [
        _s("define_diffusion_graph", "定义传播图", "网络扩散在带权图上按邻接差异传递负荷，并受局部清除影响。", ("固定四节点链", "diffusion", "clearance", "initial_burden"), "当前内置把初始负荷置于节点 1，并验证显式更新的非负稳定范围。", ("初始节点负荷", "图结构"), "项目实为疾病负荷扩散，不计算网络拓扑指标。"),
        _s("iterate_network_diffusion", "迭代扩散-清除", "显式 Euler 更新 xi←xi+dΣj(xj−xi)−cxi。", ("图结构", "初始负荷", "diffusion", "clearance", "steps"), "逐步更新四节点负荷并把数值负值钳为零。", ("节点负荷轨迹",), "内置可运行；固定线性链不代表真实 connectome 或疾病传播方程。"),
        _s("summarize_burden", "计算传播指标", "总负荷、空间离散度、受累节点比例和峰值节点概括最终状态。", ("节点负荷轨迹", "初始负荷"), "计算终值和、节点标准差、超过初始 1% 的节点比例和最大节点索引。", ("总负荷", "离散度", "传播比例", "峰值节点"), "阈值和四节点索引是演示定义，不具临床分期意义。"),
        _s("interpret_diffusion", "解释参数敏感性", "扩散促进空间均衡，清除降低总负荷，两者竞争塑造轨迹。", ("传播指标", "diffusion/clearance 扫描"), "比较不同参数的节点-时间热图和终值。", ("敏感性结论", "局限说明"), "真实网络需个体连接、区域生物学、时间尺度和纵向数据校准。"),
    ],
    "B10": [
        _s("define_cohort_model", "定义队列与统计模型", "结局类型、重复测量、协变量和缺失机制决定 GLM/混合/有序模型。", ("feature_table", "outcome_column", "feature_columns", "covariates", "model"), "建立分析表、对比、公式和受试者/站点聚类结构。", ("统计分析计划", "数据 QC"), "这是外部队列分析，不是疾病物理仿真。"),
        _s("fit_state_statistics", "拟合状态差异", "回归/混合模型估计阶段与 EEG/fMRI 特征的条件关联。", ("分析计划", "missing_strategy", "数据表"), "在外部 statsmodels/MNE/Nilearn 环境拟合模型并保存系数、残差和收敛。", ("效应估计", "模型诊断"), "阶段标签和协变量误差会影响估计；不能只报告 p 值。"),
        _s("control_inference", "计算不确定性与校正", "置信区间、效应量、bootstrap/置换和多重比较控制限制假阳性。", ("效应估计", "correction", "alpha", "bootstrap_count", "seed"), "计算区间、校正 p 值和预定义对比，保留失败拟合。", ("校正推断", "效应量"), "比较族必须先定义；数据驱动删减结果会破坏校正。"),
        _s("interpret_disease_states", "解释疾病状态关联", "横断面组差异不自动表示个体进展或状态转移。", ("校正推断", "模型诊断", "研究设计"), "区分组间、纵向和转移结论，报告混杂与敏感性。", ("学术解释", "局限说明"), "因果和临床分层需要纵向/外部验证。"),
    ],
    "B11": [
        _s("lock_ml_split", "锁定泄漏边界", "嵌套、分组交叉验证把模型选择与泛化评估分离。", ("dataset_file", "target_column", "group_column", "outer_folds", "inner_folds", "seed"), "生成外层测试和内层选择划分，检查同受试者/会话/站点不跨边界。", ("CV 划分", "泄漏 QC"), "这是训练任务，不是仿真；划分必须在任何监督预处理之前锁定。"),
        _s("fit_inner_models", "内层选择模型", "插补、缩放、特征选择和超参数搜索必须只在训练 fold 拟合。", ("内层训练数据", "estimator", "scaling", "class_weight", "搜索空间"), "构建 pipeline，在每个外层训练集内部完成内层选择和可选校准。", ("每折最佳 pipeline", "搜索日志"), "搜索过宽会增加选择偏差和计算成本。"),
        _s("evaluate_outer_folds", "外层评估泛化", "外层测试只用于一次无偏近似，按任务报告性能和不确定性。", ("每折 pipeline", "外层测试集", "primary_metric"), "计算 ROC/PR、混淆、校准或回归误差，汇总折间分布与预测。", ("外层预测", "性能分布", "校准"), "小样本折间相关；不能把所有折预测当独立样本。"),
        _s("interpret_classifier", "解释与外部验证", "模型性能、校准、决策阈值和可解释性需在独立队列检验。", ("外层结果", "特征重要性", "外部数据"), "比较简单基线、置换标签和亚组表现，保存完整 provenance。", ("模型卡", "局限说明"), "内部 CV 不能证明临床效用或跨站泛化。"),
    ],
    "B12": [
        _s("pair_connectomes", "配对个体与会话", "脑指纹要求同一人的重复连接组与一致 ROI/预处理。", ("connectome_file", "subject_column", "session_column", "edge_mask"), "构建会话间矩阵、检查缺失配对和站点/运动混杂。", ("配对连接向量", "配对 QC"), "当前为 planned 分析；无重复会话不能计算指纹。"),
        _s("compute_identifiability", "计算可识别性", "同一人跨会话相似度应相对他人更高，最近邻可定义识别率。", ("配对向量", "similarity"), "计算全体 cross-session 相似矩阵、最近邻身份和差分可识别性。", ("可识别性矩阵", "识别率"), "头动、站点和预处理特征也可形成伪指纹。"),
        _s("predict_behavior", "执行行为预测", "行为模型必须按受试者分组并在训练 fold 内选择边/参数。", ("connectomes", "behavior_file", "prediction_model", "CV 划分"), "运行 CPM/ridge/elastic net，保存外层预测与权重稳定性。", ("行为预测", "模型权重"), "识别率高不保证行为预测有效。"),
        _s("test_fingerprint_stability", "检验稳定性与零分布", "置换和重采样可评估身份/行为关联超过偶然的程度。", ("识别/预测结果", "permutations", "seed", "质量指标"), "在保持会话结构下置换身份/行为，并做运动、站点敏感性。", ("零分布", "稳定边", "局限说明"), "缺独立队列时只能报告内部可重复性。"),
    ],
    "B13": [
        _s("align_multimodal_subjects", "对齐多模态样本", "融合前必须用稳定 ID 对齐 MRI、dMRI、EEG、人口学和量表。", ("manifest_file", "模态衍生数据", "subject/site IDs"), "核对样本交集、空间/特征版本、缺失模式和标签时间点。", ("多模态队列表", "可用性 QC"), "当前 planned 训练流程；缺失不是随机时 complete-case 会偏倚。"),
        _s("fit_modality_encoders", "拟合单模态与融合表示", "早期/中间/晚期融合在不同层组合信息，必须保留单模态基线。", ("队列表", "fusion", "model", "latent_dimensions", "训练 fold"), "在训练边界内标准化各模态、拟合编码器与融合模型。", ("融合表示", "单模态基线", "训练日志"), "复杂网络不应在小样本下取代线性基线。"),
        _s("evaluate_fusion", "外层评估融合", "分组外层验证估计泛化，模态消融检验增量信息。", ("融合模型", "外层测试", "missing_modality 策略"), "计算任务指标、校准、站点/亚组表现和逐模态消融。", ("外层预测", "消融结果", "校准"), "站点 harmonization 必须在 fold 内拟合。"),
        _s("interpret_multimodal_gain", "解释融合增益", "融合只有在超过最佳单模态并跨站稳定时才支持互补信息。", ("融合/单模态结果", "不确定性", "外部数据"), "比较置信区间、缺失模态鲁棒性和特征贡献。", ("模型卡", "局限说明"), "内部性能增益不等于机制融合或临床收益。"),
    ],
    "B14": [
        _s("split_image_dataset", "锁定影像数据划分", "医学影像切片/patch 同属受试者，必须按受试者和站点分组。", ("dataset_manifest", "task", "modalities", "folds", "seed"), "生成训练/验证/外层测试清单并检查重复影像和标签质量。", ("数据划分", "标签 QC"), "当前 planned MONAI/PyTorch 训练；不内置医学模型。"),
        _s("preprocess_and_train", "预处理并训练模型", "重采样、强度归一化、增强和损失函数决定优化目标。", ("训练数据", "target_spacing", "patch_size", "architecture", "loss", "optimizer 参数"), "在训练 fold 内应用变换并训练，记录损失、随机性、硬件和 checkpoint。", ("模型 checkpoint", "训练曲线"), "分割与生成是不同任务，不能共享同一指标解释。"),
        _s("infer_and_measure", "推理与影像指标", "独立测试推理结合空间指标和不确定性评价结果。", ("冻结模型", "测试影像", "标签/参考"), "生成 NIfTI 结果；分割计算 Dice、HD95/表面距离，生成任务用配对误差和质量审查。", ("预测影像", "病例级指标", "误差图"), "平均 Dice 会掩盖小病灶失败，须报告分布和失败案例。"),
        _s("review_image_model", "审查泛化与偏差", "站点、设备、群体和标签者变化会导致域偏移。", ("病例结果", "站点/亚组", "外部数据", "模型 provenance"), "进行站点分层、校准/不确定性、消融和人工影像审查。", ("模型卡", "外部验证", "局限说明"), "内部影像指标不构成临床可用性或生成真实性证明。"),
    ],
    "B15": [
        _s("specify_mediation_model", "指定中介模型", "经典中介分解 X→M 的 a 路径、M→Y|X 的 b 路径和直接效应 c′。", ("data_file", "X", "M", "Y", "covariates", "model"), "锁定时间顺序、公式、重复测量结构和可识别假设。", ("中介分析计划", "数据 QC"), "当前是 planned 统计候选；横断面数据通常不足以建立因果中介。"),
        _s("fit_path_models", "拟合路径系数", "回归/SEM 估计 a、b、c′，间接效应为 a·b。", ("分析数据", "模型公式", "缺失策略"), "在外部 statsmodels/semopy 拟合路径，检查残差、共线性和收敛。", ("路径系数", "直接/间接效应", "诊断"), "非线性/二元模型的效应尺度需特别说明。"),
        _s("bootstrap_indirect_effect", "计算间接效应区间", "a·b 的抽样分布常不对称，bootstrap 区间比正态近似更稳健。", ("拟合数据", "bootstrap_count", "seed", "聚类结构"), "按受试者/站点结构重采样并计算间接效应分布与区间。", ("间接效应区间", "bootstrap 分布"), "重采样不能修复未测混杂、反向因果或测量误差。"),
        _s("interpret_mediation", "解释中介候选", "统计中介需要时间顺序、无未测混杂和模型正确等强假设。", ("路径结果", "敏感性模型", "研究设计"), "报告效应量、区间、替代模型和敏感性，而非只报告显著路径。", ("学术解释", "假设清单"), "除非设计支持，不应使用确定的因果语言。"),
    ],
    "B16": [
        _s("standardize_brain_maps", "统一脑图空间", "空间关联要求疾病图与分子/转录注释映射到兼容空间、密度和分区。", ("brain_map", "annotation_source", "target_space", "parcellation"), "执行可追溯空间变换，处理皮层/皮层下区域并记录缺失。", ("对齐脑图", "空间 QC"), "当前 planned neuromaps/abagen 流程；重采样会引入空间平滑。"),
        _s("estimate_map_association", "估计空间关联", "Pearson/Spearman 描述图间单变量一致性；PLS 提取多注释协方差轴。", ("对齐疾病图", "注释矩阵", "association"), "计算相关或 PLS 权重，并用 bootstrap 评估区域/基因权重稳定性。", ("关联系数/PLS 成分", "权重稳定性"), "高空间相关可能来自共同空间自相关而非生物对应。"),
        _s("apply_spatial_null", "进行空间零检验", "spin/Moran/Burt 等 null 保留部分空间自相关，避免朴素独立置换失效。", ("脑图", "spatial_null", "permutations", "seed"), "用适配数据类型的 neuromaps null 生成零分布和空间校正 p 值。", ("零分布", "空间校正显著性"), "零模型选择会影响推断，必须与表面/体积/分区数据匹配。"),
        _s("interpret_and_enrich", "解释分子/基因富集", "基因集富集是在排序权重上的二级分析，需要多重比较控制。", ("稳定权重", "空间推断", "基因集数据库", "correction"), "运行富集、报告方向、效应、校正和数据库版本。", ("富集结果", "学术解释"), "空间关联和富集是候选机制，不证明表达导致影像改变。"),
    ],
    "B17": [
        _s("build_patient_network", "构建个体网络模型", "个体连接、局部动力学、传播延迟和观测模型定义虚拟患者。", ("connectivity_file", "local_model", "经验 observables", "参数先验"), "核对连接标签/长度、经验数据时间窗和可拟合参数范围。", ("个体模型配置", "输入 QC"), "外部 TVB 环境未接入时只保存配置。"),
        _s("infer_patient_parameters", "拟合个体参数后验", "Bayesian/ABC/无梯度优化以经验摘要约束非唯一的模型参数。", ("个体配置", "fit_method", "fit_parameters", "经验训练数据", "seed"), "运行外部拟合，保留后验样本、诊断、不可识别性和失败链。", ("参数后验", "拟合诊断"), "单一最优点会掩盖等效参数和不确定性。"),
        _s("simulate_interventions", "模拟基线与虚拟干预", "从后验传播而非单点参数模拟 EEG/BOLD、病理状态和干预响应分布。", ("参数后验", "intervention_protocol", "数值设置"), "对后验样本运行基线/干预模拟，计算观测统计和差值。", ("模拟观测分布", "干预差值分布"), "这是模型反事实，不是患者疗效预测。"),
        _s("validate_virtual_patient", "外部验证虚拟患者", "未用于拟合的数据和纵向观测是检验个体模型的必要条件。", ("模拟分布", "保留观测", "纵向/独立数据"), "比较 FC、PSD、状态和扰动结果，报告校准、覆盖率和失败病例。", ("验证报告", "适用范围"), "无外部验证时只能称探索性个体模型。"),
    ],
    "C01": [
        _s("validate_vep_signal", "约束 VEP 参数", "离散合成必须让基频和启用的二次谐波低于 Nyquist。", ("frequency", "harmonic_ratio", "sample_rate", "duration", "amplitude", "noise", "seed"), "检查采样和工作量边界，计算样本数。", ("有效参数", "样本数"), "参数是算法测试设置，不是推荐视觉刺激协议。"),
        _s("synthesize_vep", "生成 VEP/SSVEP", "周期稳态响应可用基频、谐波与加性噪声构造最小测试信号。", ("有效参数",), "生成 x[n]=A sin(2πfn/fs)+0.35A sin(4πfn/fs+0.3)+ε[n]。", ("合成 VEP 时序",), "内置可运行；没有通道拓扑、视觉系统传递或个体变异。"),
        _s("measure_vep", "计算幅值与 SNR", "正交投影估计基频/二次谐波幅值，剩余能量构成噪声代理。", ("合成时序", "frequency", "sample_rate"), "计算 RMS、峰峰值、两频幅值和 20log10(Afundamental/RMSresidual)。", ("VEP 指标",), "有限窗泄漏会进入 residual；noise 参数不等于直接指定 SNR。"),
        _s("interpret_vep_synthesis", "解释合成结果", "合成真值只证明信号与解码器接口工作。", ("VEP 指标", "参数快照"), "对频率、窗长和噪声做敏感性比较。", ("算法冒烟结论", "局限说明"), "不能从该模型推断真实被试可产生对应 SSVEP。"),
    ],
    "C02": [
        _s("validate_frequency_set", "校验候选频率", "频率类别必须唯一、包含参考 target，并处于采样带宽内。", ("target_frequency", "candidate_1..4", "sample_rate", "duration"), "检查四候选互异、target 在集合内、所有二次谐波低于 Nyquist 和工作量上限。", ("有效候选集",), "当前内置固定四类和总计 24 trial；target 只决定平衡序列的首个参考类别。"),
        _s("generate_balanced_trials", "生成四类平衡试次", "每个候选频率均以基频+二次谐波+噪声构造相同数量的确定性试次。", ("候选集", "amplitude", "noise", "duration", "seed"), "从 target 开始轮转四个候选，生成每类 6 次、合计 24 次；每 trial 使用 seed+index。", ("4 类×6 次平衡试次", "真实类别"), "合成类条件完全对称，不能代表真实被试跨频率差异。"),
        _s("score_frequency_projections", "计算候选投影", "每个候选的正弦/余弦投影功率可作为单通道最小解码分数。", ("平衡试次", "候选集"), "逐 trial 计算各候选幅值平方，选最大者，累计真实×预测混淆矩阵并记录第一/第二功率比。", ("预测频率", "平衡混淆矩阵", "功率边际"), "这不是 CCA/FBCCA/TRCA，也不利用多通道空间信息。"),
        _s("interpret_decoder_metric", "解释多类性能", "整体准确率、混淆矩阵与 ITR 要结合类别覆盖和独立选择时间解释。", ("混淆矩阵", "类别覆盖数", "每类试次数", "duration"), "报告 4 类覆盖、每类 6 次、整体正确率、功率边际和以 duration 计算的理论 ITR。", ("平衡解码指标", "限制说明"), "试次间隔和真实系统延迟尚未计入 ITR；合成投影基线不是组内专有算法性能。"),
    ],
    "C03": [
        _s("define_online_rates", "定义伪在线参数", "窗口、步长、拒识、准确率和链路丢失共同决定名义吞吐。", ("classes", "accuracy", "rejection", "window", "step", "processing_latency", "packet_loss"), "检查概率和时间边界，明确 accuracy 是接受后条件准确率。", ("有效代数模型",), "内置不读取连续 EEG，也不执行解码或自适应校准。"),
        _s("compute_acceptance", "计算命令接受率", "拒识与独立丢包近似下，接受比例为 (1−rejection)(1−loss)。", ("rejection", "packet_loss", "step"), "计算 accepted、60/step×accepted 的命令率及正确命令率。", ("接受比例", "命令率", "正确命令率"), "独立假设可能不符合真实网络和置信阈值行为。"),
        _s("compute_nominal_itr", "计算名义 ITR 与延迟", "标准 Wolpaw ITR 由类别数、准确率和每次独立选择时间决定。", ("classes", "accuracy", "selection_interval", "window", "latency", "accepted"), "以 selection_interval 计算 ITR 并乘 accepted；命令输出率单独按 step 计算，端到端延迟取 window+processing latency。", ("名义有效 ITR", "独立选择周期", "端到端延迟"), "selection_interval 把重叠更新与独立选择分开，但仍需真实事件日志验证。"),
        _s("interpret_online_preview", "解释吞吐预演", "代数模型适合早期容量规划，真实系统必须用事件日志测量。", ("吞吐指标", "selection_interval", "实测日志"), "比较拒识、窗长、独立选择周期和链路损失的敏感性。", ("容量结论", "实测需求"), "没有连续回放/实测时不能宣称在线 BCI 达到该性能。"),
    ],
    "C04": [
        _s("quantize_frequency", "量化到显示帧", "50% 占空方波要求半周期为整数帧。", ("refresh_rate", "requested_frequency"), "计算 h=round(refresh/(2frequest))，实际频率 factual=refresh/(2h)。", ("半周期帧数", "实际频率"), "内置只支持对称亮灭方波；不涵盖正弦亮度或相位编码。"),
        _s("plan_stimulus_cycles", "计算周期计划", "有限时长内计划周期数为 duration×factual。", ("实际频率", "duration", "dropped_frames"), "计算计划周期、频率相对误差和按掉帧比例折减的有效周期代理。", ("计划周期", "频率误差", "有效周期代理"), "掉帧不一定整周期失效，因此简单比例仅为粗略代理。"),
        _s("compare_requested_actual", "检查可实现性", "请求频率与帧量化频率的偏差会积累相位误差。", ("请求/实际频率", "时长"), "展示频率误差，并为后续逐帧时间戳计算累计相位差。", ("可实现性 QC", "相位漂移需求"), "当前 runner 未生成真实帧序列或相位轨迹。"),
        _s("require_display_measurement", "要求显示器实测", "操作系统调度、面板响应和掉帧只能由帧日志/光电二极管验证。", ("帧计划", "实测 frame_log/光电信号"), "把计划与实测刷新、相位和丢帧事件对齐。", ("实测频相 QC",), "Qt 窗口不是研究级刺激呈现器；无实测时只可报告规划值。"),
    ],
    "C05": [
        _s("define_shared_task", "定义一维共享控制", "自主与 BCI 指令按权重线性融合，并受丢失与非负安全钳制。", ("initial_distance", "autonomy_weight", "bci_noise", "autonomy_gain", "command_loss", "steps", "seed"), "建立目标距离、完成容差和随机扰动。", ("共享控制配置",), "内置是一维降阶任务，不含障碍、时延或真实设备。"),
        _s("simulate_commands", "生成并融合命令", "自主量与 BCI 量都按剩余距离反馈，BCI 再叠加高斯噪声。", ("配置",), "每步计算 autonomy=g·distance、bci=g·distance+noise，再按权重融合；负 BCI 钳零，丢包时命令归零。", ("命令轨迹", "干预事件"), "自主和 BCI 都指向同一目标，不能代表复杂共享自治。"),
        _s("update_task_progress", "更新距离与完成状态", "非负命令使一维距离单调减少，运动量不超过剩余距离。", ("命令轨迹", "完成容差"), "逐步更新 distance、累计 path，并在 distance≤0.05 m 时结束。", ("距离轨迹", "完成状态"), "路径长度几乎等于初始距离减终值，不是独立路径效率指标。"),
        _s("score_shared_control", "计算任务与干预指标", "完成率、进度、误差和互斥干预原因应分别统计。", ("距离轨迹", "干预事件", "执行步数"), "计算终值、进度、完成率及按 step 去重的干预率，并区分负命令/丢包。", ("共享控制指标", "事件构成"), "内置可运行但不复现 HMCL、PPO、SAC 或真实安全性能。"),
    ],
    "C06": [
        _s("define_ground_scene", "定义地面场景", "地图、机器人运动学、起终位姿和碰撞几何限定可达空间。", ("map_file", "robot_model", "start_pose", "goal_pose", "collision_radius"), "验证地图尺度、位姿坐标和机器人 footprint。", ("场景模型", "几何 QC"), "当前 planned；缺地图/适配器时只保存配置。"),
        _s("model_bci_commands", "建模 BCI 指令", "混淆、拒识、延迟和丢包把理想高级命令转换为带误差事件流。", ("BCI 混淆矩阵", "置信阈值", "latency", "loss", "seed"), "按任务真值采样命令及时间戳，保留错误/拒识原因。", ("BCI 事件流", "误差真值"), "分布必须由真实解码器数据校准。"),
        _s("simulate_ground_motion", "规划并推进机器人", "A*/DWA/RRT 与差速/Ackermann 运动学根据命令更新位姿。", ("场景", "事件流", "planner", "速度/转向约束"), "由未来 NLabSim 2D 或外部 Webots/ROS2 适配器推进并检测碰撞。", ("位姿轨迹", "控制日志", "碰撞事件"), "当前未实现，不得生成伪成功轨迹。"),
        _s("assess_ground_task", "评估导航任务", "到达率、碰撞、路径比、TTC、jerk 与命令负荷共同描述性能。", ("轨迹", "事件", "最短可行路径"), "计算任务指标和失败案例，并与无 BCI/纯自治基线比较。", ("导航指标", "基线对照"), "仿真通过仍需真实机器人、网络和急停验收。"),
    ],
    "C07": [
        _s("validate_arm_model", "验证机械臂与任务", "URDF、关节限位、碰撞几何和末端坐标定义可行构型空间。", ("urdf_file", "end_effector", "initial_joints", "target_pose"), "解析模型，检查初值、目标可达性和单位。", ("机械臂模型", "任务 QC"), "当前 planned；缺 URDF 时不能执行。"),
        _s("decode_arm_intent", "生成 BCI 选择事件", "选择、取消、执行和停止需通过置信阈值、debounce 与延迟进入状态机。", ("BCI 命令", "confidence_threshold", "latency", "任务目标"), "生成带置信与时间戳的目标/动作事件并应用安全拒识。", ("意图事件流",), "没有真实 EEG 回放时只能使用明确标注的合成事件。"),
        _s("plan_arm_motion", "求解 IK 与运动规划", "逆运动学和采样/Cartesian 规划在关节、速度和碰撞约束内连接构型。", ("机械臂模型", "意图事件", "planner", "限制"), "由未来解析器或外部 PyBullet/ROS2 计算关节与末端轨迹。", ("关节轨迹", "规划状态", "碰撞检查"), "当前无机械臂型号与适配器，不声称规划可运行。"),
        _s("score_grasp_task", "评估抓取任务", "末端误差、碰撞、规划/执行时长和成功判据共同决定任务结果。", ("轨迹", "目标姿态", "grasp_tolerance", "事件流"), "计算成功率、误差、控制负荷和安全停止，并与共享自治基线对比。", ("抓取指标", "失败案例"), "仿真成功不保证真实抓取力、接触或设备安全。"),
    ],
    "C08": [
        _s("define_uav_mission", "定义无人机任务", "世界、航点、飞行器动力学、风、障碍和地理围栏限定任务。", ("world_file", "vehicle_model", "waypoints", "wind", "geofence"), "验证坐标系、航点可达、速度上限和 failsafe。", ("飞行任务", "场景 QC"), "当前 planned，不能用于真实空域放飞。"),
        _s("model_remote_bci", "建模远程 BCI 链路", "置信、延迟、抖动和丢包影响高级命令及失联策略。", ("BCI 阈值", "network_latency/loss", "failsafe", "seed"), "生成命令事件、网络故障和 failsafe 触发真值。", ("远程事件流", "故障真值"), "真实网络故障通常相关，独立丢包只是初始近似。"),
        _s("simulate_flight", "推进飞行动力学", "点质量或 Webots 模型依据控制器、风和约束更新位置、速度和姿态。", ("任务", "事件流", "vehicle_model", "controller"), "由未来点质量/外部 Webots 适配器运行碰撞、围栏和能量代理。", ("三维轨迹", "控制/安全日志"), "当前没有控制器和场景资产时只保存配置。"),
        _s("assess_uav_mission", "评估任务与安全", "到达、碰撞、围栏、控制干预、能耗代理和 failsafe 共同描述性能。", ("轨迹", "安全日志", "航点真值"), "计算完成率、轨迹误差、违规和故障恢复，并与纯自治基线对照。", ("无人机指标", "失败案例"), "软件仿真不能替代飞控、通信、法规和实机安全验证。"),
    ],
    "C09": [
        _s("calibrate_hand_model", "校准手与外骨骼", "个体 ROM、关节轴、速度/扭矩界限和设备几何定义安全运动空间。", ("hand_model", "DOFs", "initial/target angles", "ROM", "torque/speed limits"), "检查目标处于个体与设备共同可行域。", ("校准运动模型", "安全边界"), "当前 planned；通用默认不能替代患者和设备校准。"),
        _s("decode_hand_commands", "转换 BCI 命令", "张开、闭合、停止等离散意图需置信、拒识和延迟规则。", ("BCI 命令", "confidence", "latency", "stop"), "生成带时间戳命令并执行停止/超限优先级。", ("动作事件流",), "没有回放数据时只能明确标注为合成命令。"),
        _s("simulate_assisted_motion", "模拟助力运动", "运动剖面与 assistance_gain 在 ROM、速度、扭矩和接触约束下推进关节。", ("运动模型", "事件流", "assistance_gain", "运动剖面"), "由未来运动学或外部 MuJoCo/OpenSim 适配器生成角度/扭矩轨迹。", ("关节轨迹", "限位/急停事件"), "当前不含肌骨、生物力学或真实执行器。"),
        _s("assess_hand_safety", "评估动作与安全", "动作时间、目标误差、限位、扭矩和急停是基本结果。", ("轨迹", "安全边界", "目标"), "计算任务成功、误差、约束违规和患者特异安全裕度。", ("外骨骼指标", "违规案例"), "仿真不能证明患者耐受性或治疗效果。"),
    ],
    "C10": [
        _s("define_adaptive_task", "定义训练/代理任务", "增量学习、深度解码和 LLM-BMI 代理有不同输入、输出和验证单位。", ("task", "dataset_manifest", "preprocessing_config", "split_strategy"), "锁定受试者/会话划分、类别顺序、代理工具和主要指标。", ("实验计划", "泄漏 QC"), "当前 planned 训练沙箱，不冒充组内专有算法复现。"),
        _s("fit_baseline_and_model", "训练基线与候选模型", "监督预处理和模型更新必须只使用当前训练时点可见数据。", ("训练数据", "model", "epochs", "learning_rate", "replay_buffer", "seed"), "先拟合线性基线，再按任务训练深度/增量模型；LLM 模式只记录非秘密端点和工具 schema。", ("模型/checkpoint", "训练日志"), "任何密钥不得写入项目状态；外部模型输出需版本化。"),
        _s("evaluate_adaptation", "评估学习、遗忘与代理行为", "跨会话准确率矩阵可导出平均准确率、遗忘、前向/后向迁移。", ("模型", "保留会话", "代理任务真值"), "计算分会话性能、校准、遗忘/迁移；代理模式回放工具调用和错误恢复。", ("跨会话指标", "代理事件链"), "会话内随机切分会高估跨会话适应。"),
        _s("interpret_adaptive_ai", "解释泛化与安全", "改进必须超过静态/重训基线，并在独立受试者和失败场景验证。", ("适应指标", "基线", "外部数据", "失败日志"), "比较成本、遗忘、数据需求、错误动作和拒识。", ("模型卡", "适用范围"), "训练性能不等于实时 BMI、代理安全或神经机制证据。"),
    ],
    "D01": [
        _s("configure_bubble_system", "定义泡群与介质", "泡半径、间距、组织黏弹性和边界条件决定耦合径向动力学。", ("R0", "bubble_count", "D/位置", "G", "介质参数"), "检查泡不重叠、距离单位、半径分布和脚本所需状态参数。", ("泡群初值", "几何 QC"), "现有 MATLAB 外部模型只确认短程与 20 周期数值验收。"),
        _s("construct_acoustic_drive", "构造双频驱动", "两频声压及相位构成外部压力 forcing，并可能与泡间散射耦合。", ("f1", "f2", "p1", "p2", "phase_offset", "cycles"), "生成驱动时序和积分区间，检查最高频率与 MaxStep。", ("声学驱动", "tspan"), "给定压力是模型输入，不是安全或治疗建议。"),
        _s("integrate_bubble_odes", "积分耦合泡方程", "Rayleigh–Plesset/Keller–Miksis 类 ODE 结合泡壁、介质和相互作用项求 R(t)。", ("泡群初值", "声学驱动", "ODE 参数", "rtol/atol/max_step"), "调用现有 MATLAB ODE45 脚本，分别运行耦合/无耦合并记录收敛和运行时。", ("R(t)", "壁速度", "求解日志"), "NLabSim 不内置该方程；必须在 Augusta MATLAB 环境执行。"),
        _s("analyze_bubble_response", "分析相互作用与频谱", "归一化半径、频谱、相图和耦合差可描述非线性响应。", ("耦合/无耦合轨迹", "驱动频率"), "计算 R/R0、峰值壁速、轨迹差、谐波/次谐波和参数扫描热图。", ("微泡响应指标", "频谱", "收敛证据"), "未做长程、方程逐式和实验验证前，不解释为空化阈值或生物效应。"),
    ],
    "D02": [
        _s("select_bubble_equations", "选择泡与包膜模型", "Rayleigh–Plesset、Keller–Miksis、Gilmore 及 Marmottant/Church 有不同可压缩性和壳假设。", ("bubble_model", "shell_model", "R0", "介质/气体/壳参数"), "锁定方程版本、状态变量、单位和适用马赫数/半径范围。", ("方程规格", "参数来源"), "当前 planned；未逐式核对前不执行或显示可用。"),
        _s("define_pulse_and_events", "定义声脉冲与事件", "有限周期包络、峰值负压和相位驱动非线性振荡，壳屈曲/破裂是事件边界。", ("drive_frequency", "pressure", "pulse_cycles", "phase", "壳阈值"), "构造 forcing 和事件函数，设置仿真时长与初值。", ("驱动函数", "事件定义"), "事件阈值须来自具体模型/制剂，不能混用。"),
        _s("solve_nonlinear_bubble", "求解非线性 ODE", "自适应 ODE/刚性求解器在容差控制下积分半径、壁速和可选泡内状态。", ("方程规格", "驱动", "solver", "tolerances"), "未来 MATLAB/SciPy 适配器运行基准与步长/容差收敛测试。", ("状态轨迹", "事件", "数值 QC"), "目前无已验证 runner，不能用规划参数生成伪结果。"),
        _s("map_nonlinear_regimes", "绘制非线性与阈值图", "频谱、Poincaré/分岔和扫参可区分周期、次谐波与复杂响应。", ("轨迹", "频率/压力/半径扫描"), "计算散射谱、最大膨胀、相图、分岔和事件阈值并与文献图复现。", ("响应图谱", "复现误差"), "数值复杂性不等同于体内空化；需实验标定。"),
    ],
    "D03": [
        _s("discretize_acoustic_domain", "离散声学区域", "k-Wave 的 k-space 伪谱法要求网格解析最短波长并以 PML 吸收边界。", ("dimension", "grid_size/spacing", "PML", "声速/密度/吸收图"), "检查数组形状、单位、每波长点数、内存和 PML 与物理域分离。", ("k-Wave grid/medium", "资源估算"), "外部 k-Wave 1.4.1 与 PROTEUS 的 1.3 必须隔离。"),
        _s("define_source_sensor", "定义声源与传感器", "源 mask、波形和传感器 mask/record 决定离散边界激励及观测算子。", ("source_mask", "frequency/pressure", "waveform", "sensor_mask/record"), "核对 mask 与网格、波形带宽、焦点延迟和记录变量 p/u/p_max。", ("source", "sensor", "时序配置"), "压力输入和探头参数必须有物理单位与来源。"),
        _s("run_kwave_solver", "执行 k-Wave", "一阶声学方程在异质、吸收及可选非线性介质中按 CFL 时间步传播。", ("grid/medium", "source/sensor", "CFL/end_time", "backend"), "调用外部 MATLAB/C++/CUDA 1.4.1，收集 sensor_data、日志、峰值场和性能。", ("压力/速度时序", "场数据", "求解日志"), "未绑定外部引擎时只保存配置；不能由 NLabSim 内置近似替代。"),
        _s("quantify_acoustic_focus", "量化声场与聚焦", "焦点、FWHM、旁瓣、增益和传感器频谱描述声场而非生物效应。", ("场数据", "目标坐标", "传感器时序"), "计算时空峰值/RMS、轴横剖面、−6 dB 宽度、旁瓣和网格收敛。", ("声场指标", "切片/剖面", "数值 QC"), "个体经颅解释还需颅骨、吸收、校准和测量验证。"),
    ],
    "D04": [
        _s("validate_array_geometry", "校验均匀线阵", "孔径、焦深、阵元数、频率和均匀声速定义近轴轴上聚焦几何。", ("frequency", "sound_speed", "aperture", "focus_depth", "elements"), "检查正值与单位，计算波长 λ=c/f 和 f-number=depth/aperture。", ("波长", "f-number"), "内置只用有效孔径，不含 pitch、指向性、吸收、颅骨或非线性。"),
        _s("compute_focus_delay", "计算边缘聚焦延迟", "轴上几何聚焦补偿边缘与中心传播路径差。", ("aperture", "focus_depth", "sound_speed"), "计算 Δt=(√(depth²+(aperture/2)²)−depth)/c。", ("边缘延迟",), "这是中心到边缘的单一延迟摘要，不是完整阵元 delay law。"),
        _s("estimate_beamwidth_gain", "估计束宽与相干增益", "均匀矩形孔径近轴近似给出 −6 dB 横向宽约 0.886λF#。", ("λ", "f-number", "elements"), "计算近似束宽与 20log10(N) 的每阵元等幅压力增益。", ("近似束宽", "理想增益"), "固定总功率时增益归一化不同；公式不适合所有孔径和加窗。"),
        _s("interpret_array_preview", "解释解析预演", "解析式适合快速尺度检查，研究级焦点必须由全波模型和测量复核。", ("解析指标", "element_pitch/apodization", "外部声场"), "比较 k-Wave/水听器的 FWHM、焦点和旁瓣。", ("基线偏差", "升级需求"), "默认 1 MHz 是演示值，不是临床或治疗推荐。"),
    ],
    "D05": [
        _s("validate_acoustic_carriers", "校验两路声载波", "同一点两标量声压的频率、幅值和相位决定解析叠加。", ("frequency_1/2", "pressure_1/2", "phase_offset"), "检查有限数、单位和非负幅值，区分同频/异频。", ("有效载波参数",), "内置不含空间传播、介质或泡动力学。"),
        _s("derive_acoustic_envelope", "推导声压包络", "异频拍频为 |f1−f2|，理想包络极值为 P1+P2 与 |P1−P2|。", ("有效载波参数",), "计算拍频、中心频率、包络极值；同频用相量合成。", ("拍频", "包络极值", "中心频率"), "声压包络不是强度、机械指数或神经有效剂量。"),
        _s("compute_phase_timing", "计算包络相位时序", "相位差改变异频包络的时间原点，并决定同频合成幅值。", ("频差", "phase_offset", "包络极值"), "求首次峰值 μs 和调制度。", ("首次峰值", "调制度"), "连续波解析不包含 pulse envelope 和传播相位。"),
        _s("interpret_acoustic_ti", "解释 TI-tFUS 预演", "标量解析可检查频差与幅值失配，但不能证明空间 TI 焦点或神经调控。", ("包络指标", "外部 k-Wave/泡模型需求"), "比较参数扫描并列出需外接的空间场、颅骨和多尺度响应。", ("敏感性结论", "局限说明"), "默认声压仅为演示值，不是治疗参数。"),
    ],
    "D06": [
        _s("calibrate_cavitation_inputs", "校准声场与监测", "空化代理必须把压力场、被动接收 RF、探头响应和无泡基线置于共同单位。", ("pressure_field", "cavitation_data", "baseline_data", "hydrophone/receiver calibration"), "核对时间、频率、空间、增益和饱和，建立基线噪声分布。", ("校准 RF", "输入 QC"), "当前 planned 分析；无标定不能判断 BBB 开放或安全。"),
        _s("extract_cavitation_features", "提取空化频谱特征", "次谐波/超谐波和宽带能量分别是稳定/惯性空化的常用但非特异代理。", ("校准 RF", "center_frequency", "subharmonic/broadband bands"), "计算每脉冲 PSD/时频、基线校正带能量和设备谐波排除。", ("频谱特征", "脉冲级代理"), "频带定义必须与接收带宽和系统噪声匹配。"),
        _s("aggregate_dose_proxy", "聚合剂量与空间图", "脉冲级代理可按 PRF、周期和空间位置累积为剂量代理。", ("脉冲特征", "声学协议", "pressure field"), "计算时间累积、空间映射、bootstrap 区间和超限事件。", ("剂量代理", "置信区间", "超限日志"), "累积公式须由实验校准，不能自动转换为生物剂量。"),
        _s("interpret_bbb_safety", "解释 BBB/安全证据", "阈值只有在动物/临床真值上校准并外部验证才有诊断意义。", ("代理/区间", "threshold_method", "标定标签"), "用 ROC/校准评估阈值，报告假阳/假阴和分布外样本。", ("校准报告", "适用范围"), "缺真值时只报告声学代理，不标记 BBB 已开放或安全。"),
    ],
    "D07": [
        _s("prepare_proteus_truth", "准备血管与泡群真值", "CEUS 模拟由血管几何、流场、微泡轨迹和散射参数定义可观察真值。", ("vascular_geometry", "flow_field", "bubble_count/radius", "seed"), "用官方 PROTEUS 生成/载入轨迹，检查泡位于血管、时间步和速度单位。", ("泡轨迹真值", "场景 QC"), "外部 PROTEUS 使用其独立 k-Wave 1.3，不能静默换成 1.4.1。"),
        _s("simulate_pressure_field", "模拟发射声场", "探头几何、发射序列和介质通过 k-Wave 决定时空压力。", ("probe_geometry", "transmit_sequence", "PROTEUS settings", "medium"), "调用官方 pressure-field 流程并记录 CPU/GPU、网格、PML 和版本。", ("压力场", "求解日志"), "默认物理设置计算量大；test_settings 只证明安装可运行。"),
        _s("simulate_rf_channels", "生成非线性 RF 通道", "压力作用于移动微泡散射体，接收孔径和带宽形成通道 RF。", ("压力场", "泡轨迹", "探头接收模型", "noise"), "调用官方 RF data 模拟，保存原始通道、时间轴和真值关联。", ("RF 通道数据", "散射真值"), "NLabSim 只调度/索引外部输出，不伪造 PROTEUS 结果。"),
        _s("reconstruct_and_validate_ulm", "重建 CEUS/ULM 并验证", "波束形成、定位和跟踪应对照已知微泡/血管真值量化误差。", ("RF 数据", "reconstruction", "ULM localization", "真值"), "生成 B-mode/CEUS/ULM，计算定位、轨迹、分辨率和血管恢复误差。", ("重建图像", "ULM 指标", "失败案例"), "深度模型需独立训练/测试；漂亮图像不等于物理准确。"),
    ],
    "D08": [
        _s("define_thermal_problem", "定义热/溶栓问题", "生物热、消融与微泡机械溶栓是不同模型，不能用同一剂量方程替代。", ("mode", "pressure_field", "tissue_properties", "初始/边界条件", "声学协议"), "按 mode 选择热方程或额外血栓/微泡模型，核对单位和空间网格。", ("多物理配置", "输入 QC"), "当前 planned；未绑定 BabelBrain/HITU/k-Wave/COMSOL 时不执行。"),
        _s("compute_heat_source", "计算吸收热源", "时均声强与吸收产生体积热源，脉冲占空决定平均沉积。", ("压力/强度场", "频率", "吸收", "duty_cycle"), "由外部引擎计算 Q(x,t)，并检查声场到热网格映射。", ("热源场",), "非线性、空化和灌注变化会使简单热源近似失效。"),
        _s("solve_bioheat_or_lysis", "求解温度/溶栓代理", "Pennes 生物热方程结合导热、灌注和热源；溶栓还需流体/微泡机械模型。", ("热源", "组织参数", "time_step", "clot/bubble model"), "外部求解温度并计算 CEM43/Arrhenius；溶栓模式单独求机械/流动代理。", ("温度场", "热剂量/损伤代理", "溶栓代理"), "没有收敛和实验标定时不报告组织损伤或溶栓率。"),
        _s("interpret_thermal_outcome", "解释热与机械结果", "最大温升、剂量体积和不确定性需与实测温度/组织结果对照。", ("场结果", "校准数据", "边界敏感性"), "计算温升、剂量-体积、热点及参数敏感性，分开呈现热和机械机制。", ("多物理报告", "适用范围"), "仿真代理不是治疗安全或有效性结论。"),
    ],
    "D09": [
        _s("characterize_transducer", "表征换能器", "阵元几何、材料、冲激响应和驱动共同定义带宽、相位和辐射孔径。", ("transducer_model", "impulse_response", "drive_waveform", "apodization"), "核对阵元位置、pitch/kerf、响应单位和电声时间基准。", ("换能器模型", "输入 QC"), "外部 k-Wave/FOCUS/Field II/COMSOL 负责物理场。"),
        _s("simulate_scan_field", "模拟三维扫描声场", "每个扫描位姿和驱动相位对应一个时空声场，可组合为数字孪生。", ("换能器模型", "medium_file", "scan_path", "field_engine"), "调用外部引擎计算各位置场、轴横剖面和频响。", ("仿真扫描场", "性能日志"), "未绑定引擎时只保存配置，不生成合成测量。"),
        _s("register_measurements", "配准水听器实测", "仿真与测量比较要求坐标、时间、增益和探头方向统一。", ("measured_field", "scan_path", "calibration", "registration"), "校正水听器响应，配准网格并传播配准误差。", ("对齐测量场", "配准 QC"), "无实测时不能称为数字孪生校准。"),
        _s("quantify_twin_error", "量化仿真-测量误差", "残差场、剖面、焦点偏移和频响差比单一相关更完整。", ("仿真场", "测量场", "comparison_metric"), "计算 RMSE/NRMSE、相关、焦点/FWHM/旁瓣差和 Bland–Altman 类摘要。", ("残差图", "误差指标", "校准结论"), "相关高仍可能有幅值或空间偏差；误差需按用途判定。"),
    ],
    "D10": [
        _s("define_multiscale_coupling", "定义声-通道-神经元链", "声场通过假设的机械耦合改变通道门控，再产生膜电流和神经响应。", ("pressure_field", "mechanosensor_model", "expression_map", "coupling_model"), "明确每层状态、单位、参数来源和空间映射。", ("多尺度模型规格", "假设清单"), "当前 planned；无组内可复现系统模型时不执行。"),
        _s("solve_channel_gating", "计算机械敏感通道", "门控 ODE/现象学函数把压力、膜张力或空化代理映射为开放概率和电流。", ("声学输入", "channel_parameters", "expression"), "未来定制 ODE 求解通道开放与 Ichannel=g·Popen·(Vm−Erev)。", ("开放概率", "通道电流"), "耦合函数必须实验校准，不能默认把声压直接当通道激活。"),
        _s("integrate_neuron_response", "积分神经元响应", "HH/AdEx/NEURON 模型把通道电流加入膜方程并产生膜电位/放电。", ("通道电流", "neuron_model/parameters", "time_step", "noise"), "求解 Vm 和 spike，检查时间步与无刺激基线。", ("膜电位", "spike/current 指标"), "细胞模型输出不等于组织/行为效应。"),
        _s("interpret_sonogenetic_model", "解释剂量反应与不确定性", "跨层参数不确定性应传播到电流、放电和响应阈值分布。", ("多尺度输出", "calibration_data", "参数先验"), "做参数扫描/后验预测并与体外/体内数据对照。", ("剂量反应", "不确定性", "适用范围"), "该模型只能生成机制候选，不证明声遗传有效或安全。"),
    ],
    "D11": [
        _s("identify_acousto_magnetic_plant", "定义声-磁被控对象", "脑状态代理、声/磁执行器传递和反馈观测共同构成多输入闭环。", ("state_model", "transfer_model", "声/磁 protocol", "target_profile"), "核对状态量、采样时间、输入单位、交互项和约束。", ("闭环对象规格", "假设清单"), "当前是专利方向 planned 占位，明确不包含磁热。"),
        _s("design_controller", "设计双执行器控制器", "PID/LQR/MPC 根据误差和模型分配声、磁控制，同时满足约束。", ("对象规格", "controller", "controller_parameters", "constraints"), "未来 MATLAB/Simulink 或 Python 计算控制律、稳定性和可行域。", ("控制器配置", "稳定性条件"), "没有经数据辨识的 plant 时只可做假设模型。"),
        _s("simulate_delays_faults", "模拟延迟与故障", "反馈延迟、抖动、传感丢失和执行器故障可能破坏稳定性。", ("控制器", "sample_time", "feedback_delay", "fault_scenarios", "seed"), "运行基线与故障 Monte Carlo，记录状态、双控制量、饱和和安全停机。", ("闭环轨迹", "故障日志"), "当前未实现适配器时不能显示为成功仿真。"),
        _s("assess_closed_loop", "评估稳定与约束", "跟踪误差、控制负荷、稳定裕度、超调和约束违规共同表征控制。", ("闭环轨迹", "目标", "constraints"), "计算指标、失败概率和参数敏感性，并与单执行器基线比较。", ("控制指标", "鲁棒性报告"), "代理稳定不证明声/磁神经效应或患者安全。"),
    ],
    "D12": [
        _s("align_bci_state_stream", "对齐脑状态流", "EEG/fUS 特征、解码模型和时间戳必须在共同闭环时基上。", ("state_input", "decoder_model", "window", "update_interval"), "核对数据/模型版本、特征定义、延迟和缺失，建立回放流。", ("状态事件流", "感知 QC"), "当前 planned 编排；无外部系统时只做离线配置/回放。"),
        _s("define_tfus_controller", "定义 tFUS 控制", "控制器把状态误差转换为受协议与安全包络限制的 tFUS 命令。", ("target_state", "tfus_protocol", "response_model", "controller/parameters", "safety_constraints"), "建立阈值/PID/MPC/policy、饱和、停止和失联规则。", ("闭环控制规格",), "response model 必须经实验辨识；不得用演示参数推断疗效。"),
        _s("replay_closed_loop", "回放端到端闭环", "感知窗、解码、控制、链路和执行延迟按事件顺序决定闭环行为。", ("状态流", "控制规格", "system_latency", "stop_rules", "seed"), "未来软件在环逐事件生成状态估计、tFUS 命令、模型响应和安全事件。", ("状态/命令轨迹", "延迟瀑布", "安全日志"), "没有真实响应和 tFUS 设备时不能显示为真实闭环成功。"),
        _s("evaluate_ultrasound_bci", "评估信息、控制与安全", "解码性能、独立选择率、跟踪误差、总延迟和约束违规需联合报告。", ("闭环日志", "任务真值", "trials", "安全包络"), "计算混淆/校准、控制指标、停止正确性和故障恢复，并与开环/无刺激基线对照。", ("闭环评估", "失败案例", "适用范围"), "软件在环结果不等于临床有效性或设备安全性。"),
    ],
}


EXPECTED_CODES = tuple(
    [f"A{index:02d}" for index in range(1, 14)]
    + [f"B{index:02d}" for index in range(1, 18)]
    + [f"C{index:02d}" for index in range(1, 11)]
    + [f"D{index:02d}" for index in range(1, 13)]
)


def validate_workflow_steps(value: Any) -> list[dict[str, Any]]:
    """Validate dynamic workflow data and return a detached copy."""
    required_fields = {"id", "title", "principle", "inputs", "operation", "outputs", "analysis"}
    if not isinstance(value, list) or not 4 <= len(value) <= 7:
        raise ValueError("实验流程必须包含 4–7 个步骤")
    seen: set[str] = set()
    for step in value:
        if not isinstance(step, dict) or set(step) != required_fields:
            raise ValueError("实验流程步骤字段无效")
        step_id = step["id"]
        if (
            not isinstance(step_id, str)
            or not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", step_id)
            or step_id in seen
        ):
            raise ValueError("实验流程步骤 id 无效或重复")
        seen.add(step_id)
        for field in ("title", "principle", "operation", "analysis"):
            if not isinstance(step[field], str) or not step[field].strip():
                raise ValueError(f"实验流程步骤 {field} 不能为空")
        for field in ("inputs", "outputs"):
            items = step[field]
            if (
                not isinstance(items, list)
                or not items
                or not all(isinstance(item, str) and item.strip() for item in items)
            ):
                raise ValueError(f"实验流程步骤 {field} 必须是非空字符串列表")
    return deepcopy(value)


def experiment_workflow(code: str) -> list[dict[str, Any]]:
    """Return a validated, isolated copy of one experiment workflow."""
    try:
        return validate_workflow_steps(EXPERIMENT_WORKFLOWS[code])
    except KeyError as error:
        raise KeyError(f"未知实验编号：{code}") from error


def validate_experiment_workflows() -> None:
    if tuple(EXPERIMENT_WORKFLOWS) != EXPECTED_CODES:
        raise ValueError("实验流程必须按 A01–D12 完整排列")
    for code, steps in EXPERIMENT_WORKFLOWS.items():
        try:
            validate_workflow_steps(steps)
        except ValueError as error:
            raise ValueError(f"{code}：{error}") from error


validate_experiment_workflows()
