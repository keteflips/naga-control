import os
from collections.abc import Iterator
from typing import cast

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_buttons_fakes import FakeClient, opened, sync_run
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from naga_control.config import parse_toml
from naga_control.domain.actions import HoldRepeatAction
from naga_control.gui.buttons_page import ButtonsPage
from naga_control.gui.models import ServiceModel
from naga_control.gui.presenter import GuiPresenter


@pytest.fixture(scope="module")
def qapp() -> Iterator[QApplication]:
    app = QApplication.instance() or QApplication([])
    yield cast(QApplication, app)


def _page(qapp: QApplication) -> tuple[ButtonsPage, FakeClient]:
    client = FakeClient()
    model = ServiceModel()
    presenter = GuiPresenter(model, open_client=lambda: opened(client))
    page = ButtonsPage(presenter, model, sync_run)
    sync_run(presenter.refresh)
    qapp.processEvents()
    return page, client


def _row(page: ButtonsPage, control_id: str):
    return next(row for row in page.rows if row.control_id == control_id)


def test_hold_repeat_row_shows_interval_and_applies_value(qapp: QApplication) -> None:
    page, client = _page(qapp)
    page.show()
    qapp.processEvents()
    row = _row(page, "ring_finger")
    assert not row.interval_spin.isVisible()

    row.kind_box.setCurrentText("hold_repeat")
    qapp.processEvents()
    assert row.interval_spin.isVisible()
    assert row.interval_spin.value() == 200
    assert row.record_button.isVisible()
    row.detail_edit.setCurrentText("a")
    row.interval_spin.setValue(350)
    page.apply_button.click()
    qapp.processEvents()

    configuration = parse_toml(client.applied[0])
    assert configuration.profile(configuration.active_profile).bindings.action_for(
        "ring_finger", 12
    ) == HoldRepeatAction("a", interval_ms=350)


def test_recording_combo_keeps_hold_repeat_kind(qapp: QApplication) -> None:
    page, client = _page(qapp)
    page.show()
    qapp.processEvents()
    row = _row(page, "ring_finger")
    row.kind_box.setCurrentText("hold_repeat")
    row.record_button.click()
    QTest.keyClick(
        row.record_button,
        Qt.Key.Key_T,
        Qt.KeyboardModifier.ControlModifier,
    )
    assert row.kind_box.currentText() == "hold_repeat"
    assert row.detail_edit.currentText() == "left_ctrl+t"
    page.apply_button.click()
    qapp.processEvents()

    configuration = parse_toml(client.applied[0])
    assert configuration.profile(configuration.active_profile).bindings.action_for(
        "ring_finger", 12
    ) == HoldRepeatAction("t", modifiers=("left_ctrl",), interval_ms=200)


def test_hold_repeat_rejects_modifier_primary_and_ignores_its_recording(
    qapp: QApplication,
) -> None:
    page, client = _page(qapp)
    page.show()
    qapp.processEvents()
    row = _row(page, "ring_finger")
    row.kind_box.setCurrentText("hold_repeat")
    row.detail_edit.setCurrentText("a")
    row.detail_edit.setCurrentText("left_alt")
    page.apply_button.click()
    qapp.processEvents()
    assert client.applied == []
    assert page.model.apply_status is not None
    assert page.model.apply_status.startswith("rejected:")

    row.detail_edit.setCurrentText("a")
    row.record_button.click()
    QTest.keyClick(row.record_button, Qt.Key.Key_Control)
    assert row.detail_edit.currentText() == "a"


def test_switching_away_from_hold_repeat_hides_interval_and_is_clean(
    qapp: QApplication,
) -> None:
    page, _client = _page(qapp)
    row = _row(page, "top_front")
    row.kind_box.setCurrentText("hold_repeat")
    row.detail_edit.setCurrentText("a")
    row.interval_spin.setValue(400)
    assert page.has_unsaved_changes()
    row.kind_box.setCurrentText("mouse_button")
    qapp.processEvents()
    assert not row.interval_spin.isVisible()
    row.detail_edit.setCurrentText("back")
    row.kind_box.setCurrentText("passthrough")
    page.discard_changes()
    qapp.processEvents()
    row = _row(page, "top_front")
    assert row.kind_box.currentText() == "passthrough"
    assert row.interval_spin.value() == 200
