from __future__ import annotations

from copy import deepcopy
import math
from typing import Any


Plot = dict[str, Any]

_KINDS = {"line", "scatter", "bar", "heatmap", "network"}


def _object(value: Any, context: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{context}必须是对象")
    return value


def _list(value: Any, context: str) -> list[Any]:
    if not isinstance(value, list):
        raise ValueError(f"{context}必须是列表")
    return value


def _string(value: Any, context: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{context}必须是字符串")
    return value


def _number(value: Any, context: str) -> float | int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{context}必须是数字")
    try:
        finite = math.isfinite(float(value))
    except OverflowError as error:
        raise ValueError(f"{context}必须是有限数字") from error
    if not finite:
        raise ValueError(f"{context}必须是有限数字")
    return value


def _fields(value: dict[str, Any], expected: set[str], context: str) -> None:
    if not all(isinstance(key, str) for key in value):
        raise ValueError(f"{context}字段名必须是字符串")
    actual = set(value)
    if actual != expected:
        missing = ", ".join(sorted(expected - actual)) or "无"
        extra = ", ".join(sorted(actual - expected)) or "无"
        raise ValueError(f"{context}字段无效；缺少：{missing}；多余：{extra}")


def _common(plot: dict[str, Any], kind: str, fields: set[str], context: str) -> None:
    _fields(plot, fields | {"kind", "title", "analysis"}, context)
    if plot["kind"] != kind:
        raise ValueError(f"{context}类型必须为 {kind}")
    _string(plot["title"], f"{context}标题")
    analysis = _string(plot["analysis"], f"{context}学术分析")
    if not analysis.strip():
        raise ValueError(f"{context}必须提供学术分析")


def _validate_line(plot: dict[str, Any], context: str) -> None:
    _common(plot, "line", {"x_label", "y_label", "unit", "series"}, context)
    _string(plot["x_label"], f"{context}横轴标签")
    _string(plot["y_label"], f"{context}纵轴标签")
    _string(plot["unit"], f"{context}纵轴单位")
    series = _list(plot["series"], f"{context}序列")
    if len(series) > 8:
        raise ValueError(f"{context}最多允许 8 条序列")
    for series_index, raw_series in enumerate(series, start=1):
        series_context = f"{context}第 {series_index} 条序列"
        item = _object(raw_series, series_context)
        _fields(item, {"name", "points"}, series_context)
        _string(item["name"], f"{series_context}名称")
        points = _list(item["points"], f"{series_context}数据点")
        if len(points) > 512:
            raise ValueError(f"{series_context}最多允许 512 个数据点")
        for point_index, raw_point in enumerate(points, start=1):
            point_context = f"{series_context}第 {point_index} 个数据点"
            point = _list(raw_point, point_context)
            if len(point) != 2:
                raise ValueError(f"{point_context}必须是 [x, y]")
            _number(point[0], f"{point_context}的 x")
            _number(point[1], f"{point_context}的 y")


def _validate_scatter(plot: dict[str, Any], context: str) -> None:
    line_payload = dict(plot)
    line_payload["kind"] = "line"
    _validate_line(line_payload, context)


def _validate_bar(plot: dict[str, Any], context: str) -> None:
    _common(plot, "bar", {"x_label", "y_label", "unit", "categories", "series"}, context)
    _string(plot["x_label"], f"{context}横轴标签")
    _string(plot["y_label"], f"{context}纵轴标签")
    _string(plot["unit"], f"{context}纵轴单位")
    categories = _list(plot["categories"], f"{context}分类")
    if len(categories) > 64:
        raise ValueError(f"{context}最多允许 64 个分类")
    for category_index, category in enumerate(categories, start=1):
        _string(category, f"{context}第 {category_index} 个分类标签")
    series = _list(plot["series"], f"{context}序列")
    if len(series) > 8:
        raise ValueError(f"{context}最多允许 8 条序列")
    for series_index, raw_series in enumerate(series, start=1):
        series_context = f"{context}第 {series_index} 条序列"
        item = _object(raw_series, series_context)
        _fields(item, {"name", "values"}, series_context)
        _string(item["name"], f"{series_context}名称")
        values = _list(item["values"], f"{series_context}数值")
        if len(values) != len(categories):
            raise ValueError(f"{series_context}数值数量必须与分类数量一致")
        for value_index, value in enumerate(values, start=1):
            _number(value, f"{series_context}第 {value_index} 个数值")


def _validate_heatmap(plot: dict[str, Any], context: str) -> None:
    required = {
        "kind",
        "title",
        "analysis",
        "x_label",
        "y_label",
        "value_label",
        "unit",
        "column_labels",
        "row_labels",
        "values",
    }
    optional = {"scale", "vmin", "vmax"}
    actual = set(plot)
    if not required <= actual or actual - required - optional:
        missing = ", ".join(sorted(required - actual)) or "无"
        extra = ", ".join(sorted(actual - required - optional)) or "无"
        raise ValueError(f"{context}字段无效；缺少：{missing}；多余：{extra}")
    if plot["kind"] != "heatmap":
        raise ValueError(f"{context}类型必须为 heatmap")
    _string(plot["title"], f"{context}标题")
    analysis = _string(plot["analysis"], f"{context}学术分析")
    if not analysis.strip():
        raise ValueError(f"{context}必须提供学术分析")
    _string(plot["x_label"], f"{context}横轴标签")
    _string(plot["y_label"], f"{context}纵轴标签")
    _string(plot["value_label"], f"{context}数值标签")
    _string(plot["unit"], f"{context}数值单位")
    column_labels = _list(plot["column_labels"], f"{context}列标签")
    row_labels = _list(plot["row_labels"], f"{context}行标签")
    if len(column_labels) > 64 or len(row_labels) > 64:
        raise ValueError(f"{context}矩阵最多允许 64 行和 64 列")
    for column_index, label in enumerate(column_labels, start=1):
        _string(label, f"{context}第 {column_index} 个列标签")
    for row_index, label in enumerate(row_labels, start=1):
        _string(label, f"{context}第 {row_index} 个行标签")
    values = _list(plot["values"], f"{context}矩阵")
    if len(values) != len(row_labels):
        raise ValueError(f"{context}矩阵行数必须与行标签数量一致")
    for row_index, raw_row in enumerate(values, start=1):
        row_context = f"{context}矩阵第 {row_index} 行"
        row = _list(raw_row, row_context)
        if len(row) != len(column_labels):
            raise ValueError(f"{row_context}列数必须与列标签数量一致")
        for column_index, value in enumerate(row, start=1):
            _number(value, f"{row_context}第 {column_index} 个数值")
    scale = plot.get("scale")
    if scale is not None and scale not in {"sequential", "diverging"}:
        raise ValueError(f"{context}色标类型必须为 sequential 或 diverging")
    vmin = plot.get("vmin")
    vmax = plot.get("vmax")
    if (vmin is None) != (vmax is None):
        raise ValueError(f"{context}必须同时提供 vmin 与 vmax")
    if vmin is not None and vmax is not None:
        lower = float(_number(vmin, f"{context} vmin"))
        upper = float(_number(vmax, f"{context} vmax"))
        if lower >= upper:
            raise ValueError(f"{context} vmin 必须小于 vmax")
        if scale == "diverging" and not lower < 0 < upper:
            raise ValueError(f"{context}发散色标必须跨越零点")


def _validate_network(plot: dict[str, Any], context: str) -> None:
    _common(plot, "network", {"node_label", "edge_label", "unit", "nodes", "edges"}, context)
    _string(plot["node_label"], f"{context}节点标签")
    _string(plot["edge_label"], f"{context}边标签")
    _string(plot["unit"], f"{context}边权单位")
    nodes = _list(plot["nodes"], f"{context}节点")
    if len(nodes) > 64:
        raise ValueError(f"{context}最多允许 64 个节点")
    node_ids: set[str] = set()
    for node_index, raw_node in enumerate(nodes, start=1):
        node_context = f"{context}第 {node_index} 个节点"
        node = _object(raw_node, node_context)
        _fields(node, {"id", "label"}, node_context)
        node_id = _string(node["id"], f"{node_context} id")
        _string(node["label"], f"{node_context}标签")
        if node_id in node_ids:
            raise ValueError(f"{context}节点 id 必须唯一：{node_id}")
        node_ids.add(node_id)
    edges = _list(plot["edges"], f"{context}边")
    if len(edges) > 256:
        raise ValueError(f"{context}最多允许 256 条边")
    for edge_index, raw_edge in enumerate(edges, start=1):
        edge_context = f"{context}第 {edge_index} 条边"
        edge = _object(raw_edge, edge_context)
        _fields(edge, {"source", "target", "weight"}, edge_context)
        source = _string(edge["source"], f"{edge_context}起点")
        target = _string(edge["target"], f"{edge_context}终点")
        if source not in node_ids or target not in node_ids:
            raise ValueError(f"{edge_context}必须引用已有节点")
        _number(edge["weight"], f"{edge_context}权重")


def validate_plots(value: Any) -> list[Plot]:
    """Validate JSON-compatible plot payloads and return an independent copy."""

    plots = _list(value, "plots")
    if len(plots) > 8:
        raise ValueError("每条实验记录最多允许 8 个结果图")
    validators = {
        "line": _validate_line,
        "scatter": _validate_scatter,
        "bar": _validate_bar,
        "heatmap": _validate_heatmap,
        "network": _validate_network,
    }
    for index, raw_plot in enumerate(plots, start=1):
        context = f"第 {index} 个图"
        plot = _object(raw_plot, context)
        kind = plot.get("kind")
        if not isinstance(kind, str) or kind not in _KINDS:
            raise ValueError(f"{context}类型必须是 line、scatter、bar、heatmap 或 network")
        validators[kind](plot, context)
    return deepcopy(plots)


def line_plot(
    title: str,
    x_label: str,
    y_label: str,
    unit: str,
    series: list[dict[str, Any]],
    analysis: str,
) -> Plot:
    payload: Plot = {
        "kind": "line",
        "title": title,
        "x_label": x_label,
        "y_label": y_label,
        "unit": unit,
        "series": series,
        "analysis": analysis,
    }
    return validate_plots([payload])[0]


def scatter_plot(
    title: str,
    x_label: str,
    y_label: str,
    unit: str,
    series: list[dict[str, Any]],
    analysis: str,
) -> Plot:
    payload: Plot = {
        "kind": "scatter",
        "title": title,
        "x_label": x_label,
        "y_label": y_label,
        "unit": unit,
        "series": series,
        "analysis": analysis,
    }
    return validate_plots([payload])[0]


def bar_plot(
    title: str,
    x_label: str,
    y_label: str,
    unit: str,
    categories: list[str],
    series: list[dict[str, Any]],
    analysis: str,
) -> Plot:
    payload: Plot = {
        "kind": "bar",
        "title": title,
        "x_label": x_label,
        "y_label": y_label,
        "unit": unit,
        "categories": categories,
        "series": series,
        "analysis": analysis,
    }
    return validate_plots([payload])[0]


def heatmap_plot(
    title: str,
    x_label: str,
    y_label: str,
    value_label: str,
    unit: str,
    column_labels: list[str],
    row_labels: list[str],
    values: list[list[float | int]],
    analysis: str,
    *,
    scale: str | None = None,
    vmin: float | None = None,
    vmax: float | None = None,
) -> Plot:
    payload: Plot = {
        "kind": "heatmap",
        "title": title,
        "x_label": x_label,
        "y_label": y_label,
        "value_label": value_label,
        "unit": unit,
        "column_labels": column_labels,
        "row_labels": row_labels,
        "values": values,
        "analysis": analysis,
    }
    if scale is not None:
        payload["scale"] = scale
    if vmin is not None or vmax is not None:
        payload["vmin"] = vmin
        payload["vmax"] = vmax
    return validate_plots([payload])[0]


def network_plot(
    title: str,
    node_label: str,
    edge_label: str,
    unit: str,
    nodes: list[dict[str, str]],
    edges: list[dict[str, Any]],
    analysis: str,
) -> Plot:
    payload: Plot = {
        "kind": "network",
        "title": title,
        "node_label": node_label,
        "edge_label": edge_label,
        "unit": unit,
        "nodes": nodes,
        "edges": edges,
        "analysis": analysis,
    }
    return validate_plots([payload])[0]
