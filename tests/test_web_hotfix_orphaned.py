"""Web: a start whose supervisor died while its pod runs on (list --json state "orphaned") - hotfix 0.2.90 (the
user, after 0.2.89). Before: its row had Why…, Logs… and Memory… but no Stop and no Resume: nothing on the page ended
it or started it again (`sandbox-ai stop NAME` ends its pod, `sandbox-ai resume NAME` ends it and starts it again)."""
import shutil

import pytest

from test_web import FAKE_DOM, run_driver

DRIVER = FAKE_DOM + r"""
const buttonIn = (node, text) => node.all().find(n => n.tagName === "button" && n.textContent === text);
const labels = (node) => node.all().filter(n => n.tagName === "button").map(n => n.attributes["aria-label"] || n.textContent);
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }];', context);
  answer = (method, path) => path.endsWith("/keep") ? { items: [] } : path.endsWith("/review") ? { files: [] } : { output: "ok" };
  const row = vm.runInContext('startRow({ host: "ct1", name: "q1", agent: "claude", kind: "session", state: "orphaned", keep: true, attachable: true, workspace: "/w" }, [], __main, [])', context);
  main.append(row);
  result.session = labels(row);
  const plain = vm.runInContext('startRow({ host: "ct1", name: "r1", agent: "claude", kind: "run", state: "orphaned", keep: false, attachable: false }, [], __main, [])', context);
  result.run = labels(plain);
  const stop = row.all().find(n => n.tagName === "button" && (n.attributes["aria-label"] || "").startsWith("Stop q1"));
  stop.fire("click"); await settle();
  const yes = buttonIn(row, "Yes, stop it");
  yes.fire("click"); await settle();
  result.calls = calls.filter(c => c.method === "POST").map(c => [c.path, JSON.parse(c.body || "{}").confirm]);
  // Its Resume ends what runs in it first: asked as its Stop is, nothing sent before the yes (0.2.90 review)
  const row2 = vm.runInContext('startRow({ host: "ct1", name: "q2", agent: "claude", kind: "session", state: "orphaned", keep: true, attachable: true, workspace: "/w" }, [], __main, [])', context);
  main.append(row2);
  const before = calls.length;
  const resume = row2.all().find(n => n.tagName === "button" && (n.attributes["aria-label"] || "").startsWith("Resume q2"));
  resume.fire("click"); await settle();
  result.asked = row2.all().map(n => n.textContent || "").some(text => text.includes("what runs in it now ends first"));
  result.yes = !!buttonIn(row2, "Yes, resume it");
  result.sentBefore = calls.slice(before).filter(c => c.method === "POST").length;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_an_orphaned_start_is_stopped_and_resumed_from_its_row(tmp_path):
    result = run_driver(tmp_path, DRIVER, "orphaned")
    assert "Stop q1 on ct1" in result["session"], result["session"]
    assert "Resume q1 on ct1" in result["session"], result["session"]
    assert "Attach q1 on ct1" in result["session"]
    assert "Stop r1 on ct1" in result["run"], "a run without a kept start: stopped (its pod ends)"
    assert "Resume r1 on ct1" not in result["run"], "it keeps no start to begin again"
    assert result["calls"] == [["/api/hosts/ct1/starts/q1/stop", True]]
    assert "Shell q1 on ct1" in result["session"], "the release note says Shell reaches it: sandbox-ai shell takes it"
    assert result["asked"] and result["yes"] and result["sentBefore"] == 0, result
