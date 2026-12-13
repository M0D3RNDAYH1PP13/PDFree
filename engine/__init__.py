"""Pure PDF engine package (zero GUI dependencies)."""

from engine.pdf_engine import PAGE_PRESETS_PT, PDFEngine
from engine.range_parser import group_contiguous, parse_page_ranges

__all__ = [
    "PAGE_PRESETS_PT",
    "PDFEngine",
    "group_contiguous",
    "parse_page_ranges",
]
