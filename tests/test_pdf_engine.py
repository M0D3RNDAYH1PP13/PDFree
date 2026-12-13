"""Automated tests for pure PDF engine operations and true redaction security."""

from __future__ import annotations

from pathlib import Path

import pymupdf as fitz
import pytest

from engine.pdf_engine import PAGE_PRESETS_PT, PDFEngine
from engine.range_parser import parse_page_ranges


def _make_sample_pdf(path: Path, labels: list[str], with_toc: bool = False) -> Path:
    doc = fitz.open()
    toc = []
    for idx, label in enumerate(labels, start=1):
        page = doc.new_page(width=612, height=792)
        page.insert_text((72, 100), label, fontsize=16)
        if with_toc:
            toc.append([1, f"Section {label}", idx])
    if with_toc:
        doc.set_toc(toc)
    doc.save(str(path))
    doc.close()
    return path


def test_open_releases_windows_file_lock(tmp_path: Path) -> None:
    src = _make_sample_pdf(tmp_path / "locked_check.pdf", ["Page1", "Page2"])
    engine = PDFEngine()
    engine.open(src)
    assert engine.page_count == 2
    # Deleting the original file while open must succeed on Windows
    src.unlink()
    assert not src.exists()
    engine.close()


def test_page_insert_delete_reorder_and_toc(tmp_path: Path) -> None:
    main_pdf = _make_sample_pdf(tmp_path / "main.pdf", ["A", "B", "C"], with_toc=True)
    extra_pdf = _make_sample_pdf(tmp_path / "extra.pdf", ["X", "Y"])

    engine = PDFEngine()
    engine.open(main_pdf)

    # Insert extra pages after page 1 ("A")
    inserted = engine.insert_external_pdf(extra_pdf, insert_at=1)
    assert inserted == 2
    assert engine.page_count == 5  # Order: A, X, Y, B, C

    # Stage a redaction on "C" (currently index 4)
    pid_c = engine.page_id_at(4)
    engine.add_staged_redaction(4, fitz.Rect(50, 50, 150, 120))
    assert len(engine.get_staged_redactions(4)) == 1

    # Delete "X" (index 1) and check "C" shifts to index 3 while keeping its staged redaction
    engine.delete_pages([1])
    assert engine.page_count == 4  # Order: A, Y, B, C
    assert engine.page_id_at(3) == pid_c
    assert len(engine.get_staged_redactions(3)) == 1

    # Reorder so "C" moves to index 0: [C, A, Y, B]
    current_ids = engine.page_ids()
    reordered_ids = [current_ids[3], current_ids[0], current_ids[1], current_ids[2]]
    engine.reorder_by_page_ids(reordered_ids)

    assert engine.page_id_at(0) == pid_c
    assert len(engine.get_staged_redactions(0)) == 1
    assert "C" in engine.doc[0].get_text("text")
    assert "A" in engine.doc[1].get_text("text")

    # Verify TOC bookmarks remapped to new 1-based page numbers
    toc = engine.doc.get_toc()
    toc_map = {title: page_num for _lvl, title, page_num in toc}
    assert toc_map["Section C"] == 1
    assert toc_map["Section A"] == 2
    assert toc_map["Section B"] == 4
    engine.close()


def test_delete_all_pages_raises(tmp_path: Path) -> None:
    pdf = _make_sample_pdf(tmp_path / "single.pdf", ["Only"])
    engine = PDFEngine()
    engine.open(pdf)
    with pytest.raises(ValueError, match="at least 1 page"):
        engine.delete_pages([0])
    engine.close()


def test_extract_and_split_modes(tmp_path: Path) -> None:
    pdf = _make_sample_pdf(tmp_path / "multi.pdf", ["P1", "P2", "P3", "P4", "P5"])
    engine = PDFEngine()
    engine.open(pdf)

    extracted = tmp_path / "extracted.pdf"
    engine.extract_pages([0, 2, 3], extracted)
    with fitz.open(str(extracted)) as doc:
        assert len(doc) == 3
        assert "P1" in doc[0].get_text("text")
        assert "P3" in doc[1].get_text("text")
        assert "P4" in doc[2].get_text("text")

    indiv_dir = tmp_path / "indiv"
    indiv_files = engine.split_individual(indiv_dir, prefix="doc")
    assert len(indiv_files) == 5
    assert all(f.exists() for f in indiv_files)

    range_dir = tmp_path / "ranges"
    range_files = engine.split_by_ranges("1-2; 3, 5", range_dir, prefix="chunk")
    assert len(range_files) == 2
    with fitz.open(str(range_files[0])) as d0, fitz.open(str(range_files[1])) as d1:
        assert len(d0) == 2
        assert len(d1) == 2
        assert "P3" in d1[0].get_text("text")
        assert "P5" in d1[1].get_text("text")
    engine.close()


def test_rotate_pages_and_redaction_guard(tmp_path: Path) -> None:
    pdf = _make_sample_pdf(tmp_path / "rot.pdf", ["One", "Two"])
    engine = PDFEngine()
    engine.open(pdf)

    engine.rotate_pages([0], 90)
    assert engine.doc[0].rotation == 90
    engine.rotate_pages([0], 180)
    assert engine.doc[0].rotation == 270
    engine.rotate_pages([0], -90)
    assert engine.doc[0].rotation == 180

    # Guard: cannot rotate a page with staged redactions
    engine.add_staged_redaction(1, fitz.Rect(20, 20, 100, 60))
    with pytest.raises(RuntimeError, match="staged redactions"):
        engine.rotate_pages([1], 90)
    engine.close()


def test_resize_pages_standardize_and_auto_orient(tmp_path: Path) -> None:
    src = tmp_path / "mixed.pdf"
    doc = fitz.open()
    p0 = doc.new_page(width=400, height=600)  # Portrait
    p0.insert_text((40, 60), "Portrait")
    p1 = doc.new_page(width=800, height=500)  # Landscape
    p1.insert_text((40, 60), "Landscape")
    doc.save(str(src))
    doc.close()

    a4_w, a4_h = PAGE_PRESETS_PT["A4 (210 × 297 mm)"]
    engine = PDFEngine()
    engine.open(src)
    engine.resize_pages([0, 1], target_w=a4_w, target_h=a4_h, auto_orient=True)

    w0, h0 = engine.page_size_pt(0)
    w1, h1 = engine.page_size_pt(1)
    assert pytest.approx((w0, h0), abs=0.5) == (a4_w, a4_h)
    assert pytest.approx((w1, h1), abs=0.5) == (a4_h, a4_w)
    engine.close()


def test_true_permanent_redaction_destroys_text_pixels_and_metadata(tmp_path: Path) -> None:
    src = tmp_path / "sensitive.pdf"
    doc = fitz.open()
    page = doc.new_page(width=612, height=792)
    page.insert_text((72, 80), "PUBLIC-HEADER", fontsize=14)
    page.insert_text((72, 140), "SECRET-SSN-999-88-7777", fontsize=14)

    # Create a 100x100 solid-red RGB raster image and embed at (72, 200, 172, 300)
    red_pix = fitz.Pixmap(fitz.csRGB, 100, 100, b"\xff\x00\x00" * (100 * 100), False)
    page.insert_image(fitz.Rect(72, 200, 172, 300), pixmap=red_pix)

    doc.set_metadata({"author": "Jane Doe", "title": "Confidential"})
    doc.save(str(src))
    doc.close()

    engine = PDFEngine()
    engine.open(src)

    # Locate exact bbox of secret text
    secret_hits = engine.doc[0].search_for("SECRET-SSN-999-88-7777")
    assert len(secret_hits) == 1
    engine.add_staged_redaction(0, secret_hits[0] + (-4, -4, 4, 4))

    # Redact left half of the embedded 100x100 red image
    engine.add_staged_redaction(0, fitz.Rect(72, 200, 122, 300))

    report = engine.apply_all_redactions(scrub_metadata=True)
    assert report == {"pages": 1, "boxes": 2, "residual_warnings": 0}

    out_pdf = tmp_path / "redacted_out.pdf"
    engine.save_as(out_pdf, scrub_metadata=True)
    engine.close()

    # Re-open saved PDF and verify permanent destruction
    raw_bytes = out_pdf.read_bytes()
    assert b"SECRET-SSN" not in raw_bytes

    with fitz.open(str(out_pdf)) as out_doc:
        out_page = out_doc[0]
        extracted_text = out_page.get_text("text")
        assert "SECRET-SSN" not in extracted_text
        assert "PUBLIC-HEADER" in extracted_text

        # Inspect every decompressed stream in the PDF
        for xref in range(1, out_doc.xref_length()):
            if out_doc.xref_is_stream(xref):
                stream_bytes = out_doc.xref_stream(xref) or b""
                assert b"SECRET-SSN" not in stream_bytes

        # Render the image region at 1:1 scale and inspect pixel colors
        rendered = out_page.get_pixmap(matrix=fitz.Matrix(1, 1), alpha=False)
        left_px = rendered.pixel(95, 250)   # Inside redacted left half -> black
        right_px = rendered.pixel(145, 250)  # Unredacted right half -> red
        assert left_px == (0, 0, 0)
        assert right_px[0] > 230 and right_px[1] < 25 and right_px[2] < 25

        # Metadata must be scrubbed
        meta = out_doc.metadata or {}
        assert not meta.get("author")
        assert not meta.get("title")


def test_range_parser_edge_cases() -> None:
    assert parse_page_ranges(" 1-3 ; 4 , 6-8 ", 10) == [[0, 1, 2], [3, 5, 6, 7]]
    assert parse_page_ranges("5", 5) == [[4]]

    for bad in ("", "0", "6", "5-2", "1-", "abc", "1-abc"):
        with pytest.raises(ValueError):
            parse_page_ranges(bad, 5)


def test_page_size_labels(tmp_path: Path) -> None:
    src = tmp_path / "sizes.pdf"
    doc = fitz.open()
    doc.new_page(width=612, height=792)      # Letter
    doc.new_page(width=792, height=612)      # Letter (L)
    doc.new_page(width=595.28, height=841.89)  # A4
    doc.new_page(width=360, height=360)      # 5.0x5.0 in
    doc.save(str(src))
    doc.close()

    engine = PDFEngine()
    engine.open(src)
    assert engine.page_size_label(0) == "Letter"
    assert engine.page_size_label(1) == "Letter (L)"
    assert engine.page_size_label(2) == "A4"
    assert engine.page_size_label(3) == "5.0×5.0 in"
    engine.close()


def test_update_staged_redaction_and_undo_redo(tmp_path: Path) -> None:
    pdf = _make_sample_pdf(tmp_path / "undo.pdf", ["P1", "P2", "P3"])
    engine = PDFEngine()
    engine.open(pdf)
    assert not engine.can_undo
    assert not engine.can_redo

    # 1. Stage a redaction box and update/resize it
    engine.add_staged_redaction(0, fitz.Rect(20, 20, 100, 80))
    assert engine.can_undo
    assert engine.update_staged_redaction(0, 0, fitz.Rect(30, 40, 150, 110))
    assert engine.get_staged_redactions(0)[0] == fitz.Rect(30, 40, 150, 110)

    # Undo box resize -> reverts to original staged box
    assert engine.undo()
    assert engine.get_staged_redactions(0)[0] == fitz.Rect(20, 20, 100, 80)
    assert engine.can_redo

    # Redo box resize -> restores updated box
    assert engine.redo()
    assert engine.get_staged_redactions(0)[0] == fitz.Rect(30, 40, 150, 110)

    # 2. Structural undo/redo: rotate page 2 & delete page 3
    engine.rotate_pages([1], 90)
    assert engine.doc[1].rotation == 90
    engine.delete_pages([2])
    assert engine.page_count == 2

    # Undo delete -> page 3 returns
    assert engine.undo()
    assert engine.page_count == 3
    assert engine.doc[1].rotation == 90

    # Undo rotation -> rotation returns to 0
    assert engine.undo()
    assert engine.doc[1].rotation == 0

    # Applying redactions permanently clears undo/redo history
    engine.apply_all_redactions(scrub_metadata=True)
    assert not engine.can_undo
    assert not engine.can_redo
    engine.close()
