"""The web page's MCP servers reach only us and the targets the human released (0.2.25): the network targets in the
add form and the table, what each server's rules refused (with the command that opens it) and what was released, and
Release a target… - asked in the page first, then `sandbox-ai mcp allow NAME --allow-tcp|--allow-host|--allow-private
VALUE --json [--keep]` on the host, only with a confirmation (mcp-allow)."""
import json
import shutil

import pytest

import test_web as tw
from test_web import home, logged_in  # noqa: F401  (fixtures)

DRIVER = tw.FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.page = "mcp"; state.host = "ct1";', context);
  const servers = [
    { name: "frida", kind: "image", status: "running", command: "x", serves: [], network: "targets (192.168.1.33:27042)",
      definition: { network: "targets", allow_tcp: ["192.168.1.33:27042"] },
      released: { frida: { allow_hosts: ["dev.example.org:443"] } },
      refused: [{ time: "t", address: "192.168.1.40", port: 5037, protocol: "tcp", why: "not released for it",
                  release: "sandbox-ai mcp allow frida --allow-tcp 192.168.1.40:5037" }] },
    { name: "team-a", kind: "command", status: "stopped", command: "y", serves: [], network: null, definition: {} }];
  answer = (method, path) => (method === "GET" ? servers : { server: "frida", message: "MCP server frida reaches 192.168.1.40:5037 now" });
  await vm.runInContext("pages.mcp(__main)", context); await settle();
  const rowOf = (name) => main.all().find(n => n.tagName === "tr" && n.children[0] && n.children[0].textContent === name);
  result.network = rowOf("frida").children[2].textContent;
  result.teamButtons = rowOf("team-a").all().filter(n => n.tagName === "button").map(n => n.textContent);
  result.options = main.all().filter(n => n.tagName === "option").map(n => n.value || n.getAttribute("value"));
  button(rowOf("frida"), "Release a target…").fire("click"); await settle();
  const value = main.all().find(n => n.id === "mcp-allow-frida-value");
  value.value = "192.168.1.40:5037";
  calls.length = 0;
  button(rowOf("frida"), "Release").fire("click"); await settle();
  result.before = calls.filter(c => c.method === "POST").length;
  result.asked = main.textContent.includes("Yes, release it");
  button(main, "Yes, release it").fire("click"); await settle();
  result.sent = calls.filter(c => c.method === "POST").map(c => [c.path, JSON.parse(c.body)]);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_page_shows_targets_refusals_and_releases_a_target_asked_first(tmp_path):
    result = tw.run_driver(tmp_path, DRIVER, "mcp-targets")
    assert "targets (only what you release)" in result["network"] and "192.168.1.33:27042" in result["network"]
    assert "released while it runs: dev.example.org:443" in result["network"]
    assert "refused 192.168.1.40:5037/tcp" in result["network"]
    assert "sandbox-ai mcp allow frida --allow-tcp 192.168.1.40:5037" in result["network"]
    assert "Release a target…" not in result["teamButtons"], "a command server's sandbox is opened with net allow"
    assert "targets" in result["options"], "the add form offers the network targets"
    assert result["before"] == 0 and result["asked"], "asked in the page first"
    assert result["sent"] == [["/api/hosts/ct1/mcp/frida/allow", {"kind": "tcp", "value": "192.168.1.40:5037",
                                                                  "keep": False, "confirm": True}]]


def test_the_api_releases_only_with_a_confirmation_and_checks_the_target(logged_in):
    logged_in.runner.answers[("mcp", "allow")] = (0, json.dumps({"server": "frida", "message": "ok"}), "")
    status, out = logged_in("POST", "/api/hosts/ct1/mcp/frida/allow", {"kind": "tcp", "value": "192.168.1.40:5037"})
    assert status == 400 and "mcp-allow" in json.dumps(out)
    status, out = logged_in("POST", "/api/hosts/ct1/mcp/frida/allow", {"kind": "host", "value": "gitea.example.org:443",
                                                                      "keep": True, "confirm": True})
    assert status == 200, out
    assert logged_in.runner.calls[-1][1][-5:] == ["mcp", "allow", "frida", "--allow-host=gitea.example.org:443",
                                                  "--json"][-5:] or \
        logged_in.runner.calls[-1][1][-6:] == ["mcp", "allow", "frida", "--allow-host=gitea.example.org:443", "--json",
                                               "--keep"]
    for body in ({"kind": "tcp", "value": "x; rm -rf /", "confirm": True}, {"kind": "all", "value": "1.2.3.4:5",
                                                                           "confirm": True},
                 {"kind": "network", "value": "10.0.0.0/8", "keep": "yes", "confirm": True}):
        status, out = logged_in("POST", "/api/hosts/ct1/mcp/frida/allow", body)
        assert status == 400, (body, out)
    status, out = logged_in("POST", "/api/hosts/ct1/mcp/frida/allow", {"kind": "network", "value": "10.0.0.0/8",
                                                                      "confirm": True})
    assert status == 200 and logged_in.runner.calls[-1][1][-3:] == ["frida", "--allow-private=10.0.0.0/8", "--json"]


GIVEN_DRIVER = tw.FAKE_DOM + r"""
const byId = (id) => document.getElementById(id);
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.page = "mcp"; state.host = "ct1";', context);
  const catalog = { problems: [], entries: [
    { entry: "mcp:gitea", prefix: "mcp", name: "gitea", network: "full", title: "gitea", published: true, signature: "good",
      env: [{ name: "GITEA_HOST", description: "Your Gitea", secret: false, required: false }], mounts: [],
      targets: { from: [{ variable: "GITEA_HOST", form: "url" }] } },
    { entry: "mcp:imap", prefix: "mcp", name: "imap", network: "full", title: "imap", published: true, signature: "good",
      env: [], mounts: [], targets: { from: [{ variable: "IMAP_HOST", form: "host", port: 993, port_variable: "IMAP_PORT",
                                             port_by: { variable: "IMAP_TLS", ports: { starttls: 143 } } }] } }] };
  answer = (method, path) => (method === "GET" ? [] : path.endsWith("/mcp-catalog") ? catalog : { output: "added" });
  await vm.runInContext("pages.mcp(__main)", context); await settle();
  button(main, "Show the catalog").fire("click"); await settle();
  const rowOf = (entry) => main.all().find(n => n.tagName === "tr" && n.children[0] && n.children[0].textContent === entry);
  const label = () => main.all().find(n => n.tagName === "label" && n.attributes.for === "mcp-allow-given");
  button(rowOf("mcp:imap"), "Add…").fire("click"); await settle();
  byId("mcp-env").value = "IMAP_HOST=imap.example.org\nIMAP_TLS=starttls"; byId("mcp-env").fire("input");
  result.imap = [label().textContent, label().hidden];
  byId("mcp-env").value = "IMAP_HOST=localhost"; byId("mcp-env").fire("input");
  result.loopback = label().hidden;
  const addGitea = async (checked) => {
    await vm.runInContext("pages.mcp(__main)", context); await settle();
    button(main, "Show the catalog").fire("click"); await settle();
    button(rowOf("mcp:gitea"), "Add…").fire("click"); await settle();
    const before = label().hidden;
    byId("mcp-env").value = "GITEA_HOST=https://gitea.example.org/"; byId("mcp-env").fire("input");
    const text = label().textContent;
    for (const id of ["mcp-as", "mcp-memory", "mcp-pids", "mcp-catalogs", "mcp-add-vpn", "mcp-mounts"]) byId(id).value = "";
    for (const id of ["mcp-network", "mcp-add-backend"]) if (typeof byId(id).value !== "string") byId(id).value = "";
    if (!checked) byId("mcp-allow-given").checked = false;
    calls.length = 0;
    button(main, "Add the server").fire("click"); await settle();
    return [before, text, calls.filter(c => c.method === "POST").map(c => JSON.parse(c.body).allow_given === true)];
  };
  [result.before, result.label, result.sent] = await addGitea(true);
  result.unchecked = (await addGitea(false))[2];
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_add_form_proposes_the_address_you_gave_it(tmp_path):
    result = tw.run_driver(tmp_path, GIVEN_DRIVER, "mcp-given")
    assert result["imap"] == ["Release imap.example.org:143, the address you gave it", False]
    assert result["loopback"] is True, "localhost is the server's own container: not proposed"
    assert result["before"] is True and result["label"] == "Release gitea.example.org:443, the address you gave it"
    assert result["sent"] == [True] and result["unchecked"] == [False]


def test_the_api_passes_allow_given_and_the_catalog_its_targets(logged_in):
    logged_in.runner.answers[("mcp", "list")] = (0, "[]", "")
    logged_in.runner.answers[("mcp", "add")] = (0, "added\n", "")
    status, out = logged_in("POST", "/api/hosts/ct1/mcp", {"entry": "mcp:gitea", "env": ["GITEA_HOST=https://g.example.org"],
                                                           "allow_given": True})
    assert status == 200, out
    assert "--allow-given" in logged_in.runner.calls[-1][1]
    printed = json.dumps({"entries": [{"prefix": "mcp", "name": "gitea", "env": [], "targets": {"from": [
        {"variable": "GITEA_HOST", "form": "url"}, {"variable": "1bad", "form": "url"}, {"variable": "X", "form": "dns"}]}}]})
    logged_in.runner.answers[("mcp", "catalog")] = (0, printed, "")
    status, out = logged_in("POST", "/api/hosts/ct1/mcp-catalog", {})
    assert status == 200, out
    assert out["entries"][0]["targets"] == {"from": [{"variable": "GITEA_HOST", "form": "url"}]}


def test_an_older_host_is_told_the_targets_commands_need_a_newer_sandbox_ai():
    needed = [entry for entry in tw.w.NEWER if entry[0] == (0, 2, 25)]
    assert needed
    test = needed[0][2]
    assert test(["mcp", "allow", "frida", "--allow-tcp", "192.168.1.40:5037"])
    assert test(["mcp", "add", "mcp:gitea", "--network", "targets"]) and test(["mcp", "set", "gitea", "--network=targets"])
    assert test(["mcp", "set", "gitea", "--allow-host", "g.example.org:443"]) and test(["mcp", "add", "mcp:gitea", "--allow-given"])
    assert not test(["mcp", "add", "mcp:gitea", "--network", "full"]) and not test(["mcp", "list"])
    assert not test(["mcp", "set", "gitea", "--allow-tcp", "192.168.1.9:443"])
