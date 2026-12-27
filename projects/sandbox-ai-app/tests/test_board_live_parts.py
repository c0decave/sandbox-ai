"""The Board while its project runs: each part says, per value, whether the sandbox has it now, whether it is only in
the options (Add now), or waits for a restart (one question names all); what the sandbox got that no part holds offers
Remove now (board_live_parts.py, live_parts.py; `sandbox-ai session parts START --json` on the board's host). Add now
and Remove now send exactly what the Sessions page sends for the same thing - compared, not restated. Against the
stand-in for sandbox-ai of test_remote_parity (host_run recorded, answered from a table): nothing reaches a host."""
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtWidgets import QDialog, QPushButton  # noqa: E402

from sandbox_ai_app import (backend, board_live_parts as BLP, credentials_page, kits_live_view,  # noqa: E402
                            live_parts as LP, restart_question, team_build, ui, widgets)
from test_remote_parity import MADE, SESSION, answer, asked, cleaned, env, sai, sandboxes, synchronous  # noqa: E402,F401
from test_board_devices import board, no_cache  # noqa: E402,F401 - the fixtures

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")
RUN = "wild-dromouse"
PROJECT = "/srv/work/project"
VERDICTS = {"--toolchain": {"verdict": "live", "command": "toolchain attach"},
            "--device": {"verdict": "live", "command": "devices add"},
            "--mcp": {"verdict": "live", "command": "mcp attach --live"},
            "--allow-host": {"verdict": "live", "command": "net allow"},
            "--workspace": {"verdict": "live", "command": "workspace add"},
            "--service": {"verdict": "live", "command": "service add"},
            "--kit": {"verdict": "live", "command": "kits attach"},
            "--api-key": {"verdict": "live", "command": "secrets give --api-key"},
            "--secret-env": {"verdict": "live", "command": "secrets give --env"},
            "--gui": {"verdict": "restart", "why": "the agent's display is fixed at its start"},
            "--vpn": {"verdict": "restart", "why": "connections made before the tunnel would have left outside it"}}


def parts(*options, added=()):
    return {"start": RUN, "run": RUN, "state": "running", "agent": "claude",
            "parts": [{"kind": o[0].lstrip("-"), "option": list(o), "how": "start"} for o in options] +
                     [{"kind": o[0].lstrip("-"), "option": list(o), "how": "added"} for o in added],
            "options": [], "verdicts": VERDICTS, "notes": []}


@pytest.fixture
def live(board, sandboxes, sai, monkeypatch):
    """The board of PROJECT on ct1 while RUN runs it there, the Sessions page beside it (its start of ct1); every
    question recorded and answered yes."""
    page, instance = sandboxes
    page.instances = {instance.key: instance}
    board.sessions_page = lambda: page
    questions = []

    def ask_first(parent, action, title, text, accept, detail=None, details=None, reject=None):
        questions.append((action, text))
        return True
    for module in (ui, kits_live_view, credentials_page, restart_question, BLP, widgets):
        if hasattr(module, "ask_first"):
            monkeypatch.setattr(module, "ask_first", ask_first)
    monkeypatch.setattr(ui, "confirm", lambda *a, **k: True, raising=False)
    for module in (BLP, kits_live_view, credentials_page, ui, team_build):
        monkeypatch.setattr(module, "background", synchronous)
    answer(sai, ["list", "--json"], [SESSION])
    board.add_node("workspace", path=PROJECT)
    board.started = []
    monkeypatch.setattr(page, "terminal", lambda argv, title, **kw: board.started.append(argv))
    monkeypatch.setattr(board, "terminal", lambda argv, title, **kw: board.started.append(argv))
    return {"board": board, "page": page, "instance": instance, "questions": questions}


def look(board, kind, data, **props):
    answer(board.sai, ["session", "parts", RUN, "--json"], data)
    node = board.board.first(kind) if not props else None
    if node is None:
        board.add_node(kind, **props)
        node = [n for n in board.board.nodes if n.kind == kind][-1]
    board.live_parts = None
    board.inspect_timer.stop()
    board.inspected = node.id
    board.inspect(board.board.node(node.id))
    return node


def texts(board):
    return [label.text() for label in board.inspector_holder.findChildren(QtWidgets.QLabel)]


def button(board, text):
    found = [b for b in board.inspector_holder.findChildren(QPushButton) if b.text() == text]
    assert found, (text, [b.text() for b in board.inspector_holder.findChildren(QPushButton)])
    return found[0]


def sent(sai, *head):
    return [args for args in asked(sai) if args[:len(head)] == head]


def test_each_value_says_live_only_in_the_options_or_waiting_for_a_restart(live):
    board = live["board"]
    board.add_node("toolchains")
    board.board.first("toolchains").props["--toolchain"] = ["go", "rust"]
    board.add_node("display")
    board.board.first("display").props["--gui"] = True
    look(board, "toolchains", parts(["--toolchain", "go"]))
    shown = texts(board)
    assert f"● --toolchain go: in {RUN} now" in shown
    assert f"○ --toolchain rust: only in the options, not in {RUN}" in shown
    assert button(board, "Add now: --toolchain rust") and not [t for t in shown if "Add now: --toolchain go" in t]
    look(board, "display", parts(["--toolchain", "go"]))
    assert f"◌ --gui: waits for a restart of {RUN} (the agent's display is fixed at its start)" in texts(board)
    assert button(board, f"Restart {RUN} with them…")
    # the Agent part: the whole board counted
    look(board, "agent", parts(["--toolchain", "go"], ["--workspace", PROJECT]))
    assert any("2 of the Board's values are in its sandbox, 1 only in the options, 1 wait for a restart" in t
               for t in texts(board))


def test_the_vpn_part_of_a_board_whose_start_runs_behind_tor_shows_what_tor_says(live, sai, monkeypatch):
    """The Board's VPN part on an active board: the Tor indicator and tor's own words (sandbox-ai tor status on the
    start's host), a click opens the Tor window - and nothing of it for a start behind no Tor."""
    from sandbox_ai_app import tor_view
    monkeypatch.setattr(tor_view, "background", synchronous)
    tor_view.LAST.clear()
    board = live["board"]
    board.add_node("vpn")
    board.board.first("vpn").props["--vpn"] = "anon"
    answer(sai, ["tor", "status", "--json", "--", RUN],
           {"ok": True, "state": "ready", "version": "0.4.8.12", "bootstrap": {"percent": 100, "summary": "Done"},
            "circuit_established": True, "circuits_built": 3, "streams": 1, "traffic": {}, "warnings": []})
    tor = {"kind": "tor", "name": "anon", "state": "running", "expected": True, "detail": {"type": "tor"}}
    look(board, "vpn", {**parts(["--vpn", "anon"]), "components": [tor]})
    rows = board.inspector_holder.findChildren(tor_view.TorRow)
    assert len(rows) == 1 and rows[0].label.text() == "Tor works - bootstrapped 100 %, circuits 3, streams 1, tor 0.4.8.12"
    assert rows[0].indicator.property("torState") == "ready"
    assert sent(sai, "tor", "status") == [("tor", "status", "--json", "--", RUN)]
    rows[0].details.click()
    assert ("ct1", RUN) in tor_view.WINDOWS
    for window in list(tor_view.WINDOWS.values()):
        window.close()
    tor_view.WINDOWS.clear()
    look(board, "vpn", {**parts(["--vpn", "anon"]), "components": []})
    assert not board.inspector_holder.findChildren(tor_view.TorRow), "no Tor part in the run: no Tor row"


def test_the_three_states_from_the_parts_alone():
    data = parts(["--workspace", "/srv/work/project"], ["--service", "db"], added=[["--toolchain", "go"]])
    found = {"--workspace": ["/srv/work/project/"], "--service": ["db:image=postgres,port=5432", "cache:image=redis"],
             "--toolchain": ["go@1.23"], "--gui": True, "--memory": "4g"}
    rows = {LP.shown(row): (row["state"], row["add"]) for row in LP.rows(data, found, local=False)}
    assert rows == {"--workspace /srv/work/project/": (LP.LIVE, False),
                    "--service db:image=postgres,port=5432": (LP.LIVE, False),
                    "--service cache:image=redis": (LP.OPTIONS, True), "--toolchain go@1.23": (LP.LIVE, False),
                    "--gui": (LP.RESTART, False)}, "the limits keep their own row"
    assert LP.not_on_board(data, {}, local=False) == [{"option": "--toolchain", "value": "go", "kind": "toolchains"}]
    assert LP.restart_words(RUN, [{"option": "--gui", "value": None}, {"option": "--vpn", "value": "work"}]) == [
        "resume", RUN, "--restart", "--gui", "--vpn", "work"]


def test_add_now_of_a_toolchain_sends_what_the_sessions_page_sends(live, sai, monkeypatch):
    board, page = live["board"], live["page"]
    answer(sai, ["toolchain", "list", "--json"], [{"name": "rust", "version": "1.80.0", "commands": ["cargo"]}])
    answer(sai, ["toolchain", "list", "--run", RUN, "--json"], [])
    monkeypatch.setattr(QtWidgets.QInputDialog, "getItem", lambda *a, **k: (a[3][0], True))
    page.add_toolchain()
    by_page = sent(sai, "toolchain", "attach")
    sai.asked.clear()
    board.add_node("toolchains")
    board.board.first("toolchains").props["--toolchain"] = ["rust"]
    look(board, "toolchains", parts())
    button(board, "Add now: --toolchain rust").click()
    assert by_page == sent(sai, "toolchain", "attach") == [("toolchain", "attach", RUN, "rust", "--json")]
    assert [q for q in live["questions"] if q[0] == "toolchain-add"], "asked as the Sessions page asks"


def test_add_now_of_a_device_an_mcp_server_and_a_host_send_what_the_sessions_page_sends(live, sai, monkeypatch):
    board, page = live["board"], live["page"]
    accepted = lambda dialog: QDialog.DialogCode.Accepted  # noqa: E731
    monkeypatch.setattr(widgets, "exec_dropped", accepted)
    monkeypatch.setattr(ui.DeviceDialog, "path", lambda self: "/dev/ttyUSB0")
    answer(sai, ["mcp", "list", "--json"], [{"name": "fetch", "status": "stopped"}])
    monkeypatch.setattr(ui.LiveMcpDialog, "value", lambda self: ("server", "fetch"))
    monkeypatch.setattr(ui.NetworkDialog, "arguments", lambda self: ["--allow-host", "pypi.org"])
    monkeypatch.setattr(ui.NetworkDialog, "kept", lambda self: False)
    monkeypatch.setattr(ui.SandboxesPage, "target", lambda self: ("ct1", RUN))
    page.add_device()
    page.add_mcp()
    page.network("allow")
    by_page = [args for args in asked(sai) if args[:2] in (("devices", "add"), ("mcp", "attach"), ("net", "allow"))
               and RUN in args]
    assert len(by_page) == 3, asked(sai)
    sai.asked.clear()
    board.add_node("devices")
    board.board.first("devices").props["--device"] = ["/dev/ttyUSB0"]
    look(board, "devices", parts())
    button(board, "Add now: --device /dev/ttyUSB0").click()
    look(board, "mcp", parts(), name="fetch")
    button(board, "Add now: --mcp fetch").click()
    board.board.first("network").props["--allow-host"] = ["pypi.org"]
    look(board, "network", parts())
    button(board, "Add now: --allow-host pypi.org").click()
    by_board = [args for args in asked(sai) if args[:2] in (("devices", "add"), ("mcp", "attach"), ("net", "allow"))
                and RUN in args]
    assert by_board == by_page


def test_add_now_of_a_workspace_a_service_a_kit_and_a_key_send_what_the_others_send(live, sai, monkeypatch):
    board, page, instance = live["board"], live["page"], live["instance"]
    monkeypatch.setattr(widgets, "exec_dropped", lambda dialog: QDialog.DialogCode.Accepted)
    monkeypatch.setattr(ui.WorkspaceDialog, "directory", lambda self: self.edit.text() or "/srv/more")
    monkeypatch.setattr(ui.WorkspaceDialog, "name", lambda self: "")
    page.add_workspace_for("ct1", RUN, "/srv/more")
    page.add_service(instance, "cache:image=redis")
    kits_live_view.give(page, sai, "ct1", RUN, "kit", "egm", False)
    credentials_page.give_api_key(page, sai, "ct1", RUN, "OPENAI", "api.openai.com", "OPENAI", False, RUN,
                                  QtWidgets.QLabel(), None)
    heads = (("workspace", "add"), ("service", "add"), ("kits", "attach"), ("secrets", "give"))
    by_page = [args for args in asked(sai) if args[:2] in heads]
    assert len(by_page) == 4, asked(sai)
    sai.asked.clear()
    look(board, "workspace", parts(), path="/srv/more")
    button(board, "Add now: --workspace /srv/more").click()
    look(board, "service", parts(), name="cache", image="redis")
    button(board, "Add now: --service cache:image=redis").click()
    board.add_node("kits")
    board.board.first("kits").props["--kit"] = ["egm"]
    look(board, "kits", parts())
    button(board, "Add now: --kit egm").click()
    board.board.first("agent").props["--api-key"] = ["api.openai.com=OPENAI"]
    look(board, "agent", parts())
    button(board, "Add now: --api-key api.openai.com=OPENAI").click()
    assert [args for args in asked(sai) if args[:2] in heads] == by_page


def test_remove_now_takes_out_what_no_part_holds_as_the_sessions_page_does(live, sai):
    board, page = live["board"], live["page"]
    page.detach_toolchain("ct1", RUN, "go", "t")
    by_page = sent(sai, "toolchain", "detach")
    sai.asked.clear()
    board.add_node("toolchains")
    look(board, "toolchains", parts(added=[["--toolchain", "go"]]))
    assert f"● --toolchain go: in {RUN} now, not on the Board" in texts(board)
    button(board, "Remove now: --toolchain go").click()
    assert sent(sai, "toolchain", "detach") == by_page == [("toolchain", "detach", RUN, "go")]
    # the start's own (how "start") offers no removal
    look(board, "toolchains", parts(["--toolchain", "go"]))
    assert not [b for b in board.inspector_holder.findChildren(QPushButton) if b.text().startswith("Remove now")]


def test_one_restart_question_names_everything_that_waits_and_restarts_with_all_of_it(live, sai):
    board = live["board"]
    board.add_node("display")
    board.board.first("display").props["--gui"] = True
    board.add_node("vpn")
    board.board.first("vpn").props["--vpn"] = "work"
    look(board, "display", parts())
    button(board, f"Restart {RUN} with them…").click()
    asked_ = [q for q in live["questions"] if q[0] == "start-restart"]
    assert len(asked_) == 1
    text = asked_[0][1]
    assert text.startswith(f"{RUN} needs a restart for --gui, --vpn work: restart it now with --gui, --vpn work?")
    assert "--gui: the agent's display is fixed at its start" in text and "--vpn work: connections made" in text
    assert board.started == [["ssh", "-tt", "ct1", "sandbox-ai", "resume", RUN, "--restart", "--gui", "--vpn", "work"]]


def test_a_host_without_session_parts_shows_nothing_and_raises_nothing(live, sai):
    board = live["board"]
    answer(sai, ["session", "parts", RUN, "--json"], "", status=2, err="sandbox-ai session: invalid choice: 'parts'")
    board.add_node("toolchains")
    node = board.board.first("toolchains")
    board.live_parts = None
    board.inspected = node.id
    board.inspect(node)
    assert not [t for t in texts(board) if "runs this project now" in t]


def test_this_machines_run_is_found_by_its_project_folder_and_asked_here(live, sai, monkeypatch, tmp_path):
    board = live["board"]
    folder = tmp_path / "project"
    folder.mkdir()
    assert board.host_choice.choose("local")
    board.board.first("workspace").props["path"] = str(folder)
    monkeypatch.setattr(sai, "run_for", lambda path: "codex-1234abcd" if path == str(folder) else None)
    answer(sai, ["session", "parts", "codex-1234abcd", "--json"],
           {**parts(["--workspace", str(folder)]), "start": "brisk-otter", "run": "codex-1234abcd"}, host="local")
    board.add_node("display")
    board.board.first("display").props["--gui"] = True
    node = board.board.first("display")
    board.live_parts = None
    board.inspected = node.id
    board.inspect(node)
    assert ("session", "parts", "codex-1234abcd", "--json") in asked(sai, "local")
    assert "◌ --gui: waits for a restart of brisk-otter (the agent's display is fixed at its start)" in texts(board)
    assert board.live_target()[:3] == ("local", "codex-1234abcd", "brisk-otter")


def test_add_now_of_a_variable_sends_what_the_credentials_page_sends_and_remove_now_revokes(live, sai):
    board, page = live["board"], live["page"]
    credentials_page.give_variable(page, sai, "ct1", RUN, "OPENAI", "OPENAI_API_KEY", False, RUN, QtWidgets.QLabel(),
                                   None)
    by_page = [args for args in asked(sai) if args[:2] == ("secrets", "give")]
    assert by_page == [("secrets", "give", RUN, "OPENAI", "--env", "--as", "OPENAI_API_KEY")]
    sai.asked.clear()
    board.board.first("agent").props["--secret-env"] = ["OPENAI_API_KEY=OPENAI"]
    look(board, "agent", parts())
    button(board, "Add now: --secret-env OPENAI_API_KEY=OPENAI").click()
    assert [args for args in asked(sai) if args[:2] == ("secrets", "give")] == by_page
    assert any("the agent can read it" in text and "own environment cannot change" in text
               for _, text in live["questions"]), "the limit is said before"
    # given while it runs and on no part: Remove now takes it from new shells
    board.board.first("agent").props["--secret-env"] = []
    look(board, "agent", parts(added=[["--secret-env", "OPENAI_API_KEY=OPENAI"]]))
    button(board, "Remove now: --secret-env OPENAI_API_KEY=OPENAI").click()
    assert ("secrets", "revoke", RUN, "OPENAI_API_KEY") in asked(sai)


def test_the_credentials_dialog_offers_a_secret_as_a_variable_with_its_limit(qapp):
    import types
    run = types.SimpleNamespace(run=RUN, name=RUN, agent="claude", kind="session")
    dialog = credentials_page.GiveDialog(None, [run], secret="OPENAI")
    MADE.append(dialog)
    dialog.as_env.setChecked(True)
    assert dialog.as_variable() and not dialog.as_git_login()
    assert not dialog.form.isRowVisible(dialog.host) and dialog.form.isRowVisible(dialog.variable)
    assert dialog.problem() is None and "own environment cannot change" in dialog.as_env.toolTip()
    dialog.variable.setText("1bad")
    assert dialog.problem()


def test_the_boards_browser_part_has_open_reconnect_other_and_stop_while_it_runs(live, sai, monkeypatch):
    """User (2026-11-29): the browser must be seen where the session's parts are - on the Board's active board too -
    with its actions (open, reconnect, stop) on buttons and the right click."""
    from sandbox_ai_app import browser_start
    board, instance = live["board"], live["instance"]
    monkeypatch.setattr(browser_start, "ask_first", lambda *a, **k: True)
    monkeypatch.setattr(browser_start, "background", synchronous)
    record = dict(instance.record or {})
    record["browser"] = {"kind": "firefox", "control": "both", "vnc": "/run/x.browser-vnc/vnc.sock"}
    instance.record = record
    data = parts(["--browser", "firefox"])
    data["verdicts"] = {**VERDICTS, "--browser": {"verdict": "live", "command": "browser start"}}
    board.add_node("browser", **{"--browser": "firefox"})
    look(board, "browser", data)
    assert f"● --browser firefox: in {RUN} now" in texts(board)
    names = [b.text() for b in board.inspector_holder.findChildren(QPushButton) if b.objectName().startswith("liveBrowser")]
    assert names == ["Open its browser", "Reconnect", "Other browser…", "Stop its browser"], names
    assert [text for text, *_ in board.browser_actions()] == names
    answer(sai, ["browser", "stop", "--json", "--", RUN], {"ok": True, "message": "stopped"})
    button(board, "Stop its browser").click()
    assert sent(sai, "browser", "stop"), asked(sai)


def test_add_now_of_an_ssh_key_gives_it_to_the_running_sandbox_after_one_question(live, sai):
    """Audit G1 A7: --ssh-key while it runs was a line to copy (sandbox-ai ssh-keys attach ...): now a button,
    asked as an MCP attach is, sent to the board's host."""
    board = live["board"]
    assert board.give_ssh_key("ct1", RUN, "deploy") is True
    assert sent(sai, "ssh-keys", "attach") == [("ssh-keys", "attach", RUN, "deploy")]
    assert [q for q in live["questions"] if q[0] == "mcp-attach" and "deploy" in q[1]]
    assert board.give_ssh_key("ct1", RUN, "../x") is False and len(sent(sai, "ssh-keys", "attach")) == 1


def test_the_boards_service_part_says_its_state_and_offers_logs_restart_and_captures(live, sai, monkeypatch):
    """A service of the running start (sandbox-ai 0.2.88): its state as sandbox-ai list says it - an ended one with its
    exit code and last lines -, then Logs…, Restart service and Captures…, the Sessions page's own (service_tools)."""
    from sandbox_ai_app import service_tools
    board = live["board"]
    monkeypatch.setattr(service_tools, "background", synchronous)
    data = parts(["--service", "pcap"])
    data["components"] = [{"kind": "service", "name": "pcap", "state": "not running",
                           "why": "it ended (exit 1): tcpdump: socket: Operation not permitted",
                           "detail": {"image": "pcap", "caps": ["NET_RAW"], "files": "/pcap",
                                      "service_state": "exited", "exit": 1}}]
    look(board, "service", data, name="pcap", image="pcap")
    assert any("it ended (exit 1): tcpdump: socket" in text for text in texts(board)), texts(board)
    names = [b.text() for b in board.inspector_holder.findChildren(QPushButton) if b.objectName().startswith("liveService")]
    assert names == ["Logs…", "Restart service", "Captures…"], names
    answer(sai, ["service", "restart", "--json", "--", RUN, "pcap"], {"ok": True, "message": "restarted"})
    button(board, "Restart service").click()
    assert sent(sai, "service", "restart"), asked(sai)
