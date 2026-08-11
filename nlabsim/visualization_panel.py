from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from PySide6.QtCore import QUrl, Qt
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from .model import metric_series, ordered_records, parameter_scatter_series
from .plots import bar_plot, line_plot, scatter_plot
from .plot_widget import PlotCanvas
from .scientific_artifacts import verify_artifact
from .workflow_widget import WorkflowWidget


class VisualizationPanel(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._project: dict[str, Any] | None = None
        self._metadata: dict[str, Any] = {}
        layout = QVBoxLayout(self)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)

        result_page = QWidget()
        result_layout = QVBoxLayout(result_page)
        result_controls = QHBoxLayout()
        result_controls.addWidget(QLabel("实验记录"))
        self.result_record = QComboBox()
        self.result_record.currentIndexChanged.connect(self._refresh_result_plots)
        result_controls.addWidget(self.result_record, 1)
        result_controls.addWidget(QLabel("结果图"))
        self.result_plot = QComboBox()
        self.result_plot.currentIndexChanged.connect(self._show_result_plot)
        result_controls.addWidget(self.result_plot, 1)
        self.result_png = QPushButton("导出 PNG")
        self.result_svg = QPushButton("导出 SVG")
        self.result_json = QPushButton("导出 JSON")
        self.result_png.clicked.connect(lambda: self._export_canvas(self.result_canvas, "png"))
        self.result_svg.clicked.connect(lambda: self._export_canvas(self.result_canvas, "svg"))
        self.result_json.clicked.connect(self._export_result_json)
        result_controls.addWidget(self.result_png)
        result_controls.addWidget(self.result_svg)
        result_controls.addWidget(self.result_json)
        result_layout.addLayout(result_controls)
        self.result_info = QLabel()
        self.result_info.setStyleSheet("color: #60717e;")
        result_layout.addWidget(self.result_info)
        result_body = QHBoxLayout()
        self.result_canvas = PlotCanvas()
        result_body.addWidget(self.result_canvas, 3)
        result_analysis_column = QVBoxLayout()
        result_analysis_title = QLabel("学术性数据分析")
        result_analysis_title.setStyleSheet("font-weight: 600; color: #145f82;")
        self.result_analysis = QTextEdit()
        self.result_analysis.setReadOnly(True)
        self.result_analysis.setMinimumWidth(330)
        self.result_analysis.setPlaceholderText("选择结果图后显示其统计含义、解释边界和注意事项。")
        result_analysis_column.addWidget(result_analysis_title)
        result_analysis_column.addWidget(self.result_analysis, 1)
        result_body.addLayout(result_analysis_column, 2)
        result_layout.addLayout(result_body, 1)
        self.tabs.addTab(result_page, "实验结果图")

        artifact_page = QWidget()
        artifact_layout = QVBoxLayout(artifact_page)
        artifact_controls = QHBoxLayout()
        artifact_controls.addWidget(QLabel("实验记录"))
        self.artifact_record = QComboBox()
        self.artifact_record.currentIndexChanged.connect(self._refresh_artifacts)
        artifact_controls.addWidget(self.artifact_record, 1)
        artifact_controls.addWidget(QLabel("科学产物"))
        self.artifact_item = QComboBox()
        self.artifact_item.currentIndexChanged.connect(self._show_artifact)
        artifact_controls.addWidget(self.artifact_item, 1)
        self.artifact_open = QPushButton("打开产物")
        self.artifact_verify = QPushButton("校验 SHA-256")
        self.artifact_open.clicked.connect(self._open_artifact)
        self.artifact_verify.clicked.connect(self._verify_artifact)
        artifact_controls.addWidget(self.artifact_open)
        artifact_controls.addWidget(self.artifact_verify)
        artifact_layout.addLayout(artifact_controls)
        self.artifact_status = QLabel()
        self.artifact_status.setStyleSheet("color: #60717e;")
        self.artifact_status.setWordWrap(True)
        artifact_layout.addWidget(self.artifact_status)
        artifact_body = QHBoxLayout()
        self.artifact_preview = QLabel("当前没有 M/EEG 科学产物")
        self.artifact_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.artifact_preview.setMinimumSize(560, 360)
        self.artifact_preview.setStyleSheet("background: white; border: 1px solid #dfe7ef;")
        artifact_body.addWidget(self.artifact_preview, 3)
        artifact_text_column = QVBoxLayout()
        artifact_text_title = QLabel("方法、单位与可复现元数据")
        artifact_text_title.setStyleSheet("font-weight: 600; color: #145f82;")
        self.artifact_details = QTextEdit()
        self.artifact_details.setReadOnly(True)
        self.artifact_details.setMinimumWidth(360)
        artifact_text_column.addWidget(artifact_text_title)
        artifact_text_column.addWidget(self.artifact_details, 1)
        artifact_body.addLayout(artifact_text_column, 2)
        artifact_layout.addLayout(artifact_body, 1)
        self.tabs.addTab(artifact_page, "M/EEG 科学产物")

        trend_page = QWidget()
        trend_layout = QVBoxLayout(trend_page)
        trend_controls = QHBoxLayout()
        trend_controls.addWidget(QLabel("视图"))
        self.trend_kind = QComboBox()
        self.trend_kind.addItem("柱状对比", "bar")
        self.trend_kind.addItem("折线趋势", "line")
        self.trend_kind.addItem("参数—指标散点", "scatter")
        self.trend_kind.currentIndexChanged.connect(self._refresh_trend)
        trend_controls.addWidget(self.trend_kind)
        trend_controls.addWidget(QLabel("指标"))
        self.metric = QComboBox()
        self.metric.currentIndexChanged.connect(self._refresh_trend)
        trend_controls.addWidget(self.metric, 1)
        self.parameter_label = QLabel("横轴参数")
        trend_controls.addWidget(self.parameter_label)
        self.parameter = QComboBox()
        self.parameter.currentIndexChanged.connect(self._refresh_trend)
        trend_controls.addWidget(self.parameter, 1)
        self.trend_png = QPushButton("导出 PNG")
        self.trend_svg = QPushButton("导出 SVG")
        self.trend_csv = QPushButton("导出 CSV")
        self.trend_png.clicked.connect(lambda: self._export_canvas(self.trend_canvas, "png"))
        self.trend_svg.clicked.connect(lambda: self._export_canvas(self.trend_canvas, "svg"))
        self.trend_csv.clicked.connect(self._export_csv)
        trend_controls.addWidget(self.trend_png)
        trend_controls.addWidget(self.trend_svg)
        trend_controls.addWidget(self.trend_csv)
        trend_layout.addLayout(trend_controls)
        self.trend_info = QLabel()
        self.trend_info.setStyleSheet("color: #60717e;")
        trend_layout.addWidget(self.trend_info)
        trend_body = QHBoxLayout()
        self.trend_canvas = PlotCanvas()
        trend_body.addWidget(self.trend_canvas, 3)
        trend_analysis_column = QVBoxLayout()
        trend_analysis_title = QLabel("描述性运行记录对比（非推断统计）")
        trend_analysis_title.setStyleSheet("font-weight: 600; color: #145f82;")
        self.trend_analysis = QTextEdit()
        self.trend_analysis.setReadOnly(True)
        self.trend_analysis.setMinimumWidth(330)
        trend_analysis_column.addWidget(trend_analysis_title)
        trend_analysis_column.addWidget(self.trend_analysis, 1)
        trend_body.addLayout(trend_analysis_column, 2)
        trend_layout.addLayout(trend_body, 1)
        self.tabs.addTab(trend_page, "运行记录对比")

        process_page = QWidget()
        process_layout = QVBoxLayout(process_page)
        process_controls = QHBoxLayout()
        process_controls.addWidget(QLabel("实验记录"))
        self.process_record = QComboBox()
        self.process_record.currentIndexChanged.connect(self._show_process)
        process_controls.addWidget(self.process_record, 1)
        process_layout.addLayout(process_controls)
        process_analysis_title = QLabel("本次运行的总体学术分析")
        process_analysis_title.setStyleSheet("font-weight: 600; color: #145f82;")
        process_layout.addWidget(process_analysis_title)
        self.process_analysis = QTextEdit()
        self.process_analysis.setReadOnly(True)
        self.process_analysis.setMaximumHeight(120)
        process_layout.addWidget(self.process_analysis)
        self.process_workflow = WorkflowWidget()
        process_layout.addWidget(self.process_workflow, 1)
        self.tabs.addTab(process_page, "运行过程")

        expected_page = QWidget()
        expected_layout = QVBoxLayout(expected_page)
        note = QLabel(
            "下表登记每项任务应产生的科学图形和文件格式；外部引擎未接入前只显示规范，不生成伪结果。"
        )
        note.setWordWrap(True)
        expected_layout.addWidget(note)
        self.expected = QTableWidget(0, 7)
        self.expected.setHorizontalHeaderLabels(
            ["图形", "类型", "横轴/视角", "纵轴/色标", "数据格式", "图像格式", "说明"]
        )
        self.expected.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.expected.horizontalHeader().setSectionResizeMode(6, QHeaderView.ResizeMode.Stretch)
        self.expected.setWordWrap(True)
        expected_layout.addWidget(self.expected)
        self.tabs.addTab(expected_page, "预期图形与格式")

    def set_project(self, project: dict[str, Any], metadata: dict[str, Any]) -> None:
        self._project = project
        self._metadata = metadata
        self._populate_result_records()
        self._populate_artifact_records()
        self._populate_process_records()
        self._populate_metrics()
        self._populate_parameters()
        self._populate_expected()
        self._refresh_trend()

    def _populate_artifact_records(self) -> None:
        self.artifact_record.blockSignals(True)
        self.artifact_record.clear()
        records = [
            record
            for record in reversed(ordered_records(self._project or {}))
            if record.get("artifacts")
        ]
        for record in records:
            self.artifact_record.addItem(record["title"], record["id"])
        self.artifact_record.blockSignals(False)
        self._refresh_artifacts()

    def _selected_artifact_record(self) -> dict[str, Any] | None:
        if self._project is None:
            return None
        record_id = self.artifact_record.currentData()
        return next(
            (record for record in self._project["records"] if record["id"] == record_id),
            None,
        )

    def _selected_artifact(self) -> dict[str, Any] | None:
        record = self._selected_artifact_record()
        index = self.artifact_item.currentData()
        if record is None or not isinstance(index, int):
            return None
        artifacts = record.get("artifacts", [])
        return artifacts[index] if 0 <= index < len(artifacts) else None

    def _refresh_artifacts(self) -> None:
        record = self._selected_artifact_record()
        self.artifact_item.blockSignals(True)
        self.artifact_item.clear()
        if record is not None:
            for index, artifact in enumerate(record.get("artifacts", [])):
                self.artifact_item.addItem(
                    f"{artifact['title']} · {artifact['kind']}",
                    index,
                )
        self.artifact_item.blockSignals(False)
        self._show_artifact()

    def _show_artifact(self) -> None:
        artifact = self._selected_artifact()
        self.artifact_preview.clear()
        if artifact is None:
            self.artifact_preview.setText(
                "当前没有由真实 MNE 数据链生成的科学产物；配置页不会伪造结果。"
            )
            self.artifact_details.clear()
            self.artifact_status.setText("尚无 M/EEG artifact manifest。")
            self.artifact_open.setEnabled(False)
            self.artifact_verify.setEnabled(False)
            return
        path = Path(artifact["path"])
        if artifact["mime_type"] == "image/png" and path.is_file():
            pixmap = QPixmap(str(path))
            if not pixmap.isNull():
                self.artifact_preview.setPixmap(
                    pixmap.scaled(
                        900,
                        620,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                )
            else:
                self.artifact_preview.setText("PNG 无法读取；可打开文件或执行哈希校验。")
        else:
            self.artifact_preview.setText(
                "该产物使用外部科学格式；点击“打开产物”查看完整 MNE 报告或原始文件。"
            )
        metadata = json.dumps(artifact.get("metadata", {}), ensure_ascii=False, indent=2)
        source = artifact.get("source", {})
        self.artifact_details.setPlainText(
            f"{artifact['analysis']}\n\n"
            f"产物路径：{artifact['path']}\n"
            f"产物 SHA-256：{artifact['sha256']}\n"
            f"MIME：{artifact['mime_type']}\n"
            f"流程步骤：{artifact['step_id']}\n\n"
            f"输入：{source.get('path', '—')}\n"
            f"输入类型：{source.get('object_type', '—')}\n"
            f"输入 SHA-256：{source.get('sha256', '—')}\n\n"
            f"科学元数据\n{metadata}"
        )
        state = "文件存在，尚未重新计算哈希" if path.is_file() else "文件缺失或已移动"
        self.artifact_status.setText(f"{artifact['kind']} · {state}")
        self.artifact_open.setEnabled(path.exists())
        self.artifact_verify.setEnabled(True)

    def _open_artifact(self) -> None:
        artifact = self._selected_artifact()
        if artifact is None:
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(artifact["path"]).resolve())))

    def _verify_artifact(self) -> None:
        artifact = self._selected_artifact()
        if artifact is None:
            return
        result = verify_artifact(artifact)
        labels = {
            "verified": "SHA-256 与记录一致",
            "missing": "文件缺失",
            "hash_mismatch": "SHA-256 不一致；文件可能已改变",
            "invalid": "artifact manifest 无效",
        }
        self.artifact_status.setText(labels.get(result["status"], result["status"]))

    def _populate_process_records(self) -> None:
        self.process_record.blockSignals(True)
        self.process_record.clear()
        records = [
            record
            for record in reversed(ordered_records(self._project or {}))
            if record.get("steps")
        ]
        for record in records:
            self.process_record.addItem(record["title"], record["id"])
        self.process_record.blockSignals(False)
        self._show_process()

    def _show_process(self) -> None:
        record_id = self.process_record.currentData()
        record = None
        if self._project is not None:
            record = next(
                (item for item in self._project["records"] if item["id"] == record_id),
                None,
            )
        if record is None:
            self.process_analysis.setPlainText(
                "当前没有带逐步计算快照的运行记录；旧版记录仍可查看标量结果。"
            )
            self.process_workflow.set_steps([], "本次运行的逐步计算与数据关系")
            return
        provenance = record.get("provenance", {})
        provenance_text = "\n".join(
            (
                f"运行器：{provenance.get('runner', '—')}",
                f"应用版本：{provenance.get('app_version', '—')}",
                f"参数 SHA-256：{provenance.get('parameter_sha256', '—')}",
            )
        )
        self.process_analysis.setPlainText(
            f"{record.get('analysis', '')}\n\n可复现来源\n{provenance_text}"
        )
        self.process_workflow.set_steps(
            record.get("steps", []),
            f"{record['title']} · 逐步计算与数据关系",
        )

    def _populate_result_records(self) -> None:
        self.result_record.blockSignals(True)
        self.result_record.clear()
        records = [record for record in reversed(ordered_records(self._project or {})) if record.get("plots")]
        for record in records:
            self.result_record.addItem(record["title"], record["id"])
        self.result_record.blockSignals(False)
        self._refresh_result_plots()

    def _selected_record(self) -> dict[str, Any] | None:
        if self._project is None:
            return None
        record_id = self.result_record.currentData()
        return next((record for record in self._project["records"] if record["id"] == record_id), None)

    def _refresh_result_plots(self) -> None:
        record = self._selected_record()
        self.result_plot.blockSignals(True)
        self.result_plot.clear()
        if record is not None:
            for index, plot in enumerate(record.get("plots", [])):
                self.result_plot.addItem(plot["title"], index)
        self.result_plot.blockSignals(False)
        self._show_result_plot()

    def _show_result_plot(self) -> None:
        record = self._selected_record()
        index = self.result_plot.currentData()
        plot = None
        if record is not None and isinstance(index, int) and 0 <= index < len(record.get("plots", [])):
            plot = record["plots"][index]
        self.result_canvas.set_plot(plot)
        self.result_analysis.setPlainText(
            plot["analysis"]
            if plot is not None
            else "当前没有可解释的结构化结果数据。外部引擎未接入时不会生成替代性或推测性结果。"
        )
        enabled = plot is not None
        self.result_png.setEnabled(enabled)
        self.result_svg.setEnabled(enabled)
        self.result_json.setEnabled(enabled)
        self.result_info.setText(
            "当前项目尚无结构化结果图；可先查看预期图形与格式。"
            if not enabled
            else f"{record['title']} · {plot['kind']} · 可导出无损 SVG 或高分辨率 PNG"
        )

    def _populate_metrics(self) -> None:
        self.metric.blockSignals(True)
        self.metric.clear()
        keys: list[tuple[str, str]] = []
        if self._project is not None:
            for record in self._project["records"]:
                for metric in record.get("metrics", []):
                    key = (metric["name"], metric["unit"])
                    if key not in keys:
                        keys.append(key)
        for name, unit in keys:
            self.metric.addItem(f"{name} ({unit})", (name, unit))
        self.metric.blockSignals(False)

    def _populate_parameters(self) -> None:
        self.parameter.blockSignals(True)
        self.parameter.clear()
        for spec in self._metadata.get("parameter_specs", []):
            if spec.get("kind") in {"float", "int"}:
                self.parameter.addItem(f"{spec['label']} ({spec['unit']})", spec["name"])
        self.parameter.blockSignals(False)

    def _populate_expected(self) -> None:
        specs = self._metadata.get("visualizations", [])
        self.expected.setRowCount(len(specs))
        fields = ("title", "kind", "x_label", "y_label", "data_format", "image_format", "description")
        for row, spec in enumerate(specs):
            for column, field in enumerate(fields):
                item = QTableWidgetItem(str(spec[field]))
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.expected.setItem(row, column, item)
            self.expected.setRowHeight(row, 64)

    def _metric_key(self) -> tuple[str, str] | None:
        value = self.metric.currentData()
        if isinstance(value, (tuple, list)) and len(value) == 2:
            return str(value[0]), str(value[1])
        return None

    def _refresh_trend(self) -> None:
        scatter = self.trend_kind.currentData() == "scatter"
        self.parameter_label.setVisible(scatter)
        self.parameter.setVisible(scatter)
        plot = self._trend_plot()
        self.trend_canvas.set_plot(plot)
        self.trend_analysis.setPlainText(
            plot["analysis"]
            if plot is not None
            else "至少需要一条带有限数值指标的实验记录；散点分析还需要运行时参数快照。"
        )
        enabled = plot is not None
        self.trend_png.setEnabled(enabled)
        self.trend_svg.setEnabled(enabled)
        self.trend_csv.setEnabled(enabled)

    def _trend_plot(self) -> dict[str, Any] | None:
        key = self._metric_key()
        if self._project is None or key is None:
            self.trend_info.setText("当前项目没有可分析的标量指标。")
            return None
        metric_name, unit = key
        kind = self.trend_kind.currentData()
        if kind == "scatter":
            parameter_name = self.parameter.currentData()
            if not isinstance(parameter_name, str):
                self.trend_info.setText("当前项目没有可用的数值参数快照。")
                return None
            points = parameter_scatter_series(self._project, parameter_name, metric_name, unit)
            if not points:
                self.trend_info.setText("旧记录没有参数快照；运行或新增记录后可绘制散点。")
                return None
            points = points[-512:]
            x_unit = points[0][3]
            label = next(
                (
                    spec["label"]
                    for spec in self._metadata.get("parameter_specs", [])
                    if spec["name"] == parameter_name
                ),
                parameter_name,
            )
            self.trend_info.setText(f"显示 {len(points)} 条带参数快照的记录。")
            return scatter_plot(
                f"{label}—{metric_name}",
                f"{label} ({x_unit})" if x_unit else label,
                metric_name,
                unit,
                [{"name": metric_name, "points": [[point[1], point[2]] for point in points]}],
                "散点展示运行参数与结果指标的联合分布；在样本量、重复测量结构和混杂因素未经统计建模前，不应解释为因果关系。",
            )
        points = metric_series(self._project, metric_name, unit)
        if not points:
            self.trend_info.setText("当前项目没有该指标记录。")
            return None
        if kind == "bar":
            visible = points[-64:]
            self.trend_info.setText(f"柱状图最多显示最近 64 条；当前显示 {len(visible)} / {len(points)} 条。")
            return bar_plot(
                metric_name,
                "实验记录",
                metric_name,
                unit,
                [point[0] for point in visible],
                [{"name": metric_name, "values": [point[1] for point in visible]}],
                "柱状图按实验记录比较同名同单位指标。记录可能来自不同参数或数据条件，柱高差异本身不构成统计显著性或方法优劣证据。",
            )
        visible = points[-512:]
        self.trend_info.setText(f"折线图最多显示最近 512 条；当前显示 {len(visible)} / {len(points)} 条。")
        return line_plot(
            metric_name,
            "实验记录序号",
            metric_name,
            unit,
            [
                {
                    "name": metric_name,
                    "points": [[index + 1, point[1]] for index, point in enumerate(visible)],
                }
            ],
            "折线按记录顺序连接指标，仅用于观察运行历史；若记录间时间间隔或参数条件不一致，连线不代表连续生理过程。",
        )

    def _export_canvas(self, canvas: PlotCanvas, extension: str) -> None:
        if self._project is None:
            return
        filename, _ = QFileDialog.getSaveFileName(
            self,
            f"导出 {extension.upper()}",
            f"{self._project['id']}-plot.{extension}",
            f"{extension.upper()} (*.{extension})",
        )
        if not filename:
            return
        try:
            if extension == "png":
                canvas.export_png(Path(filename))
            else:
                canvas.export_svg(Path(filename))
        except (OSError, ValueError) as error:
            QMessageBox.critical(self, "图形导出失败", str(error))

    def _export_result_json(self) -> None:
        record = self._selected_record()
        index = self.result_plot.currentData()
        if (
            self._project is None
            or record is None
            or not isinstance(index, int)
            or not 0 <= index < len(record.get("plots", []))
        ):
            return
        filename, _ = QFileDialog.getSaveFileName(
            self,
            "导出结构化绘图数据",
            f"{self._project['id']}-plot.json",
            "JSON (*.json)",
        )
        if not filename:
            return
        try:
            Path(filename).write_text(
                json.dumps(record["plots"][index], ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
        except OSError as error:
            QMessageBox.critical(self, "JSON 导出失败", str(error))

    def _export_csv(self) -> None:
        if self._project is None or self._metric_key() is None:
            return
        filename, _ = QFileDialog.getSaveFileName(
            self,
            "导出绘图数据",
            f"{self._project['id']}-plot-data.csv",
            "CSV (*.csv)",
        )
        if not filename:
            return
        metric_name, unit = self._metric_key() or ("", "")
        try:
            with Path(filename).open("w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.writer(handle)
                if self.trend_kind.currentData() == "scatter":
                    parameter_name = str(self.parameter.currentData())
                    writer.writerow(["record", "parameter", "parameter_unit", "metric", "metric_unit"])
                    for record, x_value, y_value, x_unit in parameter_scatter_series(
                        self._project, parameter_name, metric_name, unit
                    ):
                        writer.writerow([record, x_value, x_unit, y_value, unit])
                else:
                    writer.writerow(["record", "metric", "unit"])
                    for record, value, point_unit in metric_series(self._project, metric_name, unit):
                        writer.writerow([record, value, point_unit])
        except OSError as error:
            QMessageBox.critical(self, "CSV 导出失败", str(error))
