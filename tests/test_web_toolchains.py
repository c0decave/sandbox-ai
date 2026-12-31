"""The web interface's running start: its Resources card lists the start's toolchains (GET
/api/hosts/HOST/toolchains/NAME: `sandbox-ai toolchain list --run NAME --json` there) and offers what that host's
store has (GET /api/hosts/HOST/toolchains) minus those; Add toolchain asks first and names the registries it opens;
Remove takes one added during the run, and a toolchain still in use is detached only after a second question."""
import json
import shutil

import pytest

from test_web import FAKE_DOM, run_driver

STORE = [{"name": "go", "version": "1.27.3", "commands": ["go", "gofmt"], "hosts": ["proxy.golang.org"], "allow": ["github"]},
         {"name": "jdk", "version": "21.0.13+9", "commands": ["java", "mvn"], "hosts": ["repo.maven.apache.org"], "allow": []}]
HELD = [{"name": "jdk", "version": "21.0.13+9", "source": "added", "commands": ["java", "mvn"]},
        {"name": "zig", "version": "0.17.1", "source": "start", "commands": ["zig"]}]

DRIVER = FAKE_DOM + r"""
const posts = () => calls.filter(c => c.method !== "GET").map(c => [c.path, JSON.parse(c.body)]);
const byId = (id) => document.getElementById(id);
const STORE = __STORE__, HELD = __HELD__;
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.page = "logs"; state.hosts = [{ name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }];', context);
  let busyOnce = true;
  answer = (method, path, sent) => {
    if (path === "/api/hosts/ct1/toolchains") return STORE;
    if (path === "/api/hosts/ct1/toolchains/web" && method === "GET") return HELD;
    if (path === "/api/hosts/ct1/starts") return [{ name: "web", id: "web-1", kind: "session", state: "running", directory: "/d" }];
    if (path === "/api/hosts/ct1/toolchains/web/remove" && busyOnce && !JSON.parse(sent || "{}").force) {
      busyOnce = false;
      // (as the service refuses a command that failed - Api.failed: the code command-failed, the command's words as
      // the message; review 0.2.81 d: the page read its own words for the code, and the question never came)
      return { __status: 502, __code: "command-failed", __params: { host: "ct1", command: "sandbox-ai toolchain", status: "1" },
        __error: "sandbox-ai toolchain on ct1: exit status 1: sandbox-ai toolchain: could not detach jdk: /opt/toolchains/jdk is in use in the sandbox: --force detaches it anyway" };
    }
    if (method === "GET") return path.includes("/limits/") ? {} : [];
    return { output: "done" };
  };
  vm.runInContext('resourcesCard(__main, { name: "web", id: "web-1", host: "ct1", state: "running", kind: "session", directory: "/d", keep: true })', context);
  await settle();
  const card = byId("resources-card"), select = byId("tc-choice");
  result.asked = calls.filter(c => c.method === "GET" && c.path.includes("/toolchains")).map(c => c.path).sort();
  result.offered = select.children.map(o => [o.value, o.textContent]);
  result.rows = card.all().filter(n => n.tagName === "tr" && n.all().some(c => c.textContent === "at the start" || c.textContent === "during the run"))
    .map(r => r.children.map(c => c.textContent));
  button(card, "Add toolchain").fire("click");
  result.none = posts().length;
  select.value = "go"; select.fire("change");
  button(card, "Add toolchain").fire("click");
  result.question = card.all().map(n => n.textContent).find(text => text.startsWith("Mount go 1.27.3 read-only into web"));
  button(card, "Yes, mount it").fire("click"); await settle();
  const jdkRow = card.all().find(n => n.tagName === "tr" && n.children[0] && n.children[0].textContent === "jdk");
  const zigRow = card.all().find(n => n.tagName === "tr" && n.children[0] && n.children[0].textContent === "zig");
  result.startRemovable = zigRow.all().some(n => n.tagName === "button" && n.textContent === "Remove");
  const remove = jdkRow.all().find(n => n.tagName === "button" && n.textContent === "Remove");
  remove.fire("click"); await settle();
  result.force = card.all().map(n => n.textContent).find(text => text.startsWith("jdk is still in use in web"));
  button(card, "Yes, detach it").fire("click"); await settle();
  result.posts = posts();
  vm.runInContext('setLanguage("de")', context);
  result.german = vm.runInContext('[t("Add toolchain"), t("Yes, mount it"), t("In the store of {host}", { host: "ct1" })]', context);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_resources_card_lists_attaches_and_detaches_toolchains(tmp_path):
    source = DRIVER.replace("__STORE__", json.dumps(STORE)).replace("__HELD__", json.dumps(HELD))
    result = run_driver(tmp_path, source, "toolchains")
    assert result["asked"][:2] == ["/api/hosts/ct1/toolchains", "/api/hosts/ct1/toolchains/web"]
    assert result["offered"] == [["", "Choose a toolchain…"], ["go", "go 1.27.3 (go, gofmt)"]], "what it has is not offered"
    assert [row[:3] for row in result["rows"]] == [["jdk", "21.0.13+9", "during the run"],
                                                   ["zig", "0.17.1", "at the start"]]
    assert result["none"] == 0, "nothing chosen: nothing sent"
    assert "at /opt/toolchains/go" in result["question"]
    assert "Its registries are opened for the run: proxy.golang.org, --allow-github" in result["question"]
    assert "stays usable until it is closed" in result["force"]
    assert result["startRemovable"], "one given at the start has its Remove too (dead-end R05)"
    assert result["posts"] == [
        ["/api/hosts/ct1/toolchains/web", {"toolchain": "go", "confirm": True}],
        ["/api/hosts/ct1/toolchains/web/remove", {"toolchain": "jdk"}],
        ["/api/hosts/ct1/toolchains/web/remove", {"toolchain": "jdk", "force": True, "confirm": True}]]
    assert result["german"] == ["Toolchain hinzufügen", "Ja, einhängen", "Im Lager von ct1"]


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_every_version_of_the_store_is_offered_by_what_attach_takes_for_it(tmp_path):
    """Versions side by side (the user 2026-11-23: older toolchain versions): each is offered, newest first, by its
    "toolchain" (node, node@22); from a sandbox-ai before versions (no "toolchain") the newest by its name and another
    by its exact version. The question names the version, the mount point is the name's."""
    store = [{"name": "node", "version": "22.23.4", "toolchain": "node@22", "commands": ["node"], "hosts": [], "allow": ["npm"]},
             {"name": "node", "version": "26.13.0", "toolchain": "node", "commands": ["node"], "hosts": [], "allow": ["npm"]},
             {"name": "go", "version": "1.26.10", "commands": ["go"], "hosts": [], "allow": []},
             {"name": "go", "version": "1.27.3", "commands": ["go"], "hosts": [], "allow": []}]
    source = DRIVER.replace("__STORE__", json.dumps(store)).replace("__HELD__", json.dumps(HELD)) \
        .replace('select.value = "go"', 'select.value = "node@22"') \
        .replace('startsWith("Mount go 1.27.3 read-only into web")', 'startsWith("Mount node 22.23.4 read-only into web")')
    result = run_driver(tmp_path, source, "toolchain-versions")
    assert result["offered"] == [["", "Choose a toolchain…"], ["go", "go 1.27.3 (go)"], ["go@1.26.10", "go 1.26.10 (go)"],
                                 ["node", "node 26.13.0 (node)"], ["node@22", "node 22.23.4 (node)"]]
    assert "at /opt/toolchains/node?" in result["question"] and "--allow-npm" in result["question"]
    assert result["posts"][0] == ["/api/hosts/ct1/toolchains/web", {"toolchain": "node@22", "confirm": True}]
