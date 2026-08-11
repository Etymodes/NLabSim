from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import math
from typing import Any
from uuid import uuid4

from .catalog import project_templates


SCHEMA_VERSION = 1


def default_state() -> dict[str, Any]:
    return {"schema_version": SCHEMA_VERSION, "projects": project_templates()}


def _validated_metrics(metrics: Any) -> list[dict[str, Any]]:
    if not isinstance(metrics, list):
        raise ValueError("metrics 必须是列表")
    validated: list[dict[str, Any]] = []
    for metric in metrics:
        value = metric.get("value") if isinstance(metric, dict) else None
        if (
            not isinstance(metric, dict)
            or not isinstance(metric.get("name"), str)
            or not metric["name"].strip()
            or not isinstance(metric.get("unit"), str)
            or isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(float(value))
        ):
            raise ValueError("指标结构无效")
        validated.append(deepcopy(metric))
    return validated


def validate_state(state: Any) -> dict[str, Any]:
    if not isinstance(state, dict):
        raise ValueError("根数据必须是对象")
    if state.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("不支持的数据版本")
    projects = state.get("projects")
    if not isinstance(projects, list):
        raise ValueError("projects 必须是列表")
    seen: set[str] = set()
    seen_records: set[str] = set()
    for project in projects:
        if not isinstance(project, dict):
            raise ValueError("项目必须是对象")
        project_id = project.get("id")
        if not isinstance(project_id, str) or not project_id or project_id in seen:
            raise ValueError("项目 id 缺失或重复")
        seen.add(project_id)
        for key in ("name", "engine", "status", "summary", "source_path"):
            if not isinstance(project.get(key), str):
                raise ValueError(f"项目字段 {key} 无效")
        if not isinstance(project.get("parameters"), list):
            raise ValueError("parameters 必须是列表")
        if not isinstance(project.get("records"), list):
            raise ValueError("records 必须是列表")
        parameter_names: set[str] = set()
        for parameter in project["parameters"]:
            if not isinstance(parameter, dict) or not all(
                isinstance(parameter.get(key), str) for key in ("name", "value", "unit")
            ):
                raise ValueError("参数结构无效")
            parameter_name = parameter["name"].strip()
            if not parameter_name or parameter_name in parameter_names:
                raise ValueError("参数名缺失或重复")
            parameter_names.add(parameter_name)
        for record in project["records"]:
            if not isinstance(record, dict) or not all(
                isinstance(record.get(key), str)
                for key in ("id", "created_at", "title", "status", "notes")
            ):
                raise ValueError("实验记录结构无效")
            if not record["id"] or record["id"] in seen_records:
                raise ValueError("实验记录 id 缺失或重复")
            seen_records.add(record["id"])
            _validated_metrics(record.get("metrics"))
    return state


def merge_missing_catalog_projects(state: dict[str, Any]) -> dict[str, Any]:
    merged = deepcopy(validate_state(state))
    existing = {project["id"]: project for project in merged["projects"]}
    for template in project_templates():
        project = existing.get(template["id"])
        if project is None:
            merged["projects"].append(template)
            existing[template["id"]] = template
            continue
        for key in ("name", "engine", "status", "summary"):
            project[key] = template[key]
        if not project["source_path"]:
            project["source_path"] = template["source_path"]
        parameter_names = {parameter["name"] for parameter in project["parameters"]}
        project["parameters"].extend(
            deepcopy(parameter)
            for parameter in template["parameters"]
            if parameter["name"] not in parameter_names
        )
    return validate_state(merged)


def copy_state(state: dict[str, Any]) -> dict[str, Any]:
    return deepcopy(validate_state(state))


def find_project(state: dict[str, Any], project_id: str) -> dict[str, Any]:
    for project in validate_state(state)["projects"]:
        if project["id"] == project_id:
            return project
    raise KeyError(project_id)


def ordered_records(project: dict[str, Any]) -> list[dict[str, Any]]:
    return sorted(project["records"], key=lambda item: (item["created_at"], item["id"]))


def update_parameter(
    state: dict[str, Any], project_id: str, name: str, value: str, unit: str
) -> None:
    clean_name = name.strip()
    if not clean_name:
        raise ValueError("参数名不能为空")
    project = find_project(state, project_id)
    for parameter in project["parameters"]:
        if parameter["name"] == clean_name:
            parameter["value"] = value.strip()
            parameter["unit"] = unit.strip()
            return
    project["parameters"].append(
        {"name": clean_name, "value": value.strip(), "unit": unit.strip()}
    )


def add_record(
    state: dict[str, Any],
    project_id: str,
    title: str,
    status: str,
    notes: str,
    metrics: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    clean_title = title.strip()
    if not clean_title:
        raise ValueError("记录标题不能为空")
    record = {
        "id": str(uuid4()),
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "title": clean_title,
        "status": status.strip() or "记录",
        "notes": notes.strip(),
        "metrics": _validated_metrics(metrics or []),
    }
    find_project(state, project_id)["records"].append(record)
    return record


def metric_series(
    project: dict[str, Any], metric_name: str, unit: str | None = None
) -> list[tuple[str, float, str]]:
    points: list[tuple[str, float, str]] = []
    for record in ordered_records(project):
        for metric in record.get("metrics", []):
            if metric.get("name") == metric_name and (unit is None or metric.get("unit") == unit):
                points.append((record["title"], float(metric["value"]), str(metric["unit"])))
                break
    return points
