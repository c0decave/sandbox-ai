"""Performance + RAM round 0.2.92 (sandbox) p1: what sandbox-ai itself runs inside the sandbox again and again.

1. The entry points of the sandbox's tmux windows - the agent's confinement (`--internal-confine-agent`: every agent's
   start, a companion's and a restart's, on the way to the agent), the shell window's exclusive terminal, the agent's
   exit and the session's end - ran all of runtime.py's parts, which a sandbox compiles from their source at every
   start: ~330 ms of CPU and ~35 MiB each (Python 3.11, measured 2026-12-31). They now run part 0 and the last part
   (runtime_23_windows_landlock.py: Landlock and the windows, moved out of parts 4 and 15 unchanged) alone: ~60 ms,
   ~22.5 MiB, the same output and exit status.
2. The agents' hook (`agent_helpers.py --internal-hook`, twice per tool call while rules hold) and Git's credential
   helper imported pathlib (with urllib.parse and ipaddress): 5 of ~33 ms of CPU and ~1 MiB of every call. The paths
   of agent_helpers.py are strings; runtime.py keeps them as Path objects.

Counts and structure, never a timing."""
import ast
import builtins
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import symtable
import sys

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox"
spec = importlib.util.spec_from_file_location("sandbox_runtime_perf_092_sandbox_p1", SANDBOX / "runtime.py")
rt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rt)

WINDOWS = "runtime_23_windows_landlock.py"
CALL = {"tool_name": "Bash", "tool_input": {"command": "ls"}, "cwd": "/work"}


def run(script, *args, stdin=b"", env=None):
    return subprocess.run([sys.executable, "-I", "-S", str(script), *args], input=stdin, capture_output=True,
                          timeout=60, env=env)


def windows_folder(tmp_path):
    """runtime.py beside its two small modules, part 0 and the windows' part only (no other part to read)."""
    folder = tmp_path / "windows"
    folder.mkdir()
    for name in ("runtime.py", "agent_helpers.py", "mcp_bridge.py", rt.PARTS[0], WINDOWS):
        shutil.copy(SANDBOX / name, folder / name)
    return folder


def test_the_windows_entry_points_are_those_of_the_last_part():
    assert rt.PARTS[-1] == WINDOWS
    assert rt.WINDOW_ENTRIES == (rt.AGENT_CONFINE, rt.EXCLUSIVE_TTY, rt.AGENT_EXIT_ARG, rt.RECORD_END)
    assert not set(rt.WINDOW_ENTRIES) & set(rt.TERMINAL_ENTRIES)
    # what the session's script and its windows run (tmux_command) names them through runtime.py, as before
    script = " ".join(rt.tmux_command(["codex"], detached=True, sealed=(3, 4), confine=True, exclusive=True))
    for entry in rt.WINDOW_ENTRIES:
        assert f"/sandbox/runtime.py {entry}" in script, entry


def test_the_windows_entry_points_run_from_part_0_and_the_last_part_alone(tmp_path):
    """Each of them from a folder without parts 1 to 22 does what it does from all parts: same output, same status."""
    folder = windows_folder(tmp_path)
    cases = [
        ("--internal-agent-exit", "3", "1700000000", str(tmp_path / "{}-exit")),
        ("--internal-agent-exit", "x", "1700000000", str(tmp_path / "{}-bad")),
        ("--internal-confine-agent", "--", sys.executable, "-I", "-S", "-c", "print('agent')"),
        ("--internal-confine-agent",),
        ("--internal-confine-agent", "--from-config", str(tmp_path / "none.json"), "agent"),
        ("--internal-exclusive-tty", "--", sys.executable, "-I", "-S", "-c", "print('shell')"),
        ("--internal-exclusive-tty", "--", str(tmp_path / "no-such-program")),
    ]
    for case in cases:
        found = []
        for where, script in (("alone", folder / "runtime.py"), ("all", SANDBOX / "runtime.py")):
            done = run(script, *(word.format(where) for word in case))
            found.append((done.returncode, done.stdout, done.stderr.replace(str(script).encode(), b"RUNTIME")))
        assert found[0] == found[1], case
        assert b"runtime_01" not in found[0][2] and b"Traceback" not in found[0][2], case
    assert (tmp_path / "alone-exit").read_text() == (tmp_path / "all-exit").read_text() == "3 1700000000"
    for where in ("alone", "all"):
        done = run(folder / "runtime.py" if where == "alone" else SANDBOX / "runtime.py", "--internal-record-end",
                   "1690000000", str(tmp_path / f"{where}-exit"), str(tmp_path / f"{where}-ended"))
        assert (done.returncode, done.stdout) == (0, b"3 10000000\n")
        assert json.loads((tmp_path / f"{where}-ended").read_text()) == {"status": 3, "seconds": 10000000}
    # every other entry point still needs all the parts
    other = run(folder / "runtime.py", "--internal-bootstrap")  # (the control client: part 0 alone since p2)
    assert other.returncode != 0 and rt.PARTS[1].encode() in other.stderr


def own_names(source):
    names = set()
    for node in ast.parse(source).body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names |= {(alias.asname or alias.name).split(".")[0] for alias in node.names}
        else:
            names |= {name.id for name in ast.walk(node) if isinstance(name, ast.Name) and isinstance(name.ctx, ast.Store)}
    return names


def test_the_windows_part_needs_nothing_of_parts_1_to_22_for_those_entry_points():
    """At load time it uses runtime.py's own names (up to its PARTS), part 0's and its own; what the four entry
    points call - all the way down - as well. (exclusive_shell and confined_agent, which tmux_command calls in the
    supervisor, may name SUPERVISOR_PYTHON of part 4: they never run in a window.)"""
    header = (SANDBOX / "runtime.py").read_text().split("\nPARTS = (", 1)[0]
    source = (SANDBOX / WINDOWS).read_text()
    known = set(dir(builtins)) | {"__file__", "__name__"} | own_names(header) | own_names(
        (SANDBOX / rt.PARTS[0]).read_text()) | own_names(source)
    table = symtable.symtable(source, WINDOWS, "exec")
    loaded = {symbol.get_name() for symbol in table.get_symbols() if symbol.is_referenced()}
    functions = {child.get_name(): child for child in table.get_children()}

    def used(child):
        found = {symbol.get_name() for symbol in child.get_symbols() if symbol.is_global()}
        for grandchild in child.get_children():
            found |= used(grandchild)
        return found
    needed, pending = set(), ["agent_window_confine", "exclusive_window", "write_agent_exit", "record_end"]
    while pending:
        name = pending.pop()
        if name not in needed:
            needed.add(name)
            pending += sorted(used(functions[name]) & set(functions)) if name in functions else []
    names = loaded | {name for function in needed if function in functions for name in used(functions[function])}
    assert not names - known, sorted(names - known)


def test_the_agents_hook_loads_no_pathlib(tmp_path):
    """agent_helpers.py as the agents start it for every tool call (twice) and Git for every login: the standard
    library's json and socket, no pathlib (and so no urllib.parse, no ipaddress)."""
    lone = tmp_path / "lone"
    lone.mkdir()
    # (its sockets and the logins' file in TMP_PATH: never the supervisor or the logins of a sandbox the tests run in)
    text = (SANDBOX / "agent_helpers.py").read_text()
    for path in ('"/run/sandbox-hooks"', '"/sandbox/session/git-tokens.json"'):
        assert text.count(path) == 1
        text = text.replace(path, repr(str(tmp_path / path.strip('"').replace("/", "-"))))
    (lone / "agent_helpers.py").write_text(text)
    for args, stdin in ((("--internal-hook", "claude", "PostToolUse"), json.dumps(CALL).encode()),
                        (("--internal-hook", "claude", "PreToolUse"), json.dumps(CALL).encode()),
                        (("--internal-git-credential", "get"), b"protocol=https\nhost=example.org\n\n")):
        done = subprocess.run([sys.executable, "-I", "-S", "-X", "importtime", str(lone / "agent_helpers.py"), *args],
                              input=stdin, capture_output=True, timeout=60)
        imported = {line.rsplit("|", 1)[-1].strip() for line in done.stderr.decode().splitlines()
                    if line.startswith("import time:")}
        assert "json" in imported and "socket" in imported, args  # (it measured what it ran)
        assert not imported & {"pathlib", "urllib.parse", "ipaddress"}, (args, imported & {"pathlib", "ipaddress"})


def test_the_paths_are_strings_in_the_helpers_and_path_objects_in_runtime_py():
    helpers = rt.AGENT_HELPERS
    for name in ("HOOK_DIR", "HOOK_SOCKET", "PRECHECK_DIR", "PRECHECK_SOCKET", "GIT_TOKENS"):
        assert isinstance(getattr(helpers, name), str), name
        assert isinstance(getattr(rt, name), Path) and str(getattr(rt, name)) == getattr(helpers, name), name
    assert rt.HOOK_SOCKET == Path("/run/sandbox-hooks/decide.sock")
    assert rt.PRECHECK_SOCKET == Path("/run/sandbox-privacy/check.sock")
    assert rt.GIT_TOKENS == Path("/sandbox/session/git-tokens.json")
    assert os.path.dirname(helpers.HOOK_SOCKET) == helpers.HOOK_DIR
