from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from .experiment_workflows import validate_workflow_steps

_STYLE = """
QWidget#workflowRoot { background: #f4f7fa; }
QScrollArea { border: 0; background: transparent; }
QWidget#stepList { background: transparent; }
QPushButton#workflowStep {
    background: white;
    border: 1px solid #d6e0e8;
    border-radius: 9px;
    padding: 6px;
    text-align: left;
}
QPushButton#workflowStep:hover { border-color: #7aa9c2; }
QPushButton#workflowStep:checked { border: 2px solid #176b92; background: #edf7fb; }
QPushButton#workflowStep:focus { border-color: #174f73; }
QLabel#stepNumber {
    background: #dceaf2;
    color: #174f73;
    border-radius: 16px;
    font-weight: 700;
}
QPushButton#workflowStep:checked QLabel#stepNumber { background: #176b92; color: white; }
QLabel#flowArrow { color: #5f8193; font-size: 22px; }
QFrame#detailCard { background: white; border: 1px solid #d6e0e8; border-radius: 10px; }
QLabel#detailTitle { color: #153b52; font-size: 20px; font-weight: 700; }
QLabel#sectionTitle { color: #176b92; font-size: 14px; font-weight: 700; }
QLabel#sectionBody { color: #253845; }
"""


def _validate_steps(value: Any) -> list[dict[str, Any]]:
    if value == []:
        return []
    return validate_workflow_steps(value)


def _body_label() -> QLabel:
    label = QLabel("—")
    label.setObjectName("sectionBody")
    label.setWordWrap(True)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    label.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
    return label


class WorkflowWidget(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("workflowRoot")
        self.setStyleSheet(_STYLE)
        self.setMinimumSize(560, 360)
        self._steps: list[dict[str, Any]] = []
        self._steps_by_id: dict[str, dict[str, Any]] = {}
        self._buttons: dict[str, QPushButton] = {}
        self._current_id: str | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        self.heading_label = QLabel("实验流程")
        heading_font = self.heading_label.font()
        heading_font.setPointSize(22)
        heading_font.setBold(True)
        self.heading_label.setFont(heading_font)
        self.heading_label.setWordWrap(True)
        root.addWidget(self.heading_label)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        root.addWidget(splitter, 1)

        self.step_content = QWidget()
        self.step_content.setObjectName("stepList")
        self.step_layout = QVBoxLayout(self.step_content)
        self.step_layout.setContentsMargins(4, 4, 8, 4)
        self.step_layout.setSpacing(5)
        step_scroll = QScrollArea()
        step_scroll.setWidgetResizable(True)
        step_scroll.setWidget(self.step_content)
        splitter.addWidget(step_scroll)

        detail_scroll = QScrollArea()
        detail_scroll.setWidgetResizable(True)
        self.detail_card = QFrame()
        self.detail_card.setObjectName("detailCard")
        detail_layout = QVBoxLayout(self.detail_card)
        detail_layout.setContentsMargins(24, 22, 24, 24)
        detail_layout.setSpacing(8)
        self.detail_title = QLabel("暂无流程步骤")
        self.detail_title.setObjectName("detailTitle")
        self.detail_title.setWordWrap(True)
        self.detail_title.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        detail_layout.addWidget(self.detail_title)
        self._detail_bodies: dict[str, QLabel] = {}
        for key, title in (
            ("principle", "原理"),
            ("inputs", "输入"),
            ("operation", "计算/操作"),
            ("outputs", "输出"),
            ("analysis", "分析与边界"),
        ):
            section_title = QLabel(title)
            section_title.setObjectName("sectionTitle")
            detail_layout.addSpacing(6)
            detail_layout.addWidget(section_title)
            body = _body_label()
            self._detail_bodies[key] = body
            detail_layout.addWidget(body)
        detail_layout.addStretch(1)
        detail_scroll.setWidget(self.detail_card)
        splitter.addWidget(detail_scroll)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 2)
        splitter.setSizes([320, 680])

        self._button_group = QButtonGroup(self)
        self._button_group.setExclusive(True)
        self._show_empty()

    def set_steps(self, steps: list[dict[str, Any]], heading: str = "实验流程") -> None:
        if not isinstance(heading, str):
            raise ValueError("流程标题必须是字符串")
        validated = _validate_steps(steps)
        self.heading_label.setText(heading)
        self._clear_step_cards()
        self._steps = validated
        self._steps_by_id = {step["id"]: step for step in validated}
        self._current_id = None

        if not validated:
            empty = QLabel("暂无流程步骤")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setStyleSheet("color: #60717e; padding: 30px;")
            self.step_layout.addWidget(empty)
            self.step_layout.addStretch(1)
            self._show_empty()
            return

        for index, step in enumerate(validated, start=1):
            button = self._step_button(index, step)
            self._button_group.addButton(button)
            self._buttons[step["id"]] = button
            button.clicked.connect(
                lambda _checked=False, step_id=step["id"]: self._select_step(step_id)
            )
            self.step_layout.addWidget(button)
            if index < len(validated):
                arrow = QLabel("↓")
                arrow.setObjectName("flowArrow")
                arrow.setAlignment(Qt.AlignmentFlag.AlignCenter)
                self.step_layout.addWidget(arrow)
        self.step_layout.addStretch(1)
        first_id = validated[0]["id"]
        self._buttons[first_id].setChecked(True)
        self._select_step(first_id)

    def current_step_id(self) -> str | None:
        return self._current_id

    def select_step(self, step_id: str) -> None:
        if not isinstance(step_id, str) or step_id not in self._steps_by_id:
            raise ValueError(f"未知流程步骤：{step_id}")
        self._select_step(step_id)

    def _clear_step_cards(self) -> None:
        for button in self._button_group.buttons():
            self._button_group.removeButton(button)
        self._buttons.clear()
        while self.step_layout.count():
            item = self.step_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def _step_button(self, index: int, step: dict[str, Any]) -> QPushButton:
        button = QPushButton()
        button.setObjectName("workflowStep")
        button.setCheckable(True)
        button.setMinimumHeight(64)
        button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        button.setAccessibleName(f"步骤 {index}：{step['title']}")
        layout = QHBoxLayout(button)
        layout.setContentsMargins(10, 8, 12, 8)
        layout.setSpacing(11)
        number = QLabel(str(index))
        number.setObjectName("stepNumber")
        number.setAlignment(Qt.AlignmentFlag.AlignCenter)
        number.setFixedSize(32, 32)
        number.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        title = QLabel(step["title"] or "未命名步骤")
        title.setWordWrap(True)
        title.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(number, 0, Qt.AlignmentFlag.AlignTop)
        layout.addWidget(title, 1)
        return button

    def _select_step(self, step_id: str) -> None:
        step = self._steps_by_id.get(step_id)
        if step is None:
            return
        self._current_id = step_id
        self._buttons[step_id].setChecked(True)
        index = next(index for index, item in enumerate(self._steps, start=1) if item["id"] == step_id)
        self.detail_title.setText(f"步骤 {index} · {step['title'] or '未命名步骤'}")
        self._detail_bodies["principle"].setText(step["principle"] or "—")
        self._detail_bodies["inputs"].setText(self._list_text(step["inputs"]))
        self._detail_bodies["operation"].setText(step["operation"] or "—")
        self._detail_bodies["outputs"].setText(self._list_text(step["outputs"]))
        self._detail_bodies["analysis"].setText(step["analysis"] or "—")

    def _show_empty(self) -> None:
        self._current_id = None
        self.detail_title.setText("暂无流程步骤")
        for body in self._detail_bodies.values():
            body.setText("—")

    @staticmethod
    def _list_text(items: list[str]) -> str:
        return "\n".join(f"• {item}" for item in items) if items else "—"
