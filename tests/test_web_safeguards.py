"""Safeguards in the web interface: one fixed command per request (sandbox-ai safeguards --json), the page, the
toasts of new records (grouped and rate-limited in app.js as safeguards.py does it) and the mute setting."""
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "sandbox" / "web"
spec = importlib.util.spec_from_file_location("test_web_for_safeguards", ROOT / "tests" / "test_web_service.py")
T = importlib.util.module_from_spec(spec)
spec.loader.exec_module(T)
w = T.w

RECORDS = [
    {"v": 1, "time": "2026-11-07T10:00:05Z", "run": "claude-1", "kind": "firewall", "level": "warning",
     "what": "tcp to 203.0.113.7:443", "why": "not allowed", "fix": "sandbox-ai net allow claude-1 --allow-tcp "
     "203.0.113.7:443", "stays": False, "count": 1, "target": "203.0.113.7", "id": "a1"},
    {"v": 1, "time": "2026-11-07T10:01:00Z", "run": "claude-1", "kind": "oom", "level": "error",
     "what": "the kernel ended 1 process", "why": "out of memory", "fix": "--memory 16g", "stays": False, "count": 1,
     "id": "b2"},
]


@pytest.fixture
def logged_in(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_DATA_HOME", "data")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    monkeypatch.setattr(w, "SCRYPT", T.FAST)
    secret = T.add_user()
    runner = T.FakeRunner({("safeguards",): (0, "".join(json.dumps(r) + "\n" for r in RECORDS) + "not json\n", "")})
    svc = T.service(runner)
    _, headers, body = T.login(svc, secret)
    ok = {**T.HEADERS, "Cookie": T.cookie_of(headers), "X-CSRF-Token": body["csrf"]}

    def call(method, path, data=None):
        status, _, out = svc.handle(method, path, ok, json.dumps(data).encode() if data is not None else b"",
                                    "192.0.2.1")
        return status, json.loads(out)
    call.runner = runner
    return call


def test_the_records_are_one_fixed_command(logged_in):
    status, out = logged_in("GET", "/api/hosts/ct1/safeguards")
    assert status == 200 and out == RECORDS  # JSON lines; a damaged line is skipped
    assert logged_in.runner.calls[-1] == ("ct1", ["safeguards", "--json", "--tail", str(w.SAFEGUARDS_TAIL), "--all"])
    status, out = logged_in("GET", "/api/hosts/ct1/safeguards/claude-1")
    assert status == 200 and logged_in.runner.calls[-1][1][-2:] == ["--", "claude-1"]
    calls = len(logged_in.runner.calls)
    for bad in ("--all", "-h", "a%20b"):
        assert logged_in("GET", f"/api/hosts/ct1/safeguards/{bad}")[0] == 400
    assert len(logged_in.runner.calls) == calls, "nothing refused reaches the host"
    logged_in.runner.answers[("safeguards",)] = (2, "", "invalid choice: 'safeguards'")
    status, out = logged_in("GET", "/api/hosts/ct1/safeguards")
    assert status == 502 and "invalid choice" in out["error"]
    # The mute setting goes through the defaults command like every other key.
    status, _ = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "safeguard_mute", "value": ["dns"]})
    assert status == 200 and logged_in.runner.calls[-1] == ("ct1", ["defaults", "set", "safeguard_mute", '["dns"]'])


def test_the_page_lists_them_with_the_fix_and_offers_the_mute_setting():
    script = (WEB / "app.js").read_text()
    assert '["safeguards", N_("Safeguards")]' in script
    page = script.split("pages.safeguards = ")[1].split("pages.settings")[0]
    assert 'hostPath("/safeguards")' in page and "status-bad" in page and "status-warn" in page
    # (what would allow it runs from the row after one question since 0.2.87: test_web_direct_fix)
    assert "stays refused" in page and "safeguardButton(r, state.host" in page
    settings = script.split("pages.settings = ")[1].split("pages.hosts")[0]
    assert "safeguard_kinds" in settings and 'save("safeguard_mute"' in settings
    assert ".innerHTML" not in script and "confirm(" not in page
    css = (WEB / "app.css").read_text()
    assert ".safeguard.warning td:first-child { border-left: 3px solid var(--warn); }" in css
    # The kinds and their titles are sandbox-ai's.
    S = importlib.util.module_from_spec(importlib.util.spec_from_file_location("sg_for_web", ROOT / "sandbox/safeguards.py"))
    S.__spec__.loader.exec_module(S)
    for kind, (_, title, grouped) in S.KINDS.items():
        assert f'"{title}"' in script.split("const SAFEGUARD_TITLES")[1].split("};")[0], kind


DRIVER_END = r"""
let clock = 1000000;
const shown = [];
const Notifier = vm.runInContext("SafeguardNotifier", context);  // a class is no property of the global
const n = new Notifier(x => shown.push(x), () => clock);
const fw = { run: "claude-1", kind: "firewall", level: "warning", what: "tcp to 203.0.113.7:443", why: "not allowed",
  fix: "sandbox-ai net allow claude-1 --allow-tcp 203.0.113.7:443", target: "203.0.113.7", id: "a" };
for (let i = 0; i < 12; i++) n.add(Object.assign({}, fw, { id: `f${i}` }));
n.add({ run: "claude-1", kind: "canary", level: "error", what: "a decoy", announced: true });
n.muted = new Set(["dns"]);
n.add({ run: "claude-1", kind: "dns", level: "warning", what: "lookup of x.example", target: "x.example" });
n.flush();
const first = shown.length;
clock += 60000;
n.flush();
for (let i = 0; i < 6; i++) n.add(Object.assign({}, fw, { target: `198.51.100.${i}` }));
n.add({ run: "claude-1", kind: "oom", level: "error", what: "the kernel ended 1 process", why: "out of memory", fix: "--memory 16g" });
const beforeSummary = shown.length;
clock += 60000;
n.flush();
console.log(JSON.stringify({ first, shown, beforeSummary }));
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_new_records_become_grouped_rate_limited_toasts(tmp_path):
    driver = tmp_path / "safeguards.js"
    driver.write_text(T.TOAST_DRIVER.split("const box = () =>")[0] + DRIVER_END)
    run = subprocess.run(["node", str(driver), str(WEB / "app.js"), str(WEB / "themes.json")], capture_output=True,
                         text=True, timeout=60)
    assert run.returncode == 0, run.stderr
    result = json.loads(run.stdout)
    shown = result["shown"]
    assert result["first"] == 1, "twelve equal refusals: one toast at once; the canary told itself; dns is muted"
    assert shown[0]["title"] == "claude-1: connection dropped by the firewall" and shown[0]["level"] == "warning"
    assert shown[0]["text"].split("\n") == ["tcp to 203.0.113.7:443", "Why: not allowed",
                                            "To allow it: sandbox-ai net allow claude-1 --allow-tcp 203.0.113.7:443"]
    assert shown[1]["title"] == "claude-1: 12 connections to 203.0.113.7 dropped by the firewall in the last minute"
    # A new minute: four warnings at most (the grouped one counted), the out-of-memory error always, the rest summed up.
    window = shown[2:result["beforeSummary"]]
    assert [s["kind"] for s in window] == ["firewall"] * 3 + ["oom"] and window[-1]["level"] == "error"
    assert shown[-1]["kind"] == "summary" and shown[-1]["title"] == "claude-1: 3 more safeguard events"


POLL_DRIVER = r"""
const fs = require("fs"), vm = require("vm"), path = require("path");
class Node {
  constructor(tag) { this.tagName = tag; this.children = []; this.attributes = {}; this.listeners = {}; this.parent = null;
    this.className = ""; this.text = ""; }
  setAttribute(k, v) { this.attributes[k] = String(v); if (k === "id") this.id = String(v); }
  getAttribute(k) { return this.attributes[k]; }
  removeAttribute(k) { delete this.attributes[k]; }
  addEventListener(type, f) { (this.listeners[type] = this.listeners[type] || []).push(f); }
  append(...nodes) { for (let n of nodes.flat()) { if (n === null || n === undefined) continue;
    if (typeof n !== "object") { const t = new Node("#text"); t.text = String(n); n = t; }
    if (n.parent) n.remove(); n.parent = this; this.children.push(n); } }
  remove() { if (this.parent) this.parent.children = this.parent.children.filter(c => c !== this); this.parent = null; }
  removeChild(n) { n.remove(); return n; }
  get firstChild() { return this.children[0] || null; }
  get isConnected() { let n = this; while (n.parent) n = n.parent; return n === body; }
  contains(n) { while (n) { if (n === this) return true; n = n.parent; } return false; }
  get textContent() { return this.tagName === "#text" ? this.text : this.children.map(c => c.textContent).join(""); }
  set textContent(v) { this.children = []; if (String(v) !== "") this.append(String(v)); }
  findTag(tag) { if (this.tagName === tag) return this;
    for (const c of this.children) { const f = c.findTag(tag); if (f) return f; } return null; }
  all(tag) { const out = []; const walk = n => { if (n.tagName === tag) out.push(n); n.children.forEach(walk); }; walk(this); return out; }
}
const body = new Node("body");
const main = new Node("main"); main.setAttribute("id", "main"); body.append(main);
const every = () => { const out = []; const walk = n => { out.push(n); n.children.forEach(walk); }; walk(body); return out; };
const document = {
  body, createElement: t => new Node(t),
  createTextNode: t => { const n = new Node("#text"); n.text = t; return n; },
  getElementById: id => every().find(n => n.id === id) || null,
  querySelector: () => null, querySelectorAll: () => [], documentElement: { style: { setProperty() {} } },
};
const context = vm.createContext({ document, Node, setTimeout: () => 0, clearTimeout() {}, setInterval: () => 0,
  console, window: {}, navigator: {}, location: { host: "x" }, localStorage: { getItem: () => null, setItem() {} },
  fetch: () => Promise.reject(new Error("offline")) });
const source = fs.readFileSync(process.argv[2], "utf8").replace(/loadThemes\(\)\.then\(render\);\s*$/, "");
vm.runInContext(fs.readFileSync(path.join(path.dirname(process.argv[2]), "i18n.js"), "utf8"), context);
vm.runInContext(source, context);
context.records = JSON.parse(process.argv[3]);
vm.runInContext(`api = async () => records.map(r => Object.assign({}, r));
  state.page = "safeguards"; state.host = "local"; state.safeguardsPrimed.add("local");
  state.safeguardMuted.local = new Set();`, context);
const poll = async () => { vm.runInContext("state.safeguardTick = 1", context); await vm.runInContext("pollSafeguards()", context); };
(async () => {
  await vm.runInContext("pages.safeguards(clear(document.getElementById('main')))", context);
  const select = document.getElementById("safeguard-kind"), heading = main.firstChild, tbody = main.findTag("tbody");
  const rows = () => main.findTag("tbody").children.length;
  const before = rows();
  await poll(); await poll();
  const same = { select: document.getElementById("safeguard-kind") === select, heading: main.firstChild === heading,
    tbody: main.findTag("tbody") === tbody, connected: select.isConnected };
  context.records.push({ v: 1, time: "2026-11-07T10:02:00Z", run: "claude-1", kind: "firewall", level: "warning",
    what: "tcp to 198.51.100.9:22", why: "not allowed", fix: "x", stays: false, count: 1, id: "c3" });
  await poll();
  const after = { select: document.getElementById("safeguard-kind") === select, heading: main.firstChild === heading,
    rows: rows(), options: select.all("option").length };
  context.records.splice(0, 1);  // (an old record the host no longer lists)
  await poll();
  const gone = { rows: rows(), seen: vm.runInContext("state.safeguardsSeen.size", context) };
  console.log(JSON.stringify({ before, same, after, gone }));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_an_unchanged_poll_leaves_the_page_as_it_is_and_a_new_record_only_fills_the_table(tmp_path):
    """Class review round 2 (R2A-6): every second poll (10 s) tore the Safeguards page down and built it again, also
    when nothing changed - the Kind list closed under the pointer, the focus and a selection in "To allow it" were
    lost, a screen reader was told the page anew. As the other polled pages: an unchanged answer changes nothing; a
    new record redraws only the table (the heading and the Kind list stay the same nodes)."""
    driver = tmp_path / "poll.js"
    driver.write_text(POLL_DRIVER)
    run = subprocess.run(["node", str(driver), str(WEB / "app.js"), json.dumps(RECORDS)], capture_output=True,
                         text=True, timeout=60)
    assert run.returncode == 0, run.stderr
    result = json.loads(run.stdout)
    assert result["before"] == 2
    assert result["same"] == {"select": True, "heading": True, "tbody": True, "connected": True}, result
    assert result["after"]["select"] and result["after"]["heading"] and result["after"]["rows"] == 3, result
    assert result["after"]["options"] == 3, "every kind, firewall, oom"
    assert result["gone"] == {"rows": 2, "seen": 2}, "what was seen: the host's records now, not every one ever"
