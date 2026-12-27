"""A host's project file written from here (0.2.87, remote parity): the Board's Apply and the Expert view's Save as
project configuration… with a host chosen write DIRECTORY/.sandbox-ai.json on that host (over its SFTP) and have that
host's sandbox-ai trust exactly those bytes (`wizard trust --digest`) - before, both were this machine only. The SFTP
root is a local folder here (files.Root); the host's commands are answered by the test. Offscreen."""
import hashlib
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, board_view as BV, files, host_project, project_store, widgets  # noqa: E402

from test_board_review2 import HOSTS, end_page, isolated, make_page  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")
DOCUMENT = {"version": 1, "agent": "claude", "options": ["--allow-pypi"]}


@pytest.fixture
def far(tmp_path, monkeypatch):
    """A backend whose host "lab" keeps its files under tmp_path/lab and trusts what `wizard trust --digest` names."""
    isolated(tmp_path, monkeypatch)
    sai = backend.SandboxAI()
    sai.root, sai.trusted, sai.refuse, sai.ran = tmp_path / "lab", {}, None, []
    (sai.root / "proj").mkdir(parents=True)
    sai.folder = str(sai.root / "proj")
    monkeypatch.setattr(sai, "hosts_supported", lambda: True)
    monkeypatch.setattr(sai, "host_entries", lambda: [dict(h) for h in HOSTS])
    monkeypatch.setattr(sai, "require_options", lambda *a, **k: None)
    monkeypatch.setattr(project_store.ProjectStore, "open",
                        lambda self: setattr(self, "root", self.root or files.Root(self.folder)) or self.root)

    def host_run(name, *args, **kw):
        sai.ran.append((name, *args))
        if args[:2] == ("wizard", "trust") and "--show" in args:
            path = args[-1]
            try:
                data = open(path, "rb").read()
            except OSError as exc:
                return 0, json.dumps({"path": path, "digest": None, "document": None, "trusted": False,
                                      "trusted_digest": sai.trusted.get(path), "error": str(exc)}), ""
            digest = hashlib.sha256(data).hexdigest()
            return 0, json.dumps({"path": path, "digest": digest, "document": json.loads(data),
                                  "trusted": sai.trusted.get(path) == digest,
                                  "trusted_digest": sai.trusted.get(path)}), ""
        if args[:2] == ("wizard", "trust"):
            if sai.refuse:
                return 1, "", sai.refuse
            digest, path = args[2].partition("=")[2], args[-1]
            if hashlib.sha256(open(path, "rb").read()).hexdigest() != digest:
                return 1, "", "changed since it was shown"
            sai.trusted[path] = digest
            return 0, "", ""
        if args[:2] == ("defaults", "show"):
            return 0, json.dumps({"values": {}}), ""
        return 255, "", "ssh: no answer"
    monkeypatch.setattr(sai, "host_run", host_run)
    return sai


def test_the_file_is_written_on_the_host_and_exactly_it_trusted(far):
    path = host_project.write(far, "lab", far.folder, DOCUMENT)
    data = open(path, "rb").read()
    assert path == far.folder + "/.sandbox-ai.json" and json.loads(data) == DOCUMENT
    assert far.trusted[path] == hashlib.sha256(data).hexdigest()
    assert host_project.read(far, "lab", far.folder) == DOCUMENT
    changed = {**DOCUMENT, "options": []}
    host_project.write(far, "lab", far.folder, changed)  # (over the file that is there)
    assert json.loads(open(path, "rb").read()) == changed and far.trusted[path] != hashlib.sha256(data).hexdigest()
    assert host_project.read(far, "lab", far.folder + "/none") is None


def test_a_file_the_host_does_not_trust_is_said_as_written_not_trusted(far):
    far.refuse = "error: unknown option --nope"
    with pytest.raises(backend.WrittenNotTrusted, match="unknown option"):
        host_project.write(far, "lab", far.folder, DOCUMENT)
    assert os.path.exists(far.folder + "/.sandbox-ai.json") and not far.trusted


def test_it_is_asked_first_and_nothing_is_written_after_a_no(far, qapp, wait, monkeypatch):
    parent, got, asked = QtWidgets.QWidget(), [], []
    monkeypatch.setattr(host_project, "ask_first", lambda *a, **k: asked.append((a[3], k.get("details"))) or False)
    host_project.ask_and_write(parent, far, "lab", far.folder, DOCUMENT, "Write it?", done=got.append)
    assert wait(lambda: got == [None]) and not os.path.exists(far.folder + "/.sandbox-ai.json")
    assert "Write it?" in asked[0][0] and "lab" in asked[0][0] and "--allow-pypi" in str(asked[0])
    monkeypatch.setattr(host_project, "ask_first", lambda *a, **k: True)
    host_project.ask_and_write(parent, far, "lab", far.folder, DOCUMENT, "Write it?", done=got.append)
    assert wait(lambda: got[-1] == far.folder + "/.sandbox-ai.json")
    widgets.ThreadCall.wait_all(30)
    parent.deleteLater()


def test_the_boards_apply_writes_the_project_file_of_the_host_chosen(far, qapp, wait, monkeypatch):
    monkeypatch.setattr(BV, "REMOTE_CHECK_DELAY", 20)
    page = make_page(far, qapp, board_check_delay=20)
    try:
        assert page.host_choice.choose("lab")
        assert page.apply_button.isEnabled()
        page.add_node("workspace", path=far.folder)
        page.set_prop(page.board.first("network").id, "--allow-pypi", True)
        assert page.dirty() and page.apply()
        path = far.folder + "/.sandbox-ai.json"
        assert wait(lambda: path in far.trusted, 20), far.ran
        written = json.loads(open(path).read())
        assert "--allow-pypi" in written["options"] and wait(lambda: not page.dirty())
        assert not any(name.endswith(".json") for name in os.listdir(os.getcwd()))  # nothing of this machine
    finally:
        end_page(page)


def test_the_wizard_of_a_host_runs_there_in_a_terminal(far, qapp, monkeypatch):
    """P9: the New project wizard is this machine's; with a host chosen on the Board it offers that host's own wizard
    (`sandbox-ai wizard new` there, in a terminal tab) - before, only "Use the Board for a host"."""
    from sandbox_ai_app.wizard import SandboxWizard
    here = SandboxWizard(far)
    assert here.folder_page.there_button.isHidden()
    here.deleteLater()
    opened = []
    page = BV.BoardPage(far, lambda argv, title, **k: opened.append((argv, title)), lambda: {"guide_nodes": False})
    monkeypatch.setattr(far, "host_terminal", lambda host, *args: ["ssh", "-tt", host, "sandbox-ai", *args])
    wizard = SandboxWizard(far, parent=page, board_host="lab")
    wizard.terminal_wanted.connect(page.wizard_on_host)
    assert not wizard.folder_page.there_button.isHidden() and "lab" in wizard.folder_page.there_button.text()
    wizard.folder_page.there_button.click()
    assert opened == [(["ssh", "-tt", "lab", "sandbox-ai", "wizard", "new"], "sandbox-ai wizard new (lab)")]
    end_page(page)
