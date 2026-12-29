"""Web, review of the 0.2.90 orphan notices (hotfix r1): orphans of a host seen together are ONE toast; what was told
is kept per start and run in the browser (a reload tells nothing again); a toast whose starts are no longer orphaned
(stopped, resumed) goes; a guess says "probably", a time no record has says "first seen orphaned"."""
import shutil

import pytest

from test_web import FAKE_DOM, run_driver

DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  const kept = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }];', context);
  context.localStorage.getItem = (key) => kept[key] ?? null;
  context.localStorage.setItem = (key, value) => { kept[key] = String(value); };
  vm.runInContext(`globalThis.__orphan = (name, run, extra) => ({ host: "ct1", name, agent: "claude", kind: "session",
    state: "orphaned", keep: true, attachable: true, workspace: "/w", run, orphaned_cause: Object.assign({ run,
      cause: "signal", evidence: "the supervisor got SIGTERM", when: "2026-12-28T20:05:00Z", help: "x" }, extra || {}) });
    globalThis.__view = { rows: new Map() };`, context);
  vm.runInContext('tellOrphans(__view, [__orphan("q1", "claude-1"), __orphan("q2", "claude-2")], __main);', context);
  result.together = toasts();
  vm.runInContext('tellOrphans(__view, [__orphan("q1", "claude-1"), __orphan("q2", "claude-2")], __main);', context);
  result.again = toasts().length;
  result.kept = JSON.parse(kept["sandbox-ai-orphans-told"] || "[]");
  vm.runInContext('tellOrphans(__view, [Object.assign(__orphan("q1", "claude-1"), { state: "stopped" }), __orphan("q2", "claude-2")], __main);', context);
  result.oneLeft = toasts().length;
  vm.runInContext('tellOrphans(__view, [Object.assign(__orphan("q1", "claude-1"), { state: "stopped" }), Object.assign(__orphan("q2", "claude-2"), { state: "running" })], __main);', context);
  result.gone = toasts().length;
  const guess = vm.runInContext('orphanNotice(__orphan("q3", "claude-3", { cause: "unit-ended", guess: true, when_is_first_seen: true }))', context);
  result.guess = guess;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_orphans_of_a_host_are_one_toast_told_once_per_run_and_gone_once_resolved(tmp_path):
    result = run_driver(tmp_path, DRIVER, "orphan-notice-r1")
    assert len(result["together"]) == 1, result["together"]
    assert "2 starts on ct1 run without their supervisor" in result["together"][0], result["together"]
    assert "q1: its supervisor got a signal" in result["together"][0], result["together"]
    assert result["again"] == 1
    assert len(result["kept"]) == 2 and all(mark.endswith(("claude-1", "claude-2")) for mark in result["kept"])
    assert result["oneLeft"] == 1, "q2 is still orphaned: the toast stays"
    assert result["gone"] == 0, "none of them orphaned any more: the toast goes"
    assert result["guess"]["title"] == "q3 runs without its supervisor: probably it was ended with the app or " \
                                       "terminal that started it", result["guess"]
    assert result["guess"]["lines"][1].startswith("First seen orphaned at 2026-12-28 20:05"), result["guess"]
