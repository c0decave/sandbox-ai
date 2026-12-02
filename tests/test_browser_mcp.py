"""The agent's MCP server for the sandbox's Firefox and Tor Browser (sandbox/browser_mcp.py): its WebSocket client,
its WebDriver BiDi session and its tools, against a fake BiDi endpoint (a real WebSocket server on the loopback that
answers as Firefox's Remote Agent does: the messages were recorded from Tor Browser 16.0.1 / Firefox ESR 153.7 on
2026-11-29), and the process as a harness starts it (python3 -I browser_mcp.py, stdio).

What only a real browser proves: test_a_real_browser_end_to_end, with SANDBOX_AI_TEST_FIREFOX naming a Firefox or Tor
Browser binary (firefox.real of Tor Browser's folder works headless) - skipped without one."""
import base64
import hashlib
import http.server
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import struct
import subprocess
import sys
import threading
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / "sandbox" / "browser_mcp.py"
spec = importlib.util.spec_from_file_location("browser_mcp_for_tests", SERVER)
bm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bm)
GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


# --- a fake WebDriver BiDi endpoint ---------------------------------------------------------------------------------

def read_exact(conn, count):
    data = b""
    while len(data) < count:
        chunk = conn.recv(count - len(data))
        if not chunk:
            raise ConnectionError
        data += chunk
    return data


def read_frame(conn):
    """(opcode, payload) of one client frame (masked, as RFC 6455 wants from a client)."""
    first, second = read_exact(conn, 2)
    assert second & 0x80, "a client's frame is masked"
    length = second & 0x7F
    if length == 126:
        length = struct.unpack("!H", read_exact(conn, 2))[0]
    elif length == 127:
        length = struct.unpack("!Q", read_exact(conn, 8))[0]
    mask = read_exact(conn, 4)
    payload = bytes(b ^ mask[i % 4] for i, b in enumerate(read_exact(conn, length)))
    return first & 0x0F, payload


def frame(payload, opcode=0x1, fin=True):
    head = bytes([(0x80 if fin else 0) | opcode])
    size = len(payload)
    if size < 126:
        head += bytes([size])
    elif size < 1 << 16:
        head += bytes([126]) + struct.pack("!H", size)
    else:
        head += bytes([127]) + struct.pack("!Q", size)
    return head + payload


class FakeBidi:
    """Firefox's Remote Agent as far as the tests need it: a WebSocket at /session, one session at a time (kept when
    the connection closes, as Firefox keeps it), the commands answered by ANSWER(method, params) - a result, or
    ("error", name, message) - and every command recorded."""

    def __init__(self, answer=None):
        self.answer = answer or (lambda method, params: {})
        self.commands, self.headers, self.session, self.pongs = [], [], None, []
        self.before = []  # raw frames sent before the next answer (events, pings)
        self.fragments = 0  # the next answer in this many frames
        self.listener = socket.socket()
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen(8)
        self.port = self.listener.getsockname()[1]
        self.endpoint = f"ws://127.0.0.1:{self.port}/session"
        threading.Thread(target=self.accept, daemon=True).start()

    def methods(self):
        return [method for method, _ in self.commands]

    def accept(self):
        while True:
            try:
                conn, _ = self.listener.accept()
            except OSError:
                return
            threading.Thread(target=self.serve, args=(conn,), daemon=True).start()

    def serve(self, conn):
        with conn:
            head = b""
            while b"\r\n\r\n" not in head:
                head += conn.recv(4096)
            lines = head.decode().split("\r\n")
            self.headers.append(lines)
            key = [line.split(":", 1)[1].strip() for line in lines if line.lower().startswith("sec-websocket-key")]
            if not lines[0].startswith("GET /session ") or not key:
                conn.sendall(b"HTTP/1.1 404 Not Found\r\nconnection: close\r\n\r\n")
                return
            accept = base64.b64encode(hashlib.sha1((key[0] + GUID).encode()).digest()).decode()
            conn.sendall(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                          f"Sec-WebSocket-Accept: {accept}\r\n\r\n").encode())
            while True:
                try:
                    opcode, payload = read_frame(conn)
                except (ConnectionError, OSError):
                    return
                if opcode == 0x8:
                    conn.sendall(frame(payload[:2], 0x8))
                    return
                if opcode == 0xA:
                    self.pongs.append(payload)
                    continue
                message = json.loads(payload)
                method, params = message["method"], message.get("params") or {}
                self.commands.append((method, params))
                if method == "session.new":
                    if self.session:
                        found = ("error", "session not created", "Maximum number of active sessions")
                    else:
                        self.session = "s-1"
                        found = {"sessionId": "s-1", "capabilities": {"browserName": "firefox"}}
                elif method == "session.end":
                    self.session, found = None, {}
                else:
                    found = self.answer(method, params)
                for raw in self.before:
                    conn.sendall(raw)
                self.before = []
                if isinstance(found, tuple):
                    reply = {"type": "error", "id": message["id"], "error": found[1], "message": found[2]}
                else:
                    reply = {"type": "success", "id": message["id"], "result": found}
                data = json.dumps(reply).encode()
                if self.fragments:  # (the answer in N frames: a first, continuations, the last with FIN)
                    step = len(data) // self.fragments + 1
                    parts = [data[index:index + step] for index in range(0, len(data), step)]
                    self.fragments = 0
                    conn.sendall(b"".join(frame(part, 0x1 if index == 0 else 0x0, fin=index == len(parts) - 1)
                                          for index, part in enumerate(parts)))
                else:
                    conn.sendall(frame(data))

    def close(self):
        self.listener.close()


def tree(*urls):
    return {"contexts": [{"context": f"c{index}", "url": url, "children": None, "parent": None}
                         for index, url in enumerate(urls)]}


SNAPSHOT_RESULT = {"type": "success", "result": {"type": "object", "value": [
    ["text", {"type": "string", "value": '- page "T" at http://x/\n  - button "Go" [ref=e1]\n  - textbox [ref=e2]'}],
    ["nodes", {"type": "array", "value": [{"type": "node", "sharedId": "n-go", "value": {"nodeType": 1}},
                                          {"type": "node", "sharedId": "n-box", "value": {"nodeType": 1}}]}]]}}


def page_answer(method, params):
    """A page with a button and a text box (the snapshot), one tab."""
    if method == "browsingContext.getTree":
        return tree("http://x/")
    if method == "script.callFunction":
        declaration = params["functionDeclaration"]
        if declaration == bm.SNAPSHOT_JS:
            return SNAPSHOT_RESULT
        if "readyState" in declaration:
            return {"type": "success", "result": {"type": "string", "value": "complete"}}
        if declaration == bm.SCROLL_JS:
            return {"type": "success", "result": {"type": "number", "value": 1}}
        if declaration == bm.FOCUS_JS:
            return {"type": "success", "result": {"type": "string", "value": "selected"}}
        if declaration == bm.TEXT_JS:
            return {"type": "success", "result": {"type": "string", "value": "Hello there"}}
        return {"type": "success", "result": {"type": "object", "value": [
            ["a", {"type": "number", "value": 1}], ["b", {"type": "array", "value": [{"type": "null"}]}]]}}
    if method == "browsingContext.navigate":
        return {"navigation": "nav-1", "url": params["url"]}
    if method == "browsingContext.captureScreenshot":
        return {"data": base64.b64encode(b"\x89PNG fake").decode()}
    return {}


@pytest.fixture
def fake():
    made = FakeBidi(page_answer)
    yield made
    made.close()


@pytest.fixture
def browser(fake):
    found = bm.Browser(bm.Bidi(fake.endpoint), sleep=lambda seconds: None)
    yield found
    found.bidi.end()


# --- the WebSocket client ------------------------------------------------------------------------------------------

def test_the_handshake_sends_no_origin_and_the_loopbacks_host(fake, browser):
    """The Remote Agent refuses a WebSocket with an Origin header (a page's) and a Host it does not know: the client
    sends neither (Tor Browser 16.0.1 answered 400 to both, 2026-11-29)."""
    browser.call("browser_snapshot", {})
    lines = fake.headers[0]
    assert lines[0] == "GET /session HTTP/1.1"
    assert f"Host: 127.0.0.1:{fake.port}" in lines
    assert not any(line.lower().startswith("origin") for line in lines)


def test_frames_large_fragmented_pinged_and_masked(fake, browser):
    """A message of the browser in fragments, a ping on the way (answered with its payload), a payload above 64 KiB
    in both directions."""
    big = "x" * 70000

    def answer(method, params):
        if method == "script.callFunction" and params["functionDeclaration"].startswith("() => 'x"):
            fake.before = [frame(b"p1", 0x9)]
            fake.fragments = 3
            return {"type": "success", "result": {"type": "string", "value": big}}
        return page_answer(method, params)
    fake.answer = answer
    found = browser.call("browser_evaluate", {"function": "() => '" + big + "'"})
    assert found[0]["text"] == json.dumps(big)
    # (the pong reaches the fake browser's thread after the answer was read: waited for, as a loaded machine took
    # longer than the assert - the full run of 2026-11-29 saw it empty once)
    deadline = time.monotonic() + 10
    while fake.pongs != [b"p1"] and time.monotonic() < deadline:
        time.sleep(0.01)
    assert fake.pongs == [b"p1"]
    assert fake.commands[-1][1]["functionDeclaration"].endswith(big + "'")


def test_masking_is_its_own_inverse():
    mask = b"\x01\x02\x03\x04"
    assert bm.masked(bm.masked(b"hello world", mask), mask) == b"hello world"
    assert bm.masked(b"", mask) == b""


def test_a_port_where_nothing_listens_is_said_and_tried_again():
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    port = listener.getsockname()[1]
    listener.close()
    browser = bm.Browser(bm.Bidi(f"ws://127.0.0.1:{port}/session"))
    with pytest.raises(bm.BrowserError, match="does not answer .* try again in a moment"):
        browser.call("browser_snapshot", {})


def test_an_endpoint_that_is_no_websocket_is_said(fake):
    browser = bm.Browser(bm.Bidi(fake.endpoint.replace("/session", "/json")))
    with pytest.raises(bm.BrowserError, match="no WebDriver BiDi endpoint"):
        browser.call("browser_snapshot", {})


# --- the session -------------------------------------------------------------------------------------------------

def test_one_session_opened_at_the_first_call_and_ended_at_the_end(fake, browser):
    browser.call("browser_snapshot", {})
    browser.call("browser_snapshot", {})
    assert fake.methods()[:2] == ["session.new", "session.subscribe"]
    assert fake.methods().count("session.new") == 1
    assert set(fake.commands[1][1]["events"]) == {"log.entryAdded", "browsingContext.userPromptOpened",
                                                  "browsingContext.userPromptClosed"}
    browser.bidi.end()
    assert fake.methods()[-1] == "session.end" and fake.session is None


def test_a_session_held_elsewhere_is_said_with_the_way_out(fake):
    """Firefox allows one BiDi session and keeps one whose client ended without ending it (Tor Browser 16.0.1,
    2026-11-29): the refusal says who may hold it and what frees it."""
    fake.session = "held"
    browser = bm.Browser(bm.Bidi(fake.endpoint))
    with pytest.raises(bm.BrowserError, match="session already .* closing its window starts it again"):
        browser.call("browser_snapshot", {})


def test_the_browser_started_again_gives_a_new_session_and_forgets_the_refs(fake, browser):
    browser.call("browser_snapshot", {})
    assert browser.refs == {"e1": "n-go", "e2": "n-box"}
    browser.bidi.socket.sock.close()  # (the browser ended: its window was closed)
    fake.session = None
    with pytest.raises(bm.BrowserError):
        browser.call("browser_click", {"ref": "e1"})
    with pytest.raises(bm.BrowserError, match="no element 'e1'"):
        browser.call("browser_click", {"ref": "e1"})
    assert fake.methods().count("session.new") == 2


def test_console_messages_and_dialogs_are_kept_from_the_events(fake, browser):
    def event(method, params):
        return frame(json.dumps({"type": "event", "method": method, "params": params}).encode())
    browser.call("browser_snapshot", {})
    fake.before = [event("log.entryAdded", {"level": "error", "text": "it broke", "source": {"context": "c0"}}),
                   event("browsingContext.userPromptOpened", {"context": "c0", "type": "alert", "message": "Hi",
                                                              "handler": "ignore"})]
    text = browser.call("browser_snapshot", {})[0]["text"]
    assert "A alert is open: 'Hi' - answer it with browser_handle_dialog" in text
    assert browser.call("browser_console_messages", {})[0]["text"] == "[error] it broke"
    assert browser.call("browser_console_messages", {})[0]["text"] == "no console messages"
    browser.call("browser_handle_dialog", {"accept": True, "promptText": "yes"})
    assert fake.commands[-1] == ("browsingContext.handleUserPrompt", {"context": "c0", "accept": True,
                                                                      "userText": "yes"})


# --- the tools ---------------------------------------------------------------------------------------------------

def test_navigate_waits_for_the_page_and_answers_its_snapshot(fake, browser):
    text = browser.call("browser_navigate", {"url": "example.org"})[0]["text"]
    assert ("browsingContext.navigate", {"context": "c0", "url": "https://example.org", "wait": "complete"}) \
        in fake.commands
    assert text.startswith("Opened https://example.org") and "[ref=e1]" in text


def test_the_snapshot_runs_in_a_realm_of_its_own(fake, browser):
    """The page's scripts can neither see nor change what the snapshot uses: it runs in the sandbox realm."""
    browser.call("browser_snapshot", {})
    call = [params for method, params in fake.commands if method == "script.callFunction"][0]
    assert call["target"] == {"context": "c0", "sandbox": bm.SANDBOX}
    assert call["serializationOptions"]["maxDomDepth"] == 0


def test_click_is_a_pointer_click_on_the_element(fake, browser):
    browser.call("browser_snapshot", {})
    text = browser.call("browser_click", {"ref": "e1", "element": "Go button"})[0]["text"]
    assert text.startswith("Clicked e1 (Go button)")
    actions = [params for method, params in fake.commands if method == "input.performActions"][0]
    pointer = actions["actions"][0]
    assert pointer["type"] == "pointer" and pointer["parameters"] == {"pointerType": "mouse"}
    assert pointer["actions"][0]["origin"] == {"type": "element", "element": {"sharedId": "n-go"}}
    assert [step["type"] for step in pointer["actions"]] == ["pointerMove", "pointerDown", "pointerUp"]
    assert "input.releaseActions" in fake.methods()
    browser.call("browser_click", {"ref": "e1", "doubleClick": True, "button": "right"})
    pointer = [params for method, params in fake.commands if method == "input.performActions"][-1]["actions"][0]
    assert [step.get("button") for step in pointer["actions"][1:]] == [2, 2, 2, 2]


def test_a_ref_not_in_the_last_snapshot_is_refused(browser):
    with pytest.raises(bm.BrowserError, match="take a browser_snapshot first"):
        browser.call("browser_click", {"ref": "e1"})


def test_type_replaces_the_text_by_key_presses_and_submits(fake, browser):
    browser.call("browser_snapshot", {})
    browser.call("browser_type", {"ref": "e2", "text": "hi\n", "submit": True})
    keys = [params for method, params in fake.commands if method == "input.performActions"][-1]["actions"][0]
    values = [action["value"] for action in keys["actions"] if action["type"] == "keyDown"]
    assert values == ["h", "i", "", ""]  # (a newline is Enter; submit is one more)
    browser.call("browser_type", {"ref": "e2", "text": ""})
    keys = [params for method, params in fake.commands if method == "input.performActions"][-1]["actions"][0]
    assert [action["value"] for action in keys["actions"]] == ["", ""]  # (emptied: Backspace)


def test_press_key_takes_chords():
    assert bm.chord_actions("Enter") == [{"type": "keyDown", "value": ""}, {"type": "keyUp", "value": ""}]
    assert bm.chord_actions("Control+Shift+K") == [
        {"type": "keyDown", "value": ""}, {"type": "keyDown", "value": ""},
        {"type": "keyDown", "value": "K"}, {"type": "keyUp", "value": "K"},
        {"type": "keyUp", "value": ""}, {"type": "keyUp", "value": ""}]
    assert bm.chord_actions("Control++")[1] == {"type": "keyDown", "value": "+"}
    assert bm.chord_actions("F5")[0]["value"] == ""
    with pytest.raises(bm.BrowserError, match="no such key"):
        bm.chord_actions("Hyper")


def test_screenshot_is_an_image(fake, browser):
    content = browser.call("browser_take_screenshot", {"fullPage": True})
    assert content[0]["type"] == "image" and content[0]["mimeType"] == "image/png"
    assert base64.b64decode(content[0]["data"]) == b"\x89PNG fake"
    assert fake.commands[-1] == ("browsingContext.captureScreenshot", {"context": "c0", "origin": "document"})


def test_evaluate_runs_in_the_page_and_answers_json(fake, browser):
    text = browser.call("browser_evaluate", {"function": "() => ({a: 1, b: [null]})"})[0]["text"]
    assert json.loads(text) == {"a": 1, "b": [None]}
    call = [params for method, params in fake.commands if method == "script.callFunction"][-1]
    assert "sandbox" not in call["target"] and call["awaitPromise"] is True  # (the page's own realm)


def test_remote_values_become_plain_data():
    assert bm.plain({"type": "number", "value": "NaN"}) == "NaN"
    assert bm.plain({"type": "map", "value": [[{"type": "number", "value": 1}, {"type": "string", "value": "x"}]]}) \
        == {"1": "x"}
    assert bm.plain({"type": "node", "value": {"localName": "div"}}) == "<div>"
    assert bm.plain({"type": "regexp", "value": {"pattern": "a+", "flags": "g"}}) == "/a+/g"
    assert bm.plain({"type": "window"}) == "[window]"


def test_a_failing_script_is_the_tools_error(fake):
    def answer(method, params):
        if method == "script.callFunction":
            return {"type": "exception", "exceptionDetails": {"text": "Error: boom"}}
        return page_answer(method, params)
    fake.answer = answer
    reply = bm.handle(bm.Browser(bm.Bidi(fake.endpoint)), {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                                         "params": {"name": "browser_evaluate",
                                                                    "arguments": {"function": "() => x"}}})
    assert reply["result"]["isError"] is True and "Error: boom" in reply["result"]["content"][0]["text"]


def test_tabs(fake, browser):
    tabs = {"list": ["http://a/", "http://b/"]}

    def answer(method, params):
        if method == "browsingContext.getTree":
            return tree(*tabs["list"])
        if method == "browsingContext.create":
            tabs["list"].append("about:blank")
            return {"context": f"c{len(tabs['list']) - 1}"}
        return page_answer(method, params)
    fake.answer = answer
    assert browser.call("browser_tabs", {"action": "list"})[0]["text"] == "0: http://a/ (current)\n1: http://b/"
    browser.call("browser_tabs", {"action": "select", "index": 1})
    assert fake.commands[-1] == ("browsingContext.activate", {"context": "c1"}) and browser.context == "c1"
    browser.call("browser_tabs", {"action": "new"})
    assert browser.context == "c2"
    browser.call("browser_tabs", {"action": "close", "index": 0})
    assert fake.commands[-1] == ("browsingContext.close", {"context": "c0"})
    with pytest.raises(bm.BrowserError, match="index is one of the tabs"):
        browser.call("browser_tabs", {"action": "select", "index": 9})


def test_wait_for_text_and_time(fake, browser):
    slept = []
    browser.sleep = slept.append
    assert "is on the page" in browser.call("browser_wait_for", {"text": "Hello"})[0]["text"]
    assert browser.call("browser_wait_for", {"time": 2})[0]["text"] == "Waited 2 seconds" and slept[-1] == 2.0
    with pytest.raises(bm.BrowserError, match="0 to 60"):
        browser.call("browser_wait_for", {"time": 600})


def test_unknown_tools_and_arguments_are_errors(browser):
    with pytest.raises(bm.BrowserError, match="no such tool"):
        browser.call("browser_install", {})
    with pytest.raises(bm.BrowserError, match="browser_navigate"):
        browser.call("browser_navigate", {"url": "x", "nonsense": 1})


def test_the_tools_are_the_playwright_servers_names():
    """The agent knows them from the Playwright MCP server it gets for Chromium."""
    assert {"browser_navigate", "browser_navigate_back", "browser_snapshot", "browser_click", "browser_type",
            "browser_press_key", "browser_take_screenshot", "browser_evaluate", "browser_tabs", "browser_wait_for",
            "browser_select_option", "browser_hover", "browser_console_messages",
            "browser_handle_dialog"} == bm.TOOL_NAMES
    for item in bm.TOOLS:
        assert item["inputSchema"]["type"] == "object" and item["description"]


# --- the process, as a harness starts it ---------------------------------------------------------------------------

def rpc(ident, method, params=None):
    return json.dumps({"jsonrpc": "2.0", "id": ident, "method": method, "params": params or {}}) + "\n"


def test_the_process_serves_stdio_and_ends_its_session_when_its_input_ends(fake):
    done = subprocess.run([sys.executable, "-I", str(SERVER), "--endpoint", fake.endpoint],
                          input=rpc(1, "initialize", {"protocolVersion": "2025-06-18"}) + rpc(2, "tools/list") +
                          rpc(3, "tools/call", {"name": "browser_snapshot", "arguments": {}}),
                          capture_output=True, text=True, timeout=60)
    answers = {answer["id"]: answer for answer in map(json.loads, done.stdout.splitlines())}
    assert answers[1]["result"]["serverInfo"]["name"] == "sandbox-ai-browser"
    assert len(answers[2]["result"]["tools"]) == len(bm.TOOLS)
    assert "[ref=e1]" in answers[3]["result"]["content"][0]["text"]
    assert done.returncode == 0 and fake.methods()[-1] == "session.end" and fake.session is None


def test_the_process_ends_its_session_on_sigterm(fake):
    """A harness that stops its servers with SIGTERM: Firefox would keep the session (and refuse the next one)."""
    process = subprocess.Popen([sys.executable, "-I", str(SERVER), "--endpoint", fake.endpoint],
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    try:
        process.stdin.write(rpc(1, "tools/call", {"name": "browser_snapshot", "arguments": {}}))
        process.stdin.flush()
        assert json.loads(process.stdout.readline())["result"]["isError"] is False
        process.send_signal(signal.SIGTERM)
        assert process.wait(timeout=30) == 128 + signal.SIGTERM
    finally:
        process.kill()
    assert fake.methods()[-1] == "session.end" and fake.session is None


def test_call_from_a_shell(fake, tmp_path):
    done = subprocess.run([sys.executable, "-I", str(SERVER), "--endpoint", fake.endpoint, "--call",
                           "browser_take_screenshot", "{}", "--out", str(tmp_path / "s.png")],
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    assert (tmp_path / "s.png").read_bytes() == b"\x89PNG fake" and "s.png" in done.stdout
    assert fake.session is None  # (a session of its own, ended)
    fake.session = "held"
    refused = subprocess.run([sys.executable, "-I", str(SERVER), "--endpoint", fake.endpoint, "--call",
                              "browser_snapshot"], capture_output=True, text=True, timeout=60)
    assert refused.returncode == 1 and "session already" in refused.stderr


# --- a real browser (opt-in) ---------------------------------------------------------------------------------------

REAL = os.environ.get("SANDBOX_AI_TEST_FIREFOX")


@pytest.mark.skipif(not REAL, reason="SANDBOX_AI_TEST_FIREFOX names no Firefox or Tor Browser binary")
def test_a_real_browser_end_to_end(tmp_path):
    """Firefox ESR or Tor Browser headless, with its Remote Agent as browser_runtime starts it, a page of the
    loopback: navigate, type, click, select, evaluate (navigator.webdriver is true), screenshot; system access
    refused; the session ended when the server's input ends."""
    site = tmp_path / "site"
    site.mkdir()
    (site / "index.html").write_text("<title>T</title><h1>Hello</h1><input id=q><button onclick=\"document.title="
                                     "document.getElementById('q').value\">Go</button>")
    handler = lambda *args: http.server.SimpleHTTPRequestHandler(*args, directory=str(site))  # noqa: E731
    web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=web.serve_forever, daemon=True).start()
    probe = socket.socket()
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()
    profile = tmp_path / "profile"
    profile.mkdir()
    (profile / "user.js").write_text('user_pref("network.proxy.type", 0);\n'
                                     'user_pref("network.proxy.allow_hijacking_localhost", false);\n'
                                     'user_pref("remote.prefs.recommended", false);\n')
    firefox = subprocess.Popen([REAL, "--headless", "--profile", str(profile), "--no-remote", "--new-instance",
                                "--remote-debugging-port", str(port), "about:blank"],
                               env={**os.environ, "HOME": str(tmp_path), "TOR_PROVIDER": "none",
                                    "TOR_SKIP_LAUNCH": "1"}, cwd=str(Path(REAL).parent),
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        endpoint = f"ws://127.0.0.1:{port}/session"
        deadline = time.monotonic() + 60
        while True:
            try:
                socket.create_connection(("127.0.0.1", port), timeout=1).close()
                break
            except OSError:
                assert time.monotonic() < deadline, "its Remote Agent never listened"
                time.sleep(0.5)
        browser = bm.Browser(bm.Bidi(endpoint))
        text = browser.call("browser_navigate", {"url": f"http://127.0.0.1:{web.server_port}/"})[0]["text"]
        box, button = re.search(r"textbox \[ref=(e\d+)\]", text)[1], re.search(r'button "Go" \[ref=(e\d+)\]', text)[1]
        browser.call("browser_type", {"ref": box, "text": "typed"})
        browser.call("browser_click", {"ref": button})
        found = json.loads(browser.call("browser_evaluate", {
            "function": "() => [document.title, navigator.webdriver]"})[0]["text"])
        assert found == ["typed", True]
        assert browser.call("browser_take_screenshot", {})[0]["type"] == "image"
        with pytest.raises(bm.BrowserError, match="System access is required"):
            browser.bidi.command("browsingContext.getTree", {"moz:scope": "chrome"})
        browser.bidi.end()
        again = bm.Browser(bm.Bidi(endpoint))
        assert again.call("browser_tabs", {"action": "list"})[0]["text"].startswith("0: ")  # (a session again)
        again.bidi.end()
    finally:
        firefox.terminate()
        try:
            firefox.wait(timeout=30)
        except subprocess.TimeoutExpired:
            firefox.kill()
        web.shutdown()
        shutil.rmtree(tmp_path / "profile", ignore_errors=True)
