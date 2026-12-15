"""The app's own icon (user 2026-12-14, logo 5: "[ai]" with a gold cursor, brackets light, ai teal, on a dark tile):
theme.app_icon draws sandbox_ai_app/icons/app.svg (a copy of the web interface's icon.svg) with QtSvg at every size,
and an orange dot at the top right while a question waits. Whatever is wrong with the file (missing, unreadable, QtSvg
absent), the icon is a plain dark tile - never an error."""
from pathlib import Path

import pytest

pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtGui import QColor, QImage  # noqa: E402

from sandbox_ai_app import theme  # noqa: E402

SIZES = (16, 22, 24, 32, 48, 64, 128, 256)
TILE, TEAL, GOLD, ORANGE = "#1b1f24", "#3fb8ac", "#e0a93e", "#e8710a"
PACKAGE = Path(theme.__file__).resolve().parent


def colours(icon, size):
    image = icon.pixmap(size, size).toImage().convertToFormat(QImage.Format.Format_ARGB32)
    return image, {QColor(image.pixel(x, y)).name() for x in range(size) for y in range(size)
                   if QColor.fromRgba(image.pixel(x, y)).alpha() == 255}


def test_the_icon_file_ships_in_the_package():
    svg = PACKAGE / "icons" / "app.svg"
    assert svg.is_file() and svg.read_text().lstrip().startswith("<svg") and "viewBox" in svg.read_text()


def test_the_icon_has_every_size_and_the_tile_the_brackets_the_ai_and_the_cursor(qapp):
    icon = theme.app_icon()
    assert not icon.isNull()
    sizes = {(s.width(), s.height()) for s in icon.availableSizes()}
    assert sizes >= {(n, n) for n in SIZES}, sizes
    for size in SIZES:
        picture = icon.pixmap(size, size)
        assert (picture.width(), picture.height()) == (size, size)
    image, found = colours(icon, 128)
    assert TILE in found and TEAL in found and GOLD in found, sorted(found)[:12]
    assert QColor.fromRgba(image.pixel(0, 0)).alpha() == 0, "the tile is rounded: the corner is transparent"
    assert QColor(image.pixel(8, 64)).name() == TILE, "the tile, left of the bracket"
    for size in (16, 22, 24, 32):  # (the small ones are drawn and not empty)
        small = icon.pixmap(size, size).toImage()
        assert any(QColor.fromRgba(small.pixel(x, y)).alpha() for x in range(size) for y in range(size))


def test_the_attention_icon_differs_by_the_orange_dot_at_the_top_right(qapp):
    plain, attention = theme.app_icon(), theme.app_icon(attention=True)
    for size in SIZES:
        a, b = plain.pixmap(size, size).toImage(), attention.pixmap(size, size).toImage()
        assert a != b, size
        x, y = round(size * 51 / 64), round(size * 13 / 64)
        assert QColor(b.pixel(x, y)).name() == ORANGE, size
        assert QColor(a.pixel(x, y)).name() != ORANGE, size
        assert a.pixel(size // 2, size - 1 - size // 8) == b.pixel(size // 2, size - 1 - size // 8), "the rest is the same"
    assert ORANGE not in colours(plain, 64)[1] and ORANGE in colours(attention, 64)[1]


def test_a_missing_or_broken_file_gives_a_plain_tile_not_an_error(qapp, monkeypatch, tmp_path):
    broken = tmp_path / "app.svg"
    broken.write_text("<svg")  # (not valid)
    for path in (tmp_path / "missing.svg", broken):
        monkeypatch.setattr(theme, "APP_ICON_FILE", path)
        theme.app_icon_cache_clear()
        for attention in (False, True):
            icon = theme.app_icon(attention=attention)
            assert not icon.isNull()
            image, found = colours(icon, 64)
            assert TILE in found and TEAL not in found, (path.name, attention)
            assert (ORANGE in found) == attention
    theme.app_icon_cache_clear()


def test_without_qtsvg_the_icon_is_a_plain_tile(qapp, monkeypatch):
    import builtins
    real = builtins.__import__

    def refuse(name, *args, **kwargs):
        if name.startswith("PySide6.QtSvg"):
            raise ImportError("no QtSvg here")
        return real(name, *args, **kwargs)
    monkeypatch.setattr(builtins, "__import__", refuse)
    theme.app_icon_cache_clear()
    try:
        icon = theme.app_icon()
        assert not icon.isNull() and TEAL not in colours(icon, 64)[1] and TILE in colours(icon, 64)[1]
    finally:
        monkeypatch.undo()
        theme.app_icon_cache_clear()
    assert TEAL in colours(theme.app_icon(), 64)[1], "the drawing again once QtSvg is there"
