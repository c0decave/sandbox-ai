"""The ways to the project file's editor (project_editor.py) and what follows a save: a Terminals tab's and a Sessions row's
right click, a tab of the window, the File manager (a folder, a .sandbox-ai.json, the folder shown, Ctrl+Shift+J), a
session on another host (read and written over SFTP, trusted through that host's sandbox-ai), and the one bar after a save
- Restart now with this file, Start it now, Reload the rules, Review and trust…, or what a new start does."""
import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QKeySequence  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from sandbox_ai_app import backend, files, project_editor as PE, remote, widgets  # noqa: E402

from test_files_page import select, settle, setup  # noqa: E402,F401
from test_files_remote import FAKE, served  # noqa: E402,F401
from test_project_editor import GOOD, close, make, typed, write  # noqa: E402,F401
from test_projects import env, window  # noqa: E402,F401 - shared fixtures
from test_ui import env as _env  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


def session(window, workspace, name="web", state="running", host="local", record=None):
    instance = backend.Instance("session", f"{host}:{name}", name, run="claude-abc" if state == "running" else None,
                                state=state, agent="claude", session=name, host=host,
                                record={"workspace": str(workspace), **(record or {})}, project=str(workspace))
    window.sandboxes.instances[instance.key] = instance
    return instance


def entry_texts(menu):
    return [text.strip() for text, _enabled in widgets.menu_entries(menu)]


# -- a start: where its project file is --

def test_the_project_file_of_a_start_is_the_one_its_run_read_else_the_one_in_its_workspace(tmp_path):
    plain = SimpleNamespace(record={"workspace": str(tmp_path)}, host="local", project="", key="local:a", kind="session")
    assert PE.start_place(plain) == ("local", str(tmp_path), PE.NAME)
    read = SimpleNamespace(record={"workspace": str(tmp_path), "project_file": {"path": "/srv/x/other.json", "sha256": "1"}},
                           host="lab", project="", key="lab:a", kind="session")
    assert PE.start_place(read) == ("lab", "/srv/x", "other.json"), "the file its run read, on its host"
    none = SimpleNamespace(record={"project_file": {"path": None}}, host="local", project="", key="local:b", kind="session")
    assert PE.start_place(none)[1] is None and "no project folder" in PE.why_not(none)
    assert PE.why_not(None) and "Select" in PE.why_not(None)
    ended = SimpleNamespace(record={}, host="local", project="/x", key="ended:1", kind="session")
    assert "ended" in PE.why_not(ended)


# -- the entries --

def test_a_tab_a_sessions_row_and_the_menu_reach_the_editor(env, window, tmp_path, monkeypatch):  # noqa: F811
    workspace = tmp_path / "ws"
    workspace.mkdir()
    instance = session(window, workspace)
    opened = []
    monkeypatch.setattr(window, "open_project_editor", lambda found: opened.append(found.key))
    window.show_page("terminals")
    terminals = window.built("terminals")
    terminals.project_file_request = window.open_project_editor
    text, enabled, _why, callback = terminals.project_file_entry(instance)
    assert text == "Edit project file (.sandbox-ai.json)…" and enabled
    callback()
    page = window.sandboxes
    page.project_file_request = window.open_project_editor
    text, enabled, _why, callback, _tip = page.project_file_entry(instance)
    assert text == "Edit project file (.sandbox-ai.json)…" and enabled
    callback()
    assert opened == [instance.key, instance.key]
    page.show_instances()
    page.table.selectRow(0)
    page.update_buttons()
    menu = widgets.context_menu(page.table, page.table.menu_entries())
    try:
        assert "Edit project file (.sandbox-ai.json)…" in entry_texts(menu), "Look inside › Edit project file…"
    finally:
        menu.deleteLater()
    # a tab of a start that ended, one that names no folder, and no window to open it: greyed with the reason
    gone = SimpleNamespace(record={}, host="local", project="", key="ended:1", kind="session")
    _text, enabled, why, _callback = terminals.project_file_entry(gone)
    assert not enabled and "ended" in why
    terminals.project_file_request = None
    assert not terminals.project_file_entry(instance)[1]


def test_the_windows_tab_menu_has_it_for_sessions(env, window, tmp_path, monkeypatch, wait):  # noqa: F811
    from test_projects import fake_session
    workspace = tmp_path / "ws"
    workspace.mkdir()
    fake_session(env, "work", workspace)
    from conftest import read_now
    read_now(window.sandboxes)
    window.fill_add_tab_menu()
    assert wait(lambda: window.project_bar.known.reading is None)
    window.fill_add_tab_menu(read=False)
    next(a for a in window.add_tab_menu.actions() if a.text().startswith("Session work")).trigger()
    index = window.tabs.find("session:work")
    actions = {key: (text, enabled, function) for key, text, enabled, function in window.tab_actions(index)}
    text, enabled, function = actions["project-file"]
    assert text == "Edit project file (.sandbox-ai.json)…" and enabled
    opened = []
    monkeypatch.setattr(window, "open_project_editor", lambda found: opened.append(found.key))
    function()
    assert opened == ["session:work"]


def test_opening_it_for_a_start_makes_one_window_per_file(env, window, tmp_path, wait):  # noqa: F811
    workspace = tmp_path / "ws"
    workspace.mkdir()
    write(workspace)
    instance = session(window, workspace)
    editor = window.open_project_editor(instance)
    try:
        assert wait(lambda: not editor.loading and editor.report is not None, 20)
        assert json.loads(editor.editor.toPlainText()) == GOOD and editor.instance is instance
        assert window.open_project_editor(instance) is editor, "raised, not another"
        assert editor.start_state() == "running"
    finally:
        close(editor)


# -- the file manager --

def menu_of(page, pane):
    return page.menu(pane, at_row=bool(pane.chosen()))


def action(menu, text):
    return next((a for a in menu.actions() if a.text() == text), None)


def test_the_file_managers_menu_has_it_for_a_folder_a_project_file_and_the_folder_shown(setup, wait):  # noqa: F811
    page, ws, host, _outside = setup
    (ws / PE.NAME).write_text(json.dumps(GOOD))
    pane = page.left
    settle(pane)
    label = "Edit project file (.sandbox-ai.json)…"
    # nothing chosen: the folder shown
    select(pane)
    entry = action(menu_of(page, pane), label)
    assert entry is not None and entry.isEnabled() and entry.shortcut().toString() == "Ctrl+Shift+J"
    # a .sandbox-ai.json
    select(pane, PE.NAME)
    assert action(menu_of(page, pane), label).isEnabled()
    # a folder
    select(pane, "sub")
    assert action(menu_of(page, pane), label).isEnabled()
    # another file, and several: greyed, with why
    select(pane, "a.txt")
    greyed = action(menu_of(page, pane), label)
    assert not greyed.isEnabled() and "Choose a folder or a .sandbox-ai.json" in greyed.toolTip()
    select(pane, "a.txt", "sub")
    assert "Choose one folder" in action(menu_of(page, pane), label).toolTip()


def test_it_opens_the_file_of_the_folder_chosen_the_one_chosen_or_the_one_shown(setup, wait):  # noqa: F811
    page, ws, host, _outside = setup
    (ws / PE.NAME).write_text(json.dumps(GOOD))
    (ws / "sub" / PE.NAME).write_text(json.dumps({**GOOD, "agent": "codex"}))
    pane = page.left
    settle(pane)
    windows = []
    try:
        select(pane, "sub")
        windows.append(page.edit_project_file(pane, pane.chosen()[0]))  # a folder: its file
        select(pane, PE.NAME)
        windows.append(page.edit_project_file(pane))  # the file chosen: the shown folder's
        select(pane)
        windows.append(page.edit_project_file(pane))  # nothing chosen: the shown folder's
        sub, own, shown = windows
        assert wait(lambda: all(not w.loading for w in windows), 20)
        assert json.loads(sub.editor.toPlainText())["agent"] == "codex" and sub.store.folder == str(ws / "sub")
        assert json.loads(own.editor.toPlainText())["agent"] == "claude" and own.store.folder == str(ws)
        assert own is shown, "one window per file"
        assert sub.store.host == "local" and sub.store.relative == "sub"
    finally:
        for window in windows:
            if window is not None:
                close(window)


def test_the_keyboard_opens_it_in_the_file_manager(setup, wait):  # noqa: F811
    page, ws, host, _outside = setup
    (ws / PE.NAME).write_text(json.dumps(GOOD))
    pane = page.left
    settle(pane)
    select(pane)
    page.activate(pane)
    page.show()
    pane.table.setFocus()
    shortcut = next(s for s in page.findChildren(__import__("PySide6.QtGui", fromlist=["QShortcut"]).QShortcut)
                    if s.key() == QKeySequence("Ctrl+Shift+J"))
    shortcut.activated.emit()
    editor = next(w for w in PE._windows.values() if w.store.folder == str(ws))
    try:
        assert wait(lambda: not editor.loading, 20)
        assert json.loads(editor.editor.toPlainText()) == GOOD
    finally:
        close(editor)


def test_a_folder_without_one_gets_a_skeleton_and_save_writes_it_through_the_pane(setup, wait):  # noqa: F811
    page, ws, host, _outside = setup
    pane = page.left
    settle(pane)
    select(pane, "sub")
    editor = page.edit_project_file(pane, pane.chosen()[0])
    try:
        assert wait(lambda: not editor.loading, 20)
        assert "no .sandbox-ai.json here yet" in editor.notice.text()
        assert editor.save() and wait(lambda: not editor.saving, 10)
        assert json.loads((ws / "sub" / PE.NAME).read_text())["version"] == 1
        assert not (ws / PE.NAME).exists()
    finally:
        close(editor)


def test_a_file_of_a_remote_system_is_read_and_written_over_sftp(served, wait):  # noqa: F811
    page, home, ws, host = served
    (home / PE.NAME).write_text(json.dumps(GOOD, indent=2) + "\n")
    pane = page.left
    settle(pane)
    editor = page.edit_project_file(pane)
    try:
        assert editor.store.host is None and editor.store.remote, "another system's files: nothing to trust there"
        assert wait(lambda: not editor.loading and editor.report is not None, 30), editor.notice.text()
        assert json.loads(editor.editor.toPlainText()) == GOOD
        assert editor.report["ok"], "checked with this machine's sandbox-ai, as a remote file (remote=True)"
        typed(editor, json.dumps({**GOOD, "keep": True}, indent=2) + "\n")
        assert editor.save() and wait(lambda: not editor.saving, 30), editor.notice.text()
        assert json.loads((home / PE.NAME).read_text())["keep"] is True
        assert "A new start in this folder reads it" in editor.after_text.text()
    finally:
        close(editor)


# -- a session on another host --

class HostSai:
    """What a host of sandbox-ai answers about trust (the app asks `sandbox-ai wizard trust --show --json` there and
    trusts a digest with `wizard trust --digest`)."""

    def __init__(self, trusted_digest=None):
        self.trusted_digest, self.trusted_with, self.reloaded = trusted_digest, [], []
        self.base = backend.SandboxAI()
        self.launcher = self.base.launcher

    def projectfile(self):
        return self.base.projectfile()

    def host_project_show(self, host, path):
        data = (Path(path)).read_bytes() if Path(path).exists() else b""
        digest = hashlib.sha256(data).hexdigest()
        return {"path": path, "digest": digest, "document": None, "trusted": digest == self.trusted_digest,
                "trusted_digest": self.trusted_digest}

    def host_project_trust(self, host, path, digest, document=None):
        self.trusted_with.append((host, path, digest))
        return 0, "", ""

    def rules_reload(self, run, host):
        self.reloaded.append((host, run))
        return {"rules": []}


@pytest.fixture
def lab(tmp_path, monkeypatch):
    """The host "lab": its folder is reached over the fake SFTP server (as RemoteRoot opens it)."""
    from sandbox_ai_app import remote_chooser as RC
    home = tmp_path / "lab-home"
    home.mkdir()
    monkeypatch.setenv("FAKE_SFTP_HOME", str(home))
    monkeypatch.setattr(RC, "SSH", FAKE)
    monkeypatch.setattr(RC, "host_target", lambda sai, host: remote.Target.parse("alice@fake"))
    return home.resolve()


def test_a_session_on_another_host_is_read_and_written_there_and_trusted_through_that_host(lab, env, wait):  # noqa: F811
    project = lab / "proj"
    project.mkdir()
    path = write(project)
    sai = HostSai(trusted_digest=hashlib.sha256(path.read_bytes()).hexdigest())
    store = PE.ProjectStore(sai, "lab", str(project))
    editor = PE.ProjectEditor(None, sai, store, shown=f"lab: {project}/{PE.NAME}")
    editor.show()
    try:
        assert wait(lambda: not editor.loading and editor.report is not None, 30), editor.notice.text()
        assert editor.loaded.trusted is True and json.loads(editor.editor.toPlainText()) == GOOD
        typed(editor, json.dumps({**GOOD, "keep": True}, indent=2) + "\n")
        assert editor.save() and wait(lambda: not editor.saving, 30), editor.notice.text()
        written = (project / PE.NAME).read_bytes()
        assert json.loads(written)["keep"] is True
        assert sai.trusted_with == [("lab", str(project / PE.NAME), hashlib.sha256(written).hexdigest())], \
            "exactly the bytes written are trusted on that host"
        assert "trusted as it was before" in editor.after_text.text()
    finally:
        close(editor)


def test_a_file_not_trusted_on_that_host_is_saved_and_left_untrusted(lab, env, wait):  # noqa: F811
    project = lab / "proj"
    project.mkdir()
    write(project)
    sai = HostSai(trusted_digest=None)
    editor = PE.ProjectEditor(None, sai, PE.ProjectStore(sai, "lab", str(project)), shown="x")
    editor.show()
    try:
        assert wait(lambda: not editor.loading and editor.report is not None, 30)
        assert editor.loaded.trusted is False
        typed(editor, json.dumps({**GOOD, "keep": True}, indent=2) + "\n")
        assert editor.save() and wait(lambda: not editor.saving, 30)
        assert sai.trusted_with == [] and editor.trust_button.isVisible()
    finally:
        close(editor)


# -- the bar after a save --

class Sandboxes:
    """The Sessions page as far as the editor uses it."""

    def __init__(self, instance):
        self.instances = {instance.key: instance} if instance is not None else {}
        self.resumed, self.restarts = [], []

    def start_host(self, instance):
        return instance.host, instance.session or instance.name

    def target_of(self, instance):
        return ("local", instance.run) if instance.run and instance.state in ("running", "paused") else None

    def session(self, action_name, instance):
        self.resumed.append((action_name, instance.key))


def instance_for(tmp_path, kind="session", state="running"):
    return backend.Instance(kind, f"local:web", "web", run="claude-abc" if state != "stopped" else None, state=state,
                            agent="claude", session="web", host="local", record={"workspace": str(tmp_path)},
                            project=str(tmp_path))


def saved_editor(sai, tmp_path, wait, instance, trust=True, change=None):
    path = write(tmp_path)
    if trust:
        sai.launcher.trust_config(path)
    main = SimpleNamespace(sandboxes=Sandboxes(instance), sai=sai)
    editor = make(sai, tmp_path, wait, instance=instance, main=main)
    typed(editor, json.dumps({**GOOD, **(change or {"keep": True})}, indent=2) + "\n")
    assert editor.save() and wait(lambda: not editor.saving, 10)
    return editor, main


def test_after_a_save_a_running_session_is_offered_a_restart_with_the_file(sai_env, tmp_path, wait, monkeypatch):
    sai = sai_env
    instance = instance_for(tmp_path)
    editor, main = saved_editor(sai, tmp_path, wait, instance)
    asked = []
    from sandbox_ai_app import restart_question
    monkeypatch.setattr(restart_question, "restart_now",
                        lambda page, sai_, host, name, ask=None: asked.append((page, host, name)) or True)
    try:
        assert editor.after.isVisible() and editor.act_button.isVisible() and editor.act_button.isEnabled()
        assert editor.act_button.text() == "Restart now with this file"
        assert "The running session reads it at its next start" in editor.after_text.text()
        editor.act_button.click()
        assert asked == [(main.sandboxes, "local", "web")], "the Sessions page's own Restart, asked first there"
        assert not editor.after.isVisible()
    finally:
        close(editor)


def test_after_a_save_a_stopped_session_is_offered_a_start(sai_env, tmp_path, wait):
    sai = sai_env
    instance = instance_for(tmp_path, state="stopped")
    editor, main = saved_editor(sai, tmp_path, wait, instance)
    try:
        assert editor.act_button.text() == "Start it now" and editor.act_button.isVisible()
        editor.act_button.click()
        assert main.sandboxes.resumed == [("resume", instance.key)]
    finally:
        close(editor)


def test_after_a_save_a_one_off_start_and_no_start_say_what_a_new_start_does(sai_env, tmp_path, wait):
    sai = sai_env
    run = instance_for(tmp_path, kind="run")
    editor, _main = saved_editor(sai, tmp_path, wait, run)
    try:
        assert not editor.act_button.isVisible() and "keeps the file it started with" in editor.after_text.text()
    finally:
        close(editor)
    editor, _main = saved_editor(sai, tmp_path, wait, None)
    try:
        assert not editor.act_button.isVisible() and "A new start in this folder reads it" in editor.after_text.text()
    finally:
        close(editor)


def test_an_untrusted_file_offers_the_launchers_review_first_and_the_restart_waits_for_it(sai_env, tmp_path, wait,
                                                                                          monkeypatch):
    sai = sai_env
    instance = instance_for(tmp_path)
    editor, _main = saved_editor(sai, tmp_path, wait, instance, trust=False)
    from sandbox_ai_app import host_trust
    asked = []
    monkeypatch.setattr(host_trust, "review_and_trust", lambda parent, sai_, host, path, done=None, source=None, say_trusted=False:
                        asked.append((host, path)) or done(True, {}))
    try:
        assert editor.trust_button.isVisible() and not editor.act_button.isEnabled()
        assert "not trusted" in editor.after_text.text()
        editor.trust_button.click()
        assert asked == [("local", str(tmp_path / PE.NAME))], "the launcher's own question (host_trust), nothing of ours"
        assert editor.act_button.isEnabled() and not editor.trust_button.isVisible()
    finally:
        close(editor)


def test_a_changed_ruleset_offers_to_reload_the_rules_of_a_running_session(sai_env, tmp_path, wait, monkeypatch):
    sai = sai_env
    instance = instance_for(tmp_path)
    reloaded = []
    monkeypatch.setattr(sai, "rules_reload", lambda run, host: reloaded.append((host, run)) or {"rules": []})
    monkeypatch.setattr(widgets, "ask_first", lambda *a, **k: True)
    editor, _main = saved_editor(sai, tmp_path, wait, instance, change={"rules": {"version": 1, "rules": []}})
    try:
        assert editor.rules_button.isVisible()
        editor.rules_button.click()
        assert wait(lambda: reloaded, 10) and reloaded == [("local", "claude-abc")]
    finally:
        close(editor)
    editor, _main = saved_editor(sai, tmp_path, wait, instance, change={"keep": False})
    try:
        assert not editor.rules_button.isVisible(), "nothing about the rules changed"
    finally:
        close(editor)


@pytest.fixture
def sai_env(env):  # noqa: F811
    return backend.SandboxAI()
