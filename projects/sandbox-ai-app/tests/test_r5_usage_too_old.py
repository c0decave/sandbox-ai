"""A sandbox-ai that answers with its usage does not know what the app asked: said as too old, with its update, for
this machine as for a host, in every view (dead-end audit r5 S4, S5).

S4: this machine's launcher older than the app answered `sandbox-ai: unknown command 'X'; see sandbox-ai --help`
(status 2) and the app showed it in plain boxes with OK only - only a host's answer was read (SandboxAI.host_run).
S5: three views of a host still showed "sandbox-ai: error: argument command: invalid choice: 'workspace'": their
backend methods keep the LAST line of what was said, and the too-old words stood on the first.

Now SandboxAI.call reads this machine's answer (usage_here), host_run a host's (usage_clean), and what they return is
ONE line - whatever part of it a consumer keeps (its first or last line, its first 300 or last 500 characters) is
recognised (backend.too_old_said) and names the right machine. The scan at the end keeps the funnel closed: no
module runs a launcher command past call() / host_run()."""
import ast
from pathlib import Path

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QPushButton  # noqa: E402

from sandbox_ai_app import backend, i18n, update_offer, widgets  # noqa: E402
from test_prompts_page import env  # noqa: E402,F401

APP = Path(backend.__file__).parent
UNKNOWN = "sandbox-ai: unknown command '{command}'; see sandbox-ai --help\n"  # (the launcher's main, status 2)
USAGE = ("usage: sandbox-ai [-h] [--version] COMMAND ...\nsandbox-ai: error: argument command: invalid choice: "
         "'{command}' (choose from 'claude', 'codex', 'list', 'hosts', 'images')\n")
OPTION = "usage: sandbox-ai {command} [-h]\nsandbox-ai {command}: error: unrecognized arguments: --json\n"
CUTS = {"whole": lambda text: text, "its last line": lambda text: text.strip().splitlines()[-1],
        "its first line": lambda text: text.strip().splitlines()[0], "its first 300": lambda text: text.strip()[:300],
        "its last 500": lambda text: text.strip()[-500:]}


def where(args):
    if args[:2] == ("hosts", "run") and len(args) > 3:
        return args[2], tuple(args[4:] if args[3] == "--" else args[3:])
    return "local", tuple(args)


@pytest.fixture
def sai(env, monkeypatch):  # noqa: F811
    """A SandboxAI below whose call() the launcher is faked: sai.old (a set of machines) answer every command with
    sai.answer, as the real launcher does (status 2)."""
    one = backend.SandboxAI()
    one.asked, one.old, one.answer = [], {"local", "h1"}, UNKNOWN
    monkeypatch.setattr(one, "host_entries", lambda: [{"name": "local", "kind": "local"},
                                                      {"name": "h1", "kind": "ssh", "ssh": "admin@192.0.2.10"}])

    def fake(*args, timeout=120, input=None, argv=None, limit=None):
        host, words = where(args)
        one.asked.append((host, words))
        if host in one.old and words[:2] != ("hosts", "update"):
            return 2, "", one.answer.format(command=words[0])
        return 0, "[]", ""
    monkeypatch.setattr(one, "_call", fake)
    monkeypatch.setattr(backend, "TOO_OLD_SAID", {})
    return one


@pytest.mark.parametrize("cut", list(CUTS))
@pytest.mark.parametrize("answer", [UNKNOWN, USAGE, OPTION], ids=["unknown-command", "invalid-choice", "option"])
@pytest.mark.parametrize("host", ["local", "h1"])
def test_a_usage_answer_is_too_old_whatever_part_of_it_is_kept(sai, host, answer, cut):
    sai.answer = answer
    status, _out, err = sai.host_run(host, "workspace", "review", "--all", "--json")
    kept = CUTS[cut](err)
    assert status == 2 and "usage:" not in err and "choose from" not in err and "see sandbox-ai --help" not in kept
    assert backend.too_old_said(kept) is not None, kept
    assert backend.too_old_said(kept)[0] == host, kept
    assert kept.startswith("This machine's sandbox-ai") == (host == "local") or cut == "its last 500"
    assert "`sandbox-ai workspace review`" in kept


def test_this_machines_own_command_past_host_run_is_read_too(sai):
    status, _out, err = sai.call("team", "list")
    assert status == 2 and backend.too_old_said(err) == ("local", False)
    assert err.startswith("This machine's sandbox-ai does not know `sandbox-ai team list` yet")
    assert "unknown command 'team'" in err, "what it said, short: the callers that read it still can"


def test_a_usage_error_that_is_no_missing_command_stays_as_it_is(sai):
    sai.answer = "usage: sandbox-ai x\nsandbox-ai x: error: argument --memory: invalid choice: 'lots' (choose from …)\n"
    assert sai.call("x", "--memory", "lots")[2] == sai.answer, "a value this machine's sandbox-ai refuses: its words"
    sai.answer = "sandbox-ai x: error: the following arguments are required: NAME\n"
    assert sai.call("x")[2] == sai.answer
    sai.answer, sai.old = "nothing of the kind", {"local"}
    assert sai.call("x")[2] == "nothing of the kind"


@pytest.mark.parametrize("language", ["en", "de", "pl", "fi"])
def test_this_machines_words_are_recognised_in_every_language(sai, language):
    i18n.set_language(language)
    try:
        err = sai.call("team", "list")[2]
        assert backend.too_old_said("x: " + err) == ("local", False)
    finally:
        i18n.set_language("en")


# -- the views the audit saw ---------------------------------------------------------------------------------------------

def shown_fix(view, qapp):
    for _ in range(4):
        qapp.processEvents()
    return [button for button in view.findChildren(QPushButton) if button.objectName() == "update_button"
            and button.isVisibleTo(view)]


def views(sai):
    from sandbox_ai_app import session_logins_view, trust_views
    return {"workspace review": lambda: trust_views.WorkspaceReviewView(sai),
            "MCP tool pins": lambda: trust_views.McpPinsView(sai),
            "agent logins": lambda: session_logins_view.SessionLoginsBox(sai)}


@pytest.mark.parametrize("host", ["local", "h1"])
@pytest.mark.parametrize("name", ["workspace review", "MCP tool pins", "agent logins"])
@pytest.mark.parametrize("answer", [UNKNOWN, USAGE], ids=["unknown-command", "invalid-choice"])
def test_the_view_says_too_old_and_updates_the_right_machine(sai, qapp, monkeypatch, name, host, answer):
    sai.answer = answer
    monkeypatch.setattr(widgets, "background", lambda function, *args, done=None, **kw: done(*outcome(function, args)))
    for module in ("trust_views", "session_logins_view"):
        monkeypatch.setattr(f"sandbox_ai_app.{module}.background", widgets.background, raising=False)
    view = views(sai)[name]()
    view.host = host
    view.resize(900, 400)
    view.show()
    try:
        view.refresh()
        labels = [label.text() for label in view.findChildren(widgets.NoticeLabel) if label.text()]
        said = "\n".join(labels)
        assert "invalid choice" not in said.split("(")[0] and "usage:" not in said, said
        assert ("does not know" in said), said
        buttons = shown_fix(view, qapp)
        assert [b.text() for b in buttons] == ["Update sandbox-ai" if host == "local" else "Update sandbox-ai on h1"]
        updated = []
        monkeypatch.setattr(update_offer, "run", lambda parent, sai_, host_, then=None, from_here=False:
                            updated.append(host_) or sai.old.clear() or (then() if then else None))
        before = len(sai.asked)
        QTest.mouseClick(buttons[0], Qt.MouseButton.LeftButton)
        assert updated == [host] and len(sai.asked) > before, "updated there, then read again"
        assert shown_fix(view, qapp) == []
    finally:
        view.close()
        view.deleteLater()
        qapp.processEvents()


def outcome(function, args):
    try:
        return function(*args), None
    except Exception as exc:  # noqa: BLE001
        return None, exc


# -- the funnel stays closed ---------------------------------------------------------------------------------------------

def test_no_module_runs_a_launcher_command_past_call_or_host_run():
    """host_run_raw (a host's answer as ssh said it) and _call (the process itself) are the backend's own: whoever
    calls them elsewhere shows a usage answer raw again."""
    found = []
    for path in sorted(APP.glob("*.py")):
        if path.name.startswith("backend_0"):
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Attribute) and node.attr in ("host_run_raw", "_call"):
                found.append(f"{path.name}:{node.lineno}: {node.attr}")
    allowed = {"widgets_03_asking_background.py"}  # (ThreadCall._call: a thread's call, no launcher command)
    assert [entry for entry in found if entry.split(":")[0] not in allowed] == []
    backend_source = "".join(path.read_text(encoding="utf-8") for path in sorted(APP.glob("backend_0*.py")))
    assert backend_source.count("self.host_run_raw(") == 1, "host_run alone reads a host's raw answer"
    assert backend_source.count("self._call(") == 1, "call alone runs the process"
