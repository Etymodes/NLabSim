from __future__ import annotations

from html import escape
import json
from pathlib import Path
import sys
from typing import Any
from uuid import uuid4

from PySide6.QtCore import QProcess, QSize, Qt, Signal
from PySide6.QtGui import QAction, QFont, QIcon, QPixmap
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
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from . import __version__
from .catalog import GROUP_TITLES, project_metadata
from .eeg_player import EegExperimentPlayer
from .model import (
    add_record,
    copy_state,
    find_project,
    ordered_records,
    update_parameter,
)
from .parameter_editor import ParameterEditor
from .resources import icon_path, logo_path
from .simulations import run_project
from .scientific_artifacts import validate_artifacts
from .storage import JsonStore
from .visualization_panel import VisualizationPanel
from .workflow_widget import WorkflowWidget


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
        layout.setContentsMargins(80, 36, 80, 48)
        layout.addStretch()
        self.logo = QLabel()
        self.logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.logo.setStyleSheet("background: white; border-radius: 12px; padding: 8px;")
        pixmap = QPixmap(str(logo_path()))
        if not pixmap.isNull():
            self.logo.setPixmap(
                pixmap.scaled(
                    280,
                    280,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
        title = heading("NeuroLab Simulation", 28)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle = QLabel("闫天翼大组 ABCD 仿真、分析、训练与调度工作台")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        boundary = QLabel("ABCD 为组内映射；公开资料仅用于核实研究方向与技术边界")
        boundary.setAlignment(Qt.AlignmentFlag.AlignCenter)
        boundary.setStyleSheet("color: #60717e;")
        button = QPushButton("项目管理")
        button.setMinimumWidth(180)
        button.clicked.connect(self.manage_requested)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(button)
        row.addStretch()
        layout.addWidget(self.logo, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addSpacing(12)
        layout.addWidget(title)
        layout.addSpacing(12)
        layout.addWidget(subtitle)
        layout.addSpacing(6)
        layout.addWidget(boundary)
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
        self._all_projects: list[dict[str, Any]] = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(34, 28, 34, 28)
        top = QHBoxLayout()
        back = QPushButton("返回")
        back.setProperty("secondary", True)
        back.clicked.connect(self.back_requested)
        top.addWidget(back)
        top.addWidget(heading("ABCD 仿真与分析任务"))
        top.addStretch()
        top.addWidget(QLabel("分组"))
        self.group_filter = QComboBox()
        self.group_filter.addItem("全部", "")
        for group, title in GROUP_TITLES.items():
            self.group_filter.addItem(f"{group}组 · {title}", group)
        self.group_filter.currentIndexChanged.connect(lambda _index: self._refresh())
        top.addWidget(self.group_filter)
        import_button = QPushButton("导入 JSON")
        export_button = QPushButton("导出 JSON")
        import_button.clicked.connect(self.import_requested)
        export_button.clicked.connect(self.export_requested)
        top.addWidget(import_button)
        top.addWidget(export_button)
        layout.addLayout(top)
        self.count = QLabel()
        self.count.setStyleSheet("color: #60717e;")
        layout.addWidget(self.count)
        self.projects = QListWidget()
        self.projects.setSpacing(5)
        self.projects.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.projects.itemDoubleClicked.connect(self._open_item)
        layout.addWidget(self.projects, 1)
        open_button = QPushButton("打开选中项目")
        open_button.clicked.connect(self._open_selected)
        layout.addWidget(open_button, alignment=Qt.AlignmentFlag.AlignRight)

    def set_projects(self, projects: list[dict[str, Any]]) -> None:
        self._all_projects = projects
        self._refresh()

    def _refresh(self) -> None:
        self.projects.clear()
        selected_group = self.group_filter.currentData()
        visible = [
            project
            for project in self._all_projects
            if not selected_group or project_metadata(project["id"])["group"] == selected_group
        ]
        for project in visible:
            metadata = project_metadata(project["id"])
            item = QListWidgetItem(
                f"[{metadata['code']}] {project['name']}    ·    {metadata['job_type']}    ·    {project['status']}\n"
                f"{project['summary']}"
            )
            item.setData(Qt.ItemDataRole.UserRole, project["id"])
            item.setSizeHint(QSize(0, 76))
            self.projects.addItem(item)
        self.count.setText(f"显示 {len(visible)} / {len(self._all_projects)} 项")
        if self.projects.count():
            self.projects.setCurrentRow(0)

    def _open_selected(self) -> None:
        item = self.projects.currentItem()
        if item:
            self.open_requested.emit(item.data(Qt.ItemDataRole.UserRole))

    def _open_item(self, item: QListWidgetItem) -> None:
        self.open_requested.emit(item.data(Qt.ItemDataRole.UserRole))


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


class AboutDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("关于 NLabSim")
        self.setWindowIcon(QIcon(str(icon_path())))
        self.setMinimumWidth(520)
        layout = QVBoxLayout(self)
        logo = QLabel()
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pixmap = QPixmap(str(logo_path()))
        if not pixmap.isNull():
            logo.setPixmap(
                pixmap.scaled(
                    220,
                    220,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
        title = heading(f"NLabSim {__version__}", 22)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        description = QLabel(
            "神经工程与生物医学仿真本地工作台\n"
            "52 项 ABCD 组内任务 · 14 个内置降阶模型 · 真实 M/EEG worker 与 EEG 实验播放器\n\n"
            "ABCD 为组内映射，并非北京理工大学官网正式分组。\n"
            "内置结果用于算法冒烟、参数预演和教学，不用于患者诊断、疗效或安全判断。"
        )
        description.setAlignment(Qt.AlignmentFlag.AlignCenter)
        description.setWordWrap(True)
        close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close.rejected.connect(self.reject)
        layout.addWidget(logo)
        layout.addWidget(title)
        layout.addWidget(description)
        layout.addWidget(close)


class ProjectPage(QWidget):
    back_requested = Signal()
    save_requested = Signal()
    record_requested = Signal()
    run_requested = Signal()
    meeg_requested = Signal()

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
        self.details.setWordWrap(True)
        self.boundary = QLabel()
        self.boundary.setWordWrap(True)
        self.boundary.setStyleSheet("color: #455866;")
        self.evidence = QLabel()
        self.evidence.setOpenExternalLinks(True)
        self.evidence.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        self.run_button = QPushButton("运行内置降阶演示")
        self.run_button.clicked.connect(self.run_requested)
        self.meeg_button = QPushButton("运行真实 M/EEG 科学分析")
        self.meeg_button.clicked.connect(self.meeg_requested)
        overview_layout.addWidget(self.summary)
        overview_layout.addWidget(self.details)
        overview_layout.addWidget(self.boundary)
        overview_layout.addWidget(self.evidence)
        overview_layout.addWidget(self.run_button, alignment=Qt.AlignmentFlag.AlignLeft)
        overview_layout.addWidget(self.meeg_button, alignment=Qt.AlignmentFlag.AlignLeft)
        overview_layout.addStretch()
        self.tabs.addTab(overview, "项目操作")

        self.workflow = WorkflowWidget()
        self.tabs.addTab(self.workflow, "原理与流程")

        records = QWidget()
        records_layout = QVBoxLayout(records)
        self.records = QListWidget()
        self.records.setWordWrap(True)
        records_layout.addWidget(self.records)
        add_button = QPushButton("新增实验记录")
        add_button.clicked.connect(self.record_requested)
        records_layout.addWidget(add_button, alignment=Qt.AlignmentFlag.AlignRight)
        self.tabs.addTab(records, "实验记录")

        parameters = QWidget()
        parameters_layout = QVBoxLayout(parameters)
        self.parameter_status = QLabel("参数规范加载中")
        self.parameter_status.setStyleSheet("color: #60717e;")
        parameters_layout.addWidget(self.parameter_status)
        self.parameters = ParameterEditor()
        parameters_layout.addWidget(self.parameters)
        parameter_buttons = QHBoxLayout()
        validate_button = QPushButton("验证全部参数")
        validate_button.setProperty("secondary", True)
        validate_button.clicked.connect(self._validate_parameters)
        reset_button = QPushButton("全部恢复默认")
        reset_button.setProperty("secondary", True)
        reset_button.clicked.connect(self._reset_parameters)
        save_button = QPushButton("保存参数")
        save_button.clicked.connect(self.save_requested)
        parameter_buttons.addWidget(validate_button)
        parameter_buttons.addWidget(reset_button)
        parameter_buttons.addStretch()
        parameter_buttons.addWidget(save_button)
        parameters_layout.addLayout(parameter_buttons)
        self.tabs.addTab(parameters, "参数调整")

        self.visualization = VisualizationPanel()
        self.tabs.addTab(self.visualization, "可视化")
        self.eeg_player = EegExperimentPlayer()
        self.eeg_player_tab = self.tabs.addTab(self.eeg_player, "EEG 实验播放器")
        self._project: dict[str, Any] | None = None

    def set_project(self, project: dict[str, Any]) -> None:
        self._project = project
        self.project_id = project["id"]
        metadata = project_metadata(project["id"])
        self.title.setText(project["name"])
        self.summary.setText(project["summary"])
        self.details.setText(
            f"编号：{metadata['code']}　分组：{metadata['group']}组 · {metadata['group_title']}\n"
            f"任务类型：{metadata['job_type']}　阶段：{metadata['phase']}\n"
            f"引擎：{project['engine']}\n状态：{project['status']}\n"
            f"输入：{metadata['inputs']}\n输出：{metadata['outputs']}\n"
            f"依赖：{metadata['requirements']}\n"
            f"源码/结果目录：{project['source_path'] or '尚未绑定'}"
        )
        self.boundary.setText(f"可信边界：{metadata['fidelity']}")
        evidence = metadata.get("evidence", "")
        evidence_level = metadata.get("evidence_level", "未分类")
        if evidence:
            links = [f'<a href="{escape(evidence, quote=True)}">主要依据</a>']
            links.extend(
                f'<a href="{escape(url, quote=True)}">补充依据 {index}</a>'
                for index, url in enumerate(metadata.get("additional_evidence", []), start=1)
            )
            self.evidence.setText(f"依据类型：{escape(evidence_level)}　" + "　".join(links))
        else:
            self.evidence.setText("公开依据：未绑定")
        self.run_button.setVisible(bool(metadata.get("runner")))
        is_meeg_project = project["id"] == "a02-eeg-state-analysis"
        self.meeg_button.setVisible(is_meeg_project)
        self.tabs.setTabVisible(self.eeg_player_tab, is_meeg_project)
        specs = metadata.get("parameter_specs", [])
        self.parameters.set_parameters(project["parameters"], specs)
        mne_file = next(
            (item["value"] for item in project["parameters"] if item["name"] == "mne_file"),
            "",
        )
        self.eeg_player.set_source_path(mne_file if is_meeg_project else "")
        self.parameter_status.setText(
            f"共 {len(specs)} 项结构化参数；* 为运行时必需。保存允许外部文件路径暂时为空，严格验证会提示。"
        )
        self.records.clear()
        for record in reversed(ordered_records(project)):
            metrics = ", ".join(
                f"{item['name']}={item['value']:.6g} {item['unit']}" for item in record.get("metrics", [])
            )
            plot_note = f" · {len(record.get('plots', []))} 张结果图" if record.get("plots") else ""
            artifact_note = (
                f" · {len(record.get('artifacts', []))} 个科学产物"
                if record.get("artifacts")
                else ""
            )
            analysis_note = record.get("analysis", "").strip()
            item = QListWidgetItem(
                f"[{record['status']}] {record['title']}{plot_note}{artifact_note}\n{record['notes']}"
                + (f"\n{metrics}" if metrics else "")
                + (f"\n学术分析：{analysis_note}" if analysis_note else "")
            )
            item.setSizeHint(QSize(0, 132 if analysis_note else 92))
            self.records.addItem(item)
        self.visualization.set_project(project, metadata)
        self.workflow.set_steps(
            metadata.get("workflow", []),
            f"{metadata['code']} · {project['name']} · 实验结构",
        )

    def parameter_rows(self, *, strict_required: bool = False) -> list[tuple[str, str, str]]:
        return self.parameters.values(strict_required=strict_required)

    def _validate_parameters(self) -> None:
        errors = self.parameters.validate_current(strict_required=True)
        if errors:
            QMessageBox.warning(self, "参数仍不完整", "\n".join(errors[:12]))
            return
        QMessageBox.information(self, "参数验证", "所有参数均通过单字段验证。跨参数约束将在运行器或外部适配器中再次检查。")

    def _reset_parameters(self) -> None:
        answer = QMessageBox.question(
            self,
            "恢复默认参数",
            "只重置当前界面；点击“保存参数”后才会写入数据。是否继续？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.parameters.reset_all()


class MainWindow(QMainWindow):
    def __init__(self, store: JsonStore, state: dict[str, Any] | None = None) -> None:
        super().__init__()
        self.store = store
        self.state = store.load() if state is None else copy_state(state)
        self._mne_process: QProcess | None = None
        self._mne_context: dict[str, Any] | None = None
        self.setWindowTitle("NLabSim · NeuroLab Simulation")
        self.setWindowIcon(QIcon(str(icon_path())))
        self.resize(1360, 840)
        self.setMinimumSize(1050, 680)
        about_action = QAction("关于 NLabSim", self)
        about_action.triggered.connect(lambda: AboutDialog(self).exec())
        self.menuBar().addMenu("帮助").addAction(about_action)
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
        self.project_page.run_requested.connect(self.run_builtin_simulation)
        self.project_page.meeg_requested.connect(self.run_meeg_analysis)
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
            candidate = copy_state(self.state)
            for name, value, unit in self.project_page.parameter_rows():
                update_parameter(candidate, self.project_page.project_id, name, value, unit)
            self.store.save(candidate)
            self.state = candidate
            self.statusBar().showMessage("参数已保存", 4000)
        except (ValueError, OSError) as error:
            QMessageBox.critical(self, "保存失败", str(error))

    def add_experiment_record(self) -> None:
        dialog = RecordDialog(self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        title, status, notes = dialog.values()
        try:
            candidate = copy_state(self.state)
            add_record(candidate, self.project_page.project_id, title, status, notes)
            self.store.save(candidate)
            self.state = candidate
            self.show_project(self.project_page.project_id)
        except (ValueError, OSError) as error:
            QMessageBox.critical(self, "新增失败", str(error))

    def run_builtin_simulation(self) -> None:
        self.project_page.run_button.setEnabled(False)
        try:
            candidate = copy_state(self.state)
            for name, value, unit in self.project_page.parameter_rows(strict_required=True):
                update_parameter(candidate, self.project_page.project_id, name, value, unit)
            project = find_project(candidate, self.project_page.project_id)
            result = run_project(project)
            add_record(
                candidate,
                project["id"],
                result["title"],
                result["status"],
                result["notes"],
                result["metrics"],
                result["plots"],
                result["analysis"],
                result["steps"],
                result["provenance"],
            )
            self.store.save(candidate)
            self.state = candidate
            self.show_project(project["id"])
            self.statusBar().showMessage("内置降阶演示完成并已记录", 5000)
        except (ValueError, OSError) as error:
            QMessageBox.critical(self, "运行失败", str(error))
        finally:
            self.project_page.run_button.setEnabled(True)

    def run_meeg_analysis(self) -> None:
        if self._mne_process is not None:
            QMessageBox.information(self, "M/EEG 分析运行中", "当前已有一个 MNE worker 在运行。")
            return
        self.project_page.meeg_button.setEnabled(False)
        try:
            rows = self.project_page.parameter_rows(strict_required=True)
            parameters = {name: value for name, value, _unit in rows}

            source_path = Path(parameters["mne_file"]).expanduser().resolve()
            artifact_root = Path(parameters["artifact_directory"]).expanduser().resolve()
            if not source_path.is_file():
                raise ValueError(f"MNE 源文件不存在：{source_path}")
            if artifact_root.exists() and not artifact_root.is_dir():
                raise ValueError(f"科学 artifact 路径不是目录：{artifact_root}")
            run_directory = artifact_root / f"nlabsim-meeg-{uuid4()}"
            run_directory.mkdir(parents=True, exist_ok=False)
            request_path = run_directory / "analysis-request.json"
            manifest_path = run_directory / "manifest.json"
            source_kind = parameters.get("source_kind", "auto").strip().lower()
            analysis_mode = parameters.get("analysis_mode", "raw_qc").strip().lower()
            request = {
                "project_id": self.project_page.project_id,
                "title": f"{analysis_mode} · {source_path.name}",
                "source_path": str(source_path),
                "source_kind": source_kind,
                "analysis_mode": analysis_mode,
                "output_dir": str(run_directory),
                "parameters": parameters,
            }
            request_path.write_text(
                json.dumps(request, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                encoding="utf-8",
            )
            state_project = find_project(self.state, self.project_page.project_id)
            baseline_parameters = {
                item["name"]: (item["value"], item["unit"])
                for item in state_project["parameters"]
            }
            process = QProcess(self)
            process.setProcessChannelMode(QProcess.ProcessChannelMode.SeparateChannels)
            process.errorOccurred.connect(self._mne_process_error)
            process.finished.connect(self._mne_process_finished)
            self._mne_process = process
            self._mne_context = {
                "project_id": self.project_page.project_id,
                "parameter_rows": rows,
                "baseline_parameters": baseline_parameters,
                "baseline_source_path": state_project["source_path"],
                "source_path": str(source_path),
                "manifest_path": manifest_path,
                "run_directory": run_directory,
            }
            process.start(
                sys.executable,
                [
                    "-m",
                    "nlabsim.mne_worker",
                    "--request",
                    str(request_path),
                    "--manifest",
                    str(manifest_path),
                ],
            )
            self.statusBar().showMessage(
                f"MNE worker 正在后台运行：{analysis_mode} · {source_path.name}"
            )
        except (KeyError, ValueError, OSError) as error:
            self.project_page.meeg_button.setEnabled(True)
            QMessageBox.critical(self, "无法启动 M/EEG 分析", str(error))

    def _mne_process_error(self, error: QProcess.ProcessError) -> None:
        if error != QProcess.ProcessError.FailedToStart or self._mne_process is None:
            return
        detail = self._mne_process.errorString()
        self._clear_mne_process()
        self.statusBar().showMessage("MNE worker 启动失败", 8000)
        QMessageBox.critical(self, "MNE worker 启动失败", detail)

    def _mne_process_finished(
        self, exit_code: int, _exit_status: QProcess.ExitStatus
    ) -> None:
        process = self._mne_process
        context = self._mne_context
        if process is None or context is None:
            return
        standard_output = bytes(process.readAllStandardOutput()).decode("utf-8", errors="replace")
        standard_error = bytes(process.readAllStandardError()).decode("utf-8", errors="replace")
        manifest_path = Path(context["manifest_path"])
        try:
            if exit_code != 0:
                detail = standard_error.strip() or standard_output.strip() or f"退出码 {exit_code}"
                raise ValueError(detail[-4000:])
            if not manifest_path.is_file():
                raise ValueError("MNE worker 返回成功，但没有生成 manifest.json。")
            payload = json.loads(manifest_path.read_text(encoding="utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("MNE worker manifest 顶层必须是对象。")
            artifacts = validate_artifacts(payload.get("artifacts", []))
            if not artifacts:
                raise ValueError("MNE worker 没有生成可登记的科学产物。")
            notes = payload.get("notes", "")
            if isinstance(notes, list):
                notes = "；".join(str(item) for item in notes)
            if not isinstance(notes, str):
                raise ValueError("MNE worker notes 必须是字符串或字符串列表。")
            status = str(payload.get("status", "PASS"))
            if status.lower() == "success":
                status = "PASS"
            candidate = copy_state(self.state)
            project = find_project(candidate, context["project_id"])
            if project["source_path"] == context["baseline_source_path"]:
                project["source_path"] = context["source_path"]
            current_parameters = {
                item["name"]: (item["value"], item["unit"])
                for item in project["parameters"]
            }
            for name, value, unit in context["parameter_rows"]:
                if current_parameters.get(name) == context["baseline_parameters"].get(name):
                    update_parameter(candidate, context["project_id"], name, value, unit)
            record = add_record(
                candidate,
                context["project_id"],
                str(payload.get("title", "M/EEG 科学分析")),
                status,
                notes,
                metrics=payload.get("metrics", []),
                plots=payload.get("plots", []),
                analysis=str(payload.get("analysis", "")),
                steps=payload.get("steps", []),
                provenance=payload.get("provenance", {}),
                artifacts=artifacts,
            )
            record["parameters"] = [
                {"name": name, "value": value, "unit": unit}
                for name, value, unit in context["parameter_rows"]
            ]
            self.store.save(candidate)
            self.state = candidate
            self.show_project(context["project_id"])
            self.statusBar().showMessage(
                f"M/EEG 科学分析完成：已登记 {len(artifacts)} 个可校验产物", 8000
            )
        except (ValueError, OSError, json.JSONDecodeError) as error:
            self.statusBar().showMessage("M/EEG 分析失败；未写入实验记录", 8000)
            QMessageBox.critical(
                self,
                "M/EEG 分析失败",
                f"未写入实验记录。运行目录保留用于诊断：\n{context['run_directory']}\n\n{error}",
            )
        finally:
            self._clear_mne_process()

    def _clear_mne_process(self) -> None:
        process = self._mne_process
        self._mne_process = None
        self._mne_context = None
        self.project_page.meeg_button.setEnabled(True)
        if process is not None:
            process.deleteLater()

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
        answer = QMessageBox.question(
            self,
            "确认导入",
            "导入将替换当前数据；NLabSim 会先保留 before-import 备份。是否继续？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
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
