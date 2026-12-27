"""The web interface's Stop asks what a start got during its run that its project file lacks (GET .../keep:
`sandbox-ai keep NAME --json` on its host): a tick per item, grouped by kind, under the file's path; Stop and save
saves the ticked ones first (`keep NAME --yes --only=ID ...`), then stops with --no-keep; Stop without saving stops
with --no-keep; nothing to save, or a host that saves unasked or never: the question as before. The default
keep_at_stop (ask | save | off) of a host: save is asked first (it widens later starts unasked)."""
import json
from pathlib import Path
import shutil

import pytest

import test_web as tw
from test_web import FAKE_DOM, logged_in, run_driver  # noqa: F401  (a fixture)

w = tw.w


def listing(setting="ask", items=None, can_save=True):
    items = items if items is not None else [
        {"id": "host:pypi.org", "kind": "host", "value": "pypi.org", "source": "net allow", "scope": None,
         "option": ["--allow-host", "pypi.org"], "ticked": True, "offered": True, "why": None, "session": False},
        {"id": "host:cdn.example", "kind": "host", "value": "cdn.example", "source": "approval", "scope": "once",
         "option": ["--allow-host", "cdn.example"], "ticked": False, "offered": True, "why": None, "session": False},
        {"id": "mcp:fetch", "kind": "mcp", "value": "fetch", "source": "mcp attach", "scope": None,
         "option": ["--mcp", "fetch"], "ticked": True, "offered": True, "why": None, "session": True},
        {"id": "mode:low", "kind": "mode", "value": "low", "source": "mode", "scope": None, "option": ["mode", "low"],
         "ticked": False, "offered": False, "why": "laxer than at its start (medium)", "session": False}]
    return {"start": "web", "project": "/srv/app/.sandbox-ai.json", "can_save": can_save,
            "why": None if can_save else "the policy keeps nothing", "setting": setting, "items": items, "notes": []}


def test_a_stop_with_the_items_chosen_saves_them_first_then_stops_without_saving_more(logged_in):
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/stop", {"confirm": True, "keep": ["host:pypi.org"]})
    assert status == 200, out
    assert logged_in.runner.calls == [("ct1", ["keep", "web", "--yes", "--only=host:pypi.org"]),
                                      ("ct1", ["stop", "web", "--no-keep"])]
    logged_in.runner.calls.clear()
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/stop", {"confirm": True, "keep": []})
    assert status == 200 and logged_in.runner.calls == [("ct1", ["stop", "web", "--no-keep"])]
    logged_in.runner.calls.clear()
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/stop", {"confirm": True})  # the host's setting decides
    assert status == 200 and logged_in.runner.calls == [("ct1", ["stop", "web"])]


def test_a_stop_is_confirmed_and_only_ids_of_a_list_are_passed(logged_in):
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/stop", {"keep": ["host:pypi.org"]})
    assert status == 400 and out.get("confirm") == "start-stop"
    for bad in (["--egress-all-allow"], ["host:"], ["bogus:x"], "host:x", ["host:a\nb"], [5], ["x"] * 201):
        logged_in.runner.calls.clear()
        status, out = logged_in("POST", "/api/hosts/ct1/starts/web/stop", {"confirm": True, "keep": bad})
        assert status == 400 and "keep" in out["error"], bad
        assert logged_in.runner.calls == [], "nothing ran"


def test_the_list_is_the_hosts_own(logged_in):
    logged_in.runner.answers[("keep",)] = (0, json.dumps(listing()), "")
    status, out = logged_in("GET", "/api/hosts/ct1/starts/web/keep")
    assert status == 200 and out["items"][0]["id"] == "host:pypi.org"
    assert logged_in.runner.calls[-1] == ("ct1", ["keep", "web", "--json"])
    logged_in.runner.answers[("keep",)] = (1, "", "sandbox-ai keep: web does not run")
    status, out = logged_in("GET", "/api/hosts/ct1/starts/web/keep")
    assert status == 502  # (the page asks as before then)


def test_keep_at_stop_is_a_default_whose_save_is_asked_first(logged_in):
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "keep_at_stop", "value": "always"})
    assert status == 400 and "keep_at_stop is ask, save, off" in out["error"]
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "keep_at_stop", "value": "save"})
    assert status == 400 and out.get("confirm") == "defaults-lower" and "without a question" in out["error"]
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "keep_at_stop", "value": "save",
                                                               "confirm": True})
    assert status == 200 and logged_in.runner.calls[-1] == ("ct1", ["defaults", "set", "keep_at_stop", "\"save\""])
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "keep_at_stop", "value": "off"})
    assert status == 200 and logged_in.runner.calls[-1] == ("ct1", ["defaults", "set", "keep_at_stop", "\"off\""])
    assert "keep_at_stop" in w.DEFAULT_KEYS and w.KEEP_AT_STOP == ("ask", "save", "off")


def test_a_team_stop_saves_each_members_chosen_items_then_stops_with_no_keep(logged_in):
    body = {"confirm": True, "keep": {"crew-claude": ["host:pypi.org"], "crew-codex": ["mcp:fetch"]}}
    status, out = logged_in("POST", "/api/hosts/ct1/teams/crew/stop", body)
    assert status == 200, out
    assert logged_in.runner.calls == [("ct1", ["keep", "crew-claude", "--yes", "--only=host:pypi.org"]),
                                      ("ct1", ["keep", "crew-codex", "--yes", "--only=mcp:fetch"]),
                                      ("ct1", ["team", "stop", "--no-keep", "crew"])]
    for bad in ({"other-claude": ["host:x"]}, ["host:x"], {"crew-claude": ["--x"]}):
        logged_in.runner.calls.clear()
        status, out = logged_in("POST", "/api/hosts/ct1/teams/crew/stop", {"confirm": True, "keep": bad})
        assert status == 400 and logged_in.runner.calls == [], bad
    logged_in.runner.calls.clear()
    status, out = logged_in("POST", "/api/hosts/ct1/teams/crew/stop", {"confirm": True})
    assert status == 200 and logged_in.runner.calls == [("ct1", ["team", "stop", "crew"])]


def test_an_older_host_is_told_the_version_it_needs():
    gate = next(entry for entry in w.NEWER if entry[2](["keep", "web", "--json"]))
    assert gate[0] == (0, 2, 18)
    assert gate[2](["stop", "web", "--no-keep"]) and gate[2](["defaults", "set", "keep_at_stop", "save"])
    assert gate[2](["team", "stop", "--no-keep", "crew"]) and not gate[2](["team", "stop", "crew"])
    assert not gate[2](["stop", "web"])  # a plain stop goes to any host


def test_the_kinds_are_keeps():
    import importlib.util
    spec = importlib.util.spec_from_file_location("keep_for_web_test", tw.ROOT / "sandbox" / "keep.py")
    keep = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(keep)
    assert w.KEEP_KINDS == keep.KINDS and w.KEEP_AT_STOP == keep.SETTINGS


PAGE = FAKE_DOM + r"""
const LISTS = __LISTS__;
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  let list = LISTS.ask;
  answer = (method, path) => {
    if (path === "/api/hosts/ct1/starts/web/keep") { if (list === null) throw new Error("unknown command keep"); return list; }
    return method === "GET" ? [] : { output: "" };
  };
  const stops = [];
  vm.runInContext('globalThis.__stops = []', context);
  const ask = () => vm.runInContext('confirmStop(__main, "web", "ct1", "Stop web on ct1?", (body) => { __stops.push(body); })', context);
  const buttons = () => main.all().filter(n => n.tagName === "button" && !n.hidden).map(n => n.textContent);
  // the list: a tick per item, ticked as the host says; Stop and save sends the ticked ones
  await ask(); await settle();
  result.buttons = buttons();
  result.text = main.textContent;
  const boxes = main.all().filter(n => n.tagName === "input");
  result.ticks = boxes.map(b => Boolean(b.checked));
  boxes[1].checked = true;
  button(main, "Stop and save").fire("click"); await settle();
  // Stop without saving
  await ask(); await settle();
  button(main, "Stop without saving").fire("click"); await settle();
  // Cancel: nothing
  await ask(); await settle();
  button(main, "Cancel").fire("click"); await settle();
  // nothing to save, a host that saves unasked, an older host: the plain question
  for (const which of ["empty", "save", "old"]) {
    list = which === "old" ? null : LISTS[which];
    await ask(); await settle();
    result[which] = buttons();
    button(main, "Yes, stop it").fire("click"); await settle();
  }
  result.stops = vm.runInContext('__stops', context);
  vm.runInContext('setLanguage("de")', context);
  result.german = vm.runInContext('[t("Stop and save"), t("Stop without saving"), t("approved once")]', context);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_page_asks_with_a_tick_per_item_and_sends_what_was_chosen(tmp_path):
    lists = {"ask": listing(), "empty": listing(items=[]), "save": listing(setting="save")}
    result = run_driver(tmp_path, PAGE.replace("__LISTS__", json.dumps(lists)), "keep")
    assert result["buttons"][-3:] == ["Stop and save", "Stop without saving", "Cancel"]
    assert "/srv/app/.sandbox-ai.json" in result["text"] and "approved once" in result["text"]
    assert "laxer than at its start" in result["text"]  # never saved: listed with why, no tick box
    assert result["ticks"] == [True, False, True]
    assert result["stops"][0] == {"confirm": True, "keep": ["host:pypi.org", "host:cdn.example", "mcp:fetch"]}
    assert result["stops"][1] == {"confirm": True, "keep": []}
    assert len(result["stops"]) == 5  # (Cancel sent nothing)
    for which in ("empty", "save", "old"):
        assert result[which][-2:] == ["Yes, stop it", "Cancel"], which
    assert result["stops"][2:] == [{"confirm": True}] * 3
    assert result["german"] == ["Stoppen und speichern", "Stoppen ohne Speichern", "einmal freigegeben"]


TEAM_PAGE = FAKE_DOM + r"""
const ANSWER = __ANSWER__;
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  answer = (method, path) => (path === "/api/hosts/ct1/teams/crew/keep" ? ANSWER : method === "GET" ? [] : { output: "" });
  vm.runInContext('globalThis.__stops = []', context);
  await vm.runInContext('confirmStop(__main, "crew", "ct1", "Stop the team crew on ct1?", (body) => { __stops.push(body); }, { team: true })', context);
  await settle();
  result.text = main.textContent;
  result.paths = (main.textContent.match(/\/srv\/app\/\.sandbox-ai\.json/g) || []).length;
  result.ticks = main.all().filter(n => n.tagName === "input").map(b => Boolean(b.checked));
  button(main, "Stop and save").fire("click"); await settle();
  result.stops = vm.runInContext('__stops', context);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_team_stop_question_names_the_file_once_and_sends_each_members_items(tmp_path):
    claude = {**listing(), "start": "crew-claude", "member": "claude"}
    codex = {**listing(items=[listing()["items"][2]]), "start": "crew-codex", "member": "codex"}
    result = run_driver(tmp_path, TEAM_PAGE.replace("__ANSWER__", json.dumps(
        {"team": "crew", "setting": "ask", "members": [claude, codex]})), "team-keep")
    assert result["paths"] == 1 and "crew-claude" in result["text"] and "crew-codex" in result["text"]
    assert result["ticks"] == [True, False, True, True]
    assert result["stops"] == [{"confirm": True, "keep": {"crew-claude": ["host:pypi.org", "mcp:fetch"],
                                                          "crew-codex": ["mcp:fetch"]}}]


# --- a resumed session is offered what its last run released for the run (2026-11-27) ------------------------------

def test_the_resume_s_last_run_list_is_the_hosts_own_and_its_answer_is_passed(logged_in):
    released = {"start": "web", "setting": "ask", "items": [
        {"id": "host:cdn.example.net", "kind": "host", "value": "cdn.example.net", "source": "approval",
         "scope": "run", "option": ["--allow-host", "cdn.example.net"], "offered": True, "why": None}]}
    logged_in.runner.answers[("keep",)] = (0, json.dumps(released), "")
    status, out = logged_in("GET", "/api/hosts/ct1/starts/web/again")
    assert status == 200 and out["items"][0]["id"] == "host:cdn.example.net"
    assert logged_in.runner.calls[-1] == ("ct1", ["keep", "web", "--last-run", "--json"])
    for again, words in ((True, ["--again"]), (["host:cdn.example.net"], ["--again-only=host:cdn.example.net"]),
                         (False, ["--no-again"]), ([], ["--no-again"])):
        logged_in.runner.calls.clear()
        status, out = logged_in("POST", "/api/hosts/ct1/starts/web/resume", {"again": again, "confirm": True})
        assert status == 200, out
        assert resumed(logged_in) == [("ct1", ["resume", *words, "web"])], again
    # Released again widens what the sandbox reaches: asked first; an id that is no item's is refused.
    logged_in.runner.calls.clear()
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/resume", {"again": True})
    assert status == 400 and out.get("confirm") == "net-allow" and logged_in.runner.calls == []
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/resume", {"again": ["--allow-all"], "confirm": True})
    assert status == 400 and logged_in.runner.calls == []


def resumed(logged_in):
    """What ran on the host for a resume, without the read of what its start names (session options: which secrets
    the host lacks is looked at first - test_web_resume_secrets)."""
    return [call for call in logged_in.runner.calls if call[1][:2] != ["session", "options"]]


# --- a resume or restart asks what you kept 'always' that its start does not read (2026-12-12) ------------------------

def test_the_kept_list_is_the_hosts_own_and_the_answer_goes_with_the_resume(logged_in):
    kept = {"start": "web", "project": "/srv/app/.sandbox-ai.json", "file": "trusted", "items": [
        {"id": "host:kept.example.org", "kind": "host", "value": "kept.example.org", "source": "project file",
         "option": ["--allow-host", "kept.example.org"], "applied": False, "offered": True,
         "why": "it is started with --no-config"}]}
    logged_in.runner.answers[("keep",)] = (0, json.dumps(kept), "")
    status, out = logged_in("GET", "/api/hosts/ct1/starts/web/kept")
    assert status == 200 and out["items"][0]["id"] == "host:kept.example.org"
    assert logged_in.runner.calls[-1] == ("ct1", ["keep", "web", "--kept-always", "--json"])
    for answer, words in ((True, ["--take-kept"]), (False, ["--no-take-kept"])):
        logged_in.runner.calls.clear()
        status, out = logged_in("POST", "/api/hosts/ct1/starts/web/resume",
                                {"restart": True, "take_kept": answer, "confirm": True})
        assert status == 200, out
        assert resumed(logged_in) == [("ct1", ["resume", "--restart", *words, "web"])], answer
    # Taking them in widens what the sandbox reaches: asked first; an answer that is no yes or no is refused.
    logged_in.runner.calls.clear()
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/resume", {"take_kept": True, "confirm": "start-restart"})
    assert status == 400 and out.get("confirm") == "net-allow" and logged_in.runner.calls == []
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/resume", {"take_kept": "--all", "confirm": True})
    assert status == 400 and logged_in.runner.calls == []


# --- every restart asks what the run released for the run (2026-12-02: the restart cards of the page too) ---------------

AGAIN_WORDS = [(True, ["--again"]), (["host:cdn.example.net"], ["--again-only=host:cdn.example.net"]),
               (False, ["--no-again"]), ([], ["--no-again"])]


def test_an_mcp_attach_with_a_restart_passes_the_answer_about_what_the_run_released(logged_in):
    """mcp attach --restart and mcp start --for START --restart take --again, --again-only ID and --no-again as resume
    --restart does: the page asks with the list of GET .../again first (a running start's: what its restart offers),
    and says its answer here ("again"). Releasing again widens what the sandbox reaches: asked first (net-allow)."""
    for again, words in AGAIN_WORDS:
        logged_in.runner.calls.clear()
        status, out = logged_in("POST", "/api/hosts/ct1/mcp/demo/attach",
                                {"start": "web", "restart": True, "again": again, "confirm": True})
        assert status == 200, out
        assert logged_in.runner.calls == [("ct1", ["mcp", "attach", "demo", "web", "--json", "--restart", *words])]
        logged_in.runner.calls.clear()
        status, out = logged_in("POST", "/api/hosts/ct1/mcp/demo/start",
                                {"for": "web", "restart": True, "again": again, "confirm": True})
        assert status == 200, out
        assert logged_in.runner.calls == [("ct1", ["mcp", "start", "--for=web", "--json", "--restart", *words, "demo"])]
    logged_in.runner.calls.clear()
    status, out = logged_in("POST", "/api/hosts/ct1/mcp/demo/attach",
                            {"start": "web", "restart": True, "again": True, "confirm": "mcp-restart"})
    status, out = logged_in("POST", "/api/hosts/ct1/mcp/demo/attach", {"start": "web", "restart": True, "again": True})
    assert status == 400 and out.get("confirm") in ("mcp-restart", "net-allow") and logged_in.runner.calls == []
    for bad in (["--allow-all"], "host:x", [5]):  # not ids of a list
        status, out = logged_in("POST", "/api/hosts/ct1/mcp/demo/attach",
                                {"start": "web", "restart": True, "again": bad, "confirm": True})
        assert status == 400 and logged_in.runner.calls == [], bad
    # An answer to the question of a restart goes with a restart.
    status, out = logged_in("POST", "/api/hosts/ct1/mcp/demo/attach", {"start": "web", "again": True, "confirm": True})
    assert status == 400 and "restart" in out["error"] and logged_in.runner.calls == []
    status, out = logged_in("POST", "/api/hosts/ct1/mcp/demo/start", {"for": "web", "again": False, "confirm": True})
    assert status == 400 and logged_in.runner.calls == []


def test_a_security_mode_restart_passes_the_answer_about_what_the_run_released(logged_in):
    for again, words in AGAIN_WORDS:
        logged_in.runner.calls.clear()
        status, out = logged_in("POST", "/api/hosts/ct1/mode/web",
                                {"mode": "high", "restart": True, "again": again, "confirm": True})
        assert status == 200, out
        assert logged_in.runner.calls == [("ct1", ["mode", "web", "high", "--yes", "--restart", *words, "--json"])]
    logged_in.runner.calls.clear()
    status, out = logged_in("POST", "/api/hosts/ct1/mode/web",
                            {"mode": "high", "restart": True, "drop": ["allow-host"], "again": ["host:a.example"],
                             "confirm": True})
    assert status == 200 and logged_in.runner.calls == [
        ("ct1", ["mode", "web", "high", "--yes", "--restart", "--drop-option=allow-host", "--again-only=host:a.example",
                 "--json"])]
    logged_in.runner.calls.clear()
    status, out = logged_in("POST", "/api/hosts/ct1/mode/web", {"mode": "high", "again": True, "confirm": True})
    assert status == 400 and "restart" in out["error"] and logged_in.runner.calls == []
    status, out = logged_in("POST", "/api/hosts/ct1/mode/web", {"mode": "high", "restart": True, "again": ["--x"],
                                                                 "confirm": True})
    assert status == 400 and logged_in.runner.calls == []


def test_a_host_older_than_the_restart_answer_restarts_without_it_and_says_so(logged_in, monkeypatch):
    """An older host's mcp attach and mode do not know --again: the restart runs there without it - as it ran before
    the page asked (bug class B2: never a refused restart, never a usage line) - and the answer says the host is
    older (tests/test_restart_answers_older_host.py: every restart, a version known or found out)."""
    hosts = w.module("hosts")
    monkeypatch.setattr(hosts, "older_than", lambda host, since: "0.2.50" if tuple(since) > (0, 2, 50) else None)
    monkeypatch.setattr(hosts, "known_version", lambda name, path=None: ("0.2.50", hosts.version_key("0.2.50")))
    status, out = logged_in("POST", "/api/hosts/ct1/mode/web", {"mode": "high", "restart": True, "again": False,
                                                                 "confirm": True})
    assert status == 200 and "0.2.50" in out["older"] and "--no-again" in out["older"], out
    assert not any("--no-again" in call[1] for call in logged_in.runner.calls)
    assert [call[1][:5] for call in logged_in.runner.calls] == [["mode", "web", "high", "--yes", "--restart"]]


RESTART_DRIVER = FAKE_DOM + r"""
const posts = () => calls.filter(c => c.method !== "GET").map(c => [c.path, JSON.parse(c.body)]);
const gets = () => calls.filter(c => c.method === "GET").map(c => c.path);
const byId = (id) => document.getElementById(id);
const LIST = __LIST__;
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.page = "logs"; state.hosts = [{ name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }];', context);
  let list = LIST;
  const PLAN = { mode: "high", was: "medium", direction: "stricter", can_live: true, can_restart: true, live: [], restart: [], drop: [],
                 confirm: false, opens: [], closes: [] };
  answer = (method, path, sent) => {
    if (path.endsWith("/again")) { if (list === null) throw new Error("unknown command keep"); return list; }
    if (path === "/api/hosts/ct1/mode/web" && method === "GET") return { mode: "medium", started: "medium", pending: [] };
    if (path === "/api/hosts/ct1/mode/web") return JSON.parse(sent || "{}").dry_run ? PLAN : Object.assign({}, PLAN, { applied: { restart: true } });
    return method === "GET" ? [] : { output: "ok" };
  };
  const reset = () => { calls.length = 0; main.children = []; };
  const buttons = () => main.all().filter(n => n.tagName === "button" && !n.hidden).map(n => n.textContent);
  const lastPost = () => posts().slice(-1)[0];
  // (1) More… on a running start, restart ticked: the question first, the answer goes with the restart
  const more = () => { vm.runInContext('moreCard(__main, { name: "web", id: "web-1", host: "ct1", state: "running", keep: true })', context); byId("more-mounts").value = ""; byId("more-mcp").value = ""; byId("more-workspaces").value = "/srv/lib"; byId("more-restart").checked = true; button(main, "Restart with these…").fire("click"); button(main, "Yes, resume it").fire("click"); };
  more(); await settle();
  result.moreAsked = [buttons().filter(b => /again|without them|Cancel/.test(b)), gets().filter(p => p.endsWith("/again")), posts().length, byId("again-card") ? byId("again-card").textContent : null];
  button(main, "Restart and release the ticked again").fire("click"); await settle();
  result.moreAll = lastPost();
  reset(); more(); await settle();
  const boxes = () => byId("again-card").all().filter(n => n.tagName === "input");
  boxes()[1].checked = false;
  button(main, "Restart and release the ticked again").fire("click"); await settle();
  result.moreSome = lastPost();
  reset(); more(); await settle();
  button(main, "Restart without them (forget them)").fire("click"); await settle();
  result.moreNone = lastPost();
  reset(); more(); await settle();
  const before = posts().length;
  button(byId("again-card"), "Cancel").fire("click"); await settle();
  result.moreCancel = [before, posts().length, Boolean(byId("again-card"))];
  // nothing kept, an older host: no question, the restart as before
  for (const which of ["empty", "old"]) {
    reset(); list = which === "old" ? null : { start: "web", setting: "ask", items: [] }; more(); await settle();
    result[which] = [Boolean(byId("again-card")), lastPost()];
  }
  list = LIST;
  // (2) the security mode's restart
  reset();
  vm.runInContext('modeCard(__main, { name: "web", id: "web-1", host: "ct1", state: "running", kind: "session", directory: "/d", keep: true, mode: "medium" })', context);
  await settle();
  const choice = byId("mode-choice");
  choice.value = "high"; choice.fire("change"); await settle();
  button(main, "Change and restart…").fire("click");
  button(main, "Yes, change and restart").fire("click"); await settle();
  result.modeAsked = [Boolean(byId("again-card")), posts().filter(([, b]) => !b.dry_run).length];
  button(main, "Restart and release the ticked again").fire("click"); await settle();
  result.modeAll = lastPost();
  // (3) an MCP server attached with a restart to a running start
  reset();
  vm.runInContext('globalThis.__parts = attachControls({ name: "mcp-files", host: "ct1" }, [{ name: "web", kind: "session", directory: "/d", state: "running", host: "ct1" }, { name: "old", kind: "session", directory: "/d2", state: "stopped", host: "ct1" }], __main)', context);
  const parts = vm.runInContext("__parts", context);
  main.append(...parts);
  const [attach, choose, label] = parts;
  choose.value = "web"; label.children.find(n => n.tagName === "input").checked = true;
  attach.fire("click");
  button(main, "Yes, attach and restart").fire("click"); await settle();
  result.attachAsked = [Boolean(byId("again-card")), posts().length];
  button(main, "Restart and release the ticked again").fire("click"); await settle();
  result.attachAll = lastPost();
  // a stopped start has no restart: nothing asked
  reset(); main.append(...parts);
  choose.value = "old"; attach.fire("click");
  button(main, "Yes, attach and restart").fire("click"); await settle();
  result.attachStopped = [Boolean(byId("again-card")), lastPost()];
  vm.runInContext('setLanguage("de")', context);
  result.german = vm.runInContext('[t("Restart and release the ticked again"), t("Restart without them (forget them)")]', context);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_every_restart_card_of_the_page_asks_what_the_run_released_for_the_run(tmp_path):
    """The page's More… (Restart with these), the security mode's Change and restart and an MCP server attached with a
    restart (a running start) read the start's list (GET .../again: what its restart would offer) and ask first, as
    Resume does - the buttons saying Restart -, and send the answer with the restart (the ticked ids - all of them is
    exactly those shown -, or false). Nothing kept or an older host: the restart as before. The German words are the desktop app's."""
    items = [{"id": "host:cdn.example.net", "kind": "host", "value": "cdn.example.net", "source": "approval",
              "scope": "run", "option": ["--allow-host", "cdn.example.net"], "offered": True, "why": None},
             {"id": "dns:192.0.2.53", "kind": "dns", "value": "192.0.2.53", "source": "net allow", "scope": None,
              "option": ["--nameserver", "192.0.2.53"], "offered": True, "why": None}]
    listed = {"start": "web", "setting": "ask", "items": items}
    result = run_driver(tmp_path, RESTART_DRIVER.replace("__LIST__", json.dumps(listed)), "restart-again")
    asked, reads, sent, card = result["moreAsked"]
    assert asked[-3:] == ["Restart and release the ticked again", "Restart without them (forget them)", "Cancel"]
    assert reads == ["/api/hosts/ct1/starts/web/again"] and sent == 0, "the list is read, nothing restarted yet"
    assert "cdn.example.net" in card and "192.0.2.53" in card
    assert result["moreAll"] == ["/api/hosts/ct1/starts/web/resume", {"workspaces": ["/srv/lib"], "mcp": [], "mounts": [],
                                                                      "restart": True, "confirm": True, "again": ["host:cdn.example.net", "dns:192.0.2.53"]}]
    assert result["moreSome"][1]["again"] == ["host:cdn.example.net"]
    assert result["moreNone"][1]["again"] is False
    assert result["moreCancel"] == [0, 0, False], "Cancel: nothing restarted"
    for which in ("empty", "old"):
        shown, post = result[which]
        assert shown is False and post[1] == {"workspaces": ["/srv/lib"], "mcp": [], "mounts": [], "restart": True,
                                              "confirm": True}, which
    assert result["modeAsked"] == [True, 0]
    assert result["modeAll"] == ["/api/hosts/ct1/mode/web", {"mode": "high", "restart": True, "drop": [], "confirm": True,
                                                             "again": ["host:cdn.example.net", "dns:192.0.2.53"]}]
    assert result["attachAsked"] == [True, 0]
    assert result["attachAll"] == ["/api/hosts/ct1/mcp/files/attach", {"start": "web", "restart": True, "confirm": True,
                                                                       "again": ["host:cdn.example.net", "dns:192.0.2.53"]}]
    assert result["attachStopped"][0] is False and "again" not in result["attachStopped"][1][1]
    assert result["german"] == ["Neu starten und die angehakten wieder freigeben", "Ohne sie neu starten (sie vergessen)"]


def test_every_restart_the_page_sends_asks_what_you_kept_always():
    """What you kept 'always' that a start does not read (resume --take-kept) is asked wherever the page restarts a
    start - the plain Resume, More… with a restart, the Network card's restart of the agent, an agent added with a
    restart (review 2026-12-21 R2-2), the security mode's restart, an MCP server attached or started for a start with a
    restart (R2-7) -, after what its run released, and the answer goes with the restart."""
    script = (tw.ROOT / "sandbox/web/app.js").read_text()
    assert script.count("await askKept(") == 7
    assert "askKept(main, s, button)" in script and 'askKept(main, { name, host }, again, true, "resume")' in script
    assert 'askKept(main, { name, host }, null, true, "agents")' in script and \
        'askKept(main, { name, host }, null, true, "mode")' in script, "agents add --restart, mode --restart"
    assert 'askKept(main || document.getElementById("main"), { name: start, host }, attach, true, "mcp")' in script, "mcp attach"
    assert 'askKept(main, { name: body.for, host }, null, true, "mcp")' in script, "mcp start --for START --restart"
    assert script.count("body.take_kept = kept") == 6
    for again, kept in (('askAgain(main, { name: body.for, host }, null, true, "mcp")', 'askKept(main, { name: body.for, host }'),
                        ('askAgain(main || document.getElementById("main"), { name: start, host }, attach, true, "mcp")',
                         'askKept(main || document.getElementById("main"), { name: start, host }')):
        assert script.index(again) < script.index(kept), "what was released is asked first"
    assert script.index("async function askKept") < script.index("async function reviewThenResume")


KEPT = {"start": "web", "project": "/d/.sandbox-ai.json", "file": "trusted", "items": [
    {"id": "host:kept.example.org", "kind": "host", "value": "kept.example.org", "source": "project file",
     "option": ["--allow-host", "kept.example.org"], "applied": False, "offered": True,
     "why": "it is started with --no-config"}]}


def test_the_mode_and_mcp_restarts_pass_the_answer_about_what_you_kept(logged_in):
    """mode --restart, mcp attach --restart and mcp start --for START --restart take --take-kept and --no-take-kept as
    resume --restart does (review 2026-12-21 R2-7); without a restart the answer is refused."""
    for answer, words in ((True, ["--take-kept"]), (False, ["--no-take-kept"])):
        logged_in.runner.calls.clear()
        status, out = logged_in("POST", "/api/hosts/ct1/mode/web",
                                {"mode": "high", "restart": True, "again": False, "take_kept": answer, "confirm": True})
        assert status == 200, out
        assert logged_in.runner.calls == [("ct1", ["mode", "web", "high", "--yes", "--restart", "--no-again", *words,
                                                   "--json"])]
        logged_in.runner.calls.clear()
        status, out = logged_in("POST", "/api/hosts/ct1/mcp/demo/attach",
                                {"start": "web", "restart": True, "take_kept": answer, "confirm": True})
        assert status == 200, out
        assert logged_in.runner.calls == [("ct1", ["mcp", "attach", "demo", "web", "--json", "--restart", *words])]
        logged_in.runner.calls.clear()
        status, out = logged_in("POST", "/api/hosts/ct1/mcp/demo/start",
                                {"for": "web", "restart": True, "take_kept": answer, "confirm": True})
        assert status == 200, out
        assert logged_in.runner.calls == [("ct1", ["mcp", "start", "--for=web", "--json", "--restart", *words, "demo"])]
    logged_in.runner.calls.clear()
    for path, body in (("/api/hosts/ct1/mode/web", {"mode": "high", "take_kept": True, "confirm": True}),
                       ("/api/hosts/ct1/mcp/demo/attach", {"start": "web", "take_kept": True, "confirm": True}),
                       ("/api/hosts/ct1/mcp/demo/start", {"for": "web", "take_kept": False, "confirm": True}),
                       ("/api/hosts/ct1/mcp/demo/start", {"take_kept": True, "confirm": True})):
        status, out = logged_in("POST", path, body)
        assert status == 400 and "restart" in out["error"] and logged_in.runner.calls == [], path
    status, out = logged_in("POST", "/api/hosts/ct1/mode/web", {"mode": "high", "restart": True, "take_kept": "--all",
                                                                 "confirm": True})
    assert status == 400 and logged_in.runner.calls == []


KEPT_DRIVER = FAKE_DOM + r"""
const posts = () => calls.filter(c => c.method !== "GET").map(c => [c.path, JSON.parse(c.body)]);
const byId = (id) => document.getElementById(id);
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.page = "logs"; state.hosts = [{ name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }];', context);
  const PLAN = { mode: "high", was: "medium", direction: "stricter", can_live: true, can_restart: true, live: [], restart: [], drop: [],
                 confirm: false, opens: [], closes: [] };
  answer = (method, path, sent) => {
    if (path.endsWith("/again")) return { start: "web", setting: "ask", items: [] };
    if (path.endsWith("/kept")) return __KEPT__;
    if (path === "/api/hosts/ct1/mode/web" && method === "GET") return { mode: "medium", started: "medium", pending: [] };
    if (path === "/api/hosts/ct1/mode/web") return JSON.parse(sent || "{}").dry_run ? PLAN : Object.assign({}, PLAN, { applied: { restart: true } });
    return method === "GET" ? [] : { output: "ok" };
  };
  const reset = () => { calls.length = 0; main.children = []; };
  const lastPost = () => posts().slice(-1)[0];
  const sent = () => posts().filter(([, b]) => !b.dry_run).length;
  const mode = async (which) => {
    reset();
    vm.runInContext('modeCard(__main, { name: "web", id: "web-1", host: "ct1", state: "running", kind: "session", directory: "/d", keep: true, mode: "medium" })', context);
    await settle();
    const choice = byId("mode-choice");
    choice.value = "high"; choice.fire("change"); await settle();
    button(main, "Change and restart…").fire("click");
    button(main, "Yes, change and restart").fire("click"); await settle();
    result["modeAsked" + which] = [Boolean(byId("kept-card")), sent()];
    button(byId("kept-card"), which).fire("click"); await settle();
    result["mode" + which] = [lastPost(), sent()];
  };
  await mode("Take them in"); await mode("Restart without them"); await mode("Cancel");
  const attachWith = async (which) => {
    reset();
    vm.runInContext('globalThis.__parts = attachControls({ name: "mcp-files", host: "ct1" }, [{ name: "web", kind: "session", directory: "/d", state: "running", host: "ct1" }], __main)', context);
    const parts = vm.runInContext("__parts", context);
    main.append(...parts);
    const [attach, choose, label] = parts;
    choose.value = "web"; label.children.find(n => n.tagName === "input").checked = true;
    attach.fire("click");
    button(main, "Yes, attach and restart").fire("click"); await settle();
    result["attachAsked" + which] = [Boolean(byId("kept-card")), posts().length];
    button(byId("kept-card"), which).fire("click"); await settle();
    result["attach" + which] = [lastPost(), posts().length];
  };
  await attachWith("Take them in"); await attachWith("Cancel");
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_mode_and_attach_restarts_of_the_page_ask_what_you_kept_always(tmp_path):
    """Review 2026-12-21 R2-7: the security mode's Change and restart and an MCP server attached with a restart read
    what you kept 'always' that the start does not read (GET .../kept) and ask, as Resume does; the answer goes with
    the restart ("take_kept"), Cancel restarts nothing."""
    result = run_driver(tmp_path, KEPT_DRIVER.replace("__KEPT__", json.dumps(KEPT)), "restart-kept")
    assert result["modeAskedTake them in"] == [True, 0], "asked before anything is changed"
    # (what the restart lacks there is asked first: audit 4 F11, test_web_resume_fix_plan)
    assert result["modeTake them in"] == [["/api/hosts/ct1/mode/web", {"mode": "high", "restart": True, "drop": [],
                                                                       "confirm": True, "take_kept": True}], 2]
    assert result["modeRestart without them"][0][1]["take_kept"] is False
    assert result["modeCancel"][1] == 0, "Cancel: nothing changed"
    assert result["attachAskedTake them in"] == [True, 0]
    assert result["attachTake them in"] == [["/api/hosts/ct1/mcp/files/attach", {"start": "web", "restart": True,
                                                                                  "confirm": True, "take_kept": True}], 2]
    assert result["attachCancel"][1] == 0


def test_the_restart_of_the_agent_and_a_server_started_for_a_start_ask_too():
    """The two restarts the driver above does not draw (the Network card's 'Restart the agent now', which is a resume
    --restart, and Start of an MCP server for a start with its restart ticked) read the list and ask first as well."""
    script = (tw.ROOT / "sandbox/web/app.js").read_text()
    assert 'askAgain(main, { name, host }, again, true, "resume")' in script, "the agent's restart (resume --restart)"
    assert 'askAgain(main, { name: body.for, host }, null, true, "mcp")' in script, "mcp start --for START --restart"


def test_the_release_again_card_sends_exactly_the_ids_it_showed():
    """Review 2026-12-21 r5 M1: every box ticked sent a bare --again, which released what an end of the run added
    after the card read its list (an address the human never saw). The card answers with the ids it showed."""
    script = (Path(__file__).resolve().parents[1] / "sandbox" / "web" / "app.js").read_text()
    start = script.index("async function askAgain(")
    body = script[start:script.index("\n}\n", start)]
    assert "close(ids.length ? ids : false)" in body and "close(true)" not in body
