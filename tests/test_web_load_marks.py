"""The web interface and a sandbox that keeps working at its limits (user 2026-12-30): `list --json` "load" (memory,
swap, CPU at 80 % or more of its limit for most of the last 10 minutes; critical at 95 %) - its row on the Sessions
page says "at limit: memory 97 %" (red at 95 %), Raise limit… opens its Resources card with the suggested value
filled in; Apply limits asks first, then POST .../limits/NAME on the start's host with the value the human left
there. Quiet without load. The System monitor names the load warnings. Through the page's own JS (FAKE_DOM)."""
import json
from pathlib import Path
import shutil

import pytest

from test_web import FAKE_DOM, logged_in, run_driver, w  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
NODE = pytest.mark.skipif(not shutil.which("node"), reason="needs node")
GIB = 1 << 30

ROW_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "ct1"; state.page = "none"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  const sent = [];
  answer = (method, path, body) => {
    sent.push([method, path.replace("/api/hosts/ct1/", ""), typeof body === "string" ? JSON.parse(body) : (body || null)]);
    if (method === "GET" && /limits\/web$/.test(path)) return { memory: 8 * 1073741824, cpus: 2, pids: 4096, swap: 8 * 1073741824 };
    return { output: "" };
  };
  const main = vm.runInContext('el("div", {})', context);
  document.body.append(main);
  const labels = (node) => node.all().filter(n => n.tagName === "button").map(n => n.textContent || n.getAttribute("aria-label"));
  const press = async (node, label) => { node.all().find(n => n.tagName === "button" && (n.textContent === label || n.getAttribute("aria-label") === label) && !n.hidden).fire("click"); await settle(); };
  const s = __START__;
  const row = vm.runInContext('startRow', context)(s, [s], main, false);
  document.body.append(row);
  result.row = row.textContent;
  result.labels = labels(row);
  result.badge = row.all().filter(n => /badge load-/.test(n.className || n.getAttribute("class") || "")).map(n => [n.className || n.getAttribute("class"), n.getAttribute("title") || n.title]);
  await press(row, "Raise limit…");
  await settle();
  const memory = document.getElementById("lim-memory"), cpus = document.getElementById("lim-cpus");
  result.memory = memory ? memory.value : null;
  result.cpus = cpus ? cpus.value : null;
  const card = document.getElementById("resources-card");
  await press(card, "Apply limits");
  result.asked = card.textContent;
  await press(card, "Yes, raise it");
  result.sent = sent.filter(x => x[0] === "POST");
  const plain = Object.assign({}, s, { load: [] });
  const other = vm.runInContext('startRow', context)(plain, [plain], main, false);
  result.plain = other.textContent;
  result.plainLabels = labels(other);
  result.titles = ["load-memory", "load-swap-95", "load-cpu"].map(kind => vm.runInContext('monitorTitle', context)(kind));
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""

LOAD = [{"resource": "memory", "level": "critical", "percent": 97.0, "limit": 8 * GIB, "since": 1_800_000_000,
         "argv": ["limits", "claude-abc", "--memory", "12g"], "text": "t", "advice": "a"},
        {"resource": "cpu", "level": "warning", "percent": 86.0, "limit": 2.0, "since": 1_800_000_000,
         "argv": ["limits", "claude-abc", "--cpus", "4"], "text": "t", "advice": "a"}]
RUNNING = {"name": "web", "host": "ct1", "state": "running", "kind": "session", "keep": True, "agent": "claude",
           "attachable": True, "run": "claude-abc", "load": LOAD}


@NODE
def test_the_row_says_at_limit_and_raise_limit_fills_in_the_suggestion_the_human_applies(tmp_path):
    source = ROW_DRIVER.replace("__START__", json.dumps(RUNNING))
    result = run_driver(tmp_path, source, "load-row")
    assert "at limit: memory 97 %, CPU 86 %" in result["row"], result["row"]
    [(cls, title)] = result["badge"]
    assert "load-critical" in cls and "web works at 97 % of its memory limit (8.0 GiB)" in title, result["badge"]
    assert "Raise limit…" in result["labels"], result["labels"]
    assert result["memory"] == "12g" and result["cpus"] == "4", result
    assert "Raise these limits" in result["asked"], result["asked"]
    posts = [entry for entry in result["sent"] if entry[1].startswith("limits/")]
    assert posts and posts[-1][1] == "limits/web" and posts[-1][2]["memory"] == "12g" and posts[-1][2]["cpus"] == "4"
    assert posts[-1][2].get("confirm") is True, posts
    assert "at limit" not in result["plain"] and "Raise limit…" not in result["plainLabels"]
    assert result["titles"] == ["working at its memory limit", "working at its swap limit", "working at its CPU limit"]
