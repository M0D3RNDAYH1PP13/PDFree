"""Modal dialogs for page geometry operations and application info."""

from __future__ import annotations

import sys
from typing import Callable

import PySide6
import pymupdf as fitz
from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from engine.pdf_engine import PAGE_PRESETS_PT
from ui.icons import render_app_pixmap, render_svg_icon
from ui.theme import ThemeManager

APP_VERSION = "v0.2.0"


class ResizeDialog(QDialog):
    """Modal dialog for standardizing page dimensions (Letter, A4, Legal, Custom)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Resize Pages")
        self.setMinimumWidth(380)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)

        self.preset_combo = QComboBox()
        for name in PAGE_PRESETS_PT:
            self.preset_combo.addItem(name)
        self.preset_combo.addItem("Custom (points)")
        self.preset_combo.currentTextChanged.connect(self._on_preset_changed)

        self.w_spin = QDoubleSpinBox()
        self.w_spin.setRange(72.0, 5000.0)
        self.w_spin.setValue(612.0)
        self.w_spin.setSuffix(" pt")

        self.h_spin = QDoubleSpinBox()
        self.h_spin.setRange(72.0, 5000.0)
        self.h_spin.setValue(792.0)
        self.h_spin.setSuffix(" pt")

        self.auto_orient = QCheckBox("Preserve page orientation (portrait / landscape)")
        self.auto_orient.setChecked(True)

        self.apply_all = QCheckBox("Apply to all pages (unchecked = selected pages only)")
        self.apply_all.setChecked(False)

        hint = QLabel("1 inch = 72 pt  •  1 mm ≈ 2.835 pt")
        hint.setStyleSheet("font-size: 11px; opacity: 0.75;")

        form.addRow("Preset:", self.preset_combo)
        form.addRow("Width:", self.w_spin)
        form.addRow("Height:", self.h_spin)
        layout.addLayout(form)
        layout.addWidget(hint)
        layout.addWidget(self.auto_orient)
        layout.addWidget(self.apply_all)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self._on_preset_changed(self.preset_combo.currentText())

    def _on_preset_changed(self, text: str) -> None:
        if text in PAGE_PRESETS_PT:
            w, h = PAGE_PRESETS_PT[text]
            self.w_spin.setValue(w)
            self.h_spin.setValue(h)
            self.w_spin.setEnabled(False)
            self.h_spin.setEnabled(False)
        else:
            self.w_spin.setEnabled(True)
            self.h_spin.setEnabled(True)


class AboutDialog(QDialog):
    """Minimal About dialog displaying version, privacy stance, and OSS licenses."""

    APP_VERSION = APP_VERSION

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("About PDFree")
        self.setFixedWidth(400)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 20)
        layout.setSpacing(10)

        logo = QLabel()
        logo.setPixmap(render_app_pixmap(64))
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)

        title = QLabel("PDFree — Offline PDF Editor & Redactor")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("font-size: 16px; font-weight: 700;")

        version = QLabel(f"Version {self.APP_VERSION}")
        version.setAlignment(Qt.AlignmentFlag.AlignCenter)

        summary = QLabel(
            "100% offline • Zero cloud telemetry\n"
            "Page management, geometry normalization, and true permanent redaction."
        )
        summary.setWordWrap(True)
        summary.setAlignment(Qt.AlignmentFlag.AlignCenter)

        licenses = QLabel(
            "Open-Source Components:\n"
            "• PyMuPDF (MuPDF engine) — AGPL-3.0\n"
            "• PySide6 (Qt for Python) — LGPL-3.0"
        )
        licenses.setAlignment(Qt.AlignmentFlag.AlignCenter)
        licenses.setStyleSheet("font-size: 12px; opacity: 0.85;")

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)

        layout.addWidget(logo)
        layout.addWidget(title)
        layout.addWidget(version)
        layout.addSpacing(4)
        layout.addWidget(summary)
        layout.addSpacing(8)
        layout.addWidget(licenses)
        layout.addSpacing(8)
        layout.addWidget(buttons)


class SettingsDialog(QDialog):
    """Settings dialog with live Light/Dark theme switcher and version/license details."""

    def __init__(
        self,
        theme_manager: ThemeManager,
        on_theme_selected: Callable[[str], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._theme_manager = theme_manager
        self._on_theme_selected = on_theme_selected

        self.setWindowTitle("Settings")
        self.setMinimumWidth(450)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 20, 20, 18)
        root.setSpacing(14)

        # --- Appearance section ---
        appearance_card = QFrame()
        appearance_card.setObjectName("settingsSection")
        app_layout = QVBoxLayout(appearance_card)
        app_layout.setContentsMargins(16, 14, 16, 16)
        app_layout.setSpacing(10)

        app_heading = QLabel("Appearance")
        app_heading.setStyleSheet("font-size: 14px; font-weight: 700;")
        app_sub = QLabel("Choose your preferred interface theme.")
        app_sub.setStyleSheet("font-size: 12px; opacity: 0.8;")

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        self.btn_light = QPushButton("Light Mode")
        self.btn_light.setObjectName("themeChoiceBtn")
        self.btn_light.setCheckable(True)
        self.btn_light.setIconSize(QSize(18, 18))
        self.btn_light.setCursor(Qt.CursorShape.PointingHandCursor)

        self.btn_dark = QPushButton("Dark Mode")
        self.btn_dark.setObjectName("themeChoiceBtn")
        self.btn_dark.setCheckable(True)
        self.btn_dark.setIconSize(QSize(18, 18))
        self.btn_dark.setCursor(Qt.CursorShape.PointingHandCursor)

        self._theme_group = QButtonGroup(self)
        self._theme_group.setExclusive(True)
        self._theme_group.addButton(self.btn_light)
        self._theme_group.addButton(self.btn_dark)

        self.btn_light.clicked.connect(lambda: self._select_theme("light"))
        self.btn_dark.clicked.connect(lambda: self._select_theme("dark"))

        btn_row.addWidget(self.btn_light)
        btn_row.addWidget(self.btn_dark)

        app_layout.addWidget(app_heading)
        app_layout.addWidget(app_sub)
        app_layout.addLayout(btn_row)
        root.addWidget(appearance_card)

        # --- Application & Version Details section ---
        about_card = QFrame()
        about_card.setObjectName("settingsSection")
        about_layout = QVBoxLayout(about_card)
        about_layout.setContentsMargins(16, 16, 16, 16)
        about_layout.setSpacing(8)

        header_row = QHBoxLayout()
        header_row.setSpacing(12)

        logo = QLabel()
        logo.setPixmap(render_app_pixmap(48))
        logo.setFixedSize(48, 48)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        lbl_name = QLabel("PDFree — Offline PDF Editor & Redactor")
        lbl_name.setStyleSheet("font-size: 15px; font-weight: 700;")
        self.lbl_version = QLabel(f"Version {APP_VERSION}")
        self.lbl_version.setStyleSheet("font-size: 12px; font-weight: 600;")
        title_col.addWidget(lbl_name)
        title_col.addWidget(self.lbl_version)

        header_row.addWidget(logo)
        header_row.addLayout(title_col, 1)

        py_ver = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
        fitz_ver = getattr(fitz, "__version__", "unknown")
        qt_ver = getattr(PySide6, "__version__", "unknown")

        lbl_runtime = QLabel(
            f"Runtime: Python {py_ver}  •  PyMuPDF {fitz_ver}  •  PySide6 {qt_ver}"
        )
        lbl_runtime.setStyleSheet("font-size: 12px; opacity: 0.85;")
        lbl_runtime.setWordWrap(True)

        lbl_privacy = QLabel(
            "100% offline • Zero cloud telemetry • True permanent content-stream redaction"
        )
        lbl_privacy.setWordWrap(True)

        lbl_licenses = QLabel(
            "Open-Source Licenses: PyMuPDF (AGPL-3.0) • PySide6 / Qt (LGPL-3.0)"
        )
        lbl_licenses.setStyleSheet("font-size: 12px; opacity: 0.8;")
        lbl_licenses.setWordWrap(True)

        about_layout.addLayout(header_row)
        about_layout.addSpacing(4)
        about_layout.addWidget(lbl_runtime)
        about_layout.addWidget(lbl_privacy)
        about_layout.addWidget(lbl_licenses)
        root.addWidget(about_card)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        root.addWidget(buttons)

        self._sync_theme_controls()

    def _select_theme(self, name: str) -> None:
        self._on_theme_selected(name)
        self._sync_theme_controls()

    def _sync_theme_controls(self) -> None:
        t = self._theme_manager.theme
        self.btn_light.setChecked(t.name == "light")
        self.btn_dark.setChecked(t.name == "dark")
        self.btn_light.setIcon(render_svg_icon("sun", t.icon_color, size=18))
        self.btn_dark.setIcon(render_svg_icon("moon", t.icon_color, size=18))
