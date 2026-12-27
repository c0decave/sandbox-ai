"""The canary's rule of round 6 (live audit G1, G2) in the app: what a canary paused runs on only after the human's
answer - in this start or in any copy of it. sandbox-ai keeps a durable mark (`canary-mark`) on a start that was
stopped with the canary unanswered, lists it as `stopped` (or `orphaned`) with `paused_by: canary`, and refuses its
resume, restart, copy, move, duplicate and export with the code `canary-paused` ("NAME was paused by a canary …").

Forcing tests, beside tests/test_r5_canary_refusal.py and tests/test_r6_canary_windows.py: the row says "stopped; a
canary had paused it" (this machine's list reads the mark itself); every such refusal - the Sessions page's Resume of
a stopped marked start, the dialogs Copy to host…, Move to host…, Duplicate…, Export with state… of this machine and
of a host - ends in the canary's own dialog, No first; Yes sends `canaries resume NAME` to the right host (for a
stopped start it only takes the mark off) and the app then runs the ORIGINAL action itself; No sends nothing. And a
copy or an import that arrives marked is said as what it is: kept stopped, not started - never "runs". Offscreen,
real clicks, the launcher's real words and exit statuses (sandbox/fixes.py canary_refusal, transfer_canary.py)."""
import json

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QPushButton  # noqa: E402

from sandbox_ai_app import backend, canary_pause, session_state_dialogs, session_transfer, widgets  # noqa: E402
from r6_fake import WHAT, Asks, Launcher, settle, wait, where  # noqa: E402
from test_r6_read_again import top  # noqa: E402,F401
from test_ui import env  # noqa: E402,F401

HOSTS = [{"name": "local", "kind": "local"}, {"name": "h1", "kind": "ssh", "ssh": "admin@192.0.2.10"},
         {"name": "h2", "kind": "ssh", "ssh": "admin@192.0.2.11"}]


def words(name="web1", action="start it again", state="was"):
    """fixes.canary_refusal(directory, NAME, ACTION) as the launcher prints it (exit status 1, standard error)."""
    first, instead = (("continue it first", f"end it instead: sandbox-ai stop {name}") if state == "is" else
                      ("answer the canary first", f"remove it instead: sandbox-ai delete {name}"))
    return (f"{name} {state} paused by a canary (a planted credential was read or sent: {WHAT}): to {action} is your "
            f"answer alone, never a flag's or a script's - asked on a terminal; or {first} with: sandbox-ai canaries "
            f"resume {name} ({instead})")


COPY = "copy it (the copy stays marked: it starts only after your canary answer)"
MOVE = "move it (it stays marked: it starts at the other end only after your canary answer)"


@pytest.fixture(autouse=True)
def canaries():
    for kept in (canary_pause.ANSWERED, canary_pause.SEEN, canary_pause.MET, canary_pause.STOPPED):
        kept.clear()
    yield
    for kept in (canary_pause.ANSWERED, canary_pause.SEEN, canary_pause.MET, canary_pause.STOPPED):
        kept.clear()


# -- A1: the list ------------------------------------------------------------------------------------------------------

def entry(state, **record):
    return backend.Instance("session", "session:web1", "web1", session="web1", agent="codex", state=state,
                            record={"kind": "session", "state": state, **record})


def test_the_refusal_of_a_stopped_marked_start_is_read():
    for action in ("start it again", COPY, MOVE, "stop it and start it again"):
        said = "sandbox-ai: " + words(action=action)
        assert canary_pause.said(said) == ("web1", WHAT), action
        assert canary_pause.refused((1, "", said))
        shown = canary_pause.shown(said)
        assert "canaries resume" not in shown and "your answer alone" not in shown and "sandbox-ai delete" not in shown
        assert "web1 was paused by a canary" in shown
    assert canary_pause.stopped("local", "web1", words()) and not canary_pause.stopped("local", "web1", words(state="is"))
    relayed = ("sandbox-ai session copy: web1 could not be exported on h1:\n  " + words(action=COPY, state="is")
               + "\n  answer the canary there: sandbox-ai hosts run h1 -- canaries resume web1\n")
    assert canary_pause.said(relayed) == ("web1", WHAT) and canary_pause.host_said(relayed) == "h1"
    assert "hosts run" not in canary_pause.shown(relayed)


@pytest.mark.parametrize("state", ["stopped", "orphaned"])
def test_a_stopped_start_with_the_mark_says_a_canary_had_paused_it(state):
    one = entry(state, paused_by="canary", canary=WHAT)
    assert canary_pause.marked(one) and not canary_pause.by_canary(one)
    assert canary_pause.title(one, "stopped") == "stopped; a canary had paused it"
    assert canary_pause.known("local", "web1") == "web1", "the answer is given for the start by its name"
    assert canary_pause.what(one) == WHAT
    plain = entry(state)
    assert not canary_pause.marked(plain) and canary_pause.title(plain, "stopped") == "stopped"
    assert canary_pause.known("local", "web1") is None, "listed without the mark: nothing to ask"
    paused = entry("paused", paused_by="canary", canary=WHAT)
    assert canary_pause.title(paused, "paused") == "paused by a canary" and not canary_pause.marked(paused)


def test_this_machines_list_reads_the_durable_mark(tmp_path):
    """backend.paused_by: the paused file, else the mark that outlives it (fixes.CANARY_MARK, the same two lines)."""
    (tmp_path / "canary-mark").write_text(f"canary\n{WHAT}\n")
    assert backend.paused_by(str(tmp_path)) == {"paused_by": "canary", "canary": WHAT}
    (tmp_path / "paused").write_text("")  # (the human's own pause on top of an old mark: the mark still holds)
    assert backend.paused_by(str(tmp_path)) == {"paused_by": "canary", "canary": WHAT}
    (tmp_path / "canary-mark").unlink()
    assert backend.paused_by(str(tmp_path)) == {}


def test_the_sessions_page_row_of_a_stopped_marked_session_of_this_machine(env, qapp, monkeypatch, tmp_path):  # noqa: F811
    """The list of this machine is read from the files: a stopped session whose directory holds the mark."""
    sai = backend.SandboxAI()
    directory = tmp_path / "s" / "web1"
    directory.mkdir(parents=True)
    (directory / "canary-mark").write_text(f"canary\n{WHAT}\n")

    class Sessions:
        @staticmethod
        def session_dir(ident):
            return directory

        @staticmethod
        def rows():
            return [("web1", "codex", "podman", "stopped", "/srv/w", "2026-12-01T00:00:00Z")]
    real = sai.module
    monkeypatch.setattr(sai, "module", lambda name: Sessions if name == "sessions" else real(name))
    monkeypatch.setattr(sai, "session_rows", lambda: Sessions.rows(), raising=False)
    listed = sai.instances()
    listed = listed[0] if isinstance(listed, tuple) else listed
    found = [one for one in listed if one.kind == "session" and one.name == "web1"]
    assert found, "the faked session row was not listed"
    assert found[0].state == "stopped" and found[0].record.get("paused_by") == "canary", found[0].record
    assert canary_pause.title(found[0], "stopped") == "stopped; a canary had paused it"


# -- A2: the Sessions page's Resume of a stopped marked start --------------------------------------------------------

from test_r5_canary_refusal import canary_asks, page, session  # noqa: E402,F401
from test_ui import window  # noqa: E402,F401


@pytest.mark.parametrize("host", ["local", "h1"])
@pytest.mark.parametrize("yes", [True, False])
@pytest.mark.parametrize("listed", [True, False])
def test_resume_of_a_stopped_marked_start_asks_then_takes_the_mark_off_and_starts_it(page, qapp, monkeypatch, host,  # noqa: F811
                                                                                   yes, listed):
    """LISTED: the row says it (paused_by); else an older list - the plain resume is refused with "was paused by a
    canary". Either way: the canary's question, `canaries resume NAME` on its host, then the resume itself."""
    from sandbox_ai_app import stop_keep
    page.yes = yes
    refusal = (1, "", "sandbox-ai: " + words("one"))
    marked = [True]

    def host_run(at, *args, **kw):
        if args[:1] not in (("resume",), ("canaries",)) and args[:2] != ("session", "resume"):
            return 0, "{}", ""
        page.ran.append((at, *args))
        if args[:2] == ("canaries", "resume"):
            marked[0] = False
            return 0, "one has ended: its canary is answered", ""
        return refusal if marked[0] else (0, "", "")
    monkeypatch.setattr(page.sai, "host_run", host_run)
    monkeypatch.setattr(page.sai, "call", lambda *args, **kw: host_run(
        args[2], *args[4:]) if args[:2] == ("hosts", "run") else host_run("local", *args))
    monkeypatch.setattr(type(page.sai), "canary_resume", lambda self, at, run: host_run(at, "canaries", "resume",
                                                                                         "--", run))
    monkeypatch.setattr(page, "resume_checked", lambda instance, go, words=None: go())
    monkeypatch.setattr(stop_keep, "again_before", lambda page_, sai, at, name, go, **kw: go(()))
    monkeypatch.setattr(page, "secrets_first", lambda *a, **k: False, raising=False)
    monkeypatch.setattr(page, "refresh_remote", lambda *a, **k: None, raising=False)
    instance = session("one", "stopped", host, **({"paused_by": "canary", "canary": WHAT} if listed else {}))
    monkeypatch.setattr(page, "current", lambda: instance)
    page.session("resume")
    for _ in range(20):
        qapp.processEvents()
    asks = canary_asks(page)
    assert len(asks) == 1 and WHAT in asks[0][1] and asks[0][2] == "No", page.asked
    assert "before it stopped" in asks[0][1], "the question says it does not run"
    answers = [ran_ for ran_ in page.ran if ran_[1:3] == ("canaries", "resume")]
    resumes = [ran_ for ran_ in page.ran if "resume" in ran_[1:3] and ran_[1] != "canaries"]
    if yes:
        assert answers == [(host, "canaries", "resume", "--", "one")]
        assert resumes and resumes[-1][0] == host and page.ran[-1] == resumes[-1], "then the resume itself, there"
        assert len(resumes) == (1 if listed else 2), "never sent to a start known as marked before the answer"
    else:
        assert answers == [] and len(resumes) == (0 if listed else 1), page.ran


# -- A2: the transfer dialogs -----------------------------------------------------------------------------------------

class Transfers(Launcher):
    """The launcher of the transfer dialogs: a session's plan, and a copy/move/duplicate/export that is refused for
    the canary's mark until `canaries resume` was sent to the host that holds the session (HOLDER)."""

    def __init__(self, monkeypatch, sai, holder, state="was", done=None):
        super().__init__(monkeypatch, sai, {})
        self.holder, self.state, self.marked, self.done = holder, state, True, done
        monkeypatch.setattr(sai, "host_entries", lambda: [dict(host) for host in HOSTS], raising=False)
        monkeypatch.setattr(sai, "hosts_supported", lambda: True, raising=False)
        monkeypatch.setattr(sai, "session_places_supported", lambda: False, raising=False)
        monkeypatch.setattr(sai, "session_progress_supported", lambda: False, raising=False)
        monkeypatch.setattr(sai, "transfer_fix_plan", lambda *a, **k: {"fixes": []}, raising=False)
        monkeypatch.setattr(sai, "start_secret_check", lambda host, options, saved=None, saved_on=None: {
            "host": host, "names": [], "missing": [], "here": [], "elsewhere": {}}, raising=False)

    def call(self, *args):
        host, said = where(tuple(str(arg) for arg in args))
        self.asked.append((host, said))
        if said[:2] == ("canaries", "resume"):
            if host == self.holder:
                self.marked = False
            return 0, "", ""
        if said[:2] == ("session", "plan"):
            return 0, json.dumps({"paths": ["/srv/w"], "problems": []}), ""
        if said[:2] in (("session", "copy"), ("session", "move")):
            if "--check" in said or not self.marked:
                return self.done or (0, f"sandbox-ai session {said[1]}: web1 runs on there as web1\n", "")
            action = COPY if said[1] == "copy" else MOVE
            if self.holder == "local":
                return 1, "", f"sandbox-ai session {said[1]}: " + words(action=action, state=self.state) + "\n"
            return 1, "", (f"sandbox-ai session {said[1]}: web1 could not be exported on {self.holder}:\n  "
                           + words(action=action, state=self.state)
                           + f"\n  answer the canary there: sandbox-ai hosts run {self.holder} -- canaries resume web1\n")
        if said[:2] in (("session", "duplicate"), ("session", "export")):
            if self.marked:
                return 1, "", f"sandbox-ai session {said[1]}: " + words(action=COPY, state=self.state) + "\n"
            if said[1] == "export":
                return 0, json.dumps({"path": "/tmp/x.tar.gz", "files": 3, "bytes": 10, "left_out": []}), ""
            return 0, json.dumps({"name": "web2", "imported": True, "options": []}), ""
        return 0, "{}", ""


def transfers(self, command):
    return [(at, said) for at, said in self.asked if said[:2] == ("session", command) and "--check" not in said
            and "--plan-folders" not in said]


@pytest.mark.parametrize("source", ["local", "h1"])
@pytest.mark.parametrize("move", [False, True])
@pytest.mark.parametrize("yes", [True, False])
def test_copy_and_move_of_a_marked_session_end_in_the_canarys_dialog(top, qapp, monkeypatch, source, move, yes):  # noqa: F811
    launcher = Transfers(monkeypatch, top.sai, source, state="was" if move else "is")
    asks = Asks(monkeypatch, session_transfer, canary=yes)
    command = "move" if move else "copy"
    dialog = session_transfer.SessionTransferDialog(top.page, top.sai, "web1", move=move, owner=top.page,
                                                    source=None if source == "local" else source)
    dialog.show()
    assert wait(qapp, lambda: dialog.edits), dialog.status.text()
    dialog.host.set_host("h2")
    settle(qapp)
    assert dialog.go_button.isEnabled(), dialog.go_button.toolTip()
    QTest.mouseClick(dialog.go_button, Qt.MouseButton.LeftButton)
    assert wait(qapp, lambda: asks.of("canary-resume")), (dialog.status.text(), dialog.output.toPlainText())
    (question,) = asks.of("canary-resume")
    assert WHAT in question and "web1" in question
    assert ("on this machine" if source == "local" else "on h1") in question, "whose answer it is"
    shown = dialog.status.text() + "\n" + dialog.output.toPlainText()
    assert "canaries resume" not in shown and "your answer alone" not in shown and "hosts run" not in shown, shown
    if yes:
        assert wait(qapp, lambda: len(transfers(launcher, command)) == 2), launcher.asked
        assert [at for at, _ in launcher.sent("canaries", "resume")] == [source], "on the host that holds it"
        assert launcher.sent("canaries", "resume")[0][1][-1] == "web1"
        assert transfers(launcher, command)[0] == transfers(launcher, command)[1], "the same copy or move once more"
        assert wait(qapp, lambda: dialog.done_on == "h2"), dialog.status.text()
        assert len(asks.of("canary-resume")) == 1 and len(asks.of("session-move")) == (1 if move else 0)
    else:
        settle(qapp, 0.2)
        assert not launcher.sent("canaries", "resume") and len(transfers(launcher, command)) == 1
        assert "a canary had paused web1" in dialog.status.text(), dialog.status.text()
        (button,) = [one for one in dialog.findChildren(QPushButton) if one.objectName() == "canary_button"
                     and one.isVisible()]
        asks.canary = True  # (the way on stays: the same question once more, from its button)
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        assert wait(qapp, lambda: len(transfers(launcher, command)) == 2), launcher.asked
        assert [at for at, _ in launcher.sent("canaries", "resume")] == [source]
        assert wait(qapp, lambda: dialog.done_on == "h2"), dialog.status.text()
    dialog.close()


@pytest.mark.parametrize("host", ["local", "h1"])
@pytest.mark.parametrize("kind", ["duplicate", "export"])
@pytest.mark.parametrize("yes", [True, False])
def test_duplicate_and_export_of_a_marked_session_end_in_the_canarys_dialog(top, qapp, monkeypatch, tmp_path, host,  # noqa: F811
                                                                         kind, yes):
    launcher = Transfers(monkeypatch, top.sai, host)
    asks = Asks(monkeypatch, session_state_dialogs, canary=yes)
    if kind == "duplicate":
        dialog = session_state_dialogs.DuplicateDialog(top.page, top.sai, "web1", owner=top.page, host=host)
        dialog.new_name.setText("web2")
    else:
        dialog = session_state_dialogs.StateExportDialog(top.page, top.sai, "web1", owner=top.page, host=host)
        dialog.path.setText(str(tmp_path / "web1.tar.gz"))
    dialog.show()
    settle(qapp)
    QTest.mouseClick(dialog.go_button, Qt.MouseButton.LeftButton)
    assert wait(qapp, lambda: asks.of("canary-resume")), (dialog.status.text(), dialog.output.toPlainText())
    (question,) = asks.of("canary-resume")
    assert WHAT in question and "before it stopped" in question
    shown = dialog.status.text() + "\n" + dialog.output.toPlainText()
    assert "canaries resume" not in shown and "your answer alone" not in shown, shown
    assert "a canary had paused web1" in dialog.status.text(), dialog.status.text()
    if yes:
        assert wait(qapp, lambda: len(launcher.sent("session", kind, host=host)) == 2), launcher.asked
        assert [at for at, _ in launcher.sent("canaries", "resume")] == [host]
        assert wait(qapp, lambda: "canary" not in dialog.status.text()), dialog.status.text()
    else:
        settle(qapp, 0.2)
        assert not launcher.sent("canaries", "resume") and len(launcher.sent("session", kind)) == 1
        buttons = [one for one in dialog.findChildren(QPushButton) if one.objectName() == "own_fix_button"
                   and one.isVisible()]
        assert [one.text() for one in buttons] == ["Answer the canary…"], "the way on stays beside the line"
    dialog.close()


# -- A3: what arrives marked is said as it is --------------------------------------------------------------------------

KEPT = ("sandbox-ai session copy: web1 was imported on h2 as web1, not started: a canary had paused it (a planted "
        f"credential was read or sent: {WHAT}): it is kept stopped and starts only after your answer: sandbox-ai hosts "
        "run h2 -- canaries resume web1, then sandbox-ai hosts run h2 -- resume web1\n")


def test_a_copy_that_arrives_marked_is_not_said_to_run(top, qapp, monkeypatch):  # noqa: F811
    launcher = Transfers(monkeypatch, top.sai, "local", done=(0, KEPT, ""))
    launcher.marked = False  # (the copy itself is not refused: the archive carried the mark)
    Asks(monkeypatch, session_transfer)
    done = []
    dialog = session_transfer.SessionTransferDialog(top.page, top.sai, "web1", owner=top.page, succeeded=done.append)
    dialog.show()
    assert wait(qapp, lambda: dialog.edits)
    dialog.host.set_host("h2")
    settle(qapp)
    QTest.mouseClick(dialog.go_button, Qt.MouseButton.LeftButton)
    assert wait(qapp, lambda: done == ["h2"]), dialog.status.text()
    settle(qapp)
    said = dialog.status.text()
    assert "runs" not in said and "not started" in said and "canary" in said, said
    shown = dialog.output.toPlainText()
    assert "canaries resume" not in shown and "hosts run" not in shown and "a canary had paused it" in shown, shown
    assert "runs" not in (dialog.go_button.toolTip() or ""), dialog.go_button.toolTip()
    dialog.close()


def test_an_import_or_a_duplicate_that_is_kept_marked_says_so():
    made = session_state_dialogs.result_lines({"name": "web2", "imported": True, "options": [], "canary": WHAT})
    assert "Continue it with Resume" not in made[0] and "not started" in made[0] and "canary" in made[0]
    assert any(WHAT in line for line in made)
    checked = session_state_dialogs.result_lines({"name": "web2", "checked": True, "options": [], "canary": ""})
    assert any("a canary had paused" in line for line in checked)
    plain = session_state_dialogs.result_lines({"name": "web2", "imported": True, "options": []})
    assert "Continue it with Resume" in plain[0] and not any("canary" in line for line in plain)
