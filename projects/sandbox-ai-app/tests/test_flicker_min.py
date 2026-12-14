"""The main window has ONE minimum size, from its construction to its end (user 2026-12-10, flicker review 3: under a
tiling window manager, in half a screen (690 px), the window grew once to 900 px on a page with docks and overlapped
its neighbour: spectrwm keeps to the minimum size a window tells it (WM_NORMAL_HINTS) and never makes it smaller again).
The minimum used to be what the window's layout needed - the page shown, its docks, the navigation's titles in the
language chosen - 570 to 900 px wide, and told to the window system at each change (8 times in the first seconds of the
lazy start: the last page made switched the page for the tour, 686 -> 771 -> 686).

Now: MAIN_MIN_WIDTH x MAIN_MIN_HEIGHT, set once (MainWindow.__init__), never again; the pages scroll below what they
need (PageScroll) and the chrome and the navigation fit it in every language and theme: the navigation is the strip of
icons below NARROW_NAV_WIDTH, whatever was chosen (and as chosen again when the window is wider)."""
import os

import pytest

QtCore = pytest.importorskip("PySide6.QtCore", reason="PySide6 is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from sandbox_ai_app import backend, i18n, terminal, theme, ui, widgets  # noqa: E402

from flicker_probe import settle  # noqa: E402
from test_layout import clipped  # noqa: E402
from test_ui import env  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

FIXED = (ui.MAIN_MIN_WIDTH, ui.MAIN_MIN_HEIGHT)


def told(window):
    """What the window system is told as the minimum size (xcb: WM_NORMAL_HINTS), and what the window has."""
    handle = window.windowHandle().minimumSize()
    return (window.minimumSize().width(), window.minimumSize().height()), (handle.width(), handle.height())


def made(monkeypatch, **options):
    monkeypatch.setattr(terminal, "available", lambda web=None: (False, "not in this test"))
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    return ui.MainWindow(backend.SandboxAI(), check_updates=False, approvals_interval=0, **options)


def test_the_minimum_is_small_enough_for_half_a_laptop_screen():
    assert ui.MAIN_MIN_WIDTH <= 683, "half of 1366 px"
    assert ui.MAIN_MIN_HEIGHT <= 600


@pytest.mark.parametrize("language", ["en", "de", "fi"])
def test_the_window_tells_one_minimum_size_whatever_page_it_shows(qapp, env, monkeypatch, language):  # noqa: F811
    i18n.set_language(language)
    try:
        window = made(monkeypatch)
        assert (window.minimumSize().width(), window.minimumSize().height()) == FIXED, "from its construction"
        window.show()
        settle(300)
        found = {}
        for compact in (False, True, False):
            window.set_compact_nav(compact)
            for key, _ in ui.PAGES:
                window.show_page(key, raise_window=False)
                settle(60)
                if told(window) != (FIXED, FIXED):
                    found[f"{key}, compact {compact}"] = told(window)
        window.resize(1000, 700)
        settle(60)
        window.resize(*FIXED)
        settle(60)
        if told(window) != (FIXED, FIXED):
            found["resized"] = told(window)
        window.shutdown()
        window.close()
        assert not found, f"the minimum size changed: {found}"
    finally:
        i18n.set_language("en")


def test_the_lazy_start_tells_the_minimum_size_once_the_tour_included(qapp, env, monkeypatch):  # noqa: F811
    """The last page made (the lazy start builds one in each idle step) and the tour's first page (the Expert view of the
    Start page, with its Guide panel) used to change the layout's minimum: 686 -> 771 -> 686 px."""
    window = made(monkeypatch, lazy=True)
    window.show()
    settle(300)
    seen = [told(window)]
    for key in ui.BUILD_ORDER:
        if window.built(key) is None:
            window.build_page(key)
            settle(30)
            seen.append(told(window))
    window.start_tour(0)
    settle(300)
    seen.append(told(window))
    window.shutdown()
    window.close()
    assert set(seen) == {(FIXED, FIXED)}, sorted(set(seen))


def test_the_navigation_is_icons_only_when_the_window_is_narrow_and_as_chosen_when_it_is_wide(qapp, env,  # noqa: F811
                                                                                              monkeypatch):
    window = made(monkeypatch)
    window.resize(1240, 760)
    window.show()
    settle(300)
    assert not window.compact_nav
    window.resize(ui.NARROW_NAV_WIDTH - 1, 700)
    settle(100)
    assert window.compact_nav, "narrow: the strip of icons"
    assert window.state.get("nav_compact") is False, "(what the human chose is not changed)"
    window.set_compact_nav(True)  # chosen
    window.resize(1240, 760)
    settle(100)
    assert window.compact_nav and window.state.get("nav_compact") is True
    window.set_compact_nav(False)
    settle(100)
    assert not window.compact_nav and window.state.get("nav_compact") is False
    window.resize(*FIXED)
    settle(100)
    assert window.compact_nav
    window.shutdown()
    window.close()


@pytest.mark.parametrize("language, mode", [("en", "light"), ("en", "win311"), ("en", "fallout"), ("de", "light"),
                                            ("de", "fallout"), ("fi", "light"), ("fi", "fallout"), ("pl", "light"),
                                            ("pl", "fallout")])
def test_the_chrome_and_every_page_fit_the_minimum_window(qapp, env, monkeypatch, language, mode):  # noqa: F811
    """At the fixed minimum nothing needs more than the window has: the layout's own minimum (the navigation, the
    project bar, the tabs, the panels of the page) is not above it, and no text is cut off on any page (a page wider
    than the room scrolls)."""
    i18n.set_language(language)
    try:
        theme.apply(mode, qapp)
        window = made(monkeypatch)
        window.resize(*FIXED)
        window.show()
        settle(300)
        found = []
        for key, _ in ui.PAGES:
            window.show_page(key, raise_window=False)
            settle(80)
            need = window.minimumSizeHint()
            if need.width() > FIXED[0] or need.height() > FIXED[1]:
                found.append(f"page {key}: the layout needs {need.width()}x{need.height()}, the window has "
                             f"{FIXED[0]}x{FIXED[1]} (panels: {[n for n, d in window.docks.items() if d.isVisible()]})")
            if (window.width(), window.height()) != FIXED:
                found.append(f"page {key}: the window is {window.width()}x{window.height()}")
            found += [f"page {key}: {item}" for item in clipped(getattr(window, key))]
        window.shutdown()
        window.close()
        assert not found, "\n".join(found)
    finally:
        i18n.set_language("en")
        theme.apply("system", qapp)


@pytest.mark.parametrize("language, mode", [("de", "fallout"), ("fi", "fallout"), ("pl", "light")])
def test_the_monitors_spend_line_is_as_high_as_its_text_when_it_is_set_late(qapp, env, monkeypatch, language, mode):  # noqa: F811
    """GitHub CI 0.2.81 (de, fallout, now and then): Monitor > Model spend started empty (one line high); its text came
    with a background read after the page was laid out and the splitter kept the line at 1.5 lines, "needs 36 px high,
    has 27". Deterministic here: the line's text is set after the page was shown - as high as it wraps, always."""
    i18n.set_language(language)
    try:
        theme.apply(mode, qapp)
        window = made(monkeypatch)
        window.resize(*FIXED)
        window.show()
        settle(300)
        window.show_page("monitor", raise_window=False)
        settle(80)
        window.monitor.show_spend()  # (no run chosen: "Choose a run for what its model requests cost and its budgets.")
        settle(80)
        found = clipped(window.monitor)
        window.shutdown()
        window.close()
        assert not found, "\n".join(found)
    finally:
        i18n.set_language("en")
        theme.apply("system", qapp)
