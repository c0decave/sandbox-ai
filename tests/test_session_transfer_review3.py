"""Review 3 of a session's copy and move between hosts (2026-12-25): what the first two left as notes.

Y3  a workspace's files arrived readable by their owner only (0644 -> 0600): they keep who may read and run them
    (never who may write, never setuid), within the importing user's umask; a HOME stays private.
Y4  "its HOME was made on a machine of another processor" was said of a session that came back to the processor it
    was made on after a stay on another machine where it never ran: the archive names the processors its HOME ran on.
Y5  a relayed copy asked "Grant these network approvals again ...? those it had": the approvals are named.
Y6  what of a run's answered approvals is not carried (asked again there) was said by an import, never by a copy.
"""
import json
import os
import sys
from pathlib import Path

import pytest

from test_session_state import Host, crafted, export, isolated, m, make_session, put, st  # noqa: F401
from test_session_state_transfer import HELP, StreamHost, _relay_rig


# --- Y3: who may read a workspace's files ----------------------------------------------------------------------------------

def test_y3_a_workspaces_files_keep_who_may_read_and_run_them(tmp_path, st):
    home, workspace = make_session(tmp_path)
    put(home, ".config/tool.conf", "x")
    os.chmod(home / ".config/tool.conf", 0o644)
    modes = {"readme.md": 0o644, "run.sh": 0o755, "private.txt": 0o600, "group.txt": 0o640, "open.txt": 0o666,
             "set.bin": 0o4755}
    for name, mode in modes.items():
        put(workspace, f"sub/{name}", "x")
        os.chmod(workspace / "sub" / name, mode)
    os.chmod(workspace / "sub", 0o750)
    os.chmod(workspace, 0o755)
    _, out = export(st, tmp_path, with_workspace=True)
    there = tmp_path / "there" / "proj"
    old = os.umask(0o022)
    try:
        result = st.import_archive(m, out, "copy", [f"{workspace}={there}"], yes=True)
    finally:
        os.umask(old)
    got = {name: oct((there / "sub" / name).stat().st_mode & 0o7777) for name in modes}
    assert got == {"readme.md": "0o644", "run.sh": "0o755", "private.txt": "0o600", "group.txt": "0o640",
                   "open.txt": "0o644", "set.bin": "0o755"}, "read and run as they were; never write, never setuid"
    assert oct((there / "sub").stat().st_mode & 0o7777) == "0o750" and oct(there.stat().st_mode & 0o7777) == "0o755"
    assert oct((Path(result["home"]) / ".config/tool.conf").stat().st_mode & 0o7777) == "0o600", "a HOME stays private"


def test_y3_the_importing_users_umask_holds(tmp_path, st):
    _, workspace = make_session(tmp_path)
    put(workspace, "readme.md", "x")
    os.chmod(workspace / "readme.md", 0o644)
    _, out = export(st, tmp_path, with_workspace=True)
    there = tmp_path / "there" / "proj"
    old = os.umask(0o077)
    try:
        st.import_archive(m, out, "copy", [f"{workspace}={there}"], yes=True)
    finally:
        os.umask(old)
    assert oct((there / "readme.md").stat().st_mode & 0o7777) == "0o600"


# --- Y4: the processors a HOME ran on ----------------------------------------------------------------------------------------

def other_processor_said(result):
    return any("another processor" in warning for warning in result["warnings"])


def test_y4_a_session_that_only_passed_through_another_machine_is_not_said_to_be_of_its_processor(tmp_path, st,
                                                                                                    monkeypatch):
    home, workspace = make_session(tmp_path)
    put(home, ".local/bin/tool", "x")
    si = st.si()
    monkeypatch.setattr(si, "processor", lambda: "arm64")
    _, first = export(st, tmp_path)
    # on the machine in between (amd64): imported - said there -, never started, sent on
    monkeypatch.setattr(si, "processor", lambda: "amd64")
    between = st.import_archive(m, first, "between", yes=True)
    assert other_processor_said(between)
    _, second = export(st, tmp_path, "between")
    # back on a machine of the processor it was made on: nothing to say
    monkeypatch.setattr(si, "processor", lambda: "arm64")
    back = st.import_archive(m, second, "back", yes=True)
    assert not other_processor_said(back), back["warnings"]
    # and one that did run in between holds programs of both: said where either differs
    data = m.load(between["id"])
    m.save(between["id"], {**data, "run": "claude-0badc0de"})
    monkeypatch.setattr(si, "processor", lambda: "amd64")
    _, third = export(st, tmp_path, "between")
    monkeypatch.setattr(si, "processor", lambda: "arm64")
    mixed = st.import_archive(m, third, "mixed", yes=True)
    assert other_processor_said(mixed) and "amd64" in "\n".join(mixed["warnings"])


def test_y4_what_an_archive_says_of_its_processors_is_data(tmp_path, st):
    path = crafted(tmp_path / "a.tar.gz", [("evil/home/a", "file", b"x", 0o644)],
                   extra={"home_machines": ["\x1b[2Jarm64", 7, "x" * 500, "s390x"]})
    result = st.import_archive(m, path, "one")
    said = "\n".join(result["warnings"])
    assert "\x1b" not in said and "x" * 60 not in said and "s390x" in said


# --- Y5: the approvals a relayed copy asks about are named -------------------------------------------------------------------

def test_y5_the_plan_of_a_session_names_its_network_approvals(tmp_path, st, monkeypatch):
    _, workspace = make_session(tmp_path)
    monkeypatch.setattr(st, "collect_approvals", lambda found: {
        "always": {"hosts": ["pypi.org"], "tcp": []}, "run": {"hosts": [], "tcp": ["192.0.2.1:22"]},
        "not_carried": []})
    assert m.plan_json("work")["approvals"] == ["--allow-tcp 192.0.2.1:22", "--allow-host pypi.org"]


def test_y5_a_relay_asks_with_the_approvals_named_and_asks_nothing_when_there_are_none(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    argv, run, ran, got = _relay_rig(tmp_path, st, monkeypatch)

    def planned(approvals):
        def answer(host, words, timeout=120, **kw):
            if list(words)[:2] == ["session", "plan"]:
                return 0, json.dumps({"agent": "claude", "options": [], "approvals": approvals}), ""
            return run(host, words, timeout, **kw)
        return answer
    asked, said = [], []

    def ask(question):
        asked.append(question)
        return "y"
    assert st.relay(m, "far", "work", "near", grant=True, ask=ask, argv=argv,
                    run=planned(["--allow-host pypi.org", "--allow-host \x1b[2Jevil.example", 5]), out=said.append) == 0
    assert len(asked) == 1 and "--allow-host pypi.org" in asked[0] and "those it had" not in asked[0]
    assert "\x1b" not in asked[0], "a host's words are data"
    assert "--grant-approvals" in json.loads((tmp_path / "import-words").read_text())
    asked.clear()
    assert st.relay(m, "far", "work", "near", grant=True, ask=ask, argv=argv, run=planned([]), out=said.append) == 0
    assert asked == [] and "--grant-approvals" not in json.loads((tmp_path / "import-words").read_text())
    assert any("no network approvals" in line for line in said), said
    # a source that names none (an older sandbox-ai): asked as before
    assert st.relay(m, "far", "work", "near", grant=True, ask=ask, argv=argv, run=run, out=said.append) == 0
    assert len(asked) == 1 and "those it had" in asked[0]


# --- Y6: what is not carried of its approvals is said by a copy ----------------------------------------------------------------

def test_y6_a_copy_says_which_answers_are_asked_again_there(tmp_path, st):
    make_session(tmp_path)
    answer = json.dumps({"asked": [], "warnings": [], "not_carried": ["mcp: tool search (asked again there)",
                                                                      "\x1b[2Jx", 9]})
    host, lines = StreamHost(imported=(0, answer, "")), []
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lines.append) == 0
    text = "\n".join(lines)
    assert text.count("mcp: tool search (asked again there)") == 1 and "\x1b" not in text, text


# --- Y7: an older sandbox-ai on either host is updated in place, then the copy goes on ----------------------------------------

OLD_EXPORT_HELP = "Usage: sandbox-ai session export NAME OUT [--json]"
NEW_EXPORT_HELP = "Usage: sandbox-ai session export NAME OUT [--hold] [--json]"


def old_source(run, state):
    """RUN of a relay rig whose source "far" is on an older sandbox-ai until STATE["updated"]."""
    def answer(host, words, timeout=120, **kw):
        if list(words) == ["session", "export", "--help"]:
            return 0, NEW_EXPORT_HELP if state.get("updated") else OLD_EXPORT_HELP, ""
        return run(host, words, timeout=timeout, **kw)
    return answer


def updater(state, status=0):
    def run_command(command, *args, **kwargs):
        state.setdefault("commands", []).append(list(command))
        if status == 0:
            state["updated"] = True
        return status, []
    return run_command


def test_y7_an_older_source_is_updated_with_fix_and_the_relay_goes_on(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    argv, run, ran, got = _relay_rig(tmp_path, st, monkeypatch)
    state, said = {}, []
    status = st.relay(m, "far", "work", "near", move=True, fix=True, argv=argv, run=old_source(run, state),
                      out=said.append, update_hooks={"run_command": updater(state), "terminal": False})
    assert state["commands"] == [["sandbox-ai", "hosts", "update", "far"]]
    assert status == 0 and ("near", ["session", "resume", "work"]) in ran, said
    assert got.exists(), "the state was sent after the update"


def test_y7_on_a_terminal_it_is_asked_once_and_a_no_sends_nothing(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    argv, run, ran, got = _relay_rig(tmp_path, st, monkeypatch)
    state, said, asked = {}, [], []

    def read(prompt, answers=iter(["y"])):
        asked.append(prompt)
        return next(answers)
    assert st.relay(m, "far", "work", "near", argv=argv, run=old_source(run, state), out=said.append,
                    update_hooks={"run_command": updater(state), "terminal": True, "read": read}) == 0
    assert len(asked) == 1 and state["commands"] == [["sandbox-ai", "hosts", "update", "far"]]
    state, said = {}, []
    assert st.relay(m, "far", "work", "near", "second", argv=argv, run=old_source(run, state), out=said.append,
                    update_hooks={"run_command": updater(state), "terminal": True, "read": lambda prompt: "n"}) == 1
    assert "commands" not in state and "older and cannot send a session's state" in said[0]
    assert not any(words[:2] == ["session", "resume"] and words[2] == "second" for _, words in ran)


def test_y7_without_a_terminal_it_names_the_option_that_updates_it_and_an_update_that_fails_is_said(tmp_path, st,
                                                                                                     monkeypatch):
    make_session(tmp_path)
    argv, run, ran, got = _relay_rig(tmp_path, st, monkeypatch)
    state, said = {}, []
    assert st.relay(m, "far", "work", "near", argv=argv, run=old_source(run, state), out=said.append,
                    update_hooks={"run_command": updater(state), "terminal": False}) == 1
    text = "\n".join(said)
    assert "sandbox-ai hosts update far" in text and "--fix" in text and "commands" not in state and ran == []
    state, said = {}, []
    assert st.relay(m, "far", "work", "near", fix=True, argv=argv, run=old_source(run, state), out=said.append,
                    update_hooks={"run_command": updater(state, status=1), "terminal": False}) == 1
    assert state["commands"] and ran == [] and "sandbox-ai hosts update far" in "\n".join(said)


def test_y7_an_update_that_changed_nothing_does_not_loop(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    argv, run, ran, got = _relay_rig(tmp_path, st, monkeypatch)
    state, said = {}, []

    def no_change(command, *args, **kwargs):
        state.setdefault("commands", []).append(list(command))
        return 0, []
    assert st.relay(m, "far", "work", "near", fix=True, argv=argv, run=old_source(run, state), out=said.append,
                    update_hooks={"run_command": no_change, "terminal": False}) == 1
    assert len(state["commands"]) == 1 and "still" in "\n".join(said), said


def test_y7_an_older_target_is_updated_and_the_copy_goes_on(tmp_path, st):
    make_session(tmp_path)
    state, lines = {}, []
    host = StreamHost(probe=(0, HELP + " [--place]", ""))
    real = host.run

    def run(name, args, timeout=120, **kw):
        if list(args) == ["session", "import", "--help"] and not state.get("updated"):
            host.calls.append(list(args))
            return 2, "", "sandbox-ai session: error: argument COMMAND: invalid choice: 'import'"
        return real(name, args, timeout)
    assert st.transfer(m, "work", "ct1", fix=True, run=run, run_stream=host.run_stream, out=lines.append,
                       update_hooks={"run_command": updater(state), "terminal": False}) == 0
    assert state["commands"] == [["sandbox-ai", "hosts", "update", "ct1"]]
    assert ["session", "resume", "work"] in host.calls, lines
    # without --fix and without a terminal: the refusal names it, nothing is sent
    state, lines, host.calls[:] = {}, [], []
    assert st.transfer(m, "work", "ct1", run=run, run_stream=host.run_stream, out=lines.append,
                       update_hooks={"run_command": updater(state), "terminal": False}) == 1
    text = "\n".join(lines)
    assert "the sandbox-ai on ct1 is older and cannot take a session's state" in text and "--fix" in text
    assert "sandbox-ai hosts update ct1" in text and not [c for c in host.calls if c[:3] == ["session", "import", "-"]]


def test_y7_an_older_target_of_a_relay_is_updated_and_the_relay_runs_once_more(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    argv, run, ran, got = _relay_rig(tmp_path, st, monkeypatch)
    state, said = {}, []
    old = tmp_path / "old-receiver.py"
    old.write_text("import sys\nsys.stdin.buffer.read()\n"
                   "print(\"sandbox-ai session: error: argument COMMAND: invalid choice: 'import'\", file=sys.stderr)\n"
                   "sys.exit(2)\n")

    def argv_(host, words):
        if words[:2] == ["session", "import"] and not state.get("updated"):
            return [sys.executable, str(old)]
        return argv(host, words)
    assert st.relay(m, "far", "work", "near", move=True, fix=True, argv=argv_, run=run, out=said.append,
                    update_hooks={"run_command": updater(state), "terminal": False}) == 0, said
    assert state["commands"] == [["sandbox-ai", "hosts", "update", "near"]]
    assert ran == [("near", ["session", "resume", "work"]), ("far", ["session", "stop", "work"])], ran


def test_y7_a_target_of_the_last_release_is_offered_its_update_first_and_a_no_goes_on_as_it_is(tmp_path, st):
    """0.2.86 takes a session's state but knows no --place: its update is offered; declined, the copy goes on."""
    make_session(tmp_path)
    old_help = "usage: sandbox-ai session import [--progress {none,text,json}] [--expect-bytes N]"
    state, lines, asked = {}, [], []
    host = StreamHost(probe=(0, old_help, ""))

    def read(prompt):
        asked.append(prompt)
        return "n"
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lines.append,
                       update_hooks={"run_command": updater(state), "terminal": True, "read": read}) == 0
    assert len(asked) == 1 and "commands" not in state and ["session", "resume", "work"] in host.calls
    # a yes: updated, asked again, and the copy goes on with what it knows now
    host = StreamHost(probe=(0, old_help, ""))
    assert st.transfer(m, "work", "ct1", replace=True, run=host.run, run_stream=host.run_stream, out=lines.append,
                       update_hooks={"run_command": updater(state), "terminal": True, "read": lambda prompt: "y"}) == 0
    assert state["commands"] == [["sandbox-ai", "hosts", "update", "ct1"]]
    assert host.calls.count(["session", "import", "--help"]) == 2
    # no terminal: as before, nothing asked - and --fix alone never updates a host the copy works with
    for fix in (False, True):
        host, state = StreamHost(probe=(0, old_help, "")), {}
        assert st.transfer(m, "work", "ct1", replace=True, fix=fix, run=host.run, run_stream=host.run_stream,
                           out=lines.append, update_hooks={"run_command": updater(state), "terminal": False}) == 0
        assert "commands" not in state


# --- Y10: a file with holes stays one ------------------------------------------------------------------------------------

def test_y10_a_file_with_holes_does_not_fill_the_disk_there(tmp_path, st):
    """Live 2026-12-25: a 3 GiB disk image with nothing in it took 3 GiB at the target (and on the way back again)."""
    home, workspace = make_session(tmp_path)
    size = 96 << 20
    with open(workspace / "disk.img", "wb") as handle:
        handle.write(b"head")
        handle.seek(size // 2)
        handle.write(b"middle")
        handle.truncate(size)
    with open(workspace / "zeros.bin", "wb") as handle:
        handle.truncate(8 << 20)
    if (workspace / "disk.img").stat().st_blocks * 512 > size // 4:
        pytest.skip("this file system keeps no holes")
    _, out = export(st, tmp_path, with_workspace=True)
    there = tmp_path / "there" / "proj"
    st.import_archive(m, out, "copy", [f"{workspace}={there}"], yes=True)
    image = there / "disk.img"
    assert image.stat().st_size == size and (there / "zeros.bin").stat().st_size == 8 << 20
    with open(image, "rb") as handle:
        assert handle.read(8) == b"head\0\0\0\0"
        handle.seek(size // 2)
        assert handle.read(6) == b"middle"
        handle.seek(size - 4)
        assert handle.read() == b"\0\0\0\0"
    assert image.stat().st_blocks * 512 < size // 4, "its holes are holes there too"
    assert (there / "zeros.bin").stat().st_blocks * 512 < 1 << 20


# --- Y14: a disk too small names what gives it room -------------------------------------------------------------------

def test_y14_a_workspace_that_does_not_fit_names_the_option_that_gives_it_another_place(tmp_path, st, monkeypatch):
    """Live 2026-12-25: "... do not fit there" and nothing else, although another folder was all it needed."""
    home, workspace = make_session(tmp_path)
    put(workspace, "big.bin", "x" * 4096)
    _, out = export(st, tmp_path, with_workspace=True)
    guard = st.module("transfer_guard")
    there = tmp_path / "small" / "proj"
    monkeypatch.setattr(guard, "device", lambda path: 1 if str(path).startswith(str(tmp_path / "small")) else 2)
    monkeypatch.setattr(guard, "free_bytes", lambda path: 100 if str(path).startswith(str(tmp_path / "small"))
                        else 1 << 40)
    with pytest.raises(guard.NoSpace) as refused:
        st.import_archive(m, out, "copy", [f"{workspace}={there}"], yes=True)
    text = str(refused.value)
    assert "its workspace's files do not fit there" in text and f"--map {workspace}=FOLDER" in text, text
    assert not there.exists()


def test_y14_a_disk_that_fills_while_it_is_read_says_what_did_not_fit_and_what_leaves_it_out(tmp_path, st,
                                                                                               monkeypatch):
    """Live 2026-12-25: "the disk of .../.import-... is too full to take it (keeps 512.0 MiB free)": not what, not how
    much, and not that it was a checkpoint of the workspace, which --no-checkpoints leaves out."""
    home, workspace = make_session(tmp_path)
    put(home, ".claude/big.jsonl", "x" * 5000)
    _, out = export(st, tmp_path)
    monkeypatch.setattr(st, "SPACE_STEP", 1000)
    monkeypatch.setattr(st, "free_bytes", lambda path: 1 << 20)
    with pytest.raises(ValueError) as refused:
        st.import_archive(m, out, "copy", yes=True)
    text = str(refused.value)
    assert "is too full for" in text and "1.0 MiB is free" in text and "512.0 MiB" in text, text
    assert "free space there" in text, text


# --- Y15: a secret sent to a host whose store is locked ------------------------------------------------------------------

def test_y15_secrets_send_to_a_locked_host_unlocks_it_there_and_sends_again(tmp_path, monkeypatch):
    """Review 2's note: `secrets send NAME HOST` (the command a copy names for a missing secret) ended with that host's
    "the secrets are locked" and a command for it; a relayed send (--from) already asked the password in place."""
    import importlib.util
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    spec = importlib.util.spec_from_file_location("secret_store_for_y15", Path(st_root()) / "secret_store.py")
    ss = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ss)
    monkeypatch.setattr(ss, "get", lambda name: "fake-value")
    state = {"locked": True, "sets": 0, "ran": []}

    class Hosts:
        LOCAL = "local"

        @staticmethod
        def load():
            return {"box": {}}

        @staticmethod
        def argv(host, args, tty=False):
            return ["ssh", host, *args]

        @staticmethod
        def run(host, args, input=None, timeout=None):
            if args[:2] == ["secrets", "list"]:
                return 0, "NAME STORE\n", ""
            state["sets"] += 1
            return (1, "", f"sandbox-ai secrets: {ss.locked_text()}\n") if state["locked"] else (0, "api kept\n", "")

    def typed_there(command, **_kw):
        state["ran"].append(command[2:])
        state["locked"] = False
        return 0
    with pytest.raises(ss.Locked, match="on box: .*sandbox-ai hosts run box -- secrets unlock.* - api was not sent"):
        ss.send("api", "box", print, yes=True, hosts=Hosts, terminal=False)
    said = []
    assert ss.send("api", "box", said.append, yes=True, hosts=Hosts, terminal=True, call=typed_there) == 0
    assert state["ran"] == [["secrets", "unlock"]] and state["sets"] == 3 and said[0].startswith("api sent to box")
    assert "fake-value" not in " ".join(said)


def st_root():
    return Path(__file__).resolve().parent.parent / "sandbox"


# --- Y16: a paused session's sandbox is not waited for -------------------------------------------------------------------

def test_y16_a_paused_sessions_frozen_sandbox_is_not_asked_for_its_answers(tmp_path, st, monkeypatch):
    """Live 2026-12-25: the copy of a paused session stood still for minutes: its frozen sandbox was asked what the
    run had answered, and the question waited for its timeout."""
    make_session(tmp_path)
    asked = []
    monkeypatch.setattr(st.module("starts"), "find", lambda ident: {"run": "run1"})
    monkeypatch.setattr(st.module("net"), "running", lambda: {"run1": {"run": "run1"}})
    monkeypatch.setattr(st.module("net"), "given", lambda record: {"hosts": ["pypi.org"], "tcp": []})
    monkeypatch.setattr(st.module("approvals"), "decided", lambda record: asked.append(record) or {"decided": []})
    found = {"id": "session:work", "state": "paused", "workspace": None}
    result = st.collect_approvals(found)
    assert asked == [], "a frozen sandbox answers nothing"
    assert result["run"]["hosts"] == ["pypi.org"], "what was given to the run is read from this machine's files"
    assert any("paused" in line for line in result["not_carried"]), result
    st.collect_approvals({**found, "state": "running"})
    assert len(asked) == 1
