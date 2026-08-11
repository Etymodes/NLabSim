from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter, QPainterPath, QPen
from PySide6.QtSvg import QSvgGenerator
from PySide6.QtWidgets import QWidget

from .plots import validate_plots


_COLORS = (
    QColor("#1769aa"),
    QColor("#d1495b"),
    QColor("#2a9d8f"),
    QColor("#f4a261"),
    QColor("#6f4e9c"),
    QColor("#7a8b3a"),
    QColor("#0081a7"),
    QColor("#c8553d"),
)
_TEXT = QColor("#17212b")
_MUTED = QColor("#60717e")
_GRID = QColor("#dce4ea")


def _finite_range(values: list[float], *, include_zero: bool = False) -> tuple[float, float]:
    lower = min(values)
    upper = max(values)
    if include_zero:
        lower = min(lower, 0.0)
        upper = max(upper, 0.0)
    if math.isclose(lower, upper, rel_tol=0.0, abs_tol=1e-15):
        padding = max(abs(lower) * 0.05, 1.0)
        lower -= padding
        upper += padding
    return lower, upper


def _number_text(value: float) -> str:
    return f"{value:.4g}"


def _elided(painter: QPainter, text: str, width: float) -> str:
    return QFontMetricsF(painter.font()).elidedText(
        text,
        Qt.TextElideMode.ElideRight,
        max(1, int(width)),
    )


def _label_with_unit(label: str, unit: str) -> str:
    return f"{label} ({unit})" if unit else label


class PlotCanvas(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._plot: dict[str, Any] | None = None
        self.setMinimumSize(420, 280)

    def set_plot(self, plot: dict[str, Any] | None) -> None:
        self._plot = None if plot is None else validate_plots([plot])[0]
        self.update()

    def paintEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        painter = QPainter(self)
        self._render(painter, QRectF(self.rect()))

    def export_png(self, destination: Path, width: int = 1600, height: int = 1000) -> None:
        width, height = self._export_size(width, height)
        path = Path(destination)
        path.parent.mkdir(parents=True, exist_ok=True)
        image = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(QColor("white"))
        painter = QPainter(image)
        self._render(painter, QRectF(0, 0, width, height))
        painter.end()
        if not image.save(str(path), "PNG") or not path.exists() or path.stat().st_size == 0:
            raise OSError(f"无法导出 PNG：{path}")

    def export_svg(self, destination: Path, width: int = 1600, height: int = 1000) -> None:
        width, height = self._export_size(width, height)
        path = Path(destination)
        path.parent.mkdir(parents=True, exist_ok=True)
        generator = QSvgGenerator()
        generator.setFileName(str(path))
        generator.setSize(QSize(width, height))
        generator.setViewBox(QRect(0, 0, width, height))
        generator.setTitle(self._plot["title"] if self._plot else "NLabSim Plot")
        generator.setDescription("NLabSim Qt plot export")
        painter = QPainter(generator)
        if not painter.isActive():
            raise OSError(f"无法创建 SVG：{path}")
        self._render(painter, QRectF(0, 0, width, height))
        painter.end()
        if not path.exists() or path.stat().st_size == 0:
            raise OSError(f"无法导出 SVG：{path}")

    @staticmethod
    def _export_size(width: int, height: int) -> tuple[int, int]:
        if (
            isinstance(width, bool)
            or isinstance(height, bool)
            or not isinstance(width, int)
            or not isinstance(height, int)
            or width <= 0
            or height <= 0
        ):
            raise ValueError("导出宽度和高度必须是正整数")
        return width, height

    def _render(self, painter: QPainter, target: QRectF) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        painter.fillRect(target, QColor("white"))
        painter.setPen(_TEXT)
        if self._plot is None:
            painter.drawText(target, Qt.AlignmentFlag.AlignCenter, "尚无可视化结果")
            return

        body_font = QFont(painter.font())
        title_font = QFont(body_font)
        title_font.setBold(True)
        title_font.setPointSizeF(max(12.0, title_font.pointSizeF() + 2.0))
        painter.setFont(title_font)
        title_rect = QRectF(target.left() + 18, target.top() + 10, target.width() - 36, 34)
        painter.drawText(
            title_rect,
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
            _elided(painter, self._plot["title"], title_rect.width()),
        )
        painter.setFont(body_font)
        body = target.adjusted(12, 52, -12, -12)
        if body.width() < 320 or body.height() < 190:
            painter.drawText(body, Qt.AlignmentFlag.AlignCenter, "绘图区过小")
            return

        kind = self._plot["kind"]
        if kind == "line":
            self._draw_line_or_scatter(painter, body, self._plot, connect=True)
        elif kind == "scatter":
            self._draw_line_or_scatter(painter, body, self._plot, connect=False)
        elif kind == "bar":
            self._draw_bar(painter, body, self._plot)
        elif kind == "heatmap":
            self._draw_heatmap(painter, body, self._plot)
        elif kind == "network":
            self._draw_network(painter, body, self._plot)

    @staticmethod
    def _plot_area(body: QRectF, *, left: float = 76, right: float = 176, bottom: float = 68) -> QRectF:
        return body.adjusted(left, 12, -right, -bottom)

    def _draw_axes(
        self,
        painter: QPainter,
        area: QRectF,
        x_range: tuple[float, float],
        y_range: tuple[float, float],
        x_label: str,
        y_label: str,
        unit: str,
    ) -> None:
        x_min, x_max = x_range
        y_min, y_max = y_range
        painter.setPen(QPen(_GRID, 1))
        for index in range(6):
            fraction = index / 5.0
            x = area.left() + fraction * area.width()
            y = area.bottom() - fraction * area.height()
            painter.drawLine(QPointF(x, area.top()), QPointF(x, area.bottom()))
            painter.drawLine(QPointF(area.left(), y), QPointF(area.right(), y))
            painter.setPen(_MUTED)
            x_value = x_min + fraction * (x_max - x_min)
            y_value = y_min + fraction * (y_max - y_min)
            painter.drawText(
                QRectF(x - 44, area.bottom() + 5, 88, 20),
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
                _number_text(x_value),
            )
            painter.drawText(
                QRectF(area.left() - 66, y - 10, 58, 20),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                _number_text(y_value),
            )
            painter.setPen(QPen(_GRID, 1))
        painter.setPen(QPen(_TEXT, 1.2))
        painter.drawRect(area)
        painter.drawText(
            QRectF(area.left(), area.bottom() + 30, area.width(), 24),
            Qt.AlignmentFlag.AlignCenter,
            _elided(painter, x_label, area.width()),
        )
        y_text = _label_with_unit(y_label, unit)
        painter.save()
        painter.translate(area.left() - 70, area.center().y())
        painter.rotate(-90)
        painter.drawText(
            QRectF(-area.height() / 2, 0, area.height(), 24),
            Qt.AlignmentFlag.AlignCenter,
            _elided(painter, y_text, area.height()),
        )
        painter.restore()

    def _draw_legend(
        self,
        painter: QPainter,
        area: QRectF,
        right: float,
        names: list[str],
        *,
        markers_only: bool = False,
    ) -> None:
        left = area.right() + 18
        width = max(48.0, right - left)
        painter.setPen(_MUTED)
        painter.drawText(QRectF(left, area.top(), width, 22), Qt.AlignmentFlag.AlignLeft, "图例")
        spacing = min(25.0, max(11.0, (area.height() - 28.0) / max(len(names), 1)))
        painter.save()
        if spacing < 18:
            font = QFont(painter.font())
            font.setPointSizeF(max(7.0, font.pointSizeF() - 2.0))
            painter.setFont(font)
        for index, name in enumerate(names):
            y = area.top() + 28 + index * spacing
            color = _COLORS[index % len(_COLORS)]
            painter.setPen(QPen(color, 2.4))
            if markers_only:
                painter.setBrush(color)
                painter.drawEllipse(QPointF(left + 10, y + 5), 4, 4)
                painter.setBrush(Qt.BrushStyle.NoBrush)
            else:
                painter.drawLine(QPointF(left, y + 5), QPointF(left + 21, y + 5))
            painter.setPen(_TEXT)
            painter.drawText(
                QRectF(left + 28, y - 6, width - 28, 22),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                _elided(painter, name, width - 28),
            )
        painter.restore()

    def _draw_line_or_scatter(
        self,
        painter: QPainter,
        body: QRectF,
        plot: dict[str, Any],
        *,
        connect: bool,
    ) -> None:
        series = plot["series"]
        points = [point for item in series for point in item["points"]]
        if not points:
            painter.setPen(_MUTED)
            painter.drawText(body, Qt.AlignmentFlag.AlignCenter, "当前图没有可绘制数据")
            return
        area = self._plot_area(body)
        x_range = _finite_range([float(point[0]) for point in points])
        y_range = _finite_range([float(point[1]) for point in points])
        self._draw_axes(
            painter,
            area,
            x_range,
            y_range,
            plot["x_label"],
            plot["y_label"],
            plot["unit"],
        )
        x_min, x_max = x_range
        y_min, y_max = y_range

        def mapped(point: list[float]) -> QPointF:
            x = area.left() + (float(point[0]) - x_min) / (x_max - x_min) * area.width()
            y = area.bottom() - (float(point[1]) - y_min) / (y_max - y_min) * area.height()
            return QPointF(x, y)

        painter.save()
        painter.setClipRect(area.adjusted(-2, -2, 2, 2))
        for index, item in enumerate(series):
            item_points = [mapped(point) for point in item["points"]]
            color = _COLORS[index % len(_COLORS)]
            if connect and item_points:
                path = QPainterPath(item_points[0])
                for point in item_points[1:]:
                    path.lineTo(point)
                painter.setPen(QPen(color, 2.0))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawPath(path)
            if not connect or len(item_points) <= 48:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(color)
                for point in item_points:
                    painter.drawEllipse(point, 3.2, 3.2)
        painter.restore()
        self._draw_legend(
            painter,
            area,
            body.right(),
            [item["name"] for item in series],
            markers_only=not connect,
        )

    def _draw_bar(self, painter: QPainter, body: QRectF, plot: dict[str, Any]) -> None:
        categories = plot["categories"]
        series = plot["series"]
        values = [float(value) for item in series for value in item["values"]]
        if not categories or not series or not values:
            painter.setPen(_MUTED)
            painter.drawText(body, Qt.AlignmentFlag.AlignCenter, "当前图没有可绘制数据")
            return
        area = self._plot_area(body, bottom=82)
        y_min, y_max = _finite_range(values, include_zero=True)

        def value_y(value: float) -> float:
            return area.bottom() - (value - y_min) / (y_max - y_min) * area.height()

        painter.setPen(QPen(_GRID, 1))
        for index in range(6):
            fraction = index / 5.0
            y = area.bottom() - fraction * area.height()
            painter.drawLine(QPointF(area.left(), y), QPointF(area.right(), y))
            value = y_min + fraction * (y_max - y_min)
            painter.setPen(_MUTED)
            painter.drawText(
                QRectF(area.left() - 66, y - 10, 58, 20),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                _number_text(value),
            )
            painter.setPen(QPen(_GRID, 1))
        zero_y = value_y(0.0)
        group_width = area.width() / len(categories)
        inner_width = group_width * 0.78
        bar_width = inner_width / len(series)
        painter.save()
        painter.setClipRect(area.adjusted(-1, -1, 1, 1))
        for category_index in range(len(categories)):
            group_left = area.left() + category_index * group_width + (group_width - inner_width) / 2
            for series_index, item in enumerate(series):
                endpoint = value_y(float(item["values"][category_index]))
                top = min(zero_y, endpoint)
                height = max(1.0, abs(endpoint - zero_y))
                bar = QRectF(group_left + series_index * bar_width, top, max(1.0, bar_width - 1), height)
                painter.fillRect(bar, _COLORS[series_index % len(_COLORS)])
        painter.restore()
        painter.setPen(QPen(_TEXT, 1.2))
        painter.drawRect(area)
        painter.drawLine(QPointF(area.left(), zero_y), QPointF(area.right(), zero_y))
        max_labels = max(1, int(area.width() // 64))
        label_step = max(1, math.ceil(len(categories) / max_labels))
        for index, label in enumerate(categories):
            if index % label_step:
                continue
            label_rect = QRectF(area.left() + index * group_width, area.bottom() + 6, group_width, 22)
            painter.drawText(
                label_rect,
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
                _elided(painter, label, group_width - 2),
            )
        painter.drawText(
            QRectF(area.left(), area.bottom() + 38, area.width(), 24),
            Qt.AlignmentFlag.AlignCenter,
            _elided(painter, plot["x_label"], area.width()),
        )
        self._draw_vertical_label(painter, area, _label_with_unit(plot["y_label"], plot["unit"]))
        self._draw_legend(painter, area, body.right(), [item["name"] for item in series])

    def _draw_vertical_label(self, painter: QPainter, area: QRectF, text: str) -> None:
        painter.save()
        painter.translate(area.left() - 70, area.center().y())
        painter.rotate(-90)
        painter.drawText(
            QRectF(-area.height() / 2, 0, area.height(), 24),
            Qt.AlignmentFlag.AlignCenter,
            _elided(painter, text, area.height()),
        )
        painter.restore()

    def _draw_heatmap(self, painter: QPainter, body: QRectF, plot: dict[str, Any]) -> None:
        rows = plot["row_labels"]
        columns = plot["column_labels"]
        values = plot["values"]
        if not rows or not columns:
            painter.setPen(_MUTED)
            painter.drawText(body, Qt.AlignmentFlag.AlignCenter, "当前图没有可绘制数据")
            return
        area = body.adjusted(98, 12, -138, -88)
        flat = [float(value) for row in values for value in row]
        inferred_lower = min(flat, default=0.0)
        inferred_upper = max(flat, default=1.0)
        scale = plot.get("scale") or (
            "diverging" if inferred_lower < 0 < inferred_upper else "sequential"
        )
        if scale == "diverging" and "vmin" not in plot:
            limit = max(abs(inferred_lower), abs(inferred_upper), 1e-15)
            lower, upper = -limit, limit
        else:
            lower = float(plot.get("vmin", inferred_lower))
            upper = float(plot.get("vmax", inferred_upper))
        if math.isclose(lower, upper, rel_tol=0.0, abs_tol=1e-15):
            upper = lower + 1.0

        def heat_color(value: float) -> QColor:
            if scale == "sequential":
                fraction = min(1.0, max(0.0, (value - lower) / (upper - lower)))
                start = QColor("#f7fbff")
                endpoint = QColor("#08519c")
            elif value < 0:
                fraction = min(1.0, max(0.0, value / lower)) if lower < 0 else 0.0
                start = QColor("#ffffff")
                endpoint = QColor("#2166ac")
            else:
                fraction = min(1.0, max(0.0, value / upper)) if upper > 0 else 0.0
                start = QColor("#ffffff")
                endpoint = QColor("#b2182b")
            return QColor(
                round(start.red() + (endpoint.red() - start.red()) * fraction),
                round(start.green() + (endpoint.green() - start.green()) * fraction),
                round(start.blue() + (endpoint.blue() - start.blue()) * fraction),
            )

        cell_width = area.width() / len(columns)
        cell_height = area.height() / len(rows)
        for row_index, row in enumerate(values):
            for column_index, raw_value in enumerate(row):
                value = float(raw_value)
                cell = QRectF(
                    area.left() + column_index * cell_width,
                    area.top() + row_index * cell_height,
                    cell_width,
                    cell_height,
                )
                painter.fillRect(cell, heat_color(value))
                if min(cell_width, cell_height) >= 7:
                    painter.setPen(QPen(QColor("#ffffff"), 0.5))
                    painter.drawRect(cell)
        painter.setPen(QPen(_TEXT, 1.2))
        painter.drawRect(area)
        row_step = max(1, math.ceil(len(rows) / max(1, int(area.height() // 22))))
        for index, label in enumerate(rows):
            if index % row_step:
                continue
            label_rect = QRectF(area.left() - 92, area.top() + index * cell_height, 84, cell_height)
            painter.drawText(
                label_rect,
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                _elided(painter, label, label_rect.width()),
            )
        column_step = max(1, math.ceil(len(columns) / max(1, int(area.width() // 62))))
        for index, label in enumerate(columns):
            if index % column_step:
                continue
            label_rect = QRectF(area.left() + index * cell_width, area.bottom() + 5, cell_width, 22)
            painter.drawText(
                label_rect,
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
                _elided(painter, label, cell_width - 2),
            )
        painter.drawText(
            QRectF(area.left(), area.bottom() + 38, area.width(), 24),
            Qt.AlignmentFlag.AlignCenter,
            _elided(painter, plot["x_label"], area.width()),
        )
        self._draw_vertical_label(painter, area, plot["y_label"])
        legend = QRectF(area.right() + 34, area.top() + 24, 18, max(80.0, area.height() - 48))
        steps = max(2, int(legend.height()))
        for index in range(steps):
            fraction = index / (steps - 1)
            value = upper - fraction * (upper - lower)
            painter.fillRect(
                QRectF(legend.left(), legend.top() + index, legend.width(), 1.2),
                heat_color(value),
            )
        painter.setPen(_TEXT)
        painter.drawRect(legend)
        legend_width = max(50.0, body.right() - legend.right() - 4)
        painter.drawText(
            QRectF(legend.right() + 6, legend.top() - 10, legend_width, 22),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            _number_text(upper),
        )
        if scale == "diverging":
            zero_fraction = upper / (upper - lower)
            zero_y = legend.top() + zero_fraction * legend.height()
            painter.drawText(
                QRectF(legend.right() + 6, zero_y - 11, legend_width, 22),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                "0",
            )
        painter.drawText(
            QRectF(legend.right() + 6, legend.bottom() - 12, legend_width, 22),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            _number_text(lower),
        )
        legend_label = _label_with_unit(plot["value_label"], plot["unit"])
        painter.drawText(
            QRectF(area.right() + 12, area.top(), body.right() - area.right() - 12, 22),
            Qt.AlignmentFlag.AlignCenter,
            _elided(painter, legend_label, body.right() - area.right() - 12),
        )

    def _draw_network(self, painter: QPainter, body: QRectF, plot: dict[str, Any]) -> None:
        nodes = plot["nodes"]
        edges = plot["edges"]
        if not nodes:
            painter.setPen(_MUTED)
            painter.drawText(body, Qt.AlignmentFlag.AlignCenter, "当前图没有可绘制数据")
            return
        subtitle = f"{plot['node_label']}；{_label_with_unit(plot['edge_label'], plot['unit'])}"
        painter.setPen(_MUTED)
        painter.drawText(
            QRectF(body.left() + 8, body.top(), body.width() - 16, 24),
            Qt.AlignmentFlag.AlignCenter,
            _elided(painter, subtitle, body.width() - 16),
        )
        area = body.adjusted(42, 34, -42, -58)
        center = area.center()
        radius = max(10.0, min(area.width(), area.height()) * 0.40)
        positions: dict[str, QPointF] = {}
        for index, node in enumerate(nodes):
            angle = -math.pi / 2.0 + 2.0 * math.pi * index / len(nodes)
            positions[node["id"]] = QPointF(
                center.x() + radius * math.cos(angle),
                center.y() + radius * math.sin(angle),
            )
        maximum = max((abs(float(edge["weight"])) for edge in edges), default=0.0) or 1.0
        painter.save()
        painter.setClipRect(area.adjusted(-28, -28, 28, 28))
        for edge in edges:
            source = positions[edge["source"]]
            target = positions[edge["target"]]
            weight = float(edge["weight"])
            color = QColor("#2166ac") if weight < 0 else QColor("#b2182b")
            painter.setPen(QPen(color, 0.8 + 4.2 * abs(weight) / maximum))
            if edge["source"] == edge["target"]:
                painter.drawEllipse(source + QPointF(10, -10), 11, 11)
            else:
                painter.drawLine(source, target)
        node_radius = max(5.0, min(15.0, 70.0 / math.sqrt(len(nodes))))
        for node in nodes:
            point = positions[node["id"]]
            painter.setPen(QPen(QColor("#0d4f8b"), 1.4))
            painter.setBrush(QColor("#e8f1f8"))
            painter.drawEllipse(point, node_radius, node_radius)
            painter.setPen(_TEXT)
            label_rect = QRectF(point.x() - 50, point.y() + node_radius + 3, 100, 20)
            painter.drawText(
                label_rect,
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
                _elided(painter, node["label"], label_rect.width()),
            )
        painter.restore()
        painter.setPen(_MUTED)
        legend = "边宽表示权重绝对值；红色为非负，蓝色为负"
        painter.drawText(
            QRectF(body.left() + 12, body.bottom() - 30, body.width() - 24, 24),
            Qt.AlignmentFlag.AlignCenter,
            _elided(painter, legend, body.width() - 24),
        )
