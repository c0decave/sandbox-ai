"""Approvals: a question of another host has the details a question of this machine has, and that host's answers are
in the same table (dead-end audit r3 A14, left open in r4).

Before: the details of a host's question were one line ("Asked on HOST: the answer goes there, over SSH.") - what
its run did with that address before was to be read on the host - and the history of a host was that host's printed
table as plain text in a box. Fakes: the host's sandbox-ai (host_questions, host_connections), nothing else."""
import time

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from sandbox_ai_app import backend  # noqa: E402
from test_approvals_answering_remote import CONNECTION, listed, select_of  # noqa: E402
from test_approvals_buttons import env, page  # noqa: E402,F401  (fixtures)

BASE = int(time.time())
LOOKUP = {"id": f"{BASE}-4711-1", "run": "claude-r", "sandbox": "claude-r", "kind": "dns", "name": "files.example.org",
          "question": "look up files.example.org", "max_scope": "always", "seconds_left": 40, "timeout": 60}
ANSWERED = [
    {"id": f"{BASE}-4711-7", "run": "claude-r", "sandbox": "claude-r", "kind": "dns", "name": "files.example.org",
     "question": "look up the name files.example.org", "time": "2026-11-16T10:00:00Z", "state": "allowed",
     "answered": "2026-11-16T10:00:05Z", "result": {"decision": "allow", "scope": "run", "reason": "answered"}},
    {"id": f"{BASE}-4711-8", "run": "claude-r", "sandbox": "claude-r", "kind": "connect", "destination": "192.0.2.9:22",
     "port": 22, "question": "connect to 192.0.2.9:22", "time": "2026-11-16T10:01:00Z", "state": "refused",
     "answered": "2026-11-16T10:01:05Z", "result": {"decision": "deny", "scope": "once", "reason": "answered"}},
]


def records(*destinations):
    return [{"time": f"2026-11-16T09:5{n}:00Z", "event": "connect", "destination": destination, "verdict": "allowed",
             "summary": f"connect {destination}"} for n, destination in enumerate(destinations)]


@pytest.fixture
def host(page, monkeypatch):  # noqa: F811
    """What was asked of the host: [(host, what, arguments)]; its connection log is LOG (a list to fill)."""
    asked, log = [], []
    monkeypatch.setattr(page.sai, "host_questions", lambda name, *a, **k: asked.append((name, "questions")) or
                        backend.remote_questions(name, ANSWERED + [dict(LOOKUP)], page.sai.question_id))

    def host_connections(name, source, tail=5000, since=None):
        asked.append((name, "connections", list(source)))
        if log and isinstance(log[0], Exception):
            raise log[0]
        return list(log)
    monkeypatch.setattr(page.sai, "host_connections", host_connections)
    monkeypatch.setattr(page.sai, "host_approvals_history", lambda *a, **k: pytest.fail("the printed table is not read"))
    page.asked, page.log = asked, log
    page.fill_hosts(["ct1"])
    return page


def test_a_hosts_connection_question_has_its_details_and_what_its_run_did_there_before(env, qapp, host, wait):  # noqa: F811
    host.log += records("192.0.2.7:8443", "192.0.2.99:443", "192.0.2.7:8443")
    listed(host, "ct1", CONNECTION)
    select_of(host, "ct1", CONNECTION["id"])
    assert wait(lambda: "192.0.2.7" in host.context.text())
    assert "Asked on" not in host.context.text() and "SSH" not in host.context.text()
    assert "Address 192.0.2.7, port 8443, protocol tcp." in host.context.text()
    assert ("ct1", "connections", ["claude-r"]) in host.asked, "read on the host that asked, of the run that asked"
    lines = host.context_log.toPlainText().splitlines()
    assert len(lines) == 2 and all("192.0.2.7:8443" in line for line in lines), "only what went to this address"
    assert not host.context_log.isHidden()


def test_a_hosts_lookup_says_the_name_and_that_nothing_went_there_yet(env, qapp, host, wait):  # noqa: F811
    listed(host, "ct1", LOOKUP)
    select_of(host, "ct1", LOOKUP["id"])
    assert wait(lambda: "files.example.org" in host.context.text())
    assert "Nothing is looked up before you answer" in host.context.text()
    assert "No earlier connections of this run to it in its log." in host.context.text()
    assert host.context_log.isHidden()


def test_a_host_that_does_not_answer_still_shows_what_the_question_says(env, qapp, host, wait):  # noqa: F811
    host.log.append(ValueError("ssh: no answer"))
    listed(host, "ct1", CONNECTION)
    select_of(host, "ct1", CONNECTION["id"])
    assert wait(lambda: "192.0.2.7" in host.context.text())
    assert "Address 192.0.2.7, port 8443" in host.context.text()
    assert "No earlier connections" not in host.context.text(), "not read is not none"


def test_the_details_of_a_hosts_question_are_read_once(env, qapp, host, wait):  # noqa: F811
    listed(host, "ct1", CONNECTION, LOOKUP)
    select_of(host, "ct1", CONNECTION["id"])
    assert wait(lambda: "192.0.2.7" in host.context.text())
    select_of(host, "ct1", LOOKUP["id"])
    assert wait(lambda: "files.example.org" in host.context.text())
    select_of(host, "ct1", CONNECTION["id"])
    assert wait(lambda: "192.0.2.7" in host.context.text())
    assert len([entry for entry in host.asked if entry[1] == "connections"]) == 2


def choose_history(page, name):  # noqa: F811
    page.history_host.setCurrentIndex(page.history_host.findData(name))
    page.history_host.activated.emit(page.history_host.currentIndex())


def test_a_hosts_answers_are_rows_of_the_history_table(env, qapp, host, wait):  # noqa: F811
    choose_history(host, "ct1")
    assert wait(lambda: host.history.rowCount() == 2)
    assert not host.history.isHidden() and host.history_text.isHidden(), "the table, not that host's printed text"
    rows = [[host.history.item(row, column).text() for column in range(host.history.columnCount())]
            for row in range(2)]
    assert [row[3] for row in rows] == ["denied", "allowed"], "the newest first; the open one is no answer"
    assert "192.0.2.9:22" in rows[0][2] and "files.example.org" in rows[1][2]
    assert "claude-r" in rows[0][1]
    assert ("ct1", "questions") in host.asked


def test_this_machines_answers_do_not_replace_a_hosts_and_come_back_with_this_machine(env, qapp, host, wait):  # noqa: F811
    choose_history(host, "ct1")
    assert wait(lambda: host.history.rowCount() == 2)
    host.show_history([])  # (what every scan of this machine's sandboxes does)
    assert host.history.rowCount() == 2
    choose_history(host, backend.LOCAL if hasattr(backend, "LOCAL") else host.history_host.itemData(0))
    assert host.history.rowCount() == 0 and not host.history.isHidden()


def test_a_host_without_an_answer_says_so_in_place_of_the_table(env, qapp, host, wait, monkeypatch):  # noqa: F811
    def nothing(name, *a, **k):
        raise ValueError("ssh: connect to host ct1 port 22: Connection refused")
    monkeypatch.setattr(host.sai, "host_questions", nothing)
    choose_history(host, "ct1")
    # (audit r5 S11: a notice with the host's fix beside it, no longer words in the text field)
    assert wait(lambda: "no answer" in host.history_note.text())
    assert not host.history_note.isHidden() and host.history_text.isHidden() and host.history.isHidden()
