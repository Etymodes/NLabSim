"""Optional, out-of-process MNE analysis for real EEG/MEG recordings.

The module intentionally imports only the Python standard library at import time.
MNE-Python, NumPy, and Matplotlib are loaded only after the worker CLI is invoked.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import math
import os
from pathlib import Path
import sys
import tempfile
from typing import Any


CHANNEL_TYPES = ("eeg", "mag", "grad")
SOURCE_KINDS = {"auto", "raw", "epochs", "evoked"}
ANALYSIS_MODES = {"raw_qc", "psd", "evoked", "tfr"}
DISPLAY = {
    "eeg": {
        "name": "EEG",
        "scale": 1e6,
        "unit": "µV",
        "power_scale": 1e12,
        "psd_unit": "dB µV²/Hz",
        "power_unit": "dB µV²",
        "aggregate": "GFP",
    },
    "mag": {
        "name": "MEG magnetometer",
        "scale": 1e15,
        "unit": "fT",
        "power_scale": 1e30,
        "psd_unit": "dB fT²/Hz",
        "power_unit": "dB fT²",
        "aggregate": "RMS",
    },
    "grad": {
        "name": "MEG gradiometer",
        "scale": 1e13,
        "unit": "fT/cm",
        "power_scale": 1e26,
        "psd_unit": "dB (fT/cm)²/Hz",
        "power_unit": "dB (fT/cm)²",
        "aggregate": "RMS",
    },
}


def _optional_modules() -> tuple[Any, Any, Any]:
    try:
        import matplotlib

        matplotlib.use("Agg", force=True)
        import matplotlib.pyplot as plt
        import mne
        import numpy as np
    except (ImportError, ModuleNotFoundError) as error:
        raise RuntimeError(
            "MNE scientific analysis requires optional packages: "
            "mne>=1.12, numpy, and matplotlib"
        ) from error
    mne.set_log_level("ERROR")
    return mne, np, plt


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _canonical_hash(value: Any) -> str:
    encoded = json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _number(
    parameters: dict[str, Any],
    name: str,
    default: float,
    *,
    minimum: float | None = None,
    maximum: float | None = None,
) -> float:
    value = parameters.get(name, default)
    if isinstance(value, str):
        try:
            value = float(value.strip())
        except ValueError as error:
            raise ValueError(f"parameter {name!r} must be a finite number") from error
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"parameter {name!r} must be a finite number")
    value = float(value)
    if not math.isfinite(value):
        raise ValueError(f"parameter {name!r} must be a finite number")
    if minimum is not None and value < minimum:
        raise ValueError(f"parameter {name!r} must be >= {minimum}")
    if maximum is not None and value > maximum:
        raise ValueError(f"parameter {name!r} must be <= {maximum}")
    return value


def _integer(
    parameters: dict[str, Any],
    name: str,
    default: int,
    *,
    minimum: int,
    maximum: int,
) -> int:
    value = parameters.get(name, default)
    if isinstance(value, str):
        try:
            parsed = float(value.strip())
        except ValueError as error:
            raise ValueError(f"parameter {name!r} must be an integer") from error
        if not parsed.is_integer():
            raise ValueError(f"parameter {name!r} must be an integer")
        value = int(parsed)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"parameter {name!r} must be an integer")
    if not minimum <= value <= maximum:
        raise ValueError(f"parameter {name!r} must be between {minimum} and {maximum}")
    return value


def _baseline(value: Any, default: tuple[float | None, float | None]) -> Any:
    if isinstance(value, str):
        cleaned = value.strip().lower()
        if cleaned in {"none", "null", "off"}:
            return None
        if cleaned == "default":
            return default
        pieces = [piece.strip() for piece in value.split(",")]
        if len(pieces) == 2:
            value = [
                None if piece.lower() in {"none", "null", ""} else float(piece)
                for piece in pieces
            ]
    if value is None:
        return None
    if value == "default":
        return default
    if not isinstance(value, list) or len(value) != 2:
        raise ValueError("parameter 'baseline' must be null or [start, end]")
    converted: list[float | None] = []
    for endpoint in value:
        if endpoint is None:
            converted.append(None)
        elif isinstance(endpoint, bool) or not isinstance(endpoint, (int, float)):
            raise ValueError("baseline endpoints must be finite numbers or null")
        elif not math.isfinite(float(endpoint)):
            raise ValueError("baseline endpoints must be finite numbers or null")
        else:
            converted.append(float(endpoint))
    return tuple(converted)


def _resolve_source_kind(path: Path, requested: str) -> str:
    if requested != "auto":
        return requested
    name = path.name.lower()
    if name.endswith(("-epo.fif", "_epo.fif", ".epo.fif")):
        return "epochs"
    if name.endswith(("-ave.fif", "_ave.fif", ".ave.fif")):
        return "evoked"
    return "raw"


def _normalize_parameters(parameters: dict[str, Any]) -> dict[str, Any]:
    normalized = dict(parameters)
    aliases = {
        "event_file": "events_file",
        "start": "display_tmin",
        "duration": "display_duration",
        "tmin": "epoch_tmin",
        "tmax": "epoch_tmax",
        "fmin": "psd_fmin",
        "fmax": "psd_fmax",
        "decim": "tfr_decim",
        "baseline_mode": "tfr_baseline_mode",
    }
    for canonical, alias in aliases.items():
        if canonical not in normalized and alias in normalized:
            normalized[canonical] = normalized[alias]
    event_id = normalized.get("event_id")
    if isinstance(event_id, str) and event_id.strip().lower() in {"", "all", "none"}:
        normalized["event_id"] = None
    return normalized


def _selected_channel_types(parameters: dict[str, Any]) -> tuple[str, ...]:
    value = parameters.get("channel_picks", ",".join(CHANNEL_TYPES))
    if isinstance(value, str):
        selected = [item.strip().lower() for item in value.split(",") if item.strip()]
    elif isinstance(value, list) and all(isinstance(item, str) for item in value):
        selected = [item.strip().lower() for item in value if item.strip()]
    else:
        raise ValueError("parameter 'channel_picks' must be a comma-separated string or list")
    if not selected or any(item not in CHANNEL_TYPES for item in selected):
        raise ValueError("parameter 'channel_picks' may contain only eeg, mag, and grad")
    return tuple(kind for kind in CHANNEL_TYPES if kind in set(selected))


def _boolean(parameters: dict[str, Any], name: str, default: bool) -> bool:
    value = parameters.get(name, default)
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.strip().lower() in {"true", "1", "yes", "on"}:
        return True
    if isinstance(value, str) and value.strip().lower() in {"false", "0", "no", "off"}:
        return False
    raise ValueError(f"parameter {name!r} must be boolean")


def _csv_numbers(value: Any, name: str) -> list[float]:
    if value is None or value == "":
        return []
    if isinstance(value, str):
        values: Any = [piece.strip() for piece in value.split(",") if piece.strip()]
    else:
        values = value
    if not isinstance(values, list):
        raise ValueError(f"parameter {name!r} must be a comma-separated list")
    try:
        numbers = [float(item) for item in values]
    except (TypeError, ValueError) as error:
        raise ValueError(f"parameter {name!r} must contain finite numbers") from error
    if any(not math.isfinite(number) for number in numbers):
        raise ValueError(f"parameter {name!r} must contain finite numbers")
    return numbers


def _add_declared_bads(instance: Any, parameters: dict[str, Any]) -> list[str]:
    value = parameters.get("bad_channels", "")
    if isinstance(value, str):
        names = [name.strip() for name in value.split(",") if name.strip()]
    elif isinstance(value, list) and all(isinstance(name, str) for name in value):
        names = [name.strip() for name in value if name.strip()]
    else:
        raise ValueError("parameter 'bad_channels' must be a comma-separated string or list")
    missing = sorted(set(names) - set(instance.ch_names))
    if missing:
        raise ValueError(f"declared bad channels are not present: {missing}")
    combined = list(dict.fromkeys([*instance.info["bads"], *names]))
    instance.info["bads"] = combined
    return names


def _rejection_thresholds(
    parameters: dict[str, Any], present_types: set[str]
) -> dict[str, float] | None:
    explicit = parameters.get("reject")
    if explicit is not None:
        if not isinstance(explicit, dict) or not all(
            isinstance(key, str)
            and isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(float(value))
            and float(value) > 0
            for key, value in explicit.items()
        ):
            raise ValueError("parameter 'reject' must map channel types to positive SI thresholds")
        result = {key: float(value) for key, value in explicit.items() if key in present_types}
        return result or None
    result: dict[str, float] = {}
    rejection_units = {"eeg": 1e-6, "mag": 1e-12, "grad": 1e-10}
    for channel_type, multiplier in rejection_units.items():
        key = f"reject_{channel_type}"
        if key in parameters and channel_type in present_types:
            threshold = _number(parameters, key, 0.0, minimum=0.0)
            if threshold > 0:
                result[channel_type] = threshold * multiplier
    return result or None


def _preprocess_instance(
    mne: Any,
    instance: Any,
    parameters: dict[str, Any],
    *,
    apply_resample: bool,
) -> tuple[Any, list[str]]:
    working = instance.copy()
    operations: list[str] = []
    if _boolean(parameters, "exclude_bads", True):
        bads = [name for name in working.info["bads"] if name in working.ch_names]
        if bads:
            working.drop_channels(bads)
            operations.append(f"excluded {len(bads)} declared bad channels")

    reference = str(parameters.get("eeg_reference", "保持原参考")).strip()
    if reference in {"平均参考", "average", "average reference"} and _picks(working, "eeg"):
        working.set_eeg_reference("average", projection=False, verbose="ERROR")
        operations.append("applied EEG average reference")
    elif reference not in {"", "保持原参考", "keep", "original", "none"}:
        raise ValueError(
            "eeg_reference currently supports only keeping the source reference or average reference"
        )

    low = None
    high = None
    if "low_cut" in parameters:
        candidate = _number(parameters, "low_cut", 0.0, minimum=0.0)
        low = candidate or None
    if "high_cut" in parameters:
        candidate = _number(parameters, "high_cut", 0.0, minimum=0.0)
        high = candidate or None
    nyquist = float(working.info["sfreq"]) / 2.0
    if high is not None and high >= nyquist:
        raise ValueError("high_cut must be below the current Nyquist frequency")
    if low is not None and high is not None and low >= high:
        raise ValueError("low_cut must be lower than high_cut")
    if low is not None or high is not None:
        working.filter(low, high, verbose="ERROR")
        operations.append(f"filtered l_freq={low}, h_freq={high} Hz")

    notch = _csv_numbers(parameters.get("notch_frequencies"), "notch_frequencies")
    if notch:
        if any(frequency <= 0 or frequency >= nyquist for frequency in notch):
            raise ValueError("notch frequencies must be positive and below Nyquist")
        if isinstance(working, mne.io.BaseRaw):
            working.notch_filter(notch, verbose="ERROR")
        else:
            def apply_notch(channel_data: Any) -> Any:
                return mne.filter.notch_filter(
                    channel_data,
                    Fs=working.info["sfreq"],
                    freqs=notch,
                    verbose="ERROR",
                )

            working.apply_function(apply_notch, picks="data", channel_wise=True, verbose="ERROR")
        operations.append(f"applied notch frequencies={notch} Hz")

    policy = str(parameters.get("artifact_policy", "仅生成 QC 不自动修复")).strip()
    if policy in {"应用源文件已有 SSP", "apply existing SSP", "apply_proj"}:
        working.apply_proj(verbose="ERROR")
        operations.append("applied existing SSP projectors")
    elif policy not in {
        "",
        "仅生成 QC 不自动修复",
        "排除已有 bads/annotations",
        "qc_only",
        "exclude existing bads/annotations",
    }:
        raise ValueError("artifact_policy is not supported by this worker")

    if apply_resample and "resample_rate" in parameters:
        rate = _number(parameters, "resample_rate", 0.0, minimum=0.0)
        if rate > 0 and not math.isclose(rate, working.info["sfreq"]):
            highest = high or min(float(working.info["lowpass"]), nyquist)
            if rate / 2.0 <= highest:
                raise ValueError("resample_rate Nyquist must remain above the analysis low-pass")
            working.resample(rate, verbose="ERROR")
            operations.append(f"resampled to {rate:g} Hz")

    if isinstance(working, mne.BaseEpochs):
        reject = _rejection_thresholds(parameters, set(working.get_channel_types()))
        if reject:
            before = len(working)
            working.drop_bad(reject=reject, verbose="ERROR")
            if len(working) == 0:
                raise ValueError("epoch rejection retained no trials")
            operations.append(
                f"applied SI rejection thresholds={reject}; retained {len(working)}/{before} epochs"
            )
        if "baseline" in parameters:
            baseline = _baseline(parameters["baseline"], (None, 0.0))
            if baseline is not None:
                working.apply_baseline(baseline, verbose="ERROR")
                operations.append(f"applied epoch baseline={baseline} s")
    elif isinstance(working, mne.Evoked) and "baseline" in parameters:
        baseline = _baseline(parameters["baseline"], (None, 0.0))
        if baseline is not None:
            working.apply_baseline(baseline, verbose="ERROR")
            operations.append(f"applied evoked baseline={baseline} s")
    return working, operations


def _load_source(
    mne: Any, path: Path, kind: str, parameters: dict[str, Any]
) -> tuple[Any, list[str], dict[str, Any] | None]:
    notes: list[str] = []
    if kind == "raw":
        return mne.io.read_raw(path, preload=True, verbose="ERROR"), notes, None
    if kind == "epochs":
        return mne.read_epochs(path, preload=True, verbose="ERROR"), notes, None
    if kind == "evoked":
        loaded = mne.read_evokeds(path, condition=None, verbose="ERROR")
        evokeds = loaded if isinstance(loaded, list) else [loaded]
        if not evokeds:
            raise ValueError("the evoked file contains no conditions")
        requested = parameters.get("condition", parameters.get("event_id"))
        if isinstance(requested, list):
            if len(requested) != 1:
                raise ValueError("an Evoked analysis requires exactly one condition name or index")
            requested = requested[0]
        if isinstance(requested, dict):
            if len(requested) != 1:
                raise ValueError("an Evoked analysis requires exactly one condition name or index")
            requested = next(iter(requested))
        comments = [evoked.comment for evoked in evokeds]
        if requested is None:
            if len(evokeds) != 1:
                raise ValueError(
                    f"Evoked file contains {len(evokeds)} conditions {comments}; "
                    "set event_id to one exact condition name or zero-based index"
                )
            selected_index = 0
        elif isinstance(requested, bool):
            raise ValueError("Evoked event_id must be a condition name or zero-based index")
        elif isinstance(requested, int):
            selected_index = requested
        elif isinstance(requested, str):
            cleaned = requested.strip()
            if cleaned in comments:
                selected_index = comments.index(cleaned)
            else:
                try:
                    selected_index = int(cleaned)
                except ValueError as error:
                    raise ValueError(
                        f"Evoked condition {cleaned!r} was not found; available conditions: {comments}"
                    ) from error
        else:
            raise ValueError("Evoked event_id must be a condition name or zero-based index")
        if not 0 <= selected_index < len(evokeds):
            raise ValueError(
                f"Evoked condition index {selected_index} is outside 0..{len(evokeds) - 1}"
            )
        loaded = evokeds[selected_index]
        selection = {
            "requested": requested,
            "selected_condition": loaded.comment,
            "selected_index": selected_index,
            "available_conditions": comments,
            "nave": int(loaded.nave),
        }
        notes.append(
            f"Evoked selection: condition {loaded.comment!r} at index {selected_index} "
            f"(nave={loaded.nave}) from available conditions {comments}."
        )
        return loaded, notes, selection
    raise ValueError(f"unsupported source kind: {kind}")


def _select_epochs_conditions(
    epochs: Any, requested: Any
) -> tuple[Any, dict[str, Any], str]:
    available = {name: int(code) for name, code in epochs.event_id.items()}
    if not available:
        raise ValueError("Epochs source contains no event_id conditions")
    if requested is None or (
        isinstance(requested, str) and requested.strip().lower() in {"", "all", "none"}
    ):
        names = list(available)
        codes = sorted(set(available.values()))
        selected = epochs
        selection_note = (
            f"Epochs selection: event_id=all retained {len(selected)} epochs across conditions "
            f"{names}; downstream averaging/TFR pools these explicitly selected conditions."
        )
        return selected, {
            "requested": "all",
            "selected_conditions": names,
            "selected_codes": codes,
            "available_event_id": available,
            "n_epochs": len(selected),
        }, selection_note

    if isinstance(requested, bool):
        raise ValueError("Epochs event_id cannot be boolean")
    if isinstance(requested, str):
        pieces = [piece.strip() for piece in requested.split(",") if piece.strip()]
        if not pieces:
            raise ValueError("Epochs event_id cannot be empty")
        if all(piece in available for piece in pieces):
            names = pieces
            codes = sorted({available[name] for name in names})
        else:
            try:
                codes = [int(piece) for piece in pieces]
            except ValueError as error:
                missing = [piece for piece in pieces if piece not in available]
                raise ValueError(
                    f"Epochs conditions were not found: {missing}; available event_id: {available}"
                ) from error
            names = [name for name, code in available.items() if code in set(codes)]
    elif isinstance(requested, int):
        codes = [requested]
        names = [name for name, code in available.items() if code == requested]
    elif isinstance(requested, list):
        if not requested:
            raise ValueError("Epochs event_id list cannot be empty")
        if all(isinstance(item, str) for item in requested):
            names = list(requested)
            missing = [name for name in names if name not in available]
            if missing:
                raise ValueError(
                    f"Epochs conditions were not found: {missing}; available event_id: {available}"
                )
            codes = sorted({available[name] for name in names})
        elif all(isinstance(item, int) and not isinstance(item, bool) for item in requested):
            codes = list(requested)
            names = [name for name, code in available.items() if code in set(codes)]
        else:
            raise ValueError("Epochs event_id list must contain only condition names or integer codes")
    elif isinstance(requested, dict):
        if not requested or not all(
            isinstance(name, str)
            and isinstance(code, int)
            and not isinstance(code, bool)
            for name, code in requested.items()
        ):
            raise ValueError("Epochs event_id object must map condition names to integer codes")
        mismatched = {
            name: code
            for name, code in requested.items()
            if available.get(name) != code
        }
        if mismatched:
            raise ValueError(
                f"Epochs event_id mapping does not match the source: {mismatched}; available: {available}"
            )
        names = list(requested)
        codes = sorted(set(requested.values()))
    else:
        raise ValueError("Epochs event_id must be a condition name, code, list, or mapping")

    available_codes = set(available.values())
    missing_codes = sorted(set(codes) - available_codes)
    if missing_codes:
        raise ValueError(
            f"Epochs event codes were not found: {missing_codes}; available event_id: {available}"
        )
    indices = [index for index, event in enumerate(epochs.events) if int(event[2]) in set(codes)]
    if not indices:
        raise ValueError("Epochs condition selection retained no epochs")
    selected = epochs[indices]
    selected_names = [name for name, code in available.items() if code in set(codes)]
    selection = {
        "requested": requested,
        "selected_conditions": selected_names,
        "selected_codes": sorted(set(codes)),
        "available_event_id": available,
        "n_epochs": len(selected),
    }
    note = (
        f"Epochs selection: retained {len(selected)} epochs for exact conditions "
        f"{selected_names} (codes={sorted(set(codes))}) from available event_id {available}."
    )
    return selected, selection, note


def _picks(instance: Any, channel_type: str) -> list[int]:
    return [
        index
        for index, kind in enumerate(instance.get_channel_types())
        if kind == channel_type
    ]


def _has_sensor_positions(instance: Any, channel_type: str, np: Any) -> bool:
    coordinates: list[Any] = []
    for pick in _picks(instance, channel_type):
        point = np.asarray(instance.info["chs"][pick]["loc"][:3], dtype=float)
        if np.all(np.isfinite(point)) and float(np.linalg.norm(point)) > 1e-9:
            coordinates.append(point)
    if len(coordinates) < 3:
        return False
    unique = np.unique(np.round(np.asarray(coordinates), decimals=9), axis=0)
    if len(unique) < 3:
        return False
    return int(np.linalg.matrix_rank(unique - unique.mean(axis=0))) >= 2


def _measurement_date(value: Any) -> str | None:
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def _source_metadata(
    instance: Any, path: Path, source_kind: str, source_hash: str, np: Any
) -> dict[str, Any]:
    channel_types = instance.get_channel_types()
    counts = {kind: channel_types.count(kind) for kind in CHANNEL_TYPES}
    all_counts = {
        kind: channel_types.count(kind) for kind in sorted(set(channel_types))
    }
    info = instance.info
    metadata: dict[str, Any] = {
        "path": str(path),
        "filename": path.name,
        "kind": source_kind,
        "sha256": source_hash,
        "bytes": path.stat().st_size,
        "sampling_frequency_hz": float(info["sfreq"]),
        "n_channels": len(info["ch_names"]),
        "channel_counts": counts,
        "all_channel_counts": all_counts,
        "channel_names": list(info["ch_names"]),
        "bad_channels": list(info["bads"]),
        "highpass_hz": float(info["highpass"]),
        "lowpass_hz": float(info["lowpass"]),
        "line_frequency_hz": (
            None if info.get("line_freq") is None else float(info["line_freq"])
        ),
        "measurement_date": _measurement_date(info.get("meas_date")),
        "sensor_positions": {
            kind: _has_sensor_positions(instance, kind, np) for kind in CHANNEL_TYPES
        },
        "display_units": {kind: DISPLAY[kind]["unit"] for kind in CHANNEL_TYPES},
    }
    if source_kind == "raw":
        metadata.update(
            {
                "n_samples": int(instance.n_times),
                "first_time_s": float(instance.times[0]),
                "last_time_s": float(instance.times[-1]),
                "duration_s": float(instance.n_times / info["sfreq"]),
                "n_annotations": len(instance.annotations),
            }
        )
    elif source_kind == "epochs":
        metadata.update(
            {
                "n_epochs": len(instance),
                "n_samples_per_epoch": len(instance.times),
                "tmin_s": float(instance.tmin),
                "tmax_s": float(instance.tmax),
                "event_id": {key: int(value) for key, value in instance.event_id.items()},
            }
        )
    else:
        metadata.update(
            {
                "n_samples": int(instance.data.shape[-1]),
                "tmin_s": float(instance.times[0]),
                "tmax_s": float(instance.times[-1]),
                "nave": int(instance.nave),
                "comment": instance.comment,
            }
        )
    return metadata


def _resolve_event_id(value: Any, annotation_ids: dict[str, int] | None) -> Any:
    if value is None:
        return annotation_ids or None
    if isinstance(value, bool):
        raise ValueError("parameter 'event_id' cannot be boolean")
    if isinstance(value, (int, str)):
        if isinstance(value, str):
            if annotation_ids is None or value not in annotation_ids:
                raise ValueError(f"annotation event {value!r} was not found")
            return {value: annotation_ids[value]}
        return int(value)
    if isinstance(value, list):
        if not value:
            raise ValueError("parameter 'event_id' cannot be empty")
        if all(isinstance(item, int) and not isinstance(item, bool) for item in value):
            return [int(item) for item in value]
        if all(isinstance(item, str) for item in value) and annotation_ids is not None:
            missing = [item for item in value if item not in annotation_ids]
            if missing:
                raise ValueError(f"annotation events were not found: {missing}")
            return {item: annotation_ids[item] for item in value}
        raise ValueError("parameter 'event_id' list must contain only integers or annotation names")
    if isinstance(value, dict):
        if not value or not all(
            isinstance(key, str)
            and isinstance(code, int)
            and not isinstance(code, bool)
            for key, code in value.items()
        ):
            raise ValueError("parameter 'event_id' object must map names to integer codes")
        return {key: int(code) for key, code in value.items()}
    raise ValueError("parameter 'event_id' has an unsupported value")


def _epochs_from_raw(
    mne: Any, raw: Any, source_path: Path, parameters: dict[str, Any]
) -> tuple[Any, dict[str, Any]]:
    event_file = parameters.get("event_file")
    annotation_ids: dict[str, int] | None = None
    if event_file:
        if not isinstance(event_file, str):
            raise ValueError("parameter 'event_file' must be a path string")
        event_path = Path(event_file).expanduser()
        if not event_path.is_absolute():
            event_path = source_path.parent / event_path
        event_path = event_path.resolve()
        if not event_path.is_file():
            raise FileNotFoundError(f"event file does not exist: {event_path}")
        events = mne.read_events(event_path, verbose="ERROR")
        event_source = {"kind": "mne_event_file", "path": str(event_path), "sha256": _sha256(event_path)}
    else:
        events, annotation_ids = mne.events_from_annotations(raw, verbose="ERROR")
        event_source = {"kind": "annotations", "path": None, "sha256": None}
    if len(events) == 0:
        raise ValueError("no events are available for epoching; provide an MNE event file or annotations")

    tmin = _number(parameters, "tmin", -0.2)
    tmax = _number(parameters, "tmax", 0.5)
    if tmax <= tmin:
        raise ValueError("parameter 'tmax' must be greater than 'tmin'")
    baseline = _baseline(parameters.get("baseline", "default"), (None, 0.0))
    reject = _rejection_thresholds(parameters, set(raw.get_channel_types()))
    epochs = mne.Epochs(
        raw,
        events,
        event_id=_resolve_event_id(parameters.get("event_id"), annotation_ids),
        tmin=tmin,
        tmax=tmax,
        baseline=baseline,
        reject=reject,
        preload=True,
        reject_by_annotation=True,
        on_missing="raise",
        verbose="ERROR",
    )
    if len(epochs) == 0:
        raise ValueError("epoching retained no trials; inspect event timing, rejection, and boundaries")
    derived = {
        "event_source": event_source,
        "n_input_events": int(len(events)),
        "n_retained_epochs": int(len(epochs)),
        "event_id": {key: int(value) for key, value in epochs.event_id.items()},
        "tmin_s": float(epochs.tmin),
        "tmax_s": float(epochs.tmax),
        "baseline_s": None if baseline is None else list(baseline),
        "drop_log_counts": {
            reason: sum(reason in item for item in epochs.drop_log)
            for reason in sorted({reason for item in epochs.drop_log for reason in item})
        },
    }
    return epochs, derived


def _metric(name: str, value: float | int, unit: str) -> dict[str, Any]:
    value = float(value)
    if not math.isfinite(value):
        raise ValueError(f"metric {name!r} is not finite")
    return {"name": name, "value": value, "unit": unit}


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


def _figure_style(plt: Any) -> None:
    plt.rcParams.update(
        {
            "figure.dpi": 120,
            "savefig.dpi": 180,
            "font.size": 9,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": False,
            "figure.constrained_layout.use": True,
        }
    )


def _save_figure(
    fig: Any,
    temp_directory: Path,
    output_directory: Path,
    filename: str,
    *,
    title: str,
    kind: str,
    channel_type: str,
    unit: str,
    analysis: str,
) -> dict[str, Any]:
    temporary_path = temp_directory / filename
    fig.savefig(temporary_path, format="png", dpi=180, bbox_inches="tight", facecolor="white")
    return {
        "title": title,
        "kind": kind,
        "media_type": "image/png",
        "channel_type": channel_type,
        "unit": unit,
        "path": str((output_directory / filename).resolve()),
        "filename": filename,
        "sha256": _sha256(temporary_path),
        "bytes": temporary_path.stat().st_size,
        "analysis": analysis,
    }


def _artifact_record(
    artifact: dict[str, Any],
    source: dict[str, Any],
    mode: str,
) -> dict[str, Any]:
    kind_map = {
        "stacked_raw": "raw_stacked",
        "sensor_layout": "sensor_layout",
        "psd": "psd",
        "evoked_butterfly": "evoked_butterfly",
        "evoked_image": "evoked_image",
        "joint_topomap": "topomap",
        "tfr": "tfr",
        "mne_report": "mne_report",
    }
    step_map = {
        "stacked_raw": "04-stacked",
        "sensor_layout": {
            "raw_qc": "02-channel-typing",
            "psd": "02-channel-typing",
            "evoked": "05-topography",
            "tfr": "01-source-integrity",
        }[mode],
        "psd": "03-spectrum",
        "evoked_butterfly": "04-spatial-summary",
        "evoked_image": "04-spatial-summary",
        "joint_topomap": "05-topography",
        "tfr": "03-time-frequency",
        "mne_report": {
            "raw_qc": "05-boundary",
            "psd": "05-interpret",
            "evoked": "05-topography",
            "tfr": "05-interpret",
        }[mode],
    }
    object_type = {
        "raw": "mne.Raw",
        "epochs": "mne.Epochs",
        "evoked": "mne.Evoked",
    }[source["kind"]]
    channel_type = artifact["channel_type"]
    position_map = source.get("analysis_sensor_positions", source["sensor_positions"])
    positions = (
        any(position_map.values())
        if channel_type == "all"
        else position_map[channel_type]
    )
    return {
        "id": Path(artifact["filename"]).stem,
        "step_id": step_map[artifact["kind"]],
        "kind": kind_map[artifact["kind"]],
        "title": artifact["title"],
        "path": artifact["path"],
        "sha256": artifact["sha256"],
        "mime_type": artifact["media_type"],
        "analysis": artifact["analysis"],
        "source": {
            "path": source["path"],
            "sha256": source["sha256"],
            "object_type": object_type,
        },
        "metadata": {
            "analysis_mode": mode,
            "source_kind": source["kind"],
            "channel_type": channel_type,
            "display_unit": artifact["unit"] or "not applicable",
            "sfreq_hz": source.get("analysis_sampling_frequency_hz", source["sampling_frequency_hz"]),
            "channel_counts": source.get("analysis_channel_counts", source["channel_counts"]),
            "bads": source.get("analysis_bad_channels", source["bad_channels"]),
            "sensor_positions_available": positions,
            "units": {kind: DISPLAY[kind]["unit"] for kind in CHANNEL_TYPES},
        },
    }


def _plot_sensor_layout(
    mne: Any, instance: Any, channel_type: str, plt: Any
) -> tuple[Any, str]:
    fig = mne.viz.plot_sensors(
        instance.info,
        kind="topomap",
        ch_type=channel_type,
        title=f"{DISPLAY[channel_type]['name']} sensor layout",
        show_names=len(_picks(instance, channel_type)) <= 64,
        show=False,
        verbose="ERROR",
    )
    analysis = (
        f"This two-dimensional {channel_type} sensor layout is derived from coordinates stored "
        "in MNE Info. It documents spatial coverage and channel identity; projection to a 2-D "
        "head view distorts physical distances and does not represent neural activation."
    )
    return fig, analysis


def _plot_raw(
    raw: Any,
    channel_type: str,
    parameters: dict[str, Any],
    np: Any,
    plt: Any,
) -> tuple[Any, dict[str, Any], list[dict[str, Any]]]:
    picks = _picks(raw, channel_type)
    maximum = _integer(parameters, "max_channels", 32, minimum=1, maximum=128)
    shown = picks[:maximum]
    start = _number(parameters, "start", 0.0, minimum=0.0)
    default_duration = min(10.0, max(1.0 / raw.info["sfreq"], raw.times[-1] - start))
    duration = _number(parameters, "duration", default_duration, minimum=1.0 / raw.info["sfreq"])
    first = int(round(start * raw.info["sfreq"]))
    last = min(raw.n_times, first + max(2, int(round(duration * raw.info["sfreq"]))))
    if first >= raw.n_times or last - first < 2:
        raise ValueError("the requested raw display window is outside the recording")
    data, times = raw.get_data(picks=shown, start=first, stop=last, return_times=True)
    data = data * DISPLAY[channel_type]["scale"]
    if not np.all(np.isfinite(data)):
        raise ValueError(f"{channel_type} raw data contain non-finite values")
    decimation = max(1, int(math.ceil(data.shape[1] / 5000)))
    data = data[:, ::decimation]
    times = times[::decimation]
    centered = data - np.median(data, axis=1, keepdims=True)
    amplitude = float(np.percentile(np.abs(centered), 95))
    if amplitude <= 0:
        amplitude = 1.0
    spacing = 2.4 * amplitude
    offsets = np.arange(len(shown) - 1, -1, -1, dtype=float) * spacing

    fig, axis = plt.subplots(figsize=(11, max(4.5, min(12.0, 2.0 + 0.28 * len(shown)))))
    bads = set(raw.info["bads"])
    names = [raw.ch_names[pick] for pick in shown]
    for row, (trace, offset, name) in enumerate(zip(centered, offsets, names, strict=True)):
        color = "#b91c1c" if name in bads else "#1f4e79"
        axis.plot(times, trace + offset, color=color, linewidth=0.55, rasterized=len(times) > 2500)
    axis.set_yticks(offsets, names)
    axis.set_xlabel("Time (s)")
    axis.set_ylabel("Channels")
    axis.set_title(
        f"{DISPLAY[channel_type]['name']} stacked raw traces "
        f"({DISPLAY[channel_type]['unit']}; common scale)"
    )
    annotation_count = 0
    annotation_labels: set[str] = set()
    window_start, window_end = float(times[0]), float(times[-1])
    for onset, annotation_duration, description in zip(
        raw.annotations.onset,
        raw.annotations.duration,
        raw.annotations.description,
        strict=True,
    ):
        annotation_start = float(onset)
        annotation_end = annotation_start + max(float(annotation_duration), 1.0 / raw.info["sfreq"])
        if annotation_end < window_start or annotation_start > window_end:
            continue
        is_bad = str(description).lower().startswith("bad")
        color = "#fecaca" if is_bad else "#fde68a"
        label = str(description)
        axis.axvspan(
            max(window_start, annotation_start),
            min(window_end, annotation_end),
            color=color,
            alpha=0.35,
            linewidth=0,
            label=label if label not in annotation_labels and len(annotation_labels) < 6 else None,
        )
        annotation_labels.add(label)
        annotation_count += 1
    if annotation_labels:
        axis.legend(loc="upper right", frameon=False, fontsize=7, title="Annotations")
    axis.axvline(times[0], color="0.75", linewidth=0.6)
    bar_x = times[-1] - 0.02 * max(times[-1] - times[0], 1e-9)
    bar_y = offsets[-1] if len(offsets) else 0.0
    axis.plot([bar_x, bar_x], [bar_y, bar_y + amplitude], color="black", linewidth=2)
    axis.text(
        bar_x,
        bar_y + amplitude / 2,
        f"  {amplitude:.3g} {DISPLAY[channel_type]['unit']}",
        va="center",
        fontsize=8,
    )
    axis.set_xlim(times[0], times[-1])
    axis.margins(y=0.08)
    analysis = (
        f"The panel displays {len(shown)} of {len(picks)} {channel_type} channels in their "
        f"physical display unit ({DISPLAY[channel_type]['unit']}). Traces share one robust "
        "95th-percentile scale; red labels/traces denote channels already marked bad. "
        "This is a quality-control view, not a source-localization or significance result."
        f" The displayed window contains {annotation_count} annotation intervals, shown as shaded spans."
    )
    metrics = [
        _metric(f"{channel_type} channels", len(picks), "count"),
        _metric(f"{channel_type} displayed channels", len(shown), "count"),
        _metric(f"{channel_type} robust amplitude", amplitude, DISPLAY[channel_type]["unit"]),
        _metric(f"{channel_type} displayed annotations", annotation_count, "count"),
    ]
    return fig, {"analysis": analysis, "decimation": decimation}, metrics


def _plot_psd(
    instance: Any,
    channel_type: str,
    parameters: dict[str, Any],
    np: Any,
    plt: Any,
) -> tuple[Any, dict[str, Any], list[dict[str, Any]]]:
    picks = _picks(instance, channel_type)
    sfreq = float(instance.info["sfreq"])
    fmin = _number(parameters, "fmin", 1.0, minimum=0.0)
    fmax = _number(parameters, "fmax", min(40.0, sfreq / 2.0), minimum=0.0, maximum=sfreq / 2.0)
    if fmax <= fmin:
        raise ValueError("parameter 'fmax' must be greater than 'fmin'")
    n_times = int(instance.n_times if hasattr(instance, "n_times") else len(instance.times))
    method = str(parameters.get("psd_method", "welch")).strip().lower()
    if method not in {"welch", "multitaper"}:
        raise ValueError("parameter 'psd_method' must be 'welch' or 'multitaper'")
    if "n_fft" in parameters:
        n_fft = _integer(parameters, "n_fft", min(2048, n_times), minimum=8, maximum=max(8, n_times))
    elif "psd_segment_length" in parameters:
        segment_seconds = _number(parameters, "psd_segment_length", 2.0, minimum=0.01)
        n_fft = int(round(segment_seconds * sfreq))
    else:
        n_fft = min(2048, n_times)
    n_fft = min(max(8, n_fft), n_times)
    method_keywords: dict[str, Any] = {}
    if method == "welch":
        method_keywords = {"n_fft": n_fft, "n_per_seg": n_fft, "n_overlap": n_fft // 2}
    spectrum = instance.compute_psd(
        method=method,
        fmin=fmin,
        fmax=fmax,
        picks=picks,
        remove_dc=True,
        verbose="ERROR",
        **method_keywords,
    )
    power, frequencies = spectrum.get_data(return_freqs=True)
    if power.ndim == 3:
        power = power.mean(axis=0)
    positive = np.finfo(float).tiny
    db = 10.0 * np.log10(np.maximum(power * DISPLAY[channel_type]["power_scale"], positive))
    if not np.all(np.isfinite(db)):
        raise ValueError(f"{channel_type} PSD contains non-finite values")
    median = np.median(db, axis=0)
    fig, axis = plt.subplots(figsize=(9.5, 5.2))
    for trace in db:
        axis.plot(frequencies, trace, color="#7aa6c2", linewidth=0.55, alpha=0.45)
    axis.plot(frequencies, median, color="#0b2545", linewidth=2.0, label="Channel median")
    axis.set_xlabel("Frequency (Hz)")
    axis.set_ylabel(DISPLAY[channel_type]["psd_unit"])
    method_label = "Welch" if method == "welch" else "multitaper"
    axis.set_title(f"{DISPLAY[channel_type]['name']} {method_label} power spectral density")
    axis.legend(frameon=False)
    axis.grid(axis="y", color="0.9", linewidth=0.6)
    analysis = (
        (
            f"Welch PSD was computed from the real {channel_type} samples using {n_fft}-sample "
            f"segments with 50% overlap over {fmin:g}–{fmax:g} Hz. "
            if method == "welch"
            else f"Multitaper PSD was computed from the real {channel_type} samples over {fmin:g}–{fmax:g} Hz. "
        )
        + "Thin curves are channels and "
        "the dark curve is their pointwise median. Values are converted from MNE SI units "
        f"to {DISPLAY[channel_type]['psd_unit']}; peaks require artifact and condition controls "
        "before neurophysiological interpretation."
    )
    peak_index = int(np.argmax(median))
    metrics = [
        _metric(f"{channel_type} PSD peak frequency", frequencies[peak_index], "Hz"),
        _metric(f"{channel_type} median PSD peak", median[peak_index], DISPLAY[channel_type]["psd_unit"]),
    ]
    return fig, {"analysis": analysis, "method": method, "n_fft": n_fft if method == "welch" else None}, metrics


def _evoked_aggregate(data: Any, channel_type: str, np: Any) -> Any:
    if channel_type == "eeg":
        return np.std(data, axis=0, ddof=0)
    return np.sqrt(np.mean(np.square(data), axis=0))


def _plot_evoked_butterfly(
    evoked: Any, channel_type: str, np: Any, plt: Any
) -> tuple[Any, str, list[dict[str, Any]]]:
    picks = _picks(evoked, channel_type)
    data = evoked.data[picks] * DISPLAY[channel_type]["scale"]
    if not np.all(np.isfinite(data)):
        raise ValueError(f"{channel_type} evoked data contain non-finite values")
    aggregate = _evoked_aggregate(data, channel_type, np)
    fig, axis = plt.subplots(figsize=(9.5, 5.2))
    for trace in data:
        axis.plot(evoked.times, trace, color="#7aa6c2", linewidth=0.65, alpha=0.6)
    axis.plot(
        evoked.times,
        aggregate,
        color="#111827",
        linewidth=2.2,
        label=DISPLAY[channel_type]["aggregate"],
    )
    axis.axvline(0.0, color="#b91c1c", linestyle="--", linewidth=1.0, label="Event onset")
    axis.axhline(0.0, color="0.75", linewidth=0.7)
    axis.set_xlabel("Time (s)")
    axis.set_ylabel(DISPLAY[channel_type]["unit"])
    axis.set_title(
        f"{DISPLAY[channel_type]['name']} evoked butterfly "
        f"with {DISPLAY[channel_type]['aggregate']}"
    )
    axis.legend(frameon=False)
    peak_index = int(np.argmax(aggregate))
    analysis = (
        f"Individual {channel_type} evoked channels are shown in physical units. The black "
        f"trace is {DISPLAY[channel_type]['aggregate']}: spatial standard deviation (GFP) for "
        "EEG and root mean square for MEG sensors. It summarizes instantaneous field strength "
        "without identifying a generator; latency and amplitude remain contingent on epoching, "
        "baseline, rejection, reference, and trial count."
    )
    metrics = [
        _metric(
            f"{channel_type} peak {DISPLAY[channel_type]['aggregate']}",
            aggregate[peak_index],
            DISPLAY[channel_type]["unit"],
        ),
        _metric(f"{channel_type} aggregate peak latency", evoked.times[peak_index], "s"),
    ]
    return fig, analysis, metrics


def _plot_evoked_image(evoked: Any, channel_type: str, np: Any, plt: Any) -> tuple[Any, str]:
    picks = _picks(evoked, channel_type)
    data = evoked.data[picks] * DISPLAY[channel_type]["scale"]
    limit = float(np.percentile(np.abs(data), 99))
    if limit <= 0:
        limit = 1.0
    fig, axis = plt.subplots(figsize=(10.0, max(4.5, min(9.0, 3.2 + len(picks) * 0.08))))
    image = axis.imshow(
        data,
        aspect="auto",
        origin="upper",
        interpolation="nearest",
        extent=(evoked.times[0], evoked.times[-1], len(picks) - 0.5, -0.5),
        cmap="RdBu_r",
        vmin=-limit,
        vmax=limit,
    )
    axis.axvline(0.0, color="black", linestyle="--", linewidth=0.9)
    axis.set_xlabel("Time (s)")
    axis.set_ylabel("Channel index")
    axis.set_title(f"{DISPLAY[channel_type]['name']} evoked channel-by-time image")
    colorbar = fig.colorbar(image, ax=axis, shrink=0.9)
    colorbar.set_label(DISPLAY[channel_type]["unit"])
    analysis = (
        "The channel-by-time image preserves sensor-level heterogeneity that a grand spatial "
        "summary can hide. A symmetric 99th-percentile color range limits domination by a "
        "single extreme sample but does not remove it from the data. Channel order is acquisition "
        "order, so apparent bands are not anatomical unless a sensor layout is supplied."
    )
    return fig, analysis


def _plot_joint(evoked: Any, channel_type: str, plt: Any) -> tuple[Any, str]:
    picked = evoked.copy().pick(_picks(evoked, channel_type))
    fig = picked.plot_joint(times="peaks", show=False)
    if isinstance(fig, list):
        if len(fig) != 1:
            raise RuntimeError("MNE returned an unexpected number of joint figures")
        fig = fig[0]
    fig.suptitle(f"{DISPLAY[channel_type]['name']} evoked joint sensor topographies", fontsize=12)
    analysis = (
        "MNE joint plotting links the sensor time course to topographies at data-driven peak "
        "times. This artifact is emitted only when at least three finite, distinct, non-collinear "
        "sensor positions are present. Sensor topography is not source localization and must not "
        "be interpreted as cortical activation without a forward/inverse model."
    )
    return fig, analysis


def _tfr_frequencies(parameters: dict[str, Any], sfreq: float, np: Any) -> Any:
    supplied = parameters.get("frequencies", parameters.get("tfr_frequencies"))
    if supplied is not None:
        if isinstance(supplied, str):
            supplied = [piece.strip() for piece in supplied.split(",") if piece.strip()]
        if not isinstance(supplied, list) or len(supplied) < 2 or not all(
            isinstance(value, (int, float, str))
            and not isinstance(value, bool)
            and math.isfinite(float(value))
            for value in supplied
        ):
            raise ValueError("parameter 'frequencies' must contain at least two finite numbers")
        frequencies = np.asarray([float(value) for value in supplied], dtype=float)
    else:
        fmin = _number(parameters, "fmin", 4.0, minimum=0.01)
        fmax = _number(parameters, "fmax", min(40.0, sfreq / 2.0 - 0.01), minimum=0.01)
        count = _integer(parameters, "n_frequencies", 20, minimum=2, maximum=100)
        frequencies = np.geomspace(fmin, fmax, count)
    if np.any(frequencies <= 0) or np.any(frequencies >= sfreq / 2.0):
        raise ValueError("TFR frequencies must be positive and below Nyquist")
    if np.any(np.diff(frequencies) <= 0):
        raise ValueError("TFR frequencies must be strictly increasing")
    return frequencies


def _plot_tfr(
    epochs: Any,
    channel_type: str,
    parameters: dict[str, Any],
    np: Any,
    plt: Any,
) -> tuple[Any, str, list[dict[str, Any]], dict[str, Any]]:
    picks = _picks(epochs, channel_type)
    frequencies = _tfr_frequencies(parameters, float(epochs.info["sfreq"]), np)
    decimation = _integer(parameters, "decim", 1, minimum=1, maximum=32)
    cycles_value = parameters.get("n_cycles", parameters.get("tfr_cycles"))
    if cycles_value is None:
        cycles: Any = np.maximum(1.0, frequencies / 2.0)
    elif isinstance(cycles_value, str) and "," in cycles_value:
        pieces = [piece.strip() for piece in cycles_value.split(",") if piece.strip()]
        if len(pieces) != len(frequencies):
            raise ValueError("tfr_cycles must be scalar or match the number of frequencies")
        cycles = np.asarray([float(piece) for piece in pieces], dtype=float)
        if np.any(~np.isfinite(cycles)) or np.any(cycles <= 0):
            raise ValueError("tfr_cycles must contain positive finite values")
    else:
        if isinstance(cycles_value, bool):
            raise ValueError("tfr_cycles must be a positive finite number")
        try:
            cycles = float(cycles_value)
        except (TypeError, ValueError) as error:
            raise ValueError("tfr_cycles must be a positive finite number") from error
        if not math.isfinite(cycles) or cycles < 0.25:
            raise ValueError("tfr_cycles must be at least 0.25")
    method = str(parameters.get("tfr_method", "morlet")).strip().lower()
    if method not in {"morlet", "multitaper"}:
        raise ValueError("parameter 'tfr_method' must be 'morlet' or 'multitaper'")
    tfr = epochs.compute_tfr(
        method=method,
        freqs=frequencies,
        n_cycles=cycles,
        picks=picks,
        output="power",
        average=True,
        return_itc=False,
        decim=decimation,
        n_jobs=1,
        verbose="ERROR",
    )
    power = np.mean(tfr.data, axis=0)
    baseline = _baseline(parameters.get("tfr_baseline", parameters.get("baseline", "default")), (None, 0.0))
    baseline_mode = str(parameters.get("baseline_mode", "logratio")).strip().lower()
    if baseline_mode not in {"none", "mean", "ratio", "logratio", "percent", "zscore"}:
        raise ValueError("tfr_baseline_mode must be none, mean, ratio, logratio, percent, or zscore")
    baseline_applied = baseline is not None and baseline_mode != "none"
    if baseline_applied:
        start, end = baseline
        mask = np.ones(len(tfr.times), dtype=bool)
        if start is not None:
            mask &= tfr.times >= start
        if end is not None:
            mask &= tfr.times <= end
        if not np.any(mask):
            raise ValueError("the TFR baseline does not overlap epoch times")
        reference = np.mean(power[:, mask], axis=1, keepdims=True)
        safe_reference = np.maximum(reference, np.finfo(float).tiny)
        if baseline_mode == "mean":
            values = (power - reference) * DISPLAY[channel_type]["power_scale"]
            unit = DISPLAY[channel_type]["power_unit"].removeprefix("dB ")
        elif baseline_mode == "ratio":
            values = power / safe_reference
            unit = "baseline ratio"
        elif baseline_mode == "logratio":
            values = 10.0 * np.log10(np.maximum(power, np.finfo(float).tiny) / safe_reference)
            unit = "dB relative to baseline"
        elif baseline_mode == "percent":
            values = 100.0 * (power - reference) / safe_reference
            unit = "% relative to baseline"
        else:
            deviation = np.std(power[:, mask], axis=1, keepdims=True)
            if np.any(deviation <= np.finfo(float).tiny):
                raise ValueError("TFR baseline variance is zero; z-score normalization is undefined")
            values = (power - reference) / deviation
            unit = "baseline z-score"
    else:
        values = 10.0 * np.log10(
            np.maximum(power * DISPLAY[channel_type]["power_scale"], np.finfo(float).tiny)
        )
        unit = DISPLAY[channel_type]["power_unit"]
    if not np.all(np.isfinite(values)):
        raise ValueError(f"{channel_type} TFR contains non-finite values")
    sequential = not baseline_applied or baseline_mode == "ratio"
    if sequential:
        vmin, vmax = (float(value) for value in np.percentile(values, [1, 99]))
        if vmax <= vmin:
            vmax = vmin + 1.0
        cmap = "viridis"
    else:
        limit = float(np.percentile(np.abs(values), 99))
        if limit <= 0:
            limit = 1.0
        vmin, vmax, cmap = -limit, limit, "RdBu_r"
    fig, axis = plt.subplots(figsize=(9.5, 5.6))
    image = axis.pcolormesh(
        tfr.times,
        frequencies,
        values,
        shading="auto",
        cmap=cmap,
        vmin=vmin,
        vmax=vmax,
    )
    axis.axvline(0.0, color="black", linestyle="--", linewidth=0.9)
    axis.set_xlabel("Time (s)")
    axis.set_ylabel("Frequency (Hz)")
    axis.set_yscale("log")
    method_label = "Morlet" if method == "morlet" else "multitaper"
    axis.set_title(f"{DISPLAY[channel_type]['name']} {method_label} time–frequency power")
    colorbar = fig.colorbar(image, ax=axis, shrink=0.9)
    colorbar.set_label(unit)
    peak = np.unravel_index(int(np.argmax(values)), values.shape)
    analysis = (
        f"{method_label} power was computed from {len(epochs)} retained epochs and averaged across "
        f"{len(picks)} {channel_type} channels. "
        + (
            f"Power uses {baseline_mode} normalization relative to baseline {baseline}. "
            if baseline_applied
            else "Power is shown on an absolute logarithmic display-unit scale. "
        )
        + "A sensor-average TFR can conceal spatially focal or oppositely modulated channels; "
        "condition contrasts and uncertainty estimates are needed for inferential claims."
    )
    metrics = [
        _metric(f"{channel_type} TFR peak", values[peak], unit),
        _metric(f"{channel_type} TFR peak frequency", frequencies[peak[0]], "Hz"),
        _metric(f"{channel_type} TFR peak latency", tfr.times[peak[1]], "s"),
    ]
    details = {
        "frequencies_hz": [float(value) for value in frequencies],
        "method": method,
        "decimation": decimation,
        "baseline_s": None if baseline is None else list(baseline),
        "baseline_mode": baseline_mode,
        "unit": unit,
    }
    return fig, analysis, metrics, details


def _base_metrics(instance: Any) -> list[dict[str, Any]]:
    channel_types = instance.get_channel_types()
    metrics = [
        _metric("Sampling frequency", instance.info["sfreq"], "Hz"),
        _metric("Channels", len(instance.ch_names), "count"),
        _metric("Bad channels", len(instance.info["bads"]), "count"),
    ]
    metrics.extend(
        _metric(f"{kind} channels", channel_types.count(kind), "count")
        for kind in CHANNEL_TYPES
    )
    return metrics


def _steps(mode: str, source_kind: str, details: dict[str, Any]) -> list[dict[str, Any]]:
    common = _step(
        "01-source-integrity",
        "Verify and read the scientific source",
        "The source byte stream is hashed before MNE parsing; acquisition metadata and channel types are retained.",
        [f"source kind={source_kind}", "source SHA-256", "MNE-supported file"],
        "Read with the MNE 1.12 public API and preload the data needed by the selected analysis.",
        ["Info metadata", "typed sensor data", "source provenance"],
        "The hash establishes file identity, not data quality or correct acquisition setup.",
    )
    if mode == "raw_qc":
        return [
            common,
            _step("02-channel-typing", "Separate physical sensor types", "EEG is stored in volts, magnetometers in tesla, and gradiometers in tesla per metre.", ["MNE channel kinds", "bad-channel list"], "Partition channels into eeg, mag, and grad without mixing scales.", ["type-specific channel indices", "SI-to-display conversion"], "Separate axes prevent unit-incommensurate overlays."),
            _step("03-window", "Select the raw time window", "A bounded contiguous window preserves sample order for visual quality control.", ["start", "duration", "sampling frequency"], "Slice real samples and apply display-only decimation when more than 5,000 points are present.", ["time vector", "multichannel samples"], "Display decimation is not written back to source data."),
            _step("04-stacked", "Render stacked multichannel traces", "A common robust amplitude scale makes channel outliers and shared artifacts visible.", ["median-centered traces", "95th-percentile scale"], "Offset channels vertically, mark declared bads in red, and add a physical scale bar.", ["type-specific stacked PNG"], "The display is descriptive QC and does not identify cortical sources."),
            _step("05-boundary", "Constrain interpretation", "Sensor traces combine neural, physiological, environmental, and instrument components.", ["recording metadata", "stacked plots", "recorded preprocessing log"], "Report observable amplitude and quality patterns without assigning diagnosis or significance.", ["academic QC analysis", "self-contained report"], "All operations applied in this run are recorded; inferential preprocessing and contrasts still require prespecification and validation."),
        ]
    if mode == "psd":
        methods = sorted(
            {
                value["method"]
                for value in details.values()
                if isinstance(value, dict) and isinstance(value.get("method"), str)
            }
        )
        method_text = ", ".join(methods) or "selected Spectrum method"
        return [
            common,
            _step("02-channel-typing", "Separate EEG, magnetometer, and gradiometer data", "The three channel families have different physical dimensions and noise floors.", ["MNE channel types"], "Compute each type independently.", ["type-specific arrays"], "No numerical averaging occurs across incompatible sensor units."),
            _step("03-spectrum", "Estimate power spectral density", "Welch averages overlapped periodograms; multitaper combines orthogonal tapers to control leakage and variance.", ["real samples", "fmin/fmax", f"method={method_text}"], "Use MNE compute_psd with the requested method and DC removal.", ["channel-by-frequency PSD"], "Spectral resolution, smoothing, and variance depend on method, recording length, and method parameters."),
            _step("04-units", "Convert SI power to readable physical units", "Power scales with the square of the amplitude conversion.", ["V²/Hz, T²/Hz, or (T/m)²/Hz"], "Convert to dB µV²/Hz, dB fT²/Hz, or dB (fT/cm)²/Hz.", ["unit-correct PSD curves", "channel median"], "A dB scale is logarithmic and cannot be read as linear amplitude."),
            _step("05-interpret", "Interpret peaks with controls", "Oscillatory, line-noise, movement, and device components may all create spectral peaks.", ["per-channel curves", "median curve", "bad-channel metadata"], "Report dominant frequencies while retaining artifact and preprocessing caveats.", ["PSD PNGs", "academic analysis"], "Condition contrasts, stationarity checks, and uncertainty are needed for inferential conclusions."),
        ]
    if mode == "evoked":
        return [
            common,
            _step("02-epoch", "Construct or load event-locked epochs", "Trials must share an event definition and time origin before averaging.", ["events/annotations", "tmin/tmax", "baseline", "rejection"], "Use loaded Epochs or derive them from Raw; preserve retained-trial and drop metadata.", ["event-locked epochs", "epoching provenance"], "Event coding and rejected trials can materially change the estimate."),
            _step("03-average", "Estimate the evoked response", "A time-domain average attenuates activity not phase-locked to the event.", ["retained epochs"], "Average samples within each channel; preserve nave.", ["Evoked sensor waveforms"], "Averaging does not establish that remaining deflections are neural or causal."),
            _step("04-spatial-summary", "Compute type-appropriate spatial summaries", "EEG GFP is spatial standard deviation; MEG field strength is conventionally summarized by RMS.", ["typed evoked channels"], "Plot channel butterflies with EEG GFP or MEG RMS and a channel-by-time image.", ["butterfly PNG", "evoked image PNG", "peak metrics"], "GFP/RMS quantifies global sensor strength but does not localize a generator."),
            _step("05-topography", "Gate topography on real geometry", "Topographic interpolation requires finite, distinct, non-collinear sensor coordinates.", ["channel locations", "evoked peaks"], "Call MNE joint plotting only for channel types that pass the geometry gate.", ["joint/topomap PNG when supported", "explicit skip note otherwise"], "Sensor topography is not equivalent to cortical source localization."),
        ]
    methods = sorted(
        {
            value["method"]
            for value in details.values()
            if isinstance(value, dict) and isinstance(value.get("method"), str)
        }
    )
    method_text = ", ".join(methods) or "selected TFR method"
    return [
        common,
        _step("02-epoch", "Construct or load event-locked epochs", "Time–frequency analysis requires repeated, time-aligned trials rather than an Evoked average.", ["Epochs or Raw plus events", "tmin/tmax", "baseline"], "Retain valid epochs and their event metadata.", ["trial×channel×time data"], "Averaging before TFR would discard induced trial-level power."),
        _step("03-time-frequency", "Compute trial-level time–frequency power", "Morlet wavelets and DPSS multitapers make different time–frequency smoothing tradeoffs controlled by cycles and bandwidth.", ["frequencies", "n_cycles", "decimation", f"method={method_text}"], "Use MNE Epochs.compute_tfr with output='power' and average only after trial-level power estimation.", ["channel×frequency×time power"], "Edge effects and method-dependent temporal/spectral resolution must be considered."),
        _step("04-baseline", "Normalize and separate sensor types", "The selected baseline mode determines the normalization formula and output unit; none retains the absolute logarithmic display-unit scale.", ["baseline interval", "baseline_mode", "EEG/mag/grad picks"], "Average channels within each type, apply the requested baseline formula when enabled, and retain its actual unit in the figure and metrics.", ["type-specific time–frequency matrices"], "Mean, ratio, log-ratio, percent, and z-score normalization are not interchangeable; a sensor mean can also hide focal or opposing channel effects."),
        _step("05-interpret", "Report descriptive time–frequency structure", "Power changes describe oscillatory energy, not phase locking, directionality, or anatomical source.", ["TFR matrices", "event time", "epoch metadata"], "Render real matrices and report peak time/frequency with methodological boundaries.", ["TFR PNGs", "academic analysis", "self-contained report"], "Statistical contrasts and multiple-comparison control are required for population claims."),
    ]


def _report_html(
    title: str,
    source: dict[str, Any],
    analysis: str,
    notes: list[str],
    metrics: list[dict[str, Any]],
) -> str:
    rows = "".join(
        f"<tr><th>{html.escape(metric['name'])}</th><td>{metric['value']:.6g}</td>"
        f"<td>{html.escape(metric['unit'])}</td></tr>"
        for metric in metrics
    )
    note_items = "".join(f"<li>{html.escape(note)}</li>" for note in notes) or "<li>None</li>"
    counts = ", ".join(f"{key}={value}" for key, value in source["channel_counts"].items())
    return (
        f"<h2>{html.escape(title)}</h2>"
        f"<p><strong>Source:</strong> {html.escape(source['filename'])} "
        f"({html.escape(source['kind'])}; SHA-256 <code>{source['sha256']}</code>)</p>"
        f"<p><strong>Sampling:</strong> {source['sampling_frequency_hz']:.6g} Hz; "
        f"<strong>channels:</strong> {html.escape(counts)}</p>"
        f"<p>{html.escape(analysis)}</p><h3>Metrics</h3><table>{rows}</table>"
        f"<h3>Notes and interpretation boundaries</h3><ul>{note_items}</ul>"
    )


def run_request(request: dict[str, Any], manifest_path: str | Path) -> dict[str, Any]:
    """Execute one validated MNE request and atomically write its success manifest."""

    if not isinstance(request, dict):
        raise ValueError("request JSON must contain an object")
    raw_parameters = request.get("parameters", {})
    if not isinstance(raw_parameters, dict):
        raise ValueError("request parameters must be an object")
    parameters = _normalize_parameters(raw_parameters)
    source_value = request.get("source_path", parameters.get("mne_file"))
    output_value = request.get("output_dir", parameters.get("artifact_directory"))
    if not isinstance(source_value, str) or not source_value.strip():
        raise ValueError("request source_path must be a non-empty string")
    if not isinstance(output_value, str) or not output_value.strip():
        raise ValueError("request output_dir must be a non-empty string")
    source_path = Path(source_value).expanduser().resolve()
    output_directory = Path(output_value).expanduser().resolve()
    manifest = Path(manifest_path).expanduser().resolve()
    if manifest == source_path:
        raise ValueError("manifest path must not overwrite the source file")
    if manifest.exists():
        manifest.unlink()
    if not source_path.is_file():
        raise FileNotFoundError(f"source file does not exist: {source_path}")
    requested_kind_value = request.get("source_kind", parameters.get("source_kind", "auto"))
    if not isinstance(requested_kind_value, str):
        raise ValueError("source_kind must be a string")
    requested_kind = requested_kind_value.strip().lower()
    mode_value = request.get("analysis_mode", parameters.get("analysis_mode"))
    mode = mode_value.strip().lower() if isinstance(mode_value, str) else mode_value
    if requested_kind not in SOURCE_KINDS:
        raise ValueError(f"source_kind must be one of {sorted(SOURCE_KINDS)}")
    if mode not in ANALYSIS_MODES:
        raise ValueError(f"analysis_mode must be one of {sorted(ANALYSIS_MODES)}")
    source_kind = _resolve_source_kind(source_path, requested_kind)
    allowed = {
        "raw_qc": {"raw"},
        "psd": {"raw", "epochs"},
        "evoked": {"raw", "epochs", "evoked"},
        "tfr": {"raw", "epochs"},
    }
    if source_kind not in allowed[mode]:
        raise ValueError(f"analysis mode {mode!r} does not accept {source_kind!r} sources")

    output_directory.mkdir(parents=True, exist_ok=True)
    manifest.parent.mkdir(parents=True, exist_ok=True)
    mne, np, plt = _optional_modules()
    _figure_style(plt)
    source_hash = _sha256(source_path)
    instance, notes, selection = _load_source(
        mne, source_path, source_kind, parameters
    )
    declared_bads = _add_declared_bads(instance, parameters)
    source = _source_metadata(instance, source_path, source_kind, source_hash, np)
    supported_count = sum(source["channel_counts"].values())
    if supported_count == 0:
        raise ValueError("source contains no EEG, magnetometer, or gradiometer channels")

    analysis_source = instance
    if source_kind == "epochs":
        analysis_source, selection, selection_note = _select_epochs_conditions(
            instance, parameters.get("event_id")
        )
        notes.append(selection_note)

    if mode == "raw_qc":
        analysis_instance = instance.copy()
        preprocessing = [
            "raw_qc displayed source samples as stored; reference/filter/notch/resample/SSP settings were not applied"
        ]
    else:
        apply_resample_now = not (source_kind == "raw" and mode in {"evoked", "tfr"})
        analysis_instance, preprocessing = _preprocess_instance(
            mne,
            analysis_source,
            parameters,
            apply_resample=apply_resample_now,
        )
    if declared_bads:
        preprocessing.insert(0, f"added declared bad channels={declared_bads}")
    if (
        (mode == "psd" and source_kind == "raw") or source_kind == "evoked"
    ) and _rejection_thresholds(parameters, set(instance.get_channel_types())):
        preprocessing.append(
            "epoch rejection thresholds were not applied because this analysis has no trial-level Epochs object"
        )

    derived: dict[str, Any] | None = None
    if mode in {"evoked", "tfr"}:
        if source_kind == "raw":
            analysis_instance, derived = _epochs_from_raw(
                mne, analysis_instance, source_path, parameters
            )
            selection = {
                "requested": parameters.get("event_id", "all"),
                "selected_conditions": list(analysis_instance.event_id),
                "selected_codes": sorted(set(int(code) for code in analysis_instance.event_id.values())),
                "available_event_id": {
                    name: int(code) for name, code in analysis_instance.event_id.items()
                },
                "n_epochs": len(analysis_instance),
            }
            notes.append(
                f"Raw→Epochs selection retained {len(analysis_instance)} epochs for "
                f"event_id {analysis_instance.event_id}."
            )
            if "resample_rate" in parameters:
                rate = _number(parameters, "resample_rate", 0.0, minimum=0.0)
                if rate > 0 and not math.isclose(rate, analysis_instance.info["sfreq"]):
                    analysis_instance.resample(rate, verbose="ERROR")
                    preprocessing.append(f"resampled derived epochs to {rate:g} Hz")
                    if derived is not None:
                        derived["resampled_sfreq_hz"] = rate
        if mode == "evoked" and source_kind != "evoked":
            analysis_instance = analysis_instance.average()
    notes.append(
        "Preprocessing operations: " + "; ".join(preprocessing)
        if preprocessing
        else "Preprocessing operations: none requested; source samples were analyzed as stored."
    )
    analyzed_types = analysis_instance.get_channel_types()
    source["analysis_sampling_frequency_hz"] = float(analysis_instance.info["sfreq"])
    source["analysis_channel_counts"] = {
        kind: analyzed_types.count(kind) for kind in CHANNEL_TYPES
    }
    source["analysis_bad_channels"] = list(analysis_instance.info["bads"])
    source["analysis_sensor_positions"] = {
        kind: _has_sensor_positions(analysis_instance, kind, np) for kind in CHANNEL_TYPES
    }

    title_value = request.get("title", f"MNE {mode} — {source_path.name}")
    if not isinstance(title_value, str) or not title_value.strip():
        raise ValueError("request title must be a non-empty string when supplied")
    title = title_value.strip()
    metrics = _base_metrics(analysis_instance)
    artifacts: list[dict[str, Any]] = []
    detail_summary: dict[str, Any] = {}
    selected_types = _selected_channel_types(parameters)

    with tempfile.TemporaryDirectory(prefix=".mne-worker-", dir=output_directory) as temporary:
        temporary_directory = Path(temporary)
        for channel_type in selected_types:
            if not _picks(analysis_instance, channel_type):
                continue
            if _has_sensor_positions(analysis_instance, channel_type, np):
                try:
                    fig, layout_analysis = _plot_sensor_layout(
                        mne, analysis_instance, channel_type, plt
                    )
                except (RuntimeError, ValueError) as error:
                    notes.append(
                        f"{channel_type} coordinates were present, but MNE could not render a "
                        f"sensor layout: {error}"
                    )
                else:
                    filename = f"sensor-layout-{channel_type}.png"
                    artifacts.append(
                        _save_figure(
                            fig,
                            temporary_directory,
                            output_directory,
                            filename,
                            title=f"{DISPLAY[channel_type]['name']} sensor layout",
                            kind="sensor_layout",
                            channel_type=channel_type,
                            unit="sensor coordinates",
                            analysis=layout_analysis,
                        )
                    )
                    plt.close(fig)
            else:
                notes.append(
                    f"No {channel_type} sensor-layout artifact was generated: valid sensor "
                    "coordinates are unavailable."
                )

        for channel_type in selected_types:
            if not _picks(analysis_instance, channel_type):
                continue
            if mode == "raw_qc":
                fig, details, new_metrics = _plot_raw(analysis_instance, channel_type, parameters, np, plt)
                filename = f"raw-qc-{channel_type}-stacked.png"
                artifact = _save_figure(
                    fig, temporary_directory, output_directory, filename,
                    title=f"{DISPLAY[channel_type]['name']} stacked raw traces",
                    kind="stacked_raw", channel_type=channel_type,
                    unit=DISPLAY[channel_type]["unit"], analysis=details["analysis"],
                )
                plt.close(fig)
                artifacts.append(artifact)
                metrics.extend(new_metrics)
                detail_summary[channel_type] = {key: value for key, value in details.items() if key != "analysis"}
            elif mode == "psd":
                fig, details, new_metrics = _plot_psd(analysis_instance, channel_type, parameters, np, plt)
                method_label = "Welch" if details["method"] == "welch" else "multitaper"
                filename = f"psd-{channel_type}-{details['method']}.png"
                artifact = _save_figure(
                    fig, temporary_directory, output_directory, filename,
                    title=f"{DISPLAY[channel_type]['name']} {method_label} PSD",
                    kind="psd", channel_type=channel_type,
                    unit=DISPLAY[channel_type]["psd_unit"], analysis=details["analysis"],
                )
                plt.close(fig)
                artifacts.append(artifact)
                metrics.extend(new_metrics)
                detail_summary[channel_type] = {key: value for key, value in details.items() if key != "analysis"}
            elif mode == "evoked":
                fig, butterfly_analysis, new_metrics = _plot_evoked_butterfly(analysis_instance, channel_type, np, plt)
                filename = f"evoked-{channel_type}-butterfly.png"
                artifacts.append(_save_figure(
                    fig, temporary_directory, output_directory, filename,
                    title=f"{DISPLAY[channel_type]['name']} evoked butterfly",
                    kind="evoked_butterfly", channel_type=channel_type,
                    unit=DISPLAY[channel_type]["unit"], analysis=butterfly_analysis,
                ))
                plt.close(fig)
                metrics.extend(new_metrics)

                fig, image_analysis = _plot_evoked_image(analysis_instance, channel_type, np, plt)
                filename = f"evoked-{channel_type}-image.png"
                artifacts.append(_save_figure(
                    fig, temporary_directory, output_directory, filename,
                    title=f"{DISPLAY[channel_type]['name']} evoked channel image",
                    kind="evoked_image", channel_type=channel_type,
                    unit=DISPLAY[channel_type]["unit"], analysis=image_analysis,
                ))
                plt.close(fig)

                if _has_sensor_positions(analysis_instance, channel_type, np):
                    try:
                        fig, joint_analysis = _plot_joint(analysis_instance, channel_type, plt)
                    except (RuntimeError, ValueError) as error:
                        notes.append(
                            f"{channel_type} sensor coordinates were present, but MNE joint/topomap "
                            f"rendering was not valid for this sensor definition: {error}"
                        )
                    else:
                        filename = f"evoked-{channel_type}-joint-topomap.png"
                        artifacts.append(_save_figure(
                            fig, temporary_directory, output_directory, filename,
                            title=f"{DISPLAY[channel_type]['name']} joint topographies",
                            kind="joint_topomap", channel_type=channel_type,
                            unit=DISPLAY[channel_type]["unit"], analysis=joint_analysis,
                        ))
                        plt.close(fig)
                else:
                    notes.append(
                        f"No {channel_type} joint/topomap was generated: the source lacks at least "
                        "three finite, distinct, non-collinear sensor positions."
                    )
            else:
                fig, tfr_analysis, new_metrics, details = _plot_tfr(
                    analysis_instance, channel_type, parameters, np, plt
                )
                method_label = "Morlet" if details["method"] == "morlet" else "multitaper"
                filename = f"tfr-{channel_type}-{details['method']}.png"
                unit = details["unit"]
                artifacts.append(_save_figure(
                    fig, temporary_directory, output_directory, filename,
                    title=f"{DISPLAY[channel_type]['name']} {method_label} TFR",
                    kind="tfr", channel_type=channel_type,
                    unit=unit, analysis=tfr_analysis,
                ))
                plt.close(fig)
                metrics.extend(new_metrics)
                detail_summary[channel_type] = details

        if not artifacts:
            raise ValueError("the selected analysis produced no valid scientific figures")

        type_counts = source["channel_counts"]
        present = [kind for kind in selected_types if type_counts[kind]]
        if mode == "raw_qc":
            analysis = (
                f"Real raw data were inspected separately for {', '.join(present)} at "
                f"{source['sampling_frequency_hz']:g} Hz. The stacked panels retain physical "
                "units and bad-channel markings; they support signal-quality review but not "
                "claims about neural sources, cognition, or group effects."
            )
        elif mode == "psd":
            psd_method = str(parameters.get("psd_method", "welch")).strip().lower()
            analysis = (
                f"{psd_method.capitalize()} spectra were estimated independently for {', '.join(present)}, preserving "
                "their different physical units. Channel curves and robust medians describe this "
                "recording; preprocessing choices, non-stationarity, artifacts, and inferential "
                "uncertainty must be addressed before comparing conditions or participants."
            )
        elif mode == "evoked":
            nave = int(analysis_instance.nave)
            analysis = (
                f"The event-locked estimate contains nave={nave}. EEG panels use GFP and MEG "
                "panels use RMS, alongside channel-resolved images. Joint topographies are included "
                "only where real sensor geometry passes validation; none of these sensor-space "
                "summaries alone constitutes source localization or statistical evidence."
            )
            metrics.append(_metric("Evoked nave", nave, "epochs"))
        else:
            tfr_method = str(parameters.get("tfr_method", "morlet")).strip().lower()
            analysis = (
                f"{tfr_method.capitalize()} power was estimated from {len(analysis_instance)} retained epochs, with "
                f"EEG, magnetometer, and gradiometer channels analyzed independently when present. "
                "The figures are descriptive sensor-space averages; condition contrasts, confidence "
                "intervals, edge-effect handling, and multiple-comparison correction remain required."
            )
            metrics.append(_metric("TFR retained epochs", len(analysis_instance), "epochs"))

        source["derived"] = derived
        source["selection"] = selection
        source["preprocessing"] = preprocessing
        report = mne.Report(title=title, image_format="png", verbose="ERROR")
        report.add_html(
            _report_html(title, source, analysis, notes, metrics),
            title="Scientific summary and provenance",
            section="Summary",
        )
        for artifact in artifacts:
            report.add_image(
                temporary_directory / artifact["filename"],
                title=artifact["title"],
                caption=artifact["analysis"],
                section=artifact["channel_type"].upper(),
            )
        report_filename = "mne-report.html"
        report_path = temporary_directory / report_filename
        report.save(report_path, overwrite=True, open_browser=False, verbose="ERROR")
        artifacts.append(
            {
                "title": "Self-contained MNE scientific report",
                "kind": "mne_report",
                "media_type": "text/html",
                "channel_type": "all",
                "unit": "",
                "path": str((output_directory / report_filename).resolve()),
                "filename": report_filename,
                "sha256": _sha256(report_path),
                "bytes": report_path.stat().st_size,
                "analysis": "Self-contained HTML report embedding the generated scientific figures, source identity, metrics, and interpretation boundaries.",
            }
        )

        scientific_artifacts = [
            _artifact_record(artifact, source, mode) for artifact in artifacts
        ]
        manifest_payload = {
            "title": title,
            "status": "success",
            "notes": "\n".join(notes),
            "metrics": metrics,
            "plots": [],
            "analysis": analysis,
            "steps": _steps(mode, source_kind, detail_summary),
            "provenance": {
                "worker": "nlabsim.mne_worker",
                "engine": "MNE-Python",
                "engine_version": mne.__version__,
                "analysis_mode": mode,
                "source_kind": source_kind,
                "source_sha256": source_hash,
                "request_sha256": _canonical_hash(request),
                "parameter_sha256": _canonical_hash(parameters),
                "preprocessing": json.dumps(preprocessing, ensure_ascii=False, separators=(",", ":")),
            },
            "artifacts": scientific_artifacts,
            "source": source,
        }
        json.dumps(manifest_payload, ensure_ascii=False, allow_nan=False)
        for artifact in artifacts:
            os.replace(
                temporary_directory / artifact["filename"],
                output_directory / artifact["filename"],
            )
        manifest_temporary = manifest.parent / f".{manifest.name}.tmp"
        with manifest_temporary.open("w", encoding="utf-8", newline="\n") as stream:
            json.dump(manifest_payload, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write("\n")
        os.replace(manifest_temporary, manifest)
    return manifest_payload


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run optional MNE EEG/MEG analysis")
    parser.add_argument("--request", required=True, help="Path to the request JSON file")
    parser.add_argument("--manifest", required=True, help="Path for the success manifest JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    request_path = Path(arguments.request).expanduser().resolve()
    manifest_path = Path(arguments.manifest).expanduser().resolve()
    try:
        if manifest_path == request_path:
            raise ValueError("manifest path must not overwrite the request file")
        if manifest_path.exists():
            manifest_path.unlink()
        with request_path.open("r", encoding="utf-8") as stream:
            request = json.load(stream)
        run_request(request, manifest_path)
    except Exception as error:
        print(f"MNE_WORKER_ERROR={type(error).__name__}: {error}", file=sys.stderr)
        return 1
    print(f"MNE_WORKER_MANIFEST={manifest_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
