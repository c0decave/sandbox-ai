"""The window's chrome takes little room, the pages get it (user 2026-12-12: the project drop-down at the top left
"frisst nur Platz" - "lieber im oberen Bereich den Platz optimieren und im unteren damit die Fenster noch besser
reinpassen"; the film button "in die Zeile mit Notaus und auch nur anzeigen wenn Vids wirklich da sind").

Before: at 640x480 (light theme) the page area was 243 px high (the window could not be made narrower than 686 px),
at 1240x840 625 px. Measured here per theme and language: the header row, the tab strip, the panels' title bar and the
status bar as low as their buttons, no empty line above a page, the project switcher gone."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import i18n, theme, ui, videos as V  # noqa: E402

from test_ui import env, window  # noqa: E402,F401 - the window of the UI tests
from test_videos import series  # noqa: E402

THEMES = ("light", "dark", "win311", "win2000")
# Page area height at least (before this change, light, English: 243 at the smallest window, 625 at 1240x840).
SMALL_MIN, DEFAULT_MIN = 300, 660


def settle(qapp):
    for _ in range(5):
        qapp.processEvents()


def measured(window, qapp, size):
    window.show()
    window.resize(*size)
    window.show_page("launch", raise_window=False)
    settle(qapp)
    return window.pages.height()


@pytest.mark.parametrize("language, mode", [(language, mode) for language in ("en", "de", "pl", "fi")
                                            for mode in THEMES])
def test_the_page_area_grows_at_the_smallest_and_the_default_window(window, qapp, language, mode):
    i18n.set_language(language)
    try:
        theme.apply(mode, qapp)
        small = measured(window, qapp, (640, 480))
        assert window.width() <= 700, f"the window cannot be made narrower than {window.width()} px"
        assert small >= SMALL_MIN, f"{language} {mode}: {small} px at 640x480"
        big = measured(window, qapp, (1240, 840))
        assert big >= DEFAULT_MIN, f"{language} {mode}: {big} px at 1240x840"
    finally:
        i18n.set_language("en")
        theme.apply("system", qapp)


def test_each_row_of_the_chrome_is_as_low_as_its_buttons(window, qapp):
    theme.apply("light", qapp)
    try:
        window.show()
        window.resize(1240, 840)
        settle(qapp)
        bar = window.project_bar
        assert bar.height() <= 32, f"the header row is {bar.height()} px high"
        assert window.statusBar().height() <= 30, f"the status bar is {window.statusBar().height()} px high"
        dock = window.docks["log"]
        assert dock.isVisible() and dock.height() <= 30, f"the folded log panel is {dock.height()} px high"
        strip = window.tabs.parentWidget()
        assert strip.height() <= 28, f"the tab strip is {strip.height()} px high"
        margins = window.pages.parentWidget().layout().contentsMargins()
        assert margins.top() <= 6 and margins.bottom() <= 4
    finally:
        theme.apply("system", qapp)


def test_an_empty_note_above_the_first_row_takes_no_room(window, qapp):
    """The Board page's note on the project's file was an empty line (15 px and its spacing) above its first row."""
    window.show()
    window.show_page("launch", raise_window=False)
    settle(qapp)
    note = window.launch.project_note
    assert note.text() == "" and not note.isVisible()
    note.setText("Project /x · trusted")
    assert note.isVisibleTo(window.launch)
    note.setText("")
    assert not note.isVisibleTo(window.launch)


def test_there_is_no_project_drop_down_and_every_page_still_has_its_project(window, env, qapp):
    """What the drop-down did, the tabs do: a project is opened with "+" (or File > Switch project, Open folder…); the
    pages that follow the project get it from the tab, and show the tabs."""
    folder = env / "one"
    folder.mkdir()
    window.show()
    assert window.project_bar.findChildren(QtWidgets.QComboBox) == []
    assert set(ui.PROJECT_PAGES) <= set(ui.PROJECT_TAB_PAGES), "every page that follows the project shows the tabs"
    window.set_project(folder)
    # (the strip is on fewer pages by default since 2026-12-13: with every page of the old list ticked, it is on all)
    window.sai.save_setting("project_tab_pages", list(ui.PROJECT_TAB_PAGES))
    window.apply_setting("project_tab_pages")
    for key in ui.PROJECT_PAGES:
        window.show_page(key, raise_window=False)
        assert window.project == str(folder)
        assert window.add_tab_button.isVisible() and window.tabs.isVisible(), f"{key}: the tabs are where the project is"
    assert window.board.directory == str(folder)


# -- the film button --

@pytest.fixture
def no_videos(monkeypatch, tmp_path, window):
    monkeypatch.delenv("SANDBOX_AI_VIDEOS", raising=False)
    here = tmp_path / "videos-here"
    monkeypatch.setattr(V, "folders", lambda directory=None, environ=None: [here])
    window.video_offer = None
    return here


def test_the_film_button_is_in_the_emergency_stops_row(window, no_videos, qapp):
    assert window.page_video.parentWidget() is window.emergency_button.parentWidget()
    assert window.page_video.parentWidget().parentWidget() is window.project_bar.control_row
    assert window.page_video.parentWidget() is not window.tabs.parentWidget(), "not in the tab strip"


def test_the_film_button_shows_only_when_the_video_can_be_played_or_downloaded(window, no_videos, qapp):
    window.show()
    window.show_page("kits", raise_window=False)
    assert not window.page_video.isVisible(), "no video here and nothing to download: no button"
    assert window.video_state("kits") == "none"
    window.video_offer = ("0.2.77", 41_943_040)
    window.show_page_video("kits")
    assert window.page_video.isVisible() and window.video_state("kits") == "offer"
    assert "not on this computer" in window.page_video.accessibleName() and "MB" in window.page_video.accessibleName()
    series(no_videos, pages=(("kits", 5),))
    window.show_page_video("kits")
    assert window.page_video.isVisible() and window.video_state("kits") == "ready"
    assert window.page_video.accessibleName() == "Watch the video about this page: Kits & plugins"
    window.show_page("files", raise_window=False)  # a page whose video is not in the series (an older one): the offer
    assert window.video_state("files") == "offer" and window.page_video.isVisible()
    window.video_offer = None
    window.show_page_video("files")
    assert not window.page_video.isVisible()
    window.show_page("kits", raise_window=False)
    assert window.page_video.isVisible(), "back on a page that has its video"


def test_the_probe_of_the_release_decides(window, no_videos, qapp, monkeypatch, wait):
    """Asked in the background what the release of this version has - nothing is asked when every page has its video."""
    asked = []
    monkeypatch.setattr(window.sai, "version", lambda: "0.2.77")
    monkeypatch.setattr(V, "find_offer", lambda repository, version, **kw: asked.append((repository, version)) or
                        ("0.2.77", 1_000_000))
    window.probe_video_offer()
    assert wait(lambda: window.video_offer == ("0.2.77", 1_000_000)) and asked == [(V.source(), "0.2.77")]
    window.video_offer = None
    series(no_videos, pages=tuple((page, i + 1) for i, page in enumerate(V.PAGE_TITLES)))
    window.probe_video_offer()
    assert window.video_offer is None and len(asked) == 1, "all videos here: nothing is asked"


def test_an_offline_probe_leaves_the_button_out(window, no_videos, qapp, monkeypatch, wait):
    monkeypatch.setattr(window.sai, "version", lambda: "0.2.77")

    def offline(repository, version, **kw):
        raise V.VideoError("Cannot download: no network")
    monkeypatch.setattr(V, "find_offer", offline)
    window.show()
    window.probe_video_offer()
    assert wait(lambda: window.video_probe is None)
    assert window.video_offer is None and not window.page_video.isVisible()


def test_a_window_made_without_updates_asks_nothing(window):
    """(The tests' window, like a window made with check_updates=False: no network at the start.)"""
    assert window.video_probe is None and window.video_offer is None


def test_the_menu_bar_has_the_logo_at_its_left(window, qapp):
    """The user 2026-12-15: "ganz oben in das menue selber auf der linken seite, dass sandbox ai logo hinpacken": logo 5
    (theme.app_icon) as the menu bar's top left corner, before File; as high as the menu bar, named for a screen
    reader; it does nothing on a click (no button: nothing to tab to)."""
    from PySide6.QtCore import Qt
    corner = window.menuBar().cornerWidget(Qt.Corner.TopLeftCorner)
    assert isinstance(corner, QtWidgets.QLabel), corner
    window.show()
    qapp.processEvents()
    logo = corner.findChild(QtWidgets.QLabel, "menuLogo") or corner
    assert not logo.pixmap().isNull() and logo.accessibleName() == "sandbox-ai"
    assert 14 <= logo.pixmap().deviceIndependentSize().height() <= window.menuBar().height()
    assert logo.focusPolicy() == Qt.FocusPolicy.NoFocus
    first = window.menuBar().actions()[0]
    assert corner.geometry().right() < window.menuBar().actionGeometry(first).left(), "before File"
