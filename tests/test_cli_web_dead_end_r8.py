"""Dead-end audit round 8, the command line and the web interface (class-review/r8-cli-web.md C8-n, W8-n, L8-n; the
read-only restart, C8-1/W8-1: tests/test_web_restart_words.py): what a command or a page lacks is offered where it is
said, done on the host where it is missing, and the action goes on. Through the commands' real entry points, the
service's real routes (FakeRunner answers as that host's sandbox-ai) and the page's own JavaScript."""
import importlib.util
import json
from pathlib import Path
import shutil
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_web import FAKE_DOM, FakeRunner, logged_in, run_driver, w  # noqa: E402,F401

NODE = pytest.mark.skipif(not shutil.which("node"), reason="needs node")
APP = (ROOT / "sandbox" / "web" / "app.js").read_text()


def load(name, path=None):
    spec = importlib.util.spec_from_file_location(f"{name}_for_r8_cli", ROOT / "sandbox" / (path or f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def two_hosts(logged_in):
    hosts = w.module("hosts")
    hosts.save({name: hosts.check(name, {"ssh": f"root@192.0.2.{n}"}) for n, name in ((10, "ct1"), (11, "ct2"))})
    return logged_in


def page(tmp_path, answers, steps, name):
    """The page's JS with the service's ANSWERS ({"METHOD path": answer}) and STEPS run in it: {"posts", "text",
    "buttons"}."""
    return run_driver(tmp_path, FAKE_DOM + r"""
const ANSWERS = %s;
(async () => {
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }];', context);
  answer = (method, path) => {
    const key = `${method} ${path}`;
    if (Object.prototype.hasOwnProperty.call(ANSWERS, key)) { const a = ANSWERS[key]; return Array.isArray(a) ? (a.length > 1 ? a.shift() : a[0]) : a; }
    return method === "GET" ? [] : { output: "" };
  };
  const click = async (text) => { const b = body.all().find(n => n.tagName === "button" && n.textContent === text && !n.hidden); if (!b) throw new Error(`no button ${text}: ` + body.all().filter(n => n.tagName === "button").map(n => n.textContent).join(" | ")); b.fire("click"); await settle(); };
  %s
  await settle();
  console.log(JSON.stringify({ posts: calls.filter(c => c.method !== "GET").map(c => [c.method, c.path, c.body ? JSON.parse(c.body) : null]), text: body.textContent, buttons: body.all().filter(n => n.tagName === "button" && !n.hidden).map(n => n.textContent) }));
})().catch(e => { console.error(e.stack); process.exit(1); });
""" % (json.dumps(answers), steps), name)


# --- C8-3 / W8-8: a host whose checkout is too old to pull itself ---------------------------------------------------

def test_the_web_updates_a_checkout_too_old_to_pull_itself_from_here(two_hosts, monkeypatch):
    hosts = w.module("hosts")
    asked = []

    def update(name, version=None, sudo=None, from_here=False, installation_=None, fix=False):
        asked.append((name, fix))
        if fix:
            return {"name": name, "before": "0.2.1", "after": "0.2.87", "changed": True, "error": None, "notes": []}
        return {"name": name, "before": "0.2.1", "after": None, "changed": False, "fix": "checkout", "notes": [],
                "error": f"{name}: sandbox-ai 0.2.1 there is a git checkout (/srv/s) too old to update its checkout "
                         "by itself: nothing was changed there"}
    monkeypatch.setattr(hosts, "update", update)
    status, out = two_hosts("POST", "/api/hosts/ct1/update", {})
    assert status == 200 and out["fix"] == "checkout" and "git pull" not in out["error"], out
    status, out = two_hosts("POST", "/api/hosts/ct1/update", {"fix": "checkout"})
    assert status == 400 and out.get("confirm") == "host-install", out
    status, out = two_hosts("POST", "/api/hosts/ct1/update", {"fix": "checkout", "confirm": True})
    assert status == 200 and out["after"] == "0.2.87", out
    assert asked == [("ct1", False), ("ct1", True)], asked


@NODE
def test_the_pages_update_offers_the_checkout_update_and_does_it(tmp_path):
    refused = {"name": "ct1", "before": "0.2.1", "after": None, "changed": False, "fix": "checkout", "notes": [],
               "error": "ct1: sandbox-ai 0.2.1 there is a git checkout (/srv/s) too old to update its checkout by "
                        "itself: nothing was changed there"}
    done = {"name": "ct1", "before": "0.2.1", "after": "0.2.87", "changed": True, "error": None, "notes": []}
    result = page(tmp_path, {"POST /api/hosts/ct1/update": [refused, done]}, """
  const out = document.createElement("div"); body.append(out);
  context.__out = out;
  await vm.runInContext('updateHost("ct1", __out, undefined, "", false, null, null)', context);
  await settle();
  await click("Update its checkout"); await click("Yes, update it");
""", "checkout-update")
    assert result["posts"] == [["POST", "/api/hosts/ct1/update", {}],
                               ["POST", "/api/hosts/ct1/update", {"fix": "checkout", "confirm": True}]], result
    assert "0.2.1 → 0.2.87" in result["text"], result["text"]
    assert "git pull --ff-only" not in result["text"], "no line to type there"


@NODE
def test_the_pages_update_offers_this_machines_copy_for_a_from_here_fix(tmp_path):
    refused = {"name": "ct1", "before": "0.1.50", "after": None, "changed": False, "fix": "from-here", "notes": [],
               "error": "ct1: usage: sandbox-ai ... invalid choice: 'update'; this machine's copy can update it "
                        "(--from-here)"}
    result = page(tmp_path, {"POST /api/hosts/ct1/update": [refused]}, """
  const out = document.createElement("div"); body.append(out);
  context.__out = out;
  await vm.runInContext('updateHost("ct1", __out, undefined, "", false, null, null)', context);
""", "from-here-update")
    assert "Update from this machine's copy…" in result["buttons"], result["buttons"]


# --- C8-2, C8-4, C8-5: a host whose sandbox-ai is too old for the command -------------------------------------------

def hosts_cli(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    h = load("hosts")
    h.save({"oldh": h.check("oldh", {"ssh": "user@ct1", "port": 22})})
    return h


USAGE = "usage: sandbox-ai [-h] ...\nsandbox-ai: error: argument command: invalid choice: 'packages' (choose from ...)"


@pytest.mark.parametrize("given", [[], ["--fix"]])
def test_hosts_run_of_a_command_the_host_does_not_know_offers_its_update_and_runs_it_again(tmp_path, monkeypatch,
                                                                                         given):
    """C8-2: `hosts run oldh -- packages list` printed the host's raw usage ("invalid choice: 'packages'"), rc 2, with
    no update offered - not on a terminal, not with --fix."""
    from types import SimpleNamespace
    h = hosts_cli(monkeypatch, tmp_path)
    state, runs, offered = {"new": False}, [], []
    monkeypatch.setattr(h.subprocess, "run", lambda command, **k: runs.append(command) or SimpleNamespace(
        returncode=0 if state["new"] else 2, stdout="", stderr=""))
    monkeypatch.setattr(h, "run", lambda name, args, **k: (0, "usage: ... --json ...", "") if state["new"] else
                        (2, "", USAGE))
    # (a --json command's output is passed on through this process: the same stand-in - review 0.2.92 hosts r3)
    monkeypatch.setattr(h, "passed_on", lambda command, stdin=None: h.subprocess.run(command).returncode)
    h.passed_on.answered = h.passed_on.said = True

    def update_offered(name, message, fix=None, **k):
        offered.append((name, message, fix))
        state["new"] = True
        return True
    monkeypatch.setattr(h, "update_offered", update_offered)
    assert h.cli(["run", "oldh", *given, "--", "packages", "list"], out=lambda line: None) == 0
    assert len(runs) == 2 and offered and offered[0][0] == "oldh", (runs, offered)
    assert "packages list" in offered[0][1] and (offered[0][2] is True) == bool(given), offered
    # a usage error of a command it knows (its options are all there): no update offered
    runs.clear(), offered.clear()
    state["new"] = False
    monkeypatch.setattr(h, "run", lambda name, args, **k: (0, "usage: sandbox-ai packages list [--json]", ""))
    assert h.cli(["run", "oldh", "--", "packages", "list", "--json", "x"], out=lambda line: None) == 2
    assert offered == [] and len(runs) == 1
    # an option it does not know: too old too
    assert h.command_unknown_there("oldh", ["packages", "list", "--osv"]) is True


def test_login_status_of_a_too_old_host_offers_its_update_and_asks_again(tmp_path, monkeypatch):
    """C8-4: `login --status --sessions --host oldh` said "update it (sandbox-ai hosts update oldh)" without asking."""
    h = hosts_cli(monkeypatch, tmp_path)
    login = load("session_login")
    answers = [(2, "", "sandbox-ai login: error: unrecognized arguments: --sessions"), (0, '{"sessions": []}', "")]
    asked = []
    # (its version is asked too - an older one: weekly review 2026-12-27, B2)
    monkeypatch.setattr(h, "run_reached", lambda name, args, **k: (0, "sandbox-ai 0.2.10\n", "") if args == [
        "version", "--verbose"] else asked.append(args) or answers.pop(0))
    monkeypatch.setattr(h, "update_offered", lambda name, message, **k: True)
    monkeypatch.setattr(login.inspect(), "module", lambda name: h if name == "hosts" else None)
    assert login.remote("oldh", ["--status", "--sessions", "--json"]) == {"sessions": []}
    assert len(asked) == 2
    # declined: the line stands, as host-too-old for --json and the web
    answers[:] = [(2, "", "sandbox-ai login: error: unrecognized arguments: --sessions")] * 2
    monkeypatch.setattr(h, "update_offered", lambda name, message, **k: False)
    with pytest.raises(ValueError) as refused:
        login.remote("oldh", ["--status", "--sessions", "--json"])
    assert refused.value.code == "host-too-old" and "sandbox-ai hosts update oldh" in str(refused.value)


def test_the_hint_for_a_too_old_host_is_typed_here_and_worded_for_the_command(tmp_path, monkeypatch, capsys):
    """C8-5: the hint after a declined update was "sandbox-ai hosts run oldh -- hosts update oldh" (the update run on
    oldh itself), and the question said "the start on oldh needs what is not there yet" for files and search."""
    parts = load("transfer_parts")
    text = "update it (sandbox-ai hosts update oldh); its doctor: sandbox-ai doctor"
    assert parts.for_here(text, "oldh") == ("update it (sandbox-ai hosts update oldh); its doctor: sandbox-ai hosts "
                                            "run oldh -- doctor")
    h = hosts_cli(monkeypatch, tmp_path)
    assert h.update_offered("oldh", "oldh: the sandbox-ai there is older", terminal=True,
                            read=lambda prompt: "n") is False
    said = capsys.readouterr().err
    assert "oldh needs what is not there yet" in said and "the start on" not in said, said


def test_a_ruleset_and_a_kit_for_a_too_old_host_are_sent_again_after_its_update(tmp_path, monkeypatch):
    """C8-4: rules receive and kits receive on an older host ended in "update it (sandbox-ai hosts update HOST)"."""
    sessions = load("sessions")
    old = (2, "", "sandbox-ai: error: argument command: invalid choice: 'receive'")
    answers = [old, (0, json.dumps({"path": "/home/u/.config/sandbox-ai/rules/p.json"}), "")]
    offered = []
    hosts = type("Hosts", (), {"update_offered": staticmethod(lambda host, message, **k: offered.append(host) or True),
                               "too_old_error": staticmethod(lambda host, text: ValueError(text)), "LOCAL": "local",
                               # (its version is older: weekly review 2026-12-27, B2)
                               "too_old_there": staticmethod(lambda host, status, out, err: status == 2)})
    monkeypatch.setattr(sessions, "hosts", lambda: hosts)
    path = sessions.receive_rules("oldh", {"rules": []}, lambda *a, **k: answers.pop(0), out=lambda line: None)
    assert path.endswith("p.json") and offered == ["oldh"]
    parts = load("transfer_parts")
    packed = {"files": [{"path": "SKILL.md"}], "withheld": []}
    answers[:] = [(0, json.dumps(packed), ""), old, (0, json.dumps({"status": "written"}), "")]
    lines = []
    brought = parts.send_kits("local", "oldh", ["--kit", "demo"], lambda *a, **k: answers.pop(0), lines.append,
                              "copy", offer=lambda host, message: offered.append(message) or True,
                              older=hosts.too_old_there)
    assert brought == ["demo"] and "too old to take the kit demo" in offered[-1], (lines, offered)


# --- C8-6, W8-4: sshfs:// on a host without sshfs ---------------------------------------------------------------------

def test_workspace_add_of_an_sshfs_folder_offers_the_sshfs_package_and_adds_it(tmp_path, monkeypatch):
    """C8-6: the fixes sat on the refusal ("sshfs is not installed ..."), and nobody offered them."""
    ws = w.module("workspaces")
    net, launcher = ws.module("net"), ws.module("agent_sandbox")
    record = {"run": "web", "session": "web", "directory": str(tmp_path / "run")}
    monkeypatch.setattr(net, "running", lambda: [record])
    monkeypatch.setattr(net, "choose", lambda runs, run, command=None: record)
    tries, offered = [], []

    def add_remote(record, value, read_only, out=print, name=None):
        tries.append(value)
        if len(tries) == 1:
            error = ValueError("sshfs:// needs sshfs on this host, which is not installed")
            error.fixes = [{"id": "tool:sshfs", "needed": True, "verdict": "manual",
                            "commands": [["sudo", "apt-get", "install", "-y", "sshfs"]]}]
            raise error
    monkeypatch.setattr(ws, "add_remote", add_remote)
    monkeypatch.setattr(launcher, "offer_fixes", lambda error, **k: offered.append(error.fixes[0]["id"]) or ["tool:sshfs"])
    assert ws.main(["add", "web", "sshfs://u@nas/srv/data", "--ro"], out=lambda line: None) == 0
    assert offered == ["tool:sshfs"] and len(tries) == 2


ROOT_REFUSAL = {"ok": False, "code": "fixes", "restart": None, "resume": None,
                "error": "sshfs:// needs sshfs on this host, which is not installed: sudo apt-get install -y sshfs",
                "fixes": [{"id": "tool:sshfs", "needed": True, "verdict": "manual",
                           "commands": [["sudo", "apt-get", "install", "-y", "sshfs"]]}]}


def test_the_web_gives_a_root_fix_of_a_live_refusal_as_a_terminal_of_that_host(logged_in):
    """W8-4: a root-only fix (installing sshfs) was dropped - {ok: false, code: "fixes"} with no fix, a toast without a
    button."""
    logged_in.runner.answers[("workspace", "add")] = (1, json.dumps(ROOT_REFUSAL) + "\n", "")
    status, out = logged_in("POST", "/api/hosts/ct1/workspaces/web", {"path": "sshfs://u@nas/srv/data",
                                                                      "read_only": True})
    assert status == 200 and out["code"] == "fixes" and out["root"] is True and out["fix"].startswith("said:"), out
    assert w.seen_fix("ct1", out["fix"]) == [["sudo", "apt-get", "install", "-y", "sshfs"]]
    assert "sudo apt-get" not in json.dumps({key: value for key, value in out.items() if key != "error"})


@NODE
def test_the_pages_workspace_add_opens_the_root_fix_and_adds_it_again(logged_in, tmp_path):
    logged_in.runner.answers[("workspace", "add")] = (1, json.dumps(ROOT_REFUSAL) + "\n", "")
    status, out = logged_in("POST", "/api/hosts/ct1/workspaces/web", {"path": "sshfs://u@nas/srv/data",
                                                                      "read_only": True})
    result = card(tmp_path, {"POST /api/hosts/ct1/workspaces/web": out}, """
  vm.runInContext('openTerminal = (params, title, done) => { globalThis.__opened = params; done(); }', context);
  document.getElementById("ws-dir").value = "sshfs://u@nas/srv/data"; document.getElementById("ws-name").value = ""; document.getElementById("ws-ro").checked = true;
  await click("Add workspace"); await click("Fix it");
""", "ws-root-fix")
    assert result["opened"] == {"host": "ct1", "kind": "fix-root", "id": out["fix"]}, result
    assert [path for _, path, _ in result["posts"]].count("/api/hosts/ct1/workspaces/web") == 2, result["posts"]


# --- W8-3: a live kit's or server's refusal with its fix -------------------------------------------------------------

def test_a_live_plugin_refusal_with_its_fix_is_fix_there_with_the_steps(logged_in):
    """W8-3: live_json mapped only restart: a plugin with hooks nobody approved came back as 502 "... (sandbox-ai
    plugins claude trust-hooks demo@market), then attach again" - a line to copy, the fixes lost."""
    refused = {"ok": False, "code": "fixes", "restart": None, "resume": None,
               "error": "demo@market has hooks nobody approved: review and approve them first (sandbox-ai plugins "
                        "claude trust-hooks demo@market), then attach again",
               "fixes": [{"id": "plugin-hooks:demo@market", "needed": True, "verdict": "offered",
                          "commands": [["sandbox-ai", "plugins", "claude", "trust-hooks", "demo@market"]]}]}
    logged_in.runner.answers[("plugins", "attach")] = (0, json.dumps(refused), "")
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/kits-live", {"plugin": "demo@market", "confirm": True})
    assert status == 409 and out["code"] == "fix-there", out
    assert str(out["params"]["steps"]) == "1" and out["params"]["host"] == "ct1", out
    assert "sandbox-ai" not in out["error"] and "approve them first" in out["error"], out
    assert w.seen_fix("ct1", out["params"]["fix"]) == refused["fixes"][0]["commands"]
    # (one without a fix the page can do stays the command's failure)
    logged_in.runner.answers[("plugins", "attach")] = (0, json.dumps({**refused, "fixes": []}), "")
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/kits-live", {"plugin": "demo@market", "confirm": True})
    assert status == 502, out


# --- C8-8, W8-5: a browser in the way ----------------------------------------------------------------------------------

def test_browser_start_while_another_runs_offers_to_stop_it_and_starts_the_new_one(monkeypatch):
    """C8-8: "has a browser already ...: stop it first (sandbox-ai browser stop web)" - a line to type."""
    live = load("browser_live")
    started, stopped = [], []

    def start(name, kind=None, *a, **k):
        started.append(kind)
        if len(started) == 1:
            raise live.Refused("web has a browser already (chromium, control human): stop it first (sandbox-ai "
                               "browser stop web)", "browser-running")
        return {"ok": True, "start": name, "kind": kind, "message": "started"}
    monkeypatch.setattr(live, "start", start)
    monkeypatch.setattr(live, "stop", lambda name, out=print: stopped.append(name) or {"ok": True})
    monkeypatch.setattr(live, "target", lambda name, w, need_live=False: ({"name": name}, {"browser": {
        "kind": "chromium", "control": "human"}}, None))
    fixes = live.launcher().FIXES
    monkeypatch.setattr(fixes, "on_terminal", lambda: True)
    monkeypatch.setattr(fixes, "answer", lambda question, read=None: "y")
    assert live.main(["start", "web", "firefox", "--yes"], out=lambda line: None) == 0
    assert stopped == ["web"] and started == ["firefox", "firefox"], (stopped, started)
    # declined: the refusal stands, nothing stopped
    started.clear(), stopped.clear()
    monkeypatch.setattr(fixes, "answer", lambda question, read=None: "n")
    assert live.main(["start", "web", "firefox", "--yes"], out=lambda line: None) == 1 and stopped == []


def test_the_web_stops_a_starts_browser_here_and_on_a_host(two_hosts):
    """W8-5: there was no browser-stop route at all."""
    two_hosts.runner.answers[("browser", "stop")] = (0, json.dumps({"ok": True, "message": "stopped"}), "")
    for path in ("/api/hosts/local/starts/web/browser", "/api/hosts/ct1/starts/web/browser"):
        status, out = two_hosts("DELETE", path)
        assert status == 400 and out["confirm"] == "browser-stop", out  # (it ends what is open: asked first)
        status, out = two_hosts("DELETE", path, {"confirm": True})
        assert status == 200 and out["ok"], (path, out)
    ran = [args for _, args in two_hosts.runner.calls if args[:2] == ["browser", "stop"]]
    assert ran == [["browser", "stop", "--json", "--", "web"]] * 2, ran


def card(tmp_path, answers, steps, name):
    """The start's card of the page (resourcesCard) with the service's ANSWERS ({"METHOD path": answer, or a list of
    them in turn}) and STEPS run in it: {"posts": [[method, path, body]], "text", "buttons", "opened"}."""
    return run_driver(tmp_path, FAKE_DOM + r"""
const ANSWERS = %s;
(async () => {
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.page = "logs"; state.hosts = [{ name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }];', context);
  answer = (method, path) => {
    const key = `${method} ${path}`;
    if (Object.prototype.hasOwnProperty.call(ANSWERS, key)) { const a = ANSWERS[key]; return Array.isArray(a) ? (a.length > 1 ? a.shift() : a[0]) : a; }
    if (path === "/api/hosts/ct1/starts") return [{ name: "web", id: "web-1", kind: "session", state: "running", directory: "/d" }];
    if (method === "GET") return path.includes("/limits/") ? {} : [];
    return { output: "done" };
  };
  vm.runInContext('resourcesCard(__main, { name: "web", id: "web-1", host: "ct1", state: "running", kind: "session", directory: "/d", keep: true })', context);
  await settle();
  const click = async (text) => { const b = body.all().find(n => n.tagName === "button" && n.textContent === text && !n.hidden); if (!b) throw new Error(`no button ${text}: ` + body.all().filter(n => n.tagName === "button").map(n => n.textContent).join(" | ")); b.fire("click"); await settle(); };
  %s
  console.log(JSON.stringify({ opened: context.__opened || null, posts: calls.filter(c => c.method !== "GET").map(c => [c.method, c.path, c.body ? JSON.parse(c.body) : null]), text: body.textContent, buttons: body.all().filter(n => n.tagName === "button" && !n.hidden).map(n => n.textContent) }));
})().catch(e => { console.error(e.stack); process.exit(1); });
""" % (json.dumps(answers), steps), name)


@NODE
def test_the_pages_browser_start_stops_the_one_in_the_way_and_starts_it(tmp_path):
    refused = {"ok": False, "code": "browser-running", "error": "web has a browser already (chromium, control human): "
               "stop it first"}
    result = card(tmp_path, {"POST /api/hosts/ct1/starts/web/browser": [refused, {"ok": True, "message": "started"}]}, """
  document.getElementById("browser-live-kind").value = "firefox";
  await click("Start its browser now"); await click("Yes, start it");
  await click("Stop it and start this one"); await click("Yes, stop it");
""", "browser-stop-first")
    browser = [post for post in result["posts"] if post[1].endswith("/browser")]
    assert [method for method, _, _ in browser] == ["POST", "DELETE", "POST"], result["posts"]
    assert browser[1][2] == {"confirm": True}, browser
    assert browser[0][2] == browser[2][2] and browser[2][2]["kind"] == "firefox", browser
    assert "started" in result["text"], result["text"][-400:]


# --- W8-6, W8-7: the package guard's records answered from their row ---------------------------------------------------

def test_a_registry_not_seen_by_the_package_guard_names_its_run_and_the_web_inspects_it_again(logged_in):
    """W8-6: "sandbox-ai net revoke RUN --no-inspect REGISTRY" - the run as a literal RUN, and no key for it in the
    route the page answers through."""
    safeguards = load("safeguards")
    entry = {"event": "tls-passthrough", "host": "registry.npmjs.org", "time": "2026-12-24T10:00:00Z",
             "package": {"ecosystem": "npm", "unseen": True, "registry": "registry.npmjs.org", "unseen_first": True}}
    shown = safeguards.from_connection(entry, "web", safeguards.Redactor())
    assert "sandbox-ai net revoke web --no-inspect registry.npmjs.org" in shown["fix"] and "RUN" not in shown["fix"]
    status, out = logged_in("POST", "/api/hosts/ct1/net/web", {"op": "revoke", "no_inspect": ["registry.npmjs.org"],
                                                               "confirm": True})
    assert status == 200 and logged_in.runner.calls[-1] == ("ct1", ["net", "revoke", "web",
                                                                     "--no-inspect=registry.npmjs.org", "--json"]), out
    for bad in (["-x"], ["a;b"], "registry.npmjs.org"):
        assert logged_in("POST", "/api/hosts/ct1/net/web", {"op": "revoke", "no_inspect": bad})[0] == 400, bad
    # (a TLS passed unopened is given at the start or by net allow with its own checks - not from this row)
    assert logged_in("POST", "/api/hosts/ct1/net/web", {"op": "allow", "no_inspect": ["registry.npmjs.org"],
                                                        "confirm": True})[0] == 400


@NODE
def test_the_package_guards_rows_inspect_again_and_answer_the_question_from_the_page(tmp_path, logged_in):
    """W8-6, W8-7: no button for "net revoke RUN --no-inspect" nor for "approvals allow ID"; a "RUN" fix had none."""
    records = [
        {"id": "1", "time": "2026-12-24T10:00:00Z", "run": "web", "kind": "package", "level": "warning",
         "what": "downloads from registry.npmjs.org are not seen by the package guard", "why": "unopened",
         "fix": "where that is not meant: sandbox-ai net revoke web --no-inspect registry.npmjs.org (given during the "
                "run), or a start without it"},
        {"id": "2", "time": "2026-12-24T10:00:01Z", "run": "web", "kind": "package", "level": "warning",
         "what": "an archive of github.com/acme/lib is not judged by the package guard", "why": "GitHub did not say",
         "fix": "answer its question (sandbox-ai approvals allow 1766-12-3; an answer for the run covers the run's further "
                "ones); with api.github.com open to the run (sandbox-ai net allow) the guard asks GitHub"},
        {"id": "3", "time": "2026-12-24T10:00:02Z", "run": "web", "kind": "dns", "level": "warning", "what": "lookup",
         "why": "w", "fix": "sandbox-ai net allow RUN --allow-host a.example"},
    ]
    result = run_driver(tmp_path, FAKE_DOM + r"""
(async () => {
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.page = "safeguards"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  const sent = [];
  answer = (method, path, body) => { sent.push([method, path, JSON.parse(body || "{}")]); return { output: "ok" }; };
  context.__records = %s;
  context.__main = document.createElement("main");
  vm.runInContext('show = (page) => {};', context);
  await vm.runInContext("pages.safeguards(__main, __records)", context); await settle();
  const buttons = () => context.__main.all().filter(n => n.tagName === "button" && !n.hidden);
  const labels = buttons().map(n => n.textContent);
  for (const b of buttons().filter(n => n.textContent === "Inspect it again…" || n.textContent === "Allow…")) {
    const yes = b.textContent === "Allow…" ? "Yes, allow it" : "Yes, inspect it";
    b.fire("click"); await settle();
    buttons().find(n => n.textContent === yes).fire("click"); await settle();
  }
  console.log(JSON.stringify({ labels, sent }));
})().catch(e => { console.error(e.stack); process.exit(1); });
""" % json.dumps(records), "package-rows")
    assert result["labels"].count("Inspect it again…") == 1 and result["labels"].count("Allow…") == 2, result
    assert sorted(result["sent"], key=json.dumps) == sorted([
        ["POST", "/api/hosts/ct1/net/web", {"op": "revoke", "no_inspect": ["registry.npmjs.org"], "confirm": True}],
        ["POST", "/api/hosts/ct1/approvals/1766-12-3", {"decision": "allow", "confirm": True}],
        ["POST", "/api/hosts/ct1/net/web", {"op": "allow", "allow_host": ["a.example"], "confirm": True}],
    ], key=json.dumps), result
    # the server takes each body as the page sends it
    logged_in.runner.answers[("approvals", "allow")] = (0, "allowed\n", "")
    for _, path, body in result["sent"]:
        status, out = logged_in("POST", path, body)
        assert status == 200, (path, out)
    assert ("ct1", ["approvals", "allow", "1766-12-3"]) in logged_in.runner.calls


# --- L8-1, L8-2: what approvals blocked says names the run and the real way to allow it -----------------------------

def test_what_approvals_blocked_says_names_the_run_and_the_package_guards_question(tmp_path, monkeypatch):
    from test_decide_approvals import ap, net  # noqa: F401  (the approvals module as its tests load it)
    entry = ap.blocked_entry("web-1", "relay", "GET https://r.example.org/", "t", "relay service refused", None,
                             "relay", "url-guard", guard=ap.guard_decision("relay", {"relay": {"host": "r.example.org"}}))
    why = ap.blocked_why(entry)
    assert "sandbox-ai approvals kinds web-1 relays@r.example.org=allow" in why and "RUN" not in why, why
    held = ap.blocked_entry("web-1", "rule", "GET https://codeload.github.com/acme/lib/zip/abc", "t", "not judged",
                            None, "not-judged", ap.PACKAGE_RULESET, question="1766-12-3")
    why = ap.blocked_why(held)
    assert "sandbox-ai approvals allow 1766-12-3" in why and "sandbox-ai packages says" not in why, why
    assert "sandbox-ai net allow web-1 --allow-host api.github.com" in why, why
    # keeping a decision says how the run takes it back by its own name
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    app = tmp_path / "app"
    app.mkdir()
    (app / ".sandbox-ai.json").write_text(json.dumps({"version": 1, "agent": "codex", "options": []}))
    net.launcher().trust_config(app / ".sandbox-ai.json")
    said = []
    ap.keep_decisions({"workspace": str(app), "agent": "codex", "run": "web-1"}, [("exfil", "allow-oob")], said.append)
    assert "sandbox-ai approvals kinds web-1 KEY=ask" in said[0] and "RUN" not in said[0], said


# --- L8-4, L8-5, L8-6: a list that could not be read says so, with Try again - never "none" --------------------------

GONE = {"__status": 502, "__code": "host-unreachable", "__params": {"host": "lab1"}, "__error": "lab1 did not answer"}


@NODE
def test_lists_that_could_not_be_read_say_so_and_are_read_again(tmp_path):
    result = run_driver(tmp_path, FAKE_DOM + r"""
const GONE = %s;
(async () => {
  const byId = (id) => document.getElementById(id);
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.page = "logs"; state.hosts = [{ name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }, { name: "lab1", kind: "ssh", ssh: "root@lab1", port: 22 }];', context);
  let down = true;
  answer = (method, path) => {
    if (down && (path === "/api/hosts/lab1/mcp" || path === "/api/hosts/ct1/install-items" || path === "/api/starts")) return GONE;
    if (path === "/api/hosts/lab1/mcp") return [{ name: "binwalk", kind: "catalog", catalog: "sandbox-ai-mcp" }];
    if (path === "/api/hosts/ct1/install-items") return { items: [{ kind: "toolchains", id: "go", name: "go", title: "Go" }] };
    if (path === "/api/starts") return { starts: [{ name: "a", agent: "claude" }, { name: "b", agent: "codex" }] };
    if (path === "/api/hosts/ct1/toolchains") return [];
    if (method === "GET") return path.includes("/limits/") ? {} : [];
    return {};
  };
  const result = {};
  vm.runInContext('resourcesCard(__main, { name: "web", id: "web-1", host: "ct1", state: "running", kind: "session", directory: "/d", keep: true })', context);
  await settle(); await settle();
  const card = byId("resources-card");
  const texts = () => card.all().map(n => n.textContent).join(" | ");
  result.card = texts();
  result.retries = card.all().filter(n => n.tagName === "button" && n.textContent === "Try again").length;
  down = false;
  for (const b of card.all().filter(n => n.tagName === "button" && n.textContent === "Try again")) { b.fire("click"); await settle(); }
  await settle();
  result.copy = byId("mcp-copy-server").children.map(o => o.textContent);
  result.tc = byId("tc-choice").all().filter(n => n.tagName === "option").map(o => o.textContent);
  down = true;
  context.__bridges = document.createElement("main");
  await vm.runInContext("pages.bridges(__bridges)", context); await settle();
  result.bridges = context.__bridges.all().map(n => n.textContent).join(" | ");
  const again = context.__bridges.all().find(n => n.tagName === "button" && n.textContent === "Try again");
  result.bridgeRetry = !!again;
  down = false;
  vm.runInContext('show = (page) => { globalThis.__shown = page; };', context);
  if (again) { again.fire("click"); await settle(); }
  result.shown = context.__shown || null;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
""" % json.dumps(GONE), "lists-unread")
    card = result["card"]
    assert "No other host has a server of its own." not in card and "its catalog offers none" not in card
    assert "lab1 did not answer" in card and result["retries"] >= 2, result["retries"]
    assert "binwalk (lab1)" in result["copy"] and "Go" in result["tc"], result
    assert "lab1 did not answer" in result["bridges"] and result["bridgeRetry"] and result["shown"] == "bridges", result


# --- L8-3: a filter that says nothing valid is that field's error, never the command's usage with Try again ---------

@pytest.mark.parametrize("field, value", [("time", "25:00"), ("size", "abc"), ("status", "abc"), ("kind", "x"),
                                          ("host", "!"), ("grep", "(")])
def test_a_wrong_connections_filter_is_that_fields_error(logged_in, field, value):
    body = {"project": "/p", field: value, **({"regex": True} if field == "grep" else {})}
    status, out = logged_in("POST", "/api/hosts/ct1/connections", body)
    assert status == 400 and out["code"] == "bad-filter" and out["params"]["field"] == field, out
    assert not any(args[:1] == ["logs"] for _, args in logged_in.runner.calls)  # (never ran there)
    status, _ = logged_in("POST", "/api/hosts/ct1/connections", {"project": "/p", "time": "10:15-11:00",
                                                                "size": "10k-2M", "status": "4xx"})
    assert status == 200


@NODE
def test_the_requests_card_marks_the_wrong_field_and_keeps_the_count_in_range(tmp_path):
    result = run_driver(tmp_path, FAKE_DOM + r"""
(async () => {
  const byId = (id) => document.getElementById(id);
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  answer = (method, path, body) => JSON.parse(body || "{}").size === "abc"
    ? { __status: 400, __code: "bad-filter", __params: { field: "size" }, __error: "size: 'abc' is no size range (10k-2M, 10k-, -2M, >10k, <2M)" }
    : { records: [], note: null };
  context.__main = document.createElement("main");
  context.__main.append(vm.runInContext('requestsCard("ct1", { project: "/p" }, () => true)', context));
  document.body.append(context.__main);
  byId("requests-size").value = "abc"; byId("requests-count").value = "500";
  const go = context.__main.all().find(n => n.tagName === "button" && n.textContent === "Show");
  go.fire("click"); await settle();
  const result = { sent: JSON.parse(calls.filter(c => c.method === "POST").pop().body), invalid: byId("requests-size").attributes["aria-invalid"] || null,
    text: context.__main.textContent, buttons: context.__main.all().filter(n => n.tagName === "button").map(n => n.textContent) };
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
""", "requests-field")
    assert result["sent"]["count"] == 200, result["sent"]
    assert result["invalid"] == "true" and "is no size range" in result["text"], result
    assert "Try again" not in result["buttons"], result["buttons"]


# --- C8-11: a host's own MCP server definition that stops a copy is given the folder there, then the copy goes on --

def test_a_copy_stopped_by_a_hosts_mcp_server_folder_gives_it_the_project_there_and_copies(tmp_path, monkeypatch):
    import test_session_state as ts
    from test_session_transfer_audit import FFUF
    Host, m = ts.Host, ts.m
    for name in ("XDG_STATE_HOME", "XDG_CONFIG_HOME", "XDG_RUNTIME_DIR"):
        monkeypatch.setenv(name, str(tmp_path / name.lower()))
    (tmp_path / "xdg_runtime_dir").mkdir()
    monkeypatch.setattr(m, "PROC", tmp_path / "proc")
    (tmp_path / "proc").mkdir()
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    monkeypatch.setattr(m, "check_start", lambda key, data: None)
    st = m.session_state()
    st._modules.clear()
    ts.make_session(tmp_path)

    class Refusing(Host):
        """Refuses the check with FFUF until mcp set gave the server a folder that is there."""
        given = False

        def run_stream(self, host, args, writer, timeout=7200, idle=600, on_event=None):
            self.imported = (0, '{"asked": [], "warnings": []}', "") if self.given else (1, "", FFUF)
            return super().run_stream(host, args, writer, timeout, idle, on_event)

        def run(self, host, args, timeout=120):
            if args[:2] == ["mcp", "set"]:
                self.calls.append(args)
                self.given = True
                return 0, "ffuf: set\n", ""
            return super().run(host, args, timeout)
    host, lines = Refusing(), []
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lines.append, fix=True) == 0, lines
    assert ["mcp", "set", "ffuf", "--mount", "/work=workspace"] in host.calls, host.calls
    # without --fix and nobody to ask: the refusal with the command for this machine, nothing changed there
    host, lines = Refusing(), []
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lines.append) == 1
    assert not host.given and "sandbox-ai hosts run ct1 -- mcp set ffuf --mount /work=workspace" in "\n".join(lines)


# --- user 2026-12-26: a command whose next step is a line to copy does it (asked once on a terminal) ------------------

@pytest.fixture
def terminal(monkeypatch):
    """A terminal that answers yes once; the commands the fix runs recorded, not run."""
    import subprocess
    ran, asked = [], []
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True, raising=False)
    monkeypatch.setattr(sys.stderr, "isatty", lambda: True, raising=False)
    monkeypatch.setattr("builtins.input", lambda: asked.append(1) or "y")

    class Ran:
        def __init__(self, argv, **kw):
            ran.append(argv[3:] if argv[:2] == [sys.executable, "-I"] else argv)

        def wait(self):
            return 0
    monkeypatch.setattr(subprocess, "Popen", Ran)
    return ran, asked


def test_presets_check_starts_the_preset_it_found_ready(terminal, tmp_path, monkeypatch):
    ran, asked = terminal
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    presets = load("presets")
    assert presets.main(["check", "time-capsule", "--agent", "claude", "--value", "question=why"]) == 0
    assert ran == [["claude", "--preset", "time-capsule", "--preset-value", "question=why"]] and asked == [1], ran


def test_team_start_attaches_to_the_lead_it_names(terminal):
    ran, _ = terminal
    team = load("team")
    team.talk_offered("crew-claude")
    assert ran == [["attach", "crew-claude"]], ran
