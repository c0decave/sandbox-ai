"""Every state of every theme is visible (design rules of the Hallmark skill, adapted to the app's themes): the
hover and the selection of the navigation, of lists, tables and menus differ from what they sit on (a white
hover on a white navigation hid its row), the text on each fill and the keyboard focus are readable, the
stylesheets take every colour from the theme's tokens. Contrast: WCAG 2.1 relative luminance."""
import inspect
import re

import pytest

pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import theme  # noqa: E402

NAMES = list(theme.THEMES_DATA)
TEXT = 4.5     # text on its ground
FILL = 1.3     # a hover or selection fill against the ground it sits on
MARK = 3.0     # a focus ring, a border against what is next to it
LEGACY_HOVER = {"win311": None, "mac": "#dedee3"}  # before nav_hover: win311 only underlined, Mac had its literal
TERMINALS = {"hacker", "hacker_neon", "amber", "fallout", "cyberpunk"}  # their identity is a black screen


def nav_hover_fill(t):
    """The fill of a hovered row of the navigation (what the stylesheet draws; the legacy rule of a theme without
    the token is only used to list what failed before it)."""
    c = t["colors"]
    if "nav_hover" in c:
        return c["nav_hover"]
    legacy = LEGACY_HOVER.get(t.get("extra"), c["alternate"])
    return legacy or c["nav"]


def distance(a, b):
    from PySide6.QtGui import QColor
    a, b = QColor(a), QColor(b)
    return abs(a.red() - b.red()) + abs(a.green() - b.green()) + abs(a.blue() - b.blue())


def checks(t):
    """(what, foreground, background, needed) for every state."""
    c = t["colors"]
    hover = nav_hover_fill(t)
    # the left navigation (a theme with a gradient has several grounds): normal, hover, selected, selected + hover
    # (the same fill and text as selected), keyboard focus (a ring in the text's colour, where the row had the
    # ground or the hover fill; on a selected row a ring in the selected text's colour, where the row had its fill)
    hover_text = c.get("nav_hover_text", c["nav_text"])
    out = []
    for ground in [c["nav"], *t.get("gradient", [])]:
        out += [("nav text on nav", c["nav_text"], ground, TEXT),
                ("nav hover fill vs nav", hover, ground, FILL),
                ("nav selected fill vs nav", c["nav_selected"], ground, FILL),
                ("nav focus ring on nav", c["nav_text"], ground, MARK)]
    out += [("nav text on hover fill", hover_text, hover, TEXT),
            ("nav selected text on selected fill (also selected + hover)", c["nav_selected_text"], c["nav_selected"], TEXT),
            ("nav focus ring on hover fill", c["nav_text"], hover, MARK),
            ("nav focus ring on selected fill", c["nav_selected_text"], c["nav_selected"], MARK)]
    # lists, tables, trees: the selection on a row of the field and on the alternate row; menus: the hovered item
    for ground in ("base", "alternate"):
        out += [(f"selection vs {ground} row", c["highlight"], c[ground], FILL),
                (f"text on selection (row {ground})", c["highlight_text"], c["highlight"], TEXT)]
    out += [("menu hover fill vs menu", c["highlight"], c["base"], FILL),
            ("menu hover text", c["highlight_text"], c["highlight"], TEXT),
            ("text on tooltip", c["text"], c["tooltip"], TEXT)]
    # body text
    for ground in ("window", "base", "alternate", "button"):
        out.append((f"text on {ground}", c["text"], c[ground], TEXT))
    for ground in ("window", "base", "alternate"):
        out.append((f"secondary text on {ground}", c["secondary"], c[ground], TEXT))
    out.append(("hint (placeholder) text on base", c["placeholder"], c["base"], TEXT))
    # buttons and fields: the hover and focus mark (the accent) against the face and the window; disabled is seen
    out += [("accent (focus, hover) vs window", c["accent"], c["window"], MARK),
            ("accent (focus, hover) vs button", c["accent"], c["button"], MARK),
            ("accent (focus, hover) vs base", c["accent"], c["base"], MARK),
            ("disabled text on window", c["disabled"], c["window"], 2.0),
            ("disabled text on button", c["disabled"], c["button"], 2.0)]
    if "title_from" in t.get("tones", {}):  # a title bar's gradient: the white text is read on both ends
        out += [("title text on the gradient's start", c["highlight_text"], t["tones"]["title_from"], TEXT),
                ("title text on the gradient's end", c["highlight_text"], t["tones"]["title_to"], TEXT)]
    if t.get("bevel"):  # the raised face lights up under the pointer: its text stays readable
        out.append(("button hover fill vs button", c["alternate"], c["button"], 1.15))
    return out


@pytest.mark.parametrize("name", NAMES)
def test_every_state_of_every_theme_is_visible_and_readable(name):
    low = [f"{what}: {fg} on {bg} is {theme.contrast(fg, bg):.2f}, needs {need}"
           for what, fg, bg, need in checks(theme.THEMES_DATA[name]) if theme.contrast(fg, bg) < need]
    assert not low, f"{name}:\n" + "\n".join(low)


@pytest.mark.parametrize("name", NAMES)
def test_the_hover_of_the_navigation_is_a_token_and_a_rule(qapp, name):
    t = theme.THEMES_DATA[name]
    assert "nav_hover" in t["colors"], "the navigation's hover fill is a token of the theme"
    theme.apply(name)
    try:
        sheet = qapp.styleSheet()
    finally:
        theme.apply("system")
    assert f"QListWidget#nav::item:hover {{ background: {t['colors']['nav_hover']};" in sheet
    assert f"QListWidget#nav::item:selected:hover {{ background: {t['colors']['nav_selected']};" in sheet


@pytest.mark.parametrize("name", [n for n in NAMES if theme.THEMES_DATA[n].get("bevel")])
def test_a_bevelled_theme_has_its_edges_as_tokens(name):
    c = theme.THEMES_DATA[name]["colors"]
    assert {"light_edge", "dark_edge"} <= set(c)
    assert theme.contrast(c["light_edge"], c["dark_edge"]) >= 1.5, "the bevel must read"
    assert theme.contrast(c["light_edge"], c["window"]) >= 1.15 and theme.contrast(c["dark_edge"], c["window"]) >= 1.15


def test_the_stylesheet_code_has_no_colour_of_its_own():
    """Every colour comes from the theme's tokens: no #rrggbb in the code that builds the stylesheets."""
    parts = [theme.stylesheet, theme.focus_rings, theme.header_edges, theme._bevel, *theme.EXTRAS.values()]
    found = {fn.__name__: re.findall(r"#[0-9a-fA-F]{3,8}\b", inspect.getsource(fn)) for fn in parts}
    assert not {k: v for k, v in found.items() if v}, found


@pytest.mark.parametrize("name", [n for n in NAMES if theme.THEMES_DATA[n]["dark"]])
def test_a_dark_theme_is_re_derived_not_inverted(name):
    """The ground is not pure black (but the terminals' own), fields and cards are not darker than the window
    (elevation is lighter than the canvas; a theme with the editor's own palette keeps the editor's)."""
    c = theme.THEMES_DATA[name]["colors"]
    assert name in TERMINALS or c["window"] != "#000000"
    assert name in TERMINALS or theme.luminance(c["base"]) >= theme.luminance(c["window"]) - 1e-9


@pytest.mark.parametrize("name", NAMES)
def test_hover_and_selected_row_of_the_navigation_differ_from_each_other_and_from_the_ground(name):
    """The hover's fill is not the selection's: by 10 % in luminance or clearly in colour."""
    c = theme.THEMES_DATA[name]["colors"]
    assert theme.contrast(c["nav_hover"], c["nav_selected"]) >= 1.1 or distance(c["nav_hover"], c["nav_selected"]) >= 45


@pytest.mark.parametrize("name", NAMES)
def test_the_navigation_draws_each_state_in_its_colours(qapp, name):
    """Drawn, not only declared: a row at rest, under the pointer, selected and selected under the pointer (the
    pixels of a grab, away from the text), in the colours of the theme's tokens."""
    from PySide6.QtCore import QPoint
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QListWidget
    c = theme.THEMES_DATA[name]["colors"]
    theme.apply(name)
    nav = QListWidget()
    try:
        nav.setObjectName("nav")
        nav.addItems(["Start", "Board", "Policy"])
        nav.resize(240, 200)
        nav.show()
        nav.setCurrentRow(0)
        qapp.processEvents()

        def fill(row):
            rect = nav.visualItemRect(nav.item(row))
            return nav.viewport().grab().toImage().pixelColor(rect.right() - 10, rect.center().y()).name()

        def point_at(row):
            return nav.visualItemRect(nav.item(row)).center() + QPoint(60, 0)

        QTest.mouseMove(nav.viewport(), QPoint(2, 190))  # away from every row
        qapp.processEvents()
        rest = fill(1)
        assert rest != c["nav_hover"] and rest != c["nav_selected"], "a row at rest has its own ground"
        assert fill(0) == c["nav_selected"], "the current row"
        QTest.mouseMove(nav.viewport(), point_at(1))
        qapp.processEvents()
        assert fill(1) == c["nav_hover"], "a row under the pointer"
        QTest.mouseMove(nav.viewport(), point_at(0))
        qapp.processEvents()
        assert fill(0) == c["nav_selected"], "the current row under the pointer keeps its selection fill"
    finally:
        nav.close()
        nav.deleteLater()
        theme.apply("system")


def test_a_dark_bevelled_themes_scroll_bar_groove_sits_below_its_raised_handle():
    """User 2026-12-11: the dark Windows themes' scroll bars looked heavy - a bright outline around a groove lighter
    than its handle. A dark bevelled theme's groove is darker than the handle and outlined by the shadow edge."""
    from sandbox_ai_app import theme

    def luminance(hex_colour):
        values = [int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        values = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in values]
        return 0.2126 * values[0] + 0.7152 * values[1] + 0.0722 * values[2]
    for name, data in theme.THEMES_DATA.items():
        if not (data.get("bevel") and data.get("dark")):
            continue
        c = data["colors"]
        trough, edge = c.get("trough", c["alternate"]), c.get("trough_edge", c["border"])
        assert luminance(trough) < luminance(c["button"]), name
        assert luminance(edge) <= luminance(trough), name
