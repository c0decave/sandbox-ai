"""The user's report: a new project on the Board (on a host of `sandbox-ai hosts`) left the tab of the other project
current. A host's project has a tab of its own (key project:HOST:PATH, the path as that host's), named like the
others, kept across restarts; the tab shows that host's board again. This machine's new project too: its tab, its
name, current."""
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import backend, board as B  # noqa: E402
from test_ui import env, window  # noqa: E402,F401
from test_remote_chooser import HOSTS  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


def current(window):
    return window.tabs.entry(window.tabs.currentIndex())


def tab_names(window):
    return [window.tabs.tabText(i) for i in range(window.tabs.count())]


def host_window(window, monkeypatch, env):
    local = env / "old-project"
    local.mkdir()
    window.set_project(str(local))
    monkeypatch.setattr(window.sai, "hosts_supported", lambda: True)
    monkeypatch.setattr(window.sai, "host_entries", lambda: [dict(h) for h in HOSTS])
    monkeypatch.setattr(window.sai, "host_project_show", lambda name, path: {
        "path": path, "digest": None, "document": None, "trusted": False, "problem": None, "error": "none"})
    window.board.host_choice.reload()
    assert window.board.host_choice.choose("lab")
    return local.resolve()


def test_a_project_opened_on_a_host_gets_a_tab_of_its_own(window, env, monkeypatch, wait):
    local = host_window(window, monkeypatch, env)
    window.board.open_remote_project("/srv/fresh-project")
    assert wait(lambda: window.board.remote_project == ("lab", "/srv/fresh-project"), 20)
    entry = current(window)
    assert entry["kind"] == "project" and entry["host"] == "lab" and entry["path"] == "/srv/fresh-project"
    assert entry["key"] == "project:lab:/srv/fresh-project"
    assert "fresh-project" in tab_names(window) and "old-project" in tab_names(window)
    assert window.project == str(local), "this machine's project is not changed by it"


def test_the_tab_back_to_this_machines_project_and_again_to_the_hosts(window, env, monkeypatch, wait):
    local = host_window(window, monkeypatch, env)
    window.board.open_remote_project("/srv/fresh-project")
    assert wait(lambda: window.board.remote_project == ("lab", "/srv/fresh-project"), 20)
    window.tabs.setCurrentIndex(window.tabs.find(f"project:{local}"))
    assert window.board.directory == str(local) and window.board.remote_project is None
    window.tabs.setCurrentIndex(window.tabs.find("project:lab:/srv/fresh-project"))
    assert wait(lambda: window.board.remote_project == ("lab", "/srv/fresh-project"), 20)
    assert window.board.host() == "lab"
    assert window.tabs.count() == 2, "no tab twice"


def test_a_host_tab_is_kept_for_the_next_start(window, env, monkeypatch, wait):
    host_window(window, monkeypatch, env)
    window.board.open_remote_project("/srv/fresh-project")
    assert wait(lambda: window.board.remote_project == ("lab", "/srv/fresh-project"), 20)
    saved = window.state.get("tabs")
    assert {"kind": "project", "path": "/srv/fresh-project", "host": "lab"} in saved
    from sandbox_ai_app.ui import tab_entry
    entry = tab_entry({"kind": "project", "path": "/srv/fresh-project", "host": "lab"})
    assert entry["key"] == "project:lab:/srv/fresh-project" and entry["host"] == "lab"
    assert tab_entry({"kind": "project", "path": "/srv/x", "host": "bad host!"}) is None


def test_a_new_project_of_the_wizard_gets_its_tab_with_its_name(window, env, monkeypatch):
    old = env / "project"
    old.mkdir()
    window.set_project(str(old))
    new = env / "generated-name"
    new.mkdir()
    window.board.wizard_written(B.from_argv(window.sai, "codex", [], workspaces=[str(new)]), str(new), asked=False)
    entry = current(window)
    assert entry["path"] == str(new.resolve()) and "host" not in entry
    assert "generated-name" in tab_names(window)
    assert window.project == str(new.resolve())


def test_a_local_project_opened_while_a_hosts_tab_is_shown_gets_its_tab_back(window, env, monkeypatch, wait):
    local = host_window(window, monkeypatch, env)
    window.board.open_remote_project("/srv/fresh-project")
    assert wait(lambda: window.board.remote_project == ("lab", "/srv/fresh-project"), 20)
    window.project_opened(str(local))
    assert current(window)["key"] == f"project:{local}"
