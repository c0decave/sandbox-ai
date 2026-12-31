"""Dead-end round R27 (pages B, pass 3) on the web page:

- Give to a running sandbox… of a VPN, an identity or a publish login with no kept session running there said "No
  sandbox runs on {host}." and nothing to press; an MCP server's Attach to… with no kept agent start was greyed "no
  kept agent start on this host". Now "Start one with it…": the new start's form of that host, with the option
  (--vpn PROFILE, --identity NAME, --publish KIND, --mcp NAME) in its Options - the start is the human's.
- A kept session that runs (or is paused, or orphaned) had no Delete on its row (R26 handover: the app's Delete stops
  and deletes it after one question); now its row has Delete…, asked once, then stop and delete there."""
import shutil

import pytest

from test_web import FAKE_DOM, run_driver

NODE = pytest.mark.skipif(not shutil.which("node"), reason="needs node")

DRIVER = FAKE_DOM + r"""
const buttonIn = (node, text) => node.all().find(n => n.tagName === "button" && n.textContent === text && !n.hidden);
const posts = () => calls.filter(c => c.method === "POST").map(c => [c.path, JSON.parse(c.body || "{}")]);
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }];', context);
  vm.runInContext('show = (page) => { globalThis.__shown = page; }', context);
  answer = (method, path) => path === "/api/hosts/ct1/starts" ? [] : path.endsWith("/keep") ? { items: [] } : { output: "ok" };
  // Give to a running sandbox… of an identity, nothing running there
  const cell = vm.runInContext('el("td", { class: "actions" })', context);
  const give = vm.runInContext('notWhileRunning', context)("identities", "work", "ct1");
  cell.append(give); main.append(cell);
  give.fire("click"); await settle();
  result.none = cell.textContent;
  const start = buttonIn(cell, "Start one with it…");
  result.offered = Boolean(start);
  if (start) { start.fire("click"); await settle(); }
  result.wanted = vm.runInContext('state.startWith', context);
  result.shown = context.__shown;
  // Attach to… of an MCP server, no kept agent start there
  vm.runInContext('state.startWith = null; globalThis.__shown = null;', context);
  const controls = vm.runInContext('attachControls({ name: "mcp-demo", host: "ct1", kind: "mcp", state: "running" }, [], null)', context);
  const box = vm.runInContext('el("div", {})', context);
  for (const node of controls) box.append(node);
  main.append(box);
  const attach = buttonIn(box, "Start one with it…");
  result.attach = Boolean(attach) && !attach.disabled;
  if (attach) { attach.fire("click"); await settle(); }
  result.attachWanted = vm.runInContext('state.startWith', context);
  // Delete… of a kept session that runs: one question, then stop and delete
  const row = vm.runInContext('startRow({ host: "ct1", name: "web", agent: "codex", kind: "session", state: "running", keep: true, attachable: false, workspace: "/w" }, [], __main, [])', context);
  main.append(row);
  const remove = row.all().find(n => n.tagName === "button" && (n.attributes["aria-label"] || "").startsWith("Delete web"));
  result.remove = Boolean(remove);
  if (remove) {
    remove.fire("click"); await settle();
    result.question = row.textContent;
    buttonIn(row, "Yes, stop and delete it").fire("click"); await settle();
  }
  result.posts = posts().map(([path, body]) => [path, body.confirm === true, body.stop === true]);
  // a stopped one keeps its own Delete; a run without a kept start gets none
  const stopped = vm.runInContext('startRow({ host: "ct1", name: "old", agent: "codex", kind: "session", state: "stopped", keep: true, workspace: "/w" }, [], __main, [])', context);
  result.stopped = stopped.all().filter(n => n.tagName === "button").map(n => n.attributes["aria-label"] || n.textContent).filter(t => t.startsWith("Delete"));
  const run = vm.runInContext('startRow({ host: "ct1", name: "r1", agent: "codex", kind: "run", state: "running", keep: false, workspace: "/w" }, [], __main, [])', context);
  result.run = run.all().filter(n => n.tagName === "button").map(n => n.attributes["aria-label"] || n.textContent).filter(t => t.startsWith("Delete"));
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.fixture(scope="module")
def result(tmp_path_factory):
    return run_driver(tmp_path_factory.mktemp("r27"), DRIVER, "r27")


@NODE
def test_give_by_restart_with_nothing_running_offers_a_start_with_it(result):
    assert "No sandbox runs on ct1" in result["none"] and result["offered"], result
    assert result["wanted"] == {"host": "ct1", "words": ["--identity", "work"]} and result["shown"] == "starts"


@NODE
def test_attach_with_no_kept_start_offers_a_start_with_the_server(result):
    assert result["attach"], "it was greyed: no kept agent start on this host"
    assert result["attachWanted"] == {"host": "ct1", "words": ["--mcp", "demo"]}


@NODE
def test_a_running_session_is_stopped_and_deleted_after_one_question(result):
    assert result["remove"], "no Delete on the row of a session that runs"
    assert "now and delete it with its kept HOME" in result["question"], result["question"][-300:]
    # (one request: the service stops it, then deletes it - R28's Delete, which this round's own button duplicated)
    assert result["posts"] == [["/api/hosts/ct1/starts/web/delete", True, True]]
    assert len(result["stopped"]) == 1 and result["run"] == [], (result["stopped"], result["run"])


START_FORM_DRIVER = FAKE_DOM + r"""
(async () => {
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }];', context);
  answer = (method, path) => (method === "GET" ? (path.endsWith("/presets") || path.endsWith("/llm") || path.endsWith("/mcp") || path.endsWith("/vpn") ? [] : {}) : { output: "ok" });
  vm.runInContext('state.startWith = { host: "ct1", words: ["--vpn", "home office"] }', context);
  const card = vm.runInContext('el("div", { class: "card" })', context), heading = vm.runInContext('el("h2", {})', context);
  main.append(heading, card);
  await vm.runInContext('drawStartForm', context)(card, heading, "ct1");
  await settle();
  const options = card.all().find(n => n.attributes && n.attributes.id === "options");
  console.log(JSON.stringify({ options: options ? options.value : null, left: vm.runInContext('state.startWith', context) }));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_the_start_form_takes_what_the_page_could_not_give(tmp_path):
    form = run_driver(tmp_path, START_FORM_DRIVER, "r27-form")
    assert form["options"] == '--vpn "home office"' and form["left"] is None, form
