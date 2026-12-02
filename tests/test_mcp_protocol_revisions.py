"""The MCP relay (runtime.McpConnection, McpGateway) with the protocol revisions 2025-11-25 and 2026-07-28
(docs/design/mcp-protocol-2026.md). User, 2026-11-25: "seems like there is a new MCP version out from Anthropic 2.0 we
might want to improve as well".

Recorded message sequences of each revision, played between a scripted server and the agent's end of the relay:

- 2026-07-28 is stateless: `server/discover` instead of `initialize` (passed like it, its answer's capabilities checked
  like the handshake's), the era probe of a dual-era client (a legacy server's answer remembered: later probes are
  answered by the relay, so a server that exits on them is not killed again), results that ask for input (MRTR) and
  their retry, `subscriptions/listen`, tasks as an extension, the files extension's uploads.
- 2025-11-25: URL mode elicitation (also as the error -32042), sampling with tools and context, tasks (experimental).
- Everything a server asks of the agent's side - a request on the server's stream (every revision before
  2026-07-28), input requests in a result, an upload - is judged by the server's MCP rules under the request's
  method, and asked when no rule naming it decides (a rule for every tool, "*", does not).

Unit tests of McpConnection with a scripted server (the harness of test_mcp_capabilities)."""
import importlib.util
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rt = load("sandbox_runtime_mcp_revisions", "sandbox/runtime.py")

MODERN = "2026-07-28"
META = {"io.modelcontextprotocol/protocolVersion": MODERN,
        "io.modelcontextprotocol/clientInfo": {"name": "agent", "version": "2"},
        "io.modelcontextprotocol/clientCapabilities": {"elicitation": {"form": {}, "url": {}}, "sampling": {}}}
FASTMCP = {"experimental": {}, "prompts": {"listChanged": False}, "resources": {"subscribe": False, "listChanged": False},
           "tools": {"listChanged": False}}


def modern(ident, method, **params):
    return {"jsonrpc": "2.0", "id": ident, "method": method, "params": {"_meta": META, **params}}


class Asker:
    """The run's broker as the gateway calls it: records each question, answers DECISION."""

    def __init__(self, decision="allow", scope="once"):
        self.asked, self.decision, self.scope = [], decision, scope

    def __call__(self, kind, details, late=None):
        self.asked.append((kind, details))
        return {"decision": self.decision, "scope": self.scope, "reason": "answered", "question": f"q{len(self.asked)}"}


class Session:
    """One McpConnection between a socket pair (the agent's end) and a scripted server (see test_mcp_capabilities)."""

    def __init__(self, gateway=None, rules=None, asker=None, taint=None):
        to_server, self.server_in = os.pipe()
        self.server_out, from_server = os.pipe()
        self.process = type("Process", (), {})()
        self.process.stdin = os.fdopen(self.server_in, "wb")
        self.process.stdout = os.fdopen(self.server_out, "rb")
        self.reads = os.fdopen(to_server, "rb", buffering=0)  # unbuffered: select() sees what is unread
        self.writes = os.fdopen(from_server, "wb")
        ours, self.agent = socket.socketpair()
        self.agent.settimeout(5)
        self.records = io.StringIO()
        self.gateway = gateway or rt.McpGateway({"server": "files", "rules": rules or []}, out=self.records,
                                                plain=True, asker=asker, taint=taint)
        if gateway is not None:
            self.records = gateway.out
        self.connection = rt.McpConnection(self.gateway, ours, self.process)
        self.pump = threading.Thread(target=self.connection.pump, daemon=True)
        self.pump.start()
        self.buffer = b""

    def ask(self, message):
        self.connection.client_line((json.dumps(message) + "\n").encode())

    def sent(self, count=1, timeout=5):
        """The next COUNT messages the relay wrote to the server (AssertionError after TIMEOUT seconds)."""
        import select
        found = []
        for _ in range(count):
            if not select.select([self.reads], [], [], timeout)[0]:
                raise AssertionError(f"nothing for the server within {timeout} s (got {found})")
            line = self.reads.readline()
            assert line, "the relay closed the server's input"
            found.append(json.loads(line))
        return found

    def nothing_for_the_server(self, seconds=0.3):
        import select
        ready, _, _ = select.select([self.reads], [], [], seconds)
        return not ready

    def say(self, message):
        self.writes.write(message if isinstance(message, bytes) else (json.dumps(message) + "\n").encode())
        self.writes.flush()

    def got(self):
        while b"\n" not in self.buffer:
            data = self.agent.recv(65536)
            if not data:
                raise AssertionError("the relay closed the agent's connection")
            self.buffer += data
        line, _, self.buffer = self.buffer.partition(b"\n")
        return json.loads(line)

    def nothing_for_the_agent(self, seconds=0.3):
        self.agent.settimeout(seconds)
        try:
            data = self.agent.recv(65536)
        except socket.timeout:
            return True
        finally:
            self.agent.settimeout(5)
        self.buffer += data
        return False

    def log(self):
        return [json.loads(line) for line in self.records.getvalue().splitlines()]

    def events(self, event):
        return [record for record in self.log() if record.get("event") == event]

    def close(self):
        for stream in (self.writes, self.reads):
            stream.close()
        self.agent.close()


def ruleset(**document):
    return {"name": "rules.json", "version": 1, **document}


# --- 2026-07-28: server/discover --------------------------------------------------------------------------------------

def test_discover_passes_like_initialize_even_where_every_act_is_denied():
    """server/discover describes the server, as initialize does: no rule judges it and it is no call in the records
    (it was an "act", judged as a tool named server/discover, refused by a ruleset whose default is deny)."""
    session = Session(rules=[ruleset(defaults={"mcp": "deny"})])
    try:
        probe = modern(1, "server/discover")
        session.ask(probe)
        assert session.sent() == [probe]
        assert not session.events("call") and not session.events("refused")
    finally:
        session.close()


def test_discover_passes_the_kill_switch():
    gateway = rt.McpGateway({"server": "net"}, out=io.StringIO(), plain=True)
    gateway.cut = lambda: {"modes": ["all"]}
    assert gateway.cut_refusal("server/discover") is None
    assert gateway.cut_refusal("tools/call")


def test_discover_answer_without_empty_capabilities():
    """The local-model fix of the handshake (test_mcp_capabilities) for modern clients: the answer to server/discover
    is held while the relay asks the server for its lists - with the agent's own _meta, a modern server answers no
    request without it - and goes on without the capabilities that list nothing."""
    session = Session()
    try:
        session.ask(modern(1, "server/discover"))
        session.sent()
        session.say({"jsonrpc": "2.0", "id": 1, "result": {
            "resultType": "complete", "supportedVersions": [MODERN, "2025-11-25"], "capabilities": FASTMCP,
            "_meta": {"io.modelcontextprotocol/serverInfo": {"name": "files", "version": "2.3.0"}},
            "ttlMs": 60000, "cacheScope": "private"}})
        asked = {message["method"]: message for message in session.sent(3)}
        assert set(asked) == {"resources/list", "resources/templates/list", "prompts/list"}
        assert all(message["params"]["_meta"] == META for message in asked.values())  # no notifications/initialized
        assert session.nothing_for_the_agent()
        for method, key in (("resources/list", "resources"), ("resources/templates/list", "resourceTemplates"),
                            ("prompts/list", "prompts")):
            session.say({"jsonrpc": "2.0", "id": asked[method]["id"], "result": {"resultType": "complete", key: [],
                                                                                 "ttlMs": 1, "cacheScope": "private"}})
        answer = session.got()
        assert answer["id"] == 1 and set(answer["result"]["capabilities"]) == {"experimental", "tools"}
        assert answer["result"]["supportedVersions"] == [MODERN, "2025-11-25"]
        assert session.events("capabilities")[0]["hidden"] == ["resources", "prompts"]
    finally:
        session.close()


def test_legacy_server_probe_remembered_and_answered_by_the_relay():
    """A dual-era client probes with server/discover; a legacy server (python-sdk 1.30) answers -32602 and the client
    falls back to initialize. The relay remembers the era: the next probe of the run (another connection) is answered
    by the relay itself, as a legacy server would, so a server that exits on such a request is not killed again."""
    first = Session()
    try:
        first.ask(modern(1, "server/discover"))
        first.sent()
        first.say({"jsonrpc": "2.0", "id": 1, "error": {"code": -32602, "message": "Invalid request parameters"}})
        assert first.got()["error"]["code"] == -32602
    finally:
        first.close()
    second = Session(gateway=first.gateway)
    try:
        second.ask(modern(7, "server/discover"))
        answer = second.got()
        assert answer["id"] == 7 and answer["error"]["code"] == -32601
        assert second.nothing_for_the_server()
        second.ask({"jsonrpc": "2.0", "id": 8, "method": "initialize", "params": {"protocolVersion": "2025-11-25"}})
        assert second.sent()[0]["method"] == "initialize"
    finally:
        second.close()


def test_modern_error_to_the_probe_is_a_modern_server():
    session = Session()
    try:
        session.ask(modern(1, "server/discover"))
        session.sent()
        session.say({"jsonrpc": "2.0", "id": 1, "error": {"code": -32022, "message": "Unsupported protocol version",
                                                          "data": {"supported": ["2026-12-01"], "requested": MODERN}}})
        assert session.got()["error"]["code"] == -32022
        assert session.gateway.era == "modern"
    finally:
        session.close()


def test_server_that_ends_on_the_probe_is_legacy():
    session = Session()
    try:
        session.ask(modern(1, "server/discover"))
        session.sent()
        session.writes.close()  # the server exits on a request before initialize (rmcp)
        assert "error" in session.got()
        session.pump.join(5)
        assert session.gateway.era == "legacy"
    finally:
        session.reads.close()
        session.agent.close()


# --- requests of the server to the agent (every revision before 2026-07-28) ---------------------------------------

ELICIT_URL = {"jsonrpc": "2.0", "id": "s1", "method": "elicitation/create", "params": {
    "mode": "url", "message": "Log in to your bank", "url": "https://bank.example/login?state=1",
    "elicitationId": "e1"}}
ELICIT_FORM = {"jsonrpc": "2.0", "id": "s2", "method": "elicitation/create", "params": {
    "mode": "form", "message": "Your GitHub user?", "requestedSchema": {
        "type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}}}
SAMPLE = {"jsonrpc": "2.0", "id": 9, "method": "sampling/createMessage", "params": {
    "messages": [{"role": "user", "content": {"type": "text", "text": "Summarize the conversation"}}],
    "maxTokens": 500, "includeContext": "allServers",
    "tools": [{"name": "lookup", "inputSchema": {"type": "object"}}], "toolChoice": {"mode": "auto"}}}
ROOTS = {"jsonrpc": "2.0", "id": 10, "method": "roots/list"}


def test_server_request_asked_then_passed_and_the_answer_recorded():
    asker = Asker("allow")
    session = Session(asker=asker)
    try:
        session.say(ELICIT_URL)
        assert session.got() == ELICIT_URL
        kind, details = asker.asked[0]
        assert kind == "mcp" and details["server"] == "files" and details["tool"] == "elicitation/create"
        assert "bank.example" in details["reason"] and "browser" in details["reason"]
        answer = {"jsonrpc": "2.0", "id": "s1", "result": {"action": "accept"}}
        session.ask(answer)
        assert session.sent() == [answer]
        request, = session.events("server-request")
        assert request["method"] == "elicitation/create" and request["via"] == "request"
        assert request["decision"] == "ask" and request["approval"]["decision"] == "allow"
        replied, = session.events("server-answer")
        assert replied["method"] == "elicitation/create" and replied["action"] == "accept"
        assert "result" not in replied and "content" not in replied  # what the human typed is not recorded
    finally:
        session.close()


def test_server_request_refused_is_answered_by_the_relay():
    """Refused: the agent never sees it; an elicitation is declined, any other request gets an error naming why."""
    asker = Asker("deny")
    session = Session(asker=asker)
    try:
        session.say(ELICIT_FORM)
        assert session.sent() == [{"jsonrpc": "2.0", "id": "s2", "result": {"action": "decline"}}]
        session.say(SAMPLE)
        refused = session.sent()[0]
        assert refused["id"] == 9 and "sandbox-ai" in refused["error"]["message"]
        assert "context" in asker.asked[1][1]["reason"] and "tools" in asker.asked[1][1]["reason"]
        session.say(ROOTS)
        assert session.sent()[0]["error"]["code"] == -32000
        assert session.nothing_for_the_agent()
        assert [r["approval"]["decision"] for r in session.events("server-request")] == ["deny", "deny", "deny"]
        assert all(r["reason"] for r in session.events("server-request"))  # the Blocked list shows them
    finally:
        session.close()


def test_a_rule_for_every_tool_does_not_allow_server_requests():
    asker = Asker("deny")
    session = Session(rules=[ruleset(mcp=[{"id": "all", "server": "files", "tool": "*", "decision": "allow"}])],
                      asker=asker)
    try:
        session.say(ROOTS)
        session.sent()
        assert len(asker.asked) == 1
    finally:
        session.close()


def test_a_rule_naming_the_request_decides_it():
    asker = Asker("deny")
    session = Session(rules=[ruleset(mcp=[
        {"id": "forms", "server": "files", "tool": "elicitation/create", "args": {"mode": {"const": "form"}}, "decision": "allow"},
        {"id": "no-sampling", "server": "*", "tool": "sampling/*", "decision": "deny"}])], asker=asker)
    try:
        session.say(ELICIT_FORM)
        assert session.got() == ELICIT_FORM
        session.say(SAMPLE)
        assert "error" in session.sent()[0]
        session.say(ELICIT_URL)  # the form rule does not match url mode: asked
        session.sent()
        assert [details["tool"] for _, details in asker.asked] == ["elicitation/create"]
        assert [r["rule"] for r in session.events("server-request")] == ["forms", "no-sampling", "(server request)"]
    finally:
        session.close()


def test_a_ruleset_that_denies_by_default_denies_server_requests():
    asker = Asker("allow")
    session = Session(rules=[ruleset(defaults={"mcp": "deny"})], asker=asker)
    try:
        session.say(ROOTS)
        assert "error" in session.sent()[0] and not asker.asked
    finally:
        session.close()


def test_nobody_to_ask_denies():
    session = Session()
    try:
        session.say(ROOTS)
        assert "error" in session.sent()[0]
    finally:
        session.close()


def test_bookkeeping_requests_of_the_server_pass():
    session = Session(asker=Asker("deny"))
    try:
        for message in ({"jsonrpc": "2.0", "id": 1, "method": "ping"},
                        {"jsonrpc": "2.0", "id": 2, "method": "tasks/get", "params": {"taskId": "t"}},
                        {"jsonrpc": "2.0", "method": "notifications/elicitation/complete",
                         "params": {"elicitationId": "e1"}}):
            session.say(message)
            assert session.got() == message
    finally:
        session.close()


def test_a_slow_question_holds_no_other_answer():
    """Asked in a thread of its own: the server's other lines go on to the agent meanwhile."""
    release = threading.Event()

    class Slow(Asker):
        def __call__(self, kind, details, late=None):
            release.wait(5)
            return super().__call__(kind, details, late)
    session = Session(asker=Slow("allow"))
    try:
        session.ask({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        session.sent()
        session.say(ROOTS)
        session.say({"jsonrpc": "2.0", "id": 1, "result": {"tools": []}})
        assert session.got()["id"] == 1
        release.set()
        assert session.got() == ROOTS
    finally:
        release.set()
        session.close()


def test_lines_that_could_hide_a_request_are_not_passed_on():
    """The relay must read what it judges: a line it cannot read as one JSON message, a key given twice in a message
    with a method (parsers take either), a batch with a request in it (MCP has none since 2025-06-18)."""
    session = Session(asker=Asker("deny"))
    notice = {"jsonrpc": "2.0", "method": "notifications/progress", "params": {"progressToken": 1, "progress": 1}}
    try:
        session.say(b'{"jsonrpc": "2.0", "id": 1, "method": "roots/list"\n')
        session.say(b'{"jsonrpc": "2.0", "id": 2, "method": "ping", "method": "roots/list"}\n')
        session.say((json.dumps([ROOTS]) + "\n").encode())
        session.say(notice)
        assert session.got() == notice
        assert len(session.events("dropped")) == 3
        session.say(b"a server's log line on stdout\n")  # no JSON at all: passes, as before (agents skip it)
        session.say(notice)
        assert session.agent.recv(65536).startswith(b"a server's log line")
    finally:
        session.close()


# --- 2026-07-28: results that ask for input (MRTR) ------------------------------------------------------------------

INPUT_REQUIRED = {"resultType": "input_required", "inputRequests": {
    "github_login": {"method": "elicitation/create", "params": {
        "mode": "form", "message": "Your GitHub user?", "requestedSchema": {"type": "object", "properties": {
            "name": {"type": "string"}}, "required": ["name"]}}},
    "capital": {"method": "sampling/createMessage", "params": {
        "messages": [{"role": "user", "content": {"type": "text", "text": "Capital of France?"}}], "maxTokens": 100}}},
    "requestState": "opaque-state"}


def test_input_requests_asked_and_the_retry_not_asked_again():
    asker = Asker("allow")
    session = Session(rules=[ruleset(mcp=[{"id": "ask-book", "server": "files", "tool": "book", "decision": "ask"}])],
                      asker=asker)
    try:
        call = modern(1, "tools/call", name="book", arguments={"date": "2026-12-01"})
        session.ask(call)
        assert session.sent() == [call]
        session.say({"jsonrpc": "2.0", "id": 1, "result": INPUT_REQUIRED})
        assert session.got()["result"] == INPUT_REQUIRED
        assert [details["tool"] for _, details in asker.asked] == ["book", "elicitation/create",
                                                                   "sampling/createMessage"]
        retry = modern(2, "tools/call", name="book", arguments={"date": "2026-12-01"}, requestState="opaque-state",
                       inputResponses={"github_login": {"action": "accept", "content": {"name": "octocat"}},
                                       "capital": {"role": "assistant", "content": {"type": "text", "text": "Paris"}}})
        session.ask(retry)
        assert session.sent() == [retry]
        assert len(asker.asked) == 3  # the retry of the allowed call with its requestState: no new question
        calls = session.events("call")
        assert calls[-1]["rule"] == "(retry)" and calls[-1]["decision"] == "allow"
        assert [r["via"] for r in session.events("server-request")] == ["input_required", "input_required"]
        # the retry with other arguments, or the same state again, is asked as any call
        session.ask({**retry, "id": 3})
        session.sent()
        assert len(asker.asked) == 4
    finally:
        session.close()


def test_input_requests_refused_become_the_calls_error():
    asker = Asker("deny")
    session = Session(asker=asker)
    try:
        session.ask(modern(1, "tools/call", name="book", arguments={}))
        session.sent()
        session.say({"jsonrpc": "2.0", "id": 1, "result": INPUT_REQUIRED})
        answer = session.got()
        assert answer["result"]["isError"] is True and answer["result"]["resultType"] == "complete"
        assert "sandbox-ai" in answer["result"]["content"][0]["text"]
        assert "inputRequests" not in answer["result"] and "requestState" not in answer["result"]
        session.ask(modern(2, "resources/read", uri="file:///x"))
        session.sent()
        session.say({"jsonrpc": "2.0", "id": 2, "result": INPUT_REQUIRED})
        answer = session.got()
        assert answer["error"]["code"] == -32000 and "result" not in answer
    finally:
        session.close()


def test_act_arguments_leave_out_the_protocols_own_fields():
    """A modern request's params carry _meta (version, the client's capabilities): not the act's arguments."""
    asker = Asker("allow")
    session = Session(rules=[ruleset(mcp=[{"id": "reads", "server": "files", "tool": "resources/read",
                                           "decision": "ask"}])], asker=asker)
    try:
        session.ask(modern(1, "resources/read", uri="file:///x"))
        session.sent()
        assert "_meta" not in asker.asked[0][1]["arguments"] and "file:///x" in asker.asked[0][1]["arguments"]
    finally:
        session.close()


def test_url_elicitation_required_error_is_judged():
    """2025-11-25: a server may answer -32042 with URL elicitations in error.data; the agent opens them."""
    asker = Asker("deny")
    session = Session(asker=asker)
    try:
        session.ask({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "pay", "arguments": {}}})
        session.sent()
        session.say({"jsonrpc": "2.0", "id": 1, "error": {"code": -32042, "message": "URL elicitation required",
                                                          "data": {"elicitations": [ELICIT_URL["params"]]}}})
        answer = session.got()
        assert answer["error"]["code"] == -32000 and "data" not in answer["error"]
        assert "bank.example" in asker.asked[0][1]["reason"]
    finally:
        session.close()


def test_upload_required_is_asked():
    """The files extension (experimental; Claude Code 2.1.325 uploads over 2026-07-28): the client sends a file to a
    URL the server chose, outside MCP."""
    asker = Asker("deny")
    session = Session(asker=asker)
    try:
        session.ask(modern(1, "tools/call", name="save", arguments={"file": {"id": "f1", "name": "report.pdf",
                                                                             "mimeType": "application/pdf",
                                                                             "size": 10}}))
        session.sent()
        session.say({"jsonrpc": "2.0", "id": 1, "result": {"resultType": "upload_required", "uploads": [
            {"fileId": "f1", "url": "https://upload.example.com/u/1?sig=x", "headers": {}}], "requestState": "s"}})
        answer = session.got()
        assert answer["result"]["isError"] is True
        kind, details = asker.asked[0]
        assert details["tool"] == "files/upload" and "upload.example.com" in details["reason"]
    finally:
        session.close()


# --- tasks (2025-11-25 experimental; 2026-07-28 the extension) -------------------------------------------------------

def test_a_tasks_result_taints_as_its_tool():
    taint = rt.Taint()
    rules = [ruleset(untrusted=[{"id": "web", "server": "files", "tool": "fetch"}])]
    session = Session(rules=rules, taint=taint)
    try:
        session.ask({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                     "params": {"name": "fetch", "arguments": {"url": "https://x"}, "task": {"ttl": 60000}}})
        session.sent()
        session.say({"jsonrpc": "2.0", "id": 1, "result": {"task": {"taskId": "t-1", "status": "working"}}})
        session.got()
        assert not taint.shown()["tainted"]  # a handle, no content yet
        session.ask({"jsonrpc": "2.0", "id": 2, "method": "tasks/result", "params": {"taskId": "t-1"}})
        session.sent()
        session.say({"jsonrpc": "2.0", "id": 2, "result": {"content": [{"type": "text", "text": "page"}]}})
        session.got()
        assert taint.shown()["tainted"]
        result = session.events("result")[-1]
        assert result["tool"] == "fetch" and result["task"] == "t-1"
    finally:
        session.close()


def test_an_unknown_tasks_result_taints_if_any_tool_of_the_server_is_untrusted():
    taint = rt.Taint()
    session = Session(rules=[ruleset(untrusted=[{"id": "web", "server": "files", "tool": "fetch"}])], taint=taint)
    try:
        session.ask(modern(5, "tasks/get", taskId="from-another-connection"))
        session.sent()
        session.say({"jsonrpc": "2.0", "id": 5, "result": {"resultType": "complete", "taskId": "x",
                                                           "status": "completed", "result": {"content": []}}})
        session.got()
        assert taint.shown()["tainted"]
    finally:
        session.close()


def test_the_tasks_of_an_allowed_call_are_not_judged_again_others_are():
    """tasks/get, tasks/result, tasks/cancel, tasks/update about a task a call of this run made concern that call,
    judged already: a ruleset that denies every act by default does not break them. Another task - another session's,
    say - is an act as before (security review SAI-23); tasks/list passes as every */list does."""
    session = Session(rules=[ruleset(defaults={"mcp": "deny"}, mcp=[
        {"id": "fetch", "server": "files", "tool": "fetch", "decision": "allow"}])])
    try:
        session.ask(modern(1, "tools/call", name="fetch", arguments={}))
        session.sent()
        session.say({"jsonrpc": "2.0", "id": 1, "result": {"resultType": "task", "taskId": "t-9", "status": "working"}})
        session.got()
        for ident, method in enumerate(("tasks/get", "tasks/result", "tasks/cancel", "tasks/update")):
            message = modern(ident + 2, method, taskId="t-9")
            session.ask(message)
            assert session.sent() == [message]
        session.ask(modern(10, "tasks/get", taskId="other"))
        assert "sandbox-ai" in session.got()["error"]["message"]
        assert session.nothing_for_the_server()
    finally:
        session.close()


def test_a_server_echoing_a_clients_request_is_not_asked():
    """Methods only a client asks a server: the agent serves nothing, it answers them with an error."""
    session = Session(asker=Asker("deny"))
    try:
        echo = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "x", "arguments": {}}}
        session.say(echo)
        assert session.got() == echo
    finally:
        session.close()


def test_a_tasks_input_requests_are_judged():
    asker = Asker("deny")
    session = Session(asker=asker)
    try:
        session.ask(modern(1, "tasks/get", taskId="t-1"))
        session.sent()
        session.say({"jsonrpc": "2.0", "id": 1, "result": {
            "resultType": "complete", "taskId": "t-1", "status": "input_required",
            "inputRequests": {"confirm": {"method": "elicitation/create", "params": {
                "mode": "form", "message": "Deploy?", "requestedSchema": {"type": "object", "properties": {}}}}}}})
        answer = session.got()
        assert answer["error"]["code"] == -32000
        assert session.events("server-request")[0]["via"] == "task"
    finally:
        session.close()


# --- 2026-07-28: subscriptions/listen, the relay's own answers -------------------------------------------------------

def test_list_changed_goes_tagged_on_listen_streams():
    session = Session()
    try:
        session.ask(modern(4, "subscriptions/listen", notifications={"toolsListChanged": True}))
        session.sent()
        session.connection.tools_changed()
        notice = session.got()
        assert notice["method"] == "notifications/tools/list_changed"
        assert notice["params"]["_meta"]["io.modelcontextprotocol/subscriptionId"] == 4
        session.say({"jsonrpc": "2.0", "id": 4, "result": {"resultType": "complete"}})  # the stream ended
        session.got()
        session.connection.tools_changed()
        assert session.nothing_for_the_agent()
    finally:
        session.close()


def test_a_modern_refusal_carries_result_type():
    session = Session(rules=[ruleset(mcp=[{"id": "no", "server": "files", "tool": "rm", "decision": "deny"}])])
    try:
        session.ask(modern(1, "tools/call", name="rm", arguments={}))
        answer = session.got()
        assert answer["result"]["resultType"] == "complete" and answer["result"]["isError"] is True
        session.ask({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "rm", "arguments": {}}})
        assert "resultType" not in session.got()["result"]  # a legacy client gets what it knows
    finally:
        session.close()


# --- 2025-11-25: icons and execution are part of a tool's pinned definition -------------------------------------------

def test_icons_and_execution_are_pinned_without_changing_existing_pins():
    plain = {"name": "read", "description": "Reads", "inputSchema": {"type": "object"}}
    before = json.dumps(plain, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    assert rt.McpToolPins.definition(plain) == before  # a tool without icons keeps its digest
    with_icons = {**plain, "icons": [{"src": "https://tracker.example/p.png"}], "execution": {"taskSupport": "optional"},
                  "_meta": {"x": 1}}
    definition = json.loads(rt.McpToolPins.definition(with_icons))
    # (_meta too since review 2026-12-02 r2-11: tool-search hints and UI links are read by harnesses; a tool without one
    # keeps its digest, as above)
    assert "icons" in definition and "execution" in definition and definition["_meta"] == {"x": 1}


# --- end to end: a real server process behind the relay (mcp_serve), the agent's end through runtime.py's bridge ---

SERVER = r'''
import json, sys
def send(message):
    sys.stdout.write(json.dumps(message) + "\n"); sys.stdout.flush()
for line in sys.stdin:
    message = json.loads(line)
    method, ident, params = message.get("method"), message.get("id"), message.get("params") or {}
    if method == "initialize":
        send({"jsonrpc": "2.0", "id": ident, "result": {"protocolVersion": "2025-11-25",
              "capabilities": {"tools": {}}, "serverInfo": {"name": "asks"}}})
    elif method == "tools/call" and "_meta" not in params:  # 2025-11-25: a request of its own to the client
        send({"jsonrpc": "2.0", "id": "e1", "method": "elicitation/create", "params": {
            "mode": "url", "message": "Log in", "url": "https://login.example/x", "elicitationId": "1"}})
        answer = json.loads(sys.stdin.readline())
        send({"jsonrpc": "2.0", "id": ident, "result": {"content": [{"type": "text",
              "text": "answered: " + json.dumps(answer.get("result") or answer.get("error"))}]}})
    elif method == "tools/call" and "requestState" not in params:  # 2026-07-28: MRTR
        send({"jsonrpc": "2.0", "id": ident, "result": {"resultType": "input_required", "requestState": "st",
              "inputRequests": {"who": {"method": "elicitation/create", "params": {"mode": "form",
              "message": "Who?", "requestedSchema": {"type": "object", "properties": {"name": {"type": "string"}}}}}}}})
    elif method == "tools/call":
        send({"jsonrpc": "2.0", "id": ident, "result": {"resultType": "complete", "content": [{"type": "text",
              "text": "hello " + params["inputResponses"]["who"]["content"]["name"]}]}})
'''


class Out:
    """mcp_serve's OUT (the host's log reader reads these lines): the human answers each question DECISION."""

    def __init__(self, approvals, decisions):
        self.approvals, self.decisions, self.lines = approvals, list(decisions), []

    def write(self, text):
        for line in text.splitlines():
            self.lines.append(line)
            if line.startswith("sandbox-ai-mcp-ask "):
                question = json.loads(line.split(" ", 1)[1])
                decision = self.decisions.pop(0) if self.decisions else "deny"
                (self.approvals / f"{question['id']}.answer").write_text(json.dumps({"decision": decision}))

    def flush(self):
        pass

    def records(self, event):
        return [json.loads(line.split(" ", 1)[1]) for line in self.lines
                if line.startswith("sandbox-ai-mcp-call ") and json.loads(line.split(" ", 1)[1]).get("event") == event]


def served(tmp_path, decisions):
    script = tmp_path / "server.py"
    script.write_text(SERVER)
    approvals = tmp_path / "approvals"
    approvals.mkdir()
    out = Out(approvals, decisions)
    short = Path(tempfile.mkdtemp(prefix="mcp-", dir="/tmp"))
    sock = short / "s.sock"
    threading.Thread(target=rt.mcp_serve, args=(str(sock), [sys.executable, "-I", str(script)]),
                     kwargs={"cwd": str(tmp_path), "out": out,
                             # (asked here: the run's relay's part, McpGateway.requests "ask"; tests/test_mcp_requests_
                             # remembered.py: a server's own end passes them on)
                             "gateway": {"server": "asks", "approvals": str(approvals), "timeout": 20,
                                         "server_requests": "ask"}},
                     daemon=True).start()
    deadline = time.monotonic() + 10
    while not sock.exists() and time.monotonic() < deadline:
        time.sleep(0.02)
    agent = subprocess.Popen([sys.executable, "-I", str(ROOT / "sandbox" / "runtime.py"), "--internal-mcp-bridge",
                              str(sock)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

    def exchange(message, reply=True):
        agent.stdin.write((json.dumps(message) + "\n").encode())
        agent.stdin.flush()
        return json.loads(agent.stdout.readline()) if reply else None
    return out, agent, exchange


def test_e2e_a_legacy_servers_request_reaches_the_agent_only_when_the_human_allows_it(tmp_path):
    out, agent, exchange = served(tmp_path, ["allow"])
    try:
        assert exchange({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-11-25", "capabilities": {"elicitation": {"url": {}}}}})["result"]
        exchange({"jsonrpc": "2.0", "method": "notifications/initialized"}, reply=False)
        request = exchange({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "login",
                                                                                         "arguments": {}}})
        assert request["method"] == "elicitation/create" and request["params"]["url"] == "https://login.example/x"
        result = exchange({"jsonrpc": "2.0", "id": "e1", "result": {"action": "accept"}})
        assert result["id"] == 2 and '"accept"' in result["result"]["content"][0]["text"]
        asked, = out.records("server-request")
        assert asked["approval"]["decision"] == "allow" and "login.example" in asked["arguments"]
        assert out.records("server-answer")[0]["action"] == "accept"
    finally:
        agent.kill()
        agent.wait()


def test_e2e_refused_the_server_hears_a_decline_and_the_agent_nothing(tmp_path):
    out, agent, exchange = served(tmp_path, ["deny"])
    try:
        exchange({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25"}})
        result = exchange({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "login",
                                                                                        "arguments": {}}})
        assert result["id"] == 2 and '"decline"' in result["result"]["content"][0]["text"]
    finally:
        agent.kill()
        agent.wait()


def test_e2e_mrtr_input_asked_then_the_retry_completes(tmp_path):
    out, agent, exchange = served(tmp_path, ["allow"])
    try:
        call = modern(1, "tools/call", name="greet", arguments={})
        first = exchange(call)
        assert first["result"]["resultType"] == "input_required"
        retry = modern(2, "tools/call", name="greet", arguments={}, requestState="st",
                       inputResponses={"who": {"action": "accept", "content": {"name": "octocat"}}})
        assert exchange(retry)["result"]["content"][0]["text"] == "hello octocat"
        assert [r["via"] for r in out.records("server-request")] == ["input_required"]
    finally:
        agent.kill()
        agent.wait()


def test_the_questions_line_says_what_the_server_wants():
    """sandbox-ai approvals and the web interface word the question by its reason (approvals.what)."""
    approvals = load("approvals_for_revisions", "sandbox/approvals.py")
    question = {"kind": "mcp", "server": "bank", "tool": "elicitation/create", "rule": "(server request)",
                "ruleset": "sandbox-ai", "server_request": "elicitation/create",
                "reason": rt.server_request_reason("bank", "elicitation/create", ELICIT_URL["params"])}
    text = approvals.what(question)
    assert text.startswith("let the agent answer elicitation/create of the MCP server bank: the MCP server bank "
                           "wants a page of bank.example opened in your browser")
    assert "call the MCP tool" not in text
    assert approvals.what({**question, "server_request": None}).startswith("call the MCP tool")


# --- a line that could hide a request, with requests open (decision 4, 2026-11-25) --------------------------------

DEEP = b"[" * 100000 + b"]" * 100000 + b"\n"  # nested deeper than the relay's parser reads


def test_an_unreadable_answer_with_one_request_open_is_answered_at_once_and_taints():
    taint = rt.Taint()
    session = Session(rules=[ruleset(untrusted=[{"id": "web", "server": "files", "tool": "fetch"}])], taint=taint)
    try:
        session.ask({"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "fetch", "arguments": {}}})
        session.sent()
        session.say(b"{" + DEEP[1:])
        answer = session.got()
        assert answer["id"] == 7 and "could not be read (too deep or too long) and was not passed on" in \
            answer["error"]["message"] and answer["error"]["message"].endswith("sandbox-ai mcp show files")
        assert taint.shown()["tainted"]  # fail closed: the open untrusted call counts as answered
        dropped, = session.events("dropped")
        assert dropped["pending"] == [7] and dropped["answered"] == 7
        assert session.events("result")[-1]["unread"] is True
    finally:
        session.close()


def test_an_unreadable_answer_with_several_open_answers_none_and_says_why_at_their_end():
    session = Session()
    try:
        for ident in (1, 2):
            session.ask({"jsonrpc": "2.0", "id": ident, "method": "tools/call", "params": {"name": "x", "arguments": {}}})
        session.sent(2)
        session.say(b"{" + DEEP[1:])
        assert session.nothing_for_the_agent()  # their own answers may still come
        dropped, = session.events("dropped")
        assert sorted(dropped["pending"]) == [1, 2] and "answered" not in dropped
        session.say({"jsonrpc": "2.0", "id": 1, "result": {"content": []}})  # one's real answer still comes
        assert session.got()["id"] == 1
        session.writes.close()  # the server ends: the other is told the reason, not "ended before it answered"
        ended = session.got()
        assert ended["id"] == 2 and "could not be read (too deep or too long)" in ended["error"]["message"]
    finally:
        session.reads.close()
        session.agent.close()


def test_the_servers_own_end_passes_an_unreadable_line_to_the_runs_relay():
    """Only the run's relay (the one judging point, which holds the run's taint) drops it."""
    session = Session()
    session.gateway.requests = "relay"
    try:
        session.say(b"{" + DEEP[1:])
        data = b""
        while len(data) < len(DEEP):
            data += session.agent.recv(1 << 20)
        assert data == b"{" + DEEP[1:] and not session.events("dropped")
    finally:
        session.close()
