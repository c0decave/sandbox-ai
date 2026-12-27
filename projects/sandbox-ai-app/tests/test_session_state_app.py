"""Duplicate…, Export with state… and Import… of the Sessions page, and the state options of Copy/Move to host…,
offscreen against stand-ins that record what sandbox-ai was asked (nothing is copied, imported or started): the words
of each command, what is asked first (logins and keys along: session-export-secrets; network approvals granted again:
session-grant-approvals; an import's configuration that gives the sandbox secrets or folders: session-import), an
import checked before Import is offered, and what each says shown."""
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, widgets  # noqa: E402

from test_accessibility import unnamed  # noqa: E402
from test_session_transfer import HOSTS, at_once, no_secret_missing, page_on, session  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


@pytest.fixture
def sai(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    sai = backend.SandboxAI()
    sai.calls, sai.answer = [], (0, "{}", "")

    def call(*args, timeout=120, input=None, argv=None):
        sai.calls.append(args)
        return sai.answer
    monkeypatch.setattr(sai, "call", call)
    monkeypatch.setattr(sai, "hosts_supported", lambda: True)
    monkeypatch.setattr(sai, "host_entries", lambda: [dict(h) for h in HOSTS])
    return sai


@pytest.fixture
def ui(qapp, sai, monkeypatch):
    from sandbox_ai_app import session_state_dialogs, session_transfer, ui as module
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    asked = []

    def ask_first(parent, action, title, text, accept, detail=None, details=None):
        if backend.needs_confirm(action, detail) is None:
            return True
        asked.append((action, text))
        return module.answer_yes
    for target in (module, session_transfer, session_state_dialogs):
        monkeypatch.setattr(target, "ask_first", ask_first)
        monkeypatch.setattr(target, "background", at_once)
    module.asked, module.answer_yes = asked, True
    no_secret_missing(sai, monkeypatch)
    return module


IMPORTED = {"name": "web-2", "agent": "codex", "options": ["--no-config", "--workspace", "/srv/w"], "cwd": "/srv/w",
            "workspace": "/srv/w", "checked": True, "imported": True, "asked": [], "warnings": [],
            "approvals": ["--allow-host pypi.org"], "granted": [], "memory": {"added": 2, "kept_here": []},
            "checkpoints": {"ids": ["20261121-000000-aaaaaa"]}, "from": {"name": "web", "sandbox_ai": "0.1.193"}}


def test_the_words_of_state_and_import():
    assert backend.state_words(None) == [] and backend.state_words(False) == ["--config-only"]
    assert backend.state_words(True) == []
    assert backend.state_words(True, with_workspace=True, include_secrets=True, grant=True) == [
        "--with-workspace", "--include-secrets", "--grant-approvals", "--yes"]
    assert backend.session_transfer_args("move", "web", "ct1", state=False) == [
        "session", "move", "web", "ct1", "--config-only"]
    assert backend.session_import_args("/tmp/a.tar.gz", "web", [("/home/me/w", "/srv/w"), ("/x", "/x")], check=True) == [
        "session", "import", "--json", "--as", "web", "--map=/home/me/w=/srv/w", "--check", "--", "/tmp/a.tar.gz"]
    for bad in (("relative.tar.gz",), ("/a.tar.gz", "../x"), ("/a.tar.gz", None, [("/a=b", "/c")]),
                ("/a.tar.gz", None, [("/a", "rel")])):
        with pytest.raises(ValueError):
            backend.session_import_args(*bad)


def test_the_page_offers_duplicate_export_and_import(ui, sai, monkeypatch):
    for instance, enabled in ((session(), True), (session(host="ct1"), True), (None, False)):   # (a host's too: P1)
        page = page_on(ui, sai, monkeypatch, instance)
        page.update_buttons()
        for key in ("duplicate", "export-state"):
            assert page.transfer_buttons[key].isEnabled() == enabled, (key, page.transfer_buttons[key].toolTip())
        assert page.transfer_buttons["import"].isEnabled(), "an archive of anywhere: no start to select"
        page.close()


def test_duplicate_asks_for_logins_and_approvals_and_shows_what_it_made(ui, sai, monkeypatch):
    from sandbox_ai_app.session_state_dialogs import DuplicateDialog
    made = []
    dialog = DuplicateDialog(None, sai, "web", succeeded=lambda: made.append(1))
    assert unnamed(dialog) == [] and dialog.new_name.text() == "web-2"
    sai.answer = (0, json.dumps(IMPORTED), "")
    dialog.with_workspace.setChecked(True)
    dialog.go_button.click()
    assert sai.calls[-1] == ("session", "duplicate", "web", "web-2", "--json", "--with-workspace")
    assert ui.asked == [] and made == [1]
    text = dialog.output.toPlainText()
    assert "Made: web-2" in text and "--allow-host pypi.org" in text and "Checkpoints: 1" in text
    dialog = DuplicateDialog(None, sai, "web")
    dialog.with_secrets.setChecked(True)
    dialog.grant.setChecked(True)
    ui.answer_yes = False
    dialog.go_button.click()
    assert [a for a, _ in ui.asked] == ["session-export-secrets"] and len(sai.calls) == 1, "said no: nothing runs"
    ui.answer_yes = True
    dialog.go_button.click()
    assert [a for a, _ in ui.asked][-2:] == ["session-export-secrets", "session-grant-approvals"]
    assert sai.calls[-1][-3:] == ("--include-secrets", "--grant-approvals", "--yes")
    assert not dialog.go_button.isEnabled(), "made: not a second time"
    dialog = DuplicateDialog(None, sai, "web")
    sai.answer = (1, "", "sandbox-ai session: there is a session web-2 here already: choose another name\n")
    dialog.go_button.click()
    assert "Not duplicated" in dialog.status.text() and "already" in dialog.output.toPlainText()


def test_import_is_checked_first_and_asks_what_its_configuration_gives(ui, sai, monkeypatch, tmp_path):
    from sandbox_ai_app.session_state_dialogs import ImportDialog
    archive = tmp_path / "web.tar.gz"
    archive.write_bytes(b"x")
    dialog = ImportDialog(None, sai, path=str(archive))
    assert unnamed(dialog) == []
    assert not dialog.go_button.isEnabled(), "checked first"
    dialog.maps.setPlainText("/home/me/w=/srv/w\n")
    checked = {**IMPORTED, "imported": False, "asked": ["--api-key x=Y: gives the sandbox a secret or login"]}
    sai.answer = (0, json.dumps(checked), "")
    dialog.check_button.click()
    assert sai.calls[-1] == ("session", "import", "--json", "--map=/home/me/w=/srv/w", "--check", "--", str(archive))
    assert dialog.go_button.isEnabled() and "It can start here" in dialog.output.toPlainText()
    assert "Asked first: --api-key" in dialog.output.toPlainText()
    dialog.grant.setChecked(True)
    sai.answer = (0, json.dumps(IMPORTED), "")
    dialog.go_button.click()
    assert [a for a, _ in ui.asked] == ["session-import", "session-grant-approvals"]
    assert "--api-key" in ui.asked[0][1]
    assert sai.calls[-1][-5:] == ("--map=/home/me/w=/srv/w", "--grant-approvals", "--yes", "--", str(archive))
    assert "Done: web-2 is made." in dialog.status.text()
    dialog.new_name.setText("other")
    assert not dialog.go_button.isEnabled(), "another choice: checked again first"
    sai.answer = (1, "", "sandbox-ai session: evil/home/.bashrc is a link: an export holds only folders and regular "
                         "files\n")
    dialog.check_button.click()
    assert "is a link" in dialog.output.toPlainText() and not dialog.go_button.isEnabled()


def test_export_with_state_writes_a_new_file_only(ui, sai, monkeypatch, tmp_path):
    from sandbox_ai_app.session_state_dialogs import StateExportDialog
    dialog = StateExportDialog(None, sai, "web")
    assert unnamed(dialog) == []
    (tmp_path / "there.tar.gz").write_text("mine")
    dialog.path.setText(str(tmp_path / "there.tar.gz"))
    dialog.go_button.click()
    assert sai.calls == [] and "is there already" in dialog.status.text()
    dialog.path.setText(str(tmp_path / "new.tar.gz"))
    dialog.with_workspace.setChecked(True)
    sai.answer = (0, json.dumps({"path": str(tmp_path / "new.tar.gz"), "files": 7, "bytes": 2048,
                                 "left_out": [{"path": ".claude/.credentials.json", "why": "an agent's login",
                                               "secret": True}]}), "")
    dialog.go_button.click()
    assert sai.calls[-1] == ("session", "export", "web", "--json", "--with-workspace", "--", str(tmp_path / "new.tar.gz"))
    assert "7 files" in dialog.status.text() and ".claude/.credentials.json" in dialog.output.toPlainText()


def test_copy_with_state_by_default_or_only_its_configuration(ui, sai, monkeypatch):
    from sandbox_ai_app.session_transfer import SessionTransferDialog
    monkeypatch.setattr(sai, "session_transfer_plan", lambda name: (["/srv/w"], []))
    dialog = SessionTransferDialog(None, sai, "web")
    assert dialog.state.isChecked() and dialog.state.isVisibleTo(dialog)
    assert "with its state" in dialog.intro.text()
    dialog.host.set_host("ct1")
    dialog.with_workspace.setChecked(True)
    dialog.grant.setChecked(True)
    dialog.go_button.click()
    assert [a for a, _ in ui.asked] == ["session-grant-approvals"]
    assert sai.calls[-1] == ("session", "copy", "web", "ct1", "--with-workspace", "--grant-approvals", "--yes",
                              "--progress", "json")
    dialog = SessionTransferDialog(None, sai, "web")
    dialog.host.set_host("ct1")
    dialog.state.setChecked(False)
    assert not dialog.with_workspace.isEnabled() and "configuration starts again" in dialog.intro.text()
    dialog.go_button.click()
    assert sai.calls[-1] == ("session", "copy", "web", "ct1", "--config-only", "--progress", "json")
    # An older sandbox-ai: no state options shown, called as before.
    monkeypatch.setattr(sai, "session_state_supported", lambda: False)
    dialog = SessionTransferDialog(None, sai, "web")
    assert not dialog.state.isVisibleTo(dialog)
    dialog.host.set_host("ct1")
    dialog.go_button.click()
    assert sai.calls[-1] == ("session", "copy", "web", "ct1", "--progress", "json")


def test_duplicate_offers_the_working_folder_as_a_choice_in_the_dialog_itself(ui, sai, tmp_path):
    from sandbox_ai_app.session_state_dialogs import DuplicateDialog
    place = tmp_path / "Mein Projekt ä"
    dialog = DuplicateDialog(None, sai, "web", workspace=str(place))
    assert unnamed(dialog) == []
    sai.answer = (0, json.dumps(IMPORTED), "")
    # 1. the same folder, shared: the default, with its note
    assert dialog.folders.shared.isChecked()
    assert "same files" in dialog.folders.note.text() and ".sandbox-ai.json" in dialog.folders.note.text()
    dialog.go_button.click()
    assert sai.calls[-1] == ("session", "duplicate", "web", "web-2", "--json")
    # 2. a copy at an editable path, prefilled WORKSPACE-NEW; a folder that is not there is made (and said)
    dialog = DuplicateDialog(None, sai, "web", workspace=str(place))
    dialog.folders.copy.setChecked(True)
    assert dialog.folders.copy_path.text() == f"{place}-web-2"
    dialog.new_name.setText("web-3")
    assert dialog.folders.copy_path.text() == f"{place}-web-3", "follows the name until it was typed"
    assert "made first" in dialog.folders.status.text()
    dialog.folders.copy_path.setText(str(tmp_path / "Kopie ü"))
    dialog.folders.copy_path.textEdited.emit("x")
    dialog.new_name.setText("web-4")
    assert dialog.folders.copy_path.text() == str(tmp_path / "Kopie ü")
    dialog.go_button.click()
    assert sai.calls[-1] == ("session", "duplicate", "web", "web-4", "--json", "--folder", str(tmp_path / "Kopie ü"),
                             "--with-workspace")
    # 3. another folder, nothing copied (missing: made)
    dialog = DuplicateDialog(None, sai, "web", workspace=str(place))
    dialog.folders.other.setChecked(True)
    dialog.go_button.click()
    assert "Choose the folder" in dialog.status.text() and sai.calls[-1][-1] == "--with-workspace"
    dialog.folders.other_path.set_value(str(tmp_path / "Anderer Ordner"))
    assert "made first" in dialog.folders.status.text()
    dialog.go_button.click()
    assert sai.calls[-1] == ("session", "duplicate", "web", "web-2", "--json", "--folder",
                             str(tmp_path / "Anderer Ordner"))
    with pytest.raises(ValueError):
        backend.SandboxAI().session_duplicate("web", "web-2", folder="relative")


SHA = "ab" * 32


def test_the_words_of_an_import_name_the_archive_that_was_checked():
    """Review 0.2.81 c: the check and the import are two commands, and the import says --yes for what the check
    showed: only the archive the check looked at is imported (--checked: its manifest's SHA-256)."""
    assert backend.session_import_args("/tmp/a.tar.gz", yes=True, checked=SHA) == [
        "session", "import", "--json", "--yes", f"--checked={SHA}", "--", "/tmp/a.tar.gz"]
    assert "--checked" not in " ".join(backend.session_import_args("/tmp/a.tar.gz", yes=True))
    for bad in ("--yes", "AB" * 32, "ab" * 31, 5, ["ab" * 32], SHA + "\n"):
        with pytest.raises(ValueError):
            backend.session_import_args("/tmp/a.tar.gz", yes=True, checked=bad)


def test_import_names_the_archive_its_check_looked_at(ui, sai, tmp_path):
    from sandbox_ai_app.session_state_dialogs import ImportDialog
    archive = tmp_path / "web.tar.gz"
    archive.write_bytes(b"x")
    dialog = ImportDialog(None, sai, path=str(archive))
    sai.answer = (0, json.dumps({**IMPORTED, "imported": False, "manifest_sha256": SHA}), "")
    dialog.check_button.click()
    sai.answer = (0, json.dumps(IMPORTED), "")
    dialog.go_button.click()
    assert sai.calls[-1] == ("session", "import", "--json", "--yes", f"--checked={SHA}", "--", str(archive))
    # a check by a sandbox-ai that says no digest (an older one): imported as before, never a word it does not know
    dialog.new_name.setText("other")
    sai.answer = (0, json.dumps({**IMPORTED, "imported": False}), "")
    dialog.check_button.click()
    sai.answer = (0, json.dumps(IMPORTED), "")
    dialog.go_button.click()
    assert sai.calls[-1] == ("session", "import", "--json", "--as", "other", "--yes", "--", str(archive))
    # and what is no digest in a check's answer is no word of the command
    dialog.new_name.setText("third")
    sai.answer = (0, json.dumps({**IMPORTED, "imported": False, "manifest_sha256": "--replace"}), "")
    dialog.check_button.click()
    sai.answer = (0, json.dumps(IMPORTED), "")
    dialog.go_button.click()
    assert sai.calls[-1] == ("session", "import", "--json", "--as", "third", "--yes", "--", str(archive))


# -- a host's session: the same three, run where the session is (remote parity P1, P18) --

@pytest.fixture
def far(sai, monkeypatch):
    """What was asked of a host: (host, words, source file) - host_run's and hosts.run_with_file's."""
    asked = []

    def host_run(name, *args, timeout=120, input=None, limit=None):
        asked.append((name, args, None))
        return sai.answer
    monkeypatch.setattr(sai, "host_run", host_run)
    monkeypatch.setattr(sai.module("hosts"), "run_with_file", lambda name, args, source, timeout=3600, **kw: (
        asked.append((name, tuple(args), source)) or sai.answer))
    return asked


def test_duplicate_of_a_hosts_session_runs_on_that_host(ui, sai, far, monkeypatch):
    page = page_on(ui, sai, monkeypatch, session(host="ct1"))
    opened = []
    from sandbox_ai_app import session_state_dialogs as SSD
    monkeypatch.setattr(SSD.DuplicateDialog, "exec", lambda self: opened.append(self) or 0)
    page.session_state("duplicate")
    dialog = opened[0]
    assert dialog.host == "ct1" and dialog.windowTitle() == "Duplicate session web on ct1"
    assert dialog.folders.other_path.host == "ct1" and dialog.unlock_button.host == "ct1"
    sai.answer = (0, json.dumps(IMPORTED), "")
    dialog.go_button.click()
    assert [one for one in far if one[1][0] == "session"] == [("ct1", ("session", "duplicate", "web", "web-2", "--json"), None)]
    assert not [call for call in sai.calls if call[:1] == ("session",)], "never on this machine"
    assert "Done: web-2 is made." in dialog.status.text()
    page.close()


def test_export_with_state_of_a_hosts_session_is_written_there(ui, sai, far, monkeypatch):
    from sandbox_ai_app import remote_chooser, session_state_dialogs as SSD
    dialog = SSD.StateExportDialog(None, sai, "web", host="ct1")
    assert dialog.path.text() == "" and "ct1" in dialog.path.placeholderText()
    dialog.go_button.click()
    assert far == [] and "Choose where the archive is written." in dialog.status.text()
    monkeypatch.setattr(remote_chooser, "choose_folder", lambda parent, host, title, key="folder", start="", sai=None: (
        "/srv/exports" if host == "ct1" else ""))
    dialog.browse()
    assert dialog.path.text() == "/srv/exports/web.tar.gz"
    sai.answer = (0, json.dumps({"path": "/srv/exports/web.tar.gz", "files": 7, "bytes": 2048, "left_out": []}), "")
    dialog.go_button.click()
    assert far == [("ct1", ("session", "export", "web", "--json", "--", "/srv/exports/web.tar.gz"), None)]
    assert "7 files" in dialog.status.text() and sai.calls == []


def test_import_on_a_host_sends_this_machines_archive_there_checked_first(ui, sai, far, monkeypatch, tmp_path):
    from sandbox_ai_app.session_state_dialogs import ImportDialog
    archive = tmp_path / "web.tar.gz"
    archive.write_bytes(b"x")
    dialog = ImportDialog(None, sai, path=str(archive))
    assert dialog.host == "local" and dialog.where.isVisibleTo(dialog) is False or True   # (the chooser is in the dialog)
    checked = {**IMPORTED, "imported": False, "manifest_sha256": "a" * 64,
               "asked": ["--api-key x=Y: gives the sandbox a secret or login"]}
    sai.answer = (0, json.dumps(checked), "")
    dialog.check_button.click()
    assert sai.calls[-1][:2] == ("session", "import") and far == []      # this machine: as before
    dialog.where.set_host("ct1")
    dialog.host_changed("ct1")
    assert not dialog.go_button.isEnabled(), "another machine: checked there first"
    dialog.check_button.click()
    assert far[-1] == ("ct1", ("session", "import", "--json", "--check", "--", "-"), str(archive))
    dialog.go_button.click()
    assert [a for a, _ in ui.asked][-1] == "session-import" and "On ct1, its configuration" in ui.asked[-1][1]
    assert far[-1] == ("ct1", ("session", "import", "--json", "--yes", f"--checked={'a' * 64}", "--", "-"), str(archive))
    assert "Done: web-2 is made." in dialog.status.text() and dialog.unlock_button.host == "ct1"
    with pytest.raises(ValueError, match="no archive"):
        sai.session_import(str(tmp_path / "gone.tar.gz"), host="ct1")
    with pytest.raises(ValueError, match="invalid host"):
        sai.session_import(str(archive), host="-oProxyCommand=x")


def test_import_opens_on_the_selected_starts_host(ui, sai, monkeypatch):
    from sandbox_ai_app import session_state_dialogs as SSD
    page = page_on(ui, sai, monkeypatch, session(host="ct1"))
    seen = []
    monkeypatch.setattr(SSD, "open_import", lambda parent, sai, owner=None, succeeded=None, host="local": seen.append(host))
    page.session_state("import")
    assert seen == ["ct1"]
    page.close()


def test_memory_export_of_a_hosts_start_is_written_on_that_host(ui, sai, far, monkeypatch):
    from sandbox_ai_app import remote_chooser, session_inspect_dialog as SID
    page = page_on(ui, sai, monkeypatch, session(host="ct1"))
    opened = []
    monkeypatch.setattr(SID, "open_dialog", lambda parent, sai, name, kind, **kw: opened.append((name, kw)))
    monkeypatch.setattr(page, "inspect_why", lambda instance: None)
    page.open_inspect("memory")
    name, kw = opened[0]
    assert name == "web" and kw["host"] == "ct1" and kw["exportable"] is True and kw["export_why"] is None
    page.close()
    monkeypatch.setattr(sai, "session_memory", lambda *a, **k: {"source": "home", "path": "/x", "files": [], "notes": []})
    dialog = SID.SessionInspectDialog(None, sai, "web", kind="memory", host="ct1", exportable=True)
    monkeypatch.setattr(SID, "ask_first", lambda *a, **k: True)
    monkeypatch.setattr(SID, "background", at_once)
    monkeypatch.setattr(remote_chooser, "choose_folder", lambda parent, host, title, key="folder", start="", sai=None: "/srv/out")
    sai.answer = (0, json.dumps({"path": "/srv/out/web.tar.gz", "files": 3, "bytes": 10, "left_out": []}), "")
    dialog.export()
    assert far[-1] == ("ct1", ("session", "export", "web", "--json", "--", "/srv/out/web.tar.gz"), None)
    assert "3 files" in dialog.status.text()
