"""The project tabs on fewer pages (user 2026-12-13: "Ich moechte das wir die Tabs im oberen Bereich in Sessions,
Freigaben, Dateimanager, Teams, Verbindungen per default entfernen. Sie erfuellen aus meiner Sicht keinen wirklichen
Zweck und nehmen nur weiter Platz weg"; and "um es nicht komplett zu verlieren, koennen wir die top tab bar in den
Bereichen ja als settings feature lassen"; and "bei terminals bleibt die bar die wir aktuell haben erhalten"):

- by default the strip with the project tabs is on the Start page (Board and Expert view), Statistics and Kits only; on
  Sessions, Approvals, File manager, Teams and Connections the whole row is gone, and with it its height - the (?) of the
  page lives in the header row beside Emergency stop and the film button;
- the setting project_tab_pages (Settings > Window: one check box per page, and Restore the old pages) says on which
  pages the strip is; it applies at once; the View menu and the tabs' right click toggle the page's entry;
- nothing of the strip is removed from the code: with all nine pages ticked the old behaviour is back exactly;
- the current project still applies on the pages without the strip (MainWindow.apply_project, PROJECT_PAGES);
- the Terminals page's own tab bar is not touched."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtWidgets import QCheckBox  # noqa: E402

from sandbox_ai_app import backend, help_view, i18n, settings, theme, ui  # noqa: E402
from test_ui import env, window  # noqa: E402,F401 - the window of the UI tests

OLD = ["launch", "board", "sandboxes", "approvals", "connections", "statistics", "files", "kits", "team"]
DEFAULT = ["launch", "board", "statistics", "kits"]
REMOVED = ["sandboxes", "approvals", "files", "team", "connections"]


def settle(qapp):
    for _ in range(4):
        qapp.processEvents()


def shown(window, qapp, key):
    window.show_page(key, raise_window=False)
    settle(qapp)
    return window


def strip_of(window):
    return window.tab_strip


def with_setting(window, pages):
    window.sai.save_setting("project_tab_pages", pages)
    window.apply_setting("project_tab_pages")


def test_the_default_pages_with_project_tabs():
    assert list(ui.PROJECT_TAB_DEFAULT) == DEFAULT and list(ui.PROJECT_TAB_PAGES) == OLD
    assert backend.setting("project_tab_pages", {}) == DEFAULT
    assert backend.setting("project_tab_pages", {"project_tab_pages": ["files"]}) == ["files"]
    assert backend.setting("project_tab_pages", {"project_tab_pages": []}) == [], "none ticked is a choice too"
    assert backend.setting("project_tab_pages", {"project_tab_pages": "files"}) == DEFAULT, "a damaged value: default"
    assert backend.setting("project_tab_pages", {"project_tab_pages": ["files", 3, None, "x"]}) == ["files", "x"]


def test_the_strip_is_on_start_board_statistics_and_kits_only(window, qapp):
    window.show()
    window.resize(1100, 800)
    for key in ("launch", "board", "statistics", "kits"):
        shown(window, qapp, key)
        assert strip_of(window).isVisibleTo(window) and window.tabs.isVisibleTo(window), key
        assert window.add_tab_button.isVisibleTo(window), key
    for key in REMOVED:
        shown(window, qapp, key)
        assert not strip_of(window).isVisibleTo(window), f"{key}: the whole row is gone"
        assert not window.tabs.isVisibleTo(window) and not window.add_tab_button.isVisibleTo(window), key
        assert strip_of(window).height() <= 0 or not strip_of(window).isVisible(), key
    # the pages that had no tabs before have none still
    for key, _title in ui.PAGES:
        if key not in ui.PROJECT_TAB_PAGES:
            shown(window, qapp, key)
            assert not strip_of(window).isVisibleTo(window), key


def test_a_page_without_the_strip_gets_its_height(window, qapp):
    window.show()
    window.resize(1100, 800)
    shown(window, qapp, "statistics")
    with_strip = window.pages.height()
    strip_height = strip_of(window).height()
    shown(window, qapp, "sandboxes")
    assert window.pages.height() >= with_strip + strip_height - 2, "the row's height goes to the page"
    shown(window, qapp, "kits")
    assert window.pages.height() == with_strip


def test_nothing_jumps_while_one_page_is_shown(window, qapp):
    """A page change may change the page area's height; on one page the pieces of the chrome stay where they are."""
    window.show()
    window.resize(1100, 800)
    for key in ("sandboxes", "launch", "files"):
        shown(window, qapp, key)
        before = [(w.objectName(), w.geometry().getRect()) for w in (window.project_bar, window.pages)]
        window.show_project_tabs(key)
        settle(qapp)
        after = [(w.objectName(), w.geometry().getRect()) for w in (window.project_bar, window.pages)]
        assert before == after, key


def test_the_help_button_is_reachable_on_every_page_in_the_header_row(window, qapp):
    window.show()
    window.resize(1100, 800)
    assert help_view.buttons_shown(), "the (?)s are on by default"
    row = window.project_bar.control_row
    assert window.page_help in row.findChildren(type(window.page_help)), "it lives beside Emergency stop and the film"
    assert window.page_help.parentWidget().parentWidget() is row
    assert window.page_help.parentWidget() is window.emergency_button.parentWidget()
    for key, _title in ui.PAGES:
        shown(window, qapp, key)
        if key in help_view.H.PAGE_SECTIONS:
            assert window.page_help.isVisibleTo(window), f"{key}: its (?) is there"
            assert window.page_help.tip_id == f"page.{key}"
    assert not strip_of(window).isAncestorOf(window.page_help)


def test_the_view_switch_stays_in_the_strip_of_the_start_page(window, qapp):
    window.show()
    window.resize(1100, 800)
    shown(window, qapp, "launch")
    assert window.view_switch.isVisibleTo(window) and strip_of(window).isAncestorOf(window.view_switch)
    # even where the Start page is taken off the list, the switch has its row
    with_setting(window, ["statistics"])
    shown(window, qapp, "launch")
    assert strip_of(window).isVisibleTo(window) and window.view_switch.isVisibleTo(window)
    assert not window.tabs.isVisibleTo(window) and not window.add_tab_button.isVisibleTo(window)
    shown(window, qapp, "board")
    assert window.view_switch.isVisibleTo(window)
    shown(window, qapp, "kits")
    assert not strip_of(window).isVisibleTo(window)


def test_the_setting_adds_and_removes_a_page_at_once(window, qapp):
    window.show()
    window.resize(1100, 800)
    shown(window, qapp, "files")
    assert not strip_of(window).isVisibleTo(window)
    with_setting(window, [*DEFAULT, "files"])
    assert strip_of(window).isVisibleTo(window) and window.tabs.isVisibleTo(window), "applied at once, no restart"
    assert window.add_tab_button.isVisibleTo(window), "the + menu is where the tabs are"
    shown(window, qapp, "approvals")
    assert not strip_of(window).isVisibleTo(window)
    shown(window, qapp, "statistics")
    with_setting(window, ["files", "kits", "no-such-page"])  # (unknown keys are ignored)
    assert not strip_of(window).isVisibleTo(window)
    shown(window, qapp, "kits")
    assert strip_of(window).isVisibleTo(window)
    with_setting(window, [])
    assert not strip_of(window).isVisibleTo(window) and window.page_help.isVisibleTo(window)


def test_the_current_project_still_applies_on_the_pages_without_the_strip(window, env, qapp):
    folder = env / "one"
    folder.mkdir()
    window.show()
    window.set_project(folder)
    for key in ui.PROJECT_PAGES:
        shown(window, qapp, key)
        assert window.project == str(folder), key
        if key in REMOVED:
            assert not strip_of(window).isVisibleTo(window), key
    assert window.board.directory == str(folder)


def test_all_nine_ticked_is_the_old_behaviour_exactly(window, qapp, env):
    """Every page that had the strip before has it again, with its tabs and its "+", the strip keeps its height from
    page to page (nothing below moves), and the Terminals page and the others without tabs stay without."""
    window.show()
    window.resize(1100, 800)
    with_setting(window, OLD)
    folder = env / "project"
    folder.mkdir()
    window.apply_project(str(folder))
    seen, height = [], None
    for key, _title in ui.PAGES:
        shown(window, qapp, key)
        if window.tabs.isVisibleTo(window):
            seen.append(key)
        assert window.add_tab_button.isVisibleTo(window) == window.tabs.isVisibleTo(window)
        if height is None:
            height = window.tab_strip.height()
        assert window.tab_strip.height() == height or not window.tab_strip.isVisibleTo(window)
    assert seen == ["launch", "board", "sandboxes", "approvals", "files", "kits", "team", "connections",
                    "statistics"]
    assert set(seen) == set(ui.PROJECT_TAB_PAGES)
    for key in REMOVED:
        shown(window, qapp, key)
        assert strip_of(window).isVisibleTo(window) and window.tabs.isVisibleTo(window), key


def test_the_terminals_page_is_the_same_with_and_without_the_strip(window, qapp):
    """"bei terminals bleibt die bar die wir aktuell haben erhalten": the strip is not on that page either way; its own
    tab bar, its sessions row and their places inside the page do not move."""
    window.show()
    window.resize(1100, 800)
    shown(window, qapp, "terminals")
    page = window.terminals
    parts = lambda: [(w.objectName() or type(w).__name__, w.mapTo(page, w.rect().topLeft()), w.size())  # noqa: E731
                     for w in (page.tabs, page.tabs.tabBar())]
    before = parts()
    assert not strip_of(window).isVisibleTo(window)
    with_setting(window, OLD)
    settle(qapp)
    assert not strip_of(window).isVisibleTo(window), "no project tabs on the Terminals page, as before"
    assert parts() == before
    with_setting(window, [])
    settle(qapp)
    assert parts() == before


def test_the_settings_window_has_one_check_box_per_page_and_restore(window, qapp):
    dialog = settings.SettingsDialog(window.sai, window)
    boxes = dialog.project_tab_boxes
    assert list(boxes) == OLD and all(isinstance(box, QCheckBox) for box in boxes.values())
    assert [key for key, box in boxes.items() if box.isChecked()] == DEFAULT
    texts = [box.text() for box in boxes.values()]
    assert len(set(texts)) == len(texts), "each page has its own name"
    boxes["files"].setChecked(True)
    assert window.sai.settings()["project_tab_pages"] == [*[k for k in OLD if k in (*DEFAULT, "files")]]
    boxes["launch"].setChecked(False)
    assert "launch" not in window.sai.settings()["project_tab_pages"]
    dialog.restore_tabs.click()
    assert window.sai.settings()["project_tab_pages"] == OLD and all(box.isChecked() for box in boxes.values())
    assert dialog.restore_tabs.text() == "Restore the old pages"
    dialog.deleteLater()


def test_the_dialog_applies_at_once_through_the_window(window, qapp):
    window.show()
    window.resize(1100, 800)
    shown(window, qapp, "sandboxes")
    dialog = window.settings_dialog()
    dialog.project_tab_boxes["sandboxes"].setChecked(True)
    settle(qapp)
    assert strip_of(window).isVisibleTo(window) and window.tabs.isVisibleTo(window)
    dialog.project_tab_boxes["sandboxes"].setChecked(False)
    settle(qapp)
    assert not strip_of(window).isVisibleTo(window)
    dialog.deleteLater()


def test_the_view_menu_and_the_tabs_right_click_toggle_the_page(window, qapp):
    window.show()
    window.resize(1100, 800)
    action = window.actions["project-tabs"]
    shown(window, qapp, "statistics")
    assert action.isCheckable() and action.isChecked() and action.isEnabled()
    action.trigger()
    assert not strip_of(window).isVisibleTo(window) and "statistics" not in backend.setting("project_tab_pages")
    assert not action.isChecked() and action.isEnabled()
    action.trigger()
    assert strip_of(window).isVisibleTo(window) and "statistics" in backend.setting("project_tab_pages")
    shown(window, qapp, "terminals")
    assert not action.isEnabled(), "a page that has no project tabs to show"
    shown(window, qapp, "sandboxes")
    assert action.isEnabled() and not action.isChecked()
    with_setting(window, [*DEFAULT, "sandboxes"])
    assert action.isChecked()
    # the tabs' right click has the same entry
    entries = {entry[0]: entry for entry in window.strip_actions()}
    assert "project-tabs" in entries and entries["project-tabs"][1] == "Hide the project tabs on this page"


def test_the_strings_are_translated():
    for text in ("Project tabs on these pages", "Restore the old pages", "Show the project tabs on this page",
                 "Hide the project tabs on this page"):
        for language in ("de", "pl", "fi"):
            i18n.set_language(language)
            try:
                assert i18n.tr(text) != text, f"{language}: {text}"
            finally:
                i18n.set_language("en")


@pytest.mark.parametrize("mode", ("light", "dark", "win311", "win2000"))
def test_the_header_row_with_the_help_button_is_as_low_as_before(window, qapp, mode):
    try:
        theme.apply(mode, qapp)
        window.show()
        window.resize(1240, 840)
        settle(qapp)
        assert window.project_bar.height() <= 32, f"{mode}: the header row is {window.project_bar.height()} px high"
    finally:
        theme.apply("system", qapp)
