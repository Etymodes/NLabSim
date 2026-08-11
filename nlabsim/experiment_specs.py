from __future__ import annotations

from copy import deepcopy
from decimal import Decimal, InvalidOperation
from typing import Any


PARAMETER_KINDS = frozenset(
    {"float", "int", "choice", "bool", "file", "directory", "text"}
)


def _p(
    name: str,
    label: str,
    value: str,
    unit: str = "",
    kind: str = "float",
    minimum: str = "",
    maximum: str = "",
    step: str = "",
    choices: tuple[str, ...] = (),
    required: bool = True,
    section: str = "科学参数",
    description: str = "",
) -> dict[str, Any]:
    return {
        "name": name,
        "label": label,
        "value": value,
        "default": value,
        "unit": unit,
        "kind": kind,
        "minimum": minimum,
        "maximum": maximum,
        "step": step,
        "choices": list(choices),
        "required": required,
        "section": section,
        "description": description,
    }


def _v(
    title: str,
    kind: str,
    x_label: str,
    y_label: str,
    data_format: str,
    image_format: str,
    description: str,
) -> dict[str, str]:
    return {
        "title": title,
        "kind": kind,
        "x_label": x_label,
        "y_label": y_label,
        "data_format": data_format,
        "image_format": image_format,
        "description": description,
    }


def _e(
    parameters: list[dict[str, Any]], visualizations: list[dict[str, str]]
) -> dict[str, Any]:
    return {"parameters": parameters, "visualizations": visualizations}


EXPERIMENT_SPECS: dict[str, dict[str, Any]] = {
    "A01": _e(
        [
            _p("duration", "时长", "4", "s", minimum="0.5", maximum="30", step="0.5", description="合成信号持续时间。"),
            _p("sample_rate", "采样率", "250", "Hz", minimum="50", maximum="2000", step="1", description="必须高于所有保留频率的两倍。"),
            _p("alpha_frequency", "α 频率", "10", "Hz", minimum="1", maximum="80", step="0.1", description="α 分量中心频率。"),
            _p("alpha_amplitude", "α 幅值", "12", "μV", minimum="0", maximum="500", step="0.1", description="α 正弦分量峰值。"),
            _p("beta_frequency", "β 频率", "20", "Hz", minimum="1", maximum="100", step="0.1", description="须与 α 频率不同。"),
            _p("beta_amplitude", "β 幅值", "5", "μV", minimum="0", maximum="500", step="0.1", description="β 正弦分量峰值。"),
            _p("noise", "白噪声标准差", "3", "μV", minimum="0", maximum="500", step="0.1", description="高斯白噪声标准差，不等同于指定 SNR。"),
            _p("seed", "随机种子", "2026", "整数", "int", "0", "2147483647", "1", description="保证合成数据可复现。"),
            _p("line_noise", "工频干扰", "关闭", "", "choice", choices=("关闭", "50 Hz", "60 Hz"), required=False, section="高级参数", description="仅用于后续扩展；当前 runner 不注入工频。"),
        ],
        [
            _v("单通道合成序列", "单通道时序折线图", "时间 (s)", "幅值 (μV)", "内置下采样 plot data/JSON", "SVG/PNG", "仅显示一条 α+β+高斯噪声序列；没有导联位置、跨通道关系或真实 EEG 生理含义。"),
            _v("离散频率幅值投影", "指定频率正弦/余弦投影扫描（非 PSD）", "投影频率 (Hz)", "估计幅值 (μV)", "内置下采样 plot data/JSON", "SVG/PNG", "逐频率计算有限窗离散相关幅值；不是 Welch/多锥 PSD，纵轴也不是 μV²/Hz。"),
        ],
    ),
    "A02": _e(
        [
            _p("source_kind", "MNE 数据对象", "Raw", "", "choice", choices=("Raw", "Epochs", "Evoked"), section="数据输入", description="声明源文件包含连续数据、试次或已平均诱发响应；兼容矩阵为 raw_qc=Raw，psd=Raw/Epochs，evoked=Raw/Epochs/Evoked，tfr=Raw/Epochs。"),
            _p("mne_file", "MNE 源文件", "", "", "file", required=True, section="数据输入", description="真实 Raw/Epochs/Evoked 文件；由对应 MNE reader 读取且源文件保持不变，v0.4 worker 不另存派生 FIF。"),
            _p("events_file", "事件文件", "", "", "file", required=False, section="数据输入", description="Raw 分段时使用的 MNE 可读 event 文件；留空时使用 Raw annotations，Epochs/Evoked 源也可留空。"),
            _p("event_id", "事件选择", "all", "", "text", required=False, section="数据输入", description="Raw/Epochs 的 all 保留并显式合并全部可用事件；Evoked 每次须选择一个精确 condition 名或零基索引，多条件 Evoked 不接受 all。"),
            _p("analysis_mode", "本次分析", "raw_qc", "", "choice", choices=("raw_qc", "psd", "evoked", "tfr"), section="分析协议", description="一次 worker 请求生成一类可审计结果；raw_qc 直接显示源文件 samples，psd/evoked/tfr 才在内存副本上按参数预处理。"),
            _p("channel_picks", "通道类型选择", "eeg,mag,grad", "", "text", section="通道与显示", description="逗号分隔的 MNE channel types；EEG、mag、grad 始终分别缩放、绘图和汇总，绝不混用物理单位。"),
            _p("exclude_bads", "排除 info['bads']", "true", "", "bool", section="通道与显示", description="psd/evoked/tfr 是否从内存分析副本排除已标记坏道；raw_qc 保留并标红坏道，以检查源 samples。"),
            _p("display_tmin", "原始波形起点", "0", "s", minimum="0", maximum="100000", step="0.1", section="通道与显示", description="Raw 堆叠浏览窗口起点；不得超出记录时长。"),
            _p("display_duration", "原始波形窗口", "10", "s", minimum="0.1", maximum="300", step="0.5", section="通道与显示", description="堆叠波形显示时长；仅影响 stacked artifact 及其窗口级 QC 指标，不裁剪其他 mode 的分析输入。"),
            _p("eeg_reference", "EEG 参考", "保持原参考", "", "choice", choices=("保持原参考", "平均参考"), section="预处理", description="只作用于 EEG；MEG 不做电位重参考。v0.4 worker 支持保持源参考或应用平均参考。"),
            _p("low_cut", "高通截止", "0.5", "Hz", minimum="0", maximum="100", step="0.1", section="预处理", description="零表示不新增高通；必须记录源数据已有滤波。"),
            _p("high_cut", "低通截止", "45", "Hz", minimum="1", maximum="1000", step="0.5", section="预处理", description="必须低于源数据 Nyquist 频率。"),
            _p("notch_frequencies", "陷波频率", "50", "Hz", "text", required=False, section="预处理", description="逗号分隔频率；留空表示不新增陷波，不能掩盖未经检查的线噪声。"),
            _p("resample_rate", "重采样率", "0", "Hz", minimum="0", maximum="5000", step="1", required=False, section="预处理", description="零表示保持原采样率；非零值必须满足分析频带与事件时序要求。"),
            _p("bad_channels", "附加坏道", "", "", "text", required=False, section="预处理", description="逗号分隔通道名；与源文件 info['bads'] 合并并写入 QC。"),
            _p("artifact_policy", "伪迹处理策略", "仅生成 QC 不自动修复", "", "choice", choices=("仅生成 QC 不自动修复", "应用源文件已有 SSP"), section="预处理", description="v0.4 首版不自动拟合 ICA；已有 bads 由 exclude_bads 控制，epoch 自动遵循 annotations，选择 SSP 时只应用源文件已有投影，全部进入日志。"),
            _p("epoch_tmin", "分段起点", "-0.2", "s", minimum="-20", maximum="20", step="0.01", section="分段与诱发", description="从 Raw 构建 Epochs 时相对事件的起点。"),
            _p("epoch_tmax", "分段终点", "0.8", "s", minimum="-20", maximum="60", step="0.01", section="分段与诱发", description="必须大于分段起点。"),
            _p("baseline", "基线区间", "-0.2,0", "s", "text", section="分段与诱发", description="两个逗号分隔端点或 none；用于 Epochs/Evoked 基线校正。"),
            _p("reject_eeg", "EEG 峰峰值拒绝阈值", "150", "μV", minimum="0", maximum="10000", step="1", required=False, section="分段与诱发", description="零表示不新增阈值；仅用于 EEG epochs。"),
            _p("reject_mag", "磁强计峰峰值拒绝阈值", "5", "pT", minimum="0", maximum="10000", step="0.1", required=False, section="分段与诱发", description="零表示不新增阈值；适配器换算为 T。"),
            _p("reject_grad", "梯度计峰峰值拒绝阈值", "4", "pT/cm", minimum="0", maximum="10000", step="0.1", required=False, section="分段与诱发", description="零表示不新增阈值；适配器按系统单位换算。"),
            _p("psd_method", "PSD 方法", "welch", "", "choice", choices=("welch", "multitaper"), section="PSD", description="调用 MNE Spectrum API；两种估计的平滑和自由度不同。"),
            _p("psd_fmin", "PSD 最低频率", "1", "Hz", minimum="0", maximum="1000", step="0.5", section="PSD", description="PSD 显示与导出频带下限。"),
            _p("psd_fmax", "PSD 最高频率", "45", "Hz", minimum="0.5", maximum="2000", step="0.5", section="PSD", description="必须高于 fmin 且低于 Nyquist；EEG、mag、grad 分图输出。"),
            _p("psd_segment_length", "Welch 分段长度", "2", "s", minimum="0.25", maximum="120", step="0.25", section="PSD", description="仅 Welch 使用；适配器根据采样率换算 n_per_seg/n_fft。"),
            _p("tfr_method", "TFR 方法", "morlet", "", "choice", choices=("morlet", "multitaper"), section="时频", description="在 Raw（先分段为 Epochs）或 Epochs 上调用对应 MNE TFR 方法；Evoked 不支持 TFR。"),
            _p("tfr_frequencies", "TFR 频率", "4,6,8,10,12,15,20,25,30,40", "Hz", "text", section="时频", description="至少两个逗号分隔的严格递增正频率，均须低于 Nyquist。"),
            _p("tfr_cycles", "TFR 周期数", "2,3,4,5,6,7,8,9,10,12", "cycles", "text", section="时频", description="标量须不小于 0.25，或提供与频率等长且各项大于 0 的序列；控制时间—频率分辨率。"),
            _p("tfr_decim", "TFR 时间降采样", "2", "倍", "int", "1", "32", "1", section="时频", description="仅降低 TFR 输出时间采样；须检查混叠和时间分辨率。"),
            _p("tfr_baseline_mode", "TFR 基线模式", "logratio", "", "choice", choices=("none", "mean", "ratio", "logratio", "percent", "zscore"), section="时频", description="基线区间沿用 baseline；模式改变颜色值的统计含义。"),
            _p("artifact_directory", "科学 artifact 目录", "", "", "directory", required=True, section="输出与溯源", description="v0.4 当前只保存 Matplotlib PNG、自包含 MNE HTML 和 JSON manifest（含参数哈希、指标、解释、来源/输出 SHA-256）；完整参数保存在同目录 analysis-request.json 与 Qt 实验记录，不写派生 FIF/HDF5/CSV/TSV/PDF/SVG。"),
        ],
        [
            _v("M/EEG 原始堆叠波形", "静态多通道时序 QC", "时间 (s)", "EEG (μV)、mag (fT)、grad (fT/cm)，分面", "源 MNE 文件 + JSON manifest", "PNG", "raw_qc 直接读取源文件 samples，按 EEG、mag、grad 分面缩放并标红坏道；不应用滤波、重参考、SSP、重采样或 epoch 拒绝。"),
            _v("传感器布局与通道清单", "2D sensor layout", "传感器位置", "通道类型/状态", "源 MNE Info + JSON manifest", "PNG", "只在真实坐标通过检查时为 EEG、磁强计和梯度计分别绘制；缺失/无效坐标写入 manifest 说明。"),
            _v("M/EEG 功率谱密度", "Welch 或多锥 PSD", "频率 (Hz)", "EEG (dB μV²/Hz)、mag (dB fT²/Hz)、grad (dB (fT/cm)²/Hz)，分面", "源 MNE 文件 + JSON manifest（不保存 Spectrum）", "PNG", "每种 channel type 独立估计并换算为以 1 个显示单位平方/Hz 为参考的 dB，显示个体通道及中位曲线；方法、窗长和有效数据段写入 manifest/图注。"),
            _v("ERP / ERF 蝶形图与全局场量", "butterfly + EEG GFP / MEG RMS", "相对事件时间 (s)", "EEG (μV)、mag (fT)、grad (fT/cm)，分面", "源 MNE 文件 + JSON manifest（不保存 Evoked）", "PNG", "每次请求对所选事件集合生成一个 Evoked，并按通道类型分图；多条件 Raw/Epochs 选择会显式合并平均，条件特异结果须分别运行。EEG 报 GFP，MEG 分 mag/grad 报 RMS。"),
            _v("Evoked 通道图像与联合拓扑", "evoked image + joint topomap", "时间 (s) / 传感器空间", "按 channel type 的响应幅值", "源 MNE 文件 + JSON manifest（不保存 Evoked）", "PNG", "按 EEG、mag、grad 生成通道×时间 image；仅在真实传感器坐标通过检查时生成 joint topomap。"),
            _v("事件相关时频表示", "Morlet 或多锥 TFR", "时间 (s)", "频率 (Hz)；颜色为所选基线尺度", "源 MNE 文件 + JSON manifest（不保存 AverageTFR）", "PNG", "按通道类型生成 TFR；manifest/图注记录可用的方法、基线、mode 与峰值摘要，完整 frequencies、n_cycles、decim 保存在 analysis-request.json 与 Qt 参数快照，不保存派生 TFR 数组。"),
            _v("M/EEG 质量控制报告", "自包含 MNE Report 与机器可读清单", "QC 项目", "状态/计数/分布", "JSON manifest + SHA-256", "HTML（内嵌 PNG）", "自包含 HTML 汇总 PNG；JSON manifest 记录源文件、采样、通道类型、坐标、bads、annotations、预处理、事件、epoch 拒绝、输出哈希及软件版本。"),
        ],
    ),
    "A03": _e(
        [
            _p("state_count", "状态数", "4", "个", "int", "2", "12", "1", description="Markov 状态数量。"),
            _p("steps", "样本步数", "1000", "samples", "int", "20", "100000", "1", description="生成状态序列长度。"),
            _p("self_transition", "自保持概率", "0.92", "比例", minimum="0", maximum="0.999", step="0.001", description="所有状态共用的自转移概率。"),
            _p("seed", "随机种子", "2026", "整数", "int", "0", "2147483647", "1", description="保证状态序列可复现。"),
            _p("sample_rate", "状态采样率", "250", "Hz", minimum="1", maximum="5000", step="1", required=False, section="高级参数", description="用于把驻留 samples 换算为 ms；当前 runner 尚未使用。"),
            _p("transition_matrix", "自定义转移矩阵", "", "", "text", required=False, section="高级参数", description="JSON 二维数组；留空时使用均匀非自转移。"),
        ],
        [
            _v("生成状态带", "离散状态 ribbon", "样本或时间", "生成状态标签", "内置 plot data/JSON", "SVG/PNG", "显示 Markov runner 实际生成的逐步状态和连续驻留段；不使用头形轮廓或头皮拓扑。"),
            _v("生成状态占有率", "分类占有率柱图", "状态标签", "占生成样本比例", "内置 plot data/JSON", "SVG/PNG", "由生成序列逐状态计数后归一化；只描述该次合成链。"),
            _v("生成状态转移计数", "有向转移计数热图/网络", "目标状态", "源状态", "内置 plot data/JSON", "SVG/PNG", "显示该次生成序列的状态间转移次数；不是由 EEG 头皮图拟合的微状态转移。"),
        ],
    ),
    "A04": _e(
        [
            _p("mode", "工作模式", "逆解", "", "choice", choices=("前向模型", "逆解", "仿真定位误差"), section="分析协议", description="前向、逆向和验证是不同阶段。"),
            _p("modality", "传感模态", "EEG+MEG", "", "choice", choices=("EEG", "MEG", "EEG+MEG"), section="数据输入", description="限定 forward/inverse 使用的传感器类型；联合模态必须按物理单位白化。"),
            _p("mne_data_file", "M/EEG Info 或 Evoked", "", "", "file", required=True, section="数据输入", description="含传感器位置与通道类型的 MNE FIF；逆解通常使用 Evoked 或其他明确数据对象。"),
            _p("subject", "FreeSurfer subject", "fsaverage", "", "text", section="解剖与坐标", description="个体 subject 名或明确选择的模板；模板结果不得冒充个体定位。"),
            _p("subjects_dir", "FreeSurfer SUBJECTS_DIR", "", "", "directory", required=True, section="解剖与坐标", description="包含 MRI 表面/体积与 BEM 资源的外部目录。"),
            _p("trans_file", "head↔MRI 变换", "", "", "file", required=True, section="解剖与坐标", description="MNE trans FIF；须通过传感器—头表—MRI 配准 QC。"),
            _p("bem_file", "BEM 解/头模", "", "", "file", required=True, section="前向模型", description="EEG 通常需要多层导电头模；MEG 可使用单层模型，具体选择必须记录。"),
            _p("source_space_file", "源空间", "", "", "file", required=True, section="前向模型", description="MNE surface/volume/mixed source space FIF。"),
            _p("forward_file", "已有 forward solution", "", "", "file", required=False, section="前向模型", description="可复用经过哈希与坐标检查的 -fwd.fif；留空时由上述输入重算。"),
            _p("mindist", "源到内颅最小距离", "5", "mm", minimum="0", maximum="50", step="0.5", section="前向模型", description="前向计算排除过近源点的几何阈值。"),
            _p("noise_cov_file", "噪声协方差", "", "", "file", required=False, section="逆解与白化", description="MNE Covariance FIF；前向模式可留空，逆解/联合传感器白化时必须与通道、投影和预处理一致。"),
            _p("rank", "数据秩", "auto", "", "text", section="逆解与白化", description="auto、info、full 或显式 modality 字典；必须与协方差和 SSP/SSS/平均参考一致。"),
            _p("inverse_method", "逆解方法", "dSPM", "", "choice", choices=("MNE", "dSPM", "sLORETA", "eLORETA", "LCMV"), section="逆解", description="方法须与数据和协方差匹配。"),
            _p("snr", "假定 SNR", "3", "ratio", minimum="0.01", maximum="100", step="0.1", section="逆解", description="用于正则化；不应默认为实测 SNR。"),
            _p("depth_weight", "深度加权", "0.8", "比例", minimum="0", maximum="1", step="0.05", section="逆解", description="MNE 类逆解的深度偏置修正。"),
            _p("loose", "方向约束 loose", "0.2", "比例", minimum="0", maximum="1", step="0.05", section="逆解", description="表面源方向约束；0 为固定法向，1 为自由方向。"),
            _p("pick_orientation", "源方向输出", "magnitude", "", "choice", choices=("magnitude", "normal", "vector"), section="逆解", description="方向处理改变源时序符号与后续频谱/统计含义。"),
            _p("source_morph_file", "MRI↔组空间 SourceMorph", "", "", "file", required=False, section="解剖与坐标", description="只有组空间汇总时使用；个体源估计应先保留原生空间 artifact。"),
            _p("artifact_directory", "科学 artifact 目录", "", "", "directory", required=True, section="输出与溯源", description="保存 trans/coreg QC、forward、cov/rank、inverse、STC、图形、参数、日志和 SHA-256 清单。"),
        ],
        [
            _v("M/EEG—MRI 配准", "传感器、头表、BEM 与源空间对齐图", "head/MRI 坐标", "几何对象", "trans FIF + BEM/src", "HTML/SVG/PDF/PNG", "分别显示 EEG 电极和 MEG 传感器；坐标系、单位、fiducials 与 head↔MRI trans 必须进入图注和 QC。"),
            _v("Forward 与灵敏度诊断", "lead-field 维度、秩与传感器灵敏度图", "源/传感器", "增益或灵敏度", "forward FIF + CSV/NPZ", "SVG/PDF/PNG", "按 EEG、mag、grad 报告通道数、源数、有效秩和尺度；矩阵显示不得把不同单位直接拼接比较。"),
            _v("白化诱发响应与残差", "whitened evoked / residual", "时间 (s)", "标准化幅值或原单位残差", "Evoked FIF + Covariance FIF", "SVG/PDF/PNG", "使用显式 noise covariance 与 rank 检查各 channel type 的白化质量和逆解残差。"),
            _v("源定位", "皮层/体源图与源时序", "时间 (s) / 源空间", "按方法定义的源强度", "STC/HDF5/NIfTI/GIFTI", "HTML/SVG/PDF/PNG", "必须保留 subject、坐标空间、方向选项、逆解方法、正则化、covariance 和 rank；幅值不可跨方法无条件比较。"),
            _v("定位误差与空间泄漏", "距离分布、PSF/CTF 与点对点散点图", "真实源/测试源", "估计位置、误差或泄漏", "CSV/HDF5", "SVG/PDF/PNG", "仅在有仿真/模体真值或显式 PSF/CTF 分析时显示；无真值时不报告定位精度。"),
        ],
    ),
    "A05": _e(
        [
            _p("target", "目标状态", "1.0", "a.u.", minimum="0", maximum="100", step="0.01", description="当前单向模型要求不低于 initial。"),
            _p("initial", "初始状态", "0.2", "a.u.", minimum="0", maximum="100", step="0.01", description="闭环初值。"),
            _p("gain", "比例增益", "0.8", "比例", minimum="0", maximum="10", step="0.01", description="比例控制器增益。"),
            _p("response", "响应系数", "0.15", "比例/step", minimum="0", maximum="1", step="0.01", description="每步刺激到状态的响应。"),
            _p("decay", "衰减系数", "0.03", "比例/step", minimum="0", maximum="1", step="0.01", description="状态回落到初值的系数。"),
            _p("max_stimulation", "最大刺激", "2.0", "a.u.", minimum="0.001", maximum="100", step="0.01", description="仅为降阶控制上限，不是设备安全限值。"),
            _p("steps", "仿真步数", "120", "steps", "int", "2", "10000", "1", description="离散迭代次数。"),
            _p("time_step", "步长", "1", "a.u. time", minimum="0.0001", maximum="100", step="0.1", required=False, section="高级参数", description="当前 runner 以 step 为时间单位，尚未使用物理时间。"),
            _p("tolerance", "目标容差", "2", "%", minimum="0.01", maximum="100", step="0.1", required=False, section="高级参数", description="当前 runner 固定为目标尺度的约 2%。"),
        ],
        [
            _v("闭环响应", "目标-状态-控制三联时序图", "步骤", "状态/刺激", "CSV/NPZ", "SVG/PDF/PNG", "同时显示目标、状态、刺激饱和和容差带。"),
        ],
    ),
    "A06": _e(
        [
            _p("command_log", "解码命令回放", "", "", "file", required=False, section="数据输入", description="CSV/JSONL 事件流；留空时由后续适配器生成合成命令。"),
            _p("command_set", "命令集合", "左,右,确认,停止", "", "text", section="指令模型", description="逗号分隔命令；须包含安全停止。"),
            _p("confidence_threshold", "置信阈值", "0.7", "比例", minimum="0", maximum="1", step="0.01", section="指令模型", description="低于阈值的命令拒识。"),
            _p("debounce_count", "连续确认次数", "2", "次", "int", "1", "100", "1", section="状态机", description="连续一致命令才触发。"),
            _p("timeout", "状态超时", "3", "s", minimum="0.01", maximum="3600", step="0.1", section="状态机", description="无有效命令时的安全超时。"),
            _p("latency_mean", "平均链路延迟", "100", "ms", minimum="0", maximum="60000", step="1", section="链路扰动", description="软件在环的平均延迟。"),
            _p("latency_jitter", "延迟抖动", "20", "ms", minimum="0", maximum="60000", step="1", section="链路扰动", description="延迟随机波动尺度。"),
            _p("packet_loss", "丢包概率", "0.01", "比例", minimum="0", maximum="0.99", step="0.001", section="链路扰动", description="只用于软件链路压力测试。"),
            _p("trials", "任务次数", "100", "次", "int", "1", "100000", "1", section="运行设置", description="重复任务数。"),
            _p("seed", "随机种子", "2026", "整数", "int", "0", "2147483647", "1", section="运行设置", description="扰动可复现。"),
        ],
        [
            _v("指令链事件", "离散事件时间线", "时间 (s)", "解码/状态机/动作", "CSV/JSONL", "SVG/PDF/PNG", "显示拒识、超时、急停和动作，不代表设备已接通。"),
            _v("链路时延", "直方图与累计分布图", "端到端延迟 (ms)", "次数/累计概率", "CSV", "SVG/PDF/PNG", "区分解码、传输和执行延迟。"),
        ],
    ),
    "A07": _e(
        [
            _p("channel_count", "刺激通道数", "2", "个", "int", "1", "256", "1", section="波形", description="协议通道数。"),
            _p("waveform", "波形", "正弦", "", "choice", choices=("直流", "正弦", "方波", "burst", "自定义"), section="波形", description="仅生成协议波形，不驱动设备。"),
            _p("amplitudes", "各通道幅值", "1,1", "mA", "text", section="波形", description="逗号分隔；通道数须匹配。"),
            _p("frequencies", "各通道频率", "10,10", "Hz", "text", section="波形", description="逗号分隔；直流可为零。"),
            _p("phases", "各通道相位", "0,180", "degree", "text", section="波形", description="逗号分隔相位。"),
            _p("duration", "协议时长", "60", "s", minimum="0.01", maximum="86400", step="0.1", section="时序", description="演示值，不是临床建议。"),
            _p("sample_rate", "波形采样率", "1000", "Hz", minimum="10", maximum="1000000", step="1", section="时序", description="须满足 Nyquist 和设备更新率。"),
            _p("ramp_up", "渐入时长", "5", "s", minimum="0", maximum="3600", step="0.1", section="时序", description="线性或设备指定 ramp。"),
            _p("ramp_down", "渐出时长", "5", "s", minimum="0", maximum="3600", step="0.1", section="时序", description="不得使总时长为负。"),
            _p("duty_cycle", "占空比", "100", "%", minimum="0", maximum="100", step="0.1", section="时序", description="burst/方波有效。"),
            _p("trigger_delay", "触发延迟", "0", "ms", minimum="0", maximum="60000", step="0.1", section="同步", description="协议触发相对起点。"),
            _p("electrode_area", "电极面积", "", "cm²", "text", required=False, section="安全记录", description="仅记录并计算代理量；不自动判定临床安全。"),
        ],
        [
            _v("刺激协议波形", "多通道时序与触发图", "时间 (s)", "电流 (mA)", "CSV/MAT/NPZ", "SVG/PDF/PNG", "显示 ramp、burst、相位和触发。"),
            _v("波形频谱", "幅频谱与相位谱", "频率 (Hz)", "幅值/相位", "CSV/NPZ", "SVG/PDF/PNG", "用于协议核查，不替代示波器实测。"),
        ],
    ),
    "A08": _e(
        [
            _p("m2m_directory", "SimNIBS 头模目录", "", "", "directory", required=True, section="头模", description="m2m_<subject> 目录。"),
            _p("modality", "刺激模式", "tDCS", "", "choice", choices=("tDCS", "tACS", "HD-TES"), section="协议", description="选择相应 SimNIBS poslist。"),
            _p("electrodes", "电极与坐标", "", "", "text", section="协议", description="JSON 列表：名称、中心、方向、形状和尺寸。"),
            _p("currents", "通道电流", "", "mA", "text", section="协议", description="JSON/逗号列表；代数和及设备约束由适配器验证。"),
            _p("conductivity_preset", "导电率方案", "SimNIBS 默认", "", "choice", choices=("SimNIBS 默认", "自定义各组织", "各向异性白质"), section="材料", description="自定义时必须保存逐组织数值与来源。"),
            _p("conductivities", "自定义导电率", "", "S/m", "text", required=False, section="材料", description="JSON 映射；默认方案可留空。"),
            _p("roi_file", "目标 ROI", "", "", "file", required=False, section="分析", description="NIfTI/GIFTI 或 SimNIBS ROI 定义。"),
            _p("map_space", "结果映射", "subject", "", "choice", choices=("subject", "MNI", "fsaverage"), section="输出", description="必须保留原始 mesh 结果。"),
        ],
        [
            _v("个体电场", "三维头模表面与正交切片图", "空间坐标", "|E| (V/m)", "MSH/NIfTI/GIFTI", "PNG/TIFF/PDF", "显示电场矢量/幅值、ROI 和热点；由外部 SimNIBS 产生。"),
            _v("ROI 场强", "分布直方图与箱线图", "电场 (V/m)", "体素/顶点数", "CSV", "SVG/PDF/PNG", "报告均值、分位数、方向分量与坐标空间。"),
        ],
    ),
    "A09": _e(
        [
            _p("m2m_directory", "SimNIBS 头模目录", "", "", "directory", required=True, section="头模", description="个体头模。"),
            _p("target_roi", "目标 ROI", "", "", "file", required=True, section="优化目标", description="目标体积或表面 ROI。"),
            _p("avoid_roi", "避让 ROI", "", "", "file", required=False, section="优化目标", description="限制热点的区域。"),
            _p("objective", "优化目标", "定向场", "", "choice", choices=("定向场", "场强最大", "焦点性", "目标-避让权衡"), section="优化目标", description="目标定义必须写入结果。"),
            _p("target_direction", "目标方向", "0,0,1", "unit vector", "text", required=False, section="优化目标", description="三分量单位向量；定向场时必填。"),
            _p("max_total_current", "总电流上限", "2", "mA", minimum="0.01", maximum="100", step="0.01", section="约束", description="研究配置值，不代表临床安全建议。"),
            _p("max_electrode_current", "单电极上限", "1", "mA", minimum="0.01", maximum="100", step="0.01", section="约束", description="由实际协议与设备确认。"),
            _p("max_active_electrodes", "最大活跃电极数", "8", "个", "int", "2", "256", "1", section="约束", description="阵列稀疏约束。"),
            _p("optimizer", "优化器", "SimNIBS 默认", "", "choice", choices=("SimNIBS 默认", "TDCSoptimize", "TesFlexOptimization"), section="求解", description="适配器必须记录版本和收敛状态。"),
        ],
        [
            _v("电极优化结果", "头皮布局与电流符号图", "头皮坐标", "电流 (mA)", "CSV/MSH", "SVG/PDF/PNG", "显示电极位置、极性和电流。"),
            _v("靶向权衡", "Pareto 散点与收敛曲线", "避让/焦点代价", "目标 ROI 场强", "CSV", "SVG/PDF/PNG", "不把单一最优值隐藏为无条件结论。"),
        ],
    ),
    "A10": _e(
        [
            _p("frequency_1", "载频 1", "2000", "Hz", minimum="0.001", maximum="100000", step="0.1", description="第一路标量载频。"),
            _p("frequency_2", "载频 2", "2010", "Hz", minimum="0.001", maximum="100000", step="0.1", description="第二路标量载频。"),
            _p("field_1", "场幅 1", "0.8", "V/m", minimum="0", maximum="10000", step="0.01", description="演示标量，不代表个体头模电场。"),
            _p("field_2", "场幅 2", "0.7", "V/m", minimum="0", maximum="10000", step="0.01", description="演示标量。"),
            _p("phase_offset", "相位差", "0", "degree", minimum="-360", maximum="360", step="1", description="异频时平移包络，同频时决定合成幅值。"),
            _p("display_beat_cycles", "显示拍频周期", "3", "cycles", "int", "1", "100", "1", required=False, section="可视化", description="仅控制预览范围。"),
        ],
        [
            _v("时域干涉包络", "载波与解析包络折线图", "时间 (ms)", "电场 (V/m)", "CSV/NPZ", "SVG/PDF/PNG", "仅为同一点标量叠加，不显示矢量或空间场。"),
            _v("相量关系", "极坐标相量图", "相位 (degree)", "电场 (V/m)", "CSV", "SVG/PDF/PNG", "同频情形用于解释相消与相长。"),
        ],
    ),
    "A11": _e(
        [
            _p("clean_eeg_file", "干净 EEG/回放文件", "", "", "file", required=True, section="数据输入", description="用于注入已知 TI 串扰。"),
            _p("stimulation_log", "刺激与触发日志", "", "", "file", required=False, section="数据输入", description="载频、相位和触发时间。"),
            _p("coupling_amplitude", "串扰幅值", "50", "μV", minimum="0", maximum="1000000", step="0.1", section="伪迹注入", description="合成注入值，须与设备测量交叉验证。"),
            _p("clock_drift", "时钟漂移", "10", "ppm", minimum="0", maximum="100000", step="0.1", section="同步扰动", description="设备间相对时钟漂移。"),
            _p("trigger_jitter", "触发抖动", "2", "ms", minimum="0", maximum="60000", step="0.1", section="同步扰动", description="触发时间随机误差。"),
            _p("trigger_loss", "触发丢失率", "0.01", "比例", minimum="0", maximum="0.99", step="0.001", section="同步扰动", description="丢失事件比例。"),
            _p("filter_method", "伪迹抑制方法", "带阻", "", "choice", choices=("带阻", "谐波回归", "自适应滤波", "模板减除"), section="滤波", description="方法和全部参数须写入 provenance。"),
            _p("evaluation_band", "保真度评估频带", "1,45", "Hz", "text", section="评估", description="逗号分隔下限和上限。"),
            _p("seed", "随机种子", "2026", "整数", "int", "0", "2147483647", "1", section="运行设置", description="抖动与丢触发可复现。"),
        ],
        [
            _v("伪迹抑制对照", "原始-污染-清洗时序与频谱", "时间/频率", "电位/功率", "FIF/NPZ/CSV", "SVG/PDF/PNG", "同时呈现时域与载频泄漏，不能只给单一相似度。"),
            _v("同步误差", "触发误差时间线与分布图", "时间或误差 (ms)", "事件/频数", "CSV/JSONL", "SVG/PDF/PNG", "区分漂移、抖动和丢失。"),
        ],
    ),
    "A12": _e(
        [
            _p("head_mesh", "个体头模", "", "", "directory", required=True, section="场模型", description="SimNIBS m2m 目录。"),
            _p("coil_model", "TMS 线圈模型", "", "", "file", required=True, section="场模型", description="经核实的 .ccd/.nii.gz 线圈文件。"),
            _p("coil_position", "线圈位置", "", "mm/坐标", "text", section="场模型", description="坐标、姿态和坐标系。"),
            _p("didt", "线圈 dI/dt", "1", "A/μs", minimum="0", maximum="1000000", step="0.1", section="场模型", description="仅按设备记录，不提供治疗建议。"),
            _p("eeg_file", "TMS-EEG 数据", "", "", "file", required=False, section="EEG", description="FIF/EDF/BDF/BrainVision。"),
            _p("epoch_window", "TEP 分段", "-0.5,1.0", "s", "text", section="EEG", description="相对 TMS 脉冲的两个端点。"),
            _p("artifact_window", "脉冲伪迹窗", "-0.002,0.01", "s", "text", section="EEG", description="删除/插值策略必须另行记录。"),
            _p("network_model", "网络传播模型", "关闭", "", "choice", choices=("关闭", "TVB", "自定义连接模型"), required=False, section="网络", description="关闭时不声称模拟脑网络传播。"),
        ],
        [
            _v("TMS 电场与 TEP", "头模场图、蝶形图和头皮图", "空间或时间", "E 场/电位", "MSH/NIfTI/FIF/STC", "SVG/PDF/PNG", "明确区分物理场、实测 EEG 和网络模型输出。"),
        ],
    ),
    "A13": _e(
        [
            _p("connectivity_file", "结构连接矩阵", "", "", "file", required=True, section="网络", description="带区域标签、权重与长度的 TVB/CSV/HDF5 数据。"),
            _p("local_model", "局部动力学模型", "ReducedWongWang", "", "choice", choices=("ReducedWongWang", "JansenRit", "WilsonCowan", "Generic2dOscillator", "自定义"), section="动力学", description="不同模型显示各自参数。"),
            _p("global_coupling", "全局耦合", "0.1", "a.u.", minimum="0", maximum="1000", step="0.01", section="动力学", description="无跨模型通用生理含义。"),
            _p("conduction_speed", "传导速度", "4", "m/s", minimum="0.01", maximum="1000", step="0.1", section="动力学", description="用于长度到延迟转换。"),
            _p("duration", "仿真时长", "10", "s", minimum="0.01", maximum="100000", step="0.1", section="数值求解", description="须扣除 transient。"),
            _p("time_step", "积分步长", "0.1", "ms", minimum="0.000001", maximum="1000", step="0.001", section="数值求解", description="应满足模型稳定性。"),
            _p("transient", "丢弃暂态", "1", "s", minimum="0", maximum="100000", step="0.1", section="数值求解", description="必须小于总时长。"),
            _p("stimulus_regions", "刺激脑区", "", "", "text", required=False, section="刺激", description="区域标签列表；留空为无刺激。"),
            _p("stimulus_protocol", "刺激协议", "", "", "file", required=False, section="刺激", description="时序与耦合方式。"),
            _p("monitor", "观测器", "TemporalAverage", "", "choice", choices=("Raw", "TemporalAverage", "EEG", "BOLD"), section="输出", description="选择模型输出，不把状态变量冒充实测信号。"),
            _p("seed", "随机种子", "2026", "整数", "int", "0", "2147483647", "1", section="数值求解", description="随机噪声可复现。"),
        ],
        [
            _v("全脑网络动力学", "脑区时序、连接热图与频谱", "时间/脑区", "模型状态或观测量", "HDF5/NPZ/CSV", "SVG/PDF/PNG", "由 TVB/Brian2 外部环境产生，需标注模型和观测器。"),
        ],
    ),
    "B01": _e(
        [
            _p("bids_root", "BIDS 数据集", "", "", "directory", required=True, section="数据输入", description="通过 BIDS Validator 的只读数据集根目录。"),
            _p("output_directory", "衍生数据目录", "", "", "directory", required=True, section="输出", description="独立于原始 BIDS 的 derivatives 目录。"),
            _p("work_directory", "工作目录", "", "", "directory", required=True, section="运行", description="可清理的中间文件目录。"),
            _p("participant_label", "受试者标签", "", "", "text", section="数据选择", description="不含 sub- 前缀；可由适配器生成多选。"),
            _p("session_label", "会话标签", "", "", "text", required=False, section="数据选择", description="不含 ses- 前缀。"),
            _p("output_spaces", "输出空间", "T1w,MNI152NLin2009cAsym", "", "text", section="空间", description="逗号分隔 BIDS 空间实体。"),
            _p("processing_level", "处理级别", "full", "", "choice", choices=("minimal", "resampling", "full"), section="运行", description="按安装版本支持的 fMRIPrep 级别。"),
            _p("cifti_output", "生成 CIFTI", "false", "", "bool", choices=("false", "true"), section="输出", description="需要表面相关依赖。"),
            _p("threads", "CPU 线程", "8", "个", "int", "1", "256", "1", section="资源", description="容器线程上限。"),
            _p("memory_gb", "内存上限", "24", "GB", minimum="1", maximum="1024", step="1", section="资源", description="用于工作流资源规划。"),
            _p("container_image", "容器镜像与摘要", "nipreps/fmriprep", "", "text", section="来源", description="运行记录必须补充版本和镜像 digest。"),
        ],
        [
            _v("fMRIPrep 质量报告", "HTML 质量控制报告与运动曲线", "时间/空间", "FD、DVARS 或配准", "BIDS Derivatives/TSV/JSON", "HTML/PNG", "直接索引外部生成的自包含 HTML、confounds 和配准图。"),
        ],
    ),
    "B02": _e(
        [
            _p("bold_file", "预处理 BOLD", "", "", "file", required=True, section="数据输入", description="带空间与 TR 元数据的 NIfTI/CIFTI。"),
            _p("atlas_file", "脑图谱", "", "", "file", required=True, section="图谱", description="与 BOLD 可配准的标签图或概率图。"),
            _p("labels_file", "区域标签表", "", "", "file", required=False, section="图谱", description="区域编号、名称和坐标 TSV。"),
            _p("extraction_strategy", "提取策略", "labels", "", "choice", choices=("labels", "maps", "spheres"), section="提取", description="选择 Nilearn masker 类型。"),
            _p("confounds_file", "混杂变量", "", "", "file", required=False, section="去噪", description="fMRIPrep confounds TSV。"),
            _p("confound_columns", "混杂列", "trans_x,trans_y,trans_z,rot_x,rot_y,rot_z", "", "text", required=False, section="去噪", description="逗号分隔，必须保存策略。"),
            _p("standardize", "时序标准化", "zscore_sample", "", "choice", choices=("none", "zscore", "zscore_sample", "psc"), section="提取", description="按 Nilearn 安装版本核实选项。"),
            _p("smoothing_fwhm", "平滑核", "0", "mm", minimum="0", maximum="30", step="0.5", section="提取", description="零表示不额外平滑。"),
            _p("low_pass", "低通", "0.1", "Hz", minimum="0", maximum="10", step="0.001", required=False, section="去噪", description="须结合 TR 检查 Nyquist。"),
            _p("high_pass", "高通", "0.01", "Hz", minimum="0", maximum="10", step="0.001", required=False, section="去噪", description="须小于 low_pass。"),
        ],
        [
            _v("图谱覆盖", "正交切片叠加与 ROI 覆盖率图", "空间坐标", "标签/覆盖率", "NIfTI/CIFTI/CSV", "PNG/TIFF/PDF", "检查空间、分辨率、缺失 ROI 和边界。"),
            _v("ROI 时序", "区域时序热图与折线图", "时间 (s)", "标准化 BOLD", "TSV/CSV/NPZ", "SVG/PDF/PNG", "保留区域标签和删帧掩码。"),
        ],
    ),
    "B03": _e(
        [
            _p("timeseries_file", "ROI 时序", "", "", "file", required=True, section="数据输入", description="行是时间、列是带标签 ROI。"),
            _p("connectivity_kind", "连接类型", "correlation", "", "choice", choices=("correlation", "partial correlation", "covariance", "precision", "tangent"), section="连接估计", description="tangent 需要群体参考而非单受试者。"),
            _p("fisher_z", "Fisher z 变换", "true", "", "bool", choices=("false", "true"), section="连接估计", description="相关系数的组水平统计通常需要明确变换。"),
            _p("reference_cohort", "Tangent 参考队列", "", "", "file", required=False, section="连接估计", description="仅 tangent 模式使用。"),
            _p("edge_threshold", "显示阈值", "0", "|weight|", minimum="0", maximum="1", step="0.01", section="可视化", description="只影响显示，不得悄然改写原矩阵。"),
            _p("negative_edges", "负边处理", "保留", "", "choice", choices=("保留", "隐藏于预览", "单独报告"), section="可视化", description="原始有符号矩阵始终保留。"),
        ],
        [
            _v("功能连接矩阵", "有符号对称矩阵热图", "ROI", "ROI", "CSV/TSV/NPZ", "SVG/PDF/PNG", "使用以零为中心的发散色图并标明 estimator。"),
            _v("脑连接图", "玻璃脑节点-边图", "MNI 坐标", "连接权重", "GraphML/CSV", "SVG/PDF/PNG", "只有提供 MNI 节点坐标时启用。"),
        ],
    ),
    "B04": _e(
        [
            _p("frames", "帧数", "360", "frames", "int", "40", "50000", "1", description="合成 BOLD 帧数。"),
            _p("regions", "脑区数", "6", "个", "int", "3", "64", "1", description="每个真值 CAP 原型的维度。"),
            _p("state_count", "状态数", "3", "个", "int", "2", "10", "1", description="合成真值状态数。"),
            _p("persistence", "持续概率", "0.90", "比例", minimum="0", maximum="0.999", step="0.001", description="每帧保持当前状态的概率。"),
            _p("noise", "噪声标准差", "0.20", "a.u.", minimum="0.001", maximum="10", step="0.01", description="加到真值原型的高斯噪声。"),
            _p("seed", "随机种子", "2026", "整数", "int", "0", "2147483647", "1", description="状态和噪声可复现。"),
            _p("tr", "重复时间", "2", "s", minimum="0.01", maximum="20", step="0.01", required=False, section="高级参数", description="用于把帧换算为时间；当前 runner 尚未使用。"),
        ],
        [
            _v("CAP 状态与原型", "状态带状图、原型热图和转移矩阵", "帧/脑区", "状态/幅值", "CSV/NPZ", "SVG/PDF/PNG", "明确标注为已知真值合成状态，不冒充聚类结果。"),
        ],
    ),
    "B05": _e(
        [
            _p("samples", "采样点", "600", "samples", "int", "100", "50000", "1", description="双 ROI 合成时序长度。"),
            _p("window", "滑窗长度", "80", "samples", "int", "20", "50000", "1", description="必须不大于 samples。"),
            _p("step", "滑窗步长", "20", "samples", "int", "1", "50000", "1", description="必须不大于 window。"),
            _p("base_coupling", "基础耦合", "0.45", "比例", minimum="0", maximum="0.95", step="0.01", description="当前 runner 只生成非负真值耦合。"),
            _p("modulation", "耦合调制幅度", "0.35", "比例", minimum="0", maximum="0.95", step="0.01", description="当前 runner 把瞬时耦合截断到 0–0.95。"),
            _p("noise", "噪声标准差", "0.30", "a.u.", minimum="0.001", maximum="10", step="0.01", description="两路合成噪声尺度。"),
            _p("seed", "随机种子", "2026", "整数", "int", "0", "2147483647", "1", description="生成可复现。"),
            _p("tr", "采样间隔", "2", "s", minimum="0.01", maximum="20", step="0.01", required=False, section="高级参数", description="用于把窗口中心换算为时间；当前 runner 尚未使用。"),
        ],
        [
            _v("动态连接", "双 ROI 时序与滑窗相关折线图", "窗口中心/时间", "Pearson r", "CSV/NPZ", "SVG/PDF/PNG", "同时绘制真值耦合与估计 r；保留负相关。"),
        ],
    ),
    "B06": _e(
        [
            _p("rest_bold", "个体静息态 fMRI", "", "", "file", required=True, section="数据输入", description="至少两个 run 才能独立评估重测。"),
            _p("surface_directory", "皮层表面", "", "", "directory", required=True, section="数据输入", description="FreeSurfer/Workbench 表面和空间信息。"),
            _p("group_prior", "群体先验分区", "", "", "file", required=False, section="模型", description="可选群体 atlas。"),
            _p("algorithm", "分区算法", "谱聚类", "", "choice", choices=("谱聚类", "边界检测", "梯度分区", "MS-HBM", "自定义"), section="模型", description="方法须与论文/实现绑定。"),
            _p("parcel_count", "目标分区数", "200", "个", "int", "2", "5000", "1", section="模型", description="算法支持时使用。"),
            _p("spatial_regularization", "空间正则", "0.5", "a.u.", minimum="0", maximum="1000", step="0.01", section="模型", description="无跨算法统一含义。"),
            _p("repeats", "重启次数", "20", "次", "int", "1", "10000", "1", section="稳定性", description="评估初始化稳定性。"),
            _p("seed", "随机种子", "2026", "整数", "int", "0", "2147483647", "1", section="稳定性", description="记录所有随机初始化。"),
        ],
        [
            _v("个体分区", "皮层表面标签图与边界图", "皮层坐标", "分区标签", "GIFTI/CIFTI/NIfTI", "PNG/TIFF/PDF", "并排显示个体、先验和差异边界。"),
            _v("分区稳定性", "Dice/同质性矩阵与分布图", "run/重采样", "相似度", "CSV/NPZ", "SVG/PDF/PNG", "不能只展示最好的一次初始化。"),
        ],
    ),
    "B07": _e(
        [
            _p("dwi_file", "DWI", "", "", "file", required=True, section="数据输入", description="NIfTI DWI。"),
            _p("bval_file", "bval", "", "", "file", required=True, section="数据输入", description="扩散加权强度。"),
            _p("bvec_file", "bvec", "", "", "file", required=True, section="数据输入", description="梯度方向并保留坐标约定。"),
            _p("brain_mask", "脑掩膜", "", "", "file", required=True, section="数据输入", description="DWI 空间掩膜。"),
            _p("atlas_file", "连接组图谱", "", "", "file", required=False, section="连接组", description="生成结构连接矩阵时使用。"),
            _p("reconstruction", "局部模型", "CSD", "", "choice", choices=("DTI", "CSD", "MSMT-CSD", "Q-ball"), section="重建", description="须符合采集 b 值和方向数。"),
            _p("tracking", "追踪方式", "probabilistic", "", "choice", choices=("deterministic", "probabilistic"), section="追踪", description="记录算法和版本。"),
            _p("step_size", "追踪步长", "0.5", "mm", minimum="0.01", maximum="10", step="0.01", section="追踪", description="应结合体素尺寸设置。"),
            _p("max_angle", "最大转角", "30", "degree", minimum="0.1", maximum="180", step="0.1", section="追踪", description="每步方向约束。"),
            _p("streamline_count", "流线数", "100000", "条", "int", "1", "1000000000", "1", section="追踪", description="大规模任务必须异步执行。"),
            _p("connection_weight", "连接权重", "streamline_count", "", "choice", choices=("streamline_count", "SIFT2", "mean_FA", "mean_MD"), section="连接组", description="不可混用不同权重解释。"),
            _p("seed", "随机种子", "2026", "整数", "int", "0", "2147483647", "1", section="追踪", description="概率追踪可复现。"),
        ],
        [
            _v("纤维与结构连接", "三维流线图、扩散标量切片和矩阵热图", "空间/ROI", "FA、MD 或连接权重", "TRK/TCK/NIfTI/CSV/NPZ", "PNG/TIFF/PDF", "流线图是算法重建，不等同于真实轴突。"),
        ],
    ),
    "B08": _e(
        [
            _p("structural_connectivity", "结构连接", "", "", "file", required=True, section="数据输入", description="带 ROI 标签的矩阵。"),
            _p("functional_connectivity", "功能连接", "", "", "file", required=True, section="数据输入", description="同一分区、顺序和空间的矩阵。"),
            _p("target_mask", "目标核团/皮层", "", "", "file", required=True, section="数据输入", description="限定细分区域。"),
            _p("fusion_method", "融合方法", "SNF", "", "choice", choices=("加权相似度", "SNF", "多视图谱聚类", "联合梯度"), section="融合", description="不得把不同方法结果直接混称。"),
            _p("structural_weight", "结构模态权重", "0.5", "比例", minimum="0", maximum="1", step="0.01", section="融合", description="加权方法时使用。"),
            _p("cluster_count", "子区数", "4", "个", "int", "2", "100", "1", section="聚类", description="应通过稳定性而非单次拟合选择。"),
            _p("spatial_contiguity", "空间连续约束", "true", "", "bool", choices=("false", "true"), section="聚类", description="避免离散碎片。"),
            _p("bootstrap_count", "稳定性重采样", "1000", "次", "int", "0", "100000", "1", section="验证", description="零表示不进行重采样。"),
            _p("seed", "随机种子", "2026", "整数", "int", "0", "2147483647", "1", section="验证", description="融合与重采样可复现。"),
        ],
        [
            _v("混合分区", "多模态矩阵、梯度和表面分区图", "ROI/空间", "相似度或标签", "NIfTI/GIFTI/CIFTI/NPZ", "PNG/TIFF/PDF", "展示各单模态、融合结果和稳定性。"),
        ],
    ),
    "B09": _e(
        [
            _p("diffusion", "扩散率", "0.08", "比例/step", minimum="0", maximum="0.24", step="0.001", description="固定四节点链的显式扩散率。"),
            _p("clearance", "清除率", "0.015", "比例/step", minimum="0", maximum="0.5", step="0.001", description="每步局部清除比例。"),
            _p("steps", "仿真步数", "120", "steps", "int", "1", "100000", "1", description="离散更新次数。"),
            _p("initial_burden", "初始负荷", "1.0", "a.u.", minimum="0.001", maximum="10000", step="0.01", description="当前 runner 只放在节点 1。"),
            _p("adjacency_matrix", "自定义邻接矩阵", "", "", "text", required=False, section="高级参数", description="JSON 方阵；当前 runner 固定四节点链且尚未使用。"),
            _p("initial_vector", "初始负荷向量", "", "a.u.", "text", required=False, section="高级参数", description="JSON 数组；当前 runner 尚未使用。"),
        ],
        [
            _v("网络扩散", "节点-时间热图与负荷网络图", "步骤/节点", "负荷 (a.u.)", "CSV/NPZ/GraphML", "SVG/PDF/PNG", "项目实为疾病负荷扩散，不是网络拓扑指标计算。"),
        ],
    ),
    "B10": _e(
        [
            _p("feature_table", "特征表", "", "", "file", required=True, section="数据输入", description="每行受试者/会话，含稳定 ID。"),
            _p("outcome_column", "疾病阶段列", "", "", "text", section="模型", description="明确有序/无序或连续结局。"),
            _p("feature_columns", "分析特征", "", "", "text", section="模型", description="逗号分隔微状态/连接特征。"),
            _p("covariates", "协变量", "age,sex,site", "", "text", required=False, section="模型", description="按设计选择，不自动决定因果。"),
            _p("model", "统计模型", "GLM", "", "choice", choices=("GLM", "ANOVA", "混合效应", "有序回归", "Markov 转换"), section="模型", description="与结局和重复测量结构匹配。"),
            _p("missing_strategy", "缺失值", "完整病例", "", "choice", choices=("完整病例", "多重插补", "模型内处理"), section="数据处理", description="必须报告缺失比例。"),
            _p("correction", "多重比较校正", "FDR", "", "choice", choices=("无", "FDR", "Bonferroni", "置换最大统计量"), section="推断", description="预先定义比较族。"),
            _p("alpha", "显著性水平", "0.05", "比例", minimum="0.000001", maximum="1", step="0.001", section="推断", description="同时报告效应量和区间。"),
            _p("bootstrap_count", "Bootstrap 次数", "2000", "次", "int", "0", "1000000", "1", section="推断", description="零表示关闭。"),
            _p("seed", "随机种子", "2026", "整数", "int", "0", "2147483647", "1", section="推断", description="重采样可复现。"),
        ],
        [
            _v("疾病状态统计", "雨云图、效应量森林图与转移矩阵", "分组/阶段", "特征或效应量", "CSV/TSV/JSON", "SVG/PDF/PNG", "分析任务只报告估计和不确定性，不称为物理仿真。"),
        ],
    ),
    "B11": _e(
        [
            _p("dataset_file", "建模数据", "", "", "file", required=True, section="数据输入", description="特征、标签、受试者和站点 ID。"),
            _p("target_column", "预测目标", "", "", "text", section="任务", description="分类或回归标签。"),
            _p("group_column", "分组列", "subject_id", "", "text", section="验证", description="受试者/家庭/站点泄漏边界。"),
            _p("task", "任务类型", "classification", "", "choice", choices=("classification", "regression"), section="任务", description="决定指标和分层方式。"),
            _p("estimator", "估计器", "logistic_regression", "", "choice", choices=("logistic_regression", "linear_svm", "random_forest", "gradient_boosting", "custom"), section="模型", description="先保留可解释基线。"),
            _p("outer_folds", "外层折数", "5", "folds", "int", "2", "50", "1", section="验证", description="报告泛化性能。"),
            _p("inner_folds", "内层折数", "5", "folds", "int", "2", "50", "1", section="验证", description="仅用于模型/超参数选择。"),
            _p("scaling", "特征缩放", "standard", "", "choice", choices=("none", "standard", "robust"), section="预处理", description="必须在每个训练 fold 内拟合。"),
            _p("class_weight", "类别权重", "balanced", "", "choice", choices=("none", "balanced", "custom"), section="模型", description="自定义权重由适配器读取。"),
            _p("primary_metric", "主要指标", "ROC_AUC", "", "choice", choices=("ROC_AUC", "PR_AUC", "balanced_accuracy", "F1", "MAE", "R2"), section="验证", description="须与任务类型匹配。"),
            _p("calibration", "概率校准", "sigmoid", "", "choice", choices=("none", "sigmoid", "isotonic"), section="验证", description="只对提供概率/分数的分类器。"),
            _p("seed", "随机种子", "2026", "整数", "int", "0", "2147483647", "1", section="验证", description="划分与搜索可复现。"),
        ],
        [
            _v("模型验证", "ROC/PR、校准、混淆矩阵与折间分布", "阈值/预测概率", "性能", "CSV/JSON", "SVG/PDF/PNG", "按组嵌套交叉验证，训练任务不称为仿真。"),
        ],
    ),
    "B12": _e(
        [
            _p("connectome_file", "个体连接组", "", "", "file", required=True, section="数据输入", description="多受试者/会话矩阵和标签。"),
            _p("subject_column", "受试者 ID", "subject_id", "", "text", section="数据输入", description="用于指纹和分组验证。"),
            _p("session_column", "会话 ID", "session_id", "", "text", section="数据输入", description="至少两个会话。"),
            _p("behavior_file", "行为/量表", "", "", "file", required=False, section="数据输入", description="行为预测时必需。"),
            _p("similarity", "指纹相似度", "pearson", "", "choice", choices=("pearson", "spearman", "cosine"), section="脑指纹", description="用于跨会话匹配。"),
            _p("edge_mask", "边掩膜", "upper_triangle", "", "choice", choices=("upper_triangle", "positive_only", "custom"), section="脑指纹", description="自定义时绑定掩膜文件。"),
            _p("prediction_model", "行为预测", "ridge", "", "choice", choices=("none", "CPM", "ridge", "elastic_net"), section="行为预测", description="预测必须独立于指纹识别报告。"),
            _p("permutations", "置换次数", "1000", "次", "int", "0", "1000000", "1", section="推断", description="保持受试者/会话结构。"),
            _p("seed", "随机种子", "2026", "整数", "int", "0", "2147483647", "1", section="推断", description="置换与 CV 可复现。"),
        ],
        [
            _v("脑指纹与行为预测", "可识别性矩阵、预测散点和边稳定性图", "受试者/观测值", "相似度/预测值", "CSV/NPZ", "SVG/PDF/PNG", "分别报告识别和预测，避免在同数据上乐观评估。"),
        ],
    ),
    "B13": _e(
        [
            _p("manifest_file", "多模态清单", "", "", "file", required=True, section="数据输入", description="受试者到 MRI、dMRI、EEG、量表路径的表。"),
            _p("fusion", "融合层级", "late", "", "choice", choices=("early", "intermediate", "late"), section="融合", description="明确每模态预处理和缺失策略。"),
            _p("missing_modality", "缺失模态策略", "complete_case", "", "choice", choices=("complete_case", "mask", "impute", "modality_dropout"), section="融合", description="不得以标签信息插补。"),
            _p("site_harmonization", "站点校正", "ComBat", "", "choice", choices=("none", "ComBat", "within_fold"), section="预处理", description="校正器必须在训练 fold 内拟合。"),
            _p("latent_dimensions", "融合维度", "64", "个", "int", "2", "4096", "1", section="模型", description="表示维数。"),
            _p("model", "融合模型", "linear_baseline", "", "choice", choices=("linear_baseline", "multi_view", "neural_network", "custom"), section="模型", description="先保留单模态和简单基线。"),
            _p("outer_folds", "外层折数", "5", "folds", "int", "2", "50", "1", section="验证", description="按受试者/站点分组。"),
            _p("epochs", "训练轮数", "100", "epochs", "int", "1", "100000", "1", section="训练", description="神经网络模式使用。"),
            _p("learning_rate", "学习率", "0.001", "", minimum="0.000000001", maximum="10", step="0.0001", section="训练", description="神经网络模式使用。"),
            _p("seed", "随机种子", "2026", "整数", "int", "0", "2147483647", "1", section="验证", description="划分和训练可复现。"),
        ],
        [
            _v("多模态融合", "模态可用性、嵌入、消融和验证曲线", "样本/模态", "表示或性能", "CSV/NPZ/JSON", "SVG/PDF/PNG", "训练结果须与单模态基线、缺失模态和站点效应对照。"),
        ],
    ),
    "B14": _e(
        [
            _p("task", "影像任务", "segmentation", "", "choice", choices=("segmentation", "image_synthesis"), section="任务", description="分割与生成使用条件参数和不同指标。"),
            _p("dataset_manifest", "数据清单", "", "", "file", required=True, section="数据输入", description="影像、标注、受试者和站点 ID。"),
            _p("modalities", "输入模态", "T1w", "", "text", section="数据输入", description="逗号分隔且保留顺序。"),
            _p("target_spacing", "目标体素间距", "1,1,1", "mm", "text", section="预处理", description="三轴间距；记录插值方法。"),
            _p("patch_size", "训练 patch", "96,96,96", "voxels", "text", section="训练", description="三维整数；受显存限制。"),
            _p("architecture", "网络", "UNet", "", "choice", choices=("UNet", "DynUNet", "SwinUNETR", "custom"), section="模型", description="生成任务须选择适配架构而非默认沿用分割网络。"),
            _p("loss", "损失函数", "DiceCE", "", "choice", choices=("Dice", "DiceCE", "Focal", "L1", "custom"), section="模型", description="须与任务和标签匹配。"),
            _p("batch_size", "批大小", "2", "个", "int", "1", "1024", "1", section="训练", description="按显存调整。"),
            _p("epochs", "训练轮数", "300", "epochs", "int", "1", "100000", "1", section="训练", description="记录早停规则。"),
            _p("learning_rate", "学习率", "0.0001", "", minimum="0.000000001", maximum="10", step="0.00001", section="训练", description="与优化器和调度器一起记录。"),
            _p("folds", "交叉验证折数", "5", "folds", "int", "2", "50", "1", section="验证", description="按受试者分组。"),
            _p("mixed_precision", "混合精度", "true", "", "bool", choices=("false", "true"), section="资源", description="保存硬件和数值精度。"),
            _p("seed", "随机种子", "2026", "整数", "int", "0", "2147483647", "1", section="验证", description="增强、划分和训练可复现。"),
        ],
        [
            _v("医学影像模型结果", "正交切片叠加、误差图和训练曲线", "空间/epoch", "标签、强度或损失", "NIfTI/CSV/JSON", "PNG/TIFF/PDF", "分割报告 Dice 与 HD95；生成任务使用独立质量与真实性审查。"),
        ],
    ),
    "B15": _e(
        [
            _p("data_file", "分析数据", "", "", "file", required=True, section="数据输入", description="每行观察，含网络、状态、行为和协变量。"),
            _p("exposure", "自变量 X", "", "", "text", section="模型", description="预先定义暴露/预测变量。"),
            _p("mediator", "中介变量 M", "", "", "text", section="模型", description="脑网络候选中介。"),
            _p("outcome", "结局 Y", "", "", "text", section="模型", description="连续、二元或有序结局。"),
            _p("covariates", "协变量", "", "", "text", required=False, section="模型", description="逗号分隔；不能仅由结果选择。"),
            _p("model", "模型族", "linear", "", "choice", choices=("linear", "logistic", "SEM", "mixed_effects"), section="模型", description="根据结局和重复测量选择。"),
            _p("bootstrap_count", "间接效应 Bootstrap", "5000", "次", "int", "100", "1000000", "100", section="推断", description="保持聚类结构时需分组重采样。"),
            _p("alpha", "置信水平尾概率", "0.05", "比例", minimum="0.000001", maximum="0.5", step="0.001", section="推断", description="默认对应 95% 区间。"),
            _p("seed", "随机种子", "2026", "整数", "int", "0", "2147483647", "1", section="推断", description="Bootstrap 可复现。"),
        ],
        [
            _v("中介候选模型", "路径图、系数森林图和间接效应分布", "路径/效应", "估计值与区间", "CSV/JSON", "SVG/PDF/PNG", "只能支持统计中介候选，不自动建立因果关系。"),
        ],
    ),
    "B16": _e(
        [
            _p("brain_map", "疾病脑图", "", "", "file", required=True, section="数据输入", description="NIfTI/GIFTI/CIFTI 或分区表，必须声明空间。"),
            _p("annotation_source", "注释图谱", "receptors", "", "choice", choices=("receptors", "AHBA", "metabolism", "custom"), section="注释", description="每个注释保留来源和版本。"),
            _p("custom_annotation", "自定义注释", "", "", "file", required=False, section="注释", description="annotation_source=custom 时使用。"),
            _p("target_space", "统一空间", "fsaverage", "", "choice", choices=("MNI152", "fsaverage", "fsLR", "CIVET"), section="空间", description="变换方法和密度必须记录。"),
            _p("association", "关联统计", "spearman", "", "choice", choices=("pearson", "spearman", "PLS"), section="统计", description="PLS 需独立成分选择与稳定性。"),
            _p("spatial_null", "空间零模型", "alexander_bloch", "", "choice", choices=("alexander_bloch", "vasa", "burt2020", "moran", "none"), section="推断", description="应匹配数据类型并保留空间自相关。"),
            _p("permutations", "零模型次数", "10000", "次", "int", "100", "1000000", "100", section="推断", description="次数和随机种子写入结果。"),
            _p("correction", "富集校正", "FDR", "", "choice", choices=("FDR", "Bonferroni", "none"), section="富集", description="定义比较族。"),
            _p("seed", "随机种子", "2026", "整数", "int", "0", "2147483647", "1", section="推断", description="空间 null 可复现。"),
        ],
        [
            _v("影像-分子空间关联", "脑图、关联散点、零分布和富集点图", "空间/相关系数", "脑图值或概率", "NIfTI/GIFTI/CIFTI/CSV/NPZ", "SVG/PDF/PNG", "必须使用空间约束零模型，不能使用朴素独立置换代替。"),
        ],
    ),
    "B17": _e(
        [
            _p("connectivity_file", "个体结构连接", "", "", "file", required=True, section="患者模型", description="带长度、权重和分区标签。"),
            _p("empirical_observables", "经验观测", "", "", "file", required=True, section="患者模型", description="用于拟合/验证的 EEG、BOLD 或 FC。"),
            _p("local_model", "局部模型", "ReducedWongWang", "", "choice", choices=("ReducedWongWang", "JansenRit", "WilsonCowan", "custom"), section="动力学", description="参数的生理解释依模型而异。"),
            _p("fit_method", "参数拟合", "Bayesian", "", "choice", choices=("grid", "Bayesian", "ABC", "gradient_free"), section="拟合", description="必须保留后验/不确定性而非单点。"),
            _p("fit_parameters", "待拟合参数", "global_coupling,noise", "", "text", section="拟合", description="逗号分隔并由模型定义边界。"),
            _p("duration", "仿真时长", "300", "s", minimum="0.01", maximum="1000000", step="1", section="数值求解", description="须包含足够暂态和观测窗。"),
            _p("time_step", "积分步长", "0.1", "ms", minimum="0.000001", maximum="1000", step="0.001", section="数值求解", description="按模型稳定性设置。"),
            _p("posterior_samples", "后验样本数", "2000", "个", "int", "1", "10000000", "1", section="拟合", description="估计不确定性。"),
            _p("intervention_protocol", "虚拟干预协议", "", "", "file", required=False, section="干预", description="只用于研究仿真，不预测个体疗效。"),
            _p("seed", "随机种子", "2026", "整数", "int", "0", "2147483647", "1", section="拟合", description="拟合和模拟可复现。"),
        ],
        [
            _v("虚拟患者拟合", "经验-模拟对照、后验分布和区域时序", "观测/参数/时间", "拟合量", "HDF5/NPZ/CSV", "SVG/PDF/PNG", "必须显示不确定性和外部验证；不能展示为临床疗效预测。"),
        ],
    ),
    "C01": _e(
        [
            _p("frequency", "刺激频率", "10", "Hz", minimum="1", maximum="80", step="0.1", description="合成 VEP 基频。"),
            _p("harmonic_ratio", "二次谐波比", "0.35", "比例", minimum="0", maximum="2", step="0.01", description="二次谐波峰值/基频峰值。"),
            _p("sample_rate", "采样率", "250", "Hz", minimum="50", maximum="2000", step="1", description="须使基频和启用谐波低于 Nyquist。"),
            _p("duration", "窗长", "4", "s", minimum="0.5", maximum="30", step="0.1", description="单个合成 epoch 长度。"),
            _p("signal_amplitude", "信号幅值", "10", "μV", minimum="0.001", maximum="500", step="0.1", description="基频峰值。"),
            _p("noise", "白噪声标准差", "3", "μV", minimum="0", maximum="500", step="0.1", description="不是直接指定的 SNR。"),
            _p("seed", "随机种子", "2026", "整数", "int", "0", "2147483647", "1", description="合成波形可复现。"),
            _p("phase", "基频相位", "0", "degree", minimum="-360", maximum="360", step="1", required=False, section="高级参数", description="当前 runner 固定相位且尚未读取。"),
        ],
        [
            _v("VEP 合成信号", "时序、功率谱与频谱峰图", "时间/频率", "电位/功率", "CSV/NPZ", "SVG/PDF/PNG", "只作为算法测试信号，不显示成真实脑源或头皮拓扑。"),
        ],
    ),
    "C02": _e(
        [
            _p("target_frequency", "目标频率", "10", "Hz", minimum="1", maximum="80", step="0.1", description="必须是四个候选之一。"),
            _p("candidate_1", "候选频率 1", "8", "Hz", minimum="1", maximum="80", step="0.1", description="候选频率须互不重复。"),
            _p("candidate_2", "候选频率 2", "10", "Hz", minimum="1", maximum="80", step="0.1", description="候选频率须互不重复。"),
            _p("candidate_3", "候选频率 3", "12", "Hz", minimum="1", maximum="80", step="0.1", description="候选频率须互不重复。"),
            _p("candidate_4", "候选频率 4", "15", "Hz", minimum="1", maximum="80", step="0.1", description="候选频率须互不重复。"),
            _p("sample_rate", "采样率", "250", "Hz", minimum="50", maximum="2000", step="1", description="候选频率及目标二次谐波必须低于 Nyquist。"),
            _p("duration", "单试次窗长", "3", "s", minimum="0.5", maximum="30", step="0.1", description="当前 ITR 直接使用该时长。"),
            _p("signal_amplitude", "信号幅值", "10", "μV", minimum="0.001", maximum="500", step="0.1", description="合成目标基频峰值。"),
            _p("noise", "白噪声标准差", "4", "μV", minimum="0", maximum="500", step="0.1", description="合成噪声尺度。"),
            _p("seed", "随机种子", "2026", "整数", "int", "0", "2147483647", "1", description="4 类×6 次的 24 个平衡合成 trial 可复现。"),
            _p("trials_per_class", "每类试次数", "6", "trials", "int", "1", "100000", "1", required=False, section="高级参数", description="当前 runner 固定四个候选频率各 6 次；该高级字段尚未驱动 runner。"),
            _p("inter_trial_interval", "试次间隔", "0", "s", minimum="0", maximum="60", step="0.1", required=False, section="高级参数", description="当前 runner 的 ITR 尚未包含。"),
        ],
        [
            _v("SSVEP 解码基准", "候选得分、平衡混淆矩阵与性能曲线", "候选/真实类别/SNR", "投影功率或性能", "CSV/NPZ", "SVG/PDF/PNG", "当前 runner 生成四个频率各 6 次的平衡混淆矩阵；仍仅为单通道投影，不代表 CCA/FBCCA/TRCA。"),
        ],
    ),
    "C03": _e(
        [
            _p("classes", "类别数", "4", "个", "int", "2", "1000", "1", description="代数 ITR 类别数。"),
            _p("accuracy", "接受后准确率", "0.88", "比例", minimum="0", maximum="1", step="0.001", description="应明确为未拒识决策的条件准确率。"),
            _p("rejection", "拒识率", "0.08", "比例", minimum="0", maximum="0.99", step="0.001", description="低置信决策比例。"),
            _p("window", "解码窗长", "2.0", "s", minimum="0.05", maximum="60", step="0.01", description="参与端到端延迟。"),
            _p("step", "滑窗步长", "0.5", "s", minimum="0.01", maximum="60", step="0.01", description="必须不大于 window。"),
            _p("processing_latency", "处理延迟", "80", "ms", minimum="0", maximum="60000", step="1", description="窗结束到输出的处理时间。"),
            _p("packet_loss", "丢包率", "0.02", "比例", minimum="0", maximum="0.99", step="0.001", description="命令链路丢失。"),
            _p("selection_interval", "独立选择周期", "2.0", "s", minimum="0.01", maximum="3600", step="0.01", required=False, section="高级参数", description="有效 ITR 使用该独立选择周期，且不得小于滑窗 step；命令输出率仍按 step 计算。"),
            _p("decision_smoothing", "决策平滑窗", "1", "个输出", "int", "1", "1000", "1", required=False, section="高级参数", description="当前 runner 尚未实现连续回放。"),
        ],
        [
            _v("伪在线吞吐", "命令去向、时延与吞吐图", "命令状态/时间", "比例、命令率或 ITR", "CSV/JSONL", "SVG/PDF/PNG", "命令输出率按 step、有效 ITR 按 selection_interval 计算；两者仍是未经连续 EEG 事件验证的代数预演。"),
        ],
    ),
    "C04": _e(
        [
            _p("refresh_rate", "刷新率", "60", "Hz", minimum="24", maximum="1000", step="0.001", description="应优先填光电/系统实测刷新率。"),
            _p("requested_frequency", "请求刺激频率", "10", "Hz", minimum="0.5", maximum="500", step="0.01", description="必须不高于刷新率一半。"),
            _p("duration", "刺激时长", "30", "s", minimum="1", maximum="3600", step="0.1", description="帧计划持续时间。"),
            _p("dropped_frames", "估计掉帧率", "0.002", "比例", minimum="0", maximum="0.5", step="0.0001", description="当前 runner 只按比例折减周期，不模拟实际时序。"),
            _p("coding_mode", "刺激编码", "方波 50% 占空", "", "choice", choices=("方波 50% 占空", "正弦亮度", "相位编码", "自定义帧序列"), required=False, section="高级参数", description="当前 runner 只支持对称半周期方波量化。"),
            _p("phase", "起始相位", "0", "degree", minimum="0", maximum="359", step="1", required=False, section="高级参数", description="当前 runner 尚未生成逐帧序列。"),
            _p("frame_log", "实测帧时间戳", "", "", "file", required=False, section="实测校验", description="可由 PsychoPy/Psychtoolbox 或光电二极管日志导入。"),
        ],
        [
            _v("刺激帧计划", "逐帧状态带状图与频率误差图", "帧号/目标频率", "亮灭状态/频率误差", "CSV/JSON", "SVG/PDF/PNG", "计划值和实测帧时间必须分开显示。"),
            _v("实测相位稳定性", "相位误差时序与频谱", "时间 (s)", "相位误差 (degree)", "CSV", "SVG/PDF/PNG", "仅在导入实测 frame_log 后可用。"),
        ],
    ),
    "C05": _e(
        [
            _p("initial_distance", "初始距离", "10", "m", minimum="0.1", maximum="10000", step="0.1", description="当前 runner 是一维目标距离。"),
            _p("autonomy_weight", "自主控制权重", "0.65", "比例", minimum="0", maximum="1", step="0.01", description="其余权重给 BCI 指令。"),
            _p("bci_noise", "BCI 指令噪声", "0.25", "m/step", minimum="0", maximum="100", step="0.01", description="一维高斯扰动。"),
            _p("autonomy_gain", "自主增益", "0.18", "比例/step", minimum="0.001", maximum="1", step="0.001", description="每步按剩余距离给出前进量。"),
            _p("command_loss", "命令丢失率", "0.05", "比例", minimum="0", maximum="0.99", step="0.001", description="丢失时该步运动为零。"),
            _p("steps", "最大步数", "80", "steps", "int", "1", "100000", "1", description="任务 horizon。"),
            _p("seed", "随机种子", "2026", "整数", "int", "0", "2147483647", "1", description="指令噪声和丢失可复现。"),
            _p("completion_tolerance", "完成容差", "0.05", "m", minimum="0", maximum="1000", step="0.01", required=False, section="高级参数", description="当前 runner 固定 0.05 m。"),
            _p("latency", "控制延迟", "0", "steps", "int", "0", "10000", "1", required=False, section="高级参数", description="当前 runner 尚未实现。"),
        ],
        [
            _v("共享控制轨迹", "距离-控制-干预时序图", "步骤", "距离/控制量", "CSV/NPZ", "SVG/PDF/PNG", "当前一维单调模型的路径长度不是独立效率指标。"),
            _v("干预组成", "互斥事件堆叠图", "步骤/事件", "比例", "CSV", "SVG/PDF/PNG", "负指令钳制与丢包分开记录；同一步按是否发生任一干预去重，因此总干预率不超过 100%。"),
        ],
    ),
    "C06": _e(
        [
            _p("map_file", "二维地图", "", "", "file", required=True, section="场景", description="占据栅格或矢量障碍地图。"),
            _p("robot_model", "机器人运动学", "differential_drive", "", "choice", choices=("differential_drive", "ackermann", "holonomic"), section="机器人", description="决定可行运动。"),
            _p("start_pose", "起始位姿", "0,0,0", "m,m,degree", "text", section="场景", description="x、y、航向。"),
            _p("goal_pose", "目标位姿", "10,0,0", "m,m,degree", "text", section="场景", description="目标和容差由适配器验证。"),
            _p("planner", "规划器", "A*", "", "choice", choices=("A*", "DWA", "RRT*", "shared_autonomy"), section="控制", description="高保真模式绑定 ROS2/Webots 实现。"),
            _p("max_speed", "最大线速度", "1", "m/s", minimum="0.001", maximum="100", step="0.01", section="约束", description="模型参数，不直接下发设备。"),
            _p("max_turn_rate", "最大转速", "90", "degree/s", minimum="0.001", maximum="10000", step="1", section="约束", description="运动学上限。"),
            _p("bci_confusion", "BCI 混淆矩阵", "", "", "text", section="BCI", description="JSON 方阵并带命令标签。"),
            _p("latency", "命令延迟", "100", "ms", minimum="0", maximum="60000", step="1", section="BCI", description="可扩展为分布。"),
            _p("collision_radius", "碰撞半径", "0.3", "m", minimum="0", maximum="100", step="0.01", section="安全", description="由机器人几何确定。"),
            _p("trials", "重复任务", "100", "次", "int", "1", "100000", "1", section="运行", description="用于成功率和碰撞率。"),
            _p("seed", "随机种子", "2026", "整数", "int", "0", "2147483647", "1", section="运行", description="误差和场景扰动可复现。"),
        ],
        [
            _v("地面机器人任务", "二维地图轨迹、TTC 和事件时间线", "空间/时间", "位姿、速度或安全裕度", "CSV/JSON/ROS bag", "SVG/PDF/PNG/MP4", "仅 planned 场景；未连接真实机器人或 ROS2 时不得显示运行成功。"),
        ],
    ),
    "C07": _e(
        [
            _p("urdf_file", "机械臂 URDF", "", "", "file", required=True, section="机器人", description="含关节、碰撞和坐标系。"),
            _p("end_effector", "末端执行器 link", "", "", "text", section="机器人", description="URDF link 名。"),
            _p("initial_joints", "初始关节角", "", "degree", "text", section="场景", description="按 URDF 关节顺序。"),
            _p("target_pose", "目标位姿", "", "m/quaternion", "text", section="场景", description="位置、姿态和坐标系。"),
            _p("planner", "运动规划器", "RRTConnect", "", "choice", choices=("解析 IK", "RRTConnect", "Cartesian", "shared_autonomy"), section="控制", description="须报告失败和碰撞检查。"),
            _p("joint_velocity_limit", "速度上限缩放", "0.5", "比例", minimum="0.001", maximum="1", step="0.01", section="约束", description="相对 URDF 上限。"),
            _p("bci_commands", "BCI 选择命令", "选择,取消,执行,停止", "", "text", section="BCI", description="须包含停止。"),
            _p("confidence_threshold", "命令置信阈值", "0.7", "比例", minimum="0", maximum="1", step="0.01", section="BCI", description="低置信拒识。"),
            _p("latency", "命令延迟", "100", "ms", minimum="0", maximum="60000", step="1", section="BCI", description="解码到控制器。"),
            _p("grasp_tolerance", "抓取位姿容差", "10", "mm", minimum="0", maximum="1000", step="0.1", section="任务", description="成功判据的一部分。"),
            _p("seed", "随机种子", "2026", "整数", "int", "0", "2147483647", "1", section="运行", description="规划和误差可复现。"),
        ],
        [
            _v("机械臂规划与抓取", "三维动画、关节时序和末端误差图", "时间/三维空间", "关节角或位姿误差", "CSV/JSON/ROS bag", "SVG/PDF/PNG/MP4", "缺 URDF 和控制器适配时只保存配置，不生成伪轨迹。"),
        ],
    ),
    "C08": _e(
        [
            _p("world_file", "无人机场景", "", "", "file", required=True, section="场景", description="Webots/PyBullet 世界或障碍清单。"),
            _p("vehicle_model", "飞行器模型", "quadrotor_point_mass", "", "choice", choices=("quadrotor_point_mass", "Webots model", "custom"), section="飞行器", description="点质量仅为降阶模型。"),
            _p("waypoints", "航点", "", "m", "text", section="场景", description="JSON 三维坐标列表。"),
            _p("wind", "平均风", "0,0,0", "m/s", "text", section="扰动", description="三维风向量。"),
            _p("max_speed", "最大速度", "5", "m/s", minimum="0.01", maximum="1000", step="0.1", section="约束", description="模型上限。"),
            _p("geofence_file", "地理围栏", "", "", "file", required=False, section="安全", description="多边形/体积边界。"),
            _p("bci_confidence_threshold", "BCI 置信阈值", "0.7", "比例", minimum="0", maximum="1", step="0.01", section="BCI", description="低置信命令拒识。"),
            _p("network_latency", "网络延迟", "100", "ms", minimum="0", maximum="60000", step="1", section="链路", description="远程控制延迟。"),
            _p("network_loss", "网络丢包", "0.01", "比例", minimum="0", maximum="0.99", step="0.001", section="链路", description="独立包丢失近似。"),
            _p("failsafe", "失联策略", "悬停", "", "choice", choices=("悬停", "返航", "降落", "急停"), section="安全", description="仅模拟逻辑，真实设备须另行验收。"),
            _p("seed", "随机种子", "2026", "整数", "int", "0", "2147483647", "1", section="运行", description="风和链路扰动可复现。"),
        ],
        [
            _v("无人机任务", "三维航迹、速度能耗和安全事件图", "空间/时间", "位置、速度或代理能耗", "CSV/GeoJSON/KML/JSON", "SVG/PDF/PNG/MP4", "planned 模型不代表真实飞控或空域安全验证。"),
        ],
    ),
    "C09": _e(
        [
            _p("hand_model", "手/外骨骼模型", "", "", "file", required=True, section="设备", description="OpenSim/MuJoCo/自定义关节模型。"),
            _p("dofs", "控制自由度", "MCP,PIP,DIP", "", "text", section="设备", description="关节名称必须与模型对应。"),
            _p("initial_angles", "初始角度", "", "degree", "text", section="任务", description="按 DOF 顺序。"),
            _p("target_angles", "目标角度", "", "degree", "text", section="任务", description="必须在个体 ROM 内。"),
            _p("rom_limits", "个体活动范围", "", "degree", "text", section="安全", description="患者/设备校准值，不能用通用默认替代。"),
            _p("speed_limit", "角速度上限", "30", "degree/s", minimum="0.01", maximum="10000", step="0.1", section="安全", description="设备模型约束。"),
            _p("torque_limit", "扭矩上限", "", "N·m", "text", section="安全", description="必须来自设备和个体评估。"),
            _p("assistance_gain", "助力比例", "0.5", "比例", minimum="0", maximum="1", step="0.01", section="控制", description="模型助力权重。"),
            _p("bci_commands", "BCI 命令", "张开,闭合,停止", "", "text", section="BCI", description="须包含安全停止。"),
            _p("latency", "命令延迟", "100", "ms", minimum="0", maximum="60000", step="1", section="BCI", description="解码到执行。"),
            _p("seed", "随机种子", "2026", "整数", "int", "0", "2147483647", "1", section="运行", description="误差场景可复现。"),
        ],
        [
            _v("手外骨骼运动", "关节角/扭矩时序、限位带和三维动画", "时间", "角度/扭矩", "CSV/OpenSim MOT/STO/JSON", "SVG/PDF/PNG/MP4", "没有设备与患者校准时只做运动学配置检查。"),
        ],
    ),
    "C10": _e(
        [
            _p("task", "复现任务", "incremental_learning", "", "choice", choices=("incremental_learning", "deep_decoder", "LLM_BMI_agent"), section="任务", description="三类任务必须使用条件参数和不同评估。"),
            _p("dataset_manifest", "跨会话数据清单", "", "", "file", required=True, section="数据输入", description="受试者、会话、模态、标签和分组 ID。"),
            _p("preprocessing_config", "信号预处理配置", "", "", "file", required=True, section="预处理", description="滤波、分段、归一化和通道选择。"),
            _p("split_strategy", "验证划分", "leave_session_out", "", "choice", choices=("leave_session_out", "leave_subject_out", "group_kfold", "chronological"), section="验证", description="避免会话和受试者泄漏。"),
            _p("model", "模型", "linear_baseline", "", "choice", choices=("linear_baseline", "CNN", "Transformer", "custom"), section="模型", description="LLM 代理另需模型端点与工具 schema。"),
            _p("epochs", "训练轮数", "100", "epochs", "int", "1", "100000", "1", section="训练", description="线性/代理模式可忽略。"),
            _p("learning_rate", "学习率", "0.001", "", minimum="0.000000001", maximum="10", step="0.0001", section="训练", description="与优化器一起记录。"),
            _p("replay_buffer", "回放缓冲", "1000", "samples", "int", "0", "100000000", "1", section="增量学习", description="零表示无回放。"),
            _p("llm_endpoint", "LLM 模型端点标识", "", "", "text", required=False, section="LLM 代理", description="只保存非秘密模型/服务标识，绝不保存密钥。"),
            _p("tool_schema_file", "代理工具 schema", "", "", "file", required=False, section="LLM 代理", description="LLM_BMI_agent 模式使用。"),
            _p("seed", "随机种子", "2026", "整数", "int", "0", "2147483647", "1", section="验证", description="划分和训练可复现。"),
        ],
        [
            _v("自适应 AI 复现", "跨会话准确率矩阵、遗忘/迁移曲线与代理事件链", "会话/增量步骤", "性能", "CSV/JSONL/NPZ", "SVG/PDF/PNG", "训练与代理评估不称为物理仿真，也不声称复现组内专有算法。"),
        ],
    ),
    "D01": _e(
        [
            _p("R0", "平衡半径", "3", "μm", minimum="0.01", maximum="1000", step="0.01", description="现有 MATLAB 模型的名义泡半径。"),
            _p("f1", "驱动频率 1", "5", "MHz", minimum="0.001", maximum="1000", step="0.001", description="第一路声学驱动频率。"),
            _p("f2", "驱动频率 2", "0.6", "MHz", minimum="0.001", maximum="1000", step="0.001", description="第二路声学驱动频率。"),
            _p("p1", "声压 1", "5000", "Pa", minimum="0", maximum="1000000000", step="1", description="第一路驱动压力幅值；不是临床推荐。"),
            _p("p2", "声压 2", "5000", "Pa", minimum="0", maximum="1000000000", step="1", description="第二路驱动压力幅值；不是临床推荐。"),
            _p("G", "组织剪切模量", "20", "kPa", minimum="0", maximum="100000", step="0.1", description="黏弹组织参数。"),
            _p("D", "泡间距", "60", "μm", minimum="0.01", maximum="1000000", step="0.01", description="泡心间距，必须大于几何接触距离。"),
            _p("bubble_count", "微泡数量", "2", "个", "int", "1", "10000", "1", required=False, section="泡群", description="当前已确认双泡/多泡脚本；适配器须匹配脚本。"),
            _p("radius_distribution", "半径分布", "monodisperse", "", "choice", choices=("monodisperse", "lognormal", "custom"), required=False, section="泡群", description="当前 R0 表示单一半径。"),
            _p("phase_offset", "双频相位差", "0", "degree", minimum="-360", maximum="360", step="1", required=False, section="驱动", description="现有脚本是否支持须先核实。"),
            _p("cycles", "仿真周期数", "20", "f1 cycles", "int", "1", "100000", "1", section="数值求解", description="20 周期已做过数值验收；更长时长需重新检查。"),
            _p("relative_tolerance", "相对容差", "1e-6", "", minimum="0.000000000001", maximum="0.1", step="0.0000001", section="数值求解", description="ODE45 相对误差容限。"),
            _p("absolute_tolerance", "绝对容差", "1e-9", "", minimum="0.000000000000001", maximum="0.1", step="0.000000001", section="数值求解", description="须结合状态变量尺度解释。"),
            _p("max_step", "最大积分步长", "1e-10", "s", minimum="0.000000000000001", maximum="1", step="0.000000000001", section="数值求解", description="高频泡动力学的数值上限。"),
            _p("source_directory", "MATLAB 脚本目录", "", "", "directory", required=True, section="外部引擎", description="DGroup_Ultrasound 中已验证来源；配置阶段可留空。"),
        ],
        [
            _v("微泡径向动力学", "多泡半径与壁速度时序图", "时间 (μs)", "R/R0 或壁速度", "MAT/HDF5/CSV", "SVG/PDF/PNG", "显示每个泡、无耦合对照和相互作用差。"),
            _v("微泡频谱与扫描", "频谱、相图和参数热图", "频率/参数", "响应幅值", "MAT/HDF5/CSV", "SVG/PDF/PNG", "长程、扫参和空化解释须在独立验证后启用。"),
        ],
    ),
    "D02": _e(
        [
            _p("bubble_model", "径向方程", "Keller-Miksis", "", "choice", choices=("Rayleigh-Plesset", "Keller-Miksis", "Gilmore", "custom"), section="模型", description="未逐式验证前不标记可用。"),
            _p("shell_model", "包膜模型", "Marmottant", "", "choice", choices=("none", "Marmottant", "Church", "de Jong", "custom"), section="模型", description="参数集合随包膜模型变化。"),
            _p("R0", "平衡半径", "3", "μm", minimum="0.01", maximum="1000", step="0.01", section="微泡", description="名义或分布中心。"),
            _p("drive_frequency", "驱动频率", "1", "MHz", minimum="0.001", maximum="1000", step="0.001", section="驱动", description="声学驱动基频。"),
            _p("peak_negative_pressure", "峰值负压", "0.1", "MPa", minimum="0", maximum="1000", step="0.001", section="驱动", description="演示值，不是安全建议。"),
            _p("pulse_cycles", "脉冲周期", "10", "cycles", "int", "1", "1000000", "1", section="驱动", description="包络内周期数。"),
            _p("liquid_density", "液体密度", "1000", "kg/m³", minimum="1", maximum="100000", step="1", section="介质", description="模型介质参数。"),
            _p("liquid_viscosity", "动力黏度", "0.001", "Pa·s", minimum="0", maximum="1000000", step="0.0001", section="介质", description="液体/组织有效黏度。"),
            _p("surface_tension", "表面张力", "0.072", "N/m", minimum="0", maximum="10000", step="0.001", section="介质", description="包膜模型可能替换其含义。"),
            _p("shell_parameters", "包膜参数", "", "", "text", section="微泡", description="JSON：弹性、黏性、屈曲/破裂半径等。"),
            _p("gas_model", "泡内气体模型", "polytropic", "", "choice", choices=("polytropic", "van_der_Waals", "custom"), section="模型", description="保存指数和 EOS 参数。"),
            _p("solver", "ODE 求解器", "ode45", "", "choice", choices=("ode45", "ode15s", "solve_ivp", "custom"), section="数值求解", description="刚性和事件检测需核实。"),
            _p("relative_tolerance", "相对容差", "1e-6", "", minimum="0.000000000001", maximum="0.1", step="0.0000001", section="数值求解", description="须做收敛检查。"),
        ],
        [
            _v("单泡非线性动力学", "半径/壁速时序、相图、频谱和分岔图", "时间/频率/驱动参数", "泡响应", "MAT/HDF5/CSV", "SVG/PDF/PNG", "planned 模型须逐式、逐图与文献或实验真值比对。"),
        ],
    ),
    "D03": _e(
        [
            _p("kwave_directory", "k-Wave 1.4.1 目录", "", "", "directory", required=True, section="外部引擎", description="必须与 PROTEUS 的 1.3 隔离。"),
            _p("dimension", "维度", "2D", "", "choice", choices=("1D", "2D", "3D", "axisymmetric"), section="网格", description="决定网格字段。"),
            _p("grid_size", "网格点数", "256,256", "voxels", "text", section="网格", description="Nx,Ny[,Nz]，运行前估算内存。"),
            _p("grid_spacing", "网格间距", "0.1,0.1", "mm", "text", section="网格", description="须解析最短波长与介质边界。"),
            _p("pml_size", "PML 厚度", "20", "voxels", "text", section="网格", description="每轴或统一厚度。"),
            _p("sound_speed_file", "声速图", "", "", "file", required=True, section="介质", description="MAT/NIfTI 数组或适配器常量配置。"),
            _p("density_file", "密度图", "", "", "file", required=True, section="介质", description="与网格形状一致。"),
            _p("absorption", "吸收参数", "", "", "text", required=False, section="介质", description="JSON：alpha_coeff、alpha_power；单位必须注明。"),
            _p("source_mask", "声源掩膜", "", "", "file", required=True, section="声源", description="与网格对齐。"),
            _p("source_frequency", "中心频率", "1", "MHz", minimum="0.001", maximum="1000", step="0.001", section="声源", description="须满足每波长网格数。"),
            _p("source_pressure", "源压力", "0.1", "MPa", minimum="0", maximum="100000", step="0.001", section="声源", description="演示值，不是治疗建议。"),
            _p("sensor_mask", "传感器掩膜", "", "", "file", required=True, section="传感器", description="定义时序或场输出位置。"),
            _p("sensor_record", "记录变量", "p,p_max", "", "text", section="传感器", description="逗号列表，如 p、u、p_max；按 k-Wave 文档校验。"),
            _p("cfl", "CFL", "0.3", "比例", minimum="0.001", maximum="1", step="0.01", section="数值求解", description="时间步稳定性/精度参数。"),
            _p("end_time", "仿真终点", "", "μs", "text", section="数值求解", description="必须覆盖传播到传感器的时间。"),
            _p("backend", "求解后端", "MATLAB CPU", "", "choice", choices=("MATLAB CPU", "MATLAB GPU", "C++", "CUDA"), section="资源", description="记录二进制和硬件版本。"),
        ],
        [
            _v("k-Wave 声场", "二维/三维压力切片、轴向剖面和传感器时序", "空间/时间", "声压 (Pa)", "MAT/HDF5/NIfTI/CSV", "PNG/TIFF/PDF/MP4", "由外部 k-Wave 1.4.1 产生；显示网格、PML、单位和归一化。"),
        ],
    ),
    "D04": _e(
        [
            _p("frequency", "频率", "1.0", "MHz", minimum="0.01", maximum="100", step="0.01", description="均匀介质演示频率，不是临床参数。"),
            _p("sound_speed", "声速", "1540", "m/s", minimum="100", maximum="10000", step="1", description="均匀介质声速。"),
            _p("aperture", "孔径", "60", "mm", minimum="0.1", maximum="10000", step="0.1", description="当前解析公式的有效孔径。"),
            _p("focus_depth", "焦深", "70", "mm", minimum="0.1", maximum="10000", step="0.1", description="轴上几何焦点。"),
            _p("elements", "阵元数", "32", "个", "int", "2", "4096", "1", description="相干增益按每阵元等幅假设。"),
            _p("element_pitch", "阵元间距", "", "mm", "text", required=False, section="高级参数", description="当前 runner 未检查栅瓣。"),
            _p("apodization", "加窗", "uniform", "", "choice", choices=("uniform", "Hann", "Hamming", "Tukey"), required=False, section="高级参数", description="当前 runner 固定均匀孔径。"),
            _p("gain_normalization", "增益归一化", "每阵元等幅", "", "choice", choices=("每阵元等幅", "总声功率固定"), required=False, section="高级参数", description="当前 20log10(N) 只对应每阵元等幅的压力比。"),
        ],
        [
            _v("线阵聚焦解析预演", "延迟剖面与近似横向束宽图", "横向位置/阵元", "相对声压/延迟", "CSV/NPZ", "SVG/PDF/PNG", "当前 runner 只返回解析标量；0.886λF# 必须标明均匀矩形孔径近轴近似。"),
        ],
    ),
    "D05": _e(
        [
            _p("frequency_1", "声载频 1", "1.00", "MHz", minimum="0.001", maximum="100000", step="0.001", description="第一路标量声频。"),
            _p("frequency_2", "声载频 2", "1.01", "MHz", minimum="0.001", maximum="100000", step="0.001", description="第二路标量声频。"),
            _p("pressure_1", "声压 1", "0.30", "MPa", minimum="0", maximum="10000", step="0.001", description="演示值，不是治疗或安全建议。"),
            _p("pressure_2", "声压 2", "0.28", "MPa", minimum="0", maximum="10000", step="0.001", description="演示值。"),
            _p("phase_offset", "相位差", "0", "degree", minimum="-360", maximum="360", step="1", description="异频时只平移同一点包络。"),
            _p("display_beat_cycles", "显示拍频周期", "3", "cycles", "int", "1", "100", "1", required=False, section="可视化", description="仅控制预览范围。"),
            _p("pulse_envelope", "脉冲包络", "continuous", "", "choice", choices=("continuous", "rectangular", "Gaussian", "custom"), required=False, section="高级参数", description="当前 runner 只做连续两正弦解析叠加。"),
        ],
        [
            _v("声时域干涉包络", "载波、包络和频谱折线图", "时间 (μs)/频率", "声压 (MPa)", "CSV/NPZ", "SVG/PDF/PNG", "不含空间场、颅骨、泡动力学或神经响应。"),
        ],
    ),
    "D06": _e(
        [
            _p("pressure_field", "声场结果", "", "", "file", required=True, section="数据输入", description="带单位和坐标的 k-Wave/测量压力场。"),
            _p("cavitation_data", "空化监测数据", "", "", "file", required=True, section="数据输入", description="被动空化/水听器原始 RF 与标定。"),
            _p("baseline_data", "基线数据", "", "", "file", required=True, section="标定", description="无泡/无激励或预处理基线。"),
            _p("bubble_agent", "微泡制剂", "", "", "text", section="微泡", description="名称、批次、浓度和粒径分布；不提供剂量建议。"),
            _p("center_frequency", "治疗/激励频率", "1", "MHz", minimum="0.001", maximum="1000", step="0.001", section="声学协议", description="与接收带宽关联。"),
            _p("pulse_repetition_frequency", "脉冲重复频率", "10", "Hz", minimum="0.001", maximum="1000000", step="0.1", section="声学协议", description="仅记录实验协议。"),
            _p("pulse_cycles", "每脉冲周期数", "10", "cycles", "int", "1", "1000000", "1", section="声学协议", description="用于剂量代理聚合。"),
            _p("subharmonic_band", "次谐波频带", "0.45,0.55", "f/f0", "text", section="特征", description="归一化频带端点。"),
            _p("broadband_band", "宽带频带", "1.2,1.8", "f/f0", "text", section="特征", description="排除谐波/设备噪声后使用。"),
            _p("threshold_method", "超限阈值", "baseline_zscore", "", "choice", choices=("baseline_zscore", "ROC_calibrated", "experiment_specific"), section="标定", description="没有动物/临床标定时只输出代理和不确定性。"),
            _p("bootstrap_count", "置信区间重采样", "1000", "次", "int", "0", "1000000", "1", section="推断", description="按脉冲/实验结构重采样。"),
            _p("seed", "随机种子", "2026", "整数", "int", "0", "2147483647", "1", section="推断", description="Bootstrap 可复现。"),
        ],
        [
            _v("空化剂量代理", "频谱/时频图、剂量时序和空间超限图", "频率/时间/空间", "声学代理", "HDF5/MAT/CSV/NIfTI", "SVG/PDF/PNG/TIFF", "planned 分析只报告校准代理和置信区间，不自动判定 BBB 开放或安全。"),
        ],
    ),
    "D07": _e(
        [
            _p("proteus_directory", "PROTEUS 目录", "", "", "directory", required=True, section="外部引擎", description="官方 PROTEUS，保留其独立 k-Wave 1.3。"),
            _p("settings_file", "PROTEUS 设置", "test_settings.mat", "", "file", required=True, section="运行", description="先以官方测试设置验收；默认完整设置计算量大。"),
            _p("vascular_geometry", "血管真值", "", "", "file", required=True, section="场景", description="血管图/三维几何。"),
            _p("flow_field", "流场", "", "", "file", required=True, section="场景", description="速度与时间基准。"),
            _p("bubble_count", "微泡数", "1000", "个", "int", "1", "1000000000", "1", section="微泡", description="按显存和场景规模估算。"),
            _p("bubble_radius", "微泡半径", "2", "μm", minimum="0.01", maximum="1000", step="0.01", section="微泡", description="或由 settings 指定分布。"),
            _p("probe_geometry", "探头几何", "", "", "file", required=True, section="探头", description="阵元位置、尺寸、带宽和中心频率。"),
            _p("transmit_sequence", "发射序列", "plane_wave", "", "choice", choices=("plane_wave", "focused", "diverging", "custom"), section="发射", description="角度、焦点和 PRF 在 settings 中保留。"),
            _p("simulation_mode", "模拟内容", "RF data", "", "choice", choices=("pressure field", "RF data", "both"), section="运行", description="压力场和 RF 是不同开销。"),
            _p("backend", "后端", "GPU", "", "choice", choices=("CPU", "GPU", "remote command"), section="资源", description="官方建议物理真实默认设置使用至少 8 GB 专用显存或远端。"),
            _p("reconstruction", "重建", "DAS", "", "choice", choices=("none", "DAS", "custom"), section="成像", description="保留原始 RF，重建参数另存。"),
            _p("ulm_localization", "ULM 定位", "关闭", "", "choice", choices=("关闭", "PSF fitting", "deep model", "custom"), section="成像", description="与 RF 仿真真值分开评估。"),
            _p("seed", "随机种子", "2026", "整数", "int", "0", "2147483647", "1", section="运行", description="泡轨迹和噪声可复现。"),
        ],
        [
            _v("PROTEUS CEUS/ULM", "真值轨迹、压力场、RF 通道矩阵和成像对照", "空间/时间/通道", "声压或回波幅值", "MAT/HDF5/CSV", "PNG/TIFF/PDF/MP4", "由官方外部模拟器生成，NLabSim 不重写其 k-Wave 1.3 依赖。"),
        ],
    ),
    "D08": _e(
        [
            _p("mode", "热/溶栓协议", "bioheat", "", "choice", choices=("bioheat", "ablation", "bubble_thrombolysis"), section="任务", description="三者物理机制不同，使用条件参数。"),
            _p("pressure_field", "声场", "", "", "file", required=True, section="数据输入", description="带频率、单位和空间的压力/强度场。"),
            _p("tissue_properties", "组织热参数", "", "", "file", required=True, section="介质", description="密度、比热、导热、吸收和灌注。"),
            _p("initial_temperature", "初始温度", "37", "°C", minimum="-273.15", maximum="1000", step="0.1", section="热模型", description="模型初值。"),
            _p("duty_cycle", "占空比", "10", "%", minimum="0", maximum="100", step="0.1", section="声学协议", description="与声场幅值和脉冲序列共同决定平均功率。"),
            _p("exposure_duration", "暴露时长", "60", "s", minimum="0", maximum="1000000", step="0.1", section="声学协议", description="演示值，不是治疗建议。"),
            _p("time_step", "热求解步长", "0.1", "s", minimum="0.000001", maximum="10000", step="0.01", section="数值求解", description="须做时间收敛。"),
            _p("boundary_condition", "热边界条件", "fixed", "", "choice", choices=("fixed", "insulated", "convective", "custom"), section="热模型", description="保存所有边界参数。"),
            _p("thermal_dose", "热剂量指标", "CEM43", "", "choice", choices=("CEM43", "Arrhenius", "both"), section="输出", description="仅在热/消融模式使用。"),
            _p("clot_model", "血栓/流体模型", "", "", "file", required=False, section="溶栓", description="bubble_thrombolysis 模式必需。"),
            _p("bubble_model", "微泡模型", "", "", "file", required=False, section="溶栓", description="不能用热剂量替代机械溶栓机制。"),
        ],
        [
            _v("超声热效应/溶栓", "温度切片动画、剂量图和时间-温度曲线", "空间/时间", "温度、CEM43 或损伤代理", "HDF5/NIfTI/VTK/CSV", "PNG/TIFF/PDF/MP4", "热与微泡溶栓分开呈现；没有实验标定时只报告模型代理。"),
        ],
    ),
    "D09": _e(
        [
            _p("transducer_model", "换能器模型", "", "", "file", required=True, section="换能器", description="阵元几何、曲率、孔径、pitch、kerf 和材料。"),
            _p("impulse_response", "冲激响应", "", "", "file", required=True, section="换能器", description="实测或经核实的电声响应。"),
            _p("drive_waveform", "驱动波形", "", "", "file", required=True, section="激励", description="电压、采样率、相位和触发。"),
            _p("apodization", "阵元加窗", "uniform", "", "choice", choices=("uniform", "Hann", "Hamming", "Tukey", "custom"), section="激励", description="自定义时绑定权重。"),
            _p("medium_file", "介质", "", "", "file", required=True, section="介质", description="声速、密度和吸收。"),
            _p("scan_path", "扫描路径", "", "", "file", required=True, section="测量", description="三维坐标和顺序。"),
            _p("measured_field", "水听器实测", "", "", "file", required=False, section="测量", description="含校准、单位、姿态和时间。"),
            _p("registration", "仿真-测量配准", "rigid", "", "choice", choices=("none", "rigid", "fiducial", "custom"), section="比较", description="配准误差单独报告。"),
            _p("field_engine", "声场引擎", "k-Wave", "", "choice", choices=("k-Wave", "FOCUS", "Field II", "COMSOL"), section="外部引擎", description="不同引擎输出统一为带 provenance 的 artifact。"),
            _p("comparison_metric", "对照指标", "normalized_RMSE", "", "choice", choices=("RMSE", "normalized_RMSE", "correlation", "focal_error"), section="比较", description="同时显示残差空间图。"),
        ],
        [
            _v("换能器数字孪生", "三维声场、轴横剖面和仿真-测量残差图", "空间/频率", "声压或误差", "MAT/HDF5/NIfTI/VTK/CSV", "PNG/TIFF/PDF", "物理求解和仪器测量在外部完成；NLabSim 管理对照和 provenance。"),
        ],
    ),
    "D10": _e(
        [
            _p("pressure_field", "声场", "", "", "file", required=True, section="数据输入", description="带位置、时间、频率和单位。"),
            _p("mechanosensor_model", "机械敏感通道", "generic", "", "choice", choices=("generic", "Piezo1", "MscL", "custom"), section="分子模型", description="不在无证据时指定特定通道。"),
            _p("expression_map", "表达分布", "", "", "file", required=True, section="分子模型", description="细胞/区域表达和不确定性。"),
            _p("channel_parameters", "通道参数", "", "", "text", section="分子模型", description="JSON：开闭速率、机械耦合和电导。"),
            _p("neuron_model", "神经元模型", "Hodgkin-Huxley", "", "choice", choices=("Hodgkin-Huxley", "AdEx", "Izhikevich", "NEURON model", "custom"), section="神经元", description="模型和细胞类型绑定。"),
            _p("neuron_parameters", "神经元参数", "", "", "text", section="神经元", description="JSON 参数及来源。"),
            _p("coupling_model", "声-通道耦合", "membrane_tension", "", "choice", choices=("membrane_tension", "cavitation_proxy", "phenomenological", "custom"), section="耦合", description="须以实验校准，不能默认外推。"),
            _p("duration", "仿真时长", "1", "s", minimum="0.000001", maximum="100000", step="0.001", section="数值求解", description="覆盖声学与神经响应。"),
            _p("time_step", "积分步长", "0.01", "ms", minimum="0.000000001", maximum="1000", step="0.001", section="数值求解", description="按最快状态变量设置。"),
            _p("calibration_data", "实验标定", "", "", "file", required=False, section="验证", description="无标定时只作为机制假设模型。"),
            _p("seed", "随机种子", "2026", "整数", "int", "0", "2147483647", "1", section="数值求解", description="噪声和参数采样可复现。"),
        ],
        [
            _v("声遗传多尺度响应", "声压-通道电流-膜电位级联时序与剂量反应图", "时间/声学参数", "通道或神经响应", "HDF5/CSV/JSON", "SVG/PDF/PNG", "planned 机制模型不证明声遗传有效性或疗效。"),
        ],
    ),
    "D11": _e(
        [
            _p("state_model", "脑状态代理模型", "first_order", "", "choice", choices=("first_order", "state_space", "TVB", "custom"), section="被控对象", description="必须声明只是代理或经数据辨识模型。"),
            _p("target_profile", "目标状态时序", "", "", "file", required=True, section="控制目标", description="时间和目标值。"),
            _p("acoustic_protocol", "声刺激协议", "", "", "file", required=True, section="执行器", description="波形、上限和时序。"),
            _p("magnetic_protocol", "磁刺激协议", "", "", "file", required=True, section="执行器", description="波形、线圈/场上限和时序；不含磁热。"),
            _p("transfer_model", "执行器-状态传递", "", "", "file", required=True, section="被控对象", description="声、磁及交互传递模型。"),
            _p("controller", "控制器", "PID", "", "choice", choices=("P", "PID", "LQR", "MPC", "custom"), section="控制器", description="MPC 显示 horizon 和约束。"),
            _p("controller_parameters", "控制器参数", "", "", "text", section="控制器", description="JSON 增益、权重和 horizon。"),
            _p("sample_time", "控制采样周期", "10", "ms", minimum="0.001", maximum="100000", step="0.1", section="时序", description="闭环更新周期。"),
            _p("feedback_delay", "反馈延迟", "50", "ms", minimum="0", maximum="100000", step="0.1", section="时序", description="传感、计算和通信总延迟。"),
            _p("constraints", "执行器与状态约束", "", "", "text", section="安全", description="JSON；只做模型约束，不替代设备/伦理安全。"),
            _p("fault_scenarios", "故障场景", "dropout,delay_spike", "", "text", section="鲁棒性", description="逗号分隔；应包括失联安全状态。"),
            _p("seed", "随机种子", "2026", "整数", "int", "0", "2147483647", "1", section="鲁棒性", description="噪声和故障可复现。"),
        ],
        [
            _v("声-磁闭环孪生", "目标/状态/双执行器时序与约束违规图", "时间", "状态、声/磁控制量", "MAT/HDF5/CSV/JSONL", "SVG/PDF/PNG", "专利方向 planned 占位；不含磁热，也不声称已有生理传递模型。"),
        ],
    ),
    "D12": _e(
        [
            _p("state_input", "脑状态数据/回放", "", "", "file", required=True, section="感知", description="EEG、fUS 或融合特征，带时间戳。"),
            _p("decoder_model", "状态解码器", "", "", "file", required=True, section="感知", description="模型版本、训练集和阈值 provenance。"),
            _p("target_state", "目标状态", "", "", "text", section="控制目标", description="量纲和参考基线必须明确。"),
            _p("tfus_protocol", "tFUS 协议", "", "", "file", required=True, section="执行器", description="频率、波形、阵列和模型安全约束。"),
            _p("response_model", "状态响应模型", "", "", "file", required=True, section="被控对象", description="经实验辨识或明确降阶假设。"),
            _p("controller", "控制策略", "threshold", "", "choice", choices=("threshold", "P", "PID", "MPC", "policy"), section="控制器", description="policy 必须有离线验证和安全包络。"),
            _p("controller_parameters", "控制参数", "", "", "text", section="控制器", description="JSON 阈值、增益或权重。"),
            _p("window", "状态估计窗", "2", "s", minimum="0.001", maximum="3600", step="0.01", section="时序", description="输入到解码的观测窗。"),
            _p("update_interval", "闭环更新周期", "0.5", "s", minimum="0.001", maximum="3600", step="0.01", section="时序", description="相关重叠窗不得冒充独立决策。"),
            _p("system_latency", "系统延迟", "100", "ms", minimum="0", maximum="100000", step="1", section="时序", description="感知、解码、控制和执行总延迟。"),
            _p("safety_constraints", "安全包络", "", "", "text", section="安全", description="JSON；仅模拟检查，不替代真实系统安全验收。"),
            _p("stop_rules", "停止规则", "timeout,signal_loss,constraint", "", "text", section="安全", description="至少覆盖超时、信号丢失和约束超限。"),
            _p("trials", "回放任务数", "100", "次", "int", "1", "1000000", "1", section="验证", description="先离线/软件在环回放。"),
            _p("seed", "随机种子", "2026", "整数", "int", "0", "2147483647", "1", section="验证", description="扰动和回放采样可复现。"),
        ],
        [
            _v("超声 BCI 闭环", "端到端事件时间线、状态/控制时序与安全约束图", "时间", "状态、控制或延迟", "HDF5/CSV/JSONL", "SVG/PDF/PNG", "planned 编排模型；无外部系统和实测响应时绝不显示为真实闭环成功。"),
        ],
    ),
}


EXPECTED_CODES = tuple(
    [f"A{index:02d}" for index in range(1, 14)]
    + [f"B{index:02d}" for index in range(1, 18)]
    + [f"C{index:02d}" for index in range(1, 11)]
    + [f"D{index:02d}" for index in range(1, 13)]
)


def experiment_spec(code: str) -> dict[str, Any]:
    """Return an isolated copy of one experiment's form and visualization metadata."""
    try:
        return deepcopy(EXPERIMENT_SPECS[code])
    except KeyError as error:
        raise KeyError(f"未知实验编号：{code}") from error


def validate_parameter_value(
    spec: dict[str, Any], value: Any, strict_required: bool = False
) -> str:
    """Validate one field; scientific cross-field rules remain adapter responsibilities."""
    kind = spec.get("kind")
    if kind not in PARAMETER_KINDS:
        raise ValueError(f"不支持的参数类型：{kind}")
    text = "" if value is None else str(value).strip()
    required = bool(spec.get("required"))
    if not text:
        if kind in {"float", "int", "choice", "bool"}:
            raise ValueError(f"{spec.get('label', spec.get('name', '参数'))}不能为空")
        if kind in {"file", "directory"} and required and strict_required:
            raise ValueError(f"{spec.get('label', spec.get('name', '路径'))}在运行前必须填写")
        if kind == "text" and required and strict_required:
            raise ValueError(f"{spec.get('label', spec.get('name', '参数'))}在运行前必须填写")
        return text
    if kind in {"float", "int"}:
        try:
            number = Decimal(text)
        except InvalidOperation as error:
            raise ValueError(f"{spec['label']}必须是数字") from error
        if not number.is_finite():
            raise ValueError(f"{spec['label']}必须是有限数字")
        if kind == "int" and number != number.to_integral_value():
            raise ValueError(f"{spec['label']}必须是整数")
        minimum = spec.get("minimum", "")
        maximum = spec.get("maximum", "")
        if minimum and number < Decimal(str(minimum)):
            raise ValueError(f"{spec['label']}不能小于 {minimum} {spec.get('unit', '')}".rstrip())
        if maximum and number > Decimal(str(maximum)):
            raise ValueError(f"{spec['label']}不能大于 {maximum} {spec.get('unit', '')}".rstrip())
    elif kind == "choice":
        choices = [str(item) for item in spec.get("choices", [])]
        if text not in choices:
            raise ValueError(f"{spec['label']}必须是：{'、'.join(choices)}")
    elif kind == "bool" and text.lower() not in {"true", "false"}:
        raise ValueError(f"{spec['label']}必须是 true 或 false")
    return text


def format_parameter_constraint(spec: dict[str, Any]) -> str:
    parts: list[str] = []
    required = bool(spec.get("required"))
    if spec.get("kind") in {"file", "directory", "text"} and required:
        parts.append("运行时必填")
    else:
        parts.append("必填" if required else "可选")
    if spec.get("choices"):
        parts.append("选项：" + "、".join(str(item) for item in spec["choices"]))
    minimum = spec.get("minimum", "")
    maximum = spec.get("maximum", "")
    if minimum and maximum:
        parts.append(f"范围 {minimum}–{maximum}")
    elif minimum:
        parts.append(f"不小于 {minimum}")
    elif maximum:
        parts.append(f"不大于 {maximum}")
    if spec.get("step"):
        parts.append(f"步长 {spec['step']}")
    if spec.get("unit"):
        parts.append(f"单位 {spec['unit']}")
    return "；".join(parts)


def validate_experiment_specs() -> None:
    if tuple(EXPERIMENT_SPECS) != EXPECTED_CODES:
        raise ValueError("实验参数目录必须按 A01–D12 完整排列")
    parameter_fields = {
        "name", "label", "value", "default", "unit", "kind", "minimum", "maximum",
        "step", "choices", "required", "section", "description",
    }
    visualization_fields = {
        "title", "kind", "x_label", "y_label", "data_format", "image_format", "description",
    }
    for code, entry in EXPERIMENT_SPECS.items():
        parameters = entry.get("parameters")
        visualizations = entry.get("visualizations")
        if not isinstance(parameters, list) or not parameters:
            raise ValueError(f"{code} 缺少参数")
        names: set[str] = set()
        for parameter in parameters:
            if set(parameter) != parameter_fields:
                raise ValueError(f"{code} 参数字段不完整")
            string_fields = parameter_fields - {"choices", "required"}
            if not all(isinstance(parameter[field], str) for field in string_fields):
                raise ValueError(f"{code} 参数字符串字段无效")
            if not isinstance(parameter["choices"], list) or not all(
                isinstance(choice, str) for choice in parameter["choices"]
            ):
                raise ValueError(f"{code} 参数 choices 无效")
            if not isinstance(parameter["required"], bool):
                raise ValueError(f"{code} 参数 required 无效")
            if parameter["kind"] not in PARAMETER_KINDS:
                raise ValueError(f"{code} 参数类型无效")
            if not parameter["name"] or parameter["name"] in names:
                raise ValueError(f"{code} 参数名缺失或重复")
            names.add(parameter["name"])
            if parameter["step"] and Decimal(parameter["step"]) <= 0:
                raise ValueError(f"{code} 参数步长必须为正数")
            validate_parameter_value(parameter, parameter["default"])
        if not isinstance(visualizations, list) or not visualizations:
            raise ValueError(f"{code} 缺少可视化规格")
        for visualization in visualizations:
            if (
                set(visualization) != visualization_fields
                or not all(isinstance(value, str) and value for value in visualization.values())
            ):
                raise ValueError(f"{code} 可视化规格无效")


validate_experiment_specs()
