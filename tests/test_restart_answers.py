"""Review 2026-12-21 R2-2 and R2-7: every restart that runs without a terminal takes the human's answers - release again
what the run released for the run (--again, --again-only ID, --no-again), take in what you kept 'always' that its
start does not read (--take-kept, --no-take-kept) - and the web page asks them first, as its Resume and Restart do:
`agents add --restart`, `agents swap`, `mode --restart`, `mcp attach|start --restart`. Without them a restart from
the web interface (no terminal) released nothing again and took in nothing kept."""
import importlib.util
import json
from pathlib import Path
import shutil

import pytest

import test_web as tw  # noqa: F401
from live_fakes import Host
from test_web import FAKE_DOM, home, logged_in, run_driver  # noqa: F401  (fixtures)

ROOT = Path(__file__).resolve().parents[1]
RELEASED = {"kind": "host", "value": "cdn.example.net", "option": ["--allow-host", "cdn.example.net"],
            "source": "approval", "scope": "run", "id": "host:cdn.example.net"}


def load(name):
    spec = importlib.util.spec_from_file_location(f"sandbox_{name}_restart_answers", ROOT / f"sandbox/{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# --- sandbox-ai agents add --restart, agents swap ------------------------------------------------------------------

@pytest.fixture
def agents(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    module = load("agents_live")
    starts = module.mcp().starts_module()

    def needs_restart(start, agent):
        raise module.Refused("only with a restart", "restart", ["resume", start, "--restart", "--with", agent])
    monkeypatch.setattr(module, "companion_plan", needs_restart)
    acted = []
    monkeypatch.setattr(starts, "act", lambda command, name, out, **kw: acted.append((command, name, kw)) or 0)
    module.acted = acted
    return module


def test_agents_add_restart_hands_its_answers_to_the_resume(agents, capsys):
    """Through the real agents_live.main and starts.main: the resume gets again and take_kept as given."""
    assert agents.main(["add", "web", "hermes", "--restart", "--again", "--take-kept", "--json"]) == 0
    ((command, name, kw),) = agents.acted
    assert (command, name) == ("resume", "web") and kw["restart"] is True
    assert kw["again"] is True and kw["take_kept"] is True
    agents.acted.clear()
    assert agents.main(["add", "web", "hermes", "--restart", "--again-only", "host:cdn.example.net",
                        "--no-take-kept", "--json"]) == 0
    assert agents.acted[0][2]["again"] == ["host:cdn.example.net"] and agents.acted[0][2]["take_kept"] is False
    agents.acted.clear()
    assert agents.main(["add", "web", "hermes", "--restart", "--json"]) == 0
    assert agents.acted[0][2]["again"] is None and "take_kept" not in agents.acted[0][2], "none given: asked as before"


def test_agents_add_answers_go_with_a_restart_only(agents, capsys):
    assert agents.main(["add", "web", "hermes", "--again"]) == 1
    assert "add --restart" in capsys.readouterr().err
    assert agents.main(["add", "web", "hermes", "--restart", "--again", "--no-again"]) == 1
    assert "one of them" in capsys.readouterr().err
    assert agents.acted == []
    for command in ("add", "swap"):
        sub = " ".join(agents.parser()._subparsers._group_actions[0].choices[command].format_help().split())
        assert "--again" in sub and "--no-again" in sub and "--take-kept" in sub and "--no-take-kept" in sub, command


def test_agents_swap_hands_its_answers_to_the_new_start(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    module = load("agents_live")
    seen = []
    monkeypatch.setattr(module, "swap_agent", lambda start, agent, yes, dry_run, out, again=None, take_kept=None:
                        seen.append((again, take_kept)) or {"ok": True, "message": "m"})
    assert module.main(["swap", "web", "codex", "--yes", "--no-again", "--take-kept"]) == 0
    assert seen == [(False, True)]
    sessions = load("sessions")
    resumed = []
    monkeypatch.setattr(sessions, "swap_checks", lambda name, agent: {"state": "stopped", "own": [], "options": [],
                                                                      "agent_args": [], "ready": True, "back": False})
    directory = sessions.session_dir("web")
    (directory / "home").mkdir(parents=True)
    (directory / "home").chmod(0o700)  # (a session HOME is the agent's alone: launcher-r1 F8)
    sessions.save("web", {"agent": "claude", "options": [], "agent_args": [], "backend": "podman", "workspace": "/w",
                          "cwd": "/", "created": "2026-12-21T00:00:00Z", "pod": "agent-session-web", "name": "web"})
    monkeypatch.setattr(sessions, "resume", lambda name, **kw: resumed.append(kw) or 0)
    sessions.swap("web", "codex", out=lambda line: None, again=["host:cdn.example.net"], take_kept=True)
    assert resumed == [{"again": ["host:cdn.example.net"], "take_kept": True, "canary": False}], "the canary answer goes along"


def test_e2e_agents_swap_releases_again_what_the_last_run_released(tmp_path):
    """Through ./sandbox-ai with Podman faked: `agents swap web codex --yes --again` - no terminal - releases the last
    run's releases again for the new start (it got nothing before: 'not released again ... --again')."""
    host = Host(tmp_path / "h")
    host.add_image("localhost/codex-sandbox:latest")
    directory = host.home / ".local/state/sandbox-ai/sessions/web"
    (directory / "home").mkdir(parents=True)
    (directory / "home").chmod(0o700)  # (a session HOME is the agent's alone: launcher-r1 F8)
    (directory / "session.json").write_text(json.dumps({
        "agent": "claude", "options": ["--backend", "podman", "--no-provider-defaults"], "agent_args": [],
        "backend": "podman", "workspace": str(host.workspace), "cwd": str(host.workspace),
        "created": "2026-12-21T00:00:00Z", "pod": "agent-session-web", "name": "web", "ready": True}))
    (directory / "released-for-run.json").write_text(json.dumps({"run": "claude-1", "items": [RELEASED]}))
    done = host.run("agents", "swap", "web", "codex", "--yes", "--again", timeout=600)
    assert "web: released again for this run: host cdn.example.net (approved for the run)" in done.stderr, \
        done.stderr[-3000:]
    assert host.stop_path.exists(), "the start went as far as its pod"


# --- the web interface --------------------------------------------------------------------------------------------

def test_web_agents_add_with_a_restart_sends_the_answers(logged_in):
    logged_in.runner.answers[("agents", "add")] = (0, json.dumps({"ok": True, "added": "restart"}), "")
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/agents", {"agent": "hermes", "restart": True,
                                                                          "again": True, "take_kept": True,
                                                                          "confirm": True})
    assert status == 200, out
    assert logged_in.runner.calls[-1][1][-9:] == ["agents", "add", "--restart", "--again", "--take-kept", "--json",
                                                  "--", "web", "hermes"]
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/agents", {"agent": "hermes", "restart": True,
                                                                          "again": ["host:cdn.example.net"],
                                                                          "take_kept": False, "confirm": True})
    assert status == 200 and "--again-only=host:cdn.example.net" in logged_in.runner.calls[-1][1]
    assert "--no-take-kept" in logged_in.runner.calls[-1][1]
    for bad in ({"again": True}, {"take_kept": True}, {"restart": True, "take_kept": "yes"}):
        status, out = logged_in("POST", "/api/hosts/ct1/starts/web/agents", {"agent": "hermes", "confirm": True,
                                                                              **bad})
        assert status == 400, bad


AGENT_DRIVER = FAKE_DOM + r"""
const posts = () => calls.filter(c => c.method !== "GET").map(c => [c.path, JSON.parse(c.body)]);
const byId = (id) => document.getElementById(id);
const LIST = __LIST__, KEPT = __KEPT__;
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.page = "starts"; state.hosts = [{ name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }];', context);
  answer = (method, path, sent) => {
    if (path.endsWith("/again")) return LIST;
    if (path.endsWith("/kept")) return KEPT;
    if (path.endsWith("/agents") && method === "GET") return { ok: true, start: "web", agents: [], team: null,
      can: { companion_live: [], companion_restart: ["hermes"], helper: [], team: false, why: {} } };
    if (path.endsWith("/agents")) return JSON.parse(sent || "{}").dry_run ? { ok: true, dry_run: true, would: "restart", why: "only with a restart" } : { ok: true, message: "done" };
    if (method === "GET") return path.includes("/limits/") ? {} : [];
    return { output: "ok" };
  };
  vm.runInContext('resourcesCard(__main, { name: "web", id: "web-1", host: "ct1", state: "running", kind: "session", directory: "/d", keep: true })', context);
  await settle();
  const card = byId("resources-card");
  byId("agents-agent").value = "hermes"; byId("agents-where").value = "sandbox";
  // (the agents' Add now…: the card's last - the workspaces have one too)
  card.all().filter(n => n.tagName === "button" && n.textContent === "Add now…").slice(-1)[0].fire("click"); await settle();
  button(card, "Yes, add it now").fire("click"); await settle();
  result.againCard = Boolean(byId("again-card"));
  result.sentBefore = posts().filter(([, b]) => !b.dry_run).length;
  button(main, "Restart and release the ticked again").fire("click"); await settle();
  result.keptCard = Boolean(byId("kept-card"));
  button(main, "Take them in").fire("click"); await settle();
  result.sent = posts().filter(([, b]) => !b.dry_run);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_page_asks_before_it_adds_an_agent_with_a_restart(tmp_path):
    listed = {"start": "web", "setting": "ask", "items": [{**RELEASED, "offered": True, "why": None}]}
    kept = {"start": "web", "items": [{"id": "host:api.example.org", "kind": "host", "value": "api.example.org",
                                       "source": "approval", "option": ["--allow-host", "api.example.org"],
                                       "applied": False, "offered": True, "why": "started with --no-config"}]}
    result = run_driver(tmp_path, AGENT_DRIVER.replace("__LIST__", json.dumps(listed)).replace("__KEPT__", json.dumps(
        kept)), "agent-restart")
    assert result["againCard"] is True and result["sentBefore"] == 0, "asked first: nothing restarted yet"
    assert result["keptCard"] is True
    assert result["sent"] == [["/api/hosts/ct1/starts/web/agents", {"agent": "hermes", "restart": True,
                                                                    "again": ["host:cdn.example.net"], "take_kept": True, "confirm": True}]]
