"""Approvals review 2026-12-21 r3 L1/L4 (web): a question that may be allowed only once lost "Deny for this run" -
its one Deny was "Deny once" and the agent asked again and again (the app and the notification always offer a deny
for the run: a deny is no allow cap). And in a focused row Enter did nothing (the app's Enter gives the highlighted
answer), Esc kept the row's selection."""
import shutil

import pytest

from test_web import FAKE_DOM, run_driver
from test_web_hosts_reviews import bare

DRIVER = FAKE_DOM + r"""
const rows = () => body.all().filter(n => n.attributes["data-id"]);
const row = (id) => rows().find(r => r.attributes["data-id"] === id);
const buttons = (r) => r.all().filter(n => n.tagName === "button").map(b => b.textContent);
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.page = "approvals"; state.host = "local";', context);
  const q = (id, extra) => Object.assign({ host: "local", id, run: "r1", sandbox: "web", kind: "connect", question: `connect to ${id}`, seconds_left: 40, max_scope: "always", state: "open" }, extra);
  let open = [q("1-1", { kind: "http", question: "POST https://x.org/", max_scope: "once" }), q("1-2"), q("1-3"), q("1-4", { max_scope: "once" })];
  answer = (method, path) => {
    if (method === "GET" && path === "/api/approvals") return { questions: open, errors: {} };
    if (method === "GET" && path === "/api/approvals/all") return { questions: open, errors: {} };
    if (method === "GET") return {};
    open = open.filter(x => path !== `/api/hosts/local/approvals/${x.id}`);
    return { output: "done" };
  };
  await vm.runInContext("pages.approvals(__main)", context); await settle();
  result.onceOnly = buttons(row("1-1"));
  result.keys = [row("1-2").getAttribute("aria-keyshortcuts"), row("1-2").getAttribute("title")];
  row("1-1").fire("keydown", { key: "d" }); await settle();
  row("1-2").fire("keydown", { key: "Enter" }); await settle();
  row("1-4").fire("keydown", { key: "Enter" }); await settle();
  const box = row("1-3").box; box.checked = true; box.fire("change"); await settle();
  row("1-3").fire("keydown", { key: "Escape" }); await settle();
  result.unticked = !row("1-3").box.checked && !vm.runInContext('approvalsView.selected.size', context);
  result.posts = calls.filter(c => c.method === "POST").map(c => [c.path, JSON.parse(c.body)]);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_deny_for_the_run_is_always_offered_and_enter_gives_the_highlighted_answer(tmp_path):
    result = run_driver(tmp_path, DRIVER, "row-keys")
    assert "Deny for this run" in result["onceOnly"] and "Deny once" in result["onceOnly"], result["onceOnly"]
    assert result["keys"] == ["Enter a r p d Escape", "Enter: the highlighted answer, a: allow once, r: allow for "
                              "this run, p: allow always, d: deny for this run, Esc: clear the selection"]
    assert bare(result["posts"]) == [["/api/hosts/local/approvals/1-1", {"decision": "deny", "scope": "run"}],
                                     ["/api/hosts/local/approvals/1-2", {"decision": "allow", "scope": "run"}],
                                     ["/api/hosts/local/approvals/1-4", {"decision": "allow", "scope": "once"}]]
    assert result["unticked"] is True
