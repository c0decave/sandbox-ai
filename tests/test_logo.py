"""Logo 5 (user 2026-12-14: "logo 5 ist super, dass auch in dark und fuer svg icon im tool selber"): "[ai]" with a gold
cursor. One SVG, sandbox/web/icon.svg (a dark tile), is the web interface's favicon and header mark, the AppImage's and
the macOS app's icon (scripts/render_icon.py) and - as a byte-identical copy in the app's package, because the app is
installed without sandbox/ - the desktop app's window and tray icon. The README's word mark follows the reader's
light or dark page."""
import re
from pathlib import Path
import xml.etree.ElementTree as ET

import pytest

ROOT = Path(__file__).resolve().parents[1]
ICON = ROOT / "sandbox/web/icon.svg"
APP_ICON = ROOT / "projects/sandbox-ai-app/sandbox_ai_app/icons/app.svg"
ASSETS = ROOT / "docs/assets"
SVG = "{http://www.w3.org/2000/svg}"


def test_the_apps_icon_is_a_byte_identical_copy_of_the_web_icon():
    assert ICON.read_bytes() == APP_ICON.read_bytes()


def test_the_icon_is_logo_5_a_dark_tile_with_brackets_ai_and_a_cursor():
    root = ET.fromstring(ICON.read_text())
    assert root.tag == SVG + "svg" and root.get("viewBox") == "0 0 120 120"
    text = ICON.read_text()
    for part in ("#1B1F24", "#E8E6E1", "#3FB8AC", "#E0A93E"):  # tile, brackets, ai, cursor
        assert part in text, part
    # drawn as paths: no font needed, nothing a browser or Qt would load or run
    assert not re.search(r"<(text|script|image|use|style|foreignObject)\b|href=|url\(|on\w+=", text)
    assert len(text) < 2000, "minimal"


def test_the_pages_and_the_packages_name_the_icon_they_use():
    assert 'rel="icon" href="/static/icon.svg" type="image/svg+xml"' in (ROOT / "sandbox/web/index.html").read_text()
    assert "Icon=sandbox-ai" in (ROOT / "packaging/sandbox-ai.desktop").read_text()
    appimage = (ROOT / "scripts/build_appimage.sh").read_text()
    assert '"$root/sandbox/web/icon.svg" "$appdir/sandbox-ai.svg"' in appimage and "hicolor/scalable/apps/sandbox-ai.svg" in appimage
    assert '--svg "$root/sandbox/web/icon.svg"' in (ROOT / "scripts/build_macos_app.sh").read_text()
    assert "<string>sandbox-ai</string>" in (ROOT / "packaging/Info.plist.in").read_text()


@pytest.mark.parametrize("name", ("wortmarke-hell", "wortmarke-dunkel", "hell", "dunkel"))
def test_the_four_marks_for_light_and_dark_pages_are_in_docs_assets(name):
    root = ET.fromstring((ASSETS / f"logo-{name}.svg").read_text())
    assert root.tag == SVG + "svg" and root.get("viewBox")
    ink = (ASSETS / f"logo-{name}.svg").read_text()
    assert ("#E8E6E1" in ink) == name.endswith("dunkel"), "light brackets on a dark page, dark ones on a light"
    assert ("<text" in ink) == name.startswith("wortmarke")


@pytest.mark.parametrize("readme", ("README.md", "README_DE.md"))
def test_the_readme_shows_the_word_mark_light_or_dark_as_the_reader_s_page_is(readme):
    text = (ROOT / readme).read_text(encoding="utf-8")
    head = text.split("\n\n", 2)[1]  # (right under the title)
    assert '<source media="(prefers-color-scheme: dark)" srcset="docs/assets/logo-wortmarke-dunkel.svg">' in head
    assert 'src="docs/assets/logo-wortmarke-hell.svg"' in head and 'alt="sandbox-ai"' in head
    for path in re.findall(r'(?:srcset|src)="(docs/[^"]+)"', head):
        assert (ROOT / path).is_file(), path
