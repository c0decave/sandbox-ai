"""Dead-end audit round 5, the command line and the web interface (class-review/r5-cli-web.md T4-T8, U3-U5; the
canary's part, T1-T3, U1, U2: tests/test_canary_pause_rule.py and tests/test_web_canary_pause.py): what a command or
a page lacks is offered where it is said, done, and the action goes on. Through the real ./sandbox-ai on a fake host
(tests/live_fakes.py), the service's real routes (FakeRunner answers as that host's sandbox-ai) and the page's JS."""
import importlib.util
import json
from pathlib import Path
import shutil
import sys
import types

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()

import live_fakes as F  # noqa: E402
from test_fixes_e2e import flat, login, on_terminal  # noqa: E402
from test_web import FAKE_DOM, FakeRunner, logged_in, run_driver, w  # noqa: E402,F401

NODE = pytest.mark.skipif(not shutil.which("node"), reason="needs node")


def load(name, path=None):
    spec = importlib.util.spec_from_file_location(f"{name}_for_r5_cli", ROOT / "sandbox" / (path or f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def host(tmp_path):
    return F.Host(tmp_path / "h")


@pytest.fixture
def two_hosts(logged_in):
    hosts = w.module("hosts")
    hosts.save({name: hosts.check(name, {"ssh": f"root@192.0.2.{n}"}) for n, name in ((10, "ct1"), (11, "ct2"))})
    return logged_in


# --- T4: --ssh-key NAME that is not kept: a plan entry, added in the terminal -----------------------------------

def test_an_unknown_ssh_key_is_an_entry_of_the_plan(host):
    login(host)
    done = host.run("claude", "--ssh-key", "nokey", "--fix-plan")
    assert done.returncode == 0, done.stderr[-1500:]
    item = [item for item in json.loads(done.stdout)["fixes"] if item["id"] == "ssh-key:nokey"]
    assert item and item[0]["needed"] and item[0]["terminal"], done.stdout
    assert item[0]["commands"] == [["sandbox-ai", "ssh-keys", "add", "nokey"]]


def test_ssh_keys_add_asks_what_it_lacks_on_a_terminal():
    keys = load("ssh_keys")
    args = types.SimpleNamespace(name="web", targets=None, secret=None, key_file=None)
    answers = iter(["deploy@example.org", "/keys/web"])
    keys.ask_values(args, read=lambda prompt: next(answers), terminal=True)
    assert (args.targets, args.secret, args.key_file) == ("deploy@example.org", "SSH_KEY_WEB", "/keys/web")
    args = types.SimpleNamespace(name="web", targets=None, secret=None, key_file=None)
    with pytest.raises(ValueError) as refused:  # (no terminal: both options named, nothing asked)
        keys.ask_values(args, read=lambda prompt: pytest.fail("asked"), terminal=False)
    assert "--secret SECRET" in str(refused.value) and "--for TARGET" in str(refused.value)
    args = types.SimpleNamespace(name="web", targets="a@example.org", secret="S", key_file=None)
    keys.ask_values(args, read=lambda prompt: pytest.fail("asked"), terminal=False)  # (given: as before)


# --- T5: --gpu nvidia without a CDI specification ----------------------------------------------------------------

def test_a_gpu_without_its_cdi_specification_is_an_entry_of_the_plan(host):
    login(host)
    if any(Path(folder).is_dir() and any(Path(folder).iterdir()) for folder in ("/etc/cdi", "/var/run/cdi", "/run/cdi")):
        pytest.skip("this machine has a CDI specification")
    done = host.run("claude", "--gpu", "nvidia", "--fix-plan")
    assert done.returncode == 0, done.stderr[-1500:]
    tool = [item for item in json.loads(done.stdout)["fixes"] if item["id"].startswith("tool:nvidia")]
    assert tool and tool[0]["verdict"] == "manual" and tool[0]["commands"][0][:2] == ["sudo", "nvidia-ctk"], done.stdout


# --- T6: --fix does what --yes does for a live action's missing part ------------------------------------------------

def test_the_fix_flag_does_a_live_actions_missing_parts(monkeypatch):
    launcher = load("agent_sandbox")
    fixes = launcher.FIXES
    item = fixes.fix("toolchain", "go", "the toolchain go is not in the store", "add it",
                     [["sandbox-ai", "toolchain", "add", "go"]])
    ran = []

    def run(chosen, **more):  # (fixes.run: what does the chosen fixes)
        ran.extend(command for fix in chosen for command in fix["commands"])
        return [fix["id"] for fix in chosen]
    monkeypatch.setattr(fixes, "run", run)
    monkeypatch.setattr(fixes, "on_terminal", lambda: False)
    with pytest.raises(ValueError) as refused:  # (no flag, no terminal: refused)
        launcher.offer_fixes(fixes.Missing("the toolchain go is not in the store", [item]))
    assert ran == [] and "sandbox-ai toolchain add go" in str(refused.value)
    monkeypatch.setenv(fixes.FIX_ENV, "1")
    assert launcher.offer_fixes(fixes.Missing("the toolchain go is not in the store", [item])) == ["toolchain:go"]
    assert ran == [["sandbox-ai", "toolchain", "add", "go"]]


# --- T7: a host tool a command needs is offered, not only named -----------------------------------------------------

@pytest.mark.parametrize("command, rest, tool", [("privacy-check", [], "git"), ("folder", ["own", "--root", "/x", "a"],
                                                                               "podman")])
def test_a_command_without_its_host_tool_offers_the_package(monkeypatch, capsys, command, rest, tool):
    main = load("main")
    asked = []

    class Fixes:
        @staticmethod
        def need_tools(tools, said, about="this command", **more):
            asked.append((list(tools), said, about))
            raise ValueError(f"{said}\nWhat fixes it (copy these lines), then run it again:\n  sudo apt install {tool}")
    monkeypatch.setattr(main, "module", lambda name: Fixes)
    monkeypatch.setattr(shutil, "which", lambda name: None)
    assert main.tools_first(command, rest, platform="linux") == 1
    assert asked and asked[0][0] == [tool] and asked[0][2] == f"sandbox-ai {command}"
    assert f"sudo apt install {tool}" in capsys.readouterr().err
    asked.clear()
    assert main.tools_first(command, [*rest, "--help"], platform="linux") is None and not asked  # (its help: as ever)
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")
    assert main.tools_first(command, rest, platform="linux") is None and not asked
    assert main.tools_first("folder", ["create", "/x"], platform="linux") is None  # (only what needs the tool)
    assert main.tools_first("list", [], platform="linux") is None


def test_a_zstd_archive_without_zstd_offers_it(monkeypatch, tmp_path):
    pack = load("homepack")
    monkeypatch.setattr(pack, "zstd", lambda: None)
    asked = []
    monkeypatch.setattr(pack, "zstd_offered", lambda path: asked.append(path))
    with pytest.raises(pack.PackError) as refused:
        with pack.reader(tmp_path / "home.tar.zst"):
            pass
    assert asked == [tmp_path / "home.tar.zst"] and "zstd is not installed" in str(refused.value)


# --- T7b: a host too old for a command: its update offered, then the command again --------------------------------

def test_a_host_too_old_is_offered_its_update_and_the_command_runs_again(monkeypatch):
    hosts = load("hosts")
    ran, asked = [], []
    monkeypatch.setattr(hosts.FIXES(), "on_terminal", lambda: True)
    done = hosts.update_offered("ct1", "ct1: the sandbox-ai there is older", terminal=True,
                                read=lambda prompt: asked.append(prompt) or "y",
                                run_command=lambda command, terminal=False: ran.append(command) or (0, []))
    assert done is True and ran == [["sandbox-ai", "hosts", "update", "ct1"]] and asked
    assert hosts.update_offered("ct1", "older", terminal=False) is False  # (nobody to ask: the refusal stands)
    assert hosts.update_offered("local", "older", terminal=True, read=lambda prompt: "y") is False
    ran.clear()
    assert hosts.update_offered("ct1", "older", terminal=True, read=lambda prompt: "n",
                                run_command=lambda command, terminal=False: ran.append(command) or (0, [])) is False
    assert ran == []


def test_a_remote_session_view_of_an_older_host_updates_and_asks_again(monkeypatch):
    inspect = load("session_inspect")
    calls, offered = [], []

    class Hosts:
        @staticmethod
        def run_reached(host, args, timeout=300):
            calls.append(args)
            return (2, "", "sandbox-ai session: error: argument command: invalid choice: 'files'") if len(calls) == 1 \
                else (0, json.dumps({"files": []}), "")

        @staticmethod
        def update_offered(host, message, **more):
            offered.append((host, message))
            return True

        @staticmethod
        def too_old_error(host, text):  # (r8 C8-4: code host-too-old)
            return ValueError(text)

        @staticmethod
        def too_old_there(host, status, out, err):  # (its version is older: weekly review 2026-12-27, B2)
            return status == 2

        @staticmethod
        def for_here(text, host):  # (transfer_parts': the module stand-in answers for every module)
            return text
    monkeypatch.setattr(inspect, "module", lambda name: Hosts)
    assert inspect.remote("ct1", ["files", "web"]) == {"files": []}
    assert len(calls) == 2 and offered and offered[0][0] == "ct1" and "is older" in offered[0][1]
    calls.clear()
    Hosts.update_offered = staticmethod(lambda host, message, **more: False)
    Hosts.run_reached = staticmethod(lambda host, args, timeout=300: (2, "", "error: invalid choice: 'files'"))
    with pytest.raises(ValueError) as refused:  # (declined, or nobody to ask: the line as before)
        inspect.remote("ct1", ["files", "web"])
    assert "sandbox-ai hosts update ct1" in str(refused.value)


# --- T8: mcp attach --live to a stopped start asks to start it ---------------------------------------------------------

def test_a_live_mcp_attach_finds_a_stopped_start_awake():
    text = (ROOT / "sandbox" / "mcp_04_start_attach.py").read_text()
    assert 'find_awake(start, "the attach", stopped=True)' in text


# --- U4: a paused start and a stopped one: the page's button, not a command to type ---------------------------------

@pytest.mark.parametrize("path, body, words, said, code", [
    ("/api/hosts/ct1/mode/web", {"mode": "high", "confirm": True}, ("mode",),
     "sandbox-ai mode: web is paused: resume it first (sandbox-ai resume web)", "start-paused"),
    ("/api/hosts/ct1/limits/web", {"memory": "2g", "confirm": True}, ("limits",),
     "sandbox-ai limits: the sandbox is paused: resume it first (sandbox-ai resume web), then change it",
     "start-paused"),
    ("/api/hosts/ct1/mode/web", {"mode": "high", "confirm": True}, ("mode",),
     "sandbox-ai workspace: web is stopped, and a workspace kept for its next start is mounted as its start mounts "
     "the others (writable: it is not started with --workspace-ro): start it first (sandbox-ai resume web), then add "
     "it with --ro for that run", "start-stopped"),
])
def test_a_paused_or_stopped_start_is_said_with_its_resume_as_a_code(two_hosts, path, body, words, said, code):
    two_hosts.runner.answers[words] = (1, "", said + "\n")
    status, out = two_hosts("POST", path, body)
    assert status == 409 and out.get("code") == code, out
    assert out["params"]["host"] == "ct1" and out["params"]["name"] == "web", out
    assert "sandbox-ai resume" not in out["error"], "no command to type: the page resumes it"


def test_a_live_attach_to_a_stopped_start_is_start_stopped():
    said = "web does not run (stopped): --live is for a running sandbox; without it the server is attached for its " \
           "next start"
    assert w.failure_code(["mcp", "attach"], 1, said)[0] == "start-stopped"
    said = "web does not run (stopped): attach is for a running sandbox; a kit for its next start: sandbox-ai resume " \
           "web --kit demo"
    code, params = w.failure_code(["kits", "attach"], 1, said)
    assert code == "start-stopped" and params["name"] == "web"
    assert w.failure_code(["kits", "attach"], 1, "web does not run (damaged): attach is for a running sandbox") is None


PAUSED_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  const sent = [];
  let running = false;
  answer = (method, path, body) => {
    sent.push(path.replace("/api/hosts/ct1/", ""));
    if (path.endsWith("/starts/web/resume")) { running = true; return { output: "" }; }
    if (path.endsWith("/mode/web")) return running ? { mode: "high" } : { __status: 409, __error: "web is paused", __code: "start-paused", __params: { host: "ct1", name: "web" } };
    return { __status: 404 };
  };
  let caught = null;
  try { await vm.runInContext('api("POST", hostPath("/mode/web", "ct1"), { mode: "high" })', context); } catch (e) { caught = e; }
  context.__e = caught;
  const box = vm.runInContext('errorNotice(__e)', context);
  document.body.append(box);
  result.text = box.textContent;
  box.all().find(n => n.tagName === "button" && n.textContent === "Resume web and go on").fire("click");
  await settle();
  result.sent = sent;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_the_page_resumes_the_paused_start_and_sends_the_same_again(tmp_path):
    result = run_driver(tmp_path, PAUSED_DRIVER, "paused")
    assert result["text"].startswith("web on ct1 is paused."), result
    # (through resumeStart: what the start lacks is asked about first - its plan - then the resume, then the same)
    assert result["sent"][:4] == ["mode/web", "starts/web/fix-plan", "starts/web/resume", "mode/web"], result


# --- U3: Logs and Activity say why the starts could not be listed, with the fix ------------------------------------

LIST_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  let fail = true, asked = 0;
  answer = (method, path) => {
    if (path.endsWith("/starts")) { asked += 1; return fail ? { __status: 502, __error: "ct1 did not answer", __code: "host-unreachable", __params: { host: "ct1" } } : []; }
    return {};
  };
  for (const page of ["logs", "activity"]) {
    const main = vm.runInContext('el("div", {})', context);
    document.body.append(main);
    vm.runInContext(`state.page = "${page}"`, context);
    await vm.runInContext(`pages.${page}`, context)(main);
    await settle();
    result[page] = main.textContent;
    result[page + "Again"] = Boolean(main.all().find(n => n.tagName === "button" && n.textContent === "Try again"));
  }
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
@pytest.mark.parametrize("page", ["logs", "activity"])
def test_a_page_whose_list_failed_says_so_with_try_again(tmp_path, page):
    result = run_driver(tmp_path, LIST_DRIVER, "list-failed")
    assert "The starts on ct1 could not be listed" in result[page], result[page][:600]
    assert result[page + "Again"], "the refusal carries Try again"


# --- U5: a command that failed can be tried again where the page can do the same again --------------------------------

def test_a_failed_command_offers_try_again():
    text = (ROOT / "sandbox" / "web" / "app.js").read_text()
    line = next(line for line in text.splitlines() if "function retryOffer" in line or '"changed-meanwhile"' in line
                and "includes(e.code)" in line)
    retry = text[text.index("function retryOffer"):][:400]
    assert '"command-failed"' in retry, line


# --- a damaged start (its session.json cannot be read) is deleted by a command, not by rm in a terminal -------------

def damaged(host, name="broken"):
    directory = host.home / ".local/state/sandbox-ai/sessions" / name
    (directory / "home").mkdir(parents=True)
    (directory / "home" / "note.txt").write_text("x")
    (directory / "session.json").write_text("{ not json")
    return directory


def test_a_damaged_start_is_deleted_by_its_command(host):
    directory = damaged(host)
    refused = host.run("delete", "broken", "--yes")
    assert refused.returncode != 0 and "sandbox-ai delete broken --damaged --yes" in flat(refused.stderr), refused.stderr
    asked = host.run("delete", "broken", "--damaged")
    assert asked.returncode != 0 and "repeat with --yes" in asked.stderr and directory.is_dir(), asked.stderr
    done = host.run("delete", "broken", "--damaged", "--yes")
    assert done.returncode == 0 and not directory.exists(), done.stderr
    assert "broken" not in host.run("list", "--all").stdout


def test_a_damaged_start_whose_supervisor_runs_is_not_deleted(host):
    import subprocess
    directory = damaged(host)
    (directory / "tmux").mkdir()
    supervisor = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)", "agent_sandbox.py",
                                   "--tmux-socket-dir", str(directory / "tmux")])
    try:
        refused = host.run("delete", "broken", "--damaged", "--yes")
        assert refused.returncode != 0 and f"PID {supervisor.pid}" in refused.stderr and directory.is_dir(), \
            refused.stderr
    finally:
        supervisor.kill()
        supervisor.wait()


def test_the_damaged_flag_is_only_for_a_damaged_start():
    starts = load("starts")
    with pytest.raises(ValueError) as refused:
        starts.act("delete", "nothing-of-that-name-r5", damaged=True, yes=True)
    assert "Traceback" not in str(refused.value)
