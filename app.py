"""Application entry point for PDFree."""

from __future__ import annotations

import os
import sys

from PySide6.QtWidgets import QApplication

from ui.icons import render_svg_icon
from ui.main_window import MainWindow
from ui.theme import ThemeManager


def main() -> None:
    smoke_test = "--smoke-test" in sys.argv
    if smoke_test:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

    qt_args = [arg for arg in sys.argv if arg != "--smoke-test"]
    app = QApplication(qt_args)
    app.setOrganizationName("PDFree")
    app.setApplicationName("PDFree")
    app.setApplicationDisplayName("PDFree")
    app.setStyle("Fusion")

    theme_manager = ThemeManager(app)
    window = MainWindow(theme_manager=theme_manager)

    if smoke_test:
        icon = render_svg_icon("settings", theme_manager.theme.icon_color)
        assert not icon.isNull(), "SVG icon rendering failed"
        assert window.engine is not None
        window.render_manager.shutdown()
        window.engine.close()
        print("PDFREE_SMOKE_OK")
        sys.exit(0)

    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
