"""Review 2026-12-21 r5 L3 (and the coordinator's extra item): on a host known to be older than the answers of a
restart's questions, the web asked "release again?" and "take in what you kept?", then dropped the answers
(answers_left_out) - "Restart without them (they are forgotten)" did not forget them there. As the app does
(stop_keep.again_before asks only what restart_answers says the host takes), the page asks only what the host takes:
GET /api/hosts/HOST/restart-answers says which, per command."""
import json
import shutil

import pytest

import test_web as tw
from test_web import FAKE_DOM, logged_in, run_driver  # noqa: F401  (a fixture)
from test_restart_answers_older_host import known

w = tw.w
ALL = {"again": True, "kept": True}


def test_the_host_says_which_restart_answers_it_takes(logged_in, monkeypatch):
    known(monkeypatch, "0.2.85")
    status, out = logged_in("GET", "/api/hosts/ct1/restart-answers")
    assert status == 200, out
    assert out == {"resume": ALL, "mode": {"again": True, "kept": False}, "mcp": {"again": True, "kept": False},
                   "agents": {"again": False, "kept": False}}
    known(monkeypatch, None)  # (not known: asked, as before; its refusal says it - Api.answered)
    assert logged_in("GET", "/api/hosts/ct1/restart-answers")[1] == {c: ALL for c in ("resume", "mode", "mcp", "agents")}
    known(monkeypatch, "0.2.89")
    assert logged_in("GET", "/api/hosts/ct1/restart-answers")[1]["agents"] == ALL


DRIVER = FAKE_DOM + r"""
const posts = () => calls.filter(c => c.method !== "GET").map(c => [c.path, JSON.parse(c.body)]);
const reads = () => calls.filter(c => c.method === "GET").map(c => c.path);
const byId = (id) => document.getElementById(id);
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.page = "logs"; state.hosts = [{ name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }];', context);
  const PLAN = { mode: "high", was: "medium", direction: "stricter", can_live: true, can_restart: true, live: [], restart: [], drop: [],
                 confirm: false, opens: [], closes: [] };
  const ITEM = { id: "host:kept.example.org", kind: "host", value: "kept.example.org", applied: false, offered: true, why: "w" };
  answer = (method, path, sent) => {
    if (path.endsWith("/restart-answers")) return __TAKES__;
    if (path.endsWith("/again")) return { start: "web", setting: "ask", items: [Object.assign({}, ITEM, { id: "host:cdn.example.net" })] };
    if (path.endsWith("/kept")) return { start: "web", items: [ITEM] };
    if (path === "/api/hosts/ct1/mode/web" && method === "GET") return { mode: "medium", started: "medium", pending: [] };
    if (path === "/api/hosts/ct1/mode/web") return JSON.parse(sent || "{}").dry_run ? PLAN : Object.assign({}, PLAN, { applied: { restart: true } });
    return method === "GET" ? [] : { output: "ok" };
  };
  calls.length = 0; main.children = [];
  vm.runInContext('modeCard(__main, { name: "web", id: "web-1", host: "ct1", state: "running", kind: "session", directory: "/d", keep: true, mode: "medium" })', context);
  await settle();
  const choice = byId("mode-choice");
  choice.value = "high"; choice.fire("change"); await settle();
  button(main, "Change and restart…").fire("click");
  button(main, "Yes, change and restart").fire("click"); await settle();
  result.againCard = Boolean(byId("again-card"));
  if (byId("again-card")) { button(byId("again-card"), "Restart and release the ticked again").fire("click"); await settle(); }
  result.keptCard = Boolean(byId("kept-card"));
  if (byId("kept-card")) { button(byId("kept-card"), "Take them in").fire("click"); await settle(); }
  result.sent = posts().filter(([, b]) => !b.dry_run).slice(-1)[0];
  result.reads = reads();
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
@pytest.mark.parametrize("takes", [{"mode": {"again": True, "kept": False}}, {"mode": ALL}, []])
def test_the_mode_restart_asks_only_what_the_host_takes(tmp_path, takes):
    result = run_driver(tmp_path, DRIVER.replace("__TAKES__", json.dumps(takes)), "older-host")
    kept = not isinstance(takes, dict) or takes["mode"]["kept"]
    assert result["againCard"] is True
    assert result["keptCard"] is kept, result
    path, body = result["sent"]
    assert path == "/api/hosts/ct1/mode/web" and body["again"] == ["host:cdn.example.net"]
    assert ("take_kept" in body) is kept, body
    assert any(p.endswith("/kept") for p in result["reads"]) is kept, "not even read where it is not taken"


def test_every_restart_question_names_its_command():
    """Each restart's questions know which command the host runs, so an older host is asked only what it takes."""
    import re
    script = (tw.ROOT / "sandbox/web/app.js").read_text()
    calls = re.findall(r"await (ask(?:Again|Kept))\((.*?)\);", script)
    restarts = [args for _, args in calls if re.search(r", true(, |$)", args)]
    assert len(restarts) == 12, calls
    assert all(re.search(r', true, "(resume|mode|mcp|agents)"$', args) for args in restarts), restarts
