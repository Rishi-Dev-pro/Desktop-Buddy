"""Tests for aspect-ratio-preserving transparent character rendering in BuddySurface."""

from __future__ import annotations

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QColor, QImage, QPixmap
from PySide6.QtWidgets import QApplication

from desktop_buddy.ui.buddy_surface import BuddySurface, compute_centered_aspect_rect


def _ensure_qt_app() -> QApplication:
    existing = QApplication.instance()
    if isinstance(existing, QApplication):
        return existing
    return QApplication([])


def _make_transparent_character_pixmap(width: int = 256, height: int = 256) -> QPixmap:
    _ensure_qt_app()
    img = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    for x in range(width // 4, (3 * width) // 4):
        for y in range(height // 4, (3 * height) // 4):
            img.setPixelColor(x, y, QColor(240, 120, 80, 255))
    return QPixmap.fromImage(img)


def test_compute_centered_aspect_rect_preserves_ratio_and_handles_invalid_sizes() -> None:
    """Aspect-ratio rectangle stays centered and rejects zero/negative dimensions safely."""
    rect_wide = compute_centered_aspect_rect(QSize(300, 160), QSize(256, 256))
    assert rect_wide == QRect(70, 0, 160, 160)

    rect_tall = compute_centered_aspect_rect(QSize(160, 300), QSize(256, 256))
    assert rect_tall == QRect(0, 70, 160, 160)

    assert compute_centered_aspect_rect(QSize(0, 160), QSize(256, 256)) == QRect(0, 0, 0, 0)
    assert compute_centered_aspect_rect(QSize(160, 160), QSize(-10, 256)) == QRect(0, 0, 0, 0)


def test_buddy_surface_renders_centered_with_transparent_margins_and_fallback() -> None:
    """BuddySurface renders frames transparently, scales proportionally, and uses fallback on None."""
    app = _ensure_qt_app()
    surface = BuddySurface()
    try:
        frame = _make_transparent_character_pixmap(256, 256)
        surface.resize(240, 160)
        surface.set_frame(frame)
        assert surface.has_character_frame() is True
        assert surface.render_rect() == QRect(40, 0, 160, 160)

        grabbed = surface.grab().toImage()
        assert grabbed.pixelColor(0, 0).alpha() == 0
        assert grabbed.pixelColor(120, 80).alpha() == 255

        # Duplicate identical frame does not force a new paint cycle
        app.processEvents()
        repaints_before = surface.repaint_count
        surface.set_frame(frame)
        app.processEvents()
        assert surface.repaint_count == repaints_before

        # Changing frame schedules a repaint
        frame2 = _make_transparent_character_pixmap(256, 256)
        surface.set_frame(frame2)
        surface.grab()
        assert surface.repaint_count > repaints_before

        # Clearing frame drops cleanly back to static fallback rendering without crashing
        surface.set_frame(None)
        assert surface.has_character_frame() is False
        fallback_img = surface.grab().toImage()
        assert fallback_img.pixelColor(0, 0).alpha() == 0
        assert fallback_img.pixelColor(120, 80).alpha() > 0
    finally:
        surface.close()
