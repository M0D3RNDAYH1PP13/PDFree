# Security & Redaction Policy

## How PDFree Handles Redaction
PDFree performs **true content-stream redaction**, not visual masking:

1. **Content Destruction:** Calling **Apply** invokes PyMuPDF's `page.apply_redactions()` with:
   - `PDF_REDACT_TEXT_REMOVE` — permanently removes underlying text glyphs and character streams intersecting redaction boxes.
   - `PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED` — removes intersecting vector paths and strokes (such as outlined text or vector signatures).
   - `PDF_REDACT_IMAGE_PIXELS` — overwrites intersecting pixels inside embedded raster images with solid black while leaving untouched areas intact.
2. **Post-Burn Check:** PDFree immediately queries `page.get_text("text", clip=rect)` inside every burned region and warns if any residual text is detected.
3. **Metadata & Thumbnail Scrubbing:** Applying redactions runs `doc.scrub(metadata=True, xml_metadata=True, thumbnails=True, hidden_text=True, clean_pages=True)` to remove `/Info` tags, XMP XML metadata packets, stale embedded page thumbnails, and hidden text layers.
4. **Full Non-Incremental Rewrite:** Exports use `garbage=4, deflate=True, clean=True, incremental=False` via an atomic temp-file swap so deleted objects and historical xref revisions are purged.

## Best-Practice Verification for Highly Sensitive Documents
While PDFree permanently strips underlying objects and verifies zero extractable text inside burned regions, we strongly recommend verifying mission-critical redactions before external release:
- Open the **saved** output PDF in an independent PDF viewer and try selecting/copying or searching (`Ctrl+F`) for the redacted terms.
- Be mindful of content *outside* your drawn redaction boxes (headers, footers, margin notes, or embedded images with text near box boundaries).

## Reporting a Vulnerability or Redaction Leak
If you discover a document where redacted text, vector data, image pixels, or metadata can still be recovered after **Apply** + **Save As**:
- **Please do not post confidential sample PDFs in a public GitHub Issue.**
- Open a private security advisory via the repository's **Security** tab on GitHub (or open an issue describing the PDF structure using a sanitized/synthetic reproduction file).
