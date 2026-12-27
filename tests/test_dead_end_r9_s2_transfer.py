"""Dead-end round 9, slice 2: a session's copy, move, import and duplicate do the next step they named - attach to it
where it runs now, continue an imported one, stop a move's source again, thaw a held one again, stop the running
session an import replaces - asked once on a terminal; without one the lines stand as they were."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_session_state import Host, export, isolated, m, make_session, st  # noqa: E402,F401
from test_session_state_transfer import StreamHost  # noqa: E402
from test_session_transfer_review2 import hold_rig  # noqa: E402

FIXES = m.launcher().FIXES


def on_terminal(monkeypatch, says):
    """FIXES on a terminal whose human answers SAYS(question); the questions asked and the commands run."""
    asked, ran = [], []
    monkeypatch.setattr(FIXES, "on_terminal", lambda: True)
    monkeypatch.setattr(FIXES, "answer", lambda question, read=None: asked.append(question) or says(question))
    monkeypatch.setattr(FIXES, "run_one", lambda command, terminal=False: ran.append(command) or (0, []))
    return asked, ran


def test_a_copy_to_a_host_offers_to_attach_to_it_there(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    host, lines = StreamHost(), []
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lines.append) == 0
    assert "attach: sandbox-ai hosts run ct1 -- session attach work" in " ".join(lines)
    asked, ran = on_terminal(monkeypatch, lambda question: "" if "attach to" in question else "n")
    host = StreamHost()
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lines.append,
                       replace=True) == 0
    assert ran == [["sandbox-ai", "hosts", "run", "ct1", "--", "session", "attach", "work"]], (asked, ran)
    assert asked[-1].startswith("attach to work on ct1 now") and asked[-1].endswith("[Y/n]")


def test_a_relayed_move_stops_its_source_again_and_offers_the_attach_there(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    export(st, tmp_path)[1].rename(tmp_path / "state.tar.gz")
    argv, run, ran = hold_rig(tmp_path, st, monkeypatch)
    stops = []

    def run_(host, words, timeout=120, **kw):
        if list(words) == ["session", "stop", "work"] and host == "far":
            stops.append(host)
            return (1, "", "podman: timeout") if len(stops) == 1 else (0, "", "")
        return run(host, words, timeout=timeout, **kw)
    said = []
    assert st.relay(m, "far", "work", "near", move=True, argv=argv, run=run_, out=said.append) == 1
    assert any("could not be stopped on far" in line for line in said) and stops == ["far"]
    stops.clear()
    asked, commands = on_terminal(monkeypatch, lambda question: "" if "again" in question or "attach" in question
                                  else "n")
    assert st.relay(m, "far", "work", "near", move=True, argv=argv, run=run_, out=said.append, replace=True,
                    source_ask=lambda question: "n") == 0
    assert stops == ["far", "far"] and any("stop work on far again now" in question for question in asked), asked
    assert ["sandbox-ai", "hosts", "run", "near", "--", "session", "attach", "work"] in commands


def test_an_import_offers_to_continue_the_session_it_made(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    _, out = export(st, tmp_path)
    lines = []
    assert m.cli(["import", str(out), "--as", "second", "--yes"]) == 0  # (no terminal: the line only)
    asked, ran = on_terminal(monkeypatch, lambda question: "")
    assert m.cli(["import", str(out), "--as", "third", "--yes"]) == 0
    assert ran == [["sandbox-ai", "resume", "third"]] and asked[-1].startswith("continue third now")


def test_an_import_over_a_running_session_stops_it_after_a_no_first_question(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    _, out = export(st, tmp_path)
    stopped = []
    monkeypatch.setattr(m, "status", lambda key, data=None: "stopped" if stopped else "running")
    monkeypatch.setattr(m, "stop", lambda key, *rest, **more: stopped.append(key) or 0)
    with pytest.raises(ValueError, match="here runs: stop it first"):
        m.cli(["import", str(out), "--replace", "--yes"])
    asked, _ = on_terminal(monkeypatch, lambda question: "n" if "continue" in question else "y")
    assert m.cli(["import", str(out), "--replace", "--yes"]) == 0
    assert stopped == ["work"] and asked[0].endswith("stop it, then replace it? [y/N]")
