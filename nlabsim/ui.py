from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from .model import add_record, find_project, metric_series, ordered_records, update_parameter
from .storage import JsonStore


STYLE = """
QWidget { color: #17212b; font-size: 14px; }
QMainWindow, QWidget#root { background: #f4f7fa; }
QFrame#card { background: white; border: 1px solid #dfe7ef; border-radius: 10px; }
QPushButton { background: #246b8e; color: white; border: 0; border-radius: 6px; padding: 9px 16px; }
QPushButton:hover { background: #195a79; }
QPushButton[secondary="true"] { background: #e5edf3; color: #22303c; }
QListWidget, QTableWidget, QTextEdit, QLineEdit, QComboBox { background: white; border: 1px solid #ced9e2; border-radius: 5px; }
QTabWidget::pane { border: 1px solid #d6e0e8; background: white; }
QTabBar::tab { padding: 9px 16px; }
QTabBar::tab:selected { color: #145f82; font-weight: 600; }
"""


def heading(text: str, size: int = 24) -> QLabel:
    label = QLabel(text)
    font = QFont()
    font.setPointSize(size)
    font.setBold(True)
    label.setFont(font)
    return label


class WelcomePage(QWidget):
    manage_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(80, 80, 80, 80)
        layout.addStretch()
        title = heading("NeuroLab Simulation", 34)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle = QLabel("统一管理仿真项目、参数、实验记录与结果可视化")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        button = QPushButton("项目管理")
        button.setMinimumWidth(180)
        button.clicked.connect(self.manage_requested)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(button)
        row.addStretch()
        layout.addWidget(title)
        layout.addSpacing(12)
        layout.addWidget(subtitle)
        layout.addSpacing(28)
        layout.addLayout(row)
        layout.addStretch()


class ProjectsPage(QWidget):
    back_requested = Signal()
    open_requested = Signal(str)
    import_requested = Signal()
    export_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(34, 28, 34, 28)
        top = QHBoxLayout()
        back = QPushButton("返回")
        back.setProperty("secondary", True)
        back.clicked.connect(self.back_requested)
        top.addWidget(back)
        top.addWidget(heading("项目管理"))
        top.addStretch()
        import_button = QPushButton("导入 JSON")
        export_button = QPushButton("导出 JSON")
        import_button.clicked.connect(self.import_requested)
        export_button.clicked.connect(self.export_requested)
        top.addWidget(import_button)
        top.addWidget(export_button)
        layout.addLayout(top)
        self.projects = QListWidget()
        self.projects.setSpacing(5)
        self.projects.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.projects.itemDoubleClicked.connect(self._open_item)
        layout.addWidget(self.projects, 1)
        open_button = QPushButton("打开选中项目")
        open_button.clicked.connect(self._open_selected)
        layout.addWidget(open_button, alignment=Qt.AlignmentFlag.AlignRight)

    def set_projects(self, projects: list[dict[str, Any]]) -> None:
        self.projects.clear()
        for project in projects:
            item = QListWidgetItem(
                f"{project['name']}    ·    {project['engine']}    ·    {project['status']}\n"
                f"{project['summary']}"
            )
            item.setData(Qt.ItemDataRole.UserRole, project["id"])
            item.setSizeHint(QSize(0, 70))
            self.projects.addItem(item)
        if self.projects.count():
            self.projects.setCurrentRow(0)

    def _open_selected(self) -> None:
        item = self.projects.currentItem()
        if item:
            self.open_requested.emit(item.data(Qt.ItemDataRole.UserRole))

    def _open_item(self, item: QListWidgetItem) -> None:
        self.open_requested.emit(item.data(Qt.ItemDataRole.UserRole))


class ResultChart(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setMinimumHeight(300)
        self._points: list[tuple[str, float, str]] = []
        self._metric_name = "相互作用信号"

    def set_series(self, metric_name: str, points: list[tuple[str, float, str]]) -> None:
        self._metric_name = metric_name
        self._points = points
        self.update()

    def paintEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor("#ffffff"))
        margin_left, margin_top, margin_right, margin_bottom = 70, 38, 28, 70
        area = self.rect().adjusted(margin_left, margin_top, -margin_right, -margin_bottom)
        painter.setPen(QPen(QColor("#526574"), 1))
        painter.drawText(20, 26, self._metric_name)
        if not self._points:
            painter.drawText(area, Qt.AlignmentFlag.AlignCenter, "当前项目没有可绘制的指标")
            return
        values = [point[1] for point in self._points]
        top_value = max(values) or 1.0
        painter.drawLine(area.bottomLeft(), area.topLeft())
        painter.drawLine(area.bottomLeft(), area.bottomRight())
        count = len(values)
        bar_gap = max(12, area.width() // max(count * 4, 1))
        bar_width = max(24, (area.width() - bar_gap * (count + 1)) // max(count, 1))
        for index, (label, value, unit) in enumerate(self._points):
            x = area.left() + bar_gap + index * (bar_width + bar_gap)
            height = int((value / top_value) * max(area.height() - 28, 1))
            bar = QRect(x, area.bottom() - height, bar_width, height)
            painter.fillRect(bar, QColor("#3a91b7"))
            painter.setPen(QColor("#17212b"))
            painter.drawText(x, bar.top() - 6, f"{value:.6g} {unit}")
            painter.drawText(x, area.bottom() + 20, bar_width + bar_gap, 42, Qt.TextFlag.TextWordWrap, label)


class RecordDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("新增实验记录")
        layout = QFormLayout(self)
        self.title_edit = QLineEdit()
        self.status_edit = QComboBox()
        self.status_edit.addItems(["PASS", "FAIL", "进行中", "记录"])
        self.notes_edit = QTextEdit()
        self.notes_edit.setMinimumHeight(100)
        layout.addRow("标题", self.title_edit)
        layout.addRow("状态", self.status_edit)
        layout.addRow("备注", self.notes_edit)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def values(self) -> tuple[str, str, str]:
        return self.title_edit.text(), self.status_edit.currentText(), self.notes_edit.toPlainText()


class ProjectPage(QWidget):
    back_requested = Signal()
    save_requested = Signal()
    record_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.project_id = ""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        top = QHBoxLayout()
        back = QPushButton("返回项目列表")
        back.setProperty("secondary", True)
        back.clicked.connect(self.back_requested)
        top.addWidget(back)
        self.title = heading("项目")
        top.addWidget(self.title)
        top.addStretch()
        layout.addLayout(top)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)

        overview = QWidget()
        overview_layout = QVBoxLayout(overview)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        self.details = QLabel()
        self.details.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        overview_layout.addWidget(self.summary)
        overview_layout.addWidget(self.details)
        overview_layout.addStretch()
        self.tabs.addTab(overview, "项目操作")

        records = QWidget()
        records_layout = QVBoxLayout(records)
        self.records = QListWidget()
        records_layout.addWidget(self.records)
        add_button = QPushButton("新增实验记录")
        add_button.clicked.connect(self.record_requested)
        records_layout.addWidget(add_button, alignment=Qt.AlignmentFlag.AlignRight)
        self.tabs.addTab(records, "实验记录")

        parameters = QWidget()
        parameters_layout = QVBoxLayout(parameters)
        self.parameters = QTableWidget(0, 3)
        self.parameters.setHorizontalHeaderLabels(["参数", "值", "单位"])
        self.parameters.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        parameters_layout.addWidget(self.parameters)
        save_button = QPushButton("保存参数")
        save_button.clicked.connect(self.save_requested)
        parameters_layout.addWidget(save_button, alignment=Qt.AlignmentFlag.AlignRight)
        self.tabs.addTab(parameters, "参数调整")

        visualization = QWidget()
        visualization_layout = QVBoxLayout(visualization)
        metric_row = QHBoxLayout()
        metric_row.addWidget(QLabel("指标"))
        self.metric = QComboBox()
        self.metric.currentTextChanged.connect(self._metric_changed)
        metric_row.addWidget(self.metric)
        metric_row.addStretch()
        visualization_layout.addLayout(metric_row)
        self.chart = ResultChart()
        visualization_layout.addWidget(self.chart)
        self.tabs.addTab(visualization, "可视化")
        self._project: dict[str, Any] | None = None

    def set_project(self, project: dict[str, Any]) -> None:
        self._project = project
        self.project_id = project["id"]
        self.title.setText(project["name"])
        self.summary.setText(project["summary"])
        self.details.setText(
            f"引擎：{project['engine']}\n状态：{project['status']}\n源码/结果目录：{project['source_path']}"
        )
        self.parameters.setRowCount(len(project["parameters"]))
        for row, parameter in enumerate(project["parameters"]):
            name = QTableWidgetItem(parameter["name"])
            name.setFlags(name.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.parameters.setItem(row, 0, name)
            self.parameters.setItem(row, 1, QTableWidgetItem(parameter["value"]))
            self.parameters.setItem(row, 2, QTableWidgetItem(parameter["unit"]))
        self.records.clear()
        for record in reversed(ordered_records(project)):
            metrics = ", ".join(
                f"{item['name']}={item['value']:.6g} {item['unit']}" for item in record.get("metrics", [])
            )
            item = QListWidgetItem(
                f"[{record['status']}] {record['title']}\n{record['notes']}"
                + (f"\n{metrics}" if metrics else "")
            )
            item.setSizeHint(QSize(0, 92))
            self.records.addItem(item)
        metric_names: list[str] = []
        for record in project["records"]:
            for metric in record.get("metrics", []):
                if metric["name"] not in metric_names:
                    metric_names.append(metric["name"])
        self.metric.blockSignals(True)
        self.metric.clear()
        self.metric.addItems(metric_names)
        self.metric.blockSignals(False)
        self._metric_changed(self.metric.currentText())

    def parameter_rows(self) -> list[tuple[str, str, str]]:
        values = []
        for row in range(self.parameters.rowCount()):
            values.append(
                tuple(self.parameters.item(row, column).text() for column in range(3))
            )
        return values

    def _metric_changed(self, metric_name: str) -> None:
        points = metric_series(self._project, metric_name) if self._project and metric_name else []
        self.chart.set_series(metric_name or "指标", points)


class MainWindow(QMainWindow):
    def __init__(self, store: JsonStore) -> None:
        super().__init__()
        self.store = store
        self.state = store.load()
        self.setWindowTitle("NLabSim · NeuroLab Simulation")
        self.resize(1120, 720)
        self.setMinimumSize(900, 600)
        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        self.stack = QStackedWidget()
        layout.addWidget(self.stack)
        self.welcome_page = WelcomePage()
        self.projects_page = ProjectsPage()
        self.project_page = ProjectPage()
        self.stack.addWidget(self.welcome_page)
        self.stack.addWidget(self.projects_page)
        self.stack.addWidget(self.project_page)
        self.welcome_page.manage_requested.connect(self.show_projects)
        self.projects_page.back_requested.connect(lambda: self.stack.setCurrentWidget(self.welcome_page))
        self.projects_page.open_requested.connect(self.show_project)
        self.projects_page.import_requested.connect(self.import_data)
        self.projects_page.export_requested.connect(self.export_data)
        self.project_page.back_requested.connect(self.show_projects)
        self.project_page.save_requested.connect(self.save_parameters)
        self.project_page.record_requested.connect(self.add_experiment_record)
        self.setStyleSheet(STYLE)
        self.statusBar().showMessage(f"数据：{self.store.path}")

    def show_projects(self) -> None:
        self.projects_page.set_projects(self.state["projects"])
        self.stack.setCurrentWidget(self.projects_page)

    def show_project(self, project_id: str) -> None:
        self.project_page.set_project(find_project(self.state, project_id))
        self.stack.setCurrentWidget(self.project_page)

    def save_parameters(self) -> None:
        try:
            for name, value, unit in self.project_page.parameter_rows():
                update_parameter(self.state, self.project_page.project_id, name, value, unit)
            self.store.save(self.state)
            self.statusBar().showMessage("参数已保存", 4000)
        except (ValueError, OSError) as error:
            QMessageBox.critical(self, "保存失败", str(error))

    def add_experiment_record(self) -> None:
        dialog = RecordDialog(self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        title, status, notes = dialog.values()
        try:
            add_record(self.state, self.project_page.project_id, title, status, notes)
            self.store.save(self.state)
            self.show_project(self.project_page.project_id)
        except (ValueError, OSError) as error:
            QMessageBox.critical(self, "新增失败", str(error))

    def export_data(self) -> None:
        filename, _ = QFileDialog.getSaveFileName(self, "导出 NLabSim 数据", "NLabSim-data.json", "JSON (*.json)")
        if not filename:
            return
        try:
            self.store.export_to(Path(filename), self.state)
            self.statusBar().showMessage(f"已导出：{filename}", 5000)
        except OSError as error:
            QMessageBox.critical(self, "导出失败", str(error))

    def import_data(self) -> None:
        filename, _ = QFileDialog.getOpenFileName(self, "导入 NLabSim 数据", "", "JSON (*.json)")
        if not filename:
            return
        try:
            self.state = self.store.import_from(Path(filename))
            self.show_projects()
            self.statusBar().showMessage(f"已导入：{filename}", 5000)
        except (OSError, ValueError) as error:
            QMessageBox.critical(self, "导入失败", str(error))


def preview() -> int:
    app = QApplication.instance() or QApplication([])
    window = MainWindow(JsonStore())
    window.show()
    return app.exec()
