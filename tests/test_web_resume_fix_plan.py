"""The web interface's Resume and restart ask what the start lacks first (direct-fix audit 4, F11): a kept session
whose image, toolchain, kit or browser image is gone on its host ended in "sandbox-ai resume failed on HOST (exit
status N)" with the launcher's English command hint. Now POST /api/hosts/HOST/starts/NAME/fix-plan runs `sandbox-ai
resume NAME ... --fix-plan` there (nothing is made), the page asks as a new start's form does (askFixPlan), a terminal
on that host does what was chosen (kind "fix": the commands of the plan the service got, never the browser's), the plan
is read again and the resume goes on. End to end too: the service against the real ./sandbox-ai with Podman faked."""
import json
import shutil
import subprocess

import pytest

import live_fakes as F
import test_web as tw
from test_web import FAKE_DOM, run_driver
from test_resume_fix_plan import stopped
from test_web_fix_plan import through

w = tw.w
CLAUDE = "localhost/claude-sandbox:latest"
NODE = pytest.mark.skipif(not shutil.which("node"), reason="needs node")


def test_end_to_end_the_plan_of_a_resume_and_the_terminal_that_does_it(tmp_path):
    host = F.Host(tmp_path / "h")
    directory = stopped(host)
    before = (directory / "session.json").read_text()
    api = w.Api(through(host))
    plan = api.dispatch("POST", "/api/hosts/local/starts/web/fix-plan", {})
    image = next(item for item in plan["fixes"] if item["kind"] == "image")
    assert image["verdict"] == "offered" and image["needed"] and image["command"] == "sandbox-ai build claude"
    assert "commands" not in image and plan["questions"] == "all"
    assert host.builds() == [] and (directory / "session.json").read_text() == before  # (nothing made or saved)
    # the terminal the page opens for what was chosen: that fix's own commands, as this machine's sandbox-ai
    target, argv = w.terminal_command({"host": "local", "kind": "fix", "ids": image["id"]})
    assert target == "local" and argv[:2] == ["sh", "-c"] and argv[2].endswith(" build claude")
    done = subprocess.run(host.command("build", "claude"), capture_output=True, text=True, env=host.env, timeout=300)
    assert done.returncode == 0 and CLAUDE in host.images(), done.stderr[-1500:]
    again = api.dispatch("POST", "/api/hosts/local/starts/web/fix-plan", {})
    assert [item for item in again["fixes"] if item["needed"]] == []


def test_end_to_end_a_kept_folder_that_overlaps_is_a_fix_of_the_plan_the_terminal_does(tmp_path):
    """The plan's own entry workspace:DIR (`sandbox-ai workspace remove NAME DIR`; CLI dead ends r4, Q9) was "manual"
    in the page ("run its command yourself"): `workspace` was no command a fix terminal runs."""
    from test_cli_direct_fix_r4 import login, saved_options, stopped_session
    host = F.Host(tmp_path / "h")
    login(host)
    host.add_image(CLAUDE)
    parent = str(host.workspace.parent.resolve())
    directory = stopped_session(host, extra=["--workspace", parent])
    api = w.Api(through(host))
    plan = api.dispatch("POST", "/api/hosts/local/starts/web/fix-plan", {})
    assert [(item["id"], item["verdict"]) for item in plan["fixes"]] == [(f"workspace:{parent}", "offered")], plan
    assert plan["fixes"][0]["command"] == f"sandbox-ai workspace remove web {parent}"
    assert saved_options(directory)[-2:] == ["--workspace", parent]  # (the question changed nothing)
    target, argv = w.terminal_command({"host": "local", "kind": "fix", "ids": plan["fixes"][0]["id"]})
    assert target == "local" and argv[:2] == ["sh", "-c"] and "main.py" in argv[2]
    assert argv[2].endswith(" workspace remove web " + w.shlex.quote(parent)), argv
    done = host.run("workspace", "remove", "web", parent)  # (what that terminal runs, as the host's user)
    assert done.returncode == 0, done.stderr[-1500:]
    assert saved_options(directory) == ["--workspace", str(host.workspace.resolve())]
    again = api.dispatch("POST", "/api/hosts/local/starts/web/fix-plan", {})
    assert again["fixes"] == [], again


def plan_runner(plan, calls):
    def runner(name, args, timeout=120, input=None):
        calls.append((name, list(args)))
        return 0, json.dumps(plan), ""
    return runner


def test_the_plan_takes_the_resumes_own_options_and_asks_no_confirmation():
    calls = []
    api = w.Api(plan_runner({"fixes": [], "questions": "each", "mode": "medium"}, calls))
    body = {"restart": True, "mcp": ["files"], "workspaces": ["/srv/lib"], "mode": "high",
            "mounts": [{"source": "/data", "destination": "/mnt/data", "mode": "rw"}]}
    answer = api.dispatch("POST", "/api/hosts/ct1/starts/web/fix-plan", body)
    assert answer == {"fixes": [], "questions": "each", "mode": "medium"}
    assert calls[-1] == ("ct1", ["resume", "--workspace=/srv/lib", "--mount=/data:/mnt/data:rw", "--mcp=files",
                                 "--restart", "--mode=high", "web", "--fix-plan"])
    with pytest.raises(w.Refused, match="mode is one of"):
        api.dispatch("POST", "/api/hosts/ct1/starts/web/fix-plan", {"mode": "--yes"})
    with pytest.raises(w.Refused):
        api.dispatch("POST", "/api/hosts/ct1/starts/web/fix-plan", {"mcp": ["--evil"]})


def test_only_what_a_terminal_there_can_do_is_offered_and_only_from_the_plan_the_service_got():
    plan = {"questions": "all", "mode": "medium", "fixes": [
        {"id": "image:x", "kind": "image", "missing": "the image", "title": "build it", "verdict": "offered",
         "command": "sandbox-ai build claude", "commands": [["sandbox-ai", "build", "claude"]], "needed": True},
        {"id": "toolchain:go", "kind": "toolchain", "missing": "go", "title": "add it", "verdict": "offered",
         "command": "sandbox-ai toolchain add go", "commands": [["sandbox-ai", "toolchain", "add", "go"]],
         "needed": True},
        {"id": "evil:x", "kind": "image", "missing": "m", "title": "t", "verdict": "offered", "command": "rm -rf /",
         "commands": [["rm", "-rf", "/"]], "needed": True},
        {"id": "evil:y", "kind": "image", "missing": "m", "title": "t", "verdict": "offered",
         "command": "sandbox-ai uninstall", "commands": [["sandbox-ai", "uninstall", "--yes"]], "needed": True},
        {"id": "option:with-claude", "kind": "option", "missing": "m", "title": "t", "verdict": "offered",
         "command": "sandbox-ai codex --with claude", "commands": [], "options": {"add": ["--with", "claude"]},
         "needed": True}]}
    api = w.Api(plan_runner(plan, []))
    answer = api.dispatch("POST", "/api/hosts/local/starts/web/fix-plan", {})
    assert [item["verdict"] for item in answer["fixes"]] == ["offered", "offered", "manual", "manual", "manual"]
    assert all(item["why"] for item in answer["fixes"][2:])
    _host, argv = w.terminal_command({"host": "local", "kind": "fix", "ids": "image:x,toolchain:go"})
    assert argv[:2] == ["sh", "-c"]
    first, second = argv[2].split(" && ")
    assert first.endswith(" build claude") and second.endswith(" toolchain add go") and "main.py" in first
    for ids in ("evil:x", "evil:y", "option:with-claude", "image:unknown", "", "image:x;id", None):
        with pytest.raises(w.Refused):
            w.terminal_command({"host": "local", "kind": "fix", "ids": ids})
    # another host's plan is not this host's, and an old plan is asked again
    w.FIXES_SEEN.pop("local")
    with pytest.raises(w.Refused, match="again"):
        w.terminal_command({"host": "local", "kind": "fix", "ids": "image:x"})


def test_on_another_host_the_fixes_run_over_its_ssh_as_that_hosts_sandbox_ai(monkeypatch, tmp_path):
    hosts = w.module("hosts")
    entry = {"ssh": "u@ct1.example", "port": 22}
    monkeypatch.setattr(hosts, "load", lambda path=None: {"ct1": entry})
    monkeypatch.setitem(w.FIXES_SEEN, "ct1", (w.time.monotonic(), {
        "image:x": [["sandbox-ai", "build", "claude"]], "toolchain:go": [["sandbox-ai", "toolchain", "add", "go"]]}))
    host, argv = w.terminal_command({"host": "ct1", "kind": "fix", "ids": "image:x"})
    assert host == "ct1" and argv[0] == "ssh" and argv[1] == "-tt" and argv[-2] == "u@ct1.example"
    assert argv[-1] == hosts.remote_command(entry, ["build", "claude"])
    _host, argv = w.terminal_command({"host": "ct1", "kind": "fix", "ids": "image:x,toolchain:go"})
    script = hosts.neutral_script(argv[-1])  # (one POSIX sh line, whatever the login shell there is)
    assert script == " && ".join(hosts.remote_command(entry, words) for words in (["build", "claude"],
                                                                                 ["toolchain", "add", "go"]))
    # the line as the host's login shell gets it, with a stand-in for its sandbox-ai: both ran, in order
    stub = tmp_path / ".local/bin/sandbox-ai"
    stub.parent.mkdir(parents=True)
    stub.write_text('#!/bin/sh\necho "ran $*"\n')
    stub.chmod(0o755)
    done = subprocess.run(["sh", "-c", argv[-1]], capture_output=True, text=True, timeout=30,
                          env={"HOME": str(tmp_path), "PATH": "/usr/bin:/bin"})
    assert done.stdout.split("\n")[:2] == ["ran build claude", "ran toolchain add go"], done


def test_a_host_whose_sandbox_ai_has_no_resume_plan_yet_is_said_so():
    def runner(name, args, timeout=120, input=None):
        return 2, "", "usage: sandbox-ai resume ...\nsandbox-ai: error: unrecognized arguments: --fix-plan\n"
    with pytest.raises(w.Refused):
        w.Api(runner).dispatch("POST", "/api/hosts/ct1/starts/web/fix-plan", {})
    assert any(test(["resume", "web", "--fix-plan"]) and since == (0, 2, 89) for since, _what, test in w.NEWER)


PLAN = {"questions": "all", "mode": "medium", "fixes": [
    {"id": "image:localhost/claude-sandbox:latest", "kind": "image", "missing": "the image of claude is not built",
     "title": "build it", "command": "sandbox-ai build claude", "duration": "~5 min", "unsigned": False,
     "security": "", "terminal": False, "needed": True, "verdict": "offered", "why": ""},
    {"id": "toolchain:go", "kind": "toolchain", "missing": "the toolchain go is not in the store", "title": "add it",
     "command": "sandbox-ai toolchain add go", "duration": "", "unsigned": False, "security": "", "terminal": False,
     "needed": True, "verdict": "offered", "why": ""}]}

PAGE = FAKE_DOM + r"""
const PLAN = __PLAN__;
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "local"; state.page = "starts"; state.hosts = [{ name: "local", kind: "local" }, { name: "ct2", kind: "ssh", ssh: "root@ct2", port: 22 }];', context);
  context.window.Terminal = function () {};
  const terminals = [];
  context.__terminals = terminals;
  vm.runInContext('openTerminal = (params, title, onClose) => { globalThis.__terminals.push([params, title, onClose]); };', context);
  let lacking = true;
  const plans = [], resumes = [];
  answer = (method, path, body) => {
    if (path === "/api/hosts/ct2/starts/web/fix-plan") { plans.push(JSON.parse(body)); return lacking ? PLAN : { fixes: [], questions: "all", mode: "medium" }; }
    if (path === "/api/hosts/ct2/starts/web/resume") { resumes.push(JSON.parse(body)); return { output: "resumed" }; }
    if (path.endsWith("/review")) return { review: null };
    if (path.endsWith("/again") || path.endsWith("/kept")) return { items: [] };
    return { __status: 404 };
  };
  const trigger = vm.runInContext('el("button", {}, "Resume")', context);
  main.append(trigger);
  const buttons = () => main.all().filter(n => n.tagName === "button" && !n.hidden).map(n => n.textContent);
  // Resume of a stopped session: the plan first, nothing resumed while it is asked
  vm.runInContext('reviewThenResume', context)(main, { name: "web", host: "ct2", state: "stopped" }, trigger);
  await settle(); await settle();
  result.asked = main.all().filter(n => n.tagName === "li").map(n => n.textContent.trim());
  result.buttons = buttons();
  result.resumesWhileAsked = resumes.length;
  button(main, "Fix all and start").fire("click"); await settle();
  result.terminal = terminals.map(([params, title]) => [params, title]);
  result.resumesWhileFixing = resumes.length;
  lacking = false;
  terminals[0][2](); await settle(); await settle();
  result.plans = plans.length;
  result.resumes = resumes.slice();
  result.resumed = document.getElementById("toasts").textContent.includes("web on ct2 resumed");
  // Cancel: nothing is resumed, nothing is said as a failure
  lacking = true; resumes.length = 0; terminals.length = 0;
  vm.runInContext('reviewThenResume', context)(main, { name: "web", host: "ct2", state: "stopped" }, trigger);
  await settle(); await settle();
  button(main, "Cancel").fire("click"); await settle();
  result.cancelled = [resumes.length, terminals.length, document.getElementById("toasts").textContent.includes("Could not resume")];
  // a restart (the Terminals page's, More…, the agent's): asked the same way, with the restart's own words
  plans.length = 0;
  const went = vm.runInContext('resumeStart', context)("ct2", "web", { restart: true, confirm: true, mcp: ["files"] });
  await settle(); await settle();
  result.restartPlan = plans[0];
  button(main, "Fix all and start").fire("click"); await settle();
  lacking = false;
  terminals[0][2](); await settle();
  result.restart = [await went, resumes.slice()];
  // a host that has no plan: resumed as before; a paused one is thawed without a plan
  plans.length = 0; resumes.length = 0;
  answer = (method, path, body) => { if (path.endsWith("/fix-plan")) { plans.push(1); return { __status: 409, __error: "too old", __code: "host-too-old" }; } if (path.endsWith("/resume")) { resumes.push(JSON.parse(body)); return { output: "ok" }; } return { __status: 404 }; };
  result.noPlan = [await vm.runInContext('resumeStart', context)("ct2", "web", { restart: true, confirm: true }), resumes.length];
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_the_page_asks_what_a_resume_lacks_does_it_in_a_terminal_there_then_resumes(tmp_path):
    result = run_driver(tmp_path, PAGE.replace("__PLAN__", json.dumps(PLAN)), "resume-fix-plan")
    assert result["asked"] == ["the image of claude is not built → build it: sandbox-ai build claude (~5 min)",
                               "the toolchain go is not in the store → add it: sandbox-ai toolchain add go"], result
    assert result["buttons"][-3:] == ["Fix all and start", "Choose…", "Cancel"], result
    assert result["resumesWhileAsked"] == 0 and result["resumesWhileFixing"] == 0, result
    # (the start the plan was read for: its own fixes, never another start's plan of that host - weekly R3-A, B9)
    assert result["terminal"] == [[{"kind": "fix", "host": "ct2", "name": "web",
                                    "ids": "image:localhost/claude-sandbox:latest,toolchain:go"},
                                   "what web lacks"]], result
    assert result["plans"] == 2 and result["resumes"] == [{}] and result["resumed"] is True, result
    assert result["cancelled"] == [0, 0, False], result
    assert result["restartPlan"] == {"restart": True, "mcp": ["files"]}, result
    assert result["restart"] == [{"output": "resumed"}, [{"restart": True, "confirm": True, "mcp": ["files"]}]], result
    assert result["noPlan"] == [{"output": "ok"}, 1], result


def test_every_resume_and_restart_of_the_page_goes_through_the_plan():
    """No POST .../resume beside resumeStart's own (a paused start's thaw has nothing to lack: act("resume"))."""
    source = (tw.WEB / "app.js").read_text()
    direct = [line.strip()[:120] for line in source.splitlines()
              if "/resume`, host)" in line and "/starts/" in line and "api(\"POST\"" in line]
    assert len(direct) == 1, direct
    assert source.count("resumeStart(") >= 5 and source.count("fixBeforeResume(") >= 6  # (Mode, MCP attach, Terminals)


def test_the_commands_a_fix_terminal_runs_are_the_launchers_own():
    import importlib.util
    spec = importlib.util.spec_from_file_location("fixes_for_web", tw.ROOT / "sandbox" / "fixes.py")
    fixes = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fixes)
    assert w.FIX_COMMANDS == fixes.COMMANDS
