"""Approvals review 2026-12-21 r3 M6: the web's answer to a row it shows as open goes with --open-only where the
host's sandbox-ai knows it (this machine, or a host known to be as new as RESTART_ANSWERS_SINCE), so an answer
given elsewhere meanwhile is never changed from here; the page says No longer open. An older host, or one of
unknown version, gets the answer as before."""
import shutil

import pytest

import test_web as tw
from test_web import FAKE_DOM, logged_in, run_driver  # noqa: F401  (a fixture)

w = tw.w


def known(monkeypatch, version):
    hosts = w.module("hosts")
    key = tuple(int(p) for p in version.split(".")) if version else None
    monkeypatch.setattr(hosts, "known_version", lambda name, path=None: (version, key) if name == "ct1" and version
                        else (None, None))


@pytest.mark.parametrize("version, sent", [("0.2.89", True), ("0.2.85", False), (None, False)])
def test_an_open_row_is_answered_open_only_where_the_host_knows_it(logged_in, monkeypatch, version, sent):
    known(monkeypatch, version)
    status, out = logged_in("POST", "/api/hosts/ct1/approvals/1700000000-1-2",
                            {"decision": "deny", "scope": "run", "open_only": True})
    assert status == 200, out
    assert ("--open-only" in logged_in.runner.calls[-1][1]) is sent, logged_in.runner.calls[-1]
    status, out = logged_in("POST", "/api/hosts/ct1/approvals/1700000000-1-2", {"decision": "deny", "open_only": 1})
    assert status == 400


DRIVER = FAKE_DOM + r"""
(async () => {
  const result = { sent: [] };
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.page = "approvals"; state.host = "local";', context);
  const open = [{ host: "local", id: "1-1", run: "r", sandbox: "r", kind: "connect", question: "connect to x.example:443",
    state: "open", seconds_left: 30, max_scope: "always" }];
  answer = (method, path, sent) => {
    if (method === "GET") return { questions: open, errors: {} };
    result.sent.push(typeof sent === "string" ? JSON.parse(sent) : sent);
    const e = new Error("no open question 1-1: it was answered meanwhile or is gone"); e.status = 400; return e;
  };
  await vm.runInContext("pages.approvals(__main)", context);
  const row = body.all().find(n => n.attributes["data-id"] === "1-1");
  row.all().find(n => n.tagName === "button" && n.textContent === "Deny for this run").fire("click");
  await new Promise(r => setTimeout(r, 50));
  const note = main.all().find(n => (n.className || "").includes("approval-note"));
  result.note = note ? note.textContent : "";
  result.bad = main.all().some(n => (n.className || "").includes("status-bad"));
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_page_sends_open_only_for_an_open_row_and_says_no_longer_open(tmp_path):
    result = run_driver(tmp_path, DRIVER, "open-only")
    assert result["sent"] and result["sent"][0].get("open_only") is True
    assert "No longer open" in result["note"] and not result["bad"], result
