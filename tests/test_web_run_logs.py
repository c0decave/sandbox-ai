"""The web interface's Logs… of a start (user 2026-11-25: a start's own logs from its menus, the web read only): the
API runs `sandbox-ai logs NAME --supervisor|--launcher|--mcp-calls --json --lines N [--since END]`, `logs NAME` and
`approvals history NAME` on the start's host and gives every line printable; the card lists each log, greyed with why
for a start that has none, shows one as text and follows it (.../since/END)."""
import json
import shutil

import pytest

import test_web as tw
from test_web import home, logged_in  # noqa: F401  (fixtures)

LOOK = {"log": "supervisor", "path": "/h/.local/state/sandbox-ai/sessions/web/supervisor.log", "size": 30,
        "start": 0, "end": 30, "skipped_bytes": 0, "restarted": False, "limit": 8 << 20, "inode": 7,
        "lines": ["agent-sandbox: started", "\x1b[2Jforged\u202e"]}


def test_the_api_reads_a_starts_logs_printable(logged_in):
    logged_in.runner.answers[("logs", "web", "--supervisor")] = (0, json.dumps(LOOK), "")
    status, out = logged_in("GET", "/api/hosts/ct1/starts/web/logs/supervisor")
    assert status == 200, out
    assert logged_in.runner.calls[-1][1] == ["logs", "web", "--supervisor", "--json", "--lines", "5000"]
    assert out["lines"][0] == "agent-sandbox: started" and "\x1b" not in out["lines"][1] and \
        "\u202e" not in out["lines"][1]
    assert out["end"] == 30 and "inode" not in out
    logged_in.runner.answers[("logs", "--launcher")] = (0, json.dumps({**LOOK, "log": "launcher"}), "")
    status, out = logged_in("GET", "/api/hosts/ct1/starts/web/logs/launcher/since/30")
    assert status == 200 and logged_in.runner.calls[-1][1] == ["logs", "--launcher", "--json", "--lines", "5000",
                                                               "--since", "30"]
    logged_in.runner.answers[("logs", "web")] = (0, "Blocked egress: none\n\x07\n", "")
    status, out = logged_in("GET", "/api/hosts/ct1/starts/web/logs/summary")
    assert status == 200 and out["output"].startswith("Blocked egress: none") and "\x07" not in out["output"]
    status, out = logged_in("GET", "/api/hosts/ct1/starts/web/logs/approvals")
    assert status == 200 and logged_in.runner.calls[-1][1] == ["approvals", "history", "web"]
    for bad in ("/api/hosts/ct1/starts/--all/logs/supervisor", "/api/hosts/ct1/starts/web/logs/secrets",
                "/api/hosts/ct1/starts/web/logs/summary/since/3"):
        assert logged_in("GET", bad)[0] in (400, 404), bad
    logged_in.runner.answers[("logs", "web", "--supervisor")] = (1, "", "sandbox-ai logs: no supervisor log yet")
    status, out = logged_in("GET", "/api/hosts/ct1/starts/web/logs/supervisor")
    assert status == 502 and "no supervisor log yet" in out["error"]


DRIVER = tw.FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.page = "starts"; state.host = "ct1";', context);
  let end = 30;
  answer = (method, path) => path.endsWith("/summary") ? { output: "Blocked egress: none" }
    : path.includes("/since/") ? { lines: ["later"], end: end += 6, size: end, skipped_bytes: 0, restarted: false }
    : { lines: ["first", "second"], end, size: 30, skipped_bytes: 0, path: "/h/supervisor.log", limit: 8388608 };
  const logButtons = (card) => card.all().filter(n => n.tagName === "button" && n.attributes["data-log"]);
  vm.runInContext('logsCard(__main, { name: "plain", host: "ct1", state: "running", kind: "run" })', context);
  let card = document.getElementById("logs-card");
  result.plain = logButtons(card).map(b => [b.attributes["data-log"], "disabled" in b.attributes, b.attributes.title || ""]);
  vm.runInContext('logsCard(__main, { name: "web", host: "ct1", state: "running", kind: "session", keep: true })', context);
  card = document.getElementById("logs-card");
  logButtons(card).find(b => b.attributes["data-log"] === "supervisor").fire("click"); await settle();
  const view = card.all().find(n => n.tagName === "pre");
  result.first = view.textContent;
  const follow = document.getElementById("logs-follow");
  follow.checked = true; follow.fire("change"); await settle();
  result.followed = view.textContent;
  logButtons(card).find(b => b.attributes["data-log"] === "summary").fire("click"); await settle();
  result.summary = view.textContent;
  result.paths = calls.map(c => c.path);
  result.row = vm.runInContext(`Boolean(startRow({ name: "web", host: "ct1", kind: "session", state: "stopped", keep: true }, [], __main, false).all().find(n => n.tagName === "button" && n.textContent === "Logs…"))`, context);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_card_lists_the_logs_greys_what_a_start_has_not_and_follows(tmp_path):
    result = tw.run_driver(tmp_path, DRIVER, "run-logs")
    plain = {key: (disabled, why) for key, disabled, why in result["plain"]}
    assert list(plain) == ["supervisor", "launcher", "mcp-calls", "summary", "approvals"]
    assert plain["supervisor"][0] and "no supervisor log" in plain["supervisor"][1]
    assert not plain["launcher"][0] and not plain["approvals"][0]
    assert result["first"] == "first\nsecond"
    assert result["followed"] == "first\nsecond\nlater"
    assert result["summary"] == "Blocked egress: none"
    assert result["paths"] == ["/api/hosts/ct1/starts/web/logs/supervisor",
                               "/api/hosts/ct1/starts/web/logs/supervisor/since/30",
                               "/api/hosts/ct1/starts/web/logs/summary"]
    assert result["row"] is True
