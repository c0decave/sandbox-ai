"""The web interface's dead ends of the 0.2.90 gate, round R18 (its second pass): the Login… card of a Claude start
said "No setup token is kept on HOST (Logins: Setup token…)" and its give of a login that host does not keep ended in
"sandbox-ai login on HOST: exit status 1: no Claude setup token is kept (sandbox-ai login claude --setup-token)";
"Give to a running sandbox…" of a login offered running sessions only and said "a login is given to a sandbox that
runs" (login give takes stopped ones since 0.2.90); a schedule whose run runs now was refused with "let it end (or
stop its start), then remove it" (CLI, app and web); a hook of that name in a kit with "remove it first (sandbox-ai
kits remove-hook)"; `web user reset NAME` of a login that is not there with "no user NAME". Through the real entry
points: the service's routes, the page's JS, the commands' own main."""
import json
import os
from pathlib import Path
import shutil
from types import SimpleNamespace

import pytest

from test_web import FAKE_DOM, logged_in, run_driver, w  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
NODE = pytest.mark.skipif(not shutil.which("node"), reason="needs node")


def page(tmp_path, answers, setup, steps, name):
    """The page with the service's ANSWERS ({"METHOD path": answer, or a list of them given in turn}); SETUP draws
    what is tested into __main, STEPS act on it: {"opened", "posts", "gets", "text", "buttons"}."""
    return run_driver(tmp_path, FAKE_DOM + r"""
const ANSWERS = %s;
(async () => {
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.page = "logins"; state.hosts = [{ name: "local", kind: "local" }, { name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }];', context);
  vm.runInContext('globalThis.__opened = []; openTerminal = (params, title, done) => { globalThis.__opened.push(params); if (done) done(); }', context);
  answer = (method, path) => {
    const key = `${method} ${path}`;
    if (Object.prototype.hasOwnProperty.call(ANSWERS, key)) { const a = ANSWERS[key]; return Array.isArray(a) && a.length && a[0] && a[0].__seq ? (a.length > 2 ? a.splice(1, 1)[0] : a[1]) : a; }
    if (method === "GET") return [];
    return { output: "done" };
  };
  %s
  await settle();
  const click = async (text) => { const b = body.all().find(n => n.tagName === "button" && n.textContent === text && !n.hidden); if (!b) throw new Error(`no button ${text}: ` + body.all().filter(n => n.tagName === "button").map(n => n.textContent).join(" | ")); b.fire("click"); await settle(); };
  %s
  console.log(JSON.stringify({ opened: context.__opened, posts: calls.filter(c => c.method !== "GET").map(c => [c.path, c.body ? JSON.parse(c.body) : null]), gets: calls.filter(c => c.method === "GET").map(c => c.path), text: body.textContent, buttons: body.all().filter(n => n.tagName === "button" && !n.hidden).map(n => n.textContent), options: body.all().filter(n => n.tagName === "option").map(n => n.value) }));
})().catch(e => { console.error(e.stack); process.exit(1); });
""" % (json.dumps(answers), setup, steps), name)


def seq(*answers):
    return [{"__seq": True}, *answers]


# --- a login to give that its host does not keep ---------------------------------------------------------------------

@pytest.mark.parametrize("said, agent, token", [
    ("sandbox-ai login: no Claude setup token is kept (sandbox-ai login claude --setup-token); give the central login "
     "without --setup-token, or another session's with --from-session NAME", "claude", "1"),
    ("sandbox-ai login: no central codex login is stored (sandbox-ai login codex); give another session's with "
     "--from-session NAME (sandbox-ai login --status --sessions)", "codex", ""),
    ("sandbox-ai login: the central claude login is not usable (it has expired): sandbox-ai login claude", "claude", ""),
])
def test_a_give_of_a_login_that_host_does_not_keep_is_login_missing(logged_in, said, agent, token):
    logged_in.runner.answers[("login", "give")] = (1, "", said)
    body = {"run": "web", "check_only": True, **({"setup_token": True} if token else {"agent": agent})}
    status, out = logged_in("POST", "/api/hosts/ct1/session-logins/give", body)
    assert status == 409 and out["code"] == "login-missing", out
    assert out["params"] == {"host": "ct1", "agent": agent, "setup_token": token}, out
    assert "sandbox-ai login" not in out["error"]


def test_another_refusal_of_a_give_stays_as_it_was(logged_in):
    logged_in.runner.answers[("login", "give")] = (1, "", "sandbox-ai login: web is a codex session and runs no claude")
    status, out = logged_in("POST", "/api/hosts/ct1/session-logins/give", {"run": "web", "check_only": True})
    assert status == 502 and out["code"] == "command-failed", out


@NODE
def test_the_login_card_without_a_setup_token_keeps_one_right_there(tmp_path):
    """No token kept: Make one now… (a terminal there) and one typed in place, then the card read again."""
    sessions = {"sessions": [{"name": "web", "agent": "claude", "uses": "file", "info": {"fingerprint": "0123abcd"}}],
                "claude_setup_token": None}
    kept = dict(sessions, claude_setup_token={"fingerprint": "feedbeef"})
    result = page(tmp_path, {"GET /api/hosts/ct1/session-logins": seq(sessions, kept),
                             "POST /api/hosts/ct1/claude-setup-token": {"output": "kept"}},
                  "vm.runInContext('loginCard(__main, { name: \"web\", host: \"ct1\", agent: \"claude\", state: \"running\" })', context);",
                  "const field = body.all().find(n => n.tagName === 'input' && n.getAttribute('aria-label') === 'Setup token'); field.value = 'placeholder-setup-token-0123456789'; await click('Keep this one');",
                  "login-card-token")
    assert ["/api/hosts/ct1/claude-setup-token", {"token": "placeholder-setup-token-0123456789"}] in result["posts"]
    assert result["gets"].count("/api/hosts/ct1/session-logins") >= 2, result["gets"]
    assert "Logins: Setup token" not in result["text"]
    assert "The central setup token: feedbeef" in result["text"], result["text"][:600]


@NODE
def test_the_login_card_makes_a_setup_token_in_a_terminal_there(tmp_path):
    sessions = {"sessions": [{"name": "web", "agent": "claude", "uses": "file"}], "claude_setup_token": None}
    result = page(tmp_path, {"GET /api/hosts/ct1/session-logins": sessions},
                  "vm.runInContext('loginCard(__main, { name: \"web\", host: \"ct1\", agent: \"claude\", state: \"running\" })', context);",
                  "await click('Make one now…');", "login-card-make")
    assert result["opened"] == [{"kind": "login", "host": "ct1", "agent": "claude", "make_setup_token": "1"}]
    assert result["gets"].count("/api/hosts/ct1/session-logins") >= 2, "read again once the terminal ended"


@NODE
def test_a_give_refused_for_a_missing_login_logs_in_there_and_shows_it_again(tmp_path):
    refused = {"__status": 409, "__error": "no usable central codex login is kept there", "__code": "login-missing",
               "__params": {"host": "ct1", "agent": "codex", "setup_token": ""}}
    starts = [{"name": "api", "agent": "codex", "state": "running", "kind": "session"}]
    shown = {"login": {"fingerprint": "0123abcd"}, "source": "the central login"}
    result = page(tmp_path, {"GET /api/hosts/ct1/starts": starts,
                             "POST /api/hosts/ct1/session-logins/give": seq(refused, shown)},
                  "vm.runInContext('giveAgentLogin(__main, \"ct1\", \"codex\", null)', context);",
                  "await click('Show the login…'); await click('Log codex in on ct1 (terminal)…');", "give-login-missing")
    assert result["opened"] == [{"kind": "login", "host": "ct1", "agent": "codex"}], result["buttons"]
    gives = [p for p in result["posts"] if p[0].endswith("/session-logins/give")]
    assert len(gives) == 2 and all(p[1]["check_only"] for p in gives), gives
    assert "Yes, give it" in result["buttons"], result["buttons"]


@NODE
def test_give_a_login_offers_the_stopped_sessions_too(tmp_path):
    starts = [{"name": "zeta", "agent": "claude", "state": "stopped", "kind": "session"},
              {"name": "beta", "agent": "claude", "state": "running", "kind": "session"},
              {"name": "alpha", "agent": "claude", "state": "stopped", "kind": "session"},
              {"name": "other", "agent": "codex", "state": "running", "kind": "session"}]
    result = page(tmp_path, {"GET /api/hosts/ct1/starts": starts},
                  "vm.runInContext('giveAgentLogin(__main, \"ct1\", \"claude\", null)', context);", "", "give-stopped")
    assert result["options"] == ["beta", "", "alpha", "zeta"], result["options"]
    assert "(stopped: it takes it at its next start)" in result["text"]
    assert "a login is given to a sandbox that runs" not in result["text"]


# --- a schedule whose run runs now ----------------------------------------------------------------------------------

def schedule_module(tmp_path, monkeypatch):
    import importlib.util
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    spec = importlib.util.spec_from_file_location("schedule_for_r18", ROOT / "sandbox" / "schedule.py")
    S = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(S)
    S.save({"version": 1, "name": "nightly", "created": 1.0, "timing": {"kind": "every", "value": "1h"},
            "on_push": None, "agent": "claude", "options": [], "agent_args": [], "prompt": "Review", "preset": None,
            "preset_values": [], "board": None, "workdir": str(tmp_path), "ask": "off", "limit": 3600,
            "missed": "once", "keep_starts": 5, "commit": None, "push": None, "push_url": None, "notify": False,
            "paused": False})
    lock = S.Lock(S.state_dir("nightly") / "lock")
    S.write_private(S.state_dir("nightly") / "current.json", json.dumps({"run": "r1", "start": "nightly-1229020000"}))
    return S, lock


def test_a_schedule_whose_run_runs_is_removed_with_stop(tmp_path, monkeypatch):
    S, lock = schedule_module(tmp_path, monkeypatch)
    assert lock.got
    with pytest.raises(ValueError, match=r"runs now \(its start nightly-1229020000\): let it end, or remove it with "
                                         r"--stop"):
        S.remove_main(SimpleNamespace(name="nightly", keep_history=False, stop=False), out=lambda line: None)
    stopped = []

    def run(argv, **kwargs):
        stopped.append(argv[-2:])
        lock.release()  # (the run ends once its start stopped)
        return SimpleNamespace(returncode=0, stdout="", stderr="")
    monkeypatch.setattr(S.subprocess, "run", run)
    said = []
    assert S.remove_main(SimpleNamespace(name="nightly", keep_history=False, stop=True), out=said.append) == 0
    assert stopped == [["stop", "nightly-1229020000"]]
    assert not S.schedule_path("nightly").exists() and said[-1] == "sandbox-ai schedule: nightly removed"


def test_a_schedule_whose_run_runs_is_asked_about_on_a_terminal(tmp_path, monkeypatch):
    S, lock = schedule_module(tmp_path, monkeypatch)
    asked = []
    monkeypatch.setattr(S.fixes(), "choice_asked", lambda question, **kw: asked.append(question) or True)
    monkeypatch.setattr(S, "run_stopped", lambda name, out=print: lock.release())
    assert S.remove_main(SimpleNamespace(name="nightly", keep_history=False, stop=False), out=lambda line: None) == 0
    assert asked == ["a run of nightly runs now: stop its start nightly-1229020000, then remove nightly"]


def test_a_run_that_does_not_end_after_its_stop_removes_nothing(tmp_path, monkeypatch):
    S, lock = schedule_module(tmp_path, monkeypatch)
    ticks = iter(range(0, 10000, 100))
    with pytest.raises(ValueError, match="did not end within 300 s"):
        S.run_stopped("nightly", out=lambda line: None, wait=300, sleep=lambda s: None, clock=lambda: next(ticks),
                      run=lambda argv, **kw: SimpleNamespace(returncode=0, stdout="", stderr=""))
    assert S.schedule_path("nightly").exists()
    lock.release()


def test_the_service_names_the_run_and_stops_it_on_the_pages_word(logged_in):
    said = "sandbox-ai schedule remove: a run of nightly runs now (its start nightly-1229020000): let it end, or remove " \
           "it with --stop (its start is stopped first)"
    logged_in.runner.answers[("schedule", "remove", "nightly")] = (1, "", said)
    status, out = logged_in("POST", "/api/hosts/ct1/schedules/nightly/remove", {"confirm": True})
    assert status == 409 and out["code"] == "schedule-running", out
    assert out["params"] == {"host": "ct1", "name": "nightly", "start": "nightly-1229020000"}
    logged_in.runner.answers[("schedule", "remove", "nightly")] = (
        1, "", "sandbox-ai schedule remove: a run of nightly runs now: let it end, or remove it with --stop (its start "
               "is stopped first)")
    status, out = logged_in("POST", "/api/hosts/ct1/schedules/nightly/remove", {"confirm": True})
    assert status == 409 and out["params"]["start"] == "", out
    logged_in.runner.answers[("schedule", "remove", "nightly")] = (0, "sandbox-ai schedule: nightly removed", "")
    status, out = logged_in("POST", "/api/hosts/ct1/schedules/nightly/remove", {"confirm": True, "stop": True})
    assert status == 200, out
    assert logged_in.runner.calls[-1] == ("ct1", ["schedule", "remove", "nightly", "--stop"])


def test_an_older_host_is_told_before_remove_stop_or_a_hook_replace():
    assert w.newer_needed is not None
    gates = [what for since, what, test in w.NEWER if test(["schedule", "remove", "nightly", "--stop"])]
    assert gates and "--stop" in gates[0]
    assert [what for since, what, test in w.NEWER if test(["kits", "add-hook", "--replace", "--", "mine", "/x"])]


@NODE
def test_remove_of_a_running_schedule_asks_once_and_stops_it(tmp_path):
    refused = {"__status": 409, "__error": "a run of nightly runs now", "__code": "schedule-running",
               "__params": {"host": "ct1", "name": "nightly", "start": "nightly-1229020000"}}
    schedules = {"schedules": [{"name": "nightly", "agent": "claude", "running": False, "paused": False,
                                "state": "waiting"}], "timer": {"installed": True}}
    result = page(tmp_path, {"GET /api/hosts/ct1/schedules": schedules,
                             "POST /api/hosts/ct1/schedules/nightly/remove": seq(refused, {"output": "removed"})},
                  "vm.runInContext('state.page = \"starts\"; show = () => {}; schedulesSection(__main, \"ct1\", () => true)', context);",
                  "await click('Remove…'); await click('Yes, remove it'); await click('Stop it and remove');",
                  "schedule-running")
    removes = [p[1] for p in result["posts"] if p[0].endswith("/schedules/nightly/remove")]
    assert removes == [{"confirm": True}, {"confirm": True, "stop": True}], result["posts"]


# --- a hook of that name in the kit -----------------------------------------------------------------------------------

import test_kit_hooks as H  # noqa: E402
from test_kit_hooks import host, script  # noqa: E402,F401 - the fixture


def test_a_hook_of_that_name_is_replaced_with_replace(host, tmp_path):
    assert H.ctl("new", "mine", "--agent", "claude")[0] == 0
    hooks = H.k.kits_dir() / "mine/claude/hooks"
    assert H.ctl("add-hook", "mine", str(script(tmp_path, text="#!/bin/sh\necho one\n")), "--matcher", "Bash")[0] == 0
    newer = tmp_path / "newer"
    newer.mkdir()
    status, lines = H.ctl("add-hook", "mine", str(script(newer, text="#!/bin/sh\necho two\n")))
    assert status == 1 and (hooks / "check.sh").read_text().endswith("one\n")
    status, lines = H.ctl("add-hook", "mine", str(script(newer, text="#!/bin/sh\necho two\n")), "--replace")
    assert status == 0 and lines[0] == "kit mine: hook check.sh replaced for claude", lines
    assert (hooks / "check.sh").read_text().endswith("two\n")
    groups = json.loads((hooks / "hooks.json").read_text())["hooks"]
    commands = [h["command"] for entries in groups.values() for e in entries for h in e["hooks"]]
    assert len(commands) == 1 and commands[0].endswith("/check.sh"), groups
    assert "matcher" not in groups["PreToolUse"][0], "the old definition went with the old hook"


def test_the_refusal_says_replace_and_a_terminal_asks(host, tmp_path, monkeypatch):
    assert H.ctl("new", "mine", "--agent", "claude")[0] == 0
    assert H.ctl("add-hook", "mine", str(script(tmp_path)))[0] == 0
    errors = []
    assert H.kc.main(["add-hook", "mine", str(script(tmp_path))], out=lambda line: None, err=errors.append) == 1
    assert errors == ["sandbox-ai kits: kit mine already has the hook check.sh for claude; give --replace to put this "
                      "one in its place"], errors
    asked = []
    monkeypatch.setattr(H.kc, "replace_asked", lambda question: asked.append(question) or True)
    assert H.ctl("add-hook", "mine", str(script(tmp_path)))[0] == 0
    assert asked and asked[0].startswith("kit mine already has the hook check.sh for claude: replace it with ")


def test_a_replace_that_fails_puts_the_old_hook_back(host, tmp_path, monkeypatch):
    assert H.ctl("new", "mine", "--agent", "claude", "--agent", "codex")[0] == 0
    kit = H.k.kits_dir() / "mine"
    assert H.ctl("add-hook", "mine", str(script(tmp_path, text="#!/bin/sh\necho one\n")))[0] == 0
    before = {str(p.relative_to(kit)): p.read_bytes() for p in sorted(kit.rglob("*")) if p.is_file()}
    (kit / "codex/hooks/hooks.json").write_text("{not json")  # (the second agent fails)
    before["codex/hooks/hooks.json"] = b"{not json"
    newer = tmp_path / "newer"
    newer.mkdir()
    assert H.ctl("add-hook", "mine", str(script(newer, text="#!/bin/sh\necho two\n")), "--replace")[0] == 1
    after = {str(p.relative_to(kit)): p.read_bytes() for p in sorted(kit.rglob("*")) if p.is_file()}
    assert after == before


def test_the_service_offers_replace_for_a_hook_there(logged_in):
    said = "sandbox-ai kits: kit mine already has the hook check.sh for claude, codex; give --replace to put this " \
           "one in its place"
    logged_in.runner.answers[("kits", "add-hook")] = (1, "", said)
    status, out = logged_in("POST", "/api/hosts/ct1/kits/mine/add-hook", {"file": "/home/alice/check.sh", "confirm": True})
    assert status == 409 and out["code"] == "hook-there", out
    assert out["params"] == {"host": "ct1", "kit": "mine", "file": "check.sh", "agents": "claude, codex"}
    logged_in.runner.answers[("kits", "add-hook")] = (0, "kit mine: hook check.sh replaced for claude", "")
    status, out = logged_in("POST", "/api/hosts/ct1/kits/mine/add-hook",
                            {"file": "/home/alice/check.sh", "replace": True, "confirm": True})
    assert status == 200, out
    assert logged_in.runner.calls[-1] == ("ct1", ["kits", "add-hook", "--replace", "--", "mine", "/home/alice/check.sh"])


# --- web user reset of a login that is not there ----------------------------------------------------------------------

def test_reset_of_a_login_that_is_not_there_adds_it_on_a_terminal(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setattr(w, "typing_possible", lambda: True)
    asked = []
    monkeypatch.setattr(w.module("fixes"), "answer", lambda question, read=None: asked.append(question) or "y")
    monkeypatch.setattr(w, "enrol", lambda name, from_stdin, out, totp=True: {"password": "x", "totp": None,
                                                                              "totp_counter": None, "created": "now"})
    said = []
    assert w.cli(["user", "reset", "carol"], out=said.append) == 0
    assert asked == ["no user carol: add it now? [y/N]"] and said[-1] == "added carol"
    assert "carol" in w.load_users()
    monkeypatch.setattr(w, "typing_possible", lambda: False)
    with pytest.raises(ValueError, match="no user dave; sandbox-ai web user add dave makes it"):
        w.cli(["user", "reset", "dave"], out=said.append)
