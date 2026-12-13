"""Light/Dark theme tokens, modern QSS stylesheet builder, and QSettings persistence."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication


@dataclass(frozen=True)
class ThemeSpec:
    name: str
    bg_window: str
    bg_panel: str
    bg_canvas: str
    bg_input: str
    bg_hover: str
    bg_selected: str
    border: str
    text_primary: str
    text_muted: str
    icon_color: str
    accent: str
    accent_hover: str
    danger: str
    danger_hover: str
    page_shadow: str
    thumb_bg: str
    thumb_border: str


DARK_THEME = ThemeSpec(
    name="dark",
    bg_window="#181A1F",
    bg_panel="#20232A",
    bg_canvas="#131519",
    bg_input="#262A33",
    bg_hover="#2D323D",
    bg_selected="#243B5E",
    border="#323846",
    text_primary="#F1F5F9",
    text_muted="#94A3B8",
    icon_color="#E2E8F0",
    accent="#3B82F6",
    accent_hover="#2563EB",
    danger="#DC2626",
    danger_hover="#B91C1C",
    page_shadow="#090B0E",
    thumb_bg="#2B303B",
    thumb_border="#3E4554",
)

LIGHT_THEME = ThemeSpec(
    name="light",
    bg_window="#F5F7FA",
    bg_panel="#FFFFFF",
    bg_canvas="#E2E8F0",
    bg_input="#F1F5F9",
    bg_hover="#E2E8F0",
    bg_selected="#DBEAFE",
    border="#CBD5E1",
    text_primary="#0F172A",
    text_muted="#64748B",
    icon_color="#1E293B",
    accent="#2563EB",
    accent_hover="#1D4ED8",
    danger="#DC2626",
    danger_hover="#B91C1C",
    page_shadow="#94A3B8",
    thumb_bg="#E2E8F0",
    thumb_border="#CBD5E1",
)

THEMES: dict[str, ThemeSpec] = {
    "dark": DARK_THEME,
    "light": LIGHT_THEME,
}


def build_stylesheet(t: ThemeSpec) -> str:
    """Generate a clean, Windows 11-inspired QSS stylesheet for the active theme."""
    return f"""
QMainWindow, QDialog {{
    background-color: {t.bg_window};
    color: {t.text_primary};
}}
QWidget {{
    color: {t.text_primary};
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
}}
QMenuBar {{
    background-color: {t.bg_panel};
    color: {t.text_primary};
    border: none;
    border-bottom: 1px solid {t.border};
    padding: 3px 6px;
}}
QMenuBar::item {{
    background: transparent;
    color: {t.text_primary};
    padding: 5px 10px;
    border-radius: 5px;
}}
QMenuBar::item:selected, QMenuBar::item:pressed {{
    background-color: {t.bg_hover};
}}
QToolBar {{
    background-color: {t.bg_panel};
    border: none;
    border-bottom: 1px solid {t.border};
    padding: 5px 8px;
    spacing: 4px;
}}
QToolBar::separator {{
    background-color: {t.border};
    width: 1px;
    margin: 4px 6px;
}}
QToolButton {{
    background-color: transparent;
    color: {t.text_primary};
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 5px 8px;
    font-weight: 500;
}}
QToolButton:hover {{
    background-color: {t.bg_hover};
    border-color: {t.border};
}}
QToolButton:pressed {{
    background-color: {t.bg_selected};
}}
QToolButton:checked {{
    background-color: {t.bg_selected};
    border-color: {t.accent};
    color: {t.text_primary};
}}
QToolButton:disabled {{
    color: {t.text_muted};
}}
QToolButton::menu-indicator {{
    image: none;
    width: 0px;
}}
QMenu {{
    background-color: {t.bg_panel};
    color: {t.text_primary};
    border: 1px solid {t.border};
    border-radius: 8px;
    padding: 4px;
}}
QMenu::item {{
    padding: 6px 20px 6px 12px;
    border-radius: 5px;
}}
QMenu::item:selected {{
    background-color: {t.bg_selected};
}}
QPushButton {{
    background-color: {t.bg_input};
    color: {t.text_primary};
    border: 1px solid {t.border};
    border-radius: 6px;
    padding: 5px 12px;
    font-weight: 500;
}}
QPushButton:hover {{
    background-color: {t.bg_hover};
}}
QPushButton:disabled {{
    color: {t.text_muted};
    background-color: {t.bg_window};
    border-color: {t.border};
}}
QPushButton#primaryBtn {{
    background-color: {t.accent};
    color: #FFFFFF;
    border: none;
    padding: 8px 20px;
    font-weight: 600;
    font-size: 14px;
    border-radius: 7px;
}}
QPushButton#primaryBtn:hover {{
    background-color: {t.accent_hover};
}}
QPushButton#applyRedactionsBtn {{
    background-color: {t.danger};
    color: #FFFFFF;
    border: none;
    border-radius: 6px;
    padding: 5px 12px;
    font-weight: 600;
}}
QPushButton#applyRedactionsBtn:hover {{
    background-color: {t.danger_hover};
}}
QPushButton#applyRedactionsBtn:disabled {{
    background-color: {t.bg_input};
    color: {t.text_muted};
    border: 1px solid {t.border};
}}
QPushButton#themeChoiceBtn {{
    background-color: {t.bg_input};
    color: {t.text_primary};
    border: 2px solid {t.border};
    border-radius: 8px;
    padding: 10px 14px;
    font-weight: 600;
}}
QPushButton#themeChoiceBtn:hover {{
    background-color: {t.bg_hover};
}}
QPushButton#themeChoiceBtn:checked {{
    background-color: {t.bg_selected};
    border-color: {t.accent};
}}
QFrame#settingsSection {{
    background-color: {t.bg_panel};
    border: 1px solid {t.border};
    border-radius: 10px;
}}
QFrame#dropZoneCard {{
    background-color: {t.bg_panel};
    border: 2px dashed {t.border};
    border-radius: 14px;
}}
QListWidget {{
    background-color: {t.bg_panel};
    border: none;
    border-right: 1px solid {t.border};
    padding: 6px;
    outline: none;
}}
QListWidget::item {{
    background-color: transparent;
    border: 2px solid transparent;
    border-radius: 8px;
    padding: 6px;
    margin: 2px 0px;
    color: {t.text_primary};
}}
QListWidget::item:hover {{
    background-color: {t.bg_hover};
}}
QListWidget::item:selected {{
    background-color: {t.bg_selected};
    border: 2px solid {t.accent};
    color: {t.text_primary};
}}
QSplitter::handle {{
    background-color: {t.border};
    width: 1px;
}}
QStatusBar {{
    background-color: {t.bg_panel};
    color: {t.text_muted};
    border-top: 1px solid {t.border};
    padding: 2px 8px;
}}
QStatusBar QLabel {{
    color: {t.text_muted};
    font-size: 12px;
}}
QStatusBar QPushButton {{
    padding: 2px 8px;
    min-height: 22px;
    font-size: 12px;
}}
QComboBox, QDoubleSpinBox, QLineEdit {{
    background-color: {t.bg_input};
    color: {t.text_primary};
    border: 1px solid {t.border};
    border-radius: 6px;
    padding: 4px 8px;
}}
QComboBox:disabled, QDoubleSpinBox:disabled {{
    color: {t.text_muted};
}}
QComboBox QAbstractItemView {{
    background-color: {t.bg_panel};
    color: {t.text_primary};
    border: 1px solid {t.border};
    selection-background-color: {t.bg_selected};
}}
QCheckBox {{
    spacing: 8px;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 9px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: {t.border};
    min-height: 28px;
    border-radius: 4px;
}}
QScrollBar::handle:vertical:hover {{
    background: {t.text_muted};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    height: 0px;
    background: none;
}}
QScrollBar:horizontal {{
    background: transparent;
    height: 9px;
    margin: 2px;
}}
QScrollBar::handle:horizontal {{
    background: {t.border};
    min-width: 28px;
    border-radius: 4px;
}}
QScrollBar::handle:horizontal:hover {{
    background: {t.text_muted};
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
    width: 0px;
    background: none;
}}
"""


def build_palette(t: ThemeSpec) -> QPalette:
    """Create a matching QPalette so native dialogs/scrollbars align with the theme."""
    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, QColor(t.bg_window))
    pal.setColor(QPalette.ColorRole.WindowText, QColor(t.text_primary))
    pal.setColor(QPalette.ColorRole.Base, QColor(t.bg_panel))
    pal.setColor(QPalette.ColorRole.AlternateBase, QColor(t.bg_input))
    pal.setColor(QPalette.ColorRole.Text, QColor(t.text_primary))
    pal.setColor(QPalette.ColorRole.Button, QColor(t.bg_input))
    pal.setColor(QPalette.ColorRole.ButtonText, QColor(t.text_primary))
    pal.setColor(QPalette.ColorRole.Highlight, QColor(t.accent))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor("#FFFFFF"))
    pal.setColor(QPalette.ColorRole.PlaceholderText, QColor(t.text_muted))
    return pal


class ThemeManager:
    """Manages Light/Dark theme state, system default detection, and QSettings persistence."""

    def __init__(self, app: QApplication | None = None) -> None:
        self._settings = QSettings("PDFree", "PDFree")
        saved = self._settings.value("theme", None)
        if saved in THEMES:
            self._theme = THEMES[str(saved)]
        else:
            self._theme = self._detect_system_theme(app)

    @staticmethod
    def _detect_system_theme(app: QApplication | None) -> ThemeSpec:
        inst = app or QApplication.instance()
        if isinstance(inst, QApplication):
            try:
                if inst.styleHints().colorScheme() == Qt.ColorScheme.Light:
                    return LIGHT_THEME
            except Exception:
                pass
        return DARK_THEME

    @property
    def theme(self) -> ThemeSpec:
        return self._theme

    def apply(self, app: QApplication | None = None) -> None:
        inst = app or QApplication.instance()
        if isinstance(inst, QApplication):
            inst.setPalette(build_palette(self._theme))
            inst.setStyleSheet(build_stylesheet(self._theme))

    def set_theme(self, name: str, app: QApplication | None = None) -> ThemeSpec:
        if name not in THEMES:
            raise ValueError(f"Unknown theme '{name}'. Expected 'dark' or 'light'.")
        self._theme = THEMES[name]
        self._settings.setValue("theme", name)
        self.apply(app)
        return self._theme

    def toggle(self, app: QApplication | None = None) -> ThemeSpec:
        next_name = "light" if self._theme.name == "dark" else "dark"
        return self.set_theme(next_name, app)
