"""A start that is paused, stopped, without its terminal or still starting is no dead end (round-3 audit A4, A5, the
leftovers R6, R13): the reason carries its fix (live_fixes.reason, stopped_reason: a str with what fixes it), and
whatever shows it - a button greyed with it (widgets.set_enabled), a context menu's entry, the security mode's menu,
"Go to Terminals" - asks once, does it on the start's host and goes on with the action.

The last test reads the app's texts: one that says "resume it first", "stop it and start it again" or the like must be
given to one of these, or be listed here with the reason why not."""
import ast
import json
from pathlib import Path

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtWidgets import QPushButton, QVBoxLayout, QWidget  # noqa: E402

from sandbox_ai_app import backend, live_fixes, restart_question, security_mode, widgets  # noqa: E402
from sandbox_ai_app.ui_sessions_data import attach_why_of  # noqa: E402

APP = Path(live_fixes.__file__).parent


class Sai:
    directory = "/nonexistent"

    def __init__(self):
        self.ran, self.answers = [], {}

    def secrets_unlock(self, *_):
        return 0, "", ""

    def host_run(self, host, *args, timeout=120, input=None, limit=None):
        self.ran.append((host, *args))
        return self.answers.get(args, (0, "", ""))


def synchronous(function, *args, done=None, **kw):
    try:
        result, error = function(*args), None
    except Exception as exc:  # noqa: BLE001 - handed on as a background call does
        result, error = None, exc
    if done is not None:
        done(result, error)


@pytest.fixture
def page(qapp, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    monkeypatch.setattr(live_fixes, "background", synchronous)
    holder = QWidget()
    QVBoxLayout(holder)
    holder.sai, holder.did, holder.read = Sai(), [], []
    holder.refresh = lambda: holder.read.append(1)
    holder.button = QPushButton("Limits…")
    holder.button.clicked.connect(lambda: holder.did.append("LIMITS"))
    holder.layout().addWidget(holder.button)
    holder.show()
    yield holder
    holder.close()
    holder.deleteLater()


def flush(qapp):
    for _ in range(3):
        qapp.processEvents()


def test_a_reason_carries_the_resume_and_the_button_goes_on(page, qapp):
    why = live_fixes.reason("It is paused: resume it first.", "lab", "wild-one")
    assert isinstance(why, str) and why == "It is paused: resume it first."
    widgets.set_enabled(page.button, False, why)
    assert page.button.isEnabled() and page.button.property("fix") == "true"
    widgets.fix_of(page.button)()
    flush(qapp)
    title, text, _ = widgets.SHOWN[-1]
    assert title == "Limits" and "It is paused: resume it first." in text and "Resume wild-one on lab and go on?" in text
    assert page.sai.ran == [("lab", "resume", "wild-one")]
    assert page.did == ["LIMITS"] and page.read == [1], "its own action, and the page read again"


def test_a_declined_resume_does_nothing(page, qapp, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    widgets.set_enabled(page.button, False, live_fixes.reason("It is paused: resume it first.", "local", "one"))
    widgets.fix_of(page.button)()
    flush(qapp)
    assert page.sai.ran == [] and page.did == []


def test_a_name_that_is_no_start_or_words_put_together_anew_carry_no_fix(page):
    assert not isinstance(live_fixes.reason("paused", "local", "../x"), live_fixes.FixText)
    why = live_fixes.reason("It is paused: resume it first.", "local", "one")
    widgets.set_enabled(page.button, False, "Not now: " + why)
    assert not page.button.isEnabled()


def test_a_menu_entry_with_such_a_reason_resumes_then_runs_its_own(page, qapp):
    why = live_fixes.reason("It is paused: resume it first.", "local", "one")
    menu = widgets.context_menu(page, [("Other browser…", False, why, lambda: page.did.append("BROWSER"))])
    entry = menu.actions()[0]
    assert entry.isEnabled() and widgets.FIX_HINT() in entry.toolTip()
    entry.trigger()
    flush(qapp)
    assert page.sai.ran == [("local", "resume", "one")] and page.did == ["BROWSER"]
    menu.deleteLater()


def test_a_reason_with_restart_asks_the_one_restart_question(page, monkeypatch):
    asked = []
    monkeypatch.setattr(restart_question, "restart_now", lambda page_, sai, host, name, ask=True:
                        asked.append((host, name)))
    widgets.set_enabled(page.button, False, live_fixes.reason("Runs without its terminal.", "lab", "one",
                                                              restart=True))
    widgets.fix_of(page.button)()
    assert asked == [("lab", "one")] and page.sai.ran == []


def test_a_stopped_start_is_resumed_by_the_pages_own_resume_and_the_action_follows(page, qapp, monkeypatch):
    monkeypatch.setattr(live_fixes, "WAIT_STEP", 1)
    state = {"runs": False, "resumed": 0}

    def resume():
        state["resumed"] += 1
        from PySide6.QtCore import QTimer
        QTimer.singleShot(20, lambda: state.update(runs=True))
    why = live_fixes.stopped_reason("It does not run.", "one", "local", resume, lambda: state["runs"])
    widgets.set_enabled(page.button, False, why)
    assert page.button.isEnabled()
    widgets.fix_of(page.button)()
    assert "Resume one on this machine and go on?" in widgets.SHOWN[-1][1]
    assert state["resumed"] == 1 and page.did == []
    import time
    end = time.monotonic() + 5
    while not page.did and time.monotonic() < end:
        qapp.processEvents()
    assert page.did == ["LIMITS"], "once it runs"


def instance(state="paused", host="local", kind="session", record=None):
    return backend.Instance(kind, f"{host}:s-1", "wild-one", host=host, state=state, agent="claude", ident="s-1",
                            record=dict(record or {}))


def test_the_security_mode_of_a_paused_sandbox_is_changed_after_its_resume(page, qapp, monkeypatch):
    paused = instance(record={"run": "wild-one", "mode": "normal"})
    why = security_mode.why_not(paused)
    assert why == "It is paused: resume it first." and isinstance(why, live_fixes.FixText)
    menu = security_mode.menu_for(page, paused, lambda mode, restart: None)
    entries = [action for action in menu.actions() if not action.isSeparator()]
    assert any(action.isEnabled() for action in entries), "never all greyed with 'resume it first'"
    assert all(widgets.FIX_HINT() in action.toolTip() for action in entries if action.isEnabled())
    menu.deleteLater()
    planned = []
    page.sai.mode_plan = lambda run, mode, host: planned.append((run, mode, host)) or {"was": "normal", "mode": mode}
    monkeypatch.setattr(widgets, "background", synchronous)
    security_mode.change(page, page.sai, paused, "high")
    flush(qapp)
    assert page.sai.ran == [("local", "resume", "wild-one")]
    assert planned and planned[0][1] == "high", "then the change goes on, without asking to resume again"
    assert len([1 for _title, text, _ in widgets.SHOWN if "Resume wild-one" in text]) == 1


def test_sandbox_ais_code_paused_for_a_mode_change_is_a_refusal_with_the_start_to_resume(page, qapp, monkeypatch):
    out = json.dumps({"ok": False, "refused": "wild-one is paused", "code": "paused", "resume": "wild-one",
                      "error": "wild-one is paused: resume it first (sandbox-ai resume wild-one)"}, indent=2)
    with pytest.raises(backend.AgentsRefused) as caught:
        backend.mode_answer((1, out, ""), "lab")
    assert caught.value.code == "paused" and caught.value.resume == "wild-one"
    with pytest.raises(ValueError) as plain:
        backend.mode_answer((1, json.dumps({"error": "no such run"}), ""), "lab")
    assert not isinstance(plain.value, backend.AgentsRefused)
    # the app: the list says it runs, sandbox-ai there says paused -> resumed after a yes, then the plan again
    running = instance(state="running", host="lab", record={"run": "wild-one", "mode": "normal"})
    calls = []

    def mode_plan(run, mode, host):
        calls.append(run)
        if len(calls) == 1:
            return backend.mode_answer((1, out, ""), host)
        return {"was": "normal", "mode": mode}
    page.sai.mode_plan = mode_plan
    monkeypatch.setattr(widgets, "background", synchronous)
    security_mode.change(page, page.sai, running, "high")
    flush(qapp)
    assert page.sai.ran == [("lab", "resume", "wild-one")] and len(calls) == 2
    assert not [title for title, text, _ in widgets.SHOWN if "resume it first" in text and "Resume wild-one" not in text]


def test_why_a_start_cannot_be_attached_carries_its_fix():
    assert isinstance(attach_why_of(instance("paused")), live_fixes.FixText)
    ended = attach_why_of(instance("running", record={"terminal": "ended"}))
    assert isinstance(ended, live_fixes.FixText) and "No agent any more" in ended
    starting = attach_why_of(instance("running", record={"terminal": "starting"}))
    assert isinstance(starting, live_fixes.FixText)
    there = attach_why_of(instance("paused", host="lab", record={"attachable": False, "attach_why": "paused"}))
    assert isinstance(there, live_fixes.FixText)
    assert not isinstance(attach_why_of(instance("running", kind="mcp")), live_fixes.FixText)


# -- the scan: no new "resume it first" without its fix --

SOUNDS = ("resume it first", "resume it to attach", "then resume it", "start it again", "resume its session",
          "restart the session", "try again in a moment", "make it a team first", "pause it first")
WRAPPERS = {"reason", "stopped_reason", "with_fix", "paused_why", "stopped_why", "not_running", "attach_fix",
            "starting_fix"}
# A text that sounds like these and is not handed to a wrapper: where it is fixed instead, or why it is none.
OTHER = {
    "Not reopened (paused: resume it first): {names}": "the log only (user 2026-12-13: never a line in the work area)",
    "Paused: resume it to attach.": "terminal.ATTACH_WHY: attach_why_of wraps it (ui_sessions_data.attach_fix)",
    "Runs without its terminal: its start did not make one (its supervisor.log says why). Stop it and start it again.":
        "terminal.ATTACH_WHY: attach_why_of wraps it (ui_sessions_data.attach_fix)",
    "No agent any more: its tmux session has ended (the agent and its shell window), its sandbox has not. Stop it, "
    "then resume it.": "terminal.ATTACH_WHY / NO_AGENT: attach_fix, and the Sessions page's start_fix(restart=True)",
    "It is paused: resume it first.": "ui_sessions_actions: set_enabled(fix=start_fix) at the same call",
    "It runs without its terminal (its start did not make one): stop it and start it again. The end of its log:":
        "ui_sessions_actions: set_enabled(fix=start_fix(restart=True)) at the same call",
    "Make it a team first.": "operator_window: set_enabled(fix=team_first) at the same call",
    "{why}\n\nStop its browser and start it again now? Its open pages go, and with a fresh profile its cookies and "
    "history.": "the question that offers it",
    "Stop it, start it again and open the file": "the answer that does it",
    "Start it again: what was paused goes on, a stopped session continues its conversation (sandbox-ai session "
    "resume)": "the Resume button's own tooltip",
    "Start it again: what was paused goes on, a stopped session continues its conversation":
        "the Resume button's own tooltip",
    "Quit the app the usual way and start it again, with the new version": "the Restart button's own tooltip",
    "The project file of this start in an editor that shows errors as you type and suggests options (Ctrl+Space); "
    "after a save: restart the session with it": "a button's tooltip: the editor's save offers the restart",
    "{host} runs a sandbox-ai that cannot change a running sandbox's security mode yet (sandbox-ai mode): update it "
    "(Hosts › Update sandbox-ai), or restart the session with --mode there.":
        "a too-old text (too_old_texts.TEXTS): the update is offered with it",
    "Stop its browser and start it again on its host, then connect": "the tooltip of the button that does it",
    "Start it again": "the button that does it (vnc_view.offer_start_again)",
}
# Left for a later round (said in the round's report): each needs a restart with other options chosen by the human.
LATER = {
    "{what}: it was opened by {source}; a running sandbox cannot take it back. Start it again without it (Show on the "
    "Board, or the start's options) and it is closed from the next start.":
        "a row's tooltip in What it may reach: which option to drop is chosen on the Board",
    "{what}: it was opened at its start (a wildcard of its options); a running sandbox cannot take it back. Start it "
    "again without it and it is closed from the next start.": "as above",
    "The security mode {mode} of this sandbox refuses it: a running sandbox opens nothing its mode refuses. Answer its "
    "questions instead (Blocked), or start it again with a laxer mode.":
        "Approvals: the laxer mode is chosen in Sessions › Security mode (audit A9, left)",
}


def texts_and_wrappers():
    """[(text, file:line, wrapped)] of every tr()/N_() text of the app's modules that sounds like a "do X first"."""
    found = []
    for path in sorted(APP.glob("*.py")):
        if path.name.startswith(("help_", "tours", "guide", "intro_", "too_old_texts")):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Call) and node.args and getattr(node.func, "id", getattr(node.func, "attr", ""))
                    in ("tr", "N_") and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
                continue
            text = node.args[0].value
            if not any(words in text.lower() for words in SOUNDS):
                continue
            wrapped, seen = False, node
            while seen in parents and not isinstance(seen, (ast.FunctionDef, ast.stmt)):
                seen = parents[seen]
                if isinstance(seen, ast.Call) and getattr(seen.func, "attr", getattr(seen.func, "id", "")) in WRAPPERS:
                    wrapped = True
            if isinstance(seen, ast.stmt):  # (the statement's own call: `return reason(tr(...))`, `text = tr(...)`)
                for inner in ast.walk(seen):
                    if isinstance(inner, ast.Call) and getattr(inner.func, "attr", getattr(inner.func, "id", "")) in \
                            WRAPPERS and any(node is sub for arg in inner.args for sub in ast.walk(arg)):
                        wrapped = True
            found.append((text, f"{path.name}:{node.lineno}", wrapped))
    return found


def test_every_text_that_says_do_x_first_has_its_fix_or_is_listed_with_the_reason():
    found = texts_and_wrappers()
    assert len(found) >= 10, "the texts were read"
    bare = sorted({(where, text) for text, where, wrapped in found if not wrapped and text not in OTHER
                   and text not in LATER})
    assert not bare, (
        "texts that tell the human to resume, restart or wait first, without the fix (give them to live_fixes.reason "
        "/ stopped_reason or a page's wrapper, or list them in OTHER with the reason):\n"
        + "\n".join(f"  {where}: {text!r}" for where, text in bare))
    texts = {text for text, _where, _wrapped in found}
    gone = [text for text in [*OTHER, *LATER] if text not in texts]
    assert not gone, f"listed, but no such text any more: {gone}"

