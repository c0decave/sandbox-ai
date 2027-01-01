"""Performance round 0.2.92 (web, p2), measured in Chromium over CDP against the service with 1500 starts on one host:
the Sessions page's first draw took 2.6-2.9 s (190k nodes, 30k listeners: two dozen buttons with icons on every row,
laid out and painted at once). A row's buttons are now made when it comes near the view (the first 60 rows of a
listing at once, so the view is never drawn without them): first draw 1.0 s, 52k nodes. Structural guards, no clock:
which rows have their buttons, what the observer watches, that every reader of a row's buttons still finds them."""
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


# An IntersectionObserver the test drives: what is watched, and a row brought near the view by hand.
OBSERVER = r"""
const observers = [];
class FakeObserver {
  constructor(callback, options) { this.callback = callback; this.options = options; this.watched = new Set(); this.gone = false; observers.push(this); }
  observe(node) { this.watched.add(node); }
  unobserve(node) { this.watched.delete(node); }
  disconnect() { this.watched.clear(); this.gone = true; }
  near(node, isIntersecting) { this.callback([{ target: node, isIntersecting }], this); }
}
"""

STARTS = r"""
const starts = (n, from) => Array.from({ length: n }, (_, j) => { const i = j + (from || 0); return { name: `s${i}`, id: `s${i}-1`, run: `run${i}`,
  agent: "claude", kind: "session", state: ["running", "stopped", "paused"][i % 3], workspace: `/home/alice/p${i}`, keep: true,
  attachable: i % 3 === 0, backend: "podman", directory: `/d/${i}`, mcp: [] }; });
const rowsOf = () => main.all().filter(n => n.tagName === "tr" && n.attributes["data-name"]);
const filled = (row) => row.all().some(n => n.tagName === "button" && n.textContent === "Logs…");
"""

LAZY_DRIVER = OBSERVER + STARTS + r"""
(async () => {
  const result = {};
  context.IntersectionObserver = FakeObserver;
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "local"; state.hosts = [{ name: "local", kind: "local" }];', context);
  vm.runInContext('state.page = "starts"; state.startsHost = "local";', context);
  let listed = starts(200);
  answer = (method, path) => path === "/api/hosts/local/starts" ? listed : path === "/api/approvals" ? { questions: [], errors: {}, age: {} } : [];
  await vm.runInContext("pages.starts(__main)", context); await settle();
  const rows = rowsOf();
  result.rows = rows.length;
  result.filled = rows.filter(filled).length;
  result.firstFilled = rows.slice(0, 60).every(filled);
  const io = observers[0];
  result.observers = observers.length;
  result.root = io.options.root === main;
  result.margin = io.options.rootMargin;
  result.watched = io.watched.size;
  // a row far down: no buttons until it comes near the view; then its buttons, and it is no longer watched
  const far = rows[150];
  io.near(far, false);
  result.farBefore = filled(far);
  io.near(far, true);
  result.farAfter = filled(far);
  result.farWatched = io.watched.has(far);
  // what an unchanged poll does: nothing filled, nothing watched anew
  await vm.runInContext("refreshStarts(__main, true)", context); await settle();
  result.afterPoll = [rowsOf().filter(filled).length, io.watched.size];
  // 50 starts gone (the last ones: 49 never near the view, s150 brought near above): no longer watched (the observer
  // holds no row out of the table)
  listed = listed.slice(0, 150);
  await vm.runInContext("refreshStarts(__main, true)", context); await settle();
  result.afterGone = io.watched.size;
  result.watchedInTable = [...io.watched].every(r => r.isConnected);
  // the host does not answer: the rows stay, greyed; one filled afterwards has its buttons off as the others
  listed = new Error("ssh: connect to host ct1: Connection refused");
  await vm.runInContext("refreshStarts(__main, true)", context); await settle();
  const late = rowsOf()[120];
  result.lateWasFilled = filled(late);
  io.near(late, true);
  const lateButtons = late.all().filter(n => n.tagName === "button" && !(n.className || "").split(" ").includes("fold"));
  result.lateDisabled = lateButtons.length > 0 && lateButtons.every(b => b.disabled);
  // a visit anew: the last visit's observer lets its rows go
  listed = starts(200);
  await vm.runInContext("pages.starts(__main)", context); await settle();
  result.firstGone = io.gone && io.watched.size === 0;
  result.observersNow = observers.length;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_the_buttons_of_rows_far_from_the_view_are_made_when_they_come_near(tmp_path):
    seen = run_node(tmp_path, LAZY_DRIVER, "lazy")
    assert seen["rows"] == 200, seen
    # 1500 starts: 24 buttons with icons on every row, 190k nodes laid out at the first draw (2.6-2.9 s)
    assert seen["filled"] == 60 and seen["firstFilled"], seen
    assert seen["observers"] == 1 and seen["root"] and seen["margin"].startswith("1500px"), seen
    assert seen["watched"] == 140, seen
    assert not seen["farBefore"] and seen["farAfter"] and not seen["farWatched"], seen
    assert seen["afterPoll"] == [61, 139], seen
    assert seen["afterGone"] == 90 and seen["watchedInTable"], seen
    assert not seen["lateWasFilled"] and seen["lateDisabled"], seen
    assert seen["firstGone"] and seen["observersNow"] == 2, seen


EAGER_DRIVER = STARTS + r"""
(async () => {
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "local"; state.hosts = [{ name: "local", kind: "local" }];', context);
  vm.runInContext('state.page = "starts"; state.startsHost = "local";', context);
  answer = (method, path) => path === "/api/hosts/local/starts" ? starts(120) : path === "/api/approvals" ? { questions: [], errors: {}, age: {} } : [];
  await vm.runInContext("pages.starts(__main)", context); await settle();
  console.log(JSON.stringify({ rows: rowsOf().length, filled: rowsOf().filter(filled).length }));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_without_an_intersection_observer_every_row_has_its_buttons_at_once(tmp_path):
    seen = run_node(tmp_path, EAGER_DRIVER, "eager")
    assert seen == {"rows": 120, "filled": 120}, seen


ORPHAN_DRIVER = OBSERVER + STARTS + r"""
(async () => {
  context.IntersectionObserver = FakeObserver;
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "local"; state.hosts = [{ name: "local", kind: "local" }];', context);
  vm.runInContext('state.page = "starts"; state.startsHost = "local";', context);
  // the 101st start runs on without its supervisor: its toast's Stop presses the row's own Stop, far from the view
  const listed = starts(150);
  Object.assign(listed[100], { state: "orphaned", attachable: true, orphaned_cause: { run: "run100" } });
  answer = (method, path) => path === "/api/hosts/local/starts" ? listed : path === "/api/approvals" ? { questions: [], errors: {}, age: {} } : [];
  await vm.runInContext("pages.starts(__main)", context); await settle();
  const row = rowsOf().find(r => r.attributes["data-name"] === "s100");
  const wasFilled = filled(row);
  const toast = document.getElementById("toasts").children.find(t => t.textContent.includes("s100"));
  const stop = toast.all().find(n => n.tagName === "button" && n.textContent === "Stop");
  stop.click(); await settle();
  console.log(JSON.stringify({ wasFilled, filledNow: !row.fillLater && !observers[0].watched.has(row), confirm: row.all().some(n => (n.className || "").split(" ").includes("confirm")),
    toasts: toasts().filter(t => t.includes("no longer listed")).length }));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_an_orphans_toast_presses_the_stop_of_a_row_not_near_the_view(tmp_path):
    seen = run_node(tmp_path, ORPHAN_DRIVER, "orphan")
    assert not seen["wasFilled"] and seen["filledNow"], seen
    assert seen["confirm"] and seen["toasts"] == 0, seen
