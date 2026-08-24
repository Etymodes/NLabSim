from __future__ import annotations

import argparse
import csv
import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .eeg_player_payload import (
    MAX_POINTS,
    MAX_WAVEFORM_CHANNELS,
    validate_playback_payload,
)

Progress = Callable[[str, str], None]

_DIRECTIONS = {0: "上 / Up", 1: "下 / Down", 2: "右 / Right", 3: "左 / Left"}
_CONDITIONS = {0: "出声言语 / Pronounced", 1: "内言语 / Inner Speech", 2: "视觉想象 / Visualized"}


def _progress(callback: Progress | None, stage: str, detail: str) -> None:
    if callback is not None:
        callback(stage, detail)


def _candidate_events_path(source_path: Path) -> Path | None:
    suffix = "_eeg-epo.fif"
    if source_path.name.endswith(suffix):
        return source_path.with_name(source_path.name[: -len(suffix)] + "_events.dat")
    return None


def _csv_event_rows(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames:
            raise ValueError("事件 CSV 缺少表头")
        return [dict(row) for row in reader]


def _pickle_event_rows(path: Path) -> list[dict[str, Any]]:
    try:
        import pandas as pd
    except ImportError as error:
        raise RuntimeError("读取旧版 pickle events.dat 需要 pandas") from error
    value = pd.read_pickle(path)
    if isinstance(value, pd.DataFrame):
        return value.to_dict(orient="records")
    shape = getattr(value, "shape", None)
    if not isinstance(shape, tuple) or len(shape) != 2 or shape[1] != 4:
        raise ValueError("旧版 events.dat pickle 必须是 pandas DataFrame 或 N×4 NumPy 数组")
    return [
        {
            "Time": row[0],
            "Code": row[1],
            "condition": row[2],
            "block": row[3],
        }
        for row in value.tolist()
    ]


def _event_rows(path: Path) -> list[dict[str, Any]]:
    errors: list[str] = []
    for loader in (_csv_event_rows, _pickle_event_rows):
        try:
            rows = loader(path)
            if rows:
                return rows
        except Exception as error:  # format probe: try CSV, then the legacy pandas/NumPy pickle
            errors.append(str(error))
    raise ValueError("events.dat 既不是可读 CSV，也不是可读 pandas/NumPy pickle：" + "；".join(errors))


def _event_value(row: dict[str, Any], *names: str) -> Any:
    normalized = {str(key).strip().lower(): value for key, value in row.items()}
    for name in names:
        if name.lower() in normalized:
            return normalized[name.lower()]
    return None


def _optional_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not number.is_integer():
        return None
    return int(number)


def _load_trial_labels(
    source_path: Path,
    epoch_index: int,
    n_epochs: int,
) -> tuple[dict[str, str | int], list[str]]:
    warnings: list[str] = []
    result: dict[str, str | int] = {
        "event_code": -1,
        "event_label": "未标注试次",
        "condition": "",
        "direction": "",
        "session": "",
        "events_path": "",
    }
    events_path = _candidate_events_path(source_path)
    if events_path is None or not events_path.is_file():
        warnings.append("未找到同目录 events.dat；只能使用 FIF 内事件代码，无法保证条件标签完整。")
        return result, warnings
    try:
        rows = _event_rows(events_path)
    except ValueError as error:
        warnings.append(str(error))
        return result, warnings
    if len(rows) != n_epochs:
        warnings.append(
            f"events.dat 有 {len(rows)} 行而 FIF 有 {n_epochs} 个 epoch；为避免错配，未绑定外部标签。"
        )
        return result, warnings
    row = rows[epoch_index]
    code = _optional_int(_event_value(row, "Code", "class", "direction"))
    condition = _optional_int(_event_value(row, "condition", "cond"))
    session = _optional_int(_event_value(row, "block", "session"))
    direction_label = _DIRECTIONS.get(code, "")
    condition_label = _CONDITIONS.get(condition, "")
    labels = [item for item in (condition_label, direction_label) if item]
    result.update(
        {
            "event_code": code if code is not None else -1,
            "event_label": " · ".join(labels) or "外部事件标签无法识别",
            "condition": condition_label,
            "direction": direction_label,
            "session": str(session) if session is not None else "",
            "events_path": str(events_path.resolve()),
        }
    )
    return result, warnings


def _positions_available(info: Any, picks: list[int], np: Any) -> bool:
    positioned = 0
    for pick in picks:
        location = np.asarray(info["chs"][pick]["loc"][:3], dtype=float)
        if np.all(np.isfinite(location)) and float(np.linalg.norm(location)) > 1e-6:
            positioned += 1
    return positioned >= min(4, len(picks))


def _attach_biosemi_template_if_needed(epochs: Any, picks: list[int], mne: Any, np: Any) -> str:
    if _positions_available(epochs.info, picks, np):
        return "文件内电极坐标"
    montage = mne.channels.make_standard_montage("biosemi128")
    eeg_names = {epochs.ch_names[index] for index in picks}
    if eeg_names and eeg_names <= set(montage.ch_names):
        epochs.set_montage(montage, on_missing="ignore", verbose="ERROR")
        return "MNE biosemi128 标准模板（非个体数字化坐标）"
    return "缺少电极坐标"


def _scalp_zone(x: float | None, y: float | None) -> str:
    if x is None or y is None:
        return "位置未知"
    side = "左" if x < -0.12 else "右" if x > 0.12 else "中线"
    if y >= 0.45:
        return f"{side}额侧头皮"
    if y <= -0.48:
        return f"{side}枕侧头皮"
    if abs(x) >= 0.62:
        return f"{side}颞侧头皮"
    if y <= -0.12:
        return f"{side}顶侧头皮"
    return f"{side}中央头皮"


def _channel_positions(info: Any, picks: list[int], np: Any) -> list[tuple[float | None, float | None]]:
    raw_positions: list[tuple[float | None, float | None]] = []
    radii: list[float] = []
    for pick in picks:
        location = np.asarray(info["chs"][pick]["loc"][:3], dtype=float)
        if not np.all(np.isfinite(location)) or float(np.linalg.norm(location)) <= 1e-6:
            raw_positions.append((None, None))
            continue
        x = float(location[0])
        y = float(location[1])
        raw_positions.append((x, y))
        radii.append(float(np.hypot(x, y)))
    radius = max(radii, default=0.0)
    if radius <= 0:
        return raw_positions
    return [
        (None, None) if x is None or y is None else (0.92 * x / radius, 0.92 * y / radius)
        for x, y in raw_positions
    ]


def _representative_indices(
    positions: list[tuple[float | None, float | None]],
    bads: list[bool],
    count: int = MAX_WAVEFORM_CHANNELS,
) -> list[int]:
    candidates = [index for index, position in enumerate(positions) if position[0] is not None and not bads[index]]
    if not candidates:
        candidates = [index for index, bad in enumerate(bads) if not bad]
    if not candidates:
        candidates = list(range(len(positions)))
    if len(candidates) <= count:
        return candidates
    positioned = [index for index in candidates if positions[index][0] is not None]
    if len(positioned) < count:
        step = (len(candidates) - 1) / (count - 1)
        return [candidates[round(index * step)] for index in range(count)]
    selected: list[int] = []
    for selector in (
        lambda item: positions[item][1],
        lambda item: -positions[item][1],
        lambda item: -positions[item][0],
        lambda item: positions[item][0],
    ):
        choice = max(positioned, key=selector)
        if choice not in selected:
            selected.append(choice)
    while len(selected) < count:
        remaining = [item for item in positioned if item not in selected]
        choice = max(
            remaining,
            key=lambda item: min(
                (positions[item][0] - positions[chosen][0]) ** 2
                + (positions[item][1] - positions[chosen][1]) ** 2
                for chosen in selected
            ),
        )
        selected.append(choice)
    return selected


def _trial_phases(times: Any) -> list[dict[str, str | float]]:
    start = float(times[0])
    end = float(times[-1])
    if start <= -0.45 and end >= 3.95:
        phases = (
            ("concentrate", "集中注视", start, 0.0),
            ("cue", "方向提示", 0.0, 0.5),
            ("action", "执行任务", 0.5, 3.0),
            ("relax", "停止并放松", 3.0, end),
        )
        return [
            {"id": identifier, "label": label, "start_s": left, "end_s": right}
            for identifier, label, left, right in phases
            if left < right
        ]
    if start <= 0.05 and end >= 4.45:
        phases = (
            ("concentrate", "集中注视", 0.0, 0.5),
            ("cue", "方向提示", 0.5, 1.0),
            ("action", "执行任务", 1.0, 3.5),
            ("relax", "停止并放松", 3.5, min(4.5, end)),
        )
        return [
            {"id": identifier, "label": label, "start_s": left, "end_s": right}
            for identifier, label, left, right in phases
            if left < right and left >= start - 1e-9
        ]
    return [{"id": "epoch", "label": "当前 Epoch", "start_s": start, "end_s": end}]


def build_playback_payload(
    source_path: Path,
    epoch_index: int = 0,
    progress: Progress | None = None,
) -> dict[str, Any]:
    """Load one real EEG epoch and return a bounded display payload."""

    try:
        import mne
        import numpy as np
    except ImportError as error:
        raise RuntimeError('EEG 实验播放器需要 neuro 依赖：python -m pip install -e ".[neuro]"') from error

    source = Path(source_path).expanduser().resolve()
    _progress(progress, "source", f"检查源文件：{source.name}")
    if not source.is_file():
        raise FileNotFoundError(f"EEG Epochs 文件不存在：{source}")
    if not source.name.lower().endswith(("-epo.fif", "-epo.fif.gz")):
        raise ValueError("v0.5 实验播放器当前只接受 MNE Epochs FIF（*-epo.fif）")

    _progress(progress, "epochs", "使用 MNE 读取 Epochs 元数据和指定试次")
    epochs = mne.read_epochs(source, preload=False, verbose="ERROR")
    n_epochs = len(epochs)
    if isinstance(epoch_index, bool) or not isinstance(epoch_index, int) or not 0 <= epoch_index < n_epochs:
        raise ValueError(f"epoch_index 必须在 0 到 {n_epochs - 1} 之间")
    times = np.asarray(epochs.times, dtype=float)
    if len(times) > MAX_POINTS:
        raise ValueError(
            f"当前 Epoch 有 {len(times)} 个采样点，超过播放器上限 {MAX_POINTS}；请先裁剪或降采样显示副本。"
        )

    picks = mne.pick_types(epochs.info, meg=False, eeg=True, eog=False, exclude=[]).tolist()
    if not picks:
        raise ValueError("源文件没有 EEG 通道")
    geometry_source = _attach_biosemi_template_if_needed(epochs, picks, mne, np)
    _progress(progress, "geometry", f"核对 {len(picks)} 个 EEG 通道；几何来源：{geometry_source}")
    positions = _channel_positions(epochs.info, picks, np)
    bad_names = set(epochs.info.get("bads", []))
    names = [epochs.ch_names[index] for index in picks]
    bads = [name in bad_names for name in names]

    epoch_data = epochs[epoch_index].get_data(copy=True)[0, picks, :] * 1e6
    if epoch_data.shape != (len(picks), len(times)):
        raise ValueError("读取到的 EEG 数据维度与通道/时间元数据不一致")
    if not np.all(np.isfinite(epoch_data)):
        raise ValueError("EEG Epoch 含 NaN 或无穷值，播放器拒绝静默替换")

    _progress(progress, "events", "绑定 FIF 事件与 ds003626 events.dat 标签")
    trial, warnings = _load_trial_labels(source, epoch_index, n_epochs)
    mne_event_code = int(epochs.events[epoch_index, 2])
    if int(trial["event_code"]) < 0:
        inverse_event_id: dict[int, list[str]] = {}
        for label, code in epochs.event_id.items():
            inverse_event_id.setdefault(int(code), []).append(str(label))
        direction = _DIRECTIONS.get(mne_event_code - 31, "") if 31 <= mne_event_code <= 34 else ""
        trial.update(
            {
                "event_code": mne_event_code,
                "event_label": " / ".join(inverse_event_id.get(mne_event_code, [])) or direction or f"事件 {mne_event_code}",
                "direction": direction,
            }
        )
    trial["epoch_index"] = epoch_index

    waveform_indices = _representative_indices(positions, bads)
    good_data = epoch_data[[index for index, bad in enumerate(bads) if not bad] or list(range(len(bads)))]
    scale = max(float(np.percentile(np.abs(good_data), 98.0)), 0.1)
    channels = [
        {
            "name": name,
            "x": None if position[0] is None else round(float(position[0]), 7),
            "y": None if position[1] is None else round(float(position[1]), 7),
            "bad": bad,
            "scalp_zone": _scalp_zone(position[0], position[1]),
        }
        for name, position, bad in zip(names, positions, bads)
    ]
    if geometry_source != "文件内电极坐标":
        warnings.append("头图使用标准帽模板；只能解释头皮覆盖位置，不能解释为个体脑区。")
    if not any(position[0] is not None for position in positions):
        warnings.append("没有可用电极坐标，鼻尖朝上头图将不显示传感器点。")

    dataset_id = "ds003626" if "_ses-" in source.name and "_eeg-epo.fif" in source.name else "MNE-Epochs"
    payload = {
        "schema_version": 1,
        "dataset_id": dataset_id,
        "source": {
            "path": str(source),
            "object_type": "mne.Epochs",
            "sfreq_hz": float(epochs.info["sfreq"]),
            "n_epochs": n_epochs,
            "n_channels": len(epochs.ch_names),
            "n_times": len(times),
            "geometry_source": geometry_source,
        },
        "trial": trial,
        "times_s": np.round(times, 9).tolist(),
        "channels": channels,
        "data_uv": np.round(epoch_data, 6).tolist(),
        "waveform_indices": waveform_indices,
        "display_scale_uv": round(scale, 6),
        "phases": _trial_phases(times),
        "provenance": [
            "播放器读取已存在的 MNE Epochs，不在界面进程中导入 MNE/NumPy。",
            "波形与头图圆点来自同一试次、同一采样点，显示单位为 µV。",
            "v0.5 不对显示数据再次滤波、重参考、ICA 或分类；只做单位转换与绘图。",
            "电极代表头皮电位采样位置；单个电极不等同于下方皮层脑区。",
        ],
        "warnings": warnings,
    }
    _progress(progress, "payload", f"构建 {len(channels)} 通道 × {len(times)} 采样点的同步回放数据")
    return validate_playback_payload(payload)


def _emit_json_line(stage: str, detail: str) -> None:
    print(
        json.dumps({"type": "progress", "stage": stage, "detail": detail}, ensure_ascii=False),
        flush=True,
    )


def run_request(request_path: Path, output_path: Path) -> dict[str, Any]:
    request = json.loads(Path(request_path).read_text(encoding="utf-8"))
    if not isinstance(request, dict):
        raise ValueError("播放器 request 顶层必须是对象")
    source_value = request.get("source_path")
    epoch_index = request.get("epoch_index", 0)
    if not isinstance(source_value, str) or not source_value.strip():
        raise ValueError("request.source_path 必须是非空字符串")
    if isinstance(epoch_index, bool) or not isinstance(epoch_index, int):
        raise ValueError("request.epoch_index 必须是整数")
    output = Path(output_path).expanduser().resolve()
    source = Path(source_value).expanduser().resolve()
    if output == source:
        raise ValueError("播放器输出文件不得覆盖 EEG 源文件")
    output.parent.mkdir(parents=True, exist_ok=True)
    payload = build_playback_payload(source, epoch_index, _emit_json_line)
    output.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({"type": "complete", "output": str(output)}, ensure_ascii=False), flush=True)
    return payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build a bounded EEG experiment playback payload")
    parser.add_argument("--request", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        run_request(args.request, args.output)
    except Exception as error:  # worker boundary reports a concise error to the Qt parent
        print(f"{type(error).__name__}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
