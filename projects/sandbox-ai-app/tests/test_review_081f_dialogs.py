"""Review 0.2.81 f: the new dialogs with what a real session gives them - a long working folder."""
import os

import pytest

QtCore = pytest.importorskip("PySide6.QtCore", reason="PySide6 is not installed")
QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from sandbox_ai_app import backend, i18n, widgets  # noqa: E402

from test_dialog_sizes import LONG_FOLDER, SCREENS, problems, screens, window_on  # noqa: E402,F401
from test_ui import env, window  # noqa: E402,F401 - the isolated home and the window of the UI tests

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

NAME = "auburn-kakapo-bamboo"
SMALL = QtCore.QRect(0, 0, 1024, 600)


def settled(dialog):
    dialog.show()
    app = QtWidgets.QApplication.instance()
    for _ in range(3):
        app.processEvents()
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.LayoutRequest)
    return dialog


@pytest.fixture
def explained():
    before = widgets.explanations_shown()
    widgets.set_explanations_shown(True)
    yield
    widgets.set_explanations_shown(before)
    i18n.set_language("en")


@pytest.mark.parametrize("language", ["en", "de", "pl", "fi"])
@pytest.mark.parametrize("font", ["usual", "large"])
@pytest.mark.parametrize("screen", ["1280x800", "small"])
def test_duplicate_shows_a_long_working_folder_whole(window, screens, explained, language, font, screen):  # noqa: F811
    """Duplicate… of a session whose folder has a long path (0.2.81: the folder's choice): "The same folder, shared:
    PATH" was one line of a radio button - cut at the dialog's edge, the dialog as wide as the screen, the path's end
    (what tells two folders apart) never shown. The path is shortened in its middle, whole in the tooltip."""
    from sandbox_ai_app import session_state_dialogs as SSD
    i18n.set_language(language)
    screens.large(font == "large")
    area = SMALL if screen == "small" else SCREENS[screen]
    screens.use(area)
    window_on(window, area)
    for mode in ("shared", "copy", "other"):
        dialog = SSD.DuplicateDialog(window, window.sai, NAME, workspace=LONG_FOLDER)
        getattr(dialog.folders, mode).setChecked(True)
        settled(dialog)
        found = problems(dialog, area)
        assert found == [], "\n".join(found)
        assert LONG_FOLDER in dialog.folders.shared.toolTip() and LONG_FOLDER[-20:] in dialog.folders.shared.text()
        assert dialog.folders.copy_path.text() == f"{LONG_FOLDER}-{NAME}-2", "the copy's place is the whole path"
        dialog.close()
        dialog.deleteLater()


@pytest.mark.parametrize("language", ["en", "fi"])
@pytest.mark.parametrize("font", ["usual", "large"])
def test_the_folders_of_a_transfer_are_shown_whole(window, screens, explained, language, font):  # noqa: F811
    """Copy to host… with the session's folders read (long paths): each row's path beside its field was a column a
    few letters wide in a large font - lower than its text, most of the path cut."""
    from sandbox_ai_app import session_transfer as ST
    i18n.set_language(language)
    screens.large(font == "large")
    area = SCREENS["1280x800"]
    screens.use(area)
    window_on(window, area)
    dialog = ST.SessionTransferDialog(window, window.sai, NAME)
    dialog.plan_read(([LONG_FOLDER, LONG_FOLDER + "/noch-ein-ordner"], []), None)
    settled(dialog)
    found = problems(dialog, area)
    assert found == [], "\n".join(found)
    dialog.close()
    dialog.deleteLater()


def test_an_mcp_network_setting_that_could_not_be_saved_is_not_shown_as_chosen(window, monkeypatch):  # noqa: F811
    """Settings > Privacy: "Where egress-all MCP servers may go" and the TLS name check kept what was clicked when the
    defaults file could not be written (read-only, refused): the dialog said internet - or a check that is on - while
    the servers went on as before, and back at session the internet warning stayed. Each shows what holds."""
    from sandbox_ai_app import settings
    monkeypatch.setattr(widgets, "SHOWN", [])
    dialog = settings.SettingsDialog(window.sai, window)
    try:
        choice, check = dialog.mcp_egress_default, dialog.mcp_tls_check
        if not choice.isEnabled():
            pytest.skip("this sandbox-ai has no mcp_egress_default")
        assert choice.currentData() == "session" and not check.isChecked() and dialog.mcp_egress_warning.isHidden()

        def refused(key, value):
            raise OSError("Read-only file system: the defaults file")
        monkeypatch.setattr(window.sai, "save_sandbox_default", refused)
        choice.setCurrentIndex(choice.findData("internet"))
        assert choice.currentData() == "session" and dialog.mcp_egress_warning.isHidden()
        check.setChecked(True)
        assert not check.isChecked()
        assert [title for title, _text, _d in widgets.SHOWN] == ["Where egress-all MCP servers may go",
                                                                "Check the names of their TLS connections"]
        monkeypatch.undo()
        monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
        choice.setCurrentIndex(choice.findData("internet"))
        assert choice.currentData() == "internet" and not dialog.mcp_egress_warning.isHidden()
        assert window.sai.sandbox_defaults()[0].get("mcp_egress_default") == "internet"
        monkeypatch.setattr(window.sai, "save_sandbox_default", refused)
        choice.setCurrentIndex(choice.findData("session"))
        assert choice.currentData() == "internet" and not dialog.mcp_egress_warning.isHidden(), "internet still holds"
    finally:
        dialog.close()
        dialog.deleteLater()
