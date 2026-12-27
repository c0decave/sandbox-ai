"""The web page fixes what it meets right where it meets it (direct-fix round 0.2.87, audit 4): no command to copy,
no page to go to first - the fix with one button, then the action that was asked for goes on.

- Terminals without xterm.js (F1): POST /api/vendor (sandbox-ai web vendor, pinned and SHA-512 checked) from the
  page, which then loads again and opens the terminal that was asked for.
"""
import json
import shutil

import pytest

from test_web import FAKE_DOM, home, logged_in, run_driver, server  # noqa: F401 - the fixtures
import test_web as tw

w = tw.w
NODE = pytest.mark.skipif(not shutil.which("node"), reason="needs node")


# --- F1: terminals need xterm.js ------------------------------------------------------------------------------

def test_the_page_fetches_xterm_asked_first_and_says_when_it_cannot(logged_in, monkeypatch):
    fetched = []
    logged_in.svc.api.vendorer = lambda: fetched.append(True)
    monkeypatch.setattr(w, "vendored", lambda: bool(fetched))
    status, out = logged_in("POST", "/api/vendor", {})
    assert status == 200 and out == {"terminals": True, "changed": True} and fetched == [True], out
    status, out = logged_in("POST", "/api/vendor", {})  # there already: nothing fetched again
    assert status == 200 and out["changed"] is False and fetched == [True], out

    def offline():
        raise OSError("registry.npmjs.org: name not known")
    monkeypatch.setattr(w, "vendored", lambda: False)
    logged_in.svc.api.vendorer = offline
    status, out = logged_in("POST", "/api/vendor", {})
    assert status == 502 and out["code"] == "vendor-failed" and "name not known" in out["params"]["error"], out


def test_the_vendor_route_needs_a_login(tmp_path):
    svc = tw.service()
    status, _, body = svc.handle("POST", "/api/vendor", tw.HEADERS, b'{"confirm": true}', "192.0.2.1")
    assert status in (401, 403), body


VENDOR_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {}, kept = {};
  let reloaded = 0;
  context.sessionStorage = { getItem: k => (k in kept ? kept[k] : null), setItem: (k, v) => { kept[k] = String(v); }, removeItem: k => { delete kept[k]; } };
  context.location.reload = () => { reloaded++; };
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: false }; state.host = "local"; state.hosts = [{ name: "local", kind: "local" }];', context);
  const sent = [];
  answer = (method, path, body) => { sent.push([method, path, JSON.parse(body || "{}")]); return { terminals: true, changed: true }; };
  vm.runInContext('openTerminal({ host: "ct1", kind: "update" }, "update ct1")', context);
  await settle();
  const box = document.getElementById("toasts");
  result.said = box.textContent.includes("xterm.js") && !box.textContent.includes("sandbox-ai web vendor");
  const get = box.all().filter(n => n.tagName === "button" && n.textContent === "Get terminals now");
  result.buttons = get.length;
  if (get.length) { get[0].fire("click"); await settle(); }
  result.sent = sent;
  result.reloaded = reloaded;
  result.pending = JSON.parse(kept["sandbox-ai-pending-terminal"] || "null");
  // after the reload, with xterm.js: the terminal asked for is opened, once
  const opened = [];
  context.window.Terminal = function () {};
  vm.runInContext('openTerminal = (params, title) => { globalThis.__opened.push([params, title]); };', context);
  context.__opened = opened;
  vm.runInContext('openPendingTerminal(); openPendingTerminal();', context);
  result.opened = opened;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_a_terminal_without_xterm_offers_to_fetch_it_then_opens_after_the_reload(tmp_path):
    result = run_driver(tmp_path, VENDOR_DRIVER, "vendor")
    assert result["said"] is True and result["buttons"] == 1, result
    assert result["sent"] == [["POST", "/api/vendor", {}]] and result["reloaded"] == 1, result
    assert result["pending"] == {"params": {"host": "ct1", "kind": "update"}, "title": "update ct1"}, result
    assert result["opened"] == [[{"host": "ct1", "kind": "update"}, "update ct1"]], result


# --- F3/F4: a host too old, in a toast: Update HOST now, then the same action again ----------------------------

FAILED_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1";', context);
  let updated = false, tries = 0;
  answer = (method, path, body) => {
    if (path === "/api/hosts/ct1/update") { updated = true; return { name: "ct1", before: "0.2.1", after: "0.2.87", changed: true, notes: [] }; }
    if (path === "/api/hosts/local/update") return { name: "local", before: "0.2.86", after: "0.2.87", changed: true, notes: [] };
    if (path === "/api/hosts/ct1/net/web/peek") { tries++; return updated ? { ok: true } : { __status: 409, __error: "sandbox-ai 0.2.1 on ct1 does not know net peek", __code: "host-too-old", __params: { host: "ct1", version: "0.2.1", what: "net peek" } }; }
    return { __status: 404 };
  };
  const again = async () => { await vm.runInContext('api', context)("POST", "/api/hosts/ct1/net/web/peek", {}); result.again = true; };
  try { await again(); } catch (e) { vm.runInContext('failed', context)("Could not peek", again)(e); }
  await settle();
  const box = document.getElementById("toasts");
  result.text = box.textContent;
  const update = box.all().filter(n => n.tagName === "button" && n.textContent === "Update ct1 now");
  result.buttons = update.length;
  result.title = update.length ? update[0].getAttribute("title") : null;
  if (update.length) { update[0].fire("click"); await settle(); }
  result.tries = tries;
  // this machine: its own command, its own words
  const local = vm.runInContext('updateButton("local", null)', context);
  result.local = [local.all().find(n => n.tagName === "button").textContent, local.all().find(n => n.tagName === "button").getAttribute("title")];
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_a_toast_of_a_host_too_old_updates_it_and_does_the_action_again(tmp_path):
    result = run_driver(tmp_path, FAILED_DRIVER, "failed-update")
    assert result["buttons"] == 1 and result["title"] == "sandbox-ai hosts update ct1", result
    assert "update it on the page Hosts" not in result["text"], result
    assert result["tries"] == 2 and result["again"] is True, result
    assert result["local"] == ["Update this machine now", "sandbox-ai update"], result


# --- F26: this machine is offered its update too -----------------------------------------------------------------

def test_this_machines_update_runs_from_the_page_and_in_a_terminal_where_sudo_asks(logged_in, monkeypatch):
    done = []
    logged_in.svc.api.updater = lambda host, version=None, sudo=None, from_here=False, installation=None: (
        done.append((host, sudo)) or {"name": host, "before": "0.2.86", "after": "0.2.87", "changed": True})
    status, out = logged_in("POST", "/api/hosts/local/update", {})
    assert status == 200 and out["after"] == "0.2.87" and done == [("local", None)], out
    hosts = w.module("hosts")
    monkeypatch.setattr(hosts, "update_terminal", lambda name, version=None, **kw: ["sudo", "--", "sandbox-ai", "update"])
    host, argv = w.terminal_command({"host": "local", "kind": "update"})
    assert host == "local" and argv[:2] == ["sudo", "--"], argv
    with pytest.raises(w.Refused):
        w.terminal_command({"host": "local", "kind": "update", "installation": "system"})


# --- F31/F33/F22: the "older host" views offer its update, never "sandbox-ai update" for another host -----------

OLDER_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.hosts = [{ name: "local", kind: "local" }, { name: "ct1", kind: "ssh" }];', context);
  answer = (method, path) => (path === "/api/hosts/ct1/update" ? { name: "ct1", before: "0.2.1", after: "0.2.87", changed: true } : { __status: 404 });
  const buttons = (n) => n.all().filter(x => x.tagName === "button").map(x => [x.textContent, x.getAttribute("title")]);
  let again = 0;
  context.__again = () => { again++; };
  const failedThere = vm.runInContext('olderFailed(new ApiError(502, "sandbox-ai canaries failed on ct1 (exit status 2)", null, "command-failed", { host: "ct1", command: "sandbox-ai canaries", status: "2" }), "ct1", () => __again())', context);
  result.remote = buttons(failedThere);
  result.text = failedThere.textContent;
  failedThere.all().find(x => x.tagName === "button" && x.textContent === "Update ct1 now").fire("click"); await settle();
  result.again = again;
  const here = vm.runInContext('olderFailed(new ApiError(502, "x", null, "command-failed", { host: "local", command: "sandbox-ai canaries", status: "2" }), "local", null)', context);
  result.local = buttons(here);
  const row = vm.runInContext('approvalRow({ id: "q1", host: "ct1", kind: "browser", url: "https://example.org/", host_too_old: "0.1.70", question: "open it?", max_scope: "once" }, { rows: new Map(), selected: new Set() })', context);
  result.row = buttons(row.row).map(b => b[0]);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_an_older_hosts_view_offers_its_update_and_shows_it_again(tmp_path):
    result = run_driver(tmp_path, OLDER_DRIVER, "older")
    assert ["Update ct1 now", "sandbox-ai hosts update ct1"] in result["remote"], result
    assert "sandbox-ai update)" not in result["text"], result
    assert result["again"] == 1, result
    assert result["local"] == [], result  # (this machine runs the service's own version)
    assert "Update ct1 now" in result["row"] and "Deny" in " ".join(result["row"]), result


def test_a_host_without_the_mode_command_is_too_old_so_the_page_offers_its_update(logged_in):
    logged_in.runner.answers[("mode",)] = (2, "", "sandbox-ai: unknown command 'mode'\n")
    status, out = logged_in("GET", "/api/hosts/ct1/mode/web")
    assert status == 409 and out["code"] == "host-too-old" and out["params"]["host"] == "ct1", out


# --- F15: a live toolchain the store lacks: added from the catalog, then mounted ---------------------------------

TOOLCHAIN_DRIVER = FAKE_DOM + r"""
const posts = () => calls.filter(c => c.method !== "GET").map(c => [c.path, JSON.parse(c.body)]);
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.page = "logs"; state.hosts = [{ name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }];', context);
  let store = [];
  answer = (method, path) => {
    if (path === "/api/hosts/ct1/toolchains") return store;
    if (path === "/api/hosts/ct1/install-items") return { items: [{ id: "toolchain:go", kind: "toolchains", name: "go", title: "Go 1.27.3", installed: false },
      { id: "toolchain:jdk", kind: "toolchains", name: "jdk", title: "JDK 21", installed: true }, { id: "image:claude", kind: "images", name: "claude", installed: false }], problems: [] };
    if (path === "/api/hosts/ct1/starts") return [{ name: "web", id: "web-1", kind: "session", state: "running", directory: "/d" }];
    if (method === "GET") return path.includes("/limits/") ? {} : [];
    return { output: "done" };
  };
  const terminals = [];
  vm.runInContext('openTerminal = (params, title, onClose) => { globalThis.__terminals.push([params, title, onClose]); };', context);
  context.__terminals = terminals;
  vm.runInContext('resourcesCard(__main, { name: "web", id: "web-1", host: "ct1", state: "running", kind: "session", directory: "/d", keep: true })', context);
  await settle(); await settle();
  const card = document.getElementById("resources-card"), select = document.getElementById("tc-choice");
  result.offered = select.all().filter(n => n.tagName === "option").map(o => [o.value, o.textContent]);
  result.note = card.textContent.includes("sandbox-ai toolchain add");
  select.value = "catalog:toolchain:go"; select.fire("change");
  button(card, "Add toolchain").fire("click");
  result.question = card.all().map(n => n.textContent).find(text => text.startsWith("Add Go 1.27.3 from the signed catalog to ct1"));
  button(card, "Yes, add and mount it").fire("click"); await settle();
  result.terminal = terminals.map(([params, title]) => [params, title]);
  store = [{ name: "go", version: "1.27.3", toolchain: "go", commands: ["go"], hosts: [], allow: [] }];
  await terminals[0][2](); await settle();
  result.posts = posts();
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_a_toolchain_the_store_lacks_is_added_from_the_catalog_then_mounted(tmp_path):
    result = run_driver(tmp_path, TOOLCHAIN_DRIVER, "toolchain-catalog")
    assert result["offered"] == [["", "Choose a toolchain…"], ["catalog:toolchain:go", "Go 1.27.3"]], result
    assert result["note"] is False and result["question"], result
    assert result["terminal"] == [[{"kind": "install-items", "host": "ct1", "items": "toolchain:go"}, "add go on ct1"]], result
    assert result["posts"] == [["/api/hosts/ct1/toolchains/web", {"toolchain": "go", "confirm": True}]], result


# --- F7/W1: a preset that is not ready: what it needs installed right there, then the start --------------------

PRESET_DRIVER = FAKE_DOM + r"""
const buttonIn = (node, text) => node.all().find(n => n.tagName === "button" && n.textContent === text);
const byId = (id) => body.all().find(n => n.id === id);
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.hosts = [{ name: "local", kind: "local" }, { name: "ct1", kind: "ssh", ssh: "root@ct1" }]; var terminalsOpened = []; openTerminal = (params, title, onClose) => { terminalsOpened.push([params, onClose]); };', context);
  vm.runInContext('state.page = "starts"; state.startsHost = "ct1";', context);
  const PRESET = { id: "android-dev", title: "Android", agents: ["claude"], category: "dev", values: [], options: ["--toolchain", "android-sdk"] };
  let ready = false;
  answer = (method, path) => (path.endsWith("/presets") ? [{ id: PRESET.id, title: PRESET.title, agents: PRESET.agents, category: PRESET.category }]
    : path.endsWith(`/presets/${PRESET.id}`) ? PRESET
    : path.endsWith(`/presets/${PRESET.id}/check`) ? (ready ? { ok: true, output: "" } : { ok: false, output: "missing: toolchain android-sdk is not in the store yet (the start offers to add it): sandbox-ai toolchain add android-sdk" })
    : path.endsWith("/fix-plan") ? { questions: "all", mode: "medium", fixes: [] }
    : []);
  await vm.runInContext("pages.starts(__main)", context); await settle();
  byId("agent").value = "claude"; byId("agent").fire("change"); await settle();
  byId("preset").value = PRESET.id; byId("preset").fire("change"); await settle();
  byId("workspace").value = "/srv/app"; byId("options").value = ""; byId("name").value = "app";
  buttonIn(main, "Start in a terminal").fire("click"); await settle();
  const status = byId("start-status");
  result.text = status.textContent;
  result.buttons = status.all().filter(n => n.tagName === "button").map(n => n.textContent);
  buttonIn(status, "Install what it needs and start").fire("click"); await settle();
  const opened = vm.runInContext("terminalsOpened", context);
  result.install = opened[0][0];
  ready = true;
  opened[0][1](); await settle(); await settle();
  const last = vm.runInContext("terminalsOpened[terminalsOpened.length - 1][0]", context);
  result.started = last.kind === "start" ? JSON.parse(last.options).slice(0, 2) : last;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_a_preset_not_ready_installs_what_it_needs_then_starts(tmp_path):
    result = run_driver(tmp_path, PRESET_DRIVER, "preset-install")
    assert "nothing was started" not in result["text"] and "android-sdk" in result["text"], result
    assert result["buttons"] == ["Install what it needs and start", "Start, fixing what is missing"], result
    assert result["install"] == {"kind": "install-items", "host": "ct1", "items": "preset:android-dev"}, result
    assert result["started"] == ["--preset", "android-dev"], result


# --- F12/W7: a secret missing everywhere (or on this machine): a value field, kept there, then the resume ---------

SAVED = (0, json.dumps({"session": "web", "state": "stopped", "options": ["--secret-env", "GH_TOKEN=gh_token_x"]}), "")


def test_a_resume_here_that_lacks_a_secret_is_refused_naming_it(logged_in):
    logged_in.runner.answers[("session", "options")] = SAVED
    logged_in.runner.answers[("secrets", "list")] = (0, "NAME STORE\nother file\n", "")
    status, out = logged_in("POST", "/api/hosts/local/starts/web/resume", {})
    assert status == 409 and out["code"] == "secrets-missing" and out["params"]["names"] == "gh_token_x", out
    assert not [args for host, args in logged_in.runner.calls if args[:1] == ["resume"]], "no resume ran"


SECRET_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "local"; state.page = "starts"; state.hosts = [{ name: "local", kind: "local" }];', context);
  let kept = false;
  const resumes = [], set = [];
  answer = (method, path, body) => {
    if (path === "/api/hosts/local/secrets/gh_token_x") { set.push(JSON.parse(body)); kept = true; return { output: "kept" }; }
    if (path === "/api/hosts/local/starts/web/resume") {
      resumes.push(1);
      return kept ? { output: "resumed" } : { __status: 409, __error: "local keeps no secret gh_token_x", __code: "secrets-missing", __params: { host: "local", names: "gh_token_x", here: "" } };
    }
    if (path.endsWith("/review")) return { review: null };
    if (path.endsWith("/again") || path.endsWith("/kept")) return { items: [] };
    return { __status: 404 };
  };
  const button = vm.runInContext('el("button", {}, "Resume")', context);
  main.append(button);
  await vm.runInContext('reviewThenResume', context)(main, { name: "web", host: "local" }, button);
  await settle();
  const box = document.getElementById("toasts");
  const field = box.all().find(n => n.tagName === "input" && n.getAttribute("aria-label") === "gh_token_x");
  result.field = Boolean(field);
  const go = box.all().find(n => n.tagName === "button" && n.textContent === "Keep on local and go on");
  result.button = Boolean(go);
  go.fire("click"); await settle();
  result.emptyRefused = set.length === 0;
  field.value = "s3cr3t-value"; go.fire("click"); await settle(); await settle();
  result.set = set;
  result.cleared = field.value === "";
  result.resumes = resumes.length;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_the_page_asks_for_a_missing_secret_keeps_it_and_resumes_again(tmp_path):
    result = run_driver(tmp_path, SECRET_DRIVER, "secret-field")
    assert result["field"] is True and result["button"] is True and result["emptyRefused"] is True, result
    assert result["set"] == [{"secret": "s3cr3t-value"}] and result["cleared"] is True, result
    assert result["resumes"] == 2, result


# --- F13/F14: a live browser or service: "Build it" and "Restart with it" instead of "What helps: sandbox-ai ..." --

def test_a_restart_takes_the_hosts_own_words_for_it_and_nothing_else(logged_in):
    body = {"restart": True, "confirm": True, "restart_with": [["--browser", "chromium"], ["--browser-control", "both"]]}
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/resume", body)
    assert status == 200, out
    assert logged_in.runner.calls[-1] == ("ct1", ["resume", "--restart", "--browser=chromium", "--browser-control=both",
                                                  "web"])
    for bad in ([["--mount", "/:/x"]], [["--browser", "--privileged"]], [["--browser", "a b"]], [["--vpn"]]):
        status, out = logged_in("POST", "/api/hosts/ct1/starts/web/resume", {**body, "restart_with": bad})
        assert status == 400, (bad, out)
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/resume",
                            {"restart": True, "restart_with": [["--browser", "chromium"]]})
    assert status == 400 and out["confirm"] == "start-restart", out


BROWSER_DRIVER = FAKE_DOM + r"""
const posts = () => calls.filter(c => c.method !== "GET").map(c => [c.path, JSON.parse(c.body)]);
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.page = "logs"; state.hosts = [{ name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }];', context);
  let answerBrowser = { ok: false, code: "image-missing", message: "The image of the browser is not built", build: ["build", "browser"] };
  answer = (method, path) => {
    if (path === "/api/hosts/ct1/starts/web/browser") return answerBrowser;
    if (path === "/api/hosts/ct1/starts/web/resume") return { output: "restarted" };
    if (path === "/api/hosts/ct1/starts") return [{ name: "web", id: "web-1", kind: "session", state: "running", directory: "/d" }];
    if (method === "GET") return path.includes("/limits/") ? {} : [];
    return { output: "done" };
  };
  const terminals = [];
  vm.runInContext('openTerminal = (params, title, onClose) => { globalThis.__terminals.push([params, title, onClose]); };', context);
  context.__terminals = terminals;
  vm.runInContext('resourcesCard(__main, { name: "web", id: "web-1", host: "ct1", state: "running", kind: "session", directory: "/d", keep: true })', context);
  await settle();
  const card = document.getElementById("resources-card");
  const kind = document.getElementById("browser-live-kind");
  kind.value = "chromium"; kind.fire("change");
  button(card, "Start its browser now").fire("click");
  button(card, "Yes, start it").fire("click"); await settle();
  result.text = card.textContent.includes("What helps");
  button(card, "Build it").fire("click");
  result.terminal = terminals.map(([p, title]) => [p, title]);
  answerBrowser = { ok: false, code: "restart", message: "restart it with the browser", restart: ["resume", "web", "--restart", "--browser", "chromium"] };
  terminals[0][2](); await settle();
  result.browserPosts = posts().filter(([p]) => p.endsWith("/browser")).length;
  button(card, "Restart with it").fire("click");
  button(card, "Yes, restart it").fire("click"); await settle();
  result.restart = posts().filter(([p]) => p.endsWith("/resume"));
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_a_live_browser_builds_its_image_or_restarts_with_it_right_there(tmp_path):
    result = run_driver(tmp_path, BROWSER_DRIVER, "browser-live")
    assert result["text"] is False, result
    assert result["terminal"] == [[{"kind": "build", "host": "ct1", "target": "browser"}, "build browser"]], result
    assert result["browserPosts"] == 2, result
    assert result["restart"] == [["/api/hosts/ct1/starts/web/resume", {"restart": True, "restart_with": [["--browser", "chromium"]], "confirm": True}]], result


# --- F19: ARTEX's console through the service, behind its login (artex_web_proxy) -------------------------------

import socket  # noqa: E402
import threading  # noqa: E402

CONSOLE = {"run": "codex-1", "name": "web", "url": "http://127.0.0.1:8787", "user": "admin", "password": "pw-1",
           "data": "volume", "volume": "artex-web"}


def console_server():
    """A stand-in for ARTEX's console on 127.0.0.1: answers each request with the head it got, then closes."""
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(8)
    seen = []

    def serve():
        while True:
            try:
                conn, _ = listener.accept()
            except OSError:
                return
            with conn:
                data = b""
                while b"\r\n\r\n" not in data:
                    chunk = conn.recv(4096)
                    if not chunk:
                        break
                    data += chunk
                seen.append(data.decode())
                body = b"console page"
                conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\nConnection: close\r\n\r\n%s" % (len(body), body))
    thread = threading.Thread(target=serve, daemon=True)
    thread.start()

    def stop():
        listener.shutdown(socket.SHUT_RDWR)
        listener.close()
        thread.join(timeout=5)
    return listener, seen, stop


def ask_proxy(port, head):
    with socket.create_connection(("127.0.0.1", port), timeout=10) as conn:
        conn.sendall(head.encode())
        data = b""
        while True:
            chunk = conn.recv(4096)
            if not chunk:
                return data.decode()
            data += chunk


def test_the_console_proxy_lets_through_only_a_live_session_and_names_the_console_its_own_address():
    proxy = w.module("artex_web_proxy")
    listener, seen, stop = console_server()
    port = listener.getsockname()[1]
    allowed = lambda headers: "__Host-sandbox-ai=good" in (headers.get("Cookie") or "")  # noqa: E731
    proxies = proxy.Proxies("127.0.0.1", 0, None, allowed, lambda *a: ["false"], "__Host-sandbox-ai")
    try:
        at = proxies.open("local", "web", port)
        assert proxies.open("local", "web", port) == at, "one proxy per console"
        refused = ask_proxy(at, "GET / HTTP/1.1\r\nHost: box.lan:%d\r\n\r\n" % at)
        assert refused.startswith("HTTP/1.1 401") and not seen, refused
        answer = ask_proxy(at, "GET /api/x HTTP/1.1\r\nHost: box.lan:%d\r\nOrigin: https://box.lan:%d\r\n"
                               "Cookie: artex_token=t1; __Host-sandbox-ai=good\r\nConnection: keep-alive\r\n\r\n"
                           % (at, at))
        assert answer.startswith("HTTP/1.1 200") and answer.endswith("console page"), answer
        got = seen[0]
        assert got.startswith("GET /api/x HTTP/1.1\r\n") and f"Host: 127.0.0.1:{port}" in got, got
        assert f"Origin: http://127.0.0.1:{port}" in got and "Connection: close" in got, got
        assert "artex_token=t1" in got and "sandbox-ai=good" not in got, "the session never reaches ARTEX"
    finally:
        proxies.close_all()
        stop()


def test_a_websocket_of_the_console_is_passed_on_as_one():
    proxy = w.module("artex_web_proxy")
    head = proxy.upstream_head("GET /ws HTTP/1.1", [("Host", "x:1"), ("Upgrade", "websocket"), ("Connection", "Upgrade"),
                                                   ("Cookie", "__Host-sandbox-ai=s")], 8787, "__Host-sandbox-ai").decode()
    assert "Upgrade: websocket" in head and head.endswith("Host: 127.0.0.1:8787\r\nConnection: Upgrade\r\n\r\n"), head
    assert "Cookie" not in head
    assert proxy.parse_head(b"GET http://evil/ HTTP/1.1\r\n\r\n") is None  # (no absolute form: a proxy for one console)


def test_another_hosts_console_goes_through_an_ssh_forward_with_its_own_settings(monkeypatch):
    hosts = w.module("hosts")
    hosts.save({"ct1": hosts.check("ct1", {"ssh": "root@192.0.2.10", "port": 2222})})
    argv = w.artex_forward_argv("ct1", 40001, 8787)
    assert argv[0] == "ssh" and "-N" in argv and "ExitOnForwardFailure=yes" in argv and "2222" in argv, argv
    assert argv[argv.index("-L") + 1] == "127.0.0.1:40001:127.0.0.1:8787" and argv[-2:] == ["--", "root@192.0.2.10"]


def test_open_console_answers_the_port_of_its_proxy(logged_in):
    opened = []

    class Fake:
        def open(self, host, name, port):
            opened.append((host, name, port))
            return 8444
    logged_in.runner.answers[("artex", "console")] = (0, json.dumps(CONSOLE), "")
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/artex/open", {})
    assert status == 503, out  # (no running service: nothing to open it through)
    logged_in.svc.api.artex_proxies = Fake()
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/artex/open", {})
    assert status == 200 and out == {"port": 8444} and opened == [("ct1", "web", 8787)], out
    assert "pw-1" not in json.dumps(out)


def test_the_console_needs_this_services_name_and_a_live_session():
    secret = tw.add_user("u2")
    svc = tw.service()
    _, headers, _ = tw.login(svc, secret, user="u2")
    cookie = tw.cookie_of(headers)
    assert svc.console_allowed({"Host": "localhost:8444", "Cookie": cookie}) is True
    assert svc.console_allowed({"Host": "localhost:8444", "Cookie": "__Host-sandbox-ai=nothing"}) is False
    assert svc.console_allowed({"Host": "evil.example:8444", "Cookie": cookie}) is False


def test_end_to_end_the_running_service_opens_a_console_on_a_port_of_its_own_behind_its_login(server):
    from test_web import https, cookie_of  # noqa: PLC0415
    import ssl as ssl_  # noqa: PLC0415
    listener, seen, stop = console_server()
    console = listener.getsockname()[1]
    status, headers, body = https(server, "POST", "/api/login", {"user": "admin", "password": "correct horse battery",
                                                                 "code": tw.code(server["secret"])})
    assert status == 200, body
    cookie, csrf = cookie_of(headers), json.loads(body)["csrf"]
    w.Handler.service.api.runner = tw.FakeRunner({("artex", "console"): (0, json.dumps(
        {**CONSOLE, "url": f"http://127.0.0.1:{console}"}), "")})
    try:
        status, _, body = https(server, "POST", "/api/hosts/local/starts/web/artex/open", {},
                                {"Cookie": cookie, "X-CSRF-Token": csrf})
        assert status == 200, body
        port = json.loads(body)["port"]
        assert port != server["port"]

        def get(extra):
            raw = socket.create_connection(("127.0.0.1", port), timeout=10)
            with server["context"].wrap_socket(raw, server_hostname="localhost") as sock:
                sock.sendall(f"GET / HTTP/1.1\r\nHost: localhost:{port}\r\n{extra}\r\n".encode())
                data = b""
                while True:
                    try:
                        chunk = sock.recv(4096)
                    except ssl_.SSLError:
                        break
                    if not chunk:
                        break
                    data += chunk
                return data.decode()
        assert get("").startswith("HTTP/1.1 401") and not seen
        page = get(f"Cookie: {cookie}\r\n")
        assert page.startswith("HTTP/1.1 200") and page.endswith("console page"), page
        assert f"Host: 127.0.0.1:{console}" in seen[0] and "sandbox-ai" not in seen[0].split("Cookie", 1)[-1]
    finally:
        w.Handler.service.api.artex_proxies.close_all()
        stop()


# --- Doctor: each check's fix right there (doctor --fix's builds, a login, a terminal where sudo asks) -----------

SUBIDS = {"status": "fail", "check": "Delegated UID/GID ranges", "detail": "none for u", "hint": "sudo usermod ...",
          "group": "Engine", "fix": {"id": "host:subids", "kind": "host", "name": "subids", "verdict": "manual",
                                     "commands": [["sudo", "usermod", "--add-subuids", "100000-165535",
                                                   "--add-subgids", "100000-165535", "u"],
                                                  ["podman", "system", "migrate"]], "terminal": False}}


def test_a_doctor_fix_that_needs_root_runs_the_hosts_own_commands_in_a_terminal(logged_in, monkeypatch):
    monkeypatch.setattr(w, "DOCTOR_SEEN", {})
    with pytest.raises(w.Refused) as before:  # nothing seen of that host's doctor yet: never the browser's commands
        w.terminal_command({"host": "local", "kind": "doctor-fix", "check": SUBIDS["check"]})
    assert before.value.code == "doctor-again"
    logged_in.runner.answers[("doctor", "--json")] = (1, json.dumps([SUBIDS]), "")
    status, out = logged_in("GET", "/api/hosts/local/doctor")
    assert status == 200 and out[0]["fix"]["commands"], out
    host, argv = w.terminal_command({"host": "local", "kind": "doctor-fix", "check": SUBIDS["check"]})
    assert host == "local" and argv == ["sh", "-c", "sudo usermod --add-subuids 100000-165535 --add-subgids "
                                        "100000-165535 u && podman system migrate"], argv
    with pytest.raises(w.Refused) as other:
        w.terminal_command({"host": "local", "kind": "doctor-fix", "check": "Podman"})
    assert other.value.code == "doctor-no-fix"


def test_a_doctor_fix_runs_only_root_and_podman_commands_and_on_another_host_over_its_ssh(logged_in, monkeypatch):
    hosts = w.module("hosts")
    monkeypatch.setattr(w, "DOCTOR_SEEN", {})
    monkeypatch.setattr(hosts, "load", lambda path=None: {"ct1": {"ssh": "u@ct1.example", "port": 22}})
    bad = {**SUBIDS, "check": "Bad", "fix": {**SUBIDS["fix"], "commands": [["rm", "-rf", "/"]]}}
    logged_in.runner.answers[("doctor", "--json")] = (1, json.dumps([SUBIDS, bad]), "")
    assert logged_in("GET", "/api/hosts/ct1/doctor")[0] == 200
    host, argv = w.terminal_command({"host": "ct1", "kind": "doctor-fix", "check": SUBIDS["check"]})
    assert host == "ct1" and argv[0] == "ssh" and argv[1] == "-tt" and argv[-2] == "u@ct1.example", argv
    # (in sh whatever the login shell there is, Homebrew's folders after the host's own PATH: a Mac's podman)
    assert "/opt/homebrew/bin" in hosts.PATH_HEAD
    assert hosts.neutral_script(argv[-1], head=True) == (
        hosts.PATH_HEAD +
        "sudo usermod --add-subuids 100000-165535 --add-subgids 100000-165535 u && podman system migrate"), argv
    with pytest.raises(w.Refused) as refused:
        w.terminal_command({"host": "ct1", "kind": "doctor-fix", "check": "Bad"})
    assert refused.value.code == "doctor-no-fix"


DOCTOR_FIX_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.hosts = [{ name: "local", kind: "local" }, { name: "ct1", kind: "ssh" }];', context);
  const opened = [];
  context.__opened = opened;
  vm.runInContext('openTerminal = (params, title, onClose) => { globalThis.__opened.push([params, title]); if (onClose) onClose(); };', context);
  let again = 0;
  context.__again = () => { again++; };
  const checks = [
    __SUBIDS__,
    { status: "fail", check: "Image sandbox-ai-claude", detail: "not built", hint: "sandbox-ai build claude", fix: { kind: "image", name: "claude", verdict: "offered", commands: [["sandbox-ai", "build", "claude"]] } },
    { status: "warn", check: "Login claude", detail: "none", hint: "sandbox-ai login claude", fix: { kind: "login", name: "claude", verdict: "offered", terminal: true, commands: [["sandbox-ai", "login", "claude"]] } },
    { status: "warn", check: "Plugins claude", detail: "none", hint: "sandbox-ai plugins claude", fix: { kind: "plugin", name: "claude", verdict: "offered", terminal: true, commands: [["sandbox-ai", "plugins", "claude"]] } },
    { status: "fail", check: "Delegated UID/GID ranges more", detail: "too few", hint: "ask", fix: { kind: "host", name: "subids", verdict: "manual", commands: [] } },
  ];
  context.__checks = checks;
  const view = vm.runInContext('doctorView(__checks, { level: 2, host: "ct1", again: () => __again() })', context);
  const fixes = view.all().filter(n => n.tagName === "button" && n.textContent === "Fix it");
  result.count = fixes.length;
  for (const b of fixes) { b.fire("click"); await settle(); }
  result.opened = opened;
  result.again = again;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
""".replace("__SUBIDS__", json.dumps(SUBIDS))


@NODE
def test_the_doctor_page_fixes_each_check_with_one_button_then_checks_again(tmp_path):
    result = run_driver(tmp_path, DOCTOR_FIX_DRIVER, "doctor-fix")
    assert result["count"] == 4, result
    assert [o[0] for o in result["opened"]] == [
        {"host": "ct1", "kind": "doctor-fix", "check": "Delegated UID/GID ranges"},
        {"host": "ct1", "kind": "build", "target": "claude"},
        {"host": "ct1", "kind": "login", "agent": "claude"},
        {"host": "ct1", "kind": "plugins", "agent": "claude"}], result
    assert result["again"] == 4, result
    assert "only shown to copy" not in (tw.WEB / "app.js").read_text()


# --- Safeguards: what would allow it, run from the row after one question ----------------------------------------

SAFEGUARD_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.page = "safeguards"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  const sent = [];
  answer = (method, path, body) => { sent.push([method, path, JSON.parse(body || "{}")]); return { output: "ok" }; };
  const records = [
    { id: "1", time: "2026-12-24T10:00:00Z", run: "web", kind: "dns", level: "warning", what: "lookup of pypi.org", why: "not allowed", fix: "sandbox-ai net allow web --allow-host pypi.org" },
    { id: "2", time: "2026-12-24T10:00:01Z", run: "web", kind: "firewall", level: "warning", what: "tcp to 192.0.2.7:5432", why: "drops it", fix: "sandbox-ai net allow web --allow-tcp 192.0.2.7:5432" },
    { id: "3", time: "2026-12-24T10:00:02Z", run: "web", kind: "taint", level: "warning", what: "x", why: "y", fix: "sandbox-ai net untaint web takes the taint back (only if you trust what entered); else stop" },
    { id: "4", time: "2026-12-24T10:00:03Z", run: "web", kind: "dns-list", level: "warning", what: "ads.example", why: "list", fix: "a list you ticked refuses it: if you trust it, sandbox-ai dns-lists allow ads.example (every run of the project), or start with --no-dns-lists" },
    { id: "5", time: "2026-12-24T10:00:04Z", run: "web", kind: "dns", level: "warning", what: "lookup of x.invalid", why: "reserved", fix: "nothing to allow: such a name never exists", stays: true },
    { id: "6", time: "2026-12-24T10:00:05Z", run: null, kind: "dns", level: "warning", what: "lookup", why: "w", fix: "sandbox-ai net allow RUN --allow-host a.example" },
  ];
  context.__records = records;
  context.__main = document.createElement("main");
  vm.runInContext('show = (page) => { globalThis.__shown = page; };', context);
  await vm.runInContext("pages.safeguards(__main, __records)", context); await settle();
  const allow = () => context.__main.all().filter(n => n.tagName === "button" && n.textContent === "Allow…");
  result.count = allow().length;
  const n = result.count;
  for (let i = 0; i < n; i++) {
    allow()[i].fire("click"); await settle();
    const yes = context.__main.all().find(x => x.tagName === "button" && x.textContent === "Yes, allow it");
    yes.fire("click"); await settle();
  }
  result.sent = sent;
  result.shown = context.__shown;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_a_safeguards_row_allows_what_it_refused_after_one_question(tmp_path):
    result = run_driver(tmp_path, SAFEGUARD_DRIVER, "safeguard-fix")
    assert result["count"] == 4, result
    assert sorted(result["sent"], key=lambda s: s[1] + json.dumps(s[2])) == sorted([
        ["POST", "/api/hosts/ct1/net/web", {"op": "allow", "allow_host": ["pypi.org"], "confirm": True}],
        ["POST", "/api/hosts/ct1/net/web", {"op": "allow", "allow_tcp": ["192.0.2.7:5432"], "confirm": True}],
        ["POST", "/api/hosts/ct1/net/web/untaint", {"confirm": True}],
        ["POST", "/api/hosts/ct1/dns-lists/allow", {"names": ["ads.example"], "everywhere": True, "confirm": True}],
    ], key=lambda s: s[1] + json.dumps(s[2])), result
    assert result["shown"] == "safeguards", result


# --- F23: the package guard and the secret guard allow in every run of the project with one button ---------------

def test_a_guard_question_is_allowed_in_every_run_of_its_project_by_its_own_command(logged_in):
    questions = [{"id": "1-2", "run": "web", "kind": "url", "package": {"ecosystem": "pypi", "name": "requests",
                                                                        "allow": "sandbox-ai packages allow pypi:requests"}},
                 {"id": "1-3", "run": "web", "kind": "url", "secret": {"host": "paste.example", "found": [{"id": "x"}],
                                                                       "allow": "sandbox-ai secret-guard allow "
                                                                                "google-api-key@paste.example"}},
                 {"id": "1-4", "run": "web", "kind": "url", "package": {"allow": "sandbox-ai packages allow pypi:x; rm -rf /"}}]
    logged_in.runner.answers[("approvals", "list")] = (0, json.dumps(questions), "")
    logged_in.runner.answers[("list",)] = (0, json.dumps([{"name": "web", "run": "web", "workspace": "/home/u/web"}]), "")
    status, out = logged_in("POST", "/api/hosts/ct1/approvals/1-2/keep", {"run": "web"})
    assert status == 400 and out["confirm"] == "approval-keep", out
    for ident, argv in (("1-2", ["packages", "allow", "pypi:requests", "--project", "/home/u/web"]),
                        ("1-3", ["secret-guard", "allow", "google-api-key@paste.example", "--project", "/home/u/web"])):
        logged_in.runner.calls.clear()
        status, out = logged_in("POST", f"/api/hosts/ct1/approvals/{ident}/keep", {"run": "web", "confirm": True})
        assert status == 200 and logged_in.runner.calls[-1] == ("ct1", argv), (out, logged_in.runner.calls)
    status, out = logged_in("POST", "/api/hosts/ct1/approvals/1-4/keep", {"run": "web", "confirm": True})
    assert status == 400, out
    status, out = logged_in("POST", "/api/hosts/ct1/approvals/9-9/keep", {"run": "web", "confirm": True})
    assert status == 404, out


GUARD_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  const sent = [];
  answer = (method, path, body) => { sent.push([method, path, JSON.parse(body || "{}")]); return { output: "allowed" }; };
  const note = vm.runInContext('packageNote({ id: "1-2", run: "web", host: "ct1", package: { name: "requests", allow: "sandbox-ai packages allow pypi:requests" } })', context);
  const box = document.createElement("div"); box.append(note);
  result.text = box.textContent;
  box.all().find(n => n.tagName === "button" && n.textContent === "Allow in every run of this project").fire("click"); await settle();
  box.all().find(n => n.tagName === "button" && n.textContent === "Yes, allow it").fire("click"); await settle();
  result.sent = sent;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_the_guard_note_has_the_button_not_the_command(tmp_path):
    result = run_driver(tmp_path, GUARD_DRIVER, "guard-keep")
    assert "sandbox-ai packages allow" not in result["text"], result
    assert result["sent"] == [["POST", "/api/hosts/ct1/approvals/1-2/keep", {"run": "web", "confirm": True}]], result


# --- F10: an untrusted project configuration is reviewed and trusted in the warning, then the same start again ----

REVIEW_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.page = "starts"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  const sent = [];
  answer = (method, path, body) => { sent.push([method, path, JSON.parse(body || "{}")]);
    return path.endsWith("/projects/review") ? { path: "/p/.sandbox-ai.json", digest: "b".repeat(64), document: { version: 1, options: ["--dns"] }, trusted: false, problem: null, marks: [] } : { output: "Trusted." }; };
  let again = 0;
  context.__again = () => { again++; };
  vm.runInContext('offerReview("ct1", "/p/.sandbox-ai.json", () => __again())', context);
  const box = document.getElementById("toasts");
  const click = async (label) => { const b = box.all().find(n => n.tagName === "button" && n.textContent === label); if (!b) throw new Error("no " + label + " in " + box.textContent); b.fire("click"); await settle(); };
  await click("Review it here");
  result.shown = box.textContent.includes('"--dns"') && box.textContent.includes("b".repeat(64));
  await click("Trust it and start again…");
  await click("Yes, trust it");
  result.sent = sent.map(s => [s[1], s[2]]);
  result.again = again;
  result.page = vm.runInContext("state.page", context);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_an_untrusted_project_file_is_trusted_in_the_warning_and_the_start_runs_again(tmp_path):
    result = run_driver(tmp_path, REVIEW_DRIVER, "review")
    assert result["shown"] is True, result
    assert result["sent"] == [["/api/hosts/ct1/projects/review", {"path": "/p/.sandbox-ai.json"}],
                              ["/api/hosts/ct1/projects/trust", {"path": "/p/.sandbox-ai.json", "digest": "b" * 64,
                                                                 "confirm": True}]], result
    assert result["again"] == 1 and result["page"] == "starts", result


# --- F27: each outdated item is updated from its row -------------------------------------------------------------

OUTDATED_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.page = "doctor"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  const sent = [], opened = [];
  answer = (method, path, body) => { sent.push([path, JSON.parse(body || "{}")]); return { output: "ok" }; };
  context.__opened = opened;
  vm.runInContext('openTerminal = (params, title) => { globalThis.__opened.push(params); }; show = () => {};', context);
  const items = [{ kind: "mcp", name: "files", command: "sandbox-ai mcp update files --unsigned" },
    { kind: "mcp-instance", name: "files", command: "sandbox-ai mcp restart files" },
    { kind: "toolchain", name: "jdk", command: "sandbox-ai toolchain update jdk@17" },
    { kind: "image", name: "claude", command: "sandbox-ai build claude" },
    { kind: "burp", name: "burp", command: "sandbox-ai mcp burp extension --as burp" }];
  for (const i of items) {
    context.__i = i;
    const node = vm.runInContext('outdatedButton(__i, "ct1")', context);
    const box = document.createElement("div"); box.append(node);
    const b = box.all().find(n => n.tagName === "button");
    if (!b) continue;
    b.fire("click"); await settle();
    const yes = box.all().find(n => n.tagName === "button" && n.textContent === "Yes, update it");
    if (yes) { yes.fire("click"); await settle(); }
  }
  result.sent = sent; result.opened = opened;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_an_outdated_item_is_updated_from_its_row(tmp_path):
    result = run_driver(tmp_path, OUTDATED_DRIVER, "outdated")
    assert result["sent"] == [["/api/hosts/ct1/mcp-update", {"names": ["files"], "unsigned": True, "confirm": True}],
                              ["/api/hosts/ct1/mcp/files/restart", {"older": True, "confirm": True}]], result
    assert result["opened"] == [{"host": "ct1", "kind": "toolchain-update", "line": "jdk@17", "unsigned": ""},
                                {"host": "ct1", "kind": "build", "target": "claude"},
                                # (dead-end round 2, W9: Burp's extension is exported from its row as well)
                                {"host": "ct1", "kind": "burp-extension", "name": "burp"}], result


def test_a_toolchains_update_runs_in_a_terminal_with_only_its_line():
    host, argv = w.terminal_command({"host": "local", "kind": "toolchain-update", "line": "jdk@17"})
    assert argv[-3:] == ["toolchain", "update", "jdk@17"], argv
    for bad in ("--all", "jdk@17 x", ""):
        with pytest.raises(w.Refused):
            w.terminal_command({"host": "local", "kind": "toolchain-update", "line": bad})


# --- F21: a board's import asks for the secrets it lacks and starts it right after ------------------------------

BOARD_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.page = "starts"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  const sent = [], opened = [];
  const bundle = { schema: "sandbox-ai-bundle" };
  let imported = false;
  answer = (method, path, body) => { const b = JSON.parse(body || "{}"); sent.push([path, b.secret || (b.check === false ? "import" : b.check ? "check" : "")]);
    if (path.endsWith("/board-import") && b.check === false) { imported = true; return { board: "demo", command: "sandbox-ai claude --no-config --workspace /w", start: { agent: "claude", options: ["--workspace", "/w"], agent_args: [] }, missing: {} }; }
    if (path.endsWith("/board-import")) return { missing: sent.filter(s => s[0].includes("/secrets/")).length ? { secrets: [] } : { secrets: [{ name: "GITEA_TOKEN", fix: "sandbox-ai secrets set GITEA_TOKEN" }] }, problems: [] };
    return { output: "ok" }; };
  context.__opened = opened;
  vm.runInContext('openTerminal = (params, title) => { globalThis.__opened.push(params); };', context);
  const main = document.createElement("main");
  context.__main = main;
  const card = vm.runInContext("importCard(__main, 'ct1')", context);
  const file = card.all().find(n => n.id === "import-file");
  file.files = [{ text: async () => JSON.stringify(bundle) }];
  card.all().find(n => n.id === "import-as").value = "";
  const click = async (root, label) => { const b = root.all().find(n => n.tagName === "button" && n.textContent === label); if (!b) throw new Error("no " + label + " in " + root.textContent); b.fire("click"); await settle(); };
  await click(card, "Check");
  result.field = card.all().some(n => n.id === "import-secret-0");
  if (!result.field) throw new Error("no field: " + card.textContent + JSON.stringify(sent));
  card.all().find(n => n.id === "import-secret-0").value = "fake-value-1";
  await click(card, "Keep on ct1 and check again");
  result.fieldAfter = card.all().some(n => n.id === "import-secret-0");
  await click(card, "Import");
  await click(card, "Yes, import it");
  await click(document.getElementById("toasts"), "Start it now");
  result.sent = sent; result.opened = opened;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_a_board_import_takes_the_missing_secret_and_starts_the_board_right_after(tmp_path):
    result = run_driver(tmp_path, BOARD_DRIVER, "board")
    assert result["field"] is True and result["fieldAfter"] is False, result
    assert result["sent"] == [["/api/hosts/ct1/board-import", "check"], ["/api/hosts/ct1/secrets/GITEA_TOKEN", "fake-value-1"],
                              ["/api/hosts/ct1/board-import", "check"], ["/api/hosts/ct1/board-import", "import"]], result
    assert result["opened"] == [{"host": "ct1", "kind": "start", "agent": "claude",
                                 "options": json.dumps(["--no-config", "--workspace", "/w"], separators=(",", ":"))}], result


# --- F2: a terminal refused for an older host offers its update, then opens the same terminal again --------------

TERMINAL_OLDER_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.page = "starts"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  const sockets = [];
  context.WebSocket = function (url) { this.url = url; this.readyState = 0; this.send = () => {}; this.close = () => {}; sockets.push(this); };
  context.window.Terminal = function () { this.cols = 80; this.rows = 24; this.open = () => {}; this.loadAddon = () => {}; this.write = () => {}; this.onData = () => {}; this.onResize = () => {}; this.dispose = () => {}; };
  context.getComputedStyle = () => ({ getPropertyValue: () => "monospace" });
  context.location.host = "localhost:8443";
  context.window.addEventListener = () => {}; context.window.removeEventListener = () => {};
  context.URLSearchParams = URLSearchParams; context.TextEncoder = TextEncoder; context.TextDecoder = TextDecoder;
  vm.runInContext('show = () => {}; terminalBoxes = () => document.createElement("div");', context);
  answer = (method, path) => (path === "/api/hosts/ct1/update" ? { name: "ct1", before: "0.2.1", after: "0.2.87", changed: true } : {});
  vm.runInContext('openTerminal({ host: "ct1", kind: "start", agent: "claude", options: "[]", workspace: "/w" }, "claude")', context);
  sockets[0].onclose({ code: 1008, reason: "refused:host-too-old:ct1:0.2.1" });
  await settle();
  const box = document.getElementById("toasts");
  result.text = box.textContent;
  const update = box.all().find(n => n.tagName === "button" && n.textContent === "Update ct1 now");
  result.button = Boolean(update);
  if (update) { update.fire("click"); await settle(); }
  result.sockets = sockets.length;
  result.again = sockets.length > 1 ? sockets[1].url.includes("kind=start") : false;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_a_terminal_refused_for_an_older_host_offers_its_update_then_opens_again(tmp_path):
    result = run_driver(tmp_path, TERMINAL_OLDER_DRIVER, "terminal-older")
    assert "sandbox-ai 0.2.1 on ct1 does not know this yet." in result["text"] and "refused:" not in result["text"], result
    assert result["button"] is True and result["sockets"] == 2 and result["again"] is True, result


# --- F17/F24: a start that cannot be attached is made attachable (or deleted) from its row -----------------------

ATTACH_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.page = "terminals"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  const sent = [], opened = [];
  answer = (method, path, body) => { sent.push([path, JSON.parse(body || "{}")]); return { output: "ok" }; };
  context.__opened = opened;
  vm.runInContext('openTerminal = (params) => { globalThis.__opened.push(params); };', context);
  let again = 0;
  context.__again = () => { again++; };
  for (const [why, state, label, yes] of [["paused", "paused", "Resume and open", null], ["ended", "running", "Restart…", "Yes, restart it"], ["damaged", "damaged", "Delete…", "Yes, delete it"]]) {
    context.__s = { name: "web", state, attach_why: why };
    const cell = document.createElement("td");
    context.__cell = cell;
    const b = vm.runInContext('attachFix(__s, "ct1", __cell, () => __again())', context);
    cell.append(b);
    b.fire("click"); await settle();
    if (yes) { cell.all().find(n => n.tagName === "button" && n.textContent === yes).fire("click"); await settle(); }
  }
  result.sent = sent; result.opened = opened; result.again = again;
  // the Sessions page: a damaged start has Delete…
  const row = vm.runInContext('startRow({ name: "bad", host: "ct1", state: "damaged", kind: "agent" }, [], document.createElement("main"), false)', context);
  result.damagedButtons = row.all().filter(n => n.tagName === "button").map(n => n.textContent || n.getAttribute("aria-label"));
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_a_start_that_cannot_be_attached_is_resumed_restarted_or_deleted_from_its_row(tmp_path):
    result = run_driver(tmp_path, ATTACH_DRIVER, "attach-fix")
    assert result["sent"] == [["/api/hosts/ct1/starts/web/resume", {}],
                              # (a restart: what it lacks there is asked first - audit 4 F11, test_web_resume_fix_plan)
                              ["/api/hosts/ct1/starts/web/fix-plan", {"restart": True}],
                              ["/api/hosts/ct1/starts/web/resume", {"restart": True, "confirm": True}],
                              ["/api/hosts/ct1/starts/web/delete", {"confirm": True}]], result
    assert result["opened"] == [{"kind": "attach", "name": "web", "host": "ct1"}] and result["again"] == 3, result
    assert any("Delete" in (b or "") for b in result["damagedButtons"]), result


# --- F20: HTTPS to an address without a name is revoked here (net revoke --allow ADDRESS, as the app does) -------

NET_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.page = "starts"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  const sent = [];
  answer = (method, path, body) => { if (method === "POST") sent.push([path, JSON.parse(body || "{}")]); return method === "GET" ? { https: [{ address: "192.0.2.7", names: [] }] } : { output: "ok" }; };
  const main = document.createElement("main");
  context.__main = main;
  vm.runInContext('networkCard(__main, { name: "web", host: "ct1", state: "running" })', context);
  await settle(); await settle();
  result.text = main.textContent;
  const b = main.all().find(n => n.tagName === "button" && n.textContent === "Revoke");
  if (b) { b.fire("click"); await settle(); }
  result.sent = sent;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_https_to_an_address_without_a_name_is_revoked_here(tmp_path):
    result = run_driver(tmp_path, NET_DRIVER, "net-revoke")
    assert "sandbox-ai net revoke" not in result["text"], result
    assert result["sent"] == [["/api/hosts/ct1/net/web", {"op": "revoke", "allow": ["192.0.2.7"]}]], result


# --- F8: a needed fix that needs root is shown and run in a terminal; the start goes on after ---------------------

def test_a_starts_root_fix_runs_its_own_commands_in_a_terminal(logged_in, monkeypatch):
    monkeypatch.setattr(w, "FIXES_SEEN", {})
    plan = {"fixes": [{"id": "tool:catatonit", "kind": "tool", "missing": "catatonit is not installed", "title": "install it",
                       "commands": [["sudo", "apt-get", "install", "-y", "catatonit"]], "verdict": "manual",
                       "command": "sudo apt-get install -y catatonit",
                       "why": "it needs root", "needed": True}], "questions": "all", "mode": "medium"}
    logged_in.runner.answers[("claude",)] = (0, json.dumps(plan), "")
    with pytest.raises(w.Refused):
        w.terminal_command({"host": "local", "kind": "fix-root", "id": "tool:catatonit"})
    status, out = logged_in("POST", "/api/hosts/local/fix-plan", {"agent": "claude", "workspace": "/w", "options": []})
    assert status == 200 and out["fixes"][0]["command"].startswith("sudo apt-get"), out
    host, argv = w.terminal_command({"host": "local", "kind": "fix-root", "id": "tool:catatonit"})
    assert argv == ["sh", "-c", "sudo apt-get install -y catatonit"], argv
    with pytest.raises(w.Refused):
        w.terminal_command({"host": "local", "kind": "fix-root", "id": "image:claude"})


ROOT_FIX_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  const opened = [];
  context.__opened = opened;
  vm.runInContext('openTerminal = (params) => { globalThis.__opened.push(params); };', context);
  answer = () => ({ fixes: [{ id: "tool:catatonit", kind: "tool", missing: "catatonit is not installed", title: "install it", command: "sudo apt-get install -y catatonit", verdict: "manual", why: "it needs root", needed: true }], questions: "all", mode: "medium" });
  const box = document.createElement("div");
  context.__box = box;
  const answered = vm.runInContext('askFixPlan(__box, "ct1", { agent: "claude", name: "", workspace: "/w", options: "[]" })', context);
  await settle();
  const click = (label) => { const b = box.all().find(n => n.tagName === "button" && n.textContent === label && !n.hidden); if (!b) throw new Error("no " + label + ": " + box.textContent); b.fire("click"); };
  click("Run it in a terminal");
  click("Start");
  result.answer = await answered;
  result.opened = opened;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_a_needed_root_fix_is_shown_with_its_terminal_and_the_start_goes_on(tmp_path):
    result = run_driver(tmp_path, ROOT_FIX_DRIVER, "root-fix")
    assert result["opened"] == [{"host": "ct1", "kind": "fix-root", "id": "tool:catatonit"}], result
    assert result["answer"] == [], result
