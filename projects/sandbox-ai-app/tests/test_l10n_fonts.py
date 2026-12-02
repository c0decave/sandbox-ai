"""Every font the app ships or picks has the letters of Polish and Finnish (ąćęłńóśźż ĄĆĘŁŃÓŚŹŻ åäö ÅÄÖ, and German's
äöüß): no box where a glyph is missing. The fonts that come with the app (typefaces/: the Help's Atkinson Hyperlegible,
the reading fonts OpenDyslexic and Lexend; the web interface's copies of them) are read from their files; the
families the themes and the Settings name (the interface font, the terminal's) are checked where they are installed,
each one on its own (QRawFont: the family itself, never a fallback) - the others are listed as not checked."""
import os
from pathlib import Path

import pytest

QtCore = pytest.importorskip("PySide6.QtCore", reason="PySide6 is not installed")
QtGui = pytest.importorskip("PySide6.QtGui", reason="PySide6 is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from sandbox_ai_app import fonts, reading_fonts, theme  # noqa: E402

LETTERS = "ąćęłńóśźżĄĆĘŁŃÓŚŹŻåäöÅÄÖäöüßÄÖÜ"
WEB_FONTS = Path(__file__).resolve().parents[3] / "sandbox" / "web" / "fonts"


def missing(raw):
    return [c for c in LETTERS if not raw.supportsCharacter(ord(c))]  # (by code point: a str of one non-Latin-1 letter is no QChar here)


def from_file(path):
    """The font of the file PATH itself (QRawFont, never a fallback); invalid when Qt cannot read it."""
    raw = QtGui.QRawFont()
    raw.loadFromData(QtCore.QByteArray(path.read_bytes()), 12, QtGui.QFont.HintingPreference.PreferDefaultHinting)
    return raw


def shipped_files():
    return [reading_fonts.FOLDER / name for names in reading_fonts.FILES.values() for name in names]


@pytest.mark.parametrize("path", shipped_files(), ids=lambda path: path.name)
def test_every_font_the_app_ships_has_the_polish_and_finnish_letters(qapp, path):
    raw = from_file(path)
    assert raw.isValid(), f"{path.name} could not be read"
    assert missing(raw) != list(LETTERS), "the check sees the font's glyphs"
    assert missing(raw) == [], f"{path.name} lacks {missing(raw)}"


@pytest.mark.skipif(not WEB_FONTS.is_dir(), reason="no sandbox/web/fonts beside the app")
def test_the_web_interfaces_fonts_have_them_too(qapp):
    """The web interface's .woff2 copies: read where Qt can read WOFF2 (else said: their .ttf above are the same
    fonts - sandbox/web/fonts/fonts.json names the same sources)."""
    found, unread = [], []
    for path in sorted(WEB_FONTS.glob("*.woff2")):
        raw = from_file(path)
        if not raw.isValid():
            unread.append(path.name)
            continue
        found += [f"{path.name} lacks {missing(raw)}"] if missing(raw) else []
    print("web fonts Qt cannot read here:", unread or "none")
    assert found == []


def picked_families():
    """Every family a theme, the Settings (interface and terminal font) or the reading fonts name."""
    families = []
    for data in theme.THEMES_DATA.values():
        families += list((data.get("font") or {}).get("families") or [])
    families += [family for family, _ in fonts.UI_FONTS + fonts.MONO_FONTS]
    families += list(reading_fonts.FILES)
    return [f for f in dict.fromkeys(families) if f not in ("sans-serif", "monospace", "serif")]


def test_every_installed_font_the_themes_and_settings_pick_has_them(qapp):
    reading_fonts.register()
    installed = {family.casefold(): family for family in QtGui.QFontDatabase.families()}
    found, checked, absent = [], [], []
    for family in picked_families():
        name = installed.get(family.casefold())
        if name is None:
            absent.append(family)
            continue
        raw = QtGui.QRawFont.fromFont(QtGui.QFont(name))
        if raw.familyName().casefold() != family.casefold():  # (Qt gave another family: not this one's glyphs)
            absent.append(family)
            continue
        checked.append(family)
        if missing(raw):
            found.append(f"{family} lacks {missing(raw)}")
    print(f"checked: {checked}\nnot installed here, not checked: {absent}")
    assert checked, "at least the fonts that come with the app"
    assert found == [], "\n".join(found)


def test_the_systems_default_faces_have_them(qapp):
    """What "sans-serif" and "monospace" (the themes' last choice, the terminal's) are here."""
    for hint in ("sans-serif", "monospace"):
        font = QtGui.QFont(hint)
        font.setStyleHint(QtGui.QFont.StyleHint.Monospace if hint == "monospace" else QtGui.QFont.StyleHint.SansSerif)
        raw = QtGui.QRawFont.fromFont(font)
        assert raw.isValid() and missing(raw) == [], (hint, raw.familyName(), missing(raw))
