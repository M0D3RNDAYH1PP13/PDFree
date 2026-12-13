"""Scrollable page thumbnail strip with multi-select, drag-drop, and lazy rendering."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QAbstractItemView, QListWidget, QListWidgetItem

from ui.render_worker import ThumbnailRenderManager
from ui.theme import DARK_THEME, ThemeSpec


def _make_placeholder_icon(
    bg_hex: str = "#2B303B", border_hex: str = "#3E4554", width: int = 130, height: int = 168
) -> QIcon:
    pix = QPixmap(width, height)
    pix.fill(QColor(bg_hex))
    painter = QPainter(pix)
    painter.setPen(QColor(border_hex))
    painter.drawRect(0, 0, width - 1, height - 1)
    painter.end()
    return QIcon(pix)


class ThumbnailListWidget(QListWidget):
    """Multi-select thumbnail strip with drag-and-drop page reordering and lazy worker renders."""

    reordered = Signal(list)  # Emits new ordered list of stable page_ids

    def __init__(self, render_manager: ThumbnailRenderManager) -> None:
        super().__init__()
        self._render_manager = render_manager
        self._active_generation: int = -1
        self._page_id_to_row: dict[int, int] = {}
        self._theme: ThemeSpec = DARK_THEME
        self._placeholder_icon = _make_placeholder_icon(
            self._theme.thumb_bg, self._theme.thumb_border
        )

        self.setViewMode(QListWidget.ViewMode.IconMode)
        self.setFlow(QListWidget.Flow.TopToBottom)
        self.setWrapping(False)
        self.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.setIconSize(QSize(130, 175))
        self.setSpacing(8)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(QListWidget.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)

        self.verticalScrollBar().valueChanged.connect(lambda _v: self.schedule_visible_renders())
        self._render_manager.thumbnail_ready.connect(self._on_thumbnail_ready)

    def apply_theme(self, theme: ThemeSpec) -> None:
        self._theme = theme
        self._placeholder_icon = _make_placeholder_icon(theme.thumb_bg, theme.thumb_border)
        if self._active_generation >= 0:
            for row in range(self.count()):
                item = self.item(row)
                if item is None:
                    continue
                pid = int(item.data(Qt.ItemDataRole.UserRole))
                if self._render_manager.get_cached(self._active_generation, pid) is None:
                    item.setIcon(self._placeholder_icon)

    def populate(
        self,
        generation: int,
        page_entries: list[tuple[int, str, int]],  # [(page_id, size_label, staged_count), ...]
        select_row: int = 0,
    ) -> None:
        """Populate thumbnail items immediately with cached icons or placeholders."""
        self.blockSignals(True)
        self.clear()
        self._active_generation = generation
        self._page_id_to_row.clear()

        for row, (pid, size_label, staged_count) in enumerate(page_entries):
            label = f"Page {row + 1}  •  {size_label}"
            if staged_count > 0:
                label += f"\n● {staged_count} redact"
            cached = self._render_manager.get_cached(generation, pid)
            icon = QIcon(cached) if cached is not None else self._placeholder_icon
            item = QListWidgetItem(icon, label)
            item.setTextAlignment(Qt.AlignmentFlag.AlignHCenter)
            item.setData(Qt.ItemDataRole.UserRole, pid)
            self.addItem(item)
            self._page_id_to_row[pid] = row

        if page_entries:
            clamped = max(0, min(select_row, len(page_entries) - 1))
            self.setCurrentRow(clamped)
        self.blockSignals(False)
        self.schedule_visible_renders()

    def update_item_caption(self, row: int, size_label: str, staged_count: int) -> None:
        """Update a single thumbnail's text caption without rebuilding icons."""
        item = self.item(row)
        if item is None:
            return
        label = f"Page {row + 1}  •  {size_label}"
        if staged_count > 0:
            label += f"\n● {staged_count} redact"
        item.setText(label)

    def schedule_visible_renders(self) -> None:
        """Queue background renders only for visible rows (+/- 6 buffer)."""
        count = self.count()
        if count == 0 or self._active_generation < 0:
            return

        vp_rect = self.viewport().rect()
        top_idx = self.indexAt(vp_rect.topLeft()).row()
        bot_idx = self.indexAt(vp_rect.bottomLeft()).row()

        if top_idx < 0:
            top_idx = max(0, self.currentRow())
        if bot_idx < 0:
            bot_idx = min(count - 1, top_idx + 8)

        start = max(0, top_idx - 6)
        end = min(count - 1, bot_idx + 6)
        dpr = self.devicePixelRatioF()
        width_px = max(130, int(130 * dpr))

        for row in range(start, end + 1):
            item = self.item(row)
            if item is None:
                continue
            pid = int(item.data(Qt.ItemDataRole.UserRole))
            if self._render_manager.get_cached(self._active_generation, pid) is None:
                self._render_manager.request_thumbnail(
                    self._active_generation, pid, width_px=width_px, dpr=dpr
                )

    def _on_thumbnail_ready(self, generation: int, page_id: int, pixmap: QPixmap) -> None:
        if generation != self._active_generation:
            return
        row = self._page_id_to_row.get(page_id)
        if row is None or row >= self.count():
            return
        item = self.item(row)
        if item is not None and int(item.data(Qt.ItemDataRole.UserRole)) == page_id:
            item.setIcon(QIcon(pixmap))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.schedule_visible_renders()

    def dropEvent(self, event) -> None:
        super().dropEvent(event)
        new_ids = [int(self.item(i).data(Qt.ItemDataRole.UserRole)) for i in range(self.count())]
        self.reordered.emit(new_ids)
