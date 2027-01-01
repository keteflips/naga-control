"""Button row widgets for the buttons page."""

from collections.abc import Callable
from dataclasses import dataclass
from functools import partial

from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QSpinBox, QWidget

from naga_control.domain.actions import (
    DEFAULT_HOLD_REPEAT_INTERVAL_MS,
    DEVICE_ACTIONS,
    MAX_HOLD_REPEAT_INTERVAL_MS,
    MIN_HOLD_REPEAT_INTERVAL_MS,
    MOUSE_BUTTONS,
    Action,
    HoldRepeatAction,
)
from naga_control.gui.actions_view import (
    ACTION_KINDS,
    action_interval_ms,
    action_kind,
    control_display_name,
    format_action_detail,
)
from naga_control.gui.click_wheel_combo import ClickWheelComboBox
from naga_control.gui.key_recorder import KeyRecorder


@dataclass
class ButtonRow:
    root: QWidget
    control_id: str
    kind_box: QComboBox
    detail_edit: QComboBox
    interval_spin: QSpinBox
    record_button: KeyRecorder
    number_label: QLabel

    def selected_kind(self) -> str:
        return self.kind_box.currentText()

    def selected_detail(self) -> str:
        return self.detail_edit.currentText().strip()

    def selected_interval_ms(self) -> int:
        return self.interval_spin.value()


def sync_detail_options(row: ButtonRow, action: Action | None = None) -> None:
    kind = row.selected_kind()
    if action is not None and action_kind(action) == kind:
        items = [format_action_detail(action)]
    elif kind == "mouse_button":
        items = sorted(MOUSE_BUTTONS)
    elif kind == "device":
        items = sorted(DEVICE_ACTIONS)
    else:
        items = [format_action_detail(action)] if action is not None else [""]
    row.detail_edit.blockSignals(True)
    row.interval_spin.blockSignals(True)
    try:
        row.detail_edit.clear()
        row.detail_edit.addItems(items)
        if action is not None:
            row.detail_edit.setCurrentText(format_action_detail(action))
        if kind == "hold_repeat":
            value = (
                action.interval_ms
                if isinstance(action, HoldRepeatAction)
                else DEFAULT_HOLD_REPEAT_INTERVAL_MS
            )
            row.interval_spin.setValue(value)
    finally:
        row.detail_edit.blockSignals(False)
        row.interval_spin.blockSignals(False)
    row.detail_edit.setEnabled(kind not in ("disabled", "passthrough"))
    row.interval_spin.setVisible(kind == "hold_repeat")
    row.interval_spin.setEnabled(kind == "hold_repeat")
    row.record_button.setVisible(kind in ("key", "hold_repeat", "key_combo"))


def build_button_row(
    control: str,
    action: Action | None,
    number: int,
    label: str,
    *,
    on_kind_changed: Callable[[ButtonRow, str], None],
    on_detail_changed: Callable[[], None],
    on_recorded: Callable[[ButtonRow, str, str], None],
) -> ButtonRow:
    kind_box = ClickWheelComboBox()
    kind_box.addItems(ACTION_KINDS)
    kind_box.setCurrentText(action_kind(action) if action is not None else "passthrough")
    detail_edit = ClickWheelComboBox()
    detail_edit.setEditable(True)
    detail_edit.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
    interval_spin = QSpinBox()
    interval_spin.setRange(MIN_HOLD_REPEAT_INTERVAL_MS, MAX_HOLD_REPEAT_INTERVAL_MS)
    interval_spin.setSingleStep(50)
    interval_spin.setSuffix(" ms")
    interval_spin.setValue(action_interval_ms(action))
    interval_spin.setMinimumWidth(0)
    record_button = KeyRecorder()
    row = QHBoxLayout()
    row.setContentsMargins(4, 2, 4, 2)
    number_label = QLabel(str(number))
    number_label.setFixedWidth(32)
    name_label = QLabel(label)
    name_label.setFixedWidth(100)
    name_label.setToolTip(control_display_name(control))
    row.addWidget(number_label)
    row.addWidget(name_label)
    kind_box.setMinimumWidth(0)
    detail_edit.setMinimumWidth(0)
    kind_box.setMinimumContentsLength(6)
    detail_edit.setMinimumContentsLength(6)
    kind_box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    detail_edit.setSizeAdjustPolicy(
        QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
    )
    row.addWidget(kind_box, 1)
    row.addWidget(detail_edit, 1)
    row.addWidget(interval_spin, 0)
    row.addWidget(record_button)
    root = QWidget()
    root.setLayout(row)
    button_row = ButtonRow(
        root=root,
        control_id=control,
        kind_box=kind_box,
        detail_edit=detail_edit,
        interval_spin=interval_spin,
        record_button=record_button,
        number_label=number_label,
    )

    def detail_changed(_text: str) -> None:
        on_detail_changed()

    def interval_changed(_value: int) -> None:
        on_detail_changed()

    kind_box.currentTextChanged.connect(partial(on_kind_changed, button_row))
    detail_edit.currentTextChanged.connect(detail_changed)
    interval_spin.valueChanged.connect(interval_changed)
    record_button.recorded.connect(partial(on_recorded, button_row))
    sync_detail_options(button_row, action)
    return button_row
