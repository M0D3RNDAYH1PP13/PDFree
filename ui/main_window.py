"""Main application window with themed toolbar, welcome drop zone, thumbnail sidebar, and canvas."""

from __future__ import annotations

from pathlib import Path

import pymupdf as fitz
from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import (
    QAction,
    QCloseEvent,
    QDragEnterEvent,
    QDropEvent,
    QImage,
    QKeySequence,
    QPixmap,
    QShortcut,
)
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QStatusBar,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from engine.pdf_engine import PDFEngine
from ui.canvas_view import RedactionCanvasView
from ui.dialogs import AboutDialog, ResizeDialog, SettingsDialog
from ui.icons import render_app_icon, render_app_pixmap, render_svg_icon
from ui.render_worker import ThumbnailRenderManager
from ui.theme import ThemeManager
from ui.thumbnail_strip import ThumbnailListWidget


def rgb_to_pixmap(rgb: bytes, w: int, h: int, stride: int, dpr: float = 1.0) -> QPixmap:
    """Safely convert raw PyMuPDF RGB bytes to a HiDPI QPixmap (copies buffer)."""
    img = QImage(rgb, w, h, stride, QImage.Format.Format_RGB888).copy()
    pix = QPixmap.fromImage(img)
    pix.setDevicePixelRatio(dpr)
    return pix


class MainWindow(QMainWindow):
    def __init__(self, theme_manager: ThemeManager | None = None) -> None:
        super().__init__()
        self.engine = PDFEngine()
        self.render_manager = ThumbnailRenderManager(self.engine, max_cache=150, parent=self)
        self.theme_manager = theme_manager or ThemeManager(QApplication.instance())
        self.current_page: int = -1

        self.setWindowTitle("PDFree — Offline PDF Editor & Redactor")
        self.setWindowIcon(render_app_icon(64))
        self.resize(1240, 840)
        self.setAcceptDrops(True)

        self._build_toolbar()
        self._build_menu_bar()
        self._build_central_ui()
        self._build_status_bar()
        self._build_shortcuts()

        self.apply_theme()
        self._update_ui_state()

    # ------------------------------------------------------------------
    # UI Construction
    # ------------------------------------------------------------------
    def _build_menu_bar(self) -> None:
        mb = self.menuBar()

        file_menu = mb.addMenu("File")
        file_menu.addAction(self.act_open)
        file_menu.addAction(self.act_save)
        file_menu.addSeparator()
        file_menu.addAction(self.act_add)

        self.act_extract = file_menu.addAction("Extract Selected Pages...", self.on_extract_selected)
        self.act_split_ranges = file_menu.addAction("Split by Page Ranges...", self.on_split_ranges)
        self.act_split_all = file_menu.addAction("Split Every Page...", self.on_split_all)
        file_menu.addSeparator()
        file_menu.addAction("Exit", self.close)

        edit_menu = mb.addMenu("Edit")
        edit_menu.addAction(self.act_undo)
        edit_menu.addAction(self.act_redo)
        edit_menu.addSeparator()
        edit_menu.addAction(self.act_delete)
        self.act_rot_cw = edit_menu.addAction("Rotate 90° CW", lambda: self.on_rotate(90))
        self.act_rot_ccw = edit_menu.addAction("Rotate 90° CCW", lambda: self.on_rotate(-90))
        self.act_rot_180 = edit_menu.addAction("Rotate 180°", lambda: self.on_rotate(180))
        edit_menu.addAction(self.act_resize)
        edit_menu.addSeparator()
        edit_menu.addAction(self.act_redact_tool)
        self.act_apply_menu = edit_menu.addAction("Apply Redactions", self.on_apply_redactions)

        view_menu = mb.addMenu("View")
        self.act_zoom_in = view_menu.addAction("Zoom In (Ctrl+=)", self.on_zoom_in)
        self.act_zoom_out = view_menu.addAction("Zoom Out (Ctrl+-)", self.on_zoom_out)
        self.act_zoom_100 = view_menu.addAction("Actual Size 100% (Ctrl+1)", self.on_zoom_100)
        self.act_fit_width = view_menu.addAction("Fit Width", self.on_fit_width)
        self.act_fit_page = view_menu.addAction("Fit Page (Ctrl+0)", self.on_fit_page)
        view_menu.addSeparator()
        self.act_theme = view_menu.addAction("Switch Theme", self.on_toggle_theme)

        self.act_settings = mb.addAction("Settings")
        self.act_settings.setShortcut(QKeySequence("Ctrl+,"))
        self.act_settings.setToolTip("Open Settings & Version Details (Ctrl+,)")
        self.act_settings.triggered.connect(self.on_settings)

    def _build_toolbar(self) -> None:
        tb = QToolBar("Main")
        tb.setMovable(False)
        tb.setIconSize(QSize(18, 18))
        tb.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.addToolBar(tb)

        self.act_open = QAction("Open", self)
        self.act_open.setShortcut(QKeySequence.StandardKey.Open)
        self.act_open.setToolTip("Open PDF (Ctrl+O)")
        self.act_open.triggered.connect(self.on_open)
        tb.addAction(self.act_open)

        self.act_save = QAction("Save As", self)
        self.act_save.setShortcuts([QKeySequence("Ctrl+Shift+S"), QKeySequence.StandardKey.Save])
        self.act_save.setToolTip("Save compacted PDF copy (Ctrl+S / Ctrl+Shift+S)")
        self.act_save.triggered.connect(self.on_save_as)
        tb.addAction(self.act_save)

        tb.addSeparator()

        self.act_undo = QAction("Undo", self)
        self.act_undo.setShortcut(QKeySequence.StandardKey.Undo)
        self.act_undo.setToolTip("Undo last action (Ctrl+Z)")
        self.act_undo.triggered.connect(self.on_undo)
        undo_btn = QToolButton(self)
        undo_btn.setDefaultAction(self.act_undo)
        undo_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        tb.addWidget(undo_btn)

        self.act_redo = QAction("Redo", self)
        self.act_redo.setShortcuts([QKeySequence.StandardKey.Redo, QKeySequence("Ctrl+Shift+Z")])
        self.act_redo.setToolTip("Redo action (Ctrl+Y)")
        self.act_redo.triggered.connect(self.on_redo)
        redo_btn = QToolButton(self)
        redo_btn.setDefaultAction(self.act_redo)
        redo_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        tb.addWidget(redo_btn)

        tb.addSeparator()

        self.act_add = QAction("Add PDF", self)
        self.act_add.setToolTip("Insert pages from another PDF after current page")
        self.act_add.triggered.connect(self.on_add_pdf)
        tb.addAction(self.act_add)

        self.split_btn = QToolButton(self)
        self.split_btn.setText("Split ▾")
        self.split_btn.setToolTip("Extract selected pages or split PDF into multiple files")
        self.split_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.split_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        split_menu = QMenu(self.split_btn)
        split_menu.addAction("Extract Selected Pages...", self.on_extract_selected)
        split_menu.addAction("Split by Page Ranges...", self.on_split_ranges)
        split_menu.addAction("Split Every Page...", self.on_split_all)
        self.split_btn.setMenu(split_menu)
        self.act_split_widget = tb.addWidget(self.split_btn)

        self.act_delete = QAction("Delete", self)
        self.act_delete.setToolTip("Delete selected page(s)")
        self.act_delete.triggered.connect(self.on_delete_pages)
        tb.addAction(self.act_delete)

        tb.addSeparator()

        self.rot_btn = QToolButton(self)
        self.rot_btn.setText("Rotate ▾")
        self.rot_btn.setToolTip("Rotate selected page(s)")
        self.rot_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.rot_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        rot_menu = QMenu(self.rot_btn)
        rot_menu.addAction("Rotate 90° CW", lambda: self.on_rotate(90))
        rot_menu.addAction("Rotate 90° CCW", lambda: self.on_rotate(-90))
        rot_menu.addAction("Rotate 180°", lambda: self.on_rotate(180))
        self.rot_btn.setMenu(rot_menu)
        self.act_rotate_widget = tb.addWidget(self.rot_btn)

        self.act_resize = QAction("Resize", self)
        self.act_resize.setToolTip("Standardize page dimensions (Letter, A4, Legal, Custom)")
        self.act_resize.triggered.connect(self.on_resize)
        tb.addAction(self.act_resize)

        tb.addSeparator()

        self.act_redact_tool = QAction("Redact", self)
        self.act_redact_tool.setCheckable(True)
        self.act_redact_tool.setToolTip("Draw redaction boxes on page (Esc to exit)")
        self.act_redact_tool.toggled.connect(lambda on: self.canvas.set_redact_mode(on))
        tb.addAction(self.act_redact_tool)

        self.btn_apply_redactions = QPushButton("Apply (0)")
        self.btn_apply_redactions.setObjectName("applyRedactionsBtn")
        self.btn_apply_redactions.setToolTip(
            "Permanently strip underlying text, vector art, and image pixels inside staged boxes"
        )
        self.btn_apply_redactions.clicked.connect(self.on_apply_redactions)
        tb.addWidget(self.btn_apply_redactions)

    def _build_central_ui(self) -> None:
        self.stack = QStackedWidget()

        # Index 0: Welcome / Empty Drop Zone
        welcome_page = QWidget()
        welcome_layout = QVBoxLayout(welcome_page)
        welcome_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        card = QFrame()
        card.setObjectName("dropZoneCard")
        card.setFixedSize(460, 310)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(32, 28, 32, 28)
        card_layout.setSpacing(12)
        card_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        logo_lbl = QLabel()
        logo_lbl.setPixmap(render_app_pixmap(64))
        logo_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        title_lbl = QLabel("PDFree")
        title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_lbl.setStyleSheet("font-size: 20px; font-weight: 700;")

        subtitle_lbl = QLabel(
            "Drop a PDF here, or click Open PDF (Ctrl+O)\n"
            "100% offline • Reorder pages • True permanent redaction"
        )
        subtitle_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle_lbl.setWordWrap(True)

        self.btn_welcome_open = QPushButton("Open PDF")
        self.btn_welcome_open.setObjectName("primaryBtn")
        self.btn_welcome_open.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_welcome_open.clicked.connect(self.on_open)

        card_layout.addWidget(logo_lbl)
        card_layout.addWidget(title_lbl)
        card_layout.addWidget(subtitle_lbl)
        card_layout.addSpacing(8)
        card_layout.addWidget(self.btn_welcome_open, 0, Qt.AlignmentFlag.AlignCenter)
        welcome_layout.addWidget(card)

        # Index 1: Document Workspace (Thumbnails + Canvas)
        splitter = QSplitter(Qt.Orientation.Horizontal)

        self.thumb_list = ThumbnailListWidget(self.render_manager)
        self.thumb_list.setMinimumWidth(185)
        self.thumb_list.setMaximumWidth(285)
        self.thumb_list.currentRowChanged.connect(self.on_page_selected)
        self.thumb_list.reordered.connect(self.on_pages_reordered)

        self.canvas = RedactionCanvasView()
        self.canvas.redaction_added.connect(self.on_redaction_added)
        self.canvas.redaction_updated.connect(self.on_redaction_updated)
        self.canvas.redaction_removed.connect(self.on_redaction_removed)
        self.canvas.zoom_changed.connect(self._refresh_current_page)
        self.canvas.escape_pressed.connect(self._exit_redact_mode)

        splitter.addWidget(self.thumb_list)
        splitter.addWidget(self.canvas)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)

        self.stack.addWidget(welcome_page)
        self.stack.addWidget(splitter)
        self.stack.setCurrentIndex(0)
        self.setCentralWidget(self.stack)

    def _build_status_bar(self) -> None:
        sb = QStatusBar()
        self.lbl_status = QLabel("Drop a PDF or press Ctrl+O to begin.")
        sb.addWidget(self.lbl_status, 1)

        zoom_box = QWidget()
        zl = QHBoxLayout(zoom_box)
        zl.setContentsMargins(0, 0, 0, 0)
        zl.setSpacing(4)

        self.btn_zoom_out = QPushButton("-")
        self.btn_zoom_out.setFixedWidth(28)
        self.btn_zoom_out.setToolTip("Zoom Out (Ctrl+-)")
        self.btn_zoom_out.clicked.connect(self.on_zoom_out)

        self.lbl_zoom = QLabel("100%")
        self.lbl_zoom.setMinimumWidth(42)
        self.lbl_zoom.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.btn_zoom_in = QPushButton("+")
        self.btn_zoom_in.setFixedWidth(28)
        self.btn_zoom_in.setToolTip("Zoom In (Ctrl+=)")
        self.btn_zoom_in.clicked.connect(self.on_zoom_in)

        self.btn_fit_width = QPushButton("Fit Width")
        self.btn_fit_width.setToolTip("Fit page width to viewport")
        self.btn_fit_width.clicked.connect(self.on_fit_width)

        self.btn_fit_page = QPushButton("Fit Page")
        self.btn_fit_page.setToolTip("Fit whole page to viewport (Ctrl+0)")
        self.btn_fit_page.clicked.connect(self.on_fit_page)

        for w in (
            self.btn_zoom_out,
            self.lbl_zoom,
            self.btn_zoom_in,
            self.btn_fit_width,
            self.btn_fit_page,
        ):
            zl.addWidget(w)
        sb.addPermanentWidget(zoom_box)
        self.setStatusBar(sb)

    def _build_shortcuts(self) -> None:
        QShortcut(QKeySequence("Ctrl+0"), self, activated=self.on_fit_page)
        QShortcut(QKeySequence("Ctrl+1"), self, activated=self.on_zoom_100)
        QShortcut(QKeySequence("Ctrl+="), self, activated=self.on_zoom_in)
        QShortcut(QKeySequence("Ctrl++"), self, activated=self.on_zoom_in)
        QShortcut(QKeySequence("Ctrl+-"), self, activated=self.on_zoom_out)
        QShortcut(QKeySequence("Escape"), self, activated=self._exit_redact_mode)

    # ------------------------------------------------------------------
    # Theme Application
    # ------------------------------------------------------------------
    def apply_theme(self) -> None:
        self.theme_manager.apply(QApplication.instance())
        t = self.theme_manager.theme
        ic = t.icon_color

        self.act_open.setIcon(render_svg_icon("open", ic))
        self.act_save.setIcon(render_svg_icon("save", ic))
        self.act_undo.setIcon(render_svg_icon("undo", ic))
        self.act_redo.setIcon(render_svg_icon("redo", ic))
        self.act_add.setIcon(render_svg_icon("add_pdf", ic))
        self.split_btn.setIcon(render_svg_icon("split", ic))
        self.act_delete.setIcon(render_svg_icon("delete", ic))
        self.rot_btn.setIcon(render_svg_icon("rotate", ic))
        self.act_resize.setIcon(render_svg_icon("resize", ic))
        self.act_redact_tool.setIcon(render_svg_icon("redact", ic))
        self.btn_apply_redactions.setIcon(render_svg_icon("apply", "#FFFFFF", size=16))
        self.act_settings.setIcon(render_svg_icon("settings", ic))

        if t.name == "dark":
            self.act_theme.setIcon(render_svg_icon("sun", ic))
            self.act_theme.setText("Switch to Light Theme")
        else:
            self.act_theme.setIcon(render_svg_icon("moon", ic))
            self.act_theme.setText("Switch to Dark Theme")

        self.canvas.apply_theme(t)
        self.thumb_list.apply_theme(t)
        if self.engine.doc is not None and 0 <= self.current_page < self.engine.page_count:
            self._refresh_current_page()

    def set_theme_by_name(self, name: str) -> None:
        self.theme_manager.set_theme(name, QApplication.instance())
        self.apply_theme()

    def on_toggle_theme(self) -> None:
        self.theme_manager.toggle(QApplication.instance())
        self.apply_theme()

    # ------------------------------------------------------------------
    # State & Refresh Helpers
    # ------------------------------------------------------------------
    def _selected_indices(self) -> list[int]:
        rows = sorted(self.thumb_list.row(it) for it in self.thumb_list.selectedItems())
        if not rows and 0 <= self.current_page < self.engine.page_count:
            return [self.current_page]
        return rows

    def _rebuild_thumbnails(self, select_row: int = 0) -> None:
        page_entries = [
            (
                self.engine.page_id_at(i),
                self.engine.page_size_label(i),
                len(self.engine.get_staged_redactions(i)),
            )
            for i in range(self.engine.page_count)
        ]
        target_row = max(0, min(select_row, len(page_entries) - 1)) if page_entries else -1
        self.thumb_list.populate(
            self.engine.generation, page_entries, select_row=max(0, target_row)
        )
        if page_entries:
            self.on_page_selected(target_row)
        else:
            self.current_page = -1
            self.canvas.clear_canvas()
        self._update_ui_state()

    def _refresh_current_page(self) -> None:
        if self.engine.doc is None or not (0 <= self.current_page < self.engine.page_count):
            return
        dpr = self.devicePixelRatioF()
        render_scale = self.canvas.zoom * dpr
        rgb, w, h, stride = self.engine.render_page_rgb(self.current_page, scale=render_scale)
        pix = rgb_to_pixmap(rgb, w, h, stride, dpr=dpr)
        pw, ph = self.engine.page_size_pt(self.current_page)
        staged = self.engine.get_staged_redactions(self.current_page)
        self.canvas.display_page(pix, pw, ph, staged)
        self._update_ui_state()

    def _update_ui_state(self) -> None:
        has_doc = self.engine.doc is not None and self.engine.page_count > 0
        self.stack.setCurrentIndex(1 if has_doc else 0)

        for act in (
            self.act_save,
            self.act_add,
            self.act_extract,
            self.act_split_ranges,
            self.act_split_all,
            self.act_split_widget,
            self.act_delete,
            self.act_rot_cw,
            self.act_rot_ccw,
            self.act_rot_180,
            self.act_rotate_widget,
            self.act_resize,
            self.act_redact_tool,
            self.act_zoom_in,
            self.act_zoom_out,
            self.act_zoom_100,
            self.act_fit_width,
            self.act_fit_page,
        ):
            act.setEnabled(has_doc)

        for w in (
            self.btn_zoom_out,
            self.btn_zoom_in,
            self.btn_fit_width,
            self.btn_fit_page,
        ):
            w.setEnabled(has_doc)

        self.act_undo.setEnabled(has_doc and self.engine.can_undo)
        self.act_redo.setEnabled(has_doc and self.engine.can_redo)

        pending = self.engine.total_staged_redactions()
        self.btn_apply_redactions.setText(f"Apply ({pending})")
        self.btn_apply_redactions.setEnabled(has_doc and pending > 0)
        self.act_apply_menu.setEnabled(has_doc and pending > 0)
        self.lbl_zoom.setText(f"{int(round(self.canvas.zoom * 100))}%")

        if has_doc and 0 <= self.current_page < self.engine.page_count:
            pw, ph = self.engine.page_size_pt(self.current_page)
            size_label = self.engine.page_size_label(self.current_page)
            dirty = " • Unsaved*" if self.engine.is_modified else ""
            name = self.engine.source_path.name if self.engine.source_path else "Untitled"
            self.setWindowTitle(
                f"{name}{'*' if self.engine.is_modified else ''} — PDFree"
            )
            self.lbl_status.setText(
                f"Page {self.current_page + 1} of {self.engine.page_count}  |  "
                f"{size_label} ({pw:.0f} × {ph:.0f} pt){dirty}"
            )
        else:
            self.setWindowTitle("PDFree — Offline PDF Editor & Redactor")
            self.lbl_status.setText("Drop a PDF or press Ctrl+O to begin.")

    def _exit_redact_mode(self) -> None:
        if self.act_redact_tool.isChecked():
            self.act_redact_tool.setChecked(False)

    # ------------------------------------------------------------------
    # Drag & Drop PDF Loading
    # ------------------------------------------------------------------
    @staticmethod
    def _extract_dropped_pdf(event) -> Path | None:
        mime = event.mimeData()
        if not mime or not mime.hasUrls():
            return None
        for url in mime.urls():
            if url.isLocalFile():
                p = Path(url.toLocalFile())
                if p.suffix.lower() == ".pdf" and p.is_file():
                    return p
        return None

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if self._extract_dropped_pdf(event) is not None:
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        pdf_path = self._extract_dropped_pdf(event)
        if pdf_path is None:
            event.ignore()
            return

        if self.engine.doc is None:
            self.open_pdf_path(pdf_path)
            event.acceptProposedAction()
            return

        msg = QMessageBox(self)
        msg.setWindowTitle("Open or Insert PDF")
        msg.setText(f"'{pdf_path.name}' was dropped onto an open document.")
        btn_replace = msg.addButton("Open (Replace Current)", QMessageBox.ButtonRole.AcceptRole)
        btn_insert = msg.addButton("Insert Pages into Current", QMessageBox.ButtonRole.ActionRole)
        msg.addButton(QMessageBox.StandardButton.Cancel)
        msg.exec()

        clicked = msg.clickedButton()
        if clicked == btn_replace:
            self.open_pdf_path(pdf_path)
        elif clicked == btn_insert:
            insert_at = self.current_page + 1 if self.current_page >= 0 else -1
            try:
                added = self.engine.insert_external_pdf(pdf_path, insert_at=insert_at)
                self._rebuild_thumbnails(select_row=max(0, insert_at))
                self.statusBar().showMessage(f"Inserted {added} page(s).", 3000)
            except Exception as exc:
                QMessageBox.critical(self, "Insert Failed", str(exc))
        event.acceptProposedAction()

    # ------------------------------------------------------------------
    # Action Handlers
    # ------------------------------------------------------------------
    def open_pdf_path(self, path: str | Path) -> None:
        try:
            self.render_manager.clear()
            self.engine.open(path)
            self._rebuild_thumbnails(select_row=0)
            self.on_fit_width()
        except Exception as exc:
            QMessageBox.critical(self, "Open Failed", str(exc))

    def on_open(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Open PDF", "", "PDF Files (*.pdf)")
        if path:
            self.open_pdf_path(path)

    def on_save_as(self) -> None:
        if self.engine.total_staged_redactions() > 0:
            reply = QMessageBox.warning(
                self,
                "Unapplied Redactions",
                "You have staged redaction boxes that have NOT been permanently burned yet.\n"
                "Save anyway without redacting them?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return

        default = (
            str(self.engine.source_path.with_stem(self.engine.source_path.stem + "_edited"))
            if self.engine.source_path
            else "output.pdf"
        )
        path, _ = QFileDialog.getSaveFileName(self, "Save PDF As", default, "PDF Files (*.pdf)")
        if not path:
            return
        try:
            self.engine.save_as(path, scrub_metadata=False)
            self._update_ui_state()
            self.statusBar().showMessage(f"Saved: {path}", 4000)
        except Exception as exc:
            QMessageBox.critical(self, "Save Failed", str(exc))

    def on_undo(self) -> None:
        if self.engine.undo():
            target = max(0, min(self.current_page, self.engine.page_count - 1))
            self._rebuild_thumbnails(select_row=target)

    def on_redo(self) -> None:
        if self.engine.redo():
            target = max(0, min(self.current_page, self.engine.page_count - 1))
            self._rebuild_thumbnails(select_row=target)

    def on_add_pdf(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Insert External PDF", "", "PDF Files (*.pdf)"
        )
        if not path:
            return
        insert_at = self.current_page + 1 if self.current_page >= 0 else -1
        try:
            added = self.engine.insert_external_pdf(path, insert_at=insert_at)
            self._rebuild_thumbnails(select_row=max(0, insert_at))
            self.statusBar().showMessage(f"Inserted {added} page(s).", 3000)
        except Exception as exc:
            QMessageBox.critical(self, "Insert Failed", str(exc))

    def on_delete_pages(self) -> None:
        indices = self._selected_indices()
        if not indices:
            return
        try:
            self.engine.delete_pages(indices)
            self._rebuild_thumbnails(select_row=min(indices[0], self.engine.page_count - 1))
        except Exception as exc:
            QMessageBox.warning(self, "Delete Pages", str(exc))

    def on_pages_reordered(self, new_page_ids: list[int]) -> None:
        try:
            self.engine.reorder_by_page_ids(new_page_ids)
            row = max(0, self.thumb_list.currentRow())
            self._rebuild_thumbnails(select_row=row)
        except Exception as exc:
            QMessageBox.critical(self, "Reorder Failed", str(exc))

    def on_extract_selected(self) -> None:
        indices = self._selected_indices()
        if not indices:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Extract Selected Pages", "extracted.pdf", "PDF Files (*.pdf)"
        )
        if not path:
            return
        try:
            self.engine.extract_pages(indices, path)
            self.statusBar().showMessage(
                f"Extracted {len(indices)} page(s) to {Path(path).name}.", 4000
            )
        except Exception as exc:
            QMessageBox.critical(self, "Extract Failed", str(exc))

    def on_split_ranges(self) -> None:
        spec, ok = QInputDialog.getText(
            self,
            "Split by Page Ranges",
            f"Enter semicolon-separated groups (1–{self.engine.page_count}), e.g. '1-3; 4-6; 7':",
        )
        if not ok or not spec.strip():
            return
        out_dir = QFileDialog.getExistingDirectory(self, "Select Output Folder")
        if not out_dir:
            return
        try:
            stem = self.engine.source_path.stem if self.engine.source_path else "split"
            files = self.engine.split_by_ranges(spec, out_dir, prefix=stem)
            QMessageBox.information(
                self, "Split Complete", f"Created {len(files)} PDF file(s) in:\n{out_dir}"
            )
        except Exception as exc:
            QMessageBox.warning(self, "Split Failed", str(exc))

    def on_split_all(self) -> None:
        out_dir = QFileDialog.getExistingDirectory(self, "Select Output Folder")
        if not out_dir:
            return
        try:
            stem = self.engine.source_path.stem if self.engine.source_path else "page"
            files = self.engine.split_individual(out_dir, prefix=stem)
            QMessageBox.information(
                self, "Split Complete", f"Created {len(files)} single-page PDFs."
            )
        except Exception as exc:
            QMessageBox.critical(self, "Split Failed", str(exc))

    def on_rotate(self, degrees: int) -> None:
        indices = self._selected_indices()
        try:
            self.engine.rotate_pages(indices, degrees)
            self._rebuild_thumbnails(select_row=self.current_page)
        except Exception as exc:
            QMessageBox.warning(self, "Rotate Pages", str(exc))

    def on_resize(self) -> None:
        dlg = ResizeDialog(self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        indices = (
            list(range(self.engine.page_count))
            if dlg.apply_all.isChecked()
            else self._selected_indices()
        )
        try:
            self.engine.resize_pages(
                indices,
                target_w=dlg.w_spin.value(),
                target_h=dlg.h_spin.value(),
                auto_orient=dlg.auto_orient.isChecked(),
            )
            self._rebuild_thumbnails(select_row=self.current_page)
        except Exception as exc:
            QMessageBox.warning(self, "Resize Pages", str(exc))

    def on_page_selected(self, row: int) -> None:
        if 0 <= row < self.engine.page_count:
            self.current_page = row
            self._refresh_current_page()

    def on_zoom_in(self) -> None:
        self.canvas.set_zoom(self.canvas.zoom * 1.2)

    def on_zoom_out(self) -> None:
        self.canvas.set_zoom(self.canvas.zoom / 1.2)

    def on_zoom_100(self) -> None:
        self.canvas.set_zoom(1.0)

    def on_fit_width(self) -> None:
        if self.engine.doc is None or self.current_page < 0:
            return
        pw, _ = self.engine.page_size_pt(self.current_page)
        avail = max(self.canvas.viewport().width() - 48, 200)
        self.canvas.set_zoom(avail / max(pw, 1.0))

    def on_fit_page(self) -> None:
        if self.engine.doc is None or self.current_page < 0:
            return
        pw, ph = self.engine.page_size_pt(self.current_page)
        avail_w = max(self.canvas.viewport().width() - 48, 200)
        avail_h = max(self.canvas.viewport().height() - 48, 200)
        self.canvas.set_zoom(min(avail_w / max(pw, 1.0), avail_h / max(ph, 1.0)))

    def on_redaction_added(self, rect: QRectF) -> None:
        if self.current_page < 0:
            return
        self.engine.add_staged_redaction(
            self.current_page, fitz.Rect(rect.left(), rect.top(), rect.right(), rect.bottom())
        )
        self._rebuild_thumbnails(select_row=self.current_page)

    def on_redaction_updated(self, box_idx: int, rect: QRectF) -> None:
        if self.current_page < 0:
            return
        changed = self.engine.update_staged_redaction(
            self.current_page,
            box_idx,
            fitz.Rect(rect.left(), rect.top(), rect.right(), rect.bottom()),
        )
        if changed:
            self.thumb_list.update_item_caption(
                self.current_page,
                self.engine.page_size_label(self.current_page),
                len(self.engine.get_staged_redactions(self.current_page)),
            )
            self._update_ui_state()

    def on_redaction_removed(self, box_idx: int) -> None:
        if self.current_page < 0:
            return
        self.engine.remove_staged_redaction(self.current_page, box_idx)
        self._rebuild_thumbnails(select_row=self.current_page)

    def on_apply_redactions(self) -> None:
        total = self.engine.total_staged_redactions()
        if total == 0:
            return
        reply = QMessageBox.warning(
            self,
            "Confirm Permanent Redaction",
            f"Permanently burn {total} redaction box(es) and scrub document metadata?\n\n"
            "Underlying text objects, vector paths, and image pixels will be irreversibly "
            "removed from the in-memory document (your original file remains untouched until Save As).",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        report = self.engine.apply_all_redactions(scrub_metadata=True)
        self.act_redact_tool.setChecked(False)
        self._rebuild_thumbnails(select_row=self.current_page)
        msg = f"Permanently redacted {report['boxes']} region(s) across {report['pages']} page(s)."
        if report["residual_warnings"]:
            msg += f" Warning: {report['residual_warnings']} box(es) reported residual text."
        QMessageBox.information(self, "Redaction Applied", msg)

    def on_settings(self) -> None:
        SettingsDialog(self.theme_manager, self.set_theme_by_name, self).exec()

    def on_about(self) -> None:
        AboutDialog(self).exec()

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.engine.is_modified or self.engine.total_staged_redactions() > 0:
            reply = QMessageBox.warning(
                self,
                "Unsaved Changes",
                "You have unsaved changes or unapplied staged redactions.\n"
                "Exit anyway without saving?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
        self.render_manager.shutdown()
        self.engine.close()
        event.accept()
