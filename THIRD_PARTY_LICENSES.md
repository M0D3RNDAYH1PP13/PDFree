# Third-Party Licenses & Attributions

PDFree relies on the following open-source libraries:

## PyMuPDF (`pymupdf`)
- **License:** GNU Affero General Public License v3.0 (AGPL-3.0) / Artifex Commercial License
- **Website:** https://pymupdf.readthedocs.io/
- **Role in PDFree:** PDF parsing, page rendering, page manipulation, geometry transformations, content-stream redaction (`apply_redactions()`), and metadata scrubbing.

## PySide6 (`PySide6-Essentials`)
- **License:** GNU Lesser General Public License v3.0 (LGPL-3.0)
- **Website:** https://doc.qt.io/qtforpython-6/
- **Role in PDFree:** Cross-platform desktop UI framework, HiDPI canvas, SVG icon rendering, and theming.

## Build & Test Tooling (Development Only)
- **pytest:** MIT License
- **PyInstaller:** GPL-2.0 with Bootloader Exception (allows bundling non-GPL/AGPL-compatible executables under their respective licenses)
