"""The Approvals page's Allowed tab (user 2026-12-01: "the Erlaubt tab shows a strange order, and it seems a lot of
allowed approvals are missing"): the answered tabs list the newest ANSWER first (not the newest question: one that
waited longest for its answer sat among those asked later), in the same order for every run and every host, an answer
changed later (Deny on an allowed row: its .done is written again) moves to its new tab, an answer given but not yet
applied by the sandbox is what it was answered (an Allow showed as refused), and the questions of an MCP server's own
state directory (its gateway's tool calls: the command line lists them, `approvals allow` answers them) are listed."""
import json
import os
import time

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from sandbox_ai_app import backend, pages, short_notices, widgets  # noqa: E402

BASE = 1_780_000_000


@pytest.fixture
def env(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    monkeypatch.setattr(short_notices, "SHOWN", [])
    return tmp_path


def stamp(seconds):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(seconds))


def fake_run(env, name="opencode-1"):
    directory = env / "runtime" / "sandbox-ai" / "runs" / name
    (directory / "approvals").mkdir(parents=True)
    (env / "project").mkdir(exist_ok=True)
    (directory / "run.json").write_text(json.dumps({
        "run": name, "agent": "opencode", "backend": "podman", "workspace": str(env / "project"), "pid": os.getpid(),
        "session": None, "session_dir": str(env / "s" / name), "started": "2026-11-17T04:00:00Z", "proxy": True,
        "ask": "on", "ask_timeout": 60}))
    return directory / "approvals"


def ask(directory, ident, asked, **fields):
    (directory / f"{ident}.json").write_text(json.dumps({
        "id": ident, "time": stamp(asked), "timeout": 60, "kind": "connect", "destination": "192.0.2.7:8443",
        "address": "192.0.2.7", "port": 8443, **fields}))


def answer(directory, ident, asked, answered, decision="allow", scope="run", **fields):
    """A question asked at ASKED, answered at ANSWERED (its .done's modification time, as the supervisor writes it)."""
    ask(directory, ident, asked, **fields)
    done = directory / f"{ident}.done"
    done.write_text(json.dumps({"id": ident, "decision": decision, "scope": scope, "reason": "answered"}))
    os.utime(done, (answered, answered))


@pytest.fixture
def page(qapp, env):
    made = pages.ApprovalsPage(backend.SandboxAI(), interval=0, remote_interval=0)
    yield made
    made.timer.stop()
    made.blocked.timer.stop()
    made.deleteLater()


def choose(page, key):
    page.state_tabs.setCurrentIndex([page.state_tabs.tabData(i) for i in range(page.state_tabs.count())].index(key))


def shown_ids(page):
    return [pages.row_key(page.open, row)[2] for row in range(page.open.rowCount())]


class StoppedClock:
    """The page's `time` module with a clock that stands still: the times a test writes and the "N s ago" the page
    says are then counted from one instant (a slow runner moved the real clock on between the two: "11 s ago")."""

    def __init__(self, now):
        self.now = now

    def time(self):
        return self.now

    def __getattr__(self, name):
        return getattr(time, name)


def test_the_allowed_tab_lists_the_newest_answer_first_not_the_newest_question(env, page, monkeypatch):
    directory = fake_run(env)
    now = int(time.time())
    monkeypatch.setattr(pages, "time", StoppedClock(now))
    # asked 1, 2, 3 - answered in the order 2, 3, 1: the first one waited longest
    answer(directory, f"{BASE + 1}-7-1", now - 900, now - 10)
    answer(directory, f"{BASE + 2}-7-2", now - 800, now - 300)
    answer(directory, f"{BASE + 3}-7-3", now - 700, now - 100)
    page.poll()
    choose(page, "allowed")
    assert shown_ids(page) == [f"{BASE + 1}-7-1", f"{BASE + 3}-7-3", f"{BASE + 2}-7-2"]
    # (what the Asked cell says is still when it was asked; its tooltip says when it was answered)
    assert "10 s ago" in page.open.item(0, 3).toolTip() and "5 min ago" in page.open.item(2, 3).toolTip()


def test_answers_of_one_second_and_of_several_runs_keep_one_order(env, page):
    first, second = fake_run(env, "a-run"), fake_run(env, "b-run")
    now = int(time.time()) - 100
    for index in range(1, 4):  # three answers in the same second in each run
        answer(first, f"{BASE + index}-5-{index}", now - 50 + index, now)
        answer(second, f"{BASE + index}-9-{index}", now - 50 + index, now)
    page.poll()
    choose(page, "allowed")
    wanted = [f"{BASE + 3}-9-3", f"{BASE + 3}-5-3", f"{BASE + 2}-9-2", f"{BASE + 2}-5-2", f"{BASE + 1}-9-1",
              f"{BASE + 1}-5-1"]
    assert shown_ids(page) == wanted
    page.poll()
    page.show_all()
    assert shown_ids(page) == wanted, "the same at every look"


def test_an_answer_of_another_host_is_ordered_with_this_machines(env, page):
    directory = fake_run(env)
    now = int(time.time())
    answer(directory, f"{BASE + 1}-7-1", now - 500, now - 100)
    answer(directory, f"{BASE + 2}-7-2", now - 400, now - 300)
    far = [{"id": f"{BASE + 5}-3-1", "run": "far-1", "sandbox": "far-1", "kind": "connect", "time": stamp(now - 900),
            "question": "connection to 192.0.2.50:443", "state": "allowed", "answered": stamp(now - 200),
            "result": {"decision": "allow", "scope": "run"}},
           {"id": f"{BASE + 6}-3-2", "run": "far-1", "sandbox": "far-1", "kind": "connect", "time": stamp(now - 100),
            "question": "connection to 192.0.2.51:443", "state": "allowed", "answered": stamp(now - 400),
            "result": {"decision": "allow", "scope": "run"}}]
    page.remote["far"] = backend.remote_questions("far", far, page.sai.question_id)
    page.poll()
    choose(page, "allowed")
    assert shown_ids(page) == [f"{BASE + 1}-7-1", f"{BASE + 5}-3-1", f"{BASE + 2}-7-2", f"{BASE + 6}-3-2"]


def test_a_decision_changed_later_moves_the_row_to_its_new_tab(env, page):
    """Deny on an allowed row (approvals deny ID) writes its .done again: the page read it once and kept it."""
    directory = fake_run(env)
    now = int(time.time())
    answer(directory, f"{BASE + 1}-7-1", now - 500, now - 400)
    page.poll()
    choose(page, "allowed")
    assert shown_ids(page) == [f"{BASE + 1}-7-1"]
    done = directory / f"{BASE + 1}-7-1.done"
    done.write_text(json.dumps({"id": f"{BASE + 1}-7-1", "decision": "deny", "scope": "run", "reason": "answered",
                                "changed": stamp(now)}))
    time.sleep(0.05)  # (a directory and files that changed within the quiet time are read again)
    os.utime(done, (now, now))
    os.utime(directory, (now, now))
    page.poll()
    assert shown_ids(page) == [], "no longer allowed"
    choose(page, "refused")
    assert shown_ids(page) == [f"{BASE + 1}-7-1"]


def test_an_allow_the_sandbox_has_not_applied_yet_is_allowed_not_refused(env, page):
    directory = fake_run(env)
    now = int(time.time())
    ask(directory, f"{BASE + 1}-7-1", now - 50)
    given = directory / f"{BASE + 1}-7-1.answer"
    given.write_text(json.dumps({"decision": "allow", "scope": "run"}))
    os.utime(given, (now - 5, now - 5))
    page.poll()
    choose(page, "refused")
    assert shown_ids(page) == []
    choose(page, "allowed")
    assert shown_ids(page) == [f"{BASE + 1}-7-1"] and page.open.item(0, 4).text() == "allowed (for this run)"


def test_the_questions_of_an_mcp_servers_state_directory_are_listed_too(env, page):
    """The gateway of an MCP server run on its own (not inside a sandbox's broker) asks into its state directory:
    `sandbox-ai approvals list` lists them (asking_runs) and the page did not."""
    directory = fake_run(env, "claude-1")
    fake_run(env, "mcp-search")  # (the server's own sandbox: a server that runs has its run, as asking_runs reads it)
    gateway =env / "state" / "sandbox-ai" / "mcp" / "search" / "approvals"
    gateway.mkdir(parents=True)
    now = int(time.time())
    answer(directory, f"{BASE + 1}-7-1", now - 500, now - 400)
    answer(gateway, f"{BASE + 2}-8-1", now - 300, now - 20, kind="mcp", server="search", tool="web_search",
           reason="a tool call is asked by rule ask")
    page.poll()
    choose(page, "allowed")
    assert shown_ids(page) == [f"{BASE + 2}-8-1", f"{BASE + 1}-7-1"]
