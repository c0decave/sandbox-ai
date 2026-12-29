"""Dead-end round 9, slice 5a (bridges, agents and kits while a sandbox runs, the browser, logins, LLM endpoints and
their sharing, MCP endpoints and Burp, defaults, all users): where these commands met a next step sandbox-ai can do,
they named a command to copy. Each is offered and done right there now (asked once on a terminal; with no terminal
the refusal stands, said as before) - tested through the commands' own entry points, and a scan per pattern so that
a new site of it fails."""
import ast
import importlib.util
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def strings_of(file, function=None):
    """The string literals (f-strings joined) of FILE, or of its FUNCTION only."""
    tree = ast.parse((ROOT / "sandbox" / file).read_text())
    if function:
        tree = next(node for node in ast.walk(tree)
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == function)
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.JoinedStr):
            found.append("".join(v.value for v in node.values if isinstance(v, ast.Constant)))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            found.append(node.value)
    return found


# -- login AGENT --host HOST: made there --------------------------------------------------------------------------------

login = load("sandbox_ai_login_r9s5a", "login.py")


def test_a_login_on_another_host_is_made_there(monkeypatch):
    """It refused with "a login on another host: sandbox-ai hosts run HOST -- login AGENT" to type."""
    called = []
    monkeypatch.setattr(login.subprocess, "call", lambda argv: called.append(argv) or 0)
    assert login.cli(["claude", "--host", "box"]) == 0
    assert called and called[0][-6:] == ["hosts", "run", "box", "--", "login", "claude"], called
    called.clear()
    assert login.cli(["codex", "--host", "box", "--logout"]) == 0
    assert called[0][-7:] == ["hosts", "run", "box", "--", "login", "codex", "--logout"], called


def test_no_login_refusal_names_hosts_run_to_type():
    assert not [text for text in strings_of("login.py", "cli") if "hosts run" in text]


# -- agents add / attach --agent: the companion's terminal ------------------------------------------------------------

ag = load("sandbox_ai_agents_live_r9s5a", "agents_live.py")


def offered_to(monkeypatch, module, answer=0):
    """fixes.next_offered / step_asked of MODULE's fixes, recorded: [(what, command)]."""
    fixes = module.module("fixes")
    asked = []
    monkeypatch.setattr(fixes, "next_offered", lambda what, command, **_: asked.append((what, list(command))) or answer)
    monkeypatch.setattr(fixes, "step_asked", lambda what, command, **_: asked.append((what, list(command))) or True)
    return asked


def test_agents_add_opens_the_companions_terminal_when_asked(monkeypatch):
    """It said "Its terminal: sandbox-ai attach web --agent codex" to type."""
    asked = offered_to(monkeypatch, ag)
    monkeypatch.setattr(ag, "add_companion", lambda *a, **k: {
        "ok": True, "start": "web", "agent": "codex", "added": "live", "terminal": ["attach", "web", "--agent", "codex"],
        "message": "Codex joined web"})
    assert ag.main(["add", "web", "codex"]) == 0
    assert asked == [("open its terminal", ["sandbox-ai", "attach", "web", "--agent", "codex"])], asked


def test_agents_add_of_one_that_is_there_opens_its_terminal(monkeypatch, capsys):
    asked = offered_to(monkeypatch, ag)

    def there(*a, **k):
        raise ag.Refused("Codex is in web already (--with at its start): its terminal is sandbox-ai attach web --agent "
                         "codex", "exists", terminal=["attach", "web", "--agent", "codex"])
    monkeypatch.setattr(ag, "add_companion", there)
    assert ag.main(["add", "web", "codex"]) == 0
    assert asked == [("open its terminal", ["sandbox-ai", "attach", "web", "--agent", "codex"])], asked


def test_attach_to_a_companion_whose_program_ended_starts_it_again_and_attaches(monkeypatch):
    asked = offered_to(monkeypatch, ag)
    starts = ag.mcp().starts_module()
    monkeypatch.setattr(starts, "find", lambda name, found=None: {"name": "web", "id": "web", "run": "session-web",
                                                                  "agent": "claude"})
    monkeypatch.setattr(ag.mcp().net_module(), "running", lambda: {"session-web": {"agent": "claude"}})
    monkeypatch.setattr(ag, "terminal_companions", lambda record: ["codex"])
    monkeypatch.setattr(ag, "tab_session_there", lambda entry, record, agent: False)
    added, attached = [], []
    monkeypatch.setattr(ag, "add_companion", lambda start, agent, **k: added.append((start, agent)) or {})
    monkeypatch.setattr(ag.sessions(), "shell", lambda ident, argv, tty=False: attached.append(argv) or 0)
    assert ag.attach("web", "codex") == 0
    assert asked[0][1] == ["sandbox-ai", "agents", "add", "web", "codex"] and added == [("web", "codex")]
    assert attached and attached[0][:2] == ["tmux", "-u"] and attached[0][-3:-1] == ["attach-session", "-t"]


def test_a_run_without_a_shell_relay_names_its_restart_for_the_offer():
    tree = ast.parse((ROOT / "sandbox" / "agents_live.py").read_text())
    calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "Refused"
             and any("restart it" in text and "--restart" in text for text in strings_of_node(node))]
    assert calls and all(len(call.args) >= 3 or any(k.arg == "restart" for k in call.keywords) for call in calls), \
        "a refusal that names a restart carries its words (restart_offered asks and does it)"


def strings_of_node(node):
    found = []
    for item in ast.walk(node):
        if isinstance(item, ast.JoinedStr):
            found.append("".join(v.value for v in item.values if isinstance(v, ast.Constant)))
        elif isinstance(item, ast.Constant) and isinstance(item.value, str):
            found.append(item.value)
    return ["".join(found)]


# -- browser open / size / status: a start without a browser ---------------------------------------------------------

bl = load("sandbox_ai_browser_live_r9s5a", "browser_live.py")


@pytest.fixture
def no_browser(monkeypatch):
    """The start web runs without a browser; browser start records one; fixes' question answered yes."""
    state = {"browser": None, "started": []}
    fixes = bl.launcher().FIXES
    monkeypatch.setattr(fixes, "step_asked", lambda what, command, **_: state.setdefault("asked", []).append(
        list(command)) or True)

    def target(name, option, need_live=True, **_):
        return {"name": "web", "run": "session-web"}, {"run": "session-web", "directory": "/nonexistent",
                                                       "browser": state["browser"]}, {}
    monkeypatch.setattr(bl, "target", target)

    def start(name, kind=None, *a, **k):
        state["started"].append(name)
        state["browser"] = {"kind": "chromium", "control": "human"}
        return {"ok": True}
    monkeypatch.setattr(bl, "start", start)
    return state


def test_browser_open_without_a_browser_starts_one_and_opens(no_browser, monkeypatch):
    """It refused with "web has no browser now: sandbox-ai browser start web gives it one"."""
    opened = []

    def open_target(name, text, dry_run=False, out=print, cwd=None):
        _, record, _ = bl.target(name, [], need_live=False)
        if record["browser"] is None:
            raise bl.Refused("web has no browser now: sandbox-ai browser start web gives it one", "no-browser")
        opened.append(text)
        return {"ok": True}
    monkeypatch.setattr(bl, "open_target", open_target)
    assert bl.main(["open", "web", "https://example.org/"]) == 0
    assert no_browser["asked"] == [["sandbox-ai", "browser", "start", "web"]] and no_browser["started"] == ["web"]
    assert opened == ["https://example.org/"]


def test_browser_size_without_a_browser_starts_one(no_browser, monkeypatch):
    calls = []

    def size(name, value, out=print, **_):
        calls.append(value)
        if no_browser["browser"] is None:
            raise bl.Refused("web has no browser now: sandbox-ai browser start web", "no-browser")
        return {"ok": True, "size": [1600, 1000]}
    monkeypatch.setattr(bl, "size", size)
    assert bl.main(["size", "web", "1600x1000"]) == 0
    assert calls == ["1600x1000", "1600x1000"] and no_browser["started"] == ["web"]


def test_every_no_browser_refusal_carries_its_code():
    """A refusal "has no browser now: sandbox-ai browser start ..." without the code no-browser is a line to type."""
    tree = ast.parse((ROOT / "sandbox" / "browser_live.py").read_text())
    missed = [node.lineno for node in ast.walk(tree) if isinstance(node, ast.Call)
              and getattr(node.func, "id", "") == "Refused" and "has no browser now" in strings_of_node(node)[0]
              and "browser start" in strings_of_node(node)[0]
              and not any(isinstance(arg, ast.Constant) and arg.value == "no-browser" for arg in node.args[1:])
              and "no-browser" not in strings_of_node(node)[0].split("now")[0]]
    assert missed == [], missed


# -- kits attach / connectors / restart-agent: what the agent needs to see it -----------------------------------------

kl = load("sandbox_ai_kits_live_r9s5a", "kits_live.py")
kc = load("sandbox_ai_kitctl_r9s5a", "kitctl.py")


def test_kits_attach_starts_the_agent_again_when_asked(monkeypatch):
    """It said "start the agent again to use it: sandbox-ai kits restart-agent web" to type."""
    fixes = kl.launcher().FIXES
    asked = []
    monkeypatch.setattr(fixes, "next_offered", lambda what, command, **_: asked.append(list(command)) or 0)
    result = {"start": "web", "restarted": False, "reload": [kl.advice("codex", "prompts", False, True)]}
    assert kl.run_cli(lambda out: result, False) == 0
    assert asked == [["sandbox-ai", "kits", "restart-agent", "web"]], asked


def test_kits_attach_of_what_a_start_gives_offers_the_sandboxs_restart(monkeypatch):
    fixes = kl.launcher().FIXES
    words = []
    monkeypatch.setattr(fixes, "restart_offered", lambda error, words_=None, **_: words.append(words_) or 0)
    result = {"start": "web", "restarted": False, "reload": [kl.advice("claude", "hooks")]}
    assert kl.run_cli(lambda out: result, False) == 0
    assert words == [["resume", "web", "--restart"]], words


def test_connectors_offer_claude_codes_new_start():
    result = {"start": "web", "restarted": False, "reload": [{"text": "now: sandbox-ai kits restart-agent web"}]}
    asked = []
    fixes = type("F", (), {"next_offered": staticmethod(lambda what, command, **_: asked.append(command) or 0)})
    assert kl.reload_offered(result, fixes) == 0 and asked == [["sandbox-ai", "kits", "restart-agent", "web"]]
    connectors = [node for node in ast.walk(ast.parse((ROOT / "sandbox" / "kits_live.py").read_text()))
                  if isinstance(node, ast.FunctionDef) and node.name == "claude_connectors"][0]
    assert "'reload'" in ast.unparse(connectors), "its result names the restart-agent for the offer"


def test_restart_agent_refusals_carry_the_starts_restart():
    """restart_offered asks and restarts only what names its words: a plain ValueError said the line to type."""
    tree = ast.parse((ROOT / "sandbox" / "kits_live.py").read_text())
    missed = [node.lineno for node in ast.walk(tree) if isinstance(node, ast.Raise) and node.exc is not None
              and isinstance(node.exc, ast.Call) and getattr(node.exc.func, "id", "") == "ValueError"
              and re.search(r"sandbox-ai resume \S* ?--restart\"?$", strings_of_node(node.exc)[0].rstrip(")"))]
    # (left, said in the slice's report: OpenCode's npm plugin needs a kit and a package name of yours; a start
    # without the plugin store gets it only with a new start that has it)
    allowed = {line for line, text in enumerate((ROOT / "sandbox" / "kits_live.py").read_text().splitlines(), 1)
               if "OpenCode loads its npm plugins at its start" in text or "started without the plugin store" in text}
    assert [line for line in missed if line not in allowed] == [], f"raise refused(..., 'restart', [...]) at {missed}"


def test_restart_agent_with_changed_workspace_files_asks_and_starts_it(monkeypatch, capsys):
    calls = []

    def restart_agent(start, out=print, target_found=None, accept_changes=False):
        calls.append(accept_changes)
        if not accept_changes:
            raise kc.live().WorkspaceChanged("web: since its start, files ... changed: .mcp.json (changed)", [])
        return {"start": "web", "restarted": True}
    monkeypatch.setattr(kc.live(), "restart_agent", restart_agent)
    fixes = kc.module("fixes")
    monkeypatch.setattr(fixes, "on_terminal", lambda: True)
    monkeypatch.setattr(fixes, "choice_asked", lambda question, **_: "with these changes" in question)
    assert kc.main(["restart-agent", "web"]) == 0
    assert calls == [False, True], calls
    monkeypatch.setattr(fixes, "choice_asked", lambda question, **_: False)
    calls.clear()
    assert kc.main(["restart-agent", "web"]) == 1 and calls == [False]


def test_plugins_attach_to_codex_keeps_it_when_asked_and_offers_the_restart(monkeypatch):
    fixes = kl.launcher().FIXES
    calls, asked = [], []

    def plugin_attach(start, plugin, keep=False, restart=False, out=print, allow_findings=False):
        calls.append(keep)
        if not keep:
            raise kl.refused("Codex gets a plugin only at its sandbox's start ...: add --keep ...", "keep")
        return {"start": "web", "restarted": False, "reload": [kl.advice("codex", "plugins")]}
    monkeypatch.setattr(kl, "plugin_attach", plugin_attach)
    monkeypatch.setattr(fixes, "step_asked", lambda what, command, **_: asked.append(command) or True)
    monkeypatch.setattr(fixes, "restart_offered", lambda error, words=None, **_: asked.append(words) or 0)
    assert kl.plugins_cli(["attach", "web", "x@market"]) == 0
    assert calls == [False, True]
    assert asked == [["sandbox-ai", "plugins", "attach", "web", "x@market", "--keep"], ["resume", "web", "--restart"]]


# -- a host's sandbox-ai too old for the command: its update offered (hosts.run_updated) --------------------------------

def test_the_commands_of_this_slice_ask_a_host_through_run_updated():
    """run_reached alone gave an older host's refusal (or "update it: sandbox-ai hosts update HOST") as it was."""
    missed = [file for file in ("kitctl.py", "login.py", "llm_03_agents_relay_config.py")
              if "run_reached(" in (ROOT / "sandbox" / file).read_text()]
    assert missed == [], missed


def test_kits_add_hook_offers_its_review(monkeypatch, tmp_path):
    asked = []
    monkeypatch.setattr(kc.module("fixes"), "next_offered", lambda what, command, **_: asked.append(command) or 0)
    monkeypatch.setitem(kc.COMMANDS, "add-hook", lambda a, out: 0)
    monkeypatch.setattr(kc, "changing", lambda: __import__("contextlib").nullcontext())
    assert kc.main(["add-hook", "mykit", str(tmp_path / "hook.sh")]) == 0
    assert asked == [["sandbox-ai", "kits", "trust-hooks", "mykit"]], asked


# -- llm share: a key missing on a host, a locked store there, a key not kept here --------------------------------------

ls_ = load("sandbox_ai_llm_share_r9s5a", "llm_share.py")


def test_a_shared_servers_missing_key_is_sent_and_a_locked_store_unlocked_when_asked(monkeypatch):
    """Its lines said "key missing there (...: sandbox-ai llm share NAME --key-to HOST)" and "its secret store is
    locked (sandbox-ai hosts run HOST -- secrets unlock)" to type."""
    monkeypatch.setattr(ls_, "view", lambda endpoint, document=None: {"key_to": ["a"], "hosts": [
        {"host": "box", "copied": True, "key": "missing"}, {"host": "mac", "copied": True, "key": "locked"},
        {"host": "a", "copied": True, "key": "sent"}]})
    monkeypatch.setattr(ls_, "key_names", lambda endpoint: ["OPENROUTER_KEY"])
    shared, asked = [], []
    monkeypatch.setattr(ls_, "share", lambda name, key_to=None, out=print, **_: shared.append(key_to) or 0)

    class Fixes:
        on_terminal = staticmethod(lambda: True)
        next_offered = staticmethod(lambda what, command, **_: asked.append(command) or 0)
        choice_asked = staticmethod(lambda question, **_: asked.append(question) or True)
    assert ls_.keys_offered("router", {}, {}, out=lambda line: None, fixes=Fixes) == ["box"]
    assert ["sandbox-ai", "hosts", "run", "mac", "--", "secrets", "unlock"] in asked
    assert any("send the key of router" in str(item) and "box" in str(item) for item in asked)
    assert shared == [["a", "box"]], shared


def test_a_key_to_send_that_is_not_kept_here_is_asked_for():
    source = (ROOT / "sandbox" / "llm_share.py").read_text()
    site = source.index("on this machine to send to")
    assert "secret_offered(" in source[site - 600:site], "kept right there when asked (an explicit share or sync)"


# -- list --all-users as a user: run with sudo when asked ---------------------------------------------------------------

au = load("sandbox_ai_allusers_r9s5a", "allusers.py")


def test_list_all_users_as_a_user_runs_it_with_sudo_when_asked(monkeypatch):
    """It refused with "another user's: sudo sandbox-ai list --all-users" to type."""
    from types import SimpleNamespace
    monkeypatch.setattr(au, "effective_uid", lambda: 1000)
    fixes = au.module("fixes")
    monkeypatch.setattr(fixes, "on_terminal", lambda: True)
    questions, ran = [], []
    monkeypatch.setattr(fixes, "answer", lambda question, read=None: questions.append(question) or "y")
    monkeypatch.setattr(au.subprocess, "call", lambda command: ran.append(command) or 0)
    args = SimpleNamespace(all_users=True, user=None, stopped=True, mcp=False, all=False, json=False, no_trunc=False)
    assert au.list_command(args) == 0
    assert ran and ran[0][0] == "sudo" and ran[0][-3:] == ["list", "--all-users", "--stopped"], ran
    assert "sudo" in questions[0]
    monkeypatch.setattr(fixes, "on_terminal", lambda: False)
    with pytest.raises(ValueError, match="only root"):
        au.list_command(args)


# -- MCP: a token or licence key that is not kept ---------------------------------------------------------------------

mc = load("sandbox_ai_mcp_r9s5a", "mcp.py")


def test_mcp_add_asks_for_a_missing_secret_and_reads_it_again(monkeypatch):
    """`mcp add` of Burp Professional or an endpoint entry said "sandbox-ai secrets set NAME ..., then add it again"."""
    kept = {}
    asked = []
    monkeypatch.setattr(mc.launcher().FIXES, "secret_offered",
                        lambda name, what="", **_: asked.append((name, what)) or kept.setdefault(name, "v") == "v")
    value = mc.offered_secret_value(lambda name: kept.get(name), "the token of x64dbg")
    assert value("X64DBG_TOKEN") == "v" and asked == [("X64DBG_TOKEN", "the token of x64dbg")]
    assert value("X64DBG_TOKEN") == "v" and len(asked) == 1, "asked only while it is not kept"
    source = (ROOT / "sandbox" / "mcp_03_add_pull_start.py").read_text()
    assert source.count("offered_secret_value(secret_value") >= 2, "Burp's licence key and an endpoint's token"


def test_a_start_whose_endpoint_token_is_not_kept_has_it_as_a_fix():
    source = (ROOT / "sandbox" / "mcp_03_add_pull_start.py").read_text()
    site = source.index("its token is not set: sandbox-ai secrets set")
    assert "secret_fix(" in source[site:site + 500]


SECRET_ALLOWED = {
    # (the refusal of a plain value given for a secret: the value typed on the command line is never kept)
    "checked_env_value", "entry_variables", "with_start_env",
    # (recognised by fixes.recognised: the start's fix plan keeps them)
    "run_variables",
    # (a name that is not one; a note of what is read where; help)
    "checked_token_name", "definition_from_entry", "main", "parser",
    # (their callers ask: mcp add passes offered_secret_value)
    "shaped", "after_add",
    # (a status line of llm list/show: llm share's keys_offered asks after it; key_here_text: a copy's own host)
    "host_text", "key_here_text",
    # (left, said in the report: a start's warning of a login left out; the poller's background job; the LLM
    # endpoint's trouble line, which the start's plan offers - secret_trouble/locked_trouble)
    "credentials", "needed", "secret_trouble",
    # (a running server's own start: its start checked the token first - start_problems has the fix)
    "ensure_running_locked",
}


def test_every_secret_to_keep_in_these_files_is_asked_for_where_it_is_said():
    files = ["burp.py", "endpoints.py", "git_logins.py", "limits.py", "llm_01_endpoints_store_checks.py",
             "llm_share.py", "llm_04_harness_files_cli.py", "mcp_01_definitions_egress_checks.py",
             "mcp_02_mounts_images_catalog.py", "mcp_03_add_pull_start.py", "mcp_04_start_attach.py",
             "mcp_05_list_logs_watch.py"]
    missed = []
    for file in files:
        path = ROOT / "sandbox" / file
        if not path.exists():
            continue
        for function in ast.walk(ast.parse(path.read_text())):
            if not isinstance(function, ast.FunctionDef) or function.name in SECRET_ALLOWED:
                continue
            body = ast.unparse(function)
            texts = [text for text in strings_of_node(function) if "secrets set" in text]
            if "secrets set" in (ast.get_docstring(function) or ""):
                texts = [text for text in strings_of(file, function.name)
                         if "secrets set" in text and text != ast.get_docstring(function)]
            if texts and not any(word in body for word in ("secret_offered", "secret_fix", "offered_secret_value")):
                missed.append(f"{file}:{function.lineno} {function.name}")
    assert missed == [], missed


def test_mcp_allow_of_a_command_server_opens_its_own_sandbox(monkeypatch):
    """It refused with "open it there with sandbox-ai net allow mcp-NAME --allow-tcp IP:PORT" to type."""
    monkeypatch.setattr(mc, "definitions", lambda: {"demo": {"command": ["demo"]}})
    ran = []
    monkeypatch.setattr(mc.launcher().FIXES, "run_one", lambda command, terminal=False: ran.append(command) or (0, []))
    said = []
    result = mc.allow_running("demo", {"allow_tcp": ["10.0.0.5:8080"], "allow_private": [], "allow_hosts":
                                       ["git.example:443"]}, out=said.append)
    assert ran == [["sandbox-ai", "net", "allow", "mcp-demo", "--allow-tcp", "10.0.0.5:8080", "--allow-host",
                    "git.example"]], ran
    assert result["instances"] == ["mcp-demo"] and said


def test_mcp_allow_of_a_server_that_does_not_run_keeps_it_when_asked(monkeypatch):
    monkeypatch.setattr(mc, "definitions", lambda: {"gitea": {"image": "x", "network": "targets"}})
    monkeypatch.setattr(mc, "release_refusal", lambda name, wanted, runs: None)
    monkeypatch.setattr(mc, "instances", lambda name, include_stopped=False: [])
    monkeypatch.setattr(mc, "read_config", lambda: (None, {"gitea": {"image": "x", "network": "targets"}}))
    changed = []
    monkeypatch.setattr(mc, "set_definition", lambda name, changes: changed.append(changes))
    monkeypatch.setattr(mc, "set_server", lambda name, changes, out=print: changed.append(changes))
    monkeypatch.setattr(mc.launcher().FIXES, "choice_asked", lambda question, **_: "every start" in question)
    result = mc.allow_running("gitea", {"allow_tcp": ["10.0.0.5:3000"], "allow_private": [], "allow_hosts": []},
                              out=lambda line: None)
    assert result["kept"] and changed and changed[0] == {"allow_tcp": ["10.0.0.5:3000"]}, (result, changed)


def test_mcp_list_offers_what_its_notes_name(monkeypatch):
    """Its notes said "sandbox-ai mcp set NAME --recommended", "mcp update NAME", "mcp restart NAME" and
    "mcp stop INSTANCE ends it" to type."""
    asked = []

    class Fixes:
        on_terminal = staticmethod(lambda: True)
        next_offered = staticmethod(lambda what, command, **_: asked.append(command) or 0)
        choice_asked = staticmethod(lambda question, **_: asked.append(question) or True)
        run_one = staticmethod(lambda command, terminal=False: asked.append(command) or (0, []))
    found = [{"name": "chrome", "below_recommended": {"memory": "2g"}, "newer": None, "older": "x",
              "instances": [{"instance": "chrome-1", "leftover": "its start ended"}]},
             {"name": "git", "below_recommended": {}, "newer": "sha256:1", "instances": []}]
    ran = mc.list_fixes_offered(found, Fixes)
    assert ran == [["mcp", "set", "chrome", "--recommended"], ["mcp", "restart", "chrome"],
                   ["mcp", "stop", "chrome-1"], ["mcp", "update", "git"]], ran


def test_mcp_add_build_of_a_published_server_adds_its_image_when_asked(monkeypatch):
    """It refused with "X has a published image ...: sandbox-ai mcp add X adds it - nothing to build"."""
    def build_cli(a, sources):
        error = ValueError("git has a published image in its catalog: sandbox-ai mcp add git adds it - nothing to "
                           "build")
        error.code = "published"
        raise error
    monkeypatch.setattr(mc, "build_cli", build_cli)
    added = []
    monkeypatch.setattr(mc, "add", lambda name, *a, **k: added.append(name))
    monkeypatch.setattr(mc.launcher().FIXES, "step_asked", lambda what, command, **_: command[-1] == "git")
    assert mc.cli(["add", "git", "--build"]) in (0, None)
    assert added == ["git"], added
    assert 'error.code = "published"' in (ROOT / "sandbox" / "mcp_build.py").read_text()


# -- defaults set update_mode, llm limits --poll, LM Studio's load with another context --------------------------------

dc = load("sandbox_ai_defaults_r9s5a", "defaults_cmd.py")


def test_defaults_set_update_mode_runs_update_mode_when_asked(monkeypatch):
    """It refused with "update_mode is set by sandbox-ai update mode ...: sandbox-ai update mode MODE" to type."""
    fixes = dc.launcher().FIXES
    ran = []
    monkeypatch.setattr(fixes, "step_asked", lambda what, command, **_: True)
    monkeypatch.setattr(fixes, "run_one", lambda command, terminal=False: ran.append(command) or (0, []))
    assert dc.cli(["set", "update_mode", "notify"]) == 0
    assert ran == [["sandbox-ai", "update", "mode", "notify"]], ran
    monkeypatch.setattr(fixes, "step_asked", lambda what, command, **_: False)
    with pytest.raises(ValueError, match="update mode"):
        dc.cli(["set", "update_mode", "notify"])


lm = load("sandbox_ai_limits_r9s5a", "limits.py")


def test_the_poll_allowance_keeps_the_other_usage_limit_settings(monkeypatch):
    configio = lm.module("configio")
    monkeypatch.setattr(configio, "read_config_bytes", lambda path: json.dumps(
        {"usage_limits": {"poll": ["a"], "interval": 30}}).encode())
    command = lm.poll_allowed_command("router")
    assert command[:4] == ["sandbox-ai", "defaults", "set", "usage_limits"]
    assert json.loads(command[4]) == {"poll": ["a", "router"], "interval": 30}


def test_llm_limits_poll_of_one_not_allowed_offers_the_allowance():
    source = (ROOT / "sandbox" / "llm_04_harness_files_cli.py").read_text()
    site = source.index("nothing to ask for")
    assert "poll_allowed_command(" in source[site - 900:site] and "choice_asked(" in source[site - 900:site]


def test_lm_studio_load_with_another_context_unloads_the_explicit_one_when_asked(monkeypatch):
    llm = load("sandbox_ai_llm_r9s5a", "llm.py")
    calls = []

    class Client:
        endpoint = {"kind": "lmstudio", "name": "studio", "url": "http://127.0.0.1:1234"}

        def json(self, path, body=None):
            calls.append((path, body))
            if path == "/api/v1/models/load":
                return {"instance_id": "m-2"}
            return {}
    monkeypatch.setattr(llm, "clean_loaded", lambda raw: {"instances": [
        {"model": "m", "instance": "m-1", "kept": "explicit", "context": 4096}]})
    monkeypatch.setattr(llm, "loaded_raw", lambda kind, getter: {})
    monkeypatch.setattr(llm, "lmstudio_native", lambda getter: {"m": {}})
    monkeypatch.setattr(llm, "model_users", lambda endpoint, runs: {})
    monkeypatch.setattr(llm, "lmstudio_load_json", lambda client, model, context, values: (
        calls.append(("/api/v1/models/load", context)) or {"instance_id": "m-2"}, None))
    fixes = llm.fixes_module()
    monkeypatch.setattr(fixes, "choice_asked", lambda question, **_: True)
    monkeypatch.setattr(llm, "fixes_module", lambda: fixes)
    said = []
    status = llm.load_model({"kind": "lmstudio", "name": "studio", "url": "http://127.0.0.1:1234"}, "m", Client(),
                            context=32768, runs=[], out=said.append)
    assert status == 0, said
    assert calls[0] == ("/api/v1/models/unload", {"instance_id": "m-1"}), calls
    assert any(path == "/api/v1/models/load" for path, _ in calls), calls


def test_mcp_attach_for_the_next_start_offers_what_gives_it_now():
    """It said "Restart it now: sandbox-ai mcp attach NAME START --restart ..., or ... --live" to type."""
    asked = []

    class Fixes:
        next_offered = staticmethod(lambda what, command, **_: asked.append(command) or None)
        restart_offered = staticmethod(lambda error, words=None, **_: asked.append(words) or 0)
    assert mc.attach_next_offered("git", "web", {"attached": "after a restart"}, Fixes) == 0
    assert asked == [["sandbox-ai", "mcp", "attach", "git", "web", "--live"], ["mcp", "attach", "git", "web",
                                                                               "--restart"]], asked
    asked.clear()
    mc.attach_next_offered("git", "web", {"attached": "next start"}, Fixes)
    assert asked == [["sandbox-ai", "resume", "web"]]


# -- artex console of a start whose ARTEX ended: its restart -----------------------------------------------------------

ax = load("sandbox_ai_artex_r9s5a", "artex.py")


def test_artex_console_of_an_ended_artex_offers_the_sessions_restart(monkeypatch, capsys):
    """It said "restart the session for a new ARTEX (sandbox-ai stop NAME, then sandbox-ai resume NAME)"."""
    monkeypatch.setattr(ax, "consoles", lambda runs=None: [{"run": "session-web", "name": "web", "state": "ended",
                                                            "exit": 1, "log": "/x/artex.log"}])
    monkeypatch.setattr(ax, "pending", lambda runs=None: [])
    asked = []
    monkeypatch.setattr(ax, "restart_offered", lambda name: asked.append(name) or 0)
    assert ax.console_command(["console", "web"]) == 0
    assert asked == ["web"]
    assert "error: web" in capsys.readouterr().err


def test_a_tunnel_to_a_host_too_old_offers_its_update_and_asks_again():
    tunnel = load("sandbox_ai_llm_tunnel_r9s5a", "llm_tunnel.py")
    answers = [(2, "", "error: argument command: invalid choice: 'receive'"), (0, '{"ok": true, "present": true}', "")]
    updated = []

    class Hosts:
        @staticmethod
        def run(host, args, input=None, timeout=None):
            return answers.pop(0)

        @staticmethod
        def update_offered(host, text, again="run it again"):
            updated.append((host, again))
            return True

        @staticmethod
        def too_old_there(host, status, out, err):  # (its version is older: weekly review 2026-12-27, B2)
            return status == 2
    tunnel.share = lambda: type("S", (), {"OFFLINE": (255,)})
    assert tunnel.ask_host("box", ["llm", "receive", "--check", "x"], hosts=Hosts)["present"]
    assert updated == [("box", "ask it again")]
