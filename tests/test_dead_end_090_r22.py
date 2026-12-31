"""Dead-end round R22 of the 0.2.90 gate (sessions, third pass, 2026-12-29): a host's start named HOST:NAME in the
commands of a start, a file marked as a login or key, an MCP server no catalog has in a resume's plan, a packed HOME's
session files, a damaged start's why - each offered and done in place, never a line to copy. Through the real entry
point (./sandbox-ai) where it can be."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))


# --- remote parity: HOST:NAME in attach, stop, resume, rename, why, keep and the session subcommands ---------------

def kept_session(home, name="web", agent="claude"):
    """A stopped kept session NAME in the state folder of the HOME of a machine of these tests."""
    workspace = home / "src" / name
    workspace.mkdir(parents=True)
    directory = home / ".local/state/sandbox-ai/sessions" / name
    (directory / "home").mkdir(parents=True)
    (directory / "session.json").write_text(json.dumps(
        {"agent": agent, "options": ["--workspace", str(workspace)], "agent_args": [], "backend": "podman",
         "workspace": str(workspace), "cwd": str(workspace), "created": "2026-11-20T00:00:00Z", "keep": True,
         "ready": True, "name": name, "project": name, "run": f"{agent}-0badc0de", "pod": f"agent-{agent}-0badc0de"}))
    return directory


@pytest.fixture
def two_machines(tmp_path):
    from test_kits_host import SSH, machine
    laptop, laptop_bin, env = machine(tmp_path / "laptop")
    remote, _, remote_env = machine(tmp_path / "box")
    registry = tmp_path / "registry"
    registry.mkdir()
    (registry / "box.json").write_text(json.dumps(remote_env))
    (laptop_bin / "ssh").write_text(SSH.replace("PYTHON", sys.executable, 1))
    (laptop_bin / "ssh").chmod(0o755)
    env["FAKE_HOSTS"] = str(registry)
    (laptop / ".config/sandbox-ai").mkdir(parents=True)
    (laptop / ".config/sandbox-ai/hosts.json").write_text(json.dumps(
        {"version": 1, "hosts": {"box": {"ssh": "me@box.example", "port": 22}}}))
    kept_session(remote)

    def sai(*args):
        done = subprocess.run([str(ROOT / "sandbox-ai"), *args], env=env, capture_output=True, text=True, timeout=120,
                              stdin=subprocess.DEVNULL)
        return done.returncode, done.stdout + done.stderr
    return sai, remote


def test_a_start_of_a_host_as_host_name_is_acted_on_there(two_machines):
    """Was "nothing named box:web runs or is kept (see: sandbox-ai list)" for every command of a start: now it runs on
    the host (hosts run HOST ...) with NAME, as limits, usage and checkpoint take it and the app and the web do."""
    sai, remote = two_machines
    status, said = sai("session", "status", "box:web")
    assert status == 0 and re.search(r"^web +stopped\b", said, re.M) and "box:web" not in said, said  # (a table row)
    status, said = sai("session", "options", "box:web")
    assert status == 0 and re.search(r"^web +stopped +saved options", said, re.M), said
    status, said = sai("stop", "box:web")
    assert status == 0 and "session web is not running" in said, said
    status, said = sai("why", "box:web")
    assert status == 0 and said.startswith("web ended"), said
    status, said = sai("attach", "box:web")  # (no terminal here: the refusal of that host, with its own name)
    assert status == 1 and "Session web is stopped" in said and "nothing named" not in said, said
    status, said = sai("rename", "box:web", "site")
    assert status == 0 and "web is now site" in said, said
    assert (remote / ".local/state/sandbox-ai/sessions/web/session.json").is_file()  # (its folder keeps its id)
    status, said = sai("session", "status", "box:site")
    assert status == 0 and re.search(r"^site +stopped\b", said, re.M), said


def test_a_value_of_an_option_is_never_taken_for_a_host(two_machines):
    """`resume web --allow-host box:8443` is this machine's start web, whatever host is called box; a name that is no
    host of yours stays this machine's (and its refusal)."""
    sai, _ = two_machines
    status, said = sai("resume", "web", "--allow-host", "box:8443")
    assert status == 1 and "nothing named web" in said, said
    status, said = sai("stop", "nas:web")
    assert status == 1 and "nothing named nas:web" in said, said
    assert sai("attach", "--help")[0] == 0


def test_on_host_takes_only_the_start_name(monkeypatch):
    """main.on_host: the word that is the start's own name (starts.py's parser), the first word of why, keep and a
    session subcommand; the subcommand of session stays in front."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("sandbox_main_r22", ROOT / "sandbox" / "main.py")
    main = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(main)
    hosts = lambda: {"box": {"ssh": "u@box"}}  # noqa: E731
    assert main.on_host("stop", ["box:web", "--wait", "5"], hosts) == ("box", ["web", "--wait", "5"])
    assert main.on_host("resume", ["--restart", "box:web"], hosts) == ("box", ["--restart", "web"])
    assert main.on_host("rename", ["box:web", "site"], hosts) == ("box", ["web", "site"])
    assert main.on_host("resume", ["web", "--allow-host", "box:8443"], hosts) is None
    assert main.on_host("session", ["status", "box:web"], hosts) == ("box", ["status", "web"])
    assert main.on_host("session", ["copy", "box:web", "far"], hosts) is None  # (copy names its own hosts)
    assert main.on_host("why", ["--json", "box:web"], hosts) is None
    assert main.on_host("keep", ["web", "--yes", "--only", "box:web"], hosts) is None  # (an item's id, not a host)
    assert main.on_host("why", ["box:web", "--json"], hosts) == ("box", ["web", "--json"])
    monkeypatch.setattr(main.os, "geteuid", lambda: 0)
    monkeypatch.setattr(main, "local_user", lambda name: name == "box")
    assert main.on_host("stop", ["box:web"], hosts) is None  # (root: USER:NAME is that user's start here)
    assert main.on_host("attach", ["box:web"], hosts) == ("box", ["web"])


# --- a terminal: what a command asks there, answered ------------------------------------------------------------------

def on_terminal(argv, env, answers=(), timeout=60):
    """(exit status, what showed) of ARGV run on a terminal of its own (a pty), each of ANSWERS typed once a question
    ("? [") shows."""
    import pty
    import select
    import time
    pid, fd = pty.fork()
    if pid == 0:
        os.execve(argv[0], argv, env)
    seen, left, deadline = b"", list(answers), time.monotonic() + timeout
    asked = 0
    while time.monotonic() < deadline:
        ready, _, _ = select.select([fd], [], [], 0.2)
        if ready:
            try:
                chunk = os.read(fd, 65536)
            except OSError:
                break
            if not chunk:
                break
            seen += chunk
        if left and seen.count(b"? [") > asked:
            asked += 1
            os.write(fd, (left.pop(0) + "\n").encode())
    _, status = os.waitpid(pid, 0)
    return os.waitstatus_to_exitcode(status), seen.decode("utf-8", "replace").replace("\r\n", "\n")


@pytest.fixture
def here(tmp_path):
    """This machine: its HOME, the environment of ./sandbox-ai, and a stopped kept session web."""
    home = tmp_path / "home"
    home.mkdir()
    env = {"HOME": str(home), "PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8", "TERM": "dumb", "NO_COLOR": "1",
           "TMPDIR": os.environ.get("TMPDIR", "/tmp"), "SANDBOX_AI_NO_AUTO_BUILD": "1"}
    return home, env, kept_session(home)


def test_a_file_marked_as_a_login_or_key_is_shown_after_one_question(here):
    """Was "holds a login or key ...: add --show-secret (sandbox-ai session memory ... --show-secret)" to type again:
    on a terminal asked once (No first) and shown; declined, nothing of it is shown."""
    home, env, directory = here
    memory = directory / "home/.claude/CLAUDE.md"
    memory.parent.mkdir(parents=True)
    memory.write_text("-----BEGIN " + "OPENSSH PRIVATE KEY-----\nsecret-words\n")  # (split: no key material in the file)
    argv = [str(ROOT / "sandbox-ai"), "session", "memory", "web", "--from", "home", "--file", ".claude/CLAUDE.md"]
    status, said = on_terminal(argv, env, ["y"])
    assert "show its text here" in said and "[y/N]" in said and "secret-words" in said and status == 0, said
    status, said = on_terminal(argv, env, [""])
    assert "secret-words" not in said and "--show-secret" in said and status == 1, said
    done = subprocess.run(argv, env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
    assert done.returncode == 1 and "show its text here" not in done.stderr and "--show-secret" in done.stderr


def test_session_files_asks_too(monkeypatch):
    """`session files NAME --file F` of a file marked as a login or key (here or a host's refusal): the same question,
    then it is read again with --show-secret; --json never asks."""
    import argparse
    import importlib.util
    spec = importlib.util.spec_from_file_location("sandbox_session_inspect_r22", ROOT / "sandbox" / "session_inspect.py")
    si = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(si)
    asked, reads = [], []
    monkeypatch.setattr(si.module("fixes"), "choice_asked", lambda question, **kw: asked.append(question) or True)

    def read(a, show, hide):
        reads.append(show)
        if not show:
            si.refuse_secret({"name": "x.json", "secret": "an agent's login"}, "files")
        return {"name": "web", "files": []}
    monkeypatch.setattr(si, "files_read", read)
    monkeypatch.setattr(si, "answer_lines", lambda *args: ["shown"])
    a = argparse.Namespace(name="web", file="x.json", full=False, raw=False, show_secret=False, hide_secrets=False,
                           search=None, text=None, case=False, host="local", json=False)
    assert si.cli_files(a, out=lambda line: None) == 0
    assert reads == [False, True] and "x.json holds a login or key (an agent's login): show its text here" in asked[0]
    a.show_secret, a.json, reads[:] = False, True, []
    with pytest.raises(ValueError, match="--show-secret"):
        si.cli_files(a, out=lambda line: None)
    assert len(asked) == 1


# --- a resume's plan: an MCP server no catalog has -------------------------------------------------------------------

def test_a_resume_plan_offers_to_resume_without_a_server_no_catalog_has(here):
    """`resume NAME --fix-plan` (the app's and the web's question before a resume) had only "define it yourself, or
    start without it" for a server its saved options name and nothing defines or lists: now the other way too -
    resumed without it (session options --drop-option mcp=SERVER), an answer of its own; done, the plan is empty."""
    home, env, directory = here
    data = json.loads((directory / "session.json").read_text())
    data["options"] += ["--mcp", "nosuchsrv"]
    (directory / "session.json").write_text(json.dumps(data))
    # (a Podman that has the agent's image, whatever this machine has: with the real one of a CI runner and no image
    # the second plan was the refusal "the image of claude is not built" - SANDBOX_AI_NO_AUTO_BUILD=1, CI #256 -
    # and without one no image was looked for at all)
    import live_fakes
    fake_bin = home.parent / "fake-bin"
    fake_bin.mkdir()
    (fake_bin / "podman").write_text(live_fakes.PODMAN.replace("PYTHON", sys.executable, 1))
    (fake_bin / "podman").chmod(0o755)
    store = home / ".local/share/containers/storage"
    store.mkdir(parents=True)
    (store / "fake-images.json").write_text(json.dumps({"localhost/claude-sandbox:latest": {"labels": {}}}))
    env = {**env, "PATH": f"{fake_bin}:{env['PATH']}"}

    def sai(*args):
        done = subprocess.run([str(ROOT / "sandbox-ai"), *args], env=env, capture_output=True, text=True,
                              stdin=subprocess.DEVNULL, timeout=120)
        return done.returncode, done.stdout, done.stderr
    status, out, err = sai("resume", "web", "--fix-plan")
    assert status == 0, err
    fixes = {item["id"]: item for item in json.loads(out)["fixes"]}
    drop = fixes["mcp-drop:nosuchsrv"]
    assert drop["verdict"] == "offered" and drop["choice"] == "mcp:nosuchsrv" and fixes["mcp:nosuchsrv"]["choice"] \
        == "mcp:nosuchsrv"
    assert drop["commands"] == [["sandbox-ai", "session", "options", "web", "--drop-option", "mcp=nosuchsrv"]]
    status, out, err = sai(*drop["commands"][0][1:])
    assert status == 0 and "dropped: --mcp nosuchsrv" in out, out + err
    status, out, err = sai("resume", "web", "--fix-plan")
    assert status == 0 and not [item for item in json.loads(out)["fixes"] if item["kind"] == "mcp"], out


# --- a packed HOME: its session files ----------------------------------------------------------------------------------

def test_the_session_files_of_a_packed_home_carry_its_unpack(here):
    """`session files NAME` of a stopped start whose HOME gc --pack packed said only "its next resume unpacks it" where
    nobody is asked (the app, the web): now its unpack is the refusal's fix - the lines the app and the web run on its
    host, then read it again - and on a terminal it is asked as before."""
    home, env, directory = here
    transcript = directory / "home/.claude/projects/-src/one.jsonl"
    transcript.parent.mkdir(parents=True)
    transcript.write_text(json.dumps({"type": "user", "message": {"role": "user", "content": "hello"},
                                      "timestamp": "2026-12-29T10:00:00Z"}) + "\n")

    def sai(*args):
        done = subprocess.run([str(ROOT / "sandbox-ai"), *args], env=env, capture_output=True, text=True,
                              stdin=subprocess.DEVNULL, timeout=120)
        return done.returncode, done.stdout + done.stderr
    status, said = sai("gc", "--pack", "--home", "web", "--yes")
    assert status == 0 and not (directory / "home").exists(), said
    status, said = sai("session", "files", "web", "--json")
    assert status == 1 and "is packed" in said, said
    assert "What fixes it (copy these lines), then read it again:\n  sandbox-ai gc --unpack web" in said, said
    import importlib.util
    spec = importlib.util.spec_from_file_location("sandbox_webui_r22", ROOT / "sandbox" / "webui.py")
    web = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(web)
    code, params = web.failure_code(["session", "files", "web", "--json"], 1, said.split("sandbox-ai session: ", 1)[1])
    assert code == "fix-there" and params["commands"] == "sandbox-ai gc --unpack web" and "is packed" in params["said"]
    status, said = sai("gc", "--unpack", "web")
    assert status == 0, said
    status, said = sai("session", "files", "web")
    assert status == 0 and "one.jsonl" in said, said


WEB_PACKED = r"""
const byId = (id) => body.all().find(n => n.id === id);
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "ct1"; state.page = "starts";', context);
  let packed = true;
  answer = (method, path, sent) => {
    if (path === "/api/hosts/ct1/starts/web/session-files") return packed ? { __status: 502, __error: "the HOME of web is packed (sandbox-ai gc --pack); its next resume unpacks it", __code: "fix-there", __params: { host: "ct1", fix: "said:0123456789abcdef", steps: 1, commands: "sandbox-ai gc --unpack web" } }
      : { name: "web", home: "/h", files: [{ name: ".claude/projects/-w/s1.jsonl", agent: "claude", size: 10, modified: "2026-11-19T10:00:00Z" }] };
    return [];
  };
  vm.runInContext('runPlanFixes = (host, items, ok) => { globalThis.ranFixes = [host, items.map(i => [i.id, i.steps, i.title])]; ok(); }', context);
  vm.runInContext('inspectCard(__main, { name: "web", host: "ct1", state: "stopped", kind: "session", keep: true }, "files")', context);
  await settle();
  const card = byId("session-files-card");
  result.said = card.all().some(n => (n.textContent || "").includes("is packed"));
  const fix = card.all().find(n => n.tagName === "button" && n.textContent === "Fix it");
  result.offered = Boolean(fix);
  packed = false;
  if (fix) { fix.fire("click"); await settle(); }
  result.ran = vm.runInContext("globalThis.ranFixes || null", context);
  result.listed = card.all().filter(n => n.tagName === "tr").length;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not __import__("shutil").which("node"), reason="needs node")
def test_the_web_session_files_card_unpacks_and_lists_again(tmp_path):
    """The web's Session files card of a packed HOME: the refusal with Fix it (the unpack, in a terminal of that host),
    then the list read again in the card - before, the words only, and the card stayed empty."""
    from test_web import FAKE_DOM, run_driver
    result = run_driver(tmp_path, FAKE_DOM + WEB_PACKED, "packed_files")
    assert result["said"] and result["offered"], result
    assert result["ran"] == ["ct1", [["said:0123456789abcdef", 1, "sandbox-ai gc --unpack web"]]], result
    assert result["listed"] == 2, result  # (its head and the file)


# --- why of a damaged start -------------------------------------------------------------------------------------------

def test_why_of_a_damaged_start_offers_its_removal(here):
    """`sandbox-ai why NAME` of a start whose session.json cannot be read said "it has not ended: it is damaged" and
    nothing more: now what to do, and on a terminal its removal asked once (No first) and done."""
    home, env, _ = here
    broken = home / ".local/state/sandbox-ai/sessions/broken"
    (broken / "home").mkdir(parents=True)
    (broken / "session.json").write_text("{bad")
    argv = [str(ROOT / "sandbox-ai"), "why", "broken"]
    done = subprocess.run(argv, env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
    assert done.returncode == 0 and "it is damaged" in done.stdout and "--damaged --yes" in done.stdout, done.stdout
    status, said = on_terminal(argv, env, [""])
    assert "Remove it with its directory now? [y/N]" in said and broken.is_dir(), said
    status, said = on_terminal(argv, env, ["y"])
    assert status == 0 and not broken.exists(), said


# --- a name or id that is taken: the next one, or a replace, asked -----------------------------------------------------

def test_a_preset_of_that_id_is_replaced_after_one_question(here):
    """`session preset NAME --as ID` of an ID of yours said "PATH is there already: another id (--as), or --replace":
    on a terminal asked once (No first) and replaced right here."""
    home, env, _ = here
    argv = [str(ROOT / "sandbox-ai"), "session", "preset", "web", "--as", "mine"]
    first = subprocess.run(argv, env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
    assert first.returncode == 0, first.stdout + first.stderr
    again = subprocess.run(argv, env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
    assert again.returncode == 1 and "--replace" in again.stderr
    status, said = on_terminal([*argv, "--title", "Mine again"], env, [""])
    assert status == 1 and "replace it with this one? [y/N]" in said, said
    status, said = on_terminal([*argv, "--title", "Mine again"], env, ["y"])
    assert status == 0 and "The preset mine of yours" in said, said
    written = json.loads((home / ".config/sandbox-ai/presets/mine.json").read_text())
    assert written["title"] == "Mine again"


def test_a_new_sandbox_of_a_taken_name_gets_the_next_one_after_a_question(here):
    """`session new-from NAME --name TAKEN` said "a session called TAKEN is there already: give another name (--name)":
    on a terminal the next free name is offered and taken."""
    home, env, _ = here
    status, said = on_terminal([str(ROOT / "sandbox-ai"), "session", "new-from", "web", "--name", "web"], env,
                               ["", "n"])
    assert "a session called web is there already: name the new one web-2" in said, said
    assert "--session web-2" in said and status == 0, said
    done = subprocess.run([str(ROOT / "sandbox-ai"), "session", "new-from", "web", "--name", "web"], env=env,
                          capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
    assert done.returncode == 1 and "give another name" in done.stderr


# --- resume of an MCP server's sandbox that does not run --------------------------------------------------------------

def test_resume_of_a_stopped_mcp_server_offers_its_start(here, monkeypatch):
    """`sandbox-ai resume mcp-NAME` of a server's sandbox that does not run said "it starts with the agents that use it
    (--mcp)" and nothing to do: on a terminal its start (sandbox-ai mcp start NAME) is offered and run right there."""
    home, env, _ = here
    state = home / ".local/state/sandbox-ai/mcp/demo"
    state.mkdir(parents=True)
    (state / "mcp.json").write_text("{}")
    argv = [str(ROOT / "sandbox-ai"), "resume", "mcp-demo"]
    status, said = on_terminal(argv, env, ["n"])
    assert "mcp-demo is an MCP server sandbox that does not run: start it now (sandbox-ai mcp start demo)? [Y/n]" \
        in said and status == 1, said
    done = subprocess.run(argv, env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
    assert done.returncode == 1 and "is an MCP server sandbox" in done.stderr and "start it now" not in done.stderr
    import importlib.util
    spec = importlib.util.spec_from_file_location("sandbox_starts_r22", ROOT / "sandbox" / "starts.py")
    starts = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(starts)
    ran = []
    fixes = starts.module("fixes")
    monkeypatch.setattr(fixes, "on_terminal", lambda: True)
    monkeypatch.setattr(fixes, "answer", lambda question, read=None: "")
    monkeypatch.setattr(fixes, "run_one", lambda command, terminal=False, **kw: ran.append(command) or (0, []))
    monkeypatch.setattr(starts, "find", lambda name, found=None: {"name": "mcp-demo", "id": "mcp-demo", "kind": "mcp",
                                                                   "state": "stopped"})
    assert starts.act("resume", "mcp-demo", out=lambda line: None) == 0
    assert ran == [["sandbox-ai", "mcp", "start", "demo"]]
