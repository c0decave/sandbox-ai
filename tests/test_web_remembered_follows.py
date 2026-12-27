"""Review 2026-12-21 r3 L3 (web): the Remembered answers were read on a click only - an Allow always or Block always
given on the page then left them out until the next click. Shown once, they are read again after such an answer."""
import shutil

import pytest

from test_web import FAKE_DOM, run_driver

DRIVER = FAKE_DOM + r"""
const rows = () => body.all().filter(n => n.attributes["data-id"]);
const row = (id) => rows().find(r => r.attributes["data-id"] === id);
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.page = "approvals"; state.host = "local"; state.hosts = [{ name: "local", kind: "local" }];', context);
  const q = (id, extra) => Object.assign({ host: "local", id, run: "r1", sandbox: "web", kind: "connect", question: `connect to ${id}`, seconds_left: 40, max_scope: "always", state: "open" }, extra);
  let open = [q("1-1"), q("1-2")];
  answer = (method, path) => {
    if (method === "GET" && path === "/api/approvals") return { questions: open, errors: {} };
    if (method === "GET" && path === "/api/approvals/all") return { questions: open, errors: {} };
    if (method === "GET" && path.endsWith("/remembered")) return { "/srv/app": { hosts: [], tcp: [] } };
    if (method === "GET") return {};
    open = open.filter(x => path !== `/api/hosts/local/approvals/${x.id}`);
    return { output: "done" };
  };
  const remembered = () => calls.filter(c => c.method === "GET" && c.path.endsWith("/remembered")).length;
  await vm.runInContext("pages.approvals(__main)", context); await settle();
  button(row("1-2"), "Allow always").fire("click"); await settle();
  result.notShown = remembered();
  button(main, "Remembered answers").fire("click"); await settle();
  result.shown = remembered();
  button(row("1-1"), "Allow always").fire("click"); await settle();
  result.after = remembered();
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_remembered_answers_shown_are_read_again_after_an_always_answer(tmp_path):
    result = run_driver(tmp_path, DRIVER, "remembered-follows")
    assert result == {"notShown": 0, "shown": 1, "after": 2}, result


KEPT_DRIVER = FAKE_DOM + r"""
(async () => {
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.page = "approvals"; state.host = "local"; state.hosts = [{ name: "local", kind: "local" }];', context);
  const q = (id, result) => ({ host: "local", id, run: "r1", sandbox: "web", kind: "connect", question: `connect to ${id}`, max_scope: "always", state: "refused", answerable: false, result, actions: ["allow", "ask-again"] });
  const past = [q("2-1", { decision: "deny", scope: "run", kept: "always" }), q("2-2", { decision: "deny", scope: "run" })];
  answer = (method, path) => method === "GET" && path.startsWith("/api/approvals") ? { questions: path.endsWith("/all") ? past : [], errors: {} } : {};
  await vm.runInContext("pages.approvals(__main)", context); await settle();
  main.all().filter(n => n.attributes.role === "tab").find(t => t.textContent.startsWith("Refused")).fire("click"); await settle();
  const row = (id) => body.all().find(n => n.attributes["data-id"] === id);
  console.log(JSON.stringify({ kept: row("2-1").textContent, run: row("2-2").textContent }));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_an_answer_the_project_keeps_is_listed_as_always(tmp_path):
    """r3 L2 on the web: Block always was listed "refused (for the rest of this run)"."""
    result = run_driver(tmp_path, KEPT_DRIVER, "kept-listed")
    assert "always (remembered for the project)" in result["kept"], result
    assert "for the rest of this run" in result["run"] and "always (remembered" not in result["run"], result
