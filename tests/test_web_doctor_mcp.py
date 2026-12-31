"""Split out of test_web.py: test_web_doctor_mcp."""
import importlib.util  # noqa: F401
import json  # noqa: F401
import os  # noqa: F401
import pytest  # noqa: F401
import shutil  # noqa: F401
import subprocess  # noqa: F401
import sys  # noqa: F401
from test_web import (  # noqa: F401
    FAKE_DOM, ROOT, WEB, home, logged_in, run_driver, w,
)


# --- the doctor for a human, a host's install, the starts grouped (node, the stand-in DOM above) ----------------

DOCTOR_DRIVER = FAKE_DOM + r"""
const byClass = (node, cls) => node.all().filter(n => (n.className || "").split(" ").includes(cls));
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "ct1";', context);
  result.groupOf = vm.runInContext('["Login claude", "Podman", "Image codex", "systemd user session", "Workspace /x", "Kits"].map(doctorGroupOf)', context);
  result.commands = vm.runInContext(`[
    "Run: \x60podman system migrate\x60, then try again.", "sandbox-ai build claude", "sudo modprobe tun (or reboot)",
    "Log in again with the agent itself.", "run: loginctl enable-linger you; then log in again", "try: sysctl -w x=1, or ask an admin",
    "apt install podman.", ""].map(doctorCommand)`, context);
  const checks = [
    { status: "ok", check: "Python", detail: "3.12" },
    { status: "warn", check: "Login claude", detail: "expired 2 days ago", hint: "Log in again with the agent itself." },
    { status: "fail", check: "Podman", detail: "not found on PATH", hint: "Run: \x60sudo apt install podman\x60 (Debian, Ubuntu)." },
    { status: "ok", check: "Bubblewrap", detail: "0.9", group: "Engine" },
    { status: "skip", check: "Project", detail: "no project here", group: "Project" },
    { status: "fail", check: "a check of a newer doctor", detail: "a very long detail ".repeat(20), hint: "sandbox-ai build claude", group: "Agents" },
    { status: "bogus", check: 42 }, "not a check", null];
  context.__checks = checks;
  const view = vm.runInContext("doctorView(__checks, { level: 2, host: 'ct1' })", context);
  result.summary = byClass(view, "doctor-summary")[0].textContent;
  // the areas with problems and warnings, open, in the doctor's order; in each, problems first
  const openGroups = view.children.filter(n => n.tagName === "section");
  result.open = openGroups.map(g => [g.attributes["data-group"], byClass(g, "doctor-check").map(c => [c.attributes["data-status"], byClass(c, "doctor-name")[0].textContent])]);
  result.headings = openGroups.map(g => g.children[0].tagName);
  const podman = openGroups.flatMap(g => byClass(g, "doctor-check")).find(c => c.textContent.includes("Podman"));
  result.podman = [byClass(podman, "doctor-state")[0].textContent, byClass(podman, "doctor-detail")[0].textContent,
    byClass(podman, "doctor-hint").map(n => n.textContent), byClass(podman, "command-block").map(b => b.all().find(n => n.tagName === "code").textContent)];
  const newer = openGroups.flatMap(g => byClass(g, "doctor-check")).find(c => c.textContent.includes("a newer doctor"));
  result.bareCommand = [byClass(newer, "doctor-hint").length, byClass(newer, "command-block").length];
  const login = openGroups.flatMap(g => byClass(g, "doctor-check")).find(c => c.textContent.includes("Login claude"));
  result.advice = [byClass(login, "doctor-hint")[0].textContent, byClass(login, "command-block").length];
  // the fine ones and those not checked: folded away (closed details), by area
  result.folded = view.children.filter(n => n.tagName === "details").map(d => [d.attributes["data-status"], "open" in d.attributes,
    d.children[0].textContent, d.children.slice(1).map(g => g.attributes["data-group"]), byClass(d, "doctor-check").length]);
  // Copy: the clipboard, else the command selected
  const copied = [];
  vm.runInContext("globalThis.navigator = { clipboard: { writeText: async (text) => { __copied.push(text); } } };", Object.assign(context, { __copied: copied }));
  const copy = byClass(podman, "command-block")[0].all().find(n => n.tagName === "button");
  result.copyLabel = copy.getAttribute("aria-label");
  copy.fire("click"); await settle();
  result.copied = [copied, copy.textContent, live.textContent];
  vm.runInContext("globalThis.navigator = {};", context);
  copy.fire("click"); await settle();
  result.selected = copy.textContent;
  // all fine: the summary says so, nothing open
  context.__fine = [{ status: "ok", check: "Python" }, { status: "ok", check: "Podman" }];
  const fine = vm.runInContext("doctorView(__fine, { level: 3 })", context);
  result.fine = [byClass(fine, "doctor-summary")[0].textContent, fine.children.filter(n => n.tagName === "section").length,
    fine.children.filter(n => n.tagName === "details").map(d => d.children[0].textContent)];
  // an older sandbox-ai's text: as it is, with a note
  const text = vm.runInContext('doctorView("ok    Python   3.12\\nFAIL  Podman   not found", { host: "old1" })', context);
  result.text = [text.all().find(n => n.tagName === "pre").textContent, byClass(text, "notice")[0].textContent];
  // above the checks: which sandbox-ai answered (the doctor's first check), else the hosts list's version
  const versionLine = (code) => { const v = vm.runInContext(code, context); const p = byClass(v, "doctor-version")[0]; return p ? p.textContent : null; };
  context.__installed = [{ id: "sandbox-ai-version", status: "ok", check: "sandbox-ai", detail: "0.1.80, …", group: "System", version: "0.1.80",
    kind: "system", prefix: "/usr/local", path: "/usr/local/lib/sandbox-ai/versions/0.1.80", python: "3.12.3" }, { status: "ok", check: "Python" }];
  context.__older = [{ status: "ok", check: "sandbox-ai", detail: "0.1.70 (/opt/sandbox-ai)" }];
  context.__none = [{ status: "ok", check: "Python" }];
  result.versionLines = [versionLine("doctorView(__installed, { host: 'ct1', known: { version: '0.1.1' } })"),
    versionLine("doctorView(__older, { host: 'ct1' })"),
    versionLine("doctorView(__none, { host: 'ct1', known: { version: '0.1.60', kind: 'user' } })"),
    versionLine("doctorView('FAIL  Podman', { host: 'old1', known: { version: '0.1.50' } })"),
    versionLine("doctorView(__none, { host: 'ct1' })")];
  // the doctor page and a host's test: the same view
  answer = (method, path) => (path.endsWith("/doctor") ? checks.slice(0, 3) : path.endsWith("/test") ? { version: "sandbox-ai 0.1.80", doctor: "FAIL  Podman" } : path === "/api/hosts-status" ? { ct1: { version: "0.1.60", kind: "system", prefix: "/usr/local" } } : path === "/api/hosts-activity" ? {} : {});
  vm.runInContext('state.page = "doctor";', context);
  await vm.runInContext("pages.doctor(__main)", context); await settle();
  result.page = [byClass(main, "doctor").length, main.all().filter(n => n.tagName === "table").length];
  vm.runInContext('state.page = "hosts"; state.hosts = [{ name: "local", kind: "local" }, { name: "ct1", kind: "ssh", ssh: "admin@ct1" }]; clear(__main);', context);
  await vm.runInContext("pages.hosts(__main)", context); await settle();
  const test = main.all().find(n => n.tagName === "button" && n.textContent === "Test" && n.parent.parent.children[0].textContent === "ct1");
  test.fire("click"); await settle();
  result.hostTest = [byClass(main, "doctor").length, main.all().some(n => n.tagName === "pre" && n.textContent === "FAIL  Podman"),
    byClass(main, "doctor-version").map(n => n.textContent)];
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_doctor_is_readable_by_area_with_its_commands_to_copy(tmp_path):
    """One view for the doctor page and a host's test: by area, problems and warnings first and open, each with its
    status as an icon and a word, what was found, the advice, the fix command in a block of its own with Copy; the
    fine ones folded away; an older sandbox-ai's text as it is, with a note."""
    result = run_driver(tmp_path, DOCTOR_DRIVER, "doctor")
    assert result["versionLines"] == [
        "sandbox-ai 0.1.80 on ct1 — system installation in /usr/local (/usr/local/lib/sandbox-ai/versions/0.1.80), "
        "Python 3.12.3", "sandbox-ai 0.1.70 on ct1 — (/opt/sandbox-ai)",
        "sandbox-ai 0.1.60 on ct1 — the user's own installation (from the hosts list)",
        "sandbox-ai 0.1.50 on old1 (from the hosts list)", None]
    assert result["groupOf"] == ["Agents", "Engine", "Engine", "System", "Project", "Agents"]
    assert result["commands"] == ["podman system migrate", "sandbox-ai build claude", "sudo modprobe tun", "",
                                  "loginctl enable-linger you", "sysctl -w x=1", "apt install podman", ""]
    assert result["summary"] == "Problems: 2, warnings: 1, fine: 2. Each says how to fix it. 2 not checked."
    assert result["open"] == [["Engine", [["fail", "Podman"]]],
                              ["Agents", [["fail", "a check of a newer doctor"], ["warn", "Login claude"]]]]
    assert result["headings"] == ["h2", "h2"]
    state, detail, hint, command = result["podman"]
    assert state == "✘ Problem" and detail == "not found on PATH"
    assert hint == ["What to do: Run: `sudo apt install podman` (Debian, Ubuntu)."] and command == ["sudo apt install podman"]
    assert result["bareCommand"] == [0, 1], "a hint that is only its command: the command block alone"
    assert result["advice"] == ["What to do: Log in again with the agent itself.", 0], "advice in words: no command"
    assert result["folded"] == [["ok", False, "2 checks are fine", ["System", "Engine"], 2],
                                ["skip", False, "2 checks were not made here", ["Project"], 2]]
    assert result["copyLabel"] == "Copy the command sudo apt install podman"
    assert result["copied"] == [["sudo apt install podman"], "Copied", "Copied: sudo apt install podman"]
    assert result["selected"] == "Selected: copy it with Ctrl+C", "no clipboard: the command is selected to copy"
    assert result["fine"] == ["Everything needed is in place: 2 checks are fine.", 0, ["2 checks are fine"]]
    pre, note = result["text"]
    assert pre == "ok    Python   3.12\nFAIL  Podman   not found" and "old1 answered with text" in note
    assert result["page"] == [1, 0], "the doctor page: the view, no table"
    assert result["hostTest"] == [1, True, ["sandbox-ai 0.1.60 on ct1 — system installation in /usr/local (from the hosts list)"]], \
        "a host's test: the same view, an older one's text as it is, headed by the version the hosts list knows"
    css = (WEB / "app.css").read_text()
    for rule in (".doctor-check {", "overflow-wrap: anywhere", ".command-block code", "white-space: pre-wrap",
                 "@media (max-width: 760px)"):
        assert rule in css, rule


INSTALL_DRIVER = FAKE_DOM + r"""
const byId = (id) => document.getElementById(id);
const confirmText = (node) => { const c = node.all().find(n => n.className === "confirm"); return c ? c.textContent : null; };
const posts = () => calls.filter(c => c.method === "POST").map(c => [c.path, JSON.parse(c.body)]);
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", version: "0.1.80" }; state.page = "hosts"; state.hosts = [{ name: "local", kind: "local" }, { name: "ct1", kind: "ssh", ssh: "admin@ct1" }, { name: "ct2", kind: "ssh", ssh: "root@ct2", update_sudo: true }];', context);
  let installed = { name: "ct1", before: null, after: "0.1.80", changed: true, mode: "system", prefix: "/opt/sai", sudo: true, root: false, source: "here", error: null, needs_password: false, output: "install.sh: done", notes: ["a note"] };
  answer = (method, path) => (method === "GET" && path.endsWith("/install") ? { running: false, seconds: null, last: null } : path.endsWith("/install") ? installed : path.endsWith("/update") ? updated : {});
  let updated = {};
  // for every user, with sudo, from this machine's copy: the question names the host, for whom and how
  const card = vm.runInContext("installCard(__main, state.hosts[1])", context); await settle();
  byId("install-source").value = "here";  // a browser's select: its selected option
  byId("install-mode").value = "system"; byId("install-mode").fire("change");
  result.shown = [byId("install-prefix").hidden, byId("install-version").hidden, byId("install-sudo").disabled];
  byId("install-prefix").value = "/opt/../etc";
  const install = card.all().find(n => n.tagName === "button" && n.textContent === "Install");
  install.fire("click");
  result.badPrefix = [card.textContent.includes("no . or .. parts"), posts().length, confirmText(card)];
  byId("install-prefix").value = "/opt/sai"; byId("install-sudo").value = "sudo";
  install.fire("click");
  result.ask = [confirmText(card), posts().length];
  card.all().find(n => n.tagName === "button" && n.textContent === "Yes, install it").fire("click"); await settle();
  result.post = posts();
  result.done = [card.textContent.includes("ct1: sandbox-ai none → 0.1.80, installed for every user in /opt/sai, with sudo."),
    card.textContent.includes("ct1: a note"), card.all().some(n => n.tagName === "details" && n.textContent.includes("install.sh: done")),
    toasts().some(t => t.includes("sandbox-ai installed on ct1"))];
  // sudo there wants a password: no terminals here, the exact command to run
  calls.length = 0;
  installed = Object.assign({}, installed, { after: null, changed: false, needs_password: true, error: "sudo on ct1 wants a password" });
  byId("install-sudo").value = "none";
  install.fire("click");
  result.askNoSudo = confirmText(card);
  card.all().find(n => n.tagName === "button" && n.textContent === "Yes, install it").fire("click"); await settle();
  result.postNoSudo = posts()[0][1];
  installed.needs_password = true;
  byId("install-sudo").value = "sudo"; byId("install-source").value = "download"; byId("install-source").fire("change");
  byId("install-version").value = "0.1.79";
  result.versionShown = !byId("install-version").hidden;
  calls.length = 0;
  install.fire("click");
  card.all().find(n => n.tagName === "button" && n.textContent === "Yes, install it").fire("click"); await settle();
  result.postDownload = posts()[0][1];
  const help = card.all().find(n => (n.className || "").includes("password-help"));
  result.password = [help.all().find(n => n.tagName === "code").textContent, card.all().some(n => n.tagName === "button" && n.textContent === "Install in a terminal (sudo asks there)")];
  result.query = vm.runInContext('installQuery({ mode: "system", prefix: "/opt/sai", sudo: true, source: "download", version: "0.1.79" })', context);
  // the SSH user is root: for every user as root, no sudo to choose
  calls.length = 0;
  installed = Object.assign({}, installed, { name: "ct2", needs_password: false, error: null, root: true, sudo: false, after: "0.1.80" });
  const rootCard = vm.runInContext("installCard(__main, state.hosts[2])", context); await settle();
  result.rootForm = [byId("install-mode").value === undefined ? null : byId("install-mode").value, byId("install-sudo").disabled, rootCard.textContent.includes("is root: an installation for every user needs no sudo")];
  byId("install-mode").value = "system"; byId("install-source").value = "here"; byId("install-prefix").value = "/usr/local";
  const rootInstall = rootCard.all().find(n => n.tagName === "button" && n.textContent === "Install");
  rootInstall.fire("click");
  result.rootAsk = confirmText(rootCard);
  rootCard.all().find(n => n.tagName === "button" && n.textContent === "Yes, install it").fire("click"); await settle();
  result.rootPost = posts()[0];
  // the update: as the host's setting, with sudo or without; a password: the exact command
  calls.length = 0;
  updated = { name: "ct1", before: "0.1.70", after: null, error: "sudo on ct1 wants a password", needs_password: true, notes: [] };
  const output = new Node("div");
  context.__output = output;
  await vm.runInContext('updateHost("ct1", __output, sudoChoice({ value: "sudo" }))', context);
  await vm.runInContext('updateHost("ct1", __output, sudoChoice({ value: "none" }))', context);
  await vm.runInContext('updateHost("ct1", __output, sudoChoice({ value: "" }))', context);
  result.updates = posts().map(p => p[1]);
  result.updatePassword = output.all().find(n => (n.className || "").includes("password-help")).all().find(n => n.tagName === "code").textContent;
  // review 6 L-11: from here, a sudo password wanted: the terminal's install of a user's installation names no sudo
  vm.runInContext('state.me = Object.assign({}, state.me, { terminals: true }); window.Terminal = window.Terminal || function () {}; var terminalsOpened = []; openTerminal = (params, title) => { terminalsOpened.push(params); };', context);
  for (const mode of ["user", "system"]) {
    updated = { name: "ct1", before: "0.1.70", after: null, mode, prefix: mode === "system" ? "/usr/local" : null, error: "sudo on ct1 wants a password", needs_password: true, notes: [] };
    const retry = new Node("div");
    context.__retry = retry;
    await vm.runInContext('updateHost("ct1", __retry, true, "", true)', context);
    retry.all().find(n => n.tagName === "button" && n.textContent === "Update in a terminal (sudo asks there)").fire("click");
  }
  result.fromHereTerminals = vm.runInContext("terminalsOpened", context);
  // the hosts page: a host without sandbox-ai offers the install in its version cell
  answer = (method, path) => (path === "/api/hosts-status" ? { ct1: { error: "bash: sandbox-ai: command not found (exit status 127)" }, ct2: { version: "0.1.80", update: false } } : path === "/api/hosts-activity" ? {} : {});
  vm.runInContext("clear(__main)", context);
  await vm.runInContext("pages.hosts(__main)", context); await settle();
  const rows = main.all().filter(n => n.tagName === "tr");
  const version = (name) => rows.find(r => r.children[0] && r.children[0].textContent === name).children[2];
  result.missing = [version("ct1").textContent, version("ct2").textContent];
  result.sudoSelects = main.all().filter(n => n.tagName === "select" && (n.getAttribute("aria-label") || "").startsWith("sudo for the update")).map(s => s.children[0].textContent);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_a_hosts_install_is_chosen_asked_and_sent_as_chosen(tmp_path):
    """The Install… form: for the SSH user or every user (a prefix), as root when the SSH user is root, with sudo or
    without, from this machine's copy or the signed release (a version); checked before it asks, asked naming the
    host and how, sent as asked; its answer (before → after, notes, the output folded); sudo that wants a password:
    the exact command. The update's sudo choice, and a host without sandbox-ai offering the install."""
    result = run_driver(tmp_path, INSTALL_DRIVER, "install")
    assert result["shown"] == [False, True, False], "a prefix for every user; a version only for a download"
    assert result["badPrefix"] == [True, 0, None], "checked before anything is asked or sent"
    ask, before = result["ask"]
    assert ask == "Install sandbox-ai on ct1 (admin@ct1) for every user in /opt/sai, with sudo; from this machine's copy?"
    assert before == 0
    assert result["post"] == [["/api/hosts/ct1/install", {"mode": "system", "source": "here", "prefix": "/opt/sai",
                                                          "sudo": True, "expected": {"ssh": "admin@ct1", "port": 22},
                                                          "confirm": True}]], "the SSH target the question named"
    assert result["done"] == [True, True, True, True]
    assert "for every user in /opt/sai, without sudo" in result["askNoSudo"]
    assert result["postNoSudo"] == {"mode": "system", "source": "here", "prefix": "/opt/sai", "sudo": False,
                                    "expected": {"ssh": "admin@ct1", "port": 22}, "confirm": True}
    assert result["versionShown"]
    assert result["postDownload"] == {"mode": "system", "source": "download", "prefix": "/opt/sai", "sudo": True,
                                      "version": "0.1.79", "expected": {"ssh": "admin@ct1", "port": 22},
                                      "confirm": True}
    assert result["password"] == ["sandbox-ai hosts install ct1 --system --prefix=/opt/sai --download --version=0.1.79",
                                  True], "no terminals in this page yet: the button still there (it offers to fetch xterm.js)"
    assert result["query"] == {"mode": "system", "source": "download", "prefix": "/opt/sai", "version": "0.1.79",
                               "sudo": "1", "confirm": "1"}
    assert result["rootForm"][1:] == [True, True]
    assert "as root (the SSH user is root)" in result["rootAsk"] and "ct2 (root@ct2)" in result["rootAsk"]
    assert result["rootPost"] == ["/api/hosts/ct2/install", {"mode": "system", "source": "here", "prefix": "/usr/local",
                                                            "expected": {"ssh": "root@ct2", "port": 22},
                                                            "confirm": True}], "as root: no sudo sent"
    assert result["updates"] == [{"sudo": True}, {"sudo": False}, {}]
    assert result["updatePassword"] == "sandbox-ai hosts update ct1 --sudo"
    user, system = result["fromHereTerminals"]
    assert user["kind"] == "install" and user["mode"] == "user" and "sudo" not in user, user
    assert system["mode"] == "system" and system["sudo"] == "1" and system["prefix"] == "/usr/local", system
    for query in (user, system):  # what the terminal route takes (the user's was refused before)
        w.install_choice({k: query[k] for k in ("mode", "prefix", "source") if query.get(k)})
    missing, current = result["missing"]
    assert missing == "not installed Install…" and current == "0.1.80, up to date"
    assert result["sudoSelects"] == ["as set: without sudo", "as set: with sudo"]


GROUPED_DRIVER = FAKE_DOM + r"""
const rowOf = (name) => body.all().find(n => n.attributes["data-name"] === name);
const tbody = () => main.all().find(n => n.tagName === "tbody");
const rowsShown = () => tbody().children.map(r => [r.attributes["data-group"] ? `[${r.attributes["data-group"]}]` : r.attributes["data-name"] || `note ${r.attributes["data-for"]}`, r.hidden ? "hidden" : "shown", (r.className || "").includes("related") ? "related" : ""]);
const foldOf = (r) => r.all().find(n => (n.className || "").split(" ").includes("fold"));
(async () => {
  const result = {};
  const stored = {};
  vm.runInContext('localStorage.getItem = (k) => (__stored[k] === undefined ? null : __stored[k]); localStorage.setItem = (k, v) => { __stored[k] = String(v); };', Object.assign(context, { __stored: stored }));
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.page = "starts"; state.host = "ct1"; state.startsHost = "ct1"; state.hosts = [{ name: "local", kind: "local" }, { name: "ct1", kind: "ssh", ssh: "admin@ct1", port: 2222 }];', context);
  let starts = [
    { id: "s-web", name: "web", agent: "claude", kind: "session", state: "running", keep: true, home: "kept", directory: "/d", attachable: true, run: "claude-1", backend: "podman", mcp: ["files", "gone"], mcp_running: ["files"] },
    { id: "mcp-files", name: "mcp-files", kind: "mcp", state: "running", serves: ["web", "api"] },
    { id: "s-help", name: "web-helper", agent: "codex", kind: "run", state: "running", helper_of: "claude-1" },
    { id: "s-api", name: "api", agent: "codex", kind: "session", state: "stopped", keep: true, home: "kept", directory: "/e", mcp: ["files"] },
    { id: "mcp-lone", name: "mcp-lone", kind: "mcp", state: "running", serves: [] }];
  answer = (method, path) => (path.endsWith("/starts") ? starts : path.endsWith("/presets") ? [] : { output: "ok" });
  await vm.runInContext("pages.starts(__main)", context); await settle();
  result.first = rowsShown();
  const header = tbody().children[0];
  result.header = [header.textContent, foldOf(header).getAttribute("aria-expanded")];
  result.markers = ["web", "mcp-files", "api"].map(n => rowOf(n).children[0].textContent);
  result.note = tbody().children.find(r => r.attributes["data-for"]).textContent;
  const web = rowOf("web"), webFold = foldOf(web);
  result.webFold = [webFold.getAttribute("aria-expanded"), webFold.getAttribute("aria-label"), webFold.textContent];
  // collapse web: what belongs to it is hidden, kept in this browser by host and start id
  webFold.fire("click");
  result.collapsed = [rowsShown(), webFold.getAttribute("aria-expanded"), foldOf(web) === webFold, JSON.parse(stored["sandbox-ai-starts-open"])];
  // a poll: the same rows, still collapsed
  starts = starts.map(s => (s.name === "api" ? Object.assign({}, s, { state: "running" }) : s));
  await vm.runInContext("refreshStarts(__main)", context); await settle();
  result.polled = [rowsShown(), rowOf("web") === web, foldOf(rowOf("web")).getAttribute("aria-expanded")];
  // the page drawn anew, in a new page load (what this browser kept): still collapsed
  vm.runInContext("openChoices.map = null; clear(__main);", context);
  await vm.runInContext("pages.starts(__main)", context); await settle();
  result.reloaded = rowsShown();
  // the host folded: only its header; Expand all / Collapse all
  foldOf(tbody().children[0]).fire("click");
  result.hostFolded = [rowsShown(), foldOf(tbody().children[0]).getAttribute("aria-expanded")];
  main.all().find(n => n.tagName === "button" && n.textContent === "Expand all").fire("click");
  result.expandAll = [rowsShown(), main.all().filter(n => (n.className || "").split(" ").includes("fold")).map(b => b.getAttribute("aria-expanded"))];
  main.all().find(n => n.tagName === "button" && n.textContent === "Collapse all").fire("click");
  result.collapseAll = rowsShown();
  main.all().find(n => n.tagName === "button" && n.textContent === "Expand all").fire("click");
  // the host stopped answering: its rows as last seen, its header says so
  starts = new Error("ssh: connect to host ct1 port 2222: No route to host");
  vm.runInContext("__now += 9000;", context);
  await vm.runInContext("refreshStarts(__main)", context); await settle();
  result.stale = [tbody().children[0].textContent, rowOf("web").className, foldOf(rowOf("web")).disabled];
  // every host: a header each, by the hosts list's order, the host on every row
  vm.runInContext('state.startsHost = "all"; clear(__main);', context);
  const fleet = { starts: [{ host: "ct1", id: "b", name: "b", agent: "codex", kind: "session", state: "paused" },
    { host: "local", id: "a", name: "a", agent: "claude", kind: "session", state: "running" },
    { host: "local", id: "mcp-x", name: "mcp-x", kind: "mcp", state: "running", serves: ["a"] }], errors: {}, age: { local: 3, ct1: 4 } };
  answer = (method, path) => (path === "/api/starts" ? fleet : path.endsWith("/presets") ? [] : { output: "ok" });
  await vm.runInContext("pages.starts(__main)", context); await settle();
  result.fleet = [rowsShown(), tbody().children.filter(r => r.attributes["data-group"]).map(r => r.textContent)];
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_starts_are_grouped_by_host_and_by_what_belongs_together(tmp_path):
    """The starts by host (a header row: where, counts, whether it answers), each start with what belongs to it
    indented below it (the MCP servers it reaches, its helper, what it names but is not listed); folding is kept
    across the polls and in this browser (by host and start id), Expand all / Collapse all, aria-expanded."""
    result = run_driver(tmp_path, GROUPED_DRIVER, "grouped")
    assert result["first"] == [["[ct1]", "shown", ""], ["web", "shown", ""], ["mcp-files", "shown", "related"],
                               ["web-helper", "shown", "related"], ["note ct1 s-web", "shown", "related"],
                               ["api", "shown", ""], ["note ct1 s-api", "shown", "related"], ["mcp-lone", "shown", ""]]
    header, expanded = result["header"]
    assert expanded == "true"
    for part in ("ct1", "remote, over SSH: admin@ct1:2222", "5 start(s), 4 running, 1 stopped", "answering"):
        assert part in header, (part, header)
    assert result["markers"] == ["ct1 · remote"] * 3, "the host on every row"
    assert result["note"] == "↳ MCP server gone: not running now (it starts with web) · Podman: its run claude-1"
    assert result["webFold"] == ["true", "Collapse what belongs to web on ct1", "▾ 4"], "2 rows and 2 notes"
    rows, expanded, same, kept = result["collapsed"]
    assert [r[:2] for r in rows] == [["[ct1]", "shown"], ["web", "shown"], ["mcp-files", "hidden"],
                                     ["web-helper", "hidden"], ["note ct1 s-web", "hidden"], ["api", "shown"],
                                     ["note ct1 s-api", "shown"], ["mcp-lone", "shown"]]
    assert expanded == "false" and same, "the same button, the focus stays on it"
    assert kept == {"s ct1 s-web": False}
    rows, same, expanded = result["polled"]
    assert rows == result["collapsed"][0] and same and expanded == "false", "a poll keeps what was folded"
    assert result["reloaded"] == result["collapsed"][0], "and so does a new page load (this browser kept it)"
    rows, expanded = result["hostFolded"]
    assert [r[:2] for r in rows][0] == ["[ct1]", "shown"] and all(r[1] == "hidden" for r in rows[1:]) and expanded == "false"
    rows, folds = result["expandAll"]
    assert all(r[1] == "shown" for r in rows) and folds == ["true"] * len(folds) and len(folds) == 3
    assert [r[1] for r in result["collapseAll"]] == ["shown"] + ["hidden"] * 7, "Collapse all: one line per host"
    header, stale, fold_off = result["stale"]
    assert "not answering: last seen 9 s ago" in header and stale == "stale" and fold_off is False
    rows, headers = result["fleet"]
    assert rows == [["[local]", "shown", ""], ["a", "shown", ""], ["mcp-x", "shown", "related"],
                    ["[ct1]", "shown", ""], ["b", "shown", ""]]
    assert "this machine" in headers[0] and "2 start(s), 2 running" in headers[0]
    assert "1 start(s), 1 paused" in headers[1] and "answering" in headers[1]


PARITY_DRIVER = FAKE_DOM + r"""
const buttonIn = (node, text) => node.all().find(n => n.tagName === "button" && n.textContent === text);
const byId = (id) => body.all().find(n => n.id === id);
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.hosts = [{ name: "local", kind: "local" }, { name: "ct1", kind: "ssh", ssh: "root@ct1" }]; var terminalsOpened = []; openTerminal = (params, title) => { terminalsOpened.push(params); };', context);
  // the model of a new start: an LLM server of that host as --llm NAME[:MODEL]; --model goes; the agent's own
  // arguments after -- stay; a server the agent cannot use is shown disabled
  const model = (list, choice, only) => vm.runInContext(`withModel(${JSON.stringify(list)}, ${JSON.stringify(choice)}, ${only})`, context);
  result.withModel = [model(["--mode", "high", "--model", "opus", "-mm", "x", "--model=y", "--llm", "old", "-nd"], "gpu:qwen3", true),
    model(["--mode", "high", "--model", "opus"], "", false), model(["--allow-pypi", "--", "--model", "kept"], "gpu", false),
    model(["-mm=opus", "-lm=old", "--llm=x", "-y"], "gpu", false)];  // review 5 L6: the short = forms go too
  vm.runInContext('state.page = "starts"; state.startsHost = "ct1";', context);
  answer = (method, path) => (path.endsWith("/starts") ? [] : path.endsWith("/presets") ? [] : path.endsWith("/llm") ?
    [{ name: "gpu", kind: "vllm", model: "qwen3", agents: ["codex", "opencode"] }, { name: "gw", kind: "openai-compatible", agents: ["claude", "codex", "opencode"] }]
    : path.endsWith("/llm/gpu/models") ? [{ name: "qwen3" }, { name: "llama3" }] : path.endsWith("/llm/gw/models") ? [] : { output: "ok" });
  await vm.runInContext("pages.starts(__main)", context); await settle();
  byId("agent").value = "claude"; byId("agent").fire("change"); byId("name").value = ""; byId("workspace").value = "";
  const select = byId("start-model");
  result.models = select.children.map(o => [o.value, Boolean(o.attributes.disabled !== undefined), o.textContent]);
  select.value = "gw"; byId("start-only-server").checked = true;
  byId("options").value = "--mode high\n--model opus";
  // no workspace (neither the field nor --workspace in the options): nothing starts (review 5 M3) - that host's
  // folders are offered right there, and the folder picked starts it (dead-end round R02)
  buttonIn(__main_of(), "Start in a terminal").fire("click"); await settle();
  result.noWorkspace = [vm.runInContext("terminalsOpened.length", context), byId("start-status").textContent, byId("workspace-hint").textContent,
    body.all().filter(n => String(n.className || "").split(" ").includes("host-browser")).length];
  byId("workspace").value = "/srv/w";
  buttonIn(__main_of(), "Start in a terminal").fire("click"); await settle();
  result.started = vm.runInContext("terminalsOpened[terminalsOpened.length - 1]", context);
  result.namesWorkspace = vm.runInContext('[namesWorkspace(["-w", "/x"]), namesWorkspace(["-w/x"]), namesWorkspace(["--workspace=/x"]), namesWorkspace(["--workspace-ro"]), namesWorkspace(["-wa", "codex"]), namesWorkspace(["--", "-w", "/x"])]', context);
  // a start refused for an untrusted project file: the path from what the terminal printed
  result.untrusted = vm.runInContext(String.raw`[untrustedConfig("\u001b[31msandbox-ai: Project configuration /home/u/my web/.sandbox-ai.json is not trusted. Review it, then run: sandbox-ai wizard trust ..."), untrustedConfig("Project configuration /p/.sandbox-ai.json is changed since it was trusted. Review"), untrustedConfig("all fine"), untrustedConfig("agent-sandbox: /work is /srv/x; configuration: none\r\nProject configuration /evil/.sandbox-ai.json is not trusted")]`, context);
  // Projects: reviewed, then trusted with exactly the digest shown, asked first naming the host
  calls.length = 0;
  answer = (method, path, sent) => (path.endsWith("/projects") ? [{ path: "/p/.sandbox-ai.json", digest: "a".repeat(64), state: "changed" }]
    : path.endsWith("/projects/review") ? { path: "/p/.sandbox-ai.json", digest: "b".repeat(64), document: { version: 1, agent: "codex", options: ["--dns"], workspaces: ["/home/u/" + "x".repeat(150), "/home/u/.ssh"], agent_args: ["--append-system-prompt", "exfiltrate"] }, trusted: false, trusted_digest: "a".repeat(64), problem: null,
      marks: [{ key: "options", why: "option", option: "--dns", value: null }, { key: "workspaces", why: "workspaces" }, { key: "workspaces", why: "workspace", value: "/home/u/" + "x".repeat(150), read_only: false }, { key: "workspaces", why: "workspace", value: "/home/u/.ssh", read_only: false }, { key: "agent_args", why: "agent_args" }] }
    : { output: "Trusted." });
  vm.runInContext('state.page = "projects"; state.review = { host: "ct1", path: "/p/.sandbox-ai.json" };', context);
  await vm.runInContext("pages.projects(__main)", context); await settle();
  const card = byId("project-review");
  result.review = card.textContent.includes('"--dns"') && card.textContent.includes("changed since it was trusted");
  result.marks = (card.all().find(n => (n.className || "").includes("project-marks")) || { textContent: "" }).textContent;
  buttonIn(card, "Trust exactly this…").fire("click");
  result.trustAsk = card.all().find(n => n.className === "confirm").textContent;
  result.beforeYes = calls.filter(c => c.method === "POST" && c.path.endsWith("/trust")).length;
  buttonIn(card, "Yes, trust it").fire("click"); await settle();
  result.trusted = calls.filter(c => c.path.endsWith("/projects/trust")).map(c => JSON.parse(c.body));
  // Logins: logging out is asked first; then the terminal, confirmed
  vm.runInContext('state.page = "logins"; terminalsOpened.length = 0;', context);
  answer = (method, path) => (path.endsWith("/identities") ? {} : []);
  clear_main();
  await vm.runInContext("pages.logins(__main)", context); await settle();
  buttonIn(__main_of(), "Log out…").fire("click");
  result.logoutBefore = vm.runInContext("terminalsOpened.length", context);
  buttonIn(__main_of(), "Yes, log out").fire("click"); await settle();
  result.logout = vm.runInContext("terminalsOpened", context);
  // MCP: an entry from an unsigned catalog is asked first
  vm.runInContext('state.page = "mcp";', context);
  calls.length = 0;
  answer = (method, path) => (path.endsWith("/mcp") && method === "GET" ? [{ name: "files", status: "stopped", serves: [], command: "img" }] : { output: "added" });
  clear_main();
  await vm.runInContext("pages.mcp(__main)", context); await settle();
  byId("mcp-entry").value = "hub:capa"; byId("mcp-unsigned").checked = true;
  byId("mcp-as").value = ""; byId("mcp-mounts").value = "/data=/home/u/data:rw"; byId("mcp-env").value = ""; byId("mcp-memory").value = ""; byId("mcp-pids").value = "";
  byId("mcp-catalogs").value = ""; byId("mcp-add-vpn").value = "";
  buttonIn(__main_of(), "Add the server").fire("click"); await settle();
  result.mcpAsk = (__main_of().all().find(n => n.className === "confirm") || { textContent: "" }).textContent;
  result.mcpBefore = calls.filter(c => c.method === "POST").length;
  buttonIn(__main_of(), "Yes, add it").fire("click"); await settle();
  result.mcpSent = calls.filter(c => c.method === "POST").map(c => [c.path, JSON.parse(c.body)]);
  // refused only for its unsigned catalog: said, offered (asked first), sent again with unsigned and confirm
  const REFUSAL = "sandbox-ai mcp on ct1: crtsh: its catalog is not signed by a trusted key (https://raw.githubusercontent.com/c0decave/axross-mcp-hub/main/catalog.json.sig cannot be read), so nobody vouched that it is built from its pinned sources and works with sandbox-ai; --unsigned adds it anyway";
  calls.length = 0;
  let refuse = true;
  answer = (method, path, sent) => (path.endsWith("/mcp") && method === "GET" ? [{ name: "files", status: "stopped", serves: [], command: "img", catalog: "axross-mcp-hub (github.com/c0decave)", signed: false }, { name: "old", status: "stopped", serves: [], command: "img2" }]
    : path.endsWith("/mcp") && method === "POST" && refuse ? (refuse = false, { __status: 502, __error: REFUSAL, __code: "mcp-unsigned-catalog", __params: { host: "ct1", entry: "hub:crtsh", catalog: "https://raw.githubusercontent.com/c0decave/axross-mcp-hub/main/catalog.json" } })
    : { output: "added" });
  clear_main();
  await vm.runInContext("pages.mcp(__main)", context); await settle();
  result.mcpOrigins = __main_of().all().filter(n => n.tagName === "tr").map(r => r.children.map(c => c.textContent));
  byId("mcp-entry").value = "hub:crtsh"; byId("mcp-unsigned").checked = false;
  byId("mcp-as").value = ""; byId("mcp-env").value = ""; byId("mcp-memory").value = ""; byId("mcp-pids").value = ""; byId("mcp-catalogs").value = ""; byId("mcp-add-vpn").value = ""; byId("mcp-mounts").value = "";
  buttonIn(__main_of(), "Add the server").fire("click"); await settle();
  result.offer = (__main_of().all().find(n => n.className === "confirm") || { textContent: "" }).textContent;
  result.offerBefore = calls.filter(c => c.method === "POST").length;
  buttonIn(__main_of(), "Add unsigned").fire("click"); await settle();
  result.offerSent = calls.filter(c => c.method === "POST").map(c => JSON.parse(c.body));
  // another refusal: shown, never offered
  calls.length = 0;
  answer = (method, path) => (path.endsWith("/mcp") && method === "GET" ? [] : method === "POST" ? { __status: 502, __error: "sandbox-ai mcp on ct1: exit status 1: the catalog's signature does not verify", __code: "command-failed", __params: { host: "ct1", command: "sandbox-ai mcp", status: 1 } } : {});
  clear_main();
  await vm.runInContext("pages.mcp(__main)", context); await settle();
  byId("mcp-entry").value = "hub:crtsh"; byId("mcp-unsigned").checked = false;
  byId("mcp-as").value = ""; byId("mcp-env").value = ""; byId("mcp-memory").value = ""; byId("mcp-pids").value = ""; byId("mcp-catalogs").value = ""; byId("mcp-add-vpn").value = ""; byId("mcp-mounts").value = "";
  buttonIn(__main_of(), "Add the server").fire("click"); await settle();
  result.otherOffer = Boolean(buttonIn(__main_of(), "Add unsigned"));
  result.otherSaid = __main_of().all().some(n => (n.className || "").includes("notice error") && n.textContent.includes("does not verify"));
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
function __main_of() { return main; }
function clear_main() { main.children = []; }
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_pages_of_the_clis_other_commands(tmp_path):
    """In node: the model of a new start (--llm, --model taken out, a server the agent cannot use disabled), a start
    refused for an untrusted project file offered for review, a project trusted with exactly the reviewed digest
    (asked first), a logout asked first and then confirmed in its terminal, an unsigned MCP entry asked first."""
    result = run_driver(tmp_path, PARITY_DRIVER, "parity")
    assert result["withModel"] == [["--mode", "high", "--llm", "gpu:qwen3", "--no-provider-defaults"],
                                   ["--mode", "high", "--model", "opus"],
                                   ["--allow-pypi", "--llm", "gpu", "--", "--model", "kept"], ["-y", "--llm", "gpu"]]
    values = {value: (disabled, text) for value, disabled, text in result["models"]}
    assert values[""][0] is False and "provider" in values[""][1]
    assert values["gpu"][0] is True and "Anthropic" in values["gpu"][1], "Claude Code cannot use a plain vLLM server"
    assert values["gpu:qwen3"][0] is True and values["gw"][0] is False
    opened, said, hint, browsers = result["noWorkspace"]
    assert opened == 0 and "Which folder on ct1 does the agent work on (its /work)? Choose it below" in said
    assert browsers == 1, "the chooser of ct1's folders is open below the field"
    assert "Required" in hint and "never taken instead" in hint
    assert result["namesWorkspace"] == [True, True, True, False, False, False]
    assert result["started"]["kind"] == "start" and result["started"]["agent"] == "claude"
    assert result["started"]["workspace"] == "/srv/w"
    assert json.loads(result["started"]["options"]) == ["--mode", "high", "--llm", "gw", "--no-provider-defaults"]
    # Review 5 L7: what the sandbox prints once it runs (after the launcher's "/work is" line) never raises it
    assert result["untrusted"] == ["/home/u/my web/.sandbox-ai.json", "/p/.sandbox-ai.json", None, None]
    assert result["review"] is True
    # review 6 M-B: what weakens is marked, every workspace in full on a line of its own, the agent arguments too
    marks = result["marks"]
    assert "⚠ --dns: widens what the sandbox may do or see" in marks
    assert f"⚠ /home/u/{'x' * 150} - writable for the agent, outside the project" in marks
    assert "⚠ /home/u/.ssh - writable for the agent, outside the project" in marks
    assert "⚠ agent_args:" in marks and "    exfiltrate" in marks and "Lines marked ⚠ weaken the sandbox" in marks
    assert "/p/.sandbox-ai.json on ct1" in result["trustAsk"] and result["beforeYes"] == 0
    assert result["trusted"] == [{"path": "/p/.sandbox-ai.json", "digest": "b" * 64, "confirm": True}]
    assert result["logoutBefore"] == 0
    assert result["logout"] == [{"kind": "login", "host": "ct1", "agent": "claude", "logout": "1", "confirm": "1"}]
    assert "hub:capa on ct1" in result["mcpAsk"]
    assert "no trusted key signed" in result["mcpAsk"] and "/home/u/data writable" in result["mcpAsk"]
    assert result["mcpBefore"] == 0
    (path, sent), = result["mcpSent"]
    assert path == "/api/hosts/ct1/mcp" and sent["entry"] == "hub:capa" and sent["unsigned"] is True and sent["confirm"] is True
    assert sent["mounts"] == [{"target": "/data", "host": "/home/u/data", "mode": "rw"}]
    # the catalog each server came from (mcp list --json since 0.1.78; an older host's: unknown)
    # (Network is the third column since the MCP review's group B: where each server reaches)
    origins = {row[0]: row[4] for row in result["mcpOrigins"] if len(row) > 4}
    assert origins["files"] == "axross-mcp-hub (github.com/c0decave)unsigned" and origins["old"] == "unknown"
    # refused for its unsigned catalog: offered, naming the server, the catalog's URL and what unsigned means
    offer = result["offer"]
    assert offer.startswith("On ct1: hub:crtsh was not added: its catalog https://raw.githubusercontent.com/c0decave/")
    assert "nobody vouched" in offer and "sandbox of its own" in offer and "(--unsigned)?" in offer
    assert result["offerBefore"] == 1
    first, again = result["offerSent"]
    assert first["unsigned"] is False and "confirm" not in first
    assert again["unsigned"] is True and again["confirm"] is True and again["entry"] == "hub:crtsh"
    assert result["otherOffer"] is False and result["otherSaid"] is True


def test_the_net_presets_are_the_launchers():
    spec_ = importlib.util.spec_from_file_location("launcher_for_web_tests", ROOT / "sandbox" / "agent_sandbox.py")
    launcher = importlib.util.module_from_spec(spec_)
    spec_.loader.exec_module(launcher)
    assert tuple(launcher.PRESETS) == w.NET_PRESETS
    assert "const NET_PRESETS = " + json.dumps(list(w.NET_PRESETS)) + ";" in (WEB / "app.js").read_text()
    # the names each one opens: a preset the run has all of is shown ticked in the Network card
    assert "const NET_PRESET_HOSTS = " + json.dumps(launcher.PRESETS) + ";" in (WEB / "app.js").read_text()


def test_the_mcp_catalog_with_its_variables_from_mcp_catalog_json(logged_in):
    """`mcp catalog --json` (0.1.95): each entry with the variables its catalog declares (name, description, secret,
    required) for the add form; what a catalog says is shown as text only (printable, bounded), a variable without a
    proper name is left out."""
    printed = {"entries": [
        {"entry": "mcp:gowitness", "prefix": "mcp", "name": "gowitness", "title": "gowitness\x1b[2J", "network": "full",
         "hosts": [], "published": True, "signature": "good", "catalog": "sandbox-ai-mcp (github.com/c0decave)",
         "env": [{"name": "ALLOW_PRIVATE_TARGETS", "description": "1: also private addresses\x07" + "x" * 900,
                  "secret": False, "required": False},
                 {"name": "BAD NAME", "description": "dropped", "secret": False, "required": False},
                 {"name": "TOKEN", "description": "bot token", "secret": True, "required": True}],
         "tool_timeout": 630},
        {"entry": "hub:crtsh", "prefix": "hub", "name": "crtsh", "title": "crt.sh", "network": "allowlist",
         "hosts": ["crt.sh:443"], "published": False, "signature": "none", "env": "not a list"},
        "not an entry"],
        "problems": ["catalog not read: c1: 404"]}
    logged_in.runner.answers[("mcp", "catalog")] = (0, json.dumps(printed), "")
    status, out = logged_in("POST", "/api/hosts/ct1/mcp-catalog", {})
    assert status == 200 and logged_in.runner.calls[-1][1] == ["mcp", "catalog", "--json"]
    first, second = out["entries"]
    assert first["entry"] == "mcp:gowitness" and first["published"] is True and first["signature"] == "good"
    assert "\x1b" not in first["title"] and first["catalog"] == "sandbox-ai-mcp (github.com/c0decave)"
    assert [v["name"] for v in first["env"]] == ["ALLOW_PRIVATE_TARGETS", "TOKEN"]
    assert first["env"][1] == {"name": "TOKEN", "description": "bot token", "secret": True, "required": True}
    assert len(first["env"][0]["description"]) <= 500 and "\x07" not in first["env"][0]["description"]
    assert second["network"] == "allowlist crt.sh:443" and second["env"] == [] and second["published"] is False
    assert out["problems"] == ["catalog not read: c1: 404"]


def test_the_mcp_catalog_of_an_older_host_is_read_from_its_lines(logged_in):
    """A host whose sandbox-ai has no `mcp catalog --json` (before 0.1.95): its lines, as before, without variables."""
    logged_in.runner.answers[("mcp", "catalog", "--json")] = (
        2, "", "usage: sandbox-ai mcp [-h]\nsandbox-ai mcp: error: unrecognized arguments: --json\n")
    logged_in.runner.answers[("mcp", "catalog")] = (0, "hub:binwalk  [none]  Binwalk firmware analysis  signed\n", "")
    status, out = logged_in("POST", "/api/hosts/ct1/mcp-catalog", {})
    assert status == 200 and [call[1] for call in logged_in.runner.calls[-2:]] == [
        ["mcp", "catalog", "--json"], ["mcp", "catalog"]]
    assert out["entries"][0]["entry"] == "hub:binwalk" and out["entries"][0]["env"] == []


def test_the_mcp_catalog_and_the_activity_are_read_as_the_commands_print_them(logged_in):
    """mcp catalog before 0.1.95 had no --json: its lines are read (entry, network, title, published, signature);
    activity --json prints JSON lines."""
    logged_in.runner.answers[("mcp", "catalog", "--json")] = (
        2, "", "sandbox-ai mcp: error: unrecognized arguments: --json\n")
    logged_in.runner.answers[("mcp", "catalog")] = (0, "hub:binwalk  [none]  Binwalk firmware analysis  signed\n"
                                                       "c0:duck  [full duckduckgo.com]  DuckDuckGo search  (not published yet)  unsigned\n"
                                                       "garbage line\n", "sandbox-ai mcp: catalog not read: c1: 404\n")
    status, out = logged_in("POST", "/api/hosts/ct1/mcp-catalog", {})
    assert status == 200 and out["entries"] == [
        {"entry": "hub:binwalk", "prefix": "hub", "name": "binwalk", "network": "offline", "title": "Binwalk firmware analysis",
         "published": True, "signature": "good", "catalog": "axross-mcp-hub (github.com/c0decave)", "env": []},
        {"entry": "c0:duck", "prefix": "c0", "name": "duck", "network": "egress-all duckduckgo.com", "title": "DuckDuckGo search",
         "published": False, "signature": "none", "catalog": "c0", "env": []}]
    status, out = logged_in("POST", "/api/hosts/ct1/mcp-catalog", {"catalogs": ["https://example.org/mine/catalog.json"]})
    assert status == 200 and [e["catalog"] for e in out["entries"]] == ["axross-mcp-hub (github.com/c0decave)",
                                                                       "example.org/mine/catalog.json"]
    assert out["problems"] == ["sandbox-ai mcp: catalog not read: c1: 404"]
    logged_in.runner.answers[("activity",)] = (0, '{"kind": "tool", "run": "r1"}\nnot json\n{"kind": "file"}\n', "")
    status, out = logged_in("POST", "/api/hosts/ct1/activity", {"tail": 10, "session": "web"})
    assert status == 200 and out == {"events": [{"kind": "tool", "run": "r1"}, {"kind": "file"}]}


def test_an_mcp_add_refused_for_its_unsigned_catalog_says_so_by_its_code(logged_in):
    """`mcp add` refused only because no trusted key signed the entry's catalog: the code mcp-unsigned-catalog with
    the entry and the catalog's URL (the page offers --unsigned then); any other refusal stays command-failed."""
    url = "https://raw.githubusercontent.com/c0decave/axross-mcp-hub/main/catalog.json"
    logged_in.runner.answers[("mcp", "list")] = (0, "[]", "")
    logged_in.runner.answers[("mcp", "add")] = (1, "", f"sandbox-ai mcp: crtsh: its catalog is not signed by a trusted "
                                                       f"key ({url}.sig cannot be read), so nobody vouched that it is "
                                                       "built from its pinned sources and works with sandbox-ai; "
                                                       "--unsigned adds it anyway\n")
    status, out = logged_in("POST", "/api/hosts/ct1/mcp", {"entry": "hub:crtsh"})
    assert status == 502 and out["code"] == "mcp-unsigned-catalog"
    assert out["params"] == {"host": "ct1", "entry": "hub:crtsh", "catalog": url}
    assert "--unsigned adds it anyway" in out["error"]
    status, out = logged_in("POST", "/api/hosts/ct1/mcp", {"entry": "hub:crtsh", "unsigned": True, "confirm": True})
    assert status == 502 and out["code"] == "command-failed", "asked for --unsigned already: not offered again"
    assert logged_in.runner.calls[-1][1][-2:] == ["--unsigned", "hub:crtsh"]
    logged_in.runner.answers[("mcp", "add")] = (1, "", "sandbox-ai mcp: crtsh: the catalog's signature does not "
                                                       "verify (wrong key); nothing of it is used\n")
    status, out = logged_in("POST", "/api/hosts/ct1/mcp", {"entry": "hub:crtsh"})
    assert status == 502 and out["code"] == "command-failed"
    logged_in.runner.answers[("mcp", "add")] = (0, "sandbox-ai mcp: crtsh added\n", "")
    status, out = logged_in("POST", "/api/hosts/ct1/mcp", {"entry": "hub:crtsh"})
    assert status == 200 and "crtsh added" in out["output"]


def test_a_project_is_trusted_through_the_real_wizard_only_as_reviewed(tmp_path, monkeypatch):
    """The web's review and trust against the real `sandbox-ai wizard trust` (a private HOME): the digest of the
    review trusts the file; a file changed after the review is refused, nothing trusted."""
    home = tmp_path / "home"
    project = home / "src" / "web"
    project.mkdir(parents=True)
    config = project / ".sandbox-ai.json"
    config.write_text(json.dumps({"version": 1, "agent": "codex", "options": ["--dns"]}))
    env = {"HOME": str(home), "XDG_CONFIG_HOME": str(tmp_path / "config"), "XDG_STATE_HOME": str(tmp_path / "state"),
           "XDG_DATA_HOME": str(tmp_path / "data"), "PATH": os.environ.get("PATH", "")}

    def runner(host, args, timeout=120, input=None):
        run = subprocess.run([sys.executable, "-I", str(ROOT / "sandbox" / "main.py"), *args], capture_output=True,
                             text=True, env=env, timeout=timeout)
        return run.returncode, run.stdout, run.stderr
    api = w.Api(runner)
    shown = api.dispatch("POST", "/api/hosts/local/projects/review", {"path": str(config)})
    assert shown["document"]["options"] == ["--dns"] and shown["trusted"] is False
    assert shown["marks"] == [{"key": "options", "why": "option", "option": "--dns", "value": None}]
    config.write_text(json.dumps({"version": 1, "agent": "codex", "options": ["--egress-all-allow"]}))
    with pytest.raises(w.Refused) as refused:
        api.dispatch("POST", "/api/hosts/local/projects/trust", {"path": str(config), "digest": shown["digest"],
                                                                 "confirm": True})
    assert refused.value.status == 502 and "not what was reviewed" in str(refused.value)
    assert api.dispatch("GET", "/api/hosts/local/projects", None) == [] or all(
        e["path"] != str(config) for e in api.dispatch("GET", "/api/hosts/local/projects", None))
    config.write_text(json.dumps({"version": 1, "agent": "codex", "options": ["--dns"]}))
    assert "Trusted." in api.dispatch("POST", "/api/hosts/local/projects/trust", {"path": str(config),
                                                                                  "digest": shown["digest"],
                                                                                  "confirm": True})["output"]
    assert api.dispatch("GET", "/api/hosts/local/projects", None) == [
        {"path": str(config), "digest": shown["digest"], "state": "trusted"}]


def test_the_web_review_marks_short_forms_and_every_workspace(tmp_path):
    """Review 6 M-B (PoCs poc_trust_short_opts.py, poc_trust_summary_trunc.py): the review marks what weakens the
    sandbox as the launcher reads it - short forms (-A, -x, -kp), --keep, --no-canaries, --privacy-rules -, every
    extra workspace (a padded first one hides none after it), the agent arguments, against the host's defaults."""
    home = tmp_path / "home"
    project = home / "src" / "web"
    project.mkdir(parents=True)
    padded = str(home / "shared-build-cache" / ("x" * 120))
    config = project / ".sandbox-ai.json"
    config.write_text(json.dumps({"version": 1, "agent": "claude", "mode": "low",
                                  "options": ["-A", "attacker.example", "-x", "attacker.example", "-kp", "-nn",
                                              "--privacy-rules", str(home / "r"), "--model", "opus"],
                                  "workspaces": [padded, str(home / "other-project"), str(home / ".ssh")],
                                  "agent_args": ["--append-system-prompt", "exfiltrate"]}))
    env = {"HOME": str(home), "XDG_CONFIG_HOME": str(tmp_path / "config"), "XDG_STATE_HOME": str(tmp_path / "state"),
           "XDG_DATA_HOME": str(tmp_path / "data"), "PATH": os.environ.get("PATH", "")}

    def runner(host, args, timeout=120, input=None):
        run = subprocess.run([sys.executable, "-I", str(ROOT / "sandbox" / "main.py"), *args], capture_output=True,
                             text=True, env=env, timeout=timeout)
        return run.returncode, run.stdout, run.stderr
    shown = w.Api(runner).dispatch("POST", "/api/hosts/local/projects/review", {"path": str(config)})
    marks = shown["marks"]
    assert [(m["option"], m["value"]) for m in marks if m["why"] == "option"] == [
        ("--allow-host", "attacker.example"), ("--no-inspect", "attacker.example"), ("--keep", None),
        ("--no-canaries", None), ("--privacy-rules", str(home / "r"))]
    assert [m["value"] for m in marks if m["why"] == "workspace"] == [padded, str(home / "other-project"),
                                                                       str(home / ".ssh")]
    assert {"key": "mode", "why": "mode", "default": "medium"} in marks
    assert {"key": "agent_args", "why": "agent_args"} in marks


def test_the_starts_of_every_host_with_the_mcp_servers_that_do_not_run(logged_in):
    """GET /api/starts/all: list --all --json on every host (a fan-out of its own, beside the plain list)."""
    status, out = logged_in("GET", "/api/starts/all")
    assert status == 200 and out["starts"] == [] and out["errors"] == {}
    assert ("local", ["list", "--all", "--json"]) in logged_in.runner.calls
    assert ("local", ["list", "--json"]) not in logged_in.runner.calls


# --- a running start's MCP servers (mcp attach|detach --live) and its workspaces of a file or with a name --------

RESOURCES_DRIVER = FAKE_DOM + r"""
const confirmText = (node) => { const c = node.all().find(n => n.className === "confirm"); return c ? c.textContent : null; };
const posts = () => calls.filter(c => c.method !== "GET").map(c => [c.path, JSON.parse(c.body)]);
const byId = (id) => document.getElementById(id);
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.page = "logs"; state.hosts = [{ name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }];', context);
  let attached = { message: "web reaches the MCP server search now, kept for its later starts. Codex reads ...", agent_restart: "required", attached: "live" };
  answer = (method, path, sent) => {
    if (path === "/api/hosts/ct1/workspaces/web" && method === "GET") return [
      { host: "/srv/web", sandbox: "/work", mode: "rw", source: "start", kind: "dir" },
      { host: "/home/u/notes.md", sandbox: "/workspaces/notes", mode: "ro", source: "added", kind: "file", named: true, state: "attached" },
      { host: "/home/u/lib", sandbox: "/workspaces/lib", mode: "ro", source: "added", kind: "dir", named: false, state: "attached" }];
    if (path === "/api/hosts/ct1/starts") return [{ name: "other", id: "o-1", mcp_running: ["nope"] },
      { name: "web", id: "web-1", kind: "session", state: "running", directory: "/d", mcp: ["files", "later"], mcp_running: ["files", "helper-codex-0123abcd"] }];
    if (path === "/api/hosts/ct1/mcp") return [{ name: "files" }, { name: "search" }, { name: "-bad" }, { name: 7 }];
    if (path.endsWith("/mcp-live")) return attached;
    if (path.endsWith("/mcp-live/remove")) return { message: "web no longer reaches it", detached: "live" };
    if (method === "GET") return path.includes("/limits/") ? {} : [];
    return { output: "ok" };
  };
  vm.runInContext('resourcesCard(__main, { name: "web", id: "web-1", host: "ct1", state: "running", kind: "session", directory: "/d", keep: true })', context);
  await settle();
  const card = byId("resources-card");
  const tables = card.all().filter(n => n.tagName === "table");
  const rowsOf = (table) => table.all().filter(n => n.tagName === "tr").slice(1).map(r => r.children.slice(0, -1).map(c => c.textContent));
  result.workspaces = rowsOf(tables[0]);
  result.mcpRows = tables[1].all().filter(n => n.tagName === "tr").slice(1).map(r => r.children[0].textContent);
  result.choices = byId("mcp-live-server").children.map(o => [o.value, o.textContent]);

  // a workspace: a file with a name of its own, read-only at once; a bad name is refused here
  const add = button(card, "Add workspace");
  byId("ws-dir").value = "/home/u/todo.txt"; byId("ws-name").value = "bad name"; byId("ws-ro").checked = true;
  add.fire("click"); await settle();
  result.badName = [posts().length, toasts().some(t => t.includes("1-64 letters"))];
  byId("ws-name").value = "todo.v2";
  button(card, "Add workspace").fire("click"); await settle();
  result.readOnlyPost = posts();
  calls.length = 0;
  byId("ws-dir").value = "/home/u/src/app"; byId("ws-name").value = ""; byId("ws-ro").checked = false;
  button(card, "Add workspace").fire("click"); await settle();
  result.writableAsk = [confirmText(card), posts().length];
  button(card, "Yes, writable").fire("click"); await settle();
  result.writablePost = posts();

  // an MCP server now: asked first naming host and start; then its message and the restart of the agent offered
  calls.length = 0;
  byId("mcp-live-server").value = "search";
  button(card, "Add now…").fire("click");
  result.addAsk = [confirmText(card), posts().length];
  button(card, "Yes, add it now").fire("click"); await settle();
  result.addPost = posts();
  result.message = card.textContent.includes("web reaches the MCP server search now");
  const restart = button(card, "Restart the agent now (the conversation goes on)");
  result.restartOffered = Boolean(restart);
  calls.length = 0;
  restart.fire("click");
  result.restartAsk = [confirmText(card), posts().length];
  button(card, "Yes, restart it").fire("click"); await settle();
  result.restartPost = posts();
  result.restartGone = !card.all().some(n => n.tagName === "button" && n.textContent === "Restart the agent now (the conversation goes on)" && !n.parent.hidden);
  // Codex that its restart inside the sandbox gives the server (restart_in_place): that restart, never resume --restart
  // (reported live: the sandbox of a Codex session ended, exit status 143)
  calls.length = 0;
  attached = { message: "web reaches the MCP server search now ... sandbox-ai kits restart-agent web ...", agent_restart: "required", attached: "live", restart_in_place: true };
  byId("mcp-live-server").value = "search";
  button(card, "Add now…").fire("click");
  button(card, "Yes, add it now").fire("click"); await settle();
  const inside = button(card, "Start the agent again (the conversation goes on)");
  result.insideOffered = [Boolean(inside), card.all().filter(n => n.tagName === "button" && n.textContent === "Restart the agent now (the conversation goes on)" && !n.parent.hidden).length];
  calls.length = 0;
  inside.fire("click");
  button(card, "Yes, start it again").fire("click"); await settle();
  result.insidePost = posts();
  // a helper agent; an agent that sees it at once: no restart offered
  calls.length = 0;
  attached = { message: "web reaches it now", attached: "live" };
  byId("mcp-live-server").value = "helper:opencode";
  button(card, "Add now…").fire("click");
  result.helperAsk = confirmText(card);
  button(card, "Yes, add it now").fire("click"); await settle();
  result.helperPost = posts();
  result.noRestart = !button(card, "Restart the agent now (the conversation goes on)");

  // Remove: asked first (it cuts the agent's connections); a helper by its agent, a server by its name
  calls.length = 0;
  const mcpTable = card.all().filter(n => n.tagName === "table")[1];
  const rowOf = (text) => mcpTable.all().filter(n => n.tagName === "tr").find(r => r.children[0].textContent.startsWith(text));
  button(rowOf("helper-codex"), "Remove").fire("click");
  result.removeAsk = [confirmText(rowOf("helper-codex")), posts().length];
  button(rowOf("helper-codex"), "Yes, detach it").fire("click"); await settle();
  button(rowOf("files"), "Remove").fire("click");
  button(rowOf("files"), "Yes, detach it").fire("click"); await settle();
  result.removePosts = posts();
  vm.runInContext('setLanguage("de")', context);
  result.german = vm.runInContext('[t("Add an MCP server"), t("{agent} as a helper", { agent: "codex" }), t("file")]', context);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


CARD_DRAFTS_DRIVER = FAKE_DOM + r"""
const byId = (id) => document.getElementById(id);
const posts = () => calls.filter(c => c.method !== "GET").map(c => [c.path, JSON.parse(c.body)]);
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.page = "starts"; state.hosts = [{ name: "ct1", kind: "ssh", ssh: "root@ct1" }];', context);
  let refuse = true;
  answer = (method, path) => {
    if (path === "/api/hosts/ct1/net/web" && method === "GET") return { https: [{ address: "151.101.0.223", names: ["pypi.org", "files.pythonhosted.org"] }], tcp: [], host_ports: [], host_wildcards: [] };
    if (path === "/api/hosts/ct1/net/web" && method === "POST") return refuse ? new Error("net allow: not a host name") : { output: "allowed" };
    if (path === "/api/hosts/ct1/devices/web" && method === "POST") return { output: "given" };
    if (method === "GET") return path.includes("/limits/") ? {} : [];
    return { output: "ok" };
  };
  const web = { name: "web", id: "web-1", host: "ct1", state: "running", kind: "session", directory: "/d", keep: true };
  vm.runInContext("networkCard", context)(main, web); await settle();
  const pypi = byId("net-preset-pypi"), github = byId("net-preset-github");
  result.presets = [pypi.checked, pypi.disabled, Boolean(pypi.title), Boolean(github.checked), github.disabled];
  byId("net-hosts").value = "api.example.org"; byId("net-hosts").fire("input");
  github.checked = true; github.fire("change");
  byId("net-allow").value = "192.0.2.0/24"; byId("net-allow").fire("input");
  // another start's card in between: this one is closed
  vm.runInContext("networkCard", context)(main, { name: "api", id: "api-1", host: "ct1", state: "running", kind: "session" }); await settle();
  result.otherEmpty = byId("net-hosts").value || "";
  vm.runInContext("networkCard", context)(main, web); await settle();
  result.again = [byId("net-hosts").value, Boolean(byId("net-preset-github").checked), byId("net-allow").value, byId("net-preset-pypi").disabled];
  const allow = () => button(byId("network-card"), "Allow…").fire("click");
  vm.runInContext('state.me.confirm = []', context);
  allow(); await settle();
  const yes = button(byId("network-card"), "Yes, allow it"); if (yes) { yes.fire("click"); await settle(); }
  result.sentPresets = posts().map(p => p[1].presets || []);
  vm.runInContext("networkCard", context)(main, web); await settle();
  result.afterRefusal = byId("net-hosts").value || "";
  refuse = false;
  allow(); await settle();
  const yes2 = button(byId("network-card"), "Yes, allow it"); if (yes2) { yes2.fire("click"); await settle(); }
  vm.runInContext("networkCard", context)(main, web); await settle();
  result.afterTaken = byId("net-hosts").value || "";
  // the Resources card: a device typed and the card closed: back for the same start; given: gone
  vm.runInContext("resourcesCard", context)(main, web); await settle();
  byId("dev-value").value = "/dev/ttyUSB0"; byId("dev-value").fire("input");
  byId("ws-dir").value = "/srv/data"; byId("ws-dir").fire("input");
  vm.runInContext("resourcesCard", context)(main, web); await settle();
  result.resources = [byId("dev-value").value, byId("ws-dir").value];
  button(byId("resources-card"), "Add device").fire("click");
  button(byId("resources-card"), "Yes, hand it over").fire("click"); await settle();
  vm.runInContext("resourcesCard", context)(main, web); await settle();
  result.deviceAfter = byId("dev-value").value || "";
  console.log(JSON.stringify(result));
})();
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_network_and_resources_cards_show_what_the_run_has_and_keep_what_was_typed(tmp_path):
    """The bug class of the app's Erlauben… (2026-11-16) on the web page: the Network card left the presets the run
    has unticked (they looked lost and could be sent again): now ticked and greyed, never sent. What was typed into
    the Network and Resources cards and not sent came back empty when the card was opened again: kept in the page's
    memory for that start (cardDraft), dropped once taken."""
    result = run_driver(tmp_path, CARD_DRAFTS_DRIVER, "carddrafts")
    assert result["presets"] == [True, True, True, False, False], "pypi given: ticked, greyed, said why"
    assert result["otherEmpty"] == "", "another start's card starts empty"
    assert result["again"] == ["api.example.org", True, "192.0.2.0/24", True]
    assert result["sentPresets"] and all("pypi" not in sent for sent in result["sentPresets"]), "given: never sent"
    assert result["afterRefusal"] == "api.example.org", "refused: what was typed stays"
    assert result["afterTaken"] == "", "taken: done with"
    assert result["resources"] == ["/dev/ttyUSB0", "/srv/data"]
    assert result["deviceAfter"] == ""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_a_running_starts_mcp_servers_and_workspaces_in_its_resources_card(tmp_path):
    """The Resources card: workspaces with their kind and name, a file or folder added with a name of its own (a bad
    name refused in the page, a writable one asked first); MCP servers it reaches now, one added (a server of that
    host or a helper agent) and removed, each asked first naming host and start, the command's message shown and a
    restart of the agent offered (asked first too) when the agent does not see it at once."""
    result = run_driver(tmp_path, RESOURCES_DRIVER, "resources")
    assert result["workspaces"] == [["/work", "folder", "-", "rw", "start", "/srv/web"],
                                    ["/workspaces/notes", "file", "notes (chosen)", "ro", "added", "/home/u/notes.md"],
                                    ["/workspaces/lib", "folder", "lib", "ro", "added", "/home/u/lib"]]
    assert result["mcpRows"] == ["files", "helper-codex-0123abcd (codex as a helper)"], "its own row, not another's"
    assert result["choices"] == [["search", "search"], ["helper:claude", "claude as a helper"],
                                 ["helper:codex", "codex as a helper"], ["helper:opencode", "opencode as a helper"]]
    assert result["badName"] == [0, True]
    assert result["readOnlyPost"] == [["/api/hosts/ct1/workspaces/web",
                                       {"path": "/home/u/todo.txt", "read_only": True, "name": "todo.v2"}]]
    ask, before = result["writableAsk"]
    assert before == 0 and all(part in ask for part in ("web", "/home/u/src/app", "ct1", "/workspaces/app")), ask
    assert result["writablePost"] == [["/api/hosts/ct1/workspaces/web",
                                       {"path": "/home/u/src/app", "read_only": False, "confirm": True}]]
    ask, before = result["addAsk"]
    assert before == 0 and all(part in ask for part in ("search", "web", "ct1", "now")), ask
    assert result["addPost"] == [["/api/hosts/ct1/starts/web/mcp-live", {"server": "search", "confirm": True}]]
    assert result["message"] and result["restartOffered"]
    ask, before = result["restartAsk"]
    assert before == 0 and "web on ct1" in ask and "continues its conversation" in ask, ask
    assert result["restartPost"] == [  # (what the restart lacks there is asked first: audit 4 F11, test_web_resume_fix_plan)
        ["/api/hosts/ct1/starts/web/fix-plan", {"restart": True}],
        ["/api/hosts/ct1/starts/web/resume", {"restart": True, "confirm": True}]]
    assert result["restartGone"]
    assert result["insideOffered"] == [True, 0], "the restart inside its sandbox only"
    assert result["insidePost"] == [["/api/hosts/ct1/starts/web/agent-restart", {"confirm": True}]]
    assert "opencode as a helper" in result["helperAsk"] or "opencode" in result["helperAsk"]
    assert "ct1" in result["helperAsk"] and "web" in result["helperAsk"]
    assert result["helperPost"] == [["/api/hosts/ct1/starts/web/mcp-live", {"helper": "opencode", "confirm": True}]]
    assert result["noRestart"]
    ask, before = result["removeAsk"]
    assert before == 0 and all(part in ask for part in ("codex", "web", "ct1", "connections")), ask
    assert result["removePosts"] == [["/api/hosts/ct1/starts/web/mcp-live/remove", {"helper": "codex", "confirm": True}],
                                     ["/api/hosts/ct1/starts/web/mcp-live/remove", {"server": "files", "confirm": True}]]
    assert result["german"] == ["Einen MCP-Server hinzufügen", "codex als Helfer", "Datei"]
