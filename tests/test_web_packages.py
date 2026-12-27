"""The package guard's page of the web interface (0.2.87; dead-end audit round 4, V4: `sandbox-ai packages` had no
route at all): the copy of the known malicious packages with Update now, a package looked up, the packages you allow
(a known malicious one is refused, with its advisory) and the registries of your own - for the chosen host too."""
import json
import shutil

import pytest

from test_web import FAKE_DOM, logged_in, run_driver, w  # noqa: F401

NODE = pytest.mark.skipif(not shutil.which("node"), reason="needs node")

STATUS = {"present": True, "directory": "/home/u/.local/share/sandbox-ai/osv-malicious", "format": 2,
          "generated": "2026-12-20T03:00:00Z", "age_days": 5, "stale": False, "signed": True,
          "signer": "release-2026", "unsigned": None, "synced": "2026-12-21T04:00:00Z",
          "source": "https://example.org/releases/download/osv-malicious", "entries": {"npm": 120000, "pypi": 9000},
          "total": 129000, "without": ["maven"], "sources": {}, "problem": None,
          "sync": {"setting": "daily", "last_attempt": "2026-12-21T04:00:00Z", "last_ok": "2026-12-21T04:00:00Z",
                   "error": None, "via": "signed", "next": "2026-12-22T04:00:00Z"}}
ALLOWED = {"/home/u/proj": ["npm:left-pad"], "*": ["pypi:requests@2.32.0"]}


@pytest.fixture
def host(logged_in):
    hosts = w.module("hosts")
    hosts.save({"ct1": hosts.check("ct1", {"ssh": "root@192.0.2.10"})})
    logged_in.runner.answers[("packages", "status")] = (0, json.dumps(STATUS), "")
    logged_in.runner.answers[("packages", "list")] = (0, json.dumps(ALLOWED), "")
    return logged_in


def ran(call):
    return [c for c in call.runner.calls if c[1][:1] == ["packages"]]


@pytest.mark.parametrize("name", ["local", "ct1"])
def test_the_page_reads_the_copys_status_and_what_is_allowed_on_that_host(host, name):
    status, out = host("GET", f"/api/hosts/{name}/packages")
    assert status == 200 and out == {"status": STATUS, "allowed": ALLOWED}, out
    assert ran(host) == [(name, ["packages", "status", "--json"]), (name, ["packages", "list", "--all", "--json"])]


def test_update_now_builds_the_copy_on_that_host_and_says_what_failed(host):
    host.runner.answers[("packages", "update")] = (0, json.dumps(STATUS), "")
    status, out = host("POST", "/api/hosts/ct1/packages/update", {})
    assert status == 200 and out["total"] == 129000 and ran(host) == [("ct1", ["packages", "update", "--json"])]
    host.runner.answers[("packages", "update")] = (1, "", "sandbox-ai packages: the release source did not answer\n")
    status, out = host("POST", "/api/hosts/ct1/packages/update", {})
    assert status == 502 and "did not answer" in out["error"], out


def test_a_package_is_looked_up_there_whatever_the_commands_exit_status_says(host):
    rows = [{"spec": "npm:evil@1.0.0", "ecosystem": "npm", "name": "evil", "version": "1.0.0", "checked": True,
             "malicious": ["MAL-2026-1"]}]
    host.runner.answers[("packages", "check")] = (1, json.dumps(rows), "")
    status, out = host("POST", "/api/hosts/ct1/packages/check", {"specs": ["npm:evil@1.0.0"]})
    assert status == 200 and out == rows and ran(host) == [("ct1", ["packages", "check", "npm:evil@1.0.0", "--json"])]
    for bad in ([], ["--source=http://x"], ["left-pad"], ["npm:"], ["cpan:x"], [7], "npm:a", ["npm:a b"],
                ["npm:-x"], ["npm:a"] * 51):
        status, out = host("POST", "/api/hosts/ct1/packages/check", {"specs": bad})
        assert status == 400 and out.get("code") == "bad-package", (bad, out)
    assert len(ran(host)) == 1, "nothing runs for a spec that is none"


def test_an_allow_is_asked_first_and_a_known_malicious_package_is_refused_with_its_advisory(host):
    body = {"specs": ["pypi:requests@2.32.0"], "everywhere": True}
    status, out = host("POST", "/api/hosts/ct1/packages/allow", body)
    assert status == 400 and out["confirm"] == "package-allow" and ran(host) == []
    status, out = host("POST", "/api/hosts/ct1/packages/allow", {**body, "confirm": True})
    assert status == 200 and ran(host) == [("ct1", ["packages", "allow", "pypi:requests@2.32.0", "--everywhere"])]
    host.runner.calls.clear()
    status, out = host("POST", "/api/hosts/local/packages/allow",
                       {"specs": ["npm:left-pad"], "project": "/home/u/proj", "confirm": True})
    assert status == 200 and ran(host) == [("local", ["packages", "allow", "npm:left-pad", "--project",
                                                      "/home/u/proj"])]
    host.runner.answers[("packages", "allow")] = (
        1, "", "sandbox-ai packages: npm:evil@1.0.0 is on the list of known malicious packages (MAL-2026-1, "
               "MAL-2026-2): an allow-list never covers it. Only your answer to its question allows one download.\n")
    status, out = host("POST", "/api/hosts/ct1/packages/allow",
                       {"specs": ["npm:evil@1.0.0"], "everywhere": True, "confirm": True})
    assert status == 409 and out.get("code") == "package-malicious", out
    assert out["params"] == {"host": "ct1", "spec": "npm:evil@1.0.0", "advisories": "MAL-2026-1, MAL-2026-2"}, out
    for where in ({}, {"project": "relative"}, {"project": "/a/../b"}, {"project": 7}, {"everywhere": "yes"}):
        status, out = host("POST", "/api/hosts/ct1/packages/allow", {"specs": ["npm:a"], "confirm": True, **where})
        assert status == 400, (where, out)


def test_a_forget_needs_no_question(host):
    status, out = host("POST", "/api/hosts/ct1/packages/forget", {"specs": ["npm:left-pad"], "project": "/home/u/proj"})
    assert status == 200 and ran(host) == [("ct1", ["packages", "forget", "npm:left-pad", "--project", "/home/u/proj"])]
    host.runner.calls.clear()
    status, out = host("POST", "/api/hosts/ct1/packages/forget", {"specs": ["pypi:requests@2.32.0"], "everywhere": True})
    assert status == 200 and ran(host) == [("ct1", ["packages", "forget", "pypi:requests@2.32.0", "--everywhere"])]


PAGE_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "ct1"; state.page = "packages"; state.hosts = [{ name: "ct1", kind: "ssh" }, { name: "local", kind: "local" }];', context);
  const sent = [];
  let status = __STATUS__, updated = false;
  answer = (method, path, body) => {
    const b = JSON.parse(body || "{}");
    if (method !== "GET") sent.push([path.replace("/api/hosts/", ""), b]);
    if (path === "/api/hosts/ct1/packages") return { status: updated ? Object.assign({}, status, { present: true, problem: null, age_days: 0, stale: false }) : status, allowed: __ALLOWED__ };
    if (path === "/api/hosts/ct1/defaults") return method === "GET" ? { package_registries: { "nexus.example.org/repository/npm-all": "npm" } } : {};
    if (path.endsWith("/packages/update")) { updated = true; return status; }
    if (path.endsWith("/packages/check")) return b.specs[0].startsWith("npm:evil") ? [{ spec: b.specs[0], checked: true, malicious: ["MAL-2026-1"] }] : [{ spec: b.specs[0], checked: updated || status.present, malicious: [] }];
    if (path.endsWith("/packages/allow")) return b.specs[0].startsWith("npm:evil") ? { __status: 409, __error: "npm:evil@1.0.0 is on the list of known malicious packages (MAL-2026-1): an allow-list never covers it", __code: "package-malicious", __params: { host: "ct1", spec: b.specs[0], advisories: "MAL-2026-1" } } : { output: "" };
    if (path.endsWith("/packages/forget")) return { output: "" };
    return { __status: 404 };
  };
  const main = document.getElementById("main");
  const draw = async () => { main.children = []; await vm.runInContext('pages.packages(__main)', context); await settle(); };
  await draw();
  const texts = () => main.textContent;
  const click = async (id) => { const b = document.getElementById(id); if (!b) throw new Error("no " + id); b.fire("click"); await settle(); };
  const named = async (label) => { const b = main.all().find(n => n.tagName === "button" && n.textContent === label && !n.hidden); if (!b) throw new Error("no " + label + " in: " + main.all().filter(n => n.tagName === "button").map(n => n.textContent).join(" | ")); b.fire("click"); await settle(); };
  result.first = texts();
  result.registries = document.getElementById("packages-registries").value;
  // a package looked up
  document.getElementById("packages-check-spec").value = "npm:evil@1.0.0"; await click("packages-check");
  result.malicious = document.getElementById("packages-check-result").textContent;
  document.getElementById("packages-check-spec").value = "npm:left-pad@1.3.0"; await click("packages-check");
  result.clean = document.getElementById("packages-check-result").textContent;
  result.checkButtons = document.getElementById("packages-check-result").all().filter(n => n.tagName === "button").map(n => n.textContent);
  if (result.checkButtons.length) { await named(result.checkButtons[0]); result.afterFix = document.getElementById("packages-check-result").textContent; }
  // an allow: every project takes an exact version only; asked first; a known malicious one refused with its advisory
  document.getElementById("packages-allow-project").value = "";
  document.getElementById("packages-allow-spec").value = "npm:left-pad"; await click("packages-allow");
  result.loose = document.getElementById("packages-allow-result").textContent;
  document.getElementById("packages-allow-spec").value = "npm:evil@1.0.0"; await click("packages-allow");
  result.question = texts().includes("Allow npm:evil@1.0.0 in every project on ct1?");
  await named("Yes, allow it");
  result.refused = document.getElementById("packages-allow-result").textContent;
  if (__FORGET__) { await named("Forget"); }
  document.getElementById("packages-registries").value = "mirror.example.org=pypi\n";
  await click("packages-registries-save");
  await click("packages-update");
  result.afterUpdate = texts();
  result.sent = sent;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


def page(tmp_path, status, allowed, forget="true"):
    return run_driver(tmp_path, PAGE_DRIVER.replace("__STATUS__", json.dumps(status))
                      .replace("__ALLOWED__", json.dumps(allowed)).replace("__FORGET__", forget), "packages")


@NODE
def test_the_page_shows_the_list_checks_allows_forgets_and_updates_on_the_chosen_host(tmp_path):
    result = page(tmp_path, STATUS, ALLOWED)
    first = result["first"]
    assert "Package guard on ct1" in first and "5 days old" in first and "signed by release-2026" in first, first
    assert "npm120000" in first and "pypi9000" in first and "mavenno list" in first and "129000" in first, first
    assert "example.org/releases/download/osv-malicious" in first and "npm:left-pad/home/u/proj" in first, first
    assert "pypi:requests@2.32.0every project" in first, first
    assert result["registries"] == "nexus.example.org/repository/npm-all=npm", result
    assert result["malicious"] == "npm:evil@1.0.0: KNOWN MALICIOUS (MAL-2026-1)", result
    assert result["clean"] == "npm:left-pad@1.3.0: not on the list" and result["checkButtons"] == [], result
    assert "exact version" in result["loose"] and result["question"], result
    assert "npm:evil@1.0.0 is on the list of known malicious packages (MAL-2026-1)" in result["refused"], result
    assert result["sent"] == [
        ["ct1/packages/check", {"specs": ["npm:evil@1.0.0"]}], ["ct1/packages/check", {"specs": ["npm:left-pad@1.3.0"]}],
        ["ct1/packages/allow", {"specs": ["npm:evil@1.0.0"], "confirm": True, "everywhere": True}],
        ["ct1/packages/forget", {"specs": ["npm:left-pad"], "project": "/home/u/proj"}],
        ["ct1/defaults", {"key": "package_registries", "value": {"mirror.example.org": "pypi"}, "confirm": True}],
        ["ct1/packages/update", {}]], result["sent"]


@NODE
def test_a_host_without_the_list_says_so_first_and_fetches_it_from_the_check(tmp_path):
    none = {**STATUS, "present": False, "entries": {}, "total": 0, "generated": None, "age_days": None,
            "sync": {**STATUS["sync"], "last_ok": None, "error": "offline"}}
    result = page(tmp_path, none, {}, forget="false")
    first = result["first"]
    assert "ct1 has no list of known malicious packages yet" in first and "The last refresh failed: offline" in first
    assert "No package is allowed." in first, first
    assert result["clean"].startswith("npm:left-pad@1.3.0: not checked"), "never 'not on the list' without a list"
    assert result["checkButtons"] == ["Update the list and check again"], result
    assert result["afterFix"] == "npm:left-pad@1.3.0: not on the list", result
    assert ["ct1/packages/update", {}] in result["sent"], result
