"""User 2026-12-26 (their 0.2.87): "mir scheint das die einträge bei verbindungen freigeben jetzt immer schwanken in
ihrer position" - "die liste sich mit den sekunden ändert". The rows of the Approvals page keep their order from one
second to the next: a row moves only when the human sorts by another column or a new question comes.

The cause: the Asked and Time left cells are set every second, row by row, while the table is sorted by one of them
(a header the human clicked once: the window's state keeps it for every later start). Each set moved its row at once
(Qt's QTableWidget re-sorts a changed cell by itself), against rows whose cells still had the second before - of
questions asked in the same second, the first set went below the others, the next tick back: the rows swapped every
second. And rows equal by every sort value (asked in the same second, the same ids in two runs) were listed in the
order the runs and hosts were read in."""
import json
import os
import time

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")
from PySide6.QtCore import Qt  # noqa: E402

from sandbox_ai_app import backend, pages, short_notices, widgets  # noqa: E402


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


def fake_run(env, name="opencode-1"):
    directory = env / "runtime" / "sandbox-ai" / "runs" / name
    (directory / "approvals").mkdir(parents=True)
    (env / "project").mkdir(exist_ok=True)
    (directory / "run.json").write_text(json.dumps({
        "run": name, "agent": "opencode", "backend": "podman", "workspace": str(env / "project"), "pid": os.getpid(),
        "session": None, "session_dir": str(env / "s" / name), "started": "2026-12-26T04:00:00Z", "proxy": True,
        "ask": "on", "ask_timeout": 60}))
    return directory / "approvals"


ASKED = 1766750000  # one second: every question of these tests was asked in it


def ask(directory, ident, address, timeout=60):
    (directory / f"{ident}.json").write_text(json.dumps({
        "id": ident, "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ASKED)), "timeout": timeout,
        "kind": "connect", "destination": f"{address}:443", "address": address, "port": 443}))


@pytest.fixture
def page(qapp, env):
    made = pages.ApprovalsPage(backend.SandboxAI(), interval=0, remote_interval=0)
    yield made
    made.timer.stop()
    made.blocked.timer.stop()
    made.deleteLater()


def order(page):
    return [widgets.row_key(page.open, row) for row in range(page.open.rowCount())]


@pytest.mark.parametrize("column", [3, 4], ids=["asked", "time-left"])
@pytest.mark.parametrize("descending", [False, True], ids=["ascending", "descending"])
def test_the_rows_keep_their_order_from_one_second_to_the_next(env, page, column, descending):
    directory = fake_run(env)
    for n in range(1, 6):
        ask(directory, f"{ASKED}-7-{n}", f"192.0.2.{n}")
    page.poll(now=ASKED + 5)
    assert page.open.rowCount() == 5
    # The human clicked the column's header (once: the window's state keeps it for every later start).
    page.open.sortByColumn(column, Qt.SortOrder.DescendingOrder if descending else Qt.SortOrder.AscendingOrder)
    first = order(page)
    for tick in range(6, 12):
        page.poll(now=ASKED + tick)
        assert order(page) == first, f"second {tick}: the rows moved, though nothing but the seconds changed"
    # A question with less time left still goes where its time puts it.
    ask(directory, f"{ASKED}-7-9", "192.0.2.9", timeout=20)
    page.poll(now=ASKED + 12)
    keys = order(page)
    if column == 4:
        assert keys.index((pages.LOCAL, "opencode-1", f"{ASKED}-7-9")) == (5 if descending else 0), keys
    assert [key for key in keys if key[2] != f"{ASKED}-7-9"] == first, "the others keep their order"
    for tick in range(13, 18):
        page.poll(now=ASKED + tick)
        assert order(page) == keys, f"second {tick}: the rows moved"


def test_the_order_given_stays_with_the_seconds(env, page):
    """No header clicked: the oldest on top, of one second the lowest id first - every second the same."""
    directory = fake_run(env)
    for n in (3, 1, 2):
        ask(directory, f"{ASKED}-7-{n}", f"192.0.2.{n}")
    page.poll(now=ASKED + 1)
    first = order(page)
    assert [key[2] for key in first] == [f"{ASKED}-7-{n}" for n in (1, 2, 3)]
    for tick in range(2, 8):
        page.poll(now=ASKED + tick)
        assert order(page) == first


def question(run, ident, host=None):
    host = host or pages.LOCAL
    q = {"id": ident, "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ASKED)), "timeout": 60,
         "kind": "connect", "destination": "192.0.2.1:443", "address": "192.0.2.1", "port": 443}
    return (host, run, {}, q)


@pytest.mark.parametrize("tab", ["open", "all"])
def test_rows_equal_in_time_and_id_are_listed_the_same_whatever_order_they_were_read_in(env, page, tab):
    """Two runs (and two hosts) that asked in the same second with the same id: never in the order they were read."""
    rows = [question("run-b", f"{ASKED}-7-1"), question("run-a", f"{ASKED}-7-1"),
            question("run-c", f"{ASKED}-7-1", host="beta"), question("run-c", f"{ASKED}-7-1", host="alpha")]
    page.state_tabs.setCurrentIndex([key for key, _ in pages.STATE_TABS].index(tab))
    page.show_open(rows, now=ASKED + 1)
    first = order(page)
    for shuffled in (rows[::-1], rows[1:] + rows[:1], [rows[2], rows[0], rows[3], rows[1]]):
        page.show_open(shuffled, now=ASKED + 1)
        assert order(page) == first, f"read in another order: {[(e[0], e[1]) for e in shuffled]}"
    assert [key[:2] for key in first][:2] == [(pages.LOCAL, "run-a"), (pages.LOCAL, "run-b")], \
        "this machine's first, then by the run's name"


def test_the_answered_tabs_list_answers_of_one_second_the_same_whatever_order_they_were_read_in(env, page):
    def answered(host, run, ident):
        entry = question(run, ident, host)
        entry[3].update(result={"decision": "allow", "scope": "once"}, state="allowed",
                        answered=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ASKED + 3)))
        return entry
    rows = [answered(pages.LOCAL, "run-b", f"{ASKED}-7-1"), answered(pages.LOCAL, "run-a", f"{ASKED}-7-1"),
            answered("beta", "run-c", f"{ASKED}-7-1"), answered("alpha", "run-c", f"{ASKED}-7-1")]
    page.state_tabs.setCurrentIndex([key for key, _ in pages.STATE_TABS].index("allowed"))
    page.show_open(rows, now=ASKED + 5)
    first = order(page)
    assert len(first) == 4
    for shuffled in (rows[::-1], rows[1:] + rows[:1], [rows[2], rows[0], rows[3], rows[1]]):
        page.show_open(shuffled, now=ASKED + 5)
        assert order(page) == first, f"read in another order: {[(e[0], e[1]) for e in shuffled]}"
