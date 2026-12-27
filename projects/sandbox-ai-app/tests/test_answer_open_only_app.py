"""Approvals review 2026-12-21 r3 M6: an answer the app sends for a row it shows as open goes with --open-only, so
an answer given elsewhere meanwhile (the web, a notification, the CLI) is never silently changed; sandbox-ai then
says "no open question" and the row says No longer open. A host whose sandbox-ai is older (does not know the word)
gets the answer as before."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from sandbox_ai_app import backend  # noqa: E402
from test_approvals_buttons import CONNECT, env, fake_run, page, question, select  # noqa: E402,F401  (fixtures)


def test_the_backend_sends_open_only_where_the_copy_knows_it(env, qapp, monkeypatch):
    sai = backend.SandboxAI()
    seen = []
    monkeypatch.setattr(sai, "call", lambda *args, timeout=None: seen.append(args) or (0, "", ""))
    sai.answer("1763600000-8-1", "deny", "run", open_only=True)
    assert "--open-only" in seen[-1]
    sai.answer("1763600000-8-1", "deny", "run")
    assert "--open-only" not in seen[-1], "an answered row changes the run's decision (no --open-only)"


def test_an_open_row_of_this_machine_is_answered_open_only(env, qapp, page, wait, monkeypatch):
    directory = fake_run(env)
    question(directory, "1763600000-8-2", **CONNECT)
    page.poll()
    calls = []
    monkeypatch.setattr(page.sai, "answer", lambda *args, **kwargs: calls.append(kwargs) or (0, "done", ""))
    select(page, "1763600000-8-2")
    page.answer("deny", "run")
    assert wait(lambda: calls)
    assert calls[0].get("open_only") is True


# (--open-only comes with every restart answer: RESTART_ANSWERS_SINCE, 0.2.89 since 4f940cf29; the 0.2.88
# hotfix lacks it)
@pytest.mark.parametrize("version, sent", [("0.2.89", True), ("0.2.88", False), ("0.2.80", False)])
def test_another_hosts_open_row_gets_open_only_by_its_version(env, qapp, page, wait, monkeypatch, version, sent):
    remote = backend.RemoteQuestion("ct1", {"id": "1763600000-8-3", "run": "claude-r", "kind": "connect",
                                            "question": "connect to 192.0.2.7:8443", "max_scope": "run",
                                            "seconds_left": 40})
    monkeypatch.setattr(page.sai, "host_statuses", lambda cached=True: {"ct1": {"version": version}})
    argvs = []
    monkeypatch.setattr(page.sai, "host_answer", lambda host, argv, timeout=None: argvs.append(argv) or (0, "done", ""))
    page.questions[("ct1", "claude-r", "1763600000-8-3")] = ("claude-r", remote, "ct1")
    page.answer("deny", "run", entry=("claude-r", remote, "ct1"))
    assert wait(lambda: argvs)
    assert ("--open-only" in argvs[0]) is sent, argvs
