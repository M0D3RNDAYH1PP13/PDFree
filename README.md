# PDFree

[![CI](https://github.com/M0D3RNDAYH1PP13/PDFree/actions/workflows/ci.yml/badge.svg)](https://github.com/M0D3RNDAYH1PP13/PDFree/actions/workflows/ci.yml)
[![Release](https://github.com/M0D3RNDAYH1PP13/PDFree/actions/workflows/release.yml/badge.svg)](https://github.com/M0D3RNDAYH1PP13/PDFree/actions/workflows/release.yml)
[![License: AGPL-3.0](https://img.shields.io/badge/License-AGPL%20v3-blue.svg)](LICENSE)

**PDFree** is a lightweight, 100% offline Windows desktop PDF editor focused strictly on **page manipulation**, **page geometry**, and **true permanent redaction** — with zero cloud dependencies, zero telemetry, and no bloated general text-editing or OCR stack.

---

## Key Features

- **Page Management:**
  - Insert pages from external PDFs (`Add PDF`)
  - Drag-and-drop page reordering in the thumbnail sidebar (preserving bookmarks/TOC)
  - Multi-select (`Ctrl` / `Shift`) page deletion
  - Extract selected pages into a new PDF, or split by page ranges (`1-3; 4, 6-8`) or into individual single-page PDFs
- **True Permanent Redaction:**
  - Draw, move, and resize (8-handle) staged redaction boxes over sensitive text, vector art, or raster images
  - Clicking **Apply** permanently strips intersecting text glyphs, vector paths, and raster image pixels via PyMuPDF's `apply_redactions()`, scrubs metadata/XMP/thumbnails (`doc.scrub()`), and rewrites cleanly (`garbage=4, incremental=False`)
  - Post-burn check warns immediately if any selectable text remains inside redacted boxes
- **Page Geometry:**
  - Lossless `90° CW`, `90° CCW`, and `180°` rotation
  - Proportional page standardization/resizing (`US Letter`, `A4`, `US Legal`, or custom points) with automatic portrait/landscape orientation matching
- **Modern Offline Desktop UI:**
  - **Light & Dark Themes** (auto-detects Windows theme, toggle anytime in **Settings** (`Ctrl+,`) or **View → Switch Theme**)
  - **Undo / Redo** (`Ctrl+Z` / `Ctrl+Y`) across staged boxes and page operations
  - Drag-and-drop `.pdf` files directly onto the window
  - Non-destructive editing: your original PDF on disk is never locked or overwritten until explicit **Save As**

### Explicit Non-Goals
PDFree intentionally excludes general paragraph/font editing, OCR, interactive form filling, digital signatures, and cloud sync to stay fast, auditable, and lightweight.

---

## Download & Run (Windows 10 / 11)

1. Go to the [**Releases**](https://github.com/M0D3RNDAYH1PP13/PDFree/releases) page and download either:
   - `PDFree-windows-x64-portable.zip` *(recommended — unzip and run `PDFree.exe` for instant startup)*
   - `PDFree-windows-x64.exe` *(single portable executable)*
2. *(Optional)* Verify the download against `SHA256SUMS.txt`:
   ```powershell
   Get-FileHash .\PDFree-windows-x64.exe -Algorithm SHA256
   ```

> **Windows SmartScreen Notice:** Because PDFree is an independent open-source release without a paid Authenticode certificate, Windows Defender SmartScreen may show *"Windows protected your PC"* on first launch. You can verify the `SHA256SUMS.txt` hash, inspect the public GitHub Actions build logs, or run directly from source below.

---

## Run From Source (PowerShell)

```powershell
git clone https://github.com/M0D3RNDAYH1PP13/PDFree.git
cd PDFree
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
python app.py
```

### Run Automated Tests

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
.\.venv\Scripts\python.exe -m pytest -v
```

### Build Standalone Windows Executables Locally

```powershell
# Fast-launching portable folder (dist\PDFree\PDFree.exe)
.\.venv\Scripts\pyinstaller.exe --noconfirm --clean build.spec

# Or single-file portable .exe (dist\PDFree.exe)
.\.venv\Scripts\pyinstaller.exe --noconfirm --clean --onefile --windowed `
  --name PDFree --icon assets/pdfree.ico `
  --exclude-module tkinter --exclude-module unittest `
  --exclude-module PySide6.QtNetwork --exclude-module PySide6.QtSql `
  --exclude-module PySide6.QtQml --exclude-module PySide6.QtQuick `
  --exclude-module PySide6.QtWebEngineCore --exclude-module PySide6.QtMultimedia `
  --exclude-module onnxruntime --exclude-module numpy --exclude-module networkx `
  --exclude-module pymupdf_layout --exclude-module pymupdf4llm `
  app.py
```

---

## License

PDFree is licensed under the **GNU Affero General Public License v3.0 (AGPL-3.0)** — see [LICENSE](LICENSE) and [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).
For security and redaction verification practices, see [SECURITY.md](SECURITY.md).
