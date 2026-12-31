"""The kill switch holds for a remote MCP server's relay as for the agents and the catalog's servers (same rules): while
`sandbox-ai net cut` of a run that reaches the server cuts the internet (remote, api, all), the relay
(`mcp_http.py --remote`, its real run line) sends nothing to the server - a request is answered with the cut, a call
on its way is ended, an SSE stream ends - and once the cut is lifted the next request goes through again. A cut of the
local network alone leaves it: the server is on the internet. Against the fake provider over TLS."""
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import time

import pytest

import fake_oauth_mcp as F
from test_mcp_remote_oauth import INIT, O, ROOT, call, home, logged_in, provider  # noqa: F401  (fixtures)

H = O.http_module()


def a_run_that_reaches(home, server="fake"):
    """A run of this user (its launcher: this test's process) with SERVER among its MCP servers: its directory."""
    run = Path(os.environ["XDG_RUNTIME_DIR"]) / "sandbox-ai" / "runs" / "r1"
    run.mkdir(parents=True)
    (run / "run.json").write_text(json.dumps({"run": "r1", "pid": os.getpid(), "mcp_servers": [server]}))
    return run


def cut(run, mode):
    if mode is None:
        (run / "cut.json").unlink(missing_ok=True)
    else:
        (run / "cut.json").write_text(json.dumps({"mode": mode}))


class Relay:
    """`python3 -I mcp_http.py --remote [--sse] URL` as the bridge runs it for one connection, read as it answers."""

    def __init__(self, fake, url=F.MCP_URL, sse=False, instance="fake"):
        env = fake.env()
        env.update(SANDBOX_AI_MCP_HTTP_OAUTH="fake", SANDBOX_AI_MCP_NAME="fake", SANDBOX_AI_MCP_INSTANCE=instance)
        self.process = subprocess.Popen([sys.executable, "-I", str(ROOT / "sandbox" / "mcp_http.py"), "--remote",
                                         *(["--sse"] if sse else []), url], stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
        self.answers = queue.Queue()
        threading.Thread(target=self.read, daemon=True).start()

    def read(self):
        for line in self.process.stdout:
            self.answers.put(json.loads(line))
        self.answers.put(None)

    def send(self, message):
        self.process.stdin.write(json.dumps(message) + "\n")
        self.process.stdin.flush()

    def answer(self, timeout=20):
        return self.answers.get(timeout=timeout)

    def close(self):
        if self.process.poll() is None:
            self.process.stdin.close()
            try:
                self.process.wait(10)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(5)
        return self.process.stderr.read()


@pytest.mark.parametrize("mode,blocked", [("remote", True), ("all", True), ("api", True), ("local+remote", True),
                                          ("local", False), (None, False)])
def test_what_a_cut_means_for_the_relay(mode, blocked):
    bridge = H.Bridge("https://mcp.example.org/mcp", remote=True, out=open(os.devnull, "w"),
                      cut=lambda: O.http_module().egress_module().session_module().cut_effect(mode))
    problem = bridge.cut_problem()
    assert bool(problem) is blocked
    if blocked:
        assert "sandbox-ai net cut" in problem and "https://mcp.example.org/mcp" in problem


def test_a_cut_stops_the_relays_requests_and_the_lift_lets_them_through_again(provider, home):
    logged_in(provider)
    run = a_run_that_reaches(home)
    relay = Relay(provider)
    try:
        relay.send(INIT)
        assert relay.answer()["result"]["serverInfo"]["name"] == "fake-provider"
        relay.send(call(2, "before"))
        assert relay.answer()["result"]["content"][0]["text"] == "before"
        calls = len(provider.calls)
        cut(run, "remote")
        relay.send(call(3, "during"))
        answer = relay.answer()
        assert answer["id"] == 3 and "the network is cut (sandbox-ai net cut" in answer["error"]["message"], answer
        assert len(provider.calls) == calls, "nothing reached the server while cut"
        cut(run, None)
        relay.send(call(4, "after"))
        assert relay.answer()["result"]["content"][0]["text"] == "after", "the lift restores it"
    finally:
        stderr = relay.close()
    assert "the network is cut" in stderr and "the cut is lifted" in stderr


def test_a_call_on_its_way_is_ended_by_the_cut(provider, home):
    logged_in(provider)
    run = a_run_that_reaches(home)
    relay = Relay(provider)
    try:
        relay.send(INIT)
        relay.answer()
        relay.send(call(2, "hold"))
        deadline = time.monotonic() + 10
        while not provider.calls and time.monotonic() < deadline:
            time.sleep(0.05)
        assert provider.calls, "the call reached the server"
        started = time.monotonic()
        cut(run, "all")
        answer = relay.answer(timeout=10)
        assert answer["id"] == 2 and "the network is cut (sandbox-ai net cut: everything)" in \
            answer["error"]["message"], answer
        assert time.monotonic() - started < 2 * H.CUT_EVERY + 3, "ended, not waited for"
    finally:
        provider.hold.set()
        relay.close()


def test_a_cut_of_a_run_that_does_not_reach_the_server_leaves_it(provider, home):
    logged_in(provider)
    run = a_run_that_reaches(home, server="another")
    cut(run, "all")
    relay = Relay(provider)
    try:
        relay.send(INIT)
        assert relay.answer()["result"]["serverInfo"]["name"] == "fake-provider"
    finally:
        relay.close()


def test_an_sse_relay_under_the_cut_opens_no_stream_and_ends(provider, home):
    logged_in(provider, url=F.SSE_URL)
    run = a_run_that_reaches(home)
    cut(run, "remote")
    relay = Relay(provider, url=F.SSE_URL, sse=True)
    try:
        relay.send(INIT)
        answer = relay.answer()
        assert answer["id"] == 1 and "sandbox-ai net cut" in answer["error"]["message"], answer
        assert relay.process.wait(15) == 0, "the connection ends: the next one looks again"
    finally:
        relay.close()
    assert not any(method == "GET" and path.startswith("/sse") for method, _host, path, _auth in provider.requests)


def test_an_sse_stream_is_ended_by_the_cut(provider, home):
    logged_in(provider, url=F.SSE_URL)
    run = a_run_that_reaches(home)
    relay = Relay(provider, url=F.SSE_URL, sse=True)
    try:
        relay.send(INIT)
        assert relay.answer()["result"]["serverInfo"]["name"] == "fake-provider"
        relay.send(call(2, "hold"))
        deadline = time.monotonic() + 10
        while not provider.calls and time.monotonic() < deadline:
            time.sleep(0.05)
        cut(run, "remote")
        answer = relay.answer(timeout=10)
        assert answer["id"] == 2 and "sandbox-ai net cut" in answer["error"]["message"], answer
        assert relay.process.wait(15) == 0
    finally:
        provider.hold.set()
        relay.close()
