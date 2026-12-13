"""
pdf_engine.py — Offline PDF manipulation & true permanent redaction engine.
Pure Python + PyMuPDF (fitz). Zero GUI imports for clean unit testing.
"""

from __future__ import annotations

import os
import tempfile
import threading
from pathlib import Path

import pymupdf as fitz  # Requires pymupdf >= 1.24.0

from engine.range_parser import group_contiguous, parse_page_ranges

# Standard page sizes in PDF points (1 inch = 72 pt)
PAGE_PRESETS_PT: dict[str, tuple[float, float]] = {
    "US Letter (8.5 × 11 in)": (612.0, 792.0),
    "A4 (210 × 297 mm)": (595.28, 841.89),
    "US Legal (8.5 × 14 in)": (612.0, 1008.0),
}

_FRIENDLY_SIZES_PT: list[tuple[str, float, float]] = [
    ("Letter", 612.0, 792.0),
    ("A4", 595.28, 841.89),
    ("Legal", 612.0, 1008.0),
]

MAX_UNDO_STEPS = 15
MAX_UNDO_PDF_BYTES = 40 * 1024 * 1024


class PDFEngine:
    """Thread-safe, non-destructive in-memory PDF session manager with true redaction."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.doc: fitz.Document | None = None
        self.source_path: Path | None = None
        self.generation: int = 0
        self._next_page_id: int = 1
        self._page_ids: list[int] = []
        # Staged redactions keyed by stable page_id (survives reorder/delete/insert)
        self._staged_redactions: dict[int, list[fitz.Rect]] = {}
        self._undo_stack: list[dict] = []
        self._redo_stack: list[dict] = []
        self._doc_size_estimate: int = 0
        self.is_modified: bool = False

    # ------------------------------------------------------------------
    # Document lifecycle
    # ------------------------------------------------------------------
    def open(self, path: str | Path) -> None:
        """Load PDF into memory so Windows never holds a file lock on the source."""
        src = Path(path)
        raw_bytes = src.read_bytes()
        with self._lock:
            self._load_bytes_locked(raw_bytes, source_path=src)

    def open_bytes(self, data: bytes, source_name: str = "memory.pdf") -> None:
        """Load PDF directly from bytes (useful for testing or in-memory workflows)."""
        with self._lock:
            self._load_bytes_locked(data, source_path=Path(source_name))

    def _load_bytes_locked(self, raw_bytes: bytes, source_path: Path | None) -> None:
        doc = fitz.open(stream=raw_bytes, filetype="pdf")
        if doc.needs_pass:
            doc.close()
            raise PermissionError("Password-protected PDFs are not supported in v1.")
        self._close_locked()
        self.doc = doc
        self.source_path = source_path
        self._doc_size_estimate = len(raw_bytes)
        self._next_page_id = 1
        self._page_ids = [self._alloc_page_id() for _ in range(len(doc))]
        self._staged_redactions.clear()
        self._undo_stack.clear()
        self._redo_stack.clear()
        self.is_modified = False
        self.generation += 1

    def close(self) -> None:
        with self._lock:
            self._close_locked()

    def _close_locked(self) -> None:
        if self.doc is not None:
            self.doc.close()
            self.doc = None
        self.source_path = None
        self._doc_size_estimate = 0
        self._page_ids.clear()
        self._staged_redactions.clear()
        self._undo_stack.clear()
        self._redo_stack.clear()
        self.is_modified = False
        self.generation += 1

    def _alloc_page_id(self) -> int:
        pid = self._next_page_id
        self._next_page_id += 1
        return pid

    def _require_doc(self) -> fitz.Document:
        if self.doc is None:
            raise RuntimeError("No PDF document is currently open.")
        return self.doc

    @property
    def page_count(self) -> int:
        with self._lock:
            return len(self.doc) if self.doc is not None else 0

    def page_id_at(self, index: int) -> int:
        with self._lock:
            return self._page_ids[index]

    def page_ids(self) -> list[int]:
        with self._lock:
            return list(self._page_ids)

    def page_size_pt(self, index: int) -> tuple[float, float]:
        with self._lock:
            rect = self._require_doc()[index].rect
            return (rect.width, rect.height)

    def page_size_label(self, index: int) -> str:
        """Return a human-friendly page size label (e.g. 'Letter', 'A4 (L)', or inches)."""
        w, h = self.page_size_pt(index)
        for label, pw, ph in _FRIENDLY_SIZES_PT:
            if abs(w - pw) <= 3.0 and abs(h - ph) <= 3.0:
                return label
            if abs(w - ph) <= 3.0 and abs(h - pw) <= 3.0:
                return f"{label} (L)"
        return f"{w / 72.0:.1f}×{h / 72.0:.1f} in"

    # ------------------------------------------------------------------
    # Undo / Redo history
    # ------------------------------------------------------------------
    @property
    def can_undo(self) -> bool:
        with self._lock:
            return len(self._undo_stack) > 0

    @property
    def can_redo(self) -> bool:
        with self._lock:
            return len(self._redo_stack) > 0

    def _capture_snapshot_locked(self, include_doc: bool) -> dict:
        doc_bytes: bytes | None = None
        if include_doc and self.doc is not None and self._doc_size_estimate <= MAX_UNDO_PDF_BYTES:
            raw = self.doc.tobytes(garbage=0, deflate=False)
            self._doc_size_estimate = len(raw)
            if len(raw) <= MAX_UNDO_PDF_BYTES:
                doc_bytes = raw
        return {
            "doc_bytes": doc_bytes,
            "page_ids": list(self._page_ids),
            "next_page_id": self._next_page_id,
            "is_modified": self.is_modified,
            "staged_redactions": {
                pid: [(r.x0, r.y0, r.x1, r.y1) for r in rects]
                for pid, rects in self._staged_redactions.items()
            },
        }

    def _push_undo_locked(self, include_doc: bool) -> None:
        snap = self._capture_snapshot_locked(include_doc=include_doc)
        if include_doc and snap["doc_bytes"] is None:
            # Document exceeds undo RAM cap; drop history rather than storing partial state.
            self._undo_stack.clear()
            self._redo_stack.clear()
            return
        self._undo_stack.append(snap)
        if len(self._undo_stack) > MAX_UNDO_STEPS:
            del self._undo_stack[:-MAX_UNDO_STEPS]
        self._redo_stack.clear()

    def _restore_snapshot_locked(self, snap: dict) -> None:
        doc_bytes = snap["doc_bytes"]
        if doc_bytes is not None:
            restored = fitz.open(stream=doc_bytes, filetype="pdf")
            if self.doc is not None:
                self.doc.close()
            self.doc = restored
            self._doc_size_estimate = len(doc_bytes)
            self.generation += 1
        self._page_ids = list(snap["page_ids"])
        self._next_page_id = snap["next_page_id"]
        self.is_modified = snap["is_modified"]
        self._staged_redactions = {
            pid: [fitz.Rect(x0, y0, x1, y1) for (x0, y0, x1, y1) in rects]
            for pid, rects in snap["staged_redactions"].items()
        }

    def undo(self) -> bool:
        with self._lock:
            if not self._undo_stack:
                return False
            target = self._undo_stack.pop()
            self._redo_stack.append(
                self._capture_snapshot_locked(include_doc=target["doc_bytes"] is not None)
            )
            self._restore_snapshot_locked(target)
            return True

    def redo(self) -> bool:
        with self._lock:
            if not self._redo_stack:
                return False
            target = self._redo_stack.pop()
            self._undo_stack.append(
                self._capture_snapshot_locked(include_doc=target["doc_bytes"] is not None)
            )
            self._restore_snapshot_locked(target)
            return True

    # ------------------------------------------------------------------
    # Rendering (returns raw RGB bytes for UI-agnostic display)
    # ------------------------------------------------------------------
    def render_page_rgb(self, index: int, scale: float = 1.0) -> tuple[bytes, int, int, int]:
        """Render page at `scale` (zoom * dpr). Returns (rgb_bytes, width, height, stride)."""
        with self._lock:
            page = self._require_doc()[index]
            pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
            return bytes(pix.samples), pix.width, pix.height, pix.stride

    def render_thumbnail_rgb(self, index: int, target_width: int = 140) -> tuple[bytes, int, int, int]:
        with self._lock:
            page = self._require_doc()[index]
            scale = target_width / max(page.rect.width, 1.0)
            pix = page.get_pixmap(matrix=fitz.Matrix(min(scale, 2.0), min(scale, 2.0)), alpha=False)
            return bytes(pix.samples), pix.width, pix.height, pix.stride

    def render_thumbnail_by_id(
        self, expected_generation: int, page_id: int, target_width: int = 140
    ) -> tuple[bytes, int, int, int] | None:
        """
        Thread-safe thumbnail render by stable `page_id` and `expected_generation`.
        Returns None immediately if the document generation changed or page_id no longer exists.
        """
        with self._lock:
            if self.doc is None or self.generation != expected_generation:
                return None
            try:
                index = self._page_ids.index(page_id)
            except ValueError:
                return None
            page = self.doc[index]
            scale = target_width / max(page.rect.width, 1.0)
            pix = page.get_pixmap(matrix=fitz.Matrix(min(scale, 2.0), min(scale, 2.0)), alpha=False)
            return bytes(pix.samples), pix.width, pix.height, pix.stride

    # ------------------------------------------------------------------
    # Page management (Insert, Delete, Reorder, Extract, Split)
    # ------------------------------------------------------------------
    def insert_external_pdf(self, path: str | Path, insert_at: int = -1) -> int:
        """Insert all pages from an external PDF at `insert_at` (-1 appends to end)."""
        src = fitz.open(str(path))
        try:
            if src.needs_pass:
                raise PermissionError("Cannot insert a password-protected PDF.")
            count = len(src)
            if count == 0:
                return 0
            with self._lock:
                doc = self._require_doc()
                pos = len(doc) if insert_at < 0 or insert_at > len(doc) else insert_at
                self._push_undo_locked(include_doc=True)
                doc.insert_pdf(src, start_at=pos, links=True, annots=True)
                new_ids = [self._alloc_page_id() for _ in range(count)]
                self._page_ids[pos:pos] = new_ids
                self._doc_size_estimate += Path(path).stat().st_size
                self.is_modified = True
                self.generation += 1
                return count
        finally:
            src.close()

    def delete_pages(self, indices: list[int]) -> None:
        with self._lock:
            doc = self._require_doc()
            unique = sorted(set(indices))
            if not unique:
                return
            if unique[0] < 0 or unique[-1] >= len(doc):
                raise IndexError("Page index out of range.")
            if len(unique) >= len(doc):
                raise ValueError("Cannot delete all pages; a PDF must contain at least 1 page.")

            self._push_undo_locked(include_doc=True)
            doc.delete_pages(unique)
            self._prune_invalid_toc_locked()
            for idx in reversed(unique):
                pid = self._page_ids.pop(idx)
                self._staged_redactions.pop(pid, None)
            self.is_modified = True
            self.generation += 1

    def reorder_by_page_ids(self, new_page_ids: list[int]) -> None:
        """Reorder document pages to match `new_page_ids` (used by drag-and-drop)."""
        with self._lock:
            doc = self._require_doc()
            if len(new_page_ids) != len(self._page_ids) or set(new_page_ids) != set(self._page_ids):
                raise ValueError("Reordered page IDs must be an exact permutation of current pages.")
            id_to_old_idx = {pid: i for i, pid in enumerate(self._page_ids)}
            new_order = [id_to_old_idx[pid] for pid in new_page_ids]
            if new_order == list(range(len(doc))):
                return

            self._push_undo_locked(include_doc=True)
            doc.select(new_order)
            self._prune_invalid_toc_locked()
            self._page_ids = list(new_page_ids)
            self.is_modified = True
            self.generation += 1

    def _prune_invalid_toc_locked(self) -> None:
        """Drop TOC entries targeting deleted pages (page < 1) and clamp hierarchy levels."""
        doc = self._require_doc()
        toc = doc.get_toc(simple=False)
        if not toc:
            return
        updated = []
        last_level = 0
        changed = False
        for entry in toc:
            lvl, page_num = entry[0], entry[2]
            if page_num >= 1:
                clamped_lvl = min(lvl, last_level + 1) if updated else 1
                if clamped_lvl != lvl:
                    changed = True
                new_entry = list(entry)
                new_entry[0] = clamped_lvl
                updated.append(new_entry)
                last_level = clamped_lvl
            else:
                changed = True
        if changed:
            doc.set_toc(updated)

    def extract_pages(self, indices: list[int], out_path: str | Path) -> None:
        """Export selected 0-based page indices into a standalone compacted PDF."""
        if not indices:
            raise ValueError("No pages selected for extraction.")
        with self._lock:
            doc = self._require_doc()
            for idx in indices:
                if idx < 0 or idx >= len(doc):
                    raise IndexError(f"Page index {idx} out of range.")
            out = fitz.open()
            try:
                for start, end in group_contiguous(indices):
                    out.insert_pdf(doc, from_page=start, to_page=end, links=True, annots=True)
                self._atomic_save(out, Path(out_path), scrub=False)
            finally:
                out.close()

    def split_individual(self, out_dir: str | Path, prefix: str = "page") -> list[Path]:
        """Split every page into its own single-page PDF."""
        with self._lock:
            count = self.page_count
            if count == 0:
                raise RuntimeError("No PDF document is currently open.")
            out_path = Path(out_dir)
            out_path.mkdir(parents=True, exist_ok=True)
            digits = max(3, len(str(count)))
            written: list[Path] = []
            for i in range(count):
                target = out_path / f"{prefix}_{i + 1:0{digits}d}.pdf"
                self.extract_pages([i], target)
                written.append(target)
            return written

    def split_by_ranges(
        self, range_spec: str, out_dir: str | Path, prefix: str = "part"
    ) -> list[Path]:
        """Split PDF into multiple files according to semicolon-separated ranges."""
        with self._lock:
            doc = self._require_doc()
            groups = parse_page_ranges(range_spec, len(doc))
            out_path = Path(out_dir)
            out_path.mkdir(parents=True, exist_ok=True)
            written: list[Path] = []
            for part_num, indices in enumerate(groups, start=1):
                target = out_path / f"{prefix}_{part_num:02d}.pdf"
                self.extract_pages(indices, target)
                written.append(target)
            return written

    # ------------------------------------------------------------------
    # Page geometry (Rotation & Resizing)
    # ------------------------------------------------------------------
    def rotate_pages(self, indices: list[int], delta_degrees: int) -> None:
        """Lossless incremental page rotation (90, -90, 180, 270)."""
        with self._lock:
            doc = self._require_doc()
            for idx in indices:
                pid = self._page_ids[idx]
                if self._staged_redactions.get(pid):
                    raise RuntimeError(
                        f"Page {idx + 1} has staged redactions. Apply or clear them before rotating."
                    )
            if indices:
                self._push_undo_locked(include_doc=True)
            for idx in indices:
                page = doc[idx]
                page.set_rotation((page.rotation + delta_degrees) % 360)
            if indices:
                self.is_modified = True
                self.generation += 1

    def resize_pages(
        self,
        indices: list[int],
        target_w: float,
        target_h: float,
        auto_orient: bool = True,
    ) -> None:
        """
        Scale and center selected pages onto target dimensions (in PDF points).
        Rebuilds via a fresh Document because show_pdf_page requires src != dst.
        """
        with self._lock:
            doc = self._require_doc()
            target_set = set(indices)
            if not target_set:
                return
            for idx in target_set:
                if self._staged_redactions.get(self._page_ids[idx]):
                    raise RuntimeError(
                        f"Page {idx + 1} has staged redactions. Apply or clear them before resizing."
                    )

            self._push_undo_locked(include_doc=True)
            rebuilt = fitz.open()
            toc = doc.get_toc(simple=False)
            meta = doc.metadata or {}

            try:
                for idx in range(len(doc)):
                    if idx not in target_set:
                        rebuilt.insert_pdf(doc, from_page=idx, to_page=idx, links=True, annots=True)
                    else:
                        src_rect = doc[idx].rect
                        w, h = target_w, target_h
                        if auto_orient and (src_rect.width > src_rect.height) != (w > h):
                            w, h = h, w
                        new_page = rebuilt.new_page(width=w, height=h)
                        # Scales proportionally & centers content; bakes any /Rotate flag cleanly.
                        new_page.show_pdf_page(
                            new_page.rect,
                            doc,
                            idx,
                            keep_proportion=True,
                            overlay=True,
                        )

                if meta:
                    rebuilt.set_metadata(meta)
                if toc:
                    rebuilt.set_toc(toc)
            except Exception:
                rebuilt.close()
                raise

            doc.close()
            self.doc = rebuilt
            self.is_modified = True
            self.generation += 1

    # ------------------------------------------------------------------
    # True permanent redaction pipeline
    # ------------------------------------------------------------------
    def get_staged_redactions(self, page_index: int) -> list[fitz.Rect]:
        with self._lock:
            pid = self._page_ids[page_index]
            return list(self._staged_redactions.get(pid, []))

    def total_staged_redactions(self) -> int:
        with self._lock:
            return sum(len(v) for v in self._staged_redactions.values())

    def add_staged_redaction(self, page_index: int, rect: fitz.Rect) -> None:
        with self._lock:
            page_rect = self._require_doc()[page_index].rect
            clamped = rect.normalize() & page_rect  # Clamp strictly inside page bounds
            if clamped.is_empty or clamped.width < 2 or clamped.height < 2:
                return
            self._push_undo_locked(include_doc=False)
            pid = self._page_ids[page_index]
            self._staged_redactions.setdefault(pid, []).append(clamped)

    def update_staged_redaction(self, page_index: int, box_index: int, rect: fitz.Rect) -> bool:
        """Update coordinates of an existing staged redaction box (for move/resize)."""
        with self._lock:
            if not (0 <= page_index < len(self._page_ids)):
                return False
            page_rect = self._require_doc()[page_index].rect
            clamped = rect.normalize() & page_rect
            if clamped.is_empty or clamped.width < 3 or clamped.height < 3:
                return False
            pid = self._page_ids[page_index]
            boxes = self._staged_redactions.get(pid, [])
            if not (0 <= box_index < len(boxes)):
                return False
            if boxes[box_index] == clamped:
                return False
            self._push_undo_locked(include_doc=False)
            boxes[box_index] = clamped
            return True

    def remove_staged_redaction(self, page_index: int, box_index: int) -> None:
        with self._lock:
            pid = self._page_ids[page_index]
            boxes = self._staged_redactions.get(pid, [])
            if 0 <= box_index < len(boxes):
                self._push_undo_locked(include_doc=False)
                boxes.pop(box_index)
                if not boxes:
                    self._staged_redactions.pop(pid, None)

    def clear_staged_redactions(self, page_index: int | None = None) -> None:
        with self._lock:
            if page_index is None:
                if not self._staged_redactions:
                    return
                self._push_undo_locked(include_doc=False)
                self._staged_redactions.clear()
            else:
                pid = self._page_ids[page_index]
                if pid in self._staged_redactions:
                    self._push_undo_locked(include_doc=False)
                    self._staged_redactions.pop(pid, None)

    def apply_all_redactions(self, scrub_metadata: bool = True) -> dict[str, int]:
        """
        Permanently strip underlying text glyphs, vector art, and image pixels
        for every staged redaction box across the document, then verify removal.
        """
        with self._lock:
            doc = self._require_doc()
            burned_boxes = 0
            pages_touched = 0
            residual_text_warnings = 0

            for idx, pid in enumerate(self._page_ids):
                rects = self._staged_redactions.get(pid)
                if not rects:
                    continue
                page = doc[idx]
                for r in rects:
                    page.add_redact_annot(r, fill=(0, 0, 0))
                page.apply_redactions(
                    images=fitz.PDF_REDACT_IMAGE_PIXELS,
                    graphics=fitz.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED,
                    text=fitz.PDF_REDACT_TEXT_REMOVE,
                )
                # Post-burn verification: ensure zero selectable characters remain inside boxes
                for r in rects:
                    if page.get_text("text", clip=r).strip():
                        residual_text_warnings += 1
                burned_boxes += len(rects)
                pages_touched += 1

            self._staged_redactions.clear()

            if burned_boxes > 0:
                if scrub_metadata:
                    doc.scrub(
                        metadata=True,
                        xml_metadata=True,
                        thumbnails=True,
                        hidden_text=True,
                        clean_pages=True,
                    )
                self._undo_stack.clear()
                self._redo_stack.clear()
                self.is_modified = True
                self.generation += 1

            return {
                "pages": pages_touched,
                "boxes": burned_boxes,
                "residual_warnings": residual_text_warnings,
            }

    # ------------------------------------------------------------------
    # Save / Export
    # ------------------------------------------------------------------
    def save_as(self, out_path: str | Path, scrub_metadata: bool = False) -> None:
        with self._lock:
            doc = self._require_doc()
            target = Path(out_path)
            self._atomic_save(doc, target, scrub=scrub_metadata)
            self.source_path = target
            self.is_modified = False

    @staticmethod
    def _atomic_save(doc: fitz.Document, target: Path, scrub: bool = False) -> None:
        """Full non-incremental compacted write via temp file + atomic os.replace."""
        if scrub:
            doc.scrub(
                metadata=True,
                xml_metadata=True,
                thumbnails=True,
                hidden_text=True,
                clean_pages=True,
            )
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(
            prefix=".pdfsave_", suffix=".pdf", dir=str(target.parent)
        )
        os.close(fd)
        tmp_path = Path(tmp_name)
        try:
            # garbage=4 purges unreferenced objects & dead streams; incremental=False is mandatory
            doc.save(str(tmp_path), garbage=4, deflate=True, clean=True, incremental=False)
            os.replace(str(tmp_path), str(target))
        except Exception:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
            raise
