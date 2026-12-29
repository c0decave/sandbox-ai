"""sandbox-ai web (sandbox/webui.py): logins with password and TOTP, sessions, CSRF and same-origin checks, the
rate limit, the fixed set of actions (each a `sandbox-ai ARGS` with its arguments one by one), WebSocket framing,
and the whole service over real HTTPS: login, actions, and a terminal through a WebSocket into a real pty."""
import base64
import contextlib
import hashlib
import http.client
import importlib.util
import json
import re
import os
from pathlib import Path
import shutil
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse

import pytest

from fake_agents import fake_agents

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("webui_for_tests", ROOT / "sandbox" / "webui.py")
w = importlib.util.module_from_spec(spec)
spec.loader.exec_module(w)
FAST = {"n": 1 << 10, "r": 8, "p": 1}  # quick scrypt for the tests (the real one: 2**15)


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_DATA_HOME", "data")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))  # ~/.ssh: the keys adding and testing a host may change
    monkeypatch.setattr(w, "SCRYPT", FAST)
    return tmp_path


def add_user(name="admin", password="correct horse battery", now=None):
    secret = w.new_totp_secret()
    with w.users_locked() as users:
        users[name] = {"password": w.hash_password(password, **FAST), "totp": secret, "totp_counter": None}
    return secret


def code(secret, offset=0):
    return w.totp(secret, int(time.time() // 30) + offset)


HEADERS = {"Host": "localhost:8443", "Origin": "https://localhost:8443", "Content-Type": "application/json"}


class FakeRunner:
    """hosts.run as the Api calls it: records the arguments, answers from a table."""

    def __init__(self, answers=None):
        self.calls, self.answers, self.inputs = [], answers or {}, []

    def __call__(self, host, args, timeout=120, input=None):
        self.calls.append((host, args))
        self.inputs.append(input)
        for prefix, answer in self.answers.items():
            if tuple(args[:len(prefix)]) == prefix:
                return answer
        return 0, json.dumps({"host": host, "args": args}), ""


def service(runner=None, **kwargs):
    return w.Service({"localhost:8443"}, api=w.Api(runner or FakeRunner()), **kwargs)


def login(svc, secret, user="admin", password="correct horse battery", offset=0):
    status, headers, body = svc.handle("POST", "/api/login", HEADERS,
                                       json.dumps({"user": user, "password": password,
                                                   "code": code(secret, offset)}).encode(), "192.0.2.1")
    return status, dict(headers), json.loads(body)


def cookie_of(headers):
    value = headers["Set-Cookie"]
    assert "Secure" in value and "HttpOnly" in value and "SameSite=Strict" in value and value.startswith("__Host-")
    return value.split(";")[0]


# --- the actions --------------------------------------------------------------------------------------------

@pytest.fixture
def logged_in():
    secret = add_user()
    runner = FakeRunner({("list",): (0, "[]", ""), ("approvals", "list"): (0, "[]", ""),
                         ("privacy-check",): (0, json.dumps([{"repository": "/home/u/src/web", "checked": True,
                                                              "refused": None, "scanned": 3, "findings": []}]), "")})
    svc = service(runner)
    _, headers, body = login(svc, secret)
    ok = {**HEADERS, "Cookie": cookie_of(headers), "X-CSRF-Token": body["csrf"]}

    def call(method, path, data=None):
        status, _, out = svc.handle(method, path, ok, json.dumps(data).encode() if data is not None else b"",
                                    "192.0.2.1")
        return status, json.loads(out)
    call.runner, call.svc = runner, svc
    return call


def frame(payload, opcode=2, fin=True, mask=b"\x01\x02\x03\x04", masked=True):
    header = bytes([(0x80 if fin else 0) | opcode])
    length = len(payload)
    flag = 0x80 if masked else 0
    if length < 126:
        header += bytes([flag | length])
    elif length < 65536:
        header += bytes([flag | 126]) + struct.pack(">H", length)
    else:
        header += bytes([flag | 127]) + struct.pack(">Q", length)
    if not masked:
        return header + payload
    return header + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(payload))


# --- the whole service over HTTPS -------------------------------------------------------------------------

@pytest.fixture
def server(home, monkeypatch):
    """The real service on 127.0.0.1 (a free port) with its own certificate; the terminal runs a stand-in."""
    if not shutil.which("openssl"):
        pytest.skip("needs openssl")
    secret = add_user()
    script = home / "fake-terminal"
    script.write_text(f"#!{sys.executable}\nimport os, sys\nprint('tty' if os.isatty(0) else 'no tty', flush=True)\n"
                      "print('size', os.get_terminal_size(0), flush=True)\n"
                      "line = sys.stdin.readline()\nprint('got', line.strip(), flush=True)\n")
    script.chmod(0o755)
    monkeypatch.setattr(w, "terminal_command", lambda query, **_: ("local", [str(script), query.get("name", "")]))
    started, holder = threading.Event(), {}

    def ready(srv):
        holder["server"] = srv
        started.set()
    thread = threading.Thread(target=w.serve, kwargs={"listen": "127.0.0.1:0", "out": lambda line: None,
                                                      "ready": ready}, daemon=True)
    thread.start()
    assert started.wait(30)
    port = holder["server"].server_address[1]
    context = ssl.create_default_context(cafile=str(w.cert_files()[0]))
    yield {"port": port, "secret": secret, "context": context, "server": holder["server"]}
    holder["server"].shutdown()


class LoopbackHTTPS(http.client.HTTPSConnection):
    """HTTPS to "localhost" (the certificate's name, the Host header the service checks) at 127.0.0.1, the one
    address the test service listens on. Resolved, "localhost" is ::1 first: http.client connected to [::1]:PORT and
    used whatever listened there - the service holds 127.0.0.1:PORT only, so any other socket of the machine may hold
    [::1] at the same port number - and went on to 127.0.0.1 only when that was refused. CI of 0.2.84 (3.13, core
    part 2): such a listener took a test's login and closed it, SSLEOFError in the handshake on an AF_INET6 socket."""

    def __init__(self, port, context, timeout=30):
        super().__init__("localhost", port, context=context, timeout=timeout)
        self._create_connection = lambda address, *args: socket.create_connection(("127.0.0.1", address[1]), *args)


def https(server, method, path, body=None, headers=None):
    connection = LoopbackHTTPS(server["port"], server["context"])
    sent = {"Origin": f"https://localhost:{server['port']}", **(headers or {})}
    if body is not None:
        sent["Content-Type"] = "application/json"
    connection.request(method, path, body=json.dumps(body) if body is not None else None, headers=sent)
    response = connection.getresponse()
    data = response.read()
    connection.close()
    return response.status, dict(response.getheaders()), data


def websocket(server, query, cookie, origin=None):
    raw = socket.create_connection(("127.0.0.1", server["port"]), timeout=30)
    sock = server["context"].wrap_socket(raw, server_hostname="localhost")
    key = base64.b64encode(os.urandom(16)).decode()
    sock.sendall((f"GET /api/terminal?{query} HTTP/1.1\r\nHost: localhost:{server['port']}\r\n"
                  f"Origin: {origin or 'https://localhost:%d' % server['port']}\r\nCookie: {cookie}\r\n"
                  f"Upgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
                  "Sec-WebSocket-Version: 13\r\n\r\n").encode())
    response = b""
    while b"\r\n\r\n" not in response:
        chunk = sock.recv(4096)
        if not chunk:
            break
        response += chunk
    head, _, rest = response.partition(b"\r\n\r\n")
    return sock, head.decode(), rest, key


def read_messages(sock, rest, until, timeout=20):
    data, text, deadline = bytearray(rest), b"", time.monotonic() + timeout
    while until not in text and time.monotonic() < deadline:
        while len(data) >= 2:
            length, start = data[1] & 0x7F, 2
            if length == 126:
                if len(data) < 4:
                    break
                length, start = struct.unpack(">H", data[2:4])[0], 4
            if len(data) < start + length:
                break
            opcode = data[0] & 0x0F
            if opcode == 2:
                text += bytes(data[start:start + length])
            del data[:start + length]
        if until in text:
            break
        chunk = sock.recv(65536)
        if not chunk:
            break
        data += chunk
    return text


# -- notifications: themed toasts instead of alert() --

WEB = ROOT / "sandbox" / "web"


# --- hosts: key files made private, the hosts' versions, their update ----------------------------------------

def private_key(path, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    marker = "PRIVATE" + " KEY-----"  # in two pieces: no key-looking line in the source (privacy check)
    path.write_text(f"-----BEGIN OPENSSH {marker}\nnot a real key\n-----END OPENSSH {marker}\n")
    path.chmod(mode)
    return path


# A small stand-in for the DOM, enough for app.js's pages (no innerHTML: it has none, so a use would fail).
FAKE_DOM = r"""
const fs = require("fs"), vm = require("vm");
class Node {
  constructor(tag) { this.tagName = tag; this.children = []; this.attributes = {}; this.listeners = {}; this.parent = null;
    this.className = ""; this.text = ""; this.hidden = false; this.disabled = false; this.dataset = {};
    const node = this; this.classList = { toggle(c, on) { const set = new Set(node.className.split(" ").filter(Boolean));
      if (on === undefined ? !set.has(c) : on) set.add(c); else set.delete(c); node.className = [...set].join(" "); },
      add(c) { this.toggle(c, true); }, remove(c) { this.toggle(c, false); } }; }
  setAttribute(k, v) { this.attributes[k] = String(v); if (k === "id") this.id = String(v); }
  getAttribute(k) { return this.attributes[k]; }
  removeAttribute(k) { delete this.attributes[k]; }
  addEventListener(type, f) { (this.listeners[type] = this.listeners[type] || []).push(f); }
  fire(type, extra) { for (const f of this.listeners[type] || []) f(Object.assign({ target: this, preventDefault() {} }, extra || {})); }
  append(...nodes) { for (let n of nodes) { if (typeof n === "string") { const t = new Node("#text"); t.text = n; n = t; }
    if (n.parent) n.remove(); n.parent = this; this.children.push(n); } }
  prepend(n) { n.parent = this; this.children.unshift(n); }
  remove() { if (this.parent) this.parent.children = this.parent.children.filter(c => c !== this); this.parent = null; }
  removeChild(n) { n.remove(); return n; }
  replaceWith(n) { const i = this.parent.children.indexOf(this); if (n.parent) n.remove(); n.parent = this.parent; this.parent.children[i] = n; this.parent = null; }
  focus() { globalThis.focused = this; }
  click() { this.fire("click"); }
  get parentNode() { return this.parent; }
  get firstChild() { return this.children[0] || null; }
  get lastElementChild() { return this.children[this.children.length - 1]; }
  get childNodes() { return this.children; }
  get isConnected() { let n = this; while (n.parent) n = n.parent; return n === body; }
  get textContent() { return this.tagName === "#text" ? this.text : this.children.map(c => c.textContent).join(""); }
  set textContent(v) { this.children = []; if (String(v) !== "") this.append(String(v)); }
  all() { const out = []; const walk = n => { out.push(n); n.children.forEach(walk); }; walk(this); return out; }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
  // ".class", or tag names ("button, input")
  querySelectorAll(sel) {
    if (sel.startsWith(".")) return this.all().filter(n => n !== this && (n.className || "").split(" ").includes(sel.slice(1)));
    const tags = sel.split(",").map(x => x.trim());
    return this.all().filter(n => n !== this && tags.includes(n.tagName));
  }
}
const body = new Node("body");
const app = new Node("div"); app.setAttribute("id", "app"); body.append(app);
const live = new Node("div"); live.setAttribute("id", "live"); body.append(live);
const nav = new Node("button");
const document = {
  body, title: "", createElement: t => new Node(t), createElementNS: (ns, t) => new Node(t),
  createTextNode: t => { const n = new Node("#text"); n.text = t; return n; },
  getElementById: id => body.all().find(n => n.id === id) || null,
  querySelector: sel => (sel === 'nav button[data-page="approvals"]' ? nav : null), querySelectorAll: () => [],
  documentElement: { style: { setProperty() {} } },
  hidden: false, listeners: {}, addEventListener(type, f) { (this.listeners[type] = this.listeners[type] || []).push(f); },
};
const calls = [], opened = [];
let answer = null, sessionLeft = null;
// ANSWER's result: data, an Error (502), { __status: N } (that status), or a Promise of one of them (a slow host)
const fetch = async (path, opts) => {
  calls.push({ method: opts.method, path, headers: opts.headers, body: opts.body });
  const data = await answer(opts.method, path, opts.body);
  const headers = { get: (name) => (name === "X-Session-Idle-Left" && sessionLeft !== null ? String(sessionLeft) : name === "X-Session-Lifetime-Left" && sessionLeft !== null ? "40000" : null) };
  if (data instanceof Error) return { status: 502, ok: false, statusText: "Bad Gateway", headers, json: async () => ({ error: data.message }) };
  if (data && data.__status) return { status: data.__status, ok: false, statusText: "", headers, json: async () => Object.assign({ error: data.__error || "log in" }, data.__confirm ? { confirm: data.__confirm } : {}, data.__code ? { code: data.__code, params: data.__params || {} } : {}) };
  return { status: 200, ok: true, headers, json: async () => data };
};
const context = vm.createContext({ document, Node, setTimeout: () => 0, clearTimeout() {}, setInterval: () => 0,
  clearInterval() {}, console, window: { open: (...args) => { opened.push(args); return null; } }, location: { host: "x", hash: "" }, localStorage: { getItem: () => null, setItem() {} }, fetch });
vm.runInContext("let __now = 1000000; Date.now = () => __now;", context);
// the page's texts first, as index.html loads them (i18n.js before app.js)
vm.runInContext(fs.readFileSync(require("path").join(require("path").dirname(process.argv[2]), "i18n.js"), "utf8"), context);
vm.runInContext(fs.readFileSync(process.argv[2], "utf8").replace(/loadThemes\(\)\.then\(render\);\s*$/, ""), context);
const settle = async () => { for (let i = 0; i < 20; i++) await new Promise(r => setImmediate(r)); };
const button = (row, text) => row.all().find(n => n.tagName === "button" && n.textContent === text);
const toasts = () => (document.getElementById("toasts") || new Node("x")).children.map(t => t.textContent);
const main = new Node("main"); main.setAttribute("id", "main"); body.append(main);
context.__main = main;
"""


def run_driver(tmp_path, source, name):
    driver = tmp_path / f"{name}.js"
    driver.write_text(source)
    run = subprocess.run(["node", str(driver), str(WEB / "app.js")], capture_output=True, text=True, timeout=60)
    assert run.returncode == 0, run.stderr
    return json.loads(run.stdout)
