"""Dead-end round R07 (0.2.90 gate): a helper added while a session runs on macOS - only a restart gives it, and
that restart is offered (on a terminal by `agents add`, in the app and the web by its code), never only said.

Before: the dry run said nothing (the app's Add agent… offered it), then the add said "restart it with the server
(sandbox-ai resume ...)" as words to type - agents_live dropped the attach's code "restart" and its words.
"""
import io
import json
import sys
from contextlib import redirect_stdout

import pytest

import test_agents_live as T  # (its loaded modules and the "running" fixture)

from test_agents_live import isolated, running  # noqa: F401 - fixtures

al, m, s = T.al, T.m, T.s
RESTART = ["resume", "web", "--restart", "--helper", "codex"]


@pytest.fixture
def mac(monkeypatch):
    monkeypatch.setattr(s, "machine_record", lambda record: isinstance(record, dict))


def test_the_dry_run_of_a_helper_on_macos_says_its_restart_as_code_and_words(running, mac):
    running.make()
    with pytest.raises(al.Refused) as caught:
        al.add_helper("web", "codex", dry_run=True, out=lambda line: None)
    assert caught.value.code == "restart" and caught.value.restart == RESTART
    assert "--dry-run" not in caught.value.restart


def test_the_add_of_a_helper_on_macos_keeps_the_restart_for_programs(running, mac, monkeypatch):
    running.make()
    monkeypatch.setattr(al, "add_helper", al.add_helper)  # (the real one: its attach refuses on macOS)
    out = io.StringIO()
    with redirect_stdout(out):
        status = al.main(["add", "web", "codex", "--helper", "--json"])
    answer = json.loads(out.getvalue())
    assert status == 1 and answer["ok"] is False and answer["code"] == "restart" and answer["restart"] == RESTART


def test_agents_list_offers_a_helper_that_comes_with_a_restart(running, mac):
    running.make()
    can = al.list_agents("web")["can"]
    assert "codex" in can["helper_restart"] and "codex" not in can["helper"]
    assert "restart it with the server" in can["why_helper"]["codex"]


def test_on_a_terminal_the_helpers_restart_is_asked_not_left_to_type(running, mac, monkeypatch):
    running.make()
    asked = []
    monkeypatch.setattr(al.module("fixes"), "restart_offered",
                        lambda error, words=None, **kw: asked.append(getattr(error, "restart", None)) or 0)
    assert al.main(["add", "web", "codex", "--helper"]) == 0
    assert asked == [RESTART]


@pytest.mark.skipif(sys.platform == "darwin", reason="macOS: the restart (proven there: the tests above pass unforced)")
def test_linux_offers_the_helper_without_a_restart(running):
    running.make()
    assert al.add_helper("web", "codex", dry_run=True, out=lambda line: None)["dry_run"] is True


# --- the web interface: the same helper offered, its refusal's restart a button ----------------------------------------

import shutil  # noqa: E402

from test_web import FAKE_DOM, run_driver  # noqa: E402

WHY = ("on macOS a running start cannot take an MCP server (podman machine's VM takes no socket handed over): restart "
       "it with the server (sandbox-ai resume web --restart --helper codex)")
WEB_DRIVER = FAKE_DOM + r"""
const posts = () => calls.filter(c => c.method !== "GET").map(c => [c.path, JSON.parse(c.body)]);
const byId = (id) => document.getElementById(id);
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.page = "starts"; state.hosts = [{ name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }];', context);
  answer = (method, path, sent) => {
    if (path.endsWith("/agents") && method === "GET") return { ok: true, start: "web", agents: [], team: null,
      can: { companion_live: [], companion_restart: [], helper: [], helper_restart: ["codex"], team: false, why: {},
             why_helper: { codex: __WHY__ } } };
    if (path.endsWith("/agents")) return { ok: false, code: "restart", error: __WHY__, restart: __RESTART__ };
    if (method === "GET") return path.includes("/limits/") ? {} : [];
    return { output: "ok" };
  };
  vm.runInContext('resourcesCard(__main, { name: "web", id: "web-1", host: "ct1", state: "running", kind: "session", directory: "/d", keep: true })', context);
  await settle();
  const card = byId("resources-card");
  byId("agents-agent").value = "codex"; byId("agents-where").value = "helper";
  card.all().filter(n => n.tagName === "button" && n.textContent === "Add now…").slice(-1)[0].fire("click"); await settle();
  const yes = card.all().find(n => n.tagName === "button" && n.textContent === "Yes, add it now");
  result.asked = Boolean(yes);
  if (yes) { yes.fire("click"); await settle(); }
  result.sent = posts();
  result.buttons = document.body.all().filter(n => n.tagName === "button").map(n => n.textContent);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_web_page_adds_a_helper_that_comes_with_a_restart_and_offers_the_restart(tmp_path):
    result = run_driver(tmp_path, WEB_DRIVER.replace("__WHY__", json.dumps(WHY)).replace(
        "__RESTART__", json.dumps(RESTART)), "helper-restart")
    assert result["asked"] is True, result
    assert result["sent"] == [["/api/hosts/ct1/starts/web/agents", {"agent": "codex", "helper": True,
                                                                    "confirm": True}]], result
    assert "Restart with it" in result["buttons"], result


def test_a_start_of_an_older_version_gives_a_helper_and_a_server_with_a_restart_offered(running, monkeypatch):
    """A start without a place for MCP servers attached while it runs: only a restart gives one - said with code
    "restart" and its words (before: a plain refusal, the command to type; the app and the web offered nothing)."""
    running.make()
    monkeypatch.setattr(m.net_module(), "ask", lambda directory, request, **kw: {"live": False, "servers": []})
    with pytest.raises(ValueError) as caught:
        m.attach_live(None, "web", helper="codex", out=lambda line: None)
    assert getattr(caught.value, "code", None) == "restart" and caught.value.restart == RESTART
    out = io.StringIO()
    with redirect_stdout(out):
        assert al.main(["add", "web", "codex", "--helper", "--json"]) == 1
    answer = json.loads(out.getvalue())
    assert answer["code"] == "restart" and answer["restart"] == RESTART, answer
    with pytest.raises(ValueError) as caught:
        m.attach_live("demo", "web", out=lambda line: None)
    assert caught.value.code == "restart" and caught.value.restart == ["mcp", "attach", "demo", "web", "--restart"]
