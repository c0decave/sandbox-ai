"""Live audit round 3, the command line (2026-12-25; class-review/r3-cli-web.md C1-C15, r3-remote.md): no command ends
in a Python traceback for a missing terminal, a fixable problem is asked about once and fixed on the spot - on the
host where it is -, and what a host says is never printed as if it were for this machine. Through the real
./sandbox-ai where a fake host carries it (tests/live_fakes.py), else through the command's own main."""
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
from test_fixes_e2e import flat, on_terminal  # noqa: E402


def load(name, path=None):
    spec = importlib.util.spec_from_file_location(f"{name}_for_r3_cli", ROOT / "sandbox" / (path or f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def host(tmp_path):
    return F.Host(tmp_path / "h")


def piped(host, *args, text=""):
    """`sandbox-ai ARGS` with TEXT on its standard input (a script's pipe)."""
    import subprocess
    return subprocess.run(host.command(*args), cwd=host.workspace, env=host.env, input=text, capture_output=True,
                          text=True, timeout=120)


# --- C1: no traceback without a terminal -------------------------------------------------------------------------

@pytest.mark.parametrize("words", [("web", "user", "add", "alice"), ("web", "user", "add", "alice", "--no-totp")])
def test_web_user_add_without_a_terminal_names_stdin_instead_of_a_traceback(host, words):
    done = host.run(*words)
    assert done.returncode == 2 and "Traceback" not in done.stderr and "GetPassWarning" not in done.stderr, done.stderr
    assert "--stdin" in done.stderr and "no terminal" in done.stderr
    assert host.run("web", "user", "list").stdout == ""


def test_web_user_add_with_stdin_still_works_and_a_short_input_is_said(host):
    done = piped(host, "web", "user", "add", "alice", "--no-totp", "--stdin", text="a-long-password-1\na-long-password-1\n")
    assert done.returncode == 0 and "added alice" in done.stdout, done.stderr
    done = piped(host, "web", "user", "add", "bob", "--stdin", text="a-long-password-1\n")
    assert done.returncode == 2 and "standard input ended" in done.stderr and "Traceback" not in done.stderr


def test_no_command_ends_in_a_traceback_for_an_input_that_ended(capsys):
    """The guard of every command (main.full_said): a question nobody can answer - input() or getpass at the end of
    standard input - is one line and exit status 2."""
    main = load("main")

    def asks():
        raise EOFError("EOF when reading a line")
    assert main.full_said("canaries", asks) == 2
    said = capsys.readouterr().err
    assert said.startswith("sandbox-ai canaries: ") and "no terminal" in said and "Traceback" not in said
    assert "sandbox-ai canaries --help" in said


# --- C7: the web command asks and does on a terminal ------------------------------------------------------------

def test_web_user_add_asks_the_code_again_instead_of_ending(host):
    web = load("webui")
    typed = iter(["000000", "111111", "222222"])
    said = []
    tried = []

    def check(secret, code, last):
        tried.append(code)
        return 7 if code == "222222" else None
    record = web.enrol("alice", False, said.append, read_password=lambda prompt: "a-long-password-1",
                       read=lambda prompt: next(typed), check=check, terminal=True)
    assert tried == ["000000", "111111", "222222"] and record["totp_counter"] == 7
    assert sum("does not match" in line for line in said) == 2
    typed = iter(["0", "1", "2", "3"])
    with pytest.raises(ValueError, match="nothing was saved"):
        web.enrol("alice", False, said.append, read_password=lambda prompt: "a-long-password-1",
                  read=lambda prompt: next(typed), check=lambda *a: None, terminal=True)


def typed_on_a_terminal(host, args, respond, timeout=60):
    """`sandbox-ai ARGS` on a pseudo-terminal; RESPOND(what it said so far) -> a line to type now, or None."""
    import os
    import pty
    import select
    import subprocess
    import time
    controller, terminal = pty.openpty()
    process = subprocess.Popen(host.command(*args), cwd=host.workspace, env=host.env, stdin=terminal, stdout=terminal,
                               stderr=terminal, close_fds=True)
    os.close(terminal)
    said, deadline = b"", time.monotonic() + timeout
    while time.monotonic() < deadline:
        if select.select([controller], [], [], 0.2)[0]:
            try:
                more = os.read(controller, 65536)
            except OSError:
                break
            if not more:
                break
            said += more
            line = respond(said.decode(errors="replace"))
            if line is not None:
                os.write(controller, line.encode() + b"\n")
        elif process.poll() is not None:
            break
    if process.poll() is None:
        process.kill()
    process.wait()
    os.close(controller)
    return process.returncode, said.decode(errors="replace").replace("\r\n", "\n")


def test_web_serve_without_a_login_makes_one_when_asked_and_goes_on(host):
    import re
    import time
    web = load("webui")
    steps = ["add one now", "Name", "Password (", "Again", "Code from the app", "instead? [Y/n]"]

    def respond(said):
        if not steps or steps[0] not in said[respond.seen:]:
            return None
        respond.seen = said.index(steps[0], respond.seen) + len(steps[0])
        step = steps.pop(0)
        if step == "Code from the app":
            secret = re.search(r"or the secret ([A-Z2-7]+)", said)[1]
            return web.totp(secret, int(time.time() // web.TOTP_PERIOD))
        return {"add one now": "y", "Name": "alice", "instead? [Y/n]": "n"}.get(step, "a-long-password-1")
    respond.seen = 0
    status, said = typed_on_a_terminal(host, ["web", "serve", "--listen", "127.0.0.1:1"], respond)
    text = flat(said)
    assert "no login yet" in text and "added alice" in text, said[-1500:]
    assert "alice" in host.run("web", "user", "list").stdout
    # (it went on to serve: port 1 is not this user's to bind or is taken - the next free port offered (round 9),
    # declined here: said with the flag that chooses another)
    after = text.split("added alice")[1]
    assert re.search(r"127\.0\.0\.1:1 (is in use|is not yours to listen on): listen on 127\.0\.0\.1:\d+ instead", after), \
        said[-1500:]
    assert status != 0 and "choose another with --listen" in after, said[-1500:]


def test_web_serve_without_a_login_and_without_a_terminal_names_the_command(host):
    done = host.run("web", "serve")
    assert done.returncode == 2 and "sandbox-ai web user add NAME --stdin" in done.stderr


def test_web_user_add_of_an_existing_login_offers_the_reset(host):
    piped(host, "web", "user", "add", "alice", "--no-totp", "--stdin", text="a-long-password-1\na-long-password-1\n")
    status, said = on_terminal(host, "web", "user", "add", "alice", "--no-totp", answers=[
        ("new password now", "y"), ("Password", "another-password-2"), ("Again", "another-password-2")], timeout=60)
    assert status == 0 and "reset alice" in flat(said), said[-1500:]


# --- C6: the doctor asks when only fixes that need root are left ------------------------------------------------

def test_the_doctor_asks_when_only_root_fixes_are_left(monkeypatch, capsys):
    doctor = load("doctor")
    f = doctor.fixes()
    tool = f.tool_fix(["catatonit"], manager=("apt", ["sudo", "apt", "install", "-y"]))
    monkeypatch.setattr(doctor, "checks", lambda *a, **k: [("fail", "catatonit", "not found", "install it")])
    monkeypatch.setattr(doctor, "fix_plan", lambda results: [tool])
    monkeypatch.setattr(f, "on_terminal", lambda: True)
    asked = []
    monkeypatch.setattr(doctor, "fixed", lambda plan, fix_all, asking, **k: asked.append(asking) or [])
    doctor.cli([])
    assert asked == [True]
    assert "copy these lines" not in capsys.readouterr().out.split("Security modes")[0].split("catatonit")[0]


# --- R9: the Mac's two warnings carry a fix ------------------------------------------------------------------------

def test_the_doctors_git_identity_and_machine_memory_carry_a_fix(monkeypatch):
    doctor = load("doctor")
    git = doctor.fix_of("warn", "Git identity", "no usable global user.name/user.email",
                        "git config --global user.name ...; needed only for --git-identity")
    assert git["kind"] == "git-identity" and git["verdict"] == "offered" and not git["needed"] and git["terminal"]
    assert git["commands"] == [["git", "config", "--global", "user.name"], ["git", "config", "--global", "user.email"]]
    machine = doctor.fix_of("warn", "podman machine", "podman-machine-default, rootless, 4 CPUs, 8 GiB: less than the "
                            "sandboxes' default 8 GiB plus the VM's own",
                            "podman machine stop; podman machine set --memory 12288 (or start sandboxes with "
                            "--memory 4g)")
    assert machine["commands"] == [["podman", "machine", "stop", "podman-machine-default"],
                                   ["podman", "machine", "set", "--memory", "12288", "podman-machine-default"],
                                   ["podman", "machine", "start", "podman-machine-default"]]
    assert machine["verdict"] == "offered" and not machine["needed"]
    assert "every sandbox" in machine["security"]


def test_the_doctor_asks_the_git_identitys_values_and_sets_them(monkeypatch):
    doctor = load("doctor")
    git = doctor.fix_of("warn", "Git identity", "no usable global user.name/user.email", "git config ...")
    ran = []
    answers = iter(["y", "Ada Lovelace", "ada@example.org"])

    def run(command, terminal=False):
        ran.append(command)
        return 0, []
    done = doctor.fixed([git], False, True, read=lambda question: next(answers), run_command=run)
    assert done == ["git-identity:Git identity"]
    assert ran == [["git", "config", "--global", "user.name", "Ada Lovelace"],
                   ["git", "config", "--global", "user.email", "ada@example.org"]]
    answers = iter(["y", "", ""])
    ran.clear()
    assert doctor.fixed([git], False, True, read=lambda question: next(answers), run_command=run) == [] and ran == []


def test_the_machines_memory_fix_names_the_sandboxes_it_ends(monkeypatch):
    doctor = load("doctor")
    monkeypatch.setattr(doctor, "running_names", lambda: ["aud3", "web"])
    machine = doctor.fix_of("warn", "podman machine", "m1, rootless, 4 CPUs, 8 GiB: less than the sandboxes' default "
                            "8 GiB plus the VM's own", "podman machine stop; podman machine set --memory 12288")
    assert "aud3, web" in machine["security"] and machine["commands"][0][-1] == "m1"


# --- C2: schedule enable without a systemd user session ---------------------------------------------------------

NO_BUS = "Failed to connect to bus: No such file or directory"


def schedule_host(tmp_path, monkeypatch, lingering):
    """schedule.py on a host whose systemd user session answers only once LINGERING holds something."""
    from types import SimpleNamespace
    S = load("schedule")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setattr(S.sys, "platform", "linux")
    monkeypatch.setattr(S.shutil, "which", lambda name: f"/usr/bin/{name}")
    calls = []

    def run(argv, **kwargs):
        calls.append(list(argv))
        if argv[:2] == ["systemctl", "--user"] and not lingering:
            return SimpleNamespace(returncode=1, stdout="", stderr=NO_BUS + "\n")
        return SimpleNamespace(returncode=0, stdout="", stderr="")
    return S, run, calls


def test_schedule_enable_without_a_user_session_leaves_nothing_and_carries_the_linger_fix(tmp_path, monkeypatch):
    lingering = []
    S, run, calls = schedule_host(tmp_path, monkeypatch, lingering)
    fixes = S.fixes()
    with pytest.raises(fixes.Missing) as caught:
        S.enable(run=run, out=lambda line: None)
    assert "Failed to connect to bus" in str(caught.value) and "no systemd session of your user" in str(caught.value)
    assert not list(S.systemd_dir().glob("sandbox-ai-schedule.*")), "nothing half-written stays"
    fix = caught.value.fixes[0]
    assert fix["commands"][0][:3] == ["sudo", "loginctl", "enable-linger"] and fix["needed"]
    assert fix["verdict"] == "manual"  # (root: asked on a terminal, never by --yes alone)


def test_schedule_enable_asks_once_runs_the_linger_fix_and_turns_the_timer_on(tmp_path, monkeypatch, capsys):
    lingering = []
    S, run, calls = schedule_host(tmp_path, monkeypatch, lingering)
    asked, ran = [], []

    def run_command(command, terminal=False):
        ran.append((command, terminal))
        lingering.append(True)
        return 0, []
    said = []
    monkeypatch.setattr(S, "lingering", lambda: bool(lingering))
    status = S.enable_asked(False, said.append, run=run, terminal=True, read=lambda q: asked.append(q) or "y",
                            run_command=run_command)
    assert status == 0 and len(asked) == 1 and "sudo: type y" in asked[0]
    assert ran[0][0][:3] == ["sudo", "loginctl", "enable-linger"] and ran[0][1] is True
    assert (S.systemd_dir() / "sandbox-ai-schedule.timer").is_file()
    assert any("the timer runs every minute" in line for line in said)
    assert not any("yours to decide" in line for line in said)  # (lingering now: the note has nothing left to say)
    # declined, or no terminal: the refusal with its line, nothing written
    for kwargs in ({"terminal": True, "read": lambda q: ""}, {"terminal": False}):
        lingering.clear()
        for path in S.systemd_dir().glob("sandbox-ai-schedule.*"):
            path.unlink()
        with pytest.raises(ValueError, match="sudo loginctl enable-linger"):
            S.enable_asked(False, said.append, run=run, run_command=run_command, **kwargs)
        assert not list(S.systemd_dir().glob("sandbox-ai-schedule.*"))


def test_schedule_enable_through_the_command_says_the_fix_not_only_systemds_error(host):
    (host.bin / "systemctl").write_text(f'#!/bin/sh\necho "{NO_BUS}" >&2\nexit 1\n')
    (host.bin / "systemctl").chmod(0o755)
    done = host.run("schedule", "enable")
    assert done.returncode == 1 and "Failed to connect to bus" in done.stderr
    assert "sudo loginctl enable-linger" in done.stderr and "Traceback" not in done.stderr
    assert not list((host.home / ".config/systemd/user").glob("sandbox-ai-schedule.*"))


# --- C5: images asks on a terminal, as it says ---------------------------------------------------------------------

def test_images_without_podman_asks_installs_it_and_goes_on(host):
    """`sandbox-ai images` said "on a terminal sandbox-ai asks first, then runs it" - and asked nothing. Now it does:
    the package line run with (a fake) sudo once y is typed - never on a bare Enter -, then the command itself."""
    from test_cli_direct_fix_r2 import without_podman
    saved = host.bin / "podman.there"
    saved.write_bytes((host.bin / "podman").read_bytes())
    saved.chmod(0o755)
    without_podman(host)
    (host.bin / "sudo").write_text(f'#!/bin/sh\necho "sudo ran: $*"\ncp -p "{saved}" "{host.bin}/podman"\n')
    (host.bin / "sudo").chmod(0o755)
    plain = host.run("images")
    assert plain.returncode == 1 and "copy these lines" in plain.stderr and "Traceback" not in plain.stderr
    status, said = on_terminal(host, "images", answers=[("type y", "")], timeout=60)
    assert status == 1 and "sudo ran" not in said, said[-1500:]
    status, said = on_terminal(host, "images", answers=[("type y", "y")], timeout=60)
    text = flat(said)
    assert "sudo ran: " in text and "podman" in text.split("sudo ran: ")[1][:80], said[-1500:]
    assert status == 0 and "copy these lines" not in text, said[-1500:]


# --- R12, C3: what a host says is never printed as if it were for this machine ----------------------------------

def test_the_hosts_filter_knows_every_command_and_only_commands():
    via, main = load("via_host"), load("main")
    names = set(main.PYTHON_COMMANDS) | {"help", "version", "update", "install", "uninstall", "build"}
    assert set(via.COMMANDS) == names - {"__complete", "bridge-stub"}
    text = ("Re-attach: sandbox-ai attach aud3\nundo: sandbox-ai checkpoint restore aud3; sandbox-ai is not installed "
            "there; see `sandbox-ai doctor`, /usr/bin/sandbox-ai list, sandbox-ai hosts run mac -- list, "
            "sandbox-ai attachments")
    assert via.rewritten("sandbox-ai build: building the image", "mac") == "sandbox-ai build: building the image"
    assert via.rewritten(text, "mac") == (
        "Re-attach: sandbox-ai hosts run mac -- attach aud3\nundo: sandbox-ai hosts run mac -- checkpoint restore "
        "aud3; sandbox-ai is not installed there; see `sandbox-ai hosts run mac -- doctor`, /usr/bin/sandbox-ai list, "
        "sandbox-ai hosts run mac -- list, sandbox-ai attachments")
    assert via.host({"SANDBOX_AI_VIA_HOST": "mac-1.lan"}) == "mac-1.lan"
    assert via.host({"SANDBOX_AI_VIA_HOST": "x; rm -rf"}) is None and via.host({}) is None
    assert via.wanted(["attach", "a"]) and not via.wanted(["list", "--json"]) and not via.wanted(["claude", "--fix-plan"])


def two_hosts(tmp_path):
    here, there = F.Host(tmp_path / "here"), F.Host(tmp_path / "there")
    here.route_ssh("user@192.0.2.9", there)
    assert here.run("hosts", "add", "ct1", "user@192.0.2.9").returncode == 0
    return here, there


def test_hosts_run_without_a_terminal_names_the_hosts_fix_lines_for_this_machine(tmp_path):
    """C3, R12: a start on a host from a script. The host's "copy these lines" and its hints (undo, continue, doctor)
    named commands as if for this machine - typed here each acts on the wrong one. Now each is the command for the
    host, as this machine types it."""
    here, there = two_hosts(tmp_path)
    done = here.run("hosts", "run", "ct1", "--", "claude", "--identity", "work")
    said = done.stdout + done.stderr
    lines = [line.strip() for line in said.splitlines()]
    assert done.returncode == 1 and "What fixes it (copy these lines), then start again:" in lines, said
    at = lines.index("What fixes it (copy these lines), then start again:")
    assert lines[at + 1] == "sandbox-ai hosts run ct1 -- build claude", said
    assert lines[at + 2].startswith("sandbox-ai hosts run ct1 -- identities add "), said
    done = here.run("hosts", "run", "ct1", "--", "claude")
    said = done.stdout + done.stderr
    assert "undo what the agent does: sandbox-ai hosts run ct1 -- checkpoint restore " in said, said
    assert "continue it with: sandbox-ai hosts run ct1 -- resume " in said
    bare = [line for line in said.splitlines() if load("via_host").COMMAND.search(line)]
    assert not bare, bare
    # a program's output passes as it is
    plan = json.loads(here.run("hosts", "run", "ct1", "--", "claude", "--identity", "work", "--fix-plan").stdout)
    assert any(command[:3] == ["sandbox-ai", "identities", "add"] for item in plan["fixes"]
               for command in item["commands"])


def test_a_command_that_is_not_sandbox_ais_is_said_for_the_host(monkeypatch):
    fixes = load("fixes")
    tool = fixes.tool_fix(["podman"], manager=("apt", ["sudo", "apt", "install", "-y"]))
    monkeypatch.setenv("SANDBOX_AI_VIA_HOST", "ct1")
    said = fixes.refusal("podman is not installed on this host", [tool])
    assert "  on ct1: sudo apt install -y podman" in said.splitlines()
    monkeypatch.delenv("SANDBOX_AI_VIA_HOST")
    assert "  sudo apt install -y podman" in fixes.refusal("podman is not installed", [tool]).splitlines()


# --- R8, C4: hosts run asks the fix `hosts test` asks, then runs the command again ----------------------------

def hosts_cli(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    h = load("hosts")
    h.save({"box": h.check("box", {"ssh": "user@ct1", "port": 22})})
    return h


@pytest.mark.parametrize("problem, status, word", [("host-key-changed", 255, "trust-key"), ("key-refused", 255, "key"),
                                                   ("not-installed", 127, "install")])
def test_hosts_run_fixes_what_keeps_the_host_from_answering_and_runs_the_command_again(tmp_path, monkeypatch, capsys,
                                                                                        problem, status, word):
    from types import SimpleNamespace
    h = hosts_cli(monkeypatch, tmp_path)
    state = {"fixed": False}
    runs, fixed = [], []

    def run(command, **kwargs):
        runs.append(command)
        return SimpleNamespace(returncode=0 if state["fixed"] else status, stdout="", stderr="")
    monkeypatch.setattr(h.subprocess, "run", run)
    monkeypatch.setattr(h, "test", lambda name, **k: {"name": name, "ssh": state["fixed"], "version": "sandbox-ai 1",
                                                      "doctor": [], "error": None if state["fixed"] else "it failed",
                                                      "problem": None if state["fixed"] else problem, "fixed": [],
                                                      "warnings": []})
    monkeypatch.setattr(h, "secrets_brought", lambda *a, **k: False)

    def resolve(message, fixes, **kwargs):
        fixed.append(fixes[0]["commands"][0])
        state["fixed"] = True
        return [fixes[0]["id"]]
    monkeypatch.setattr(h.FIXES(), "resolve", resolve)
    monkeypatch.setattr(h.FIXES(), "on_terminal", lambda: True)
    assert h.cli(["run", "box", "--", "list"], out=lambda line: None) == 0
    assert fixed == [["sandbox-ai", "hosts", word, "box"]] and len(runs) == 2, "fixed once, the command run again"


def test_hosts_run_without_a_terminal_says_what_it_is_and_the_one_flag(tmp_path, monkeypatch, capsys):
    from types import SimpleNamespace
    h = hosts_cli(monkeypatch, tmp_path)
    monkeypatch.setattr(h.subprocess, "run", lambda command, **k: SimpleNamespace(returncode=255, stdout="", stderr=""))
    monkeypatch.setattr(h, "test", lambda name, **k: {"name": name, "ssh": False, "version": None, "doctor": None,
                                                      "error": "box refused the SSH key (Permission denied "
                                                               "(publickey))", "problem": "key-refused", "fixed": [],
                                                      "warnings": []})
    monkeypatch.setattr(h.FIXES(), "on_terminal", lambda: False)
    assert h.cli(["run", "box", "--", "list"], out=lambda line: None) == 255
    said = capsys.readouterr().err
    assert "box refused the SSH key" in said and "sandbox-ai hosts test box --fix" in said
    # unreachable: no fix of sandbox-ai's, but what it is is said on the terminal (it was only in the log: C4)
    monkeypatch.setattr(h, "test", lambda name, **k: {"name": name, "ssh": False, "version": None, "doctor": None,
                                                      "error": "ssh: connect to host ct1 port 22: Connection refused "
                                                               "(SSH: ...)", "problem": None, "fixed": [],
                                                      "warnings": []})
    assert h.cli(["run", "box", "--", "list"], out=lambda line: None) == 255
    said = capsys.readouterr().err
    assert "box did not answer over SSH" in said and "sandbox-ai hosts test box" in said


# --- R6, R13: the mode of a paused or stopped sandbox --------------------------------------------------------------

def mode_on(monkeypatch, state):
    mode = load("mode_cmd")
    record = {"run": "claude-1", "name": "web", "start": "web", "directory": "/nonexistent", "mode_live": True}
    monkeypatch.setattr(mode, "running", lambda name, command="mode": record)
    monkeypatch.setattr(mode.module("starts"), "find", lambda run: {"name": "web", "id": "web", "state": state[0],
                                                                    "directory": "/nonexistent"})
    prepared = []

    def prepare(found, target):
        prepared.append(target)
        return {"refused": "stop here (the test's)", "name": "web", "mode": target}
    monkeypatch.setattr(mode, "prepare", prepare)
    return mode, prepared


def test_a_mode_change_on_a_paused_sandbox_is_a_paused_refusal_for_programs(monkeypatch, capsys):
    """Live audit r3, R6 (macOS host): `mode RUN high --json` on a paused sandbox ended in podman's "cannot create
    exec session as container ... is paused". A program gets code "paused" with the start to resume, as the browser,
    a service, agents and MCP answer it."""
    mode, prepared = mode_on(monkeypatch, ["paused"])
    said = []
    assert mode.main(["web", "high", "--yes", "--json"], out=said.append) == 1
    answer = json.loads(said[-1])
    assert answer["code"] == "paused" and answer["resume"] == "web" and "is paused" in answer["error"], answer
    assert prepared == [], "nothing was asked of a sandbox that cannot answer"
    assert "podman" not in capsys.readouterr().err


def test_a_mode_change_on_a_paused_sandbox_resumes_it_after_a_yes_and_goes_on(monkeypatch):
    state = ["paused"]
    mode, prepared = mode_on(monkeypatch, state)
    asked, ran = [], []

    def run_command(command, terminal):
        ran.append(command)
        state[0] = "running"
        return 0, []
    assert mode.awake({"run": "claude-1"}, terminal=True, read=lambda prompt: asked.append(prompt) or "",
                      run_command=run_command) is None
    assert ran == [["sandbox-ai", "resume", "web"]] and "web is paused: resume it now and change its mode? [Y/n]" in \
        asked[0]
    state[0] = "paused"
    with pytest.raises(ValueError, match="web is paused: resume it first"):
        mode.awake({"run": "claude-1"}, terminal=True, read=lambda prompt: "n", run_command=run_command)
    assert len(ran) == 1
    state[0] = "running"
    assert mode.awake({"run": "claude-1"}, terminal=False) is None


def test_a_mode_change_resumes_a_stopped_session_when_asked():
    """R13: `mode NAME high` on a stopped session only named the resume - on a terminal too. It is one of the commands
    that go on once the start runs again (net.RESUME_FOR): asked once, resumed, changed. Looking at the mode (no MODE)
    starts nothing."""
    net = load("net")
    entry = {"name": "web", "state": "stopped", "kind": "agent"}
    assert net.resumable(entry, "mode") and not net.resumable(entry, "mode show")
    mode = load("mode_cmd")
    import inspect
    assert 'command="mode show"' in inspect.getsource(mode.show) or "'mode show'" in inspect.getsource(mode.show)


# --- C14: wordings --------------------------------------------------------------------------------------------------

def test_hosts_help_starts_with_what_the_command_is(host):
    said = host.run("hosts", "--help").stdout
    assert "part 2" not in said and "HOSTS_PARTS" not in said and "other machines" in said.lower(), said[:400]


def test_wizard_trust_of_a_missing_file_says_what_it_expects(host):
    done = host.run("wizard", "trust", "/nonexistent-r3/config.json")
    assert done.returncode == 1 and "Errno" not in done.stderr + done.stdout, done.stderr
    assert "no configuration" in (done.stderr + done.stdout).lower() and "wizard new" in done.stderr + done.stdout


def test_wizard_new_without_a_terminal_says_so(host):
    done = piped(host, "wizard", "new")
    assert done.returncode == 1 and "terminal" in done.stderr, done.stderr + done.stdout


def test_mcp_check_of_an_unknown_server_names_how_it_is_added(host):
    done = host.run("mcp", "check", "nope-r3")
    assert done.returncode != 0 and "sandbox-ai mcp add" in done.stderr, done.stderr


# --- R14-R16: what the hosts list and the hosts test say ------------------------------------------------------------

def test_hosts_list_says_why_a_host_is_unreachable_and_what_fixes_it(tmp_path, monkeypatch):
    """R14: `hosts list --refresh` said "unreachable" and no more for a changed host key or a refused key."""
    h = hosts_cli(monkeypatch, tmp_path)
    monkeypatch.setattr(h, "shares_pending", lambda *a, **k: None)
    monkeypatch.setattr(h, "statuses", lambda names, **k: {"box": {
        "name": "box", "version": None, "error": "the SSH host key of box changed: this can be an attack",
        "problem": "host-key-changed", "missing": False, "fixed": []}})
    said = []
    assert h.cli(["list", "--refresh"], said.append) == 0
    row = next(index for index, line in enumerate(said) if line.startswith("box"))
    assert "unreachable" in said[row]
    # (below the table, NAME: first, wrapped at the terminal's width: cli review R3)
    note = " ".join(line.strip() for line in said[row + 1:])
    assert note == ("box: the SSH host key of box changed: this can be an attack - sandbox-ai hosts test box "
                    "fixes it (trust-key)"), said


def test_a_host_without_sandbox_ai_is_not_an_ssh_failure(tmp_path, monkeypatch):
    """R15: `hosts test` said "ssh failed" for a host where SSH works and sandbox-ai is missing."""
    h = hosts_cli(monkeypatch, tmp_path)
    said = []
    h.test_said("box", {"ssh": False, "problem": "not-installed", "error": "sandbox-ai is not installed on box",
                        "fixed": [], "warnings": [], "doctor": [], "version": None}, said.append)
    assert said[0] == "box: ssh ok, sandbox-ai missing" and "ssh failed" not in " ".join(said)
    said.clear()
    h.test_said("box", {"ssh": False, "problem": "key-refused", "error": "refused", "fixed": [], "warnings": [],
                        "doctor": [], "version": None}, said.append)
    assert said[0] == "box: ssh failed"


def test_a_no_to_the_trust_question_is_not_a_failed_fix(tmp_path, monkeypatch):
    """R16: yes to the fix, no to "Trust what box shows now?" - said as a failed fix with "Try it again with"."""
    h = hosts_cli(monkeypatch, tmp_path)
    result = {"ssh": False, "problem": "host-key-changed", "error": "the SSH host key of box changed", "fixed": [],
              "warnings": [], "doctor": [], "version": None}
    monkeypatch.setattr(h, "test", lambda name: dict(result))
    monkeypatch.setattr(h, "review_host_key", lambda name: {"name": name, "host": "ct1", "old": [], "known": False,
                                                            "new": [{"type": "ED25519", "fingerprint": "SHA256:new"}]})
    monkeypatch.setattr(h.FIXES(), "on_terminal", lambda: True)
    monkeypatch.setattr(h.FIXES(), "answer", lambda prompt, read=None: "n" if "Trust what" in prompt else "y")
    said = []
    monkeypatch.setattr(h.FIXES(), "say", said.append)
    with pytest.raises(ValueError) as caught:
        h.tested("box", said.append, terminal=True, read=lambda prompt: "y")
    text = "\n".join([*said, str(caught.value)])
    assert "failed" not in text.replace("ssh failed", "") and "Try it again" not in text, text
    assert "nothing trusted" in text and "you said no - nothing was changed" in text, text


# --- C12: secrets unlock / password change without a primary password ---------------------------------------------

def test_secrets_unlock_without_a_primary_password_sets_one_when_asked(tmp_path, monkeypatch):
    """C12: `secrets unlock` (and `password change`) said "no primary password is set (sandbox-ai secrets password
    set)" - on a terminal too. Asked once there, set, and the store is unlocked; without a terminal as before."""
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    store = load("secret_store")
    monkeypatch.setattr(store, "terminal", lambda: True)
    asked, typed, started = [], iter(["a-long-password-1", "a-long-password-1"]), []
    monkeypatch.setattr(store, "ask_line", lambda prompt: asked.append(prompt) or "")
    monkeypatch.setattr(store, "ask_hidden", lambda prompt: next(typed))
    monkeypatch.setattr(store, "start_agent", lambda key, ident, lifetime, idle: started.append(ident) or True)
    said = []
    assert store.main(["unlock"], out=said.append) == 0, said
    assert len(asked) == 1 and "set one now" in asked[0]
    assert store.read_header(store.files_dir()) is not None and len(started) == 1
    assert any("primary password set" in line for line in said) and any("unlocked" in line for line in said)


def test_secrets_unlock_without_a_primary_password_declined_or_without_a_terminal(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    store = load("secret_store")
    monkeypatch.setattr(store, "terminal", lambda: True)
    monkeypatch.setattr(store, "ask_line", lambda prompt: "n")
    assert store.main(["unlock"], out=lambda line: None) != 0
    assert "no primary password is set" in capsys.readouterr().err
    monkeypatch.setattr(store, "terminal", lambda: False)
    assert store.main(["password", "change"], out=lambda line: None) != 0
    assert store.read_header(store.files_dir()) is None


# --- C11: --json refusals carry a code and what fixes them -----------------------------------------------------------

def test_vpn_check_of_an_unknown_profile_is_json_for_programs(host):
    done = host.run("vpn", "check", "nope-r3", "--json")
    answer = json.loads(done.stdout)
    assert done.returncode == 1 and answer["ok"] is False and "no VPN profile nope-r3" in answer["error"], done
    assert answer["code"] in ("fixes", "refused") and isinstance(answer["fixes"], list)


def test_hosts_test_names_a_host_that_does_not_answer_as_the_problem(tmp_path, monkeypatch):
    h = hosts_cli(monkeypatch, tmp_path)
    monkeypatch.setattr(h, "run_fixing", lambda name, args, **kw: (
        255, "", "ssh: connect to host ct1 port 22: Connection refused", [], []))
    result = h.test("box")
    assert result["problem"] == "unreachable" and "Connection refused" in result["error"], result
    assert h.ssh_fix("box", result["problem"], result["error"]) is None
