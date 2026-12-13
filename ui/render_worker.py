"""Background thumbnail rendering pool with bounded LRU pixmap cache."""

from __future__ import annotations

from collections import OrderedDict

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal
from PySide6.QtGui import QImage, QPixmap

from engine.pdf_engine import PDFEngine


class ThumbnailCache:
    """Bounded LRU cache mapping (generation, page_id) -> QPixmap."""

    def __init__(self, max_entries: int = 150) -> None:
        self._max_entries = max(1, max_entries)
        self._store: OrderedDict[tuple[int, int], QPixmap] = OrderedDict()

    def get(self, generation: int, page_id: int) -> QPixmap | None:
        key = (generation, page_id)
        pix = self._store.get(key)
        if pix is not None:
            self._store.move_to_end(key)
        return pix

    def put(self, generation: int, page_id: int, pixmap: QPixmap) -> None:
        key = (generation, page_id)
        self._store[key] = pixmap
        self._store.move_to_end(key)
        while len(self._store) > self._max_entries:
            self._store.popitem(last=False)

    def clear(self) -> None:
        self._store.clear()


class ThumbnailWorkerSignals(QObject):
    """Signals emitted by ThumbnailWorker; passes QImage safely across threads."""

    finished = Signal(int, int, QImage, float)  # (generation, page_id, image, dpr)


class ThumbnailWorker(QRunnable):
    """QRunnable that renders a single page thumbnail in a worker thread."""

    def __init__(
        self,
        engine: PDFEngine,
        generation: int,
        page_id: int,
        width_px: int,
        dpr: float,
        signals: ThumbnailWorkerSignals,
    ) -> None:
        super().__init__()
        self._engine = engine
        self._generation = generation
        self._page_id = page_id
        self._width_px = width_px
        self._dpr = dpr
        self._signals = signals

    def run(self) -> None:
        try:
            result = self._engine.render_thumbnail_by_id(
                self._generation, self._page_id, target_width=self._width_px
            )
            if result is None:
                self._signals.finished.emit(self._generation, self._page_id, QImage(), self._dpr)
                return
            rgb, w, h, stride = result
            img = QImage(rgb, w, h, stride, QImage.Format.Format_RGB888).copy()
            self._signals.finished.emit(self._generation, self._page_id, img, self._dpr)
        except Exception:
            self._signals.finished.emit(self._generation, self._page_id, QImage(), self._dpr)


class ThumbnailRenderManager(QObject):
    """Coordinates lazy background thumbnail rendering and main-thread QPixmap conversion."""

    thumbnail_ready = Signal(int, int, QPixmap)  # (generation, page_id, pixmap)

    def __init__(self, engine: PDFEngine, max_cache: int = 150, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._engine = engine
        self._cache = ThumbnailCache(max_entries=max_cache)
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(2)
        self._in_flight: set[tuple[int, int]] = set()
        self._signals = ThumbnailWorkerSignals()
        self._signals.finished.connect(self._on_worker_finished)

    def get_cached(self, generation: int, page_id: int) -> QPixmap | None:
        return self._cache.get(generation, page_id)

    def request_thumbnail(
        self, generation: int, page_id: int, width_px: int, dpr: float = 1.0
    ) -> None:
        key = (generation, page_id)
        if self._cache.get(generation, page_id) is not None or key in self._in_flight:
            return
        self._in_flight.add(key)
        worker = ThumbnailWorker(
            self._engine, generation, page_id, width_px, dpr, self._signals
        )
        self._pool.start(worker)

    def clear(self) -> None:
        self._pool.clear()
        self._in_flight.clear()
        self._cache.clear()

    def shutdown(self) -> None:
        self._pool.clear()
        self._pool.waitForDone(2000)

    def _on_worker_finished(
        self, generation: int, page_id: int, image: QImage, dpr: float
    ) -> None:
        self._in_flight.discard((generation, page_id))
        if image.isNull():
            return
        pixmap = QPixmap.fromImage(image)
        pixmap.setDevicePixelRatio(dpr)
        self._cache.put(generation, page_id, pixmap)
        self.thumbnail_ready.emit(generation, page_id, pixmap)
