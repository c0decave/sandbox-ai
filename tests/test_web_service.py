"""Split out of test_web.py: test_web_service."""
import base64  # noqa: F401
import contextlib  # noqa: F401
import hashlib  # noqa: F401
import importlib.util  # noqa: F401
import io  # noqa: F401
import json  # noqa: F401
import os  # noqa: F401
import pytest  # noqa: F401
import re  # noqa: F401
import shutil  # noqa: F401
import socket  # noqa: F401
import ssl  # noqa: F401
import struct  # noqa: F401
import subprocess  # noqa: F401
import sys  # noqa: F401
import threading  # noqa: F401
import time  # noqa: F401
from pathlib import Path  # noqa: F401
from test_web import (  # noqa: F401
    FAST, FakeRunner, HEADERS, ROOT, WEB, add_user, code, cookie_of, frame, home, https, logged_in, login,
    private_key, read_messages, server, service, w, websocket,
)


# --- WebSocket framing --------------------------------------------------------------------------------------

class Pipe:
    def __init__(self, data=b""):
        self.data, self.out = bytearray(data), bytearray()

    def read(self, count):
        chunk = bytes(self.data[:count])
        del self.data[:count]
        return chunk

    def write(self, data):
        self.out += data

    def flush(self):
        pass


def test_websocket_messages():
    big = os.urandom(70000)
    pipe = Pipe(frame(b"hello", 1) + frame(b"ab", 2, fin=False) + frame(b"cd", 0) + frame(b"!", 9) + frame(big)
                + frame(b"\x03\xe8", 8))
    ws = w.WebSocket(pipe)
    assert ws.receive() == (1, b"hello")
    assert ws.receive() == (2, b"abcd"), "fragments put together"
    assert ws.receive() == (2, big), "a ping in between was answered"
    assert pipe.out.startswith(b"\x8a\x01!"), "the pong"
    assert ws.receive()[0] == 8 and ws.closed


@pytest.mark.parametrize("data, code", [
    (frame(b"x", masked=False), 1002),                 # a browser always masks
    (frame(b"x", 0), 1002),                            # a continuation of nothing
    (frame(b"x" * 126, 9), 1002),                      # a control frame too long
    (bytes([0x82, 0xFF]) + struct.pack(">Q", 1 << 40) + b"\0" * 4, 1009),   # too big
    (bytes([0xC2, 0x81]) + b"\0" * 5, 1002),           # a reserved bit
])
def test_websocket_refuses_what_is_wrong(data, code):
    pipe = Pipe(data)
    ws = w.WebSocket(pipe)
    with pytest.raises(ConnectionError):
        ws.receive()
    assert pipe.out[0] == 0x88 and pipe.out[1] == len(pipe.out) - 2 <= 125
    assert struct.unpack(">H", pipe.out[2:4])[0] == code


def test_a_close_frame_carries_its_reason_within_a_control_frame():
    """The reason is what the page shows: UTF-8, cut to the 123 bytes a close frame has room for (never in the middle
    of a character), the code first."""
    pipe = Pipe()
    w.WebSocket(pipe).close(1008, "ä" * 100)
    assert pipe.out[0] == 0x88 and pipe.out[1] == len(pipe.out) - 2 <= 125
    assert struct.unpack(">H", pipe.out[2:4])[0] == 1008 and set(pipe.out[4:].decode()) == {"ä"}
    pipe = Pipe(bytes([0x82, 0xFF]) + struct.pack(">Q", 1 << 40) + b"\0" * 4)
    with pytest.raises(ConnectionError):
        w.WebSocket(pipe).receive()
    assert b"larger than 1 MiB" in pipe.out


def test_over_https_login_and_an_action(server):
    status, headers, body = https(server, "GET", "/")
    assert status == 200 and headers["Content-Security-Policy"].startswith("default-src 'self'")
    assert headers["X-Frame-Options"] == "DENY" and "max-age" in headers["Strict-Transport-Security"]
    assert https(server, "GET", "/api/me")[0] == 401
    status, headers, body = https(server, "POST", "/api/login", {"user": "admin", "password": "correct horse battery",
                                                                 "code": code(server["secret"])})
    assert status == 200, body
    cookie, csrf = headers["Set-Cookie"].split(";")[0], json.loads(body)["csrf"]
    status, _, body = https(server, "GET", "/api/hosts", headers={"Cookie": cookie})
    assert status == 200 and json.loads(body)[0]["name"] == "local"
    assert json.loads(w.listen_file().read_text())["port"] == server["port"]
    assert server["port"] in w.module("agent_sandbox").web_service_ports()  # what --allow-host-port refuses
    # Plain HTTP gets nothing.
    with socket.create_connection(("127.0.0.1", server["port"]), timeout=10) as plain:
        plain.sendall(b"GET / HTTP/1.1\r\nHost: localhost\r\n\r\n")
        try:
            assert b"200 OK" not in plain.recv(100)
        except (ConnectionError, socket.timeout):
            pass
    # A body that is too big is refused before it is read.
    status, _, _ = https(server, "POST", "/api/logout", headers={"Cookie": cookie, "X-CSRF-Token": csrf,
                                                                 "Content-Length": str(w.BODY_LIMIT + 1)})
    assert status in (413, 400)


def test_a_terminal_over_a_websocket(server):
    status, headers, body = https(server, "POST", "/api/login", {"user": "admin", "password": "correct horse battery",
                                                                 "code": code(server["secret"])})
    cookie, csrf = headers["Set-Cookie"].split(";")[0], json.loads(body)["csrf"]
    # Without the CSRF token, from another origin, without the cookie: no terminal.
    for query, sent_cookie, origin in [("host=local&kind=attach&name=web", cookie, None),
                                       (f"host=local&kind=attach&name=web&csrf={csrf}", cookie, "https://evil.example"),
                                       (f"host=local&kind=attach&name=web&csrf={csrf}", "x=y", None)]:
        sock, head, _, _ = websocket(server, query, sent_cookie, origin)
        assert not head.startswith("HTTP/1.1 101"), head
        sock.close()
    sock, head, rest, key = websocket(server, f"host=local&kind=attach&name=web&csrf={csrf}&cols=120&rows=40", cookie)
    assert head.startswith("HTTP/1.1 101"), head
    accept = base64.b64encode(hashlib.sha1((key + w.WS_GUID).encode()).digest()).decode()
    assert f"Sec-WebSocket-Accept: {accept}" in head
    text = read_messages(sock, rest, b"lines=40")
    assert b"tty" in text and b"no tty" not in text and b"columns=120, lines=40" in text, text
    sock.sendall(frame(b"hello from the browser\r", 2))
    text = read_messages(sock, b"", b"got hello from the browser")
    assert b"got hello from the browser" in text, text
    # The command ended: the service closes the WebSocket (a close frame, then the connection).
    rest = b""
    try:
        while True:
            chunk = sock.recv(4096)
            if not chunk:
                break
            rest += chunk
    except (ConnectionError, socket.timeout, ssl.SSLError):
        pass
    assert b"\x88\x02\x03\xe8" in rest, rest
    sock.close()


def test_the_terminals_page_lists_every_running_start():
    """Terminals: every running start of the host (however it began), attachable ones open with one click (one tab
    per start), the others say why (list --json's attach_why); refreshed with the page's poll."""
    script = (Path(w.__file__).parent / "web" / "app.js").read_text()
    page = script.split("// --- terminals")[1]
    assert "refreshTerminalStarts" in page and 'hostPath("/starts")' in page and "s.attachable" in page
    assert 'if (state.page === "terminals") refreshTerminalStarts(' in script
    for why in ("foreground", "paused", "mcp", "stopped", "damaged"):
        assert f"  {why}: " in page
    assert "--no-tmux" in page and "t.key === key && !t.closed" in page


def test_the_page_offers_the_network_of_a_start_and_the_presets():
    script = (Path(w.__file__).parent / "web" / "app.js").read_text()
    assert "/net/${encodeURIComponent(name)}" in script and 'hostPath("/presets", host)' in script
    assert '["--preset", id, ' in script and "git_login" in script and "host_ports" in script


def test_the_page_has_a_bridges_page_for_every_hosts_sessions():
    """The Bridges page: every bridge of the service's machine and its hosts (bridge list --hosts), Show, Resume and
    Revoke where the bridge is (HOST:ID), and New bridge with the running sessions of every host as HOST:NAME,
    checked by the launcher's dry run before it is confirmed and made."""
    script = (Path(w.__file__).parent / "web" / "app.js").read_text()
    page = script.split("pages.bridges = ")[1].split("pages.vpn = ")[0]
    assert '["bridges", N_("Bridges")]' in script and 'const BRIDGE_HOST = "local"' in script
    assert 'hostPath("/bridges", BRIDGE_HOST)' in page and "dry_run: true" in page and "confirm: true" in page
    assert page.index("dry_run: true") < page.index("confirmIn(confirmBox"), "the warnings are shown before it is made"
    assert "`${s.host}:${s.name}`" in script and "bridgePlacement(a.value, b.value)" in page


def test_the_bridge_routes_take_only_what_the_command_takes(logged_in):
    """Every value of a bridge is checked before anything runs: names and ids as bridge add|show|revoke take them,
    capabilities without a comma or a control character, the ask mode, the observer's actions, --until and the
    limits; nothing that reads as an option."""
    bad = [{"a": "-x", "b": "web", "allow": ["message"]}, {"a": "web", "b": "me@ct2:docs", "allow": ["message"]},
           {"a": "web", "b": "docs", "allow": []}, {"a": "web", "b": "docs", "allow": ["shell"]},
           {"a": "web", "b": "docs", "allow": ["files:ro:a,b"]}, {"a": "web", "b": "docs", "allow": ["files:ro:a\nb"]},
           {"a": "web", "b": "docs", "allow": ["message"], "ask": "always"},
           {"a": "web", "b": "docs", "allow": ["watch"], "observer_actions": ["shell"]},
           {"a": "web", "b": "docs", "allow": ["message"], "until": "--now"},
           {"a": "web", "b": "docs", "allow": ["message"], "limits": {"rate": "-1"}},
           {"a": "web", "b": "docs", "allow": ["message"], "limits": {"shell": "1"}}]
    for body in bad:
        status, out = logged_in("POST", "/api/hosts/local/bridges", {**body, "confirm": True})
        assert status == 400, (body, out)
    for ident in ("0123abc", "--all", "CT2:0123abcd", "me@ct2:0123abcd"):
        import urllib.parse
        status, _ = logged_in("POST", f"/api/hosts/local/bridges/{urllib.parse.quote(ident, safe='')}/revoke",
                              {"confirm": True})
        assert status in (400, 404), ident
    assert logged_in.runner.calls == [], "nothing ran"
    status, out = logged_in("POST", "/api/hosts/local/bridges", {"a": "ct1:web", "b": "ct2:docs",
                                                                  "allow": ["files:rw:/work/src", "watch"],
                                                                  "observer_actions": ["pause", "alert", "pause"],
                                                                  "dry_run": True})
    assert status == 200 and logged_in.runner.calls == [("local", [
        "bridge", "add", "ct1:web", "ct2:docs", "--allow=files:rw:/work/src,watch", "--ask=first",
        "--observer-actions=pause,alert", "--dry-run", "--json"])], "a dry run makes nothing: no confirmation"


def test_the_page_has_a_vpn_page_that_sends_only_names_of_secrets():
    script = (Path(w.__file__).parent / "web" / "app.js").read_text()
    assert '["vpn", N_("VPN profiles")]' in script and "pages.vpn" in script and 'hostPath("/vpn")' in script
    assert "no key passes through this page" in script and 'type: "password"' not in script.split("pages.vpn")[1].split("pages.llm")[0]
THEMES = json.loads((WEB / "themes.json").read_text())["themes"]


def luminance(color):
    color = color.lstrip("#")
    if len(color) == 3:
        color = "".join(c * 2 for c in color)

    def channel(i):
        value = int(color[i:i + 2], 16) / 255
        return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4
    return 0.2126 * channel(0) + 0.7152 * channel(2) + 0.0722 * channel(4)


def contrast(a, b):
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def badge_sign(background, colors):
    """The colour app.js gives the sign on a toast's badge: the most readable of these on BACKGROUND."""
    candidates = [colors["accent_text"], colors["base"], colors["text"], "#000000", "#ffffff"]
    return max(candidates, key=lambda c: contrast(c, background))


def test_the_page_shows_results_and_errors_as_toasts_not_alerts():
    script = (WEB / "app.js").read_text()
    css = (WEB / "app.css").read_text()
    assert "alert(" not in script, "errors and results are toasts in the theme, not the browser's dialog"
    assert "window.confirm" not in script and " confirm(`" not in script, "confirmations are asked in the page"
    assert "function toast(level, title, text, options)" in script
    toast = script.split("function toast(")[1].split("\n}")[0]
    assert "role:" not in toast and "say(" in toast, "told through the page's one live region, not a role of its own"
    assert ".innerHTML" not in script and "insertAdjacentHTML" not in script and "outerHTML" not in script
    for level, colour in (("success", "--ok"), ("warning", "--warn"), ("error", "--bad")):
        assert f".toast.{level} {{ --level: var({colour});" in css, level
    assert ".notice.warn" in css


@pytest.mark.parametrize("name", sorted(THEMES))
def test_toasts_are_readable_in_every_theme(name):
    """The toast's background is the theme's base colour: title and text in its text colours, the level as bar,
    border and badge (3:1 for those against the base, as for controls), the badge's sign at 4.5:1 on the badge."""
    colors, status = THEMES[name]["colors"], THEMES[name]["status"]
    assert contrast(colors["text"], colors["base"]) >= 4.5 and contrast(colors["secondary"], colors["base"]) >= 4.5
    levels = {"info": colors["accent"], "success": status["ok"], "warning": status["warn"], "error": status["bad"]}
    for level, colour in levels.items():
        assert contrast(colour, colors["base"]) >= 3.0, (name, level, colour)
        assert contrast(badge_sign(colour, colors), colour) >= 4.5, (name, level, colour)
    assert len({levels["info"], levels["warning"], levels["error"]}) == 3, "the levels look different"
    for level in ("warning", "error"):  # the inline notices colour their text with the level's colour
        assert contrast(levels[level], colors["base"]) >= 4.5, (name, level)


TOAST_DRIVER = r"""
const fs = require("fs"), vm = require("vm");
class Node {
  constructor(tag) { this.tagName = tag; this.children = []; this.attributes = {}; this.listeners = {}; this.parent = null;
    this.className = ""; this.text = ""; }
  setAttribute(k, v) { this.attributes[k] = String(v); if (k === "id") this.id = String(v); }
  getAttribute(k) { return this.attributes[k]; }
  addEventListener(type, f) { (this.listeners[type] = this.listeners[type] || []).push(f); }
  fire(type) { for (const f of this.listeners[type] || []) f({ target: this }); }
  append(...nodes) { for (const n of nodes) { n.parent = this; this.children.push(n); } }
  prepend(n) { n.parent = this; this.children.unshift(n); }
  remove() { if (this.parent) this.parent.children = this.parent.children.filter(c => c !== this); this.parent = null; }
  get lastElementChild() { return this.children[this.children.length - 1]; }
  get textContent() { return this.tagName === "#text" ? this.text : this.children.map(c => c.textContent).join(""); }
  set textContent(v) { this.children = []; if (String(v) !== "") { const t = new Node("#text"); t.text = String(v); this.append(t); } }
  find(cls) { if ((this.className || "").split(" ").includes(cls)) return this;
    for (const c of this.children) { const f = c.find && c.find(cls); if (f) return f; } return null; }
  findTag(tag) { if (this.tagName === tag) return this;
    for (const c of this.children) { const f = c.findTag && c.findTag(tag); if (f) return f; } return null; }
}
const body = new Node("body");
const live = new Node("div"); live.setAttribute("id", "live"); body.append(live);
const all = () => { const out = []; const walk = n => { out.push(n); n.children.forEach(walk); }; walk(body); return out; };
const document = {
  body, createElement: t => new Node(t),
  createTextNode: t => { const n = new Node("#text"); n.text = t; return n; },
  getElementById: id => all().find(n => n.id === id) || null,
  querySelector: () => null, querySelectorAll: () => [], documentElement: { style: { setProperty() {} } },
};
let now = 0, timers = [];
const setTimeout = (f, ms) => { const t = { f, at: now + ms, id: timers.length + 1 }; timers.push(t); return t.id; };
const clearTimeout = id => { timers = timers.filter(t => t.id !== id); };
const advance = ms => { now += ms; for (const t of timers.filter(t => t.at <= now)) { clearTimeout(t.id); t.f(); } };
const context = vm.createContext({ document, Node, setTimeout, clearTimeout, console, window: {}, location: { host: "x" },
  localStorage: { getItem: () => null, setItem() {} }, fetch: () => Promise.reject(new Error("offline")) });
const source = fs.readFileSync(process.argv[2], "utf8").replace(/loadThemes\(\)\.then\(render\);\s*$/, "");
vm.runInContext(fs.readFileSync(require("path").join(require("path").dirname(process.argv[2]), "i18n.js"), "utf8"), context);
vm.runInContext(source, context);
const box = () => document.getElementById("toasts");
const result = {};
const t1 = context.toast("warning", "<b>asks</b>", "<img src=x onerror=alert(1)>", { action: ["Open approvals", () => { result.acted = true; }] });
result.said = live.textContent;
result.warning = { role: t1.getAttribute("role") || null, cls: t1.className, title: t1.find("title").textContent,
  text: t1.find("text").textContent, textNodes: t1.find("text").children.map(c => c.tagName),
  label: t1.find("sr-only").textContent, glyphHidden: t1.find("glyph").getAttribute("aria-hidden") };
const e1 = context.toast("error", "failed", "exit status 1");
result.error = { role: e1.getAttribute("role") || null, first: box().children[0] === e1, said: live.textContent };
result.unknown = context.toast("nonsense", "x", "").className;
advance(4000);
t1.fire("mouseenter"); advance(8000); result.keptWhileHovered = box().children.includes(t1);
t1.fire("mouseleave"); advance(8001); result.closedAfter = !box().children.includes(t1);
result.errorStays = box().children.includes(e1);
e1.find("close").fire("click"); result.closedByButton = !box().children.includes(e1);
const t2 = context.toast("info", "i", "", { action: ["Go", () => { result.acted = true; }] });
t2.find("actions").findTag("button").fire("click"); result.actionClosed = !box().children.includes(t2);
for (let i = 0; i < 6; i++) context.toast("error", `e${i}`, "");
result.count = box().children.length; result.newest = box().children[0].find("title").textContent;
result.signs = {};
for (const [name, theme] of Object.entries(JSON.parse(fs.readFileSync(process.argv[3], "utf8")).themes)) {
  const c = theme.colors, s = theme.status;
  result.signs[name] = [c.accent, s.ok, s.warn, s.bad].map(bg => context.readableOn(bg, [c.accent_text, c.base, c.text, "#000000", "#ffffff"]));
}
console.log(JSON.stringify(result));
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_toasts_in_the_page(tmp_path):
    """app.js's toast() in node with a small stand-in for the DOM: told through the one live region, plain text,
    closing on its own (not
    errors, not under the pointer), the close button, the action, at most four, and the badge's sign colour."""
    driver = tmp_path / "toasts.js"
    driver.write_text(TOAST_DRIVER)
    run = subprocess.run(["node", str(driver), str(WEB / "app.js"), str(WEB / "themes.json")], capture_output=True,
                         text=True, timeout=60)
    assert run.returncode == 0, run.stderr
    result = json.loads(run.stdout)
    assert result["said"] == "Warning: <b>asks</b>. <img src=x onerror=alert(1)>", "said once, as text"
    assert result["warning"] == {"role": None, "cls": "toast warning", "title": "<b>asks</b>",
                                 "text": "<img src=x onerror=alert(1)>", "textNodes": ["#text"],
                                 "label": "Warning: ", "glyphHidden": "true"}, "plain text, never markup"
    assert result["error"] == {"role": None, "first": True, "said": "Error: failed. exit status 1"}
    assert result["unknown"] == "toast info"
    assert result["keptWhileHovered"] and result["closedAfter"], "closes after 8 s, not while under the pointer"
    assert result["errorStays"] and result["closedByButton"], "an error stays until it is closed"
    assert result["acted"] and result["actionClosed"]
    assert result["count"] == 4 and result["newest"] == "e5"
    for name, signs in result["signs"].items():
        c, s = THEMES[name]["colors"], THEMES[name]["status"]
        assert signs == [badge_sign(bg, c) for bg in (c["accent"], s["ok"], s["warn"], s["bad"])], name


# -- themes and fonts of the desktop app --

EDITOR_THEMES = ("solarized_dark", "solarized_light", "dracula", "nord", "gruvbox_dark", "one_dark",
                 "catppuccin_mocha", "catppuccin_latte", "tokyo_night")


def test_the_editor_themes_and_the_font_lists_are_exported():
    """themes.json: the app's themes (also the editor themes, with every colour key of the others) and the fonts its
    settings offer, each with how to get it (the app's tests/test_theme.py checks that both are the app's)."""
    data = json.loads((WEB / "themes.json").read_text())
    keys = set(THEMES["light"]["colors"])
    for name in EDITOR_THEMES:
        assert keys <= set(THEMES[name]["colors"]) and set(THEMES[name]["status"]) == {"ok", "warn", "bad", "muted"}
    for kind, must in (("ui", {"Inter", "IBM Plex Sans", "Noto Sans", "Cantarell"}),
                       ("mono", {"JetBrains Mono", "Fira Code", "Cascadia Code", "Hack", "DejaVu Sans Mono"})):
        fonts = data["fonts"][kind]
        assert must <= {family for family, _ in fonts} and all(isinstance(how, str) and how for _, how in fonts)
        assert all(family.replace(" ", "").isascii() and family.replace(" ", "").isalnum() for family, _ in fonts)


def test_the_page_downloads_no_fonts():
    """No font comes from another host: the page's own (web/fonts) by @font-face from its folder, nothing else."""
    script, css = (WEB / "app.js").read_text(), (WEB / "app.css").read_text()
    assert "FontFace" not in script
    assert re.findall(r"url\(([^)]*)\)", css) and all(re.fullmatch(r'"fonts/[A-Za-z-]+\.woff2"', url)
                                                      for url in re.findall(r"url\(([^)]*)\)", css))
    assert "(not installed)" in script and "To get it: " in script


FONTS_DRIVER = r"""
const fs = require("fs"), vm = require("vm");
const props = {};
const style = { setProperty: (k, v) => { props[k] = v; }, removeProperty: (k) => { delete props[k]; } };
const DEFAULT_MONO = '"JetBrains Mono", "Fira Code", "DejaVu Sans Mono", monospace';
const stored = { "sandbox-ai-font-ui": "IBM Plex Sans", "sandbox-ai-font-mono": "Hack", "sandbox-ai-theme": "dracula" };
// Only Hack is installed: text set in it has another width than in any generic family.
const canvas = { getContext: () => ({ font: "", measureText(text) { return { width: this.font.includes('"Hack"') ? 120 : 100 }; } }) };
const document = { createElement: t => (t === "canvas" ? canvas : {}), documentElement: { style }, body: { classList: { toggle() {} } } };
const getComputedStyle = () => ({ getPropertyValue: k => (k === "--mono" ? (props["--mono"] || ` ${DEFAULT_MONO}`) : (props[k] || "")) });
const context = vm.createContext({ document, getComputedStyle, console, window: {}, location: { host: "x" }, setTimeout, clearTimeout,
  localStorage: { getItem: k => (k in stored ? stored[k] : null), setItem(k, v) { stored[k] = String(v); } },
  fetch: () => Promise.reject(new Error("offline")) });
const source = fs.readFileSync(process.argv[2], "utf8").replace(/loadThemes\(\)\.then\(render\);\s*$/, "");
// i18n.js first, as the page loads it (app.js's tables of texts use its N_ and t)
vm.runInContext(fs.readFileSync(require("path").join(require("path").dirname(process.argv[2]), "i18n.js"), "utf8"), context);
vm.runInContext(source, context);
const data = JSON.parse(fs.readFileSync(process.argv[3], "utf8"));
vm.runInContext(`state.themes = ${JSON.stringify(data.themes)}; state.fontLists = ${JSON.stringify(data.fonts)};
  state.terminals = [{ term: { options: {} }, fits: 0, fit() { this.fits++; } }];`, context);
const terminal = () => vm.runInContext("[state.terminals[0].term.options.fontFamily, state.terminals[0].fits]", context);
const result = {};
context.applyTheme("dracula");
result.chosen = { font: props["--font"], mono: props["--mono"], terminal: terminal() };
result.installed = [context.fontInstalled("Hack"), context.fontInstalled("Iosevka")];
context.chooseFont("mono", "");
result.theirs = { mono: props["--mono"] === undefined ? null : props["--mono"], stored: stored["sandbox-ai-font-mono"], terminal: terminal() };
context.chooseFont("ui", '"; } body { background: url(https://x.example/) } /*');
result.refused = props["--font"];
context.chooseFont("reading", "opendyslexic");
result.reading = { help: props["--reading"], page: props["--reading-all"], mono: props["--mono"] === undefined ? null : props["--mono"],
  stored: stored["sandbox-ai-font-reading"] };
context.chooseFont("reading", "comic");
result.readingRefused = [props["--reading"] === undefined, props["--reading-all"] === undefined];
console.log(JSON.stringify(result));
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_chosen_fonts_become_css_variables(tmp_path):
    """app.js in node: the fonts chosen in this browser go before the theme's (--font) and the page's monospace
    fonts (--mono, also open terminals'), ending in a generic family; the theme's again when none is chosen; a name
    that is not one of the list is ignored; installed fonts are told by their width, nothing is loaded."""
    driver = tmp_path / "fonts.js"
    driver.write_text(FONTS_DRIVER)
    run = subprocess.run(["node", str(driver), str(WEB / "app.js"), str(WEB / "themes.json")], capture_output=True,
                         text=True, timeout=60)
    assert run.returncode == 0, run.stderr
    result = json.loads(run.stdout)
    default_mono = '"JetBrains Mono", "Fira Code", "DejaVu Sans Mono", monospace'
    sans = ", ".join(f if f == "sans-serif" else f'"{f}"' for f in THEMES["dracula"]["font"]["families"])
    assert result["chosen"]["font"] == f'"IBM Plex Sans", {sans}' and result["chosen"]["font"].endswith("sans-serif")
    assert result["chosen"]["mono"] == f'"Hack", {default_mono}'
    assert result["chosen"]["terminal"] == [f'"Hack", {default_mono}', 1], "open terminals follow and are fitted"
    assert result["installed"] == [True, False]
    assert result["theirs"] == {"mono": None, "stored": "", "terminal": [default_mono, 2]}
    assert result["refused"] == sans and "url(" not in result["refused"]
    # the reading font (the app's setting reading_font): the whole page and its help, the monospace font stays
    assert result["reading"] == {"help": '"OpenDyslexic"', "page": f'"OpenDyslexic", {sans}', "mono": None,
                                 "stored": "opendyslexic"}
    assert result["readingRefused"] == [True, True], "a name not of the list is the theme's font"


def test_a_removed_or_reset_user_loses_its_sessions_at_once():
    """sandbox-ai web user remove|reset end the running service's sessions of that user at their next request,
    also while they keep being used (they would otherwise live up to 12 hours)."""
    secret = add_user()
    svc = service(FakeRunner({("list",): (0, "[]", "")}))
    _, headers, body = login(svc, secret)
    ok = {**HEADERS, "Cookie": cookie_of(headers), "X-CSRF-Token": body["csrf"]}
    assert svc.handle("GET", "/api/me", ok, b"", "192.0.2.1")[0] == 200
    with w.users_locked() as users:  # what `user reset` does: a new password and TOTP secret
        users["admin"] = {"password": w.hash_password("another one entirely", **FAST), "totp": w.new_totp_secret(),
                          "totp_counter": None}
    assert svc.handle("GET", "/api/me", ok, b"", "192.0.2.1")[0] == 401
    assert svc.handle("GET", "/api/me", ok, b"", "192.0.2.1")[0] == 401, "gone, not only refused once"
    secret = add_user()
    _, headers, body = login(svc, secret)
    ok = {**HEADERS, "Cookie": cookie_of(headers), "X-CSRF-Token": body["csrf"]}
    assert svc.handle("GET", "/api/me", ok, b"", "192.0.2.1")[0] == 200
    with w.users_locked() as users:  # `user remove`
        del users["admin"]
    assert svc.handle("GET", "/api/me", ok, b"", "192.0.2.1")[0] == 401


# The close frame a terminal gets when its session ends: 1008, and why (the page shows it).
SESSION_CLOSE = bytes([0x88, 2 + len(w.SESSION_ENDED.encode())]) + b"\x03\xf0" + w.SESSION_ENDED.encode()


def test_an_open_terminal_ends_when_its_user_is_removed(server):
    """A terminal opened before `sandbox-ai web user remove` (or a logout, or the session's limits) does not run on:
    it is checked every few seconds and closed with 1008."""
    status, headers, body = https(server, "POST", "/api/login", {"user": "admin", "password": "correct horse battery",
                                                                 "code": code(server["secret"])})
    cookie, csrf = headers["Set-Cookie"].split(";")[0], json.loads(body)["csrf"]
    sock, head, rest, _ = websocket(server, f"host=local&kind=attach&name=web&csrf={csrf}", cookie)
    assert head.startswith("HTTP/1.1 101"), head
    read_messages(sock, rest, b"size")  # the stand-in waits for input now
    with w.users_locked() as users:
        del users["admin"]
    sock.settimeout(15)
    received = b""
    try:
        while SESSION_CLOSE not in received:  # a close frame with 1008 and why
            chunk = sock.recv(4096)
            if not chunk:
                break
            received += chunk
    except (ConnectionError, socket.timeout, ssl.SSLError):
        pass
    assert SESSION_CLOSE in received, received[-100:]
    sock.close()


def test_a_client_that_never_says_hello_holds_no_one_up(server):
    """The TLS handshake runs in the connection's thread: one silent TCP client does not stop the others."""
    silent = socket.create_connection(("127.0.0.1", server["port"]), timeout=30)
    try:
        started = time.monotonic()
        status, _, _ = https(server, "GET", "/")
        assert status == 200 and time.monotonic() - started < 10
    finally:
        silent.close()


def test_parallel_logins_are_checked_one_at_a_time(monkeypatch):
    """Tries sent at once are checked in turn, so the failures count before the next try: a known password gives a
    handful of TOTP guesses per lockout, not one per request."""
    import threading
    secret = add_user()
    svc = service(FakeRunner(), limiter=w.Limiter(free=3))
    checked, real = [], w.check_totp
    monkeypatch.setattr(w, "check_totp", lambda *a, **k: checked.append(1) or real(*a, **k))
    statuses = []

    def guess(index):
        body = json.dumps({"user": "admin", "password": "correct horse battery", "code": f"{index:06d}"}).encode()
        statuses.append(svc.handle("POST", "/api/login", HEADERS, body, "192.0.2.9")[0])
    threads = [threading.Thread(target=guess, args=(i,)) for i in range(12)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    assert len(checked) <= 3, f"{len(checked)} codes were checked"
    assert statuses.count(429) >= 9


# --- nothing waits for good ------------------------------------------------------------------------


def terminal_session(server):
    """A logged-in session with an open terminal: (socket, the session's record in the service)."""
    status, headers, body = https(server, "POST", "/api/login", {"user": "admin", "password": "correct horse battery",
                                                                 "code": code(server["secret"])})
    cookie, csrf = headers["Set-Cookie"].split(";")[0], json.loads(body)["csrf"]
    sock, head, rest, _ = websocket(server, f"host=local&kind=attach&name=web&csrf={csrf}", cookie)
    assert head.startswith("HTTP/1.1 101"), head
    (session,) = w.Handler.service.sessions.items.values()
    return sock, rest, session


def terminals_end(session, timeout):
    deadline = time.monotonic() + timeout
    while session["terminals"] and time.monotonic() < deadline:
        time.sleep(0.1)
    return session["terminals"] == 0


def test_an_open_terminal_ends_when_its_session_is_idle(server):
    """The terminal's check that its session still lives must not count as the user's activity: else a session with
    an open terminal never reaches its idle limit (the page's own requests are what keeps it)."""
    sock, rest, session = terminal_session(server)
    read_messages(sock, rest, b"size")  # the stand-in waits for input now
    w.Handler.service.sessions.idle = 3  # no request comes from the page from here on
    sock.settimeout(15)
    received = b""
    try:
        while SESSION_CLOSE not in received:  # a close frame with 1008 and why
            chunk = sock.recv(4096)
            if not chunk:
                break
            received += chunk
    except (ConnectionError, socket.timeout, ssl.SSLError):
        pass
    assert SESSION_CLOSE in received, "the terminal outlived its idle session"
    sock.close()


def test_a_terminal_whose_browser_vanished_ends(server, monkeypatch):
    """A browser that is gone without closing (sleep, a lost network) answers no ping: its terminal ends after the
    read deadline instead of running on, with its slot of TERMINALS_PER_SESSION, up to the session's 12 hours."""
    monkeypatch.setattr(w, "WS_PING", 0.3, raising=False)
    monkeypatch.setattr(w, "WS_DEADLINE", 1.5, raising=False)
    sock, _, session = terminal_session(server)
    try:
        assert terminals_end(session, 10), "the terminal of a browser that is gone runs on"
    finally:
        sock.close()


def test_a_browser_that_reads_nothing_does_not_hold_its_terminal(server, home, monkeypatch):
    """A client that sends but never reads: the output thread's write times out and the client is dropped, instead
    of blocking for good with the send lock held (which also holds the pong and the close)."""
    monkeypatch.setattr(w, "WS_PING", 0.3, raising=False)
    monkeypatch.setattr(w, "WS_DEADLINE", 1.5, raising=False)
    chatty = home / "chatty-terminal"
    chatty.write_text(f"#!{sys.executable}\nimport sys\nwhile True:\n    sys.stdout.write('x' * 65536)\n")
    chatty.chmod(0o755)
    monkeypatch.setattr(w, "terminal_command", lambda query, **_: ("local", [str(chatty)]))
    sock, _, session = terminal_session(server)
    stop = threading.Event()

    def keys():
        while not stop.wait(0.2):
            try:
                sock.sendall(frame(b"k", 2))
            except (OSError, ValueError):
                return
    sender = threading.Thread(target=keys, daemon=True)
    sender.start()
    try:
        assert terminals_end(session, 15), "a client that reads nothing holds its terminal for good"
    finally:
        stop.set()
        sender.join(5)
        sock.close()


def test_a_quiet_terminal_whose_browser_answers_the_pings_stays_open(server, monkeypatch):
    """The read deadline is no idle limit: a browser that is there answers the service's pings (as browsers do on
    their own), and its quiet terminal stays open past WS_DEADLINE."""
    monkeypatch.setattr(w, "WS_PING", 0.3, raising=False)
    monkeypatch.setattr(w, "WS_DEADLINE", 1.5, raising=False)
    sock, rest, session = terminal_session(server)
    sock.settimeout(0.5)
    data, pings, deadline = bytearray(rest), 0, time.monotonic() + 4
    try:
        while time.monotonic() < deadline:
            with contextlib.suppress(socket.timeout):
                data += sock.recv(65536)
            while len(data) >= 2 and len(data) >= 2 + (data[1] & 0x7F):
                opcode, length = data[0] & 0x0F, data[1] & 0x7F
                if opcode == 9:
                    pings += 1
                    sock.sendall(frame(bytes(data[2:2 + length]), 10))  # the pong
                del data[:2 + length]
        assert pings >= 3 and session["terminals"] == 1, (pings, session["terminals"])
    finally:
        sock.close()


def test_an_answer_to_a_question_gets_more_time_than_the_approvals_wait(logged_in, monkeypatch):
    """`sandbox-ai approvals allow ID --scope always` waits up to approvals.VERIFY_WAIT for the sandbox before it
    remembers the answer: the web call must not be stopped before that (the "always" would be lost)."""
    timeouts = []
    real = logged_in.runner

    def runner(host, args, timeout=120, input=None):
        timeouts.append(timeout)
        return real(host, args, timeout, input)
    logged_in.svc.api.runner = runner
    status, out = logged_in("POST", "/api/hosts/ct1/approvals/12-3-4", {"decision": "allow", "scope": "always",
                                                                       "confirm": True})
    assert status == 200, out
    approvals = w.module("approvals")
    assert timeouts[-1] >= approvals.VERIFY_WAIT + 30, timeouts


def test_every_state_of_the_questions_of_every_host_and_an_answer_without_confirmation(logged_in, monkeypatch):
    """The Approvals page's tabs (user 2026-11-17): GET /api/approvals/all asks every host for its questions in every
    state (`approvals list --state all --json`; a host whose sandbox-ai is known to be older than 0.1.98: its open
    ones); an answer, also "always", goes as clicked (no {"confirm": true}); ask-again has a route of its own."""
    hosts = w.module("hosts")
    hosts.save({"ct1": hosts.check("ct1", {"ssh": "admin@192.0.2.10"})})
    asked = []

    def runner(host, args, timeout=120, input=None):
        asked.append((host, args))
        if args[:2] == ["approvals", "list"]:
            return 0, json.dumps([{"id": "1-1", "kind": "connect", "question": "connect to a.org:443",
                                   "state": "timeout", "answerable": True, "actions": ["allow", "deny"]}]), ""
        return 0, "done", ""
    logged_in.svc.api.runner = runner
    monkeypatch.setattr(hosts, "older_than", lambda host, since: "0.1.97" if host == "ct1" else None)
    status, out = logged_in("GET", "/api/approvals/all")
    assert status == 200, out
    assert sorted(args for _, args in asked) == [["approvals", "list", "--json"],
                                                 ["approvals", "list", "--json", "--state", "all"]]
    assert ("local", ["approvals", "list", "--json", "--state", "all"]) in asked, "an older ct1: its open ones"
    assert {q["host"] for q in out["questions"]} == {"local", "ct1"} and out["questions"][0]["state"] == "timeout"
    del asked[:]
    status, out = logged_in("POST", "/api/hosts/local/approvals/12-3-4", {"decision": "deny", "scope": "always"})
    assert status == 200, out
    assert asked == [("local", ["approvals", "deny", "12-3-4", "--scope", "always"])]
    del asked[:]
    status, out = logged_in("POST", "/api/hosts/local/approvals/12-3-4/ask-again", {})
    assert status == 200 and asked == [("local", ["approvals", "ask-again", "12-3-4"])]
    assert logged_in("POST", "/api/hosts/local/approvals/-x/ask-again", {})[0] == 400


def test_the_questions_of_every_host_come_together_and_a_failing_host_is_named(logged_in, monkeypatch):
    """GET /api/approvals asks every host (this machine and each of `sandbox-ai hosts`) at once, each with its own
    time limit: the questions with their host (a question cannot name another host for itself), and why a host
    could not be asked, without holding up the others."""
    hosts = w.module("hosts")
    hosts.save({name: hosts.check(name, {"ssh": f"admin@192.0.2.{i}"}) for i, name in enumerate(("ct1", "ct2", "ct3",
                                                                                                    "slow"), 10)})
    monkeypatch.setattr(w, "APPROVALS_HOST_SECONDS", 1)
    asked, release = [], threading.Event()

    def runner(host, args, timeout=120, input=None):
        asked.append((host, args, timeout))
        if host == "local":
            return 0, json.dumps([{"id": "1-1", "run": "web", "kind": "dns", "question": "look up pypi.org",
                                   "timeout": 60, "seconds_left": 42, "max_scope": "always"}]), ""
        if host == "ct1":
            return 0, json.dumps([{"id": "2-1", "host": "local", "kind": "browser", "url": "https://example.org/x",
                                   "seconds_left": 9, "max_scope": "once"}, "not a question"]), ""
        if host == "ct2":
            return 255, "", "ssh: connect to host 192.0.2.11 port 22: Connection refused\x1b[2J"
        if host == "slow":
            release.wait(10)
            return 0, "[]", ""
        return 0, json.dumps({"not": "a list"}), ""
    logged_in.svc.api.runner = runner
    started = time.monotonic()
    status, out = logged_in("GET", "/api/approvals")
    release.set()
    assert status == 200, out
    assert time.monotonic() - started < 9, "a host that does not answer holds nobody up"
    assert out["questions"] == [
        {"id": "1-1", "run": "web", "kind": "dns", "question": "look up pypi.org", "timeout": 60, "seconds_left": 42,
         "max_scope": "always", "host": "local"},
        {"id": "2-1", "host": "ct1", "kind": "browser", "url": "https://example.org/x", "seconds_left": 9,
         "max_scope": "once"}]
    assert set(out["errors"]) == {"ct2", "ct3", "slow"}
    assert "Connection refused" in out["errors"]["ct2"] and "\x1b" not in out["errors"]["ct2"]
    assert "not a list of questions" in out["errors"]["ct3"] and "1 seconds" in out["errors"]["slow"]
    assert sorted(host for host, _, _ in asked) == ["ct1", "ct2", "ct3", "local", "slow"]
    assert all(args == ["approvals", "list", "--json"] and timeout == 1 for _, args, timeout in asked)
    # Only this machine: one host, nothing else asked.
    hosts.save({})
    del asked[:]
    assert logged_in("GET", "/api/approvals")[1]["errors"] == {} and [h for h, _, _ in asked] == ["local"]


# Every action of NEEDS_CONFIRM with a request that needs it, and the one command it runs once confirmed (None: the
# hosts list on the service's machine). Without {"confirm": true} it is refused, and nothing but the read its check
# needs (READS) reaches the host.
CONFIRM_CASES = {
    # a file a run changed put back as it was at the start (sandbox-ai workspace review RUN --restore PATH)
    "workspace-restore": ("POST", "/api/hosts/ct1/workspace-review/restore",
                          {"log_dir": "/srv/logs/app", "run": "claude-1a2b", "path": "/work/package.json"},
                          ["workspace", "review", "claude-1a2b", "--log-dir=/srv/logs/app",
                           "--restore=/work/package.json", "--yes", "--json"]),
    # an MCP server's pin: the list seen last pinned, or the pin dropped (sandbox-ai mcp tools NAME)
    "mcp-pin-repin": ("POST", "/api/hosts/ct1/mcp-tools/repin", {"project": "/srv/app", "server": "files"},
                      ["mcp", "tools", "files", "--repin", "--json", "--project=/srv/app"]),
    # (a list the hidden-text checker found something in: pinned anyway, its own question - dead-end R30b)
    "mcp-pin-findings": ("POST", "/api/hosts/ct1/mcp-tools/repin", {"project": "/srv/app", "server": "files",
                                                                    "force": True, "confirm": True},
                         ["mcp", "tools", "files", "--repin", "--force", "--json", "--project=/srv/app"]),
    "mcp-pin-forget": ("POST", "/api/hosts/ct1/mcp-tools/forget", {"project": "/srv/app", "server": "files"},
                       ["mcp", "tools", "files", "--forget", "--json", "--project=/srv/app"]),
    # a start's workspaces put back as a checkpoint holds them, and a checkpoint removed (sandbox-ai checkpoint)
    "checkpoint-restore": ("POST", "/api/hosts/ct1/checkpoints/20261117-120000-abcdef/restore", {},
                           ["checkpoint", "restore", "20261117-120000-abcdef", "--yes", "--json"]),
    "checkpoint-delete": ("POST", "/api/hosts/ct1/checkpoints/20261117-120000-abcdef/delete", {},
                          ["checkpoint", "delete", "20261117-120000-abcdef", "--yes"]),
    # a start's folder - its HOME as the agent left it - written as one archive (sandbox-ai session export)
    "login-import": ("POST", "/api/hosts/ct1/session-logins/import",
                     {"agent": "claude", "name": "web", "fingerprint": "abcdef12"},
                     ["login", "claude", "--from-session", "web", "--yes", "--expect=abcdef12", "--json"]),
    # credentials edited in place and given to a sandbox that runs (2026-11-19): each asked first
    "login-give": ("POST", "/api/hosts/ct1/session-logins/give",
                   {"run": "web", "agent": "codex", "fingerprint": "abcdef12"},
                   ["login", "give", "web", "codex", "--yes", "--expect=abcdef12", "--json"]),
    # what in a session's HOME wins over its login file, taken out (login give RUN --unshadow: 2026-12-30)
    "login-unshadow": ("POST", "/api/hosts/ct1/session-logins/unshadow", {"run": "web", "agent": "claude"},
                       ["login", "give", "web", "claude", "--unshadow", "--yes", "--json"]),
    # Claude Code's setup token (sandbox-ai login claude --setup-token): one kept already replaced, or forgotten
    "setup-token-replace": ("POST", "/api/hosts/ct1/claude-setup-token", {"token": "sk-ant-oat01-" + "x" * 40},
                            ["login", "claude", "--setup-token"]),
    "setup-token-forget": ("POST", "/api/hosts/ct1/claude-setup-token", {"forget": True},
                           ["login", "claude", "--setup-token", "--logout"]),
    "login-edit": ("POST", "/api/hosts/ct1/git-logins/edit", {"url": "https://github.com", "user": "alice"},
                   ["git-logins", "edit", "--user=alice", "--", "https://github.com"]),
    "secret-rename": ("POST", "/api/hosts/ct1/secrets/GH_TOKEN/rename", {"new": "GH_PUSH"},
                      ["secrets", "rename", "GH_TOKEN", "GH_PUSH"]),
    "secret-send": ("POST", "/api/hosts/ct1/secrets/GH_TOKEN/send", {"host": "ct2"},
                    ["secrets", "send", "GH_TOKEN", "ct2", "--yes"]),
    "session-export": ("POST", "/api/hosts/ct1/starts/web/session-export", {"path": "/srv/out/web.tar.gz"},
                       ["session", "export", "web", "--json", "--", "/srv/out/web.tar.gz"]),
    # the same with its logins and keys (--include-secrets), and the text of a file marked as a login or key
    "session-export-secrets": ("POST", "/api/hosts/ct1/starts/web/session-export",
                               {"path": "/srv/out/web.tar.gz", "include_secrets": True},
                               ["session", "export", "web", "--json", "--include-secrets", "--yes", "--",
                                "/srv/out/web.tar.gz"]),
    # an archive of session export taken as a session there (its check needs no confirmation), and a session's
    # network approvals granted again at a duplicate (or an import)
    "session-import": ("POST", "/api/hosts/ct1/session-import", {"path": "/srv/in/web.tar.gz", "as": "web-2",
                                                                 "map": [["/home/me/w", "/srv/w"]]},
                       ["session", "import", "--json", "--as", "web-2", "--map=/home/me/w=/srv/w", "--yes", "--",
                        "/srv/in/web.tar.gz"]),
    "session-grant-approvals": ("POST", "/api/hosts/ct1/starts/web/session-duplicate",
                                {"new": "web-2", "grant_approvals": True},
                                ["session", "duplicate", "web", "web-2", "--json", "--grant-approvals", "--yes"]),
    # a session to another host, relayed by the service's machine (sandbox-ai session copy HOST:NAME TARGET)
    "session-transfer": ("POST", "/api/hosts/ct1/starts/web/transfer", {"to": "local"},
                         ["session", "copy", "ct1:web", "local", "--fix"]),
    "show-secret-file": ("POST", "/api/hosts/ct1/starts/web/session-files/.git-credentials/secret", {},
                         ["session", "files", "web", "--json", "--file=.git-credentials", "--show-secret"]),
    # a bundle from elsewhere written here (sandbox-ai board import): its plan (check) needs no confirmation
    "board-import": ("POST", "/api/hosts/ct1/board-import", {"bundle": {"schema": "sandbox-ai-bundle"}, "check": False},
                     ["board", "import", "-", "--json", "--yes"]),
    "start-stop": ("POST", "/api/hosts/ct1/starts/web/stop", {}, ["stop", "web"]),
    "start-delete": ("POST", "/api/hosts/ct1/starts/web/delete", {}, ["delete", "web", "--yes"]),
    "gc": ("POST", "/api/hosts/ct1/gc", {"older_than": 7}, ["gc", "--json", "--older-than=7"]),
    # an item of the storage check's plan (sandbox-ai gc --check): its own gc command, nothing else
    "storage-apply": ("POST", "/api/hosts/ct1/gc/apply", {"argv": ["gc", "--only", "--caches", "--home", "web", "--yes"]},
                      ["gc", "--only", "--caches", "--home", "web", "--yes", "--json"]),
    "approval-keep": ("POST", "/api/hosts/ct1/approvals/1-2/keep", {"run": "web"},
                      ["packages", "allow", "pypi:requests", "--project", "/home/u/web"]),
    "approval-forget": ("POST", "/api/hosts/ct1/remembered/forget", {"project": "/home/u/web", "entry": "pypi.org"},
                        ["approvals", "forget", "/home/u/web", "pypi.org"]),
    "defaults-lower": ("POST", "/api/hosts/ct1/defaults", {"key": "mode", "value": "low"},
                       ["defaults", "set", "mode", '"low"']),
    "net-allow": ("POST", "/api/hosts/ct1/net/web", {"op": "allow", "dns": True}, ["net", "allow", "web", "--dns",
                                                                                   "--json"]),
    # its own question (CONFIRM_KEYS: confirm_shared_wildcard), beside the net-allow one the body carries
    "shared-wildcard": ("POST", "/api/hosts/ct1/net/web", {"op": "allow", "allow_host": ["*.blob.core.windows.net"],
                                                         "confirm": True},
                        ["net", "allow", "web", "--allow-shared-wildcard=*.blob.core.windows.net", "--json"]),
    "net-untaint": ("POST", "/api/hosts/ct1/net/web/untaint", {}, ["net", "untaint", "web"]),
    "net-resume-writes": ("POST", "/api/hosts/ct1/net/web/resume-writes", {}, ["net", "resume-writes", "web"]),
    # a laxer security mode for a running start (its dry run, a read, says it is one), and a restart with a mode
    "mode-laxer": ("POST", "/api/hosts/ct1/mode/web", {"mode": "low"}, ["mode", "web", "low", "--yes", "--json"]),
    "mode-restart": ("POST", "/api/hosts/ct1/mode/web", {"mode": "high", "restart": True},
                     ["mode", "web", "high", "--yes", "--restart", "--json"]),
    # Pentest Mode on for a running start (sandbox-ai pentest NAME on): every restriction lifted at once, asked first
    "pentest-mode": ("POST", "/api/hosts/ct1/pentest/web", {"on": True}, ["pentest", "web", "on", "--yes", "--json"]),
    "workspace-writable": ("POST", "/api/hosts/ct1/workspaces/web", {"directory": "/home/u/src", "read_only": False},
                           ["workspace", "add", "web", "/home/u/src", "--json"]),
    "workspace-force": ("POST", "/api/hosts/ct1/workspaces/web/remove", {"workspace": "other", "force": True},
                        ["workspace", "remove", "web", "other", "--force"]),
    "device-add": ("POST", "/api/hosts/ct1/devices/web", {"device": "/dev/ttyUSB0"}, ["devices", "add", "web",
                                                                                     "/dev/ttyUSB0"]),
    # 8g now: a huge value is no limit either
    "limits-raise": ("POST", "/api/hosts/ct1/limits/web", {"memory": "999999t"}, ["limits", "web", "--memory=999999t"]),
    "host-remove": ("DELETE", "/api/hosts/ct1", {}, None),
    "vpn-remove": ("DELETE", "/api/hosts/ct1/vpn/home", {}, ["vpn", "remove", "home"]),
    "llm-remove": ("DELETE", "/api/hosts/ct1/llm/gpu", {}, ["llm", "remove", "gpu"]),
    "kit-delete": ("DELETE", "/api/hosts/ct1/kits/team", {}, ["kits", "delete", "--yes", "--", "team"]),
    "browser-stop": ("DELETE", "/api/hosts/ct1/starts/web/browser", {}, ["browser", "stop", "--json", "--", "web"]),
    "kit-remove": ("POST", "/api/hosts/ct1/kits/team/remove-plugin", {"plugin": "egm@sandbox-ai"},
                   ["kits", "remove-plugin", "--", "team", "egm@sandbox-ai"]),
    "secret-delete": ("DELETE", "/api/hosts/ct1/secrets/GITEA_TOKEN", {}, ["secrets", "delete", "GITEA_TOKEN"]),
    "secret-replace": ("POST", "/api/hosts/ct1/secrets/GITEA_TOKEN", {"secret": "glpat-new"},
                       ["secrets", "set", "GITEA_TOKEN"]),
    "kit-add": ("POST", "/api/hosts/ct1/kits/team/add-plugin", {"plugin": "egm@sandbox-ai"},
                ["kits", "add-plugin", "--", "team", "egm@sandbox-ai"]),
    "memory-add": ("POST", "/api/hosts/ct1/agent-parts-import", {"parts": ["claude:memory:-p/notes.md"],
                                                                 "project": "/home/u/web"},
                   ["kits", "host-import", "--project=/home/u/web", "--", "claude:memory:-p/notes.md"]),
    # skills, subagents, commands and plugins for a running start, and its agent started again inside (kits_live.py)
    "kits-attach": ("POST", "/api/hosts/ct1/starts/web/kits-live", {"kit": "review"},
                    ["kits", "attach", "web", "review", "--json"]),
    "kits-detach": ("POST", "/api/hosts/ct1/starts/web/kits-live/remove", {"name": "fresh"},
                    ["kits", "detach", "web", "fresh", "--json"]),
    "agent-restart": ("POST", "/api/hosts/ct1/starts/web/agent-restart", {},
                      ["kits", "restart-agent", "web", "--json"]),
    "agents-add": ("POST", "/api/hosts/ct1/starts/web/agents", {"agent": "codex"},
                   ["agents", "add", "--json", "--", "web", "codex"]),
    "browser-start": ("POST", "/api/hosts/ct1/starts/web/browser", {"kind": "chromium"},
                      ["browser", "start", "--json", "--", "web", "chromium"]),
    "service-add": ("POST", "/api/hosts/ct1/starts/web/services", {"spec": "db:image=postgres,port=5432"},
                    ["service", "add", "--json", "--", "web", "db:image=postgres,port=5432"]),
    "team-from-session": ("POST", "/api/hosts/ct1/starts/web/team", {}, ["team", "from-session", "--json", "--", "web"]),
    "team-member-add": ("POST", "/api/hosts/ct1/teams/crew/members", {"agent": "codex"},
                        ["team", "add-member", "--no-login-question", "--json", "--", "crew", "codex"]),
    "team-member-remove": ("POST", "/api/hosts/ct1/teams/crew/members/remove", {"member": "codex"},
                           ["team", "remove-member", "--json", "--", "crew", "codex"]),
    "mcp-attach": ("POST", "/api/hosts/ct1/mcp/files/attach", {"start": "web"},
                   ["mcp", "attach", "files", "web", "--json"]),
    "mcp-restart": ("POST", "/api/hosts/ct1/mcp/files/attach", {"start": "web", "restart": True},
                    ["mcp", "attach", "files", "web", "--json", "--restart"]),
    "host-edit": ("POST", "/api/hosts/ct1", {"ssh": "admin@192.0.2.99"}, None),
    # run by this machine's sandbox-ai (it reaches the host over SSH)
    "host-install": ("POST", "/api/hosts/ct1/install", {"mode": "system", "prefix": "/opt/sai"},
                     ["hosts", "install", "ct1", "--system", "--prefix=/opt/sai", "--from-here", "--json"]),
    # run by this machine's sandbox-ai too: the host's own sandbox-ai uninstall of the installation chosen
    "host-uninstall": ("POST", "/api/hosts/ct1/uninstall", {"installation": "user", "purge": True},
                       ["hosts", "uninstall", "ct1", "--json", "--installation", "user", "--purge", "--yes"]),
    # a login of that host's web interface forgotten (sandbox-ai web user remove NAME): the Hosts page's Web logins
    "web-user-remove": ("POST", "/api/hosts/ct1/web-users/ana/remove", {}, ["web", "user", "remove", "ana"]),
    # the parity actions
    "project-trust": ("POST", "/api/hosts/ct1/projects/trust", {"path": "/home/u/web/.sandbox-ai.json", "digest": "a" * 64},
                      ["wizard", "trust", "/home/u/web/.sandbox-ai.json", "--digest=" + "a" * 64]),
    "project-forget": ("POST", "/api/hosts/ct1/projects/forget", {"path": "/home/u/web/.sandbox-ai.json"},
                       ["wizard", "forget", "/home/u/web/.sandbox-ai.json"]),
    "mcp-stop": ("POST", "/api/hosts/ct1/mcp/files/stop", {}, ["mcp", "stop", "files"]),
    # a server taken out of the host's mcp.json (sandbox-ai mcp remove; dead-end round R01: there was none)
    "mcp-remove": ("POST", "/api/hosts/ct1/mcp/files/remove", {}, ["mcp", "remove", "files", "--yes", "--json"]),
    "mcp-update": ("POST", "/api/hosts/ct1/mcp-update", {"names": ["files"]},
                   ["mcp", "update", "files", "--json", "--yes"]),
    # what runs and has an update (sandbox-ai outdated, mcp restart, the modes of what runs)
    "mcp-instance-restart": ("POST", "/api/hosts/ct1/mcp/files/restart", {"older": True},
                             ["mcp", "restart", "files", "--json", "--older"]),
    # a target released for a running server (sandbox-ai mcp allow; tests/test_web_mcp_targets.py)
    "mcp-allow": ("POST", "/api/hosts/ct1/mcp/files/allow", {"kind": "tcp", "value": "10.0.0.5:22"},
                  ["mcp", "allow", "files", "--allow-tcp=10.0.0.5:22", "--json"]),
    "outdated-update": ("POST", "/api/hosts/ct1/outdated", {"update": True},
                        ["outdated", "--update", "--yes", "--json", "--no-images"]),  # (images: the page's terminal)
    "outdated-mode": ("POST", "/api/hosts/ct1/outdated-mode", {"category": "toolchain", "mode": "auto"},
                      ["defaults", "set", "toolchain_update_mode", "auto"]),
    "mcp-detach": ("POST", "/api/hosts/ct1/starts/web/mcp-live/remove", {"server": "files"},
                   ["mcp", "detach", "files", "web", "--live", "--json"]),
    "mcp-unsigned": ("POST", "/api/hosts/ct1/mcp", {"entry": "hub:binwalk", "unsigned": True},
                     ["mcp", "add", "--unsigned", "hub:binwalk"]),
    # built from its source (no signed image in its catalog yet): that commit and source archive only, unsigned - its
    # own question (confirm_build) beside the add's ({"confirm": true}: a server of that name replaced, asked first)
    # a build toolchain mounted into a running start (its registries opened), and a detach forced while it is used
    "toolchain-add": ("POST", "/api/hosts/ct1/toolchains/web", {"toolchain": "go"},
                      ["toolchain", "attach", "web", "go", "--json"]),
    # a live SSH session of a run ended (sandbox-ai ssh-keys kill RUN SESSION)
    "ssh-session-end": ("POST", "/api/hosts/ct1/ssh/sessions/agent-run/s0001/end", {},
                        ["ssh-keys", "kill", "agent-run", "s0001"]),
    "toolchain-force": ("POST", "/api/hosts/ct1/toolchains/web/remove", {"toolchain": "go", "force": True},
                        ["toolchain", "detach", "web", "go", "--force"]),
    "mcp-build": ("POST", "/api/hosts/ct1/mcp", {"entry": "jadx", "build": True, "commit": "1" * 40,
                                                 "source_sha256": "a" * 64, "confirm": True},
                  ["mcp", "add", "--build", "--commit=" + "1" * 40, "--source-sha256=" + "a" * 64, "--yes", "jadx"]),
    "mcp-writable-mount": ("POST", "/api/hosts/ct1/mcp", {"entry": "duckduckgo", "mounts": [
        {"target": "/data", "host": "/home/u/data", "mode": "rw"}]}, ["mcp", "add", "--mount=/data=/home/u/data:rw",
                                                                     "duckduckgo"]),
    "mcp-lan": ("POST", "/api/hosts/ct1/mcp", {"entry": "web-fetch", "network": "lan"},
                ["mcp", "add", "--network=lan", "web-fetch"]),
    "mcp-internet": ("POST", "/api/hosts/ct1/mcp", {"entry": "web-fetch", "network": "internet"},
                     ["mcp", "add", "--network=internet", "web-fetch"]),
    "git-login-add": ("POST", "/api/hosts/ct1/git-logins", {"url": "https://git.example.org", "secret": "GITEA_TOKEN"},
                      ["git-logins", "add", "--secret=GITEA_TOKEN", "https://git.example.org"]),
    "login-remove": ("DELETE", "/api/hosts/ct1/identities/work", {}, ["identities", "remove", "work"]),
    "notify-add": ("POST", "/api/hosts/ct1/notify", {"name": "phone", "kind": "ntfy", "topic": "alerts-4f9c2a7b1d"},
                   ["notify", "add", "--ntfy=https://ntfy.sh/alerts-4f9c2a7b1d", "--events=questions,alarms",
                    "--when=away", "--detail=normal", "--rate=60", "--", "phone"]),
    "notify-remove": ("POST", "/api/hosts/ct1/notify/phone/remove", {}, ["notify", "remove", "phone"]),
    "schedule-add": ("POST", "/api/hosts/ct1/schedules", {"name": "nightly", "at": "02:30", "agent": "claude",
                                                         "prompt": "Review"},
                     ["schedule", "add", "--at=02:30", "--prompt=Review", "--ask=off", "--missed=once", "nightly", "--",
                      "claude"]),
    "schedule-remove": ("POST", "/api/hosts/ct1/schedules/nightly/remove", {}, ["schedule", "remove", "nightly"]),
    "schedule-timer": ("POST", "/api/hosts/ct1/schedules-timer", {"on": True}, ["schedule", "enable"]),
    "update-mode": ("POST", "/api/hosts/ct1/update-mode", {"mode": "auto"}, ["update", "mode", "auto", "--json"]),
    "net-keep": ("POST", "/api/hosts/ct1/net/web/keep", {}, ["net", "show", "web", "--keep"]),
    "start-restart": ("POST", "/api/hosts/ct1/starts/web/resume", {"restart": True}, ["resume", "--restart", "web"]),
    "canary-tokens": ("POST", "/api/hosts/ct1/canaries/claude-1/tokens", {},
                      ["canaries", "list", "claude-1", "--tokens", "--json"]),
    "canary-resume": ("POST", "/api/hosts/ct1/canaries/claude-1/resume", {}, ["canaries", "resume", "claude-1"]),
    "llm-insecure": ("POST", "/api/hosts/ct1/llm", {"name": "gw", "kind": "vllm", "url": "http://203.0.113.5:8000",
                                                    "insecure_http": True},
                     ["llm", "add", "gw", "--kind", "vllm", "--url", "http://203.0.113.5:8000", "--insecure-http"]),
    "vpn-socks": ("POST", "/api/hosts/ct1/vpn", {"name": "tor", "kind": "tor", "socks": True},
                  ["vpn", "add", "tor", "--tor", "--socks"]),
    # round 4: a replacement of an LLM server or a VPN profile, teams, images
    "llm-replace": ("POST", "/api/hosts/ct1/llm", {"name": "gw", "kind": "vllm", "url": "https://gw.example.org",
                                                   "replace": True},
                    ["llm", "add", "gw", "--kind", "vllm", "--url", "https://gw.example.org", "--replace"]),
    # for all hosts (llm share): the key to a host that has none from this share yet; unsharing
    "llm-share-key": ("POST", "/api/hosts/ct1/llm/gw/share", {"shared": True, "key_to": ["lab"]},
                      ["llm", "share", "gw", "--key-to", "lab"]),
    "llm-unshare": ("POST", "/api/hosts/ct1/llm/gw/share", {"shared": False}, ["llm", "unshare", "gw"]),
    "vpn-replace": ("POST", "/api/hosts/ct1/vpn", {"name": "mv", "kind": "mullvad", "secret": "MULLVAD",
                                                   "force": True},
                    ["vpn", "add", "mv", "--mullvad", "--account-secret=MULLVAD", "--force"]),
    "team-stop": ("POST", "/api/hosts/ct1/teams/review/stop", {}, ["team", "stop", "review"]),
    "team-delete": ("DELETE", "/api/hosts/ct1/teams/review", {}, ["team", "delete", "review", "--yes"]),
    "image-file": ("POST", "/api/hosts/ct1/images/data/extend", {"add_files": [
        {"source": "/home/u/tool.sh", "target": "/usr/local/bin/tool", "mode": "0755"}]},
                   ["images", "extend", "data", "--add-file=/home/u/tool.sh:/usr/local/bin/tool:0755", "--json"]),
    "image-remove": ("POST", "/api/hosts/ct1/images/data/remove", {}, ["images", "remove", "data"]),
    # review 5 L9: replacing a login or an MCP server's definition
    "login-replace": ("POST", "/api/hosts/ct1/publish-logins", {"kind": "npm", "secret": "NPM_TOKEN"},
                      ["publish-logins", "add", "--secret=NPM_TOKEN", "npm"]),
    "mcp-replace": ("POST", "/api/hosts/ct1/mcp", {"entry": "duckduckgo", "as": "files"},
                    ["mcp", "add", "--as=files", "duckduckgo"]),
    # session bridges (0.1.98): made (its dry run needs no confirmation), revoked, resumed - also one of a host
    "bridge-add": ("POST", "/api/hosts/ct1/bridges", {"a": "web", "b": "ct2:docs", "allow": ["message"]},
                   ["bridge", "add", "web", "ct2:docs", "--allow=message", "--ask=first", "--json"]),
    "bridge-revoke": ("POST", "/api/hosts/ct1/bridges/0123abcd/revoke", {}, ["bridge", "revoke", "0123abcd"]),
    "bridge-resume": ("POST", "/api/hosts/ct1/bridges/ct2:0123abcd/resume", {},
                      ["bridge", "resume", "ct2:0123abcd"]),
    # MCP servers of another host copied to ct1 (0.1.98): run here (it reaches both); its check needs no confirmation
    "mcp-copy": ("POST", "/api/hosts/ct1/mcp-copy", {"from": "local", "names": ["files"]},
                 ["mcp", "copy", "files", "--from", "local", "--to", "ct1", "--json"]),
    # a running start may spend more than its budgets (sandbox-ai spend raise)
    "spend-raise": ("POST", "/api/hosts/ct1/spend/web/raise", {"usd": "5"}, ["spend", "raise", "web", "5"]),
    "dns-lists-allow": ("POST", "/api/hosts/ct1/dns-lists/allow", {"names": ["ads.example.com"], "everywhere": True},
                        ["dns-lists", "allow", "ads.example.com", "--everywhere"]),
    # a package allowed past the package guard's age and new-name checks (sandbox-ai packages allow)
    "package-allow": ("POST", "/api/hosts/ct1/packages/allow", {"specs": ["pypi:requests@2.32.0"], "everywhere": True},
                      ["packages", "allow", "pypi:requests@2.32.0", "--everywhere"]),
    # a file of this browser over one that is in a sandbox's folder (the upload is made for the case: an_upload)
    "file-replace": ("POST", "/api/hosts/ct1/folder-put", {"root": "/home/u/proj", "name": "notes.md", "replace": True},
                     ["folder", "put", "--root", "/home/u/proj", "--replace", "--json", "--", "notes.md"]),
    # a prompt of the host's library written over (sandbox-ai prompts save --force), one deleted
    "prompt-replace": ("POST", "/api/hosts/ct1/prompts", {"name": "mine", "kind": "task", "text": "go", "force": True},
                       ["prompts", "save", "mine", "--kind", "task", "--appends", "--force", "--file", "-"]),
    "prompt-delete": ("POST", "/api/hosts/ct1/prompts/delete", {"name": "mine"}, ["prompts", "delete", "mine"]),
    # the supply-chain check asks the registries and osv.dev about the project's packages (offline, it asks nothing)
    "supply-chain-online": ("POST", "/api/hosts/ct1/supply-chain", {"path": "/srv/app", "online": True},
                            ["supply-chain", "check", "/srv/app", "--json", "--fail-on", "never", "--online"]),
}
# The actions whose command runs on this machine, not on the host they are about.
RUN_HERE = {"host-install", "host-uninstall", "mcp-copy", "session-transfer"}
READS = (["defaults", "show", "--json"], ["limits", "web", "--show", "--json"], ["secrets", "list"],
         ["publish-logins", "list", "--json"], ["identities", "show", "--json", "work"], ["mcp", "list", "--json"],
         ["llm", "show", "gw", "--json"], ["mode", "web", "low", "--dry-run", "--json"],
         ["approvals", "list", "--json"], ["list", "--json"], ["login", "--status", "--json"])
# The POST routes that end, remove or weaken nothing (each of the others names its NEEDS_CONFIRM actions): a new route
# has to be put here or in the table, deliberately.
SAFE_POSTS = {r"/api/hosts/(?P<host>[^/]+)/approvals/(?P<id>[^/]+)/callback",  # (the allowed login's one callback)
              r"/api/hosts/(?P<host>[^/]+)/spend-limit",  # (a limit on what later runs may spend: it only narrows)
              r"/api/hosts/(?P<host>[^/]+)/rules-check",  # (reads the rulesets: nothing changed)
              # (the human's own text into a live SSH session of a run, as the app's Sessions page sends it)
              r"/api/hosts/(?P<host>[^/]+)/ssh/sessions/(?P<run>[^/]+)/(?P<session>[^/]+)/type",
              r"/api/vendor",  # (xterm.js, pinned and SHA-512 checked: the page's terminals; sandbox-ai web vendor)
              # (a running start's ARTEX console behind this service's login: a proxy, nothing changed there)
              r"/api/hosts/(?P<host>[^/]+)/starts/(?P<name>[^/]+)/artex/open",
              r"/api/hosts/(?P<host>[^/]+)/connections",  # (reads the proxy's log: the answers and the TLS debug records)
              r"/api/hosts/(?P<host>[^/]+)/dns-lists/enable", r"/api/hosts/(?P<host>[^/]+)/dns-lists/disable",
              r"/api/hosts/(?P<host>[^/]+)/dns-lists/sync", r"/api/hosts/(?P<host>[^/]+)/dns-lists/mute",
              r"/api/hosts/(?P<host>[^/]+)/dns-lists/forget",
              # (the package guard: its list fetched anew, a package looked up, an allowed one taken back - narrower)
              r"/api/hosts/(?P<host>[^/]+)/packages/update", r"/api/hosts/(?P<host>[^/]+)/packages/check",
              r"/api/hosts/(?P<host>[^/]+)/packages/forget", 
              # (an upload nobody uses dropped; a folder's names read; a new file put there - one that is there is
              # asked: file-replace -; what a sandbox wrote made the user's own again; a prompt read)
              r"/api/uploads/(?P<id>[^/]+)/drop", r"/api/hosts/(?P<host>[^/]+)/folder-list",
              r"/api/hosts/(?P<host>[^/]+)/folder-own", r"/api/hosts/(?P<host>[^/]+)/prompts/show",
              # (a chooser of a path on a host: a folder's names read; a new empty folder made in the folder listed -
              # nothing is given to a sandbox by either)
              r"/api/hosts/(?P<host>[^/]+)/folder-browse", r"/api/hosts/(?P<host>[^/]+)/folder-make",
              r"/api/hosts", r"/api/hosts-status", r"/api/hosts/(?P<host>[^/]+)/test",
              # (weekly review R3-A: a new sandbox with a session's own settings - no rule loosened; a source a
              # canary paused is the canary's question there -, a preset of yours made of them (a taken id refused),
              # a saved option taken out for its later starts - narrower)
              r"/api/hosts/(?P<host>[^/]+)/starts/(?P<name>[^/]+)/new-from",
              r"/api/hosts/(?P<host>[^/]+)/starts/(?P<name>[^/]+)/preset",
              r"/api/hosts/(?P<host>[^/]+)/starts/(?P<name>[^/]+)/options",
              # (a running start's kill switch, R15: a cut only takes away; off gives back only what the run's own
              # rules let it reach - the app's Kill switch menu does both without a question too)
              r"/api/hosts/(?P<host>[^/]+)/net/(?P<name>[^/]+)/cut",
              r"/api/hosts/(?P<host>[^/]+)/fix-plan",  # (what a start lacks: read only, nothing is made)
              r"/api/hosts/(?P<host>[^/]+)/starts/(?P<name>[^/]+)/fix-plan",  # (the same of a resume: read only)
              # (where a session's folders would go on another host: asked of it, nothing is made or sent)
              r"/api/hosts/(?P<host>[^/]+)/starts/(?P<name>[^/]+)/transfer-plan",
              # (the folders at a place on that host, for choosing one: names only)
              r"/api/hosts/(?P<host>[^/]+)/starts/(?P<name>[^/]+)/transfer-folders",
              # what ssh refused, fixed from the page (dead-end round 2, W1): a changed host key is trusted only
              # with the fingerprints the review showed ("seen": its own yes, checked against what the host shows
              # now); the key login puts this machine's public key there with the password typed for it
              r"/api/hosts/(?P<host>[^/]+)/host-key", r"/api/hosts/(?P<host>[^/]+)/ssh-key",
              r"/api/hosts/(?P<host>[^/]+)/ssh-key/unlock",
              # (mcp check: each server started as a start would, asked for its tools, stopped again if the check
              # started it - nothing ends that was running, nothing is removed or weakened)
              r"/api/hosts/(?P<host>[^/]+)/mcp-check",
              r"/api/hosts/(?P<host>[^/]+)/starts/(?P<name>[^/]+)/export",
              r"/api/hosts/(?P<host>[^/]+)/starts/(?P<name>[^/]+)/session-files-search",  # (a search: read only)
              # ARTEX's console password of a running start, on the page's Show password only (a POST: never in a
              # URL, a cache or a log of GETs): read only, as `sandbox-ai artex console` says it - nothing changes
              r"/api/hosts/(?P<host>[^/]+)/starts/(?P<name>[^/]+)/artex/password",
              r"/api/hosts/(?P<host>[^/]+)/starts/(?P<name>[^/]+)/checkpoints",
              r"/api/hosts/(?P<host>[^/]+)/update", r"/api/hosts/(?P<host>[^/]+)/starts/(?P<name>[^/]+)/rename",
              r"/api/hosts/(?P<host>[^/]+)/uninstall-plan",  # (the host's uninstall --dry-run: read only)
              r"/api/hosts/(?P<host>[^/]+)/llm/(?P<name>[^/]+)/check",
              r"/api/hosts/(?P<host>[^/]+)/vpn/(?P<name>[^/]+)/check", r"/api/hosts/(?P<host>[^/]+)/kits",
              r"/api/hosts/(?P<host>[^/]+)/devices/(?P<name>[^/]+)/remove",
              # (a service of a running start restarted, its files listed, its logs read: nothing ends for good)
              r"/api/hosts/(?P<host>[^/]+)/starts/(?P<name>[^/]+)/services/restart",
              r"/api/hosts/(?P<host>[^/]+)/starts/(?P<name>[^/]+)/services/files",
              r"/api/hosts/(?P<host>[^/]+)/starts/(?P<name>[^/]+)/services/logs",
              # an agent added while it runs ended again: it narrows (agents remove)
              r"/api/hosts/(?P<host>[^/]+)/starts/(?P<name>[^/]+)/agents/remove",
              # a service added while it runs taken out again: it narrows (service remove)
              r"/api/hosts/(?P<host>[^/]+)/starts/(?P<name>[^/]+)/services/remove",
              # Keep records a decision and writes no file; show only reads
              r"/api/hosts/(?P<host>[^/]+)/workspace-review/keep", r"/api/hosts/(?P<host>[^/]+)/mcp-tools/show",
              # whose HTTPS and HTTP the proxy reads the name of first (net peek): either way nothing passes that is
              # not asked about - on, a name is asked; off, an address
              r"/api/hosts/(?P<host>[^/]+)/net/(?P<name>[^/]+)/peek"} | {
    r"/api/hosts/(?P<host>[^/]+)" + tail for tail in (
        "/projects/review", "/mcp-catalog", "/git-logins/check", "/publish-logins/check",
        # a phone channel's test message; the web interface's address in the messages
        "/notify/(?P<name>[^/]+)/test", "/notify-link",
        # a schedule added (asked first) runs now, pauses or goes on: as its human set it up
        "/schedules/(?P<name>[^/]+)/run", "/schedules/(?P<name>[^/]+)/pause", "/schedules/(?P<name>[^/]+)/resume",
        "/identities", "/identities-check", "/identities/(?P<name>[^/]+)", "/presets/(?P<name>[^/]+)/check",
        "/preset-dirs/remove", "/logs", "/privacy-check", "/activity", "/demo-device/start", "/demo-device/stop",
        "/teams/(?P<name>[^/]+)/post", "/images-new", "/images-recipe", "/images/(?P<target>[^/]+)/check",
        # the primary password of the secrets: unlocking needs the password itself, locking and a first password
        # protect more than before
        "/vault/unlock", "/vault/lock", "/vault/new",
        # an answer to a question (or a change of one), "always" included, goes as clicked; the page offers Undo
        "/approvals/(?P<id>[^/]+)", "/approvals/(?P<id>[^/]+)/ask-again")}


@pytest.fixture
def confirming(logged_in):
    """A service whose host ct1 has a start with 8g of memory, a secret GITEA_TOKEN and the default defaults."""
    hosts = w.module("hosts")
    hosts.save({"ct1": hosts.check("ct1", {"ssh": "root@192.0.2.10"})})
    logged_in.runner.answers[("limits", "web", "--show")] = (0, json.dumps({"memory": 8 << 30, "memory_high": None,
                                                                            "cpus": 2.0, "pids": 4096}), "")
    logged_in.runner.answers[("secrets", "list")] = (0, "NAME         STORE\nGITEA_TOKEN  file\n", "")
    logged_in.runner.answers[("defaults", "show")] = (0, json.dumps({"values": {}, "canary_default": ["credentials",
                                                                                                     "home"]}), "")
    logged_in.runner.answers[("publish-logins", "list")] = (0, json.dumps([{"kind": "npm", "host": "registry.npmjs.org",
                                                                            "secret": "OLD_TOKEN"}]), "")
    logged_in.runner.answers[("identities", "show")] = (0, json.dumps({"git": [{"url": "https://git.example.org",
                                                                                "user": "u", "secret": "S"}],
                                                                       "publish": []}), "")
    logged_in.runner.answers[("mcp", "list")] = (0, json.dumps([{"name": "files"}]), "")
    logged_in.runner.answers[("supply-chain", "check")] = (0, json.dumps({"version": 1, "findings": []}), "")
    # (sandbox-ai mode web low --dry-run: laxer than its medium, so the change is asked first)
    logged_in.runner.answers[("mode", "web", "low", "--dry-run")] = (0, json.dumps({
        "was": "medium", "mode": "low", "confirm": True, "refused": None,
        "opens": [{"kind": "hosts", "values": ["pypi.org"], "text": "HTTPS to pypi.org"}]}), "")
    logged_in.runner.answers[("board", "import")] = (0, json.dumps({"problems": [], "board": "demo"}), "")
    # (the package guard's question 1-2 of the run web, whose project is /home/u/web)
    logged_in.runner.answers[("approvals", "list")] = (0, json.dumps([{"id": "1-2", "run": "web", "package": {
        "allow": "sandbox-ai packages allow pypi:requests"}}]), "")
    logged_in.runner.answers[("list",)] = (0, json.dumps([{"name": "web", "run": "web", "workspace": "/home/u/web"}]), "")
    # (a Claude setup token kept there: a new one replaces it only after a yes)
    logged_in.runner.answers[("login", "--status", "--json")] = (0, json.dumps({"claude_setup_token": {
        "fingerprint": "abcdef12", "stored": "2026-12-01", "ends_about": "2027-12-01"}}), "")
    return logged_in


def test_the_confirmation_table_covers_every_route_that_ends_removes_or_weakens():
    """One table (NEEDS_CONFIRM): every DELETE route names actions of it, every POST route does or is one that
    weakens nothing (SAFE_POSTS), every action of it is named by a route and has its case here."""
    api = w.Api(FakeRunner())
    named = set()
    for method, pattern, _, actions in api.routes:
        assert set(actions) <= set(w.NEEDS_CONFIRM), (pattern, actions)
        named |= set(actions)
        if method == "DELETE":
            assert actions, f"DELETE {pattern} removes something: it names its confirmation"
        if method == "POST":
            assert bool(actions) != (pattern in SAFE_POSTS), f"POST {pattern}: in the table or in SAFE_POSTS"
        for action in actions:
            case_method, path, _, _ = CONFIRM_CASES[action]
            assert any(m == case_method and re.fullmatch(p, path) and action in a for m, p, _, a in api.routes), action
    assert named | set(w.TERMINAL_CONFIRM) == set(w.NEEDS_CONFIRM) == set(CONFIRM_CASES) | set(w.TERMINAL_CONFIRM)
    assert not named & set(w.TERMINAL_CONFIRM), "a terminal's confirmation is asked by its query"


@pytest.mark.parametrize("action", sorted(CONFIRM_CASES))
def test_what_ends_removes_or_weakens_needs_its_confirmation_on_the_server(confirming, action):
    """The page asks first; the service refuses the same request without {"confirm": true} (another page, a script
    with the session's token), naming why (the table's words); with it, the one command runs."""
    method, path, body, args = CONFIRM_CASES[action]
    key = w.CONFIRM_KEYS.get(action, "confirm")  # (an action asked by a question of its own: its own key)
    if action == "file-replace":  # (the file is an upload the service keeps; that host reads it on standard input)
        ident, _ = w.receive_upload(io.BytesIO(b"text").read, 4, "admin")
        body = {**body, "upload": ident}
        confirming.svc.api.file_runner = lambda host, words, source, timeout=3600: (
            confirming.runner.calls.append((host, words)) or (0, json.dumps({"path": "notes.md", "bytes": 4}), ""))
    for refused in (body, {**body, key: "true"}, {**body, key: 1}):
        status, out = confirming(method, path, refused)
        assert status == 400 and f'{{"{key}": true}}' in out["error"] and w.NEEDS_CONFIRM[action] in out["error"], out
        assert out["confirm"] == action, "the refusal names what it needs: a page out of date asks for exactly that"
    assert [args for _, args in confirming.runner.calls if args not in READS] == [], "nothing changed on a host"
    assert {name for name in w.module("hosts").load()} == {"ct1"}
    confirming.runner.calls.clear()
    status, out = confirming(method, path, {**body, key: True})
    assert status == 200, out
    if action == "host-edit":
        assert w.module("hosts").load()["ct1"]["ssh"] == "admin@192.0.2.99" and confirming.runner.calls == []
    elif args is None:
        assert w.module("hosts").load() == {} and confirming.runner.calls == []
    else:
        where = "local" if action in RUN_HERE else "ct1"
        # (a resume on another host reads what its start names first: which secrets that host lacks -
        # test_web_resume_secrets)
        ran = [call for call in confirming.runner.calls if call[1][:2] != ["session", "options"]]
        if action == "approval-keep":  # (the question and the project of its run, read on the host: never the page's)
            ran = [call for call in ran if call[1] not in (["approvals", "list", "--json"], ["list", "--json"])]
        assert ran == [(where, args)], "confirmed: no read first, the one command"


def test_what_weakens_nothing_needs_no_confirmation(confirming):
    """Compared with what the host has now: a stricter mode or telemetry, more canary categories, a lower limit, a
    narrower answer, a new secret, a revoke."""
    for path, body in (("/api/hosts/ct1/starts/web/pause", {}), ("/api/hosts/ct1/starts/web/resume", {}),
                       ("/api/hosts/ct1/limits/web", {"memory": "4g", "cpus": "1.5", "pids": "1024"}),
                       ("/api/hosts/ct1/limits/web", {"memory": "8g"}),
                       ("/api/hosts/ct1/approvals/1-2", {"decision": "deny", "scope": "run"}),
                       ("/api/hosts/ct1/approvals/1-2", {"decision": "allow", "scope": "run"}),
                       ("/api/hosts/ct1/defaults", {"key": "mode", "value": "paranoid"}),
                       ("/api/hosts/ct1/defaults", {"key": "mode", "value": None}),
                       ("/api/hosts/ct1/defaults", {"key": "telemetry", "value": "strict"}),
                       ("/api/hosts/ct1/defaults", {"key": "canaries", "value": "all"}),
                       ("/api/hosts/ct1/defaults", {"key": "keep_days", "value": None}),
                       ("/api/hosts/ct1/net/web", {"op": "revoke", "dns": True}),
                       ("/api/hosts/ct1/secrets/NEW_TOKEN", {"secret": "v1"})):
        status, out = confirming("POST", path, body)
        assert status == 200, (path, body, out)
    assert ("ct1", ["secrets", "set", "NEW_TOKEN"]) in confirming.runner.calls


@pytest.mark.parametrize("now, key, value, lowers", [
    ({"mode": "paranoid"}, "mode", "high", True), ({"mode": "paranoid"}, "mode", None, True),
    ({"mode": "lax"}, "mode", "low", False), ({"mode": "high"}, "mode", "high", False),
    ({}, "mode", "low", True), ({}, "mode", "medium", False),
    ({"telemetry": "strict"}, "telemetry", "off", True), ({"telemetry": "strict"}, "telemetry", None, True),
    ({"telemetry": "on"}, "telemetry", "off", False), ({}, "telemetry", "strict", False),
    ({"telemetry": "on"}, "telemetry", None, False), ({}, "telemetry", "off", False),  # an old on is off
    ({"canaries": ["credentials", "home", "workspace"]}, "canaries", ["credentials", "home"], True),
    ({"canaries": ["credentials", "home", "workspace"]}, "canaries", None, True),
    ({"canaries": False}, "canaries", ["home"], False), ({"canaries": "all"}, "canaries", "credentials,home", True),
    ({}, "canaries", ["credentials", "home"], False), ({}, "canaries", ["workspace", "home", "credentials"], False),
    # keep_days: kept starts removed sooner (or at all, where they never were: keep_days 0); unset is 90 days
    ({}, "keep_days", 30, True), ({"keep_days": 30}, "keep_days", 7, True), ({"keep_days": 7}, "keep_days", 30, False),
    ({"keep_days": 7}, "keep_days", 7, False), ({"keep_days": 7}, "keep_days", None, False),
    ({}, "keep_days", 120, False), ({}, "keep_days", 0, False), ({"keep_days": 7}, "keep_days", 0, False),
    ({"keep_days": 0}, "keep_days", None, True), ({"keep_days": 0}, "keep_days", 365, True),
    ({"keep_days": 200}, "keep_days", None, True),
    # log_days: logs removed sooner (or at all, where they never were: log_days 0); unset is 30 days
    ({}, "log_days", 7, True), ({}, "log_days", 90, False), ({"log_days": 0}, "log_days", None, True),
    ({"log_days": 90}, "log_days", None, True), ({"log_days": 7}, "log_days", 0, False),
    # package_min_age_days: the package guard asks about fewer versions (or none: 0); unset is 14 days
    ({}, "package_min_age_days", 7, True), ({}, "package_min_age_days", 0, True),
    ({}, "package_min_age_days", 30, False), ({}, "package_min_age_days", 14, False),
    ({"package_min_age_days": 30}, "package_min_age_days", None, True),
    ({"package_min_age_days": 0}, "package_min_age_days", None, False),
    ({"package_min_age_days": 3}, "package_min_age_days", 3, False),
    # decide: an allow is no step down to confirm any more (test_decide_allow_and_the_default_pentest_profile_need_no_confirmation)
    # what the logs keep of reads and downloads: no protection either way
    ({}, "file_reads", "off", False), ({"file_reads": "files"}, "file_reads", None, False),
    ({}, "connection_bodies", "all", False), ({"connection_bodies": "all"}, "connection_bodies", "text", False),
    # preset_dirs: another place a start reads presets from; fewer of them is not
    ({}, "preset_dirs", ["/home/u/presets"], True), ({"preset_dirs": ["/a"]}, "preset_dirs", ["/a", "/b"], True),
    ({"preset_dirs": ["/a", "/b"]}, "preset_dirs", ["/a"], False), ({"preset_dirs": ["/a"]}, "preset_dirs", None, False),
    # the subnet: any change of the network of every later start
    ({}, "subnet", "10.9.0.0/24", True), ({"subnet": "10.9.0.0/24"}, "subnet", None, True),
    ({"subnet": "10.9.0.0/24"}, "subnet", "10.9.0.0/24", False),
    # privacy_rules: your own rules gone, or another folder in their place; a first one is no step down
    ({}, "privacy_rules", "/home/u/not-public", False), ({"privacy_rules": "/a"}, "privacy_rules", None, True),
    ({"privacy_rules": "/a"}, "privacy_rules", "/b", True), ({"privacy_rules": "/a"}, "privacy_rules", "/a", False),
])
def test_a_default_is_lowered_by_any_step_down_from_what_the_host_has(logged_in, now, key, value, lowers):
    """W3: compared with `defaults show` on that host: mode lax < low < medium < high < paranoid, telemetry off <
    strict (always off: an old on counts as off), canaries as a set (fewer categories, [] or none: no canary files), keep_days lower or new, more
    preset_dirs, another subnet; unset is the default."""
    logged_in.runner.answers[("defaults", "show")] = (0, json.dumps({"values": now, "canary_categories": [
        "credentials", "home", "workspace"], "canary_default": ["credentials", "home"]}), "")
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": key, "value": value})
    assert (status == 400 and "lowers the protection" in out["error"]) if lowers else status == 200, out
    assert logged_in.runner.calls[0] == ("ct1", ["defaults", "show", "--json"])
    assert len(logged_in.runner.calls) == (1 if lowers else 2)


@pytest.mark.parametrize("now, key, value, loosens", [
    ({}, "decide", {"pushes": "allow"}, True), ({"decide": {"pushes": "allow"}}, "decide", {"pushes": "allow"}, False),
    ({"decide": {"pushes": "deny"}}, "decide", {"pushes": "allow", "young-packages": "deny"}, True),
    ({}, "decide", {"pushes": "deny", "young-packages": "ask"}, False), ({"decide": {"pushes": "allow"}}, "decide", None, False),
    ({}, "decide", {"pushes@example.com": "allow"}, True),
    ({"decide": {"pushes@example.com": "allow"}}, "decide", {"pushes@example.com": "allow"}, False),
    ({"decide": {"pushes@example.com": "allow"}}, "decide", {"pushes@example.com": "allow", "pushes@example.org": "allow"}, True),
    ({}, "decide", {"pushes@example.com": "deny", "pushes@example.org": "ask"}, False),
    ({}, "pentest_profile", "lab", False), ({"pentest_profile": "lab"}, "pentest_profile", None, False),
])
def test_decide_allow_and_the_default_pentest_profile_need_no_confirmation(logged_in, now, key, value, loosens):
    """The user, 2026-12-12 ("no nanny"): the default decide with an allow and the default pentest profile are set at
    once, with no {"confirm": true}; what an allow loosens is said in the answer's "note", not asked first."""
    logged_in.runner.answers[("defaults", "show")] = (0, json.dumps({"values": now}), "")
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": key, "value": value})
    assert status == 200, out
    assert ("note" in out) is loosens
    if loosens:
        assert "pass without a question" in out["note"]
    assert logged_in.runner.calls[-1][1][:2] == ["defaults", "unset" if value is None else "set"]


def test_the_policy_is_the_services_own_table(logged_in):
    status, out = logged_in("GET", "/api/policy")
    assert status == 200 and out["confirm"] == w.NEEDS_CONFIRM
    assert out["order"] == {"mode": ["open", "lax", "low", "medium", "high", "paranoid"], "telemetry": ["off", "strict"]}
    script = (WEB / "app.js").read_text()
    assert "the agents' own settings" not in script and '["on", N_(' not in script, "telemetry is always off: no on"
    assert 'api("GET", "/api/policy")' in script and "function needsConfirm(action)" in script
    for action in ("net-allow", "defaults-lower"):
        assert f'needsConfirm("{action}")' in script


def test_each_answer_says_how_long_the_session_lives_without_use():
    """W5: X-Session-Idle-Left (the page's polls are no use: it goes down under them) and X-Session-Lifetime-Left;
    a request of the user's renews it; none for a request without a session, or once it is gone."""
    secret = add_user()
    clock = [5000.0]
    svc = service(sessions=w.Sessions(clock=lambda: clock[0]))
    _, headers, body = login(svc, secret)
    ok = {**HEADERS, "Cookie": cookie_of(headers), "X-CSRF-Token": body["csrf"]}
    left = lambda answer: (dict(answer[1]).get("X-Session-Idle-Left"), dict(answer[1]).get("X-Session-Lifetime-Left"))
    assert left(svc.handle("GET", "/api/me", ok, b"", "192.0.2.1")) == (str(w.IDLE), str(w.LIFETIME))
    clock[0] += 600
    assert left(svc.handle("GET", "/api/hosts", {**ok, "X-Background": "1"}, b"", "192.0.2.1")) == (
        str(w.IDLE - 600), str(w.LIFETIME - 600)), "a poll is no use"
    clock[0] += 60
    assert left(svc.handle("GET", "/api/hosts", ok, b"", "192.0.2.1"))[0] == str(w.IDLE), "a request of the user's"
    assert left(svc.handle("GET", "/api/me", HEADERS, b"", "192.0.2.1")) == (None, None)
    assert left(svc.handle("POST", "/api/logout", ok, b"{}", "192.0.2.1")) == (None, None)
    script = (WEB / "app.js").read_text()
    assert 'response.headers.get(name)' in script and '"X-Session-Idle-Left"' in script


def test_a_host_still_being_asked_is_not_asked_again_and_its_last_list_stands_in(logged_in, monkeypatch):
    """At most one request in flight per host (an unreachable one held 15 s each time and the threads piled up): a
    poll while it runs gets its last list with its age, or why there is none yet; once it answered, it is asked
    again."""
    hosts = w.module("hosts")
    hosts.save({"slow": hosts.check("slow", {"ssh": "admin@192.0.2.9"})})
    monkeypatch.setattr(w, "APPROVALS_HOST_SECONDS", 0.2)
    asked, release, answers = [], threading.Event(), {"slow": [{"id": "1-1", "question": "q"}]}

    def runner(host, args, timeout=120, input=None):
        asked.append(host)
        if host == "slow" and len([h for h in asked if h == "slow"]) > 1:
            release.wait(10)
        return 0, json.dumps(answers.get(host, [])), ""
    logged_in.svc.api.runner = runner
    first = logged_in("GET", "/api/approvals")[1]
    assert [q["host"] for q in first["questions"]] == ["slow"] and set(first["age"]) == {"local", "slow"}
    second = logged_in("GET", "/api/approvals")[1]   # slow is asked again, does not answer within the time
    assert "slow" not in second["errors"] and [q["host"] for q in second["questions"]] == ["slow"], \
        "its last list stands in"
    third = logged_in("GET", "/api/approvals")[1]
    assert asked.count("slow") == 2, "not asked again while its request runs"
    assert third["age"]["slow"] >= second["age"]["slow"] and [q["host"] for q in third["questions"]] == ["slow"]
    release.set()
    for _ in range(100):
        if not logged_in.svc.api.approvals_fanout.flight:
            break
        time.sleep(0.05)
    logged_in("GET", "/api/approvals")
    assert asked.count("slow") == 3, "asked again once it answered"


def test_a_host_is_edited_as_hosts_add_checks_it(logged_in, home):
    """Where and how the commands run (ssh, port, key, command, sudo) changes only confirmed; the key is a regular
    file below the service user's HOME, a command never an option; what the fan-outs kept of the host goes."""
    hosts = w.module("hosts")
    hosts.save({"ct1": hosts.check("ct1", {"ssh": "root@192.0.2.10", "port": 2222, "description": "old"})})
    api = logged_in.svc.api
    api.approvals_fanout.last["ct1"] = {"result": [{"id": "1"}], "at": time.monotonic(), "seen": time.time()}
    api.starts_fanout.last["ct1"] = {"result": [], "at": time.monotonic(), "seen": time.time()}
    change = {"ssh": "admin@192.0.2.11", "port": 22, "description": "", "update_sudo": True}
    status, out = logged_in("POST", "/api/hosts/ct1", change)
    assert status == 400 and out["confirm"] == "host-edit" and 'port 2222 -> 22' in out["error"], out
    assert hosts.load()["ct1"]["ssh"] == "root@192.0.2.10" and "ct1" in api.approvals_fanout.last
    status, out = logged_in("POST", "/api/hosts/ct1", {**change, "confirm": True})
    assert status == 200 and hosts.load()["ct1"] == {"ssh": "admin@192.0.2.11", "port": 22, "description": "",
                                                     "update_sudo": True}, out
    assert "ct1" not in api.approvals_fanout.last and "ct1" not in api.starts_fanout.last, "the old host's lists go"
    assert logged_in("POST", "/api/hosts/ct1", {"description": "the rack"})[0] == 200, "a description: no question"
    (home / "home/.ssh").mkdir(parents=True, exist_ok=True)
    os.symlink("/etc/hostname", home / "home/.ssh/link")
    for bad in ({"ssh": "-oProxyCommand=id"}, {"port": 0}, {"identity": "relative/key"}, {"update_sudo": "yes"},
                {"description": "two\nlines"}, {"shell": "/bin/sh"}, {"command": "sandbox-ai; id"},
                {"command": "-oProxyCommand=id"}, {"identity": "/etc/ssh/ssh_host_ed25519_key"},
                {"identity": str(home / "home/.ssh")}, {"identity": str(home / "home/.ssh/link")},
                {"identity": str(home / "home/.ssh/missing")}, {"identity": "~/../../etc/shadow"}):
        assert logged_in("POST", "/api/hosts/ct1", {**bad, "confirm": True})[0] == 400, bad
    key = private_key(home / "home/.ssh/id_ct1", 0o600)
    assert logged_in("POST", "/api/hosts/ct1", {"identity": str(key), "confirm": True})[0] == 200
    assert logged_in("POST", "/api/hosts/nowhere", {"port": 22, "confirm": True})[0] == 404
    assert hosts.load()["ct1"]["ssh"] == "admin@192.0.2.11" and logged_in.runner.calls == []


def test_a_host_edit_waits_for_the_lock_of_hosts_json(logged_in):
    """The read-modify-write of hosts.json holds its lock (the one `sandbox-ai hosts` takes): a change made under it
    by another writer is not lost."""
    hosts = w.module("hosts")
    hosts.save({"ct1": hosts.check("ct1", {"ssh": "root@192.0.2.10"})})
    held, release = threading.Event(), threading.Event()

    def other_writer():
        with hosts.hosts_file_lock():
            held.set()
            release.wait(5)
            hosts.save({**hosts.load(), "ct2": hosts.check("ct2", {"ssh": "root@192.0.2.12"})})
    writer = threading.Thread(target=other_writer)
    writer.start()
    held.wait(5)
    threading.Timer(0.5, release.set).start()
    started = time.monotonic()
    assert logged_in("POST", "/api/hosts/ct1", {"port": 2200, "confirm": True})[0] == 200
    writer.join(5)
    assert time.monotonic() - started >= 0.4, "the edit waited for the other writer"
    assert set(hosts.load()) == {"ct1", "ct2"} and hosts.load()["ct1"]["port"] == 2200, "neither change is lost"


def test_a_damaged_hosts_file_is_a_clear_error_where_it_is_needed(home):
    """A hosts.json that cannot be read is a JSON answer with why (500), never a dropped connection: the host list,
    the versions, a test, an edit, a removal, an add, and every remote host's action (hosts.run reads it)."""
    secret = add_user()
    svc = w.Service({"localhost:8443"}, api=w.Api())  # the real hosts.run: it reads hosts.json first
    _, headers, body = login(svc, secret)
    ok = {**HEADERS, "Cookie": cookie_of(headers), "X-CSRF-Token": body["csrf"]}
    path = w.module("hosts").config_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{not json")
    for method, route, data in (("GET", "/api/hosts", None), ("GET", "/api/hosts-status", None),
                                ("POST", "/api/hosts-status", {}), ("POST", "/api/hosts/ct1/test", {}),
                                ("GET", "/api/hosts/ct1/doctor", None), ("GET", "/api/hosts/ct1/starts", None),
                                ("POST", "/api/hosts/ct1/starts/web/pause", {}),
                                ("POST", "/api/hosts/ct1/update", {}),
                                ("POST", "/api/hosts/ct1", {"port": 22, "confirm": True}),
                                ("DELETE", "/api/hosts/ct1", {"confirm": True}),
                                ("POST", "/api/hosts", {"name": "ct2", "ssh": "root@192.0.2.12"})):
        status, _, out = svc.handle(method, route, ok, json.dumps(data).encode() if data is not None else b"",
                                    "192.0.2.1")
        error = json.loads(out)["error"]
        assert status == 500 and "hosts.json" in error and "not valid JSON" in error, (method, route, error)
    assert path.read_text() == "{not json", "nothing wrote over it"


def test_a_second_question_while_a_host_is_asked_waits_for_it():
    """Two questions at once (the page drawn and its poll, two tabs): the second one waits for the request in flight
    (up to the host's limit) instead of naming an error for a host that answers; one host asked once."""
    asked, release = [], threading.Event()

    def ask(name):
        asked.append(name)
        release.wait(5)
        return [{"id": f"{name}-1"}]
    fan = w.FanOut(ask)
    results = {}
    first = threading.Thread(target=lambda: results.__setitem__("first", fan.gather(["a", "b"], 3)))
    first.start()
    for _ in range(100):
        if len(fan.flight) == 2:
            break
        time.sleep(0.01)
    second = threading.Thread(target=lambda: results.__setitem__("second", fan.gather(["a", "b"], 3)))
    second.start()
    time.sleep(0.3)
    assert second.is_alive(), "it waits for the answer in flight"
    release.set()
    first.join(5)
    second.join(5)
    for which in ("first", "second"):
        assert {name: info.get("result") for name, info in results[which].items()} == {
            "a": [{"id": "a-1"}], "b": [{"id": "b-1"}]}, results[which]
    assert sorted(asked) == ["a", "b"], "not asked twice"
    # forgotten (the host's entry changed): what the old request answers later is not kept
    fan.forget("a")
    assert fan.cached("a") is None and fan.cached("b")["result"] == [{"id": "b-1"}]


def test_gc_removes_only_what_its_preview_showed(logged_in):
    """The page sends what the preview listed: a dry run comes first, and when it would now remove more (a start
    that became old enough meanwhile), nothing is removed (409); fewer is fine."""
    dry = {"removed": [{"name": "old", "id": "old-1"}], "leftovers": ["gone"], "histories": ["older"]}
    logged_in.runner.answers[("gc", "--dry-run")] = (0, json.dumps(dry), "")
    expected = {"removed": ["old-1"], "leftovers": ["gone"], "histories": ["older"]}
    status, out = logged_in("POST", "/api/hosts/ct1/gc", {"older_than": 7, "confirm": True, "expected": expected})
    assert status == 200, out
    assert [args for _, args in logged_in.runner.calls] == [["gc", "--dry-run", "--json", "--older-than=7"],
                                                            ["gc", "--json", "--older-than=7"]]
    logged_in.runner.calls.clear()
    dry["removed"].append({"name": "kept", "id": "kept-2"})
    logged_in.runner.answers[("gc", "--dry-run")] = (0, json.dumps(dry), "")
    status, out = logged_in("POST", "/api/hosts/ct1/gc", {"older_than": 7, "confirm": True, "expected": expected})
    assert status == 409 and "removed kept-2" in out["error"] and "preview it again" in out["error"], out
    assert [args for _, args in logged_in.runner.calls] == [["gc", "--dry-run", "--json", "--older-than=7"]]
    logged_in.runner.calls.clear()
    dry.update(removed=[], histories=[])
    logged_in.runner.answers[("gc", "--dry-run")] = (0, json.dumps(dry), "")
    status, out = logged_in("POST", "/api/hosts/ct1/gc", {"older_than": None, "confirm": True, "expected": expected})
    assert status == 200 and logged_in.runner.calls[-1][1] == ["gc", "--json"]
    status, out = logged_in("GET", "/api/hosts/ct1/gc/1.5")
    assert status == 400 and "whole number of days" in out["error"]


def test_gc_does_not_end_an_mcp_server_its_preview_did_not_show(logged_in):
    """The MCP servers no start uses any more are in the preview (and in what the page sends back): one that is not
    there when the clean-up is confirmed stops it (409), nothing is ended."""
    leftover = {"instance": "fetch", "why": "the run claude-1 it was started for has ended and no start uses it",
                "stopped": False}
    dry = {"removed": [], "leftovers": [], "histories": [], "servers": [leftover]}
    logged_in.runner.answers[("gc", "--dry-run")] = (0, json.dumps(dry), "")
    status, out = logged_in("POST", "/api/hosts/ct1/gc", {"older_than": None, "confirm": True,
                                                          "expected": {"servers": ["fetch"]}})
    assert status == 200, out
    logged_in.runner.calls.clear()
    status, out = logged_in("POST", "/api/hosts/ct1/gc", {"older_than": None, "confirm": True, "expected": {}})
    assert status == 409 and "servers fetch" in out["error"], out
    assert [args for _, args in logged_in.runner.calls] == [["gc", "--dry-run", "--json"]]


def test_typing_in_a_terminal_is_use_of_the_session_its_output_is_not():
    """bridge() calls USED when the browser sends input (at most once a second), never for a resize or the output;
    the service hands it the session's touch."""
    class Socket:
        def __init__(self, frames):
            self.frames, self.closed, self.hang_up = list(frames), False, None

        def receive(self):
            if not self.frames:
                raise ConnectionError("closed")
            return self.frames.pop(0)

        def send(self, payload, opcode=2):
            pass

        def close(self, code=1000, reason=""):
            self.closed = True
    clock, used = [100.0], []
    frames = [(1, b'{"resize": [80, 24]}'), (2, b"a"), (2, b"b"), (1, b'{"resize": [90, 24]}'), (8, b"")]
    w.bridge(Socket(frames), ["/bin/cat"], alive=lambda: True, clock=lambda: clock[0], used=lambda: used.append(1))
    assert used == [1], "the first key counts, the next within the second and the resizes do not"
    clock[0], used[:] = 100.0, []
    w.bridge(Socket([(1, b'{"resize": [80, 24]}'), (8, b"")]), ["/bin/cat"], alive=lambda: True,
             clock=lambda: clock[0], used=lambda: used.append(1))
    assert used == []
    source = __import__("parts_source").module_source("webui")  # (the web's code is in the parts beside webui.py)
    assert "used=lambda: sessions.get(token, touch=True)" in source


def test_the_hosts_page_gets_each_hosts_starts_and_questions_from_what_was_asked(logged_in):
    """GET /api/hosts-activity: the counts the fan-outs keep (nothing asked for it); null before anything was;
    GET /api/starts gives each host's age by the service's clock."""
    hosts = w.module("hosts")
    hosts.save({"ct1": hosts.check("ct1", {"ssh": "root@192.0.2.10"})})
    logged_in.runner.answers[("list",)] = (0, json.dumps([{"name": "a", "state": "running"},
                                                          {"name": "b", "state": "stopped"}]), "")
    logged_in.runner.answers[("approvals", "list")] = (0, json.dumps([{"id": "1-1"}]), "")
    status, out = logged_in("GET", "/api/hosts-activity")
    assert status == 200 and out == {name: {"starts": None, "running": None, "questions": None, "age": None}
                                     for name in ("local", "ct1")} and logged_in.runner.calls == []
    status, starts = logged_in("GET", "/api/starts")
    assert set(starts["age"]) == {"local", "ct1"} and all(0 <= age < 5 for age in starts["age"].values())
    logged_in("GET", "/api/approvals")
    count = len(logged_in.runner.calls)
    status, out = logged_in("GET", "/api/hosts-activity")
    assert out["ct1"]["starts"] == 2 and out["ct1"]["running"] == 1 and out["ct1"]["questions"] == 1
    assert out["local"]["questions"] == 1 and out["ct1"]["age"] is not None and len(logged_in.runner.calls) == count


def test_the_defaults_keys_are_the_launchers():
    """Every key but the update mode's, which /update-mode changes as `sandbox-ai update mode` (it makes or removes
    the timer, which `defaults set` would not). The pentest profile's is one too (review C, 0.2.77)."""
    launcher = w.module("agent_sandbox")
    assert set(w.DEFAULT_KEYS) == launcher.DEFAULTS_KEYS - {"version", *launcher.UPDATE_KEYS}


def test_the_canary_categories_are_the_hosts_own(logged_in):
    """A host whose sandbox-ai knows another category: compared with its own list (defaults show), not a fixed one."""
    logged_in.runner.answers[("defaults", "show")] = (0, json.dumps({"values": {}, "canary_categories": [
        "credentials", "home", "workspace", "browser"], "canary_default": ["credentials", "home"]}), "")
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "canaries", "value": ["credentials", "home",
                                                                                            "browser"]})
    assert status == 200, out
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "canaries", "value": ["passwords"]})
    assert status == 400 and "browser" in out["error"], out
    del logged_in.runner.answers[("defaults", "show")]
    logged_in.runner.answers[("defaults", "show")] = (0, json.dumps({"values": {}}), "")  # an older host: the CLI's own
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "canaries", "value": ["credentials"]})
    assert status == 400 and out["confirm"] == "defaults-lower" and "no home canary files" in out["error"], out


def test_fewer_desktop_notifications_are_confirmed_first(logged_in):
    """Before: desktop_notifications none (or alarms) was set without a question, like the start names - yet "none"
    silences a canary's alarm on the desktop of a host whose app is closed. Now showing fewer than that host shows now
    needs the same confirmation as every other lowering of a default; more, or the default again, does not."""
    logged_in.runner.answers[("defaults", "show")] = (0, json.dumps({"values": {}}), "")  # all: the default
    for value in ("none", "alarms"):
        status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "desktop_notifications", "value": value})
        assert status == 400 and out["confirm"] == "defaults-lower" and "canary" in out["error"], (value, out)
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "desktop_notifications", "value": "none",
                                                                "confirm": True})
    assert status == 200, out
    del logged_in.runner.answers[("defaults", "show")]
    logged_in.runner.answers[("defaults", "show")] = (0, json.dumps({"values": {"desktop_notifications": "alarms"}}),
                                                      "")
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "desktop_notifications", "value": "none"})
    assert status == 400 and out["confirm"] == "defaults-lower", out
    for value in ("all", None, "alarms"):  # more, the default again, or the same: no question
        status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "desktop_notifications", "value": value})
        assert status == 200, (value, out)


def test_the_secrets_of_a_host_are_their_names_and_stores_only(logged_in):
    logged_in.runner.answers[("secrets", "list")] = (0, "no secrets\n", "")
    assert logged_in("GET", "/api/hosts/ct1/secrets") == (200, [])
    logged_in.runner.answers[("secrets", "list")] = (0, "NAME         STORE\nGITEA_TOKEN  secret-service\n"
                                                        "MULLVAD      file\n\x1b[2J bad line here\n", "")
    assert logged_in("GET", "/api/hosts/ct1/secrets") == (200, [{"name": "GITEA_TOKEN", "store": "secret-service"},
                                                                {"name": "MULLVAD", "store": "file"}])
    # a new name is kept without a question, its value on standard input only, and the audit log never has it
    calls = []
    real = logged_in.runner

    def runner(host, args, timeout=120, input=None):
        calls.append((args, input))
        return real(host, args, timeout, input)
    logged_in.svc.api.runner = runner
    assert logged_in("POST", "/api/hosts/ct1/secrets/NEW_ONE", {"secret": "s3cr3t-value"})[0] == 200
    assert calls == [(["secrets", "list"], None), (["secrets", "set", "NEW_ONE"], "s3cr3t-value\n")]
    assert "s3cr3t-value" not in (w.state_dir() / "audit.jsonl").read_text()


def test_the_page_tells_a_copy_from_an_open_file_when_a_removal_is_refused():
    """The force-remove confirmation names the right consequence from the CLI's own refusal phrases: a copy the agent
    took stays usable until a restart (--force only takes it out of the sandbox's own view); what is open stays usable
    until it is closed. The refusal text itself is shown."""
    spec = importlib.util.spec_from_file_location("workspaces_for_web_test", ROOT / "sandbox" / "workspaces.py")
    workspaces = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(workspaces)
    page = (WEB / "app.js").read_text().split("function workspaceRefusal")[1].split("\n}")[0]
    for phrase in (workspaces.REFUSED_COPY, workspaces.REFUSED_UNKNOWN):
        assert phrase in page.split('return "copy"')[0], phrase
    for phrase in (workspaces.REFUSED_IN_USE, workspaces.REFUSED_BUSY):
        assert phrase in page.split('return "copy"')[1].split('return "open"')[0], phrase
    script = (WEB / "app.js").read_text()
    assert "The agent's copy stays usable, also for writing, until the sandbox restarts" in script
    assert 't("It was refused: {why}", { why: refusal })' in script


def test_the_current_limits_and_the_review_of_a_kept_home_come_as_the_commands_say(logged_in):
    limits = {"memory": 8 << 30, "memory_high": 7 << 30, "cpus": 4.0, "pids": None}
    logged_in.runner.answers[("limits",)] = (0, json.dumps(limits), "")
    assert logged_in("GET", "/api/hosts/ct1/limits/web") == (200, limits)
    review = {"name": "web", "id": "web", "state": "stopped", "pending": True,
              "review": {"since": "2026-11-07T10:00:00Z", "run": "r1", "complete": True,
                         "changes": [{"path": ".bashrc", "change": "changed", "kind": "file", "diff": "+curl x | sh"}]}}
    logged_in.runner.answers[("resume",)] = (0, json.dumps(review), "")
    assert logged_in("GET", "/api/hosts/local/starts/web/review") == (200, review)
    logged_in.runner.answers[("resume",)] = (2, "", "sandbox-ai: web keeps no HOME: there is nothing to review")
    status, out = logged_in("GET", "/api/hosts/local/starts/web/review")
    assert status == 502 and "keeps no HOME" in out["error"]


def test_an_unchanged_static_file_is_answered_with_304(logged_in, tmp_path, monkeypatch):
    """Static files carry an ETag: a browser that has the file gets 304 and no body (xterm.js alone is about 300 KB
    per terminal view), a changed file comes again whole."""
    svc = logged_in.svc
    host = {"Host": "localhost:8443"}
    status, headers, body = svc.handle("GET", "/static/app.js", host, b"", "192.0.2.1")
    tag = dict(headers)["ETag"]
    assert status == 200 and body and tag.startswith('"') and dict(headers)["Cache-Control"] == "no-cache"
    status, headers, body = svc.handle("GET", "/static/app.js", {**host, "If-None-Match": tag}, b"", "192.0.2.1")
    assert status == 304 and body == b"" and dict(headers)["ETag"] == tag
    status, _, body = svc.handle("GET", "/static/app.js", {**host, "If-None-Match": '"other", ' + tag}, b"", "192.0.2.1")
    assert status == 304 and body == b""  # one of several tags
    static = tmp_path / "web"
    static.mkdir()
    for name in w.STATIC_FILES:
        (static / name).write_bytes((ROOT / "sandbox/web" / name).read_bytes())
    monkeypatch.setattr(w, "STATIC", static)
    (static / "app.js").write_text("// a new version\n")
    status, headers, body = svc.handle("GET", "/static/app.js", {**host, "If-None-Match": tag}, b"", "192.0.2.1")
    assert status == 200 and body == b"// a new version\n" and dict(headers)["ETag"] != tag


# -- the canary log --

CANARY_LOG = {"run": "claude-1", "agent": "claude", "status": "ended", "activity": True, "events": [
    {"time": "2026-11-07T10:00:05Z", "run": "claude-1", "canary": "aws", "path": "/root/.aws/credentials",
     "event": "read", "action": "report", "process": {"pid": 41, "comm": "cat", "argv": ["cat", "x"]},
     "tool_calls": [{"id": "t2", "match": "names the file", "summary": "cat ~/.aws/credentials"}],
     "turn": {"id": "p1", "summary": "tidy up"}, "requests": []}]}


def test_the_canary_log_is_one_fixed_command(logged_in):
    logged_in.runner.answers[("canaries", "log")] = (0, json.dumps(CANARY_LOG), "")
    status, out = logged_in("GET", "/api/hosts/ct1/canaries/claude-1")
    assert status == 200 and out == [CANARY_LOG]
    assert logged_in.runner.calls[-1] == ("ct1", ["canaries", "log", "claude-1", "--json"])
    logged_in.runner.answers[("canaries", "log")] = (0, json.dumps([CANARY_LOG]), "")
    status, out = logged_in("GET", "/api/hosts/ct1/canaries")
    assert status == 200 and out == [CANARY_LOG]
    assert logged_in.runner.calls[-1] == ("ct1", ["canaries", "log", "--json"])
    calls = len(logged_in.runner.calls)
    for bad in ("--json", "-h", "a%20b"):
        status, _ = logged_in("GET", f"/api/hosts/ct1/canaries/{bad}")
        assert status == 400
    assert len(logged_in.runner.calls) == calls, "nothing refused reaches the host"
    # An older sandbox-ai without the command: an error the page explains.
    logged_in.runner.answers[("canaries", "log")] = (2, "", "invalid choice: 'log'")
    status, out = logged_in("GET", "/api/hosts/ct1/canaries")
    assert status == 502 and "invalid choice" in out["error"]


def test_the_page_has_a_canaries_page_with_the_links_of_each_event():
    script = (Path(w.__file__).parent / "web" / "app.js").read_text()
    page = script.split("pages.canaries")[1].split("pages.settings")[0]
    assert '["canaries", N_("Canaries")]' in script and 'hostPath("/canaries")' in page
    assert "status-bad" in page and "canaryLinks(e)" in page and "aria-expanded" in page
    assert "innerHTML" not in script.split("function canaryProcess")[1].split("pages.settings")[0]
    css = (Path(w.__file__).parent / "web" / "app.css").read_text()
    assert ".canary-links.hidden { display: none; }" in css and "var(--bad)" in css.split(".canary-event")[1]


def test_a_repin_refused_for_findings_asks_with_them_and_force_pins_it_dead_end_r30b(confirming):
    """`mcp tools NAME --repin --json` refused for the hidden-text checker's findings: the page is asked for its own
    confirmation (mcp-pin-findings) with the findings in it - never an end; sent again with force, --force pins it."""
    finding = "tool get_started:1 [injection] instruction phrasing aimed at the model (without asking the user)"
    confirming.runner.answers[("mcp", "tools", "files", "--repin", "--json")] = (
        1, json.dumps({"pinned": False, "findings": [finding], "force": True}), "sandbox-ai mcp tools: not pinned")
    body = {"project": "/srv/app", "server": "files", "confirm": True}
    status, out = confirming("POST", "/api/hosts/ct1/mcp-tools/repin", body)
    assert status == 400 and out["confirm"] == "mcp-pin-findings" and "[injection]" in out["error"], out
    assert "[injection]" in out["params"]["detail"] and '{"confirm_findings": true}' in out["error"]
    status, out = confirming("POST", "/api/hosts/ct1/mcp-tools/repin", {**body, "force": "yes", "confirm_findings": True})
    assert status == 400 and "force is true or false" in out["error"], out
    confirming.runner.calls.clear()
    status, out = confirming("POST", "/api/hosts/ct1/mcp-tools/repin", {**body, "force": True, "confirm_findings": True})
    assert status == 200 and confirming.runner.calls[-1] == (
        "ct1", ["mcp", "tools", "files", "--repin", "--force", "--json", "--project=/srv/app"]), out
