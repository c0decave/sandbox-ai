#!/usr/bin/env python3
"""The agent's MCP server for the sandbox's Firefox or Tor Browser (stdio, standard library only): --browser firefox
or torbrowser with --browser-control agent or both.

Chromium's DevTools (CDP) are what Playwright and its MCP server attach to; Firefox speaks no CDP any more (removed in
Firefox 129) and Tor Browser never did. Both speak WebDriver BiDi, the W3C protocol, through their own Remote Agent:
started with --remote-debugging-port (browser_runtime.py), it listens on ws://127.0.0.1:PORT/session in the pod -
nothing to install, no geckodriver, no Selenium. This server is its client, offered to the agent as the tools the
Playwright MCP server offers for Chromium (browser_navigate, browser_snapshot, browser_click, browser_type, ...):

  browser_navigate(url)            open URL in the current tab, wait for it to load; a snapshot of it
  browser_navigate_back()          back in the current tab's history
  browser_snapshot()               the page as an outline (roles, names, values); interactive elements carry a ref
  browser_click(ref)               click the element (a real pointer click at its centre, scrolled into view)
  browser_hover(ref)               move the pointer onto it
  browser_type(ref, text, submit)  focus it, replace its text with TEXT by key presses; submit: Enter after
  browser_select_option(ref, values)  choose options of a <select>
  browser_press_key(key)           a key or a chord: Enter, Escape, ArrowDown, Control+a, ...
  browser_take_screenshot(fullPage, ref)  a PNG of the viewport, the whole page or one element
  browser_evaluate(function, ref)  run a JavaScript function in the page (with the element), its JSON-able result
  browser_wait_for(text, textGone, time)  wait until a text shows, goes, or some seconds
  browser_tabs(action, index, url) list, new, select, close tabs
  browser_console_messages()       what the pages logged to their consoles since the last call
  browser_handle_dialog(accept, promptText)  answer an alert, confirm or prompt left open

What it can reach is what the agent reaches anyway: the Remote Agent's port shares the pod's loopback with the agent
(as Chromium's DevTools do), so this server adds no way in - it is the agent's own process (python3 -I in its
sandbox), started by its harness. Without --remote-allow-system-access, which the runtime never passes, the Remote
Agent refuses every privileged ("chrome") context (Firefox 138 and later; Firefox ESR 140 and Tor Browser 16 on
ESR 153 are): the agent drives pages, never the browser's own code - no files of its container, no process, no
display or VNC socket (review 2026-11-28: the agent may never become the browser's display). A page cannot open
the port either: the Remote Agent refuses a WebSocket with an Origin header and a Host other than the loopback's.

Firefox allows one BiDi session at a time: this server holds it while it runs (a second client of the agent's is
refused), opens it at its first tool call and again after the browser started anew (its window closed:
browser_runtime starts it again), and ends it when it ends (Bidi: Firefox would keep it otherwise). While it is
driven so, navigator.webdriver is true in its pages (seen 2026-11-29): sites can tell - and Tor Browser looks unlike
other Tor Browsers then.

    python3 -I browser_mcp.py [--endpoint ws://127.0.0.1:9222/session]
    python3 -I browser_mcp.py --call TOOL [JSON-ARGUMENTS] [--out FILE.png]   one call from a shell, then the session
                                                                              ends (its refs end with it)
"""
import base64
import collections
import hashlib
import json
import os
import signal
import socket
import struct
import sys
import time
import urllib.parse

VERSION = "1.0.0"
SERVER_INFO = {"name": "sandbox-ai-browser", "version": VERSION}
# The MCP revisions this server answers (docs/design/mcp-protocol-2026.md): the handshake era (initialize: the
# client's version when it is one of these, else the newest) and 2026-07-28, stateless (the version and the client's
# capabilities in each request's params._meta; server/discover). The same lines in mcp_demo.py, agent_mcp.py,
# team_board.py, bridge.py and browser_mcp.py (each runs alone; tests/test_mcp_own_servers_revisions.py holds them
# equal).
LEGACY = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
MODERN = ("2026-07-28",)
PROTOCOL = LEGACY[0]
META = "io.modelcontextprotocol/"


def negotiated(params):
    """The version of an initialize with PARAMS: the client's when this server knows it, else its newest."""
    asked = params.get("protocolVersion")
    return asked if asked in LEGACY else PROTOCOL


def modern_request(method, params):
    """Whether a request is of 2026-07-28 or later: its version in params._meta (server/discover always is)."""
    meta = params.get("_meta")
    return method == "server/discover" or (method != "initialize" and isinstance(meta, dict)
                                           and META + "protocolVersion" in meta)


def modern_error(params):
    """The JSON-RPC error for a 2026-07-28 request this server cannot serve, or None: its _meta must name the version
    and the client's capabilities (-32602), the version one this server speaks (-32022, with the versions it does)."""
    meta = params.get("_meta") if isinstance(params.get("_meta"), dict) else {}
    version = meta.get(META + "protocolVersion")
    if not isinstance(version, str) or not isinstance(meta.get(META + "clientCapabilities"), dict):
        return {"code": -32602, "message": "Invalid params: a request of MCP 2026-07-28 names its protocolVersion and "
                                           "clientCapabilities in params._meta"}
    if version not in MODERN:
        return {"code": -32022, "message": "Unsupported protocol version",
                "data": {"supported": [*MODERN, *LEGACY], "requested": version[:40]}}
    return None


def modern_result(method, result, server_info, ttl_ms):
    """RESULT of a 2026-07-28 request: its resultType, the server's identity in _meta, the caching hints of a list."""
    result = {"resultType": "complete", **result, "_meta": {META + "serverInfo": server_info}}
    if method in ("tools/list", "server/discover"):
        result.update(ttlMs=ttl_ms, cacheScope="private")
    return result


ENDPOINT = os.environ.get("SANDBOX_AI_BROWSER_BIDI") or "ws://127.0.0.1:9222/session"
CONNECT_TIMEOUT = 10        # seconds: the port answers (the browser may be starting again)
COMMAND_TIMEOUT = 30        # seconds a command may take
NAVIGATE_TIMEOUT = 90       # seconds a page may take to load (behind Tor: slow)
MESSAGE_LIMIT = 64 << 20    # bytes of one message from the browser (a screenshot of 2560x1600 is a few MiB)
TEXT_LIMIT = 100000         # characters of a tool's text answer; the rest is cut, and the answer says so
SNAPSHOT_LIMIT = 60000      # characters of a page's snapshot
CONSOLE_KEPT = 200          # console messages kept between two browser_console_messages
SANDBOX = "sandbox-ai"      # the realm of this server's own scripts: the page's scripts do not see or change them
WEBSOCKET_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


class BrowserError(Exception):
    """What the agent is told when a call cannot be done (said as the tool's error)."""


class Closed(BrowserError):
    """The connection to the browser ended (it closed, it starts again): the next call connects anew."""


# --- WebSocket (RFC 6455): a client, text messages only ----------------------------------------------------------

class WebSocket:
    """One WebSocket connection to the browser's Remote Agent. No Origin header (the Remote Agent refuses one it was
    not told to allow: a page cannot connect), the Host of the loopback."""

    def __init__(self, sock, buffered=b""):
        self.sock, self.buffer = sock, bytearray(buffered)

    @classmethod
    def connect(cls, url, timeout=CONNECT_TIMEOUT):
        parts = urllib.parse.urlsplit(url)
        if parts.scheme != "ws" or not parts.hostname or parts.port is None:
            raise BrowserError(f"not a ws://HOST:PORT/PATH endpoint: {url[:200]!r}")
        try:
            sock = socket.create_connection((parts.hostname, parts.port), timeout=timeout)
        except OSError as exc:
            raise Closed(f"the browser does not answer at {parts.hostname}:{parts.port} ({exc.strerror or exc}): it "
                         "may be starting (again, after its window was closed) - try again in a moment") from None
        key = base64.b64encode(os.urandom(16)).decode()
        host = f"[{parts.hostname}]" if ":" in parts.hostname else parts.hostname
        request = (f"GET {parts.path or '/'} HTTP/1.1\r\nHost: {host}:{parts.port}\r\nUpgrade: websocket\r\n"
                   f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n")
        try:
            sock.sendall(request.encode("ascii"))
            head = bytearray()
            while b"\r\n\r\n" not in head:
                chunk = sock.recv(4096)
                if not chunk or len(head) > 16384:
                    raise OSError("no WebSocket handshake")
                head += chunk
        except OSError as exc:
            sock.close()
            raise Closed(f"the browser's endpoint at {url} did not take the connection ({exc})") from None
        header, _, rest = bytes(head).partition(b"\r\n\r\n")
        lines = header.decode("latin-1").split("\r\n")
        fields = {name.strip().lower(): value.strip() for name, _, value in (line.partition(":") for line in lines[1:])}
        wanted = base64.b64encode(hashlib.sha1((key + WEBSOCKET_GUID).encode()).digest()).decode()
        if not lines[0].startswith("HTTP/1.1 101") or fields.get("sec-websocket-accept") != wanted:
            sock.close()
            raise BrowserError(f"the endpoint {url} is no WebDriver BiDi endpoint (it answered {lines[0][:80]!r})")
        return cls(sock, rest)

    def send(self, text):
        payload = text.encode("utf-8")
        size = len(payload)
        if size < 126:
            head = struct.pack("!BB", 0x81, 0x80 | size)
        elif size < 1 << 16:
            head = struct.pack("!BBH", 0x81, 0x80 | 126, size)
        else:
            head = struct.pack("!BBQ", 0x81, 0x80 | 127, size)
        mask = os.urandom(4)
        self.sock.sendall(head + mask + masked(payload, mask))

    def _read(self, count, deadline):
        while len(self.buffer) < count:
            left = deadline - time.monotonic()
            if left <= 0:
                raise TimeoutError
            self.sock.settimeout(left)
            try:
                chunk = self.sock.recv(max(65536, count - len(self.buffer)))
            except socket.timeout:
                raise TimeoutError from None
            except OSError as exc:
                raise Closed(f"the connection to the browser ended ({exc})") from None
            if not chunk:
                raise Closed("the browser closed the connection (it ended, or starts again)")
            self.buffer += chunk
        data = bytes(self.buffer[:count])
        del self.buffer[:count]
        return data

    def receive(self, deadline):
        """The next text message (a ping is answered on the way); TimeoutError past DEADLINE (time.monotonic)."""
        message, size = [], 0
        while True:
            first, second = self._read(2, deadline)
            opcode, length = first & 0x0F, second & 0x7F
            if length == 126:
                length = struct.unpack("!H", self._read(2, deadline))[0]
            elif length == 127:
                length = struct.unpack("!Q", self._read(8, deadline))[0]
            mask = self._read(4, deadline) if second & 0x80 else None
            size += length
            if size > MESSAGE_LIMIT:
                self.close()
                raise Closed(f"a message of the browser was larger than {MESSAGE_LIMIT >> 20} MiB")
            payload = self._read(length, deadline)
            if mask:
                payload = masked(payload, mask)
            if opcode == 0x8:
                self.close()
                raise Closed("the browser closed the connection (it ended, or starts again)")
            if opcode == 0x9:  # ping: pong with its payload
                self._control(0xA, payload)
                size -= length
                continue
            if opcode == 0xA:
                size -= length
                continue
            message.append(payload)
            if first & 0x80:
                return b"".join(message).decode("utf-8", "replace")

    def _control(self, opcode, payload=b""):
        mask = os.urandom(4)
        try:
            self.sock.sendall(struct.pack("!BB", 0x80 | opcode, 0x80 | len(payload[:125])) + mask +
                              masked(payload[:125], mask))
        except OSError:
            pass

    def close(self):
        self._control(0x8, struct.pack("!H", 1000))
        try:
            self.sock.close()
        except OSError:
            pass


def masked(payload, mask):
    """PAYLOAD XOR the 4-byte MASK repeated (both directions of RFC 6455's masking)."""
    if not payload:
        return b""
    whole = (mask * (len(payload) // 4 + 1))[:len(payload)]
    return (int.from_bytes(payload, "big") ^ int.from_bytes(whole, "big")).to_bytes(len(payload), "big")


# --- WebDriver BiDi ------------------------------------------------------------------------------------------------

class Bidi:
    """A WebDriver BiDi session with the browser at ENDPOINT. Commands one at a time; the events this server
    subscribed to (console messages, dialogs) are kept on the way.

    Firefox keeps a BiDi session when its connection closes (Firefox ESR 153, Tor Browser 16: checked 2026-11-29) and
    allows one at a time, and a session cannot be taken up again from another connection (only one WebDriver
    Classic made has a URL of its own) - so the session is ended (end) whenever this process ends: its input closed,
    SIGTERM, SIGHUP, SIGINT. Tabs and nodes have ids of their session: refs live as long as it does."""

    def __init__(self, endpoint=ENDPOINT, connect=WebSocket.connect):
        self.endpoint, self.connect_to = endpoint, connect
        self.socket, self.next_id, self.session = None, 0, None
        self.console = collections.deque(maxlen=CONSOLE_KEPT)
        self.dialogs = {}  # context: the dialog open there ({"type", "message", "handler"})

    def ensure(self):
        if self.socket is not None:
            return
        self.socket = self.connect_to(self.endpoint)
        try:
            # (no capabilities asked: what the browser does by itself stays as it is)
            found = self._command("session.new", {"capabilities": {}}, COMMAND_TIMEOUT)
        except BrowserError as exc:
            self.drop()
            if "session" in str(exc).lower() and ("maximum" in str(exc).lower() or "already" in str(exc).lower()):
                raise BrowserError(
                    "the browser has a WebDriver BiDi session already (Firefox allows one at a time, and keeps one "
                    "whose client ended without ending it): another client of yours holds it - end it there "
                    "(session.end) - or one was killed before it could end it; then only a new start of the browser "
                    "frees it: closing its window starts it again (the human: the app's browser view, or "
                    "sandbox-ai browser stop and start on the host)") from None
            raise
        self.session = str(found.get("sessionId") or "")
        self.dialogs = {}
        try:
            self._command("session.subscribe", {"events": ["log.entryAdded", "browsingContext.userPromptOpened",
                                                           "browsingContext.userPromptClosed"]}, COMMAND_TIMEOUT)
        except BrowserError:
            pass  # (an older browser without one of them: console and dialogs are not followed)

    def drop(self):
        if self.socket is not None:
            self.socket.close()
        self.socket, self.session = None, None

    def end(self):
        """The session ended (this process ends): the browser takes a new one again, from anyone."""
        if self.socket is not None and self.session is not None:
            try:
                self._command("session.end", {}, 5)
            except BrowserError:
                pass
        self.drop()

    def command(self, method, params, timeout=COMMAND_TIMEOUT):
        """The result of METHOD(PARAMS); BrowserError with the browser's error, Closed when the connection ended (the
        session with it: the next command connects anew)."""
        self.ensure()
        try:
            return self._command(method, params, timeout)
        except Closed:
            self.drop()
            raise

    def _command(self, method, params, timeout):
        self.next_id += 1
        ident = self.next_id
        try:
            self.socket.send(json.dumps({"id": ident, "method": method, "params": params}))
        except OSError as exc:
            raise Closed(f"the connection to the browser ended ({exc})") from None
        deadline = time.monotonic() + timeout
        while True:
            try:
                text = self.socket.receive(deadline)
            except TimeoutError:
                # (its answer may still come: the connection is not trusted to be in step any longer)
                self.drop()
                raise BrowserError(f"the browser did not answer {method} within {timeout} seconds") from None
            try:
                message = json.loads(text)
            except (ValueError, RecursionError):
                continue
            if not isinstance(message, dict):
                continue
            if message.get("type") == "event":
                self.event(message.get("method"), message.get("params") or {})
                continue
            if message.get("id") != ident:
                continue
            if message.get("type") == "error" or "error" in message:
                raise BrowserError(f"{message.get('error')}: {str(message.get('message') or '')[:500]}")
            return message.get("result") or {}

    def event(self, method, params):
        if method == "log.entryAdded":
            self.console.append({"level": params.get("level"), "text": str(params.get("text") or "")[:2000],
                                 "source": (params.get("source") or {}).get("context")})
        elif method == "browsingContext.userPromptOpened":
            self.dialogs[params.get("context")] = {"type": params.get("type"),
                                                   "message": str(params.get("message") or "")[:1000],
                                                   "handler": params.get("handler")}
        elif method == "browsingContext.userPromptClosed":
            self.dialogs.pop(params.get("context"), None)


def plain(value, depth=0):
    """A BiDi RemoteValue as JSON-able data (what browser_evaluate answers)."""
    if not isinstance(value, dict) or depth > 32:
        return None
    kind, inner = value.get("type"), value.get("value")
    if kind in ("undefined", "null"):
        return None
    if kind in ("string", "boolean"):
        return inner
    if kind == "number":
        return inner if isinstance(inner, (int, float)) else str(inner)  # NaN, -0, Infinity: said as text
    if kind == "bigint":
        return str(inner)
    if kind in ("array", "set", "nodelist", "htmlcollection"):
        return [plain(item, depth + 1) for item in inner] if isinstance(inner, list) else f"[{kind}]"
    if kind in ("object", "map"):
        if not isinstance(inner, list):
            return f"[{kind}]"
        found = {}
        for pair in inner:
            if isinstance(pair, list) and len(pair) == 2:
                key = pair[0] if isinstance(pair[0], str) else json.dumps(plain(pair[0], depth + 1))
                found[key] = plain(pair[1], depth + 1)
        return found
    if kind == "date":
        return inner
    if kind == "regexp" and isinstance(inner, dict):
        return f"/{inner.get('pattern')}/{inner.get('flags') or ''}"
    if kind == "node":
        node = inner if isinstance(inner, dict) else {}
        return f"<{node.get('localName') or 'node'}>"
    return f"[{kind}]"


# --- the page's outline: what browser_snapshot shows, and the elements its refs name ------------------------------

# Run in this server's own realm (SANDBOX): the page's own scripts can neither see it nor change what it uses.
SNAPSHOT_JS = r"""(limit) => {
  const nodes = [], lines = [];
  let size = 0, cut = false;
  const doc = document, view = doc.defaultView;
  const ACTIVE = new Set(["button", "link", "checkbox", "radio", "switch", "tab", "menuitem", "menuitemcheckbox",
    "menuitemradio", "option", "combobox", "textbox", "searchbox", "slider", "spinbutton", "listbox", "treeitem"]);
  const LEAF = new Set(["link", "button", "heading", "textbox", "searchbox", "img", "checkbox", "radio", "switch",
    "option", "combobox", "listbox", "slider", "spinbutton", "tab", "menuitem"]);
  const NAMED_BY_TEXT = new Set(["link", "button", "heading", "tab", "menuitem", "option", "checkbox", "radio",
    "switch", "treeitem", "cell", "columnheader", "rowheader"]);
  const SKIP = new Set(["script", "style", "noscript", "template", "head", "meta", "link", "svg"]);
  const INPUTS = {button: "button", submit: "button", reset: "button", image: "button", file: "button",
    checkbox: "checkbox", radio: "radio", range: "slider", number: "spinbutton", search: "searchbox",
    hidden: null, color: "button"};
  const TAGS = {button: "button", textarea: "textbox", summary: "button", img: "img", ul: "list", ol: "list",
    li: "listitem", nav: "navigation", main: "main", form: "form", table: "table", tr: "row", td: "cell",
    th: "columnheader", dialog: "dialog", iframe: "iframe", h1: "heading", h2: "heading", h3: "heading",
    h4: "heading", h5: "heading", h6: "heading", header: "banner", footer: "contentinfo", aside: "complementary",
    p: "paragraph", label: "label", video: "video", audio: "audio"};
  const clean = (text, most) => {
    text = String(text || "").replace(/\s+/g, " ").trim();
    return text.length > most ? text.slice(0, most - 1) + "…" : text;
  };
  const shown = (el) => {
    const style = view.getComputedStyle(el);
    if (!style || style.display === "none" || style.visibility === "hidden" || style.visibility === "collapse")
      return false;
    return style.display === "contents" || el.getClientRects().length > 0;
  };
  const roleOf = (el) => {
    const given = (el.getAttribute("role") || "").trim().split(/\s+/)[0];
    if (given && given !== "presentation" && given !== "none") return given;
    const tag = el.localName;
    if (tag === "a" || tag === "area") return el.hasAttribute("href") ? "link" : null;
    if (tag === "select") return el.multiple || el.size > 1 ? "listbox" : "combobox";
    if (tag === "input") {
      const type = (el.getAttribute("type") || "text").toLowerCase();
      return type in INPUTS ? INPUTS[type] : "textbox";
    }
    if (TAGS[tag]) return TAGS[tag];
    if (el.isContentEditable && !(el.parentElement && el.parentElement.isContentEditable)) return "textbox";
    return null;
  };
  const nameOf = (el, role) => {
    let name = el.getAttribute("aria-label") || "";
    if (!name) {
      const ids = (el.getAttribute("aria-labelledby") || "").split(/\s+/).filter(Boolean);
      name = ids.map((id) => (doc.getElementById(id) || {}).textContent || "").join(" ");
    }
    if (!name && el.labels && el.labels.length) name = Array.from(el.labels).map((l) => l.textContent).join(" ");
    if (!name && el.localName === "img") name = el.getAttribute("alt") || "";
    if (!name && el.localName === "input" && ["button", "submit", "reset"].includes(el.type)) name = el.value;
    if (!name && NAMED_BY_TEXT.has(role)) name = el.innerText || el.textContent || "";
    if (!name) name = el.getAttribute("title") || el.getAttribute("placeholder") || "";
    return clean(name, 120);
  };
  const push = (depth, text) => {
    if (cut) return;
    if (size + text.length > limit) {
      cut = true;
      lines.push("- (cut here: the page has more - browser_evaluate reads a part of it)");
      return;
    }
    lines.push("  ".repeat(depth) + text);
    size += text.length + 1 + 2 * depth;
  };
  const walk = (el, depth) => {
    if (cut || el.nodeType !== 1 || SKIP.has(el.localName) || !shown(el)) return;
    const role = roleOf(el);
    let inner = depth;
    if (role) {
      const active = ACTIVE.has(role) || el.hasAttribute("onclick") ||
        (el.hasAttribute("tabindex") && el.tabIndex >= 0 && role !== "dialog");
      let line = "- " + role;
      const name = nameOf(el, role);
      if (name) line += " " + JSON.stringify(name);
      if (role === "heading") line += " [level=" + (el.getAttribute("aria-level") || el.localName.slice(1)) + "]";
      if ((role === "checkbox" || role === "radio" || role === "switch") &&
          (el.checked || el.getAttribute("aria-checked") === "true")) line += " [checked]";
      if (el.disabled || el.getAttribute("aria-disabled") === "true") line += " [disabled]";
      if (el.getAttribute("aria-expanded")) line += " [expanded=" + el.getAttribute("aria-expanded") + "]";
      if (active) {
        nodes.push(el);
        line += " [ref=e" + nodes.length + "]";
      }
      if (["textbox", "searchbox", "spinbutton", "slider"].includes(role)) {
        const value = typeof el.value === "string" ? el.value : (el.isContentEditable ? el.innerText : "");
        if (value) line += ": " + JSON.stringify(clean(el.type === "password" ? "•".repeat(value.length) : value,
                                                       300));
      }
      if (role === "link" && el.href) line += " -> " + clean(String(el.href), 300);
      if (role === "img" && el.currentSrc) line += " <" + clean(el.currentSrc, 200) + ">";
      push(depth, line);
      inner = depth + 1;
      if (role === "combobox" || role === "listbox") {
        for (const option of Array.from(el.options || [])) {
          push(inner, "- option " + JSON.stringify(clean(option.label || option.text, 120)) +
               (option.selected ? " [selected]" : ""));
        }
      }
      if (LEAF.has(role)) return;
    }
    const children = el.shadowRoot ? Array.from(el.shadowRoot.childNodes) : [];
    for (const child of children.concat(Array.from(el.childNodes))) {
      if (cut) return;
      if (child.nodeType === 3) {
        const text = clean(child.textContent, 400);
        if (text) push(inner, "- text: " + JSON.stringify(text));
      } else if (child.nodeType === 1) {
        walk(child, inner);
      }
    }
  };
  push(0, "- page " + JSON.stringify(clean(doc.title, 200)) + " at " + clean(String(view.location.href), 500));
  if (doc.body || doc.documentElement) walk(doc.body || doc.documentElement, 1);
  return {text: lines.join("\n"), nodes: nodes};
}"""

FOCUS_JS = r"""(el) => {
  el.scrollIntoView({block: "center", inline: "center"});
  el.focus();
  if (typeof el.select === "function" && el.localName !== "select") { el.select(); return "selected"; }
  if (el.isContentEditable) {
    const range = el.ownerDocument.createRange();
    range.selectNodeContents(el);
    const selection = el.ownerDocument.defaultView.getSelection();
    selection.removeAllRanges();
    selection.addRange(range);
    return "selected";
  }
  return "focused";
}"""

SCROLL_JS = r"""(el) => {
  el.scrollIntoView({block: "center", inline: "center"});
  return el.getClientRects().length;
}"""

SELECT_JS = r"""(el, values) => {
  if (el.localName !== "select") return "not a <select>";
  const wanted = new Set(values);
  const chosen = [];
  for (const option of Array.from(el.options)) {
    const take = wanted.has(option.value) || wanted.has(option.label) || wanted.has(option.text.trim());
    if (take && !el.multiple && chosen.length) continue;
    option.selected = take;
    if (take) chosen.push(option.label || option.value);
  }
  el.dispatchEvent(new Event("input", {bubbles: true}));
  el.dispatchEvent(new Event("change", {bubbles: true}));
  return chosen.length ? "selected: " + chosen.join(", ") : "no option matched";
}"""

TEXT_JS = r"""() => (document.body ? document.body.innerText : document.documentElement.textContent) || "" """

# WebDriver's key values (the W3C WebDriver specification, "Keyboard actions") of the keys a chord may name.
KEYS = {"null": "\ue000", "cancel": "\ue001", "help": "\ue002", "backspace": "\ue003", "tab": "\ue004",
        "clear": "\ue005", "return": "\ue006", "enter": "\ue007", "shift": "\ue008", "control": "\ue009",
        "ctrl": "\ue009", "alt": "\ue00a", "pause": "\ue00b", "escape": "\ue00c", "esc": "\ue00c",
        "space": " ", "pageup": "\ue00e", "pagedown": "\ue00f", "end": "\ue010", "home": "\ue011",
        "arrowleft": "\ue012", "arrowup": "\ue013", "arrowright": "\ue014", "arrowdown": "\ue015",
        "insert": "\ue016", "delete": "\ue017", "meta": "\ue03d", "command": "\ue03d", "cmd": "\ue03d",
        **{f"f{number}": chr(0xE031 + number - 1) for number in range(1, 13)}}


def key_value(name):
    """The WebDriver key value of NAME (Enter, ArrowDown, a, ...); BrowserError for one it does not know."""
    if len(name) == 1:
        return name
    found = KEYS.get(name.lower().replace("_", ""))
    if found is None:
        raise BrowserError(f"no such key: {name[:40]!r} (a character, or Enter, Tab, Escape, Backspace, Delete, "
                           "ArrowUp/Down/Left/Right, Home, End, PageUp, PageDown, F1-F12, Control, Shift, Alt, Meta)")
    return found


def chord_actions(chord):
    """The key actions of CHORD: "Enter", "Control+a", "Control+Shift+K" (the modifiers held, the key pressed)."""
    parts = [part for part in chord.split("+")] if chord != "+" else ["+"]
    if "" in parts:  # "Control++": the key "+"
        parts = [part for part in parts if part] + ["+"]
    values = [key_value(part) for part in parts]
    held, key = values[:-1], values[-1]
    actions = [{"type": "keyDown", "value": value} for value in held]
    actions += [{"type": "keyDown", "value": key}, {"type": "keyUp", "value": key}]
    return actions + [{"type": "keyUp", "value": value} for value in reversed(held)]


def text_actions(text):
    """Key presses that type TEXT (a newline as Enter)."""
    actions = []
    for char in text:
        value = "\ue007" if char == "\n" else char
        actions += [{"type": "keyDown", "value": value}, {"type": "keyUp", "value": value}]
    return actions


def cut_text(text, limit=TEXT_LIMIT):
    return text if len(text) <= limit else text[:limit] + f"\n... (cut: {len(text) - limit} more characters)"


# --- the tools --------------------------------------------------------------------------------------------------

REF = {"type": "string", "description": "The element's ref from the last browser_snapshot (e.g. e12)"}
ELEMENT = {"type": "string", "description": "What the element is, in a few words (for the record)"}
TOOLS = [
    {"name": "browser_navigate", "description": "Open a URL in the current tab of the sandbox's browser and wait for "
     "it to load; answers with a snapshot of the page.",
     "inputSchema": {"type": "object", "required": ["url"], "properties": {"url": {"type": "string"}}}},
    {"name": "browser_navigate_back", "description": "Go back to the previous page of the current tab.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "browser_snapshot", "description": "The current page as an outline (roles, names, values, links). "
     "Elements you can act on carry a ref (e.g. [ref=e12]) for browser_click, browser_type and the others; a new "
     "snapshot gives new refs.", "inputSchema": {"type": "object", "properties": {}}},
    {"name": "browser_click", "description": "Click an element (a real pointer click at its centre, scrolled into "
     "view); answers with a snapshot.",
     "inputSchema": {"type": "object", "required": ["ref"], "properties": {
         "ref": REF, "element": ELEMENT, "doubleClick": {"type": "boolean"},
         "button": {"type": "string", "enum": ["left", "middle", "right"]}}}},
    {"name": "browser_hover", "description": "Move the pointer onto an element.",
     "inputSchema": {"type": "object", "required": ["ref"], "properties": {"ref": REF, "element": ELEMENT}}},
    {"name": "browser_type", "description": "Focus an editable element and replace its text by typing TEXT (key "
     "presses); submit presses Enter after it.",
     "inputSchema": {"type": "object", "required": ["ref", "text"], "properties": {
         "ref": REF, "element": ELEMENT, "text": {"type": "string"}, "submit": {"type": "boolean"}}}},
    {"name": "browser_select_option", "description": "Choose options of a <select> by their values or labels.",
     "inputSchema": {"type": "object", "required": ["ref", "values"], "properties": {
         "ref": REF, "element": ELEMENT, "values": {"type": "array", "items": {"type": "string"}}}}},
    {"name": "browser_press_key", "description": "Press a key or a chord on the focused element: Enter, Escape, Tab, "
     "ArrowDown, Backspace, PageDown, a, Control+a, Control+Shift+K ...",
     "inputSchema": {"type": "object", "required": ["key"], "properties": {"key": {"type": "string"}}}},
    {"name": "browser_take_screenshot", "description": "A PNG of the current tab's viewport, of the whole page "
     "(fullPage), or of one element (ref).",
     "inputSchema": {"type": "object", "properties": {"fullPage": {"type": "boolean"}, "ref": REF,
                                                      "element": ELEMENT}}},
    {"name": "browser_evaluate", "description": "Run a JavaScript function in the page, e.g. \"() => document.title\" "
     "or, with a ref, \"(element) => element.outerHTML\"; answers with its result as JSON (promises are awaited).",
     "inputSchema": {"type": "object", "required": ["function"], "properties": {
         "function": {"type": "string"}, "ref": REF, "element": ELEMENT}}},
    {"name": "browser_wait_for", "description": "Wait until a text appears on the page, disappears, or for some "
     "seconds (at most 60).",
     "inputSchema": {"type": "object", "properties": {"text": {"type": "string"}, "textGone": {"type": "string"},
                                                      "time": {"type": "number"}}}},
    {"name": "browser_tabs", "description": "The browser's tabs: list them, open a new one (with a url), select or "
     "close one by its index.",
     "inputSchema": {"type": "object", "required": ["action"], "properties": {
         "action": {"type": "string", "enum": ["list", "new", "select", "close"]}, "index": {"type": "integer"},
         "url": {"type": "string"}}}},
    {"name": "browser_console_messages", "description": "What the pages logged to their consoles since the last call.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "browser_handle_dialog", "description": "Accept or dismiss an alert, confirm or prompt that is open in "
     "the current tab (promptText: the answer to a prompt).",
     "inputSchema": {"type": "object", "required": ["accept"], "properties": {
         "accept": {"type": "boolean"}, "promptText": {"type": "string"}}}},
]
TOOL_NAMES = {tool["name"] for tool in TOOLS}


class Browser:
    """The tools over one BiDi session (Bidi): the current tab, the refs of the last snapshot."""

    def __init__(self, bidi=None, sleep=time.sleep, clock=time.monotonic):
        self.bidi = bidi or Bidi()
        self.sleep, self.clock = sleep, clock
        self.context, self.refs, self.connection = None, {}, None

    def focus(self, context, refs=None):
        """CONTEXT the current tab, REFS those of its last snapshot."""
        self.context, self.refs = context, dict(refs or {})

    def synced(self):
        """The session is there; a new one (the browser started again) keeps nothing of the old one's tab and refs."""
        self.bidi.ensure()
        if self.connection is not self.bidi.socket:
            self.connection = self.bidi.socket
            self.context, self.refs = None, {}

    # (the current tab: kept while it is there, else the first one)
    def tabs(self):
        self.synced()
        tree = self.bidi.command("browsingContext.getTree", {"maxDepth": 0})
        self.synced()  # (the command may have connected anew)
        return [item for item in tree.get("contexts") or [] if isinstance(item, dict) and item.get("context")]

    def current(self):
        tabs = self.tabs()
        if not tabs:
            made = self.bidi.command("browsingContext.create", {"type": "tab"})
            self.focus(made.get("context"))
        elif self.context not in {tab["context"] for tab in tabs}:
            self.focus(tabs[0]["context"])
        return self.context

    def call_function(self, function, arguments=(), sandbox=True, await_promise=True, timeout=COMMAND_TIMEOUT,
                      depth=None, context=None):
        target = {"context": context or self.current()}
        if sandbox:
            target["sandbox"] = SANDBOX
        params = {"functionDeclaration": function, "arguments": list(arguments), "awaitPromise": await_promise,
                  "target": target, "resultOwnership": "none",
                  "serializationOptions": {"maxDomDepth": 0, "maxObjectDepth": depth if depth is not None else 8,
                                           "includeShadowTree": "none"}}
        found = self.bidi.command("script.callFunction", params, timeout)
        if found.get("type") == "exception":
            details = found.get("exceptionDetails") or {}
            raise BrowserError("the page's script failed: " + str(details.get("text") or "an exception")[:2000])
        return found.get("result") or {}

    def node(self, ref):
        if not isinstance(ref, str) or ref not in self.refs:
            raise BrowserError(f"no element {str(ref)[:40]!r} in the last snapshot: take a browser_snapshot first "
                               "(its refs are those of the page then; a new page, or a new snapshot, gives new ones)")
        return {"sharedId": self.refs[ref]}

    def snapshot(self):
        found = self.call_function(SNAPSHOT_JS, [{"type": "number", "value": SNAPSHOT_LIMIT}], depth=2)
        pairs = {pair[0]: pair[1] for pair in found.get("value") or [] if isinstance(pair, list) and len(pair) == 2}
        text = (pairs.get("text") or {}).get("value") or ""
        nodes = (pairs.get("nodes") or {}).get("value") or []
        self.focus(self.context, {f"e{index}": node.get("sharedId") for index, node in enumerate(nodes, 1)
                                  if isinstance(node, dict) and node.get("sharedId")})
        return text + self.dialog_note()

    def dialog_note(self):
        dialog = self.bidi.dialogs.get(self.context)
        if not dialog:
            return ""
        return (f"\n\nA {dialog.get('type') or 'dialog'} is open: {dialog.get('message')!r}"
                + (" (it was dismissed by the browser)" if dialog.get("handler") in ("dismiss", "accept") else
                   " - answer it with browser_handle_dialog"))

    def settled(self):
        """After an action that may load a page: a moment for it, then its snapshot."""
        self.sleep(0.5)
        for _ in range(20):
            try:
                state = self.call_function("() => document.readyState", sandbox=True, timeout=10)
            except BrowserError:
                self.sleep(0.25)
                continue
            if state.get("value") == "complete":
                break
            self.sleep(0.25)
        return self.snapshot()

    def perform(self, actions):
        context = self.current()
        try:
            self.bidi.command("input.performActions", {"context": context, "actions": actions})
        finally:
            try:
                self.bidi.command("input.releaseActions", {"context": context})
            except BrowserError:
                pass

    def pointer(self, ref, steps):
        element = self.node(ref)
        shown = self.call_function(SCROLL_JS, [element])
        if shown.get("value") == 0:
            raise BrowserError(f"the element {ref} is not shown (no box on the page): take a new browser_snapshot")
        move = {"type": "pointerMove", "x": 0, "y": 0, "origin": {"type": "element", "element": element}}
        self.perform([{"type": "pointer", "id": "sandbox-ai-mouse", "parameters": {"pointerType": "mouse"},
                       "actions": [move, *steps]}])

    # -- each tool: (text, or [content]) -------------------------------------------------------------------------
    def browser_navigate(self, url):
        if not isinstance(url, str) or not url.strip():
            raise BrowserError("url is the address to open")
        url = url.strip()
        if "://" not in url and not url.startswith(("about:", "data:")):
            url = "https://" + url
        found = self.bidi.command("browsingContext.navigate", {"context": self.current(), "url": url,
                                                               "wait": "complete"}, NAVIGATE_TIMEOUT)
        return f"Opened {found.get('url') or url}\n\n" + self.snapshot()

    def browser_navigate_back(self):
        self.bidi.command("browsingContext.traverseHistory", {"context": self.current(), "delta": -1})
        return self.settled()

    def browser_snapshot(self):
        return self.snapshot()

    def browser_click(self, ref, element=None, doubleClick=False, button="left"):
        number = {"left": 0, "middle": 1, "right": 2}.get(button or "left")
        if number is None:
            raise BrowserError("button is left, middle or right")
        press = [{"type": "pointerDown", "button": number}, {"type": "pointerUp", "button": number}]
        self.pointer(ref, press * (2 if doubleClick else 1))
        return f"Clicked {ref}" + (f" ({element})" if element else "") + "\n\n" + self.settled()

    def browser_hover(self, ref, element=None):
        self.pointer(ref, [])
        return f"The pointer is on {ref}" + (f" ({element})" if element else "")

    def browser_type(self, ref, text, element=None, submit=False):
        if not isinstance(text, str):
            raise BrowserError("text is what to type")
        state = self.call_function(FOCUS_JS, [self.node(ref)])
        actions = text_actions(text)
        if not text and state.get("value") == "selected":
            actions = chord_actions("Backspace")  # (nothing to type: what was there goes)
        if submit:
            actions += chord_actions("Enter")
        if actions:
            self.perform([{"type": "key", "id": "sandbox-ai-keyboard", "actions": actions}])
        said = f"Typed {len(text)} characters into {ref}" + (f" ({element})" if element else "")
        return said + ("\n\n" + self.settled() if submit else "")

    def browser_select_option(self, ref, values, element=None):
        if not isinstance(values, list) or not all(isinstance(value, str) for value in values):
            raise BrowserError("values is a list of the options' values or labels")
        found = self.call_function(SELECT_JS, [self.node(ref), {"type": "array", "value": [
            {"type": "string", "value": value} for value in values]}])
        return f"{ref}: {found.get('value')}"

    def browser_press_key(self, key):
        if not isinstance(key, str) or not key:
            raise BrowserError("key is a key or a chord: Enter, Escape, Control+a ...")
        self.perform([{"type": "key", "id": "sandbox-ai-keyboard", "actions": chord_actions(key)}])
        return f"Pressed {key}"

    def browser_take_screenshot(self, fullPage=False, ref=None, element=None):
        params = {"context": self.current(), "origin": "document" if fullPage else "viewport"}
        if ref:
            params["clip"] = {"type": "element", "element": self.node(ref)}
        found = self.bidi.command("browsingContext.captureScreenshot", params, NAVIGATE_TIMEOUT)
        data = found.get("data")
        if not isinstance(data, str) or not data:
            raise BrowserError("the browser gave no picture")
        what = f"of {ref}" + (f" ({element})" if element else "") if ref else ("of the whole page" if fullPage
                                                                                 else "of the viewport")
        return [{"type": "image", "data": data, "mimeType": "image/png"},
                {"type": "text", "text": f"A screenshot {what}."}]

    def browser_evaluate(self, function, ref=None, element=None):
        if not isinstance(function, str) or not function.strip():
            raise BrowserError("function is JavaScript: () => ... (or (element) => ... with a ref)")
        arguments = [self.node(ref)] if ref else []
        found = self.call_function(function, arguments, sandbox=False, timeout=COMMAND_TIMEOUT, depth=8)
        return cut_text(json.dumps(plain(found), indent=2, ensure_ascii=False))

    def browser_wait_for(self, text=None, textGone=None, time=None):  # noqa: A002 - the Playwright tool's name
        if time is not None:
            if not isinstance(time, (int, float)) or isinstance(time, bool) or not 0 <= time <= 60:
                raise BrowserError("time is seconds, 0 to 60")
            self.sleep(float(time))
            if not text and not textGone:
                return f"Waited {time} seconds"
        if not text and not textGone:
            raise BrowserError("say what to wait for: text, textGone or time")
        deadline = self.clock() + 30
        while True:
            found = self.call_function(TEXT_JS, timeout=10).get("value") or ""
            if (not text or text in found) and (not textGone or textGone not in found):
                return (f"{text!r} is on the page" if text else f"{textGone!r} is gone from the page")
            if self.clock() > deadline:
                raise BrowserError(f"after 30 seconds {'still no ' + repr(text) if text else repr(textGone)}"
                                   f"{'' if text else ' is still there'}")
            self.sleep(0.5)

    def browser_tabs(self, action, index=None, url=None):
        tabs = self.tabs()
        if action == "list":
            current = self.current()
            return "\n".join(f"{number}: {tab.get('url')}" + (" (current)" if tab["context"] == current else "")
                             for number, tab in enumerate(tabs)) or "no tabs"
        if action == "new":
            made = self.bidi.command("browsingContext.create", {"type": "tab"})
            self.focus(made.get("context"))
            if url:
                return self.browser_navigate(url)
            return "A new tab is the current one"
        if not isinstance(index, int) or isinstance(index, bool) or not 0 <= index < len(tabs):
            raise BrowserError(f"index is one of the tabs' (0 to {len(tabs) - 1}; browser_tabs list)")
        chosen = tabs[index]["context"]
        if action == "select":
            self.bidi.command("browsingContext.activate", {"context": chosen})
            self.focus(chosen)
            return f"Tab {index} is the current one: {tabs[index].get('url')}"
        if action == "close":
            self.bidi.command("browsingContext.close", {"context": chosen})
            if chosen == self.context:
                self.focus(None)
            return f"Tab {index} is closed"
        raise BrowserError("action is list, new, select or close")

    def browser_console_messages(self):
        kept = list(self.bidi.console)
        self.bidi.console.clear()
        return cut_text("\n".join(f"[{item['level']}] {item['text']}" for item in kept)) or "no console messages"

    def browser_handle_dialog(self, accept, promptText=None):
        params = {"context": self.current(), "accept": bool(accept)}
        if isinstance(promptText, str):
            params["userText"] = promptText
        self.bidi.command("browsingContext.handleUserPrompt", params)
        self.bidi.dialogs.pop(self.context, None)
        return "The dialog was " + ("accepted" if accept else "dismissed")

    def call(self, name, arguments):
        """The content of tool NAME's answer: [{"type": "text" | "image", ...}]; BrowserError for what it could not."""
        if name not in TOOL_NAMES:
            raise BrowserError(f"no such tool: {str(name)[:80]}")
        if not isinstance(arguments, dict):
            raise BrowserError("the arguments are an object")
        method = getattr(self, name)
        try:
            self.synced()  # (first: a session begun anew has none of the old one's refs)
            found = method(**arguments)
        except TypeError as exc:
            raise BrowserError(f"{name}: {exc}") from None
        except Closed as exc:
            raise BrowserError(str(exc)) from None
        if isinstance(found, str):
            return [{"type": "text", "text": cut_text(found)}]
        return found


def handle(browser, message):
    """One JSON-RPC message in, the reply (or None for a notification) out."""
    method, ident = message.get("method"), message.get("id")
    if ident is None:
        return None
    params = message.get("params")
    params = params if isinstance(params, dict) else {}
    modern = modern_request(method, params)
    if modern and modern_error(params):
        return {"jsonrpc": "2.0", "id": ident, "error": modern_error(params)}
    if method == "initialize":
        result = {"protocolVersion": negotiated(params), "capabilities": {"tools": {}}, "serverInfo": SERVER_INFO}
    elif method == "server/discover":
        result = {"supportedVersions": [*MODERN, *LEGACY], "capabilities": {"tools": {}}}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        try:
            result = {"content": browser.call(params.get("name"), params.get("arguments") or {}), "isError": False}
        except BrowserError as exc:
            result = {"content": [{"type": "text", "text": f"sandbox-ai browser: {exc}"}], "isError": True}
    else:
        return {"jsonrpc": "2.0", "id": ident, "error": {"code": -32601, "message": f"Method not found: {method}"}}
    return {"jsonrpc": "2.0", "id": ident, "result": modern_result(method, result, SERVER_INFO, 3600000)
            if modern else result}


def serve(browser, stdin=sys.stdin, stdout=sys.stdout):
    # stdio transport: one JSON-RPC message per line.
    for line in stdin:
        if not line.strip():
            continue
        try:
            message = json.loads(line)
        except (ValueError, RecursionError):
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
        else:
            reply = handle(browser, message) if isinstance(message, dict) else {
                "jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}}
        if reply is not None:
            stdout.write(json.dumps(reply) + "\n")
            stdout.flush()


def call_once(browser, tool, arguments, out=None, write=sys.stdout.write):
    """--call: one tool from a shell, in a session of its own (ended after it: its refs end with it, so act by ref
    through the MCP server, or with browser_evaluate here); an image goes to OUT (a .png file), its text to standard
    output. The exit status: 0, or 1 with the reason on standard error."""
    try:
        content = browser.call(tool, arguments)
    except BrowserError as exc:
        print(f"sandbox-ai browser: {exc}", file=sys.stderr)
        return 1
    finally:
        browser.bidi.end()
    for item in content:
        if item.get("type") == "image":
            target = out or "screenshot.png"
            with open(target, "wb") as stream:
                stream.write(base64.b64decode(item["data"]))
            write(f"(the picture is in {target})\n")
        else:
            write(item.get("text", "") + "\n")
    return 0


def main(argv):
    endpoint, tool, arguments, out = ENDPOINT, None, {}, None
    rest = list(argv)
    while rest:
        if rest[0] == "--endpoint" and len(rest) > 1:
            endpoint, rest = rest[1], rest[2:]
        elif rest[0] == "--call" and len(rest) > 1:
            tool, rest = rest[1], rest[2:]
            if rest and not rest[0].startswith("--"):
                try:
                    arguments = json.loads(rest[0])
                except (ValueError, RecursionError):
                    print("browser_mcp.py: the arguments of --call are a JSON object", file=sys.stderr)
                    return 2
                rest = rest[1:]
        elif rest[0] == "--out" and len(rest) > 1:
            out, rest = rest[1], rest[2:]
        else:
            print(f"usage: browser_mcp.py [--endpoint ws://127.0.0.1:9222/session] [--call TOOL [JSON] "
                  f"[--out FILE.png]] (unknown: {rest[0][:40]!r})", file=sys.stderr)
            return 2
    browser = Browser(Bidi(endpoint))
    if tool:
        return call_once(browser, tool, arguments, out)
    def ended(signum, _frame):
        raise SystemExit(128 + signum)  # (the finally below ends the session)
    for signum in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        signal.signal(signum, ended)
    try:
        serve(browser)
    finally:
        browser.bidi.end()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
