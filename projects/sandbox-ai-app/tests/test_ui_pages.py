"""Split out of test_ui.py: test_ui_pages."""
import json  # noqa: F401
import os  # noqa: F401
import pytest  # noqa: F401
import subprocess  # noqa: F401
import sys  # noqa: F401
import time  # noqa: F401
from PySide6 import QtCore  # noqa: F401
from PySide6 import QtGui  # noqa: F401
from PySide6.QtCore import Qt  # noqa: F401
from conftest import read_now  # noqa: F401
from conftest import settle_files  # noqa: F401
from pathlib import Path  # noqa: F401
from sandbox_ai_app import backend  # noqa: F401
from sandbox_ai_app import theme  # noqa: F401
from sandbox_ai_app import widgets  # noqa: F401
from test_ui import (  # noqa: F401
    QtWidgets, ask, close_modals_after, copy, env, fake_run, open_dialog, pytestmark, row_of, texts, window,
)


def test_fill_keeps_row_keys_and_the_selection_across_sorting(qapp):
    t = widgets.table(["Name", "Count"], numeric=(1,))
    widgets.fill(t, [["b", 2], ["a", 1], ["c", 3]], keys=["kb", "ka", "kc"])
    assert [t.item(r, 0).text() for r in range(3)] == ["b", "a", "c"], "the order given, until a header is clicked"
    t.sortByColumn(0, Qt.SortOrder.AscendingOrder)
    assert [t.item(r, 0).text() for r in range(3)] == ["a", "b", "c"]
    assert [widgets.row_key(t, r) for r in range(3)] == ["ka", "kb", "kc"]
    t.selectRow(widgets.find_row(t, "kc"))
    widgets.fill(t, [["c", 3], ["d", 4], ["a", 1]], keys=["kc", "kd", "ka"])
    assert widgets.selected_keys(t) == ["kc"] and t.item(widgets.selected_rows(t)[0], 0).text() == "c"
    widgets.fill(t, [["d", 4], ["a", 1]], keys=["kd", "ka"])
    assert widgets.selected_keys(t) == [], "a selected row that is gone leaves nothing selected, not its successor"
    widgets.bars(t, 1, [4, 1])
    assert t.item(widgets.find_row(t, "kd"), 1).data(widgets.BAR_ROLE) == 1.0
    assert t.item(widgets.find_row(t, "ka"), 1).data(widgets.BAR_ROLE) == 0.25


# -- the existing pages --


def test_pages_and_preview(window, env):
    # (Start is one entry: its two views, Board and Expert, are under it - test_start_merge_page.py)
    assert [window.nav.item(i).text() for i in range(window.nav.count())] == [
        "PROJECT", "Board", "Sessions", "Terminals", "Approvals", "MANAGE",
        "File manager", "Kits & plugins", "MCP servers", "LLM servers", "Images", "Credentials", "Teams", "Prompts",
        "MONITORING",
        "Connections", "Activity", "LLM traffic", "Statistics", "System monitor",
        "SYSTEM", "System", "Hosts", "Help"]
    launch = window.launch  # the Expert view of the Start page: its fields are the board's start

    def set_fields():
        launch.agent.setCurrentText("codex")
        launch.form.widgets["--dangerously-skip-permissions"].setChecked(True)
        launch.form.widgets["--allow-host"].set_value(["example.org"])
        launch.form.widgets["--profile"].boxes["development"].setChecked(True)
        launch.agent_args.setText("--model gpt")
        window.start_link.flush()
    set_fields()
    assert launch.preview.toPlainText() == ("sandbox-ai codex --profile development --allow-host example.org "
                                            "--dangerously-skip-permissions -- --model gpt")
    assert launch.start() is False, "no workspace: the app's own folder never becomes /work (review 5, M3)"
    # (the folder is asked right there since dead-end R02 - none chosen here: nothing started, no "Not started" box)
    assert not window.started and not [shown for shown in widgets.SHOWN if shown[0] == "Not started"]
    window.set_project(str(env))  # the project's own start: its folder is the workspace
    set_fields()
    launch.start()
    started = window.started[-1]
    assert started[0] == "term" and started[2:4] == ["-I", str(window.sai.directory / "main.py")]
    assert started[4:] == ["codex", "--workspace", str(env), "--profile", "development", "--allow-host", "example.org",
                           "--dangerously-skip-permissions", "--no-config", "--workspaces-as-given", "--", "--model",
                           "gpt"]


def test_the_intro_can_be_watched_again(window, qapp):
    """Help > Watch the intro again and the button in Settings play it over the window, skippable as at the
    start; no setting changes and the guided tour is not offered for it."""
    before, offered = window.sai.settings(), window.state.get("tour_offered", False)
    window.actions["intro"].trigger()
    played = window.intro
    assert played is not None and not played.isHidden() and played.geometry() == window.rect()
    window.actions["intro"].trigger()
    assert window.intro is played, "one at a time"
    played.skip()
    dialog = window.settings_dialog()
    dialog.replay.click()
    assert dialog.result() == QtWidgets.QDialog.DialogCode.Accepted, "the dialog makes way for it"
    assert window.intro is not played and not window.intro.isHidden()
    window.intro.skip()
    assert window.sai.settings() == before and window.state.get("tour_offered", False) == offered


def test_watching_the_intro_again_plays_the_next_one_of_the_rotation(window, qapp):
    """Help > Watch the intro again (and the button in Settings): the next intro of the rotation, remembered in the
    window's state (state.json) like a start; with one chosen in Settings > Appearance, that one."""
    from sandbox_ai_app import intro_choice as IC
    window.state.set(IC.STATE_KEY, "glass")
    played = []
    for _ in range(len(IC.IDS)):
        window.actions["intro"].trigger()
        played.append(window.intro.which)
        assert window.state.get(IC.STATE_KEY) == window.intro.which
        window.intro.skip()
    assert played == ["city", "vault", "classic", "glass"]
    window.sai.save_setting(IC.SETTING, "city")
    dialog = window.settings_dialog()
    dialog.replay.click()
    assert window.intro.which == "city"
    window.intro.skip()


def test_profile_round_trip_through_the_form(window):
    launch = window.launch
    window.sai.save_profile("p", "opencode", ["-o", "--gpu", "dri", "-w", "/tmp/x"])
    launch.refresh_profiles()
    launch.profile.setCurrentText("p")
    launch.load_profile()
    assert launch.agent.currentText() == "opencode"
    assert launch.form.widgets["--offline"].isChecked() and launch.form.widgets["--gpu"].currentText() == "dri"
    assert launch.argv() == ["--workspace", "/tmp/x", "--gpu", "dri", "--offline"]
    assert launch.workspace() == "/tmp/x"


def test_loading_a_profile_keeps_the_projects_workspace(window, env):
    """Regression: a profile without --workspace emptied the form's workspace, so the start ran in whatever folder
    the terminal opened in (the launcher's default workspace) instead of the current project."""
    project = env / "project"
    project.mkdir()
    launch = window.launch
    window.set_project(str(project))
    window.sai.save_profile("pypi", "codex", ["--allow-pypi"])
    window.sai.save_profile("elsewhere", "codex", ["-w", "/tmp/x"])
    launch.refresh_profiles()
    launch.profile.setCurrentText("pypi")
    launch.load_profile()
    assert launch.argv() == ["--workspace", str(project), "--allow-pypi"] and launch.workspace() == str(project)
    launch.start()
    assert window.started[-1][4:] == ["codex", "--workspace", str(project), "--allow-pypi", "--no-config",
                                      "--workspaces-as-given"]
    launch.profile.setCurrentText("elsewhere")
    launch.load_profile()
    assert launch.workspace() == "/tmp/x", "a profile's own workspace wins"


def test_connections_page_shows_a_log(window, env, wait):
    logs = env / "state" / "sandbox-ai" / "logs" / "app-123"
    logs.mkdir(parents=True)
    (logs / "connections-20261103-x.jsonl").write_text("\n".join(json.dumps(r) for r in [
        {"time": "t1", "event": "http", "method": "GET", "url": "https://a/x", "status": 200},
        {"time": "t2", "event": "denied", "destination": "192.0.2.1:22", "reason": "SSH"}]) + "\n")
    page = window.connections
    page.parsed.setChecked(True)  # (the records as sandbox-ai keeps them; the wire: test_wire_view_app.py)
    page.refresh_directories()  # read in a thread
    assert wait(lambda: page.table.rowCount() == 2)
    page.f_outcome.setCurrentIndex(page.f_outcome.findData("problems"))  # (0.2.86: was "only refused and errors")
    assert page.table.rowCount() == 1 and page.table.item(0, 1).text() == "denied"
    page.table.selectRow(0)
    assert '"reason": "SSH"' in page.detail.toPlainText()
    # Sorted, a row still shows its own record (here: "denied" moves above "http").
    page.f_outcome.setCurrentIndex(0)
    page.table.sortByColumn(1, Qt.SortOrder.AscendingOrder)
    assert '"reason": "SSH"' in page.detail.toPlainText(), "the selection stays on its record across a refill"
    page.detail.clear()
    page.table.clearSelection()
    page.table.selectRow(row_of(page.table, "denied", 1))
    assert '"reason": "SSH"' in page.detail.toPlainText()
    page.table.selectRow(row_of(page.table, "http", 1))
    assert "https://a/x" in page.detail.toPlainText()


def test_connections_follow_past_5000_records_and_only_while_shown(window, env, monkeypatch, wait):
    logs = env / "state" / "sandbox-ai" / "logs" / "app-9"
    logs.mkdir(parents=True)
    log = logs / "connections-1.jsonl"
    log.write_text("".join(json.dumps({"time": f"t{i}", "event": "http", "url": f"https://pypi.org/{i}"}) + "\n"
                           for i in range(5000)))
    page = window.connections
    page.refresh_directories()
    assert wait(lambda: page.table.rowCount() == 5000, 30)

    def append(when):
        with open(log, "a") as stream:
            stream.write(json.dumps({"time": when, "event": "denied", "destination": "203.0.113.66:443"}) + "\n")
    append("t-new")
    page.load()
    assert wait(lambda: not widgets.busy(page), 30)
    assert page.table.rowCount() == 5000 and page.table.item(4999, 0).text() == "t-new"
    page.table.selectRow(4999)
    reads = []
    real = backend.read_connections
    monkeypatch.setattr(backend, "read_connections", lambda *a, **k: reads.append(a) or real(*a, **k))
    page.load()
    assert wait(lambda: not widgets.busy(page))
    assert reads == [], "an unchanged log is not read again"
    append("t-newer")
    assert not page.isVisible()
    page.tick()
    assert reads == [], "a hidden page does not read the log"
    page.load()
    assert wait(lambda: not widgets.busy(page), 30)
    assert len(reads) == 1 and page.table.item(4999, 0).text() == "t-newer"
    selected = widgets.selected_rows(page.table)
    assert len(selected) == 1 and page.record_of(selected[0])["time"] == "t-new", "the selection stays on its record"



def test_connections_follow_reads_at_its_interval_and_appends_what_came(window, env, monkeypatch, wait):
    """Regression: with follow on, every finished read started the next at once - up to 16 MiB read and 5000
    rows refilled again and again (about a second of GUI thread each time). The next read waits for the
    interval, and records appended to the log are added to the table, not refilled."""
    from sandbox_ai_app import ui
    logs = env / "state" / "sandbox-ai" / "logs" / "app-follow"
    logs.mkdir(parents=True)
    log = logs / "connections-1.jsonl"
    log.write_text("".join(json.dumps({"time": f"t{i}", "event": "http", "url": f"https://a/{i}"}) + "\n"
                           for i in range(300)))
    page = window.connections
    page.timer.setInterval(60000)  # the test drives the ticks
    window.show()
    window.show_page("connections")
    assert page.isVisible() and page.follow.isChecked()
    page.refresh_directories()
    assert wait(lambda: page.table.rowCount() == 300 and not widgets.busy(page), 30)
    loads, fills = [], []
    real_load, real_fill = page.load, ui.fill
    monkeypatch.setattr(page, "load", lambda: loads.append(1) or real_load())
    monkeypatch.setattr(ui, "fill", lambda *a, **k: fills.append(1) or real_fill(*a, **k))
    with open(log, "a") as stream:
        stream.write("".join(json.dumps({"time": f"n{i}", "event": "denied", "destination": "192.0.2.9:22"}) + "\n"
                             for i in range(3)))
        stream.write('{"time": "half a line')  # being written: read once it is complete
    page.tick()
    assert wait(lambda: page.table.rowCount() == 303 and not widgets.busy(page), 30)
    wait(lambda: False, 0.5)
    assert len(loads) == 1, "no read right after a read: the next one waits for the interval"
    assert fills == [], "appended records are added to the table, it is not filled again"
    assert [page.table.item(r, 0).text() for r in (299, 300, 302)] == ["t299", "n0", "n2"]
    assert page.table.item(302, 1).text() == "denied"
    page.table.selectRow(301)
    assert page.record_of(301)["time"] == "n1"
    with open(log, "a") as stream:
        stream.write('"}\n')
    page.tick()
    assert wait(lambda: page.table.rowCount() == 304, 30) and fills == []
    assert page.record_of(303) == {"time": "half a line"}
    assert page.record_of(widgets.selected_rows(page.table)[0])["time"] == "n1", "the selection stays"
    page.filter.setText("n1")
    assert page.table.rowCount() == 304, "typing filters after a pause (FILTER_PAUSE), not at every key"
    assert wait(lambda: page.table.rowCount() == 1, 5), "a filter change fills the table again"


def test_sandboxes_page_of_a_test_ignores_launchers_others_started(window, tmp_path):
    """The Sessions page reads this account's launcher processes from /proc: on a machine where other sessions run
    sandbox-ai (or its tests) at the same time, their launchers were rows of the tests' pages, and the tests that
    count rows failed now and then (conftest.only_this_sessions_launchers). A launcher this test run did not start
    (here: another session's, with a HOME of its own, left to init by a shell that exits at once) is not one of the
    tests' rows."""
    script = tmp_path / "agent_sandbox.py"
    script.write_text("import time\ntime.sleep(60)\n")
    subprocess.run(["sh", "-c", f'"{sys.executable}" "{script}" claude --workspace "{tmp_path}" >/dev/null 2>&1 &'],
                   check=True, env={**os.environ, "HOME": str(tmp_path / "another-session")})
    stranger = None
    try:
        deadline = time.monotonic() + 10
        while stranger is None and time.monotonic() < deadline:
            for entry in Path("/proc").iterdir():
                try:
                    if entry.name.isdigit() and str(script).encode() in (entry / "cmdline").read_bytes():
                        stranger = int(entry.name)
                except OSError:
                    pass
            time.sleep(0.02)
        assert stranger is not None, "the stranger launcher did not start"
        read_now(window.sandboxes)
        assert window.sandboxes.table.rowCount() == 0
        assert all(pid != stranger for pid, *_ in backend.launcher_processes())
    finally:
        if stranger is not None:
            try:
                os.kill(stranger, 9)
            except ProcessLookupError:
                pass


def test_sandboxes_and_system_pages_build(window, wait):
    read_now(window.sandboxes)
    assert window.sandboxes.table.rowCount() == 0
    window.mcp.refresh()  # read in the background
    assert wait(lambda: window.mcp.servers.rowCount() >= 1, 15)


def test_sandboxes_lists_and_manages_the_other_hosts_starts(window, wait, monkeypatch):
    """Beside this account's own: the starts of the hosts of `sandbox-ai hosts` (read over SSH in the background),
    each row naming its host; pause, resume, stop, delete and attach run on that host (sandbox-ai there), each
    confirmation naming it; what a run may reach stays with that host; a host that does not answer is said."""
    page = window.sandboxes
    there = backend.Instance("session", backend.remote_key("ct1", "web"), "web", project="/srv/app", agent="codex",
                             state="running", record={"attachable": True}, host="ct1")
    monkeypatch.setattr(window.sai, "remote_hosts", lambda: ["ct1", "ct2"])
    monkeypatch.setattr(window.sai, "host_instances",
                        lambda name, timeout=60: [there] if name == "ct1" else (_ for _ in ()).throw(
                            ValueError("ssh: connection timed out")))
    ran, opened = [], []
    monkeypatch.setattr(window.sai, "host_run", lambda name, *args, timeout=120: ran.append((name, args)) or (0, "", ""))
    monkeypatch.setattr(window.sai, "host_terminal", lambda name, *args: ["ssh", "-tt", name, *args])
    monkeypatch.setattr(page, "terminal", lambda argv, title, embedded=False: opened.append((argv, title)))
    page.refresh_remote()
    # Each host is read apart: the round is over when both answered (or not).
    assert wait(lambda: page.table.rowCount() == 1 and page.remote_reading is None, 15)
    assert page.table.item(0, 1).text() == "web" and page.table.item(0, 8).text() == "ct1"
    assert "1 on other hosts" in page.summary.text() and "ct2: no answer" in page.summary.text()
    page.table.selectRow(0)
    assert "On ct1" in page.detail.text()
    assert page.stop_button.isEnabled() and page.session_buttons["pause"].isEnabled()
    assert not page.session_buttons["resume"].isEnabled()
    # While it runs, what it may reach, its workspaces, devices and limits are changed there; its log is there.
    assert all(b.isEnabled() for key, b in page.run_named.items() if key != "browser"), \
        "its log too: the Connections page reads it there"
    # (started without --browser. Round 5: the button stays enabled, and a click offers the restart with one - no
    # reason that names an option to type)
    assert "It has no browser: a click offers to restart it with one." in page.run_named["browser"].toolTip()
    assert page.run_named["browser"].isEnabled() and "--browser" not in page.run_named["browser"].toolTip()
    # The Host filter: all, this machine, each host.
    assert page.host_filter.isVisibleTo(page)
    assert [page.host_filter.itemData(i) for i in range(page.host_filter.count())] == [None, "local", "ct1", "ct2"]
    page.host_filter.setCurrentIndex(page.host_filter.findData("local"))
    assert page.table.rowCount() == 0
    page.host_filter.setCurrentIndex(page.host_filter.findData("ct1"))
    assert page.table.rowCount() == 1 and page.table.item(0, 8).text() == "ct1"
    page.host_filter.setCurrentIndex(0)
    page.table.selectRow(0)
    page.session("attach")
    assert opened == [(["ssh", "-tt", "ct1", "attach", "web"], "ct1: web")]
    page.session("pause")
    assert wait(lambda: ("ct1", ("pause", "web")) in ran, 15)
    page.stop()
    assert wait(lambda: ("ct1", ("stop", "web")) in ran, 15)
    read_now(page)  # this account's own read again: the other hosts' rows stay
    assert page.table.rowCount() == 1 and page.table.item(0, 8).text() == "ct1"


# -- approvals --


def test_approvals_page_lists_counts_down_and_answers(window, env, wait):
    run = fake_run(env)
    ask(run, "1700000000-1-1", seconds_ago=15, kind="connect", destination="192.0.2.7:5432", address="192.0.2.7",
        port=5432, host="db.example")
    ask(run, "1700000000-1-2", seconds_ago=5, kind="browser", url="https://login.example/device?code=\x1b[31mX")
    notes = []
    window.notify = lambda title, text, **_: notes.append((title, text))
    page = window.approvals
    page.poll()
    assert page.open.rowCount() == 2
    # Several sandboxes may ask at once: the row names run and workspace.
    assert page.open.item(0, 0).text() == f"claude-abc ({env / 'project'})" and page.open.item(0, 1).text() == "connection"
    assert "192.0.2.7:5432" in page.open.item(0, 2).text() and "not verified" in page.open.item(0, 2).text()
    left = int(page.open.item(0, 4).text().split()[0])
    assert 40 <= left <= 45, page.open.item(0, 4).text()
    assert page.open.item(1, 4).text() == "no time limit" and page.open.item(1, 2).font().bold()
    assert page.current() is None and not page.allow_button.isEnabled(), "two questions: nothing chosen for you"
    assert any(f"up to {window.sai.approval_seconds} seconds" in text for text in texts(page.open_box))
    nav = window.nav_item("approvals")
    assert nav.text() == "Approvals  (2)" and nav.font().bold()
    # One notification per new question (up to NOTIFY_AT_ONCE), each naming its sandbox.
    assert len(notes) == 2 and {title for title, _ in notes} == {f"sandbox-ai asks: claude-abc ({env / 'project'})"}
    assert "192.0.2.7:5432" in notes[0][1] and "https://login.example/device" in notes[1][1], notes
    page.poll()
    assert len(notes) == 2, "a question is announced once"
    # A browser question shows its URL prominently, escaped.
    page.open.selectRow(1)
    assert page.url.isVisible() or not page.isVisible()
    assert page.url.text() == "Open in your browser: https://login.example/device?code=\\x1b[31mX"
    assert page.url.textFormat() == QtWidgets.QLabel().textFormat().PlainText
    page.answer("deny")  # in the background: the window is not blocked while sandbox-ai answers
    assert not page.allow_button.isEnabled() and not page.deny_button.isEnabled()
    assert wait(lambda: page.answering is None, 90)
    assert json.loads((run / "approvals" / "1700000000-1-2.answer").read_text())["decision"] == "deny"
    # Allow once through the command line.
    page.open.selectRow(0)
    widgets.SHOWN.clear()
    page.answer("allow")  # (once: what Allow once sends)
    assert widgets.SHOWN == [], "no question first (user 2026-11-17): the click is the answer, Undo takes it back"
    assert wait(lambda: page.answering is None, 90)
    assert json.loads((run / "approvals" / "1700000000-1-1.answer").read_text()) == {"decision": "allow", "scope": "once"}
    assert page.open.rowCount() == 0 and nav.text() == "Approvals"
    (run / "approvals" / "1700000000-1-1.done").write_text(json.dumps({"decision": "allow", "scope": "once",
                                                                       "reason": "answered"}))
    (run / "approvals" / "1700000000-1-2.done").write_text(json.dumps({"decision": "deny", "scope": "run",
                                                                       "reason": "answered"}))
    page.poll()
    # Answered: in the same table, under its tabs.
    tabs = [page.state_tabs.tabText(i) for i in range(page.state_tabs.count())]
    assert tabs == ["Open (0)", "Allowed (1)", "Refused (1)", "Timed out (0)", "All (2)"]


def test_block_always_and_the_blocked_list(window, env, wait):
    run = fake_run(env)
    ask(run, "1700000000-1-9", kind="connect", destination="192.0.2.66:443", address="192.0.2.66", port=443)
    page = window.approvals
    page.poll()
    assert page.current() is not None and page.block_button.isEnabled()
    widgets.SHOWN.clear()
    page.block_button.click()  # at once, no question first (user 2026-11-17)
    assert widgets.SHOWN == []
    assert wait(lambda: page.answering is None, 90)
    answer = json.loads((run / "approvals" / "1700000000-1-9.answer").read_text())
    # In this run a block counts for the run; sandbox-ai remembers it for the project once the sandbox applied it.
    assert answer["decision"] == "deny" and answer["scope"] == "run"


def test_the_policy_caps_the_scope_buttons(qapp, env, monkeypatch):
    from sandbox_ai_app import pages
    sai = backend.SandboxAI()
    monkeypatch.setattr(sai, "max_scope", lambda: "run")
    page = pages.ApprovalsPage(sai, interval=0)
    entry = ("claude-abc", {"id": "1700000000-1-1", "kind": "connect", "destination": "192.0.2.7:443"}, "local")
    assert page.scope_refused(entry, "run") is None
    assert "administrator's policy" in page.scope_refused(entry, "always")
    page.timer.stop()


def test_approvals_rows_keep_their_question_when_sorted(window, env, wait):
    first, second = fake_run(env, "claude-aaa"), fake_run(env, "codex-bbb")
    ask(first, "1700000000-1-1", kind="dns", name="a.example")
    ask(second, "1700000000-2-1", kind="dns", name="b.example")
    page = window.approvals
    page.poll()
    page.open.sortByColumn(0, Qt.SortOrder.DescendingOrder)
    row = next(r for r in range(2) if "b.example" in page.open.item(r, 2).text())
    assert row == 0, "sorted: codex-bbb first, unlike the order the questions were read in"
    page.open.selectRow(row)
    page.poll()  # the countdown is updated in its own row; the selection stays
    assert page.current()[1]["name"] == "b.example"
    page.answer("deny")  # allowing a name resolves it first; .example names never resolve
    assert wait(lambda: page.answering is None, 90)
    assert (second / "approvals" / "1700000000-2-1.answer").exists()
    assert not (first / "approvals" / "1700000000-1-1.answer").exists(), "the answer went to another sandbox's question"


def test_approvals_selection_is_cleared_when_its_question_goes(window, env, wait):
    run = fake_run(env)
    ask(run, "1700000000-1-1", kind="dns", name="first.example")
    ask(run, "1700000000-1-2", kind="dns", name="second.example")
    page = window.approvals
    page.poll()
    page.open.selectRow(0)
    assert page.current()[1]["name"] == "first.example" and page.allow_button.isEnabled()
    (run / "approvals" / "1700000000-1-1.answer").write_text(json.dumps({"decision": "deny", "scope": "once"}))
    page.poll()
    assert page.open.rowCount() == 1 and page.current() is None, "the selection does not jump to another question"
    assert not page.open.selectionModel().selectedRows()
    assert not page.allow_button.isEnabled() and not page.deny_button.isEnabled()
    page.open.selectRow(0)
    page.answer("deny")
    assert wait(lambda: page.answering is None, 90)
    assert json.loads((run / "approvals" / "1700000000-1-2.answer").read_text())["decision"] == "deny"


def test_allow_answers_at_once_also_always(window, env, monkeypatch, wait):
    """User 2026-11-17: "wenn man schon auf freigeben und blockieren geklickt hat, nicht nochmal in einem weiteren
    Fenster nachfragen, sondern machen" - Allow, also for always, and Deny go as clicked; Undo takes them back."""
    from sandbox_ai_app import pages
    run = fake_run(env)
    ask(run, "1700000000-1-5", kind="connect", destination="192.0.2.9:443")
    page = window.approvals
    page.poll()
    assert page.current() is not None, "the one open question is selected, ready to answer"
    asked = []
    fake_confirm = lambda *a, **k: asked.append(a) or False  # noqa: E731
    monkeypatch.setattr(pages, "confirm", fake_confirm)
    monkeypatch.setattr(widgets, "confirm", fake_confirm)
    page.allow_always_button.click()
    assert wait(lambda: page.answering is None, 90)
    assert asked == [] and widgets.SHOWN == []
    assert json.loads((run / "approvals" / "1700000000-1-5.answer").read_text()) == {"decision": "allow",
                                                                                     "scope": "always"}
    assert not page.undo_button.isHidden()


def test_approvals_are_read_in_the_background(window, env, wait):
    run = fake_run(env)
    page = window.approvals
    ask(run, "1700000000-1-6", kind="dns", name="pypi.org")
    page.poll_soon()
    assert page.open.rowCount() == 0, "the scan runs in a thread; its result arrives through the event loop"
    assert wait(lambda: page.open.rowCount() == 1 or page.poll_soon())


def test_approvals_asked_and_refused_in_are_shown_whole(window, env):
    """Design review 0.1.95: "39…go" and "no ti…limit" - the columns were fitted while these cells were still
    empty (they are set after the rows), so they kept the width of their titles."""
    run = fake_run(env)
    ask(run, "1700000000-1-4", seconds_ago=15, kind="dns", name="pypi.org")
    ask(run, "1700000000-1-5", seconds_ago=5, kind="browser", url="https://login.example/device")
    page = window.approvals
    window.show_page("approvals", raise_window=False)
    page.poll()
    metrics = page.open.fontMetrics()
    for row in range(page.open.rowCount()):
        for column in (3, 4):
            item = page.open.item(row, column)
            bold = QtGui.QFontMetrics(item.font()) if item.font().bold() else metrics
            assert page.open.columnWidth(column) >= bold.horizontalAdvance(item.text()) + 8, (column, item.text())


def test_approvals_countdown_reaches_timed_out(window, env):
    run = fake_run(env)
    ask(run, "1700000000-1-3", seconds_ago=0, kind="dns", name="pypi.org")
    page = window.approvals
    page.poll(now=time.time() + 61)
    assert page.open.item(0, 4).text() == "timed out" and page.open.item(0, 2).text() == \
        "look up the name pypi.org (allowing opens HTTPS (port 443) of its addresses; another port asks again)"


# -- statistics --


def test_statistics_page(window, env, wait):
    logs = env / "state" / "sandbox-ai" / "logs" / "proj-1"
    logs.mkdir(parents=True)
    (logs / "connections-1.jsonl").write_text("\n".join(json.dumps(r) for r in [
        {"event": "http", "host": "api.anthropic.com", "model": {"model": "claude-x", "usage": {"input_tokens": 100,
                                                                                             "output_tokens": 40}},
         "credentials": ["x-api-key"]},
        {"event": "http", "host": "api.anthropic.com", "model": {"model": "claude-x", "usage": {"input_tokens": 50}}},
        {"event": "http", "host": "github.com", "push": {"ok": True}, "credentials": ["Authorization"]},
        {"event": "denied", "destination": "192.0.2.1:22"}]) + "\n")
    (logs / "processes.jsonl").write_text("\n".join(json.dumps({"command": c}) for c in
                                                     ["/usr/bin/git status", "git push", "python3 x.py"]) + "\n")
    mcp = env / "state" / "sandbox-ai" / "mcp" / "files"
    mcp.mkdir(parents=True)
    (mcp / "supervisor.log").write_text("".join(f'sandbox-ai-mcp-call {{"time": "t", "tool": "{t}"}}\n'
                                                for t in ("read", "read", "write")))
    page = window.statistics
    page.refresh_directories()  # read in a thread
    assert wait(lambda: not widgets.busy(page))
    assert "3 HTTP requests, 3 processes; pushes: 1 checked, 0 refused" in page.summary.text()
    models = page.tables["models"]
    assert (models.item(0, 0).text(), models.item(0, 1).text()) == ("claude-x", "2")
    tokens = {page.tables["tokens"].item(r, 0).text(): page.tables["tokens"].item(r, 1).text()
              for r in range(page.tables["tokens"].rowCount())}
    # (the kinds of tokens in words, as sandbox-ai spend counts them - the usage audit, 79cb7a93e)
    assert tokens == {"Input (not from the cache)": "150", "Output": "40"}
    hosts = page.tables["hosts"]
    bar = lambda row: hosts.item(row, 2).data(widgets.BAR_ROLE)  # noqa: E731
    assert hosts.item(0, 0).text() == "api.anthropic.com" and bar(0) == 1.0 and bar(1) == 0.5
    assert isinstance(hosts.itemDelegateForColumn(2), widgets.BarDelegate)
    hosts.sortByColumn(0, Qt.SortOrder.DescendingOrder)
    page.load()  # sorted by name, each bar stays with its host
    assert wait(lambda: not widgets.busy(page))
    assert hosts.item(0, 0).text() == "github.com" and bar(0) == 0.5 and bar(1) == 1.0
    hosts.horizontalHeader().setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
    page.load()
    assert wait(lambda: not widgets.busy(page))
    credentials = {(page.tables["credentials"].item(r, 0).text(), page.tables["credentials"].item(r, 1).text())
                   for r in range(page.tables["credentials"].rowCount())}
    assert credentials == {("x-api-key", "api.anthropic.com"), ("Authorization", "github.com")}
    assert page.tables["refused"].item(0, 0).text() == "denied 192.0.2.1:22"
    assert page.tables["programs"].item(0, 0).text() == "git" and page.tables["programs"].item(0, 1).text() == "2"
    tools = page.tables["tools"]
    assert [tools.item(0, c).text() for c in range(3)] == ["files", "read", "2"]


def test_statistics_page_without_logs(window):
    window.statistics.refresh_directories()
    assert "No logs yet" in window.statistics.summary.text()


def test_files_page_browses_copies_and_never_follows_links(window, env, tmp_path, wait):
    """The two-pane Files page (files_page.py): a sandbox's folder on the left, this machine on the right. Both are
    browsed, copies go both ways between them, and a symbolic link in a sandbox's folder is shown but never followed
    (in either pane) nor copied."""
    from sandbox_ai_app.files_page import host_relative
    fake_run(env)
    project = env / "project"
    (project / "src").mkdir()
    (project / "src" / "main.py").write_text("print(1)\n")
    (project / "notes.txt").write_text("hello")
    (project / "outside").symlink_to("/etc")
    page = window.files
    left, right = page.left, page.right
    page.refresh_roots()
    assert wait(lambda: not page.roots_reading), "the roots are read in the background"
    titles = [left.roots.itemText(i) for i in range(left.roots.count())]
    assert titles[0].startswith("Running sandbox claude-abc: workspace")
    assert any(t.startswith(("Current project", "Folder the app was started in")) for t in titles)
    left.roots.setCurrentIndex(0)
    settle_files(page)
    names = {left.table.item(r, 0).text(): left.table.item(r, 1).text() for r in range(2, left.table.rowCount())}
    assert names == {"src": "folder", "notes.txt": "file", "outside": "symbolic link"}
    link_row = row_of(left.table, "outside")
    assert left.table.item(link_row, 4).text() == "→ /etc"
    left.open_row(link_row)
    assert "not followed" in page.message.text() and left.relative == ""
    left.open_row(row_of(left.table, "src"))
    settle_files(page)
    assert left.relative == "src" and [left.table.item(r, 0).text() for r in range(3)] == [".", "..", "main.py"]
    left.up()
    settle_files(page)
    assert left.relative == ""
    # This machine's pane shows the sandbox's folder too: its link is not followed there either.
    right.go(host_relative(os.path.realpath(project)))
    settle_files(page)
    assert right.untrusted()
    page.message.clear()
    right.open_row(row_of(right.table, "outside"))
    assert "not followed" in page.message.text() and right.path_text() == os.path.realpath(project)
    # Out of the sandbox: its items into the host folder shown on the right; the link is not copied.
    host = tmp_path / "download"
    host.mkdir()
    right.go(host_relative(os.path.realpath(host)))
    settle_files(page)
    assert right.path_text() == os.path.realpath(host) and not right.untrusted()
    left.select(["src", "outside", "notes.txt"])
    assert {e.name for e in left.chosen()} == {"src", "outside", "notes.txt"}
    report = copy(page, wait, lambda: page.copy_selected(left))
    assert (host / "src" / "main.py").read_text() == "print(1)\n" and (host / "notes.txt").read_text() == "hello"
    assert not (host / "outside").exists() and any("symbolic link" in line for line in report)
    assert {right.table.item(r, 0).text() for r in range(right.table.rowCount())} == {".", "..", "src", "notes.txt"}
    # Into the sandbox: a host file into the folder shown on the left.
    outbox = tmp_path / "outbox"
    outbox.mkdir()
    upload = outbox / "upload.txt"
    upload.write_text("from the host")
    right.go(host_relative(os.path.realpath(outbox)))
    settle_files(page)
    left.go("src")
    settle_files(page)
    right.select(["upload.txt"])
    copy(page, wait, lambda: page.copy_selected(right))
    assert (project / "src" / "upload.txt").read_text() == "from the host"
    assert "upload.txt" in [left.table.item(r, 0).text() for r in range(left.table.rowCount())]
    right.select(["upload.txt"])
    report = copy(page, wait, lambda: page.copy_selected(right))
    assert any("already exists" in line for line in report)
    page.replace.setChecked(True)
    upload.write_text("newer")
    right.select(["upload.txt"])
    copy(page, wait, lambda: page.copy_selected(right))  # asked first (AUTO_ANSWER: Replace)
    assert (project / "src" / "upload.txt").read_text() == "newer"
    with pytest.raises(ValueError):
        left.go("../..")
    # Sorted by name (descending), rows still stand for their own entries.
    left.go("")
    settle_files(page)
    left.table.sortByColumn(0, Qt.SortOrder.DescendingOrder)
    assert [left.table.item(r, 0).text() for r in range(5)] == [".", "..", "src", "outside", "notes.txt"]
    assert [e.name for e in left.entries][1] == "notes.txt"
    page.message.clear()
    left.open_row(3)  # ("outside", after "." and "..")
    assert "not followed" in page.message.text() and left.relative == ""
    left.table.clearSelection()
    left.table.selectRow(row_of(left.table, "notes.txt"))
    assert [e.name for e in left.chosen()] == ["notes.txt"]


def test_files_page_warns_about_copied_files_that_tools_run(window, env, tmp_path, wait):
    fake_run(env)
    repo = env / "project" / "repo"
    (repo / ".git" / "hooks").mkdir(parents=True)
    (repo / ".git" / "config").write_text("[core]\n")
    (repo / ".git" / "hooks" / "post-checkout").write_text("#!/bin/sh\n")
    (repo / ".git" / "hooks" / "post-checkout").chmod(0o755)
    (repo / "README").write_text("x")
    page = window.files
    page.refresh_roots()
    assert wait(lambda: not page.roots_reading)
    page.roots.setCurrentIndex(0)
    settle_files(page)
    host = tmp_path / "out"
    host.mkdir()
    report = copy(page, wait, lambda: page.download([e for e in page.entries if e.name == "repo"], host))
    assert (host / "repo" / ".git" / "config").exists()
    assert not os.access(host / "repo" / ".git" / "hooks" / "post-checkout", os.X_OK), "never executable on the host"
    assert any("repo/.git/config" in line and "repo/.git/hooks/post-checkout" in line for line in report)
    assert any("never executable" in line for line in report)
    assert any(line.startswith("Copied without the executable bit") and "post-checkout" in line for line in report)
    assert [title for title, *_ in widgets.SHOWN] == ["Files that run or configure tools"]
    widgets.SHOWN.clear()
    envrc = tmp_path / ".envrc"
    envrc.write_text("export X=1\n")
    copy(page, wait, lambda: page.upload([str(envrc)]))  # into the sandbox: nothing on the host runs it
    assert widgets.SHOWN == []


def test_files_selection_does_not_follow_a_name_into_a_subfolder(window, env, wait):
    fake_run(env)
    project = env / "project"
    (project / "src" / "src").mkdir(parents=True)
    (project / "src" / "src" / "x.py").write_text("1")
    (project / "src" / "other.txt").write_text("2")
    page = window.files
    page.refresh_roots()
    assert wait(lambda: not page.roots_reading)
    page.roots.setCurrentIndex(0)
    settle_files(page)
    page.table.selectRow(row_of(page.table, "src"))
    page.open_row(row_of(page.table, "src"))
    settle_files(page)
    assert page.relative == "src" and page.chosen() == [], "src/src must not be selected (and copied) by its name"
    page.table.selectRow(row_of(page.table, "other.txt"))
    page.list()  # a refresh of the same folder keeps the selection
    settle_files(page)
    assert [e.name for e in page.chosen()] == ["other.txt"]
    page.up()
    settle_files(page)
    assert [e.name for e in page.chosen()] == ["src"], "up: the folder come from is selected (by the app, not by a name)"


# -- images --


def test_images_page(window):
    page = window.images
    asked = []
    page.package_command.start = lambda argv: asked.append(argv) or True
    page.show_command.start = lambda argv: asked.append(argv) or True
    page.show_images([{"agent": "claude", "target": "claude", "present": True, "agent_version": "2.1.3",
                       "created": "2026-11-01T10:00:00", "size": 2_000_000_000, "image": "localhost/claude-sandbox:latest",
                       "extended": True, "status": "outdated"},
                      {"agent": "codex", "present": False, "image": "localhost/codex-sandbox:latest"},
                      {"agent": "claude", "target": "gpu", "variant": True, "present": True, "extended": True,
                       "status": "current", "image": "localhost/claude-sandbox-gpu:latest", "size": 1},
                      "junk"])
    assert page.images.rowCount() == 3
    assert [page.images.item(0, c).text() for c in (0, 1, 2, 3)] == ["claude", "claude", "yes", "changed: rebuild"]
    assert page.images.item(1, 2).text() == "not built" and page.images.item(1, 3).text() == "no extension"
    assert page.images.item(2, 3).text() == "current" and page.images.item(0, 6).text() == "2.00 GB"
    # The top row is selected at once (user: the tables below have something and belong to it).
    assert widgets.selected_keys(page.images) == ["claude"]
    assert ["images", "packages", "claude", "--json"] == asked[0][-4:]
    assert ["images", "extend", "claude", "--show", "--json"] == asked[1][-5:]
    assert not page.delete_button.isEnabled()
    page.packages_listed(0, json.dumps([{"kind": "deb", "name": "git", "version": "1:2.47"},
                                        {"kind": "npm", "name": "@anthropic-ai/claude-code", "version": "2.1.3"},
                                        {"kind": "tool", "name": "uv", "version": "uv 0.9"}]), "")
    assert page.packages.rowCount() == 3
    page.filter.setText("claude")
    assert page.packages.rowCount() == 1
    page.rebuild()
    assert window.started[-1][-2:] == ["build", "claude"]
    page.build(extension_only=True)
    assert window.started[-1][-3:] == ["build", "--extension-only", "claude"]
    page.images.selectRow(2)
    assert page.delete_button.isEnabled() and asked[-1][-5:] == ["images", "extend", "gpu", "--show", "--json"]
    page.images_listed(1, "", "podman: not found")
    assert "podman: not found" in page.status.text()



def test_a_refresh_during_the_discard_question_asks_no_second_one(window, monkeypatch):
    """Regression: selection_changed asked "Discard the changes?" (a modal confirm) in the selection-change
    slot; a refresh of the list that came back meanwhile refilled the table, which changed the selection
    again and stacked a second question on the first."""
    from sandbox_ai_app import images_page
    page = window.images
    claude = {"agent": "claude", "target": "claude", "present": True, "image": "localhost/claude-sandbox:latest"}
    gpu = {"agent": "claude", "target": "gpu", "variant": True, "present": True, "image": "localhost/claude-gpu:latest"}
    page.show_images([gpu, claude])
    page.package_command.start = lambda argv: True
    page.show_command.start = lambda argv: True
    page.target = "gpu"
    monkeypatch.setattr(page, "dirty", lambda: True)  # the extension of gpu has unsaved changes
    monkeypatch.setattr(widgets, "AUTO_ANSWER", None)  # real questions
    open_now, most = [0], [0]
    real = images_page.confirm

    def confirm(*args, **kwargs):
        open_now[0] += 1
        most[0] = max(most[0], open_now[0])
        try:
            return real(*args, **kwargs)
        finally:
            open_now[0] -= 1
    monkeypatch.setattr(images_page, "confirm", confirm)
    window.show()

    def refresh():  # the list comes back while the question is open: in another order
        try:
            page.show_images([claude, gpu])
        finally:
            modal = open_dialog()
            if modal is not None:
                modal.reject()
    net = close_modals_after(5)
    QtCore.QTimer.singleShot(200, refresh)
    page.images.selectRow(widgets.find_row(page.images, "claude"))
    widgets.AUTO_ANSWER = True
    net.stop()
    assert most[0] == 1, "one question at a time"
    assert widgets.selected_keys(page.images) == ["gpu"], "kept the changes: the selection went back"


def test_images_editor_validates_saves_and_makes_variants(window, env, wait):
    """The extension editor against the real sandbox-ai images command (no Podman needed for any of this)."""
    from sandbox_ai_app import images_page
    page = window.images
    page.load_extension("claude")
    assert wait(lambda: page.description is not None, 30), page.editor_title.text()
    assert page.description["agent"] == "claude" and not page.dirty() and not page.save_button.isEnabled()
    apt = page.lists["apt"]
    apt.entry.setText("Bad Name; rm -rf /")
    assert not apt.problem.isHidden() and not apt.add_button.isEnabled()
    apt.add()
    assert apt.values() == []
    apt.entry.setText("jq")
    apt.add()
    apt.entry.setText("ripgrep")
    apt.add()
    apt.search.setText("rip")
    assert [apt.list.item(i).isHidden() for i in range(2)] == [True, False]
    page.lists["npm"].entry.setText("@openai/codex")
    assert page.lists["npm"].problem.text(), "the agent itself is not an extension"
    page.fragment.setPlainText("# tools\nFROM alpine\nRUN chmod u+s /opt/x && echo \"$HOME\" \\\n    --flag\n")
    page.revalidate()
    rules = [f["rule"] for f in page.fragment.findings]
    assert rules == ["from", "setuid"] and not page.save_button.isEnabled()
    assert "Errors: 2" in page.verdict.text() and page.editor_tabs.tabText(4).endswith("(2)")
    underlined = [s for s in page.fragment.extraSelections()
                  if s.format.underlineStyle() == QtGui.QTextCharFormat.UnderlineStyle.WaveUnderline]
    assert [s.cursor.selectedText() for s in underlined] == ["FROM", "u+s"]
    assert page.findings.count() == 2 and "line 2" in page.findings.item(0).text()
    page.jump(page.findings.item(1))
    assert page.editor_tabs.currentIndex() == 4 and page.fragment.textCursor().blockNumber() == 2
    # The highlighter: instructions, strings, variables, comments in the theme's colours.
    block = page.fragment.document().findBlockByNumber(2)
    formats = {f.start: f.format.foreground().color().name() for f in block.layout().formats()}
    assert formats[0] == theme.colors()["accent"]
    assert QtGui.QColor(theme.color("warn")).name() in formats.values()
    first = page.fragment.document().firstBlock().layout().formats()
    assert first and first[0].format.fontItalic(), "a comment"
    continued = page.fragment.document().findBlockByNumber(3).layout().formats()
    assert all(f.format.foreground().color().name() != theme.colors()["accent"] for f in continued)
    page.fragment.setPlainText("RUN echo \"$HOME\"\n")
    page.revalidate()
    assert page.fragment.findings == [] and page.save_button.isEnabled() and "not saved" in page.verdict.text()
    preview = page.preview.toPlainText()
    assert "FROM localhost/claude-sandbox:base" in preview and "    jq ripgrep \\" in preview
    argv, stdin = page.save_argv()
    assert argv[-10:] == ["images", "extend", "claude", "--add-apt", "jq", "--add-apt", "ripgrep", "--fragment", "-",
                          "--json"] and stdin == b'RUN echo "$HOME"\n'
    page.save()
    assert wait(lambda: not page.task.running, 30)
    stored = json.loads((env / "config" / "sandbox-ai" / "images" / "claude" / "image.json").read_text())
    assert stored["apt"] == ["jq", "ripgrep"] and not page.dirty()
    assert (env / "config" / "sandbox-ai" / "images" / "claude" / "Containerfile.fragment").read_text() == \
        'RUN echo "$HOME"\n'
    # Removing goes through the command too.
    apt.list.item(0).setSelected(True)
    apt.remove()
    assert page.save_argv()[0][-3:] == ["--remove-apt", "jq", "--json"]
    page.revert()
    assert apt.values() == ["jq", "ripgrep"] and not page.dirty()
    # A file: added with its target and mode, saved by --add-file.
    tool = env / "tool.sh"
    tool.write_text("#!/bin/sh\n")
    assert not page.add_file_entry(str(tool), "relative", "0755")
    assert page.add_file_entry(str(tool), "/usr/local/bin/tool", "755")
    assert page.files.rowCount() == 1 and page.files.item(0, 3).text() == "new"
    page.revalidate()
    assert "COPY --chmod=0755 files/tool.sh /usr/local/bin/tool" in page.preview.toPlainText()
    assert page.save_argv()[0][-3:] == ["--add-file", f"{tool}:/usr/local/bin/tool:0755", "--json"]
    page.save()
    assert wait(lambda: not page.task.running, 30)
    assert page.description["available"] == ["tool.sh"] and page.files.item(0, 3).text() == ""
    # A refused save keeps the editor as it is and says why.
    page.description = dict(page.description, fragment="")
    page.fragment.setPlainText("VOLUME /x\n")
    argv, stdin = page.save_argv()
    page.task.run(argv, page.saved, "test", input=stdin)
    assert wait(lambda: not page.task.running, 30)
    assert widgets.SHOWN[-1][1] == "sandbox-ai did not save the extension." and "VOLUME" in widgets.SHOWN[-1][2]
    assert page.fragment.toPlainText() == "VOLUME /x\n"
    # Variants: new (from the agent's extension) and delete.
    page.create_variant("web", "claude")
    assert wait(lambda: not page.task.running, 30)
    assert page.description["target"] == "web" and page.description["apt"] == ["jq", "ripgrep"]
    assert (env / "config" / "sandbox-ai" / "images" / "variants" / "claude" / "web" / "image.json").exists()
    page.create_variant("claude", "codex")
    assert wait(lambda: not page.task.running, 30)
    assert "did not create the variant claude" in widgets.SHOWN[-1][1]
    dialog = images_page.NewVariantDialog(page, ("claude", "codex"), "codex", page.module().valid_name)
    assert dialog.agent.currentData() == "codex" and not dialog.ok.isEnabled()
    dialog.name.setText("Bad")
    assert not dialog.ok.isEnabled() and dialog.problem.text()
    dialog.name.setText("gpu")
    assert dialog.ok.isEnabled()
    page.show_images([{"agent": "claude", "target": "web", "variant": True, "present": False,
                       "image": "localhost/claude-sandbox-web:latest", "extended": True, "status": "not-built"}])
    page.show_command.start = lambda argv: True
    page.images.selectRow(0)
    page.delete_variant()
    assert wait(lambda: not page.task.running, 30)
    assert not (env / "config" / "sandbox-ai" / "images" / "variants" / "claude" / "web").exists() and page.description is None
    # The theme changes the colours at once.
    theme.apply("dark")
    try:
        page.fragment.setPlainText("RUN x\n")
        QtWidgets.QApplication.processEvents()
        block = page.fragment.document().firstBlock()
        assert block.layout().formats()[0].format.foreground().color().name() == theme.colors()["accent"]
    finally:
        theme.apply("system")
