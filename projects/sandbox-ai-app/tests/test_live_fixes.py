"""What a live action on a running sandbox lacks, fixed from the app (direct-fix round 0.2.87, audit G1, audit 5
F11-F13): sandbox-ai's --json refusal of `mcp attach --live`, `toolchain attach`, `workspace add`, `devices add`,
`kits attach` read (backend.live_refused / live_done), asked once (error first) and done on the session's host
(live_fixes), then the action again - never only the lines to copy. Offscreen, against stand-ins that record what they
were asked: nothing reaches a host, nothing starts."""
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, live_fixes, secret_copy, team_build, widgets  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")
HOSTS = [{"name": "local", "kind": "local"}, {"name": "ct1", "kind": "ssh", "ssh": "admin@192.0.2.10"}]


def item(ident, missing, title, commands, verdict="offered", **more):
    return {"id": ident, "kind": ident.split(":")[0], "name": ident.split(":")[-1], "missing": missing, "title": title,
            "commands": commands, "command": "; ".join(" ".join(command) for command in commands), "verdict": verdict,
            **more}


def refused(text, code="fixes", fixes=(), restart=None, resume=None):
    return 1, json.dumps({"ok": False, "error": text, "refused": text, "code": code, "restart": restart,
                          "resume": resume, "fixes": list(fixes)}) + "\n", text + "\n"


ADD_FETCH = item("mcp:fetch2", "the MCP server fetch2 is not added on this host", "add it from its signed catalog",
                 [["sandbox-ai", "mcp", "add", "fetch2"]])


def at_once(function, *args, done, **kw):
    try:
        result = function(*args)
    except Exception as exc:  # noqa: BLE001 - as background hands it on
        done(None, exc)
        return
    done(result, None)


# -- what the host said, read --

def test_a_refusal_with_fixes_is_read_and_a_foreign_command_is_never_offered():
    foreign = item("x:y", "y", "run it", [["curl", "https://example.invalid"]])
    error = backend.live_refused(*refused("Unknown MCP server: fetch2", fixes=[ADD_FETCH, foreign]))
    assert isinstance(error, backend.AgentsRefused) and error.code == "fixes"
    assert str(error) == "Unknown MCP server: fetch2"
    assert [fix["verdict"] for fix in error.fixes] == ["offered", "manual"]
    assert backend.live_offers(error)
    # paused and restart: checked words only
    paused = backend.live_refused(*refused("s1 is paused: resume it first", "paused", resume="s1"))
    assert paused.code == "paused" and paused.resume == "s1"
    bad = backend.live_refused(*refused("x", "paused", resume="../s1"))
    assert bad.resume is None
    restart = backend.live_refused(*refused("only a restart", "restart", restart=["resume", "s1", "--restart"]))
    assert restart.restart == ["resume", "s1", "--restart"]


def test_an_older_answer_or_a_success_is_no_structured_refusal():
    assert backend.live_refused(0, "{}", "") is None
    assert backend.live_refused(2, "", "sandbox-ai: error: unrecognized arguments: --json") is None
    plain = backend.live_refused(*refused("no", "refused"))
    assert plain.code == "refused" and not backend.live_offers(plain), "a plain refusal is said as before"


def test_a_device_given_with_a_udev_rule_to_add_carries_it_as_a_root_fix():
    udev = item("udev:ttyUSB0", "your user cannot open /dev/ttyUSB0", "add the udev rule",
                [["sudo", "sh", "-c", "echo rule > /etc/udev/rules.d/70-sandbox-ai.rules"]], verdict="manual")
    done = backend.live_done(0, json.dumps({"ok": True, "device": "/dev/ttyUSB0", "fixes": [udev]}), "given\n")
    assert isinstance(done, backend.LiveDone) and done[0] == 0 and done[1] == "given\n"
    assert [fix["id"] for fix in done.fixes] == ["udev:ttyUSB0"]
    assert backend.root_fix_commands(done.fixes[0]) and live_fixes.runnable(done.fixes[0]) == "root"
    assert backend.live_done(1, "x", "y") == (1, "x", "y")


# -- asked once, done there, then the action again --

class Sai:
    def __init__(self):
        self.ran = []

    def host_run(self, host, *args, timeout=120, input=None):
        self.ran.append((host, *args))
        return 0, "", ""


@pytest.fixture
def page(qapp, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "AUTO_CHOICE", None)
    monkeypatch.setattr(widgets, "SHOWN", [])
    monkeypatch.setattr(live_fixes, "background", at_once)
    shown = QtWidgets.QWidget()
    yield shown
    shown.close()


def test_what_fixes_it_is_asked_once_done_on_that_host_and_the_action_runs_again(page):
    sai, again = Sai(), []
    error = backend.live_refused(*refused("Unknown MCP server: fetch2", fixes=[ADD_FETCH]))
    assert live_fixes.handled(page, sai, "ct1", live_fixes.refusal(error=error), lambda: again.append(1), "Add")
    assert sai.ran == [("ct1", "mcp", "add", "fetch2")] and again == [1]
    title, text, _ = widgets.SHOWN[0]
    assert text.startswith("Unknown MCP server: fetch2"), "the error first"
    assert "on ct1" in text and "copy" not in text.lower()
    # Declined: nothing runs, nothing again - and nothing more said
    widgets.AUTO_ANSWER = False
    sai.ran.clear()
    assert live_fixes.handled(page, sai, "ct1", error, lambda: again.append(2), "Add")
    assert sai.ran == [] and again == [1]


def test_a_failed_fix_is_said_first_and_the_action_is_not_tried_again(page):
    sai, again = Sai(), []
    sai.host_run = lambda host, *args, **kw: (1, "", "the catalog could not be read")
    error = backend.live_refused(*refused("Unknown MCP server: fetch2", fixes=[ADD_FETCH]))
    live_fixes.handled(page, sai, "local", error, lambda: again.append(1), "Add")
    assert again == [] and widgets.SHOWN[-1][1].startswith("Not fixed: the MCP server fetch2 is not added")
    assert "the catalog could not be read" in widgets.SHOWN[-1][1]


def test_a_server_in_two_catalogs_is_one_question_its_catalogs_the_answers(page, monkeypatch):
    """Audit 5 F11: "manual, choose one: ..." was a dead end - each catalog is an answer, the one chosen is added."""
    sai = Sai()
    fixes = [item(f"mcp:{prefix}:fetch2", "the MCP server fetch2 is in two catalogs", f"add it from {prefix}",
                  [["sandbox-ai", "mcp", "add", f"{prefix}:fetch2"]], choice="catalog:mcp:fetch2")
             for prefix in ("mcp", "hub")]
    monkeypatch.setattr(widgets, "AUTO_CHOICE", "mcp:hub:fetch2")
    error = backend.live_refused(*refused("fetch2 is in two catalogs", fixes=fixes))
    live_fixes.handled(page, sai, "local", error, lambda: None, "Add")
    assert sai.ran == [("local", "mcp", "add", "hub:fetch2")]
    assert "which one?" in widgets.SHOWN[0][1]


def test_a_paused_start_is_resumed_there_then_the_action_runs_again(page):
    sai, again = Sai(), []
    error = backend.live_refused(*refused("s1 is paused: resume it first", "paused", resume="s1"))
    assert live_fixes.handled(page, sai, "ct1", error, lambda: again.append(1), "Add")
    assert sai.ran == [("ct1", "resume", "s1")] and again == [1]


def test_a_license_is_asked_on_its_own_and_a_root_fix_runs_in_a_terminal_there(page, monkeypatch):
    sai = Sai()
    sai.root_terminal = lambda host, commands: ["ssh", host, *commands]
    licensed = item("toolchain:android-sdk", "android-sdk is not in the store", "build it",
                    [["sandbox-ai", "toolchain", "add", "android-sdk", "--accept-license"]], terms="license")
    asked = []
    real = widgets.choose
    monkeypatch.setattr(live_fixes, "choose", lambda *a, **k: asked.append(a[2]) or real(*a, **k))
    live_fixes.offer(page, sai, "local", "refused", [licensed], lambda: None, "Add")
    assert len(asked) == 2 and "accepts the license" in asked[1]
    assert sai.ran == [("local", "toolchain", "add", "android-sdk", "--accept-license")]


def test_nothing_doable_from_here_is_not_asked(page):
    manual = item("x:y", "y", "do it yourself", [["curl", "x"]], verdict="manual")
    assert live_fixes.offer(page, Sai(), "local", "refused", [manual], lambda: None, "Add") is False
    assert widgets.SHOWN == []


# -- the pages --

@pytest.fixture
def sai(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    sai = backend.SandboxAI()
    sai.asked, sai.answers = [], {}

    def host_run(name, *args, timeout=120, input=None):
        sai.asked.append((name, *args))
        for length in range(len(args), 0, -1):
            if args[:length] in sai.answers:
                answer = sai.answers[args[:length]]
                return answer(name, args) if callable(answer) else answer
        return 0, "", ""
    monkeypatch.setattr(sai, "host_run", host_run)
    monkeypatch.setattr(sai, "hosts_supported", lambda: True)
    monkeypatch.setattr(sai, "host_entries", lambda: [dict(h) for h in HOSTS])
    monkeypatch.setattr(sai, "host_mcp_servers", lambda host: [("fetch", "running", "", "python3 fetch")])
    return sai


@pytest.fixture
def ui(qapp, sai, monkeypatch):
    from sandbox_ai_app import board_view, ui as module
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "AUTO_CHOICE", None)
    monkeypatch.setattr(widgets, "SHOWN", [])
    monkeypatch.setattr(live_fixes, "background", at_once)
    for target in (module, board_view):
        monkeypatch.setattr(target, "ask_first", lambda *a, **k: True)
        monkeypatch.setattr(target, "background", at_once)
    monkeypatch.setattr(secret_copy, "gate", lambda *args, **kwargs: False)
    monkeypatch.setattr(team_build, "background", at_once)
    return module


def sessions_page(ui, sai, monkeypatch):
    instance = backend.Instance("session", "session:api", "api", run="claude-1", session="api", state="running",
                                agent="claude", record={"mcp_servers": []})
    page = ui.SandboxesPage(sai, lambda *a, **k: None)
    monkeypatch.setattr(page, "current", lambda: instance)
    return page


def attaches(sai):
    return [asked for asked in sai.asked if asked[1:3] == ("mcp", "attach") and "--help" not in asked]


def test_add_mcp_server_live_adds_what_the_host_lacks_then_attaches(ui, sai, monkeypatch):
    """Reported (audit 3): an MCP server not added on the host was refused with lines to copy. Now: asked once,
    added there, attached again."""
    tries = []

    def attach(host, args):
        if "--help" in args:
            return 0, "--live --json", ""
        tries.append(args)
        if len(tries) == 1:
            return refused("Unknown MCP server: fetch2; defined: fetch", fixes=[ADD_FETCH])
        return 0, json.dumps({"attached": "live", "agent_restart": "no", "message": "api reaches fetch2 now"}), ""
    sai.answers[("mcp", "attach")] = attach
    page = sessions_page(ui, sai, monkeypatch)
    page.mcp_for("ct1", "api", "server", "fetch2")
    assert ("ct1", "mcp", "add", "fetch2") in sai.asked
    assert len(attaches(sai)) == 2, "attached again after the add"
    assert not any("was not attached" in text for _, text, _ in widgets.SHOWN)


def test_add_mcp_server_from_the_catalog_of_the_host(ui, sai, monkeypatch):
    """Audit 5 F12: Add MCP server… listed only the servers added already (1 of 77): From the catalog… offers the
    catalog's others, the one chosen is added there, then attached."""
    monkeypatch.setattr(sai, "host_mcp_catalog", lambda host: ([("mcp", {"name": "fetch", "title": "Fetch"}),
                                                                ("mcp", {"name": "yara", "title": "YARA rules"}),
                                                                ("hub", {"name": "yara", "title": "YARA (hub)"})], []))
    monkeypatch.setattr(widgets, "AUTO_CHOICE", "yara")
    monkeypatch.setattr(ui.LiveMcpDialog, "exec", lambda dialog: (dialog.choice.setCurrentIndex(
        dialog.choice.findData(ui.CATALOG_CHOICE)), QtWidgets.QDialog.DialogCode.Accepted)[-1])
    tries = []
    two = [item(f"mcp:{prefix}:yara", "yara is in two catalogs", f"add it from {prefix}",
                [["sandbox-ai", "mcp", "add", f"{prefix}:yara"]], choice="catalog:mcp:yara") for prefix in ("mcp", "hub")]

    def attach(host, args):
        if "--help" in args:
            return 0, "--live --json", ""
        tries.append(args)
        return refused("Unknown MCP server: yara", fixes=two) if len(tries) == 1 else \
            (0, json.dumps({"attached": "live", "agent_restart": "no", "message": "ok"}), "")
    sai.answers[("mcp", "attach")] = attach
    page = sessions_page(ui, sai, monkeypatch)
    page.add_mcp()
    assert attaches(sai)[0][3] == "yara", "the catalog's server, never one added already"
    assert ("local", "mcp", "add", "mcp:yara") in sai.asked and len(attaches(sai)) == 2


def test_a_server_kept_for_after_a_restart_offers_the_ways_on_as_buttons(ui, sai, monkeypatch):
    """Audit 5 F13: "Restart it now ...: sandbox-ai mcp attach ... --restart" came as lines: now Attach live now /
    Restart now / Later - Attach live now attaches it to the running sandbox (asked once, with Attach to…)."""
    monkeypatch.setattr(sai, "mcp_attach_supported", lambda: True)
    monkeypatch.setattr(sai, "mcp_servers", lambda: [("fetch", "running", "python3 fetch")])
    monkeypatch.setattr(sai, "mcp_serving", lambda: {})
    monkeypatch.setattr(sai, "mcp_attach_targets", lambda: [])
    page = ui.McpPage(sai)
    monkeypatch.setattr(ui.AttachServerDialog, "exec", lambda dialog: QtWidgets.QDialog.DialogCode.Accepted)
    monkeypatch.setattr(ui.AttachServerDialog, "values", lambda dialog: ("api", False))
    monkeypatch.setattr(sai, "host_mcp_attach", lambda host, name, start, restart=False, again=(): {
        "attached": "after a restart", "message": "Restart it now: sandbox-ai mcp attach fetch api --restart"})
    live = []
    monkeypatch.setattr(sai, "host_mcp_attach_live", lambda host, start, server=None, **kw: live.append(
        (host, start, server)) or {"attached": "live", "agent_restart": "no", "message": "now"})
    monkeypatch.setattr(widgets, "AUTO_CHOICE", "live")
    page.attach_targets_read("local", "fetch", [{"name": "api", "agent": "claude", "state": "running", "mcp": []}],
                             None)
    question = next(text for _, text, _ in widgets.SHOWN if "not now" in text)
    assert "from its next start on, not now" in question and "sandbox-ai" not in question
    assert live == [("local", "api", "fetch")]
    page.close()


def test_the_mcp_test_offers_its_fixes_as_a_button_and_tests_again(ui, sai, monkeypatch):
    """Audit G1 item 4: MCP › Test said "Fix: sandbox-ai mcp ...; sandbox-ai build ..." as text."""
    monkeypatch.setattr(sai, "mcp_attach_supported", lambda: True)
    monkeypatch.setattr(sai, "mcp_servers", lambda: [("fetch", "stopped", "python3 fetch")])
    monkeypatch.setattr(sai, "mcp_serving", lambda: {})
    monkeypatch.setattr(sai, "mcp_attach_targets", lambda: [])
    monkeypatch.setattr(widgets, "show_text_window", lambda *a, **k: None)
    page = ui.McpPage(sai)
    build = item("image:mcp-fetch", "the image of fetch is not built", "build it", [["sandbox-ai", "build", "mcp-fetch"]])
    retested = []
    monkeypatch.setattr(sai, "host_mcp_selftest", lambda host, names: retested.append(names) or [
        {"name": "fetch", "ok": True, "tools": 3, "seconds": 1, "fixes": []}])
    page.tested("local", "Test", [{"name": "fetch", "ok": False, "reason": "no image", "fix": "sandbox-ai build x",
                                   "fixes": [build]}], None)
    assert ("local", "build", "mcp-fetch") in sai.asked and retested == [["fetch"]]
    page.close()


def test_a_kit_given_to_a_paused_start_resumes_it_there_then_gives_it_again(page, monkeypatch):
    from sandbox_ai_app import kits_live_view
    sai, again = Sai(), []
    error = backend.live_refused(*refused("api is paused: resume it first", "paused", resume="api"))
    kits_live_view.given(page, sai, "ct1", "api", "Add kit", None, error, again=lambda: again.append(1))
    assert sai.ran == [("ct1", "resume", "api")] and again == [1]


def test_the_mcp_check_offers_its_fixes_and_checks_again(ui, sai, monkeypatch):
    """Dead-end round R20: MCP › Check put "Fix: sandbox-ai mcp login hosted" in its column's tooltip, and nothing
    did it - Test offered its fixes, Check did not."""
    monkeypatch.setattr(sai, "mcp_attach_supported", lambda: True)
    monkeypatch.setattr(sai, "mcp_servers", lambda: [("hosted", "stopped", "remote https://mcp.example.org/mcp")])
    monkeypatch.setattr(sai, "mcp_serving", lambda: {})
    monkeypatch.setattr(sai, "mcp_attach_targets", lambda: [])
    page = ui.McpPage(sai)
    monkeypatch.setattr(page, "refresh", lambda: None)
    build = item("image:mcp-fetch", "the image of fetch is not built", "build it", [["sandbox-ai", "build", "mcp-fetch"]])
    checked = []
    monkeypatch.setattr(sai, "host_mcp_check", lambda host, names: checked.append(names) or [
        {"server": "fetch", "result": "ok", "tools": 3, "seconds": 1, "fixes": []}])
    page.checked("local", "Check", [{"server": "fetch", "result": "failed", "reason": "no image",
                                     "fix": "sandbox-ai build mcp-fetch", "fixes": [build]},
                                    {"server": "other", "result": "ok", "tools": 1, "seconds": 1, "fixes": []}], None)
    assert ("local", "build", "mcp-fetch") in sai.asked and checked == [["fetch"]]
    assert page.checks["fetch"]["result"] == "ok"
    # nothing to do from here: nothing asked, nothing checked again
    sai.asked.clear()
    page.checked("local", "Check", [{"server": "fetch", "result": "failed", "reason": "why", "fix": "",
                                     "fixes": []}], None)
    assert sai.asked == [] and checked == [["fetch"]]
    page.close()


def test_the_backend_reads_the_fixes_of_an_mcp_check(sai, monkeypatch):
    login = item("login:mcp-hosted", "MCP server hosted needs your login at its provider", "log in in your browser",
                 [["sandbox-ai", "mcp", "login", "hosted"]], terminal=True)
    rows = [{"server": "hosted", "result": "failed", "reason": "needs your login", "fix": "sandbox-ai mcp login hosted",
             "fixes": [login]}]
    monkeypatch.setattr(sai, "host_run", lambda host, *args, timeout=120, input=None: (1, json.dumps(rows), ""))
    (row,) = sai.host_mcp_check("local", ["hosted"])
    assert [fix["id"] for fix in row["fixes"]] == ["login:mcp-hosted"]
    assert row["fixes"][0]["commands"] == [["sandbox-ai", "mcp", "login", "hosted"]]


def test_a_remote_server_is_added_from_the_page_and_its_login_follows(ui, sai, monkeypatch):
    """Dead-end round R20: the MCP page had Log in… for a remote server, but no way to add one (only `sandbox-ai mcp
    add NAME --url URL` on the host)."""
    from sandbox_ai_app import mcp_remote_view
    monkeypatch.setattr(sai, "mcp_attach_supported", lambda: True)
    monkeypatch.setattr(sai, "mcp_servers", lambda: [])
    monkeypatch.setattr(sai, "mcp_serving", lambda: {})
    monkeypatch.setattr(sai, "mcp_attach_targets", lambda: [])
    monkeypatch.setattr(mcp_remote_view, "background", lambda function, done, **kw: at_once(function, done=done))
    page = ui.McpPage(sai)
    monkeypatch.setattr(page, "host", lambda: "ct1")
    refreshed, terminals = [], []
    monkeypatch.setattr(page, "refresh", lambda: refreshed.append(1))

    class Window:
        def in_terminal(self, argv, title, ended=None):
            terminals.append(argv[-4:])
            ended()
    monkeypatch.setattr(page, "window", lambda: Window())
    sai.answers[("mcp", "add")] = (0, "sandbox-ai mcp: hosted added\nsandbox-ai mcp: log in to it once (your browser "
                                      "opens): sandbox-ai mcp login hosted\n", "")
    mcp_remote_view.add_remote(page, {"name": "hosted", "url": "https://mcp.example.org/mcp", "no_login": False,
                                      "sse": False, "client_id": "", "scope": "read  write"})
    assert ("ct1", "mcp", "add", "--url=https://mcp.example.org/mcp", "--oauth-scope=read write", "hosted") in sai.asked
    assert terminals == [["login", "hosted", "--host", "ct1"]] and refreshed == [1]
    # no login: none follows; a URL that is none is said before anything runs
    sai.answers[("mcp", "add")] = (0, "sandbox-ai mcp: open added\n", "")
    mcp_remote_view.add_remote(page, {"name": "open", "url": "https://o.example.org/", "no_login": True, "sse": True,
                                      "client_id": "", "scope": ""})
    assert ("ct1", "mcp", "add", "--url=https://o.example.org/", "--sse", "--no-login", "open") in sai.asked
    assert len(terminals) == 1 and refreshed == [1, 1]
    asked = len(sai.asked)
    mcp_remote_view.add_remote(page, {"name": "x", "url": "http://plain.example.org/", "no_login": False,
                                      "sse": False, "client_id": "", "scope": ""})
    assert len(sai.asked) == asked and any("https://HOST/PATH" in text for _, text, _ in widgets.SHOWN)
    dialog = mcp_remote_view.RemoteServerDialog(page, "ct1")
    dialog.name.setText("elevenlabs")
    assert dialog.values()["url"] == "" and "ct1" in dialog.windowTitle()
    page.close()
