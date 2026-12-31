"""Split out of test_agent_sandbox_contracts.py: test_agent_sandbox_contracts_06_telemetry_model_usage."""
import argparse  # noqa: F401
import base64  # noqa: F401
import gzip  # noqa: F401
import hashlib  # noqa: F401
import json  # noqa: F401
import os  # noqa: F401
import pytest  # noqa: F401
import re  # noqa: F401
import shutil  # noqa: F401
import socket  # noqa: F401
import stat  # noqa: F401
import tempfile  # noqa: F401
import threading  # noqa: F401
import time  # noqa: F401
from pathlib import Path  # noqa: F401
from unittest.mock import Mock  # noqa: F401
from test_agent_sandbox_contracts import (  # noqa: F401
    collect_warnings, isolated_host, one_claude_account, policy_file, rt, s, scenario, sr,
)
from test_agent_sandbox_contracts_05_workspaces_trusted_without import (  # noqa: F401
    answer_file,
)


# --- telemetry: model usage, credentials, processes, MCP tool calls -------------------------------


def test_usage_scanner_reads_streams_and_bodies():
    anthropic = rt.UsageScanner()
    for chunk in (b'event: message_start\ndata: {"type":"message_start","message":{"model":"claude-opus-5-5",'
                  b'"usage":{"input_tokens":1200,"cache_read_input_tokens":800,"output_tokens":1}}}\n\n',
                  b'event: message_delta\ndata: {"type":"message_delta","usage":{"output_t',
                  b'okens":345}}\n\n'):
        anthropic.feed(chunk)
    assert anthropic.result() == {"model": "claude-opus-5-5", "usage": {
        "input_tokens": 1200, "cache_read_input_tokens": 800, "output_tokens": 345}}
    openai = rt.UsageScanner()
    openai.feed(json.dumps({"model": "gpt-5.1", "usage": {"input_tokens": 50, "output_tokens": 7,
                                                           "total_tokens": 57}}).encode())
    assert openai.result() == {"model": "gpt-5.1", "usage": {"input_tokens": 50, "output_tokens": 7, "total_tokens": 57}}
    assert rt.UsageScanner().result() is None
    noisy = rt.UsageScanner()
    noisy.feed(b"data: [DONE]\n\ndata: {not json}\n\n" + b"x" * 100)
    assert noisy.result() is None


def test_is_model_request(scenario):
    if scenario == "happy":
        assert rt.is_model_request("/v1/messages?beta=true") and rt.is_model_request("/v1/responses")
    elif scenario == "sad":
        assert not rt.is_model_request("/v1/models") and not rt.is_model_request("/simple/httpx/")
    else:
        assert rt.is_model_request("/v1/chat/completions") and rt.is_model_request("/backend-api/codex/responses")


def test_credential_headers(scenario):
    if scenario == "happy":
        assert rt.credential_headers([["Authorization", "Bearer x"], ["x-api-key", "k"], ["Accept", "*/*"]]) == [
            "authorization", "x-api-key"]
    elif scenario == "sad":
        assert rt.credential_headers([]) == []
    else:
        assert rt.credential_headers([["Cookie", "a"], ["cookie", "b"]]) == ["cookie"]


def test_mcp_call_arguments_as_logged(scenario, monkeypatch):
    """The arguments of a tool call as the log and the questions show them (McpGateway.arguments)."""
    monkeypatch.setitem(rt.ACTIVITY_REDACTION, "on", True)  # (the setting on; off: test_redact_activity.py)
    if scenario == "happy":
        shown = rt.McpGateway.arguments({"query": "x", "api_key": "secret-value"})
        assert '"query": "x"' in shown and '"api_key": "[redacted]"' in shown and "secret-value" not in shown
    elif scenario == "sad":
        assert rt.McpGateway.arguments({}) == "{}" and rt.McpGateway.arguments(None) == "null"
    else:
        shown = rt.McpGateway.arguments({f"text{i}": "y" * 5000 for i in range(10)})
        assert len(shown) == 2003 and shown.endswith("...")


def test_process_logger(scenario, tmp_path, monkeypatch):
    monkeypatch.setitem(rt.ACTIVITY_REDACTION, "on", True)  # (the setting on; off: test_redact_activity.py)
    monkeypatch.setattr(sr, "LOG_DIR", tmp_path / "log")
    (tmp_path / "log").mkdir()
    proc = tmp_path / "proc"

    def process(pid, argv, start="100", ppid=1):
        (proc / str(pid)).mkdir(parents=True, exist_ok=True)
        # The start time is the 22nd field (the 20th after the command's name)
        (proc / str(pid) / "stat").write_text(f"{pid} (x y) S {ppid} " + " ".join(["0"] * 17) + f" {start} 0 0")
        (proc / str(pid) / "cmdline").write_bytes(b"\0".join(argv) + b"\0")
    process(7, [b"git", b"push", b"https://x-access-token:ghp_" + b"A" * 36 + b"@github.com/a/b"])
    if scenario == "edge":
        (proc / "self").mkdir(parents=True)  # not a process
        process(8, [])  # a kernel thread: no command line

    class Stop:
        calls = 0

        def wait(self, interval):
            Stop.calls += 1
            if Stop.calls == 2 and scenario == "happy":
                process(9, [b"python3", b"-c", b"pass"], ppid=7)
            if Stop.calls == 3 and scenario == "edge":
                process(7, [b"make", b"x" * 5000], start="200")  # the PID used again: another process
            return Stop.calls > 3
    rt.process_logger(Stop(), proc=proc)
    records = [json.loads(line) for line in (tmp_path / "log/processes.jsonl").read_text().splitlines()]
    if scenario == "sad":
        assert len(records) == 1 and "ghp_" not in records[0]["command"]  # once, redacted
    elif scenario == "happy":
        assert [(r["pid"], r["ppid"]) for r in records] == [(7, 1), (9, 7)]
    else:
        assert [r["pid"] for r in records] == [7, 7]
        # Its command line as far as the first 4096 bytes go.
        assert records[1]["command"] == "make " + "x" * 995


def test_compress_into(scenario, tmp_path):
    source = tmp_path / "log.jsonl"
    source.write_bytes(b'{"n": 1}\n' * 1000)
    target = tmp_path / "log.jsonl.1.gz"
    fd = os.open(source, os.O_RDONLY)
    try:
        if scenario == "sad":  # a link left (planted) at the process id's old name: not followed, not in the way
            (tmp_path / f".{target.name}.{os.getpid()}.tmp").symlink_to(tmp_path / "elsewhere")
            assert rt.compress_into(fd, target) == 9000 and not (tmp_path / "elsewhere").exists()
            assert gzip.decompress(target.read_bytes()) == source.read_bytes()
            return
        moved = rt.compress_into(fd, target, end=90 if scenario == "edge" else None)
    finally:
        os.close(fd)
    assert gzip.decompress(target.read_bytes()) == (b'{"n": 1}\n' * 10 if scenario == "edge" else source.read_bytes())
    assert moved == (90 if scenario == "edge" else 9000) and target.stat().st_mode & 0o777 == 0o600
    assert [p.name for p in tmp_path.iterdir() if p.name.startswith(".")] == []


def test_drop_older_parts(scenario, tmp_path):
    for name in ("files.jsonl.20261101-000000.gz", "files.jsonl.20261102-000000.gz", "dns.jsonl.20261101-000000.gz"):
        (tmp_path / name).write_bytes(b"x" * 100)
    pattern = re.compile(r"files\.jsonl\.\d{8}-\d{6}\.gz")
    if scenario == "happy":
        assert rt.drop_older_parts(tmp_path, pattern, 150) == ["files.jsonl.20261101-000000.gz"]
    elif scenario == "sad":
        assert rt.drop_older_parts(tmp_path / "missing", pattern, 0) == []
    else:
        assert rt.drop_older_parts(tmp_path, pattern, 1000) == []
    assert (tmp_path / "dns.jsonl.20261101-000000.gz").exists()


def test_rotate_shared_log(scenario, tmp_path):
    log = tmp_path / "files.jsonl"
    log.write_bytes(b'{"n": 1}\n' * 100)
    if scenario == "sad":
        assert rt.rotate_shared_log(tmp_path / "missing.jsonl") is None
        return
    if scenario == "edge":  # this second's part exists already (another run rotated it): left alone
        (tmp_path / "files.jsonl.20231114-221320.gz").write_bytes(b"")
        assert rt.rotate_shared_log(log, when=1_700_000_000) is None and log.exists()
        return
    assert rt.rotate_shared_log(log, when=1_700_000_000) == "files.jsonl.20231114-221320.gz"
    assert not log.exists() and gzip.decompress((tmp_path / "files.jsonl.20231114-221320.gz").read_bytes()) == \
        b'{"n": 1}\n' * 100
    log.write_bytes(b"{}\n")  # the next record starts a new file
    assert rt.rotate_shared_log(log, limit=100, when=1_700_000_100) == "files.jsonl.20231114-221500.gz"
    assert sorted(p.name for p in tmp_path.glob("files.*")) == ["files.jsonl.20231114-221500.gz"]  # the oldest over 100 B


def test_rotate_held_log(scenario, tmp_path):
    log = tmp_path / "connections-20261112-094036-claude-1.jsonl"
    log.write_bytes(b'{"n": 1}\n' * 100)
    if scenario == "sad":
        with pytest.raises(OSError):
            rt.rotate_held_log(tmp_path / "missing.jsonl")
        return
    held = os.open(log, os.O_WRONLY | os.O_APPEND)  # the proxy's descriptor
    try:
        assert rt.rotate_held_log(log) == 900
        os.write(held, b'{"n": 2}\n')  # it writes on, at the start of the emptied file
        assert log.read_bytes() == b'{"n": 2}\n'
        assert rt.rotate_held_log(log, limit=1 << 20 if scenario == "happy" else 100) == 9
    finally:
        os.close(held)
    parts = sorted(p.name for p in tmp_path.glob("connections-*") if p.name != log.name)
    if scenario == "happy":  # .1 the newest older part
        assert parts == [log.name + ".1.gz", log.name + ".2.gz"]
        assert gzip.decompress((tmp_path / (log.name + ".1.gz")).read_bytes()) == b'{"n": 2}\n'
        assert gzip.decompress((tmp_path / (log.name + ".2.gz")).read_bytes()) == b'{"n": 1}\n' * 100
    else:  # over the limit: the oldest part went
        assert parts == [log.name + ".1.gz"]


def test_compress_held(scenario, tmp_path):
    log = tmp_path / "files.jsonl"
    log.write_bytes(b'{"n": 1}\n' * 50 if scenario != "edge" else b"")
    target = tmp_path / "files.jsonl.1.gz"
    source = os.open(log, os.O_RDWR | os.O_APPEND)
    try:
        if scenario == "sad":  # the target exists: nothing is overwritten, no temporary file is left, the log stays
            target.write_bytes(b"older part")
            os.close(source)
            source = os.open(log, os.O_WRONLY | os.O_APPEND)  # not readable: the copy fails
            with pytest.raises(OSError):
                rt.compress_held(source, target)
            assert target.read_bytes() == b"older part" and log.stat().st_size == 450
            assert not list(tmp_path.glob(".*.tmp"))
            return
        moved = rt.compress_held(source, target)
        rt.append_locked(source, b'{"n": 2}\n')  # the writer goes on at the start of the emptied file
    finally:
        os.close(source)
    if scenario == "happy":
        assert moved == 450 and gzip.decompress(target.read_bytes()) == b'{"n": 1}\n' * 50
    else:  # edge: an empty log gives an empty part
        assert moved == 0 and gzip.decompress(target.read_bytes()) == b""
    assert log.read_bytes() == b'{"n": 2}\n'


def test_append_locked(scenario, tmp_path):
    log = tmp_path / "connections.jsonl"
    fd = os.open(log, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        if scenario == "sad":  # a closed descriptor: the write's error reaches the caller
            os.close(fd)
            with pytest.raises(OSError):
                rt.append_locked(fd, b'{"n": 1}\n')
            return
        data = b'{"n": 1}\n' if scenario == "happy" else b"x" * (1 << 20)  # edge: one record of 1 MiB, whole
        rt.append_locked(fd, data)
        rt.append_locked(fd, b'{"n": 2}\n')
    finally:
        try:
            os.close(fd)
        except OSError:
            pass
    assert log.read_bytes() == data + b'{"n": 2}\n'
    if scenario == "edge":  # /dev/null cannot be locked: written all the same
        null = os.open(os.devnull, os.O_WRONLY | os.O_APPEND)
        try:
            rt.append_locked(null, b"nothing")
        finally:
            os.close(null)


def test_logged_once(scenario):
    def record(number, text):
        return {"connection": number, "time": f"2026-11-16T10:00:0{number}Z",
                "request": {"headers": [], "body": {"size": len(text), "truncated": False, "text": text}}}
    seen = {}
    if scenario == "happy":  # the second time: a reference to the first, which carries its digest
        first = rt.logged_once(record(1, "p" * 5000), seen)
        second = rt.logged_once(record(2, "p" * 5000), seen)
        assert first["request"]["body"]["text"] == "p" * 5000
        assert second["request"]["body"] == {"size": 5000, "truncated": False, "same_as": {
            "connection": 1, "time": "2026-11-16T10:00:01Z", "digest": first["request"]["body"]["digest"]}}
    elif scenario == "sad":  # not a record of bodies: as it was, the same object
        for odd in ({}, {"request": "x"}, {"response": {"body": ["text"]}}):
            assert rt.logged_once(odd, seen) is odd
        assert seen == {}
    else:  # edge: just below the size, binary bodies by their base64, a limit of one
        assert "text" in rt.logged_once(record(1, "s" * (rt.LOG_BODY_REPEAT - 1)), seen)["request"]["body"]
        assert rt.logged_once(record(2, "s" * (rt.LOG_BODY_REPEAT - 1)), seen)["request"]["body"].get("text")
        binary = {"connection": 3, "response": {"body": {"size": 9000, "base64": "QUJD" * 2000}}}
        rt.logged_once(binary, seen, limit=1)
        again = rt.logged_once({**binary, "connection": 4}, seen, limit=1)
        assert again["response"]["body"]["same_as"]["connection"] == 3
        assert len(seen) == 1


def test_binary_answer(scenario):
    data = bytes(range(256)) * 4
    record = {"connection": 1, "response": {"headers": [], "body": {"size": 5000, "truncated": True,
                                                                   "base64": base64.b64encode(data).decode()}}}
    if scenario == "happy":
        body = rt.binary_answer(record)["response"]["body"]
        assert body == {"size": 5000, "truncated": True, "binary": {
            "logged": 1024, "sha256": hashlib.sha256(data).hexdigest(),
            "head": base64.b64encode(data[:rt.BINARY_HEAD]).decode()}}
        assert "base64" in record["response"]["body"]  # the record itself unchanged
    elif scenario == "sad":  # no answer, a text answer, base64 that is none: as it was
        for odd in ({}, {"response": None}, {"response": {"body": {"text": "x"}}},
                    {"response": {"body": {"base64": "not base64!"}}}):
            assert rt.binary_answer(odd) is odd
    else:  # edge: an empty binary answer
        empty = {"response": {"body": {"size": 0, "base64": ""}}}
        assert rt.binary_answer(empty)["response"]["body"]["binary"] == {
            "logged": 0, "sha256": hashlib.sha256(b"").hexdigest(), "head": ""}


def test_ask_seconds(scenario):
    """--ask-timeout SECONDS: whole seconds from 5 to 3600."""
    if scenario == "happy":
        assert s.ask_seconds("120") == 120 and s.ask_seconds(" 60 ") == 60
    elif scenario == "sad":
        for value in ("soon", "1.5", "-5", "4", "3601"):
            with pytest.raises(s.argparse.ArgumentTypeError):
                s.ask_seconds(value)
    else:
        assert s.ask_seconds("5") == 5 and s.ask_seconds("3600") == 3600


def test_ask_timeout(scenario):
    """How long a request of the run waits for its answer: the option (or your default), else 60."""
    if scenario == "happy":
        assert s.ask_timeout(s.parse_args(["claude", "--ask-timeout", "300"])) == 300
    elif scenario == "sad":
        a = s.parse_args(["claude"])
        a.ask_timeout = True  # (never a bool)
        assert s.ask_timeout(a) == s.ASK_TIMEOUT_DEFAULT
    else:
        assert s.ask_timeout(s.parse_args(["claude"])) == s.ASK_TIMEOUT_DEFAULT == 60


def test_check_log_days(scenario):
    if scenario == "happy":
        assert s.check_log_days(30, "log_days") == 30
    elif scenario == "sad":
        for value in (-1, "30", True, 1.5, None):
            with pytest.raises(ValueError, match="log_days is a number of days"):
                s.check_log_days(value, "defaults.json: log_days")
    else:  # 0: never; the largest
        assert s.check_log_days(0, "log_days") == 0 and s.check_log_days(36500, "log_days") == 36500
        with pytest.raises(ValueError):
            s.check_log_days(36501, "log_days")


def test_a_connection_log_rotated_while_the_proxy_writes_loses_nothing(tmp_path):
    """The run's connection log is rotated while the proxy holds it open and writes: the rotation copied it, then
    emptied it - what the proxy wrote between the copy's end and the emptying (while the copy was synced to disk) was
    lost. Now the proxy writes each record under a lock on the file, and the rotation copies the rest and empties it
    holding that lock: every record is in exactly one part."""
    import threading
    log = tmp_path / "connections-20261112-094036-claude-1.jsonl"
    fd = os.open(log, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    server = rt.ProxyServer({"allow": {}}, fd, run_dir=tmp_path)
    written, enough = [0], threading.Event()

    def proxy():
        # (on until the log was rotated thrice while it writes, at least 6000 records: a fixed count was written
        # before a slow runner rotated more than once - CI 3.11 2026-12-02, rotations 1)
        while written[0] < 6000 or (not enough.is_set() and written[0] < 2_000_000):
            server.log({"event": "http", "n": written[0]})
            written[0] += 1
    writer = threading.Thread(target=proxy)
    writer.start()
    rotations = 0
    try:
        while writer.is_alive():
            if log.stat().st_size > 20_000:
                rt.rotate_held_log(log, limit=1 << 40)
                rotations += 1
                if rotations >= 3:
                    enough.set()
    finally:
        enough.set()
        writer.join()
        os.close(fd)
    count = written[0]
    numbers = []
    for part in sorted(tmp_path.glob(log.name + ".*.gz"), key=lambda p: -int(p.name.split(".")[-2])):
        numbers += [json.loads(line)["n"] for line in gzip.decompress(part.read_bytes()).splitlines()]
    numbers += [json.loads(line)["n"] for line in log.read_bytes().splitlines()]
    assert rotations >= 3 and numbers == list(range(count)), (rotations, len(numbers))


def test_rotate_logs(scenario, tmp_path):
    held = "connections-20261112-094036-claude-1.jsonl"
    (tmp_path / "files.jsonl").write_bytes(b"{}\n" * 100)
    (tmp_path / held).write_bytes(b"{}\n" * 100)
    (tmp_path / "activity.jsonl").write_bytes(b"{}\n" * 100)  # the launcher's own: not the supervisor's to rotate
    if scenario == "sad":
        assert rt.rotate_logs(tmp_path / "missing", held, part=10) == []
        return
    found = rt.rotate_logs(tmp_path, held if scenario == "happy" else None, part=10)
    assert found == (["files.jsonl", held] if scenario == "happy" else ["files.jsonl"])
    assert (tmp_path / "activity.jsonl").stat().st_size == 300
    assert (tmp_path / held).stat().st_size == (0 if scenario == "happy" else 300)
    assert rt.rotate_logs(tmp_path, held, part=1000) == []  # small enough now


def test_log_rotator(scenario, tmp_path, monkeypatch):
    monkeypatch.setattr(rt, "LOG_DIR", tmp_path)
    monkeypatch.setattr(rt, "LOG_PART", 10)
    (tmp_path / "dns.jsonl").write_bytes(b"{}\n" * (100 if scenario != "sad" else 1))

    class Stop:
        calls = 0

        def wait(self, every):
            Stop.calls += 1
            return Stop.calls > (2 if scenario == "edge" else 1)
    rt.log_rotator(Stop(), every=0)
    assert len(list(tmp_path.glob("dns.jsonl.*.gz"))) == (0 if scenario == "sad" else 1)


def test_proc_bytes(scenario, tmp_path):
    path = tmp_path / "stat"
    if scenario == "sad":
        with pytest.raises(OSError):
            rt.proc_bytes(str(path))
        return
    content = b"1 (a) S 0" if scenario == "happy" else bytes(range(256)) * 600
    path.write_bytes(content)
    assert rt.proc_bytes(str(path)) == content
    assert rt.proc_bytes(str(path), 4096) == content[:4096]


def test_load_secret_store_module(scenario):
    module = s.load_secret_store_module()
    if scenario == "happy":
        assert module.check_name("GH_PAT") == "GH_PAT"
    elif scenario == "sad":
        with pytest.raises(ValueError):
            module.check_name("../etc")
    else:
        assert module.NAME.fullmatch("_x") and not module.NAME.fullmatch("x" * 65)


def test_secret_environment(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    store = s.load_secret_store_module().FileStore()
    store.set("KEY", "value")
    if scenario == "happy":
        assert s.secret_environment(s.parse_args(["codex", "--secret-env", "KEY", "--secret-env", "OTHER=KEY"])) == {
            "KEY": "value", "OTHER": "value"}
    elif scenario == "sad":
        with pytest.raises(ValueError, match="no secret"):
            s.secret_environment(s.parse_args(["codex", "--secret-env", "NOPE"]))
    else:
        assert s.secret_environment(s.parse_args(["codex"])) == {}


def test_api_key_values(scenario):
    if scenario == "happy":
        a = s.parse_args(["codex", "--api-key", "Dev.To=DEVTO_API_KEY", "--api-key", "gql.hashnode.com=HN=HASHNODE"])
        assert s.api_key_values(a) == [("dev.to", "DEVTO_API_KEY", "DEVTO_API_KEY"), ("gql.hashnode.com", "HN", "HASHNODE")]
    elif scenario == "sad":
        for value in ("dev.to", "192.0.2.1=KEY", "localhost=KEY", "dev.to=1KEY", "dev.to=KEY=", "*.dev.to=KEY",
                      "dev.to:8443=KEY", "dev.to=KEY=SEC=RET", "[::1]=KEY"):
            with pytest.raises(ValueError, match="--api-key expects"):
                s.api_key_values(argparse.Namespace(api_key=[value]))
            assert s.api_key_values(argparse.Namespace(api_key=[value]), check=False) == []
    else:
        assert s.api_key_values(argparse.Namespace()) == [] and s.api_key_values(s.parse_args(["codex"])) == []


def test_check_api_keys(scenario):
    if scenario == "happy":
        s.check_api_keys(s.parse_args(["codex", "--api-key", "dev.to=A", "--api-key", "api.medium.com=B"]),
                         {"A": "a-key", "B": "b-key"}.get)
    elif scenario == "sad":
        for argv, text in ((["--api-key", "dev.to=A", "--api-key", "api.medium.com=A"], "given twice"),
                           (["--api-key", "dev.to=A", "--secret-env", "A"], "given twice"),
                           (["--api-key", "dev.to=HOME"], "Sandbox-owned"),
                           (["--api-key", "dev.to=A", "--no-inspect", "DEV.TO"], "drop --no-inspect"),
                           (["--api-key", "dev.to=A", "--no-proxy"], "needs the connection proxy")):
            with pytest.raises(ValueError, match=text):
                s.check_api_keys(s.parse_args(["codex", *argv]), False)
        with pytest.raises(ValueError, match="no secret B"):  # not kept: refused before anything runs
            s.check_api_keys(s.parse_args(["codex", "--api-key", "dev.to=A", "--api-key", "api.medium.com=B"]),
                             {"A": "a-key"}.get)
    else:
        s.check_api_keys(s.parse_args(["codex", "--no-proxy"]))  # nothing to add: no proxy needed


def test_api_key_environment(scenario):
    if scenario == "happy":
        env = s.api_key_environment(s.parse_args(["codex", "--api-key", "dev.to=DEVTO_API_KEY=STORED"]))
        assert env == {"DEVTO_API_KEY": "sandbox-ai-api-key-placeholder-DEVTO_API_KEY"}
    elif scenario == "sad":
        with pytest.raises(ValueError):
            s.api_key_environment(argparse.Namespace(api_key=["not a host=KEY"]))
    else:
        assert s.api_key_environment(s.parse_args(["codex"])) == {}


def test_api_key_entries(scenario):
    a = s.parse_args(["codex", "--api-key", "dev.to=DEVTO_API_KEY", "--api-key", "api.medium.com=MEDIUM=STORED"])
    store = {"DEVTO_API_KEY": "devto-SECRET-1", "STORED": "medium-SECRET-2"}
    if scenario == "happy":
        assert s.api_key_entries(a, store.get) == [
            {"host": "dev.to", "port": 443, "name": "DEVTO_API_KEY",
             "placeholder": "sandbox-ai-api-key-placeholder-DEVTO_API_KEY", "key": "devto-SECRET-1"},
            {"host": "api.medium.com", "port": 443, "name": "MEDIUM",
             "placeholder": "sandbox-ai-api-key-placeholder-MEDIUM", "key": "medium-SECRET-2"}]
    elif scenario == "sad":
        with pytest.raises(ValueError, match="no secret STORED; keep one with: sandbox-ai secrets set STORED"):
            s.api_key_entries(a, {"DEVTO_API_KEY": "x"}.get)
        for bad in ("two words", "line\r\nX-Injected: 1", ""):
            with pytest.raises(ValueError, match="not usable in a header"):
                s.api_key_entries(a, {"DEVTO_API_KEY": bad, "STORED": "ok"}.get)
    else:
        assert s.api_key_entries(s.parse_args(["codex"]), store.get) == []


@pytest.fixture
def publish_home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setattr(s, "_publish_logins_module", None)
    module = s.load_publish_logins_module()
    module.save([{"kind": "pypi", "host": "upload.pypi.org", "secret": "PYPI_TOKEN"},
                 {"kind": "npm", "host": "registry.npmjs.org", "secret": "NPM_SECRET"},
                 {"kind": "github", "host": "api.github.com", "secret": "GH_PUB"}])
    return module


def test_load_publish_logins_module(scenario, publish_home):
    if scenario == "happy":
        assert s.load_publish_logins_module() is publish_home and callable(publish_home.proxy_entries)
    elif scenario == "sad":
        assert "nosuch" not in publish_home.KINDS
    else:
        assert publish_home.path().name == "publish-logins.json"


def test_publish_kinds(scenario, publish_home):
    if scenario == "happy":
        assert s.publish_kinds(s.parse_args(["codex", "--publish", "pypi,npm", "--publish", "PyPI"])) == ["pypi", "npm"]
    elif scenario == "sad":
        with pytest.raises(ValueError, match="no kind 'docker'"):
            s.publish_kinds(s.parse_args(["codex", "--publish", "docker"]))
    else:
        assert s.publish_kinds(s.parse_args(["codex"])) == [] and s.publish_kinds(argparse.Namespace()) == []


def test_publish_hosts(scenario, publish_home):
    if scenario == "happy":
        assert s.publish_hosts(s.parse_args(["codex", "--publish", "pypi,github"])) == [
            "upload.pypi.org", "api.github.com", "uploads.github.com"]
    elif scenario == "sad":
        assert s.publish_hosts(argparse.Namespace(publish=["crates"])) == []  # no login: validate() says so
    else:
        assert s.publish_hosts(s.parse_args(["codex"])) == []


def test_publish_environment(scenario, publish_home):
    if scenario == "happy":
        env = s.publish_environment(s.parse_args(["codex", "--publish", "pypi,npm"]))
        assert env["TWINE_USERNAME"] == "__token__" and env["TWINE_PASSWORD"] == env["UV_PUBLISH_TOKEN"] == \
            "sandbox-ai-publish-placeholder-pypi"
        assert env["NPM_TOKEN"] == "sandbox-ai-publish-placeholder-npm" and env["NPM_CONFIG_GLOBALCONFIG"] == s.NPMRC_TARGET
    elif scenario == "sad":
        with pytest.raises(ValueError, match="--publish crates: no login"):
            s.publish_environment(argparse.Namespace(publish=["crates"]))
    else:
        assert s.publish_environment(s.parse_args(["codex"])) == {}
        assert "NPM_CONFIG_GLOBALCONFIG" not in s.publish_environment(s.parse_args(["codex", "--publish", "pypi"]))


def test_check_publish(scenario, publish_home):
    store = {"PYPI_TOKEN": "pypi-REAL", "NPM_SECRET": "npm_REAL", "GH_PUB": "ghp_REAL"}
    if scenario == "happy":
        s.check_publish(s.parse_args(["codex", "--publish", "pypi,npm,github"]), store.get)
    elif scenario == "sad":
        for argv, text in ((["--publish", "pypi", "--no-proxy"], "needs the connection proxy"),
                           (["--publish", "pypi", "--no-inspect", "upload.pypi.org"], "drop --no-inspect upload.pypi.org"),
                           (["--publish", "pypi", "--secret-env", "TWINE_PASSWORD"], "TWINE_PASSWORD is given twice"),
                           (["--publish", "crates"], "--publish crates: no login"),
                           (["--publish", "github", "--git-token-env", "https://github.com=GH"], "add --token-proxy")):
            with pytest.raises(ValueError, match=text):
                s.check_publish(s.parse_args(["codex", *argv]), False)
        with pytest.raises(ValueError, match="no secret NPM_SECRET"):
            s.check_publish(s.parse_args(["codex", "--publish", "npm"]), {}.get)
    else:
        s.check_publish(s.parse_args(["codex", "--no-proxy"]), {}.get)  # nothing to publish: nothing to check
        s.check_publish(s.parse_args(["codex", "--publish", "github", "--git-token-env", "https://github.com=GH",
                                      "--token-proxy"]), store.get)


@pytest.fixture
def identities_home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setattr(s, "_identities_module", None)
    module = s.load_identities_module()
    module.save({"c0decave": {"name": "dash", "email": "c0decave@users.noreply.github.com",
                              "git": [{"url": "https://github.com", "user": "c0decave", "secret": "GH_C0DECAVE"}],
                              "publish": [{"kind": "pypi", "host": "upload.pypi.org", "secret": "PYPI_C0DECAVE"}]},
                 "investigation": {"description": "OSINT", "git": [], "publish": []}})
    return module


def test_load_identities_module(scenario, identities_home):
    if scenario == "happy":
        assert s.load_identities_module() is identities_home and identities_home.path().name == "identities.json"
    elif scenario == "sad":
        with pytest.raises(ValueError, match="no such identity"):
            identities_home.get("nobody")
    else:
        assert identities_home.DEFAULT == "default"


def test_identity_of(scenario, identities_home):
    if scenario == "happy":
        name, identity = s.identity_of(s.parse_args(["codex", "--identity", "c0decave"]))
        assert name == "c0decave" and identity["email"] == "c0decave@users.noreply.github.com"
    elif scenario == "sad":
        for value, text in (("nobody", "no such identity .yours: c0decave, investigation"), ("Bad Name", "lower-case")):
            with pytest.raises(ValueError, match=text):
                s.identity_of(s.parse_args(["codex", "--identity", value]))
    else:
        assert s.identity_of(s.parse_args(["codex"])) == (None, None)
        assert s.identity_of(s.parse_args(["codex", "--identity", "default"])) == (None, None)


def test_check_identity(scenario, identities_home):
    if scenario == "happy":
        s.check_identity(s.parse_args(["codex", "--identity", "c0decave"]))
    elif scenario == "sad":
        with pytest.raises(ValueError, match="drop --git-identity"):
            s.check_identity(s.parse_args(["codex", "--identity", "c0decave", "--git-identity"]))
        a = s.parse_args(["codex", "--identity", "c0decave"])
        a.mcp_socket_dir = "/x"
        with pytest.raises(ValueError, match="not an MCP server's"):
            s.check_identity(a)
    else:
        s.check_identity(s.parse_args(["codex", "--git-identity"]))  # default: the host's identity as before


def test_identity_plan(scenario, identities_home):
    if scenario == "happy":
        assert s.identity_plan(s.parse_args(["codex", "--identity", "c0decave"])) == {
            "name": "c0decave", "commit_name": "dash", "commit_email": "c0decave@users.noreply.github.com",
            "git": ["https://github.com"], "publish": ["pypi"]}
    elif scenario == "sad":
        plan = s.identity_plan(s.parse_args(["codex", "--identity", "investigation"]))
        assert plan["git"] == [] and plan["commit_name"] is None  # an identity with no logins has none of default's
    else:
        assert s.identity_plan(s.parse_args(["codex"])) is None


def test_publish_logins_of(scenario, identities_home):
    if scenario == "happy":
        assert s.publish_logins_of(s.parse_args(["codex", "--identity", "c0decave"])) == [
            {"kind": "pypi", "host": "upload.pypi.org", "secret": "PYPI_C0DECAVE"}]
    elif scenario == "sad":
        assert s.publish_logins_of(s.parse_args(["codex", "--identity", "investigation"])) == []
    else:
        assert s.publish_logins_of(s.parse_args(["codex"])) is None  # default: sandbox-ai publish-logins


def test_git_credential(scenario, tmp_path):
    """The sandbox's Git helper for logins added during the run: "get" for a login's origin, nothing else."""
    import io
    tokens = tmp_path / "git-tokens.json"
    tokens.write_text(json.dumps({"version": 1, "logins": [
        {"url": "http://localhost:3080", "user": "alice", "token": "gitea_token_1"},
        {"url": "https://git.example.org", "user": "x-access-token", "token": "glpat_token_2"}]}))

    def ask(text, operation="get", path=tokens):
        out = io.StringIO()
        assert rt.git_credential(operation, io.StringIO(text), out, path=path) == 0  # never fails Git
        return out.getvalue()
    if scenario == "happy":
        assert ask("protocol=http\nhost=localhost:3080\npath=alice/repo.git\n\n") == \
            "username=alice\npassword=gitea_token_1\n"
        # The default port is the origin without it; the host name is not case-sensitive.
        assert ask("protocol=https\nhost=Git.Example.org:443\n") == "username=x-access-token\npassword=glpat_token_2\n"
        assert ask("protocol=http\nhost=localhost:3080\nusername=alice\n").startswith("username=alice")
    elif scenario == "sad":
        for text in ("protocol=http\nhost=localhost:3001\n", "protocol=https\nhost=localhost:3080\n",
                     "protocol=http\nhost=localhost:3080\nusername=mallory\n", "protocol=ftp\nhost=localhost:3080\n",
                     "host=localhost:3080\n", "", "protocol=https\nhost=git.example.org.evil.example\n"):
            assert ask(text) == "", text
        # store and erase change nothing: the agent cannot replace what the human gave.
        before = tokens.read_text()
        assert ask("protocol=http\nhost=localhost:3080\nusername=x\npassword=y\n", "store") == ""
        assert ask("protocol=http\nhost=localhost:3080\n", "erase") == "" and tokens.read_text() == before
    else:
        # No file (no login added), a damaged one, or a login with a line break: no answer, no error.
        assert ask("protocol=http\nhost=localhost:3080\n", path=tmp_path / "absent.json") == ""
        (tmp_path / "bad.json").write_text("{not json")
        assert ask("protocol=http\nhost=localhost:3080\n", path=tmp_path / "bad.json") == ""
        (tmp_path / "list.json").write_text("[]")
        assert ask("protocol=http\nhost=localhost:3080\n", path=tmp_path / "list.json") == ""
        (tmp_path / "evil.json").write_text(json.dumps({"logins": [
            {"url": "http://localhost:3080", "user": "a", "token": "t\nusername=evil"}]}))
        assert ask("protocol=http\nhost=localhost:3080\n", path=tmp_path / "evil.json") == ""


def test_open_request(scenario, tmp_path):
    import io
    out = io.StringIO()
    if scenario == "happy":
        short = Path(tempfile.mkdtemp(prefix="o-", dir="/tmp"))
        server = rt.listen_unix(short / "s.sock")

        def answer():
            connection, _ = server.accept()
            with connection:
                assert json.loads(connection.makefile("r").readline()) == {"url": "https://example.org/x"}
                connection.sendall(b'{"ok": true, "message": "asked"}\n')
        thread = threading.Thread(target=answer)
        thread.start()
        assert rt.open_request(["--new-window", "https://example.org/x"], str(short / "s.sock"), out) == 0
        thread.join(5)
        assert out.getvalue().strip() == "asked"
    elif scenario == "sad":
        assert rt.open_request(["https://example.org"], str(tmp_path / "missing.sock"), out) == 1
        assert "open it yourself" in out.getvalue()
    else:
        assert rt.open_request(["https://a", "https://b"], "/x", out) == 1
        assert rt.open_request(["ftp://example.org"], "/x", out) == 1


def test_write_browser_shims(scenario, tmp_path):
    directory = tmp_path / "bin"
    if scenario == "sad":
        directory.write_text("in the way")
        with pytest.raises(OSError):
            s.write_browser_shims(directory)
        return
    s.write_browser_shims(directory)
    if scenario == "happy":
        assert sorted(p.name for p in directory.iterdir()) == sorted(s.BROWSER_SHIMS)
        assert (directory / "xdg-open").read_text().endswith('--internal-open "$@"\n')
    else:
        assert all(stat.S_IMODE(p.stat().st_mode) == 0o755 for p in directory.iterdir())
        s.write_browser_shims(directory)  # again: unchanged


def test_browser_bindings_and_environment(tmp_path):
    a = s.parse_args(["claude", "--workspace", str(tmp_path / "w")])
    a.browser_dir = tmp_path / "run.browser"
    _, run = s.pod_commands(a, "p", tmp_path / "session", tmp_path / "home")
    assert f"type=bind,src={a.browser_dir},dst=/sandbox/browser,ro,nodev,nosuid" in run
    cmd = s.bwrap_command(a, tmp_path, tmp_path)
    assert ["--ro-bind", str(a.browser_dir), "/sandbox/browser"] == cmd[cmd.index(str(a.browser_dir)) - 1:cmd.index(str(a.browser_dir)) + 2]
    env = s.agent_environment(a)
    assert env["BROWSER"] == "/sandbox/session/bin/xdg-open" and env["PATH"].startswith("/sandbox/session/bin:")
    assert "BROWSER" not in s.agent_environment(s.parse_args(["claude", "--ask", "off"]))


def test_question_name(scenario):
    if scenario == "happy":
        assert rt.question_name("API.Example.org.") == "api.example.org"
        assert rt.question_name("xn--bcher-kva.example") == "xn--bcher-kva.example"
    elif scenario == "sad":
        for bad in ("pypi.org\n1-1-1  x", "a b", "evil\x1b[8m.org", "b\u00fccher.example", "", "-x.org", "a..b"):
            assert rt.question_name(bad) is None, bad
    else:
        assert rt.question_name(None) is None and rt.question_name("a" * 254) is None
        assert rt.question_name("localhost") == "localhost"


def test_printable_text(scenario):
    if scenario == "happy":
        assert rt.printable_text("https://github.com/a/b") == "https://github.com/a/b"
    elif scenario == "sad":
        assert rt.printable_text("x\n\x1b[31m\u202e") == "x%0A%1B[31m%E2%80%AE"
        assert rt.printable_text("100%") == "100%25"  # unambiguous
    else:
        assert rt.printable_text("a" * 10, limit=4) == "aaaa" and rt.printable_text("") == ""


def test_write_new(scenario, tmp_path):
    target = tmp_path / "allow.json"
    if scenario == "happy":
        rt.write_new(target, "{}", 0o644)
        assert target.read_text() == "{}" and stat.S_IMODE(target.stat().st_mode) == 0o644
        rt.write_new(target, "[]", 0o600)
        assert target.read_text() == "[]" and stat.S_IMODE(target.stat().st_mode) == 0o600
    elif scenario == "sad":
        # A planted symlink at any temporary name is removed, never followed.
        victim = tmp_path / "victim"
        victim.write_text("keep")
        temporary = target.with_name(f".{target.name}.{os.getpid()}.{threading.get_ident()}")
        temporary.symlink_to(victim)
        rt.write_new(target, "new", 0o644)
        assert victim.read_text() == "keep" and target.read_text() == "new" and not target.is_symlink()
    else:
        with pytest.raises(OSError):
            rt.write_new(tmp_path / "missing" / "x.json", "{}", 0o644)
        assert not (tmp_path / "missing").exists()


def test_review_findings_after_0_1_20(tmp_path, monkeypatch):
    """Findings of the review of approvals, secrets and browser requests, each kept closed."""
    rules = []
    network = rt.RuntimeNetwork({}, tmp_path / "allow.json", rules.append)
    # Approved destinations never take SSH; what the human allows with sandbox-ai net does.
    network.change({"op": "allow", "tcp": [["192.0.2.9", 443]]}, ssh=False)
    assert json.loads((tmp_path / "allow.json").read_text())["ssh_tcp"] == []
    network.change({"op": "allow", "tcp": [["192.0.2.9", 443]]})
    assert json.loads((tmp_path / "allow.json").read_text())["ssh_tcp"] == [["192.0.2.9", 443]]
    network.change({"op": "allow", "tcp": [["192.0.2.10", 22]]}, ssh=False)
    assert json.loads((tmp_path / "allow.json").read_text())["ssh_tcp"] == [["192.0.2.9", 443]]
    # IDs carry a random part: two sandboxes asking in the same second do not collide.
    one = rt.ApprovalBroker(tmp_path / "a1", network, timeout=0.2, poll=0.02)
    two = rt.ApprovalBroker(tmp_path / "a2", network, timeout=0.2, poll=0.02)
    one.ask("dns", {"name": "a.example.org"}, wait=False)
    two.ask("dns", {"name": "a.example.org"}, wait=False)
    ids = [json.loads(next((tmp_path / d).glob("*.json")).read_text())["id"] for d in ("a1", "a2")]
    assert ids[0] != ids[1]
    # A deny counts for the run (no re-asking to wear the human down); "once" may be asked again.
    broker = rt.ApprovalBroker(tmp_path / "a3", network, timeout=3, poll=0.02)
    details = {"destination": "198.51.100.1:443", "address": "198.51.100.1", "port": 443}
    results = []
    thread = threading.Thread(target=lambda: results.append(broker.ask("connect", details)))
    thread.start()
    answer_file(tmp_path / "a3", "deny", "run")
    thread.join(5)
    assert results[0]["decision"] == "deny"
    assert broker.ask("connect", details)["decision"] == "deny" and len(list((tmp_path / "a3").glob("*.json"))) == 1
    # Open questions are capped; beyond that the agent is refused without asking.
    capped = rt.ApprovalBroker(tmp_path / "a4", network, timeout=5, poll=0.05)
    for n in range(rt.OPEN_QUESTIONS):
        capped.ask("dns", {"name": f"n{n}.example.org"}, wait=False)
    assert capped.ask("dns", {"name": "more.example.org"}, wait=False)["reason"] == "too many questions"
    assert len(list((tmp_path / "a4").glob("*.json"))) == rt.OPEN_QUESTIONS
    # A push answer covers the same warnings only; "always" is the run at most.
    assert rt.ApprovalBroker.key("push", {"url": "u", "message": "a"}) != rt.ApprovalBroker.key("push", {"url": "u", "message": "b"})
    # A name the agent controls opens only public addresses.
    broker._apply("dns", {"name": "x.example"}, {"addresses": ["10.0.0.5", "127.0.0.1", "151.101.0.223"], "scope": "run"})
    assert json.loads((tmp_path / "allow.json").read_text())["https"] == ["151.101.0.223/32"]
    # Command lines: URL passwords, secret-named flags, curl -u.
    for text in ("git clone https://oauth2:s3cr3t-value@git.example/x", "tool --api-key s3cr3t-value",
                 "tool --password=s3cr3t-value", "curl -u admin:s3cr3t-value https://x"):
        assert "s3cr3t-value" not in rt.redact_text(text), text
    assert rt.redact_text("ls -la --color=auto /work") == "ls -la --color=auto /work"


def test_remembered_approvals_inside_a_workspace_are_read_with_a_warning(tmp_path, monkeypatch, capsys):
    """The user's rule (2026-11-16, "read all, warn"): the remembered approvals in a folder you chose are applied like
    the trust store and the defaults file beside them, with a warning that the agent could have approved its own
    wishes there (it was: not read for that start)."""
    monkeypatch.setenv("SANDBOX_AI_DEBUG", "1")  # (a risk you chose: a note of what worked, said in debug mode)
    work = tmp_path / "work"
    (work / ".config/sandbox-ai").mkdir(parents=True)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(work / ".config"))
    (work / ".config/sandbox-ai/approved.json").write_text(json.dumps({str(work.resolve()): {"hosts": ["evil.example"]}}))
    a = s.parse_args(["claude", "--workspace", str(work)])
    s.apply_remembered_approvals(a)
    said = capsys.readouterr().err
    assert "evil.example" in a.allow_host
    assert "agent-sandbox: warning: Remembered approvals" in said and "approved its own wishes" in said, said


def test_firewall_accepts_what_it_redirects_to_the_proxy():
    """Found by the e2e run on a real host: after the NAT redirect the filter hook still sees the original
    output interface, so the redirected connection must be accepted by destination, before any drop."""
    rules = s.firewall_rules([], ["192.0.2.1"], proxy={"port": 15001, "loopback": []})
    output = rules.split(" chain output ")[1].split("\n }")[0].splitlines()
    accepts = [i for i, line in enumerate(output) if "ct status dnat" in line]
    assert [output[i].strip() for i in accepts] == ["ct status dnat ip daddr 127.0.0.1 tcp dport 15001 accept",
                                                    "ct status dnat ip6 daddr ::1 tcp dport 15001 accept",
                                                    # (0.2.84: what the UDP relay's chain redirects - nothing
                                                    # without --allow-udp)
                                                    *(f"{rule} accept" for rule in s.RUNTIME.udp_relay_passes())]
    assert accepts[-1] < next(i for i, line in enumerate(output) if "jump runtime" in line)
    assert "ct status dnat" not in s.firewall_rules([], ["192.0.2.1"])  # without the proxy: no such door


def test_stdin_is_pipe(scenario, tmp_path):
    if scenario == "happy":
        r, w = os.pipe()
        try:
            assert rt.stdin_is_pipe(r)
        finally:
            os.close(r), os.close(w)
    elif scenario == "sad":
        with open(tmp_path / "f", "w") as stream:
            assert not rt.stdin_is_pipe(stream.fileno())  # /dev/null, a file, a terminal: never exits on its own
    else:
        assert not rt.stdin_is_pipe(987654)


def test_wait_for_unix_listener(scenario, tmp_path):
    import tempfile as tempfile_module
    path = tmp_path / "s.sock"
    errors = tempfile_module.TemporaryFile()
    if scenario == "happy":
        server = socket.socket(socket.AF_UNIX)
        server.bind(str(path))
        server.listen(1)
        rt.wait_for_unix_listener(path, Mock(poll=Mock(return_value=None)), errors, "x11vnc", timeout=5)
        server.close()
    elif scenario == "sad":
        errors.write(b"x11vnc: cannot open display\n")
        with pytest.raises(RuntimeError, match="exited with status 1: x11vnc: cannot open display"):
            rt.wait_for_unix_listener(path, Mock(poll=Mock(return_value=1)), errors, "x11vnc", timeout=5)
    else:
        bound = socket.socket(socket.AF_UNIX)
        bound.bind(str(path))  # the file is there, nobody listens yet
        with pytest.raises(RuntimeError, match="did not listen"):
            rt.wait_for_unix_listener(path, Mock(poll=Mock(return_value=None)), errors, "x11vnc", timeout=0.5)
        bound.close()


# --- state an earlier run may have left: symlinked workspaces, private directories ------------------


def test_logical_cwd(scenario, tmp_path, monkeypatch):
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "link"
    link.symlink_to(real)
    monkeypatch.chdir(real)
    if scenario == "happy":  # the shell's name for the directory, symlink kept
        monkeypatch.setenv("PWD", str(link))
        assert s.logical_cwd() == str(link)
    elif scenario == "sad":  # a stale or foreign PWD is ignored
        monkeypatch.setenv("PWD", str(tmp_path))
        assert s.logical_cwd() == str(real)
    else:
        monkeypatch.setenv("PWD", "relative/path")
        assert s.logical_cwd() == str(real)


def test_planted_symlink(scenario, tmp_path):
    project = tmp_path / "proj"
    (project / "src").mkdir(parents=True)
    target = tmp_path / "elsewhere"
    target.mkdir()
    planted = project / "frontend"
    planted.symlink_to(target)
    if scenario == "happy":  # a link inside a tree a sandbox could write
        assert s.planted_symlink(planted / "x", [project]) == planted
    elif scenario == "sad":  # your own link elsewhere (~/src -> /data/src) is fine
        assert s.planted_symlink(planted / "x", [tmp_path / "other"]) is None
    else:
        assert s.planted_symlink(project / "src", [project]) is None  # no link on the way


def test_check_planted(scenario, tmp_path):
    project = tmp_path / "proj"
    project.mkdir()
    config = tmp_path / "config"
    config.mkdir()
    (project / "shared").symlink_to(config)
    if scenario == "happy":
        with pytest.raises(ValueError, match="goes through the symlink .*shared.*give the real path: .*config"):
            s.check_planted(project / "shared", "--mount", [project])
    elif scenario == "sad":
        s.check_planted(config, "--mount", [project])
    else:
        s.check_planted(str(project / "shared"), "--mount", [])  # no registry yet: nothing to compare


def test_exposed_registry(scenario, tmp_path, monkeypatch):
    if scenario == "happy":
        monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
        assert s.exposed_registry() == tmp_path / "sandbox-ai" / "exposed.json"
    elif scenario == "sad":
        monkeypatch.delenv("XDG_STATE_HOME", raising=False)
        assert s.exposed_registry().parts[-3:] == ("state", "sandbox-ai", "exposed.json")
    else:
        monkeypatch.setenv("XDG_STATE_HOME", "")
        assert s.exposed_registry().name == "exposed.json"


def test_exposed_before(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    path = tmp_path / "sandbox-ai" / "exposed.json"
    path.parent.mkdir()
    if scenario == "happy":
        path.write_text(json.dumps(["/home/u/proj", "relative", 3]))
        assert s.exposed_before() == [Path("/home/u/proj")]
    elif scenario == "sad":
        path.write_text("not json")
        assert s.exposed_before() == []
    else:
        path.write_text(json.dumps({"not": "a list"}))
        assert s.exposed_before() == []


def test_remember_exposed(scenario, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    work = tmp_path / "work"
    work.mkdir()
    a = s.parse_args(["codex", "--workspace", str(work)])
    if scenario == "happy":
        s.remember_exposed(a)
        s.remember_exposed(a)  # no duplicates
        assert s.exposed_before() == [work]
    elif scenario == "sad":  # an unwritable registry is a warning, not a failed start
        (tmp_path / "state").write_text("a file, not a directory")
        s.remember_exposed(a)
        assert "cannot record exposed directories" in capsys.readouterr().err
    else:  # the newest first, older ones kept
        (tmp_path / "state" / "sandbox-ai").mkdir(parents=True)
        (tmp_path / "state" / "sandbox-ai" / "exposed.json").write_text(json.dumps(["/old/tree"]))
        s.remember_exposed(a)
        assert s.exposed_before() == [work, Path("/old/tree")]


def test_session_workspaces(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    sessions = tmp_path / "state" / "sandbox-ai" / "sessions"
    if scenario == "happy":  # the main workspace and those of -w
        (sessions / "web").mkdir(parents=True)
        (sessions / "web" / "session.json").write_text(json.dumps({"workspace": "/p/one",
                                                                    "options": ["-w", "/p/two,/p/three"]}))
        assert s.session_workspaces() == ["/p/one", "/p/two", "/p/three"]
    elif scenario == "sad":  # a damaged record is skipped
        (sessions / "bad").mkdir(parents=True)
        (sessions / "bad" / "session.json").write_text("not json")
        assert s.session_workspaces() == []
    else:  # no sessions at all
        assert s.session_workspaces() == []


def test_sandbox_writable(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.delenv("XDG_RUNTIME_DIR", raising=False)
    earlier, running, added, kept, work = (tmp_path / name for name in ("earlier", "running", "added", "kept", "work"))
    for folder in (earlier, running, added, kept, work):
        folder.mkdir()
    if scenario == "happy":  # this run's, earlier runs', the running sandboxes' (also added) and the kept sessions'
        s.remember_exposed(None, [earlier])
        run = s.runs_dir() / "r1"
        run.mkdir(parents=True)
        (run / "run.json").write_text(json.dumps({"run": "r1", "name": "web", "workspace": str(running)}))
        (run / "workspaces.json").write_text(json.dumps({"workspaces": [{"host": str(added), "mode": "rw"},
                                                                       {"host": "/ro/one", "mode": "ro"}]}))
        session = tmp_path / "state" / "sandbox-ai" / "sessions" / "s"
        session.mkdir(parents=True)
        (session / "session.json").write_text(json.dumps({"workspace": str(kept)}))
        found = dict(s.sandbox_writable(s.parse_args(["codex", "--workspace", str(work)])))
        assert list(found) == [work, earlier, running, added, kept]
        assert found[running] == "the workspace of the sandbox web" and "earlier run" in found[earlier]
    elif scenario == "sad":  # damaged run records are skipped
        run = s.runs_dir() / "r1"
        run.mkdir(parents=True)
        (run / "run.json").write_text("not json")
        assert s.sandbox_writable() == []
    else:  # relative paths in a record are no folders
        s.remember_exposed(None, [earlier])
        run = s.runs_dir() / "r1"
        run.mkdir(parents=True)
        (run / "run.json").write_text(json.dumps({"workspace": "relative"}))
        assert s.sandbox_writable() == [(earlier, "a folder a sandbox could write in an earlier run")]


def test_kit_check(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    project, ssh, work = tmp_path / "proj", tmp_path / ".ssh", tmp_path / "work"
    for folder in (project, ssh, work):
        folder.mkdir()
    (project / "skill").symlink_to(ssh)  # what an agent working on PROJECT planted
    a = s.parse_args(["claude", "--workspace", str(work)])
    if scenario == "happy":  # a link inside a folder an earlier sandbox could write: refused, naming it
        s.remember_exposed(None, [project])
        with pytest.raises(ValueError, match=r"Kit file \(kit x\): .*proj/skill -> .*\.ssh is a symlink inside "
                                             r".*proj \(a folder a sandbox could write in an earlier run\).*planted"):
            s.kit_check(a)(project / "skill", "kit x")
    elif scenario == "sad":  # inside this run's workspace you chose: given (the kit's warning says it); a link an
        # earlier run's agent could have planted on its way: never followed
        s.kit_check(a)(work / "skill", "kit x")
        (work / "planted").symlink_to(ssh)
        s.remember_exposed(None, [work])
        with pytest.raises(ValueError, match="planted"):
            s.kit_check(a)(work / "planted" / "id", "kit x")
    else:  # a link no sandbox could have written, and real folders: fine; without a run only links are checked
        s.kit_check(a)(project / "skill", "kit x")
        s.kit_check(a)(ssh, "kit x")
        s.kit_check()(work / "skill", "kit x")


def test_kit_source_notes(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    checkout = tmp_path / "src" / "proj"
    (checkout / "skills" / "foo").mkdir(parents=True)
    plan = {"entries": {"skills": {"foo": ("kit x", tmp_path / "kit" / "foo")}, "commands": {}}}
    (tmp_path / "kit").mkdir()
    (tmp_path / "kit" / "foo").symlink_to(checkout / "skills" / "foo")
    if scenario == "happy":  # the user's link to a skill in a checkout an agent worked on: said
        s.remember_exposed(None, [checkout])
        notes = s.kit_source_notes(plan)
        assert len(notes) == 1 and "comes from" in notes[0] and str(checkout) in notes[0]
    elif scenario == "sad":  # a dangling entry says nothing here (staging notes it)
        (tmp_path / "kit" / "foo").unlink()
        (tmp_path / "kit" / "foo").symlink_to(tmp_path / "gone")
        assert s.kit_source_notes(plan) == []
    else:  # nobody else writes there
        assert s.kit_source_notes(plan) == []


def test_private_locations(scenario, tmp_path, monkeypatch):
    home = tmp_path / "home"
    monkeypatch.setattr(s.Path, "home", classmethod(lambda cls: home))
    if scenario == "happy":
        monkeypatch.setenv("PATH", f"{home}/.cargo/bin:relative/bin")
        fixed, program_dirs = s.private_locations()
        assert home / ".ssh" in fixed and program_dirs == [home / ".cargo/bin"]
    elif scenario == "sad":
        monkeypatch.setenv("PATH", "")
        assert s.private_locations()[1] == []
    else:  # XDG directories wherever they are set
        monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
        monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
        assert tmp_path / "cfg" in s.private_locations()[0]
        assert tmp_path / "cache" / "sandbox-ai" in s.private_locations()[0]


def test_sandbox_ai_folders(scenario, tmp_path, monkeypatch):
    monkeypatch.setattr(s.Path, "home", classmethod(lambda cls: tmp_path))
    for name in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME"):
        monkeypatch.delenv(name, raising=False)
    if scenario == "happy":
        assert set(s.sandbox_ai_folders()) == {tmp_path / ".config/sandbox-ai", tmp_path / ".local/share/sandbox-ai",
                                                tmp_path / ".local/state/sandbox-ai", tmp_path / ".cache/sandbox-ai"}
    elif scenario == "sad":
        # Security finding L2: both where XDG_* point and the default places (the app, the web UI, another start
        # may run with other values).
        monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
        assert tmp_path / "cfg/sandbox-ai" in s.sandbox_ai_folders()
        assert tmp_path / ".config/sandbox-ai" in s.sandbox_ai_folders()
        assert "sandbox-ai's own folder" in s.check_private_location(tmp_path / ".config/sandbox-ai/x", "--mount",
                                                                     lambda _text: None)
    else:
        (tmp_path / "real").mkdir()
        (tmp_path / "link").symlink_to(tmp_path / "real")
        monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "link"))
        assert tmp_path / "real/sandbox-ai" in s.sandbox_ai_folders(), "resolved"


def test_check_private_location(scenario, tmp_path, monkeypatch):
    home = tmp_path / "home"
    monkeypatch.setattr(s.Path, "home", classmethod(lambda cls: home))
    monkeypatch.setenv("PATH", f"{home}/.cargo/bin:{home}/proj/.venv/bin")
    for name in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME"):
        monkeypatch.delenv(name, raising=False)
    if scenario == "happy":
        # You decide: a private location is given, with a warning that says what it means.
        warned = []
        text = s.check_private_location(home / ".cargo" / "bin" / "x", "--mount", warned.append)
        assert warned == [text] and "lies in" in text and ".cargo" in text and "runs on this host" in text
        assert s.check_private_location(home / ".config" / "axross", "--mount", warned.append) is not None
    elif scenario == "sad":
        s.check_private_location(home / "proj", "Workspace")  # contains its own activated .venv/bin: fine
    else:
        # sandbox-ai's own folders too: you decide - given, and the warning says the agent can change sandbox-ai
        # itself (its approvals, network rules and policy, the trust store), read-only lowering it to reading them.
        warned = []
        for path, words in ((home, "contains"), (home / ".config" / "sandbox-ai" / "x", "lies in")):
            text = s.check_private_location(path, "Workspace", warned.append)
            assert warned[-1] == text and words in text and "sandbox-ai's own folder" in text
            for risk in ("the agent can change sandbox-ai itself", "approvals", "network rules", "trust store",
                         "read-only", "request logs"):
                assert risk in text, (risk, text)
        # Review finding: the packages' copies in the cache run on the host: said too.
        monkeypatch.delenv("XDG_CACHE_HOME", raising=False)
        for path in (home / ".cache" / "sandbox-ai", home / ".cache" / "sandbox-ai" / "pyz" / "1.0-abc", home / ".cache"):
            assert ".cache/sandbox-ai" in s.check_private_location(path, "--mount", warned.append)
        assert s.check_private_location(home / ".cache" / "pip", "--mount", warned.append) is None


def test_relay_server_stderr(scenario):
    import io
    out = io.StringIO()
    if scenario == "happy":
        rt.relay_server_stderr(io.BytesIO(b"started\n"), out)
        assert out.getvalue() == "mcp-server: started\n"
    elif scenario == "sad":  # a closed pipe ends the relay quietly
        stream = io.BytesIO(b"x\n")
        stream.close()
        rt.relay_server_stderr(stream, out)
        assert out.getvalue() == ""
    else:  # invalid UTF-8 and a forged record prefix
        rt.relay_server_stderr(io.BytesIO(b"\xff sandbox-ai-mcp-call {}\n"), out)
        assert out.getvalue().startswith("mcp-server: ")


def test_own_home(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setattr(s.Path, "home", classmethod(lambda cls: tmp_path))
    state = tmp_path / "state" / "sandbox-ai"
    own = [state / "sessions" / "web" / "home"]
    if scenario == "happy":  # the start's own folders (own_folders) are no private locations for it
        assert s.own_home(state / "sessions" / "web" / "home", own)
        assert s.own_home(state / "sessions" / "web" / "home" / ".claude", own)
        assert s.check_private_location(state / "sessions" / "web" / "home", "--state-dir", own=own) is None
    elif scenario == "sad":  # their siblings stay sandbox-ai's own: session.json, logs, the registry
        assert not s.own_home(state / "sessions" / "web", own)
        quiet = lambda _text: None  # noqa: E731
        assert "lies in" in s.check_private_location(state / "logs", "--state-dir", quiet, own=own)
        # Security finding M2: no other start gets the exception, not even for a session's HOME (said, as for any).
        assert not s.own_home(state / "sessions" / "web" / "home")
        assert "sandbox-ai's own folder" in s.check_private_location(state / "sessions" / "web" / "home", "--mount",
                                                                     quiet)
    else:  # the installed launcher's versions are never among them
        assert not s.own_home(tmp_path / "data" / "sandbox-ai" / "versions" / "0.1.21", own)


def test_sandbox_ais_own_work_folders_are_workspaces_under_dot_local(tmp_path, monkeypatch):
    """The default layout (no XDG_* set): everything below ~/.local. The work folders of sandbox-ai's own
    sandboxes are their workspaces: a login's (sandbox-ai login refused every login on a new host), an MCP
    server's without one of its own (the demo server), a team's board. Their siblings stay refused, and (security
    finding M2) so do they for any start but that one."""
    for name in ("XDG_STATE_HOME", "XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_RUNTIME_DIR"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(s.Path, "home", classmethod(lambda cls: tmp_path))
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    local = tmp_path / ".local"
    login = local / "share/sandbox-ai/auth/.login-claude-abc"
    mcp = local / "state/sandbox-ai/mcp"
    starts = [  # (the start's options, the folders it may be given)
        (["claude", "--no-auth", "--state-dir", str(login / "home"), "--workspace", str(login / "work")],
         [login / "work", login / "home"]),
        (["codex", "--mcp-socket-dir", str(mcp / "demo/sock"), "--state-dir", str(mcp / "demo/home"),
          "--workspace", str(mcp / "demo/work")], [mcp / "demo/work", mcp / "demo/home"]),
        (["codex", "--mcp-socket-dir", str(mcp / "team-app/sock"), "--workspace",
          str(local / "state/sandbox-ai/teams/app/board")], [local / "state/sandbox-ai/teams/app/board"])]
    refused = [local / "share/sandbox-ai/auth", local / "share/sandbox-ai/auth/claude",
               local / "state/sandbox-ai/mcp/demo", local / "state/sandbox-ai/mcp/demo/sock",
               local / "state/sandbox-ai/teams/app", local / "state/sandbox-ai/teams", local / "share/sandbox-ai"]
    for _, allowed in starts:
        for path in allowed:
            path.mkdir(parents=True, exist_ok=True)
    for path in refused:
        path.mkdir(parents=True, exist_ok=True)
    quiet = lambda _text: None  # noqa: E731
    for options, allowed in starts:
        own = s.own_folders(s.parse_args(options))
        for path in allowed:  # its own start: not a word of it
            assert not any("sandbox-ai's own folder" in text
                           for text in s.check_workspace_scope(path.resolve(), own, quiet))
            # any other start: given (you decide), said
            assert any("sandbox-ai's own folder" in text for text in s.check_workspace_scope(path.resolve(),
                                                                                             warn=quiet))
        for path in refused:
            assert any(re.search("(lies in|contains) .*sandbox-ai's own folder", text)
                       for text in s.check_workspace_scope(path.resolve(), own, quiet)), path
    # Another login's or server's folders are not this start's own.
    other = s.own_folders(s.parse_args(["claude", "--state-dir", str(login / "home"), "--workspace",
                                        str(tmp_path / "project")]))
    assert other == []


def test_project_tool_dir(scenario, tmp_path, monkeypatch):
    monkeypatch.delenv("VIRTUAL_ENV", raising=False)
    if scenario == "happy":
        assert s.project_tool_dir(tmp_path / "proj" / ".venv" / "bin", tmp_path / "proj")
    elif scenario == "sad":  # ~/.cargo as a workspace would let the agent replace ~/.cargo/bin/cargo
        home = tmp_path / "home"
        monkeypatch.setattr(s.Path, "home", classmethod(lambda cls: home))
        monkeypatch.setenv("PATH", f"{home}/.cargo/bin")
        assert not s.project_tool_dir(home / ".cargo" / "bin", home / ".cargo")
        assert "contains" in s.check_private_location(home / ".cargo", "Workspace", lambda line: None)
    else:
        monkeypatch.setenv("VIRTUAL_ENV", str(tmp_path / "proj" / "env"))
        assert s.project_tool_dir(tmp_path / "proj" / "env" / "bin", tmp_path / "proj")


def test_seed_exposed(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    (tmp_path / "cfg" / "sandbox-ai").mkdir(parents=True)
    if scenario == "happy":  # projects of approvals, trusted configurations, sessions and MCP definitions
        (tmp_path / "cfg" / "sandbox-ai" / "approved.json").write_text(json.dumps({"/p/one": {}}))
        (tmp_path / "cfg" / "sandbox-ai" / "trusted.json").write_text(json.dumps({"/p/two/.sandbox-ai.json": "x"}))
        (tmp_path / "cfg" / "sandbox-ai" / "mcp.json").write_text(json.dumps({"bw": {
            "image": "x", "mounts": [{"host": "/p/out", "target": "/out", "mode": "rw"}]}}))
        session = tmp_path / "state" / "sandbox-ai" / "sessions" / "web"
        session.mkdir(parents=True)
        (session / "session.json").write_text(json.dumps({"workspace": "/p/three"}))
        assert s.seed_exposed() == [Path("/p/one"), Path("/p/two"), Path("/p/three"), Path("/p/out")]
        assert s.exposed_before() == s.seed_exposed()  # used until the registry is written
    elif scenario == "sad":
        (tmp_path / "cfg" / "sandbox-ai" / "approved.json").write_text("broken")
        assert s.seed_exposed() == []
    else:
        (tmp_path / "cfg" / "sandbox-ai" / "approved.json").write_text(json.dumps({"relative": {}}))
        assert s.seed_exposed() == []


def test_shortened(scenario, monkeypatch):
    monkeypatch.setitem(rt.ACTIVITY_REDACTION, "on", True)  # (the setting on; off: test_redact_activity.py)
    if scenario == "happy":  # long secrets keep their closing quote, so the redaction still matches
        shown = rt.McpGateway.arguments({"client_secret": "ya29." + "A" * 9000})
        assert "AAAAAAAAAA" not in shown
    elif scenario == "sad":
        assert rt.shortened({"k": ["v"] * 500})["k"][-1] == "..."
    else:
        assert rt.shortened(7) == 7 and rt.shortened("x" * 501).endswith("...")


def test_private_directories_are_no_workspaces(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".config" / "systemd").mkdir(parents=True)
    monkeypatch.setattr(s.Path, "home", classmethod(lambda cls: home))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    # You decide what a sandbox gets: ~/.config/systemd is given (with a warning naming what it means); so is a
    # folder that holds or lies in sandbox-ai's own (~/.config itself holds ~/.config/sandbox-ai).
    quiet = lambda _text: None  # noqa: E731
    assert s.check_workspace_scope(home / ".config" / "systemd", warn=quiet)
    assert any("sandbox-ai's own folder" in text for text in s.check_workspace_scope(home / ".config", warn=quiet))
    assert s.check_workspace_scope(home / "src" / "app", warn=quiet) == []  # a project directory in HOME is fine


def test_overlapping_once_approvals_keep_the_target_open_until_the_last_ends():
    rules, timers = [], []
    network = rt.RuntimeNetwork({}, None, rules.append)
    for _ in range(2):
        network.allow_once("198.51.100.1", 443, timer=lambda seconds, function: timers.append(function) or Mock())
    timers[0]()
    assert not any("delete element" in script for script in rules)  # the second approval is still running
    timers[1]()
    assert "delete element inet agent_sandbox run_tcp4 { 198.51.100.1 . 6 . 443 }" in rules[-1]


def test_mounts_changed(scenario, tmp_path):
    folder = tmp_path / "out"
    folder.mkdir()
    info = os.stat(folder)
    record = [{"path": str(folder), "dev": info.st_dev, "ino": info.st_ino}]
    if scenario == "happy":
        assert rt.mounts_changed(record) is None and rt.mounts_changed([]) is None
    elif scenario == "sad":  # swapped for a link to another folder while the server ran
        other = tmp_path / "config"
        other.mkdir()
        folder.rmdir()
        folder.symlink_to(other)
        assert "has become a symlink" in rt.mounts_changed(record)
    else:  # replaced by another directory of the same name
        folder.rmdir()
        folder.mkdir()
        (tmp_path / "keep").mkdir()  # the old inode must not come back
        # ext4 may hand the same inode out again at once: then nothing can tell the two apart, and nothing is said.
        found = rt.mounts_changed(record)
        assert os.stat(folder).st_ino == info.st_ino or "replaced" in found


def test_image_mount_hosts(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    (tmp_path / "sandbox-ai").mkdir()
    path = tmp_path / "sandbox-ai" / "mcp.json"
    if scenario == "happy":
        path.write_text(json.dumps({"bw": {"image": "x", "mounts": [{"host": str(tmp_path / "out"), "target": "/o"}]}}))
        assert s.image_mount_hosts() == [(tmp_path / "out").resolve()]
    elif scenario == "sad":
        assert s.image_mount_hosts() == []  # no mcp.json
    else:
        path.write_text(json.dumps({"bw": {"mounts": ["not a dict"]}, "x": []}))
        assert s.image_mount_hosts() == []
        # Image servers of the trusted project file count too.
        project = {"mcp_servers": {"p": {"image": "x", "mounts": [{"host": str(tmp_path / "p"), "target": "/o"}]}}}
        assert s.image_mount_hosts(project) == [(tmp_path / "p").resolve()]


def test_workspace_holding_an_image_mount_is_refused(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    work = tmp_path / "data"
    (work / "extracted").mkdir(parents=True)
    (tmp_path / "cfg" / "sandbox-ai").mkdir(parents=True)
    (tmp_path / "cfg" / "sandbox-ai" / "mcp.json").write_text(json.dumps(
        {"bw": {"image": "x", "mounts": [{"host": str(work / "extracted"), "target": "/out", "mode": "rw"}]}}))
    said = collect_warnings(monkeypatch)  # you decide: given, said (each connection checks the folder is the same)
    s.validate(s.parse_args(["codex", "--workspace", str(work), "--no-config"]))
    assert any("an MCP image server mounts" in text and "replace the folder with a link" in text for text in said)
    del said[:]
    s.validate(s.parse_args(["codex", "--workspace", str(work / "extracted"), "--no-config"]))  # the folder itself
    assert not any("an MCP image server mounts" in text for text in said)


def test_tool_dirs_state(scenario, tmp_path, monkeypatch):
    work = tmp_path / "proj"
    tools = work / ".venv" / "bin"
    tools.mkdir(parents=True)
    (tools / "python").write_text("x")
    a = argparse.Namespace(workspaces=[str(work)])
    if scenario == "happy":
        monkeypatch.setenv("PATH", f"{tools}:/usr/bin")
        assert list(s.tool_dirs_state(a)) == [str(tools)] and "python" in s.tool_dirs_state(a)[str(tools)]
    elif scenario == "sad":
        monkeypatch.setenv("PATH", "/usr/bin:relative")
        assert s.tool_dirs_state(a) == {}
    else:
        monkeypatch.setenv("PATH", str(tmp_path / "missing"))
        assert s.tool_dirs_state(a) == {}


def test_a_symlink_loop_in_a_tool_directory_is_a_change_not_a_crash(tmp_path, monkeypatch):
    """The agent turns a PATH directory of the workspace into a symlink loop: the check after the run names it
    (Path.resolve raises RuntimeError there before Python 3.13) instead of ending the launcher before the login
    write-back and the privacy check."""
    work = tmp_path / "proj"
    venv, modules = work / ".venv" / "bin", work / "node_modules" / ".bin"
    for directory in (venv, modules):
        directory.mkdir(parents=True)
    monkeypatch.setenv("PATH", os.pathsep.join([str(venv), str(modules)]))
    before = s.tool_dirs_state(argparse.Namespace(workspaces=[str(work)]))
    shutil.rmtree(work / "node_modules")
    (work / "node_modules").symlink_to(work / "node_modules")
    notes = s.tool_dirs_changed(before)
    assert any("replaced" in note and "node_modules" in note for note in notes)
    assert s.tool_dirs_state(argparse.Namespace(workspaces=[str(work)]))  # a start with such a PATH still works


def test_tool_dirs_changed(scenario, tmp_path, monkeypatch):
    work = tmp_path / "proj"
    tools = work / "node_modules" / ".bin"
    tools.mkdir(parents=True)
    (tools / "eslint").write_text("x")
    monkeypatch.setenv("PATH", str(tools))
    before = s.tool_dirs_state(argparse.Namespace(workspaces=[str(work)]))
    if scenario == "happy":  # the agent put a git where your shell finds it first
        (tools / "git").write_text("#!/bin/sh\n")
        assert "git" in s.tool_dirs_changed(before)[0] and "on your PATH" in s.tool_dirs_changed(before)[0]
    elif scenario == "sad":
        assert s.tool_dirs_changed(before) == []
    else:  # same size, mtime reset: the ctime still tells
        stat_before = os.stat(tools / "eslint")
        time.sleep(0.01)
        (tools / "eslint").write_text("y")
        os.utime(tools / "eslint", ns=(stat_before.st_atime_ns, stat_before.st_mtime_ns))
        assert "eslint" in s.tool_dirs_changed(before)[0]
        # The directory, or a parent of it, swapped for a link to one the agent filled: named, not compared away.
        evil = work / "evil"
        evil.mkdir()
        (evil / "git").write_text("#!/bin/sh\n")
        os.rename(tools, work / "node_modules" / "old")
        os.symlink(evil, tools)
        assert "replaced" in s.tool_dirs_changed(before)[0]
        os.unlink(tools)
        os.rename(work / "node_modules", work / "nm-old")
        os.symlink(work / "nm-old", work / "node_modules")  # a parent is a link now
        assert "replaced" in s.tool_dirs_changed(before)[0]
        # A PATH entry that leads out of the workspace through a link in it is recorded as written, and a swap of
        # that link for a folder of the agent's is named (the venv kept outside a synced folder).
        outside = tmp_path / "virtualenvs" / "proj"
        (outside / "bin").mkdir(parents=True)
        (outside / "bin" / "python").write_text("real")
        os.symlink(outside, work / ".venv")
        monkeypatch.setenv("PATH", str(work / ".venv" / "bin"))
        kept = s.tool_dirs_state(argparse.Namespace(workspaces=[str(work)]))
        assert list(kept) == [str(work / ".venv" / "bin")]
        os.unlink(work / ".venv")
        (work / ".venv" / "bin").mkdir(parents=True)
        (work / ".venv" / "bin" / "python").write_text("the agent's")
        assert "replaced" in s.tool_dirs_changed(kept)[0]


def test_load_policy(scenario, tmp_path, monkeypatch):
    if scenario == "happy":
        path = policy_file(tmp_path, {"version": 1, "forbid": ["--egress-all-allow", "--ask=off"],
                                      "max_approval_scope": "run"}, monkeypatch)
        assert s.load_policy(path)["max_approval_scope"] == "run"
        assert s.load_policy(tmp_path / "missing.json") == {}  # no policy: nothing changes
    elif scenario == "sad":  # a file the user could edit is no policy: every start stops
        path = policy_file(tmp_path, {"version": 1}, monkeypatch, owner=os.getuid() or 1000)
        with pytest.raises(ValueError, match="owned by root"):
            s.load_policy(path)
    else:
        path = policy_file(tmp_path, {"version": 1, "forbid": ["--no-such-option"]}, monkeypatch)
        with pytest.raises(ValueError, match="unknown option"):
            s.load_policy(path)
        path = policy_file(tmp_path, {"version": 1}, monkeypatch, mode=0o666)
        with pytest.raises(ValueError, match="writable by root only"):
            s.load_policy(path)


def test_policy_mcp_network_takes_the_words_the_program_uses_now(tmp_path, monkeypatch):
    """The MCP networks are called offline and egress-all everywhere (none and full are their older names): the
    administrator's policy takes both, and whoever reads it gets the one stored form. Before, "offline" was "mcp_network
    is none or full" - and a policy that cannot be read stops every start."""
    for written, read in (("offline", "none"), ("none", "none"), ("egress-all", "full"), ("full", "full")):
        path = policy_file(tmp_path, {"version": 1, "mcp_network": written}, monkeypatch)
        assert s.load_policy(path)["mcp_network"] == read, written
    path.write_text(json.dumps({"version": 1, "mcp_network": "lan"}))
    with pytest.raises(ValueError, match="mcp_network is offline or egress-all"):
        s.load_policy(path)


def test_policy_require_signed_updates(tmp_path, monkeypatch):
    """install.sh reads require_signed_updates itself; the launcher must accept the key, but only as a boolean."""
    path = policy_file(tmp_path, {"version": 1, "require_signed_updates": True}, monkeypatch)
    assert s.load_policy(path)["require_signed_updates"] is True
    path.write_text(json.dumps({"version": 1, "require_signed_updates": "yes"}))
    with pytest.raises(ValueError, match="require_signed_updates is true or false"):
        s.load_policy(path)


def test_check_policy(scenario):
    policy = {"version": 1, "forbid": ["--egress-all-allow", "--privacy-check=off", "--no-proxy"],
              "backends": ["podman"], "max_approval_scope": "once", "message": "ask IT"}
    if scenario == "happy":
        a = s.parse_args(["codex", "--allow-pypi"])
        s.check_policy(a, policy)
        assert a.max_approval_scope == "once"
    elif scenario == "sad":
        with pytest.raises(ValueError, match="--privacy-check=off is not allowed.*ask IT"):
            s.check_policy(s.parse_args(["codex", "-pc", "off"]), policy)  # a short form counts too
        with pytest.raises(ValueError, match="backend bwrap"):
            s.check_policy(s.parse_args(["codex", "--backend", "bwrap"]), policy)
    else:  # whatever sets the option: a profile that implies --egress-all-allow is refused as well
        a = s.parse_args(["codex"])
        a.egress_all_allow = True
        with pytest.raises(ValueError, match="--egress-all-allow"):
            s.check_policy(a, policy)
        empty = s.parse_args(["codex"])
        s.check_policy(empty, {})
        assert empty.max_approval_scope == "always"


def test_policy_caps_the_scope_of_answers(tmp_path):
    broker = rt.ApprovalBroker(tmp_path / "a", rt.RuntimeNetwork({}, None, lambda rules: None), max_scope="run")
    (tmp_path / "a" / "1-1-1.answer").write_text(json.dumps({"decision": "allow", "scope": "always"}))
    assert broker._read_answer("1-1-1")["scope"] == "run"


def test_http_rules(scenario):
    if scenario == "happy":
        a = s.parse_args(["codex", "--allow-http", "api.github.com GET,HEAD /repos/**", "-ah", "*.example.org * /"])
        assert s.http_rules(a) == [{"host": "api.github.com", "methods": ["GET", "HEAD"], "path": "/repos/**"},
                                   {"host": "*.example.org", "methods": ["*"], "path": "/"}]
    elif scenario == "sad":
        with pytest.raises(ValueError, match="HOST METHODS PATH"):
            s.http_rules(s.parse_args(["codex", "--allow-http", "api.github.com get /x"]))
    else:  # rules for a host whose TLS passes unopened could never hold
        with pytest.raises(ValueError, match="--no-inspect"):
            s.http_rules(s.parse_args(["codex", "--allow-http", "api.github.com GET /", "--no-inspect", "*.github.com"]))


GH_RULES = {"version": 1, "http": [{"id": "no-gists", "host": "api.github.com", "path": "/gists/**", "decision": "deny"}],
            "mcp": [{"id": "fs-write", "server": "files", "tool": "write_file", "decision": "ask"}]}


def test_user_rules_file(scenario, monkeypatch, tmp_path):
    if scenario == "happy":
        assert s.user_rules_file() == Path.home() / ".config/sandbox-ai/rules.json"
    elif scenario == "sad":
        assert not s.user_rules_file().exists()  # optional: none by default
    else:
        monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
        assert s.user_rules_file() == tmp_path / "cfg/sandbox-ai/rules.json"


def test_read_ruleset(scenario, tmp_path):
    path = tmp_path / "rules.json"
    if scenario == "happy":
        path.write_text(json.dumps(GH_RULES))
        checked = s.read_ruleset(path, "--rules rules.json")
        assert checked["http"][0]["host"] == ["api.github.com"] and checked["http"][0]["methods"] == ["*"]
        assert checked["mcp"][0]["server"] == ["files"] and checked["defaults"] == {"http": "allow", "mcp": "allow",
                                                                                  "devices": "allow",
                                                                                  "tool": "allow"}
    elif scenario == "sad":
        for text, message in (('{"version": 1, "http": [{"host": "x"}]}', '"id" is required'),
                              ('{"version": 1, "version": 1}', "given twice"), ("{", "not valid JSON"),
                              ('{"version": 2}', '"version": 1'), ('{"version": 1, "http": NaN}', "not valid JSON")):
            path.write_text(text)
            with pytest.raises(ValueError, match=message):
                s.read_ruleset(path, "x")
        with pytest.raises(ValueError, match="No such file"):
            s.read_ruleset(tmp_path / "absent.json", "x")
    else:
        path.write_bytes(b" " * (s.CONFIG_LIMIT + 1))
        with pytest.raises(ValueError, match="larger than"):
            s.read_ruleset(path, "x")
        os.mkfifo(tmp_path / "fifo")
        with pytest.raises(ValueError, match="regular file"):
            s.read_ruleset(tmp_path / "fifo", "x")  # refused, never waited on
        # A folder (--rules . or --rules ""): said as that, not "[Errno 21] Is a directory: 3", and nothing left open.
        before = len(os.listdir("/proc/self/fd"))
        for folder in (tmp_path, ""):
            with pytest.raises(ValueError, match="regular file"):
                s.read_ruleset(folder, "x")
        assert len(os.listdir("/proc/self/fd")) == before


def test_load_rulesets(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    mine = tmp_path / "mine.json"
    mine.write_text(json.dumps(GH_RULES))
    if scenario == "happy":
        (tmp_path / "cfg/sandbox-ai").mkdir(parents=True)
        s.user_rules_file().write_text(json.dumps({"version": 1, "defaults": {"mcp": "ask"}}))
        a = s.parse_args(["codex", "--rules", str(mine), "-ru", str(mine), "--allow-http", "api.github.com GET /**"])
        s.check_policy(a, {"version": 1, "rules": {"version": 1, "http": [
            {"id": "admin", "host": "*", "methods": "DELETE", "decision": "ask"}]}})
        a.project_document = {"rules": {"version": 1, "mcp": [{"id": "p", "tool": "*", "decision": "deny"}]}}
        names = [source["name"] for source in s.load_rulesets(a)]
        # In order; two files of one name are told apart.
        assert names == ["policy", "rules.json", "--rules mine.json", "--rules mine.json (2)", "--allow-http", "project",
                         "telemetry"]  # --telemetry off: the agent's telemetry refused by the proxy too
        assert s.load_rulesets(a) is a.rulesets  # read once
        assert s.load_rulesets(a)[4]["http"][0]["id"] == "allow-http-1"
    elif scenario == "sad":
        mine.write_text('{"version": 1, "http": [{"id": "x", "host": "api.github.com", "decision": "maybe"}]}')
        with pytest.raises(ValueError, match="decision"):
            s.load_rulesets(s.parse_args(["codex", "--rules", str(mine)]))
    else:
        # Nothing configured: only the proxy's part of the telemetry (always off: an old on changes nothing).
        assert [r["name"] for r in s.load_rulesets(s.parse_args(["codex"]))] == ["telemetry"]
        assert [r["name"] for r in s.load_rulesets(s.parse_args(["codex", "--telemetry", "on"]))] == ["telemetry"]


def test_check_rulesets(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    mine = tmp_path / "mine.json"
    mine.write_text(json.dumps(GH_RULES))
    if scenario == "happy":
        s.check_rulesets(s.parse_args(["codex", "--rules", str(mine), "--no-inspect", "pypi.org"]))
        s.check_rulesets(s.parse_args(["codex", "--rules", str(mine), "--offline"]))  # nothing to reach
    elif scenario == "sad":
        with pytest.raises(ValueError, match="need the connection proxy"):
            s.check_rulesets(s.parse_args(["codex", "--rules", str(mine), "--no-proxy"]))
    else:  # TLS passed through unopened: rules for that host could never hold
        for host in ("*.github.com", "api.github.com"):
            with pytest.raises(ValueError, match="cannot hold"):
                s.check_rulesets(s.parse_args(["codex", "--rules", str(mine), "--no-inspect", host]))
        mine.write_text('{"version": 1, "defaults": {"http": "ask"}}')
        with pytest.raises(ValueError, match="cannot hold"):
            s.check_rulesets(s.parse_args(["codex", "--rules", str(mine), "--no-inspect", "pypi.org"]))


def test_mcp_gateway(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    mine = tmp_path / "mine.json"
    mine.write_text(json.dumps(GH_RULES))
    a = s.parse_args(["codex", "--rules", str(mine)])
    if scenario == "happy":
        config = s.mcp_gateway(a, "files", "/sandbox/mcp-approvals")
        assert config["server"] == "files" and config["approvals"] == "/sandbox/mcp-approvals"
        assert [rule["id"] for rule in config["rules"][0]["mcp"]] == ["fs-write"] and "http" not in config["rules"][0]
    elif scenario == "sad":
        assert s.mcp_gateway(a, "other", "/x") is None  # no rule for that server: no gateway rules
    else:
        mine.write_text(json.dumps({"version": 1, "mcp": [{"id": "d", "tool": "rm*", "decision": "deny"}]}))
        config = s.mcp_gateway(s.parse_args(["codex", "--rules", str(mine)]), "any", "/x")
        assert "approvals" not in config  # nothing can ask: no answers to read


def test_catalog_asks_ruleset(scenario, monkeypatch):
    budget = s.load_mcp_budget_module()
    if scenario == "happy":  # the snapshot's asks of axross, for the name it was added under
        source = s.catalog_asks_ruleset("phone", {"source": "mcp:axross"})
        assert source["name"] == "catalog (mcp:axross)"
        assert {rule["tool"][0] for rule in source["mcp"]} >= {"install_app", "send_at_command", "list_sms"}
        assert all(rule["decision"] == "ask" and rule["server"] == ["phone"] for rule in source["mcp"])
    elif scenario == "sad":  # no catalog source, or one that asks nothing
        assert s.catalog_asks_ruleset("x", {"command": ["x"]}) is None
        assert s.catalog_asks_ruleset("x", {"source": "mcp:time"}) is None
        assert s.catalog_asks_ruleset("x", None) is None
    else:  # a tool name the rules cannot take: nothing asked, never a crash
        monkeypatch.setattr(budget, "catalog_asks", lambda path=None: {"mcp:odd": {"bad name!": "x"}})
        assert s.catalog_asks_ruleset("odd", {"source": "mcp:odd"}) is None


def test_sandbox_identity(scenario, tmp_path):
    if scenario == "happy":
        a = s.parse_args(["claude", "--backend", "bwrap"])
        a.run_id = "claude-1a2b3c4d"
        assert s.sandbox_identity(a) == {"run": "claude-1a2b3c4d", "agent": "claude", "backend": "bwrap", "role": "agent"}
    elif scenario == "sad":  # before the run has an ID: named by what is known
        assert s.sandbox_identity(s.parse_args(["codex"])) == {"agent": "codex", "backend": "podman", "role": "agent"}
    else:  # an MCP server's sandbox: named by its server
        a = s.parse_args(["codex", "--mcp-socket-dir", str(tmp_path / "files/sock"), "--pod-name", "agent-mcp-files"])
        assert s.sandbox_identity(a) == {"agent": "codex", "backend": "podman", "role": "mcp-server",
                                         "pod": "agent-mcp-files", "mcp": "files"}


def test_proxy_rules(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    mine = tmp_path / "mine.json"
    mine.write_text(json.dumps(GH_RULES))
    hosts = {"api.github.com": ["192.0.2.21"]}
    if scenario == "happy":
        config = s.proxy_rules(s.parse_args(["codex", "--rules", str(mine)]), hosts)
        assert [source["name"] for source in config["rules"]] == ["--rules mine.json", "telemetry"]
        assert config["rules"][0]["http"][0]["id"] == "no-gists" and "mcp" not in config["rules"][0]
        assert config["pinned"] == hosts
    elif scenario == "sad":
        # No rules, but the addresses: rules reloaded during the run hold for a bare address too.
        rules = s.proxy_rules(s.parse_args(["codex"]), hosts)
        assert [r["name"] for r in rules["rules"]] == ["telemetry"] and rules["pinned"] == hosts
    else:  # --allow-http travels as http_rules, not twice
        rules = s.proxy_rules(s.parse_args(["codex", "--allow-http", "api.github.com GET /**"]), hosts)
        assert [r["name"] for r in rules["rules"]] == ["telemetry"] and rules["pinned"] == hosts
        assert s.proxy_config(s.parse_args(["codex", "--rules", str(mine)]), hosts, "l")["rules"][0]["http"]


def test_host_matches_any(scenario):
    if scenario == "happy":
        assert s.host_matches_any("api.github.com", "*.github.com") and s.host_matches_any("a.b", "a.b")
    elif scenario == "sad":
        assert not s.host_matches_any("github.com.evil.example", "github.com")
    else:
        assert s.host_matches_any("*.github.com", "github.com")


def test_proxy_config_carries_http_rules_with_pinned_addresses():
    a = s.parse_args(["codex", "--allow-http", "api.github.com POST /repos/*/issues"])
    config = s.proxy_config(a, {"api.github.com": ["192.0.2.21"], "pypi.org": ["192.0.2.30"]}, "l")
    assert config["http_rules"] == [{"host": "api.github.com", "methods": ["POST"], "path": "/repos/*/issues",
                                     "addresses": ["192.0.2.21"]}]


def test_policy_network_ceiling_and_mcp(tmp_path, monkeypatch):
    policy = {"version": 1, "allow_within": ["10.0.0.0/8"], "mcp_network": "none"}
    s.check_policy(s.parse_args(["codex", "--allow", "10.1.0.0/16", "--allow-tcp", "10.2.3.4:5432"]), policy)
    for options in (["--allow", "0.0.0.0/1"], ["--allow-tcp", "192.0.2.9:22"], ["--egress-all-allow"]):
        with pytest.raises(ValueError, match="administrator"):
            s.check_policy(s.parse_args(["codex", *options]), policy)
    a = s.parse_args(["codex"])
    s.check_policy(a, {"version": 1, "forbid": ["--no-proxy"], "allow_within": ["10.0.0.0/8"]})
    assert a.policy == {"forbid": ["--no-proxy"], "allow_within": ["10.0.0.0/8"]}  # handed to the supervisor


def test_runtime_changes_obey_the_policy(tmp_path):
    """sandbox-ai net allow and approvals during a run: the supervisor holds the ceiling and the forbidden options."""
    network = rt.RuntimeNetwork({}, None, lambda rules: None, within=["10.0.0.0/8"])
    network.change({"op": "allow", "nets": ["10.9.0.0/16"]})
    with pytest.raises(ValueError, match="outside the networks"):
        network.change({"op": "allow", "nets": ["0.0.0.0/1"]})
    with pytest.raises(ValueError, match="outside the networks"):
        network.allow_once("192.0.2.9", 443)
    import socket as socket_module
    path = tmp_path / "control.sock"
    stop = threading.Event()
    thread = threading.Thread(target=rt.control_server, args=(path, rt.RuntimeNetwork({}, None, lambda r: None), stop,
                                                               ["--allow", "--egress-all-allow"]), daemon=True)
    thread.start()
    for _ in range(100):
        if path.exists():
            break
        time.sleep(0.02)

    def ask(request):
        with socket_module.socket(socket_module.AF_UNIX) as client:
            client.connect(str(path))
            client.sendall((json.dumps(request) + "\n").encode())
            return json.loads(client.makefile().readline())
    assert "not allowed by the administrator" in ask({"op": "allow", "nets": ["192.0.2.0/24"]})["error"]
    assert ask({"op": "allow", "tcp": [["192.0.2.9", 443]]})["ok"]
    stop.set()
    thread.join(5)


def test_host_name(scenario):
    if scenario == "happy":
        assert rt.host_name("API.github.com:443") == "api.github.com"
    elif scenario == "sad":
        assert rt.host_name(None) is None and rt.host_name("") is None
    else:
        assert rt.host_name("[2001:db8::1]:8443") == "2001:db8::1" and rt.host_name("[broken") is None


def test_host_authority(scenario):
    """Review 5 H1: what a Host header names: the name (case, trailing dot ignored) and the port it gives."""
    if scenario == "happy":
        assert rt.host_authority("API.GitHub.com.") == ("api.github.com", None)
        assert rt.host_authority("api.github.com:8443") == ("api.github.com", 8443)
        assert rt.host_authority("10.0.0.5") == ("10.0.0.5", None)
    elif scenario == "sad":
        for value in (None, "", "a b", "user@host", "host:", "host:99999", "host:0", "host/x", "[not-v6]",
                      "[10.0.0.1]"):
            assert rt.host_authority(value) is None, value
    else:  # IPv6 in brackets, in its usual form
        assert rt.host_authority("[2001:DB8:0::1]:443") == ("2001:db8::1", 443)


def test_host_routed(scenario):
    """Review 0.2.80 f: the name a front end that routes by the Host header reads, also in a value host_authority
    takes as malformed (an empty port, a port that is none)."""
    if scenario == "happy":
        assert rt.host_routed("Other.Example.:8443") == "other.example" and rt.host_routed("other.example") == "other.example"
    elif scenario == "sad":
        for value in (None, "", "  ", "10.0.0.5", "10.0.0.5:", "[2001:db8::1]:443", "[broken", ":443"):
            assert rt.host_routed(value) is None, value
    else:  # what host_authority refuses still names a site to a server that reads the name and leaves the port alone
        for value in ("other.example:", "OTHER.example.:", "other.example:0", "other.example:099999", "other.example:x",
                      " other.example:1:2 "):
            assert rt.host_authority(value) is None and rt.host_routed(value) == "other.example", value


def test_ssh_banner(scenario):
    """Review 5 L2: an SSH banner on any early line, not only the first."""
    if scenario == "happy":
        assert rt.ssh_banner(b"SSH-2.0-OpenSSH_9.6\r\n") and rt.ssh_banner(b"junk\r\nSSH-2.0-Go\r\n")
    elif scenario == "sad":
        assert not rt.ssh_banner(b"GET / HTTP/1.1\r\n") and not rt.ssh_banner(b"") and not rt.ssh_banner(None)
    else:  # only the first 255 bytes count (as the protocol allows lines before the server's banner)
        assert not rt.ssh_banner(b"x" * 300 + b"\nSSH-2.0-late")


def test_ambiguous_path(scenario):
    """Review 5 L1: a dot segment after decoding makes a path read differently by server."""
    if scenario == "happy":
        assert rt.ambiguous_path("/b/x%2F..%2F..%2Fa/v1") and rt.ambiguous_path("/b/x\\..\\a")
    elif scenario == "sad":
        assert not rt.ambiguous_path("/v1/chat/completions?x=..") and not rt.ambiguous_path("/api/v4/projects/g%2Fp")
    else:  # double encoding, parameters and plain dot segments
        assert rt.ambiguous_path("/a/%252e%252e/b") and rt.ambiguous_path("/a/..;/b") and rt.ambiguous_path("/a/./b")


def test_pkt_sections(scenario):
    """Review 5 L3: the commands and then the push options of a receive-pack request."""
    data = rt.pkt(b"cmd") + b"0000" + rt.pkt(b"opt1") + rt.pkt(b"opt2") + b"0000" + b"PACK"
    if scenario == "happy":
        assert rt.pkt_sections(data, 2) == ([[b"cmd"], [b"opt1", b"opt2"]], True)
    elif scenario == "sad":
        assert rt.pkt_sections(data[:-10], 2) == ([[b"cmd"]], False)
        with pytest.raises(ValueError):
            rt.pkt_sections(b"zzzz", 1)
    else:  # an empty options list is a flush alone
        assert rt.pkt_sections(rt.pkt(b"cmd") + b"0000" + b"0000", 2) == ([[b"cmd"], []], True)


def test_host_agrees(scenario):
    """Review 5 H1: the name decides; a port, when given, must be the connection's."""
    names = {"llm.example.org"}
    if scenario == "happy":
        assert rt.host_agrees("LLM.example.org.", names, 443) and rt.host_agrees("llm.example.org:8443", names, 8443)
    elif scenario == "sad":
        assert not rt.host_agrees("other.example.org", names, 443)
        assert not rt.host_agrees("llm.example.org:443", names, 8443)
        assert not rt.host_agrees("llm.example.org.evil.example", names, 443)
    else:  # malformed is never agreement; an address in another spelling is the same address
        assert not rt.host_agrees("llm.example.org:", names, 443)
        assert rt.host_agrees("[0:0::1]:80", {"::1"}, 80)


def test_host_header_problem(scenario):
    """Review 5 H1: a credential goes only with a Host naming its server (domain fronting is refused)."""
    names = {"myendpoint.hf.space"}
    if scenario == "happy":
        for value in ("myendpoint.hf.space", "MyEndpoint.HF.space.", "myendpoint.hf.space:443"):
            assert rt.host_header_problem([("Host", value)], "https", 443, names) is None, value
    elif scenario == "sad":
        assert "differs from myendpoint.hf.space" in rt.host_header_problem(
            [("Host", "attacker.hf.space")], "https", 443, names)
        assert "differs" in rt.host_header_problem([("Host", "myendpoint.hf.space:8443")], "https", 443, names)
        assert "no single Host" in rt.host_header_problem([], "https", 443, names)
    else:  # malformed, and a port other than the default is named in the message
        assert "malformed" in rt.host_header_problem([("Host", "a b")], "https", 443, names)
        assert ":8443" in rt.host_header_problem([("Host", "x")], "https", 8443, names)
        assert rt.host_header_problem([("Host", "myendpoint.hf.space:8443")], "https", 8443, names) is None


def test_origin_host(scenario):
    """The host a verified origin names: a name in lower case without its dot, an address in its usual form."""
    if scenario == "happy":
        assert rt.origin_host("Git.Example.org.") == "git.example.org"
    elif scenario == "sad":
        assert rt.origin_host("10.0.0.5:8080") == "10.0.0.5"
    else:
        assert rt.origin_host("[::1]:8443") == "::1" and rt.origin_host("2001:db8::1") == "2001:db8::1"


def test_host_claimed(scenario):
    """The Host header names another site than the verified origin (verified_authority's claim)."""
    if scenario == "happy":
        assert rt.host_claimed([["Host", "evil.example"]], "github.com") is True
    elif scenario == "sad":
        assert rt.host_claimed([["Host", "GitHub.com.:443"]], "github.com") is False
    else:
        assert rt.host_claimed([], "github.com") is False and rt.host_claimed([["Host", "[bad"]], "github.com") is True


def test_redact_log_line(scenario):
    """A log line's secrets in a header's or a configuration's form masked, besides SECRET_TEXT's (review r5-4)."""
    if scenario == "happy":
        assert rt.redact_log_line("X-Api-Key: abcd1234efgh") == "X-Api-Key: [redacted]"
    elif scenario == "sad":
        assert rt.redact_log_line("listening on port 8080, the token is fine") == \
            "listening on port 8080, the token is fine"
    else:
        assert rt.redact_log_line("client_secret: 'abc'") == "client_secret: '[redacted]'"
        assert "hunter22" not in rt.redact_log_line("password=hunter22")
        # the whole header value (a scheme and a token, every cookie of the line), a quoted value with spaces
        assert "abc123tokenvalue" not in rt.redact_log_line("Authorization: Bearer abc123tokenvalue")
        assert "SECRETVAL" not in rt.redact_log_line("Cookie: a=1; session=SECRETVAL; b=2")
        assert "SECRETVAL" not in rt.redact_log_line("Set-Cookie: sid=SECRETVAL; Path=/")
        assert "secret pass" not in rt.redact_log_line("password: 'my secret pass' ok")


def test_verified_authority(scenario):
    """Review 5 M1: a request is shown and logged as where it goes; a different Host is only a claim."""
    record = {"destination": "198.51.100.7:443"}
    if scenario == "happy":
        assert rt.verified_authority("https", "api.github.com", record, "api.github.com") == ("api.github.com", None)
        assert rt.verified_authority("https", "api.github.com", record, None) == ("api.github.com", None)
    elif scenario == "sad":
        assert rt.verified_authority("https", "collector.example", record, "api.github.com") == \
            ("collector.example", "api.github.com")
    else:  # plain http goes by the address; another port is part of the authority; agreeing, the client's form
        assert rt.verified_authority("http", "10.0.0.5:8080", {"destination": "10.0.0.5:8080"}, "intranet:8080") == \
            ("10.0.0.5:8080", "intranet:8080")
        assert rt.verified_authority("http", "[::1]:80", {"destination": "[::1]:80"}, "[::1]") == ("[::1]", None)
        assert rt.verified_authority("https", "a.example", {"destination": "192.0.2.1:8443"}, "A.example:8443") == \
            ("A.example:8443", None)


LLM_ENTRY = {"name": "gpu", "scheme": "https", "host": "llm.example.org", "port": 8443, "addresses": ["192.0.2.9"],
             "prefix": "/ollama", "placeholder": "sandbox-ai-llm-key-placeholder", "key": "sk-live-0123456789",
             "headers": [["CF-Access-Client-Secret", "cf-value"]], "ca": None}


def test_api_key_head(scenario):
    entries = [{"host": "dev.to", "port": 443, "name": "DEVTO", "placeholder": "sandbox-ai-api-key-placeholder-DEVTO",
                "key": "devto-SECRET-1"}]
    head = (b"POST /api/articles HTTP/1.1\r\nHost: dev.to\r\napi-key: sandbox-ai-api-key-placeholder-DEVTO\r\n"
            b"X-Echo: sandbox-ai-api-key-placeholder-DEVTO\r\n\r\n")
    if scenario == "happy":
        changed, added = rt.api_key_head(entries, "https", "DEV.TO", 443, head)
        assert added == ["DEVTO"] and b"api-key: devto-SECRET-1\r\n" in changed
        # Only credential headers: one the server might echo back keeps the placeholder.
        assert b"X-Echo: sandbox-ai-api-key-placeholder-DEVTO" in changed
    elif scenario == "sad":
        for scheme, origin, port in (("http", "dev.to", 443), ("https", "evil.example", 443), ("https", "dev.to", 8443),
                                     ("https", "dev.to.evil.example", 443)):
            assert rt.api_key_head(entries, scheme, origin, port, head) == (head, []), (scheme, origin, port)
        assert rt.api_key_head(entries, "https", "dev.to", 443, head[:-2]) == (head[:-2], [])  # not a whole head
    else:
        assert rt.api_key_head([], "https", "dev.to", 443, head) == (head, [])
        assert rt.api_key_head(None, "https", "dev.to", 443, head) == (head, [])
        plain = b"GET / HTTP/1.1\r\nHost: dev.to\r\n\r\n"
        assert rt.api_key_head(entries, "https", "dev.to", 443, plain) == (plain, [])


def test_basic_logins_added(scenario):
    import base64
    own = base64.b64encode(b"agent:own").decode()
    added = base64.b64encode(b"__token__:real-key").decode()
    head = b"GET / HTTP/1.1\r\nHost: h\r\nAuthorization: Basic " + added.encode() + b"\r\n\r\n"
    if scenario == "happy":
        assert rt.basic_logins_added(head, [("Host", "h")]) == [added.encode()]
    elif scenario == "sad":
        # The agent's own login, a Bearer value and a head without one: nothing the proxy built.
        assert rt.basic_logins_added(head, [("authorization", f"Basic {added}")]) == []
        assert rt.basic_logins_added(head.replace(b"Basic", b"Bearer"), []) == []
        assert rt.basic_logins_added(b"GET / HTTP/1.1\r\nHost: h\r\n\r\n", []) == []
    else:
        assert rt.basic_logins_added(b"", []) == []
        assert rt.basic_logins_added(head.replace(added.encode(), b"ab"), []) == []  # too short to mask
        assert rt.basic_logins_added(head, [("Authorization", f"Basic {own}")]) == [added.encode()]


def test_basic_with_key(scenario):
    import base64
    entry = {"placeholder": "sandbox-ai-publish-placeholder-pypi", "key": "pypi-REAL-token", "name": "publish:pypi"}
    sent = b" Basic " + base64.b64encode(b"__token__:sandbox-ai-publish-placeholder-pypi")
    if scenario == "happy":
        value, added = rt.basic_with_key(sent, [entry])
        assert added == ["publish:pypi"] and base64.b64decode(value.split()[1]) == b"__token__:pypi-REAL-token"
    elif scenario == "sad":
        for value in (b" Bearer sandbox-ai-publish-placeholder-pypi", b" Basic !!!not-base64!!!",
                      b" Basic " + base64.b64encode(b"__token__:agents-own")):
            assert rt.basic_with_key(value, [entry]) == (value, [])
    else:
        assert rt.basic_with_key(sent, []) == (sent, []) and rt.basic_with_key(b"", [entry]) == (b"", [])


def test_scrubbed_pieces(scenario):
    key = b"sk-SECRET-0123456789"
    if scenario == "happy":
        # Chunked, the key split over two chunks: masked, and the new framing is valid.
        pieces = [(b"6\r\n", b""), (b"ab" + key[:4], b"ab" + key[:4]), (b"\r\n", b""),
                  (b"%x\r\n" % (len(key) - 4 + 1), b""), (key[4:] + b"z", key[4:] + b"z"), (b"\r\n", b""),
                  (b"0\r\n\r\n", b"")]
        out = b"".join(raw for raw, _ in rt.scrubbed_pieces(iter(pieces), rt.Scrubber([key]), True))
        body, rest = b"", out
        while True:
            size, _, rest = rest.partition(b"\r\n")
            if int(size, 16) == 0:
                break
            body, rest = body + rest[:int(size, 16)], rest[int(size, 16) + 2:]
        assert body == b"ab" + b"*" * len(key) + b"z" and key not in out
    elif scenario == "sad":
        # A length-framed body: the same bytes in the same places, only the key's are stars.
        pieces = [(b"x" + key[:7], b"x" + key[:7]), (key[7:] + b"y", key[7:] + b"y")]
        out = b"".join(raw for raw, _ in rt.scrubbed_pieces(iter(pieces), rt.Scrubber([key]), False))
        assert out == b"x" + b"*" * len(key) + b"y"
    else:
        # A chunk size with a leading zero is not the last chunk; nothing to mask leaves the body as it was.
        pieces = [(b"0a\r\n", b""), (b"0123456789", b"0123456789"), (b"\r\n", b""), (b"0\r\n\r\n", b"")]
        out = b"".join(raw for raw, _ in rt.scrubbed_pieces(iter(pieces), rt.Scrubber([key]), True))
        assert out.endswith(b"0\r\n\r\n") and b"0123456789" in out
        assert b"".join(r for r, _ in rt.scrubbed_pieces(iter([]), rt.Scrubber([]), False)) == b""


def test_identity_head(scenario):
    if scenario == "happy":
        head = b"GET / HTTP/1.1\r\nHost: x\r\nAccept-Encoding: gzip, br\r\n\r\n"
        assert rt.identity_head(head) == b"GET / HTTP/1.1\r\nHost: x\r\nAccept-Encoding: identity\r\n\r\n"
    elif scenario == "sad":
        head = b"GET / HTTP/1.1\r\naccept-encoding: gzip\r\nACCEPT-ENCODING: br\r\n\r\n"
        assert rt.identity_head(head).count(b"ncoding") == 1 and b"gzip" not in rt.identity_head(head)
    else:
        assert rt.identity_head(b"GET / HTTP/1.1\r\n\r\n") == b"GET / HTTP/1.1\r\nAccept-Encoding: identity\r\n\r\n"


def test_llm_endpoint(scenario):
    if scenario == "happy":
        assert rt.llm_endpoint([LLM_ENTRY], "https", "llm.example.org", 8443, "/ollama/v1/chat/completions") \
            is LLM_ENTRY
    elif scenario == "sad":
        for args in (("https", "evil.example", 8443, "/ollama/v1/x"), ("http", "192.0.2.9:8443", 8443, "/ollama/x"),
                     ("https", "llm.example.org", 443, "/ollama/x"), ("https", "llm.example.org", 8443, "/ollamax/v1")):
            assert rt.llm_endpoint([LLM_ENTRY], *args) is None
    else:
        assert rt.llm_endpoint(None, "https", "llm.example.org", 8443, "/ollama") is None
        assert rt.llm_endpoint([LLM_ENTRY], "https", "llm.example.org", 8443, "/ollama/../admin",
                               "/ollama/%2e%2e/admin") is None  # a path servers read differently


def test_llm_head(scenario):
    head = (b"POST /ollama/v1/chat/completions HTTP/1.1\r\nHost: llm.example.org:8443\r\n"
            b"Authorization: Bearer sandbox-ai-llm-key-placeholder\r\nCF-Access-Client-Secret: agent\r\n\r\n")
    if scenario == "happy":
        changed, name = rt.llm_head([LLM_ENTRY], "https", "llm.example.org", 8443, "/ollama/v1/chat/completions", head)
        assert name == "gpu" and b"Authorization: Bearer sk-live-0123456789\r\n" in changed
        assert b"placeholder" not in changed and b"agent" not in changed
        assert changed.endswith(b"CF-Access-Client-Secret: cf-value\r\n\r\n")
    elif scenario == "sad":
        # Another name, plain http, another port, outside the prefix: unchanged.
        for args in (("https", "evil.example", 8443, "/ollama/v1/x"), ("http", "192.0.2.9:8443", 8443, "/ollama/x"),
                     ("https", "llm.example.org", 443, "/ollama/x"), ("https", "llm.example.org", 8443, "/ollamax/v1")):
            assert rt.llm_head([LLM_ENTRY], *args, head) == (head, None)
        assert rt.llm_head(None, "https", "llm.example.org", 8443, "/ollama", head) == (head, None)
    else:
        # No key: the placeholder is dropped, not sent; no credentials at all: the key goes in as a Bearer token.
        keyless = dict(LLM_ENTRY, key=None, headers=[])
        changed, _ = rt.llm_head([keyless], "https", "llm.example.org", 8443, "/ollama", head)
        assert b"Authorization" not in changed and b"CF-Access-Client-Secret: agent" in changed
        bare = b"GET /ollama/v1/models HTTP/1.1\r\nHost: x\r\n\r\n"
        changed, _ = rt.llm_head([dict(LLM_ENTRY, headers=[])], "https", "llm.example.org", 8443, "/ollama/v1/models",
                                 bare)
        assert changed == b"GET /ollama/v1/models HTTP/1.1\r\nHost: x\r\nAuthorization: Bearer sk-live-0123456789\r\n\r\n"


def test_load_llm_module(scenario):
    module = s.load_llm_module()
    if scenario == "happy":
        assert module.parse_choice("gpu:qwen2.5-coder:7b") == ("gpu", "qwen2.5-coder:7b")
    elif scenario == "sad":
        with pytest.raises(ValueError):
            module.parse_choice("../x")
    else:
        assert module.parse_choice("gpu") == ("gpu", None) and module.PLACEHOLDER not in os.environ.values()


def test_llm_via_endpoint(scenario):
    """--llm-via PORT: the server at 127.0.0.1:PORT of this host, the end of a tunnel (tests/test_llm_tunnel.py)."""
    module = s.load_llm_module()
    plain = module.check_record("lms", {"kind": "lmstudio", "url": "http://192.0.2.7:1234/gw", "insecure_http": True})
    if scenario == "happy":
        found = module.via_endpoint(plain, 41001)
        assert found["url"] == "http://127.0.0.1:41001/gw" and found["parsed"]["loopback"] and found["via"] == 41001
    elif scenario == "sad":
        secure = module.check_record("gw", {"kind": "openai-compatible", "url": "https://llm.example.org"})
        with pytest.raises(ValueError, match="https"):
            module.via_endpoint(secure, 41001)
        with pytest.raises(ValueError, match="VPN profile office"):
            module.via_endpoint(dict(plain, vpn="office"), 41001)
    else:  # a port outside 1-65535, a boolean, a text: never a tunnel's end
        for port in (0, 65536, True, "41001", None):
            with pytest.raises(ValueError, match="1-65535"):
                module.via_endpoint(plain, port)


def test_llm_tunnel_with_port(scenario):
    tunnel = s.load_llm_module().tunnel_module()
    if scenario == "happy":
        assert tunnel.with_port(["claude", "--llm", "lms", "--", "go"], 41001) == [
            "claude", "--llm", "lms", "--llm-via", "41001", "--", "go"]
    elif scenario == "sad":  # one already there is replaced, never doubled
        assert tunnel.with_port(["claude", "--llm-via", "5", "--llm-via=6", "--llm", "lms"], 41001) == [
            "claude", "--llm", "lms", "--llm-via", "41001"]
    else:  # what follows the dashes is the agent's own, never touched
        assert tunnel.with_port(["claude", "--", "--llm-via", "5"], 7) == ["claude", "--llm-via", "7", "--", "--llm-via",
                                                                          "5"]


def test_llm_tunnel_llm_of(scenario):
    tunnel = s.load_llm_module().tunnel_module()
    if scenario == "happy":
        assert tunnel.llm_of(["claude", "--llm", "lms:qwen,llama"]) == "lms" and tunnel.llm_of(["x", "-lm", "gpu"]) == "gpu"
    elif scenario == "sad":
        assert tunnel.llm_of(["claude"]) is None and tunnel.llm_of(["claude", "--llm"]) is None
    else:  # after the dashes it is the agent's own word
        assert tunnel.llm_of(["claude", "--", "--llm", "lms"]) is None and tunnel.llm_of(["c", "--llm=lms:m"]) == "lms"


def test_llm_tunnel_policy_forbids(scenario):
    tunnel = s.load_llm_module().tunnel_module()
    if scenario == "happy":
        assert tunnel.policy_forbids(lambda: {"forbid": ["--llm-via"]})[0] is True
    elif scenario == "sad":
        assert tunnel.policy_forbids(lambda: {"forbid": ["--no-proxy"]}) == (False, None)
    else:  # a policy that cannot be read forbids it (the launcher fails closed too)
        def broken():
            raise ValueError("not valid JSON")
        assert tunnel.policy_forbids(broken)[0] is True


def test_llm_tunnel_server_target(scenario):
    module = s.load_llm_module()
    tunnel = module.tunnel_module()
    plain = module.check_record("lms", {"kind": "lmstudio", "url": "http://192.0.2.7:1234", "insecure_http": True})
    if scenario == "happy":
        assert tunnel.server_target(plain) == ("192.0.2.7", 1234)
    elif scenario == "sad":
        with pytest.raises(ValueError, match="https"):
            tunnel.server_target(module.check_record("gw", {"kind": "openai-compatible", "url": "https://llm.example.org"}))
    else:
        with pytest.raises(ValueError, match="loopback"):
            tunnel.server_target(module.check_record("l", {"kind": "ollama", "url": "http://127.0.0.1:11434"}))


def test_kit_needs_notes(scenario):
    if scenario == "happy":  # the key given as --api-key: nothing to say
        a = s.parse_args(["claude", "--kit", "elevenlabs", "--api-key", "api.elevenlabs.io=ELEVENLABS_API_KEY"])
        assert s.kit_needs_notes(a) == []
    elif scenario == "sad":  # not given: the option to add, named
        notes = s.kit_needs_notes(s.parse_args(["claude", "--kit", "elevenlabs"]))
        assert len(notes) == 1 and "--api-key api.elevenlabs.io=ELEVENLABS_API_KEY" in notes[0]
    else:  # no kit named: nothing
        assert s.kit_needs_notes(s.parse_args(["claude"])) == []
