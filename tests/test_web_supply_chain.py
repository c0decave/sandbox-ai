"""The supply-chain check in the web interface (sandbox-ai supply-chain check on a host): one fixed command per request,
offline unless the body says online and carries the confirmation, the answer checked and bounded, an older sandbox-ai
told as an update, and the card on the Projects page (in node with a small stand-in for the DOM). The command itself is
faked: the answers below are its documented JSON."""
import importlib.util
import json
from pathlib import Path
import shutil

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("test_web_for_supply_chain", ROOT / "tests" / "test_web.py")
T = importlib.util.module_from_spec(spec)
spec.loader.exec_module(T)
w = T.w

SAMPLE = {
    "version": 1, "directory": "/srv/app", "checked": "2026-12-05T10:00:00Z", "online": False,
    "files": ["package-lock.json", "requirements.txt", ".github/workflows/ci.yml"], "packages": {"npm": 120, "pypi": 4},
    "findings": [
        {"id": "a", "severity": "note", "kind": "install-script", "ecosystem": "npm", "package": "esbuild",
         "version": "0.19.0", "file": "package-lock.json", "line": 812, "why": "runs a script at install",
         "fix": "npm ci --ignore-scripts"},
        {"id": "b", "severity": "warn", "kind": "unpinned", "ecosystem": "pypi", "package": "requests", "version": "",
         "file": "requirements.txt", "line": 3, "why": "no version is pinned", "fix": "requests==2.32.3"},
        {"id": "c", "severity": "block", "kind": "malicious", "ecosystem": "npm", "package": "evil-pkg",
         "version": "1.0.0", "file": "package-lock.json", "line": 40, "why": "on the list of malicious packages",
         "fix": "remove it"},
        {"id": "SC004", "severity": "warn", "kind": "ci-pipe-to-shell", "ecosystem": "github-actions", "package": "",
         "version": "", "file": ".github/workflows/ci.yml", "line": 12, "why": "curl | sh in a step",
         "fix": "download, check, run"}],
    "summary": {"block": 1, "warn": 2, "note": 1}, "notes": ["offline: no registry was asked"]}
COMMAND = ("supply-chain", "check")


@pytest.fixture
def logged_in(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_DATA_HOME", "data")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    monkeypatch.setattr(w, "SCRYPT", T.FAST)
    secret = T.add_user()
    runner = T.FakeRunner({COMMAND: (0, json.dumps(SAMPLE), "")})
    svc = T.service(runner)
    _, headers, body = T.login(svc, secret)
    ok = {**T.HEADERS, "Cookie": T.cookie_of(headers), "X-CSRF-Token": body["csrf"]}

    def call(method, path, data=None):
        status, _, out = svc.handle(method, path, ok, json.dumps(data).encode() if data is not None else b"",
                                    "192.0.2.1")
        return status, json.loads(out)
    call.runner, call.svc = runner, svc
    return call


def last(call):
    return call.runner.calls[-1]


def test_the_check_is_offline_and_the_findings_come_worst_first(logged_in):
    status, out = logged_in("POST", "/api/hosts/ct1/supply-chain", {"path": "/srv/app"})
    assert status == 200
    assert last(logged_in) == ("ct1", ["supply-chain", "check", "/srv/app", "--json", "--fail-on", "never"])
    assert [f["severity"] for f in out["findings"]] == ["block", "warn", "warn", "note"]
    assert out["summary"] == {"block": 1, "warn": 2, "note": 1} and out["online"] is False
    assert out["packages"] == {"npm": 120, "pypi": 4} and out["notes"] == ["offline: no registry was asked"]
    assert out["findings"][0]["package"] == "evil-pkg" and out["findings"][0]["line"] == 40
    status, _ = logged_in("POST", "/api/hosts/local/supply-chain", {"path": "/srv/app"})
    assert status == 200 and last(logged_in)[0] == "local"


def test_online_needs_the_confirmation_and_says_what_leaves_the_host(logged_in):
    calls = len(logged_in.runner.calls)
    status, out = logged_in("POST", "/api/hosts/ct1/supply-chain", {"path": "/srv/app", "online": True})
    assert status == 400 and out["confirm"] == "supply-chain-online" and "osv.dev" in out["error"]
    assert len(logged_in.runner.calls) == calls, "nothing runs without the confirmation"
    status, out = logged_in("POST", "/api/hosts/ct1/supply-chain", {"path": "/srv/app", "online": True, "confirm": True})
    assert status == 200
    assert last(logged_in)[1] == ["supply-chain", "check", "/srv/app", "--json", "--fail-on", "never", "--online"]
    status, _ = logged_in("POST", "/api/hosts/ct1/supply-chain", {"path": "/srv/app", "online": "yes", "confirm": True})
    assert status == 400
    status, _ = logged_in("POST", "/api/hosts/ct1/supply-chain", {"path": "/srv/app", "online": False, "confirm": True})
    assert status == 200 and "--online" not in last(logged_in)[1], "confirm alone never goes online"


@pytest.mark.parametrize("path", [None, "", "relative", "/a/../etc", "-x", "/a\nb", 5, ["/srv/app"]])
def test_a_project_is_an_absolute_path_without_dots(logged_in, path):
    calls = len(logged_in.runner.calls)
    status, _ = logged_in("POST", "/api/hosts/ct1/supply-chain", {"path": path})
    assert status == 400 and len(logged_in.runner.calls) == calls


def test_a_finding_at_the_fail_level_still_has_its_answer(logged_in):
    logged_in.runner.answers[COMMAND] = (1, json.dumps(SAMPLE), "")
    status, out = logged_in("POST", "/api/hosts/ct1/supply-chain", {"path": "/srv/app"})
    assert status == 200 and out["summary"]["block"] == 1


def test_errors_and_an_older_sandbox_ai(logged_in):
    logged_in.runner.answers[COMMAND] = (2, "", "sandbox-ai: error: argument command: invalid choice: 'supply-chain'")
    for host in ("local", "ct1"):
        status, out = logged_in("POST", f"/api/hosts/{host}/supply-chain", {"path": "/srv/app"})
        assert status == 409 and out["code"] == "host-too-old" and "supply-chain" in out["error"], (host, out)
    assert "0.2.71" in logged_in("POST", "/api/hosts/local/supply-chain", {"path": "/srv/app"})[1]["error"]
    logged_in.runner.answers[COMMAND] = (2, "", "supply-chain: not a folder: /nope")
    status, out = logged_in("POST", "/api/hosts/ct1/supply-chain", {"path": "/nope"})
    assert status == 502 and "not a folder" in out["error"]
    logged_in.runner.answers[COMMAND] = (0, "not json", "")
    status, _ = logged_in("POST", "/api/hosts/ct1/supply-chain", {"path": "/srv/app"})
    assert status == 502
    logged_in.runner.answers[COMMAND] = (0, json.dumps({**SAMPLE, "version": 2}), "")
    status, out = logged_in("POST", "/api/hosts/ct1/supply-chain", {"path": "/srv/app"})
    assert status == 502 and "version 1" in out["error"]
    logged_in.runner.answers[COMMAND] = (255, "", "ssh: connect to host ct1: No route to host")
    status, out = logged_in("POST", "/api/hosts/ct1/supply-chain", {"path": "/srv/app"})
    assert status == 502 and out["code"] == "host-unreachable"


def test_the_answer_is_checked_and_bounded(logged_in):
    odd = json.loads(json.dumps(SAMPLE))
    odd["findings"] = ["x", 5, {"severity": "catastrophic", "package": ["a"], "line": True, "why": "w\x1b[2J"},
                       {"severity": "block", "package": "p" * 5000, "line": -4, "fix": "f" * 5000, "file": {"a": 1}}]
    odd["summary"] = {"block": "many", "warn": True, "note": -1}
    odd["files"], odd["packages"], odd["notes"] = ["a", 5], {"npm": "x", "pypi": 4, "go": True}, ["n", {"x": 1}]
    logged_in.runner.answers[COMMAND] = (0, json.dumps(odd), "")
    status, out = logged_in("POST", "/api/hosts/ct1/supply-chain", {"path": "/srv/app"})
    assert status == 200
    assert [f["severity"] for f in out["findings"]] == ["block", "note"]
    assert len(out["findings"][0]["package"]) == 300 and len(out["findings"][0]["fix"]) == 2000
    assert out["findings"][0]["line"] is None and out["findings"][0]["file"] == ""
    assert "\x1b" not in out["findings"][1]["why"] and out["findings"][1]["package"] == ""
    assert out["summary"] == {"block": 1, "warn": 0, "note": 1}
    assert out["files"] == ["a"] and out["packages"] == {"pypi": 4} and out["notes"] == ["n"]
    odd["findings"] = [{"severity": "note", "package": f"p{n}"} for n in range(w.SUPPLY_FINDINGS + 10)]
    logged_in.runner.answers[COMMAND] = (0, json.dumps(odd), "")
    _, out = logged_in("POST", "/api/hosts/ct1/supply-chain", {"path": "/srv/app"})
    assert len(out["findings"]) == w.SUPPLY_FINDINGS and out["truncated"] is True


def test_one_check_runs_on_a_host_at_a_time_and_the_next_one_is_told_to_wait(logged_in):
    """Review 3: every request started a process that reads a whole project (up to minutes, a lot of memory): many at
    once were a way to exhaust the host."""
    inside, base, first = [], logged_in.runner, []

    def runner(host, args, timeout=120, input=None):
        if args[:1] == ["supply-chain"] and not first:
            first.append(host)
            inside.append(logged_in("POST", f"/api/hosts/{host}/supply-chain", {"path": "/srv/other"}))
            inside.append(logged_in("POST", "/api/hosts/ct2/supply-chain", {"path": "/srv/other"}))
        return base(host, args, timeout, input)
    logged_in.svc.api.runner = runner
    assert logged_in("POST", "/api/hosts/ct1/supply-chain", {"path": "/srv/app"})[0] == 200
    (same_status, same), (other_status, _) = inside
    assert same_status == 409 and same["code"] == "busy", "the same host: wait for its end"
    assert other_status == 200, "another host's check is no business of this one"
    assert logged_in("POST", "/api/hosts/ct1/supply-chain", {"path": "/srv/app"})[0] == 200, "the place is free again"
    base.answers[COMMAND] = (2, "", "supply-chain: not a folder: /nope")
    assert logged_in("POST", "/api/hosts/ct1/supply-chain", {"path": "/nope"})[0] == 502
    base.answers[COMMAND] = (0, json.dumps(SAMPLE), "")
    assert logged_in("POST", "/api/hosts/ct1/supply-chain", {"path": "/srv/app"})[0] == 200, "a failure frees it too"


def test_the_online_reason_is_in_the_confirmation_table():
    assert "supply-chain-online" in w.NEEDS_CONFIRM and "osv.dev" in w.NEEDS_CONFIRM["supply-chain-online"]


DRIVER = T.FAKE_DOM + r"""
const byId = (id) => document.getElementById(id);
const confirmText = (node) => { const c = node.all().find(n => n.className === "confirm"); return c ? c.textContent : null; };
const posts = () => calls.filter(c => c.method !== "GET").map(c => [c.path, JSON.parse(c.body)]);
const rowsOf = (node) => node.all().filter(n => n.tagName === "tr").slice(1);
(async () => {
  const result = {};
  const copied = [];
  context.navigator = { clipboard: { writeText: async (text) => { copied.push(text); } } };
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "ct1"; state.page = "projects"; state.hosts = [{ name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }];', context);
  const sample = __SAMPLE__;
  let reply = sample;
  answer = (method, path, sent) => path.endsWith("/projects") ? [{ path: "/srv/app/.sandbox-ai.json", state: "trusted" }]
    : path.endsWith("/supply-chain") ? reply : { output: "" };
  await vm.runInContext("pages.projects(__main)", context); await settle();
  const card = main.all().find(n => n.tagName === "div" && n.className === "card" && n.textContent.startsWith("Supply chain"));
  result.hasCard = Boolean(card);
  const trusted = main.all().filter(n => n.tagName === "tr").find(n => n.textContent.includes("/srv/app/.sandbox-ai.json"));
  result.trustedButtons = trusted.all().filter(n => n.tagName === "button").map(n => n.textContent);
  result.initialResult = byId("supply-result").children.length;
  // Check with no folder does nothing
  button(card, "Check").fire("click"); await settle();
  result.noFolder = calls.filter(c => c.method === "POST").length;
  byId("supply-path").value = "/srv/app";
  button(card, "Check").fire("click"); await settle();
  result.offline = posts();
  result.summary = byId("supply-chain").all().filter(n => n.tagName === "p")[0].textContent;
  result.rows = rowsOf(byId("supply-chain")).map(r => r.all().filter(n => n.tagName === "td").map(n => n.textContent));
  result.severityClasses = rowsOf(byId("supply-chain")).map(r => r.all().filter(n => n.tagName === "td")[0].className);
  // the filter
  const filter = byId("supply-filter");
  result.filterOptions = filter.all().filter(n => n.tagName === "option").map(n => n.textContent);
  filter.value = "warn"; filter.fire("change");
  result.warnRows = rowsOf(byId("supply-chain")).map(r => r.all().filter(n => n.tagName === "td")[2].textContent);
  result.warnSummary = byId("supply-chain").all().filter(n => n.tagName === "p")[0].textContent;
  filter.value = "block"; filter.fire("change");
  result.blockRows = rowsOf(byId("supply-chain")).length;
  button(byId("supply-chain"), "Copy as text").fire("click"); await settle();
  result.copied = copied.slice();
  filter.value = "all"; filter.fire("change");
  // Check online…: asked in place, nothing sent before the yes
  calls.length = 0;
  button(card, "Check online…").fire("click");
  result.asked = [confirmText(card), calls.length];
  button(card, "Yes, check online").fire("click"); await settle();
  result.online = posts();
  // the trusted project's own button: its folder, offline
  calls.length = 0;
  button(trusted, "Supply chain").fire("click"); await settle();
  result.fromTrusted = [byId("supply-path").value, posts()];
  // errors: an older sandbox-ai
  reply = { __status: 409, __error: "sandbox-ai on ct1 does not know the supply-chain check (it came with 0.2.71): update it", __code: "host-too-old", __params: { host: "ct1", version: "0.2.60", what: "the supply-chain check" } };
  button(card, "Check").fire("click"); await settle();
  result.error = byId("supply-result").textContent;
  // a clean project
  reply = Object.assign({}, sample, { findings: [], summary: { block: 0, warn: 0, note: 0 }, notes: [] });
  button(card, "Check").fire("click"); await settle();
  result.clean = byId("supply-result").textContent;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
""".replace("__SAMPLE__", json.dumps(w.clean_supply_chain(SAMPLE)))  # (as the route gives it: worst first)


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_projects_page_checks_the_supply_chain_of_a_project(tmp_path):
    """The Projects page's Supply chain card (app.js in node): Check sends the folder offline; the table lists the
    findings worst first with their fix, the filter narrows it, Copy as text gives what is shown; Check online… asks in
    the row first, naming the folder, the registries and osv.dev, and sends it confirmed only after the yes; a trusted
    project has a Supply chain button of its own; an older sandbox-ai and a clean project are said."""
    result = T.run_driver(tmp_path, DRIVER, "supply")
    assert result["hasCard"] and result["initialResult"] == 0 and result["noFolder"] == 0
    assert result["trustedButtons"] == ["Review", "Check rulesets", "Supply chain", "Forget…"]
    assert result["offline"] == [["/api/hosts/ct1/supply-chain", {"path": "/srv/app"}]]
    assert result["summary"].startswith("1 blocking, 2 warnings, 1 notes in 124 packages of 3 files")
    assert "offline: nothing left this host" in result["summary"]
    assert [r[0] for r in result["rows"]] == ["Block", "Warning", "Warning", "Note"]
    assert result["rows"][0][1:] == ["malicious package", "evil-pkg 1.0.0", "package-lock.json:40",
                                     "on the list of malicious packages", "remove it"]
    assert result["severityClasses"] == ["status-bad", "status-warn", "status-warn", ""]
    assert result["filterOptions"] == ["All findings", "Blocking only", "Warnings only", "Notes only"]
    assert result["warnRows"] == ["requests", ""]
    assert "2 of 4 listed" in result["warnSummary"] and result["blockRows"] == 1
    text = result["copied"][0]
    assert "Supply chain: /srv/app on ct1" in text and "evil-pkg 1.0.0" in text and "requests" not in text
    assert "Fix: remove it" in text
    asked, sent = result["asked"]
    assert sent == 0 and "/srv/app" in asked and "osv.dev" in asked and "ct1" in asked
    assert result["online"] == [["/api/hosts/ct1/supply-chain", {"path": "/srv/app", "online": True, "confirm": True}]]
    assert result["fromTrusted"] == ["/srv/app", [["/api/hosts/ct1/supply-chain", {"path": "/srv/app"}]]]
    assert "0.2.71" in result["error"]
    assert "Nothing found: no risky package or CI step." in result["clean"]
