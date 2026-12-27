"""The web interface and the dead ends of the live audit r6 (a real host): a folder a running sandbox cannot take
(G5: the restart, as a button), a host whose key changed met outside the Hosts page (G6: the Sessions page and the
New-start form offer the look at the new key, never "no presets yet / Update now"), kits and MCP servers for a
stopped session (G11: the resume, as a button), the Images page that follows its host (G8). Through the service's
real routes (FakeRunner answers as that host's sandbox-ai) and the page's own JS."""
import json
from pathlib import Path
import re
import shutil

import pytest

from test_web import FAKE_DOM, FakeRunner, logged_in, run_driver, w  # noqa: F401
from test_web_dead_ends_r2 import CHANGED

ROOT = Path(__file__).resolve().parents[1]
NODE = pytest.mark.skipif(not shutil.which("node"), reason="needs node")
APP = (ROOT / "sandbox" / "web" / "app.js").read_text()


@pytest.fixture
def two_hosts(logged_in):
    hosts = w.module("hosts")
    hosts.save({name: hosts.check(name, {"ssh": f"root@192.0.2.{n}"}) for n, name in ((10, "ct1"), (11, "ct2"))})
    return logged_in


# --- G5: a folder for a running sandbox that only a restart takes ---------------------------------------------------

RESTART = {"ok": False, "code": "restart", "resume": None,
           "error": "a running sandbox of this machine takes no new folder (podman machine): restart the session "
                    "with it instead (sandbox-ai resume web --restart --workspace /srv/other)",
           "restart": ["resume", "web", "--restart", "--workspace", "/srv/other"]}


def test_a_folder_only_a_restart_takes_is_answered_with_the_restart(two_hosts):
    two_hosts.runner.answers[("workspace", "add")] = (1, json.dumps(RESTART) + "\n", "sandbox-ai workspace: ...\n")
    status, out = two_hosts("POST", "/api/hosts/ct1/workspaces/web", {"path": "/srv/other", "read_only": True})
    assert status == 200 and out["ok"] is False and out["code"] == "restart", out
    assert out["restart"] == RESTART["restart"], out
    assert "sandbox-ai resume" not in out["error"], "no command to type: the page restarts it"
    assert two_hosts.runner.calls[-1][1][-1] == "--json"


def test_a_folder_that_was_added_is_said_as_before(two_hosts):
    two_hosts.runner.answers[("workspace", "add")] = (0, "added /srv/other at /workspaces/other\n", "")
    status, out = two_hosts("POST", "/api/hosts/ct1/workspaces/web", {"path": "/srv/other", "read_only": True})
    assert status == 200 and out == {"output": "added /srv/other at /workspaces/other"}, out


def test_the_pages_add_workspace_offers_what_the_refusal_names():
    """(the card's own code: a refusal with its restart is never shown as done, and its buttons are liveFixes')"""
    body = APP[APP.index("const addWorkspace = "):APP.index("const wsButtons = ")]
    assert "r.ok === false" in body and "liveFixes(r" in body, body
    assert body.index("r.ok === false") < body.index("doneToast("), "asked before anything is said as done"


# --- G11: kits and MCP servers for a session that is stopped --------------------------------------------------------

@pytest.mark.parametrize("path, body, words, said", [
    ("/api/hosts/ct1/starts/web/mcp-live", {"server": "demo", "confirm": True}, ("mcp", "attach"),
     "web does not run (stopped): --live is for a running sandbox; without it the server is attached for its next "
     "start"),
    ("/api/hosts/ct1/starts/web/kits-live", {"kit": "demo", "confirm": True}, ("kits", "attach"),
     "web does not run (stopped): attach is for a running sandbox; a kit for its next start: sandbox-ai resume web "
     "--kit demo"),
    ("/api/hosts/ct1/starts/web/kits-live", {"plugin": "demo@market", "confirm": True}, ("plugins", "attach"),
     "web does not run (stopped): attach is for a running sandbox"),
])
@pytest.mark.parametrize("status", [0, 1])
def test_a_live_kit_or_server_for_a_stopped_start_is_start_stopped(two_hosts, path, body, words, said, status):
    """The host's sandbox-ai answers --json with {"ok": false, "code": "refused"}: that is no answer of the page's
    (it read as done), it is the refusal the page resumes from."""
    refused = {"ok": False, "code": "refused", "error": said, "restart": None, "resume": None}
    two_hosts.runner.answers[words] = (status, json.dumps(refused) + "\n", f"sandbox-ai {words[0]}: {said}\n")
    got, out = two_hosts("POST", path, body)
    assert got == 409 and out.get("code") == "start-stopped", out
    assert out["params"]["host"] == "ct1" and out["params"]["name"] == "web", out
    assert "sandbox-ai resume" not in out["error"], out


def test_a_live_kit_or_server_another_refusal_is_a_refusal(two_hosts):
    refused = {"ok": False, "code": "refused", "error": "no kit named demo", "restart": None, "resume": None}
    two_hosts.runner.answers[("kits", "attach")] = (1, json.dumps(refused) + "\n", "sandbox-ai kits: no kit named demo\n")
    got, out = two_hosts("POST", "/api/hosts/ct1/starts/web/kits-live", {"kit": "demo", "confirm": True})
    assert got >= 400 and "no kit named demo" in out["error"], out


def test_a_live_kit_or_server_that_was_given_is_its_answer(two_hosts):
    given = {"ok": True, "message": "given", "reload": "none"}
    two_hosts.runner.answers[("kits", "attach")] = (0, json.dumps(given) + "\n", "")
    got, out = two_hosts("POST", "/api/hosts/ct1/starts/web/kits-live", {"kit": "demo", "confirm": True})
    assert got == 200 and out == given, out


# --- G6: a host whose key changed, met outside the Hosts page -------------------------------------------------------

def changed_on(host):
    def runner(name, args, timeout=120, input=None):
        return (255, "", CHANGED) if name == host else (0, "[]", "")
    return runner


def test_every_hosts_list_names_the_problem_of_a_host_as_a_code(two_hosts):
    two_hosts.svc.api.runner = changed_on("ct1")
    status, out = two_hosts("GET", "/api/starts")
    assert status == 200 and "ct1" in out["errors"] and "ct2" not in out["errors"], out
    assert out["problems"] == {"ct1": "host-key-changed"}, out
    assert "@@@" not in out["errors"]["ct1"] and "ssh-keygen" not in out["errors"]["ct1"], out


STARTS_DRIVER = FAKE_DOM + r"""
const btn = (text) => body.all().find(n => n.tagName === "button" && n.textContent === text && !n.hidden);
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.hosts = [{ name: "local", kind: "local" }, { name: "ct1", kind: "ssh", ssh: "admin@192.0.2.10" }];', context);
  vm.runInContext('state.page = "starts"; state.startsHost = "__VIEW__";', context);
  let trusted = false, lists = 0;
  const changed = { __status: 502, __error: "the SSH host key of ct1 changed", __code: "host-key-changed", __params: { host: "ct1" } };
  answer = (method, path, body) => {
    if (path === "/api/hosts/ct1/host-key" && method === "GET") return { name: "ct1", host: "192.0.2.10", old: [{ type: "ED25519", fingerprint: "SHA256:old" }], new: [{ type: "ED25519", fingerprint: "SHA256:new" }], known: false };
    if (path === "/api/hosts/ct1/host-key") { trusted = true; return { name: "ct1", trusted: ["SHA256:new"] }; }
    if (path === "/api/starts" || path === "/api/starts/all") { lists++; return trusted ? { starts: [], errors: {}, seen: {}, age: {}, asking: [] } : { starts: [], errors: { ct1: "the SSH host key of ct1 changed" }, problems: { ct1: "host-key-changed" }, seen: {}, age: {}, asking: [] }; }
    if (path.startsWith("/api/hosts/ct1/")) { if (path.endsWith("/starts")) lists++; return trusted ? [] : changed; }
    return [];
  };
  await vm.runInContext("pages.starts(__main)", context); await settle();
  result.first = main.textContent;
  result.look = body.all().filter(n => n.tagName === "button" && n.textContent === "Look at the new key…" && !n.hidden).length;
  result.update = body.all().filter(n => n.tagName === "button" && /^Update /.test(n.textContent) && !n.hidden).length;
  const look = btn("Look at the new key…");
  if (look) {
    look.fire("click"); await settle();
    // (the page's poll meanwhile: what the human opened stays open)
    await vm.runInContext("refreshStarts(__main, true)", context); await settle();
    result.kept = main.textContent.includes("SHA256:new") && Boolean(btn("Trust this key"));
    const before = lists;
    if (btn("Trust this key")) { btn("Trust this key").fire("click"); await settle(); }
    result.trusted = trusted; result.again = lists > before;
    result.after = main.textContent;
  }
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
@pytest.mark.parametrize("view", ["ct1", "all"])
def test_the_sessions_page_and_the_form_offer_the_look_at_a_changed_key(tmp_path, view):
    result = run_driver(tmp_path, STARTS_DRIVER.replace("__VIEW__", view), f"changed-key-{view}")
    assert result["look"] >= 1, result["first"]
    assert "has no presets yet" not in result["first"] and result["update"] == 0, result["first"]
    assert result["kept"], "a poll never closes the review the human opened"
    assert result["trusted"] and result["again"], result
    assert "changed" not in result["after"] or "is trusted" in result["after"], result["after"]


def test_what_a_host_refused_reaches_the_sessions_page_with_its_fix():
    body = APP[APP.index("function applyStarts("):APP.index("function startsPath(")]
    assert "errorNotice(" in body, "the fix of a refusal is offered where it is shown"


# --- G8: the Images page follows its host by itself -----------------------------------------------------------------

IMAGES_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "__HOST__"; state.hosts = [{ name: "local", kind: "local" }, { name: "ct1", kind: "ssh", ssh: "admin@192.0.2.10" }]; state.page = "images";', context);
  let built = true, asked = 0;
  const image = () => ({ target: "hermes", status: built ? "current" : "not-built", agent_version: built ? "0.23.6" : "", created: built ? "2026-01-02T01:21:10" : "", extended: true });
  answer = (method, path) => {
    if (path.endsWith("/images")) { asked++; return [image()]; }
    if (path.endsWith("/demo-device")) return { ok: false, output: "" };
    return [];
  };
  await vm.runInContext("pages.images(__main)", context); await settle();
  const tableOf = () => main.all().find(n => n.tagName === "table");
  const tick = async (ago) => { vm.runInContext(`imagesView.at = Date.now() - ${ago}; tickImages();`, context); await settle(); };
  result.first = tableOf().textContent;
  const table = tableOf(), before = asked;
  // not yet due: nothing is asked
  await tick(__EARLY__); result.early = asked - before;
  // due, and nothing changed: asked, and the table is the same node (nothing flickers)
  await tick(__DUE__); result.due = asked - before; result.same = tableOf() === table;
  // the image was removed on the host: the page says so by itself
  built = false;
  await tick(__DUE__); result.after = tableOf().textContent; result.redrawn = tableOf() !== table;
  // a question open in a row is never drawn over
  const remove = main.all().find(n => n.tagName === "button" && /^Remove/.test(n.textContent));
  remove.fire("click"); await settle();
  built = true;
  await tick(__DUE__); result.asking = main.textContent.includes("Yes, remove it") && tableOf().textContent.includes("not built");
  // a page in the background asks nothing; shown again, it reads at once
  document.hidden = true; const hiddenAt = asked;
  await tick(__DUE__); result.hidden = asked - hiddenAt;
  document.hidden = false;
  for (const f of (document.listeners && document.listeners.visibilitychange) || []) f();
  await settle(); result.shown = asked - hiddenAt;
  // another page: nothing is asked for this one
  vm.runInContext('state.page = "hosts";', context); const leftAt = asked;
  await tick(__DUE__); result.left = asked - leftAt;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
@pytest.mark.parametrize("host, early, due", [("local", 50_000, 61_000), ("ct1", 290_000, 301_000)])
def test_the_images_page_reads_its_host_again_by_itself(tmp_path, host, early, due):
    source = IMAGES_DRIVER.replace("__HOST__", host).replace("__EARLY__", str(early)).replace("__DUE__", str(due))
    result = run_driver(tmp_path, source, f"images-{host}")
    assert "current" in result["first"] and "0.23.6" in result["first"], result
    assert result["early"] == 0, "not before its time (60 s this machine, 300 s another host)"
    assert result["due"] == 1 and result["same"], "asked when due; what did not change is not drawn again"
    assert result["redrawn"] and "not built" in result["after"] and "0.23.6" not in result["after"], result
    assert result["asking"], "a question open in a row stays"
    assert result["hidden"] == 0 and result["shown"] == 1, result
    assert result["left"] == 0, result
