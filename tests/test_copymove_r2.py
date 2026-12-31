"""Copy/move review round 2 (2026-12-29): a copy or move whose last step did not happen ends in a clear state, with
its fix offered in place.

- C6: a move whose start at the target failed after the import there kept it said only "start it there: sandbox-ai
  hosts run HOST -- resume NAME" - started so by hand, the session ran on both hosts (the move was never finished).
  Now the start is offered again right there (a terminal, --fix), else one command finishes it: `session move NAME
  HOST --finish` starts it there and stops it here.
- C7: a connection that ended while the state was on its way was said as "HOST may have kept it ... check that it is
  complete" - the host was never asked. Now it is asked: kept (an import keeps a session only complete) - the copy or
  move goes on with its start there; not kept - said for certain; no answer - said, with how to tell.
- C8: a duplicate whose export said something after the new session was kept (Podman's ARTEX volumes not answering)
  failed as a whole, the new session made all the same."""
import json

from test_session_state import Host, isolated, m, make_session, st  # noqa: F401
from test_session_state_transfer import HELP, StreamHost

BROKEN = (255, "", "client_loop: send disconnect: Broken pipe\n")
CHECKED = (0, json.dumps({"asked": [], "warnings": []}), "")


class Target(StreamHost):
    """A host whose `session import -` answers come one per call (the check's, then the state's) and whose other
    commands answer by their words: ANSWERS {("session", "status"): [answer, ...]} (the last one stays)."""

    def __init__(self, imports, answers=None, **kwargs):
        kwargs.setdefault("probe", (0, HELP + " --progress", ""))
        super().__init__(**kwargs)
        self.imports, self.answers = list(imports), {key: list(value) for key, value in (answers or {}).items()}

    def run_stream(self, host, args, writer, timeout=7200, idle=600, on_event=None):
        self.imported = self.imports.pop(0) if len(self.imports) > 1 else self.imports[0]
        return super().run_stream(host, args, writer, timeout, idle, on_event)

    def run(self, host, args, timeout=120, **kwargs):
        listed = self.answers.get(tuple(args[:2]))
        if listed:
            self.calls.append(list(args))
            return listed.pop(0) if len(listed) > 1 else listed[0]
        return super().run(host, args, timeout)


def finishing(st):
    return st.module("transfer_finish")


# --- C6: a start that failed there is offered again, else finished by one command ------------------------------------

def test_c6_a_move_whose_start_fails_there_names_the_one_command_that_finishes_it(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    stopped, lines = [], []
    monkeypatch.setattr(m, "stop", lambda key: stopped.append(key))
    host = Target([CHECKED], {("session", "resume"): [(1, "", "agent-sandbox: the pod could not be made\n")]})
    assert st.transfer(m, "work", "ct1", move=True, run=host.run, run_stream=host.run_stream, out=lines.append) == 1
    text = "\n".join(lines)
    assert "was imported on ct1 as work, but its start there failed (exit 1)" in text, text
    assert "start it there and finish the move: sandbox-ai session move work ct1 --finish" in text, text
    assert "hosts run ct1 -- resume" not in text, "never the half of a move to type"
    assert stopped == []


def test_c6_its_start_offered_again_right_here_finishes_the_move(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    states, calls, lines = ["running"], [], []
    monkeypatch.setattr(m, "status", lambda key, data: states[-1])
    monkeypatch.setattr(m, "pause", lambda key: calls.append("pause") or states.append("paused"))
    monkeypatch.setattr(m, "resume", lambda key: calls.append("thaw") or states.append("running"))
    monkeypatch.setattr(m, "stop", lambda key: calls.append("stop") or states.append("stopped"))
    asked = []
    monkeypatch.setattr(m.launcher().FIXES, "step_asked", lambda what, words, *a, **k: asked.append(what) or True)
    host = Target([CHECKED], {("session", "resume"): [(1, "", "a build failed\n"), (0, "", "")]})
    assert st.transfer(m, "work", "ct1", move=True, run=host.run, run_stream=host.run_stream, out=lines.append) == 0
    assert asked == ["start work on ct1 again and finish the move"], asked
    assert calls == ["pause", "stop"], "held paused while it was asked, stopped once it ran there: never thawed"
    assert "runs on ct1 as work, its conversation continued" in "\n".join(lines)


def test_c6_finish_starts_it_there_then_stops_it_here(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    calls, lines = [], []
    monkeypatch.setattr(m, "stop", lambda key: calls.append("stop"))
    host = Target([CHECKED], {("session", "status"): [(0, json.dumps({"state": "stopped", "id": "work-1"}), "")],
                              ("session", "resume"): [(0, "", "")]})
    assert finishing(st).finish(m, "work", "ct1", move=True, run=host.run, out=lines.append) == 0
    assert [c[:2] for c in host.calls] == [["session", "status"], ["session", "resume"]], host.calls
    text = "\n".join(lines)
    assert "work runs on ct1 as work" in text and calls == [], "a stopped session is not stopped again"
    assert "stopped here; its HOME stays until: sandbox-ai session delete work" in text, text


def test_c6_finish_never_starts_a_session_a_canary_marked_there(tmp_path, st, monkeypatch):
    """--finish is no way around the canary's gate: a session marked here (canary-mark) is kept there, stopped and
    marked, as the copy itself keeps it - never `session resume` there, nothing stopped here (test_canary_pause_rule
    scans for start_there without the gate before it)."""
    make_session(tmp_path)
    key = m.resolve("work")
    (m.session_dir(key) / "canary-mark").write_text("canary\na canary token was read\n")
    calls, lines = [], []
    monkeypatch.setattr(m, "stop", lambda key: calls.append("stop"))
    host = Target([CHECKED], {("session", "status"): [(0, json.dumps({"state": "stopped", "id": "work-1"}), "")]})
    assert finishing(st).finish(m, "work", "ct1", move=True, run=host.run, out=lines.append) == 0
    assert [c[:2] for c in host.calls] == [["session", "status"]], host.calls
    assert calls == [], "nothing stopped here: it stays where it was"
    assert "was imported on ct1 as work, not started" in "\n".join(lines), lines


def test_c6_finish_of_a_session_that_ran_on_here_never_deletes_it_unasked(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    calls, lines = [], []
    monkeypatch.setattr(m, "status", lambda key, data: "running")
    monkeypatch.setattr(m, "stop", lambda key: calls.append("stop"))
    monkeypatch.setattr(m, "delete", lambda key, yes=False: calls.append("delete"))
    host = Target([CHECKED], {("session", "status"): [(0, json.dumps({"state": "running", "id": "w"}), "")]})
    assert finishing(st).finish(m, "work", "ct1", move=True, delete_source=True, run=host.run, out=lines.append) == 0
    text = "\n".join(lines)
    assert calls == ["stop"] and ["session", "resume", "work"] not in host.calls, "running there: only stopped here"
    assert "what it did since then is only in its HOME here" in text, text
    assert "not deleted: its work since its state was sent is not on ct1" in text, text


def test_c6_finish_with_nothing_there_says_so_and_changes_nothing(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    calls, lines = [], []
    monkeypatch.setattr(m, "stop", lambda key: calls.append("stop"))
    host = Target([CHECKED], {("session", "status"): [(1, "", "sandbox-ai: No session named work\n")]})
    assert finishing(st).finish(m, "work", "ct1", move=True, run=host.run, out=lines.append) == 1
    assert "ct1 has no session work: nothing of work was kept there - move it without --finish" in lines[-1]
    assert calls == [] and ["session", "resume", "work"] not in host.calls


def test_c6_the_command_line_takes_finish_and_refuses_it_with_what_would_send_again(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    got = []
    monkeypatch.setattr(finishing(st), "finish", lambda *a, **k: got.append((a[1:], k)) or 0)
    assert m.cli(["move", "work", "ct1", "--as", "w2", "--finish", "--delete-source"]) == 0
    assert got[0][0][:3] == ("work", "ct1", "w2") and got[0][1]["move"] and got[0][1]["delete_source"], got
    try:
        m.cli(["copy", "work", "ct1", "--finish", "--with-workspace"])
    except ValueError as exc:
        assert "not with --with-workspace" in str(exc)
    else:
        raise AssertionError("refused")


# --- C7: after a dropped connection the target is asked whether it kept the session -----------------------------------

def test_c7_a_state_the_host_kept_before_the_connection_ended_goes_on_with_its_start(tmp_path, st):
    make_session(tmp_path)
    lines = []
    host = Target([CHECKED, BROKEN], {("session", "status"): [(0, json.dumps({"state": "stopped", "id": "w"}), "")],
                                      ("session", "resume"): [(0, "", "")]})
    host.events = [{"event": "phase", "phase": "importing"}]  # (it had read all of it)
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lines.append) == 0
    text = "\n".join(lines)
    assert "the connection to ct1 ended (exit status 255) while the state was on its way, but ct1 kept it, " \
           "complete, as work" in text, text
    assert "runs on ct1 as work" in text and "may have kept" not in text


def test_c7_a_host_without_the_session_kept_nothing_and_says_so_for_certain(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    lines = []
    host = Target([CHECKED, BROKEN], {("session", "status"): [(1, "", "No session named work\n")]})
    assert st.transfer(m, "work", "ct1", move=True, run=host.run, run_stream=host.run_stream, out=lines.append) == 1
    text = "\n".join(lines)
    assert "ct1 kept nothing of it (it has no session work of it); here the session is as it was - move it " \
           "again" in text, text
    # (it had not read all of it - no "importing" from it -: one look tells)
    assert [c for c in host.calls if c[:2] == ["session", "status"]] == [["session", "status", "work", "--json"]]
    assert ["session", "resume", "work"] not in host.calls


def test_c7_a_host_that_imports_still_is_looked_at_until_it_kept_it(tmp_path, st):
    found = [(1, "", "No session named work\n"), (1, "", "No session named work\n"),
             (0, json.dumps({"state": "stopped", "id": "new"}), "")]
    host = Target([CHECKED], {("session", "status"): found})
    slept = []
    assert finishing(st).kept_after_drop(m, "ct1", "work", host.run, whole=True, wait=60, step=5,
                                         sleep=slept.append, clock=lambda: len(slept) * 5) is True
    assert slept == [5, 5]
    # (a session it had before - replaced only once the new one is complete - is not the one that came)
    host = Target([CHECKED], {("session", "status"): [(0, json.dumps({"state": "stopped", "id": "old"}), "")]})
    assert finishing(st).kept_after_drop(m, "ct1", "work", host.run, before="old", whole=True, wait=10, step=5,
                                         sleep=slept.append, clock=lambda: len(slept) * 5) is False


def test_c7_a_host_that_does_not_answer_again_is_said_with_how_to_tell(tmp_path, st):
    make_session(tmp_path)
    lines = []
    host = Target([CHECKED, BROKEN], {("session", "status"): [(255, "", "ssh: connect to host: No route\n")]})
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lines.append) == 1
    text = "\n".join(lines)
    assert "ct1 does not answer now: whether it kept work cannot be told yet" in text, text
    assert "sandbox-ai hosts run ct1 -- session status work - there: finish it with --finish" in text, text


# --- C8: a duplicate that was made is never said to have failed -------------------------------------------------------

def test_c8_a_duplicate_whose_export_says_something_late_is_made_and_says_it(tmp_path, st, monkeypatch):
    make_session(tmp_path)

    def no_answer(key):
        raise ValueError("Podman does not answer")
    monkeypatch.setattr(m, "artex_not_exported", no_answer)
    monkeypatch.setattr(m, "artex_left_behind", lambda *a, **k: no_answer(None))
    result = st.duplicate(m, "work", "work-2")
    assert result["imported"] and m.load(result["id"])["name"] == "work-2"
    assert "after the copy: Podman does not answer" in result["warnings"], result["warnings"]


# --- an import that fails at its last step leaves no checkpoint of it -------------------------------------------------

def test_an_import_whose_save_fails_leaves_none_of_its_checkpoints(tmp_path, st, monkeypatch):
    from pathlib import Path
    _, workspace = make_session(tmp_path)
    Path(workspace, "main.py").write_text("print(1)\n")
    cp = st.module("checkpoints")
    cp.take(str(workspace), [{"host": str(workspace), "sandbox": "/work"}], kind="start", start="work", name="work",
            agent="claude")
    out = tmp_path / "state.tar.gz"
    st.export_state(m, "work", str(out))
    there = tmp_path / "there" / "proj"
    there.mkdir(parents=True)

    def full(key, data):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(m, "save", full)
    try:
        st.import_archive(m, out, "moved", [f"{workspace}={there}"])
    except ValueError as exc:
        assert "nothing was kept" in str(exc), exc
    else:
        raise AssertionError("refused")
    assert cp.listing(project=str(there)) == [], "a session that was not kept leaves no checkpoint of its own"
    assert not [p for p in cp.runs_dir().glob("*.json") if "moved" in p.read_text()]


def test_a_move_that_runs_there_but_cannot_be_stopped_here_names_what_stops_it(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    states, lines = ["running"], []
    monkeypatch.setattr(m, "status", lambda key, data: states[-1])
    monkeypatch.setattr(m, "pause", lambda key: states.append("paused"))
    monkeypatch.setattr(m, "resume", lambda key: states.append("running"))

    def refused(key):
        raise ValueError("Podman does not answer: work cannot be stopped now")
    monkeypatch.setattr(m, "stop", refused)
    host = Target([CHECKED], {("session", "resume"): [(0, "", "")]})
    assert st.transfer(m, "work", "ct1", move=True, run=host.run, run_stream=host.run_stream, out=lines.append) == 1
    assert "work runs on ct1 as work, but it could not be stopped here (Podman does not answer: work cannot be " \
           "stopped now): sandbox-ai session move work ct1 --finish" in "\n".join(lines), lines


def test_a_config_only_move_that_cannot_stop_it_here_names_what_does(tmp_path, st, monkeypatch):
    make_session(tmp_path)

    def run(host, args, timeout=120, input=None):
        return (1, "", "sandbox-ai session: No session named work\n") if args[:2] == ["session", "plan"] else (0, "", "")

    def refused(name, *a, **k):
        raise ValueError("Podman does not answer: work cannot be stopped now")
    monkeypatch.setattr(m, "stop", refused)
    lines = []
    assert m.copy_to_host("work", "ct1", move=True, run=run, out=lines.append) == 1
    assert "work runs on ct1 as work, but it could not be stopped here (Podman does not answer: work cannot be " \
           "stopped now): sandbox-ai session move work ct1 --finish" in "\n".join(lines), lines
