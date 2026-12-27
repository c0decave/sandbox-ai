"""The Terminals page has no Sessions section (the user, 2026-12-25, on 0.2.86: "> Sitzungen ... der kann komplett weg,
brauchen wir nicht mehr"): no collapsible "Sessions" below the tabs, no list of the running starts, no host chooser,
no count, no Refresh, no timer that reads `sandbox-ai list` for it - with or without a sandbox-ai, in every language.
The tabs are the page; a start is attached from the Sessions page."""
import os

import pytest

QtCore = pytest.importorskip("PySide6.QtCore", reason="PySide6 is not installed")
QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, i18n, terminal  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


@pytest.fixture
def sai(tmp_path, monkeypatch):
    for key in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
        monkeypatch.setenv(key, str(tmp_path / key.lower()))
    monkeypatch.setenv("HOME", str(tmp_path))
    found = backend.SandboxAI()
    calls = []
    monkeypatch.setattr(found, "host_json", lambda host, *args, **kwargs: calls.append((host, args)) or [])
    found.listed = calls
    return found


def texts(widget):
    found = []
    for child in [widget, *widget.findChildren(QtWidgets.QWidget)]:
        for name in ("text", "accessibleName", "title"):
            value = getattr(child, name, None)
            if callable(value):
                try:
                    found.append(str(value()))
                except TypeError:
                    pass
    return found


@pytest.mark.parametrize("language", ["en", "de"])
def test_the_page_has_no_sessions_section(qapp, sai, language):
    before = i18n.language()
    i18n.set_language(language)
    try:
        page = terminal.TerminalsPage(sai=sai)
        page.resize(900, 600)
        page.show()
        qapp.processEvents()
        assert not {"Sessions", "Sitzungen"} & set(texts(page)), "no section called Sessions"
        assert page.findChild(QtWidgets.QFrame, "sessions") is None
        assert not page.findChildren(QtWidgets.QTableWidget), "no list of the running starts"
        assert not page.findChildren(QtWidgets.QSplitter) or all(
            page.tabs.isAncestorOf(s) for s in page.findChildren(QtWidgets.QSplitter)), "the tabs are the page"
        for name in ("sessions_fold", "starts", "list", "summary", "refresh_button", "split", "fold_sessions",
                     "refresh_starts", "attach_start", "chosen_host"):
            assert not hasattr(page, name), name
        qapp.processEvents()
        assert sai.listed == [], "nothing is read for it"
        page.close()
    finally:
        i18n.set_language(before)


def test_nothing_of_it_is_left_in_the_module_or_the_windows_state():
    for name in ("HostChooser", "with_agent_tabs", "ALL_HOSTS", "HOST_KEY", "entry_key", "AGENT_TAB"):
        assert not hasattr(terminal, name), name
    import inspect
    from sandbox_ai_app import ui_window_chrome
    assert "terminals-sessions" not in inspect.getsource(ui_window_chrome)


def test_why_a_start_has_no_terminal_is_still_said_in_german():
    """(the Sessions page says it: terminal.attach_why stays)"""
    before = i18n.language()
    i18n.set_language("de")
    try:
        assert terminal.attach_why({"kind": "run", "state": "running", "attachable": False,
                                    "attach_why": "foreground"}).startswith("Läuft im Vordergrund")
        assert terminal.attach_why({"kind": "session", "state": "paused", "attachable": False,
                                    "attach_why": "paused"}).startswith("Pausiert")
        assert terminal.attach_why({"kind": "session", "state": "running", "attachable": True}) == ""
    finally:
        i18n.set_language(before)
