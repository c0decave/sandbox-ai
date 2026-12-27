"""A shared LLM server a host cannot reach, reached through a tunnel from this machine (sandbox-ai llm tunnel, hosts run
--llm-tunnel, the launcher's --llm-via; user 2026-12-10: "tunneling zu den anderen aufgesetzt wird falls nur von dort
erreichbar, aber natuerlich nur mit rueckfrage").

No SSH and no network: the hosts' commands are answered by a fake (`run`), ssh is a recorded fake process (`spawn`).
What is checked is the exact ssh command line - bound to 127.0.0.1 on the host, ExitOnForwardFailure, no -L, no
shared connection - the question that comes first, the lifetime (closed with the start, made again when it drops,
never left open) and the launcher's side (--llm-via: the server at 127.0.0.1:PORT, --allow-host-port, the policy)."""
import argparse
import http.server
import importlib.util
import json
from pathlib import Path
import threading

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_llm_tunnel_test", ROOT / "sandbox/llm.py")
llm = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(llm)
tunnel = llm.tunnel_module()
share = llm.share_module()
HOSTS_SPEC = importlib.util.spec_from_file_location("sandbox_hosts_tunnel_test", ROOT / "sandbox/hosts.py")
real_hosts = importlib.util.module_from_spec(HOSTS_SPEC)
HOSTS_SPEC.loader.exec_module(real_hosts)
ORIGIN = "ct0-a1b2c3"
SERVER = "192.0.2.7"  # the server's address as registered (documentation range: plain http by --insecure-http)


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    monkeypatch.setattr(tunnel, "POLICY_FILE", tmp_path / "no-policy.json")
    monkeypatch.setattr(tunnel, "BACKOFF", (0.01, 0.01))


def add_server(url=f"http://{SERVER}:1234", **extra):
    store = {"version": 1, "endpoints": {"lms": {"kind": "lmstudio", "url": url, "insecure_http": True, **extra}}}
    llm.save_store(store)


def share_it(hosts=("ct1",)):
    document = {"version": 1, "origin": ORIGIN, "shares": {"lms": {
        "key_to": [], "since": "2026-12-10T00:00:00Z", "hosts": {h: {"copied": True} for h in hosts}}}}
    share.save_shares(document)


class FakeHosts:
    """sandbox-ai hosts: the real ssh_base (the real options), a fake run: each command's answer is made by ANSWER."""

    def __init__(self, answer=None, entries=None):
        self.entries = entries or {"ct1": {"ssh": "me@192.0.2.10", "port": 2222}, "ct2": {"ssh": "me@192.0.2.11",
                                                                                      "port": 22}}
        self.calls = []
        self.answer = answer or self.default
        self.ports = iter([41001, 41002, 41003, 41004])
        self.reach = True      # whether the host reaches the server directly
        self.through = True    # whether it reaches it through the tunnel
        self.listed = [{"name": "run1", "state": "running"}]

    def load(self, path=None):
        return {name: {"identity": None, **entry} for name, entry in self.entries.items()}

    def ssh_base(self, entry, tty=False, control=None):
        return real_hosts.ssh_base(entry, tty=tty, control=control)

    def run(self, host, args, input=None, timeout=120, **_):
        self.calls.append((host, list(args)))
        return self.answer(host, list(args))

    def default(self, host, args):
        if args[:2] == ["llm", "receive"]:
            if "--free-port" in args:
                return 0, json.dumps({"ok": True, "port": next(self.ports)}), ""
            if "--via" in args:
                return 0, json.dumps({"ok": True, "present": True, "reachable": self.through,
                                      "reach_error": None if self.through else "timed out"}), ""
            if "--check" in args:
                return 0, json.dumps({"ok": True, "present": True, "reachable": self.reach,
                                      "reach_error": None if self.reach else "timed out"}), ""
        if args[:2] == ["list", "--json"]:
            return 0, json.dumps(self.listed), ""
        return 1, "", "unknown"


class FakeProcess:
    _pid = 4_000_000

    def __init__(self, argv, **kwargs):
        self.argv, self.kwargs = argv, kwargs
        FakeProcess._pid += 1
        self.pid = FakeProcess._pid
        self.returncode = None
        self.terminated = False

    def poll(self):
        return self.returncode

    def terminate(self):
        self.terminated = True
        self.returncode = -15

    def wait(self, timeout=None):
        return self.returncode

    def die(self, code=255):
        self.returncode = code


class Spawner:
    def __init__(self, fail=0):
        self.processes, self.fail = [], fail

    def __call__(self, argv, **kwargs):
        process = FakeProcess(argv, **kwargs)
        self.processes.append(process)
        if len(self.processes) <= self.fail:
            process.returncode = 255
        return process


def reach_here(value=True):
    return lambda endpoint: (value, "refused" if not value else None)


def make_tunnel(hosts=None, spawner=None, run=None, here=True):
    hosts, spawner = hosts or FakeHosts(), spawner or Spawner()
    hosts.reach = False
    found = tunnel.offer("lms", "ct1", hosts=hosts, reach_here=reach_here(here))
    hosts.reach = True
    return tunnel.make("lms", "ct1", run=run, hosts=hosts, spawn=spawner, found=found, settle=0.0), hosts, spawner


# --- what is offered ---------------------------------------------------------------------------------------------

def test_offer_direct_when_the_host_reaches_the_server():
    add_server()
    share_it()
    hosts = FakeHosts()
    found = tunnel.offer("lms", "ct1", hosts=hosts, reach_here=reach_here())
    assert found["state"] == "direct" and found["server"] is None


def test_offer_possible_when_only_this_machine_reaches_it():
    add_server()
    share_it()
    hosts = FakeHosts()
    hosts.reach = False
    found = tunnel.offer("lms", "ct1", hosts=hosts, reach_here=reach_here())
    assert found["state"] == "possible" and found["server"] == f"{SERVER}:1234"
    assert "cannot reach" in tunnel.offer_text(found) and "Open a tunnel" in tunnel.offer_text(found)
    # asked of the host with this machine's name, nothing changed anywhere
    assert hosts.calls == [("ct1", ["llm", "receive", "--from", ORIGIN, "--check", "lms"])]


def test_offer_unreachable_when_neither_reaches_it():
    add_server()
    share_it()
    hosts = FakeHosts()
    hosts.reach = False
    found = tunnel.offer("lms", "ct1", hosts=hosts, reach_here=reach_here(False))
    assert found["state"] == "unreachable" and "neither ct1 nor this machine" in found["reason"]


def test_offer_none_for_a_server_that_is_not_shared_or_not_copied():
    add_server()
    assert tunnel.offer("lms", "ct1", hosts=FakeHosts())["state"] == "none"
    share_it()
    hosts = FakeHosts(lambda host, args: (0, json.dumps({"ok": True, "present": False}), ""))
    found = tunnel.offer("lms", "ct1", hosts=hosts, reach_here=reach_here())
    assert found["state"] == "none" and "not copied to ct1" in found["reason"]
    assert tunnel.offer("lms", "nope", hosts=FakeHosts())["state"] == "none"


def test_offer_unknown_when_the_host_does_not_answer():
    add_server()
    share_it()
    hosts = FakeHosts(lambda host, args: (255, "", "Connection timed out"))
    found = tunnel.offer("lms", "ct1", hosts=hosts, reach_here=reach_here())
    assert found["state"] == "unknown" and "did not answer over SSH" in found["reason"]


@pytest.mark.parametrize("extra, url, word", [({"vpn": "office"}, f"http://{SERVER}:1234", "VPN profile office"),
                                              ({}, "https://llm.example.org", "https")])
def test_offer_unsupported_for_https_and_vpn(extra, url, word):
    add_server(url, **extra)
    share_it()
    hosts = FakeHosts()
    hosts.reach = False
    found = tunnel.offer("lms", "ct1", hosts=hosts, reach_here=reach_here())
    assert found["state"] == "unsupported" and word in found["reason"]


def test_offer_forbidden_by_the_policy_before_anything_is_asked():
    add_server()
    share_it()
    hosts = FakeHosts()
    found = tunnel.offer("lms", "ct1", hosts=hosts, reach_here=reach_here(),
                         forbidden=lambda: tunnel.policy_forbids(lambda: {"forbid": ["--llm-via"]}))
    assert found["state"] == "forbidden" and "--llm-via" in found["reason"] and hosts.calls == []


def test_policy_forbids_by_the_options_name_and_fails_closed(tmp_path, monkeypatch):
    assert tunnel.policy_forbids(lambda: {}) == (False, None)
    assert tunnel.policy_forbids(lambda: {"forbid": ["--no-proxy", "--llm-via"]})[0] is True
    assert tunnel.policy_forbids(lambda: {"forbid": ["--no-proxy"]})[0] is False

    def broken():
        raise ValueError("Policy /etc/sandbox-ai/policy.json is not valid JSON")
    stop, why = tunnel.policy_forbids(broken)
    assert stop and "cannot be read" in why
    # (no policy file at all: nothing loaded)
    assert tunnel.policy_forbids() == (False, None)
    monkeypatch.setattr(tunnel, "POLICY_FILE", tmp_path)  # (a policy that is there but not a policy: fails closed)
    assert tunnel.policy_forbids()[0] is True


# --- the ssh command, and the tunnel's life ---------------------------------------------------------------------

def test_the_ssh_command_is_bound_to_loopback_and_fails_when_the_forward_cannot_be_made():
    add_server()
    share_it()
    opened, hosts, spawner = make_tunnel(hosts=FakeHosts(answer=None))
    hosts.reach = False
    try:
        argv = spawner.processes[0].argv
        assert argv[0] == "ssh" and argv[-1] == "me@192.0.2.10" and argv[-2] == "--"
        assert "-N" in argv and "ExitOnForwardFailure=yes" in argv and "-T" in argv
        assert argv[argv.index("-p") + 1] == "2222"
        assert "BatchMode=yes" in argv and "ServerAliveInterval=15" in argv and "ControlPath=none" in argv
        forward = argv[argv.index("-R") + 1]
        assert forward == f"127.0.0.1:{opened.port}:{SERVER}:1234"  # bound to the host's loopback ONLY
        assert argv.count("-R") == 1 and "-L" not in argv and "-D" not in argv and "-g" not in argv
        assert opened.port == 41001
        assert spawner.processes[0].kwargs["stdin"] is not None  # (no terminal: ssh never asks)
    finally:
        opened.close()


def test_open_asks_the_host_for_a_port_and_checks_the_server_through_the_tunnel():
    add_server()
    share_it()
    opened, hosts, spawner = make_tunnel()
    try:
        commands = [args for _, args in hosts.calls]
        assert ["llm", "receive", "--from", ORIGIN, "--free-port"] in commands
        assert ["llm", "receive", "--from", ORIGIN, "--via", "41001", "--check", "lms"] in commands
        assert commands.index(["llm", "receive", "--from", ORIGIN, "--free-port"]) < commands.index(
            ["llm", "receive", "--from", ORIGIN, "--via", "41001", "--check", "lms"])
        [record] = tunnel.read_records()
        assert record["id"] == "lms-ct1-41001" and record["port"] == 41001 and record["state"] == "up"
        assert record["server"] == f"{SERVER}:1234" and record["host"] == "ct1"
    finally:
        opened.close()


def test_close_ends_ssh_and_removes_the_record():
    add_server()
    share_it()
    opened, hosts, spawner = make_tunnel()
    opened.close("the start ended")
    assert spawner.processes[0].terminated
    assert tunnel.read_records() == [] and not list(tunnel.folder().glob("*.json"))
    assert opened.state == "closed"


def test_a_dropped_tunnel_is_made_again_with_the_same_command():
    add_server()
    share_it()
    opened, hosts, spawner = make_tunnel()
    try:
        first = spawner.processes[0]
        first.die()
        for _ in range(200):
            if len(spawner.processes) > 1:
                break
            threading.Event().wait(0.02)
        assert len(spawner.processes) == 2 and spawner.processes[1].argv == first.argv
        for _ in range(100):
            if opened.reconnects == 1:
                break
            threading.Event().wait(0.02)
        assert opened.reconnects == 1 and opened.state == "up"
    finally:
        opened.close()
    assert spawner.processes[1].terminated


def test_a_port_taken_meanwhile_is_asked_for_again_and_never_left_open():
    add_server()
    share_it()
    hosts, spawner = FakeHosts(), Spawner(fail=1)  # the first ssh ends at once: ExitOnForwardFailure
    found = tunnel.offer("lms", "ct1", hosts=FakeHosts(answer=lambda h, a: (0, json.dumps(
        {"ok": True, "present": True, "reachable": False}), "")), reach_here=reach_here())
    opened = tunnel.make("lms", "ct1", hosts=hosts, spawn=spawner, found=found, settle=0.0)
    try:
        assert opened.port == 41002 and len(spawner.processes) == 2
        assert [p.argv[p.argv.index("-R") + 1].split(":")[1] for p in spawner.processes] == ["41001", "41002"]
    finally:
        opened.close()
    always = Spawner(fail=99)
    with pytest.raises(tunnel.TunnelError, match="could not be made"):
        tunnel.make("lms", "ct1", hosts=FakeHosts(), spawn=always, found=found, settle=0.0)
    assert len(always.processes) == 3 and tunnel.read_records() == []


def test_a_server_that_does_not_answer_through_the_tunnel_closes_it():
    add_server()
    share_it()
    hosts, spawner = FakeHosts(), Spawner()
    hosts.through = False
    found = {"name": "lms", "host": "ct1", "state": "possible", "reason": "", "server": f"{SERVER}:1234"}
    with pytest.raises(tunnel.TunnelError, match="does not reach lms through the tunnel"):
        tunnel.make("lms", "ct1", hosts=hosts, spawn=spawner, found=found, settle=0.0)
    assert spawner.processes[0].terminated and tunnel.read_records() == []


def test_the_tunnel_ends_with_its_run(monkeypatch):
    add_server()
    share_it()
    monkeypatch.setattr(tunnel, "RUN_POLL", 0)
    hosts, spawner = FakeHosts(), Spawner()
    found = {"name": "lms", "host": "ct1", "state": "possible", "reason": "", "server": f"{SERVER}:1234"}
    opened = tunnel.make("lms", "ct1", run="run1", hosts=hosts, spawn=spawner, found=found, settle=0.0)
    for _ in range(100):  # (seen on the host's list)
        if any(a[:1] == ["list"] for _, a in hosts.calls):
            break
        threading.Event().wait(0.02)
    assert opened.state == "up"
    hosts.listed = []  # the run is gone from the host
    opened.thread.join(10)
    assert opened.state == "closed" and spawner.processes[0].terminated and tunnel.read_records() == []


def test_a_run_that_never_appears_does_not_keep_the_tunnel_forever(monkeypatch):
    add_server()
    share_it()
    monkeypatch.setattr(tunnel, "RUN_POLL", 0)
    monkeypatch.setattr(tunnel, "RUN_GRACE", 0)
    hosts, spawner = FakeHosts(), Spawner()
    hosts.listed = []
    found = {"name": "lms", "host": "ct1", "state": "possible", "reason": "", "server": f"{SERVER}:1234"}
    opened = tunnel.make("lms", "ct1", run="never", hosts=hosts, spawn=spawner, found=found, settle=0.0)
    opened.thread.join(10)
    assert opened.state == "closed" and tunnel.read_records() == []


def test_make_refuses_without_a_possible_offer():
    add_server()
    share_it()
    hosts = FakeHosts()
    with pytest.raises(tunnel.TunnelError, match="direct|itself"):
        tunnel.make("lms", "ct1", hosts=hosts, spawn=Spawner(), found={"name": "lms", "host": "ct1", "state": "direct",
                                                                       "reason": "ct1 reaches lms itself",
                                                                       "server": None})


# --- the records: llm tunnels ------------------------------------------------------------------------------------

def test_tunnels_lists_and_prunes_a_record_whose_process_is_gone(monkeypatch):
    add_server()
    share_it()
    lines = []
    assert llm.main(["tunnels"], out=lines.append) == 0 and lines == ["no LLM tunnel is open"]
    stale = {"id": "lms-ct1-41009", "name": "lms", "host": "ct1", "port": 41009, "server": f"{SERVER}:1234",
             "forward": f"127.0.0.1:41009:{SERVER}:1234", "pid": 4_194_000, "ssh_pid": 4_194_001, "state": "up"}
    tunnel.folder().mkdir(parents=True, exist_ok=True)
    llm.write_private(tunnel.folder() / "lms-ct1-41009.json", json.dumps(stale).encode())
    stopped = []
    monkeypatch.setattr(tunnel, "stop_ssh", lambda pid, forward, grace=3.0: stopped.append((pid, forward)))
    monkeypatch.setattr(tunnel, "alive", lambda pid: False)
    assert tunnel.read_records() == [] and stopped == [(4_194_001, f"127.0.0.1:41009:{SERVER}:1234")]
    assert not list(tunnel.folder().glob("*.json"))


def test_stop_ssh_never_touches_a_process_that_is_not_that_tunnel(monkeypatch):
    killed = []
    monkeypatch.setattr(tunnel.os, "kill", lambda pid, sig: killed.append((pid, sig)))
    monkeypatch.setattr(tunnel, "alive", lambda pid: True)
    monkeypatch.setattr(tunnel, "command_of", lambda pid: ["vim", "notes.txt"])
    assert tunnel.stop_ssh(4242, "127.0.0.1:41009:192.0.2.7:1234") is False and killed == []


def test_tunnels_json_and_close(monkeypatch):
    add_server()
    share_it()
    opened, hosts, spawner = make_tunnel()
    try:
        lines = []
        assert llm.main(["tunnels", "--json"], out=lines.append) == 0
        [shown] = json.loads("\n".join(lines))
        assert shown["name"] == "lms" and shown["host"] == "ct1" and shown["port"] == 41001 and shown["state"] == "up"
        told = []
        # (never the real signal: the record's process is this test's own, told through a pidfd)
        monkeypatch.setattr(tunnel, "terminate", lambda pid, start: told.append((pid, start)) or True)
        text = []
        assert llm.main(["tunnels", "--close", "lms-ct1-41001"], out=text.append) == 0
        assert told and text == ["lms-ct1-41001: told to close"]
        assert llm.main(["tunnels", "--close", "nope"], out=text.append) == 1  # (stderr: no tunnel nope is open)
    finally:
        opened.close()


# --- the question -----------------------------------------------------------------------------------------------

def start_args():
    return ["claude", "--llm", "lms:qwen", "--name", "run1", "--", "fix the tests"]


def test_with_port_goes_before_the_agents_own_arguments_and_replaces_its_own():
    assert tunnel.with_port(start_args(), 41001) == ["claude", "--llm", "lms:qwen", "--name", "run1", "--llm-via",
                                                     "41001", "--", "fix the tests"]
    assert tunnel.with_port(["claude", "--llm-via", "5", "--llm=lms"], 41001) == ["claude", "--llm=lms", "--llm-via",
                                                                                 "41001"]
    assert tunnel.llm_of(start_args()) == "lms" and tunnel.llm_of(["claude", "--", "--llm", "x"]) is None
    assert tunnel.llm_of(["claude", "--llm=lms"]) == "lms" and tunnel.llm_of(["claude"]) is None


def possible_offer(hosts):
    hosts.reach = False
    return dict(hosts=hosts, reach_here=reach_here(), spawn=Spawner(), settle=0.0)


def test_for_start_asks_and_makes_the_tunnel_only_on_a_yes():
    add_server()
    share_it()
    hosts, said, asked = FakeHosts(), [], []
    kwargs = possible_offer(hosts)
    args, made = tunnel.for_start("ct1", start_args(), "ask", err=said.append, ask=lambda q: asked.append(q) or "y",
                                  tty=True, **kwargs)
    try:
        assert made is not None and args[args.index("--llm-via") + 1] == "41001" and args.index("--llm-via") < args.index("--")
        assert len(asked) == 1 and "cannot reach the LLM server lms" in asked[0] and asked[0].endswith("[y/N] ")
        assert "127.0.0.1" in asked[0] and "ends with the start" in asked[0]
        assert any("tunnel open" in line for line in said)
    finally:
        made.close()


@pytest.mark.parametrize("reply", ["", "n", "no", "maybe"])
def test_for_start_makes_no_tunnel_on_anything_but_a_yes(reply):
    add_server()
    share_it()
    hosts, said = FakeHosts(), []
    kwargs = possible_offer(hosts)
    args, made = tunnel.for_start("ct1", start_args(), "ask", err=said.append, ask=lambda q: reply, tty=True, **kwargs)
    assert made is None and args == start_args() and kwargs["spawn"].processes == []
    assert any("without a tunnel" in line for line in said)
    assert not any("--free-port" in " ".join(a) for _, a in hosts.calls)  # (no port taken, nothing made)


def test_for_start_without_a_terminal_makes_none_and_says_how():
    add_server()
    share_it()
    hosts, said = FakeHosts(), []
    kwargs = possible_offer(hosts)
    args, made = tunnel.for_start("ct1", start_args(), "ask", err=said.append, ask=lambda q: 1 / 0, tty=False, **kwargs)
    assert made is None and args == start_args() and "--llm-tunnel yes" in " ".join(said)


def test_for_start_yes_answers_the_question_and_no_never_asks():
    add_server()
    share_it()
    hosts, said = FakeHosts(), []
    kwargs = possible_offer(hosts)
    args, made = tunnel.for_start("ct1", start_args(), "yes", err=said.append, ask=lambda q: 1 / 0, tty=False, **kwargs)
    try:
        assert made is not None and "--llm-via" in args
    finally:
        made.close()
    hosts2 = FakeHosts()
    args, made = tunnel.for_start("ct1", start_args(), "no", err=said.append, ask=lambda q: 1 / 0,
                                  **possible_offer(hosts2))
    assert made is None and args == start_args() and hosts2.calls == []


def test_for_start_leaves_a_server_the_host_reaches_alone():
    add_server()
    share_it()
    hosts, said = FakeHosts(), []
    args, made = tunnel.for_start("ct1", start_args(), "yes", err=said.append, hosts=hosts, reach_here=reach_here(),
                                  spawn=Spawner(), settle=0.0)
    assert made is None and args == start_args() and said == []
    assert tunnel.for_start("ct1", ["claude"], "yes", err=said.append)[1] is None  # (no --llm: nothing asked)


def test_for_start_says_why_a_forbidden_or_unreachable_server_gets_no_tunnel():
    add_server()
    share_it()
    said = []
    hosts = FakeHosts()
    hosts.reach = False
    args, made = tunnel.for_start("ct1", start_args(), "yes", err=said.append, hosts=hosts, reach_here=reach_here(),
                                  forbidden=lambda: (True, "the administrator's policy forbids --llm-via: no tunnel"))
    assert made is None and args == start_args() and "policy forbids --llm-via" in said[0]


def test_command_needs_a_yes_and_never_asks_without_a_terminal(monkeypatch):
    add_server()
    share_it()
    hosts = FakeHosts()
    hosts.reach = False
    monkeypatch.setattr(tunnel, "hosts_module", lambda: hosts)
    monkeypatch.setattr(tunnel, "offer", lambda name, host, **kw: {"name": name, "host": host, "state": "possible",
                                                                    "reason": "", "server": f"{SERVER}:1234"})
    with pytest.raises(ValueError, match="only after a yes"):
        tunnel.command("lms", "ct1", tty=False)
    lines = []
    assert tunnel.command("lms", "ct1", ask=lambda q: "n", tty=True, out=lines.append) == 1
    assert lines == ["no tunnel made"] and hosts.calls == []


def test_command_check_says_the_offer_as_json(monkeypatch):
    add_server()
    share_it()
    monkeypatch.setattr(tunnel, "offer", lambda name, host, **kw: {"name": name, "host": host, "state": "possible",
                                                                    "reason": "x", "server": f"{SERVER}:1234"})
    lines = []
    assert tunnel.command("lms", "ct1", check=True, as_json=True, out=lines.append) == 0
    assert json.loads("\n".join(lines))["state"] == "possible"


# --- hosts run ---------------------------------------------------------------------------------------------------

def test_hosts_run_takes_the_tunnel_option_before_the_dashes():
    assert real_hosts.tunnel_option(["--llm-tunnel", "yes", "--", "claude", "--llm", "lms"]) == \
        ("yes", ["--", "claude", "--llm", "lms"])
    assert real_hosts.tunnel_option(["--llm-tunnel=no", "--", "claude"]) == ("no", ["--", "claude"])
    assert real_hosts.tunnel_option(["--", "claude"]) == ("ask", ["--", "claude"])
    with pytest.raises(ValueError, match="yes, no or ask"):
        real_hosts.tunnel_option(["--llm-tunnel", "sure", "--", "claude"])
    with pytest.raises(ValueError):
        real_hosts.tunnel_option(["--llm-tunnel"])


def test_hosts_run_closes_the_tunnel_when_the_start_ends(monkeypatch):
    ran, closed = [], []

    class Made:
        def close(self, why="closed"):
            closed.append(why)

    monkeypatch.setattr(real_hosts, "load", lambda path=None: {"ct1": {"ssh": "me@192.0.2.10", "port": 22,
                                                                      "identity": None}})
    monkeypatch.setattr(real_hosts, "start_tunnel", lambda name, args, mode: ([*args, "--llm-via", "41001"], Made()))
    monkeypatch.setattr(real_hosts.subprocess, "run", lambda command, **kw: ran.append(command) or
                        argparse.Namespace(returncode=3))
    status = real_hosts.cli(["run", "ct1", "--llm-tunnel", "yes", "--", "claude", "--llm", "lms"])
    assert status == 3 and closed == ["the start ended"]
    assert "claude --llm lms --llm-via 41001" in ran[0][-1]
    # a start that fails to run still closes the tunnel
    closed.clear()

    def boom(command, **kw):
        raise OSError("ssh is gone")
    monkeypatch.setattr(real_hosts.subprocess, "run", boom)
    with pytest.raises(OSError):
        real_hosts.cli(["run", "ct1", "--", "claude", "--llm", "lms"])
    assert closed == ["the start ended"]


def test_hosts_run_asks_nothing_for_this_machine_or_a_start_without_a_server(monkeypatch):
    calls = []
    monkeypatch.setattr(real_hosts, "start_tunnel", lambda name, args, mode: calls.append(name) or (args, None))
    monkeypatch.setattr(real_hosts, "load", lambda path=None: {"ct1": {"ssh": "me@192.0.2.10", "port": 22,
                                                                      "identity": None}})
    monkeypatch.setattr(real_hosts.subprocess, "run", lambda command, **kw: argparse.Namespace(returncode=0))
    assert real_hosts.cli(["run", "ct1", "--", "claude"]) == 0 and calls == []
    assert real_hosts.cli(["run", "ct1", "--llm-tunnel", "no", "--", "claude", "--llm", "lms"]) == 0 and calls == []
    assert real_hosts.cli(["run", "ct1", "--", "claude", "--llm", "lms"]) == 0 and calls == ["ct1"]


# --- the host's side: llm receive --free-port, --via ------------------------------------------------------------

def test_free_port_names_a_port_of_the_loopback():
    lines = []
    assert llm.main(["receive", "--from", ORIGIN, "--free-port"], out=lines.append) == 0
    answer = json.loads(lines[0])
    assert answer["ok"] and 1024 <= answer["port"] <= 65535


def test_check_via_asks_the_server_at_the_tunnels_end():
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            body = b'{"data": []}'
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        store = {"version": 1, "endpoints": {"lms": {"kind": "lmstudio", "url": "http://192.0.2.7:9", "insecure_http": True,
                                                    "shared_from": ORIGIN}}}
        llm.save_store(store)
        lines = []
        # the entry's own address does not answer (nothing listens there) ...
        assert llm.main(["receive", "--from", ORIGIN, "--check", "lms"], out=lines.append) == 0
        assert json.loads(lines[-1])["reachable"] is False
        # ... the tunnel's end does
        assert llm.main(["receive", "--from", ORIGIN, "--via", str(server.server_address[1]), "--check", "lms"],
                        out=lines.append) == 0
        assert json.loads(lines[-1])["reachable"] is True
    finally:
        server.shutdown()


def test_via_goes_with_check_and_never_with_https(capsys):
    store = {"version": 1, "endpoints": {"gw": {"kind": "openai-compatible", "url": "https://llm.example.org",
                                                "shared_from": ORIGIN}}}
    llm.save_store(store)
    assert llm.main(["receive", "--from", ORIGIN, "--via", "5000"], out=lambda line: None) == 1
    assert "--via goes with --check" in capsys.readouterr().err
    assert llm.main(["receive", "--from", ORIGIN, "--via", "5000", "--check", "gw"], out=lambda line: None) == 1
    assert "https" in capsys.readouterr().err


# --- what llm list shows -----------------------------------------------------------------------------------------

def test_the_share_state_says_whether_a_tunnel_is_possible(monkeypatch):
    add_server()
    endpoint = llm.endpoint("lms")
    state = {"copied": True, "reachable": False, "here": True}
    assert share.tunnel_view(endpoint, state) == "possible"
    assert share.tunnel_view(endpoint, {**state, "here": False}) == "unreachable"
    assert share.tunnel_view(endpoint, {"copied": True, "reachable": False}) == "unknown"
    monkeypatch.setattr(tunnel, "policy_forbids", lambda load=None: (True, "no"))
    assert share.tunnel_view(endpoint, state) == "forbidden"
    monkeypatch.undo()
    add_server("https://llm.example.org")
    assert share.tunnel_view(llm.endpoint("lms"), state) == "unsupported"


def test_host_view_and_text_name_the_tunnel(monkeypatch):
    add_server()
    share_it()
    document = share.load_shares()
    document["shares"]["lms"]["hosts"]["ct1"].update(reachable=False, reach_error="timed out", here=True, digest="x")
    shown = share.view(llm.endpoint("lms"), document, ["ct1"])["hosts"][0]
    assert shown["tunnel"] == "possible" and shown["reachable"] is False
    text = share.host_text(shown, [], "lms")
    assert "NOT reachable from there" in text and "tunnel from this machine is possible" in text
    document["shares"]["lms"]["hosts"]["ct1"]["reachable"] = True
    assert share.view(llm.endpoint("lms"), document, ["ct1"])["hosts"][0]["tunnel"] is None


def test_a_sync_remembers_whether_this_machine_reaches_what_the_host_does_not():
    add_server()
    share_it()
    document = share.load_shares()
    sync = share.Sync(document, out=lambda line: None, hosts=FakeHosts(), secrets=type("S", (), {
        "get": staticmethod(lambda name, ask=False: None)})())
    state = {"reachable": False}
    original = share.reach
    try:
        share.reach = lambda endpoint, states, get: (True, 200, None)
        sync.tunnel_hint(llm.endpoint("lms"), state)
        assert state["here"] is True
        share.reach = lambda endpoint, states, get: (False, None, "refused")
        sync.tunnel_hint(llm.endpoint("lms"), state)
        assert state["here"] is False
        state["reachable"] = True
        sync.tunnel_hint(llm.endpoint("lms"), state)
        assert "here" not in state
    finally:
        share.reach = original


# --- the launcher's side: --llm-via ------------------------------------------------------------------------------

def parse(*words):
    spec = importlib.util.spec_from_file_location("sandbox_launcher_tunnel_test", ROOT / "sandbox/agent_sandbox.py")
    launcher = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(launcher)
    return launcher, launcher.parse_args(["claude", "--no-config", *words])


def test_llm_via_puts_the_server_at_the_tunnels_end_and_opens_that_port():
    add_server()
    launcher, a = parse("--llm", "lms:qwen", "--llm-via", "41001")
    found, model = llm.selection(a)
    assert found["url"] == "http://127.0.0.1:41001" and found["parsed"]["loopback"] and found["parsed"]["port"] == 41001
    assert found["via"] == 41001 and model == "qwen"
    assert a.allow_host_port == ["41001"]  # through --allow-host-port, as any server of the host's loopback
    assert not [t for t in a.allow_tcp if SERVER in t] and SERVER not in a.allow_host  # its own address stays shut


def test_llm_via_keeps_the_servers_path_prefix_and_refuses_https_vpn_and_no_server():
    add_server(f"http://{SERVER}:1234/gw")
    _, a = parse("--llm", "lms:qwen", "--llm-via", "41001")
    assert llm.selection(a)[0]["url"] == "http://127.0.0.1:41001/gw"
    add_server("https://llm.example.org")
    _, a = parse("--llm", "lms:qwen", "--llm-via", "41001")
    with pytest.raises(ValueError, match="https"):
        llm.selection(a)
    add_server(vpn="office")
    _, a = parse("--llm", "lms:qwen", "--llm-via", "41001")
    with pytest.raises(ValueError, match="VPN profile office"):
        llm.selection(a)
    with pytest.raises(ValueError, match="1-65535"):
        llm.via_endpoint(llm.endpoint("lms"), 70000)


def test_llm_via_is_refused_without_llm_and_by_the_policy():
    add_server()
    launcher, a = parse("--llm", "lms:qwen", "--llm-via", "41001")
    assert a.llm_via == 41001
    with pytest.raises(ValueError, match="--llm-via is not allowed by the administrator's policy"):
        launcher.check_policy(a, {"forbid": ["--llm-via"]})
    launcher.check_policy(a, {"forbid": ["--no-proxy"]})  # (another option forbidden: this one goes)
    # the short form is the option too
    _, short = parse("--llm", "lms:qwen", "-lv", "41001")
    with pytest.raises(ValueError, match="--llm-via is not allowed"):
        launcher.check_policy(short, {"forbid": ["--llm-via"]})
    assert launcher.SHORT_OPTIONS["--llm-via"] == "-lv" and "--llm-via" in launcher.MODES.WEAKENING_OPTIONS
    assert "--llm-via" in dict(launcher.HELP_GROUPS)["Model server (LLM)"]
    _, alone = parse("--llm-via", "41001")
    with pytest.raises(ValueError, match="add --llm"):
        launcher.validate(alone)


# --- end to end: the real ./sandbox-ai, an ssh stand-in that really forwards ------------------------------------

E2E_SSH = r'''#!PYTHON
import json, os, signal, socket, socketserver, subprocess, sys, threading
args = sys.argv[1:]
root = os.environ["FAKE_REMOTES"]
with open(os.path.join(root, "ssh.log"), "a") as stream:
    stream.write(json.dumps(args) + "\n")
if "-O" in args or "-M" in args or "-G" in args:
    sys.exit(255)
if "-N" in args and "-R" in args:  # the tunnel: really forwards 127.0.0.1:PORT here to the server's address, until killed
    bind, port, target, target_port = args[args.index("-R") + 1].rsplit(":", 3)[0], *args[args.index("-R") + 1].split(":")[1:4]
    class Relay(socketserver.BaseRequestHandler):
        def handle(self):
            upstream = socket.create_connection(("127.0.0.1", int(target_port)))
            def pump(a, b):
                try:
                    while True:
                        data = a.recv(65536)
                        if not data:
                            break
                        b.sendall(data)
                except OSError:
                    pass
                finally:
                    for end in (a, b):
                        try:
                            end.shutdown(socket.SHUT_RDWR)
                        except OSError:
                            pass
            threading.Thread(target=pump, args=(self.request, upstream), daemon=True).start()
            pump(upstream, self.request)
    socketserver.ThreadingTCPServer.allow_reuse_address = True
    server = socketserver.ThreadingTCPServer(("127.0.0.1", int(port)), Relay)
    signal.signal(signal.SIGTERM, lambda *a: os._exit(0))
    server.serve_forever()
host = args[args.index("--") + 1].rpartition("@")[2]
env = json.load(open(os.path.join(root, host + ".json")))
sys.exit(subprocess.run(["/bin/sh", "-c", args[-1]], env=env, cwd=env["HOME"]).returncode)
'''


@pytest.fixture
def world(tmp_path, monkeypatch):
    import test_llm_share as shared
    monkeypatch.setattr(shared, "SSH", E2E_SSH)
    made = shared.World(tmp_path)
    # this machine reaches the server's LAN address (the shim), as ct2 does; ct1 does not (a network of its own)
    (made.bin / "python3").write_text(f'#!/bin/sh\nexec {shared.sys.executable} -I "{made.bin}/shim.py" "$@"\n')
    (made.bin / "shim.py").write_text(shared.SHIM)
    (made.bin / "python3").chmod(0o755)
    return made


def test_end_to_end_a_host_that_cannot_reach_the_server_gets_a_tunnel_after_a_yes(world, tmp_path):
    import test_llm_share as shared
    server = shared.Server()
    try:
        done = world.run("llm", "add", "lms", "--kind", "vllm", "--url", server.url, "--model", "qwen-coder")
        assert done.returncode == 0, done.stderr
        world.host("ct1")
        (tmp_path / "bin-ct1" / "python3").write_text(f"#!/bin/sh\nexec {shared.sys.executable} -I \"$@\"\n")  # (no shim)
        shared_done = world.run("llm", "share", "lms")
        assert shared_done.returncode == 0, shared_done.stdout + shared_done.stderr
        assert "NOT reachable from there" in shared_done.stdout and "a tunnel from this machine is possible" in \
            shared_done.stdout, shared_done.stdout
        shown = world.listed()["lms"]["shared"]["hosts"][0]
        assert shown["reachable"] is False and shown["tunnel"] == "possible"
        # --check: what is offered, nothing opened
        offer = world.run("llm", "tunnel", "lms", "ct1", "--check", "--json")
        assert json.loads(offer.stdout)["state"] == "possible", offer.stdout + offer.stderr
        assert json.loads(world.run("llm", "tunnels", "--json").stdout) == []
        # the question, answered no: the start goes on without a tunnel and without --llm-via
        denied = world.run("hosts", "run", "ct1", "--llm-tunnel", "no", "--", "claude", "--llm", "lms:qwen-coder",
                           "--llm-via", "1", "--dry-run")
        assert "--llm-via" in world.ssh_lines() and "ExitOnForwardFailure" not in world.ssh_lines()
        # ... answered yes: ssh -N -R 127.0.0.1:PORT:SERVER ... was run, the start got --llm-via PORT, and it all ended
        yes = world.run("hosts", "run", "ct1", "--llm-tunnel", "yes", "--", "claude", "--llm", "lms:qwen-coder",
                        "--dry-run")
        lines = [json.loads(line) for line in world.ssh_lines().splitlines()]
        forwards = [a for a in lines if "-R" in a]
        plan = json.loads(yes.stdout)
        assert yes.returncode == 0 and plan["llm"]["opens"].endswith("(the host's loopback, --allow-host-port)")
        assert len(forwards) == 1, yes.stderr
        argv = forwards[0]
        forward = argv[argv.index("-R") + 1]
        bind, port, target, target_port = forward.split(":")
        assert bind == "127.0.0.1" and target == shared.LAN and int(target_port) == server.port
        assert "-N" in argv and "ExitOnForwardFailure=yes" in argv and "-L" not in argv
        assert "tunnel open: 127.0.0.1:" + port in yes.stderr and plan["llm"]["url"] == f"http://127.0.0.1:{port}"
        start = [a for a in lines if "--dry-run" in a[-1] and "--llm-via" in a[-1] and "claude" in a[-1]]
        assert start and f"--llm-via {port}" in start[-1][-1]
        # nothing is left open: its record is gone and the forwarding ssh ended with the start
        assert json.loads(world.run("llm", "tunnels", "--json").stdout) == []
        import socket
        with pytest.raises(OSError):
            socket.create_connection(("127.0.0.1", int(port)), timeout=2)
    finally:
        server.close()
