"""A session's own folder is shown and openable, stopped or running, here or on a host (0.2.83; user 2026-12-16: "a
renamed session's directory is shown nowhere, and a stopped session's menu has no file manager entries"): Open session
folder and Copy session folder path in Look inside › Open in the file manager (and a terminal tab's File manager), the
path in the row's tooltip and the details line, and the folders of a stopped session of Ended rows (a kept session that
does not run: listed by `list --all`) - not greyed any more."""
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtGui import QGuiApplication  # noqa: E402

from sandbox_ai_app import backend, i18n, ui, widgets  # noqa: E402

from test_projects import env, project, window  # noqa: E402,F401 - shared fixtures
from test_run_logs_app import Folders  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


def stopped(name="web", ident="s-1", host="local", key=None, record=None):
    return backend.Instance("session", key or f"session:{ident}", name, session=name, state="stopped", ident=ident,
                            host=host, record=record or {})


def test_the_session_folder_is_the_directory_of_its_id_not_of_its_name(tmp_path, monkeypatch):
    """A renamed session keeps its id: its folder is named for the id."""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    local = backend.SandboxAI().session_folder(stopped("renamed", "old-name"))
    assert local == str(tmp_path / "state" / "sandbox-ai" / "sessions" / "old-name")
    remote = stopped("web", "s-1", host="lab", record={"directory": "/h/state/sessions/s-1"})
    assert backend.SandboxAI().session_folder(remote) == "/h/state/sessions/s-1"
    assert backend.SandboxAI().session_folder(stopped("web", "s-1", host="lab")) is None  # (a host that did not say)
    for bad in ("relative/dir", "/a\0b", 5, "", "/a\nb", "/a\rb", "/a\tb", "/a\x1bb", "/a\x7fb", "/a\x85b", "/a\u2028b"):
        assert backend.SandboxAI().session_folder(stopped("web", "s-1", host="lab", record={"directory": bad})) is None
    run = backend.Instance("run", "run:x", "x", run="x", state="running", record={"directory": "/state/runs/x"})
    assert backend.SandboxAI().session_folder(run) is None, "only a kept start has a session folder"


def entries_of(window, instance):
    page = window.sandboxes
    page.folders_known[instance.key] = (backend.time.monotonic(), [
        {"kind": "workspace", "path": "/srv/web", "why": None},
        {"kind": "home", "path": "/s/sessions/s-1/home", "why": None},
        {"kind": "run-dir", "path": "/s/sessions/s-1", "why": None}], None)
    return page.folders_group(instance).entries


def test_a_stopped_session_offers_its_folder_to_open_and_to_copy(window, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    instance = stopped("renamed", "s-1")
    window.sandboxes.instances[instance.key] = instance
    found = entries_of(window, instance)
    texts = [(e[0], e[1]) for e in found]
    assert ("Workspace: /srv/web", True) in texts and ("HOME: /s/sessions/s-1/home", True) in texts
    assert ("Session folder: /s/sessions/s-1", True) in texts
    copy = next(e for e in found if e[0] == "Copy session folder path")
    assert copy[1] is True
    copy[3]()
    assert QGuiApplication.clipboard().text() == str(tmp_path / "state" / "sandbox-ai" / "sessions" / "s-1")
    opened = []
    monkeypatch.setattr(window.sandboxes, "folder_request", lambda path, host="local": opened.append((host, path)))
    next(e for e in found if e[0].startswith("Session folder:"))[3]()
    assert opened == [("local", "/s/sessions/s-1")]


def test_a_session_on_a_host_shows_its_folder_and_copies_it(window, monkeypatch):  # noqa: F811
    instance = stopped("web", "s-1", host="lab", key="host:lab:s-1", record={"directory": "/h/state/sessions/s-1"})
    page = window.sandboxes
    page.folders_known[instance.key] = (backend.time.monotonic(), [
        {"kind": "workspace", "path": "/h/proj", "why": None}, {"kind": "home", "path": None, "why": "home-host"},
        {"kind": "run-dir", "path": None, "why": "run-dir-host"}], None)
    found = page.folders_group(instance).entries
    shown = next(e for e in found if e[0].startswith("Session folder:"))
    # (audit r3 A15: it was greyed - "On a host the Files page opens the folders it lists there" - though its path is
    # known: it opens on that host, as a log folder there does)
    assert shown[0] == "Session folder: /h/state/sessions/s-1" and shown[1] is True and shown[2] is None
    opened = []
    monkeypatch.setattr(page, "folder_request", lambda *a: opened.append(a))
    shown[3]()
    assert opened == [("/h/state/sessions/s-1", "lab", True)], "that host's folder, though no sandbox's own"
    run = backend.Instance("run", "host:lab:r-1", "r", run="r", state="running", host="lab", ident="r-1")
    page.folders_known[run.key] = (backend.time.monotonic(), [{"kind": "run-dir", "path": None, "why": "run-dir-host"}],
                                   None)
    assert [(e[0], e[1]) for e in page.folders_group(run).entries] == [("Run folder", False)]
    assert not [e for e in found if e[0] == "Copy session folder path"]  # (it is a path on THAT host: it says so)
    copy = next(e for e in found if e[0] == "Copy session folder path (on lab)")
    assert copy[1] is True
    copy[3]()
    assert QGuiApplication.clipboard().text() == "/h/state/sessions/s-1"


def test_the_folders_of_a_stopped_session_of_the_ended_rows_are_not_greyed(window, monkeypatch):  # noqa: F811
    page = window.sandboxes
    ended = stopped("web", "s-1", key="ended:local:s-1", record={"directory": "/s/sessions/s-1", "kind": "session"})
    asked = []
    monkeypatch.setattr(page, "read_folders", lambda i: asked.append(i.key))
    group = page.folders_group(ended)
    assert group.entries[0][:2] == ("Reading its folders…", False) and asked == ["ended:local:s-1"]
    a_run = backend.Instance("run", "ended:local:r-1", "r", state="stopped", ident="r-1",
                             record={"directory": "/state/runs/r-1"})
    group = page.folders_group(a_run)
    assert [(e[0], e[1]) for e in group.entries] == [("Its folders", False)], "a run keeps no folders of its own"


def test_the_row_and_the_details_say_the_session_folder(window, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    instance = stopped("renamed", "s-1")
    page = window.sandboxes
    page.instances[instance.key] = instance
    page.show_ended.setChecked(True)
    page.show_instances()
    folder = str(tmp_path / "state" / "sandbox-ai" / "sessions" / "s-1")
    assert any(folder in (page.start_row(i)["tip"] or "") for i in [instance])
    page.table.selectRow(ui.find_row(page.table, instance.key))
    page.selection_changed()
    assert folder in page.detail.text()


def test_the_menu_of_a_stopped_session_has_the_entries(window, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    instance = stopped("renamed", "s-1")
    page = window.sandboxes
    page.instances[instance.key] = instance
    page.show_ended.setChecked(True)
    page.show_instances()
    page.folders_known[instance.key] = (backend.time.monotonic(), [
        {"kind": "run-dir", "path": "/s/sessions/s-1", "why": None}], None)
    page.table.selectRow(ui.find_row(page.table, instance.key))
    page.update_buttons()
    menu = widgets.context_menu(page.table, page.table.menu_entries())
    try:
        look = next(a.menu() for a in menu.actions() if a.text() == "Look inside")
        files = next(a.menu() for a in look.actions() if a.text() == "Open in the file manager")
        assert [a.text() for a in files.actions()] == ["Session folder: /s/sessions/s-1", "Copy session folder path"]
    finally:
        menu.deleteLater()


def test_the_new_text_is_in_every_language():
    for text in ("Session folder", "Copy session folder path", "Session folder: {path}",
                 "Copy session folder path (on {host})"):
        for language in ("de", "fi", "pl"):
            assert i18n.text_in(language, text, path="x", host="lab") != text.replace("{path}", "x").replace("{host}", "lab"), \
                (language, text)
            assert "lab" in i18n.text_in(language, text, path="x", host="lab") or "{host}" not in text, (language, text)
