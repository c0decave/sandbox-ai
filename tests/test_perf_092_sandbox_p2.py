"""Performance + RAM round 0.2.92 (sandbox) p2: what sandbox-ai runs inside the sandbox, after p1.

1. `--internal-guard` (inside Firejail, before the agent, at every start), `--untrusted` (a command of the sandbox
   confined by Landlock, as often as the agent runs one) and `--internal-control-client` (macOS: `podman exec` runs it
   for every `sandbox-ai net`, mode, approvals, spend ... of a run) ran all of runtime.py's parts, which a sandbox
   compiles from their source at every start: ~300 ms of CPU and ~35 MiB each (Python 3.11, measured 2027-01-01).
   The guard now runs parts 0 to 4 and the last (~110 ms, 28 MiB), --untrusted part 0 and the last (its code moved
   there unchanged beside the Landlock it uses: ~60 ms, 21 MiB), the control client part 0 alone (moved there with its
   five constants: ~50 ms, 21 MiB) - the same output and exit status. None of them, nor the terminal's and the
   windows' entry points, preloads ssl any more (6 ms, 1 MiB): they never open TLS.
2. The agents' hook (twice per tool call while rules hold) took sha256 from hashlib, which loads OpenSSL: ~2.5 ms of
   CPU and ~3 MiB of every PreToolUse. It takes the interpreter's built-in one: the same digest.

Counts and structure, never a timing."""
import ast
import builtins
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import symtable
import sys
import threading

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox"
spec = importlib.util.spec_from_file_location("sandbox_runtime_perf_092_sandbox_p2", SANDBOX / "runtime.py")
rt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rt)

HEADER = (SANDBOX / "runtime.py").read_text().split("\nPARTS = (", 1)[0]
# entry point -> (the function it calls, the indices of the parts it runs)
SUBSETS = {"--internal-control-client": ("control_client", (0,)),
           "--untrusted": ("untrusted", (0, len(rt.PARTS) - 1)),
           "--internal-guard": ("inner_guard", (*range(rt.GUARD_PARTS), len(rt.PARTS) - 1))}


def run(script, *args, stdin=b"", env=None, importtime=False):
    return subprocess.run([sys.executable, "-I", "-S", *(["-X", "importtime"] if importtime else []), str(script),
                           *args], input=stdin, capture_output=True, timeout=60, env=env)


def imported(done):
    return {line.rsplit("|", 1)[-1].strip() for line in done.stderr.decode().splitlines()
            if line.startswith("import time:")}


def folder_of(tmp_path, where, indices, replace=()):
    """runtime.py beside its two small modules and the parts INDICES only; REPLACE: (old, new) in every file copied."""
    folder = tmp_path / where
    folder.mkdir()
    for name in ("runtime.py", "agent_helpers.py", "mcp_bridge.py", *(rt.PARTS[i] for i in indices)):
        text = (SANDBOX / name).read_text()
        for old, new in replace:
            text = text.replace(old, new)
        (folder / name).write_text(text)
    return folder


def same(found, folders):
    """FOUND: [(status, stdout, stderr)] of the folders - equal once their paths are taken out."""
    cleaned = [(status, out.replace(str(folder).encode(), b"F"), err.replace(str(folder).encode(), b"F"))
               for (status, out, err), folder in zip(found, folders)]
    assert cleaned[0] == cleaned[1], cleaned
    assert b"Traceback" not in cleaned[0][2] and b"NameError" not in cleaned[0][2], cleaned[0]
    return cleaned[0]


# --- the structure ----------------------------------------------------------------------------------------------------

def test_the_entry_points_of_a_few_parts_are_named_and_apart():
    assert "--internal-control-client" in rt.TERMINAL_ENTRIES
    assert rt.UNTRUSTED_ENTRIES == ("--untrusted",) and rt.GUARD_ENTRIES == ("--internal-guard",)
    assert rt.GUARD_PARTS == 5 and rt.PARTS[rt.GUARD_PARTS - 1] == "runtime_04_proxy_memory_tls.py"
    groups = (rt.TERMINAL_ENTRIES, rt.WINDOW_ENTRIES, rt.UNTRUSTED_ENTRIES, rt.GUARD_ENTRIES)
    names = [name for group in groups for name in group]
    assert len(names) == len(set(names))
    assert "--internal-bootstrap" not in names and "--internal-proxy" not in names  # (those need every part)
    # the moved code is where the entry points' parts are
    parts = {name: next(part for part in rt.PARTS if f"\ndef {name}(" in (SANDBOX / part).read_text())
             for name in ("control_client", "untrusted", "untrusted_plan", "inner_guard", "own_filter")}
    assert parts["control_client"] == rt.PARTS[0]
    assert parts["untrusted"] == parts["untrusted_plan"] == rt.PARTS[-1]
    assert rt.PARTS.index(parts["inner_guard"]) < rt.GUARD_PARTS and rt.PARTS.index(parts["own_filter"]) < 5


def top_names(node):
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return {node.name}
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        return {(alias.asname or alias.name).split(".")[0] for alias in node.names}
    return {name.id for name in ast.walk(node) if isinstance(name, ast.Name) and isinstance(name.ctx, ast.Store)} | {
        handler.name for handler in ast.walk(node) if isinstance(handler, ast.ExceptHandler) and handler.name}


def source_of(name):
    return HEADER if name == "runtime.py" else (SANDBOX / name).read_text()


def globals_used(table):
    found = {symbol.get_name() for symbol in table.get_symbols() if symbol.is_global()}
    for child in table.get_children():
        found |= globals_used(child)
    return found


def test_each_entry_point_needs_nothing_of_the_parts_it_leaves_out():
    """For each of SUBSETS: every name its parts use at load time is defined before (runtime.py's header, an earlier
    part of it, the part itself); what the entry point calls - all the way down, and what the parts call at load
    time - is defined in its parts, and no part left out defines it again (the one that runs with all parts would be
    another) or changes it at load time."""
    files = ["runtime.py", *rt.PARTS]
    defined = {name: set().union(*(top_names(node) for node in ast.parse(source_of(name)).body)) for name in files}
    tables = {name: symtable.symtable(source_of(name), name, "exec") for name in files}
    last = {}
    for name in files:
        for found in defined[name]:
            last[found] = name
    modules = set(dir(builtins)) | {found for name in files for node in ast.parse(source_of(name)).body
                                    if isinstance(node, (ast.Import, ast.ImportFrom)) for found in top_names(node)}
    for entry, (function, indices) in SUBSETS.items():
        included = ["runtime.py", *(rt.PARTS[i] for i in indices)]
        known = set(dir(builtins)) | {"__file__", "__name__"}
        for name in included:
            known |= defined[name]
            loaded = {symbol.get_name() for symbol in tables[name].get_symbols() if symbol.is_referenced()}
            assert not loaded - known, (entry, name, sorted(loaded - known))
        functions = {}
        for name in included:
            for child in tables[name].get_children():
                functions.setdefault(child.get_name(), []).append(child)
        needed, pending = set(), [function]
        for name in included:
            pending += sorted({symbol.get_name() for symbol in tables[name].get_symbols() if symbol.is_referenced()}
                              & set(functions))
        while pending:
            name = pending.pop()
            if name not in needed:
                needed.add(name)
                for child in functions.get(name, ()):
                    pending += sorted(globals_used(child))
        assert function in needed and len(needed) > 20, entry  # (it measured what the entry point runs)
        assert not needed - known, (entry, sorted(needed - known))
        assert not {name for name in needed if last.get(name, "runtime.py") not in included}, entry
        for name in files:
            if name in included:
                continue
            for node in ast.parse(source_of(name)).body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Import, ast.ImportFrom)):
                    continue
                for sub in ast.walk(node):
                    target = None
                    if isinstance(sub, (ast.Attribute, ast.Subscript)) and isinstance(sub.ctx, (ast.Store, ast.Del)):
                        target = sub
                    elif isinstance(sub, ast.Call) and isinstance(sub.func, ast.Attribute):
                        target = sub.func
                    elif isinstance(sub, ast.Call) and isinstance(sub.func, ast.Name) and sub.func.id == "setattr":
                        target = sub.args[0] if sub.args else None
                    while isinstance(target, (ast.Attribute, ast.Subscript, ast.Call)):
                        target = target.func if isinstance(target, ast.Call) else target.value
                    if isinstance(target, ast.Name) and target.id in needed and target.id not in modules \
                            and target.id not in defined[name]:
                        raise AssertionError((entry, name, node.lineno, target.id))


# --- the same output from the parts alone -----------------------------------------------------------------------------

def test_the_control_client_from_part_0_alone_answers_as_from_all_parts(tmp_path):
    vm, own = tmp_path / "vm", tmp_path / "own"
    replace = (('Path("/run/sandbox-control")', repr(str(vm)).join(("Path(", ")"))),
               ('Path("/sandbox/control")', repr(str(own)).join(("Path(", ")"))))
    folders = [folder_of(tmp_path, "alone", (0,), replace),
               folder_of(tmp_path, "all", range(len(rt.PARTS)), replace)]
    # no socket (a start coming up), a line too long or without its end, then a supervisor that answers
    for stdin in (b'{"op": "status"}\n', b'{"op": "status"}', b"x" * (rt.CONTROL_LIMIT + 2)):
        result = same([astuple(run(folder / "runtime.py", "--internal-control-client", stdin=stdin))
                       for folder in folders], folders)
        assert result[0] == (rt.CONTROL_NOT_UP if stdin.endswith(b"\n") else 2)
    own.mkdir()
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(str(own / "control.sock"))
    server.listen(4)
    heard = []

    def answer():
        for _ in folders:
            connection, _ = server.accept()
            with connection:
                heard.append(connection.makefile("rb").readline())
                connection.sendall(b'{"ok": true, "answer": 1}\n')
    thread = threading.Thread(target=answer, daemon=True)
    thread.start()
    try:
        result = same([astuple(run(folder / "runtime.py", "--internal-control-client", stdin=b'{"op": "x"}\n'))
                       for folder in folders], folders)
    finally:
        thread.join(10)
        server.close()
    assert result == (0, b'{"ok": true, "answer": 1}\n', b"") and heard == [b'{"op": "x"}\n'] * 2


def astuple(done):
    return done.returncode, done.stdout, done.stderr


def test_untrusted_from_part_0_and_the_last_alone_does_as_from_all_parts(tmp_path):
    home = tmp_path / "home"
    (home / ".codex").mkdir(parents=True)
    (home / ".codex" / "auth.json").write_text("{}")
    (home / "api-key.txt").write_text("k")
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"secret_names": ["MY_SECRET"]}))
    replace = (('SESSION_CONFIG = Path("/sandbox/session/config.json")', f"SESSION_CONFIG = Path({str(config)!r})"),)
    folders = [folder_of(tmp_path, "alone", (0, len(rt.PARTS) - 1), replace),
               folder_of(tmp_path, "all", range(len(rt.PARTS)), replace)]
    env = {"HOME": str(home), "PATH": os.environ.get("PATH", "/usr/bin:/bin"), "MY_SECRET": "s", "OTHER": "o",
           "TMUX": "x"}
    shell = f'echo "$OTHER${{MY_SECRET-}}${{TMUX-}}"; cat {home}/.codex/auth.json >/dev/null 2>&1 && echo read || ' \
        "echo unread"
    cases = [("--check",), ("--bogus",), (), ("--", "sh", "-c", shell), ("--", str(tmp_path / "no-such-program"))]
    for case in cases:
        result = same([astuple(run(folder / "runtime.py", "--untrusted", *case, env=env)) for folder in folders],
                      folders)
        if case == ("--check",) and result[0] == 0:
            assert str(home / ".codex") in json.loads(result[1])["protected"]
    # (where this kernel has Landlock, the command ran without the secret and TMUX and did not read the login)
    done = run(folders[0] / "runtime.py", "--untrusted", *cases[3], env=env)
    assert done.returncode in (0, 126) and (done.returncode == 126 or done.stdout == b"o\nunread\n"), done


def test_the_guard_from_parts_0_to_4_and_the_last_alone_does_as_from_all_parts(tmp_path):
    """The guard's checks, its filter and the command it starts: the same from its parts as from all (where this runs
    outside Firejail, verify_inner refuses - the same words from both)."""
    config = tmp_path / "config.json"
    replace = (('SESSION_CONFIG = Path("/sandbox/session/config.json")', f"SESSION_CONFIG = Path({str(config)!r})"),)
    indices = (*range(rt.GUARD_PARTS), len(rt.PARTS) - 1)
    folders = [folder_of(tmp_path, "alone", indices, replace),
               folder_of(tmp_path, "all", range(len(rt.PARTS)), replace)]
    show = "import os; print(os.getcwd()); print(open('/proc/self/status').read().count('Seccomp_filters')); " \
           "print(sorted(k for k in os.environ if k == 'GUARDED'))"
    for cfg, before in (({"probe": True}, {"mnt": "a", "pid": "b"}),
                        ({"probe": False, "env": {"GUARDED": "1"}, "tmux": None,
                          "command": [sys.executable, "-I", "-S", "-c", show]}, {"mnt": "a", "pid": "b"})):
        config.write_text(json.dumps(cfg))
        found = []
        for folder in folders:
            done = run(folder / "runtime.py", "--internal-guard", json.dumps(before))
            found.append(astuple(done))
        same(found, folders)
    config.write_text(json.dumps({"probe": True}))
    same([astuple(run(folder / "runtime.py", "--internal-guard", "not json")) for folder in folders], folders)


# --- what they load ---------------------------------------------------------------------------------------------------

def test_the_entry_points_of_a_few_parts_load_no_ssl_the_others_do(tmp_path):
    few = [("--internal-control-client",), ("--untrusted", "--bogus"), ("--internal-guard", "not json"),
           ("--internal-attach-probe", str(tmp_path / "none.sock")), ("--internal-agent-exit", "x", "1", "y")]
    for args in few:
        done = run(SANDBOX / "runtime.py", *args, stdin=b"x", importtime=True)
        loaded = imported(done)
        assert "json" in loaded and not loaded & {"ssl", "_ssl"}, (args, loaded & {"ssl", "_ssl"})
    done = run(SANDBOX / "runtime.py", "--no-such-entry", importtime=True)
    assert done.returncode == 2 and "ssl" in imported(done)  # (every part, as the supervisor and the proxy load them)


def hook_folder(tmp_path):
    """agent_helpers.py with its sockets in TMP_PATH (never the supervisor of a sandbox the tests run in)."""
    lone = tmp_path / "lone"
    lone.mkdir()
    text = (SANDBOX / "agent_helpers.py").read_text()
    assert text.count('"/run/sandbox-hooks"') == 1
    (lone / "agent_helpers.py").write_text(text.replace('"/run/sandbox-hooks"', repr(str(tmp_path / "hooks"))))
    (tmp_path / "hooks").mkdir()
    return lone / "agent_helpers.py"


def test_the_pre_tool_use_hook_loads_no_openssl_and_sends_the_same_digest(tmp_path):
    script = hook_folder(tmp_path)
    call = {"tool_name": "Bash", "tool_input": {"command": "ls -la \u00e9", "n": [1, 2.5, None]}, "cwd": "/work"}
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(str(tmp_path / "hooks" / "decide.sock"))
    server.listen(4)
    heard = []

    def answer():
        for _ in range(2):
            connection, _ = server.accept()
            with connection:
                heard.append(json.loads(connection.makefile("rb").readline()))
                connection.sendall(b'{"decision": "allow"}\n')
    thread = threading.Thread(target=answer, daemon=True)
    thread.start()
    try:
        for event in ("PreToolUse", "PostToolUse"):
            done = run(script, "--internal-hook", "claude", event, stdin=json.dumps(call).encode(), importtime=True)
            assert done.returncode == 0, done.stderr[-500:]
            loaded = imported(done)
            assert "json" in loaded and "socket" in loaded, event
            assert not loaded & {"hashlib", "_hashlib", "ssl", "_ssl"}, (event, loaded & {"hashlib", "_hashlib"})
    finally:
        thread.join(10)
        server.close()
    expected = hashlib.sha256(json.dumps(call["tool_input"], ensure_ascii=True, default=repr).encode()).hexdigest()
    assert heard[0]["input_digest"] == expected and "input_digest" not in heard[1]


def test_sha256(monkeypatch):
    """The hook's sha256: happy - the interpreter's built-in one, hashlib's digest; sad - no _sha256 (Python 3.12 on):
    _sha2's; edge - no built-in one at all (a build for FIPS): hashlib's."""
    helpers = rt.AGENT_HELPERS
    data = b"sandbox-ai \xff" * 100
    assert helpers.sha256()(data).hexdigest() == hashlib.sha256(data).hexdigest()
    real_import = builtins.__import__

    def without(*names):
        def fake(name, *args, **kwargs):
            if name in names:
                raise ImportError(name)
            return real_import(name, *args, **kwargs)
        return fake
    monkeypatch.setattr(builtins, "__import__", without("_sha256"))
    assert helpers.sha256()(data).hexdigest() == hashlib.sha256(data).hexdigest()
    monkeypatch.setattr(builtins, "__import__", without("_sha256", "_sha2"))
    assert helpers.sha256() is hashlib.sha256
