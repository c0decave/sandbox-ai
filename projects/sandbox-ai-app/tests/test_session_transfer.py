"""Copy to host… and Move to host… of the Sessions page offscreen: a session of this machine to a host of sandbox-ai
hosts (`sandbox-ai session copy|move NAME HOST [--as NAME] [--map=LOCAL=REMOTE]... [--check]`). The dialog offers the
hosts without this machine, the name there and every folder of the session (only a changed one becomes --map), Check
only, Copy and Move (asked first: session-move); its output is shown. Against stand-ins that record what they were
asked: nothing reaches a host, nothing starts."""
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, i18n, widgets  # noqa: E402

from test_accessibility import unnamed  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")
HOSTS = [{"name": "local", "kind": "local"}, {"name": "ct1", "kind": "ssh", "ssh": "admin@192.0.2.10"},
         {"name": "ct2", "kind": "ssh", "ssh": "admin@192.0.2.11"}]


def at_once(function, *args, done, **kw):
    """widgets.background, but on this thread: DONE gets the result or the error at once."""
    try:
        result = function(*args)
    except Exception as exc:  # noqa: BLE001 - as background hands it on
        done(None, exc)
        return
    done(result, None)


@pytest.fixture
def sai(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    sai = backend.SandboxAI()
    sai.calls, sai.answer = [], (0, "", "")

    def call(*args, timeout=120, input=None, argv=None):
        sai.calls.append(args)
        return sai.answer
    monkeypatch.setattr(sai, "call", call)
    monkeypatch.setattr(sai, "hosts_supported", lambda: True)
    monkeypatch.setattr(sai, "host_entries", lambda: [dict(h) for h in HOSTS])
    monkeypatch.setattr(sai, "session_progress_supported", lambda: False)  # (the tests of the progress ask for it)
    return sai


@pytest.fixture
def ui(qapp, sai, monkeypatch):
    from sandbox_ai_app import session_transfer, ui as module
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    asked = []

    def ask_first(parent, action, title, text, accept, detail=None, details=None):
        if backend.needs_confirm(action, detail) is None:
            return True
        asked.append((action, text, accept))
        return module.answer_yes
    for target in (module, session_transfer):
        monkeypatch.setattr(target, "ask_first", ask_first)
        monkeypatch.setattr(target, "background", at_once)
    module.asked, module.answer_yes = asked, True
    return module


def make_session(tmp_path, name="web", options=None):
    directory = tmp_path / "state" / "sandbox-ai" / "sessions" / name
    (directory / "home").mkdir(parents=True)
    data = {"agent": "codex", "options": options or ["--workspace", "/srv/w", "--mount", "/srv/data:/mnt/data:ro",
                                                     "--backend", "podman", "--allow-host", "pypi.org"],
            "agent_args": [], "backend": "podman", "workspace": "/srv/w", "cwd": str(tmp_path),
            "created": "2026-11-01T00:00:00Z", "pod": f"agent-session-{name}"}
    (directory / "session.json").write_text(json.dumps(data))


def session(name="web", state="stopped", host="local"):
    if host != "local":
        return backend.Instance("session", f"remote:{host}:{name}", name, host=host, state=state, agent="codex")
    return backend.Instance("session", f"session:{name}", name, session=name, state=state, agent="codex")


def page_on(ui, sai, monkeypatch, instance):
    page = ui.SandboxesPage(sai, lambda *a, **k: None)
    monkeypatch.setattr(page, "current", lambda: instance)
    return page


def dialog_of(ui, sai, monkeypatch, move=False, paths=("/srv/w", "/srv/data"), problems=()):
    from sandbox_ai_app.session_transfer import SessionTransferDialog
    monkeypatch.setattr(sai, "session_transfer_plan", lambda name: (list(paths), list(problems)))
    succeeded = []
    dialog = SessionTransferDialog(None, sai, "web", move=move, succeeded=succeeded.append)
    return dialog, succeeded


# -- the command line it runs --


def test_the_words_of_session_copy_and_move():
    args = backend.session_transfer_args("copy", "web", "ct1", "web", [("/srv", "/srv"), ("/home/me/src/", "/opt/src")])
    assert args == ["session", "copy", "web", "ct1", "--map=/home/me/src=/opt/src"], "only a folder that moves"
    assert backend.session_transfer_args("move", "web", "ct1", "web-2", [], check=True) == [
        "session", "move", "web", "ct1", "--as", "web-2", "--check"]
    for bad in (("copy", "web", "local", None, []), ("copy", "-web", "ct1", None, []), ("copy", "web", "-x", None, []),
                ("delete", "web", "ct1", None, []), ("copy", "web", "ct1", "../x", []),
                ("copy", "web", "ct1", None, [("relative", "/x")]), ("copy", "web", "ct1", None, [("/a=b", "/x")]),
                ("copy", "web", "ct1", None, [("/a", "/x/../y")])):
        with pytest.raises(ValueError):
            backend.session_transfer_args(*bad)


def test_session_copy_and_move_call_sandbox_ai(sai):
    sai.session_copy("web", "ct1", None, [("/srv", "/data/srv")], True)
    sai.session_move("web", "ct2", "web-2")
    assert sai.calls == [("session", "copy", "web", "ct1", "--map=/srv=/data/srv", "--check"),
                         ("session", "move", "web", "ct2", "--as", "web-2")]


def test_the_folders_of_a_session_read_from_its_plan(sai, monkeypatch):
    """`sandbox-ai session plan NAME --json` (a process of its own: no change of this process's directory)."""
    answers = {"web": (0, json.dumps({"agent": "codex", "options": [], "agent_args": [],
                                      "paths": ["/srv/w", "/srv/data"], "problems": ["no rules"]}), ""),
               "gone": (1, "", "sandbox-ai session: No session named gone\n"), "odd": (0, "[]", "")}
    monkeypatch.setattr(sai, "call", lambda *args, timeout=None: answers[args[2]])
    assert sai.session_transfer_plan("web") == (["/srv/w", "/srv/data"], ["no rules"])
    with pytest.raises(ValueError, match="No session named gone"):
        sai.session_transfer_plan("gone")
    with pytest.raises(ValueError, match="not a plan"):
        sai.session_transfer_plan("odd")
    with pytest.raises(ValueError):
        sai.session_transfer_plan("-x")


# -- the Sessions page's buttons --


def test_copy_and_move_only_for_a_session_of_this_machine(ui, sai, monkeypatch):
    for instance, why in ((session(), None), (session(state="running"), None),
                          (session(host="ct1"), "A session of ct1"),
                          (backend.Instance("run", "run:x", "x", run="codex-1", state="running"), "Only for sessions"),
                          (None, "Select a row")):
        page = page_on(ui, sai, monkeypatch, instance)
        page.update_buttons()
        for button in (page.copy_to_host_button, page.move_to_host_button):
            if why is None:
                assert button.isEnabled(), button.toolTip()
            else:
                assert not button.isEnabled() and why in button.toolTip(), (why, button.toolTip())
        page.close()


def test_the_page_opens_the_dialog_and_reads_again_after_a_copy(ui, sai, monkeypatch):
    page = page_on(ui, sai, monkeypatch, session())
    page.update_buttons()
    monkeypatch.setattr(sai, "session_transfer_plan", lambda name: (["/srv/w"], []))
    refreshed, opened = [], []
    monkeypatch.setattr(page, "refresh_remote", lambda hosts=None, polled=False: refreshed.append(hosts))

    def run(dialog):
        opened.append((dialog.name, dialog.moving, dialog.windowTitle()))
        dialog.run()
        return 0
    from sandbox_ai_app import session_transfer
    monkeypatch.setattr(session_transfer.SessionTransferDialog, "exec", run)
    page.move_to_host_button.click()
    assert opened == [("web", True, "Move session web to a host")]
    assert ui.asked[0][0] == "session-move" and "then stop it here" in ui.asked[0][1]
    assert sai.calls == [("session", "move", "web", "ct1")]
    assert refreshed == [["ct1"]]
    # Without session copy in this sandbox-ai: said, no dialog.
    monkeypatch.setattr(sai, "session_transfer_supported", lambda: False)
    page.copy_to_host_button.click()
    assert len(opened) == 1 and any("cannot copy a session" in text for _, text, _ in widgets.SHOWN)
    page.close()


# -- the dialog --


def test_the_dialog_offers_the_hosts_the_folders_and_runs_copy_with_the_changed_ones(ui, sai, monkeypatch):
    dialog, succeeded = dialog_of(ui, sai, monkeypatch)
    hosts = [dialog.host.box.itemData(i) for i in range(dialog.host.box.count())]
    assert hosts == ["ct1", "ct2"], "this machine is not offered"
    assert list(dialog.edits) == ["/srv/w", "/srv/data"]
    assert [edit.text() for edit in dialog.edits.values()] == ["/srv/w", "/srv/data"], "each the same path there"
    assert dialog.go_button.text() == "Copy" and dialog.output.isHidden()
    assert unnamed(dialog) == []
    dialog.host.set_host("ct2")
    dialog.edits["/srv/data"].setText("/data")
    dialog.new_name.setText("web-2")
    sai.answer = (0, "sandbox-ai session copy: web can start on ct2 (checked, not started)\n", "")
    dialog.check_button.click()
    assert sai.calls[-1] == ("session", "copy", "web", "ct2", "--as", "web-2", "--map=/srv/data=/data", "--check")
    assert "can start on ct2" in dialog.output.toPlainText() and not succeeded
    assert ui.asked == [], "a copy and a check are not asked"
    sai.answer = (0, "sandbox-ai session copy: web runs on ct2 as web-2 (attach: …)\n", "")
    dialog.go_button.click()
    assert sai.calls[-1] == ("session", "copy", "web", "ct2", "--as", "web-2", "--map=/srv/data=/data")
    assert succeeded == ["ct2"] and "Done: it runs on ct2." in dialog.status.text()
    assert not dialog.go_button.isEnabled() and dialog.check_button.isEnabled()
    dialog.host.set_host("ct1")
    assert dialog.go_button.isEnabled(), "a copy may go to another host too"
    dialog.close()


def test_a_failed_dry_run_and_the_problems_are_shown(ui, sai, monkeypatch):
    dialog, succeeded = dialog_of(ui, sai, monkeypatch, problems=["the project defines its own MCP servers (x)"])
    assert "Cannot be taken along: the project defines its own MCP servers (x)" in dialog.status.text()
    sai.answer = (1, "sandbox-ai session copy: web cannot start on ct1 as it is:\n  workspace /srv/w does not "
                     "exist\n  (folders of this machine that lie elsewhere there: --map LOCAL=REMOTE)\n", "")
    dialog.go_button.click()
    assert "does not exist" in dialog.output.toPlainText() and not succeeded
    assert "It failed (exit 1)" in dialog.status.text() and dialog.go_button.isEnabled()
    # A folder there that is not an absolute path: refused before anything runs.
    calls = len(sai.calls)
    dialog.edits["/srv/w"].setText("srv/w")
    dialog.go_button.click()
    assert len(sai.calls) == calls and "Not started" in dialog.output.toPlainText()
    dialog.close()


def test_move_is_asked_first_and_nothing_runs_when_declined(ui, sai, monkeypatch):
    dialog, succeeded = dialog_of(ui, sai, monkeypatch, move=True)
    assert dialog.go_button.text() == "Move"
    ui.answer_yes = False
    dialog.go_button.click()
    assert [action for action, *_ in ui.asked] == ["session-move"] and sai.calls == [] and not succeeded
    dialog.check_button.click()  # a check stops nothing: not asked
    assert sai.calls == [("session", "move", "web", "ct1", "--check")] and len(ui.asked) == 1
    ui.answer_yes = True
    dialog.go_button.click()
    assert sai.calls[-1] == ("session", "move", "web", "ct1") and succeeded == ["ct1"]
    dialog.close()


def test_without_a_host_nothing_can_run(ui, sai, monkeypatch):
    monkeypatch.setattr(sai, "host_entries", lambda: [{"name": "local", "kind": "local"}])
    dialog, _ = dialog_of(ui, sai, monkeypatch, paths=())
    assert dialog.host.host() is None and not dialog.no_host.isHidden()
    assert not dialog.go_button.isEnabled() and "Choose a host first" in dialog.go_button.toolTip()
    assert not dialog.check_button.isEnabled()
    assert "No folder or file" in dialog.status.text()
    dialog.close()


def test_close_closes_the_dialog_after_a_run_failed_or_not(ui, sai, monkeypatch, qapp):
    """Regression ("TypeError: 'bool' object is not callable", Close pressed again and again): the dialog kept
    whether it was done in self.done, which hid QDialog.done - reject() calls done() - so Close did nothing."""
    from PySide6.QtWidgets import QDialog
    for answer in ((1, "", "agent-sandbox: [Errno 13] Permission denied: '/mnt/ext'\n"),
                   (0, "sandbox-ai session copy: web runs on ct1 as web (attach: …)\n", "")):
        dialog, _ = dialog_of(ui, sai, monkeypatch)
        assert callable(dialog.done) and callable(dialog.move), "no attribute hides a method of QDialog"
        dialog.show()
        sai.answer = answer
        dialog.go_button.click()
        assert dialog.isVisible()
        dialog.close_button.click()
        assert not dialog.isVisible() and dialog.result() == QDialog.DialogCode.Rejected
        dialog.deleteLater()


def test_a_session_of_that_name_there_is_replaced_only_when_chosen_and_asked(ui, sai, monkeypatch):
    monkeypatch.setattr(sai, "session_replace_supported", lambda: True)
    dialog, succeeded = dialog_of(ui, sai, monkeypatch)
    assert not dialog.replace.isHidden() and not dialog.replace.isChecked()
    sai.answer = (1, "sandbox-ai session copy: ct1 has a session web already; ... (--replace: ...)\n", "")
    dialog.go_button.click()
    assert sai.calls[-1] == ("session", "copy", "web", "ct1") and ui.asked == [], "not chosen: nothing asked"
    dialog.replace.setChecked(True)
    dialog.check_button.click()  # a check deletes nothing: not asked
    assert sai.calls[-1] == ("session", "copy", "web", "ct1", "--check", "--replace") and ui.asked == []
    ui.answer_yes = False
    calls = len(sai.calls)
    dialog.go_button.click()
    assert [action for action, *_ in ui.asked] == ["session-replace"] and len(sai.calls) == calls, "declined"
    ui.answer_yes = True
    sai.answer = (0, "sandbox-ai session copy: web runs on ct1 as web (attach: …)\n", "")
    dialog.go_button.click()
    assert sai.calls[-1] == ("session", "copy", "web", "ct1", "--replace") and succeeded == ["ct1"]
    dialog.close()
    # A sandbox-ai without --replace: not offered, and never passed.
    monkeypatch.setattr(sai, "session_replace_supported", lambda: False)
    dialog, _ = dialog_of(ui, sai, monkeypatch)
    assert dialog.replace.isHidden()
    dialog.replace.setChecked(True)
    dialog.check_button.click()
    assert sai.calls[-1] == ("session", "copy", "web", "ct1", "--check")
    dialog.close()


def test_the_checks_warnings_are_named_in_the_status(ui, sai, monkeypatch):
    dialog, _ = dialog_of(ui, sai, monkeypatch)
    sai.answer = (0, "sandbox-ai session copy: warning: ct1 has no codex login for its sandboxes (logins are not "
                     "copied): log in there once, in a terminal: sandbox-ai hosts run ct1 login codex\n"
                     "sandbox-ai session copy: web can start on ct1 (checked, not started)\n", "")
    dialog.check_button.click()
    assert "with warnings" in dialog.status.text() and "hosts run ct1 login codex" in dialog.output.toPlainText()
    dialog.close()


@pytest.mark.parametrize("language", ["en", "de"])
def test_the_dialog_in_both_languages(ui, sai, monkeypatch, language):
    i18n.set_language(language)
    dialog, _ = dialog_of(ui, sai, monkeypatch, move=True)
    assert unnamed(dialog) == []
    if language == "de":
        assert dialog.windowTitle() == "Sitzung web auf einen Host verschieben"
        assert dialog.go_button.text() == "Verschieben"
    dialog.close()


# -- progress, and a command that is ended with its window (user reports 2026-12-09) --


def event_line(**fields):
    return json.dumps(fields)


def test_the_words_ask_for_progress_lines_when_this_sandbox_ai_says_them(sai):
    assert backend.session_transfer_args("copy", "web", "ct1", progress=True)[-2:] == ["--progress", "json"]
    assert "--progress" not in backend.session_transfer_args("copy", "web", "ct1")
    sai.session_copy("web", "ct1", None, [], False, False, state=True, progress=True)
    assert sai.calls[-1] == ("session", "copy", "web", "ct1", "--progress", "json")
    assert backend.session_transfer_args("move", "web", "ct1", state=True, include_caches=True, progress=True) == [
        "session", "move", "web", "ct1", "--include-caches", "--progress", "json"]


def test_the_dialog_shows_the_phase_and_how_far_it_is_and_keeps_the_progress_lines_out_of_the_output(ui, sai,
                                                                                                    monkeypatch):
    monkeypatch.setattr(sai, "session_progress_supported", lambda: True)
    dialog, _ = dialog_of(ui, sai, monkeypatch)
    pending = []
    monkeypatch.setattr(ui_module(), "background", lambda function, *args, done, **kw: pending.append((function, done)))
    dialog.show()
    dialog.go_button.click()
    assert sai.calls == [] and pending and dialog.running and not dialog.progress_box.isHidden()
    assert dialog.bar.maximum() == 0, "busy until a phase says its size"
    assert not dialog.cancel_button.isHidden() and dialog.cancel_button.isEnabled()
    chunk = (event_line(event="phase", phase="checking", step=1, steps=5, text="asking ct1") + "\n"
             + event_line(event="phase", phase="transferring", step=2, steps=5, bytes_total=4 << 20) + "\n"
             + event_line(event="progress", phase="transferring", step=2, steps=5, bytes_done=1 << 20,
                          bytes_total=4 << 20, files_done=12, files_total=40) + "\n")
    # (a line may arrive in two pieces)
    dialog.fed(chunk[:50])
    dialog.fed(chunk[50:] + "sandbox-ai session copy: web: warning: x")
    assert dialog.bar.maximum() == 1000 and dialog.bar.value() == 250
    assert dialog.phase.text() == "Step 2 of 5: Sending the state: 1.0 MiB of 4.0 MiB, 12 files"
    assert "{" not in dialog.output.toPlainText(), "no progress line is shown as output"
    dialog.fed("\n")
    assert "warning: x" in dialog.output.toPlainText()
    function, done = pending[0]
    done((0, "sandbox-ai session copy: web runs on ct1 as web\n" + chunk, ""), None)
    assert dialog.progress_box.isHidden() and dialog.cancel_button.isHidden() and not dialog.running
    assert "{" not in dialog.output.toPlainText() and "runs on ct1" in dialog.output.toPlainText()
    dialog.close()


def test_close_while_it_runs_asks_and_ends_the_command_never_leaves_it_in_the_background(ui, sai, monkeypatch):
    dialog, succeeded = dialog_of(ui, sai, monkeypatch)
    pending = []
    monkeypatch.setattr(ui_module(), "background", lambda function, *args, done, **kw: pending.append((function, done)))
    dialog.show()
    dialog.go_button.click()
    assert dialog.running
    # Kept running: the window stays, nothing is cancelled.
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    dialog.close_button.click()
    assert dialog.isVisible() and not dialog.cancel_event.is_set() and dialog.running
    assert widgets.SHOWN[-1][0] == "A command is still running"
    # Cancel it and close: the command is told to end; the window closes when it has.
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    dialog.close_button.click()
    assert dialog.cancel_event.is_set() and dialog.cancelling and dialog.isVisible()
    assert "Cancelling" in dialog.status.text() and not dialog.cancel_button.isEnabled()
    function, done = pending[0]
    done((backend.CANCELLED, "", "cancelled"), None)  # (the command ended: its group got SIGTERM and cleaned up)
    assert not dialog.isVisible() and dialog.result() == QtWidgets.QDialog.DialogCode.Rejected
    assert succeeded == [] and not dialog.running
    dialog.deleteLater()


def test_cancel_without_closing_says_that_nothing_runs_on(ui, sai, monkeypatch):
    dialog, succeeded = dialog_of(ui, sai, monkeypatch)
    pending = []
    monkeypatch.setattr(ui_module(), "background", lambda function, *args, done, **kw: pending.append((function, done)))
    dialog.show()
    dialog.go_button.click()
    dialog.cancel_button.click()
    assert dialog.cancel_event.is_set()
    pending[0][1]((backend.CANCELLED, "", "cancelled"), None)
    assert dialog.isVisible() and not dialog.running
    assert "Cancelled: what it made was removed" in dialog.status.text() and "Nothing runs in the background" in \
        dialog.status.text()
    assert dialog.go_button.isEnabled(), "a new try is not refused by what the first left"
    assert dialog.cancel_event.is_set()
    pending.clear()
    dialog.go_button.click()
    assert not dialog.cancel_event.is_set() and dialog.running, "a new run starts clean"
    dialog.close_when_done = False
    dialog.close()
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)


def test_a_real_command_that_is_closed_with_the_window_ends_with_its_group_and_cleans_up(ui, sai, monkeypatch, tmp_path,
                                                                                         qapp):
    """The whole way: the dialog's command is a real process (stood in for by a script that says its phases, starts a
    helper like ssh and cleans up at SIGTERM as the sandbox-ai does); closing the window ends all of them."""
    import signal
    import subprocess
    import sys
    import time
    marker, helper = tmp_path / "cleaned", tmp_path / "helper.pid"
    script = f"""
import json, os, signal, subprocess, sys, time
helper = subprocess.Popen(["sleep", "120"])
open({str(helper)!r}, "w").write(str(helper.pid))
def ended(number, frame):
    open({str(marker)!r}, "w").write("cleaned")
    sys.exit(143)
signal.signal(signal.SIGTERM, ended)
print(json.dumps({{"event": "phase", "phase": "transferring", "bytes_total": 100}}), file=sys.stderr, flush=True)
print(json.dumps({{"event": "progress", "phase": "transferring", "bytes_done": 40, "bytes_total": 100}}),
      file=sys.stderr, flush=True)
time.sleep(120)
"""
    monkeypatch.setattr(sai, "call", backend.SandboxAI.call.__get__(sai))  # (the real call: a real process)
    monkeypatch.setattr(sai, "command", lambda *args: [sys.executable, "-c", script])
    monkeypatch.setattr(sai, "session_progress_supported", lambda: True)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    from sandbox_ai_app import session_transfer
    monkeypatch.setattr(session_transfer, "background", widgets.background)
    dialog, _ = dialog_of(ui, sai, monkeypatch)
    dialog.show()
    dialog.go_button.click()
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline and dialog.bar.value() != 400:
        qapp.processEvents()
        time.sleep(0.02)
    assert dialog.bar.value() == 400 and "Sending the state" in dialog.phase.text(), dialog.phase.text()
    pid = int(helper.read_text())
    dialog.close_button.click()  # (AUTO_ANSWER: Cancel it and close)
    while time.monotonic() < deadline and dialog.isVisible():
        qapp.processEvents()
        time.sleep(0.02)
    assert not dialog.isVisible() and marker.read_text() == "cleaned", "it cleaned up at SIGTERM"
    for _ in range(100):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            break
        time.sleep(0.1)
    else:
        raise AssertionError("what the command started is still running")
    dialog.deleteLater()


def ui_module():
    from sandbox_ai_app import session_transfer
    return session_transfer
