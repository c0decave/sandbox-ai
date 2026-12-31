"""Quiet on success (user 2026-12-28, about the box after a workspace was added to a running sandbox: "diese meldung
ist unnötig. es funktioniert doch alles. sowas soll nur im --debug modus angezeigt werden. auch alle anderen boxen
dieser art nicht mehr anzeigen, nur noch wenn es fehler oder probleme gibt."). One rule (launchlog.note): an action
that worked says its one result line; its notes - a risk you chose and what it means, where to look, what was kept -
go to launcher.log, and are said only in debug mode (`sandbox-ai --debug`, SANDBOX_AI_DEBUG; the app's and the web
page's debug setting: SANDBOX_AI_NOTES). Errors, refusals and problems are said as before.

And the case itself: a workspace added under a folder an MCP server of mcp.json mounts (`/`, in the user's case) was
said to "lie in /, which the launcher reads" - the launcher reads nothing in an MCP server's folder (it binds it), so
every folder "lay in /". A start never said it; an add no longer does either."""
import importlib.util
import json
import os
from pathlib import Path

import pytest

from live_fakes import ROOT, Host

SPEC = importlib.util.spec_from_file_location("sandbox_workspaces_quiet", ROOT / "sandbox/workspaces.py")
w = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(w)
L = w.module("agent_sandbox")
LOG = L.LOG


@pytest.fixture(autouse=True)
def not_debugging(monkeypatch):
    for name in ("SANDBOX_AI_DEBUG", "SANDBOX_AI_NOTES"):
        monkeypatch.delenv(name, raising=False)
    L._WARNED.clear()


def logged():
    return LOG.path().read_text() if LOG.path().exists() else ""


# --- the rule -----------------------------------------------------------------------------------------------------


def test_a_note_goes_to_the_log_and_is_said_only_in_debug_mode(monkeypatch):
    said = []
    assert LOG.note("the agent can change it; read-only is the safer choice", said.append) is False
    assert said == [] and "the agent can change it" in logged()
    for name in ("SANDBOX_AI_DEBUG", "SANDBOX_AI_NOTES"):
        monkeypatch.setenv(name, "1")
        assert LOG.note("where to look: /sandbox/session/INTRO.md", said.append) is True
        monkeypatch.delenv(name)
    assert said == ["where to look: /sandbox/session/INTRO.md"] * 2


def test_the_launchers_warner_says_a_risk_in_debug_mode_only_and_a_problem_always(capsys, monkeypatch):
    L.warner()("Workspace /home/u is your HOME directory: the agent can change your shell start files")
    L.warner()(L.Problem("the DNS blocklists are NOT enforced in this start (not used): broken"))
    err = capsys.readouterr().err
    assert "your HOME directory" not in err and "NOT enforced" in err
    assert "your HOME directory" in logged()
    monkeypatch.setenv("SANDBOX_AI_DEBUG", "1")
    L.warner()("Workspace /srv is a folder: the agent can change it")
    assert "agent-sandbox: warning: Workspace /srv is a folder" in capsys.readouterr().err


def test_debug_is_a_global_option_before_or_after_the_command():
    import sys
    sys.path.insert(0, str(ROOT / "sandbox"))
    try:
        import main
    finally:
        sys.path.remove(str(ROOT / "sandbox"))
    assert main.debug_option(["--debug", "workspace", "add", "x"]) == (["workspace", "add", "x"], True)
    assert main.debug_option(["workspace", "add", "x", "--debug"]) == (["workspace", "add", "x"], True)
    assert main.debug_option(["workspace", "add", "x"]) == (["workspace", "add", "x"], False)
    # an agent's own arguments, the words run on another host and a Tab press's words stay as they are
    assert main.debug_option(["claude", "--", "--debug"]) == (["claude", "--", "--debug"], False)
    assert main.debug_option(["hosts", "run", "h", "--debug", "x"]) == (["hosts", "run", "h", "--debug", "x"], False)
    assert main.debug_option(["__complete", "a", "--debug"]) == (["__complete", "a", "--debug"], False)
    assert "--debug" in main.help_text()


# --- workspace add: the user's case -------------------------------------------------------------------------------


@pytest.fixture
def run(tmp_path, monkeypatch):
    start, home, run_dir, logs, session = (tmp_path / name for name in ("start", "home", "run", "logs", "session"))
    for directory in (start, home, run_dir, logs, session):
        directory.mkdir()
    record = {"run": "mine", "backend": "podman", "directory": str(run_dir), "log_dir": str(logs),
              "session_dir": str(session), "workspace": str(start),
              "workspace_checks": {"workspaces": [{"host": str(start), "sandbox": "/work", "mode": "rw"}],
                                   "read_only": False, "trees": [str(home)], "held": [], "private": [],
                                   "stores": []}}
    monkeypatch.setattr(L, "load_policy", lambda path=None: {})
    monkeypatch.setattr(L, "check_workspace_scope", lambda path, *a, **k: None)
    monkeypatch.setattr(L, "exposed_before", lambda: [])
    monkeypatch.setattr(w, "watch_file_log", lambda record, path, out=print: False)
    monkeypatch.setattr(w, "copies", lambda found, path, proc=None, group=None: [])
    return record, tmp_path


def fake_found(record):
    return {"pids": [100, 101], "mntns": {"a": 100, "b": 101}, "user": 100, "cgroup": "/x"}


def added(record, path):
    lines = []
    w.add(record, str(path), out=lines.append, runner=lambda op, found, name, *rest, **kw: (0, ""),
          finder=fake_found, remember=lambda trees: None)
    return lines


def test_a_folder_under_an_mcp_servers_root_mount_does_not_lie_in_slash(run, monkeypatch, tmp_path):
    """The user's case: mcp.json has an image server whose /work is `/` - the start recorded it as a "held" folder,
    and the add said '/mnt/ext/.../kids-hoerbuecher lies in / (A folder an MCP image server mounts (mcp.json)), which
    the launcher reads'. The launcher binds that folder, it reads nothing in it: no such line, not in debug mode
    either. One that holds the server's folder is still said (the agent could swap it for a link)."""
    config = tmp_path / "config"
    (config / "sandbox-ai").mkdir(parents=True)
    (config / "sandbox-ai" / "mcp.json").write_text(json.dumps({"axross": {
        "image": "ghcr.io/x/axross@sha256:" + "a" * 64, "mounts": [{"target": "/work", "host": "/", "mode": "ro"}]}}))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(config))
    record, tmp = run
    held = [(str(host), "A folder an MCP image server mounts (mcp.json)") for host in L.image_mount_hosts()]
    assert held == [("/", "A folder an MCP image server mounts (mcp.json)")]
    record["workspace_checks"]["held"] = [list(entry) for entry in held]
    monkeypatch.setenv("SANDBOX_AI_DEBUG", "1")
    said = []
    assert w.judged(record, (tmp / "kids-hoerbuecher").resolve(), warn=said.append) == "rw"
    assert said == []
    folder = tmp / "server-folder"
    record["workspace_checks"]["held"] = [[str(folder / "data"), "A folder an MCP image server mounts (mcp.json)"]]
    w.judged(record, folder.resolve(), warn=said.append)
    assert any("holds" in text and "A folder an MCP image server mounts" in text for text in said), said
    # a folder the launcher does read (--privacy-rules) is still said both ways
    said = []
    record["workspace_checks"]["held"] = [[str(tmp / "rules"), "--privacy-rules"]]
    w.judged(record, (tmp / "rules" / "sub").resolve(), warn=said.append)
    assert any("lies in" in text and "which the launcher reads" in text for text in said), said


def test_an_add_that_worked_says_its_one_result_line_and_its_notes_only_in_debug(run, monkeypatch, capsys):
    """Without debug mode: the one line "added X to RUN at /workspaces/X (rw)" - the risk (HOME of yours holds it),
    the kept-for-the-session remark and the push check are not said, but are in launcher.log; with it, all of it."""
    record, tmp = run
    record["workspace_checks"]["held"] = [[str(tmp / "kids" / "rules.json"), "Your rules (XDG_CONFIG_HOME)"]]
    folder = tmp / "kids"
    folder.mkdir()
    lines = added(record, folder)
    err = capsys.readouterr().err
    assert lines == [f"added {folder} to mine at /workspaces/kids (rw)"], lines
    assert "rules.json" not in err and "safer choice" not in err
    assert "Your rules (XDG_CONFIG_HOME)" in logged()
    w.remove(record, str(folder), out=lambda line: None, runner=lambda *a, **k: (0, ""), finder=fake_found,
             using=lambda found, p: [])
    monkeypatch.setenv("SANDBOX_AI_DEBUG", "1")
    L._WARNED.clear()
    lines = added(record, folder)
    err = capsys.readouterr().err
    assert lines[0] == f"added {folder} to mine at /workspaces/kids (rw)"
    assert "agent-sandbox: warning:" in err and "rules.json" in err and "safer choice" in err


def test_a_problem_of_an_add_is_said_without_debug(run, tmp_path):
    """The push check could not take it: a problem (its commits cannot be pushed from the sandbox) - said always."""
    record, tmp = run
    push_dir = tmp / "proxy"
    push_dir.mkdir()
    record["push_check"] = {"dir": str(push_dir), "rules_dir": None}  # (no push.json: it cannot take it)
    folder = tmp / "lib"
    folder.mkdir()
    lines = added(record, folder)
    assert "push them from the host" in lines[0], lines


def test_the_intro_line_is_a_note(monkeypatch):
    intro = w.module("intro")
    monkeypatch.setattr(intro, "refresh", lambda record: True)
    lines = []
    assert intro.refreshed({}, lines.append) is True and lines == []
    monkeypatch.setenv("SANDBOX_AI_NOTES", "1")
    intro.refreshed({}, lines.append)
    assert lines == ["  the agent's intro lists what the sandbox has now: /sandbox/session/INTRO.md"]


# --- the real entry point ------------------------------------------------------------------------------------------


@pytest.fixture
def host(tmp_path):
    host = Host(tmp_path)
    (host.home / ".config/sandbox-ai").mkdir(parents=True, exist_ok=True)
    (host.home / ".config/sandbox-ai/defaults.json").write_text('{"version": 1}')
    return host


def test_the_entry_point_says_a_risk_you_chose_only_with_debug(host):
    """./sandbox-ai claude --dry-run --workspace HOME: given, quiet; with --debug (before or after the command) the
    warning; launcher.log has it either way. A refusal is said without --debug."""
    quiet = host.run("claude", "--dry-run", "--workspace", str(host.home))
    assert quiet.returncode == 0, quiet.stderr
    assert "your HOME directory" not in quiet.stderr, quiet.stderr
    log = host.home / ".local/state/sandbox-ai/launcher.log"
    assert "your HOME directory" in log.read_text()
    for words in (["--debug", "claude", "--dry-run"], ["claude", "--dry-run", "--debug"]):
        loud = host.run(*words, "--workspace", str(host.home))
        assert loud.returncode == 0, loud.stderr
        assert "agent-sandbox: warning:" in loud.stderr and "your HOME directory" in loud.stderr, loud.stderr
    refused = host.run("claude", "--dry-run", "--mount", f"{host.home}:/etc:ro")
    assert refused.returncode != 0 and "Mount destinations must be under" in refused.stderr, refused.stderr


# --- the front ends ------------------------------------------------------------------------------------------------


def web_module():
    spec = importlib.util.spec_from_file_location("webui_quiet", ROOT / "sandbox" / "webui.py")
    web = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(web)
    return web


def test_the_web_page_asks_for_notes_only_in_its_debug_mode_and_shows_them_only_then(monkeypatch):
    web = web_module()
    asked = []

    def fake_run(host, args, input=None, timeout=120, notes=None):
        asked.append(notes)
        return 0, "added /srv/p to web at /workspaces/p (rw)\n", ""
    monkeypatch.setattr(web.module("hosts"), "run", fake_run)
    api = web.Api()
    web.REQUEST.notes = False
    api.dispatch("POST", "/api/hosts/local/workspaces/web", {"path": "/srv/p", "confirm": True})
    web.REQUEST.notes = True
    api.dispatch("POST", "/api/hosts/local/workspaces/web", {"path": "/srv/p", "confirm": True})
    web.REQUEST.notes = False
    assert asked == [None, True]
    script = (ROOT / "sandbox" / "web" / "app.js").read_text()
    assert 'if (debugMode()) headers["X-Debug"] = "1";' in script
    assert "const notes = debugMode() && r && Array.isArray(r.warnings)" in script
    assert "You decide what a sandbox gets: it is given, and the launcher says what it means" not in script
    handler = (ROOT / "sandbox" / "webui_05_server_handler_cli.py").read_text()
    assert 'REQUEST.notes = (headers.get("X-Debug") or "").strip() == "1"' in handler


def test_hosts_run_asks_this_machines_sandbox_ai_and_another_hosts_for_notes(tmp_path, monkeypatch):
    hosts = w.module("hosts")
    seen = []

    def runner(command, **kwargs):
        seen.append((command, kwargs.get("env")))
        return type("Done", (), {"returncode": 0, "stdout": "", "stderr": ""})()
    hosts.run("local", ["version"], runner=runner, notes=True)
    assert seen[-1][1]["SANDBOX_AI_NOTES"] == "1"
    hosts.run("local", ["version"], runner=runner)
    assert seen[-1][1] is None
    path = tmp_path / "hosts.json"
    path.write_text(json.dumps({"version": 1, "hosts": {"box": {"ssh": "me@box.example"}}}))
    command = hosts.argv("box", ["version"], path=path, notes=True)
    assert "export SANDBOX_AI_NOTES=1;" in command[-1]
    assert "SANDBOX_AI_NOTES" not in hosts.argv("box", ["version"], path=path)[-1]
    monkeypatch.setenv("SANDBOX_AI_DEBUG", "1")  # (--debug here: the host's notes too)
    assert "export SANDBOX_AI_NOTES=1;" in hosts.argv("box", ["version"], path=path)[-1]
