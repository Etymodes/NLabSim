from __future__ import annotations

import math
from copy import deepcopy
from typing import Any

MAX_CHANNELS = 256
MAX_POINTS = 5000
MAX_WAVEFORM_CHANNELS = 12


def _finite_number(value: Any, context: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{context}必须是数字")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{context}必须是有限数字")
    return number


def _nonempty_string(value: Any, context: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{context}必须是非空字符串")
    return value


def _exact_fields(value: dict[str, Any], expected: set[str], context: str) -> None:
    actual = set(value)
    if actual != expected:
        missing = ", ".join(sorted(expected - actual)) or "无"
        extra = ", ".join(sorted(actual - expected)) or "无"
        raise ValueError(f"{context}字段无效；缺少：{missing}；多余：{extra}")


def validate_playback_payload(value: Any) -> dict[str, Any]:
    """Validate a bounded, JSON-compatible EEG playback payload."""

    if not isinstance(value, dict):
        raise ValueError("EEG 播放数据必须是对象")
    expected = {
        "schema_version",
        "dataset_id",
        "source",
        "trial",
        "times_s",
        "channels",
        "data_uv",
        "waveform_indices",
        "display_scale_uv",
        "phases",
        "provenance",
        "warnings",
    }
    _exact_fields(value, expected, "EEG 播放数据")
    if value["schema_version"] != 1:
        raise ValueError("EEG 播放数据 schema_version 必须为 1")
    _nonempty_string(value["dataset_id"], "数据集 ID")

    source = value["source"]
    if not isinstance(source, dict):
        raise ValueError("EEG 播放数据 source 必须是对象")
    _exact_fields(
        source,
        {
            "path",
            "object_type",
            "sfreq_hz",
            "n_epochs",
            "n_channels",
            "n_times",
            "geometry_source",
        },
        "EEG 播放数据 source",
    )
    _nonempty_string(source["path"], "EEG 源路径")
    _nonempty_string(source["object_type"], "EEG 源对象类型")
    if _finite_number(source["sfreq_hz"], "采样率") <= 0:
        raise ValueError("采样率必须大于零")
    for field in ("n_epochs", "n_channels", "n_times"):
        raw = source[field]
        if isinstance(raw, bool) or not isinstance(raw, int) or raw <= 0:
            raise ValueError(f"source.{field} 必须是正整数")
    _nonempty_string(source["geometry_source"], "电极几何来源")

    trial = value["trial"]
    if not isinstance(trial, dict):
        raise ValueError("EEG 播放数据 trial 必须是对象")
    _exact_fields(
        trial,
        {
            "epoch_index",
            "event_code",
            "event_label",
            "condition",
            "direction",
            "session",
            "events_path",
        },
        "EEG 播放数据 trial",
    )
    if (
        isinstance(trial["epoch_index"], bool)
        or not isinstance(trial["epoch_index"], int)
        or trial["epoch_index"] < 0
        or trial["epoch_index"] >= source["n_epochs"]
    ):
        raise ValueError("epoch_index 超出范围")
    if isinstance(trial["event_code"], bool) or not isinstance(trial["event_code"], int):
        raise ValueError("event_code 必须是整数")
    for field in ("event_label", "condition", "direction", "session", "events_path"):
        if not isinstance(trial[field], str):
            raise ValueError(f"trial.{field} 必须是字符串")

    times = value["times_s"]
    if not isinstance(times, list) or not 2 <= len(times) <= MAX_POINTS:
        raise ValueError(f"times_s 长度必须在 2 到 {MAX_POINTS} 之间")
    validated_times = [_finite_number(item, "时间点") for item in times]
    if any(right <= left for left, right in zip(validated_times, validated_times[1:])):
        raise ValueError("times_s 必须严格递增")

    channels = value["channels"]
    if not isinstance(channels, list) or not 1 <= len(channels) <= MAX_CHANNELS:
        raise ValueError(f"channels 数量必须在 1 到 {MAX_CHANNELS} 之间")
    names: set[str] = set()
    for index, channel in enumerate(channels, start=1):
        if not isinstance(channel, dict):
            raise ValueError(f"第 {index} 个通道必须是对象")
        _exact_fields(channel, {"name", "x", "y", "bad", "scalp_zone"}, f"第 {index} 个通道")
        name = _nonempty_string(channel["name"], f"第 {index} 个通道名称")
        if name in names:
            raise ValueError(f"通道名称重复：{name}")
        names.add(name)
        if (channel["x"] is None) != (channel["y"] is None):
            raise ValueError(f"通道 {name} 的 x、y 必须同时存在或同时为空")
        if channel["x"] is not None:
            x = _finite_number(channel["x"], f"通道 {name} x")
            y = _finite_number(channel["y"], f"通道 {name} y")
            if abs(x) > 1.05 or abs(y) > 1.05:
                raise ValueError(f"通道 {name} 的归一化位置超出头图范围")
        if not isinstance(channel["bad"], bool):
            raise ValueError(f"通道 {name} bad 必须是布尔值")
        _nonempty_string(channel["scalp_zone"], f"通道 {name} 头皮分区")

    data = value["data_uv"]
    if not isinstance(data, list) or len(data) != len(channels):
        raise ValueError("data_uv 行数必须与 channels 数量一致")
    for channel, row in zip(channels, data):
        if not isinstance(row, list) or len(row) != len(times):
            raise ValueError(f"通道 {channel['name']} 的数据长度必须与 times_s 一致")
        for sample in row:
            _finite_number(sample, f"通道 {channel['name']} 样本")

    waveform_indices = value["waveform_indices"]
    if (
        not isinstance(waveform_indices, list)
        or not 1 <= len(waveform_indices) <= MAX_WAVEFORM_CHANNELS
    ):
        raise ValueError(f"waveform_indices 数量必须在 1 到 {MAX_WAVEFORM_CHANNELS} 之间")
    if len(set(waveform_indices)) != len(waveform_indices):
        raise ValueError("waveform_indices 不得重复")
    for index in waveform_indices:
        if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < len(channels):
            raise ValueError("waveform_indices 含越界索引")

    if _finite_number(value["display_scale_uv"], "显示幅度标尺") <= 0:
        raise ValueError("display_scale_uv 必须大于零")

    phases = value["phases"]
    if not isinstance(phases, list) or not phases:
        raise ValueError("phases 必须是非空列表")
    previous_end = validated_times[0]
    for index, phase in enumerate(phases, start=1):
        if not isinstance(phase, dict):
            raise ValueError(f"第 {index} 个阶段必须是对象")
        _exact_fields(phase, {"id", "label", "start_s", "end_s"}, f"第 {index} 个阶段")
        _nonempty_string(phase["id"], f"第 {index} 个阶段 ID")
        _nonempty_string(phase["label"], f"第 {index} 个阶段名称")
        start = _finite_number(phase["start_s"], f"第 {index} 个阶段起点")
        end = _finite_number(phase["end_s"], f"第 {index} 个阶段终点")
        if start >= end or start < validated_times[0] - 1e-9 or end > validated_times[-1] + 1e-9:
            raise ValueError(f"第 {index} 个阶段范围无效")
        if start < previous_end - 1e-9:
            raise ValueError("phases 不得重叠或倒序")
        previous_end = end

    provenance = value["provenance"]
    warnings = value["warnings"]
    for field, items in (("provenance", provenance), ("warnings", warnings)):
        if not isinstance(items, list) or len(items) > 32:
            raise ValueError(f"{field} 必须是最多 32 项的列表")
        for item in items:
            _nonempty_string(item, field)

    return deepcopy(value)
