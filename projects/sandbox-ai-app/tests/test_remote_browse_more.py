"""The chooser of a path on a host, 0.2.90 (user 2026-12-28: "Ordner hinzufügen -> anderer Host -> warum gibt es da
keinen Dateibrowser für den Remote-Host? ... auch an anderen Stellen wo es fehlt"): hidden names on request, quiet
when it works; the folder of another machine (sshfs://) chosen from that machine's folders - a host of sandbox-ai as
sandbox-ai reaches it, any other machine as ssh does -; and the Add workspace dialog: what the run got already in a
list of its own that never grows the window, the path field never filled with one of them."""
from pathlib import Path
import sys

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import drafts, remote, remote_chooser as RC, remote_source, state, widgets  # noqa: E402

HERE = Path(__file__).resolve().parent
FAKE = [sys.executable, "-I", str(HERE / "fake_sftp_server.py")]
HOSTS = [{"name": "local", "kind": "local"}, {"name": "lab", "kind": "ssh", "ssh": "alice@lab.example", "port": 22}]


class Sai:
    def host_entries(self):
        return [dict(h) for h in HOSTS]

    def hosts_supported(self):
        return True


@pytest.fixture
def host(tmp_path, monkeypatch):
    home = tmp_path / "remote"
    (home / "proj").mkdir(parents=True)
    (home / ".config").mkdir()
    (home / "notes.txt").write_text("n")
    monkeypatch.setenv("FAKE_SFTP_HOME", str(home))
    monkeypatch.setattr(RC, "SSH", FAKE)
    monkeypatch.setattr(RC, "KNOWN_HOSTS", str(tmp_path / "known_hosts"))
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    monkeypatch.setattr(state, "run_dialog", lambda dialog: (_ for _ in ()).throw(AssertionError("local dialog")))
    return home.resolve()


def rows(dialog):
    return [dialog.list.item(r).text() for r in range(dialog.list.count())]


def test_hidden_names_only_when_asked_and_nothing_said_when_it_works(host, wait):
    dialog = RC.RemoteChooser(None, Sai(), "lab", "Folder")
    try:
        assert wait(lambda: dialog.folder and dialog.go_button.isEnabled(), 20), dialog.status.text()
        assert rows(dialog) == ["proj/"] and dialog.status.text() == "", "quiet when it works"
        dialog.hidden.setChecked(True)
        assert sorted(rows(dialog)) == [".config/", "proj/"], "shown without asking the host again"
        dialog.hidden.setChecked(False)
        assert rows(dialog) == ["proj/"]
        # a new folder: listed again with it selected - and no line that says it was made
        assert dialog.make_folder("made")
        assert wait(lambda: dialog.go_button.isEnabled() and "made/" in rows(dialog), 20), dialog.status.text()
        assert dialog.chosen() == str(host / "made") and dialog.status.text() == ""
    finally:
        dialog.disconnect_root()
        dialog.deleteLater()


def test_the_folder_of_another_machine_is_chosen_from_its_folders(host, monkeypatch, wait, tmp_path):
    """Add workspace › Other machine…: the machine named - a host of sandbox-ai (by its entry), or any machine ssh
    reaches (user@machine:port as typed) - is browsed; the folder chosen goes into "Folder there"."""
    monkeypatch.setattr(remote_source, "known_hosts", lambda: ["lab"])
    seen = []

    def run(dialog):
        seen.append(dialog)
        try:
            assert wait(lambda: dialog.folder and dialog.go_button.isEnabled(), 20), dialog.status.text()
            dialog.list.setCurrentItem(dialog.list.item(0))
            return dialog.chosen()
        finally:
            dialog.disconnect_root()
    monkeypatch.setattr(RC, "run_dialog", run)
    monkeypatch.setattr(RC, "find_sai", lambda widget: Sai())
    dialog = remote_source.RemoteSourceDialog(None)
    try:
        assert dialog.browse() == "" and not dialog.problem.isHidden(), "no machine yet: said, nothing opened"
        dialog.host.setCurrentText("lab")
        assert dialog.browse() == str(host / "proj") and dialog.path.text() == str(host / "proj")
        assert seen[-1].target.host == "lab.example" and seen[-1].given_target is None, "a host of sandbox-ai"
        assert dialog.source() == f"sshfs://lab{host / 'proj'}"
        dialog.host.setCurrentText("build1")
        dialog.user.setText("dev")
        dialog.port.setValue(2222)
        assert dialog.browse() == str(host / "proj")
        target = seen[-1].target
        assert (target.host, target.user, target.port) == ("build1", "dev", 2222), "as typed: ssh reaches it"
        assert dialog.source() == f"sshfs://dev@build1:2222{host / 'proj'}"
    finally:
        dialog.deleteLater()


def test_add_workspace_lists_what_it_has_in_a_list_that_scrolls_and_never_offers_it_again(qapp):
    from sandbox_ai_app import ui
    key = ("workspace", "ct1", "web")
    added = [{"host": f"/srv/data{n}", "sandbox": f"/workspaces/data{n}", "mode": "ro", "source": "added"}
             for n in range(12)]
    drafts.DRAFTS[key] = {"path": "/srv/data3", "name": "", "read_only": False}
    dialog = ui.WorkspaceDialog(None, "web", host="ct1", added=added, draft=key)
    try:
        assert dialog.given.count() == 12 and "/workspaces/data11" in dialog.given.text()
        assert not dialog.given_heading.isHidden() and dialog.given_heading.text() == "Already added"
        row = max(dialog.given.sizeHintForRow(0), dialog.given.fontMetrics().height() + 4)
        assert dialog.given.height() <= row * 5 + 2 * dialog.given.frameWidth() + 2, "about five rows at most"
        assert dialog.given.maximumHeight() == dialog.given.minimumHeight(), "fixed: the window does not grow"
        assert dialog.directory() == "", "a folder the run has already is never offered again (nor its draft)"
        assert key not in drafts.DRAFTS
        dialog.adjustSize()
        few = ui.WorkspaceDialog(None, "web", host="ct1", added=added[:2])
        few.adjustSize()
        assert abs(dialog.sizeHint().height() - few.sizeHint().height()) <= row * 3, "12 entries: no taller window"
        few.deleteLater()
    finally:
        dialog.deleteLater()
    none = ui.WorkspaceDialog(None, "web", host="ct1")
    assert none.given.isHidden() and none.given_heading.isHidden()
    none.deleteLater()
    drafts.DRAFTS.clear()


def test_a_folder_added_drops_its_draft_and_the_field_is_empty_next_time(qapp, monkeypatch):
    """The path of a folder that was added (sent and taken) is no draft: the next Add workspace… starts empty - also
    after an add with a warning (a folder chosen with a risk)."""
    from sandbox_ai_app import ui, ui_sessions_live
    key = ("workspace", "ct1", "web")
    monkeypatch.setattr(ui_sessions_live, "warn", lambda *a, **k: None)

    class Page:
        def device_done(self, title, result, error, draft=None, host=None, again=None):
            return ui_sessions_live.SessionLiveMixin.device_done(self, title, result, error, draft=draft, host=host,
                                                                  again=again)

        def __getattr__(self, name):  # (what device_done touches besides the draft: nothing to show here)
            return lambda *a, **k: None
    for said in ("", "sandbox-ai: WARNING: /srv/x is your HOME\n"):
        dialog = ui.WorkspaceDialog(None, "web", host="ct1", draft=key)
        dialog.edit.setText("/srv/x")
        dialog.accept()
        assert drafts.DRAFTS.get(key, {}).get("path") == "/srv/x", "kept until it was taken"
        ui_sessions_live.SessionLiveMixin.workspace_added(Page(), "Add workspace", (0, said, ""), None, draft=key)
        assert key not in drafts.DRAFTS, said
        again = ui.WorkspaceDialog(None, "web", host="ct1", draft=key)
        assert again.directory() == "", said
        for made in (dialog, again):
            made.deleteLater()
    drafts.DRAFTS.clear()


def test_the_other_path_fields_of_a_host_choose_from_that_hosts_folders(qapp, monkeypatch):
    """Every field that names a path on a host offers its chooser on that host (remote_chooser.choose: this machine's
    file dialog here, the host's folders over SSH there): the MCP server's /work of a running start, an LLM server's
    CA, a Git login's token file, a session import's mapped folders, and the start's host passed on."""
    from sandbox_ai_app import credentials_page, llm_page, mcp_fields, session_state_dialogs, ui
    asked = []

    def choose(parent, host, title, mode="folder", key="folder", start="", sai=None, name_filter="", target=None):
        asked.append((host, mode))
        return "/srv/chosen" if mode == "folder" else "/srv/chosen.pem"
    monkeypatch.setattr(RC, "choose", choose)
    row = mcp_fields.WorkFolderRow("/old:ro")
    row.set_host("ct1")
    assert row.browse() == "/srv/chosen" and row.value() == "/srv/chosen:ro" and asked[-1] == ("ct1", "folder")
    live = ui.LiveMcpDialog(None, "web", host="ct1", servers=[("fetch", "defined")])
    assert live.folder.host == "ct1"
    dialog = llm_page.LlmDialog(None, "ct1", remote=True, host="ct1")
    assert dialog.choose_ca() == "/srv/chosen.pem" and dialog.ca.text() == "/srv/chosen.pem"
    assert asked[-1] == ("ct1", "file")
    login = credentials_page.OtherLoginDialog(None, host="ct1")
    login.kind.setCurrentIndex(login.kind.findData("file"))
    assert not login.ref_browse.isHidden() or not login.isVisible()
    assert login.choose_file() == "/srv/chosen.pem" and asked[-1] == ("ct1", "file")

    class Sai:
        def host_entries(self):
            return HOSTS
    imported = session_state_dialogs.ImportDialog(None, Sai())
    imported.host_changed("lab")  # (where it becomes a session: the host chosen above)
    imported.maps.setPlainText("/there=")
    cursor = imported.maps.textCursor()
    cursor.movePosition(cursor.MoveOperation.End)
    imported.maps.setTextCursor(cursor)
    assert imported.choose_here() == "/srv/chosen" and imported.maps.toPlainText() == "/there=/srv/chosen"
    assert asked[-1] == ("lab", "folder")
    for made in (row, live, dialog, login, imported):
        made.deleteLater()
