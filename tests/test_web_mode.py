"""The web interface's running start: Security mode… (GET and POST /api/hosts/HOST/mode/NAME: `sandbox-ai mode` on
that host) - the mode now and the one of its start, a change shown first with what holds at once and what needs a
restart (the command's dry run), stricter sent at once, a laxer mode and a restart asked first; on the service a
laxer mode and a restart need {"confirm": true}, and a host without the command says: update it."""
import importlib.util
import json
from pathlib import Path
import shutil

import pytest

import test_web as tw
from test_web import FAKE_DOM, run_driver

ROOT = Path(__file__).resolve().parents[1]
w = tw.w

SHOWN = {"name": "web", "run": "claude-1", "mode": "medium", "started": "medium", "changed": None, "floor": None,
         "live": True, "live_why": None, "restartable": True, "restart_why": None, "pending": [],
         "modes": [{"name": m, "summary": f"what {m} is", "direction": d, "refused": None} for m, d in (
             ("lax", "laxer"), ("low", "laxer"), ("medium", "same"), ("high", "stricter"), ("paranoid", "stricter"))]}
STRICTER = {"name": "web", "was": "medium", "mode": "high", "started": "medium", "direction": "stricter",
            "refused": None, "confirm": False, "reset": True, "opens": [],
            "closes": [{"kind": "hosts", "values": ["example.org"], "text": "HTTPS to example.org"},
                       {"kind": "run", "values": [], "text": "what was allowed during the run"}],
            "live": [{"key": "network", "text": "what it may reach by default"},
                     {"key": "approval_scope", "text": "how long an answer may hold (approval scope)"}],
            "restart": [{"key": "limits", "text": "limits: memory 4g, pids 2048", "value": "memory 4g, pids 2048"},
                        {"key": "option", "text": "--allow-host example.org stays", "value": "--allow-host example.org"}],
            "drop": ["allow-host"], "can_live": True, "live_why": None, "can_restart": True, "restart_why": None,
            "applied": {"live": False, "restart": False}, "restart_error": None, "notes": []}
LAXER = {**STRICTER, "was": "medium", "mode": "low", "direction": "laxer", "confirm": True, "reset": False,
         "closes": [], "restart": [], "drop": [],
         "opens": [{"kind": "hosts", "values": ["pypi.org", "github.com"], "text": "HTTPS to pypi.org, github.com"}]}


def test_the_modes_are_the_launchers():
    spec = importlib.util.spec_from_file_location("modes_for_web_mode_test", ROOT / "sandbox/modes.py")
    modes = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modes)
    assert w.MODE_NAMES == modes.NAMES
    script = (ROOT / "sandbox/web/app.js").read_text()
    assert 'const MODE_NAMES = ["open", "lax", "low", "medium", "high", "paranoid"];' in script
    for key, (how, _) in modes.SWITCH.items():  # every key the command names has its words on the page
        if how in ("live", "both"):
            assert f"{key}: N_(" in script.split("const MODE_LIVE = {")[1].split("};")[0], key
        if how in ("restart", "both"):
            assert f"{key}: N_(" in script.split("const MODE_RESTART = {")[1].split("};")[0], key


@pytest.fixture
def api():
    runner = tw.FakeRunner()
    return w.Api(runner), runner


def changes(runner):
    return [args for _, args in runner.calls if "--dry-run" not in args and len(args) > 3]


def test_show_and_a_dry_run_are_reads(api):
    api, runner = api
    runner.answers[("mode", "web", "--json")] = (0, json.dumps(SHOWN), "")
    runner.answers[("mode", "web", "high", "--dry-run")] = (0, json.dumps(STRICTER), "")
    assert api.mode_show({"host": "ct1", "name": "web"}, {})["mode"] == "medium"
    assert api.mode_change({"host": "ct1", "name": "web"}, {"mode": "high", "dry_run": True})["direction"] == "stricter"
    assert [args for _, args in runner.calls] == [["mode", "web", "--json"],
                                                  ["mode", "web", "high", "--dry-run", "--json"]]


def test_stricter_is_sent_at_once_and_laxer_only_with_the_confirmation(api):
    api, runner = api
    runner.answers[("mode", "web", "high", "--dry-run")] = (0, json.dumps(STRICTER), "")
    runner.answers[("mode", "web", "low", "--dry-run")] = (0, json.dumps(LAXER), "")
    runner.answers[("mode", "web", "high", "--yes")] = (0, json.dumps({**STRICTER, "applied": {"live": True,
                                                                                              "restart": False}}), "")
    done = api.mode_change({"host": "ct1", "name": "web"}, {"mode": "high"})
    assert done["applied"]["live"] is True and changes(runner) == [["mode", "web", "high", "--yes", "--json"]]
    runner.calls.clear()
    with pytest.raises(w.Refused) as refused:
        api.mode_change({"host": "ct1", "name": "web"}, {"mode": "low"})
    assert refused.value.confirm == "mode-laxer" and "low instead of medium" in str(refused.value)
    assert "which opens: HTTPS to pypi.org, github.com" in str(refused.value) and changes(runner) == []
    api.mode_change({"host": "ct1", "name": "web"}, {"mode": "low", "confirm": True})
    assert changes(runner) == [["mode", "web", "low", "--yes", "--json"]]


def test_a_restart_is_asked_and_leaves_out_what_the_new_mode_refuses(api):
    api, runner = api
    with pytest.raises(w.Refused) as refused:
        api.mode_change({"host": "ct1", "name": "web"}, {"mode": "high", "restart": True, "drop": ["allow-host"]})
    assert refused.value.confirm == "mode-restart" and runner.calls == []
    api.mode_change({"host": "ct1", "name": "web"}, {"mode": "high", "restart": True, "confirm": True,
                                                     "drop": ["allow-host", "mount=/a:/b:rw"]})
    assert [args for _, args in runner.calls] == [["mode", "web", "high", "--yes", "--restart",
                                                   "--drop-option=allow-host", "--drop-option=mount=/a:/b:rw", "--json"]]


def test_a_refused_plan_is_said_and_nothing_is_changed(api):
    api, runner = api
    floor = "the security mode medium is below the floor of this start, high (the preset's mode high)"
    runner.answers[("mode", "web", "medium", "--dry-run")] = (1, json.dumps({**LAXER, "mode": "medium",
                                                                             "refused": floor}), "")
    # unconfirmed: the plan says it is refused - said, never a question about it, nothing changed
    assert api.mode_change({"host": "ct1", "name": "web"}, {"mode": "medium"})["refused"] == floor
    assert changes(runner) == []
    # confirmed: no plan first, the one command - which refuses it by itself (the floor), nothing changed
    runner.calls.clear()
    runner.answers[("mode", "web", "medium", "--yes")] = (1, json.dumps({**LAXER, "mode": "medium",
                                                                        "refused": floor}), "")
    assert api.mode_change({"host": "ct1", "name": "web"}, {"mode": "medium", "confirm": True})["refused"] == floor
    assert [args for _, args in runner.calls] == [["mode", "web", "medium", "--yes", "--json"]]


@pytest.mark.parametrize("body", [
    {"mode": "strict"}, {}, {"mode": "high", "restart": "yes"}, {"mode": "high", "dry_run": 1},
    {"mode": "high", "drop": ["allow-host"]}, {"mode": "high", "restart": True, "drop": ["--allow-host; rm"]},
    {"mode": "high", "restart": True, "drop": "allow-host"}])
def test_what_is_no_request_never_reaches_a_host(api, body):
    api, runner = api
    with pytest.raises(w.Refused):
        api.mode_change({"host": "ct1", "name": "web"}, body)
    with pytest.raises(w.Refused):
        api.mode_show({"host": "ct1", "name": "web; rm"}, {})
    assert runner.calls == []


def test_a_host_without_the_command_says_update_it_and_an_error_is_its_words(api):
    api, runner = api
    runner.answers[("mode",)] = (2, "", "sandbox-ai: unknown command 'mode'; see sandbox-ai --help")
    with pytest.raises(w.Refused) as old:
        api.mode_show({"host": "ct1", "name": "web"}, {})
    # (host-too-old since the direct-fix round: the page offers its update right there, then asks again)
    assert "does not know" in str(old.value) and old.value.code == "host-too-old"
    runner.answers[("mode",)] = (1, json.dumps({"error": "no sandbox is running"}), "sandbox-ai mode: no sandbox is running")
    with pytest.raises(w.Refused, match="no sandbox is running"):
        api.mode_show({"host": "ct1", "name": "web"}, {})


DRIVER = FAKE_DOM + r"""
const posts = () => calls.filter(c => c.method !== "GET").map(c => [c.path, JSON.parse(c.body)]);
const byId = (id) => document.getElementById(id);
const SHOWN = __SHOWN__, STRICTER = __STRICTER__, LAXER = __LAXER__;
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.page = "logs"; state.hosts = [{ name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }];', context);
  let now = Object.assign({}, SHOWN);
  answer = (method, path, sent) => {
    if (path === "/api/hosts/ct1/mode/web" && method === "GET") return now;
    if (path === "/api/hosts/ct1/mode/web") {
      const body = JSON.parse(sent || "{}"), plan = body.mode === "low" ? LAXER : STRICTER;
      if (body.dry_run) return plan;
      now = Object.assign({}, SHOWN, { mode: body.mode, pending: body.restart ? [] : ["limits: memory 4g, pids 2048"] });
      return Object.assign({}, plan, { applied: { live: !body.restart, restart: !!body.restart } });
    }
    if (method === "GET") return [];
    return { output: "done" };
  };
  vm.runInContext('modeCard(__main, { name: "web", id: "web-1", host: "ct1", state: "running", kind: "session", directory: "/d", keep: true, mode: "medium" })', context);
  await settle();
  const card = byId("mode-card"), choice = byId("mode-choice");
  const texts = () => card.all().map(n => n.textContent);
  const paragraphs = () => card.all().filter(n => n.tagName === "p").map(n => n.textContent);
  result.heading = card.all().find(n => n.tagName === "h2").textContent;
  result.now = paragraphs().find(text => text.startsWith("Security mode now"));
  result.options = choice.children.map(o => o.textContent);
  choice.value = "high"; choice.fire("change"); await settle();
  result.plan = card.all().filter(n => n.tagName === "li").map(n => n.textContent);
  result.sections = card.all().filter(n => n.tagName === "h3").map(n => n.textContent);
  result.buttons = card.all().filter(n => n.tagName === "button").map(n => n.textContent);
  button(card, "Change now").fire("click"); await settle();
  result.stricter = posts().slice(-1)[0];
  result.after = paragraphs().find(text => text.startsWith("Security mode now"));
  result.pending = paragraphs().find(text => text.startsWith("A restart still sets"));
  choice.value = "low"; choice.fire("change"); await settle();
  button(card, "Change now…").fire("click");
  result.question = texts().find(text => text.startsWith("Change web on ct1 to the laxer mode low now?"));
  result.unasked = posts().filter(([, body]) => body.mode === "low" && !body.dry_run).length;
  button(card, "Yes, change it").fire("click"); await settle();
  result.laxer = posts().slice(-1)[0];
  choice.value = "high"; choice.fire("change"); await settle();
  button(card, "Change and restart…").fire("click");
  result.restartQuestion = texts().find(text => text.startsWith("Restart web on ct1 with the security mode high?"));
  button(card, "Yes, change and restart").fire("click"); await settle();
  result.restart = posts().slice(-1)[0];
  result.listed = vm.runInContext('[modeText({ mode: "high", mode_started: "medium" }), modeText({ mode: "medium", mode_started: "medium" }), modeText({})]', context);
  vm.runInContext('setLanguage("de")', context);
  result.german = vm.runInContext('[t("Security mode…"), t("Change and restart…"), modeText({ mode: "high", mode_started: "medium" }), modeReach({ kind: "hosts", values: ["a.example"] })]', context);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_mode_card_shows_both_parts_and_asks_before_laxer_and_a_restart(tmp_path):
    source = DRIVER.replace("__SHOWN__", json.dumps(SHOWN)).replace("__STRICTER__", json.dumps(STRICTER)) \
        .replace("__LAXER__", json.dumps(LAXER))
    result = run_driver(tmp_path, source, "mode")
    assert result["heading"] == "Security mode of web on ct1" and result["now"] == "Security mode now: medium."
    assert result["options"] == ["Everything allowed (open)", "lax", "low", "medium ✓", "high", "paranoid"]
    assert result["sections"] == ["At once, while it runs", "Only with a restart (until then as it started)"]
    assert result["plan"] == [
        "what it may reach by default", "how long an answer may hold", "Closes: HTTPS to example.org",
        "Closes: what was allowed during the run (Network…, answers for the run): the mode asks again",
        "limits: memory 4g, pids 2048 (at once by hand: Resources…)",
        "--allow-host example.org stays until the restart; the new mode refuses it at a start: the restart leaves "
        "it out"]
    assert "Change now" in result["buttons"] and "Change and restart…" in result["buttons"]
    assert result["stricter"] == ["/api/hosts/ct1/mode/web", {"mode": "high"}], "stricter: at once, no question"
    assert result["after"] == "Security mode now: high (it started as medium)."
    assert result["pending"] == "A restart still sets: limits: memory 4g, pids 2048"
    assert "It opens: HTTPS to pypi.org, github.com." in result["question"] and result["unasked"] == 0
    assert result["laxer"] == ["/api/hosts/ct1/mode/web", {"mode": "low", "confirm": True}]
    assert "What runs in it ends; the agent continues its conversation." in result["restartQuestion"]
    assert "The restart leaves out: allow-host." in result["restartQuestion"]
    assert result["restart"] == ["/api/hosts/ct1/mode/web", {"mode": "high", "restart": True, "drop": ["allow-host"],
                                                           "confirm": True}]
    assert result["listed"] == ["high (was medium)", "medium", ""]
    assert result["german"] == ["Sicherheitsmodus…", "Ändern und neu starten…", "high (vorher medium)",
                                "HTTPS zu a.example"]


def test_the_row_of_a_running_start_has_the_button_and_says_its_mode():
    script = (ROOT / "sandbox/web/app.js").read_text()
    assert 'rowButton(t("Security mode…"), s.name, host' in script and "onclick: () => modeCard(main, s)" in script
    assert 't("Security mode: {mode}", { mode: modeText(s) })' in script
