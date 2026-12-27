"""The web interface says why a start ended (user report 2026-11-27: all their sandboxes ended at once, "kA warum"): a
stopped start's State says the cause in a few words (list --json "ended_by"), its tooltip the evidence, and Why…
opens a card with `sandbox-ai why NAME` from the start's host (GET .../starts/NAME/why); a released name that has
not resolved yet is marked so in the Network card, as net show and the app mark it."""
import shutil

import pytest

from test_web import FAKE_DOM, run_driver

WHY_DRIVER = FAKE_DOM + r"""
const byId = (id) => body.all().find(n => n.id === id);
const buttonIn = (node, text) => node.all().find(n => n.tagName === "button" && n.textContent === text);
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }];', context);
  answer = (method, path) => path.endsWith("/why") ? { output: "q1 ended 2026-11-27T16:00:01Z: the kernel's OOM killer (the sandbox ran out of memory) - x\nWhat to do: start it with a larger --memory" } : { output: "ok" };
  const row = vm.runInContext('startRow({ host: "ct1", name: "q1", agent: "claude", kind: "session", state: "stopped", keep: true, workspace: "/w", ended_by: "oom", ended_evidence: "the kernel\'s OOM killer ended 2 processes" }, [], __main, [])', context);
  main.append(row);
  const cell = row.all().find(n => n.tagName === "td" && String(n.className || "").startsWith("status-"));
  result.state = [cell.textContent, cell.attributes.title || ""];
  buttonIn(row, "Why…").fire("click"); await settle();
  const card = byId("why-card");
  result.card = [card.children[0].textContent, card.textContent.includes("What to do: start it with a larger --memory"), calls.map(c => c.path)];
  const own = vm.runInContext('startRow({ host: "ct1", name: "q2", agent: "claude", kind: "session", state: "stopped", keep: true, ended_by: "agent-exit", ended_evidence: "the agent exited with status 0" }, [], __main, [])', context);
  result.own = own.all().find(n => n.tagName === "td" && String(n.className || "").startsWith("status-")).textContent;
  const running = vm.runInContext('startRow({ host: "ct1", name: "q3", agent: "claude", kind: "session", state: "running", keep: true }, [], __main, [])', context);
  result.noButton = !buttonIn(running, "Why…");
  result.unresolved = vm.runInContext('[startedWhat({ kind: "https", what: "api.example.org", hosts: [], unresolved: { error: "again", text: "x" } }), startedWhat({ kind: "preset", what: "github", hosts: ["github.com", "gone.example.org"], unresolved: { "gone.example.org": { error: "no_name" } } }), startedWhat({ kind: "preset", what: "github", hosts: ["github.com"] })]', context);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_a_stopped_starts_row_says_why_and_offers_the_why_text(tmp_path):
    result = run_driver(tmp_path, WHY_DRIVER, "why")
    assert result["state"][0] == "stopped: out of memory"
    # (no command to copy: the row's Why… shows the rest - dead-end round 2, W23)
    assert "Why it ended: the kernel's OOM killer ended 2 processes" in result["state"][1]
    assert "sandbox-ai why" not in result["state"][1]
    assert result["card"][0] == "Why q1 ended (ct1)" and result["card"][1]
    assert result["card"][2] == ["/api/hosts/ct1/starts/q1/why"]
    assert result["own"] == "stopped"  # its agent's own end: no news
    assert result["noButton"]
    assert result["unresolved"] == ["api.example.org (not resolved yet)",
                                    "github: github.com, gone.example.org (does not exist)", "github: github.com"]
