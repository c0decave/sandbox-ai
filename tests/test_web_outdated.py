"""The web interface's view of what runs and has an update (sandbox-ai outdated; the user, 2026-11-25): the Doctor page
lists it per host with Check now (the catalogs read again, nothing changed), Update all… (asked first: outdated-update)
and the modes mcp_update_mode / toolchain_update_mode (asked first: outdated-mode); the MCP page marks an instance that
still runs the image from before its update and restarts it (asked first: mcp-instance-restart)."""
import json
import shutil

import pytest

import test_web as tw
from test_web import home, logged_in  # noqa: F401  (fixtures)

FOUND = {"items": [{"kind": "mcp", "category": "mcp", "name": "radare2", "what": "image 111111111111 -> 222222222222",
                    "command": "sandbox-ai mcp update radare2", "key": "k", "signed": True, "auto": True},
                   {"kind": "toolchain", "category": "toolchain", "name": "jdk", "what": "17.0.20+8 -> 17.0.21+9",
                    "command": "sandbox-ai toolchain update jdk@17", "key": "j", "signed": True, "auto": True}],
         "count": 2, "read": 1800000000, "read_problems": [], "modes": {"mcp": "notify", "toolchain": "auto"},
         "set": {"mcp": False, "toolchain": True}, "window": "03:00-05:00", "security_mode": "medium"}


def test_the_api_lists_reads_again_and_updates_only_confirmed(logged_in):
    logged_in.runner.answers[("outdated", "--json")] = (0, json.dumps(FOUND), "")
    status, out = logged_in("GET", "/api/hosts/ct1/outdated")
    assert status == 200 and out["count"] == 2, out
    assert logged_in.runner.calls[-1][1][-2:] == ["outdated", "--json"]
    logged_in.runner.answers[("outdated", "--refresh")] = (0, json.dumps(FOUND), "")
    status, out = logged_in("POST", "/api/hosts/ct1/outdated", {"refresh": True})
    assert status == 200 and logged_in.runner.calls[-1][1][-3:] == ["outdated", "--refresh", "--json"]
    status, out = logged_in("POST", "/api/hosts/ct1/outdated", {"update": True})
    assert status == 400 and "outdated-update" in json.dumps(out)
    logged_in.runner.answers[("outdated", "--update")] = (0, json.dumps({**FOUND, "done": {"errors": []}}), "")
    status, out = logged_in("POST", "/api/hosts/ct1/outdated", {"update": True, "restart": True, "confirm": True})
    assert status == 200, out
    assert logged_in.runner.calls[-1][1][-6:] == ["outdated", "--update", "--yes", "--json", "--restart", "--no-images"]
    for bad in ({}, {"refresh": True, "update": True}, {"refresh": "yes"}):
        assert logged_in("POST", "/api/hosts/ct1/outdated", bad)[0] == 400


def test_the_modes_are_set_only_confirmed_and_only_to_their_values(logged_in):
    status, out = logged_in("POST", "/api/hosts/ct1/outdated-mode", {"category": "mcp", "mode": "auto"})
    assert status == 400 and "outdated-mode" in json.dumps(out)
    logged_in.runner.answers[("defaults", "set")] = (0, "mcp_update_mode = \"auto\"\n", "")
    status, out = logged_in("POST", "/api/hosts/ct1/outdated-mode", {"category": "mcp", "mode": "auto",
                                                                     "confirm": True})
    assert status == 200, out
    assert logged_in.runner.calls[-1][1][-4:] == ["defaults", "set", "mcp_update_mode", "auto"]
    for bad in ({"category": "images", "mode": "auto"}, {"category": "toolchain", "mode": "download"}):
        assert logged_in("POST", "/api/hosts/ct1/outdated-mode", {**bad, "confirm": True})[0] == 400
    # the generic defaults route: only the modes' values, and auto asked as /outdated-mode asks it
    assert logged_in("POST", "/api/hosts/ct1/defaults", {"key": "toolchain_update_mode", "value": "x"})[0] == 400
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "toolchain_update_mode", "value": "auto"})
    assert status == 400 and "outdated-mode" in json.dumps(out)


def test_an_instance_is_restarted_only_confirmed(logged_in):
    status, out = logged_in("POST", "/api/hosts/ct1/mcp/radare2/restart", {"older": True})
    assert status == 400 and "mcp-instance-restart" in json.dumps(out)
    logged_in.runner.answers[("mcp", "restart")] = (0, json.dumps({"restarted": ["radare2"], "not_restarted": []}), "")
    status, out = logged_in("POST", "/api/hosts/ct1/mcp/radare2/restart", {"older": True, "confirm": True})
    assert status == 200 and out["restarted"] == ["radare2"], out
    assert logged_in.runner.calls[-1][1][-5:] == ["mcp", "restart", "radare2", "--json", "--older"]
    assert logged_in("POST", "/api/hosts/ct1/mcp/..%2Fx/restart", {"confirm": True})[0] in (400, 404)


DRIVER = tw.FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.page = "mcp"; state.host = "ct1";', context);
  const servers = [{ name: "radare2", status: "running", command: "x", serves: [], network: "none", definition: {},
    newer: null, older: [{ instance: "radare2", runs: "x@sha256:1", defined: "x@sha256:2" }] }];
  answer = (method, path) => (method === "GET" ? servers : { restarted: ["radare2"], not_restarted: [] });
  await vm.runInContext("pages.mcp(__main)", context); await settle();
  const rowOf = (name) => main.all().find(n => n.tagName === "tr" && n.children[0] && n.children[0].textContent === name);
  result.state = rowOf("radare2").children[1].textContent;
  calls.length = 0;
  button(rowOf("radare2"), "Restart").fire("click"); await settle();
  result.before = calls.filter(c => c.method === "POST").length;
  button(main, "Yes, restart them").fire("click"); await settle();
  result.sent = calls.filter(c => c.method === "POST").map(c => [c.path, JSON.parse(c.body)]);
  // the Doctor page's section of what runs
  const found = __FOUND__;
  const page = vm.runInContext("({ main: __main })", context);
  answer = (method, path) => (path.endsWith("/outdated") && method === "GET" ? found : {});
  vm.runInContext("clear(__main)", context);
  await vm.runInContext("outdatedSection(__main, 'ct1', () => true)", context); await settle();
  result.doctor = main.textContent;
  calls.length = 0;
  button(main, "Update all…").fire("click"); await settle();
  result.updateBefore = calls.filter(c => c.method === "POST").length;
  button(main, "Yes, update them").fire("click"); await settle();
  result.updateSent = calls.filter(c => c.method === "POST").map(c => [c.path, JSON.parse(c.body)]);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
""".replace("__FOUND__", json.dumps(FOUND))


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_pages_show_and_ask_first(tmp_path):
    result = tw.run_driver(tmp_path, DRIVER, "outdated")
    assert "runs an older image: radare2" in result["state"]
    assert result["before"] == 0, "asked in the page first"
    assert result["sent"] == [["/api/hosts/ct1/mcp/radare2/restart", {"older": True, "confirm": True}]]
    # (each row updates from its own button since 0.2.87, the command its title: test_web_direct_fix)
    assert "Update…" in result["doctor"] and "17.0.20+8 -> 17.0.21+9" in result["doctor"]
    assert result["updateBefore"] == 0
    assert result["updateSent"] == [["/api/hosts/ct1/outdated", {"update": True, "confirm": True}]]
