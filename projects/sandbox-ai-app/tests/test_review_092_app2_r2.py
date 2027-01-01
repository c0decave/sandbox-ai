"""Review 0.2.92 (app2 r2): the Canaries tab's Resume… of a start that ended under a canary's pause, the file manager's
results that say a failure (the error first, in the error colour), and the search's pattern [!]...]."""
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import canaries_view, canary_pause, file_search, files, files_page, widgets  # noqa: E402
from sandbox_ai_app.canaries_view import CanariesView  # noqa: E402

# what `sandbox-ai canaries resume -- RUN` prints for a kept start that ended while a canary's pause was on it
# (canary.resume: starts.canary_ended - the mark is taken off, nothing runs; exit status 0)
ENDED = ("claude-1 has ended; the canary's pause is taken off it: sandbox-ai resume claude-1 starts it again\n")


class CanarySai:
    def __init__(self, answer):
        self.answer, self.resumed = answer, []

    def has_canary_log(self):
        return True

    def canary_log(self, run=None):
        return []

    def canary_runs(self, host, timeout=60):
        return [{"run": "claude-1", "status": "ended", "events": 1, "alerts": 1}]

    def canary_resume(self, host, run):
        self.resumed.append((host, run))
        return self.answer


class Instance:
    def __init__(self, name, run, host="local"):
        self.name, self.run, self.host, self.key, self.kind = name, run, host, f"{host}:{name}", "session"
        self.record = {"run": run, "state": "stopped", "paused_by": "canary"}
        self.state = "stopped"


class Sessions:
    def __init__(self):
        self.asked = []

    def session(self, action, instance=None):
        self.asked.append((action, instance.name))


class Window(QtWidgets.QWidget):
    """The main window's part the Canaries tab reaches: run_start, show_instance and the Sessions page."""

    def __init__(self, instance):
        super().__init__()
        self.instance, self.sandboxes, self.shown = instance, Sessions(), []

    def run_start(self, host, run, name):
        found = self.instance
        return found if found is not None and found.host == host and run in (found.run, found.name) else None

    def show_instance(self, key):
        self.shown.append(key)
        return True


def resumed_view(qapp, wait, monkeypatch, answer, instance=None):
    monkeypatch.setattr(canaries_view, "ask_first", lambda *a, **k: True)
    window = Window(instance)
    layout = QtWidgets.QVBoxLayout(window)
    view = CanariesView(CanarySai(answer))
    layout.addWidget(view)
    view.refresh()
    assert wait(lambda: view.run_box.count() == 1)
    view.resume()
    assert wait(lambda: view.sai.resumed and "Resuming" not in view.status.text()
                and view.status.text() not in ("", "Reading the canary log…"))
    assert wait(lambda: "claude-1" in view.status.text())
    return view, window


def test_resume_of_a_start_that_ended_under_the_pause_says_so_and_offers_its_start(qapp, wait, monkeypatch):
    """It said "claude-1 resumed. claude-1 has ended; the canary's pause is taken off it: sandbox-ai resume claude-1
    starts it again" - nothing was resumed, and the command to type had nothing to press."""
    instance = Instance("web", "claude-1")
    view, window = resumed_view(qapp, wait, monkeypatch, (0, ENDED, ""), instance)
    text = view.status.text()
    assert "resumed" not in text and "sandbox-ai resume" not in text, text
    assert "has ended" in text and "taken off" in text, text
    entry = view.status.__dict__.get("own_entry")
    assert entry is not None and entry[0] == "Start it again", entry
    canary_pause.STOPPED.add(("local", "web"))
    entry[1]()  # Start it again: the Sessions page's resume of that start (its row shown), never the canary asked again
    assert window.shown == [instance.key] and window.sandboxes.asked == [("resume", "web")]
    assert canary_pause.answered("local", "web") and ("local", "web") not in canary_pause.STOPPED


def test_start_it_again_of_a_start_not_listed_says_so(qapp, wait, monkeypatch):
    view, window = resumed_view(qapp, wait, monkeypatch, (0, ENDED, ""), None)
    view.status.__dict__["own_entry"][1]()
    assert "not listed in Sessions" in view.status.text() and window.sandboxes.asked == []


def test_a_resume_that_worked_is_said_as_before(qapp, wait, monkeypatch):
    view, _window = resumed_view(qapp, wait, monkeypatch, (0, "claude-1 continues (a canary had paused it)\n", ""))
    assert view.status.text().startswith("claude-1 resumed.") and view.status.__dict__.get("own_entry") is None


# -- the file manager: a result that holds a failure says it first, in the error colour --

class FakeSai:
    def __init__(self, roots):
        self.roots = roots

    def file_roots(self, extra=()):
        return [*self.roots, *((kind, label, os.path.realpath(path)) for kind, label, path in extra)]

    def host_statuses(self, refresh=False, cached=True):
        return {}


@pytest.fixture
def page(qapp, tmp_path, monkeypatch, wait):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    ws, host = tmp_path / "ws", tmp_path / "host"
    for path in (ws, host):
        path.mkdir()
    (ws / "a.txt").write_text("alpha")
    (ws / "b.txt").write_text("beta")
    page = files_page.FilesPage(FakeSai([("run", "claude-abc", str(ws.resolve()))]))
    assert wait(lambda: page.roots.count() > 0 and not page.roots_reading)
    page.right.go_path(str(host))
    assert wait(lambda: page.left.listing is None and page.right.listing is None)
    yield page, ws
    for root in list(page.remotes.values()):
        root.close()


def refuse(monkeypatch, method, name):
    original = getattr(files.Root, method)

    def refused(self, path, *args, **kwargs):
        if str(path).rsplit("/", 1)[-1] == name:
            raise OSError(13, "Permission denied")
        return original(self, path, *args, **kwargs)
    monkeypatch.setattr(files.Root, method, refused)


def test_a_delete_that_failed_for_an_item_says_the_failure_first_in_the_error_colour(page, monkeypatch, wait):
    """It said "1 file(s) and folder(s) deleted." first and the failure below it, in the plain colour."""
    page, ws = page
    refuse(monkeypatch, "delete_entry", "b.txt")
    widgets.select_keys(page.left.table, ["a.txt", "b.txt"])
    page.delete_selected(page.left)
    assert wait(lambda: not page.task.running and "deleted" in page.message.text())
    lines = page.message.text().splitlines()
    assert lines[0].startswith("b.txt:") and "Permission denied" in lines[0], lines
    assert "1 file(s) and folder(s) deleted." in lines
    assert page.message.property("role") == "notice-error"
    page.message.setText("Select files or folders first.")  # (the page's next line: the colour goes with the report)
    assert page.message.property("role") != "notice-error"


def test_a_change_of_permissions_that_failed_says_the_failure_first(page, monkeypatch, wait):
    page, ws = page
    refuse(monkeypatch, "chmod_entry", "a.txt")
    widgets.select_keys(page.left.table, ["a.txt", "b.txt"])
    page.chmod(page.left, page.left.chosen(), 0o600)
    assert wait(lambda: not page.task.running and "Permissions" in page.message.text())
    lines = page.message.text().splitlines()
    assert lines[0].startswith("a.txt:") and lines[1] == "Permissions of 1 item(s) changed.", lines
    assert page.message.property("role") == "notice-error"


def test_a_result_without_a_failure_stays_as_it_was(page, wait):
    page, ws = page
    widgets.select_keys(page.left.table, ["a.txt"])
    page.delete_selected(page.left)
    assert wait(lambda: not page.task.running and "deleted" in page.message.text())
    assert page.message.text().splitlines()[0] == "1 file(s) and folder(s) deleted."
    assert page.message.property("role") != "notice-error"


# -- the search: [!]...] is a class that leaves ] out (as fnmatch and the shells take it) --

@pytest.mark.parametrize("pattern,name,matches", [
    ("[!]]x", "ax", True), ("[!]]x", "]x", False), ("[]]x", "]x", True), ("[!]a]x", "bx", True),
    ("[!]a]x", "ax", False), ("a[!b]c", "axc", True), ("a[!b]c", "abc", False), ("[]a]", "a", True)])
def test_a_class_that_begins_with_a_bracket(pattern, name, matches):
    """[!]]x was "[^/]]x" (the ] closed the class): it matched neither ax nor ]x."""
    assert file_search.Matcher(pattern, case=True).match(name, name) is matches


# -- the sessions' logins: Remove the token from settings.json… whose agent was not started again --

SHADOW = {"variable": "CLAUDE_CODE_OAUTH_TOKEN", "file": "~/.claude/settings.json", "line": None, "real": True}
SESSIONS = {"sessions": [{"name": "l4mp3", "id": "l4mp3", "agent": "claude", "state": "running", "source": "host",
                          "login": True, "problem": None, "info": None, "shares_central": True, "shadows": [SHADOW]}],
            "central": {"claude": None}}
# what `login give l4mp3 --unshadow --yes --restart --json` answers when the agent's restart failed (session_login.unshadow:
# exit status 0, the token out of the file, its running agent still holding it)
NOT_RESTARTED = {"changed": ["~/.claude/settings.json"], "restart_needed": True, "restarted": False, "notes": [
    "its agent was not started again (files its agent reads at a start changed in the workspace: CLAUDE.md)",
    "its running claude still has it: start it again (sandbox-ai kits restart-agent l4mp3, its conversation continues; "
    "or sandbox-ai resume l4mp3 --restart)"]}


class LoginSai:
    agents = ("claude",)

    def __init__(self, answer):
        self.answer, self.calls = answer, []

    def session_logins(self, host="local"):
        import json
        self.calls.append(("session_logins", host))
        return json.loads(json.dumps(SESSIONS))

    def unshadow_session_login(self, host, name, agent):
        self.calls.append(("unshadow", host, name, agent))
        return self.answer

    def host_agent_restart(self, host, start, accept=False):
        self.calls.append(("restart-agent", host, start, accept))
        return {"message": "the agent of l4mp3 was started again", "restarted": True}


def unshadowed_view(qapp, wait, monkeypatch, answer):
    from sandbox_ai_app import session_logins_view as S
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    monkeypatch.setattr(S, "ask_first", lambda *a, **k: True)
    view = S.SessionLoginsBox(LoginSai(answer), use=lambda *a: None)
    view.set_host("ct1")
    assert wait(lambda: view.list.rowCount() == 1)
    view.list.selectRow(0)
    assert view.unshadow()
    # (the list read again after it, its answer shown: the result said then)
    assert wait(lambda: view.sai.calls.count(("session_logins", "ct1")) == 2 and view.kept is None)
    return view


def test_an_agent_not_started_again_after_the_token_is_taken_out_is_said_first_and_its_restart_offered(
        qapp, wait, monkeypatch):
    """Its words ("its agent was not started again ...: start it again (sandbox-ai kits restart-agent ...)") were in
    the message for a moment: the list's refresh right after said "1 sessions." instead."""
    view = unshadowed_view(qapp, wait, monkeypatch, NOT_RESTARTED)
    try:
        text = view.message.text()
        assert wait(lambda: view.message.text() == text)  # (the list read again: the result stays)
        lines = text.splitlines()
        assert "not started again" in lines[0] and "CLAUDE.md" in lines[0], lines
        assert "Taken out of the HOME of l4mp3." in text and "sandbox-ai kits restart-agent" not in text, text
        assert view.message.property("role") == "notice-error"
        entry = view.message.__dict__.get("own_entry")
        assert entry is not None and entry[0] == "Start the agent again", entry
        entry[1]()
        assert wait(lambda: ("restart-agent", "ct1", "l4mp3", False) in view.sai.calls)
        widgets.ThreadCall.wait_all(30)
    finally:
        view.deleteLater()


def test_a_token_taken_out_with_its_agent_started_again_is_said_after_the_refresh(qapp, wait, monkeypatch):
    view = unshadowed_view(qapp, wait, monkeypatch, {"changed": ["~/.claude/settings.json"], "restart_needed": True,
                                                       "restarted": True, "notes": []})
    try:
        assert view.message.text().startswith("Taken out of the HOME of l4mp3."), view.message.text()
        assert view.message.property("role") != "notice-error" and view.message.__dict__.get("own_entry") is None
        view.refresh()  # (a later read says the list again)
        assert wait(lambda: view.message.text() == "1 sessions.")
    finally:
        view.deleteLater()


# -- the Credentials page's Given to sandboxes: a run whose net show failed is said, never listed as given nothing --

class GivenSai:
    def __init__(self, show):
        self.show, self.ran = show, []

    def host_instances(self, host):
        import types
        return [types.SimpleNamespace(name=name, kind="session", state="running", agent="claude")
                for name in ("web", "api")]

    def host_run(self, host, *args, timeout=120, input=None):
        import json
        self.ran.append((host, *args))
        if args[:2] == ("net", "show"):
            return self.show(args[2])
        if args[:2] == ("secrets", "list"):
            return 0, json.dumps({"variables": []}), ""
        return 1, "", "unexpected"


def given_box(qapp, wait, show):
    from sandbox_ai_app.credentials_page import GivenBox
    box = GivenBox(GivenSai(show))
    box.set_host("ct1")
    assert wait(lambda: sum(1 for args in box.sai.ran if args[1:3] == ("secrets", "list")) == 2)
    widgets.ThreadCall.wait_all(30)
    for _ in range(20):
        QtWidgets.QApplication.processEvents()
    return box


def test_a_run_whose_givings_could_not_be_read_is_said_first(qapp, wait):
    """`net show web --json` failing (its supervisor does not answer) listed nothing for web and said nothing: the
    tab read as if web had been given nothing - or a key taken back."""
    import json
    shown = {"git": [], "api_keys": [{"name": "OR_KEY", "host": "openrouter.ai", "port": 443, "secret": "OR"}]}
    box = given_box(qapp, wait, lambda run: (1, "", "sandbox-ai net: the supervisor of web does not answer\n")
                    if run == "web" else (0, json.dumps(shown), ""))
    try:
        assert wait(lambda: "web" in box.message.text()), box.message.text()
        assert box.list.rowCount() == 1  # (api's key)
        text = box.message.text()
        assert text.splitlines()[0].startswith("Not read for web:") and "does not answer" in text, text
        assert box.message.property("role") == "notice-error"
    finally:
        box.deleteLater()


def test_a_run_that_ended_meanwhile_is_left_out_without_a_word(qapp, wait):
    box = given_box(qapp, wait, lambda run: (1, "", f"sandbox-ai net: no start named {run}; nothing runs (see "
                                                     "sandbox-ai list)\n"))
    try:
        assert wait(lambda: sum(1 for args in box.sai.ran if args[1:3] == ("net", "show")) == 2)
        widgets.ThreadCall.wait_all(30)
        QtWidgets.QApplication.processEvents()
        assert "Not read" not in box.message.text() and box.list.rowCount() == 0
    finally:
        box.deleteLater()
