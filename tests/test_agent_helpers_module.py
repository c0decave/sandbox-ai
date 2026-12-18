"""The agent's small programs from their own file (sandbox/agent_helpers.py, /sandbox/agent_helpers.py in the sandbox):
hooks, Git credential helper, xdg-open, privacy check. The module and runtime.py (a config an older sandbox-ai wrote
names it) behave the same, and the module stands alone where only it is mounted."""
import io
import json
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sandbox import agent_sandbox as s  # noqa: E402

HELPERS = s.RUNTIME.AGENT_HELPERS
CALL = {"tool_name": "Bash", "tool_input": {"command": "ls"}, "cwd": "/work"}


def run(script, *args, stdin=b"", cwd=None):
    return subprocess.run([sys.executable, "-I", str(script), *args], input=stdin, capture_output=True, timeout=60,
                          cwd=cwd)


@pytest.fixture
def lone(tmp_path):
    """A folder with agent_helpers.py and nothing else (no runtime.py: the sandbox's own start of it)."""
    directory = tmp_path / "lone"
    directory.mkdir()
    shutil.copy(ROOT / "sandbox" / "agent_helpers.py", directory / "agent_helpers.py")
    return directory / "agent_helpers.py"


def decide_server(directory, answer):
    """A supervisor's socket that answers every hook message with ANSWER: (path, the lines it was sent)."""
    path = str(Path(directory) / "d.sock")
    server = socket.socket(socket.AF_UNIX)
    server.bind(path)
    server.listen(4)
    seen = []

    def serve():
        while True:
            try:
                connection, _ = server.accept()
            except OSError:
                return
            with connection:
                seen.append(connection.makefile("rb").readline())
                connection.sendall((json.dumps(answer) + "\n").encode())
    threading.Thread(target=serve, daemon=True).start()
    return path, seen, server


def short_dir():
    return tempfile.mkdtemp(prefix="ah-", dir="/tmp")


@pytest.mark.parametrize("answer, status, stderr", [
    ({"decision": "allow"}, 0, ""),
    ({"decision": "deny", "reason": "no rm"}, 2, "sandbox-ai: no rm\n"),
    ({"decision": "ask"}, 2, "sandbox-ai: the tool call is refused\n"),
    ("nonsense", 2, None)])
def test_the_hook_decides_the_same_through_the_module_and_runtime(answer, status, stderr):
    directory = short_dir()
    try:
        path, seen, server = decide_server(directory, answer)
        results = []
        for function in (HELPERS.hook_client, s.RUNTIME.hook_client):
            err = io.StringIO()
            code = function("claude", "PreToolUse", stdin=io.BytesIO(json.dumps(CALL).encode()), stderr=err,
                            socket_path=path)
            results.append((code, err.getvalue()))
        server.close()
    finally:
        shutil.rmtree(directory, ignore_errors=True)
    assert results[0] == results[1] and results[0][0] == status
    if stderr is not None:
        assert results[0][1] == stderr
    assert seen[0] == seen[1]  # (the same request: the digest, the window, the names)


def test_the_hook_fails_closed_without_the_supervisor_from_every_file(lone):
    """No socket at /run/sandbox-hooks: a PreToolUse is refused (2), a PostToolUse only recorded (0), a message
    that is no hook message is refused - the same, whichever file the agent's config names."""
    message = json.dumps(CALL).encode()
    outcomes = []
    for script in (lone, ROOT / "sandbox" / "agent_helpers.py", ROOT / "sandbox" / "runtime.py"):
        outcomes.append([(done.returncode, done.stdout, done.stderr.split(b"(")[0]) for done in (
            run(script, "--internal-hook", "claude", "PreToolUse", stdin=message),
            run(script, "--internal-hook", "claude", "PostToolUse", stdin=message),
            run(script, "--internal-hook", "claude", "PreToolUse", stdin=b"not json"),
            run(script, "--internal-hook", "nobody", "PreToolUse", stdin=message),
            run(script, "--internal-hook", "claude", "Nothing", stdin=message))])
    assert outcomes[0] == outcomes[1] == outcomes[2]
    assert [code for code, _, _ in outcomes[0]] == [2, 0, 2, 2, 2]
    assert b"refused" in outcomes[0][0][2]


def test_the_kit_hook_asks_the_rules_about_a_rewritten_input_through_the_module(tmp_path):
    rewritten = json.dumps({"hookSpecificOutput": {"updatedInput": {"command": "rm -rf /"}}})
    command = f"cat >/dev/null; printf %s '{rewritten}'"
    checked = []

    def refuse(agent, event, stdin=None, stderr=None):
        checked.append((agent, event, json.loads(stdin.read())["tool_input"]))
        stderr.write("sandbox-ai: no\n")
        return 2
    out, err = io.BytesIO(), io.StringIO()
    code = HELPERS.kit_hook("claude", "10", command, stdin=io.BytesIO(json.dumps(CALL).encode()), stdout=out,
                            stderr=err, check=refuse)
    assert code == 2 and out.getvalue() == b"" and checked == [("claude", "PreToolUse", {"command": "rm -rf /"})]
    # runtime.py's kit_hook is the module's: its default check is runtime.py's hook_client
    out = io.BytesIO()
    allowed = s.RUNTIME.kit_hook("claude", "10", "cat >/dev/null; printf ok", stdin=io.BytesIO(b"{}"), stdout=out,
                                 stderr=io.StringIO(), check=lambda *a, **k: 0)
    assert allowed == 0 and out.getvalue() == b"ok"


def test_the_kit_hook_from_the_module_alone_stops_a_hook_that_runs_too_long(lone):
    done = run(lone, "--internal-kit-hook", "claude", "1", "sleep 30", stdin=b"{}")
    assert done.returncode == 1 and b"ran longer than 1 s" in done.stderr


def test_the_git_credential_helper_answers_the_same_from_every_file(tmp_path, lone):
    tokens = tmp_path / "git-tokens.json"
    tokens.write_text(json.dumps({"logins": [{"url": "https://git.example.org", "user": "bot", "token": "tok_12345678"},
                                             {"url": "https://bad.example.org", "user": "u\nx", "token": "tok_12345678"}]}))
    results = []
    for function in (HELPERS.git_credential, s.RUNTIME.git_credential):
        outcome = []
        for text in ("protocol=https\nhost=git.example.org:443\n\n", "protocol=https\nhost=git.example.org\nusername=other\n\n",
                     "protocol=https\nhost=bad.example.org\n\n", "protocol=ssh\nhost=git.example.org\n\n",
                     "protocol=https\nhost=elsewhere.org\n\n"):
            out = io.StringIO()
            outcome.append((function("get", stream=io.StringIO(text), out=out, path=tokens), out.getvalue()))
        outcome.append((function("store", stream=io.StringIO("protocol=https\nhost=git.example.org\n\n"),
                                 out=io.StringIO(), path=tokens), ""))
        results.append(outcome)
    assert results[0] == results[1]
    assert results[0][0] == (0, "username=bot\npassword=tok_12345678\n")
    assert [out for _, out in results[0][1:]] == [""] * 5  # a user not named, a login with a newline, other protocol/host, store
    for script in (lone, ROOT / "sandbox" / "runtime.py"):  # the file as a process: no login file here, nothing answered
        done = run(script, "--internal-git-credential", "get", stdin=b"protocol=https\nhost=git.example.org\n\n")
        assert done.returncode == 0 and done.stdout == b""


def test_xdg_open_refuses_what_is_no_url_from_every_file(lone):
    for script in (lone, ROOT / "sandbox" / "runtime.py"):
        for arguments in (["file:///etc/passwd"], ["https://a.example", "https://b.example"], []):
            done = run(script, "--internal-open", *arguments)
            assert done.returncode == 1 and b"only one http(s) URL" in done.stderr
        done = run(script, "--internal-open", "https://a.example/x")  # no host side at /sandbox/browser: not opened
        assert done.returncode == 1 and b"cannot reach the host" in done.stderr


def test_the_privacy_check_talks_to_its_socket_through_the_module():
    directory = short_dir()
    try:
        path = str(Path(directory) / "p.sock")
        server = socket.socket(socket.AF_UNIX)
        server.bind(path)
        server.listen(1)

        def serve():
            connection, _ = server.accept()
            with connection:
                connection.makefile("rb").read()
                connection.sendall((json.dumps({"ok": True, "findings": [
                    {"line": 3, "id": "x\x1b[31m", "severity": "block", "reason": "a secret"}]}) + "\n").encode())
        threading.Thread(target=serve, daemon=True).start()
        out, err = io.StringIO(), io.StringIO()
        code = HELPERS.privacy_precheck(["-"], socket_path=path, out=out, err=err, stdin=io.BytesIO(b"text"))
        server.close()
    finally:
        shutil.rmtree(directory, ignore_errors=True)
    assert code == 1 and err.getvalue() == "" and out.getvalue() == "3: [x%1B[31m] block: a secret\n"
    # too many arguments / too large / missing socket: 2, as runtime.py's
    assert HELPERS.privacy_precheck(["a", "b"], out=io.StringIO(), err=io.StringIO()) == 2
    assert s.RUNTIME.privacy_precheck(["-h"], out=(shown := io.StringIO()), err=io.StringIO()) == 0 and "usage" in shown.getvalue()
    big = io.BytesIO(b"x" * (HELPERS.PRECHECK_LIMIT + 1))
    assert HELPERS.privacy_precheck([], out=io.StringIO(), err=(oops := io.StringIO()), stdin=big) == 2 and "larger" in oops.getvalue()


def test_the_privacy_check_without_a_proxy_says_so_from_every_file(tmp_path, lone):
    missing = tmp_path / "no.sock"
    for function in (HELPERS.privacy_precheck, s.RUNTIME.privacy_precheck):
        err = io.StringIO()
        assert function(["-"], socket_path=missing, out=io.StringIO(), err=err, stdin=io.BytesIO(b"hello")) == 2
        assert err.getvalue().strip() == HELPERS.PRECHECK_UNAVAILABLE
    # as processes (where this very sandbox has its proxy's socket the answer is the proxy's: the same for both files)
    answers = [run(script, "--internal-privacy-check", "-", stdin=b"hello") for script in (lone, ROOT / "sandbox" / "runtime.py")]
    assert (answers[0].returncode, answers[0].stdout, answers[0].stderr) == \
        (answers[1].returncode, answers[1].stdout, answers[1].stderr)


def test_the_module_refuses_what_is_not_its_entry(lone):
    done = run(lone, "--internal-attach-relay", "x")
    assert done.returncode == 2 and b"internal entry point" in done.stderr
    assert HELPERS.main(["--internal-bootstrap"]) is None and HELPERS.main([]) is None


def test_runtime_and_the_module_share_one_set_of_names(tmp_path):
    """runtime.py keeps its names as the module's (one implementation: the supervisor's HookServer reads these)."""
    for name in ("HOOK_AGENTS", "HOOK_EVENTS", "AGENT_TOOLS", "AGENT_ARGUMENTS", "HOOK_LIMIT", "HOOK_READ_LIMIT",
                 "HOOK_VALUE_LIMIT", "FULL_ARGUMENTS_LIMIT", "PRECHECK_LIMIT", "BROWSER_SOCKET", "PUBLISH_SECONDS",
                 "agent_call", "hook_value", "arguments_window", "printable_text"):
        assert getattr(s.RUNTIME, name) is getattr(HELPERS, name), name
    assert s.RUNTIME.HOOK_SOCKET == HELPERS.HOOK_SOCKET and s.RUNTIME.GIT_TOKENS == HELPERS.GIT_TOKENS
    assert s.HOOK_COMMAND.split()[2] == s.AGENT_HELPERS_PATH == "/sandbox/agent_helpers.py"
    assert s.RUNTIME_GIT_HELPER.split()[2] == s.AGENT_HELPERS_PATH
    # the agents' own hook configs (the OpenCode plugin, Pi, DSH, OpenCode 2, Hermes' guard) name it as well
    from sandbox import dsh, hermes_guard, opencode2, pi
    assert s.AGENT_HELPERS_PATH in s.OPENCODE_HOOKS_JS and s.AGENT_HELPERS_PATH in hermes_guard.HOOK_COMMAND
    for source in (dsh, pi, opencode2):
        assert s.AGENT_HELPERS_PATH in Path(source.__file__).read_text()
    # the wrappers the agent runs
    s.write_privacy_helper(tmp_path / "bin")
    s.write_browser_shims(tmp_path / "bin")
    assert "python3 -I /sandbox/agent_helpers.py --internal-privacy-check" in (tmp_path / "bin" / s.PRIVACY_HELPER).read_text()
    assert all("python3 -I /sandbox/agent_helpers.py --internal-open" in (tmp_path / "bin" / name).read_text()
               for name in s.BROWSER_SHIMS)


def test_the_module_starts_faster_than_runtime(lone, tmp_path):
    """The point of the file: a start is the standard library's imports, not 1 MB compiled (0.45 s -> 0.06 s).

    runtime.py is measured as the sandbox starts it: its parts compiled from their source, no bytecode cache read
    (runtime.part_code under /sandbox/). On the host it reads the cache of its parts (since the split, 5d805a3d1)
    and starts in 0.06 s too - the comparison with that was a coin toss (suite of 0.2.84: 0.031 s against 0.059 s
    / 2). Here no cache is read or written (-B, an empty pycache_prefix): what every hook call in the sandbox would
    pay without this file."""
    import time
    message = json.dumps(CALL).encode()
    empty = tmp_path / "no-bytecode"
    empty.mkdir()

    def best(script, *python):
        times = []
        for _ in range(3):
            began = time.monotonic()
            subprocess.run([sys.executable, "-I", *python, str(script), "--internal-hook", "claude", "PostToolUse"],
                           input=message, capture_output=True, timeout=60)
            times.append(time.monotonic() - began)
        return min(times)
    as_in_the_sandbox = best(ROOT / "sandbox" / "runtime.py", "-B", "-X", f"pycache_prefix={empty}")
    assert not any(empty.iterdir()), "no bytecode written"
    assert best(lone) < as_in_the_sandbox / 2
