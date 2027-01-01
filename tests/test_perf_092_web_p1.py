"""Performance round 0.2.92 (web, p1), measured in Chromium over CDP against the service with 1500 starts on one host:
every 5-second poll of the Sessions page laid the whole table out anew (330-450 ms of the page's main thread, 3351 new
nodes each time) because the 1100 fold buttons and the host's header were written again with what they said already;
and a tab in the background read its host's safeguards every 10 s (a command there) for toasts nobody saw. Structural
guards, no clock: what an unchanged poll writes into the table, which commands a background tab asks for."""
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "sandbox" / "web" / "app.js"
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_web import FAKE_DOM  # noqa: E402

NODE = pytest.mark.skipif(not shutil.which("node"), reason="needs node")


def run_node(tmp_path, source, name):
    driver = tmp_path / f"{name}.js"
    driver.write_text(FAKE_DOM + source)
    done = subprocess.run(["node", str(driver), str(APP)], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


# -- the Sessions page: a poll that finds the same starts writes nothing into the table -------------------------------

STARTS_DRIVER = r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "local"; state.hosts = [{ name: "local", kind: "local" }];', context);
  vm.runInContext('state.page = "starts"; state.startsHost = "local";', context);
  // 60 starts: every 10th names an MCP server that does not run (a note below it: a fold button), every 7th a team
  let starts = Array.from({ length: 60 }, (_, i) => ({ name: `s${i}`, id: `s${i}-1`, run: `run${i}`, agent: "claude", kind: "session",
    state: ["running", "stopped", "paused"][i % 3], workspace: `/home/alice/p${i}`, keep: true, backend: "podman", directory: `/d/${i}`,
    mcp: i % 10 === 0 ? ["playwright"] : [], teams: i % 7 === 0 ? ["t1"] : [] }));
  answer = (method, path) => path === "/api/hosts/local/starts" ? starts : path === "/api/approvals" ? { questions: [], errors: {}, age: {} } : [];
  await vm.runInContext("pages.starts(__main)", context); await settle();
  const folds = () => main.all().filter(n => n.tagName === "button" && (n.className || "").split(" ").includes("fold"));
  result.folds = folds().length;
  const drawn = new Map(folds().map(b => [b, b.children[0]]));
  // what the next poll writes: attributes and texts, counted per element
  const writes = [];
  const setAttribute = Node.prototype.setAttribute;
  Node.prototype.setAttribute = function (k, v) { writes.push(`${this.tagName}.${k}`); return setAttribute.call(this, k, v); };
  const text = Object.getOwnPropertyDescriptor(Node.prototype, "textContent");
  Object.defineProperty(Node.prototype, "textContent", { get: text.get, set(v) { writes.push(`${this.tagName}.text`); text.set.call(this, v); }, configurable: true });
  await vm.runInContext("refreshStarts(__main, true)", context); await settle();
  result.same_writes = writes.splice(0);
  result.kept = folds().every(b => drawn.get(b) === b.children[0]);
  // a start that ends: its host's counts change, and what changed is written (and only that)
  starts = starts.slice(1);
  await vm.runInContext("refreshStarts(__main, true)", context); await settle();
  result.changed_writes = writes.splice(0);
  result.counts = main.all().filter(n => (n.className || "").split(" ").includes("host-counts")).map(n => n.textContent);
  // a fold clicked: it says so at once (aria-expanded), the table laid out anew
  const fold = folds()[1];
  const before = fold.attributes["aria-expanded"];
  fold.fire("click"); await settle();
  result.folded = [before, fold.attributes["aria-expanded"]];
  Node.prototype.setAttribute = setAttribute;
  Object.defineProperty(Node.prototype, "textContent", text);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_an_unchanged_poll_writes_nothing_into_the_starts_table(tmp_path):
    seen = run_node(tmp_path, STARTS_DRIVER, "starts")
    assert seen["folds"] >= 6, seen  # (the host's and each start with a note below it)
    # 1500 starts: 1100 fold buttons and the header written again, every 5 s - the whole table laid out anew
    assert seen["same_writes"] == [], seen["same_writes"][:20]
    assert seen["kept"], "a fold button's drawing was made anew by a poll that changed nothing"
    assert "span.text" in seen["changed_writes"] and seen["counts"][0].startswith("59 "), seen
    assert seen["folded"] == ["true", "false"], seen


def test_fold_buttons_and_host_headers_write_only_what_changed():
    source = APP.read_text()
    fold = source[source.index("function showFold("):source.index("function hostAnswerText(")]
    assert "button.foldShown === shown" in fold and fold.index("button.foldShown === shown") < fold.index("setAttribute")
    header = source[source.index("function hostHeader("):source.index("function layoutStarts(")]
    assert ".textContent =" not in header and "keepText(group.counts" in header, header


# -- a tab in the background reads no safeguards; shown again, it reads them at once ----------------------------------

HIDDEN_DRIVER = r"""
(async () => {
  const result = {};
  answer = (method, path) => path.endsWith("/safeguards") ? [] : path.endsWith("/defaults") ? { values: {} } : [];
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "local"; state.page = "hosts";', context);
  const asked = () => calls.splice(0).map(c => c.path).filter(p => p.includes("/safeguards"));
  document.hidden = true;
  for (let i = 0; i < 4; i++) { await vm.runInContext("pollSafeguards()", context); await settle(); }
  result.hidden = asked();
  document.hidden = false;
  for (const f of document.listeners.visibilitychange || []) f({});
  await settle();
  result.shown_again = asked();
  for (const f of document.listeners.visibilitychange || []) f({});  // (shown once more: nothing was left out)
  await settle();
  result.again = asked();
  for (let i = 0; i < 4; i++) { await vm.runInContext("pollSafeguards()", context); await settle(); }
  result.shown = asked();
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_a_background_tab_reads_no_safeguards_and_reads_them_when_shown_again(tmp_path):
    seen = run_node(tmp_path, HIDDEN_DRIVER, "hidden-safeguards")
    assert seen["hidden"] == [], seen
    assert seen["shown_again"] == ["/api/hosts/local/safeguards"], seen
    assert seen["again"] == [], seen
    assert seen["shown"] == ["/api/hosts/local/safeguards"] * 2, seen  # (every other poll: 10 s)
