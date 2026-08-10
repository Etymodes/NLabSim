from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4


SCHEMA_VERSION = 1


def default_state() -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "projects": [
            {
                "id": "microbubble-dual-frequency",
                "name": "多微泡双频超声散射",
                "engine": "MATLAB R2026a",
                "status": "活动",
                "summary": "分析黏弹性组织中气泡相互作用对双频超声散射声场的影响。",
                "source_path": "Documents\\DGroup_Ultrasound\\01_microbubble\\mmc1",
                "parameters": [
                    {"name": "R0", "value": "3", "unit": "μm"},
                    {"name": "f1", "value": "5", "unit": "MHz"},
                    {"name": "f2", "value": "0.6", "unit": "MHz"},
                    {"name": "p1", "value": "5000", "unit": "Pa"},
                    {"name": "p2", "value": "5000", "unit": "Pa"},
                    {"name": "G", "value": "20", "unit": "kPa"},
                    {"name": "D", "value": "60", "unit": "μm"},
                ],
                "records": [
                    {
                        "id": "microbubble-smoke-2-cycles",
                        "created_at": "2026-08-09T00:00:00+00:00",
                        "title": "双泡 2 高频周期冒烟测试",
                        "status": "PASS",
                        "notes": "函数解析正确；双泡完全对称；结果有限且半径保持为正。",
                        "metrics": [
                            {"name": "高频周期", "value": 2.0, "unit": "cycles"},
                            {"name": "相互作用信号", "value": 0.761270114, "unit": "nm"},
                            {"name": "最大半径", "value": 3.03441863, "unit": "μm"},
                            {"name": "运行时间", "value": 0.124093, "unit": "s"},
                        ],
                    },
                    {
                        "id": "microbubble-convergence-20-cycles",
                        "created_at": "2026-08-09T00:01:00+00:00",
                        "title": "20 高频周期三档收敛验收",
                        "status": "PASS",
                        "notes": "覆盖 2.4 个低频周期；旧容差与收紧容差一致；半步长变化远小于相互作用信号。",
                        "metrics": [
                            {"name": "高频周期", "value": 20.0, "unit": "cycles"},
                            {"name": "相互作用信号", "value": 10.7716616431, "unit": "nm"},
                            {"name": "最大半径", "value": 3.04269972635, "unit": "μm"},
                            {"name": "运行时间", "value": 1.163923, "unit": "s"},
                        ],
                    },
                ],
            },
            {
                "id": "kwave-1-4-1",
                "name": "k-Wave 1.4.1",
                "engine": "MATLAB / k-Wave",
                "status": "待接入",
                "summary": "声传播与声场仿真项目占位。",
                "source_path": "Documents\\DGroup_Ultrasound\\02_kwave_1.4.1",
                "parameters": [],
                "records": [],
            },
            {
                "id": "proteus-kwave-1-3",
                "name": "Proteus-kWave 1.3",
                "engine": "MATLAB / Proteus-kWave",
                "status": "待接入",
                "summary": "Proteus-kWave 仿真项目占位。",
                "source_path": "Documents\\DGroup_Ultrasound\\03_proteus_kwave_1.3",
                "parameters": [],
                "records": [],
            },
        ],
    }


def validate_state(state: Any) -> dict[str, Any]:
    if not isinstance(state, dict):
        raise ValueError("根数据必须是对象")
    if state.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("不支持的数据版本")
    projects = state.get("projects")
    if not isinstance(projects, list):
        raise ValueError("projects 必须是列表")
    seen: set[str] = set()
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
        for parameter in project["parameters"]:
            if not isinstance(parameter, dict) or not all(
                isinstance(parameter.get(key), str) for key in ("name", "value", "unit")
            ):
                raise ValueError("参数结构无效")
        for record in project["records"]:
            if not isinstance(record, dict) or not all(
                isinstance(record.get(key), str)
                for key in ("id", "created_at", "title", "status", "notes")
            ):
                raise ValueError("实验记录结构无效")
            metrics = record.get("metrics")
            if not isinstance(metrics, list):
                raise ValueError("metrics 必须是列表")
            for metric in metrics:
                if (
                    not isinstance(metric, dict)
                    or not isinstance(metric.get("name"), str)
                    or not isinstance(metric.get("unit"), str)
                    or not isinstance(metric.get("value"), (int, float))
                ):
                    raise ValueError("指标结构无效")
    return state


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
    state: dict[str, Any], project_id: str, title: str, status: str, notes: str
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
        "metrics": [],
    }
    find_project(state, project_id)["records"].append(record)
    return record


def metric_series(project: dict[str, Any], metric_name: str) -> list[tuple[str, float, str]]:
    points: list[tuple[str, float, str]] = []
    for record in ordered_records(project):
        for metric in record.get("metrics", []):
            if metric.get("name") == metric_name:
                points.append((record["title"], float(metric["value"]), str(metric["unit"])))
                break
    return points
