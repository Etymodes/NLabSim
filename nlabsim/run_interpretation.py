from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any


ParameterText = Callable[[str], str]
ParameterNumber = Callable[[str], float]
MetricText = Callable[[str], str]
MetricNumber = Callable[[str], float]
Builder = Callable[
    [ParameterText, ParameterNumber, MetricText, MetricNumber], dict[str, Any]
]

STEP_FIELDS = {
    "id",
    "title",
    "principle",
    "inputs",
    "operation",
    "outputs",
    "analysis",
}

EXPECTED_RUNNERS = frozenset(
    {
        "synthetic_eeg",
        "microstate_markov",
        "closed_loop",
        "interference_envelope",
        "cap_states",
        "dynamic_connectivity",
        "network_diffusion",
        "vep_signal",
        "vep_decoder",
        "online_bci",
        "stimulus_frames",
        "shared_control",
        "array_focus",
        "acoustic_interference",
    }
)


def _step(
    step_id: str,
    title: str,
    principle: str,
    inputs: list[str],
    operation: str,
    outputs: list[str],
    analysis: str,
) -> dict[str, Any]:
    return {
        "id": step_id,
        "title": title,
        "principle": principle,
        "inputs": inputs,
        "operation": operation,
        "outputs": outputs,
        "analysis": analysis,
    }


def _synthetic_eeg(
    p: ParameterText, _pv: ParameterNumber, m: MetricText, _mv: MetricNumber
) -> dict[str, Any]:
    analysis = (
        f"本次生成 {m('样本数')}，信号整体 RMS 为 {m('RMS')}、峰峰值为 {m('峰峰值')}。"
        f"投影恢复的 α/β 幅值分别为 {m('恢复 α 幅值')} 和 {m('恢复 β 幅值')}，"
        f"应与设定的 {p('alpha_amplitude')}、{p('beta_amplitude')} 对照判断有限窗长和噪声造成的偏差。"
    )
    return {
        "analysis": analysis,
        "steps": [
            _step(
                "01-sampling",
                "确定采样网格",
                "离散信号样本数 N=duration×sample_rate，所有目标频率必须低于 Nyquist 频率。",
                [f"duration={p('duration')}", f"sample_rate={p('sample_rate')}"],
                "计算 N 并建立等间隔采样时刻；运行器另限制 N 在 32–50000。",
                [f"样本数={m('样本数')}", "可解析频带由采样率限定"],
                "样本数决定频率投影的分辨能力和本次运算规模。",
            ),
            _step(
                "02-synthesis",
                "合成节律与噪声",
                "x[n]=Aαsin(2πfαn/fs)+Aβsin(2πfβn/fs+0.4)+ε[n]，ε~N(0,σ²)。",
                [
                    f"fα={p('alpha_frequency')}，Aα={p('alpha_amplitude')}",
                    f"fβ={p('beta_frequency')}，Aβ={p('beta_amplitude')}",
                    f"σ={p('noise')}，seed={p('seed')}",
                ],
                "用固定随机种子逐样本叠加两路正弦和高斯白噪声。",
                ["确定性可复现的单通道合成 EEG", "时域预览与幅度谱输入"],
                "相同参数和 seed 会产生相同结果，便于算法回归而非模拟个体脑源。",
            ),
            _step(
                "03-summary",
                "计算时域幅度",
                "RMS=sqrt(mean(x²))；峰峰值=max(x)-min(x)。",
                ["全部合成样本"],
                "聚合信号能量尺度与极值跨度。",
                [f"RMS={m('RMS')}", f"峰峰值={m('峰峰值')}"],
                "RMS 同时包含 α、β 和噪声，不能直接解释成某一节律功率。",
            ),
            _step(
                "04-projection",
                "恢复指定频率幅值",
                "在目标频率上做正弦/余弦投影：A=2·sqrt(C²+S²)/N。",
                [f"α 频率={p('alpha_frequency')}", f"β 频率={p('beta_frequency')}"],
                "分别计算两频率的离散相关投影，不搜索未知频率。",
                [f"恢复 α 幅值={m('恢复 α 幅值')}", f"恢复 β 幅值={m('恢复 β 幅值')}"],
                "恢复值接近设定幅值表示此合成基线内部一致，不等于真实 EEG 解码准确。",
            ),
            _step(
                "05-boundary",
                "限定科学解释",
                "该模型只有两路确定性节律和独立高斯噪声。",
                ["无头体积传导、伪迹、非平稳性或跨通道结构"],
                "把结果限定为信号处理冒烟与参数敏感性预演。",
                ["可复现算法基线", "不得外推为真实脑源或临床 EEG"],
                "这些指标验证代码链路，不证明对真实受试者或患者有效。",
            ),
        ],
    }


def _microstate_markov(
    p: ParameterText, pv: ParameterNumber, m: MetricText, mv: MetricNumber
) -> dict[str, Any]:
    states = max(2.0, pv("state_count"))
    normalized_entropy = mv("占有熵") / math.log2(states)
    analysis = (
        f"序列访问了 {m('访问状态')}，转换率 {m('转换率')}、平均驻留 {m('平均驻留')}。"
        f"占有熵为 {m('占有熵')}，约为同等状态数最大熵的 {normalized_entropy:.1%}；"
        "它描述合成状态占有的均匀程度，而不是微状态拓扑质量。"
    )
    return {
        "analysis": analysis,
        "steps": [
            _step(
                "01-chain",
                "建立有限状态链",
                "每步以 P(stay)=self_transition 保持当前状态，否则在其他状态中均匀跳转。",
                [
                    f"state_count={p('state_count')}",
                    f"self_transition={p('self_transition')}",
                    f"seed={p('seed')}",
                ],
                "从状态 0 出发，用固定随机数流生成状态转移。",
                ["逐样本状态序列", "状态间转移计数矩阵"],
                "自保持概率越高，通常转换更少、连续驻留更长。",
            ),
            _step(
                "02-count",
                "累计占有与驻留",
                "占有率=count_i/steps；驻留长度为两次状态切换间的连续样本数。",
                [f"steps={p('steps')}", "生成的状态序列"],
                "累计各状态出现次数以及每段连续驻留长度。",
                [f"访问状态={m('访问状态')}", f"平均驻留={m('平均驻留')}"],
                "平均驻留是样本单位；没有采样率时不能直接换算成毫秒。",
            ),
            _step(
                "03-transition",
                "计算转换率",
                "转换率=发生切换的相邻对数/(steps-1)×100%。",
                ["相邻状态对", f"总步数={p('steps')}"],
                "统计真实发生的状态改变，排除最后一个无后继样本。",
                [f"转换率={m('转换率')}"],
                "该值是本次有限随机序列的实现量，不会精确等于 1-self_transition。",
            ),
            _step(
                "04-entropy",
                "计算占有熵",
                "H=-Σp_i·log2(p_i)，同等状态数的理论上限为 log2(K)。",
                ["各状态占有率", f"K={p('state_count')}"],
                "用实际被访问状态的占有概率计算 Shannon 熵。",
                [f"占有熵={m('占有熵')}"],
                f"归一化熵约 {normalized_entropy:.1%}；越高只表示占有更均匀。",
            ),
            _step(
                "05-boundary",
                "限定科学解释",
                "状态标签由模型预先给定，没有 EEG 拓扑聚类或微状态识别。",
                ["有限状态 Markov 假设", "合成真值标签"],
                "仅把统计量用于状态模型和可视化链路验收。",
                ["转移统计基线", "不得解释为真实脑微状态"],
                "真实微状态研究还需要头皮拓扑、聚类稳定性和独立数据验证。",
            ),
        ],
    }


def _closed_loop(
    p: ParameterText, _pv: ParameterNumber, m: MetricText, mv: MetricNumber
) -> dict[str, Any]:
    reached = mv("进入容差") >= 0.5
    reach_text = (
        f"在第 {m('首次进入容差步（0=未进入）')} 首次进入容差"
        if reached
        else "在给定步数内未进入目标容差"
    )
    analysis = (
        f"闭环终值绝对误差为 {m('终值绝对误差')}，{reach_text}；"
        f"平均刺激 {m('平均刺激')}，最大超调 {m('最大超调')}。"
        "这说明所选比例增益和一阶响应参数在该降阶方程中的收敛表现，不代表神经刺激疗效。"
    )
    return {
        "analysis": analysis,
        "steps": [
            _step(
                "01-objective",
                "定义目标与初态",
                "单向模型要求 target≥initial，并以目标误差 e_k=target-x_k 驱动控制。",
                [f"target={p('target')}", f"initial={p('initial')}", f"steps={p('steps')}"],
                "建立离散初态、目标线和 2% 尺度容差带。",
                ["初始目标误差", "固定仿真时域"],
                "该目标是无量纲状态，不对应具体生理量。",
            ),
            _step(
                "02-control",
                "计算受限比例控制",
                "u_k=min(max_stimulation,max(0,gain·(target-x_k)))。",
                [f"gain={p('gain')}", f"max_stimulation={p('max_stimulation')}"],
                "每一步按当前误差计算非负刺激并施加上限。",
                ["逐步刺激命令", f"平均刺激={m('平均刺激')}"],
                "平均刺激反映该控制器在模拟中的用量，不是设备剂量或安全阈值。",
            ),
            _step(
                "03-response",
                "更新一阶状态",
                "x_{k+1}=x_k+response·u_k-decay·max(0,x_k-initial)。",
                [f"response={p('response')}", f"decay={p('decay')}"],
                "叠加刺激响应和向初态回落的线性衰减。",
                ["状态轨迹", f"最大超调={m('最大超调')}"],
                "响应与衰减的平衡决定终态和是否发生超调。",
            ),
            _step(
                "04-convergence",
                "判定收敛",
                "首次满足 |target-x_k|≤max(0.02·max(target,1),10⁻⁶) 时记为进入容差。",
                ["完整状态轨迹", f"终值绝对误差={m('终值绝对误差')}"],
                "记录是否进入、首次步数和终值误差。",
                [
                    f"进入容差={m('进入容差')}",
                    f"首次进入步={m('首次进入容差步（0=未进入）')}",
                ],
                reach_text + "；单次进入不保证随后始终稳定在容差内。",
            ),
            _step(
                "05-boundary",
                "限定科学解释",
                "模型没有患者动力学、时延、噪声、设备约束或安全包络。",
                ["比例控制器", "一阶线性响应假设"],
                "仅用于闭环软件逻辑和参数方向性预演。",
                ["控制算法基线", "不得外推为刺激疗效或患者安全"],
                "进入容差只证明这组方程数值收敛。",
            ),
        ],
    }


def _interference(
    p: ParameterText,
    pv: ParameterNumber,
    m: MetricText,
    mv: MetricNumber,
    *,
    acoustic: bool,
) -> dict[str, Any]:
    carrier_word = "声压" if acoustic else "电场"
    frequency_unit = "MHz" if acoustic else "Hz"
    amplitude_1 = "pressure_1" if acoustic else "field_1"
    amplitude_2 = "pressure_2" if acoustic else "field_2"
    same_frequency = math.isclose(
        pv("frequency_1"), pv("frequency_2"), abs_tol=1e-12
    )
    regime = "同频相量合成" if same_frequency else "异频拍频包络"
    analysis = (
        f"两路{carrier_word}形成{regime}：拍频 {m('拍频')}、中心频率 {m('中心频率')}，"
        f"包络在 {m('最小包络')} 到 {m('最大包络')} 之间变化，调制度 {m('调制度')}。"
        f"首次峰值时刻 {m('包络峰值首次时刻')} 由频差与相位共同决定；"
        "这些量只描述单点标量叠加。"
    )
    return {
        "analysis": analysis,
        "steps": [
            _step(
                "01-components",
                f"定义两路{carrier_word}",
                "两路正弦由频率、幅值和相位差完全确定。",
                [
                    f"f1={p('frequency_1')}，f2={p('frequency_2')}",
                    f"A1={p(amplitude_1)}，A2={p(amplitude_2)}",
                    f"phase_offset={p('phase_offset')}",
                ],
                "把相位角转换为弧度，并区分同频与异频计算分支。",
                [f"计算模式={regime}", f"中心频率={m('中心频率')}"],
                f"中心频率是 (f1+f2)/2，单位保持为 {frequency_unit}。",
            ),
            _step(
                "02-envelope",
                "计算解析包络",
                "A(t)=sqrt(A1²+A2²+2A1A2cos(2πΔf·t+φ))。",
                [f"Δf 对应拍频={m('拍频')}", f"φ={p('phase_offset')}"],
                "在一个拍频周期内取样解析包络；同频时退化为固定相量合成幅值。",
                [f"最大包络={m('最大包络')}", f"最小包络={m('最小包络')}"],
                "异频理论极值为 A1+A2 与 |A1-A2|；同频极值相同且由相位决定。",
            ),
            _step(
                "03-modulation",
                "量化调制深度",
                "调制度=(Amax-Amin)/Amax×100%；Amax=0 时定义为 0。",
                [f"Amax={m('最大包络')}", f"Amin={m('最小包络')}"],
                "由包络极值计算相对起伏。",
                [f"调制度={m('调制度')}"],
                f"本次调制度为 {mv('调制度'):.6g}%，只反映两路标量幅值的相对关系。",
            ),
            _step(
                "04-phase",
                "定位首个包络峰",
                "异频时令 2πΔf·t+φ=2kπ，并将解折回一个拍频周期。",
                [f"频差={m('拍频')}", f"相位差={p('phase_offset')}"],
                "求最早非负峰值时刻；同频固定包络记为零时刻。",
                [f"首次峰值={m('包络峰值首次时刻')}"],
                "相位改变峰出现的位置，但异频时不改变理论最大/最小包络。",
            ),
            _step(
                "05-boundary",
                "限定科学解释",
                f"模型只有同一点的两路标量{carrier_word}，没有方向、传播、组织或阵列。",
                ["解析正弦叠加", "无空间场求解"],
                "把结果限定为干涉公式和单位链路预演。",
                ["单点包络基线", "不得外推为空间焦点、组织剂量或神经效应"],
                f"真实{carrier_word}场必须使用相应的矢量或波动传播模型。",
            ),
        ],
    }


def _interference_envelope(
    p: ParameterText, pv: ParameterNumber, m: MetricText, mv: MetricNumber
) -> dict[str, Any]:
    return _interference(p, pv, m, mv, acoustic=False)


def _acoustic_interference(
    p: ParameterText, pv: ParameterNumber, m: MetricText, mv: MetricNumber
) -> dict[str, Any]:
    return _interference(p, pv, m, mv, acoustic=True)


def _cap_states(
    p: ParameterText, pv: ParameterNumber, m: MetricText, mv: MetricNumber
) -> dict[str, Any]:
    max_entropy = math.log2(max(2.0, pv("state_count")))
    entropy_fraction = mv("占有熵") / max_entropy
    separation = mv("状态分离比")
    separation_text = "原型间差异大于平均类内噪声" if separation > 1 else "类内噪声不小于原型间差异"
    analysis = (
        f"合成 CAP 的转换率为 {m('转换率')}、平均驻留为 {m('平均驻留')}；"
        f"占有熵 {m('占有熵')} 约为理论上限的 {entropy_fraction:.1%}。"
        f"状态分离比 {m('状态分离比')} 表明{separation_text}，"
        "但状态标签是预设真值而非从真实 fMRI 聚类得到。"
    )
    return {
        "analysis": analysis,
        "steps": [
            _step(
                "01-prototypes",
                "构造 CAP 原型",
                "第 s 个原型在脑区 r 上取 cos(2π(r/regions+s/state_count))。",
                [f"regions={p('regions')}", f"state_count={p('state_count')}"],
                "生成相位错开的确定性空间原型。",
                ["state_count×regions 原型矩阵"],
                "原型只用于制造可控真值，不代表真实共激活图样。",
            ),
            _step(
                "02-frames",
                "生成带噪帧与状态序列",
                "frame=当前原型+N(0,noise²)，以 persistence 概率保持状态。",
                [
                    f"frames={p('frames')}",
                    f"persistence={p('persistence')}",
                    f"noise={p('noise')}，seed={p('seed')}",
                ],
                "逐帧生成空间活动，并在切换时随机选择另一状态。",
                ["带真值标签的合成帧", "驻留段与转换计数"],
                "持久性控制时间结构，noise 控制类内离散。",
            ),
            _step(
                "03-temporal",
                "统计时间组织",
                "转换率=切换数/(frames-1)；平均驻留为连续同状态帧数均值。",
                ["真值状态序列"],
                "累计状态占有、切换和驻留段。",
                [f"转换率={m('转换率')}", f"平均驻留={m('平均驻留')}"],
                "驻留单位是 frames；没有 TR 时不能解释为秒。",
            ),
            _step(
                "04-separation",
                "评估占有与分离",
                "占有熵 H=-Σp log2p；分离比=平均原型间欧氏距离/平均类内距离。",
                ["状态占有率", "原型与带噪帧的欧氏距离"],
                "分别计算状态使用均匀度和空间可分性代理。",
                [f"占有熵={m('占有熵')}", f"状态分离比={m('状态分离比')}"],
                f"分离比显示{separation_text}，但没有执行未知标签聚类。",
            ),
            _step(
                "05-boundary",
                "限定科学解释",
                "原型、状态数和真值标签均由模型直接提供。",
                ["合成余弦原型", "独立高斯噪声"],
                "仅用于 CAP 统计与图形链路的受控验收。",
                ["可控状态基线", "不得外推为真实 fMRI CAP 发现"],
                "真实分析需要预处理、聚类选择、稳定性和外部重复验证。",
            ),
        ],
    }


def _dynamic_connectivity(
    p: ParameterText, pv: ParameterNumber, m: MetricText, mv: MetricNumber
) -> dict[str, Any]:
    expected_windows = (
        int(pv("samples")) - int(pv("window"))
    ) // int(pv("step")) + 1
    analysis = (
        f"按 (samples-window)//step+1 得到 {expected_windows} 个窗口，实际返回 {m('窗口数')}。"
        f"Pearson r 从 {m('最小相关')} 到 {m('最大相关')}，平均 {m('平均相关')}，"
        f"跨窗标准差 {m('动态变异')}；这表明合成耦合随时间变化，但不证明真实网络重构。"
    )
    return {
        "analysis": analysis,
        "steps": [
            _step(
                "01-signals",
                "生成双 ROI 信号",
                "左信号由共同成分构成；右信号=c(t)·common+sqrt(1-c(t)²)·independent。",
                [
                    f"samples={p('samples')}",
                    f"base_coupling={p('base_coupling')}",
                    f"modulation={p('modulation')}",
                    f"noise={p('noise')}，seed={p('seed')}",
                ],
                "生成共同与独立振荡/噪声，并令 c(t)=clip(base+modulation·sin,0,0.95)。",
                ["两条合成 ROI 时序", "已知随时间变化的混合系数"],
                "相关变化来自预设混合，不是从真实生理机制产生。",
            ),
            _step(
                "02-windowing",
                "切分重叠窗口",
                "窗口数=(samples-window)//step+1。",
                [f"window={p('window')}", f"step={p('step')}"],
                "按固定窗长和步长遍历两条信号。",
                [f"窗口数={m('窗口数')}"],
                f"相邻窗口可能重叠，因此 {expected_windows} 个相关值不等于同数目的独立观测。",
            ),
            _step(
                "03-correlation",
                "计算滑窗 Pearson 相关",
                "r=Σ(x-x̄)(y-ȳ)/sqrt(Σ(x-x̄)²Σ(y-ȳ)²)，保留正负号。",
                ["每个窗口内的双 ROI 样本"],
                "逐窗口中心化并计算 Pearson r。",
                [f"最小相关={m('最小相关')}", f"最大相关={m('最大相关')}"],
                "极值反映有限窗和噪声共同作用，不能只看最大值选择结论。",
            ),
            _step(
                "04-summary",
                "汇总动态连接",
                "平均相关为窗口 r 的算术均值；动态变异为总体标准差。",
                ["全部窗口相关序列"],
                "计算均值、极值和 pstdev。",
                [f"平均相关={m('平均相关')}", f"动态变异={m('动态变异')}"],
                f"标准差 {mv('动态变异'):.6g} 描述本次窗口序列的起伏，不自动等同于脑状态切换。",
            ),
            _step(
                "05-boundary",
                "限定科学解释",
                "模型仅含两个合成 ROI，滑窗选择也会改变估计偏差和方差。",
                ["预设混合系数", "滑窗 Pearson 方法"],
                "将结果限定为连接分析参数预演。",
                ["动态相关基线", "不得外推为真实因果连接或疾病标志物"],
                "真实数据还需运动/混杂控制、统计推断和多尺度稳健性检查。",
            ),
        ],
    }


def _network_diffusion(
    p: ParameterText, pv: ParameterNumber, m: MetricText, mv: MetricNumber
) -> dict[str, Any]:
    retained = 100.0 * mv("最终总负荷") / max(pv("initial_burden"), 1e-12)
    analysis = (
        f"四节点链在 {p('steps')} 后保留总负荷 {m('最终总负荷')}，"
        f"相当于初始负荷的约 {retained:.1f}%。传播节点比例为 {m('传播节点比例')}，"
        f"空间离散度 {m('空间离散度')}、峰值位于节点 {m('峰值节点')}。"
        "清除降低总量，扩散重分布空间负荷，但该结果不是疾病进展预测。"
    )
    return {
        "analysis": analysis,
        "steps": [
            _step(
                "01-network",
                "建立四节点链",
                "初始负荷全部放在节点 1，边为 1–2–3–4。",
                [f"initial_burden={p('initial_burden')}"],
                "初始化 burden=[initial,0,0,0] 和固定邻接关系。",
                ["四节点初态", "三条无向扩散边"],
                "空间结构是教学用线链，不是个体连接组。",
            ),
            _step(
                "02-update",
                "迭代扩散与清除",
                "bᵢ′=max(0,bᵢ+d·Σⱼ(bⱼ-bᵢ)-c·bᵢ)。",
                [
                    f"diffusion={p('diffusion')}",
                    f"clearance={p('clearance')}",
                    f"steps={p('steps')}",
                ],
                "同步更新每个节点；扩散交换负荷，清除按节点当前量衰减。",
                ["四条节点负荷轨迹", f"最终总负荷={m('最终总负荷')}"],
                f"最终总量约为初值的 {retained:.1f}%；这由所设离散参数决定。",
            ),
            _step(
                "03-spread",
                "判定传播覆盖",
                "最终负荷达到初始负荷 1% 的节点计为已传播。",
                ["各节点终值", f"阈值=1%×{p('initial_burden')}"],
                "统计超过阈值的节点占四节点比例。",
                [f"传播节点比例={m('传播节点比例')}"],
                "该阈值是模型定义，不是病理阳性阈值。",
            ),
            _step(
                "04-spatial",
                "汇总空间分布",
                "离散度=sqrt(mean((bᵢ-mean(b))²))；峰值节点取最大终值索引。",
                ["四个最终节点负荷"],
                "计算终态空间标准差并定位最大节点。",
                [f"空间离散度={m('空间离散度')}", f"峰值节点={m('峰值节点')}"],
                "离散度越小表示在这四个节点上更均匀，不表示疾病更轻。",
            ),
            _step(
                "05-boundary",
                "限定科学解释",
                "模型没有真实结构连接、区域易感性、非线性生物标志物或纵向校准。",
                ["四节点线性网络", "固定扩散和清除率"],
                "仅用于传播方程、图表与参数方向性预演。",
                ["网络扩散基线", "不得外推为患者病程或临床结局"],
                "真实应用需个体连接组、参数辨识和外部纵向验证。",
            ),
        ],
    }


def _vep_signal(
    p: ParameterText, _pv: ParameterNumber, m: MetricText, mv: MetricNumber
) -> dict[str, Any]:
    snr = mv("估计 SNR")
    snr_text = "基频投影高于残差" if snr > 0 else "残差不低于基频投影"
    analysis = (
        f"合成 VEP 的 RMS 为 {m('RMS')}、峰峰值 {m('峰峰值')}。"
        f"基频和二次谐波幅值分别为 {m('基频幅值')}、{m('二次谐波幅值')}，"
        f"残差法估计 SNR 为 {m('估计 SNR')}，说明{snr_text}。"
        "它只检验已知频率投影，不代表真实诱发反应显著。"
    )
    return {
        "analysis": analysis,
        "steps": [
            _step(
                "01-sampling",
                "检查采样与谐波",
                "基频及启用的二次谐波都必须低于 fs/2。",
                [
                    f"frequency={p('frequency')}",
                    f"sample_rate={p('sample_rate')}",
                    f"duration={p('duration')}",
                ],
                "执行 Nyquist 检查并计算 N=sample_rate×duration。",
                ["合法采样网格", "有限长度单试次"],
                "通过 Nyquist 检查只避免混叠，不保证频率分辨率或统计功效。",
            ),
            _step(
                "02-synthesis",
                "合成基频、谐波和噪声",
                "x[n]=A·sin(2πfn/fs)+A·h·sin(4πfn/fs+0.3)+ε[n]。",
                [
                    f"A={p('signal_amplitude')}，h={p('harmonic_ratio')}",
                    f"noise={p('noise')}，seed={p('seed')}",
                ],
                "用固定种子生成高斯噪声并叠加确定性频率分量。",
                ["合成 VEP/SSVEP 时序", "幅度谱输入"],
                "相位和谐波结构是预设的，不来自视觉系统生理估计。",
            ),
            _step(
                "03-amplitudes",
                "投影恢复频率幅值",
                "对 f 和 2f 分别计算 2·sqrt(C²+S²)/N。",
                ["完整合成时序", f"f={p('frequency')}"],
                "在已知频率上做正弦/余弦投影。",
                [f"基频幅值={m('基频幅值')}", f"二次谐波幅值={m('二次谐波幅值')}"],
                "恢复值应与设定 A 和 A·h 对照；有限窗与噪声会产生偏差。",
            ),
            _step(
                "04-snr",
                "计算残差 SNR",
                "residual=sqrt(RMS²-(A_f²+A_2f²)/2)，SNR=20log10(A_f/residual)。",
                [f"RMS={m('RMS')}", f"基频={m('基频幅值')}，谐波={m('二次谐波幅值')}"],
                "从总均方量扣除两个已知正弦的能量后计算幅度比 dB。",
                [f"估计 SNR={m('估计 SNR')}"],
                f"本次结果表示{snr_text}；定义不同于频带功率 SNR。",
            ),
            _step(
                "05-boundary",
                "限定科学解释",
                "模型没有刺激器时序误差、脑电伪迹、跨导联拓扑或试次间变异。",
                ["单通道确定性诱发分量", "独立高斯噪声"],
                "只用于 VEP/SSVEP 算法的合成信号冒烟。",
                ["已知频率测试基线", "不得外推为真实受试者响应或解码性能"],
                "真实结论需要实测数据、盲法评估和跨试次/被试验证。",
            ),
        ],
    }


def _vep_decoder(
    p: ParameterText, _pv: ParameterNumber, m: MetricText, mv: MetricNumber
) -> dict[str, Any]:
    accuracy = mv("正确率")
    analysis = (
        f"24 个平衡试次覆盖 {m('类别覆盖数')}，每类 {m('每类试次数')}。"
        f"幅度平方最大规则取得 {m('正确率')}，平均第一/第二功率比 {m('平均功率边际')}，"
        f"按单试次窗长计算的理论 ITR 为 {m('理论 ITR')}。"
        f"{'合成类别在此基线上被完全或近乎完全区分' if accuracy >= 99.0 else '噪声使部分合成类别发生混淆'}，"
        "但这不是 CCA、FBCCA、TRCA 或组内算法复现。"
    )
    return {
        "analysis": analysis,
        "steps": [
            _step(
                "01-design",
                "建立平衡四类试次",
                "四个候选频率互异，target_frequency 只决定轮转后的首个参考类别。",
                [
                    f"target={p('target_frequency')}",
                    f"candidates={p('candidate_1')}, {p('candidate_2')}, {p('candidate_3')}, {p('candidate_4')}",
                ],
                "将 24 次试验按候选频率循环分配，各类获得相同试次数。",
                [f"总试次数={m('试次数')}", f"每类试次数={m('每类试次数')}"],
                "平衡设计避免只生成 target 类造成的伪准确率。",
            ),
            _step(
                "02-trials",
                "生成每类合成信号",
                "每试次为目标基频+0.35 倍二次谐波+高斯噪声。",
                [
                    f"sample_rate={p('sample_rate')}，duration={p('duration')}",
                    f"signal_amplitude={p('signal_amplitude')}，noise={p('noise')}，seed={p('seed')}",
                ],
                "用 seed+trial 生成可复现但不同的试次噪声。",
                ["24 条带真值类别的合成试次"],
                "信号模型与解码特征高度匹配，因此性能是理想化基线。",
            ),
            _step(
                "03-decode",
                "按候选频率功率判决",
                "score(f)=A(f)²，预测类别为最大 score；边际=top1/top2。",
                ["每条合成试次", "四个候选频率"],
                "在每个候选频率上做幅度投影并比较平方值。",
                [f"平均功率边际={m('平均功率边际')}", "四类混淆矩阵"],
                "边际越大表示该规则下首选频率相对第二名更明确。",
            ),
            _step(
                "04-performance",
                "汇总正确率与理论 ITR",
                "ITR=[log2N+Plog2P+(1-P)log2((1-P)/(N-1))]·60/duration。",
                [f"类别数={m('类别覆盖数')}", f"正确率={m('正确率')}", f"窗长={p('duration')}"],
                "由混淆对角线计算正确率，并代入 Wolpaw 型名义 ITR。",
                [f"正确率={m('正确率')}", f"理论 ITR={m('理论 ITR')}"],
                "该 ITR 未加入试次间隔、拒识和连续窗相关，不能视为真实在线吞吐。",
            ),
            _step(
                "05-boundary",
                "限定科学解释",
                "生成模型和判决特征共享完全已知的正弦结构。",
                ["平衡合成数据", "单频幅度平方规则"],
                "仅用于候选频率解码链路回归。",
                ["确定性解码基线", "不得外推为真实 EEG 或先进算法性能"],
                "真实比较需独立数据、嵌套验证和一致的时间成本定义。",
            ),
        ],
    }


def _online_bci(
    p: ParameterText, _pv: ParameterNumber, m: MetricText, mv: MetricNumber
) -> dict[str, Any]:
    correct_fraction = (
        mv("正确命令率") / mv("接受命令率")
        if mv("接受命令率") > 0
        else 0.0
    )
    analysis = (
        f"代数模型给出接受命令率 {m('接受命令率')}，其中正确命令率 {m('正确命令率')}"
        f"（接受命令中的正确比例约 {correct_fraction:.1%}）。有效 ITR 为 {m('有效 ITR')}，"
        f"按 {m('独立选择周期')} 的名义独立选择计算，端到端延迟 {m('端到端延迟')}。"
        "命令更新步长与独立选择周期被明确分开；"
        "不是连续 EEG 回放实测。"
    )
    return {
        "analysis": analysis,
        "steps": [
            _step(
                "01-decisions",
                "定义名义决策流",
                "每 step 秒更新一次候选输出；selection_interval 定义名义独立选择周期，accuracy 是接受后条件准确率。",
                [
                    f"classes={p('classes')}",
                    f"accuracy={p('accuracy')}",
                    f"window={p('window')}，step={p('step')}",
                    f"selection_interval={p('selection_interval')}",
                ],
                "建立 60/step 次每分钟的名义输出节奏。",
                [
                    f"接受后准确率={m('接受后准确率')}",
                    f"独立选择周期={m('独立选择周期')}",
                ],
                "step 控制输出刷新，selection_interval 控制 ITR 的独立选择时间；两者不能混用。",
            ),
            _step(
                "02-routing",
                "分配接受、拒识与丢包",
                "accepted=(1-rejection)(1-loss)，lost=(1-rejection)loss。",
                [f"rejection={p('rejection')}", f"packet_loss={p('packet_loss')}"],
                "先拒识低置信决策，再对剩余命令施加独立丢包比例。",
                ["接受/拒识/丢包三类互斥比例"],
                "该代数分配没有模拟突发丢包或随时间变化的置信度。",
            ),
            _step(
                "03-throughput",
                "计算命令吞吐",
                "接受命令率=60/step×accepted；正确命令率=接受命令率×accuracy。",
                ["名义输出节奏", "接受比例与条件准确率"],
                "把比例作用到每分钟候选输出数。",
                [f"接受命令率={m('接受命令率')}", f"正确命令率={m('正确命令率')}"],
                f"接受命令中约 {correct_fraction:.1%} 为正确命令，与输入 accuracy 应一致。",
            ),
            _step(
                "04-information-latency",
                "估算信息率与延迟",
                "有效 ITR=Wolpaw ITR(classes,accuracy,selection_interval)×accepted；延迟=window×1000+processing_latency。",
                [
                    f"processing_latency={p('processing_latency')}",
                    f"selection_interval={p('selection_interval')}",
                    "类别数、准确率和接受比例",
                ],
                "分别计算名义信息率和窗结束后的处理延迟。",
                [
                    f"独立选择周期={m('独立选择周期')}",
                    f"有效 ITR={m('有效 ITR')}",
                    f"端到端延迟={m('端到端延迟')}",
                ],
                "名义独立周期虽避免直接拿重叠 step 计算 ITR，仍需用真实任务事件验证独立性。",
            ),
            _step(
                "05-boundary",
                "限定科学解释",
                "模型没有 EEG、解码器、置信分布、网络抖动或设备执行。",
                ["代数比例参数", "无连续事件回放"],
                "仅用于在线链路预算与参数敏感性预演。",
                ["吞吐预算基线", "不得外推为真实在线 BCI 性能"],
                "真实系统必须用时间戳逐事件测量准确率、拒识、丢包和端到端延迟。",
            ),
        ],
    }


def _stimulus_frames(
    p: ParameterText, pv: ParameterNumber, m: MetricText, mv: MetricNumber
) -> dict[str, Any]:
    requested = pv("requested_frequency")
    actual = mv("实际频率")
    direction = (
        "等于"
        if math.isclose(actual, requested, rel_tol=1e-12, abs_tol=1e-12)
        else "高于"
        if actual > requested
        else "低于"
    )
    analysis = (
        f"请求 {p('requested_frequency')} 被量化为每半周期 {m('半周期帧数')}，"
        f"实际频率 {m('实际频率')}，{direction}请求值，误差 {m('频率误差')}。"
        f"全程计划 {m('计划周期')}，按掉帧比例折算为 {m('估计有效周期')}；"
        "该结果是帧计划而非显示器光学实测。"
    )
    return {
        "analysis": analysis,
        "steps": [
            _step(
                "01-quantize",
                "把频率量化为整数帧",
                "half_cycle_frames=max(1,round(refresh_rate/(2·requested_frequency)))。",
                [f"refresh_rate={p('refresh_rate')}", f"requested_frequency={p('requested_frequency')}"],
                "计算每个亮/灭半周期需要的整数帧数。",
                [f"半周期帧数={m('半周期帧数')}"],
                "显示器只能在帧边界改变状态，因此任意请求频率未必精确可实现。",
            ),
            _step(
                "02-frequency",
                "反算实际刺激频率",
                "f_actual=refresh_rate/(2·half_cycle_frames)。",
                [f"半周期帧数={m('半周期帧数')}"],
                "由整数帧周期反算可呈现频率并与请求值比较。",
                [f"实际频率={m('实际频率')}", f"频率误差={m('频率误差')}"],
                f"实际频率{direction}请求值；误差是计划量化误差，不含刷新抖动。",
            ),
            _step(
                "03-frame-trace",
                "生成亮灭帧序列",
                "实际序列每 half_cycle_frames 帧翻转一次，请求序列按连续时间理想方波采样。",
                [f"duration={p('duration')}", f"refresh_rate={p('refresh_rate')}"],
                "生成最多前 2 秒的请求/实际 0–1 时序用于对照。",
                ["请求亮灭轨迹", "整数帧实际轨迹"],
                "预览展示帧量化差异，不执行研究级视觉刺激。",
            ),
            _step(
                "04-cycles",
                "估算周期完成量",
                "计划周期=duration·f_actual；估计有效周期=计划周期·(1-dropped_frames)。",
                [f"duration={p('duration')}", f"dropped_frames={p('dropped_frames')}"],
                "按固定掉帧比例折减计划周期。",
                [f"计划周期={m('计划周期')}", f"估计有效周期={m('估计有效周期')}"],
                "比例折减不保留掉帧发生时刻，不能推断相位稳定性。",
            ),
            _step(
                "05-boundary",
                "限定科学解释",
                "Qt 帧计划没有光电二极管、显示延迟、刷新漂移或操作系统调度测量。",
                ["整数帧方波计划", "估计掉帧比例"],
                "仅用于选择理论可实现频率和生成验收目标。",
                ["帧时序规划", "不得外推为真实频相精度"],
                "研究刺激必须用帧时间戳和光电二极管实测验收。",
            ),
        ],
    }


def _shared_control(
    p: ParameterText, _pv: ParameterNumber, m: MetricText, mv: MetricNumber
) -> dict[str, Any]:
    completed = mv("完成率") >= 99.999
    analysis = (
        f"共享控制完成率 {m('完成率')}、任务进度 {m('任务进度')}，终点仍有 {m('最终误差')}。"
        f"平均有效步长为 {m('平均有效步长')}，{m('干预率')} 的已执行步骤发生负 BCI 钳制或丢包干预。"
        f"任务{'达到 0.05 m 容差' if completed else '未在最大步数内达到 0.05 m 容差'}；"
        "结果仅描述一维降阶收敛。"
    )
    return {
        "analysis": analysis,
        "steps": [
            _step(
                "01-task",
                "初始化一维目标任务",
                "状态只有剩余距离，达到 distance≤0.05 m 即完成。",
                [f"initial_distance={p('initial_distance')}", f"steps={p('steps')}", f"seed={p('seed')}"],
                "建立起始距离、最大步数和可复现随机流。",
                ["一维剩余距离轨迹", "固定完成容差"],
                "该任务没有二维障碍、动力学或碰撞约束。",
            ),
            _step(
                "02-commands",
                "生成自主与 BCI 命令",
                "autonomy=gain·distance；bci=gain·distance+N(0,bci_noise²)。",
                [f"autonomy_gain={p('autonomy_gain')}", f"bci_noise={p('bci_noise')}"],
                "负 BCI 命令先钳制为零并记为干预。",
                ["每步自主命令", "带噪且非负的 BCI 命令"],
                "BCI 噪声是距离单位高斯扰动，不是由 EEG 解码产生。",
            ),
            _step(
                "03-fusion",
                "融合并施加丢包",
                "command=w·autonomy+(1-w)·bci；以 command_loss 概率置零。",
                [f"autonomy_weight={p('autonomy_weight')}", f"command_loss={p('command_loss')}"],
                "线性融合两路命令，丢包时中止该步移动，并避免同一步重复计干预。",
                [f"干预率={m('干预率')}"],
                "干预率统计发生过至少一种修正的已执行步骤比例。",
            ),
            _step(
                "04-progress",
                "更新距离与完成判定",
                "move=min(distance,max(0,command))；progress=(initial-final)/initial。",
                ["逐步融合命令", f"最大步数={p('steps')}"],
                "累计有效移动并在进入 0.05 m 容差后提前停止。",
                [
                    f"最终误差={m('最终误差')}",
                    f"平均有效步长={m('平均有效步长')}",
                    f"完成率={m('完成率')}，任务进度={m('任务进度')}",
                ],
                f"本次任务{'完成' if completed else '未完成'}；完成率是单次 0/100% 指标。",
            ),
            _step(
                "05-boundary",
                "限定科学解释",
                "模型不含真实解码、二维规划、网络时延、设备动力学或安全控制器。",
                ["一维单调目标", "线性权重与独立随机丢包"],
                "仅用于共享控制软件逻辑和指标定义预演。",
                ["一维收敛基线", "不得外推为机器人、车辆或患者安全性能"],
                "真实系统需硬件在环、碰撞场景和端到端故障注入验收。",
            ),
        ],
    }


def _array_focus(
    p: ParameterText, _pv: ParameterNumber, m: MetricText, mv: MetricNumber
) -> dict[str, Any]:
    f_number = mv("f-number")
    analysis = (
        f"均匀介质近似得到波长 {m('波长')}、f-number {m('f-number')}，"
        f"由 0.886·λ·F# 估算 -6 dB 束宽为 {m('近似 -6 dB 束宽')}。"
        f"边缘阵元需补偿 {m('边缘延迟')}，{p('elements')} 的理想相干增益为 {m('理想相干增益')}。"
        f"F#={f_number:.6g} 只刻画几何聚焦比例，不含颅骨和传播损耗。"
    )
    return {
        "analysis": analysis,
        "steps": [
            _step(
                "01-wavelength",
                "计算介质波长",
                "λ=c/f，并将 m 转换为 mm。",
                [f"frequency={p('frequency')}", f"sound_speed={p('sound_speed')}"],
                "把 MHz 转为 Hz 后计算均匀介质波长。",
                [f"波长={m('波长')}"],
                "单一声速假设忽略颅骨和组织间声速差异。",
            ),
            _step(
                "02-geometry",
                "计算聚焦几何",
                "F#=focus_depth/aperture；近似束宽=0.886·λ·F#。",
                [f"aperture={p('aperture')}", f"focus_depth={p('focus_depth')}"],
                "由孔径和焦深求 f-number，再用高斯/衍射近似估算横向束宽。",
                [f"f-number={m('f-number')}", f"近似 -6 dB 束宽={m('近似 -6 dB 束宽')}"],
                "较小 F# 在此公式中给出较窄束宽，但不包含阵元指向性或旁瓣。",
            ),
            _step(
                "03-delay",
                "求边缘聚焦延迟",
                "Δt=(sqrt(depth²+(aperture/2)²)-depth)/(c/1000)，结果为 μs。",
                ["中心与孔径边缘到焦点的几何路程"],
                "计算边缘相对中心的额外传播路程并换算时间。",
                [f"边缘延迟={m('边缘延迟')}"],
                "这是连续几何延迟；真实阵列还受离散通道和相位量化限制。",
            ),
            _step(
                "04-gain-profile",
                "估算相干增益与横向剖面",
                "理想增益=20log10(elements)；剖面用 exp(-4ln2(x/beamwidth)²) 归一化。",
                [f"elements={p('elements')}", f"束宽={m('近似 -6 dB 束宽')}"],
                "计算理想同相叠加增益和 ±2 倍束宽的解析预览。",
                [f"理想相干增益={m('理想相干增益')}", "归一化横向焦点曲线"],
                "理想增益没有扣除吸收、失配、相位误差和阵元效率。",
            ),
            _step(
                "05-boundary",
                "限定科学解释",
                "模型是均匀介质解析近似，无颅骨、非线性、吸收、旁瓣和热/空化计算。",
                ["单声速", "理想孔径和同相阵元"],
                "仅用于阵列几何与单位链路的初步预演。",
                ["解析聚焦基线", "不得外推为患者级焦点、剂量或安全结论"],
                "个体经颅结果必须使用声场求解、材料参数和水听器/模体验证。",
            ),
        ],
    }


BUILDERS: dict[str, Builder] = {
    "synthetic_eeg": _synthetic_eeg,
    "microstate_markov": _microstate_markov,
    "closed_loop": _closed_loop,
    "interference_envelope": _interference_envelope,
    "cap_states": _cap_states,
    "dynamic_connectivity": _dynamic_connectivity,
    "network_diffusion": _network_diffusion,
    "vep_signal": _vep_signal,
    "vep_decoder": _vep_decoder,
    "online_bci": _online_bci,
    "stimulus_frames": _stimulus_frames,
    "shared_control": _shared_control,
    "array_focus": _array_focus,
    "acoustic_interference": _acoustic_interference,
}


def _parameter_maps(project: dict[str, Any]) -> tuple[dict[str, str], dict[str, float]]:
    if not isinstance(project, dict) or not isinstance(project.get("parameters"), list):
        raise ValueError("项目参数结构无效")
    text_values: dict[str, str] = {}
    number_values: dict[str, float] = {}
    for parameter in project["parameters"]:
        if not isinstance(parameter, dict):
            raise ValueError("项目参数结构无效")
        name = parameter.get("name")
        value = parameter.get("value")
        unit = parameter.get("unit")
        if (
            not isinstance(name, str)
            or not name
            or name in text_values
            or not isinstance(value, str)
            or not isinstance(unit, str)
        ):
            raise ValueError("项目参数名、值或单位无效")
        text_values[name] = f"{value} {unit}".strip()
        try:
            number = float(value)
        except ValueError:
            continue
        if math.isfinite(number):
            number_values[name] = number
    return text_values, number_values


def _metric_maps(result: dict[str, Any]) -> tuple[dict[str, str], dict[str, float]]:
    if not isinstance(result, dict) or not isinstance(result.get("metrics"), list):
        raise ValueError("运行结果指标结构无效")
    text_values: dict[str, str] = {}
    number_values: dict[str, float] = {}
    for metric in result["metrics"]:
        value = metric.get("value") if isinstance(metric, dict) else None
        if (
            not isinstance(metric, dict)
            or not isinstance(metric.get("name"), str)
            or not metric["name"]
            or metric["name"] in text_values
            or not isinstance(metric.get("unit"), str)
            or isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(float(value))
        ):
            raise ValueError("运行结果指标名、值或单位无效")
        name = metric["name"]
        number = float(value)
        text_values[name] = f"{number:.6g} {metric['unit']}".strip()
        number_values[name] = number
    return text_values, number_values


def _lookup_text(values: dict[str, str], name: str, category: str) -> str:
    try:
        value = values[name]
    except KeyError as error:
        raise ValueError(f"解释运行缺少{category}：{name}") from error
    if not value:
        raise ValueError(f"解释运行的{category}为空：{name}")
    return value


def _lookup_number(values: dict[str, float], name: str, category: str) -> float:
    try:
        return values[name]
    except KeyError as error:
        raise ValueError(f"解释运行缺少数值{category}：{name}") from error


def _validate_interpretation(payload: dict[str, Any], runner_name: str) -> None:
    if set(payload) != {"analysis", "steps"}:
        raise RuntimeError(f"{runner_name} 解释结构字段无效")
    if not isinstance(payload["analysis"], str) or not payload["analysis"].strip():
        raise RuntimeError(f"{runner_name} 总体分析为空")
    steps = payload["steps"]
    if not isinstance(steps, list) or not 4 <= len(steps) <= 6:
        raise RuntimeError(f"{runner_name} 必须包含 4–6 个解释步骤")
    identifiers: set[str] = set()
    for step in steps:
        if not isinstance(step, dict) or set(step) != STEP_FIELDS:
            raise RuntimeError(f"{runner_name} 步骤字段无效")
        for field in ("id", "title", "principle", "operation", "analysis"):
            if not isinstance(step[field], str) or not step[field].strip():
                raise RuntimeError(f"{runner_name} 步骤 {field} 为空")
        if step["id"] in identifiers:
            raise RuntimeError(f"{runner_name} 步骤 id 重复")
        identifiers.add(step["id"])
        for field in ("inputs", "outputs"):
            values = step[field]
            if (
                not isinstance(values, list)
                or not values
                or not all(isinstance(value, str) and value.strip() for value in values)
            ):
                raise RuntimeError(f"{runner_name} 步骤 {field} 无效")


def interpret_run(
    project: dict[str, Any], result: dict[str, Any], runner_name: str
) -> dict[str, Any]:
    """Explain one completed built-in run without changing the project or result."""
    try:
        builder = BUILDERS[runner_name]
    except KeyError as error:
        raise ValueError(f"未知内置运行器：{runner_name}") from error
    parameter_texts, parameter_numbers = _parameter_maps(project)
    metric_texts, metric_numbers = _metric_maps(result)
    payload = builder(
        lambda name: _lookup_text(parameter_texts, name, "参数"),
        lambda name: _lookup_number(parameter_numbers, name, "参数"),
        lambda name: _lookup_text(metric_texts, name, "指标"),
        lambda name: _lookup_number(metric_numbers, name, "指标"),
    )
    _validate_interpretation(payload, runner_name)
    return payload


def _validate_registry() -> None:
    if frozenset(BUILDERS) != EXPECTED_RUNNERS:
        missing = sorted(EXPECTED_RUNNERS - frozenset(BUILDERS))
        extra = sorted(frozenset(BUILDERS) - EXPECTED_RUNNERS)
        raise RuntimeError(f"运行解释器覆盖不完整；缺少={missing}；多余={extra}")

    def sample_text(name: str) -> str:
        return f"<{name}>"

    def sample_number(_name: str) -> float:
        return 4.0

    for name, builder in BUILDERS.items():
        _validate_interpretation(
            builder(sample_text, sample_number, sample_text, sample_number), name
        )


_validate_registry()
