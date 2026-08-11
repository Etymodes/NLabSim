from __future__ import annotations

from collections import Counter
import hashlib
import json
import math
import random
from collections.abc import Callable
from statistics import fmean, pstdev
from typing import Any

from . import __version__
from .catalog import project_metadata
from .experiment_workflows import validate_workflow_steps
from .plots import bar_plot, heatmap_plot, line_plot, network_plot, validate_plots
from .run_interpretation import interpret_run


SimulationResult = dict[str, Any]


def _parameters(project: dict[str, Any]) -> dict[str, dict[str, str]]:
    result: dict[str, dict[str, str]] = {}
    for parameter in project.get("parameters", []):
        name = parameter.get("name")
        if not isinstance(name, str) or not name or name in result:
            raise ValueError("仿真参数名缺失或重复")
        result[name] = parameter
    return result


def _number(
    project: dict[str, Any],
    name: str,
    unit: str,
    *,
    minimum: float | None = None,
    maximum: float | None = None,
    integer: bool = False,
) -> float | int:
    parameter = _parameters(project).get(name)
    if parameter is None:
        raise ValueError(f"缺少参数：{name}")
    if parameter.get("unit") != unit:
        raise ValueError(f"参数 {name} 的单位必须为 {unit}")
    try:
        value = float(parameter.get("value", ""))
    except (TypeError, ValueError) as error:
        raise ValueError(f"参数 {name} 必须是数字") from error
    if not math.isfinite(value):
        raise ValueError(f"参数 {name} 必须是有限数字")
    if minimum is not None and value < minimum:
        raise ValueError(f"参数 {name} 不能小于 {minimum:g} {unit}")
    if maximum is not None and value > maximum:
        raise ValueError(f"参数 {name} 不能大于 {maximum:g} {unit}")
    if integer:
        rounded = round(value)
        if not math.isclose(value, rounded, abs_tol=1e-9):
            raise ValueError(f"参数 {name} 必须是整数")
        return int(rounded)
    return value


def _metric(name: str, value: float | int, unit: str) -> dict[str, Any]:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"仿真指标 {name} 不是有限数字")
    return {"name": name, "value": number, "unit": unit}


def _amplitude(samples: list[float], frequency: float, sample_rate: float) -> float:
    count = len(samples)
    cosine = sum(
        value * math.cos(2.0 * math.pi * frequency * index / sample_rate)
        for index, value in enumerate(samples)
    )
    sine = sum(
        value * math.sin(2.0 * math.pi * frequency * index / sample_rate)
        for index, value in enumerate(samples)
    )
    return 2.0 * math.hypot(cosine, sine) / count


def _line_points(values: list[float], x_step: float = 1.0) -> list[list[float]]:
    if not values:
        return []
    if len(values) <= 512:
        indices: list[int] | range = range(len(values))
    else:
        indices = [0]
        bin_count = 255
        for bin_index in range(bin_count):
            start = bin_index * len(values) // bin_count
            stop = (bin_index + 1) * len(values) // bin_count
            window = values[start:stop]
            minimum = start + min(range(len(window)), key=window.__getitem__)
            maximum = start + max(range(len(window)), key=window.__getitem__)
            indices.extend(sorted({minimum, maximum}))
        indices.append(len(values) - 1)
        indices = sorted(set(indices))
    return [[index * x_step, values[index]] for index in indices]


def _state_trace_points(states: list[int]) -> tuple[list[list[float]], bool]:
    """Return an exact step trace when small, otherwise a declared modal-bin summary."""

    if not states:
        return [], False
    segments: list[tuple[int, int, int]] = []
    start = 0
    for index in range(1, len(states) + 1):
        if index == len(states) or states[index] != states[start]:
            segments.append((start, index, states[start]))
            start = index
    compressed = len(segments) > 255
    if compressed:
        bins: list[tuple[int, int, int]] = []
        for bin_index in range(256):
            left = bin_index * len(states) // 256
            right = (bin_index + 1) * len(states) // 256
            if left == right:
                continue
            counts = Counter(states[left:right])
            mode = min(counts, key=lambda state: (-counts[state], state))
            bins.append((left, right, mode))
        segments = []
        for left, right, state in bins:
            if segments and segments[-1][2] == state:
                previous = segments[-1]
                segments[-1] = (previous[0], right, state)
            else:
                segments.append((left, right, state))
    points: list[list[float]] = [[float(segments[0][0]), float(segments[0][2])]]
    for index, (_left, right, state) in enumerate(segments):
        points.append([float(right), float(state)])
        if index + 1 < len(segments):
            points.append([float(right), float(segments[index + 1][2])])
    return points[:512], compressed


def _amplitude_projection_points(
    samples: list[float], sample_rate: float, upper_frequency: float
) -> list[list[float]]:
    nyquist_limit = sample_rate / 2.0 * 0.98
    upper = min(max(1.0, upper_frequency), nyquist_limit)
    bins = 64
    return [
        [frequency, _amplitude(samples, frequency, sample_rate)]
        for frequency in (upper * (index + 1) / bins for index in range(bins))
    ]


def _pearson(left: list[float], right: list[float]) -> float:
    left_mean = fmean(left)
    right_mean = fmean(right)
    numerator = sum((x - left_mean) * (y - right_mean) for x, y in zip(left, right, strict=True))
    left_energy = sum((x - left_mean) ** 2 for x in left)
    right_energy = sum((y - right_mean) ** 2 for y in right)
    denominator = math.sqrt(left_energy * right_energy)
    return numerator / denominator if denominator else 0.0


def _itr(classes: int, accuracy: float, seconds: float) -> float:
    if classes < 2 or seconds <= 0 or accuracy <= 1.0 / classes:
        return 0.0
    if accuracy >= 1.0:
        bits = math.log2(classes)
    else:
        bits = (
            math.log2(classes)
            + accuracy * math.log2(accuracy)
            + (1.0 - accuracy) * math.log2((1.0 - accuracy) / (classes - 1))
        )
    return max(0.0, bits * 60.0 / seconds)


def _synthetic_eeg(project: dict[str, Any]) -> SimulationResult:
    duration = _number(project, "duration", "s", minimum=0.5, maximum=30)
    sample_rate = _number(project, "sample_rate", "Hz", minimum=50, maximum=2000)
    alpha_frequency = _number(project, "alpha_frequency", "Hz", minimum=1, maximum=80)
    alpha_amplitude = _number(project, "alpha_amplitude", "μV", minimum=0, maximum=500)
    beta_frequency = _number(project, "beta_frequency", "Hz", minimum=1, maximum=100)
    beta_amplitude = _number(project, "beta_amplitude", "μV", minimum=0, maximum=500)
    noise = _number(project, "noise", "μV", minimum=0, maximum=500)
    seed = _number(project, "seed", "整数", minimum=0, maximum=2**31 - 1, integer=True)
    if alpha_frequency >= sample_rate / 2.0 or beta_frequency >= sample_rate / 2.0:
        raise ValueError("α/β 频率必须低于 Nyquist 频率")
    if math.isclose(alpha_frequency, beta_frequency, abs_tol=1e-12):
        raise ValueError("α/β 频率必须不同，才能分别报告恢复幅值")
    count = int(duration * sample_rate)
    if count < 32 or count > 50_000:
        raise ValueError("合成 EEG 样本数必须在 32 到 50000 之间")
    generator = random.Random(seed)
    samples = [
        alpha_amplitude * math.sin(2.0 * math.pi * alpha_frequency * index / sample_rate)
        + beta_amplitude * math.sin(2.0 * math.pi * beta_frequency * index / sample_rate + 0.4)
        + generator.gauss(0.0, noise)
        for index in range(count)
    ]
    rms = math.sqrt(fmean(value * value for value in samples))
    return {
        "title": "合成 EEG 降阶仿真",
        "status": "PASS",
        "notes": "确定性节律+高斯噪声模型；仅用于算法冒烟和参数预演。",
        "metrics": [
            _metric("样本数", count, "samples"),
            _metric("RMS", rms, "μV"),
            _metric("峰峰值", max(samples) - min(samples), "μV"),
            _metric("恢复 α 幅值", _amplitude(samples, alpha_frequency, sample_rate), "μV"),
            _metric("恢复 β 幅值", _amplitude(samples, beta_frequency, sample_rate), "μV"),
        ],
        "plots": [
            line_plot(
                "合成 EEG 波形",
                "时间",
                "电位",
                "μV",
                [{"name": "EEG", "points": _line_points(samples, 1.0 / sample_rate)}],
                f"时域信号由 {alpha_frequency:g} Hz α 分量、{beta_frequency:g} Hz β 分量与高斯噪声叠加。RMS={rms:.4g} μV；波形只能验证合成与采样逻辑，不能代表真实导联或脑源活动。",
            ),
            line_plot(
                "合成 EEG 离散频率幅值投影",
                "频率",
                "幅值",
                "μV",
                [
                    {
                        "name": "单通道幅值投影",
                        "points": _amplitude_projection_points(
                            samples,
                            sample_rate,
                            max(alpha_frequency, beta_frequency) * 2.0,
                        ),
                    }
                ],
                "幅度谱用正弦/余弦投影估计离散频率分量，预期在设定 α/β 频率附近出现峰值；它不是 Welch 功率谱密度，也没有体积传导解释。",
            ),
        ],
    }


def _microstate_markov(project: dict[str, Any]) -> SimulationResult:
    state_count = _number(project, "state_count", "个", minimum=2, maximum=12, integer=True)
    steps = _number(project, "steps", "samples", minimum=20, maximum=100_000, integer=True)
    self_transition = _number(project, "self_transition", "比例", minimum=0, maximum=0.999)
    seed = _number(project, "seed", "整数", minimum=0, maximum=2**31 - 1, integer=True)
    generator = random.Random(seed)
    state = 0
    counts = [0] * state_count
    transition_counts = [[0] * state_count for _ in range(state_count)]
    state_sequence: list[int] = []
    transitions = 0
    dwell_lengths: list[int] = []
    dwell = 0
    for index in range(steps):
        state_sequence.append(state)
        counts[state] += 1
        dwell += 1
        if index < steps - 1 and generator.random() > self_transition:
            choices = [candidate for candidate in range(state_count) if candidate != state]
            previous = state
            state = choices[generator.randrange(len(choices))]
            transition_counts[previous][state] += 1
            transitions += 1
            dwell_lengths.append(dwell)
            dwell = 0
    dwell_lengths.append(dwell)
    probabilities = [count / steps for count in counts if count]
    entropy = -sum(probability * math.log2(probability) for probability in probabilities)
    state_points, state_points_compressed = _state_trace_points(state_sequence)
    state_display_note = (
        "状态切换过密，图中每个时间箱显示该箱的众数状态；占有率和转移指标仍由完整序列计算。"
        if state_points_compressed
        else "阶梯点完整保留本次生成序列的每个连续驻留段。"
    )
    return {
        "title": "EEG 微状态转移预演",
        "status": "PASS",
        "notes": "有限状态 Markov 降阶模型；不生成或识别真实微状态拓扑。",
        "metrics": [
            _metric("转换率", 100.0 * transitions / max(steps - 1, 1), "%"),
            _metric("平均驻留", fmean(dwell_lengths), "samples"),
            _metric("占有熵", entropy, "bits"),
            _metric("访问状态", len(probabilities), "个"),
        ],
        "plots": [
            line_plot(
                "生成状态序列（阶梯轨迹）",
                "样本索引",
                "状态索引（A=0，B=1，…）",
                "",
                [{"name": "生成状态", "points": state_points}],
                f"{state_display_note} 状态索引只是无序类别编码，纵向距离没有定量含义；该轨迹来自抽象 Markov 链，不是从 EEG 头皮拓扑拟合的微状态。",
            ),
            bar_plot(
                "微状态占有率",
                "微状态",
                "占有率",
                "%",
                [chr(65 + index) for index in range(state_count)],
                [{"name": "占有率", "values": [100.0 * count / steps for count in counts]}],
                f"占有率之和为 100%；熵为 {entropy:.4g} bits。有限样本下各状态并不必然等占有，该图只描述生成的 Markov 状态序列。",
            ),
            heatmap_plot(
                "微状态转移计数",
                "到达状态",
                "起始状态",
                "转移次数",
                "次",
                [chr(65 + index) for index in range(state_count)],
                [chr(65 + index) for index in range(state_count)],
                transition_counts,
                "非对角元素记录状态切换次数；对角线为零是因为自保持未作为显式转移计数。真实 EEG 微状态还需要拓扑聚类与标签对齐。",
                scale="sequential",
            ),
        ],
    }


def _closed_loop(project: dict[str, Any]) -> SimulationResult:
    target = _number(project, "target", "a.u.", minimum=0, maximum=100)
    state = _number(project, "initial", "a.u.", minimum=0, maximum=100)
    initial = state
    if target < initial:
        raise ValueError("单向闭环模型要求 target 不低于 initial")
    gain = _number(project, "gain", "比例", minimum=0, maximum=10)
    response = _number(project, "response", "比例/step", minimum=0, maximum=1)
    decay = _number(project, "decay", "比例/step", minimum=0, maximum=1)
    maximum = _number(project, "max_stimulation", "a.u.", minimum=0.001, maximum=100)
    steps = _number(project, "steps", "steps", minimum=2, maximum=10_000, integer=True)
    stimulation: list[float] = []
    states = [state]
    settling_step = 0
    peak = state
    tolerance = max(0.02 * max(target, 1.0), 1e-6)
    for index in range(steps):
        command = min(maximum, max(0.0, gain * (target - state)))
        stimulation.append(command)
        state += response * command - decay * max(0.0, state - initial)
        states.append(state)
        peak = max(peak, state)
        if settling_step == 0 and abs(target - state) <= tolerance:
            settling_step = index + 1
    return {
        "title": "神经反馈闭环降阶仿真",
        "status": "PASS",
        "notes": "一阶响应与比例控制器；不用于推断刺激疗效或患者安全性。",
        "metrics": [
            _metric("终值绝对误差", abs(target - state), "a.u."),
            _metric("平均刺激", fmean(stimulation), "a.u."),
            _metric("进入容差", 1.0 if settling_step else 0.0, "0/1"),
            _metric("首次进入容差步（0=未进入）", settling_step, "steps"),
            _metric("最大超调", max(0.0, peak - target), "a.u."),
        ],
        "plots": [
            line_plot(
                "闭环状态与刺激轨迹",
                "步",
                "归一化量",
                "a.u.",
                [
                    {"name": "状态", "points": _line_points(states)},
                    {"name": "刺激", "points": _line_points(stimulation)},
                    {
                        "name": "目标",
                        "points": [[0.0, target], [float(steps), target]],
                    },
                ],
                f"比例控制器根据误差生成非负刺激，状态按一阶响应与衰减更新。终值误差={abs(target - state):.4g} a.u.；是否收敛只反映该降阶参数组合。",
            )
        ],
    }


def _interference(project: dict[str, Any], *, acoustic: bool) -> SimulationResult:
    frequency_unit = "MHz" if acoustic else "Hz"
    amplitude_unit = "MPa" if acoustic else "V/m"
    first_name = "pressure_1" if acoustic else "field_1"
    second_name = "pressure_2" if acoustic else "field_2"
    first_frequency = _number(project, "frequency_1", frequency_unit, minimum=0.001, maximum=100_000)
    second_frequency = _number(project, "frequency_2", frequency_unit, minimum=0.001, maximum=100_000)
    first = _number(project, first_name, amplitude_unit, minimum=0, maximum=10_000)
    second = _number(project, second_name, amplitude_unit, minimum=0, maximum=10_000)
    phase_degrees = _number(project, "phase_offset", "degree", minimum=-360, maximum=360)
    phase_radians = math.radians(phase_degrees)
    frequency_scale = 1_000_000.0 if acoustic else 1.0
    frequency_delta_hz = (second_frequency - first_frequency) * frequency_scale
    if math.isclose(frequency_delta_hz, 0.0, abs_tol=1e-12):
        resultant = math.sqrt(
            max(0.0, first * first + second * second + 2.0 * first * second * math.cos(phase_radians))
        )
        envelope_maximum = resultant
        envelope_minimum = resultant
        first_peak_seconds = 0.0
    else:
        envelope_maximum = first + second
        envelope_minimum = abs(first - second)
        beat_period = 1.0 / abs(frequency_delta_hz)
        first_peak_seconds = (-phase_radians / (2.0 * math.pi * frequency_delta_hz)) % beat_period
    modulation = (
        (envelope_maximum - envelope_minimum) / envelope_maximum if envelope_maximum else 0.0
    )
    if math.isclose(frequency_delta_hz, 0.0, abs_tol=1e-12):
        display_duration = 1.0 / (first_frequency * frequency_scale)
    else:
        display_duration = 1.0 / abs(frequency_delta_hz)
    time_scale = 1_000_000.0 if acoustic else 1000.0
    envelope_points = []
    for index in range(256):
        time_seconds = display_duration * index / 255.0
        envelope = math.sqrt(
            max(
                0.0,
                first * first
                + second * second
                + 2.0
                * first
                * second
                * math.cos(2.0 * math.pi * frequency_delta_hz * time_seconds + phase_radians),
            )
        )
        envelope_points.append([time_seconds * time_scale, envelope])
    return {
        "title": "声时域干涉包络预演" if acoustic else "电时域干涉包络预演",
        "status": "PASS",
        "notes": "两路标量正弦的解析包络；异频相位平移包络，同频相位决定合成幅值；不替代矢量/空间场模型。",
        "metrics": [
            _metric("拍频", abs(first_frequency - second_frequency), frequency_unit),
            _metric("中心频率", (first_frequency + second_frequency) / 2.0, frequency_unit),
            _metric("最大包络", envelope_maximum, amplitude_unit),
            _metric("最小包络", envelope_minimum, amplitude_unit),
            _metric("调制度", 100.0 * modulation, "%"),
            _metric("包络峰值首次时刻", first_peak_seconds * (1_000_000.0 if acoustic else 1000.0), "μs" if acoustic else "ms"),
        ],
        "plots": [
            line_plot(
                "声压包络" if acoustic else "电场包络",
                "时间 (μs)" if acoustic else "时间 (ms)",
                "包络幅值",
                amplitude_unit,
                [{"name": "解析包络", "points": envelope_points}],
                f"包络来自两路标量正弦解析叠加，拍频为 {abs(first_frequency - second_frequency):.4g} {frequency_unit}，调制度为 {100.0 * modulation:.4g}%。未包含矢量方向、空间传播或组织响应。",
            )
        ],
    }


def _interference_envelope(project: dict[str, Any]) -> SimulationResult:
    return _interference(project, acoustic=False)


def _acoustic_interference(project: dict[str, Any]) -> SimulationResult:
    return _interference(project, acoustic=True)


def _cap_states(project: dict[str, Any]) -> SimulationResult:
    frames = _number(project, "frames", "frames", minimum=40, maximum=50_000, integer=True)
    regions = _number(project, "regions", "个", minimum=3, maximum=64, integer=True)
    state_count = _number(project, "state_count", "个", minimum=2, maximum=10, integer=True)
    persistence = _number(project, "persistence", "比例", minimum=0, maximum=0.999)
    noise = _number(project, "noise", "a.u.", minimum=0.001, maximum=10)
    seed = _number(project, "seed", "整数", minimum=0, maximum=2**31 - 1, integer=True)
    generator = random.Random(seed)
    prototypes = [
        [math.cos(2.0 * math.pi * (region / regions + state / state_count)) for region in range(regions)]
        for state in range(state_count)
    ]
    state = 0
    counts = [0] * state_count
    transitions = 0
    dwell_lengths: list[int] = []
    dwell = 0
    within_distances: list[float] = []
    for index in range(frames):
        counts[state] += 1
        dwell += 1
        frame = [value + generator.gauss(0.0, noise) for value in prototypes[state]]
        within_distances.append(math.sqrt(sum((x - y) ** 2 for x, y in zip(frame, prototypes[state], strict=True))))
        if index < frames - 1 and generator.random() > persistence:
            next_state = generator.randrange(state_count - 1)
            if next_state >= state:
                next_state += 1
            state = next_state
            transitions += 1
            dwell_lengths.append(dwell)
            dwell = 0
    dwell_lengths.append(dwell)
    occupancies = [count / frames for count in counts if count]
    entropy = -sum(value * math.log2(value) for value in occupancies)
    between = []
    for first in range(state_count):
        for second in range(first + 1, state_count):
            between.append(math.sqrt(sum((x - y) ** 2 for x, y in zip(prototypes[first], prototypes[second], strict=True))))
    separation = fmean(between) / max(fmean(within_distances), 1e-12)
    return {
        "title": "合成 CAP 状态预演",
        "status": "PASS",
        "notes": "使用已知合成状态评估占有与转换；没有把真值状态冒充为真实 fMRI 聚类结果。",
        "metrics": [
            _metric("占有熵", entropy, "bits"),
            _metric("转换率", 100.0 * transitions / max(frames - 1, 1), "%"),
            _metric("平均驻留", fmean(dwell_lengths), "frames"),
            _metric("状态分离比", separation, "ratio"),
        ],
        "plots": [
            heatmap_plot(
                "合成 CAP 状态原型",
                "脑区",
                "状态",
                "标准化活动",
                "a.u.",
                [f"R{index + 1}" for index in range(regions)],
                [f"S{index + 1}" for index in range(state_count)],
                prototypes,
                "热图展示预先设定的合成 CAP 原型，而非从数据聚类得到的模式；状态分离比只能用于核对噪声与真值原型的可分程度。",
                scale="diverging",
            ),
            bar_plot(
                "CAP 状态占有率",
                "状态",
                "占有率",
                "%",
                [f"S{index + 1}" for index in range(state_count)],
                [{"name": "占有率", "values": [100.0 * count / frames for count in counts]}],
                f"状态占有率由生成标签直接计数，占有熵={entropy:.4g} bits。真实 CAP 分析必须报告聚类稳定性、帧选择与外部复现。",
            ),
        ],
    }


def _dynamic_connectivity(project: dict[str, Any]) -> SimulationResult:
    samples = _number(project, "samples", "samples", minimum=100, maximum=50_000, integer=True)
    window = _number(project, "window", "samples", minimum=20, maximum=samples, integer=True)
    step = _number(project, "step", "samples", minimum=1, maximum=window, integer=True)
    base = _number(project, "base_coupling", "比例", minimum=0, maximum=0.95)
    modulation = _number(project, "modulation", "比例", minimum=0, maximum=0.95)
    noise = _number(project, "noise", "a.u.", minimum=0.001, maximum=10)
    seed = _number(project, "seed", "整数", minimum=0, maximum=2**31 - 1, integer=True)
    window_count = (samples - window) // step + 1
    if window_count * window > 2_000_000:
        raise ValueError("滑窗工作量过大；请增大 step 或减小 samples/window")
    generator = random.Random(seed)
    left: list[float] = []
    right: list[float] = []
    for index in range(samples):
        common = math.sin(2.0 * math.pi * index / 47.0) + generator.gauss(0.0, noise)
        independent = math.sin(2.0 * math.pi * index / 31.0 + 0.7) + generator.gauss(0.0, noise)
        coupling = min(0.95, max(0.0, base + modulation * math.sin(2.0 * math.pi * index / samples)))
        left.append(common)
        right.append(coupling * common + math.sqrt(1.0 - coupling * coupling) * independent)
    correlations = [
        _pearson(left[start : start + window], right[start : start + window])
        for start in range(0, samples - window + 1, step)
    ]
    return {
        "title": "动态功能连接滑窗预演",
        "status": "PASS",
        "notes": "双 ROI 合成耦合模型；保留滑窗 Pearson 相关的正负号。",
        "metrics": [
            _metric("窗口数", len(correlations), "windows"),
            _metric("平均相关", fmean(correlations), "r"),
            _metric("最小相关", min(correlations), "r"),
            _metric("最大相关", max(correlations), "r"),
            _metric("动态变异", pstdev(correlations), "SD"),
        ],
        "plots": [
            line_plot(
                "滑窗功能连接",
                "窗口",
                "Pearson 相关",
                "r",
                [{"name": "ROI1–ROI2", "points": _line_points(correlations)}],
                f"每个点是长度 {window} samples 的滑窗 Pearson r；均值={fmean(correlations):.4g}，SD={pstdev(correlations):.4g}。窗口重叠会造成相邻点相关，不能当作独立样本。",
            )
        ],
    }


def _network_diffusion(project: dict[str, Any]) -> SimulationResult:
    diffusion = _number(project, "diffusion", "比例/step", minimum=0, maximum=0.24)
    clearance = _number(project, "clearance", "比例/step", minimum=0, maximum=0.5)
    steps = _number(project, "steps", "steps", minimum=1, maximum=100_000, integer=True)
    initial = _number(project, "initial_burden", "a.u.", minimum=0.001, maximum=10_000)
    burden = [initial, 0.0, 0.0, 0.0]
    histories = [[value] for value in burden]
    neighbors = ((1,), (0, 2), (1, 3), (2,))
    for _ in range(steps):
        updated = []
        for index, adjacent in enumerate(neighbors):
            exchange = sum(burden[other] - burden[index] for other in adjacent)
            updated.append(max(0.0, burden[index] + diffusion * exchange - clearance * burden[index]))
        burden = updated
        for history, value in zip(histories, burden, strict=True):
            history.append(value)
    total = sum(burden)
    spread = sum(value >= 0.01 * initial for value in burden) / len(burden)
    mean = total / len(burden)
    dispersion = math.sqrt(fmean((value - mean) ** 2 for value in burden))
    return {
        "title": "网络疾病传播降阶预演",
        "status": "PASS",
        "notes": "四节点线性扩散—清除模型；不预测真实疾病进展或临床结局。",
        "metrics": [
            _metric("最终总负荷", total, "a.u."),
            _metric("空间离散度", dispersion, "a.u."),
            _metric("传播节点比例", 100.0 * spread, "%"),
            _metric("峰值节点", burden.index(max(burden)) + 1, "index"),
        ],
        "plots": [
            line_plot(
                "四节点负荷轨迹",
                "步",
                "负荷",
                "a.u.",
                [
                    {"name": f"节点 {index + 1}", "points": _line_points(history)}
                    for index, history in enumerate(histories)
                ],
                f"负荷按网络拉普拉斯式扩散并逐步清除；最终总负荷={total:.4g} a.u.。轨迹说明模型动力学，不是疾病时间尺度或个体预后。",
            ),
            network_plot(
                "最终传播网络",
                "最终节点负荷",
                "扩散耦合",
                "比例/step",
                [
                    {"id": str(index + 1), "label": f"节点 {index + 1}：{value:.4g}"}
                    for index, value in enumerate(burden)
                ],
                [
                    {"source": "1", "target": "2", "weight": diffusion},
                    {"source": "2", "target": "3", "weight": diffusion},
                    {"source": "3", "target": "4", "weight": diffusion},
                ],
                "节点标签显示最终负荷，边宽表示统一扩散系数。四节点链只用于验证传播与清除关系，不能映射为真实解剖连接组。",
            ),
        ],
    }


def _vep_samples(project: dict[str, Any]) -> tuple[list[float], float, float]:
    frequency = _number(project, "frequency", "Hz", minimum=1, maximum=80)
    harmonic_ratio = _number(project, "harmonic_ratio", "比例", minimum=0, maximum=2)
    sample_rate = _number(project, "sample_rate", "Hz", minimum=50, maximum=2000)
    duration = _number(project, "duration", "s", minimum=0.5, maximum=30)
    amplitude = _number(project, "signal_amplitude", "μV", minimum=0.001, maximum=500)
    noise = _number(project, "noise", "μV", minimum=0, maximum=500)
    seed = _number(project, "seed", "整数", minimum=0, maximum=2**31 - 1, integer=True)
    if frequency >= sample_rate / 2.0:
        raise ValueError("VEP 基频必须低于 Nyquist 频率")
    if harmonic_ratio > 0 and 2.0 * frequency >= sample_rate / 2.0:
        raise ValueError("VEP 二次谐波必须低于 Nyquist 频率")
    count = int(sample_rate * duration)
    generator = random.Random(seed)
    samples = [
        amplitude * math.sin(2.0 * math.pi * frequency * index / sample_rate)
        + amplitude * harmonic_ratio * math.sin(4.0 * math.pi * frequency * index / sample_rate + 0.3)
        + generator.gauss(0.0, noise)
        for index in range(count)
    ]
    return samples, frequency, sample_rate


def _vep_signal(project: dict[str, Any]) -> SimulationResult:
    samples, frequency, sample_rate = _vep_samples(project)
    fundamental = _amplitude(samples, frequency, sample_rate)
    harmonic = _amplitude(samples, 2.0 * frequency, sample_rate)
    residual = math.sqrt(max(0.0, fmean(value * value for value in samples) - (fundamental**2 + harmonic**2) / 2.0))
    snr = 20.0 * math.log10(max(fundamental, 1e-12) / max(residual, 1e-12))
    return {
        "title": "VEP / SSVEP 合成信号预演",
        "status": "PASS",
        "notes": "基频+二次谐波+高斯噪声；只作为解码器测试信号。",
        "metrics": [
            _metric("RMS", math.sqrt(fmean(value * value for value in samples)), "μV"),
            _metric("峰峰值", max(samples) - min(samples), "μV"),
            _metric("基频幅值", fundamental, "μV"),
            _metric("二次谐波幅值", harmonic, "μV"),
            _metric("估计 SNR", snr, "dB"),
        ],
        "plots": [
            line_plot(
                "合成 VEP / SSVEP 波形",
                "时间 (s)",
                "电位",
                "μV",
                [{"name": "VEP", "points": _line_points(samples, 1.0 / sample_rate)}],
                f"波形含 {frequency:g} Hz 基频、固定比例二次谐波和高斯噪声；估计 SNR={snr:.4g} dB。它不含真实相位抖动、非平稳性或多通道空间结构。",
            ),
            line_plot(
                "VEP / SSVEP 幅度谱",
                "频率 (Hz)",
                "幅值",
                "μV",
                [
                    {
                        "name": "单通道幅度谱",
                        "points": _amplitude_projection_points(
                            samples, sample_rate, frequency * 3.0
                        ),
                    }
                ],
                "幅度谱应在刺激基频和二次谐波附近形成峰值；该投影谱用于合成信号质控，不等同于研究级 PSD 或统计显著性检验。",
            ),
        ],
    }


def _vep_decoder(project: dict[str, Any]) -> SimulationResult:
    target = _number(project, "target_frequency", "Hz", minimum=1, maximum=80)
    candidates = [
        _number(project, f"candidate_{index}", "Hz", minimum=1, maximum=80)
        for index in range(1, 5)
    ]
    if len(set(candidates)) != len(candidates):
        raise ValueError("候选频率必须互不重复")
    if target not in candidates:
        raise ValueError("目标频率必须包含在候选频率中")
    sample_rate = _number(project, "sample_rate", "Hz", minimum=50, maximum=2000)
    duration = _number(project, "duration", "s", minimum=0.5, maximum=30)
    amplitude = _number(project, "signal_amplitude", "μV", minimum=0.001, maximum=500)
    noise = _number(project, "noise", "μV", minimum=0, maximum=500)
    seed = _number(project, "seed", "整数", minimum=0, maximum=2**31 - 1, integer=True)
    if any(candidate >= sample_rate / 2.0 for candidate in candidates):
        raise ValueError("候选频率必须低于 Nyquist 频率")
    if any(2.0 * candidate >= sample_rate / 2.0 for candidate in candidates):
        raise ValueError("候选频率的二次谐波必须低于 Nyquist 频率")
    trials = 24
    count = int(sample_rate * duration)
    if trials * count * len(candidates) > 2_000_000:
        raise ValueError("解码工作量过大；请降低采样率或缩短 duration")
    correct = 0
    margins: list[float] = []
    confusion = [[0] * len(candidates) for _ in candidates]
    candidate_indices = {candidate: index for index, candidate in enumerate(candidates)}
    balanced_targets = candidates[candidates.index(target) :] + candidates[: candidates.index(target)]
    for trial in range(trials):
        trial_target = balanced_targets[trial % len(balanced_targets)]
        generator = random.Random(seed + trial)
        samples = [
            amplitude * math.sin(2.0 * math.pi * trial_target * index / sample_rate)
            + 0.35 * amplitude * math.sin(4.0 * math.pi * trial_target * index / sample_rate + 0.2)
            + generator.gauss(0.0, noise)
            for index in range(count)
        ]
        powers = sorted(((_amplitude(samples, candidate, sample_rate) ** 2, candidate) for candidate in candidates), reverse=True)
        predicted = powers[0][1]
        correct += int(predicted == trial_target)
        confusion[candidate_indices[trial_target]][candidate_indices[predicted]] += 1
        margins.append(powers[0][0] / max(powers[1][0], 1e-12))
    accuracy = correct / trials
    return {
        "title": "SSVEP 候选频率解码基线",
        "status": "PASS",
        "notes": "四个候选频率各 6 次的确定性平衡基线；target_frequency 只指定首个参考类别。不是 CCA/FBCCA/TRCA 或组内算法复现。",
        "metrics": [
            _metric("试次数", trials, "trials"),
            _metric("类别覆盖数", len(candidates), "classes"),
            _metric("每类试次数", trials / len(candidates), "trials/class"),
            _metric("正确率", 100.0 * accuracy, "%"),
            _metric("平均功率边际", fmean(margins), "ratio"),
            _metric("理论 ITR", _itr(len(candidates), accuracy, duration), "bits/min"),
        ],
        "plots": [
            heatmap_plot(
                "SSVEP 平衡试次混淆矩阵",
                "预测频率",
                "真实频率",
                "试次数",
                "trials",
                [f"{frequency:g} Hz" for frequency in candidates],
                [f"{frequency:g} Hz" for frequency in candidates],
                confusion,
                f"四个频率各含 {trials // len(candidates)} 个平衡试次，整体正确率={100.0 * accuracy:.4g}%。混淆矩阵验证单频投影基线，不代表 CCA/FBCCA/TRCA 的性能。",
                scale="sequential",
            )
        ],
    }


def _online_bci(project: dict[str, Any]) -> SimulationResult:
    classes = _number(project, "classes", "个", minimum=2, maximum=1000, integer=True)
    accuracy = _number(project, "accuracy", "比例", minimum=0, maximum=1)
    rejection = _number(project, "rejection", "比例", minimum=0, maximum=0.99)
    window = _number(project, "window", "s", minimum=0.05, maximum=60)
    step = _number(project, "step", "s", minimum=0.01, maximum=window)
    selection_interval = _number(
        project,
        "selection_interval",
        "s",
        minimum=step,
        maximum=3600,
    )
    latency = _number(project, "processing_latency", "ms", minimum=0, maximum=60_000)
    loss = _number(project, "packet_loss", "比例", minimum=0, maximum=0.99)
    accepted = (1.0 - rejection) * (1.0 - loss)
    rejected = rejection
    lost = (1.0 - rejection) * loss
    commands = 60.0 / step * accepted
    return {
        "title": "伪在线 BCI 吞吐预演",
        "status": "PASS",
        "notes": "代数吞吐估计；没有连续 EEG 解码或回放，真实在线系统仍需端到端实测。",
        "metrics": [
            _metric("接受后准确率", 100.0 * accuracy, "%"),
            _metric("接受命令率", commands, "commands/min"),
            _metric("正确命令率", commands * accuracy, "commands/min"),
            _metric(
                "有效 ITR",
                _itr(classes, accuracy, selection_interval) * accepted,
                "bits/min",
            ),
            _metric("独立选择周期", selection_interval, "s"),
            _metric("端到端延迟", window * 1000.0 + latency, "ms"),
        ],
        "plots": [
            bar_plot(
                "伪在线命令去向",
                "命令状态",
                "比例",
                "%",
                ["接受", "拒识", "丢包"],
                [
                    {
                        "name": "命令比例",
                        "values": [100.0 * accepted, 100.0 * rejected, 100.0 * lost],
                    }
                ],
                f"接受、拒识和丢包为互斥去向，总和为 100%；有效接受比例={100.0 * accepted:.4g}%。命令输出率按 {step:.4g} s 更新步长计算，ITR 则按 {selection_interval:.4g} s 独立选择周期估计；两者均未由连续 EEG 事件验证。",
            )
        ],
    }


def _stimulus_frames(project: dict[str, Any]) -> SimulationResult:
    refresh = _number(project, "refresh_rate", "Hz", minimum=24, maximum=1000)
    requested = _number(project, "requested_frequency", "Hz", minimum=0.5, maximum=refresh / 2.0)
    duration = _number(project, "duration", "s", minimum=1, maximum=3600)
    dropped = _number(project, "dropped_frames", "比例", minimum=0, maximum=0.5)
    half_cycle_frames = max(1, round(refresh / (2.0 * requested)))
    actual = refresh / (2.0 * half_cycle_frames)
    cycles = duration * actual
    preview_frames = max(2, min(int(refresh * min(duration, 2.0)), 2000))
    requested_trace = [
        1.0 if int((frame / refresh) * requested * 2.0) % 2 == 0 else 0.0
        for frame in range(preview_frames)
    ]
    actual_trace = [
        1.0 if (frame // half_cycle_frames) % 2 == 0 else 0.0
        for frame in range(preview_frames)
    ]
    return {
        "title": "视觉刺激帧时序规划",
        "status": "PASS",
        "notes": "离散帧可实现性计算；Qt 窗口不是研究级刺激呈现器，实际频相需光电二极管验收。",
        "metrics": [
            _metric("半周期帧数", half_cycle_frames, "frames"),
            _metric("实际频率", actual, "Hz"),
            _metric("频率误差", 100.0 * abs(actual - requested) / requested, "%"),
            _metric("计划周期", cycles, "cycles"),
            _metric("估计有效周期", cycles * (1.0 - dropped), "cycles"),
        ],
        "plots": [
            line_plot(
                "请求频率与帧量化时序",
                "时间 (s)",
                "亮度状态",
                "0/1",
                [
                    {
                        "name": "请求时序",
                        "points": _line_points(requested_trace, 1.0 / refresh),
                    },
                    {
                        "name": "实际帧时序",
                        "points": _line_points(actual_trace, 1.0 / refresh),
                    },
                ],
                f"实际闪烁频率由整数半周期帧数 {half_cycle_frames} 决定，为 {actual:.6g} Hz。曲线用于显示量化误差，真正显示时序仍须光电二极管测量。",
            )
        ],
    }


def _shared_control(project: dict[str, Any]) -> SimulationResult:
    distance = _number(project, "initial_distance", "m", minimum=0.1, maximum=10_000)
    autonomy_weight = _number(project, "autonomy_weight", "比例", minimum=0, maximum=1)
    bci_noise = _number(project, "bci_noise", "m/step", minimum=0, maximum=100)
    autonomy_gain = _number(project, "autonomy_gain", "比例/step", minimum=0.001, maximum=1)
    command_loss = _number(project, "command_loss", "比例", minimum=0, maximum=0.99)
    steps = _number(project, "steps", "steps", minimum=1, maximum=100_000, integer=True)
    seed = _number(project, "seed", "整数", minimum=0, maximum=2**31 - 1, integer=True)
    initial = distance
    generator = random.Random(seed)
    path = 0.0
    distances = [distance]
    interventions = 0
    executed = 0
    for _ in range(steps):
        if distance <= 0.05:
            break
        executed += 1
        autonomy = autonomy_gain * distance
        bci = autonomy_gain * distance + generator.gauss(0.0, bci_noise)
        intervened = False
        if bci < 0:
            bci = 0.0
            intervened = True
        command = autonomy_weight * autonomy + (1.0 - autonomy_weight) * bci
        if generator.random() < command_loss:
            command = 0.0
            intervened = True
        interventions += int(intervened)
        move = min(distance, max(0.0, command))
        distance -= move
        path += move
        distances.append(distance)
    return {
        "title": "AI 共享控制降阶仿真",
        "status": "PASS",
        "notes": "一维目标收敛与命令丢失模型；不含网络时延/抖动，也不声称复现 HMCL、PPO、SAC 或真实设备安全性。",
        "metrics": [
            _metric("最终误差", distance, "m"),
            _metric("平均有效步长", path / max(executed, 1), "m/step"),
            _metric("干预率", 100.0 * interventions / max(executed, 1), "%"),
            _metric("完成率", 100.0 if distance <= 0.05 else 0.0, "%"),
            _metric("任务进度", 100.0 * (initial - distance) / initial, "%"),
        ],
        "plots": [
            line_plot(
                "共享控制目标误差",
                "步",
                "剩余距离",
                "m",
                [{"name": "目标误差", "points": _line_points(distances)}],
                f"一维剩余距离随共享控制命令单调更新，最终误差={distance:.4g} m、干预率={100.0 * interventions / max(executed, 1):.4g}%。该轨迹没有二维绕障与动力学含义。",
            )
        ],
    }


def _array_focus(project: dict[str, Any]) -> SimulationResult:
    frequency = _number(project, "frequency", "MHz", minimum=0.01, maximum=100)
    sound_speed = _number(project, "sound_speed", "m/s", minimum=100, maximum=10_000)
    aperture = _number(project, "aperture", "mm", minimum=0.1, maximum=10_000)
    depth = _number(project, "focus_depth", "mm", minimum=0.1, maximum=10_000)
    elements = _number(project, "elements", "个", minimum=2, maximum=4096, integer=True)
    wavelength = sound_speed / (frequency * 1_000_000.0) * 1000.0
    f_number = depth / aperture
    beamwidth = 0.886 * wavelength * f_number
    edge_path = math.hypot(depth, aperture / 2.0)
    delay_us = (edge_path - depth) / (sound_speed / 1000.0)
    lateral_profile = []
    for index in range(257):
        lateral = -2.0 * beamwidth + 4.0 * beamwidth * index / 256.0
        normalized_amplitude = math.exp(-4.0 * math.log(2.0) * (lateral / beamwidth) ** 2)
        lateral_profile.append([lateral, normalized_amplitude])
    return {
        "title": "均匀介质线阵聚焦预演",
        "status": "PASS",
        "notes": "解析近似不含颅骨、吸收、阵元指向性和非线性；患者级结果必须使用外部声场模型。",
        "metrics": [
            _metric("波长", wavelength, "mm"),
            _metric("f-number", f_number, "ratio"),
            _metric("近似 -6 dB 束宽", beamwidth, "mm"),
            _metric("边缘延迟", delay_us, "μs"),
            _metric("理想相干增益", 20.0 * math.log10(elements), "dB"),
        ],
        "plots": [
            line_plot(
                "均匀介质焦点横向剖面",
                "横向位置 (mm)",
                "归一化声压幅值",
                "ratio",
                [{"name": "解析近似", "points": lateral_profile}],
                f"横向剖面按高斯近似构造，使 -6 dB 束宽对应 {beamwidth:.4g} mm。它只反映均匀介质孔径近似，不含颅骨、吸收、旁瓣或阵元指向性。",
            )
        ],
    }


RUNNERS: dict[str, Callable[[dict[str, Any]], SimulationResult]] = {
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


def run_project(project: dict[str, Any]) -> SimulationResult:
    metadata = project_metadata(project.get("id", ""))
    runner_name = metadata.get("runner", "")
    runner = RUNNERS.get(runner_name)
    if metadata.get("run_mode") != "builtin" or runner is None:
        raise ValueError("该项目没有内置运行器；请使用注明的外部引擎或等待适配器")
    result = runner(project)
    metrics = result.get("metrics")
    if not isinstance(metrics, list) or not metrics:
        raise ValueError("内置运行器没有返回指标")
    for metric in metrics:
        if (
            not isinstance(metric, dict)
            or not isinstance(metric.get("name"), str)
            or not isinstance(metric.get("unit"), str)
            or isinstance(metric.get("value"), bool)
            or not isinstance(metric.get("value"), (int, float))
            or not math.isfinite(float(metric["value"]))
        ):
            raise ValueError("内置运行器返回了无效指标")
    plots = validate_plots(result.get("plots", []))
    if not plots:
        raise ValueError("内置运行器没有返回结果图")
    result["plots"] = plots
    interpretation = interpret_run(project, result, runner_name)
    result["analysis"] = interpretation["analysis"]
    result["steps"] = validate_workflow_steps(interpretation["steps"])
    parameter_payload = [
        {key: parameter[key] for key in ("name", "value", "unit")}
        for parameter in sorted(project["parameters"], key=lambda item: item["name"])
    ]
    parameter_bytes = json.dumps(
        parameter_payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    result["provenance"] = {
        "runner": runner_name,
        "engine": str(project["engine"]),
        "app_version": __version__,
        "parameter_sha256": hashlib.sha256(parameter_bytes).hexdigest(),
    }
    return result
