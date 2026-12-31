"""Split out of test_agent_sandbox_contracts.py: test_agent_sandbox_contracts_02_exit_eof."""
import argparse  # noqa: F401
import hashlib  # noqa: F401
import ipaddress  # noqa: F401
import json  # noqa: F401
import os  # noqa: F401
import pytest  # noqa: F401
import shutil  # noqa: F401
import signal  # noqa: F401
import socket  # noqa: F401
import stat  # noqa: F401
import subprocess  # noqa: F401
import threading  # noqa: F401
import time  # noqa: F401
from pathlib import Path  # noqa: F401
from unittest.mock import Mock  # noqa: F401
from test_agent_sandbox_contracts import (  # noqa: F401
    collect_warnings, isolated_host, load_module, one_claude_account, rt, s, scenario, sr,
)


def test_exit_on_eof(scenario):
    import io
    exits = []
    stream = {"happy": io.BytesIO(b"x" * 10000), "sad": Mock(read=Mock(side_effect=OSError(9, "bad"))),
              "edge": io.BytesIO(b"")}[scenario]
    rt.exit_on_eof(stream, exit=exits.append)
    assert exits == [0]


def test_subordinate_range(scenario, monkeypatch):
    monkeypatch.setattr(s.pwd, "getpwuid", lambda uid: Mock(pw_name="fixture-user"))
    monkeypatch.setattr(s.os, "getuid", lambda: 1234)
    entries = {"happy": "fixture-user:100000:65536\n", "sad": "fixture-user:100000:65535\n",
               "edge": "invalid\nother:200000:65536\n1234:300000:65536\n"}[scenario]
    monkeypatch.setattr(s.Path, "read_text", lambda *a, **kw: entries)
    if scenario == "sad":
        with pytest.raises(ValueError, match="65536"):
            s.subordinate_range("uid")
    else:
        assert s.subordinate_range("uid") == (300000 if scenario == "edge" else 100000, 65536)


def test_configure_user_maps(scenario, monkeypatch):
    monkeypatch.setattr(s, "subordinate_range", lambda kind: (100000, 65536))
    run = Mock()
    monkeypatch.setattr(s.subprocess, "run", run)
    monkeypatch.setattr(s.Path, "read_text", lambda *a, **kw: "allow\n" if scenario != "edge" else "deny\n")
    if scenario == "sad":
        run.side_effect = subprocess.CalledProcessError(1, "newuidmap")
        with pytest.raises(subprocess.CalledProcessError):
            s.configure_user_maps(12345)
        assert run.call_count == 1
    elif scenario == "edge":
        with pytest.raises(RuntimeError, match="setgroups"):
            s.configure_user_maps(12345)
    else:
        s.configure_user_maps(12345)
        assert [c.args[0][0] for c in run.call_args_list] == ["newuidmap", "newgidmap"]


def test_run_bwrap(scenario, tmp_path, monkeypatch):
    args = s.parse_args(["codex", "--backend", "bwrap", *(["--offline"] if scenario == "edge" else [])])
    monkeypatch.setattr(s, "bwrap_command", lambda *a: ["bwrap-fixture"])
    children = [Mock(), Mock()]
    popen = Mock(side_effect=children)
    monkeypatch.setattr(s.subprocess, "Popen", popen)
    ready = Mock(side_effect=[{"child-pid": 12345}, True])
    monkeypatch.setattr(s, "read_ready", ready)
    maps = Mock(side_effect=RuntimeError("mapping failed") if scenario == "sad" else None)
    monkeypatch.setattr(s, "configure_user_maps", maps)
    monkeypatch.setattr(sr, "wait_child", lambda child, heard=None: 0)
    stop = Mock(side_effect=lambda process: masks.append(signal.pthread_sigmask(signal.SIG_BLOCK, [])))
    masks = []
    monkeypatch.setattr(sr, "stop_process", stop)
    write = Mock()
    monkeypatch.setattr(s.os, "write", write)
    real_pipe, descriptors = os.pipe, []
    def pipe():
        pair = real_pipe()
        descriptors.extend(pair)
        return pair
    monkeypatch.setattr(s.os, "pipe", pipe)
    if scenario == "sad":
        with pytest.raises(RuntimeError, match="mapping failed"):
            s.run_bwrap(args, tmp_path, tmp_path)
        write.assert_not_called()
        assert popen.call_count == 1
    else:
        assert s.run_bwrap(args, tmp_path, tmp_path) == 0
        assert popen.call_count == (1 if scenario == "edge" else 2)
        assert write.call_count == 2
    assert stop.call_count == 2
    assert all(set(s.CLEANUP_SIGNALS) <= mask for mask in masks)
    for fd in descriptors:
        with pytest.raises(OSError):
            os.fstat(fd)


def test_main(scenario, tmp_path, monkeypatch):
    monkeypatch.setattr(s.os, "geteuid", lambda: 1000)
    monkeypatch.setattr(s.shutil, "which", lambda name: "/usr/bin/" + name)
    runner = Mock(return_value=0)
    monkeypatch.setattr(s, "run_pod", runner)
    options = ["codex", "--workspace", str(tmp_path / "work"), "--offline", "--no-auth"]
    if scenario == "sad":
        monkeypatch.setattr(s.os, "geteuid", lambda: 0)
        with pytest.raises(ValueError, match="ordinary host user"):
            s.main(options)
        runner.assert_not_called()
        assert not (tmp_path / "work").exists()
    else:
        seen = {}
        def inspect(args, session, home):
            seen.update(config=json.loads((session / "config.json").read_text()), home=home, session=session)
            assert (session / "config.json").stat().st_mode & 0o777 == 0o600
            return 0
        runner.side_effect = inspect
        if scenario == "edge":
            options += ["--state-dir", str(tmp_path / "persistent")]
        else:
            options += ["--no-keep"]  # the HOME goes with the run (kept by default: see the feature matrix)
        assert s.main(options) == 0
        assert seen["config"]["command"][:3] == ["codex", "--sandbox", "danger-full-access"]
        assert not seen["session"].exists()
        assert seen["home"].exists() == (scenario == "edge")


def test_regression_later_parent_mount_hides_previous_child(tmp_path):
    """The most recent parent bind determines the visible destination tree."""
    workspace, parent, child = [tmp_path / p for p in ("work", "parent", "child")]
    for path in (workspace, parent, child):
        path.mkdir()
    (parent / "child").symlink_to("/sandbox", target_is_directory=True)
    args = s.parse_args(["codex", "--workspace", str(workspace),
                         "--mount", f"{child}:/mnt/data/child:rw",
                         "--mount", f"{parent}:/mnt/data:rw",
                         "--mount", f"{workspace}:/mnt/data/child/session:rw"])
    with pytest.raises(ValueError, match="symlink"):
        s.validate(args)


def test_regression_partial_pipe_allocation_closes_owned_descriptors(tmp_path, monkeypatch):
    real_pipe = os.pipe
    allocated = []
    def pipe():
        if allocated:
            raise OSError("fixture pipe allocation failure")
        pair = real_pipe()
        allocated.extend(pair)
        return pair
    monkeypatch.setattr(s.os, "pipe", pipe)
    try:
        with pytest.raises(OSError, match="pipe allocation"):
            s.run_bwrap(s.parse_args(["codex", "--backend", "bwrap"]), tmp_path, tmp_path)
        for fd in allocated:
            with pytest.raises(OSError):
                os.fstat(fd)
    finally:
        for fd in allocated:
            try:
                os.close(fd)
            except OSError:
                pass


class StopLoop(BaseException):
    """Ends an endless logger loop from a mocked boundary."""


def claude_credentials(path, expires, refresh="refresh-fixture"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"claudeAiOauth": {"accessToken": "access-fixture", "refreshToken": refresh,
                                                  "expiresAt": expires, "scopes": ["user:inference"]}}))
    return path


def test_host_networks(scenario):
    hosts = {"happy": ["api.anthropic.com"], "sad": ["api.openai.com"], "edge": []}[scenario]
    assert s.host_networks(hosts) == (["160.79.104.0/23", "2607:6bc0::/48"] if scenario == "happy" else [])


def test_log_event(scenario, tmp_path, monkeypatch):
    monkeypatch.setattr(sr, "LOG_DIR", tmp_path / ("missing" if scenario == "sad" else "log"))
    monkeypatch.setattr(s.RUNTIME, "LOG_WRITE_FAILED", {})
    if scenario == "sad":  # never raised: the record is lost, said once (a monitor's thread must not end on it)
        monkeypatch.setattr(s.RUNTIME, "safeguard_event", lambda *a, **k: None)
        assert s.log_event("files.jsonl", {"action": "read"}) is False
        assert s.log_event("files.jsonl", {"action": "read"}) is False
        assert "files.jsonl" in s.RUNTIME.LOG_WRITE_FAILED
        return
    (tmp_path / "log").mkdir()
    for _ in range(2 if scenario == "edge" else 1):
        s.log_event("files.jsonl", {"path": "/work/\u00e4 \"quoted\""})
    lines = [json.loads(line) for line in (tmp_path / "log/files.jsonl").read_text().splitlines()]
    assert len(lines) == (2 if scenario == "edge" else 1)
    assert lines[0]["path"] == "/work/\u00e4 \"quoted\"" and lines[0]["time"].endswith("Z")


def test_start_loggers(scenario, tmp_path, monkeypatch):
    config = tmp_path / "config.json"
    monkeypatch.setattr(s.RUNTIME, "SESSION_CONFIG", config)
    started = []
    monkeypatch.setattr(s.RUNTIME.threading, "Thread", lambda target, args, daemon, name=None: Mock(start=lambda: started.append((target, args))))
    if scenario == "sad":
        with pytest.raises(OSError):
            s.start_loggers()
        assert started == []
        return
    config.write_text(json.dumps({"pinned": ["api.openai.com"] if scenario == "happy" else [], "watch": ["/work"],
                                  "env": {"API_KEY": "value-of-the-key", "PATH": "/usr/bin"},
                                  "secret_names": ["API_KEY", "MISSING"] if scenario == "happy" else []}))
    who = object()  # the supervisor's Attribution, handed to the loggers that name a process
    stop = s.start_loggers(None, (), who)
    assert not stop.is_set() and stop.seen == set() and len(stop.threads) == 6  # (the DNS stub over TCP: P3)
    # Each logger runs kept (logger_kept restarts one that died): its thread's target, the logger and its args.
    assert {target for target, _ in started} == {s.RUNTIME.logger_kept} and all(a[2] is stop for _, a in started)
    targets = {args[0].__name__: args[1] for _, args in started}
    assert targets["log_rotator"] == (stop, None)  # no proxy: no connection log of its own
    assert targets["dns_logger"][:8] == ({"api.openai.com"} if scenario == "happy" else set(), 53, stop, None, (), who,
                                         None, None)
    # The host wildcards (none here): the start's from config.json, with those added during the run.
    upstream_port, wildcards, pins, pending, blocklists, hints, follow, opened = targets["dns_logger"][8:]
    assert opened is None  # (no supervisor's mode here: the stub never forwards what it cannot read - mode open only)
    tcp = targets["dns_tcp_front"]  # (the stub over TCP: its forward, opened, canaries and blocklists the UDP stub's)
    assert tcp[:3] == (53, stop, targets["dns_logger"][7]) and tcp[3] is opened and tcp[6] is who
    assert isinstance(hints, s.RUNTIME.DnsHints)  # (what the SYN gate's questions name as a hint)
    assert follow is None  # (no network here: no NameFollow, the names follow no addresses - test_name_follow.py)
    assert blocklists is None  # (no "dns_lists" in config.json: no DNS blocklists)
    assert upstream_port == 53 and wildcards() == set()
    # The released names that did not resolve at the start (config.json "pending_hosts"; none here).
    assert pending() == frozenset()
    # What /etc/hosts pins now, the start's names and those pinned during the run (tests/test_released_holds.py).
    assert isinstance(pins, s.RUNTIME.HostsPins) and pins.path == Path("/etc/hosts")
    # (reads summed per folder unless config.json's file_reads says otherwise: defaults file_reads)
    assert targets["file_logger"] == (["/work"], stop, s.RUNTIME.FILE_PRUNE_SECONDS, "folders")
    # The process log redacts the values of --env and --secret-env variables by value.
    assert "denied_loop" in targets and targets["process_logger"] == (
        stop, 0.5, Path("/proc"), ["value-of-the-key"] if scenario == "happy" else [])


def test_poll_denied(scenario, tmp_path, monkeypatch):
    monkeypatch.setattr(sr, "LOG_DIR", tmp_path)
    monkeypatch.setitem(s.RUNTIME.DENIED_TOGETHER, "pair", True)
    elements = {"happy": [{"concat": ["198.51.100.7", "tcp", 80]}],
                "edge": [{"elem": {"val": {"concat": ["2001:db8::9", "udp", 123]}, "expires": 1}},
                         {"concat": ["198.51.100.7", "tcp", 80]}]}.get(scenario, [])
    four = json.dumps({"nftables": [{"metainfo": {}}, {"set": {"name": "denied4", "elem": elements}}]})
    six = json.dumps({"nftables": [{"metainfo": {}}, {"set": {"name": "denied6", "elem": [
        {"concat": ["2001:db8::1", "tcp", 22]}]}}]})
    pair = ["nft", "-j", "list", "set", "inet", "agent_sandbox", "denied4", ";",
            "list", "set", "inet", "agent_sandbox", "denied6"]

    def nft(command, **kwargs):
        if command == pair:  # one document per command, one after the other (sad, edge: this nft refuses the pair)
            return Mock(returncode=0 if scenario == "happy" else 1, stdout=f"{four}\n{six}\n")
        return Mock(returncode=1 if scenario == "sad" else 0, stdout=four if command[-1] == "denied4" else six)
    run = Mock(side_effect=nft)
    monkeypatch.setattr(s.subprocess, "run", run)
    seen = {("198.51.100.7", "tcp", 80)} if scenario == "edge" else set()
    s.poll_denied(seen)
    s.poll_denied(seen)
    log = tmp_path / "egress-denied.jsonl"
    records = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
    assert [r.get("address") for r in records] == {"happy": ["198.51.100.7", "2001:db8::1"], "sad": [],
                                                    "edge": ["2001:db8::9", "2001:db8::1"]}[scenario]
    calls = [call.args[0][-1] if call.args[0] != pair else "pair" for call in run.call_args_list]
    # One nft process per look; an nft that refused the pair is asked for each set from then on, as before.
    assert calls == (["pair", "pair"] if scenario == "happy" else
                     ["pair", "denied4", "denied6", "denied4", "denied6"])
    assert s.RUNTIME.DENIED_TOGETHER["pair"] is (scenario == "happy")
    assert run.call_args_list[-1].args[0][:2] == ["nft", "-j"]


def test_denied_documents(scenario, monkeypatch):
    monkeypatch.setitem(s.RUNTIME.DENIED_TOGETHER, "pair", scenario != "edge")
    commands = []

    def nft(command, **kwargs):
        commands.append(command)
        if scenario == "sad":
            return Mock(returncode=1, stdout="")
        return Mock(returncode=0, stdout='{"nftables": [1]}\n{"nftables": [2]}\n' if ";" in command
                    else json.dumps({"nftables": [command[-1]]}))
    monkeypatch.setattr(s.subprocess, "run", nft)
    found = s.RUNTIME.denied_documents()
    if scenario == "happy":  # one process, both documents
        assert found == [{"nftables": [1]}, {"nftables": [2]}] and len(commands) == 1
    elif scenario == "sad":  # the pair refused, then each set: nothing listed
        assert found == [] and len(commands) == 3 and s.RUNTIME.DENIED_TOGETHER["pair"] is False
    else:  # an nft that refused the pair before: a process per set
        assert found == [{"nftables": ["denied4"]}, {"nftables": ["denied6"]}] and ";" not in sum(commands, [])


def test_maybe_address(scenario):
    values = {"happy": ["1.2.3.4", "::1", "fe80::1%eth0", "", "1.2"], "sad": ["api.example", "1.2.3.4a", "١.2.3.4"],
              "edge": ["1.2.3.²", "localhost", "999.999.999.999", "a:b"]}[scenario]
    expected = {"happy": [True] * 5, "sad": [False] * 3, "edge": [False, False, True, True]}[scenario]
    assert [rt.maybe_address(value) for value in values] == expected


def test_json_documents(scenario):
    if scenario == "sad":
        with pytest.raises(ValueError):
            s.RUNTIME.json_documents('{"a": 1} {"b"')
        return
    text = '{"a": 1}{"b": [2]}\n {"c": {}}\n' if scenario == "edge" else '{"nftables": []}\n'
    assert s.RUNTIME.json_documents(text) == ([{"a": 1}, {"b": [2]}, {"c": {}}] if scenario == "edge"
                                              else [{"nftables": []}])
    assert s.RUNTIME.json_documents(" \n") == []


def test_dns_reply(scenario):
    question = (b"\x07example\x03org\x00" if scenario != "edge" else b"\x03API\x07Example\x03COM\x00") + b"\x00\x01\x00\x01"
    query = b"\xbe\xef" + (b"\x01\x00" if scenario == "happy" else b"\x00\x00") + b"\x00\x01\x00\x00\x00\x00\x00\x00" + question
    if scenario == "sad":
        with pytest.raises(struct_error()):
            s.dns_reply(b"\x00")
        return
    name, reply = s.dns_reply(query)
    assert name == ("example.org" if scenario == "happy" else "api.example.com")
    assert reply[:2] == b"\xbe\xef" and reply[12:] == question
    flags = int.from_bytes(reply[2:4], "big")
    assert flags & 0xF == 3 and flags & 0x8000 and bool(flags & 0x0100) == (scenario == "happy")


def test_dns_query_fault(scenario):
    """Security round 3: the stub answers or forwards only one plain query carrying the one name it looked at."""
    rt = s.RUNTIME
    question = b"\x07example\x03org\x00\x00\x01\x00\x01"
    head = b"\xbe\xef\x01\x00\x00\x01\x00\x00\x00\x00"
    if scenario == "happy":
        assert rt.dns_query_fault(head + b"\x00\x00" + question) is None
        assert rt.dns_query_fault(head + b"\x00\x01" + question + b"\x00\x00\x29\x04\xd0\x00\x00\x00\x00\x00\x00") is None
    elif scenario == "sad":
        assert "2 questions" in rt.dns_query_fault(b"\xbe\xef\x01\x00\x00\x02" + b"\x00" * 6 + question * 2)
        assert "compressed" in rt.dns_query_fault(head + b"\x00\x00" + b"\x07example\xc0\x0c\x00\x01\x00\x01")
        assert "past its records" in rt.dns_query_fault(head + b"\x00\x00" + question + b"x")
        assert "header" in rt.dns_query_fault(b"\x00")
    else:
        # A name of exactly 255 bytes on the wire is the longest; one byte more is refused.
        longest = (b"\x3f" + b"a" * 63) * 3 + b"\x3d" + b"a" * 61 + b"\x00"
        assert rt.dns_query_fault(head + b"\x00\x00" + longest + b"\x00\x01\x00\x01") is None
        longer = (b"\x3f" + b"a" * 63) * 3 + b"\x3e" + b"a" * 62 + b"\x00"
        assert "255" in rt.dns_query_fault(head + b"\x00\x00" + longer + b"\x00\x01\x00\x01")


def test_dns_query_names(scenario):
    rt = s.RUNTIME
    q = lambda name: b"".join(bytes([len(p)]) + p.encode() for p in name.split(".")) + b"\x00\x00\x01\x00\x01"  # noqa: E731
    if scenario == "happy":
        query = b"\x00\x01\x01\x00\x00\x02" + b"\x00" * 6 + q("a.example") + q("B.Example")
        assert rt.dns_query_names(query) == ["a.example", "b.example"]
    elif scenario == "sad":
        assert rt.dns_query_names(b"\x00") == []
    else:
        # A pointer ends the reading: the labels before it still count.
        query = b"\x00\x01\x01\x00\x00\x01" + b"\x00" * 6 + b"\x04pypi\xc0\x0c\x00\x01\x00\x01"
        assert rt.dns_query_names(query) == ["pypi"]


def test_dns_refusal(scenario):
    rt = s.RUNTIME
    query = b"\xbe\xef" + (b"\x01\x00" if scenario != "sad" else b"\x00\x00") + b"\x00\x02" + b"\x00" * 6
    reply = rt.dns_refusal(query, 5 if scenario == "edge" else 1)
    flags = int.from_bytes(reply[2:4], "big")
    assert reply[:2] == b"\xbe\xef" and len(reply) == 12 and reply[4:] == b"\x00" * 8
    assert flags & 0x8000 and flags & 0xF == (5 if scenario == "edge" else 1)
    assert bool(flags & 0x0100) == (scenario != "sad")


def test_git_transport_request(scenario):
    """Security round 3: a Git login goes to Git's smart HTTP requests only, never to a forge's API."""
    rt = s.RUNTIME
    git = [["Content-Type", "application/x-git-upload-pack-request"]]
    if scenario == "happy":
        assert rt.git_transport_request("GET", "/o/r.git/info/refs", "/o/r.git/info/refs?service=git-upload-pack", [])
        assert rt.git_transport_request("POST", "/o/r.git/git-upload-pack", "/o/r.git/git-upload-pack", git)
    elif scenario == "sad":
        assert not rt.git_transport_request("POST", "/api/v1/repos/o/r/contents/git-upload-pack",
                                            "/api/v1/repos/o/r/contents/git-upload-pack", git)
        assert not rt.git_transport_request("POST", "/o/r.git/git-upload-pack", "/o/r.git/git-upload-pack",
                                            [["Content-Type", "application/json"]])
        assert not rt.git_transport_request("GET", "/o/r.git/info/refs", "/o/r.git/info/refs", [])
    else:
        # Two services named, or two content types: neither is Git's request.
        assert not rt.git_transport_request("GET", "/o/r.git/info/refs",
                                            "/o/r.git/info/refs?service=git-upload-pack&service=git-receive-pack", [])
        assert not rt.git_transport_request("POST", "/o/r.git/git-upload-pack", "/o/r.git/git-upload-pack",
                                            git + [["Content-Type", "application/json"]])
        assert not rt.git_transport_request("POST", "/git-upload-pack", "/git-upload-pack", git)


def test_lfs_request_kind(scenario):
    """Security round 3: Git LFS uploads, held while the privacy check is on."""
    rt = s.RUNTIME
    oid = "a" * 64
    if scenario == "happy":
        assert rt.lfs_request_kind("POST", "/o/r.git/info/lfs/objects/batch", []) == "batch"
        assert rt.lfs_request_kind("PUT", f"/o/r.git/info/lfs/objects/{oid}", []) == "object"
    elif scenario == "sad":
        assert rt.lfs_request_kind("GET", f"/o/r.git/info/lfs/objects/{oid}", []) is None
        assert rt.lfs_request_kind("POST", "/o/r.git/git-receive-pack", []) is None
    else:
        assert rt.lfs_request_kind("POST", "/anything", [["Content-Type", "application/vnd.git-lfs+json; charset=utf-8"]]) \
            == "batch"
        assert rt.lfs_request_kind("PUT", f"/g/r.git/gitlab-lfs/objects/{oid}/12", []) == "object"


def test_lfs_batch_uploads(scenario):
    rt = s.RUNTIME
    if scenario == "happy":
        assert rt.lfs_batch_uploads({"operation": "upload"}) and not rt.lfs_batch_uploads({"operation": "download"})
    elif scenario == "sad":
        assert rt.lfs_batch_uploads(rt.AMBIGUOUS) and rt.lfs_batch_uploads(["download"])
    else:
        assert rt.lfs_batch_uploads({"operation": "Download"}) and rt.lfs_batch_uploads({})


def test_no_inspect_notes(scenario):
    if scenario == "happy":
        notes = s.no_inspect_notes(s.parse_args(["claude", "--no-inspect", "cdn.example.org"]))
        assert len(notes) == 1 and "front end" in notes[0] and "cdn.example.org" in notes[0]
    elif scenario == "sad":
        assert s.no_inspect_notes(s.parse_args(["claude"])) == []
    else:
        assert s.no_inspect_notes(s.parse_args(["claude", "--no-proxy", "--no-inspect", "cdn.example.org"])) == []


def test_forward_dns(scenario):
    """The DNS stub's forwarder: the first nameserver whose answer carries the query's id."""
    import socket as _socket
    import threading
    query = b"\xbe\xef\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00\x07example\x03org\x00\x00\x01\x00\x01"
    server = _socket.socket(_socket.AF_INET, _socket.SOCK_DGRAM)
    server.bind(("127.0.0.1", 0))
    port = server.getsockname()[1]

    def answer():
        data, peer = server.recvfrom(4096)
        ident = data[:2] if scenario != "sad" else b"\x00\x00"  # sad: an answer to another query
        server.sendto(ident + b"\x81\x80" + data[4:], peer)
    thread = threading.Thread(target=answer, daemon=True)
    thread.start()
    try:
        if scenario == "happy":
            found = rt.forward_dns(query, ["127.0.0.1"], timeout=2.0, port=port)
            assert found is not None and found[1] == "127.0.0.1" and found[0][:2] == b"\xbe\xef"
        elif scenario == "sad":
            assert rt.forward_dns(query, ["127.0.0.1"], timeout=1.0, port=port) is None
            assert rt.forward_dns(query, [], port=port) is None
        else:
            # A nameserver that cannot be reached is skipped; the next one answers.
            found = rt.forward_dns(query, ["::1" if _socket.has_ipv6 else "127.0.0.2", "127.0.0.1"],
                                   timeout=0.5, port=port)
            assert found is not None and found[1] == "127.0.0.1"
    finally:
        thread.join(timeout=3)
        server.close()


def test_dns_upstream(scenario, monkeypatch):
    """The DNS stub's socket to a nameserver: UDP, marked DNS_STUB_MARK (the only packets the runtime chain lets
    through to the nameservers of `net allow --dns`); unmarked where no mark can be set."""
    import socket as _socket
    mark, real, marks = getattr(_socket, "SO_MARK", 36), _socket.socket, []

    class Recording(real):
        def setsockopt(self, level, option, value, *rest):
            if level == _socket.SOL_SOCKET and option == mark:
                if scenario == "sad":
                    raise PermissionError(1, "Operation not permitted")  # no CAP_NET_ADMIN
                marks.append(value)
                return None
            return super().setsockopt(level, option, value, *rest)
    family = _socket.AF_INET6 if scenario == "edge" and _socket.has_ipv6 else _socket.AF_INET
    with monkeypatch.context() as patched:
        patched.setattr(rt.socket, "socket", Recording)
        sock = rt.dns_upstream(family)
    try:
        assert sock.type == _socket.SOCK_DGRAM and sock.family == family
        assert marks == ([] if scenario == "sad" else [rt.DNS_STUB_MARK])
    finally:
        sock.close()


def struct_error():
    import struct
    return struct.error


def test_dns_logger(scenario, tmp_path, monkeypatch):
    monkeypatch.setattr(sr, "LOG_DIR", tmp_path)
    name = {"happy": b"\x04evil\x07example\x00", "edge": b"\x03api\x06openai\x03com\x00"}.get(scenario, b"")
    packet = b"\x00\x01\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00" + name + b"\x00\x01\x00\x01"
    sock = Mock()
    sock.recvfrom.side_effect = [(b"\x01" if scenario == "sad" else packet, ("127.0.0.1", 5353)), StopLoop()]
    monkeypatch.setattr(s.socket, "socket", lambda *a: sock)
    with pytest.raises(StopLoop):
        s.dns_logger({"api.openai.com"})
    sock.bind.assert_called_once_with(("127.0.0.1", 53))
    log = tmp_path / "egress-denied.jsonl"
    hosts = [json.loads(line)["host"] for line in log.read_text().splitlines()] if log.exists() else []
    assert hosts == (["evil.example"] if scenario == "happy" else [])
    assert sock.sendto.called == (scenario != "sad")


def wildcard_query(name=b"\x03api\x07example\x03com\x00", qtype=1):
    return b"\x12\x34\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00" + name + qtype.to_bytes(2, "big") + b"\x00\x01"


def test_dns_address_reply(scenario):
    rt = s.RUNTIME
    if scenario == "happy":
        reply = rt.dns_address_reply(wildcard_query(), ["203.0.113.7", "2001:db8::1", "198.51.100.2"])
        assert reply[:2] == b"\x12\x34" and int.from_bytes(reply[2:4], "big") == 0x8180 | 0x0100
        assert int.from_bytes(reply[6:8], "big") == 2  # the A records only
        record = b"\xc0\x0c\x00\x01\x00\x01" + (30).to_bytes(4, "big") + b"\x00\x04"
        assert reply.endswith(record + bytes([203, 0, 113, 7]) + record + bytes([198, 51, 100, 2]))
        aaaa = rt.dns_address_reply(wildcard_query(qtype=28), ["203.0.113.7", "2001:db8::1"])
        assert int.from_bytes(aaaa[6:8], "big") == 1 and aaaa.endswith(socket.inet_pton(socket.AF_INET6, "2001:db8::1"))
    elif scenario == "sad":
        # Another type (MX), or a question cut short: no answer of ours, the caller sends its refusal.
        assert rt.dns_address_reply(wildcard_query(qtype=15), ["203.0.113.7"]) is None
        assert rt.dns_address_reply(b"\x12\x34" + b"\x00" * 10 + b"\x03api", ["203.0.113.7"]) is None
    else:
        # No address of the asked type: NOERROR without answers (NODATA), so the client takes the other type.
        reply = rt.dns_address_reply(wildcard_query(qtype=28), ["203.0.113.7", "not an address"])
        assert int.from_bytes(reply[2:4], "big") & 0xF == 0 and int.from_bytes(reply[6:8], "big") == 0


def test_dns_servfail(scenario):
    """The stub's NXDOMAIN as SERVFAIL (RCODE 2, a failure for now) where the nameservers given did not answer."""
    rt = s.RUNTIME
    if scenario == "happy":
        nx = b"\x12\x34\x81\x83" + b"\x00\x01" + b"\x00" * 6 + b"\x03api\x00"
        reply = rt.dns_servfail(nx)
        assert reply[3] == 0x82 and reply[:3] == nx[:3] and reply[4:] == nx[4:]
    elif scenario == "sad":
        assert rt.dns_servfail(b"\x12\x34\x81") == b"\x12\x34\x81", "too short for a header: as it came"
    else:
        assert rt.dns_servfail(b"\x12\x34\x81\xa0" + b"\x00" * 8)[3] == 0xA2, "the flags beside the code stay"

def test_dns_answer_addresses(scenario):
    """The addresses of a reply's answer section (the stub notes them for the SYN gate's name hint); never an error."""
    rt = s.RUNTIME
    query = wildcard_query()
    if scenario == "happy":
        assert rt.dns_answer_addresses(rt.dns_address_reply(query, ["198.51.100.7", "198.51.100.8"])) == \
            ["198.51.100.7", "198.51.100.8"]
    elif scenario == "sad":
        assert rt.dns_answer_addresses(b"") == [] and rt.dns_answer_addresses(b"\xff" * 30) == []
    else:  # cut in the middle of a record, and a count the packet does not hold
        good = rt.dns_address_reply(query, ["198.51.100.7"])
        assert rt.dns_answer_addresses(good[:-2]) == []
        assert rt.dns_answer_addresses(good[:6] + b"\xff\xff" + good[8:]) == ["198.51.100.7"]


def test_dns_name_end(scenario):
    """Where the name at a position of a DNS packet ends: after its labels, or after its two-byte pointer."""
    rt = s.RUNTIME
    if scenario == "happy":
        assert rt.dns_name_end(b"\x03api\x07example\x03com\x00X", 0) == 17
    elif scenario == "sad":
        with pytest.raises(IndexError):
            rt.dns_name_end(b"\x03api\x07exa", 0)
        with pytest.raises(ValueError):
            rt.dns_name_end(b"\x40" + b"a" * 64, 0)
    else:
        assert rt.dns_name_end(b"\xc0\x0cXX", 0) == 2


def test_dns_pinned_reply(scenario):
    """A name that exists here: its addresses for A/AAAA, NOERROR without answers for another type (never the stub's
    NXDOMAIN, which would say the name does not exist), the refusal itself for a question the stub cannot read."""
    rt = s.RUNTIME
    if scenario == "happy":
        reply = rt.dns_pinned_reply(wildcard_query(), ["203.0.113.7"], b"\x12\x34\x81\x83" + b"\x00" * 8)
        assert reply.endswith(bytes([203, 0, 113, 7])) and int.from_bytes(reply[2:4], "big") & 0xF == 0
    elif scenario == "sad":
        query = wildcard_query(qtype=16)  # TXT: no record of that type, the name still exists
        refusal = query[:2] + b"\x81\x83" + query[4:]
        reply = rt.dns_pinned_reply(query, ["203.0.113.7"], refusal)
        assert reply[3] & 0xF == 0 and reply[3] & 0x80 and reply[4:] == refusal[4:], "NOERROR, nothing else changed"
    else:
        cut = b"\x12\x34" + b"\x00" * 10 + b"\x03api"
        refused = b"\x12\x34\x81\x85" + b"\x00" * 8  # REFUSED (not NXDOMAIN): passed on as it is
        assert rt.dns_pinned_reply(cut, ["203.0.113.7"], refused) == refused
        assert rt.dns_pinned_reply(cut, ["203.0.113.7"], b"\x12") == b"\x12"

def test_public_address(scenario):
    rt = s.RUNTIME
    ip = ipaddress.ip_address
    if scenario == "happy":
        assert rt.public_address(ip("203.0.114.9")) is not None and rt.public_address(ip("2606:4700::1111"))
    elif scenario == "sad":
        for value in ["10.0.0.1", "127.0.0.1", "192.168.1.1", "::1", "fd00::1", "169.254.1.1"]:
            assert not rt.public_address(ip(value))
    else:
        # NAT64 counts as global to Python, but a local translator turns it into any IPv4 address.
        assert ip("64:ff9b::7f00:1").is_global and not rt.public_address(ip("64:ff9b::7f00:1"))
        assert not rt.public_address(ip("64:ff9b:1::a00:1"))


def test_a_remembered_name_resolving_to_nat64_is_not_opened(tmp_path):
    """NAT64 counts as global to Python, yet a local translator turns 64:ff9b::a00:1 into 10.0.0.1: a name approved
    "always" that resolves there now is not opened at the next start."""
    a = argparse.Namespace(policy={})
    pins, notes = s.remembered_pins(a, ["api.example.org"], lambda names: {"api.example.org": ["64:ff9b::a00:1"]})
    assert "api.example.org" not in pins and any("not public" in note for note in notes)


def test_wildcard_suffix(scenario):
    rt = s.RUNTIME
    if scenario == "happy":
        assert rt.wildcard_suffix("*.example.com") == "example.com" and rt.wildcard_suffix("*.A.Example.org") == "a.example.org"
    elif scenario == "sad":
        for value in ["*.com", "example.com", "*example.com", "*.*.example.com", "*.exa mple.com", "*.", None, "*.-a.com"]:
            with pytest.raises(ValueError, match="host wildcard"):
                rt.wildcard_suffix(value)
    else:
        # Below a public suffix or a hosting service anyone has names of their own: the agent could rent one.
        for value in ["*.co.uk", "*.com.au", "*.github.io", "*.ec2.amazonaws.com", "*.herokuapp.com", "*.nip.io"]:
            with pytest.raises(ValueError, match="anyone can have"):
                rt.wildcard_suffix(value)
        assert rt.wildcard_suffix("*.shop.co.uk") == "shop.co.uk"  # a company's own domain below one is fine


def test_wildcard_reach(scenario):
    rt = s.RUNTIME
    if scenario == "happy":
        assert rt.wildcard_reach("*.example.com") == ("example.com", None)
        assert rt.wildcard_reach("*.blob.core.windows.net") == ("blob.core.windows.net", "blob.core.windows.net")
    elif scenario == "sad":  # refused always: no wildcard, a registry's public suffix
        for value in ("*.com", "example.com", "*.co.uk", "*.kyoto.jp"):
            with pytest.raises(ValueError):
                rt.wildcard_reach(value)
    else:  # the most specific shared suffix is named; one the service runs itself is none
        assert rt.wildcard_reach("*.a.b.github.io") == ("a.b.github.io", "github.io")
        assert rt.wildcard_reach("*.actions.githubusercontent.com")[1] is None


def test_shared_wildcard(scenario):
    rt = s.RUNTIME
    if scenario == "happy":
        assert rt.shared_wildcard("*.github.io") == "github.io" and rt.shared_wildcard("*.example.org") is None
    elif scenario == "sad":
        with pytest.raises(ValueError) as caught:
            rt.shared_wildcard("*.co.uk")
        assert not isinstance(caught.value, rt.SharedWildcardError)
    else:
        assert rt.shared_wildcard("*.Blob.Core.Windows.Net") == "blob.core.windows.net"


def test_shared_wildcard_risk(scenario):
    rt = s.RUNTIME
    if scenario == "happy":
        assert "could open any server anyone rents below github.io, and send data there" in \
            rt.shared_wildcard_risk("*.github.io")
    elif scenario == "sad":  # no shared one, or refused always: no risk to confirm
        assert rt.shared_wildcard_risk("*.example.org") is None and rt.shared_wildcard_risk("*.com") is None
    else:
        assert rt.shared_wildcard_risk("*.Mine.GitHub.io").startswith("*.mine.github.io lies below github.io")


def test_confirmed_argv(scenario):
    a = argparse.Namespace(shared_answered=["*.github.io"])
    if scenario == "happy":  # before the agent's own arguments
        assert s.confirmed_argv(a, ["claude", "-A", "*.github.io", "--", "-p", "x"]) == [
            "claude", "-A", "*.github.io", "--allow-shared-wildcard", "*.github.io", "--", "-p", "x"]
    elif scenario == "sad":  # nothing confirmed by a question: as it was
        assert s.confirmed_argv(argparse.Namespace(), ["claude"]) == ["claude"]
    else:  # without "--": at the end
        assert s.confirmed_argv(a, ["claude"]) == ["claude", "--allow-shared-wildcard", "*.github.io"]


def test_expand_shared_wildcards(scenario):
    a = argparse.Namespace(allow_shared_wildcard=[], allow_host=["x.example"])
    if scenario == "happy":
        a.allow_shared_wildcard = ["*.github.io"]
        assert s.expand_shared_wildcards(a) == ["*.github.io"]
        assert a.allow_host == ["x.example", "*.github.io"] and a.shared_confirmed == {"*.github.io"}
    elif scenario == "sad":  # nothing given: nothing added, nothing confirmed
        assert s.expand_shared_wildcards(a) == [] and a.shared_confirmed == set()
    else:  # given already as --allow-host: once, and confirmed
        a.allow_host.append("*.github.io")
        a.allow_shared_wildcard = ["*.GitHub.io"]
        assert s.expand_shared_wildcards(a) == [] and a.allow_host.count("*.github.io") == 1
        assert a.shared_confirmed == {"*.github.io"}


def test_shared_wildcards(scenario):
    if scenario == "happy":
        a = s.parse_args(["claude", "--no-config", "--allow-shared-wildcard", "*.github.io"])
        assert s.shared_wildcards(a) == {"*.github.io": "github.io"}
    elif scenario == "sad":  # given with --allow-host and not confirmed: not marked (validate refuses it)
        a = s.parse_args(["claude", "--no-config", "--allow-host", "*.github.io"])
        assert s.shared_wildcards(a) == {}
    else:  # offline: no wildcards at all
        a = s.parse_args(["claude", "--no-config", "--allow-shared-wildcard", "*.github.io", "--offline"])
        assert s.shared_wildcards(a) == {}


def test_confirm_shared_wildcards(scenario, monkeypatch):
    monkeypatch.setattr(s, "_WARNED", set())
    if scenario == "happy":
        a = s.parse_args(["claude", "--no-config", "--allow-host", "*.github.io", "--yes"])
        assert len(s.confirm_shared_wildcards(a)) == 1 and a.shared_confirmed == {"*.github.io"}
    elif scenario == "sad":  # no terminal, no --yes: left for validate() to refuse
        a = s.parse_args(["claude", "--no-config", "--allow-host", "*.github.io"])
        assert s.confirm_shared_wildcards(a, ask=lambda text: False) == [] and a.shared_confirmed == set()
        with pytest.raises(ValueError, match="--allow-shared-wildcard"):
            s.validate(a)
    else:  # an own domain's wildcard is never asked about
        a = s.parse_args(["claude", "--no-config", "--allow-host", "*.example.org"])
        assert s.confirm_shared_wildcards(a, ask=lambda text: pytest.fail("asked")) == []


def test_under_wildcard(scenario):
    rt = s.RUNTIME
    if scenario == "happy":
        assert rt.under_wildcard("api.example.com", {"example.com"}) and rt.under_wildcard("a.b.example.com", {"example.com"})
    elif scenario == "sad":
        # Not the domain itself, not a name that merely ends the same way.
        assert not rt.under_wildcard("example.com", {"example.com"}) and not rt.under_wildcard("evilexample.com", {"example.com"})
    else:
        assert rt.under_wildcard("API.Example.COM.", {"example.com"}) and not rt.under_wildcard("x.example.com", set())


def test_reserved_name(scenario):
    rt = s.RUNTIME
    if scenario == "happy":
        assert all(rt.reserved_name(n) for n in ("proxy.example", "a.invalid", "collect.r5.test", "app.localhost"))
    elif scenario == "sad":
        # The example domains that resolve, and names that merely look alike, are asked about as any other.
        assert not any(rt.reserved_name(n) for n in ("example.com", "proxy.example.org", "latest", "my-test", "test.io"))
    else:
        assert rt.reserved_name("PROXY.Example.") and rt.reserved_name("test") and not rt.reserved_name("")


def test_change_wildcards(scenario, monkeypatch):
    rt = s.RUNTIME
    monkeypatch.setattr(rt, "WILDCARDS", set())
    if scenario == "happy":
        assert rt.change_wildcards({"add": ["*.example.com", "*.Example.org"]}) == ["example.com", "example.org"]
        assert rt.change_wildcards({"remove": ["*.example.org"]}) == ["example.com"]
    elif scenario == "sad":
        for forbid, mode in ((["--allow-host"], None), ((), {"name": "high", "refuses": ["--allow-host"]})):
            with pytest.raises(ValueError, match="refused for this run"):
                rt.change_wildcards({"add": ["*.example.com"]}, forbid, mode)
        assert rt.WILDCARDS == set()
    else:
        with pytest.raises(ValueError, match="host wildcard"):
            rt.change_wildcards({"add": ["*.com"]})
        assert rt.change_wildcards({"remove": ["*.example.com"]}, ["--allow-host"]) == []  # taking back is always allowed


def test_domain_of(scenario):
    if scenario == "happy":
        assert s.domain_of("example.org") == "example.org" and s.domain_of("Example.CO.uk") == "example.co.uk"
    elif scenario == "sad":  # what --allow-host '*.DOMAIN' refuses, named as --allow-domain
        for value, reason in (("co.uk", "refused: it reaches co.uk"), ("github.io", "refused: it reaches github.io"),
                              ("org", "a whole top-level domain"), ("bad host.org", "not a domain name"),
                              ("bücher.de", "xn-- form")):
            with pytest.raises(ValueError, match=f"^--allow-domain .*{reason}"):
                s.domain_of(value)
    else:  # one leading "*." or "." and one trailing "." name the same domain; no more than one
        assert {s.domain_of(v) for v in ("*.example.org", ".example.org", "example.org.", "*.example.org.")} == \
            {"example.org"}
        for value in ("..example.org", "example.org..", "*.", ".", ""):
            with pytest.raises(ValueError, match="not a domain name"):
                s.domain_of(value)


def test_expand_domains(scenario):
    a = argparse.Namespace(allow_domain=[], allow_host=["x.example"])
    if scenario == "happy":
        a.allow_domain = ["Example.org"]
        assert s.expand_domains(a) == ["example.org", "*.example.org"]
        assert a.allow_host == ["x.example", "example.org", "*.example.org"]
    elif scenario == "sad":  # a refused domain adds nothing; validate() names it
        a.allow_domain = ["github.io", "com"]
        assert s.expand_domains(a) == [] and a.allow_host == ["x.example"]
        assert s.expand_domains(argparse.Namespace(allow_host=[])) == []  # a namespace without the option
    else:  # what --allow-host names already, and the domain given twice, each once
        a.allow_host, a.allow_domain = ["example.org"], ["example.org", "*.example.org"]
        assert s.expand_domains(a) == ["*.example.org"] and a.allow_host == ["example.org", "*.example.org"]


def test_host_wildcards(scenario, tmp_path):
    (tmp_path / "w").mkdir()
    extra = {"happy": ["--allow-host", "*.Example.com", "--allow-host", "api.example.org"], "sad": ["--offline"],
             "edge": ["--allow-host", "*.example.com", "--allow-host", "*.EXAMPLE.com"]}[scenario]
    a = s.parse_args(["claude", "--workspace", str(tmp_path / "w"), *extra])
    if scenario == "sad":
        assert s.host_wildcards(a) == []
        return
    assert s.host_wildcards(a) == ["*.example.com"]
    assert not any(h.startswith("*.") for h in s.allowed_hosts(a))  # never resolved nor pinned as a name
    if scenario == "happy":
        assert "api.example.org" in s.allowed_hosts(a)


def test_wildcard_lookups_are_held_and_answered_with_their_addresses(monkeypatch, tmp_path):
    monkeypatch.setattr(sr, "LOG_DIR", tmp_path)
    sock = Mock()
    sent = threading.Event()
    sock.sendto.side_effect = lambda data, peer: sent.set()
    sock.recvfrom.side_effect = [(wildcard_query(), ("127.0.0.1", 5353)), StopLoop()]
    monkeypatch.setattr(s.socket, "socket", lambda *a: sock)
    broker = Mock()
    broker.ask.return_value = {"decision": "allow", "scope": "run", "addresses": ["203.0.113.7"]}
    with pytest.raises(StopLoop):
        s.RUNTIME.dns_logger(set(), broker=broker, wildcards=lambda: {"example.com"})
    assert sent.wait(5)
    reply = sock.sendto.call_args[0][0]
    assert int.from_bytes(reply[6:8], "big") == 1 and reply.endswith(bytes([203, 0, 113, 7]))
    name, details = broker.ask.call_args[0]
    assert name == "dns" and details["name"] == "api.example.com" and broker.ask.call_args[1] == {"wait": True}
    assert not (tmp_path / "egress-denied.jsonl").exists()  # held, not refused
    # Refused on the host (outside the policy, no public address): the client gets the refusal, not a hang.
    sock.sendto.reset_mock()
    sent.clear()
    sock.recvfrom.side_effect = [(wildcard_query(), ("127.0.0.1", 5353)), StopLoop()]
    broker.ask.return_value = {"decision": "deny", "scope": "run"}
    with pytest.raises(StopLoop):
        s.RUNTIME.dns_logger(set(), broker=broker, wildcards=lambda: {"example.com"})
    assert sent.wait(5) and int.from_bytes(sock.sendto.call_args[0][0][2:4], "big") & 0xF == 3


def test_file_logger(scenario, tmp_path, monkeypatch):
    import struct
    monkeypatch.setattr(sr, "LOG_DIR", tmp_path / "log")
    (tmp_path / "log").mkdir()
    root = tmp_path / "work"
    (root / "sub").mkdir(parents=True)
    libc = Mock()
    libc.inotify_init1.return_value = -1 if scenario == "sad" else 7
    watched = []
    # Watches go through the walked directory's descriptor (/proc/self/fd/N), never a path a swap could redirect.
    libc.inotify_add_watch.side_effect = lambda fd, path, mask: watched.append(
        os.readlink(os.fsdecode(path)) if os.fsdecode(path).startswith("/proc/self/fd/") else "not by descriptor") \
        or len(watched)
    monkeypatch.setattr(s.RUNTIME.ctypes, "CDLL", lambda *a, **kw: libc)
    def event(wd, mask, name):
        raw = name.encode() + b"\0" * (16 - len(name))
        return struct.pack("iIII", wd, mask, 0, len(raw)) + raw
    reads = {"happy": [event(1, 0x8, "a.txt") + event(1, 0x10, "a.txt") + event(1, 0x8, "a.txt")],
             "edge": [event(1, 0x40000100, "newdir") + event(1, 0x40000010, "sub") + event(1, 0x4000, "")
                      # The watch of sub ends (IN_IGNORED): its path is forgotten, later events carry "?".
                      + event(2, 0x8000, "") + event(2, 0x8, "late.txt")]}
    monkeypatch.setattr(s.os, "read", Mock(side_effect=[*reads.get(scenario, []), StopLoop()]))
    if scenario == "edge":
        (root / "newdir").mkdir()
    if scenario == "sad":
        s.file_logger([str(root)])
    else:
        with pytest.raises(StopLoop):
            s.file_logger([str(root)])
    records = [json.loads(line) for line in (tmp_path / "log/files.jsonl").read_text().splitlines()]
    if scenario == "happy":  # (the read is summed per folder: written when its window ends or the log stops)
        assert sorted(watched) == [str(root), str(root / "sub")]
        assert [(r["action"], r["path"]) for r in records] == [("write", str(root / "a.txt"))]
    elif scenario == "edge":
        assert str(root / "newdir") in watched
        assert [r.get("action") for r in records] == ["create", None, "write"]
        assert "overflow" in records[1]["error"]
        assert records[2]["path"] == os.path.join("?", "late.txt")
    else:
        assert records == [{"time": records[0]["time"], "error": "inotify unavailable"}]


def test_file_logger_watches_what_it_walked_never_through_a_link(tmp_path, monkeypatch):
    """Each watch goes through the descriptor of the directory the walk opened (no link followed): a directory the
    agent swaps for a link to elsewhere, or a link inside the tree, never adds a watch outside it."""
    monkeypatch.setattr(sr, "LOG_DIR", tmp_path / "log")
    (tmp_path / "log").mkdir()
    root, outside = tmp_path / "work", tmp_path / "outside"
    (root / "sub").mkdir(parents=True)
    (outside / "secret").mkdir(parents=True)
    (root / "link").symlink_to(outside, target_is_directory=True)
    libc, watched = Mock(), []
    libc.inotify_init1.return_value = 7
    libc.inotify_add_watch.side_effect = lambda fd, path, mask: watched.append((os.readlink(os.fsdecode(path)), mask)) \
        or len(watched)
    monkeypatch.setattr(s.RUNTIME.ctypes, "CDLL", lambda *a, **kw: libc)
    monkeypatch.setattr(s.os, "read", Mock(side_effect=StopLoop()))
    with pytest.raises(StopLoop):
        s.file_logger([str(root)])
    assert sorted(path for path, _ in watched) == [str(root), str(root / "sub")]
    # The descriptor's link must be followed (no IN_DONT_FOLLOW), and only a directory is taken (IN_ONLYDIR).
    assert all(not mask & 0x02000000 and mask & 0x01000000 for _, mask in watched)


def test_file_logger_follows_a_deep_tree_only_so_far(tmp_path, monkeypatch):
    """A tree a thousand levels deep (built where nothing watches, then moved in) must not end the file log by a
    RecursionError: it is followed FILE_DEPTH levels deep."""
    monkeypatch.setattr(sr, "LOG_DIR", tmp_path / "log")
    monkeypatch.setattr(s.RUNTIME, "FILE_DEPTH", 20)
    (tmp_path / "log").mkdir()
    root = tmp_path / "work"
    deep = root
    for _ in range(40):
        deep = deep / "d"
    deep.mkdir(parents=True)
    libc, watched = Mock(), []
    libc.inotify_init1.return_value = 7
    libc.inotify_add_watch.side_effect = lambda fd, path, mask: watched.append(1) or len(watched)
    monkeypatch.setattr(s.RUNTIME.ctypes, "CDLL", lambda *a, **kw: libc)
    monkeypatch.setattr(s.os, "read", Mock(side_effect=StopLoop()))
    with pytest.raises(StopLoop):
        s.file_logger([str(root)])
    assert 20 <= len(watched) <= 21


def test_watch_budget(scenario, tmp_path):
    rt = s.RUNTIME
    limits = tmp_path / "sys/fs/inotify"
    limits.mkdir(parents=True)
    if scenario == "happy":
        (limits / "max_user_watches").write_text("8192\n")
        assert rt.watch_budget(tmp_path) == 4096  # half of the user's: the rest for their own programs
    elif scenario == "sad":
        assert rt.watch_budget(tmp_path) == rt.FILE_WATCHES // 8  # unknown: a modest share
    else:
        (limits / "max_user_watches").write_text("1048576\n")
        assert rt.watch_budget(tmp_path) == rt.FILE_WATCHES


def test_file_logger_forgets_old_paths(tmp_path, monkeypatch):
    """The de-duplication (FILE_REPEAT_SECONDS) keeps at most FILE_RECENT_LIMIT paths: a long run touches millions."""
    import struct
    monkeypatch.setattr(sr, "LOG_DIR", tmp_path / "log")
    (tmp_path / "log").mkdir()
    (tmp_path / "work").mkdir()
    monkeypatch.setattr(s.RUNTIME, "FILE_RECENT_LIMIT", 8)
    libc = Mock()
    libc.inotify_init1.return_value = 7
    libc.inotify_add_watch.return_value = 1
    monkeypatch.setattr(s.RUNTIME.ctypes, "CDLL", lambda *a, **kw: libc)
    def event(name):
        raw = name.encode() + b"\0" * (16 - len(name))
        return struct.pack("iIII", 1, 0x8, 0, len(raw)) + raw
    batch = b"".join(event(f"f{i}.txt") for i in range(50)) + event("f0.txt")
    monkeypatch.setattr(s.os, "read", Mock(side_effect=[batch, StopLoop()]))
    with pytest.raises(StopLoop):
        s.file_logger([str(tmp_path / "work")])
    records = [json.loads(line) for line in (tmp_path / "log/files.jsonl").read_text().splitlines()]
    # Every distinct path is logged; f0.txt again within the window was forgotten under the limit and logged again.
    assert len(records) == 51 and records[-1]["path"].endswith("f0.txt")


def test_file_logger_logs_a_repeat_once_per_window(tmp_path, monkeypatch):
    """The same read or write of the same file again and again (a transcript, a database) is one record per
    FILE_REPEAT_SECONDS: files.jsonl of a run of days was 8 GB."""
    import struct
    monkeypatch.setattr(sr, "LOG_DIR", tmp_path / "log")
    (tmp_path / "log").mkdir()
    (tmp_path / "work").mkdir()
    libc = Mock()
    libc.inotify_init1.return_value = 7
    libc.inotify_add_watch.return_value = 1
    monkeypatch.setattr(s.RUNTIME.ctypes, "CDLL", lambda *a, **kw: libc)
    clock = iter([0, 0, 1, 10, 29, 31, 31, 31])
    monkeypatch.setattr(s.RUNTIME.time, "monotonic", lambda: next(clock, 100))

    def event(name, mask=0x8):
        raw = name.encode() + b"\0" * (16 - len(name))
        return struct.pack("iIII", 1, mask, 0, len(raw)) + raw
    batch = event("db.sqlite") * 5 + event("db.sqlite", 0x10) + event("other.txt")
    monkeypatch.setattr(s.os, "read", Mock(side_effect=[batch, StopLoop()]))
    with pytest.raises(StopLoop):
        s.file_logger([str(tmp_path / "work")], reads="files")  # each file's read, as before (defaults file_reads)
    records = [json.loads(line) for line in (tmp_path / "log/files.jsonl").read_text().splitlines()]
    assert [(r["action"], r["path"].rsplit("/", 1)[-1]) for r in records] == [
        ("write", "db.sqlite"), ("write", "db.sqlite"), ("read", "db.sqlite"), ("write", "other.txt")]


def test_live_watches(scenario, tmp_path):
    proc = tmp_path / "proc"
    (proc / "self" / "fd").mkdir(parents=True)
    (proc / "self" / "fdinfo").mkdir()
    (proc / "self" / "fd" / "7").symlink_to("anon_inode:inotify" if scenario != "sad" else "/dev/null")
    (proc / "self" / "fdinfo" / "7").write_text(
        "pos:\t0\nflags:\t02000000\n"
        + ("inotify wd:1 ino:2 sdev:3 mask:4 ignored_mask:0\ninotify wd:1a ino:5 sdev:3 mask:4 ignored_mask:0\n"
           if scenario == "happy" else ""))
    if scenario == "happy":
        assert s.RUNTIME.live_watches(7, proc) == {1, 0x1a}  # hexadecimal, as the kernel writes them
    elif scenario == "sad":
        assert s.RUNTIME.live_watches(7, proc) is None  # not an inotify instance: nothing may be pruned
        assert s.RUNTIME.live_watches(8, proc) is None
    else:
        assert s.RUNTIME.live_watches(7, proc) == set()  # every watch gone


def test_file_logger_matches_the_kernels_watches_after_an_overflow(tmp_path):
    """Directories removed while the queue overflowed: their IN_IGNORED are lost, so their entries go when the table
    is matched with the kernel's watches; real inotify, a real overflow."""
    root = tmp_path / "work"
    for i in range(300):
        (root / f"d{i}" / "x").mkdir(parents=True)
    log = tmp_path / "log"
    log.mkdir()
    rt_module = s.RUNTIME
    stop = threading.Event()
    old = rt_module.LOG_DIR
    rt_module.LOG_DIR = log
    rt_module.MEMORY_PARTS.pop("file watches", None)
    watches = lambda: rt_module.MEMORY_PARTS.get("file watches", lambda: 0)()  # noqa: E731
    try:
        thread = threading.Thread(target=rt_module.file_logger, args=([str(root)], stop, 3600), daemon=True)
        thread.start()
        deadline = time.monotonic() + 30
        while watches() < 601 and time.monotonic() < deadline:
            time.sleep(0.05)
        assert watches() == 601
        # A real overflow, then the directories go: the logger is told by the queue's overflow event.
        # The logger held at its next line while the queue fills past the kernel's limit and the directories go.
        original, held = rt_module.log_event, threading.Event()
        rt_module.log_event = lambda *a: (held.wait(30), original(*a))
        for i in range(300):
            for j in range(30):
                (root / f"d{i}" / "x" / f"f{j}").write_text("x")
        for i in range(300):
            shutil.rmtree(root / f"d{i}")
        held.set()
        deadline = time.monotonic() + 120
        while time.monotonic() < deadline and watches() > 1:
            time.sleep(0.2)
        rt_module.log_event = original
        records = (log / "files.jsonl").read_text()
        assert watches() == 1  # only the root is left, as in the kernel
        if "overflow" not in records:
            pytest.skip("this machine drained the queue in time: no overflow to recover from")
    finally:
        stop.set()
        rt_module.LOG_DIR = old


def test_file_logger_stops_when_the_supervisor_sheds_memory(tmp_path, monkeypatch):
    monkeypatch.setattr(sr, "LOG_DIR", tmp_path / "log")
    monkeypatch.setattr(rt, "MEMORY_SHEDDERS", {})
    (tmp_path / "log").mkdir()
    (tmp_path / "work").mkdir()
    stop = threading.Event()
    thread = threading.Thread(target=rt.file_logger, args=([str(tmp_path / "work")], stop), daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while "file log" not in rt.MEMORY_SHEDDERS and time.monotonic() < deadline:
        time.sleep(0.02)
    rt.MEMORY_SHEDDERS["file log"]()
    thread.join(5)
    assert not thread.is_alive() and not stop.is_set()  # ended by itself: the run goes on
    assert "ran short of memory" in (tmp_path / "log/files.jsonl").read_text()


def test_memory_shedder(scenario, monkeypatch):
    monkeypatch.setattr(rt, "MEMORY_SHEDDERS", {})
    calls = []
    if scenario == "happy":
        assert rt.memory_shedder("cache", lambda: calls.append(1)) is rt.MEMORY_SHEDDERS["cache"]
        rt.MEMORY_SHEDDERS["cache"]()
        assert calls == [1]
    elif scenario == "sad":
        assert rt.MEMORY_SHEDDERS == {}  # nothing registered: nothing to shed
    else:
        rt.memory_shedder("same", lambda: calls.append("old"))
        rt.memory_shedder("same", lambda: calls.append("new"))
        rt.MEMORY_SHEDDERS["same"]()
        assert calls == ["new"]


def test_memory_guard_sheds_once_from_its_threshold(tmp_path):
    rss, calls = [100 << 20], []
    guard = rt.MemoryGuard(tmp_path, rss=lambda: rss[0], trim=lambda: None, trace=False, shed_from=768 << 20,
                           shedders={"file log": lambda: calls.append("files"), "broken": lambda: 1 / 0})
    guard.check()
    assert calls == []
    rss[0] = 800 << 20
    guard.check()
    guard.check()
    assert calls == ["files"] and guard.shed == ["file log", "broken"]  # once each; a broken one does not stop it
    lines = [json.loads(line) for line in (tmp_path / rt.SUPERVISOR_MEMORY_FILE).read_text().splitlines()]
    assert {"shed": ["file log", "broken"]}.items() <= lines[0].items()


def test_oauth_fields(scenario):
    oauth = {"happy": {"accessToken": "a", "expiresAt": 5, "scopes": ["x"]},
             "sad": {"accessToken": 1, "expiresAt": True, "scopes": ["x", 2], "evil": "y"},
             "edge": {"expiresAt": 1.5, "refreshTokenExpiresAt": 0, "subscriptionType": "max"}}[scenario]
    fields = {**s.OAUTH_TOKEN_FIELDS, **s.OAUTH_INFO_FIELDS}
    expected = {"happy": oauth, "sad": {}, "edge": oauth}[scenario]
    assert s.oauth_fields(oauth, fields) == expected


def test_claude_oauth(scenario, tmp_path):
    path = tmp_path / "credentials.json"
    if scenario == "sad":
        path.write_text('{"claudeAiOauth": {"accessToken": "", "refreshToken": "x", "expiresAt": 1}}')
        assert s.claude_oauth(path) is None
        assert s.claude_oauth(tmp_path / "missing.json") is None
    else:
        claude_credentials(path, 2.5e12 if scenario == "edge" else 2000)
        assert s.claude_oauth(path)["refreshToken"] == "refresh-fixture"


def test_sync_claude_credentials(scenario, tmp_path):
    source = claude_credentials(tmp_path / "sandbox/.credentials.json", 3000, "rotated")
    target = tmp_path / "host/.credentials.json"
    if scenario == "sad":
        claude_credentials(target, 4000, "host-newer")
        assert s.sync_claude_credentials(source, target) is False
        assert s.claude_oauth(target)["refreshToken"] == "host-newer"
        assert s.sync_claude_credentials(tmp_path / "missing.json", target) is False
    else:
        claude_credentials(target, 1000, "stale")
        if scenario == "edge":
            document = json.loads(target.read_text())
            target.write_text(json.dumps({**document, "mcpOAuth": {"keep": True}}))
        assert s.sync_claude_credentials(source, target) is True
        document = json.loads(target.read_text())
        assert document["claudeAiOauth"]["refreshToken"] == "rotated"
        assert stat.S_IMODE(target.stat().st_mode) == 0o600
        assert (document.get("mcpOAuth") == {"keep": True}) == (scenario == "edge")
        assert sorted(p.name for p in target.parent.iterdir()) == [".credentials.json"]


def test_claude_credential_pair(scenario, tmp_path, monkeypatch):
    home = tmp_path / "home"
    if scenario == "sad":
        assert s.claude_credential_pair(s.parse_args(["claude", "--no-auth"]), home) is None
        assert s.claude_credential_pair(s.parse_args(["codex"]), home) is None
    else:
        options = ["claude"] + (["--copy-auth"] if scenario == "edge" else [])
        if scenario == "edge":
            monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "custom"))
        host, sandbox = s.claude_credential_pair(s.parse_args(options), home)
        expected = tmp_path / "custom" if scenario == "edge" else tmp_path / "host/.claude"
        assert host == expected / ".credentials.json"
        assert sandbox == home / ".claude/.credentials.json"


def test_nameservers(scenario):
    if scenario == "sad":
        assert s.nameservers(s.parse_args(["codex"])) == []
        assert s.nameservers(s.parse_args(["codex", "--offline"])) == []
    elif scenario == "happy":
        assert s.nameservers(s.parse_args(["codex", "--dns"])) == ["1.1.1.1", "8.8.8.8"]
        assert s.nameservers(s.parse_args(["codex", "--egress-all-allow"])) == ["1.1.1.1", "8.8.8.8"]
    else:
        args = s.parse_args(["codex", "--nameserver", "9.9.9.9", "--nameserver", "2620:fe::fe", "--nameserver", "9.9.9.9"])
        assert s.nameservers(args) == ["9.9.9.9", "2620:fe::fe"]


def test_resolver_files(scenario):
    options = {"happy": ["--dns"], "sad": [], "edge": ["--log-dir", "/tmp/contract-logs"]}[scenario]
    resolv, nsswitch = s.resolver_files(s.parse_args(["codex", *options]))
    if scenario == "happy":
        assert resolv == "nameserver 1.1.1.1\nnameserver 8.8.8.8\n"
    elif scenario == "edge":
        assert resolv == "nameserver 127.0.0.1\n"
    else:
        assert "nameserver" not in resolv
    assert nsswitch.endswith("hosts: files dns\n" if scenario != "sad" else "hosts: files\n")


def test_workspace_targets(scenario, tmp_path):
    main, lib = tmp_path / "main", tmp_path / "lib"
    if scenario == "sad":
        args = s.parse_args(["codex", "--workspace", str(main)])
        assert s.workspace_targets(args) == [(str(main), "/work")]
    elif scenario == "happy":
        args = s.parse_args(["codex", "--workspace", f"{main},{lib}"])
        assert s.workspace_targets(args) == [(str(main), "/work"), (str(lib), "/workspaces/lib")]
    else:
        other = tmp_path / "other" / "lib"
        args = s.parse_args(["codex", "--workspace", str(main), "--workspace", f"{lib},{other}", "--workspace", str(tmp_path / "x y")])
        assert s.workspace_targets(args) == [(str(main), "/work"), (str(lib), "/workspaces/lib"),
                                             (str(other), "/workspaces/lib-2"), (str(tmp_path / "x y"), "/workspaces/x y")]


def test_workspace_names(scenario, tmp_path):
    """--workspace-name NAME=DIR (what `sandbox-ai workspace add --name` keeps for a session): by resolved path."""
    main, lib = tmp_path / "main", tmp_path / "lib"
    if scenario == "happy":
        a = s.parse_args(["codex", "--workspace", f"{main},{lib}", "--workspace-name", f"docs={tmp_path}/./lib"])
        assert s.workspace_names(a) == {str(lib): "docs"}
        assert s.workspace_targets(a) == [(str(main), "/work"), (str(lib), "/workspaces/docs")]
    elif scenario == "sad":
        for value in ("docs", f"={lib}", f"../x={lib}", "docs="):
            with pytest.raises(ValueError, match="--workspace-name NAME=DIR"):
                s.workspace_names(s.parse_args(["codex", "--workspace-name", value]))
    else:  # the others go around a name (a kept lib-named one keeps "lib"): never two at one place
        other = tmp_path / "other" / "lib"
        a = s.parse_args(["codex", "--workspace", f"{main},{other},{lib}", "--workspace-name", f"lib={lib}"])
        assert s.workspace_targets(a) == [(str(main), "/work"), (str(other), "/workspaces/lib-2"),
                                          (str(lib), "/workspaces/lib")]
        assert s.workspace_names(s.parse_args(["codex"])) == {}


def test_check_private_dir(scenario, tmp_path):
    work = tmp_path / "work"
    args = s.parse_args(["codex", "--workspace", f"{work},{tmp_path / 'lib'}"])
    if scenario == "sad":  # you decide: given, with what the agent can do there
        for inside in (work / "logs", tmp_path / "lib", tmp_path):
            said = []
            assert "VNC socket" in s.check_private_dir(args, inside, "--gui-vnc", warn=said.append)
            assert len(said) == 1 and "read-only" in said[0]
        assert "type into them" in s.check_private_dir(args, work / "t", "--tmux-socket-dir", warn=lambda _t: None)
    elif scenario == "edge":
        with pytest.raises(ValueError, match="control characters"):
            s.check_private_dir(args, tmp_path / "a,b", "--log-dir")
    else:
        assert s.check_private_dir(args, tmp_path / "private", "--log-dir") is None


def test_wayland_socket(scenario, tmp_path, monkeypatch):
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(runtime))
    if scenario == "sad":
        monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
        with pytest.raises(ValueError, match="WAYLAND_DISPLAY"):
            s.wayland_socket()
        monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-9")
        (runtime / "wayland-9").write_text("not a socket")
        with pytest.raises(ValueError, match="not found"):
            s.wayland_socket()
        return
    server = socket.socket(socket.AF_UNIX)
    path = runtime / "wayland-1" if scenario == "happy" else tmp_path / "abs-wayland"
    server.bind(str(path))
    try:
        monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-1" if scenario == "happy" else str(path))
        assert s.wayland_socket() == path
    finally:
        server.close()


def test_gui_config(scenario, tmp_path):
    options = {"happy": ["--gui"], "sad": [], "edge": ["--gui-vnc", str(tmp_path / "vnc"), "--gui-screen", "1280x720x16"]}[scenario]
    config = s.gui_config(s.parse_args(["codex", *options]))
    if scenario == "sad":
        assert config is None
    else:
        assert config == {"display": ":99", "screen": "1920x1080x24" if scenario == "happy" else "1280x720x16",
                          "vnc": scenario == "edge"}


def test_start_gui(scenario, tmp_path, monkeypatch):
    socket_path = tmp_path / "X99"
    monkeypatch.setattr(sr, "x_socket", lambda display: socket_path)
    started = []
    def popen(cmd, **kwargs):
        started.append(cmd)
        if cmd[-1] != "-quiet" and scenario != "sad":
            socket_path.write_text("")
        return Mock(poll=Mock(return_value=1 if scenario == "sad" else None))
    monkeypatch.setattr(s.subprocess, "Popen", popen)
    stopped = []
    monkeypatch.setattr(sr, "stop_process", stopped.append)
    monkeypatch.setattr(s.time, "sleep", lambda _: None)
    waited = []
    monkeypatch.setattr(rt, "wait_for_unix_listener", lambda path, process, errors, name: waited.append((str(path), name)))
    monkeypatch.setattr(rt, "inet_listeners", lambda pid: [])
    config = {"display": ":99", "screen": "1920x1080x24", "vnc": scenario == "edge"}
    if scenario == "sad":
        with pytest.raises(RuntimeError, match="Xvfb exited"):
            s.start_gui(config)
        assert len(stopped) == 1
        return
    processes = s.start_gui(config)
    assert len(processes) == (2 if scenario == "edge" else 1)
    drop = ["setpriv", "--bounding-set=-all", "--inh-caps=-all", "--ambient-caps=-all", "--no-new-privs", "--"]
    assert started[0] == drop + ["Xvfb", ":99", "-screen", "0", "1920x1080x24", "-nolisten", "tcp"]
    if scenario == "edge":
        assert started[1] == drop + ["x11vnc", "-display", ":99", "-unixsock", "/sandbox/vnc/vnc.sock",
                                     "-rfbport", "0", "-rfbportv6", "-1", "-noipv6", "-forever", "-shared", "-nopw",
                                     "-quiet", "-nosel"]
        assert waited == [("/sandbox/vnc/vnc.sock", "x11vnc")]  # started only once it listens


def test_inet_listeners(scenario, tmp_path):
    proc = tmp_path / "proc"
    (proc / "net").mkdir(parents=True)
    head = "  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode\n"

    def row(local, state, inode):
        return f"   0: {local} 00000000:0000 {state} 00000000:00000000 00:00000000 00000000     0        0 {inode} 1\n"
    (proc / "net" / "tcp").write_text(head + row("0100007F:170C", "0A", 11) + row("0100007F:9C40", "01", 12))
    (proc / "net" / "tcp6").write_text(head + row("00000000000000000000000000000000:170C", "0A", 13))
    (proc / "net" / "udp").write_text(head + row("00000000:0035", "07", 14))
    if scenario == "sad":
        assert rt.inet_listeners(7, proc)[0].startswith("unknown")  # no such process: not trusted
        return
    (proc / "7" / "fd").mkdir(parents=True)
    inodes = [11, 12, 13, 14] if scenario == "happy" else [12, 99]
    for number, inode in enumerate(inodes):
        (proc / "7" / "fd" / str(number)).symlink_to(f"socket:[{inode}]")
    (proc / "7" / "fd" / "9").symlink_to("/dev/null")
    expected = ["tcp 127.0.0.1:5900", "tcp6 [::]:5900", "udp 0.0.0.0:53"] if scenario == "happy" else []
    assert rt.inet_listeners(7, proc) == expected  # (an established connection is no listener)


def test_x_socket(scenario):
    display = {"happy": ":99", "sad": ":0", "edge": ":1234"}[scenario]
    assert s.x_socket(display) == Path("/tmp/.X11-unix/X" + display[1:])


def test_auth_plan(scenario, tmp_path, monkeypatch):
    monkeypatch.setattr(s, "auth_sources", lambda name: [(tmp_path / "primary.json", s.AUTH_TARGETS[name]),
                                                         (tmp_path / "meta.json", ".claude.json")])
    if scenario == "sad":
        monkeypatch.setattr(s, "auth_sources", Mock(side_effect=AssertionError("no discovery")))
        assert s.auth_plan(s.parse_args(["claude"])).startswith("automatic")
        assert s.auth_plan(s.parse_args(["claude", "--no-auth"])) == []
    elif scenario == "happy":
        assert s.auth_plan(s.parse_args(["claude", "--copy-auth"])) == [
            {"source": str(tmp_path / "primary.json"), "target": "/root/.claude/.credentials.json"}]
        (tmp_path / "meta.json").write_text("{}")
        assert len(s.auth_plan(s.parse_args(["claude", "--copy-auth"]))) == 2
    else:
        plan = s.auth_plan(s.parse_args(["opencode", "--copy", f"{tmp_path}/x.json:./.local/share/opencode/auth.json",
                                         "--copy", f"{tmp_path}/y:.config/other"]))
        assert plan == [{"source": f"{tmp_path}/x.json", "target": "/root/.local/share/opencode/auth.json"}]
        assert s.auth_plan(s.parse_args(["opencode", "--import-codex-auth", f"{tmp_path}/c.json"])) == [
            {"source": f"{tmp_path}/c.json", "target": "/root/.local/share/opencode/auth.json"}]


def test_tmux_command(scenario):
    import shlex
    command = {"happy": ["claude"], "sad": ["codex", "exec", "a b; rm -rf / $(x) && echo x"], "edge": ["opencode", "run", "it's"]}[scenario]
    cmd = s.tmux_command(command)
    options = list(s.RUNTIME.TMUX_OPTIONS)  # the server's options first (tests/test_terminal_frames.py)
    assert cmd[:2] == ["tmux", "-u"] and cmd[2:2 + len(options)] == options
    cmd = cmd[:2] + cmd[2 + len(options):]
    assert cmd[:8] == ["tmux", "-u", "new-session", "-s", "sandbox", "-n", "agent", "-c"]
    inner = shlex.split(cmd[9])
    assert inner[:2] == ["bash", "-c"] and "Enter closes this window" in inner[2]
    assert shlex.split(inner[2].removeprefix("trap : INT; agent_begun=$(date +%s); ").split("; agent_status=$?")[0]) == command
    assert cmd[10:] == [";", "new-window", "-d", "-n", "shell", "-c", "/work", "bash"]
    # Detached sessions: the guard keeps running while the tmux session exists, and no longer (its relay ends too:
    # tests/test_live_regressions.py runs it with a real tmux).
    detached = s.tmux_command(command, detached=True)
    assert detached[:2] == ["sh", "-c"]
    lines = detached[2].splitlines()
    tmux_part = lines[0].removesuffix(" || exit $?")
    words = shlex.split(tmux_part)
    assert words[2:2 + len(options)] == options
    words = words[:2] + words[2 + len(options):]
    assert words[:4] == ["tmux", "-u", "new-session", "-d"]
    # The agent's window records its exit status for the account of the end, then keeps a quick end's words.
    inner = shlex.split(words[10])
    assert inner[:2] == ["bash", "-c"] and inner[2].startswith("trap : INT; agent_begun=$(date +%s); ")
    assert '--internal-agent-exit "$agent_status" "$agent_ended" /sandbox/tmux/agent-exit' in inner[2] and "Enter closes this window" in inner[2]
    agent = inner[2].removeprefix("trap : INT; agent_begun=$(date +%s); ").split("; agent_status=$?")[0]
    assert shlex.split(agent) == command
    assert "while tmux has-session -t sandbox 2>/dev/null; do if [ -n \"$hooked\" ]; then timeout 30 tmux wait-for sbx-ended 2>/dev/null || sleep 1; else sleep 1; fi; done" in lines
    assert any(line.startswith("tmux set-hook -g session-closed") and "wait-for -S sbx-ended" in line for line in lines)
    assert 'kill "$relay" 2>/dev/null' in lines
    # The relay that terminals attach through starts inside the same confinement.
    assert any("--internal-attach-relay /sandbox/tmux/attach.sock &" == line[-len("--internal-attach-relay "
                                                                                   "/sandbox/tmux/attach.sock &"):]
               for line in lines)


def test_claude_token_status(scenario, tmp_path):
    path = tmp_path / "credentials.json"
    expires = {"happy": time.time() + 3600, "sad": 0, "edge": time.time() - 60}[scenario] * 1000
    claude_credentials(path, expires)
    status = s.claude_token_status(path)
    assert "access-fixture" not in status and "refresh-fixture" not in status
    assert status.startswith({"happy": "Claude access token valid", "sad": "Claude access token expired",
                              "edge": "Claude access token expired"}[scenario])


def test_load_sessions_module(scenario, monkeypatch, tmp_path):
    if scenario == "sad":
        monkeypatch.setattr(s, "HERE", tmp_path)
        with pytest.raises(FileNotFoundError):
            s.load_sessions_module()
    else:
        module = s.load_sessions_module()
        assert callable(module.start) and callable(module.cli)
        assert module.launcher().parse_args is s.parse_args  # this launcher, not a second copy of it
        if scenario == "edge":
            assert s.load_sessions_module() is not module


def test_tcp_targets(scenario):
    values = {"happy": ["10.0.0.5:11434"], "sad": ["10.0.0.5:99999"], "edge": ["[fe80::1]:1", "10.0.0.5:65535"]}[scenario]
    args = s.parse_args(["opencode", *[x for v in values for x in ("--allow-tcp", v)]])
    if scenario == "sad":
        with pytest.raises(ValueError, match="range"):
            s.tcp_targets(args)
    else:
        expected = {"happy": [("10.0.0.5", 11434)], "edge": [("fe80::1", 1), ("10.0.0.5", 65535)]}[scenario]
        assert s.tcp_targets(args) == expected


def test_host_ports(scenario):
    values = {"happy": ["3000"], "sad": ["0"], "edge": ["8080", "3000", "8080", "65535"]}[scenario]
    args = s.parse_args(["claude", *[x for v in values for x in ("--allow-host-port", v)]])
    if scenario == "sad":
        for bad in ["0", "65536", "-1", "3000,22", "3000:22", " 22", "２２", "1e3"]:
            args.allow_host_port = [bad]
            with pytest.raises(ValueError, match="allow-host-port"):
                s.host_ports(args)
    else:
        assert s.host_ports(args) == {"happy": [3000], "edge": [3000, 8080, 65535]}[scenario]


def test_pod_network(scenario):
    options = {"happy": ["--allow-host-port", "3000"], "sad": ["--offline"],
               "edge": ["--allow-host-port", "8080", "--allow-host-port", "3000"]}[scenario]
    network = s.pod_network(s.parse_args(["claude", *options]))
    if scenario == "sad":
        assert network == "none"
        assert s.pod_network(s.parse_args(["claude", "--network", "research"])) == "research"
        # No host ports: the default stays fully closed towards the host.
        assert s.pod_network(s.parse_args(["claude"])) == s.POD_NETWORK
        return
    expected = {"happy": "-T,3000", "edge": "-T,3000,-T,8080"}[scenario]
    assert network == f"pasta:--no-map-gw,-t,none,-u,none,{expected},-U,none"
    # Only namespace-to-host TCP forwards change; inbound and UDP stay off.
    assert "-t,none" in network and "-u,none" in network and "-U,none" in network and "-T,none" not in network


TOKEN = "github_pat_" + "A1b2" * 10


def test_github_token(scenario, monkeypatch):
    """A token for https://github.com opens the GitHub preset and becomes GH_TOKEN; the former
    --github-token-env/-file aliases are gone."""
    monkeypatch.setenv("CONTRACT_GH", TOKEN)
    if scenario == "happy":
        args = s.parse_args(["claude", "--git-token-env", "https://github.com=CONTRACT_GH"])
        assert "github" in args.presets
        assert args.allow_host == []  # the preset covers github.com, api.github.com and the download hosts
        env = s.git_environment(args)
        assert env["GH_TOKEN"] == TOKEN == env["SANDBOX_GIT_TOKEN_0"]
    elif scenario == "sad":
        for removed in (["--github-token-env", "CONTRACT_GH"], ["--github-token-file", "/x"]):
            with pytest.raises(SystemExit):
                s.parse_args(["claude", *removed])
        assert "--github-token" not in s.build_parser().format_help()
    else:
        # The same URL with and without a trailing slash counts once.
        args = s.parse_args(["claude", "--git-token-env", "https://github.com=CONTRACT_GH",
                             "--git-token-env", "https://github.com/=CONTRACT_GH"])
        assert len(s.git_tokens(args)) == 1


def test_network_profiles(scenario):
    if scenario == "happy":
        args = s.parse_args(["claude", "--profile", "development"])
        assert args.presets == ["pypi", "github"] and args.frontier
        assert "pypi.org" in s.allowed_hosts(args) and "api.openai.com" in s.allowed_hosts(args)
    elif scenario == "sad":
        # offline cannot be combined with destinations
        with pytest.raises(ValueError, match="offline"):
            s.validate(s.parse_args(["claude", "--no-auth", "--profile", "offline", "--profile", "development"]))
        # Git tokens need their server: a clear message instead of a generic conflict.
        with pytest.raises(ValueError, match="Git tokens need network"):
            s.validate(s.parse_args(["claude", "--no-auth", "--profile", "offline",
                                     "--git-token-env", "https://github.com=PATH"]))
    else:
        args = s.parse_args(["claude", "--profile", "egress-all", "--allow-pypi", "--profile", "development"])
        assert args.egress_all_allow and args.presets == ["pypi", "github"] and s.nameservers(args)


GIT_TOKEN = "0123456789abcdef" * 2 + "01234567"


def test_git_token_credential(scenario):
    if scenario == "happy":
        assert s.git_token_credential("http://alice@localhost:3080=GITEA") == {
            "url": "http://localhost:3080", "user": "alice", "host": "localhost", "port": 3080,
            "loopback": True, "env": "GITEA"}
        assert s.git_token_credential("https://Git.Example.org:443/=T")["url"] == "https://git.example.org"
    elif scenario == "sad":
        # Plain http leaves the host only on loopback; paths, quotes in the user and bad names are refused.
        for bad in ["http://git.example.org=T", "http://localhost:3080/owner=T", "http://localhost:3080",
                    "http://a'b@localhost:3080=T", "ssh://localhost:22=T", "http://localhost:70000=T",
                    "https://a..example.org=T", "http://localhost:3080=T=x"]:
            with pytest.raises(ValueError):
                s.git_token_credential(bad)
    else:
        credential = s.git_token_credential("https://[::1]:8443=T")
        assert credential["loopback"] and credential["port"] == 8443 and credential["user"] == "x-access-token"


def test_token_proxy_target(scenario):
    """The rule of --token-proxy for one --git-token-* login, which the app's Board asks too (dev-full preset agent
    2026-11-19: the Board refused http://localhost:3000, the local Gitea, which the launcher takes)."""
    if scenario == "happy":
        assert s.token_proxy_target("https://git.example.org=T", "env")["url"] == "https://git.example.org"
        for local in ("http://localhost:3000=GITEA", "http://127.0.0.1:3080=T", "http://[::1]:3000=T"):
            assert s.token_proxy_target(local, "secret")["loopback"], local
    elif scenario == "sad":
        for bad in ("http://git.example.org=T", "http://192.168.1.5:3000=T", "http://localhost.example.org=T"):
            with pytest.raises(ValueError, match="plain http|https"):
                s.token_proxy_target(bad, "env")
        with pytest.raises(ValueError, match="URL=SECRET"):
            s.token_proxy_target("http://localhost:3000", "secret")
    else:
        assert s.token_proxy_target("http://alice@LOCALHOST:3000/=T", "file")["url"] == "http://localhost:3000"


def test_git_token_value(scenario, monkeypatch, tmp_path):
    """The token of one --git-token-* login: from the host variable, the file or the secret store, checked."""
    if scenario == "happy":
        monkeypatch.setenv("CONTRACT_GIT", GIT_TOKEN)
        credential = s.git_token_credential("https://git.example.org=CONTRACT_GIT", "env")
        assert s.git_token_value(credential, "env") == GIT_TOKEN
        store = Mock()
        store.get.return_value = GIT_TOKEN
        monkeypatch.setattr(s, "load_secret_store_module", lambda: store)
        assert s.git_token_value(s.git_token_credential("https://git.example.org=GIT_PUSH", "secret"), "secret") == GIT_TOKEN
    elif scenario == "sad":
        monkeypatch.delenv("CONTRACT_UNSET", raising=False)
        with pytest.raises(ValueError, match="Host variable is not set: CONTRACT_UNSET"):
            s.git_token_value(s.git_token_credential("https://git.example.org=CONTRACT_UNSET", "env"), "env")
        monkeypatch.setenv("CONTRACT_BAD", "two words")
        with pytest.raises(ValueError, match="does not look like an access token"):
            s.git_token_value(s.git_token_credential("https://git.example.org=CONTRACT_BAD", "env"), "env")
        store = Mock()
        store.get.return_value = None
        monkeypatch.setattr(s, "load_secret_store_module", lambda: store)
        with pytest.raises(ValueError, match="sandbox-ai secrets set GIT_PUSH"):
            s.git_token_value(s.git_token_credential("https://git.example.org=GIT_PUSH", "secret"), "secret")
    else:
        token = tmp_path / "token"
        token.write_text(GIT_TOKEN + "\n")
        token.chmod(0o600)
        assert s.git_token_value(s.git_token_credential(f"https://git.example.org={token}", "file"), "file") == GIT_TOKEN


def test_git_tokens(scenario, monkeypatch):
    monkeypatch.setenv("CONTRACT_GIT", GIT_TOKEN)
    if scenario == "happy":
        args = s.parse_args(["claude", "--git-token-env", "http://localhost:3080=CONTRACT_GIT",
                             "--git-token-env", "https://git.example.org=CONTRACT_GIT"])
        # Loopback is reached through pasta's host forward, a remote host through its pinned name.
        assert args.allow_host_port == ["3080"] and args.allow_host == ["git.example.org"]
        assert [(c["url"], token) for c, token in s.git_tokens(args)] == [
            ("http://localhost:3080", GIT_TOKEN), ("https://git.example.org", GIT_TOKEN)]
        # The same entry from the command line and the project file counts once.
        twice = s.parse_args(["claude", "--git-token-env", "http://localhost:3080=CONTRACT_GIT",
                              "--git-token-env", "http://localhost:3080/=CONTRACT_GIT"])
        assert len(s.git_tokens(twice)) == 1
    elif scenario == "sad":
        monkeypatch.delenv("UNSET_CONTRACT_VARIABLE", raising=False)
        for options in [["http://localhost:3080=UNSET_CONTRACT_VARIABLE"],
                        ["http://localhost:3080=CONTRACT_GIT", "http://localhost:3080/=OTHER_GIT"]]:
            with pytest.raises(ValueError):
                s.git_tokens(s.parse_args(["claude", *(f"--git-token-env={o}" for o in options)]))
        with pytest.raises(ValueError, match="loopback"):
            s.git_tokens(s.parse_args(["claude", "--backend", "bwrap", "--git-token-env",
                                       "http://localhost:3080=CONTRACT_GIT"]))
    else:
        # Tokens that could add credential protocol fields are refused, and never echoed.
        for bad in [GIT_TOKEN + "\npassword=evil", GIT_TOKEN + " x", "short", "x" * 600]:
            monkeypatch.setenv("CONTRACT_GIT", bad)
            with pytest.raises(ValueError) as error:
                s.git_tokens(s.parse_args(["claude", "--git-token-env", "http://localhost:3080=CONTRACT_GIT"]))
            assert bad not in str(error.value)


def test_token_problem(scenario):
    token = "ghp_" + "a" * 36
    if scenario == "happy":
        assert s.token_problem(token) is None
    elif scenario == "sad":
        assert "USER:TOKEN" in s.token_problem(f"me:{token}") and token not in s.token_problem(f"me:{token}")
    else:
        assert "more than one line" in s.token_problem(token + "\nx") and "7 characters" in s.token_problem("a" * 7)


def test_git_token_values(scenario):
    options = {"happy": ["--git-token-env", "http://localhost:3080=A", "--git-token-file", "https://h.example=/t"],
               "sad": [], "edge": ["--git-token-file", "http://localhost:3080=/x=y"]}[scenario]
    expected = {"happy": [("env", "http://localhost:3080=A"), ("file", "https://h.example=/t")], "sad": [],
                "edge": [("file", "http://localhost:3080=/x=y")]}[scenario]
    assert s.git_token_values(s.parse_args(["claude", *options])) == expected


def test_read_token_file(scenario, tmp_path):
    path = tmp_path / "token"
    if scenario == "happy":
        path.write_text(GIT_TOKEN + "\n")
        path.chmod(0o600)
        assert s.read_token_file(path, s.GIT_TOKEN, "--git-token-file") == GIT_TOKEN
    elif scenario == "sad":
        # Readable by others, a symlink, a directory, or not a token: refused without showing the content.
        path.write_text(GIT_TOKEN)
        path.chmod(0o644)
        with pytest.raises(ValueError, match="chmod 600"):
            s.read_token_file(path, s.GIT_TOKEN, "--git-token-file")
        (tmp_path / "link").symlink_to(path)
        with pytest.raises(ValueError, match="symlink"):
            s.read_token_file(tmp_path / "link", s.GIT_TOKEN, "--git-token-file")
        with pytest.raises(ValueError, match="not a regular file"):
            s.read_token_file(tmp_path, s.GIT_TOKEN, "--git-token-file")
        secret = tmp_path / "secret"
        # Assembled at run time, so that secret scanners do not take the fixture for a real key.
        secret.write_text("-----BEGIN " + "PRIVATE KEY-----\nabc\n")
        secret.chmod(0o600)
        with pytest.raises(ValueError) as error:
            s.read_token_file(secret, s.GIT_TOKEN, "--git-token-file")
        assert "PRIVATE" not in str(error.value)
    else:
        with pytest.raises(ValueError, match="cannot read"):
            s.read_token_file(tmp_path / "missing", s.GIT_TOKEN, "--git-token-file")
        path.write_bytes(b"x" * 5000)
        path.chmod(0o600)
        with pytest.raises(ValueError, match="does not hold a token"):
            s.read_token_file(path, s.GIT_TOKEN, "--git-token-file")


def test_token_files_in_launcher(scenario, tmp_path, monkeypatch):
    token = tmp_path / "private" / "t"
    token.parent.mkdir()
    token.write_text(GIT_TOKEN + "\n")
    token.chmod(0o600)
    work = tmp_path / "work"
    if scenario == "happy":
        gh = tmp_path / "private" / "gh"
        gh.write_text(TOKEN)
        gh.chmod(0o600)
        args = s.parse_args(["claude", "--workspace", str(work), "--git-token-file", f"http://localhost:3080={token}",
                             "--git-token-file", f"https://github.com={gh}"])
        s.validate(args)
        assert args.allow_host_port == ["3080"] and "github" in args.presets
        env = s.git_environment(args)
        assert env["SANDBOX_GIT_TOKEN_0"] == GIT_TOKEN and env["GH_TOKEN"] == TOKEN
    elif scenario == "sad":
        # A token file inside the workspace could be swapped by the agent for any host file.
        inside = work / "t"
        work.mkdir()
        inside.write_text(GIT_TOKEN)
        inside.chmod(0o600)
        said = collect_warnings(monkeypatch)  # you decide: given, and what the agent can do is said
        s.validate(s.parse_args(["claude", "--workspace", str(work),
                                 "--git-token-file", f"http://localhost:3080={inside}"]))
        assert any("--git-token-file" in text and "agent can change" in text for text in said), said
        monkeypatch.setenv("CONTRACT_GH", TOKEN)
        with pytest.raises(ValueError, match="given twice"):
            s.validate(s.parse_args(["claude", "--workspace", str(work),
                                     "--git-token-env", "https://github.com=CONTRACT_GH",
                                     "--git-token-file", f"https://github.com={token}"]))
    else:
        # The same URL from the command line and the project file, once as a file and once as a variable: refused.
        monkeypatch.setenv("CONTRACT_GIT", GIT_TOKEN)
        with pytest.raises(ValueError, match="given twice"):
            s.git_tokens(s.parse_args(["claude", "--git-token-file", f"http://localhost:3080={token}",
                                       "--git-token-env", "http://localhost:3080=CONTRACT_GIT"]))


def test_git_credential_helper(scenario):
    # Users from --git-credentials may hold any printable character: they reach the helper as a variable.
    user = {"happy": "alice", "sad": "x-access-token", "edge": "first.last@example.org'; echo pwned"}[scenario]
    helper = s.git_credential_helper("SANDBOX_GIT_USER_0", "SANDBOX_GIT_TOKEN_0")
    assert helper.startswith("!f() {") and '"$SANDBOX_GIT_USER_0"' in helper and '"$SANDBOX_GIT_TOKEN_0"' in helper
    if not shutil.which("sh"):
        pytest.skip("sh not installed")
    run = subprocess.run(["sh", "-c", helper[1:] + ' "$@"', "helper", "get" if scenario != "sad" else "store"],
                         env={"SANDBOX_GIT_TOKEN_0": GIT_TOKEN, "SANDBOX_GIT_USER_0": user},
                         capture_output=True, text=True)
    expected = "" if scenario == "sad" else f"username={user}\npassword={GIT_TOKEN}\n"
    assert run.stdout == expected


def test_read_private_file(scenario, tmp_path):
    path = tmp_path / "private"
    path.write_bytes(b"line one\nline two\n")
    path.chmod(0o600)
    if scenario == "happy":
        assert s.read_private_file(path, "--git-credentials", 100) == b"line one\nline two\n"
    elif scenario == "sad":
        path.chmod(0o640)
        with pytest.raises(ValueError, match="chmod 600") as error:
            s.read_private_file(path, "--git-credentials", 100)
        assert "line" not in str(error.value)
        (tmp_path / "link").symlink_to(path)
        with pytest.raises(ValueError, match="symlink"):
            s.read_private_file(tmp_path / "link", "--git-credentials", 100)
    else:
        # A longer file shows as LIMIT + 1 bytes, never more.
        assert s.read_private_file(path, "--git-credentials", 4) == b"line "


def test_git_server(scenario):
    if scenario == "happy":
        assert s.git_server("http://localhost:3080", "--x") == {
            "url": "http://localhost:3080", "user": None, "host": "localhost", "port": 3080, "loopback": True}
        assert s.git_server("https://alice@Git.Example.org:443/", "--x")["url"] == "https://git.example.org"
    elif scenario == "sad":
        for bad in ["http://git.example.org", "https://git.example.org/owner", "ftp://localhost", "https://a_b.org"]:
            with pytest.raises(ValueError, match="--x"):
                s.git_server(bad, "--x")
        # A password in the URL is refused, and the message does not repeat it.
        secret_url = "https://alice" + ":" + "hunter2" + "@" + "github.com"  # put together: no such URL in the source
        with pytest.raises(ValueError, match="no password in the URL") as refused:
            s.git_server(secret_url, "--x")
        assert "hunter2" not in str(refused.value) and "alice:" + "***" in str(refused.value)
    else:
        server = s.git_server("https://[::1]:8443", "--x")
        assert server["loopback"] and server["port"] == 8443 and server["url"] == "https://[::1]:8443"


def test_loopback_reachable(scenario):
    options = {"happy": [["--podman-url", "unix:///run/podman.sock"], []],
               "sad": [["--backend", "bwrap"], ["--network", "research"], ["--offline"]],
               "edge": [["--profile", "offline"]]}[scenario]
    expected = scenario == "happy"
    assert [s.loopback_reachable(s.parse_args(["claude", *o])) for o in options] == [expected] * len(options)


GIT_LOGIN = "p@ss w'rd\"$(id);\\%"  # every character the credential store percent-encodes and a shell would expand


def credential_line(user, password, server):
    quote = __import__("urllib.parse").parse.quote
    return f"{server.split('://')[0]}://{quote(user, safe='')}:{quote(password, safe='')}@{server.split('://')[1]}"


def test_git_credentials_line(scenario):
    if scenario == "happy":
        server, user, password = s.git_credentials_line(credential_line("alice", GIT_LOGIN, "http://localhost:3080"))
        assert (server["url"], user, password) == ("http://localhost:3080", "alice", GIT_LOGIN)
        # A path, as git stores it with credential.useHttpPath, does not narrow the server.
        server, user, _ = s.git_credentials_line("https://me%40example.org:tok@GitHub.com/owner/repo.git")
        assert server["url"] == "https://github.com" and user == "me@example.org"
    elif scenario == "sad":
        cases = {"no-url": "not a login", "ssh://u:secret@host": "not a login",
                 "https://u@host": "not a login", "https://:secret@host": "empty",
                 "https://u:se%0Acret@host": "control characters", "https://u:%FFsecret@host": "UTF-8",
                 "http://u:secret@git.example.org": "unencrypted"}
        for line, reason in cases.items():
            with pytest.raises(ValueError, match=reason) as error:
                s.git_credentials_line(line)
            assert "secret" not in str(error.value)
    else:
        server, user, password = s.git_credentials_line("http://u:%3A%40%2F@[::1]:3000")
        assert server["loopback"] and server["url"] == "http://[::1]:3000" and password == ":@/"
        with pytest.raises(ValueError, match="too long"):
            s.git_credentials_line("https://u:" + "x" * 5000 + "@host")


def credentials_file(directory, *lines, newline="\n"):
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "git-credentials"
    path.write_text(newline.join(lines) + newline)
    path.chmod(0o600)
    return path


def test_git_credentials_file(scenario, tmp_path, monkeypatch, capsys):
    work = tmp_path / "work"
    if scenario == "happy":
        path = credentials_file(tmp_path / "private",
                                credential_line("x-access-token", TOKEN, "https://github.com"),
                                credential_line("alice", GIT_TOKEN, "http://localhost:3080"),
                                credential_line("me@example.org", GIT_LOGIN, "https://git.example.org"))
        args = s.parse_args(["claude", "--workspace", str(work), "--git-credentials", str(path)])
        s.validate(args)
        # Each server is reached as with --git-token-*: loopback forward, GitHub preset, pinned name.
        assert args.allow_host_port == ["3080"] and "github" in args.presets and args.allow_host == ["git.example.org"]
        entries, notes = s.git_credentials_file(args)
        assert notes == [] and [(c["url"], c["user"], c["line"], password) for c, password in entries] == [
            ("https://github.com", "x-access-token", 1, TOKEN), ("http://localhost:3080", "alice", 2, GIT_TOKEN),
            ("https://git.example.org", "me@example.org", 3, GIT_LOGIN)]
        assert s.git_tokens(args) == entries
        env = s.git_environment(args)
        assert env["GH_TOKEN"] == TOKEN and env["SANDBOX_GIT_USER_2"] == "me@example.org"
        # Logins reach only their own variables, never the git configuration.
        config = {k: v for k, v in env.items() if k.startswith("GIT_CONFIG_")}
        assert not any(secret in json.dumps(config) for secret in (TOKEN, GIT_TOKEN, GIT_LOGIN, "me@example.org"))
    elif scenario == "sad":
        # Nothing usable: refused, with the line numbers and reasons but no secret.
        path = credentials_file(tmp_path / "private", "https://u:secret1@host.example:99999",
                                "http://u:secret2@git.example.org", "garbage-secret3")
        with pytest.raises(ValueError, match="no login the sandbox can use") as error:
            s.validate(s.parse_args(["claude", "--workspace", str(work), "--git-credentials", str(path)]))
        assert "line 1" in str(error.value) and "line 3" in str(error.value) and "unencrypted" in str(error.value)
        assert "secret" not in str(error.value)
        # A loopback server needs the Podman default network.
        local = credentials_file(tmp_path / "local", credential_line("u", GIT_TOKEN, "http://localhost:3080"))
        with pytest.raises(ValueError, match="loopback"):
            s.validate(s.parse_args(["claude", "--workspace", str(work), "--backend", "bwrap",
                                     "--git-credentials", str(local)]))
        with pytest.raises(ValueError, match="Git tokens need network"):
            s.validate(s.parse_args(["claude", "--workspace", str(work), "--offline", "--git-credentials", str(local)]))
        # Inside a workspace the agent could swap the file; readable by others it is not private.
        inside = credentials_file(work, credential_line("u", GIT_TOKEN, "https://github.com"))
        said = collect_warnings(monkeypatch)  # you decide: given, and what the agent can do is said
        s.validate(s.parse_args(["claude", "--workspace", str(work), "--git-credentials", str(inside)]))
        assert any("--git-credentials" in text and "agent can change" in text for text in said), said
        local.chmod(0o644)
        with pytest.raises(ValueError, match="chmod 600"):
            s.validate(s.parse_args(["claude", "--workspace", str(work), "--git-credentials", str(local)]))
        # The MCP server sandboxes never get Git logins.
        assert "--git-credentials" in load_module("sandbox_mcp_contracts", "sandbox/mcp.py").forbidden()
    else:
        # CRLF, blank and malformed lines; the first line per server wins; a token option wins over the file;
        # notes name lines only, and the launcher prints them.
        monkeypatch.setenv("CONTRACT_GH", TOKEN)
        path = credentials_file(tmp_path / "private", "", "broken-secret",
                                credential_line("first", GIT_TOKEN, "http://localhost:3080"),
                                credential_line("second", "secret-second", "http://localhost:3080/other/repo"),
                                credential_line("x", "secret-gh", "https://github.com"), newline="\r\n")
        args = s.parse_args(["claude", "--workspace", str(work), "--git-credentials", str(path),
                             "--git-token-env", "https://github.com=CONTRACT_GH"])
        entries, notes = s.git_credentials_file(args)
        assert [(c["user"], password) for c, password in entries] == [("first", GIT_TOKEN)]
        assert [note.split(" skipped: ")[0].rsplit(" ", 1)[1] for note in notes] == ["2", "4", "5"]
        assert "earlier line" in notes[1] and "--git-token-*" in notes[2]
        assert not any("secret" in note or "second" in note for note in notes)
        assert [(c["url"], token) for c, token in s.git_tokens(args)] == [
            ("https://github.com", TOKEN), ("http://localhost:3080", GIT_TOKEN)]
        monkeypatch.setattr(s, "load_project_config", lambda a: (None, None))
        monkeypatch.setattr(s, "check_login", lambda a: None)
        assert s.launch(["claude", "--workspace", str(work), "--no-auth", "--dry-run", "--git-credentials", str(path),
                         "--git-token-env", "https://github.com=CONTRACT_GH"]) in (0, None)
        out, err = capsys.readouterr()
        plan = json.loads(out)
        assert plan["git_credentials"] == [
            {"url": "https://github.com", "user": "x-access-token", "env": "CONTRACT_GH"},
            {"url": "http://localhost:3080", "user": "first", "credentials": str(path), "line": 3}]
        assert plan["host_ports"] == [3080] and f"{path} line 4 skipped" in err
        assert not any(secret in out + err for secret in (TOKEN, GIT_TOKEN, "secret-second", "secret-gh", "broken-secret"))


def test_git_credentials_real_git(tmp_path):
    """Real git against a Git server on loopback that demands the login (HTTP Basic, git-http-backend):
    with only the launcher's GIT_CONFIG_* variables and a planted helper in HOME, clone and push work
    with the right login and fail with a wrong one."""
    import base64 as b64
    import http.server
    import threading
    git = shutil.which("git")
    if not git:
        pytest.skip("git not installed")
    backend = Path(subprocess.run([git, "--exec-path"], capture_output=True, text=True).stdout.strip()) / "git-http-backend"
    if not backend.exists():
        pytest.skip("git-http-backend not installed")
    root = tmp_path / "srv"
    subprocess.run([git, "init", "--bare", "-q", "-b", "main", str(root / "repo.git")], check=True)
    expected = "Basic " + b64.b64encode(f"me@example.org:{GIT_LOGIN}".encode()).decode()
    seen = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def handle_backend(self):
            seen.append(self.headers.get("Authorization"))
            if self.headers.get("Authorization") != expected:
                self.send_response(401)
                self.send_header("WWW-Authenticate", 'Basic realm="git"')
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            path, _, query = self.path.partition("?")
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            env = {"GIT_PROJECT_ROOT": str(root), "GIT_HTTP_EXPORT_ALL": "1", "PATH_INFO": path,
                   "QUERY_STRING": query, "REQUEST_METHOD": self.command, "REMOTE_USER": "me",
                   "CONTENT_TYPE": self.headers.get("Content-Type", ""), "CONTENT_LENGTH": str(len(body)),
                   "PATH": os.environ["PATH"]}
            if self.headers.get("Content-Encoding"):
                env["HTTP_CONTENT_ENCODING"] = self.headers["Content-Encoding"]
            out = subprocess.run([str(backend)], input=body, env=env, capture_output=True).stdout
            head, _, payload = out.partition(b"\r\n\r\n")
            status = 200
            headers = []
            for line in head.decode().split("\r\n"):
                name, _, value = line.partition(": ")
                if name.lower() == "status":
                    status = int(value.split()[0])
                elif name:
                    headers.append((name, value))
            self.send_response(status)
            for name, value in headers:
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        do_GET = do_POST = handle_backend

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_address[1]
    try:
        def attempt(password, name):
            path = credentials_file(tmp_path / name, credential_line("me@example.org", password,
                                                                     f"http://localhost:{port}"))
            args = s.parse_args(["claude", "--workspace", str(tmp_path / "work"), "--git-credentials", str(path)])
            s.validate(args)
            assert args.allow_host_port == [str(port)]
            home = tmp_path / f"home-{name}"
            home.mkdir()
            # A helper the agent planted in the sandbox HOME is dropped for this server.
            (home / ".gitconfig").write_text("[credential]\n\thelper = !echo username=evil; echo password=planted #\n")
            env = {"HOME": str(home), "PATH": os.environ["PATH"], "GIT_TERMINAL_PROMPT": "0",
                   "GIT_AUTHOR_NAME": "A", "GIT_AUTHOR_EMAIL": "a@example.org", "GIT_COMMITTER_NAME": "A",
                   "GIT_COMMITTER_EMAIL": "a@example.org", **s.git_environment(args)}
            clone = home / "clone"
            url = f"http://localhost:{port}/repo.git"
            result = subprocess.run([git, "clone", "-q", url, str(clone)], env=env, capture_output=True, text=True)
            if result.returncode:
                return result
            (clone / "file.txt").write_text(name)
            subprocess.run([git, "-C", str(clone), "add", "file.txt"], env=env, check=True)
            subprocess.run([git, "-C", str(clone), "commit", "-qm", name], env=env, check=True)
            return subprocess.run([git, "-C", str(clone), "push", "-q", "origin", "HEAD:main"],
                                  env=env, capture_output=True, text=True)

        good = attempt(GIT_LOGIN, "good")
        assert good.returncode == 0, good.stderr
        log = subprocess.run([git, "--git-dir", str(root / "repo.git"), "log", "--format=%s", "main"],
                             capture_output=True, text=True).stdout
        assert log.split() == ["good"]
        assert expected in seen and not any("planted" in b64.b64decode(h.split()[1]).decode()
                                            for h in seen if h)
        bad = attempt("wrong", "bad")
        assert bad.returncode != 0 and "Authentication failed" in bad.stderr
    finally:
        server.shutdown()


def test_host_git_identity(scenario, monkeypatch):
    answers = {"happy": {"user.name": "Ada Lovelace\n", "user.email": "ada@example.org\n"},
               "sad": {"user.name": "Ada\n"},
               "edge": {"user.name": "Ada\x1b]0;pwn\x07\n", "user.email": "ada@example.org\n"}}[scenario]

    def run(cmd, **kwargs):
        # Global scope only, from HOME, without GIT_* overrides: never the workspace's .git/config.
        assert cmd[:4] == ["git", "config", "--global", "--get"]
        assert kwargs["cwd"] == Path.home() and not any(k.startswith("GIT_") for k in kwargs["env"])
        value = answers.get(cmd[4])
        return Mock(returncode=0 if value else 1, stdout=value or "")
    monkeypatch.setattr(s.subprocess, "run", run)
    if scenario == "happy":
        assert s.host_git_identity() == ("Ada Lovelace", "ada@example.org")
    else:
        # Missing values and control characters (terminal escapes) are refused.
        with pytest.raises(ValueError, match="user.email" if scenario == "sad" else "user.name"):
            s.host_git_identity()


def test_git_environment(scenario, monkeypatch, tmp_path):
    monkeypatch.setenv("CONTRACT_GH", TOKEN)
    monkeypatch.setattr(s, "host_git_identity", lambda: ("Ada", "ada@example.org"))
    monkeypatch.setenv("CONTRACT_GIT", GIT_TOKEN)
    options = {"happy": ["--git-identity", "--git-token-env", "https://github.com=CONTRACT_GH"], "sad": [],
               "edge": ["--git-token-env", "https://github.com=CONTRACT_GH",
                        "--git-token-env", "http://alice@localhost:3080=CONTRACT_GIT"]}[scenario]
    env = s.git_environment(s.parse_args(["claude", *options]))
    if scenario == "sad":
        # The helper for logins added during the run, and the privacy hooks unless they are switched off.
        helper = {"GIT_CONFIG_KEY_0": "credential.helper", "GIT_CONFIG_VALUE_0": s.RUNTIME_GIT_HELPER}
        assert env == {"GIT_CONFIG_COUNT": "2", **helper, "GIT_CONFIG_KEY_1": "core.hooksPath",
                       "GIT_CONFIG_VALUE_1": s.PRIVACY_HOOKS}
        assert s.git_environment(s.parse_args(["claude", "--privacy-check", "off"])) == {"GIT_CONFIG_COUNT": "1", **helper}
        # With --token-proxy the tokens stay outside the sandbox: no helper (net allow refuses logins then).
        assert s.git_environment(s.parse_args(["claude", "--privacy-check", "off", "--token-proxy"])) == {}
        return
    count = int(env["GIT_CONFIG_COUNT"])
    assert (env[f"GIT_CONFIG_KEY_{count - 1}"], env[f"GIT_CONFIG_VALUE_{count - 1}"]) == \
        ("core.hooksPath", s.PRIVACY_HOOKS)
    if scenario == "happy":
        assert env["GIT_CONFIG_KEY_0"] == "user.name" and env["GIT_CONFIG_VALUE_0"] == "Ada"
        assert env["GIT_CONFIG_KEY_1"] == "user.email" and env["GIT_CONFIG_VALUE_1"] == "ada@example.org"
    assert env["GH_TOKEN"] == TOKEN == env["SANDBOX_GIT_TOKEN_0"]
    assert TOKEN not in json.dumps({k: v for k, v in env.items() if k not in ("GH_TOKEN", "SANDBOX_GIT_TOKEN_0")})
    if not shutil.which("git"):
        pytest.skip("git not installed")
    # Real git: a helper the agent planted in ~/.gitconfig is dropped for github.com,
    # the token answers only for https://github.com and nothing else.
    home = tmp_path / "home"
    home.mkdir()
    (home / ".gitconfig").write_text("[credential]\n\thelper = !echo password=planted #\n")
    run_env = {"HOME": str(home), "PATH": os.environ["PATH"], "GIT_TERMINAL_PROMPT": "0", **env}

    def fill(url):
        return subprocess.run(["git", "credential", "fill"], input=f"url={url}\n\n", env=run_env,
                              capture_output=True, text=True).stdout
    answer = fill("https://github.com/owner/repo.git")
    assert f"password={TOKEN}" in answer and "username=x-access-token" in answer and "planted" not in answer
    for other in ["https://github.com.evil.example/x.git", "http://github.com/x.git", "https://gitlab.com/x.git"]:
        assert TOKEN not in fill(other)
    local = fill("http://localhost:3080/alice/sandbox-ai.git")
    if scenario == "edge":
        assert env["SANDBOX_GIT_TOKEN_1"] == GIT_TOKEN and GIT_TOKEN not in json.dumps(
            {k: v for k, v in env.items() if k != "SANDBOX_GIT_TOKEN_1"})
        assert f"password={GIT_TOKEN}" in local and "username=alice" in local and "planted" not in local
        for other in ["http://localhost:3001/x.git", "http://127.0.0.1:3080/x.git", "https://localhost:3080/x.git"]:
            assert GIT_TOKEN not in fill(other)
    else:
        assert GIT_TOKEN not in local


def test_config_store(scenario, tmp_path, monkeypatch):
    if scenario == "sad":
        monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
        assert s.config_store() == Path.home() / ".config/sandbox-ai/trusted.json"
    else:
        monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / ("x" if scenario == "happy" else "with space")))
        assert s.config_store().parent.parent == tmp_path / ("x" if scenario == "happy" else "with space")


def test_trusted_configs(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    store = tmp_path / "sandbox-ai/trusted.json"
    digest = "a" * 64
    if scenario != "sad":
        store.parent.mkdir(parents=True)
        store.write_text(json.dumps({"/p/.sandbox-ai.json": digest}) if scenario == "happy" else "not json")
    assert s.trusted_configs() == ({"/p/.sandbox-ai.json": digest} if scenario == "happy" else {})
    if scenario == "edge":  # a damaged store: no object, or damaged entries, is never a crash in a caller
        said = []
        store.write_text(json.dumps(["/p/.sandbox-ai.json"]))
        assert s.trusted_configs(said.append) == {} and "damaged" in said[-1]
        store.write_text(json.dumps({"/p/.sandbox-ai.json": digest, "/q/x.json": "short", "relative": digest,
                                     "/r/y.json": None}))
        assert s.trusted_configs(said.append) == {"/p/.sandbox-ai.json": digest}
        assert sum("damaged entry" in line for line in said) == 3


def test_trust_config(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    path = tmp_path / ".sandbox-ai.json"
    if scenario == "sad":
        with pytest.raises(OSError):
            s.trust_config(path)
        return
    path.write_text("{}")
    s.trust_config(path)
    if scenario == "edge":
        path.write_text('{"changed": 1}')
        s.trust_config(path)
    import hashlib
    assert s.trusted_configs() == {str(path): hashlib.sha256(path.read_bytes()).hexdigest()}
    assert (tmp_path / "cfg/sandbox-ai").stat().st_mode & 0o777 == 0o700


def test_load_project_config(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path.with_name(tmp_path.name + "-cfg")))  # outside the workspace
    path = tmp_path / ".sandbox-ai.json"
    args = s.parse_args(["codex", "--workspace", str(tmp_path)])
    if scenario == "sad":
        assert s.load_project_config(args) == (None, None)
        with pytest.raises(ValueError, match="not found"):
            s.load_project_config(s.parse_args(["codex", "--config", str(tmp_path / "missing.json")]))
        return
    document = {"version": 1, "agent": "codex", "options": ["--dns"]}
    path.write_text(json.dumps(document))
    s.trust_config(path)
    if scenario == "edge":
        assert s.load_project_config(s.parse_args(["codex", "--workspace", str(tmp_path), "--no-config"])) == (None, None)
    else:
        assert s.load_project_config(args) == (path, document)


def kept_session(tmp_path, key="web"):
    """A kept start KEY's folder (sessions.session_dir, under this test's HOME) and the launcher's arguments of its
    supervisor in TMP_PATH (its workspace)."""
    folder = s.load_sessions_module().session_dir(key)
    (folder / "tmux").mkdir(parents=True, exist_ok=True)
    return folder, ["codex", "--workspace", str(tmp_path), "--start-id", key, "--tmux-socket-dir", str(folder / "tmux")]


def write_record(folder, path=None, text=None):
    """A start's record of its project file (project_record) in FOLDER."""
    digest = hashlib.sha256(text.encode()).hexdigest() if text is not None else None
    (folder / s.PROJECT_RECORD).write_text(json.dumps({"path": str(path) if path else None, "sha256": digest,
                                                       "text": text}))


def test_project_file_path(scenario, tmp_path):
    if scenario == "happy":
        assert s.project_file_path(s.parse_args(["codex", "--workspace", str(tmp_path)])) == \
            tmp_path.resolve() / ".sandbox-ai.json"
    elif scenario == "sad":
        assert s.project_file_path(s.parse_args(["codex", "--workspace", str(tmp_path), "--config",
                                                 str(tmp_path / "other.json")])) == tmp_path.resolve() / "other.json"
    else:
        (tmp_path / "real").mkdir()
        (tmp_path / "alias").symlink_to(tmp_path / "real")
        assert s.project_file_path(s.parse_args(["codex", "--workspace", str(tmp_path / "alias")])) == \
            (tmp_path / "real").resolve() / ".sandbox-ai.json"


def test_kept_start_key(scenario):
    if scenario == "happy":
        assert s.kept_start_key(argparse.Namespace(start_key=None, start_id="web")) == "web"
    elif scenario == "sad":
        assert s.kept_start_key(argparse.Namespace(start_id=None)) is None
    else:
        assert s.kept_start_key(argparse.Namespace(start_key="task-1", start_id="web")) == "task-1"


def test_memory_scope(scenario, tmp_path, monkeypatch):
    """The memory store a kept start keeps: its record's memory_scope (a duplicate in its original's folder), else None
    (the project's); a scope that is no start id is never used."""
    sessions = s.load_sessions_module()
    if scenario == "happy":
        kept_session(tmp_path, "web-2")
        sessions.save("web-2", {"agent": "codex", "options": [], "cwd": str(tmp_path), "name": "web-2",
                                "backend": "podman", "memory_scope": "web-2"})
        assert s.memory_scope(argparse.Namespace(start_key="web-2", start_id=None)) == "web-2"
    elif scenario == "sad":
        assert s.memory_scope(argparse.Namespace(start_key=None, start_id=None)) is None
    else:
        kept_session(tmp_path)
        sessions.save("web", {"agent": "codex", "options": [], "cwd": str(tmp_path), "name": "web",
                              "backend": "podman", "memory_scope": "../../etc"})
        assert s.memory_scope(argparse.Namespace(start_key="web", start_id=None)) is None
