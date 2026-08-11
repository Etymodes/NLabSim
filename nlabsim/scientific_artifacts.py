from __future__ import annotations

from copy import deepcopy
import hashlib
import math
from pathlib import Path
import re
from typing import Any


Artifact = dict[str, Any]

ARTIFACT_KINDS = frozenset(
    {
        "analysis_request",
        "mne_report",
        "raw_stacked",
        "sensor_layout",
        "psd",
        "evoked_butterfly",
        "evoked_image",
        "topomap",
        "tfr",
        "source",
    }
)

SUPPORTED_MIME_TYPES = frozenset(
    {
        "application/gzip",
        "application/json",
        "application/nifti",
        "application/octet-stream",
        "application/pdf",
        "application/x-fif",
        "application/x-hdf5",
        "application/x-nifti",
        "image/png",
        "image/svg+xml",
        "text/csv",
        "text/html",
    }
)

_TOP_FIELDS = {
    "id",
    "step_id",
    "kind",
    "title",
    "path",
    "sha256",
    "mime_type",
    "analysis",
    "source",
    "metadata",
}
_SOURCE_FIELDS = {"path", "sha256", "object_type"}
_HASH = re.compile(r"[0-9a-fA-F]{64}\Z")
_MAX_STRING_LENGTH = 16_384
_MAX_LIST_LENGTH = 512
_MAX_MAP_LENGTH = 128


def _fields(value: dict[str, Any], expected: set[str], context: str) -> None:
    if not all(isinstance(key, str) for key in value):
        raise ValueError(f"{context}字段名必须是字符串")
    actual = set(value)
    if actual != expected:
        missing = ", ".join(sorted(expected - actual)) or "无"
        extra = ", ".join(sorted(actual - expected)) or "无"
        raise ValueError(f"{context}字段无效；缺少：{missing}；多余：{extra}")


def _string(value: Any, context: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{context}必须是非空字符串")
    if len(value) > _MAX_STRING_LENGTH:
        raise ValueError(f"{context}字符串过长")
    return value


def _hash_string(value: Any, context: str) -> str:
    digest = _string(value, context)
    if _HASH.fullmatch(digest) is None:
        raise ValueError(f"{context}必须是 64 位十六进制 SHA-256")
    return digest


def _scalar(value: Any, context: str) -> None:
    if value is None or isinstance(value, bool):
        return
    if isinstance(value, str):
        _string(value, context)
        return
    if isinstance(value, int):
        try:
            finite = math.isfinite(float(value))
        except OverflowError as error:
            raise ValueError(f"{context}数字超出安全范围") from error
        if not finite:
            raise ValueError(f"{context}必须是有限数字")
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"{context}必须是有限数字")
        return
    raise ValueError(f"{context}必须是 JSON 标量")


def _metadata(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError("metadata 必须是对象")
    if len(value) > _MAX_MAP_LENGTH:
        raise ValueError(f"metadata 最多允许 {_MAX_MAP_LENGTH} 个字段")
    for raw_key, item in value.items():
        key = _string(raw_key, "metadata 字段名")
        context = f"metadata.{key}"
        if key == "channel_counts":
            _channel_counts(item)
        elif key == "bads":
            _bads(item)
        elif isinstance(item, list):
            _scalar_list(item, context)
        elif isinstance(item, dict):
            _scalar_map(item, context)
        else:
            _scalar(item, context)
    return value


def _channel_counts(value: Any) -> None:
    if not isinstance(value, dict):
        raise ValueError("metadata.channel_counts 必须是对象")
    if len(value) > _MAX_MAP_LENGTH:
        raise ValueError("metadata.channel_counts 字段过多")
    for raw_name, count in value.items():
        name = _string(raw_name, "metadata.channel_counts 通道类型")
        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            raise ValueError(f"metadata.channel_counts.{name} 必须是非负整数")


def _bads(value: Any) -> None:
    if not isinstance(value, list):
        raise ValueError("metadata.bads 必须是列表")
    if len(value) > _MAX_LIST_LENGTH:
        raise ValueError(f"metadata.bads 最多允许 {_MAX_LIST_LENGTH} 项")
    names = [_string(name, "metadata.bads 通道名") for name in value]
    if len(names) != len(set(names)):
        raise ValueError("metadata.bads 通道名不能重复")


def _scalar_list(value: list[Any], context: str) -> None:
    if len(value) > _MAX_LIST_LENGTH:
        raise ValueError(f"{context}列表过长")
    for index, item in enumerate(value):
        _scalar(item, f"{context}[{index}]")


def _scalar_map(value: dict[Any, Any], context: str) -> None:
    if len(value) > _MAX_MAP_LENGTH:
        raise ValueError(f"{context}对象字段过多")
    for raw_key, item in value.items():
        key = _string(raw_key, f"{context}字段名")
        _scalar(item, f"{context}.{key}")


def validate_artifact(value: Any) -> Artifact:
    """Validate one file-backed artifact manifest and return an independent copy."""

    if not isinstance(value, dict):
        raise ValueError("artifact 必须是对象")
    _fields(value, _TOP_FIELDS, "artifact")
    for field in ("id", "step_id", "title", "path", "analysis"):
        _string(value[field], f"artifact.{field}")

    kind = _string(value["kind"], "artifact.kind")
    if kind not in ARTIFACT_KINDS:
        raise ValueError(f"artifact.kind 不受支持：{kind}")
    _hash_string(value["sha256"], "artifact.sha256")

    mime_type = _string(value["mime_type"], "artifact.mime_type")
    if mime_type not in SUPPORTED_MIME_TYPES:
        raise ValueError(f"artifact.mime_type 不受支持：{mime_type}")

    source = value["source"]
    if not isinstance(source, dict):
        raise ValueError("artifact.source 必须是对象")
    _fields(source, _SOURCE_FIELDS, "artifact.source")
    _string(source["path"], "artifact.source.path")
    _hash_string(source["sha256"], "artifact.source.sha256")
    _string(source["object_type"], "artifact.source.object_type")
    _metadata(value["metadata"])
    return deepcopy(value)


def validate_artifacts(value: Any) -> list[Artifact]:
    """Validate a JSON-compatible artifact list and return an independent copy."""

    if not isinstance(value, list):
        raise ValueError("artifacts 必须是列表")
    return [validate_artifact(item) for item in value]


def _file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _tree_entries(root: Path) -> list[tuple[str, str, Path]]:
    entries: list[tuple[str, str, Path]] = []

    def visit(directory: Path) -> None:
        for path in sorted(directory.iterdir(), key=lambda item: item.name):
            if path.is_symlink():
                raise ValueError(f"制品路径不允许符号链接：{path}")
            relative = path.relative_to(root).as_posix()
            if path.is_dir():
                entries.append(("directory", relative, path))
                visit(path)
            elif path.is_file():
                entries.append(("file", relative, path))
            else:
                raise ValueError(f"制品树只允许普通文件和目录：{path}")

    visit(root)
    return entries


def hash_path(path: str | Path) -> str:
    """Hash a file or a directory tree deterministically; reject all symlinks."""

    target = Path(path)
    if target.is_symlink():
        raise ValueError(f"制品路径不允许符号链接：{target}")
    if not target.exists():
        raise FileNotFoundError(target)
    if target.is_file():
        return _file_hash(target)
    if not target.is_dir():
        raise ValueError(f"制品路径必须是普通文件或目录：{target}")

    digest = hashlib.sha256(b"nlabsim-directory-v1\0")
    for entry_type, relative, entry in _tree_entries(target):
        digest.update(entry_type.encode("ascii"))
        digest.update(b"\0")
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        if entry_type == "file":
            digest.update(bytes.fromhex(_file_hash(entry)))
    return digest.hexdigest()


def verify_artifact(value: Any, base_dir: str | Path | None = None) -> dict[str, str]:
    """Validate and verify one artifact path, returning a non-throwing status."""

    try:
        artifact = validate_artifact(value)
    except ValueError:
        raw = value if isinstance(value, dict) else {}
        return {
            "status": "invalid",
            "path": raw.get("path", "") if isinstance(raw.get("path", ""), str) else "",
            "expected_sha256": (
                raw.get("sha256", "") if isinstance(raw.get("sha256", ""), str) else ""
            ),
            "actual_sha256": "",
        }

    path = Path(artifact["path"])
    if not path.is_absolute() and base_dir is not None:
        path = Path(base_dir) / path
    expected = artifact["sha256"]
    try:
        actual = hash_path(path)
    except FileNotFoundError:
        status, actual = "missing", ""
    except (OSError, ValueError):
        status, actual = "invalid", ""
    else:
        status = "verified" if actual.lower() == expected.lower() else "hash_mismatch"
    return {
        "status": status,
        "path": artifact["path"],
        "expected_sha256": expected,
        "actual_sha256": actual,
    }
