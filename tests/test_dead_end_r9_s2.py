"""Dead-end round 9, slice 2 (sessions, session copy/move/transfer, export/import, canaries, checkpoints, keep,
schedules): every step the software can do is offered and done right there - through each command's own entry point -
and a SCAN per pattern fixed, so that a new site of it that is not offered fails here
(class-review/r9/slice2-classified.md)."""
import ast
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402
from test_starts import isolated, make_start, register, sessions, st  # noqa: E402,F401  (isolated: autouse)

home_guard.ensure()
ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox"


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, SANDBOX / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def terminal(monkeypatch, fixes, answers):
    """FIXES (a loaded fixes.py) on a terminal whose human answers ANSWERS in turn; the questions it was asked."""
    asked, queue = [], list(answers)
    monkeypatch.setattr(fixes, "on_terminal", lambda: True)
    monkeypatch.setattr(fixes, "answer", lambda question, read=None: asked.append(question) or queue.pop(0))
    monkeypatch.setattr(fixes, "say", lambda text: asked.append(text))
    return asked


FIXES = sessions.launcher().FIXES


# --- sessions: attach to one without its agent, a resume that names MCP servers not defined ----------------------------

def test_attach_to_a_session_without_its_agent_stops_and_starts_it_after_one_question(monkeypatch, tmp_path):
    """`sandbox-ai attach NAME` of a running session whose agent's tmux session ended (its sandbox runs on): on a
    terminal asked once (Yes first, --fix unasked), stopped and started again - its resume attaches - not "End it:
    sandbox-ai stop NAME, then continue it: sandbox-ai resume NAME" to copy. Without a terminal the refusal stands."""
    make_start("s2a", tmp_path, pid=4242, ready=True, keep=True, mode="tmux")
    (sessions.session_dir("s2a") / "tmux" / "ended").write_text(json.dumps({"status": 0, "seen": "guard"}))
    monkeypatch.setattr(sessions, "alive", lambda name, data=None: True)
    stopped, resumed = [], []
    monkeypatch.setattr(sessions, "stop", lambda name, timeout=30, by=None, canary=False: stopped.append(by) or 0)
    monkeypatch.setattr(sessions, "resume", lambda name, *rest, **more: resumed.append(name) or 0)
    monkeypatch.setattr(sessions, "status", lambda name, data=None: "stopped" if stopped else "running")
    with pytest.raises(ValueError, match="has no agent any more.*sandbox-ai stop s2a"):
        sessions.attach("s2a")
    assert stopped == [] and resumed == []
    asked = terminal(monkeypatch, FIXES, ["n"])
    with pytest.raises(ValueError, match="has no agent any more"):
        sessions.attach("s2a")
    assert "s2a has no agent any more" in asked[0] and asked[0].endswith("stop it and start it again now and "
                                                                          "attach? [Y/n]")
    asked = terminal(monkeypatch, FIXES, [""])
    assert sessions.attach("s2a") == 0
    assert resumed == ["s2a"] and "ran without an agent" in stopped[0]


def test_a_resume_whose_mcp_servers_are_gone_adds_them_or_drops_them_when_asked(monkeypatch):
    """`sandbox-ai resume NAME` whose saved options name an MCP server that is not defined here: on a terminal what
    adds it from the catalogs is asked about and done (the start's own fixes); none, or declined: asked (No first)
    whether to resume it without it - dropped from its saved options, which its start keeps. Without a terminal the
    refusal with --drop-option stands."""
    data = make_start("s2m", options=["--backend", "podman", "--mcp", "nosuch"])
    launcher = sessions.launcher()
    monkeypatch.setattr(launcher, "mcp_fixes", lambda a, mcp, missing, catalogs=None: [])
    with pytest.raises(ValueError, match="sandbox-ai resume s2m --drop-option mcp=nosuch"):
        sessions.check_servers("s2m", dict(data), terminal=False)
    answers = []
    with pytest.raises(ValueError, match="--drop-option mcp=nosuch"):
        sessions.check_servers("s2m", dict(data), terminal=True, read=lambda q: answers.append(q) or "")
    assert answers and answers[0].endswith("resume it without nosuch (dropped from its saved options)? [y/N] ")
    given = dict(data)
    assert sessions.check_servers("s2m", given, terminal=True, read=lambda q: "y") is None
    assert "nosuch" not in given["options"] and "--mcp" not in given["options"]
    # a catalog's server: its add asked and done, then the start goes on with it
    added = []
    item = FIXES.fix("mcp", "nosuch", "the MCP server nosuch is not added on this host", "add it from the catalog",
                     [["sandbox-ai", "mcp", "add", "nosuch"]])
    monkeypatch.setattr(launcher, "mcp_fixes", lambda a, mcp, missing, catalogs=None: [item])
    defined = {}
    monkeypatch.setattr(launcher, "load_mcp_module", lambda: SimpleNamespace(definitions=lambda document=None:
                                                                              dict(defined)))

    def run(command, terminal=False):
        added.append(command)
        defined["nosuch"] = {"image": "x"}
        return 0, []
    kept = dict(data)
    assert sessions.check_servers("s2m", kept, terminal=True, read=lambda q: "y", run_command=run) is None
    assert added == [["sandbox-ai", "mcp", "add", "nosuch"]] and "nosuch" in kept["options"]


# --- canaries, checkpoints -----------------------------------------------------------------------------------------------

def test_canaries_resume_of_an_ended_start_offers_its_start_again(monkeypatch):
    """`sandbox-ai canaries resume NAME` of a start that ended under a canary's pause: the pause is taken off and its
    start again is asked once on a terminal and run - not only "sandbox-ai resume NAME starts it again"."""
    canary = load("sandbox_canary_r9s2", "canary.py")
    for key in ("cn1", "cn2"):
        make_start(key, keep=True)
        (sessions.session_dir(key) / "canary-mark").write_text("canary\nread ~/.aws/credentials\n")
    lines = []
    assert canary.main(["resume", "cn1"], out=lines.append) == 0
    assert "sandbox-ai resume cn1 starts it again" in lines[-1]
    fixes = canary.module("fixes")
    asked, ran = [], []
    monkeypatch.setattr(fixes, "on_terminal", lambda: True)
    monkeypatch.setattr(fixes, "answer", lambda question, read=None: asked.append(question) or "")
    monkeypatch.setattr(fixes, "run_one", lambda command, terminal=False: ran.append(command) or (0, []))
    assert canary.main(["resume", "cn2"], out=lines.append) == 0
    assert ran == [["sandbox-ai", "resume", "cn2"]] and asked[0].startswith("start cn2 again now")


def test_a_checkpoint_restore_of_a_running_start_pauses_it_meanwhile_when_asked(monkeypatch):
    """`sandbox-ai checkpoint restore NAME` while its start runs: asked once (--fix unasked) to pause it while the
    restore runs, then resumed - not "sandbox-ai pause NAME first, resume it after" to type."""
    cp = load("sandbox_checkpoints_r9s2", "checkpoints.py")
    monkeypatch.setattr(cp, "running_start", lambda meta: "busy")
    fixes = cp.module("fixes")
    ran = []
    monkeypatch.setattr(fixes, "run_one", lambda command, terminal=False: ran.append(command) or (0, []))
    assert cp.held_for_restore({}) is None and ran == []  # (no terminal: the note is said)
    monkeypatch.setenv(fixes.FIX_ENV, "1")
    assert cp.held_for_restore({}) == "busy" and ran == [["sandbox-ai", "pause", "busy"]]
    # through the command: paused before the restore, resumed after it
    meta = {"id": "20261226-101010-abcd", "kind": "start", "created": "2026-12-26T10:10:10Z"}
    monkeypatch.setattr(cp, "plan_restore", lambda target: (None, meta))
    monkeypatch.setattr(cp, "diff", lambda ident, other, paths: {"counts": {"changed": 1}, "roots": []})
    monkeypatch.setattr(cp, "changes_text", lambda result, out: None)
    order = []
    monkeypatch.setattr(cp, "restore", lambda ident, paths: order.append("restore") or {
        "roots": [{"written": 1, "removed": 0}], "before": "20261226-101011-abcd", "counts": {}})
    ran.clear()
    monkeypatch.setattr(fixes, "run_one", lambda command, terminal=False: order.append(command[1]) or (0, []))
    lines = []
    assert cp.main(["restore", "busy", "--yes"], out=lines.append) == 0
    assert order == ["pause", "restore", "resume"], order
    assert not any("sandbox-ai pause busy first" in line for line in lines)


def test_an_empty_checkpoint_list_of_a_start_offers_to_take_one(monkeypatch):
    cp = load("sandbox_checkpoints_r9s2b", "checkpoints.py")
    monkeypatch.setattr(cp, "listing", lambda run=None, project=None: [])
    fixes = cp.module("fixes")
    lines, ran = [], []
    assert cp.main(["list", "work"], out=lines.append) == 0 and "No checkpoints yet" in lines[0]
    monkeypatch.setattr(fixes, "on_terminal", lambda: True)
    monkeypatch.setattr(fixes, "answer", lambda question, read=None: "")
    monkeypatch.setattr(fixes, "run_one", lambda command, terminal=False: ran.append(command) or (0, []))
    assert cp.main(["list", "work"], out=lines.append) == 0
    assert ran == [["sandbox-ai", "checkpoint", "create", "work"]]
    assert cp.main(["list"], out=lines.append) == 0 and len(ran) == 1, "which start is the human's: not asked"


def test_attach_whose_terminal_is_gone_starts_it_again_after_one_question(monkeypatch, tmp_path):
    """`sandbox-ai attach NAME` whose terminal relay refused it: a sandbox that hangs (its supervisor runs on) is
    stopped and started again, one that ended is started again - asked once on a terminal, its resume attaches -
    not "End it: sandbox-ai stop NAME; then: sandbox-ai resume NAME" or "Start it again: ..." to copy."""
    make_start("s2g", tmp_path, pid=4242, ready=True, keep=True, mode="tmux")
    data = sessions.load("s2g")
    stopped, resumed = [], []
    monkeypatch.setattr(sessions, "alive", lambda name, data=None: not stopped)
    monkeypatch.setattr(sessions, "stop", lambda name, timeout=30, by=None, canary=False: stopped.append(by) or 0)
    monkeypatch.setattr(sessions, "resume", lambda name, *rest, **more: resumed.append(name) or 0)
    monkeypatch.setattr(sessions, "status", lambda name, data=None: "stopped" if stopped else "running")
    with pytest.raises(ValueError, match="End it: sandbox-ai stop s2g; then: sandbox-ai resume s2g"):
        sessions.relay_gone("s2g", data, "s2g", wait=0)
    asked = terminal(monkeypatch, FIXES, [""])
    assert sessions.relay_gone("s2g", data, "s2g", wait=0) == 0
    assert "stop it and start it again now and attach? [Y/n]" in asked[0] and stopped and resumed == ["s2g"]
    stopped.clear(), resumed.clear()
    monkeypatch.setattr(sessions, "alive", lambda name, data=None: False)
    terminal(monkeypatch, FIXES, ["n"])
    with pytest.raises(ValueError, match="Start it again: sandbox-ai resume s2g"):
        sessions.relay_gone("s2g", data, "s2g", wait=0)
    asked = terminal(monkeypatch, FIXES, [""])
    assert sessions.relay_gone("s2g", data, "s2g", wait=0) == 0
    assert "resume it now and attach? [Y/n]" in asked[0] and resumed == ["s2g"] and stopped == []


# --- session views: a packed HOME, --raw of a host's file; new-from; restore-home ------------------------------------------

def test_the_files_of_a_start_whose_home_gc_packed_are_read_after_it_is_unpacked(monkeypatch):
    make_start("pk1", keep=True)
    home = sessions.session_dir("pk1") / "home"
    (home / ".codex").mkdir(parents=True)
    (home / ".codex" / "history.jsonl").write_text("{}\n")
    homepack = sessions.homepack()
    homepack.pack(sessions.session_dir("pk1"))
    assert not home.is_dir()
    si = sessions.session_inspect()
    with pytest.raises(ValueError, match="is packed"):
        si.session_home("pk1")
    fixes = si.module("fixes")
    asked = []
    monkeypatch.setattr(fixes, "on_terminal", lambda: True)
    monkeypatch.setattr(fixes, "answer", lambda question, read=None: asked.append(question) or "")
    found = si.session_home("pk1")
    assert found["home"] and Path(found["home"]).is_dir() and (home / ".codex" / "history.jsonl").is_file()
    assert asked[0].startswith("the HOME of pk1 is packed (gc --pack): unpack it now (sandbox-ai gc --unpack pk1)")


def test_raw_with_a_host_reads_the_file_over_ssh_unchanged(monkeypatch):
    """`sandbox-ai session files NAME --file F --raw --host HOST`: the bytes of that host's `--raw` passed through over
    SSH - not "--raw is for this machine (or use sandbox-ai hosts run HOST session files ... --raw)"."""
    si = sessions.session_inspect()
    hosts = si.module("hosts")
    monkeypatch.setattr(hosts, "argv", lambda host, words, **kw: ["ssh", host, *words])
    ran = []
    assert si.raw_there("far", ["session", "files", "s1", "--raw"], call=lambda argv, **kw: ran.append(argv) or 0) == 0
    assert ran == [["ssh", "far", "session", "files", "s1", "--raw"]]
    called = []
    monkeypatch.setattr(si, "raw_there", lambda host, words, call=None: called.append((host, words)) or 0)
    a = SimpleNamespace(host="far", raw=True, name="s1", file="conv.jsonl", full=False, json=False, search=None,
                        text=None, case=False, show_secret=False, hide_secrets=False)
    assert si.cli_files(a) == 0
    assert called == [("far", ["session", "files", "s1", "--file=conv.jsonl", "--raw"])]


def test_new_from_without_start_offers_the_start(monkeypatch, capsys):
    make_start("nf1", keep=True, options=["--backend", "podman"])
    asked, ran = [], []
    assert sessions.cli(["new-from", "nf1", "--name", "nf2"]) == 0
    assert "not started: run that line, or add --start" in capsys.readouterr().out
    terminal(monkeypatch, FIXES, [""])
    monkeypatch.setattr(FIXES, "run_one", lambda command, terminal=False: ran.append(command) or (0, []))
    assert sessions.cli(["new-from", "nf1", "--name", "nf2"]) == 0
    assert ran == [["sandbox-ai", "session", "new-from", "nf1", "--name", "nf2", "--start"]]


def test_new_from_with_start_offers_to_attach_to_it(monkeypatch, capsys):
    """`session new-from NAME --start` starts it in the background: on a terminal attaching to it is asked once and
    done, not "started: NEW (sandbox-ai attach NEW)" to copy."""
    import subprocess
    make_start("nf3", keep=True, options=["--backend", "podman"])
    monkeypatch.setattr(subprocess, "run", lambda *args, **kw: SimpleNamespace(returncode=0, stdout="", stderr=""))
    load, status = sessions.load, sessions.status  # (nf4 runs: its start is a fake)
    monkeypatch.setattr(sessions, "load", lambda name, *rest, **kw: {} if name == "nf4" else load(name, *rest, **kw))
    monkeypatch.setattr(sessions, "status", lambda name, data=None: "running" if name == "nf4" else status(name, data))
    ran = []
    monkeypatch.setattr(FIXES, "run_one", lambda command, terminal=False: ran.append(command) or (0, []))
    assert sessions.cli(["new-from", "nf3", "--name", "nf4", "--without-workspaces", "--start"]) == 0
    assert "started: nf4 (sandbox-ai attach nf4)" in capsys.readouterr().out and ran == []
    asked = terminal(monkeypatch, FIXES, [""])
    assert sessions.cli(["new-from", "nf3", "--name", "nf4", "--without-workspaces", "--start"]) == 0
    assert any("attach to nf4" in question for question in asked), asked
    assert ran == [["sandbox-ai", "attach", "nf4"]]


def test_an_archive_of_a_newer_sandbox_ai_updates_this_one_then_imports_it(monkeypatch, tmp_path):
    """`session import FILE` of an archive a newer sandbox-ai made: on a terminal this one is updated right here (its
    signed update, asked once - never by --fix alone) and the import runs again in it, not "update this one
    (sandbox-ai update)" to copy. Without a terminal the refusal stands."""
    archive = tmp_path / "newer.tar.gz"
    archive.write_bytes(b"not read")
    state = sessions.session_state()

    def refused(*args, **kw):
        raise state.ImportRefused("it was made by a newer sandbox-ai (9.9.9, archive version 99): update this one "
                                  "(sandbox-ai update)")
    monkeypatch.setattr(state.module("transfer_parts"), "import_asked", refused)
    ran = []
    monkeypatch.setattr(FIXES, "run_one", lambda command, terminal=False: ran.append(command) or (0, []))
    with pytest.raises(ValueError, match="update this one"):
        sessions.cli(["import", str(archive), "--as", "nw1"])
    assert ran == []
    asked = terminal(monkeypatch, FIXES, [""])
    assert sessions.cli(["import", str(archive), "--as", "nw1"]) == 0
    assert "newer sandbox-ai" in asked[0] and asked[0].endswith("(sandbox-ai update)? [Y/n]"), asked
    assert ran == [["sandbox-ai", "update"], ["sandbox-ai", "session", "import", str(archive), "--as", "nw1"]]
    monkeypatch.setenv(FIXES.FIX_ENV, "1")  # (--fix alone: never an update of this machine)
    monkeypatch.setattr(FIXES, "on_terminal", lambda: False)
    with pytest.raises(ValueError, match="update this one"):
        sessions.cli(["import", str(archive), "--as", "nw1"])


def test_restore_home_of_a_running_session_stops_it_after_a_no_first_question(monkeypatch):
    make_start("rh1", keep=True)
    states, stopped = ["running"], []
    monkeypatch.setattr(sessions, "status", lambda name, data=None: states[-1])
    monkeypatch.setattr(sessions, "stop_locked", lambda name, timeout, by=None: stopped.append(name) or
                        states.append("stopped") or 0)
    with pytest.raises(ValueError, match="stop it first"):
        sessions.restore_home("rh1", out=lambda line: None)
    asked = terminal(monkeypatch, FIXES, [""])
    with pytest.raises(ValueError, match="stop it first"):
        sessions.restore_home("rh1", out=lambda line: None)
    assert asked[0].endswith("rh1 is running: stop it now, then restore its HOME? [y/N]") and stopped == []
    terminal(monkeypatch, FIXES, ["y"])
    with pytest.raises(ValueError, match="no record of its HOME yet"):  # (stopped: the restore goes on)
        sessions.restore_home("rh1", out=lambda line: None)
    assert stopped == ["rh1"]


def test_a_config_only_copy_logs_in_there_and_attaches_when_asked(monkeypatch, tmp_path):
    make_start("cc1", keep=True, agent="claude", options=["--backend", "podman"], workspace=str(tmp_path))
    calls = []

    def run(host, words, timeout=120, input=None, **kw):
        calls.append(list(words))
        if words[:2] == ["login", "--status"]:
            return 0, "claude    no login\n", ""
        if words[:2] == ["session", "plan"]:
            return 1, "", "No session named cc1"
        return 0, "", ""
    lines = []
    assert sessions.copy_to_host("cc1", "ct1", run=run, out=lines.append) == 0
    assert any("hosts run ct1 login claude" in line for line in lines), lines
    assert any("attach: sandbox-ai hosts run ct1 -- session attach cc1" in line for line in lines)
    asked = terminal(monkeypatch, FIXES, ["", ""])
    ran = []
    monkeypatch.setattr(FIXES, "run_one", lambda command, terminal=False: ran.append(command) or (0, []))
    lines.clear()
    assert sessions.copy_to_host("cc1", "ct1", run=run, out=lines.append, replace=True) == 0
    assert ran == [["sandbox-ai", "hosts", "run", "ct1", "--", "login", "claude"],
                   ["sandbox-ai", "hosts", "run", "ct1", "--", "session", "attach", "cc1"]], (asked, ran)
    assert not any("log in there once" in line for line in lines)


def test_a_config_only_copy_to_a_host_with_that_session_replaces_it_after_a_no_first_question(monkeypatch, tmp_path):
    """`session copy NAME HOST --config-only` while HOST has a session NAME already: on a terminal asked once - No
    first: its HOME there goes - and replaced (deleted there, then started), not "Choose another name there (--as
    NAME), or replace it (--replace ...)" to type again. Declined, or without a terminal, the refusal stands."""
    make_start("cr1", keep=True, agent="claude", options=["--backend", "podman", "--no-auth"], workspace=str(tmp_path))
    calls = []

    def run(host, words, timeout=120, input=None, **kw):
        calls.append(list(words))
        if words[:2] == ["session", "plan"]:
            return 0, json.dumps({"options": ["--backend", "podman"]}), ""
        return 0, "", ""
    lines = []
    assert sessions.copy_to_host("cr1", "ct2", run=run, out=lines.append) == 1
    assert any("has a session cr1 already" in line and "--replace" in line for line in lines), lines
    asked = terminal(monkeypatch, FIXES, ["", ""])
    assert sessions.copy_to_host("cr1", "ct2", run=run, out=lines.append) == 1  # (Enter: No)
    assert any("replace it" in question and question.endswith("[y/N]") for question in asked), asked
    assert ["session", "delete", "cr1", "--yes"] not in calls
    terminal(monkeypatch, FIXES, ["y", ""])
    monkeypatch.setattr(FIXES, "run_one", lambda command, terminal=False: (0, []))
    assert sessions.copy_to_host("cr1", "ct2", run=run, out=lines.append) == 0
    assert ["session", "delete", "cr1", "--yes"] in calls and calls[-1][:3] == ["claude", "--session", "cr1"]


# --- SCAN: every site of a pattern fixed here offers its step, or is listed with why it stays a line ----------------------

# (pattern, the helpers one of which a function that says it calls, {(file, function): why it stays a line there})
PATTERNS = [
    (r"Resume it without them: sandbox-ai resume", {"choice_asked", "resolve"}, {}),
    (r"End it: sandbox-ai stop .*; then: sandbox-ai resume", {"agentless_asked"}, {}),
    (r"Start it again: sandbox-ai resume", {"agentless_asked", "resume_asked", "next_offered"}, {
        ("sessions_02_start_attach_resume_swap.py", "swap"): "its start failed after the swap: resume it or swap "
                                                             "back - the human's choice"}),
    (r"has no agent any more: its tmux session has ended", {"agentless_asked"}, {
        ("sessions_01_records_launch_reap.py", "no_agent"): "the words; attach and shell ask (agentless_asked)"}),
    (r"attach: sandbox-ai hosts run .* -- session attach", {"attach_offered"}, {
        ("session_state.py", "transfer_locked"): "said as it runs there; the attach is offered once the move is done "
                                                 "(transfer: attach_offered)"}),
    (r"continue it \(the agent resumes its conversation\): sandbox-ai resume", {"continued", "next_offered"}, {
        ("session_state.py", "import_lines"): "the import's lines; run_import and run_duplicate offer it (continued)"}),
    (r"sandbox-ai pause .* first, resume it after", {"held_for_restore"}, {
        ("checkpoints.py", "running_note"): "the note when the pause was declined (restore_main: held_for_restore)"}),
    (r"save the ticked ones: sandbox-ai keep", {"decide"}, {}),
    (r"no central .* login is stored \(sandbox-ai login|the central .* login is not usable", {"give_offered"}, {
        ("session_login.py", "give_source"): "the refusal; cli_give offers the login (give_offered)"}),
    (r"start it first \(sandbox-ai resume", {"resume_offered"}, {
        ("workspaces.py", "keep_for_next_start"): "the refusal (code paused); main offers the resume"}),
    (r"run that line, or add --start", {"next_offered"}, {
        ("session_new.py", "new_lines"): "the plan's lines; run_new_from offers the start"}),
    (r"could not be stopped on .*: sandbox-ai hosts run .* -- session stop", {"step_asked", "again_on_source"}, {}),
    (r"may still be paused on .*: sandbox-ai hosts run .* -- session resume", {"step_asked", "again_on_source"}, {}),
    (r"update this one \(sandbox-ai update\)", {"newer_offered"}, {
        ("session_state.py", "check_manifest"): "the refusal; run_import offers the update (newer_offered)"}),
    (r"Choose another name there \(--as NAME\), or replace it", {"choice_asked"}, {}),
    (r"started: .* \(sandbox-ai attach", {"next_offered"}, {
        ("session_new.py", "new_lines"): "the plan's lines; run_new_from offers the attach"}),
    (r"is packed \(sandbox-ai gc --pack\)", {"unpacked_asked"}, {}),
    (r"the canary's pause is taken off it: sandbox-ai resume", {"next_offered"}, {}),
    (r"log in there once, in a terminal: sandbox-ai hosts run", {"next_offered"}, {
        ("sessions_03_stop_delete_list_transfer_cli.py", "login_warning"): "the warning; copy_to_host_steps offers "
                                                                            "the login there"}),
]


_FUNCTIONS = {}


def functions_of(folder):
    """[(file, function, its string literals outside its docstring, the names it calls)] of FOLDER's *.py, read once."""
    if folder not in _FUNCTIONS:
        rows = []
        for path in sorted(folder.glob("*.py")):
            tree = ast.parse(path.read_text())
            for function in [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
                docstring = ast.get_docstring(function, clean=False)
                texts = [node.value for node in ast.walk(function)
                         if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value != docstring]
                texts += ["".join(v.value if isinstance(v, ast.Constant) else "X" for v in node.values)
                          for node in ast.walk(function) if isinstance(node, ast.JoinedStr)]
                calls = {ast.unparse(n.func).split(".")[-1] for n in ast.walk(function) if isinstance(n, ast.Call)}
                rows.append((path.name, function.name, texts, calls))
        _FUNCTIONS[folder] = rows
    return _FUNCTIONS[folder]


def pattern_sites(pattern, folder=SANDBOX):
    """{(file, function): the names it calls} of every function of FOLDER whose string literals match PATTERN
    (outside docstrings)."""
    found = {}
    for file, function, texts, calls in functions_of(folder):
        if any(re.search(pattern, text) for text in texts):
            found[(file, function)] = found.get((file, function), set()) | calls
    return found


@pytest.mark.parametrize("pattern,helpers,listed", PATTERNS, ids=[p[0][:40] for p in PATTERNS])
def test_scan_each_pattern_fixed_is_offered_where_it_is_said(pattern, helpers, listed):
    sites = pattern_sites(pattern)
    assert sites, f"{pattern!r} is said nowhere any more: take it off PATTERNS"
    unoffered = {key for key, calls in sites.items() if not calls & helpers and key not in listed}
    assert not unoffered, f"{pattern!r} is said without offering it ({sorted(helpers)}): {sorted(unoffered)}"
    gone = [key for key in listed if key not in sites]
    assert not gone, f"listed but no longer there: {gone}"


def test_the_scan_sees_a_new_site_that_is_not_offered(tmp_path):
    (tmp_path / "new.py").write_text('def say(out):\n    out("x: start it first (sandbox-ai resume x), then go")\n')
    (tmp_path / "offered.py").write_text('def say(out, fixes):\n    out("x: start it first (sandbox-ai resume x)")\n'
                                         '    fixes.resume_offered("x")\n')
    sites = pattern_sites(r"start it first \(sandbox-ai resume", tmp_path)
    assert {key for key, calls in sites.items() if "resume_offered" not in calls} == {("new.py", "say")}
