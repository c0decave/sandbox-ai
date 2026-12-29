"""Web: a start whose supervisor died while its pod runs on - hotfix 0.2.90 (the user, 2026-12-28: "we need an info
/ warning / error when a sandbox is orphaned or dies, I only ever notice by chance" - "and then it must be clear why
and what the problem was, so that it does not happen again"). Its row says why in the error colour (list --json
"orphaned_cause": what ended its supervisor, from what evidence, when, what to do); the page tells it at once - or at
its first look - as an error toast that stays, once per start and run, with its row's Stop and Resume at hand."""
import shutil

import pytest

from test_web import FAKE_DOM, run_driver

DRIVER = FAKE_DOM + r"""
const buttonIn = (node, text) => node.all().find(n => n.tagName === "button" && n.textContent === text);
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }];', context);
  answer = (method, path) => path.endsWith("/keep") ? { items: [] } : path.endsWith("/review") ? { files: [] } : { output: "ok" };
  vm.runInContext(`globalThis.__lost = { host: "ct1", name: "q1", agent: "claude", kind: "session", state: "orphaned", keep: true,
    attachable: true, workspace: "/w", run: "claude-1",
    orphaned_cause: { run: "claude-1", cause: "signal", evidence: "the supervisor got SIGTERM; its parent: plasmashell (PID 1234)",
      when: "2026-12-28T20:05:00Z", help: "a session ends with sandbox-ai stop q1: never kill its supervisor" } };`, context);
  const row = vm.runInContext('startRow(__lost, [], __main, [])', context);
  const status = row.all().find(n => `${n.attributes.class || ""} ${n.className || ""}`.includes("orphan-notice"));
  result.status = status ? status.textContent : null;
  result.role = status ? status.attributes.role : null;
  context.__row = row;
  vm.runInContext('globalThis.__view = { rows: new Map() }; __view.rows.set(startKey(__lost), { row: __row, start: __lost });', context);
  main.append(row);
  vm.runInContext('tellOrphans(__view, [__lost], __main); tellOrphans(__view, [__lost], __main);', context);
  result.toasts = toasts();
  const box = document.getElementById("toasts");
  const stop = buttonIn(box, "Stop");
  stop.fire("click"); await settle();
  result.asked = Boolean(buttonIn(row, "Yes, stop it"));
  vm.runInContext('tellOrphans(__view, [Object.assign({}, __lost, { run: "claude-2", orphaned_cause: Object.assign({}, __lost.orphaned_cause, { run: "claude-2" }) })], __main);', context);
  result.again = toasts().length;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_an_orphaned_start_says_why_in_its_row_and_is_told_once_as_an_error(tmp_path):
    result = run_driver(tmp_path, DRIVER, "orphan-notice")
    assert result["status"].startswith("orphaned: its supervisor got a signal"), result["status"]
    assert "plasmashell" in result["status"] and "What to do: a session ends with" in result["status"], result
    assert result["role"] == "alert"
    assert len(result["toasts"]) == 1 and "q1 runs without its supervisor: its supervisor got a signal" in \
        result["toasts"][0] and "plasmashell" in result["toasts"][0], result["toasts"]
    assert result["asked"], "the toast's Stop is its row's own Stop: asked there"
    assert result["again"] == 2, "its next run orphaned too: told again"
