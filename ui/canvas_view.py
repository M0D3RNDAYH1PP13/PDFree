"""Interactive page preview canvas with HiDPI zoom/pan and movable/resizable redaction boxes."""

from __future__ import annotations

import pymupdf as fitz
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QPainter, QPen, QPixmap, QTransform
from PySide6.QtWidgets import (
    QGraphicsItem,
    QGraphicsPixmapItem,
    QGraphicsRectItem,
    QGraphicsScene,
    QGraphicsView,
    QStyle,
)

from ui.theme import DARK_THEME, ThemeSpec

_HANDLE_CURSORS: dict[str, Qt.CursorShape] = {
    "tl": Qt.CursorShape.SizeFDiagCursor,
    "br": Qt.CursorShape.SizeFDiagCursor,
    "tr": Qt.CursorShape.SizeBDiagCursor,
    "bl": Qt.CursorShape.SizeBDiagCursor,
    "l": Qt.CursorShape.SizeHorCursor,
    "r": Qt.CursorShape.SizeHorCursor,
    "t": Qt.CursorShape.SizeVerCursor,
    "b": Qt.CursorShape.SizeVerCursor,
    "move": Qt.CursorShape.SizeAllCursor,
}


class RedactionBoxItem(QGraphicsRectItem):
    """Interactive staged redaction box supporting drag-to-move and 8-handle resizing."""

    MIN_SIZE_PT = 4.0

    def __init__(
        self,
        box_index: int,
        rect: QRectF,
        page_rect: QRectF,
        canvas: RedactionCanvasView,
    ) -> None:
        super().__init__(rect)
        self.box_index = box_index
        self._page_rect = page_rect
        self._canvas = canvas
        self._active_mode: str | None = None
        self._press_pos = QPointF()
        self._orig_rect = QRectF()

        pen = QPen(QColor("#EF4444"), 1.6, Qt.PenStyle.DashLine)
        pen.setCosmetic(True)
        self.setPen(pen)
        self.setBrush(QBrush(QColor(220, 38, 38, 72)))
        self.setZValue(10)
        self.setAcceptHoverEvents(True)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, True)

    def _view_zoom(self) -> float:
        return max(self._canvas.zoom, 0.25)

    def _handle_points(self, r: QRectF) -> dict[str, QPointF]:
        cx = r.center().x()
        cy = r.center().y()
        return {
            "tl": r.topLeft(),
            "t": QPointF(cx, r.top()),
            "tr": r.topRight(),
            "r": QPointF(r.right(), cy),
            "br": r.bottomRight(),
            "b": QPointF(cx, r.bottom()),
            "bl": r.bottomLeft(),
            "l": QPointF(r.left(), cy),
        }

    def _hit_mode(self, pos: QPointF) -> str | None:
        margin = 7.0 / self._view_zoom()
        r = self.rect()
        for name, pt in self._handle_points(r).items():
            if abs(pos.x() - pt.x()) <= margin and abs(pos.y() - pt.y()) <= margin:
                return name
        if r.contains(pos):
            return "move"
        return None

    def shape(self):
        # Expand hit-test path slightly so corner handles are easy to grab
        path = super().shape()
        pad = 6.0 / self._view_zoom()
        padded = self.rect().adjusted(-pad, -pad, pad, pad)
        path.addRect(padded)
        return path

    def hoverMoveEvent(self, event) -> None:
        mode = self._hit_mode(event.pos())
        if mode in _HANDLE_CURSORS:
            self.setCursor(_HANDLE_CURSORS[mode])
        else:
            self.unsetCursor()
        super().hoverMoveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._active_mode = self._hit_mode(event.pos())
            self._press_pos = event.pos()
            self._orig_rect = QRectF(self.rect())
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._active_mode is None:
            super().mouseMoveEvent(event)
            return

        dx = event.pos().x() - self._press_pos.x()
        dy = event.pos().y() - self._press_pos.y()
        o = self._orig_rect
        p = self._page_rect
        m = self.MIN_SIZE_PT

        if self._active_mode == "move":
            nx = max(p.left(), min(o.left() + dx, p.right() - o.width()))
            ny = max(p.top(), min(o.top() + dy, p.bottom() - o.height()))
            self.setRect(QRectF(nx, ny, o.width(), o.height()))
            return

        left, top, right, bottom = o.left(), o.top(), o.right(), o.bottom()
        if "l" in self._active_mode:
            left = min(max(o.left() + dx, p.left()), right - m)
        if "r" in self._active_mode:
            right = max(min(o.right() + dx, p.right()), left + m)
        if "t" in self._active_mode:
            top = min(max(o.top() + dy, p.top()), bottom - m)
        if "b" in self._active_mode:
            bottom = max(min(o.bottom() + dy, p.bottom()), top + m)
        self.setRect(QRectF(left, top, right - left, bottom - top))

    def mouseReleaseEvent(self, event) -> None:
        if self._active_mode is not None:
            new_rect = self.rect()
            changed = new_rect != self._orig_rect
            self._active_mode = None
            if changed:
                self._canvas.redaction_updated.emit(self.box_index, new_rect)
        super().mouseReleaseEvent(event)

    def paint(self, painter: QPainter, option, widget=None) -> None:
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        r = self.rect()

        painter.save()
        if selected:
            sel_pen = QPen(QColor("#F87171"), 2.0, Qt.PenStyle.SolidLine)
            sel_pen.setCosmetic(True)
            painter.setPen(sel_pen)
            painter.setBrush(QBrush(QColor(239, 68, 68, 92)))
        else:
            painter.setPen(self.pen())
            painter.setBrush(self.brush())
        painter.drawRect(r)

        if selected:
            hs = 7.0 / self._view_zoom()
            half = hs / 2.0
            handle_pen = QPen(QColor("#DC2626"), 1.2)
            handle_pen.setCosmetic(True)
            painter.setPen(handle_pen)
            painter.setBrush(QBrush(QColor("#FFFFFF")))
            for pt in self._handle_points(r).values():
                painter.drawRect(QRectF(pt.x() - half, pt.y() - half, hs, hs))
        painter.restore()


class RedactionCanvasView(QGraphicsView):
    """
    Page preview canvas where scene units == 72 DPI PDF points.
    Supports crisp HiDPI zoom, pan, and drawing/moving/resizing staged redaction boxes.
    """

    redaction_added = Signal(QRectF)
    redaction_updated = Signal(int, QRectF)
    redaction_removed = Signal(int)
    zoom_changed = Signal(float)
    escape_pressed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self._theme: ThemeSpec = DARK_THEME
        self.setBackgroundBrush(QBrush(QColor(self._theme.bg_canvas)))
        self.setRenderHints(
            QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform
        )
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)

        self._pixmap_item: QGraphicsPixmapItem | None = None
        self._box_items: list[RedactionBoxItem] = []
        self._page_rect = QRectF()
        self._zoom: float = 1.0
        self._redact_mode: bool = False
        self._drag_origin: QPointF | None = None
        self._rubber_item: QGraphicsRectItem | None = None

    @property
    def zoom(self) -> float:
        return self._zoom

    def apply_theme(self, theme: ThemeSpec) -> None:
        self._theme = theme
        self.setBackgroundBrush(QBrush(QColor(theme.bg_canvas)))

    def set_redact_mode(self, enabled: bool) -> None:
        self._redact_mode = enabled
        if enabled:
            self.setDragMode(QGraphicsView.DragMode.NoDrag)
            self.viewport().setCursor(Qt.CursorShape.CrossCursor)
        else:
            self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
            self.viewport().unsetCursor()

    def clear_canvas(self) -> None:
        self._scene.clear()
        self._box_items.clear()
        self._pixmap_item = None
        self._page_rect = QRectF()

    def display_page(
        self,
        pixmap: QPixmap,
        page_w_pt: float,
        page_h_pt: float,
        staged_rects: list[fitz.Rect],
    ) -> None:
        self._scene.clear()
        self._box_items.clear()
        self._page_rect = QRectF(0, 0, page_w_pt, page_h_pt)
        self._scene.setSceneRect(self._page_rect.adjusted(-32, -32, 32, 32))

        # Subtle drop-shadow behind the PDF page
        shadow_offset = 6.0 / max(self._zoom, 0.25)
        shadow_color = QColor(self._theme.page_shadow)
        shadow_color.setAlpha(110)
        shadow = self._scene.addRect(
            self._page_rect.translated(shadow_offset, shadow_offset),
            QPen(Qt.PenStyle.NoPen),
            QBrush(shadow_color),
        )
        shadow.setZValue(-2)

        self._pixmap_item = self._scene.addPixmap(pixmap)
        # Scale pixmap down by 1/zoom so its scene bounds equal exact PDF points
        self._pixmap_item.setScale(1.0 / self._zoom)
        self._pixmap_item.setZValue(0)

        border_pen = QPen(QColor(self._theme.border), 1.0)
        border_pen.setCosmetic(True)
        border_item = self._scene.addRect(self._page_rect, border_pen, QBrush(Qt.BrushStyle.NoBrush))
        border_item.setZValue(1)

        for idx, r in enumerate(staged_rects):
            item = RedactionBoxItem(
                idx, QRectF(r.x0, r.y0, r.width, r.height), self._page_rect, self
            )
            self._scene.addItem(item)
            self._box_items.append(item)

        self.setTransform(QTransform.fromScale(self._zoom, self._zoom))

    def set_zoom(self, new_zoom: float) -> None:
        clamped = max(0.25, min(new_zoom, 4.0))
        if abs(clamped - self._zoom) < 1e-3:
            return
        self._zoom = clamped
        self.setTransform(QTransform.fromScale(self._zoom, self._zoom))
        self.zoom_changed.emit(self._zoom)

    def wheelEvent(self, event) -> None:
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            factor = 1.15 if event.angleDelta().y() > 0 else (1.0 / 1.15)
            self.set_zoom(self._zoom * factor)
            event.accept()
        else:
            super().wheelEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._pixmap_item:
            scene_pos = self.mapToScene(event.position().toPoint())
            hit = [
                it
                for it in self._scene.items(scene_pos)
                if isinstance(it, RedactionBoxItem)
            ]
            if hit:
                super().mousePressEvent(event)
                return

            if self._redact_mode:
                self._drag_origin = scene_pos
                pen = QPen(QColor("#EF4444"), 1.6, Qt.PenStyle.SolidLine)
                pen.setCosmetic(True)
                self._rubber_item = self._scene.addRect(
                    QRectF(scene_pos, scene_pos), pen, QBrush(QColor(239, 68, 68, 64))
                )
                self._rubber_item.setZValue(20)
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._drag_origin is not None and self._rubber_item is not None:
            current = self.mapToScene(event.position().toPoint())
            self._rubber_item.setRect(QRectF(self._drag_origin, current).normalized())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self._drag_origin is not None and self._rubber_item is not None:
            rect = self._rubber_item.rect().intersected(self._page_rect)
            self._scene.removeItem(self._rubber_item)
            self._rubber_item = None
            self._drag_origin = None
            if rect.width() >= 3 and rect.height() >= 3:
                self.redaction_added.emit(rect)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.escape_pressed.emit()
            event.accept()
            return
        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            selected = [it for it in self._scene.selectedItems() if isinstance(it, RedactionBoxItem)]
            if selected:
                self.redaction_removed.emit(selected[0].box_index)
                event.accept()
                return
        super().keyPressEvent(event)
