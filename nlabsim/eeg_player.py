from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from typing import Any

from PySide6.QtCore import QPointF, QProcess, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from .eeg_player_payload import validate_playback_payload
from .workflow_widget import WorkflowWidget

_PLAYER_STEPS = [
    {
        "id": "source",
        "title": "验证真实 EEG 源文件",
        "principle": "可追溯回放必须先确认输入是实际存在的 MNE Epochs FIF，而不是界面临时生成的波形。",
        "inputs": ["*-epo.fif 文件路径", "用户选择的试次编号"],
        "operation": "后台进程解析绝对路径、文件类型和试次范围；界面进程不导入 MNE。",
        "outputs": ["已验证源路径", "待加载试次索引"],
        "analysis": "v0.5 只播放 Epochs FIF；Raw BDF、EXG 联动和多文件批处理将在后续切片接入。",
    },
    {
        "id": "epochs",
        "title": "读取 Epoch 与采样轴",
        "principle": "一个 Epoch 是与一次实验试次对齐的通道×时间矩阵；采样率决定相邻样本的时间间隔。",
        "inputs": ["MNE Epochs", "epoch_index"],
        "operation": "只加载指定试次，读取采样率、时间轴、事件代码、通道名和坏道标记。",
        "outputs": ["真实 EEG 矩阵（V）", "严格递增的时间轴"],
        "analysis": "界面将伏特换算为 µV 以便阅读，不修改原始 FIF，也不把单试次波形当成统计结论。",
    },
    {
        "id": "geometry",
        "title": "核对鼻尖朝上的电极几何",
        "principle": "头图中的 x 轴对应左右、y 轴对应后—前；y 为正绘制在上方，因此鼻尖始终朝上。",
        "inputs": ["Info 中的通道坐标", "BioSemi 128 标准帽模板（仅在文件缺坐标时）"],
        "operation": "归一化头皮平面坐标并保留几何来源；模板坐标明确标记为非个体数字化位置。",
        "outputs": ["全部 EEG 电极点", "额/中央/顶/枕/颞的头皮覆盖标签"],
        "analysis": "电极测量的是体积传导后的头皮电位；单个电极不等同于皮层脑区。脑区解释必须进入 A04 源定位。",
    },
    {
        "id": "events",
        "title": "绑定条件、方向与实验阶段",
        "principle": "ds003626 的 EEG Epochs 与同目录 events.dat 按行一一对应，标签不能靠文件名猜测。",
        "inputs": ["FIF 事件代码", "同目录 events.dat"],
        "operation": "核对标签行数与 epoch 数；只有完全一致才绑定条件、方向和 session。",
        "outputs": ["出声/内言语/视觉想象条件", "上/下/右/左方向", "session"],
        "analysis": "实验协议的试次时间为集中注视 0–0.5 s、提示 0.5–1 s、执行 1–3.5 s、放松 3.5–4.5 s；原始 Epochs 以方向提示为 0，因此对应显示轴 −0.5–0、0–0.5、0.5–3、3–4 s。",
    },
    {
        "id": "payload",
        "title": "构建有边界的显示数据",
        "principle": "显示层需要足够的数据重现真实形状，同时必须限制通道数、采样点和非有限值。",
        "inputs": ["EEG µV 矩阵", "电极坐标", "事件标签"],
        "operation": "验证有限值，选取最多 12 个空间代表通道用于堆叠波形；全部 EEG 通道仍参与当前采样点头图。",
        "outputs": ["同步回放 payload", "98% 分位显示标尺", "来源与警告"],
        "analysis": "代表通道只为避免 128 条曲线互相遮挡，不是特征选择，也不改变后续算法使用全部通道的可能性。",
    },
    {
        "id": "replay",
        "title": "同步播放波形、时间线与头图",
        "principle": "同一个播放游标驱动实验阶段、堆叠波形和全部电极的瞬时电位，保证三种视图时间一致。",
        "inputs": ["validated playback payload", "播放速度与当前样本"],
        "operation": "Qt 定时器按采样率推进；波形逐步展开，鼻尖朝上头图同步更新蓝—白—红瞬时电位。",
        "outputs": ["可暂停、单步和重置的实验回放", "当前阶段、通道和 µV 值"],
        "analysis": "这是数据回放与算法讲解，不是假装在线采集或实时分类；v0.5 尚不输出解码结果。",
    },
]


def _potential_color(value: float, scale: float) -> QColor:
    normalized = max(-1.0, min(1.0, value / max(scale, 1e-9)))
    if normalized < 0:
        fraction = normalized + 1.0
        return QColor(
            round(35 + 220 * fraction),
            round(92 + 163 * fraction),
            255,
        )
    return QColor(
        255,
        round(255 - 190 * normalized),
        round(255 - 210 * normalized),
    )


class EegPlaybackCanvas(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._payload: dict[str, Any] | None = None
        self._index = 0
        self.setMinimumSize(760, 410)

    def set_payload(self, payload: dict[str, Any]) -> None:
        self._payload = validate_playback_payload(payload)
        self._index = 0
        self.update()

    def set_index(self, index: int) -> None:
        if self._payload is None:
            return
        self._index = max(0, min(int(index), len(self._payload["times_s"]) - 1))
        self.update()

    def current_index(self) -> int:
        return self._index

    def sample_count(self) -> int:
        return len(self._payload["times_s"]) if self._payload else 0

    def paintEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor("white"))
        if self._payload is None:
            painter.setPen(QColor("#60717e"))
            painter.drawText(
                self.rect(),
                Qt.AlignmentFlag.AlignCenter,
                "选择 ds003626 的 *_eeg-epo.fif，然后点击“载入试次”\n真实 EEG 波形、实验阶段和鼻尖朝上头图将在这里同步播放",
            )
            return
        target = QRectF(self.rect()).adjusted(12, 8, -12, -10)
        header = QRectF(target.left(), target.top(), target.width(), 50)
        timeline = QRectF(target.left(), header.bottom() + 4, target.width(), 78)
        body_top = timeline.bottom() + 10
        waveform_width = target.width() * 0.68
        waveform = QRectF(target.left(), body_top, waveform_width - 8, target.bottom() - body_top)
        scalp = QRectF(waveform.right() + 16, body_top, target.right() - waveform.right() - 16, target.bottom() - body_top)
        self._draw_header(painter, header)
        self._draw_timeline(painter, timeline)
        self._draw_waveforms(painter, waveform)
        self._draw_scalp(painter, scalp)

    def _phase(self, time_s: float) -> str:
        assert self._payload is not None
        for phase in self._payload["phases"]:
            if phase["start_s"] <= time_s <= phase["end_s"] + 1e-9:
                return phase["label"]
        return "阶段间隔"

    def _draw_header(self, painter: QPainter, area: QRectF) -> None:
        assert self._payload is not None
        payload = self._payload
        trial = payload["trial"]
        time_s = payload["times_s"][self._index]
        title_font = QFont(painter.font())
        title_font.setBold(True)
        title_font.setPointSizeF(max(10.0, title_font.pointSizeF() + 1.5))
        painter.setFont(title_font)
        painter.setPen(QColor("#153b52"))
        painter.drawText(
            QRectF(area.left(), area.top(), area.width(), 24),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            f"{payload['dataset_id']} · Epoch {trial['epoch_index'] + 1}/{payload['source']['n_epochs']} · {trial['event_label']}",
        )
        body_font = QFont(title_font)
        body_font.setBold(False)
        body_font.setPointSizeF(max(8.0, body_font.pointSizeF() - 2.0))
        painter.setFont(body_font)
        painter.setPen(QColor("#60717e"))
        painter.drawText(
            QRectF(area.left(), area.top() + 25, area.width(), 22),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            f"t={time_s:.3f} s · {self._phase(time_s)} · {payload['source']['sfreq_hz']:.3g} Hz · {len(payload['channels'])} EEG 通道 · 单位 µV",
        )

    def _draw_timeline(self, painter: QPainter, area: QRectF) -> None:
        assert self._payload is not None
        times = self._payload["times_s"]
        start, end = times[0], times[-1]
        bar = area.adjusted(6, 22, -6, -23)
        colors = (QColor("#dceaf2"), QColor("#f6d58f"), QColor("#a9d7c8"), QColor("#cfc6e8"))
        painter.setPen(QColor("#455866"))
        painter.drawText(QRectF(area.left(), area.top(), area.width(), 18), Qt.AlignmentFlag.AlignLeft, "实验时间线")
        for phase_index, phase in enumerate(self._payload["phases"]):
            left = bar.left() + (phase["start_s"] - start) / (end - start) * bar.width()
            right = bar.left() + (phase["end_s"] - start) / (end - start) * bar.width()
            phase_rect = QRectF(left, bar.top(), max(1.0, right - left), bar.height())
            painter.fillRect(phase_rect, colors[phase_index % len(colors)])
            painter.setPen(QColor("#294452"))
            painter.drawText(phase_rect.adjusted(3, 0, -3, 0), Qt.AlignmentFlag.AlignCenter, phase["label"])
        painter.setPen(QPen(QColor("#455866"), 1.0))
        painter.drawRect(bar)
        current = bar.left() + (times[self._index] - start) / (end - start) * bar.width()
        painter.setPen(QPen(QColor("#d1495b"), 2.2))
        painter.drawLine(QPointF(current, bar.top() - 5), QPointF(current, bar.bottom() + 5))
        painter.setPen(QColor("#60717e"))
        painter.drawText(QRectF(bar.left(), bar.bottom() + 5, 90, 18), Qt.AlignmentFlag.AlignLeft, f"{start:.2f} s")
        painter.drawText(QRectF(bar.right() - 90, bar.bottom() + 5, 90, 18), Qt.AlignmentFlag.AlignRight, f"{end:.2f} s")

    def _draw_waveforms(self, painter: QPainter, area: QRectF) -> None:
        assert self._payload is not None
        payload = self._payload
        times = payload["times_s"]
        indices = payload["waveform_indices"]
        scale = payload["display_scale_uv"]
        painter.fillRect(area, QColor("#fbfcfd"))
        painter.setPen(QPen(QColor("#dfe7ef"), 1))
        painter.drawRect(area)
        label_width = 72.0
        value_width = 70.0
        graph = area.adjusted(label_width, 22, -value_width, -12)
        painter.setPen(QColor("#455866"))
        painter.drawText(QRectF(area.left() + 8, area.top() + 2, area.width() - 16, 18), Qt.AlignmentFlag.AlignLeft, f"代表通道真实波形 · 标尺 ±{scale:.3g} µV")
        row_height = graph.height() / len(indices)
        end_index = self._index + 1
        for row, channel_index in enumerate(indices):
            channel = payload["channels"][channel_index]
            center_y = graph.top() + (row + 0.5) * row_height
            painter.setPen(QPen(QColor("#e7edf2"), 1))
            painter.drawLine(QPointF(graph.left(), center_y), QPointF(graph.right(), center_y))
            painter.setPen(QColor("#455866") if not channel["bad"] else QColor("#b13b4a"))
            painter.drawText(
                QRectF(area.left() + 5, center_y - 10, label_width - 10, 20),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                channel["name"] + ("*" if channel["bad"] else ""),
            )
            data = payload["data_uv"][channel_index]
            path = QPainterPath()
            for sample_index in range(end_index):
                x = graph.left() + sample_index / (len(times) - 1) * graph.width()
                normalized = max(-1.25, min(1.25, data[sample_index] / scale))
                y = center_y - normalized * row_height * 0.36
                if sample_index == 0:
                    path.moveTo(x, y)
                else:
                    path.lineTo(x, y)
            painter.setPen(QPen(QColor("#1769aa"), 1.15))
            painter.drawPath(path)
            painter.setPen(QColor("#455866"))
            painter.drawText(
                QRectF(graph.right() + 5, center_y - 10, value_width - 8, 20),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                f"{data[self._index]:+.2f}",
            )
        cursor_x = graph.left() + self._index / (len(times) - 1) * graph.width()
        painter.setPen(QPen(QColor("#d1495b"), 1.4))
        painter.drawLine(QPointF(cursor_x, graph.top()), QPointF(cursor_x, graph.bottom()))

    def _draw_scalp(self, painter: QPainter, area: QRectF) -> None:
        assert self._payload is not None
        payload = self._payload
        channels = payload["channels"]
        values = [row[self._index] for row in payload["data_uv"]]
        scale = payload["display_scale_uv"]
        painter.fillRect(area, QColor("#fbfcfd"))
        painter.setPen(QPen(QColor("#dfe7ef"), 1))
        painter.drawRect(area)
        painter.setPen(QColor("#455866"))
        painter.drawText(QRectF(area.left() + 8, area.top() + 2, area.width() - 16, 18), Qt.AlignmentFlag.AlignLeft, "鼻尖朝上 · 瞬时头皮电位")
        diameter = min(area.width() - 50, area.height() - 106)
        radius = max(40.0, diameter / 2.0)
        center = QPointF(area.center().x(), area.top() + 42 + radius)
        head = QRectF(center.x() - radius, center.y() - radius, 2 * radius, 2 * radius)
        painter.setPen(QPen(QColor("#294452"), 1.8))
        painter.setBrush(QColor("white"))
        painter.drawEllipse(head)
        nose_left = QPointF(center.x() - radius * 0.13, center.y() - radius * 0.99)
        nose_tip = QPointF(center.x(), center.y() - radius * 1.16)
        nose_right = QPointF(center.x() + radius * 0.13, center.y() - radius * 0.99)
        painter.drawLine(nose_left, nose_tip)
        painter.drawLine(nose_tip, nose_right)
        painter.drawArc(QRectF(center.x() - radius * 1.08, center.y() - radius * 0.25, radius * 0.18, radius * 0.5), 90 * 16, 180 * 16)
        painter.drawArc(QRectF(center.x() + radius * 0.90, center.y() - radius * 0.25, radius * 0.18, radius * 0.5), -90 * 16, 180 * 16)
        selected = set(payload["waveform_indices"])
        positioned = 0
        for index, (channel, value) in enumerate(zip(channels, values)):
            if channel["x"] is None or channel["y"] is None:
                continue
            positioned += 1
            point = QPointF(center.x() + channel["x"] * radius, center.y() - channel["y"] * radius)
            size = 4.1 if index in selected else 3.1
            painter.setBrush(_potential_color(value, scale))
            painter.setPen(QPen(QColor("#17212b") if index in selected else QColor("#60717e"), 1.1 if index in selected else 0.6))
            painter.drawEllipse(point, size, size)
            if channel["bad"]:
                painter.setPen(QPen(QColor("#17212b"), 1.2))
                painter.drawLine(QPointF(point.x() - 3, point.y() - 3), QPointF(point.x() + 3, point.y() + 3))
                painter.drawLine(QPointF(point.x() - 3, point.y() + 3), QPointF(point.x() + 3, point.y() - 3))
        info_top = center.y() + radius + 10
        painter.setPen(QColor("#60717e"))
        if positioned:
            strongest = max(range(len(values)), key=lambda index: abs(values[index]))
            channel = channels[strongest]
            painter.drawText(
                QRectF(area.left() + 8, info_top, area.width() - 16, 20),
                Qt.AlignmentFlag.AlignCenter,
                f"当前绝对幅值最大：{channel['name']} · {channel['scalp_zone']} · {values[strongest]:+.2f} µV",
            )
        else:
            painter.drawText(QRectF(area.left() + 8, info_top, area.width() - 16, 20), Qt.AlignmentFlag.AlignCenter, "源文件没有可绘制电极位置")
        painter.setPen(QColor("#8b4a35"))
        painter.drawText(
            QRectF(area.left() + 8, info_top + 22, area.width() - 16, 38),
            Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
            "圆点＝电极处头皮电位，不是脑区；脑区解释需源定位。",
        )


class EegExperimentPlayer(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._source_path = ""
        self._payload: dict[str, Any] | None = None
        self._process: QProcess | None = None
        self._temporary: tempfile.TemporaryDirectory[str] | None = None
        self._output_path: Path | None = None
        self._stdout_buffer = b""
        self._sample_accumulator = 0.0

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        controls = QHBoxLayout()
        self.source_label = QLabel("尚未选择 EEG Epochs FIF")
        self.source_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.source_label.setStyleSheet("color: #455866;")
        browse = QPushButton("选择 Epochs FIF")
        browse.setProperty("secondary", True)
        browse.clicked.connect(self._browse)
        self.browse_button = browse
        controls.addWidget(self.source_label, 1)
        controls.addWidget(browse)
        controls.addWidget(QLabel("试次"))
        self.epoch_spin = QSpinBox()
        self.epoch_spin.setRange(1, 1)
        controls.addWidget(self.epoch_spin)
        self.load_button = QPushButton("载入试次")
        self.load_button.clicked.connect(self._start_load)
        controls.addWidget(self.load_button)
        self.play_button = QPushButton("播放")
        self.play_button.setEnabled(False)
        self.play_button.clicked.connect(self._toggle_play)
        controls.addWidget(self.play_button)
        self.step_button = QPushButton("单步")
        self.step_button.setProperty("secondary", True)
        self.step_button.setEnabled(False)
        self.step_button.clicked.connect(self._step_once)
        controls.addWidget(self.step_button)
        self.reset_button = QPushButton("重置")
        self.reset_button.setProperty("secondary", True)
        self.reset_button.setEnabled(False)
        self.reset_button.clicked.connect(self._reset)
        controls.addWidget(self.reset_button)
        controls.addWidget(QLabel("速度"))
        self.speed = QComboBox()
        for label, value in (("0.25×", 0.25), ("0.5×", 0.5), ("1×", 1.0), ("2×", 2.0), ("4×", 4.0)):
            self.speed.addItem(label, value)
        self.speed.setCurrentIndex(2)
        controls.addWidget(self.speed)
        layout.addLayout(controls)

        self.status = QLabel("等待真实数据")
        self.status.setWordWrap(True)
        self.status.setStyleSheet("color: #60717e;")
        layout.addWidget(self.status)

        self.splitter = QSplitter(Qt.Orientation.Vertical)
        self.splitter.setChildrenCollapsible(False)
        self.canvas = EegPlaybackCanvas()
        self.splitter.addWidget(self.canvas)
        self.workflow = WorkflowWidget()
        self.workflow.setMinimumHeight(235)
        self.workflow.set_steps(_PLAYER_STEPS, "EEG 实验播放器 · 数据与算法过程")
        self.splitter.addWidget(self.workflow)
        self.splitter.setStretchFactor(0, 3)
        self.splitter.setStretchFactor(1, 2)
        self.splitter.setSizes([500, 300])
        self.splitter.setMinimumHeight(
            self.canvas.minimumHeight()
            + self.workflow.minimumHeight()
            + self.splitter.handleWidth()
        )

        self.content_scroll = QScrollArea()
        self.content_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.content_scroll.setWidgetResizable(True)
        self.content_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.content_scroll.setWidget(self.splitter)
        layout.addWidget(self.content_scroll, 1)

        self.timer = QTimer(self)
        self.timer.setInterval(40)
        self.timer.timeout.connect(self._advance)

    def set_source_path(self, source_path: str) -> None:
        self._source_path = source_path.strip() if isinstance(source_path, str) else ""
        self.source_label.setText(self._source_path or "尚未选择 EEG Epochs FIF")
        self.source_label.setToolTip(self._source_path)

    def _browse(self) -> None:
        filename, _ = QFileDialog.getOpenFileName(
            self,
            "选择 MNE EEG Epochs",
            str(Path(self._source_path).parent) if self._source_path else "",
            "MNE Epochs (*.fif *.fif.gz)",
        )
        if filename:
            self.set_source_path(filename)

    def _set_loading(self, loading: bool) -> None:
        self.load_button.setEnabled(not loading)
        self.browse_button.setEnabled(not loading)
        self.epoch_spin.setEnabled(not loading)
        if loading:
            self.timer.stop()
            self.play_button.setText("播放")
            self.play_button.setEnabled(False)
            self.step_button.setEnabled(False)
            self.reset_button.setEnabled(False)

    def _start_load(self) -> None:
        if self._process is not None:
            return
        source = Path(self._source_path).expanduser() if self._source_path else None
        if source is None or not source.is_file():
            QMessageBox.warning(self, "尚未选择数据", "请先选择实际存在的 *_eeg-epo.fif 文件。")
            return
        self._set_loading(True)
        self._stdout_buffer = b""
        self._temporary = tempfile.TemporaryDirectory(prefix="nlabsim-eeg-player-")
        root = Path(self._temporary.name)
        request_path = root / "request.json"
        self._output_path = root / "playback.json"
        request_path.write_text(
            json.dumps(
                {"source_path": str(source.resolve()), "epoch_index": self.epoch_spin.value() - 1},
                ensure_ascii=False,
                indent=2,
                allow_nan=False,
            )
            + "\n",
            encoding="utf-8",
        )
        process = QProcess(self)
        process.setProcessChannelMode(QProcess.ProcessChannelMode.SeparateChannels)
        process.readyReadStandardOutput.connect(self._read_progress)
        process.errorOccurred.connect(self._process_error)
        process.finished.connect(self._process_finished)
        self._process = process
        self.status.setText(f"后台载入 Epoch {self.epoch_spin.value()}：{source.name}")
        self.workflow.select_step("source")
        process.start(
            sys.executable,
            [
                "-m",
                "nlabsim.eeg_player_worker",
                "--request",
                str(request_path),
                "--output",
                str(self._output_path),
            ],
        )

    def _read_progress(self) -> None:
        if self._process is None:
            return
        self._stdout_buffer += bytes(self._process.readAllStandardOutput())
        while b"\n" in self._stdout_buffer:
            raw_line, self._stdout_buffer = self._stdout_buffer.split(b"\n", 1)
            self._handle_progress_line(raw_line)

    def _handle_progress_line(self, raw_line: bytes) -> None:
        if not raw_line.strip():
            return
        try:
            message = json.loads(raw_line.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return
        if not isinstance(message, dict) or message.get("type") != "progress":
            return
        stage = message.get("stage")
        detail = message.get("detail")
        if isinstance(stage, str) and stage in {step["id"] for step in _PLAYER_STEPS}:
            self.workflow.select_step(stage)
        if isinstance(detail, str):
            self.status.setText(detail)

    def _process_error(self, error: QProcess.ProcessError) -> None:
        if error != QProcess.ProcessError.FailedToStart or self._process is None:
            return
        detail = self._process.errorString()
        self._finish_process()
        self._set_loading(False)
        QMessageBox.critical(self, "播放器后台进程启动失败", detail)

    def _process_finished(self, exit_code: int, _exit_status: QProcess.ExitStatus) -> None:
        process = self._process
        output_path = self._output_path
        if process is None:
            return
        self._read_progress()
        if self._stdout_buffer.strip():
            self._handle_progress_line(self._stdout_buffer)
        standard_error = bytes(process.readAllStandardError()).decode("utf-8", errors="replace").strip()
        try:
            if exit_code != 0:
                raise ValueError(standard_error or f"后台进程退出码 {exit_code}")
            if output_path is None or not output_path.is_file():
                raise ValueError("后台进程未生成 playback.json")
            payload = json.loads(output_path.read_text(encoding="utf-8"))
            self._payload = validate_playback_payload(payload)
            self.canvas.set_payload(self._payload)
            self.epoch_spin.setMaximum(self._payload["source"]["n_epochs"])
            self.epoch_spin.setValue(self._payload["trial"]["epoch_index"] + 1)
            self.play_button.setEnabled(True)
            self.step_button.setEnabled(True)
            self.reset_button.setEnabled(True)
            self.workflow.select_step("replay")
            warning_text = "；".join(self._payload["warnings"])
            self.status.setText(
                f"载入完成：{len(self._payload['channels'])} EEG 通道 × {len(self._payload['times_s'])} 采样点"
                + (f"；{warning_text}" if warning_text else "")
            )
        except (OSError, ValueError, json.JSONDecodeError) as error:
            self.status.setText("载入失败")
            QMessageBox.critical(self, "EEG 试次载入失败", str(error))
        finally:
            self._finish_process()
            self._set_loading(False)
            if self._payload is not None:
                self.play_button.setEnabled(True)
                self.step_button.setEnabled(True)
                self.reset_button.setEnabled(True)

    def _finish_process(self) -> None:
        process = self._process
        self._process = None
        self._output_path = None
        self._stdout_buffer = b""
        if process is not None:
            process.deleteLater()
        if self._temporary is not None:
            self._temporary.cleanup()
            self._temporary = None

    def _toggle_play(self) -> None:
        if self._payload is None:
            return
        if self.timer.isActive():
            self.timer.stop()
            self.play_button.setText("播放")
            self.status.setText("已暂停，可单步检查同一采样点的波形与头图。")
            return
        if self.canvas.current_index() >= self.canvas.sample_count() - 1:
            self.canvas.set_index(0)
        self._sample_accumulator = 0.0
        self.timer.start()
        self.play_button.setText("暂停")
        self.workflow.select_step("replay")
        self.status.setText("同步回放中：时间线、波形和全部电极瞬时电位共用一个游标。")

    def _advance(self) -> None:
        if self._payload is None:
            self.timer.stop()
            return
        self._sample_accumulator += (
            self._payload["source"]["sfreq_hz"]
            * self.timer.interval()
            / 1000.0
            * float(self.speed.currentData())
        )
        step = int(self._sample_accumulator)
        if step <= 0:
            return
        self._sample_accumulator -= step
        next_index = min(self.canvas.current_index() + step, self.canvas.sample_count() - 1)
        self.canvas.set_index(next_index)
        if next_index >= self.canvas.sample_count() - 1:
            self.timer.stop()
            self.play_button.setText("重播")
            self.status.setText("本试次回放结束；未运行分类器，也未生成即时解码结论。")

    def _step_once(self) -> None:
        if self._payload is None:
            return
        self.timer.stop()
        self.play_button.setText("播放")
        self.canvas.set_index(min(self.canvas.current_index() + 1, self.canvas.sample_count() - 1))
        self.status.setText("已前进一个真实采样点。")

    def _reset(self) -> None:
        self.timer.stop()
        self.play_button.setText("播放")
        self._sample_accumulator = 0.0
        self.canvas.set_index(0)
        self.status.setText("已回到当前试次起点。")
