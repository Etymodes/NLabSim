from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

from .experiment_specs import format_parameter_constraint, validate_parameter_value


_INVALID_STYLE = "border: 1px solid #c62828; border-radius: 4px; background: #fff4f4;"


class ParameterEditor(QTableWidget):
    """Edit parameter candidates without mutating or saving the project state."""

    HEADERS = (
        "参数",
        "当前值",
        "默认值",
        "单位",
        "有效范围/选项",
        "说明",
        "重置",
    )

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(0, len(self.HEADERS), parent)
        self._rows: list[dict[str, Any]] = []
        self._strict_required = False
        self.setHorizontalHeaderLabels(self.HEADERS)
        self.setAlternatingRowColors(True)
        self.setWordWrap(True)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        header = self.horizontalHeader()
        for column in (0, 2, 3, 4, 6):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        self.verticalHeader().setVisible(False)

    def set_parameters(
        self,
        current_parameters: list[dict[str, Any]],
        specs: list[dict[str, Any]],
    ) -> None:
        current_by_name: dict[str, dict[str, Any]] = {}
        current_order: list[str] = []
        for parameter in current_parameters:
            if not isinstance(parameter, dict) or not str(parameter.get("name", "")).strip():
                raise ValueError("现有参数结构无效")
            name = str(parameter["name"])
            if name in current_by_name:
                raise ValueError(f"现有参数名重复：{name}")
            current_by_name[name] = parameter
            current_order.append(name)

        spec_by_name: dict[str, dict[str, Any]] = {}
        ordered_specs: list[dict[str, Any]] = []
        for spec in specs:
            if not isinstance(spec, dict) or not str(spec.get("name", "")).strip():
                raise ValueError("参数规格结构无效")
            name = str(spec["name"])
            if name in spec_by_name:
                raise ValueError(f"参数规格名重复：{name}")
            spec_by_name[name] = spec
            ordered_specs.append(spec)

        self.clearContents()
        self.setRowCount(0)
        self._rows.clear()
        self._strict_required = False

        for spec in ordered_specs:
            name = str(spec["name"])
            current = current_by_name.get(name)
            value = (
                str(current.get("value", ""))
                if current is not None
                else str(spec.get("default", spec.get("value", "")))
            )
            unit = (
                str(current.get("unit", ""))
                if current is not None
                else str(spec.get("unit", ""))
            )
            self._append_row(spec, value, unit, legacy=False)

        for name in current_order:
            if name in spec_by_name:
                continue
            current = current_by_name[name]
            value = str(current.get("value", ""))
            unit = str(current.get("unit", ""))
            compatibility_spec = {
                "name": name,
                "label": name,
                "value": value,
                "default": value,
                "unit": unit,
                "kind": "text",
                "minimum": "",
                "maximum": "",
                "step": "",
                "choices": [],
                "required": False,
                "section": "兼容参数",
                "description": (
                    "旧版或自定义参数；当前目录没有对应规格，将按文本原样保留。"
                ),
            }
            self._append_row(compatibility_spec, value, unit, legacy=True)

        self.resizeRowsToContents()
        self.validate_current(strict_required=False)

    def values(self, strict_required: bool = False) -> list[tuple[str, str, str]]:
        errors = self.validate_current(strict_required=strict_required)
        if errors:
            details = "\n".join(f"- {error}" for error in errors)
            raise ValueError(f"参数校验失败：\n{details}")

        values: list[tuple[str, str, str]] = []
        for row in self._rows:
            value = self._editor_value(row["editor"])
            if not row["legacy"]:
                value = validate_parameter_value(
                    row["spec"], value, strict_required=strict_required
                )
            values.append((str(row["spec"]["name"]), value, str(row["unit"])))
        return values

    def reset_all(self) -> None:
        for row_index, row in enumerate(self._rows):
            self._set_editor_value(row["editor"], str(row["spec"].get("default", "")))
            self._validate_row(row_index, strict_required=self._strict_required)

    def validate_current(self, strict_required: bool = False) -> list[str]:
        self._strict_required = strict_required
        errors: list[str] = []
        for row_index in range(len(self._rows)):
            error = self._validate_row(row_index, strict_required=strict_required)
            if error:
                errors.append(error)
        return errors

    def _append_row(
        self, spec: dict[str, Any], value: str, unit: str, *, legacy: bool
    ) -> None:
        row_index = self.rowCount()
        self.insertRow(row_index)

        required_marker = " *" if bool(spec.get("required")) else ""
        section = str(spec.get("section", "参数"))
        label = str(spec.get("label", spec["name"]))
        parameter_item = self._readonly_item(
            f"[{section}] {label}{required_marker}\n{spec['name']}"
        )
        constraint = (
            "兼容文本；重置恢复载入值"
            if legacy
            else format_parameter_constraint(spec)
        )
        description = str(spec.get("description", ""))
        base_tooltip = "\n".join(
            part
            for part in (
                f"分区：{section}",
                f"内部名称：{spec['name']}",
                "标记 *：运行时必填" if spec.get("required") else "可选参数",
                constraint,
                description,
            )
            if part
        )
        parameter_item.setToolTip(base_tooltip)
        self.setItem(row_index, 0, parameter_item)

        editor, cell_widget = self._make_editor(spec, value, row_index)
        editor.setToolTip(base_tooltip)
        self.setCellWidget(row_index, 1, cell_widget)

        default_item = self._readonly_item(str(spec.get("default", "")))
        default_item.setToolTip(f"重置值：{spec.get('default', '')}")
        self.setItem(row_index, 2, default_item)
        self.setItem(row_index, 3, self._readonly_item(unit))
        constraint_item = self._readonly_item(constraint)
        constraint_item.setToolTip(constraint)
        self.setItem(row_index, 4, constraint_item)
        description_item = self._readonly_item(description)
        description_item.setToolTip(description)
        self.setItem(row_index, 5, description_item)

        reset_button = QPushButton("重置")
        reset_button.setToolTip("仅重置此行的候选值；不会立即保存。")
        reset_button.clicked.connect(
            lambda _checked=False, index=row_index: self._reset_row(index)
        )
        self.setCellWidget(row_index, 6, reset_button)

        self._rows.append(
            {
                "spec": spec,
                "unit": unit,
                "editor": editor,
                "base_tooltip": base_tooltip,
                "legacy": legacy,
            }
        )

    def _make_editor(
        self, spec: dict[str, Any], value: str, row_index: int
    ) -> tuple[QLineEdit | QComboBox, QWidget]:
        kind = str(spec.get("kind", "text"))
        if kind in {"choice", "bool"}:
            editor = QComboBox()
            choices = [str(choice) for choice in spec.get("choices", [])]
            if kind == "bool" and not choices:
                choices = ["false", "true"]
            for candidate in (value, str(spec.get("default", ""))):
                if candidate and candidate not in choices:
                    choices.append(candidate)
            editor.addItems(choices)
            self._set_editor_value(editor, value)
            editor.currentTextChanged.connect(
                lambda _text, index=row_index: self._validate_row(
                    index, strict_required=self._strict_required
                )
            )
            return editor, editor

        editor = QLineEdit(value)
        editor.textChanged.connect(
            lambda _text, index=row_index: self._validate_row(
                index, strict_required=self._strict_required
            )
        )
        if kind not in {"file", "directory"}:
            return editor, editor

        container = QWidget()
        layout = QHBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        browse = QPushButton("浏览")
        browse.setToolTip("选择路径；不会读取、写入或运行所选内容。")
        browse.clicked.connect(
            lambda _checked=False, field=editor, field_spec=spec: self._browse_path(
                field, field_spec
            )
        )
        layout.addWidget(editor, 1)
        layout.addWidget(browse)
        return editor, container

    def _browse_path(self, editor: QLineEdit, spec: dict[str, Any]) -> None:
        title = f"选择{spec.get('label', '路径')}"
        initial = editor.text()
        if spec.get("kind") == "directory":
            selected = QFileDialog.getExistingDirectory(self, title, initial)
        else:
            selected, _selected_filter = QFileDialog.getOpenFileName(
                self, title, initial
            )
        if selected:
            editor.setText(selected)

    def _reset_row(self, row_index: int) -> None:
        if not 0 <= row_index < len(self._rows):
            return
        row = self._rows[row_index]
        self._set_editor_value(row["editor"], str(row["spec"].get("default", "")))
        self._validate_row(row_index, strict_required=self._strict_required)

    def _validate_row(self, row_index: int, strict_required: bool) -> str:
        if not 0 <= row_index < len(self._rows):
            return ""
        row = self._rows[row_index]
        editor = row["editor"]
        error = ""
        if not row["legacy"]:
            try:
                validate_parameter_value(
                    row["spec"],
                    self._editor_value(editor),
                    strict_required=strict_required,
                )
            except ValueError as validation_error:
                error = f"第 {row_index + 1} 行：{validation_error}"
        if error:
            editor.setStyleSheet(_INVALID_STYLE)
            editor.setToolTip(f"{row['base_tooltip']}\n\n校验错误：{error}")
        else:
            editor.setStyleSheet("")
            editor.setToolTip(str(row["base_tooltip"]))
        return error

    @staticmethod
    def _editor_value(editor: QLineEdit | QComboBox) -> str:
        return editor.text() if isinstance(editor, QLineEdit) else editor.currentText()

    @staticmethod
    def _set_editor_value(editor: QLineEdit | QComboBox, value: str) -> None:
        if isinstance(editor, QLineEdit):
            editor.setText(value)
            return
        index = editor.findText(value, Qt.MatchFlag.MatchExactly)
        if index < 0:
            editor.addItem(value)
            index = editor.count() - 1
        editor.setCurrentIndex(index)

    @staticmethod
    def _readonly_item(text: str) -> QTableWidgetItem:
        item = QTableWidgetItem(text)
        item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
        return item
