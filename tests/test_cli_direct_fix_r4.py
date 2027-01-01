"""Dead-end audit round 4, the command line (2026-12-25; class-review/r4-cli-web.md Q1-Q14): what a command lacks is
asked about on the terminal it was typed on and done there, then the command goes on - never only a line to copy.
Through the real ./sandbox-ai on a fake host (tests/live_fakes.py), on a pseudo-terminal where a question is asked."""
import importlib.util
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()

import live_fakes as F  # noqa: E402
from test_cli_direct_fix_r2 import without_podman  # noqa: E402
from test_fixes_e2e import CLAUDE, flat, login, on_terminal  # noqa: E402


def load(name, path=None):
    spec = importlib.util.spec_from_file_location(f"{name}_for_r4_cli", ROOT / "sandbox" / (path or f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def host(tmp_path):
    return F.Host(tmp_path / "h")


def podman_by_sudo(host):
    """HOST without Podman, and a sudo that "installs" it (puts the fake back), saying so."""
    saved = host.bin / "podman.there"
    saved.write_bytes((host.bin / "podman").read_bytes())
    saved.chmod(0o755)
    without_podman(host)
    (host.bin / "sudo").write_text(f'#!/bin/sh\necho "sudo ran: $*"\ncp -p "{saved}" "{host.bin}/podman"\n')
    (host.bin / "sudo").chmod(0o755)


# --- Q1, V1: the host's tools are part of the start's question and of its plan ------------------------------------

def test_a_start_without_podman_lists_the_tool_in_its_plan(host):
    login(host)
    podman_by_sudo(host)
    done = host.run("claude", "--fix-plan")
    assert done.returncode == 0, done.stderr[-1500:]
    plan = json.loads(done.stdout)
    tool = [item for item in plan["fixes"] if item["id"] == "tool:podman"]
    assert tool and tool[0]["verdict"] == "manual" and tool[0]["commands"][0][0] == "sudo", plan["fixes"]
    assert plan["fixes"][0]["id"] == "tool:podman"  # (first: nothing else can be made without it)


def test_a_start_without_podman_asks_on_a_terminal_installs_it_and_goes_on(host):
    login(host)
    podman_by_sudo(host)
    host.add_image(CLAUDE)
    status, said = on_terminal(host, "claude", answers=[("type y", "y")], timeout=120)
    text = flat(said)
    assert "sudo ran: " in text and "copy these lines" not in text, said[-2000:]
    assert host.stopped_at() is not None, said[-2000:]  # (the start went on: as far as its pod)


def test_a_start_without_podman_is_never_fixed_by_the_flag_alone(host):
    login(host)
    podman_by_sudo(host)
    done = host.run("claude", "--fix")
    assert done.returncode != 0 and "sudo ran" not in done.stdout + done.stderr
    assert "Required tool missing: podman" in done.stderr and "copy these lines" in done.stderr
    assert "Session failed to start" not in done.stderr  # (said by the start that was typed, before the handoff)


# --- Q2: the parts beside the agent use the same mechanism -----------------------------------------------------

@pytest.mark.parametrize("module", ["browser", "artex", "cairn", "ssh_proxy", "services"])
def test_no_part_refuses_a_missing_tool_without_its_fix(module):
    text = (ROOT / "sandbox" / f"{module}.py").read_text()
    assert 'raise ValueError("Required tool missing' not in text and "tools_missing(" in text


@pytest.mark.parametrize("module, function", [("browser", "image_id"), ("artex", "image_state"),
                                              ("cairn", "image_id"), ("ssh_proxy", "image_facts")])
def test_a_part_without_podman_carries_the_package_fix(module, function):
    import types
    part, fixes = load(module), load("fixes")

    def run(*args, **kwargs):
        raise FileNotFoundError("podman")
    l = types.SimpleNamespace(FIXES=fixes, podman_command=lambda a, *words: ["podman", *words])
    a = types.SimpleNamespace(browser="chromium", browser_container={"kind": "chromium"}, backend="podman")
    with pytest.raises(ValueError, match="Required tool missing: podman") as refusal:
        getattr(part, function)(a, l, run)
    assert [item["id"] for item in refusal.value.fixes] == ["tool:podman"]


def test_a_start_with_a_browser_and_without_podman_offers_the_install(host):
    login(host)
    podman_by_sudo(host)
    done = host.run("claude", "--browser", "chromium", "--fix-plan")
    assert done.returncode == 0, done.stderr[-1500:]
    assert "tool:podman" in [item["id"] for item in json.loads(done.stdout)["fixes"]]
    plain = host.run("claude", "--browser", "chromium")
    assert plain.returncode != 0 and "copy these lines" in plain.stderr and "podman" in plain.stderr, plain.stderr


# --- Q3: --secret-env with a locked store asks for the password where the start was typed ------------------------

PASSWORD = "a-long-password-1"


def piped(host, *args, text=""):
    """`sandbox-ai ARGS` with TEXT on its standard input (a script's pipe)."""
    import subprocess
    return subprocess.run(host.command(*args), cwd=host.workspace, env=host.env, input=text, capture_output=True,
                          text=True, timeout=120)


def locked_store(host, name="FOO"):
    """HOST's secrets in private files with a primary password, the secret NAME kept, and the store locked."""
    host.env["SANDBOX_AI_SECRETS"] = "file"
    done = piped(host, "secrets", "password", "set", "--password-stdin", text=PASSWORD + "\n")
    assert done.returncode == 0, done.stderr
    done = piped(host, "secrets", "set", name, text="v1\n")
    assert done.returncode == 0 and f"{name} kept" in done.stdout, done.stdout + done.stderr
    assert host.run("secrets", "lock").returncode == 0


def test_a_start_with_a_secret_of_a_locked_store_asks_the_password_and_goes_on(host):
    login(host)
    host.add_image(CLAUDE)
    locked_store(host)
    try:
        status, said = on_terminal(host, "claude", "--secret-env", "FOO", timeout=120,
                                   answers=[("Primary password", PASSWORD)])
        assert "Session failed to start: the secrets are locked" not in said, said[-2000:]
        assert host.stopped_at() is not None, said[-2000:]
    finally:
        host.run("secrets", "lock")


def test_a_start_with_a_secret_of_a_locked_store_names_the_unlock_as_a_fix(host):
    login(host)
    host.add_image(CLAUDE)
    locked_store(host)
    plan = json.loads(host.run("claude", "--secret-env", "FOO", "--fix-plan").stdout)
    unlock = [item for item in plan["fixes"] if item["id"] == "secrets:unlock"]
    assert unlock and unlock[0]["commands"] == [["sandbox-ai", "secrets", "unlock"]] and unlock[0]["terminal"]
    done = host.run("claude", "--secret-env", "FOO")
    assert done.returncode != 0 and "Session failed to start" not in done.stderr, done.stderr[-1500:]
    assert "the secrets are locked" in done.stderr and "sandbox-ai secrets unlock" in done.stderr
    assert host.stopped_at() is None
    # declined on a terminal (Enter at the password): the unlock stays offered, nothing is handed over
    status, said = on_terminal(host, "claude", "--secret-env", "FOO", timeout=60,
                               answers=[("Primary password", ""), ("go on?", "n")])
    assert status != 0 and "Session failed to start" not in said and host.stopped_at() is None, said[-1500:]


# --- Q6, Q7: every command for a running sandbox asks to resume a paused or stopped one -------------------------

def test_the_one_resume_question_asks_runs_and_takes_the_flag(monkeypatch, capsys):
    fixes = load("fixes")
    asked, ran = [], []

    def run_command(command, terminal):
        ran.append((command, terminal))
        return 0, []
    assert fixes.resume_offered("web", "paused", "go on with the bridge", terminal=True,
                                read=lambda prompt: asked.append(prompt) or "", run_command=run_command) is True
    assert "web is paused: resume it now and go on with the bridge? [Y/n]" in asked[0]
    assert ran == [(["sandbox-ai", "resume", "web"], False)]
    assert fixes.resume_offered("web", "stopped", terminal=True, read=lambda prompt: asked.append(prompt) or "n",
                                run_command=run_command) is False
    assert "web is stopped: start it again now and go on? [Y/n]" in asked[1] and len(ran) == 1
    assert fixes.resume_offered("web", terminal=False, run_command=run_command) is False and len(ran) == 1
    # --fix (the dispatcher's FIX_ENV): the answer given ahead, without a terminal too; a failed resume is no yes
    monkeypatch.setenv(fixes.FIX_ENV, "1")
    assert fixes.resume_offered("web", terminal=False, run_command=run_command) is True and len(ran) == 2
    assert "web is paused: resume it now (--fix)" in capsys.readouterr().err
    assert fixes.resume_offered("web", terminal=False, run_command=lambda command, terminal: (1, [])) is False


def test_a_paused_start_is_found_awake_after_a_yes(monkeypatch):
    starts = load("starts")
    state = ["paused"]
    monkeypatch.setattr(starts, "find", lambda name, found=None: {
        "name": "web", "id": "web", "state": state[0], "kind": "agent", "directory": "/nonexistent"})
    ran = []

    def run_command(command, terminal):
        ran.append(command)
        state[0] = "running"
        return 0, []
    entry = starts.find_awake("web", "the browser", terminal=True, read=lambda prompt: "y", run_command=run_command)
    assert entry["state"] == "running" and ran == [["sandbox-ai", "resume", "web"]]
    state[0] = "paused"
    assert starts.find_awake("web", terminal=True, read=lambda prompt: "n", run_command=run_command)["state"] == "paused"
    assert starts.find_awake("web", terminal=False, run_command=run_command)["state"] == "paused" and len(ran) == 1
    # a stopped start: only for a command that says so (kits attach), and waited for until it runs
    state[0] = "stopped"
    assert starts.find_awake("web", terminal=True, read=lambda prompt: "y", run_command=run_command)["state"] == "stopped"
    polls = []

    def starting(command, terminal):
        ran.append(command)
        return 0, []

    def sleep(seconds):
        polls.append(seconds)
        state[0] = "running"
    entry = starts.find_awake("web", "the attach", stopped=True, terminal=True, read=lambda prompt: "",
                              run_command=starting, sleep=sleep)
    assert entry["state"] == "running" and polls and ran[-1] == ["sandbox-ai", "resume", "web"]


def test_the_commands_for_a_stopped_start_that_go_on_once_it_runs():
    net = load("net")
    entry = {"name": "web", "state": "stopped", "kind": "agent"}
    for command in ("usage", "rules reload", "rules show", "net show", "limits", "mode", "devices add", "net allow"):
        assert net.resumable(entry, command), command
    for command in ("mode show", "workspace add", "net stop", "net cut", "canaries resume", None):
        assert not net.resumable(entry, command), command
    assert not net.resumable({**entry, "kind": "mcp"}, "usage")
    error = net.not_running.__globals__["NotRunning"]("web is stopped", entry)
    asked, ran = [], []
    record = {"run": "claude-1", "name": "web", "start": "web"}
    found = net.resumed(error, "usage", terminal=True, read=lambda prompt: asked.append(prompt) or "",
                        run_command=lambda command, terminal: ran.append(command) or (0, []),
                        again=lambda: {"claude-1": record}, sleep=lambda seconds: None)
    assert found == record and ran == [["sandbox-ai", "resume", "web"]]
    assert "web is stopped: start it again now and go on with usage? [Y/n]" in asked[0]


def test_agents_add_to_a_stopped_start_names_the_start_that_gives_it():
    agents = load("agents_live")
    error = type("NotLive", (ValueError,), {"reason": "not-running", "state": "stopped"})("stopped")
    text, code, restart = agents.agent_words(error, {"name": "web", "state": "stopped"}, "codex")
    assert code == "not-running" and restart == ["resume", "web", "--with", "codex"] and "sandbox-ai resume web" in text


# The refusals that tell the human to resume a paused sandbox first: each file that says so must find the start
# through the one helper (starts.find_awake, fixes.resume_offered) - or be named here with why it cannot ask.
PAUSED_SAID = ("is paused: resume it first", "is paused: resume it (", "the sandbox is paused: resume it first")
NEVER_ASKS = {
    "agents_live.py": "the words of mcp.live_target's refusal (mcp_04_start_attach.py asks before it refuses)",
}


def test_no_command_tells_to_resume_a_paused_sandbox_without_offering_it():
    missed = []
    for path in sorted((ROOT / "sandbox").glob("*.py")):
        text = path.read_text()
        if not any(said in text for said in PAUSED_SAID) or path.name in NEVER_ASKS or path.name == "fixes.py":
            continue
        if "find_awake(" not in text and "resume_offered(" not in text:
            missed.append(path.name)
    assert missed == [], f"these say 'resume it first' and never offer it (starts.find_awake): {missed}"
    for name in NEVER_ASKS:
        assert any(said in (ROOT / "sandbox" / name).read_text() for said in PAUSED_SAID), f"{name}: no longer says it"


def test_the_helper_is_what_every_site_calls():
    """One helper, not copies: the question's words are in fixes.py alone."""
    for path in sorted((ROOT / "sandbox").glob("*.py")):
        if path.name != "fixes.py":
            assert "resume it now and" not in path.read_text(), path.name


# --- Q11: --fix is the answer given ahead -------------------------------------------------------------------------

def test_the_dispatcher_takes_the_flag_off_and_keeps_the_answer():
    main = load("main")
    environ = {}
    assert main.fix_answer("mode", ["web", "high", "--fix"], environ) == ["web", "high"] and environ == {
        "SANDBOX_AI_FIX": "1"}
    environ = {}
    assert main.fix_answer("net", ["show", "web", "--fix", "--", "--fix"], environ) == ["show", "web", "--", "--fix"]
    assert environ == {"SANDBOX_AI_FIX": "1"}
    for command, rest in (("claude", ["--fix"]), ("doctor", ["--fix"]), ("hosts", ["test", "a", "--fix"]),
                          ("session", ["copy", "a", "b", "--fix"]), ("mode", ["web", "--", "--fix"]),
                          ("team", ["start", "t", "--fix"])):
        environ = {}
        assert main.fix_answer(command, list(rest), environ) == rest and environ == {}, command
    environ = {}  # (round 5, T3: resume takes it too - the flag every refusal names)
    assert main.fix_answer("resume", ["web", "--fix"], environ) == ["web"] and environ == {"SANDBOX_AI_FIX": "1"}
    assert load("fixes").FIX_ENV == "SANDBOX_AI_FIX"
    # (never a command that has a --fix of its own)
    for command in main.FIX_ANSWERS:
        assert command in main.PYTHON_COMMANDS, command


@pytest.mark.parametrize("words", [("mode", "nope", "high", "--fix"), ("limits", "nope", "--memory", "2g", "--fix"),
                                   ("attach", "nope", "--fix"), ("net", "show", "nope", "--fix"),
                                   ("usage", "nope", "--fix"), ("mcp", "start", "nope", "--fix")])
def test_the_flag_is_taken_where_the_question_exists(host, words):
    done = host.run(*words)
    assert "unrecognized arguments" not in done.stderr and "--fix" not in done.stderr, done.stderr[-800:]
    assert done.returncode != 0 and "nope" in done.stderr


# --- Q5: the connection's fix wherever a host is reached -----------------------------------------------------------

def hosts_cli(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.delenv("SANDBOX_AI_FIX", raising=False)
    h = load("hosts")
    h.save({"box": h.check("box", {"ssh": "user@ct1", "port": 22})})
    return h


def unreachable_host(h, monkeypatch, problem, status):
    """H's host box does not answer for PROBLEM until its fix ran: (state, the commands run there, the fixes run)."""
    state, runs, fixed = {"fixed": False}, [], []

    def run(name, args, **kwargs):
        runs.append(list(args))
        return (0, "[]", "") if state["fixed"] else (status, "", "sandbox-ai: not found" if status == 127 else "")
    monkeypatch.setattr(h, "run", run)
    monkeypatch.setattr(h, "test", lambda name, **k: {
        "name": name, "ssh": state["fixed"], "version": "sandbox-ai 1", "doctor": [], "fixed": [], "warnings": [],
        "error": None if state["fixed"] else "it failed", "problem": None if state["fixed"] else problem})

    def resolve(message, fixes, **kwargs):
        fixed.append((fixes[0]["commands"][0], kwargs.get("fix_all")))
        state["fixed"] = True
        return [fixes[0]["id"]]
    monkeypatch.setattr(h.FIXES(), "resolve", resolve)
    return state, runs, fixed


@pytest.mark.parametrize("problem, status, word", [("host-key-changed", 255, "trust-key"), ("key-refused", 255, "key"),
                                                   ("not-installed", 127, "install")])
def test_a_command_that_reaches_a_host_fixes_the_connection_and_runs_again(tmp_path, monkeypatch, capsys, problem,
                                                                           status, word):
    h = hosts_cli(monkeypatch, tmp_path)
    state, runs, fixed = unreachable_host(h, monkeypatch, problem, status)
    monkeypatch.setattr(h.FIXES(), "on_terminal", lambda: True)
    assert h.run_reached("box", ["presets", "list", "--json"], timeout=5) == (0, "[]", "")
    assert fixed == [(["sandbox-ai", "hosts", word, "box"], False)] and len(runs) == 2, "fixed once, run again"


def test_without_a_terminal_nothing_is_asked_and_the_flag_fixes(tmp_path, monkeypatch, capsys):
    h = hosts_cli(monkeypatch, tmp_path)
    state, runs, fixed = unreachable_host(h, monkeypatch, "not-installed", 127)
    monkeypatch.setattr(h.FIXES(), "on_terminal", lambda: False)
    assert h.run_reached("box", ["list"])[0] == 127 and fixed == [] and len(runs) == 1
    assert h.run_reached(h.LOCAL, ["list"])[0] == 127 and fixed == []  # (this machine: no connection to fix)
    monkeypatch.setenv("SANDBOX_AI_FIX", "1")  # (the command's --fix)
    assert h.run_reached("box", ["list"])[0] == 0
    assert fixed == [(["sandbox-ai", "hosts", "install", "box"], True)]
    # the command's own exit status of a host that answers is never "fixed"
    runs.clear()
    monkeypatch.setattr(h, "run", lambda name, args, **k: runs.append(args) or (127, "", "nope: not found"))
    assert h.run_reached("box", ["list"])[0] == 127 and len(runs) == 1 and len(fixed) == 1


def test_hosts_run_with_the_flag_fixes_the_connection_without_a_terminal(tmp_path, monkeypatch, capsys):
    from types import SimpleNamespace
    h = hosts_cli(monkeypatch, tmp_path)
    state, _runs, fixed = unreachable_host(h, monkeypatch, "not-installed", 127)
    ran = []

    def run(command, **kwargs):
        ran.append(command)
        return SimpleNamespace(returncode=0 if state["fixed"] else 127, stdout="", stderr="")
    monkeypatch.setattr(h.subprocess, "run", run)
    monkeypatch.setattr(h, "secrets_brought", lambda *a, **k: False)
    monkeypatch.setattr(h.FIXES(), "on_terminal", lambda: False)
    assert h.cli(["run", "box", "--fix", "--", "list"], out=lambda line: None) == 0
    assert fixed == [(["sandbox-ai", "hosts", "install", "box"], True)] and len(ran) == 2
    assert all("--fix" not in command for command in ran), "the flag is this machine's, never sent to the host"
    assert h.fix_option(["--fix", "--", "claude", "--fix"]) == (True, ["--", "claude", "--fix"])
    assert h.fix_option(["--", "claude", "--fix"]) == (False, ["--", "claude", "--fix"])
    assert h.fix_option(["list", "--fix"]) == (False, ["list", "--fix"])


def test_hosts_update_offers_the_connections_fix_and_updates(tmp_path, monkeypatch, capsys):
    h = hosts_cli(monkeypatch, tmp_path)
    state, _runs, fixed = unreachable_host(h, monkeypatch, "key-refused", 255)
    updates = []

    def update(name, *args, **kwargs):
        updates.append(name)
        if not state["fixed"]:
            return {"name": name, "before": None, "after": None, "changed": False, "error": "box refused the SSH key",
                    "notes": [], "fixed": []}
        return {"name": name, "before": "0.2.86", "after": "0.2.87", "changed": True, "error": None, "notes": [],
                "fixed": []}
    monkeypatch.setattr(h, "update", update)
    monkeypatch.setattr(h, "shared_to_new_host", lambda *a, **k: None)
    monkeypatch.setattr(h.FIXES(), "on_terminal", lambda: True)
    said = []
    assert h.cli(["update", "box"], out=said.append) == 0, said
    assert updates == ["box", "box"] and fixed[0][0] == ["sandbox-ai", "hosts", "key", "box"]
    assert any("0.2.86 -> 0.2.87" in line for line in said), said


def test_a_host_without_sandbox_ai_is_not_said_as_unreached():
    parts, hosts = load("transfer_parts"), load("hosts")
    what, hint = parts.unreached(hosts, "box", 127, "sh: 1: exec: sandbox-ai: not found")
    assert what == "sandbox-ai is not installed on box (exit status 127)" and "sandbox-ai hosts install box" in hint
    what, hint = parts.unreached(hosts, "box", 255, "ssh: connect to host: Connection refused")
    assert "was not reached over SSH (exit status 255)" in what and "sandbox-ai hosts test box" in hint
    assert parts.unreached(hosts, "box", 124, "", "did not answer the check within 180 s")[0] == \
        "box did not answer the check within 180 s"


# The commands that talk to one named host go through hosts.run_reached; a plain hosts.run outside hosts*.py is a
# listing over many hosts, a background service or a relay - named here with why.
PLAIN_RUN = {
    "bridge_remote.py": "a delegated bridge command: its caller is another sandbox-ai, never a terminal's human",
    "llm_tunnel.py": "the tunnel's own polling of a host's list",
    "llm_share.py": "a shared server's service asks the hosts in the background",
    "presets.py": "the listing over all hosts (all_hosts); one named host goes through run_reached",
    "secret_store.py": "the retries of a send after its first, reached, try",
    "update_all.py": "`update --all-hosts` asks every host of the list, one after the other",
}
PLAIN = ("hosts.run(", "hosts().run(", "hosts_module().run(", 'module("hosts").run(', "hosts().run\n", ".hosts.run(")


def test_no_command_reaches_a_host_without_the_connections_fix():
    missed = []
    for path in sorted((ROOT / "sandbox").glob("*.py")):
        if path.name.startswith("hosts") or path.name.startswith("webui") or path.name in PLAIN_RUN:
            continue
        text = path.read_text()
        if any(word in text for word in PLAIN) or "or hosts().run\n" in text or "or hosts.run\n" in text:
            missed.append(path.name)
    assert missed == [], f"these reach a host with hosts.run, without the connection's fix (run_reached): {missed}"
    # run_updated (r8 C8-4: an older sandbox-ai there gets its update offered too) is run_reached and more: it runs
    # every try through run_reached, so a command that uses it has the connection's fix as well
    helpers = (ROOT / "sandbox" / "hosts_02_install_cli.py").read_text()
    updated = helpers.split("\ndef run_updated(", 1)[1].split("\ndef ", 1)[0]
    assert updated.count("run_reached(name, args, **kwargs)") == 2 and " run(name" not in updated
    # (`login --status --host` moved to login_overview.py with the table of every login, 0.2.91: one_host and the
    # --all-hosts fixes run through run_reached)
    for name in ("sessions_03_stop_delete_list_transfer_cli.py", "session_state.py", "presets.py", "mcp_copy.py",
                 "login_overview.py", "secret_store.py"):
        text = (ROOT / "sandbox" / name).read_text()
        assert "run_reached" in text or "run_updated(" in text, name


# --- Q4: mcp start and mcp check build the image the server runs in ----------------------------------------------

CODEX = "localhost/codex-sandbox:latest"


def test_mcp_start_names_the_build_as_a_fix_and_the_flag_does_it(host):
    plain = host.run("mcp", "start", "demo")
    assert plain.returncode != 0 and host.builds() == [], plain.stderr[-1500:]
    assert "which is not built here" in plain.stderr and "sandbox-ai build codex" in plain.stderr
    assert "with --fix" in plain.stderr and "Traceback" not in plain.stderr
    fixed = host.run("mcp", "start", "demo", "--fix")
    assert "unrecognized arguments" not in fixed.stderr and CODEX in host.images(), fixed.stderr[-1500:]
    assert "which is not built here" not in fixed.stderr.split("fix 1/1 done")[-1], fixed.stderr[-1500:]


def test_mcp_start_asks_on_a_terminal_builds_and_goes_on(host):
    status, said = on_terminal(host, "mcp", "start", "demo", answers=[("go on?", "")], timeout=120)
    text = flat(said)
    assert "the image of codex" in text and "build it" in text and "fix 1/1 done" in text, said[-2000:]
    assert CODEX in host.images()
    declined = F.Host(host.directory / "other")
    status, said = on_terminal(declined, "mcp", "start", "demo", answers=[("go on?", "n")], timeout=60)
    assert status != 0 and declined.builds() == [] and "sandbox-ai build codex" in said


def test_mcp_check_offers_what_a_failed_server_lacks_and_checks_again(monkeypatch):
    mcp = load("mcp")
    fixes = mcp.launcher().FIXES
    item = fixes.plan_json([fixes.fix("image", "codex", "the image of codex is not built on this host", "build it",
                                      [["sandbox-ai", "build", "codex"]])], "medium", "all")["fixes"][0]
    rows = [{"server": "demo", "result": "failed", "reason": "not built", "fix": "sandbox-ai build codex",
             "fixes": [item]}, {"server": "other", "result": "ok", "tools": 1, "seconds": 1.0}]
    offered, checked = [], []

    def offer(error, **kwargs):
        offered.append(([fix["id"] for fix in error.fixes], kwargs.get("yes")))
        return ["image:codex"]

    def again(names):
        checked.append(names)
        return [{"server": "demo", "result": "ok", "tools": 2, "seconds": 1.0}]
    monkeypatch.setattr(fixes, "on_terminal", lambda: True)
    monkeypatch.delenv("SANDBOX_AI_FIX", raising=False)
    done = mcp.rows_fixed(rows, again, offer)
    assert [row["result"] for row in done] == ["ok", "ok"] and checked == [["demo"]]
    assert offered == [(["image:codex"], False)]
    # nobody to ask: the rows as they are; --fix: without asking; declined: as they are
    monkeypatch.setattr(fixes, "on_terminal", lambda: False)
    assert mcp.rows_fixed(rows, again, offer) == rows and len(checked) == 1
    monkeypatch.setenv("SANDBOX_AI_FIX", "1")
    assert mcp.rows_fixed(rows, again, offer)[0]["result"] == "ok" and offered[-1] == (["image:codex"], True)

    def declined(error, **kwargs):
        raise ValueError("declined")
    assert mcp.rows_fixed(rows, again, declined) == rows
    assert mcp.rows_fixed(rows[1:], again, offer) == rows[1:]


def test_mcp_check_carries_the_build_as_a_structured_fix(host):
    done = host.run("mcp", "check", "demo", "--json", timeout=200)
    rows = json.loads(done.stdout)
    assert rows[0]["result"] == "failed" and "which is not built here" in rows[0]["reason"], rows
    assert [item["id"] for item in rows[0]["fixes"]] == ["image:codex"], rows[0]
    assert rows[0]["fixes"][0]["commands"] == [["sandbox-ai", "build", "codex"]] and host.builds() == []


# --- Q9: a folder kept for a stopped start that overlaps its workspace --------------------------------------------

def stopped_session(host, name="web", extra=()):
    """A stopped kept session NAME of HOST (its HOME kept), its workspace the host's; EXTRA: further saved options."""
    directory = host.home / ".local/state/sandbox-ai/sessions" / name
    (directory / "home").mkdir(parents=True)
    (directory / "home").chmod(0o700)  # (as sessions make it: the launcher refuses a HOME of another mode, r1 F8)
    workspace = str(host.workspace.resolve())
    (directory / "session.json").write_text(json.dumps({
        "agent": "claude", "options": ["--workspace", workspace, *extra], "agent_args": [], "backend": "podman",
        "workspace": workspace, "cwd": workspace, "created": "2026-12-01T00:00:00Z", "keep": True, "ready": True,
        "name": name, "project": "ws", "run": "claude-0badc0de", "pod": "agent-claude-0badc0de"}))
    return directory


def saved_options(directory):
    return json.loads((directory / "session.json").read_text())["options"]


def test_workspace_add_to_a_stopped_start_refuses_a_folder_that_overlaps(host):
    directory = stopped_session(host)
    listed = host.run("list", "--all")
    assert "web" in listed.stdout, listed.stdout + listed.stderr
    inside = host.workspace / "sub"
    inside.mkdir()
    for folder in (host.workspace.parent, inside):
        done = host.run("workspace", "add", "web", str(folder))
        assert done.returncode != 0 and "overlaps" in done.stderr and "Traceback" not in done.stderr, done.stderr
    assert saved_options(directory) == ["--workspace", str(host.workspace.resolve())]
    beside = host.directory / "beside"
    beside.mkdir()
    done = host.run("workspace", "add", "web", str(beside))
    assert done.returncode == 0 and "kept for its next start" in done.stdout, done.stderr
    assert saved_options(directory)[-2:] == ["--workspace", str(beside.resolve())]


def test_a_resume_with_an_overlapping_kept_folder_offers_to_start_without_it(host):
    login(host)
    host.add_image(CLAUDE)
    parent = str(host.workspace.parent.resolve())
    directory = stopped_session(host, extra=["--workspace", parent])
    plan = host.run("resume", "web", "--fix-plan")
    assert plan.returncode == 0, plan.stderr[-1500:]
    fixes = json.loads(plan.stdout)["fixes"]
    assert [item["id"] for item in fixes] == [f"workspace:{parent}"], fixes
    assert fixes[0]["commands"] == [["sandbox-ai", "workspace", "remove", "web", parent]]
    assert fixes[0]["verdict"] == "offered" and "overlaps" in fixes[0]["missing"]
    assert saved_options(directory)[-2:] == ["--workspace", parent]  # (a plan changes nothing)
    status, said = on_terminal(host, "resume", "web", answers=[("go on?", "")], timeout=120)
    text = flat(said)
    assert "start without that folder" in text and "fix 1/1 done" in text, said[-2500:]
    assert saved_options(directory) == ["--workspace", str(host.workspace.resolve())]
    assert "Workspaces must not overlap" not in text.split("fix 1/1 done")[1], said[-2500:]
    assert host.stopped_at() is not None, said[-2500:]  # (the resume went on: as far as its pod)


def test_two_workspaces_it_was_started_with_get_no_such_fix():
    sessions = load("sessions")
    data = {"name": "web", "options": ["--workspace", "/a,/a/b"]}
    assert sessions.overlap_fix("web", data, ["agent-sandbox: Workspaces must not overlap: /a and /a/b"]) is None
    assert sessions.overlap_fix("web", {**data, "options": ["--workspace", "/a", "--workspace", "/a/b"]},
                                ["agent-sandbox: something else"]) is None
    item = sessions.overlap_fix("web", {**data, "options": ["--workspace", "/a", "--workspace", "/a/b"]},
                                ["agent-sandbox: Workspaces must not overlap: /a and /a/b"])
    assert item["commands"] == [["sandbox-ai", "workspace", "remove", "web", "/a/b"]] and item["id"] == "workspace:/a/b"


# --- Q10: a project file that is not trusted is shown and trusted where the command met it -----------------------

def test_the_trust_offer_runs_the_wizards_own_question_on_a_terminal_only(monkeypatch, capsys):
    fixes = load("fixes")
    ran = []
    assert fixes.trust_offered("/p/.sandbox-ai.json", terminal=True,
                               run_command=lambda command, terminal: ran.append((command, terminal)) or (0, [])) is True
    assert ran == [(["sandbox-ai", "wizard", "trust", "/p/.sandbox-ai.json"], True)]
    assert "is not what you trusted" in capsys.readouterr().err
    assert fixes.trust_offered("/p/x", terminal=True, run_command=lambda command, terminal: (1, [])) is False
    monkeypatch.setenv(fixes.FIX_ENV, "1")  # (never by --fix: trusting is the human's)
    assert fixes.trust_offered("/p/x", terminal=False, run_command=lambda command, terminal: ran.append(1)) is False
    assert len(ran) == 1


def project_file(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    workspace = tmp_path / "ws"
    workspace.mkdir()
    (workspace / ".sandbox-ai.json").write_text(json.dumps({"agent": "claude", "options": []}))
    return workspace


def test_keep_shows_and_trusts_the_project_file_then_keeps(tmp_path, monkeypatch):
    workspace = project_file(tmp_path, monkeypatch)
    net = load("net")
    l, fixes = net.launcher(), net.fixes_module()
    record = {"run": "claude-1", "workspace": str(workspace), "agent": "claude"}
    monkeypatch.setattr(fixes, "on_terminal", lambda: False)
    with pytest.raises(ValueError, match="is not what you trusted .*sandbox-ai wizard trust .*nothing was kept"):
        net.keep_in_project(record, ["--allow-host", "example.org"])
    shown = []

    def trust(command, terminal):  # (what `sandbox-ai wizard trust PATH` does after its own yes)
        shown.append(command)
        l.trust_config(command[3])
        return 0, []
    monkeypatch.setattr(fixes, "on_terminal", lambda: True)
    monkeypatch.setattr(fixes, "run_one", trust)
    path, added = net.keep_in_project(record, ["--allow-host", "example.org"])
    assert shown == [["sandbox-ai", "wizard", "trust", str(path)]] and added
    assert json.loads((workspace / ".sandbox-ai.json").read_text())["options"] == ["--allow-host", "example.org"]
    # not trusted after all (a no to the wizard's question): refused as before, asked once
    (workspace / ".sandbox-ai.json").write_text(json.dumps({"agent": "claude", "options": ["--gpu"]}))
    monkeypatch.setattr(fixes, "run_one", lambda command, terminal: shown.append(command) or (1, []))
    with pytest.raises(ValueError, match="nothing was kept"):
        net.keep_in_project(record, ["--allow-host", "example.net"])
    assert len(shown) == 2


def test_rules_reload_shows_and_trusts_a_changed_project_file(tmp_path, monkeypatch):
    workspace = project_file(tmp_path, monkeypatch)
    rules = load("rules_cmd")
    l = rules.launcher()
    path = workspace / ".sandbox-ai.json"
    monkeypatch.setattr(l.FIXES, "on_terminal", lambda: False)
    with pytest.raises(ValueError, match="changed since it was trusted"):
        rules.trusted_document(path)
    monkeypatch.setattr(l.FIXES, "on_terminal", lambda: True)
    monkeypatch.setattr(l.FIXES, "run_one", lambda command, terminal: l.trust_config(command[3]) or (0, []))
    assert rules.trusted_document(path)["agent"] == "claude"


# ---------------------------------------------------------------- Q12: a refusal for a program carries its fix

def json_line(text):
    return json.loads([line for line in text.splitlines() if line.startswith("{")][-1])


def test_usage_json_of_a_stopped_start_names_the_start_that_gives_it(host):
    stopped_session(host)
    result = host.run("usage", "web", "--json", timeout=120)
    said = json_line(result.stdout)
    assert result.returncode == 1 and said["ok"] is False and said["error"], flat(result)
    assert said["code"] and (said["restart"] or said["resume"]), said


def test_images_json_without_podman_carries_the_tools_fix(host):
    without_podman(host)
    result = host.run("images", "--json", timeout=120)
    said = json_line(result.stdout)
    assert result.returncode == 1 and said["ok"] is False and said["code"] == "fixes", flat(result)
    assert [item["id"] for item in said["fixes"]] == ["tool:podman"], said


# ---------------------------------------------------------------- Q13: what a refusal says fits where it is read

def test_a_declined_question_is_not_told_to_use_a_terminal():
    fixes = load("fixes")
    plan = [fixes.tool_fix(["podman"])]
    with pytest.raises(ValueError) as declined:
        fixes.resolve("Required tool missing: podman", plan, terminal=True, read=lambda prompt: "n")
    assert "on a terminal sandbox-ai asks" not in str(declined.value), str(declined.value)
    assert "Or start again on a terminal" not in str(declined.value), str(declined.value)
    with pytest.raises(ValueError) as nobody:  # (no terminal: it is said as before)
        fixes.resolve("Required tool missing: podman", plan, terminal=False)
    assert "on a terminal" in str(nobody.value), str(nobody.value)


def test_the_doctors_lines_after_its_question_do_not_name_a_terminal():
    doctor, fixes = load("doctor"), load("fixes")
    plan = [fixes.fix("host", "tun", "the tun module", "run it as root", [["sudo", "modprobe", "tun"]],
                      needed=False, manual=fixes.ROOT_WHY)]
    assert "on a terminal" in "\n".join(doctor.fix_lines(plan)).lower()
    asked = "\n".join(doctor.fix_lines(plan, asked=True))
    assert "on a terminal" not in asked.lower() and "asks again when it runs again" in asked, asked


def test_a_command_another_host_names_is_written_as_this_machine_types_it():
    parts = load("transfer_parts")
    assert parts.for_here("fix it with: sandbox-ai doctor --fix", "box") == \
        "fix it with: sandbox-ai hosts run box -- doctor --fix"
    assert parts.for_here("fix it with: sandbox-ai doctor --fix", "") == "fix it with: sandbox-ai doctor --fix"
    assert parts.for_here("sandbox-ai hosts run box -- doctor", "box") == "sandbox-ai hosts run box -- doctor"


def test_a_mistyped_mullvad_number_is_asked_again(monkeypatch, capsys):
    vpn = load("vpn")
    typed = iter(["1234", "1234 5678 1234 5678"])
    assert vpn.read_account(prompt=lambda text: next(typed)) == "1234567812345678"
    assert "16 digits; type it again" in capsys.readouterr().err
    again = iter(["12", ""])
    with pytest.raises(ValueError, match="16 digits"):  # (Enter: cancelled, the refusal as before)
        vpn.read_account(prompt=lambda text: next(again))


def test_hosts_test_of_a_host_without_sandbox_ai_does_not_say_ssh_failed():
    text = (ROOT / "sandbox" / "hosts_02_install_cli.py").read_text()
    assert 'f"{name}: sandbox-ai is not installed there" if result.get("problem") == "not-installed"' in text


# ---------------------------------------------------------------- Q14: the doctor's Updates check of a checkout

def test_the_doctors_update_check_of_a_checkout_carries_the_update_as_its_fix():
    doctor, updates = load("doctor"), load("updates")
    way = updates.manual_way({"kind": "checkout", "tree": "/src/sandbox-ai"})
    status, title, detail, hint = doctor.check_updates({
        "mode": "notify", "chosen": True, "timer": {"installed": False, "active": None, "kind": None},
        "last_check": None, "result": {"newer": True, "installed": "1.0.0", "available": "1.0.1"},
        "self_updating": False, "manual": way})
    assert status == "warn" and "sandbox-ai update" in hint, hint
    fix = doctor.fix_of(status, title, detail, hint)
    assert fix and fix["commands"] == [["sandbox-ai", "update"]] and fix["terminal"] and not fix["needed"], fix


# ---- a sandbox a canary paused: resuming it is the human's answer alone ------------------------------------------------
def test_a_sandbox_a_canary_paused_is_never_resumed_by_the_flag_alone(tmp_path, monkeypatch):
    """A planted credential was read or sent and the ruleset paused the sandbox: a later command's --fix must not
    thaw it unasked (it would undo the pause for whoever scripted the command); on a terminal the question says a
    canary paused it, and a yes resumes."""
    starts, fixes = load("starts"), load("fixes")
    (tmp_path / "paused").write_text("canary\n")
    monkeypatch.setattr(starts, "find", lambda name, found=None: {
        "name": "web", "id": "web", "state": "paused", "kind": "agent", "directory": str(tmp_path)})
    ran, asked = [], []

    def run_command(command, terminal):
        ran.append(command)
        return 0, []
    monkeypatch.setenv(fixes.FIX_ENV, "1")
    # (the canary's refusal is the command's - code canary-paused, `canaries resume web` -, never "resume it first",
    # which named a resume that refuses again: weekly review 2026-12-27, R2-B)
    with pytest.raises(ValueError) as refused:
        starts.find_awake("web", terminal=False, run_command=run_command)
    assert refused.value.code == "canary-paused" and "canaries resume web" in str(refused.value) and ran == []

    def read(prompt):
        asked.append(prompt)
        return "n"
    with pytest.raises(ValueError) as refused:
        starts.find_awake("web", terminal=True, read=read, run_command=run_command)
    assert refused.value.code == "canary-paused" and "as you answered" in str(refused.value)
    assert ran == [] and len(asked) == 1 and "canary" in asked[0]
    starts.find_awake("web", terminal=True, read=lambda prompt: "y", run_command=run_command)
    assert ran == [["sandbox-ai", "canaries", "resume", "web"]]  # (the explicit answer's command)
    # a pause of the human's own (an empty marker) is still resumed by the flag
    (tmp_path / "paused").write_text("")
    starts.find_awake("web", terminal=False, run_command=run_command)
    assert len(ran) == 2


def test_a_canarys_pause_says_so_in_the_marker():
    text = (ROOT / "sandbox" / "canary.py").read_text()
    assert 'marker.write_text(f"canary\\n' in text


def test_every_resume_question_knows_whose_pause_it_is():
    """Each site that asks to resume hands over the start's directory, so a canary's pause is recognised there."""
    missed = []
    for path in sorted((ROOT / "sandbox").glob("*.py")):
        text = path.read_text()
        for name in ("resume_offered(", "resume_asked("):
            at = text.find(name)
            while at != -1:
                line = text[text.rfind("\n", 0, at) + 1:at]
                end, depth = at + len(name), 1
                while depth and end < len(text):
                    depth += {"(": 1, ")": -1}.get(text[end], 0)
                    end += 1
                call = text[at:end]
                if not line.lstrip().startswith("def ") and "directory=" not in call and '"stopped"' not in call:
                    missed.append(f"{path.name}: {call[:70]}")
                at = text.find(name, end)
    assert missed == []


def test_attach_does_not_thaw_a_canarys_pause_by_the_flag(tmp_path, monkeypatch):
    fixes = load("fixes")
    (tmp_path / "paused").write_text("canary\n")
    monkeypatch.setenv(fixes.FIX_ENV, "1")
    with pytest.raises(ValueError) as refused:
        fixes.resume_asked("Session web is paused", "attach", terminal=False, directory=tmp_path, name="web")
    assert refused.value.code == "canary-paused" and "sandbox-ai canaries resume web" in str(refused.value)
    asked = []
    assert fixes.resume_asked("Session web is paused", "attach", terminal=True, directory=tmp_path,
                              read=lambda prompt: asked.append(prompt) or "y") is True
    assert "canary" in asked[0]
