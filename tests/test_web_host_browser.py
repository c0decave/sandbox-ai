"""The web interface's chooser of a path on a host (0.2.90, user 2026-12-28: "Ordner hinzufügen -> anderer Host ->
warum gibt es da keinen Dateibrowser für den Remote-Host? bitte einbauen. auch an anderen Stellen wo es fehlt"):
POST /api/hosts/HOST/folder-browse runs `sandbox-ai folder browse --json` on that host (its answer is data: names
checked, kinds known, bounded; a host whose sandbox-ai is older lists its folders through `session import --place`),
POST .../folder-make makes one folder there (`folder create`); the page's hostBrowser lists, goes up, shows hidden
names on request, makes a folder, takes a folder of another host as sshfs://, and says a host that does not answer
with its fix. The Add workspace form uses it; what the run has already is never put back into its path field, and
the list of what it has scrolls."""
import json
import shutil

import pytest

from test_web import FAKE_DOM, logged_in, run_driver, w  # noqa: F401

NODE = pytest.mark.skipif(not shutil.which("node"), reason="needs node")

LISTING = {"path": "/home/u", "home": "/home/u", "parent": "/home", "more": False, "hidden": 1, "problem": None,
           "entries": [{"name": "src", "kind": "dir", "size": None},
                       {"name": "code", "kind": "link", "size": None, "target": "/srv/code", "to_dir": True},
                       {"name": "notes.txt", "kind": "file", "size": 3}]}


@pytest.fixture
def box(logged_in):
    hosts = w.module("hosts")
    hosts.save({"ct1": hosts.check("ct1", {"ssh": "root@192.0.2.10"})})
    logged_in.runner.answers[("folder", "browse")] = (0, json.dumps(LISTING), "")
    logged_in.runner.answers[("folder", "create")] = (0, "", "")
    return logged_in


def ran(call, word):
    return [c for c in call.runner.calls if c[1][:1] == [word]]


def test_a_hosts_folder_is_listed_there_and_its_answer_checked(box):
    status, out = box("POST", "/api/hosts/ct1/folder-browse", {})
    assert status == 200 and out["path"] == "/home/u" and [e["name"] for e in out["entries"]] == ["src", "code", "notes.txt"]
    assert ran(box, "folder") == [("ct1", ["folder", "browse", "--json"])], "no path: that host's user's HOME"
    box.runner.calls.clear()
    status, out = box("POST", "/api/hosts/ct1/folder-browse", {"path": "/srv/x y", "files": True, "hidden": True})
    assert status == 200 and ran(box, "folder") == [("ct1", ["folder", "browse", "--json", "--files", "--hidden",
                                                              "--", "/srv/x y"])]
    for bad in ({"path": "relative"}, {"path": "/a/../b"}, {"path": 7}, {"path": "/a\nb"}):
        status, out = box("POST", "/api/hosts/ct1/folder-browse", bad)
        assert status == 400, (bad, out)
    # what the host answers is data: names that are no single name are dropped, kinds known, links' targets text
    box.runner.answers[("folder", "browse")] = (0, json.dumps({
        "path": "/x", "parent": "/", "home": "/root", "more": False, "hidden": 0, "problem": None, "entries": [
            {"name": "ok", "kind": "dir"}, {"name": "a/b", "kind": "dir"}, {"name": "..", "kind": "dir"},
            {"name": 5, "kind": "dir"}, {"name": "weird", "kind": "socket!"}, {"name": "l", "kind": "link",
                                                                                "target": "/t\x1b[31m", "to_dir": 1}]}),
        "")
    status, out = box("POST", "/api/hosts/ct1/folder-browse", {"path": "/x"})
    assert [(e["name"], e["kind"]) for e in out["entries"]] == [("ok", "dir"), ("weird", "other"), ("l", "link")]
    assert "\x1b" not in out["entries"][2]["target"] and out["entries"][2]["to_dir"] is False


def test_an_older_host_lists_its_folders_through_its_place_listing(box):
    box.runner.answers[("folder", "browse")] = (2, "", "sandbox-ai folder: error: argument command: invalid choice: "
                                                       "'browse' (choose from 'create', 'own', 'list', 'put', 'get')")
    box.runner.answers[("session", "import")] = (0, json.dumps({"home": "/home/u", "folders": [], "listing": {
        "path": "/home/u", "parent": "/home", "folders": ["src", "w"], "more": False, "problem": None}}), "")
    status, out = box("POST", "/api/hosts/ct1/folder-browse", {"path": "/home/u"})
    assert status == 200 and out["older"] is True, out
    assert [(e["name"], e["kind"]) for e in out["entries"]] == [("src", "dir"), ("w", "dir")]
    assert ran(box, "session") == [("ct1", ["session", "import", "-", "--place", "--json"])]
    assert json.loads(box.runner.inputs[-1]) == {"folders": [], "list": "/home/u"}


def test_a_host_that_does_not_answer_is_a_refusal_with_its_code(box):
    box.runner.answers[("folder", "browse")] = (255, "", "ssh: connect to host 192.0.2.10 port 22: Connection refused")
    status, out = box("POST", "/api/hosts/ct1/folder-browse", {})
    assert status == 502 and out["code"] == "host-unreachable", out


def test_a_new_folder_is_one_name_in_the_folder_listed(box):
    status, out = box("POST", "/api/hosts/ct1/folder-make", {"parent": "/home/u", "name": "new one"})
    assert status == 200 and out["made"] == "new one" and out["path"] == "/home/u", out
    assert ran(box, "folder")[0] == ("ct1", ["folder", "create", "--", "/home/u/new one"])
    box.runner.calls.clear()
    for bad in ({"parent": "/home/u", "name": "a/b"}, {"parent": "/home/u", "name": ".."}, {"parent": "rel", "name": "x"},
                {"parent": "/home/u", "name": ""}, {"parent": "/home/u", "name": "x\ny"}):
        status, out = box("POST", "/api/hosts/ct1/folder-make", bad)
        assert status == 400, (bad, out)
    assert ran(box, "folder") == [], "nothing ran for a request that is refused"


DRIVER = FAKE_DOM + r"""
const byId = (id) => document.getElementById(id);
const LISTING = __LISTING__;
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.page = "logs"; state.hosts = [{ name: "local", kind: "local" }, { name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }, { name: "mac", kind: "ssh", ssh: "me@mac.lan", port: 2222 }];', context);
  const browsed = [];
  let down = false;
  answer = (method, path, sent) => {
    const b = JSON.parse(sent || "{}");
    if (path.endsWith("/folder-browse")) {
      browsed.push([path.split("/")[3], b]);
      if (down) { down = false; return { __status: 502, __error: "ct1 did not answer", __code: "host-unreachable", __params: { host: "ct1" } }; }
      if (b.path === "/srv/code") return { path: "/srv/code", parent: "/srv", entries: [], more: false, hidden: 0, problem: "Permission denied" };
      if (b.path === "/home/u/src") return { path: "/home/u/src", parent: "/home/u", entries: [{ name: "app", kind: "dir" }], more: true, hidden: 0, problem: null };
      if (path.includes("/hosts/mac/")) return { path: "/Users/me", home: "/Users/me", parent: "/Users", entries: [{ name: "Projects", kind: "dir" }], more: false, hidden: 0 };
      const entries = LISTING.entries.concat(b.hidden ? [{ name: ".config", kind: "dir" }] : []);
      return Object.assign({}, LISTING, { entries: b.path === "/home/u" && b.made ? entries : entries });
    }
    if (path.endsWith("/folder-make")) return Object.assign({}, LISTING, { made: b.name, entries: LISTING.entries.concat([{ name: b.name, kind: "dir" }]) });
    if (path === "/api/hosts/ct1/workspaces/web" && method === "GET") return [{ host: "/srv/one", sandbox: "/workspaces/one", source: "added", kind: "folder" }, { host: "/srv/two", sandbox: "/workspaces/two", source: "added", kind: "folder" }];
    if (path === "/api/hosts/ct1/starts") return [{ name: "web", id: "web-1", kind: "session", state: "running", directory: "/d" }];
    if (method === "GET") return path.includes("/limits/") ? {} : [];
    return { output: "added" };
  };
  // a draft of the path field that holds a folder the run has by now: never shown again
  vm.runInContext('DRAFTS.set("workspace ct1 web-1", { directory: "/srv/two", wsName: "", readOnly: true })', context);
  vm.runInContext('resourcesCard(__main, { name: "web", id: "web-1", host: "ct1", state: "running", kind: "session", directory: "/d", keep: true })', context);
  await settle();
  const card = byId("resources-card"), field = byId("ws-dir");
  result.drafted = field.value;
  result.scrolls = card.all().some(n => n.className === "ws-scroll" && n.children.some(c => c.tagName === "table"));
  const browser = () => card.all().find(n => (n.className || "").split(" ").includes("host-browser"));
  const entries = () => browser().all().filter(n => (n.className || "").includes("host-browser-entry")).map(n => n.textContent);
  const choose = card.all().find(n => n.tagName === "button" && n.textContent === "Choose…" && n.parent && n.parent.children.includes(field));
  choose.fire("click"); await settle();
  result.first = browsed.slice(-1)[0];
  result.entries = entries();
  result.hiddenHint = browser().textContent.includes("1 hidden");
  result.status = browser().all().filter(n => n.className && n.className.includes("notice")).map(n => n.textContent);
  const hidden = browser().all().find(n => n.tagName === "input" && n.attributes.type === "checkbox");
  hidden.checked = true; hidden.fire("change"); await settle();
  result.hidden = [browsed.slice(-1)[0][1].hidden, entries().includes(".config/")];
  button(browser(), "src/").fire("click"); await settle();
  result.more = browser().textContent.includes("More entries than shown here");
  button(browser(), "Up").fire("click"); await settle();
  result.up = browsed.slice(-1)[0][1].path;
  button(browser(), "code → /srv/code (a link)").fire("click"); await settle();
  result.link = [browsed.slice(-1)[0][1].path, browser().textContent.includes("ct1 cannot read /srv/code: Permission denied")];
  button(browser(), "Home").fire("click"); await settle();
  // the host does not answer: its fix right there, and the same listing again after it
  down = true;
  button(browser(), "Go").fire("click"); await settle();
  result.down = browser().textContent.includes("ct1 did not answer") && browser().all().some(n => n.tagName === "button" && /Try again|ct1/.test(n.textContent));
  button(browser(), "Home").fire("click"); await settle();
  button(browser(), "New folder…").fire("click"); await settle();
  const name = browser().all().find(n => n.tagName === "input" && n.attributes["aria-label"] === "Name of the new folder");
  name.value = "fresh";
  button(browser(), "Create").fire("click"); await settle();
  result.made = calls.filter(c => c.path.endsWith("/folder-make")).map(c => JSON.parse(c.body));
  result.toasts = toasts();
  button(browser(), "Choose").fire("click"); await settle();
  result.taken = field.value;
  result.closed = !browser();
  // a folder of another machine: chosen there, given as sshfs:// as the start's host reaches it
  choose.fire("click"); await settle();
  const select = browser().all().find(n => n.tagName === "select");
  result.machines = select.children.map(o => o.value);
  select.value = "mac"; select.fire("change"); await settle();
  result.macAsked = browsed.slice(-1)[0];
  button(browser(), "Projects/").fire("click"); await settle();
  browser().all().find(n => n.tagName === "input" && (n.attributes["aria-label"] || "").startsWith("Path on")).value = "/Users/me/Projects";
  button(browser(), "Choose").fire("click"); await settle();
  result.sshfs = field.value;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_the_add_workspace_form_chooses_from_the_hosts_folders(tmp_path):
    result = run_driver(tmp_path, DRIVER.replace("__LISTING__", json.dumps(LISTING)), "host_browser")
    assert result["drafted"] == "", "a folder the run has already is not put back into the field"
    assert result["scrolls"] is True
    assert result["first"] == ["ct1", {"files": True, "hidden": False}], "the session's host, its HOME"
    assert result["entries"] == ["src/", "code → /srv/code (a link)", "notes.txt"], result
    assert result["hiddenHint"] is True and result["status"] == [], "nothing said when it works"
    assert result["hidden"] == [True, True]
    assert result["more"] is True and result["up"] == "/home/u"
    assert result["link"] == ["/srv/code", True], "a link to a folder opens where it leads; unreadable: said"
    assert result["down"] is True, result
    assert result["made"] == [{"parent": "/home/u", "name": "fresh"}] and result["toasts"] == [], "quiet on success"
    assert result["taken"] == "/home/u/fresh" and result["closed"] is True
    assert result["machines"] == ["ct1", "mac"], "hosts reached over SSH only"
    assert result["macAsked"] == ["mac", {"files": True, "hidden": False}]
    assert result["sshfs"] == "sshfs://me@mac.lan:2222/Users/me/Projects", "the start's host reaches it by SSH"
