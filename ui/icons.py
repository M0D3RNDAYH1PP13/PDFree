"""Crisp HiDPI inline SVG icon renderer (theme-aware monochrome + app logo)."""

from __future__ import annotations

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QIcon, QImage, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

_SVG_WRAPPER = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" '
    'fill="none" stroke="currentColor" stroke-width="2" '
    'stroke-linecap="round" stroke-linejoin="round">{body}</svg>'
)

_ICONS: dict[str, str] = {
    "open": (
        '<path d="M5 19a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2h4l2 2h7a2 2 0 0 1 2 2v2"/>'
        '<path d="M5 19h14l2-7H7l-2 7Z"/>'
    ),
    "save": (
        '<path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2Z"/>'
        '<polyline points="17 21 17 13 7 13 7 21"/>'
        '<polyline points="7 3 7 8 15 8"/>'
    ),
    "add_pdf": (
        '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z"/>'
        '<polyline points="14 2 14 8 20 8"/>'
        '<line x1="12" y1="18" x2="12" y2="12"/>'
        '<line x1="9" y1="15" x2="15" y2="15"/>'
    ),
    "split": (
        '<circle cx="6" cy="6" r="3"/>'
        '<circle cx="6" cy="18" r="3"/>'
        '<line x1="20" y1="4" x2="8.12" y2="15.88"/>'
        '<line x1="14.47" y1="14.48" x2="20" y2="20"/>'
        '<line x1="8.12" y1="8.12" x2="12" y2="12"/>'
    ),
    "delete": (
        '<polyline points="3 6 5 6 21 6"/>'
        '<path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6"/>'
        '<path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>'
        '<line x1="10" y1="11" x2="10" y2="17"/>'
        '<line x1="14" y1="11" x2="14" y2="17"/>'
    ),
    "rotate": (
        '<path d="M21 12a9 9 0 1 1-3-6.7L21 8"/>'
        '<polyline points="21 3 21 8 16 8"/>'
    ),
    "resize": (
        '<polyline points="15 3 21 3 21 9"/>'
        '<polyline points="9 21 3 21 3 15"/>'
        '<line x1="21" y1="3" x2="14" y2="10"/>'
        '<line x1="3" y1="21" x2="10" y2="14"/>'
    ),
    "redact": (
        '<rect x="3" y="5" width="18" height="14" rx="2" stroke-dasharray="3 2"/>'
        '<line x1="7" y1="12" x2="17" y2="12"/>'
    ),
    "apply": (
        '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10Z"/>'
        '<path d="m9 12 2 2 4-4"/>'
    ),
    "undo": (
        '<path d="M9 14 4 9l5-5"/>'
        '<path d="M4 9h10.5a5.5 5.5 0 0 1 5.5 5.5v0a5.5 5.5 0 0 1-5.5 5.5H11"/>'
    ),
    "redo": (
        '<path d="m15 14 5-5-5-5"/>'
        '<path d="M20 9H9.5A5.5 5.5 0 0 0 4 14.5v0A5.5 5.5 0 0 0 9.5 20H13"/>'
    ),
    "sun": (
        '<circle cx="12" cy="12" r="4"/>'
        '<path d="M12 2v2"/><path d="M12 20v2"/>'
        '<path d="m4.93 4.93 1.41 1.41"/><path d="m17.66 17.66 1.41 1.41"/>'
        '<path d="M2 12h2"/><path d="M20 12h2"/>'
        '<path d="m6.34 17.66-1.41 1.41"/><path d="m19.07 4.93-1.41 1.41"/>'
    ),
    "moon": (
        '<path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/>'
    ),
    "zoom_in": (
        '<circle cx="11" cy="11" r="8"/>'
        '<line x1="21" y1="21" x2="16.65" y2="16.65"/>'
        '<line x1="11" y1="8" x2="11" y2="14"/>'
        '<line x1="8" y1="11" x2="14" y2="11"/>'
    ),
    "zoom_out": (
        '<circle cx="11" cy="11" r="8"/>'
        '<line x1="21" y1="21" x2="16.65" y2="16.65"/>'
        '<line x1="8" y1="11" x2="14" y2="11"/>'
    ),
    "fit_width": (
        '<polyline points="7 15 3 12 7 9"/>'
        '<polyline points="17 9 21 12 17 15"/>'
        '<line x1="3" y1="12" x2="21" y2="12"/>'
    ),
    "fit_page": (
        '<rect x="4" y="3" width="16" height="18" rx="2"/>'
        '<polyline points="9 8 12 5 15 8"/>'
        '<polyline points="9 16 12 19 15 16"/>'
    ),
    "info": (
        '<circle cx="12" cy="12" r="10"/>'
        '<line x1="12" y1="16" x2="12" y2="12"/>'
        '<line x1="12" y1="8" x2="12.01" y2="8"/>'
    ),
    "drop_pdf": (
        '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z"/>'
        '<polyline points="14 2 14 8 20 8"/>'
        '<path d="M12 18v-6"/>'
        '<path d="m9 15 3-3 3 3"/>'
    ),
    "settings": (
        '<circle cx="12" cy="12" r="3"/>'
        '<path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06'
        'a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09'
        'A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83'
        'l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09'
        'A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83'
        'l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09'
        'a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83'
        'l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09'
        'a1.65 1.65 0 0 0-1.51 1Z"/>'
    ),
}

_APP_LOGO_SVG = """
<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 64 64">
  <rect x="10" y="6" width="44" height="52" rx="6" fill="#F8FAFC" stroke="#334155" stroke-width="3"/>
  <path d="M40 6 L54 20 L40 20 Z" fill="#CBD5E1"/>
  <rect x="17" y="16" width="18" height="4" rx="2" fill="#64748B"/>
  <rect x="17" y="26" width="30" height="7" rx="2" fill="#0F172A"/>
  <rect x="17" y="37" width="22" height="4" rx="2" fill="#94A3B8"/>
  <rect x="17" y="45" width="28" height="7" rx="2" fill="#DC2626"/>
</svg>
""".strip()


def _render_svg_bytes_to_pixmap(svg_xml: str, size: int) -> QPixmap:
    scale = 2
    px_size = size * scale
    img = QImage(px_size, px_size, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    renderer = QSvgRenderer(QByteArray(svg_xml.encode("utf-8")))
    painter = QPainter(img)
    renderer.render(painter)
    painter.end()
    pix = QPixmap.fromImage(img)
    pix.setDevicePixelRatio(float(scale))
    return pix


def render_svg_icon(name: str, color: str, size: int = 18) -> QIcon:
    """Render a named monochrome SVG icon in `color` at HiDPI 2x resolution."""
    body = _ICONS.get(name)
    if body is None:
        raise KeyError(f"Unknown SVG icon '{name}'")
    svg = _SVG_WRAPPER.format(body=body).replace("currentColor", color)
    return QIcon(_render_svg_bytes_to_pixmap(svg, size))


def render_app_pixmap(size: int = 64) -> QPixmap:
    """Render the multi-color application logo pixmap."""
    return _render_svg_bytes_to_pixmap(_APP_LOGO_SVG, size)


def render_app_icon(size: int = 64) -> QIcon:
    """Render the multi-color application icon for window title bar / taskbar."""
    icon = QIcon()
    for s in (16, 24, 32, 48, size):
        icon.addPixmap(_render_svg_bytes_to_pixmap(_APP_LOGO_SVG, s))
    return icon
