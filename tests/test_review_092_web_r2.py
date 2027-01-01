"""Review 0.2.92, area web, round 2 (docs/reviews/092/web-r2.md): the refusals a host's sandbox-ai prints as its own
JSON ({"ok": false, "error", "code", ...}, exit status 1: kits_live.run_cli, service_live, browser_live) reached the
page as an answer - a service "restarted", its logs empty, "no files yet", a kit part "taken out" (the question
--this-run / --whole-kit never asked), the agent "started again" while planted agent settings refused it; a question
answered while its action runs; the MCP Start form of a server that runs no container."""
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_web import FAKE_DOM, FakeRunner, home, run_driver, w  # noqa: E402,F401


def refusal(error, **more):
    """What run_cli / launcher.live_refusal print for a program, as a host's sandbox-ai ends with status 1."""
    return 1, json.dumps({"ok": False, "error": error, "refused": error, "code": "refused", "restart": None,
                          "resume": None, "fixes": [], **more}), f"sandbox-ai: {error}\n"


def call(api, method, path, body=None):
    try:
        return 200, api.dispatch(method, path, body or {})
    except w.Refused as exc:
        return exc.status, {"error": str(exc), "code": exc.code}


GONE = "web is not running (stopped meanwhile)"


# --- F1/F4: a service's restart, logs and files, the browser's stop: a refusal is no answer ----------------------

@pytest.mark.parametrize("path, body, prefix", [
    ("/api/hosts/nas/starts/web/services/restart", {"name": "db"}, ("service", "restart")),
    ("/api/hosts/nas/starts/web/services/logs", {"name": "db", "lines": 500}, ("logs", "web", "--service")),
    ("/api/hosts/nas/starts/web/services/files", {}, ("service", "files")),
    ("DELETE /api/hosts/nas/starts/web/browser", {"confirm": True}, ("browser", "stop")),
    ("GET /api/hosts/nas/vpn/home", None, ("vpn", "show")),  # (F5: a profile removed meanwhile)
])
def test_a_refusal_of_a_services_restart_logs_files_or_the_browsers_stop_is_said_never_an_answer(path, body, prefix):
    api = w.Api(FakeRunner({prefix: refusal(GONE)}))
    method, _, path = path.rpartition(" ")
    status, answer = call(api, method or "POST", path, body)
    assert status != 200, answer
    assert GONE in answer["error"]


def test_a_services_logs_restart_and_files_that_worked_are_still_their_answers():
    api = w.Api(FakeRunner({("logs",): (0, json.dumps({"lines": ["up"], "state": "running"}), ""),
                            ("service", "files"): (0, json.dumps({"files": [{"name": "a.pcap", "size": 3}]}), ""),
                            ("service", "restart"): (0, json.dumps({"ok": True, "message": "db restarted"}), "")}))
    assert call(api, "POST", "/api/hosts/nas/starts/web/services/logs", {"name": "db", "lines": 5})[1]["lines"] == ["up"]
    assert call(api, "POST", "/api/hosts/nas/starts/web/services/files")[1]["files"][0]["name"] == "a.pcap"
    assert call(api, "POST", "/api/hosts/nas/starts/web/services/restart", {"name": "db"})[1]["ok"] is True


# --- F2: a kit's part taken out - the question of a kept kit reaches the page, a refusal is never "taken out" ------

def test_a_kit_part_of_a_kept_kit_comes_back_as_the_question_the_page_asks():
    asked = ("web: one is part of the kit review its later starts keep: --this-run takes it out of this run only "
             "(it comes back with the later starts) or --whole-kit (the whole kit leaves the later starts too)")
    api = w.Api(FakeRunner({("kits", "detach"): refusal(asked)}))
    status, answer = call(api, "POST", "/api/hosts/nas/starts/web/kits-live/remove", {"name": "one", "confirm": True})
    assert status != 200, answer
    # (the page's catch asks "Only this run" / "The whole kit" when the refusal names both)
    assert "--this-run" in answer["error"] and "--whole-kit" in answer["error"]


def test_a_plugins_detach_refused_is_said():
    api = w.Api(FakeRunner({("plugins", "detach"): refusal(GONE)}))
    status, answer = call(api, "POST", "/api/hosts/nas/starts/web/kits-live/remove",
                          {"plugin": "sandcastle@sandbox-ai", "confirm": True})
    assert status != 200 and GONE in answer["error"]


# --- F3: the agent started again - refused for planted agent settings: the files said, the human decides ----------

CHANGES = [{"path": "/work/.claude/settings.json", "change": "changed"}, {"path": "/work/CLAUDE.md", "change": "new"}]


def test_an_agent_restart_refused_for_changed_agent_settings_names_them_for_the_page():
    said = ("web: since its start, files its agent runs or reads at a start changed in the workspace: "
            "/work/.claude/settings.json (changed) - look at them")
    api = w.Api(FakeRunner({("kits", "restart-agent"): refusal(said, code="workspace-changes", changes=CHANGES)}))
    status, answer = call(api, "POST", "/api/hosts/nas/starts/web/agent-restart", {"confirm": True})
    assert status == 200 and answer["ok"] is False and answer["code"] == "workspace-changes"
    assert [c["path"] for c in answer["changes"]] == ["/work/.claude/settings.json", "/work/CLAUDE.md"]


def test_an_agent_restart_refused_otherwise_is_said():
    api = w.Api(FakeRunner({("kits", "restart-agent"): refusal(GONE)}))
    status, answer = call(api, "POST", "/api/hosts/nas/starts/web/agent-restart", {"confirm": True})
    assert status != 200 and GONE in answer["error"]


RESTART_DRIVER = FAKE_DOM + r"""
const posts = () => calls.filter(c => c.method !== "GET").map(c => [c.path, JSON.parse(c.body)]);
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "nas"; state.page = "starts"; state.hosts = [{ name: "nas", kind: "ssh", ssh: "u@nas", port: 22 }];', context);
  let restarted = 0;
  answer = (method, path, sent) => {
    if (path.endsWith("/kits-live")) return { message: "given", reload: [{ reload: "restart" }] };
    if (path.endsWith("/agent-restart")) {
      const body = JSON.parse(sent);
      if (body.accept_workspace_changes === true) { restarted++; return { ok: true, message: "the agent of web started again" }; }
      return { ok: false, code: "workspace-changes", error: "web: since its start, files its agent runs or reads at a start changed",
               changes: [{ path: "/work/.claude/settings.json", change: "changed" }, { path: "/work/<b>x</b>", change: "new" }] };
    }
    if (method === "GET") return path.includes("/limits/") ? {} : [];
    return { output: "ok" };
  };
  vm.runInContext('resourcesCard(__main, { name: "web", id: "web-1", host: "nas", state: "running", kind: "session", directory: "/d", keep: true })', context);
  await settle();
  const card = document.getElementById("resources-card");
  document.getElementById("kits-live-value").value = "review";
  button(card, "Give now…").fire("click");
  button(card, "Yes, give it now").fire("click"); await settle();
  button(card, "Start the agent again (the conversation goes on)").fire("click");
  button(card, "Yes, start it again").fire("click"); await settle();
  result.toasts = toasts();
  result.text = card.textContent;
  const accept = button(card, "Start it again with these changes…");
  result.offered = Boolean(accept);
  if (accept) {
    accept.fire("click");
    const yes = button(card, "Yes, start it again with them");
    result.asked = Boolean(yes);
    if (yes) { yes.fire("click"); await settle(); }
  }
  result.restarted = restarted;
  result.posts = posts().filter(p => p[0].endsWith("/agent-restart")).map(p => p[1]);
  console.log(JSON.stringify(result));
})();
"""


def test_the_page_shows_the_changed_agent_settings_and_starts_it_again_only_when_asked(tmp_path):
    result = run_driver(tmp_path, RESTART_DRIVER, "restart")
    assert not any("started again" in t for t in result["toasts"] if "Done" in t or "✓" in t), result["toasts"]
    assert "/work/.claude/settings.json (changed)" in result["text"] and "/work/<b>x</b> (new)" in result["text"]
    assert result["offered"] and result["asked"] and result["restarted"] == 1
    assert result["posts"] == [{"confirm": True}, {"confirm": True, "accept_workspace_changes": True}]


# --- F6: a question answered: its Cancel cannot "cancel" what already runs ----------------------------------------

CANCEL_DRIVER = FAKE_DOM + r"""
(async () => {
  const holder = new Node("div"); body.append(holder);
  const before = new Node("button"); before.textContent = "Stop"; holder.append(before);
  let finish;
  vm.runInContext("confirmIn", context)(holder, "Stop it?", "Yes, stop it", () => new Promise(r => { finish = r; }));
  button(holder, "Yes, stop it").fire("click");
  await settle();
  const cancel = button(holder, "Cancel");
  const result = { cancelDisabled: Boolean(cancel && cancel.disabled) };
  if (cancel && !cancel.disabled) cancel.fire("click");
  result.stopShownWhileRunning = holder.children.includes(before);
  finish(); await settle();
  result.stopBackAfter = holder.children.includes(before);
  console.log(JSON.stringify(result));
})();
"""


def test_a_question_answered_holds_its_cancel_until_its_action_ends(tmp_path):
    result = run_driver(tmp_path, CANCEL_DRIVER, "cancel")
    assert result == {"cancelDisabled": True, "stopShownWhileRunning": False, "stopBackAfter": True}


# --- F7: the MCP Start form of a server that runs no container offers no backend and no VPN ------------------------

MCP_START_DRIVER = FAKE_DOM + r"""
(async () => {
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "local"; state.page = "mcp"; state.hosts = [];', context);
  answer = (method, path) => {
    if (path.startsWith("/api/hosts/local/mcp") && method === "GET" && !path.includes("catalog") && !path.includes("tools"))
      return [{ name: "rem", kind: "remote", endpoint: true, catalog: "yours" }, { name: "box", kind: "image", catalog: "yours" }];
    return method === "GET" ? [] : { output: "ok" };
  };
  await vm.runInContext("pages.mcp", context)(main); await settle();
  const result = {};
  for (const name of ["rem", "box"]) {
    const b = main.all().find(n => n.tagName === "button" && n.attributes["aria-label"] === `Start… ${name} on local`);
    b.fire("click"); await settle();
    result[name] = { backend: Boolean(document.getElementById("mcp-backend")), vpn: Boolean(document.getElementById("mcp-vpn")) };
  }
  console.log(JSON.stringify(result));
})();
"""


def test_the_mcp_start_form_of_a_remote_or_endpoint_server_offers_no_backend_or_vpn(tmp_path):
    result = run_driver(tmp_path, MCP_START_DRIVER, "mcpstart")
    assert result["box"] == {"backend": True, "vpn": True}
    assert result["rem"] == {"backend": False, "vpn": False}


# --- F8 (app1 r2's hand-over): a host's update refused an older release - asked in place, never a line to copy ------

DOWNGRADE_SAID = ("nas: install.sh: sandbox-ai 0.2.90 is older than the installed 0.2.91; nothing installed; "
                  "sandbox-ai hosts update nas --allow-downgrade installs it anyway")


def test_a_host_update_with_allow_downgrade_is_asked_first_and_handed_on():
    seen = []
    api = w.Api(FakeRunner(), updater=lambda host, version=None, sudo=None, **more: seen.append((host, version, more))
                or {"changed": True, "before": "0.2.91", "after": "0.2.90"})
    status, answer = call(api, "POST", "/api/hosts/nas/update", {"allow_downgrade": True})
    assert status == 400 and answer.get("code") == "confirm-needed" or "confirm" in answer["error"], answer
    assert not seen
    status, answer = call(api, "POST", "/api/hosts/nas/update", {"allow_downgrade": True, "confirm": True})
    assert status == 200 and seen == [("nas", None, {"allow_downgrade": True})]
    status, answer = call(api, "POST", "/api/hosts/nas/update", {"allow_downgrade": True, "confirm": True,
                                                                "from_here": True})
    assert status == 400
    assert call(api, "POST", "/api/hosts/nas/update", {"allow_downgrade": "yes", "confirm": True})[0] == 400


def test_the_update_terminal_takes_allow_downgrade(monkeypatch):
    hosts = w.module("hosts")
    seen = {}
    monkeypatch.setattr(hosts, "update_terminal", lambda host, version=None, **more: seen.update(more) or ["ssh"])
    host, argv = w.terminal_command({"kind": "update", "host": "nas", "allow_downgrade": "1"})
    assert host == "nas" and seen.get("allow_downgrade") is True


DOWNGRADE_DRIVER = FAKE_DOM + r"""
const posts = () => calls.filter(c => c.method !== "GET").map(c => [c.path, JSON.parse(c.body)]);
(async () => {
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "local"; state.page = "hosts"; state.hosts = [];', context);
  const said = %s;
  answer = (method, path, sent) => {
    const body = sent ? JSON.parse(sent) : {};
    if (path.endsWith("/update")) return body.allow_downgrade ? { changed: true, before: "0.2.91", after: "0.2.90" }
      : { changed: false, before: "0.2.91", after: null, error: said, fix: "downgrade" };
    return method === "GET" ? [] : { output: "ok" };
  };
  const out = new Node("div"); body.append(out);
  const result = {};
  await vm.runInContext("updateHost", context)("nas", out, undefined, "", false, undefined, undefined);
  await settle();
  result.text = out.textContent;
  const offer = button(out, "Install the older release…");
  result.offered = Boolean(offer);
  result.postsBefore = posts().length;
  if (offer) {
    offer.fire("click");
    const cancelFirst = globalThis.focused && globalThis.focused.textContent === "Cancel";
    result.cancelFocused = cancelFirst;
    const yes = button(out, "Yes, install the older release");
    if (yes) { yes.fire("click"); await settle(); }
  }
  result.posts = posts().map(p => p[1]);
  result.after = out.textContent;
  console.log(JSON.stringify(result));
})();
"""


def test_the_hosts_page_asks_for_the_older_release_and_updates_with_allow_downgrade(tmp_path):
    result = run_driver(tmp_path, DOWNGRADE_DRIVER % json.dumps(DOWNGRADE_SAID), "downgrade")
    assert "--allow-downgrade" not in result["text"], result["text"]  # (no line to copy)
    assert "0.2.90 is older than the installed 0.2.91" in result["text"]
    assert result["offered"] and result["cancelFocused"]
    assert result["posts"] == [{}, {"allow_downgrade": True, "confirm": True}]
    assert "0.2.91 → 0.2.90" in result["after"]
