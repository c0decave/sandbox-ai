"""Dead-end audit round 4, the web interface (0.2.87): every refusal of the page carries a button that runs the fix
- in a terminal on the right host where it needs one - and then does the same again. Through the service's real
routes (FakeRunner answers as that host's sandbox-ai) and the page's own JS in node."""
import json
import shutil

import pytest

from test_web import FAKE_DOM, FakeRunner, logged_in, run_driver, w  # noqa: F401

NODE = pytest.mark.skipif(not shutil.which("node"), reason="needs node")


@pytest.fixture
def two_hosts(logged_in):
    hosts = w.module("hosts")
    hosts.save({name: hosts.check(name, {"ssh": f"root@192.0.2.{n}"}) for n, name in ((10, "ct1"), (11, "ct2"))})
    return logged_in


# --- V1: a new start on a host without Podman: the plan's tool:NAME entry is fixed from the page -----------------

def tool_plan(ident, command):
    return {"fixes": [{"id": ident, "kind": "tool", "missing": "podman is not installed on this host",
                       "title": "install it", "commands": [command], "command": " ".join(command),
                       "verdict": "manual", "why": "it needs root", "needed": True}],
            "questions": "all", "mode": "medium"}


@pytest.mark.parametrize("ident, command", [
    ("tool:podman", ["sudo", "apt", "install", "-y", "podman"]),
    ("tool:podman,catatonit", ["sudo", "dnf", "install", "-y", "podman", "catatonit"]),
    ("tool:podman", ["brew", "install", "podman"]),
])
def test_a_missing_host_tool_of_the_plan_runs_in_a_terminal_of_that_host(two_hosts, monkeypatch, ident, command):
    monkeypatch.setattr(w, "FIXES_SEEN", {})
    two_hosts.runner.answers[("claude",)] = (0, json.dumps(tool_plan(ident, command)), "")
    status, out = two_hosts("POST", "/api/hosts/ct1/fix-plan", {"agent": "claude", "workspace": "/w", "options": []})
    assert status == 200 and out["fixes"][0]["id"] == ident and out["fixes"][0]["needed"], out
    host, argv = w.terminal_command({"host": "ct1", "kind": "fix-root", "id": ident})
    assert host == "ct1" and argv[0] == "ssh" and " ".join(command) in argv[-1], argv
    with pytest.raises(w.Refused):  # (another host got no such plan: nothing of the page's runs there)
        w.terminal_command({"host": "ct2", "kind": "fix-root", "id": ident})


TOOL_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = { again: 0 };
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  const opened = [];
  context.__opened = opened;
  // (the terminal ends at once: its fix was run)
  vm.runInContext('openTerminal = (params, title, then) => { globalThis.__opened.push(params); if (then) then(); };', context);
  answer = () => (__PLAN__);
  const box = document.createElement("div");
  context.__box = box;
  context.__again = () => { result.again += 1; };
  const answered = vm.runInContext('askFixPlan(__box, "ct1", { agent: "claude", name: "", workspace: "/w", options: "[]" }, __again)', context);
  await settle();
  result.text = box.textContent;
  result.buttons = box.all().filter(n => n.tagName === "button" && !n.hidden).map(n => n.textContent);
  box.all().find(n => n.tagName === "button" && n.textContent === "Run it in a terminal").fire("click");
  await settle();
  result.opened = opened;
  result.left = box.textContent;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
@pytest.mark.parametrize("ident, command", [("tool:podman", "sudo apt install -y podman"),
                                            ("tool:podman,catatonit", "sudo pacman -S --noconfirm podman catatonit"),
                                            ("tool:podman", "brew install podman")])
def test_the_page_offers_the_tool_of_the_plan_and_asks_the_start_again(tmp_path, ident, command):
    plan = tool_plan(ident, command.split())
    for item in plan["fixes"]:
        del item["commands"]  # (the service never sends them)
    result = run_driver(tmp_path, TOOL_DRIVER.replace("__PLAN__", json.dumps(plan)), "tool-plan")
    assert "podman is not installed on this host" in result["text"], result
    assert "Run it in a terminal" in result["buttons"], result
    assert result["opened"] == [{"host": "ct1", "kind": "fix-root", "id": ident}], result
    assert result["again"] == 1 and result["left"] == "", "the plan is read again and the start goes on by itself"


# --- V2: To host… to a host that does not answer: its key, its trust, the install or a retry in the refusal -------

SSH_SAID = {
    "host-unreachable": (255, "ssh: connect to host 192.0.2.11 port 22: Connection refused"),
    "key-refused": (255, "root@192.0.2.11: Permission denied (publickey,password)."),
    "host-key-changed": (255, "@@@@@@@@@@@\n  @    WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED!     @\n"
                              "  Host key verification failed."),
    "not-installed": (127, "bash: line 1: sandbox-ai: command not found"),
}


@pytest.mark.parametrize("code", sorted(SSH_SAID))
@pytest.mark.parametrize("route", ["transfer", "transfer-plan"])
def test_a_transfer_to_a_host_that_does_not_answer_names_why_with_the_target(two_hosts, code, route):
    status, said = SSH_SAID[code]
    lines = "\n".join(f"  {line.strip()}" for line in said.splitlines())
    two_hosts.runner.answers[("session", "copy")] = (
        1, "", f"sandbox-ai session copy: ct2 was not reached over SSH (exit status {status}): nothing was copied\n"
               f"{lines}\n  check the connection: sandbox-ai hosts test ct2\n")
    status, out = two_hosts("POST", f"/api/hosts/ct1/starts/web/{route}", {"to": "ct2", "confirm": True})
    assert status == 502 and out.get("code") == code and out["params"]["host"] == "ct2", out
    assert "sandbox-ai hosts test" not in out["error"], "no command to copy: the fix is offered where it is shown"


def test_a_source_host_that_was_not_reached_is_named_as_the_one_to_fix(two_hosts):
    two_hosts.runner.answers[("session", "copy")] = (
        1, "", "sandbox-ai session copy: web could not be exported on ct1 (it was not reached):\n"
               "  root@192.0.2.10: Permission denied (publickey,password).\n")
    status, out = two_hosts("POST", "/api/hosts/ct1/starts/web/transfer", {"to": "ct2", "confirm": True})
    assert status == 502 and out.get("code") == "key-refused" and out["params"]["host"] == "ct1", out
    # (a host the request does not name is never the one a button acts on)
    two_hosts.runner.answers[("session", "copy")] = (
        1, "", "sandbox-ai session copy: other was not reached over SSH (exit status 255): nothing was copied\n")
    status, out = two_hosts("POST", "/api/hosts/ct1/starts/web/transfer", {"to": "ct2", "confirm": True})
    assert status == 502 and out.get("code") == "command-failed", out
    two_hosts.runner.answers[("session", "copy")] = (
        1, "", "sandbox-ai session copy: ct2 did not answer the check within 180 s: nothing was copied\n")
    status, out = two_hosts("POST", "/api/hosts/ct1/starts/web/transfer", {"to": "ct2", "confirm": True})
    assert status == 502 and out.get("code") == "timeout" and out["params"]["host"] == "ct2", out


TRANSFER_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh" }, { name: "ct2", kind: "ssh" }, { name: "local", kind: "local" }];', context);
  const sent = [];
  let failing = "__CODE__";
  answer = (method, path, body) => {
    sent.push([method, path.replace("/api/hosts/", "")]);
    if (path.endsWith("/transfer-plan") || path.endsWith("/transfer")) {
      if (failing) return { __status: 502, __error: "ct2: " + failing, __code: failing, __params: { host: "ct2" } };
      return path.endsWith("/transfer") ? { output: "copied" } : { folders: [] };
    }
    if (path.endsWith("/ct2/ssh-key") && method === "GET") return { identity: "/k", locked: false };
    if (path.endsWith("/ct2/ssh-key") && method === "POST") { failing = ""; return { ok: true }; }
    if (path.endsWith("/ct2/host-key") && method === "GET") return { known: false, old: [{ type: "ed25519", fingerprint: "SHA256:old" }], new: [{ type: "ed25519", fingerprint: "SHA256:new" }] };
    if (path.endsWith("/ct2/host-key") && method === "POST") { failing = ""; return { ok: true }; }
    if (path.endsWith("/ct2/install")) { failing = ""; return { after: "0.2.87" }; }
    return { __status: 404 };
  };
  const main = vm.runInContext('el("div", {})', context);
  document.body.append(main);
  const card = vm.runInContext('transferCard', context)(main, { name: "web", host: "ct1", state: "running" });
  await settle();
  const buttons = () => card.all().filter(n => n.tagName === "button" && !n.hidden).map(n => n.textContent);
  const click = async (label) => { const b = card.all().find(n => n.tagName === "button" && n.textContent === label && !n.hidden); if (!b) throw new Error("no " + label + ": " + buttons().join(" | ")); b.fire("click"); await settle(); };
  result.planOffer = buttons();
  // the plan's refusal: its fix, then the plan again by itself
  const first = { "host-unreachable": "Try again", "timeout": "Try again", "key-refused": "Set up the key login…", "host-key-changed": "Look at the new key…", "not-installed": "Install sandbox-ai on ct2" }[failing];
  if (failing === "host-unreachable" || failing === "timeout") failing = "";
  await click(first);
  if (first === "Set up the key login…") { card.all().find(n => n.tagName === "input" && /^ssh-offer-/.test(n.id || "")).value = "pw"; await click("Go on"); }
  if (first === "Look at the new key…") await click("Trust this key");
  result.sent = sent;
  result.after = card.textContent;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
@pytest.mark.parametrize("code, offer", [("host-unreachable", "Try again"), ("timeout", "Try again"),
                                         ("key-refused", "Set up the key login…"),
                                         ("host-key-changed", "Look at the new key…"),
                                         ("not-installed", "Install sandbox-ai on ct2")])
def test_the_card_offers_the_fix_of_the_target_and_plans_again(tmp_path, code, offer):
    result = run_driver(tmp_path, TRANSFER_DRIVER.replace("__CODE__", code), "transfer-ssh")
    assert offer in result["planOffer"], result
    plans = [path for method, path in result["sent"] if path.endswith("/transfer-plan")]
    assert len(plans) == 2, "the plan is asked again by itself once the fix is done"
    assert "It names no folder of its host." in result["after"], result


# --- V3: MCP Check: a row whose reason names the build gets its Build button ---------------------------------------

MCP_FIX_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1";', context);
  const opened = [];
  context.__opened = opened;
  let again = 0;
  context.__again = () => { again += 1; };
  vm.runInContext('openTerminal = (params, title, then) => { globalThis.__opened.push(params); if (then) then(); };', context);
  const row = { server: "demo", ok: false, reason: "MCP server demo: it runs in the image of codex (localhost/codex-sandbox:latest), which is not built here: sandbox-ai build codex", fix: "see the server's log: sandbox-ai mcp show demo", fixes: [] };
  context.__row = row;
  const nodes = vm.runInContext('mcpFix(__row.fix, "ct1", __again, __row.reason)', context);
  const box = document.createElement("div"); box.append(...nodes);
  result.buttons = box.all().filter(n => n.tagName === "button").map(n => n.textContent);
  box.all().find(n => n.tagName === "button" && n.textContent === "Build it").fire("click");
  await settle();
  result.opened = opened; result.again = again;
  result.plain = vm.runInContext('mcpFix("see the log", "ct1", null, "it crashed").length', context);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_a_failed_check_whose_reason_names_the_build_is_built_from_its_row(tmp_path):
    result = run_driver(tmp_path, MCP_FIX_DRIVER, "mcp-fix")
    assert result["buttons"] == ["Build it"], result
    assert result["opened"] == [{"kind": "build", "host": "ct1", "target": "codex"}], result
    assert result["again"] == 1 and result["plain"] == 1, result


# --- V5: a resume whose kept folder overlaps: Resume without it, right there --------------------------------------

OVERLAP = "Session failed to start: Workspaces must not overlap: /home/u/ws and /tmp\n"


@pytest.mark.parametrize("route, body", [("resume", {}), ("fix-plan", {})])
def test_a_resume_with_an_overlapping_kept_folder_names_both_folders(two_hosts, route, body):
    two_hosts.runner.answers[("resume",)] = (1, "", OVERLAP)
    status, out = two_hosts("POST", f"/api/hosts/ct1/starts/web/{route}", body)
    assert status == 502 and out.get("code") == "folders-overlap", out
    assert out["params"]["first"] == "/home/u/ws" and out["params"]["second"] == "/tmp", out
    assert out["params"]["name"] == "web" and out["params"]["host"] == "ct1", out


OVERLAP_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh" }]; state.startsCache = { ct1: [{ name: "web", host: "ct1", workspace: "/home/u/ws", state: "stopped" }] };', context);
  const sent = [];
  let overlapping = true;
  answer = (method, path, body) => {
    sent.push([path.replace("/api/hosts/ct1/", ""), JSON.parse(body || "{}")]);
    if (path.endsWith("/workspaces/web/remove")) { overlapping = false; return { output: "" }; }
    if (path.endsWith("/starts/web/resume")) return overlapping ? { __status: 502, __error: "Workspaces must not overlap: /home/u/ws and /tmp", __code: "folders-overlap", __params: { host: "ct1", name: "web", first: "/home/u/ws", second: "/tmp" } } : { output: "resumed" };
    return { __status: 404 };
  };
  let caught = null;
  try { await vm.runInContext('api("POST", hostPath("/starts/web/resume", "ct1"), {})', context); } catch (e) { caught = e; }
  context.__e = caught;
  const box = vm.runInContext('errorNotice(__e)', context);
  document.body.append(box);
  result.text = box.textContent;
  result.buttons = box.all().filter(n => n.tagName === "button").map(n => n.textContent);
  box.all().find(n => n.tagName === "button").fire("click");
  await settle();
  result.sent = sent;
  result.after = box.textContent;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_the_page_drops_the_kept_folder_and_resumes_again(tmp_path):
    result = run_driver(tmp_path, OVERLAP_DRIVER, "overlap")
    assert result["buttons"] == ["Resume without /tmp"], "never the session's own workspace"
    assert result["sent"][:3] == [["starts/web/resume", {}], ["workspaces/web/remove", {"workspace": "/tmp"}],
                              ["starts/web/resume", {}]], result


# --- V6: an import whose name is taken: in the page's words, with Replace -----------------------------------------

def test_an_import_with_a_taken_name_or_a_folder_that_is_not_there_is_coded(two_hosts):
    two_hosts.runner.answers[("session", "import")] = (
        1, "", "sandbox-ai session import: there is a session web here already: choose another name (--as NAME) or "
               "replace it (--replace: it is deleted first)\n")
    status, out = two_hosts("POST", "/api/hosts/ct1/session-import", {"path": "/home/u/web.tar.gz", "check": True})
    assert status == 409 and out.get("code") == "session-taken", out
    assert out["params"] == {"host": "ct1", "name": "web"} and "--as" not in out["error"], out
    two_hosts.runner.answers[("session", "import")] = (
        1, "", "sandbox-ai session import: its workspace /srv/proj is not on this machine: say where it lies here "
               "(--map LOCAL=REMOTE), or take its files along (export --with-workspace)\n")
    status, out = two_hosts("POST", "/api/hosts/ct1/session-import", {"path": "/home/u/web.tar.gz", "check": True})
    assert status == 409 and out.get("code") == "folder-not-there", out
    assert out["params"] == {"host": "ct1", "path": "/srv/proj"} and "--map" not in out["error"], out


IMPORT_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  const sent = [];
  answer = (method, path, body) => {
    const b = JSON.parse(body || "{}");
    sent.push(b);
    if (!b.replace) return { __status: 409, __error: "ct1 has a session web already", __code: "session-taken", __params: { host: "ct1", name: "web" } };
    if (!b.map.length) return { __status: 409, __error: "/srv/proj is not on ct1", __code: "folder-not-there", __params: { host: "ct1", path: "/srv/proj" } };
    return { name: "web", asked: [], approvals: [] };
  };
  const main = vm.runInContext('el("div", {})', context);
  document.body.append(main);
  vm.runInContext('sessionImportCard', context)(main, "ct1");
  const card = document.getElementById("session-import-card");
  document.getElementById("session-import-path").value = "/home/u/web.tar.gz";
  document.getElementById("session-import-maps").value = "";  // (the fake textarea has no value of its own)
  document.getElementById("session-import-as").value = "";
  const buttons = () => card.all().filter(n => n.tagName === "button" && !n.hidden).map(n => n.textContent);
  const click = async (label) => { const b = card.all().find(n => n.tagName === "button" && n.textContent === label && !n.hidden); if (!b) throw new Error("no " + label + ": " + buttons().join(" | ")); b.fire("click"); await settle(); };
  await click("Check");
  result.taken = card.textContent.includes("ct1 has a session web already: replace it, or give this one another name there.");
  await click("Replace it on ct1");
  result.replaceTicked = document.getElementById("session-import-replace").checked;
  result.folder = card.textContent.includes("/srv/proj");
  const place = card.all().find(n => n.tagName === "input" && n.id === "session-import-place");
  place.value = "/home/u/proj";
  await click("Use this folder");
  result.sent = sent;
  result.maps = document.getElementById("session-import-maps").value;
  result.buttons = buttons();
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_the_import_card_replaces_or_maps_right_there_and_checks_again(tmp_path):
    result = run_driver(tmp_path, IMPORT_DRIVER, "import-taken")
    assert result["taken"] and result["replaceTicked"] and result["folder"], result
    assert [(b["replace"], b["map"]) for b in result["sent"]] == [
        (False, []), (True, []), (True, [["/srv/proj", "/home/u/proj"]])], result
    assert result["maps"] == "/srv/proj=/home/u/proj" and "Import" in result["buttons"], result


# --- V7: a route of a running sandbox for a start that is stopped: Resume it, then the same again -----------------

@pytest.mark.parametrize("method, path, body, words, said", [
    ("POST", "/api/hosts/ct1/mode/web", {"mode": "high", "confirm": True}, ("mode",),
     "sandbox-ai mode: web is stopped: start it again first: sandbox-ai resume web"),
    ("GET", "/api/hosts/ct1/net/web", None, ("net",),
     "sandbox-ai net: web is stopped: what was allowed during its run ended with it; start it again with: "
     "sandbox-ai resume web"),
    ("GET", "/api/hosts/ct1/workspaces/web", None, ("workspace",),
     "sandbox-ai workspace: web is stopped: its workspaces are listed while it runs; it starts again with: "
     "sandbox-ai resume web"),
    ("POST", "/api/hosts/ct1/limits/web", {"memory": "2g", "confirm": True}, ("limits",),
     "sandbox-ai limits: web is stopped: start it first (sandbox-ai resume web), then: sandbox-ai limits web "
     "--memory|--cpus|--pids ..."),
])
def test_a_stopped_start_is_said_with_its_resume_as_a_code(two_hosts, method, path, body, words, said):
    two_hosts.runner.answers[words] = (1, "", said + "\n")
    status, out = two_hosts(method, path, body)
    assert status == 409 and out.get("code") == "start-stopped", out
    assert out["params"]["host"] == "ct1" and out["params"]["name"] == "web", out
    assert "sandbox-ai resume" not in out["error"], "no command to type: the page resumes it"


STOPPED_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  const sent = [];
  let running = false;
  answer = (method, path, body) => {
    sent.push(path.replace("/api/hosts/ct1/", ""));
    if (path.endsWith("/starts/web/fix-plan")) return { fixes: [], questions: "all" };
    if (path.endsWith("/starts/web/resume")) { running = true; return { output: "" }; }
    if (path.endsWith("/mode/web")) return running ? { mode: "high" } : { __status: 409, __error: "web is stopped", __code: "start-stopped", __params: { host: "ct1", name: "web" } };
    return { __status: 404 };
  };
  let caught = null;
  try { await vm.runInContext('api("POST", hostPath("/mode/web", "ct1"), { mode: "high" })', context); } catch (e) { caught = e; }
  context.__e = caught;
  const box = vm.runInContext('errorNotice(__e)', context);
  document.body.append(box);
  result.text = box.textContent;
  box.all().find(n => n.tagName === "button" && n.textContent === "Resume web and go on").fire("click");
  await settle();
  result.sent = sent;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_the_page_resumes_the_stopped_start_and_sends_the_same_again(tmp_path):
    result = run_driver(tmp_path, STOPPED_DRIVER, "stopped")
    assert result["text"].startswith("web on ct1 is stopped."), result
    assert result["sent"][:4] == ["mode/web", "starts/web/fix-plan", "starts/web/resume", "mode/web"], result


# -- xfer review 3, O2: a transfer is one request that can take minutes - the card says what runs and for how long ----

WAITING_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh" }, { name: "ct2", kind: "ssh" }];', context);
  const ticks = [];
  context.setInterval = (f) => { ticks.push(f); return 7; };
  let release = null;
  answer = (method, path) => {
    if (path.endsWith("/transfer")) return new Promise(resolve => { release = () => resolve({ output: "copied" }); });
    return { folders: [] };
  };
  const main = vm.runInContext('el("div", {})', context);
  document.body.append(main);
  const card = vm.runInContext('transferCard', context)(main, { name: "web", host: "ct1", state: "running" });
  await settle();
  const click = async (label) => { const b = card.all().find(n => n.tagName === "button" && n.textContent === label && !n.hidden); if (!b) throw new Error("no " + label); b.fire("click"); await settle(); };
  document.getElementById("transfer-target").value = "ct2";
  await click("Copy"); await click("Yes, copy");
  result.started = card.textContent.includes("Copying web to ct2…");
  vm.runInContext("__now += 75000", context);
  ticks.forEach(f => f());
  result.later = card.textContent.includes("Copying web to ct2… 1 min 15 s");
  release(); await settle();
  result.done = card.textContent.includes("copied") && !card.textContent.includes("Copying web to ct2…");
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_a_transfer_that_takes_long_says_what_runs_and_for_how_long(tmp_path):
    assert run_driver(tmp_path, WAITING_DRIVER, "waiting") == {"started": True, "later": True, "done": True}
