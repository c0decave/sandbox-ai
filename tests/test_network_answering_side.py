"""Network review 2 (user 2026-12-10: in a remote sandbox "Auflösen freigeben" was set, yet the agent said it did not
work): the ANSWERING side - what `sandbox-ai approvals allow` (which the app, the web interface and a phone run on the
host that runs the sandbox, over SSH) says when the sandbox did not apply the answer. The page shows "allowed" only
when the command succeeded, so the command must fail when the sandbox refused to open the addresses.
docs/design/network-approvals-local-remote.md (the answering side)."""
import json
import threading
import time

import pytest

import test_approvals_rework as rework
from test_approvals_rework import CONNECT, live, wait_for  # noqa: F401 - the fixture

net, rt, ap = rework.net, rework.rt, rework.ap
ADDRESS = "93.184.216.34"


def refusing(made, monkeypatch, why="the kill switch holds"):
    def refuse(request, ssh=True):
        raise ValueError(why)
    monkeypatch.setattr(made.network, "change", refuse)


def asked(made, kind, details, timeout=10):
    """Ask a question (a thread waits for its answer, as the sandbox's try does): (thread, results)."""
    made.timeout = timeout
    results = []
    thread = threading.Thread(target=lambda: results.append(made.ask(kind, details)), daemon=True)
    thread.start()
    return thread, results


def question_id(live):
    assert wait_for(lambda: len(list(live["approvals"].glob("*.json"))) == 1)
    return next(live["approvals"].glob("*.json")).stem


def test_a_lookup_the_sandbox_did_not_open_is_not_said_allowed(live, monkeypatch):
    made = live["broker"]
    refusing(made, monkeypatch)
    thread, results = asked(made, "dns", {"name": "files.example.org"})
    ident = question_id(live)
    lines = []
    with pytest.raises(ValueError) as failed:
        ap.answer(ident, "allow", "run", resolver=lambda host: [ADDRESS], out=lines.append, wait=2.0)
    thread.join(5)
    text = str(failed.value)
    assert "not allowed" in text and "the sandbox did not apply it" in text and "the kill switch holds" in text, text
    assert not any("allow (run)" in line or "allow (once)" in line for line in lines), "no line says it is allowed"
    assert results[0]["decision"] == "deny", "and the agent's try failed too"


def test_a_connection_the_sandbox_did_not_open_is_not_said_allowed_either(live, monkeypatch):
    made = live["broker"]
    refusing(made, monkeypatch, "nft: no permission")
    thread, results = asked(made, "connect", CONNECT)
    ident = question_id(live)
    with pytest.raises(ValueError, match="the sandbox did not apply it .*nft: no permission"):
        ap.answer(ident, "allow", "run", out=lambda line: None, wait=2.0)
    thread.join(5)
    assert results[0]["decision"] == "deny"


def test_the_command_line_exits_with_an_error_and_says_why(live, monkeypatch, capsys):
    made = live["broker"]
    refusing(made, monkeypatch)
    thread, _ = asked(made, "connect", CONNECT)
    ident = question_id(live)
    monkeypatch.setattr(ap, "PIN_WAIT", 2.0)
    status = ap.main(["allow", ident, "--scope", "run"], out=lambda line: None)
    thread.join(5)
    assert status == 1
    assert "the sandbox did not apply it" in capsys.readouterr().err


def test_an_allowed_connection_says_so_once_the_sandbox_applied_it(live, monkeypatch):
    made = live["broker"]
    applied = []
    monkeypatch.setattr(made.network, "change", lambda request, ssh=True: applied.append(request))
    thread, results = asked(made, "connect", CONNECT)
    ident = question_id(live)
    lines = []
    ap.answer(ident, "allow", "run", out=lines.append, wait=2.0)
    thread.join(5)
    assert applied, "the sandbox opened it before the command said so"
    assert results[0]["decision"] == "allow"
    assert any("allow (run)" in line for line in lines), lines


def test_a_late_answer_is_confirmed_too(live, monkeypatch):
    """Nobody answered in time (the try failed); the late allow is applied by the supervisor's late loop (once a
    second): the command waits for it and says so - a refused one is an error then as well."""
    made = live["broker"]
    made.late_poll = 0.05
    refusing(made, monkeypatch)
    assert made.ask("connect", CONNECT)["decision"] == "deny"  # (times out, 0.3 s)
    ident = question_id(live)
    with pytest.raises(ValueError, match="the sandbox did not apply it"):
        ap.answer(ident, "allow", "run", out=lambda line: None, wait=3.0)
