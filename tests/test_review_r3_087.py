"""Class review 0.2.87, round 1, group R3 (B4 contracts, B6 lifecycle, B12 scale, B18 edge input): regression tests
through the real entry points (launcher agent_command / restart script, `sandbox-ai resume`, llm tunnel, llm status,
mcp add --build fixtures, the services' accept loops, imports with a broken environment)."""
import importlib.util
import json
import os
from pathlib import Path

import pytest

import test_feature_matrix as fm

s = fm.s
ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(f"sandbox_{name}_r3_087", ROOT / f"sandbox/{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def homes(tmp_path, monkeypatch):
    for name, sub in (("HOME", "home"), ("XDG_CONFIG_HOME", "config"), ("XDG_DATA_HOME", "data"),
                      ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "run")):
        (tmp_path / sub).mkdir()
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "work").mkdir()
    return tmp_path


# --- R3-1: a first task that starts with "-" is never the agent's option, at a restart or resume either ------------

DASH_TASKS = ("- fix the login\n- add tests", "-fix it", "--dry-run the migration first")


@pytest.mark.parametrize("task", DASH_TASKS)
@pytest.mark.parametrize("agent", sorted(s.NOTE_PLACES))
def test_the_restart_in_its_window_never_gives_the_task_again(agent, task, homes):
    """sandbox-ai kits restart-agent (agent_restart_script, through agent_command): the conversation continues; the
    first task is not there - least of all as a bare word the agent's CLI reads as an unknown option."""
    a = s.parse_args([agent, "--workspace", str(homes / "work"), "--no-auth", "--no-intro", "--backend", "podman",
                      "--tmux-socket-dir", str(homes / "t"), f"--prompt={task}"])
    s.validate(a)
    s.apply_prompt_library(a)
    a.run_id = f"{agent}-r3"
    script = s.agent_restart_script(a, agent)
    assert script is None or "fix" not in script.split("\n", 2)[2] and "dry-run" not in script, (agent, script)


@pytest.mark.parametrize("agent", ("claude", "codex", "opencode", "opencode2"))
@pytest.mark.parametrize("ready", (True, False))
def test_a_resume_of_a_session_saved_with_a_bare_dash_task(agent, ready, homes, monkeypatch):
    """A session started before 0.2.86 kept its task as a bare word ("-fix it": Claude Code's commander, Codex' clap,
    OpenCode's yargs read it as an option, the start ended at once). `sandbox-ai resume`: a session that came up
    continues without it; one that never came up gets it again as text (a space first), never as an option."""
    sessions = s.load_sessions_module()
    saved = ["--model", "m", "--prompt", "-fix it"] if agent.startswith("opencode") else ["--model", "m", "-fix it"]
    args = sessions.restart_args({"agent": agent, "agent_args": saved, "options": [], "ready": ready})
    if ready:
        assert args == ["--model", "m", *sessions.CONTINUE_ARGS[agent]], args
    else:
        assert args[-1] == " -fix it" and args[:2] == ["--model", "m"], args
    # the session state's own copy of the options (session_state, the app's resume dialog) alike
    assert sessions.leading_options(agent, ["--model", "m", "- fix the login\n- add tests"]) == ["--model", "m"]
    assert sessions.leading_options(agent, ["--verbose", "--dry-run the migration"]) == ["--verbose"]
    assert sessions.leading_options(agent, ["--verbose", "-x"]) == ["--verbose", "-x"], "an option stays one"


# --- R3-4: a tunnel's record is its process by PID and start time, never a PID given out again -----------------------

@pytest.fixture
def tunnels(homes, monkeypatch):
    llm = load("llm")
    module = llm.tunnel_module()
    monkeypatch.setattr(module, "POLICY_FILE", homes / "no-policy.json")
    return llm, module


def stale_record(llm, module, pid, **extra):
    record = {"id": "lms-ct1-41009", "name": "lms", "host": "ct1", "port": 41009, "server": "192.0.2.7:1234",
              "forward": "127.0.0.1:41009:192.0.2.7:1234", "pid": pid, "ssh_pid": None, "state": "up", **extra}
    module.folder().mkdir(parents=True, exist_ok=True)
    llm.write_private(module.folder() / "lms-ct1-41009.json", json.dumps(record).encode())
    return module.folder() / "lms-ct1-41009.json"


@pytest.mark.parametrize("start", ("wrong", "none"))
def test_a_tunnel_record_whose_pid_was_given_out_again_is_closed_and_never_signalled(tunnels, start):
    """The tunnel's process died without removing its record (SIGKILL, OOM, a reboot); its PID now belongs to another
    process of yours (here a sleep). `llm tunnels` no longer lists it, `llm tunnels --close` (the app's LLM page)
    never sends that process SIGTERM. A record of an older version (no pid_start) the same: the process is no
    sandbox-ai."""
    import subprocess
    llm, module = tunnels
    other = subprocess.Popen(["sleep", "30"])
    try:
        extra = {"pid_start": 1} if start == "wrong" else {}
        path = stale_record(llm, module, other.pid, **extra)
        assert module.close("lms-ct1-41009") is False
        assert other.poll() is None, "the unrelated process was signalled"
        assert module.read_records() == [] and not path.exists()
        lines = []
        assert llm.main(["tunnels"], out=lines.append) == 0 and lines == ["no LLM tunnel is open"]
    finally:
        other.kill()
        other.wait()


def test_a_tunnel_record_of_the_process_that_holds_it_is_listed_and_closed(tunnels, monkeypatch):
    llm, module = tunnels
    stale_record(llm, module, os.getpid(), pid_start=module.process_start(os.getpid()))
    [record] = module.read_records()
    assert record["id"] == "lms-ct1-41009"
    told = []
    monkeypatch.setattr(module, "terminate", lambda pid, start: told.append((pid, start)) or True)
    assert module.close("lms-ct1-41009") is True and told == [(os.getpid(), module.process_start(os.getpid()))]


# --- R3-6: mcp add --build: a fixture is inflated only up to its limit (no decompression bomb) ------------------------

def test_a_fixture_that_inflates_beyond_its_limit_is_refused_without_inflating_it(tmp_path):
    import base64
    import tracemalloc
    import zlib
    build = load("mcp_build")
    packer, parts = zlib.compressobj(9, zlib.DEFLATED, 31), []
    zeros = bytes(1 << 20)
    for _ in range(64):  # 64 MiB of zeros: some 64 KiB of gzip
        parts.append(packer.compress(zeros))
    parts.append(packer.flush())
    bomb = base64.b64encode(b"".join(parts)).decode()
    (tmp_path / "fixtures.json").write_text(json.dumps({"files": [{"path": "big.bin", "gzip_base64": bomb,
                                                                    "sha256": "0" * 64}]}))
    (tmp_path / "out").mkdir()
    tracemalloc.start()
    try:
        with pytest.raises(ValueError, match="too large"):
            build.write_fixtures(tmp_path / "fixtures.json", tmp_path / "out")
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert peak < 3 * build.FIXTURE_LIMIT, peak
    assert not list((tmp_path / "out").iterdir())


def test_a_fixture_within_its_limit_is_written(tmp_path):
    import base64
    import gzip
    import hashlib
    build = load("mcp_build")
    data = b"MZ" + bytes(1000)
    two = gzip.compress(data[:500]) + gzip.compress(data[500:])  # (a gzip of two members, as gzip.decompress reads it)
    (tmp_path / "fixtures.json").write_text(json.dumps({"files": [{"path": "a.bin", "gzip_base64": base64.b64encode(
        two).decode(), "sha256": hashlib.sha256(data).hexdigest()}]}))
    (tmp_path / "out").mkdir()
    build.write_fixtures(tmp_path / "fixtures.json", tmp_path / "out")
    assert (tmp_path / "out" / "a.bin").read_bytes() == data


# --- R3-7: llm status never raises for a server's odd metrics -------------------------------------------------------

@pytest.mark.parametrize("kind, models, name", (
    ("llamacpp", {"object": "list", "data": [{"id": "q.gguf"}]}, "llamacpp:requests_processing"),
    ("vllm", {"data": [{"id": "m", "max_model_len": 4096}]}, "vllm:num_requests_running")))
def test_metrics_whose_sum_is_not_a_count_are_left_out(kind, models, name):
    """Two finite samples near 1e308 sum to inf (int(inf): OverflowError, which no caller caught: a traceback from
    `llm status`, the app's status watch failed for every server); a negative or fractional sum is no count either."""
    llm = load("llm")
    for text in (f"{name} 1e308\n{name} 1e308\n", f"{name} -3\n", f"{name} 1e30\n"):
        answers = {"/v1/models": models}

        def fetch(path):
            if path in answers:
                return answers[path]
            raise ValueError("404")

        def fetch_text(path):
            if path == "/metrics":
                return text
            raise ValueError("404")
        _, status = llm.discover_status(kind, fetch, fetch_text)
        assert "requests_running" not in status["usage"], (text, status)


# --- R3-8: a long line of a model's stream in many small records is read in linear time ---------------------------

def stream_readers():
    rt = s.RUNTIME
    return {"tools": lambda: rt.LlmToolAnswer({"a": "b"}), "usage": lambda: rt.LlmUsageAnswer(),
            "structured": lambda: rt.LlmStructuredAnswer(), "xlate": lambda: rt.LlmXlateMessages(stream=True),
            "guard": lambda: rt.LlmStreamGuard("chat", 3), "record": lambda: rt.LlmAnswer("chat", 16 << 20),
            "scanner": lambda: rt.UsageScanner()}


@pytest.mark.parametrize("kind", sorted(stream_readers()))
def test_a_long_line_in_small_records_is_read_in_linear_time(kind):
    """A provider (or anything answering on an allowed LLM host) streams one long data: line - a big tool call's
    arguments, a server dripping bytes without a line break - in 16 KiB TLS records: each record joined the whole line
    kept back with it and split all of it again (16 MiB: some 8 GB copied, seconds of CPU in the proxy's connection
    thread). Now each record is searched alone: well under a second; the line is still read whole once it ends. (Before: 1.8 to 3.5 s here; after: some 0.05 s.)"""
    import time
    reader = stream_readers()[kind]()
    feed = reader.feed
    piece = b"x" * (16 << 10)
    began = time.process_time()  # (CPU time: other load on the machine does not count)
    feed(b'data: {"choices":[{"delta":{"content":"')
    for _ in range((15 << 20) // len(piece)):  # 15 MiB: below every limit of a line
        feed(piece)
    feed(b'"}}]}\n\n')
    took = time.process_time() - began
    assert took < 1.0, f"{kind}: {took:.1f} s for one 15 MiB line in 16 KiB records"


def test_a_line_split_across_records_is_rewritten_whole():
    """(the rewriters still see each line whole, wherever the records cut it)"""
    rt = s.RUNTIME
    answer = rt.LlmUsageAnswer(usage=False, hidden={"Workflow"})
    line = b'data: {"type":"content_block_start","content_block":{"type":"tool_use","name":"Workflow"}}\n'
    out = b"".join(answer.feed(line[i:i + 7]) for i in range(0, len(line), 7)) + answer.flush()
    assert b'"name":"Workflow' + rt.LLM_HIDDEN_MARK.encode() in out and out.endswith(b"\n") and answer.renamed == 1
    scanner = rt.UsageScanner()
    body = b'{"model":"m","usage":{"prompt_tokens":7,"completion_tokens":3}}'
    for i in range(0, len(body), 5):
        scanner.feed(body[i:i + 5])
    assert scanner.result()["usage"]["prompt_tokens"] == 7
    held = rt.LineBuffer()
    assert held.lines(b"a" * 10) == [] and held.lines(b"b" * 10) == [] and len(held) == 20
    held.trim(15)
    assert held.take() == b"a" * 5 + b"b" * 10 and len(held) == 0
    held.lines(b"c" * 40)
    held.trim(15)
    assert held.take() == b"c" * 15
    assert held.lines(b"x\ny\nz") == [b"x", b"y"] and held.take() == b"z"


# --- R3-9: an accept loop outlives a moment without threads (the pids limit) ---------------------------------------

@pytest.fixture
def no_thread_once(monkeypatch):
    """threading.Thread.start raises RuntimeError ("can't start new thread", the sandbox's pids limit) once."""
    import threading
    real, failed = threading.Thread.start, []

    def arm(target):
        def start(thread):
            # (only the loop's own thread for a connection: another test's thread starting now is left alone)
            if not failed and getattr(getattr(thread, "_target", None), "__name__", None) == target:
                failed.append(thread)
                raise RuntimeError("can't start new thread")
            return real(thread)
        monkeypatch.setattr(threading.Thread, "start", start)
        return failed
    return arm


def ask(path):
    import socket
    client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    client.settimeout(5)
    client.connect(str(path))
    try:
        return client.recv(64)
    except OSError as exc:
        return exc
    finally:
        client.close()


def unix_listener(path):
    import socket
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    listener.bind(str(path))
    listener.listen(8)
    return listener


def test_the_privacy_precheck_serves_again_after_no_thread_could_be_started(tmp_path, no_thread_once):
    import threading
    rt = s.RUNTIME
    check = rt.Precheck(None)

    def handle(connection):
        connection.sendall(b"ok")
        connection.close()
        check.slots.release()
    check.handle = handle
    listener = unix_listener(tmp_path / "p.sock")
    loop = threading.Thread(target=check.serve, args=(listener,), daemon=True)
    loop.start()
    failed = no_thread_once("handle")
    assert ask(tmp_path / "p.sock") == b"" and failed, "the one without a thread: closed"
    assert ask(tmp_path / "p.sock") == b"ok", "the next one served"
    assert check.slots._value == rt.PRECHECK_AT_ONCE, "its slot given back"
    listener.shutdown(2)
    listener.close()
    loop.join(5)


def test_the_mcp_link_serves_again_after_no_thread_could_be_started(tmp_path, no_thread_once, monkeypatch):
    import threading
    link = load("mcp_link")

    def pair(client, port, log, finished):
        client.sendall(b"ok")
        client.close()
        finished()
    monkeypatch.setattr(link, "pair", pair)
    listener = unix_listener(tmp_path / "l.sock")
    gone, life = os.pipe(), os.pipe()
    logged = []
    loop = threading.Thread(target=link.serve, args=(listener, 1, gone[0], life[0], lambda: None, logged.append, 1),
                            daemon=True)
    loop.start()
    failed = no_thread_once("pair")
    assert ask(tmp_path / "l.sock") == b"" and failed
    assert ask(tmp_path / "l.sock") == b"ok", f"the next one served (limit 1: its count given back) {logged}"
    os.write(life[1], b"x")
    loop.join(5)
    for fd in (*gone, *life):
        os.close(fd)


def test_a_bridge_side_serves_again_after_no_thread_could_be_started(tmp_path, no_thread_once, monkeypatch):
    import threading
    import types
    bridge = load("bridge")
    monkeypatch.setattr(bridge, "CONNECTIONS", 1)
    broker = types.SimpleNamespace(stopping=threading.Event(), lock=threading.RLock(), connections={"a": set()})

    def serve_connection(side, connection):
        connection.sendall(b"ok")
        connection.close()
        with broker.lock:
            broker.connections[side].discard(connection)
    broker.serve_connection = serve_connection
    listener = unix_listener(tmp_path / "b.sock")
    loop = threading.Thread(target=bridge.Broker.accept, args=(broker, "a", listener), daemon=True)
    loop.start()
    failed = no_thread_once("serve_connection")
    assert ask(tmp_path / "b.sock") == b"" and failed
    assert ask(tmp_path / "b.sock") == b"ok", "the next one served (at most 1: the first is no longer counted)"
    broker.stopping.set()
    listener.shutdown(2)
    listener.close()
    loop.join(5)


# --- R3-10: a malformed SANDBOX_AI_MCP_LOG_PART is said, never a traceback at import -------------------------------

@pytest.mark.parametrize("argv", (["gc", "--dry-run", "--json"], ["mcp", "list"]))
def test_a_log_part_that_is_no_number_is_said_and_the_default_used(homes, argv):
    import subprocess
    env = {**os.environ, "SANDBOX_AI_MCP_LOG_PART": "32M", "SANDBOX_AI_SECRETS": "file"}
    done = subprocess.run([str(ROOT / "sandbox-ai"), *argv], env=env, capture_output=True, text=True, timeout=120,
                          stdin=subprocess.DEVNULL, cwd=homes / "work")
    assert done.returncode == 0 and "Traceback" not in done.stderr, done.stderr
    assert "SANDBOX_AI_MCP_LOG_PART" in done.stderr and "32 MiB" in done.stderr, done.stderr


@pytest.mark.parametrize("value, part", (("32M", 32 << 20), ("-5", 32 << 20), ("0", 32 << 20), ("", 32 << 20),
                                         ("50000", 50000), (" 4096 ", 4096)))
def test_both_copies_read_the_log_part_alike(value, part, monkeypatch):
    statedirs = load("statedirs")
    mcp = load("mcp")
    told = []
    assert statedirs.mcp_log_part(value, told.append) == part == mcp.mcp_log_part(value, told.append)
    assert bool(told) == (value in ("32M", "-5", "0")), told


# --- R3-5: a helper's or a team member's long answer reaches the lead in bounded parts --------------------------------

PART_BOUND = 24_000 + 1_000  # characters of one tool result: a part of 24,000 and its note (the catalog servers' size)


def tool_call(server, name, arguments):
    reply = server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                           "params": {"name": name, "arguments": arguments}})["result"]
    return reply["content"][0]["text"], reply["isError"]


def test_a_helpers_long_answer_comes_in_parts_each_within_the_bound(tmp_path, monkeypatch):
    """Claude Code (the usual lead) refuses or cuts an MCP tool result above MAX_MCP_OUTPUT_TOKENS (25,000 tokens by
    default, Claude Code's docs; not verifiable offline against the pinned version); a helper's answer was up to
    200 Ki characters (~50k tokens) in one result. Now: parts of 24,000 characters, the rest by answer_part."""
    helper_mcp = load("agent_mcp")
    answer = "".join(f"line {n:06d} of a long report\n" for n in range(4000))  # ~108,000 characters
    helper = helper_mcp.Helper("opencode", cwd=str(tmp_path), lock=tmp_path / "lock")
    monkeypatch.setattr(helper, "ask", lambda prompt, resume=False: answer)
    names = [t["name"] for t in helper.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})["result"]["tools"]]
    assert names == ["ask", "answer_part"]
    text, failed = tool_call(helper, "ask", {"prompt": "report"})
    assert not failed and len(text) <= PART_BOUND and "answer_part" in text and "part 1 of 5" in text, text[-200:]
    got, part = [text.rpartition("\n[part ")[0]], 2
    while True:
        text, failed = tool_call(helper, "answer_part", {"part": part})
        assert not failed and len(text) <= PART_BOUND, (part, len(text))
        got.append(text.rpartition("\n[part ")[0])
        if text.endswith(f"[part {part} of {part} of the answer]"):
            break
        part += 1
    assert "".join(got) == answer and part == 5
    assert tool_call(helper, "answer_part", {"part": 6})[1], "beyond the last part: an error"
    monkeypatch.setattr(helper, "ask", lambda prompt, resume=False: "short")
    assert tool_call(helper, "ask", {"prompt": "x"}) == ("short", False), "one part: as it came, no note"


def test_a_team_members_long_answer_comes_in_parts_each_within_the_bound(tmp_path):
    board_mcp = load("team_board")
    clock = {"t": 0.0}
    b = board_mcp.Board(["claude", "codex"], tmp_path, clock=lambda: clock["t"],
                        sleep=lambda seconds: clock.update(t=clock["t"] + seconds))
    answer = "".join(f"zeile {n:06d} – ein langer Bericht\n" for n in range(3000))  # non-ASCII: never \u escapes
    ident = b.post("codex", "report", sender="claude")["id"]
    b.wait_for_task("codex", 0)
    b.done(ident, answer)
    text, failed = tool_call(b, "wait_for_answer", {"id": ident, "seconds": 0})
    assert not failed and len(text) <= PART_BOUND, len(text)
    first = json.loads(text)
    assert first["part"] == 1 and first["parts"] == 5 and "part" in first["note"] and first["by"] == "codex"
    got = [first["answer"]]
    for part in range(2, first["parts"] + 1):
        text, failed = tool_call(b, "wait_for_answer", {"id": ident, "seconds": 0, "part": part})
        assert not failed and len(text) <= PART_BOUND, (part, len(text))
        got.append(json.loads(text)["answer"])
    assert "".join(got) == answer
    short = b.post("codex", "short one", sender="claude")["id"]
    b.wait_for_task("codex", 0)
    b.done(short, "fine")
    assert json.loads(tool_call(b, "wait_for_answer", {"id": short, "seconds": 0})[0])["answer"] == "fine"
    assert "parts" not in json.loads(tool_call(b, "wait_for_answer", {"id": short, "seconds": 0})[0])


# --- R3-3: Claude Code, Codex and OpenCode at reviewed releases; the launcher's flags checked at build time ----------

import re  # noqa: E402

CORE = {"claude": ("@anthropic-ai/claude-code", "2.1.346"), "codex": ("@openai/codex", "0.174.0"),
        "opencode": ("opencode-ai", "1.19.6")}
# node:26.14.0-bookworm-slim (Node.js 26.14.0 of 2026-11-30, the image pushed 2026-12-01): the newest at least 14 days
# old on 2026-12-21 (26.15.0's image is of 2026-12-09)
NODE_IMAGE = ("docker.io/library/node:26.14.0-bookworm-slim"
              "@sha256:c54438ba7af5c051f986abcbd084d07111a0c442343f3c27941806a4dddcb57c")
HELP = ROOT / "tests" / "data" / "agent_help"


def recipe(name):
    return (ROOT / "sandbox" / f"Containerfile.{name}").read_text()


@pytest.mark.parametrize("agent", sorted(CORE))
def test_the_core_agents_are_built_at_a_reviewed_release_never_latest(agent):
    package, version = CORE[agent]
    for name in (agent, "team"):
        text = recipe(name)
        assert f"ARG {agent.upper()}_VERSION={version}\n" in text, name
        assert f'"{package}@${{{agent.upper()}_VERSION}}"' in text and "_VERSION=latest" not in text, name


def test_every_agent_image_has_a_pinned_node_image():
    """(node:lts-bookworm-slim floated to whatever was published that morning: Node 26 since 2026-10-28)"""
    seen = 0
    for path in sorted((ROOT / "sandbox").glob("Containerfile.*")):
        text = path.read_text()
        if "ARG NODE_IMAGE=" not in text or path.name.endswith((".artex", ".zcode")):
            continue  # (ARTEX builds its own; ZCode pins its own Node of mise.toml, zcode.NODE)
        seen += 1
        assert f"ARG NODE_IMAGE={NODE_IMAGE}\n" in text, path.name
        assert "node:lts" not in text, path.name
    assert seen >= 15


@pytest.mark.parametrize("name, agents", (("claude", "claude"), ("codex", "codex"), ("opencode", "opencode"),
                                          ("team", "claude codex opencode")))
def test_the_image_build_checks_the_flags_the_launcher_gives(name, agents):
    text = recipe(name)
    assert "COPY agent_cli_contract.py /usr/local/lib/sandbox-ai/agent_cli_contract.py\n" in text
    check = f"RUN python3 -IS /usr/local/lib/sandbox-ai/agent_cli_contract.py {agents}\n"
    assert check in text
    # after the install and the telemetry guard (the check's --help runs with telemetry off)
    assert text.index("telemetry_guard.py --install") < text.index(check)


def contract():
    return load("agent_cli_contract")


@pytest.mark.parametrize("agent, files", (
    ("claude", {(): "claude-2.1.346.txt"}),
    ("codex", {(): "codex-0.174.0.txt", ("exec",): "codex-0.174.0-exec.txt", ("resume",): "codex-0.174.0-resume.txt",
               ("exec", "resume"): "codex-0.174.0-exec-resume.txt"}),
    ("opencode", {(): "opencode-1.19.6.txt", ("run",): "opencode-1.19.6-run.txt"})))
def test_the_pinned_releases_list_every_flag_the_launcher_gives(agent, files):
    """The help texts of the pinned releases themselves (`AGENT [SUB] --help`, read 2026-12-21 from the npm packages'
    linux-x64 binaries): what the build's check sees."""
    module = contract()
    assert set(files) == set(module.FLAGS[agent])
    for words, name in files.items():
        assert module.missing(agent, words, (HELP / name).read_text()) == [], (agent, words)


def test_the_build_check_fails_naming_the_missing_flag(tmp_path):
    import subprocess
    import sys
    fake = tmp_path / "claude"
    fake.write_text("#!/bin/sh\nsed '/--strict-mcp-config/d' " + str(HELP / "claude-2.1.346.txt") + "\n")
    fake.chmod(0o755)
    env = {**os.environ, "PATH": f"{tmp_path}:/usr/bin:/bin"}
    script = str(ROOT / "sandbox" / "agent_cli_contract.py")
    done = subprocess.run([sys.executable, "-IS", script, "claude"], env=env, capture_output=True, text=True)
    assert done.returncode == 1 and "claude has no --strict-mcp-config" in done.stderr, done.stderr
    fake.write_text("#!/bin/sh\ncat " + str(HELP / "claude-2.1.346.txt") + "\n")
    done = subprocess.run([sys.executable, "-IS", script, "claude"], env=env, capture_output=True, text=True)
    assert done.returncode == 0 and not done.stderr, done.stderr
    assert subprocess.run([sys.executable, "-IS", script, "nope"], env=env, capture_output=True).returncode == 2


def emitted(agent, argv):
    """{subcommand words: options} of one command line ARGV (without the program), up to its "--" or task."""
    module = contract()
    found, words, index = {}, (), 0
    subcommands = {"codex": ("exec", "resume"), "opencode": ("run",)}.get(agent, ())
    while index < len(argv):
        word = argv[index]
        if word == "--":
            break
        if word.startswith("-"):
            name = module.ALIASES[agent].get(word.split("=", 1)[0], word.split("=", 1)[0])
            found.setdefault(words, set()).add(name)
            index += 2 if name in module.VALUES[agent] and "=" not in word else 1
            continue
        if word in subcommands:
            words += (word,)
            index += 1
            continue
        break  # the task
    return found


def test_the_flags_the_build_checks_are_the_ones_the_launcher_gives(homes, monkeypatch):
    """Every option agent_command (with -D, --model/--effort, --show-thinking, an MCP server, replaced instructions,
    --llm's arguments), the restart's continue arguments and the helper's command (agent_mcp.command) give Claude
    Code, Codex and OpenCode is in FLAGS, and every FLAGS entry is given by one of them: a new flag cannot skip the
    build's check, and the list does not keep one no longer used."""
    module, helper, sessions = contract(), load("agent_mcp"), s.load_sessions_module()
    llm_args = {"claude": ["--append-system-prompt", "x"], "codex": ["--profile", "sandbox-ai"], "opencode": []}
    llm = s.load_llm_module()
    monkeypatch.setattr(llm, "selection", lambda a: ({}, "m"))
    monkeypatch.setattr(llm, "loop_guard_of", lambda a, found: {"progress_notes": True})
    for agent in CORE:
        assert llm.agent_arguments(type("A", (), {"agent": agent, "helper_of": None})()) [:1] == llm_args[agent][:1]
    seen = {agent: {} for agent in CORE}

    def add(agent, argv):
        for words, flags in emitted(agent, argv).items():
            seen[agent].setdefault(words, set()).update(flags)
    for agent in CORE:
        for options, special in ((), False), (("--dangerously-skip-permissions",), True), \
                (("--model", "m", *(("--effort", "high") if agent != "opencode" else ())), False), \
                (("--show-thinking", "on"), False), (("--prompt=-fix it",), False):
            a = s.parse_args([agent, "--workspace", str(homes / "work"), "--no-auth", "--no-intro", "--backend",
                              "podman", *options])
            s.validate(a)
            s.apply_prompt_library(a)
            a.run_id = f"{agent}-flags"
            with monkeypatch.context() as patched:
                if special:
                    patched.setattr(s, "stdio_mcp_names", lambda a: ["files"])
                    patched.setattr(s, "mcp_tool_timeouts", lambda a: {"files": 60})
                    patched.setattr(s, "instructions_replacement", lambda a: "Be brief.")
                add(agent, [str(w) for w in s.agent_command(a, agent)][1:])
            add(agent, [*llm_args[agent], *a.agent_args])  # (--llm: before the agent's own)
            add(agent, sessions.restart_args({"agent": agent, "agent_args": list(a.agent_args), "options": [],
                                              "ready": True}))
        for resume in (False, True):
            for skip in (False, True):
                argv = helper.command(agent, "-x", resume, skip, "/tmp/last" if agent == "codex" else None,
                                      llm_args[agent])
                add(agent, argv[1:])
    assert {agent: {words: set(flags) for words, flags in module.FLAGS[agent].items()} for agent in CORE} == seen
