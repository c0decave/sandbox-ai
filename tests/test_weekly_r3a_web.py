"""Weekly bug-class review 2026-12-27, R3-A: the GA classes (B1 wrong machine, B2 version skew, B9 identity keys, B13
parity, B22 target states) x the web interface (class-review/weekly-2026-12-27/R3-A.md). Through the service's real
routes (Service.handle, the Api, only the process faked) and the page's own JavaScript (FAKE_DOM: only fetch
answered)."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_web import FAKE_DOM, home, logged_in, run_driver, w  # noqa: E402,F401 (home: HOME and XDG isolated)

NODE = pytest.mark.skipif(not shutil.which("node"), reason="needs node")
APP = (ROOT / "sandbox" / "web" / "app.js").read_text()


# --- B13: a new sandbox and a preset from a session's settings (the app's "New from this sandbox") -----------------

@pytest.mark.parametrize("host", ["local", "ct1"])
@pytest.mark.parametrize("body,args", [
    ({}, ["session", "new-from", "web", "--json"]),
    ({"as": "web-2", "start": True}, ["session", "new-from", "web", "--json", "--name", "web-2", "--start"]),
    ({"workspaces": ["/srv/other ä"], "start": True},
     ["session", "new-from", "web", "--json", "--workspace", "/srv/other ä", "--start"]),
])
def test_a_new_sandbox_from_a_session_runs_session_new_from_on_its_host(logged_in, host, body, args):
    """The app has New sandbox with these settings… (session new-from); the web had no route at all (W8-9)."""
    status, out = logged_in("POST", f"/api/hosts/{host}/starts/web/new-from", body)
    assert status == 200, out
    assert logged_in.runner.calls[-1] == (host, args)


@pytest.mark.parametrize("body", [{"as": "-x"}, {"as": "a b"}, {"workspaces": ["relative"]}, {"workspaces": "/srv"},
                                  {"workspaces": ["/srv/../etc"]}, {"start": "yes"}, {"workspaces": ["/a"] * 17}])
def test_what_is_no_name_or_folder_never_reaches_the_host(logged_in, body):
    calls = len(logged_in.runner.calls)
    status, _ = logged_in("POST", "/api/hosts/ct1/starts/web/new-from", body)
    assert status == 400 and len(logged_in.runner.calls) == calls


def test_an_answer_with_problems_is_the_plan_not_a_failure(logged_in):
    """session new-from --json prints its plan with problems and exits 1 (a lent VPN): the page shows them."""
    plan = {"from": "web", "name": "web-2", "line": "sandbox-ai claude --session web-2", "problems": ["a lent VPN"]}
    logged_in.runner.answers[("session", "new-from")] = (1, json.dumps(plan), "sandbox-ai session new-from: a lent VPN")
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/new-from", {})
    assert status == 200 and out["problems"] == ["a lent VPN"], out


def test_a_session_a_canary_paused_is_its_canary_question_not_a_failure(logged_in):
    said = ("sandbox-ai session new-from: web is paused by a canary (a planted credential was read or sent: "
            "~/.aws/credentials): to start a new sandbox from it is your answer alone, never a flag's or a script's - "
            "asked on a terminal; or continue it first with: sandbox-ai canaries resume web (end it instead: "
            "sandbox-ai stop web)")
    logged_in.runner.answers[("session", "new-from")] = (1, "", said)
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/new-from", {"start": True})
    assert status != 200 and out.get("code") == "canary-paused", out


@pytest.mark.parametrize("host", ["local", "ct1"])
def test_a_preset_from_a_session_runs_session_preset_on_its_host(logged_in, host):
    status, out = logged_in("POST", f"/api/hosts/{host}/starts/web/preset",
                            {"id": "my-web", "title": "Web ä", "without_workspaces": True})
    assert status == 200, out
    assert logged_in.runner.calls[-1] == (host, ["session", "preset", "web", "--as", "my-web", "--title", "Web ä",
                                                 "--without-workspaces", "--json"])


@pytest.mark.parametrize("body", [{}, {"id": "My"}, {"id": "-x"}, {"id": "a/b"}, {"id": "ok", "title": "x\ny"},
                                  {"id": "ok", "title": "x" * 201}])
def test_a_preset_id_that_is_none_never_reaches_the_host(logged_in, body):
    calls = len(logged_in.runner.calls)
    status, _ = logged_in("POST", "/api/hosts/ct1/starts/web/preset", body)
    assert status == 400 and len(logged_in.runner.calls) == calls


def test_a_host_older_than_new_from_is_told_to_update_before_anything_runs(logged_in, monkeypatch):
    hosts = w.module("hosts")
    monkeypatch.setattr(hosts, "older_than", lambda host, since: "0.2.70" if since >= (0, 2, 73) else None)
    calls = len(logged_in.runner.calls)
    for path, body in (("/api/hosts/ct1/starts/web/new-from", {}), ("/api/hosts/ct1/starts/web/preset", {"id": "p"})):
        status, out = logged_in("POST", path, body)
        assert status == 409 and out["code"] == "host-too-old" and "0.2.73" in out["error"], (path, out)
    assert len(logged_in.runner.calls) == calls, "nothing ran on that host"


NEW_FROM_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.page = "starts"; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  const plan = { from: "web", agent: "claude", name: "web-2", line: "sandbox-ai claude --session web-2 --no-config --workspace /srv/w",
    workspaces: ["/srv/w"], dropped: ["--session"], problems: [], started: false };
  answer = (method, path, body) => {
    if (path.endsWith("/new-from")) return Object.assign({}, plan, JSON.parse(body).start ? { started: true, name: JSON.parse(body).as || "web-2" } : {});
    if (path.endsWith("/preset")) return { id: "my-web", path: "/home/u/.config/sandbox-ai/presets/my-web.json", left_out: ["--api-key"], values: {} };
    return [];
  };
  const s = { name: "web", host: "ct1", kind: "session", keep: true, state: "stopped", workspace: "/srv/w" };
  vm.runInContext("var __s = " + JSON.stringify(s), context);
  const row = vm.runInContext("startRow(__s, [], __main, false)", context);
  result.rowButtons = row.all().filter(n => n.tagName === "button").map(n => n.textContent);
  const oneOff = vm.runInContext('startRow({ name: "x", host: "ct1", kind: "run", state: "running" }, [], __main, false)', context);
  result.oneOff = oneOff.all().filter(n => n.tagName === "button").map(n => n.textContent);
  vm.runInContext("newFromCard(__main, __s)", context); await settle();
  const card = document.getElementById("new-from-card");
  result.plan = calls.filter(c => c.path.endsWith("/new-from")).map(c => [c.path, JSON.parse(c.body)]);
  result.line = card.textContent.includes("sandbox-ai claude --session web-2 --no-config --workspace /srv/w");
  document.getElementById("new-from-name").value = "web-3";
  document.getElementById("new-from-folder-other").checked = true;
  document.getElementById("new-from-folder-path").value = "/srv/neu";
  button(card, "Start it").fire("click"); await settle();
  result.started = JSON.parse(calls.filter(c => c.path.endsWith("/new-from")).pop().body);
  result.toasts = toasts();
  document.getElementById("new-from-preset-id").value = "my-web";
  button(card, "Save as preset").fire("click"); await settle();
  result.preset = calls.filter(c => c.path.endsWith("/preset")).map(c => [c.path, JSON.parse(c.body)]);
  result.presetSaid = toasts().join(" | ");
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_the_page_offers_new_from_a_session_and_starts_it_on_its_host(tmp_path):
    out = run_driver(tmp_path, NEW_FROM_DRIVER, "new-from")
    assert "New from…" in out["rowButtons"], out["rowButtons"]
    assert "New from…" not in out["oneOff"], "a one-off sandbox keeps no settings to start again"
    assert out["plan"] == [["/api/hosts/ct1/starts/web/new-from", {}]], out["plan"]
    assert out["line"], "the plan's command line is shown before anything starts"
    assert out["started"] == {"as": "web-3", "workspaces": ["/srv/neu"], "start": True}, out["started"]
    assert any("web-3" in t and "ct1" in t for t in out["toasts"]), out["toasts"]
    assert out["preset"] == [["/api/hosts/ct1/starts/web/preset", {"id": "my-web", "title": "web"}]], out["preset"]
    assert "my-web" in out["presetSaid"], out


def test_every_session_command_of_the_cli_has_a_web_route_or_its_reason():
    """SCAN (B13): a `sandbox-ai session` subcommand the web reaches by no route was a parity gap nobody listed
    (new-from and preset: the app had them, the web not). A new subcommand fails here until it is reached or held."""
    held = {"list": "the Sessions page (sandbox-ai list)", "attach": "the attach terminal (kind attach)",
            "pause": "starts/NAME/pause", "resume": "starts/NAME/resume", "stop": "starts/NAME/stop",
            "delete": "starts/NAME/delete", "status": "the Sessions page's row (list --json has it)",
            "plan": "copy --plan-folders (transfer-plan) says the same for the page"}
    run = subprocess.run([sys.executable, "-I", str(ROOT / "sandbox" / "main.py"), "session", "--help"],
                         capture_output=True, text=True, timeout=60)
    block = run.stdout.split("Commands:", 1)[1].split("Options:", 1)[0]
    commands = re.findall(r"^  ([a-z][a-z-]+)\s", block, re.M)
    assert "new-from" in commands and "duplicate" in commands, run.stdout
    web = "\n".join((ROOT / "sandbox" / name).read_text() for name in sorted(
        p.name for p in (ROOT / "sandbox").glob("webui_0*.py")))
    reached = set(re.findall(r'"session", "([a-z-]+)"', web))
    missing = [c for c in commands if c not in reached and c not in held]
    assert not missing, f"no web route runs session {missing}: add one (and the page's button) or hold it here"
    stale = [c for c in held if c in reached or c not in commands]
    assert not stale, f"held but reached or gone: {stale}"


# --- B2: "too old" from the host's version, never from the parser's words alone ------------------------------------

USAGE = ("usage: sandbox-ai session new-from [-h] [--name NEW] name\n"
         "sandbox-ai session new-from: error: the following arguments are required: name")


@pytest.mark.parametrize("version,too_old", [(("0.2.89", (0, 2, 89)), False), ((None, None), True)])
def test_a_parser_refusal_is_too_old_only_for_a_host_not_known_to_be_new_enough(logged_in, monkeypatch, version,
                                                                                  too_old):
    """too_old_said read argparse's words and the command alone (R1-A F5's pattern, the web's side): a host of the
    same version that refused the words was told to update, its Update ran, and the same refusal came back."""
    hosts = w.module("hosts")
    monkeypatch.setattr(hosts, "known_version", lambda name, path=None: version)
    monkeypatch.setattr(hosts, "older_than", lambda name, since, path=None, verify=False: None)
    logged_in.runner.answers[("session", "new-from")] = (2, "", USAGE)
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/new-from", {})
    assert status != 200
    assert (out.get("code") == "host-too-old") is too_old, out
    if not too_old:
        assert "the following arguments are required" in out["error"], out


# --- B9: the commands of a resume's fixes are its start's, not the last plan read of that host ---------------------

def plan_of(name):
    return {"questions": "all", "mode": "medium", "fixes": [
        {"id": "workspace:/srv/shared", "kind": "workspace", "missing": "m", "title": "t", "verdict": "offered",
         "command": f"sandbox-ai workspace remove {name} /srv/shared", "needed": True,
         "commands": [["sandbox-ai", "workspace", "remove", name, "/srv/shared"]]},
        {"id": f"toolchain:{name}", "kind": "toolchain", "missing": "m", "title": "t", "verdict": "offered",
         "command": f"sandbox-ai toolchain add {name}", "commands": [["sandbox-ai", "toolchain", "add", name]],
         "needed": True}]}


def test_two_resume_plans_of_one_host_each_fix_their_own_start(monkeypatch):
    """FIXES_SEEN was {host: the last plan}: the page's fix terminal for start a, opened after a plan of start b was
    read on the same host (another tab, another user), ran b's commands - `workspace remove b ...` for a's Fix - or
    refused a's own fix as "not one to run here"."""
    for key in list(w.FIXES_SEEN):
        monkeypatch.delitem(w.FIXES_SEEN, key)

    def runner(name, args, timeout=120, input=None):
        return 0, json.dumps(plan_of(args[-2])), ""
    api = w.Api(runner)
    api.dispatch("POST", "/api/hosts/local/starts/a/fix-plan", {})
    api.dispatch("POST", "/api/hosts/local/starts/b/fix-plan", {})
    _host, argv = w.terminal_command({"host": "local", "kind": "fix", "ids": "workspace:/srv/shared", "name": "a"})
    assert argv[2].endswith(" workspace remove a /srv/shared"), argv
    _host, argv = w.terminal_command({"host": "local", "kind": "fix", "ids": "toolchain:a", "name": "a"})
    assert argv[2].endswith(" toolchain add a"), argv
    _host, argv = w.terminal_command({"host": "local", "kind": "fix", "ids": "workspace:/srv/shared", "name": "b"})
    assert argv[2].endswith(" workspace remove b /srv/shared"), argv
    with pytest.raises(w.Refused):
        w.terminal_command({"host": "local", "kind": "fix", "ids": "toolchain:a", "name": "b"})
    with pytest.raises(w.Refused):
        w.terminal_command({"host": "local", "kind": "fix", "ids": "toolchain:a", "name": "-x"})


def test_the_page_names_the_start_of_its_fix_terminal():
    body = APP[APP.index("async function fixBeforeResume("):]
    body = body[:body.index("\n}\n")]
    assert re.search(r'kind: "fix", host, name, ids:', body), "the fix terminal of a resume names its start"


# --- B13: an SSH session watched live (the app's Watch and Watch and type) -----------------------------------------

@pytest.mark.parametrize("host", ["local", "ct1"])
@pytest.mark.parametrize("query,args", [
    ({"run": "web-1", "session": "s0001"}, ["ssh-keys", "watch", "web-1", "s0001"]),
    ({"run": "web-1", "session": "s0002", "type": "1"}, ["ssh-keys", "watch", "--type", "web-1", "s0002"]),
])
def test_an_ssh_session_is_watched_in_a_terminal_of_its_host(home, host, query, args):
    assert w.tool_command("ssh-watch", query) == args
    hosts = w.module("hosts")
    if host != "local":
        hosts.save({"ct1": hosts.check("ct1", {"ssh": "u@192.0.2.10", "port": 22})})
    target, argv = w.terminal_command({"host": host, "kind": "ssh-watch", **query})
    assert target == host and (argv[0] == "ssh") is (host != "local")


@pytest.mark.parametrize("query", [{"run": "-x", "session": "s0001"}, {"run": "web", "session": "1"},
                                   {"run": "web", "session": "s0001", "type": "yes"}, {"session": "s0001"}])
def test_an_ssh_watch_of_what_is_none_is_refused(home, query):
    with pytest.raises(w.Refused):
        w.tool_command("ssh-watch", query)


SSH_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.page = "ssh"; openTerminal = (params, title) => { globalThis.__opened.push(params); };', Object.assign(context, { __opened: [] }));
  answer = (method, path) => [{ id: "s0001", run: "web-1", kind: "shell", live: true, user: "git", target: "example.org" },
    { id: "s0002", run: "web-1", kind: "shell", live: false, recording: true }];
  await vm.runInContext("pages.ssh(__main)", context); await settle();
  const rows = main.all().filter(n => n.tagName === "tr");
  result.live = rows[1].all().filter(n => n.tagName === "button").map(n => n.textContent);
  result.ended = rows[2].all().filter(n => n.tagName === "button").map(n => n.textContent);
  button(rows[1], "Watch").fire("click"); await settle();
  button(rows[1], "Watch and type").fire("click"); await settle();
  result.opened = context.__opened;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_the_ssh_page_watches_a_live_session_with_and_without_typing(tmp_path):
    out = run_driver(tmp_path, SSH_DRIVER, "ssh-watch")
    assert "Watch" in out["live"] and "Watch and type" in out["live"], out
    assert "Watch" not in out["ended"], out
    assert out["opened"] == [{"kind": "ssh-watch", "host": "ct1", "run": "web-1", "session": "s0001"},
                             {"kind": "ssh-watch", "host": "ct1", "run": "web-1", "session": "s0001", "type": "1"}], out


# --- B13: a kept session's saved options, one taken out for its later starts (the app's Allowances: revoke) ---------

@pytest.mark.parametrize("host", ["local", "ct1"])
def test_a_sessions_saved_options_are_read_and_one_is_taken_out_on_its_host(logged_in, host):
    status, _ = logged_in("GET", f"/api/hosts/{host}/starts/web/options")
    assert status == 200 and logged_in.runner.calls[-1] == (host, ["session", "options", "web", "--json"])
    status, out = logged_in("POST", f"/api/hosts/{host}/starts/web/options",
                            {"drop": ["allow-host=example.org", "allow-pypi"]})
    assert status == 200, out
    assert logged_in.runner.calls[-1] == (host, ["session", "options", "web", "--drop-option=allow-host=example.org",
                                                 "--drop-option=allow-pypi", "--json"])


@pytest.mark.parametrize("drop", [[], "allow-pypi", ["--allow-pypi"], ["a\nb"], [""], ["x" * 641], [3], ["a"] * 33])
def test_what_is_no_saved_option_never_reaches_the_host(logged_in, drop):
    calls = len(logged_in.runner.calls)
    status, _ = logged_in("POST", "/api/hosts/ct1/starts/web/options", {"drop": drop})
    assert status == 400 and len(logged_in.runner.calls) == calls


def test_a_host_older_than_the_saved_options_change_is_told_to_update(logged_in, monkeypatch):
    hosts = w.module("hosts")
    monkeypatch.setattr(hosts, "older_than", lambda host, since: "0.2.75" if since >= (0, 2, 76) else None)
    calls = len(logged_in.runner.calls)
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/options", {"drop": ["allow-pypi"]})
    assert status == 409 and out["code"] == "host-too-old" and "0.2.76" in out["error"], out
    assert len(logged_in.runner.calls) == calls


OPTIONS_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.page = "starts"; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  let options = ["--allow-host=example.org", "--mode", "high", "--allow-pypi", "--", "--resume"];
  answer = (method, path, body) => {
    if (method === "GET" && path.endsWith("/options")) return { session: "web", state: "stopped", options };
    if (method === "POST" && path.endsWith("/options")) { options = ["--mode", "high", "--allow-pypi"]; return { session: "web", state: "stopped", options, changes: ["--allow-host=example.org taken out"], saved: true }; }
    return [];
  };
  const s = { name: "web", host: "ct1", kind: "session", keep: true, state: "stopped", workspace: "/srv/w" };
  vm.runInContext("var __s = " + JSON.stringify(s), context);
  const row = vm.runInContext("startRow(__s, [], __main, false)", context);
  result.rowButtons = row.all().filter(n => n.tagName === "button").map(n => n.textContent);
  vm.runInContext("savedOptionsCard(__main, __s)", context); await settle();
  let card = document.getElementById("saved-options-card");
  result.items = card.all().filter(n => n.tagName === "li").map(n => n.children[0].textContent);
  const first = card.all().find(n => n.tagName === "li");
  button(first, "Take out").fire("click"); await settle();
  result.sent = calls.filter(c => c.method === "POST").map(c => [c.path, JSON.parse(c.body)]);
  card = document.getElementById("saved-options-card");
  result.after = card.all().filter(n => n.tagName === "li").map(n => n.children[0].textContent);
  result.toasts = toasts();
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_the_page_lists_a_sessions_saved_options_and_takes_one_out(tmp_path):
    out = run_driver(tmp_path, OPTIONS_DRIVER, "saved-options")
    assert "Saved options…" in out["rowButtons"], out["rowButtons"]
    assert out["items"] == ["--allow-host=example.org", "--mode high", "--allow-pypi"], out["items"]
    assert out["sent"] == [["/api/hosts/ct1/starts/web/options", {"drop": ["allow-host=example.org"]}]], out["sent"]
    assert out["after"] == ["--mode high", "--allow-pypi"], out["after"]
    assert any("taken out" in t for t in out["toasts"]), out["toasts"]


# --- B22: a start still starting is said as such, with Try again (R1-A's "starting" of the live commands) -----------

STARTING = ("sandbox-ai mode: web is still starting: its supervisor does not answer yet (waited 20 s); "
            "see sandbox-ai list")


def test_a_start_still_starting_is_its_own_refusal_without_a_command_to_type(logged_in):
    logged_in.runner.answers[("mode",)] = (1, "", STARTING)
    status, out = logged_in("GET", "/api/hosts/ct1/mode/web")
    assert status == 409 and out["code"] == "start-starting" and out["params"]["name"] == "web", out
    assert "sandbox-ai list" not in out["error"], out


@NODE
def test_the_page_says_a_start_is_still_starting_and_offers_try_again(tmp_path):
    out = run_driver(tmp_path, FAKE_DOM + r"""
(async () => {
  const e = vm.runInContext('new ApiError(409, "web is still starting", null, "start-starting", { name: "web", host: "ct1" })', context);
  context.__e = e;
  const box = vm.runInContext("errorNotice(__e, null, () => {})", context);
  console.log(JSON.stringify({ text: box.textContent, buttons: box.all().filter(n => n.tagName === "button").map(n => n.textContent) }));
})().catch(e => { console.error(e.stack); process.exit(1); });
""", "starting")
    assert "web on ct1 is still starting" in out["text"], out
    assert "Try again" in out["buttons"], out
