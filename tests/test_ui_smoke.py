"""Headless Qt UI smoke tests verifying theme toggle, welcome screen, and editor actions."""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pymupdf as fitz
import pytest
from PySide6.QtCore import QRectF
from PySide6.QtWidgets import QApplication

from ui.dialogs import AboutDialog, ResizeDialog, SettingsDialog
from ui.main_window import MainWindow
from ui.theme import ThemeManager


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    app.setOrganizationName("OfflinePDFEditorTest")
    app.setApplicationName("OfflinePDFEditorTest")
    return app


def _make_pdf(path: Path) -> Path:
    doc = fitz.open()
    p0 = doc.new_page(width=612, height=792)
    p0.insert_text((72, 90), "Hello Page 1", fontsize=14)
    p1 = doc.new_page(width=595.28, height=841.89)
    p1.insert_text((72, 90), "Hello Page 2", fontsize=14)
    doc.save(str(path))
    doc.close()
    return path


def test_welcome_screen_and_theme_toggle(qapp: QApplication) -> None:
    tm = ThemeManager(qapp)
    tm.set_theme("dark", qapp)
    win = MainWindow(theme_manager=tm)

    assert win.stack.currentIndex() == 0
    assert win.act_settings in win.menuBar().actions()
    assert win.act_settings.text() == "Settings"
    assert win.theme_manager.theme.name == "dark"
    assert win.canvas.backgroundBrush().color().name().lower() == "#131519"

    # Toggle via SettingsDialog buttons
    settings_dlg = SettingsDialog(tm, win.set_theme_by_name, win)
    assert "v0.2.0" in settings_dlg.lbl_version.text()
    settings_dlg.btn_light.click()
    assert win.theme_manager.theme.name == "light"
    assert win.canvas.backgroundBrush().color().name().lower() == "#e2e8f0"
    assert qapp.styleSheet()

    settings_dlg.btn_dark.click()
    assert win.theme_manager.theme.name == "dark"

    win.render_manager.shutdown()
    win.engine.close()


def test_open_stage_update_undo_redo_and_dialogs(qapp: QApplication, tmp_path: Path) -> None:
    pdf_path = _make_pdf(tmp_path / "ui_smoke.pdf")
    tm = ThemeManager(qapp)
    tm.set_theme("dark", qapp)
    win = MainWindow(theme_manager=tm)

    win.open_pdf_path(pdf_path)
    qapp.processEvents()

    assert win.stack.currentIndex() == 1
    assert win.thumb_list.count() == 2
    assert "Letter" in win.thumb_list.item(0).text()
    assert "A4" in win.thumb_list.item(1).text()

    # Stage a redaction box
    win.on_redaction_added(QRectF(40, 60, 160, 50))
    assert win.btn_apply_redactions.text() == "Apply (1)"
    assert win.act_undo.isEnabled()

    # Resize/move staged box
    win.on_redaction_updated(0, QRectF(55, 75, 180, 60))
    staged = win.engine.get_staged_redactions(0)
    assert len(staged) == 1
    assert pytest.approx(staged[0].x0, abs=0.1) == 55.0

    # Undo & Redo
    win.on_undo()
    assert pytest.approx(win.engine.get_staged_redactions(0)[0].x0, abs=0.1) == 40.0
    win.on_redo()
    assert pytest.approx(win.engine.get_staged_redactions(0)[0].x0, abs=0.1) == 55.0

    # Instantiate dialogs cleanly
    resize_dlg = ResizeDialog(win)
    about_dlg = AboutDialog(win)
    assert resize_dlg.preset_combo.count() >= 3
    assert "PDFree" in about_dlg.windowTitle()

    win.render_manager.shutdown()
    win.engine.close()
